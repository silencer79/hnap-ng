# AP-14 – `hnap_fft64` (64-Punkt-FFT/IFFT) – Protokoll

Erzeugt von `tb/ap14/ap14_report.py` am 2026-11-24 21:25 aus dem Lauf `make -C tb/ap14 all`.
Alle Zahlen sind gemessen (Dateien unter `tb/ap14/build/`); bewertet wird in `run_ap14.sh`.

**Gesamtergebnis: alle Kriterien erfüllt (Exit-Code 0)**

## 1. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_fft64.v` | FFT/IFFT, Parameter `DW`, `INVERSE`, `TWF`, `TW_FILE` |
| `tb/ap14/tb_ap14.v` | Testbench (ein Quelltext für alle Konfigurationen und Raster) |
| `tb/ap14/run_ap14.sh`, `Makefile` | Ablauf, Bewertung; `make all`, `make synth`, `make clean` |
| `tb/ap14/ap14_prep.py` | Model-Dateien → Stimulus/Sollwerte (`$readmemh`) |
| `tb/ap14/ap14_levelc.py` | Ebene C: DUT-Ausgang gegen naive DFT in double |
| `tb/ap14/ap14_tw.py` | Drehfaktor-ROM: Erzeugung (TWF 18), Prüfung, Mutationstest |
| `tb/ap14/ap14_neg.py` | verfälschte Dateien für die Negativproben |
| `tb/ap14/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese |
| `docs/abweichungen/ap14.md` | Präzisierungen/Abweichungen gegenüber ARCH/PLAN |

## 2. Kriterien

| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |
|---|---|---|---|---|
| K0 | Regel 7 | Vektorbestand `ref/vectors` unverändert (238 Einträge) | **erfüllt** | pruefungen=1, fehlgeschlagen=0 |
| K1 | PLAN | Ebene B exakt, `DW` 24 vorwärts (TWF 16), ≥ 10 000 Blöcke inkl. Vollausschlag | **erfüllt** | pruefungen=6, fehlgeschlagen=0 |
| K2 | PLAN | Ebene B exakt, `DW` 25 invers (TWF 16), ≥ 10 000 Blöcke inkl. Vollausschlag | **erfüllt** | pruefungen=6, fehlgeschlagen=0 |
| K3 | zusätzlich | Ebene B exakt, `DW` 27 invers, TWF 18 (Sendeformat `FMT_M1` aus AP-M1), ≥ 10 000 Blöcke | **erfüllt** | pruefungen=6, fehlgeschlagen=0 |
| K4 | PLAN (Vektorquelle) | `s6_ifft_in → s7` über das Model (`tx.py`), alle 10 Sätze, beide Sendeformate, exakt | **erfüllt** | pruefungen=11, fehlgeschlagen=0 |
| K5 | PLAN | Ebene C: relativ ≤ 2^−14 gegen naive DFT (DUT-Ausgang, double) | **erfüllt** | pruefungen=10, fehlgeschlagen=0 |
| K6 | PLAN | ≤ 700 Takte je Transformation | **erfüllt** | pruefungen=23, fehlgeschlagen=0 |
| K7 | zusätzlich | Überlauf: Umlauf und Flag `ovf` bitgenau wie das Model | **erfüllt** | pruefungen=18, fehlgeschlagen=0 |
| K8 | Regel 5 | Raster: dicht / Zufallsraster mit Reset / Strobe 128 fest und 390/391 – identische Ausgaben | **erfüllt** | pruefungen=57, fehlgeschlagen=0 |
| K9 | Regel 4 | drei Werkzeugstufen (iverilog, Verilator, xvlog) | **erfüllt** | pruefungen=2, fehlgeschlagen=0 |
| K10 | zusätzlich | Drehfaktor-ROM = Model = unabhängige Rechnung; jedes gekippte ROM-Bit wird erkannt | **erfüllt** | pruefungen=11, fehlgeschlagen=0 |
| K11 | Regel 3 | Negativproben liefern Exit-Code ≠ 0 | **erfüllt** | pruefungen=21, fehlgeschlagen=0 |

## 3. Messwerte

### 3.1 Ebene B (bitgenau gegen `model/hnap_fxp/fft64.py`)

| Konfiguration (DW, Richtung, TWF) | Blöcke | davon nur ±Vollausschlag | Nullblöcke | Eingang max | Ausgang max | verglichene Worte | Abweichungen | Kriterium |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 24, vorwärts, 16 | 10000 | 74 | 1 | 32768 | 2667995 | 640000 | 0 | K1 |
| 25, invers, 16 | 10000 | 74 | 1 | 131072 | 10672105 | 640000 | 0 | K2 |
| 27, invers, 18 | 10000 | 74 | 1 | 524288 | 42688480 | 640000 | 0 | K3 |

Stimulus: `fft64.py gen … --n 10000 --seed 1` (Null, DC ±Vollausschlag, alternierend, 7 Einzelträger als
Rechteck mit Vollausschlag, 3 Impulse, 64 Blöcke nur aus Extremwerten, Rest gleichverteilt im Eingangsformat
s16 / s18 / s20). „nur ±Vollausschlag“ zählt Blöcke, in denen jeder der 128 Werte auf einem Formatende liegt.

### 3.2 `s6_ifft_in → s7` über das Model der Sendekette (`tx.py`)

| Sendeformat | DW / TWF | Sätze | Symbole in s6 | davon mit IFFT (Blöcke) | größter Zellbetrag | verglichene Worte | Abweichungen |
|---|---|---:|---:|---:|---:|---:|---:|
| `FMT_ARCH` (s18.6) | 25 / 16 | 10 | 3008 | 2750 | 95415 | 176000 | 0 |
| `FMT_M1` (s20.8) | 27 / 18 | 10 | 3008 | 2750 | 381662 | 176000 | 0 |

Die Blockzahl ist die Zahl aller s7-Datensätze der 10 Sätze (`ap14_prep.py` bricht ab, wenn einer nicht zugeordnet
werden kann); die Mindestzahl 2000 in `run_ap14.sh` ist eine eigene Plausibilitätsschranke, kein PLAN-Wert.
Eingang ist `m_s6_ifft_in.txt` (64 Zellen je Symbol), Sollwert die Werte 4…67 von `m_s7_ifft_raw.txt`
(68 Werte = 4 CP + 64, vor Abschneiden und Sättigung). Symbole ohne IFFT (S0a/S0b/S1 aus dem Präambel-ROM,
nicht gesendete Symbole) haben keinen s7-Datensatz und entfallen. Die Stufe „Abschneiden zur Null/Sättigen“
(`m_s7_time_i16.txt`) gehört zu `hnap_ofdm_tx` (AP-21) und wird hier nicht geprüft.

### 3.3 Ebene C (DUT-Ausgang gegen naive DFT in double)

Maß: je Block `max_k |X_dut − X_dft| / max_k |X_dft|`; Grenze 2^−14 = 6,1035e-05. Nullblöcke müssen exakt 0 liefern.

| Satz | Blöcke | größter Wert (Kriterium) | Block | Nullblöcke / falsch | größter Fehler absolut (LSB) | relativ zum Vollausschlag 2^(DW−1) | RMS-Verhältnis max |
|---|---:|---:|---:|---:|---:|---:|---:|
| Zufall, 24 vorwärts | 10000 | 2.500347e-05 | 13 | 1 / 0 | 12.8952 | 1.537226e-06 | 1.330994e-05 |
| Zufall, 25 invers | 10000 | 1.479666e-05 | 5205 | 1 / 0 | 52.9532 | 3.156254e-06 | 9.018044e-06 |
| Zufall, 27 invers TWF 18 | 10000 | 4.985369e-06 | 13 | 1 / 0 | 56.1030 | 8.360004e-07 | 2.954217e-06 |
| s6 `FMT_ARCH`, 25 invers | 2750 | 1.537875e-05 | 1353 | 145 / 0 | 12.9298 | 7.706759e-07 | 8.351205e-06 |
| s6 `FMT_M1`, 27 invers TWF 18 | 2750 | 3.666624e-06 | 1373 | 145 / 0 | 16.7043 | 2.489140e-07 | 2.260170e-06 |

### 3.4 Taktzahlen

| Lauf | start → done (min / max) | erstes `in_valid` → done (min / max) | Blöcke | Takte gesamt |
|---|---:|---:|---:|---:|
| 24, vorwärts, 16, dicht | 485 / 485 | 549 / 549 | 10000 | 5510005 |
| 24, vorwärts, 16, Zufallsraster | 485 / 485 | 558 / 678 | 10000 | 6159410 |
| 24, vorwärts, 16, Strobe 128 | 485 / 485 | 8550 / 8550 | 300 | 2603294 |
| 24, vorwärts, 16, Strobe 390/391 | 485 / 485 | 25087 / 25087 | 300 | 7643031 |
| 25, invers, 16, dicht | 485 / 485 | 549 / 549 | 10000 | 5510005 |
| 25, invers, 16, Zufallsraster | 485 / 485 | 558 / 678 | 10000 | 6159410 |
| 25, invers, 16, Strobe 128 | 485 / 485 | 8550 / 8550 | 300 | 2603294 |
| 25, invers, 16, Strobe 390/391 | 485 / 485 | 25087 / 25087 | 300 | 7643031 |
| 27, invers, 18, dicht | 485 / 485 | 549 / 549 | 10000 | 5510005 |
| 27, invers, 18, Zufallsraster | 485 / 485 | 558 / 678 | 10000 | 6159410 |
| 27, invers, 18, Strobe 128 | 485 / 485 | 8550 / 8550 | 300 | 2603294 |
| 27, invers, 18, Strobe 390/391 | 485 / 485 | 25087 / 25087 | 300 | 7643031 |

Zusammensetzung: 1 Übernahmetakt + 420 Rechentakte (6 Stufen × (32 Butterflies + 3 Leerplätze) × 2 Takte) + 64
Ausgabetakte = 485; mit 64 Ladetakten bei dichtester Eingabe (start mit dem letzten Wert) 549. „erstes `in_valid` →
done“ zählt beide Randtakte mit; in den Zufalls- und Strobe-Läufen enthält der Wert die Eingabepausen der Testbench
und ist dort kein Kriterium. Die Rechenzeit hängt nicht von den Daten ab (min = max in jedem Lauf).

### 3.5 Überlauf, Raster, Reset

| Konfiguration | Blöcke Überlaufsatz | davon mit `ovf` | Abweichungen Daten / Flag (dicht) | Resets mitten im Block | Störpulse bei busy | Ausgabe dicht = Zufallsraster+Reset |
|---|---:|---:|---:|---:|---:|---|
| 24, vorwärts, 16 | 2000 | 998 | 0 / 0 | 400 | 31353 | identisch |
| 25, invers, 16 | 2000 | 998 | 0 / 0 | 400 | 31353 | identisch |
| 27, invers, 18 | 2000 | 998 | 0 / 0 | 400 | 31353 | identisch |

Der Überlaufsatz verschränkt Blöcke mit Eingängen über den ganzen `DW`-Bereich (`fft64.py gen --iw DW --seed 2`)
mit Blöcken ohne Überlauf; damit ist auch das Löschen des Flags beim nächsten `start` geprüft.
Zufallsraster: Eingabefolge je Block permutiert (`in_idx = (i·a + b) mod 64`, a ungerade), Pausen von 0…7 Takten,
`start` 0…7 Takte verzögert, während `busy` eingestreute `in_valid`/`start`-Pulse mit Zufallsdaten; bei jedem
5. Block des Überlaufsatzes ein Reset während Laden oder Rechnung, danach wird der Block neu geladen.
Strobe-Läufe (`hnap_tb_strobe`, ein Eingabewert je `smp_stb`, je 300 Blöcke): Ausgabe bei 128 Takten fest und bei
390/391 im Wechsel identisch und gleich dem dichten Lauf: fwd24 ja, inv25 ja, inv27 ja.

### 3.6 Drehfaktor-ROM

| ROM | Worte | Abweichungen zum Model | zur unabhängigen Rechnung | Mutationen (jedes Bit einzeln gekippt) | unerkannt |
|---|---:|---:|---:|---:|---:|
| `rtl/rom/twiddle64.hex` (s18.16), DUT 24 vorwärts | 32 | 0 | 0 | 1152 | 0 |
| `rtl/rom/twiddle64.hex` (s18.16), DUT 25 invers | 32 | 0 | 0 | 1152 | 0 |
| `twiddle64_tx_s20p18.hex` (s20.18), DUT 27 invers | 32 | 0 | 0 | 1280 | 0 |

Unabhängige Rechnung: `round(cos/sin(2πt/64)·2^TWF)` in 60-stelliger Dezimalarithmetik (Taylorreihe). Der
Mutationstest lädt das veränderte ROM über `+tw_override=` in das DUT und verlangt einen fehlgeschlagenen
Ebene-B-Vergleich (40 Zufallsblöcke je Lauf).

### 3.7 Synthese (informativ, kein Kriterium)

`make synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns; nur Synthese, keine Platzierung):

| Konfiguration | LUT | davon LUT-RAM | FF | DSP48E1 | RAMB36 | RAMB18 | WNS (Schätzung nach Synthese) |
|---|---:|---:|---:|---:|---:|---:|---:|
| rx_dw24_fwd | 355 | 12 | 291 | 2 | 1 | 0 | 2.873 ns |
| tx_dw25_inv | 366 | 12 | 301 | 3 | 1 | 0 | 3.829 ns |
| tx_dw27_inv_twf18 | 416 | 12 | 355 | 4 | 1 | 0 | 2.245 ns |

Stand der Datei `synth_result.txt`; sie wird von `make all` nicht neu erzeugt. ARCH §7 schätzt für beide
Instanzen zusammen 900 LUT, 1200 FF, 6 DSP, 1 RAMB36. Vivado legt den Arbeitsspeicher (64 × 2·DW bit) in Block-RAM;
das Drehfaktor-ROM ist per Attribut LUT-ROM. `DW` 27 mit TWF 18 braucht mehr DSP, weil 27 × 20 bit nicht in ein
DSP48E1 (25 × 18) passt.

## 4. Schnittstelle und Festlegungen für Nachfolgepakete

- Ports wie ARCH §6.3, ergänzt um `busy` und `ovf`; Parameter ergänzt um `TWF` und `TW_FILE`
  (Einzelheiten und Begründung: `docs/abweichungen/ap14.md`).
- Laden nur bei `busy = 0`, alle 64 Plätze, Reihenfolge und Pausen beliebig; `start` darf mit dem letzten
  `in_valid` zusammenfallen. Ausgabe: 64 Takte in Folge ohne Gegendruck, `done` im Takt von `out_idx = 63`.
- Empfang: `DW = 24, INVERSE = 0, TWF = 16`, ROM `rtl/rom/twiddle64.hex`.
- Sendekette: `DW = 25, INVERSE = 1, TWF = 16` (ARCH-Format) oder `DW = 27, INVERSE = 1, TWF = 18`
  (`FMT_M1`); beide sind bitgenau gegen das Model geprüft. Das TWF-18-ROM liegt seit Stufe 4 in `rtl/rom/`
  (`twiddle64_tx_s20p18.hex`, `tools/gen_roms.py`, ARCH §17 W1 erledigt).
- In einem Simulator muss `TW_FILE` auf einen vom Arbeitsverzeichnis aus gültigen Pfad zeigen.

## 5. OFFEN

1. **Sendeformat** (aus AP-M1 übernommen, nicht von AP-14 zu entscheiden): das PLAN-Kriterium nennt `DW` 25
   invers; normativ im Model ist `FMT_M1` (`DW` 27, TWF 18). `hnap_fft64` erfüllt beide. Fällt die Wahl auf
   `FMT_M1`, muss AP-01 `twiddle64_tx_s20p18.hex` nach `rtl/rom/` aufnehmen (Inhalt: `ap14_tw.py gen`, identisch
   zum Vorschlag `tb/apm1/rom_request/`). **[Stufe 4] erledigt:** `FMT_M1` ist normativ, das ROM liegt in
   `rtl/rom/` und wird hier direkt benutzt (K10 `rom18_rtlrom_gleich_model`).
2. **Pfad der ROM-Datei in der Synthese:** `$readmemh(TW_FILE)` mit relativem Namen hängt vom Arbeitsverzeichnis
   des Werkzeugs ab. Geprüft ist nur der absolute Pfad (`make synth`). Die Regelung für alle ROM-Module
   gehört in das Build-Skript (AP-31/Board).
3. **Ressourcen:** nur Synthese-Schätzung, keine Implementierung; die Speicherart (Block-RAM statt
   LUT-RAM) ist Vivado überlassen und nicht festgelegt.
4. **Kein Löschen des Arbeitsspeichers:** ein Auftraggeber, der nicht alle 64 Plätze schreibt (z. B. nur
   belegte Träger), bekommt Reste der vorigen Transformation. ARCH §6.3 sieht keinen Löscheingang vor;
   `hnap_ofdm_tx` (AP-21) muss Nullträger ausdrücklich schreiben.
5. **Ebene-C-Maß:** PLAN nennt „relativ ≤ 2^−14“ ohne Bezugsgröße. Gemessen ist relativ zum Blockmaximum
   (wie AP-M1 A2). Je Bin relativ ist das Kriterium bei Bins nahe 0 grundsätzlich nicht erfüllbar
   (Rundungsfehler bis einige LSB, Tabelle 3.3).

## 6. Einzelprüfungen des Laufs

```
K0 PASS sha256_238 rc=0,eintraege=238
K9 PASS lint_hnap_fft64 rc=0(soll:0)
K9 PASS lint_tb_ap14 rc=0(soll:0)
K10 PASS rom18_aus_model rc=0(soll:0)
K10 PASS rom16_datei_model_unabhaengig rc=0(soll:0)
K10 PASS rom18_datei_model_unabhaengig rc=0(soll:0)
K10 PASS rom18_rtlrom_gleich_model datei=rtl/rom/twiddle64_tx_s20p18.hex
K10 PASS rom18_gleich_vorschlag_apm1 datei=tb/apm1/rom_request/twiddle64_tx_s20p18.hex
K1 PASS model_gen_fwd24 rc=0(soll:0)
K1 PASS prep_fwd24 rc=0(soll:0)
K7 PASS model_gen_ovf_fwd24 rc=0(soll:0)
K7 PASS prep_ovf_fwd24 rc=0(soll:0)
K8 PASS prep_stb_fwd24 rc=0(soll:0)
K11 PASS prep_neg_fwd24 rc=0(soll:0)
K1 PASS abdeckung_fwd24 bloecke=10000,nur_vollausschlag=74,null=1,ueberlauf=0,eingang_max=32768,ausgang_max=2667995
K7 PASS abdeckung_ovf_fwd24 bloecke=2000,mit_ueberlauf=998
K2 PASS model_gen_inv25 rc=0(soll:0)
K2 PASS prep_inv25 rc=0(soll:0)
K7 PASS model_gen_ovf_inv25 rc=0(soll:0)
K7 PASS prep_ovf_inv25 rc=0(soll:0)
K8 PASS prep_stb_inv25 rc=0(soll:0)
K11 PASS prep_neg_inv25 rc=0(soll:0)
K2 PASS abdeckung_inv25 bloecke=10000,nur_vollausschlag=74,null=1,ueberlauf=0,eingang_max=131072,ausgang_max=10672105
K7 PASS abdeckung_ovf_inv25 bloecke=2000,mit_ueberlauf=998
K3 PASS model_gen_inv27 rc=0(soll:0)
K3 PASS prep_inv27 rc=0(soll:0)
K7 PASS model_gen_ovf_inv27 rc=0(soll:0)
K7 PASS prep_ovf_inv27 rc=0(soll:0)
K8 PASS prep_stb_inv27 rc=0(soll:0)
K11 PASS prep_neg_inv27 rc=0(soll:0)
K3 PASS abdeckung_inv27 bloecke=10000,nur_vollausschlag=74,null=1,ueberlauf=0,eingang_max=524288,ausgang_max=42688480
K7 PASS abdeckung_ovf_inv27 bloecke=2000,mit_ueberlauf=998
K4 PASS model_tx_20_laeufe fehlgeschlagen=0
K4 PASS prep_tx_arch rc=0(soll:0)
K4 PASS prep_tx_m1 rc=0(soll:0)
K4 PASS abdeckung_tx_arch saetze=10,symbole_s6=3008,symbole_mit_ifft=2750,zellbetrag_max=95415
K4 PASS abdeckung_tx_m1 saetze=10,symbole_s6=3008,symbole_mit_ifft=2750,zellbetrag_max=381662
K1 PASS iverilog_fwd24 rc=0(soll:0)
K7 PASS iverilog_fwd24_ovf rc=0(soll:0)
K8 PASS iverilog_fwd24_stb rc=0(soll:0)
K11 PASS iverilog_fwd24_neg rc=0(soll:0)
K2 PASS iverilog_inv25 rc=0(soll:0)
K7 PASS iverilog_inv25_ovf rc=0(soll:0)
K8 PASS iverilog_inv25_stb rc=0(soll:0)
K11 PASS iverilog_inv25_neg rc=0(soll:0)
K3 PASS iverilog_inv27 rc=0(soll:0)
K7 PASS iverilog_inv27_ovf rc=0(soll:0)
K8 PASS iverilog_inv27_stb rc=0(soll:0)
K11 PASS iverilog_inv27_neg rc=0(soll:0)
K4 PASS iverilog_tx_arch rc=0(soll:0)
K4 PASS iverilog_tx_m1 rc=0(soll:0)
K11 PASS iverilog_neg_richtung rc=0(soll:0)
K11 PASS iverilog_neg_rom rc=0(soll:0)
K11 PASS neg_dateien rc=0(soll:0)
K1 PASS fwd24_hs0 rc=0(soll:0)
K1 PASS fwd24_hs0_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K7 PASS fwd24_ovf_hs0 rc=0(soll:0)
K7 PASS fwd24_ovf_hs0_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K2 PASS inv25_hs0 rc=0(soll:0)
K2 PASS inv25_hs0_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K7 PASS inv25_ovf_hs0 rc=0(soll:0)
K7 PASS inv25_ovf_hs0_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K3 PASS inv27_hs0 rc=0(soll:0)
K3 PASS inv27_hs0_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K7 PASS inv27_ovf_hs0 rc=0(soll:0)
K7 PASS inv27_ovf_hs0_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K4 PASS tx_arch_hs0 rc=0(soll:0)
K4 PASS tx_arch_hs0_vergleich sollworte=176000,verglichen=176000,abweichungen=0;flags=2750,abweichungen=0
K4 PASS tx_m1_hs0 rc=0(soll:0)
K4 PASS tx_m1_hs0_vergleich sollworte=176000,verglichen=176000,abweichungen=0;flags=2750,abweichungen=0
K8 PASS fwd24_hs1 rc=0(soll:0)
K8 PASS fwd24_hs1_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K8 PASS fwd24_ovf_hs1_rst rc=0(soll:0)
K8 PASS fwd24_ovf_hs1_rst_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K8 PASS fwd24_stb_hs0 rc=0(soll:0)
K8 PASS fwd24_stb_hs0_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS fwd24_stb_128 rc=0(soll:0)
K8 PASS fwd24_stb_128_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS fwd24_stb_390 rc=0(soll:0)
K8 PASS fwd24_stb_390_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS fwd24_zufallsraster_identisch cmp:fwd24_hs0.out.hex=fwd24_hs1.out.hex
K8 PASS fwd24_ovf_raster_reset_identisch cmp:fwd24_ovf_hs0.out.hex=fwd24_ovf_hs1_rst.out.hex
K8 PASS fwd24_ovf_flags_identisch cmp:fwd24_ovf_hs0.ovfout.hex=fwd24_ovf_hs1_rst.ovfout.hex
K8 PASS fwd24_strobe_128_gleich_390 cmp:fwd24_stb_128.out.hex=fwd24_stb_390.out.hex
K8 PASS fwd24_strobe_gleich_dicht cmp:fwd24_stb_hs0.out.hex=fwd24_stb_128.out.hex
K8 PASS fwd24_resets_und_stoerpulse resets=400,stoerpulse_bei_busy=31353
K8 PASS fwd24_stoerpulse stoerpulse_bei_busy=150043
K8 PASS inv25_hs1 rc=0(soll:0)
K8 PASS inv25_hs1_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K8 PASS inv25_ovf_hs1_rst rc=0(soll:0)
K8 PASS inv25_ovf_hs1_rst_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K8 PASS inv25_stb_hs0 rc=0(soll:0)
K8 PASS inv25_stb_hs0_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv25_stb_128 rc=0(soll:0)
K8 PASS inv25_stb_128_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv25_stb_390 rc=0(soll:0)
K8 PASS inv25_stb_390_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv25_zufallsraster_identisch cmp:inv25_hs0.out.hex=inv25_hs1.out.hex
K8 PASS inv25_ovf_raster_reset_identisch cmp:inv25_ovf_hs0.out.hex=inv25_ovf_hs1_rst.out.hex
K8 PASS inv25_ovf_flags_identisch cmp:inv25_ovf_hs0.ovfout.hex=inv25_ovf_hs1_rst.ovfout.hex
K8 PASS inv25_strobe_128_gleich_390 cmp:inv25_stb_128.out.hex=inv25_stb_390.out.hex
K8 PASS inv25_strobe_gleich_dicht cmp:inv25_stb_hs0.out.hex=inv25_stb_128.out.hex
K8 PASS inv25_resets_und_stoerpulse resets=400,stoerpulse_bei_busy=31353
K8 PASS inv25_stoerpulse stoerpulse_bei_busy=150043
K8 PASS inv27_hs1 rc=0(soll:0)
K8 PASS inv27_hs1_vergleich sollworte=640000,verglichen=640000,abweichungen=0;flags=10000,abweichungen=0
K8 PASS inv27_ovf_hs1_rst rc=0(soll:0)
K8 PASS inv27_ovf_hs1_rst_vergleich sollworte=128000,verglichen=128000,abweichungen=0;flags=2000,abweichungen=0
K8 PASS inv27_stb_hs0 rc=0(soll:0)
K8 PASS inv27_stb_hs0_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv27_stb_128 rc=0(soll:0)
K8 PASS inv27_stb_128_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv27_stb_390 rc=0(soll:0)
K8 PASS inv27_stb_390_vergleich sollworte=19200,verglichen=19200,abweichungen=0;flags=300,abweichungen=0
K8 PASS inv27_zufallsraster_identisch cmp:inv27_hs0.out.hex=inv27_hs1.out.hex
K8 PASS inv27_ovf_raster_reset_identisch cmp:inv27_ovf_hs0.out.hex=inv27_ovf_hs1_rst.out.hex
K8 PASS inv27_ovf_flags_identisch cmp:inv27_ovf_hs0.ovfout.hex=inv27_ovf_hs1_rst.ovfout.hex
K8 PASS inv27_strobe_128_gleich_390 cmp:inv27_stb_128.out.hex=inv27_stb_390.out.hex
K8 PASS inv27_strobe_gleich_dicht cmp:inv27_stb_hs0.out.hex=inv27_stb_128.out.hex
K8 PASS inv27_resets_und_stoerpulse resets=400,stoerpulse_bei_busy=31353
K8 PASS inv27_stoerpulse stoerpulse_bei_busy=150043
K5 PASS levelc_fwd24 rc=0(soll:0)
K5 PASS rel_blockmax_fwd24 max=2.500347e-05(grenze:2^-14=6.1035e-05),bloecke=10000,nullbloecke_falsch=0,abs_max_lsb=12.8952,rel_vollausschlag=1.537226e-06
K5 PASS levelc_inv25 rc=0(soll:0)
K5 PASS rel_blockmax_inv25 max=1.479666e-05(grenze:2^-14=6.1035e-05),bloecke=10000,nullbloecke_falsch=0,abs_max_lsb=52.9532,rel_vollausschlag=3.156254e-06
K5 PASS levelc_inv27 rc=0(soll:0)
K5 PASS rel_blockmax_inv27 max=4.985369e-06(grenze:2^-14=6.1035e-05),bloecke=10000,nullbloecke_falsch=0,abs_max_lsb=56.1030,rel_vollausschlag=8.360004e-07
K5 PASS levelc_tx_arch rc=0(soll:0)
K5 PASS rel_blockmax_tx_arch max=1.537875e-05(grenze:2^-14=6.1035e-05),bloecke=2750,nullbloecke_falsch=0,abs_max_lsb=12.9298,rel_vollausschlag=7.706759e-07
K5 PASS levelc_tx_m1 rc=0(soll:0)
K5 PASS rel_blockmax_tx_m1 max=3.666624e-06(grenze:2^-14=6.1035e-05),bloecke=2750,nullbloecke_falsch=0,abs_max_lsb=16.7043,rel_vollausschlag=2.489140e-07
K6 PASS fwd24_start_bis_done min=485,max=485(grenze:700)
K6 PASS fwd24_laden_bis_done_dicht min=549,max=549(grenze:700)
K6 PASS fwd24_hs1_start_bis_done min=485,max=485(grenze:700)
K6 PASS fwd24_ovf_hs0_start_bis_done min=485,max=485(grenze:700)
K6 PASS fwd24_ovf_hs1_rst_start_bis_done min=485,max=485(grenze:700)
K6 PASS fwd24_stb_128_start_bis_done min=485,max=485(grenze:700)
K6 PASS fwd24_stb_390_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_laden_bis_done_dicht min=549,max=549(grenze:700)
K6 PASS inv25_hs1_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_ovf_hs0_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_ovf_hs1_rst_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_stb_128_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv25_stb_390_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_laden_bis_done_dicht min=549,max=549(grenze:700)
K6 PASS inv27_hs1_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_ovf_hs0_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_ovf_hs1_rst_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_stb_128_start_bis_done min=485,max=485(grenze:700)
K6 PASS inv27_stb_390_start_bis_done min=485,max=485(grenze:700)
K6 PASS tx_arch_laden_bis_done_dicht start_bis_done=485..485,laden_bis_done=549..549(grenze:700)
K6 PASS tx_m1_laden_bis_done_dicht start_bis_done=485..485,laden_bis_done=549..549(grenze:700)
K10 PASS mut_rom16_fwd24 rc=0(soll:0)
K10 PASS mut16_fwd24_jedes_bit_erkannt mutationen=1152,unerkannt=0
K10 PASS mut_rom16_inv25 rc=0(soll:0)
K10 PASS mut16_inv25_jedes_bit_erkannt mutationen=1152,unerkannt=0
K10 PASS mut_rom18_inv27 rc=0(soll:0)
K10 PASS mut18_inv27_jedes_bit_erkannt mutationen=1280,unerkannt=0
K11 PASS neg_ok rc=0(soll:0)
K11 PASS neg_ok_inv27 rc=0(soll:0)
K11 PASS neg_exp_bit rc=1(soll:nz)
K11 PASS neg_stim_bit rc=1(soll:nz)
K11 PASS neg_exp_kurz rc=1(soll:nz)
K11 PASS neg_ovf_flag rc=1(soll:nz)
K11 PASS neg_richtung rc=1(soll:nz)
K11 PASS neg_rom rc=1(soll:nz)
K11 PASS neg_levelc_ok rc=0(soll:0)
K11 PASS neg_levelc_datei rc=0(soll:0)
K11 PASS neg_levelc_fehler rc=1(soll:nz)
K11 PASS neg_levelc_richtung rc=1(soll:nz)
```
