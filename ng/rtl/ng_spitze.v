// ng_spitze.v - Spitzenbegrenzung des HNAP-NG-Senders (Auftrag Kevin 2026-12-03, Stand C4q)
//
// Ort: zwischen hnap_rate_tx (x8, 2,048 MS/s) und dem Uebergabespeicher zum DAC (ng_top). Jede Spitze des Betrags
// ueber der Schwelle wird mit einem bandbegrenzten Impuls (Kern, 81 Abgriffe) auf die Schwelle heruntergezogen; der
// Fehler bleibt damit im Kanal. Bitgenau nach ng/sim/spitze_fest.py (begrenze):
//   m2[n]  = in_i^2 + in_q^2                                (u32)
//   t[n]   = TAFEL[min(m2[n] >> 22, 511)]                   (u16, 16 Bruchbits: 1 - Schwelle/Betrag; 0 = unter der Schwelle)
//   e[n]   = rshr(in[n] * t[n], 16) je Komponente           (rshr(a, s) = (a + 2^(s-1)) >> s, arithmetisch)
//   Gipfel bei n - 1, wenn t[n-1] != 0 und m2[n-1] > m2[n-2] und m2[n-1] >= m2[n].
//   Ein Gipfel belegt den ersten freien der vier Erzeuger mit e[n-1]; ist keiner frei, entfaellt er (cnt_verw).
//   Ein im Schritt s belegter Erzeuger liefert in den Schritten s ... s + 80 e * K[0 ... 80] und ist im Schritt
//   s + 81 wieder frei.
//   out[n] = sat16(in[n - 41] - rshr(Summe der Erzeuger, 15)); vor dem 42. Wert seit dem Ruecksetzen zaehlt in[n - 41]
//   als 0. Laufzeit 41 Abtastwerte (20 us bei 2,048 MS/s).
// Die Tafel (512 x u16, Blockspeicher) schreibt die Software ueber tab_we/tab_addr/tab_data; nach dem Laden des
// Bitstroms ist sie 0 (keine Begrenzung). Der Kern K[0 ... 40] steht in KERN_FILE (K[j] = K[80 - j]).
//
// en = 0: out = in, out_stb einen Takt nach in_stb (ohne Laufzeit in Abtastwerten); der Zustand wird geloescht, die
//   Tafel bleibt. en = 1: out_stb 13 Takte nach in_stb. Abstand zweier in_stb >= 13 Takte (hnap_rate_tx liefert
//   mindestens 16), sonst err_ovr (ein Takt; der Wert wird verworfen).
// Zeitablauf mit en = 1 (T0 = Takt mit in_stb):
//   T1  Quadrate            T2  m2             T3  Tafel lesen, Gipfelentscheid fuer n - 1
//   T4  Erzeuger belegen    T5 ... T8  Erzeuger 0 ... 3: Kern lesen, Zaehler weiterstellen
//   T8 ... T11  Produkte sammeln (Rundungskonstante mit dem ersten)       T12  Ausgabe bilden, Nachbarwerte merken
// Rechenwerke: 6 Multiplizierer (2 Quadrate, 2 fuer e, 2 fuer die Erzeuger mit Akkumulator), 3 Blockspeicher
//   (Tafel 512 x 16, Kern 64 x 16, Verzoegerung 64 x 32).
`timescale 1ns/1ps
`default_nettype none

module ng_spitze #(
    parameter KERN_FILE = "spitze_kern.hex"
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               en,
    input  wire               in_stb,
    input  wire signed [15:0] in_i,
    input  wire signed [15:0] in_q,
    output reg                out_stb,
    output reg  signed [15:0] out_i,
    output reg  signed [15:0] out_q,
    input  wire               tab_we,       // Tafel schreiben (jederzeit)
    input  wire [8:0]         tab_addr,
    input  wire [15:0]        tab_data,
    output wire [15:0]        cnt_gipfel,   // Gipfel mit Erzeuger seit rst (zaehlt um)
    output wire [7:0]         cnt_verw,     // verworfene Gipfel seit rst (saettigt bei 255)
    output reg                err_ovr
);
    localparam [6:0] K_LETZT = 7'd80;
    localparam [6:0] K_MITTE = 7'd40;
    localparam [5:0] VERZ    = 6'd41;

    // ------------------------------------------------------------ Speicher
    (* ram_style = "block" *) reg [15:0] tafel [0:511];
    (* rom_style = "block" *) reg [15:0] kern  [0:63];
    (* ram_style = "block" *) reg [31:0] verz  [0:63];
    integer ii;
    initial begin
        for (ii = 0; ii < 512; ii = ii + 1)
            tafel[ii] = 16'd0;
        for (ii = 0; ii < 64; ii = ii + 1) begin
            kern[ii] = 16'd0;
            verz[ii] = 32'd0;
        end
        $readmemh(KERN_FILE, kern, 0, 40);
    end

    // ------------------------------------------------------------ Register
    wire              srst = rst | ~en;
    reg  [3:0]        ph_r;             // 0 = Ruhe, 1 ... 12 = Takt T1 ... T12 des Schritts
    reg  [5:0]        wptr_r;
    reg  [5:0]        nval_r;           // Werte seit dem Ruecksetzen, saettigt bei 41
    reg               ydv_r;
    reg signed [15:0] yi_r, yq_r;
    reg  [31:0]       yd_r;             // Ausgang des Verzoegerungsspeichers
    reg signed [15:0] ydi_r, ydq_r;
    reg signed [31:0] sqi_r, sqq_r;
    reg  [31:0]       m2_r, m2p_r;
    reg               pk_r, rise_r, risep_r, tnzp_r;
    reg  [15:0]       t_r;              // Ausgang der Tafel
    // tb_r bleibt ein eigenes Register: sonst nimmt die Synthese t_r und tb_r als A-Register in die beiden Multiplizierer,
    // die Tafel verliert ihr Leseregister und wird als verteilter Speicher gebaut (176 LUT, Bau 2026-12-03).
    (* dont_touch = "true" *) reg [15:0] tb_r;
    reg signed [32:0] emi_r, emq_r;
    reg signed [32:0] epi_r, epq_r;
    reg signed [15:0] eppi_r, eppq_r;   // e[n - 1]
    reg signed [15:0] g_ei_r [0:3];
    reg signed [15:0] g_eq_r [0:3];
    reg  [6:0]        g_idx_r [0:3];
    reg  [3:0]        g_act_r;
    reg  [15:0]       k_r;              // Ausgang des Kernspeichers
    reg signed [15:0] k2_r;
    reg signed [15:0] gei_r, geq_r, gei2_r, geq2_r;
    reg signed [31:0] gmi_r, gmq_r;
    reg signed [35:0] acci_r, accq_r;
    reg  [15:0]       cntg_r;
    reg  [7:0]        cntv_r;

    assign cnt_gipfel = cntg_r;
    assign cnt_verw   = cntv_r;

    // ------------------------------------------------------------ Kombinatorik
    wire        go     = in_stb && en && (ph_r == 4'd0);
    wire [5:0]  rptr   = wptr_r - VERZ;
    wire [8:0]  tidx   = m2_r[31] ? 9'd511 : m2_r[30:22];
    wire        ge     = (m2p_r >= m2_r);
    wire [1:0]  gsel   = ph_r[1:0] - 2'd1;                      // T5 ... T8 -> Erzeuger 0 ... 3
    wire        loop   = (ph_r >= 4'd5) && (ph_r <= 4'd8);
    wire [6:0]  kidx   = g_idx_r[gsel];
    wire [6:0]  kfold  = (kidx <= K_MITTE) ? kidx : (K_LETZT - kidx);
    wire        frei   = ~&g_act_r;
    wire [1:0]  fsel   = !g_act_r[0] ? 2'd0 : (!g_act_r[1] ? 2'd1 : (!g_act_r[2] ? 2'd2 : 2'd3));
    wire signed [16:0] tb_s = $signed({1'b0, tb_r});
    wire signed [20:0] ci  = acci_r[35:15];
    wire signed [20:0] cq  = accq_r[35:15];
    wire signed [21:0] di  = $signed({{6{ydi_r[15]}}, ydi_r}) - $signed({ci[20], ci});
    wire signed [21:0] dq  = $signed({{6{ydq_r[15]}}, ydq_r}) - $signed({cq[20], cq});
    wire signed [15:0] si  = (di > 22'sd32767) ? 16'sh7fff : ((di < -22'sd32768) ? -16'sh8000 : di[15:0]);
    wire signed [15:0] sq  = (dq > 22'sd32767) ? 16'sh7fff : ((dq < -22'sd32768) ? -16'sh8000 : dq[15:0]);

    // ------------------------------------------------------------ Speicherzugriff
    always @(posedge clk) begin
        if (tab_we)
            tafel[tab_addr] <= tab_data;
        t_r <= tafel[tidx];
    end
    always @(posedge clk)
        k_r <= kern[kfold[5:0]];
    always @(posedge clk) begin
        if (go) begin
            verz[wptr_r] <= {in_i, in_q};
            yd_r         <= verz[rptr];
        end
    end

    // ------------------------------------------------------------ Rechenwerk (ohne Ruecksetzen: DSP)
    always @(posedge clk) begin
        sqi_r  <= yi_r * yi_r;
        sqq_r  <= yq_r * yq_r;
        m2_r   <= $unsigned(sqi_r) + $unsigned(sqq_r);
        tb_r   <= t_r;
        emi_r  <= yi_r * tb_s;
        emq_r  <= yq_r * tb_s;
        epi_r  <= emi_r + 33'sd32768;
        epq_r  <= emq_r + 33'sd32768;
        k2_r   <= $signed(k_r);
        gei_r  <= g_ei_r[gsel];
        geq_r  <= g_eq_r[gsel];
        gei2_r <= gei_r;
        geq2_r <= geq_r;
        gmi_r  <= k2_r * gei2_r;
        gmq_r  <= k2_r * geq2_r;
        if ((ph_r >= 4'd8) && (ph_r <= 4'd11)) begin
            acci_r <= ((ph_r == 4'd8) ? 36'sd16384 : acci_r) + {{4{gmi_r[31]}}, gmi_r};
            accq_r <= ((ph_r == 4'd8) ? 36'sd16384 : accq_r) + {{4{gmq_r[31]}}, gmq_r};
        end
    end

    // ------------------------------------------------------------ Ablauf
    integer gi;
    always @(posedge clk) begin
        if (rst) begin
            cntg_r <= 16'd0;
            cntv_r <= 8'd0;
        end else if ((ph_r == 4'd4) && pk_r) begin
            if (frei)
                cntg_r <= cntg_r + 16'd1;
            else if (cntv_r != 8'hff)
                cntv_r <= cntv_r + 8'd1;
        end
    end

    always @(posedge clk) begin
        if (srst) begin
            ph_r    <= 4'd0;
            wptr_r  <= 6'd0;
            nval_r  <= 6'd0;
            ydv_r   <= 1'b0;
            yi_r    <= 16'sd0;
            yq_r    <= 16'sd0;
            ydi_r   <= 16'sd0;
            ydq_r   <= 16'sd0;
            m2p_r   <= 32'd0;
            pk_r    <= 1'b0;
            rise_r  <= 1'b0;
            risep_r <= 1'b0;
            tnzp_r  <= 1'b0;
            eppi_r  <= 16'sd0;
            eppq_r  <= 16'sd0;
            g_act_r <= 4'd0;
            for (gi = 0; gi < 4; gi = gi + 1) begin
                g_ei_r[gi]  <= 16'sd0;
                g_eq_r[gi]  <= 16'sd0;
                g_idx_r[gi] <= 7'd0;
            end
            err_ovr <= 1'b0;
            out_stb <= rst ? 1'b0 : in_stb;         // en = 0: durchreichen
            out_i   <= rst ? 16'sd0 : in_i;
            out_q   <= rst ? 16'sd0 : in_q;
        end else begin
            out_stb <= 1'b0;
            err_ovr <= in_stb && (ph_r != 4'd0);

            if (go) begin                                           // T0
                yi_r   <= in_i;
                yq_r   <= in_q;
                wptr_r <= wptr_r + 6'd1;
                ydv_r  <= (nval_r == VERZ);
                if (nval_r != VERZ)
                    nval_r <= nval_r + 6'd1;
                ph_r   <= 4'd1;
            end else if (ph_r == 4'd12) begin
                ph_r   <= 4'd0;
            end else if (ph_r != 4'd0) begin
                ph_r   <= ph_r + 4'd1;
            end

            if (ph_r == 4'd1) begin                                 // T1: Wert aus dem Verzoegerungsspeicher
                ydi_r <= ydv_r ? $signed(yd_r[31:16]) : 16'sd0;
                ydq_r <= ydv_r ? $signed(yd_r[15:0])  : 16'sd0;
            end
            if (ph_r == 4'd3) begin                                 // T3: Gipfel bei n - 1?
                pk_r   <= tnzp_r && risep_r && ge;
                rise_r <= !ge;
            end
            if ((ph_r == 4'd4) && pk_r && frei) begin               // T4: Erzeuger belegen
                g_ei_r[fsel]  <= eppi_r;
                g_eq_r[fsel]  <= eppq_r;
                g_idx_r[fsel] <= 7'd0;
                g_act_r[fsel] <= 1'b1;
            end
            if (loop && g_act_r[gsel]) begin                        // T5 ... T8: Zaehler weiter, am Ende frei
                if (kidx == K_LETZT) begin
                    g_act_r[gsel] <= 1'b0;
                    g_ei_r[gsel]  <= 16'sd0;
                    g_eq_r[gsel]  <= 16'sd0;
                    g_idx_r[gsel] <= 7'd0;
                end else begin
                    g_idx_r[gsel] <= kidx + 7'd1;
                end
            end
            if (ph_r == 4'd12) begin                                // T12: Ausgabe, Nachbarwerte merken
                out_stb <= 1'b1;
                out_i   <= si;
                out_q   <= sq;
                m2p_r   <= m2_r;
                risep_r <= rise_r;
                tnzp_r  <= (tb_r != 16'd0);
                eppi_r  <= epi_r[31:16];
                eppq_r  <= epq_r[31:16];
            end
        end
    end

    wire unused_ok = &{1'b0, epi_r[32], epi_r[15:0], epq_r[32], epq_r[15:0], acci_r[14:0], accq_r[14:0], kfold[6],
                       di[21:16], dq[21:16]};
endmodule

`default_nettype wire
