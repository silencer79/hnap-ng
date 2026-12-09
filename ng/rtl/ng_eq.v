// ng_eq.v - Entzerrer des HNAP-NG-Empfängers: Schritte D1 (Datensymbole, Zellpuffer, Pilotsummen) und E1 (Skala der
// Softwerte, Phasengerade, komplexe Gerade, Dreher d_m, Gewichte Γ_m, Steigung a für die Frequenznachführung)
//
// Bitgenau nach ng/sim/schlitz_fest.py (Kopfkommentar D1, E1; Funktion empfange, Abschnitte „D1 Datensymbole",
// „E1 Skala", „E1 Phasengerade", „E1 komplexe Gerade"). rshr(v, n) = (v + 2^(n−1)) >>> n = (v >>> n) + v[n − 1]
// (n ≥ 1), v für n = 0; sat_W sättigt auf s(W), usat_W auf u(W); wrap18 = Umlauf auf 18 bit.
//   D1  Datensymbol m = 0 … 12: d = 2 + e_s − e_ref; Y_i = sat18(rshr(X, d)) bzw. sat18(X << −d) (X = FFT-Ausgang s24,
//       Träger i = 0 … 43 = −22 … −1, +1 … +22); z_i = sat18(rshr(Y_i·conj(H_i), SZ)); die 40 Datenträger in den
//       Zellpuffer (Zelle j = 40·m + Lage, Träger aufsteigend ohne Piloten i = 5, 16, 27, 38);
//       zp_m = rshr(Σ_p PIL[m][p]·z_{i_p}, 2); θ_m = vek(zp_m).
//   Wortbreite (Abweichung vom Bericht des Festkommamodells, aus dessen Formeln abgeleitet): zp_m wird im Modell nicht
//       gesättigt und erreicht +2^17 (alle vier Pilotterme +2^17, z. B. z = −2^17 bei PIL = −1), der Kopf von
//       schlitz_fest.py nennt s18. Hier ist zp deshalb s19 (−2^17 … +2^17), alle Produkte bleiben exakt: steht +2^17
//       am B-Eingang eines Multiplizierers, wird B = 2^16 und A verdoppelt.
//   E1  Skala: NNc = max(nn, PH >> 12, 1), nb = bl(NNc), mu = NNc auf 24 bit, s_m = divu(KC, mu),
//       SHL = min(max(17 + KE + nb − 24 + 2 − SZ, 0), 47).
//       Phasengerade: a0 = vek(mant24(Σ_{m≥1} zp_m·conj(zp_{m−1}))); b0 = vek(mant24(Σ_m rot(zp_m, wrap18(−a0·m))));
//       r_m = wrap18(θ_m − b0 − a0·m); Δa = rshr(5761·Σ(m − 6)·r_m, 20); Δb = rshr(5041·Σ r_m, 16) − 6·Δa;
//       a = wrap18(a0 + Δa), b = wrap18(b0 + Δb); φ_m = gerade ? wrap18(b + a·m) : vek(Σ zp_m); c_m = rot(65536, 0,
//       wrap18(−φ_m)).
//       Komplexe Gerade: PD = Σ gs an den Piloten, nd = bl(max(PD, 1)), mD = PD << (24 − nd);
//       R13 = min(divu(5162220, mD), 2^17 − 1), R182 = min(divu(5899680, mD), 2^17 − 1);
//       zr_m = sat18(rshr(zp_m·c_m, 16)); S0 = Σ zr_m; S1 = Σ (m − 6)·zr_m; g0 = sat18(rshr(S0·R13, nd − 1));
//       g1 = sat18(rshr(S1·R182, nd + 3)); u_m = sat18(g0 + (m − 6)·g1).
//       komplex = 1: d_m = sat18(rshr(c_m·conj(u_m), 16)), γ_m = usat18(rshr(|u_m|², 16));
//       komplex = 0: d_m = rot(65536, 0, wrap18(−(φ_m + vek(u_m)))), γ_m = 65536.  Γ_m = rshr(γ_m·AQ, 16).
//   KC, KE, AQ je Qm (schlitz_konst.hex): KC 5767168 / 7294955 / 5033997 / 5004298, KE 14 / 16 / 17 / 18,
//   AQ 46341 / 20724 / 10112 / 5026 für Qm 2 / 4 / 6 / 8.
//
// Form 1 „Steuerbereich" (Stufe C, Arbeitspaket C1.7; ng/fpga/einbau_plan_c.md §2.1 Nr. 5, ng/fpga/c1_naht.md §4).
//   Bitgenau nach ng/sim/schlitz_fest.py, Kopf „Form 1" (F1–F3) und Funktion steuer_ab_d1. Auftrag mit job_form = 1:
//   Blocksymbole SE0, SE1, SE2 (Index s = 0, 1, 2; Zelle j = 40·s + Lage; Pilotzeile s der Tafel schlitz_pilot.hex),
//   verarbeitet werden nur die in job_maske gesetzten, in aufsteigender Folge; immer QPSK. Form 0 (job_form = 0) läuft
//   wie bisher – jede Weiche hängt am Merker frm, der bei Form 0 den alten Weg lässt (kein Bit, kein Takt anders).
//   F1  D1 je gehörtem SE wie oben: Y, z (44 Träger), 40 Zellen ab Platz 40·s, zp_s. Kein θ_s.
//   F2  1 Skala wie E1 mit Qm 2: s_m = divu(KC[2], mu), SHL.                                              Division 1
//       2 PD = Σ gs an den Piloten (wie oben).
//       3 AS = 16·zp_1·conj(zp_0) + PD·conj(zp_1) + PD·zp_2 (s41, exakt); a = vek(mant24(AS)) → a_valid/a_out.
//         Nicht gehörte zp_s gehen als 0 ein; damit fallen die Paare p01, p1R, pR2 des Modells von selbst weg.
//       4 „dreh" (job_vorw = 0): φ_s = wrap18(rshr(a·DQ_s, 16)), c_s = rot(65536, 0, wrap18(−φ_s));
//         „wiener" (job_vorw = 1): φ_s = 0, c_s = (65536, 0). Nicht gehört: φ_s = 0, c_s = 0.
//       5 zr_s = sat18(rshr(zp_s·c_s, 16)); S0 = Σ zr_s; S1 = Σ D6_s·zr_s.
//       6 X0 = 16·S0 − vorw·N·PD (nur der Realteil), X1 = vorw ? S1 : 0. X0 wird nicht als Wert gebildet: der
//         Multiplizierer summiert 16·S0·R0 und je gehörtem SE −PD·R0 (exakt dasselbe Produkt X0·R0).
//       7 NQ22 = usat29(schieb(nn, SZ − 2)); DEN_k = max(A_k·PD + vorw·(NQ22 << 8), 2^(K_k − 1)); nb_k = bl(DEN_k);
//         mD_k = DEN_k auf 24 bit (>> abschneidend bzw. <<); R_k = divu(CN_k, mD_k), k = 0, 1.       Divisionen 2, 3
//         Die Untergrenze entsteht aus der Bitlänge: nb_k < K_k ⇔ DEN_k < 2^(K_k − 1); dann mD_k = 2^23, nb_k = K_k.
//       8 G0 = sat18(rshr(X0·R0, nb0 − K0)); G1 = sat18(rshr(X1·R1, nb1 − K1))   (Schiebung 0 … 31).
//       9 u_s = sat18(vorw·65536 + G0 + D6_s·G1) (bei „dreh" ist G1 = 0, also u_s = G0; nicht gehört: u_s = 0);
//         d_s = sat18(rshr(c_s·conj(u_s), 16)), γ_s = usat18(rshr(|u_s|², 16)), Γ_s = rshr(γ_s·AQ[2], 16).
//       Nicht gehörte SE: zr_s = u_s = d_s = 0, γ_s = Γ_s = 0 – der Demapper liefert dort q = 0 wie das Modell (die
//       Zellen dieser SE im Zellpuffer sind alt und gehen mit d_s = 0 nicht ein).
//   Konstanten: D6_s, DQ_s, A0/A1, K0/CN0, K1/CN1 je Maske aus der Tafel schlitz_form.hex (FORM_FILE, Adresse
//       0x40 + 8·maske + Wort 1 … 7; Format im Kopf von ng/rtl/gen/steuer_rom.py). KC, KE, AQ sind die Werte für Qm 2
//       oben (gleich den Tafelworten 0x80 … 0x82), W_NQ = 29 steckt in F1_NQ_MAX = 2^29 − 1 unten (Tafelwort 0x83).
//   ENTSCHEIDUNGEN (über Plan und Naht hinaus): (a) Pilotzeile = SE-Index s (Naht §4), nicht aus der Formtafel gelesen;
//       N und die Paare der Steigung folgen aus job_maske (Tafelwort +0 wird nicht gelesen). (b) Bei Form 1 gilt
//       Stufe 0, gleich was an job_stufe liegt (o_stufe = 0; nur Stufe 15 bleibt job_err). (c) Form 1 mit
//       job_maske = 0: job_err wie Stufe 15, kein Auftrag (bis C2 galt das auch für job_form = 2, 3; seit C3.8 sind
//       das die Formen 2 und 3, unten). (d) Grenzen der Tafelwerte in diesem Rechenwerk:
//       A_k·PD < 2^32 (A_k < 8 192; Tafel 845 … 2 534 und 0 … 788) und nb_k − K_k ≤ 31 (5-bit-Schiebung der Nachstufe;
//       der Generator hält das mit W_NQ ein). Für die Formen 2/3 trägt der Nennerweg drei Bits mehr (A_k < 2^16,
//       A_k·PD < 2^35).
//
// Schnittstellen
//   Auftrag job_valid/job_ready (job_ready = 1 nur im Ruhezustand, nicht im Takt von done und nur bei dm_busy = 0,
//     d. h. wenn der Demapper den vorigen Schlitz ganz gelesen hat) mit job_stufe (0 … 14, daraus Qm; 15: job_err und kein Auftrag), job_kenn,
//     job_eref (e_ref von ng_ref_est), job_sz (SZ von ng_wiener), job_nn, job_ph (nn und PH von ng_ref_est, u40),
//     job_gerade, job_komplex. Gegeben wird der Auftrag, sobald ng_wiener done gemeldet hat.
//     Stufe C: job_form[1:0] (0 Datenschlitz, 1 Steuerbereich, 2 Systemblock, 3 Anfrage), job_maske[2:0] (Form 1: Bit
//     s = SE s gehört), job_vorw (Formen 1, 2, 3: 1 „wiener", 0 „dreh"); alle drei auf 0 = Stand M2. Bei den Formen
//     1, 2, 3 sind job_gerade und job_komplex ohne Bedeutung, und es kommen so viele Blocksymbole, wie job_maske Bits
//     hat (Form 1), bzw. 9 (Form 2) oder 4 (Form 3) statt 13.
//   Leseport von ng_wiener: h_addr → h_re/h_im (H, s18) und h_gs (u17), Latenz 1. Gelesen wird nach der Annahme
//     (gs aller 44 Träger, 46 Takte) und je Datensymbol (H, 90 Takte); bis done darf ng_wiener nicht neu rechnen.
//   Datensymbole: exp_valid/exp_in = res_exp des Laderauftrags (job_fft = 1) des Datensymbols, vor dessen erstem
//     FFT-Wert; fft_valid/fft_idx/fft_re/fft_im = hnap_fft64 out_* (64 Werte, auch in aufeinanderfolgenden Takten,
//     ohne Gegendruck). Genau 13 Datensymbole je Auftrag (Form 1: so viele, wie SE gehört sind, in der Folge SE0, SE1,
//     SE2). FFT-Werte im Ruhezustand, nach dem letzten Symbol oder solange
//     die Werte des vorigen Symbols noch gelesen werden (90 Takte nach dessen letztem Wert) setzen err_fft.
//   CORDIC: cq_valid/cq_ready/cq_mode/cq_x/cq_y/cq_angle → hnap_cordic in_*; ca_valid/ca_ready/ca_phase/ca_xr/ca_yr
//     ← out_* (nur eigene Antworten, Kennung im Arbiter, einbau_plan.md: 4). Ein Auftrag zur Zeit.
//   Teiler: dq_valid/dq_ready/dq_n/dq_d → hnap_divu (FRAC = 17) in_*; da_valid/da_ready/da_q ← out_valid/out_ready/
//     out_q (Kennung 4). Drei Divisionen je Schlitz (s_m, R13, R182), gleich nach der Annahme, neben D1.
//     Form 1: ebenfalls drei (s_m, R0, R1), neben D1, sobald die Nenner stehen; E1 wartet auf die dritte.
//   a_valid (Puls) mit a_out (s18): Steigung a → ng_ref_est a_valid/a_in (Frequenznachführung, Kontext aus).
//   done (Puls) mit o_stufe, o_kenn, o_sm (s_m, u17), o_shl (SHL) → ng_demap_ml (job_valid = done).
//   Leseport für den Demapper, Latenz 2: rd_j (Zelle) → rd_zr/rd_zi, rd_m (Datensymbol) → rd_dr/rd_di (d_m) und
//     rd_gam (Γ_m), rd_i (Träger) → rd_gs (gs_i); gültig von done bis zur nächsten Annahme.
//   busy = 1 von der Annahme bis done. err_fft und err_ns bleiben bis rst (err_ns: Nachstufe überfahren, Entwurfsfehler).
//   Beobachtung (BEOB = 1; BEOB = 0 legt alle beob-Ausgänge auf 0):
//     by_*: Y je Datensymbol und Träger;  bk_* (Rechenwerk): Code 0 z (m, i; j = Zelle oder 1023 für Piloten),
//     1 zp (m, s19), 2 zr (m), 3 d (m), 4 γ (m), 5 Γ (m);
//     bf_* (Ablauf): 0 θ (m), 1 r (m), 2 φ (m), 3 c (m), 4 u (m), 5 p_u (m), 6 d (m, nur komplex = 0); am Ende
//     je ein Takt: 8 mu / s_m, 9 SHL, 10 a0 / b0, 11 Δa / Δb, 12 a / b, 13 PD / nd, 14 R13 / R182, 15 S0, 16 S1,
//     17 g0, 18 g1.
//   Beobachtung bei Form 1 (Abgriffe für die Vektoren sb_NNN von ng/sim/schlitz_vektoren.py --steuer; m = SE-Index s):
//     by_*: Y (m = s, i) → y.hex;  bk_*: 0 z (m = s, i; j = 40·s + Lage oder 1023) → z.hex, zelle.hex; 1 zp → zp.hex;
//     2 zr → zr.hex; 3 d → d.hex; 4 γ, 5 Γ → se.hex (für alle drei s, nicht gehörte mit 0; z und zp nur gehörte).
//     bf_* je SE: 2 φ_s → se.hex, 3 c_s → c.hex, 4 u_s → u.hex (alle drei s);
//     bf_* einzeln, in dieser Folge (a / b; Felder von eq1.hex = schlitz_fest.F1_E1_FELDER):
//       nach der Annahme: 23 NQ22, 24 DEN0 / nb0, 25 DEN1 / nb1;
//       nach dem letzten gehörten SE: 19 AS_r / AS_i, 20 a (zugleich a_valid/a_out);
//       am Ende je ein Takt: 8 mu / s_m, 9 SHL, 13 PD / nd, 15 S0, 16 S1, 21 X0_r / X0_i, 22 X1_r / X1_i, 26 mD0 / mD1,
//       27 R0 / R1, 28 G0, 29 G1.
//
// Rechenwerk: zwei Multiplizierer 25 × 18 mit A-, B-, M- und P-Register (DSP48E1, Akkumulator im P-Register; Spur 0
//   Realteile, Spur 1 Imaginärteile) für alle Produkte von D1 und E1, davor eine Registerstufe für die Operanden.
//   Eine gemeinsame Nachstufe für beide Spuren (nacheinander): rshr um n (SZ, 16, 20, nd − 1, nd + 3 oder 0; Form 1
//   auch nb0 − K0 und nb1 − K1) mit
//   32-bit-Fenster, Rundungsbit und Überlaufprüfung über Masken, danach sat18. Y wird beim Eintreffen der FFT-Werte
//   geschoben (zwei Schieber, Masken je Symbol). mant24 seriell (1 bit je Takt).
//   Pilotsumme (für die Zeitreserve, 2026-11-27): das Vorzeichen PIL[m][p] kommt als Register aus der Nachstufe
//   (n2pil, aus n1idx), die Rundungskonstante 2 steckt im Startwert bei Pilot 0 (pac = 2 ± z), je Pilot ein
//   Addierer mit Übertragseingang; Σ zp_m wird einen Takt nach zp_m aus dem Register zp_pv gebildet. Vorher lagen
//   Tafelzugriff, Vorzeichen und drei Addierer in einem Takt (+0,747 ns im Zusammenbau, ng/tb/rx_slot/ergebnis.txt).
//   Speicher: Zellpuffer 1024 × 36 (Blockspeicher mit Ausgangsregister); im LUT-RAM Y 64 × 36, gs 64 × 17 und je
//   16 Worte zp, θ, c, zr, d, γ, Γ.
//   Normierung von NNc und PD seriell (1 bit je Takt, gleich nach der Annahme).
// Takte (gemessen in ng/tb/eq_demap, Lauf real über 99 Schlitze, ergebnis.txt „Zeiten", Stand mit Q-Stufe
//   2026-11-27): nach der Annahme 46 Takte gs, dann die Normierung und die drei Divisionen neben D1. Je Datensymbol vom
//   letzten FFT-Wert bis zp_m 94 Takte, bis θ_m 130 (mit Lader und FFT, 937 Takte laut ng/tb/ref_est, also etwa 1 030
//   je Datensymbol); H wird nur in den ersten rund 90 Takten gelesen. E1 von θ_12 bis done: 1 051 … 1 066 Takte
//   (komplex 1, gerade 1), 1 081 … 1 091 (komplex 1, gerade 0), 1 672 … 1 700 (komplex 0); darin 11 Takte Bericht der
//   Einzelwerte (auch bei BEOB = 0). a_valid 621 … 636 Takte nach dem letzten FFT-Wert des Schlitzes. Mit fremden
//   Aufträgen am CORDIC (Lauf dicht_stoer, vor der Q-Stufe gemessen) bis θ_m höchstens 282 Takte.
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context im Zusammenbau ng_rx_slot, BEOB = 0, nach Verdrahtung
//   bei 10 ns; ng/tb/schlitz_synth/ergebnis.txt, Stand 2026-11-27): 2 862 LUT (218 als LUT-RAM), 2 307 FF, 1 RAMB36
//   (Zellpuffer, DOB_REG = 1), 2 DSP48E1 mit A-, B-, M- und P-Register; Wege mit Ziel in ng_eq ab +1,771 ns. Die
//   Einzelsynthese in ng/tb/eq_demap (2 870 LUT, +2,062 ns) stammt vom RTL vor der Pilotsumme und der Q-Stufe.
// Form 1, Rechenwerk: dieselben zwei Multiplizierer, derselbe Teiler, dieselbe Nachstufe – kein weiteres DSP. Neu sind
//   ein Merker „A × 16" neben dem Eckwert-Merker (für 16·zp_1 und 16·S0; bei Form 0 immer 0), die Ziele T_F0 und T_F1
//   (Schiebung nb − K) und der Lesezugriff auf schlitz_form.hex (64 Worte × 32 bit im LUT, Adresse {maske, Wort}).
//   Mitbenutzt werden die Ziele T_SR (Schiebung 0: A_k·PD → srm/sr, später u_s vor der Sättigung → srm/sr), T_DAB
//   (Spur 1, Schiebung 16: a·DQ_s → dbr), T_A (AS → mant24), T_S1, T_ZR, T_D, T_GA, T_GG und die Register nnc/nsh
//   (NQ22 und Normierung von DEN_k seriell, 1 bit je Takt), md (mD0), r13 (R0), r182 (R1), g0, g1, uu, cv.
// Form 1, Takte (aus dem Ablauf gezählt, NICHT gemessen – gemessen wird in ng/tb/eq_demap, Arbeitspaket C1.9): nach der
//   Annahme 46 Takte gs und die Normierung wie Form 0, dann NQ22 (≤ 23), A_k·PD (11) und DEN0, DEN1 normieren (≤ 17 +
//   21): rund 150 Takte bis zum Warten auf das erste Blocksymbol (dessen FFT-Werte kommen im Empfänger frühestens rund
//   870 Takte nach der Annahme); die drei Divisionen (3 × 44 Takte) laufen danach neben D1 und sind ohne fremde
//   Aufträge am Teiler rund 280 Takte nach der Annahme fertig. Je SE vom letzten FFT-Wert bis zp_s 94 Takte wie Form 0
//   (kein θ_s). Vom letzten zp_s bis a_valid rund 70 Takte, bis done rund 200 („wiener") bzw. rund 330 („dreh", drei
//   Drehungen mehr); darin 11 Takte Bericht der Einzelwerte.
// Form 1, Ressourcen (Schätzung mit Rechenweg, keine Synthese): rund +370 LUT (Operandenauswahl für neun neue Quellen
//   ≈ 60, Tafel und Wortwahl ≈ 30, Nenner DEN_k mit Addierer, Untergrenze und zweitem Nennerregister ≈ 70, NQ22 und
//   die neuen Quellen von nnc ≈ 45, Zähler und Nenner des Teilers ≈ 25, 19 neue Zustände mit ihren Übergängen ≈ 100,
//   Rest ≈ 40) und +91 FF (nq22 29, md1 24, Schiebungen 10, Zähler und Merker 24, „× 16" 4; gezählt), dazu bis 19 für
//   die neuen Zustände, falls die Synthese je Zustand ein Register legt: zusammen rund +110 FF.
//   Die Formelebene dieses Zweigs (Tafelzugriff, NQ22 mit Übertrag, Untergrenze über die Bitlänge, Summen im
//   Multiplizierer, Nachstufe mit 32-bit-Fenster) ist am 2026-11-28 in Ganzzahlrechnung gegen
//   schlitz_fest.steuer_ab_d1 nachgerechnet (alle sieben Masken, beide Zweige; 0 Abweichungen); der Ablauf Takt für
//   Takt und die Übersetzung sind es nicht.
//
// Formen 2 „Systemblock" und 3 „Anfrage" (Meilenstein C3, Arbeitspaket C3.8; ng/fpga/c3_naht.md §4.2, §4.3).
//   Bitgenau nach ng/sim/schlitz_fest.py, Kopf „Formen 2 und 3" (G1–G3) und Funktion block_ab_d1. Auftrag mit
//   job_form = 2 (N = 9 Blocksymbole) oder 3 (N = 4): Blocksymbol n = 0 … N − 1 in aufsteigender Folge, Zelle
//   j = 40·n + Lage (der Zellzähler läuft wie bei Form 0 durch), Pilotzeile n, immer QPSK (o_stufe = 0), alle N
//   Symbole gehört (job_maske ohne Wirkung), job_vorw wählt den Zweig wie bei Form 1. Die Formen 0 und 1 laufen wie
//   bisher: jede neue Weiche hängt am Merker fb (Form 2 oder 3), der bei ihnen 0 ist; frm ist bei den Formen 1, 2, 3
//   gesetzt – die Formen 2/3 gehen den Weg der Form 1 (dieselben Zustände S_F…, dieselben Ziele), bis auf:
//   G1  D1 je Blocksymbol wie Form 0 (Y, z, 40 Zellen, zp_n), kein θ_n.
//   G2  1, 2, 7 wie F2 (Skala, PD, NQ22, DEN_k, drei Divisionen); A_k·PD reicht bis u33 (A1 = 10 138): die Bits
//         34:32 des Produkts laufen neben dem 32-bit-Fenster der Nachstufe mit (n1x, n2x → srmx, srx).
//       3* AS = PD·zp_0 + 16·Σ_{n=1…N−1} zp_n·conj(zp_{n−1}) (s44) als eine Gruppe über die zwei Multiplizierer
//         (Zustand S_BA, je Index zwei Takte wie S_A der Form 0); a = vek(mant24(AS)) → a_valid/a_out.
//       4* „dreh": φ_n = wrap18(rshr(a·D2_n, 1)) mit D2_n = 2n − (N − 1) – das Produkt a·D2_n läuft wie a·DQ_s der
//         Form 1 über Spur 1 mit dem Ziel T_DAB, nur mit der Schiebung 1 und D2_n aus dem Schleifenzähler statt
//         aus der Tafel; c_n = rot(65536, 0, wrap18(−φ_n)), N Drehungen nacheinander. „wiener": c_n = (65536, 0).
//       5 zr_n, S0 (s22), S1 = Σ D6_n·zr_n (s25) mit D6_n aus der Tafel.
//       6* X0 = sat25(16·S0 − vorw·N·PD) je Komponente (nur der Realteil bekommt −N·PD): 16·S0 − N·PD entsteht als
//         Gruppe über die Multiplizierer (S_BX: S0 × 16 und −PD × N, Ziel T_SR → srm/sr), danach wird in einer
//         eigenen Registerstufe (S_BS) auf s25 gesättigt und nach srm/sr zurückgeschrieben; erst von dort geht X0
//         in die Operandenauswahl (S_FG: ein Produkt X0·R0 je Spur). X1 = vorw ? S1 : 0.
//       8, 9 wie F2: G0, G1, u_n = sat18(vorw·65536 + G0 + D6_n·G1) (D6·G1 s23), d_n, γ_n, Γ_n.
//   Konstanten: N fest je Form (FB_N2 = 9, FB_N3 = 4); D6_n, A0/A1, K0/CN0, K1/CN1 aus schlitz_form.hex, Worte
//       16·f + 10 … 16·f + 15 (0x2A … 0x2F, 0x3A … 0x3F; Format im Kopf von ng/rtl/gen/steuer_rom.py, Bericht C3.3 –
//       die Tafel bleibt 144 Worte, anders als c3_naht.md §4.3 vorsah). KC, KE, AQ, W_NQ wie Form 1.
//   ENTSCHEIDUNGEN C3.8: (a) Pilotzeile = n und die Zahl N sind nicht aus der Formtafel gelesen (Worte 0x20 … 0x29,
//       0x30 … 0x34: Zeile = n; N steht hier als Konstante, damit ng_eq und ng_rx_slot auch mit fehlender Tafel
//       dieselbe Symbolzahl haben). (b) Stufe 0, gleich was an job_stufe liegt; Stufe 15 bleibt job_err. (c) Die
//       Dreher laufen über den Multiplizierer (10 Takte Wartezeit je Blocksymbol mehr als mit einem eigenen
//       Addierwerk, dafür kein neues Rechenwerk); X0 wird über den Multiplizierer gebildet statt mit einem eigenen
//       28-bit-Subtrahierer. (d) x0_sat ist kein Ausgang, nur Beobachtung (bf-Kode 30).
//   Beobachtung (Abgriffe für die Vektoren bl_NNN, bleq_NNN von ng/sim/schlitz_vektoren.py --block; m = n):
//     by_*, bk_* wie Form 1 für alle N Blocksymbole; bf_* je Blocksymbol 2 φ_n, 3 c_n, 4 u_n; einzeln in dieser
//     Folge: 23 NQ22, 24 DEN0/nb0, 25 DEN1/nb1 (nach der Annahme); 19 AS, 20 a (nach dem letzten Blocksymbol);
//     21 X0_r/X0_i nach der Sättigung (vor X0·R0); am Ende je ein Takt 8, 9, 13, 15, 16, 30 x0_sat (an der Stelle
//     von 21), 22, 26, 27, 28, 29. Zusammen 3·N + 17 bf-Ereignisse und 5·N bk-Ereignisse außer z.
//   Takte (aus dem Ablauf gezählt, gemessen in C3.12 – Absatz „Gemessen“ unten; gestützt auf die in C1.9
//     gemessenen Zeiten der Form 1 mit denselben Wartezuständen – ng/tb/eq_demap/ergebnis.txt „Form 1: Zeiten":
//     letztes zp → a_valid 51 … 68, a_valid → done 146 = 26·3 + 68, je Drehung 38 statt 2 Takte; CORDIC unmittelbar
//     am Modul wie in ng/tb/eq_demap):
//     vor dem ersten Blocksymbol wie Form 1 (rund 150 Takte bis zum Warten, Divisionen rund 280 Takte nach der
//     Annahme fertig); je Blocksymbol vom letzten FFT-Wert bis zp_n 94 Takte. Vom letzten zp bis a_valid 2·N − 5
//     Takte mehr als Form 1 (S_BA 2·N + 1 statt 6): Form 2 rund 64 … 84, Form 3 rund 54 … 74 (mant24 schiebt bei
//     der größeren Summe bis 3 Takte länger). Von a_valid bis done „wiener" 26·N + 81 (S_FC 2N, S_FZ 2N + 1, S_FS1 N,
//     S_BX 2, S_BS 1, S_FG 6, je Symbol S_FU/S_FUW/S_FV 19, S_GG 2N, Bericht 11, S_DONE 1 und sechs Wartezustände zu
//     10, 10, 10, 10, 10, 9): Form 2 315, Form 3 185; „dreh" je Blocksymbol 36 Takte mehr: Form 2 639, Form 3 329.
//     Vom letzten zp bis done damit Form 2 rund 380 … 400 („wiener") bzw. 700 … 725 („dreh"), Form 3 rund 240 … 260
//     bzw. 385 … 405; im Zusammenbau ng_rx_slot je CORDIC-Auftrag 2 Takte mehr (Wahlregister, Antwortregister).
//     Die Naht (§4.3) schätzte für „dreh" 600 bzw. 330 Takte; eine Frist hängt daran nicht (§11 Y4, Y6).
//   Gemessen (C3.12, ng/tb/eq_demap/ergebnis.txt „Formen 2 und 3: Zeiten“, Lauf bl_real mit 94 Aufträgen, CORDIC
//     unmittelbar am Modul): a_valid → done genau wie gezählt – Form 2 315 („wiener“) / 639 („dreh“), Form 3 185 / 329;
//     letztes zp → a_valid Form 2 64 … 84, Form 3 54 … 72; letztes zp → done Form 2 379 … 399 / 703 … 723, Form 3
//     239 … 257 / 387 … 401; letzter FFT-Wert → zp_n 94; Annahme → Warten auf das erste Blocksymbol 83 … 124,
//     → div_ok 213 … 254; done → erster Softwert 21, → letzter Softwert 740 (Form 2) bzw. 340 (Form 3), → w_commit
//     1 061. Mit fremden Aufträgen an CORDIC und Teiler (Lauf bl_dicht) letztes zp → done bis 450 / 962 (Form 2) und
//     303 / 591 (Form 3).
//   Ressourcen (Schätzung mit Rechenweg, keine Synthese): kein weiteres DSP, kein weiterer Speicher; rund +155 LUT
//     (12 Tafelworte mehr und die zweite Adressform ≈ 45; Sättigung von X0 mit Rückschreiben nach srm/sr 2 × 25;
//     neue Auswahlterme der Operanden für S_BA, S_BX, D2_n und die Konstanten 16 und N ≈ 25; Schleifenenden nend/nlim
//     statt Konstanten, Weichen an fb, vier neue Zustände ≈ 35) und rund +30 FF (fb, f3, nend, nlim 10; n1x, n2x,
//     srmx, srx 12; x0f 1; Zustände bis 4).
//   Die Formelebene dieses Zweigs (Tafeladresse, A_k·PD mit 35 bit, Paarkette, a·D2_n mit Schiebung 1, X0 über
//   16·S0 − N·PD mit Sättigung aus den Bits 31:24, D6-Byte je Symbol) ist am 2026-11-29 in Ganzzahlrechnung gegen
//   die Vektoren ng/tb/eq_demap/vek_c3 (62 Aufträge) und 32 Zusatzfälle über schlitz_fest.block_ab_d1 nachgerechnet
//   (Arbeitspaket C3.8; 0 Abweichungen). Übersetzt, gelintet und Takt für Takt gegen dieselben Vektoren und
//   Zusatzfälle simuliert in C3.12 (ng/tb/eq_demap, Schritte B2 … B7; Formen 0 und 1 dort gleich dem Stand C2).
`timescale 1ns/1ps
`default_nettype none

module ng_eq #(
    parameter PIL_FILE  = "schlitz_pilot.hex",
    parameter FORM_FILE = "schlitz_form.hex",   // ng/rtl/rom: Konstanten des Schätzers der Formen 1 (je Maske), 2, 3
    parameter KW        = 8,
    parameter BEOB      = 1
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    // Auftrag
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [3:0]         job_stufe,
    input  wire [KW-1:0]      job_kenn,
    input  wire [3:0]         job_eref,
    input  wire [4:0]         job_sz,
    input  wire [39:0]        job_nn,
    input  wire [39:0]        job_ph,
    input  wire               job_gerade,
    input  wire               job_komplex,
    input  wire [1:0]         job_form,     // 0 Datenschlitz, 1 Steuerbereich, 2 Systemblock (N = 9), 3 Anfrage (N = 4)
    input  wire [2:0]         job_maske,    // Form 1: Bit s = SE s gehört (0: job_err); Formen 2, 3: ohne Wirkung
    input  wire               job_vorw,     // Formen 1, 2, 3: 1 „wiener" (Ablage bekannt), 0 „dreh"
    output reg                job_err,
    input  wire               dm_busy,
    // Leseport ng_wiener (Latenz 1)
    output wire [5:0]         h_addr,
    input  wire signed [17:0] h_re,
    input  wire signed [17:0] h_im,
    input  wire [16:0]        h_gs,
    // Datensymbole
    input  wire               exp_valid,
    input  wire [3:0]         exp_in,
    input  wire               fft_valid,
    input  wire [5:0]         fft_idx,
    input  wire signed [23:0] fft_re,
    input  wire signed [23:0] fft_im,
    // CORDIC
    output wire               cq_valid,
    input  wire               cq_ready,
    output reg                cq_mode,
    output reg  signed [23:0] cq_x,
    output reg  signed [23:0] cq_y,
    output reg  signed [17:0] cq_angle,
    input  wire               ca_valid,
    output wire               ca_ready,
    input  wire signed [17:0] ca_phase,
    input  wire signed [24:0] ca_xr,
    input  wire signed [24:0] ca_yr,
    // Teiler
    output wire               dq_valid,
    input  wire               dq_ready,
    output reg  [23:0]        dq_n,
    output reg  [23:0]        dq_d,
    input  wire               da_valid,
    output wire               da_ready,
    input  wire [23:0]        da_q,
    // Ergebnisse
    output reg                a_valid,
    output reg  signed [17:0] a_out,
    output reg                done,
    output reg  [3:0]         o_stufe,
    output reg  [KW-1:0]      o_kenn,
    output reg  [16:0]        o_sm,
    output reg  [5:0]         o_shl,
    // Leseport Demapper (Latenz 2)
    input  wire [9:0]         rd_j,
    input  wire [3:0]         rd_m,
    input  wire [5:0]         rd_i,
    output reg  signed [17:0] rd_zr,
    output reg  signed [17:0] rd_zi,
    output reg  signed [17:0] rd_dr,
    output reg  signed [17:0] rd_di,
    output reg  [17:0]        rd_gam,
    output reg  [16:0]        rd_gs,
    output wire               busy,
    output reg                err_fft,
    output reg                err_ns,      // Nachstufe überfahren (Entwurfsfehler, darf nie 1 werden)
    // Beobachtung
    output wire               by_valid,
    output wire [3:0]         by_m,
    output wire [5:0]         by_i,
    output wire [17:0]        by_re,
    output wire [17:0]        by_im,
    output wire               bk_valid,
    output wire [2:0]         bk_code,
    output wire [3:0]         bk_m,
    output wire [5:0]         bk_i,
    output wire [9:0]         bk_j,
    output wire [47:0]        bk_a,
    output wire [47:0]        bk_b,
    output wire               bf_valid,
    output wire [4:0]         bf_code,
    output wire [3:0]         bf_m,
    output wire [47:0]        bf_a,
    output wire [47:0]        bf_b
);
    // ================================================================ Konstanten
    localparam [23:0]        N13   = 24'd5162220;
    localparam [23:0]        N182  = 24'd5899680;
    localparam signed [17:0] C13   = 18'sd5041;
    localparam signed [17:0] C182  = 18'sd5761;

    function [23:0] kc_f;
        input [1:0] q;
        case (q)
        2'd0: kc_f = 24'd5767168;  2'd1: kc_f = 24'd7294955;  2'd2: kc_f = 24'd5033997;  default: kc_f = 24'd5004298;
        endcase
    endfunction
    function [4:0] ke_f;
        input [1:0] q;
        case (q)
        2'd0: ke_f = 5'd14;  2'd1: ke_f = 5'd16;  2'd2: ke_f = 5'd17;  default: ke_f = 5'd18;
        endcase
    endfunction
    function [16:0] aq_f;
        input [1:0] q;
        case (q)
        2'd0: aq_f = 17'd46341;  2'd1: aq_f = 17'd20724;  2'd2: aq_f = 17'd10112;  default: aq_f = 17'd5026;
        endcase
    endfunction
    function [1:0] qcode;                   // Stufe → Qm/2 − 1
        input [3:0] s;
        begin
            if (s <= 4'd4)       qcode = 2'd0;
            else if (s <= 4'd8)  qcode = 2'd1;
            else if (s <= 4'd11) qcode = 2'd2;
            else                 qcode = 2'd3;
        end
    endfunction
    function [5:0] bl48;                    // Bitlänge, 0 für 0
        input [47:0] v;
        integer k;
        begin
            bl48 = 6'd0;
            for (k = 0; k < 48; k = k + 1)
                if (v[k])
                    bl48 = k[5:0] + 6'd1;
        end
    endfunction
    function signed [17:0] sat18_24;
        input signed [23:0] v;
        begin
            if (v > 24'sd131071)       sat18_24 = 18'sd131071;
            else if (v < -24'sd131072) sat18_24 = -18'sd131072;
            else                       sat18_24 = v[17:0];
        end
    endfunction
    function signed [17:0] eckb;            // B-Operand aus s19: +2^17 → 2^16 (A wird verdoppelt)
        input signed [18:0] v;
        eckb = (v == 19'sd131072) ? 18'sd65536 : v[17:0];
    endfunction
    function eckf;
        input signed [18:0] v;
        eckf = (v == 19'sd131072);
    endfunction
    function pilot;                         // Träger i ist ein Pilot
        input [5:0] i;
        pilot = (i == 6'd5) || (i == 6'd16) || (i == 6'd27) || (i == 6'd38);
    endfunction
    function [1:0] pnr;                     // Nummer des Piloten
        input [5:0] i;
        pnr = (i == 6'd5) ? 2'd0 : (i == 6'd16) ? 2'd1 : (i == 6'd27) ? 2'd2 : 2'd3;
    endfunction
    // Form 1
    localparam [28:0] F1_NQ_MAX = 29'h1FFFFFFF;     // 2^F1_W_NQ − 1 mit F1_W_NQ = 29 (schlitz_form.hex, Wort 0x83)
    localparam [23:0] F1_MD_MIN = 24'h800000;       // mD an der Untergrenze DEN = 2^(K − 1)
    function [1:0] se_nr;                   // a_k-tes gehörtes SE der Maske a_m (3: gibt es nicht)
        input [2:0] a_m;
        input [1:0] a_k;
        begin
            case (a_k)
            2'd0:    se_nr = a_m[0] ? 2'd0 : (a_m[1] ? 2'd1 : (a_m[2] ? 2'd2 : 2'd3));
            2'd1:    se_nr = (a_m[0] && a_m[1]) ? 2'd1 : (((a_m[0] || a_m[1]) && a_m[2]) ? 2'd2 : 2'd3);
            2'd2:    se_nr = (a_m == 3'b111) ? 2'd2 : 2'd3;
            default: se_nr = 2'd3;
            endcase
        end
    endfunction
    function [9:0] z40;                     // erste Zelle des Blocksymbols a_n: 40·a_n
        input [3:0] a_n;
        z40 = {1'b0, a_n, 5'd0} + {3'd0, a_n, 3'd0};
    endfunction
    // Formen 2 und 3: Zahl N der Blocksymbole (Systemblock, Anfrage)
    localparam [3:0] FB_N2 = 4'd9, FB_N3 = 4'd4;

    localparam [5:0] S_IDLE = 6'd0,  S_GS   = 6'd1,  S_PD1  = 6'd2,  S_PD2  = 6'd3,  S_PD3  = 6'd4,  S_WY   = 6'd5,
                     S_Z    = 6'd6,  S_ZW   = 6'd7,  S_CQ   = 6'd8,  S_CA   = 6'd9,  S_A    = 6'd10, S_AW   = 6'd11,
                     S_MW   = 6'd12, S_B    = 6'd13, S_R    = 6'd14, S_RW   = 6'd15, S_DA   = 6'd16, S_DAW  = 6'd17,
                     S_AB   = 6'd18, S_C    = 6'd19, S_ZR   = 6'd20, S_ZRW  = 6'd21, S_S1   = 6'd22, S_S1W  = 6'd23,
                     S_G    = 6'd24, S_GW   = 6'd25, S_UI   = 6'd26, S_U    = 6'd27, S_PU   = 6'd28, S_UW   = 6'd29,
                     S_GG   = 6'd30, S_GGW  = 6'd31, S_BER  = 6'd32, S_DONE = 6'd33, S_THQ  = 6'd34;
    // Zustände nur der Form 1: Nenner (NQ22, A·PD, DEN normieren) vor dem ersten SE, dann E1 nach dem letzten gehörten SE
    localparam [5:0] S_FQ0  = 6'd35, S_FQ1  = 6'd36, S_FQ2  = 6'd37, S_FA   = 6'd38, S_FAW  = 6'd39, S_FN   = 6'd40,
                     S_FS   = 6'd41, S_FC   = 6'd42, S_FCW  = 6'd43, S_FZ   = 6'd44, S_FZW  = 6'd45, S_FS1  = 6'd46,
                     S_FS1W = 6'd47, S_FG   = 6'd48, S_FGW  = 6'd49, S_FU   = 6'd50, S_FUW  = 6'd51, S_FV   = 6'd52,
                     S_FBER = 6'd53;
    // Zustände nur der Formen 2 und 3: Steigung über die Paarkette (S_BA), X0 bilden (S_BX, S_BXW) und sättigen (S_BS)
    localparam [5:0] S_BA   = 6'd54, S_BX   = 6'd55, S_BXW  = 6'd56, S_BS   = 6'd57;
    // CORDIC-Aufrufe
    localparam [2:0] R_TH = 3'd0, R_A0 = 3'd1, R_B = 3'd2, R_B0 = 3'd3, R_PB = 3'd4, R_C = 3'd5, R_PU = 3'd6,
                     R_DU = 3'd7;
    // Ziele im Rechenwerk
    localparam [3:0] T_Z = 4'd0, T_A = 4'd1, T_SR = 4'd2, T_DAB = 4'd3, T_ZR = 4'd4, T_S1 = 4'd5, T_G0 = 4'd6,
                     T_G1 = 4'd7, T_D = 4'd8, T_GA = 4'd9, T_GG = 4'd10, T_F0 = 4'd11, T_F1 = 4'd12;

    // ================================================================ Tafel der Pilotvorzeichen
    (* rom_style = "distributed" *)
    reg [3:0] pil_rom [0:15];
    integer ti;
    initial begin
        for (ti = 0; ti < 16; ti = ti + 1)
            pil_rom[ti] = 4'd0;
        $readmemh(PIL_FILE, pil_rom, 0, 12);
    end

    // Tafel schlitz_form.hex (144 × 32 bit); gelesen werden hier nur die Worte 0x40 + 8·maske + 1 … 7 (Form 1) und
    // 0x2A … 0x2F, 0x3A … 0x3F (Formen 2 und 3)
    (* rom_style = "distributed" *)
    reg [31:0] form_rom [0:143];
    integer fti;
    initial begin
        for (fti = 0; fti < 144; fti = fti + 1)
            form_rom[fti] = 32'd0;
        $readmemh(FORM_FILE, form_rom, 0, 143);
    end

    // ================================================================ Auftrag, Zustand
    reg  [5:0]         st;
    reg  [2:0]         ruf;
    reg  [5:0]         ix;                  // Schleifenzähler (Träger bzw. m)
    reg  [2:0]         cc;
    reg  [3:0]         am;                  // m des geladenen Paars
    reg                ald;                 // Paar geladen
    reg  [3:0]         stufe_r;
    reg  [KW-1:0]      kenn_r;
    reg  [1:0]         qc;
    reg  [3:0]         eref;
    reg  [4:0]         sz;
    reg  [39:0]        nn_r, ph_r;
    reg                ger, kpx;
    reg  [3:0]         msym;                // Datensymbol in Bearbeitung (D1)
    wire [3:0]         pil_m = pil_rom[msym];   // Pilotvorzeichen des Symbols (vor der ersten Verwendung deklariert)
    reg  [9:0]         jc;                  // nächste Zelle
    reg  [18:0]        pd;
    reg  [4:0]         nd;
    reg  [23:0]        md;
    reg  [39:0]        nnc;
    reg  signed [5:0]  nsh;                 // nb − 24
    reg  [23:0]        pdx;
    reg  [4:0]         ndc;                 // 24 − nd
    reg  [23:0]        mu;
    reg  [5:0]         shl;
    reg  [16:0]        s_m, r13, r182;
    reg                div_go, div_ok;
    reg  [2:0]         dst;
    // Phasengerade
    reg  signed [17:0] a0, b0, ang, phi, a_r, b_r, pb, rr;
    reg  [3:0]         rm;
    reg                rv;
    reg  signed [29:0] bsx, bsy;            // Σ rot(zp_m)
    reg  signed [21:0] zps_r, zps_i;        // Σ zp_m
    reg  signed [31:0] srm, sr;             // Σ (m − 6)·r_m, Σ r_m
    reg  signed [31:0] da, dbr;
    // komplexe Gerade
    reg  signed [23:0] s0r, s0i;            // S0 (Konsument)
    reg  signed [31:0] s1r, s1i;
    reg  signed [17:0] g0r, g0i, g1r, g1i;
    reg  signed [23:0] ur_acc, ui_acc;      // g0 + (m − 6)·g1
    reg  signed [17:0] uu_r, uu_i;
    reg  signed [17:0] cv_r, cv_i;          // c_m (Schleife)
    reg  signed [18:0] zc_r, zc_i, zq_r, zq_i;     // geladene Paare (zp s19)
    // D1-Schleife
    reg  signed [17:0] hv_r, hv_i, yv_r, yv_i;
    reg  [5:0]         zpi;
    reg                zpv;
    // Pilotsumme (Konsument)
    reg  signed [20:0] pac_r, pac_i;
    reg  signed [17:0] zh_r;                // Realteil aus Spur 0 (Nachstufe)
    // Form 1 (Steuerbereich)
    reg                frm;                 // Auftrag der Form 1
    reg  [2:0]         msk;                 // gehörte SE (job_maske)
    reg                vorw;                // 1 „wiener", 0 „dreh"
    reg  [3:0]         nblk;                // Zahl der Blocksymbole des Auftrags (Form 0: 13, Form 1: N)
    reg                nqr, nqb, nqs;       // NQ22: Richtung (1 rechts), Rundungsbit, Überlauf beim Linksschieben
    reg  [4:0]         nqk;                 // NQ22: restliche Schiebungen
    reg  [28:0]        nq22;                // vorw ? NQ22 ohne das Rundungsbit : 0
    reg                nqc;                 // Rundungsbit von NQ22 (Übertrag in den Addierer von DEN)
    reg                dk;                  // Nenner in Arbeit: 0 DEN0, 1 DEN1
    reg  [4:0]         fkr;                 // K_k des Nenners in Arbeit (aus der Tafel, Register für die Zeitreserve)
    reg  [23:0]        md1;                 // mD1 (mD0 liegt in md)
    reg  [4:0]         nsf0, nsf1;          // Schiebung nb0 − K0 bzw. nb1 − K1 der Nachstufe (Ziele T_F0, T_F1)
    // Formen 2 und 3 (Systemblock, Anfrage); frm ist bei ihnen ebenfalls 1 (sie gehen den Weg der Form 1)
    reg                fb;                  // Auftrag der Form 2 oder 3
    reg                f3;                  // … der Form 3 (N = 4), sonst Form 2 (N = 9)
    reg  [3:0]         nend, nlim;          // Schleifen von E1 über die Blocksymbole: letzter Index und Zahl (Form 1:
                                            // 2 und 3, auch nicht gehörte SE; Formen 2/3: N − 1 und N)
    reg                x0f;                 // x0_sat: die Sättigung von X0 auf s25 hat gegriffen (nur Bericht)
    reg  [2:0]         srmx, srx;           // Bits 34:32 von A0·PD und A1·PD (srm und sr tragen die unteren 32)

    // ================================================================ Speicher
    (* ram_style = "block" *)
    reg  [35:0] zbuf [0:1023];              // Zellpuffer {z_r, z_i}
    (* ram_style = "distributed" *)
    reg  [35:0] ybuf [0:63];                // Y je Träger
    (* ram_style = "distributed" *)
    reg  [16:0] gsmem [0:63];               // gs je Träger
    (* ram_style = "distributed" *)
    reg  [37:0] zpmem [0:15];               // zp_m {re19, im19}
    (* ram_style = "distributed" *)
    reg  [17:0] thmem [0:15];
    (* ram_style = "distributed" *)
    reg  [35:0] cmem [0:15];
    (* ram_style = "distributed" *)
    reg  [35:0] zrmem [0:15];
    (* ram_style = "distributed" *)
    reg  [35:0] dmem [0:15];
    (* ram_style = "distributed" *)
    reg  [17:0] gmem [0:15];                // γ_m
    (* ram_style = "distributed" *)
    reg  [17:0] gammem [0:15];              // Γ_m

    reg         dw_e, gw_e;                 // Schreibports von dmem und gmem (je einer)
    reg  [3:0]  dw_a, gw_a;
    reg  [35:0] dw_d;
    reg  [17:0] gw_d;
    always @(posedge clk) begin
        if (dw_e)
            dmem[dw_a] <= dw_d;
        if (gw_e)
            gmem[gw_a] <= gw_d;
    end
    reg         zw_en;
    reg  [9:0]  zw_a;
    reg  [35:0] zw_d;
    reg  [35:0] zq1;
    reg  [35:0] dq1;
    reg  [17:0] gq1;
    reg  [16:0] sq1;
    always @(posedge clk) begin
        if (zw_en)
            zbuf[zw_a] <= zw_d;
        zq1    <= zbuf[rd_j];
        rd_zr  <= zq1[35:18];
        rd_zi  <= zq1[17:0];
        dq1    <= dmem[rd_m];
        rd_dr  <= dq1[35:18];
        rd_di  <= dq1[17:0];
        gq1    <= gammem[rd_m];
        rd_gam <= gq1;
        sq1    <= gsmem[rd_i];
        rd_gs  <= sq1;
    end

    assign h_addr = ix;

    // ================================================================ D1-Aufnahme: FFT-Ausgang → Y (unabhängig vom Ablauf)
    reg  [3:0]         e_nxt;
    reg                yfull;
    reg  [3:0]         ysym;                // aufgenommene Symbole
    reg                fv1, fv2;
    reg  [5:0]         fi1, fi2, yi2;
    reg                fu2;
    reg  signed [23:0] fr1, fm1;
    reg  [4:0]         ys;                  // Schiebung 14 + e_s − e_ref (0 … 28) von X << 12
    reg  [35:0]        rby, ovy;            // Masken: Rundungsbit ys − 1, Überlauf ab ys + 19
    reg  [19:0]        wr2, wi2;
    reg                rbr2, rbi2, ovr2, ovi2, sgr2, sgi2;
    reg  [3:0]         ym2;
    wire               cap_ok = (st != S_IDLE) && !yfull && (ysym != nblk);
    // Beobachtung: Nummer des Symbols in by_m (Form 0: m; Form 1: SE-Index des ysym-ten gehörten SE)
    // (Formen 2/3: Blocksymbol n = ysym wie Form 0)
    wire [3:0]         ysym_b = (frm && !fb) ? {2'b00, se_nr(msk, ysym[1:0])} : ysym;
    wire [4:0]         ys_n   = 5'd14 + {1'b0, e_nxt} - {1'b0, eref};
    integer kk;
    reg  [35:0]        rby_n, ovy_n;
    always @* begin
        for (kk = 0; kk < 36; kk = kk + 1) begin
            rby_n[kk] = (ys_n != 5'd0) && (kk[5:0] == {1'b0, ys_n} - 6'd1);
            ovy_n[kk] = ({1'b0, kk[5:0]} >= {2'd0, ys_n} + 7'd19);
        end
    end
    wire signed [35:0] xlr  = {fr1, 12'd0};
    wire signed [35:0] xli  = {fm1, 12'd0};
    wire signed [63:0] xlr6 = {{28{xlr[35]}}, xlr};
    wire signed [63:0] xli6 = {{28{xli[35]}}, xli};
    wire signed [63:0] xsr  = xlr6 >>> ys;
    wire signed [63:0] xsi  = xli6 >>> ys;
    wire        [35:0] xxr  = xlr ^ {36{xlr[35]}};
    wire        [35:0] xxi  = xli ^ {36{xli[35]}};
    wire signed [20:0] yr3  = $signed({wr2[19], wr2}) + $signed({20'd0, rbr2});
    wire signed [20:0] yi3  = $signed({wi2[19], wi2}) + $signed({20'd0, rbi2});
    wire signed [17:0] ysr  = ovr2 ? (sgr2 ? -18'sd131072 : 18'sd131071)
                                   : ((yr3 > 21'sd131071) ? 18'sd131071 : ((yr3 < -21'sd131072) ? -18'sd131072 : yr3[17:0]));
    wire signed [17:0] ysi  = ovi2 ? (sgi2 ? -18'sd131072 : 18'sd131071)
                                   : ((yi3 > 21'sd131071) ? 18'sd131071 : ((yi3 < -21'sd131072) ? -18'sd131072 : yi3[17:0]));
    // FFT-Platz → Träger (Plätze 42 … 63 = Träger −22 … −1, 1 … 22 = +1 … +22)
    wire               fu1  = (fi1 >= 6'd42) || ((fi1 >= 6'd1) && (fi1 <= 6'd22));
    wire [5:0]         fy1  = (fi1 >= 6'd42) ? (fi1 - 6'd42) : (fi1 + 6'd21);

    reg         yb_v;
    reg  [3:0]  yb_m;
    reg  [5:0]  yb_i;
    reg  [17:0] yb_r, yb_q;
    reg         yclr;                       // Ablauf: Y gelesen

    always @(posedge clk) begin
        yb_v <= 1'b0;
        if (exp_valid)
            e_nxt <= exp_in;
        fv1 <= fft_valid && cap_ok;
        fi1 <= fft_idx;
        fr1 <= fft_re;
        fm1 <= fft_im;
        if (fft_valid && !cap_ok)
            err_fft <= 1'b1;
        if (fft_valid && cap_ok && (fft_idx == 6'd0)) begin
            ys  <= ys_n;
            rby <= rby_n;
            ovy <= ovy_n;
        end
        // Stufe 2: Schiebung, Rundungsbit, Überlauf
        fv2  <= fv1;
        fi2  <= fi1;
        fu2  <= fu1;
        yi2  <= fy1;
        ym2  <= ysym_b;
        wr2  <= xsr[19:0];
        wi2  <= xsi[19:0];
        rbr2 <= |(xlr & rby);
        rbi2 <= |(xli & rby);
        ovr2 <= |(xxr & ovy);
        ovi2 <= |(xxi & ovy);
        sgr2 <= xlr[35];
        sgi2 <= xli[35];
        // Stufe 3: Sättigung, Y-Puffer
        if (fv2) begin
            if (fu2) begin
                yb_v <= 1'b1;
                yb_m <= ym2;
                yb_i <= yi2;
                yb_r <= ysr;
                yb_q <= ysi;
            end
            if (fi2 == 6'd63) begin
                yfull <= 1'b1;
                ysym  <= ysym + 4'd1;
            end
        end
        if (yclr)
            yfull <= 1'b0;
        if (st == S_IDLE)
            ysym <= 4'd0;
        // Reset nur für die Ablaufregister (am Ende: hat Vorrang)
        if (rst) begin
            fv1     <= 1'b0;
            fv2     <= 1'b0;
            yfull   <= 1'b0;
            ysym    <= 4'd0;
            err_fft <= 1'b0;
        end
    end
    always @(posedge clk)
        if (fv2 && fu2)
            ybuf[yi2] <= {ysr, ysi};

    // ================================================================ Rechenwerk (zwei Spuren, DSP48E1)
    // Stufe 0: Operanden o_* (kombinatorisch); Q-Stufe Register (Operandenauswahl, nur Logik davor; eingefügt für
    // die Zeitreserve, vorher lief die Auswahl unmittelbar in das B1-Register des DSP); P-Stufe Register; Stufe 1
    // A/B-Register (Vorzeichen); Stufe 2 M-Register; Stufe 3 P-Register. t3 = 1 im Takt, in dem P das Ergebnis einer
    // Gruppe (o_l) hält.
    reg                o_v, o_f, o_l, o_n0, o_n1, o_e0, o_e1;     // o_e: B = +2^17 (als 2^16, A doppelt)
    reg                o_s0, o_s1;                                // o_s: A × 16 (nur Form 1: 16·zp_1, 16·S0)
    reg  signed [24:0] o_x0, o_x1;
    reg  signed [17:0] o_y0, o_y1;
    reg  [3:0]         o_tag;
    reg  [5:0]         o_idx;
    reg                qv, qf, ql, qn0, qn1, qe0, qe1, qs0, qs1;
    reg  signed [24:0] qx0, qx1;
    reg  signed [17:0] qy0, qy1;
    reg  [3:0]         qtag;
    reg  [5:0]         qidx;
    reg                pv, pf, pl, pn0, pn1, pe0, pe1, ps0, ps1;
    reg  signed [24:0] px0, px1;
    reg  signed [17:0] pb0, pb1;
    reg  [3:0]         ptag, tag1, tag2, tag3;
    reg  [5:0]         pidx, idx1, idx2, idx3;
    reg  signed [24:0] a0_r, a1_r;
    reg  signed [17:0] b0_r, b1_r;
    reg  signed [42:0] m0_r, m1_r;
    reg  signed [47:0] p0, p1;
    reg                v1, f1, l1, v2, f2, l2, t3;
    // A-Operand: Vorzeichen, dann × 16 (Form 1; bei Form 0 ist ps immer 0), dann × 2 für den Eckwert
    wire signed [24:0] xn0 = pn0 ? -px0 : px0;
    wire signed [24:0] xn1 = pn1 ? -px1 : px1;
    wire signed [24:0] xh0 = ps0 ? (xn0 <<< 4) : xn0;
    wire signed [24:0] xh1 = ps1 ? (xn1 <<< 4) : xn1;

    always @(posedge clk) begin
        qx0  <= o_x0;
        qx1  <= o_x1;
        qy0  <= o_y0;
        qy1  <= o_y1;
        qn0  <= o_n0;
        qn1  <= o_n1;
        qe0  <= o_e0;
        qe1  <= o_e1;
        qs0  <= o_s0;
        qs1  <= o_s1;
        qtag <= o_tag;
        qidx <= o_idx;
        px0  <= qx0;
        px1  <= qx1;
        pb0  <= qy0;
        pb1  <= qy1;
        pn0  <= qn0;
        pn1  <= qn1;
        pe0  <= qe0;
        pe1  <= qe1;
        ps0  <= qs0;
        ps1  <= qs1;
        ptag <= qtag;
        pidx <= qidx;
        a0_r <= pe0 ? (xh0 <<< 1) : xh0;
        a1_r <= pe1 ? (xh1 <<< 1) : xh1;
        b0_r <= pb0;
        b1_r <= pb1;
        m0_r <= a0_r * b0_r;
        m1_r <= a1_r * b1_r;
        if (v2) begin
            p0 <= (f2 ? 48'sd0 : p0) + {{5{m0_r[42]}}, m0_r};
            p1 <= (f2 ? 48'sd0 : p1) + {{5{m1_r[42]}}, m1_r};
        end
        tag1 <= ptag; tag2 <= tag1; tag3 <= tag2;
        idx1 <= pidx; idx2 <= idx1; idx3 <= idx2;
    end
    always @(posedge clk) begin
        if (rst) begin
            qv <= 1'b0; qf <= 1'b0; ql <= 1'b0;
            pv <= 1'b0; pf <= 1'b0; pl <= 1'b0;
            v1 <= 1'b0; f1 <= 1'b0; l1 <= 1'b0;
            v2 <= 1'b0; f2 <= 1'b0; l2 <= 1'b0; t3 <= 1'b0;
        end else begin
            qv <= o_v; qf <= o_f; ql <= o_v & o_l;
            pv <= qv;  pf <= qf;  pl <= ql;
            v1 <= pv;  f1 <= pf;  l1 <= pl;
            v2 <= v1;  f2 <= f1;  l2 <= l1;
            t3 <= v2 & l2;
        end
    end

    // ---------------------------------------------------------------- Nachstufe: rshr um n, sat18 (Spur 0, dann 1)
    reg                hp;                  // Spur 1 wartet
    reg  signed [47:0] p1h;
    reg  [3:0]         htag;
    reg  [5:0]         hidx;
    reg                n0v, n0l;
    reg  [3:0]         n0tag;
    reg  [5:0]         n0idx;
    reg  signed [47:0] n0in;
    reg  [4:0]         n0n;
    reg  [47:0]        n0rb, n0ov;
    reg                n1v, n1l;
    reg  [3:0]         n1tag;
    reg  [5:0]         n1idx;
    reg  [31:0]        n1w;
    reg                n1rb, n1ov, n1sg;
    reg  [2:0]         n1x, n2x;            // Bits 34:32 des Eingangs (nur für das Ziel T_SR, Schiebung 0: A_k·PD bis 2^35)
    reg                n2v, n2l;
    reg  [3:0]         n2tag;
    reg  [5:0]         n2idx;
    reg  signed [32:0] n2r;
    reg  signed [17:0] n2s;
    reg  [17:0]        n2u;
    reg                n2pil;               // Vorzeichen PIL[m][p] des Piloten n2idx (aus n1idx, eine Stufe früher)
    reg                n2p0;                // n2idx ist Pilot 0 (Träger 5)

    // Schiebung je Ziel und Spur
    wire        ns_l   = !(t3 && (tag3 != T_A));          // nächster Eingang: Spur 1 aus dem Halteregister
    wire [3:0]  ns_tag = ns_l ? htag : tag3;
    reg  [4:0]  ns_n;
    always @* begin
        case (ns_tag)
        T_Z:     ns_n = sz;
        T_DAB:   ns_n = ns_l ? (fb ? 5'd1 : 5'd16) : 5'd20;   // Spur 1: a·DQ_s (Form 1) bzw. a·D2_n (Formen 2/3)
        T_SR:    ns_n = 5'd0;
        T_S1:    ns_n = 5'd0;
        T_G0:    ns_n = nd - 5'd1;
        T_G1:    ns_n = nd + 5'd3;
        T_F0:    ns_n = nsf0;
        T_F1:    ns_n = nsf1;
        default: ns_n = 5'd16;
        endcase
    end
    reg  [47:0] ns_rb, ns_ov;
    integer kn;
    always @* begin
        for (kn = 0; kn < 48; kn = kn + 1) begin
            ns_rb[kn] = (ns_n != 5'd0) && (kn[5:0] == {1'b0, ns_n} - 6'd1);
            ns_ov[kn] = ({1'b0, kn[5:0]} >= {2'd0, ns_n} + 7'd31);
        end
    end
    wire signed [63:0] n0x  = {{16{n0in[47]}}, n0in};
    wire signed [63:0] n0s  = n0x >>> n0n;
    wire        [47:0] n0xx = n0in ^ {48{n0in[47]}};
    wire signed [32:0] n1r  = $signed({n1w[31], n1w}) + $signed({32'd0, n1rb});

    always @(posedge clk) begin
        // Eingang
        if (t3 && (tag3 != T_A)) begin
            n0v   <= 1'b1;
            n0l   <= 1'b0;
            n0in  <= p0;
            n0tag <= tag3;
            n0idx <= idx3;
            p1h   <= p1;
            htag  <= tag3;
            hidx  <= idx3;
            hp    <= 1'b1;
            if (hp)
                err_ns <= 1'b1;
        end else if (hp) begin
            n0v   <= 1'b1;
            n0l   <= 1'b1;
            n0in  <= p1h;
            n0tag <= htag;
            n0idx <= hidx;
            hp    <= 1'b0;
        end else begin
            n0v   <= 1'b0;
        end
        n0n  <= ns_n;
        n0rb <= ns_rb;
        n0ov <= ns_ov;
        // Stufe 1: Fenster 32 bit, Rundungsbit, Überlauf
        n1v   <= n0v;
        n1l   <= n0l;
        n1tag <= n0tag;
        n1idx <= n0idx;
        n1w   <= n0s[31:0];
        n1x   <= n0in[34:32];
        n1rb  <= |(n0in & n0rb);
        n1ov  <= |(n0xx & n0ov);
        n1sg  <= n0in[47];
        // Stufe 2: Rundung, Sättigung
        n2v   <= n1v;
        n2l   <= n1l;
        n2tag <= n1tag;
        n2idx <= n1idx;
        n2r   <= n1r;
        n2x   <= n1x;
        n2s   <= n1ov ? (n1sg ? -18'sd131072 : 18'sd131071)
                      : ((n1r > 33'sd131071) ? 18'sd131071 : ((n1r < -33'sd131072) ? -18'sd131072 : n1r[17:0]));
        n2u   <= (n1ov || n1r > 33'sd262143) ? 18'h3FFFF : n1r[17:0];      // nur für γ (≥ 0)
        // msym steht, solange die Nachstufe Werte des Symbols führt (S_ZW wartet auf leer), daher hier schon gültig
        n2pil <= pil_m[pnr(n1idx)];
        n2p0  <= (n1idx == 6'd5);
        // Reset nur für die Ablaufregister (am Ende: hat Vorrang)
        if (rst) begin
            hp     <= 1'b0;
            n0v    <= 1'b0;
            n1v    <= 1'b0;
            n2v    <= 1'b0;
            err_ns <= 1'b0;
        end
    end

    wire leer = !(o_v || qv || pv || v1 || v2 || t3 || hp || n0v || n1v || n2v);

    // ================================================================ Operanden je Zustand
    wire [37:0] zpm_q = zpmem[ix[3:0]];
    wire [35:0] cm_q  = cmem[ix[3:0]];
    wire [35:0] zrm_q = zrmem[ix[3:0]];
    wire [17:0] gm_q  = gmem[ix[3:0]];
    wire signed [17:0] mm6 = $signed({14'd0, ix[3:0]}) - 18'sd6;       // m − 6
    wire signed [17:0] rm6 = $signed({14'd0, rm}) - 18'sd6;

    // Form 1: Tafelwort der Maske, gehörtes SE und die daraus abgeleiteten Operanden. Wortwahl: der Teiler hat Vorrang
    // (er holt den Zähler der Divisionen 2 und 3 am Ende der Divisionen 1 und 2, dst = 2 bzw. 4; in dieser Zeit läuft
    // D1, das die Tafel nicht liest – E1 beginnt erst nach div_ok), sonst je Zustand.
    reg  [2:0]         wsel;
    always @* begin
        if (dst == 3'd2)
            wsel = 3'd6;                                    // CN0 (Zähler der Division 2)
        else if (dst == 3'd4)
            wsel = 3'd7;                                    // CN1 (Zähler der Division 3)
        else begin
            case (st)
            S_FA:    wsel = 3'd5;                           // {A1, A0}
            S_FAW:   wsel = dk ? 3'd7 : 3'd6;               // K1 bzw. K0 (nach fkr)
            S_FC:    wsel = 3'd2 + {1'b0, ix[1:0]};         // DQ_s
            default: wsel = 3'd1;                           // {D6_2, D6_1, D6_0}
            endcase
        end
    end
    // Formen 2 und 3: Worte 16·f + 10 … 15 der Tafel (0x2A … 0x2F, 0x3A … 0x3F). {A1, A0}, K0/CN0 und K1/CN1 liegen
    // in den Worten 13, 14, 15 – mit der Adresse {3'b001, f3, 1'b1, w} sind das dieselben Wortnummern w = 5, 6, 7 wie
    // bei Form 1; D6_n steht in Wort 10 + n div 4 (w = 2 + ix[3:2]), Byte n mod 4.
    wire               wfest = (dst == 3'd2) || (dst == 3'd4) || (st == S_FA) || (st == S_FAW);
    wire [2:0]         wsb   = wfest ? wsel : (3'd2 + {1'b0, ix[3:2]});
    wire [7:0]         fadr  = fb ? {3'b001, f3, 1'b1, wsb} : {2'b01, msk, wsel};
    wire [31:0]        fq    = form_rom[fadr];
    // D6 des Blocksymbols ix (Form 1: s = ix ≤ 2, Bits 31:24 des Worts sind dort 0)
    wire signed [7:0]  d6_b  = (ix[1:0] == 2'd0) ? fq[7:0] : ((ix[1:0] == 2'd1) ? fq[15:8]
                                                  : ((ix[1:0] == 2'd2) ? fq[23:16] : fq[31:24]));
    wire [3:0]         msk4  = fb ? 4'b1111 : {1'b0, msk};          // Formen 2/3: alle N Blocksymbole gehört
    wire signed [4:0]  d2_b  = $signed({ix[3:0], 1'b0}) - $signed({1'b0, nend});   // Formen 2/3: D2_n = 2n − (N − 1), n = ix
    wire               hoert = msk4[ix[1:0]];               // SE ix gehört
    wire               pdg   = vorw && ((cc == 3'd1) ? msk[0] : ((cc == 3'd2) ? msk[1] : msk[2]));
    // zp_s und c_s des SE ix: nicht gehörte gehen als 0 ein, bei „wiener" ist c_s = 1
    wire signed [18:0] zpg_r = hoert ? $signed(zpm_q[37:19]) : 19'sd0;
    wire signed [18:0] zpg_i = hoert ? $signed(zpm_q[18:0])  : 19'sd0;
    wire signed [17:0] cf_r  = !hoert ? 18'sd0 : (vorw ? 18'sd65536 : $signed(cm_q[35:18]));
    wire signed [17:0] cf_i  = (!hoert || vorw) ? 18'sd0 : $signed(cm_q[17:0]);

    always @* begin
        o_v = 1'b0; o_f = 1'b0; o_l = 1'b0; o_n0 = 1'b0; o_n1 = 1'b0; o_e0 = 1'b0; o_e1 = 1'b0;
        o_s0 = 1'b0; o_s1 = 1'b0;
        o_x0 = 25'sd0; o_y0 = 18'sd0; o_x1 = 25'sd0; o_y1 = 18'sd0; o_tag = T_Z; o_idx = 6'd0;
        case (st)
        S_Z: begin
            // z = Y·conj(H): Re = Yr·Hr + Yi·Hi, Im = Yi·Hr − Yr·Hi
            if (zpv) begin
                o_v = 1'b1; o_tag = T_Z; o_idx = zpi;
                if (cc == 3'd0) begin
                    o_f = 1'b1;
                    o_x0 = {{7{yv_r[17]}}, yv_r}; o_y0 = hv_r;
                    o_x1 = {{7{yv_i[17]}}, yv_i}; o_y1 = hv_r;
                end else begin
                    o_l = 1'b1;
                    o_x0 = {{7{yv_i[17]}}, yv_i}; o_y0 = hv_i;
                    o_x1 = {{7{yv_r[17]}}, yv_r}; o_y1 = hv_i; o_n1 = 1'b1;
                end
            end
        end
        S_A: begin
            // Σ zp_m·conj(zp_{m−1}): Re = cr·qr + ci·qi, Im = ci·qr − cr·qi
            if (ald && (am != 4'd0)) begin
                o_v = 1'b1; o_tag = T_A;
                if (cc == 3'd1) begin
                    o_f = (am == 4'd1);
                    o_x0 = {{6{zc_r[18]}}, zc_r}; o_y0 = eckb(zq_r); o_e0 = eckf(zq_r);
                    o_x1 = {{6{zc_i[18]}}, zc_i}; o_y1 = eckb(zq_r); o_e1 = eckf(zq_r);
                end else begin
                    o_l = (am == 4'd12);
                    o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = eckb(zq_i); o_e0 = eckf(zq_i);
                    o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;
                end
            end
        end
        S_R: begin
            // Σ (m − 6)·r_m (Spur 0), Σ r_m (Spur 1)
            if (rv) begin
                o_v = 1'b1; o_tag = T_SR; o_f = (rm == 4'd0); o_l = (rm == 4'd12);
                o_x0 = {{7{rr[17]}}, rr}; o_y0 = rm6;
                o_x1 = {{7{rr[17]}}, rr}; o_y1 = 18'sd1;
            end
        end
        S_DA: begin
            o_v = 1'b1; o_tag = T_DAB; o_f = 1'b1; o_l = 1'b1;
            o_x0 = srm[24:0]; o_y0 = C182;
            o_x1 = sr[24:0];  o_y1 = C13;
        end
        S_ZR, S_FZ: begin
            // zp_m·c_m: Re = zr·cr − zi·ci, Im = zr·ci + zi·cr
            if (ald) begin
                o_v = 1'b1; o_tag = T_ZR; o_idx = {2'd0, am};
                if (cc == 3'd1) begin
                    o_f = 1'b1;
                    o_x0 = {{6{zc_r[18]}}, zc_r}; o_y0 = cv_r;
                    o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = cv_i;
                end else begin
                    o_l = 1'b1;
                    o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = cv_i; o_n0 = 1'b1;
                    o_x1 = {{6{zc_i[18]}}, zc_i}; o_y1 = cv_r;
                end
            end
        end
        S_S1: begin
            o_v = 1'b1; o_tag = T_S1; o_f = (ix == 6'd0); o_l = (ix == 6'd12);
            o_x0 = {{7{zrm_q[35]}}, zrm_q[35:18]}; o_y0 = mm6;
            o_x1 = {{7{zrm_q[17]}}, zrm_q[17:0]};  o_y1 = mm6;
        end
        S_G: begin
            if (cc == 3'd0) begin
                o_v = 1'b1; o_tag = T_G0; o_f = 1'b1; o_l = 1'b1;
                o_x0 = {s0r[23], s0r}; o_y0 = {1'b0, r13};
                o_x1 = {s0i[23], s0i}; o_y1 = {1'b0, r13};
            end else if (cc == 3'd2) begin
                o_v = 1'b1; o_tag = T_G1; o_f = 1'b1; o_l = 1'b1;
                o_x0 = s1r[24:0]; o_y0 = {1'b0, r182};
                o_x1 = s1i[24:0]; o_y1 = {1'b0, r182};
            end
        end
        S_U, S_FV: begin
            // d = c·conj(u): Re = cr·ur + ci·ui, Im = ci·ur − cr·ui;  γ = ur² + ui²
            o_idx = {2'd0, ix[3:0]};
            case (cc)
            3'd1: begin
                o_v = 1'b1; o_tag = T_D; o_f = 1'b1;
                o_x0 = {{7{cv_r[17]}}, cv_r}; o_y0 = uu_r;
                o_x1 = {{7{cv_i[17]}}, cv_i}; o_y1 = uu_r;
            end
            3'd2: begin
                o_v = 1'b1; o_tag = T_D; o_l = 1'b1;
                o_x0 = {{7{cv_i[17]}}, cv_i}; o_y0 = uu_i;
                o_x1 = {{7{cv_r[17]}}, cv_r}; o_y1 = uu_i; o_n1 = 1'b1;
            end
            3'd3: begin
                o_v = 1'b1; o_tag = T_GA; o_f = 1'b1;
                o_x0 = {{7{uu_r[17]}}, uu_r}; o_y0 = uu_r;
            end
            3'd4: begin
                o_v = 1'b1; o_tag = T_GA; o_l = 1'b1;
                o_x0 = {{7{uu_i[17]}}, uu_i}; o_y0 = uu_i;
            end
            default: ;
            endcase
        end
        S_GG: begin
            if (cc == 3'd0) begin
                o_v = 1'b1; o_tag = T_GG; o_f = 1'b1; o_l = 1'b1; o_idx = {2'd0, ix[3:0]};
                o_x0 = {7'd0, gm_q}; o_y0 = {1'b0, aq_f(qc)};
            end
        end
        // ------------------------------------------------ Form 1
        S_FA: begin
            // A0·PD (Spur 0) und A1·PD (Spur 1), Ziel T_SR (Schiebung 0): Ergebnisse in srm und sr
            o_v = 1'b1; o_tag = T_SR; o_f = 1'b1; o_l = 1'b1;
            o_x0 = {6'd0, pd}; o_y0 = {2'b00, fq[15:0]};
            o_x1 = {6'd0, pd}; o_y1 = {2'b00, fq[31:16]};
        end
        S_FS: begin
            // AS = 16·zp_1·conj(zp_0) + PD·conj(zp_1) + PD·zp_2 in einer Gruppe (zc = zp_1; zq = zp_0, zp_1, zp_2)
            o_tag = T_A;
            case (cc)
            3'd2: begin
                o_v = 1'b1; o_f = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1;
                o_x0 = {{6{zc_r[18]}}, zc_r}; o_y0 = eckb(zq_r); o_e0 = eckf(zq_r);
                o_x1 = {{6{zc_i[18]}}, zc_i}; o_y1 = eckb(zq_r); o_e1 = eckf(zq_r);
            end
            3'd3: begin
                o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1;
                o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = eckb(zq_i); o_e0 = eckf(zq_i);
                o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;
            end
            3'd4: begin
                o_v = 1'b1;
                o_x0 = {6'd0, pd}; o_y0 = eckb(zq_r); o_e0 = eckf(zq_r);
                o_x1 = {6'd0, pd}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;
            end
            3'd5: begin
                o_v = 1'b1; o_l = 1'b1;
                o_x0 = {6'd0, pd}; o_y0 = eckb(zq_r); o_e0 = eckf(zq_r);
                o_x1 = {6'd0, pd}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i);
            end
            default: ;
            endcase
        end
        S_FC: begin
            // „dreh", SE gehört: a·DQ_s auf Spur 1, Ziel T_DAB (Schiebung 16): rshr(a·DQ_s, 16) in dbr
            // Formen 2/3: a·D2_n mit der Schiebung 1 (D2_n ohne Tafel): rshr(a·D2_n, 1) in dbr
            if ((cc == 3'd0) && !vorw && hoert) begin
                o_v = 1'b1; o_tag = T_DAB; o_f = 1'b1; o_l = 1'b1;
                o_x1 = {{7{a_r[17]}}, a_r}; o_y1 = fb ? {{13{d2_b[4]}}, d2_b} : fq[17:0];
            end
        end
        S_FS1: begin
            // S1 = Σ D6_s·zr_s
            o_v = 1'b1; o_tag = T_S1; o_f = (ix == 6'd0); o_l = (ix[3:0] == nend);
            o_x0 = {{7{zrm_q[35]}}, zrm_q[35:18]}; o_y0 = {{10{d6_b[7]}}, d6_b};
            o_x1 = {{7{zrm_q[17]}}, zrm_q[17:0]};  o_y1 = {{10{d6_b[7]}}, d6_b};
        end
        S_FG: begin
            // X0·R0 = 16·S0·R0 − Σ über die gehörten SE von vorw·PD·R0 (nur Spur 0); X1·R1 mit X1 = vorw ? S1 : 0
            case (cc)
            3'd0: begin
                o_v = 1'b1; o_tag = T_F0; o_f = 1'b1;
                if (fb) begin
                    // Formen 2/3: X0 steht gesättigt in srm/sr (S_BX … S_BS) – ein Produkt je Spur
                    o_l = 1'b1;
                    o_x0 = srm[24:0]; o_y0 = {1'b0, r13};
                    o_x1 = sr[24:0];  o_y1 = {1'b0, r13};
                end else begin
                    o_s0 = 1'b1; o_s1 = 1'b1;
                    o_x0 = {s0r[23], s0r}; o_y0 = {1'b0, r13};
                    o_x1 = {s0i[23], s0i}; o_y1 = {1'b0, r13};
                end
            end
            3'd1, 3'd2, 3'd3: begin
                if (!fb) begin
                    o_v = 1'b1; o_tag = T_F0; o_l = (cc == 3'd3); o_n0 = 1'b1;
                    o_x0 = pdg ? {6'd0, pd} : 25'd0; o_y0 = {1'b0, r13};
                end
            end
            3'd5: begin
                o_v = 1'b1; o_tag = T_F1; o_f = 1'b1; o_l = 1'b1;
                o_x0 = vorw ? s1r[24:0] : 25'd0; o_y0 = {1'b0, r182};
                o_x1 = vorw ? s1i[24:0] : 25'd0; o_y1 = {1'b0, r182};
            end
            default: ;
            endcase
        end
        S_FU: begin
            // u_s vor der Sättigung = D6_s·G1 + G0 + vorw·65536 in einer Gruppe, Ziel T_SR: Ergebnisse in srm und sr
            // (uu trägt in Takt 1 G1, in Takt 2 G0)
            o_tag = T_SR;
            case (cc)
            3'd1: begin
                o_v = 1'b1; o_f = 1'b1;
                o_x0 = {{17{d6_b[7]}}, d6_b}; o_y0 = uu_r;
                o_x1 = {{17{d6_b[7]}}, d6_b}; o_y1 = uu_i;
            end
            3'd2: begin
                o_v = 1'b1;
                o_x0 = 25'sd1; o_y0 = uu_r;
                o_x1 = 25'sd1; o_y1 = uu_i;
            end
            3'd3: begin
                o_v = 1'b1; o_l = 1'b1;
                o_x0 = vorw ? 25'sd65536 : 25'sd0; o_y0 = 18'sd1;
            end
            default: ;
            endcase
        end
        // ------------------------------------------------ Formen 2 und 3
        S_BA: begin
            // AS = PD·zp_0 + 16·Σ_{n=1…N−1} zp_n·conj(zp_{n−1}) in einer Gruppe. zc = zp_am, zq = zp_{am−1}; je Index
            // zwei Takte: cc = 1 erste, cc = 0 zweite Produkte (wie S_A). Re = cr·qr + ci·qi, Im = ci·qr − cr·qi.
            o_tag = T_A;
            if (ald) begin
                if (am == 4'd0) begin
                    if (cc == 3'd1) begin               // Stützstelle Referenz: PD·zp_0 (ohne Konjugation)
                        o_v = 1'b1; o_f = 1'b1;
                        o_x0 = {6'd0, pd}; o_y0 = eckb(zc_r); o_e0 = eckf(zc_r);
                        o_x1 = {6'd0, pd}; o_y1 = eckb(zc_i); o_e1 = eckf(zc_i);
                    end
                end else if (cc == 3'd1) begin
                    o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1;
                    o_x0 = {{6{zc_r[18]}}, zc_r}; o_y0 = eckb(zq_r); o_e0 = eckf(zq_r);
                    o_x1 = {{6{zc_i[18]}}, zc_i}; o_y1 = eckb(zq_r); o_e1 = eckf(zq_r);
                end else begin
                    o_v = 1'b1; o_s0 = 1'b1; o_s1 = 1'b1; o_l = (am == nend);
                    o_x0 = {{6{zc_i[18]}}, zc_i}; o_y0 = eckb(zq_i); o_e0 = eckf(zq_i);
                    o_x1 = {{6{zc_r[18]}}, zc_r}; o_y1 = eckb(zq_i); o_e1 = eckf(zq_i); o_n1 = 1'b1;
                end
            end
        end
        S_BX: begin
            // X0 vor der Sättigung = 16·S0 − vorw·N·PD (nur Spur 0 bekommt −N·PD) in einer Gruppe, Ziel T_SR
            // (Schiebung 0): Ergebnisse in srm und sr. Die 16 steht am B-Eingang, nicht als „A × 16": 16·S0 reicht
            // bei Form 2 bis s26 und passte nicht in den 25-bit-Eingang A.
            o_v = 1'b1; o_tag = T_SR;
            if (cc == 3'd0) begin
                o_f = 1'b1;
                o_x0 = {s0r[23], s0r}; o_y0 = 18'sd16;
                o_x1 = {s0i[23], s0i}; o_y1 = 18'sd16;
            end else begin
                o_l = 1'b1; o_n0 = 1'b1;
                o_x0 = {6'd0, pd}; o_y0 = vorw ? {14'd0, nlim} : 18'sd0;
            end
        end
        default: ;
        endcase
    end

    // ================================================================ abgeleitete Größen
    wire [39:0] ph12   = ph_r >> 12;
    wire [39:0] nnc_n  = (nn_r >= ph12) ? ((nn_r == 40'd0) ? 40'd1 : nn_r) : ((ph12 == 40'd0) ? 40'd1 : ph12);
    wire        nnc_gr = |nnc[39:24];                   // NNc ≥ 2^24
    wire        nnc_kl = !nnc_gr && !nnc[23];           // NNc < 2^23
    wire        pd_kl  = (pdx != 24'd0) && !pdx[23];    // 0 < PD < 2^23
    // SHL = 17 + KE + (nb − 24) + 2 − SZ
    wire signed [7:0] shl_s = 8'sd19 + $signed({3'd0, ke_f(qc)}) + $signed({{2{nsh[5]}}, nsh}) - $signed({3'd0, sz});
    wire signed [17:0] th_q = thmem[ix[3:0]];
    wire signed [17:0] rr_n = th_q - b0 + ang;          // wrap18(θ_m − b0 − a0·m)
    // φ_m (gerade: b + a·m fortlaufend, sonst Phase von Σ zp_m)
    wire signed [17:0] phi_n = ger ? ((ix == 6'd0) ? b_r : (phi + a_r)) : pb;
    wire signed [29:0] bsx_n = bsx + {{5{ca_xr[24]}}, ca_xr};     // Σ rot(zp_m) mit der neuen Antwort
    wire signed [29:0] bsy_n = bsy + {{5{ca_yr[24]}}, ca_yr};
    wire signed [31:0] db_n = dbr - ({da[29:0], 2'b00} + {da[30:0], 1'b0});
    wire signed [23:0] u0r  = {{6{g0r[17]}}, g0r} - ({{4{g1r[17]}}, g1r, 2'b00} + {{5{g1r[17]}}, g1r, 1'b0});
    wire signed [23:0] u0i  = {{6{g0i[17]}}, g0i} - ({{4{g1i[17]}}, g1i, 2'b00} + {{5{g1i[17]}}, g1i, 1'b0});
    // Form 1: nächstes gehörtes SE nach msym; NQ22; Nenner DEN_k = A_k·PD + vorw·(NQ22 << 8) und Schiebung nb_k − K_k
    wire [2:0]         mhi    = msk & (3'b110 << msym[1:0]);       // gehörte SE oberhalb von msym
    wire [1:0]         mnx    = mhi[1] ? 2'd1 : 2'd2;
    wire               nq_sat = nqs || (|nnc[39:29]) || ((&nnc[28:0]) && nqb);     // schieb(nn, SZ − 2) ≥ 2^29
    wire [34:0]        apd_w  = dk ? {srx, sr} : {srmx, srm};      // A_k·PD (Form 1 < 2^32, Formen 2/3 bis 2^35)
    wire [29:0]        denh_w = {3'd0, apd_w[34:8]} + {1'b0, nq22} + {29'd0, nqc};
    wire [39:0]        den_w  = {2'd0, denh_w, apd_w[7:0]};
    wire signed [6:0]  fsh_w  = $signed({nsh[5], nsh}) + 7'sd24 - $signed({2'b00, fkr});   // nb − K; < 0: Untergrenze
    wire [23:0]        fmd_w  = fsh_w[6] ? F1_MD_MIN : nnc[23:0];  // mD_k
    wire [4:0]         fns_w  = fsh_w[6] ? 5'd0 : fsh_w[4:0];      // nb_k − K_k
    // u_s = sat18(…) aus srm/sr; nicht gehörte SE: 0
    wire signed [17:0] uf_r   = hoert ? sat18_24(srm[23:0]) : 18'sd0;
    wire signed [17:0] uf_i   = hoert ? sat18_24(sr[23:0])  : 18'sd0;
    // nur für den Bericht (Beobachtung): N·PD (N ≤ 3) und X0_r = 16·S0_r − vorw·N·PD
    wire [20:0]        npd_w  = (nblk[0] ? {2'd0, pd} : 21'd0) + (nblk[1] ? {1'b0, pd, 1'b0} : 21'd0);
    wire [47:0]        x0r_b  = {{20{s0r[23]}}, s0r, 4'd0} - (vorw ? {27'd0, npd_w} : 48'd0);

    // Formen 2 und 3: Sättigung von X0 auf s25 (X0 vor der Sättigung steht nach S_BXW in srm und sr): der Wert passt
    // genau dann nicht in s25, wenn die Bits 31:24 nicht alle gleich sind
    wire               xso_r  = (srm[31:24] != 8'h00) && (srm[31:24] != 8'hFF);
    wire               xso_i  = (sr[31:24] != 8'h00) && (sr[31:24] != 8'hFF);

    // mant24 (seriell)
    reg  signed [47:0] mx, my;
    reg  [47:0]        mblq;
    reg  [4:0]         msh;
    reg  [2:0]         mst;                 // 0 frei, 1 Betrag, 2 Bitlänge, 3 schieben, 4 fertig
    wire [47:0]        mabx = mx[47] ? (~mx + 48'd1) : mx;
    wire [47:0]        maby = my[47] ? (~my + 48'd1) : my;
    wire [5:0]         mbl  = bl48(mblq);

    assign job_ready = (st == S_IDLE) && !dm_busy && !done;      // im Takt von done startet der Demapper erst
    assign busy      = (st != S_IDLE);
    assign cq_valid  = (st == S_CQ);
    assign ca_ready  = (st == S_CA);
    assign dq_valid  = (dst == 3'd1) || (dst == 3'd3) || (dst == 3'd5);
    assign da_ready  = (dst == 3'd2) || (dst == 3'd4) || (dst == 3'd6);

    // Beobachtung (Ablauf, Rechenwerk)
    reg         fe_v;
    reg  [4:0]  fe_c;
    reg  [3:0]  fe_m;
    reg  [47:0] fe_a, fe_b;
    reg         ke_v;
    reg  [2:0]  ke_c;
    reg  [3:0]  ke_m;
    reg  [5:0]  ke_i;
    reg  [9:0]  ke_j;
    reg  [47:0] ke_a, ke_b;
    reg         zp_pend;
    reg  [3:0]  zp_pm;
    reg  [37:0] zp_pv;

    // Pilotsumme: pac = 2 + Σ_p PIL·z (die Rundungskonstante von rshr(·, 2) steckt im Startwert bei Pilot 0), je Pilot
    // ein Addierer/Subtrahierer mit Übertragseingang (PIL = −1: pac + ~z + 1); das Vorzeichen kommt als Register n2pil.
    wire signed [20:0] pzh_r = {{3{zh_r[17]}}, zh_r};
    wire signed [20:0] pzh_i = {{3{n2s[17]}}, n2s};
    wire signed [20:0] pac_br = n2p0 ? 21'sd2 : pac_r;
    wire signed [20:0] pac_bi = n2p0 ? 21'sd2 : pac_i;
    wire signed [20:0] pac_nr = pac_br + (pzh_r ^ {21{n2pil}}) + {20'd0, n2pil};
    wire signed [20:0] pac_ni = pac_bi + (pzh_i ^ {21{n2pil}}) + {20'd0, n2pil};
    wire signed [18:0] zp_nr  = pac_nr[20:2];           // s19 (bis +2^17), nach Pilot 3
    wire signed [18:0] zp_ni  = pac_ni[20:2];

    // ================================================================ Ablauf, Konsument, mant24, Teiler
    always @(posedge clk) begin
        done    <= 1'b0;
        a_valid <= 1'b0;
        job_err <= 1'b0;
        zw_en   <= 1'b0;
        yclr    <= 1'b0;
        fe_v    <= 1'b0;
        ke_v    <= 1'b0;
        dw_e    <= 1'b0;
        gw_e    <= 1'b0;
        // -------------------------------------------------------- Konsument (Ausgang der Nachstufe)
        if (zp_pend) begin
            zp_pend <= 1'b0;
            zps_r   <= zps_r + {{3{zp_pv[37]}}, zp_pv[37:19]};
            zps_i   <= zps_i + {{3{zp_pv[18]}}, zp_pv[18:0]};
            ke_v <= 1'b1; ke_c <= 3'd1; ke_m <= zp_pm; ke_i <= 6'd0; ke_j <= 10'd0;
            ke_a <= {{29{zp_pv[37]}}, zp_pv[37:19]}; ke_b <= {{29{zp_pv[18]}}, zp_pv[18:0]};
        end
        if (n2v) begin
            if (!n2l) begin
                // Spur 0
                case (n2tag)
                T_Z, T_ZR, T_D: zh_r <= n2s;
                T_SR: begin
                    srm  <= n2r[31:0];
                    srmx <= n2x;
                end
                T_DAB: da  <= n2r[31:0];
                T_S1:  s1r <= n2r[31:0];
                T_G0, T_F0: g0r <= n2s;
                T_G1, T_F1: g1r <= n2s;
                T_GA: begin
                    gw_e <= 1'b1; gw_a <= n2idx[3:0]; gw_d <= n2u;
                    ke_v <= 1'b1; ke_c <= 3'd4; ke_m <= n2idx[3:0]; ke_i <= 6'd0; ke_j <= 10'd0;
                    ke_a <= {30'd0, n2u}; ke_b <= 48'd0;
                end
                T_GG: begin
                    gammem[n2idx[3:0]] <= n2r[17:0];
                    ke_v <= 1'b1; ke_c <= 3'd5; ke_m <= n2idx[3:0]; ke_i <= 6'd0; ke_j <= 10'd0;
                    ke_a <= {{15{n2r[32]}}, n2r}; ke_b <= 48'd0;
                end
                default: ;
                endcase
            end else begin
                // Spur 1
                case (n2tag)
                T_Z: begin
                    ke_v <= 1'b1; ke_c <= 3'd0; ke_m <= msym; ke_i <= n2idx;
                    ke_a <= {{30{zh_r[17]}}, zh_r}; ke_b <= {{30{n2s[17]}}, n2s};
                    if (pilot(n2idx)) begin
                        ke_j <= 10'd1023;
                        pac_r <= pac_nr;
                        pac_i <= pac_ni;
                        if (pnr(n2idx) == 2'd3) begin
                            zpmem[msym] <= {zp_nr, zp_ni};
                            zc_r    <= zp_nr;   // zp_m für den CORDIC-Auftrag θ_m
                            zc_i    <= zp_ni;
                            zp_pend <= 1'b1;    // Σ zp_m einen Takt später aus zp_pv (S_ZW wartet auf !zp_pend)
                            zp_pm   <= msym;
                            zp_pv   <= {zp_nr, zp_ni};
                        end
                    end else begin
                        ke_j  <= jc;
                        zw_en <= 1'b1;
                        zw_a  <= jc;
                        zw_d  <= {zh_r, n2s};
                        jc    <= jc + 10'd1;
                    end
                end
                T_SR: begin
                    sr   <= n2r[31:0];
                    srx  <= n2x;
                end
                T_DAB: dbr <= n2r[31:0];
                T_S1:  s1i <= n2r[31:0];
                T_G0, T_F0: g0i <= n2s;
                T_G1, T_F1: g1i <= n2s;
                T_ZR: begin
                    zrmem[n2idx[3:0]] <= {zh_r, n2s};
                    s0r <= s0r + {{6{zh_r[17]}}, zh_r};
                    s0i <= s0i + {{6{n2s[17]}}, n2s};
                    ke_v <= 1'b1; ke_c <= 3'd2; ke_m <= n2idx[3:0]; ke_i <= 6'd0; ke_j <= 10'd0;
                    ke_a <= {{30{zh_r[17]}}, zh_r}; ke_b <= {{30{n2s[17]}}, n2s};
                end
                T_D: begin
                    dw_e <= 1'b1; dw_a <= n2idx[3:0]; dw_d <= {zh_r, n2s};
                    ke_v <= 1'b1; ke_c <= 3'd3; ke_m <= n2idx[3:0]; ke_i <= 6'd0; ke_j <= 10'd0;
                    ke_a <= {{30{zh_r[17]}}, zh_r}; ke_b <= {{30{n2s[17]}}, n2s};
                end
                default: ;
                endcase
            end
        end
        // -------------------------------------------------------- mant24
        case (mst)
        3'd1: begin
            mblq <= mabx | maby;
            mst  <= 3'd2;
        end
        3'd2: begin
            msh <= (mbl > 6'd23) ? (mbl[4:0] - 5'd23) : 5'd0;
            mst <= 3'd3;
        end
        3'd3: begin
            if (msh != 5'd0) begin
                mx  <= mx >>> 1;
                my  <= my >>> 1;
                msh <= msh - 5'd1;
            end else begin
                mst <= 3'd4;
            end
        end
        default: ;
        endcase
        if (t3 && (tag3 == T_A)) begin
            mx  <= p0;
            my  <= p1;
            mst <= 3'd1;
            if (frm) begin                  // Form 1: Bericht AS
                fe_v <= 1'b1; fe_c <= 5'd19; fe_m <= 4'd0;
                fe_a <= p0; fe_b <= p1;
            end
        end
        // -------------------------------------------------------- Teiler (neben D1)
        case (dst)
        3'd0: begin
            if (div_go) begin
                div_go <= 1'b0;
                dq_n   <= kc_f(qc);
                dq_d   <= mu;
                dst    <= 3'd1;
            end
        end
        3'd1, 3'd3, 3'd5: begin
            if (dq_ready)
                dst <= dst + 3'd1;
        end
        3'd2: begin
            if (da_valid) begin
                s_m  <= da_q[16:0];
                dq_n <= N13;
                dq_d <= md;
                dst  <= 3'd3;
                if (frm)                    // Form 1: Division 2 = CN0 / mD0 (mD0 liegt in md)
                    dq_n <= {1'b0, fq[22:0]};
            end
        end
        3'd4: begin
            if (da_valid) begin
                r13  <= (da_q > 24'd131071) ? 17'd131071 : da_q[16:0];
                dq_n <= N182;
                dst  <= 3'd5;
                if (frm) begin              // Form 1: Division 3 = CN1 / mD1
                    dq_n <= {1'b0, fq[22:0]};
                    dq_d <= md1;
                end
            end
        end
        3'd6: begin
            if (da_valid) begin
                r182   <= (da_q > 24'd131071) ? 17'd131071 : da_q[16:0];
                div_ok <= 1'b1;
                dst    <= 3'd0;
            end
        end
        default: dst <= 3'd0;
        endcase

        // -------------------------------------------------------- Ablauf
        case (st)
        S_IDLE: begin
            if (job_valid && !dm_busy && !done) begin
                if ((job_stufe == 4'd15) || ((job_form == 2'd1) && (job_maske == 3'd0))) begin
                    job_err <= 1'b1;
                end else begin
                    stufe_r <= job_stufe;
                    kenn_r  <= job_kenn;
                    qc      <= qcode(job_stufe);
                    eref    <= job_eref;
                    sz      <= job_sz;
                    nn_r    <= job_nn;
                    ph_r    <= job_ph;
                    ger     <= job_gerade;
                    kpx     <= job_komplex;
                    msym    <= 4'd0;
                    jc      <= 10'd0;
                    pd      <= 19'd0;
                    zps_r   <= 22'sd0;
                    zps_i   <= 22'sd0;
                    div_ok  <= 1'b0;
                    ix      <= 6'd0;
                    st      <= S_GS;
                    frm     <= (job_form != 2'd0);
                    fb      <= job_form[1];
                    f3      <= job_form[0];
                    msk     <= job_maske;
                    vorw    <= job_vorw;
                    nblk    <= 4'd13;
                    nend    <= 4'd12;
                    nlim    <= 4'd13;
                    if (job_form == 2'd1) begin     // Form 1: QPSK, erstes gehörtes SE, so viele Blocksymbole wie Maskenbits
                        stufe_r <= 4'd0;
                        qc      <= 2'd0;
                        msym    <= {2'b00, se_nr(job_maske, 2'd0)};
                        jc      <= z40({2'b00, se_nr(job_maske, 2'd0)});
                        nblk    <= {3'd0, job_maske[0]} + {3'd0, job_maske[1]} + {3'd0, job_maske[2]};
                        nend    <= 4'd2;
                        nlim    <= 4'd3;
                    end
                    if (job_form[1]) begin          // Formen 2, 3: QPSK, N Blocksymbole n = 0 … N − 1 ab Zelle 0
                        stufe_r <= 4'd0;
                        qc      <= 2'd0;
                        nblk    <= job_form[0] ? FB_N3 : FB_N2;
                        nend    <= (job_form[0] ? FB_N3 : FB_N2) - 4'd1;
                        nlim    <= job_form[0] ? FB_N3 : FB_N2;
                    end
                end
            end
        end
        // ---------------------------------------------- gs aller Träger lesen, PD
        S_GS: begin
            ix <= ix + 6'd1;
            if (ix != 6'd0) begin
                gsmem[ix - 6'd1] <= h_gs;
                if (pilot(ix - 6'd1))
                    pd <= pd + {2'd0, h_gs};
            end
            if (ix == 6'd44)
                st <= S_PD1;
        end
        S_PD1: begin
            nnc <= nnc_n;
            pdx <= {5'd0, pd};
            nsh <= 6'sd0;
            ndc <= 5'd0;
            st  <= S_PD2;
        end
        S_PD2: begin
            // NNc auf [2^23, 2^24) und PD auf [2^23, 2^24) schieben, 1 bit je Takt (höchstens 23 Takte):
            // mu = NNc >> (nb − 24) bzw. << (24 − nb), nsh = nb − 24; mD = PD << (24 − nd), ndc = 24 − nd
            if (nnc_gr) begin
                nnc <= nnc >> 1;
                nsh <= nsh + 6'sd1;
            end else if (nnc_kl) begin
                nnc <= nnc << 1;
                nsh <= nsh - 6'sd1;
            end
            if (pd_kl) begin
                pdx <= pdx << 1;
                ndc <= ndc + 5'd1;
            end
            if (!nnc_gr && !nnc_kl && !pd_kl)
                st <= S_PD3;
        end
        S_PD3: begin
            mu     <= nnc[23:0];
            md     <= pdx;
            nd     <= (pd == 19'd0) ? 5'd1 : (5'd24 - ndc);
            shl    <= (shl_s < 8'sd0) ? 6'd0 : ((shl_s > 8'sd47) ? 6'd47 : shl_s[5:0]);
            div_go <= 1'b1;
            st     <= S_WY;
            if (frm) begin                  // Form 1: erst die Nenner der Divisionen 2 und 3, dann alle drei Divisionen
                div_go <= 1'b0;
                st     <= S_FQ0;
            end
        end
        // ---------------------------------------------- Form 1: NQ22, Nenner DEN0 und DEN1 (vor dem ersten SE)
        S_FQ0: begin
            nnc <= nn_r;
            nqr <= (sz >= 5'd2);
            nqk <= (sz >= 5'd2) ? (sz - 5'd2) : (5'd2 - sz);
            nqb <= 1'b0;
            nqs <= 1'b0;
            st  <= S_FQ1;
        end
        S_FQ1: begin
            // schieb(nn, SZ − 2), 1 bit je Takt: rechts mit dem zuletzt herausgeschobenen Bit als Rundungsbit, links mit
            // Merker für den Überlauf
            if (nqk != 5'd0) begin
                nqk <= nqk - 5'd1;
                if (nqr) begin
                    nqb <= nnc[0];
                    nnc <= nnc >> 1;
                end else begin
                    nqs <= nqs | nnc[39];
                    nnc <= nnc << 1;
                end
            end else begin
                st <= S_FQ2;
            end
        end
        S_FQ2: begin
            // NQ22 = usat29(nnc + Rundungsbit); abgelegt ohne das Rundungsbit (es geht als Übertrag in DEN), bei „dreh" 0
            nq22 <= !vorw ? 29'd0 : (nq_sat ? F1_NQ_MAX : nnc[28:0]);
            nqc  <= vorw && !nq_sat && nqb;
            dk   <= 1'b0;
            fe_v <= 1'b1; fe_c <= 5'd23; fe_m <= 4'd0;
            fe_a <= {19'd0, nq_sat ? F1_NQ_MAX : (nnc[28:0] + {28'd0, nqb})}; fe_b <= 48'd0;
            st   <= S_FA;
        end
        S_FA: st <= S_FAW;                  // Produkte A0·PD, A1·PD (Operanden oben)
        S_FAW: begin
            if (leer) begin
                nnc <= den_w;               // DEN0 bzw. (zweiter Durchgang, dk = 1) DEN1
                nsh <= 6'sd0;
                fkr <= fq[28:24];           // K0 bzw. K1
                st  <= S_FN;
            end
        end
        S_FN: begin
            // DEN_k auf [2^23, 2^24) schieben wie NNc (nsh = nb − 24). Nach links nur, solange nb ≥ K_k möglich ist:
            // fsh_w < 0 heißt DEN_k < 2^(K_k − 1), dann gilt die Untergrenze (mD = 2^23, Schiebung 0).
            if (nnc_gr) begin
                nnc <= nnc >> 1;
                nsh <= nsh + 6'sd1;
            end else if (nnc_kl && !fsh_w[6]) begin
                nnc <= nnc << 1;
                nsh <= nsh - 6'sd1;
            end else begin
                fe_v <= 1'b1; fe_c <= dk ? 5'd25 : 5'd24; fe_m <= 4'd0;
                fe_a <= fsh_w[6] ? (48'd1 << (fkr - 5'd1)) : {8'd0, den_w};
                fe_b <= {42'd0, {1'b0, fkr} + (fsh_w[6] ? 6'd0 : fsh_w[5:0])};
                if (!dk) begin
                    md   <= fmd_w;
                    nsf0 <= fns_w;
                    dk   <= 1'b1;
                    st   <= S_FAW;
                end else begin
                    md1    <= fmd_w;
                    nsf1   <= fns_w;
                    div_go <= 1'b1;         // die drei Divisionen laufen wie bei Form 0 neben D1
                    st     <= S_WY;
                end
            end
        end
        // ---------------------------------------------- D1 je Datensymbol
        S_WY: begin
            if (yfull) begin
                ix  <= 6'd0;
                cc  <= 3'd0;
                zpv <= 1'b0;
                st  <= S_Z;
            end
        end
        S_Z: begin
            // Takt cc = 0: Adresse ix am Leseport; cc = 1: H und Y von ix übernehmen. Produkte mit den
            // übernommenen Werten in den beiden folgenden Takten.
            cc <= ~cc[0] ? 3'd1 : 3'd0;
            if (cc == 3'd1) begin
                if (ix != 6'd44) begin
                    hv_r <= h_re;
                    hv_i <= h_im;
                    yv_r <= ybuf[ix][35:18];
                    yv_i <= ybuf[ix][17:0];
                    zpi  <= ix;
                    zpv  <= 1'b1;
                    ix   <= ix + 6'd1;
                    if (ix == 6'd43)
                        yclr <= 1'b1;
                end else begin
                    zpv <= 1'b0;
                    st  <= S_ZW;
                end
            end
        end
        S_ZW: begin
            if (leer && !zp_pend) begin
                ruf      <= R_TH;
                st       <= S_THQ;
                if (frm && !fb) begin       // Form 1: kein θ_s; nächstes gehörtes SE oder, nach dem letzten, E1
                    if (mhi != 3'd0) begin
                        msym <= {2'b00, mnx};
                        jc   <= z40({2'b00, mnx});
                        st   <= S_WY;
                    end else if (div_ok) begin
                        ix <= 6'd0;
                        cc <= 3'd0;
                        st <= S_FS;
                    end else begin
                        st <= S_ZW;         // die Divisionen laufen noch (nur mit fremden Aufträgen am Teiler)
                    end
                end
                if (fb) begin               // Formen 2, 3: kein θ_n; nächstes Blocksymbol (jc läuft durch) oder E1
                    if (msym != nend) begin
                        msym <= msym + 4'd1;
                        st   <= S_WY;
                    end else if (div_ok) begin
                        ix  <= 6'd0;
                        cc  <= 3'd0;
                        ald <= 1'b0;
                        st  <= S_BA;
                    end else begin
                        st <= S_ZW;
                    end
                end
            end
        end
        S_THQ: begin
            cq_x    <= {{5{zc_r[18]}}, zc_r};
            cq_y    <= {{5{zc_i[18]}}, zc_i};
            cq_mode <= 1'b0;
            st      <= S_CQ;
        end
        // ---------------------------------------------- CORDIC
        S_CQ: begin
            if (cq_ready)
                st <= S_CA;
        end
        S_CA: begin
            if (ca_valid) begin
                case (ruf)
                R_TH: begin
                    thmem[msym] <= ca_phase;
                    fe_v <= 1'b1; fe_c <= 5'd0; fe_m <= msym;
                    fe_a <= {{30{ca_phase[17]}}, ca_phase}; fe_b <= 48'd0;
                    msym <= msym + 4'd1;
                    if (msym == 4'd12) begin
                        ix  <= 6'd0;
                        cc  <= 3'd0;
                        ald <= 1'b0;
                        st  <= S_A;
                    end else begin
                        st <= S_WY;
                    end
                end
                R_A0: begin
                    a0  <= ca_phase;
                    mst <= 3'd0;
                    ix  <= 6'd0;
                    ang <= 18'sd0;
                    bsx <= 30'sd0;
                    bsy <= 30'sd0;
                    st  <= S_B;
                    if (frm) begin          // Form 1: die Phase von AS ist die Steigung a
                        a_r     <= ca_phase;
                        a_valid <= 1'b1;
                        a_out   <= ca_phase;
                        cc      <= 3'd0;
                        ald     <= 1'b0;
                        s0r     <= 24'sd0;
                        s0i     <= 24'sd0;
                        fe_v <= 1'b1; fe_c <= 5'd20; fe_m <= 4'd0;
                        fe_a <= {{30{ca_phase[17]}}, ca_phase}; fe_b <= 48'd0;
                        st      <= S_FC;
                    end
                end
                R_B: begin
                    bsx <= bsx_n;
                    bsy <= bsy_n;
                    ang <= ang - a0;
                    ix  <= ix + 6'd1;
                    if (ix == 6'd12) begin
                        mx  <= {{18{bsx_n[29]}}, bsx_n};
                        my  <= {{18{bsy_n[29]}}, bsy_n};
                        mst <= 3'd1;
                        ruf <= R_B0;
                        st  <= S_MW;
                    end else begin
                        st <= S_B;
                    end
                end
                R_B0: begin
                    b0  <= ca_phase;
                    mst <= 3'd0;
                    ix  <= 6'd0;
                    ang <= 18'sd0;
                    rv  <= 1'b0;
                    st  <= S_R;
                end
                R_PB: begin
                    pb  <= ca_phase;
                    ix  <= 6'd0;
                    st  <= S_C;
                end
                R_C: begin
                    cmem[ix[3:0]] <= {ca_xr[17:0], ca_yr[17:0]};
                    fe_v <= 1'b1; fe_c <= 5'd3; fe_m <= ix[3:0];
                    fe_a <= {{23{ca_xr[24]}}, ca_xr}; fe_b <= {{23{ca_yr[24]}}, ca_yr};
                    ix <= ix + 6'd1;
                    if (ix == 6'd12) begin
                        ix  <= 6'd0;
                        cc  <= 3'd0;
                        ald <= 1'b0;
                        s0r <= 24'sd0;
                        s0i <= 24'sd0;
                        st  <= S_ZR;
                    end else begin
                        st <= S_C;
                    end
                    if (frm) begin          // Formen 1, 2, 3 („dreh"): nächstes Blocksymbol oder weiter mit zr
                        cc <= 3'd0;
                        if (ix[3:0] == nend) begin
                            ix <= 6'd0;
                            st <= S_FZ;
                        end else begin
                            st <= S_FC;
                        end
                    end
                end
                R_PU: begin
                    fe_v <= 1'b1; fe_c <= 5'd5; fe_m <= ix[3:0];
                    fe_a <= {{30{ca_phase[17]}}, ca_phase}; fe_b <= 48'd0;
                    cq_x     <= 24'sd65536;
                    cq_y     <= 24'sd0;
                    cq_angle <= -(phi + ca_phase);
                    cq_mode  <= 1'b1;
                    ruf      <= R_DU;
                    st       <= S_CQ;
                end
                default: begin      // R_DU: d_m bei komplex = 0
                    dw_e <= 1'b1; dw_a <= ix[3:0]; dw_d <= {ca_xr[17:0], ca_yr[17:0]};
                    gw_e <= 1'b1; gw_a <= ix[3:0]; gw_d <= 18'd65536;
                    fe_v <= 1'b1; fe_c <= 5'd6; fe_m <= ix[3:0];
                    fe_a <= {{23{ca_xr[24]}}, ca_xr}; fe_b <= {{23{ca_yr[24]}}, ca_yr};
                    ix <= ix + 6'd1;
                    if (ix == 6'd12) begin
                        ix <= 6'd0;
                        cc <= 3'd0;
                        st <= S_UW;
                    end else begin
                        st <= S_PU;
                    end
                end
                endcase
            end
        end
        // ---------------------------------------------- E1: a0
        S_A: begin
            // cc = 0: zweite Produkte des geladenen Paars, dann nächstes zp laden; cc = 1: erste Produkte
            cc <= (cc == 3'd0) ? 3'd1 : 3'd0;
            if (cc == 3'd0) begin
                if (ix == 6'd13) begin
                    ruf <= R_A0;
                    st  <= S_AW;
                end else begin
                    zq_r <= zc_r;
                    zq_i <= zc_i;
                    zc_r <= zpm_q[37:19];
                    zc_i <= zpm_q[18:0];
                    am   <= ix[3:0];
                    ald  <= 1'b1;
                    ix   <= ix + 6'd1;
                end
            end
        end
        S_AW: begin
            if (mst == 3'd4)
                st <= S_MW;
        end
        S_MW: begin
            // mant24 fertig: Vektorauftrag a0 bzw. b0
            if (mst == 3'd4) begin
                cq_x    <= mx[23:0];
                cq_y    <= my[23:0];
                cq_mode <= 1'b0;
                st      <= S_CQ;
            end
        end
        // ---------------------------------------------- E1: b0 (13 Drehungen)
        S_B: begin
            cq_x     <= {{5{zpm_q[37]}}, zpm_q[37:19]};
            cq_y     <= {{5{zpm_q[18]}}, zpm_q[18:0]};
            cq_angle <= ang;
            cq_mode  <= 1'b1;
            ruf      <= R_B;
            st       <= S_CQ;
        end
        // ---------------------------------------------- E1: Rest r_m, Summen
        S_R: begin
            if (ix != 6'd13) begin
                rr  <= rr_n;
                rm  <= ix[3:0];
                rv  <= 1'b1;
                ang <= ang - a0;
                ix  <= ix + 6'd1;
                fe_v <= 1'b1; fe_c <= 5'd1; fe_m <= ix[3:0];
                fe_a <= {{30{rr_n[17]}}, rr_n}; fe_b <= 48'd0;
            end else begin
                rv <= 1'b0;
                st <= S_RW;
            end
        end
        S_RW: begin
            if (leer)
                st <= S_DA;
        end
        S_DA: st <= S_DAW;
        S_DAW: begin
            if (leer)
                st <= S_AB;
        end
        S_AB: begin
            a_r     <= a0 + da[17:0];
            b_r     <= b0 + db_n[17:0];
            a_valid <= 1'b1;
            a_out   <= a0 + da[17:0];
            ix      <= 6'd0;
            if (ger) begin
                st <= S_C;
            end else begin
                cq_x    <= {{2{zps_r[21]}}, zps_r};
                cq_y    <= {{2{zps_i[21]}}, zps_i};
                cq_mode <= 1'b0;
                ruf     <= R_PB;
                st      <= S_CQ;
            end
        end
        // ---------------------------------------------- E1: φ_m, c_m (13 Drehungen)
        S_C: begin
            phi      <= phi_n;
            cq_x     <= 24'sd65536;
            cq_y     <= 24'sd0;
            cq_angle <= -phi_n;
            cq_mode  <= 1'b1;
            ruf      <= R_C;
            fe_v <= 1'b1; fe_c <= 5'd2; fe_m <= ix[3:0];
            fe_a <= {{30{phi_n[17]}}, phi_n}; fe_b <= 48'd0;
            st       <= S_CQ;
        end
        // ---------------------------------------------- E1: zr_m = zp_m·c_m
        S_ZR: begin
            cc <= (cc == 3'd0) ? 3'd1 : 3'd0;
            if (cc == 3'd0) begin
                if (ix == 6'd13) begin
                    ald <= 1'b0;
                    st  <= S_ZRW;
                end else begin
                    zc_r <= zpm_q[37:19];
                    zc_i <= zpm_q[18:0];
                    cv_r <= cm_q[35:18];
                    cv_i <= cm_q[17:0];
                    am   <= ix[3:0];
                    ald  <= 1'b1;
                    ix   <= ix + 6'd1;
                end
            end
        end
        S_ZRW: begin
            if (leer) begin
                ix <= 6'd0;
                st <= S_S1;
            end
        end
        S_S1: begin
            ix <= ix + 6'd1;
            if (ix == 6'd12)
                st <= S_S1W;
        end
        S_S1W: begin
            if (leer && div_ok) begin
                cc <= 3'd0;
                st <= S_G;
            end
        end
        S_G: begin
            cc <= cc + 3'd1;
            if (cc == 3'd2)
                st <= S_GW;
        end
        S_GW: begin
            if (leer)
                st <= S_UI;
        end
        S_UI: begin
            ur_acc <= u0r;
            ui_acc <= u0i;
            ix     <= 6'd0;
            cc     <= 3'd0;
            st     <= kpx ? S_U : S_PU;
        end
        // ---------------------------------------------- E1: d_m, γ_m (komplex = 1)
        S_U: begin
            if (cc == 3'd0) begin
                uu_r   <= sat18_24(ur_acc);
                uu_i   <= sat18_24(ui_acc);
                ur_acc <= ur_acc + {{6{g1r[17]}}, g1r};
                ui_acc <= ui_acc + {{6{g1i[17]}}, g1i};
                cv_r   <= cm_q[35:18];
                cv_i   <= cm_q[17:0];
                fe_v <= 1'b1; fe_c <= 5'd4; fe_m <= ix[3:0];
                fe_a <= {{30{ur_acc[23]}}, sat18_24(ur_acc)}; fe_b <= {{30{ui_acc[23]}}, sat18_24(ui_acc)};
                cc <= 3'd1;
            end else if (cc == 3'd4) begin
                cc <= 3'd0;
                ix <= ix + 6'd1;
                if (ix == 6'd12) begin
                    ix <= 6'd0;
                    st <= S_UW;
                end
            end else begin
                cc <= cc + 3'd1;
            end
        end
        // ---------------------------------------------- E1: d_m (komplex = 0)
        S_PU: begin
            uu_r   <= sat18_24(ur_acc);
            uu_i   <= sat18_24(ui_acc);
            ur_acc <= ur_acc + {{6{g1r[17]}}, g1r};
            ui_acc <= ui_acc + {{6{g1i[17]}}, g1i};
            phi    <= phi_n;
            fe_v <= 1'b1; fe_c <= 5'd4; fe_m <= ix[3:0];
            fe_a <= {{30{ur_acc[23]}}, sat18_24(ur_acc)}; fe_b <= {{30{ui_acc[23]}}, sat18_24(ui_acc)};
            cq_x    <= {{6{ur_acc[23]}}, sat18_24(ur_acc)};
            cq_y    <= {{6{ui_acc[23]}}, sat18_24(ui_acc)};
            cq_mode <= 1'b0;
            ruf     <= R_PU;
            st      <= S_CQ;
        end
        S_UW: begin
            if (leer) begin
                ix <= 6'd0;
                cc <= 3'd0;
                st <= S_GG;
            end
        end
        // ---------------------------------------------- E1: Γ_m = rshr(γ_m·AQ, 16)
        S_GG: begin
            cc <= (cc == 3'd0) ? 3'd1 : 3'd0;
            if (cc == 3'd1) begin
                ix <= ix + 6'd1;
                if (ix == 6'd12)
                    st <= S_GGW;
                if (frm && (ix[3:0] == nend))   // Form 1: drei SE; Formen 2/3: N Blocksymbole
                    st <= S_GGW;
            end
        end
        S_GGW: begin
            if (leer) begin
                ix <= 6'd0;
                st <= S_BER;
                if (frm)
                    st <= S_FBER;
            end
        end
        // ---------------------------------------------- Form 1, E1 (nach dem letzten gehörten SE)
        S_FS: begin
            // Takt 0, 1: zp_0 → zq, zp_1 → zc; Takt 2, 3: 16·zp_1·conj(zp_0); Takt 4: PD·conj(zp_1) (zq = zp_1);
            // Takt 5: PD·zp_2 (zq = zp_2). Die Summe AS geht über das Ziel T_A in mant24 (wie a0 der Form 0).
            cc <= cc + 3'd1;
            case (cc)
            3'd0: begin
                zq_r <= zpg_r;
                zq_i <= zpg_i;
                ix   <= 6'd1;
            end
            3'd1: begin
                zc_r <= zpg_r;
                zc_i <= zpg_i;
                ix   <= 6'd2;
            end
            3'd3: begin
                zq_r <= zc_r;
                zq_i <= zc_i;
            end
            3'd4: begin
                zq_r <= zpg_r;
                zq_i <= zpg_i;
            end
            3'd5: begin
                ruf <= R_A0;
                st  <= S_AW;
            end
            default: ;
            endcase
        end
        S_FC: begin
            // je SE ix: φ_s und c_s. „dreh" und gehört: Produkt a·DQ_s (Operanden oben), dann Drehung; sonst ohne
            // Rechenwerk: φ_s = 0, c_s = 1 („wiener") bzw. 0 (nicht gehört) – nur der Bericht, c_s wählt cf_r/cf_i.
            if (cc == 3'd0) begin
                if (!vorw && hoert) begin
                    st <= S_FCW;
                end else begin
                    fe_v <= 1'b1; fe_c <= 5'd2; fe_m <= ix[3:0];
                    fe_a <= 48'd0; fe_b <= 48'd0;
                    cc   <= 3'd1;
                end
            end else begin
                fe_v <= 1'b1; fe_c <= 5'd3; fe_m <= ix[3:0];
                fe_a <= hoert ? 48'd65536 : 48'd0; fe_b <= 48'd0;
                cc   <= 3'd0;
                ix   <= ix + 6'd1;
                if (ix[3:0] == nend) begin
                    ix <= 6'd0;
                    st <= S_FZ;
                end
            end
        end
        S_FCW: begin
            // φ_s = wrap18(rshr(a·DQ_s, 16)) steht in dbr[17:0]; c_s = rot(65536, 0, −φ_s), Antwort unter R_C
            if (leer) begin
                phi      <= dbr[17:0];
                cq_x     <= 24'sd65536;
                cq_y     <= 24'sd0;
                cq_angle <= -dbr[17:0];
                cq_mode  <= 1'b1;
                ruf      <= R_C;
                fe_v <= 1'b1; fe_c <= 5'd2; fe_m <= ix[3:0];
                fe_a <= {{30{dbr[17]}}, dbr[17:0]}; fe_b <= 48'd0;
                st       <= S_CQ;
            end
        end
        S_FZ: begin
            // zr_s = zp_s·c_s für s = 0, 1, 2 (Ablauf wie S_ZR; nicht gehörte SE mit zp_s = c_s = 0)
            cc <= (cc == 3'd0) ? 3'd1 : 3'd0;
            if (cc == 3'd0) begin
                if (ix[3:0] == nlim) begin
                    ald <= 1'b0;
                    st  <= S_FZW;
                end else begin
                    zc_r <= zpg_r;
                    zc_i <= zpg_i;
                    cv_r <= cf_r;
                    cv_i <= cf_i;
                    am   <= ix[3:0];
                    ald  <= 1'b1;
                    ix   <= ix + 6'd1;
                end
            end
        end
        S_FZW: begin
            if (leer) begin
                ix <= 6'd0;
                st <= S_FS1;
            end
        end
        S_FS1: begin
            ix <= ix + 6'd1;
            if (ix[3:0] == nend)
                st <= S_FS1W;
        end
        S_FS1W: begin
            if (leer) begin
                cc <= 3'd0;
                st <= fb ? S_BX : S_FG;     // Formen 2/3: erst X0 bilden und sättigen (cc = 0)
            end
        end
        S_FG: begin
            // Takt 0 … 3: Gruppe X0·R0 (Ziel T_F0); Takt 4: Abstand für die Nachstufe; Takt 5: X1·R1 (Ziel T_F1)
            // (Formen 2/3: die Gruppe X0·R0 ist das eine Produkt in Takt 0; dazu der Bericht X0 nach der Sättigung)
            cc <= cc + 3'd1;
            if (fb && (cc == 3'd0)) begin
                fe_v <= 1'b1; fe_c <= 5'd21; fe_m <= 4'd0;
                fe_a <= {{23{srm[24]}}, srm[24:0]}; fe_b <= {{23{sr[24]}}, sr[24:0]};
            end
            if (cc == 3'd5)
                st <= S_FGW;
        end
        S_FGW: begin
            if (leer) begin
                ix <= 6'd0;
                cc <= 3'd0;
                st <= S_FU;
            end
        end
        S_FU: begin
            // je SE ix – Takt 0: Abstand zur vorigen Gruppe, uu ← G1; Takt 1: D6_s·G1, uu ← G0; Takt 2: G0;
            // Takt 3: vorw·65536
            cc <= cc + 3'd1;
            case (cc)
            3'd0: begin
                uu_r <= g1r;
                uu_i <= g1i;
            end
            3'd1: begin
                uu_r <= g0r;
                uu_i <= g0i;
            end
            3'd3: st <= S_FUW;
            default: ;
            endcase
        end
        S_FUW: begin
            if (leer) begin
                cc <= 3'd0;
                st <= S_FV;
            end
        end
        S_FV: begin
            // u_s, dann d_s und γ_s wie S_U (Operanden dort)
            if (cc == 3'd0) begin
                uu_r <= uf_r;
                uu_i <= uf_i;
                cv_r <= cf_r;
                cv_i <= cf_i;
                fe_v <= 1'b1; fe_c <= 5'd4; fe_m <= ix[3:0];
                fe_a <= {{30{uf_r[17]}}, uf_r}; fe_b <= {{30{uf_i[17]}}, uf_i};
                cc <= 3'd1;
            end else if (cc == 3'd4) begin
                cc <= 3'd0;
                ix <= ix + 6'd1;
                st <= (ix[3:0] == nend) ? S_UW : S_FU;
            end else begin
                cc <= cc + 3'd1;
            end
        end
        // ---------------------------------------------- Formen 2 und 3: Steigung über die Paarkette, X0
        S_BA: begin
            // cc = 0: zweite Produkte des geladenen Paars, dann nächstes zp laden; cc = 1: erste Produkte (bei am = 0
            // das Produkt PD·zp_0). Die Summe AS geht über das Ziel T_A in mant24 (wie a0 der Form 0 und AS der Form 1).
            cc <= (cc == 3'd0) ? 3'd1 : 3'd0;
            if (cc == 3'd0) begin
                if (ix[3:0] == nlim) begin
                    ruf <= R_A0;
                    st  <= S_AW;
                end else begin
                    zq_r <= zc_r;
                    zq_i <= zc_i;
                    zc_r <= zpm_q[37:19];
                    zc_i <= zpm_q[18:0];
                    am   <= ix[3:0];
                    ald  <= 1'b1;
                    ix   <= ix + 6'd1;
                end
            end
        end
        S_BX: begin
            // Takt 0: 16·S0 (beide Spuren); Takt 1: −vorw·N·PD (Spur 0) – Operanden oben
            cc <= cc + 3'd1;
            if (cc == 3'd1)
                st <= S_BXW;
        end
        S_BXW: begin
            if (leer)
                st <= S_BS;
        end
        S_BS: begin
            // X0 = sat25(…) je Komponente, zurück in srm/sr: eine eigene Registerstufe vor der Operandenauswahl des
            // Multiplizierers (S_FG liest srm[24:0] und sr[24:0]); x0_sat für den Bericht
            if (xso_r)
                srm[24:0] <= srm[31] ? 25'h1000000 : 25'h0FFFFFF;
            if (xso_i)
                sr[24:0]  <= sr[31] ? 25'h1000000 : 25'h0FFFFFF;
            x0f <= xso_r || xso_i;
            cc  <= 3'd0;
            st  <= S_FG;
        end
        // ---------------------------------------------- Form 1: Bericht der Einzelwerte (11 Takte wie S_BER), dann fertig
        S_FBER: begin
            ix   <= ix + 6'd1;
            fe_v <= 1'b1;
            fe_m <= 4'd0;
            case (ix[3:0])
            4'd0: begin fe_c <= 5'd8;  fe_a <= {24'd0, mu};                 fe_b <= {31'd0, s_m}; end
            4'd1: begin fe_c <= 5'd9;  fe_a <= {42'd0, shl};                fe_b <= 48'd0; end
            4'd2: begin fe_c <= 5'd13; fe_a <= {29'd0, pd};                 fe_b <= {43'd0, nd}; end
            4'd3: begin fe_c <= 5'd15; fe_a <= {{24{s0r[23]}}, s0r};        fe_b <= {{24{s0i[23]}}, s0i}; end
            4'd4: begin fe_c <= 5'd16; fe_a <= {{16{s1r[31]}}, s1r};        fe_b <= {{16{s1i[31]}}, s1i}; end
            4'd5: begin
                fe_c <= 5'd21; fe_a <= x0r_b; fe_b <= {{20{s0i[23]}}, s0i, 4'd0};
                if (fb) begin               // Formen 2/3: X0 ist schon in S_FG gemeldet; hier x0_sat
                    fe_c <= 5'd30; fe_a <= {47'd0, x0f}; fe_b <= 48'd0;
                end
            end
            4'd6: begin
                fe_c <= 5'd22;
                fe_a <= vorw ? {{16{s1r[31]}}, s1r} : 48'd0;
                fe_b <= vorw ? {{16{s1i[31]}}, s1i} : 48'd0;
            end
            4'd7: begin fe_c <= 5'd26; fe_a <= {24'd0, md};                 fe_b <= {24'd0, md1}; end
            4'd8: begin fe_c <= 5'd27; fe_a <= {31'd0, r13};                fe_b <= {31'd0, r182}; end
            4'd9: begin fe_c <= 5'd28; fe_a <= {{30{g0r[17]}}, g0r};        fe_b <= {{30{g0i[17]}}, g0i}; end
            default: begin
                fe_c <= 5'd29; fe_a <= {{30{g1r[17]}}, g1r}; fe_b <= {{30{g1i[17]}}, g1i};
                st   <= S_DONE;
            end
            endcase
        end
        // ---------------------------------------------- Bericht der Einzelwerte (Beobachtung), dann fertig
        S_BER: begin
            ix   <= ix + 6'd1;
            fe_v <= 1'b1;
            fe_m <= 4'd0;
            case (ix[3:0])
            4'd0: begin fe_c <= 5'd8;  fe_a <= {24'd0, mu};                 fe_b <= {31'd0, s_m}; end
            4'd1: begin fe_c <= 5'd9;  fe_a <= {42'd0, shl};                fe_b <= 48'd0; end
            4'd2: begin fe_c <= 5'd10; fe_a <= {{30{a0[17]}}, a0};          fe_b <= {{30{b0[17]}}, b0}; end
            4'd3: begin fe_c <= 5'd11; fe_a <= {{16{da[31]}}, da};          fe_b <= {{16{db_n[31]}}, db_n}; end
            4'd4: begin fe_c <= 5'd12; fe_a <= {{30{a_r[17]}}, a_r};        fe_b <= {{30{b_r[17]}}, b_r}; end
            4'd5: begin fe_c <= 5'd13; fe_a <= {29'd0, pd};                 fe_b <= {43'd0, nd}; end
            4'd6: begin fe_c <= 5'd14; fe_a <= {31'd0, r13};                fe_b <= {31'd0, r182}; end
            4'd7: begin fe_c <= 5'd15; fe_a <= {{24{s0r[23]}}, s0r};        fe_b <= {{24{s0i[23]}}, s0i}; end
            4'd8: begin fe_c <= 5'd16; fe_a <= {{16{s1r[31]}}, s1r};        fe_b <= {{16{s1i[31]}}, s1i}; end
            4'd9: begin fe_c <= 5'd17; fe_a <= {{30{g0r[17]}}, g0r};        fe_b <= {{30{g0i[17]}}, g0i}; end
            default: begin
                fe_c <= 5'd18; fe_a <= {{30{g1r[17]}}, g1r}; fe_b <= {{30{g1i[17]}}, g1i};
                st   <= S_DONE;
            end
            endcase
        end
        S_DONE: begin
            done    <= 1'b1;
            o_stufe <= stufe_r;
            o_kenn  <= kenn_r;
            o_sm    <= s_m;
            o_shl   <= shl;
            st      <= S_IDLE;
        end
        default: st <= S_IDLE;
        endcase
        // Reset nur für die Ablaufregister (am Ende: hat Vorrang)
        if (rst) begin
            st      <= S_IDLE;
            ix      <= 6'd0;
            cc      <= 3'd0;
            zpv     <= 1'b0;
            ald     <= 1'b0;
            rv      <= 1'b0;
            mst     <= 3'd0;
            dst     <= 3'd0;
            div_go  <= 1'b0;
            div_ok  <= 1'b0;
            zp_pend <= 1'b0;
            done    <= 1'b0;
            a_valid <= 1'b0;
            job_err <= 1'b0;
            frm     <= 1'b0;
            fb      <= 1'b0;
            f3      <= 1'b0;
        end
    end

    // bewusst ungenutzte Bits (Breiten aus dem Modell, Fenster der Schieber)
    wire unused_ok = &{1'b0, srm[31:25], sr[31:25], xsr[63:20], xsi[63:20], n0s[63:32], pac_nr[1:0], pac_ni[1:0]};

    // ================================================================ Beobachtung
    generate
        if (BEOB != 0) begin : g_beob
            assign by_valid  = yb_v;
            assign by_m      = yb_m;
            assign by_i      = yb_i;
            assign by_re     = yb_r;
            assign by_im     = yb_q;
            assign bk_valid  = ke_v;
            assign bk_code   = ke_c;
            assign bk_m      = ke_m;
            assign bk_i      = ke_i;
            assign bk_j      = ke_j;
            assign bk_a      = ke_a;
            assign bk_b      = ke_b;
            assign bf_valid  = fe_v;
            assign bf_code   = fe_c;
            assign bf_m      = fe_m;
            assign bf_a      = fe_a;
            assign bf_b      = fe_b;
        end else begin : g_ohne
            assign by_valid  = 1'b0;
            assign by_m      = 4'd0;
            assign by_i      = 6'd0;
            assign by_re     = 18'd0;
            assign by_im     = 18'd0;
            assign bk_valid  = 1'b0;
            assign bk_code   = 3'd0;
            assign bk_m      = 4'd0;
            assign bk_i      = 6'd0;
            assign bk_j      = 10'd0;
            assign bk_a      = 48'd0;
            assign bk_b      = 48'd0;
            assign bf_valid  = 1'b0;
            assign bf_code   = 5'd0;
            assign bf_m      = 4'd0;
            assign bf_a      = 48'd0;
            assign bf_b      = 48'd0;
            // M2 (Lint des ganzen Kerns mit BEOB = 0, ng/fpga/einbau_m2.md §4 Nr. 1): die Beobachtungsregister haben
            // hier keinen Abnehmer; die Senke ändert nichts an der Funktion, die Synthese entfernt Register und Senke.
            wire unused_beob = &{1'b0, yb_v, yb_m, yb_i, yb_r, yb_q, fe_v, fe_c, fe_m, fe_a, fe_b,
                                 ke_v, ke_c, ke_m, ke_i, ke_j, ke_a, ke_b};
        end
    endgenerate
endmodule

`default_nettype wire
