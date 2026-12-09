# AP-15 – `hnap_cordic`, `hnap_divu`: Ergebnisprotokoll

Erzeugt von `tb/ap15/ap15_report.py` aus dem Lauf `make -C tb/ap15 all` vom 2026-11-24 21:27.
Alle Zahlen sind Messwerte dieses Laufs (`build/checks.txt`, `build/meas_*.txt`, `build/sim/*.rpt`).

**Gesamtergebnis: alle harten Kriterien erfüllt** (Exit-Code von `make all` = 0).

## 1. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_cordic.v` | serieller CORDIC, Vektor- und Rotationsmodus, bitgleich zu `model/hnap_fxp/cordic.py` |
| `rtl/hnap_divu.v` | serieller rückstellender Dividierer u24/u24 → u24, Parameter `FRAC`, bitgleich zu `model/hnap_fxp/divu.py` |
| `tb/ap15/tb_ap15_cordic.v`, `tb_ap15_divu.v` | Testbenches (Stimulus `$readmemh`, Vergleich `tb/common/hnap_tb_cmp`) |
| `tb/ap15/ap15_prep.py` | zerlegt die Model-Vektordateien in Stimulus-/Sollwert-`.hex` (rechnet nichts) |
| `tb/ap15/ap15_levelc.py` | Ebene C: DUT-Ausgang gegen `atan2`/`hypot` (double); Dividierer gegen Python-Ganzzahldivision |
| `tb/ap15/ap15_neg.py` | Dateien der Negativproben |
| `tb/ap15/run_ap15.sh`, `Makefile` | Ablauf, `make all` / `make synth` / `make clean` |
| `tb/ap15/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (kein Kriterium) |
| `docs/abweichungen/ap15.md` | Präzisierungen/Abweichungen gegenüber ARCH §6.3 |

## 2. Abnahmekriterien (PLAN §3, Zeile AP-15)

| Kriterium laut Plan | Messwert | Ergebnis |
|---|---|---|
| Ebene B exakt, CORDIC, ≥ 100 000 Fälle inkl. Achsen, 0, Vollausschlag | Vektormodus 100000 Fälle (Null 3, Achsen 2122, Vollausschlag 32), Rotationsmodus 100000 Fälle (Null 11, Achsen 2062, Vollausschlag 44, Winkel −π 8, ±π/2 17): **0 Abweichungen** in allen Ausgangsfeldern | erfüllt (K1) |
| Ebene B exakt, Dividierer, ≥ 100 000 Fälle | je 100000 Fälle für `FRAC` = 0, 14, 24 (Überlauffälle: 0 / 47496 / 71649; Division durch 0: 3529 / 3560 / 3474): **0 Abweichungen** in q, r, ovf, dbz | erfüllt (K2) |
| Ebene C: Phase ≤ 1e-4 rad | max. **2.0373e-05 rad** über 100000 Fälle (bei x,y = 5002397,-4922903); Eingang (0, 0): 3 Fälle, alle Phase 0 / Betrag 0 / `zero` = 1 | erfüllt (K3) |
| Ebene C: Betrag ≤ 1e-4 relativ | Ausgang Mantisse/Exponent (`out_mag_m / 2^(out_exp+2)`): max. **1.9516e-06** über den gesamten Bereich; ganzzahliger Ausgang `out_mag` für Beträge ≥ 2^14: max. **3.0844e-05** (69381 Fälle) | erfüllt (K4) |
| – dasselbe für den ganzzahligen Ausgang `out_mag` bei Beträgen < 2^14 | max. relativ 2.9289e-01, max. absolut 0.5275 LSB; 21339 von 30616 Fällen über 1e-4 | **nicht erreichbar** (Auflösung der Ganzzahl, s. §4); nicht im Exit-Code |
| Division durch 0 definiert (Sättigung + Flag) | 3529 / 3560 / 3474 Fälle mit d = 0 (`FRAC` 0 / 14 / 24): alle q = 0xFFFFFF, r = 0, `ovf` = 1, `dbz` = 1; falsch: 0 / 0 / 0. Unabhängig vom Model mit Python-Ganzzahldivision nachgerechnet: 0 / 0 / 0 falsche Ergebnisse | erfüllt (K5) |

Regeln aus PLAN §1:

| Regel | Prüfung | Ergebnis |
|---|---|---|
| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` (238 Einträge); AP-15 benutzt selbst nur Model-Vektoren | erfüllt (K0) |
| 4 drei Werkzeugstufen | `tools/lint.sh` (iverilog, verilator, xvlog) auf `hnap_cordic.v`, `hnap_divu.v` ohne `--tb`; beide Testbenches mit `--tb` | erfüllt (K6) |
| 5 Strobe-Vertrag (sinngemäß) | Beide Module sind VR-Rechenwerke ohne `smp_stb`; an die Stelle der zwei Strobe-Raster treten zwei Handshake-Raster: dichteste Folge (`in_valid` = `out_ready` = 1) und Zufallspausen mit Gegendruck. Ausgabedateien bytegleich; zusätzlich gemischte Modusfolge und Reset mitten in der Rechnung (CORDIC 1030 Resets, Dividierer je 990) | erfüllt (K7) |
| 6 Taktzahlen | Latenz datenunabhängig (min = max), s. §3 | erfüllt (K8) |
| 3 selbstprüfend | Negativproben: gekipptes Sollwert-Bit, gekipptes Stimulus-Bit, gekürzte Sollwertdatei, gelöschtes `dbz`-Flag → Exit-Code ≠ 0; Kontrollproben → 0; `ap15_levelc.py` erkennt 9 LSB Phasenfehler | erfüllt (K9) |

## 3. Taktzahlen (gemessen)

Latenz = Takte vom Übernahmetakt (`in_valid & in_ready`) bis zum ersten Takt mit `out_valid`.

| Modul / Modus | min | max | ARCH §6.3 (Schätzung) | Model-Schätzung |
|---|---|---|---|---|
| `hnap_cordic` Vektor | 24 | 24 | 20 | 22 |
| `hnap_cordic` Rotation | 26 | 26 | 20 | 22 |
| `hnap_divu` FRAC = 0 | 25 | 25 | 26 | 24 + FRAC Schritte |
| `hnap_divu` FRAC = 14 | 39 | 39 | – | 24 + FRAC Schritte |
| `hnap_divu` FRAC = 24 | 49 | 49 | – | 24 + FRAC Schritte |

Der CORDIC braucht 24 bzw. 26 statt der in ARCH geschätzten 20 Takte (Blocknormierung 2 Takte, Gewinnausgleich
2 Takte je Komponente auf einem 18×18-Multiplizierer). Auswirkung auf das Budget ARCH §7 („Entzerrer + Pilot-Fit
je Symbol ≈ 2 100 Takte“: 40 Drehungen + 8 Vektor-CORDIC): 40·26 + 8·24 = 1 232 statt 960 Takte, also ≈ 2 370 statt
≈ 2 100 bei einem Budget von einem Symbol (≥ 68 · 128 = 8 704 Takte). Ein Auftrag belegt das Rechenwerk bis zur
Abnahme des Ergebnisses; dichteste Folge: Latenz + 1 Takte je Auftrag.

Simulierte Takte je Lauf (dichteste Folge): CORDIC Vektor 2500005, Rotation 2700005; Dividierer FRAC 0/14/24: 2600005 / 4000005 / 5000005.

## 4. Genauigkeit (Ebene C, DUT-Ausgang gegen double)

| Größe | Messwert |
|---|---|
| Phase, max. Fehler | 2.0373e-05 rad (Grenze 1e-4; 1 LSB s18 = 2,40e-5 rad) |
| Betrag aus Mantisse/Exponent, max. relativ | 1.9516e-06 (bei x,y = -1163431,-4315010) |
| Betrag ganzzahlig, Beträge ≥ 2^14, max. relativ | 3.0844e-05 |
| Betrag ganzzahlig, Beträge < 2^14 | max. relativ 2.9289e-01, max. absolut 0.5275 LSB |
| Rotation, max. Fehlerbetrag | 96.1106 LSB; relativ zu \|v\| für \|v\| ≥ 2^14: 4.1680e-05; Überschuss über 2e-5·\|v\|: 0.6989 LSB |

Zum ganzzahligen Betrag unter 2^14: Ein auf Ganzzahl gerundeter Wert weicht bis 0,5 LSB vom wahren Betrag ab; bei
Betrag B ist das relativ 0,5/B, also > 1e-4 für B < 5000 – unabhängig vom Rechenverfahren (kleinster Fall: (1, 1) →
`out_mag` = 1 statt 1,414). Das Kriterium ist für diesen Ausgang in diesem Bereich **objektiv nicht erreichbar** und
wird nicht als erfüllt gemeldet. Erfüllt ist es über den gesamten Eingangsbereich für den Betragsausgang
Mantisse/Exponent, den das normative Model (AP-M1, `docs/abweichungen/apm1.md` A3) genau deshalb vorsieht.
Verbraucher, die kleine Beträge brauchen (`hnap_chest`, `hnap_eq_track`), müssen `out_mag_m`/`out_exp` benutzen.

## 5. Schnittstellen (für nachfolgende Pakete)

```
hnap_cordic #(TAGW = 4)
  clk, rst                                  rst synchron, aktiv 1
  in_valid, in_ready                        Übernahme bei in_valid & in_ready; in_ready nur im Ruhezustand
  in_mode                                   0 = Vektor, 1 = Rotation
  in_x[23:0], in_y[23:0]  s24               in_angle[17:0] s18 (nur Rotation), in_tag[TAGW-1:0]
  out_valid, out_ready                      Daten stabil, bis out_ready = 1
  out_mode, out_tag
  Vektor:   out_phase[17:0] s18 (2^18 = 2π, +π als −2^17), out_mag[24:0] u25,
            out_mag_m[27:0] u28, out_exp[4:0] (Betrag = out_mag_m / 2^(out_exp+2)), out_zero
  Rotation: out_xr[24:0], out_yr[24:0] s25  = (x + jy)·e^{j·angle}, gewinnkompensiert, gerundet
  nicht zum Modus gehörende Ausgänge = 0
  Latenz: Vektor 24, Rotation 26 Takte

hnap_divu #(FRAC = 0, TAGW = 4)
  clk, rst, in_valid, in_ready, in_n[23:0], in_d[23:0], in_tag
  out_valid, out_ready, out_q[23:0] = floor(n·2^FRAC / d), out_r[23:0], out_ovf, out_dbz, out_tag
  Überlauf: q = 0xFFFFFF, r = 0, ovf = 1; d = 0: zusätzlich dbz = 1
  Latenz: 25 + FRAC Takte
```

## 6. Synthese (informativ, kein Abnahmekriterium)

`make -C tb/ap15 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, Takt 10 ns;
Zeitwerte sind Schätzungen nach der Synthese ohne Platzierung). Stand der Datei `synth_result.txt`:

```
[hnap_cordic]
WNS_NS=2.839
LUT=863
FF=236
DSP=1
CARRY4=62
[hnap_divu_FRAC0]
WNS_NS=5.225
LUT=144
FF=111
DSP=0
CARRY4=11
[hnap_divu_FRAC24]
WNS_NS=5.225
LUT=145
FF=111
DSP=0
CARRY4=11
```

## 7. Abweichungen / Präzisierungen

Vollständig in `docs/abweichungen/ap15.md`. Kurzfassung: Latenz CORDIC 24/26 statt 20 Takte; Dividierer 25 + FRAC;
Kennung `in_tag`/`out_tag` statt eines eingebauten Arbiters; nicht benutzte Ausgänge 0; das Model wurde nicht
geändert.

## 8. OFFEN

- **Arbiter** für `hnap_sync`, `hnap_chest`, `hnap_eq_track` (ARCH §6.3, Spalte Zeit): nicht Teil der Dateiliste von
  AP-15 und nicht geliefert. Die Module reichen dafür `in_tag` → `out_tag` durch; der Arbiter gehört in das Paket,
  das die Verbraucher zusammenschaltet (AP-25/26/27).
- **Ganzzahliger Betrag < 2^14:** Kriterium 1e-4 relativ nicht erreichbar (s. §4); Verbraucher müssen
  Mantisse/Exponent verwenden.
- **Zeitverhalten/Ressourcen** sind nur nach Synthese geschätzt (§6), nicht platziert und nicht im Gesamtentwurf
  gemessen; maßgeblich wird AP-41.
- **Rotationsmodus Ebene C:** der Plan nennt dafür keine Grenze; gemessen und in §4 protokolliert, nicht bewertet.
- **`FRAC`-Werte:** bitgenau geprüft sind 0, 14 und 24; welchen Wert `hnap_chest`/`hnap_eq_track` brauchen, legt
  AP-M3 fest.

## 9. Einzelprüfungen dieses Laufs

```
K0 PASS pruefungen=1 fehlgeschlagen=0
K1 PASS pruefungen=10 fehlgeschlagen=0
K2 PASS pruefungen=18 fehlgeschlagen=0
K3 PASS pruefungen=3 fehlgeschlagen=0
K4 PASS pruefungen=2 fehlgeschlagen=0
K5 PASS pruefungen=6 fehlgeschlagen=0
K6 PASS pruefungen=4 fehlgeschlagen=0
K7 PASS pruefungen=25 fehlgeschlagen=0
K8 PASS pruefungen=12 fehlgeschlagen=0
K9 PASS pruefungen=13 fehlgeschlagen=0
```

```
K0 PASS sha256_238 rc=0,eintraege=238
K6 PASS lint_hnap_cordic rc=0(soll:0)
K6 PASS lint_hnap_divu rc=0(soll:0)
K6 PASS lint_tb_cordic rc=0(soll:0)
K6 PASS lint_tb_divu rc=0(soll:0)
K1 PASS model_cordic_gen rc=0(soll:0)
K1 PASS prep_cordic rc=0(soll:0)
K2 PASS model_divu_gen_frac0 rc=0(soll:0)
K2 PASS prep_divu_frac0 rc=0(soll:0)
K2 PASS model_divu_gen_frac14 rc=0(soll:0)
K2 PASS prep_divu_frac14 rc=0(soll:0)
K2 PASS model_divu_gen_frac24 rc=0(soll:0)
K2 PASS prep_divu_frac24 rc=0(soll:0)
K1 PASS abdeckung_VEC faelle=100000,null=3,achsen=2122,vollausschlag=32
K1 PASS abdeckung_ROT faelle=100000,null=11,achsen=2062,vollausschlag=44
K2 PASS abdeckung_divu_frac0 faelle=100000,div_durch_0=3529,ueberlauf=0,vollausschlag=23
K2 PASS abdeckung_divu_frac14 faelle=100000,div_durch_0=3560,ueberlauf=47496,vollausschlag=23
K2 PASS abdeckung_divu_frac24 faelle=100000,div_durch_0=3474,ueberlauf=71649,vollausschlag=23
K1 PASS iverilog_cordic_vec rc=0(soll:0)
K1 PASS iverilog_cordic_rot rc=0(soll:0)
K7 PASS iverilog_cordic_mix rc=0(soll:0)
K2 PASS iverilog_divu_frac0 rc=0(soll:0)
K2 PASS iverilog_divu_frac14 rc=0(soll:0)
K2 PASS iverilog_divu_frac24 rc=0(soll:0)
K9 PASS iverilog_cordic_neg rc=0(soll:0)
K9 PASS iverilog_divu_neg rc=0(soll:0)
K9 PASS neg_dateien rc=0(soll:0)
K1 PASS cordic_vec_hs0 rc=0(soll:0)
K1 PASS cordic_vec_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K1 PASS cordic_rot_hs0 rc=0(soll:0)
K1 PASS cordic_rot_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K2 PASS divu0_hs0 rc=0(soll:0)
K2 PASS divu0_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K2 PASS divu14_hs0 rc=0(soll:0)
K2 PASS divu14_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K2 PASS divu24_hs0 rc=0(soll:0)
K2 PASS divu24_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS cordic_vec_hs1 rc=0(soll:0)
K7 PASS cordic_vec_hs1_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS cordic_rot_hs1 rc=0(soll:0)
K7 PASS cordic_rot_hs1_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS cordic_mix_hs0 rc=0(soll:0)
K7 PASS cordic_mix_hs0_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS cordic_mix_hs1_rst rc=0(soll:0)
K7 PASS cordic_mix_hs1_rst_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS cordic_vec_raster_identisch cmp:cordic_vec_hs0.out.hex=cordic_vec_hs1.out.hex
K7 PASS cordic_rot_raster_identisch cmp:cordic_rot_hs0.out.hex=cordic_rot_hs1.out.hex
K7 PASS cordic_mix_raster_identisch cmp:cordic_mix_hs0.out.hex=cordic_mix_hs1_rst.out.hex
K7 PASS divu0_hs1_rst rc=0(soll:0)
K7 PASS divu0_hs1_rst_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS divu0_raster_identisch cmp:divu0_hs0.out.hex=divu0_hs1_rst.out.hex
K7 PASS divu14_hs1_rst rc=0(soll:0)
K7 PASS divu14_hs1_rst_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS divu14_raster_identisch cmp:divu14_hs0.out.hex=divu14_hs1_rst.out.hex
K7 PASS divu24_hs1_rst rc=0(soll:0)
K7 PASS divu24_hs1_rst_vergleich soll=100000,verglichen=100000,abweichungen=0
K7 PASS divu24_raster_identisch cmp:divu24_hs0.out.hex=divu24_hs1_rst.out.hex
K7 PASS cordic_resets_mitten_in_rechnung resets=1030
K7 PASS divu0_resets_mitten_in_rechnung resets=990
K7 PASS divu14_resets_mitten_in_rechnung resets=990
K7 PASS divu24_resets_mitten_in_rechnung resets=990
K3 PASS levelc_cordic_vec rc=0(soll:0)
K3 PASS phase_max_rad max=2.0373e-05rad(grenze:1e-4),faelle=100000
K3 PASS eingang_null_definiert faelle=3,falsch=0
K4 PASS betrag_mantisse_exponent_rel max=1.9516e-06(grenze:1e-4),gesamter_bereich
K4 PASS betrag_ganzzahlig_ab_2^14_rel max=3.0844e-05(grenze:1e-4),faelle=69381
K5 PASS divu_frac0_unabhaengig rc=0(soll:0)
K5 PASS div_durch_0_frac0 faelle=3529,falsch=0,ueberlauf_faelle=0
K5 PASS divu_frac14_unabhaengig rc=0(soll:0)
K5 PASS div_durch_0_frac14 faelle=3560,falsch=0,ueberlauf_faelle=47496
K5 PASS divu_frac24_unabhaengig rc=0(soll:0)
K5 PASS div_durch_0_frac24 faelle=3474,falsch=0,ueberlauf_faelle=71649
K8 PASS latenz_cordic_vektor_hs0 min=24,max=24(soll:24)
K8 PASS latenz_cordic_vektor_hs1 min=24,max=24(soll:24)
K8 PASS latenz_cordic_rotation_hs0 min=26,max=26(soll:26)
K8 PASS latenz_cordic_rotation_hs1 min=26,max=26(soll:26)
K8 PASS latenz_cordic_mix_vektor min=24,max=24(soll:24)
K8 PASS latenz_cordic_mix_rotation min=26,max=26(soll:26)
K8 PASS latenz_divu_frac0_hs0 min=25,max=25(soll:25)
K8 PASS latenz_divu_frac0_hs1 min=25,max=25(soll:25)
K8 PASS latenz_divu_frac14_hs0 min=39,max=39(soll:39)
K8 PASS latenz_divu_frac14_hs1 min=39,max=39(soll:39)
K8 PASS latenz_divu_frac24_hs0 min=49,max=49(soll:49)
K8 PASS latenz_divu_frac24_hs1 min=49,max=49(soll:49)
K9 PASS neg_cordic_ok rc=0(soll:0)
K9 PASS neg_cordic_exp_bit rc=1(soll:nz)
K9 PASS neg_cordic_stim_bit rc=1(soll:nz)
K9 PASS neg_cordic_exp_kurz rc=1(soll:nz)
K9 PASS neg_divu_ok rc=0(soll:0)
K9 PASS neg_divu_exp_bit rc=1(soll:nz)
K9 PASS neg_divu_stim_bit rc=1(soll:nz)
K9 PASS neg_divu_dbz_flag rc=1(soll:nz)
K9 PASS neg_levelc_phase rc=1(soll:nz)
K9 PASS neg_levelc_ok rc=0(soll:0)
```
