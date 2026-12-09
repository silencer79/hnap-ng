// ng_demap_ml.v - Demapper des HNAP-NG-Empfängers (Max-Log-Softwerte ohne Teiler): Schritte E2 und E3
//
// Bitgenau nach ng/sim/schlitz_fest.py (Kopfkommentar E2, E3; Funktion empfange, Abschnitt „E2 Demapper"):
//   je Zelle j = 0 … 519 (Datensymbol m = j div 40, Lage l = j mod 40, Träger i = DATEN_I[l]):
//     (x, y) = sat18(rshr(z_j·d_m, 16))            z aus dem Zellpuffer von ng_eq, d_m Dreher aus E1
//     G      = usat17(rshr(gs_i·Γ_m, 16))
//     je Achse v ∈ {x, y}: vf = v << 2; harter Index h = Zahl der t ∈ {−(L/2 − 1) … L/2 − 1} mit vf > 2·t·G
//     (L = 2^(Qm/2)); Bit κ der Achse: T = TA[h][κ]·vf + 2·TB[h][κ]·G (s25); q = max(−31, min(31, rshr(T·s_m, SHL)))
//   Bit i der Zelle: i gerade → Achse x, κ = i/2; i ungerade → Achse y, κ = (i − 1)/2.
//   E3: Schreibadresse = Pufferadresse {i[2:0], j[9:0]} (schlitz_fest.PUFFER_ADRESSE); Schreibfolge Zelle j
//   aufsteigend, je Zelle Bit i = 0 … Qm − 1 (wie soft_schreib.hex der Vektoren).
//   rshr(v, n) = (v + 2^(n−1)) >>> n = (v >>> n) + v[n − 1] (n ≥ 1), v für n = 0.
//   Tafeln TA (s5), TB (s6): schlitz_ab2/4/6/8.hex, Adresse {h, κ} (Format im Kopf von ng/rtl/gen/schlitz_rom.py).
//
// Schnittstellen
//   Auftrag job_valid/job_ready (job_ready = 1 nur im Ruhezustand) mit job_stufe[3:0] (0 … 14; daraus Qm: 0–4 QPSK,
//     5–8 16QAM, 9–11 64QAM, 12–14 256QAM), job_kenn[KW-1:0] (Kennung des Blocks), job_sm (u17) und job_shl (0 … 47)
//     aus E1 (ng_eq: done, s_m, shl). Stufe 15: job_err (Puls), der Auftrag entfällt. Im Empfänger ist
//     job_valid = ng_eq.done; ng_eq nimmt erst wieder einen Schlitz an, wenn busy = 0 ist.
//   Leseport in ng_eq, Latenz 2: rd_j (Zelle), rd_m (Datensymbol), rd_i (Träger) → rd_zr/rd_zi (z, s18),
//     rd_dr/rd_di (d_m, s18), rd_gam (Γ_m, u18), rd_gs (gs_i, u17) zwei Takte später. Die Adressen stehen je Zelle
//     Qm Takte lang still (Qm ≥ 2), die Werte werden im 3. und 4. Takt gelesen.
//   Softwertpuffer ng_softbuf: gewartet wird auf w_ready, danach w_en/w_addr/w_data je Softwert (ein Wert je Takt,
//     ohne Lücken) und w_commit (Puls, einen Takt nach dem letzten Wert) mit w_stufe und w_kenn des Auftrags.
//   busy = 1 von der Annahme bis zum Takt vor w_commit (im Takt von w_commit ist busy schon 0).
//   Beobachtung (BEOB = 1, sonst 0): bz_valid/bz_j/bz_x/bz_y/bz_g je Zelle (x, y, G); bh_valid/bh_i/bh_j/bh_h je
//     Bit (harter Index der Achse des Bits).
//
// Rechenwerk: sechs Multiplizierer (DSP48E1, je mit A-, B-, M- und P-Register): Drehung zwei Spuren (x, y), je
//   zwei Produkte in zwei Takten, Akkumulation im P-Register; G eine Spur; je Bit TA·vf und TB·2G (zwei Spuren,
//   danach Addierer) und T·s_m. Der harte Index entsteht aus 15 Vergleichen gegen die Vielfachen 2tG (je Zelle
//   einmal vorab gebildet, nur Schieben und Addieren), danach Zählen und die Tafel im LUT. rshr(·, SHL) mit
//   Sättigung: grobe Schiebung um 8·SHL[5:3], feine um SHL[2:0], Rundungsbit und Überlaufprüfung über je Auftrag
//   vorab gebildete Masken. Kein Blockspeicher.
// Takte: Zelle alle Qm Takte, ein Softwert je Takt; vom Anlegen der Leseadresse bis zum Schreiben des ersten
//   Softwerts der Zelle 18 Takte (Pipeline, aus dem Ablauf). Auftrag (bei w_ready = 1) bis w_commit 520·Qm + 21 Takte,
//   gemessen 1 061 / 2 101 / 3 141 / 4 181 Takte für Qm 2 / 4 / 6 / 8 (ng/tb/eq_demap, ergebnis.txt „Zeiten").
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context, BEOB = 0, nach Verdrahtung bei 10 ns): 795 LUT (13 als
//   LUT-RAM), 515 FF, 6 DSP48E1 mit A-, B-, M- und P-Register, kein Blockspeicher, WNS +3,246 ns.
`timescale 1ns/1ps
`default_nettype none

module ng_demap_ml #(
    parameter AB2_FILE = "schlitz_ab2.hex",
    parameter AB4_FILE = "schlitz_ab4.hex",
    parameter AB6_FILE = "schlitz_ab6.hex",
    parameter AB8_FILE = "schlitz_ab8.hex",
    parameter KW       = 8,
    parameter BEOB     = 1
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    // Auftrag
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [3:0]         job_stufe,
    input  wire [KW-1:0]      job_kenn,
    input  wire [16:0]        job_sm,
    input  wire [5:0]         job_shl,
    output reg                job_err,
    // Leseport in ng_eq (Latenz 2)
    output reg  [9:0]         rd_j,
    output reg  [3:0]         rd_m,
    output reg  [5:0]         rd_i,
    input  wire signed [17:0] rd_zr,
    input  wire signed [17:0] rd_zi,
    input  wire signed [17:0] rd_dr,
    input  wire signed [17:0] rd_di,
    input  wire [17:0]        rd_gam,
    input  wire [16:0]        rd_gs,
    // Softwertpuffer
    input  wire               w_ready,
    output reg                w_en,
    output reg  [12:0]        w_addr,
    output reg  [5:0]         w_data,
    output reg                w_commit,
    output reg  [3:0]         w_stufe,
    output reg  [KW-1:0]      w_kenn,
    output wire               busy,
    // Beobachtung
    output wire               bz_valid,
    output wire [9:0]         bz_j,
    output wire [17:0]        bz_x,
    output wire [17:0]        bz_y,
    output wire [16:0]        bz_g,
    output wire               bh_valid,
    output wire [2:0]         bh_i,
    output wire [9:0]         bh_j,
    output wire [3:0]         bh_h
);
    localparam [1:0] D_IDLE = 2'd0, D_WAIT = 2'd1, D_RUN = 2'd2, D_END = 2'd3;

    // ================================================================ Tafeln (LUT)
    (* rom_style = "distributed" *) reg [10:0] ab2 [0:1];
    (* rom_style = "distributed" *) reg [10:0] ab4 [0:7];
    (* rom_style = "distributed" *) reg [10:0] ab6 [0:31];
    (* rom_style = "distributed" *) reg [10:0] ab8 [0:63];
    initial begin
        $readmemh(AB2_FILE, ab2);
        $readmemh(AB4_FILE, ab4);
        $readmemh(AB6_FILE, ab6);
        $readmemh(AB8_FILE, ab8);
    end

    // ================================================================ Auftrag
    reg  [1:0]     st;
    reg  [1:0]     qc;                      // Qm/2 − 1
    reg  [2:0]     qm1;                     // Qm − 1
    reg  [16:0]    sm;
    reg  [5:0]     shl;
    reg  [47:0]    rbm;                     // Bit SHL − 1 (Rundungsbit), 0 bei SHL = 0
    reg  [47:0]    ovm;                     // Bits ≥ SHL + 7 (Überlaufprüfung des 8-bit-Fensters)
    reg  [6:0]     mpos;                    // Vergleiche t = 1 … 7 gültig (t ≤ L/2 − 1)
    reg  [2:0]     ph;                      // Takt innerhalb der Zelle
    reg  [9:0]     cj;                      // nächste Zelle
    reg  [3:0]     cm;
    reg  [5:0]     cl;
    reg  [5:0]     ci;
    reg  [3:0]     stufe_r;
    reg  [KW-1:0]  kenn_r;

    function [1:0] qcode;                   // Stufe → Qm/2 − 1
        input [3:0] s;
        begin
            if (s <= 4'd4)       qcode = 2'd0;
            else if (s <= 4'd8)  qcode = 2'd1;
            else if (s <= 4'd11) qcode = 2'd2;
            else                 qcode = 2'd3;
        end
    endfunction

    assign job_ready = (st == D_IDLE);
    assign busy      = (st != D_IDLE);

    // Masken aus SHL (je Auftrag einmal)
    integer k;
    reg  [47:0] rbm_n, ovm_n;
    always @* begin
        for (k = 0; k < 48; k = k + 1) begin
            rbm_n[k] = (job_shl != 6'd0) && (k[5:0] == job_shl - 6'd1);
            ovm_n[k] = ({1'b0, k[5:0]} >= {1'b0, job_shl} + 7'd7);
        end
    end

    // ================================================================ Lesen und Drehung (Takte c0 … c6)
    reg  [6:0]     sv;                      // sv[k]: Zelle in Takt ck (c0 = Adresse liegt an)
    reg            last_c;                  // letzte Zelle ausgegeben
    reg  [6:0]     lv;                      // dazu: letzte Zelle
    // Spuren x, y, G: A-, B-, M-, P-Register
    reg  signed [24:0] ax, ay, ag;
    reg  signed [17:0] bx, by, bg;
    reg  signed [42:0] mx, my, mg;
    reg  signed [47:0] px, py, pg;
    reg                af, mf;              // erstes Produkt einer Zelle (A- bzw. M-Stufe)

    always @(posedge clk) begin
        // Operanden in Takt c2 (erste Produkte) und c3 (zweite Produkte)
        if (sv[2]) begin
            ax <= {{7{rd_zr[17]}}, rd_zr};  bx <= rd_dr;
            ay <= {{7{rd_zr[17]}}, rd_zr};  by <= rd_di;
        end else begin
            ax <= -{{7{rd_zi[17]}}, rd_zi}; bx <= rd_di;
            ay <= {{7{rd_zi[17]}}, rd_zi};  by <= rd_dr;
        end
        ag <= {7'd0, rd_gam};
        bg <= {1'b0, rd_gs};
        af <= sv[2];
        mf <= af;
        mx <= ax * bx;
        my <= ay * by;
        mg <= ag * bg;
        px <= (mf ? 48'sd0 : px) + {{5{mx[42]}}, mx};
        py <= (mf ? 48'sd0 : py) + {{5{my[42]}}, my};
        pg <= {{5{mg[42]}}, mg};
    end

    // c6: rshr 16 und Sättigung
    wire signed [32:0] rx = $signed({px[47], px[47:16]}) + $signed({32'd0, px[15]});
    wire signed [32:0] ry = $signed({py[47], py[47:16]}) + $signed({32'd0, py[15]});
    wire        [32:0] rg = {1'b0, pg[47:16]} + {32'd0, pg[15]};
    wire signed [17:0] sx = (rx > 33'sd131071) ? 18'sd131071 : ((rx < -33'sd131072) ? -18'sd131072 : rx[17:0]);
    wire signed [17:0] sy = (ry > 33'sd131071) ? 18'sd131071 : ((ry < -33'sd131072) ? -18'sd131072 : ry[17:0]);
    wire        [16:0] sg = (rg > 33'd131071) ? 17'd131071 : rg[16:0];

    // ================================================================ Zellstufe X (c7) und D (c8 … c7 + Qm)
    reg                xv, xl;
    reg  signed [17:0] xx, xy;
    reg  [16:0]        xg;
    reg  [9:0]         xj;
    reg  [9:0]         jz;                  // Zähler der Zellen an Stufe X
    reg                dv, dlh;             // dlh: Zelle in D ist die letzte
    reg  signed [19:0] vfx, vfy;
    reg  [17:0]        g2;                  // 2G
    reg  [21:0]        mt [1:7];            // 2tG
    reg  [9:0]         dj;
    // Bitfolge
    reg                bon;
    reg  [2:0]         bcnt;

    wire [21:0] g2w = {4'd0, xg, 1'b0};
    wire [21:0] g4w = {3'd0, xg, 2'b0};
    wire [21:0] g8w = {2'd0, xg, 3'b0};
    wire [21:0] g16w = {1'd0, xg, 4'b0};

    // ================================================================ Bitstufen B1 … B10
    wire [2:0]         bi   = dv ? 3'd0 : bcnt;           // Bit der Zelle in diesem Takt
    wire               bax  = bi[0];
    wire signed [19:0] vfs  = bax ? vfy : vfx;
    wire signed [22:0] vfe  = {{3{vfs[19]}}, vfs};
    reg  [6:0]         cp, cn;
    reg                c0;
    integer t;
    // M2 (drei Werkzeugstufen der Board-Hülle, iverilog -Wall): der Block liest die Schwellen über einen gepackten
    // Vektor statt über das Feld mt (gleiche Werte, gleiche Logik; mt_p[22·t +: 22] = mt[t], Platz 0 unbenutzt).
    wire [22*8-1:0]    mt_p = {mt[7], mt[6], mt[5], mt[4], mt[3], mt[2], mt[1], 22'd0};
    always @* begin
        c0 = (vfs > 20'sd0);
        for (t = 1; t <= 7; t = t + 1) begin
            cp[t-1] = mpos[t-1] && (vfe > $signed({1'b0, mt_p[22*t +: 22]}));
            cn[t-1] = mpos[t-1] && ((vfe + $signed({1'b0, mt_p[22*t +: 22]})) > 23'sd0);
        end
    end

    reg                b1v, b1l;
    reg  [14:0]        b1th;
    reg  signed [19:0] b1vf;
    reg  [17:0]        b1g2;
    reg  [1:0]         b1k;
    reg  [12:0]        b1a;
    reg                b2v, b2l;
    reg  [3:0]         b2h;
    reg  signed [19:0] b2vf;
    reg  [17:0]        b2g2;
    reg  [1:0]         b2k;
    reg  [12:0]        b2a;
    // B3 = A/B-Register der Spuren T1 (TA·vf) und T2 (TB·2G)
    reg                b3v, b3l;
    reg  signed [24:0] at1, at2;
    reg  signed [17:0] bt1, bt2;
    reg  [12:0]        b3a;
    reg                b4v, b4l, b5v, b5l, b6v, b6l, b7v, b7l, b8v, b8l, b9v, b9l;
    reg  [12:0]        b4a, b5a, b6a, b7a, b8a, b9a;
    reg  signed [42:0] mt1, mt2;
    reg  signed [47:0] pt1, pt2;
    reg  signed [24:0] tq;                  // T (A-Register der Spur Q)
    reg  signed [17:0] bq;                  // s_m (B-Register)
    reg  signed [42:0] mq;
    reg  signed [47:0] pq;
    reg  [15:0]        q1w;                 // nach der groben Schiebung
    reg                q1rb, q1ov, q1sg;

    // Popcount der Vergleiche
    function [3:0] pop15;
        input [14:0] v;
        integer u;
        begin
            pop15 = 4'd0;
            for (u = 0; u < 15; u = u + 1)
                pop15 = pop15 + {3'd0, v[u]};
        end
    endfunction

    // Tafel
    // M2 (iverilog -Wall): die vier Tafeln werden außerhalb des always-Blocks gelesen (gleiche Adressen, gleiche Wahl)
    wire [10:0] tab2 = ab2[b2h[0]];
    wire [10:0] tab4 = ab4[{b2h[1:0], b2k[0]}];
    wire [10:0] tab6 = ab6[{b2h[2:0], b2k}];
    wire [10:0] tab8 = ab8[{b2h, b2k}];
    reg  [10:0] tab;
    always @* begin
        case (qc)
        2'd0:    tab = tab2;
        2'd1:    tab = tab4;
        2'd2:    tab = tab6;
        default: tab = tab8;
        endcase
    end
    wire signed [4:0] ta_w = tab[10:6];
    wire signed [5:0] tb_w = tab[5:0];

    // Q-Nachstufe: grobe Schiebung um 8·SHL[5:3] (P mit Vorzeichen auf 64 bit), Rundungsbit, Überlauf
    wire signed [63:0] pq64 = {{16{pq[47]}}, pq};
    wire signed [63:0] pqc  = pq64 >>> {shl[5:3], 3'b000};
    wire        [47:0] pqx  = pq ^ {48{pq[47]}};
    // feine Schiebung um SHL[2:0], + Rundungsbit, Sättigung auf ±31
    wire        [15:0] q2s  = q1w >> shl[2:0];
    wire signed [8:0]  q2r  = $signed({q2s[7], q2s[7:0]}) + $signed({8'd0, q1rb});
    wire signed [5:0]  q2q  = q1ov ? (q1sg ? -6'sd31 : 6'sd31)
                                   : ((q2r > 9'sd31) ? 6'sd31 : ((q2r < -9'sd31) ? -6'sd31 : q2r[5:0]));

    always @(posedge clk) begin
        // ------------------------------------------------ X (Ende c6)
        xx <= sx;
        xy <= sy;
        xg <= sg;
        xj <= jz;
        // ------------------------------------------------ D (Ende c7): Vielfache von G
        if (xv) begin
            vfx    <= {xx, 2'b00};
            vfy    <= {xy, 2'b00};
            g2     <= {xg, 1'b0};
            mt[1]  <= g2w;
            mt[2]  <= g4w;
            mt[3]  <= g4w + g2w;
            mt[4]  <= g8w;
            mt[5]  <= g8w + g2w;
            mt[6]  <= g8w + g4w;
            mt[7]  <= g16w - g2w;
            dj     <= xj;
            dlh    <= xl;
        end
        // ------------------------------------------------ B1: Achse wählen, Vergleiche
        b1th <= {cn[6], cn[5], cn[4], cn[3], cn[2], cn[1], cn[0], c0, cp};
        b1vf <= vfs;
        b1g2 <= g2;
        b1k  <= bi[2:1];
        b1a  <= {bi, dj};
        // ------------------------------------------------ B2: harter Index
        b2h  <= pop15(b1th);
        b2vf <= b1vf;
        b2g2 <= b1g2;
        b2k  <= b1k;
        b2a  <= b1a;
        // ------------------------------------------------ B3: Tafel → A/B-Register T1, T2
        at1 <= {{5{b2vf[19]}}, b2vf};
        bt1 <= {{13{ta_w[4]}}, ta_w};
        at2 <= {7'd0, b2g2};
        bt2 <= {{12{tb_w[5]}}, tb_w};
        b3a <= b2a;
        // ------------------------------------------------ B4 (M), B5 (P), B6 (T), B7 … B9 (Q)
        mt1 <= at1 * bt1;
        mt2 <= at2 * bt2;
        pt1 <= {{5{mt1[42]}}, mt1};
        pt2 <= {{5{mt2[42]}}, mt2};
        tq  <= pt1[24:0] + pt2[24:0];
        bq  <= {1'b0, sm};
        mq  <= tq * bq;
        pq  <= {{5{mq[42]}}, mq};
        b4a <= b3a; b5a <= b4a; b6a <= b5a; b7a <= b6a; b8a <= b7a; b9a <= b8a;
        // ------------------------------------------------ B9: grobe Schiebung, Rundungsbit, Überlauf
        q1w  <= pqc[15:0];
        q1rb <= |(pq & rbm);
        q1ov <= |(pqx & ovm);
        q1sg <= pq[47];
    end

    // ================================================================ Ablauf
    always @(posedge clk) begin
        job_err  <= 1'b0;
        w_en     <= 1'b0;
        w_commit <= 1'b0;
        if (rst) begin
            st     <= D_IDLE;
            sv     <= 7'd0;
            lv     <= 7'd0;
            xv     <= 1'b0;
            xl     <= 1'b0;
            dv     <= 1'b0;
            bon    <= 1'b0;
            bcnt   <= 3'd0;
            b1v    <= 1'b0; b2v <= 1'b0; b3v <= 1'b0; b4v <= 1'b0; b5v <= 1'b0; b6v <= 1'b0; b7v <= 1'b0;
            b8v    <= 1'b0; b9v <= 1'b0;
            b1l    <= 1'b0; b2l <= 1'b0; b3l <= 1'b0; b4l <= 1'b0; b5l <= 1'b0; b6l <= 1'b0; b7l <= 1'b0;
            b8l    <= 1'b0; b9l <= 1'b0;
            jz     <= 10'd0;
            ph     <= 3'd0;
            last_c <= 1'b0;
        end else begin
            // ------------------------------------------------ Lesepipeline
            sv <= {sv[5:0], 1'b0};
            lv <= {lv[5:0], 1'b0};
            xv <= sv[6];
            xl <= lv[6];
            if (sv[6])
                jz <= jz + 10'd1;
            dv <= xv;
            // ------------------------------------------------ Bitfolge: je Zelle Qm Takte
            if (dv) begin
                bon  <= (qm1 != 3'd0);
                bcnt <= 3'd1;
            end else if (bon) begin
                bon  <= (bcnt != qm1);
                bcnt <= bcnt + 3'd1;
            end
            b1v <= dv || bon;
            b1l <= (dv || bon) && dlh && (bi == qm1);
            b2v <= b1v; b2l <= b1l;
            b3v <= b2v; b3l <= b2l;
            b4v <= b3v; b4l <= b3l;
            b5v <= b4v; b5l <= b4l;
            b6v <= b5v; b6l <= b5l;
            b7v <= b6v; b7l <= b6l;
            b8v <= b7v; b8l <= b7l;
            b9v <= b8v; b9l <= b8l;
            // ------------------------------------------------ B10: Softwert schreiben
            if (b9v) begin
                w_en   <= 1'b1;
                w_addr <= b9a;
                w_data <= q2q;
            end
            if (b9v && b9l) begin
                st       <= D_END;
            end
            // ------------------------------------------------ Zustände
            case (st)
            D_IDLE: begin
                if (job_valid) begin
                    if (job_stufe == 4'd15) begin
                        job_err <= 1'b1;
                    end else begin
                        qc      <= qcode(job_stufe);
                        qm1     <= {qcode(job_stufe), 1'b1};
                        mpos    <= (qcode(job_stufe) == 2'd0) ? 7'b0000000 :
                                   (qcode(job_stufe) == 2'd1) ? 7'b0000001 :
                                   (qcode(job_stufe) == 2'd2) ? 7'b0000111 : 7'b1111111;
                        sm      <= job_sm;
                        shl     <= job_shl;
                        rbm     <= rbm_n;
                        ovm     <= ovm_n;
                        stufe_r <= job_stufe;
                        kenn_r  <= job_kenn;
                        cj      <= 10'd0;
                        cm      <= 4'd0;
                        cl      <= 6'd0;
                        ci      <= 6'd0;
                        ph      <= 3'd0;
                        jz      <= 10'd0;
                        last_c  <= 1'b0;
                        st      <= D_WAIT;
                    end
                end
            end
            D_WAIT: begin
                if (w_ready)
                    st <= D_RUN;
            end
            D_RUN: begin
                if (!last_c) begin
                    ph <= (ph == qm1) ? 3'd0 : (ph + 3'd1);
                    if (ph == 3'd0) begin
                        rd_j  <= cj;
                        rd_m  <= cm;
                        rd_i  <= ci;
                        sv[0] <= 1'b1;
                        lv[0] <= (cj == 10'd519);
                        last_c <= (cj == 10'd519);
                        cj    <= cj + 10'd1;
                        if (cl == 6'd39) begin
                            cl <= 6'd0;
                            ci <= 6'd0;
                            cm <= cm + 4'd1;
                        end else begin
                            cl <= cl + 6'd1;
                            // Träger überspringt die Piloten (i = 5, 16, 27, 38)
                            ci <= ((ci == 6'd4) || (ci == 6'd15) || (ci == 6'd26) || (ci == 6'd37)) ? (ci + 6'd2)
                                                                                                     : (ci + 6'd1);
                        end
                    end
                end
            end
            default: begin              // D_END: einen Takt nach dem letzten Wert
                w_commit <= 1'b1;
                w_stufe  <= stufe_r;
                w_kenn   <= kenn_r;
                st       <= D_IDLE;
            end
            endcase
        end
    end

    // bewusst ungenutzte Bits (Fenster der Schieber, obere Produktbits)
    wire unused_ok = &{1'b0, pg[14:0], pt1[47:25], pt2[47:25], pqc[63:16], q2s[15:8]};

    // ================================================================ Beobachtung
    generate
        if (BEOB != 0) begin : g_beob
            reg         ozv, ohv;
            reg  [9:0]  ozj, ohj;
            reg  [17:0] ozx, ozy;
            reg  [16:0] ozg;
            reg  [2:0]  ohi;
            reg  [3:0]  ohh;
            always @(posedge clk) begin
                ozv <= !rst && xv;
                ozj <= xj;
                ozx <= xx;
                ozy <= xy;
                ozg <= xg;
                ohv <= !rst && b2v;
                ohj <= b2a[9:0];
                ohi <= b2a[12:10];
                ohh <= b2h;
            end
            assign bz_valid = ozv;
            assign bz_j     = ozj;
            assign bz_x     = ozx;
            assign bz_y     = ozy;
            assign bz_g     = ozg;
            assign bh_valid = ohv;
            assign bh_i     = ohi;
            assign bh_j     = ohj;
            assign bh_h     = ohh;
        end else begin : g_ohne
            assign bz_valid = 1'b0;
            assign bz_j     = 10'd0;
            assign bz_x     = 18'd0;
            assign bz_y     = 18'd0;
            assign bz_g     = 17'd0;
            assign bh_valid = 1'b0;
            assign bh_i     = 3'd0;
            assign bh_j     = 10'd0;
            assign bh_h     = 4'd0;
        end
    endgenerate
endmodule

`default_nettype wire
