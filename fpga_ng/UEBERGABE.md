# ÜBERGABE – HNAP-PHY in der PL des LibreSDR

Stand: 2026-11-25/26 nach dem **Nachtrag** zum Abschluss der Korrekturrunde („Mach das ordentlich“:
Schlussprüfung 3 wieder Exit 0, AP-56 nachgeschärft; nach zwei Abstürzen der VM Rechenlast begrenzt und Gesamtlauf
Nr. 6 in zwei Teilen; Überblick `scratch/korrektur/schluss/nachtrag/STAND.md`, Prüfungen und Abschlussläufe:
`scratch/korrektur/schluss/ABSCHLUSS.md`, Nachtrag am Ende). Fassungen davor: nach dem Abschluss
`scratch/korrektur/schluss/nachtrag/doku6/vorher/UEBERGABE.md`, vom 23./24.11. `scratch/korrektur/schluss/vorher/UEBERGABE.md`.
Pfade ohne führendes `/` sind relativ zu F = `/home/kevin/claude-ralph/hnap/fpga`. ARCH = `docs/ARCHITEKTUR.md`,
PLAN = `docs/IMPLEMENTIERUNGSPLAN.md`, docs/11 = `docs/11_abgleich_tetrav2_libresdr.md`. `BERICHT.md` (Kurzbericht für Außenstehende) ist am 2026-11-26 neu geschrieben.

## 1. Ziel und Stand

Die PHY von HNAP4PlutoSDR (OFDM-TDMA-IP-Modem, `master` 8c70b68 = v1.0.0, `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR`)
soll als eigenes Verilog-2001 in die PL des LibreSDR (XC7Z020-CLG400-1 + AD9363); MAC/TAP bleiben auf dem ARM.
Stufe 0–4 sind implementiert, AP-00 … AP-41 einzeln abgenommen; AP-50 (PS-Software, Kosimulation mit der unveränderten
HNAP-MAC) gilt seit der Nutzerentscheidung vom 2026-11-26 **als abgenommen mit dem Ersatzbezug K2c** statt K2b (Prüfskripte unverändert, `make -C tb/ap50 all` meldet weiter K2b; ARCH Kopf :37-40, §16.2 Nr. 27; §5a). Nach dem
Abgleich mit dem am Gerät laufenden TETRA-V2 (docs/11) sind sieben Korrekturpakete umgesetzt, abgenommen und
nachgeschärft – AP-42 und AP-51 … AP-55 im Nachschärfungslauf (`scratch/korrektur/wf_nachschaerfung_ergebnis.json`:
6 Einträge), AP-56 im Nachtrag (ARCH §19.2, §19.10): neuer Bitstrom, statische ARM-Programme, neues Hochlaufskript,
ausführbare Checkliste für AP-60 (ARCH §19). Die Schlussprüfung im Hauptbaum (P1, P3, P4, P6–P9, Z1, Z2) ist
bestanden; `make -C tb/ap42 all` (Schlussprüfung 3) endete nach dem Nachtrag wieder mit Exit 0 (71/0), weil der
Korrekturplan jetzt einen Schreibbereich der Schlusskonsolidierung hat (`final_writes`, §6); für die Begrenzung der
Rechenlast vom 2026-11-26 ist er ergänzt, den Lauf auf dem Endstand nennt der Nachtrag in ABSCHLUSS.md. Maßgeblich ist
**Gesamtlauf Nr. 6, gefahren in zwei Teilen** (Schlussprüfung 2 mit offengelegten Abweichungen vom Wortlaut; Teil 1
2026-11-26 08:25:48–10:34:57, Teil 2 11:55:25 bis 2026-11-26 12:30:31; §4): alle 36 Pakete mit Ergebnis, 35 PASS, ap50 wie erwartet FAIL nur an K2b (`AP50_BEWERTUNG PASS`), ap00 in beiden Teilen PASS. Lauf 3
(14:45–17:12, ap22 erst in der Wiederholung PASS) ist Vorgeschichte; Lauf 4 wurde nach einem FAIL von ap23 an der
Pfadlängengrenze der Testbenches angehalten, Lauf 5 durch einen Absturz der VM in der Mutantenphase von ap40
abgebrochen; beide zählen nicht (§4, §6). Meilenstein MK: von der steuernden Sitzung als erreicht geführt, mit Vermerk (maßgeblicher Gesamtlauf in zwei Aufrufen wegen des Absturzes der VM; weitere Abweichungen ARCH §19.10 (1)–(11)) und vorbehaltlich der Abschlussläufe; der Nutzer hat die Feststellung nicht ausdrücklich getroffen (§5a; PLAN §5). **Am Gerät ist nichts davon je
gelaufen** – alles beruht auf Simulation, Attrappen und dem einen Vivado-Bau.

## 2. Getroffene Entscheidungen (Begründungen: ARCH §0, §2, §13)

- **Schnitt:** ganze PHY in der PL (Ratenwandlung ×8/÷8, Zeitbasis, PTT, Sende- und Empfangskette, Sync, CFO,
  Kanalschätzung, Entzerrung, Demapper, Viterbi, CRC-Prüfung, DLCTRL, RA-Detektion); auf dem ARM MAC, TAP,
  CRC-Erzeugung der MAC-Kanäle, AD9361-Steuerung, AGC-Entscheidung, LO-Nachstimmung (ARCH §0 Nr. 1).
- **Kern und Takt:** eigenes Verilog-2001 ohne Xilinx-IP/XPM (FFT64, CORDIC, Dividierer, Viterbi in libfec-Arithmetik),
  aus openwifi nur Board-Fakten und `axi_ad9361`; PHY in FCLK0 = 100 MHz, Zeitbasis nur gezählte 256-kHz-Strobes; ein
  Bitstrom für BS und UE (ARCH §0 Nr. 2, 3, 5).
- **Verifikation:** Ebene A bitgenau gegen C-Vektoren, B bitgenau gegen `model/hnap_fxp`, C Model gegen Float-Referenz
  mit Toleranz; iverilog/verilator, `xvlog` als Pflicht-Parse-Stufe, Vivado nur für den Board-Bau (PLAN §1 Regel 3–8).
- **Part** `xc7z020clg400-1` (`tb/ap41/build/out/reports/summary.txt:1`): CLG400 am Gerät belegt, Speedgrade −1 nur laut
  Schaltplan, bestückt ein AD9363 (ARCH §16.1 Nr. 1). **Stiftebene (AP-42):** `PTT_GPIO_CTL0 = 0` (T10 ist AD9363
  CTRL_IN0, jetzt Tristate), `ptt_ext` an G15 mit `PTT_EXT_G15 = 0` (konstant 0), DAC5311 an H18/F19/F20 über EMIO 51–53.
- **Neu in der Korrektur:** `rtl/` unverändert (115 von 115 Dateien gleich der Basis, SCHLUSSPRÜFUNG P6); genau ein
  Vivado-Bau (AP-42); AP-50 nur in Overlay-Kopien (`scratch/korrektur/overlay.sh`), bewertet mit
  `scratch/korrektur/ap50_bewertung.py`; schwere Läufe nacheinander unter `flock scratch/korrektur/schwer.lock` (ARCH §19.1).
- **Bitstrom gilt nur mit unveränderten board/- und rtl/-Dateien:** aus F muss `sha256sum -c --quiet tb/ap41/build/out/quellen.sha256`
  bestehen (81 Einträge: `board/*.v`, `board/constraints/*.xdc`, `board/scripts/*.tcl`, `rtl/hnap_*.v`, `rtl/rom/*.hex`;
  `tb/ap42/RESULT.md:43`); jede Änderung dort verlangt `make -C tb/ap41 all` (Vivado), dann `make -C tb/ap42 all` (ARCH §16.3 Nr. 35).

## 3. Was fertig ist

| Bereich | Ort | Status |
|---|---|---|
| Analyse, 10 Spec-Dokumente | `docs/01_phy_common.md` … `docs/10_hnap_manual.md` | fertig (01/02/03/06/08 für ARCH nicht vollständig gelesen, ARCH §16.2 Nr. 12) |
| C-Referenz, Harness, Vektoren | `ref/` (`ref/vectors/` 238 Dateien, `ref/vectors_ext/` 494 MB) | fertig; Prüfung `make vectors` |
| Stufe 0 (Gerüst, ROM-Generatoren, Golden-Models, Harness) | `tools/`, `rtl/rom/`, `model/hnap_fxp/`, `tb/ap00`, `tb/ap01`, `tb/apm1`…`tb/apm3`, `tb/aph1` | abgenommen |
| Stufe 1 (Blattmodule) | `rtl/`, `tb/ap10` … `tb/ap19`, `tb/ap30`, `tb/ap31` | abgenommen |
| Stufe 2–3 (Ketten, Debug) | `tb/ap20` … `tb/ap28`, `tb/ap32` | abgenommen |
| Stufe 4 | `tb/ap40` (hnap_top), `tb/ap41` (Board-Bau), `tb/ap50` (PS-Software) | AP-40/41 abgenommen; AP-50 abgenommen mit K2c (Nutzerentscheidung 2026-11-26, §5a) |
| Konsolidierung 24.11. (Gesamtlauf damals 30 von 31 PASS, nur ap50 FAIL), deren Prüfung A1–A4, H1–H4, D1–D11 | ARCH §18, `scratch/stufe4/bericht_konsolidierung.md`, `scratch/korrektur/wf_pruefung_plan_ergebnis.json` | Prüfbefunde eingearbeitet (ARCH §19.6) |
| Abgleich mit TETRA-V2 (F1–F6, R1–R11, B1–B15, C1–C7) | docs/11 (Statusblock :3-42) | umgesetzt, soweit ohne Gerät möglich |
| AP-56 W0 Basis, Sperre, Overlay, AP-50-Bewertung | `tb/ap56/RESULT.md` | abgenommen, im Nachtrag nachgeschärft (§8, §9 dort), 40 Prüfungen (38 hart; vorher 27) |
| AP-42 Stiftebene, der eine Vivado-Bau | `tb/ap42/RESULT.md` | abgenommen, 71 Prüfungen (51 → 61 → 71; Nachtrag §10 dort) |
| AP-51 `hnapctl` mit `adi-setup`, `adi-dump`, `gesund`, Gatter | `tb/ap51/RESULT.md` | abgenommen (1 Nacharbeitsrunde), 73 Prüfungen |
| AP-52 Funkfaden, Taktwächter in `hnap_pl` | `tb/ap52/RESULT.md` | abgenommen, 45 Prüfungen |
| AP-53 statischer ARM-Bau `make -C sw arm-static` | `tb/ap53/RESULT.md` | abgenommen, 52 Prüfungen |
| AP-54 `sw/hnap_up.sh` nach `tetra_hochlauf.sh` | `tb/ap54/RESULT.md` | abgenommen, 739 Prüfungen |
| AP-55 Checkliste, systemd-Vorlagen, Übertragung | `tb/ap55/RESULT.md` | abgenommen, 107 Prüfungen |
| Korrekturplan (7 Pakete, 4 Wellen), Umsetzung/Abnahme, Nachschärfung | `scratch/korrektur/KORREKTURPLAN.md` (+ `korrekturplan.json`), `scratch/korrektur/wf_umsetzung_ergebnis.json`, `scratch/korrektur/wf_nachschaerfung_ergebnis.json` | alle 7 `final: bestanden`; Restpunkte ARCH §16.2 Nr. 50; Nachtrag: Schreibbereich der Schlusskonsolidierung `final_writes` (KORREKTURPLAN.md:644-661), zweiter Nachtrag 2026-11-26 für die Begrenzung der Rechenlast (KORREKTURPLAN.md:663-682, jetzt 16 Einträge) |
| Schlussprüfung im Hauptbaum (13:27–13:34) | `scratch/korrektur/schluss/SCHLUSSPRUEFUNG.md` | P1, P3, P4, P6–P9, Z1, Z2 ok; P3 (`make -C tb/ap42 all`) nach der Dokumentkonsolidierung bis zum Nachtrag S7 FAIL, danach wieder Exit 0 (§6) |
| Dokumentkonsolidierung (ARCH, PLAN, `docs/07_libresdr_plattform.md`, docs/11) | ARCH §19.9, `scratch/korrektur/schluss/uebernahme/` | fertig; Gesamtläufe in ARCH §19.8 (Lauf 3) und §19.10 (Läufe 4, 5 und 6, Nachtrag); Abschlussläufe auf dem Endstand: Nachtrag in `scratch/korrektur/schluss/ABSCHLUSS.md` |
| Gesamtlauf Nr. 6 in zwei Teilen (Baumkopie, ohne ap41/ap42; maßgeblich) | §4, ARCH §19.10, `scratch/korrektur/lauf6/` | Teil 1 2026-11-26 08:25:48–10:34:57 (ap00 … ap40 PASS, dann Absturz der VM), Teil 2 11:55:25 bis 2026-11-26 12:30:31; alle 36 Pakete mit Ergebnis, 35 PASS, ap50 wie erwartet FAIL nur an K2b (`AP50_BEWERTUNG PASS`), ap00 in beiden Teilen PASS. |
| Gesamtlauf Nr. 5 (abgebrochen, nicht gewertet) | ARCH §19.10, `scratch/korrektur/lauf5/ABBRUCH.txt` | 2026-11-26 00:16:34 bis 02:22; 28 PASS (ap00 … ap32), dann Absturz der VM in der Mutantenphase von ap40 |
| Gesamtlauf Nr. 4 (angehalten, nicht gewertet) | ARCH §19.10, `scratch/korrektur/gesamt4/ABBRUCH.txt` | 2026-11-25 23:12:43 bis 2026-11-26 00:15:55; 21 PASS, dann ap23 FAIL an der Pfadlängengrenze (Verzeichnisname `gesamt4`), angehalten |
| Gesamtlauf Nr. 3 (Vorgeschichte) | ARCH §19.8, `scratch/korrektur/gesamt/ERGEBNIS.md` | 2026-11-25 14:45–17:12; 34/36 PASS im ersten Durchgang, ap50 wie erwartet, ap22 FAIL (Prüfaufbau), Wiederholung PASS |

Je Paket: `tb/<paket>/RESULT.md` (Messwerte), `docs/abweichungen/<paket>.md` (Abweichungen, Dokumentabschnitte, Nachschärfung).

**Lieferstücke** (am Board nichts davon erprobt):

| Stück | Pfad | Kennwerte |
|---|---|---|
| Bitstrom | `tb/ap41/build/out/hnap_libresdr.bit` | 4 045 674 B, sha256 `583fa237…` (SCHLUSSPRÜFUNG P3) |
| Bitstrom für den FPGA-Manager | `tb/ap41/build/out/hnap_libresdr.bit.bin` | 4 045 568 B, sha256 `79b10e90…` |
| Hardware-Export | `tb/ap41/build/out/hnap_libresdr.xsa` | 316 991 B, sha256 `9ab8e074…` |
| Bauzahlen | `tb/ap41/build/out/reports/summary.txt` | `result=bit_ok`, WNS +0,213 ns (`rx_clk`; `clk_fpga_0` +0,338), WHS +0,017 ns, `fail_setup=0`, `fail_hold=0`; Slice-LUT 21 183 / 53 200 = 39,82 % (`reports/impl_utilization.rpt:35`) |
| Frischenachweis | `tb/ap41/build/out/quellen.sha256` | 81 Einträge (§2) |
| ARM-Programme (statisch, armv7-a, EABI5 hard-float) | `sw/build/arm_static/hnap_pl`, `hnapctl`, `iqcap`, `iqplay` | Vitis-gcc 11.2 (`sw/Makefile:80-82`, Version :82); sha256 in SCHLUSSPRÜFUNG P4 |
| Hochlaufskript | `sw/hnap_up.sh` | POSIX; `start -r bs` bzw. `-r ue`, `stopp`; Abbruchkodes 2–10 |
| Anleitung AP-60 | `sw/inbetriebnahme/ANLEITUNG.md` | H0–H12, M1–M7, Abbruchkodes (§3), Formular |
| Werkzeuge AP-60 | `sw/inbetriebnahme/h0_inventur.sh`, `messpunkte.sh`, `uebertrage.sh` | Inventur/Messpunkte nur lesend |
| systemd-Vorlagen | `sw/deploy/hnap-hochlauf@.service`, `sw/deploy/hnap-pl@.service`, `sw/deploy/hnap.env.beispiel` | ohne `[Install]` |
| DT-Fragment (erst nach stabilem `-d mem`) | `sw/dt/hnap_uio.dtsi` | nur mit `dtc` geprüft |
| FIR-Datei (Fremdbaum, nur lesen) | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/AD9361_256kSPS.ftr` | überträgt `uebertrage.sh` |

## 4. Gesamtlauf nach der Korrektur (Schlussprüfung 2)

**Maßgeblich ist Gesamtlauf Nr. 6, gefahren in zwei Teilen** (Eintrag mit Fundstellen je Paket und allen Abweichungen
vom Wortlaut: ARCH §19.10; Rohdaten in `scratch/korrektur/lauf6/`: Teil 1 `gesamtlauf.out`, `run_all.out`,
`verlauf.tsv`; Teil 2 `gesamtlauf_teil2.out`, `run_all_teil2.out`, `verlauf_teil2.tsv`, `ap50_bewertung.txt`,
`ENDE.txt`; aus beiden `logs/<paket>.log`, `logs/zustand_*.txt`, `logs/ap53_k8_hauptbaum.log`):

- **Teil 1:** nach Schlussprüfung 2 (KORREKTURPLAN.md:598) mit den Abweichungen (1)–(3) und (9) aus ARCH §19.10, auf dem Endstand des Hauptbaums nach dem
  Nachtrag zu tb/ap42 und AP-56 und der ersten Begrenzung der Rechenlast (§6). Treiber
  `scratch/korrektur/lauf6/gesamtlauf6.sh` (Kopfkommentar :26-29: warum Nr. 6, :16-24: Unterschiede zu
  Lauf 3; Aufruf :31-35, tatsächlich mit `--slice=hnap.slice`) in der Scope `hnap-gesamtlauf6-0825` (in `hnap.slice`) unter `flock schwer.lock`,
  ohne Terminal, mit `AP50_JOBS=8 AP50_BUILD_JOBS=8`. Frische Kopie `scratch/korrektur/lauf6/tree` (rsync ohne
  `scratch/`, `build/`, `.run_all/`) mit HNAP4PlutoSDR-Kopie als Schwester, beim Start 0 Unterschiede zum Hauptbaum
  (`logs/zustand_vorher.txt`), nicht tiefer als nach Wortlaut (§6, Pfadlängengrenze). **Ein** `run_all.sh`-Aufruf mit
  den 36 Paketen mit Makefile außer ap41 und ap42 in der Stufenreihenfolge des PLAN §2 (aph1 vor ap22, ap27, apm3),
  eine Bahn, nichts abgeräumt. Start 2026-11-26 08:25:48; 29 Pakete in Folge PASS, ap00 … ap40, letztes
  Paketende 10:34:57 (`run_all.out:1-29`). Etwa 2,5 min nach dem Start von ap50 stürzte die
  VM ab (Journal endet 10:37:28, letzte Zeile von `verlauf.tsv` 10:37:27), ohne Speichernot in der VM (MemAvailable
  ab dem Start von ap50 nie unter 24 233 776 kB); kein `ENDE.txt`, kein `GESAMTLAUF6_ENDE`.
- **Zwischen den Teilen:** VM auf 25000 MB verkleinert, Speicher-Volltest bestanden, `hnap.slice` fest auf 18 GB ohne
  `MemoryHigh` und Swap; im Hauptbaum `tb/run_all.sh` (Vorgabewerte, Kommentar) und `docs/abweichungen/ap40.md`
  (Vermerk am Ende von §12) noch einmal geändert und in die Kopie nachgezogen (§6, ARCH §19.10).
- **Teil 2:** Treiber `scratch/korrektur/lauf6/gesamtlauf6b.sh` (Kopfkommentar :2-26, Abweichungen
  :12-20, Aufruf :22-26) in derselben Kopie, Scope `hnap-gesamtlauf6b-1155` in `hnap.slice` (18 GiB),
  mit `AP50_JOBS=4 AP50_BUILD_JOBS=4`. Vorher 14 Unterschiede Kopie/Hauptbaum, nur `tb/<paket>/RESULT.md` aus
  Teil 1 (`logs/zustand_teil2_vorher.txt`); `tree/tb/ap50/build` und `tree/sw/build` des abgebrochenen Versuchs
  gelöscht. **Ein** `run_all.sh`-Aufruf mit `ap00 ap50 ap56 ap51 ap52 ap53 ap54 ap55` – ap00 (Abnahme von
  `run_all.sh`) noch einmal, weil `tb/run_all.sh` geändert war –; danach `ap50_bewertung.py`, Vergleich
  Kopie/Hauptbaum, `make -C tb/ap53 k8` und `quellen.sha256` im Hauptbaum.
- **Zeit:** Teil 1 08:25:48–10:34:57 (2 h 09 min bis zum letzten Paketende), Teil 2 11:55:25 bis
  2026-11-26 12:30:31 (35 min ab `RUN_ALL START` von Teil 2 (`secs=2099`, `gesamtlauf_teil2.out:23`)). Regulär fertig ist ein Lauf nur mit `ENDE.txt` und der letzten Zeile
  `GESAMTLAUF6_TEIL2_ENDE run_all_rc=<n>` in `gesamtlauf_teil2.out` (`gesamtlauf6b.sh:118-119`); eine inaktive
  Scope ohne `ENDE.txt` heißt abgebrochen (zuerst `journalctl -u systemd-oomd | grep Killed`; nach einem Absturz der VM
  endet die Mitschrift mitten im Lauf und `journalctl --list-boots` zeigt einen Neustart – so Lauf 5 und Teil 1).
  Hier: `ENDE.txt` = `2026-11-26 12:30:31`, letzte Zeile `GESAMTLAUF6_TEIL2_ENDE run_all_rc=1` (`gesamtlauf_teil2.out:31`), Scope `hnap-gesamtlauf6b-1155.scope` nicht aktiv.
- **Verlust:** das Protokoll von ap00 aus Teil 1 (`logs/ap00.log`) hat die Wiederholung in Teil 2 überschrieben;
  Beleg für ap00 in Teil 1 sind nur `run_all.out:1` und `gesamtlauf.out:12`.
- **Erwartet** (KORREKTURPLAN.md:598): alle PASS außer ap50, dafür `ap50_bewertung.py` PASS (genau K2b nicht erfüllt,
  49 Prüfungen).

| Teil | Paket | Ergebnis | s | | Teil | Paket | Ergebnis | s |
|---:|---|---|---:|---|---:|---|---|---:|
| 1 | ap00 | PASS | 35 | | 1 | ap21 | PASS | 163 |
| 1 | ap01 | PASS | 101 | | 1 | ap22 | PASS | 408 |
| 1 | apm1 | PASS | 39 | | 1 | ap23 | PASS | 281 |
| 1 | apm2 | PASS | 66 | | 1 | ap24 | PASS | 434 |
| 1 | aph1 | PASS | 42 | | 1 | ap25 | PASS | 283 |
| 1 | apm3 | PASS | 166 | | 1 | ap26 | PASS | 87 |
| 1 | ap10 | PASS | 114 | | 1 | ap27 | PASS | 1263 |
| 1 | ap11 | PASS | 133 | | 1 | ap28 | PASS | 489 |
| 1 | ap12 | PASS | 65 | | 1 | ap32 | PASS | 100 |
| 1 | ap13 | PASS | 64 | | 1 | ap40 | PASS | 1451 |
| 1 | ap14 | PASS | 323 | | 1 | ap50 (Versuch) | kein Ergebnis (Absturz der VM) | – |
| 1 | ap15 | PASS | 75 | | 2 | ap00 (Wiederholung) | PASS | 34 |
| 1 | ap16 | PASS | 479 | | 2 | ap50 | **FAIL** (rc 2, erwartet) | 1597 |
| 1 | ap17 | PASS | 159 | | 2 | ap56 | PASS | 62 |
| 1 | ap18 | PASS | 124 | | 2 | ap51 | PASS | 50 |
| 1 | ap19 | PASS | 274 | | 2 | ap52 | PASS | 119 |
| 1 | ap30 | PASS | 51 | | 2 | ap53 | PASS | 54 |
| 1 | ap31 | PASS | 156 | | 2 | ap54 | PASS | 110 |
| 1 | ap20 | PASS | 324 | | 2 | ap55 | PASS | 73 |
| – | ap53 K8 (Hauptbaum, nach Teil 2) | erst **FAIL** (Exit 2), nach Wiederherstellung von 16 leeren Verzeichnissen PASS (Exit 0) | – | | | | | |

- **Zahl:** Teil 1: von 36 aufgerufenen Paketen 29 beendet, alle PASS, 0 FAIL (`run_all.out:1-29`; keine `HNAP_RUN_ALL`-Zeile); ap50 ohne Ergebnis (Absturz der VM etwa 2,5 min nach seinem Start), ap56, ap51 … ap55 nicht begonnen; Teil 2: 8 von 8 gelaufen (ap00 als Wiederholung), 7 PASS, 1 FAIL (ap50); `HNAP_RUN_ALL failed=1 of 8` (`run_all_teil2.out:9`). Zusammen 36 verschiedene Pakete mit Ergebnis, ap00 zweimal. Erwartung von Schlussprüfung 2: in der Summe beider Teile erfüllt (alle 36 Pakete außer ap50 PASS, ap00 auch in der Wiederholung, `ap50_bewertung.py` PASS); dass der Lauf in zwei Teilen lief, ist in den Abweichungen vom Wortlaut offengelegt.
- **ap50:** `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json` (`lauf6/ap50_bewertung.txt`; `gesamtlauf_teil2.out:25`). Seit der Nutzerentscheidung vom 2026-11-26 gilt für die BS-Rolle K2c und AP-50 als abgenommen; die Prüfskripte sind nicht umgestellt (§5a).
- **Kopie, Hauptbaum, Rechner:** nach Teil 2 16 Unterschiede Kopie/Hauptbaum, alle `tb/<paket>/RESULT.md`, die der Lauf in der Kopie neu geschrieben hat (die 14 aus Teil 1, dazu ap50 und ap52; erwartet, kein abgenommenes `RESULT.md` des Hauptbaums ist berührt), sonst gleich (`gesamtlauf_teil2.out:26`); `quellen.sha256` am Ende
  rc 0 (`gesamtlauf_teil2.out:29`); systemd-oomd und Kernel seit dem Start von Teil 1: systemd-oomd: kein „Killed“; Kernel: OOM-Meldungen nur von den zwei absichtlichen Grenzproben in `hnap.slice` außerhalb des Laufs (11:37:39 und 12:32:58, je `python3 invoked oom-killer` mit `constraint=CONSTRAINT_MEMCG`; `scratch/speichertest/grenze.log`), keine während Teil 1 oder Teil 2 (`journalctl -u systemd-oomd` und `journalctl _TRANSPORT=kernel --since "2026-11-26 08:25"`); `hnap.slice` am Ende
  von Teil 2: `memory.peak` 19 327 352 832 B und `memory.events` low 0, high 12410, max 35, oom 1, oom_kill 1 (`gesamtlauf_teil2.out:24`) sind Zählerstände der Slice seit ihrem Anlegen um 11:20, nicht des Laufs: sie stammen aus den Speicherproben davor (Drosselung an der damaligen Schwelle `MemoryHigh` 6 GB, Grenzprobe um 11:37 mit dem einen `oom_kill`); `memory.high` stand in Teil 2 auf `max`, und der Kernel meldet in Teil 2 keinen Kill. Teil 2 selbst hat die Grenze nicht erreicht (Messreihe). Freier Platz beim Start von Teil 1 44 176 712 kB, von Teil 2 31 917 696 kB, kleinster Wert an den
  Paketenden 31 390 480 kB (12:30:24, nach ap55, Teil 2), am Ende 31 390 160 kB (`gesamtlauf_teil2.out:30`).
- **Abweichungen vom Wortlaut** (vollständig in ARCH §19.10): zwei `run_all.sh`-Aufrufe statt einem; ap00 zweimal
  (Protokoll von Teil 1 überschrieben); Teil 2 mit `AP50_JOBS=4 AP50_BUILD_JOBS=4` statt 8/8; zwei Dateien zwischen
  den Teilen geändert und nachgezogen; Bauordner des abgebrochenen ap50-Versuchs vor Teil 2 gelöscht; Treiberskripte
  statt des bloßen Aufrufs; Lauf in `hnap.slice` (Grenzwerte in Teil 1 nicht protokolliert); Zielverzeichnis `lauf6/`; Reihenfolge von Schlussprüfung 1 nicht eingehalten; Korrekturplan während Teil 2 ergänzt (zweiter Nachtrag); Nachprüfung k8 erst im zweiten Aufruf bestanden.
- **Nicht belegt:** der Bitstrom (ap41/ap42 nicht im Lauf; Frische über `quellen.sha256` und `make -C tb/ap42 all` im
  Hauptbaum); der Übertragungsteil von ap55 mit Erzeugnissen der Kopie (er nimmt die des Hauptbaums); die
  Dokumentänderungen des Nachtrags (die Kopie ist älter; nur ap31 liest ein Dokument, ARCH §8, das der Nachtrag nicht
  berührt) – den Endstand belegen die Abschlussläufe im Hauptbaum (Nachtrag in `scratch/korrektur/schluss/ABSCHLUSS.md`);
  ein ununterbrochener Lauf auf genau einem Stand (auf dem Stand von Teil 2 ist nur ap00 wiederholt).

**Abgebrochen: Lauf 5** (`scratch/korrektur/lauf5/`, Start 2026-11-26 00:16:34, Treiber `gesamtlauf5.sh`;
`ABBRUCH.txt` dort, ARCH §19.10): 28 Pakete PASS (ap00 … ap32, zuletzt 02:02:05), dann stürzte die VM um
02:22 in der Mutantenphase von ap40 ab (12 Mutanten gleichzeitig, je `verilator --build -j 16`); kein `ENDE.txt`,
ap50 … ap55 nicht gelaufen. Der Lauf zählt nicht; Folge ist die Begrenzung der Rechenlast (§6).

**Angehalten: Lauf 4** (`scratch/korrektur/gesamt4/`, Start 2026-11-25 23:12:43; `ABBRUCH.txt` dort, ARCH §19.10):
21 Pakete PASS, dann ap23 FAIL rc=2 (00:14:03), weil ein Protokollpfad der Mutantenphase in `gesamt4/tree` 129 Zeichen
hatte und `tb/ap23/tb_ap23.v:73-75` nur 128 hält (nach Wortlaut genau 128); die Scope wurde um 00:15:55 angehalten.
In diesem Verzeichnis hätte auch eine Wiederholung nicht bestanden; die 21 PASS zählen nicht.

**Vorgeschichte: Lauf 3** (2026-11-25 14:45:03–17:12:16, `scratch/korrektur/gesamt/ERGEBNIS.md`, ARCH §19.8): bestand
nur mit Vermerken – ap22 scheiterte im ersten Durchgang an `K0 c_empfaenger_vorhanden`, weil der Kopie
`ref/build/harness/hnap_vecdump` fehlte und ap22 vor aph1 lief (Wiederholung allein PASS 384/384); zwei Bahnen
gleichzeitig, paketweises Abräumen (Platte damals 97 % voll), Kopie vom Stand vor der Dokumentkonsolidierung; ap50 wie
erwartet (`AP50_BEWERTUNG PASS`); `make -C tb/ap53 k8` endete nach dem AP-50-Neulauf am Ende von Lauf 3 mit Exit 0; am 2026-11-26 um 12:30:31 scheiterte er (Exit 2, in `scratch/ap53/tree` fehlten 16 leere Verzeichnisse) und besteht seit deren Wiederherstellung wieder (12:31:47; ARCH §19.10).
Die Anläufe 08:30 und 13:32 hatte systemd-oomd beendet (§6).

**Dauerzustand:** `tb/run_all.sh` meldet ap50 weiter als FAIL (K2b im Wortlaut; seit dem 2026-11-26 gilt K2c als Kriterium, die Prüfskripte sind aber nicht umgestellt, §5a);
erwartet, wenn `python3 scratch/korrektur/ap50_bewertung.py <baum>/tb/ap50/build/summary.json` PASS meldet.

## 5. Was offen ist

### 5a. Entscheidungen des Nutzers (gesetzte Vorgabe gilt, bis er anders entscheidet)

| Frage | gesetzte Vorgabe | Quelle |
|---|---|---|
| AP-50 K2b für die BS-Rolle auf den Ersatzbezug K2c umstellen? | **entschieden am 2026-11-26: ja, K2c gilt, AP-50 gilt als abgenommen** – nur als Entscheidung; die Prüfskripte bleiben, `make -C tb/ap50 all` weiter Exit ≠ 0 (erwartet) | Nutzer 2026-11-26; KORREKTURPLAN.md (Nachtrag am Ende); PLAN AP-50 |
| Board, Zeitfenster, Zustimmung für AP-60 (docs/11 C5) | kein Termin; Vorschlag Board 1, Endstufe abgeklemmt, TETRA nur angehalten | :567-569 |
| TX1-Startpegel von `hnap_up.sh` | −60 dB, schrittweise erhöhen | :570-572 |
| PTT-Ausgang G15 im Zustand „aus“ | konstant 0 (`PTT_EXT_G15 = 0`) | :573-575 |
| `lost_hold`-Patch (ARCH §16.2 Nr. 28) mit AP-42 bündeln? | nein, vor AP-61 eigenes RTL-Paket (dann zweiter Board-Bau) | :576-578 |
| Lizenz des HNAP-FPGA-Teils (§16.2 Nr. 9) | offen, keine Veröffentlichung | :579-581 |
| hz12-Firmware als Gegenstelle mit Original-HNAP (C7) | nicht verfolgt; Gegenstelle = zweites LibreSDR | :582-584 |
| VCXO-Wert je Board | Board 1 `--vcxo 141`, Board 2 ohne (TCXO) | :585-587 |
| Umfang ARCH §16.2 Nr. 10/12/17/19/33 als eigene Pakete? | nein (betrifft AP-61 bzw. Doku); bei Ja Welle W4 ohne RTL-Änderung | :588-590 |
| `rtl/hnap_rx_top.v` entfernen? | behalten; `board/scripts/build_hw.tcl` schließt sie aus | :591-593 |
| E1–E3: systemd-Automatismen gegen TETRA bzw. fürs Dämpfen | nicht umgesetzt; Handanweisung der ANLEITUNG | `docs/abweichungen/ap55.md` §9; ARCH §16.2 Nr. 48 |
| `-Wextra` als harte Schranke im ARM-Bau | nicht umgesetzt (heute 0 Meldungen) | ARCH §16.2 Nr. 49 |
| Aufräumen von `scratch/` | nur auf Wunsch, mit `gio trash` (§9) | KORREKTURPLAN.md:607 |
| Genügt für MK der Gesamtlauf Nr. 6 in zwei Aufrufen (Absturz der VM zwischen ap40 und ap50)? | Vorgabe der steuernden Sitzung: ja, MK als erreicht geführt, mit Vermerk und vorbehaltlich der Abschlussläufe; vom Nutzer nicht bestätigt. Bei Nein: Lauf ohne Unterbrechung wiederholen (rund 3 h) | ARCH §19.10; PLAN §5 |

### 5b. Nur am Gerät (AP-60/AP-61; ARCH §16.1, PLAN AP-60/AP-61)

Ablauf: `sw/inbetriebnahme/ANLEITUNG.md` §1 (Voraussetzungen, :22-53), dann H0–H12 (Abbruchkodes §3, Messpunkte
M1–M7 §4). Wichtigste Risiken:
- **HF-Aufbau** (ANLEITUNG.md:38-41, vor H0): externe 10-W-Endstufe abklemmen; TX1 (J5) des einen zu RX1 (J4) des
  anderen Boards, für den Rückweg ebenso, nur über Kabel mit Dämpfungsgliedern von mindestens 60 dB; ohne Kabel nur
  mit Rufzeichen und Lizenz senden (70 cm); ein SDR zur Beobachtung auf 439,7 MHz (DL) und 434,9 MHz (UL). Regel
  ANLEITUNG.md:327: Endstufe abgeklemmt, TX1 beginnt bei −60 dB, TX2 bleibt auf −89 dB.
- **Frequenzablage/VCXO:** Board 1 lag ohne Abgleich bei etwa −14 ppm ≈ −6 kHz, Fangbereich ±1,6 kHz (docs/11:99-100);
  DAC5311-Wirkung über H18/F19/F20 nur für TETRA belegt (M5; ARCH §16.1 Nr. 36).
- **AD9361-FIR bei 2,048 MS/s** auf diesem Board nie betrieben (docs/11 R4; M3; ARCH §16.1 Nr. 40).
- **LO-Restträger des UE auf Bin 0 der BS** (docs/11 R10, M4 in AP-61); danach Entscheidung über PTT an G15.
- **UIO/DT/IRQ unerprobt** (docs/11 R7); bis dahin `-d mem` (ANLEITUNG.md §6).
- **Probelauf der statischen Programme** (kein `qemu-arm`; gehört in H0/H1, ARCH §16.1 Nr. 39); ADI-Rücklesewerte und
  DAC-Gatter `0x405C` am HNAP-Bitstrom (Nr. 37); Laden über den FPGA-Manager (Nr. 36).
- **`tetra-web` zuerst anhalten**, TETRA nie deaktivieren (ANLEITUNG.md:27-37). **Rückweg = H12** (ANLEITUNG.md:239-256):
  erst `b systemctl stop hnap-hochlauf@bs` (dämpft: zuerst `hnap-pl@bs`, dann ExecStop = `hnap_up.sh stopp`), dann
  `b reboot`; war der Start gescheitert (Einheit `failed`, kein ExecStop), vorher `b /root/hnap/hnap_up.sh stopp` und
  `b systemctl reset-failed hnap-hochlauf@bs`. Beenden nur mit `systemctl stop`, nie `kill -9`: SIGKILL lässt das
  Sendebit stehen, danach immer `hnap_up.sh stopp` (ANLEITUNG.md:316-317). Endet `hnap_pl` mit Kode 0, 1 oder 2, ist
  der Sender **nicht** gedämpft: sofort H12 (ANLEITUNG.md:229-237).
- **„Sender aus“ nur in Software:** bei SIGTERM während eines TX-LO-Schreibvorgangs kommt „Sender aus“ um dessen
  Restdauer später, am Gerät bis etwa 1,4 s (ARCH §16.1 Nr. 38, :1807-1811); der Taktwächter wirkt nur, solange
  `hnap_pl` läuft, und erst nach bis zu 100 ms – ein hartes RTL-Sendetor fehlt (ARCH §16.2 Nr. 46, :1915-1918).

### 5c. Zurückgestellte RTL-/Simulationspunkte (ARCH §16.2; Grund je Punkt dort)

| Nr. | Punkt | warum zurückgestellt |
|---|---|---|
| 42 | Sync-Ereignis-Paket type 7 wird nicht erzeugt | RTL-Änderung, Neuabnahme AP-28/40/41/50; AP-60 braucht es nicht |
| 43 | `COMPAT` Bit 2 `ue_no_clear`, Bit 8 `dl_blank_idle` ohne Wirkung | RTL-Änderung, Neuabnahme der Sendekette |
| 47 | SLVERR bei Zeitüberschreitung (docs/11 R11) | RTL-Änderung mit Board-Bau; Schutz in `hnapctl` (Exit 3) |
| 28 | `lost_hold` der Zeitbasis | Nutzervorgabe: vor AP-61, zweiter Board-Bau |
| 29, 30 | TRACE ohne Abgriffe; `ERR_STATUS` ohne Bits für TX-FIFO-Überlauf/RX-Sättigung | reine Diagnose bzw. alle 8 Bits belegt; Portänderung bzw. YAML/Register/Board-Bau |
| 46 | hartes RTL-Sendetor am Takt (docs/11 C6) | 100-MHz-Pfad; stattdessen Software-Taktwächter in `hnap_pl` |
| 16, 31, 34 | lineares `SYNC_THR`; `rst_sr` mit asynchronem Preset (REQP-1839/1840); RXRING-Überlauf nicht erkennbar | Umrechnung exakt; ohne Funktionsfolge; RTL-Grenze, Werkzeuge bleiben innerhalb |
| 44, 45, 51 | `rtl/rom/.Xil/` durch tb/ap32; `summary.txt`-Schlüssel `lut`; Zeilenangabe im R9-Kommentar | erst bei der nächsten Bearbeitung von AP-32 bzw. beim nächsten Board-Bau |
| 50, 52 | kleine Prüflücken der Nachschärfung (kein Kriterium unerfüllt); Prüfungen lesen Arbeitskopien unter `scratch/` | ohne Gerät schließbar bzw. beim Aufräumen beachten (§9) |
| 54 | Pfadlängengrenze der Testbenches: Dateinamen höchstens 128 Zeichen in tb/ap17, ap20, ap22, ap23, ap24 (§6) | Testbenches abgenommener Pakete außerhalb aller Schreibbereiche des Korrekturplans; im Hauptbaum rund 30 Zeichen kürzer; Baumkopien nicht tiefer als `scratch/korrektur/gesamt/tree` |

## 6. Bekannte Abweichungen und Fallstricke

**Rechner und Last**
- **systemd-oomd beendet bei Speicherdruck ganze cgroups.** Ubuntu-Vorgabe für `user@.service`
  (`/usr/lib/systemd/system/user@.service.d/10-oomd-user-service-defaults.conf`): `ManagedOOMMemoryPressure=kill`,
  `ManagedOOMMemoryPressureLimit=50%` (nachsehen: `systemctl cat user@1000.service | grep ManagedOOM`); ist die Grenze
  länger als `DefaultMemoryPressureDurationSec=20s` (`/usr/lib/systemd/oomd.conf.d/10-oomd-defaults.conf`) überschritten,
  bekommen alle Prozesse einer Blatt-cgroup darunter SIGKILL (systemd-oomd.service(8): Kandidaten sind nur Nachfahren
  und nur Blatt-cgroups). Am 2026-11-25 traf es zweimal die Scope des Terminal-Tabs und damit Sitzung, Agenten
  und Gesamtlauf (`journalctl -u systemd-oomd --since 2026-11-25 | grep Killed`: 08:35:06 bei 87,45 %, 14:07:33 bei
  83,68 %). Folgerung: schwere Läufe (Gesamtlauf, AP-40, AP-50, Vivado) nie als Kind der Sitzung, sondern einzeln,
  unter der Sperre (ARCH §19.1, ARCHITEKTUR.md:2203-2204) und in eigener cgroup ohne Terminal:
  `cd /home/kevin/claude-ralph/hnap/fpga && GIT_OPTIONAL_LOCKS=0 AP50_JOBS=4 AP50_BUILD_JOBS=4 setsid nice -n 10 systemd-run --user --scope --quiet --collect --slice=hnap.slice --unit=hnap-<name>-<hhmm> flock /home/kevin/claude-ralph/hnap/fpga/scratch/korrektur/schwer.lock <befehl> > <datei> 2>&1 < /dev/null &`
  (Vorlage `scratch/korrektur/gesamt/gesamtlauf.sh:5-7,36-38`; seit dem 2026-11-26 mit
  `--slice=hnap.slice` und `AP50_JOBS`/`AP50_BUILD_JOBS` höchstens 4; Regeln in
  `/home/kevin/claude-ralph/hnap/CLAUDE.md`, Abschnitt „Rechenlast“ (Builds × `-j` höchstens 16 Compiler), dazu die Sperre
  `/home/kevin/claude-ralph/hnap/.claude/hooks/schwere-laeufe.sh` (je Befehl `-j` ≤ 6, `AP*_JOBS` ≤ 4); Gesamtlauf Nr. 6, Teil 2:
  `scratch/korrektur/lauf6/gesamtlauf6b.sh:22-26`). Hält ein anderer Lauf die Sperre (etwa ein Gesamtlauf bis zu seinem Ende), wartet
  `flock`; ohne Sperre endet `tb/ap52` sofort mit Exit 2 (`tb/ap52/Makefile:3-8`). **Ausnahme AP-50:** als
  `systemd-run --user --scope --quiet --collect --slice=hnap.slice -- scratch/korrektur/ap50_lauf.sh ZIEL` (nach `overlay.sh`), **ohne** äußeres `flock`: das Skript sperrt selbst, legt sich aber nicht selbst in die Slice und
  setzt `GIT_OPTIONAL_LOCKS=0 AP50_JOBS=8 AP50_BUILD_JOBS=8` selbst (`ap50_lauf.sh:6-7,20,36`; **offen:**
  8/8 liegt über der Schranke der Sperre (4), die Skriptinhalte nicht sieht; tb/ap56 prüft genau 8/8 (`tb/ap56/run_ap56.py:786-794`), deshalb nicht
  angepasst – Skript und Prüfung gemeinsam auf 4/4 ändern (CLAUDE.md); Teil 1 von Lauf 6 lief mit 8/8, als die VM zu Beginn von ap50 abstürzte); unter einem äußeren
  `flock` wartete es ewig auf die eigene Sperre (`gesamtlauf.sh:25-30`). Dasselbe gilt für `scratch/ap53/lauf_ap50.sh`
  (ruft `ap50_lauf.sh`, :37). Die eigene Scope trennt den Lauf nur von der Sitzung; unter `user@1000.service` bleibt sie
  selbst ein Kandidat für systemd-oomd (Exit 137). Läufe über mehrere Pakete deshalb mit je einer Scope je Paket wie
  `run_pkg` (`scratch/korrektur/gesamt/gesamtlauf.sh:126-163`, Aufruf :144-146), damit ein Abbruch nur ein Paket trifft (Gesamtlauf Nr. 6 lief in zwei `run_all.sh`-Aufrufen, je in einer Scope in `hnap.slice`, §4); nie mehrere schwere
  Dinge zugleich; kleine Läufe mit `nice -n 10 systemd-run --user --scope --quiet --collect --slice=hnap.slice -- <befehl>` (Exit 137 = von
  außen beendet).
  Wenn das Fenster verschwunden ist: `journalctl -u systemd-oomd | grep Killed`.
- **tb/ap40 erzeugt die größte Last:** 13 RTL-Mutanten (`tb/ap40/run_ap40.py:203-235`). Bis zum 2026-11-26
  baute es bis zu 12 gleichzeitig (`ThreadPoolExecutor(min(JOBS, 12))`), jeden mit `verilator --build -j 16`; am
  2026-11-25 um 14:07 war das die Last direkt vor dem Abbruch durch systemd-oomd
  (`scratch/korrektur/gesamt/gesamtlauf.sh:42-43`), am 2026-11-26 um 02:22 stürzte in dieser Phase die VM ab (Lauf 5,
  `scratch/korrektur/lauf5/ABBRUCH.txt`). Seitdem höchstens 4 gleichzeitig (`min(JOBS, 4)`,
  `tb/ap40/run_ap40.py:270`) mit `-j 4` (`tb/ap40/build.sh:8`), also 16 Compiler – so in CLAUDE.md zugelassen, gemessen bis 12,6 GB in der Slice (Lauf 6, Teil 1); keine Prüfung geändert
  (`docs/abweichungen/ap40.md` §12). Im dritten Anlauf lief ap40 in Bahn B neben Bahn A durch (PASS, 1823 s,
  `scratch/korrektur/gesamt/gesamtlauf.out`), in Teil 1 von Lauf 6 allein und begrenzt (PASS,
  1451 s).
- **Speichergrenze `hnap.slice` (seit 2026-11-26):** `tb/run_all.sh` legt jeden Lauf in die cgroup `hnap.slice`
  (`tb/run_all.sh:19-35`), fest in `~/.config/systemd/user/hnap.slice`: `MemoryMax=18G`, kein `MemoryHigh`,
  kein Swap. Wird ein Lauf zu groß, beendet der Kernel Prozesse dieses Laufs (Exit 137), nicht die VM.
  `HNAP_OHNE_GRENZE`, `HNAP_MEM_MAX`, `HNAP_MEM_HIGH` nicht setzen (CLAUDE.md). Die VM hat seit dem 2026-11-26
  25000 MB (im Gast 24 437 MB), der Rechner darunter 32 GB; Volltest `scratch/speichertest/vollast.log`. Am
  2026-11-26 um 10:37 stürzte die VM ein zweites Mal ab (Teil 1 von Lauf 6, zu Beginn von ap50), ohne Speichernot in
  der VM (ARCH §19.10); die Ursache ist nicht geklärt.

**Bäume, Läufe, Prüfungen**
- **`make clean` im Wurzel-Makefile** ruft `clean` in jedem Paket auf (`Makefile:40-41`) und löscht damit
  `tb/ap41/build/` samt Lieferbitstrom; `make -C sw clean` löscht `sw/build/` samt `arm_static`. Nicht benutzen.
- **`make test` bzw. `tb/run_all.sh` ohne Paketliste** fährt alle 38 Pakete, auch ap41 (Vivado-Neubau überschreibt
  `tb/ap41/build/out/` und `tb/ap41/RESULT.md`), ap50 (18–23 min, Exit ≠ 0) und ap52 (ohne `schwer.lock` sofort
  Exit 2, `tb/ap52/Makefile:4-8`). Gesamtläufe nur in einer Baumkopie mit Paketliste ohne ap41/ap42 (Rezept
  KORREKTURPLAN.md:598, HNAP4PlutoSDR als Schwester der Kopie) – sonst überschreibt der Lauf abgenommene `RESULT.md` und
  den K2b-Bezug `tb/ap50/RESULT.md:149`. Der Kopie fehlt `ref/build/`: aph1 vor ap22, ap27 und apm3 fahren (Stufenreihenfolge wie in Gesamtlauf
  Nr. 6, §4).
- **Pfadlängengrenze der Testbenches (ARCH §16.2 Nr. 54):** tb/ap17, ap20, ap22, ap23 und ap24 halten
  Dateinamen in höchstens 128 Zeichen (etwa `tb/ap23/tb_ap23.v:73-75`); ein längerer Pfad wird abgeschnitten,
  `$fopen` scheitert und das Paket mit ihm – so ap23 in Lauf 4 in `scratch/korrektur/gesamt4/tree`
  (längster Protokollpfad 129 Zeichen; nach Wortlaut 128, im Hauptbaum 98). **Regel für Baumkopien:** nicht
  tiefer als `scratch/korrektur/gesamt/tree` (`…/scratch/korrektur/gesamt/tree/tb` = 67 Zeichen); die Treiber
  von Lauf 5 und Lauf 6 prüfen das vor dem Start (`scratch/korrektur/lauf6/gesamtlauf6.sh:58-60`).
- **`make -C tb/ap50 all`** endet wegen K2b weiter immer mit Exit ≠ 0 (auch nach der Entscheidung für K2c vom 2026-11-26; die Prüfskripte sind nicht umgestellt); bewertet wird mit `scratch/korrektur/ap50_bewertung.py`.
  AP-50-Läufe nur über `scratch/korrektur/overlay.sh` und `scratch/korrektur/ap50_lauf.sh` (unter `schwer.lock`);
  `overlay.sh` nimmt seit dem Nachtrag ein ZIEL nur unterhalb von `scratch/` an, nicht `scratch/korrektur`
  selbst, `basis/` oder `scratch/korrektur/gesamt*` (ARCH §19.10).
- **`make -C tb/ap53 all`** baut `sw/build/arm_static/` mit `make -B` neu und legt die Overlay-Kopie `scratch/ap53/k6`
  (~720 MB) an (`tb/ap53/Makefile:3-7`). `make -C tb/ap53 k8` endete bis zum AP-50-Neulauf am Ende von Lauf 3 mit
  Exit 2 und danach mit Exit 0 (5/5; §4, ARCH §16.2 Nr. 50); am 2026-11-26 einmal Exit 2 nach dem Aufräumen der Platte, seit der Wiederherstellung von 16 leeren Verzeichnissen in `scratch/ap53/tree` wieder Exit 0 (ARCH §19.10).
- **`make -C tb/ap42 all` (Schlussprüfung 3) endete nach dem Nachtrag wieder mit Exit 0** (`checks=71 failed=0`;
  Läufe 21:28:26 und 21:37:25, `scratch/ap42/nachtrag/ap42_all_4.log`, `ap42_all_ende3.log`; Nachkontrolle 23:04).
  S7 `s7_nur_erlaubte` (`tb/ap42/run_ap42.py` `s7_teile` :818-838, `s7_auswerten` :847-897) verlangt, dass jede Datei
  außerhalb von `scratch/`, die neuer als `scratch/korrektur/beginn.merker` ist, im Schreibbereich eines
  Korrekturpakets **oder** im Schreibbereich der Schlusskonsolidierung liegt (`final_writes` in
  `scratch/korrektur/korrekturplan.json`; elf Einträge nach KORREKTURPLAN.md:644-661: die vier Dokumente,
  `UEBERGABE.md`, `BERICHT.md`, `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`, `tb/ap01/build/`,
  `docs/abweichungen/ap01.md`, `tb/ap31/build/`; seit dem zweiten Nachtrag vom 2026-11-26 16, dazu
  `tb/ap40/build.sh`, `tb/ap40/run_ap40.py`, `tb/run_all.sh`, `docs/abweichungen/ap40.md`, `tb/ap00/build/`,
  KORREKTURPLAN.md:663-682); `tb/ap56` W7b prüft dasselbe in `make all` hart, und zwar im Hauptbaum, auch wenn tb/ap56
  in einer Baumkopie läuft (`tb/ap56/run_ap56.py` `F`, `w7b`). Jede andere Datei außerhalb von `scratch/` – auch eine
  Sicherungskopie wie `docs/ARCHITEKTUR.md.bak` oder `UEBERGABE.md.orig` neben den Dokumenten – lässt beide scheitern
  (§10 Nr. 7). Bis zum Nachtrag endete der Lauf seit der Dokumentkonsolidierung mit Exit 2 (nur S7, 978 Dateien aus der
  Dokumentkette; ARCH §19.7). Den Lauf auf dem Endstand nach dem zweiten Nachtrag nennt der Nachtrag in
  `scratch/korrektur/schluss/ABSCHLUSS.md` (Endkontrolle).
- `scratch/abnahme_konsol/vergleich_nachher.sh` **nie ausführen** (Zeile 4 überschreibt `sha_quellen_nach.txt`, den Bezug
  aller Korrekturpakete). `GIT_OPTIONAL_LOCKS=0` für Läufe mit `git status` in Fremdbäumen (`tb/ap41/run_ap41.py:61`; alle Fundstellen §8).
- `tb/ap32` schreibt `rtl/rom/.Xil/` (12 MB, bleibt liegen, ARCH §16.2 Nr. 44); `tb/ap41/__pycache__/ap41_report.cpython-312.pyc`
  ist veraltet und wird beim nächsten `make -C tb/ap41 …` neu geschrieben (ARCH §19.7 Hinweis 1).

**Dokumente**
- **Zeilenangaben** `docs/11:NNN`, `ARCHITEKTUR.md:NNN`, `IMPLEMENTIERUNGSPLAN.md:NNN`, `docs/07…:NNN` in Paketdateien,
  Korrekturplan und Quelltextkommentaren (auch unter `board/`) meinen die Fassungen in `scratch/korrektur/schluss/vorher/`;
  Umrechnung für docs/11 im Statusblock (docs/11:10-15), Hinweis in ARCH :66-71. Abschnittsnummern gelten unverändert.
- `summary.txt` `lut=25879` zählt LUT-Primitive, maßgeblich sind 21 183 Slice-LUTs (ARCH §16.2 Nr. 45); „599 Endpunkte“
  in `tb/ap41/RESULT.md:79,324` und `docs/abweichungen/ap41.md:120,156` sind 599 Übergänge (ARCH §19.6 H1).
- `X5_late_b.chk` (leer, Prüfbefund A3) liegt im Papierkorb; `scratch/korrektur/sha_ende.txt:4709` führt sie noch.

**DSP (Stufe 1, weiter gültig)**
- Sendeformat normativ `FMT_M1` (TX-Zelle s20.8, Drehfaktoren s20.18), I12 in höchstens 0,047 % verschieden (ARCH :754,
  :830); Interleaver-Tabelle ist die Vorwärtsabbildung `out[tab[i]] = in[i]` (ARCH :140-142); CRC ist liquids
  Nicht-Standard-CRC (ARCH :1617); 256-QAM-Nachbartabelle aus der Referenz übernehmen (ARCH :1623).
- Referenz-Softbits tragen an ungeschriebenen Positionen alten Heap-Inhalt (ARCH §17.2 W11, PLAN §1 Regel 7); QPSK-Softbits
  gegen Float-Vektoren in 0,225 % um 1 LSB verschieden (`tb/ap18/RESULT.md:56`); bei negativem CFO weicht `R` bis 1,66e-3
  ab (Raster `nco_crcf_constrain`, bewusst nicht nachgebildet, ARCH :1628); Latenzen CORDIC 24/26 statt Schätzung
  (ARCH §17.1); RX-FFT mit Blockexponent je Fenster (ARCH :743); `xvlog` ist Pflicht im Lint (PLAN §1 Regel 4).

## 7. So geht es weiter

**(i) Am Gerät:** TETRA-V2 läuft produktiv auf beiden Boards (ANLEITUNG.md:24-26); Voraussetzung sind ausdrückliche
Zustimmung des Nutzers und ein Zeitfenster (§5a). Erster Schritt ist ANLEITUNG.md §1 Nr. 1–5 (:22-50): Board,
Zeitfenster und Zustimmung; TETRA anhalten, nicht deaktivieren – erst `systemctl stop tetra-web`, dann
`systemctl stop tetra-bsd tetra-telefon tetra-hochlauf` (:27-28); die externe 10-W-Endstufe abklemmen; TX1→RX1 nur
über ein Kabel mit mindestens 60 dB Dämpfung, ohne Kabel nur mit Rufzeichen und Lizenz (70 cm) (:38-40); ein SDR auf
439,7/434,9 MHz (:41); Passwort nur in der Umgebung `SSHPASS` (:42-49, dort auch die Hilfsfunktion `b`). Danach H0, die
Inventur liest nur und legt am Board nichts an: `b 'sh -s' < sw/inbetriebnahme/h0_inventur.sh`. Danach H1–H12 strikt
nach der Anleitung; jeder Abbruch führt über H12 zurück (§5b).

**(ii) Im frischen Fenster** (Claude Code in `/home/kevin/claude-ralph/hnap`, Sitzung mit Fable starten):

> Lies `/home/kevin/claude-ralph/hnap/fpga/UEBERGABE.md` vollständig und halte dich an deren §10. Die Korrekturrunde
> ist abgeschlossen und im Nachtrag vom 2026-11-25/26 nachgezogen: Gesamtlauf Nr. 6 (in zwei Teilen nach zwei
> Abstürzen der VM) ist ausgewertet und eingetragen (§4, ARCH §19.10), die Abschlussläufe stehen im Nachtrag am Ende
> von `scratch/korrektur/schluss/ABSCHLUSS.md`, der Bezug für künftige Änderungen ist `scratch/korrektur/sha_nach_nachtrag.txt`. Halte
> dich bei jeder Rechenlast an `/home/kevin/claude-ralph/hnap/CLAUDE.md`.
> Prüfe zuerst den Stand mit den Befehlen aus §8 (nur die Zeilen der Tabelle, im Hauptbaum, jede in eigener Scope mit
> `nice -n 10` in `hnap.slice`) und vergleiche mit dem Nachtrag in ABSCHLUSS.md. Lege mir dann die offenen
> Entscheidungen aus §5a einzeln mit der gesetzten Vorgabe vor und warte auf meine Antworten; bei Ja zum Umfang plane eine Welle für ARCH §16.2 Nr. 10/12/17/19/33 ohne RTL-Änderung. Greife ohne
> meine ausdrückliche Zustimmung nicht auf die Boards zu; AP-60 nur nach `sw/inbetriebnahme/ANLEITUNG.md`, beginnend mit
> deren §1 (Endstufe ab, mindestens 60 dB Dämpfung, SDR), dann H0. Schwere Läufe nur nach §6 „Rechner und Last“ (in `hnap.slice`, unter
> `flock schwer.lock`, außer `ap50_lauf.sh`, das selbst sperrt). Workflow-Subagenten mit `model: 'opus'`, besonders schwere Aufgaben ohne
> `model` (Sitzungsmodell Fable); Run-IDs `wf_…` gelten nur in der Sitzung, in der sie entstanden sind – den Stand also
> aus `tb/<paket>/RESULT.md` und ARCH §19 ablesen.

**Modellwahl:** Die Sitzung steuert auf Fable; Subagenten der Workflows laufen auf Opus (`model: 'opus'`), besonders
schwere Aufgaben auf Fable (Vorgabe des Nutzers vom 2026-11-25: „für schwere Sachen fable“) – dort `model` weglassen
= Sitzungsmodell; `model: null` wirkt nur über eine Hülle, die null als Weglassen behandelt (`p.model ? { model: p.model } : {}`;
Beispiel `scratch/korrektur/workflows/hnap-korrektur-schluss-dokumente-uebernahme-wf_56f7e199-a75.js:14,117,153`).
`tools/workflows/impl-stufe2-4.js:62-65` sagt im Kommentar „Abnahme auf Fable“, setzt aber `CHECK_MODEL = 'opus'`.
**Workflow-Skripte** in `tools/workflows/` (Analyse/Entwurf, Stufe 0+1, Stufe 2–4) und `scratch/korrektur/workflows/`
(Korrekturplan, Umsetzung, AP-55, Nachschärfung, Schlussrunde, Übernahmen). Run-IDs (`wf_…`) sind sitzungsgebunden;
nach einem Neustart den Stand an `tb/<paket>/RESULT.md` und ARCH §19 ablesen. **Werkzeuge:** Vivado 2022.2
(`/opt/Xilinx/Vivado/2022.2/bin`), Vitis-gcc 11.2 (`sw/Makefile:80,82`), iverilog, verilator, python3, dash, busybox, strace,
sshpass, gio; es fehlen `qemu-arm`, `shellcheck` und `trash` (KORREKTURPLAN.md:7).

## 8. Prüfen des Stands (aus F, in Minuten)

| Befehl | Dauer | erwartet |
|---|---|---|
| `sha256sum -c --quiet tb/ap41/build/out/quellen.sha256` | Sekunden | rc 0 (Bitstrom passt zu board/ und rtl/) |
| `make -q -C sw arm-static; echo $?` | Sekunden | 0 (statische Programme aktuell; baut nichts) |
| `make vectors` | Sekunden | `vectors: 238 Dateien ok` (`Makefile:21-25`) |
| `make -C tb/ap42 all` | ~15 s (`secs=14`/`15`), nie Vivado | Exit 0, `checks=71 failed=0` (S0–S7, Schlussprüfung 3; §6) |
| `make -C tb/ap56 all` | 15–50 s je nach Last (seit dem Nachtrag `secs=15` bis `secs=47`, `scratch/korrektur/schluss/nachtrag/ap56/make_all_*ende.log`, `…/nachtrag/endkontrolle_vor_lauf4/ap56.log`) | Exit 0, 40 Prüfungen (38 hart: Basis, K2b-Bezug, `overlay.sh` mit Attrappen, W7b); befüllt `scratch/korrektur/probe` neu (1,5 G); `make -C tb/ap56 abnahme` scheitert bestimmungsgemäß am K7-Wortlaut (W7b) |
| `make -C tb/ap53 k8` | Sekunden | Exit 0, `ap53-k8 PASS checks=5 failed=0` (Frische des letzten AP-50-Laufs; schreibt nur `tb/ap53/build/summary_k8.json` und `protokoll_k8.md`) |
| `make -C tb/ap31 all` | ~3 min | Exit 0, `HNAP_AP31_RESULT PASS` (ARCH §8 gegen `rtl/hnap_regs.yaml`); nach jeder Änderung an ARCH |
| `make -C tb/ap01 all` | ~3 min | Exit 0, `AP-01: 0 nicht erfuellt` |
| `make -C tb/<paket> all` für ap51, ap54, ap55 | 1–3 min (`secs=42`/`122`/`81`, je `tb/<paket>/RESULT.md`) | Exit 0; schreiben nur nach `tb/<paket>/build/` (`run_ap51.py:42`, `run_ap54.py:64`, `run_ap55.py:60`), kein `git status` |

Diese Zeilen schreiben keine abgenommene `RESULT.md` neu und rufen kein `git status` im Fremdbaum ohne Schutz auf
(`tb/ap56/run_ap56.py:137` mit `--no-optional-locks`). **Alle übrigen Pakete (ap00 … ap28, ap30, aph1, apm1 … apm3)
nie im Hauptbaum,** nur in einer Baumkopie (Rezept §6, KORREKTURPLAN.md:598) mit `GIT_OPTIONAL_LOCKS=0`:
(a) ap14, ap15, ap19, ap21, ap22, ap24 … ap28 und apm1 … apm3 schreiben (wie ap40, ap41, ap50, ap52) ihre
`tb/<paket>/RESULT.md` neu (etwa `tb/ap24/ap24_report.py:311`, `tb/ap22/run_ap22.py:699`, `tb/ap27/ap27_report.py:133`,
`tb/ap28/ap28_report.py:157`; in der Kopie von Lauf 3 haben sie nach ihrem Lauf eine mtime von 15:06
bis 16:56 = Paketende, `scratch/korrektur/gesamt/logs/zustand_nach_paketen.txt`) und verlieren dabei Abschnitte aus
Zusatzläufen: in der Kopie fehlt `tb/ap24/RESULT.md` die Zeile „Aus `report_utilization`: Slice-LUT 2258 …“
(Hauptbaum :260-261), `tb/ap40/RESULT.md` hat 203 statt 224 Zeilen (Abschnitt 5 ohne die hierarchische Tabelle aus
`make -C tb/ap40 synth`); (b) ap18, ap20 … ap23, aph1 und apm2 (wie ap40, ap41, ap50) rufen `git status` im nur
lesbaren HNAP4PlutoSDR ohne `--no-optional-locks` auf (`tb/ap18/run_ap18.sh:91`, `tb/ap20/run_ap20.sh:95`,
`tb/ap21/run_ap21.py:174`, `tb/ap22/run_ap22.py:204`, `tb/ap23/run_ap23.py:201`, `tb/aph1/run_aph1.sh:50`,
`tb/apm2/run.py:793`, `tb/ap40/run_ap40.py:60`, `tb/ap41/run_ap41.py:61`, `tb/ap50/run_ap50.py:50`); nur
`GIT_OPTIONAL_LOCKS=0` hält das lesend (§10 Nr. 2). Für ap00, ap10 … ap13, ap16, ap17 und ap30 ist keins von beiden
belegt (in der Kopie nach ihrem Lauf `RESULT.md` nicht neuer als `KOPIE_ERSTELLT.txt`, kein `git status` im Skript); sie
laufen mit den übrigen in der Kopie. Dauer dort 1 bis 20 min je Paket (ap27 ≈ 20 min, ARCH §18.4).

Nicht nebenbei fahren: ap40 (30 min, hohe Last; schreibt `RESULT.md` neu), ap50 (18–23 min, Exit ≠ 0 erwartet; nur
über `overlay.sh` und `ap50_lauf.sh`, §6), ap52 (nur
`flock /home/kevin/claude-ralph/hnap/fpga/scratch/korrektur/schwer.lock make -C tb/ap52 all`), ap53 (baut
`arm_static` neu), ap32 (schreibt nach `rtl/rom/.Xil/`), ap41 (Vivado, nur nach Absprache; `make -C tb/ap41 recheck`
prüft ohne Bau, schreibt aber `tb/ap41/RESULT.md` neu, Aufruf wie `tb/ap42/RESULT.md:137`). Den Gesamtlauf nur in einer
Baumkopie, ohne ap41/ap42, unter `schwer.lock`, in eigener cgroup und allein (§6). Jede Zeile in eigener Scope mit
`nice -n 10`, die Make-Zeilen in `hnap.slice` (`systemd-run --user --scope --quiet --collect --slice=hnap.slice --
<befehl>`, CLAUDE.md); neben einem laufenden Gesamtlauf nur die erste Zeile (`sha256sum -c`; Make-Zeilen weist die Sperre ab, solange `hnap.slice` belegt ist; der Lauf
braucht den Rechner allein und vergleicht am Ende Kopie und Hauptbaum, `gesamtlauf6b.sh:112-113`). Ergebnisse
dieser Zeilen auf dem Endstand: Nachtrag am Ende von `scratch/korrektur/schluss/ABSCHLUSS.md`.

## 9. Plattenplatz und Aufräumen

Die Platte ist seit dem Abend des 2026-11-25 um 32 GB vergrößert (`scratch/korrektur/schluss/nachtrag/STAND.md`):
`df -h /` 224 G (Befehlsausgaben ohne Belegdatei: 2026-11-25 23:45 während Lauf 4 30 G frei, 86 %; 2026-11-26 12:02
während Teil 2 von Lauf 6 31 G frei, 86 %). Lauf 5 sank bis 14 599 052 kB frei (`scratch/korrektur/lauf5/run_all.out:28`);
Gesamtlauf Nr. 6: beim Start von Teil 1 44 176 712 kB frei (`scratch/korrektur/lauf6/gesamtlauf.out:8`), von
Teil 2 31 917 696 kB (`gesamtlauf_teil2.out:9`), kleinster Wert an den Paketenden 31 390 480 kB (12:30:24, nach ap55, Teil 2), am Ende
31 390 160 kB (`gesamtlauf_teil2.out:30`); seine Treiber brechen nur beim Start unter 20 GB frei ab (`gesamtlauf6.sh:47,75`,
`gesamtlauf6b.sh:34,66`). Seit dem 2026-11-26 gilt `/home/kevin/claude-ralph/hnap/CLAUDE.md`, Abschnitt
„Platte“: vor und nach schweren Läufen `df -h /`, unter 30 GB frei erst aufräumen, nach jedem Lauf – auch nach einem
Abbruch – in der Kopie die Baureste löschen; dabei nie leere Verzeichnisse löschen und `scratch/ap53/tree` aussparen (sonst scheitert `make -C tb/ap53 k8`, ARCH §19.10). Größere Reste, sonst nur auf Wunsch zu räumen: in
`scratch/abnahme_*` sind am 2026-11-26 um 07:55 Dateien > 1 MB in build- und mut*-Ordnern gelöscht worden (`scratch/aufraeumen_2026-11-26.txt`), der Rest ist nicht neu gemessen; `scratch/korrektur/gesamt/` 973 M (Lauf 3),
`scratch/korrektur/gesamt4/` 2,3 G (angehaltener Lauf 4, als Beleg;
um 00:19 noch 6,3 G), `scratch/korrektur/lauf5/` 1,2 G (Lauf 5, Build-Ordner
gelöscht), `scratch/korrektur/lauf6/` 4,3 G (Lauf 6, Baureste um 12:33 gelöscht, `scratch/aufraeumen_2026-11-26_lauf6.txt`),
`scratch/korrektur/schluss/nachtrag/gegenpruefung/` 2,4 G und `…/nachtrag/vorprobe3/` 1,1 G (alle `du -sh` 2026-11-26 13:00, `…/nachtrag/doku6/du_2026-11-26.txt`).
`scratch/` um 13:33 (`scratch/korrektur/schluss/z2_du_scratch.txt`): 34 G belegt, 338 G scheinbar; größte Posten
`abnahme_konsol/` 5,9 G, `abnahme_ap56/` 3,6 G, `abnahme_ap26/` 3,3 G, `korrektur/` 3,0 G (probe 1,5 G, basis 728 M).

- **Nicht löschen** – Make-Ziele lesen es (SCHLUSSPRÜFUNG Z1): `scratch/abnahme_konsol/sha_quellen_nach.txt` (alle
  sieben Korrekturpakete), `scratch/korrektur/basis/`, die Steuerdateien `scratch/korrektur/beginn.merker`,
  `korrekturplan.json`, `overlay.sh`, `ap50_lauf.sh`, `ap50_bewertung.py`, `sha_w0.txt`, `sha_basis.txt`, `schwer.lock`;
  `scratch/ap53/` ohne `k6` (`make -C tb/ap53 k8`); `scratch/stufe4/bericht_konsolidierung.md` (tb/ap42). Dazu
  `scratch/korrektur/schluss/vorher/` als Bezug aller alten Zeilenangaben (§6), ebenso
  `scratch/korrektur/schluss/nachtrag/doku6/vorher/` (Dokumente vor dem Nachtrag, gleich `…/doku/vorher/`),
  `scratch/korrektur/schluss/nachtrag/vorher/` und `…/nachtrag/vorher2/` (Korrekturplan vor den beiden
  Nachträgen), `scratch/korrektur/schluss/nachtrag/ap56/vorher/` und `scratch/ap42/nachtrag/vorher/`
  (Zeilenangaben in ARCH §16.2 Nr. 50 und §19.7).
- **Reine Belege oder Prüfkopien** (von keinem Make-Ziel gelesen, höchstens neu angelegt): `scratch/ap51/tree`,
  `scratch/ap52/tree`, `scratch/ap53/k6`, `scratch/korrektur/probe`, die Kopien der Gesamtläufe `scratch/korrektur/gesamt/tree` (Lauf 3),
  `scratch/korrektur/gesamt4/tree` (Lauf 4, angehalten), `scratch/korrektur/lauf5/tree` (Lauf 5,
  abgebrochen) und `scratch/korrektur/lauf6/tree` (Lauf 6), `scratch/korrektur/schluss/nachtrag/vorprobe3/tree`.
  Außerhalb von `scratch/` zitiert werden nur `abnahme_konsol`, `abnahme_ap01`, `abnahme_ap42`, `abnahme_ap51` …
  `abnahme_ap55` (grep über tb, docs, sw, board, tools, model ohne build/, 16:00); die übrigen Abnahmeverzeichnisse,
  darunter `scratch/abnahme_ap56/` (3,6 G), `scratch/abnahme_ap26/` (3,3 G), `scratch/abnahme_apm1/` (1,8 G), nennt keine Datei.
- Gelöscht wird nur mit Zustimmung des Nutzers und mit `gio trash` (ausgenommen die Baureste in Prüfkopien
  nach jedem Lauf, CLAUDE.md, Abschnitt „Platte“) (Platz erst nach dem Leeren des Papierkorbs).
  Dünn besetzte Dateien (`scratch/abnahme_ap54` 271 G, `scratch/ap54` 37 G scheinbar) nur mit `rsync -S`/`tar -S`
  verschieben. Ohne ihre Arbeitskopien scheitern die Prüfungen, die sie lesen (ARCH §16.2 Nr. 52).

## 10. Regeln für die Weiterarbeit

1. Geschrieben wird nur unter F; `board/` und `rtl/` nur mit neuem, abgesprochenem Vivado-Bau; `tb/ap41/build/out/` nie von Hand.
2. Nur lesen, git nur mit `--no-optional-locks`: `/home/kevin/openwifi`, `/home/kevin/claude-ralph/tetra-v2`,
   `/home/kevin/claude-ralph/tetra-zynq-phy`, `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR` (samt liquid-dsp, libfec;
   `git status --short` bleibt leer), `/home/kevin/claude-ralph/hnap/refs`.
3. Abnahmekriterien nie ans Ergebnis anpassen; was nicht belegt ist, als OFFEN führen (PLAN §1 Regel 3, 9).
4. Kein Zugriff auf die Boards (ssh, scp, ping) ohne ausdrückliche Zustimmung des Nutzers; in Prüfungen nur Attrappen
   mit `BOARD=192.0.2.1`. Nichts systemweit installieren, kein sudo.
5. Je Paket `RESULT.md` und Abweichungsdatei; ARCH/PLAN nur in einem Konsolidierungsschritt, danach `make -C tb/ap31 all`.
6. Schwere Läufe einzeln, unter `flock scratch/korrektur/schwer.lock` (außer `scratch/korrektur/ap50_lauf.sh`, das
   selbst sperrt), in eigener cgroup in `hnap.slice` (Vorlage §6; Regeln in `/home/kevin/claude-ralph/hnap/CLAUDE.md`, Abschnitt „Rechenlast“:
   Builds × `-j` höchstens 16 Compiler, nie zwei schwere Läufe; die Sperre weist `-j` > 6 und `AP*_JOBS` > 4 ab), vorher `df -h /`;
   Baureste in Prüfkopien nach jedem Lauf löschen (CLAUDE.md, Abschnitt „Platte“), sonst löschen nur mit
   Zustimmung und `gio trash`.
7. Außerhalb von `scratch/` nur in erklärten Schreibbereichen schreiben (`files_write` der Pakete bzw.
   `final_writes` in `scratch/korrektur/korrekturplan.json`), keine Sicherungsdateien (`*.bak`, `*.orig`)
   neben den Dokumenten; sonst scheitern `tb/ap42` S7 und `tb/ap56` W7b. Neue Arbeit außerhalb dieser
   Bereiche braucht zuerst einen erklärten Schreibbereich im Plan (so in den Nachträgen mit `final_writes`,
   KORREKTURPLAN.md:644-661 und :663-682), nie eine aufgeweichte Prüfung.
