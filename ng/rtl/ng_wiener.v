// ng_wiener.v - Kanalfilter des HNAP-NG-Empfängers: Schritt R8 (H = D_t·V·D_g^H·hg, g = |H|²)
//
// Bitgenau nach ng/sim/schlitz_fest.py, Schritt R8 (Funktion empfange, Abschnitt „R8 Kanalfilter"):
//   Hg'_j = sat18(rshr(hg_j·w[(3·g_j) mod 64], 16))          j = 0 … 21, g_j = gerader Träger −22, −20, …, −2, 2, …, 22
//   H'_i  = sat18(rshr(Σ_j V[wahl][i][j]·Hg'_j, 11))          i = 0 … 43 (Träger −22 … −1, 1 … 22), V s12 mit 11 Bruchbits
//   H_i   = sat18(rshr(H'_i·conj(w[(3·k_i) mod 64]), 16))
//   gk_i  = Hr² + Hi² (u36);  nh = bl(ODER über |Hr_i|, |Hi_i|);  SZ = max(0, 2·nh − 14)
//   gs_i  = rshr(gk_i, SZ − 2) bzw. gk_i << (2 − SZ)   (u17; |H|² in Zelleinheiten mit 2 Bruchbits)
//   rshr(v, n) = (v + 2^(n−1)) >>> n; w[n] = {cos, sin}(2πn/64) s18 mit 16 Bruchbits (schlitz_w64.hex).
//   V-ROM schlitz_v.hex (1936 × 12 bit, ein Blockspeicher RAMB36 mit Ausgangsregister): Adresse 484·wahl + 22·i + j für
//   i = 0 … 21; die Zeilen i = 22 … 43 kommen aus der Punktsymmetrie V[i][j] = V[43 − i][21 − j], die Adresse läuft
//   dort von 484·wahl + 483 rückwärts. Die Adresse ist ein Zähler (Register direkt am Blockspeicher).
//
// Schnittstellen
//   Auftrag job_valid/job_ready (= ng_ref_est hg_valid, wahl) mit wahl; hg liest das Modul selbst über
//     hg_addr → hg_re/hg_im (s19, Latenz 1 Takt, Leseport von ng_ref_est). Ein Auftrag zur Zeit.
//   done (Puls) mit nh (0 … 18) und sz (SZ, 0 … 22). Danach liefert der Leseport h_addr (Träger i = 0 … 43) →
//     h_re/h_im (H, s18) und h_gs (gs, u17) mit Latenz 1 Takt, bis zum nächsten Auftrag (für ng_eq: D1, E1, E2).
//   beob_*: Beobachtung für den Prüfstand (BEOB = 1; BEOB = 0 legt sie auf 0). beob_code 0 Hg' (Index j), 1 H' (i),
//     2 H (i), 3 gk / gs (i), 4 nh / SZ; beob_a = Realteil bzw. erster Wert, beob_b = Imaginärteil bzw. zweiter.
//
// Rechenwerk: zwei Multiplizierer 25 × 18 mit A-, B-, M- und P-Register (DSP48E1, Akkumulator im P-Register; Spur 0
//   Realteile, Spur 1 Imaginärteile, bei V·Hg' beide mit demselben V-Wort). Ohne Vorzeichenumkehr: −sin(2πn/64) wird
//   als sin(2π(64 − n)/64) aus derselben Tafel gelesen (schlitz_w64.hex ist exakt antisymmetrisch, geprüft in
//   ng/tb/ref_est K2). Zwischenspeicher im LUT-RAM: Hg' 22 × 36, H' 44 × 36, H 44 × 36, gs 44 × 17; w-Tafel 64 × 36
//   im LUT (zwei Leseports).
// Takte: Hg' 22 × 4, V·Hg' 968 (ein Produktpaar je Takt, Blockspeicherlatenz 2), H 44 × 2, gs 44 × 1, dazu je
//   Abschnitt das Leeren der Kette; gemessen job_valid → done 1 213 Takte, datenunabhängig (ng/tb/ref_est, 91 Schlitze).
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context im Zusammenbau ng_rx_slot, BEOB = 0, nach Verdrahtung
//   bei 10 ns; ng/tb/schlitz_synth/ergebnis.txt, Stand 2026-11-27): 926 LUT (192 als LUT-RAM), 367 FF, 1 RAMB36 (V,
//   Ausgangsregister DOA_REG = 1), 2 DSP48E1 mit AREG = BREG = MREG = PREG = 1; Wege mit Ziel in ng_wiener ab
//   +2,221 ns (vor dem Register für nh: +1,112 ns in einem Lauf).
`timescale 1ns/1ps
`default_nettype none

module ng_wiener #(
    parameter V_FILE   = "schlitz_v.hex",
    parameter W64_FILE = "schlitz_w64.hex",
    parameter BEOB     = 1
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [1:0]         wahl,
    output wire [4:0]         hg_addr,
    input  wire signed [18:0] hg_re,
    input  wire signed [18:0] hg_im,
    output reg                done,
    output wire               busy,
    output reg  [4:0]         nh,
    output reg  [4:0]         sz,
    input  wire [5:0]         h_addr,
    output reg  signed [17:0] h_re,
    output reg  signed [17:0] h_im,
    output reg  [16:0]        h_gs,
    output wire               beob_valid,
    output wire [2:0]         beob_code,
    output wire [5:0]         beob_idx,
    output wire [35:0]        beob_a,
    output wire [35:0]        beob_b
);
    localparam [3:0] W_IDLE = 4'd0, W_P1 = 4'd1, W_P1D = 4'd2, W_P2 = 4'd3, W_P2D = 4'd4, W_P3 = 4'd5,
                     W_P3D = 4'd6, W_NH = 4'd7, W_P4 = 4'd8, W_P4D = 4'd9, W_DONE = 4'd10;
    localparam [1:0] PH_HGP = 2'd0, PH_HP = 2'd1, PH_H = 2'd2, PH_G = 2'd3;

    // ================================================================ Hilfsfunktionen
    function [5:0] rampe_g;                 // (3·g_j) mod 64, g_j = −22 + 2j (j < 11) bzw. 2 + 2(j − 11)
        input [4:0] j;
        reg   [5:0] k;                      // k mod 64
        begin
            k = (j < 5'd11) ? (6'd42 + {j, 1'b0}) : ({j, 1'b0} - 6'd20);              // −22 + 2j bzw. 2j − 20
            rampe_g = k + {k[4:0], 1'b0};                                               // 3k mod 64
        end
    endfunction

    function [5:0] rampe_t;                 // (3·k_i) mod 64, k_i = i − 22 (i < 22) bzw. i − 21
        input [5:0] i;
        reg   [5:0] k;                      // k mod 64
        begin
            k = (i < 6'd22) ? (i - 6'd22) : (i - 6'd21);
            rampe_t = k + {k[4:0], 1'b0};
        end
    endfunction

    function signed [17:0] sat18_48;
        input signed [47:0] v;
        begin
            if (v > 48'sd131071)       sat18_48 = 18'sd131071;
            else if (v < -48'sd131072) sat18_48 = -18'sd131072;
            else                       sat18_48 = v[17:0];
        end
    endfunction

    function signed [24:0] xa18;
        input signed [17:0] v;
        begin
            xa18 = {{7{v[17]}}, v};
        end
    endfunction
    function signed [24:0] xa19;
        input signed [18:0] v;
        begin
            xa19 = {{6{v[18]}}, v};
        end
    endfunction

    // ================================================================ Tafeln
    (* rom_style = "block" *)
    reg  [11:0]        vrom [0:1935];
    (* rom_style = "distributed" *)
    reg  [35:0]        w64 [0:63];
    initial begin
        $readmemh(V_FILE, vrom);
        $readmemh(W64_FILE, w64);
    end

    // ================================================================ Register
    reg  [3:0]         st;
    reg  [5:0]         ix;
    reg  [1:0]         cc;
    reg  signed [18:0] hv_r;                // hg_j
    reg  signed [18:0] hv_i;
    reg  signed [17:0] wv_r;                // w[rampe_g(j)]
    reg  signed [17:0] wv_i;
    reg  signed [17:0] wv_ni;               // −Im w = Im w[−rampe_g(j)]
    // V·Hg': Erzeugung (i2, j2, vaddr) und zwei Verzögerungsstufen (Blockspeicherlatenz)
    reg                g_on;
    reg  [5:0]         i2;
    reg  [4:0]         j2;
    reg  [10:0]        vaddr;
    reg                d1_v, d2_v;
    reg  [5:0]         d1_i, d2_i;
    reg  [4:0]         d1_j, d2_j;
    reg  [11:0]        v_q1;
    reg  [11:0]        v_q2;
    reg  [17:0]        nh_or;
    // Verbraucher
    reg                c1_v;
    reg  [1:0]         c1_ph;
    reg  [5:0]         c1_idx;
    reg  signed [47:0] c1_s0;
    reg  signed [47:0] c1_s1;
    reg                ev_v;
    reg  [2:0]         ev_code;
    reg  [5:0]         ev_idx;
    reg  [35:0]        ev_a;
    reg  [35:0]        ev_b;

    // ================================================================ Speicher
    (* ram_style = "distributed" *)
    reg  [35:0]        hgp_m [0:31];        // Hg'
    (* ram_style = "distributed" *)
    reg  [35:0]        hp_m  [0:63];        // H'
    (* ram_style = "distributed" *)
    reg  [35:0]        h_m   [0:63];        // H
    (* ram_style = "distributed" *)
    reg  [16:0]        gs_m  [0:63];        // gs

    always @(posedge clk) begin
        v_q1 <= vrom[vaddr];
        v_q2 <= v_q1;
    end

    wire [5:0]  rg_n  = rampe_g(ix[4:0]);
    wire [5:0]  rt_n  = rampe_t(ix);
    wire [5:0]  rgm_n = 6'd0 - rg_n;
    wire [5:0]  rtm_n = 6'd0 - rt_n;
    wire [35:0] w_g   = w64[rg_n];
    wire [35:0] w_gm  = w64[rgm_n];
    wire [35:0] w_t   = w64[rt_n];
    wire [35:0] w_tm  = w64[rtm_n];
    wire [35:0] hgp_q = hgp_m[d2_j];
    wire [35:0] hp_q  = hp_m[ix];
    wire [35:0] h_q   = h_m[ix];                // P4
    wire [35:0] h_qx  = h_m[h_addr];            // Leseport nach außen (eigener Port)

    assign hg_addr   = ix[4:0];
    assign job_ready = (st == W_IDLE);
    assign busy      = (st != W_IDLE);

    // ================================================================ Rechenwerk (zwei Spuren, DSP48E1)
    reg                o_v, o_f, o_l;
    reg  [5:0]         o_idx;
    reg  [1:0]         o_ph;
    reg  signed [24:0] o_x0, o_x1;
    reg  signed [17:0] o_y0, o_y1;
    reg  signed [24:0] a0_r, a1_r;
    reg  signed [17:0] b0_r, b1_r;
    reg  signed [42:0] m0_r, m1_r;
    reg  signed [47:0] p0, p1;
    reg                v1, f1, l1, v2, f2, l2, t3;
    reg  [5:0]         idx1, idx2, idx3;
    reg  [1:0]         ph1, ph2, ph3;

    always @(posedge clk) begin
        a0_r <= o_x0;
        b0_r <= o_y0;
        a1_r <= o_x1;
        b1_r <= o_y1;
        m0_r <= a0_r * b0_r;
        m1_r <= a1_r * b1_r;
        if (v2) begin
            p0 <= (f2 ? 48'sd0 : p0) + {{5{m0_r[42]}}, m0_r};
            p1 <= (f2 ? 48'sd0 : p1) + {{5{m1_r[42]}}, m1_r};
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            v1 <= 1'b0; v2 <= 1'b0; t3 <= 1'b0; f1 <= 1'b0; f2 <= 1'b0; l1 <= 1'b0; l2 <= 1'b0;
        end else begin
            v1 <= o_v; f1 <= o_f; l1 <= o_v & o_l;
            v2 <= v1;  f2 <= f1;  l2 <= v1 & l1;
            t3 <= v2 & l2;
        end
        idx1 <= o_idx; ph1 <= o_ph;
        idx2 <= idx1;  ph2 <= ph1;
        idx3 <= idx2;  ph3 <= ph2;
    end

    // ---------------------------------------------------------------- Operanden je Abschnitt
    always @* begin
        o_v = 1'b0; o_f = 1'b0; o_l = 1'b0; o_idx = ix; o_ph = PH_HGP;
        o_x0 = 25'sd0; o_y0 = 18'sd0; o_x1 = 25'sd0; o_y1 = 18'sd0;
        if (d2_v) begin
            // H' = Σ V·Hg' (Spur 0 Re, Spur 1 Im, gleiches V)
            o_v = 1'b1; o_f = (d2_j == 5'd0); o_l = (d2_j == 5'd21); o_idx = d2_i; o_ph = PH_HP;
            o_x0 = xa18(hgp_q[35:18]); o_y0 = {{6{v_q2[11]}}, v_q2};
            o_x1 = xa18(hgp_q[17:0]);  o_y1 = {{6{v_q2[11]}}, v_q2};
        end else begin
            case (st)
            W_P1: begin
                // Hg' = hg·w: Re = hr·wr + hi·(−wi), Im = hr·wi + hi·wr
                if (cc == 2'd2) begin
                    o_v = 1'b1; o_f = 1'b1; o_ph = PH_HGP;
                    o_x0 = xa19(hv_r); o_y0 = wv_r;
                    o_x1 = xa19(hv_r); o_y1 = wv_i;
                end else if (cc == 2'd3) begin
                    o_v = 1'b1; o_l = 1'b1; o_ph = PH_HGP;
                    o_x0 = xa19(hv_i); o_y0 = wv_ni;
                    o_x1 = xa19(hv_i); o_y1 = wv_r;
                end
            end
            W_P3: begin
                // H = H'·conj(w): Re = H'r·wr + H'i·wi, Im = H'i·wr + H'r·(−wi)
                if (cc == 2'd0) begin
                    o_v = 1'b1; o_f = 1'b1; o_ph = PH_H;
                    o_x0 = xa18(hp_q[35:18]); o_y0 = w_t[35:18];
                    o_x1 = xa18(hp_q[17:0]);  o_y1 = w_t[35:18];
                end else begin
                    o_v = 1'b1; o_l = 1'b1; o_ph = PH_H;
                    o_x0 = xa18(hp_q[17:0]);  o_y0 = w_t[17:0];
                    o_x1 = xa18(hp_q[35:18]); o_y1 = w_tm[17:0];
                end
            end
            W_P4: begin
                // gk = Hr² + Hi² (Spur 0 Hr², Spur 1 Hi²)
                o_v = 1'b1; o_f = 1'b1; o_l = 1'b1; o_ph = PH_G;
                o_x0 = xa18(h_q[35:18]); o_y0 = h_q[35:18];
                o_x1 = xa18(h_q[17:0]);  o_y1 = h_q[17:0];
            end
            default: ;
            endcase
        end
    end

    wire leer = !(d1_v || d2_v || v1 || v2 || t3 || c1_v || g_on);

    // ================================================================ Verbraucher (nach dem P-Register)
    wire signed [47:0] c_sh0 = (c1_ph == PH_HP) ? (c1_s0 >>> 11) : (c1_s0 >>> 16);
    wire signed [47:0] c_sh1 = (c1_ph == PH_HP) ? (c1_s1 >>> 11) : (c1_s1 >>> 16);
    wire signed [17:0] c_q0  = sat18_48(c_sh0);
    wire signed [17:0] c_q1  = sat18_48(c_sh1);
    // nh: Betrag und ODER einen Takt nach H (Register na_*), damit Schieben, Sättigen, Betrag und ODER nicht in einem
    // Takt liegen (Zeitreserve, ng/tb/schlitz_synth); W_NH liest nh_or frühestens zwei Takte nach dem letzten H-Wert
    reg                na_v;
    reg  signed [17:0] na_q0, na_q1;
    wire [17:0]        na_a0 = na_q0[17] ? (18'd0 - na_q0) : na_q0;
    wire [17:0]        na_a1 = na_q1[17] ? (18'd0 - na_q1) : na_q1;
    // gs = rshr(gk, SZ − 2) bzw. gk << (2 − SZ); SZ ist 0 oder gerade ≥ 2
    wire [36:0]        gk    = c1_s0[36:0];
    wire [4:0]         gs_n  = sz - 5'd2;
    wire [36:0]        gk_r  = gk + ((sz >= 5'd3) ? (37'd1 << (gs_n - 5'd1)) : 37'd0);
    wire [36:0]        gs_w  = (sz == 5'd0) ? (gk << 2) : ((sz == 5'd1) ? (gk << 1) : (gk_r >> gs_n));
    // nh = bl(nh_or)
    reg  [4:0]         nh_n;
    integer            bk;
    always @* begin
        nh_n = 5'd0;
        for (bk = 0; bk < 18; bk = bk + 1)
            if (nh_or[bk])
                nh_n = bk[4:0] + 5'd1;
    end
    wire [5:0]         sz2   = {nh_n, 1'b0};
    wire [5:0]         sz_n  = (sz2 > 6'd14) ? (sz2 - 6'd14) : 6'd0;

    always @(posedge clk) begin
        if (c1_v) begin
            case (c1_ph)
            PH_HGP: hgp_m[c1_idx[4:0]] <= {c_q0, c_q1};
            PH_HP:  hp_m[c1_idx]       <= {c_q0, c_q1};
            PH_H:   h_m[c1_idx]        <= {c_q0, c_q1};
            default: gs_m[c1_idx]      <= gs_w[16:0];
            endcase
        end
        h_re <= h_qx[35:18];
        h_im <= h_qx[17:0];
        h_gs <= gs_m[h_addr];
    end

    // Datenregister des Verbrauchers ohne Reset (gültig über c1_v, das zurückgesetzt wird): so hängen sie nicht am
    // stark verzweigten Reset (Zeitreserve, ng/tb/schlitz_synth)
    always @(posedge clk) begin
        c1_ph  <= ph3;
        c1_idx <= idx3;
        c1_s0  <= (ph3 == PH_G) ? (p0 + p1) : (p0 + ((ph3 == PH_HP) ? 48'sd1024 : 48'sd32768));
        c1_s1  <= p1 + ((ph3 == PH_HP) ? 48'sd1024 : 48'sd32768);
    end

    // ================================================================ Ablauf
    always @(posedge clk) begin
        done <= 1'b0;
        ev_v <= 1'b0;
        if (rst) begin
            st    <= W_IDLE;
            ix    <= 6'd0;
            cc    <= 2'd0;
            g_on  <= 1'b0;
            d1_v  <= 1'b0;
            d2_v  <= 1'b0;
            c1_v  <= 1'b0;
            nh    <= 5'd0;
            sz    <= 5'd0;
            nh_or <= 18'd0;
            na_v  <= 1'b0;
        end else begin
            // -------------------------------------------------------- Verbraucher C1 (P) und C2 (Ausgabe)
            c1_v   <= t3;
            if (c1_v) begin
                ev_v    <= 1'b1;
                ev_idx  <= c1_idx;
                ev_code <= {1'b0, c1_ph};
                if (c1_ph == PH_G) begin
                    ev_a <= gk[35:0];
                    ev_b <= {19'd0, gs_w[16:0]};
                end else begin
                    ev_a <= {{18{c_q0[17]}}, c_q0};
                    ev_b <= {{18{c_q1[17]}}, c_q1};
                end
            end
            na_v  <= c1_v && (c1_ph == PH_H);
            na_q0 <= c_q0;
            na_q1 <= c_q1;
            if (na_v)
                nh_or <= nh_or | na_a0 | na_a1;
            // -------------------------------------------------------- V·Hg': Erzeugung und Verzögerung
            d1_v <= g_on;
            d1_i <= i2;
            d1_j <= j2;
            d2_v <= d1_v;
            d2_i <= d1_i;
            d2_j <= d1_j;
            if (g_on) begin
                if (j2 == 5'd21) begin
                    j2 <= 5'd0;
                    i2 <= i2 + 6'd1;
                end else begin
                    j2 <= j2 + 5'd1;
                end
                // Adresse: vorwärts bis 484·w + 483 (i = 21, j = 21), dort einmal stehen, dann rückwärts
                if ((i2 < 6'd21) || ((i2 == 6'd21) && (j2 != 5'd21)))
                    vaddr <= vaddr + 11'd1;
                else if (!((i2 == 6'd21) && (j2 == 5'd21)))
                    vaddr <= vaddr - 11'd1;
                if ((i2 == 6'd43) && (j2 == 5'd21))
                    g_on <= 1'b0;
            end

            case (st)
            W_IDLE: begin
                if (job_valid) begin
                    nh_or <= 18'd0;
                    case (wahl)
                    2'd0:    vaddr <= 11'd0;
                    2'd1:    vaddr <= 11'd484;
                    2'd2:    vaddr <= 11'd968;
                    default: vaddr <= 11'd1452;
                    endcase
                    ix <= 6'd0;
                    cc <= 2'd0;
                    st <= W_P1;
                end
            end
            // -------------------------------------------------------- Hg' (j = 0 … 21, 4 Takte)
            W_P1: begin
                if (cc == 2'd1) begin
                    hv_r <= hg_re;
                    hv_i <= hg_im;
                    wv_r  <= w_g[35:18];
                    wv_i  <= w_g[17:0];
                    wv_ni <= w_gm[17:0];
                end
                cc <= cc + 2'd1;
                if (cc == 2'd3) begin
                    if (ix == 6'd21)
                        st <= W_P1D;
                    else
                        ix <= ix + 6'd1;
                end
            end
            W_P1D: begin
                if (leer) begin
                    i2   <= 6'd0;
                    j2   <= 5'd0;
                    g_on <= 1'b1;
                    st   <= W_P2;
                end
            end
            // -------------------------------------------------------- H' = V·Hg' (968 Produktpaare)
            W_P2: begin
                if (!g_on)
                    st <= W_P2D;
            end
            W_P2D: begin
                if (leer) begin
                    ix <= 6'd0;
                    cc <= 2'd0;
                    st <= W_P3;
                end
            end
            // -------------------------------------------------------- H (i = 0 … 43, 2 Takte)
            W_P3: begin
                cc <= {1'b0, ~cc[0]};
                if (cc[0]) begin
                    if (ix == 6'd43)
                        st <= W_P3D;
                    else
                        ix <= ix + 6'd1;
                end
            end
            W_P3D: begin
                if (leer)
                    st <= W_NH;
            end
            W_NH: begin
                nh      <= nh_n;
                sz      <= sz_n[4:0];
                ev_v    <= 1'b1;
                ev_code <= 3'd4;
                ev_idx  <= 6'd0;
                ev_a    <= {31'd0, nh_n};
                ev_b    <= {30'd0, sz_n};
                ix      <= 6'd0;
                st      <= W_P4;
            end
            // -------------------------------------------------------- gk, gs (i = 0 … 43, 1 Takt)
            W_P4: begin
                if (ix == 6'd43)
                    st <= W_P4D;
                else
                    ix <= ix + 6'd1;
            end
            W_P4D: begin
                if (leer)
                    st <= W_DONE;
            end
            W_DONE: begin
                done <= 1'b1;
                st   <= W_IDLE;
            end
            default: st <= W_IDLE;
            endcase
        end
    end

    // ================================================================ Beobachtung
    generate
        if (BEOB != 0) begin : g_beob
            assign beob_valid = ev_v;
            assign beob_code  = ev_code;
            assign beob_idx   = ev_idx;
            assign beob_a     = ev_a;
            assign beob_b     = ev_b;
        end else begin : g_ohne
            assign beob_valid = 1'b0;
            assign beob_code  = 3'd0;
            assign beob_idx   = 6'd0;
            assign beob_a     = 36'd0;
            assign beob_b     = 36'd0;
        end
    endgenerate

    wire unused_ok = &{1'b0, m0_r[42], m1_r[42], c_sh0[47:18], c_sh1[47:18], gs_w[36:17], gk[36], c1_s0[47:37],
                        sz_n[5], ev_v, ev_code, ev_idx, ev_a, ev_b, w_gm[35:18], w_tm[35:18]};
endmodule

`default_nettype wire
