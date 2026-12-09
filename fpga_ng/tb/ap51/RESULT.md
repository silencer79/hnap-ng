# AP-51 – hnapctl: ADI-Kernregister nach tetra_hal_trx_kerne, adi-dump, Gesundheitsgatter, rf mit Rücklesen, fpga0-/ID-Gatter, SLVERR-Schutz – Abnahmeprotokoll

Stand nach der Nachschärfung vom 2026-11-25 (Abschnitt 8; davor Nacharbeit zur unabhängigen Abnahme, Abschnitt 7).
Abnahmelauf `make -C tb/ap51 all` am 2026-11-25 07:10:35 mit dem Endstand (Dauer 42,3 s): **Exit 0**,
`HNAP_TB_RESULT ap51 PASS checks=73 failed=0 secs=42` (Mitschrift `scratch/nachschaerfung_ap51/make_all.log`). Alle Zahlen in Abschnitt 2 stammen aus diesem Lauf (`run_ap51.py`;
Protokoll `tb/ap51/build/protokoll.md`, Messwerte `tb/ap51/build/summary.json`), K11 aus dem AP-50-Neulauf auf der
Overlay-Kopie `scratch/ap51` (Abschnitt 3; die vier Quelldateien sind seither unverändert). Dieses Protokoll ist von
Hand aus diesen Läufen geschrieben; spätere Läufe überschreiben nur `build/`.

**Gesamtergebnis: alle Abnahmekriterien K1–K12 erfüllt.** Die fünf Mängel der Abnahme sind behoben (Abschnitt 7), die
zwei Prüflücken der zweiten Abnahmerunde (überlebende Mutanten N2 und N13) geschlossen (Abschnitt 8).

Festlegungen und Abweichungen: `docs/abweichungen/ap51.md` (Nacharbeit dort §9, Nachschärfung §10). Geändert:
`sw/tools/hnap_tools.c`, `sw/tools/hnap_tools.h`, `sw/tools/hnapctl.c`, `sw/pl_io_uio.c` (nur Zeile 58); in der
Nachschärfung keine dieser Dateien. Prüfdateien: `tb/ap51/{Makefile, run_ap51.py, t_adi.c, t_gesund.c, stub_pl_io.c,
stub_pl_io.h, wrap_adi.c, RESULT.md}`.

## 1. Läufe

| Lauf | Beginn | Dauer | Ergebnis |
|---|---|---|---|
| `make -C tb/ap51 all` (Nachschärfung, Endstand, Mitschrift `scratch/nachschaerfung_ap51/make_all.log`; maßgeblich für Abschnitt 2) | 2026-11-25 07:10:35 | 42,3 s | Exit 0, `HNAP_TB_RESULT ap51 PASS checks=73 failed=0 secs=42`; die 66 Prüfungen des Vorstands mit gleichen Namen alle erfüllt, neu 2 in T5 und 5 Mutanten in T7 (Abschnitt 8) |
| `make -C tb/ap51 all` (Nachschärfung, erster Lauf; danach nur ein Kommentar in `run_ap51.py` berichtigt, Mitschrift `scratch/nachschaerfung_ap51/make_all_lauf1.log`) | 2026-11-25 07:02:44 | 297,9 s (Lastmittel 3–7 durch die parallel nachgeschärften Pakete) | Exit 0, `HNAP_TB_RESULT ap51 PASS checks=73 failed=0 secs=297` |
| Nachprobe der Abnahme-Mutanten N0, N2, N13 mit dem Ablauf der Abnahme (`scratch/nachschaerfung_ap51/abnahme_n_nachprobe.py`, liest `scratch/abnahme_ap51/runde2/mutanten2.py` nur; Baumkopie je Mutant wie im Gesamtlauf) | 2026-11-25 07:07:55 | je 46 s (3 gleichzeitig) | `NACHPROBE_N PASS mutanten=3`: N0 (Leermutant) `PASS checks=73 failed=0`, nicht erkannt (richtig); N2 `FAIL checks=73 failed=3`, N13 `FAIL checks=73 failed=2`, beide erkannt (`scratch/nachschaerfung_ap51/abnahme_n_nachprobe.out`, `abnahme_n/ergebnis.json`) |
| `make -C tb/ap51 all` (Stand der Nacharbeit, Protokoll `scratch/ap51/tb_ap51_abnahme.log`) | 2026-11-25 04:07:24 | 179,6 s (Last der parallel arbeitenden Pakete, Lastmittel 6; dieselbe Prüfung aus der Baumkopie: 25 s) | Exit 0, `HNAP_TB_RESULT ap51 PASS checks=66 failed=0 secs=179` |
| `scratch/korrektur/ap50_lauf.sh scratch/ap51` (K11, gestartet über `scratch/ap51/ap50_neulauf.sh`; Protokoll `scratch/ap51/ap50.log`, `ap50_lauf.out`) | 2026-11-25 03:51:48 | 908,9 s (AP-50 selbst laut `summary.json`: 909 s, 8 Jobs) | make Exit 2 (erwartet, K2b), Bewertung PASS, Skript Exit 0, Ende 04:06:59 |
| Baumkopie wie im Gesamtlauf (`scratch/ap51/kopienprobe/tree`) | 2026-11-25 04:10:29 | 25 s | Exit 0, `HNAP_TB_RESULT ap51 PASS checks=66 failed=0 secs=25` (`scratch/ap51/kopienprobe.sh`, Protokoll `scratch/ap51/kopienprobe/make.log`) |
| Nachprobe der Abnahme-Mutanten A0–A17 (`scratch/ap51/abnahme_nachprobe.py`) | 2026-11-25 04:10:58 | 280 s (2 Mutanten gleichzeitig) | `NACHPROBE PASS mutanten=18`: A1–A17 erkannt, Leermutant A0 nicht erkannt (`scratch/ap51/abnahme_nachprobe.out`, `abnahme_nachprobe/ergebnis.json`) |

Die vier Quelldateien sind seit dem Start des AP-50-Laufs unverändert: `sha256sum -c
scratch/ap51/quellen_beim_lauf.sha256` in F und in `scratch/ap51/tree` je viermal OK (`hnap_tools.c` 46ff1e0b…,
`hnap_tools.h` 61b2db54…, `hnapctl.c` 44d7c338…, `pl_io_uio.c` 068c18c1…). Ein erster Start des AP-50-Laufs kurz
vor 03:51 wurde nach etwa einer Minute (im Bau des Modells) abgebrochen und abgekoppelt neu gestartet, weil er an der
Frist des aufrufenden Werkzeugs hing; overlay.sh hat die Kopie danach neu aufgebaut, bewertet ist nur der Lauf ab
2026-11-25 03:51:48.

## 2. Abnahmekriterien

| Kriterium | Prüfung (Gruppe) | Messwert | Ergebnis |
|---|---|---|---|
| K1 (T1) | Registermodell (Rücklesen = zuletzt geschrieben, Rücksetzwert 0, jeder Zugriff aufgezeichnet); `hnap_adi_setup(dac_sync = 0)`; Sollfolge liest `t_adi` selbst aus `TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979` | 13 Tabellenzeilen, 11 mit Schreibwert: `0x0040←0x3, 0x0044←0x0, 0x0400←0x51, 0x0440←0x51, 0x0480←0x51, 0x04C0←0x51, 0x4040←0x3, 0x4048←0x0, 0x404C←0x3, 0x4418←0x2, 0x4458←0x2` (C-Lesung = unabhängige Python-Lesung). Genau 22 Zugriffe: W1…W11 in der Sollfolge, danach R1…R11 auf dieselben Adressen in derselben Folge; Rückgabe 0; 0 Zugriffe außerhalb; `msg` leer. Zusätzlich: `HNAP_ADI_BASE` = `0x79020000`, `HNAP_ADI_SIZE` = `0x10000` wie 07:1955; `hnap_adi_dump` macht genau 16 Lesezugriffe (Liste aus Aufgabe 6), 0 Schreibzugriffe, 16 Zeilen `0x%04x = 0x%08x` | **erfüllt** |
| K2 (T2) | je Position k = 1…11 falscher Rücklesewert (gespeichert ⊕ `0x5A000000`); alle 55 Paare | jedes k: Rückgabe 1, alle 11 Schreibzugriffe in Sollfolge, genau eine Zeile `0x7902xxxx soll … ist …` mit Adresse von k (z. B. k = 1: `0x79020040 soll 0x00000003 ist 0x5a000003`, k = 11: `0x79024458 soll 0x00000002 ist 0x5a000002`); 55 Paare: jedes Rückgabe 2 mit beiden Zeilen, 0 abweichend. Am Programm selbst: siehe K5, Zeile „Rücklese-Abweichung“ | **erfüllt** |
| K3 (T3) | DAC-Sync `0x4044` | ohne `dac_sync`: 0 Schreibzugriffe auf `0x4044` im Gutfall und in 11 Abweichungsfällen; mit `dac_sync` im Gutfall: letzter Schreibzugriff `(0x4044, 0x1)` an Index 22 von 24 Zugriffen, genau einmal; mit `dac_sync` und je einer Abweichung (11 Fälle): Rückgabe 1, 0 Schreibzugriffe auf `0x4044` | **erfüllt** |
| K4 (T4) | `hnap_gesund` an der Stub-pl_io (virtuelle Uhr), Frist 3000, Raster 100, Soll 85899 ± 9; Runde = ein Lesen von `STAT_LCLK_HZ` | (a) Rückgabe 0, 1 Runde, 0× `pl_sleep_us`; (b) `0x005C` = 0x4 dauerhaft: Rückgabe 4, 31 Runden bei t = 0, 100, …, 3000 ms, 30× `pl_sleep_us`, Ende 3000 ms, `msg` nennt `ADI 0x005C = 0x00000004`; (c) gültig ab 1250 ms: Rückgabe 0 in Runde 14 bei 1300 ms; (d) 85890 und 85908 → 0 nach 1 Runde, 85889 und 85909 → 1 nach 31 Runden; (e) `STAT_STROBE` 0x0504 → 1; (f) `STATUS` 0x20 → 2; (g) `0x405C` = 0 → 8; (h) ID 0x54455432 → 1. In allen Fällen liegt Runde k bei k·100 ms und `pl_sleep_us`-Aufrufe = Runden − 1 | **erfüllt** |
| K5 (T5) | natives `hnapctl` (wie `sw/Makefile:64`), `HNAP_MEM` = dünn besetzte 2-GiB-Datei (`truncate -s 2G`), `HNAP_WURZEL` mit `fpga0/state` = `operating`; ID 0x484E4150, `STAT_LCLK_HZ` 85899, `STAT_STROBE` 0x0404, `STATUS` 0x21 bei 0x43C00000 + Offset aus `sw/hnap_regs.h`; ADI `0x005C` = 0x5, `0x405C` = 0x1 bei 0x79020000 + Offset | `rd ID` → `0x484e4150`, Exit 0. `adi-setup` → Exit 0, die 11 Sollwerte stehen in der Datei, geändert sind genau die 9 Worte mit Sollwert ≠ 0, HNAP-Fenster unverändert; `adi-setup --dac-sync` → Exit 0, `0x4044` = 1. `adi-dump` → Exit 0, 16 Zeilen, genau die 16 Adressen, Werte = Datei, Datei unverändert. `gesund 85899 9 300 100` → Exit 0 (0,001 s); mit `0x005C` = 0x4 → Exit 1 (0,301 s, 4 Runden). `rf on` bei CTRL 0x0A → Exit 0, CTRL 0x0B; `rf off` → Exit 0, CTRL 0x0A. CTRL = 0x100: `rd 0x1000` → Exit 3, mit `--force` → Exit 0 (auch `--force` vor `-d`); `rd 0x1ffc` → 3; `wr 0x1000 5` → 3 ohne Wirkung; `rd 0x4000` → 0. CTRL = 0x200: `rd 0x4000` → 3, `rd 0x5ffc` → 3, `rd 0x1000` → 0. CTRL = 0x300: `0x0ffc`, `0x2000`, `0x3ffc`, `0x6000`, `0x10` → 0. state `unknown`: `rd ID` → 3, `adi-setup` → 3, `wr CTRL 1` → 3, Inhaltsprüfsumme der ganzen Datei vorher = nachher; state fehlt → 3; `operating` ohne Zeilenende → 0; `operating\n\n` → 3. ID = 0: `adi-setup`, `adi-setup --dac-sync`, `adi-dump`, `gesund` → je 3, ADI-Fenster und Datei unverändert. **`HNAP_MEM` nicht vorhanden, beide Wege:** mit `-d mem` scheitert schon `pl_open` (`adi-setup` → 1, `rd ID` → 1, Meldung `pl_open: No such file or directory`); mit `-d <Registerdatei>` (UIO-Weg) besteht `pl_open` und das ID-Gatter, und erst `hnap_adi_open` scheitert: `adi-setup`, `adi-setup --dac-sync`, `adi-dump`, `gesund`, `gesund 85899 9 300 100` → je Exit 1, Meldung `hnapctl: ADI-Kerne abbilden: No such file or directory`, stdout leer, Registerdatei unverändert; Gegenproben: dieselbe Datei mit ID 0 → 3, mit vorhandenem `HNAP_MEM` → 0 und 11 Sollwerte. Aufruffehler (18 Fälle, auch bei state `unknown`) → je 2 ohne Dateiänderung; Usage nennt `adi-dump, adi-setup, check-clk, fec, gesund, rd, rf, status, wr`. Weitere Fälle der Nacharbeit (Rücklese-Abweichung im Programm, Vorgaben von `gesund`, `--force` bei state ≠ `operating`, Wert von `wr`): Abschnitt 7. Fälle der Nachschärfung (state leer, nur `\n`, nicht lesbar → je 3; `O_RDWR|O_SYNC` und Abbildungen am Systemaufruf über strace): Abschnitt 8 | **erfüllt** |
| K6 (T6) | `hnapctl` mit der Stub-pl_io gebunden, `STUB_CTRL_IGNORIEREN=1` | `rf on` → Exit 1 („CTRL liest 0x00000000 zurueck, rf_enable nicht 1“); Gegenprobe ohne Ignorieren: `rf on` → 0, `rf off` → 0 | **erfüllt** |
| K7 (T7) | Mutanten an Kopien unter `tb/ap51/build/mut/<id>/`, ersetzte Textstelle genau einmal, Mutant übersetzt, alle Gruppen T1–T6 neu; erkannt = mindestens eine Prüfung scheitert **und** die zuständige Gruppe ist darunter | M1–M11 (Plan) alle erkannt, dazu M12–M19 (Nacharbeit) und M20–M24 (Nachschärfung) alle erkannt, 24/24; Tabelle in Abschnitt 2.1 | **erfüllt** |
| K8 (T8) | Übersetzen | nativ wie `sw/Makefile:64` (`gcc -std=gnu11 -O2 -Wall -I sw -I sw/tools`, hnapctl.c + hnap_tools.c + pl_io_uio.c): Exit 0, Ausgabe leer. ARM mit den Schaltern aus `tb/ap50/run_ap50.py:93-95` (`arm-linux-gnueabihf-gcc` aus Vitis 2022.2, `-std=gnu11 -O2 -fcommon -mcpu=cortex-a9 -mfpu=neon -mfloat-abi=hard -DMAC_ENABLE_TAP_DEV` + Include-Pfade): hnap_tools.c, hnapctl.c, iqcap.c, iqplay.c, pl_io_uio.c je Exit 0 ohne Ausgabe; gebunden wie `:111-113`: hnapctl, iqcap, iqplay je Exit 0, `file`: „ELF 32-bit LSB pie executable, ARM, EABI5“. Prüfprogramme `t_adi`, `t_gesund`, `hnapctl_stub`, `hnapctl_wrap` mit `-Wall -Wextra -Werror`: je Exit 0, Ausgabe leer. `gcc -std=gnu11 -Wall -Wextra -Werror -fsyntax-only` mit den Include-Pfaden aus `sw/Makefile:34-36` für hnap_tools.c, hnapctl.c, pl_io_uio.c: je Exit 0 ohne Meldung | **erfüllt** |
| K9 (T9) | Rümpfe gegen `scratch/korrektur/basis/tree/sw/tools/hnap_tools.c` (Kopfzeile bis `}` in Spalte 0) | `hnap_check_clk` (13 Zeilen), `hnap_iqcap` (28), `hnap_iqplay` (35), `hnap_fec_job` (25), `hnap_status` (13), `hnap_reg_lookup` (8), `hnap_reg_name` (5): alle bytegleich. Gegenprobe: an der Quelle von Mutant M7 weicht genau `hnap_check_clk` ab | **erfüllt** |
| K10 (T10) | `rtl/` gegen `scratch/abnahme_konsol/sha_quellen_nach.txt` | 115 Dateien im Bezug, 115 im Baum, 0 abweichend. Gegenprobe an einer rtl-Kopie (`hnap_core.v` + Zeilenende, neue Datei): genau diese zwei erkannt | **erfüllt** |
| K11 | AP-50 auf der Overlay-Kopie (Basis + AP-51), `scratch/ap51/ap50_bewertung.txt` | `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json`; genau 49 Prüfungen, nur K2b nicht erfüllt, Wert gleich `basis/ap50_k2b.json` (= RESULT.md:149); `K13 PASS werkzeuge_gegen_modell` (check-clk `0 ID 0x484e4150, STAT_LCLK_HZ 209715 (Soll 209715 +- 30), STAT_STROBE adc 4 dac 4 phase 2`, iqcap 2048/0 Abweichungen, FEC-Job gleich R4); `K12 PASS ps_software_arm_uebersetzt_und_gelinkt` (22 Quellen, 0 Fehler); `K12 PASS ps_software_baut_nativ_patch_statisch` (je rc 0, 0 eigene Warnungen). Lauf mit dem Stand nach der Nacharbeit | **erfüllt** |
| K12 | `make -C tb/ap51 all` | Exit 0, `HNAP_TB_RESULT ap51 PASS checks=73 failed=0` (Nachschärfung; vorher 66) | **erfüllt** |

### 2.1 Mutanten (K7)

| Mutant | Änderung (Datei) | zuständig | gescheiterte Gruppen | gescheiterte Prüfungen (Auszug) |
|---|---|---|---|---|
| M1 | `{ 0x0400, 0x00000051u }` → `0x00000251u` (hnap_tools.c) | T1 | T1, T2, T3, T5 | t1_22_zugriffe…, t2_je_position…, t3_dac_sync_gutfall…, t5_adi_setup_exit0…, t5_adi_setup_ruecklese_abweichung… |
| M2 | Eintrag `{ 0x0040, 0x3 }` (ADC-RSTN) entfernt | T1 | T1, T2, T3, T5 | t1_22_zugriffe…, t5_adi_setup_exit0… |
| M3 | DAC-Block vor dem ADC-Block | T1 | T1, T2, T3 | t1_22_zugriffe…, t2_je_position… |
| M4 | Rücklesevergleich `if (0)` | T2 | T2, T3, T5 | t2_je_position…, t2_zwei_falsche…, t3_dac_sync_mit_abweichung…, t5_adi_setup_ruecklese_abweichung… |
| M5 | `gesund` ohne ADC-Status (Maskenbit 4 entfernt) | T4 | T4, T5 | t4b…, t4c…, t5_gesund_gut_exit0_adc_status_0x4_exit1, t5_gesund_ohne_argumente… |
| M6 | `gesund` ohne Frist (`return m` nach der 1. Runde) | T4 | T4, T5 | t4b…, t4c…, t4d…, t4e…, t4f…, t4g…, t4h…, t5_gesund_ohne_argumente… |
| M7 | Toleranz ausschließend in `hnap_check_clk` (`<=`/`>=`) | T4 | T4, T5 | t4d_toleranz…, t5_gesund_ohne_argumente… |
| M8 | SYMTAB-Schutz `if (0)` | T5 | T5 | t5_ctrl_0x100_rd_0x1000_exit3_mit_force_exit0, t5_symtab_schutz… |
| M9 | `rf` ohne Rücklesevergleich (hnapctl.c) | T6 | T6 | t6_stub_ignoriert_ctrl_rf_on_exit1 |
| M10 | verschränkt: Lesen direkt nach jedem Schreiben | T1 | T1, T2, T3 | t1_22_zugriffe…, t2_je_position…, t3_dac_sync_gutfall… |
| M11 | fpga0-Gatter `if (0)` (hnapctl.c) | T5 | T5 | t5_state_unknown…, t5_state_fehlt…, t5_state_leer_nur_nl_unlesbar…, t5_strace_open_o_rdwr_o_sync…, t5_force_umgeht_fpga0_gatter_nicht… |
| M12 | adi-setup mit Rücklese-Abweichung → `rc = 0` (hnapctl.c; wie Abnahme A11) | T5 | T5 | t5_adi_setup_ruecklese_abweichung_je_position_exit1_msg_alle_geschrieben |
| M13 | `hnap_adi_open` gescheitert → `rc = 0` (hnapctl.c; wie A17) | T5 | T5 | t5_hnap_mem_fehlt_d_uio_adi_open_scheitert_adi_setup_dump_gesund_exit1 |
| M14 | Vorgabe `gesund` Frist 3000 → 300 (wie A10) | T5 | T5 | t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100 |
| M15 | Vorgabe `gesund` Toleranz 9 → 90 (wie A15) | T5 | T5 | t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100 |
| M16 | `--force` umgeht auch das fpga0-Gatter (wie A12) | T5 | T5 | t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert, t5_force_umgeht_fpga0_gatter_nicht_exit3_datei_unveraendert |
| M17 | Wert von `wr` mit `strtoul` ohne Prüfung (Stand der Basis) | T5 | T5 | t5_wr_wert_ungueltig_exit2…, t5_aufruffehler_exit2… |
| M18 | Vorgabe `gesund` Raster 100 → 1000 (gleiche Gesamtfrist) | T5 | T5 | t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100 |
| M19 | Vorgabe `gesund` Soll 85899 → 85898 | T5 | T5 | t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100 |
| M20 | `hnap_pl_bereit`: leere state-Datei gilt als `operating` (hnap_tools.c; wie Abnahme N2) | T5 | T5 | t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert |
| M21 | `hnap_pl_bereit`: `read` scheitert (nicht lesbare Datei) → gilt als `operating` | T5 | T5 | t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert |
| M22 | `hnap_adi_open` ohne `O_SYNC` (hnap_tools.c; wie Abnahme N13) | T5 | T5 | t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10 |
| M23 | `pl_open("mem")` ohne `O_SYNC` (pl_io_uio.c) | T5 | T5 | t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10 |
| M24 | `pl_open` (UIO-Weg) ohne `O_SYNC` (pl_io_uio.c; Basisstand, Aufgabe 10 „sonst keine Änderung“) | T5 | T5 | t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10 |

## 3. AP-50-Neulauf (K11)

Aufruf aus F, genau wie Aufgabe 14 (über `scratch/ap51/ap50_neulauf.sh`, abgekoppelt mit `setsid nohup`):

```
scratch/korrektur/overlay.sh scratch/ap51 sw/tools/hnap_tools.c sw/tools/hnap_tools.h sw/tools/hnapctl.c sw/pl_io_uio.c
scratch/korrektur/ap50_lauf.sh scratch/ap51
```

| Größe | Wert |
|---|---|
| Overlay | `OVERLAY OK ziel=…/scratch/ap51 quelle=…/fpga pfade=4` (1,86 s); `diff -rq --exclude=build basis/tree scratch/ap51/tree` nach dem Lauf: die vier Dateien und `tb/ap50/RESULT.md`, das der AP-50-Lauf selbst neu schreibt (`ap50_report.py`, Kopfzeile „Lauf … vom 2026-11-25 04:06, Laufzeit 909 s“) |
| Sperre | `flock scratch/korrektur/schwer.lock`, `AP50_JOBS=8`, `AP50_BUILD_JOBS=8`, `GIT_OPTIONAL_LOCKS=0` (in `ap50_lauf.sh`) |
| `scratch/ap51/ap50_make.rc` | 2 (erwartet wegen K2b) |
| `scratch/ap51/ap50_bewertung.txt` | `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json` |
| `summary.json` (`scratch/ap51/tree/tb/ap50/build/summary.json`) | `sekunden` 909, 49 Einträge, nicht erfüllt nur `('K2b', 'mac_statistik_pl_bs_gleich_summary_txt')` |
| K0 | `vektorbestand` und `hnap_baum_vorher_unveraendert` PASS (Kopie `scratch/ap51/HNAP4PlutoSDR`) |
| K12 | `lint_tb_ap50`, `ps_software_baut_nativ_patch_statisch`, `ps_software_arm_uebersetzt_und_gelinkt` (`hnap_pl_arm` 72490ac6), `kopfdateien_aktuell`, `hnap_up_sh_und_dt_fragment_syntax`, `radio_rechnungen_gleich_referenzformeln`, `kosimulation_gebaut` PASS |
| K13 | `werkzeuge_gegen_modell` PASS: `hnap_check_clk`, `hnap_iqcap` und `hnap_fec_job` aus dem geänderten `hnap_tools.c` gegen das Verilator-Modell |
| K11 (AP-50) | Mutanten M1–M9 gebaut und erkannt, vier Gegenproben PASS |
| Kosimulationsbau | `cc.log` aller 14 Varianten (`c_pp`, `c_pp_static`, `c_pp_patched`, `c_pr`, `c_rp`, `c_mut_M1…M9`) je 0 Byte, also keine Meldung zu `hnap_tools.c` |

Der Lauf fand im Hauptbaum nicht statt; native Bauten von `sw/` gab es nur in `scratch/ap51/tree`.

## 4. Weitere Belege

- Quelltreue der Overlay-Kopie: `sha256sum -c scratch/ap51/quellen_beim_lauf.sha256` (geschrieben beim Start des
  Laufs) in F und in `scratch/ap51/tree` je viermal OK, also lief AP-50 genau mit dem Stand, den `tb/ap51` prüft.
- Lauf aus einer Baumkopie (wie im Gesamtlauf): `scratch/ap51/kopienprobe/tree` (nur `sw/`, `rtl/`, `tb/ap51/`,
  `ref/prefix/include`) → `HNAP_TB_RESULT ap51 PASS checks=66 failed=0`; Basis, Prüfsummenliste und TETRA-Quellen über
  absolute Pfade.
- Die dünn besetzten 2-GiB-Dateien belegen je etwa 12 KiB und werden am Ende jedes Laufs gelöscht; `build/` nach dem
  Lauf etwa 45 MB (24 Mutanten mit je eigenen Bauten).
- `make -C tb/ap51 all` braucht seit der Nachschärfung `strace` (hier `/usr/bin/strace`, Version 6.8); fehlt es,
  scheitert `t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10` (harte Prüfung, keine Ausnahme).

## 5. OFFEN

- Keine offene Prüfung ohne Gerät. Die Dokumentabschnitte (ARCH §8.1, §8.2, §9, §15 R13, §16.1 Nr. 2/21/23; D07 §4.2,
  §9.4, O5, O15; PLAN AP-50/AP-60) zieht die Schlusskonsolidierung nach (`docs/abweichungen/ap51.md` §7).
- T9 vergleicht gegen `scratch/korrektur/basis/tree`, die Vorgaben von `gesund` liest T5 aus der Basiskopie
  `sw/hnap_up.sh:128`; nach dem Entfernen der Basis (Schlussprüfung 11, erst nach der Dokumentkonsolidierung)
  scheitern beide mangels Bezug.
- `check-clk` und `fec` lesen ihre Zahlen weiter ungeprüft (`strtoul`/`atoi`), weil Aufgabe 9 sie unverändert lässt
  (`docs/abweichungen/ap51.md` §5 Nr. 2).

## 6. Nur am Gerät

- Rücklesewerte der echten `axi_ad9361`-Kerne nach Laden #2; TETRA las `0x005C = 0x5` und `0x405C = 0x1`
  (07:1969, 1977), für den HNAP-Bitstrom ist nichts gemessen.
- Ob `0x405C` Bit 0 am HNAP-Bitstrom nach `adi-setup` innerhalb von 3 s 1 wird; das DAC-Gatter ist bei TETRA nicht
  erprobt (`tetra_hal.c:425-431`) und könnte einen falschen Abbruch 10 auslösen.
- Ob die RX-Werte mit `0x51` von null verschieden sind (R1, Messpunkte M1/M2).
- Wirkung des DAC-Sync `0x4044` (D07 O15).
- Verhalten bei SLVERR über `/dev/mem` am Zynq und der nicht abfangbare Fall eines belegten CTX (R11).

## 7. Nacharbeit nach der unabhängigen Abnahme

Die Abnahme meldete fünf Mängel, kein nicht erfülltes Kriterium. Alle fünf sind am Code und an der Quelle
nachgeprüft und berechtigt; Ursache, Behebung und Begründung stehen in `docs/abweichungen/ap51.md` §9. Messwerte
aus dem Abnahmelauf:

| Mangel | Prüfung (K5/T5, neu) | Messwert | Ergebnis |
|---|---|---|---|
| [major] 1a: Fehlerpfad `hnap_adi_open` nie erreicht (A17 unentdeckt) | `t5_hnap_mem_fehlt_d_uio_adi_open_scheitert_adi_setup_dump_gesund_exit1` | UIO-Weg `-d uio.bin`, `HNAP_MEM` fehlt: `adi-setup`, `adi-setup --dac-sync`, `adi-dump`, `gesund`, `gesund 85899 9 300 100` → je rc 1, 0 Zeilen auf stdout, „hnapctl: ADI-Kerne abbilden: No such file or directory“, Registerdatei unverändert; Gegenproben ID 0 → 3, mit `HNAP_MEM` → 0 und 11 Sollwerte. Mutant M13 (= A17) erkannt | **behoben** |
| [major] 1b: Exit 1 bei Rücklese-Abweichung im Programm ungeprüft (A11 unentdeckt) | `t5_adi_setup_ruecklese_abweichung_je_position_exit1_msg_alle_geschrieben` (`hnapctl_wrap`, `-Wl,--wrap=hnap_adi_open`) | k = 1…11: je rc 1, genau eine Zeile (k = 1: `0x79020040 soll 0x00000003 ist 0x5a000003`, …, k = 11: `0x79024458 soll 0x00000002 ist 0x5a000002`), alle 11 Sollwerte in der Datei; mit `--dac-sync` je rc 1 und `0x4044` = 0. Gegenproben: ohne `T_ADI_FALSCH` rc 0, `0x4044` = 1; falsch nur an `0x4044` → rc 0, gemeldet `gelesen 0x5a000001`. Mutant M12 (= A11) erkannt | **behoben** |
| [minor] 2: Vorgaben von `gesund` ungeprüft (A10, A15 unentdeckt) | `t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100` (`hnapctl_stub`, virtuelle Uhr; Sollwerte aus `tetra_bringup.c:54-55` und Basis `sw/hnap_up.sh:128`: 85899 9 3000 100) | `gesund` ohne Argumente: Gutlage rc 0, 1 Runde, 0× Schlaf; `0x005C` = 0x4 → rc 1, 31 Runden, 30× `pl_sleep_us(100000)`, Ende 3 000 000 µs; 85890/85908 → rc 0 nach 1 Runde; 85889/85909 → rc 1 nach 31 Runden. Gegenproben: Frist 300 → 4 Runden, 3× Schlaf, 300 000 µs; Raster 1000 → 4 Runden, Schlaf 1 000 000 µs, 3 000 000 µs. Natives `gesund` Gutlage rc 0 (0,001 s). Mutanten M14 (= A10), M15 (= A15), M18, M19 erkannt | **behoben** |
| [minor] 3: `--force` bei state ≠ `operating` ungeprüft (A12 nur über T7) | `t5_force_umgeht_fpga0_gatter_nicht_exit3_datei_unveraendert` | state `unknown`, CTRL 0x100: `--force` + `rd CTRL`, `rd 0x1000`, `wr CTRL 0`, `wr SCRATCH 5`, `rf off`, `adi-setup --dac-sync`, `adi-dump`, `gesund 85899 9 300 100`, `status`, `check-clk` → je rc 3, stdout leer, Datei unverändert; state fehlt + `--force rd ID` → 3; Gegenprobe `operating` → rc 0, `0x00000100`. Mutant M16 (= A12) erkannt | **behoben** (Code war richtig) |
| [minor] 4: `wr`-Wert ungeprüft, §5 Nr. 2 überzogen | `t5_wr_wert_ungueltig_exit2_ohne_zugriff_gueltig_wirkt`; Aufrufprüfung um `wr CTRL xyz`, `wr CTRL -1`, `wr CTRL 0x100000000` erweitert | `xyz`, `''`, `-1`, `1x`, `+5`, `' 5'`, `0x100000000`, `4294967296`, `0x` → je rc 2, Datei unverändert (CTRL bleibt 0x0B, SCRATCH 0x12345678); `wr SCRATCH 4294967295` → 0xffffffff, `wr CTRL 10` → 0xa, `wr CTRL 0x0B` → 0xb, `wr CTRL 0` → 0x0, je rc 0. Mutant M17 erkannt. Ursache im Code behoben (Wertprüfung `zahl()`), §5 Nr. 2 berichtigt (`check-clk`/`fec` bleiben nach Aufgabe 9 wie in der Basis) | **behoben** |
| [minor] 5: `create_bd.tcl:417-418` stimmt nur in der Basis | – | `hnap_tools.c` verweist auf den Inhalt („Datenpfad zur IP (D07 §9.3)“); `docs/abweichungen/ap51.md` §2/§6 nennen Basis 417-418 und F 421-422 (`grep -n dac_data_i1/q1`) | **behoben** |

### 7.1 Nachprobe der Abnahme-Mutanten

`scratch/ap51/abnahme_nachprobe.py` lädt Mutantenliste und Ablauf aus `scratch/abnahme_ap51/mutanten.py` (nur
gelesen) und führt sie unter `scratch/ap51/abnahme_nachprobe/` aus (Baumkopie je Mutant, `make -C tree/tb/ap51 all`,
erkannt = Exit ≠ 0 und mindestens eine gescheiterte Prüfung außerhalb von T7, Regel der Abnahme):

| Mutant | vorher (Abnahme) | nachher | gescheiterte Prüfungen außerhalb T7 (Auszug) |
|---|---|---|---|
| A0 Leermutant | nicht erkannt (richtig) | nicht erkannt (richtig), PASS 66/0 | – |
| A1–A9, A13, A14, A16 | erkannt | erkannt | wie vorher, zusätzlich teils die neuen T5-Prüfungen (z. B. A7: `t5_adi_setup_ruecklese_abweichung…`) |
| A10 Frist 3000 → 300 | **nicht erkannt** (PASS 53/0) | erkannt | `t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100` |
| A11 Abweichung → Exit 0 | **nicht erkannt** (PASS 53/0) | erkannt | `t5_adi_setup_ruecklese_abweichung_je_position_exit1_msg_alle_geschrieben` |
| A12 `--force` umgeht fpga0 | **nur über T7** | erkannt | `t5_force_umgeht_fpga0_gatter_nicht_exit3_datei_unveraendert` |
| A15 Toleranz 9 → 90 | **nicht erkannt** (PASS 53/0) | erkannt | `t5_gesund_ohne_argumente_vorgaben_85899_9_3000_100` |
| A17 `hnap_adi_open` gescheitert → Exit 0 | **nicht erkannt** (PASS 53/0) | erkannt | `t5_hnap_mem_fehlt_d_uio_adi_open_scheitert_adi_setup_dump_gesund_exit1` |

Ergebnis: `NACHPROBE PASS mutanten=18` (A1–A17 erkannt, A0 nicht).

## 8. Nachschärfung 2026-11-25

Die zweite Abnahmerunde (`scratch/abnahme_ap51/runde2/`, eigene Mutanten N0–N15) fand kein nicht erfülltes
Kriterium, aber zwei Prüflücken: die Mutanten N2 und N13 überlebten (`PASS checks=66 failed=0`,
`scratch/abnahme_ap51/runde2/mutanten2_ergebnis.json`). Der Code war an beiden Stellen richtig; geschlossen wurden die
Lücken mit zwei harten T5-Prüfungen und fünf Mutanten in T7. Keine Produktdatei wurde geändert (`sha256sum -c
scratch/ap51/quellen_beim_lauf.sha256` in F viermal OK, damit gilt auch K11 weiter). Keine vorhandene Prüfung wurde
entfernt oder geändert: gegen `scratch/korrektur/stand_vor_nachschaerfung.tar.gz` sind in `run_ap51.py` nur zwei
Docstring-Zeilen umformuliert, alles andere ist ergänzt; alle 66 Prüfungen des Vorstands bestehen mit gleichen Namen
und, verglichen mit `scratch/abnahme_ap51/runde2/summary_lauf1.json` (ohne Pfade und Laufzeiten), gleichen Messwerten.
Einzige Unterschiede: M11 (fpga0-Gatter entfernt) scheitert jetzt zusätzlich an beiden neuen Prüfungen (die
state-Datei wird gar nicht mehr geöffnet), M16 (`--force` umgeht das fpga0-Gatter) zusätzlich an
`t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert` (Fall `--force rd CTRL`). Begründung und Quellen:
`docs/abweichungen/ap51.md` §10.

| Punkt der Abnahme | Prüfung (K5/T5, neu, hart) | Messwert | Mutanten (T7) | Ergebnis |
|---|---|---|---|---|
| N2: leere `fpga0/state` (read liefert 0 Byte) ungeprüft; Mutant „leere Datei gilt als operating“ überlebte | `t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert` | state 0 Byte und nur `\n`: `rd ID`, `adi-setup`, `wr CTRL 1`, `rf off`, `--force rd CTRL` → je Exit 3, stdout leer; state als Verzeichnis (open gelingt, read scheitert mit EISDIR, „nicht lesbare Datei“ nach Aufgabe 3): `rd ID`, `adi-setup`, `wr CTRL 1`, `rf off` → je Exit 3, stdout leer; 14 Fälle, Inhaltsprüfsumme der ganzen Datei vorher = nachher; Gegenprobe `operating\n` → `rd ID` Exit 0, `0x484e4150` | M20 (= N2) und M21 (read-Fehler gilt als operating) erkannt, jeweils nur diese Prüfung gescheitert | **geschlossen** |
| N13: Öffnungsflags `O_RDWR\|O_SYNC` (Aufgabe 4) ungeprüft; Mutant „hnap_adi_open ohne O_SYNC“ überlebte | `t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10` (`strace -X raw -qq -e trace=open,openat,mmap`; Bits gegen `os.O_RDWR`, `os.O_SYNC`, `mmap.PROT_READ\|PROT_WRITE`, `mmap.MAP_SHARED`) | `-d mem adi-setup` (Exit 0): `mem.bin` zweimal geöffnet, 1. `O_RDWR\|O_SYNC`, `mmap 0x40000 @ 0x43c00000` RW SHARED (`pl_open("mem")`, HNAP_BASE/HNAP_SIZE aus `sw/hnap_regs.h`), 2. `O_RDWR\|O_SYNC`, `mmap 0x10000 @ 0x79020000` RW SHARED (`hnap_adi_open`, TV2 07:1955); state einmal `O_RDONLY` ohne Abbildung. `-d uio.bin adi-dump` (Exit 0): `uio.bin` `O_RDWR\|O_SYNC`, `mmap 0x40000 @ 0x0`; `mem.bin` `O_RDWR\|O_SYNC`, `mmap 0x10000 @ 0x79020000`. Gegenprobe der Auswertung an einem Python-Einzeiler: `O_RDWR` → O_SYNC nein, `O_RDWR\|O_SYNC` → ja | M22 (= N13), M23 (`pl_open("mem")` ohne O_SYNC), M24 (`pl_open` UIO-Weg ohne O_SYNC) erkannt, jeweils nur diese Prüfung gescheitert | **geschlossen** |

Nachweis mit dem Ablauf der Abnahme (Abschnitt 1, Zeile „Nachprobe der Abnahme-Mutanten N0, N2, N13“): vorher N2 und
N13 je `PASS checks=66 failed=0` (nicht erkannt), jetzt N2 `FAIL checks=73 failed=3` (außerhalb T7:
`t5_state_leer_nur_nl_unlesbar_exit3_datei_unveraendert`; in T7 scheitern M20/M21 nur, weil ihre Textstelle in der
mutierten Quelle fehlt) und N13 `FAIL checks=73 failed=2` (außerhalb T7: `t5_strace_open_o_rdwr_o_sync_mmap_wie_aufgabe_4_10`;
in T7 M22 aus demselben Grund); der Leermutant N0 besteht in der Baumkopie mit `PASS checks=73 failed=0`.

Nicht belegt und für die Prüfung unerheblich: die Einschätzung der Abnahme, am Zynq sei ein fehlendes `O_SYNC` für
Geräteadressen praktisch gleichwertig (ARM-Linux bilde bei `!pfn_valid` ohnehin uncached ab). Die Kernel-Quelle zum
Nachschlagen fehlt auf diesem Rechner (`/home/kevin/Original/ADI/kernel/linux` nicht vorhanden,
`/home/kevin/openwifi/openwifi/adi-linux` nicht ausgecheckt). Geprüft wird die Vorgabe des Plans (Aufgabe 4, Aufgabe 10
„sonst keine Änderung“), nicht ihre Wirkung am Gerät.
