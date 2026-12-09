# Inbetriebnahme von HNAP auf dem LibreSDR (AP-60) – Checkliste H0–H12, Messpunkte M1–M7

Stand 2026-11-25 (KORREKTURPLAN AP-55, Nachschärfung nach der Abnahme am selben Tag). Grundlage:
`docs/11_abgleich_tetrav2_libresdr.md` §5 (Inbetriebnahme-Rezept, docs/11:715-890) auf dem am Gerät erprobten
TETRA-Weg. Alle Skripte liegen unter `sw/`, die Einheiten unter `sw/deploy/`. Ohne Gerät geprüft von
`make -C tb/ap55 all`; am Board ist nichts davon gelaufen.

Die Befehle in den Kästen laufen am **Host** im Baum F (`/home/kevin/claude-ralph/hnap/fpga`); was am Board laufen
soll, geht über die Hilfsfunktion `b` aus Abschnitt 1. Ausgaben der Skripte sind ASCII (ohne Umlaute) und hier
wörtlich zitiert.

| Datei | Wo | Zweck |
|---|---|---|
| `sw/inbetriebnahme/h0_inventur.sh` | Board, nur lesen | H0, nach H1 mit `--dateien` |
| `sw/inbetriebnahme/uebertrage.sh` | Host | H1: Übertragung nach TV2/deploy/installiere.sh:210-226 |
| `sw/hnap_up.sh` | Board (Einheit) | H1–H10, `stopp` als ExecStop |
| `sw/inbetriebnahme/messpunkte.sh` | Board, nur lesen | M1, M2, M3, M6 in eine Datei |
| `sw/deploy/hnap-hochlauf@.service` | Board | H1–H10 als Einheit, %i = `bs` oder `ue` |
| `sw/deploy/hnap-pl@.service` | Board | H11: `hnap_pl` als Einheit |
| `sw/deploy/hnap.env.beispiel` | Board | Vorlage für `/etc/hnap/hnap.env` (H8) |

## 1. Was der Nutzer am Gerät tun muss (docs/11:722-734)

1. **Board und Zeitfenster festlegen.** Beide Boards tragen die TETRA-Zelle (docs/11:507-511). Board 1
   (`192.168.2.156`) hat VCTCXO, DAC5311 und die externe Endstufe, Board 2 (`192.168.2.36`) einen TCXO. Ohne
   Zustimmung und Zeitfenster beginnt AP-60 nicht (KORREKTURPLAN, Entscheidung C5).
2. **TETRA anhalten, nicht deaktivieren:** zuerst die Bedienoberfläche `systemctl stop tetra-web`, dann
   `systemctl stop tetra-bsd tetra-telefon tetra-hochlauf` (docs/11:726). Das ExecStop von TETRA dämpft TX1/TX2.
   `tetra-web` (`busybox httpd` auf Port 80) hängt nicht am Hochlauf (TV2/deploy/services.tsv:21-25,33, Spalte
   `am_hochlauf` = nein) und liefe nach dem zweiten Befehl weiter. Ihr Endpunkt `control` ruft `systemctl` mit
   `start`, `stop` oder `restart` für `tetra-bsd.service` und mit `restart` für `tetra-hochlauf.service` auf
   (TV2/sw/webui/tetra_webui.c:1206-1215). Ein Klick dort während der HNAP-Sitzung startete den TETRA-Hochlauf: der
   lädt entweder den TETRA-Bitstrom über HNAP oder bricht wegen des Zugreifers auf `/dev/mem` mit 9 ab und dämpft
   dabei TX1/TX2 (TV2/deploy/tetra_hochlauf.sh:78-82,136). Deshalb bleibt `tetra-web` bis zum Neustart in H12
   angehalten. Ein Neustart bringt TETRA und `tetra-web` zurück (alle vier Einheiten aktiviert, nach dem Neustart
   aktiv: TV2/results/2026-11-22_auslieferung_850f9e3/board_192.168.2.156.txt:40,46), gemessen 30–42 s bis zur
   neuen `boot_id`, beim Erstkontakt einmal etwa 5 min (docs/11:727-728). Nie `systemctl disable`.
3. **Die externe 10-W-Endstufe abklemmen.** HF-Aufbau: Kabel mit Dämpfungsgliedern (mindestens 60 dB) von TX1 (J5)
   des einen zu RX1 (J4) des anderen Boards, für den Rückweg ebenso. Ohne Kabel nur mit Rufzeichen und Lizenz
   senden (70 cm) (docs/11:729-731).
4. **SDR zur Beobachtung** auf 439,7 MHz (DL) und 434,9 MHz (UL): Träger, Ablage, LO-Rest (docs/11:732).
5. **Zugang wie bei TETRA:** Passwort nur in der Umgebung `SSHPASS`, übergeben mit `sshpass -e`, nie in Dateien
   oder Argumenten (TV2 15_BUILD_DEPLOY.md:1508-1514).

```sh
export BOARD=192.168.2.156            # Board 1; Board 2: 192.168.2.36 (docs/11:509)
read -rs SSHPASS && export SSHPASS     # Passwort nur in der Umgebung (read -s: bash)
b() { sshpass -e ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
      -o ConnectTimeout=10 root@"$BOARD" "$@"; }        # ssh-Optionen wie TV2/deploy/installiere.sh:33
```

Die Rolle steht im Instanznamen der Einheiten: am BS-Board `@bs`, am UE-Board `@ue` (dort tauscht `hnap_up.sh` die
LOs: RX = DL, TX = UL). Unten steht `@bs`; am UE-Board überall `@ue` einsetzen.

## 2. Ablauf H0–H12

Jeder Schritt nennt **Befehl**, **Erwartet**, **Abbruchkodes** und **Dann** (was bei einem Kode zu tun ist). Die
Kodes stehen gesammelt in Abschnitt 3. H1–H10 laufen in **einer** Einheit (`hnap-hochlauf@bs`, `sw/hnap_up.sh`);
deren Protokoll steht im Journal: `b journalctl -u hnap-hochlauf@bs -b --no-pager`. Bricht `hnap_up.sh` ab, steht
dort die Zeile `hnap_up: ABBRUCH <Schritt>: <Text>`, und TX1/TX2 sind schon auf −89 dB, sofern `ad9361-phy`
existiert. ExecStop läuft nach einem gescheiterten Start nicht (systemd.service(5), ExecStop=): dann von Hand
`b /root/hnap/hnap_up.sh stopp` und zurück zu TETRA wie in H12.

### H0 — Inventur (nur lesen)

- **Befehl:** vor der Übertragung über die Standardeingabe, am Board entsteht keine Datei:
  ```sh
  b 'sh -s' < sw/inbetriebnahme/h0_inventur.sh
  ```
- **Erwartet:** die Ausgabe der Befehle aus docs/11:739-743; `systemctl is-active` fragt `iiod`, `tetra-hochlauf`,
  `tetra-bsd`, `tetra-telefon` und `tetra-web` ab, jede Zeile `inactive` (oder `failed`). Dann
  `CONFIG_AD9361=m (erwartet m)`, `CONFIG_CF_AXI_ADC=y (erwartet y)`, `CONFIG_DEVMEM=y (erwartet y)`,
  `CONFIG_STRICT_DEVMEM nicht gesetzt (erwartet)`, die Zeilen `CONFIG_UIO…`, `CONFIG_UIO_PDRV_GENIRQ…`, `CONFIG_TUN…`, `CONFIG_OF_OVERLAY…` mit `(nur gemeldet, R7)`
  – sie sind die neue Information für R7 – und als letzte Zeile
  `h0_inventur: H0 erfuellt - H1 ist zulaessig (uebertrage.sh am Host)`; Exit 0.
- **Abbruchkodes:** `h0_inventur.sh` 1 (Befund), 2 (Aufruf).
- **Dann:** Bei 1 nennt die Ausgabe nach `Abhilfe:` den Befehl, meist `systemctl stop tetra-web`,
  `systemctl stop tetra-bsd tetra-telefon tetra-hochlauf` (docs/11:726) oder `systemctl stop iiod`; danach H0
  wiederholen. Ein Befund zur Kernel-Konfiguration (`CONFIG_AD9361`, `CONFIG_CF_AXI_ADC`, `CONFIG_DEVMEM`,
  `CONFIG_STRICT_DEVMEM`) heißt: HNAP auf diesem Abbild nicht starten, Befund melden.

### H1 — Übertragen und Laden #1

- **Befehl:** (a) Übertragung am Host, (b) Prüfung am Board, (c) `/etc/hnap/hnap.env` anlegen wie in H8 beschrieben
  (das Verzeichnis `/etc/hnap` legt erst `uebertrage.sh` an), (d) Start H1–H10:
  ```sh
  sw/inbetriebnahme/uebertrage.sh                 # (a)
  b /root/hnap/h0_inventur.sh --dateien           # (b)
  # (c) siehe H8
  b systemctl start hnap-hochlauf@bs              # (d) wartet, bis H10 fertig ist (TimeoutStartSec=180)
  b journalctl -u hnap-hochlauf@bs -b --no-pager
  ```
  Laden #1 selbst ist der erste Schritt von `hnap_up.sh` im Start H1–H10.
- **Erwartet:** je Datei eine Zeile `uebertrage: <ZIEL>  <MODUS>  sha256 <64 Hexziffern>`, am Ende
  `uebertrage: fertig - gestartet, aktiviert oder neu gestartet ist nichts. Weiter: /root/hnap/h0_inventur.sh --dateien (H1)`.
  Dann am Board
  `h0_inventur: H0 erfuellt, Dateien vollstaendig - weiter mit H1-H10 (systemctl start hnap-hochlauf@bs bzw. @ue)`.
  Im Journal: `hnap_up: H1: Ladevorgang hnap_libresdr.bit.bin` und `hnap_up: H1: state=operating, ID 0x484e4150`
  (die ID liest `hnapctl -d mem rd ID`).
- **Abbruchkodes:** `uebertrage.sh` 1, 2, 3; `hnap_up.sh` 2, 4 (vor dem Laden), 9, 3.
- **Dann:** `uebertrage.sh` 3: Bitstrom bzw. Programme neu bauen (`make -C tb/ap41 all` nur nach Absprache,
  `make -C sw arm-static`), am Board ist nichts geändert. 1: Meldung lesen; eine sha256-Abweichung hinterlässt nur
  `ZIEL.neu`, die alte Datei bleibt. `hnap_up.sh` 9: `fuser -v /dev/mem`, Zugreifer beenden. 3: falscher oder nicht
  geladener Bitstrom – `b sha256sum /lib/firmware/hnap_libresdr.bit.bin` gegen die Zeile von `uebertrage.sh`, dann
  zurück zu TETRA (H12).

### H2 — Treiber (idempotent)

- **Befehl:** läuft in H1–H10 (`systemctl start hnap-hochlauf@bs`).
- **Erwartet:** `hnap_up: H2: ad9361-phy vorhanden (…) - kein erneutes Binden` (TETRA lief vorher, der Treiber ist
  gebunden) oder `hnap_up: H2: gebunden, …`. Die Zeile `hnap_up: H2: bind spi0.0 abgewiesen (F12: insmod bindet selbst)`
  ist harmlos (docs/11:775).
- **Abbruchkodes:** `hnap_up.sh` 5 (insmod), 6 (kein `ad9361-phy`).
- **Dann:** `b dmesg | tail -30` sichern, zurück zu TETRA (H12), Befund melden. Ein gebundenes `ad9361` wird nie
  gelöst, `cf_axi_adc` nie gebunden (R2).

### H3 — Stumm (TX1 und TX2 auf −89 dB)

- **Befehl:** läuft in H1–H10.
- **Erwartet:** `hnap_up: H3: out_voltage0_hardwaregain <- -89  liest -89.000000 dB  …` und dasselbe für
  `out_voltage1_hardwaregain`; danach Messpunkt M2 (`hnap_up: M2: …`, dmesg-Auszug, `hnapctl adi-dump`).
- **Abbruchkodes:** `hnap_up.sh` 7.
- **Dann:** Der Rückleseweg des Treibers stimmt nicht: Journal sichern, zurück zu TETRA (H12).

### H4 — AD9361-Konfiguration #1

- **Befehl:** läuft in H1–H10.
- **Erwartet:** `hnap_up: H4: filter_fir_config <- /root/AD9361_256kSPS.ftr`, dann je Attribut eine Zeile
  `hnap_up: H4: <attribut> <- <soll>  liest <ist>  <dauer> s` (FIR-Freigabe, Rate 2048000, RX-LO, TX-LO, `manual`,
  RX-Verstärkung, RF-Bandbreiten 1703632/1701126, `fdd`, `auto`; Frequenzen ±100 Hz), danach `hnap_up: M3 H4: …`.
  Ein `Tuning TX FAILED!` im dmesg-Auszug ist kein Abbruchgrund (R4, docs/11:808).
- **Abbruchkodes:** `hnap_up.sh` 7 (Schreiben, Rücklesen, FIR abgewiesen).
- **Dann:** Die Abbruchzeile nennt soll und ist: das ist Befund M3. Journal sichern, zurück zu TETRA (H12).

### H5 — Laden #2

- **Befehl:** läuft in H1–H10. Kein neues Binden (docs/11:810).
- **Erwartet:** `hnap_up: H5: Ladevorgang hnap_libresdr.bit.bin`, `hnap_up: H5: state=operating, ID 0x484e4150`.
- **Abbruchkodes:** `hnap_up.sh` 9, 3.
- **Dann:** wie H1.

### H6 — Stumm und Konfiguration #2

- **Befehl:** läuft in H1–H10.
- **Erwartet:** wie H3 und H4 mit `H6`, dann `hnap_up: M3 H6: …` und Messpunkt M2b (`hnap_up: M2b: …`,
  `hnapctl adi-dump` nach Laden #2).
- **Abbruchkodes:** `hnap_up.sh` 6 (`ad9361-phy` nach Laden #2 verschwunden), 7.
- **Dann:** wie H2 bzw. H4.

### H7 — ADI-Kerne (hnapctl adi-setup)

- **Befehl:** läuft in H1–H10: `hnapctl -d mem adi-setup` schreibt erst die 11 Register des TETRA-Satzes und liest sie
  dann zurück (AP-51; mit `--dac-sync` in `HNAP_UP_ARGS` zusätzlich DAC-Sync).
- **Erwartet:** `adi-setup: alle Register geschrieben und zurueckgelesen, gleich`.
- **Abbruchkodes:** `hnap_up.sh` 7 (davor je abweichendem Register eine Zeile `0x7902… soll … ist …`).
- **Dann:** Zeilen sichern (Befund R1/F3), zurück zu TETRA (H12).

### H8 — VCXO (nur Board 1)

- **Befehl:** nach `uebertrage.sh` und vor dem Start H1–H10 `/etc/hnap/hnap.env` anlegen; für Board 1 mit `--vcxo 141`
  (TV2/docs/spec/01_PLATFORM.md:2192,2347), für Board 2 ohne (TCXO, docs/11:256):
  ```sh
  b 'cat > /etc/hnap/hnap.env' <<'EOF'
  HNAP_UP_ARGS='-g 40 -t -60 --vcxo 141'
  HNAP_PL_ARGS='-g 40 -t -60'
  EOF
  ```
  Board 2: `b cp /etc/hnap/hnap.env.beispiel /etc/hnap/hnap.env`.
- **Erwartet:** im Journal `hnap_up: H8: DAC5311 = 141 (Rahmen 0x2340)` und `hnap_up: H8: xo_correction = … (nur gelesen)`;
  ohne `--vcxo` keine H8-Zeile.
- **Abbruchkodes:** `hnap_up.sh` 8 (GPIO 1011/1012/1013 nicht exportierbar bzw. nicht auf Ausgang).
- **Dann:** Bitstrom ohne EMIO 51–53? `b ls /sys/class/gpio` sichern, Befund melden; zum Weitermachen ohne
  `--vcxo` und mit Ablage rechnen (M5, docs/11:251-254).

### H9 — Gesundheitsgatter

- **Befehl:** läuft in H1–H10: `hnapctl -d mem gesund 85899 9 3000 100` (Takt, Strobes, lclk_alive, ADC- und
  DAC-Status; Frist 3000 ms, Raster 100 ms).
- **Erwartet:** `gesund erfuellt: Runde … (Frist 3000 ms, Raster 100 ms): ID 0x484e4150, STAT_LCLK_HZ … (Soll 85899 +- 9), …`.
- **Abbruchkodes:** `hnap_up.sh` 10 (Zeile `gesund NICHT ERFUELLT: …`).
- **Dann:** Die Zeile ist Messpunkt M1. `b /root/hnap/messpunkte.sh /root/hnap/messpunkte.txt` (liest nur), dann
  zurück zu TETRA (H12).

### H10 — Sendepegel und Freigabe

- **Befehl:** läuft in H1–H10: TX1 auf den Betriebspegel aus `-t` (Vorgabe −60 dB), TX2 auf −89 dB, dann
  `hnapctl -d mem rf on`.
- **Erwartet:** `hnap_up: H10: out_voltage0_hardwaregain <- -60  liest -60.000000 dB  …`,
  `hnap_up: H10: out_voltage1_hardwaregain <- -89  liest -89.000000 dB  …` und als letzte Zeile
  `hnap_up: Hochlauf fertig: TX1 -60 dB, TX2 -89 dB, CTRL.rf_enable = 1; weiter mit dem Dienst hnap_pl (H11)`;
  `b systemctl is-active hnap-hochlauf@bs` meldet `active`.
- **Abbruchkodes:** `hnap_up.sh` 7.
- **Dann:** zurück zu TETRA (H12). Den Pegel nur schrittweise erhöhen (Nutzerentscheidung, KORREKTURPLAN; docs/11:854
  „TX1 klein beginnen“): in `/etc/hnap/hnap.env` den Wert hinter `-t` in beiden Variablen um höchstens 10 dB je
  Schritt anheben – die 10 dB sind eine eigene Festlegung von AP-55 ohne Primärquelle (docs/abweichungen/ap55.md §4
  Nr. 15); `-t` reicht bis 0 dB (sw/hnap_up.sh, Kopf: TX1 -89 ... 0 dB) –, dann
  `b systemctl restart hnap-hochlauf@bs` (PartOf gibt den Neustart an ein laufendes hnap-pl@bs weiter,
  systemd.unit(5)), Spektrum am SDR prüfen.

**Messpunkte nach dem Hochlauf** (M1, M2, M3, M6; liest nur, hängt an die Datei an):

```sh
b /root/hnap/messpunkte.sh /root/hnap/messpunkte.txt
b cat /root/hnap/messpunkte.txt > "messpunkte_$(date +%Y%m%d_%H%M%S).txt"   # Zeit vom Host
```

`messpunkte.sh` ruft nur lesende Unterbefehle auf: `hnapctl -d mem status`, `hnapctl -d mem check-clk 85899 9`,
`hnapctl -d mem adi-dump`, `hnapctl -d mem rd CNT_LATE` und `hnapctl -d mem rd CNT_COMMIT_DROP`.
Erwartet: `messpunkte: Block an /root/hnap/messpunkte.txt angehaengt, Kode 0`; im Block `check-clk` mit
`STAT_LCLK_HZ 85899 (Soll 85899 +- 9)` und `STAT_STROBE adc 4 dac 4`. Kode 1 heißt: mindestens ein Befehl meldete
einen Kode ≠ 0 (steht im Block), der Block ist trotzdem vollständig.

### H11 — hnap_pl als Einheit, nicht aus der SSH-Sitzung

- **Befehl:**
  ```sh
  b systemctl start hnap-pl@bs
  b systemctl is-active hnap-pl@bs
  b journalctl -u hnap-pl@bs -b --no-pager
  ```
  Die Einheit startet `/root/hnap/hnap_pl -r bs -d mem --no-rf-enable $HNAP_PL_ARGS`; `Restart=no`. Beim ersten Lauf
  `--no-tap` in `HNAP_PL_ARGS` erwägen (docs/11:866).
- **Erwartet:** `active`. `hnap_pl` schreibt auf stdout; ohne Terminal puffert die C-Bibliothek stdout vollständig
  (ISO C11 7.21.3 Abs. 7), die Zeilen erscheinen im Journal deshalb in Blöcken. Messpunkte im Betrieb wieder mit
  `messpunkte.sh` (M6 `CNT_LATE`, `CNT_COMMIT_DROP`).
- **Abbruchkodes:** `hnap_pl` 1 (PL-Gerät bzw. Start), 2 (Aufruf, `HNAP_PL_ARGS` prüfen), 3 (Taktwächter:
  `STAT_LCLK_HZ` außerhalb 85899 ± 9, `CTRL.rf_enable` gelöscht, TX1 auf −89 dB beauftragt).
- **Dann:** Die Einheit bleibt gestoppt (`Restart=no`). Bei 3: `messpunkte.sh` (M1), Journal sichern, H12.
  **Nach dem Ende von `hnap_pl` mit Kode 0, 1 oder 2 ist der Sender NICHT gedämpft.** `hnap_pl` dämpft TX1 nur im
  Taktwächter (Kode 3). Bei 0, 1 und 2 bleibt TX1 auf dem Betriebspegel (H10, bzw. `-t` aus `HNAP_PL_ARGS`),
  `CTRL.rf_enable` bleibt so, wie H10 es gesetzt hat (`hnap_pl` lässt dieses Bit beim Start und beim Ende stehen,
  sw/pl_common.c:48-51, sw/hnap_pl_main.c:214), und `hnap-hochlauf@bs` bleibt `active` (`RemainAfterExit=yes`).
  Was dann am Ausgang steht (etwa ein LO-Restträger wie in R10, docs/11:307-320), zeigt nur das SDR. Gedämpft
  wird der Sender erst mit `b /root/hnap/hnap_up.sh stopp` bzw. mit H12 (`b systemctl stop hnap-hochlauf@bs`,
  ExecStop = `hnap_up.sh stopp`). Also nach 0, 1 oder 2 sofort H12. Zum Weitermachen nach einer Berichtigung (etwa
  `HNAP_PL_ARGS` bei 2): `b systemctl stop hnap-hochlauf@bs`, berichtigen, `b systemctl start hnap-hochlauf@bs`
  (H1–H10), dann wieder H11.

### H12 — Beenden und zurück zu TETRA

- **Befehl:**
  ```sh
  b systemctl stop hnap-hochlauf@bs     # PartOf: zuerst hnap-pl@bs, dann ExecStop = hnap_up.sh stopp
  b journalctl -u hnap-hochlauf@bs -b --no-pager | tail -5
  b reboot                              # tetra-hochlauf ist aktiviert und lädt TETRA (docs/11:874)
  ```
- **Erwartet:** `hnap_up: stopp: CTRL <- 0 (rf_enable aus)` (über `hnapctl -d mem wr CTRL 0`, nur bei geladenem
  HNAP-Bitstrom) und `hnap_up: gestoppt: TX1/TX2 -89 dB`. Nach dem Neustart (30–42 s bis zur neuen `boot_id`,
  docs/11:727-728) meldet `b systemctl is-active tetra-hochlauf tetra-bsd tetra-telefon tetra-web` viermal `active`
  (am 2026-11-22 waren alle vier 44 s nach dem Neustart aktiv:
  TV2/results/2026-11-22_auslieferung_850f9e3/board_192.168.2.156.txt:46); damit ist auch die vor H0 angehaltene
  Bedienoberfläche zurück. Die HNAP-Einheiten starten nicht, sie haben keinen `[Install]`-Abschnitt.
- **Abbruchkodes:** `hnap_up.sh stopp` endet immer mit 0 (außer Aufruf 2, auch dann gedämpft).
- **Dann:** War der Start gescheitert (Einheit `failed`), läuft kein ExecStop: vor dem Neustart
  `b /root/hnap/hnap_up.sh stopp` und `b systemctl reset-failed hnap-hochlauf@bs`. Kommt TETRA nicht zurück:
  `b systemctl status tetra-hochlauf` sichern und den Betreiber rufen.

## 3. Abbruchkodes

| Programm | Kode | Schritt | Bedeutung | Was dann |
|---|---|---|---|---|
| `hnap_up.sh` | 0 | – | Hochlauf fertig bzw. `stopp` erledigt | weiter mit H11 bzw. H12 |
| `hnap_up.sh` | 2 | Aufruf | unbekannte Option, `-r` fehlt, Befehl fehlt, Option ohne Wert; dämpft TX1/TX2 ebenfalls (anders als TETRA, docs/abweichungen/ap54.md T13) | `HNAP_UP_ARGS` in `/etc/hnap/hnap.env` prüfen |
| `hnap_up.sh` | 3 | H1, H5 | `flags`/`firmware` nicht schreibbar, `state` ≠ operating oder ID ≠ 0x484e4150 | Bitstrom prüfen (H1), zurück zu TETRA (H12) |
| `hnap_up.sh` | 4 | Vorprüfung | Wertebereich (`-g`, `-t`, `--vcxo`, LO, `-d`), Bitstrom, FIR-Datei oder hnapctl fehlt | `hnap.env` bzw. Übertragung (H1) berichtigen |
| `hnap_up.sh` | 5 | H2 | insmod scheitert | dmesg sichern, H12 |
| `hnap_up.sh` | 6 | H2, H6 | kein `ad9361-phy` nach dem Binden bzw. nach Laden #2 | dmesg sichern, H12 |
| `hnap_up.sh` | 7 | H3, H4, H6, H7, H10 | Schreiben/Rücklesen abweichend, FIR abgewiesen, adi-setup ≠ 0, rf on ≠ 0 | Abbruchzeile ist Befund (M3 bzw. R1), H12 |
| `hnap_up.sh` | 8 | H8 | VCXO-GPIO 1011–1013 nicht verfügbar | ohne `--vcxo` weiter oder H12 |
| `hnap_up.sh` | 9 | H1, H5 | `/dev/mem` belegt | `fuser -v /dev/mem`, Zugreifer beenden |
| `hnap_up.sh` | 10 | H9 | Gesundheitsgatter nach 3000 ms nicht erfüllt | `messpunkte.sh` (M1), H12 |
| `hnap_pl` | 0 | H11 | Ende durch SIGTERM/SIGINT (`systemctl stop`) | Sender nicht gedämpft (H11 „Dann“): H12 bzw. `hnap_up.sh stopp` |
| `hnap_pl` | 1 | H11 | PL-Gerät nicht zu öffnen bzw. Start gescheitert | Sender nicht gedämpft: H12 bzw. `hnap_up.sh stopp`; `-d mem`, `/dev/mem` prüfen |
| `hnap_pl` | 2 | H11 | Aufruf | Sender nicht gedämpft: H12 bzw. `hnap_up.sh stopp`; `HNAP_PL_ARGS` prüfen |
| `hnap_pl` | 3 | H11 | Taktwächter: `STAT_LCLK_HZ` außerhalb 85899 ± 9; `CTRL.rf_enable` gelöscht, TX1 auf −89 dB beauftragt | `messpunkte.sh` (M1), H12 |
| `uebertrage.sh` | 0 | H1 | alle Dateien übertragen und geprüft, `daemon-reload` | `h0_inventur.sh --dateien` am Board |
| `uebertrage.sh` | 1 | H1 | Board: mkdir, scp, sha256 abweichend, chmod/mv, daemon-reload | Meldung lesen; alte Datei bleibt |
| `uebertrage.sh` | 2 | H1 | `BOARD` oder `SSHPASS` fehlt, Argument | Umgebung setzen (Abschnitt 1) |
| `uebertrage.sh` | 3 | H1 | Quelle abgewiesen: Bitstrom veraltet oder nicht `result=bit_ok`, Programm nicht statisch bzw. kein 32-Bit-ARM (EABI5), Einheit in `sw/deploy` nicht `hnap-*.service`, Datei fehlt | neu bauen bzw. fremde Einheit aus `sw/deploy` entfernen; am Board nichts geändert |
| `h0_inventur.sh` | 0 | H0 | H0 erfüllt (mit `--dateien`: Dateien vollständig) | H1 bzw. Start H1–H10 |
| `h0_inventur.sh` | 1 | H0 | Befund (Dienst aktiv, `/dev/mem` belegt, `state`, Kernel, Dateien) | Abhilfe aus der Ausgabe |
| `h0_inventur.sh` | 2 | H0 | Aufruf | nur `--dateien` ist erlaubt |
| `messpunkte.sh` | 0 | M1–M6 | alle Befehle mit Kode 0, Block angehängt | – |
| `messpunkte.sh` | 1 | M1–M6 | ein Befehl mit Kode ≠ 0 bzw. kein `ad9361-phy` | Block lesen, Befund |
| `messpunkte.sh` | 2 | M1–M6 | Aufruf, Datei nicht beschreibbar | Pfad prüfen |

Jeder Abbruch von `hnap_up.sh` setzt TX1 und TX2 vorher auf −89 dB, sofern `ad9361-phy` existiert.

## 4. Messpunkte M1–M7 (docs/11:879-887)

| Messpunkt | Inhalt | Ort der Aufzeichnung |
|---|---|---|
| M1 | `STAT_LCLK_HZ`, `STAT_STROBE` bei 2,048 MS/s | `messpunkte.sh` (`status`, `check-clk 85899 9`); Journal H9 (`gesund …`) |
| M2 | `dmesg` beim Binden; `0x79020400/0414/0454` vor den eigenen Schreibvorgängen | Journal `hnap-hochlauf@bs` (`hnap_up: M2: …`, nach H3); `messpunkte.sh` (Stand nach H7) |
| M2b | ADI-Kerne nach Laden #2, vor adi-setup | Journal `hnap-hochlauf@bs` (`hnap_up: M2b: …`) |
| M3 | `rx_path_rates`/`tx_path_rates`, Rücklesewert der Rate, BBPLL | Journal (`hnap_up: M3 H4:`, `M3 H6:`, Rücklesezeilen H4/H6); `messpunkte.sh` (M3) |
| M4 | LO-Rest des UE am BS-Eingang ohne Sendeauftrag (R10) | SDR – Formularzeile unten |
| M5 | Frequenzablage je Board ohne/mit DAC5311 (R6) | SDR – Formularzeile unten |
| M6 | `CNT_LATE` bei AGC- und LO-Verstellung (R5) | `messpunkte.sh` (M6); Journal `hnap-pl@ue` mit `--lo-correct` (`[CLIENT] LO nachgestimmt … CNT_LATE …`) |
| M7 | `rach_timing`, `LAT_LOOP` im Kabelaufbau (`UL_OFFSET_SMP`/`RX_OFFSET_SMP`) | `messpunkte.sh` (`status`: `LAT_LOOP`); `rach_timing` gibt die BS nicht aus, am UE steht der daraus gemeldete Wert in `TIMING_ADVANCE` (`sw/phy_pl_bs.c:277-278`, `HNAP4PlutoSDR/src/mac/mac_bs.c:118-119`, `sw/phy_pl_ue.c:77`) – Formularzeile unten |

**Formular** (je Sitzung ausfüllen; Zeit vom Host, `boot_id` aus `messpunkte.sh`):

| Messpunkt | Board / Rolle | boot_id | Host-Zeit | Messwert | Bemerkung |
|---|---|---|---|---|---|
| M4 | UE (`rf_enable`, ohne Sendeauftrag) | | | Pegel auf der UL-Mitte am BS-Eingang: ___ dBm; EVM Bin 0: ___ | |
| M5 | Board 1 ohne / mit `--vcxo 141` | | | Ablage ___ Hz / ___ Hz | |
| M5 | Board 2 (TCXO) | | | Ablage ___ Hz | |
| M7 | BS + UE im Kabelaufbau | | | `rach_timing` ___; `LAT_LOOP` ___ | |

## 5. Regeln

- Keine openwifi-Skripte ausführen (wgd.sh, load_fpga_img.sh, rf_init*.sh; docs/11:500-501).
- Nichts Langlaufendes aus der SSH-Sitzung starten: ein dort gestarteter Prozess endet beim Abmelden; `hnap_pl`
  nur als Einheit (docs/11:501-502; TV2 15_BUILD_DEPLOY.md:1127-1134).
- Beenden nur mit `systemctl stop`: SIGKILL lässt das Sendebit stehen (docs/11:502-503). Nach einem `kill -9`
  immer `b /root/hnap/hnap_up.sh stopp`.
- A/B-Vergleiche nur innerhalb einer Sitzung, nie gegen einen Wert einer früheren Sitzung (docs/11:877).
- Die Board-Uhr geht falsch: Zeitstempel nur vom Host; die Sitzung erkennt man an der `boot_id` (docs/11:505).
- TETRA nur anhalten, nie deaktivieren; die HNAP-Einheiten nie aktivieren (sie haben keinen `[Install]`-Abschnitt).
- Die TETRA-Bedienoberfläche bleibt während der ganzen HNAP-Sitzung angehalten (`systemctl stop tetra-web`,
  Abschnitt 1; H0 prüft es); der Rückweg zu TETRA ist der Neustart in H12 (docs/11:874), nicht das Starten einzelner
  TETRA-Einheiten. Eine automatische Sperre zwischen HNAP- und TETRA-Einheiten (`Conflicts=`) gibt es bewusst nicht;
  das ist eine offene Entscheidung (docs/abweichungen/ap55.md §9).
- Endet `hnap_pl` (Kode 0, 1 oder 2), ist der Sender nicht gedämpft: sofort H12 bzw. `hnap_up.sh stopp` (H11).
- Laufende Dateien nie direkt überschreiben; `uebertrage.sh` überträgt unter `.neu` und benennt dann um.
- Externe 10-W-Endstufe abgeklemmt; TX1 beginnt bei −60 dB, TX2 bleibt auf −89 dB.

## 6. UIO erst nach stabilem Betrieb mit -d mem

Erst wenn H0–H12 mit `-d mem` stabil laufen, den UIO-Weg angehen (docs/11:889-890): das **laufende** DT sichern und
erweitern (Basis aus `/boot` bzw. `/proc/device-tree`, nicht `kernel.patch`; vorher die Bootpartition sichern;
Kopfkommentar `sw/dt/hnap_uio.dtsi`), Bootargument `uio_pdrv_genirq.of_id=generic-uio`, dann `/proc/interrupts`
lesen (R7, D07 O4/O13). Bis dahin bleibt `-d mem` in beiden Einheiten.

## 7. Kennwerte (aus sw/hnap_up.sh, von tb/ap55 gegen das Skript geprüft)

| Kennwert | Wert | Stelle in sw/hnap_up.sh |
|---|---|---|
| Taktsoll STAT_LCLK_HZ | 85899 ± 9 | `GESUND`, Werte 1 und 2 |
| Gatterfrist / Raster | 3000 ms / 100 ms | `GESUND`, Werte 3 und 4 |
| Stummpegel TX1/TX2 | −89 dB | `TX_STUMM` |
| TX1-Vorgabe | −60 dB | `TX1` |
| RX-Vorgabe | 40 dB | `RXGAIN` |
| DAC5311-GPIO CS / SCLK / DIN | 1011 / 1012 / 1013 | `GPIO_CS`, `GPIO_CLK`, `GPIO_DIN` |

## 8. Nur am Gerät

Ausführung aller Schritte H0–H12; systemd 247 des Abbilds (geprüft wurde mit systemd 255 am Host); Netzzugang mit
ssh/scp im Labor; M4 (R10, AP-61), M5 (R6), M7 im Kabelaufbau; UIO-Bindung und IRQ-Nummer (R7, D07 O4/O13); was
nach dem Ende von `hnap_pl` mit Kode 0, 1 oder 2 am Ausgang steht (H11, SDR).
