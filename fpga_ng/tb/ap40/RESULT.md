# AP-40 – `hnap_top` und Systemschleifen – Protokoll

Erzeugt von `tb/ap40/ap40_report.py` aus dem Lauf `make -C tb/ap40 all` vom 2026-11-24 23:15, Laufzeit 1457 s (Abschnitt 5 nach `make -C tb/ap40 synth` um 23:56 mit `ap40_report.py` neu geschrieben). Alle Zahlen sind in diesem Lauf gemessen (Mitschriften `tb/ap40/build/run/*.log`, Zusammenfassung `build/summary.json`); erfüllt/nicht erfüllt stammt aus den Prüfungen von `run_ap40.py`/`ap40_check.py`, nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (49 Einzelprüfungen, davon 0 nicht erfüllt).

Lieferumfang: `rtl/hnap_core.v` (Kern in der clk-Domäne), `rtl/hnap_top.v` (Kern + Plattformrand: Ratenwandler, Async-FIFOs, l_clk-Logik, Messregister), `tb/common/chan_model.{h,cpp}` (Kanalmodell), `tb/ap40/{Makefile, build.sh, tb_ap40_core.v, tb_ap40_top.v, ap40_main.cpp, ap40_check.py, run_ap40.py, ap40_report.py, synth_ooc.tcl}`, Abweichungen `docs/abweichungen/ap40.md`.

## 1. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |
|---|---|---|---|---|
| K1 | PLAN Nr. 1 | HDL-BS ↔ HDL-UE (zwei Instanzen, Rolle 0/1) über Register-Stimuli: Sync → RA → Bindung → Daten beider Richtungen für MCS 0…6 ohne CRC-Fehler bei 35 dB SNR (≥ 64 Subframes je MCS und Richtung); `rach_timing` = eingestellte Verzögerung; Timing Advance ≠ 0 geübt: nach Übernahme von TA = d trifft der UL im BS-Raster ein (Pilot-Fit-Steigung \|p1\| < 0,02 rad je Träger), mit TA = 0 und derselben Verzögerung nicht – weist das Vorzeichen nach | erfüllt | ✔ **k1_laeufe_fehlerfrei**: Laeufe 7, fehlerhaft []<br>✔ **k1_64_subframes_je_mcs_richtung**: MCS: (DL-Subframes, UL-Subframes) [(0, 70, 70), (1, 70, 70), (2, 70, 70), (3, 70, 70), (4, 70, 70), (5, 70, 70), (6, 70, 70)]<br>✔ **k1_ohne_crc_fehler_35db**: MCS: DL richtig/gesendet, UL richtig/gesendet [(0, 271, 271, 262, 262), (1, 271, 271, 262, 262), (2, 271, 271, 262, 262), (3, 271, 271, 262, 262), (4, 271, 271, 262, 262), (5, 271, 271, 262, 262), (6, 271, 271, 262, 262)]<br>✔ **k1_rach_timing_gleich_verzoegerung**: MCS: (rach_timing, 2*D) [(0, 6, 6.0), (1, 10, 10.0), (2, 4, 4.0), (3, 14, 14.0), (4, 20, 20.0), (5, 26, 26.0), (6, 40, 40.0)]<br>✔ **k1_ta_ul_im_bs_raster**: max \|p1\| [rad/Traeger] mit TA = rach_timing: [(0, 0.00034), (1, 0.00047), (2, 0.00045), (3, 0.00043), (4, 0.00069), (5, 0.00034), (6, 0.00034)]<br>✔ **k1_ta0_nicht_im_raster_vorzeichen**: gleiche Verzoegerung D=2: TA=4 -> p1 max 0.00045 rad; TA=0 -> p1 min/mittel 0.3924/-0.3927 rad (Soll fuer 4 Abtastwerte zu spaet: -0.3927); Laeufe ok: True |
| K2 | PLAN Nr. 2 | Gekreuzte Rollen in **einer** Instanz über `hnap_loop`: BS-TX → UE-RX und UE-TX → BS-RX | erfüllt | ✔ **k2_bs_tx_ue_rx**: MCS 0..6 ueber hnap_loop alle DL-Kanaele bytegleich: True; (MCS, LOOP_DELAY, LAT_LOOP) [(0, 1, 1), (1, 5, 5), (2, 68, 68), (3, 37, 37), (4, 300, 300), (5, 1000, 1000), (6, 4095, 4095)]<br>✔ **k2_ue_tx_bs_rx**: RA ueber hnap_loop (RX_OFFSET_SMP = -2312): (LOOP_DELAY, rach_timing je Burst) [(1, [1, 1, 1]), (7, [7, 7, 7]), (68, [68, 68, 68]), (136, [136, 136, 136]), (300, [300, 300, 300])]; Laeufe ok: True |
| K3 | PLAN Nr. 3 | Ereignisfolge von `loop_mcs0/6` reproduziert (Sync, RACH, Assoziation in denselben Subframes wie `events.txt`) | erfüllt | ✔ **k3_ereignisfolge_loop_mcs0**: (Frame rel., Subframe) PL {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}, events.txt {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}; rach_timing PL 0 / Ref 0, TA PL 0 / Ref 0, userid 2<br>✔ **k3_ereignisfolge_loop_mcs6**: (Frame rel., Subframe) PL {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}, events.txt {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}; rach_timing PL 0 / Ref 0, TA PL 0 / Ref 0, userid 2 |
| K4 | PLAN Nr. 4 | Ratenwandler in der Schleife (×8 → ÷8): gleiche Bytes; gemessene Gruppenlaufzeit steht in `LAT_LOOP` | erfüllt | ✔ **lat_loop_bezug**: LAT_LOOP (DAC -> ADC, 160 Takte) = 18 -> UL_OFFSET_SMP = RX_OFFSET_SMP = 18 fuer die Laeufe mit zwei hnap_top<br>✔ **k4_ratenwandler_gleiche_bytes**: hnap_top (x8 -> DAC -> ADC -> /8), MCS 0..6: alle DL-Kanaele bytegleich zu den gesendeten (wie ueber hnap_loop, K2); fehlerhaft []<br>✔ **k4_lat_loop_gleich_gemessener_laufzeit**: (MCS, LAT_LOOP, Kreuzkorrelation TX->RX 256 kS/s) [(0, 18, 18), (1, 18, 18), (2, 18, 18), (3, 18, 18), (4, 18, 18), (5, 18, 18), (6, 18, 18)]<br>✔ **k4_bs_ue_mit_ratenwandlern**: zwei hnap_top, UL/RX_OFFSET_SMP = LAT_LOOP = 18: (MCS, DL-Sf, UL-Sf, rach_timing, 2*D, max\|p1\|) [(0, 70, 70, 6, 6.0, 0.00036), (1, 70, 70, 10, 10.0, 0.00044), (2, 70, 70, 4, 4.0, 0.00038), (3, 70, 70, 14, 14.0, 0.00067), (4, 70, 70, 20, 20.0, 0.00048), (5, 70, 70, 26, 26.0, 0.00033), (6, 70, 70, 40, 40.0, 0.00059)]; fehlerhaft []<br>✔ **k4_ue_tx_bs_rx_mit_ratenwandlern**: RA ueber DAC -> ADC (RX_OFFSET_SMP = -2312): rach_timing [18, 18] = LAT_LOOP der Gegenrichtung 18 |
| K5 | PLAN Nr. 5 | Läufe mit 128 und 390/391 Takten je Abtastwert liefern identische RXQ-Inhalte (ohne Ratenwandler; mit Ratenwandler 160 und 390/391) | erfüllt | ✔ **k5_128_390_gleiche_rxq**: ohne Ratenwandler: 10 Paare, RXQ (alle Worte beider Instanzen) gleich: [True, True, True, True, True, True, True, True, True, True]; 390-Laeufe fehlerhaft []<br>✔ **k5_160_390_gleiche_rxq_mit_ratenwandlern**: mit Ratenwandler: 10 Paare, RXQ gleich: [True, True, True, True, True, True, True, True, True, True]; 390-Laeufe fehlerhaft [] |
| KW | PLAN [Stufe 1] | W2 (zwei `hnap_symtab`, Fensterschreiben an beide), W3 (`SYNC_THR`), Fensterdekodierung mit Antwort auf die Lücken des Adressraums, `HNAP_DBG = 0` | erfüllt | ✔ **w2_symtab_beide_instanzen_fenster**: Lauf kw_window_symtab: ok<br>✔ **w3_sync_thr**: Lauf kw_sync_thr: ok<br>✔ **hnap_dbg_0_kern**: HNAP_DBG = 0: BS <-> UE MCS 3 DL 47/47, UL 46/46, Fenster FEC/RING als Luecke beantwortet, FEATURES 0x03: ok |
| K0 | Regel 1/7 | Vektorbestand (Prüfsummen) und HNAP-Quellbaum unverändert | erfüllt | ✔ **vektorbestand**: vectors 238 Dateien rc=0, vectors_ext 538 Dateien rc=0<br>✔ **hnap_quellbaum_unveraendert**: rc=0, Zeilen=0 |
| K11 | Regel 4 | drei Werkzeugstufen (iverilog, Verilator, xvlog) für `hnap_core`, `hnap_top` und die Testbench-Hüllen; Kompilate | erfüllt | ✔ **lint_hnap_core**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **lint_hnap_top**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **lint_tb_ap40_core**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **lint_tb_ap40_top**: HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK<br>✔ **kompilat_kern**: rc=0<br>✔ **kompilat_top**: rc=0<br>✔ **kompilat_kern_hnap_dbg_0**: rc=0 |
| R6 | Regel 6 | Budget: kein FIFO-Über-/Unterlauf, keine Stufe zu spät (`ERR_STATUS.budget` = 0) in allen Läufen | erfüllt | ✔ **budget_alle_laeufe**: Laeufe 62, ERR_STATUS.budget/FIFO-Fehler: [] |
| K12 | Regel 3 | Gegenproben: verfälschte Mitschriften/Sollwerte und RTL-Mutanten von `hnap_core`/`hnap_top` werden erkannt | erfüllt | ✔ **mutant_M1**: Epoche des PL-Sync nicht an die Zeitbasis: lauf_beendet, assoc_request, bind, ue_assoc, broadcast<br>✔ **mutant_M2**: gelatchte Zuweisungen an die Empfangskette mit vertauschter Paritaet: ul_alle_bytegleich<br>✔ **mutant_M3**: DLCTRL ohne UE_ID.associated (userid 0 = unbelegt): i1_cnt_late, dl_alle_bytegleich<br>✔ **mutant_M4**: SYMTAB nur an die Empfangs-Instanz geschrieben: dl_alle_bytegleich, dlctrl_syncinfo<br>✔ **mutant_M5**: Luecken des Adressraums nicht beantwortet: i0_axi_slverr, fenster_luecken<br>✔ **mutant_M6**: LAT_LOOP um 1 verschoben: lat_loop<br>✔ **mutant_M7**: SYNC_THR-Vorgabecode nicht auf die Model-Konstante: sync_thr_umrechnung<br>✔ **mutant_M8**: gekreuzt UE-TX/BS-RX: Sendefreigabe wartet auf eine Epoche: lauf_beendet, ra_alle_erkannt, bind_ctx_valid<br>✔ **mutant_M9**: DLCTRL nicht an die Sendekette: ul_alle_bytegleich<br>✔ **mutant_M10**: ADC-Daten nicht aus den 12 Datenbits: lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop<br>✔ **mutant_M11**: DAC: I aus dem Q-Feld: lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop<br>✔ **mutant_M12**: STAT_LCLK_HZ mit halber Torzeit: stat_lclk_hz<br>✔ **mutant_M13**: STAT_STROBE: Phase aus dem falschen Zaehler: stat_strobe<br>✔ **pruefer_nutzbyte**: erkannt in ['ul_alle_bytegleich']<br>✔ **pruefer_paket_fehlt**: erkannt in ['dl_alle_bytegleich']<br>✔ **pruefer_rach_soll**: erkannt in ['rach_timing']<br>✔ **pruefer_budget**: erkannt in ['i0_err_budget']<br>✔ **pruefer_sollwerte_verfaelscht**: erkannt in ['dl_alle_bytegleich', 'ul_alle_bytegleich']<br>✔ **pruefer_p1_schranke**: p1_max 0.0225 rad (Schranke 0,02) |

## 2. Läufe

Kern = zwei `hnap_core` mit Kanal bei 256 kS/s (Strobe-Raster 128 fest bzw. 390/391 im Wechsel); top = `hnap_top` mit Ratenwandlern, Async-FIFOs und l_clk (160 Takte je Abtastwert: l_clk 20 MHz, 390,625: l_clk 8,192 MHz, clk immer 100 MHz). sys = BS (Instanz 0, ROLE 0) gegen UE (Instanz 1, ROLE 3); xbu = gekreuzt BS-TX/UE-RX, xub = gekreuzt UE-TX/BS-RX in einer Instanz (Kern: `hnap_loop`, top: DAC -> ADC). D = Verzögerung je Richtung in Abtastwerten 256 kS/s, SNR bezogen auf ein voll belegtes Symbol (8196² I16², `chan_model`), CFO in rad je Abtastwert (DL +, UL −).

| Lauf | Modus | Szen. | MCS | D / LOOP_DELAY | CFO | SNR | Takte/Abt. | DL richtig/gesendet | UL richtig/gesendet | Subframes DL/UL | rach_timing | LAT_LOOP | max \|p1\| rad | Sekunden | Ergebnis |
|---|---|---|---:|---:|---:|---:|---:|---|---|---|---|---:|---:|---:|---|
| k1_c128_m0 | core | sys | 0 | 3.0 | 0.02 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 6 |  | 0.00034 | 254.6 | ok |
| k1_c128_m1 | core | sys | 1 | 5.0 | -0.02 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 10 |  | 0.00047 | 261.9 | ok |
| k1_c128_m2 | core | sys | 2 | 2.0 | 0.012 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 4 |  | 0.00045 | 267.8 | ok |
| k1_c128_m3 | core | sys | 3 | 7.0 | -0.012 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 14 |  | 0.00043 | 220.2 | ok |
| k1_c128_m4 | core | sys | 4 | 10.0 | 0.008 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 20 |  | 0.00069 | 226.6 | ok |
| k1_c128_m5 | core | sys | 5 | 13.0 | -0.008 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 26 |  | 0.00034 | 267.6 | ok |
| k1_c128_m6 | core | sys | 6 | 20.0 | 0.005 | 35.0 | 128 | 271/271 | 262/262 | 70/70 | 40 |  | 0.00034 | 283.4 | ok |
| k1_ta0_m2 | core | sys | 2 | 2.0 | 0.012 | 35.0 | 128 | 78/78 | 75/76 | 20/20 | 4 |  | 0.39286 | 83.9 | ok |
| k2_xbu_c128_m0 | core | xbu | 0 | 1 |  |  | 128 | 117/117 | / | / |  | 1 |  | 125.1 | ok |
| k2_xbu_c128_m1 | core | xbu | 1 | 5 |  |  | 128 | 117/117 | / | / |  | 5 |  | 114.5 | ok |
| k2_xbu_c128_m2 | core | xbu | 2 | 68 |  |  | 128 | 117/117 | / | / |  | 68 |  | 116.0 | ok |
| k2_xbu_c128_m3 | core | xbu | 3 | 37 |  |  | 128 | 117/117 | / | / |  | 37 |  | 113.2 | ok |
| k2_xbu_c128_m4 | core | xbu | 4 | 300 |  |  | 128 | 116/116 | / | / |  | 300 |  | 121.3 | ok |
| k2_xbu_c128_m5 | core | xbu | 5 | 1000 |  |  | 128 | 116/116 | / | / |  | 1000 |  | 113.0 | ok |
| k2_xbu_c128_m6 | core | xbu | 6 | 4095 |  |  | 128 | 116/116 | / | / |  | 4095 |  | 121.5 | ok |
| k2_xub_c128_d1 | core | xub |  | 1 |  |  | 128 | / | / | / | [1, 1, 1] |  |  | 87.4 | ok |
| k2_xub_c128_d136 | core | xub |  | 136 |  |  | 128 | / | / | / | [136, 136, 136] |  |  | 103.8 | ok |
| k2_xub_c128_d300 | core | xub |  | 300 |  |  | 128 | / | / | / | [300, 300, 300] |  |  | 103.6 | ok |
| k2_xub_c128_d68 | core | xub |  | 68 |  |  | 128 | / | / | / | [68, 68, 68] |  |  | 77.3 | ok |
| k2_xub_c128_d7 | core | xub |  | 7 |  |  | 128 | / | / | / | [7, 7, 7] |  |  | 93.2 | ok |
| k3_loop_m0 | core | sys | 0 | 1.0 | 0.0 | 300.0 | 128 | 31/31 | 30/30 | 8/8 | 0 |  | 0.00000 | 62.0 | ok |
| k3_loop_m6 | core | sys | 6 | 1.0 | 0.0 | 300.0 | 128 | 31/31 | 30/30 | 8/8 | 0 |  | 0.00000 | 70.0 | ok |
| k4_lb2_t160_m0 | top | xbu | 0 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 131.0 | ok |
| k4_lb2_t160_m1 | top | xbu | 1 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 161.3 | ok |
| k4_lb2_t160_m2 | top | xbu | 2 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 146.0 | ok |
| k4_lb2_t160_m3 | top | xbu | 3 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 154.8 | ok |
| k4_lb2_t160_m4 | top | xbu | 4 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 156.6 | ok |
| k4_lb2_t160_m5 | top | xbu | 5 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 122.5 | ok |
| k4_lb2_t160_m6 | top | xbu | 6 | 0 |  |  | 160 | 78/78 | / | / |  | 18 |  | 101.2 | ok |
| k4_lbub_t160 | top | xub |  | 0 |  |  | 160 | / | / | / | [18, 18] |  |  | 87.9 | ok |
| k4_t160_m0 | top | sys | 0 | 3.0 | 0.02 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 6 |  | 0.00036 | 236.8 | ok |
| k4_t160_m1 | top | sys | 1 | 5.0 | -0.02 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 10 |  | 0.00044 | 261.2 | ok |
| k4_t160_m2 | top | sys | 2 | 2.0 | 0.012 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 4 |  | 0.00038 | 240.5 | ok |
| k4_t160_m3 | top | sys | 3 | 7.0 | -0.012 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 14 |  | 0.00067 | 215.1 | ok |
| k4_t160_m4 | top | sys | 4 | 10.0 | 0.008 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 20 |  | 0.00048 | 266.4 | ok |
| k4_t160_m5 | top | sys | 5 | 13.0 | -0.008 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 26 |  | 0.00033 | 310.8 | ok |
| k4_t160_m6 | top | sys | 6 | 20.0 | 0.005 | 35.0 | 160 | 271/271 | 262/262 | 70/70 | 40 |  | 0.00059 | 210.8 | ok |
| k5_c390_m0 | core | sys | 0 | 3.0 | 0.02 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 6 |  | 0.00034 | 649.9 | ok |
| k5_c390_m1 | core | sys | 1 | 5.0 | -0.02 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 10 |  | 0.00047 | 665.8 | ok |
| k5_c390_m2 | core | sys | 2 | 2.0 | 0.012 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 4 |  | 0.00045 | 665.8 | ok |
| k5_c390_m3 | core | sys | 3 | 7.0 | -0.012 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 14 |  | 0.00043 | 645.7 | ok |
| k5_c390_m4 | core | sys | 4 | 10.0 | 0.008 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 20 |  | 0.00069 | 626.0 | ok |
| k5_c390_m5 | core | sys | 5 | 13.0 | -0.008 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 26 |  | 0.00034 | 680.9 | ok |
| k5_c390_m6 | core | sys | 6 | 20.0 | 0.005 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 40 |  | 0.00034 | 651.0 | ok |
| k5_lb2_t390_m0 | top | xbu | 0 | 0 |  |  | 390 | 78/78 | / | / |  | 18 |  | 248.8 | ok |
| k5_lb2_t390_m3 | top | xbu | 3 | 0 |  |  | 390 | 78/78 | / | / |  | 18 |  | 237.4 | ok |
| k5_lb2_t390_m6 | top | xbu | 6 | 0 |  |  | 390 | 78/78 | / | / |  | 18 |  | 198.3 | ok |
| k5_t390_m0 | top | sys | 0 | 3.0 | 0.02 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 6 |  | 0.00036 | 541.7 | ok |
| k5_t390_m1 | top | sys | 1 | 5.0 | -0.02 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 10 |  | 0.00044 | 523.8 | ok |
| k5_t390_m2 | top | sys | 2 | 2.0 | 0.012 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 4 |  | 0.00038 | 543.5 | ok |
| k5_t390_m3 | top | sys | 3 | 7.0 | -0.012 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 14 |  | 0.00067 | 503.6 | ok |
| k5_t390_m4 | top | sys | 4 | 10.0 | 0.008 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 20 |  | 0.00048 | 537.1 | ok |
| k5_t390_m5 | top | sys | 5 | 13.0 | -0.008 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 26 |  | 0.00033 | 547.9 | ok |
| k5_t390_m6 | top | sys | 6 | 20.0 | 0.005 | 35.0 | 390 | 271/271 | 262/262 | 70/70 | 40 |  | 0.00059 | 532.8 | ok |
| k5_xbu_c390_m0 | core | xbu | 0 | 1 |  |  | 390 | 117/117 | / | / |  | 1 |  | 326.2 | ok |
| k5_xbu_c390_m3 | core | xbu | 3 | 37 |  |  | 390 | 117/117 | / | / |  | 37 |  | 392.5 | ok |
| k5_xbu_c390_m6 | core | xbu | 6 | 4095 |  |  | 390 | 116/116 | / | / |  | 4095 |  | 285.2 | ok |
| kd_nodbg_sys | core | sys | 3 | 4.0 | 0.01 | 35.0 | 128 | 47/47 | 46/46 | 12/12 | 8 |  | 0.00024 | 86.2 | ok |
| kw_sync_thr | core | xbu | 1 | 5 |  |  | 128 | 31/31 | / | / |  | 5 |  | 47.8 | ok |
| kw_window_symtab | core | xbu | 4 | 9 |  |  | 128 | 62/62 | / | / |  | 9 |  | 71.7 | ok |
| kx_frac_m3 | core | sys | 3 | 17.25 | 0.01 | 35.0 | 128 | 93/93 | 90/90 | 24/24 | 34 |  | 0.00031 | 142.3 | ok |
| kx_mp_m1 | core | sys | 1 | 4.0 | 0.0 | 35.0 | 128 | 93/93 | 90/90 | 24/24 | 24 |  | 0.00162 | 118.2 | ok |

## 3. RTL-Mutanten (K12)

Je Mutant eine Änderung in einer Kopie von `rtl/` (nur `hnap_core.v` bzw. `hnap_top.v`), eigenes Kompilat und ein kurzer Lauf; „erkannt“ heißt: mindestens eine Prüfung von `ap40_check.py` schlägt fehl.

| Mutant | Änderung | erkannt | wodurch |
|---|---|---|---|
| M1 | Epoche des PL-Sync nicht an die Zeitbasis | ja | lauf_beendet, assoc_request, bind, ue_assoc, broadcast |
| M2 | gelatchte Zuweisungen an die Empfangskette mit vertauschter Paritaet | ja | ul_alle_bytegleich |
| M3 | DLCTRL ohne UE_ID.associated (userid 0 = unbelegt) | ja | i1_cnt_late, dl_alle_bytegleich |
| M4 | SYMTAB nur an die Empfangs-Instanz geschrieben | ja | dl_alle_bytegleich, dlctrl_syncinfo |
| M5 | Luecken des Adressraums nicht beantwortet | ja | i0_axi_slverr, fenster_luecken |
| M6 | LAT_LOOP um 1 verschoben | ja | lat_loop |
| M7 | SYNC_THR-Vorgabecode nicht auf die Model-Konstante | ja | sync_thr_umrechnung |
| M8 | gekreuzt UE-TX/BS-RX: Sendefreigabe wartet auf eine Epoche | ja | lauf_beendet, ra_alle_erkannt, bind_ctx_valid |
| M9 | DLCTRL nicht an die Sendekette | ja | ul_alle_bytegleich |
| M10 | ADC-Daten nicht aus den 12 Datenbits | ja | lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop |
| M11 | DAC: I aus dem Q-Feld | ja | lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop |
| M12 | STAT_LCLK_HZ mit halber Torzeit | ja | stat_lclk_hz |
| M13 | STAT_STROBE: Phase aus dem falschen Zaehler | ja | stat_strobe |

## 4. Entscheidungen und Festlegungen (Einzelheiten `docs/abweichungen/ap40.md`)

- **Aufteilung:** `hnap_core` (clk-Domäne, 256 kS/s, alle Kernmodule) und `hnap_top` (Kern + Plattformrand). Testbenches ohne Ratenwandler (Strobe-Vertrag 128) instanziieren `hnap_core`.
- **W1** (ROMs des Sendeformats): `hnap_core`/`hnap_top` haben je ROM einen Dateinamen-Parameter. **[Stufe 4]** Die FMT_M1-Inhalte erzeugt `tools/gen_roms.py` nach `rtl/rom/` (Datenworte bitgleich zu den früheren Dateien in `tb/apm1/rom_request/`, `tb/ap01` K12); die Testbenches benutzen die Vorgaben der Parameter (blosse Dateinamen, Arbeitsverzeichnis `rtl/rom/`).
- **W2** (Symboltabelle): zwei Instanzen (Sende-Instanz in `hnap_tx_top`, Empfangs-Instanz in `hnap_core`), Fenster schreibt beide, gelesen wird die Empfangs-Instanz; bei `CTRL.rst_tx = 1` kein Fensterzugriff (SLVERR). Nachweis: Lauf `kw_window_symtab`, Mutant M4.
- **W3** (`SYNC_THR`): Registerformat unverändert (u16.6 quadriert, ARCH §8.2); die PL rechnet `thr = floor(sqrt(v·2^26))` (u21.16), die Resetcodes 32 113/23 593 ergeben exakt die Model-Konstanten 1 468 006/1 258 291. Nachweis: Lauf `kw_sync_thr`, Mutant M7.
- **W7** (`RATE_SHIFT`): Reset bleibt 0, die Software schreibt `0x0E0D` (wie ARCH §8.2); alle Läufe tun das.
- **TX-Ausgabe zum DAC nach Index** statt nach Vorfüllung 6: feste Latenz in Abtastwerten, unabhängig vom Taktverhältnis (Voraussetzung für K5 mit Ratenwandlern); TX-FIFO 32 × 32 bit.
- **`LAT_LOOP`** = Epoche des PL-Sync − Beginn von TX-Symbol 62 in Subframe 0 (gekreuzt BS-TX/UE-RX); `UL_OFFSET_SMP = RX_OFFSET_SMP = LAT_LOOP` für die Läufe mit zwei `hnap_top` (Wert: 18).
- **UE nicht assoziiert:** DLCTRL-Auswertung mit Nutzernummer 1 statt `UE_ID.userid` (wie `userid = −1` der Referenz).
- **Gekreuzt UE-TX/BS-RX:** `hnap_tx_top.epoch_valid = 1` (Sendezeitbasis ohne Epoche).

## 5. Ressourcen (informativ, `make -C tb/ap40 synth`, kein Abnahmekriterium)

Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, clk 10 ns, l_clk 4 ns (beide Domänen pauschal asynchron, nur für die Schätzung), nur Synthese, nichts platziert:

```
hnap_top (HNAP_DBG = 1), xc7z020clg400-1, out-of-context, nur Synthese
WNS_clk_NS=0.781
WNS_l_clk_NS=0.042
LUT=22218
LUTRAM=1036
FF=15701
DSP=21
RAMB36=45
RAMB18=21
```

Hierarchisch (`report_utilization -hierarchical`, Auszug; LUT = „Total LUTs“, XC7Z020: 53 200 LUT, 106 400 FF, 220 DSP, 140 RAMB36):

|       Instance      |           Module           | Total LUTs | Logic LUTs | LUTRAMs | SRLs |  FFs  | RAMB36 | RAMB18 | DSP Blocks |
|---|---|---|---|---|---|---|---|---|---|
| hnap_top            |                      (top) |      18718 |      18016 |     608 |   94 | 15701 |     45 |     21 |         21 |
|   (hnap_top)        |                      (top) |        174 |        174 |       0 |    0 |   412 |      0 |      0 |          0 |
|   u_afifo_rx        |                 hnap_afifo |         38 |         22 |      16 |    0 |    65 |      0 |      0 |          0 |
|   u_afifo_tx        | hnap_afifo__parameterized0 |         52 |         52 |       0 |    0 |    49 |      0 |      1 |          0 |
|   u_core            |                  hnap_core |      17723 |      17037 |     592 |   94 | 14806 |     45 |     17 |         17 |
|     (u_core)        |                  hnap_core |        105 |        105 |       0 |    0 |   269 |      0 |      0 |          0 |
|     u_dbg           |                   hnap_dbg |        860 |        860 |       0 |    0 |   821 |     22 |      2 |          1 |
|     u_ilv           |               hnap_ilv_rom |         10 |         10 |       0 |    0 |     0 |      6 |      0 |          0 |
|     u_regs          |             hnap_axil_regs |       1628 |       1628 |       0 |    0 |  1501 |      1 |      0 |          0 |
|     u_rx            |              hnap_rx_chain |      12310 |      11716 |     512 |   82 | 10034 |     11 |      9 |         12 |
|     u_rxq           |                   hnap_rxq |        162 |        162 |       0 |    0 |   155 |      4 |      0 |          0 |
|     u_strx          |                hnap_symtab |         49 |         49 |       0 |    0 |    15 |      0 |      1 |          0 |
|     u_tb            |              hnap_timebase |       1168 |       1168 |       0 |    0 |   785 |      0 |      0 |          0 |
|     u_tx            |                hnap_tx_top |       1494 |       1402 |      80 |   12 |  1226 |      1 |      5 |          4 |
|   u_rate_rx         |               hnap_rate_rx |        374 |        374 |       0 |    0 |   196 |      0 |      2 |          2 |
|   u_rate_tx         |               hnap_rate_tx |        357 |        357 |       0 |    0 |   173 |      0 |      1 |          2 |

## 6. OFFEN

1. **Ausfallüberwachung der Zeitbasis in der Einspeisung mit angehaltener Zeit** (AP-32 OFFEN 1): der Patch `tb/ap32/patch/hnap_timebase_lost_hold.diff` ist nicht eingespielt (er ändert die Portliste eines abgenommenen Moduls, das fünf Testbenches fremder Pakete instanziieren, und `tb/ap32/run_ap32.sh` patcht selbst eine Kopie). `hnap_dbg.stall_active` bleibt offen; Stillstände über `LOST_CLKS` (4096 Takte) starten `t_abs` neu. Zu entscheiden in der Konsolidierung (Patch + `.lost_hold(1'b0)` in tb_ap16/22/27/28 + Anpassung run_ap32.sh).
2. **TRACE ohne Abgriffe:** `hnap_rx_chain` führt keine `tK_*`-Signale heraus; `hnap_trace` ist instanziiert, bekommt aber nur Nullen (FEATURES.trace = 0). Abgriffe brauchen eine Änderung von `hnap_rx_chain` (AP-28).
3. **UL-Daten im gekreuzten Betrieb UE-TX/BS-RX** sind nicht möglich: ohne Empfänger in UE-Rolle gibt es kein DLCTRL, das die UL-Slots zuweist, und am UE latcht `hnap_axil_regs` `ASSIGNp` nicht. Geprüft sind dort RA, `rach_timing`, Association Request und Bindung; UL-Daten prüft K1 mit zwei Instanzen.
4. **`ERR_STATUS` hat kein eigenes Bit für TX-FIFO-Überlauf** (`afifo_tx_unf` meldet Unter- und Überlauf der TX-FIFO) und keines für die Sättigung des RX-Ratenwandlers (nicht gemeldet).
5. Die Vorgabewerte `UL_OFFSET_SMP`/`RX_OFFSET_SMP` gelten für die Simulation (Laufzeit der Ratenwandler und der TB-Kopplung); am Gerät bestimmt sie AP-61.
6. Synthese des Gesamtentwurfs (`make -C tb/ap40 synth`, informativ) ist nur out-of-context; Board-Build, Platzierung, `report_cdc` und XDC gehören zu AP-41.
7. Das optionale 18-Abgriff-Mehrwegemodell und Bruchteil-Verzögerungen sind nur informativ gefahren (kein PLAN-Kriterium).

## 7. Einzelprüfungen

```
K0 PASS vektorbestand vectors 238 Dateien rc=0, vectors_ext 538 Dateien rc=0
K0 PASS hnap_quellbaum_unveraendert rc=0, Zeilen=0
K11 PASS lint_hnap_core HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_hnap_top HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_tb_ap40_core HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_tb_ap40_top HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS kompilat_kern rc=0
K11 PASS kompilat_top rc=0
K11 PASS kompilat_kern_hnap_dbg_0 rc=0
K4 PASS lat_loop_bezug LAT_LOOP (DAC -> ADC, 160 Takte) = 18 -> UL_OFFSET_SMP = RX_OFFSET_SMP = 18 fuer die Laeufe mit zwei hnap_top
K12 PASS mutant_M1 Epoche des PL-Sync nicht an die Zeitbasis: lauf_beendet, assoc_request, bind, ue_assoc, broadcast
K12 PASS mutant_M2 gelatchte Zuweisungen an die Empfangskette mit vertauschter Paritaet: ul_alle_bytegleich
K12 PASS mutant_M3 DLCTRL ohne UE_ID.associated (userid 0 = unbelegt): i1_cnt_late, dl_alle_bytegleich
K12 PASS mutant_M4 SYMTAB nur an die Empfangs-Instanz geschrieben: dl_alle_bytegleich, dlctrl_syncinfo
K12 PASS mutant_M5 Luecken des Adressraums nicht beantwortet: i0_axi_slverr, fenster_luecken
K12 PASS mutant_M6 LAT_LOOP um 1 verschoben: lat_loop
K12 PASS mutant_M7 SYNC_THR-Vorgabecode nicht auf die Model-Konstante: sync_thr_umrechnung
K12 PASS mutant_M8 gekreuzt UE-TX/BS-RX: Sendefreigabe wartet auf eine Epoche: lauf_beendet, ra_alle_erkannt, bind_ctx_valid
K12 PASS mutant_M9 DLCTRL nicht an die Sendekette: ul_alle_bytegleich
K12 PASS mutant_M10 ADC-Daten nicht aus den 12 Datenbits: lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop
K12 PASS mutant_M11 DAC: I aus dem Q-Feld: lauf_beendet, dl_alle_bytegleich, dlctrl_syncinfo, lat_loop
K12 PASS mutant_M12 STAT_LCLK_HZ mit halber Torzeit: stat_lclk_hz
K12 PASS mutant_M13 STAT_STROBE: Phase aus dem falschen Zaehler: stat_strobe
K12 PASS pruefer_nutzbyte erkannt in ['ul_alle_bytegleich']
K12 PASS pruefer_paket_fehlt erkannt in ['dl_alle_bytegleich']
K12 PASS pruefer_rach_soll erkannt in ['rach_timing']
K12 PASS pruefer_budget erkannt in ['i0_err_budget']
K12 PASS pruefer_sollwerte_verfaelscht erkannt in ['dl_alle_bytegleich', 'ul_alle_bytegleich']
K12 PASS pruefer_p1_schranke p1_max 0.0225 rad (Schranke 0,02)
K1 PASS k1_laeufe_fehlerfrei Laeufe 7, fehlerhaft []
K1 PASS k1_64_subframes_je_mcs_richtung MCS: (DL-Subframes, UL-Subframes) [(0, 70, 70), (1, 70, 70), (2, 70, 70), (3, 70, 70), (4, 70, 70), (5, 70, 70), (6, 70, 70)]
K1 PASS k1_ohne_crc_fehler_35db MCS: DL richtig/gesendet, UL richtig/gesendet [(0, 271, 271, 262, 262), (1, 271, 271, 262, 262), (2, 271, 271, 262, 262), (3, 271, 271, 262, 262), (4, 271, 271, 262, 262), (5, 271, 271, 262, 262), (6, 271, 271, 262, 262)]
K1 PASS k1_rach_timing_gleich_verzoegerung MCS: (rach_timing, 2*D) [(0, 6, 6.0), (1, 10, 10.0), (2, 4, 4.0), (3, 14, 14.0), (4, 20, 20.0), (5, 26, 26.0), (6, 40, 40.0)]
K1 PASS k1_ta_ul_im_bs_raster max |p1| [rad/Traeger] mit TA = rach_timing: [(0, 0.00034), (1, 0.00047), (2, 0.00045), (3, 0.00043), (4, 0.00069), (5, 0.00034), (6, 0.00034)]
K1 PASS k1_ta0_nicht_im_raster_vorzeichen gleiche Verzoegerung D=2: TA=4 -> p1 max 0.00045 rad; TA=0 -> p1 min/mittel 0.3924/-0.3927 rad (Soll fuer 4 Abtastwerte zu spaet: -0.3927); Laeufe ok: True
K2 PASS k2_bs_tx_ue_rx MCS 0..6 ueber hnap_loop alle DL-Kanaele bytegleich: True; (MCS, LOOP_DELAY, LAT_LOOP) [(0, 1, 1), (1, 5, 5), (2, 68, 68), (3, 37, 37), (4, 300, 300), (5, 1000, 1000), (6, 4095, 4095)]
K2 PASS k2_ue_tx_bs_rx RA ueber hnap_loop (RX_OFFSET_SMP = -2312): (LOOP_DELAY, rach_timing je Burst) [(1, [1, 1, 1]), (7, [7, 7, 7]), (68, [68, 68, 68]), (136, [136, 136, 136]), (300, [300, 300, 300])]; Laeufe ok: True
K3 PASS k3_ereignisfolge_loop_mcs0 (Frame rel., Subframe) PL {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}, events.txt {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}; rach_timing PL 0 / Ref 0, TA PL 0 / Ref 0, userid 2
K3 PASS k3_ereignisfolge_loop_mcs6 (Frame rel., Subframe) PL {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}, events.txt {'sync': (0, 0), 'rach': (0, 1), 'bind': (0, 1), 'assoc': (0, 2)}; rach_timing PL 0 / Ref 0, TA PL 0 / Ref 0, userid 2
K4 PASS k4_ratenwandler_gleiche_bytes hnap_top (x8 -> DAC -> ADC -> /8), MCS 0..6: alle DL-Kanaele bytegleich zu den gesendeten (wie ueber hnap_loop, K2); fehlerhaft []
K4 PASS k4_lat_loop_gleich_gemessener_laufzeit (MCS, LAT_LOOP, Kreuzkorrelation TX->RX 256 kS/s) [(0, 18, 18), (1, 18, 18), (2, 18, 18), (3, 18, 18), (4, 18, 18), (5, 18, 18), (6, 18, 18)]
K4 PASS k4_bs_ue_mit_ratenwandlern zwei hnap_top, UL/RX_OFFSET_SMP = LAT_LOOP = 18: (MCS, DL-Sf, UL-Sf, rach_timing, 2*D, max|p1|) [(0, 70, 70, 6, 6.0, 0.00036), (1, 70, 70, 10, 10.0, 0.00044), (2, 70, 70, 4, 4.0, 0.00038), (3, 70, 70, 14, 14.0, 0.00067), (4, 70, 70, 20, 20.0, 0.00048), (5, 70, 70, 26, 26.0, 0.00033), (6, 70, 70, 40, 40.0, 0.00059)]; fehlerhaft []
K4 PASS k4_ue_tx_bs_rx_mit_ratenwandlern RA ueber DAC -> ADC (RX_OFFSET_SMP = -2312): rach_timing [18, 18] = LAT_LOOP der Gegenrichtung 18
K5 PASS k5_128_390_gleiche_rxq ohne Ratenwandler: 10 Paare, RXQ (alle Worte beider Instanzen) gleich: [True, True, True, True, True, True, True, True, True, True]; 390-Laeufe fehlerhaft []
K5 PASS k5_160_390_gleiche_rxq_mit_ratenwandlern mit Ratenwandler: 10 Paare, RXQ gleich: [True, True, True, True, True, True, True, True, True, True]; 390-Laeufe fehlerhaft []
KW PASS w2_symtab_beide_instanzen_fenster Lauf kw_window_symtab: ok
KW PASS w3_sync_thr Lauf kw_sync_thr: ok
KW PASS hnap_dbg_0_kern HNAP_DBG = 0: BS <-> UE MCS 3 DL 47/47, UL 46/46, Fenster FEC/RING als Luecke beantwortet, FEATURES 0x03: ok
R6 PASS budget_alle_laeufe Laeufe 62, ERR_STATUS.budget/FIFO-Fehler: []
```
