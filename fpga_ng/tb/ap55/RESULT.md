# AP-55 – Ausführbare Inbetriebnahme-Checkliste für AP-60 (H0–H12, M1–M7), systemd-Vorlagen, Übertragung nach installiere.sh, DT-Hinweis – Abnahmeprotokoll

**Stand: Nachschärfung 2026-11-25** nach der Abnahme (`scratch/korrektur/wf_umsetzung_ergebnis.json`, AP-55,
fünf `open_issues` der Stufe minor). Der Stand der ersten Abnahme (84 Prüfungen, 28 Mutanten, Lauf 06:33:08) ist in
`scratch/korrektur/stand_vor_nachschaerfung.tar.gz` gesichert; was sich geändert hat, steht in
`docs/abweichungen/ap55.md` Abschnitt 10 (eine Zeile je Punkt).

Abnahmelauf `make -C tb/ap55 all` am 2026-11-25, Beginn 07:26:29, Ende 07:27:51 (Dauer 81 s): **Exit 0**,
`HNAP_TB_RESULT ap55 PASS checks=107 failed=0 secs=81` (Mitschrift `scratch/nachschaerfung_ap55/make_lauf4.log`;
Einzelwerte `tb/ap55/build/protokoll.md` und `tb/ap55/build/summary.json`). Dieses Protokoll ist von Hand aus diesem
Lauf geschrieben; spätere Läufe überschreiben nur `build/`. Last vor/nach dem Lauf (`/proc/loadavg`, 1 min):
23,18 / 27,89 – gleichzeitig liefen die Nachschärfungen der anderen Pakete.

**Gesamtergebnis: alle Abnahmekriterien K1–K8 erfüllt, dazu alle Zusatzprüfungen (K2x, K4x, K5x, S) und alle 41
Mutanten erkannt.**

Geprüfte Stände (`scratch/nachschaerfung_ap55/quellen_beim_lauf.sha256`, vor und nach dem Lauf `sha256sum -c` 20× OK):
`sw/inbetriebnahme/ANLEITUNG.md` 2eb1747c…, `h0_inventur.sh` a9577d2b…, `messpunkte.sh` 98a79063… (unverändert),
`uebertrage.sh` b202f648…, `sw/deploy/hnap-hochlauf@.service` 8b189fde… (unverändert), `hnap-pl@.service` 55f7e69d…
(nur Kommentar), `hnap.env.beispiel` 72231a3b… (unverändert), `sw/dt/hnap_uio.dtsi` 950738c6… (unverändert),
`tb/ap55/run_ap55.py` 7f656e91…, `attrappe.py` 57676710… und `Makefile` f5ee7778… (beide unverändert). Stände der
Nachbarn, gegen die geprüft wurde: `sw/hnap_up.sh` 6c7d7fa4… (AP-54), `sw/tools/hnapctl.c` 44d7c338… (AP-51),
`sw/hnap_pl_main.c` 8263a56c… und `sw/pl_common.c` b88c51ba… (AP-52), `tb/ap41/build/out/hnap_libresdr.bit.bin`
79b10e90… (AP-42), `sw/build/arm_static/` hnap_pl faf2726a…, hnapctl 6ffc29cc…, iqcap f0d6ac6a…, iqplay 8486ea77…
(AP-53). `sha256sum -c tb/ap41/build/out/quellen.sha256` von F aus: 81× OK, keine Abweichung.

Festlegungen und Abweichungen: `docs/abweichungen/ap55.md`. Geändert in der Nachschärfung:
`sw/inbetriebnahme/{uebertrage.sh, h0_inventur.sh, ANLEITUNG.md}`, `sw/deploy/hnap-pl@.service` (nur Kopfkommentar),
`tb/ap55/{run_ap55.py, RESULT.md}`, `docs/abweichungen/ap55.md`. Eigenes Arbeitsverzeichnis:
`scratch/nachschaerfung_ap55/`.

## 1. Läufe

| Lauf | Beginn | Dauer | Ergebnis |
|---|---|---|---|
| `make -C tb/ap55 all` (Abnahme der Nachschärfung, Hauptbaum, Endstand) | 07:26:29 | 81 s | Exit 0, `PASS checks=107 failed=0`; Mutant M37 nur über `fremde_einheit` (je Shell 1 Fall) erkannt, wie erwartet |
| `make -C tb/ap55 all`, vor dem letzten Satz in H12 (Dauer bis „aktiv“ 44 s am 2026-11-22) | 07:20:42 | 79 s | Exit 0, `PASS checks=107 failed=0` (`make_lauf3.log`), M37 wie oben |
| `make -C tb/ap55 all`, Dateien bis auf H12 wie im Endstand | 07:18:28 | 82 s | Exit 0, `PASS checks=107 failed=0` (`make_lauf2.log`). Beim Mutanten M37 scheiterten zusätzlich die Gutfälle: `sw/build/arm_static/*` wurden um 07:19:44–45 von der gleichzeitigen Nachschärfung von AP-53 neu geschrieben (sha256 danach gleich wie vorher), genau während der K3-Läufe von M37. Ein Lauf von M37 allein (Gutfall dash/busybox, `sha_abweichung`) ergab danach 0 Fehler. Deshalb der Lauf oben |
| `make -C tb/ap55 all`, vor dem letzten Umbruch der ANLEITUNG und dem Kommentar in `hnap-pl@.service` | 07:10:42 | 72 s | Exit 0, `PASS checks=107 failed=0` (`make_lauf1.log`) |
| Nachstellen der Abnahme-Mutanten in Baumkopien des Endstands (`scratch/nachschaerfung_ap55/nachstellen.py`, Mutantenliste unverändert aus `scratch/abnahme_ap55/mutanten.py`, je Kopie `run_ap55.py` mit `AP55_OHNE_MUTANTEN=1`; frühere Durchgänge mit Ende 07:14:26 und 07:24:25 mit demselben Ergebnis: `nachstellen_vorlauf.log`, `nachstellen_lauf2.log`) | 07:27:58 | 139 s | alle 16 erkannt, auch die früher überlebenden X1, X2, X5b, X8, X8b, X9, X17, X19 (Tabelle 2.3); AArch64-Probe: Kode 3, 0 Netzaufrufe in dash, busybox sh, bash (`nachstellen.log`) |
| Entwicklungsläufe mit `AP55_OHNE_MUTANTEN=1` (`entw1.log`, `entw2.log`) | – | je 7 s | zählen nicht (Exit 1 nach Plan) |

Kein schwerer Lauf, kein `flock` nötig, höchstens 8 Prozesse gleichzeitig. Kein AP-50-Vollauf (Aufgabe 10 verlangt
nur die K12-Teilprüfung in K6), kein `make -C tb/ap56 all`, kein Vivado-Lauf.

## 2. Abnahmekriterien

| Kriterium | Prüfung | Messwert | Ergebnis |
|---|---|---|---|
| K1 | `dash -n`, `busybox sh -n`, `bash -n` auf alle Skripte unter `sw/inbetriebnahme/` | 3 Skripte × 3 Shells: je Exit 0 ohne Ausgabe; erste Zeile je `#!/bin/sh` | **erfüllt** |
| K2 | `h0_inventur.sh` und `messpunkte.sh` unter dash, busybox sh, bash, je unter `strace -f --seccomp-bpf` (execve, clone/vfork, open/openat/openat2/creat und alle ändernden Aufrufe, seit der Nachschärfung auch `utimensat`, `utime`, `utimes`, `futimesat`, `mknod(at)`, `chown`/`lchown`/`fchown`/`fchownat`, `fchmod`, `fchmodat2`, `*setxattr`, `*removexattr`, `ftruncate`, `mount`, `umount2`) gegen einen nachgebildeten Baum | **h0, Plan-Fälle:** Gutfall 0; tetra-bsd `active` → 1 mit `systemctl stop tetra-bsd tetra-telefon tetra-hochlauf`; `/dev/mem` belegt → 1; state `unknown` → 1; `CONFIG_STRICT_DEVMEM=y` → 1; `--dateien` ohne Bitstrom → 1. **messpunkte:** Gutfall 0, ohne `ad9361-phy` 1, hnapctl Kode 3 → 1, ohne DATEI 2, DATEI nicht beschreibbar 2. In allen 72 Läufen (19 h0- und 5 messpunkte-Fälle × 3 Shells): 0 Öffnungen mit O_WRONLY/O_RDWR/O_CREAT außer DATEI und `/dev/null` (je Lauf 1–92 Öffnungen der Skriptprozesse; gescheiterte `/dev/tty`-Startprobe von bash ausgenommen, ap55.md §4 Nr. 6), 0 ändernde Aufrufe, 0 `execve` eines zcat/uname/lsmod/fuser/systemctl/dmesg außerhalb der Attrappen; Werkzeugaufrufe = Sollfolge (h0: uname, zcat, lsmod, fuser, 5× `systemctl is-active` für iiod, tetra-hochlauf, tetra-bsd, tetra-telefon, tetra-web; messpunkte: hnapctl `status`, `check-clk 85899 9`, `adi-dump`, dmesg, `rd CNT_LATE`, `rd CNT_COMMIT_DROP`) | **erfüllt** |
| K3 | `uebertrage.sh` unter dash, busybox sh, bash, je unter `strace -f -e trace=execve`; Attrappen über `HNAP_*`; Board = Verzeichnis; `BOARD=192.0.2.1`; Falle vorn in PATH | **Gutfall gegen die echten Erzeugnisse** (Lieferbaum `/home/kevin/claude-ralph/hnap/fpga`): Exit 0, 41 Netzaufrufe (mkdir zuerst, je Datei scp → `ZIEL.neu`, `sha256sum ZIEL.neu`, `chmod MODUS ZIEL.neu && mv -f ZIEL.neu ZIEL`, lokales sha256 dazwischen), 13 Dateien = Soll aus Aufgabe 3 mit Modus und sha256 gleich der Quelle, keine `.neu`-Reste, genau ein `daemon-reload` am Schluss, alles über `sshpass -e`, Passwort in keinem argv, kein enable/start/restart/reboot, 0 `execve` von `/usr/bin/{sshpass,ssh,scp}`; synthetischer Gutfall ebenso. **Abweisungen:** ohne BOARD, ohne SSHPASS, BOARD leer → 2 ohne Werkzeugaufruf; sha256-Abweichung → 1 ohne chmod/mv und ohne weiteren Netzaufruf; dynamisch gelinktes ARM-Programm, statisches x86-Programm, `quellen.sha256` passt nicht, `.bit.bin` älter, `result=timing_fail`, `summary.txt` fehlt → je 3 ohne Netzaufruf; **neu:** statisches AArch64-Programm (Vitis `aarch64-linux-gnu-gcc -static`, „ELF 64-bit LSB executable, ARM aarch64 … statically linked“) → genau 3, und `sw/deploy/tetra-bsd.service` im Lieferbaum → genau 3, je ohne Netzaufruf – alles in drei Shells | **erfüllt** |
| K4 | `systemd-analyze verify --man=no` an Kopien mit Stellvertretern; Inhalt am Original | vier Instanzen je rc 0 ohne Ausgabe (systemd 255). Inhalt wie Aufgaben 4/5; **neu:** Abschnitte und Schlüssel genau {Unit: Description, After; Service: Type, RemainAfterExit, TimeoutStartSec, EnvironmentFile, ExecStart, ExecStop} bzw. {Unit: Description, Requires, After, PartOf; Service: Type, EnvironmentFile, ExecStart, Restart}, jeder einmal; `sw/deploy` enthält genau `hnap-hochlauf@.service`, `hnap-pl@.service`, `hnap.env.beispiel`. Kein `[Install]`. Gegenproben (K4x): unbekannter Schlüssel → Ausgabe, fehlendes Programm → rc 1 | **erfüllt** |
| K5 | `ANLEITUNG.md` geparst gegen `sw/hnap_up.sh` | H0–H12, M1–M7, Formularzeilen M4/M5/M7; Abbruchkodes aus 32 `abbruch`-Aufrufen und `exit`: {0, 2–10}, alle in der Tabelle, `hnap_pl` 3 vorhanden; 11 Skriptnamen vorhanden und ausführbar; Kennwerte (`GESUND="85899 9 3000 100"`, `TX_STUMM=-89`, GPIO 1011/1012/1013): 1 `gesund`-, 5 Takt-, 3 Frist-, 8 Stummpegel-, 2 GPIO-Stellen gleich; Nutzerpunkte 1–5, Regeln, UIO | **erfüllt** |
| K6 | dtc im Minimalbaum wortgleich `tb/ap50/run_ap50.py:124-127` mit `sh -n sw/hnap_up.sh`; Vergleich mit der Basiskopie | dtc Exit 0 (nur Warnungen), `sh -n` Exit 0; Zeilen 19–25 bytegleich; geändert nur {3, 4, 5, 6}; Kopf nennt laufendes DT | **erfüllt** |
| K7 | Mutanten an Kopien `build/mut/<id>/` | alle 41 erkannt (10 aus dem Plan, 31 zusätzlich), Tabelle 2.2 | **erfüllt** |
| K8 | `rtl/` gegen `scratch/abnahme_konsol/sha_quellen_nach.txt`; `make -C tb/ap55 all` | 115 im Bezug, 115 im Baum, 0 abweichend, 0 neu; make Exit 0 | **erfüllt** |

### 2.1 Zusätzliche Prüfungen (über den Plan hinaus, alle erfüllt)

| Gruppe | Prüfung | Messwert |
|---|---|---|
| K2x | weitere h0-Fälle, je in drei Shells | `--dateien` Gutfall 0; iiod `active` → 1; tetra-telefon `active` → 1; tetra-hochlauf `activating` → 1; tetra-bsd `failed` → 0; **tetra-web `active` → 1 mit Abhilfe `systemctl stop tetra-web` (neu)**; `CONFIG_AD9361=y`, `CONFIG_CF_AXI_ADC` fehlt, `CONFIG_DEVMEM` nicht gesetzt, `config.gz` fehlt, Modul fehlt, hnapctl nicht ausführbar → je 1; `--falsch` → 2 |
| K4x | `hnap.env.beispiel`; zwei verify-Gegenproben | wie zuvor |
| K5x (neu) | `k5x_abbruchkodes_beide_richtungen_alle_programme` | Tabelle == geparste Kodes für `hnap_up.sh` {0, 2–10}, `hnap_pl` {0, 1, 2, 3} (aus `main()` von `sw/hnap_pl_main.c`), `uebertrage.sh` {0, 1, 2, 3}, `h0_inventur.sh` {0, 1, 2}, `messpunkte.sh` {0, 1, 2}; 14 Teile der Zeilen „Abbruchkodes:“ in H0–H12 nennen nur vorhandene Kodes |
| K5x (neu) | `k5x_hnapctl_unterbefehle_beide_richtungen` | genannt = benutzt = {adi-dump, adi-setup, check-clk, gesund, rd, rf, status, wr}, alle im Usage-Text von `hnapctl.c` (dort zusätzlich `fec`); `rf` nur mit `on` |
| K5x (neu) | `k5x_messpunkte_aus_hnap_up_und_messpunkte_in_tabelle` | Kennungen aus `hnap_up.sh` {M2, M2b, M3} und `messpunkte.sh` {M1, M2, M3, M6} haben je eine Zeile in Abschnitt 4 |
| K5x (neu) | `k5x_keine_verbotenen_systemctl_befehle` | 0 Befehle außer stop/start/restart/is-active/status/reset-failed/daemon-reload; start/restart nur für `hnap-hochlauf@`/`hnap-pl@` |
| K5x (neu) | `k5x_h12_stop_dann_reboot` | H12-Codeblock: `b systemctl stop hnap-hochlauf@bs` (Zeile 0) vor `b reboot` (Zeile 2) |
| K5x (neu) | `k5x_tetra_anhalten_mit_tetra_web_und_rueckweg` | TETRA-Dienste aus `h0_inventur.sh` {tetra-bsd, tetra-hochlauf, tetra-telefon, tetra-web} ⊆ angehalten in Abschnitt 1 (`systemctl stop tetra-web` zuerst) ⊆ `is-active` nach dem Neustart in H12 |
| K5x (neu) | `k5x_hnap_pl_ende_0_1_2_sender_erst_mit_stopp_gedaempft` | H11 sagt „Kode 0, 1 oder 2 … NICHT gedämpft“ mit `b /root/hnap/hnap_up.sh stopp` und H12; Tabellenzeilen `hnap_pl` 0/1/2 nennen H12 und `hnap_up.sh stopp` |
| S | Schnittstellen (Vorgriff Schlussprüfung 9) | wie zuvor: Unterbefehle von `messpunkte.sh` lesend und im Usage-Text; Zielpfade nach der Übertragung vorhanden; `h0_inventur.sh --dateien` danach 0; Optionen der Einheiten vorhanden |

### 2.2 Mutanten (K7)

M1–M27 wie in der ersten Abnahme (M1 ANLEITUNG ohne H7; M2–M6, M10, M10b, M15–M20 `uebertrage.sh`; M7, M12–M14
`h0_inventur.sh`; M11 `messpunkte.sh`; M8, M9, M21–M23 Einheiten; M24 DT; M25–M27 ANLEITUNG), alle erkannt. Neu:

| Mutant | Änderung | zuständig | erkannt durch |
|---|---|---|---|
| M28 (X1) | ANLEITUNG mit zusätzlicher Zeile `hnap_up.sh` Kode 11 | K5 | `k5x_abbruchkodes_beide_richtungen_alle_programme` |
| M29 (X2) | H7 nennt `hnapctl -d mem adi-init` | K5 | `k5x_hnapctl_unterbefehle_beide_richtungen` |
| M30 (X19) | Zeile `hnap_pl` Kode 1 → 4 | K5 | `k5x_abbruchkodes…`, `k5x_hnap_pl_ende…` |
| M31 (X8) | H0 mit `b systemctl disable tetra-hochlauf tetra-bsd tetra-telefon` | K5 | `k5x_keine_verbotenen_systemctl_befehle` |
| M32 (X8b) | H12 ohne `b reboot` | K5 | `k5x_h12_stop_dann_reboot` |
| M33 (X9) | ohne Zeile M2b | K5 | `k5x_messpunkte_aus_hnap_up_und_messpunkte_in_tabelle` |
| M34 (X17) | `Restart=on-failure` im Hochlauf | K4 | Schlüsselmenge (`Restart` zusätzlich) |
| M35 (X5b) | `touch -c "$W/dev/mem"` in `h0_inventur.sh` | K2 | 54 von 57 h0-Läufen (`aendernd: utimensat(…/w/dev/mem, NULL, 0)`) |
| M36 | `uebertrage.sh` ohne 32-Bit-Prüfung | K3 | je Shell `aarch64_statisch` |
| M37 | `uebertrage.sh` ohne Namensprüfung `hnap-*.service` | K3 | je Shell `fremde_einheit` |
| M38 | `h0_inventur.sh` ohne `tetra-web` | K2 | 54 von 57 h0-Läufen (Sollfolge, `tetra_web_aktiv` → 0) |
| M39 | ANLEITUNG hält `tetra-web` nicht an | K5 | `k5x_tetra_anhalten_mit_tetra_web_und_rueckweg` |
| M40 | ANLEITUNG ohne Satz „Sender NICHT gedämpft“ nach `hnap_pl`-Ende | K5 | `k5x_hnap_pl_ende…` |

### 2.3 Nachgestellte Mutanten der Abnahme (Baumkopien)

`scratch/nachschaerfung_ap55/nachstellen.log`, je Mutant `mut/<id>/{lauf.log,summary.json,ergebnis.json}`; 67
Prüfungen je Kopie (ohne K7). Früher überlebend, jetzt erkannt: X1 → `k5x_abbruchkodes…`; X2 → `k5x_hnapctl…`; X5b →
18 h0-Prüfungen (K2, K2x) mit `utimensat`; X8 → `k5x_keine_verbotenen…`; X8b → `k5x_h12…`; X9 → `k5x_messpunkte…`;
X17 → K4 `einheiten_inhalt_ohne_install`; X19 → `k5x_abbruchkodes…` und `k5x_hnap_pl_ende…`. Die übrigen acht (X3,
X4, X5, X6, X7, X10, X12, X18) werden wie in der Abnahme erkannt. Probe AArch64 (`aarch64/ergebnis.json`): früher rc 0
mit 41 Netzaufrufen, jetzt rc 3 mit 0 Netzaufrufen in dash, busybox sh und bash („hnap_pl ist kein 32-Bit-ARM-Programm
(ELF 32-bit LSB, ARM, EABI5): ELF 64-bit LSB executable, ARM aarch64 …“).

## 3. OFFEN

- **Offene Entscheidungen (nicht umgesetzt, am Gerät unerprobte Automatismen; Für/Wider in ap55.md §9):**
  - E1 `Conflicts=` der HNAP-Einheiten gegen `tetra-hochlauf`/`tetra-bsd`/`tetra-telefon`. Für: systemd erzwingt den
    Ausschluss, ein Start von TETRA (z. B. über `tetra-web`) liefe erst durch ExecStop = `hnap_up.sh stopp`; TETRA
    nutzt `Conflicts=` selbst (TV2/deploy/services.tsv:15,32). Wider: unerprobt mit systemd 247; der Start von HNAP
    stoppte TETRA automatisch ohne H0; braucht zusätzlich `Before=`/`After=` (systemd.unit(5)); Planänderung der
    Schlüssel (Aufgaben 4/5).
  - E2 `Conflicts=tetra-web.service`. Wider überwiegt: betrifft nur den Web-Server; das Anhalten von Hand prüft H0 hart.
  - E3 `ExecStopPost=/root/hnap/hnap_up.sh stopp` in `hnap-pl@` bzw. `hnap_pl` löscht beim Ende `CTRL.rf_enable`
    (AP-52). Für: Sender nach jedem Ende gedämpft wie bei TETRA (TV2 15:1084-1085). Wider: unerprobt; Zustand der
    Einheiten passte danach nicht zum Sender (`hnap-hochlauf@` weiter `active`); Plan verlangt „kein ExecStop“.
  - Vorgabe bis zur Entscheidung: von Hand nach der Anleitung (`systemctl stop tetra-web` zuerst, H0 prüft fünf
    Dienste; nach `hnap_pl`-Ende 0/1/2 sofort H12 bzw. `hnap_up.sh stopp`), beides von K5x und K2x hart geprüft.
- Der K3-Gutfall liest die echten Erzeugnisse `sw/build/arm_static/` (Bereich AP-53). Schreibt ein anderer Prozess sie
  während eines Laufs neu, scheitern Gutfälle vorübergehend (beobachtet im Lauf 07:18:28 beim Mutanten M37, Abschnitt 1).
- Schlusskonsolidierung (kein Paket schreibt sie): PLAN AP-60/AP-61, PLAN §5, ARCH §9, ARCH §16.1 Nr. 3, D07 §7.2,
  §7.4, O3, O4, O13, O14 – Liste in `docs/abweichungen/ap55.md` Abschnitt 7.
- `make -C tb/ap55 all` liest `scratch/korrektur/basis/tree/sw/dt/hnap_uio.dtsi` (K6); nach dem Abräumen der Basis
  (Schlussprüfung 11) scheitert K6 mangels Bezug.
- Beobachtung außerhalb von AP-55 (aus der ersten Abnahme, nur vermerkt): mtime 06:07:52 unter
  `tb/ap52/build/mut/M8/…`; Bereich von AP-52.
- Aufräumen nur auf Wunsch mit `gio trash`: `scratch/ap55/kopienprobe` (≈ 154 MB), `tb/ap55/build` (≈ 173 MB).

## 4. Nur am Gerät

- Ausführung aller Schritte H0–H12 am Board (AP-60), einschließlich `sh -s` mit dem dash des Abbilds.
- systemd 247 des Abbilds; geprüft wurde mit systemd 255 am Host.
- Netzzugang mit ssh/scp/sshpass im Labor.
- M4 LO-Rest des UE am BS-Eingang (R10, AP-61); M5 Frequenzablage je Board mit/ohne DAC5311 (R6); M7 `rach_timing`
  (am UE als `TIMING_ADVANCE`) und `LAT_LOOP` im Kabelaufbau.
- UIO-Bindung und IRQ-Nummer (R7, D07 O4/O13).
- Was nach dem Ende von `hnap_pl` mit Kode 0, 1 oder 2 am Ausgang steht (ANLEITUNG H11, SDR); dass
  `systemctl stop tetra-web` die Oberfläche bis zum Neustart schließt; die Schrittweite „höchstens 10 dB“ in H10
  (eigene Festlegung, ap55.md §4 Nr. 15).
