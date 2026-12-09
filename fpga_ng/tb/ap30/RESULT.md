# AP-30 – Async-FIFO und Ratenwandler: Protokoll

Stand: 2026-11-23. Aufruf: `make -C tb/ap30 all` (Exit-Code 0 nur bei erfüllten Kriterien; etwa 1–3 Minuten bei
12 parallelen Simulationen, `AP30_JOBS`). Letzter Lauf: **Exit-Code 0**, 111 Einzelprüfungen, 0 fehlgeschlagen
(`build/checks.txt`, `build/criteria.txt`). Auch `tb/run_all.sh ap30` meldet `PASS`.

## Geliefert

| Datei | Inhalt |
|---|---|
| `rtl/hnap_afifo.v` | Async-FIFO, Gray-Zeiger, 2-FF-Synchronisierer, `W` × 2^`AW` (Vorgabe 24 × 16), registriertes Lesen |
| `rtl/hnap_rate_rx.v` | ÷8-FIR, 129 Abgriffe, 1 Multiplizier-Akkumulierer je I/Q, Parameter `PHASE` |
| `rtl/hnap_rate_tx.v` | ×8-Polyphasen-FIR, 129 Produkte je Eingangswert, 1 Multiplizier-Akkumulierer je I/Q |
| `tb/ap30/ap30_fir.py` | Python-FIR (Sollwertquelle): direkte Faltung in Python-Ganzzahlen, liest `rtl/rom/fir129.hex` |
| `tb/ap30/ap30_gen.py` | Stimuli + Sollwerte (fester Startwert) |
| `tb/ap30/ap30_check.py` | Messung an den RTL-Ausgaben: Gruppenlaufzeit, Welligkeit, Gleichverstärkung, Verbundtest |
| `tb/ap30/ap30_mut.py` | 23 Negativproben (RTL-Mutanten, verfälschte Koeffizienten) |
| `tb/ap30/tb_ap30_{fifo,rx,tx,loop,sys}.v` | Testbenches |
| `tb/ap30/run_ap30.sh`, `Makefile` | Ablauf |
| `docs/abweichungen/ap30.md` | Präzisierungen gegenüber ARCH (Ports, Rechenvorschrift, Nennwerte) |

Nichts außerhalb dieser Dateien wurde angefasst (`rtl/rom/`, `tb/common/`, `tools/` nur gelesen; HNAP-Arbeitsbaum
`git status --short` leer).

## Abnahmekriterien (PLAN §3, Zeile AP-30)

| Nr. | Kriterium | Messwert | Ergebnis |
|---|---|---|---|
| K1 | FIFO: 10^6 Worte bei 8,192 : 100 MHz und 245,76 : 100 MHz ohne Verlust/Duplikat, Voll/Leer korrekt | 4 Läufe × 1 000 000 Worte (beide Verhältnisse, je beide Richtungen): Datenfehler 0, Flag-/Füllstandsfehler 0; siehe Tabelle unten | **erfüllt** |
| K2 | Ratenwandler exakt gegen Python-FIR | RX: 14 931 Eingangs- → 1 866 Ausgangswerte, 0 Abweichungen; TX: 5 216 → 41 728, 0 Abweichungen; je in beiden Strobe-Rastern; Ausgabedatei bytegleich zur Sollwertdatei | **erfüllt** |
| K3a | Schleife ×8 → ÷8: Gruppenlaufzeit gemessen und protokolliert | `PHASE = 7` (Vorgabe): 15,1250 Abtastwerte bei 256 kS/s = 59,08 µs (aus 41 Tönen, Streuung 15,1247…15,1252; Impulsschwerpunkt 15,1254). `PHASE = 0`: 16,0000 = 62,50 µs. Dazu Rechenzeit: 268 Takte (`PHASE = 7`) bzw. 156 Takte (`PHASE = 0`) von `smp_stb` ein bis `smp_stb` aus | **erfüllt** |
| K3b | Durchlass ±80 kHz: Welligkeit ≤ 0,5 dB | 0,00245 dB (max − min über 41 Töne, −80…+80 kHz im 4-kHz-Raster, am RTL gemessen) | **erfüllt** |
| K3c | DC-Gewinn laut `RATE_SHIFT` | RX allein: 16,0000 / 8,0000 / 1,0000 / 0,1246 bei `rx` = 13 / 14 / 17 / 20 (Nennwert 131 074/2^rx, Abweichung ≤ 1 LSB); TX allein: 0,49999 / 0,24999 / 0,01561 bei `tx` = 15 / 16 / 20 (Nennwert 16 384,25/2^tx); Schleife: 8 Kombinationen, siehe Tabelle unten | **erfüllt** |
| K3d | Schleife exakt gegen Python-FIR (zusätzlich) | 8 860 Werte, 0 Abweichungen, für `PHASE` 7 und 0, beide Raster | **erfüllt** |
| K4a | Taktbedarf je 256-kHz-Abtastwert gemessen und ≤ 160 (RX und TX) | RX: 134 Takte vom auslösenden `s2m_stb` bis `smp_stb` (min = max); TX: 134 Takte von `smp_stb` bis zum achten `d2m_stb` (erster nach 22, Abstand 16) | **erfüllt** |
| K4b | Lauf bei 160 fest und 390/391 identisch | RX, TX, Schleife (`PHASE` 7 und 0): Ausgabedateien bytegleich; gemessener kleinster Strobe-Abstand 160 bzw. 390; `err_ovr` = 0 | **erfüllt** |
| K4c | nicht bei 128 (ARCH §6.2) | Gegenprobe: bei 128 Takten meldet `err_ovr` 923 (RX) bzw. 2 600 (TX) Verletzungen, die Testbench endet mit Exit-Code 1 | **erfüllt** (Budgetwächter wirkt) |
| K5 | drei Werkzeugstufen je RTL-Datei (Regel 4) | `hnap_afifo`, `hnap_rate_rx`, `hnap_rate_tx`: iverilog, Verilator `-Wall`, xvlog je OK; die 5 Testbenches mit `--tb` ebenso | **erfüllt** |
| K6 | Negativproben (Regel 3, keine Testbench gegen sich selbst) | 23 von 23 Mutanten erkannt (7 FIFO, 5 RX, 5 TX, 6 Koeffizienten) | **erfüllt** |
| K7 | Verbund beider FIFOs und Wandler mit zwei Takten (zusätzlich, nicht im PLAN) | kein Über-/Unterlauf; DAC-Strom = Python-Interpolator (12 381 Worte, 0 Abweichungen); Dezimator-Ausgang = Python-FIR über den tatsächlichen ADC-Strom (1 549 Werte, 0 Abweichungen); bei 100 und 50 MHz | **erfüllt** |

### FIFO-Läufe (K1)

Testbench `tb_ap30_fifo.v`: beide Seiten setzen `wr_en`/`rd_en` zufällig und ohne Rücksicht auf `full`/`empty`, die
Auslastung wechselt abschnittsweise zwischen Dauerbetrieb und fast Stillstand. Datenwort n = n · 10 368 889 mod 2^24
(umkehrbar eindeutig) – jeder Verlust und jedes Duplikat ist eine Abweichung.

| Schreibtakt → Lesetakt | Worte | Datenfehler | Flagfehler | Voll-Ereignisse | Leer-Ereignisse | abgewiesene Schreib-/Lesezugriffe | größter Füllstand |
|---|---|---|---|---|---|---|---|
| 8,192 → 100 MHz (RX-Richtung) | 1 000 000 | 0 | 0 | 45 143 | 873 135 | 289 929 / 14 588 984 | 16 |
| 245,76 → 100 MHz | 1 000 000 | 0 | 0 | 763 667 | 64 704 | 2 949 233 / 570 347 | 16 |
| 100 → 8,192 MHz (TX-Richtung) | 1 000 000 | 0 | 0 | 856 032 | 47 895 | 14 794 955 / 310 086 | 16 |
| 100 → 245,76 MHz | 1 000 000 | 0 | 0 | 69 606 | 742 579 | 565 744 / 2 861 496 | 16 |

„Voll/Leer korrekt“ ist je Takt gegen den wahren Füllstand (Zähler der Testbench) geprüft:

- sicher: `full = 0` ⇒ wahrer Füllstand < 16; `empty = 0` ⇒ wahrer Füllstand > 0;
- nicht hängend: `full = 1` nur, wenn der Speicher mit dem Lesezählerstand von vor 4 Schreibtakten voll war; `empty = 1`
  nur, wenn er mit dem Schreibzählerstand von vor 4 Lesetakten leer war;
- `wr_level`/`rd_level` liegen zwischen wahrem und so verzögertem Füllstand; `wr_ovf`/`rd_unf` melden genau die
  abgewiesenen Zugriffe; `rd_data` hält ohne Entnahme; nach Reset `empty = 1`, `full = 0`; am Ende leer.

Die 10^6-Wort-Läufe fahren mit einem Verilator-Kompilat derselben Testbench (iverilog bräuchte etwa 15 Minuten je Lauf).
Gegenprobe mit iverilog: je 5 000 Worte in allen vier Konfigurationen, 0 Fehler. Taktperioden auf 1 fs gerundet
(8,192 MHz: 122,070312 ns; 245,76 MHz: 4,069010 ns), beliebige Anfangsphase.

### Gleichverstärkung der Schleife (K3c)

Eingang I = 12 000, Q = −7 008 (konstant), Mittel der letzten 16 Ausgangswerte. Nennwert
`(131 074/8/2^tx) · (1/16) · (131 074/2^rx)`; zulässig ist 1 LSB der 12-bit-Naht am Ausgang + 1 LSB
(`131 074/2^rx + 1` Ausgangs-LSB) – der PLAN nennt keine Zahl, die Begründung steht in `docs/abweichungen/ap30.md` §6.

| `tx` | `rx` | Nennwert | gemessen I | gemessen Q | Abweichung / Grenze (LSB) |
|---|---|---|---|---|---|
| 14 | 13 | 1,000031 | 0,999667 | 1,000000 | 4,4 / 17 |
| 15 | 13 | 0,500015 | 0,499667 | 0,500000 | 4,2 / 17 |
| 13 | 14 | 1,000031 | 0,999833 | 1,000000 | 2,4 / 9 |
| 14 | 14 | 0,500015 | 0,499833 | 0,500000 | 2,2 / 9 |
| 15 | 12 | 1,000031 | 0,999333 | 1,000000 | 8,4 / 33 |
| 16 | 11 | 1,000031 | 0,997333 | 1,004566 | 32,4 / 65 |
| 13 | 13 | 2,000061 | 1,999667 | 2,000000 | 4,7 / 17 |
| 14 | 12 | 2,000061 | 1,999333 | 2,000000 | 8,7 / 33 |

Die Abweichungen stammen aus dem Abschneiden an der 12-bit-Naht (`[15:4]`, wie der DAC-Eingang der ADI-IP), nicht aus
dem Filter. Durchlassgewinn der Schleife bei `tx = 14`, `rx = 13`: −0,0022…+0,0003 dB über ±80 kHz.

### Negativproben (K6)

Jede Mutation wird als Kopie erzeugt (`ap30_mut.py` bricht ab, wenn die Stelle nicht genau einmal vorkommt), übersetzt
und muss die Testbench mit Exit-Code ≠ 0 beenden.

- FIFO (je zwei Taktverhältnisse): `full` ohne Invertierung der oberen Zeigerbits; `empty` aus dem alten Zeiger;
  Schreiben trotz `full`; `wr_level` ohne Gray-Wandlung; `rd_data` hält nicht; Binär- statt Gray-Zeiger; hängendes `full`.
- RX: Rundung nach −∞ statt zur Null; `sat` nicht gemeldet; Vorgeschichte nach Reset nicht gelöscht; 127 statt
  129 Abgriffe; `shift` nicht gelatcht.
- TX: Rundung; `sat`; Vorgeschichte; 15 statt 16 Abgriffe in den Phasen 1…7; falsche Phasenfolge.
- Koeffizienten (RX **und** TX müssen scheitern): c[0], c[1], c[37], c[127], c[128] je +1, c[64] −1.

Eine zunächst vorgesehene Mutation „128 statt 129 Abgriffe“ blieb unerkannt – zu Recht: c[0] = c[128] = 0, das
Weglassen ist rechnerisch gleichwertig. Sie ist durch „127 Abgriffe“ ersetzt; dass die beiden Randabgriffe wirklich
gerechnet werden, belegen die Koeffizienten-Mutanten c[0] und c[128].

## Weitere Messwerte

| Größe | Wert |
|---|---|
| Koeffizienten `fir129.hex` | 129 Werte, Σ = 131 074, Σ\|c\| = 210 634, symmetrisch, Maximum 16 384; Phasensummen 16 384, 16 383, 16 385, 16 385, 16 384, 16 385, 16 385, 16 383; identisch zu `ADI/hdl/library/util_fir_int/coefile_int.coe` |
| Stimuli RX | 8 Einzelimpulse (jede Lage mod 8), 8 000 Zufallswerte Vollausschlag, ± größter Betrag mit und ohne Sättigung, Gleichanteil bei `shift` 0/5/12/13/14/17/20/29/31, 2 000 Werte mit zufälligem `shift` je Wert, kleine Werte (Rundung), Reset zwischen allen 26 Abschnitten |
| Stimuli TX | Impuls, 3 000 Zufallswerte, größter Betrag je Phase mit/ohne Sättigung, Gleichanteil bei `shift` 0/13/14/15/16/20/30/31, zufälliger `shift`, kleine Werte, Reset zwischen allen 29 Abschnitten |
| Verbundtest (100 MHz / 8,192 MHz, Vorfüllung 4) | `smp_stb`-Abstand 390…391 Takte; `afifo_tx`: `rd_level` 2…7, `wr_level` ≤ 8; `afifo_rx`: Füllstand ≤ 1; Schleifenverzug Sendewert → Empfangswert 17 Abtastwerte |
| Verbundtest (50 MHz / 8,192 MHz) | `smp_stb`-Abstand 195…196 Takte; `afifo_tx`: `rd_level` 3…6; `afifo_rx` ≤ 1; 17 Abtastwerte |
| Synthese (Vivado 2022.2, out-of-context, xc7z020-1, nur Schätzung nach Synthese; nicht Teil von `make all`) | `hnap_afifo`: 56 LUT (16 als RAM), 66 FF; `hnap_rate_rx`: 407 LUT, 197 FF, 2 DSP48, 2 RAMB18; `hnap_rate_tx`: 414 LUT, 189 FF, 2 DSP48, 2 RAMB18. Zusammen mit 2 FIFOs: 933 LUT, 518 FF, 4 DSP, 2 BRAM-Kacheln (ARCH §7 schätzt 800 / 1 100 / 4 / 1). WNS bei 10 ns: +3,7 ns (Wandler), bei 4 ns auf `wr_clk`: +0,2 ns (FIFO) |

## Für nachfolgende Pakete

- **`RATE_SHIFT` muss gesetzt werden:** Nennwerte `rx = 13`, `tx = 14` (`0x0E0D`). Der Reset-Wert laut
  `rtl/hnap_regs.yaml` ist 0 – damit sättigt alles. Vorschlag: Reset-Wert `0x0E0D` (AP-31/AP-40).
- **Budget:** beide Wandler brauchen 134 Takte; `err_ovr` ist die Quelle für `ERR_STATUS.budget`, `wr_ovf`/`rd_unf`
  der FIFOs für `afifo_rx_ovf`/`afifo_tx_unf`.
- **ROM-Pfad:** `$readmemh("fir129.hex")` – Simulation mit Arbeitsverzeichnis `rtl/rom/` oder Parameter `ROM_FILE`.
- **`hnap_rate_tx` gibt im Bündel aus** (8 Worte in 113 Takten). Mit Vorfüllung 4 bleibt in `afifo_tx` nach unten nur
  eine Reserve von 1–2 Worten; empfohlen: Vorfüllung 6.
- **FIFO-Reset** immer beidseitig und überlappend; `rd_data` ist nach Reset 0 und hält das letzte Wort.
- **Gruppenlaufzeit** der Filter: 15,125 Abtastwerte (`PHASE = 7`) bzw. 16 (`PHASE = 0`).
- **Vollausschlag am TX-Eingang sättigt** bei `tx = 14` in den Phasen mit Σc = 16 385 (Gleichanteil ±32 767/−32 768);
  `sat` meldet es.

## OFFEN

1. **Pegelbezug zum Pluto-`fir_compiler`** (D07 O8): unverändert offen. Die Nennwerte 13/14 folgen aus ARCH §6.1
   („4 zusätzliche Nachkommabits“) und der Koeffizientensumme, nicht aus einer Messung am Pluto.
2. **Metastabilität / CDC-Constraints:** die Simulation ist verhaltensgenau ohne Zeitverletzungen; ob die
   Gray-Zeiger-Pfade richtig constraint sind (`set_max_delay -datapath_only`, `report_cdc`), ist Abnahme von AP-40.
3. **Timing** nur als Schätzung nach Synthese (out-of-context), nicht platziert/verdrahtet.
4. **Takte** in der Simulation ideal (kein Jitter, feste Frequenz); `l_clk` 8,192 MHz ist am Board nicht gemessen
   (D07 O1). 245,76 MHz ist als Taktverhältnis laut PLAN geprüft, der Wert selbst nicht gegen die Hardware.
5. **10^6-Wort-Läufe nur mit Verilator**, iverilog nur über 5 000 Worte je Konfiguration (Laufzeit).
6. **Vorfüllung von `afifo_tx`** (wer startet die DAC-Entnahme, mit welchem Schwellwert) ist nicht Teil der drei Module;
   der Verbundtest bildet sie in der Testbench nach.
7. **Dezimator ungefaltet** (129 Produkte). Die gefaltete Form (65 Produkte) und das Weglassen der beiden
   Null-Koeffizienten c[0], c[128] wären möglich, sind aber nicht nötig (134 ≤ 160) und nicht umgesetzt.
8. **BRAM:** je Wandler 2 RAMB18 (Verlauf + Koeffizienten), zusammen 2 Kacheln statt der in ARCH §7 geschätzten 1.
