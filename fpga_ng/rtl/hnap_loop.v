// hnap_loop.v - interne Schleife TX -> RX bei 256 kS/s (AP-32, ARCH §6.7, §6.3 hnap_nco)
//
//   TX-Abtastwert -> Verzoegerung -> Pegel (Rechtsschieben) -> CFO-Dreher -> Rauschen -> RX-Eingang
//
// Normativ: model/hnap_fxp/loop.py (Ebene B); der Dreher darin ist nco.mix_up aus
// model/hnap_fxp/nco.py (AP-M1), hier eine eigene hnap_nco-Instanz mit in_up = 1 (1 DSP48).
// x[n] = n-ter TX-Abtastwert seit tb_valid = 1 (tx_stb + tx_i/q von hnap_dbg_ring, je tb_stb einer),
// y[m] = RX-Abtastwert m (rx_i/q, von hnap_dbg_ring mit dem Strobe von Abtastwert m uebernommen).
// Nach jedem x[n] wird y[n+1] berechnet; y[0] = 0. Mit den Registerwerten, die bei der
// Uebernahme von x[n] anliegen (D = max(LOOP_DELAY, 1), sh = LOOP_GAIN[3:0], L = LOOP_GAIN[15:8],
// c = LOOP_CFO):
//   v      = x[n + 1 - D], falls n + 1 >= D, sonst 0
//   g      = sh = 0 ? v : (v + 2^(sh-1)) >> sh       (je Komponente, arithmetisch: halb aufrunden)
//   r      = c = 0 ? g : nco.mix_up(g, theta)         (Dreher umgangen bei c = 0)
//   theta' = (theta + c) mod 2^32                     (theta = 0 bei tb_valid = 0)
//   s'     = xorshift32(s): s ^= s << 13; s ^= s >> 17; s ^= s << 5   (s = 0x12345678 bei
//            tb_valid = 0; ein Schritt je berechnetem Abtastwert, auch bei L = 0)
//   ni, nq = s'[31:16], s'[15:0] als s16;   nz = (n* * L) >> 10 (arithmetisch, abrunden)
//   y[n+1] = sat16(r + nz)
// Die Verzoegerung ist damit fuer LOOP_DELAY = 1...4095 exakt LOOP_DELAY Abtastwerte. 0 ist nicht
// darstellbar (der TX-Wert x[n] entsteht erst nach tb_stb von n, der RX-Wert y[n] wird schon mit
// dem Strobe davor uebernommen) und wirkt wie 1. Rauschen: gleichverteilt, sigma = 18,47 * L LSB
// je Komponente (L = 0: aus).
// Registeraenderungen wirken ab dem naechsten berechneten Abtastwert; der Dreher laeuft stetig
// weiter (kein Phasensprung bei Aenderung von c). tb_valid = 0 setzt Fuellstand, Phase, Rauschen
// und Ausgang zurueck; der Verzoegerungsspeicher selbst wird nicht geloescht (ungeschriebene
// Plaetze werden ueber den Fuellstand ausgeblendet).
// Zeit: y[n+1] steht 10 Takte nach tx_stb von x[n] (Vertrag: >= 128 Takte je Abtastwert,
// ARCH §4.2). Kommt tx_stb, waehrend noch gerechnet wird: err_budget, der Wert wird verworfen.
// Speicher: 4096 x 32 bit (Block-RAM), Rauschprodukt seriell (kein DSP).
`timescale 1ns/1ps
`default_nettype none

module hnap_loop #(
    parameter ROM_FILE = "sin1024.hex"
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               tb_valid,
    input  wire               tx_stb,
    input  wire signed [15:0] tx_i,
    input  wire signed [15:0] tx_q,
    input  wire [11:0]        loop_delay,   // LOOP_DELAY
    input  wire [31:0]        loop_cfo,     // LOOP_CFO, s32
    input  wire [15:0]        loop_gain,    // LOOP_GAIN: [3:0] Rechtsschieben, [15:8] Rauschpegel
    output reg  signed [15:0] rx_i,
    output reg  signed [15:0] rx_q,
    output reg                err_budget
);
    localparam [31:0] XS_SEED = 32'h1234_5678;
    localparam [2:0]  S_IDLE = 3'd0, S_RD = 3'd1, S_GAIN = 3'd2, S_WAIT = 3'd3, S_OUT = 3'd4;

    wire lrst = rst || !tb_valid;

    // ------------------------------------------------------------------ Verzoegerungsspeicher
    reg  [31:0] mem [0:4095];
    reg  [31:0] mem_rd_r;
    reg  [11:0] wa_r;               // Schreibadresse = n mod 4096
    reg  [11:0] ra_r;
    reg  [12:0] nfill_r;            // geschriebene Abtastwerte, saettigend bei 4096
    reg         vld_r;              // x[n + 1 - D] existiert
    reg  [2:0]  st_r;
    wire        take = tx_stb && (st_r == S_IDLE) && !lrst;

    always @(posedge clk) begin
        if (take)
            mem[wa_r] <= {tx_i, tx_q};
        mem_rd_r <= mem[ra_r];
    end

    // ------------------------------------------------------------------ Parameter je Abtastwert
    wire [11:0] d_eff  = (loop_delay == 12'd0) ? 12'd1 : loop_delay;
    wire [12:0] nf_new = nfill_r[12] ? nfill_r : (nfill_r + 13'd1);
    reg  [3:0]  sh_r;
    reg  [7:0]  lvl_r;
    reg  [31:0] cfo_r;
    reg  [31:0] xs_r;               // xorshift32
    wire [31:0] xs_nx;

    function [31:0] xs_step;
        input [31:0] s;
        reg   [31:0] a, b;
        begin
            a       = s ^ (s << 13);
            b       = a ^ (a >> 17);
            xs_step = b ^ (b << 5);
        end
    endfunction

    assign xs_nx = xs_step(xs_r);

    function signed [15:0] sat16;
        input signed [16:0] v;
        begin
            if (v > 17'sd32767)
                sat16 = 16'sh7fff;
            else if (v < -17'sd32768)
                sat16 = 16'sh8000;
            else
                sat16 = v[15:0];
        end
    endfunction

    // ------------------------------------------------------------------ CFO-Dreher
    wire               nco_go = (st_r == S_GAIN);
    wire               nco_rdy;
    wire               nco_ov;
    wire signed [15:0] nco_i;
    wire signed [15:0] nco_q;
    // Pegel: (v + 2^(sh-1)) >> sh, halb aufrunden, arithmetisch (sh = 0: v); |Ergebnis| <= 2^15
    wire signed [16:0] g_rnd = (sh_r == 4'd0) ? 17'sd0 : (17'sd1 <<< (sh_r - 4'd1));
    wire signed [16:0] g_ti  = ($signed({mem_rd_r[31], mem_rd_r[31:16]}) + g_rnd) >>> sh_r;
    wire signed [16:0] g_tq  = ($signed({mem_rd_r[15], mem_rd_r[15:0]}) + g_rnd) >>> sh_r;
    wire signed [15:0] g_i   = vld_r ? g_ti[15:0] : 16'sd0;
    wire signed [15:0] g_q   = vld_r ? g_tq[15:0] : 16'sd0;
    wire [31:0]        nco_theta_unused;
    wire [31:0]        nco_oth_unused;
    wire [9:0]         nco_idx_unused;
    wire signed [15:0] nco_sin_unused;
    wire signed [15:0] nco_cos_unused;

    hnap_nco #(.ROM_FILE(ROM_FILE)) u_nco (
        .clk(clk), .rst(rst),
        .in_set(lrst), .in_theta(32'd0), .dtheta(cfo_r),
        .in_valid(nco_go), .in_ready(nco_rdy),
        .in_up(1'b1), .in_bypass(cfo_r == 32'd0),
        .in_i(g_i), .in_q(g_q),
        .out_valid(nco_ov), .out_i(nco_i), .out_q(nco_q),
        .out_theta(nco_oth_unused), .out_idx(nco_idx_unused),
        .out_sin(nco_sin_unused), .out_cos(nco_cos_unused),
        .theta(nco_theta_unused)
    );

    // ------------------------------------------------------------------ Rauschprodukt (seriell)
    reg  signed [15:0] ni_r;
    reg  signed [15:0] nq_r;
    reg  signed [23:0] pi_r;
    reg  signed [23:0] pq_r;
    reg  [3:0]         mk_r;        // Schritt 0..7, 8 = fertig
    wire signed [23:0] ni_sh = {{8{ni_r[15]}}, ni_r} <<< mk_r[2:0];
    wire signed [23:0] nq_sh = {{8{nq_r[15]}}, nq_r} <<< mk_r[2:0];
    wire signed [23:0] nz_i  = pi_r >>> 10;
    wire signed [23:0] nz_q  = pq_r >>> 10;
    reg                nco_done_r;
    reg  signed [15:0] r_i_r;
    reg  signed [15:0] r_q_r;

    always @(posedge clk) begin
        if (lrst) begin
            st_r       <= S_IDLE;
            wa_r       <= 12'd0;
            ra_r       <= 12'd0;
            nfill_r    <= 13'd0;
            vld_r      <= 1'b0;
            sh_r       <= 4'd0;
            lvl_r      <= 8'd0;
            cfo_r      <= 32'd0;
            xs_r       <= XS_SEED;
            ni_r       <= 16'sd0;
            nq_r       <= 16'sd0;
            pi_r       <= 24'sd0;
            pq_r       <= 24'sd0;
            mk_r       <= 4'd8;
            nco_done_r <= 1'b0;
            r_i_r      <= 16'sd0;
            r_q_r      <= 16'sd0;
            rx_i       <= 16'sd0;
            rx_q       <= 16'sd0;
            err_budget <= 1'b0;
        end else begin
            err_budget <= tx_stb && (st_r != S_IDLE);
            // serielles Produkt n* x L
            if (!mk_r[3]) begin
                if (lvl_r[mk_r[2:0]]) begin
                    pi_r <= pi_r + ni_sh;
                    pq_r <= pq_r + nq_sh;
                end
                mk_r <= mk_r + 4'd1;
            end
            if (nco_ov) begin
                nco_done_r <= 1'b1;
                r_i_r      <= nco_i;
                r_q_r      <= nco_q;
            end
            case (st_r)
                S_IDLE: begin
                    if (take) begin
                        wa_r    <= wa_r + 12'd1;
                        ra_r    <= wa_r + 12'd1 - d_eff;
                        nfill_r <= nf_new;
                        vld_r   <= ({4'd0, nf_new} >= {5'd0, d_eff});
                        sh_r    <= loop_gain[3:0];
                        lvl_r   <= loop_gain[15:8];
                        cfo_r   <= loop_cfo;
                        st_r    <= S_RD;
                    end
                end
                S_RD: begin                 // Speicher liest ra_r
                    st_r <= S_GAIN;
                end
                S_GAIN: begin               // mem_rd_r gueltig; Auftrag an den Dreher (nco_rdy = 1)
                    xs_r       <= xs_nx;
                    ni_r       <= $signed(xs_nx[31:16]);
                    nq_r       <= $signed(xs_nx[15:0]);
                    pi_r       <= 24'sd0;
                    pq_r       <= 24'sd0;
                    mk_r       <= 4'd0;
                    nco_done_r <= 1'b0;
                    st_r       <= S_WAIT;
                end
                S_WAIT: begin
                    if (nco_done_r && mk_r[3])
                        st_r <= S_OUT;
                end
                S_OUT: begin
                    rx_i <= sat16({r_i_r[15], r_i_r} + nz_i[16:0]);
                    rx_q <= sat16({r_q_r[15], r_q_r} + nz_q[16:0]);
                    st_r <= S_IDLE;
                end
                default: st_r <= S_IDLE;
            endcase
        end
    end

    wire unused_ok = &{1'b0, nco_rdy, nco_theta_unused, nco_oth_unused, nco_idx_unused, nco_sin_unused,
                       nco_cos_unused, nz_i[23:17], nz_q[23:17], loop_gain[7:4],
                       g_ti[16], g_tq[16]};
endmodule

`default_nettype wire
