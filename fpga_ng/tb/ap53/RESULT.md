# AP-53 – Statischer ARM-Bau der PS-Programme (-march=armv7-a -static, Vitis-GCC 11.2 mit Triplett-Prüfung) – Abnahmeprotokoll

Letzter Lauf (Nachschärfung 2026-11-25, Abschnitt 7): `make -C tb/ap53 all` (07:19:41, 39 s) → **Exit 0**,
`HNAP_TB_RESULT ap53 PASS checks=52 failed=0 secs=39` (Mitschrift `scratch/nachschaerfung_ap53/tb_lauf2.log`; Messwerte
`tb/ap53/build/summary.json`, Protokoll `build/protokoll.md`). Abnahmelauf davor: `make -C tb/ap53 all`
(05:03:08–05:03:33, 25 s) → Exit 0, `PASS checks=40 failed=0 secs=25`; `make -C tb/ap53 k8` → Exit 0,
`HNAP_TB_RESULT ap53-k8 PASS checks=5 failed=0` (Mitschriften `scratch/ap53/tb_ap53_abnahme.log`,
`scratch/ap53/tb_ap53_k8.log`). K8 stammt aus dem AP-50-Vollauf auf der Overlay-Kopie `scratch/ap53` (Abschnitt 3); nach
der Nachschärfung meldet `make k8` den Frischenachweis für `sw/Makefile` als nicht erfüllt (nur Kommentarzeilen geändert,
Abschnitt 5). Dieses Protokoll ist von Hand aus diesen Läufen geschrieben; spätere Läufe überschreiben nur `build/`.
Umgebung: Vitis-gcc 11.2.0 (`arm-xilinx-linux-gnueabi`, Sysroot-glibc 2.34), Bauhost gcc 13.3.0 / glibc 2.39, GNU Make
4.3, strace 6.8, 24 Kerne.

**Gesamtergebnis: alle Abnahmekriterien K1–K9 erfüllt.**

Geändert: `sw/Makefile` (Zeile 44 `.PHONY` um `arm-static` ergänzt, neuer Abschnitt ab Zeile 68; Nachschärfung:
Kommentarzeilen 4 und 78 an Ort und Stelle). Erzeugnisse:
`sw/build/arm_static/{hnap_pl, hnapctl, iqcap, iqplay}` (+ `obj/` mit den zwei liquid-Objekten). Prüfdateien:
`tb/ap53/{Makefile, run_ap53.py, fs_shim_check.c, RESULT.md}`. Festlegungen und Abweichungen:
`docs/abweichungen/ap53.md`.

## 1. Läufe

| Lauf | Beginn | Dauer | Ergebnis |
|---|---|---|---|
| `scratch/ap53/lauf_ap50.sh` (Aufgabe 8, abgekoppelt mit `setsid nohup`; Mitschrift `scratch/ap53/lauf_ap50.out`, Zeiten `lauf_zeiten.txt`) | 2026-11-25 04:47:31 | Overlay 3 s, native Bauten 6 s, AP-50 bis 05:02:52 (AP-50 selbst 912 s laut `summary.json`, 8 Jobs) | `ap50_lauf.sh` Exit 0, make Exit 2 (erwartet, K2b), Bewertung PASS |
| `make -C tb/ap53 all` (Abnahme) | 2026-11-25 05:03:08 | 25 s | Exit 0, `PASS checks=40 failed=0` |
| `make -C tb/ap53 k8` | 2026-11-25 05:03:33 | < 1 s | Exit 0, `PASS checks=5 failed=0` |
| `make -C tb/ap53 all` nach einer reinen Kommentar-Berichtigung in `run_ap53.py` (Tippfehler im Kopf; Mitschrift `scratch/ap53/tb_ap53_abnahme2.log`) | 2026-11-25 05:05 | 23 s | Exit 0, `PASS checks=40 failed=0`, Messwerte unverändert |
| Nachschärfung: `make -C tb/ap53 all` mit den neuen Prüfungen (Mitschrift `scratch/nachschaerfung_ap53/tb_lauf1.log`) | 2026-11-25 07:11 | 38 s | Exit 0, `PASS checks=52 failed=0` |
| Nachschärfung: zwölf Abnahme-Mutanten A–L und m0 in einer Kopie (`scratch/nachschaerfung_ap53/alle_mutanten.sh`, Gruppen z,k1,k23,k4,k5) | 2026-11-25 07:12 | je ca. 50 s | m0 `failed=0`; alle zwölf Mutanten erkannt (Abschnitt 7) |
| Nachschärfung: `make -C tb/ap53 all` (Endstand; `scratch/nachschaerfung_ap53/tb_lauf2.log`) | 2026-11-25 07:19:41 | 39 s | Exit 0, `PASS checks=52 failed=0 secs=39` |
| Nachschärfung: `make -C tb/ap53 k8` (`scratch/nachschaerfung_ap53/tb_k8.log`) | 2026-11-25 | < 1 s | Exit 2, `FAIL checks=5 failed=1`: nur `k8_quellen_beim_lauf_gleich_heute_und_overlay` (`sw/Makefile`, Kommentarzeilen) |
| Baumkopie wie im Gesamtlauf (`scratch/ap53/kopienprobe.sh`: nur `sw/`, `rtl/`, `tb/ap53/`, `ref/src/liquid-dsp`, `ref/prefix`, HNAP4PlutoSDR aus der Basis; Mitschrift `scratch/ap53/kopienprobe/make.log`) | 2026-11-25 04:50:59 (Ende 04:51:28, während des AP-50-Laufs) | 29 s | Exit 0, `HNAP_TB_RESULT ap53 PASS checks=40 failed=0 secs=28` |

Danach im Hauptbaum: `make -q -C sw arm-static` → Exit 0 (Schlussprüfung 4; nach der Nachschärfung erneut 0).

## 2. Abnahmekriterien (KORREKTURPLAN.md „## AP-53“)

| Kriterium | Prüfung | Messwert | Ergebnis |
|---|---|---|---|
| K1 | `LC_ALL=C make -C sw -B arm-static`; Warnungsregel aus `tb/ap50/run_ap50.py:70-72`; dann `make -q -C sw arm-static`; zweiter Aufruf unter `strace -f -e trace=execve` | Bau: Exit 0, 3,7 s, **0 eigene Warnungen**; ausgenommen 4 Meldungen aus HNAP4PlutoSDR (`mac_bs.c:287:34` und `:673:34` `-Wpointer-sign`, `mac_bs.c:295:17` `-Wstringop-truncation`, `mac_ue.c:69:13` `-Wmisleading-indentation`), keine Meldung des Binders. `make -q` → Exit 0. Zweiter Aufruf: Exit 0, einziges `execve` ist `make` selbst, 0 Compiler-Aufrufe, Meldung `Nothing to be done for 'arm-static'.` | **erfüllt** |
| K2 | je Programm: `file`; `LC_ALL=C readelf -lW`, `-dW`, `-A` | Genau 4 Dateien in `sw/build/arm_static/` (dazu Verzeichnis `obj/` mit `liquid_crc.o`, `liquid_byte_utilities.o`). hnap_pl, hnapctl, iqcap, iqplay je: `ELF 32-bit LSB executable, ARM, EABI5 version 1 (SYSV), statically linked, …, for GNU/Linux 3.2.0, with debug_info, not stripped`; Programmköpfe `EXIDX, LOAD, LOAD, NOTE, TLS, GNU_STACK, GNU_RELRO` (kein `INTERP`, kein `DYNAMIC`); `readelf -dW`: `There is no dynamic section in this file.`, kein `NEEDED`; `readelf -A`: `Tag_CPU_arch: v7`, `Tag_ABI_VFP_args: VFP registers` (dazu `Tag_CPU_name: "7-A"`, `Tag_FP_arch: VFPv3`) | **erfüllt** |
| K3 | `nm` (Wirt, wie `run_ap50.py:77`) und `arm-linux-gnueabihf-nm` (Vitis) | hnap_pl: Symbole mit „ofdmframesync“ nur `T ofdmframesync_destroy`; `pl_radio_worker_start` T, `pl_clk_guard_ok` T. hnapctl: `hnap_adi_setup` T, `hnap_gesund` T. Typ `U`: 0 in allen vier Programmen mit beiden nm (Symbole: hnap_pl 5103, hnapctl 3480, iqcap 3446, iqplay 3645). Gegenprobe: das dynamische hnapctl aus K4a hat 41 `U`-Symbole | **erfüllt** |
| K4 | Gegenproben, alle Ausgaben unter `tb/ap53/build/k4/` | (a) hnapctl mit demselben `ARM_CC` und `ARM_CFLAGS`, ohne `-static`: Bau Exit 0, Prüfung lehnt ab (`INTERP` ja, `DYNAMIC` ja, `NEEDED` `libm.so.6`, `libpthread.so.0`, `libc.so.6`, `file`: „pie executable … dynamically linked, interpreter /lib/ld-linux-armhf.so.3“). (b) Makefile-Mutant ohne `-static` (seit der Nachschärfung angehängt `ARM_LDFLAGS := $(filter-out -static,$(ARM_LDFLAGS))`, Wirkung genau `-static` entfernt): Bau Exit 0, alle 4 Programme abgelehnt (je `INTERP` und 3 `NEEDED`). (c) `make -C sw arm-static ARM_CC=/usr/bin/gcc ARM_OUT=tb/ap53/build/k4/x`: Exit 2, `ARM_OUT` nicht angelegt (seit der Nachschärfung hart: `z_k4c_arm_out_nicht_angelegt`), 0 Dateien; strace: einziger Aufruf von `/usr/bin/gcc` ist `-dumpmachine`; Meldung `arm-static: /usr/bin/gcc ist nicht arm-xilinx-linux-gnueabi 11.2.0 (TV2/toolchain.conf:85-87), Abbruch` | **erfüllt** |
| K5 | `tb/ap53/fs_shim_check.c` + unverändertes `sw/pl_fs_shim.c`, `gcc -static -std=gnu11 -O2 -Wall -Wextra -Werror -I ref/prefix/include`, Attrappen `pl_fs_is_own`/`pl_fs_release` | Bau Exit 0 ohne Ausgabe, `file`: statically linked. Eigenes Handle: `released=1 letzter=eigen forwarded=0`. Fremdes Handle (2×): je `[PL] ofdmframesync_destroy: fremdes Objekt 0x4abb24 ohne liquid-Definition`, `released` bleibt 1, `forwarded=0`, kein Absturz; NULL: nichts; Exit 0, `ENDE` erreicht. Gegenproben an Shim-Kopien: „ohne `pl_fs_release`“ und „ohne Meldung“ (je Textstelle 1×) erkannt | **erfüllt** |
| K6 | natives Bauen in der Overlay-Kopie (Basis + AP-51 + AP-52 + AP-53), Warnungsregel `run_ap50.py:70-72` | Im Wortlaut (`scratch/ap53/tree`, aus `lauf_ap50.sh`, bewertet mit `make k8`): `make -B` Exit 0 / 0 eigene Warnungen (4 aus HNAP4PlutoSDR), `PATCHED=1` Exit 0 / 0 (1 aus `mac_bs_patched.c`), `STATIC_LIQUID=1` Exit 0 / 0 (4). In `all` wiederholt in der eigenen Kopie `scratch/ap53/k6`: Overlay Exit 0 (2,2 s), `diff -rq --exclude=build` gegen die Basis = genau die 8 Dateien, die 8 Dateien bytegleich dem geprüften Baum; dieselben drei Bauten je Exit 0 / 0 eigene Warnungen; `nm native_static/hnap_pl` → nur `ofdmframesync_destroy` | **erfüllt** |
| K7 | `rtl/` gegen `scratch/abnahme_konsol/sha_quellen_nach.txt` | 115 Dateien im Bezug, 115 im Baum, 0 abweichend. Gegenprobe an einer Kopie (eine Datei verlängert, eine neu): genau diese zwei erkannt | **erfüllt** |
| K8 | AP-50 auf der Overlay-Kopie, `scratch/ap53/ap50_bewertung.txt` | `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json`; `make k8` ruft `ap50_bewertung.py` erneut auf `scratch/ap53/tree/tb/ap50/build/summary.json` → gleiche Ausgabe, Exit 0. Erfüllt: K12 `ps_software_baut_nativ_patch_statisch`, K12 `radio_rechnungen_gleich_referenzformeln`, K12 `ps_software_arm_uebersetzt_und_gelinkt` (22 Quellen, 0 Fehler), K9 `link_reihenfolge_statisch_ps_programm`, K13 `werkzeuge_gegen_modell` | **erfüllt** |
| K9 | `make -C tb/ap53 all` | Exit 0, `HNAP_TB_RESULT ap53 PASS checks=52 failed=0 secs=39` (Abnahme: `checks=40 … secs=25`) | **erfüllt** |

## 3. AP-50-Neulauf (Aufgabe 8, K8)

Aufruf aus F: `setsid nohup sh scratch/ap53/lauf_ap50.sh > scratch/ap53/lauf_ap50.out 2>&1 &`; das Skript führt aus:

```
scratch/korrektur/overlay.sh scratch/ap53 sw/tools/hnap_tools.c sw/tools/hnap_tools.h sw/tools/hnapctl.c \
    sw/pl_io_uio.c sw/pl_radio.c sw/pl_radio.h sw/hnap_pl_main.c sw/Makefile
sha256sum <die 8 Dateien> > scratch/ap53/quellen_beim_lauf.sha256
LC_ALL=C make -C scratch/ap53/tree/sw -B            (dann PATCHED=1, STATIC_LIQUID=1; k6_<v>.log/.rc)
scratch/korrektur/ap50_lauf.sh scratch/ap53
```

| Größe | Wert |
|---|---|
| Overlay | `OVERLAY OK ziel=…/scratch/ap53 quelle=…/fpga pfade=8` (04:47:31–04:47:34); overlay.sh hat dabei die Basiskopie gegen `sha_quellen_nach.txt` und `git status` geprüft |
| Quelltreue | `sha256sum -c quellen_beim_lauf.sha256` vor dem Lauf in `tree`, nach dem Lauf in F und in `tree`: je 8× OK; `make k8`: die 8 Dateien heute gleich den Lauf-Prüfsummen (z. B. `hnap_tools.c` 46ff1e0b…, `hnap_tools.h` 61b2db54…, `hnapctl.c` 44d7c338…) |
| Overlay-Inhalt nach dem Lauf | `diff -rq --exclude=build basis/tree scratch/ap53/tree`: die 8 Dateien und `tb/ap50/RESULT.md` (schreibt der AP-50-Lauf selbst, „Lauf … vom 2026-11-25 05:02, Laufzeit 912 s“) |
| K6 im Wortlaut | `k6_nativ.rc`, `k6_patch.rc`, `k6_statisch.rc` = 0; eigene Warnungen 0/0/0 |
| Sperre, Jobs | `flock scratch/korrektur/schwer.lock`, `AP50_JOBS=8`, `AP50_BUILD_JOBS=8`, `GIT_OPTIONAL_LOCKS=0` (in `ap50_lauf.sh`) |
| `scratch/ap53/ap50_make.rc` | 2 (erwartet wegen K2b) |
| `scratch/ap53/ap50_bewertung.txt` | `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json` |
| `summary.json` | `sekunden` 912, 49 Einträge, nicht erfüllt nur (`K2b`, `mac_statistik_pl_bs_gleich_summary_txt`) |
| K0/K4 (AP-50) | `vektorbestand`, `hnap_baum_vorher_unveraendert`, `hnap_baum_nachher_unveraendert` PASS (Kopie `scratch/ap53/HNAP4PlutoSDR`) |
| K12 (AP-50) | `lint_tb_ap50`, `ps_software_baut_nativ_patch_statisch` (je rc 0, 0 eigene Warnungen), `ps_software_arm_uebersetzt_und_gelinkt` (22 Quellen, 0 Fehler, dynamisch wie bisher), `kopfdateien_aktuell`, `hnap_up_sh_und_dt_fragment_syntax`, `radio_rechnungen_gleich_referenzformeln`, `kosimulation_gebaut` PASS |
| K9, K13 (AP-50) | `link_reihenfolge_statisch_ps_programm` → `['ofdmframesync_destroy']`; `werkzeuge_gegen_modell` PASS (check-clk `0 ID 0x484e4150, STAT_LCLK_HZ 209715 (Soll 209715 +- 30), STAT_STROBE adc 4 dac 4 phase 2`) |

Der Lauf ist der gemeinsame AP-50-Lauf für W1 (AP-51, AP-52) und AP-53. Native Bauten von `sw/` gab es nur in
`scratch/ap53/tree` und `scratch/ap53/k6` (und in der Baumkopie `scratch/ap53/kopienprobe`), nie im Hauptbaum; im
Hauptbaum entsteht nur `sw/build/arm_static`.

## 4. Ergänzungen (hart in `make all`, nicht im Plan)

| Prüfung | Messwert | Ergebnis |
|---|---|---|
| `z_makefile_konstanten_gleich_tv2_toolchain_conf` | toolchain.conf liest das Prüfprogramm selbst: `CROSS_CC` Zeile 85, `CROSS_TRIPLET` `arm-xilinx-linux-gnueabi` Zeile 86, `CROSS_VERSION` `11.2.0` Zeile 87 = `ARM_CC`, `ARM_TRIPLET`, `ARM_VERSION` des Makefiles | erfüllt |
| `z_vitis_gcc_meldet_triplett_und_version` | `-dumpmachine` → `arm-xilinx-linux-gnueabi`, `-dumpversion` → `11.2.0` | erfüllt |
| `z_makefile_bestehende_zeilen_unveraendert_phony_ergaenzt` | Basis 67 Zeilen, neu 121; geänderte Basiszeilen genau [4, 44], beide im Wortlaut fest (Zeile 4 seit der Nachschärfung: `make arm-static … Zielsystem …; CROSS=<praefix> nur dynamisch (R8)`; Zeile 44 `.PHONY: all gen clean arm-static`) | erfüllt |
| `z_bestehende_ziele_befehle_gleich_basis_make_n` | `make -n -B` mit neuem und Basis-Makefile gleich für nativ (8 Zeilen), `PATCHED=1` (13), `STATIC_LIQUID=1` (8), `CROSS=arm-linux-gnueabihf-` (8), `gen` (1), `clean` (1) | erfüllt |
| `z_voraussetzungen_kopfdateien_quellen_make_q_W` | `make -q -W` → 1 für jede Datei; neu zu bauen: `hnap_regs.h`, `pl_radio.h`, `pl_io.h`, `gen/symtab_v1.h`, `tools/hnap_tools.h`, `pl_io_uio.c` → alle 4; `tools/hnap_tools.c` → 3 Werkzeuge; `tools/iqcap.c` → iqcap; `pl_radio.c` → hnap_pl; `crc.c` → `obj/liquid_crc.o` + hnap_pl | erfüllt |
| `z_dwarf_erzeuger_<programm>_11_2_armv7a_hard` (4×) | eigene Übersetzungseinheiten hnap_pl 18/18, Werkzeuge je 3/3, alle mit `GNU C11 11.2.0 -mfpu=neon -mfloat-abi=hard -mtls-dialect=gnu -marm -march=armv7-a+simd -g -O2 -std=gnu11 -fcommon` | erfüllt |
| `z_attrappe_falsche_version_abbruch_vor_objektdatei` | Attrappe meldet `arm-xilinx-linux-gnueabi`/`11.3.0`: Exit 2, 0 Dateien, gerufen nur `-dumpmachine`, `-dumpversion` | erfüllt |
| `z_attrappe_falsches_triplett_abbruch_vor_objektdatei` | Attrappe meldet `arm-linux-gnueabihf`/`11.2.0`: Exit 2, 0 Dateien, gerufen nur `-dumpmachine` | erfüllt |
| `z_attrappe_richtig_positivkontrolle_baut_statisch_pruefung_vor_jedem_aufruf` | Attrappe mit richtigen Angaben, reicht an den Vitis-gcc weiter: Exit 0, 4 Programme statisch, Folge „-dumpmachine, -dumpversion, Übersetzen“ genau 6× (`obj/liquid_crc.o`, `obj/liquid_byte_utilities.o`, `hnap_pl`, `hnapctl`, `iqcap`, `iqplay`) | erfüllt |
| `z_mutant_ohne_arm_check_erkannt_objekt_entsteht` | `ARM_CHECK := :` (seit der Nachschärfung angehängt, wirksam: Wert `:`) mit der Attrappe falscher Version: alle 6 Dateien entstehen, die Prüfung „vor Objektdatei“ schlägt also an | erfüllt |
| `z_mutant_ohne_march_erkannt_dwarf` | ohne `-march=armv7-a` (seit der Nachschärfung angehängt `ARM_CFLAGS := $(filter-out -march=%,$(ARM_CFLAGS))`, Wirkung genau `-march=armv7-a` entfernt, statt fester Textstelle): Erzeuger `… -mcpu=arm10tdmi … -march=armv5t …` → DWARF-Prüfung lehnt ab; **K2 allein besteht trotzdem** (`Tag_CPU_arch: v7` aus der libc.a), siehe ap53.md §6 | erfüllt |
| `z_k6_native_static_link_reihenfolge_wie_ap50_k9` | `['ofdmframesync_destroy']` | erfüllt |
| `z_schaltersaetze_wie_plan_aufgaben_3_4` (Nachschärfung) | `ARM_CFLAGS` (18), `ARM_LCFLAGS` (5), `ARM_LDFLAGS` (`-static -pthread`) als Menge, `ARM_LIBS` (`-lm -lpthread -ldl`) mit Reihenfolge gleich KORREKTURPLAN.md:338-339 | erfüllt |
| `z_befehle_make_n_arm_check_zuerst_schalter_quellen_bibliotheken_wie_plan` (Nachschärfung) | `make -n -B arm-static`: 6 Compileraufrufe (`obj/liquid_crc.o`, `obj/liquid_byte_utilities.o`, hnap_pl, hnapctl, iqcap, iqplay), vor jedem als erste Rezeptzeile `ARM_CHECK` im Wortlaut von Aufgabe 2 (6×); Schalter, Eingaben in Planreihenfolge (hnap_pl 18 Quellen + 2 Objekte, Werkzeuge je 3), Bibliotheken zuletzt | erfüllt |
| `z_make_n_arm_static_unabhaengig_von_patched_static_liquid_cross_liquid_prefix_out` (Nachschärfung) | 18 Befehlszeilen; mit `PATCHED=1`, `STATIC_LIQUID=1`, `CROSS=arm-linux-gnueabihf-`, `LIQUID_PREFIX=<fehlt>`, `OUT=<anderswo>` einzeln und zusammen je gleich | erfüllt |
| `z_arm_static_mit_patched_static_liquid_cross_liquid_prefix_out_bytegleich_ungepatcht` (Nachschärfung) | echter Bau mit allen fünf Variablen nach `build/k1_variante`: Exit 0, DWARF 18/18 (mit `pl_fs_shim.c`, ungepatchtem `mac_bs.c`), nichts unter `OUT`, alle 4 Programme bytegleich `sw/build/arm_static` | erfüllt |
| `z_liquid_objekte_readelf_A_armv7a_7A` (Nachschärfung) | `obj/liquid_crc.o`, `obj/liquid_byte_utilities.o`: `Tag_CPU_name: "7-A"`, `Tag_CPU_arch: v7`, `Tag_ABI_VFP_args: VFP registers` | erfüllt |
| `z_k4c_arm_out_nicht_angelegt` (Nachschärfung) | K4c: Exit 2, `ARM_OUT` nicht angelegt | erfüllt |
| `z_rezeptfolge_im_lauf_arm_check_vor_mkdir_und_compiler` (Nachschärfung) | Positivkontrolle mit `mkdir`-Hülle im Suchpfad: 24 Einträge, 6× „-dumpmachine, -dumpversion, mkdir, Übersetzen“ | erfüllt |
| `z_mutant_b_mkdir_vor_arm_check_erkannt` (Nachschärfung) | angehängte Regel für `obj/liquid_crc.o` mit `mkdir` vor `ARM_CHECK`: gleiche Befehle in anderer Folge; abgelehnt von `make -n`-Prüfung (erste Rezeptzeile `mkdir`), Folge im Lauf und K4c (`ARM_OUT` angelegt) | erfüllt |
| `z_mutant_c_liquid_ohne_march_erkannt` (Nachschärfung) | `ARM_LCFLAGS` ohne `-march=armv7-a` (wirksam): abgelehnt von Schalter-, Befehls- und Objektprüfung (`Tag_CPU_name: "5T"`, `Tag_CPU_arch: v5T`) | erfüllt |
| `z_mutant_d_hnap_pl_nach_patched_erkannt` (Nachschärfung) | hnap_pl über `$(PL_SRC)`/`$(MAC_BS)` (ohne `PATCHED` gleiche Befehle): `make -n` mit `PATCHED=1` weicht ab (Patch-Schritte, `mac_bs_patched.c`); Bau mit `PATCHED=1` Exit 0, aber DWARF ohne `mac_bs.c`, `pl_fs_shim.c`, `mac_bs_patched.c` unter `OUT` | erfüllt |
| `z_mutant_e_bibliotheken_ohne_ldl_vertauscht_erkannt` (Nachschärfung) | `ARM_LIBS := -lpthread -lm`: abgelehnt von Schalter- und Befehlsprüfung | erfüllt |
| `z_mutant_h_uebersetzen_ohne_pthread_erkannt` (Nachschärfung) | `ARM_CFLAGS` ohne `-pthread` (wirksam): abgelehnt von Schalter- und Befehlsprüfung (`schalter_fehlt: ["-pthread"]`) | erfüllt |
| Information `k1_info_eigene_quellen_mit_wextra` (Nachschärfung) | 13 eigene Quellen mit `ARM_CFLAGS -Wextra -fsyntax-only`: 0 Meldungen (TETRA-Schalter TV2/sw/Makefile:249; Begründung ap53.md §4) | – |
| Information | ELF-Kernel-Mindestversion aller vier Programme 3.2.0 (`NT_GNU_ABI_TAG`); nm-Beleg: `W dlsym`, `T __libc_dlsym`, `W dlopen`; liquid nur CRC- und Byte-Hilfen | – |

Erzeugnisse (bytegleich in allen Läufen dieses Tages, auch nach der Nachschärfung): hnap_pl 895 044 B (sha256 faf2726a…), hnapctl 539 340 B
(6ffc29cc…), iqcap 523 024 B (f0d6ac6a…), iqplay 568 876 B (8486ea77…).

## 5. OFFEN

- Keine offene Prüfung ohne Gerät. Die Dokumentabschnitte (ARCH §16.1 Nr. 25, ARCH §9, PLAN AP-50 [Stufe 4], D07 §8)
  zieht die Schlusskonsolidierung nach (`docs/abweichungen/ap53.md` §11).
- `make all` legt bzw. gleicht `scratch/ap53/k6` per overlay.sh ab und braucht dazu die Basiskopie
  `scratch/korrektur/basis`; `make k8` braucht `scratch/ap53` mit dem AP-50-Lauf. Nach dem Aufräumen (Schlussprüfung 11)
  scheitern beide mangels Bezug.
- `make -C tb/ap53 k8` meldet seit der Nachschärfung `k8_quellen_beim_lauf_gleich_heute_und_overlay` als nicht erfüllt:
  `sw/Makefile` weicht in den Kommentarzeilen 4 und 78 von `scratch/ap53/quellen_beim_lauf.sha256` ab (ohne Kommentare
  gleich). Der AP-50-Lauf wird in der Schlussprüfung neu gefahren (auch AP-51/AP-52 werden gleichzeitig nachgeschärft).
- Nutzerentscheidung: `-Wextra` als harte Schranke für eigene Quellen wie bei TETRA (heute 0 Meldungen, nur Information).
- `scratch/ap53` belegt etwa 1,7 GB (`tree` 911 MB mit AP-50-Bau 195 MB, `k6` 729 MB, `kopienprobe` 72 MB,
  `HNAP4PlutoSDR` 13 MB); freier Platz auf / danach 17 GB.

## 6. Nur am Gerät

- Lauf der statischen Programme am Board; hier kein Probelauf, weil `qemu-arm` und `qemu-arm-static` fehlen
  (2026-11-25 geprüft: `which` ohne Treffer, keine `/usr/bin/qemu*`). Gehört in AP-60 H0/H1.
- Ob die im ELF vermerkte Kernel-Mindestversion 3.2.0 zum Board-Kernel 5.10 (`5.10.0-98248-g1bbe32fa5182`, docs/11:695)
  passt: nur abgeleitet, nicht gelaufen.
- `dlsym(RTLD_NEXT)` mit der statischen glibc 2.34 auf ARM: aus dem Wirtslauf (K5) und dem nm-Beleg abgeleitet.
- TUN/tap0 der MAC am Board-Kernel (`CONFIG_TUN` unbekannt, R7, H0).

## 7. Nachschärfung 2026-11-25 (Abnahmebefunde, `docs/abweichungen/ap53.md` §12)

Die zwölf Mutanten der Abnahme (`scratch/abnahme_ap53/mutanten.json`, wortgleich angewandt mit
`scratch/nachschaerfung_ap53/mutiere.py`) in einer Baumkopie mit dem neuen `run_ap53.py`, Gruppen z,k1,k23,k4,k5
(47 harte Prüfungen; ohne K6/K7). Programme je Lauf am gleichen Kopiepfad (`sha_<ID>.txt`).

| Mutant | Abnahme (vorher) | jetzt | nicht erfüllt (Auszug) | Programme |
|---|---|---|---|---|
| m0 (unverändert) | – | `failed=0` | – | Bezug |
| A `ARM_CHECK` nur Triplett | erkannt | `failed=4` | `z_befehle…` (Wortlaut Aufgabe 2), `z_attrappe_falsche_version…`, `z_rezeptfolge…`, Positivkontrolle | bytegleich |
| B `mkdir` vor `ARM_CHECK` | **nicht erkannt** (`failed=0`) | `failed=4` | `z_befehle…` (erste Rezeptzeile `mkdir`), `z_k4c_arm_out_nicht_angelegt`, `z_rezeptfolge…`, `z_mutant_b…` | bytegleich |
| C liquid ohne `-march` | **nicht erkannt** (`failed=0`) | `failed=4` | `z_schaltersaetze…`, `z_befehle…`, `z_liquid_objekte_readelf_A…` (`"5T"`), `z_mutant_c…` | verschieden |
| D hnap_pl nach `PATCHED` | **nicht erkannt** (`failed=0`) | `failed=2` | `z_make_n_arm_static_unabhaengig…`, `z_arm_static_mit_patched…_bytegleich_ungepatcht` | bytegleich (ohne `PATCHED`) |
| E `ARM_LIBS` ohne `-ldl`, vertauscht | **nicht erkannt** (`failed=0`) | `failed=3` | `z_schaltersaetze…`, `z_befehle…`, `z_mutant_e…` | bytegleich |
| F Warnung in eigener Quelle | erkannt | `failed=1` | K1 | verschieden |
| G `-static-pie` | erkannt | `failed=18` | K1, K2, K3, `z_schaltersaetze…`, `z_befehle…`, … | verschieden |
| H Übersetzen ohne `-pthread` | **nur scheinbar** (`failed=1`, Textstelle) | `failed=3` | `z_schaltersaetze…`, `z_befehle…`, `z_mutant_h…`; `z_mutant_ohne_march_erkannt_dwarf` besteht jetzt (keine Textstelle mehr) | bytegleich |
| I Werkzeuge ohne `ARM_HDR` | erkannt | `failed=1` | `z_voraussetzungen…` | bytegleich |
| J `ARM_CC` über Suchpfad | erkannt | `failed=1` | `z_makefile_konstanten…` | bytegleich |
| K Shim ohne NULL-Prüfung | erkannt | `failed=2` | K5 | verschieden |
| L Werkzeuge ohne `-static` | erkannt | `failed=6` | K2 (3), K3, `z_befehle…`, Positivkontrolle | verschieden |

B, D (ohne `PATCHED`), E und H ändern die Programme nicht (Bytegleichheit gemessen); sie verletzen nur die Befehle der
Planaufgaben 2–5 und sind deshalb nur auf Befehlsebene erkennbar, was die neuen Prüfungen tun. Die Mutanten B, C, D, E und
H stehen als Selbsttests (`z_mutant_b…` bis `z_mutant_h…`) in `make all`; alle Makefile-Mutanten entstehen durch
Anhängen an das unveränderte Makefile und gelten nur, wenn sie nachweislich wirken.

Produktdatei: `sw/Makefile` Kommentarzeilen 4 (Zielbau `arm-static`, CROSS nur dynamisch; docs/11:280-291 R8) und 78
(Warnschalter wie `sw/Makefile:34`, ohne `-Wextra`); danach `make -C sw arm-static` → „Nothing to be done“, `make -q -C
sw arm-static` → 0, die vier Programme bytegleich (hnap_pl `faf2726a…`, hnapctl `6ffc29cc…` gleich
`scratch/korrektur/sha_erzeugnisse_vor_nachschaerfung.txt`). `-Wextra` voll gebaut: 18 Meldungen nur aus HNAP4PlutoSDR,
0 eigene, Programme bytegleich (`scratch/nachschaerfung_ap53/wextra_bau.log`).
