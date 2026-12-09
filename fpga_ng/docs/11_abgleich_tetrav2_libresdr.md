# 11 — Abgleich des HNAP-Board-Stands mit TETRA-V2 und hz12/libresdr

> **[Korrektur]** **Stand 2026-11-25: umgesetzt**, soweit ohne Gerät möglich. Die Vorschläge aus §2 sind im Korrekturplan
> `scratch/korrektur/KORREKTURPLAN.md` in sieben Paketen (AP-56, AP-42, AP-51…AP-55) umgesetzt und unabhängig abgenommen,
> AP-42 und AP-51…AP-55 nachgeschärft (~~AP-56 nicht; offene kleine Befunde ARCH §16.2 Nr. 50~~ **[Korrektur]** AP-56 im Nachtrag vom 2026-11-25, ARCH §19.10); Ergebnis, Bau-Zahlen und Nutzerentscheidungen stehen in `docs/ARCHITEKTUR.md` §19. „Umgesetzt“
> heißt: gegen Attrappen, Simulation und den einen neuen Vivado-Bau geprüft – **am Gerät ist nichts davon gelaufen**
> (Nur-am-Gerät-Punkte: ARCH §16.1). Der Satz „umgesetzt ist keiner“ unten beschreibt den Stand vom 2026-11-24; der
> übrige Text ist nicht umgeschrieben, je Befund steht in §2 eine Zeile **[Korrektur]**. Bestätigte Punkte B1–B15
> brauchten keine Umsetzung (B1/B2 und B8 sind in ARCH §16.1 Nr. 1 und §16.3 Nr. 24, 35 übernommen).
> **Zeilenangaben** `docs/11:NNN` in allen anderen Dateien (Paketdateien, Korrekturplan, ARCH, PLAN, D07,
> Quelltextkommentare, auch unter `board/`) meinen die Fassung vom 2026-11-24 ohne diesen Block und ohne die
> [Korrektur]-Zeilen in §2 (erhalten als `scratch/korrektur/schluss/vorher/11_abgleich_tetrav2_libresdr.md`).
> Umrechnung: neue Zeile = alte Zeile + 41 (dieser Block) + 2 für jeden Befund F1–F6, R1–R11, C1–C7, dessen
> Überschrift oberhalb der zitierten Zeile steht; also + 75 für die alten Zeilen 323–474 (Text von R11 und §2.3)
> und + 89 ab der alten Zeile 522 (nach C7: §3 bis §6). Zeilenangaben **in diesem Dokument** auf `ARCHITEKTUR.md` und `docs/07_libresdr_plattform.md` meinen ältere Fassungen: für D07 die Fassung vom 2026-11-23 (`scratch/korrektur/schluss/vorher/07_libresdr_plattform.md`; heute liegen dieselben Stellen bis zu 79 Zeilen tiefer), für ARCH einen Arbeitsstand vom 2026-11-24 während der Stufe-4-Konsolidierung, der weder `scratch/stufe4/vorher/ARCHITEKTUR.md` noch `scratch/korrektur/schluss/vorher/ARCHITEKTUR.md` entspricht (Beispiel R8: hier zitiert als `ARCHITEKTUR.md:1457`, dort Zeile 1080 bzw. 1474, heute §15 R8). Maßgeblich sind die jeweils genannten Abschnitte und Kennungen.
>
> | Befund | Umsetzung bzw. Einordnung |
> |---|---|
> | F1 | umgesetzt in AP-54 |
> | F2 | umgesetzt in AP-54 |
> | F3 | umgesetzt in AP-51 (Aufruf in AP-54 H7) |
> | F4 | umgesetzt in AP-51, AP-52, AP-54 |
> | F5 | umgesetzt in AP-54 und AP-52 |
> | F6 | umgesetzt in AP-42 |
> | R1 | umgesetzt in AP-51 und AP-54 |
> | R2 | umgesetzt in AP-54 |
> | R3 | umgesetzt in AP-54 |
> | R4 | Code-Teil umgesetzt in AP-54, Formular in AP-55; Messung nur am Gerät |
> | R5 | umgesetzt in AP-52 |
> | R6 | umgesetzt in AP-42 und AP-54; Wirkung nur am Gerät |
> | R7 | umgesetzt in AP-55; UIO/IRQ nur am Gerät |
> | R8 | umgesetzt in AP-53 |
> | R9 | umgesetzt in AP-42 (nur Kommentar) |
> | R10 | nur am Gerät |
> | R11 | zurückgestellt |
> | C1 | umgesetzt in AP-54 |
> | C2 | umgesetzt in AP-42 und AP-54 |
> | C3 | umgesetzt in AP-51 und AP-54 |
> | C4 | umgesetzt in AP-55 |
> | C5 | Nutzerentscheidung |
> | C6 | Software-Teil umgesetzt in AP-52; RTL-Tor zurückgestellt |
> | C7 | Nutzerentscheidung |

Stand 2026-11-24. Anlass: Hinweis des Nutzers auf zwei Quellen mit Board-Wissen zum LibreSDR (Zynq XC7Z020 + AD9363):
das eigene TETRA-V2-Projekt (läuft seit 2026-10-15 auf demselben Board) und den PlutoSDR-Firmware-Port
`hz12opensource/libresdr`. Verglichen wird der HNAP-Stand unter `fpga/board/`, `fpga/sw/`, `docs/ARCHITEKTUR.md`
(§4, §9, §15, §16), `docs/07_libresdr_plattform.md`, `tb/ap41/RESULT.md`, `tb/ap50/RESULT.md` und `UEBERGABE.md` §7.

Alle Quellen wurden nur gelesen. Dieses Dokument ändert keine Datei des HNAP-Stands. Die Änderungsvorschläge in §2
sind Vorschläge; umgesetzt ist keiner.

---

## 0. Quellen, Kürzel, Belegklassen

| Kürzel | Ort |
|---|---|
| (ohne Präfix) | `/home/kevin/claude-ralph/hnap/fpga/` (HNAP-FPGA-Stand) |
| `TV2/` | `/home/kevin/claude-ralph/tetra-v2/` |
| `EK-LOG` | `TV2/results/2026-10-15_erstkontakt/run_1/rohlog/board_protokoll.txt` (Rohprotokoll Erstkontakt) |
| `EK` | `TV2/results/2026-10-15_erstkontakt/PROTOKOLL.md` |
| `G64-LOG` | `TV2/results/2026-10-18_g64_board/run_1/rohlog/board_protokoll.txt` |
| `HZ/` | `/home/kevin/claude-ralph/hnap/refs/libresdr-hz12/` (`patches/hdl.diff`, `linux.diff`, `u-boot-xlnx.diff`, `fw.diff`, `buildroot.diff`) |
| `SCH S.n` | Schaltplan `HZ/zynqsdr_rev5.pdf`, Seite n (gelesen über die Notizen `N-HZ`) |
| `ADIHDL/` | `/home/kevin/openwifi/openwifi-hw/adi-hdl/library/` (die vom Bau benutzte ADI-Bibliothek) |
| `LSDR/` | `/home/kevin/openwifi/openwifi-libresdr/` |
| `K419/` | `/home/kevin/Original/ADI/kernel/linux/` (ADI-Kernel 4.19, nur Vergleich; Gleichheit mit dem Board-Kernel 5.10 **nicht geprüft**) |
| `N-PLAT`, `N-DEPL`, `N-LESS`, `N-HZ` | Notizen `scratch/abgleich/tetra-plattform.md`, `tetra-deploy-linux.md`, `tetra-lessons.md`, `hz12.md` |

Belegklassen in den Tabellen und Befunden:

- **[GERÄT]**: laut Quelle am LibreSDR gemessen oder erprobt (TETRA-V2, Oktober/November 2026).
- **[GERÄT-V1]**: Messung am Vorgängersystem TETRA-V1 (April/Mai 2026, ebenfalls LibreSDR).
- **[AUTOR]**: nur Aussage des hz12-Autors, ohne Messdatei.
- **[SCHALTPLAN]**: aus `zynqsdr_rev5.pdf`, nicht am Gerät nachgemessen.
- **[CODE]/[ENTWURF]**: steht so im Quelltext oder Entwurf, nicht erprobt.
- **[ABLEITUNG]**: meine Folgerung aus den genannten Belegen; ausdrücklich keine Messung.

Hinweis zur Belegdichte: HNAP selbst ist **nie am Gerät gelaufen** (`UEBERGABE.md:69`, `tb/ap41/RESULT.md:292-294`,
`tb/ap50/RESULT.md:193-195`). Jede HNAP-Aussage zum Gerät ist deshalb [ENTWURF].

---

## 1. Kurzfassung

**Was die Quellen bestätigen.** Das HNAP-Stiftbild (alle 51 Stifte zum AD9363 und die beiden LEDs, IOSTANDARD, LVDS-Polarität),
die Bauform CLG400, die `axi_ad9361`-Parameter, `l_clk` als IP-Kerntakt, die Adressen `0x7902_0000`/`0x43C0_0000`,
2R2T mit `R1_MODE = 0`/`RATE = 3`/`dac_data_sel = 2`, der Ladeweg `.bit.bin` über den FPGA-Manager und der
`/dev/mem`-Rückfall decken sich mit dem, was TETRA-V2 seit Wochen am Gerät fährt (B1–B15).

**Was HNAP am Gerät scheitern ließe** (Fehler, §2.1). `sw/hnap_up.sh` lädt das Treibermodul nicht (F1), lädt den
Bitstrom nicht in der erprobten Zweifachfolge (F2), löst die Kern-Resets der ADI-IP nicht (F3), ruft ein `devmem`
auf, das es im Abbild nicht gibt (F4), und schaltet TX2 nie stumm (F5). Der Bitstrom treibt als „PTT“ den
Steuereingang `CTRL_IN0` des AD9363 (F6); eine PTT-Leitung gibt es auf der Platine nicht.

**Was ungedeckt ist** (Risiken, §2.2). Am wichtigsten: der Kanalwert `0x251` schaltet die IQ-Korrektur ein und
liefert nach einem Bitstrom-Laden Nullen, solange niemand die Koeffizienten neu schreibt (R1). Weitere Punkte:
das AD9361-FIR bei 2,048 MS/s ist auf diesem Board nie betrieben worden (R4). Die sysfs-Schreibzeiten (TX-LO 1,4 s)
fallen in den Echtzeit-Faden (R5). Ohne VCXO-Abgleich lag Board 1 bei etwa −14 ppm, das sind etwa −6 kHz bei
440 MHz und deutlich mehr als der CFO-Fangbereich von ±1,6 kHz (R6). Der UIO-/DT-/IRQ-Weg ist ganz unerprobt (R7).

**Was sich übernehmen lässt** (Chancen, §2.4): der TETRA-Hochlauf B1–B12 als Vorlage, der VCXO-Abgleich über den
DAC5311, das Gesundheitsgatter, der systemd-Betrieb und die Board-Verwaltung. Als ungeprüfte Möglichkeit für eine
Gegenstelle mit Original-HNAP kommt die hz12-Firmware hinzu.

Ein Rezept für die erste Inbetriebnahme auf dem erprobten TETRA-Weg steht in §5.

---

## 2. Befunde

Schwere: **fehler** = HNAP widerspricht einer erprobten Quelle; **risiko** = HNAP-Annahme durch die Quellen nicht
gedeckt; **bestätigt** = offene HNAP-Frage positiv beantwortet; **chance** = übernehmbares erprobtes Verfahren.

### 2.1 Fehler

#### F1 — `hnap_up.sh` lädt das AD9361-Treibermodul nicht

**[Korrektur]** (2026-11-25) umgesetzt in AP-54: `treiber` in `sw/hnap_up.sh` nach `tetra_hochlauf.sh:145-164`: `insmod` über `HNAP_INSMOD` nur ohne `ad9361-phy`, idempotent (`docs/abweichungen/ap54.md` §1).

- **Ort:** `sw/hnap_up.sh:66-78` (`rebind spi ad9361 spi0.0`).
- **Aussage:** Das Skript setzt einen geladenen Treiber `ad9361` voraus. Im openwifi-Abbild ist der Treiber ein
  Modul, das beim Start **nicht** geladen ist; `/sys/bus/spi/drivers/ad9361/` gibt es dann nicht, `echo … > bind`
  scheitert, und das Skript bricht beim ersten Lauf nach jedem Neustart in Schritt 2 ab.
- **Beleg:** [GERÄT] `EK-LOG:21-22` (`lsmod` leer), `EK-LOG:43-45` (Modul `/root/kernel_modules32/ad9361_drv.ko`),
  `EK-LOG:85` (`spi0.0` ohne Treiber), `EK-LOG:156-167` (`CONFIG_AD9361=m`); TETRA lädt es selbst:
  `TV2/deploy/tetra_hochlauf.sh:43,145-164`, `TV2/docs/spec/01_PLATFORM.md:795` (B2).
- **Änderung:** Schritt 2 von `sw/hnap_up.sh` nach `tetra_hochlauf.sh:145-164` umbauen: nur wenn kein `ad9361-phy`
  existiert `lsmod | grep -q '^ad9361_drv ' || insmod /root/kernel_modules32/ad9361_drv.ko`, `udevadm settle`,
  `driver_override` leeren, `spidev` lösen, 0,5 s, Bind (ein ENODEV nur melden, F12 in `EK:151-152`), 3 s,
  `udevadm settle`, dann auf `ad9361-phy` prüfen. Ein schon gebundenes `ad9361` **nicht** lösen (siehe R2).

#### F2 — Bitstrom nicht in der erprobten Zweifachfolge geladen

**[Korrektur]** (2026-11-25) umgesetzt in AP-54: Laden #1 → Treiber → stumm → Konfiguration #1 → Laden #2 → stumm + Konfiguration #2 → ADI-Kerne; `--twice` entfällt.

- **Ort:** `sw/hnap_up.sh:53-64` (`--twice` optional, zwei Ladevorgänge direkt hintereinander vor dem Treiber);
  `docs/ARCHITEKTUR.md:1296-1297`; `docs/07_libresdr_plattform.md:558-559`.
- **Aussage:** Erprobt ist die Folge Laden #1 → Treiber → TX stumm → AD9361-Konfiguration → Laden #2 → stumm +
  identische Konfiguration → ADI-Kernregister. Ein einzelner Ladevorgang machte das Board nach der
  AD9361-Konfiguration unansprechbar; die Ursache ist offen. HNAP lädt standardmäßig einmal; mit `--twice` lädt es
  zweimal **vor** dem Treiber, und genau das ist nicht die erprobte Folge.
- **Beleg:** [GERÄT-V1] `TV2/docs/spec/01_PLATFORM.md:823-833` (MESS 2026-05-17); [GERÄT] jede V2-Inbetriebnahme mit
  B1–B6, `TV2/docs/spec/01_PLATFORM.md:794-806`, `TV2/deploy/tetra_hochlauf.sh:223-231`; Kevin 2026-11-07: Ursache
  nicht weiter verfolgen, Folge verbindlich (`N-LESS`, Bring-up). Wartezeit 2 s nach jedem Laden vor dem Lesen von
  `state` (`tetra_hochlauf.sh:139`; Begründung dort nur [CODE], `01_PLATFORM.md:2194`).
- **Änderung:** `sw/hnap_up.sh` auf die Folge in §5 (H1–H7) umstellen; `--twice` entfällt. Nach Laden #2 den Treiber
  **nicht** neu binden (TETRA tut es nicht, `tetra_hochlauf.sh:227-230`), sondern AD9361 erneut konfigurieren und alle
  ADI-Register selbst schreiben (F3, R1). `ARCHITEKTUR.md` §9 und D07 §7.3 entsprechend korrigieren.

#### F3 — Die Kern-Resets der ADI-IP (`RSTN`) werden nie gelöst

**[Korrektur]** (2026-11-25) umgesetzt in AP-51 (Aufruf in AP-54 H7): `hnapctl adi-setup` schreibt den TETRA-Satz mit RSTN `0x0040`/`0x4040` = 3, erst alle 11 Register, dann alle 11 zurücklesen.

- **Ort:** `sw/pl_radio.c:115-144` (`pl_adi_setup`), `sw/hnap_up.sh:105-120`, Registerliste
  `docs/07_libresdr_plattform.md:711-714`.
- **Aussage:** HNAP schreibt `0x7902_0040` (ADC-`RSTN`) und `0x7902_4040` (DAC-`RSTN`) nicht. Nach jedem Laden
  stehen beide auf 0, und ADC- und DAC-Kern bleiben im Reset, bis jemand `0x3` schreibt. Im HNAP-Ablauf tut das nur der
  Treiber nebenbei: `dig_tune` beim Binden von `cf_axi_adc`, der TX-Teil nur dann, wenn der RX-Abgleich gelingt. Nach
  Laden #2 ohne Neubinden (F2) schreibt es niemand. Folge: `adc_valid`/`dac_valid` bleiben aus, und
  `hnapctl check-clk` scheitert.
- **Beleg:** [GERÄT] TETRA schreibt nach jedem Laden `0x0040 = 0x3` und `0x4040 = 0x3` und liest zurück
  (`TV2/docs/spec/07_PS_PL_CONTRACT.md:1967,1974,1981-1983`; B7/B8 „Core-/MMCM-Reset lösen“, `01_PLATFORM.md:800-801`).
  [CODE] Rücksetzwert 0: `ADIHDL/common/up_adc_common.v:145-146,239-242`. [GERÄT] Nach dem Laden stehen die
  Kanalregister auf Rücksetzwert: `0x0000_0000`, gelesen 2026-11-08 (`07_PS_PL_CONTRACT.md:1972`). Treiberpfad [CODE]:
  `K419/drivers/iio/adc/ad9361_conv.c:544,638`.
- **Änderung:** In `pl_adi_setup()` und Schritt 5 von `hnap_up.sh` zuerst `0x79020040 = 0x3` und `0x79024040 = 0x3`
  schreiben und zurücklesen. Danach `CNTRL`, Kanäle, `RATE`, `DATA_SEL`; Reihenfolge wie TETRA: ADC-Kern vor DAC-Kern
  (`01_PLATFORM.md:800-801`). D07 §9.4 und ARCH §16 Nr. 21 um RSTN ergänzen.

#### F4 — `devmem` gibt es im Abbild nicht

**[Korrektur]** (2026-11-25) umgesetzt in AP-51, AP-52, AP-54: einziger Codepfad `hnapctl adi-setup` über `/dev/mem`; `pl_adi_setup` entfernt; kein `devmem` in `hnap_up.sh`.

- **Ort:** `sw/hnap_up.sh:106` (`command -v devmem … || die 5`), `:107-119`.
- **Aussage:** Schritt 5 bricht im Standardabbild immer ab.
- **Beleg:** [GERÄT] `which busybox devmem …` findet nur `/usr/bin/busybox` (`EK-LOG:142-152`); „Werkzeug für
  Speicherzugriff … fehlt im Standardabbild“ (`TV2/docs/spec/15_BUILD_DEPLOY.md:1259`, E5); am Erstkontakt
  benutzt: `busybox devmem` (`TV2/results/2026-10-15_erstkontakt/dossier_einlesen.md:258,387-391`).
- **Änderung:** Schritt 5 nicht in der Shell, sondern über `pl_adi_setup()` ausführen, als neuer Unterbefehl
  `hnapctl adi-setup [--dac-sync]` (ein Codepfad statt zwei). Hilfsweise `busybox devmem` statt `devmem`.

#### F5 — TX1 und TX2 werden beim Hochlauf nicht stummgeschaltet

**[Korrektur]** (2026-11-25) umgesetzt in AP-54 und AP-52: TX1 und TX2 auf −89 dB direkt nach dem Treiber, nach Laden #2, bei jedem Abbruch (sofern `ad9361-phy` existiert) und in `stopp`; `pl_radio` schreibt nie `out_voltage1`.

- **Ort:** `sw/hnap_up.sh:89-103` (nur `out_voltage0_hardwaregain = -10`), `sw/pl_radio.c:108-112` (nur Kanal 0),
  `sw/hnap_up.sh:51` (`die` ohne Stummschalten).
- **Aussage:** TX2 sendet auf diesem Board. Nach dem Binden steht TX2 auf −10 dB, und HNAP setzt ihn nie. Bis zu
  Schritt 5 steht `dac_data_sel` auf dem Rücksetzwert; dann sendet der Kern nur den LO-Träger, auf TX1 mit −10 dB und
  auf TX2 dauerhaft.
- **Beleg:** [GERÄT] TX2 wirksam, −10 → −60 dB ändert den Pegel um 6,7 dB, nach dem Binden −10 dB (`EK:113-117`,
  `G64-LOG:3722`); `DATA_SEL = 0` → nur LO-Träger (`07_PS_PL_CONTRACT.md:1978`, `01_PLATFORM.md:800`). TETRA dämpft
  TX1 und TX2 sofort nach dem Binden und bei jedem Abbruch auf −89 dB (`tetra_hochlauf.sh:68-82,166-169,234-237`).
- **Änderung:** Direkt nach dem Binden und nach Laden #2 `out_voltage0_hardwaregain` und
  `out_voltage1_hardwaregain` auf −89 setzen und zurücklesen. TX2 bleibt immer bei −89. Den Betriebspegel nur auf TX1
  erst nach `check-clk` setzen. `die()` schaltet vorher beide stumm. `pl_radio_set_txgain` darf TX2 nie anfassen.

#### F6 — Der „PTT-Stift“ `gpio_ctl[0]` (T10) ist der Steuereingang `CTRL_IN0` des AD9363

**[Korrektur]** (2026-11-25) umgesetzt in AP-42: Vorgabe `PTT_GPIO_CTL0 = 0` (T10 Tristate), optionaler PTT-Ausgang `ptt_ext` an G15 (LVCMOS33) mit `PTT_EXT_G15 = 0` (konstant 0); Neubau WNS +0,213 ns, WHS +0,017 ns.

- **Ort:** `board/hnap_board_top.v:16-18,25-27,96-105` (`PTT_GPIO_CTL0 = 1`), `board/constraints/libresdr_hnap.xdc:41-42`,
  `docs/ARCHITEKTUR.md:1487-1489` (§16 Nr. 4), `tb/ap41/RESULT.md:295`.
- **Aussage:** T10 führt laut Schaltplan das Netz `AD9363_CTRL_IN0`. Die Platine hat keine PA, keinen LNA, keinen
  TX/RX- oder Antennenschalter und keine PTT-Leitung. `MIO0`, mit dem HNAP auf dem Pluto schaltet, ist auf dem LibreSDR
  offen. Mit `PTT_GPIO_CTL0 = 1` treibt der Bitstrom also einen Transceiver-Eingang. Im openwifi-DT ist die
  Pin-Verstärkungssteuerung nicht eingeschaltet; [ABLEITUNG] der Eingang bleibt damit vermutlich wirkungslos, die
  Leitung nützt aber nichts.
- **Beleg:** [SCHALTPLAN] `SCH S.16` (T10 = `AD9363_CTRL_IN0`), `SCH S.9/S.3/S.1` (keine PA/Schalter/PTT; TX1A→J5,
  RX1A→J4), MIO 0 offen (`SCH S.12`) — `N-HZ:88,212,395-399`; hz12 und openwifi nennen T10 ebenso `gpio_ctl[0]`
  (`HZ/patches/hdl.diff:485`); [GERÄT] das Stiftbild mit `gpio_ctl[0] = T10` läuft in TETRA (`01_PLATFORM.md:131-135`);
  openwifi-DT ohne `adi,mgc-rx1-ctrl-inp-enable` (`LSDR/patches/kernel.patch:210-330`, nur Schrittweiten).
- **Änderung:** `PTT_GPIO_CTL0 = 0` als Vorgabe in `board/hnap_board_top.v:26` (openwifi-Zustand, EMIO 40 tristate).
  Wenn eine externe PA geschaltet werden soll: `ptt_o` auf **EXT_GPIO0 = G15** (CN1 Pin 1, Bank 35, LVCMOS33, ohne
  Serienwiderstand, `SCH S.1/S.16`, `N-HZ:122,136`) als neuen Port mit XDC-Zeile legen. ARCH §16 Nr. 4, D07 O6 und
  `UEBERGABE.md` §7 schließen.

### 2.2 Risiken

#### R1 — Kanalwert `0x251` schaltet die IQ-Korrektur ein; ohne Koeffizienten liefert der ADC-Kern Nullen

**[Korrektur]** (2026-11-25) umgesetzt in AP-51 und AP-54: Kanalwert `0x51` in allen vier ADC-Kanälen, ohne IQ-Korrektur; `0x0414`/`0x0454` nur in `adi-dump` gelesen; M2 nach dem Binden, M2b nach Laden #2.

- **Ort:** `sw/pl_radio.c:125-127`, `sw/hnap_up.sh:113`, Herleitung `docs/07_libresdr_plattform.md:261-275`.
- **Aussage:** `0x251` = Enable | Format | Vorzeichen | **IQ-Korrektur** (Bit 9). Ist die Korrektur an, gibt
  `ad_iqcor` `data_i·coeff_1 + data_q·coeff_2` aus. Die Koeffizienten (`0x414 + c·0x40`) stehen nach jedem Laden auf
  0. Nur der Treiber schreibt Einheitswerte, und zwar in `ad9361_post_setup` beim Probe von `cf_axi_adc`. HNAP selbst
  schreibt `0x414` nie. In der erprobten Folge (F2, kein Neubinden nach Laden #2) und bei einer fehlschlagenden Probe
  (TETRA F10) kommen deshalb nur Nullen an. D07 nennt die Korrektur „wertneutral“; das gilt nur, solange die
  Treiberwerte stehen.
- **Beleg:** [CODE] `ADIHDL/common/up_adc_channel.v:217,330-338`, `ADIHDL/common/ad_iqcor.v:182-188`;
  `K419/drivers/iio/adc/ad9361_conv.c:686-693`. [GERÄT] TETRA schreibt `0x51` ohne Korrektur
  (`07_PS_PL_CONTRACT.md:1970-1973`). Nach dem Hochlauf ohne eigenen Schreibvorgang las ein Kanalregister `0x0`
  (`07_PS_PL_CONTRACT.md:1972`), die Treiberwerte überleben das Laden also nicht. Die TETRA-IP hat die
  IQ-Korrektur ebenso eingebaut, weil `ADC_IQCORRECTION_DISABLE` dort auf dem Vorgabewert 0 steht
  (`TV2/scripts/create_bd.tcl:164-180`, `ADIHDL/axi_ad9361/axi_ad9361.v:56`). Der Unterschied liegt also nur im
  Registerwert.
- **Änderung:** `0x51` für Kanal 0 und 1 (`pl_radio.c:127`, `hnap_up.sh:113`), wie TETRA. Wer die Korrektur behalten
  will, schreibt die Koeffizienten selbst: `0x79020414 = 0x40000000`, `0x79020454 = 0x00004000` (Kanäle 2/3 analog)
  und liest sie zurück. Prüfpunkt am Gerät: `0x79020400/0x79020414/0x79020454` nach dem Binden **und** nach Laden #2
  lesen.

#### R2 — Neubinden: Bind-Fehler bricht ab; Lösen eines gebundenen `ad9361`

**[Korrektur]** (2026-11-25) umgesetzt in AP-54: Erfolg nur an `ad9361-phy` gemessen; kein Lösen eines gebundenen `ad9361`, kein Binden von `cf_axi_adc`; Bind-Fehler nur gemeldet.

- **Ort:** `sw/hnap_up.sh:67-72`.
- **Aussage:** (a) Am Gerät scheiterte die Probe von `cf_axi_adc` mehrfach mit −5 (`Tuning RX FAILED!`). Damals hing
  der IP-Kerntakt an FCLK0. HNAP bricht in diesem Fall in Schritt 2 ab. (b) `rebind spi ad9361` löst einen gebundenen
  Treiber, während `cf_axi_adc`/`cf_axi_dds` an ihm hängen. TETRA tut das nie: es überspringt den Schritt, wenn
  `ad9361-phy` existiert. Das Verhalten beim Lösen ist in keiner Quelle belegt. (c) Ein Neubinden von `cf_axi_adc`
  setzt am Ende die Taktkette auf die DT-Vorgabe zurück (`ad9361_set_trx_clock_chain_default`, [CODE]
  `K419/…/ad9361_conv.c:712`). Nach Schritt 3 darf es also nicht mehr vorkommen.
- **Beleg:** [GERÄT] `EK:55,145-147`, `G64-LOG:3734-3743` (2026-10-24, noch mit FCLK0 als IP-Takt); TETRA-Bind
  idempotent: `tetra_hochlauf.sh:145-148`.
- **Änderung:** Erfolg nur an `ad9361-phy` messen. `cf_axi_adc` nicht neu binden; was HNAP von dessen Probe braucht,
  schreibt HNAP selbst (F3, R1). `dmesg` nach dem Binden mitschreiben (Messpunkt M2 in §5).

#### R3 — Rücklesen der Rate verlangt Gleichheit

**[Korrektur]** (2026-11-25) umgesetzt in AP-54: Rate und beide LOs mit ±100 Hz zurückgelesen, mit Ziffernprüfung.

- **Ort:** `sw/hnap_up.sh:85-86` (`[ "$r" = 2048000 ]`).
- **Aussage:** Der Treiber rundet die BBPLL auf ein Raster von 40 MHz/2 088 960. Die rückgelesene Rate kann deshalb um
  1 Hz abweichen. [ABLEITUNG] Für 2,048 MS/s ist das Verhältnis BBPLL/40 MHz = 32·D/625, und der Faktor 5³ kürzt sich
  nie gegen den Modulus 2 088 960 = 2¹³·3·5·17. Die BBPLL wird also gerundet. Ob die Rücklesung dann 2 048 000 oder
  2 047 999 ergibt, hängt von der Rundungsrichtung ab und ist nicht gemessen.
- **Beleg:** [GERÄT] `4 608 000` liest `4 607 999`, beide LOs −2 Hz (`EK-LOG:829-837`); TETRA prüft mit ±100 Hz
  (`tetra_hochlauf.sh:50-53,126`); [CODE] `K419/drivers/iio/adc/ad9361.c:6055-6078`, `ad9361_regs.h:2813`.
- **Änderung:** Rate und beide LOs mit ±100 Hz zurücklesen, wie `tetra_hochlauf.sh:115-128`. Die LOs liest HNAP heute
  gar nicht zurück (`hnap_up.sh:90-97`).

#### R4 — AD9361-FIR bei 2,048 MS/s ist auf diesem Board nie betrieben worden

**[Korrektur]** (2026-11-25) Code-Teil umgesetzt in AP-54, Formular in AP-55; Messung nur am Gerät: FIR-Schreibfehler = Abbruch 7, „Tuning … FAILED“ kein Abbruchgrund, M3 protokolliert `rx/tx_path_rates` und dmesg; Messung M3 am Gerät (ARCH §16.1 Nr. 40).

- **Ort:** `sw/hnap_up.sh:80-87`, `sw/pl_radio.c:75-89`, `docs/ARCHITEKTUR.md:291-292`.
- **Aussage:** Unter 25 MHz/12 ≈ 2,083 MS/s braucht der AD9361 das FIR. TETRA läuft mit 4,608 MS/s ohne FIR und
  hat den RX-FIR ausdrücklich ausgeschlossen. Bei der einzigen TX-FIR-Probe meldete der Treiber
  `Tuning TX FAILED!`, und die BBPLL sprang um −0,21 ppm. Die Daten blieben unverfälscht. [CODE] Beim Einschalten des
  FIR läuft `dig_tune` mit `max_freq = 0`; ein Fehlschlag gilt dann nicht als Fehler, und die gespeicherten
  Verzögerungen werden zurückgeschrieben. [ABLEITUNG] Bei `DATA_CLK` = 8,192 MHz (122 ns Periode) sind die
  Verzögerungsstufen bedeutungslos; die Meldung ist dann harmlos.
- **Beleg:** [GERÄT] `TV2/results/2026-11-12_sdr_pa/README.md:225-253`; RX-FIR-Ausschluss
  `01_PLATFORM.md:2167` (Symptom „decimation 0 in filter config“ ohne Log, [GERÄT-V1]/[ANNAHME]);
  [CODE] `K419/drivers/iio/adc/ad9361.c:4140-4157`, `ad9361_conv.c:617-629`.
- **Änderung:** Keine am Code. Am Gerät Messpunkt M3 (§5): nach FIR und Rate `dmesg`, `rx_path_rates`/
  `tx_path_rates` lesen. Ein `Tuning … FAILED!` beim FIR-Schritt nicht als Abbruch werten. Fehlschlag des
  `filter_fir_config`-Schreibvorgangs mit Meldung festhalten (TETRA-V1-Symptom).

#### R5 — sysfs-Schreibzeiten im SCHED_FIFO-Ereignisfaden

**[Korrektur]** (2026-11-25) umgesetzt in AP-52: sysfs-Schreibvorgänge im Funkfaden `pl_radio_worker` (SCHED_OTHER) über eine zusammenfassende Warteschlange; `gain_control_mode` einmal.

- **Ort:** `sw/hnap_pl_main.c:110-137` (AGC: `pl_radio_set_rxgain`/`set_txgain`, LO: `pl_radio_set_lo` im
  Hauptfaden mit SCHED_FIFO 50), `sw/pl_radio.c:95-107` (`set_rxgain` schreibt bei jedem Aufruf auch
  `gain_control_mode`); Fristen `docs/ARCHITEKTUR.md:151-180` (5,8/7,7 ms).
- **Aussage:** Ein sysfs-Schreibvorgang dauert am Gerät 7 ms (Verstärkung, Betriebsart) bis 1,4 s (TX-LO,
  RF-Bandbreite). [ABLEITUNG] Eine AGC-Verstellung schreibt drei Attribute (`gain_control_mode`, RX- und
  TX-`hardwaregain`); gemessen sind 7 ms für zwei davon, zusammen also etwa 20 ms im Ereignisfaden. Die einmalige
  LO-Nachstimmung (RX- und TX-LO) kostet etwa 1,4 s.
  Beides überschreitet die Fristen.
- **Beleg:** [GERÄT] `EK-LOG:829-837` (TX-LO 1,378 s, RX-LO 0,021 s, `hardwaregain` 0,007 s, `gain_control_mode`
  0,007 s, RF-BW 1,398 s); `TV2/docs/spec/15_BUILD_DEPLOY.md:1017-1018`.
- **Änderung:** sysfs-Zugriffe in einen eigenen Faden ohne Echtzeitpriorität auslagern (Auftrag per Warteschlange);
  `gain_control_mode = manual` nur einmal beim Start setzen. Die LO-Nachstimmung in eine sendefreie Phase legen und
  `CNT_LATE` dabei beobachten (ARCH §16 Nr. 22).

#### R6 — Frequenzablage ohne VCXO-Abgleich größer als der CFO-Fangbereich

**[Korrektur]** (2026-11-25) umgesetzt in AP-42 und AP-54; Wirkung nur am Gerät: DAC5311 an H18/F19/F20 über EMIO 51–53; `hnap_up.sh --vcxo` (H8); Wirkung M5 am Gerät (ARCH §16.1 Nr. 36).

- **Ort:** `docs/ARCHITEKTUR.md:1457` (R8: Fangbereich ±1,6 kHz, Abhilfe LO-Nachstimmung), `board/hnap_board_top.v:19-21`
  und `libresdr_hnap.xdc:5-7` (DAC5311-Stifte nicht geführt), `docs/07_libresdr_plattform.md:129,759` (O7).
- **Aussage:** Die 40-MHz-Referenz ist ein VCTCXO, gestimmt über einen DAC5311 an H18/F19/F20. Ungetrimmt sah Kevin
  die TETRA-Zelle bei ≈ −14 ppm, also etwa −6 kHz bei 440 MHz. HNAP steuert den DAC nicht an. Ob die
  LO-Nachstimmung des UE aus einer Akquisition heraus etwas einfängt, das mehr als eine Unterträgerbreite (4 kHz)
  daneben liegt, ist offen. Board 2 hat laut Kevin einen TCXO; dessen Ablage ist nicht gemessen.
- **Beleg:** [GERÄT] `EK:159-171` (F15: −6 ppm gegen FCLK0, SDR sah ≈ −14 ppm; nach DAC = 141 < 5 Hz Ablage);
  [SCHALTPLAN] `SCH S.3/S.16` (`N-HZ:145`); TCXO auf Board 2: `TV2/results/2026-11-13_tx_6bit/README.md:3-5`.
- **Änderung:** VCXO-Steuerung übernehmen (C2). Bis dahin Board 1 nur mit gesetztem DAC-Wert betreiben, gesetzt über
  einen TETRA-Hochlauf vor dem HNAP-Laden. [ABLEITUNG] Der DAC5311 hält seinen Wert, solange die Leitungen ruhen;
  ob das beim Umladen des PL gilt, ist nicht belegt. Deshalb Messpunkt M5 in §5.

#### R7 — UIO-, DT- und IRQ-Weg am Gerät ohne Vorbild

**[Korrektur]** (2026-11-25) umgesetzt in AP-55; UIO/IRQ nur am Gerät: H0-Inventur (`h0_inventur.sh`: UIO, UIO_PDRV_GENIRQ, TUN, OF_OVERLAY), DT-Kopf auf das laufende DT, Betrieb zuerst mit `-d mem` (ARCH §16.1 Nr. 41).

- **Ort:** `sw/dt/hnap_uio.dtsi:1-25`, `docs/ARCHITEKTUR.md:1298-1300`, `board/scripts/create_bd.tcl:102-103,312,320-321,414`,
  `sw/pl_io_uio.c:28-75`.
- **Aussage:** TETRA ändert weder DT noch Bootargumente und verwendet keinen PL-Interrupt. Belegt ist am Gerät nur
  `CONFIG_OF_OVERLAY` nicht gesetzt. Ob `UIO`/`UIO_PDRV_GENIRQ`/`TUN` im Board-Kernel stehen, hat niemand
  nachgesehen: TETRA hat nicht danach gesucht, und `kernel.patch` stimmt mit dem Board-Kernel nachweislich nicht
  überein, denn der Patch enthält kein `CF_AXI_ADC`, das Board hat `=y`. SPI 29 belegen im openwifi-DT die Knoten
  `sdr` und `rx_intf`. Die Behauptung „geflashtes DT ≠ kernel.patch“ aus `N-DEPL` stützt sich auf die
  40 MS/s nach dem Binden. Die lassen sich auch als Rest des abgebrochenen `dig_tune` erklären, das nacheinander
  25/40/61,44 MS/s einstellt und im Fehlerpfad die Vorgabe nicht zurückschreibt ([CODE]
  `K419/…/ad9361_conv.c:452-466,697-706,712`); sie belegen den DT-Unterschied also nicht.
- **Beleg:** [GERÄT] `EK-LOG:156-167` (Konfigurationsauszug ohne UIO/TUN), `TV2/docs/spec/15_BUILD_DEPLOY.md:1474-1483`
  (kein DT/Overlay), `TV2/scripts/create_bd.tcl:86-94` (kein Fabric-Interrupt);
  [CODE] `LSDR/patches/kernel.patch:689,774` (SPI 29), `docs/07_libresdr_plattform.md:538-546`.
- **Änderung:** Erste Inbetriebnahme ohne DT-Änderung mit `-d mem` (Abfrage, R13/B13). Danach Kernel-Konfiguration
  am Gerät lesen (§5, H0). Für UIO das **laufende** DT als Basis nehmen (aus `/boot` bzw. `/proc/device-tree`) statt
  `kernel.patch`, Sicherung der Bootpartition vorher. `sw/dt/hnap_uio.dtsi:3-6` entsprechend umformulieren.

#### R8 — PS-Software dynamisch gebunden

**[Korrektur]** (2026-11-25) umgesetzt in AP-53: `make -C sw arm-static`: `-march=armv7-a -pthread -static`, Vitis-gcc 11.2.0 mit Triplett-/Versionsprüfung, liquid nur CRC.

- **Ort:** `sw/Makefile:4,34-41` (kein `-static`; `-rpath` auf `ref/prefix`); `tb/ap50/RESULT.md:136`
  (`arm-linux-gnueabihf-gcc`, dynamisch).
- **Aussage:** Das Abbild ist Raspbian (BusyBox 1.30.1-6). Ein dynamisch gebundenes Programm aus einer neueren
  Werkzeugkette kann an der glibc-Version des Abbilds scheitern; das ist nicht geprüft. TETRA bindet alle
  ARM-Programme statisch und betreibt sie so am Gerät.
- **Beleg:** [GERÄT] `TV2/docs/spec/15_BUILD_DEPLOY.md:770-776` (`-O2 -march=armv7-a -static`, „statically linked“),
  `EK-LOG:151` (Raspbian-BusyBox).
- **Änderung:** Zielbau mit `-static -march=armv7-a` (Vitis-2022.2-GCC 11.2 `arm-xilinx-linux-gnueabi` oder
  `arm-linux-gnueabihf`) in `sw/Makefile`. Prüfen, ob `pl_fs_shim.c` (`dlsym(RTLD_NEXT)`) statisch funktioniert;
  sonst `PATCHED=1` (`sw/Makefile:5`).

#### R9 — PS7: MIO-Bank 1 mit 1,8 V (wirkt nur mit eigenem FSBL)

**[Korrektur]** (2026-11-25) umgesetzt in AP-42 (nur Kommentar): R9-Kommentar in `board/scripts/create_bd.tcl`; der Wert 1,8 V bleibt, er wirkt nur mit eigenem FSBL.

- **Ort:** `board/scripts/create_bd.tcl:125-163,204-245,264` (`PCW_PRESET_BANK1_VOLTAGE = LVCMOS 1.8V`).
- **Aussage:** Laut Schaltplan liegt `VCCO_MIO1_501` auf 2,5 V; die RGMII-Notiz des RTL8211E (SELRGV) bestätigt das,
  und hz12 stellt 2,5 V ein. Beim Laden über den FPGA-Manager gilt aber die PS7-Einstellung des FSBL im Abbild. Dort
  sind FCLK0/1/2/3 = 100/200/41,67/41,67 MHz gemessen, und Ethernet läuft mit 1 Gbit/s. Der HNAP-Wert wirkt nur, wenn
  jemand aus `hnap_libresdr.xsa` ein eigenes BOOT.BIN baut. Welche Bankspannung das FSBL des Abbilds setzt, ist
  unbekannt.
- **Beleg:** [SCHALTPLAN] `SCH S.13/S.6` (`N-HZ:172,197-199`), `HZ/patches/hdl.diff:76`; [GERÄT] `EK-LOG:281-302`
  (`clk_summary`, laut `N-DEPL`), `G64-LOG:3730-3733` (RTL8211E, 1 Gbit/s); ARCH §16 Nr. 3
  (`ARCHITEKTUR.md:1484-1486`).
- **Änderung:** Keine für den FPGA-Manager-Weg. Kommentar in `create_bd.tcl:44-46` ergänzen: „vor Bau eines eigenen
  FSBL Bank 1 auf LVCMOS 2.5V (SCH S.13)“.

#### R10 — Ohne geschaltete Sendestufe sendet das UE zwischen den Bursts den LO-Restträger auf die UL-Mitte

**[Korrektur]** (2026-11-25) nur am Gerät: Messung M4 in AP-61, Formularzeile in AP-55 (`sw/inbetriebnahme/ANLEITUNG.md`); danach über eine Endstufe mit PTT an G15 entscheiden (Port `ptt_ext` aus AP-42).

- **Ort:** `UEBERGABE.md:95` (§7, DC-Träger), `docs/ARCHITEKTUR.md:1456` (R7), F6.
- **Aussage:** [ABLEITUNG] Am Gerät belegt sind zwei Dinge: Nulldaten am DAC erzeugen den LO-Träger, und auf der
  Platine gibt es keine schaltbare Sendestufe. Ein UE sendet deshalb zwischen seinen Bursts dauerhaft einen
  Restträger auf der UL-Mittenfrequenz, mit seiner TX-Dämpfung. Bei der BS liegt er auf Bin 0, und Bin 0 trägt bei
  HNAP Daten. Am Pluto mit PTT-geschalteter Endstufe fiel das weg. Zusätzlich sah Kevin einmal nach einem Start einen
  Restträger, der nach zwei Neustarts verschwand; dass die Startkalibrierung die Ursache war, ist nur eine Annahme.
- **Beleg:** [GERÄT] `07_PS_PL_CONTRACT.md:1978`, `01_PLATFORM.md:800`; `TV2/tetra-v2-uebergabe.md:842-846`;
  [SCHALTPLAN] `N-HZ:395-399`.
- **Änderung:** Messung in AP-61: UE mit `rf_enable` und ohne Sendeauftrag, Pegel auf der UL-Mitte am BS-Eingang
  und EVM auf Bin 0. Erst danach entscheiden, ob eine externe PA mit PTT an G15 (F6) oder eine
  Sendepausen-Dämpfung nötig ist. Eine Abschaltung des Senders über den Transceiver (ENSM/TXNRX) ist in keiner
  Quelle erprobt; TETRA fährt reines FDD.

#### R11 — AXI-Slave antwortet bei Zeitüberschreitung mit SLVERR

**[Korrektur]** (2026-11-25) zurückgestellt: SLVERR bleibt in der RTL (Änderung verlangte AP-31/40/41/50 neu); `hnapctl rd`/`wr` sperren SYMTAB bei `rst_tx` und CTX bei `rst_rx` (AP-51, Exit 3); ARCH §16.2 Nr. 47.

- **Ort:** `rtl/hnap_axil_regs.v:9,17,568-571`, `docs/ARCHITEKTUR.md:1091-1102`.
- **Aussage:** TETRA legt fest, dass der PL-Slave **immer** OKAY antwortet. Begründung: ein SLVERR löst auf dem
  ARM einen Datenabbruch aus; Fehlzugriffe zählt stattdessen ein Register. HNAP liefert SLVERR, wenn ein Fenster
  (z. B. CTX) nicht antwortet. Über `/dev/mem` trifft das den Nutzerprozess (SIGBUS) oder bei ungenauem Abbruch den
  Kernel. [ABLEITUNG] Die Folge am Zynq ist Architekturwissen und im Repo nicht gemessen; TETRAs Regel ist [ENTWURF],
  am Gerät geprüft ist nur der Fehlzähler (`EK:54`).
- **Beleg:** `TV2/docs/spec/07_PS_PL_CONTRACT.md:36,182`.
- **Änderung:** OKAY mit Lesedaten 0 plus Fehlerzähler/`ERR_STATUS`-Bit statt SLVERR, oder die Zeitüberschreitung
  unerreichbar machen. Vorher entscheiden, ob AP-31/AP-40 neu abgenommen werden müssen.

### 2.3 Bestätigt

#### B1 — Bauform CLG400; ein −1-Bitstrom läuft auf dem Board

- **Ort:** `board/scripts/build_hw.tcl:9,24`, `docs/ARCHITEKTUR.md:1461,1476-1477`, `UEBERGABE.md:92`.
- **Aussage:** CLG400 ist am Gerät belegt, weil das 400-Ball-Stiftbild läuft. Ein für `xc7z020clg400-1` gebauter
  Bitstrom läuft seit 2026-10-15 auf zwei Boards. Laut Schaltplan ist ein XC7Z020-**1**CLG400**I** bestückt; hz12
  baut für −2. Den Aufdruck belegt keine Quelle. Der HNAP-Bitstrom hat dieselbe Konfigurationslänge wie TETRAs
  (4 045 564 + 4 Byte).
- **Beleg:** [GERÄT] `TV2/toolchain.conf:24-28`, `EK:18-22`; [SCHALTPLAN] `SCH S.11-16` (`N-HZ`), `HZ/patches/hdl.diff:654`;
  `TV2/docs/spec/15_BUILD_DEPLOY.md:122-130` gegen `tb/ap41/RESULT.md:268` (4 045 568 Byte).
- **Änderung:** ARCH §16 Nr. 1, D07 O9, `UEBERGABE.md` §7: „CLG400 belegt; −1 laut Schaltplan, ein −1-Bitstrom läuft;
  Aufdruck offen“. `build_hw.tcl:9` „Bauform am Gerät OFFEN“ entfernen.

#### B2 — Transceiver ist ein AD9363, betrieben mit dem AD9361-Treiber; 430–440 MHz laufen

- **Ort:** D07 O12 (`07_libresdr_plattform.md:764`), ARCH §16 Nr. 1.
- **Beleg:** [GERÄT] Modell `LibreSDR Rev.5 (Z7020/AD9363)` (`EK-LOG:5`), Betrieb auf 430,65/438,25 MHz
  (`EK-LOG:829-837`); [SCHALTPLAN] U5 = AD9363 (`SCH S.3`).
- **Änderung:** O12 schließen. 434,9/439,7 MHz liegen im erprobten Bereich.

#### B3 — Alle AD9363-Stifte, IOSTANDARD und LVDS-Polarität stimmen mit dem erprobten Stiftbild

- **Ort:** `board/constraints/libresdr_hnap.xdc:30-88`.
- **Aussage:** Alle Stifte sind gegen TETRA verglichen (Tabelle §3.2), Stift für Stift, ebenso die Bank-13-Stifte
  `gpio_ctl[3:1]` mit LVCMOS25. Bei LVDS gibt es keine P/N-Vertauschung: jedes `_p` liegt auf dem P-Stift eines
  Paars, und das Schaltplan-Netz `…_P` liegt auf demselben Stift.
- **Beleg:** [GERÄT] `TV2/constraints/libresdr_tetra.xdc:48-141`, `01_PLATFORM.md:131-165` (65 Stifte gegen
  openwifi geprüft, Bitstrom läuft); [SCHALTPLAN] `SCH S.16`, Vivado-Abfrage in `N-HZ:58-79`.
- **Änderung:** keine.

#### B4 — EMIO-Belegung und Linux-GPIO-Nummern

- **Ort:** `board/hnap_board_top.v:10-15,89-117`.
- **Aussage:** Die Belegung stimmt mit TETRA überein: EMIO 20/22 LEDs, 32–39 Status, 40–43 `ctl`, 44 `en_agc`,
  45 `sync`, 46 `resetb`, 47 `enable`, 48 `txnrx`. Am Gerät gilt `zynq_gpio` Basis 906 und EMIO n = GPIO 960 + n.
  Die DT-GPIOs 98–102 (Offset 54 + n) treffen genau EMIO 44–48.
- **Beleg:** [GERÄT] `EK-LOG:137`, `TV2/rtl/tetra_board_top.v:45-66,164-192`, `01_PLATFORM.md:185-198`;
  [CODE] `LSDR/patches/kernel.patch:313-317`.
- **Abweichung ohne Wirkung:** TETRA treibt `enable`/`txnrx` direkt aus EMIO 47/48 (fest 0). HNAP führt sie wie
  openwifi über `up_enable`/`up_txnrx` durch die IP. Im FDD-Betrieb mit ENSM über SPI ist beides gleichwertig.

#### B5 — `axi_ad9361`-Parameter gleich dem erprobten Satz

- **Ort:** `board/scripts/create_bd.tcl:354-374`.
- **Aussage:** ID 0, LVDS, `MODE_1R1T 0`, `MIMO_ENABLE 1`, `TDD_DISABLE 1`, `ADC_INIT_DELAY 30`, `DAC_DDS_DISABLE 1`,
  `DAC_IODELAY_ENABLE 0`, `USE_SSI_CLK 1`, `IODELAY_CTRL 1`, `DELAY_REFCLK_FREQUENCY 200` sind identisch. Die bei HNAP
  ausdrücklich gesetzten `*_DATAFORMAT/DCFILTER/IQCORRECTION_DISABLE = 0` sind die Vorgabewerte, die auch TETRA
  benutzt.
- **Beleg:** [GERÄT] `TV2/scripts/create_bd.tcl:164-180`; [CODE] `ADIHDL/axi_ad9361/axi_ad9361.v:41-70`.

#### B6 — Takte: `l_clk` als IP-Kerntakt, FCLK1 nur `delay_clk`, FCLK0 = 100 MHz am Abbild

- **Ort:** `board/scripts/create_bd.tcl:394-400`, `docs/ARCHITEKTUR.md:287-292`.
- **Aussage:** `axi_ad9361/clk = l_clk` läuft bei TETRA seit 2026-10-26 am Gerät; vorher hatte FCLK0 dort 79
  unsichere CDC-Pfade erzeugt. FCLK0/FCLK1 = 100/200 MHz sind am openwifi-Abbild gemessen. Eine Zeitbasis allein aus
  den `adc_valid`-Strobes, also aus `DATA_CLK`, ist bei TETRA am Gerät exakt: 1 800 Symboltakte je 100 ms,
  4,0000 Abtastwerte je Symbol. Dass HNAP keine FCLK-Takte zählt (ARCH §4.2), folgt demselben Prinzip.
- **Beleg:** [GERÄT] `01_PLATFORM.md:2453-2486`, `EK:18-22`, `EK-LOG:281-302`.

#### B7 — 2R2T: `R1_MODE = 0`, `RATE = 3`, `dac_data_sel = 2`, Strobe alle 4 `l_clk`

- **Ort:** `sw/pl_radio.c:126-131`, `sw/hnap_up.sh:112-118`, `docs/ARCHITEKTUR.md:294-305`.
- **Aussage:** Der Chip läuft in 2R2T-LVDS (Register `0x002 = 0xDC`), also ist `DATA_CLK` = 4 × Abtastrate. Mit
  `RATE = 0` bekam TX1 nur die oberen 6 bit. HNAP setzt alle drei Werte und prüft `STAT_STROBE = 4/4`. Bei
  2,048 MS/s ist `l_clk` dann 8,192 MHz [ABLEITUNG aus der gemessenen Regel, nicht gemessen].
- **Beleg:** [GERÄT] `TV2/results/2026-11-13_tx_6bit/README.md:10-27`, `07_PS_PL_CONTRACT.md:1975-1979`, `EK:61,73`.

#### B8 — `rx_clk` mit 4 ns ist nötig; der 8-ns-Rückfall reichte nicht; `dig_tune` mit `l_clk` am Board plausibel

- **Ort:** `board/constraints/libresdr_hnap.xdc:19-25`, `docs/ARCHITEKTUR.md:381-385,1478-1480,1560-1562`.
- **Aussage:** Der Treiber stimmt die Schnittstelle beim Binden bei hoher Rate ab. Am Gerät ist 40 MS/s belegt
  (`DATA_CLK` 160 MHz = 6,25 ns), [CODE] versucht werden 25/40/61,44 MS/s (bis 245,76 MHz). 8 ns würden das nicht
  decken; HNAPs 4 ns schon. Zum Vergleich: TETRA constraint 53,9 ns. [ABLEITUNG] Die Fehlschläge
  `Tuning RX FAILED!`/−5 sind nur aus der Zeit mit FCLK0 als IP-Takt belegt (2026-10-15, 2026-10-24). Seit `l_clk`
  meldet der Kernel nur noch die erfolgreiche Initialisierung, und die Verzögerungsregister tragen abgestimmte Werte
  (0x006 = 0x02, 0x007 = 0x50 statt der DT-Werte). Für HNAP, das `l_clk` von Anfang an benutzt, ist ein
  erfolgreiches `dig_tune` beim Binden damit wahrscheinlich, aber nicht gemessen.
- **Beleg:** [GERÄT] `G64-LOG:3734-3743`, `01_PLATFORM.md:2563-2568` (MESS 2026-11-03),
  `TV2/results/2026-11-12_sdr_pa/README.md:403-407`; [CODE] `K419/…/ad9361_conv.c:452-466`.

#### B9 — Adressen `0x7902_0000` (64 KiB) und `0x43C0_0000`

- **Ort:** `board/scripts/create_bd.tcl:474-481`, `sw/hnap_regs.h:11-12`.
- **Aussage:** Beide Adressen sind am Gerät belegt: `axi_ad9361` liegt passend zu den DT-Knoten
  `cf-ad9361-lpc@79020000`/`…dds-core-lpc@79024000`, die PL-Apertur ab `0x43C0_0000` ist über GP0 per `/dev/mem`
  ansprechbar (TETRA: 64 KiB, 209 ns je Lesezugriff). HNAPs 256 KiB kollidieren mit keinem Knoten des openwifi-DT,
  dessen Adressen `0x4160_0000`, `0x8040_0000`, `0x83C0_0000` usw. sind.
- **Beleg:** [GERÄT] `EK-LOG:806-810`, `TV2/docs/spec/13_SW_ARCHITECTURE.md:3537-3538`; [CODE]
  `LSDR/patches/kernel.patch:615-821`.

#### B10 — Ladeweg `.bit` → `bootgen -process_bitstream bin` → `/lib/firmware` → FPGA-Manager

- **Ort:** `board/scripts/build_hw.tcl:214-233`, `sw/hnap_up.sh:54-61`.
- **Beleg:** [GERÄT] `TV2/docs/spec/15_BUILD_DEPLOY.md:118-134`, `tetra_hochlauf.sh:130-142`, Ladezeit 62–63 ms
  (`EK:51`). Nach dem Start meldet `fpga0` bereits `operating` (`EK-LOG:13`; dass dies das openwifi-PL ist, ist nur
  eine Hypothese).

#### B11 — PS7-Werte des BD wirken nur über ein FSBL

- **Ort:** `docs/ARCHITEKTUR.md:1484-1486`, `tb/ap41/RESULT.md:297`.
- **Beleg:** [GERÄT] FCLK-Messung nach dem Start (`EK-LOG:281-302`); TETRA ändert BOOT.BIN nie
  (`15_BUILD_DEPLOY.md:1474-1483`) und betreibt seinen Bitstrom mit 512 MiB im BD auf 1 GiB Speicher
  (`01_PLATFORM.md:2366-2388`).

#### B12 — Datenformat und I/Q-Lage

- **Ort:** `docs/ARCHITEKTUR.md:296-299,340-341,377`.
- **Aussage:** RX: 12-bit-Zweierkomplement rechtsbündig, Kanal 0 = I, Kanal 1 = Q von RX1. HNAP nimmt `[11:0]` und
  erweitert das Vorzeichen selbst, ist also unabhängig von `dfmt_se`. TX: wirksam sind `[15:4]`, also
  MSB-ausgerichtet. Am Gerät belegt: ohne Vorzeichenerweiterung sättigt jeder Wert, mit `0x51` liegen die Spitzen
  bei `0x0180`. Die Spektrumslage stimmt: ein Ton bei f_DL + 2,25 kHz erscheint oberhalb der Mitte. Uplink-Bursts
  werden dekodiert. Sende-EVM −22,8 dB.
- **Beleg:** [GERÄT] `EK:58-59,135-141`, `01_PLATFORM.md:2312-2332`; [CODE] `ADIHDL/axi_ad9361/axi_ad9361_tx_channel.v:284`.

#### B13 — `/dev/mem`-Rückfall ohne DT-Änderung trägt

- **Ort:** `sw/pl_io_uio.c:57-61`, `sw/hnap_up.sh:127`.
- **Beleg:** [GERÄT] `CONFIG_DEVMEM=y`, `STRICT_DEVMEM` nicht gesetzt (`EK-LOG:156-167`); TETRA-HAL ausschließlich
  per `/dev/mem`+`mmap`, Abfrage im 2-ms-Raster, seit Wochen im Betrieb (`TV2/sw/hal/tetra_hal.c:229-241`,
  `13_SW_ARCHITECTURE.md:28-30`). Das unveränderte openwifi-DT mit Knoten ohne Gegenstück im PL hat TETRA nicht
  gestört; mögliche Hänger beim Zugriff darauf sind nur Hypothese (`dossier_einlesen.md:131-138`).

#### B14 — ENET-Reset MIO 9, DDR 1 GiB, DDR-Laufzeiten

- **Ort:** `board/scripts/create_bd.tcl:53,64,293-307`.
- **Aussage:** Die Werte stimmen mit Schaltplan, openwifi-DT (`reset-gpios = <&gpio 9 1>`) und den
  TETRA-/hz12-Werten überein: 0,241/0,240/0,216/0,217 und 0,048/0,050/0,249/0,249. hz12 setzt den ENET-Reset
  falsch auf MIO 46. Am Gerät belegt sind nur 1 GiB und die DDR-Größe; die Laufzeiten wirken erst über ein FSBL (B11).
- **Beleg:** [GERÄT] `01_PLATFORM.md:2366-2388`; [SCHALTPLAN] `SCH S.12/S.6`, `N-HZ:212-215`; [CODE] `LSDR/patches/kernel.patch:424`.

#### B15 — HF-Ports: Port A ist beschaltet und DT-Vorgabe

- **Ort:** `sw/hnap_up.sh` (setzt `rf_port_select` nicht).
- **Beleg:** [GERÄT] nach dem Binden `A_BALANCED`/`A` (`G64-LOG:3720-3721`); [SCHALTPLAN] nur RX1A/RX2A/TX1A/TX2A
  beschaltet, TX1A → J5, RX1A → J4 (`N-HZ:385,396-397`).

### 2.4 Chancen

#### C1 — TETRA-Hochlaufskript als Vorlage für `hnap_up.sh`

**[Korrektur]** (2026-11-25) umgesetzt in AP-54: `hnap_up.sh` nach `tetra_hochlauf.sh` mit `stumm`/`abbruch`/`pruefe`/`setze`/`lade`/`treiber` und den Abbruchkodes 2–10.

`TV2/deploy/tetra_hochlauf.sh:55-239`: Funktionen `stumm`/`abbruch` (jeder Abbruch dämpft TX1/TX2),
`setze` (schreiben, Dauer messen, zurücklesen mit Toleranz je Art), `lade` (prüft `fuser /dev/mem`, 2 s Wartezeit),
`treiber` (idempotent), Abbruchkodes je Schritt. [GERÄT] Jede V2-Inbetriebnahme seit 2026-10-15 lief damit.
Vorschlag: `sw/hnap_up.sh` nach diesem Muster neu schreiben (deckt F1–F5, R2, R3).

#### C2 — VCXO-Abgleich über den DAC5311

**[Korrektur]** (2026-11-25) umgesetzt in AP-42 und AP-54: Stifte und EMIO 51–53 wie `tetra_board_top.v:168-170`; Rahmen Wert << 6, MSB zuerst, über GPIO 1011–1013.

Stifte `dac_sync`/`dac_sclk`/`dac_din` = H18/F19/F20, LVCMOS33, an EMIO 51/52/53 (`TV2/rtl/tetra_board_top.v:168-170`,
`TV2/constraints/libresdr_tetra.xdc:139-141`); Linux-GPIO 1011/1012/1013; Rahmen = Wert << 6, MSB zuerst, 16 Takte,
CS low umschließend (`tetra_hochlauf.sh:186-204`). [GERÄT] Board 1: Wert 141 → Ablage < 5 Hz bei 438,25 MHz.
Vorschlag: drei Ports in `board/hnap_board_top.v` (statt der Rückführung `gpio_i[63:51]` dort `gpio_o[53:51]` an die
Stifte), drei XDC-Zeilen, Schritt im Hochlauf mit Wert je Board (Board 1: 141; Board 2 hat einen TCXO, prüfen).
Deckt R6 und D07 O7.

#### C3 — Gesundheitsgatter vor dem Sendefreigabe-Bit

**[Korrektur]** (2026-11-25) umgesetzt in AP-51 und AP-54: `hnapctl gesund` (Takt, Strobes, `lclk_alive`, `0x7902005C` und `0x7902405C` Bit 0; 100-ms-Raster, 3-s-Frist); H9, Abbruch 10.

TETRA prüft alle 100 ms bis höchstens 3 s, dass gleichzeitig gilt: Takt im Bereich, Zeitbasis läuft und
`TRX_ADC_STATUS.STATUS` (`0x7902_005C` Bit 0) = 1. Am Gerät: nach 0 ms erfüllt, `0x005C` liest `0x5`, `0x405C`
liest `0x1` (`01_PLATFORM.md:804`, `TV2/sw/werkzeug/tetra_bringup.c:148-186`, `07_PS_PL_CONTRACT.md:1969,1977`).
Vorschlag: `hnapctl check-clk` um `0x7902005C` Bit 0 und `0x7902405C` Bit 0 erweitern und als Schleife mit
Frist fahren.

#### C4 — Betrieb: Dienste, systemd, Netz, Zugang

**[Korrektur]** (2026-11-25) umgesetzt in AP-55: systemd-Vorlagen `hnap-hochlauf@.service`/`hnap-pl@.service` ohne `[Install]`, ExecStop = `stopp`; Übertragung `uebertrage.sh` (mkdir, .neu, sha256, chmod, mv); H0 prüft iiod und die TETRA-Dienste.

[GERÄT] Konkurrenten abschalten: `iiod` und Co. konkurrieren mit den sysfs-Schreibvorgängen
(`15_BUILD_DEPLOY.md:1258-1259`, E2/E3). openwifi-Skripte (`wgd.sh`, `load_fpga_img.sh`, `rf_init*.sh`) nie ausführen
(`dossier_einlesen.md:244-259`). Ein aus SSH gestarteter Prozess endet beim Abmelden, deshalb `systemd-run` bzw. eine
Einheit verwenden (`15_BUILD_DEPLOY.md:1127-1134`). SIGKILL lässt das Sendebit stehen, nur ein geplanter Stopp nimmt es
zurück (`TV2/results/2026-10-17_f3_board/PROTOKOLL.md:37-45`), deshalb `ExecStop` = stumm. Laufende Binärdatei nicht
überschreiben: unter `.neu` übertragen, dann `mv`. Feste MAC je Board über `/etc/systemd/network/10-eth0-feste-mac.link`.
Die Board-Uhr ist falsch, Zeitstempel nur vom Host nehmen.

#### C5 — Zwei Boards als BS/UE-Paar

**[Korrektur]** (2026-11-25) Nutzerentscheidung: Board, Zeitfenster und Zustimmung für AP-60; gesetzte Vorgabe: kein Termin, Vorschlag Board 1 mit abgeklemmter Endstufe (ARCH §19.5).

[GERÄT] Board 1 `192.168.2.156` (VCTCXO + DAC5311, externe Endstufe „10 W“), Board 2 `192.168.2.36` (TCXO), beide
mit derselben SD-Kopie; Kennung über die SD-CID (`TV2/deploy/boards.tsv:24-25`, `tx_6bit/README.md:3-5`). Beide tragen
heute die TETRA-Zelle. Ein HNAP-Test braucht ein Zeitfenster und Kevins Zustimmung.

#### C6 — Taktgesteuertes Sendetor

**[Korrektur]** (2026-11-25) Software-Teil umgesetzt in AP-52; RTL-Tor zurückgestellt: Software-Taktwächter in `hnap_pl` (STAT_LCLK_HZ alle 100 ms, außerhalb 85899 ± 9 Sender aus, Kode 3); hartes RTL-Tor zurückgestellt (ARCH §16.2 Nr. 46).

TETRA öffnet den Sender nur bei `TX_EN ∧ lvds_in_range` (±0,5 %) und nullt die Daten, nicht den Strobe. [GERÄT] Ohne
LVDS-Takt blieb das Tor zu (`EK:54`, `TV2/rtl/infra/tetra_clk_monitor.v:50-67`). HNAP hält die `l_clk`-Seite mit
`rf_enable` im Reset, prüft die Rate aber nur einmal (`hnap_up.sh:128`). Vorschlag: `STAT_LCLK_HZ` außerhalb des
Fensters → Senden unterbinden, damit etwa ein Treiber-Neubinden, das auf 30,72/40 MS/s zurückfällt, nicht breitbandig
sendet.

#### C7 — hz12-Firmware als mögliche Gegenstelle mit Original-HNAP [ungeprüft]

**[Korrektur]** (2026-11-25) Nutzerentscheidung: gesetzte Vorgabe: nicht verfolgt; Gegenstelle ist ein zweites LibreSDR mit dieser PL-PHY (ARCH §19.5).

HNAP4PlutoSDR wird als Rootfs-Overlay in `plutosdr-fw` gebaut (`../HNAP4PlutoSDR/config-firmware.sh:1-10`). hz12 ist
`plutosdr-fw` v0.38 für das LibreSDR, mit den Pluto-FIR-Stufen ×8 auf Kanal 0 (`HZ/patches/hdl.diff:287-305,332-391`)
und Start von SD (`HZ/README.md:53-71`). [ABLEITUNG] Damit ließe sich das Original-HNAP auf einem zweiten LibreSDR
als Gegenstelle bauen, ohne QSPI und ohne die TETRA-SD-Karte anzufassen (eigene SD-Karte). Belegt ist davon nichts:
der Autor warnt selbst, es sei nicht in allen Modi getestet (`HZ/README.md:22-25`); die Leistungsangaben sind
[AUTOR]. Bekannte Fehler: ENET-Reset auf MIO 46, DT-Taster/LED auf den UART-Leitungen, Bank 13 mit LVCMOS33
(`N-HZ:102,212-221`). Beantwortet `UEBERGABE.md` §7 „Pluto-Gegenstelle“ als Option, nicht als Tatsache.

---

## 3. Punkt-für-Punkt-Abgleich

### 3.1 Part und Bauform

| Punkt | HNAP | TETRA-V2 | hz12 / Schaltplan | Urteil |
|---|---|---|---|---|
| Part | `xc7z020clg400-1` (`build_hw.tcl:24`) | `xc7z020clg400-1` [GERÄT] (`toolchain.conf:28`) | hz12 `xc7z020clg400-2` [CODE]; Schaltplan XC7Z020-1CLG400I | B1 |
| Gehäuse am Gerät | „OFFEN“ (`build_hw.tcl:9`) | CLG400 über Stiftbild [GERÄT] | CLG400 | B1 |
| Speedgrade am Gerät | offen | nicht belegt (`N-PLAT` „unbelegt“) | −1I laut Schaltplan | offen (Aufdruck) |

### 3.2 Stifte, IOSTANDARD, LVDS-Polarität

LVDS (Bank 34, VCCO 2,5 V [SCHALTPLAN]); HNAP `libresdr_hnap.xdc:54-85`, TETRA `libresdr_tetra.xdc:48-91` [GERÄT].

| Signal | HNAP P/N | TETRA P/N | Schaltplan-Netz | IOSTANDARD (HNAP = TETRA) | Urteil |
|---|---|---|---|---|---|
| `rx_clk_in` | N20/P20 | N20/P20 | AD9363_DATA_CLK (L14 SRCC) | LVDS_25, DIFF_TERM | gleich |
| `rx_frame_in` | U18/U19 | U18/U19 | RX_FRAME (L12 MRCC) | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[5]` | V16/W16 | V16/W16 | RX_D5 | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[4]` | W18/W19 | W18/W19 | RX_D4 | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[3]` | R16/R17 | R16/R17 | RX_D3 | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[2]` | V20/W20 | V20/W20 | RX_D2 | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[1]` | V17/V18 | V17/V18 | RX_D1 | LVDS_25, DIFF_TERM | gleich |
| `rx_data_in[0]` | Y18/Y19 | Y18/Y19 | RX_D0 | LVDS_25, DIFF_TERM | gleich |
| `tx_clk_out` | N18/P19 | N18/P19 | FB_CLK (L13 MRCC) | LVDS_25 | gleich |
| `tx_frame_out` | Y16/Y17 | Y16/Y17 | TX_FRAME | LVDS_25 | gleich |
| `tx_data_out[5]` | V15/W15 | V15/W15 | TX_D5 | LVDS_25 | gleich |
| `tx_data_out[4]` | V12/W13 | V12/W13 | TX_D4 | LVDS_25 | gleich |
| `tx_data_out[3]` | T16/U17 | T16/U17 | TX_D3 | LVDS_25 | gleich |
| `tx_data_out[2]` | U14/U15 | U14/U15 | TX_D2 | LVDS_25 | gleich |
| `tx_data_out[1]` | T12/U12 | T12/U12 | TX_D1 | LVDS_25 | gleich |
| `tx_data_out[0]` | W14/Y14 | W14/Y14 | TX_D0 | LVDS_25 | gleich |

Keine P/N-Vertauschung und keine Invertierung (Vivado-Paarabfrage und Schaltplan, `N-HZ:58-79`). Die DT-Optionen
`adi,pp-tx/rx-swap-enable` sind Registereinstellungen des Treibers; sie stehen gleich im openwifi-DT, mit dem TETRA
läuft.

Steuerung und Sonstiges; HNAP `libresdr_hnap.xdc:30-52,87-92`, TETRA `libresdr_tetra.xdc:93-141,277-278` [GERÄT].

| Signal | HNAP | TETRA | Schaltplan-Netz | Norm | Urteil |
|---|---|---|---|---|---|
| `gpio_status[7..0]` | V13, U13, T20, T19, T17, T15, T14, T11 | gleich | CTRL_OUT7..0 (U13 = PUDC_B, 1 kΩ nach GND) | LVCMOS25 | gleich |
| `gpio_ctl[3..1]` | U9, V10, Y11 | gleich | CTRL_IN3..1, **Bank 13** (2,5 V) | LVCMOS25 (hz12: LVCMOS33, falsch) | gleich |
| `gpio_ctl[0]` | T10, **als PTT-Ausgang** | T10, IOBUF (EMIO 40) | **CTRL_IN0** | LVCMOS25 | F6 |
| `gpio_en_agc` | P16 | P16 | EN_AGC | LVCMOS25 | gleich |
| `gpio_sync` | U20 | U20 | SYNC_IN (hz12 führt ihn nicht) | LVCMOS25 | gleich |
| `gpio_resetb` | N17 | N17 | RESETB | LVCMOS25 | gleich |
| `enable` / `txnrx` | R18 / P14 (aus der IP) | R18 / P14 (aus EMIO, fest 0) | ENABLE / TXNRX | LVCMOS25 | B4 |
| `spi_csn/clk/mosi/miso` | P18 (Pull-up) / R14 / P15 / R19 | gleich | SPI_ENB/CLK/DI/DO | LVCMOS25 | gleich |
| `pl_led0/1` | J20 / H20 | J20 / H20 | PL_LED0/1, aktiv high | LVCMOS33 | gleich (LED am Gerät unbelegt) |
| `dac_sync/sclk/din` | **nicht geführt** | H18 / F19 / F20 [GERÄT benutzt] | CLK_DAC_CS#/SCLK/SDI (DAC5311) | LVCMOS33 | C2, R6 |
| `iic_scl/sda` | nicht geführt | M15 / K16 | EXP_SCL/SDA (AD7291, AT24C02D) | LVCMOS33 | beide ohne Nutzer |
| `pps_in`, `clkin_10m`, `clkin_40m_fpga` | nicht geführt | nicht geführt | PPS_IN (invertiert, K18), CLKIN_10MHz (K17), CLK-40M-FPGA (H16) | LVCMOS33 | beide ohne Nutzer |
| EXT_GPIO0..3 | nicht geführt | nicht geführt | G15/K14/J14/N15 auf CN1 | 3,3 V | Kandidat für PTT (F6) |
| `CONFIG_VOLTAGE`/`CFGBVS` | 3.3 / VCCO | gleich | CFGBVS an 3,3 V | — | gleich |

### 3.3 PS7

| Punkt | HNAP (`create_bd.tcl`) | TETRA | hz12 / Schaltplan | Urteil |
|---|---|---|---|---|
| Wirksamkeit | nur mit eigenem FSBL (ARCH §16 Nr. 3) | BD-PS7 am Gerät wirkungslos, FSBL des Abbilds gilt [GERÄT] | — | B11 |
| FCLK0/1 | 100/200 MHz (`:91-92`) | gemessen 100/200, FCLK2/3 41,67 [GERÄT] | 100/200 | B6 |
| DDR | 1 GiB, `HIGHADDR 0x3FFFFFFF` (`:53`) | 1 GiB bestückt [GERÄT], BD dort 512 MiB | 2 × MT41K256M16 (1 GiB) | B14 |
| DDR-Takt/Laufzeiten | 534/525 MHz, Laufzeiten wie openwifi (`:293-307`) | gleiche Werte im BD [CODE] | 525 MHz, gleiche Laufzeiten | B14 (nicht erprobt) |
| MIO-Bank 1 | **1,8 V** (`:264`) | (BD egal) | **2,5 V** (SCH S.13, hz12) | R9 |
| ENET0-Reset | MIO 9 (`:64`) | — | MIO 9 (SCH); hz12 MIO 46 (falsch) | B14 |
| UART0 / SD0 / QSPI | MIO 14–15 / 40–45 / 1–6 | — | gleich (SCH S.12/13) | gleich |
| USB0 | aus | — | im SCH vorhanden (USB3320C) | ohne Belang |
| `IRQ_F2P` | DIRECT, 1 Leitung (`:320-321,414`) | keine (bewusst) | REVERSE (hz12) | R7 |
| GP1/ACP/HP | aus | aus | HP1/HP2 an (DMA) | ohne Belang |

### 3.4 `axi_ad9361`

Siehe B5. HNAP verbindet zusätzlich `dac_valid_i0` (`create_bd.tcl:422`); TETRA nimmt ihn nicht und hält jeden Wert
vier Takte (`TV2/rtl/infra/tetra_ad9361_if.v:73-95`). Mit `RATE = 3` pulst `dac_valid` alle vier `l_clk`; der HNAP-Weg
entspricht der ADI-Vorlage. Die feste Phase zu `adc_valid` legt erst ein DAC-Sync fest (`0x79024044`, D07 O15). Dazu
gibt es keine TETRA-Erfahrung. [CODE] Der Treiber löst den Sync nur in `dig_tune_tx` aus (`K419/…/ad9361_conv.c:557,569`).

### 3.5 Takte und `l_clk`

| Punkt | HNAP | TETRA [GERÄT] | Urteil |
|---|---|---|---|
| Domänen | `clk` = FCLK0, `l_clk` = DATA_CLK | `clk_sys` = FCLK0, `clk_lvds` = DATA_CLK | gleich |
| `l_clk` im Betrieb | 8,192 MHz (2,048 MS/s) | 18,432 MHz (4,608 MS/s) | 8,192 MHz nicht gemessen (O1) |
| MMCM/PLL im DATA_CLK-Pfad | keiner | keiner | gleich |
| Takt-Constraint | 4 ns, kein `set_clock_groups`, benannte CDC-Ausnahmen | 53,9 ns + `set_clock_groups` | B8; HNAP strenger |
| Frequenzmessung | `STAT_LCLK_HZ` (2^20 FCLK-Takte, Soll 85 899 ± 9) | `REG_LVDS_FREQ_MEAS`, PS-Quarz ≈ 7,9 ppm langsam | [ABLEITUNG] verschiebt den Sollwert um < 1 Zählschritt; Toleranz ±9 reicht |
| Zeitbasis | nur aus `adc_valid`-Strobes | nur aus DATA_CLK, exakt | B6 |
| Reset | `peripheral_aresetn`, intern synchronisiert | `FCLK_RESET0_N` direkt, 2-FF je Domäne | beides lauffähig; HNAP über FPGA-Manager-Laden unerprobt |

### 3.6 AD9361-Einrichtung auf 2,048 MS/s (256 kS/s in der PL)

| Schritt | HNAP (`hnap_up.sh`) | TETRA erprobt | Urteil |
|---|---|---|---|
| Treiber | Neubinden (`:66-78`) | `insmod` + idempotenter Bind | F1, R2 |
| Stumm | fehlt | TX1 + TX2 −89 dB sofort | F5 |
| FIR | `filter_fir_config` + `in_out_voltage_filter_fir_en` vor der Rate (`:80-84`) | kein FIR im Betrieb; TX-FIR-Probe → `Tuning TX FAILED!` (harmlos) | R4 |
| Rate | 2 048 000, Rücklesen exakt (`:84-86`) | 4 608 000, Rücklesen ±100 Hz | R3 |
| LO | gesetzt, nicht zurückgelesen (`:90-97`) | ±100 Hz zurückgelesen | R3 |
| RF-BW | 1 703 632 / 1 701 126 Hz | 200 kHz | HNAP-Wert aus Pluto, Bereich zulässig |
| Verstärkung | `manual`, RX 40 dB (`:100-101`) | `fast_attack` | eigene HNAP-AGC, kein Widerspruch |
| ENSM / Kalibrierung | nicht gesetzt (DT: `fdd`, `auto`) | `fdd`, `auto` ausdrücklich | Chance: ausdrücklich setzen und zurücklesen |
| Port | nicht gesetzt (DT: A) | DT-Vorgabe A | B15 |
| `xo_correction` | nicht gesetzt | 40 000 000, nur bei Abweichung schreiben | gleich (DT-Wert) |

### 3.7 I/Q-Format, Vorzeichen, Ausrichtung

Siehe B12 und R1. Zusätzlich: Der Pegelbezug ist nicht abgeglichen. HNAP schreibt am DAC `I16 = 8196·x`, wirksam ist
`[15:4]` (ARCH §16 Nr. 20). TETRA hat dazu keinen Bezug; die RX-Pegel sind dort andere (CIC-Shift 4). Dass bei
I/Q-Vertauschung im RX der Rastererwerb ausbleibt, ist bei TETRA nur simuliert [SIM]
(`17_LESSONS_LEARNED.md:2900`). Die Kanalzuordnung `adc_data_i0`/`q0` ist bei TETRA am Gerät richtig, weil
UL-Bursts mit CRC dekodiert werden.

### 3.8 PTT / TX-RX-Leitung

Siehe F6 und R10. Am Gerät erprobt ist bei TETRA nur reines FDD: ENSM über SPI, `ENABLE`/`TXNRX` fest 0. TDD,
PTT oder die Pin-Steuerung der ENSM hat dort niemand am Gerät betrieben (`01_PLATFORM.md:200-205,2171`).

### 3.9 Devicetree, UIO, IRQ

Siehe R7, B9, B13. Am Gerät belegt: `CONFIG_OF_OVERLAY` nicht gesetzt, `CONFIG_CF_AXI_ADC=y`, `CONFIG_AD9361=m`,
`CONFIG_FPGA_MGR_ZYNQ_FPGA=y`, `CONFIG_DEVMEM=y` (`EK-LOG:156-167`). Nicht belegt: `CONFIG_UIO*`, `CONFIG_TUN`,
die Herkunft von DT und Bootargumenten.

### 3.10 Lade- und Hochlaufweg

| TETRA (erprobt, `01_PLATFORM.md:794-806`) | HNAP (`hnap_up.sh`) |
|---|---|
| B1 Laden #1, 2 s, `operating` | Schritt 1, ohne Warten |
| B2 Treiber (insmod, idempotent) | Schritt 2 Neubinden (F1, R2) |
| B3 TX1+TX2 −89 dB | fehlt (F5) |
| B4 Konfiguration #1 mit Rücklesen | Schritte 3–4 (R3, R4) |
| B5 Laden #2, 2 s, `operating` | fehlt bzw. `--twice` an falscher Stelle (F2) |
| B6 stumm + Konfiguration #2 | fehlt |
| B8/B7 ADC-/DAC-Kern inkl. RSTN, Rücklesen | Schritt 5 ohne RSTN, `devmem` fehlt, `0x251` (F3, F4, R1) |
| B9 VCXO | fehlt (R6, C2) |
| B11 Gesundheitsgatter (Takt, ADC-Status, Zeitbasis) | Schritt 6 `check-clk` (Takt, Strobes, ID) (C3) |
| B12 TX1 Betriebspegel, TX2 −89 | TX1 −10 schon in Schritt 4 |
| B13 Dienst über systemd | `exec hnap_pl` im Vordergrund (C4) |

### 3.11 Firmware-Basis

HNAP setzt auf das vorhandene openwifi-LibreSDR-Abbild (ARCH §9). TETRA betreibt genau dieses Abbild [GERÄT]:
Raspbian, Kernel `5.10.0-98248-g1bbe32fa5182-dirty`, `armv7l`, Start von SD, Root auf `mmcblk0p2` (`EK-LOG:4-6`).
[ABLEITUNG] Die Kernelkennung `g1bbe32fa5182` passt zum Submodulstand `analogdevicesinc/linux @ 1bbe32f`, auf den
openwifi-libresdr zeigt (`docs/07_libresdr_plattform.md:518`). Die Konfiguration weicht aber vom Patch ab (R7). hz12
ist eine andere Basis (Pluto-Buildroot, Ramdisk, libiio/DMA). Sie ist für die PL-PHY ohne Nutzen und nur als
Gegenstelle interessant (C7).

---

## 4. Offene Punkte, die jetzt beantwortet sind

| Punkt | Neuer Stand | Belege |
|---|---|---|
| `UEBERGABE.md` §7 „Bauform/Speedgrade“ | **CLG400 belegt**; ein −1-Bitstrom läuft; Schaltplan −1I; Aufdruck offen | B1 |
| `UEBERGABE.md` §7 „PTT-Stift“ | **Kein PTT auf der Platine**; T10 = `CTRL_IN0`; freie Leitungen nur EXT_GPIO0..3 (G15/K14/J14/N15) | F6 |
| `UEBERGABE.md` §7 „UL/RX_OFFSET_SMP“ | nicht beantwortet (nur am Gerät) | — |
| `UEBERGABE.md` §7 „DC-Träger“ | nicht beantwortet; verschärft: LO-Restträger des UE trifft Bin 0 der BS | R10 |
| `UEBERGABE.md` §7 „Pluto-Gegenstelle“ | nicht beantwortet; Optionen: zweites LibreSDR (C5), Original-HNAP über hz12 [ungeprüft] (C7) | C5, C7 |
| ARCH §16 Nr. 1 | CLG400 und AD9363 beantwortet; Speedgrade nur laut Schaltplan | B1, B2 |
| ARCH §16 Nr. 2 | teilweise: `dig_tune` beim Binden wahrscheinlich in Ordnung, weil `l_clk` IP-Takt ist; 8,192 MHz und DAC-Sync offen | B8, §3.4 |
| ARCH §16 Nr. 3 | teilweise: Kernel `5.10.0-98248-g1bbe32fa5182`, Modul `ad9361_drv.ko`, `OF_OVERLAY` aus, PS7 nur über FSBL; UIO/IRQ offen; Zweifach-Laden: Folge bekannt, Ursache offen | B11, R7, F2 |
| ARCH §16 Nr. 4 | beantwortet | F6 |
| ARCH §16 Nr. 21 | Vorgehen beantwortet: Registerliste inklusive RSTN, nach Laden #2 | F3, §5 H7 |
| ARCH §16 Nr. 23 (ADI-Registerstand) | nach dem Laden Rücksetzwerte (Kanäle 0, `RATE` 0 → 6-bit-Fehler); selbst schreiben | F3, B7 |
| ARCH §16 Nr. 24 (LVDS-Verzögerungen) | durch die Bauart erledigt: der Treiber stimmt ab, gemessen 0x006 = 0x02, 0x007 = 0x50; Fensterbreite nie gemessen | B8 |
| ARCH §16 Nr. 25 (ARM-Bau) | erprobter Weg: statisch, `-march=armv7-a` | R8 |
| ARCH §16 Nr. 35 (Rückfall 8 ns) | bestätigt: 8 ns deckt den Abgleich nicht (≥ 160 MHz belegt) | B8 |
| D07 O3 Kernel/Treiber | beantwortet (siehe Nr. 3) | §3.11 |
| D07 O4 Overlay/UIO | Overlay: **nein** [GERÄT]; UIO offen | R7 |
| D07 O5 `RATE`/`dac_data_sel` vom Treiber | nach jedem Laden auf Rücksetzwert; HNAP muss sie selbst schreiben (tut es) | B7 |
| D07 O6 PTT | beantwortet | F6 |
| D07 O7 Trimm-DAC | **DAC5311** an H18/F19/F20, am Gerät benutzt; HNAP braucht ihn (≈ −14 ppm ungetrimmt) | R6, C2 |
| D07 O9 Speedgrade | siehe Nr. 1 | B1 |
| D07 O11 Zweifach-Laden | Ursache weiter offen; Folge verbindlich | F2 |
| D07 O12 AD9363/AD9361 | AD9363 | B2 |
| D07 O14 `CF_AXI_ADC` | im Board-Kernel eingebaut (`=y`) | `EK-LOG:156-167` |
| D07 O1, O2, O8, O13, O15 | offen (am Gerät bzw. in der Simulation) | — |

---

## 5. Inbetriebnahme-Rezept (HNAP auf dem LibreSDR, auf dem erprobten TETRA-Weg)

Voraussetzungen im Code (vor dem ersten Gerätelauf umsetzen): F1–F5, R1, R3 im Hochlauf (am einfachsten C1);
`PTT_GPIO_CTL0 = 0` (F6); für Board 1 die DAC5311-Stifte (C2), sonst eine Ablage von etwa −14 ppm einplanen;
ARM-Programme statisch (R8). Ohne diese Änderungen lassen sich die Schritte H1–H11 von Hand ausführen; die Befehle
unten sind dafür geschrieben.

**Der Nutzer muss am Gerät:**

1. Board und Zeitfenster festlegen. Beide Boards tragen die TETRA-Zelle. Board 1 (`.156`) hat VCXO und externe
   Endstufe, Board 2 (`.36`) einen TCXO.
2. Die TETRA-Dienste anhalten, aber **nicht** deaktivieren: `systemctl stop tetra-bsd tetra-telefon tetra-hochlauf`.
   Das `ExecStop` dämpft TX1/TX2. Ein Neustart bringt TETRA zurück; gemessen sind 30–42 s bis zur neuen `boot_id`,
   beim Erstkontakt einmal etwa 5 min.
3. Den HF-Aufbau herstellen: Kabel mit Dämpfungsgliedern (Vorschlag ≥ 60 dB) von TX1 (J5) des einen zu RX1 (J4) des
   anderen Boards, für den Rückweg ebenso. **Die externe 10-W-Endstufe abklemmen.** Ohne Kabel nur mit Rufzeichen und
   Lizenz senden (70 cm).
4. Spektrum beobachten: SDR auf 439,7/434,9 MHz, um Träger, Ablage und LO-Rest zu sehen.
5. Zugang wie bei TETRA: `ssh root@…`, Passwort über `SSHPASS`/`sshpass -e`, nie in Dateien
   (`TV2/docs/spec/15_BUILD_DEPLOY.md:1508-1514`).

**H0 — Inventur (nur lesen)**

```sh
uname -a; cat /proc/device-tree/model; echo; cat /proc/cmdline
cat /sys/class/fpga_manager/fpga0/state
zcat /proc/config.gz | grep -E 'CONFIG_(UIO|UIO_PDRV_GENIRQ|TUN|OF_OVERLAY|CF_AXI_ADC|AD9361|DEVMEM|STRICT_DEVMEM)[= ]'
lsmod; ls /sys/bus/platform/drivers | grep -E 'cf_axi|uio'
fuser /dev/mem; systemctl is-active iiod tetra-hochlauf tetra-bsd
```

Erwartet: `operating`, `CONFIG_AD9361=m`, `CONFIG_CF_AXI_ADC=y`, kein Zugreifer auf `/dev/mem`. Die
`UIO`/`TUN`-Zeilen sind die neue Information für R7.

**H1 — Übertragen und Laden #1**

```sh
# Host
scp tb/ap41/build/out/hnap_libresdr.bit.bin root@BOARD:/lib/firmware/
md5sum tb/ap41/build/out/hnap_libresdr.bit.bin;  ssh root@BOARD md5sum /lib/firmware/hnap_libresdr.bit.bin
# Board
echo 0 > /sys/class/fpga_manager/fpga0/flags
echo hnap_libresdr.bit.bin > /sys/class/fpga_manager/fpga0/firmware
sleep 2; cat /sys/class/fpga_manager/fpga0/state            # operating
busybox devmem 0x43C00000 32                                 # 0x484E4150 ("HNAP")
```

Achtung, aus TETRA: `make bit` allein erzeugt keine neue `.bin`. Einmal wurde so die alte Datei übertragen
(`TV2/results/2026-10-18_g64_board/PROTOKOLL.md:2347-2350`). HNAP baut beide Dateien in `build_hw.tcl`; die MD5
trotzdem vergleichen.

**H2 — Treiber (idempotent)**

```sh
IIO=$(dirname $(grep -lx ad9361-phy /sys/bus/iio/devices/iio:device*/name) 2>/dev/null)
if [ -z "$IIO" ]; then
  lsmod | grep -q '^ad9361_drv ' || insmod /root/kernel_modules32/ad9361_drv.ko
  udevadm settle --timeout=5
  echo "" > /sys/bus/spi/devices/spi0.0/driver_override 2>/dev/null
  echo spi0.0 > /sys/bus/spi/drivers/spidev/unbind 2>/dev/null; sleep 0.5
  echo spi0.0 > /sys/bus/spi/drivers/ad9361/bind 2>/dev/null || echo "Bind abgewiesen (ENODEV erwartet)"
  sleep 3; udevadm settle --timeout=5
  IIO=$(dirname $(grep -lx ad9361-phy /sys/bus/iio/devices/iio:device*/name))
fi
dmesg | grep -E 'ad9361|cf_axi|SAMPL|Tuning' | tail -15     # Messpunkt M2
```

M2: Kommt `Tuning RX FAILED!`, oder läuft `cf_axi_adc` sauber durch? Mit `l_clk` als IP-Takt ist das neu (B8). Dazu
`busybox devmem 0x79020400 32` und `0x79020414` lesen: Hat der Treiber `0x251` und Koeffizienten geschrieben? (R1)

**H3 — Stumm**

```sh
echo -89 > $IIO/out_voltage0_hardwaregain; echo -89 > $IIO/out_voltage1_hardwaregain
cat $IIO/out_voltage0_hardwaregain $IIO/out_voltage1_hardwaregain     # beide -89.000000 dB
```

**H4 — AD9361-Konfiguration #1** (jeweils zurücklesen; Frequenzen ±100 Hz)

```sh
cat /root/AD9361_256kSPS.ftr > $IIO/filter_fir_config
echo 1 > $IIO/in_out_voltage_filter_fir_en
echo 2048000 > $IIO/in_voltage_sampling_frequency;  cat $IIO/in_voltage_sampling_frequency
cat $IIO/rx_path_rates $IIO/tx_path_rates                            # Messpunkt M3
echo 434900000 > $IIO/out_altvoltage0_RX_LO_frequency                 # BS: RX = UL
echo 439700000 > $IIO/out_altvoltage1_TX_LO_frequency                 # BS: TX = DL (UE umgekehrt)
echo 1703632 > $IIO/in_voltage_rf_bandwidth; echo 1701126 > $IIO/out_voltage_rf_bandwidth
echo manual > $IIO/in_voltage0_gain_control_mode; echo 40 > $IIO/in_voltage0_hardwaregain
echo fdd > $IIO/ensm_mode; echo auto > $IIO/calib_mode
dmesg | tail -5
```

Nur direkte sysfs-Schreibvorgänge, kein `iio_attr`: es hängt im systemd-Kontext unterbrechungsfrei
(`15_BUILD_DEPLOY.md:1006-1027`). Ein `Tuning TX FAILED!` beim FIR-Schritt ist kein Abbruchgrund (R4).

**H5 — Laden #2**: dieselben drei Zeilen wie in H1 plus `state`. **Nicht** neu binden.

**H6 — Stumm und Konfiguration #2**: H3 und H4 unverändert wiederholen.

**H7 — ADI-Kerne** (danach alles zurücklesen; nach der Änderung aus F4 als `hnapctl adi-setup`)

```sh
w() { busybox devmem $1 32 $2; echo "$1 = $(busybox devmem $1 32)"; }
w 0x79020040 0x3                         # ADC RSTN (F3)
w 0x79020044 0x0                         # ADC r1_mode 0
w 0x79020400 0x51; w 0x79020440 0x51     # Kanal I/Q RX1 ohne IQ-Korrektur (R1)
w 0x79024040 0x3                         # DAC RSTN (F3)
w 0x79024048 0x0                         # DAC r1_mode 0
w 0x7902404C 0x3                         # RATE 3
w 0x79024418 0x2; w 0x79024458 0x2       # TX1 I/Q aus der Fabric
w 0x79024498 0x2; w 0x790244D8 0x2       # TX2: Nullen statt Rücksetzwert
w 0x79024044 0x1                         # DAC-Sync (D07 O15)
busybox devmem 0x7902005C 32; busybox devmem 0x7902405C 32   # TETRA las 0x5 bzw. 0x1
```

**H8 — VCXO** (nur mit C2 im Bitstrom; Board 1: Wert 141)

```sh
for g in 1011 1012 1013; do [ -d /sys/class/gpio/gpio$g ] || echo $g > /sys/class/gpio/export
  echo out > /sys/class/gpio/gpio$g/direction; done
# Rahmen 141 << 6 = 0x2340, CS low, 16 Bit MSB zuerst, CS high (tetra_hochlauf.sh:186-204)
```

Messpunkt M5 ohne C2: Ablage am SDR messen. Damit lässt sich klären, ob der DAC-Wert eines vorherigen
TETRA-Hochlaufs das Umladen überlebt (R6).

**H9 — Gesundheitsgatter**

```sh
/root/hnap/hnapctl -d mem check-clk 85899 9     # ID 0x484E4150, STAT_LCLK_HZ, STAT_STROBE adc 4 / dac 4
busybox devmem 0x7902005C 32                    # Bit 0 = 1
```

M1: `STAT_LCLK_HZ` und `STAT_STROBE` mitschreiben. Das beantwortet O1/ARCH §16 Nr. 2 für 8,192 MHz.

**H10 — Freigabe und Sendepegel**

```sh
/root/hnap/hnapctl -d mem rf on
echo -60 > $IIO/out_voltage0_hardwaregain       # TX1 klein beginnen; TX2 bleibt -89
```

**H11 — Programm als systemd-Einheit, nicht aus der SSH-Sitzung**

```sh
systemd-run --unit=hnap-bs /root/hnap/hnap_pl -r bs -d mem -g 40 -t -60 --no-rf-enable
journalctl -u hnap-bs -f
```

Stummschalten beim Beenden übernimmt hier H12. Für den Dauerbetrieb eine eigene Einheit mit `ExecStop` = stumm
nach dem Vorbild von `tetra-hochlauf.service` (`TV2/docs/spec/15_BUILD_DEPLOY.md:1080-1082`, C4). Am UE
entsprechend `-r ue` mit vertauschten LOs. Beim ersten Lauf `--no-tap` erwägen, um zuerst nur die Funkstrecke
zu prüfen. `-d mem` gilt, bis R7 geklärt ist.

**H12 — Beenden und zurück zu TETRA**

```sh
systemctl stop hnap-bs; /root/hnap/hnapctl -d mem rf off
echo -89 > $IIO/out_voltage0_hardwaregain; echo -89 > $IIO/out_voltage1_hardwaregain
reboot      # tetra-hochlauf ist aktiviert und lädt TETRA wieder
```

**Messpunkte für AP-60/61** (in derselben Sitzung, A/B nur innerhalb einer Sitzung, `TV2/CLAUDE.md:196-199`):

| Messpunkt | Inhalt |
|---|---|
| M1 | `STAT_LCLK_HZ`, `STAT_STROBE` bei 2,048 MS/s |
| M2 | `dmesg` beim Binden; `0x79020400/0414/0454` vor den eigenen Schreibvorgängen |
| M3 | `rx_path_rates`/`tx_path_rates`, Rücklesewert der Rate, BBPLL |
| M4 | LO-Rest des UE am BS-Eingang ohne Sendeauftrag (R10) |
| M5 | Frequenzablage je Board ohne/mit DAC5311 (R6) |
| M6 | `CNT_LATE` bei AGC- und LO-Verstellung (R5) |
| M7 | `rach_timing`, `LAT_LOOP` im Kabelaufbau (`UL_OFFSET_SMP`/`RX_OFFSET_SMP`, ARCH §16 Nr. 6/15) |

Erst nach stabilem Betrieb mit `-d mem` den UIO-Weg angehen: laufendes DT sichern und erweitern, Bootargument
`uio_pdrv_genirq.of_id=generic-uio`, `/proc/interrupts` lesen (R7, D07 O4/O13).

---

## 6. Was offen bleibt und Grenzen dieses Abgleichs

- Ursache der Zweifach-Lade-Pflicht (TETRA O-01-1, Kevin: nicht weiter verfolgen).
- Ob `cf_axi_adc` mit `l_clk` als IP-Takt sauber probt (B8 ist eine Ableitung).
- `DATA_CLK` = 8,192 MHz, AD9361-FIR bei 2,048 MS/s, DAC-Sync durch den Treiber, IRQ-Nummer, UIO-Bindung: nirgends
  gemessen.
- Speedgrade-Aufdruck, tatsächliche Herkunft von BOOT.BIN, DT und Bootargumenten des Abbilds.
- LVDS-Fensterbreite (nie gemessen; `bist_timing_analysis` nur mit Freigabe).
- `K419` ist ein 4.19-Vergleichskernel; die zitierten Treiberstellen (`post_setup`, `dig_tune`, FIR-Abgleich) können
  im Board-Kernel 5.10 abweichen.
- Nicht gelesen: die übrigen etwa 3 700 Zeilen des g64-Protokolls außerhalb §18, die Spec-Kapitel 02/03/08 von TETRA
  und die Binärbilder von hz12.

### Hinweise zu den Quellnotizen

- `N-DEPL`, Devicetree: „DT-Vorgabe 40 MSPS ≠ kernel.patch 30,72“. Der 40-MS/s-Zustand ist auch als Rest des
  fehlgeschlagenen `dig_tune` erklärbar (R7). Als Beleg für ein anderes DT taugt er nicht.
- `N-PLAT` §16 (IQ-Korrektur): Dass HNAP die IQ-Korrektur „einbaut“, ist kein Unterschied zu TETRA. Beide bauen sie
  mit dem Vorgabewert ein (B5); der Unterschied ist nur `0x251` gegen `0x51` (R1).
- `TV2/results/2026-11-12_sdr_pa/README.md:405-406` deutet `Tuning TX FAILED!` als fehlendes DDS-Prüfmuster. [CODE] Der
  TX-Abgleich nutzt aber den PN-Generator des DAC-Kanals (`dac_data_sel = 9`, `K419/…/ad9361_conv.c:555`), nicht den
  DDS. Diese Deutung ist damit unsicher, für HNAP aber ohne Folge (R4).
