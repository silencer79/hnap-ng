# HNAP-NG

**Deutsch** · [English](#english)

HNAP-NG ist eine schmalbandige OFDM-Funkstrecke für IP-Verkehr zwischen einer Basisstation (BS) und Endgeräten (UE)
auf dem **LibreSDR** (Zynq-7020 + AD9361). Die gesamte Signalverarbeitung läuft im FPGA, die Zugriffssteuerung (MAC)
unter Linux auf dem ARM-Kern. Ausgangspunkt war [HNAP4PlutoSDR](https://github.com/HAMNET-Access-Protocol/HNAP4PlutoSDR)
(HAMNET Access Protocol); dessen Bitübertragungsschicht ist zuerst in die PL portiert und dann durch eine neue ersetzt
worden (LDPC, 15 Ratenstufen bis 256QAM 5/6, HARQ).

| | |
|---|---|
| Kanal | 200 kHz, OFDM mit FFT 64, 44 belegte Träger im Abstand 4 kHz, 256 kS/s im Basisband |
| Rahmen | Teilrahmen 17 ms mit 4 Datenschlitzen je Richtung, Frequenzduplex (getrennte Frequenzen für DL und UL) |
| Ratenstufen | QPSK 1/5 … 256QAM 5/6, von der BS je Zuteilung gewählt; LDPC, HARQ mit Zusatzredundanz |
| Gemessen (2 Boards, 10 min Last je Richtung) | UL 725 kbit/s, DL 662 kbit/s; Ping 22 / 37 / 55 ms |
| Regelungen | Empfangsverstärkung, Sendeleistung des UE, Zeitvorhalt, Frequenz und Abtasttakt des UE |
| Sender | schaltbare Spitzenbegrenzung und Vorverzerrung (Tabelle aus der gemessenen Kennlinie der Endstufe) |
| Bedienung | Weboberfläche auf beiden Boards (Port 8080), Netzschnittstelle `tap0` über Funk, NAT ins LAN |

Die Endgeräte arbeiten im Halbduplex: Ein UE nutzt je Teilrahmen höchstens 4 Schlitze für beide Richtungen zusammen.

**Stand:** C4r (2026-12-04). Erprobt mit genau zwei Boards (eine BS, ein UE). Datenblatt:
`ng/fpga/HNAP-NG_Datenblatt.pdf`, Schlussbericht mit allen Messwerten und bekannten Grenzen:
`ng/fpga/schlussbericht.md`. Die Dokumentation ist auf Deutsch.

## Aufbau des Repos

| Pfad | Inhalt |
|---|---|
| `ng/rtl/` | FPGA-Quellen von HNAP-NG (Verilog), `ng/rtl/rom/` ROM-Inhalte, `ng/rtl/gen/` deren Erzeuger |
| `fpga_ng/rtl/`, `fpga_ng/board/` | Plattform: Anschluss an AD9361 und PS, Block-Design, Stifte, Vivado-Bauskript |
| `fpga_ng/sw/` | Programme für den ARM (`hnap_ng_mac`, `hnapctl`, `iqcap`, `iqplay`), Hochlauf `hnap_up.sh` |
| `ng/mac/` | MAC-Kern (C) |
| `ng/web/` | Weboberfläche (`hnap_web.py`) und Umschalten der Betriebsart (`hnap_modus.sh`) |
| `ng/sim/` | Python-Modelle (bitgenaue Festkomma-Modelle der PL-Bausteine) und Simulationen |
| `ng/tb/`, `fpga_ng/tb/` | Prüfstände |
| `ng/funk/` | Mess- und Startwerkzeuge (`werkzeug/`, `pa/`) und Messprotokolle der Funkversuche |
| `ng/fpga/`, `fpga_ng/docs/` | Entwicklungsdokumentation: Pläne, Schnittstellen (`*_naht.md`), Analysen der Vorlage |
| `fpga_ng/ref/` | Referenzbau von HNAP4PlutoSDR und liquid-dsp (liefert Kopfdateien und Bibliotheken für den Programmbau) |
| `HNAP4PlutoSDR/` | Git-Submodul, die Vorlage (wird nur gelesen) |

## Voraussetzungen

- Vivado 2022.2 (Bitstrom), Vitis 2022.2 mit `arm-linux-gnueabihf-gcc` 11.2.0 (Programme für das Board, statisch)
- gcc, cmake, autoconf (Referenzbau), Python 3 mit numpy und scipy, Verilator 5 (Prüfstände)
- ADI HDL (https://github.com/analogdevicesinc/hdl), Stand `2021_R2-6-gd0336c0f`; davon nur der Kern `axi_ad9361`
- Auf dem Board: das openwifi-Abbild für das LibreSDR (Linux 5.10) mit FPGA-Manager und dem Treiber `ad9361_drv.ko`.
  Das Board-Linux ist nicht Teil dieses Repos.

## Bauen

```sh
git clone --recursive <repo-url> hnap-ng && cd hnap-ng      # oder danach: git submodule update --init --recursive

# 1. Referenzbau (libfec, libconfig, liquid-dsp aus dem HNAP-Submodul) nach fpga_ng/ref/prefix
JOBS=4 fpga_ng/ref/build_ref.sh

# 2. Programme für das Board -> fpga_ng/sw/build/arm_static_c3/
make -C fpga_ng/sw arm-static-c3          # Compiler: ARM_CC=<pfad> (Vorgabe: Vitis 2022.2 unter /opt/Xilinx)
make -C fpga_ng/sw ng NG_MAC=1            # dasselbe Programm nativ auf dem PC (Prüfzwecke)

# 3. ADI-Kern paketieren und Bitstrom bauen -> fpga_ng/board/build/hnap_libresdr.bit.bin
git clone https://github.com/analogdevicesinc/hdl.git ext/adi-hdl && git -C ext/adi-hdl checkout d0336c0f
source /opt/Xilinx/Vivado/2022.2/settings64.sh                     # Vivado in den Suchpfad
ADI_IGNORE_VERSION_CHECK=1 make -C ext/adi-hdl/library/axi_ad9361
vivado -mode batch -source fpga_ng/board/scripts/build_hw.tcl      # ADI_LIB=<dir> wählt eine andere ADI-Bibliothek
```

Geprüft am 2026-12-09 mit einem frischen Klon dieses Repos genau nach diesen Schritten: Der Bitstrom ist Bit für Bit
gleich dem Stand C4r (59,7 % LUT, Zeitreserve +0,115 ns, Vivado-Lauf rund 10 min), die Programme aus Schritt 2 stimmen
in Code und Daten mit denen des Stands C4r überein.

## Auf das Board bringen und starten

Die Werkzeuge in `ng/funk/werkzeug/` laufen auf dem PC und sprechen die Boards über ssh an (`b.sh`). Adressen über
`HNAP_BS` / `HNAP_UE`, das root-Passwort liest `b.sh` aus der Datei `HNAP_PW_DATEI` (Vorgabe `/run/user/<uid>/hnap_pw`,
also im tmpfs) und reicht es nur über die Umgebung an `sshpass -e` weiter.

Auf dem Board liegen:

| Datei | Ort |
|---|---|
| Bitstrom | `/lib/firmware/hnap_ng_c4r.bit.bin` (Name in `/etc/hnap_ng/hnap.conf`, Schlüssel `BITSTROM`) |
| Programme und `hnap_up.sh` | `/root/hnap_ng/` |
| FIR-Datei des AD9361 | `/root/AD9361_256kSPS.ftr` (aus `HNAP4PlutoSDR/`) |
| Weboberfläche | `/root/hnap_ng/web/`, eingerichtet mit `ng/funk/werkzeug/web_uebertrage.sh BOARD bs\|ue` |

Danach schaltet die Weboberfläche (`http://<board>:8080/`) das Board auf HNAP: Bitstrom laden, Funkbaustein
einstellen, Programm starten. Von Hand dasselbe:

```sh
/root/hnap_ng/hnap_up.sh start -r bs -b hnap_ng_c4r.bit.bin -g 22 -t -30 --dl-lo 439700000 --ul-lo 430300000
/root/hnap_ng/hnap_ng_mac -r bs -d mem --no-rf-enable -g 22 -t -25 --fein --ul-snr-soll 26 --erstfehler 20
# UE: hnap_up.sh start -r ue … -g 40;  hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t -25 --lo-correct --fein
```

Danach trägt `tap0` die Adressen 10.123.0.1 (BS) und 10.123.0.2 (UE). `-t` ist die Sendedämpfung in dB; hängt eine
Endstufe dahinter, die Grenze in `/etc/hnap_ng/web.conf` (`TX_GRENZE_DB`) passend setzen.

## Prüfstände

`ng/tb/<name>`: `make -C ng/tb/<name> all` (Verilator und Python, Vergleich Wert für Wert mit den Modellen in
`ng/sim`). Die Prüfstände `fpga_ng/tb/ap41` bis `ap55` (Bauabnahme, Inbetriebnahme) waren an die Laborumgebung
gebunden (alter Arbeitsbaum, Nachbarprojekte, absolute Pfade) und laufen hier nicht ohne Anpassung; sie sind als
Dokumentation enthalten.

## Herkunft und Lizenzen

Copyright (C) 2026 Kevin Huse, DL5OP. HNAP-NG steht unter der **GNU General Public License v3.0** (`LICENSE`).

| Bestandteil | Herkunft | Lizenz |
|---|---|---|
| `HNAP4PlutoSDR/` (Submodul, mit liquid-dsp und libfec) | HAMNET-Access-Protocol/HNAP4PlutoSDR | LGPL-3.0 (liquid-dsp: MIT) |
| ADI HDL, Kern `axi_ad9361` (nicht im Repo, `ext/adi-hdl`) | analogdevicesinc/hdl | siehe dort |
| `ng/ext/sionna_bg/` (LDPC-Basisgraphen, 3GPP TS 38.212) | NVIDIA Sionna | Apache-2.0 |
| Stiftbelegung des LibreSDR in `fpga_ng/board/` | aus den Board-Dateien von openwifi-hw übernommen (Fakten) | – |

Die Programme binden aus der Vorlage `tap_dev.c`, `log.c` und die CRC von liquid-dsp ein.

---

## English

HNAP-NG is a narrowband OFDM radio link for IP traffic between a base station (BS) and user equipment (UE), running
on the **LibreSDR** (Zynq-7020 + AD9361). All signal processing runs in the FPGA; the MAC runs under Linux on the ARM.
It started as an FPGA port of [HNAP4PlutoSDR](https://github.com/HAMNET-Access-Protocol/HNAP4PlutoSDR) and now has a new
physical layer: 200 kHz channel, OFDM (FFT 64, 44 used subcarriers at 4 kHz), LDPC with 15 rate steps from QPSK 1/5
to 256QAM 5/6, HARQ with incremental redundancy, frequency-division duplex, closed loops for gain, UE power, timing
advance, frequency and sample clock, optional crest-factor reduction and digital predistortion in the transmitter, and
a web interface on both boards. UEs are half-duplex.

Measured with two boards (10 min load per direction): UL 725 kbit/s, DL 662 kbit/s, ping 22 / 37 / 55 ms. State C4r
(2026-12-04), tested with exactly one BS and one UE. **All documentation is in German**; start with
`ng/fpga/schlussbericht.md` and the data sheet `ng/fpga/HNAP-NG_Datenblatt.pdf`.

**Build:** Vivado 2022.2, Vitis 2022.2 ARM gcc 11.2.0, ADI HDL `2021_R2-6-gd0336c0f` (`axi_ad9361` only). Steps:
`git submodule update --init --recursive`; `JOBS=4 fpga_ng/ref/build_ref.sh` (reference build of liquid-dsp/libfec);
`make -C fpga_ng/sw arm-static-c3` (board programs); clone ADI HDL into `ext/adi-hdl`, source Vivado's `settings64.sh`,
package `axi_ad9361`, then `vivado -mode batch -source fpga_ng/board/scripts/build_hw.tcl` (bitstream). Verified on
2026-12-09 from a fresh clone, following exactly these steps: the bitstream is bit-identical to state C4r. The board runs the openwifi LibreSDR
image (Linux 5.10, `ad9361_drv.ko`), which is not part of this repository. Deployment and start: see the German
section above and `ng/fpga/schlussbericht.md`.

**License:** Copyright (C) 2026 Kevin Huse, DL5OP. GNU GPL v3.0 (`LICENSE`). Third-party parts: HNAP4PlutoSDR (submodule, LGPL-3.0; liquid-dsp MIT),
ADI HDL (not included), LDPC base graph tables from NVIDIA Sionna (Apache-2.0, `ng/ext/sionna_bg`).
