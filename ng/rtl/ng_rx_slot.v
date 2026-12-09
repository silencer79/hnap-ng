// ng_rx_slot.v - Empfänger des HNAP-NG-Datenschlitzes: Abtaststrom s16 -> Softwerte für ng_ldpc_dec
//
//   rx_i/q (smp_stb, t_abs) ─► hnap_rx_ringbuf ─► hnap_rx_load (hnap_nco) ─► hnap_fft64 ─┬─► ng_ref_est ─► ng_wiener ─┐
//                                  ▲ Rohfenster, Frequenzwort                             │   (R2–R7, K)    (R8: H, gs)  │
//        Schlitzablauf ────────────┘ 15 Ladeaufträge je Schlitz                           └─► ng_eq (D1, E1) ◄───────────┘
//        hnap_cordic (Auftraggeber: fremd > ng_ref_est > ng_eq)                                │ Zellpuffer, d_m, Γ_m
//        hnap_divu FRAC = 17 (fremd > ng_eq)                                                   ▼
//                                                        ng_softbuf (2 Bänke) ◄── ng_demap_ml (E2, E3) ─► sb_* (Decoder)
//
// Bitgenau nach ng/sim/schlitz_fest.py (Funktion empfange, Schritte E0, R1–R8, K, D1, E1–E3): die Teilmodule rechnen,
// dieses Modul enthält nur den Ablauf, die Zuteilung der gemeinsamen Rechenwerke und die Weichen. Unverändert aus
// fpga/rtl: hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco), hnap_fft64, hnap_cordic, hnap_divu.
//
// Schlitzauftrag („Schlitz beginnt bei Abtastnummer n mit Stufe s")
//   job_valid/job_ready mit job_n0[31:0] (Abtastnummer t_abs des ersten Werts der Schutzzeit des Referenzsymbols),
//   job_stufe[3:0] (0 … 14; 15: job_err einen Takt, kein Schlitz), job_kenn[KW-1:0] (Kennung, wandert mit den
//   Softwerten bis r_kenn und zu den Messwerten), Schalter job_mitteln, job_sh_max[1:0], job_gerade, job_komplex
//   (Bedeutung und Vorgaben 1, 2, 1, 1: Kopf von ng_ref_est.v und ng_eq.v) und dem Kontext ein ktx_n, ktx_dtheta,
//   ktx_e, ktx_nn, ktx_cfr, ktx_cfi – alles bei der Annahme übernommen. job_ready = 1 nur, wenn der vorige Schlitz
//   seinen Kontext ausgegeben hat (nach kout_valid); der Auftrag darf vor oder nach dem Schlitzbeginn kommen,
//   spätestens aber rund 190 Abtastwerte nach dem Ende des Referenzfensters (Ringpuffer 256).
//   Ablauf je Schlitz (Fensterende des Symbols s = 0 … 13: job_n0 + 68·s + 65, Bezugspunkt der Phase job_n0):
//     1. warten, bis das Fenster des Referenzsymbols im Ringpuffer steht (rb_t_wr − (job_n0 + 66) ≥ 0; nach rst
//        erst ab dem ersten smp_stb, weil rb_t_wr bis dahin 0 ist)
//     2. Rohfenster laden (job_fft = 0, gemischt mit ktx_dtheta) → ng_ref_est (R2, R3); res_exp = e_ref
//     3. nach dtheta_valid dasselbe Fenster mit dem Frequenzwort des Schlitzes in die FFT → ng_ref_est (R4–R7, K);
//        hg_valid startet ng_wiener (R8), dessen done den Auftrag an ng_eq (e_ref, SZ, nn, PH, Stufe, Schalter)
//     4. Datensymbole 1 … 13: je Fenster ein Ladeauftrag mit FFT, sobald das Fenster vollständig ist, ng_eq den
//        Auftrag angenommen hat und Lader und FFT frei sind; res_exp an ng_eq, FFT-Ausgang an ng_eq (D1)
//     5. ng_eq: E1 → Steigung a an ng_ref_est → Kontext aus (kout_valid, zugleich Messwerte); done → ng_demap_ml
//        (E2, E3) → ng_softbuf; neben E2 darf schon der nächste Schlitz beginnen (job_ready ab kout_valid).
// Form 1 „Steuerbereich" (Stufe C, Arbeitspaket C1.7; ng/fpga/einbau_plan_c.md §2.1 Nr. 6, ng/fpga/c1_naht.md §4;
// Rechenvorschrift ng/sim/schlitz_fest.py Kopf „Form 1"). Auftrag mit job_form = 1 und job_maske[2:0] (Bit s = SE s
//   gehört): job_n0 ist der erste Wert der Schutzzeit der Steuerreferenz SREF. job_form = 0 ist der Datenschlitz wie
//   bisher (kein Bit, kein Takt anders); Form 1 mit job_maske = 0 gibt job_err wie Stufe 15 (bis C2 auch job_form =
//   2, 3 – seit C3.8 sind das die Formen 2 und 3, unten).
//   Schritte 1 bis 3 wie oben mit dem Fenster der SREF (Ende job_n0 + 65). Statt Schritt 4 die Fenster der gehörten SE
//   in der Folge SE0, SE1, SE2: Fensterende job_n0 + 68·Lage + 65 mit der Lage −2, −1, +1 aus der Formtafel
//   schlitz_form.hex (FORM_FILE, Worte 0x11 … 0x13, Bit 7:0; Format im Kopf von ng/rtl/gen/steuer_rom.py). SE0 und SE1
//   liegen beim Laden schon im Ringpuffer (rückwirkend geladen, sobald ng_eq den Auftrag hat – SE0 zuerst, weil sein
//   Fenster das älteste ist); auf das Fenster von SE2 wird gewartet. Nicht gehörte SE werden nicht geladen. sym_r
//   zählt dabei 0 (SREF), 1 + s (SE s). Schritt 5 wie oben; ng_eq bekommt job_form, job_maske und job_vorw
//   (= ktx_n ≠ 0 bei der Annahme: Zweig „wiener", sonst „dreh").
//   Weiche der Softwerte: der Demapper rechnet auch hier alle 520 Zellen (ng_demap_ml unverändert, 1 061 Takte). Bei
//   Form 1 sieht er w_ready = 1, ng_softbuf bekommt weder w_en noch w_commit (r_valid/sb_* bleiben unberührt), und die
//   Werte der Zellen j < 120 gehen an ng_sw_rx:
//     sw_start (Puls = done von ng_eq eines Form-1-Auftrags ohne Fensterfehler, also nach mess_valid desselben
//       Auftrags) mit sw_kenn (Kennung des Auftrags) und sw_maske (seine job_maske); beide gelten im Takt von sw_start
//       (sw_kenn steht bis zum nächsten done von ng_eq, sw_maske bis ng_eq den nächsten Auftrag annimmt)
//     sw_w_en/sw_w_addr[12:0]/sw_w_data[5:0] = w_en/w_addr/w_data des Demappers für j = w_addr[9:0] < 120 (240 Werte,
//       einer je Takt: Zelle j aufsteigend, je Zelle Bit i = 0, dann 1; Adresse {i[2:0], j[9:0]}, Wert s6)
//     sw_ende (Puls im Takt nach dem Wert {3'd1, 10'd119})
//   Bei mess_fehl ≠ 0 (Fensterfehler oder Rückstau) gibt es weder sw_start noch Softwerte noch sw_ende.
//   Rückstau bei Form 1: Das Fenster des ersten gehörten SE ist schon alt, wenn ng_eq den Auftrag bekommt (SE0: 136
//   Abtastwerte + Rechenzeit bis H). Die Grenze ist deshalb STAU_F1 = 184 Abtastwerte (statt STAU): bis dahin kann der
//   Lader das Fenster noch vollständig lesen (Reserve des Ringpuffers 192, 8 Abtastwerte für einen fremden
//   Laderauftrag davor). ENTSCHEIDUNG, über die Naht hinaus.
//   ENTSCHEIDUNG: Zahl und Reihenfolge der Blocksymbole folgen aus den drei Maskenbits (Tafelwort 0x10, die Zahl, wird
//   nicht gelesen), die Lagen aus der Tafel. Fehlt die Tafel, sind alle Lagen 0 (die Fenster der SE liegen dann auf
//   der SREF: falsche Softwerte, aber kein Stillstand).
// Formen 2 „Systemblock" und 3 „Anfrage" (Meilenstein C3, Arbeitspaket C3.8; ng/fpga/c3_naht.md §4.2, §4.3;
// Rechenvorschrift ng/sim/schlitz_fest.py Kopf „Formen 2 und 3"). Auftrag mit job_form = 2 (N = 9 Blocksymbole)
//   oder 3 (N = 4): job_n0 ist der erste Wert der Schutzzeit des Referenzsymbols; job_maske wirkt nicht; Stufe 15
//   bleibt job_err. Der Ablauf ist der des Datenschlitzes (Schritte 1 bis 3 und 5), in Schritt 4 nur N Fenster:
//   Blocksymbol n = 0 … N − 1 mit dem Fensterende job_n0 + 68·Lage + 65, Lage aus der Formtafel (Worte 0x21 + n bzw.
//   0x31 + n, Bit 7:0 = n + 1), geladen in aufsteigender Folge, sobald das Fenster vollständig ist. sym_r zählt
//   0 (Referenz), 1 + n. ng_eq bekommt job_form = 2 bzw. 3 und job_vorw (= ktx_n ≠ 0 bei der Annahme; das Vorwissen
//   „Ablage 0" der BS legt ng_rx_chain als ktx_n = 1, ktx_dtheta = 0, ktx_cfr = ktx_cfi = 0 an, Naht §4.1 – hier
//   gibt es dafür keinen eigenen Eingang). Rückstaugrenze wie Form 0 (STAU).
//   Softwerte wie bei Form 1 an ng_sw_rx statt in ng_softbuf: sw_start (Puls = done von ng_eq), dann die Werte der
//   Zellen j < 40·N über sw_w_en/sw_w_addr = {i[2:0], j[9:0]}/sw_w_data – 720 (Form 2) bzw. 320 (Form 3) Werte, je
//   Takt einer, Zelle aufsteigend, je Zelle i = 0, dann 1 –, sw_ende im Takt nach dem Wert {3'd1, 40·N − 1}; bei
//   mess_fehl ≠ 0 nichts davon. sw_maske trägt job_maske des Auftrags und ist bei den Formen 2/3 ohne Bedeutung;
//   welche Form der Strom hat, weiß der Auftraggeber (ng_rx_ctl gibt es als sr_form an ng_sw_rx).
//   Messwerte und Kontext aus (mess_*, kout_*) wie bei jedem Auftrag. Der Demapper rechnet auch hier 520 Zellen
//   (1 061 Takte ab done von ng_eq), so lange nimmt ng_eq keinen Auftrag an.
//   ENTSCHEIDUNGEN C3.8: (a) Die Zahl N der Blocksymbole ist fest je Form (9, 4) und wird nicht aus der Tafel (Worte
//   0x20, 0x30) gelesen – ng_eq rechnet mit denselben festen Zahlen, und mit fehlender Tafel bliebe sonst der
//   Ablauf stehen; gelesen werden nur die Lagen (fehlt die Tafel, liegen alle Fenster auf der Referenz: falsche
//   Softwerte, kein Stillstand). Die Pilotzeile (Bit 11:8 der Tafelworte) ist n und wird nicht gelesen. (b) Der
//   Softwertstrom wird über die letzte Zelle 40·N − 1 der Form begrenzt (Register dm_zl_r: 119, 359, 159).
//   Takte je Auftrag (GERECHNET aus den gemessenen Takten der Formen 0 und 1 oben und dem gezählten E1 in ng_eq.v,
//   nicht gemessen – Messung in ng/tb/rx_slot, Arbeitspaket C3.12; ohne fremde Auftraggeber. T0 = Fenster der
//   Referenz vollständig, TSn = Fenster des Blocksymbols n = T0 + 68·(n + 1) Abtastwerte, TSL = das letzte):
//     Referenz        wie Form 0: H fertig T0 + 2 955 … 2 990 (ohne Mittelung), Auftrag an ng_eq einen Takt später
//     Blocksymbol n   Ladeauftrag 4 Takte nach TSn, letzter FFT-Wert TSn + 941, zp_n TSn + 1 035 (kein θ_n)
//     Schluss         Steigung a TSL + rund 1 100 … 1 125, Kontext aus und Messwerte 9 Takte später; ng_eq fertig
//                     (sw_start) Form 2 rund TSL + 1 420 … 1 440 („wiener") bzw. 1 760 … 1 780 („dreh"), Form 3 rund
//                     TSL + 1 280 … 1 300 bzw. 1 430 … 1 450; erster Softwert 21 Takte nach sw_start, sw_ende
//                     21 + 80·N Takte nach sw_start (Form 2: 741, Form 3: 341), also Form 2 spätestens rund
//                     TSL + 2 520, Form 3 TSL + 1 790; Demapper frei 1 061 Takte nach sw_start
//   Gegen die Naht §11: Y3 (Blocksymbol verarbeitet vor dem nächsten Fenster) 1 035 gegen 8 704 Takte im Raster 128;
//   Y4 rechnet bis sw_ende 1 073 + 600 + 21 + 720 = 2 414 Takte nach dem Fenster von DL-SF0/58, hier rund 2 520
//   („dreh") bzw. 2 180 („wiener"), Frist dahinter über 55 000 Takte; Y6 rechnet 1 073 + 330 + 21 + 320 = 1 744,
//   hier rund 1 790 („dreh") bzw. 1 640 („wiener"), Frist rund 22 Symbole.
//   Ressourcen dieses Moduls (Schätzung mit Rechenweg, keine Synthese): rund +45 LUT (13 Lagen der Tafel und
//   Auswahl der Lage ≈ 12, Zweig im Ablauf und Vergleich sym_r = N ≈ 8, Vergleich der Softwertadresse mit einem
//   Register statt mit 120 ≈ 12, Form an ng_eq, Merker ≈ 13) und +16 FF (fb_r, f3_r, eq_fb_r, eq_f3_r, dm_zl_r 10,
//   Rest); dazu ng_eq (dort).
// Kontext (der Speicher liegt außerhalb)
//   ein:  ktx_* bei der Annahme; der gemittelte Kanal hg wird über kin_rd/kin_addr[4:0] gelesen (kin_hg = {Re s18,
//         Im s18} genau einen Takt nach kin_rd; nur bei job_mitteln = 1 und ktx_n > 0, Adressen 0 … 21 aufsteigend).
//   aus:  kout_we/kout_addr/kout_hg schreibt hg' (22 Worte {Re s18, Im s18}, +2^17 auf 2^17 − 1 gesättigt, siehe
//         ng_ref_est.v; nach allen kin-Zugriffen dieses Schlitzes, also auch in
//         denselben Speicher); kout_valid (Puls) mit kout_n, kout_dtheta, kout_e, kout_nn, kout_cfr, kout_cfi.
//   slot_kenn = Kennung des Schlitzes, dem die Kontextzugriffe gerade gehören (von der Annahme bis kout_valid;
//   slot_akt = 1 in dieser Zeit) – damit kann ein Speicher mit mehreren Verbindungen die Bank wählen.
//   Bei einem gestörten Schlitz (mess_fehl ≠ 0) ist kout_n = 0 (kein Vorwissen mehr) und kout_dtheta = ktx_dtheta des
//   Auftrags; hg' im Speicher ist dann ohne Bedeutung.
//   C4 (c4_naht.md §3.3, §4.1): ktx_m (u4, Zähler des Kanalmittels; Ruhewert = ktx_n), ktx_tau (s9) und
//   job_tau_sprung (u4, Zeitlagewächter in 1/8 Abtastwert, 0 = aus) gehen bei der Annahme an ng_ref_est; kout_m,
//   kout_tau gelten mit kout_valid, bei einem gestörten Schlitz ist kout_m = 0 wie kout_n. Mit ktx_m = ktx_n und
//   job_tau_sprung = 0 ist jedes Ergebnis wie bis C3.
// Form „nur Referenz" (C4.7, Sondierung; c4_naht.md §4.2, §17 B21): Auftrag mit job_nref = 1 (job_form = 0, job_stufe
//   = 0, job_mitteln = 0; den Kontext legt der Auftraggeber „ohne" an: ktx_n = 0, ktx_dtheta = 0). Schritte 1 bis 3
//   (Rohfenster, Frequenzwort, FFT des Referenzsymbols, R4–R7), dann kein Auftrag an ng_wiener (hg_valid startet ihn
//   nicht), kein Auftrag an ng_eq, keine Datensymbole, keine Softwerte, kein sw_start; ng_ref_est bekommt im Takt
//   von hg_valid a = 0 (nicht über den Abbruchweg S_ABW, der auf done von ng_wiener wartet). Kontext aus und
//   Messwerte 8 Takte nach hg_valid (gemessen in ng/tb/rx_slot, Läufe nref_*: hg_valid 1 759 … 1 771, Kontext aus
//   1 767 … 1 779 Takte nach dem vollständigen Fenster ohne fremde Auftraggeber; Naht §4.2: rund 1 790); mess_a = 0, mess_fehl[0] wie
//   sonst, kein Rückstau. job_nref = 0: kein Bit, kein Takt anders.
// Messwerte je Schlitz (gültig im Takt von kout_valid = mess_valid, Kennung mess_kenn, Stufe mess_stufe)
//   mess_tau8   s9   Zeitlage in 1/8 Abtastwert (positiv = Signal später als das Fenster annimmt)
//   mess_dtheta s32  Frequenzwort des Schlitzes (2^32 = 2π je Abtastwert; Ablage = dtheta·256 000 Hz / 2^32)
//   mess_a      s18  Steigung a der Phasengeraden (2^18 = 2π je Symbol): Restablage, schon in kout_dtheta verrechnet
//   mess_pg, mess_pu u40  Σ|Y0|² über die 22 geraden (Signal + Rauschen) bzw. ungeraden Träger (Rauschen) des
//               Referenzsymbols, Einheit Y² bei Blockexponent mess_eref
//   mess_ph, mess_nn u40  nach dem Kontextfilter: PH = Σ|hg|², nn = gemittelte Rauschsumme (Rauschleistung n0 = nn/22)
//   mess_snr_s, mess_snr_n u16, mess_snr_e u5: (PH, nn) >> mess_snr_e mit mess_snr_e = max(0, bl(PH ODER nn) − 16);
//               Signal-Rausch-Abstand = snr_s/snr_n·256/VT[sh_max][n] − 1/2 (ohne Mittelung: snr_s/snr_n − 1/2)
//   mess_pus    u40  C4: zweite Rauschsumme 11/8·Σ|Y0|² über die 16 ungeraden Träger mit |k| ≥ 7 (Skala von PU)
//   mess_sprung      C4: der Zeitlagewächter hat ausgelöst (Kanalmittel neu begonnen)
//   mess_wahl (Matrix 0 … 3 = 0/8/16/24 dB), mess_sh (Gewicht 2^−sh), mess_verloren (Grobaufsicht), mess_eref
//   mess_fehl[0] = 1: ein Fenster des Schlitzes war beim Laden nicht mehr (oder noch nicht) vollständig im Ringpuffer
//               (res_ok = 0 von hnap_rx_load); der Schlitz läuft zu Ende, seine Softwerte werden verworfen
//   mess_fehl[1] = 1: Rückstau – der Auftrag an ng_eq stand an, wurde aber nicht angenommen (Demapper wartet auf
//               eine freie Bank des Softwertpuffers), bis das Fenster des ersten Datensymbols STAU Abtastwerte alt
//               war; die Datensymbole werden nicht geladen, ng_eq bekommt keinen Auftrag, es gibt keine Softwerte
// Softwerte an den Decoder (Leseseite von ng_softbuf, unmittelbar an ng_ldpc_dec #(SB_OFFEN = 8))
//   r_valid mit r_stufe, r_kenn (älteste volle Bank); sb_re/sb_idx[12:0] → sb_valid/sb_data[5:0] genau 3 Takte später;
//   r_frei (Puls) gibt die Bank zurück. Pufferadresse {i[2:0], j[9:0]}, Leseseite mit mitlaufenden Zählern.
// Fremde Auftraggeber (für den späteren Zusammenbau mit dem Bestand, Vorbild fpga/rtl/hnap_rx_chain.v; fester Vorrang
// vor den eigenen Aufträgen, je Rechenwerk ein Auftrag zur Zeit; unbenutzt: *_valid = 0, *_ready beliebig)
//   Lader    x_ld_valid/x_ld_ready mit x_ld_end, x_ld_fft, x_ld_norm, x_ld_mix_en, x_ld_from_en, x_ld_mix_from,
//            x_ld_nref, x_ld_theta, x_ld_dtheta (= job_* von hnap_rx_load); die Anforderung muss mit unveränderten
//            Feldern stehen bleiben, bis x_ld_ready kommt (frühestens im zweiten Takt: der Auftraggeber wird einen Takt
//            vorher gewählt, wie beim CORDIC). Ab der Annahme gehören Lader und FFT dem
//            Auftraggeber bis fft_done (x_ld_fft = 1) bzw. bis done des Laders; nur er sieht x_ld_done, x_fft_done,
//            x_raw_valid, x_fft_valid. Gemeinsame Datenleitungen: lo_idx/lo_re/lo_im, fft_idx/fft_re/fft_im,
//            ld_res_energy/ld_res_exp/ld_res_ok/ld_res_theta_next, rb_t_wr.
//   CORDIC   x_cq_valid/x_cq_ready mit x_cq_mode, x_cq_x, x_cq_y, x_cq_angle, x_cq_tag (Kennung ≠ 3 und ≠ 4);
//            x_ca_valid/x_ca_ready mit cor_out_* (alle Ausgänge von hnap_cordic). Eigene Kennungen: 3 ng_ref_est,
//            4 ng_eq (ng/fpga/einbau_plan.md §1.4). Die Anforderung muss mit unveränderten Operanden stehen bleiben,
//            bis x_cq_ready kommt (frühestens im zweiten Takt: der Auftraggeber wird einen Takt vorher gewählt).
//   Teiler   x_dq_valid/x_dq_ready mit x_dq_n, x_dq_d, x_dq_tag (≠ 4); x_da_valid/x_da_ready mit div_out_*.
// Status
//   busy = 1, solange ein Schlitz im Ablauf, in ng_wiener, ng_eq oder im Demapper ist.
//   err_vec (bleiben bis rst, dürfen im Betrieb nie 1 werden): 0 ng_ref_est.err_raw (gemerkt), 1 ng_eq.err_fft,
//   2 ng_eq.err_ns, 3 ng_softbuf.err_w, 4 ng_softbuf.err_r, 5 Überlauf der FFT in einem eigenen Auftrag,
//   6 job_err von ng_eq oder ng_demap_ml, oder ng_ref_est war bei der Annahme eines Schlitzauftrags nicht frei.
//   BEOB = 1 schaltet die Beobachtungsausgänge der Teilmodule ein (Prüfstand, über Hierarchienamen u_ref, u_wien,
//   u_eq, u_dm gelesen); BEOB = 0 für die Synthese.
//
// Takte bei 100 MHz (gemessen in ng/tb/rx_slot über 105 Schlitze, gleich mit 128 und mit 390/391 Takten je Abtastwert;
// ergebnis.txt „Zeiten", Stand 2026-11-27 mit Antwortregister am CORDIC, registrierter Laderwahl und den Registerstufen
// in ng_eq/ng_wiener. T0 = Takt, in dem das Fenster des Referenzsymbols vollständig im Ringpuffer steht, TS dasselbe
// für ein Datensymbol, TS13 für das letzte):
//   Referenzsymbol  Ladeauftrag Rohfenster 4 Takte nach T0, dtheta_valid 493 … 504, letzter FFT-Wert 1 433 … 1 444,
//                   hg_valid 1 742 … 1 777 (ohne Mittelung) bzw. bis 2 100 (mit), H fertig (ng_wiener done)
//                   2 955 … 3 313, Auftrag an ng_eq einen Takt später (dazu 46 Takte für gs)
//   Datensymbol     Ladeauftrag 4 Takte nach TS, letzter FFT-Wert 941, θ_m (Ende von D1) 1 073
//   Schlitzende     Steigung a 1 594 … 1 606 Takte nach TS13, Kontext aus und Messwerte 1 602 … 1 614, E1 fertig
//                   2 180 … 2 214 (komplex = 0: bis 2 880), Softwerte im Puffer (w_commit) 3 241 … 7 061 je nach Qm
// Zeitverträge des Papierentwurfs (ng/fpga/schlitz_architektur.md §2), Reserve bei 128 Takten je Abtastwert (CPS_MIN,
// Symbol 8 704 Takte) bzw. bei 390/391:
//   H und der Auftrag an ng_eq vor dem Fenster des ersten Datensymbols: 3 360 gegen 8 704, Reserve 5 344 (23 194)
//   Datensymbol verarbeitet vor dem Fenster des nächsten: 1 073 gegen 8 704, Reserve 7 631 (25 481)
//   E1 + E2 fertig vor 2 Symbolen nach TS13 (auch bei Schlitzen unmittelbar hintereinander): 7 061 gegen 17 408,
//   Reserve 10 347 (46 047); kein Fenster beim Laden älter als 3 Abtastwerte (Reserve des Ringpuffers 192)
//   Mit fremden Auftraggebern an Lader, CORDIC und Teiler (Prüflauf haupt_128_stoer) bleiben 3 521 bzw. 5 875 Takte.
// Form 1, Takte je Schritt (GERECHNET aus den gemessenen Takten oben und dem gezählten E1 der Form 1 in ng_eq.v, nicht
// gemessen – Messung in ng/tb/rx_slot, Arbeitspaket C1.9; ohne fremde Auftraggeber. T0 = Fenster der SREF vollständig,
// TS2 = Fenster von SE2 vollständig = T0 + 68 Abtastwerte = T0 + 8 704 Takte im Raster 128, + 26 562 im Betrieb):
//   SREF            wie das Referenzsymbol oben: H fertig T0 + 2 955 … 2 990 (ohne Mittelung, so in C1) bzw. bis 3 313
//   SE0 (Lage −2)   Ladeauftrag 4 Takte nach H (ng_eq hat den Auftrag), letzter FFT-Wert T0 + 3 896 … 4 254, zp_0 94
//                   später. Alter des Fensters beim Ladeauftrag: 136 + (2 959 … 3 317)/128 = 159 … 161 Abtastwerte im
//                   Raster 128, 136 + 7 … 8 = 143 … 144 im Betrieb (Plan §1.3 Nr. 2: 162 bzw. 145; Grenze 192,
//                   Reserve 31 bzw. 48 Abtastwerte)
//   SE1 (Lage −1)   Ladeauftrag rund 6 Takte nach dem letzten FFT-Wert von SE0, letzter FFT-Wert T0 + 4 840 … 5 198,
//                   zp_1 bis T0 + 5 292; Alter des Fensters beim Ladeauftrag höchstens 68 + 33 = 101 Abtastwerte (Raster
//                   128). SE0 und SE1 sind 3 412 Takte vor TS2 fertig (Raster 128).
//   SE2 (Lage +1)   Ladeauftrag 4 Takte nach TS2, letzter FFT-Wert TS2 + 941, zp_2 TS2 + 1 035
//   Schluss         Steigung a rund TS2 + 1 105, Kontext aus und Messwerte 9 Takte später; ng_eq fertig (sw_start)
//                   TS2 + 1 235 („wiener") bzw. TS2 + 1 365 („dreh"); erster Softwert 21 Takte nach sw_start, sw_ende
//                   261 Takte nach sw_start (240 Werte + 21 wie w_commit bei Qm 2), also TS2 + 1 496 bzw. TS2 + 1 626
//   Klasse KU (Maske 011, ohne SE2): E1 gleich nach zp_1, sw_ende bis T0 + 5 292 + 330 + 261 = T0 + 5 883.
// Gegen Plan §1.3 Nr. 1: dort stehen für „SE2 laden und entzerren + E1 + Demapper" 1 073 + 1 066 + 250 = 2 389 Takte,
//   hier sind es höchstens 1 626 (763 weniger; der Demapper allein braucht 261 statt 250). Hält ng_sw_rx die dort
//   angesetzten 5 × (240 + 1 138) = 6 890 Takte, sind die Steuerworte 8 516 Takte nach TS2 fertig (Plan: 9 279), und
//   die Reserven des Plans (4 769 Takte im Raster 128, 23 202 im Betrieb) wachsen um diese 763 Takte. TS2 liegt 2
//   Abtastwerte vor dem Ende von DL 3 (Fenster um 2 in die Schutzzeit vorgezogen).
//   Der Demapper läuft nach sw_ende noch rund 800 Takte über die Zellen 120 … 519 (dm_busy); so lange nimmt ng_eq
//   keinen Auftrag an. Der Auftrag an ng_eq für D0 kommt frühestens 2 955 Takte nach dem Referenzfenster DL 4.
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context mit allen Teilmodulen, BEOB = 0, nach Verdrahtung bei
//   10 ns; ng/tb/schlitz_synth/ergebnis.txt, Stand 2026-11-27 nach den Zeitkorrekturen): 9 485 LUT (610 als LUT-RAM),
//   6 940 FF, 6 RAMB36 + 2 RAMB18, 17 DSP48E1; davon die neuen ng_-Module samt Hülle 7 649 LUT, 5 763 FF, 5 RAMB36,
//   12 DSP; dieses Modul selbst (Ablauf, Zuteilung, Weichen, Mantissen, Antwortregister) 222 LUT und 416 FF.
//   Zeitreserve: Wege mit Ziel in den neuen Modulen ab +1,550 ns (ng_ref_est), Hülle +3,251 ns; Wege aus neuen
//   Zellen an die Ausgänge ab +1,373 ns (OOC-Annahme 2 ns); WNS gesamt +0,899 ns im unveränderten hnap_rx_load
//   (Zustand → Adresse des NCO-ROM in hnap_nco, 6 Logikstufen), daran ändert dieses Modul nichts.
//   Zeitkorrekturen 2026-11-27 (vorher +0,747 ns): Antwortregister am CORDIC (oben), registrierte Wahl des
//   Laderauftraggebers, Pilotsumme und Operandenregister in ng_eq, Betrag/ODER für nh in ng_wiener, Steuerregister für
//   mh/mn und Datenregister ohne Reset in ng_ref_est und ng_wiener.
// Form 1, Ressourcen dieses Moduls (Schätzung mit Rechenweg, keine Synthese): rund +110 LUT (Addierer job_n0 +
//   68·Lage + 65 mit Auswahl am Fensterregister ≈ 56, Lage aus der Tafel ≈ 9, Auswahl am Subtrahierer des Fensteralters
//   ≈ 16, nächstes SE, zweite Rückstaugrenze, Weiche und Softwertstrom ≈ 30) und +12 FF; dazu ng_eq (dort).
`timescale 1ns/1ps
`default_nettype none

module ng_rx_slot #(
    parameter SIN_FILE = "sin1024.hex",         // fpga/rtl/rom (hnap_nco)
    parameter TW_FILE  = "twiddle64.hex",       // fpga/rtl/rom (hnap_fft64, TWF = 16)
    parameter REF_FILE = "schlitz_ref.hex",     // ng/rtl/rom
    parameter VT_FILE  = "schlitz_vt.hex",
    parameter V_FILE   = "schlitz_v.hex",
    parameter W64_FILE = "schlitz_w64.hex",
    parameter PIL_FILE = "schlitz_pilot.hex",
    parameter AB2_FILE = "schlitz_ab2.hex",
    parameter AB4_FILE = "schlitz_ab4.hex",
    parameter AB6_FILE = "schlitz_ab6.hex",
    parameter AB8_FILE = "schlitz_ab8.hex",
    parameter FORM_FILE = "schlitz_form.hex",   // ng/rtl/rom: Formtafel (Lage der Blocksymbole), Konstanten Formen 1–3
    parameter KW       = 8,                     // Breite der Schlitzkennung
    parameter STAU     = 128,                   // Rückstaugrenze in Abtastwerten (< 192 − Ladezeit)
    parameter STAU_F1  = 184,                   // dasselbe für Form 1 (Fenster des ersten gehörten SE, ≤ 192 − 8)
    parameter BEOB     = 0
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // ---- Abtaststrom (wie hnap_rx_chain: smp_stb = tb_stb, t_abs = untere 32 bit der Abtastnummer) -------
    input  wire               smp_stb,
    input  wire [31:0]        t_abs,
    input  wire signed [15:0] rx_i,
    input  wire signed [15:0] rx_q,
    // ---- Schlitzauftrag ---------------------------------------------------------------------------------
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [31:0]        job_n0,
    input  wire [3:0]         job_stufe,
    input  wire [KW-1:0]      job_kenn,
    input  wire               job_mitteln,
    input  wire [1:0]         job_sh_max,
    input  wire               job_gerade,
    input  wire               job_komplex,
    input  wire [1:0]         job_form,         // 0 Datenschlitz, 1 Steuerbereich, 2 Systemblock, 3 Anfrage
    input  wire [2:0]         job_maske,        // Form 1: Bit s = SE s gehört (0: job_err); Formen 2, 3: ohne Wirkung
    input  wire               job_nref,         // C4: Form „nur Referenz" (Sondierung; mit job_form = 0)
    output reg                job_err,
    // ---- Kontext ein ------------------------------------------------------------------------------------
    input  wire [3:0]         ktx_n,
    input  wire [31:0]        ktx_dtheta,
    input  wire [3:0]         ktx_e,
    input  wire [39:0]        ktx_nn,
    input  wire signed [23:0] ktx_cfr,
    input  wire signed [23:0] ktx_cfi,
    input  wire [3:0]         ktx_m,            // C4: Zähler des Kanalmittels (Ruhewert = ktx_n)
    input  wire signed [8:0]  ktx_tau,          // C4: Zeitlage des letzten Schlitzes
    input  wire [3:0]         job_tau_sprung,   // C4: Zeitlagewächter, 1/8 Abtastwert (0 = aus)
    output wire               kin_rd,
    output wire [4:0]         kin_addr,
    input  wire [35:0]        kin_hg,
    // ---- Kontext aus ------------------------------------------------------------------------------------
    output wire               kout_we,
    output wire [4:0]         kout_addr,
    output wire [35:0]        kout_hg,
    output wire               kout_valid,
    output wire [3:0]         kout_n,
    output wire [31:0]        kout_dtheta,
    output wire [3:0]         kout_e,
    output wire [39:0]        kout_nn,
    output wire signed [23:0] kout_cfr,
    output wire signed [23:0] kout_cfi,
    output wire [3:0]         kout_m,           // C4
    output wire signed [8:0]  kout_tau,         // C4
    output wire               slot_akt,
    output wire [KW-1:0]      slot_kenn,
    // ---- Messwerte je Schlitz (gültig mit mess_valid = kout_valid) ---------------------------------------
    output wire               mess_valid,
    output wire [KW-1:0]      mess_kenn,
    output wire [3:0]         mess_stufe,
    output wire signed [8:0]  mess_tau8,
    output wire [31:0]        mess_dtheta,
    output wire signed [17:0] mess_a,
    output wire [39:0]        mess_pg,
    output wire [39:0]        mess_pu,
    output wire [39:0]        mess_ph,
    output wire [39:0]        mess_nn,
    output wire [15:0]        mess_snr_s,
    output wire [15:0]        mess_snr_n,
    output wire [4:0]         mess_snr_e,
    output wire [1:0]         mess_wahl,
    output wire [1:0]         mess_sh,
    output wire               mess_verloren,
    output wire [3:0]         mess_eref,
    output wire [1:0]         mess_fehl,
    output wire [39:0]        mess_pus,         // C4
    output wire               mess_sprung,      // C4 (gilt mit kout_valid)
    // ---- Softwerte an den Decoder (Leseseite von ng_softbuf) ----------------------------------------------
    output wire               r_valid,
    output wire [3:0]         r_stufe,
    output wire [KW-1:0]      r_kenn,
    input  wire               sb_re,
    input  wire [12:0]        sb_idx,
    output wire               sb_valid,
    output wire [5:0]         sb_data,
    input  wire               r_frei,
    // ---- Softwerte des Steuerbereichs (Form 1), des Systemblocks (2) und der Anfrage (3) an ng_sw_rx ------
    output wire               sw_start,
    output wire [KW-1:0]      sw_kenn,
    output wire [2:0]         sw_maske,
    output wire               sw_w_en,
    output wire [12:0]        sw_w_addr,
    output wire [5:0]         sw_w_data,
    output reg                sw_ende,
    // ---- fremder Auftraggeber am Lader (Vorrang) ----------------------------------------------------------
    input  wire               x_ld_valid,
    output wire               x_ld_ready,
    input  wire [31:0]        x_ld_end,
    input  wire               x_ld_fft,
    input  wire               x_ld_norm,
    input  wire               x_ld_mix_en,
    input  wire               x_ld_from_en,
    input  wire [31:0]        x_ld_mix_from,
    input  wire [31:0]        x_ld_nref,
    input  wire [31:0]        x_ld_theta,
    input  wire [31:0]        x_ld_dtheta,
    output wire               x_ld_done,
    output wire               x_fft_done,
    output wire               x_raw_valid,
    output wire               x_fft_valid,
    output wire [5:0]         lo_idx,
    output wire signed [23:0] lo_re,
    output wire signed [23:0] lo_im,
    output wire [5:0]         fft_idx,
    output wire signed [23:0] fft_re,
    output wire signed [23:0] fft_im,
    output wire [37:0]        ld_res_energy,
    output wire [3:0]         ld_res_exp,
    output wire               ld_res_ok,
    output wire [31:0]        ld_res_theta_next,
    output wire [31:0]        rb_t_wr,
    // ---- fremder Auftraggeber am CORDIC (Vorrang) ---------------------------------------------------------
    input  wire               x_cq_valid,
    output wire               x_cq_ready,
    input  wire               x_cq_mode,
    input  wire signed [23:0] x_cq_x,
    input  wire signed [23:0] x_cq_y,
    input  wire signed [17:0] x_cq_angle,
    input  wire [3:0]         x_cq_tag,
    output wire               x_ca_valid,
    input  wire               x_ca_ready,
    output wire               cor_out_mode,
    output wire [3:0]         cor_out_tag,
    output wire signed [17:0] cor_out_phase,
    output wire [24:0]        cor_out_mag,
    output wire [27:0]        cor_out_mag_m,
    output wire [4:0]         cor_out_exp,
    output wire               cor_out_zero,
    output wire signed [24:0] cor_out_xr,
    output wire signed [24:0] cor_out_yr,
    // ---- fremder Auftraggeber am Teiler (Vorrang) ---------------------------------------------------------
    input  wire               x_dq_valid,
    output wire               x_dq_ready,
    input  wire [23:0]        x_dq_n,
    input  wire [23:0]        x_dq_d,
    input  wire [3:0]         x_dq_tag,
    output wire               x_da_valid,
    input  wire               x_da_ready,
    output wire [23:0]        div_out_q,
    output wire [23:0]        div_out_r,
    output wire               div_out_ovf,
    output wire               div_out_dbz,
    output wire [3:0]         div_out_tag,
    // ---- Status -------------------------------------------------------------------------------------------
    output wire               busy,
    output wire [6:0]         err_vec
);
    localparam TAGW = 4;
    localparam [TAGW-1:0] T_REF = 4'd3, T_EQ = 4'd4;                 // ng/fpga/einbau_plan.md §1.4
    localparam [3:0] S_IDLE = 4'd0,     // kein Schlitz im Ablauf
                     S_W0   = 4'd1,     // warten auf das Fenster des Referenzsymbols
                     S_RAWJ = 4'd2,     // Ladeauftrag Rohfenster steht an
                     S_RAWW = 4'd3,     // Rohfenster läuft (bis done des Laders)
                     S_DTHW = 4'd4,     // warten auf das Frequenzwort
                     S_F0J  = 4'd5,     // Ladeauftrag Referenzsymbol mit FFT steht an
                     S_F0W  = 4'd6,     // Referenzsymbol läuft (bis fft_done)
                     S_SYW  = 4'd7,     // warten auf das Fenster des Datensymbols und auf ng_eq
                     S_SYJ  = 4'd8,     // Ladeauftrag Datensymbol steht an
                     S_SYD  = 4'd9,     // Datensymbol läuft (bis fft_done)
                     S_ABW  = 4'd10,    // Abbruch: warten auf ng_wiener, dann a = 0 an ng_ref_est
                     S_ENDE = 4'd11;    // warten auf den Kontext aus
    localparam [3:0] SYM_LETZT = 4'd13;

    // ================================================================== Ringpuffer
    wire [7:0]         rb_addr;
    wire signed [15:0] rb_i, rb_q;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(smp_stb), .t_abs(t_abs), .in_i(rx_i), .in_q(rx_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    // ================================================================== Ablaufregister
    reg  [3:0]         st;
    reg  [3:0]         sym_r;               // Symbol des laufenden bzw. nächsten Ladeauftrags (0 … 13)
    reg  [31:0]        n0_r;                // Schlitzbeginn (Bezugspunkt der Phase)
    reg  [31:0]        wlast_r;             // Fensterende n0 + 68·sym + 65
    reg  [31:0]        wend_r;              // Fensterende + 1 (Form 0; bei Form 1 gilt nur wlast_r)
    reg  [31:0]        wd_r;                // rb_t_wr − (Fensterende + 1) (≥ 0: Fenster vollständig; Wert = Alter in Abtastwerten)
    reg  [1:0]         wset_r;              // Einschwingen von wd_r nach einem neuen Fenster
    reg  [3:0]         stufe_r;
    reg  [KW-1:0]      kenn_r;
    reg                ger_r, kpx_r;
    reg  [31:0]        kdth_r;              // ktx_dtheta des Auftrags
    reg  [31:0]        dth_r;               // Frequenzwort der Ladeaufträge (erst ktx_dtheta, dann dtheta)
    reg                dth_ok_r;
    reg                wd_seen_r;           // ng_wiener hat für diesen Schlitz done gemeldet
    reg                eq_pend_r;           // Auftrag an ng_eq steht an
    reg                eq_acc_r;            // ng_eq hat den Auftrag dieses Schlitzes angenommen
    reg                abbr_r;              // Schlitz abgebrochen (Rückstau)
    reg                fehl_win_r, fehl_stau_r;
    reg                abb_a_r;             // Puls: a = 0 an ng_ref_est
    reg  signed [17:0] a_r;                 // Steigung a des Schlitzes (Messwert)
    reg                eq_drop_r;           // der Schlitz in ng_eq hatte einen Fensterfehler
    reg                dm_drop_r;           // der Schlitz im Demapper wird nicht in den Softwertpuffer übernommen
    // Form 1 (Steuerbereich)
    reg                f1_r;                // der Schlitz im Ablauf ist ein Steuerbereich
    reg  [2:0]         msk_r;               // seine gehörten SE (job_maske)
    reg                vorw_r;              // ktx_n ≠ 0 bei der Annahme (job_vorw an ng_eq)
    reg                eq_f1_r;             // der Auftrag in ng_eq ist ein Steuerbereich
    reg  [2:0]         eq_msk_r;            // dessen Maske (sw_maske)
    reg                dm_f1_r;             // der Auftrag im Demapper ist ein Steuerbereich (nichts an ng_softbuf)
    reg                dm_sw_r;             // … und seine Softwerte gehen an ng_sw_rx (kein Fensterfehler)
    // Formen 2 und 3 (Systemblock, Anfrage); eq_f1_r, dm_f1_r und dm_sw_r gelten für die Formen 1, 2 und 3
    reg                fb_r;                // der Schlitz im Ablauf hat die Form 2 oder 3
    reg                f3_r;                // … die Form 3 (N = 4), sonst 2 (N = 9)
    reg                eq_fb_r, eq_f3_r;    // dasselbe für den Auftrag in ng_eq
    reg  [9:0]         dm_zl_r;             // letzte Zelle des Softwertstroms an ng_sw_rx: 119 (Form 1), 359, 159
    reg                nref_r;              // C4: der Schlitz im Ablauf ist ein Auftrag „nur Referenz"

    reg                rb_da1_r, rb_da_r;   // seit dem Reset ist ein Abtastwert geschrieben (rb_t_wr und wd_r gelten)

    wire win_ok  = !wd_r[31] && (wset_r == 2'd0) && rb_da_r;
    wire spaet0  = !wd_r[31] && (wd_r[30:0] >= STAU);
    wire spaet1  = !wd_r[31] && (wd_r[30:0] >= STAU_F1);
    wire spaet   = f1_r ? spaet1 : spaet0;
    wire ftaf    = f1_r || fb_r;            // Fensterenden aus der Formtafel (nur wlast_r, kein wend_r)
    wire [3:0] fb_n = f3_r ? 4'd4 : 4'd9;   // Zahl der Blocksymbole der Formen 3 und 2

    // Formtafel schlitz_form.hex (144 × 32 bit); gelesen wird hier nur die Lage der Blocksymbole der Form 1 (Worte
    // 0x11 … 0x13, Bit 7:0 als s8: −2, −1, +1). Nächstes Blocksymbol = niedrigstes gehörtes SE ab sym_r (sym_r = 0 nach
    // der SREF, 1 + s nach SE s); sein Fensterende ist job_n0 + 68·Lage + 65.
    (* rom_style = "distributed" *)
    reg [31:0] form_rom [0:143];
    integer fti;
    initial begin
        for (fti = 0; fti < 144; fti = fti + 1)
            form_rom[fti] = 32'd0;
        $readmemh(FORM_FILE, form_rom, 0, 143);
    end
    wire [2:0]         f1_rest = msk_r & (3'b111 << sym_r[1:0]);
    wire [1:0]         f1_nx   = f1_rest[0] ? 2'd0 : (f1_rest[1] ? 2'd1 : 2'd2);
    wire [31:0]        f1_wort = form_rom[8'h11 + {6'd0, f1_nx}];
    // Formen 2 und 3: Lage des nächsten Blocksymbols n = sym_r (Worte 0x21 + n bzw. 0x31 + n, Bit 7:0 als s8: n + 1)
    wire [31:0]        fb_wort = form_rom[{3'b001, f3_r, sym_r + 4'd1}];
    wire signed [7:0]  f1_lage = fb_r ? fb_wort[7:0] : f1_wort[7:0];
    wire signed [15:0] f1_o68  = {{2{f1_lage[7]}}, f1_lage, 6'd0} + {{6{f1_lage[7]}}, f1_lage, 2'd0};    // 68·Lage
    wire signed [15:0] f1_l65  = f1_o68 + 16'sd65;

    // ================================================================== Lader + FFT mit Zuteilung
    wire        ld_job_ready, ld_done, ld_busy;
    wire        lo_fft_valid, lo_raw_valid, lo_start;
    wire        fft_busy, fft_valid, fft_done, fft_ovf;

    wire        i_ld_valid = (st == S_RAWJ) || (st == S_F0J) || (st == S_SYJ);
    wire        i_ld_fft   = (st != S_RAWJ);

    reg         own_v_r;            // Lader/FFT vergeben
    reg         own_x_r;            // 1 fremder Auftraggeber, 0 Schlitzablauf
    reg         own_fft_r;          // Auftrag mit FFT
    // Die Wahl des Auftraggebers ist ein Register (wie beim CORDIC): die Auswahl der Auftragsfelder hängt damit nicht
    // an x_ld_valid (Zeitreserve: der Weg x_ld_valid → Auswahl → Rechnung im Lader lag bei +1,15 ns). Vergeben wird
    // nur, wenn die Anforderung noch ansteht; ein Auftrag wird also frühestens im zweiten Takt angenommen.
    reg         ls_x_r, ls_i_r;
    always @(posedge clk) begin
        if (rst) begin
            ls_x_r <= 1'b0;
            ls_i_r <= 1'b0;
        end else begin
            ls_x_r <= x_ld_valid;
            ls_i_r <= !x_ld_valid && i_ld_valid;
        end
    end
    wire        g_x   = !own_v_r && ls_x_r && x_ld_valid;
    wire        g_i   = !own_v_r && ls_i_r && i_ld_valid;
    wire        ld_jv = g_x || g_i;
    wire        ld_jf = ls_x_r ? x_ld_fft : i_ld_fft;
    wire        own_x = own_v_r && own_x_r;
    wire        own_i = own_v_r && !own_x_r;
    wire        i_ld_fire  = g_i && ld_job_ready;
    wire        i_ld_done  = ld_done && own_i;
    wire        i_fft_done = fft_done && own_i;

    always @(posedge clk) begin
        if (rst) begin
            own_v_r   <= 1'b0;
            own_x_r   <= 1'b0;
            own_fft_r <= 1'b0;
        end else if (ld_jv && ld_job_ready) begin
            own_v_r   <= 1'b1;
            own_x_r   <= g_x;
            own_fft_r <= ld_jf;
        end else if (own_v_r && (own_fft_r ? fft_done : ld_done)) begin
            own_v_r   <= 1'b0;
        end
    end

    assign x_ld_ready  = g_x && ld_job_ready;
    assign x_ld_done   = ld_done && own_x;
    assign x_fft_done  = fft_done && own_x;
    assign x_raw_valid = lo_raw_valid && own_x;
    assign x_fft_valid = fft_valid && own_x;

    hnap_rx_load #(.TW(32), .DW(24), .ROM_FILE(SIN_FILE)) u_ld (
        .clk(clk), .rst(rst),
        .job_valid(ld_jv), .job_ready(ld_job_ready),
        .job_end(ls_x_r ? x_ld_end : wlast_r),
        .job_fft(ld_jf),
        .job_norm(ls_x_r ? x_ld_norm : 1'b1),
        .job_mix_en(ls_x_r ? x_ld_mix_en : 1'b1),
        .job_from_en(ls_x_r ? x_ld_from_en : 1'b0),
        .job_mix_from(ls_x_r ? x_ld_mix_from : 32'd0),
        .job_nref(ls_x_r ? x_ld_nref : n0_r),
        .job_theta(ls_x_r ? x_ld_theta : 32'd0),
        .job_dtheta(ls_x_r ? x_ld_dtheta : dth_r),
        .rb_addr(rb_addr), .rb_i(rb_i), .rb_q(rb_q), .rb_t_wr(rb_t_wr),
        .fft_busy(fft_busy), .out_fft_valid(lo_fft_valid), .out_raw_valid(lo_raw_valid), .out_idx(lo_idx),
        .out_re(lo_re), .out_im(lo_im), .fft_start(lo_start),
        .busy(ld_busy), .done(ld_done), .res_energy(ld_res_energy), .res_exp(ld_res_exp), .res_ok(ld_res_ok),
        .res_theta_next(ld_res_theta_next)
    );

    hnap_fft64 #(.DW(24), .INVERSE(0), .TWF(16), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst), .in_valid(lo_fft_valid), .in_idx(lo_idx), .in_re(lo_re), .in_im(lo_im),
        .start(lo_start), .busy(fft_busy), .out_valid(fft_valid), .out_idx(fft_idx), .out_re(fft_re),
        .out_im(fft_im), .done(fft_done), .ovf(fft_ovf)
    );

    // Weichen: Rohwerte und der FFT-Ausgang des Referenzsymbols an ng_ref_est, Datensymbole an ng_eq
    wire r_raw_valid = lo_raw_valid && own_i;
    wire r_exp_valid = i_ld_done && (st == S_RAWW);
    wire r_fft_valid = fft_valid && own_i && (st == S_F0W);
    wire e_exp_valid = i_ld_done && (st == S_SYD);
    wire e_fft_valid = fft_valid && own_i && (st == S_SYD);

    // ================================================================== CORDIC mit Zuteilung
    wire               r_cq_valid, r_cq_ready, r_cq_mode, r_ca_valid, r_ca_ready;
    wire signed [23:0] r_cq_x, r_cq_y;
    wire signed [17:0] r_cq_angle;
    wire               e_cq_valid, e_cq_ready, e_cq_mode, e_ca_valid, e_ca_ready;
    wire signed [23:0] e_cq_x, e_cq_y;
    wire signed [17:0] e_cq_angle;
    wire               cor_in_ready, cor_out_valid;

    // Die Wahl des Auftraggebers ist ein Register (aus den Anforderungen des vorigen Takts): die Auswahl der
    // Operanden hängt damit nicht an der Dekodierung der Zustände der Auftraggeber. Vergeben wird nur, wenn die
    // Anforderung noch ansteht; ein Auftrag wird also frühestens im zweiten Takt seiner Anforderung angenommen.
    reg  cs_x_r, cs_r_r, cs_e_r;
    always @(posedge clk) begin
        if (rst) begin
            cs_x_r <= 1'b0;
            cs_r_r <= 1'b0;
            cs_e_r <= 1'b0;
        end else begin
            cs_x_r <= x_cq_valid;
            cs_r_r <= !x_cq_valid && r_cq_valid;
            cs_e_r <= !x_cq_valid && !r_cq_valid && e_cq_valid;
        end
    end
    wire cg_x = cs_x_r && x_cq_valid;
    wire cg_r = cs_r_r && r_cq_valid;
    wire cg_e = cs_e_r && e_cq_valid;
    assign x_cq_ready = cor_in_ready && cg_x;
    assign r_cq_ready = cor_in_ready && cg_r;
    assign e_cq_ready = cor_in_ready && cg_e;
    wire   ct_r       = (cor_out_tag == T_REF);
    wire   ct_e       = (cor_out_tag == T_EQ);
    // Antwortregister für die eigenen Kennungen: out_valid von hnap_cordic hängt kombinatorisch an dessen Zustand;
    // ohne Register lief dieser Weg bis in die Ablaufsteuerung von ng_eq und ng_ref_est (Reserve +1,225 ns im
    // Zusammenbau, ng/tb/schlitz_synth). Die Antwort wird übernommen, sobald das Register leer ist, und steht bis zur
    // Annahme durch den Auftraggeber; je Antwort ein Takt mehr. Fremde Antworten gehen wie bisher unmittelbar hinaus.
    reg               ca_v_r, ca_e_r;
    reg signed [17:0] ca_ph_r;
    reg signed [24:0] ca_xr_r, ca_yr_r;
    wire   ct_own     = ct_r || ct_e;
    assign r_ca_valid = ca_v_r && !ca_e_r;
    assign e_ca_valid = ca_v_r && ca_e_r;
    assign x_ca_valid = cor_out_valid && !ct_own;
    wire   cor_out_ready = ct_own ? !ca_v_r : x_ca_ready;
    always @(posedge clk) begin
        if (cor_out_valid && ct_own && !ca_v_r) begin
            ca_e_r  <= ct_e;
            ca_ph_r <= cor_out_phase;
            ca_xr_r <= cor_out_xr;
            ca_yr_r <= cor_out_yr;
        end
        if (rst)
            ca_v_r <= 1'b0;
        else if (cor_out_valid && ct_own && !ca_v_r)
            ca_v_r <= 1'b1;
        else if (ca_v_r && (ca_e_r ? e_ca_ready : r_ca_ready))
            ca_v_r <= 1'b0;
    end

    hnap_cordic #(.TAGW(TAGW)) u_cor (
        .clk(clk), .rst(rst),
        .in_valid(cg_x || cg_r || cg_e), .in_ready(cor_in_ready),
        .in_mode(cs_x_r ? x_cq_mode : (cs_r_r ? r_cq_mode : e_cq_mode)),
        .in_x(cs_x_r ? x_cq_x : (cs_r_r ? r_cq_x : e_cq_x)),
        .in_y(cs_x_r ? x_cq_y : (cs_r_r ? r_cq_y : e_cq_y)),
        .in_angle(cs_x_r ? x_cq_angle : (cs_r_r ? r_cq_angle : e_cq_angle)),
        .in_tag(cs_x_r ? x_cq_tag : (cs_r_r ? T_REF : T_EQ)),
        .out_valid(cor_out_valid), .out_ready(cor_out_ready), .out_mode(cor_out_mode), .out_tag(cor_out_tag),
        .out_phase(cor_out_phase), .out_mag(cor_out_mag), .out_mag_m(cor_out_mag_m), .out_exp(cor_out_exp),
        .out_zero(cor_out_zero), .out_xr(cor_out_xr), .out_yr(cor_out_yr)
    );

    // ================================================================== Teiler mit Zuteilung
    wire        e_dq_valid, e_dq_ready, e_da_valid, e_da_ready;
    wire [23:0] e_dq_n, e_dq_d;
    wire        div_in_ready, div_out_valid;

    wire dg_x = x_dq_valid;
    wire dg_e = !x_dq_valid && e_dq_valid;
    assign x_dq_ready = div_in_ready && dg_x;
    assign e_dq_ready = div_in_ready && dg_e;
    wire   dt_e       = (div_out_tag == T_EQ);
    assign e_da_valid = div_out_valid && dt_e;
    assign x_da_valid = div_out_valid && !dt_e;
    wire   div_out_ready = dt_e ? e_da_ready : x_da_ready;

    hnap_divu #(.FRAC(17), .TAGW(TAGW)) u_div (
        .clk(clk), .rst(rst),
        .in_valid(dg_x || dg_e), .in_ready(div_in_ready),
        .in_n(dg_x ? x_dq_n : e_dq_n), .in_d(dg_x ? x_dq_d : e_dq_d), .in_tag(dg_x ? x_dq_tag : T_EQ),
        .out_valid(div_out_valid), .out_ready(div_out_ready), .out_q(div_out_q), .out_r(div_out_r),
        .out_ovf(div_out_ovf), .out_dbz(div_out_dbz), .out_tag(div_out_tag)
    );

    // ================================================================== Referenzschätzer und Kanalfilter
    wire               r_job_ready, r_dtheta_valid, r_hg_valid, r_kout_valid, r_busy, r_err_raw;
    wire [31:0]        r_dtheta;
    wire [1:0]         r_wahl, r_sh;
    wire signed [8:0]  r_tau8;
    wire [39:0]        r_pg, r_pu, r_ph, r_nn;
    wire               r_verloren;
    wire [3:0]         r_eref;
    wire [4:0]         hg_addr;
    wire signed [18:0] hg_re, hg_im;
    wire [3:0]         r_kout_n;
    wire [31:0]        r_kout_dtheta;
    wire [39:0]        r_pus;
    wire               r_sprung;
    wire [3:0]         r_kout_m;
    wire               e_a_valid;
    wire signed [17:0] e_a_out;
    // „nur Referenz": a = 0 im Takt von hg_valid, kein Auftrag an ng_wiener
    wire               nref_a  = r_hg_valid && nref_r;
    wire               w_start = r_hg_valid && !nref_r;

    // job_ready ist ein Register: der Ablauf verlässt den Ruhezustand mit dem Auftrag an ng_ref_est und kehrt erst
    // mit dessen kout_valid zurück, im Ruhezustand ist ng_ref_est also frei (sonst err_vec[6])
    reg  frei_r;
    wire job_fire  = job_valid && job_ready;
    // kein Auftrag (job_err): Stufe 15, Form 1 ohne gehörtes SE
    wire job_gut   = (job_stufe != 4'd15) && !((job_form == 2'd1) && (job_maske == 3'd0));
    wire job_start = job_fire && job_gut;
    assign job_ready = frei_r;

    /* verilator lint_off PINCONNECTEMPTY */    // Beobachtungsausgänge liest nur der Prüfstand (Hierarchienamen)
    ng_ref_est #(.REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .BEOB(BEOB)) u_ref (
        .clk(clk), .rst(rst),
        .job_valid(job_start), .job_ready(r_job_ready), .ktx_n(ktx_n), .ktx_dtheta(ktx_dtheta), .ktx_e(ktx_e),
        .ktx_nn(ktx_nn), .ktx_cfr(ktx_cfr), .ktx_cfi(ktx_cfi), .mitteln(job_mitteln), .sh_max(job_sh_max),
        .ktx_m(ktx_m), .ktx_tau(ktx_tau), .tau_sprung(job_tau_sprung),
        .kin_rd(kin_rd), .kin_addr(kin_addr), .kin_hg(kin_hg),
        .raw_valid(r_raw_valid), .raw_idx(lo_idx), .raw_re(lo_re[15:0]), .raw_im(lo_im[15:0]),
        .exp_valid(r_exp_valid), .exp_in(ld_res_exp),
        .fft_valid(r_fft_valid), .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im),
        .cq_valid(r_cq_valid), .cq_ready(r_cq_ready), .cq_mode(r_cq_mode), .cq_x(r_cq_x), .cq_y(r_cq_y),
        .cq_angle(r_cq_angle),
        .ca_valid(r_ca_valid), .ca_ready(r_ca_ready), .ca_phase(ca_ph_r), .ca_xr(ca_xr_r),
        .ca_yr(ca_yr_r),
        .dtheta_valid(r_dtheta_valid), .dtheta(r_dtheta),
        .hgr_valid(), .hgr_idx(), .hgr_re(), .hgr_im(),
        .hg_valid(r_hg_valid), .wahl(r_wahl), .tau8(r_tau8), .pg(r_pg), .pu(r_pu), .ph(r_ph), .nn(r_nn), .sh(r_sh),
        .verloren(r_verloren), .e_ref(r_eref), .pus(r_pus), .sprung(r_sprung), .hg_addr(hg_addr), .hg_re(hg_re), .hg_im(hg_im),
        .a_valid(e_a_valid || abb_a_r || nref_a), .a_in((abb_a_r || nref_a) ? 18'sd0 : e_a_out),
        .kout_we(kout_we), .kout_addr(kout_addr), .kout_hg(kout_hg), .kout_valid(r_kout_valid), .kout_n(r_kout_n),
        .kout_dtheta(r_kout_dtheta), .kout_e(kout_e), .kout_nn(kout_nn), .kout_cfr(kout_cfr), .kout_cfi(kout_cfi),
        .kout_m(r_kout_m), .kout_tau(kout_tau),
        .busy(r_busy), .err_raw(r_err_raw),
        .beob_valid(), .beob_code(), .beob_a(), .beob_b(),
        .beob_y_valid(), .beob_y_idx(), .beob_y_re(), .beob_y_im()
    );

    wire               w_job_ready, w_done, w_busy;
    wire [4:0]         w_nh, w_sz;
    wire [5:0]         h_addr;
    wire signed [17:0] h_re, h_im;
    wire [16:0]        h_gs;

    ng_wiener #(.V_FILE(V_FILE), .W64_FILE(W64_FILE), .BEOB(BEOB)) u_wien (
        .clk(clk), .rst(rst), .job_valid(w_start), .job_ready(w_job_ready), .wahl(r_wahl),
        .hg_addr(hg_addr), .hg_re(hg_re), .hg_im(hg_im), .done(w_done), .busy(w_busy), .nh(w_nh), .sz(w_sz),
        .h_addr(h_addr), .h_re(h_re), .h_im(h_im), .h_gs(h_gs),
        .beob_valid(), .beob_code(), .beob_idx(), .beob_a(), .beob_b()
    );

    // ================================================================== Entzerrer, Demapper, Softwertpuffer
    wire               e_job_ready, e_job_err, e_done, e_busy, e_err_fft, e_err_ns, dm_busy;
    wire [3:0]         e_o_stufe;
    wire [KW-1:0]      e_o_kenn;
    wire [16:0]        e_o_sm;
    wire [5:0]         e_o_shl;
    wire [9:0]         rd_j;
    wire [3:0]         rd_m;
    wire [5:0]         rd_i;
    wire signed [17:0] rd_zr, rd_zi, rd_dr, rd_di;
    wire [17:0]        rd_gam;
    wire [16:0]        rd_gs;
    wire               eq_fire = eq_pend_r && e_job_ready;

    ng_eq #(.PIL_FILE(PIL_FILE), .FORM_FILE(FORM_FILE), .KW(KW), .BEOB(BEOB)) u_eq (
        .clk(clk), .rst(rst),
        .job_valid(eq_pend_r), .job_ready(e_job_ready), .job_stufe(stufe_r), .job_kenn(kenn_r), .job_eref(r_eref),
        .job_sz(w_sz), .job_nn(r_nn), .job_ph(r_ph), .job_gerade(ger_r), .job_komplex(kpx_r),
        .job_form({fb_r, fb_r ? f3_r : f1_r}), .job_maske(msk_r), .job_vorw(vorw_r), .job_err(e_job_err),
        .dm_busy(dm_busy),
        .h_addr(h_addr), .h_re(h_re), .h_im(h_im), .h_gs(h_gs),
        .exp_valid(e_exp_valid), .exp_in(ld_res_exp), .fft_valid(e_fft_valid), .fft_idx(fft_idx), .fft_re(fft_re),
        .fft_im(fft_im),
        .cq_valid(e_cq_valid), .cq_ready(e_cq_ready), .cq_mode(e_cq_mode), .cq_x(e_cq_x), .cq_y(e_cq_y),
        .cq_angle(e_cq_angle),
        .ca_valid(e_ca_valid), .ca_ready(e_ca_ready), .ca_phase(ca_ph_r), .ca_xr(ca_xr_r),
        .ca_yr(ca_yr_r),
        .dq_valid(e_dq_valid), .dq_ready(e_dq_ready), .dq_n(e_dq_n), .dq_d(e_dq_d), .da_valid(e_da_valid),
        .da_ready(e_da_ready), .da_q(div_out_q),
        .a_valid(e_a_valid), .a_out(e_a_out), .done(e_done), .o_stufe(e_o_stufe), .o_kenn(e_o_kenn), .o_sm(e_o_sm),
        .o_shl(e_o_shl),
        .rd_j(rd_j), .rd_m(rd_m), .rd_i(rd_i), .rd_zr(rd_zr), .rd_zi(rd_zi), .rd_dr(rd_dr), .rd_di(rd_di),
        .rd_gam(rd_gam), .rd_gs(rd_gs), .busy(e_busy), .err_fft(e_err_fft), .err_ns(e_err_ns),
        .by_valid(), .by_m(), .by_i(), .by_re(), .by_im(),
        .bk_valid(), .bk_code(), .bk_m(), .bk_i(), .bk_j(), .bk_a(), .bk_b(),
        .bf_valid(), .bf_code(), .bf_m(), .bf_a(), .bf_b()
    );

    wire               dm_job_ready, dm_job_err;
    wire               w_ready, w_en, w_commit;
    wire [12:0]        w_addr;
    wire [5:0]         w_data;
    wire [3:0]         w_stufe;
    wire [KW-1:0]      w_kenn;
    // Weiche der Softwerte: bei Form 1 wartet der Demapper nicht auf eine Bank von ng_softbuf und schreibt nicht hinein
    wire               dm_w_ready = w_ready || dm_f1_r;

    ng_demap_ml #(.AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE), .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .KW(KW),
                  .BEOB(BEOB)) u_dm (
        .clk(clk), .rst(rst),
        .job_valid(e_done), .job_ready(dm_job_ready), .job_stufe(e_o_stufe), .job_kenn(e_o_kenn), .job_sm(e_o_sm),
        .job_shl(e_o_shl), .job_err(dm_job_err),
        .rd_j(rd_j), .rd_m(rd_m), .rd_i(rd_i), .rd_zr(rd_zr), .rd_zi(rd_zi), .rd_dr(rd_dr), .rd_di(rd_di),
        .rd_gam(rd_gam), .rd_gs(rd_gs),
        .w_ready(dm_w_ready), .w_en(w_en), .w_addr(w_addr), .w_data(w_data), .w_commit(w_commit), .w_stufe(w_stufe),
        .w_kenn(w_kenn), .busy(dm_busy),
        .bz_valid(), .bz_j(), .bz_x(), .bz_y(), .bz_g(),
        .bh_valid(), .bh_i(), .bh_j(), .bh_h()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    wire sb_err_w, sb_err_r;

    // ein Schlitz mit Fensterfehler wird nicht übernommen: ohne w_commit bleibt die Schreibbank leer; ein Steuerbereich
    // (Form 1) schreibt gar nicht (dm_f1_r) und wird nie übernommen (dm_drop_r ist dann 1)
    ng_softbuf #(.KW(KW)) u_sb (
        .clk(clk), .rst(rst),
        .w_ready(w_ready), .w_en(w_en && !dm_f1_r), .w_addr(w_addr), .w_data(w_data), .w_commit(w_commit && !dm_drop_r),
        .w_stufe(w_stufe), .w_kenn(w_kenn),
        .r_valid(r_valid), .r_stufe(r_stufe), .r_kenn(r_kenn), .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid),
        .sb_data(sb_data), .r_frei(r_frei), .err_w(sb_err_w), .err_r(sb_err_r)
    );

    // Softwerte des Steuerbereichs an ng_sw_rx (ng/fpga/c1_naht.md §4): nur die Zellen j < 120 eines Form-1-Auftrags
    // ohne Fensterfehler; sw_ende (Register im Ablauf unten) kommt im Takt nach dem Wert {3'd1, 10'd119}.
    // Formen 2 und 3 (ng/fpga/c3_naht.md §4.2) ebenso mit den Zellen j < 360 bzw. j < 160 (dm_zl_r = letzte Zelle)
    assign sw_start  = e_done && eq_f1_r && !eq_drop_r;
    assign sw_kenn   = e_o_kenn;
    assign sw_maske  = eq_msk_r;
    assign sw_w_en   = w_en && dm_sw_r && (w_addr[9:0] <= dm_zl_r);
    assign sw_w_addr = w_addr;
    assign sw_w_data = w_data;

    // ================================================================== Schlitzablauf
    always @(posedge clk) begin
        // Fensteralter rb_t_wr − (Fensterende + 1): bei Form 0 aus wend_r wie bisher, bei den Formen 1, 2, 3 aus
        // wlast_r (rb_t_wr − wlast_r − 1 = rb_t_wr + ~wlast_r); ein Addierer, die Form wählt Operand und Übertrag
        wd_r <= rb_t_wr + ~(ftaf ? wlast_r : wend_r) + {31'd0, !ftaf};
        if (wset_r != 2'd0)
            wset_r <= wset_r - 2'd1;
        if (rst) begin
            rb_da1_r    <= 1'b0;
            rb_da_r     <= 1'b0;
            frei_r      <= 1'b1;
            st          <= S_IDLE;
            sym_r       <= 4'd0;
            n0_r        <= 32'd0;
            wlast_r     <= 32'd0;
            wend_r      <= 32'd0;
            wset_r      <= 2'd0;
            stufe_r     <= 4'd0;
            kenn_r      <= {KW{1'b0}};
            ger_r       <= 1'b0;
            kpx_r       <= 1'b0;
            kdth_r      <= 32'd0;
            dth_r       <= 32'd0;
            dth_ok_r    <= 1'b0;
            wd_seen_r   <= 1'b0;
            eq_pend_r   <= 1'b0;
            eq_acc_r    <= 1'b0;
            abbr_r      <= 1'b0;
            fehl_win_r  <= 1'b0;
            fehl_stau_r <= 1'b0;
            abb_a_r     <= 1'b0;
            a_r         <= 18'sd0;
            eq_drop_r   <= 1'b0;
            dm_drop_r   <= 1'b0;
            job_err     <= 1'b0;
            f1_r        <= 1'b0;
            msk_r       <= 3'd0;
            vorw_r      <= 1'b0;
            eq_f1_r     <= 1'b0;
            eq_msk_r    <= 3'd0;
            dm_f1_r     <= 1'b0;
            dm_sw_r     <= 1'b0;
            sw_ende     <= 1'b0;
            fb_r        <= 1'b0;
            f3_r        <= 1'b0;
            eq_fb_r     <= 1'b0;
            eq_f3_r     <= 1'b0;
            dm_zl_r     <= 10'd119;
            nref_r      <= 1'b0;
        end else begin
            job_err <= 1'b0;
            abb_a_r <= 1'b0;
            sw_ende <= sw_w_en && (w_addr == {3'd1, dm_zl_r});
            if (smp_stb)
                rb_da1_r <= 1'b1;
            rb_da_r <= rb_da1_r;

            // Ereignisse der Teilmodule
            if (r_dtheta_valid) begin
                dth_r    <= r_dtheta;
                dth_ok_r <= 1'b1;
            end
            if (w_done) begin
                wd_seen_r <= 1'b1;
                if (!abbr_r)
                    eq_pend_r <= 1'b1;
            end
            if (eq_fire) begin
                eq_pend_r <= 1'b0;
                eq_acc_r  <= 1'b1;
                eq_f1_r   <= f1_r || fb_r;      // Formen 1, 2, 3: Softwerte an ng_sw_rx
                eq_fb_r   <= fb_r;
                eq_f3_r   <= f3_r;
                eq_msk_r  <= msk_r;
            end
            if (i_ld_done && !ld_res_ok)
                fehl_win_r <= 1'b1;
            if (e_a_valid) begin
                a_r       <= e_a_out;
                eq_drop_r <= fehl_win_r;
            end
            if (e_done) begin
                dm_drop_r <= eq_drop_r || eq_f1_r;      // Form 1 (und 2, 3): nie in den Softwertpuffer
                dm_f1_r   <= eq_f1_r;
                dm_sw_r   <= eq_f1_r && !eq_drop_r;
                dm_zl_r   <= eq_fb_r ? (eq_f3_r ? 10'd159 : 10'd359) : 10'd119;
            end

            case (st)
            S_IDLE: begin
                if (job_fire) begin
                    if (!job_gut) begin
                        job_err <= 1'b1;
                    end else begin
                        n0_r        <= job_n0;
                        wlast_r     <= job_n0 + 32'd65;
                        wend_r      <= job_n0 + 32'd66;
                        wset_r      <= 2'd2;
                        sym_r       <= 4'd0;
                        stufe_r     <= job_stufe;
                        kenn_r      <= job_kenn;
                        ger_r       <= job_gerade;
                        kpx_r       <= job_komplex;
                        kdth_r      <= ktx_dtheta;
                        dth_r       <= ktx_dtheta;
                        dth_ok_r    <= 1'b0;
                        wd_seen_r   <= 1'b0;
                        eq_pend_r   <= 1'b0;
                        eq_acc_r    <= 1'b0;
                        abbr_r      <= 1'b0;
                        fehl_win_r  <= 1'b0;
                        fehl_stau_r <= 1'b0;
                        a_r         <= 18'sd0;
                        frei_r      <= 1'b0;
                        st          <= S_W0;
                        f1_r        <= (job_form == 2'd1);
                        fb_r        <= job_form[1];
                        f3_r        <= job_form[0];
                        msk_r       <= job_maske;
                        vorw_r      <= (ktx_n != 4'd0);
                        nref_r      <= job_nref;
                    end
                end
            end
            S_W0: begin
                if (win_ok)
                    st <= S_RAWJ;
            end
            S_RAWJ: begin
                if (i_ld_fire)
                    st <= S_RAWW;
            end
            S_RAWW: begin
                if (i_ld_done)
                    st <= S_DTHW;
            end
            S_DTHW: begin
                if (dth_ok_r)
                    st <= S_F0J;
            end
            S_F0J: begin
                if (i_ld_fire)
                    st <= S_F0W;
            end
            S_F0W, S_SYD: begin
                if (i_fft_done) begin
                    if (nref_r) begin
                        // „nur Referenz": nach der FFT des Referenzsymbols Ende (a = 0 kommt mit hg_valid)
                        st <= S_ENDE;
                    end else if (fb_r) begin
                        // Formen 2, 3: nächstes Blocksymbol n = sym_r (Fensterende job_n0 + 68·Lage + 65, Lage aus
                        // der Formtafel) oder, nach dem letzten (sym_r = N), Ende
                        if (sym_r == fb_n) begin
                            st <= S_ENDE;
                        end else begin
                            sym_r   <= sym_r + 4'd1;
                            wlast_r <= n0_r + {{16{f1_l65[15]}}, f1_l65};
                            wset_r  <= 2'd2;
                            st      <= S_SYW;
                        end
                    end else if (f1_r) begin
                        // Form 1: nächstes gehörtes SE (Fensterende job_n0 + 68·Lage + 65, Lage aus der Formtafel)
                        // oder, nach dem letzten, Ende
                        if (f1_rest == 3'd0) begin
                            st <= S_ENDE;
                        end else begin
                            sym_r   <= {2'b00, f1_nx} + 4'd1;
                            wlast_r <= n0_r + {{16{f1_l65[15]}}, f1_l65};
                            wset_r  <= 2'd2;
                            st      <= S_SYW;
                        end
                    end else if (sym_r == SYM_LETZT) begin
                        st <= S_ENDE;
                    end else begin
                        sym_r   <= sym_r + 4'd1;
                        wlast_r <= wlast_r + 32'd68;
                        wend_r  <= wend_r + 32'd68;
                        wset_r  <= 2'd2;
                        st      <= S_SYW;
                    end
                end
            end
            S_SYW: begin
                if (win_ok) begin
                    if (eq_acc_r || eq_fire) begin
                        st <= S_SYJ;
                    end else if (spaet && eq_pend_r) begin
                        // Rückstau: der Auftrag steht an, ng_eq ist nicht frei geworden – Schlitz ohne Datensymbole
                        // beenden (ohne anstehenden Auftrag, also vor done von ng_wiener, wird weiter gewartet)
                        abbr_r      <= 1'b1;
                        fehl_stau_r <= 1'b1;
                        eq_pend_r   <= 1'b0;
                        st          <= S_ABW;
                    end
                end
            end
            S_SYJ: begin
                if (i_ld_fire)
                    st <= S_SYD;
            end
            S_ABW: begin
                if (wd_seen_r) begin
                    abb_a_r <= 1'b1;
                    st      <= S_ENDE;
                end
            end
            S_ENDE: begin
                if (r_kout_valid) begin
                    frei_r <= 1'b1;
                    st     <= S_IDLE;
                end
            end
            default: begin
                frei_r <= 1'b1;
                st     <= S_IDLE;
            end
            endcase
        end
    end

    // ================================================================== Kontext aus, Messwerte
    wire fehl = fehl_win_r || fehl_stau_r;
    assign kout_valid  = r_kout_valid;
    assign kout_n      = fehl ? 4'd0 : r_kout_n;
    assign kout_dtheta = fehl ? kdth_r : r_kout_dtheta;
    assign kout_m      = fehl ? 4'd0 : r_kout_m;
    assign slot_akt    = (st != S_IDLE);
    assign slot_kenn   = kenn_r;

    // Mantissen von PH und nn (gemeinsame Schiebung ab hg_valid, bis beide in 16 bit passen). C4: 8 bit je Takt,
    // solange noch mindestens 8 nötig sind (bl ≥ 24), sonst 4 (bl ≥ 20), sonst 1 – höchstens 6 Takte, also auch beim
    // Auftrag „nur Referenz" (kout_valid 8 Takte nach hg_valid) fertig; das Ergebnis ist dasselbe wie mit 1 bit je Takt.
    reg  [39:0] sn_s_r, sn_n_r;
    reg  [4:0]  sn_e_r;
    wire        sn_gross = |(sn_s_r[39:16] | sn_n_r[39:16]);
    wire        sn_vier  = |(sn_s_r[39:19] | sn_n_r[39:19]);
    wire        sn_acht  = |(sn_s_r[39:23] | sn_n_r[39:23]);
    always @(posedge clk) begin
        if (rst) begin
            sn_s_r <= 40'd0;
            sn_n_r <= 40'd0;
            sn_e_r <= 5'd0;
        end else if (r_hg_valid) begin
            sn_s_r <= r_ph;
            sn_n_r <= r_nn;
            sn_e_r <= 5'd0;
        end else if (sn_acht) begin
            sn_s_r <= {8'd0, sn_s_r[39:8]};
            sn_n_r <= {8'd0, sn_n_r[39:8]};
            sn_e_r <= sn_e_r + 5'd8;
        end else if (sn_vier) begin
            sn_s_r <= {4'd0, sn_s_r[39:4]};
            sn_n_r <= {4'd0, sn_n_r[39:4]};
            sn_e_r <= sn_e_r + 5'd4;
        end else if (sn_gross) begin
            sn_s_r <= {1'b0, sn_s_r[39:1]};
            sn_n_r <= {1'b0, sn_n_r[39:1]};
            sn_e_r <= sn_e_r + 5'd1;
        end
    end

    assign mess_valid    = r_kout_valid;
    assign mess_kenn     = kenn_r;
    assign mess_stufe    = stufe_r;
    assign mess_tau8     = r_tau8;
    assign mess_dtheta   = dth_r;
    assign mess_a        = a_r;
    assign mess_pg       = r_pg;
    assign mess_pu       = r_pu;
    assign mess_ph       = r_ph;
    assign mess_nn       = r_nn;
    assign mess_snr_s    = sn_s_r[15:0];
    assign mess_snr_n    = sn_n_r[15:0];
    assign mess_snr_e    = sn_e_r;
    assign mess_wahl     = r_wahl;
    assign mess_sh       = r_sh;
    assign mess_verloren = r_verloren;
    assign mess_eref     = r_eref;
    assign mess_fehl     = {fehl_stau_r, fehl_win_r};
    assign mess_pus      = r_pus;
    assign mess_sprung   = r_sprung;

    // ================================================================== Status
    reg err_raw_r, err_ovf_r, err_job_r;
    always @(posedge clk) begin
        if (rst) begin
            err_raw_r <= 1'b0;
            err_ovf_r <= 1'b0;
            err_job_r <= 1'b0;
        end else begin
            if (r_err_raw)
                err_raw_r <= 1'b1;
            if (i_fft_done && fft_ovf)
                err_ovf_r <= 1'b1;
            if (e_job_err || dm_job_err || (job_start && !r_job_ready))
                err_job_r <= 1'b1;
        end
    end
    assign busy    = (st != S_IDLE) || r_busy || w_busy || e_busy || dm_busy || eq_pend_r;
    assign err_vec = {err_job_r, err_ovf_r, sb_err_r, sb_err_w, e_err_ns, e_err_fft, err_raw_r};

    // nicht weiter benutzte Ausgänge der Teilmodule
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, ld_busy, w_job_ready, w_nh, dm_job_ready, lo_re[23:16], lo_im[23:16], f1_wort[31:8],
                            fb_wort[31:8]};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
