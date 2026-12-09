# RESULT – AP-24 `hnap_sync` (Synchronisation)

Erzeugt von `tb/ap24/ap24_report.py` aus dem Lauf `make -C tb/ap24 all` vom 2026-11-24 22:11 (Dauer 442 s). Alle Zahlen sind gemessen (Dateien unter `tb/ap24/build/`); erfüllt/nicht erfüllt stammt aus den Exit-Codes, Dateivergleichen (`cmp`) und KEY=VALUE-Zählern des Laufs, nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (902 Einzelprüfungen, davon 0 fehlgeschlagen).

Lieferumfang: `rtl/hnap_sync.v`; `tb/ap24/{Makefile, run_ap24.sh, tb_ap24.v, ap24_gen.py, ap24_check.py, ap24_sum.py, ap24_mut.py, ap24_report.py, synth_ooc.tcl}`; Abweichungen `docs/abweichungen/ap24.md`.

## 1. Abnahmekriterien des Plans (PLAN §3, AP-24)

| Plan-Kriterium | Ergebnis | Messwert |
|---|---|---|
| Ebene B exakt (Zustandsfolge, `t0`, `tau`, `cfo`, `rssi_e`, Akquisitionsindex) in allen Läufen; [Stufe 1] inkl. Mantissen, Exponenten, `Δθ` (`f0_events`) | erfüllt | 99 Sätze × 2 Raster, 10 301 151 Abtastwerte je Raster, 50 623 Auswertungen (14 933 SEEK, 4 572 Detektionen, 4 572 S0a, 4 565 S0b, 21 981 S1-Versuche, 3 804 Akquisitionen mit je 64 S1-Fensterwerten): **0 abweichende Zeilen** (cmp gegen die Model-Erwartung je Lauf) |
| digitale Stille → keine Detektion | erfüllt | 12 000 Nullwerte: 187 SEEK-Auswertungen, alle mit E = 0, 0 Detektionen; insgesamt 3 999 SEEK-Auswertungen mit E = 0 (auch die stillen RA-Fenster der BS-Sätze), RTL = Model |
| 16 S1-Fehlversuche → Reset und Neusuche, erste SEEK-Auswertung danach nach 32 Abtastwerten | erfüllt | `synctest` Variante 3 (S0a/S0b ohne S1, AP-H1) bei Nennpegel: 64 von 64 Läufen mit Reset; über alle Sätze 780 Resets nach dem 16. Versuch, nächste Auswertung genau +32: 780, danach (falls SEEK ohne Detektion) +64: 648; Verletzungen 0 |
| Re-Sync-Fenster UE und RA-Fenster BS | erfüllt | UE: 120 Re-Syncs, erste Auswertung beim Abtastwert nach (sf 0, sym 47) in 120, CFO-Filter 120/120; BS: 42 RA-Fenster (7 mit Akquisition, 35 ohne – diese laufen bis zur Grenze b + 1087: 35), Auswertungen außerhalb der Fenster: 0 |
| jede Auswertung fertig, bevor ihr Ergebnis in der Referenz-Zeitfolge gebraucht wird (Assertion; [Stufe 1] retrospektiv: Fenster beim Lesen im Ring, Ergebnis vor Gebrauch) | erfüllt | in allen 198 Läufen: Fenster nicht mehr im Ring 0, Akquisition nach Abtastwert s + 68 0, FFT-Überlauf 0, Protokollfehler 0; größter Rückstand der Akquisition 11 (128 Takte) bzw. 4 (390/391) Abtastwerte von höchstens 67 |

Regeln aus PLAN §1: Lint (K1) erfüllt, Strobe-Vertrag (K7) erfüllt, Vektorbestand (K0) erfüllt, selbstprüfend (K9, K10) erfüllt/erfüllt.

## 2. Alle Kriterien des Laufs

| Nr. | Kriterium | Ergebnis | Prüfungen | fehlgeschlagen |
|---|---|---|---:|---:|
| K0 | Vektorbestand `ref/vectors` (238) und `ref/vectors_ext` unverändert (PLAN §1 Regel 7) | erfüllt | 2 | 0 |
| K1 | drei Werkzeugstufen (iverilog, verilator, xvlog) für `hnap_sync.v`, Testbench mit `--tb` (Regel 4) | erfüllt | 2 | 0 |
| K2 | Ebene B exakt gegen `model/hnap_fxp` in allen Läufen (jede Auswertung, Akquisition, S1-Fenster) | erfüllt | 504 | 0 |
| K3 | digitale Stille → keine Detektion | erfüllt | 6 | 0 |
| K4 | 16 S1-Fehlversuche → Reset und Neusuche, nächste SEEK-Auswertung nach 32 Abtastwerten, dann 64er-Raster | erfüllt | 6 | 0 |
| K5 | Re-Sync-Fenster UE und RA-Fenster BS | erfüllt | 42 | 0 |
| K6 | Budget-Assertion: Fenster beim Laden im Ring, Akquisition vor Abtastwert s + 68, kein FFT-Überlauf, Protokoll | erfüllt | 199 | 0 |
| K7 | Strobe-Vertrag: 128 fest und 390/391 identisch (Regel 5) | erfüllt | 99 | 0 |
| K8 | Sonderregel tau' bei +π (Fehlerinjektion im CORDIC-Ergebnis, beide Zweige) | erfüllt | 9 | 0 |
| K9 | Negativproben (verfälschte Erwartung/Stimulus/Schwelle, Budget-Verletzung) werden erkannt | erfüllt | 9 | 0 |
| K10 | Mutationstest: jede Mutation von `hnap_sync.v` wird erkannt | erfüllt | 4 | 0 |
| K11 | Gegenprobe mit iverilog (Raster 390/391) gleich dem Model | erfüllt | 5 | 0 |
| K12 | Abdeckung der Sätze (Zähler aus dem Model) | erfüllt | 15 | 0 |

K0–K7 gehen auf den Plan zurück (§3 AP-24, §1 Regeln 3–7); K8–K12 sind Zusätze dieses Pakets und gehen ebenfalls hart in den Exit-Code ein.

## 3. Sätze (Erwartung aus dem Model, Steuerbefehle wie AP-27)

| Satz | Quelle | Abtastwerte | Auswertungen | Detektionen | S1-Versuche | 16er-Resets | Akquisitionen | RTL = Model (128 / 390) |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `bs_loop_mcs0` | `vectors/loop_mcs0/b0_bs_rxin_i12.txt`, BS | 208 896 | 92 | 1 | 2 | 0 | 1 | ja / ja |
| `bs_loop_mcs0_ext` | `vectors_ext/loop_mcs0_ext/b0_bs_rxin_i12.txt`, BS | 208 896 | 92 | 1 | 2 | 0 | 1 | ja / ja |
| `bs_loop_mcs0_ta` | `vectors_ext/loop_mcs0_ta/b0_bs_rxin_i12.txt`, BS | 208 896 | 93 | 1 | 3 | 0 | 1 | ja / ja |
| `bs_loop_mcs6` | `vectors/loop_mcs6/b0_bs_rxin_i12.txt`, BS | 208 896 | 92 | 1 | 2 | 0 | 1 | ja / ja |
| `bs_loop_mcs6_ch` | `vectors_ext/loop_mcs6_ch/b0_bs_rxin_i12.txt`, BS | 208 896 | 93 | 1 | 3 | 0 | 1 | ja / ja |
| `bs_loop_mcs6_ext` | `vectors_ext/loop_mcs6_ext/b0_bs_rxin_i12.txt`, BS | 208 896 | 92 | 1 | 2 | 0 | 1 | ja / ja |
| `ctl` | start/stop/Reset während laufender Auswertungen | 5 950 | 53 | 4 | 22 | 1 | 3 | ja / ja |
| `pi_0000` | `synctest` Läufe 0…123, +π-Injektion | 105 338 | 2 108 | 124 | 1454 | 80 | 44 | ja / ja |
| `pi_0330` | `synctest` Läufe 330…453, +π-Injektion | 105 338 | 2 106 | 124 | 1454 | 80 | 44 | ja / ja |
| `pi_0660` | `synctest` Läufe 660…783, +π-Injektion | 105 338 | 2 108 | 124 | 1454 | 80 | 44 | ja / ja |
| `pi_0990` | `synctest` Läufe 990…1053, +π-Injektion | 105 952 | 2 507 | 128 | 1782 | 106 | 22 | ja / ja |
| `silence` | Stille, ±1 LSB, Einzelimpuls | 6 800 | 106 | 0 | 0 | 0 | 0 | ja / ja |
| `silence0` | 12 000 Nullwerte | 12 000 | 187 | 0 | 0 | 0 | 0 | ja / ja |
| `stl_0000` | `synctest` Läufe 0…61, × 1/1024 (−60,2 dB) | 50 747 | 368 | 62 | 166 | 0 | 62 | ja / ja |
| `stl_0062` | `synctest` Läufe 62…123, × 1/1024 (−60,2 dB) | 54 591 | 428 | 62 | 166 | 0 | 62 | ja / ja |
| `stl_0124` | `synctest` Läufe 124…185, × 1/1024 (−60,2 dB) | 58 435 | 488 | 62 | 166 | 0 | 62 | ja / ja |
| `stl_0186` | `synctest` Läufe 186…247, × 1/1024 (−60,2 dB) | 62 279 | 548 | 62 | 166 | 0 | 62 | ja / ja |
| `stl_0248` | `synctest` Läufe 248…309, × 1/1024 (−60,2 dB) | 66 123 | 608 | 62 | 166 | 0 | 62 | ja / ja |
| `stl_0310` | `synctest` Läufe 310…371, × 1/1024 (−60,2 dB) | 56 107 | 443 | 62 | 155 | 0 | 62 | ja / ja |
| `stl_0372` | `synctest` Läufe 372…433, × 1/1024 (−60,2 dB) | 53 351 | 407 | 62 | 163 | 0 | 62 | ja / ja |
| `stl_0434` | `synctest` Läufe 434…495, × 1/1024 (−60,2 dB) | 57 195 | 468 | 62 | 164 | 0 | 62 | ja / ja |
| `stl_0496` | `synctest` Läufe 496…557, × 1/1024 (−60,2 dB) | 61 039 | 527 | 62 | 162 | 0 | 62 | ja / ja |
| `stl_0558` | `synctest` Läufe 558…619, × 1/1024 (−60,2 dB) | 64 883 | 588 | 62 | 164 | 0 | 62 | ja / ja |
| `stl_0620` | `synctest` Läufe 620…681, × 1/1024 (−60,2 dB) | 61 467 | 527 | 62 | 151 | 0 | 62 | ja / ja |
| `stl_0682` | `synctest` Läufe 682…743, × 1/1024 (−60,2 dB) | 52 111 | 381 | 62 | 150 | 0 | 62 | ja / ja |
| `stl_0744` | `synctest` Läufe 744…805, × 1/1024 (−60,2 dB) | 55 955 | 441 | 62 | 150 | 0 | 62 | ja / ja |
| `stl_0806` | `synctest` Läufe 806…867, × 1/1024 (−60,2 dB) | 59 799 | 501 | 62 | 150 | 0 | 62 | ja / ja |
| `stl_0868` | `synctest` Läufe 868…929, × 1/1024 (−60,2 dB) | 63 643 | 561 | 62 | 150 | 0 | 62 | ja / ja |
| `stl_0930` | `synctest` Läufe 930…991, × 1/1024 (−60,2 dB) | 68 499 | 655 | 64 | 182 | 2 | 62 | ja / ja |
| `stl_0992` | `synctest` Läufe 992…1053, × 1/1024 (−60,2 dB) | 102 703 | 1 759 | 124 | 1146 | 62 | 62 | ja / ja |
| `stm_0000` | `synctest` Läufe 0…61, × 3/128 (−32,6 dB) | 50 747 | 368 | 62 | 166 | 0 | 62 | ja / ja |
| `stm_0062` | `synctest` Läufe 62…123, × 3/128 (−32,6 dB) | 54 591 | 428 | 62 | 166 | 0 | 62 | ja / ja |
| `stm_0124` | `synctest` Läufe 124…185, × 3/128 (−32,6 dB) | 58 435 | 488 | 62 | 166 | 0 | 62 | ja / ja |
| `stm_0186` | `synctest` Läufe 186…247, × 3/128 (−32,6 dB) | 62 279 | 548 | 62 | 166 | 0 | 62 | ja / ja |
| `stm_0248` | `synctest` Läufe 248…309, × 3/128 (−32,6 dB) | 66 123 | 608 | 62 | 166 | 0 | 62 | ja / ja |
| `stm_0310` | `synctest` Läufe 310…371, × 3/128 (−32,6 dB) | 56 107 | 444 | 62 | 157 | 0 | 62 | ja / ja |
| `stm_0372` | `synctest` Läufe 372…433, × 3/128 (−32,6 dB) | 53 351 | 408 | 62 | 165 | 0 | 62 | ja / ja |
| `stm_0434` | `synctest` Läufe 434…495, × 3/128 (−32,6 dB) | 57 195 | 468 | 62 | 164 | 0 | 62 | ja / ja |
| `stm_0496` | `synctest` Läufe 496…557, × 3/128 (−32,6 dB) | 61 039 | 527 | 62 | 162 | 0 | 62 | ja / ja |
| `stm_0558` | `synctest` Läufe 558…619, × 3/128 (−32,6 dB) | 64 883 | 588 | 62 | 164 | 0 | 62 | ja / ja |
| `stm_0620` | `synctest` Läufe 620…681, × 3/128 (−32,6 dB) | 61 467 | 528 | 62 | 153 | 0 | 62 | ja / ja |
| `stm_0682` | `synctest` Läufe 682…743, × 3/128 (−32,6 dB) | 52 111 | 387 | 62 | 163 | 0 | 62 | ja / ja |
| `stm_0744` | `synctest` Läufe 744…805, × 3/128 (−32,6 dB) | 55 955 | 447 | 62 | 163 | 0 | 62 | ja / ja |
| `stm_0806` | `synctest` Läufe 806…867, × 3/128 (−32,6 dB) | 59 799 | 507 | 62 | 163 | 0 | 62 | ja / ja |
| `stm_0868` | `synctest` Läufe 868…929, × 3/128 (−32,6 dB) | 63 643 | 567 | 62 | 163 | 0 | 62 | ja / ja |
| `stm_0930` | `synctest` Läufe 930…991, × 3/128 (−32,6 dB) | 68 499 | 661 | 64 | 195 | 2 | 62 | ja / ja |
| `stm_0992` | `synctest` Läufe 992…1053, × 3/128 (−32,6 dB) | 102 703 | 1 759 | 124 | 1146 | 62 | 62 | ja / ja |
| `stn_0000` | `synctest` Läufe 0…61, Nennpegel | 50 747 | 368 | 62 | 166 | 0 | 62 | ja / ja |
| `stn_0062` | `synctest` Läufe 62…123, Nennpegel | 54 591 | 428 | 62 | 166 | 0 | 62 | ja / ja |
| `stn_0124` | `synctest` Läufe 124…185, Nennpegel | 58 435 | 488 | 62 | 166 | 0 | 62 | ja / ja |
| `stn_0186` | `synctest` Läufe 186…247, Nennpegel | 62 279 | 548 | 62 | 166 | 0 | 62 | ja / ja |
| `stn_0248` | `synctest` Läufe 248…309, Nennpegel | 66 123 | 608 | 62 | 166 | 0 | 62 | ja / ja |
| `stn_0310` | `synctest` Läufe 310…371, Nennpegel | 56 107 | 444 | 62 | 157 | 0 | 62 | ja / ja |
| `stn_0372` | `synctest` Läufe 372…433, Nennpegel | 53 351 | 408 | 62 | 165 | 0 | 62 | ja / ja |
| `stn_0434` | `synctest` Läufe 434…495, Nennpegel | 57 195 | 468 | 62 | 164 | 0 | 62 | ja / ja |
| `stn_0496` | `synctest` Läufe 496…557, Nennpegel | 61 039 | 527 | 62 | 162 | 0 | 62 | ja / ja |
| `stn_0558` | `synctest` Läufe 558…619, Nennpegel | 64 883 | 587 | 62 | 162 | 0 | 62 | ja / ja |
| `stn_0620` | `synctest` Läufe 620…681, Nennpegel | 61 467 | 528 | 62 | 153 | 0 | 62 | ja / ja |
| `stn_0682` | `synctest` Läufe 682…743, Nennpegel | 52 111 | 388 | 62 | 164 | 0 | 62 | ja / ja |
| `stn_0744` | `synctest` Läufe 744…805, Nennpegel | 55 955 | 448 | 62 | 164 | 0 | 62 | ja / ja |
| `stn_0806` | `synctest` Läufe 806…867, Nennpegel | 59 799 | 508 | 62 | 164 | 0 | 62 | ja / ja |
| `stn_0868` | `synctest` Läufe 868…929, Nennpegel | 63 643 | 568 | 62 | 164 | 0 | 62 | ja / ja |
| `stn_0930` | `synctest` Läufe 930…991, Nennpegel | 68 499 | 662 | 64 | 196 | 2 | 62 | ja / ja |
| `stn_0992` | `synctest` Läufe 992…1053, Nennpegel | 102 703 | 1 759 | 124 | 1146 | 62 | 62 | ja / ja |
| `stress1` | Rauschen/Präambeln, Pegel, CFO, Schwellen, Grenzen, Filter (Seed 1) | 66 214 | 1 599 | 112 | 939 | 31 | 62 | ja / ja |
| `stress2` | Rauschen/Präambeln, Pegel, CFO, Schwellen, Grenzen, Filter (Seed 2) | 56 219 | 1 293 | 94 | 692 | 21 | 52 | ja / ja |
| `stress3` | Rauschen/Präambeln, Pegel, CFO, Schwellen, Grenzen, Filter (Seed 3) | 58 560 | 1 368 | 111 | 727 | 21 | 71 | ja / ja |
| `stress4` | Rauschen/Präambeln, Pegel, CFO, Schwellen, Grenzen, Filter (Seed 4) | 65 163 | 1 531 | 120 | 855 | 23 | 72 | ja / ja |
| `ue_a0_loop_mcs0_ext` | `vectors_ext/loop_mcs0_ext/a0_ue_rxin_i12.txt`, UE | 208 896 | 158 | 6 | 12 | 0 | 6 | ja / ja |
| `ue_a0_loop_mcs0_ta` | `vectors_ext/loop_mcs0_ta/a0_ue_rxin_i12.txt`, UE | 208 896 | 158 | 6 | 12 | 0 | 6 | ja / ja |
| `ue_a0_loop_mcs6_ch` | `vectors_ext/loop_mcs6_ch/a0_ue_rxin_i12.txt`, UE | 208 896 | 158 | 6 | 12 | 0 | 6 | ja / ja |
| `ue_a0_loop_mcs6_ext` | `vectors_ext/loop_mcs6_ext/a0_ue_rxin_i12.txt`, UE | 208 896 | 158 | 6 | 12 | 0 | 6 | ja / ja |
| `ue_dl_mcs0` | `vectors/dl_mcs0/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs1` | `vectors/dl_mcs1/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs2` | `vectors/dl_mcs2/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs3` | `vectors/dl_mcs3/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs4` | `vectors/dl_mcs4/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs5` | `vectors/dl_mcs5/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mcs6` | `vectors/dl_mcs6/r0_rxin_i12.txt`, UE | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |
| `ue_dl_mix` | `vectors/dl_mix/r0_rxin_i12.txt`, UE | 69 632 | 86 | 2 | 4 | 0 | 2 | ja / ja |
| `ue_dlch_mcs0_cfon` | `vectors_ext/dlch_mcs0_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs0_cfop` | `vectors_ext/dlch_mcs0_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs1_cfon` | `vectors_ext/dlch_mcs1_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs1_cfop` | `vectors_ext/dlch_mcs1_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs2_cfon` | `vectors_ext/dlch_mcs2_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs2_cfop` | `vectors_ext/dlch_mcs2_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs3_cfon` | `vectors_ext/dlch_mcs3_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs3_cfop` | `vectors_ext/dlch_mcs3_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs4_cfon` | `vectors_ext/dlch_mcs4_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs4_cfop` | `vectors_ext/dlch_mcs4_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs5_cfon` | `vectors_ext/dlch_mcs5_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs5_cfop` | `vectors_ext/dlch_mcs5_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs6_cfon` | `vectors_ext/dlch_mcs6_cfon/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mcs6_cfop` | `vectors_ext/dlch_mcs6_cfop/r0_rxin_i12.txt`, UE | 274 176 | 194 | 8 | 16 | 0 | 8 | ja / ja |
| `ue_dlch_mix` | `vectors_ext/dlch_mix/r0_rxin_i12.txt`, UE | 69 632 | 86 | 2 | 4 | 0 | 2 | ja / ja |
| `wrap_bs` | `vectors/loop_mcs0` BS, Index ab 2^32 − 38 580 (RA-Fenster über den Umlauf) | 208 896 | 92 | 1 | 2 | 0 | 1 | ja / ja |
| `wrap_pi` | `synctest` Läufe 1000…1029, Index ab 2^32 − 700, +π-Injektion | 49 455 | 1 168 | 60 | 834 | 49 | 11 | ja / ja |
| `wrap_st` | `synctest` Läufe 600…661, Index ab 2^32 − 500 | 66 827 | 615 | 62 | 160 | 0 | 62 | ja / ja |
| `wrap_ue` | `vectors/dl_mcs0` UE, Index ab 2^32 − 1000 | 8 704 | 68 | 1 | 2 | 0 | 1 | ja / ja |

Model-Stand (SHA-256):

```
0af7f01ee5eb0cf5c14b6fb167917bd4a05b6a4bd99924ceafd66f8310776a60  model/hnap_fxp/sync.py
72b432b3671702198c4f61d49a9e7ba9d9808d9d6e39fcad668cd5261e6d7598  model/hnap_fxp/rx_frontend.py
1e95d9168bea7d5d8e301e2ab43bdbb0ee4d329236ce8b05bee202a3fb06604e  model/hnap_fxp/rx_top.py
a0e15b71b00181966f21a77cbdbf4e9d06924eb2b0ba6bc3b5390670630c3025  model/hnap_fxp/cordic.py
5288b68d2eca0a0e16f7e73c35d517c16579c56b99f8f7d0c36e63e2f3d849bc  model/hnap_fxp/nco.py
40c8ef7d08c6253ec539cc5b2e67876c5ee8049714c59f8e6b7106b87f48f636  model/hnap_fxp/fft64.py
b6211573265473d120c042fc3965f2d54107ca09f6745a30893a5e6f70fe72c5  model/hnap_fxp/ringbuf.py
39d21380f7d4b054b4d196e746246e3ad09a3885c6d6ccf08eb544f459d51896  model/hnap_fxp/chest.py
a1bca55526552e1df140b7ca190a606605699258cb0d93f6103031801d3871ef  model/hnap_fxp/eq_track.py
df553adc07d6f08eed87eb048b8d9307f572da67bfd5676406b82676ca63ccf8  model/hnap_fxp/rx_backend.py
5f926499f1350154055e8d4a37f8500b0ea7893d786ba100043bde05b9d5e637  rtl/hnap_sync.v
```

- UE-Sätze: Ablauf `rx_top.UeRx` unverändert (Suche ab Index 63, Re-Sync nach (sf 0, sym 47) mit Timer 68, CFO-Filter ab dem zweiten Sync); BS-Sätze: `rx_top.BsRx` (Suche nur in sf 0, sym 48…63). Die Steuerbefehle der Testbench werden aus dem beobachteten Model-Ablauf abgeleitet (`docs/abweichungen/ap24.md` S3).
- `synctest`/Stille/`ctl`/`stress`: Klasse `Search` in `ap24_gen.py`; für alle 1054 `synctest`-Läufe bei Index 0 prüft der Generator, dass ihre Ereignisfolge gleich der von `rx_top.SyncRun` ist.
- Abdeckung (K12): Blockexponent 0…14, `round(tau')` -16…16, höchste Versuchsnummer 16, 2 156 Ereignisse nach dem Umlauf des 32-bit-Index, 32 Schwellen-Sätze (Vorgabe, 0, 1, 2^21 − 1 u. a.), 238 Akquisitionen mit CFO-Filter, 3 verworfene Auswertungen (start/stop/Reset mitten in der Rechnung), 116 abgelaufene Grenzen.

## 4. Strobe-Vertrag (K7) und Sonderregel ±π (K8)

Jeder Satz läuft zweimal im Echtzeitbetrieb (frei laufender Abtasttakt aus `hnap_tb_strobe`, Ring wird je Abtasttakt beschrieben, `hnap_sync` rechnet retrospektiv): 128 Takte fest (1 318 551 373 Takte gesamt) und 390/391 im Wechsel (4 022 565 618 Takte). Die Ausgabedateien beider Raster sind in allen 99 Sätzen bytegleich zueinander und zur Erwartung.

Sonderregel: in 5 Sätzen ersetzt die Testbench das Ergebnis des tau-CORDIC-Laufs jeder S0b-Auswertung durch die Phase −2^17, das Model ebenso. Zweig „Im ≥ 0 → +16“: 292 Fälle, Zweig „Im < 0 → −16“: 268 Fälle, alle Folgeauswertungen gleich. Ohne Injektion kommt der Fall 17-mal natürlich vor.

## 5. Takte und Budget (K6)

Dauer = Takte vom Beginn der Auswertung (Auftrag an den Lader) bis zum Ereignis, Lader/FFT/CORDIC exklusiv. Rückstand = Abtastwerte, die beim Ereignis schon hinter dem Auswertungsindex geschrieben waren.

| Auswertung | Dauer min…max [Takte] | größter Rückstand 128 / 390 [Abtastwerte] | Abtastwert n geschrieben → Ereignis, max. 128 / 390 [Takte] |
|---|---|---|---|
| SEEK / Detektion | 1095…1165 | 9 / 2 | 1166 / 1166 |
| S0a | 1096…1103 | 16 / 4 | 2142 / 1880 |
| S0b (inkl. CFO-Rohfenster, 3 CORDIC) | 2098…2166 | 16 / 5 | 2167 / 2167 |
| S1 | 1281…1323 | 11 / 4 | 1446 / 1708 |

- Akquisition s → gemeldet: größter Rückstand 11 / 4 Abtastwerte (Grenze 67: erstes Symbol endet bei s + 68), höchstens 1441 / 1703 Takte nach dem Schreiben von Abtastwert s.
- Rückgriff in den Ring: jedes Fenster wurde mit `res_ok = 1` geladen (Summe `JOB_NOT_OK` = 0, `WIN_ERR` = 0). Der Ring hält 192 Abtastwerte Reserve (CFO-Rohfenster 188).
- Verbrauch je Auswertung für den Arbiter in AP-27: SEEK 1 FFT-Fenster (937 Takte) + 1 CORDIC; S0a 1 FFT-Fenster; S0b 1 FFT-Fenster + 1 Rohfenster (454 Takte) + 3 CORDIC; S1 1 FFT-Fenster + 1 CORDIC. Abstand der Auswertungen: SEEK 64, S0a 1 nach der Detektion, S0b 32, S1 52…84 bzw. 32 Abtastwerte.

## 6. Negativproben (K9) und Mutationstest (K10)

| Probe | Ergebnis |
|---|---|
| `neg_dateien` | PASS - |
| `kontrolle_unveraendert` | PASS rc=1(soll:1) |
| `neg_erwartung_1_lsb` | PASS rc=0(soll:0) |
| `neg_stimulus_1_lsb_im_s1_fenster` | PASS rc=0(soll:0) |
| `kontrolle_stille_unveraendert` | PASS rc=1(soll:1) |
| `neg_schwelle_thr_det_0` | PASS rc=0(soll:0) |
| `neg_schwelle_thr_det_max` | PASS rc=0(soll:0) |
| `neg_pi_injektion_ohne_model` | PASS rc=0(soll:0) |
| `neg_budget_lader_40000_takte_angehalten` | PASS rc=134(soll:!=0),JOB_NOT_OK=3 |

Mutationstest (`ap24_mut.py`): 28 Mutationen an Kopien von `hnap_sync.v`, je Mutation Neuübersetzung und Kurzsätze (128 Takte). Erkannt: 28; unverändertes RTL: BESTANDEN.

| Mutation | Ergebnis | erkannt von |
|---|---|---|
| `original` | BESTANDEN | - |
| `tau_pi_regel_fehlt` | ERKANNT | m_pi |
| `tau_pi_vorzeichen` | ERKANNT | m_pi |
| `tau_abschneiden` | ERKANNT | m_st, m_v3, m_lv, m_wr, ctl, stress1 |
| `s1_phasengrenze` | ERKANNT | m_pi, stress1 |
| `seek_raster_63` | ERKANNT | m_v3, m_pi, m_bs, ctl, silence0, silence, stress1, ue_dl_mix |
| `reset_danach_64` | ERKANNT | m_v3, m_pi, ctl, stress1 |
| `versuche_15` | ERKANNT | m_v3, m_pi, ctl, stress1 |
| `s0b_abstand_33` | ERKANNT | m_st, m_v3, m_pi, m_lv, m_wr, m_bs, ctl, stress1, ue_dl_mix |
| `filter_koeffizient` | ERKANNT | stress1 |
| `cfo_quadrierstufen_5` | ERKANNT | m_st, m_pi, m_lv, ctl, stress1 |
| `cfo_feinphase_rundung` | ERKANNT | m_st, m_pi, m_lv, stress1 |
| `cfo_gewicht_index` | ERKANNT | m_st, m_pi, m_lv, ctl, stress1 |
| `rohfenster_n_minus_3` | ERKANNT | m_st, m_pi, m_lv, ctl, stress1 |
| `mix_from_n` | ERKANNT | m_st, m_pi, m_lv, ctl, stress1 |
| `mantisse_metrik_24` | ERKANNT | m_st, m_v3, m_pi, m_lv, m_wr, m_bs, ctl, silence, stress1, ue_dl_mix |
| `mantisse_cfo_23` | ERKANNT | m_st, m_pi, m_lv, ctl, stress1 |
| `ausrichtung_vertauscht` | ERKANNT | m_st, m_v3, m_lv, m_wr, ctl, stress1 |
| `metrik_vorzeichen_im` | ERKANNT | m_st, m_v3, m_pi, m_lv, m_wr, m_bs, ctl, silence, stress1, ue_dl_mix |
| `schwelle_k_15` | ERKANNT | m_pi, ctl, stress1, ue_dl_mix |
| `s1_mit_fensterenergie` | ERKANNT | m_pi, stress1 |
| `schwellen_vertauscht` | ERKANNT | m_pi, stress1, ue_dl_mix |
| `grenze_eins_frueher` | ERKANNT | m_bs, stress1 |
| `grenze_ignoriert` | ERKANNT | m_bs, stress1 |
| `abbruch_ignoriert` | ERKANNT | ctl |
| `ring_null_waechter_fehlt` | ERKANNT | m_wr(rc=-6), stress1(rc=-6) |
| `cfo_ausgang_ungefiltert` | ERKANNT | stress1, ue_dl_mix |
| `rssi_aus_s1_fenster` | ERKANNT | m_st, m_v3, m_pi, m_lv, m_wr, m_bs, ctl, stress1, ue_dl_mix |
| `leseport_ohne_umschaltung` | ERKANNT | m_st, m_v3, m_pi, m_lv, m_wr, m_bs, ctl, stress1, ue_dl_mix |

## 7. Schnittstelle

Portliste und Steuerbefehle: Kopf von `rtl/hnap_sync.v` und `docs/abweichungen/ap24.md` S2/S3. Kurzform:

```
start/start_n, lim_en/lim_n, cfo_filt_en/cfo_prev (mit start), stop; thr_det/thr_sync u21.16
rb_t_wr; Lader-Client ld_job_* / ld_done, ld_res_*, ld_raw_valid, ld_out_*; FFT fft_out_*, fft_done
CORDIC-Client cor_in_* / cor_out_* (Vektormodus, Kennung COR_TAG)
acq, acq_n, cfo, cfo_coarse, rssi_e[37:0], acq_theta, acq_exp; x_rd_addr -> x_rd_re/x_rd_im (S1-Fenster)
state, tries, active, busy, win_err; Ereignisport ev_*
```

## 8. Synthese (informativ, kein Abnahmekriterium)

`make -C tb/ap24 synth` (Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns; Schätzung nach Synthese, nicht platziert):

```
[hnap_sync]
WNS_NS=2.717
LUT=2495
LUTRAM=160
FF=1668
DSP=2
RAMB=0
CARRY4=216
```

Aus `report_utilization`: Slice-LUT 2258 (Logik 2130, Speicher 128), Register 1668. `LUT` oben zählt LUT-Zellen (eine LUT6_2-Stelle trägt zwei), `LUTRAM` die RAM-Zellen des Fensterpuffers 64 × 48 bit.

## 9. OFFEN

1. Arbiter für Lader/FFT und CORDIC (AP-27): die Testbench hat sie exklusiv. Mit dem geteilten Lader wächst der Rückstand der Sync-Auswertungen; zulässig bis 188 Abtastwerte (CFO-Rohfenster) und Akquisition vor s + 68. Der Arbiter muss Lader und FFT von der Annahme bis `fft_done` (bzw. `done` bei `ld_job_fft = 0`) für `hnap_sync` reservieren. Nachweis im Verbund erst in AP-27.
2. Steuerbefehle (`start` nach (sf 0, sym 47) bzw. bei (sf 0, sym 48), `lim_n`, `cfo_prev`) erzeugt AP-27 aus Zeitbasis und Kontext; hier stammen sie aus dem Model-Ablauf. `cfo_prev` muss beim Re-Sync-`start` das Frequenzwort des Kontexts nach sym 47 sein (Entzerrer fertig).
3. `COMPAT.nco_extra_step` und die Kontext-Initialisierung aus `acq_theta`/`cfo`/`cfo_coarse` liegen in AP-27 (`rx_frontend.acquire`); hier nicht geprüft.
4. Register `SYNC_THR` (quadriert u16.6) passt nicht zu den linearen Eingängen `thr_det`/`thr_sync` (ARCH §17 W3); Neufestlegung in AP-40. Die Eingänge u21.16 reichen bis 31,99998; bei Annahme gemessen |Q|/E0 = 62…170 (Negativprobe deshalb mit `thr_det`, nicht `thr_sync`).
5. Synthese ist nur out-of-context geschätzt; Timing im Verbund (AP-41) offen.
