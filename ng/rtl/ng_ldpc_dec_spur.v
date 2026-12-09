// ng_ldpc_dec_spur.v - eine Prüfknoten-Spur des LDPC-Decoders von HNAP-NG (normiertes Min-Sum, kantenseriell)
//
// Rechnet für einen Prüfknoten nach dem anderen die Schritte aus ng/sim/ldpc_fest.py, Kopf (6), Bit für Bit:
//   Lesephase, je Kante t = 0 ... d-1 ein Takt:
//     R_alt = Nachricht des letzten Durchlaufs aus dem gestauchten Wort r_alt (im ersten Durchlauf 0)
//     Q     = sat9(L - R_alt)                       sat9: auf -255 ... +255 begrenzt
//     a     = |Q|, sigma = [Q < 0]                  (Q = 0 zählt positiv)
//     m1 = kleinstes a, t* = erste Kante mit a = m1, m2 = kleinstes a der übrigen Kanten, pi = XOR aller sigma
//   Abschluss:  rho1 = min(floor(3*m1/4), 63), rho2 = min(floor(3*m2/4), 63)
//   Schreibphase, je Kante ein Takt (läuft gleichzeitig mit der Lesephase des nächsten Prüfknotens):
//     R_neu = (sigma_t xor pi ? -1 : +1) * (t = t* ? rho2 : rho1)
//     L_neu = sat9(Q + R_neu)
//     Abbruchprüfung, Kopf (8): unruhig, wenn [L_neu < 0] != [L < 0] oder die Parität der [L_neu < 0] über die
//     Kanten des Prüfknotens ungerade ist.
//   Die Schreibsperre der Füllbits liegt in ng_ldpc_dec_core (Schreibfreigabe der Bank). Für die Abbruchprüfung ist
//   das gleichwertig: ein Füllbit hat L = +255 und |R| <= 63, also Q >= 192 und L_neu >= 129 - beide Vorzeichen sind
//   wie im Modell positiv.
//
// Gestauchtes Wort je Prüfknoten (36 bit): [5:0] rho1, [11:6] rho2, [16:12] t*, [35:17] sigma_t xor pi für t = 0...18.
// |Q| läuft mit vollen 8 bit in die Minimumsuche (t* genau wie im Modell, keine Vorsättigung auf 84).
//
// Stufen (je ein Takt; Hn = n Takte nach der Ausgabe der Kante im Kern, siehe ng_ldpc_dec_core.v):
//   V  (H6)  Kennung der Kante und r_alt liegen an: Betrag und Vorzeichen von R_alt auswählen
//   S0 (H7)  L liegt an: Q = sat9(L - R_alt)
//   S1 (H8)  |Q|, sigma; Q und [L < 0] gehen in die Verzögerung (tap_q + 2 = d + 3 Takte bis W1)
//   S2 (H9)  Minimum-Register; ein Takt nach der letzten Kante: rho1, rho2, t*, Vorzeichen -> fertiges Wort r_neu
//   W0 (H0 + d + 10)  Kennung der Schreibphase liegt an: Betrag und Vorzeichen von R_neu auswählen
//   W1       L_neu = sat9(Q + R_neu)
//   W2       L_neu am Ausgang (w2_l), Abbruchprüfung (w2_unruhig)
// r_neu gilt von W0 der ersten bis W0 der letzten Kante des Prüfknotens. Reset nur für die Gültig-Merker.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_spur (
    input  wire        clk,
    input  wire        rst,
    input  wire        it1,                 // erster Durchlauf: alte Nachrichten sind 0
    input  wire [4:0]  tap_q,               // Abgriff der Q-Verzögerung = Grad d der Schicht + 1
    // Lesephase: Stufe V (Kennung, altes Wort) und S0 (L)
    input  wire        v_v,
    input  wire        v_first,             // erste Kante des Prüfknotens
    input  wire        v_last,              // letzte Kante des Prüfknotens
    input  wire [4:0]  v_t,                 // Kantennummer
    input  wire [35:0] r_alt,               // gestauchtes Wort des letzten Durchlaufs, während des Prüfknotens stabil
    input  wire [8:0]  s0_l,                // L (Zweierkomplement), einen Takt nach der Kennung
    // Schreibphase, Stufe W0
    input  wire        w0_v,
    input  wire        w0_first,
    input  wire        w0_last,
    input  wire [4:0]  w0_t,
    output wire [35:0] r_neu,               // gestauchtes Wort dieses Durchlaufs
    output reg  [8:0]  w2_l,                // L_neu, Stufe W2
    output wire        w2_unruhig           // Stufe W2: Vorzeichenwechsel oder ungerade Parität
);
    // Begrenzung auf -255 ... +255 (x im Bereich -318 ... +318, 11 bit Zweierkomplement)
    function [8:0] sat9;
        input [10:0] x;
        begin
            if (!x[10])
                sat9 = (x[9:8] != 2'b00) ? 9'h0FF : x[8:0];
            else
                sat9 = (x[9:8] != 2'b11 || x[7:0] == 8'd0) ? 9'h101 : x[8:0];
        end
    endfunction

    // ------------------------------------------------------------ V: R_alt aus dem gestauchten Wort
    wire [5:0]  alt_r1  = r_alt[5:0];
    wire [5:0]  alt_r2  = r_alt[11:6];
    wire [4:0]  alt_ts  = r_alt[16:12];
    wire [31:0] alt_sg  = {13'd0, r_alt[35:17]};

    reg        s0_v, s0_first, s0_last;
    reg [4:0]  s0_t;
    reg [5:0]  s0_mag;
    reg        s0_neg;
    always @(posedge clk) begin
        s0_v     <= v_v && !rst;
        s0_first <= v_first;
        s0_last  <= v_last;
        s0_t     <= v_t;
        s0_mag   <= it1 ? 6'd0 : ((v_t == alt_ts) ? alt_r2 : alt_r1);
        s0_neg   <= alt_sg[v_t];
    end

    // ------------------------------------------------------------ S0: Q = sat9(L - R_alt)
    wire [10:0] l_ext = {{2{s0_l[8]}}, s0_l};
    wire [10:0] q_sum = s0_neg ? (l_ext + {5'd0, s0_mag}) : (l_ext - {5'd0, s0_mag});

    reg        s1_v, s1_first, s1_last;
    reg [4:0]  s1_t;
    reg [8:0]  s1_q;
    reg        s1_alt;                      // [L < 0] beim Lesen
    always @(posedge clk) begin
        s1_v     <= s0_v && !rst;
        s1_first <= s0_first;
        s1_last  <= s0_last;
        s1_t     <= s0_t;
        s1_q     <= sat9(q_sum);
        s1_alt   <= s0_l[8];
    end

    // ------------------------------------------------------------ S1: |Q|, Vorzeichen
    reg        s2_v, s2_first, s2_last;
    reg [4:0]  s2_t;
    reg [7:0]  s2_a;
    reg        s2_sg;
    always @(posedge clk) begin
        s2_v     <= s1_v && !rst;
        s2_first <= s1_first;
        s2_last  <= s1_last;
        s2_t     <= s1_t;
        s2_a     <= s1_q[8] ? (8'd0 - s1_q[7:0]) : s1_q[7:0];
        s2_sg    <= s1_q[8];
    end

    // ------------------------------------------------------------ S2: Minimum, zweites Minimum, t*, Parität
    reg [7:0]  m1, m2;
    reg [4:0]  ts;
    reg        par;
    reg [18:0] sgv;                         // sigma_t je Kante
    reg        cap;                         // ein Takt nach der letzten Kante: Register sind vollständig
    always @(posedge clk) begin
        if (s2_v) begin
            if (s2_first) begin
                m1  <= s2_a;
                m2  <= 8'hFF;
                ts  <= s2_t;
                par <= s2_sg;
            end else begin
                if (s2_a < m1) begin
                    m2 <= m1;
                    m1 <= s2_a;
                    ts <= s2_t;
                end else if (s2_a < m2) begin
                    m2 <= s2_a;
                end
                par <= par ^ s2_sg;
            end
            sgv[s2_t] <= s2_sg;
        end
        cap <= s2_v && s2_last && !rst;
    end

    // ------------------------------------------------------------ fertiges Wort des Prüfknotens
    // Normierung floor(3*m/4) = (m + 2*m) >> 2, begrenzt auf 63
    wire [9:0] m1_mal3 = {2'b00, m1} + {1'b0, m1, 1'b0};
    wire [9:0] m2_mal3 = {2'b00, m2} + {1'b0, m2, 1'b0};
    wire [5:0] rho1    = (m1_mal3[9:8] != 2'b00) ? 6'd63 : m1_mal3[7:2];
    wire [5:0] rho2    = (m2_mal3[9:8] != 2'b00) ? 6'd63 : m2_mal3[7:2];
    reg [5:0]  f_r1, f_r2;
    reg [4:0]  f_ts;
    reg [18:0] f_sg;
    always @(posedge clk) begin
        if (cap) begin
            f_r1 <= rho1;
            f_r2 <= rho2;
            f_ts <= ts;
            f_sg <= sgv ^ {19{par}};
        end
    end
    assign r_neu = {f_sg, f_ts, f_r2, f_r1};

    // ------------------------------------------------------------ W0: R_neu aus dem fertigen Wort
    wire [31:0] neu_sg = {13'd0, f_sg};
    reg        w1_v, w1_first, w1_last;
    reg [5:0]  w1_mag;
    reg        w1_neg;
    always @(posedge clk) begin
        w1_v     <= w0_v && !rst;
        w1_first <= w0_first;
        w1_last  <= w0_last;
        w1_mag   <= (w0_t == f_ts) ? f_r2 : f_r1;
        w1_neg   <= neu_sg[w0_t];
    end

    // ------------------------------------------------------------ Q und altes Vorzeichen: von S1 nach W1
    wire [8:0] w1_q;
    wire       w1_alt;
    ng_ldpc_dec_vz #(.W(10)) u_vz (
        .clk(clk), .sel(tap_q), .din({s1_alt, s1_q}), .dout({w1_alt, w1_q})
    );

    // ------------------------------------------------------------ W1: L_neu = sat9(Q + R_neu)
    wire [10:0] q_ext = {{2{w1_q[8]}}, w1_q};
    wire [10:0] l_sum = w1_neg ? (q_ext - {5'd0, w1_mag}) : (q_ext + {5'd0, w1_mag});

    reg        w2_v, w2_first, w2_last;
    reg        w2_alt;
    always @(posedge clk) begin
        w2_v     <= w1_v && !rst;
        w2_first <= w1_first;
        w2_last  <= w1_last;
        w2_l     <= sat9(l_sum);
        w2_alt   <= w1_alt;
    end

    // ------------------------------------------------------------ W2: Abbruchprüfung
    reg  wpar;                              // Parität der neuen Vorzeichen der bisherigen Kanten
    wire hn    = w2_l[8];
    wire par_n = w2_first ? hn : (wpar ^ hn);
    always @(posedge clk) begin
        if (w2_v)
            wpar <= par_n;
    end
    assign w2_unruhig = w2_v && ((hn != w2_alt) || (w2_last && par_n));

    // abgeschnittene Bits der Normierung
    wire unused_norm = &{1'b0, m1_mal3[1:0], m2_mal3[1:0]};
endmodule

`default_nettype wire
