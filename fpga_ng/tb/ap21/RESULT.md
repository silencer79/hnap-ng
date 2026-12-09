# AP-21 – OFDM-Sender (`hnap_ofdm_tx`, `hnap_preamble_rom`) – Protokoll

Erzeugt von `tb/ap21/run_ap21.py` (Aufruf `make -C tb/ap21 all`) am 2026-11-24 21:52, Laufzeit 158 s. Alle Zahlen sind in diesem Lauf gemessen; Einzelprüfungen in `build/checks.txt`, je Kriterium `build/criteria.txt`.

**Gesamtergebnis: alle Kriterien erfüllt** (333 Einzelprüfungen, 0 fehlgeschlagen; Exit-Code 0)

## 1. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_ofdm_tx.v` | OFDM-Sender: Auftrag, Zellen, Piloten/PN, Vorbelegen, IFFT (`hnap_fft64` 27/invers/18), Wandlung s27.8 → s16 (Abschneiden zur Null, Sättigung bzw. `tx_wrap`), Doppelpuffer, Ausgabe je `tb_stb` mit CP |
| `rtl/hnap_preamble_rom.v` | S0a/S0b/S1 als I16-ROM (`rtl/rom/preamble_i16.hex`, 204 Worte), Latenz 1 |
| `tb/ap21/tb_ap21.v` | Testbench (spielt Zeitbasis, `hnap_tx_ctl` und Mapper; schreibt Ausgaben in Dateien) |
| `tb/ap21/ap21_prep.py` | Stimulus aus den C-Vektoren (`s5` → Mapper-ROM s20.8), Erwartung Ebene A (C) und B (`tx.py`) |
| `tb/ap21/ap21_check.py` | Vergleich Lauf ↔ Erwartung (zählt nur) |
| `tb/ap21/ap21_ccast.c` | der C-Cast `(int16_t)(double)` der Referenz als Programm |
| `tb/ap21/run_ap21.py`, `Makefile` | Ablauf, Gegenproben, Mutanten, Bewertung, dieses Protokoll |
| `docs/abweichungen/ap21.md` | Schnittstelle (Auftrags- und Zellenport, N1), Präzisierungen |

## 2. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |
|---|---|---|---|---|
| K0 | Regel 1/7 | Vektorbestand `ref/vectors` (238 Prüfsummen) und HNAP-Quellbaum unverändert; Stimulus/Erwartung erzeugt | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K1 | PLAN | `s6` exakt (Ebene A: `round(s6·8196·256)` je Bin) inkl. Pilotwerte und PN-Phase über zwei Frames von `dl_mix`; PN-Reset der Aufträge = Kopfzeilen | **erfüllt** | 40, davon 0 fehlgeschlagen |
| K2 | PLAN | `s7` = Model exakt (Ebene B, alle 68 Abtastwerte jedes Symbols), IFFT-Eingang = Model, Sättigungsmarken | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K3 | PLAN | `s7` gegen C `|ΔI16| ≤ 1` (außerhalb der Maske) | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K4 | PLAN [Stufe 1] | I12 (`I16 >> 4`) in höchstens 0,1 % der Werte je Satz verschieden | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K5 | PLAN | Präambelsymbole exakt (S0a/S0b/S1 gegen `s7_time_i16`) | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K6 | PLAN | Sättigung statt Überlauf mit künstlichem Übersteuerungsfall | **erfüllt** | 2, davon 0 fehlgeschlagen |
| K7 | PLAN | `COMPAT.tx_wrap = 1` reproduziert den C-Cast (`(int16_t)` als übersetztes C-Programm) | **erfüllt** | 9, davon 0 fehlgeschlagen |
| K8 | PLAN [Stufe 1] | `ul_mix`/`ul_rach`: Vergleich außerhalb der aus den Vektoren abgeleiteten Maske (53 Altzellen in 22 Symbolen, 2 `unwritten`); mit Altzellen im Stimulus (`COMPAT.ue_no_clear`) ohne Maske exakt | **erfüllt** | 6, davon 0 fehlgeschlagen |
| K9 | Regel 5 | Strobe-Vertrag: 128 fest und 390/391 identisch; Handshake-Raster (Pausen, späte Zellen) identisch | **erfüllt** | 20, davon 0 fehlgeschlagen |
| K10 | Regel 6 | Budget: jeder Auftrag vor dem nächsten Symbol fertig, kein Unterlauf, `tx_stb` 3 Takte nach `tb_stb`, jeder IFFT-Platz genau einmal | **erfüllt** | 70, davon 0 fehlgeschlagen |
| K11 | Regel 4 | drei Werkzeugstufen (iverilog, Verilator, xvlog); Übersetzen und alle Simulationen ohne Abbruch | **erfüllt** | 46, davon 0 fehlgeschlagen |
| K12 | zusätzlich | Fehlerfälle: ungültige Zellen verworfen und gemeldet, verspäteter Auftrag → Nullsymbol + `err_underrun`, fehlender Auftrag → Nullsymbol | **erfüllt** | 6, davon 0 fehlgeschlagen |
| K13 | Regel 3 | Gegenproben: verfälschte Soll-/Istwerte und Stimuli werden erkannt; RTL-Mutanten werden erkannt | **erfüllt** | 21, davon 0 fehlgeschlagen |
| K14 | zusätzlich | zweiter Simulator: Icarus und Verilator liefern dateigleiche Ausgaben | **erfüllt** | 13, davon 0 fehlgeschlagen |

## 3. Messwerte je Vektorsatz (Lauf mit 128 Takten je Abtastwert, Verilator)

Ebene A: `s6` gegen `round(s6_ifft_in·8196·256)`, `s7` gegen `s7_time_i16.txt`. Ebene B: gegen `model/hnap_fxp/tx.py` (FMT_M1). Gleiche Zahlen im Lauf mit 390/391 Takten (dateigleich, K9).

| Satz | Symbole | IFFT / Präambel / Null | s6-Bins A | Abw. | Pilot-Bins | Abw. | s7-Werte A | max \|ΔI16\| | I16 versch. | I12 versch. | Anteil | maskiert (Symbole) | s7 B Abw. | Präambel-Werte Abw. |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dl_mix | 1024 | 976 / 6 / 42 | 65152 | 0 | 3840 | 0 | 139264 | 1 | 1211 | 65 | 0.0467 % | 0 (0) | 0 | 816 / 0 |
| dl_mcs0 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 126 | 7 | 0.0402 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs1 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 142 | 7 | 0.0402 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs2 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 183 | 7 | 0.0402 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs3 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 169 | 6 | 0.0345 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs4 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 137 | 8 | 0.0460 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs5 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 115 | 8 | 0.0460 % | 0 (0) | 0 | 408 / 0 |
| dl_mcs6 | 128 | 116 / 3 / 9 | 8000 | 0 | 480 | 0 | 17408 | 1 | 135 | 8 | 0.0460 % | 0 (0) | 0 | 408 / 0 |
| ul_mix | 1024 | 816 / 0 / 208 | 65483 | 0 | 3280 | 0 | 136272 | 1 | 1032 | 57 | 0.0418 % | 2992 (22) | 0 | 0 / 0 |
| ul_rach | 64 | 1 / 3 / 60 | 3776 | 0 | 8 | 0 | 8432 | 1 | 2 | 0 | 0.0000 % | 272 (2) | 0 | 408 / 0 |
| **Summe** | | | 190411 | 0 | 10488 | 0 | 405824 | 1 | 3252 | 173 | | 3264 | 0 | 4080 / 0 |

PN-Phase (D09 §10 Nr. 3): in `dl_mix` (16 Subframes = 2 Frames, PN-Reset nur vor S0a in den Subframes 0 und 8) wurden 3840 Pilot-Bins in 16 Subframes gegen die C-Datei verglichen, 0 Abweichungen. Der Lauf ist durchgehend (ein Reset am Anfang), die PN läuft also über beide Frames im RTL frei.

Maske (ARCH §6.4, §17 W12): Altzellen = Zellen der C-Datei `s5`, die das Model ohne `ue_no_clear` nicht belegt; Symbole damit und `unwritten`-Symbole fallen aus dem `s7`-Vergleich der Ebene A, die Altzellen-Bins aus dem `s6`-Vergleich. Ebene B vergleicht alle Symbole ohne Maske.
Mit den Altzellen im Stimulus (wie ein Mapper mit `COMPAT.ue_no_clear = 1`) ist `ul_mix` **ohne Maske** gleich: s6 65536 Bins / 0 Abweichungen, s7 139264 Werte, max |ΔI16| 1, I12 58 (0.0416 %), Ebene B (Model `ue_no_clear`) 0 Abweichungen.

## 4. Übersteuerung (K6, K7)

Künstlicher Satz (`ap21_prep.py ovd`, 600 Symbole, Zellen über den ganzen s20-Bereich, darunter 17 gleichphasige Träger knapp um die s16-Grenze). Erwartung: Model (`tx.OfdmTx`, Konstellations-ROM durch die Identität ersetzt, sonst unverändert). Unabhängig davon: aus den IFFT-Ausgangswerten des RTL (`fft.txt`) die Regel „Abschneiden zur Null, Sättigung“ in Python und der C-Cast als übersetztes Programm `ap21_ccast.c` (`(int16_t)(double)`, gcc −O0, x86-64: `cvttsd2si` + untere 16 bit).

| Lauf | `tx_wrap` | Werte | Abw. Model | Abw. Regel (Sättigung) | Komponenten außerhalb s16 (Symbole) | Abw. zum C-Cast | davon durch Umlauf | Sättigungsmarken DUT / Soll |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ovd_sat_m0 | 0 | 81600 | 0 | 0 | 1595 (349) | 1595 | 1595 | 1031 / 1031 |
| ovd_sat_m1 | 0 | 81600 | 0 | 0 | 1595 (349) | 1595 | 1595 | 1031 / 1031 |
| ovd_wrap_m0 | 1 | 81600 | 0 | – | 1595 (349) | 0 | 1595 | 1031 / 1031 |
| ovd_wrap_m1 | 1 | 81600 | 0 | – | 1595 (349) | 0 | 1595 | 1031 / 1031 |
| ovd_wrap_iv_m0 | 1 | 81600 | 0 | – | 1595 (349) | 0 | 1595 | 1031 / 1031 |

Lesart: mit `tx_wrap = 0` weicht der Ausgang genau an den Komponenten außerhalb von s16 vom C-Cast ab (dort steht ±32 767 bzw. −32 768 statt des umgelaufenen Werts) und ist sonst gleich; mit `tx_wrap = 1` ist er an allen Werten gleich dem C-Cast. In den Vektoren selbst tritt keine Übersteuerung auf (Sättigungsmarken 0 in allen 10 Sätzen, Spitze laut D09 §10 Nr. 11 ≈ 25 100).

## 5. Takte, Budget, Strobe-Vertrag

| Lauf | Takte je Abtastwert | Handshake | Aufträge | IFFT-Aufträge Takte min / max | übrige max | Unterlauf | `cell_err` | Simulator | Laufzeit |
|---|---|---|---:|---:|---:|---:|---:|---|---:|
| dl_mcs0_iv_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Icarus | 21.5 s |
| dl_mcs0_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 0.9 s |
| dl_mcs0_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 2.4 s |
| dl_mcs1_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 1.0 s |
| dl_mcs1_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 2.6 s |
| dl_mcs2_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 1.1 s |
| dl_mcs2_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 2.8 s |
| dl_mcs3_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 0.7 s |
| dl_mcs3_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 2.6 s |
| dl_mcs3_t2 | 128 | tmode 2 | 128 | 554 / 736 | 3 | 0 | 0 | Verilator | 1.1 s |
| dl_mcs4_fault_iv | 128 | tmode 2 | 124 | 554 / 742 | 3 | 9 | 64 | Icarus | 22.3 s |
| dl_mcs4_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 1.1 s |
| dl_mcs4_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 3.5 s |
| dl_mcs5_iv_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Icarus | 50.1 s |
| dl_mcs5_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 1.4 s |
| dl_mcs5_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 3.6 s |
| dl_mcs6_m0 | 128 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 1.4 s |
| dl_mcs6_m1 | 390/391 | tmode 0 | 128 | 554 / 593 | 3 | 0 | 0 | Verilator | 2.7 s |
| dl_mcs6_t1 | 390/391 | tmode 1 | 128 | 554 / 1423 | 3 | 0 | 0 | Verilator | 2.7 s |
| dl_mix_fault | 128 | tmode 1 | 1009 | 554 / 1526 | 3 | 76 | 545 | Verilator | 8.1 s |
| dl_mix_iv_m0 | 128 | tmode 0 | 1024 | 554 / 593 | 3 | 0 | 0 | Icarus | 123.2 s |
| dl_mix_m0 | 128 | tmode 0 | 1024 | 554 / 593 | 3 | 0 | 0 | Verilator | 7.8 s |
| dl_mix_m1 | 390/391 | tmode 0 | 1024 | 554 / 593 | 3 | 0 | 0 | Verilator | 18.5 s |
| dl_mix_t1 | 128 | tmode 1 | 1024 | 554 / 1576 | 3 | 0 | 0 | Verilator | 8.3 s |
| dl_mix_t2 | 390/391 | tmode 2 | 1024 | 554 / 736 | 3 | 0 | 0 | Verilator | 18.0 s |
| ovd_sat_m0 | 128 | tmode 0 | 600 | 570 / 593 | 0 | 0 | 0 | Verilator | 4.4 s |
| ovd_sat_m1 | 390/391 | tmode 1 | 600 | 619 / 1657 | 0 | 0 | 0 | Verilator | 13.3 s |
| ovd_wrap_iv_m0 | 128 | tmode 0 | 600 | 570 / 593 | 0 | 0 | 0 | Icarus | 76.6 s |
| ovd_wrap_m0 | 128 | tmode 0 | 600 | 570 / 593 | 0 | 0 | 0 | Verilator | 5.2 s |
| ovd_wrap_m1 | 390/391 | tmode 0 | 600 | 570 / 593 | 0 | 0 | 0 | Verilator | 10.9 s |
| ul_mix_fault | 390/391 | tmode 0 | 986 | 585 / 596 | 3 | 63 | 469 | Verilator | 18.8 s |
| ul_mix_m0 | 128 | tmode 0 | 1024 | 585 / 593 | 3 | 0 | 0 | Verilator | 8.4 s |
| ul_mix_m1 | 390/391 | tmode 0 | 1024 | 585 / 593 | 3 | 0 | 0 | Verilator | 19.2 s |
| ul_mix_nc_m0 | 128 | tmode 0 | 1024 | 585 / 593 | 3 | 0 | 0 | Verilator | 7.6 s |
| ul_mix_nc_m1 | 390/391 | tmode 1 | 1024 | 670 / 1535 | 3 | 0 | 0 | Verilator | 19.4 s |
| ul_mix_t1 | 128 | tmode 1 | 1024 | 664 / 1628 | 3 | 0 | 0 | Verilator | 7.4 s |
| ul_mix_t2 | 128 | tmode 2 | 1024 | 720 / 736 | 3 | 0 | 0 | Verilator | 7.1 s |
| ul_rach_iv_m1 | 390/391 | tmode 0 | 64 | 585 / 585 | 3 | 0 | 0 | Icarus | 26.8 s |
| ul_rach_m0 | 128 | tmode 0 | 64 | 585 / 585 | 3 | 0 | 0 | Verilator | 0.5 s |
| ul_rach_m1 | 390/391 | tmode 0 | 64 | 585 / 585 | 3 | 0 | 0 | Verilator | 1.6 s |
| ul_rach_t1 | 128 | tmode 1 | 64 | 829 / 829 | 3 | 0 | 0 | Verilator | 0.5 s |

Budget: ein Symbol hat bei `CPS_MIN` = 128 Takten je Abtastwert 68 × 128 = 8704 Takte. Ein IFFT-Auftrag braucht ohne Zellen 554 Takte (Annahme → `job_done`: 1 Zellenfenster + 64 Vorbelegen + 1 Start + 485 IFFT + 3 Übergabe), mit 40 dicht folgenden Zellen 593; NULL/PRÄAMBEL 3. Die Zufallspausen des Treibers (tmode 1: Auftrag bis 1 999 Takte später, Zellenpausen bis 107 Takte) sind in den Takten der Spalte enthalten.

## 6. Gegenproben (K13)

| Probe | erkannt | Messwert |
|---|---|---|
| N1 Model-Sollwert s7 +1 LSB | ja | s7b_abw=1 |
| N2 C-Sollwert s6 Pilot (Bin 46, Subframe 9) Vorzeichen | ja | s6a_abw=1,pilot_abw=1 |
| N3 C-Sollwert s7 +2 LSB | ja | groesser1=1,max=2 |
| N4 C-Sollwert Praeambel +1 LSB | ja | pre_abw=1 |
| N5 Ausgabewert des DUT (Q, 1 bit) | ja | s7b_abw=1,strobe_vergleich_rc=1 |
| N6 Saettigungsmarke der Erwartung | ja | sat_abw=1 |
| N7 Ergebnis des C-Cast-Programms | ja | cc_abw=1 |
| N8 Stimulus: eine Zelle (I) um 2^12 LSB | ja | s6a_abw=1,s6b_abw=1,s7b_abw=132 |
| N9 Stimulus: PN-Reset eines UL-Pilotsymbols entfernt | ja | auftrag=202,pilot_abw=4,s7b_abw=133 |

RTL-Mutanten (je eine Änderung in einer Kopie von `hnap_ofdm_tx.v`, Läufe `dl_mcs0`, `ul_rach`, `ul_mix`, `dl_mcs4` mit Fehlerfällen, Übersteuerung mit und ohne `tx_wrap`):

| Mutant | Änderung | erkannt | wo (Lauf: Prüfung) |
|---|---|---|---|
| M1 | PN-Reihenfolge ab Bin 0 statt 32 | ja | dl_mcs0:s6+ebeneB+ebeneA; ul_rach:s6+ebeneB+ebeneA; ul_mix:s6+ebeneB+ebeneA; dl_mcs4_fault:s6+ebeneB+ebeneA; ovd60_sat:s6+ebeneB; ovd60_wrap:s6+ebeneB |
| M2 | CP-Lage (n + 59) | ja | dl_mcs0:ebeneB+ebeneA; ul_rach:ebeneB+ebeneA; ul_mix:ebeneB+ebeneA; dl_mcs4_fault:ebeneB+ebeneA; ovd60_sat:ebeneB+wandlung; ovd60_wrap:ebeneB+wandlung |
| M3 | Pilot-Vorzeichen vertauscht | ja | dl_mcs0:s6+ebeneB+ebeneA; ul_rach:s6+ebeneB+ebeneA; ul_mix:s6+ebeneB+ebeneA; dl_mcs4_fault:s6+ebeneB+ebeneA; ovd60_sat:s6+ebeneB; ovd60_wrap:s6+ebeneB |
| M4 | keine Saettigung (immer Umlauf) | ja | ovd60_sat:ebeneB+wandlung |
| M5 | Abrunden statt Abschneiden zur Null | ja | dl_mcs0:ebeneB+ebeneA; ul_rach:ebeneB; ul_mix:ebeneB+ebeneA; dl_mcs4_fault:ebeneB+ebeneA; ovd60_sat:ebeneB+wandlung; ovd60_wrap:ebeneB+wandlung |
| M6 | PN-Reset wirkungslos | ja | dl_mcs0:s6+ebeneB+ebeneA; ul_mix:s6+ebeneB+ebeneA; dl_mcs4_fault:s6+ebeneB+ebeneA; ovd60_sat:s6+ebeneB; ovd60_wrap:s6+ebeneB |
| M7 | DATA-Plaetze ohne Zelle nicht genullt | ja | dl_mcs0:s6+ebeneB+ebeneA+ablauf_tb; ul_mix:s6+ebeneB+ebeneA+ablauf_tb; dl_mcs4_fault:s6+ebeneB+ebeneA+ablauf_tb; ovd60_sat:s6+ebeneB+ablauf_tb; ovd60_wrap:s6+ebeneB+ablauf_tb |
| M8 | Saettigungsmarke fehlt | ja | ovd60_sat:ebeneB+wandlung; ovd60_wrap:ebeneB+wandlung |
| M9 | S0a/S0b vertauscht | ja | dl_mcs0:ablauf+ebeneB+ebeneA; ul_rach:ablauf+ebeneB+ebeneA; dl_mcs4_fault:ablauf+ebeneB+ebeneA |
| M10 | verspaeteter Auftrag wird trotzdem gesendet | ja | dl_mcs4_fault:ablauf+ebeneB+ebeneA+fehlerpulse |
| M11 | Pilotwert 331 750 | ja | dl_mcs0:s6+ebeneB; ul_rach:s6+ebeneB; ul_mix:s6+ebeneB; dl_mcs4_fault:s6+ebeneB; ovd60_sat:s6+ebeneB; ovd60_wrap:s6+ebeneB |
| M12 | Zelle auf Pilot-Platz angenommen | ja | dl_mcs4_fault:ablauf_tb+fehlerpulse |

## 7. Einzelprüfungen

```
K0 PASS sha256_vektoren rc=0,eintraege=238
K0 PASS hnap_quellbaum_unveraendert rc=0,zeilen=0
K11 PASS lint_hnap_ofdm_tx HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_hnap_preamble_rom HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS lint_tb_ap21 HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K11 PASS verilator_binary rc=0
K11 PASS iverilog_kompilat rc=0
K7 PASS ccast_programm rc=0
K0 PASS prep_dl_mix dl_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mix: 1024 Symbole, 32151 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 2 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs0 dl_mcs0 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs0: 128 Symbole, 3672 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs1 dl_mcs1 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs1: 128 Symbole, 3644 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs2 dl_mcs2 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs2: 128 Symbole, 3672 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs3 dl_mcs3 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs3: 128 Symbole, 3658 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs4 dl_mcs4 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs4: 128 Symbole, 3672 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs5 dl_mcs5 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs5: 128 Symbole, 3665 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs6 dl_mcs6 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs6: 128 Symbole, 3672 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_ul_mix ul_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ul_mix: 1024 Symbole, 29306 Zellen, Altzellen 53 in 22 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 410 (Kopfzeile abweichend 0)
K0 PASS prep_ul_rach ul_rach -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ul_rach: 64 Symbole, 32 Zellen, Altzellen 0 in 0 Symbolen, unwritten 2, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_ul_mix_nc ul_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ul_mix_nc: 1024 Symbole, 29359 Zellen, Altzellen 53 in 22 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 410 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mix_fault dl_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mix_fault: 1024 Symbole, 32151 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 2 (Kopfzeile abweichend 0)
K0 PASS prep_ul_mix_fault ul_mix -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ul_mix_fault: 1024 Symbole, 29306 Zellen, Altzellen 53 in 22 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 410 (Kopfzeile abweichend 0)
K0 PASS prep_dl_mcs4_fault dl_mcs4 -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/dl_mcs4_fault: 128 Symbole, 3672 Zellen, Altzellen 0 in 0 Symbolen, unwritten 0, s5-Werte in Nicht-IFFT-Symbolen 0, PN-Resets 1 (Kopfzeile abweichend 0)
K0 PASS prep_ovd_sat ovd -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ovd_sat: 600 Symbole, tx_wrap 0, Model: 1595 Komponenten ausserhalb s16 (ueber 68 Abtastwerte), FFT-Ueberlaeufe 0
K0 PASS prep_ovd_wrap ovd -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ovd_wrap: 600 Symbole, tx_wrap 1, Model: 1595 Komponenten ausserhalb s16 (ueber 68 Abtastwerte), FFT-Ueberlaeufe 0
K0 PASS prep_ovd60_sat ovd -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ovd60_sat: 60 Symbole, tx_wrap 0, Model: 130 Komponenten ausserhalb s16 (ueber 68 Abtastwerte), FFT-Ueberlaeufe 0
K0 PASS prep_ovd60_wrap ovd -> /home/kevin/claude-ralph/hnap/fpga/tb/ap21/build/prep/ovd60_wrap: 60 Symbole, tx_wrap 1, Model: 130 Komponenten ausserhalb s16 (ueber 68 Abtastwerte), FFT-Ueberlaeufe 0
K11 PASS sim_dl_mcs0_iv_m0 rc=0,21.5s
K11 PASS sim_dl_mcs4_fault_iv rc=0,22.3s
K11 PASS sim_dl_mcs5_iv_m1 rc=0,50.1s
K11 PASS sim_dl_mix_iv_m0 rc=0,123.2s
K11 PASS sim_ovd_wrap_iv_m0 rc=0,76.6s
K11 PASS sim_ul_rach_iv_m1 rc=0,26.8s
K11 PASS sim_dl_mcs0_m0 rc=0,0.9s
K11 PASS sim_dl_mcs0_m1 rc=0,2.4s
K11 PASS sim_dl_mcs1_m0 rc=0,1.0s
K11 PASS sim_dl_mcs1_m1 rc=0,2.6s
K11 PASS sim_dl_mcs2_m0 rc=0,1.1s
K11 PASS sim_dl_mcs2_m1 rc=0,2.8s
K11 PASS sim_dl_mcs3_m0 rc=0,0.7s
K11 PASS sim_dl_mcs3_m1 rc=0,2.6s
K11 PASS sim_dl_mcs3_t2 rc=0,1.1s
K11 PASS sim_dl_mcs4_m0 rc=0,1.1s
K11 PASS sim_dl_mcs4_m1 rc=0,3.5s
K11 PASS sim_dl_mcs5_m0 rc=0,1.4s
K11 PASS sim_dl_mcs5_m1 rc=0,3.6s
K11 PASS sim_dl_mcs6_m0 rc=0,1.4s
K11 PASS sim_dl_mcs6_m1 rc=0,2.7s
K11 PASS sim_dl_mcs6_t1 rc=0,2.7s
K11 PASS sim_dl_mix_fault rc=0,8.1s
K11 PASS sim_dl_mix_m0 rc=0,7.8s
K11 PASS sim_dl_mix_m1 rc=0,18.5s
K11 PASS sim_dl_mix_t1 rc=0,8.3s
K11 PASS sim_dl_mix_t2 rc=0,18.0s
K11 PASS sim_ovd_sat_m0 rc=0,4.4s
K11 PASS sim_ovd_sat_m1 rc=0,13.3s
K11 PASS sim_ovd_wrap_m0 rc=0,5.2s
K11 PASS sim_ovd_wrap_m1 rc=0,10.9s
K11 PASS sim_ul_mix_fault rc=0,18.8s
K11 PASS sim_ul_mix_m0 rc=0,8.4s
K11 PASS sim_ul_mix_m1 rc=0,19.2s
K11 PASS sim_ul_mix_nc_m0 rc=0,7.6s
K11 PASS sim_ul_mix_nc_m1 rc=0,19.4s
K11 PASS sim_ul_mix_t1 rc=0,7.4s
K11 PASS sim_ul_mix_t2 rc=0,7.1s
K11 PASS sim_ul_rach_m0 rc=0,0.5s
K11 PASS sim_ul_rach_m1 rc=0,1.6s
K11 PASS sim_ul_rach_t1 rc=0,0.5s
K7 PASS ccast_ovd_sat_m0 rc=0
K7 PASS ccast_ovd_sat_m1 rc=0
K7 PASS ccast_ovd_wrap_m0 rc=0
K7 PASS ccast_ovd_wrap_m1 rc=0
K7 PASS ccast_ovd_wrap_iv_m0 rc=0
K10 PASS dl_mix_m0_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mix_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mix_m0_s6_ebeneA bins=65152,abw=0,piloten=3840,pilot_abw=0,maskiert=0,symbole=1018,subframes_mit_piloten=16
K2 PASS dl_mix_m0_ebeneB s7_werte=139264,abw=0,s6_bins=65152,abw=0,satmarken=69632,abw=0
K3 PASS dl_mix_m0_dI16 werte=139264,max=1,verschieden=1211,maskiert=0(0_symbole)
K4 PASS dl_mix_m0_I12 verschieden=65_von_139264=0.0467%(grenze_0.1%)
K5 PASS dl_mix_m0_praeambeln symbole=6(soll_6),werte=816,abw=0
K1 PASS dl_mix_m0_pn_reset_kopfzeilen resets=2,abweichend=0
K10 PASS dl_mix_m1_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mix_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mix_m1_s6_ebeneA bins=65152,abw=0,piloten=3840,pilot_abw=0,maskiert=0,symbole=1018,subframes_mit_piloten=16
K2 PASS dl_mix_m1_ebeneB s7_werte=139264,abw=0,s6_bins=65152,abw=0,satmarken=69632,abw=0
K3 PASS dl_mix_m1_dI16 werte=139264,max=1,verschieden=1211,maskiert=0(0_symbole)
K4 PASS dl_mix_m1_I12 verschieden=65_von_139264=0.0467%(grenze_0.1%)
K5 PASS dl_mix_m1_praeambeln symbole=6(soll_6),werte=816,abw=0
K1 PASS dl_mix_m1_pn_reset_kopfzeilen resets=2,abweichend=0
K9 PASS dl_mix_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs0_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs0_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs0_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs0_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs0_m0_dI16 werte=17408,max=1,verschieden=126,maskiert=0(0_symbole)
K4 PASS dl_mcs0_m0_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs0_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs0_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs0_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs0_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs0_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs0_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs0_m1_dI16 werte=17408,max=1,verschieden=126,maskiert=0(0_symbole)
K4 PASS dl_mcs0_m1_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs0_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs0_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs0_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs1_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs1_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs1_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs1_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs1_m0_dI16 werte=17408,max=1,verschieden=142,maskiert=0(0_symbole)
K4 PASS dl_mcs1_m0_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs1_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs1_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs1_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs1_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs1_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs1_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs1_m1_dI16 werte=17408,max=1,verschieden=142,maskiert=0(0_symbole)
K4 PASS dl_mcs1_m1_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs1_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs1_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs1_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs2_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs2_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs2_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs2_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs2_m0_dI16 werte=17408,max=1,verschieden=183,maskiert=0(0_symbole)
K4 PASS dl_mcs2_m0_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs2_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs2_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs2_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs2_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs2_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs2_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs2_m1_dI16 werte=17408,max=1,verschieden=183,maskiert=0(0_symbole)
K4 PASS dl_mcs2_m1_I12 verschieden=7_von_17408=0.0402%(grenze_0.1%)
K5 PASS dl_mcs2_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs2_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs2_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs3_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs3_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs3_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs3_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs3_m0_dI16 werte=17408,max=1,verschieden=169,maskiert=0(0_symbole)
K4 PASS dl_mcs3_m0_I12 verschieden=6_von_17408=0.0345%(grenze_0.1%)
K5 PASS dl_mcs3_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs3_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs3_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs3_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs3_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs3_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs3_m1_dI16 werte=17408,max=1,verschieden=169,maskiert=0(0_symbole)
K4 PASS dl_mcs3_m1_I12 verschieden=6_von_17408=0.0345%(grenze_0.1%)
K5 PASS dl_mcs3_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs3_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs3_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs4_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs4_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs4_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs4_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs4_m0_dI16 werte=17408,max=1,verschieden=137,maskiert=0(0_symbole)
K4 PASS dl_mcs4_m0_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs4_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs4_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs4_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs4_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs4_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs4_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs4_m1_dI16 werte=17408,max=1,verschieden=137,maskiert=0(0_symbole)
K4 PASS dl_mcs4_m1_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs4_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs4_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs4_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs5_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs5_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs5_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs5_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs5_m0_dI16 werte=17408,max=1,verschieden=115,maskiert=0(0_symbole)
K4 PASS dl_mcs5_m0_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs5_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs5_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs5_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs5_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs5_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs5_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs5_m1_dI16 werte=17408,max=1,verschieden=115,maskiert=0(0_symbole)
K4 PASS dl_mcs5_m1_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs5_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs5_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs5_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mcs6_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs6_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs6_m0_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs6_m0_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs6_m0_dI16 werte=17408,max=1,verschieden=135,maskiert=0(0_symbole)
K4 PASS dl_mcs6_m0_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs6_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs6_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS dl_mcs6_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs6_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS dl_mcs6_m1_s6_ebeneA bins=8000,abw=0,piloten=480,pilot_abw=0,maskiert=0,symbole=125,subframes_mit_piloten=2
K2 PASS dl_mcs6_m1_ebeneB s7_werte=17408,abw=0,s6_bins=8000,abw=0,satmarken=8704,abw=0
K3 PASS dl_mcs6_m1_dI16 werte=17408,max=1,verschieden=135,maskiert=0(0_symbole)
K4 PASS dl_mcs6_m1_I12 verschieden=8_von_17408=0.0460%(grenze_0.1%)
K5 PASS dl_mcs6_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K1 PASS dl_mcs6_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS dl_mcs6_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS ul_mix_m0_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS ul_mix_m0_s6_ebeneA bins=65483,abw=0,piloten=3280,pilot_abw=0,maskiert=53,symbole=1024,subframes_mit_piloten=16
K2 PASS ul_mix_m0_ebeneB s7_werte=139264,abw=0,s6_bins=65536,abw=0,satmarken=69632,abw=0
K3 PASS ul_mix_m0_dI16 werte=136272,max=1,verschieden=1032,maskiert=2992(22_symbole)
K4 PASS ul_mix_m0_I12 verschieden=57_von_136272=0.0418%(grenze_0.1%)
K5 PASS ul_mix_m0_praeambeln symbole=0(soll_0),werte=0,abw=0
K8 PASS ul_mix_m0_maske altzellen=53,symbole=22,unwritten=0,s6_maskiert=53,s7_maskiert=2992
K1 PASS ul_mix_m0_pn_reset_kopfzeilen resets=410,abweichend=0
K10 PASS ul_mix_m1_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS ul_mix_m1_s6_ebeneA bins=65483,abw=0,piloten=3280,pilot_abw=0,maskiert=53,symbole=1024,subframes_mit_piloten=16
K2 PASS ul_mix_m1_ebeneB s7_werte=139264,abw=0,s6_bins=65536,abw=0,satmarken=69632,abw=0
K3 PASS ul_mix_m1_dI16 werte=136272,max=1,verschieden=1032,maskiert=2992(22_symbole)
K4 PASS ul_mix_m1_I12 verschieden=57_von_136272=0.0418%(grenze_0.1%)
K5 PASS ul_mix_m1_praeambeln symbole=0(soll_0),werte=0,abw=0
K8 PASS ul_mix_m1_maske altzellen=53,symbole=22,unwritten=0,s6_maskiert=53,s7_maskiert=2992
K1 PASS ul_mix_m1_pn_reset_kopfzeilen resets=410,abweichend=0
K9 PASS ul_mix_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS ul_rach_m0_ablauf abtastwerte=4421,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_rach_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS ul_rach_m0_s6_ebeneA bins=3776,abw=0,piloten=8,pilot_abw=0,maskiert=0,symbole=59,subframes_mit_piloten=1
K2 PASS ul_rach_m0_ebeneB s7_werte=8704,abw=0,s6_bins=3904,abw=0,satmarken=4352,abw=0
K3 PASS ul_rach_m0_dI16 werte=8432,max=1,verschieden=2,maskiert=272(2_symbole)
K4 PASS ul_rach_m0_I12 verschieden=0_von_8432=0.0000%(grenze_0.1%)
K5 PASS ul_rach_m0_praeambeln symbole=3(soll_3),werte=408,abw=0
K8 PASS ul_rach_m0_maske altzellen=0,symbole=0,unwritten=2,s6_maskiert=0,s7_maskiert=272
K1 PASS ul_rach_m0_pn_reset_kopfzeilen resets=1,abweichend=0
K10 PASS ul_rach_m1_ablauf abtastwerte=4421,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_rach_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K1 PASS ul_rach_m1_s6_ebeneA bins=3776,abw=0,piloten=8,pilot_abw=0,maskiert=0,symbole=59,subframes_mit_piloten=1
K2 PASS ul_rach_m1_ebeneB s7_werte=8704,abw=0,s6_bins=3904,abw=0,satmarken=4352,abw=0
K3 PASS ul_rach_m1_dI16 werte=8432,max=1,verschieden=2,maskiert=272(2_symbole)
K4 PASS ul_rach_m1_I12 verschieden=0_von_8432=0.0000%(grenze_0.1%)
K5 PASS ul_rach_m1_praeambeln symbole=3(soll_3),werte=408,abw=0
K8 PASS ul_rach_m1_maske altzellen=0,symbole=0,unwritten=2,s6_maskiert=0,s7_maskiert=272
K1 PASS ul_rach_m1_pn_reset_kopfzeilen resets=1,abweichend=0
K9 PASS ul_rach_strobe_128_gleich_390 cmp out.txt,s6.txt
K10 PASS dl_mix_t1_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mix_t1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS dl_mix_t1_raster_gleich_dl_mix_m0 cmp out.txt,s6.txt
K10 PASS ul_mix_t1_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_t1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS ul_mix_t1_raster_gleich_ul_mix_m0 cmp out.txt,s6.txt
K10 PASS dl_mcs6_t1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs6_t1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS dl_mcs6_t1_raster_gleich_dl_mcs6_m0 cmp out.txt,s6.txt
K10 PASS ul_rach_t1_ablauf abtastwerte=4421,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_rach_t1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS ul_rach_t1_raster_gleich_ul_rach_m0 cmp out.txt,s6.txt
K10 PASS dl_mix_t2_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mix_t2_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS dl_mix_t2_raster_gleich_dl_mix_m0 cmp out.txt,s6.txt
K10 PASS ul_mix_t2_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_t2_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS ul_mix_t2_raster_gleich_ul_mix_m0 cmp out.txt,s6.txt
K10 PASS dl_mcs3_t2_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS dl_mcs3_t2_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K9 PASS dl_mcs3_t2_raster_gleich_dl_mcs3_m0 cmp out.txt,s6.txt
K10 PASS ul_mix_nc_m0_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_nc_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K8 PASS ul_mix_nc_m0_ohne_maske s6_bins=65536,abw=0,s7_werte=139264,max=1,I12=58(0.0416%),ebeneB_abw=0,altzellen_im_stimulus=53
K10 PASS ul_mix_nc_m1_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ul_mix_nc_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K8 PASS ul_mix_nc_m1_ohne_maske s6_bins=65536,abw=0,s7_werte=139264,max=1,I12=58(0.0416%),ebeneB_abw=0,altzellen_im_stimulus=53
K9 PASS ul_mix_nc_raster cmp out.txt
K12 PASS dl_mix_fault_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K12 PASS dl_mix_fault_fehlerfaelle ungueltige_zellen=545(gemeldet_545),spaete_auftraege=76(underrun_76),fehlende_auftraege=15,nullsymbole=118,ebeneB_abw=0,s6_abw=0
K12 PASS ul_mix_fault_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K12 PASS ul_mix_fault_fehlerfaelle ungueltige_zellen=469(gemeldet_469),spaete_auftraege=63(underrun_63),fehlende_auftraege=38,nullsymbole=271,ebeneB_abw=0,s6_abw=0
K12 PASS dl_mcs4_fault_iv_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K12 PASS dl_mcs4_fault_iv_fehlerfaelle ungueltige_zellen=64(gemeldet_64),spaete_auftraege=9(underrun_9),fehlende_auftraege=4,nullsymbole=18,ebeneB_abw=0,s6_abw=0
K10 PASS ovd_sat_m0_ablauf abtastwerte=40869,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ovd_sat_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K6 PASS ovd_sat_m0_saettigung werte=81600,abw_model=0,abw_regel=0,ausserhalb_s16=1595(symbole_349),abw_zum_C_cast=1595,satmarken=1031(abw_0),fft_gleich_model_abw=0
K10 PASS ovd_sat_m1_ablauf abtastwerte=40869,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ovd_sat_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K6 PASS ovd_sat_m1_saettigung werte=81600,abw_model=0,abw_regel=0,ausserhalb_s16=1595(symbole_349),abw_zum_C_cast=1595,satmarken=1031(abw_0),fft_gleich_model_abw=0
K10 PASS ovd_wrap_m0_ablauf abtastwerte=40869,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ovd_wrap_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K7 PASS ovd_wrap_m0_c_cast werte=81600,abw_C_cast=0,umgelaufen=1595,abw_model_tx_wrap=0,satmarken=1031(abw_0)
K10 PASS ovd_wrap_m1_ablauf abtastwerte=40869,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ovd_wrap_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K7 PASS ovd_wrap_m1_c_cast werte=81600,abw_C_cast=0,umgelaufen=1595,abw_model_tx_wrap=0,satmarken=1031(abw_0)
K10 PASS ovd_wrap_iv_m0_ablauf abtastwerte=40869,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K10 PASS ovd_wrap_iv_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K7 PASS ovd_wrap_iv_m0_c_cast werte=81600,abw_C_cast=0,umgelaufen=1595,abw_model_tx_wrap=0,satmarken=1031(abw_0)
K9 PASS ovd_sat_raster cmp out.txt,fft.txt
K9 PASS ovd_wrap_raster cmp out.txt
K14 PASS dl_mix_iv_m0_ablauf abtastwerte=69701,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K14 PASS dl_mix_iv_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K14 PASS dl_mix_iv_m0_gleich_verilator cmp out.txt,s6.txt,job.txt,sum.txt
K14 PASS dl_mcs0_iv_m0_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K14 PASS dl_mcs0_iv_m0_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K14 PASS dl_mcs0_iv_m0_gleich_verilator cmp out.txt,s6.txt,job.txt,sum.txt
K14 PASS dl_mcs5_iv_m1_ablauf abtastwerte=8773,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K14 PASS dl_mcs5_iv_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K14 PASS dl_mcs5_iv_m1_gleich_verilator cmp out.txt,s6.txt,job.txt,sum.txt
K14 PASS ul_rach_iv_m1_ablauf abtastwerte=4421,n_bad=0,art_bad=0,kopf_bad=0,uebernahme_bad=0,s6_fehlt=0,s6_extra=0,platz_nicht_genau_einmal=0,tx_stb_nicht_3_takte=0,fft_ovf=0
K14 PASS ul_rach_iv_m1_keine_fehlerpulse underrun=0,cell_err=0,auftrag_wartete=0
K14 PASS ul_rach_iv_m1_gleich_verilator cmp out.txt,s6.txt,job.txt,sum.txt
K14 PASS ovd_wrap_iv_m0_gleich_verilator cmp out.txt,s6.txt,fft.txt,job.txt,sum.txt
K10 PASS takte_je_auftrag_dicht max=593(budget_8704=68x128)
K10 PASS takte_je_auftrag_mit_pausen max=1657(inkl._zufallspausen_des_treibers)
K13 PASS neg_N1 N1_Model-Sollwert_s7_+1_LSB:s7b_abw=1
K13 PASS neg_N2 N2_C-Sollwert_s6_Pilot_(Bin_46,_Subframe_9)_Vorzeichen:s6a_abw=1,pilot_abw=1
K13 PASS neg_N3 N3_C-Sollwert_s7_+2_LSB:groesser1=1,max=2
K13 PASS neg_N4 N4_C-Sollwert_Praeambel_+1_LSB:pre_abw=1
K13 PASS neg_N5 N5_Ausgabewert_des_DUT_(Q,_1_bit):s7b_abw=1,strobe_vergleich_rc=1
K13 PASS neg_N6 N6_Saettigungsmarke_der_Erwartung:sat_abw=1
K13 PASS neg_N7 N7_Ergebnis_des_C-Cast-Programms:cc_abw=1
K13 PASS neg_N8 N8_Stimulus:_eine_Zelle_(I)_um_2^12_LSB:s6a_abw=1,s6b_abw=1,s7b_abw=132
K13 PASS neg_N9 N9_Stimulus:_PN-Reset_eines_UL-Pilotsymbols_entfernt:auftrag=202,pilot_abw=4,s7b_abw=133
K13 PASS mutant_M1 PN-Reihenfolge_ab_Bin_0_statt_32:dl_mcs0:s6+ebeneB+ebeneA;ul_rach:s6+ebeneB+ebeneA;ul_mix:s6+ebeneB+ebeneA;dl_mcs4_fault:s6+ebeneB+ebeneA;ovd60_sat:s6+ebeneB;ovd60_wrap:s6+ebeneB
K13 PASS mutant_M2 CP-Lage_(n_+_59):dl_mcs0:ebeneB+ebeneA;ul_rach:ebeneB+ebeneA;ul_mix:ebeneB+ebeneA;dl_mcs4_fault:ebeneB+ebeneA;ovd60_sat:ebeneB+wandlung;ovd60_wrap:ebeneB+wandlung
K13 PASS mutant_M3 Pilot-Vorzeichen_vertauscht:dl_mcs0:s6+ebeneB+ebeneA;ul_rach:s6+ebeneB+ebeneA;ul_mix:s6+ebeneB+ebeneA;dl_mcs4_fault:s6+ebeneB+ebeneA;ovd60_sat:s6+ebeneB;ovd60_wrap:s6+ebeneB
K13 PASS mutant_M4 keine_Saettigung_(immer_Umlauf):ovd60_sat:ebeneB+wandlung
K13 PASS mutant_M5 Abrunden_statt_Abschneiden_zur_Null:dl_mcs0:ebeneB+ebeneA;ul_rach:ebeneB;ul_mix:ebeneB+ebeneA;dl_mcs4_fault:ebeneB+ebeneA;ovd60_sat:ebeneB+wandlung;ovd60_wrap:ebeneB+wandlung
K13 PASS mutant_M6 PN-Reset_wirkungslos:dl_mcs0:s6+ebeneB+ebeneA;ul_mix:s6+ebeneB+ebeneA;dl_mcs4_fault:s6+ebeneB+ebeneA;ovd60_sat:s6+ebeneB;ovd60_wrap:s6+ebeneB
K13 PASS mutant_M7 DATA-Plaetze_ohne_Zelle_nicht_genullt:dl_mcs0:s6+ebeneB+ebeneA+ablauf_tb;ul_mix:s6+ebeneB+ebeneA+ablauf_tb;dl_mcs4_fault:s6+ebeneB+ebeneA+ablauf_tb;ovd60_sat:s6+ebeneB+ablauf_tb;ovd60_wrap:s6+ebeneB+ablauf_tb
K13 PASS mutant_M8 Saettigungsmarke_fehlt:ovd60_sat:ebeneB+wandlung;ovd60_wrap:ebeneB+wandlung
K13 PASS mutant_M9 S0a/S0b_vertauscht:dl_mcs0:ablauf+ebeneB+ebeneA;ul_rach:ablauf+ebeneB+ebeneA;dl_mcs4_fault:ablauf+ebeneB+ebeneA
K13 PASS mutant_M10 verspaeteter_Auftrag_wird_trotzdem_gesendet:dl_mcs4_fault:ablauf+ebeneB+ebeneA+fehlerpulse
K13 PASS mutant_M11 Pilotwert_331_750:dl_mcs0:s6+ebeneB;ul_rach:s6+ebeneB;ul_mix:s6+ebeneB;dl_mcs4_fault:s6+ebeneB;ovd60_sat:s6+ebeneB;ovd60_wrap:s6+ebeneB
K13 PASS mutant_M12 Zelle_auf_Pilot-Platz_angenommen:dl_mcs4_fault:ablauf_tb+fehlerpulse
```

## 8. Synthese (informativ, kein Kriterium)

`make -C tb/ap21 synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns, nur Synthese; Datei
`synth_result.txt`, wird von `make all` nicht neu erzeugt):

| Einheit | LUT | FF | DSP48E1 | RAMB36 | RAMB18 | WNS-Schätzung |
|---|---:|---:|---:|---:|---:|---:|
| `hnap_ofdm_tx` gesamt (hierarchischer Bericht) | 757 (12 SRL) | 609 | 4 | 1 | 2 | +2,245 ns |
| davon `hnap_fft64` (27, invers, 18) | 440 | 355 | 4 | 1 | 0 | |
| davon Steuerung, Wandlung, Symbolpuffer | 258 | 246 | 0 | 0 | 1 | |
| davon `hnap_preamble_rom` | 41 | 0 | 0 | 0 | 1 | |
| davon `hnap_mseq` | 18 | 8 | 0 | 0 | 0 | |

Der engste Pfad liegt in `hnap_fft64` (gleicher Wert wie AP-14). `hnap_preamble_rom` allein: 9 LUT, 1 RAMB18.

## 9. Schnittstelle (Kurzfassung; vollständig in `docs/abweichungen/ap21.md` A1–A3)

- Auftrag (VR): `job_valid/job_ready, job_ent[11:0], job_send, job_cells`; der Auftrag für Symbol p + 1 wird in
  Periode p angenommen (frühestens im `tb_stb`-Takt mit `sym_start` von p) und ist 553 + (Takte bis `cell_end`)
  Takte später fertig (`sym_rdy`).
- Zellen (V, N1): `cell_valid, cell_bin[5:0], cell_i/q[19:0]` s20.8, **plus `cell_end`** (= `hnap_mapper.sym_done`
  von AP-20); Reihenfolge beliebig; ungültige Zellen → `err_cell`.
- Ausgabe: `tx_stb` 3 Takte nach `tb_stb`, `tx_i/q` s16, `tx_sat` (Sättigungsmarke des Abtastwerts), `tx_n`.
- Fehler: `err_underrun` (→ `ERR_STATUS.budget`), `err_cell`, `err_fft_ovf` (nicht erreichbar).

## 10. Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- Ebene A: `ref/vectors/<satz>/s6_ifft_in.txt` (`round(·8196·256)`), `s7_time_i16.txt`, Kopfzeilen `type`/`pn_reset`.
- Ebene B: `model/hnap_fxp/tx.py` (`run_set`, `OfdmTx`, FMT_M1) – ohne Änderung aufgerufen; für den
  Übersteuerungssatz ist nur das Konstellations-ROM des Formats durch die Identität ersetzt.
- C-Cast: `ap21_ccast.c`, mit gcc übersetzt, auf den IFFT-Ausgangswerten des RTL.
- Stimulus: Zellen aus `s5_map_freq.txt` (C) über `tables/const_*.txt` (C) und das Mapper-ROM
  `rtl/rom/const_*_s20p8.hex` (bis Stufe 3: `tb/apm1/rom_request/`, Datenworte bitgleich, `tb/ap01` K12d); Aufträge aus `rtl/rom/symtab_v1.hex`. `ap21_prep.py` prüft beim Erzeugen,
  dass jede Zelle des Models aus der C-Datei kommt.
- Die Testbench schreibt nur Dateien; bewertet werden Dateivergleiche (`ap21_check.py`, `cmp`) und Exit-Codes.

## 11. OFFEN

1. **ROM-Ablage (ARCH §17 W1):** ~~`twiddle64_tx_s20p18.hex` liegt weiter in `tb/apm1/rom_request/`~~ **[Stufe 4]
   erledigt:** `tools/gen_roms.py` erzeugt das ROM nach `rtl/rom/` (Datenworte bitgleich, `tb/ap01` K12); dieser Lauf
   bindet es von dort über `TW_FILE` ein. Das Board-Build-Skript trägt `rtl/rom/*.hex` als Memory Files ein.
2. **Naht zu AP-20/AP-22:** `cell_end` ist eine Ergänzung zu ARCH §6.8 N1 (dort nicht genannt). Der derzeitige Kopf
   von `rtl/hnap_mapper.v` (AP-20, gleichzeitig in Arbeit) nennt `sym_done` als `cell_end`; gegeneinander simuliert
   sind die beiden Module nicht – das ist AP-22.
3. **Zuordnung Auftrag → Symbol** nur über die Symbolperiode (A2). Bietet `hnap_tx_ctl` einen Auftrag vor dem
   `sym_start` der Periode an, in der er gelten soll, wird er ein Symbol zu früh gesendet. Eine Prüfung mit
   Symbolnummer im Auftrag gibt es nicht; AP-22 muss den Vertrag einhalten und prüfen.
4. **PN nach einem verworfenen Auftrag** (A2): verbraucht wie bei einem gesendeten Symbol. Die Referenz hat keinen
   solchen Fall; ob die Gegenstelle danach die richtige Pilot-Phase erwartet, hängt davon ab, dass der Empfänger die
   PN je Symbol fortschaltet (UE-Empfänger: ja, er sieht ein Pilot-Symbol mit falschen Werten nur als Störung).
5. **Pegelbezug am Gerät:** die PL gibt I16 = 8196·x aus wie die Referenz; was der AD9361 daraus macht (nur
   `[15:4]` wirkt, ARCH §4.4) und der Pegel nach `hnap_rate_tx` (`RATE_SHIFT.tx`) sind nicht Teil dieses Pakets.
6. **Ebene-A-Vergleich der Präambelsymbole in `s6`:** entfällt, weil die PL Präambeln ohne IFFT aus der I16-Tabelle
   sendet (ARCH §6.4); sie sind in `s7` exakt verglichen (K5).
