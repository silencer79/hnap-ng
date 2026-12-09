// hnap_rx_load.v - Fenster aus dem Ringpuffer laden, mischen, Energie (AP-19, ARCH §5.4/§6.5)
//
// Bitgenaue Nachbildung des Fensterzugriffs von model/hnap_fxp/ringbuf.py (normativ, AP-M1;
// docs/abweichungen/apm1.md A6): RingBuf.window / energy / valid / load mit n = 64.
//   Fenster   = die 64 Abtastwerte mit den Indizes job_end-63 ... job_end (Ende eingeschlossen),
//               Ringadresse = Index[7:0], Ausgabe in zeitlicher Folge = out_idx 0..63.
//   Energie   res_energy = Summe i^2 + q^2 ueber die 64 ROHWERTE, exakt (u38, Vollausschlag 2^37).
//   Mischen   (job_mix_en = 1): theta(t) = (job_theta + job_dtheta * (t - job_nref)) mod 2^32,
//               y = nco.mix_down(x(t), theta(t)); job_theta gilt fuer den Abtastwert job_nref
//               (beliebig weit vor oder hinter dem Fenster, Differenz als s32).
//               job_mix_en = 0: y = x.
//   res_theta_next = (job_theta + job_dtheta * (job_end + 1 - job_nref)) mod 2^32 = Phase des ersten
//               Abtastwerts nach dem Fenster (Kontextzustand fuer das naechste Symbol, ARCH §5.4).
//   res_ok    = 1, wenn jeder der 64 Werte beim Lesen schon geschrieben und noch nicht ueberschrieben
//               war: (t_wr - 1 - t) mod 2^TW <= 255 im Lesetakt. Liegt kein smp_stb zwischen
//               Auftragsannahme und Ende des Kopierens (64 Takte), ist das gleich RingBuf.valid(end).
//               Bei res_ok = 0 wird trotzdem der Speicherinhalt geliefert (wie das Model).
//
// Ergaenzungen nach model/hnap_fxp/rx_frontend.py, load_window (AP-M3), je Auftrag waehlbar:
//   job_norm = 1: Blockexponent e = max(0, 14 - bitlen(ODER ueber |i|, |q| der 64 Rohwerte)), 0..14;
//               gemischt wird x << e (res_exp = e). job_norm = 0: e = 0.
//   job_from_en = 1: gemischt wird nur fuer t >= job_mix_from (Differenz t - job_mix_from als
//               vorzeichenbehaftete TW-bit-Zahl), aeltere Werte bleiben x << e. Die Phase laeuft
//               in jedem Fall ueber alle 64 Werte weiter.
//   job_fft = 1: Ausgabe an hnap_fft64 (out_fft_valid, alle 64 Plaetze, fft_start im Takt des
//               letzten Werts); der Lader wartet vor der Ausgabe auf fft_busy = 0.
//   job_fft = 0: dieselben 64 Werte mit out_raw_valid (z. B. Rohfenster fuer die CFO-Schaetzung),
//               die FFT bleibt unberuehrt.
//
// Ablauf eines Auftrags (Uebernahme bei job_valid & job_ready, job_ready = 1 nur im Ruhezustand):
//   1. Kopieren (65 Takte): die 64 Rohwerte in einen eigenen 64er-Puffer; ODER der Betraege;
//      nebenher theta_start = job_theta + job_dtheta * (job_end - 63 - job_nref) seriell
//      (32 Schiebe-Additionen). Danach ist das Fenster vom Ringpuffer unabhaengig - der Lader ist vom
//      Abtasttakt entkoppelt (docs/abweichungen/ap14.md), smp_stb darf waehrenddessen beliebig kommen.
//   2. ggf. Warten auf fft_busy = 0.
//   3. Ausgabe: je Wert 6 Takte ueber hnap_nco (ein Multiplizierer), Energie auf einem zweiten.
//   4. done (ein Takt) mit res_*; die Ergebnisse bleiben bis zum naechsten done stehen.
// Dauer Uebernahmetakt -> Takt mit done ohne Wartezeit: 454 Takte, datenunabhaengig
// (65 Kopieren + 1 + 64 x 6 + 4; gemessen in tb/ap19, siehe RESULT.md).
`timescale 1ns/1ps
`default_nettype none

module hnap_rx_load #(
    parameter TW       = 32,                // Breite der Abtastindizes, >= 32
    parameter DW       = 24,                // Wortbreite zur FFT (hnap_fft64, Empfang 24), >= 16
    parameter ROM_FILE = "sin1024.hex"      // Sinus-ROM von hnap_nco
) (
    input  wire                 clk,
    input  wire                 rst,        // synchron, aktiv 1
    // Auftrag (VR)
    input  wire                 job_valid,
    output wire                 job_ready,
    input  wire [TW-1:0]        job_end,    // Index des letzten Fensterwerts
    input  wire                 job_fft,
    input  wire                 job_norm,
    input  wire                 job_mix_en,
    input  wire                 job_from_en,
    input  wire [TW-1:0]        job_mix_from,
    input  wire [TW-1:0]        job_nref,
    input  wire [31:0]          job_theta,
    input  wire [31:0]          job_dtheta, // s32
    // Ringpuffer (hnap_rx_ringbuf, Leselatenz 1)
    output wire [7:0]           rb_addr,
    input  wire signed [15:0]   rb_i,
    input  wire signed [15:0]   rb_q,
    input  wire [TW-1:0]        rb_t_wr,
    // Ausgabe
    input  wire                 fft_busy,
    output wire                 out_fft_valid,
    output wire                 out_raw_valid,
    output wire [5:0]           out_idx,
    output wire signed [DW-1:0] out_re,
    output wire signed [DW-1:0] out_im,
    output wire                 fft_start,
    // Ergebnis
    output wire                 busy,
    output reg                  done,
    output reg  [37:0]          res_energy,
    output reg  [3:0]           res_exp,
    output reg                  res_ok,
    output reg  [31:0]          res_theta_next
);
    localparam [2:0] L_IDLE = 3'd0,
                     L_COPY = 3'd1,
                     L_WAIT = 3'd2,
                     L_RUN  = 3'd3,
                     L_DONE = 3'd4;

    reg [2:0]         st_r;
    reg               fft_r;
    reg               norm_r;
    reg               mix_r;
    reg               from_r;
    reg [31:0]        dth_r;
    reg [TW-1:0]      rd_t_r;       // Index des naechsten zu lesenden Ringwerts
    reg [6:0]         ccnt_r;       // Kopierzaehler 0..64
    reg               ok_r;
    reg [15:0]        m_r;          // ODER der Betraege
    (* use_dsp = "no" *)
    reg [31:0]        th_acc_r;     // theta_start (seriell aufgebaut)
    reg [31:0]        mul_a_r;
    reg [31:0]        mul_b_r;
    reg [TW-1:0]      dfrom_r;      // t - job_mix_from des naechsten zu mischenden Werts
    reg [3:0]         e_r;
    reg [6:0]         fcnt_r;       // an den NCO uebergebene Werte 0..64
    reg [5:0]         ocnt_r;       // ausgegebene Werte
    reg [1:0]         es_r;         // Energie-Ablauf
    reg signed [15:0] exi_r;
    reg signed [15:0] exq_r;
    reg signed [31:0] pe_r;
    (* use_dsp = "no" *)
    reg [37:0]        eacc_r;

    reg [31:0]        lbuf [0:63];  // Fensterkopie (verteiltes RAM, asynchron gelesen)

    assign job_ready = (st_r == L_IDLE);
    assign busy      = (st_r != L_IDLE);
    wire   job_acc_w = job_valid & job_ready;

    // ---------------------------------------------------------------- Auftragsannahme
    wire [TW-1:0] start_w = job_end - {{(TW-6){1'b0}}, 6'd63};
    wire [TW-1:0] dn_w    = start_w - job_nref;
    wire [TW-1:0] df_w    = start_w - job_mix_from;

    // ---------------------------------------------------------------- Kopieren
    assign rb_addr = rd_t_r[7:0];
    /* verilator lint_off UNUSEDSIGNAL */
    wire [TW-1:0] age_w    = rb_t_wr - {{(TW-1){1'b0}}, 1'b1} - rd_t_r;   // (t_wr - 1 - t) mod 2^TW
    /* verilator lint_on UNUSEDSIGNAL */
    wire          age_ok_w = (age_w[TW-1:8] == {(TW-8){1'b0}});
    wire [15:0]   abs_i_w  = rb_i[15] ? (~rb_i + 16'd1) : rb_i;           // |-32768| = 32768
    wire [15:0]   abs_q_w  = rb_q[15] ? (~rb_q + 16'd1) : rb_q;

    // e = max(0, 14 - bitlen(m))
    function [3:0] blk_exp;
        input [15:0] m;
        begin
            casez (m)
                16'b1???????????????: blk_exp = 4'd0;
                16'b01??????????????: blk_exp = 4'd0;
                16'b001?????????????: blk_exp = 4'd0;
                16'b0001????????????: blk_exp = 4'd1;
                16'b00001???????????: blk_exp = 4'd2;
                16'b000001??????????: blk_exp = 4'd3;
                16'b0000001?????????: blk_exp = 4'd4;
                16'b00000001????????: blk_exp = 4'd5;
                16'b000000001???????: blk_exp = 4'd6;
                16'b0000000001??????: blk_exp = 4'd7;
                16'b00000000001?????: blk_exp = 4'd8;
                16'b000000000001????: blk_exp = 4'd9;
                16'b0000000000001???: blk_exp = 4'd10;
                16'b00000000000001??: blk_exp = 4'd11;
                16'b000000000000001?: blk_exp = 4'd12;
                16'b0000000000000001: blk_exp = 4'd13;
                default:              blk_exp = 4'd14;
            endcase
        end
    endfunction

    // ---------------------------------------------------------------- NCO
    wire [31:0]        lq_w     = lbuf[fcnt_r[5:0]];
    wire signed [15:0] raw_i_w  = $signed(lq_w[31:16]);
    wire signed [15:0] raw_q_w  = $signed(lq_w[15:0]);
    wire signed [15:0] nco_xi_w = raw_i_w <<< e_r;
    wire signed [15:0] nco_xq_w = raw_q_w <<< e_r;
    wire               nco_iv_w = (st_r == L_RUN) && !fcnt_r[6];
    wire               nco_byp_w = !(mix_r && (!from_r || !dfrom_r[TW-1]));
    wire               nco_rdy_w;
    wire               nco_ov_w;
    wire signed [15:0] nco_yi_w;
    wire signed [15:0] nco_yq_w;
    wire [31:0]        nco_th_w;
    wire               feed_w = nco_iv_w & nco_rdy_w;

    /* verilator lint_off PINCONNECTEMPTY */
    hnap_nco #(.ROM_FILE(ROM_FILE)) u_nco (
        .clk       (clk),
        .rst       (rst),
        .in_set    (feed_w && (fcnt_r == 7'd0)),
        .in_theta  (th_acc_r),
        .dtheta    (dth_r),
        .in_valid  (nco_iv_w),
        .in_ready  (nco_rdy_w),
        .in_up     (1'b0),
        .in_bypass (nco_byp_w),
        .in_i      (nco_xi_w),
        .in_q      (nco_xq_w),
        .out_valid (nco_ov_w),
        .out_i     (nco_yi_w),
        .out_q     (nco_yq_w),
        .out_theta (),
        .out_idx   (),
        .out_sin   (),
        .out_cos   (),
        .theta     (nco_th_w)
    );
    /* verilator lint_on PINCONNECTEMPTY */

    wire out_v_w = nco_ov_w && (st_r == L_RUN);
    assign out_fft_valid = out_v_w & fft_r;
    assign out_raw_valid = out_v_w & ~fft_r;
    assign out_idx       = ocnt_r;
    assign out_re        = {{(DW-16){nco_yi_w[15]}}, nco_yi_w};
    assign out_im        = {{(DW-16){nco_yq_w[15]}}, nco_yq_w};
    assign fft_start     = out_fft_valid && (ocnt_r == 6'd63);

    // ---------------------------------------------------------------- Energie (ein Multiplizierer)
    wire signed [15:0] ea_w = (es_r == 2'd1) ? exi_r : exq_r;
    always @(posedge clk) begin
        pe_r <= ea_w * ea_w;
    end

    // Fensterkopie
    always @(posedge clk) begin
        if (st_r == L_COPY && ccnt_r != 7'd0)
            lbuf[ccnt_r[5:0] - 6'd1] <= {rb_i, rb_q};
    end

    always @(posedge clk) begin
        if (rst) begin
            st_r           <= L_IDLE;
            fft_r          <= 1'b0;
            norm_r         <= 1'b0;
            mix_r          <= 1'b0;
            from_r         <= 1'b0;
            dth_r          <= 32'd0;
            rd_t_r         <= {TW{1'b0}};
            ccnt_r         <= 7'd0;
            ok_r           <= 1'b0;
            m_r            <= 16'd0;
            th_acc_r       <= 32'd0;
            mul_a_r        <= 32'd0;
            mul_b_r        <= 32'd0;
            dfrom_r        <= {TW{1'b0}};
            e_r            <= 4'd0;
            fcnt_r         <= 7'd0;
            ocnt_r         <= 6'd0;
            es_r           <= 2'd0;
            exi_r          <= 16'sd0;
            exq_r          <= 16'sd0;
            eacc_r         <= 38'd0;
            done           <= 1'b0;
            res_energy     <= 38'd0;
            res_exp        <= 4'd0;
            res_ok         <= 1'b0;
            res_theta_next <= 32'd0;
        end else begin
            done <= 1'b0;

            // Energie: es 1 -> xi^2 ins Produktregister, 2 -> xq^2, Summe += xi^2, 3 -> Summe += xq^2
            case (es_r)
                2'd1: es_r <= 2'd2;
                2'd2: begin
                    eacc_r <= eacc_r + {6'd0, pe_r[31:0]};
                    es_r   <= 2'd3;
                end
                2'd3: begin
                    eacc_r <= eacc_r + {6'd0, pe_r[31:0]};
                    es_r   <= 2'd0;
                end
                default: ;
            endcase

            case (st_r)
                L_IDLE: begin
                    if (job_acc_w) begin
                        fft_r    <= job_fft;
                        norm_r   <= job_norm;
                        mix_r    <= job_mix_en;
                        from_r   <= job_from_en;
                        dth_r    <= job_dtheta;
                        rd_t_r   <= start_w;
                        ccnt_r   <= 7'd0;
                        ok_r     <= 1'b1;
                        m_r      <= 16'd0;
                        th_acc_r <= job_theta;
                        mul_a_r  <= job_dtheta;
                        mul_b_r  <= dn_w[31:0];
                        dfrom_r  <= df_w;
                        eacc_r   <= 38'd0;
                        st_r     <= L_COPY;
                    end
                end
                L_COPY: begin
                    // theta_start += dtheta * dn, ein Bit von dn je Takt
                    if (mul_b_r[0])
                        th_acc_r <= th_acc_r + mul_a_r;
                    mul_a_r <= {mul_a_r[30:0], 1'b0};
                    mul_b_r <= {1'b0, mul_b_r[31:1]};
                    if (!ccnt_r[6]) begin               // Adresse von Wert ccnt liegt an
                        if (!age_ok_w)
                            ok_r <= 1'b0;
                        rd_t_r <= rd_t_r + {{(TW-1){1'b0}}, 1'b1};
                    end
                    if (ccnt_r != 7'd0)                 // Wert ccnt-1 liegt am Ringausgang
                        m_r <= m_r | abs_i_w | abs_q_w;
                    if (ccnt_r[6])
                        st_r <= L_WAIT;
                    else
                        ccnt_r <= ccnt_r + 7'd1;
                end
                L_WAIT: begin
                    if (!fft_r || !fft_busy) begin
                        e_r    <= norm_r ? blk_exp(m_r) : 4'd0;
                        fcnt_r <= 7'd0;
                        ocnt_r <= 6'd0;
                        st_r   <= L_RUN;
                    end
                end
                L_RUN: begin
                    if (feed_w) begin
                        exi_r   <= raw_i_w;
                        exq_r   <= raw_q_w;
                        es_r    <= 2'd1;
                        fcnt_r  <= fcnt_r + 7'd1;
                        dfrom_r <= dfrom_r + {{(TW-1){1'b0}}, 1'b1};
                    end
                    if (nco_ov_w) begin
                        ocnt_r <= ocnt_r + 6'd1;
                        if (ocnt_r == 6'd63)
                            st_r <= L_DONE;
                    end
                end
                L_DONE: begin
                    done           <= 1'b1;
                    res_energy     <= eacc_r;
                    res_exp        <= e_r;
                    res_ok         <= ok_r;
                    res_theta_next <= nco_th_w;
                    st_r           <= L_IDLE;
                end
                default: st_r <= L_IDLE;
            endcase
        end
    end
endmodule

`default_nettype wire
