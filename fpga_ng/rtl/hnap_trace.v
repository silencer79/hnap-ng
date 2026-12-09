// hnap_trace.v - TRACE: waehlbarer Abgriff der Empfangskette als Pakete in die RXQ (AP-32,
// ARCH §6.7, §8.2 TRACE_SEL, §8.3 type 14; Einzelheiten docs/abweichungen/ap32.md §5)
//
// TRACE_SEL[2:0] = k waehlt den Abgriff und ist das Feld kind des Pakets (ARCH §8.3):
//     0 aus   1 Softbits (1 Byte je Element)   2 Zellen {I[31:16], Q[15:0]} s16.13
//     3 Sync-Metriken   4 Pilot-Fit   (2...4: ein 32-bit-Wort je Element, niederwertiges Byte
//     zuerst)   5...7 aus.   TRACE_SEL[7:3] reserviert (ohne Wirkung).
//
// Abgriff k (reine Beobachtung, kein Gegendruck, hoechstens ein Element je Takt): tK_valid mit
// tK_data ist ein Element; tK_first = 1 beim ersten, tK_last = 1 beim letzten Element einer
// Einheit (Kanal, Symbol, Ereignis; first und last duerfen zusammenfallen). tK_meta =
// {userid[3:0], mcs[2:0], slot[1:0]} gilt mit dem ersten Element, ebenso frame/sf (RX-Zeitbasis)
// und t_abs.
//
// Je Einheit ein Paket ueber hnap_rxq_pack (Format ARCH §8.3):
//   W0  type = 14, userid/mcs aus tK_meta, crc_ok = 0, len = Bytes der Einheit
//   W1  frame, sf, slot aus tK_meta, kind = k, parity = sf[0], flags:
//         [0] lost  vor dieser Einheit sind Einheiten verworfen worden (W3[31:16] > 0)
//         [1] trunc die Einheit war laenger als der Puffer (4095 Bytes bzw. 1023 Worte); das
//                   Paket enthaelt ihren Anfang
//   W2  t_abs[31:0] beim ersten Element (statt cfo)
//   W3  [31:16] Zahl der seit dem vorigen Paket verworfenen Einheiten (saettigend),
//       [15:0]  laufende Nummer der Einheit seit der letzten Aenderung von TRACE_SEL (auch die
//               verworfenen zaehlen)
// Aufgezeichnet wird ab einem tK_first. Eine Einheit, die beginnt, waehrend der Puffer noch
// ausgegeben wird, wird verworfen (gezaehlt); ein tK_first mitten in einer Einheit beginnt eine
// neue, die angefangene zaehlt als verworfen. Eine Aenderung von TRACE_SEL bricht eine laufende
// Aufzeichnung ab (nicht gezaehlt) und setzt Nummer und Verlustzaehler auf 0; eine laufende
// Ausgabe wird zu Ende gefuehrt.
// Ausgang: Worte an die RXQ (rxq_wr_*; die Zusammenfuehrung mit anderen Erzeugern macht
// hnap_top paketweise). busy = Puffer belegt (Aufzeichnung oder Ausgabe).
// Speicher: 1024 x 32 bit (ein Block-RAM). Kein smp_stb.
`timescale 1ns/1ps
`default_nettype none

module hnap_trace (
    input  wire        clk,
    input  wire        rst,             // synchron, aktiv 1
    input  wire [7:0]  trace_sel,
    input  wire [31:0] t_abs,           // untere 32 bit
    input  wire [15:0] frame,           // RX-Zeitbasis
    input  wire [2:0]  sf,

    input  wire        t1_valid,        // Softbits
    input  wire        t1_first,
    input  wire        t1_last,
    input  wire [7:0]  t1_data,
    input  wire [8:0]  t1_meta,
    input  wire        t2_valid,        // Zellen
    input  wire        t2_first,
    input  wire        t2_last,
    input  wire [31:0] t2_data,
    input  wire [8:0]  t2_meta,
    input  wire        t3_valid,        // Sync-Metriken
    input  wire        t3_first,
    input  wire        t3_last,
    input  wire [31:0] t3_data,
    input  wire [8:0]  t3_meta,
    input  wire        t4_valid,        // Pilot-Fit
    input  wire        t4_first,
    input  wire        t4_last,
    input  wire [31:0] t4_data,
    input  wire [8:0]  t4_meta,

    output wire        rxq_wr_valid,
    input  wire        rxq_wr_ready,
    output wire [31:0] rxq_wr_data,
    output wire        rxq_wr_last,
    output wire        busy
);
    // ------------------------------------------------------------------ Abgriff waehlen
    wire [2:0] k = trace_sel[2:0];
    reg        e_valid;
    reg        e_first;
    reg        e_last;
    reg [31:0] e_data;
    reg [8:0]  e_meta;

    always @* begin
        case (k)
            3'd1:    begin e_valid = t1_valid; e_first = t1_first; e_last = t1_last;
                           e_data = {24'd0, t1_data}; e_meta = t1_meta; end
            3'd2:    begin e_valid = t2_valid; e_first = t2_first; e_last = t2_last;
                           e_data = t2_data; e_meta = t2_meta; end
            3'd3:    begin e_valid = t3_valid; e_first = t3_first; e_last = t3_last;
                           e_data = t3_data; e_meta = t3_meta; end
            3'd4:    begin e_valid = t4_valid; e_first = t4_first; e_last = t4_last;
                           e_data = t4_data; e_meta = t4_meta; end
            default: begin e_valid = 1'b0; e_first = 1'b0; e_last = 1'b0;
                           e_data = 32'd0; e_meta = 9'd0; end
        endcase
    end

    // ------------------------------------------------------------------ Aufzeichnung
    localparam [1:0] C_WAIT = 2'd0, C_CAP = 2'd1, C_OUT = 2'd2;
    reg  [1:0]  cst_r;
    reg  [2:0]  k_r;                // Auswahl, zu der Nummer/Verlust gehoeren
    reg  [12:0] nb_r;               // Bytes im Puffer
    reg         trunc_r;
    reg  [15:0] seq_r;              // Nummer der naechsten Einheit
    reg  [15:0] lost_r;             // seit dem letzten Paket verworfene Einheiten
    // Kopf der aufgezeichneten Einheit
    reg  [8:0]  h_meta_r;
    reg  [15:0] h_frame_r;
    reg  [2:0]  h_sf_r;
    reg  [31:0] h_t_r;
    reg  [15:0] h_seq_r;
    reg  [15:0] h_lost_r;
    reg  [2:0]  h_kind_r;
    reg  [11:0] h_len_r;
    reg         h_trunc_r;

    wire        sel_chg = (k != k_r);
    wire        on      = (k >= 3'd1) && (k <= 3'd4);
    wire        bytew   = (k == 3'd1);
    wire        start   = on && !sel_chg && e_valid && e_first;
    wire        out_done;
    // Platz fuer ein weiteres Element (len <= 4095)
    wire        room    = bytew ? (nb_r < 13'd4095) : (nb_r < 13'd4092);

    // Puffer: Byteweise (Softbits) oder wortweise
    reg  [31:0] buf_m [0:1023];
    reg  [3:0]  w_be;
    reg  [9:0]  w_a;
    reg  [31:0] w_d;
    wire [12:0] nb0    = start ? 13'd0 : nb_r;
    wire        do_wr  = on && !sel_chg && e_valid && ((cst_r == C_CAP && !e_first) || (start && cst_r != C_OUT))
                         && ((cst_r == C_CAP && !e_first) ? room : 1'b1);

    always @* begin
        w_a  = nb0[11:2];
        w_d  = bytew ? {4{e_data[7:0]}} : e_data;
        w_be = 4'h0;
        if (do_wr) begin
            if (bytew) begin
                case (nb0[1:0])
                    2'd0:    w_be = 4'b0001;
                    2'd1:    w_be = 4'b0010;
                    2'd2:    w_be = 4'b0100;
                    default: w_be = 4'b1000;
                endcase
            end else begin
                w_be = 4'b1111;
            end
        end
    end

    reg  [9:0]  r_a;
    reg  [31:0] r_d;
    always @(posedge clk) begin
        if (w_be[0]) buf_m[w_a][7:0]   <= w_d[7:0];
        if (w_be[1]) buf_m[w_a][15:8]  <= w_d[15:8];
        if (w_be[2]) buf_m[w_a][23:16] <= w_d[23:16];
        if (w_be[3]) buf_m[w_a][31:24] <= w_d[31:24];
        r_d <= buf_m[r_a];
    end

    wire [12:0] nb_inc = bytew ? 13'd1 : 13'd4;

    always @(posedge clk) begin
        if (rst) begin
            cst_r     <= C_WAIT;
            k_r       <= 3'd0;
            nb_r      <= 13'd0;
            trunc_r   <= 1'b0;
            seq_r     <= 16'd0;
            lost_r    <= 16'd0;
            h_meta_r  <= 9'd0;
            h_frame_r <= 16'd0;
            h_sf_r    <= 3'd0;
            h_t_r     <= 32'd0;
            h_seq_r   <= 16'd0;
            h_lost_r  <= 16'd0;
            h_kind_r  <= 3'd0;
            h_len_r   <= 12'd0;
            h_trunc_r <= 1'b0;
        end else begin
            k_r <= k;
            if (sel_chg) begin
                seq_r  <= 16'd0;
                lost_r <= 16'd0;
                if (cst_r == C_CAP)
                    cst_r <= C_WAIT;
            end else begin
                case (cst_r)
                    C_WAIT: begin
                        if (start) begin
                            h_meta_r  <= e_meta;
                            h_frame_r <= frame;
                            h_sf_r    <= sf;
                            h_t_r     <= t_abs;
                            h_seq_r   <= seq_r;
                            h_kind_r  <= k;
                            seq_r     <= seq_r + 16'd1;
                            trunc_r   <= 1'b0;
                            nb_r      <= nb_inc;
                            cst_r     <= e_last ? C_OUT : C_CAP;
                            if (e_last) begin
                                h_len_r   <= nb_inc[11:0];
                                h_trunc_r <= 1'b0;
                                h_lost_r  <= lost_r;
                                lost_r    <= 16'd0;
                            end
                        end
                    end
                    C_CAP: begin
                        if (start) begin                    // neue Einheit: angefangene verworfen
                            h_meta_r  <= e_meta;
                            h_frame_r <= frame;
                            h_sf_r    <= sf;
                            h_t_r     <= t_abs;
                            h_seq_r   <= seq_r;
                            seq_r     <= seq_r + 16'd1;
                            lost_r    <= (lost_r == 16'hFFFF) ? lost_r : lost_r + 16'd1;
                            trunc_r   <= 1'b0;
                            nb_r      <= nb_inc;
                            if (e_last) begin
                                h_len_r   <= nb_inc[11:0];
                                h_trunc_r <= 1'b0;
                                h_lost_r  <= (lost_r == 16'hFFFF) ? lost_r : lost_r + 16'd1;
                                lost_r    <= 16'd0;
                                cst_r     <= C_OUT;
                            end
                        end else if (e_valid && on) begin
                            if (room)
                                nb_r <= nb_r + nb_inc;
                            else
                                trunc_r <= 1'b1;
                            if (e_last) begin
                                h_len_r   <= room ? (nb_r[11:0] + nb_inc[11:0]) : nb_r[11:0];
                                h_trunc_r <= trunc_r || !room;
                                h_lost_r  <= lost_r;
                                lost_r    <= 16'd0;
                                cst_r     <= C_OUT;
                            end
                        end
                    end
                    C_OUT: begin
                        if (start) begin                    // waehrend der Ausgabe: verwerfen
                            seq_r  <= seq_r + 16'd1;
                            lost_r <= (lost_r == 16'hFFFF) ? lost_r : lost_r + 16'd1;
                        end
                        if (out_done)
                            cst_r <= C_WAIT;
                    end
                    default: cst_r <= C_WAIT;
                endcase
            end
            // Ausgabe laeuft auch bei sel_chg zu Ende
            if (sel_chg && cst_r == C_OUT && out_done)
                cst_r <= C_WAIT;
        end
    end

    // ------------------------------------------------------------------ Ausgabe ueber hnap_rxq_pack
    localparam [2:0] O_IDLE = 3'd0, O_HDR = 3'd1, O_RD = 3'd2, O_LD = 3'd3, O_BY = 3'd4, O_END = 3'd5;
    reg  [2:0]  ost_r;
    reg  [11:0] oj_r;               // naechstes Byte
    reg  [31:0] ow_r;               // aktuelles Wort
    wire        hdr_ready;
    wire        b_ready;
    wire        hdr_valid = (ost_r == O_HDR);
    wire        b_valid   = (ost_r == O_BY);
    reg  [7:0]  b_data;

    always @* begin
        case (oj_r[1:0])
            2'd0:    b_data = ow_r[7:0];
            2'd1:    b_data = ow_r[15:8];
            2'd2:    b_data = ow_r[23:16];
            default: b_data = ow_r[31:24];
        endcase
        r_a = oj_r[11:2];
    end

    assign out_done = (ost_r == O_END);
    assign busy     = (cst_r != C_WAIT);

    always @(posedge clk) begin
        if (rst) begin
            ost_r <= O_IDLE;
            oj_r  <= 12'd0;
            ow_r  <= 32'd0;
        end else begin
            case (ost_r)
                O_IDLE: if (cst_r == C_OUT) begin
                            oj_r  <= 12'd0;
                            ost_r <= O_HDR;
                        end
                O_HDR:  if (hdr_ready)
                            ost_r <= (h_len_r == 12'd0) ? O_END : O_RD;
                O_RD:   ost_r <= O_LD;              // r_a liegt an, r_d im naechsten Takt
                O_LD:   begin
                            ow_r  <= r_d;
                            ost_r <= O_BY;
                        end
                O_BY:   if (b_ready) begin
                            oj_r <= oj_r + 12'd1;
                            if (oj_r + 12'd1 == h_len_r)
                                ost_r <= O_END;
                            else if (oj_r[1:0] == 2'd3)
                                ost_r <= O_RD;
                        end
                O_END:  ost_r <= O_IDLE;            // ein Takt, cst_r -> C_WAIT
                default: ost_r <= O_IDLE;
            endcase
        end
    end

    hnap_rxq_pack u_pack (
        .clk(clk), .rst(rst),
        .hdr_valid(hdr_valid), .hdr_ready(hdr_ready),
        .h_type(4'd14), .h_userid(h_meta_r[8:5]), .h_mcs(h_meta_r[4:2]), .h_crc_ok(1'b0),
        .h_len(h_len_r), .h_frame(h_frame_r), .h_sf(h_sf_r), .h_slot(h_meta_r[1:0]),
        .h_kind(h_kind_r), .h_parity(h_sf_r[0]), .h_flags({5'd0, h_trunc_r, h_lost_r != 16'd0}),
        .h_cfo(h_t_r), .h_timing(h_lost_r), .h_rssi_e_hi(h_seq_r),
        .b_valid(b_valid), .b_ready(b_ready), .b_data(b_data),
        .wr_valid(rxq_wr_valid), .wr_ready(rxq_wr_ready), .wr_data(rxq_wr_data), .wr_last(rxq_wr_last)
    );

    wire unused_ok = &{1'b0, trace_sel[7:3], nb0[12]};
endmodule

`default_nettype wire
