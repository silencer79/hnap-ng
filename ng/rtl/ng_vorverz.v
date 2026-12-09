// ng_vorverz.v - Vorverzerrung des HNAP-NG-Senders (Auftrag Kevin 2026-12-04, Stand C4r)
//
// Ort: zwischen ng_spitze und dem Übergabespeicher zum DAC (ng_top), bei 2,048 MS/s; das letzte Glied vor dem Wandler.
// Eine Tafel Verstärkung(Betrag) gleicht die Krümmung der Endstufe aus (ng/fpga/c4r_naht.md §2). Bitgenau nach
// ng/sim/vorverz_fest.py (vorverz):
//   m2  = in_i^2 + in_q^2                                   (u32)
//   idx = min(m2 >> 21, 511)
//   (gr, gi) = TAFEL[idx]                                   (je s16 mit 14 Bruchbits, 16384 = 1,0)
//   p_i = in_i*gr - in_q*gi + 8192 ;  p_q = in_i*gi + in_q*gr + 8192
//   out = sat16(p >>> 14)                                   (arithmetisch, abrunden; sat16 begrenzt auf -32768 ... 32767)
// Die Tafel (512 x 32 bit, [31:16] gr, [15:0] gi, Blockspeicher) schreibt die Software über tab_we/tab_addr/tab_data
// (ein Takt je Wort; im Betrieb mit en = 0); nach dem Laden des Bitstroms steht in jedem Wort 16384 / 0 (Einheit,
// out = in). rst ändert die Tafel nicht.
//
// en = 0: out_stb/out_i/out_q = in_stb/in_i/in_q kombinatorisch, ohne Verzug (exakt wie ohne Baustein); kein Wert tritt
//   in die Pipeline ein, sie läuft leer, sat bleibt 0. en = 1: out_stb LAT = 7 Takte nach in_stb; jeder Takt darf einen
//   Wert bringen (durchgehende Pipeline ohne Halt). en nur umschalten, wenn kein Wert unterwegs ist.
// sat: wird 1, sobald ein Ausgangswert mit en = 1 an den Anschlag lief (sat16 griff in i oder q), und bleibt 1 bis
//   sat_clr, rst oder en = 0. Fällt ein Anschlag in den Takt von sat_clr, gewinnt der Anschlag (kein Ereignis geht
//   verloren).
// Komplexes Produkt mit drei Multiplizierern, die Differenzen in den Voraddierern der DSP-Blöcke:
//   c = (in_i - in_q)*gi + 8192 ;  p_i = (gr - gi)*in_i + c ;  p_q = (gr + gi)*in_q + c
// Zeitablauf mit en = 1 (T0 = Takt mit in_stb; "->" = Register an der Taktflanke):
//   T0 -> T1  Quadrate (DSP 1, 2: M)                T1 -> T2  m2 (DSP 2: P, Summe über die Kaskade)
//   T2 -> T3  Tafel lesen (Index aus m2)             T3 -> T4  Leseregister tb_r; in_i - in_q (DSP C: AD)
//   T4 -> T5  (in_i - in_q)*gi (DSP C: M); gr - gi, gr + gi (DSP R, I: AD)
//   T5 -> T6  c (DSP C: P); (gr - gi)*in_i, (gr + gi)*in_q (DSP R, I: M)
//   T6 -> T7  p_i, p_q (DSP R, I: P, c am C-Eingang) T7  Begrenzung und Auswahl nach en (kombinatorisch), out_stb
// Rechenwerke: 5 DSP48 (alle Addierer in den DSP-Blöcken), 1 RAMB18 (Tafel 512 x 32). Verzögerungen sind Flipflops
// (shreg_extract = "no"); LUT nur für den Index (Kappung bei 511), die Begrenzung samt Auswahl nach en und sat.
// p_q kann 2^31 erreichen (in = gr = gi = -32768: 2^30 + 2^30 + 8192), deshalb p mit 33 bit.
`timescale 1ns/1ps
`default_nettype none

module ng_vorverz (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               en,           // 0: out = in, kombinatorisch, ohne Verzug
    input  wire               in_stb,
    input  wire signed [15:0] in_i,
    input  wire signed [15:0] in_q,
    output wire               out_stb,
    output wire signed [15:0] out_i,
    output wire signed [15:0] out_q,
    input  wire               tab_we,       // Tafel schreiben, ein Takt je Wort
    input  wire [8:0]         tab_addr,
    input  wire [31:0]        tab_data,     // [31:16] gr, [15:0] gi, je s16 mit 14 Bruchbits (16384 = 1,0)
    input  wire               sat_clr,      // ein Takt: sat löschen
    output reg                sat           // merkt sich: Ausgang lief an den Anschlag (nur mit en = 1)
);
    localparam integer LAT = 7;

    // ------------------------------------------------------------ Speicher
    (* ram_style = "block" *) reg [31:0] tafel [0:511];
    integer ii;
    initial begin
        for (ii = 0; ii < 512; ii = ii + 1)
            tafel[ii] = 32'h4000_0000;                              // gr = 16384, gi = 0
    end

    // ------------------------------------------------------------ Register
    (* shreg_extract = "no" *) reg  [LAT-1:0]    vld_r;
    (* shreg_extract = "no" *) reg signed [15:0] x1i_r, x1q_r, x2i_r, x2q_r, x3i_r, x3q_r, x4i_r, x4q_r, x5i_r, x5q_r;
    reg signed [31:0] sqi_r, sqq_r;
    (* use_dsp = "yes" *) reg [31:0] m2_r;
    reg  [31:0]       t_r;              // Ausgang der Tafel
    // tb_r bleibt ein eigenes Register (wie tb_r in ng_spitze, Stand C4q): sonst nimmt die Synthese das Leseregister der
    // Tafel als Eingangsregister in die Multiplizierer, und die Tafel wird als verteilter Speicher gebaut.
    (* dont_touch = "true" *) reg [31:0] tb_r;
    // Voraddierer in_i - in_q, gr - gi, gr + gi: Summanden mit $signed und ohne use_dsp. Mit vorzeichenlosen Verkettungen
    // baute Vivado die Differenzen in LUT (89 LUT), mit use_dsp an diesen Registern als eigene DSP-Addierer (8 DSP48);
    // p_i = in_i*gr - in_q*gi als Abzug eines Produkts von der Kaskade kostete einen DSP48 mehr (Bau 2026-12-04).
    reg signed [16:0] dc_r, dr_r, di_r;
    reg signed [32:0] mc_r, mr_r, mi_r;
    (* use_dsp = "yes" *) reg signed [32:0] c_r, pi_r, pq_r;

    // ------------------------------------------------------------ Kombinatorik
    wire [8:0]         idx = (m2_r[31] | m2_r[30]) ? 9'd511 : m2_r[29:21];
    wire signed [15:0] gr  = $signed(tb_r[31:16]);
    wire signed [15:0] gi  = $signed(tb_r[15:0]);
    // p >>> 14 passt in s16, wenn p[32:29] gleich sind; sonst Anschlag zur Seite des Vorzeichens p[32]
    wire               ovi = (pi_r[32:29] != 4'b0000) && (pi_r[32:29] != 4'b1111);
    wire               ovq = (pq_r[32:29] != 4'b0000) && (pq_r[32:29] != 4'b1111);
    wire signed [15:0] si  = {pi_r[32], ovi ? {15{~pi_r[32]}} : pi_r[28:14]};
    wire signed [15:0] sq  = {pq_r[32], ovq ? {15{~pq_r[32]}} : pq_r[28:14]};

    assign out_stb = en ? vld_r[LAT-1] : in_stb;
    assign out_i   = en ? si : in_i;
    assign out_q   = en ? sq : in_q;

    // ------------------------------------------------------------ Speicherzugriff
    always @(posedge clk) begin
        if (tab_we)
            tafel[tab_addr] <= tab_data;
        t_r <= tafel[idx];
    end

    // ------------------------------------------------------------ Rechenwerk (ohne Rücksetzen: DSP)
    always @(posedge clk) begin
        x1i_r <= in_i;                                              // T0 -> T1
        x1q_r <= in_q;
        sqi_r <= in_i * in_i;
        sqq_r <= in_q * in_q;
        x2i_r <= x1i_r;                                             // T1 -> T2
        x2q_r <= x1q_r;
        m2_r  <= $unsigned(sqi_r) + $unsigned(sqq_r);
        x3i_r <= x2i_r;                                             // T2 -> T3 (Tafel lesen oben)
        x3q_r <= x2q_r;
        x4i_r <= x3i_r;                                             // T3 -> T4
        x4q_r <= x3q_r;
        tb_r  <= t_r;
        dc_r  <= $signed({x3i_r[15], x3i_r}) - $signed({x3q_r[15], x3q_r});
        mc_r  <= dc_r * gi;                                         // T4 -> T5
        dr_r  <= $signed({gr[15], gr}) - $signed({gi[15], gi});
        di_r  <= $signed({gr[15], gr}) + $signed({gi[15], gi});
        x5i_r <= x4i_r;
        x5q_r <= x4q_r;
        c_r   <= mc_r + 33'sd8192;                                  // T5 -> T6
        mr_r  <= dr_r * x5i_r;
        mi_r  <= di_r * x5q_r;
        pi_r  <= mr_r + c_r;                                        // T6 -> T7
        pq_r  <= mi_r + c_r;
    end

    // ------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst)
            vld_r <= {LAT{1'b0}};
        else
            vld_r <= {vld_r[LAT-2:0], in_stb & en};
    end

    always @(posedge clk) begin
        if (rst || !en)
            sat <= 1'b0;
        else if (vld_r[LAT-1] && (ovi || ovq))
            sat <= 1'b1;
        else if (sat_clr)
            sat <= 1'b0;
    end

    wire unused_ok = &{1'b0, m2_r[20:0], pi_r[13:0], pq_r[13:0]};
endmodule

`default_nettype wire
