# AP-42 – Board: T10 nicht mehr als PTT, optionaler PTT-Ausgang G15 (Vorgabe aus), DAC5311-Stifte H18/F19/F20, R9-Kommentar, report_io – Abnahmeprotokoll

Abnahme am 2026-11-25 nach `scratch/korrektur/KORREKTURPLAN.md` „## AP-42“. Reihenfolge: Quelltext, `make -C tb/ap42 vorab`
(03:19, alles ohne Bau), dann der **eine** Vivado-Bau `GIT_OPTIONAL_LOCKS=0 flock …/scratch/korrektur/schwer.lock
make -C tb/ap41 all` (in der Warteschlange ab 03:19:52, Sperre ab 03:29, Ende 03:36:59, **Exit 0**), danach
`make -C tb/ap42 abnahme` (**Exit 0**, `HNAP_TB_RESULT ap42 PASS checks=52 failed=0`) und `make -C tb/ap42 all`
(**Exit 0**, `HNAP_TB_RESULT ap42 PASS checks=51 failed=0 secs=13`). Alle Zahlen stammen aus diesen Läufen
(`scratch/ap42/ap41_make.log`, `scratch/ap42/ap42_abnahme.log`, `scratch/ap42/ap42_all.log`,
`tb/ap41/build/out/reports/`, `tb/ap42/build/protokoll.md`, `tb/ap42/build/summary.json`). Spätere Läufe überschreiben
dieses Protokoll nicht.

**Gesamtergebnis: alle Abnahmekriterien K1–K11 erfüllt.** WNS +0,213 ns, WHS +0,017 ns, 0 verletzte Endpunkte.

**Nachschärfung 2026-11-25 (§9):** die vier kleineren Befunde der unabhängigen Abnahme sind bearbeitet, ohne
`board/`, `rtl/`, `tb/ap41/run_ap41.py`, `tb/ap41/tb_ap41_board.v` oder `tb/ap41/build/out/` zu ändern und ohne
Vivado. Neuer Lauf `make -C tb/ap42 all` (2026-11-25 07:13:59): **Exit 0**, `HNAP_TB_RESULT ap42 PASS checks=61
failed=0 secs=15` (vorher 51 harte Prüfungen; neu `s3_ap41_kopf`, `s3_ap41_lieferumfang`, `s3_ap41_methodik`,
`s3_ap41_zeitreserve`, `s7_streng_w1` und fünf Gegenproben; keine Prüfung entfernt oder entschärft).
`tb/ap41/RESULT.md` ist ohne Vivado neu erzeugt (`make -C tb/ap41 recheck` = `run_ap41.py --reuse`,
`VIVADO=/bin/false`, 07:10, `AP41_RESULT PASS failed=0 of 55`); `tb/ap41/build/out/` ist dabei bytegleich und
zeitgleich geblieben (190 Dateien, sha256/Größe/mtime vor = nach), `sha256sum -c tb/ap41/build/out/quellen.sha256`
81/81 OK.

## 1. Vorbedingung des Baus (AP-56 T0, Aufgabe 1)

Beim Start von Vivado (03:29:32) protokolliert von `scratch/ap42/watch_vorbedingung.sh` (nur lesend) nach
`scratch/ap42/vorbedingung_beim_start.txt`: `lane_A3.out` Zeile 5 `EXIT=0`; `pgrep -af '[r]un_all.sh'` und
`pgrep -af '[V]tb'` ohne Treffer (rc 1); `pgrep -x vivado` nur der eigene Bau; `schwer.lock` gehalten von genau
`flock …/schwer.lock make -C tb/ap41 all`. Vorher (03:19–03:29) hielt AP-51 die Sperre für seinen AP-50-Lauf; der
Bau hat gewartet. Vor dem Bau wurde der alte Bau `tb/ap41/build/` nach `scratch/ap42/ap41_build_vorher/` verschoben
(Grund: `docs/abweichungen/ap42.md` §3 Nr. 1).

## 2. Abnahmekriterien

| Kriterium | Prüfung | Messwert | Ergebnis |
|---|---|---|---|
| K1 | `make -C tb/ap41 all` unter der Sperre Exit 0; alle bisherigen Prüfungen L, B, K0–K4, D und 15 Gegenproben G | Exit 0, `AP41_RESULT PASS failed=0 of 55 (461 s)`, Vivado 451 s; L: `lint_hnap_top_bd`, `lint_hnap_board_top`, `lint_tb_ap41_board` je PASS; B: `board_tb_ptt1`, `board_tb_ptt0` je 4000 Durchläufe 0 Fehler, `mutant_B1`…`B7` je „PTT=1 scheitert, PTT=0 scheitert“; K0 HNAP4PlutoSDR 0/0 Zeilen; K1 WNS 0,213 / WHS 0,017 / WPWS 0,264 ns, rx_clk 4 ns; K2 0 Critical, 599 Endpunkte alle mit Ausnahme, 22 Muster wie erwartet, 0 Meldungen ohne Objekt; K3 21 183 LUT = 39,82 %; K4 openwifi 6937/6937 Einträge, 0 verschieden; D: `d_ps7` (290 gleich, 4 Abweichungen wie festgelegt), `d_ad9361` 19 gleich, `d_adressen`, `d_netze` 13 + 3, `d_rom_dateien` 20/20, `d_blackbox` 0, `d_huelle_ports` 48 Ports ohne Unterschied (Block-Design unverändert); G: alle 15 Gegenproben erkannt | **erfüllt** |
| K2 | `tb/ap41/build/out/reports/summary.txt`; LUT-Anteil ≤ 60 % | `result=bit_ok`, `wns=0.213`, `whs=0.017`, `fail_setup=0`, `fail_hold=0`, `part=xc7z020clg400-1`; Slice LUTs 21 183 von 53 200 = 39,82 % | **erfüllt** |
| K3 | `make -C tb/ap42 all` Exit 0, S0–S7 erfüllt | Exit 0, 51 harte Prüfungen, 0 nicht erfüllt (`make … abnahme`: 52/52). Nachschärfung 07:13:59: Exit 0, 61 harte Prüfungen (S0 6, S1 7, S2 9, S3 14, S4 13, S5 1, S6 9, S7 2), 0 nicht erfüllt | **erfüllt** |
| K4 (S0) | `tools/lint.sh` für die vier Parameterkopien `build/lint/k<PTT><EXT>/hnap_board_top.v` und `--tb` für beide Testbenches | k00, k01, k10, k11, `tb_ap42_board.v`, `tb_ap42_defaults.v`: je `HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK` | **erfüllt** |
| K5 (S1) | `libresdr_hnap.xdc` gegen TV2 `libresdr_tetra.xdc` (nur gelesen) | 58 gemeinsame Ports, 0 Abweichungen in PACKAGE_PIN/IOSTANDARD/DIFF_TERM/PULLTYPE; nur TETRA: `iic_scl`, `iic_sda`; nur HNAP: `ptt_ext`; dac_sync H18, dac_sclk F19, dac_din F20, ptt_ext G15, je LVCMOS33, nur die Schlüssel PACKAGE_PIN/IOSTANDARD; 59 Stifte für 59 Ports, keiner doppelt; G15 in 5 durchsuchten Dateien (4 unter TV2/constraints/, openwifi system.xdc) kein Treffer; 59 Port-Bits im Verilog = 59 in der XDC | **erfüllt** |
| K6 (S2) | `tb_ap42_defaults.v` ohne Parameterüberschreibung ≥ 4000 Durchläufe; `tb_ap42_board.v` in vier Kombinationen; Mutanten B8–B11 | Vorgaben: `it=4000 errors=0`, ptt_o 0: 1997-mal, 1: 2003-mal, gpio_t[40] 0: 2016, 1: 1984 (gpio_ctl[0] nach der Tristate-Regel von EMIO 41–46, ptt_ext immer 0, dac_* = gpio_o[53:51]); board p00/p01/p10/p11 je 4000 Durchläufe 0 Fehler (ptt_ext = 1 in 2025 Durchläufen nur bei PTT_EXT = 1); B8 4/4 scheitern, B9 4/4, B10 scheitert bei p00/p10, B11 bei p01/p10 → alle erkannt | **erfüllt** |
| K7 (S3) | `sha256sum -c tb/ap41/build/out/quellen.sha256` von F aus, Dateiliste = Glob; `reports/io.rpt` über die Spaltenköpfe | rc 0, 81 OK; 81 Einträge = Glob (`board/*.v`, `board/constraints/*.xdc`, `board/scripts/*.tcl`, `rtl/hnap_*.v`, `rtl/rom/*.hex`), sortiert; alle fünf Spalten vorhanden, 400 Zeilen; dac_sync H18 / dac_sclk F19 / dac_din F20 / ptt_ext G15 je LVCMOS33 OUTPUT; Pin Name G15 = `IO_L19N_T3_VREF_35` (Gegenprobe zu hz12.md:122); gpio_ctl[0] T10 LVCMOS25 **BIDIR**; alle 59 XDC-Ports auf ihrem Stift mit ihrer IO-Norm. Nachschärfung: dazu hart die festen Texte in `tb/ap41/RESULT.md` – Kopf `make -C tb/ap41 recheck` vom 07:10 = `build/summary.json`; Lieferumfang ohne „Keine Datei eines anderen Pakets geändert“, 8 von AP-42 geänderte Dateien und `docs/abweichungen/ap42.md` genannt; TIMING-18 × 32 an denselben 12 Stiftnamen wie `methodology.rpt` (ohne `gpio_ctl`), kein HPDR-1/RPBF-3; OFFEN 6 +0,338 / +0,213 / +0,017 ns = `summary.txt` | **erfüllt** |
| K8 (S4) | Gegenproben | XDC H18/F19 vertauscht → `s1_dac`, `s1_gleich_tetra` scheitern; G15 → K14 → `s1_ptt_ext`; dac_din LVCMOS25 → `s1_dac`, `s1_gleich_tetra`; ohne ptt_ext-Zeile → `s1_ptt_ext`, `s1_portmengen`, `s1_ports_vollstaendig`; io.rpt mit ptt_ext auf K14 → `s3_io_ptt_ext` (+ G15-Pin-Name, alle Ports); Vorgabe PTT_GPIO_CTL0 = 1 → tb_ap42_defaults 4092 Fehler; Vorgabe PTT_EXT_G15 = 1 → 2003 Fehler; quellen.sha256 mit geänderter Prüfsumme (libresdr_hnap.xdc) → `sha256sum -c` rc 1. Nachschärfung: `tb/ap41/RESULT.md`-Kopien mit OFFEN 6 „je rund +0,25 ns, WHS +0,014 ns“ → `s3_ap41_zeitreserve`; TIMING-18 zusätzlich `gpio_ctl[3:0]` → `s3_ap41_methodik`; „Keine Datei eines anderen Pakets geändert.“ → `s3_ap41_lieferumfang`; falsches Make-Ziel im Kopf → `s3_ap41_kopf`; untergeschobene Datei `tb/ap53/gegenprobe_w1.txt` mit mtime 30 min vor Ende W1 → `s7_streng_w1` | **erfüllt** |
| K9 (S5) | rtl/ gegen `scratch/abnahme_konsol/sha_quellen_nach.txt` | 115 Einträge, 115 Dateien, 0 abweichend | **erfüllt** |
| K10 (S6) | Diff gegen `scratch/korrektur/basis/tree` | hnap_board_top.v entfernt 16, 17, 18, 20, 26, 80, 119, 120, 121; libresdr_hnap.xdc entfernt 6, 7, 41 (Kommentare), hinzu 7 Kommentarzeilen und genau die vier set_property-Zeilen; hnap_top_bd.v nur 14 (alt/neu Kommentar); create_bd.tcl nur 4 Zeilen mit `#`, direkt vor `set ps7_cfg {`; build_hw.tcl entfernt 9, hinzu Ersatz-Kommentar und `report_io -file $RPT_DIR/io.rpt`; tb_ap41_board.v entfernt 12, 13, 56, Prüfbedingungen 129-164 (36 Zeilen) unverändert im neuen Text; run_ap41.py keine entfernte Zeile (12 hinzu); ap41_report.py entfernt 332, 380-382; übrige 14 Dateien unter board/ und tb/ap41/ bytegleich. Nachschärfung: ap41_report.py entfernt 87, 88, 94, 105, 332-334, 380-382, 394 – erlaubt ist ausdrücklich erweitert um 87, 88, 94, 105, 394 (je Zeile begründet in `run_ap42.py` `s6_regel` und `docs/abweichungen/ap42.md` „Nachschärfung 2026-11-25“), zusätzlich verlangt: die alten festen Texte stehen nicht mehr im neuen Text; alle übrigen Dateien und Regeln wie oben | **erfüllt** |
| K11 (S7) | `find F -path '*/scratch' -prune -o -newer beginn.merker -type f -print`, gefiltert auf AP-42 | 1505 Dateien; AP-42: 796 (16 Quellen/Skripte/Protokolle, 780 Erzeugnisse unter tb/ap41/build/ und tb/ap42/build/); AP-51 246, AP-52 457, AP-56 6; außerhalb AP-42/51/52/56: keine (streng, `make … abnahme`, hart). Nachschärfung: `s7_streng_w1` hart auch in `make all` – von den Dateien hinter dem Merker liegen alle mit mtime bis zum Ende von W1 für AP-42 (2026-11-25 03:55:47, Ende der unabhängigen Abnahme) in AP-42/51/52/56: 662 Dateien (AP-42 569, AP-51 81, AP-52 6, AP-56 6; Lauf 07:13:59), außerhalb keine. `make … abnahme` (ohne Zeitfenster) scheitert jetzt erwartungsgemäß an `s7_streng` (Dateien von AP-53/54/55 aus W2/W3, `scratch/ap42/ap42_abnahme_nachschaerfung.log`) | **erfüllt** |

## 3. Bau im Vergleich zum Stand vor AP-42

Vorher: `scratch/stufe4/bericht_konsolidierung.md:69,71,73` (zur Laufzeit gegen die Datei geprüft), Einzelwerte je
Takt und `u_ptt` aus dem beiseitegelegten Bau `scratch/ap42/ap41_build_vorher/out/reports/`.

| Größe | vorher | nach AP-42 |
|---|---|---|
| WNS gesamt | +0,247 ns | **+0,213 ns** |
| WNS `clk_fpga_0` / `rx_clk` | +0,247 / +0,260 ns | +0,338 / +0,213 ns |
| WHS gesamt | +0,014 ns | **+0,017 ns** |
| verletzte Endpunkte Setup / Hold | 0 / 0 | 0 / 0 (von 62 070 / 62 006) |
| Slice LUTs | 21 193 = 39,84 % | **21 183 = 39,82 %** |
| FF / DSP / RAMB36 + RAMB18 | 21 558 / 35 / 45 + 21 | 21 557 / 35 / 45 + 21 |
| Bonded IOB | 55 | 59 (+ dac_sync, dac_sclk, dac_din, ptt_ext) |
| `u_ptt` (informativ) | 58 LUT, 36 FF | 58 LUT, 35 FF |
| Methodik / DRC | HPDR-1 × 1, RPBF-3 × 1 (gpio_ctl[0]), TIMING-18 × 36 | ohne HPDR-1/RPBF-3, TIMING-18 × 32 (gpio_ctl[0..3] nicht mehr dabei) |

Die Reserve im 4-ns-Takt `rx_clk` ist um 47 ps kleiner, die von `clk_fpga_0` um 91 ps größer; die Gesamt-WNS liegt
jetzt bei `rx_clk`. Ursache ist die neue Platzierung, nicht die Logik: `rtl/` ist unverändert (S5), die Stiftebene
hat nur Zuweisungen ohne Register. Bei `u_ptt` fällt mit `PTT_GPIO_CTL0 = 0` und `PTT_EXT_G15 = 0` das
Ausgangsregister `ptt_o` ohne Verbraucher weg (36 → 35 FF). Keine Lockerung, keine Direktivenänderung, ein Bau.

Lieferbitstrom (`tb/ap41/build/out`): `hnap_libresdr.bit` 4 045 674 B (SHA-256 `583fa237c0c6…`),
`hnap_libresdr.bit.bin` 4 045 568 B (`79b10e903cee…`), `hnap_libresdr.xsa` 316 991 B (`9ab8e074fb6f…`),
`quellen.sha256` (81 Einträge, 03:29:27, vor dem Vivado-Start geschrieben).

## 4. Prüfungen ohne Bau vor dem Bau (Aufgabe 1)

`make -C tb/ap42 vorab` um 03:19 (`scratch/ap42/vorab_make.log`, `vorab_protokoll.md`): `AP42_VORAB PASS checks=39
failed=0`. S3 war dort nur Information und meldete gegen den alten Bau „`tb/ap41/build/out/quellen.sha256` fehlt“
und „make -C tb/ap41 all zuerst“ – der Frischenachweis erkennt also einen Bau ohne quellen.sha256.

## 5. Fremdbäume und Basis

`find tetra-v2 tetra-zynq-phy hnap/refs hnap/HNAP4PlutoSDR /home/kevin/openwifi -newer beginn.merker`: 0 Zeilen;
`git --no-optional-locks status --short` in HNAP4PlutoSDR, liquid-dsp, libfec: je 0 Zeilen; openwifi-Zeitstempelprobe
des Baus (tb/ap41 K4) 0 verschieden. `scratch/korrektur/basis/` und `scratch/abnahme_konsol/` nur gelesen.

## 6. OFFEN

1. ~~Feste Texte in `tb/ap41/ap41_report.py` außerhalb der Plan-Zeilen 330-334/378-384 bleiben unverändert und sind
   nach AP-42 ungenau.~~ **Erledigt in der Nachschärfung 2026-11-25 (§9):** Lieferumfang, Einordnung TIMING-18 und
   OFFEN 6 kommen jetzt aus den Berichten bzw. nennen AP-42; der Kopf nennt bei `--reuse` das richtige Make-Ziel;
   `tb/ap41/RESULT.md` ist neu erzeugt und wird von `s3_ap41_*` gegen die Berichte geprüft.
2. Die Zeitreserve bleibt klein (+0,213 ns in `rx_clk`); jede spätere Änderung an Stiftebene oder RTL verlangt einen
   neuen Bau und den Blick in `impl_timing.rpt`.
3. Dokumentabschnitte für die Schlusskonsolidierung: `docs/abweichungen/ap42.md` §5.
4. Zeilenangabe im R9-Kommentar `board/scripts/create_bd.tcl:47` („tb/ap41/ap41_check.py:438-450“; der Prüfblock
   `d_ps7` reicht von 436 bis 450, 438-450 ist die Auswertung): bleibt stehen, weil jede Änderung an `board/` den
   Frischenachweis `quellen.sha256` ungültig macht (S3) und einen zweiten Bau verlangt; beim nächsten Board-Bau
   berichtigen (`docs/abweichungen/ap42.md` „Nachschärfung 2026-11-25“ Nr. 4).

## 7. Nur am Gerät

- Wirkung des DAC5311 über H18/F19/F20 auf den VCTCXO (Messpunkt M5); Ablage < 5 Hz mit dem Wert 141 nur für TETRA
  an Board 1 belegt (TV2/docs/spec/01_PLATFORM.md:2345-2349).
- Ob der DAC5311 seinen Wert beim Umladen des PL behält (R6, docs/11:258-259).
- Pegel an G15/CN1 mit der Vorgabe 0 gegen eine etwaige Beschaltung von CN1, und mit `PTT_EXT_G15 = 1` an einer
  externen Endstufe.
- Wirkung von T10 als Tristate (EMIO 40) am AD9363.
- Laden dieses Bitstroms über den FPGA-Manager (Ladeweg nur für TETRA belegt, docs/11:425-430).

## 8. Aufrufe

- `make -C tb/ap42 all` – S0–S7 hart, S7 mit den Schreibbereichen aller Pakete (für Schlussprüfung 3); Exit ≠ 0 und
  „make -C tb/ap41 all zuerst“, wenn quellen.sha256 fehlt oder nicht zu den Quellen passt. Startet nie Vivado.
- `make -C tb/ap42 abnahme` – wie all, S7 streng (AP-42, AP-51, AP-52, Vorgänger AP-56) ohne Zeitfenster; nur bis
  zum Beginn von W2 erfüllbar. K11 trägt seit der Nachschärfung `s7_streng_w1` in `make all`.
- `make -C tb/ap42 vorab` – vor einem Bau; S3 nur informativ.

## 9. Nachschärfung 2026-11-25

Befunde aus `scratch/korrektur/wf_umsetzung_ergebnis.json` (AP-42, `open_issues`). Nachweis in einer Kopie
(`scratch/nachschaerfung_ap42/nachweis.py`, Protokoll `nachweis.log`/`nachweis.json`): dieselbe Kopie einmal mit den
Prüfungen vor der Nachschärfung (aus `scratch/korrektur/stand_vor_nachschaerfung.tar.gz`) und einmal mit den neuen.

| Fall | Befund | Mutant | alte Prüfungen (`make all`) | neue Prüfungen (`make all`) |
|---|---|---|---|---|
| V | – | keiner | Exit 0, 51/51 | Exit 0, 61/61 |
| N1 | 1: K11/S7 in `make all` nur Information | Datei `tb/ap53/w1_fremd.txt` (Bereich AP-53) mit mtime 2026-11-25 03:20 (in W1) | Exit 0, `s7_streng` nur INFO – **überlebt** | Exit 1, `s7_streng_w1` scheitert |
| N2 | 3: feste Texte in `tb/ap41/RESULT.md` | das gelieferte `tb/ap41/RESULT.md` (OFFEN 6 +0,25/+0,014 ns, „Keine Datei eines anderen Pakets geändert“, TIMING-18 mit `gpio_ctl`) | Exit 0 – **überlebt** | Exit 1, `s3_ap41_lieferumfang`, `s3_ap41_methodik`, `s3_ap41_zeitreserve` scheitern |
| N3 | 3 (beim Schließen gefunden): Kopf bei `--reuse` | `tb/ap41/RESULT.md` vom alten `ap41_report.py` auf einem `recheck`-Lauf („Lauf `make -C tb/ap41 all`“, „wiederholt mit `make -C tb/ap41 nodbg`“) | Exit 0 – **überlebt** | Exit 1, u. a. `s3_ap41_kopf` scheitert |
| N4 | 3: Rückfall auf die alten festen Texte | altes `tb/ap41/ap41_report.py` | (gelieferter Stand) | Exit 1, `s6_ap41_report.py` scheitert („alte feste Texte noch vorhanden“) |

Ergebnis `NACHWEIS PASS 9/9 Fälle wie erwartet`. Befund 2 (früherer `make -C tb/ap56 all`) ist ein Prozesshinweis;
in der Nachschärfung wurde `make -C tb/ap56 all` nicht gefahren. Befund 4 (R9-Kommentar) bleibt nach der Sonderregel
stehen (§6 Nr. 4). Einzelheiten je Punkt: `docs/abweichungen/ap42.md` „Nachschärfung 2026-11-25“.

Hauptbaum: `make -C tb/ap41 recheck` mit `VIVADO=/bin/false GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1`
(`scratch/ap42/ap41_recheck_nachschaerfung.log`, Exit 0, 55/55, 11 s), vorher in der Kopie geprobt (Kopie und
Hauptbaum: Schnappschuss von `tb/ap41/build/out/` vor = nach). Danach `make -C tb/ap42 all`
(`scratch/ap42/ap42_all_nachschaerfung.log`): Exit 0, `checks=61 failed=0`. Bitstrom unverändert: `.bit`
`583fa237c0c6…`, `.bit.bin` `79b10e903cee…`, `.xsa` `9ab8e074fb6f…`.

## 10. Nachtrag 2026-11-25 (Schlusskonsolidierung)

Am Ende angefügt; die Zeilen oben sind unverändert (andere Dokumente zitieren sie). Diese Datei wird von Hand
gepflegt (Zeile 9-10; `run_ap42.py` schreibt nur `build/protokoll.md` und `build/summary.json`, `run_ap42.py:1337,1351`).
Stand nach der Nacharbeit zur unabhängigen Gegenprüfung (Abschnitt „Nacharbeit“ unten); Zahlen, die sich mit der Zeit
ändern, sind als Momentaufnahme mit Uhrzeit des Laufs angegeben.

**Anlass.** Schlussprüfung 3 (`make -C tb/ap42 all`) bestand in der vorgeschriebenen Reihenfolge vor jeder
Dokumentänderung (13:28, `checks=61 failed=0`, `scratch/korrektur/schluss/p3_make_ap42.log`). Seit der
Schlusskonsolidierung (Schlussprüfung 10: ARCH, PLAN, D07, docs/11, `make -C tb/ap31 all`, UEBERGABE.md/BERICHT.md;
Prüfbefunde A2/A3: tb/ap01) endete er mit Exit 2, einziges FAIL `s7_nur_erlaubte`: 978 Dateien außerhalb aller
Schreibbereiche, alle aus diesen Schritten (17:33, `scratch/korrektur/schluss/abschluss/ap42_make.log`, Zuordnung
`…/abschluss/s7_zuordnung.out`), weil die Schlusskonsolidierung im Plan keinen Schreibbereich hatte. Die steuernde
Sitzung hat ihn um 18:37 nachgetragen und nach der Gegenprüfung (Hinweis A-2) enger gefasst:
`scratch/korrektur/korrekturplan.json` Schlüssel `final_writes` (id SCHLUSS), jetzt **11 Einträge**:
`docs/ARCHITEKTUR.md`, `docs/IMPLEMENTIERUNGSPLAN.md`, `docs/07_libresdr_plattform.md`,
`docs/11_abgleich_tetrav2_libresdr.md`, `UEBERGABE.md`, `BERICHT.md`, `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`,
`tb/ap01/build/`, `docs/abweichungen/ap01.md`, `tb/ap31/build/` (zuerst 9 mit ganz `tb/ap01/`);
`KORREKTURPLAN.md:644-659`; `packages` unverändert. Beide Dateien hier nur gelesen.

**Geändert** (nur `tb/ap42/run_ap42.py`, `tb/ap42/Makefile` Kommentar :10-12, diese Datei,
`docs/abweichungen/ap42.md` §8; Stand davor in `scratch/ap42/nachtrag/vorher/` mit `sha256_vorher.txt`):

- `run_ap42.py:752-775` Konstanten (`SCHLUSS_VERBOTEN`, `SCHLUSS_GP` mit den 11 Einträgen, `SCHLUSS_AUSSEN`,
  `SCHLUSS_SCHLECHT`), `:777-795` `schluss_eintrag_fehler`, `:798-815` `s7_bereiche`: liest
  `final_writes.files_write`. Fehlt der Schlüssel: kein Schlussbereich, S7 wie vorher. Ist `files_write` keine Liste
  oder ein Eintrag unzulässig: neue harte Prüfung **`s7_schluss_schutz`** FAIL, und der **ganze** Bereich gilt nicht.
  Unzulässig: kein Text, leer, absolut, nicht in Normalform (Teil leer, `.` oder `..`), unter `rtl/` oder `board/`
  (Groß-/Kleinschreibung egal) oder ein Anfang von `rtl/` bzw. `board/` (`r`, `rtl`, `boa` …).
- `:818-838` `s7_teile`: die Zuordnungsschleife, bis zum Nachtrag wörtlich in `s7`; neu nur: eine Datei ohne
  Paketbereich kommt in den Schlussbereich statt nach `fremd_alle`, wenn sie dort liegt. `fremd_streng` (`s7_streng`)
  bleibt unberührt.
- `:841-844` `s7` liest Plan und find-Ausgabe, `:847-897` `s7_auswerten` wertet aus (Nacharbeit: getrennt, Zeilen
  wortgleich, damit Gegenproben genau diese Bedingungen fahren): `s7_schluss_schutz` (:871), `s7_nur_erlaubte` (:874)
  lässt den Schlussbereich zu, der Messwert nennt ihn getrennt („Schlussbereich SCHLUSS (final_writes, Nachtrag
  2026-11-25): N Dateien, davon Quellen/Dokumente […] und K Erzeugnisse unter build/; je Eintrag …“). Ohne den
  Schlüssel ist der Messwert wortgleich wie vorher.
- `:926-1003` `s4_schluss`, `:1006-1141` `s4_s7_selbst` (Aufrufe `main` :1329-1330): neun Gegenproben, rein
  rechnend; Kopfkommentar :25-32, :37.

**Ausdrücklich nicht geändert:** `s7_streng` (Bedingung, Kriterium, Messwert, `hard=streng`), `s7_streng_w1` (`s7_w1`,
`_je`, `W1_BIS`, `STRENG_IDS`), `bereich`, `s4_w1`, `s4`, S0–S6; beide strengen Prüfungen benutzen den Schlussbereich
nie. Belege: Quelltextvergleich je Funktion alt/neu – außer `s7` und `main` alle alten Funktionen wortgleich, der
20-zeilige Block `s7_streng`/`s7_streng_w1` steht wortgleich in `s7_auswerten`;
`scratch/ap42/nachtrag/gleichwertigkeit.py` (`gleichwertigkeit.log`, Lauf nach der Nacharbeit mit dem Plan der
11 Einträge; erste Runde `gleichwertigkeit_runde1.log`): alte und neue S7 auf **derselben** find-Liste (23 508
Dateien), je für `make all` und `make abnahme` – Plan ohne `final_writes` (Kopie `plan_ohne_final_writes.json`):
`s7_nur_erlaubte`, `s7_streng`, `s7_streng_w1` in ok, hart und Messwert wortgleich; Plan mit `final_writes`:
`s7_streng`, `s7_streng_w1` wortgleich, `s7_nur_erlaubte` alt FAIL → neu PASS; `GLEICHWERTIGKEIT PASS`.

**Lauf** `nice -n 10 systemd-run --user --scope --quiet --collect make -C tb/ap42 all` (21:28:26,
`scratch/ap42/nachtrag/ap42_all_4.log`, nach der zweiten Nachprüfung): **Exit 0**, `HNAP_TB_RESULT ap42 PASS checks=71
failed=0 secs=14`. 71 harte Prüfungen: S0 6, S1 7, S2 9, S3 14, S4 22, S5 1, S6 9, S7 3 (`s7_schluss_schutz`,
`s7_nur_erlaubte`, `s7_streng_w1`); `s7_streng` wie bisher Information. Vorher 61; neu `s7_schluss_schutz` und neun
Gegenproben, keine Prüfung entfernt oder entschärft (Lauf 20:15:37 vor der zweiten Nachprüfung, `ap42_all_3.log`:
70/0; die Gegenproben (a)–(h) melden in beiden Läufen dasselbe). S3 unverändert grün (`s3_quellen_aktuell` 81 OK, `k2_summary` `bit_ok`, WNS 0,213, WHS 0,017).
Bestätigungslauf nach dem Dokumentieren: siehe letzter Absatz.

**S7, Momentaufnahme des Laufs 20:15:37:** find 23 508 Dateien; AP-42 801; AP-51 894, AP-52 685, AP-53 95,
AP-54 15 558, AP-55 4491, AP-56 6; **Schlussbereich 978**, außerhalb aller Bereiche **keine**. `s7_schluss_schutz`:
11 Einträge, keiner unter oder über `rtl/`/`board/`. `s7_streng_w1`: 656 Dateien im Fenster W1 (AP-42 569, AP-51 81,
AP-52 6), außerhalb keine. (Im Lauf 18:55:46 waren es 660 mit AP-56 4; der AP-56-Nachtrag hat diese vier Dateien
danach erneut geschrieben, ihre mtime liegt seitdem hinter W1. Die Zahl im Fenster ändert sich mit jedem späteren
Schreiben einer W1-Datei; maßgeblich ist „außerhalb keine“.) Zuordnung des Schlussbereichs
(`scratch/ap42/nachtrag/zuordnung.py`/`.out`, Funktionen von `run_ap42.py` auf `build/summary.json` des Laufs 20:15:37):

| Gruppe | Dateien | mtime |
|---|---:|---|
| vier Dokumente (ARCH, PLAN, D07, docs/11) | 4 | 15:44:26–17:39:02 |
| `UEBERGABE.md` | 1 | 17:43:30 |
| `BERICHT.md` | 0 | seit dem Merker nicht geändert (mtime 2026-11-24 11:08:54) |
| `docs/abweichungen/ap01.md` | 1 | 15:45:46 |
| `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md` (A2) | 2 | 13:42:37–15:44:41 |
| `tb/ap01/build/**` (Prüfläufe `make -C tb/ap01 all`) | 139 | 17:41:27–17:43:09 |
| `tb/ap31/build/**` (Prüfläufe `make -C tb/ap31 all`) | 831 | 17:43:34–17:46:11 |
| Summe | 978 | – |

**Gegenproben** (S4, je auf untergeschobenen Listen und Plänen, mit `fw` aus `s7`; Bereich = der von `s7`
angewandte Schlussbereich, ohne gültigen Plan `SCHLUSS_GP`). (a)–(f) laufen durch `s7_bereiche`/`s7_teile`/`s7_w1`,
(g)–(i) durch `s7_auswerten` selbst (eigene Eintragsliste, Ausgabe verworfen) in `make all`- und `abnahme`-Modus:

| Prüfung | untergeschoben | Ergebnis (Läufe 20:15:37 und 21:28:26; (i) nur 21:28:26) |
|---|---|---|
| `gegenprobe_s7_schluss_fremd` (a) | 21 Dateien außerhalb aller Bereiche: `rtl/hnap_core.v`, `board/neu.v`, `model/x.py`, `tb/ap99/x.txt`, `docs/abweichungen/ap02.md`, `sw/x.c`, `tools/x.sh`; knapp daneben `tb/ap31/x.txt`, `tb/ap010/x.txt`, `tb/ap01/x.txt`, `tb/ap01/buildx/y.txt`, `tb/ap01/check_roms.py.bak`, `docs/ARCHITEKTUR.md.bak`, `UEBERGABE.md.orig`; andere Schreibweise `Docs/ARCHITEKTUR.md`, `docs/architektur.md`, `uebergabe.md`, `BERICHT.MD`, `tb/AP01/build/x.txt`, `TB/ap31/build/x.txt`, `tb/ap01/result.md` | 21 von 21 in `s7_nur_erlaubte` beanstandet, keine dem Schlussbereich zugeordnet |
| `gegenprobe_s7_schluss_innen` (b) | je eine Datei in jedem der 11 Einträge | 11 von 11 zugelassen (Schlussbereich), keine beanstandet |
| `gegenprobe_s7_schluss_schutz` (c) | 87 Pläne: je einer von `""`, `/`, `.`, `./`, `rtl`, `rtl/`, `rtl/hnap_core.v`, `RTL/`, `r`, `board`, `board/`, `board/constraints/`, `boa`, `/home/…/fpga/rtl/`, `../fpga/board/`, `docs/../rtl/`, `tb/ap01/../../board/`, `./rtl/`, `docs//`, `tb//ap01/`, `None` – jeweils vorn, mittig, hinten im gültigen Bereich und allein; dazu `final_writes = None`, ohne `files_write`, `files_write` als Text | 87 von 87 abgelehnt und **nicht** angewandt (die Dateien aus (b) wieder beanstandet) |
| `gegenprobe_s7_schluss_w1` (d) | die Dateien aus (b) mit mtime 30 min vor Ende W1 | `s7_streng_w1` beanstandet 11 von 11, obwohl `s7_nur_erlaubte` sie zulässt |
| `gegenprobe_s7_schluss_streng` (e) | die Dateien aus (b) | in `s7_streng` 11 von 11 außerhalb von AP-42/51/52/56 |
| `gegenprobe_s7_ohne_schluss` (f) | Plan ohne `final_writes` | Schutz besteht, kein Schlussbereich, 11 von 11 beanstandet (wie vor dem Nachtrag) |
| `gegenprobe_s7_selbst_fremd` (g) | find-Ausgabe: die Dateien aus (b), dazu je eine Datei aus (a) | je Modus: nur (b) → `s7_nur_erlaubte` PASS und hart; mit fremder Datei 42 von 42 FAIL und hart; angewandter Bereich in `s7` = `final_writes` des Plans (auch im echten Lauf) |
| `gegenprobe_s7_selbst_schutz` (h) | Plan mit `rtl/` bzw. `board/` vorn oder hinten; gültiger Plan; Plan ohne `final_writes` | je Modus: 8 von 8 → `s7_schluss_schutz` FAIL und hart, Bereich nicht angewandt (`s7_nur_erlaubte` FAIL); gültiger Plan und Plan ohne Schlüssel → `s7_schluss_schutz` PASS und hart |
| `gegenprobe_s7_selbst_streng` (i) | find-Ausgabe mit je einer Datei von AP-42 (`tb/ap42/gegenprobe/x.txt`), AP-53 (`tb/ap53/gegenprobe_w1.txt`) bzw. im Schlussbereich (`docs/ARCHITEKTUR.md`); mtime untergeschoben 30 min vor bzw. 1 h nach Ende W1 (nur für diesen Aufruf steht ein Stellvertreter an Stelle des Modulnamens `os`; nichts im Baum) | 12 von 12 wie erwartet: AP-53 und Schluss → `s7_streng` FAIL (hart nur mit `--abnahme`), `s7_nur_erlaubte` PASS und hart, `s7_streng_w1` mit mtime in W1 FAIL und hart (beide Modi), nach W1 PASS; AP-42 → alle drei PASS |

**Mutanten** (`scratch/ap42/nachtrag/mutanten.py`, `mutanten.log`/`.json`; erste Runde `mutanten_runde1.log`),
Vorgehen wie die Abnahme (`scratch/abnahme_ap42/mutanten.py`): je Fall eine Kopie
`scratch/ap42/nachtrag/mut/<id>/run_ap42.py`, darin genau `HERE` fest auf `tb/ap42` (damit F stimmt; KORR hängt an
`HAUPT`) und `BUILD` auf `mut/<id>/build`; ganzer Lauf mit cwd `mut/<id>`, `TMPDIR` unter `scratch/ap42/nachtrag/tmp`;
erkannt = Exit ≠ 0 und eine erwartete Prüfung gescheitert. M1–M14 eigene, E1–E12 und P6/P7 die der Gegen- bzw.
Nachprüfung (Textstellen wörtlich aus `scratch/korrektur/schluss/nachtrag/gegenpruefung/a/mutanten_a.py` bzw.
`mutanten_a2.py`). Letzter Lauf 21:3x (zweite Runde `mutanten_runde2.log`: 26/26 mit 70 Prüfungen). Unveränderte Kopie
davor (V0) und danach (V1): F richtig, Exit 0, 71/0. Die Spalte „gescheitert“ nennt die Prüfungen des letzten Laufs
(seitdem zusätzlich oft `…_selbst_streng`, Einzelheiten `mutanten.log`).

| Mutant | Änderung in der Kopie | gescheitert | Ergebnis |
|---|---|---|---|
| M1 | Schutzprüfung entfernt (`schlecht = []`) | `…_schluss_schutz`, `…_selbst_schutz` | erkannt |
| M2 | `s7_w1` lässt den Schlussbereich zu | `…_schluss_w1` | erkannt |
| M3 | `bereich()`: jeder Eintrag als Präfix (`rel.startswith(e)`) | `…_schluss_fremd`, `…_selbst_fremd` | erkannt |
| M4 | `bereich()`: Präfix ohne Schrägstrich (`e.rstrip('/')`) | `…_schluss_fremd`, `…_selbst_fremd` | erkannt |
| M5 | Bedingung für `fremd_alle` invertiert | `s7_nur_erlaubte` und 7 Gegenproben | erkannt |
| M6 | `s7_streng` lässt den Schlussbereich zu | `…_schluss_streng` | erkannt |
| M7 | `s7_bereiche` hängt den Schlussbereich an AP-56 an | `…_w1`, `…_streng` u. a. (5) | erkannt |
| M8 | `s7` hängt ihn nach `s7_bereiche` an AP-56 an | `…_w1`, `…_streng` u. a. (5) | erkannt |
| M9 | Plan ohne `final_writes`: `SCHLUSS_GP` trotzdem angewandt | `…_ohne_schluss`, `…_selbst_schutz` | erkannt |
| M10 | abgelehnter Plan: nur die unzulässigen Einträge weggelassen | `…_schluss_schutz`, `…_selbst_schutz` | erkannt |
| M11 | Schutz nur für `rtl/` | `…_schluss_schutz`, `…_selbst_schutz` | erkannt |
| M12 | Schutz ohne „umfasst“ (Anfang von `rtl/`/`board/`) | `…_schluss_schutz` | erkannt |
| M13 | Schutz ohne Normalform (`.`/`..` erlaubt) | `…_schluss_schutz` | erkannt |
| M14 | `s7` erweitert den angewandten Bereich um `rtl/` | `…_fremd`, `…_innen`, `…_w1`, `…_selbst_*` | erkannt |
| E1 | Schutz überspringt den ersten Eintrag (`liste[1:]`) | `…_schluss_schutz`, `…_selbst_schutz` | erkannt (vorher überlebt) |
| E2 | `bereich()` ohne Groß-/Kleinschreibung | `…_schluss_fremd`, `…_selbst_fremd` | erkannt (vorher überlebt) |
| E3 | `s7` erweitert den angewandten Bereich um `sw/` | `…_schluss_fremd`, `…_selbst_fremd`, `…_selbst_schutz` | erkannt (vorher überlebt) |
| E4 | `s7_nur_erlaubte` besteht unabhängig von `fremd_alle` | `…_selbst_fremd`, `…_selbst_schutz` | erkannt (vorher überlebt) |
| E5 | `s7_schluss_schutz` in `s7` fest erfüllt | `…_selbst_schutz` | erkannt (vorher überlebt) |
| E6 | Schutz nur für genau `rtl/` bzw. `board/` | `…_schluss_schutz` | erkannt |
| E7 | abgelehnter Plan: Rückfall auf `SCHLUSS_GP` | `…_schluss_schutz`, `…_selbst_schutz` | erkannt |
| E8 | Schutz nur für Einträge mit `/` am Ende | `…_schluss_schutz` | erkannt |
| E9 | `s7_teile` lässt jedes `build/`-Verzeichnis zu | `…_schluss_fremd`, `…_schluss_schutz`, `…_ohne_schluss`, `…_selbst_fremd` | erkannt |
| E10 | `s7_schluss_schutz` nur Information (`hard=False`, 69 harte) | `…_selbst_schutz` | erkannt (vorher überlebt) |
| E11 | Schutz prüft nur den letzten Eintrag (`liste[-1:]`) | `…_schluss_schutz`, `…_selbst_schutz` | erkannt (vorher überlebt) |
| E12 | `s7` hängt den Schlussbereich an AP-52 an | `…_w1`, `…_streng` u. a. (6) | erkannt |
| P6 | `s7_streng` rechnet mit `fremd_alle` statt `fremd_streng` | `…_selbst_streng` | erkannt (vorher überlebt) |
| P7 | `s7_streng_w1` besteht unabhängig von `fremd_w1` | `…_selbst_streng` | erkannt (vorher überlebt) |

`MUTANTEN PASS: 28/28 erkannt, V0/V1 bestehen`. Schreibkontrolle: in F außerhalb von `scratch/ap42/nachtrag/` ist
während der Mutantenläufe nichts von ihnen entstanden (256 neuere Pfade, alle unter `scratch/korrektur/` bzw.
`tb/ap56/` vom gleichzeitig arbeitenden AP-56-Agenten), `/tmp/hnap_lint.*` keine.

**Nacharbeit nach der unabhängigen Gegenprüfung** (`scratch/korrektur/schluss/nachtrag/gegenpruefung/a/`;
Gegenprüfung bestanden, aber sieben ihrer Mutanten überlebten mit 68/0):

- A-1, E1/E11: Gegenprobe (c) hängte den unzulässigen Eintrag nur hinten an; jetzt vorn, mittig, hinten und allein
  (87 statt 24 Pläne, `run_ap42.py:956-964`).
- A-1, E2/E3: `SCHLUSS_AUSSEN` ohne andere Schreibweisen und ohne `sw/`, `tools/`; jetzt 21 statt 9 Dateien
  (`:766-770`). Dazu prüft (g), dass `s7` genau `final_writes` des Plans anwendet; damit fällt jede Erweiterung des
  Bereichs in `s7_auswerten` auf, nicht nur eine, die eine Datei aus (a) trifft.
- A-1, E4/E5/E10: die Bedingungen und `hart` in `s7` selbst erreichte keine Gegenprobe; jetzt `s7_auswerten`
  (`:847-897`) und die Gegenproben (g)/(h) (`s4_s7_selbst`, `:1006-1109`), die genau dort durchlaufen.
- Zweite Nachprüfung, Hinweis 2 (`…/gegenpruefung/a/mutanten_a2.log`): die Bedingungen von `s7_streng` (:877-878)
  und `s7_streng_w1` (:891-896) erreichte keine Gegenprobe; P6 und P7 überlebten mit 70/0. Beide Blöcke bleiben
  wortgleich; neu ist nur die Gegenprobe (i) `gegenprobe_s7_selbst_streng` (`:1110-1140`, mtime-Stellvertreter
  `:1019-1046`). Jetzt 71 Prüfungen, 28/28 Mutanten erkannt.
- A-2 (Plan, steuernde Sitzung): `tb/ap01/` → `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`, `tb/ap01/build/`;
  `SCHLUSS_GP` und die Texte hier und in `docs/abweichungen/ap42.md` §8 nachgezogen.
- A-4: die Zahl im Fenster W1 steht jetzt als Momentaufnahme mit Uhrzeit (oben).
- A-3: Grenze des Schutzes dokumentiert (`docs/abweichungen/ap42.md` §8).
- Nebenbei berichtigt: `BERICHT.md` war hier als „noch nicht angelegt“ geführt; die Datei besteht, ist aber seit
  dem Merker unverändert (mtime 2026-11-24 11:08:54).
- Erste Runde (18:4x, 68 Prüfungen): beim ersten Anlauf stürzte die Kopie M1 ab (`', '.join(liste)` mit dem Eintrag
  `None`), statt an einer Prüfung zu scheitern; seitdem ist die Meldung im Gutzweig von `s7_bereiche` robust, und (c)
  wertet einen nicht abgelehnten Plan sofort als „nicht erkannt“. Damals 14/14 erkannt (`mutanten_runde1.log`).

**Unverändert:** `board/**`, `rtl/**`, `tb/ap41/**`; kein Vivado. `sha256sum -c --quiet tb/ap41/build/out/quellen.sha256`
von F aus vor der Arbeit (18:37:55), vor der Nacharbeit (20:12:36), vor der zweiten Nacharbeit (21:27:11) und
danach Exit 0.

**Offen (außerhalb dieses Schreibbereichs):** `docs/ARCHITEKTUR.md:2326` (`run_ap42.py:737-770`) und
`UEBERGABE.md:260` (`run_ap42.py:743-771`) zeigen nicht mehr auf die Logik von `s7_nur_erlaubte` (jetzt
`s7_auswerten` :847-897, Zuordnung `s7_teile` :818-838), und ihr Text („scheitert … entscheidet der Nutzer“)
beschreibt den Stand vor diesem Nachtrag. Beide Dateien liegen im Schlussbereich; nachzuziehen von der steuernden
Sitzung.

**Bestätigungslauf** nach dem Dokumentieren der zweiten Nacharbeit (21:37:25, `scratch/ap42/nachtrag/ap42_all_ende3.log`):
Exit 0, `HNAP_TB_RESULT ap42 PASS checks=71 failed=0 secs=14`; Schlussbereich 978, außerhalb aller Bereiche keine;
`s7_streng_w1` 656 im Fenster, außerhalb keine. Danach `sha256sum -c --quiet tb/ap41/build/out/quellen.sha256` Exit 0
(21:37:39). Frühere Bestätigungsläufe: 18:57:43 (68/0, `ap42_all_ende.log`), 20:25:44 (70/0, `ap42_all_ende2.log`).
