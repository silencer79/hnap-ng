// hnap_tx_coder.v - Sende-Coder: Kanalbytes -> Codebits im Bitspeicher tx_bit_ram (AP-20, ARCH §6.4)
//
// Ein Auftrag (VR) codiert einen Kanal vollstaendig:
//   Bytequelle -> [CRC8] -> [Scrambler] -> Faltungscodierer K = 7 (hnap_conv_enc, r = 1/2 oder 3/4)
//   -> Codebit i nach tx_bit_ram[tab[i]] (Datenslots, Interleaver-Vorwaertstabelle hnap_ilv_rom Port a,
//      ARCH §1.3 Nr. 1) bzw. tx_bit_ram[Steuerbereich + i] (Steuerkanaele, kein Interleaver, D09 §8.3).
//
// job_kind (Zahlenwerte wie tools/vec2hex.py "kind"):
//   0, 3  Datenslot (DL bzw. UL), job_mcs 0...6: Bytes aus TXMEM (Paritaet job_par, Slot job_slot),
//         Laenge 62/93/125/187/188/282/251 Bytes inkl. CRC16 (die CRC16 haengt die MAC an,
//         H/mac/mac_channels.c:108-125; ARCH §8.1 TXMEM); Punktierung 3/4 bei mcs 1, 3, 5
//         (H/phy/phy_common.c:57-63). Kein CRC, kein Scrambler (H/phy/phy_bs.c:172-227).
//   1     DLCTRL: 5 Bytes aus src_assign[39:0], Byte n = Bits [8n+7:8n] = slot[2n] | slot[2n+1] << 4
//         mit den Nibbles dl0...3, ul0...3, ulctrl0...1 (Nibble k in [4k+3:4k]; D09 §10 Nr. 6,
//         H/phy/phy_bs.c:264-297, H/phy/phy_common.h:42-48: Bitfeld h4 = untere Haelfte), dazu CRC8
//         ueber die 5 Bytes, Scrambler ueber alle 6 (H/phy/phy_bs.c:230-243). src_assign = {ASSIGNp_HI[7:0],
//         ASSIGNp_LO[31:0]} = lat_assign<p> von hnap_axil_regs (ARCH §8.2, §8.4).
//   2     Sync-Info: {rxgain, txgain} = src_syncinfo[7:0], [15:8] (Register BS_SYNCINFO), CRC8,
//         Scrambler ueber alle 3 (H/phy/phy_bs.c:123-141, mac_channels.c:108-125).
//   4     ULCTRL: 3 Bytes src_ulctrl[23:0] (Byte n = Bits [8n+7:8n], Register UE_ULCTRL bzw.
//         lat_ulctrl; die CRC8 rechnet die MAC, H/mac/mac_ue.c:266-268), kein Scrambler
//         (H/phy/phy_ue.c:601-645). job_slot[0] = ULCTRL-Nummer.
//   5     Association Request: {rachuserid, rach_try_cnt} = src_rach[7:0], [15:8] (Register
//         UE_RACH), CRC8, kein Scrambler (H/phy/phy_ue.c:450-497).
//   6, 7 und Datenslot mit mcs = 7: unzulaessig -> done mit err = 1, done_len = 0, nichts gelesen
//         oder geschrieben.
// Die src_*-Eingaenge werden mit dem Auftrag uebernommen (job_valid & job_ready) und duerfen
// sich danach aendern. TXMEM (Paritaet/Slot des Auftrags) muss bis done stabil bleiben.
//
// Bitspeicher tx_bit_ram (16384 x 1, in diesem Modul; ARCH §6.4 nennt 8192 x 1 mit einem
// Datenbereich - hier zwei Datenbaenke, docs/abweichungen/ap20.md §2):
//   Datenslot:     Adresse {1'b0, bank, tab[i]}, bank = job_slot[0]       (0...4031, 4096...8127)
//   Steuerkanal:   Adresse {1'b1, 2'b00, kind[2:0], u, i[6:0]}, u = job_slot[0] bei ULCTRL, sonst 0
//                  (DLCTRL 8448, Sync-Info 8704, ULCTRL 0/1 9216/9344, RACH 9472)
//   Leseport br_* (fuer hnap_mapper): br_bit einen Takt nach br_en (haelt sonst).
//   Ein Datenslot-Auftrag ueberschreibt die Bank seines Slots: Slot s und s + 1 liegen in
//   verschiedenen Baenken, der Coder darf Slot s + 1 codieren, waehrend der Mapper Slot s liest;
//   Slot s + 2 erst, wenn das letzte Symbol von Slot s abgebildet ist (Pflicht von hnap_tx_ctl).
//   Gleichzeitiges Lesen und Schreiben derselben Adresse liefert den alten oder neuen Wert
//   (nicht festgelegt; kommt bei Einhaltung der Regel nicht vor).
//
// Ports nach aussen, weil die Bausteine geteilt bzw. woanders instanziiert sind:
//   txm_*  TXMEM-Leseport von hnap_axil_regs (hnap_txmem Port b, Latenz 1)
//   ilv_*  hnap_ilv_rom Port a (Latenz 1; Port b gehoert dem Empfaenger, ARCH §6.8 N7)
// Beobachtungsports mon_* (nur Pruefung/Trace, keine Funktion): Bytes vor dem Scrambler (s0),
// Bytes am Codierer-Eingang (s1), Schreibzugriffe auf den Bitspeicher mit Codebit-Index (s2/s3).
//
// Zeit (Auftrag angenommen bis done): je Byte 3 Takte + 8 Trellis-Schritte (2 Takte bei r = 1/2;
// 2, 1, 1 bei r = 3/4) + Tail/Auffuellung; gemessen in tb/ap20 (RESULT.md K8).
`timescale 1ns/1ps
`default_nettype none

module hnap_tx_coder (
    input  wire        clk,
    input  wire        rst,            // synchron, aktiv 1
    // ---- Auftrag (VR) ---------------------------------------------------------
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [2:0]  job_kind,
    input  wire [2:0]  job_mcs,
    input  wire        job_par,
    input  wire [1:0]  job_slot,
    // ---- Registerquellen der Steuerkanaele -----------------------------------
    input  wire [39:0] src_assign,
    input  wire [15:0] src_syncinfo,
    input  wire [15:0] src_rach,
    input  wire [23:0] src_ulctrl,
    // ---- TXMEM-Leseport -------------------------------------------------------
    output wire        txm_en,
    output wire        txm_par,
    output wire [1:0]  txm_slot,
    output wire [8:0]  txm_idx,
    input  wire        txm_valid,
    input  wire [7:0]  txm_byte,
    // ---- Interleaver-ROM Port a ------------------------------------------------
    output wire        ilv_en,
    output wire [2:0]  ilv_mcs,
    output wire [11:0] ilv_i,
    input  wire [11:0] ilv_tab,
    // ---- Bitspeicher, Leseport ------------------------------------------------
    input  wire        br_en,
    input  wire [13:0] br_addr,
    output reg         br_bit,
    // ---- Status ------------------------------------------------------------------
    output wire        busy,
    output reg         done,           // ein Takt; der Bitspeicher ist dann vollstaendig
    output reg         err,            // zusammen mit done: Auftrag unzulaessig
    output reg  [12:0] done_len,       // Zahl der Codebits des Auftrags
    // ---- Beobachtung -----------------------------------------------------------
    output wire        mon_pre_valid,
    output wire [7:0]  mon_pre_byte,
    output wire        mon_enc_valid,
    output wire [7:0]  mon_enc_byte,
    output wire        mon_bw_en,
    output wire [13:0] mon_bw_addr,
    output wire        mon_bw_bit,
    output wire [12:0] mon_bw_idx
);
    localparam [2:0] K_DLSLOT = 3'd0, K_DLCTRL = 3'd1, K_SYNCINFO = 3'd2, K_ULSLOT = 3'd3,
                     K_ULCTRL = 3'd4, K_RACH = 3'd5;

    localparam [2:0] S_IDLE  = 3'd0,   // wartet auf einen Auftrag
                     S_FETCH = 3'd1,   // Byte anfordern (TXMEM) bzw. bereitstellen
                     S_BYTE  = 3'd2,   // Byte liegt an: CRC und Scrambler
                     S_SCR   = 3'd3,   // Scrambler-Ausgang -> Schieberegister
                     S_BITS  = 3'd4,   // 8 Bits MSB-first in den Codierer
                     S_FLUSH = 3'd5;   // Tail, Auffuellung, letztes Schreiben

    // Transportblock je MCS in Bytes (D09 §8.7, H/phy/phy_config.c)
    function [8:0] tbs;
        input [2:0] mcs;
        begin
            case (mcs)
                3'd0:    tbs = 9'd62;
                3'd1:    tbs = 9'd93;
                3'd2:    tbs = 9'd125;
                3'd3:    tbs = 9'd187;
                3'd4:    tbs = 9'd188;
                3'd5:    tbs = 9'd282;
                3'd6:    tbs = 9'd251;
                default: tbs = 9'd0;
            endcase
        end
    endfunction

    reg [2:0]  state_r;
    reg [2:0]  kind_r;
    reg [2:0]  mcs_r;
    reg        par_r;
    reg [1:0]  slot_r;
    reg        data_r;      // Datenslot (TXMEM, Interleaver)
    reg        crc_r;       // CRC8 wird angehaengt
    reg        scr_r;       // Scrambler an
    reg [39:0] hdr_r;       // Bytes des Steuerkanals, naechstes Byte in [7:0]
    reg [8:0]  nlast_r;     // Index des letzten Bytes am Codierer-Eingang
    reg [8:0]  idx_r;       // laufender Byteindex
    reg [7:0]  sh_r;        // Schieberegister, naechstes Bit in [7]
    reg [2:0]  bit_r;

    wire st_idle  = (state_r == S_IDLE);
    wire st_fetch = (state_r == S_FETCH);
    wire st_byte  = (state_r == S_BYTE);
    wire st_scr   = (state_r == S_SCR);
    wire st_bits  = (state_r == S_BITS);
    wire st_flush = (state_r == S_FLUSH);

    assign job_ready = st_idle;
    assign busy      = ~st_idle;

    wire job_take = job_valid & job_ready;
    wire job_data = (job_kind == K_DLSLOT) || (job_kind == K_ULSLOT);
    wire job_bad  = (job_kind > K_RACH) || (job_data && (job_mcs == 3'd7));

    // ---- Bytequelle ---------------------------------------------------------------
    wire last_byte = (idx_r == nlast_r);
    wire crc_byte  = crc_r & last_byte;             // dieses Byte ist die CRC8

    assign txm_en   = st_fetch & data_r;
    assign txm_par  = par_r;
    assign txm_slot = slot_r;
    assign txm_idx  = idx_r;

    wire [7:0]  crc8;
    wire [15:0] crc16_nc;
    wire [7:0]  src_byte  = data_r ? txm_byte : (crc_byte ? crc8 : hdr_r[7:0]);
    wire        byte_take = st_byte & (~data_r | txm_valid);
    wire        first     = (idx_r == 9'd0);

    // CRC8 ueber alle Bytes ausser dem letzten; init mit dem ersten Byte (docs/abweichungen/ap10.md §3)
    hnap_crc_liquid u_crc (
        .clk        (clk),
        .rst        (rst),
        .init       (byte_take & first),
        .byte_valid (byte_take & crc_r & ~crc_byte),
        .byte_data  (src_byte),
        .crc8       (crc8),
        .crc16      (crc16_nc)
    );

    wire       scr_valid;
    wire [7:0] scr_byte;

    hnap_scrambler u_scr (
        .clk       (clk),
        .rst       (rst),
        .init      (byte_take & first),
        .en        (scr_r),
        .in_valid  (byte_take),
        .in_byte   (src_byte),
        .out_valid (scr_valid),
        .out_byte  (scr_byte)
    );

    assign mon_pre_valid = byte_take;
    assign mon_pre_byte  = src_byte;
    assign mon_enc_valid = st_scr & scr_valid;
    assign mon_enc_byte  = scr_byte;

    // ---- Faltungscodierer -------------------------------------------------------
    wire        enc_ready;
    wire        enc_out_valid;
    wire        enc_out_bit;
    wire [12:0] enc_out_idx;
    wire        enc_out_last_nc;
    wire        enc_busy_nc;
    wire        enc_done;
    wire [12:0] enc_len;
    wire        bit_take = st_bits & enc_ready;

    hnap_conv_enc u_enc (
        .clk       (clk),
        .rst       (rst),
        .punct     (data_r & mcs_r[0]),
        .in_valid  (st_bits),
        .in_ready  (enc_ready),
        .in_bit    (sh_r[7]),
        .in_last   (last_byte & (bit_r == 3'd7)),
        .out_valid (enc_out_valid),
        .out_bit   (enc_out_bit),
        .out_idx   (enc_out_idx),
        .out_last  (enc_out_last_nc),
        .busy      (enc_busy_nc),
        .done      (enc_done),
        .out_len   (enc_len)
    );

    // ---- Ablauf -------------------------------------------------------------------
    always @(posedge clk) begin
        if (rst) begin
            state_r  <= S_IDLE;
            kind_r   <= 3'd0;
            mcs_r    <= 3'd0;
            par_r    <= 1'b0;
            slot_r   <= 2'd0;
            data_r   <= 1'b0;
            crc_r    <= 1'b0;
            scr_r    <= 1'b0;
            hdr_r    <= 40'd0;
            nlast_r  <= 9'd0;
            idx_r    <= 9'd0;
            sh_r     <= 8'd0;
            bit_r    <= 3'd0;
            done     <= 1'b0;
            err      <= 1'b0;
            done_len <= 13'd0;
        end else begin
            done <= 1'b0;
            err  <= 1'b0;

            if (job_take) begin
                if (job_bad) begin
                    done     <= 1'b1;
                    err      <= 1'b1;
                    done_len <= 13'd0;
                end else begin
                    state_r <= S_FETCH;
                    kind_r  <= job_kind;
                    mcs_r   <= job_mcs;
                    par_r   <= job_par;
                    slot_r  <= job_slot;
                    data_r  <= job_data;
                    idx_r   <= 9'd0;
                    case (job_kind)
                        K_DLCTRL: begin
                            hdr_r <= src_assign;            crc_r <= 1'b1; scr_r <= 1'b1; nlast_r <= 9'd5;
                        end
                        K_SYNCINFO: begin
                            hdr_r <= {24'd0, src_syncinfo}; crc_r <= 1'b1; scr_r <= 1'b1; nlast_r <= 9'd2;
                        end
                        K_ULCTRL: begin
                            hdr_r <= {16'd0, src_ulctrl};   crc_r <= 1'b0; scr_r <= 1'b0; nlast_r <= 9'd2;
                        end
                        K_RACH: begin
                            hdr_r <= {24'd0, src_rach};     crc_r <= 1'b1; scr_r <= 1'b0; nlast_r <= 9'd2;
                        end
                        default: begin                      // Datenslot
                            hdr_r <= 40'd0;                 crc_r <= 1'b0; scr_r <= 1'b0;
                            nlast_r <= tbs(job_mcs) - 9'd1;
                        end
                    endcase
                end
            end

            if (st_fetch)
                state_r <= S_BYTE;

            if (byte_take) begin
                state_r <= S_SCR;
                hdr_r   <= {8'd0, hdr_r[39:8]};
            end

            if (st_scr) begin
                sh_r    <= scr_byte;
                bit_r   <= 3'd0;
                state_r <= S_BITS;
            end

            if (bit_take) begin
                sh_r  <= {sh_r[6:0], 1'b0};
                bit_r <= bit_r + 3'd1;
                if (bit_r == 3'd7) begin
                    if (last_byte) begin
                        state_r <= S_FLUSH;
                    end else begin
                        idx_r   <= idx_r + 9'd1;
                        state_r <= S_FETCH;
                    end
                end
            end

            // enc_done kommt einen Takt nach dem letzten Codebit; dessen Schreibzugriff liegt
            // im selben Takt an (w_valid_r), mit done ist der Bitspeicher vollstaendig.
            if (st_flush & enc_done) begin
                done     <= 1'b1;
                done_len <= enc_len;
                state_r  <= S_IDLE;
            end
        end
    end

    // ---- Schreibpfad: Codebit i -> Interleaver-ROM -> einen Takt spaeter Schreiben ------
    assign ilv_en  = enc_out_valid & data_r;
    assign ilv_mcs = mcs_r;
    assign ilv_i   = enc_out_idx[11:0];

    reg        w_valid_r;
    reg        w_bit_r;
    reg [12:0] w_idx_r;

    always @(posedge clk) begin
        if (rst) begin
            w_valid_r <= 1'b0;
            w_bit_r   <= 1'b0;
            w_idx_r   <= 13'd0;
        end else begin
            w_valid_r <= enc_out_valid;
            if (enc_out_valid) begin
                w_bit_r <= enc_out_bit;
                w_idx_r <= enc_out_idx;
            end
        end
    end

    wire        ctl_u   = (kind_r == K_ULCTRL) & slot_r[0];
    wire [13:0] bw_addr = data_r ? {1'b0, slot_r[0], ilv_tab}
                                 : {1'b1, 2'b00, kind_r, ctl_u, w_idx_r[6:0]};

    reg bit_mem [0:16383];

    always @(posedge clk) begin
        if (w_valid_r)
            bit_mem[bw_addr] <= w_bit_r;
    end

    always @(posedge clk) begin
        if (br_en)
            br_bit <= bit_mem[br_addr];
    end

    assign mon_bw_en   = w_valid_r;
    assign mon_bw_addr = bw_addr;
    assign mon_bw_bit  = w_bit_r;
    assign mon_bw_idx  = w_idx_r;

    wire unused_ok = &{1'b0, crc16_nc, enc_out_last_nc, enc_busy_nc, slot_r[1], w_idx_r[12:7]};
endmodule

`default_nettype wire
