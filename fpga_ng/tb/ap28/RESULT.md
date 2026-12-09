# RESULT – AP-28 Empfangskette BS, Random Access (`hnap_slotctl_bs`, `hnap_rx_chain`)

Erzeugt von `tb/ap28/ap28_report.py` aus dem Lauf `make -C tb/ap28 all` vom 2026-11-24 22:46 (Dauer 495 s). Alle Zahlen sind gemessen (Dateien unter `tb/ap28/build/`); erfüllt/nicht erfüllt stammt aus den Prüfungen von `run_ap28.py`/`ap28_check.py` (Exit-Codes, Vergleiche gegen das Golden-Model `rx_top.BsRx` und die C-Vektoren), nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (21 Kriterien, davon 0 nicht erfüllt).

Lieferumfang: `rtl/hnap_slotctl_bs.v` (BS-Teil der Ablaufsteuerung, RA-Logik, Freigabe für `CTX_CMD`), `rtl/hnap_rx_chain.v` (Empfangskette BS + UE, ersetzt `hnap_rx_top` im Zusammenbau); `tb/ap28/{Makefile, tb_ap28.v, ap28_stim.py, ap28_gen.py, ap28_check.py, run_ap28.py, ap28_report.py, synth_ooc.tcl}`; Abweichungen `docs/abweichungen/ap28.md`. `rtl/hnap_rx_top.v` und `rtl/hnap_slotctl.v` (AP-27) sind unverändert.

## 1. Abnahmekriterien des Plans (PLAN §3, AP-28)

| Nr. | Plan-Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K2 | RACH erkannt im selben Subframe/Symbol wie events.txt mit rach_timing = 0 | erfüllt | 32 Pruefungen, fehlgeschlagen 0; [sf, sym, rach_timing] je Satz: b_loop_mcs0_c0 [1, 22, 0]; b_loop_mcs6_c0 [1, 22, 0]; x_loop_mcs0_ext [1, 22, 0]; x_loop_mcs6_ext [1, 22, 0]; x_loop_mcs0_ta [1, 23, 10]; x_loop_mcs6_ch [1, 23, 6] |
| K3 | Association Request 07 00 e6 | erfüllt | loop: 32 Pruefungen, fehlgeschlagen 0; RA-Faelle mit ul_rach: 696 Pruefungen (timing + Bytes), fehlgeschlagen 0 |
| K4 | nach CTX_CMD alle UL-Kanäle bytegleich zu b4 (MCS 0: 74, MCS 6: 38 Kanäle) | erfüllt | 912 Pruefungen, fehlgeschlagen 0; [richtig, empfangen, b4] je Satz: b_loop_mcs0_c0 [74, 74, 74]; b_loop_mcs0_c1 [74, 74, 74]; b_loop_mcs6_c0 [38, 38, 38]; b_loop_mcs6_c1 [38, 38, 38]; x_loop_mcs0_ext [74, 74, 74]; x_loop_mcs6_ext [38, 38, 38]; x_loop_mcs0_ta [74, 74, 74]; x_loop_mcs6_ch [38, 38, 38]; Zuweisung (Kopfzeilen) = UL-Nibbles des DLCTRL aus d1 in 384 Subframes |
| K5 | eingespeiste Verzögerung 0…140 Abtastwerte → rach_timing = Verzögerung, auch bei 68 und 136 (mit COMPAT.rach_drop_k68 verworfen wie Referenz) | erfüllt | 141 Verzoegerungen 0...140 und [204, 272, 300, 340, 408, 476, 500, 544, 612, 680, 681, 700]: rach_timing = D in 153, abweichend []; ohne COMPAT [D, RA-Paket (timing, crc, Bytes)]: [(68, [[68, 1, '0700e6']]), (136, [[136, 1, '0700e6']])]; mit COMPAT 0x29 [D, RA-Pakete, Akquisition]: [(68, [], [68]), (136, [], [136]), (204, [], [204]), (680, [], [680])] |
| K6 | zwei Nutzer in benachbarten Slots | erfüllt | 24 Pruefungen, fehlgeschlagen 0; UL-Kanaele richtig/gesendet [34, 34], Slotpaare benachbart mit verschiedenen Nutzern 13; RA rach_timing [2, 7] |
| K7 | [Review] im RA-Fenster (RX-Subframe 0, Symbole ≥ 48) kein Nutzerempfang, auch wenn UL-Slot 3 zugewiesen | erfüllt | 764 Pruefungen (Nutzersymbole im RA-Fenster je Lauf = 0) in 382 Laeufen, fehlgeschlagen 0; Slot 3 von sf 0 (Frame 2) Nutzer 2 zugewiesen und gesendet: nicht empfangen |
| K8 | [Review] Request-Symbol über das Fensterende verworfen, Suchkontext am nächsten Fensterbeginn zurückgesetzt | erfüllt | w_beyond: 10 Pruefungen, fehlgeschlagen 0 (Frame 0 D = 700 verworfen, Frame 1 D = 3 erkannt und gebunden, Neustart der Suche je Fenster; Frame 2 D = 690: Akquisition in Symbol 63, verworfen, danach Nutzer 2 in sf 1 empfangen); Grenze [D, RA-Pakete]: [(680, [[680, 1, '0700e6']]), (681, []), (700, [])] |
| K9 | [Review] zu frühes UE (rach_timing < 0) mit negativem timing gemeldet und nicht gebunden | erfüllt | 20 Pruefungen, fehlgeschlagen 0; [Fall, RA-Paket (timing, crc, Bytes), unterdrueckte CTX_CMD, ctx_valid am Ende]: [('n_m1', [[-1, 1, '0700e6']], 1, 1), ('n_m5', [[-5, 1, '0700e6']], 1, 1), ('n_m30', [[-30, 1, '0700e6']], 1, 1), ('n_m68', [[-68, 1, '0700e6']], 1, 1), ('n_m100', [[-100, 1, '0700e6']], 1, 1)] |
| K10 | [Review] Verzögerung 300 Abtastwerte wird als 300 gemeldet | erfüllt | r_300: RA-Paket [[300, 1, '0700e6']]; d_300 (mit Datenslot): [[300, 1, '0700e6']] |
| K11 | [Review] gebundener Kontext empfängt im BS-Symbolraster | erfüllt | 764 Pruefungen, fehlgeschlagen 0; 7465 Nutzersymbole je Raster geprueft |

## 2. Regeln aus PLAN §1 und Zusatzprüfungen

| Nr. | Prüfung | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Vektorbestand (PLAN §1 Regel 7): Vektorbestand unveraendert (ref/vectors, ref/vectors_ext; PLAN §1 Regel 7) | erfüllt | vectors 238 Dateien rc=0, vectors_ext 538 Dateien rc=0 |
| K1 | drei Werkzeugstufen (Regel 4): drei Werkzeugstufen (iverilog -Wall, verilator --lint-only -Wall, xvlog), PLAN §1 Regel 4 | erfüllt | hnap_rx_chain (+slotctl, slotctl_bs): HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK; hnap_slotctl_bs allein: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK; tb_ap28 (--tb): HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK; tb_ap28_ue (--tb): HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK |
| K12 | Ebene B: Zwischenwerte = Golden-Model exakt (Regel 8, PLAN [Stufe 1]: Sollwerte aus dem Model): Zwischenwerte = Model exakt (Sync-Auswertungen, Akquisitionen, R, Kontexte, Zellen, Auftraege, Softbits, Dekoder, Pakete, CTX_CMD/ctx_valid; Schalter wie das RTL) | erfüllt | 14726 Vergleiche in 382 Laeufen, abweichend 0; je Raster: 2535 Sync-Auswertungen, 195 Akquisitionen, 7649 Symbole, 785 Pakete |
| K13 | Ebene A: C-/Model-TX → HDL-RX bytegleich: C-TX/Model-TX -> HDL-RX: alle empfangenen Kanaele = gesendete Bytes, CRC richtig (ul_rach, ul_mix als zusaetzliche UL-Quelle, Model-TX) | erfüllt | 658 Kanal-Pruefungen, fehlgeschlagen 0; ul_mix: [62, 62] UL-Kanaele richtig/gesendet |
| K14 | Budget-Assertions (Regel 6): keine Budget-Assertion bei 128 Takten je Abtastwert (Fenster im Ring, Akquisition vor s + 68, Symbol vor dem naechsten fertig, kein FIFO-Ueberlauf, Paket vor Ende + 15 Symbole, kein FFT-Ueberlauf) | erfüllt | 128: 2483 Pruefungen, fehlgeschlagen 0; 390/391: 2483 / 0; max. Rueckstand Akquisition (10, 3), Symbol (25, 8) Abtastwerte (128/390), Entzerrer 2266 Takte, Kanalschaetzung 3222 Takte, Paket (188, 61) Abtastwerte nach Kanalende, Symbol-FIFO (1, 1) |
| K15 | Strobe-Vertrag (Regel 5): Strobe-Vertrag: 128 fest und 390/391 im Wechsel liefern identische Ausgaben (je Kategorie) | erfüllt | 191 von 191 Faellen identisch |
| K16 | Ereignisse, Zähler, Bindungsfreigabe: Ereignisse/Zaehler: IRQ RACH und CNT_RACH je gemeldetem Request, CNT_SYNC je Akquisition; Bindung nur nach Meldung mit timing >= 0 | erfüllt | 764 + 378 Pruefungen, fehlgeschlagen 0 + 0 |
| K17 | Regression UE (hnap_rx_chain ersetzt hnap_rx_top): Regression UE: hnap_rx_chain mit role_rx = 1 erfuellt die AP-27-Pruefungen (tb_ap27.v, ap27_gen/ap27_check unveraendert; Basis-, SYNC_LOSS- und Kanal-Saetze, beide Raster) | erfüllt | 64 von 64 Laeufen bestanden (32 Faelle), 74246 Einzelpruefungen, fehlgeschlagen 0, Raster identisch 32/32; Slots dl_mix 59/59, dl_mcs0 4/4, dl_mcs1 4/4, dl_mcs2 4/4, dl_mcs3 4/4, dl_mcs4 4/4, dl_mcs5 4/4, dl_mcs6 4/4 |
| K18 | Negativproben (Regel 3: selbstprüfend): Negativproben: verfaelschte Erwartung, Budget-/Pruefzaehler und RTL-Mutanten werden erkannt | erfüllt | 25 von 25 erkannt |
| LAUF | Läufe vollständig: alle Laeufe regulaer beendet, Einspeisung deckungsgleich mit t_abs, kein Epochenbefehl der BS | erfüllt | 382 von 382 Laeufen (191 Faelle x 2 Raster) |
| GEN | Erwartungen aus dem Model: Erwartungen aus dem Golden-Model erzeugt (ap28_gen.py, rx_top.BsRx) | erfüllt | 191 Faelle, Fehler: [] |

## 3. Zeitverhalten (K14), gemessen über alle BS-Läufe

| Größe | 128 Takte/Abtastwert | 390/391 |
|---|---:|---:|
| RA-Akquisition gemeldet nach s (Abtastwerte; Grenze < 68) | 10 | 3 |
| Entzerrer fertig nach Fensterende (Abtastwerte; Grenze < 68 = vor dem nächsten Symbol) | 25 | 8 |
| Entzerrer je Symbol (Takte, Auftrag → done) | 2266 | 2266 |
| Akquisition → Kanalschätzung fertig (Takte, inkl. 64 Takte S1-Fenster) | 3222 | 3222 |
| Paket fertig nach Ende des Kanals (Abtastwerte; Grenze < 15 · 68) | 188 | 61 |
| Fensterende geschrieben → Entzerrer fertig (Takte) | 3211 | 3211 |
| Rückstand beim Laden eines Symbolfensters (Abtastwerte) | 0 | 0 |
| Füllstand des BS-Symbol-FIFO (Einträge, Tiefe 16) | 1 | 1 |

## 4. Fälle (je zwei Raster)

`b_*` loop-Basissätze (`c0` = PL-Vorgabe COMPAT 0, `c1` = COMPAT 0x29: last_cell_erasure, rach_drop_k68, nco_extra_step), `x_*` loop-Sätze aus `ref/vectors_ext`, `r_<D>` Association Request aus `ul_rach` (C-TX) mit Verzögerung D, `d_<D>` dasselbe mit Datenslot/ULCTRL nach der Bindung, `f_<D>` Model-TX mit Pegel 0,8 und CFO +0,02 rad/Abtastwert (RA + Daten), `n_m<D>` zu frühes UE (D < 0, die Testbench bindet blind), `w_beyond` RA-Symbol über das Fensterende, `t_two(_p)` zwei Nutzer (Model-TX; `_p` mit Symboltabelle, die im RA-Fenster DATA führt), `m_ulmix` `ul_rach` + `ul_mix` (C-TX). Prüfungen = Einzelvergleiche von `ap28_check.py`.

| Fall | Raster | Symbole | Pakete | Prüfungen | fehlgeschlagen | Sekunden |
|---|---|---:|---:|---:|---:|---:|
| b_loop_mcs0_c0 | 128 | 972 | 75 | 495 | 0 | 33.0 |
| b_loop_mcs0_c0 | 390/391 | 972 | 75 | 495 | 0 | 112.0 |
| b_loop_mcs0_c1 | 128 | 972 | 75 | 495 | 0 | 45.7 |
| b_loop_mcs0_c1 | 390/391 | 972 | 75 | 495 | 0 | 125.7 |
| b_loop_mcs6_c0 | 128 | 468 | 39 | 279 | 0 | 34.9 |
| b_loop_mcs6_c0 | 390/391 | 468 | 39 | 279 | 0 | 129.0 |
| b_loop_mcs6_c1 | 128 | 468 | 39 | 279 | 0 | 30.9 |
| b_loop_mcs6_c1 | 390/391 | 468 | 39 | 279 | 0 | 114.8 |
| x_loop_mcs0_ext | 128 | 972 | 75 | 495 | 0 | 50.6 |
| x_loop_mcs0_ext | 390/391 | 972 | 75 | 495 | 0 | 121.2 |
| x_loop_mcs0_ta | 128 | 972 | 75 | 495 | 0 | 46.4 |
| x_loop_mcs0_ta | 390/391 | 972 | 75 | 495 | 0 | 115.2 |
| x_loop_mcs6_ch | 128 | 468 | 39 | 279 | 0 | 30.9 |
| x_loop_mcs6_ch | 390/391 | 468 | 39 | 279 | 0 | 106.2 |
| x_loop_mcs6_ext | 128 | 468 | 39 | 279 | 0 | 32.6 |
| x_loop_mcs6_ext | 390/391 | 468 | 39 | 279 | 0 | 115.7 |
| d_136 | 128 | 16 | 3 | 63 | 0 | 3.5 |
| d_136 | 390/391 | 16 | 3 | 63 | 0 | 6.8 |
| d_136_c1 | 128 | 0 | 0 | 44 | 0 | 3.0 |
| d_136_c1 | 390/391 | 0 | 0 | 44 | 0 | 13.2 |
| d_300 | 128 | 16 | 3 | 63 | 0 | 3.9 |
| d_300 | 390/391 | 16 | 3 | 63 | 0 | 11.7 |
| d_5 | 128 | 16 | 3 | 63 | 0 | 2.8 |
| d_5 | 390/391 | 16 | 3 | 63 | 0 | 13.0 |
| d_68 | 128 | 16 | 3 | 63 | 0 | 2.7 |
| d_68 | 390/391 | 16 | 3 | 63 | 0 | 13.2 |
| d_680 | 128 | 16 | 3 | 63 | 0 | 4.4 |
| d_680 | 390/391 | 16 | 3 | 63 | 0 | 9.7 |
| d_68_c1 | 128 | 0 | 0 | 44 | 0 | 4.7 |
| d_68_c1 | 390/391 | 0 | 0 | 44 | 0 | 8.6 |
| f_0 | 128 | 16 | 3 | 63 | 0 | 3.0 |
| f_0 | 390/391 | 16 | 3 | 63 | 0 | 10.8 |
| f_0_c1 | 128 | 16 | 3 | 63 | 0 | 2.6 |
| f_0_c1 | 390/391 | 16 | 3 | 63 | 0 | 7.0 |
| f_5 | 128 | 16 | 3 | 63 | 0 | 3.1 |
| f_5 | 390/391 | 16 | 3 | 63 | 0 | 9.4 |
| f_5_c1 | 128 | 16 | 3 | 63 | 0 | 2.5 |
| f_5_c1 | 390/391 | 16 | 3 | 63 | 0 | 10.7 |
| f_68 | 128 | 16 | 3 | 63 | 0 | 4.8 |
| f_68 | 390/391 | 16 | 3 | 63 | 0 | 9.0 |
| f_68_c1 | 128 | 0 | 0 | 44 | 0 | 3.5 |
| f_68_c1 | 390/391 | 0 | 0 | 44 | 0 | 11.7 |
| m_ulmix | 128 | 817 | 63 | 420 | 0 | 15.7 |
| m_ulmix | 390/391 | 817 | 63 | 420 | 0 | 56.8 |
| n_m1 | 128 | 1 | 1 | 52 | 0 | 5.0 |
| n_m1 | 390/391 | 1 | 1 | 52 | 0 | 13.0 |
| n_m100 | 128 | 1 | 1 | 52 | 0 | 2.5 |
| n_m100 | 390/391 | 1 | 1 | 52 | 0 | 8.5 |
| n_m30 | 128 | 1 | 1 | 52 | 0 | 5.0 |
| n_m30 | 390/391 | 1 | 1 | 52 | 0 | 9.1 |
| n_m5 | 128 | 1 | 1 | 52 | 0 | 2.7 |
| n_m5 | 390/391 | 1 | 1 | 52 | 0 | 7.3 |
| n_m68 | 128 | 1 | 1 | 52 | 0 | 4.9 |
| n_m68 | 390/391 | 1 | 1 | 52 | 0 | 8.3 |
| r_0 | 128 | 1 | 1 | 50 | 0 | 2.7 |
| r_0 | 390/391 | 1 | 1 | 50 | 0 | 4.7 |
| r_0_c1 | 128 | 1 | 1 | 50 | 0 | 1.7 |
| r_0_c1 | 390/391 | 1 | 1 | 50 | 0 | 4.7 |
| r_1 | 128 | 1 | 1 | 50 | 0 | 2.6 |
| r_1 | 390/391 | 1 | 1 | 50 | 0 | 4.0 |
| r_100 | 128 | 1 | 1 | 50 | 0 | 2.7 |
| r_100 | 390/391 | 1 | 1 | 50 | 0 | 3.8 |
| r_136 | 128 | 1 | 1 | 50 | 0 | 2.2 |
| r_136 | 390/391 | 1 | 1 | 50 | 0 | 4.3 |
| r_136_c1 | 128 | 0 | 0 | 44 | 0 | 2.0 |
| r_136_c1 | 390/391 | 0 | 0 | 44 | 0 | 5.0 |
| r_137 | 128 | 1 | 1 | 50 | 0 | 1.6 |
| r_137 | 390/391 | 1 | 1 | 50 | 0 | 5.9 |
| r_138 | 128 | 1 | 1 | 50 | 0 | 2.5 |
| r_138 | 390/391 | 1 | 1 | 50 | 0 | 4.4 |
| r_139 | 128 | 1 | 1 | 50 | 0 | 2.3 |
| r_139 | 390/391 | 1 | 1 | 50 | 0 | 5.3 |
| r_140 | 128 | 1 | 1 | 50 | 0 | 1.6 |
| r_140 | 390/391 | 1 | 1 | 50 | 0 | 4.3 |
| r_2 | 128 | 1 | 1 | 50 | 0 | 2.0 |
| r_2 | 390/391 | 1 | 1 | 50 | 0 | 3.8 |
| r_204 | 128 | 1 | 1 | 50 | 0 | 1.8 |
| r_204 | 390/391 | 1 | 1 | 50 | 0 | 4.8 |
| r_204_c1 | 128 | 0 | 0 | 44 | 0 | 1.4 |
| r_204_c1 | 390/391 | 0 | 0 | 44 | 0 | 5.3 |
| r_272 | 128 | 1 | 1 | 50 | 0 | 2.4 |
| r_272 | 390/391 | 1 | 1 | 50 | 0 | 4.9 |
| r_3 | 128 | 1 | 1 | 50 | 0 | 2.5 |
| r_3 | 390/391 | 1 | 1 | 50 | 0 | 5.6 |
| r_300 | 128 | 1 | 1 | 50 | 0 | 1.4 |
| r_300 | 390/391 | 1 | 1 | 50 | 0 | 3.9 |
| r_340 | 128 | 1 | 1 | 50 | 0 | 1.7 |
| r_340 | 390/391 | 1 | 1 | 50 | 0 | 5.0 |
| r_4 | 128 | 1 | 1 | 50 | 0 | 2.6 |
| r_4 | 390/391 | 1 | 1 | 50 | 0 | 6.7 |
| r_408 | 128 | 1 | 1 | 50 | 0 | 1.5 |
| r_408 | 390/391 | 1 | 1 | 50 | 0 | 5.3 |
| r_476 | 128 | 1 | 1 | 50 | 0 | 2.6 |
| r_476 | 390/391 | 1 | 1 | 50 | 0 | 5.7 |
| r_5 | 128 | 1 | 1 | 50 | 0 | 1.9 |
| r_5 | 390/391 | 1 | 1 | 50 | 0 | 3.4 |
| r_500 | 128 | 1 | 1 | 50 | 0 | 1.6 |
| r_500 | 390/391 | 1 | 1 | 50 | 0 | 4.2 |
| r_544 | 128 | 1 | 1 | 50 | 0 | 2.1 |
| r_544 | 390/391 | 1 | 1 | 50 | 0 | 5.1 |
| r_5_c1 | 128 | 1 | 1 | 50 | 0 | 1.7 |
| r_5_c1 | 390/391 | 1 | 1 | 50 | 0 | 4.9 |
| r_612 | 128 | 1 | 1 | 50 | 0 | 1.8 |
| r_612 | 390/391 | 1 | 1 | 50 | 0 | 3.8 |
| r_67 | 128 | 1 | 1 | 50 | 0 | 2.2 |
| r_67 | 390/391 | 1 | 1 | 50 | 0 | 3.9 |
| r_67_c1 | 128 | 1 | 1 | 50 | 0 | 2.0 |
| r_67_c1 | 390/391 | 1 | 1 | 50 | 0 | 5.9 |
| r_68 | 128 | 1 | 1 | 50 | 0 | 1.6 |
| r_68 | 390/391 | 1 | 1 | 50 | 0 | 3.7 |
| r_680 | 128 | 1 | 1 | 50 | 0 | 2.4 |
| r_680 | 390/391 | 1 | 1 | 50 | 0 | 5.8 |
| r_680_c1 | 128 | 0 | 0 | 44 | 0 | 2.0 |
| r_680_c1 | 390/391 | 0 | 0 | 44 | 0 | 4.5 |
| r_681 | 128 | 0 | 0 | 44 | 0 | 1.6 |
| r_681 | 390/391 | 0 | 0 | 44 | 0 | 5.6 |
| r_68_c1 | 128 | 0 | 0 | 44 | 0 | 1.6 |
| r_68_c1 | 390/391 | 0 | 0 | 44 | 0 | 3.9 |
| r_69 | 128 | 1 | 1 | 50 | 0 | 2.7 |
| r_69 | 390/391 | 1 | 1 | 50 | 0 | 4.0 |
| r_69_c1 | 128 | 1 | 1 | 50 | 0 | 1.5 |
| r_69_c1 | 390/391 | 1 | 1 | 50 | 0 | 3.8 |
| r_700 | 128 | 0 | 0 | 44 | 0 | 1.6 |
| r_700 | 390/391 | 0 | 0 | 44 | 0 | 3.8 |
| t_two | 128 | 361 | 36 | 263 | 0 | 16.5 |
| t_two | 390/391 | 361 | 36 | 263 | 0 | 56.9 |
| t_two_p | 128 | 361 | 36 | 263 | 0 | 23.9 |
| t_two_p | 390/391 | 361 | 36 | 263 | 0 | 59.6 |
| w_beyond | 128 | 30 | 4 | 70 | 0 | 13.3 |
| w_beyond | 390/391 | 30 | 4 | 70 | 0 | 51.8 |

Nicht einzeln aufgeführt: `r_6` … `r_135` (außer 67/68/69/100), alle bestanden – Gesamtzahl in K5.

## 5. UE-Regression (K17)

`hnap_rx_chain` mit `role_rx = 1` in der aus `tb/ap27/tb_ap27.v` abgeleiteten Testbench `build/gen/tb_ap28_ue.v`; Erwartungen und Prüfung mit `tb/ap27/ap27_gen.py`/`ap27_check.py` (nur gelesen). Fälle wie AP-27 ohne die PER-Sätze: 64 Läufe, 64 bestanden, 74246 Einzelprüfungen, 0 fehlgeschlagen, Raster identisch in 32 Fällen. Slots: dl_mix 59/59, dl_mcs0 4/4, dl_mcs1 4/4, dl_mcs2 4/4, dl_mcs3 4/4, dl_mcs4 4/4, dl_mcs5 4/4, dl_mcs6 4/4.

## 6. Negativproben (K18)

- erkannt: verfaelschte Erwartung: Zelle
- erkannt: verfaelschte Erwartung: Paket
- erkannt: verfaelschte Erwartung: Akquisition
- erkannt: verfaelschte Erwartung: Symbolfolge
- erkannt: verfaelschte Erwartung: ctx_valid
- erkannt: verfaelschte Erwartung: rach_timing
- erkannt: Budget-/Pruefzaehler SYM_LATE = 1
- erkannt: Budget-/Pruefzaehler JOB_NOT_OK = 1
- erkannt: Budget-/Pruefzaehler FIFO_ERR = 1
- erkannt: Budget-/Pruefzaehler RA_USER = 1
- erkannt: Budget-/Pruefzaehler TB_MIS = 1
- erkannt: Budget-/Pruefzaehler CELL_OVF = 1
- erkannt: Mutant M1_ra_fenster_nutzer erkannt (t_two_p: ap28_check t_two_p: 264 Pruefungen, 112 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Eintrag 16: ist "75343 0 49 2 1 )
- erkannt: Mutant M2_rach_timing_off1 erkannt (r_10: ap28_check r_10: 50 Pruefungen, 5 fehlgeschlagen; K_zwischen: rach_timing: Eintrag 0: ist "9" soll "10")
- erkannt: Mutant M3_k68_compat_ignoriert erkannt (r_68_c1: ap28_check r_68_c1: 45 Pruefungen, 12 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Laenge ist 1 soll 0)
- erkannt: Mutant M4_fensterende erkannt (r_681: ap28_check r_681: 45 Pruefungen, 12 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Laenge ist 1 soll 0)
- erkannt: Mutant M5_nref_gebunden erkannt (d_5: ap28_check d_5: 63 Pruefungen, 2 fehlgeschlagen; K_zwischen: NCO-Zustand (f3): Eintrag 15: ist "4294893176 13124 2" soll "4294948664 13)
- erkannt: Mutant M6_kein_soft_reset erkannt (b_loop_mcs0_c0: ap28_check b_loop_mcs0_c0: 495 Pruefungen, 147 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Eintrag 1: ist "43)
- erkannt: Mutant M7_binden_ungeprueft erkannt (n_m5: ap28_check n_m5: 54 Pruefungen, 14 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Laenge ist 16 soll 1)
- erkannt: Mutant M8_extra_step_immer erkannt (f_0_c1: ap28_check f_0_c1: 63 Pruefungen, 12 fehlgeschlagen; K_zwischen: Kontext-0-Anlage: Eintrag 0: ist "7 1586325056 13675216 5916" soll )
- erkannt: Mutant M9_paritaet_vertauscht erkannt (t_two: ap28_check t_two: 221 Pruefungen, 153 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Eintrag 2: ist "70991 7 49 2 1 1 1" )
- erkannt: Mutant M10_ulctrl_nibble erkannt (t_two: ap28_check t_two: 261 Pruefungen, 117 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Eintrag 45: ist "78539 1 32 2 1 1 1")
- erkannt: Mutant M11_ul_mcs_fest erkannt (m_ulmix: ap28_check m_ulmix: 420 Pruefungen, 270 fehlgeschlagen; K_zwischen: Backend-Auftraege: Eintrag 2: ist "4 0 2 1 0 2 0 0" soll "4 2 2)
- erkannt: Mutant M12_kein_pn_reset erkannt (b_loop_mcs6_c0: ap28_check b_loop_mcs6_c0: 279 Pruefungen, 224 fehlgeschlagen; K_zwischen: Symbolfolge (Kontext, Resets): Eintrag 1: ist "43)
- erkannt: Mutant M13_rach_endemarke_ohne_timing erkannt (r_300: ap28_check r_300: 50 Pruefungen, 3 fehlgeschlagen; K_zwischen: CFO/Endemarke: Eintrag 1: ist "2 1024" soll "2 19661824")

## 7. Synthese (informativ, kein Kriterium)

`make -C tb/ap28 synth`: Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns, nicht platziert, `hnap_rx_chain` mit allen Untermodulen (ohne Zeitbasis, Symboltabelle, Interleaver-ROM, RXQ, Register): **14943 LUT** (davon 888 als verteiltes RAM), 10053 FF, 12 DSP48, 11 RAMB36 + 9 RAMB18, WNS 1.453 ns. Zum Vergleich `hnap_rx_top` (AP-27, nur UE): 13 739 LUT, 9 067 FF, 12 DSP48, 11 RAMB36 + 9 RAMB18, WNS +1,45 ns.

## 8. OFFEN

- `hnap_rx_chain` ersetzt `hnap_rx_top` im Zusammenbau (AP-40). `hnap_rx_top.v`/`hnap_slotctl.v` bleiben als abgenommener AP-27-Stand liegen (Portliste nicht erweiterbar ohne die AP-27-Testbench zu brechen, `docs/abweichungen/ap28.md` B1); ob AP-40 `hnap_rx_top` danach löscht, entscheidet die Konsolidierung.
- Verdrahtung in AP-40: `rx_sym_start/rx_frame/rx_sf/rx_sym/rx_smp` von `hnap_timebase`, `lat_assign0/1` von `hnap_axil_regs`, `ut_user -> hnap_usertab.q_user`, `q_valid/q_mcs -> ut_valid/ut_mcs`, `ev_rach -> IRQ RACH`, Symboltabelle mit `role_ue = role_rx` (Port rx). Die Testbench bildet `lat_assign` (Latch-Punkt der BS bei RX-Symbol 28 des Vorgänger-Subframes, `LATCH_LEAD = 2`, `RX_OFFSET_SMP = 0`), USERTAB und CTX_CMD selbst nach; mit `hnap_tx_ctl`/`hnap_axil_regs` zusammen ist das erst in AP-40 geprüft.
- Verhalten der MAC beim korrigierten RA-Fall k·68 (ARCH §16 Nr. 10): die PL meldet und bindet ihn wie jeden anderen Versatz; ob `mac_bs_add_new_ue` mit `timing = 68·k` richtig umgeht, ist Sache von AP-50.
- W3 der UL-Pakete (Typ 4/5) ist 0 (kein Timing, kein RSSI je Nutzerkontext; ARCH §8.3 nennt nur RACH), `docs/abweichungen/ap28.md` B6.
- `job_drop` bei USERTAB.valid = 0 (wie `phy_bs.c:316-319`) ist umgesetzt, in den Fällen aber nicht ausgelöst (die Testbench setzt USERTAB.valid beim Binden).
- Änderung von `RX_OFFSET_SMP` im laufenden Empfang (Sprung der BS-RX-Zeitbasis) ist nicht geprüft; die Ablaufsteuerung nimmt Symbolbeginn = `t_abs − rx_smp` beim `rx_sym_start`.
- Ressourcen/Timing nur out-of-context (§7); Platzierung und Gesamtbilanz erst in AP-41.

