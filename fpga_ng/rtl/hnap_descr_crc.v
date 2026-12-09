// hnap_descr_crc.v - Descrambler, CRC-Pruefung, DLCTRL-/Sync-Info-Auswertung, RXQ-Paket
// (AP-23, ARCH §6.6, §8.2 UE_DLCTRL/UE_SYNCINFO, §8.3)
//
// Normativ: model/hnap_fxp/crc.py (AP-M2). Referenz: H/phy/phy_ue.c:183-239 (DLCTRL),
// :320-347 (Sync-Info), H/mac/mac_channels.c:108-137 (Lage der CRC), L/src/fec/src/crc.c:251-293,
// L/src/random/src/scramble.c:33-60.
//
// Ein Auftrag (start, nur bei idle = 1 wirksam) beschreibt einen Kanal; danach kommen seine j_len
// dekodierten Bytes aufsteigend vom Viterbi (in_valid/in_ready/in_last). Das Modul
//   1. entscrambelt (j_descr = 1: DLCTRL, Sync-Info; XOR B4 6A 8B C5 ueber den ganzen Block
//      inklusive CRC, hnap_scrambler) und legt den Klartext in einen Bytepuffer (512 x 8),
//   2. prueft den CRC ueber den Klartext (hnap_crc_liquid): j_crc16 = 1 (Datenslot): CRC16 ueber
//      die ersten len-2 Bytes = {Byte len-2, Byte len-1} (Big-Endian); sonst CRC8 ueber die
//      ersten len-1 Bytes = Byte len-1,
//   3. j_parse = 1 (DLCTRL am UE): wertet die 10 Nibbles aus (Byte k: Eintrag 2k in [3:0],
//      2k+1 in [7:4]; Eintraege 0..3 DL-Slots, 4..7 UL-Slots, 8..9 ULCTRL; D09 §10 Nr. 6).
//      Bei CRC-Fehler gelten alle Nibbles als 0 (phy_ue.c:203-210). DL: Nibble = 1 (Broadcast)
//      -> 2, hat Vorrang; sonst Nibble = ue_userid -> 1; sonst 0. UL/ULCTRL: Nibble = ue_userid.
//      Ausgabe (Feldlage wie Register UE_DLCTRL, ARCH §8.2):
//        ue_dlctrl [7:0] 2 bit je DL-Slot (Slot i in [2i+1:2i]: 0 nichts, 1 Unicast, 2 Broadcast),
//                  [11:8] UL-Slots, [13:12] ULCTRL, [16] crc_ok, [26:24] sf (= j_sf)
//        ue_dlctrl_raw0 = Klartext-Bytes 0..3 (Byte i in [8i+7:8i]), ue_dlctrl_raw1 = {CRC, Byte 4}
//        (Rohbytes auch bei CRC-Fehler, zur Diagnose)
//      ue_dlctrl_stb pulst einen Takt, sobald die Register gueltig sind (vor dem RXQ-Paket).
//   4. j_sinfo = 1 (Sync-Info am UE): ue_syncinfo (Feldlage Register UE_SYNCINFO, ARCH §8.2)
//        [7:0] bs_rxgain = Klartext-Byte 0, [15:8] bs_txgain = Byte 1, [16] crc_ok,
//        [31:24] j_frame[7:0]
//      Bei CRC-Fehler bleiben die Gain-Bytes auf dem alten Wert (phy_ue.c:341-346), crc_ok = 0.
//      ue_syncinfo_stb pulst einen Takt.
//   5. schreibt genau ein Paket ueber hnap_rxq_pack: kind = 0 (Bytes inkl. CRC), len = j_len,
//      Nutzdaten = Klartext (bei DLCTRL/Sync-Info entscrambelt), crc_ok im Kopf. Bytes werden
//      immer geliefert, auch bei CRC-Fehler (ARCH §8.3).
//   cnt_crc: Ein-Takt-Pulse fuer hnap_axil_regs.cnt_inc[7:0] (ARCH §8.2 CNT_*):
//        [0]/[1] Daten gut/schlecht (type 0, 1, 4), [2]/[3] Steuerkanal (type 3, 5),
//        [4]/[5] Sync-Info (type 2), [6]/[7] RACH (type 6).
//   done: ein Takt, wenn das letzte Paketwort an die RXQ-Seite abgegeben ist; idle danach 1.
//   err_len: in_last passt nicht zu j_len (Protokollfehler des Aufrufers), ein Takt.
// Kein smp_stb: reines valid/ready-Modul.
`timescale 1ns/1ps
`default_nettype none

module hnap_descr_crc (
    input  wire        clk,
    input  wire        rst,             // synchron, aktiv 1
    // Auftrag
    input  wire        start,
    output wire        idle,
    input  wire [3:0]  j_type,
    input  wire [3:0]  j_userid,
    input  wire [2:0]  j_mcs,
    input  wire [8:0]  j_len,           // dekodierte Bytes inkl. CRC (3..282)
    input  wire        j_crc16,
    input  wire        j_descr,
    input  wire        j_parse,
    input  wire        j_sinfo,
    input  wire [15:0] j_frame,
    input  wire [2:0]  j_sf,
    input  wire [1:0]  j_slot,
    input  wire        j_parity,
    input  wire [6:0]  j_flags,
    input  wire [31:0] j_cfo,
    input  wire [15:0] j_timing,
    input  wire [15:0] j_rssi_e_hi,
    input  wire [3:0]  ue_userid,       // UE_ID.userid
    // dekodierte Bytes (VR)
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [7:0]  in_data,
    input  wire        in_last,
    // DLCTRL-/Sync-Info-Auswertung
    output reg  [31:0] ue_dlctrl,
    output reg         ue_dlctrl_stb,
    output reg  [31:0] ue_dlctrl_raw0,
    output reg  [15:0] ue_dlctrl_raw1,
    output reg  [31:0] ue_syncinfo,
    output reg         ue_syncinfo_stb,
    // Ergebnis
    output reg         done,
    output reg  [7:0]  cnt_crc,
    output reg         err_len,
    // RXQ-Schreibseite
    output wire        wr_valid,
    input  wire        wr_ready,
    output wire [31:0] wr_data,
    output wire        wr_last
);
    localparam [2:0] D_IDLE = 3'd0, D_RX = 3'd1, D_CHK = 3'd2, D_HDR = 3'd3,
                     D_RD = 3'd4, D_BV = 3'd5, D_WAIT = 3'd6;

    reg [2:0]  st_r;
    reg [3:0]  type_r;
    reg [3:0]  userid_r;
    reg [2:0]  mcs_r;
    reg [8:0]  len_r;
    reg        crc16_r;
    reg        descr_r;
    reg        parse_r;
    reg        sinfo_r;
    reg [15:0] frame_r;
    reg [2:0]  sf_r;
    reg [1:0]  slot_r;
    reg        parity_r;
    reg [6:0]  flags_r;
    reg [31:0] cfo_r;
    reg [15:0] timing_r;
    reg [15:0] rssi_r;

    reg [8:0]  acnt_r;                  // angenommene Bytes
    reg [8:0]  widx_r;                  // in den Puffer geschriebene Klartext-Bytes
    reg [8:0]  ridx_r;                  // an hnap_rxq_pack abgegebene Bytes
    reg [15:0] rxcrc_r;                 // empfangene CRC-Bytes (Klartext), letztes in [7:0]
    reg [47:0] pb_r;                    // Klartext-Bytes 0..5 (DLCTRL, Sync-Info)
    reg [15:0] gain_r;                  // zuletzt gueltige Sync-Info-Gains {txgain, rxgain}
    reg [7:0]  buf_q_r;
    reg        crc_ok_r;

    reg [7:0]  bufmem [0:511];

    wire       start_ok = start && (st_r == D_IDLE);

    // ---------------------------------------------------------------- Descrambler, CRC
    wire       in_hs   = in_valid && in_ready;
    wire       scr_v;
    wire [7:0] scr_b;
    wire [7:0] crc8;
    wire [15:0] crc16;
    wire [8:0] ncrc    = crc16_r ? 9'd2 : 9'd1;
    wire       is_data = scr_v && (widx_r < (len_r - ncrc));

    hnap_scrambler u_scr (
        .clk(clk), .rst(rst), .init(start_ok), .en(descr_r),
        .in_valid(in_hs), .in_byte(in_data),
        .out_valid(scr_v), .out_byte(scr_b)
    );

    hnap_crc_liquid u_crc (
        .clk(clk), .rst(rst), .init(start_ok),
        .byte_valid(is_data), .byte_data(scr_b),
        .crc8(crc8), .crc16(crc16)
    );

    assign idle     = (st_r == D_IDLE);
    assign in_ready = (st_r == D_RX) && (acnt_r != len_r);

    // ---------------------------------------------------------------- DLCTRL-Auswertung
    wire        crc_good = crc16_r ? (crc16 == rxcrc_r) : (crc8 == rxcrc_r[7:0]);
    wire [39:0] nib      = crc_good ? pb_r[39:0] : 40'd0;       // Eintrag e in [4e+3:4e]

    function [1:0] f_dl;                // DL-Slot: 2 Broadcast (Vorrang), 1 eigener Nutzer, 0 nichts
        input [3:0] nv;
        input [3:0] uid;
        begin
            f_dl = (nv == 4'd1) ? 2'd2 : (nv == uid) ? 2'd1 : 2'd0;
        end
    endfunction

    wire [7:0]  asg_dl = {f_dl(nib[15:12], ue_userid), f_dl(nib[11:8], ue_userid),
                          f_dl(nib[7:4], ue_userid),   f_dl(nib[3:0], ue_userid)};
    wire [3:0]  asg_ul = {nib[31:28] == ue_userid, nib[27:24] == ue_userid,
                          nib[23:20] == ue_userid, nib[19:16] == ue_userid};
    wire [1:0]  asg_uc = {nib[39:36] == ue_userid, nib[35:32] == ue_userid};
    wire [15:0] gain_n = crc_good ? pb_r[15:0] : gain_r;

    // ---------------------------------------------------------------- Paketbau
    wire hdr_ready;
    wire b_ready;
    wire hdr_valid = (st_r == D_HDR);
    wire b_valid   = (st_r == D_BV);

    hnap_rxq_pack u_pack (
        .clk(clk), .rst(rst),
        .hdr_valid(hdr_valid), .hdr_ready(hdr_ready),
        .h_type(type_r), .h_userid(userid_r), .h_mcs(mcs_r), .h_crc_ok(crc_ok_r),
        .h_len({3'd0, len_r}), .h_frame(frame_r), .h_sf(sf_r), .h_slot(slot_r),
        .h_kind(3'd0), .h_parity(parity_r), .h_flags(flags_r),
        .h_cfo(cfo_r), .h_timing(timing_r), .h_rssi_e_hi(rssi_r),
        .b_valid(b_valid), .b_ready(b_ready), .b_data(buf_q_r),
        .wr_valid(wr_valid), .wr_ready(wr_ready), .wr_data(wr_data), .wr_last(wr_last)
    );

    // Bytepuffer (Block-RAM, Leseregister)
    always @(posedge clk) begin
        if (scr_v)
            bufmem[widx_r] <= scr_b;
        buf_q_r <= bufmem[ridx_r];
    end

    // Zaehlergruppe nach Kanalart
    wire [1:0] cnt_base = (type_r == 4'd2) ? 2'd2 :
                          (type_r == 4'd6) ? 2'd3 :
                          (type_r == 4'd3 || type_r == 4'd5) ? 2'd1 : 2'd0;

    always @(posedge clk) begin
        if (rst) begin
            st_r            <= D_IDLE;
            type_r          <= 4'd0;
            userid_r        <= 4'd0;
            mcs_r           <= 3'd0;
            len_r           <= 9'd0;
            crc16_r         <= 1'b0;
            descr_r         <= 1'b0;
            parse_r         <= 1'b0;
            sinfo_r         <= 1'b0;
            frame_r         <= 16'd0;
            sf_r            <= 3'd0;
            slot_r          <= 2'd0;
            parity_r        <= 1'b0;
            flags_r         <= 7'd0;
            cfo_r           <= 32'd0;
            timing_r        <= 16'd0;
            rssi_r          <= 16'd0;
            acnt_r          <= 9'd0;
            widx_r          <= 9'd0;
            ridx_r          <= 9'd0;
            rxcrc_r         <= 16'd0;
            pb_r            <= 48'd0;
            gain_r          <= 16'd0;
            ue_dlctrl       <= 32'd0;
            ue_dlctrl_stb   <= 1'b0;
            ue_dlctrl_raw0  <= 32'd0;
            ue_dlctrl_raw1  <= 16'd0;
            ue_syncinfo     <= 32'd0;
            ue_syncinfo_stb <= 1'b0;
            done            <= 1'b0;
            crc_ok_r        <= 1'b0;
            cnt_crc         <= 8'd0;
            err_len         <= 1'b0;
        end else begin
            ue_dlctrl_stb   <= 1'b0;
            ue_syncinfo_stb <= 1'b0;
            done            <= 1'b0;
            cnt_crc         <= 8'd0;
            err_len         <= 1'b0;

            // Klartext-Byte aus dem Descrambler (ein Takt nach der Annahme)
            if (scr_v) begin
                widx_r <= widx_r + 9'd1;
                if (!is_data)
                    rxcrc_r <= {rxcrc_r[7:0], scr_b};
                case (widx_r)
                    9'd0: pb_r[7:0]   <= scr_b;
                    9'd1: pb_r[15:8]  <= scr_b;
                    9'd2: pb_r[23:16] <= scr_b;
                    9'd3: pb_r[31:24] <= scr_b;
                    9'd4: pb_r[39:32] <= scr_b;
                    9'd5: pb_r[47:40] <= scr_b;
                    default: ;
                endcase
            end

            case (st_r)
                D_IDLE: begin
                    if (start) begin
                        type_r   <= j_type;
                        userid_r <= j_userid;
                        mcs_r    <= j_mcs;
                        len_r    <= j_len;
                        crc16_r  <= j_crc16;
                        descr_r  <= j_descr;
                        parse_r  <= j_parse;
                        sinfo_r  <= j_sinfo;
                        frame_r  <= j_frame;
                        sf_r     <= j_sf;
                        slot_r   <= j_slot;
                        parity_r <= j_parity;
                        flags_r  <= j_flags;
                        cfo_r    <= j_cfo;
                        timing_r <= j_timing;
                        rssi_r   <= j_rssi_e_hi;
                        acnt_r   <= 9'd0;
                        widx_r   <= 9'd0;
                        ridx_r   <= 9'd0;
                        rxcrc_r  <= 16'd0;
                        pb_r     <= 48'd0;
                        st_r     <= D_RX;
                    end
                end
                D_RX: begin
                    if (in_hs) begin
                        acnt_r <= acnt_r + 9'd1;
                        if (in_last != (acnt_r + 9'd1 == len_r))
                            err_len <= 1'b1;
                    end
                    // alle Bytes angenommen und im Puffer; der CRC-Ausgang ist dann gueltig
                    if (acnt_r == len_r && widx_r == len_r)
                        st_r <= D_CHK;
                end
                D_CHK: begin
                    crc_ok_r <= crc_good;
                    cnt_crc[{cnt_base, !crc_good}] <= 1'b1;
                    if (parse_r) begin
                        ue_dlctrl      <= {5'd0, sf_r, 7'd0, crc_good, 2'd0, asg_uc, asg_ul, asg_dl};
                        ue_dlctrl_raw0 <= pb_r[31:0];
                        ue_dlctrl_raw1 <= pb_r[47:32];
                        ue_dlctrl_stb  <= 1'b1;
                    end
                    if (sinfo_r) begin
                        gain_r          <= gain_n;
                        ue_syncinfo     <= {frame_r[7:0], 7'd0, crc_good, gain_n};
                        ue_syncinfo_stb <= 1'b1;
                    end
                    st_r <= D_HDR;
                end
                D_HDR: begin
                    if (hdr_ready)
                        st_r <= D_RD;
                end
                D_RD: begin                     // buf_q_r <= bufmem[ridx_r] in diesem Takt
                    st_r <= D_BV;
                end
                D_BV: begin
                    if (b_ready) begin
                        ridx_r <= ridx_r + 9'd1;
                        st_r   <= (ridx_r + 9'd1 == len_r) ? D_WAIT : D_RD;
                    end
                end
                D_WAIT: begin                   // letztes Wort an die RXQ-Seite abgegeben?
                    if (hdr_ready) begin
                        done <= 1'b1;
                        st_r <= D_IDLE;
                    end
                end
                default: st_r <= D_IDLE;
            endcase
        end
    end
endmodule

`default_nettype wire
