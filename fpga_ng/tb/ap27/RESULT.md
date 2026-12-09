# RESULT – AP-27 Empfangskette UE (`hnap_rx_top`, `hnap_slotctl`)

Erzeugt von `tb/ap27/ap27_report.py` aus dem Lauf `make -C tb/ap27 all` vom 2026-11-24 22:37 (Dauer 1194 s). Alle Zahlen sind gemessen (Dateien unter `tb/ap27/build/`); erfüllt/nicht erfüllt stammt aus den Prüfungen von `run_ap27.py`/`ap27_check.py` (Exit-Codes, Vergleiche gegen das Golden-Model und die C-Vektoren), nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (15 Kriterien, davon 0 nicht erfüllt).

Lieferumfang: `rtl/hnap_rx_top.v`, `rtl/hnap_slotctl.v` (UE-Teil); `tb/ap27/{Makefile, tb_ap27.v, ap27_gen.py, ap27_check.py, run_ap27.py, ap27_report.py, synth_ooc.tcl}`; Abweichungen `docs/abweichungen/ap27.md`.

## 1. Abnahmekriterien des Plans (PLAN §3, AP-27)

| Nr. | Plan-Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K2 | C-TX -> HDL-RX: alle Slots aller Saetze CRC-richtig und bytegleich (dl_mix 59/59, dl_mcs* je 4/4) | erfüllt | dl_mix 59/59, dl_mcs0 4/4, dl_mcs1 4/4, dl_mcs2 4/4, dl_mcs3 4/4, dl_mcs4 4/4, dl_mcs5 4/4, dl_mcs6 4/4; Slot-Pruefungen 32 (fehlgeschlagen 0), Dekoderbytes = r4: 472 Kanaele (abweichend 0) |
| K3 | Sync wird beim Einspeisen von Subframe 0/Symbol 61 gemeldet | erfüllt | 68 Akquisitionen geprueft, abweichend 0; Lage [sf, sym, rx_offset]: dl_mix [[0, 61, 68], [8, 61, 68]]; dl_mcs0 [[0, 61, 68]] ...; Meldung 10 (128) bzw. 3 (390/391) Abtastwerte nach s |
| K4 | DLCTRL, Sync-Info (80 80 6c), Broadcast-Slot (Subframe 4, Slot 2, MCS 0) richtig | erfüllt | 320 Pruefungen (DLCTRL-Klartext = s0, Zuweisungen = dl_assign, UE_DLCTRL/RAW = Model, Sync-Info = 80 80 6c, UE_SYNCINFO, Broadcast), fehlgeschlagen 0; Broadcast in dl_mix [sf, slot, ok]: [[4, 2, 1], [12, 2, 1]] |
| K5 | Zwischenwerte = Model exakt (f0...f3, m1...m5 mit denselben Schalterstellungen wie das RTL) | erfüllt | 322092 Vergleiche in 204 Laeufen, abweichend 0; je Raster: 18154 Sync-Auswertungen, 695 Akquisitionen, 330377 Symbole, 26552 Kanaele/Pakete |
| K6 | CFO +-0,04 rad/Abtastwert, SNR 30 dB: >= 1000 Slots je MCS, PER(HDL) = PER(Model), PER(Model) <= PER(C) + 0,005 | erfüllt | 14 Kanalpunkte (MCS x CFO-Vorzeichen), 16870 Slots, kleinste Zahl je Punkt 1205; Fehler HDL 0, Model 0, C 0; groesstes PER(Model) - PER(C) = 0.0000 |
| K7 | keine Symbolverarbeitung und kein DLCTRL-Interrupt zwischen resync_arm und Akquisition | erfüllt | 1594 Pruefungen in 204 Laeufen (Re-Sync-Start = resync_arm der Zeitbasis, Zaehler RESYNC_SYM/RESYNC_DLC), fehlgeschlagen 0 |
| K8 | ausbleibende Praeambel -> SYNC_LOSS, Suche laeuft weiter | erfüllt | SYNC_LOSS/SYNC_GAIN je Raster [(1, 2), (1, 2)] (Soll 1/2: Verlust in Frame 1, Wiedergewinn in Frame 2); G/L-Folge = Regel auf Model-Daten: 4 Vergleiche, abweichend 0; uebrige Laeufe ohne SYNC_LOSS: 404/404 |
| K9 | keine Budget-Assertion bei 128 Takten je Abtastwert | erfüllt | 128: 1326 Pruefungen, fehlgeschlagen 0; 390/391: 1326 / 0; max. Rueckstand Akquisition (10, 3), Symbol (25, 8) Abtastwerte (128/390), Entzerrer 2266 Takte, Kanalschaetzung 3220 Takte, Paket (117, 38) Abtastwerte nach Kanalende |

## 2. Regeln aus PLAN §1 und Zusatzprüfungen

| Nr. | Prüfung | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Vektorbestand (PLAN §1 Regel 7): Vektorbestand unveraendert (ref/vectors, ref/vectors_ext), PER-Saetze erzeugt und geprueft | erfüllt | vectors 238 Dateien rc=0, vectors_ext 538 Dateien rc=0, per rc=0 |
| K1 | drei Werkzeugstufen (Regel 4): drei Werkzeugstufen (iverilog -Wall, verilator --lint-only -Wall, xvlog) | erfüllt | hnap_rx_top+slotctl: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK; slotctl allein: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK; tb_ap27 (--tb): HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK |
| K10 | Strobe-Vertrag (Regel 5): Strobe-Vertrag: 128 fest und 390/391 im Wechsel liefern identische Ausgaben (je Kategorie) | erfüllt | 102 von 102 Faellen identisch |
| K11 | Epochenbefehl / Zeitbasis (N5): Epochenbefehl (48 bit, Akzeptanzindex + 1): RX-Zeitbasis steht an jedem Fensterende auf (sf, sym, 67) | erfüllt | 612 Pruefungen, fehlgeschlagen 0 |
| K12 | Negativproben (Regel 3: selbstpruefend): Negativproben: verfaelschte Erwartung, Budget-Zaehler und RTL-Mutanten werden erkannt | erfüllt | 15 von 15 erkannt |
| LAUF | Laeufe vollstaendig: alle Laeufe regulaer beendet, Einspeisung deckungsgleich mit t_abs | erfüllt | 204 von 204 Laeufen (102 Faelle x 2 Raster) |
| GEN | Erwartungen aus dem Model: Erwartungen aus dem Golden-Model erzeugt (ap27_gen.py) | erfüllt | 102 Faelle, Fehler: [] |

## 3. Paketfehlerrate (K6)

Kanal-Sätze `ref/gen_vectors_ext.sh per build/per 5` (Verzögerung 17, CFO ±0,04 rad/Abtastwert, SNR 30 dB, 63 Subframes, 5 Seeds je Kanalpunkt). Fehler = Slot nach Subframe 0 nicht CRC-richtig oder Nutzbytes ≠ `s1_fecin_bytes` (oder nicht dekodiert). C = `r5_result.txt` des Harness.

| Kanalpunkt | Sätze | Slots | Fehler HDL | Fehler Model | Fehler C | PER(HDL) | PER(Model) | PER(C) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MCS 0, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 0, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 1, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 1, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 2, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 2, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 3, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 3, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 4, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 4, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 5, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 5, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 6, CFO −0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |
| MCS 6, CFO +0,04 | 5 | 1205 | 0 | 0 | 0 | 0.0000 | 0.0000 | 0.0000 |

## 4. Zeitverhalten (K9), gemessen über alle Läufe

| Größe | 128 Takte/Abtastwert | 390/391 |
|---|---:|---:|
| Akquisition gemeldet nach s (Abtastwerte; Grenze < 68) | 10 | 3 |
| Entzerrer fertig nach Fensterende (Abtastwerte; Grenze < 68 = vor dem nächsten Symbol) | 25 | 8 |
| Entzerrer je Symbol (Takte, Auftrag -> done) | 2266 | 2266 |
| acq -> Kanalschätzung fertig (Takte, inkl. 64 Takte S1-Fenster) | 3220 | 3220 |
| Paket fertig nach Ende des Kanals (Abtastwerte; Grenze < 15 · 68) | 117 | 38 |
| Fensterende geschrieben -> Entzerrer fertig (Takte) | 3211 | 3211 |
| Rückstand beim Laden eines Symbolfensters (Abtastwerte) | 0 | 0 |

## 5. Fälle (je zwei Raster)

`b_*` Basissätze `ref/vectors` (c0 = PL-Vorgabe COMPAT 0, c1 = COMPAT.last_cell_erasure + nco_extra_step), `l_dl_mix` SYNC_LOSS-Satz, `x_*` Kanal-Sätze `ref/vectors_ext/dlch_*`, `p_*` PER-Sätze. Prüfungen = Einzelvergleiche von `ap27_check.py` (Ebene B + Ebene A + Budget), Zeit = Simulationsdauer.

| Fall | Raster | Prüfungen | fehlgeschlagen | Symbole | Pakete | Akquisitionen | Slots ok/gesendet | Sekunden |
|---|---|---:|---:|---:|---:|---:|---|---:|
| b_dl_mcs0_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 1 |
| b_dl_mcs0_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs0_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs0_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 7 |
| b_dl_mcs1_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs1_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 6 |
| b_dl_mcs1_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs1_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 5 |
| b_dl_mcs2_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 1 |
| b_dl_mcs2_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs2_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs2_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 6 |
| b_dl_mcs3_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs3_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs3_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs3_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs4_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs4_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 7 |
| b_dl_mcs4_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs4_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs5_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs5_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 6 |
| b_dl_mcs5_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 3 |
| b_dl_mcs5_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 6 |
| b_dl_mcs6_c0 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 2 |
| b_dl_mcs6_c0 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mcs6_c1 | 128 | 91 | 0 | 66 | 6 | 1 | 4/4 | 2 |
| b_dl_mcs6_c1 | 390/391 | 91 | 0 | 66 | 6 | 1 | 4/4 | 4 |
| b_dl_mix_c0 | 128 | 615 | 0 | 948 | 76 | 2 | 59/59 | 17 |
| b_dl_mix_c0 | 390/391 | 615 | 0 | 948 | 76 | 2 | 59/59 | 35 |
| b_dl_mix_c1 | 128 | 615 | 0 | 948 | 76 | 2 | 59/59 | 9 |
| b_dl_mix_c1 | 390/391 | 615 | 0 | 948 | 76 | 2 | 59/59 | 32 |
| l_dl_mix | 128 | 740 | 0 | 1446 | 116 | 3 | – | 23 |
| l_dl_mix | 390/391 | 740 | 0 | 1446 | 116 | 3 | – | 57 |
| p_per_mcs0_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 56 |
| p_per_mcs0_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 51 |
| p_per_mcs0_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs0_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 54 |
| p_per_mcs0_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 46 |
| p_per_mcs0_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs0_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 55 |
| p_per_mcs0_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs0_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs0_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs1_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 49 |
| p_per_mcs1_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 40 |
| p_per_mcs1_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs1_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 44 |
| p_per_mcs1_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs1_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 54 |
| p_per_mcs1_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs1_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs1_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs1_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs2_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 43 |
| p_per_mcs2_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs2_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs2_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 57 |
| p_per_mcs2_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs2_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 52 |
| p_per_mcs2_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs2_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs2_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs2_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs3_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs3_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 39 |
| p_per_mcs3_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs3_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 63 |
| p_per_mcs3_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 45 |
| p_per_mcs3_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 61 |
| p_per_mcs3_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 56 |
| p_per_mcs3_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 57 |
| p_per_mcs3_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 58 |
| p_per_mcs3_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 49 |
| p_per_mcs4_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 53 |
| p_per_mcs4_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs4_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs4_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 35 |
| p_per_mcs4_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs4_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs4_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 44 |
| p_per_mcs4_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 43 |
| p_per_mcs4_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 46 |
| p_per_mcs4_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs5_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 49 |
| p_per_mcs5_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 37 |
| p_per_mcs5_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 43 |
| p_per_mcs5_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs5_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 60 |
| p_per_mcs5_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs5_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs5_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 48 |
| p_per_mcs5_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 47 |
| p_per_mcs5_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 52 |
| p_per_mcs6_cfon_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 55 |
| p_per_mcs6_cfon_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs6_cfon_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 50 |
| p_per_mcs6_cfon_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 59 |
| p_per_mcs6_cfon_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 42 |
| p_per_mcs6_cfop_s1 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 40 |
| p_per_mcs6_cfop_s2 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| p_per_mcs6_cfop_s3 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 39 |
| p_per_mcs6_cfop_s4 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 52 |
| p_per_mcs6_cfop_s5 | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 65 |
| x_dlch_mcs0_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| x_dlch_mcs0_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 105 |
| x_dlch_mcs0_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 45 |
| x_dlch_mcs0_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 128 |
| x_dlch_mcs1_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 44 |
| x_dlch_mcs1_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 127 |
| x_dlch_mcs1_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 49 |
| x_dlch_mcs1_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 142 |
| x_dlch_mcs2_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 52 |
| x_dlch_mcs2_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 130 |
| x_dlch_mcs2_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 45 |
| x_dlch_mcs2_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 157 |
| x_dlch_mcs3_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 51 |
| x_dlch_mcs3_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 133 |
| x_dlch_mcs3_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 41 |
| x_dlch_mcs3_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 146 |
| x_dlch_mcs4_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 69 |
| x_dlch_mcs4_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 109 |
| x_dlch_mcs4_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 37 |
| x_dlch_mcs4_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 125 |
| x_dlch_mcs5_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 49 |
| x_dlch_mcs5_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 101 |
| x_dlch_mcs5_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 51 |
| x_dlch_mcs5_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 102 |
| x_dlch_mcs6_cfon | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 57 |
| x_dlch_mcs6_cfon | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 90 |
| x_dlch_mcs6_cfop | 128 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 60 |
| x_dlch_mcs6_cfop | 390/391 | 2376 | 0 | 3871 | 311 | 8 | 241/241 | 97 |
| x_dlch_mix | 128 | 615 | 0 | 947 | 76 | 2 | 59/59 | 13 |
| x_dlch_mix | 390/391 | 615 | 0 | 947 | 76 | 2 | 59/59 | 32 |

PER-Sätze: 140 Läufe (je Satz beide Raster; in der Tabelle nur 128 aufgeführt, Raster-Gleichheit in K10).

## 6. Negativproben (K12)

- erkannt: verfaelschte Erwartung: Zelle
- erkannt: verfaelschte Erwartung: Paket
- erkannt: verfaelschte Erwartung: Sync
- erkannt: verfaelschte Erwartung: Auftrag
- erkannt: Budget-Zaehler SYM_LATE = 1
- erkannt: Budget-Zaehler JOB_NOT_OK = 1
- erkannt: Budget-Zaehler CELL_OVF = 1
- erkannt: Budget-Zaehler RESYNC_DLC = 1
- erkannt: Mutant M1_kein_cfo_filter erkannt (x_dlch_mcs0_cfop: ap27_check x_dlch_mcs0_cfop: 2369 Pruefungen, 1081 fehlgeschlagen; K_zwischen: Suchstarts: Eintrag 1: )
- erkannt: Mutant M2_pilot_aus erkannt (b_dl_mcs0_c0: ap27_check b_dl_mcs0_c0: 91 Pruefungen, 16 fehlgeschlagen; K_zwischen: Symbolfolge: Eintrag 0: ist "4283 0)
- erkannt: Mutant M3_kein_sync_loss erkannt (l_dl_mix: ap27_check l_dl_mix: 740 Pruefungen, 1 fehlgeschlagen; K_sync_loss: SYNC_LOSS: Laenge ist 0 soll 1)
- erkannt: Mutant M4_extra_step_immer erkannt (x_dlch_mcs0_cfop: ap27_check x_dlch_mcs0_cfop: 2376 Pruefungen, 1246 fehlgeschlagen; K_zwischen: Suchstarts: Eintrag 1: )
- erkannt: Mutant M5_pilotzellen_im_kanal erkannt (b_dl_mcs0_c0: ap27_check b_dl_mcs0_c0: 63 Pruefungen, 22 fehlgeschlagen; K_zwischen: Backend-Auftraege: Eintrag 2: ist ")
- erkannt: Mutant M6_divu_n_nur_chest erkannt (b_dl_mcs0_c0: ap27_check b_dl_mcs0_c0: 91 Pruefungen, 8 fehlgeschlagen; K_zwischen: Zellen (f2): Eintrag 0: ist "0 32767)
- erkannt: Mutant M7_resync_start_n erkannt (b_dl_mix_c0: ap27_check b_dl_mix_c0: 615 Pruefungen, 3 fehlgeschlagen; K_zwischen: Sync-Auswertungen (f0): Eintrag 68: i)

## 7. Synthese (informativ, kein Kriterium)

`make -C tb/ap27 synth`: Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns, nicht platziert, `hnap_rx_top` mit allen Untermodulen (ohne Zeitbasis, Symboltabelle, Interleaver-ROM, RXQ, Register): **13739 LUT** (davon 789 als verteiltes RAM), 9067 FF, 12 DSP48, 11 RAMB36 + 9 RAMB18, WNS 1.453 ns. ARCH §7 schätzt für dieselben Gruppen (Ringpuffer/Lader/NCO/Sync, CORDIC/Dividierer/Kanalschätzung, Entzerrer/Kontexte/Zellen-FIFO, Demapper/Softbuf, Viterbi, Descrambler/CRC) zusammen ≈ 7 300 LUT / 7 600 FF / 15 DSP / 12 RAMB36 (ohne die RX-FFT); die LUT liegen fast doppelt so hoch (die Einzelpakete AP-24…26 meldeten das schon je Modul).

## 8. OFFEN

- BS-Teil von `hnap_slotctl` (RA-Fenster, gebundene Kontexte, UL-Slots, Soft-/PN-Reset) gehört zu AP-28; `hnap_rx_top` hat nur den UE-Ablauf.
- Schreib-Arbiter der RXQ (weitere Erzeuger TRACE, Sync-Ereignis-Paket type 7) und die Verdrahtung der Register, Zähler und Interrupts (`hnap_axil_regs`) sind Sache von AP-40; die Signale liegen als Ports an.
- UE_ID.mcs_dl ist ein einziges Register; die Referenz-Sätze ändern die MCS je Slot. Die Testbench legt die MCS je Slot aus `dl_assign.txt` an (wie die Software es je DLCTRL tun müsste). Wie die PS das zeitgerecht schreibt (Abtastzeitpunkt = Auftrag beim ersten Symbol des Slots), ist für AP-50 offen (docs/abweichungen/ap27.md A6).
- SYNC_LOSS-Frist (n47 + 1088, Meldung spätestens bei n47 + 1156) ist eine Festlegung dieses Pakets; die Referenz kennt keinen Sync-Verlust (A5).
- Ressourcen/Timing des Verbunds nur out-of-context synthetisiert (§7); Platzierung und Gesamtbilanz erst in AP-41.
- Iverilog-Simulation des Verbunds wurde nicht gefahren (nur Lint); simuliert wird mit Verilator (ARCH §6).

