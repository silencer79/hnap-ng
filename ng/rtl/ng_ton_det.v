// ng_ton_det.v - Tonerkennung der Basisstation für die Tonsymbole T1/T2 (HNAP-NG Stufe C, Meilenstein C2,
//                Arbeitspaket C2.10)
//
// Verbindlich: ng/fpga/c2_naht.md §4 („Naht“: Signale, Ablauf, Zeit) und §7.7 (Paket Typ 8), ng/fpga/einbau_plan_c.md
// §2.1 Nr. 11 („Plan“); Rechenvorschrift E-T1 … E-T10 im Kopf von ng/sim/ton_fest.py („TF“, bitgenaues Modell, Vektoren
// ton_fest.py --vektoren). Tafel ng/rtl/rom/schlitz_ton.hex (Generator ng/rtl/gen/ton_rom.py, Format Naht §2.1; dieselbe
// Datei liest ng_ofdm_tx). Prüfstand ng/tb/ton.
//
//   hnap_slotctl_bs (st_valid, st_ent, bs_cur_*) ─► Ereignis Typ 13 ─► Fenster abwarten ─► Ladeauftrag t_ld_* (fremder
//   Auftraggeber am Lader von ng_rx_slot, ohne Mischung) ─► 64 FFT-Werte ─► Y je FFT-Platz (LUT-RAM) ─► Durchgang A: E, λ(E),
//   λmax ─► Durchgang B: Nachbarsumme, Δ, Entscheidung, Pegel ─► Paket Typ 8 über den k-Eingang von ng_rxq_pack
//   ng_rx_slot (Messwerte der UL-Referenzen: nr_stb, nr_pu, nr_pg, nr_eref) ─► Annahme ─► Rauschring (8 Worte) ─► NS, F_max, λ(NS)
//
// Ablauf je Tonsymbol (Naht §4.2)
//   1. Ereignis = en && rx_en && st_valid && st_ent[11:8] == 13 && st_ent[7:6] <= 1 (Mithören bei hnap_slotctl_bs wie
//      ev_hit in ng_rx_ctl.v:232). Festgehalten werden bs_cur_frame, bs_cur_sf, das Tonsymbol st_ent[6] (0 = T1, 1 = T2),
//      das Fensterende t_ld_end = bs_cur_base + N0_KORR_BS + 65 (Index des letzten Fensterwerts; Fenster b + 2 … b + 65,
//      TF E-T1) und NG_TON (ng_ton = {xm, xn, c16}). Ein Ereignis, während ein Auftrag läuft (vom Ereignis bis k_done
//      seines Pakets), wird übergangen (Naht §4.2 (F)).
//   2. Warten, bis das Fenster im Ringpuffer steht: rb_t_wr − (t_ld_end + 1) ≥ 0 als s32 (wie ng_rx_slot.v:23), und seit
//      dem Reset war rb_t_wr einmal ≠ 0 (bis zum ersten Abtastwert steht rb_t_wr auf 0).
//   3. Ladeauftrag: t_ld_valid steht mit unverändertem t_ld_end bis t_ld_ready. Mit t_ld_done werden ld_res_exp (e_t),
//      ld_res_ok und ld_res_energy[37:22] übernommen. Die 64 FFT-Werte (t_fft_valid, fft_idx, fft_re, fft_im; s24)
//      kommen in aufeinanderfolgenden Takten; t_fft_done beendet die Aufnahme.
//   4. ld_res_ok = 0 (Fenster beim Laden nicht mehr vollständig): keine Rechnung, Paket mit verloren = 1 und len 0.
//      Sonst Rechnung E-T2 … E-T10 (unten) mit dem Stand des Rauschrings zu Beginn der Rechnung.
//   5. Paket Typ 8 über den k-Eingang von ng_rxq_pack: k_req (Pegel) bis k_start, 52 Nutzbytes über k_valid/k_ready/
//      k_data/k_last, warten auf k_done; danach ist das Modul frei für das nächste Ereignis.
//
// Rechnung (TF; rshr(v, n) = (v + 2^(n−1)) >> n; wo dieses Modul anders formuliert als TF, ist es dieselbe Zahl –
// Gegenprobe Wert für Wert in ng/tb/ton)
//   E-T2  Y_b = sat18(rshr(X_b, 5)) für jeden der 64 FFT-Plätze b, abgelegt unter b.
//   E-T3  E_b = Yr² + Yi² (u36) im einen Multiplizierer (zwei Produkte je Platz, Summe im P-Register).
//   E-T4  Rauschwort einer UL-Referenz (nr_stb): x = max(0, bl(PU) − 16), m = PU >> x (u16), F = x − 2·e_ref (s7).
//         Hier aus dem Normierer des Logarithmus: lz = führende Nullen von PU (u40); lz ≤ 24: m = obere 16 bit von
//         PU << lz, x = 24 − lz; sonst m = PU[15:0], x = 0. Annahme: Ring leer oder
//         λ(PG) − 512·e_ref ≥ λ(NS) + 256·F_max − 512 (NS, F_max des Rings vor dem Einfügen). Die erste angenommene
//         Referenz füllt alle 8 Plätze; abgelehnte ändern nichts.
//   E-T5  F_max = max F_k, NS = Σ_k (m_k >> (F_max − F_k)) (u19; Schiebung ≥ 16 gibt 0) – nach jeder angenommenen
//         Referenz neu gerechnet und mit λ(NS) gehalten (ns_r, fmax_r, lns_r); leerer Ring: alle drei 0.
//   E-T6  λ(v) für v < 2^40: lz = führende Nullen (40 bit), w = v << lz, f = w[38:31] + w[30] (9 bit mit Übertrag c),
//         λ = {39 − lz + c, LOG2T[f[7:0]]} (u14), λ(0) = 0. Das ist TF: n = bl(v) = 40 − lz, q = rshr(v, n − 9) bzw.
//         v << (9 − n) = 256 + f; q = 512 → n + 1, q = 256. LOG2T[f] = round(256·log2(1 + f/256)) steht hier als Konstante.
//   E-T7  ν = max(λ(NS) + 256·(F_max + 2·e_t) − 3446, −512) (s16).
//   E-T8  Δ_b = λ(E_b) − ν (s16).
//   E-T9  ΛC = λ(C16) − 1024, ΛN = (XN·10885 + 128) >> 8, ΛM = (XM·10885 + 128) >> 8 (beide Produkte im Multiplizierer).
//         A: Δ_b > ΛC.  N: λ(E_b) + ΛN ≥ λ(SN_b), SN_b = E_{b−1} + E_{b+1} (u37; ein Nachbarplatz ohne Träger zählt 0).
//         M: λ(E_b) + ΛM ≥ λmax, λmax = max_b λ(E_b).  erkannt_b = gültig ∧ A ∧ N ∧ M, gültig = Ring nicht leer.
//   E-T10 Je Platz b mit Tafelwort w = schlitz_ton[b], w[7] = 1, Ton t = w[5:0]: Maskenbit t = erkannt_b, Pegel
//         P_t = gültig ? clip((Δ_b·1541 + 2^15) >> 16, 0, 255) : 0 (Produkt im Multiplizierer). Rauschbezug
//         RB = gültig ? clip(λ(NS) + 256·F_max − 3446 + 1024 + 32 768, 1, 65 535) : 0 (die Klemme greift bei den
//         Wertebereichen von TF nie). Nutzbytes: 0 … 5 Maske (Bit t mod 8 von Byte t div 8, Bits 44 … 47 = 0),
//         6 + t Pegel des Tons t, 50/51 RB (niederwertiges Byte zuerst). gültig = 0: alle 52 Byte 0.
//
// Paket Typ 8 (Naht §7.7; den Kopf baut ng_rxq_pack): k_type = 8, k_frame/k_sf = UL-Unterrahmen des Tonsymbols, k_slot =
//   {0, Tonsymbol}, k_len = 52, k_ok = mindestens ein Ton erkannt (→ W1.crc_ok), k_its = Zahl der erkannten Töne 0 … 44
//   (→ W1.durchlaeufe), k_rssi_e_hi = E[37:22] des Tonfensters (→ W3[15:0]), k_w5 = {25'd0, verloren[2:0], 4'd0},
//   k_cfo = 0, k_tau8 = 0, k_pg = k_pu = 0 (→ W2 = 0, W3[31:16] = 0, W4 = 0). Fenster verloren: k_len = 0, k_ok = 0,
//   k_its = 0, verloren = 1.
// Zähler: cnt_ton pulst je erkanntem Ton einen Takt (im Durchgang B, Abstand ≥ 8 Takte).
//
// ENTSCHEIDUNGEN dieses Moduls (wo Plan, Naht und TF eine Einzelheit offen lassen)
//   (E1) Ordnung nach FFT-Platz statt nach Trägerindex: alle Zwischenspeicher sind mit b = 0 … 63 adressiert, die
//        Tafel sagt je Platz „Träger gültig“ und die Tonnummer. Der Nachbar im Abstand eines FFT-Platzes (TF NB_U,
//        NB_O) ist damit b − 1 und b + 1 mod 64, sein Beitrag zählt nur, wenn sein Tafelwort gültig ist – k = ±22
//        (Nachbarplätze 41, 23) und k = ±1 (Nachbarplatz 0) haben so von selbst nur einen Nachbarn. Die Reihenfolge der
//        Plätze ändert kein Ergebnis (λmax und die Zahl der Töne sind von ihr unabhängig).
//   (E2) Kriterium N ohne eigenen Vergleich „SN = 0“: λ(0) = 0, also ist λ(E) + ΛN ≥ λ(SN) dann immer wahr – bitgleich
//        zu TF.
//   (E3) Stand des Rauschrings („Schnappschuss“, TF E-T4 letzter Satz): eine Referenz zählt für ein Tonsymbol, wenn ihr
//        nr_stb spätestens im Takt von t_fft_done dieses Symbols liegt; sie wird dann vor der Rechnung eingearbeitet.
//        Eine spätere wartet, bis die Rechnung fertig ist (Beginn der Paketausgabe), und zählt ab dem nächsten Symbol.
//   (E4) Solange eine Referenz wartet oder eingearbeitet wird (41 Takte, hinter einer Tonrechnung höchstens rund 880),
//        wird ein weiteres nr_stb übergangen. Im Betrieb liegen zwei mess_valid mindestens einen Schlitz auseinander.
//   (E5) en = 0: kein Ereignis wird angenommen, der Ring ist leer (gültig = 0, NS = F_max = λ(NS) = 0), eine wartende
//        Referenz verfällt. Ein schon laufender Tonauftrag läuft zu Ende (Lader- und Paketvertrag bleiben gewahrt); en
//        ändert sich nur bei CTRL.tb_run = 0.
//   (E6) Fenster verloren (ld_res_ok = 0): das Modul wartet trotzdem auf t_fft_done (Lader und FFT gehören ihm bis
//        dahin), rechnet nicht, und das Paket trägt W3 = 0 wie die verlorenen Pakete der Naht C1 (dort W2–W4 = 0).
//   (E7) Ring als LUT-RAM 8 × 23 mit Kopfzeiger hp_r: Platz k (0 = neuestes) liegt unter (hp_r + k) mod 8. Die Summe
//        hängt nicht von der Reihenfolge ab; das erste Füllen schreibt alle 8 Adressen.
//   (E8) Ein gültiges Tafelwort mit t ≥ 44 (kommt in schlitz_ton.hex nicht vor) setzt kein Maskenbit. Fehlt die Tafel,
//        sind alle Worte 0: kein Träger gültig, das Paket trägt Maske 0 und alte Pegelbytes, kein Stillstand.
//   (E9) k_cfo, k_tau8, k_pg, k_pu sind Ausgänge mit festem Wert 0, damit die Rollenweiche in ng_rx_chain (Naht §4.3)
//        alle k_*-Eingänge von ng_rxq_pack gleich behandeln kann.
//
// Schnittstellen
//   Lader (Naht §4.1, §4.3; Vertrag ng_rx_slot.v:88-96): t_ld_valid/t_ld_ready mit t_ld_end; die übrigen Auftragsfelder
//     setzt der Arbiter in ng_rx_chain fest (x_ld_fft = 1, x_ld_norm = 1, x_ld_mix_en = 0, x_ld_from_en = 0, Rest 0).
//     t_ld_done, t_fft_valid, t_fft_done sind die auf diesen Auftraggeber beschränkten x_ld_done, x_fft_valid,
//     x_fft_done; fft_idx/fft_re/fft_im, ld_res_exp/ld_res_ok/ld_res_energy und rb_t_wr die gemeinsamen Leitungen von
//     ng_rx_slot. ld_res_* werden im Takt von t_ld_done gelesen (hnap_rx_load setzt sie zusammen mit done).
//   Rauschring: nr_stb (Puls) mit nr_pu, nr_pg (u40), nr_eref (u4) – in ng_rx_chain ng_mess_valid && !role_rx &&
//     ng_mess_fehl == 0 mit ng_mess_pu, ng_mess_pg, ng_mess_eref.
//   Paket: k_* wie ng_sw_rx (zweiter Eingang von ng_rxq_pack, Kopf von ng_rxq_pack.v), dazu k_slot (Naht §5.4).
//   rst = ng_rst in ng_rx_chain (setzt auch Ringpuffer, Lader und FFT in ng_rx_slot zurück).
//
// Rechenwerke
//   Ein Multiplizierer 25 × 18 mit A-, B-, M- und P-Register (DSP48E1, Summe im P-Register): Ergebnis im P-Register
//   3 Takte nach der Ausgabe eines Operandenpaars, 4 Takte bei zwei Produkten. Ein Logarithmus in 5 Registerstufen
//   (Operand, führende Nullen, Grobschieber in Schritten von 8, Feinschieber 0 … 7, Tafel): λ im Register 5 Takte nach
//   dem Laden des Operanden. Der Operand bleibt für die zweite Stufe stehen – zwei Ladevorgänge liegen deshalb immer
//   mindestens 2 Takte auseinander (im Ablauf so eingehalten). Tonrechnung und Einarbeiten einer Referenz benutzen den
//   Logarithmus nie zugleich (E3). Speicher im LUT-RAM: Y 64 × 36, E 64 × 36, λ(E) 64 × 14, Pegel 64 × 8, Ring 8 × 23.
// Takte (aus dem Ablauf gezählt, nicht gemessen; Messung in ng/tb/ton)
//   Referenz: Beginn 2 Takte nach nr_stb, 39 Takte (Normieren und Annahme 8, Schreiben 8, F_max 8, NS 9, λ(NS) 6).
//   Tonsymbol: t_ld_valid 3 Takte nach dem Takt, in dem das Fenster vollständig ist. Nach t_fft_done: Schwellen 1 + 6,
//   Durchgang A 44 × 10 + 20 = 460, Durchgang B 44 × 8 + 20 = 372 → k_req 840 Takte nach t_fft_done; mit freiem
//   Paketbau (k_start sofort, wr_ready = 1) 52 Takte Nutzbytes und 143 Takte Paket (ng_rxq_pack.v:36, 60): letztes
//   Paketwort 1 035 Takte nach t_fft_done. Mit Lader und FFT (letzter FFT-Wert rund 945 Takte nach dem vollständigen
//   Fenster, Naht §4.4) rund 1 980 Takte; Vorgabe der Naht §4.4: 3 000.
// Fläche (S, Bauteile gezählt, keine Synthese): rund 850 LUT, davon rund 150 als LUT-RAM (Y und E je 48, λ(E) 20,
//   Pegel 12, Ring 16; je 3 bit × 64 Worte bzw. 6 bit × 32 Worte in 4 LUT), Logarithmus rund 200 (führende Nullen 30,
//   Schieber 70, Tafel und Addierer 45, Operandenwahl 60), Tonrechnung rund 330, Ring und Annahme rund 120, Ablauf und
//   Paketbytes rund 60; rund 730 Register; 1 DSP48E1; kein Blockspeicher. Der Plan setzte 300/240/0/1 an – vor dem
//   Festkommamodell, das je Symbol 90 Logarithmen, die Annahmeregel und die Schwellen im log2-Maß verlangt.
// Beobachtung: der Prüfstand ng/tb/ton liest über Hierarchienamen fv_r/fidx_r/y_re/y_im (Y), e_we/l_we/bx_r/dp_r/lam_r
//   (E, λ(E)), res_we/sn_r/dl_r/ea_r/en_w/em_r/erk_w/peg_r/tab_t (Entscheidung), ref_e/an_w und ring/hp_r/gl_r/ns_r/
//   fmax_r/lns_r (Ring), nu_r/rb_r/lc_r/ln_r/lm_r/lmax_r/gt_r/exp_r, st_r/rs_r/pend_r – diese Namen nicht umbenennen.
//   C3.25: dazu kl_o/kl_s/neub_w (im Takt von ref_e), art_r/zs_r/n_r/nos_r und Bit 23 der Ringworte.
//
// C3.25 (nach der Luftprobe 3, ng/funk/c2_2026-11-29/ergebnis.txt Befunde 1 und 2; einbau_plan_c.md §5.3 Zeile C3.25)
//   Tontafel: welche Tafel gilt, bestimmt allein TON_FILE – schlitz_ton.hex (Tafel 3, Stand C2, Vorgabe) oder
//   schlitz_ton4.hex (Tafel 4: kein Quittungs- und kein vergebbarer Anforderungston auf k = ±1 … ±3; TF Kopf „Tafel 4“).
//   Das Modul rechnet je FFT-Platz und liest die Tonnummer nur für Maskenbit und Pegelbyte (E1, E-T10) – an der Rechnung
//   ändert die Tafel nichts.
//   Ring: Parameter RING_REGEL = 1 (Vorgabe) ist die Annahme E-T4 oben, Takt für Takt und Bit für Bit der Stand C2.
//   RING_REGEL = 2 ist die Regel TF E-T11 … E-T13 (der Zusammenbau der Stufe 2 von C3 setzt 2 und Tafel 4):
//   E-T11 Klasse der Referenz aus d = λ(PG) − λ(PU) (λ(PU) wird im Schritt 5 in lpu_r gehalten, λ(PG) steht im Schritt
//         RC_AN in lam_r): ohne Signal d < 512 (PG < 4·PU), stark d ≥ 2304 (PG ≥ 512·PU, 27,1 dB), sonst normal.
//   E-T12 Aufnahme: Ring leer → jede Referenz, sie füllt alle 8 Plätze (Neubeginn); art_r ← (Klasse stark).
//         Ring normal (art_r = 0): normale Referenzen und solche ohne Signal rücken ein; starke werden abgelehnt und
//         gezählt (zs_r), die N_STARK-te in Folge wird aufgenommen und füllt alle 8 Plätze (Neubeginn, art_r ← 1).
//         Ring stark (art_r = 1): starke rücken ein; die erste nicht starke füllt alle 8 Plätze (Neubeginn, art_r ← 0).
//         Jede Aufnahme setzt zs_r auf 0. n_r zählt die verschiedenen Referenzen seit dem Neubeginn (1 … 8).
//         Abgelehnt werden damit nur starke Referenzen, solange der Ring normal ist – und nie auf Dauer.
//   E-T13 Zuschlag: Bit 23 des Ringworts merkt „ohne Signal“ (os). λ(NS) wird beim Halten um 8·(Zahl der Plätze mit
//         os) + KM[n_r] erhöht, KM = 60, 45, 32, 21, 13, 7, 3, 0 für n_r = 1 … 8 (lns_r trägt den Zuschlag; ν, RB und
//         bei Regel 1 die Annahme rechnen mit lns_r). Bei Regel 1 ist der Zuschlag 0 und Bit 23 immer 0.
//   Grund (TF Kopf, mit Zahlen): der Ring blieb nach einem Pegelsprung hängen, weil die Annahme E-T4 die neue Referenz
//   am alten Ring maß; ein starker Sender hob den Bezug um rund 8 dB, weil sein Eigenrauschen in PU steht. Regel 2
//   misst jede Referenz nur an sich selbst (PG gegen PU), nimmt Referenzen ohne Signal mit dem Zuschlag +0,75 dB auf
//   (statt sie abzulehnen) und lässt starke Referenzen nur in einen Ring, der keine anderen bekommt.
//   Takte unverändert (39 je aufgenommener, 10 je abgelehnter Referenz). Fläche (S, Bauteile gezählt, keine Synthese):
//   mit RING_REGEL = 2 kommen rund 70 LUT dazu (Differenz und zwei Vergleiche 21, Zähler zs_r mit Vergleich 12, n_r und
//   nos_r 9, Zuschlag: Tafel 6, zwei Addierer 21, Auswahl 4) und die Annahme E-T4 (zwei Addierer und ein Vergleich zu
//   16 bit, rund 40 LUT) entfällt – netto rund +30 LUT, 30 Register mehr, kein DSP, kein Blockspeicher; mit
//   RING_REGEL = 1 bleibt die Fläche die des Stands C2 (die Netze der Regel 2 hängen an der Konstanten R2).
`timescale 1ns/1ps
`default_nettype none

module ng_ton_det #(
    parameter integer N0_KORR_BS = 0,                   // Zuschlag zur Fensterlage in Abtastwerten (wie ng_rx_ctl)
    parameter         TON_FILE   = "schlitz_ton.hex",   // ng/rtl/rom: 80 × 24 bit, Worte 0 … 63 je FFT-Platz
    parameter integer RING_REGEL = 1,                   // C3.25: 1 = Annahme E-T4 (Stand C2), 2 = Regel E-T11 … E-T13
    parameter integer N_STARK    = 128                  // C3.25, Regel 2: starke Referenzen in Folge bis zum Neubeginn
                                                        // (1 … 255)
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1 (ng_rst in ng_rx_chain)
    input  wire               en,               // sw_en && ton_en && !role_rx; 0 = still, Rauschring leer
    input  wire [23:0]        ng_ton,           // NG_TON[23:0] = {xm[7:0], xn[7:0], c16[7:0]}, übernommen mit dem Ereignis
    // ---- Mithören bei hnap_slotctl_bs (wie ng_rx_ctl) ---------------------------------------------------------
    input  wire               rx_en,            // CTRL.rx_enable
    input  wire               st_valid,
    input  wire [11:0]        st_ent,
    input  wire [31:0]        bs_cur_base,      // Beginn b des aktuellen BS-Symbols
    input  wire [15:0]        bs_cur_frame,
    input  wire [2:0]         bs_cur_sf,
    // ---- Messwerte einer UL-Referenz für den Rauschring ---------------------------------------------------------
    input  wire               nr_stb,           // Puls
    input  wire [39:0]        nr_pu,            // Σ|Y0|² der 22 ungeraden Träger (mess_pu)
    input  wire [39:0]        nr_pg,            // Σ|Y0|² der 22 geraden Träger (mess_pg)
    input  wire [3:0]         nr_eref,          // Blockexponent der Referenz (mess_eref)
    // ---- Ladeauftrag am fremden Laderanschluss von ng_rx_slot (über den Arbiter in ng_rx_chain) -----------------
    output wire               t_ld_valid,       // steht mit unverändertem t_ld_end bis t_ld_ready
    input  wire               t_ld_ready,
    output wire [31:0]        t_ld_end,         // Index des letzten Fensterwerts
    input  wire               t_ld_done,        // done des Laders für den eigenen Auftrag (ld_res_* gelten)
    input  wire               t_fft_valid,      // FFT-Ausgang des eigenen Auftrags
    input  wire               t_fft_done,
    input  wire [5:0]         fft_idx,
    input  wire signed [23:0] fft_re,
    input  wire signed [23:0] fft_im,
    input  wire [3:0]         ld_res_exp,
    input  wire               ld_res_ok,
    input  wire [37:0]        ld_res_energy,
    input  wire [31:0]        rb_t_wr,
    // ---- Paket Typ 8 über den zweiten Eingang von ng_rxq_pack (Rollenweiche in ng_rx_chain) ----------------------
    output wire               k_req,            // Pegel: Paket steht an
    input  wire               k_start,          // Puls: ng_rxq_pack hat das Paket angenommen (Kopffelder übernommen)
    input  wire               k_done,           // ng_rxq_pack.done (das nächste nach k_start gehört diesem Paket)
    output wire [3:0]         k_type,
    output wire [15:0]        k_frame,
    output wire [2:0]         k_sf,
    output wire [1:0]         k_slot,           // 0 = T1, 1 = T2
    output wire [31:0]        k_cfo,            // 0
    output wire signed [8:0]  k_tau8,           // 0
    output wire [15:0]        k_rssi_e_hi,      // E[37:22] des Tonfensters
    output wire [39:0]        k_pg,             // 0
    output wire [39:0]        k_pu,             // 0
    output wire [31:0]        k_w5,
    output wire [5:0]         k_len,
    output wire               k_ok,
    output wire [5:0]         k_its,
    output wire               k_valid,
    input  wire               k_ready,
    output reg  [7:0]         k_data,
    output wire               k_last,
    // ---- Zähler -------------------------------------------------------------------------------------------------
    output reg                cnt_ton           // je erkanntem Ton ein Puls → cnt_ng[6]
);
    // ================================================================== Konstanten
    localparam [3:0]  T_NGTON = 4'd13;                              // Symboltyp NG_TON (symtab_ng3)
    localparam [3:0]  PT_TON  = 4'd8;                               // Pakettyp „Ton“ (ng_regs.yaml rxq_c.types)
    localparam [5:0]  LEN_TON = 6'd52;                              // Nutzbytes
    localparam [31:0] OFF_END = N0_KORR_BS + 65;                    // Fensterende = bs_cur_base + N0_KORR_BS + 65
    localparam signed [15:0] KN     = 16'sd3446;                    // round(256·(log2 176 + 6)) (TF)
    localparam signed [15:0] NU_MIN = -16'sd512;
    localparam signed [15:0] KLC    = 16'sd1024;                    // ΛC = λ(C16) − 1024
    localparam signed [15:0] KAN    = 16'sd512;                     // Annahme: PG ≥ 2 × Rauschen von 22 Zellen
    localparam signed [17:0] KRB    = 18'sd30346;                   // −3446 + 1024 + 32 768
    localparam signed [17:0] KDB    = 18'sd10885;                   // 0,5 dB in 1/256 log2, · 2^8
    localparam signed [17:0] KP     = 18'sd1541;                    // 1/256 log2 in 0,5 dB, · 2^16
    // C3.25, Ring nach Regel 2 (TF E-T11 … E-T13)
    localparam [0:0]         R2     = (RING_REGEL == 2);            // 1 = Regel 2; sonst Regel 1 (E-T4)
    localparam signed [14:0] D_OS   = 15'sd512;                     // λ(PG) − λ(PU) darunter: Referenz ohne Signal
    localparam signed [14:0] D_ST   = 15'sd2304;                    // λ(PG) − λ(PU) ab hier: starke Referenz
    localparam [31:0]        NST_M1 = N_STARK - 1;                  // Zählerstand, bei dem die nächste starke zählt

    localparam [3:0] T_IDLE = 4'd0,     // wartet auf das Ereignis
                     T_WIN  = 4'd1,     // wartet auf das Fenster im Ringpuffer
                     T_LDJ  = 4'd2,     // Ladeauftrag steht an
                     T_LDW  = 4'd3,     // wartet auf done des Laders
                     T_FFT  = 4'd4,     // nimmt die FFT-Werte auf (bis t_fft_done)
                     T_GO   = 4'd5,     // wartet auf das Rechenwerk (eine wartende Referenz geht vor)
                     T_SET  = 4'd6,     // Schwellen ΛN, ΛM, ΛC, Rauschpegel ν, Rauschbezug
                     T_PA   = 4'd7,     // Durchgang A: E, λ(E), λmax
                     T_PB   = 4'd8,     // Durchgang B: Nachbarsumme, Δ, Entscheidung, Pegel
                     T_PREQ = 4'd9,     // Paket angemeldet (k_req)
                     T_BYTE = 4'd10,    // Nutzbytes
                     T_DONE = 4'd11;    // wartet auf k_done
    // Schritte beim Einarbeiten einer Referenz (rc_r): 8 … 15 Ring schreiben, 16 … 23 F_max, 24 … 31 Summe
    localparam [5:0] RC_PU  = 6'd0,     // Logarithmus laden: PU (Normierer → m, x)
                     RC_PG  = 6'd2,     // Logarithmus laden: PG
                     RC_MF  = 6'd4,     // m, F übernehmen
                     RC_LPU = 6'd5,     // C3.25: λ(PU) da (für die Klasse der Referenz, Regel 2)
                     RC_AN  = 6'd7,     // λ(PG) da: Annahme
                     RC_NS  = 6'd33,    // Logarithmus laden: NS
                     RC_END = 6'd38;    // λ(NS) da

    // LOG2T[f] = round(256·log2(1 + f/256)), f = 0 … 255 (TF LOG2T); Eintrag f in Bit 8f + 7 : 8f
    localparam [2047:0] LOG2T = {
        8'hFF, 8'hFF, 8'hFE, 8'hFD, 8'hFC, 8'hFC, 8'hFB, 8'hFA,    // f = 255 … 248
        8'hF9, 8'hF9, 8'hF8, 8'hF7, 8'hF7, 8'hF6, 8'hF5, 8'hF4,    // f = 247 … 240
        8'hF4, 8'hF3, 8'hF2, 8'hF1, 8'hF1, 8'hF0, 8'hEF, 8'hEE,    // f = 239 … 232
        8'hEE, 8'hED, 8'hEC, 8'hEB, 8'hEA, 8'hEA, 8'hE9, 8'hE8,    // f = 231 … 224
        8'hE7, 8'hE7, 8'hE6, 8'hE5, 8'hE4, 8'hE4, 8'hE3, 8'hE2,    // f = 223 … 216
        8'hE1, 8'hE0, 8'hE0, 8'hDF, 8'hDE, 8'hDD, 8'hDC, 8'hDC,    // f = 215 … 208
        8'hDB, 8'hDA, 8'hD9, 8'hD8, 8'hD8, 8'hD7, 8'hD6, 8'hD5,    // f = 207 … 200
        8'hD4, 8'hD4, 8'hD3, 8'hD2, 8'hD1, 8'hD0, 8'hD0, 8'hCF,    // f = 199 … 192
        8'hCE, 8'hCD, 8'hCC, 8'hCB, 8'hCB, 8'hCA, 8'hC9, 8'hC8,    // f = 191 … 184
        8'hC7, 8'hC6, 8'hC6, 8'hC5, 8'hC4, 8'hC3, 8'hC2, 8'hC1,    // f = 183 … 176
        8'hC0, 8'hC0, 8'hBF, 8'hBE, 8'hBD, 8'hBC, 8'hBB, 8'hBA,    // f = 175 … 168
        8'hB9, 8'hB9, 8'hB8, 8'hB7, 8'hB6, 8'hB5, 8'hB4, 8'hB3,    // f = 167 … 160
        8'hB2, 8'hB2, 8'hB1, 8'hB0, 8'hAF, 8'hAE, 8'hAD, 8'hAC,    // f = 159 … 152
        8'hAB, 8'hAA, 8'hA9, 8'hA9, 8'hA8, 8'hA7, 8'hA6, 8'hA5,    // f = 151 … 144
        8'hA4, 8'hA3, 8'hA2, 8'hA1, 8'hA0, 8'h9F, 8'h9E, 8'h9D,    // f = 143 … 136
        8'h9C, 8'h9B, 8'h9B, 8'h9A, 8'h99, 8'h98, 8'h97, 8'h96,    // f = 135 … 128
        8'h95, 8'h94, 8'h93, 8'h92, 8'h91, 8'h90, 8'h8F, 8'h8E,    // f = 127 … 120
        8'h8D, 8'h8C, 8'h8B, 8'h8A, 8'h89, 8'h88, 8'h87, 8'h86,    // f = 119 … 112
        8'h85, 8'h84, 8'h83, 8'h82, 8'h81, 8'h80, 8'h7F, 8'h7E,    // f = 111 … 104
        8'h7D, 8'h7C, 8'h7B, 8'h7A, 8'h79, 8'h78, 8'h77, 8'h76,    // f = 103 …  96
        8'h75, 8'h74, 8'h72, 8'h71, 8'h70, 8'h6F, 8'h6E, 8'h6D,    // f =  95 …  88
        8'h6C, 8'h6B, 8'h6A, 8'h69, 8'h68, 8'h67, 8'h66, 8'h64,    // f =  87 …  80
        8'h63, 8'h62, 8'h61, 8'h60, 8'h5F, 8'h5E, 8'h5D, 8'h5C,    // f =  79 …  72
        8'h5A, 8'h59, 8'h58, 8'h57, 8'h56, 8'h55, 8'h54, 8'h52,    // f =  71 …  64
        8'h51, 8'h50, 8'h4F, 8'h4E, 8'h4D, 8'h4B, 8'h4A, 8'h49,    // f =  63 …  56
        8'h48, 8'h47, 8'h45, 8'h44, 8'h43, 8'h42, 8'h41, 8'h3F,    // f =  55 …  48
        8'h3E, 8'h3D, 8'h3C, 8'h3B, 8'h39, 8'h38, 8'h37, 8'h36,    // f =  47 …  40
        8'h34, 8'h33, 8'h32, 8'h31, 8'h2F, 8'h2E, 8'h2D, 8'h2C,    // f =  39 …  32
        8'h2A, 8'h29, 8'h28, 8'h26, 8'h25, 8'h24, 8'h22, 8'h21,    // f =  31 …  24
        8'h20, 8'h1E, 8'h1D, 8'h1C, 8'h1A, 8'h19, 8'h18, 8'h16,    // f =  23 …  16
        8'h15, 8'h14, 8'h12, 8'h11, 8'h10, 8'h0E, 8'h0D, 8'h0B,    // f =  15 …   8
        8'h0A, 8'h09, 8'h07, 8'h06, 8'h04, 8'h03, 8'h01, 8'h00     // f =   7 …   0
    };

    // führende Nullen eines 40-bit-Werts (40 für 0)
    function [5:0] lz40;
        input [39:0] v;
        integer k;
        begin
            lz40 = 6'd40;
            for (k = 0; k < 40; k = k + 1)
                if (v[k])
                    lz40 = 6'd39 - k[5:0];
        end
    endfunction

    // ================================================================== Tafel schlitz_ton.hex
    // Wort b = 0 … 63: [7] Träger gültig, [5:0] Ton t des Trägers; Worte 64 … 72 (Amplituden) liest nur ng_ofdm_tx
    (* rom_style = "distributed" *)
    reg [23:0] ton_rom [0:79];
    integer ti;
    initial begin
        for (ti = 0; ti < 80; ti = ti + 1)
            ton_rom[ti] = 24'd0;
        $readmemh(TON_FILE, ton_rom, 0, 79);
    end

    // ================================================================== Register des Tonauftrags
    reg  [3:0]         st_r;
    reg  [3:0]         cc_r;                // Takt innerhalb eines Schritts
    reg  [5:0]         bx_r;                // FFT-Platz b der Durchgänge
    reg  [5:0]         bi_r;                // Nutzbyte
    reg  [15:0]        frame_r;
    reg  [2:0]         sf_r;
    reg                sym_r;               // 0 = T1, 1 = T2
    reg  [31:0]        wend_r;              // Fensterende (letzter Fensterwert)
    reg  [7:0]         c16_r, xn_r, xm_r;   // NG_TON des Ereignisses
    reg  [1:0]         wset_r;              // Einschwingen des Fensteralters nach einem neuen Fensterende
    reg                wneg_r;              // rb_t_wr − (Fensterende + 1) < 0: Fenster noch nicht vollständig
    reg                rb_da_r;             // seit dem Reset war rb_t_wr einmal ≠ 0
    reg  [3:0]         exp_r;               // e_t
    reg                ok_r;                // Fenster gültig (ld_res_ok)
    reg  [15:0]        ehi_r;               // E[37:22]
    reg                gt_r;                // gültig (Ring nicht leer) zu Beginn der Rechnung
    reg  signed [15:0] nu_r;                // ν
    reg  [15:0]        rb_r;                // Rauschbezug RB
    reg  [13:0]        ln_r, lm_r;          // ΛN, ΛM
    reg  signed [15:0] lc_r;                // ΛC
    reg  [13:0]        lmax_r;              // λmax
    reg  [5:0]         nd_r;                // erkannte Töne
    reg  [43:0]        mk_r;                // Maske je Ton
    reg  [36:0]        sn_r;                // SN
    reg  [13:0]        le_r;                // λ(E_b)
    reg  signed [15:0] dl_r;                // Δ_b
    reg  [14:0]        sumn_r, summ_r;      // λ(E_b) + ΛN, λ(E_b) + ΛM
    reg                ea_r, em_r;          // Kriterien A, M
    reg  [7:0]         peg_r;               // Pegel P (vor der Freigabe durch gültig)

    // ================================================================== Register des Rauschrings
    reg                pend_r;              // eine Referenz wartet oder wird eingearbeitet
    reg  [39:0]        npu_r, npg_r;
    reg  [3:0]         ner_r;
    reg                rs_r;                // Einarbeiten läuft
    reg  [5:0]         rc_r;                // Schritt
    reg                first_r;             // erste Referenz: alle 8 Plätze schreiben
    reg  [2:0]         hp_r;                // Adresse von Platz 0 (neuestes Wort)
    reg                gl_r;                // gültig: seit dem Rücksetzen wurde eine Referenz angenommen
    reg  signed [6:0]  fmax_r;              // F_max des Rings
    reg  [13:0]        lns_r;               // λ(NS) des Rings
    reg  [18:0]        ns_r;                // NS des Rings (während des Einarbeitens: Teilsumme)
    reg  [15:0]        mn_r;                // m der neuen Referenz
    reg  signed [6:0]  fn_r;                // F der neuen Referenz
    reg  signed [6:0]  fm_r;                // laufendes Maximum
    reg  [15:0]        sm_r;                // Summand vor dem Schieben
    reg  [6:0]         sd_r;                // F_max − F_k (0 … 54)
    reg                sv_r;                // sm_r/sd_r gelten
    // C3.25, Regel 2 (bei Regel 1 bleiben diese Register auf 0)
    reg  [13:0]        lpu_r;               // λ(PU) der neuen Referenz
    reg                os_n_r;              // die neue Referenz ist ohne Signal
    reg                art_r;               // Ring aus starken Referenzen
    reg  [7:0]         zs_r;                // abgelehnte starke Referenzen in Folge
    reg  [3:0]         n_r;                 // verschiedene Referenzen im Ring seit dem Neubeginn (0 … 8)
    reg  [3:0]         nos_r;               // Plätze ohne Signal im Ring (während des Einarbeitens: Teilzählung)

    (* ram_style = "distributed" *)
    reg  [23:0]        ring [0:7];          // {os, F s7, m u16}; os (ohne Signal) nur bei Regel 2

    // ================================================================== Speicher (LUT-RAM)
    (* ram_style = "distributed" *)
    reg  [35:0]        ybuf [0:63];         // Y je FFT-Platz {Re s18, Im s18}
    (* ram_style = "distributed" *)
    reg  [35:0]        emem [0:63];         // E je FFT-Platz
    (* ram_style = "distributed" *)
    reg  [13:0]        lmem [0:63];         // λ(E) je FFT-Platz
    (* ram_style = "distributed" *)
    reg  [7:0]         pmem [0:63];         // Pegel je Ton t

    // ================================================================== Ereignis und Fenster
    wire        ev     = en && rx_en && st_valid && (st_ent[11:8] == T_NGTON) && !st_ent[7];
    wire [31:0] wd_w   = rb_t_wr + ~wend_r;                         // rb_t_wr − (Fensterende + 1)
    wire        win_ok = !wneg_r && (wset_r == 2'd0) && rb_da_r;
    wire        t_rech = (st_r == T_SET) || (st_r == T_PA) || (st_r == T_PB);     // Tonrechnung belegt den Logarithmus

    always @(posedge clk)
        wneg_r <= wd_w[31];

    assign t_ld_valid = (st_r == T_LDJ);
    assign t_ld_end   = wend_r;

    // ================================================================== FFT-Aufnahme: Y = sat18(rshr(X, 5))  (E-T2)
    // Eingangsregister der Daten ohne Reset (gültig über fv_r)
    reg                fv_r;
    reg  [5:0]         fidx_r;
    reg  signed [23:0] fre_r, fim_r;
    always @(posedge clk) begin
        fidx_r <= fft_idx;
        fre_r  <= fft_re;
        fim_r  <= fft_im;
    end
    always @(posedge clk) begin
        if (rst)
            fv_r <= 1'b0;
        else
            fv_r <= t_fft_valid && (st_r == T_FFT);
    end
    wire signed [24:0] y_sr = ($signed({fre_r[23], fre_r}) + 25'sd16) >>> 5;
    wire signed [24:0] y_si = ($signed({fim_r[23], fim_r}) + 25'sd16) >>> 5;
    wire signed [17:0] y_re = (y_sr > 25'sd131071) ? 18'sd131071 : ((y_sr < -25'sd131072) ? -18'sd131072 : y_sr[17:0]);
    wire signed [17:0] y_im = (y_si > 25'sd131071) ? 18'sd131071 : ((y_si < -25'sd131072) ? -18'sd131072 : y_si[17:0]);

    // ================================================================== Tafel- und Speicherzugriffe der Durchgänge
    wire [23:0]        tab_q  = ton_rom[{1'b0, bx_r}];
    wire               tab_v  = tab_q[7];                           // Platz bx_r trägt einen Träger
    wire [5:0]         tab_t  = tab_q[5:0];                         // sein Ton t
    wire [5:0]         nb_a   = (cc_r == 4'd0) ? (bx_r - 6'd1) : (bx_r + 6'd1);  // Nachbarplatz: erst b − 1, dann b + 1
    wire [23:0]        nbt_q  = ton_rom[{1'b0, nb_a}];
    wire               nb_v   = nbt_q[7];
    wire [35:0]        ybuf_q = ybuf[bx_r];
    wire signed [17:0] yq_r   = ybuf_q[35:18];
    wire signed [17:0] yq_i   = ybuf_q[17:0];
    wire [35:0]        emem_q = emem[nb_a];
    wire [36:0]        nb_e   = nb_v ? {1'b0, emem_q} : 37'd0;      // E des Nachbarn, 0 ohne Träger
    wire [13:0]        lmem_q = lmem[bx_r];
    wire [5:0]         pm_ra  = bi_r - 6'd6;
    wire [7:0]         pmem_q = pmem[pm_ra];

    wire               e_we   = (st_r == T_PA) && tab_v && (cc_r == 4'd4);    // E_b steht im P-Register
    wire               l_we   = (st_r == T_PA) && tab_v && (cc_r == 4'd9);    // λ(E_b) steht in lam_r
    wire               res_we = (st_r == T_PB) && tab_v && (cc_r == 4'd7);    // λ(SN_b) steht in lam_r: Entscheidung

    // ================================================================== Multiplizierer (ein DSP48E1)
    // Stufe 0 (kombinatorisch): Operanden o_a, o_b mit o_v (gültig) und o_f (erstes Produkt einer Summe); A/B-Register,
    // M-Register, P-Register mit Summe. Operanden im Takt c → dp_r gilt im Takt c + 3.
    reg                o_v, o_f;
    reg  signed [24:0] o_a;
    reg  signed [17:0] o_b;
    reg  signed [24:0] da_r;
    reg  signed [17:0] db_r;
    reg  signed [42:0] dm_r;
    reg  signed [47:0] dp_r;
    reg                dv1_r, df1_r, dv2_r, df2_r;

    always @* begin
        o_v = 1'b0;
        o_f = 1'b0;
        o_a = 25'sd0;
        o_b = 18'sd0;
        if (st_r == T_SET) begin
            // ΛN, ΛM: XN·KDB, XM·KDB (zwei einzelne Produkte)
            if (cc_r == 4'd0) begin
                o_v = 1'b1;
                o_f = 1'b1;
                o_a = $signed({17'd0, xn_r});
                o_b = KDB;
            end else if (cc_r == 4'd1) begin
                o_v = 1'b1;
                o_f = 1'b1;
                o_a = $signed({17'd0, xm_r});
                o_b = KDB;
            end
        end else if (st_r == T_PA) begin
            // E_b = Yr² + Yi²
            if (tab_v && (cc_r == 4'd0)) begin
                o_v = 1'b1;
                o_f = 1'b1;
                o_a = {{7{yq_r[17]}}, yq_r};
                o_b = yq_r;
            end else if (tab_v && (cc_r == 4'd1)) begin
                o_v = 1'b1;
                o_a = {{7{yq_i[17]}}, yq_i};
                o_b = yq_i;
            end
        end else if (st_r == T_PB) begin
            // Pegel: Δ_b·KP
            if (tab_v && (cc_r == 4'd1)) begin
                o_v = 1'b1;
                o_f = 1'b1;
                o_a = {{9{dl_r[15]}}, dl_r};
                o_b = KP;
            end
        end
    end

    always @(posedge clk) begin
        da_r <= o_a;
        db_r <= o_b;
        dm_r <= da_r * db_r;
        if (dv2_r)
            dp_r <= (df2_r ? 48'sd0 : dp_r) + {{5{dm_r[42]}}, dm_r};
    end
    always @(posedge clk) begin
        if (rst) begin
            dv1_r <= 1'b0;
            df1_r <= 1'b0;
            dv2_r <= 1'b0;
            df2_r <= 1'b0;
        end else begin
            dv1_r <= o_v;
            df1_r <= o_f;
            dv2_r <= dv1_r;
            df2_r <= df1_r;
        end
    end

    wire [21:0]        kd_s  = dp_r[21:0] + 22'd128;                // (X·KDB + 128), Ergebnis in [21:8]
    wire signed [27:0] peg_s = $signed(dp_r[27:0]) + 28'sd32768;    // Δ·KP + 2^15
    wire signed [11:0] peg_q = peg_s[27:16];                        // >> 16 (arithmetisch)
    wire [7:0]         peg_w = peg_q[11] ? 8'd0 : ((peg_q[10:8] != 3'd0) ? 8'd255 : peg_q[7:0]);

    // ================================================================== Logarithmus λ (E-T6)
    // Laden im Takt c (lg_ld, lg_in) → lv_r (c + 1, bleibt bis zum nächsten Laden), lz_r (c + 2), l2_r (c + 3),
    // nrm_r/l3z_r (c + 4), lam_r (c + 5). nrm_r = obere 16 bit des normierten Operanden (für das Rauschwort m).
    reg                lg_ld;
    reg  [39:0]        lg_in;
    reg  [39:0]        lv_r;
    reg  [5:0]         lz_r, l2z_r, l3z_r;
    reg  [22:0]        l2_r;
    reg  [15:0]        nrm_r;
    reg  [13:0]        lam_r;

    always @* begin
        lg_ld = 1'b1;
        if ((st_r == T_SET) && (cc_r == 4'd0))
            lg_in = {32'd0, c16_r};
        else if (e_we)
            lg_in = {4'd0, dp_r[35:0]};
        else if ((st_r == T_PB) && tab_v && (cc_r == 4'd2))
            lg_in = {3'd0, sn_r};
        else if (rs_r && (rc_r == RC_PU))
            lg_in = npu_r;
        else if (rs_r && (rc_r == RC_PG))
            lg_in = npg_r;
        else if (rs_r && (rc_r == RC_NS))
            lg_in = {21'd0, ns_r};
        else begin
            lg_ld = 1'b0;
            lg_in = 40'd0;
        end
    end

    // Grobschieber: lv_r << 8·lz_r[5:3], davon die oberen 23 bit
    reg  [22:0] l_co;
    always @* begin
        case (lz_r[5:3])
            3'd0:    l_co = lv_r[39:17];
            3'd1:    l_co = lv_r[31:9];
            3'd2:    l_co = lv_r[23:1];
            3'd3:    l_co = {lv_r[15:0], 7'd0};
            3'd4:    l_co = {lv_r[7:0], 15'd0};
            default: l_co = 23'd0;
        endcase
    end
    wire [22:0] l_fs  = l2_r << l2z_r[2:0];                         // Feinschieber; [22:7] = obere 16 bit
    wire [8:0]  l_ix  = {1'b0, nrm_r[14:7]} + {8'd0, nrm_r[6]};     // Mantisse hinter der führenden 1, gerundet
    wire [5:0]  l_ex  = (6'd39 - l3z_r) + {5'd0, l_ix[8]};          // bl − 1, + 1 beim Überlauf der Mantisse
    wire [7:0]  l_tab = LOG2T[{l_ix[7:0], 3'b000} +: 8];

    always @(posedge clk) begin
        if (lg_ld)
            lv_r <= lg_in;
        lz_r  <= lz40(lv_r);
        l2_r  <= l_co;
        l2z_r <= lz_r;
        nrm_r <= l_fs[22:7];
        l3z_r <= l2z_r;
        lam_r <= (l3z_r == 6'd40) ? 14'd0 : {l_ex, l_tab};
    end

    // ================================================================== Rauschring (E-T4, E-T5)
    wire               ref_e   = rs_r && (rc_r == RC_AN);           // Annahme wird entschieden (Prüfstand: an_w)
    wire               ring_we = rs_r && (rc_r[5:3] == 3'd1) && (first_r || (rc_r[2:0] == 3'd0));
    wire [2:0]         ring_wa = first_r ? rc_r[2:0] : hp_r;
    wire [23:0]        ring_q  = ring[rc_r[2:0]];
    wire [15:0]        rq_m    = ring_q[15:0];
    wire signed [6:0]  rq_f    = ring_q[22:16];
    wire               rq_os   = ring_q[23];

    // Rauschwort der neuen Referenz aus dem Normierer (im Schritt RC_MF gehören nrm_r, l3z_r zu PU)
    wire               m_gross = (l3z_r <= 6'd24);                  // bl(PU) ≥ 16
    wire [15:0]        m_w     = m_gross ? nrm_r : npu_r[15:0];
    wire [4:0]         x_w     = m_gross ? (5'd24 - l3z_r[4:0]) : 5'd0;
    wire signed [6:0]  f_w     = $signed({2'b00, x_w}) - $signed({2'b00, ner_r, 1'b0});
    // Annahme (im Schritt RC_AN gehört lam_r zu PG): λ(PG) − 512·e_ref ≥ λ(NS) + 256·F_max − 512, oder Ring leer
    wire signed [15:0] an_li   = $signed({2'b00, lam_r}) - $signed({3'b000, ner_r, 9'd0});
    wire signed [15:0] an_re   = $signed({2'b00, lns_r}) + $signed({fmax_r[6], fmax_r, 8'd0}) - KAN;
    wire               an_alt  = !gl_r || (an_li >= an_re);
    // C3.25 Regel 2 (im Schritt RC_AN gehört lam_r zu PG, lpu_r hält λ(PU)): Klasse, Aufnahme, Neubeginn
    wire signed [14:0] kl_d    = $signed({1'b0, lam_r}) - $signed({1'b0, lpu_r});
    wire               kl_o    = (kl_d < D_OS);                     // ohne Signal
    wire               kl_s    = (kl_d >= D_ST);                    // stark
    wire               erzw_w  = kl_s && gl_r && !art_r && ({24'd0, zs_r} == NST_M1);
    wire               an_neu  = !gl_r || !kl_s || art_r || erzw_w;
    wire               neub_w  = !gl_r || (!kl_s && art_r) || erzw_w;
    wire               an_w    = R2 ? an_neu : an_alt;              // Aufnahme (Prüfstand: im Takt von ref_e)
    wire               fuell_w = R2 ? neub_w : !gl_r;               // alle 8 Plätze schreiben
    // Zuschlag zu λ(NS) (E-T13): 8 je Platz ohne Signal, dazu KM[n_r]
    reg  [5:0]         km_w;
    always @* begin
        case (n_r)
            4'd1:    km_w = 6'd60;
            4'd2:    km_w = 6'd45;
            4'd3:    km_w = 6'd32;
            4'd4:    km_w = 6'd21;
            4'd5:    km_w = 6'd13;
            4'd6:    km_w = 6'd7;
            4'd7:    km_w = 6'd3;
            default: km_w = 6'd0;
        endcase
    end
    wire [6:0]         korr_w  = R2 ? ({nos_r, 3'b000} + {1'b0, km_w}) : 7'd0;
    // Summand m_k >> (F_max − F_k)
    wire [15:0]        sm_sh   = (sd_r[6:4] != 3'd0) ? 16'd0 : (sm_r >> sd_r[3:0]);

    always @(posedge clk) begin
        if (ring_we)
            ring[ring_wa] <= {os_n_r, fn_r, mn_r};
    end

    always @(posedge clk) begin
        if (rst) begin
            pend_r  <= 1'b0;
            npu_r   <= 40'd0;
            npg_r   <= 40'd0;
            ner_r   <= 4'd0;
            rs_r    <= 1'b0;
            rc_r    <= 6'd0;
            first_r <= 1'b0;
            hp_r    <= 3'd0;
            gl_r    <= 1'b0;
            fmax_r  <= 7'sd0;
            lns_r   <= 14'd0;
            ns_r    <= 19'd0;
            mn_r    <= 16'd0;
            fn_r    <= 7'sd0;
            fm_r    <= 7'sd0;
            sm_r    <= 16'd0;
            sd_r    <= 7'd0;
            sv_r    <= 1'b0;
            lpu_r   <= 14'd0;
            os_n_r  <= 1'b0;
            art_r   <= 1'b0;
            zs_r    <= 8'd0;
            n_r     <= 4'd0;
            nos_r   <= 4'd0;
        end else begin
            // eine Referenz zur Zeit: weitere werden übergangen, bis diese eingearbeitet oder abgelehnt ist (E4)
            if (nr_stb && !pend_r) begin
                pend_r <= 1'b1;
                npu_r  <= nr_pu;
                npg_r  <= nr_pg;
                ner_r  <= nr_eref;
            end
            // Summe, zweite Stufe (Schritte 25 … 32)
            sv_r <= rs_r && (rc_r[5:3] == 3'd3);
            if (sv_r)
                ns_r <= ns_r + {3'd0, sm_sh};
            if (!rs_r) begin
                rc_r <= 6'd0;
                if (pend_r && !t_rech)
                    rs_r <= 1'b1;
            end else begin
                rc_r <= rc_r + 6'd1;
                if (rc_r == RC_MF) begin
                    mn_r <= m_w;
                    fn_r <= f_w;
                end
                if (rc_r == RC_LPU)
                    lpu_r <= lam_r;
                if (rc_r == RC_AN) begin
                    if (an_w) begin
                        first_r <= fuell_w;
                        gl_r    <= 1'b1;
                        hp_r    <= gl_r ? (hp_r - 3'd1) : 3'd0;
                        fm_r    <= 7'sb1000000;             // −64: kleiner als jedes F
                        ns_r    <= 19'd0;
                        nos_r   <= 4'd0;
                        if (R2) begin                       // C3.25 Regel 2: Merker, Zähler, Art des Rings
                            os_n_r <= kl_o;
                            zs_r   <= 8'd0;
                            n_r    <= neub_w ? 4'd1 : ((n_r == 4'd8) ? 4'd8 : (n_r + 4'd1));
                            if (neub_w)
                                art_r <= kl_s;
                        end
                    end else begin
                        pend_r <= 1'b0;                     // abgelehnt: der Ring bleibt, wie er ist
                        rs_r   <= 1'b0;
                        if (R2)
                            zs_r <= zs_r + 8'd1;            // nur starke Referenzen bei normalem Ring kommen hierher
                    end
                end
                // Schritte 16 … 23: F_max über die 8 Plätze
                if ((rc_r[5:3] == 3'd2) && (rq_f > fm_r))
                    fm_r <= rq_f;
                if ((rc_r[5:3] == 3'd2) && rq_os)           // C3.25: Plätze ohne Signal zählen
                    nos_r <= nos_r + 4'd1;
                // Schritte 24 … 31: Summe, erste Stufe
                if (rc_r[5:3] == 3'd3) begin
                    sm_r <= rq_m;
                    sd_r <= fm_r - rq_f;
                end
                if (rc_r == RC_END) begin
                    lns_r  <= lam_r + {7'd0, korr_w};       // C3.25: mit dem Zuschlag der Regel 2 (Regel 1: 0)
                    fmax_r <= fm_r;
                    pend_r <= 1'b0;
                    rs_r   <= 1'b0;
                end
            end
            // still: Ring leer, wartende Referenz verfällt (E5)
            if (!en) begin
                pend_r <= 1'b0;
                rs_r   <= 1'b0;
                gl_r   <= 1'b0;
                fmax_r <= 7'sd0;
                lns_r  <= 14'd0;
                ns_r   <= 19'd0;
                sv_r   <= 1'b0;
                os_n_r <= 1'b0;
                art_r  <= 1'b0;
                zs_r   <= 8'd0;
                n_r    <= 4'd0;
                nos_r  <= 4'd0;
            end
        end
    end

    // ================================================================== Rauschpegel, Rauschbezug (E-T7, E-T10)
    wire signed [7:0]  nu_fe = $signed({fmax_r[6], fmax_r}) + $signed({3'b000, exp_r, 1'b0});       // F_max + 2·e_t
    wire signed [15:0] nu_s  = $signed({2'b00, lns_r}) + $signed({nu_fe, 8'd0}) - KN;
    wire signed [17:0] rb_s  = $signed({4'b0000, lns_r}) + $signed({{3{fmax_r[6]}}, fmax_r, 8'd0}) + KRB;
    wire [15:0]        rb_c  = (rb_s < 18'sd1) ? 16'd1 : ((rb_s > 18'sd65535) ? 16'd65535 : rb_s[15:0]);

    // ================================================================== Entscheidung (E-T9)
    wire               en_w  = (sumn_r >= {1'b0, lam_r});           // Kriterium N (lam_r = λ(SN_b))
    wire               erk_w = gt_r && ea_r && em_r && en_w;

    always @(posedge clk) begin
        if (fv_r)
            ybuf[fidx_r] <= {y_re, y_im};
        if (e_we)
            emem[bx_r] <= dp_r[35:0];
        if (l_we)
            lmem[bx_r] <= lam_r;
        if (res_we)
            pmem[tab_t] <= gt_r ? peg_r : 8'd0;
    end

    // ================================================================== Ablauf des Tonauftrags
    always @(posedge clk) begin
        if (rst) begin
            st_r    <= T_IDLE;
            cc_r    <= 4'd0;
            bx_r    <= 6'd0;
            bi_r    <= 6'd0;
            frame_r <= 16'd0;
            sf_r    <= 3'd0;
            sym_r   <= 1'b0;
            wend_r  <= 32'd0;
            c16_r   <= 8'd0;
            xn_r    <= 8'd0;
            xm_r    <= 8'd0;
            wset_r  <= 2'd0;
            rb_da_r <= 1'b0;
            exp_r   <= 4'd0;
            ok_r    <= 1'b0;
            ehi_r   <= 16'd0;
            gt_r    <= 1'b0;
            nu_r    <= 16'sd0;
            rb_r    <= 16'd0;
            ln_r    <= 14'd0;
            lm_r    <= 14'd0;
            lc_r    <= 16'sd0;
            lmax_r  <= 14'd0;
            nd_r    <= 6'd0;
            mk_r    <= 44'd0;
            sn_r    <= 37'd0;
            le_r    <= 14'd0;
            dl_r    <= 16'sd0;
            sumn_r  <= 15'd0;
            summ_r  <= 15'd0;
            ea_r    <= 1'b0;
            em_r    <= 1'b0;
            peg_r   <= 8'd0;
            cnt_ton <= 1'b0;
        end else begin
            cnt_ton <= 1'b0;
            if (wset_r != 2'd0)
                wset_r <= wset_r - 2'd1;
            if (rb_t_wr != 32'd0)
                rb_da_r <= 1'b1;

            case (st_r)
            T_IDLE: begin
                if (ev) begin
                    frame_r <= bs_cur_frame;
                    sf_r    <= bs_cur_sf;
                    sym_r   <= st_ent[6];
                    wend_r  <= bs_cur_base + OFF_END;
                    c16_r   <= ng_ton[7:0];
                    xn_r    <= ng_ton[15:8];
                    xm_r    <= ng_ton[23:16];
                    wset_r  <= 2'd2;
                    st_r    <= T_WIN;
                end
            end
            T_WIN: begin
                if (win_ok)
                    st_r <= T_LDJ;
            end
            T_LDJ: begin
                if (t_ld_ready)
                    st_r <= T_LDW;
            end
            T_LDW: begin
                if (t_ld_done) begin
                    exp_r <= ld_res_exp;
                    ok_r  <= ld_res_ok;
                    ehi_r <= ld_res_energy[37:22];
                    st_r  <= T_FFT;
                end
            end
            T_FFT: begin
                if (t_fft_done)
                    st_r <= T_GO;
            end
            T_GO: begin
                // eine Referenz, deren nr_stb bis zum Takt von t_fft_done kam, wird vorher eingearbeitet (E3)
                cc_r <= 4'd0;
                if (!ok_r)
                    st_r <= T_PREQ;
                else if (!pend_r)
                    st_r <= T_SET;
            end
            T_SET: begin
                // Takt 0: Operanden XN·KDB und C16 → λ; Takt 1: XM·KDB; Takt 3, 4: Produkte; Takt 5: λ(C16)
                cc_r <= cc_r + 4'd1;
                if (cc_r == 4'd0) begin
                    gt_r <= gl_r;
                    nu_r <= (nu_s < NU_MIN) ? NU_MIN : nu_s;
                    rb_r <= gl_r ? rb_c : 16'd0;
                end
                if (cc_r == 4'd3)
                    ln_r <= kd_s[21:8];
                if (cc_r == 4'd4)
                    lm_r <= kd_s[21:8];
                if (cc_r == 4'd5) begin
                    lc_r   <= $signed({2'b00, lam_r}) - KLC;
                    cc_r   <= 4'd0;
                    bx_r   <= 6'd0;
                    lmax_r <= 14'd0;
                    nd_r   <= 6'd0;
                    mk_r   <= 44'd0;
                    st_r   <= T_PA;
                end
            end
            T_PA: begin
                // je gültigem Platz 10 Takte: 0 Yr², 1 Yi², 4 E im P-Register (→ emem, → λ), 9 λ(E) (→ lmem, λmax)
                if (!tab_v || (cc_r == 4'd9)) begin
                    cc_r <= 4'd0;
                    bx_r <= bx_r + 6'd1;
                    if (bx_r == 6'd63)
                        st_r <= T_PB;
                end else begin
                    cc_r <= cc_r + 4'd1;
                end
                if (l_we && (lam_r > lmax_r))
                    lmax_r <= lam_r;
            end
            T_PB: begin
                // je gültigem Platz 8 Takte: 0 E des unteren Nachbarn, λ(E), Δ; 1 + E des oberen Nachbarn, Δ·KP,
                // λ(E) + ΛN, λ(E) + ΛM; 2 SN → λ, Kriterien A, M; 4 Pegel; 7 λ(SN): Kriterium N, Ergebnis ablegen
                if (!tab_v || (cc_r == 4'd7)) begin
                    cc_r <= 4'd0;
                    bx_r <= bx_r + 6'd1;
                    if (bx_r == 6'd63)
                        st_r <= T_PREQ;
                end else begin
                    cc_r <= cc_r + 4'd1;
                end
                if (tab_v && (cc_r == 4'd0)) begin
                    sn_r <= nb_e;
                    le_r <= lmem_q;
                    dl_r <= $signed({2'b00, lmem_q}) - nu_r;
                end
                if (tab_v && (cc_r == 4'd1)) begin
                    sn_r   <= sn_r + nb_e;
                    sumn_r <= {1'b0, le_r} + {1'b0, ln_r};
                    summ_r <= {1'b0, le_r} + {1'b0, lm_r};
                end
                if (tab_v && (cc_r == 4'd2)) begin
                    ea_r <= (dl_r > lc_r);
                    em_r <= (summ_r >= {1'b0, lmax_r});
                end
                if (tab_v && (cc_r == 4'd4))
                    peg_r <= peg_w;
                if (res_we) begin
                    if (tab_t < 6'd44)
                        mk_r[tab_t] <= erk_w;
                    nd_r    <= nd_r + {5'd0, erk_w};
                    cnt_ton <= erk_w;
                end
            end
            T_PREQ: begin
                if (k_start) begin
                    bi_r <= 6'd0;
                    st_r <= ok_r ? T_BYTE : T_DONE;
                end
            end
            T_BYTE: begin
                if (k_ready) begin
                    bi_r <= bi_r + 6'd1;
                    if (k_last)
                        st_r <= T_DONE;
                end
            end
            T_DONE: begin
                if (k_done)
                    st_r <= T_IDLE;
            end
            default: st_r <= T_IDLE;
            endcase
        end
    end

    // ================================================================== Paket Typ 8
    assign k_req       = (st_r == T_PREQ);
    assign k_type      = PT_TON;
    assign k_frame     = frame_r;
    assign k_sf        = sf_r;
    assign k_slot      = {1'b0, sym_r};
    assign k_cfo       = 32'd0;
    assign k_tau8      = 9'sd0;
    assign k_rssi_e_hi = ok_r ? ehi_r : 16'd0;
    assign k_pg        = 40'd0;
    assign k_pu        = 40'd0;
    assign k_w5        = {25'd0, 2'b00, !ok_r, 4'd0};               // verloren: 0 gültig, 1 Fenster
    assign k_len       = ok_r ? LEN_TON : 6'd0;
    assign k_ok        = ok_r && (nd_r != 6'd0);
    assign k_its       = ok_r ? nd_r : 6'd0;
    assign k_valid     = (st_r == T_BYTE);
    assign k_last      = (bi_r == 6'd51);

    // Nutzbytes: 0 … 5 Maske, 6 … 49 Pegel des Tons bi_r − 6, 50/51 Rauschbezug
    wire [47:0] mk48 = {4'd0, mk_r};
    always @* begin
        if (bi_r < 6'd6) begin
            case (bi_r[2:0])
                3'd0:    k_data = mk48[7:0];
                3'd1:    k_data = mk48[15:8];
                3'd2:    k_data = mk48[23:16];
                3'd3:    k_data = mk48[31:24];
                3'd4:    k_data = mk48[39:32];
                default: k_data = mk48[47:40];
            endcase
        end else if (bi_r < 6'd50) begin
            k_data = pmem_q;
        end else if (bi_r == 6'd50) begin
            k_data = rb_r[7:0];
        end else begin
            k_data = rb_r[15:8];
        end
    end

    // nicht benutzt: Bits 5:0 des Tafeleintrags st_ent, die unteren Bits der Fensterenergie, die übrigen Bits der Tontafel,
    // der Betrag des Fensteralters (nur das Vorzeichen zählt), obere Bits des P-Registers, Bruchbits der Produkte, die
    // unteren Bits des Feinschiebers; ref_e liest nur der Prüfstand
    // C3.25: je nach RING_REGEL ruht eine der beiden Regeln (Konstante R2); ihre Netze sind hier mit gesammelt
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, st_ent[5:0], ld_res_energy[21:0], tab_q[23:8], tab_q[6], nbt_q[23:8], nbt_q[6:0],
                       wd_w[30:0], dp_r[47:36], kd_s[7:0], peg_s[15:0], l_fs[6:0], ref_e};
    wire unused_r2 = &{1'b0, an_alt, an_neu, neub_w, erzw_w, kl_o, kl_s, kl_d, korr_w, km_w, rq_os, lpu_r, os_n_r,
                       art_r, zs_r, n_r, nos_r};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
