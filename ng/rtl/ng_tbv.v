// ng_tbv.v - T3-Dekoder: Viterbi für den umlaufenden Faltungskode K = 7, Rate 1/3 (Steuerwort, Systemblock, Anfrage)
//            (HNAP-NG Stufe C, Meilenstein C3, Arbeitspaket C3.6)
//
// Verbindlich: ng/fpga/c3_naht.md §5 („Naht“: Signale, Arbeitsweise, Zeitvorgabe, Speicher), ng/fpga/einbau_plan_c.md
// §2.1 Nr. 14 und §5.3 Zeile C3.6 („Plan“); Rechenvorschrift E4 … E9 im Kopf von ng/sim/tbv_fest.py („TV“, bitgenaues
// Modell; Funktionen zweigmetriken, dekodiere, bester, rueckverfolgung; Vektoren tbv_fest.py --vektoren → ng/tb/tbv/vek).
// Prüfstand ng/tb/tbv. Einziger Auftraggeber ist ng_sw_rx (C3.9, Instanz u_ntv in ng_rx_chain, Reset ng_rst).
//
//   Auftrag (tv_job_k = K) ─► je Schritt t drei Softbit-Anforderungen (Strom 0, 1, 2; Kodebit k = t mod K) ─► Antworten
//   {z, m} ─► Zweigmetriken je Schmetterling ─► ACS, 4 Schmetterlinge je Takt, Pfadmetriken 9 bit modulo 512 in 8 Bänken
//   LUT-RAM ─► Entscheidungsworte 2 × 32 bit je Schritt im Blockspeicher (ein RAMB18, 512 × 32) ─► bester Endzustand
//   (Folge 0 … 63) ─► Rückverfolgung, ein Schritt je Takt ─► K Blockbits über tv_out_*
//
// Rechnung (TV, Wort für Wort; T = 4K Schritte, t0 = ⌊3K/2⌋; K = 36 / 64 / 34 → T = 144 / 256 / 136, t0 = 54 / 96 / 51)
//   E4  Zweigmetrik je Schritt t und Marke λ = 4·c0 + 2·c1 + c2: BM(λ) = Σ_i [c_i ≠ z_i]·m_i (0 … 36), mit (z_i, m_i) =
//       Antwort auf (Strom i, k = t mod K). m = 0 ist Löschung (z ohne Wirkung). Gegenzweig BM(7 − λ) = BM(~λ).
//   E5  Marke des Schmetterlings s = 0 … 31: λ_s = 4·par(2s & 0x6D) + 2·par(2s & 0x4F) + par(2s & 0x57) (f_lam).
//       s → 2s und s + 32 → 2s + 1 tragen λ_s, s → 2s + 1 und s + 32 → 2s tragen 7 − λ_s.
//   E6  a = PM[s], b = PM[s + 32]; m0 = a + BM(λ_s), m1 = b + BM(7 − λ_s), m2 = a + BM(7 − λ_s), m3 = b + BM(λ_s), alles
//       modulo 512; d0 = (1 ≤ (m0 − m1) mod 512 ≤ 255), PM'[2s] = d0 ? m1 : m0; d1 = (1 ≤ (m2 − m3) mod 512 ≤ 255),
//       PM'[2s + 1] = d1 ? m3 : m2 (Gleichstand → 0). Entscheidungswort D[t] Bit 2s = d0, Bit 2s + 1 = d1.
//       Anfang: alle 64 PM = 0. Keine Normierung (TV E6: jede verglichene Differenz liegt unter 256).
//   E8  bester Endzustand nach Schritt T − 1: s* = 0; für s = 1 … 63: s* ← s, wenn ((PM[s] − PM[s*]) mod 512) ≥ 256.
//   E9  Rückverfolgung ab s*: für t = T − 1 … t0: ist t ≤ t0 + K − 1, so ist Blockbit b_(t mod K) = s & 1; dann
//       s ← (s >> 1) | (D[t][s] << 5). Ausgabe in dieser Reihenfolge: tv_out_idx = t mod K, tv_out_bit = b_(t mod K),
//       erster Puls idx = (t0 + K − 1) mod K = 17 / 31 / 16, letzter (tv_out_last) idx = t0 mod K = 18 / 32 / 17.
//
// Aufbau
//   Gruppe g = 0 … 7 eines Schritts = Schmetterlinge s = 4g + j (j = 0 … 3, Einheit g_bf[j]), neue Zustände 8g … 8g + 7.
//   Stufe 0 (Takt der Ausgabe von (t, g)): Lesen von PM[4g + j] und PM[4g + j + 32] aus den Bänken, Kreuzschiene,
//     Zweigmetriken BM(λ_s), BM(7 − λ_s) aus den drei Softbits des Schritts (sbc_r) → Register a_q, b_q, bl_q, bg_q.
//   Stufe 1: m0 … m3, Vergleich modulo 512 über das Vorzeichen der 9-bit-Differenz (eine Stufe), Wahl → n0_q, n1_q
//     (Zustände 8g + 2j, 8g + 2j + 1); d0, d1 in die Sammelregister c0_r (alle d0 = Zustände 2s) und c1_r (alle d1).
//   Stufe 2: Schreiben der 8 neuen PM in die Bänke; nach Gruppe 7 Entscheidungswort 0 (= c0_r) an {t, 0}, einen Takt
//     später Wort 1 (= c1_r, gehalten in h1_r) an {t, 1}.
//   Gruppe (t + 1, g') liest Zustände, die die Gruppen ⌊g'/2⌋ und 4 + ⌊g'/2⌋ von Schritt t schreiben; zwischen Lesen in
//   Stufe 0 und lesbarem Ergebnis liegen 3 Takte, verlangt sind höchstens 4 (TV Kopf „Takte“) – die Schritte folgen
//   einander ohne Pause.
//
// ENTSCHEIDUNGEN dieses Moduls (wo Naht und TV eine Einzelheit offen lassen; (A) = Abweichung von der Naht)
//   (E1) (A) Entscheidungsspeicher 512 × 32 (ein RAMB18) mit Wort w = Zustandsbit x[0] und Bit x[5:1]: Wort 0 trägt die
//        Entscheidungen der geraden Zustände 2s (d0), Wort 1 die der ungeraden 2s + 1 (d1), jeweils Bit s. Die Naht §5.2
//        nennt die Adresse {t, s[5]} mit Bit s[4:0]. Grund: s[5] entsteht erst im vorigen Rückverfolgungsschritt aus dem
//        gelesenen Entscheidungsbit; mit registriertem Speicherausgang (2 Takte Leselatenz) bräuchte jeder Schritt 3 Takte
//        (Steuerwort 270 statt 90) oder zwei Lesezugriffe. Das Bit s_t[0] ist 3 Schritte vorher bekannt (s_t[0] =
//        s_(t+3)[3]): die Adresse für Schritt t wird im Takt gebildet, in dem Schritt t + 3 zurückverfolgt wird, und die
//        Rückverfolgung läuft mit einem Schritt je Takt. Preis: Halteregister h1_r (32 bit) für das zweite Wort.
//   (E2) Pfadmetriken in 8 Bänken LUT-RAM zu 16 × 9 bit: Bank {x[1:0], x[2] ^ x[5]} des Zustands x, Adresse
//        {Hälfte, x[5], x[4:3]}; Schritt t liest die Hälfte t[0] und schreibt die Hälfte ~t[0]. Jede Gruppe liest
//        und schreibt jede Bank genau einmal (Lesen 4g + j + 32h: Bank {j, g[0] ^ h}; Schreiben 8g + i: Bank
//        {i[1:0], i[2] ^ g[2]}). Die Anfangsmetriken 0 entstehen durch Nullsetzen der Leseregister a_q, b_q in Schritt 0
//        (fs_r), der Speicher wird nie gelöscht.
//   (E3) Bester Endzustand (E8) wörtlich als Folge s = 0 … 63 mit einem Vergleicher, ein Zustand je Takt über den Lesepfad
//        der Stufe 0 (64 Takte). Ein Vergleicherbaum über die 8 neuen Werte des letzten Schritts spart rund 60 Takte und
//        kostet rund 100 LUT; die Zeitvorgabe hält auch so (Takte unten).
//   (E4) Softbits: nach der Übernahme der Softbits eines Schritts (Übergabe sbn_r → sbc_r) folgen die drei Anforderungen
//        des nächsten Schritts in drei Takten (Strom 0, 1, 2). Antworten werden nur im Zustand S_ACS angenommen und in
//        ihrer Reihenfolge den Strömen 0, 1, 2 zugeordnet. Bei Antworten nach höchstens 3 Takten stehen die Softbits einen
//        Takt vor Bedarf bereit; kommen sie später, wartet der ACS (keine bestimmte Latenz vorausgesetzt, Naht §5.1).
//        Offen sind höchstens 3 Anforderungen (Naht: höchstens 8).
//   (E5) Nach rst ist tv_job_ready RUHE = 3 Takte lang 0 (ruhe_r) und während rst selbst 0: eine Anforderung aus dem
//        Takt des Rücksetzens wird spätestens 3 Takte später beantwortet und trifft so keinen neuen Auftrag (ng_sw_rx
//        beantwortet bisher ohne Reset, ng_sw_rx.v:329-335; der Prüfstand fährt das mit verfälschten späten Antworten).
//   (E6) tv_busy = 1 vom Takt nach der Annahme bis einschließlich des Takts mit tv_out_last; tv_job_ready = 1 frühestens
//        im Takt danach (ein Folgeauftrag wird dort angenommen). tv_out_idx, tv_out_bit halten nach dem letzten Puls.
//   (E7) Zweigmetriken je Schmetterling direkt aus den drei Softbits (Gatter + zwei Addierer, f_bm), ohne Speicher der
//        acht BM eines Schritts; die Marke λ_s hängt nur von der Gruppe ab (f_lam, konstante Polynome).
//   (E8) Andere K als 36, 64, 34 (Naht: nicht festgelegt): der Ablauf endet trotzdem (8-bit-Zähler laufen um), die
//        Ausgabe ist ohne Bedeutung.
//
// Takte (aus dem Ablauf gezählt, nicht gemessen; gemessen in ng/tb/tbv), Annahme im Takt a, Antwortlatenz L ∈ 1 … 3:
//   Anforderungen a + 1 … a + 3, Übergabe a + 4 + L, Schritt 0 ab a + 5 + L; 8 Takte je Schritt ohne Pause → letzte
//   Gruppe a + 4 + L + 8T; Suche 64 Zustände + 1 Takt Vergleich; Rückverfolgung 3 Takte Vorlauf (Adressregister,
//   Speicher, Ausgangsregister), dann T − t0 Schritte; tv_out_last einen Takt nach dem letzten Schritt.
//   Dauer vom Takt der Annahme bis tv_out_last = 8T + 73 + L + (T − t0), bei L = 3 also 1 318 / 2 284 / 1 249 Takte
//   (bei L = 1 zwei weniger; ebenso in einem taktgenauen Python-Nachbild dieses Moduls gegen die 36 Vektoren nachgezählt),
//   Vorgabe Naht §5.2 36·K + 104 = 1 400 / 2 408 / 1 328 (TV rechnet für seinen Aufbau 1 250 / 2 216 / 1 181).
// Fläche (S, Bauteile gezählt, keine Synthese): Pfadmetriken 8 × 16 × 9 LUT-RAM ≈ 64 LUT, Kreuzschienen Lesen und Schreiben
//   je 72 Bit-Weichen ≈ 2 × 36 LUT, Zweigmetriken 4 × 2 × ≈ 10 LUT, ACS 4 × (4 Addierer + 2 Subtrahierer 9 bit + Wahl)
//   ≈ 4 × 68 LUT, Schreibweiche Entscheidungswort ≈ 16 … 32, Suche ≈ 32, Rückverfolgung ≈ 45, Anforderung, Übergabe,
//   Auftrag und Ablauf ≈ 65: zusammen ≈ 690 LUT (Plan: 600); ≈ 480 Register; 1 RAMB18 (Entscheidungen, mit
//   Ausgangsregister); kein DSP. Längste Wege (S): Stufe 1 = Addierer → Subtrahierer → Nulltest → Wahl (≈ 6 ns);
//   Stufe 0 = Bankadresse → LUT-RAM → Kreuzschiene (≈ 5 ns); alle übrigen kürzer.
// Beobachtung: der Prüfstand ng/tb/tbv liest über Hierarchienamen v1_r, ts1_r, g1_r, bml_w, bmg_w (Zweigmetriken in
//   Stufe 1), v2_r, ts2_r, g2_r, nv_w (neue Pfadmetriken in Stufe 2), dwe, dwa, dwd (Schreibport der Entscheidungen),
//   bss_r, bsv_r (bester Endzustand und seine Metrik), q2v_r, ct_r, tbs_r (Zustand der Rückverfolgung je Schritt) –
//   diese Namen nicht umbenennen.
`timescale 1ns/1ps
`default_nettype none

module ng_tbv (
    input  wire       clk,
    input  wire       rst,              // synchron, aktiv 1 (ng_rst in ng_rx_chain)
    // ---- Auftrag (Naht §5.1) ------------------------------------------------------------------------------------
    input  wire       tv_job_valid,
    output wire       tv_job_ready,     // 1 nur im Ruhezustand (E5, E6)
    input  wire [6:0] tv_job_k,         // Blocklänge K = 36, 64 oder 34
    // ---- Softbits von ng_sw_rx ----------------------------------------------------------------------------------
    output wire       tv_sb_re,         // je Anforderung ein Takt
    output wire [1:0] tv_sb_strom,      // Strom 0, 1, 2 (Polynom 0x6D, 0x4F, 0x57)
    output wire [5:0] tv_sb_k,          // Kodebit k = 0 … K − 1
    input  wire       tv_sb_valid,      // je Anforderung genau eine Antwort, in Reihenfolge, 1 … 3 Takte später
    input  wire [4:0] tv_sb_data,       // {z, m[3:0]} nach TV E3
    // ---- Blockbits an ng_sw_rx (kein Gegendruck) ----------------------------------------------------------------
    output reg        tv_out_valid,
    output reg  [5:0] tv_out_idx,       // m = t mod K; block[K − 1 − m] = b_m
    output reg        tv_out_bit,
    output reg        tv_out_last,
    output wire       tv_busy           // Annahme … tv_out_last
);
    // ================================================================== Konstanten
    localparam [6:0] POLY0 = 7'h6D;                     // Strom 0 (TV K1, steuer.py POLY T3)
    localparam [6:0] POLY1 = 7'h4F;                     // Strom 1
    localparam [6:0] POLY2 = 7'h57;                     // Strom 2
    localparam [1:0] RUHE  = 2'd3;                      // Takte nach rst ohne Annahme (E5)

    localparam [2:0] S_IDLE  = 3'd0,                    // Ruhe, tv_job_ready
                     S_ACS   = 3'd1,                    // Softbits anfordern, ACS über T Schritte
                     S_SUCH  = 3'd2,                    // bester Endzustand (E8)
                     S_RUECK = 3'd3,                    // Rückverfolgung und Ausgabe (E9)
                     S_ENDE  = 3'd4;                    // tv_out_last steht an

    // Zweigmarke λ_s des Schmetterlings s (TV E5): {par(2s & 0x6D), par(2s & 0x4F), par(2s & 0x57)}
    function [2:0] f_lam;
        input [4:0] f_s;
        begin
            f_lam = {^({1'b0, f_s, 1'b0} & POLY0), ^({1'b0, f_s, 1'b0} & POLY1), ^({1'b0, f_s, 1'b0} & POLY2)};
        end
    endfunction
    // Zweigmetrik BM(λ) = Σ_i [c_i ≠ z_i]·m_i (TV E4); f_l = λ = {c0, c1, c2}, f_sb = {sb2, sb1, sb0} je {z, m[3:0]}
    function [5:0] f_bm;
        input [2:0]  f_l;
        input [14:0] f_sb;
        begin
            f_bm = {2'b00, ((f_l[2] ^ f_sb[4])  ? f_sb[3:0]   : 4'd0)}
                 + {2'b00, ((f_l[1] ^ f_sb[9])  ? f_sb[8:5]   : 4'd0)}
                 + {2'b00, ((f_l[0] ^ f_sb[14]) ? f_sb[13:10] : 4'd0)};
        end
    endfunction
    // einer von vier 9-bit-Werten
    function [8:0] f_sel4;
        input [35:0] f_v;
        input [1:0]  f_i;
        begin
            case (f_i)
                2'd0:    f_sel4 = f_v[8:0];
                2'd1:    f_sel4 = f_v[17:9];
                2'd2:    f_sel4 = f_v[26:18];
                default: f_sel4 = f_v[35:27];
            endcase
        end
    endfunction

    // ================================================================== Register
    reg  [2:0]  st_r;
    reg  [1:0]  ruhe_r;
    // Auftrag
    reg  [7:0]  tl_r;                   // T − 1 = 4K − 1
    reg  [7:0]  ta_r;                   // t0 = ⌊3K/2⌋
    reg  [7:0]  te_r;                   // t0 + K − 1
    reg  [5:0]  km1_r;                  // K − 1
    // Softbit-Anforderungen und Antworten (E4)
    reg         rq_on_r;                // es stehen noch Schritte zur Anforderung an
    reg  [1:0]  rq_i_r;                 // nächster Strom, 3 = alle drei angefordert
    reg  [5:0]  rq_k_r;                 // k = pt_r mod K
    reg  [7:0]  pt_r;                   // Schritt, dessen Softbits angefordert bzw. gesammelt werden
    reg  [1:0]  rc_r;                   // angenommene Antworten dieses Schritts
    reg         cmpl_r;                 // alle drei Antworten da
    reg  [14:0] sbn_r;                  // gesammelte Softbits {sb2, sb1, sb0}
    reg  [14:0] sbc_r;                  // Softbits des Schritts im ACS
    // ACS-Ablauf
    reg         go_r;                   // Gruppe (t_r, g_r) in diesem Takt ausgeben
    reg         wt_r;                   // wartet auf die Softbits des nächsten Schritts
    reg         ls_r;                   // t_r = T − 1
    reg         fs_r;                   // t_r = 0: Anfangsmetriken 0
    reg  [2:0]  g_r;
    reg  [7:0]  t_r;
    // Stufen
    reg         v1_r, v2_r;
    reg  [2:0]  g1_r, g2_r;
    reg  [7:0]  ts1_r, ts2_r;
    reg  [31:0] c0_r, c1_r;             // Entscheidungen d0 bzw. d1, Bit s = 4g + j
    reg  [31:0] h1_r;                   // Wort 1 bis zum Schreiben (E1)
    reg         hw_r;
    reg  [7:0]  ht_r;
    // Suche (E8)
    reg         sc_go_r, sc1_r;
    reg  [5:0]  sx_r, x1_r;
    reg  [5:0]  bss_r;                  // bester Endzustand
    reg  [8:0]  bsv_r;                  // seine Pfadmetrik
    // Rückverfolgung (E9)
    reg  [1:0]  pf_r;                   // Vorlauf: Adressen der Schritte T − 1, T − 2, T − 3
    reg         ia_on_r;                // Adressen werden ausgegeben
    reg         ai_r, q1v_r, q2v_r;     // gültig: Adressregister, Speicherregister, Ausgangsregister
    reg  [7:0]  ia_r;                   // Schritt der nächsten Adresse
    reg  [7:0]  ct_r;                   // Schritt der Rückverfolgung
    reg  [5:0]  ix_r;                   // ct_r mod K
    reg  [5:0]  tbs_r;                  // Zustand s_ct
    reg  [8:0]  dra_r;                  // Leseadresse {t, w}

    // ================================================================== Auftrag
    assign tv_job_ready = (st_r == S_IDLE) && (ruhe_r == 2'd0) && !rst;
    assign tv_busy      = (st_r != S_IDLE);
    wire        job_acc = tv_job_valid && tv_job_ready;
    wire [7:0]  jk3     = {1'b0, tv_job_k} + {tv_job_k, 1'b0};      // 3K
    wire [7:0]  jt0     = {1'b0, jk3[7:1]};                          // t0 = ⌊3K/2⌋
    wire [7:0]  jtl     = {tv_job_k[5:0], 2'b00} - 8'd1;             // T − 1 = 4K − 1 (K = 64: 255)
    wire [7:0]  jte     = jt0 + {1'b0, tv_job_k} - 8'd1;             // t0 + K − 1
    wire [5:0]  jkm1    = tv_job_k[5:0] - 6'd1;                      // K − 1 (K = 64: 63)

    // ================================================================== Softbits
    assign tv_sb_re    = rq_on_r && (rq_i_r != 2'd3);
    assign tv_sb_strom = rq_i_r;
    assign tv_sb_k     = rq_k_r;
    wire   sb_acc      = tv_sb_valid && (st_r == S_ACS);
    // Übergabe sbn_r → sbc_r und Beginn des nächsten Schritts: wartend oder im Takt der letzten Gruppe
    wire   tr_w        = cmpl_r && (wt_r || (go_r && (g_r == 3'd7) && !ls_r));

    // ================================================================== Pfadmetriken (E2)
    wire [2:0]  g0  = (st_r == S_SUCH) ? sx_r[4:2] : g_r;           // Gruppe der Stufe 0
    wire        rp0 = t_r[0];                                       // gelesene Hälfte (Suche: ~(T − 1)[0])
    wire        wp2 = ~ts2_r[0];                                    // geschriebene Hälfte
    wire [71:0] pq_w;                                               // Leseausgang je Bank
    wire [35:0] aq_w, bq_w;                                         // PM[4g + j], PM[4g + j + 32] (Stufe-0-Register)
    wire [23:0] bml_w, bmg_w;                                       // BM(λ_s), BM(7 − λ_s) (Stufe-0-Register)
    wire [71:0] nv_w;                                               // Wert i = neue PM von Zustand 8g + i
    wire [3:0]  d0_w, d1_w;                                         // Entscheidungen in Stufe 1

    genvar gb;
    generate
        for (gb = 0; gb < 8; gb = gb + 1) begin : g_bank
            localparam integer U = gb / 2;                          // Bank (u, c): u = x[1:0]
            localparam [0:0]   C = (gb % 2 == 1) ? 1'b1 : 1'b0;     //              c = x[2] ^ x[5]
            (* ram_style = "distributed" *)
            reg  [8:0] pm [0:15];
            wire [3:0] ra = {rp0, g0[0] ^ C, g0[2:1]};              // Zustand 4g + u + 32·(c ^ g[0])
            // Stufe 2: Bank (u, c) bekommt den Wert i = {c ^ g[2], u} (Zustand 8g + i)
            wire [8:0] wd = (C ^ g2_r[2]) ? nv_w[9*(U+4) +: 9] : nv_w[9*U +: 9];
            always @(posedge clk) begin
                if (v2_r)
                    pm[{wp2, g2_r}] <= wd;
            end
            assign pq_w[9*gb +: 9] = pm[ra];
        end
    endgenerate

    // ================================================================== Schmetterlinge (Stufen 0 und 1)
    genvar gj;
    generate
        for (gj = 0; gj < 4; gj = gj + 1) begin : g_bf
            localparam [1:0] J = (gj == 0) ? 2'd0 : (gj == 1) ? 2'd1 : (gj == 2) ? 2'd2 : 2'd3;
            // Stufe 0: a aus Bank (j, g[0]), b aus Bank (j, ~g[0]); Zweigmetriken der Marke λ_s, s = 4g + j
            wire [8:0] rd_a = g0[0] ? pq_w[9*(2*gj+1) +: 9] : pq_w[9*(2*gj) +: 9];
            wire [8:0] rd_b = g0[0] ? pq_w[9*(2*gj) +: 9]   : pq_w[9*(2*gj+1) +: 9];
            wire [2:0] lam  = f_lam({g0, J});
            reg  [8:0] a_q, b_q;
            reg  [5:0] bl_q, bg_q;
            always @(posedge clk) begin
                a_q  <= fs_r ? 9'd0 : rd_a;
                b_q  <= fs_r ? 9'd0 : rd_b;
                bl_q <= f_bm(lam, sbc_r);
                bg_q <= f_bm(~lam, sbc_r);
            end
            // Stufe 1: ACS (TV E6), alles modulo 512
            wire [8:0] m0 = a_q + {3'd0, bl_q};                     // s → 2s, λ_s
            wire [8:0] m1 = b_q + {3'd0, bg_q};                     // s + 32 → 2s, 7 − λ_s
            wire [8:0] m2 = a_q + {3'd0, bg_q};                     // s → 2s + 1, 7 − λ_s
            wire [8:0] m3 = b_q + {3'd0, bl_q};                     // s + 32 → 2s + 1, λ_s
            wire [8:0] x0 = m0 - m1;
            wire [8:0] x1 = m2 - m3;
            wire       d0 = ~x0[8] & (|x0[7:0]);                    // 1 ≤ (m0 − m1) mod 512 ≤ 255
            wire       d1 = ~x1[8] & (|x1[7:0]);
            reg  [8:0] n0_q, n1_q;
            always @(posedge clk) begin
                n0_q <= d0 ? m1 : m0;                               // Zustand 8g + 2j
                n1_q <= d1 ? m3 : m2;                               // Zustand 8g + 2j + 1
            end
            assign aq_w[9*gj +: 9]   = a_q;
            assign bq_w[9*gj +: 9]   = b_q;
            assign bml_w[6*gj +: 6]  = bl_q;
            assign bmg_w[6*gj +: 6]  = bg_q;
            assign nv_w[18*gj +: 18] = {n1_q, n0_q};
            assign d0_w[gj]          = d0;
            assign d1_w[gj]          = d1;
        end
    endgenerate

    // ================================================================== Entscheidungen (E1): 512 × 32, ein RAMB18
    wire        dw0 = v2_r && (g2_r == 3'd7);                       // Stufe 2 der letzten Gruppe: Wort 0
    wire        dwe = dw0 || hw_r;
    wire [8:0]  dwa = hw_r ? {ht_r, 1'b1} : {ts2_r, 1'b0};
    wire [31:0] dwd = hw_r ? h1_r : c0_r;
    (* ram_style = "block" *)
    reg  [31:0] dmem [0:511];
    reg  [31:0] dq1_r, dq2_r;                                       // Speicherregister, Ausgangsregister
    always @(posedge clk) begin
        if (dwe)
            dmem[dwa] <= dwd;
        dq1_r <= dmem[dra_r];
    end
    always @(posedge clk)
        dq2_r <= dq1_r;

    // ================================================================== Suche (E8), Rückverfolgung (E9)
    wire [8:0]  sv_w = x1_r[5] ? f_sel4(bq_w, x1_r[1:0]) : f_sel4(aq_w, x1_r[1:0]);   // PM[x]
    wire [8:0]  sd_w = sv_w - bsv_r;                                // Bit 8: PM[x] echt kleiner (modulo 512)
    wire        tb_w = (pf_r == 2'd0) ? bss_r[0] :                  // Wort von Schritt T − 1 … T − 3: s*[0], s*[1], s*[2]
                       (pf_r == 2'd1) ? bss_r[1] :
                       (pf_r == 2'd2) ? bss_r[2] : tbs_r[3];        // danach s_(t+3)[3] = s_t[0]
    wire        tb_d = dq2_r[tbs_r[5:1]];                           // D[t][s] = Wort s[0], Bit s[5:1]

    // ================================================================== Ablauf (mit Reset)
    always @(posedge clk) begin
        if (rst) begin
            st_r         <= S_IDLE;
            ruhe_r       <= RUHE;
            rq_on_r      <= 1'b0;
            rq_i_r       <= 2'd3;
            rc_r         <= 2'd0;
            cmpl_r       <= 1'b0;
            go_r         <= 1'b0;
            wt_r         <= 1'b0;
            v1_r         <= 1'b0;
            v2_r         <= 1'b0;
            hw_r         <= 1'b0;
            sc_go_r      <= 1'b0;
            sc1_r        <= 1'b0;
            ia_on_r      <= 1'b0;
            ai_r         <= 1'b0;
            q1v_r        <= 1'b0;
            q2v_r        <= 1'b0;
            tv_out_valid <= 1'b0;
            tv_out_last  <= 1'b0;
        end else begin
            tv_out_valid <= 1'b0;
            tv_out_last  <= 1'b0;
            if (ruhe_r != 2'd0)
                ruhe_r <= ruhe_r - 2'd1;
            v1_r  <= go_r;
            v2_r  <= v1_r;
            hw_r  <= dw0;
            sc1_r <= sc_go_r;
            ai_r  <= ia_on_r;
            q1v_r <= ai_r;
            q2v_r <= q1v_r;
            // ---- Softbits: Anforderung, Übergabe, Antworten
            if (tv_sb_re)
                rq_i_r <= rq_i_r + 2'd1;
            if (tr_w) begin
                cmpl_r <= 1'b0;
                if (pt_r == tl_r)
                    rq_on_r <= 1'b0;
                else
                    rq_i_r <= 2'd0;
            end
            if (sb_acc) begin
                if (rc_r == 2'd2) begin
                    rc_r   <= 2'd0;
                    cmpl_r <= 1'b1;
                end else begin
                    rc_r <= rc_r + 2'd1;
                end
            end
            // ---- Zustände
            case (st_r)
                S_IDLE: begin
                    if (job_acc) begin
                        st_r    <= S_ACS;
                        rq_on_r <= 1'b1;
                        rq_i_r  <= 2'd0;
                        rc_r    <= 2'd0;
                        cmpl_r  <= 1'b0;
                        wt_r    <= 1'b1;
                        go_r    <= 1'b0;
                    end
                end
                S_ACS: begin
                    if (tr_w) begin
                        go_r <= 1'b1;
                        wt_r <= 1'b0;
                    end else if (go_r && (g_r == 3'd7)) begin
                        go_r <= 1'b0;
                        if (ls_r) begin
                            st_r    <= S_SUCH;
                            sc_go_r <= 1'b1;
                        end else begin
                            wt_r <= 1'b1;
                        end
                    end
                end
                S_SUCH: begin
                    if (sc_go_r && (sx_r == 6'd63))
                        sc_go_r <= 1'b0;
                    if (sc1_r && (x1_r == 6'd63)) begin
                        st_r    <= S_RUECK;
                        ia_on_r <= 1'b1;
                    end
                end
                S_RUECK: begin
                    if (ia_on_r && (ia_r == ta_r))
                        ia_on_r <= 1'b0;
                    if (q2v_r) begin
                        if (ct_r <= te_r) begin
                            tv_out_valid <= 1'b1;
                            tv_out_last  <= (ct_r == ta_r);
                        end
                        if (ct_r == ta_r)
                            st_r <= S_ENDE;
                    end
                end
                default: begin                                      // S_ENDE
                    st_r <= S_IDLE;
                end
            endcase
        end
    end

    // ================================================================== Daten (ohne Reset)
    always @(posedge clk) begin
        // ---- Auftrag
        if (job_acc) begin
            tl_r   <= jtl;
            ta_r   <= jt0;
            te_r   <= jte;
            km1_r  <= jkm1;
            pt_r   <= 8'd0;
            rq_k_r <= 6'd0;
        end
        // ---- Antworten in Reihenfolge den Strömen 0, 1, 2 zuordnen
        if (sb_acc) begin
            case (rc_r)
                2'd0:    sbn_r[4:0]   <= tv_sb_data;
                2'd1:    sbn_r[9:5]   <= tv_sb_data;
                default: sbn_r[14:10] <= tv_sb_data;
            endcase
        end
        // ---- Übergabe an den ACS, Gruppenzähler
        if (tr_w) begin
            sbc_r <= sbn_r;
            t_r   <= pt_r;
            ls_r  <= (pt_r == tl_r);
            fs_r  <= (pt_r == 8'd0);
            g_r   <= 3'd0;
            if (pt_r != tl_r) begin
                pt_r   <= pt_r + 8'd1;
                rq_k_r <= (rq_k_r == km1_r) ? 6'd0 : rq_k_r + 6'd1;
            end
        end else if (go_r) begin
            g_r <= g_r + 3'd1;
            if ((g_r == 3'd7) && ls_r)
                t_r <= t_r + 8'd1;                                  // Suche liest die Hälfte ~(T − 1)[0]
        end
        // ---- Stufen 1 und 2
        g1_r  <= g_r;
        ts1_r <= t_r;
        g2_r  <= g1_r;
        ts2_r <= ts1_r;
        if (v1_r) begin
            c0_r <= {d0_w, c0_r[31:4]};
            c1_r <= {d1_w, c1_r[31:4]};
        end
        if (dw0) begin
            h1_r <= c1_r;
            ht_r <= ts2_r;
        end
        // ---- Suche: Zustand x je Takt, Vergleich einen Takt später
        if (st_r != S_SUCH)
            sx_r <= 6'd0;
        else if (sc_go_r)
            sx_r <= sx_r + 6'd1;
        x1_r <= sx_r;
        if (sc1_r && ((x1_r == 6'd0) || sd_w[8])) begin
            bsv_r <= sv_w;
            bss_r <= x1_r;
        end
        // ---- Rückverfolgung: Adresse für Schritt ia_r, Verbrauch von Schritt ct_r drei Takte später
        if (st_r != S_RUECK) begin
            pf_r <= 2'd0;
            ia_r <= tl_r;
            ct_r <= tl_r;
            ix_r <= km1_r;
        end else begin
            if (ia_on_r) begin
                dra_r <= {ia_r, tb_w};
                ia_r  <= ia_r - 8'd1;
                if (pf_r != 2'd3)
                    pf_r <= pf_r + 2'd1;
            end
            if (!q2v_r) begin
                tbs_r <= bss_r;
            end else begin
                tbs_r      <= {tb_d, tbs_r[5:1]};
                ct_r       <= ct_r - 8'd1;
                ix_r       <= (ix_r == 6'd0) ? km1_r : ix_r - 6'd1;
                tv_out_bit <= tbs_r[0];
                tv_out_idx <= ix_r;
            end
        end
    end

    // nicht benutzt: Bit 0 von 3K (t0 = ⌊3K/2⌋), der Betrag der Differenz in der Suche (nur das Vorzeichen zählt);
    // bml_w, bmg_w liest nur der Prüfstand
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, jk3[0], sd_w[7:0], bml_w, bmg_w};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
