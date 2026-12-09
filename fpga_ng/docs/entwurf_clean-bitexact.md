# Entwurf „clean-bitexact“ – HNAP-PHY als Clean-Room-HDL in der PL des LibreSDR

Stand: 2026-11-23. Blickwinkel dieses Entwurfs: **alle PHY-Blöcke neu in schlankem, synthetisierbarem Verilog-2001**, streng an
der liquid-dsp/HNAP-C-Referenz ausgerichtet (vektorgenaue Verifikation je Block), **ohne lizenzpflichtige Xilinx-Cores und ohne
Xilinx-Primitive im PHY-Kern** (eigene 64er-FFT, eigener Viterbi, eigener CORDIC, eigener Async-FIFO), bei 256 kS/s stark
zeitgemultiplext.

Kürzel für Belege: `H/` = `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/src/`, `L/` = `…/HNAP4PlutoSDR/liquid-dsp/`,
`F/` = `…/HNAP4PlutoSDR/libfec/`, `D01`…`D10` = Spec-Dokumente `fpga/docs/01_…md` … `10_…md` (dort stehen die
Verifikationsprotokolle), `REF/` = `fpga/ref/`. Aussagen ohne Beleg im Code sind als **OFFEN** markiert; Zahlen zu Ressourcen und
Taktbudgets sind **Schätzungen dieses Entwurfs** (so gekennzeichnet) und erst durch Synthese/Simulation zu bestätigen.

---

## 0. Kurzfassung

1. **Schnitt:** Die gesamte PHY (Ratenwandlung, Sync, CFO, Kanalschätzung, Entzerrung, Demapper, Deinterleaver, Viterbi,
   CRC-Prüfung, komplette Sendekette, DLCTRL-Auswertung, RA-Detektion) **und** die TDMA-Zeitbasis (Frame/Subframe/Symbol/Sample,
   DL/UL-Versatz, Timing-Advance, PTT) liegen in der PL. Auf dem ARM bleiben MAC (Scheduler, Fragmentierung, Nachrichten,
   Zustandsautomaten, CRC-Erzeugung samt Füllbytes), TAP, AD9361-Steuerung über den Kernel-Treiber, AGC-Stellentscheidung und
   LO-Nachstimmung. Die Naht ist die heutige PHY↔MAC-Funktionsschnittstelle (`H/phy/phy_bs.h:78-82`, `H/phy/phy_ue.h:100-105`,
   D05 §2).
2. **Eine Taktdomäne für die ganze PHY:** `clk_s` = `l_clk` des AD9361 (8,192 MHz bei 2,048 MS/s in 2R2T-LVDS, D07 §5.4) =
   **32 Takte je 256-kHz-Abtastwert, 2176 je OFDM-Symbol**. Kein CDC im Datenpfad; die Zeitbasis zählt Abtast-Strobes. Nur die
   PS-Naht (AXI-Lite, FCLK0) wird über Handshake/Async-FIFO/Dual-Clock-RAM angekoppelt.
3. **Bitgenauigkeit, zweistufig:** (a) alles Ganzzahlige ist **bitgenau** zur C-Referenz: CRC, Scrambler, Faltungscode,
   Punktierung, Interleaver, Repack, Mapping-Indizes, Pilot-PN, S0/S1, Rahmenraster, Deinterleaver, Viterbi (SSE2/NEON-Arithmetik),
   DLCTRL. (b) Alles, was in der Referenz in `float` rechnet (IFFT-Ausgang, Sync, Kanalschätzung, Pilot-Tracking, QAM-Softbits),
   wird **bitgenau gegen ein eigenes Festkomma-Golden-Model** geprüft, das seinerseits mit Toleranzen gegen die Float-Referenz
   validiert wird (I16 ±1 LSB, Softbits ±1 LSB, Entscheidungen/Sample-Indizes identisch, dekodierte Bytes identisch).
4. **Ein Bitstrom für BS und UE**, Rolle per Register. Unterschiede sind Zustandsautomaten und die Kontext-RAM für 14 Nutzer;
   alle Rechenwerke werden geteilt.
5. **Geschätzter Bedarf** (eigene Logik, ohne `axi_ad9361`): ca. 9–10 k LUT, 9 k FF, 30 DSP48, 21 BRAM36 – jeweils unter 20 %
   des XC7Z020.
6. **Befund zur Aufgabenstellung:** Der LibreSDR trägt nach allen Belegen einen **xc7z020clg400-1**, nicht CLG484
   (`refs/openwifi-hw/boards/libresdr/…/system.bd:1131`, D07 §1, D08 §5). Logikressourcen sind identisch; Pinout nur für CLG400
   vorhanden. Am Gerät zu bestätigen (**OFFEN**).

---

## 1. Leitlinien und Entwurfsentscheidungen

| Nr. | Entscheidung | Begründung / Beleg |
|---|---|---|
| E1 | Referenzstand = HNAP `master` 8c70b68 (= v1.0.0), liquid-Fork a255462, libfec-Fork b870f83 | einzige bitgenaue Referenz mit Vektoren (D01 §0, D09); `develop`/v2.0.0-rc1 ist on-air-inkompatibel (D10 §7). Pilotlage im DL-Slot, PN-Reset-Regel und DL-Austastung werden als Parameter/Register geführt (§11, Risiko R1) |
| E2 | Nur Default-Allokation `phy_config_default_64` (Bins 0..19, 44..63; Piloten 2,7,12,17,46,51,56,61) | nur diese ist vermessen (`H/phy/phy_config.c:98-132`, D01 §3); alle ROMs (S0/S1, Zellenlisten, Interleaver) hängen daran. Andere Allokationen: **OFFEN**, nicht Teil des Entwurfs |
| E3 | PHY-Kern in `clk_s = l_clk`, Sample-Strobe `ce_s` als Zeitbasis | FCLK0 liefert 390,625 Takte je Abtastwert (nicht ganzzahlig) und ist asynchron zum AD9361-Takt (D07 §5.4, §9.3 Regel 2); alle Fabric-Ports des `axi_ad9361` sind synchron zu dessen `clk` = `l_clk` (D08 §3, `axi_ad9361_lvds_if.v:288-292`) |
| E4 | Keine Xilinx-IP/XPM/Primitive im PHY-Kern; RAM/DSP nur durch Inferenz | Anforderung dieses Blickwinkels; Xilinx-Viterbi ist kostenpflichtig, die lokale Evaluierungslizenz ist abgelaufen (D06 §5); XPM/IP sind mit iverilog/verilator nicht simulierbar (D06 §4). Einzige Fremd-IP im Design: `axi_ad9361` (ADI, Plattformrand) und PS7 |
| E5 | Kein Code aus openofdm/openwifi-hw/tetra-zynq-phy; nur Konzepte | AGPLv3/LGPLv3/GPLv3-Fremdanteile (D06 §7), TETRA-Repo ohne Lizenz und mit Taktfehler im BD (D08 §4). `/home/kevin/openwifi` wird nur als `ip_repo_paths` gelesen |
| E6 | Viterbi bildet die **SSE2/NEON-Arithmetik** des libfec-Forks nach (4-bit-Zweigmetrik, 8-bit-Modulo-Pfadmetrik, volle Rückverfolgung ab Zustand 0) | nur so bytegleich zu `fec_decode_soft` (D01 §8, D04 §6; Golden-Model `fpga/scratch/04_verify/v3_liquid.c`, `vit_model`); die portable Variante `F/viterbi27_port.c` weicht ab |
| E7 | Verarbeitung „retrospektiv“ aus einem Sample-Ringpuffer; der NCO-Mischer sitzt am FFT-Lader, nicht im Sample-Strom | die Referenz wertet S0a ein Sample nach der Detektion aus (`L/src/multichannel/src/ofdmframesync.c:656-701`, D04 §4.4) – in 32 Takten ist keine FFT fertig. Mit Ringpuffer und Sample-Index-Buchführung sind die **Sample-Indizes aller Entscheidungen identisch** zur Referenz, die Rechnung darf nachlaufen (§5.3) |
| E8 | Referenzfehler werden einzeln entschieden (Tabelle §11): on-air-wirksame Eigenheiten nachbilden, reine Implementierungsfehler korrigieren, jeweils mit Vergleichsschalter für die Vektorprüfung | D02 §11, D03 §14, D04 §7, D05 §8 |
| E9 | Testbenches selbstprüfend mit Exit-Code, Vergleich per Datei, keine Textsuche, keine an die RTL angepassten Modelle | Lehre aus D08 §6 |
| E10 | Speicher als inferierte RAMs (Arrays), keine Registergräber | D08 §8 („keine Arrays“ führte zu 493 FF für eine DMA-Brücke) |

---

## 2. PS/PL-Schnitt

### 2.1 Was in die PL wandert

| Funktion | heute | Bemerkung |
|---|---|---|
| Ratenwandlung 2,048 MS/s ↔ 256 kS/s | Pluto-FPGA (`fir_compiler`, 129 Taps, D05 §5) | fehlt im LibreSDR-Design, muss neu (`hnap_rate_rx/tx`); liegt **außerhalb** des bitgenau geprüften Kerns, weil die C-Referenz bei 256 kS/s beginnt/endet (D07 §5.4) |
| Zeitbasis TX/RX, DL/UL-Versatz 34 Symbole, Timing-Advance, PTT | `H/phy/phy_bs.c:78-79`, `H/phy/phy_ue.c:153-160`, `H/runtime/client.c:199-231` | ersetzt Threads, Barrieren, `tx_shift`, `DL_UL_SHIFT_COMP_*`, GPIO-Thread |
| TX-Kette komplett: Scrambler, FEC, Punktierung, Interleaver, Repack, Mapper, Piloten, IFFT, CP, S0a/S0b/S1, Sync-Info, DLCTRL-Bau, Assoc-Request, ULCTRL | `H/phy/phy_bs.c:123-304,530-547`, `H/phy/phy_ue.c:462-475,509-564,601-718` | Eingang: Kanalbytes inkl. CRC + Deskriptor |
| RX-Kette komplett: S0/S1-Sync, CFO, Kanalschätzung (inkl. Polynomglättung), Entzerrung, Pilot-Tracking, Soft-Demapper, Deinterleaver, Viterbi, Descrambler, CRC-Prüfung | `L/…/ofdmframesync.c`, `H/phy/phy_common.c:166-190`, `H/phy/phy_ue.c:184-352`, `H/phy/phy_bs.c:306-506` | Ausgang: Kanalbytes + Status + Messwerte |
| DLCTRL-Auswertung im UE (welcher Slot gehört mir) | `H/phy/phy_ue.c:212-239` | muss in PL: DL-Slot 0 beginnt 2 Symbole nach dem DLCTRL (D05 §7.3) |
| Empfängerkontext je Nutzer (BS) | `ofdmframesync fs` in `H/mac/mac_bs.h:36` | Kontext-RAM in PL, MAC hält nur noch den Index |
| RA-Detektion und `rach_timing` | `H/phy/phy_bs.c:567-581` | |
| CFO-Filter beim Re-Sync (0,8/0,2), RSSI-Rohwert | `H/phy/phy_ue.c:168-173,426-430` | Festkomma auf NCO-Worten; RSSI als Energie-Rohwert, dB-Wandlung in PS |

### 2.2 Was auf dem ARM bleibt (und warum)

| Funktion | Grund |
|---|---|
| MAC: Scheduler BS/UE, Assoziation, MCS-Wechsel, Fragmentierung, Queues, Nachrichten (`H/mac/*`) | Protokolllogik mit dynamischem Speicher; Fristen im ms-Bereich (D05 §2.6, §7.5) |
| **CRC-Erzeugung + Füllbytes** (`lchan_calc_crc`, `H/mac/mac_channels.c:108-124`) | Füllung per `rand()`; bleibt in der MAC, damit die MAC-Quellen unverändert bleiben und Vektoren aus `test_mac` byteweise einspielbar sind. Die PL **prüft** den CRC nur (Statusbit) |
| TAP-Gerät, Konfiguration, Syslog | Kernel-Schnittstelle |
| AD9361: LO, Gains, FIR-Datei, Rate, IP-Register (`dac_data_sel`, RATE, Format) | läuft über Kernel-Treiber/SPI; PL liefert nur Messwerte (D07 §9.4) |
| AGC-Entscheidung (Soll −15 dB, Schwelle 3 dB, Filter 0,25; `H/runtime/client.c:143-152`, `H/phy/phy_config.h:56-58`) | einmal je Frame, braucht IIO-Schreibzugriff; `log10` gehört nicht in die PL |
| LO-Grobabgleich/XO-Kalibrierung (`H/runtime/client.c:302-348`) | IIO-Schreibzugriff, 16 Subframes Mittelung |

### 2.3 Abweichungen vom Zielbild „alles PHY in PL“ – keine funktionalen

- Die **Polynomglättung 4. Ordnung** bleibt in der PL (D03 §14.2 schlug die PS vor): in der BS folgt der Assoc-Request direkt auf
  S1 (Symbole 52/53, `H/phy/phy_ue.c:519-533`), im UE das Sync-Info-Symbol (61/62, `H/phy/phy_bs.c:530-538`); ein PS-Umweg mit
  Linux-Jitter innerhalb von ein bis zwei Symbolen (265 µs) ist nicht tragfähig. Die Glättung ist ein konstanter Rang-5-Projektor
  (D04 §4.7) und kostet einen sequenziellen MAC.
- **RSSI in dB** und **AGC-Stellgröße** werden in der PS gerechnet (PL liefert `E` des Detektionsfensters als 32-bit-Rohwert;
  `get_rssi = 10·log10(E/64)`, D04 §4.3). Das ist PHY-Funktionalität der Referenz (`H/phy/phy_ue.c:426`), aber ohne Echtzeitbezug.
- **CRC-Erzeugung** bleibt MAC-seitig wie in der Referenz (dort ebenfalls nicht in der PHY, D02 §5).

---

## 3. Blockdiagramm

```
                 l_clk-Domäne  clk_s = 8,192 MHz (R=8, 2R2T)  –  ce_s = 256-kHz-Strobe (alle 32 Takte)
 ┌────────────┐
 │ axi_ad9361 │ adc_data_i0/q0[15:0], adc_valid_i0 (alle 4 Takte)
 │  (ADI-IP)  ├──────────────► hnap_rate_rx ──► s16.11 I/Q @256k ──► hnap_rx_ringbuf (256 Samples, Schreibindex = n_rx)
 │            │                 (÷8, 3 Stufen)        │ dbg_iq_cap/inj (FIFO zur PS)         │ wahlfreier Lesezugriff
 │            │                                       ▼                                       ▼
 │            │                              hnap_timebase ◄── sync_set ──┐          hnap_rx_load: NCO-Mischer (hnap_nco)
 │            │                              (tx_frame/sf/sym/smp,        │           + Energie E  ──► hnap_fft64 (RX)
 │            │                               rx_frame/sf/sym/smp,        │                               │ X[k] s24.11
 │            │                               TA, UL/DL-Offset, PTT)      │        ┌──────────────────────┴───────────────┐
 │            │                                   │ Ereignisse            │        ▼                                      ▼
 │            │                                   ▼                       │  hnap_sync (SEEK/S0a/S0b/S1-FSM,      hnap_rx_freqfifo (2 Symbole)
 │            │                              hnap_slotctl (Rolle BS/UE,   │   Metriken P,Q,t0; CORDIC/DIV-Nutzer)         │
 │            │                               Symbol-Typ, Slot-Deskr.,    │        │ acq, tau, nu_hat                     ▼
 │            │                               Job-Erzeugung TX/RX)        └────────┤                              hnap_eq_track
 │            │                                   │                                ▼                              (X·R, Pilot-Fit, exp(-jθ)/g,
 │            │                                   │                         hnap_chest (|G|,arg G, Unwrap,          CFO-Regler → NCO)
 │            │                                   │                          Rang-5-Glättung, R=1/G)                      │ Zellen s16.13
 │            │                                   │                                │  R[40]                                ▼
 │            │                                   │                                ▼                              hnap_cellfifo (256 Zellen)
 │            │                                   │                         hnap_ctx_ram (BS: 16 Kontexte:                │
 │            │                                   │                          R[40], θ, dθ, φ', p1', g', g1')              ▼
 │            │                                   │                                                               hnap_demap_soft (QPSK/QAM16/64/256)
 │            │                                   │                                                                       │ Softbit u8 + Position p
 │            │                                   │                                               hnap_ilv_rom ──► Adresse perm[p]
 │            │                                   │                                                                       ▼
 │            │                                   │                                                    hnap_softbuf A/B (2×4096×8) + Steuer-Softbuf
 │            │                                   │                                                                       │ Job (Kanalart, Länge, Rate)
 │            │                                   │                                                                       ▼
 │            │                                   │                                                    hnap_viterbi27 (P=8 Butterflies, Block-Traceback)
 │            │                                   │                                                                       │ Bytes
 │            │                                   │                                                    hnap_descr_crc (Descrambler, CRC8/16-Prüfung,
 │            │                                   │                                                                    DLCTRL-Parser im UE)
 │            │                                   │                                                                       │ Datensätze
 │            │                                   ▼                                                                       ▼
 │            │   hnap_tx_ctl ──► hnap_tx_coder (Scrambler → convenc → Punktierung → tx_bit_ram)             hnap_rxq (Async-FIFO → clk_axi)
 │            │        ▲            │  perm[p] aus hnap_ilv_rom
 │            │        │            ▼
 │            │   tx_byte_ram   hnap_mapper (Repack, Konstellations-ROM, Zellenraster, Pilot-PN hnap_mseq8)
 │            │  (Dual-Clock)       │ X[k] s18.6
 │            │                     ▼
 │            │                 hnap_fft64 (TX, invers) ──► CP-Einfügung ──┐
 │            │                 hnap_preamble_rom (S0a/S0b/S1 als I16) ────┤──► Sättigung s16 ──► hnap_rate_tx (×8)
 │            │◄── dac_data_i0/q0[15:0], gehalten je dac_valid_i0 ─────────────────────────────────────┘
 │            │◄── up_txnrx/up_enable bzw. gpio_ctl[n] ◄── PTT (hnap_timebase)
 └────────────┘
───────────────────────────────────────── CDC (Handshake / Async-FIFO / Dual-Clock-RAM) ─────────────────────────────────────────
                 FCLK0-Domäne  clk_axi = 100 MHz
   hnap_axil_regs (AXI4-Lite @0x43C0_0000)  ·  TX-Byte-RAM Port A  ·  RX-Datensatz-FIFO lesen  ·  IQ-Debug-FIFOs  ·  irq → IRQ_F2P[0]
        ▲
   PS: HNAP-MAC (unverändert) + phy_pl_bs.c/phy_pl_ue.c (neu) + libiio/sysfs für ad9361-phy
```

---

## 4. Takt-, Reset- und CDC-Konzept

### 4.1 Takte

| Takt | Quelle | Frequenz | Nutzer |
|---|---|---|---|
| `clk_s` | `l_clk`-Ausgang des `axi_ad9361` (IBUFGDS+BUFG vom AD9361 DATA_CLK, kein MMCM; D07 §4) | 8,192 MHz bei 2,048 MS/s, 2R2T, LVDS (4 Takte je AD9361-Abtastwert, `axi_ad9361_lvds_if.v:229-250`) | gesamte PHY, Zeitbasis, Ratenwandler; `axi_ad9361/clk` wird wie in openwifi an `l_clk` gelegt (`system.bd:5894-5895`), **nicht** an FCLK0 (Fehler des TETRA-BD, `create_bd.tcl:297`) |
| `clk_axi` | FCLK0 | 100 MHz | AXI-Lite, PS-seitige Ports der RAM/FIFOs |
| `delay_clk` | FCLK1 | 200 MHz | nur IDELAYCTRL der ADI-IP |

`ce_s` (256 kHz) wird vom Dezimator erzeugt (jeder 8. `adc_valid_i0`); der TX-Interpolator schaltet sein Ausgangsregister genau
einmal je `dac_valid_i0` weiter (D07 §4.3). Die Phase `adc_valid`↔`dac_valid` ist nur nach dem DAC-Sync-Schreibzugriff
(`0x79024044` Bit 0) definiert (`axi_ad9361_tx.v:165-178`); die PS-Software löst ihn im Hochlauf aus, die PL misst die Phase
(Register `RATE_PHASE`) und meldet Änderungen. Ob der Board-Treiber das selbst tut: **OFFEN** (D07 O5/O15).

**Taktbudget:** Jedes PHY-Modul bekommt die Parameter-Annahme `CLK_PER_SAMPLE ≥ 32`. Reicht das Budget nicht (Tabelle §7.2), ist
R = 16 (AD9361 4,096 MS/s, 64 Takte je Abtastwert) die billigere Stellschraube als eine zweite Domäne (D07 §9.3); die passende
AD9361-Taktkette dafür ist **OFFEN** (D07 §5.4). Ob der AD9361 bei 8,192 MHz DATA_CLK `dig_tune` besteht, ist am Board zu prüfen
(**OFFEN**, D07 O1). Timing-Constraint: `create_clock` auf `rx_clk_in_p` mit 30 ns (Reserve bis R = 32).

### 4.2 Reset

- `FCLK_RESET0_N` asynchron herein; je Domäne ein eigener 2-FF-Synchronisierer (asynchron setzen, synchron lösen).
- `clk_s` steht, solange der AD9361 nicht konfiguriert ist (D07 Risiken). Folgen: (a) die `clk_axi`-Seite der Registerbank darf
  nie auf eine Antwort aus `clk_s` warten – alle CDC-Handshakes haben einen Timeout und ein Statusbit `SCLK_ALIVE` (Toggle-Zähler
  aus `clk_s`, in `clk_axi` überwacht); (b) Software-Reset `CTRL.phy_rst` wird in `clk_s` synchronisiert und wirkt erst, wenn der
  Takt läuft.
- Jeder Halt/Neustart von `clk_s` (Ratenwechsel des AD9361) invalidiert die Zeitbasis: `STATUS.timebase_lost`, UE fällt in die
  Suche, BS startet den Rahmenzähler neu.

### 4.3 CDC (nur an der PS-Naht, eigene Module, mit iverilog simulierbar)

| Übergang | Mechanismus |
|---|---|
| quasi-statische Konfigurationsregister (`clk_axi` → `clk_s`) | Schattenregister, Übernahme per Toggle-Handshake „cfg_update“ (kein direkter Bus über 2 FF – Fehler in TETRA, D08 §3) |
| Befehlspulse (Commit, Kontext binden, RACH-Trigger) | Toggle-Synchronisierer mit Quittung |
| Statuswerte/Zähler (`clk_s` → `clk_axi`) | Snapshot-Handshake: Wert in `clk_s` einfrieren, Request/Ack; mehrbitige Zähler nie direkt über 2 FF (D08 §3: Gray-Bruch 18→1) |
| TX-Kanalbytes | inferierter Dual-Clock-Blockspeicher (Port A `clk_axi` schreiben, Port B `clk_s` lesen); Konsistenz über Commit-Bit je Parität (§8.3) |
| RX-Datensätze, IQ-Debug | `hnap_afifo` (eigener Gray-Zeiger-Async-FIFO, 32 bit breit, 2-FF-Zeigersynchronisierung) |
| Interrupt | Pegel aus `IRQ_STATUS & IRQ_ENABLE` in `clk_axi` |

XDC: `set_clock_groups -asynchronous` zwischen `rx_clk` und `clk_fpga_0` **nur zusammen** mit `set_max_delay -datapath_only` auf
den Gray-Zeigern und Handshake-Daten, damit vergessene Synchronisierer nicht unbemerkt bleiben (Kritik aus D08 §3).

---

## 5. Zeitbasis und Ablaufsteuerung

### 5.1 Raster (belegt)

68 Samples je Symbol, 64 Symbole = 4352 Samples je Subframe, 8 Subframes = 34 816 Samples je Frame (`H/phy/phy_config.h:36-48`).
DL: 0–1 DLCTRL, 3+15k Pilot-Vorsymbol, 4+15k…17+15k Slot k; Subframe 0: 59 S0a, 60 S0b, 61 S1, 62 Sync-Info
(`H/phy/phy_bs.c:212-213,530-538`). UL: Slots 0–13, 15–28, 34–47, 49–62; ULCTRL 30, 32; RA in Subframe 0: 49 PTT, 50 S0a, 51 S0b,
52 S1, 53 Assoc-Request, 54 PTT aus (`H/phy/phy_ue.c:519-533,628,679-685`). UL-Symbol s liegt nominell zeitgleich mit DL-Symbol
s+34 (`H/phy/phy_config.h:49`).

### 5.2 `hnap_timebase`

Zwei Zähler in `clk_s`, weitergeschaltet mit `ce_s`:

- **TX-Zähler** `{tx_sf[2:0], tx_sym[5:0], tx_smp[6:0]}` plus `tx_frame[15:0]`.
  BS: frei laufend ab Freigabe. UE: abgeleitet aus dem RX-Zähler: `tx = rx − 34·68 + UE_TX_OFFS − TA` (in Samples, modulo Frame);
  `UE_TX_OFFS` ersetzt `DL_UL_SHIFT_COMP_UE` und das ungeklärte „+1“ (`H/phy/phy_ue.c:160`), `TA` den Wert aus
  `associate_response` (8 bit) bzw. `timing_advance` (13 bit; `H/mac/mac_messages.h:63,78`). Änderungen von `TA` werden nur in einem
  PTT-losen Symbol wirksam (kein Sprung mitten im Burst).
- **RX-Zähler** `{rx_sf, rx_sym, rx_smp}`.
  BS: `rx = tx − 34·68 − BS_RX_OFFS` (ersetzt `DL_UL_SHIFT_COMP_BS = 9` Symbole, `H/phy/phy_config.h:65`; neuer Wert = gemessene
  Latenz Ratenwandler + AD9361 + Kabel, in Samples; **OFFEN**, Messung in Phase P6).
  UE: bei Sync-Akzeptanz gesetzt auf `rx_sf = 0`, `rx_sym = 62` (`H/phy/phy_ue.c:153-154`), Sample-Phase so, dass Sample s+1 (erstes
  CP-Sample nach S1, D04 §4.8) `rx_smp = 0` ist.

Ereignisausgänge (je ein Takt): `tx_sym_start`, `rx_sym_end` (Sample 67 eingeschrieben), `sched_irq` (bei `tx_sym == SCHED_SYM`),
Latch-Punkte (§8.3), `resync_arm` (UE: `rx_sf == 0 && rx_sym == 48`, entspricht `H/phy/phy_ue.c:426-430`), `ra_window`
(BS: `rx_sf == 0 && rx_sym ≥ 48`, `H/phy/phy_bs.c:567-576`).

**PTT:** `ptt = 1` von `(Burstbeginn − PTT_LEAD)` bis `(Burstende + PTT_LAG)` in Samples, aus der Symbolbelegung des UE-Senders
abgeleitet; zusammenhängende/benachbarte Bursts werden verschmolzen. Damit entfallen die PTT-Lücken der Referenz (UL-Slot 1 +
ULCTRL 0, `H/phy/phy_ue.c:635-636,711-712`). Ausgabestift: **OFFEN** (kein PTT-Stift im LibreSDR-XDC, D07 O6) – Kandidaten
`up_txnrx`, `gpio_ctl[n]`.

### 5.3 Retrospektive Verarbeitung (E7)

`hnap_rx_ringbuf` speichert die letzten 256 Abtastwerte roh (vor dem NCO), adressiert mit dem laufenden Sample-Index `n_rx[31:0]`.
Jede Auswertung der Referenz ist durch (Endindex des 68er-Fensters, NCO-Zustand) definiert; `hnap_rx_load` liest das Fenster
nachträglich aus, mischt beim Auslesen mit dem NCO (`θ(n) = θ_ref + dθ·(n − n_ref)`) und lädt die FFT. Dadurch gilt:

- die **Sample-Indizes** von Detektion `t0`, S0a `t0+1`, S0b `t0+33`, S1-Versuchen `t0+101−round(tau')+32n` und Akquisition `s`
  sind identisch zur Referenz (D04 §4.8, Tabelle), obwohl die Ergebnisse 16–20 Samples später vorliegen;
- ein Frequenz-Update (S0b-CFO bzw. Pilot-Regler) wirkt ab demselben Sample wie in der Referenz, solange die Auswertung des
  Symbols n abgeschlossen ist, bevor Symbol n+1 geladen wird (Budget §7.2);
- die pufferabhängige Referenz-Eigenheit „doppeltes Sample/zusätzlicher NCO-Schritt“ in `find_data_start`
  (`ofdmframesync.c:417-460`, D03 §4.3: 86 gegenüber 87 `dθ`) wird durch einen Parameter `NCO_EXTRA_STEP` (0 = Einspeisung
  sampleweise, 1 = 136er-Puffer) für den Toleranzvergleich wählbar gemacht. On-air ist sie wirkungslos (konstante Phase, vom
  Pilot-Offset `p0` aufgefangen) – das ist eine Herleitung dieses Entwurfs, in P3 per Simulation zu bestätigen.

Ringtiefe 256 genügt: größter Rückgriff ist das CFO-Fenster `t0−34…t0+29` bei Rechenbeginn ca. `t0+40` (Schätzung).

---

## 6. Modulliste

Konventionen: alle Module `clk`, `rst` (synchron, aktiv 1). Handshake „V“ = nur `valid` (kein Rückstau, Senke ist garantiert
schneller), „VR“ = `valid`/`ready`. Festkomma `sW.F` = W bit vorzeichenbehaftet, F Nachkommabit; `uW.F` vorzeichenlos.
Phasen: `s16`, 2π ≙ 2^16 (falls nicht anders genannt). Rundung: wenn nicht anders angegeben „halb aufrunden“ (Addition von
0,5 LSB, dann Abschneiden); Sättigung nur, wo genannt.

### 6.1 Plattformrand

| Modul | Zweck | Ports / Formate | Bemerkung |
|---|---|---|---|
| `hnap_board_top` | Stifte, `ad_iobuf`, SPI0 direkt, BD-Instanz | nach `system_top.v`-Vorbild neu geschrieben | Stiftliste aus `system.xdc:43-141` (Fakten), Datei neu (Lizenz, D07 §11) |
| `hnap_rate_rx` | ÷8: 2,048 MS/s → 256 kS/s | Ein: `adc_i/q s12` (aus `adc_data_*[11:0]`, D07 §4.2), `adc_valid`; Aus: `rx_i/q s16.11`, `ce_s` | 3 Stufen (Halbband ÷2, Halbband ÷2, Kanalfilter ÷2), sequenzieller MAC; DC-Gewinn 1,0, Ausgang gesättigt. Koeffizienten **eigener Entwurf** (Durchlass ±82 kHz, Sperrbereich ab 174 kHz ≥ 80 dB – Zielwerte dieses Entwurfs; Pluto-Original: Durchlass 85,3 kHz/80 dB, D10 §8). Pegelbezug zum Pluto-`fir_compiler` **OFFEN** (D07 O8) |
| `hnap_rate_tx` | ×8: 256 kS/s → 2,048 MS/s | Ein: `tx_i/q s16` (I16-Einheiten), `ce_s`; Aus: `dac_i/q s16` MSB-bündig (`[15:4]` wirken, `axi_ad9361_tx_channel.v:284`), gehalten je `dac_valid_i0` | gleiche Filterfamilie; Gruppenlaufzeit beider Wandler geht in `BS_RX_OFFS`/`UE_TX_OFFS` |
| `hnap_afifo` | Async-FIFO, Gray-Zeiger | `wr_clk/wr_en/wr_data[31:0]/full`, `rd_clk/rd_en/rd_data/empty`, Parameter Tiefe | eigene Implementierung, inferiertes RAM |
| `hnap_axil_regs` | AXI4-Lite-Slave, Registerbank, RAM-Fenster | 16-bit-Adresse, 32 bit Daten | Strukturidee aus `tetra_axi_lite_regs.v` (AW/W unabhängig latchen, W1C mit Hardware-Vorrang, D08 §3), Code neu |

### 6.2 Gemeinsame Rechenwerke

| Modul | Zweck | Ports / Formate | Zeitverhalten (Schätzung) |
|---|---|---|---|
| `hnap_fft64` | 64-Punkt-FFT/IFFT, Radix-2, in-place, **ein** Butterfly, unnormiert | Parameter `DW` (RX 24, TX 25), `INVERSE`; Laden: `in_valid`, `in_idx[5:0]`, `in_re/im sDW`; Start; Ausgabe `out_valid`, `out_idx` (natürliche Bin-Reihenfolge 0..63), `out_re/im`; Twiddle-ROM 32× `s18.16` | 64 Laden + 192 Butterflies × 2 Takte + 64 Ausgeben ≈ 520 Takte; 2 DSP48 (inferiert). Vorzeichen-/Normierungskonvention der Referenz: vorwärts `exp(−j2πkn/64)`, rückwärts `exp(+j…)`, beide ohne 1/N (D04 §2, D09 §9). Rundung je Stufe: RX Abschneiden nach voller Breite (kein Skalieren, 6 bit Wachstum eingeplant), TX siehe `hnap_ofdm_tx` |
| `hnap_nco` | 32-bit-Phasenakkumulator, 1024er Sinus-ROM, `mix_down` | `theta[31:0]`, `dtheta[31:0]` laden/addieren; Index `((theta + 2^21) >> 22) & 0x3ff`, cos = Index+256 (`L/src/nco/src/nco.c:359-363,170-180`); Ein/Aus `s16.11`; Tabelle `s16.15` | 1 Sample je 4 Takte (1 DSP im Zeitmultiplex, 4 Produkte). Frequenzwort ist **vorzeichenbehaftete 32-bit-Ganzzahl**; die float-Quantisierung von `nco_crcf_constrain` (256-LSB-Raster, UB bei kleinen negativen Werten, D04 §4.12) wird **nicht** nachgebildet |
| `hnap_cordic` | Vektor-Modus (Betrag, Phase) und Rotations-Modus, 16 Iterationen, sequenziell | Ein `s18`/`s18`, Phase `s18` (2π ≙ 2^18 intern, Ausgabe `s16`); VR | 18 Takte je Operation; Nutzer per Arbiter: `hnap_sync`, `hnap_chest`, `hnap_eq_track` |
| `hnap_divu` | sequenzieller Dividierer (Kehrwert) | `u18/u18 → u18.16`; VR | 20 Takte; Nutzer: `hnap_chest` (1/A), `hnap_eq_track` (1/g) |
| `hnap_mseq` | m-Sequenz nach liquid: `b = parity(v & g)`, `v = ((v<<1)\|b) & mask` (`L/src/sequence/src/msequence.c:166-177`) | Parameter m, g, a; `advance`, `reset`, `bit` | Pilot: m=8, g=0x8E, a=0x80; erste 32 Bits `10110001 11101000 01111111 10010000` (D01 §4) als Selbsttest |
| `hnap_crc_liquid` | CRC8/CRC16 der Referenz: **32-bit-Register, Start 0xFFFFFFFF**, Polynom 0xE0 bzw. 0xA001 reflektiert, Ausgang invertiert/maskiert (`L/src/fec/src/crc.c:251-293`) | Byte-seriell: `init`, `byte_valid`, `byte[7:0]`, `crc8[7:0]`, `crc16[15:0]` | Prüfwerte: CRC8(„123456789“)=0x23, CRC16=0xB4D3, CRC8(00 00)=0x24 (D01 §8) |
| `hnap_ilv_rom` | Interleaver-Permutation je MCS: `out_bit[p] = in_bit[perm[p]]` | `mcs[2:0]`, `p[11:0]` → `perm[11:0]`, Latenz 1 | 16 104 Einträge × 12 bit (1008+1000+2016+2008+3024+3016+4032); Inhalt aus eigenem Generator-Skript nach `L/src/fec/src/interleaver.c:123-134,192-284`, geprüft gegen `REF/vectors/tables/intlv_perm_mcs0..6.txt` |
| `hnap_cellmap` | Zellenraster: Symboltyp und Trägerreihenfolge | Ein: Richtung, `sf`, `sym`; Aus: `sym_kind` (DLCTRL0/1, PILOT_ONLY, DATA_P, DATA_NP, S0A, S0B, S1, SYNCINFO, ULCTRL, RA, LEER), `pilot_sym` (aus den Tabellen DL = 0,1,3+15k+2j; UL = 0,2,..,12,15,..,61; `H/phy/phy_common.c:193-232`), je Bin `{null, pilot, data}` | Bin-Reihenfolge aufsteigend 0..63 (erst 0..19, dann 44..63), Bedingung `(Symbol ohne Pilot && Träger != NULL) \|\| Träger == DATA` (`H/phy/phy_common.c:139-190`, D01 §8); geprüft gegen `docs/data/01_phy_common/cell_order_dl/ul_slot0.txt` |

### 6.3 Sendekette

| Modul | Zweck | Ports / Formate | Bemerkung |
|---|---|---|---|
| `hnap_tx_ctl` | Job-Erzeugung aus Zeitbasis und Deskriptoren: wann welcher Kanal codiert und welches Symbol gesendet wird | Ein: Ereignisse, gelatchte Deskriptoren `{valid, mcs[2:0], kind}`; Aus: Coder-Job (VR), Symbol-Job (V) | BS: DLCTRL, 4 DL-Slots, Sync-Block in Subframe 0, Piloten immer (auch leere Slots, `H/phy/phy_bs.c:539-540`); UE: UL-Slots, ULCTRL, RA-Burst |
| `hnap_tx_coder` | Bytes → codierte Bits im `tx_bit_ram` | liest `tx_byte_ram` (Port B) bzw. Registerbytes (DLCTRL, Sync-Info, Assoc-Request); Schritte: optional Scrambler XOR `B4 6A 8B C5` zyklisch (nur DLCTRL/Sync-Info, `L/src/random/src/scramble.c:32-52`), Faltungscode K=7 `sr=(sr<<1)\|bit`, Ausgabe `parity(sr&0x6d)` dann `parity(sr&0x4f)` (`F/fec_conv_poly.c:32-33`), MSB-first, 6 Tailbits, Nullauffüllung auf Bytegrenze; Rate 3/4: Sendefolge A0 B0 A1 B2, Zähler läuft über den Tail (`L/src/fec/src/fec_conv_punctured.c:112-154`) | 1 Trellis-Schritt je Takt; größter Block 2262 Schritte (MCS 5) > 1 Symbol, daher Start 3 Symbole vor Slotbeginn. `tx_bit_ram` 8192×1: Slotbereich 0..4031, Steuerbereich ab 4096. CRC wird **nicht** erzeugt (kommt aus der MAC), außer CRC8 für DLCTRL (BS, `H/phy/phy_bs.c:237-243`), Sync-Info (`:135-141`) und Assoc-Request (UE, `H/phy/phy_ue.c:462-475`), die die PL aus Registern baut |
| `hnap_mapper` | Bits → Zellen eines Symbols | je Zelle `bps` Lesezugriffe `tx_bit_ram[perm[p]]` (Datenslots) bzw. direkt (Steuerkanäle, kein Interleaver); Repack MSB-first; QPSK: erstes Bit → Vorzeichen Im, zweites → Re, 1 = negativ (`L/src/modem/src/modem_qpsk.c`); QAM: obere bps/2 Bits → I, untere → Q, je Achse `gray_decode`, Pegel `(2g−L+1)` (D01 §8); Ausgabe `X[k]` als `s18.6` in **I16-Einheiten** (ROM-Werte `round(Pegel·α·8196/√40·64)`), Piloten `±8196/√40` in gleicher Skala aus `hnap_mseq` in Reihenfolge 46,51,56,61,2,7,12,17 | Zellen nach `num_repacked` bleiben 0 (BS-Verhalten; UE-Altdaten der Referenz werden nicht nachgebildet, §11 Nr. 8). PN-Reset: DL nur bei S0a in Subframe 0, UL vor jedem Pilot-Symbol (`H/phy/phy_bs.c:530-532`, `H/phy/phy_ue.c:541`); nopilot-Symbole und S0/S1 schalten nicht weiter |
| `hnap_ofdm_tx` | IFFT, CP, Präambeln, Ausgangsformat | `hnap_fft64` (invers, DW=25, Eingang `s18.6`, intern `s25.6`), Ausgabe: Abschneiden **zur Null** auf Ganzzahl und Sättigung auf `s16`; CP = letzte 4 Samples vorangestellt; S0a `s0[(i+56)%64]`, S0b `s0[(i+60)%64]`, S1 mit CP (`L/src/multichannel/src/ofdmframegen.c:237-272`) aus `hnap_preamble_rom` (2×64 komplexe I16-Werte, per eigenem Skript aus den m-Sequenzen m=6/g=0x21 und m=7/g=0x44 erzeugt, geprüft gegen `REF/vectors/tables/s0_time.txt`, `s1_time.txt`) | Skalierung der Referenz: `(int16_t)(8196.0·x)` mit Abschneiden zur Null (`H/platform/pluto.c:219-220`). Die HDL **sättigt** statt überzulaufen (Referenz läuft ab \|x\| ≈ 3,998 über; D07 §9.3 Regel 4) – in den Vektoren tritt das nicht auf (Spitze 3,06, D09 §9) |

### 6.4 Empfangskette

| Modul | Zweck | Ports / Formate | Bemerkung |
|---|---|---|---|
| `hnap_rx_ringbuf` | 256 Rohsamples, wahlfrei lesbar | Schreiben mit `ce_s`; Lesen `n[7:0]` → `s16.11` I/Q | inferiertes RAM |
| `hnap_rx_load` | Fenster laden: Mischer + Energie | Job `{n_end, len 64, mit/ohne NCO}`; Ausgang an FFT; `E = Σ\|x\|²` über die 64 geladenen Samples (`u38`) | 64 Samples × 4 Takte |
| `hnap_sync` | Zustandsautomat SEEKPLCP → S0a → S0b → S1 → RXSYMBOLS nach `ofdmframesync.c:580-874` | Metriken in divisionsfreier Form (D04 §4.3/4.6): `P = Σ_{i gerade} X[i+2]S0[i+2]·conj(X[i]S0[i])`, Detektion `\|P\|² > 501,76·E²`; `tau = arg(P)·32/2π` gerundet (halbe von Null weg, wie `roundf`); `timer`-Regeln inkl. Sonderfälle (S0a feuert 1 Sample nach Detektion; nach 16 S1-Fehlversuchen Reset **und** `timer = 32`, `:865-873`); CFO `t0 = Σ_{i<32} \|s0[i]\|²·conj(rc[i])·rc[i+32]` über die **ältesten** 64 Fenstersamples (`:766-771`), `nu = arg(t0)/32`; S1: `Q = Σ X[i+1]S1[i+1]·conj(X[i]S1[i])`, Akzeptanz `\|Q\| > 19,2·E0` und `\|arg Q\| < 0,1π` | S0/S1-Vorzeichen als 64×2-bit-ROM; Schwellen als Register (Vorgabe 0,35/0,30, `:375-376`). Bei `E = 0` (digitale Stille; Referenz: Division durch 0, D03 Risiken) gilt definiert „keine Detektion“. UE: nach Akzeptanz CFO-Filter `cfo = prev + 0,8·(nu − prev)` ab dem zweiten Sync (`H/phy/phy_ue.c:157-173`) als Festkomma auf 32-bit-Worten |
| `hnap_chest` | Kanalschätzung nach S1 | `G[k] = X[k]·S1[k]` (Vorzeichen), Skalierung zu `64/√40` in eine Konstante gezogen; 40× CORDIC (Betrag `u18`, Phase), Unwrap in Reihenfolge k=44..63,0..19; Glättung als Rang-5-Projektor: Analyse 5×40 und Synthese 40×5 mit konstanten `s18`-Koeffizienten (äquivalent zu `polyf_fit`/`polyf_val` 4. Ordnung mit x = fx/64, `ofdmframesync.c:1105-1187`; D04 §4.7); `R = (1/A)·exp(−jθ)` über `hnap_divu` + CORDIC; Ergebnis `R[k]`: Mantisse `s18` komplex + gemeinsamer Blockexponent `u5` | ca. 3500 Takte (Schätzung) > 1 Symbol → das erste Folgesymbol wartet im `hnap_rx_freqfifo`. NULL-Träger: `R = 0` (Referenz: inf/NaN, später genullt, `:1282-1283`). **Nicht bitgenau zur Float-Referenz** (cond ≈ 2e6), Kriterium §10.3 |
| `hnap_rx_freqfifo` | FFT-Ausgänge puffern (2 Symbole × 40 Bins) | `s24.11` komplex | entkoppelt FFT von Entzerrer |
| `hnap_eq_track` | `ofdmframesync_rxsymbol`/`_nopilot` (`ofdmframesync.c:1190-1366`) | `X·R` (4 Produkte, 2 DSP); Pilot-Symbol: 8× CORDIC für `arg(X·pilot)` und `\|X\|` in Reihenfolge k=46,51,56,61,2,7,12,17, Unwrap, Fit mit festen Gewichten `w0 = (980…1120)/8400`, `w1 = (−140…140)/8400` (D04 §4.9), `p1 = 0,3·neu + 0,7·alt`, Gain ungefiltert; Korrektur je Nicht-NULL-Träger `X·exp(−jθ)/g` mit `θ = p0 + p1·fx`, `g = g0 + g1·fx` (CORDIC-Rotation parallel zu `hnap_divu`); CFO-Regler `dθ += 0,1·wrap(p0 − φ')/(Δsym·64)` nur wenn `first_pilots_received` (Divisor 64, nicht 68 – wie Referenz); pilotlose Symbole mit gespeicherten Werten, ohne Extrapolation | Formate: `p0 s16`, `p1 s24` (8 Zusatz-Nachkommabit), `g u16.14`, Zellen-Ausgang `s16.13` (±4). Kontext (`R`, `θ`, `dθ`, `φ'`, `p1'`, `g'`, `g1'`, `num_symbols`, `last_pilot`, `first_pilots_received`) wird je Symbol aus `hnap_ctx_ram` geladen/gesichert (BS) |
| `hnap_ctx_ram` | 16 Empfängerkontexte (Index 0 = RA-Arbeitskontext, 2..15 Nutzer) | 16 × 64 Worte × 36 bit | Befehle „RA-Kontext an userid binden“, „löschen“ aus der PS. Soft-Reset zu Beginn jedes UL-Slots und ULCTRL-Symbols: nur Pilot-PN und `first_pilots_received` (`ofdmframesync.c:393-397`, `H/phy/phy_bs.c:601-604`). Der NCO eines Nutzers läuft – wie in der Referenz – nur über die für ihn verarbeiteten Samples weiter (unbelegte Symbole werden nicht verarbeitet, D02 §6) |
| `hnap_cellfifo` | 256 entzerrte Zellen | `s16.13` komplex + Marke „Slotende“ | UE: Demapper wartet, bis das DLCTRL dekodiert und die MCS bekannt ist |
| `hnap_demap_soft` | Softbits `u8` (0 = sicher 0, 255 = sicher 1) | QPSK: `soft = clip(trunc(127 − 185,6·Komp))`, erstes Softbit aus Im, zweites aus Re (`L/src/modem/src/modem_qpsk.c:77-108`); QAM: harte Entscheidung + 4 Nachbarn aus ROM, `dmin`-Start 8,0, `gamma = 1,2·M`, `soft = clip(trunc((dmin0 − dmin1)·gamma·16 + 127))` (`L/src/modem/src/modem_common.c:440-515`); Nachbar-ROM aus dem Referenz-Dump (`docs/data/01_phy_common/const_qam256.txt` inkl. der Eigenheit „Symbol 0 nie Nachbar“) | ca. 16 Takte je Zelle (5 Distanzen seriell, 2 DSP). Schreibt jedes Softbit direkt an Adresse `perm[p]` in den Softbuf (Deinterleaving ohne Zusatzzeit); Steuerkanäle ohne Permutation. **Alle** Zellen werden demoduliert (Referenz lässt die letzte aus, `H/phy/phy_common.c:184`); Vergleichsschalter `DBG.ref_last_erase` schreibt stattdessen 127 wie in den Vektoren (D09 §9) |
| `hnap_softbuf` | 2 × 4096×8 (Ping-Pong) + 128×8 Steuerbereich | | Job-Übergabe an Viterbi mit `{kind, userid, sf, slot, n_steps, punct, descramble, crc_type}` |
| `hnap_viterbi27` | Block-Viterbi K=7 | Arithmetik exakt nach `vit_model` (`fpga/scratch/04_verify/v3_liquid.c`; Quelle `F/viterbi27_sse2.c:142-154`, `F/viterbi27_neon.c:168-183`): 64 Pfadmetriken `u8` modulo 256, Start 63 bzw. 0 für Zustand 0, Zweigmetrik `(((bt0^s0)+(bt1^s1)+1)>>1)>>4` (0..15) und `15 − metric`, Entscheidung über vorzeichenbehafteten 8-bit-Vergleich, Chainback ab Zustand 0 über den ganzen Block (`L/src/fec/src/fec_conv.c:194-196`); Depunktierung mit 127 (`fec_conv_punctured.c:232-267`) | Parameter `P` = Butterflies je Takt (Vorgabe 8 → 4 Takte je Schritt, 16-bit-Entscheidungsworte); Survivor-RAM 9048×16 bit; MCS 5: 2262 Schritte ≈ 9048 + 4524 Takte ≈ 6,2 Symbole (Schätzung). Nicht unterbrechbar; Steuerkanal-Jobs haben in der Warteschlange Vorrang |
| `hnap_descr_crc` | Descrambler (nur DLCTRL/Sync-Info), CRC-Prüfung, DLCTRL-Parser, Datensatz-Bildung | Bytes VR; UE: vergleicht Nibbles mit `userid` und Broadcast (1), Byte = `slot[i] \| slot[i+1]<<4` (`H/phy/phy_common.h:42-48`, D05 §2.2); bei CRC-Fehler alle Zuweisungen 0 (`H/phy/phy_ue.c:203-210`) | schreibt Datensätze in `hnap_rxq` (§8.4) und setzt Statusregister/IRQ |
| `hnap_slotctl` | Rollenlogik RX: welches Symbol wird für wen verarbeitet, welche MCS, wann Job | BS: aus den beim TX gelatchten UL-Zuweisungen des passenden Subframes (ersetzt `ulslot_assignments[2]`/`ul_symbol_alloc[2]`, `H/phy/phy_bs.h:35-45`), UL-MCS aus der Nutzertabelle **zum Slotende** gelesen (wie `H/phy/phy_bs.c:323`); UE: aus DLCTRL-Parser, Broadcast immer MCS 0 (`H/phy/phy_ue.c:264`), Unicast `mcs_dl`-Register | Subframe-Nummer wird beim Slotende eingefroren (Race der Referenz, D03 Risiken) |

### 6.5 Debug/Verifikation

| Modul | Zweck |
|---|---|
| `hnap_dbg_iq` | Mitschnitt RX (nach `hnap_rate_rx`) und TX (vor `hnap_rate_tx`) sowie Einspeisung RX bei 256 kS/s über zwei `hnap_afifo`; digitaler Rückschluss TX→RX mit einstellbarer Verzögerung |
| `hnap_dbg_tap` | wählbarer Abgriff eines internen Stroms (FFT-Ausgang, Zellen, Softbits, Viterbi-Bytes) in den RX-Datensatz-FIFO, für den Vektorvergleich auf Hardware |

---

## 7. Ressourcen und Taktbudget (Schätzung, nicht synthetisiert)

### 7.1 Ressourcen gegen XC7Z020 (53 200 LUT, 106 400 FF, 220 DSP48E1, 140 BRAM36)

| Block | LUT | FF | DSP | BRAM36 |
|---|---|---|---|---|
| `hnap_rate_rx` + `hnap_rate_tx` | 1000 | 1200 | 10 | 0 |
| `hnap_timebase`, `hnap_slotctl`, `hnap_tx_ctl` | 900 | 800 | 0 | 0 |
| `hnap_rx_ringbuf`, `hnap_rx_load`, `hnap_nco` | 350 | 300 | 1 | 1 (Sinus-ROM + Ring) |
| `hnap_fft64` × 2 | 700 | 800 | 4 | 0 (verteiltes RAM) |
| `hnap_sync` (Metriken, FSM) | 600 | 600 | 3 | 0 |
| `hnap_cordic`, `hnap_divu` | 450 | 350 | 0 | 0 |
| `hnap_chest` | 400 | 350 | 1 | 0,5 |
| `hnap_eq_track`, `hnap_rx_freqfifo`, `hnap_cellfifo` | 800 | 700 | 4 | 0,5 |
| `hnap_ctx_ram` | 100 | 100 | 0 | 1 |
| `hnap_demap_soft` + Nachbar-/Konstellations-ROM | 700 | 500 | 2 | 0,5 |
| `hnap_ilv_rom` (193 kbit) | 50 | 30 | 0 | 6 |
| `hnap_softbuf` | 50 | 50 | 0 | 2 |
| `hnap_viterbi27` (P=8) | 1200 | 900 | 0 | 5 |
| `hnap_tx_coder`, `hnap_mapper`, `hnap_ofdm_tx`, ROMs | 700 | 600 | 0 | 1 |
| `hnap_descr_crc`, `hnap_crc_liquid`, `hnap_mseq` | 350 | 350 | 0 | 0 |
| `hnap_axil_regs`, CDC, TX-Byte-RAM, `hnap_rxq` | 1000 | 1300 | 0 | 2 |
| `hnap_dbg_iq`, `hnap_dbg_tap` | 300 | 300 | 0 | 2 |
| **Summe eigene Logik** | **≈ 9 650 (18 %)** | **≈ 9 230 (9 %)** | **25–30 (≤ 14 %)** | **≈ 21,5 (15 %)** |
| `axi_ad9361`, PS7-Umfeld | **OFFEN** – kein Auslastungsbericht im Baum (D06 §9) | | | |

Abnahme der Schätzung: Synthesebericht in Meilenstein M1 (Gerüst) und M5 (voller Kern); Schwelle für Umbau: > 60 % LUT.

### 7.2 Taktbudget je OFDM-Symbol (2176 Takte, Schätzung)

| Stufe (eigenes Rechenwerk) | Takte je Symbol | Bemerkung |
|---|---|---|
| Laden + Mischer | 256 | |
| RX-FFT | ≈ 520 | im UE-Suchbetrieb alle 64 bzw. 32 Samples (2048/1024 Takte): passt |
| Entzerrer + Pilot-Fit + Korrektur | ≈ 160 + 200 + 40×20 = 1160 | CORDIC und Dividierer parallel je Träger |
| Demapper | 40 × 16 = 640 | eigene Pipeline-Stufe |
| TX: Mapper 40×8 Bits + IFFT + CP | ≈ 320 + 520 + 68 | eigene FFT-Instanz |
| Viterbi MCS 5 | ≈ 13 600 = 6,2 Symbole | Slotperiode 15 Symbole; BS: 4 Slots + 2 ULCTRL ≈ 26 von 64 Symbolen Auslastung |
| Kanalschätzung (einmal je Sync/RA) | ≈ 3500 | Folgesymbol im Freq-FIFO |

Die Stufen sind per FIFO/Handshake entkoppelt; jede Testbench prüft per Assertion, dass kein FIFO überläuft und jede Stufe vor
dem nächsten Symbol fertig ist.

**Kritischster Pfad im UE:** DLCTRL (Symbole 0–1) muss dekodiert sein, bevor die Zellen von DL-Slot 0 (ab Symbol 4) demoduliert
werden. Liegt davor ein eigener MCS-5-Slot 3 (Ende Symbol 62), ist der Viterbi bis ca. Symbol 5,6 belegt; die Zellen von Slot 0
warten solange im `hnap_cellfifo` (≈ 70 Zellen, Tiefe 256). Das DLCTRL-Ergebnis erreicht die PS dann bei Symbol ≈ 6 statt ≈ 2,5;
das Zeitfenster der MAC bis zum Latch von UL-Slot 0 (§8.3) schrumpft von ≈ 28 auf ≈ 25 Symbole (6,6 ms). Mit `P = 16` halbiert
sich die Viterbi-Zeit (Mehrbedarf ≈ 500 LUT).

---

## 8. PS/PL-Naht: Register-Map und Stream-Formate

AXI4-Lite an `M_AXI_GP0`, Basis `0x43C0_0000`, 64 KiB; `axi_ad9361` bleibt bei `0x7902_0000` (DT erwartet das, D07 §9.2). Alle
Register 32 bit, Little-Endian. RO = nur lesen, W1C = Schreiben von 1 löscht.

### 8.1 Steuer- und Statusregister

| Offset | Name | Zugriff | Inhalt |
|---|---|---|---|
| 0x000 | `ID` | RO | 0x484E4150 („HNAP“) |
| 0x004 | `VERSION` | RO | {major[8], minor[8], build[16]} |
| 0x008 | `CTRL` | RW | [0] `phy_en`, [1] `role` (0 = BS, 1 = UE), [2] `tx_en`, [3] `phy_rst`, [4] `loopback`, [5] `iq_inject`, [8] `dl_blank_idle` (v2-Verhalten, Vorgabe 0), [9] `pn_reset_per_slot` (v2, Vorgabe 0), [10] `dl_pilot_shift` (1 = v1.0.0-Lage, Vorgabe 1) |
| 0x00C | `STATUS` | RO | [0] `sclk_alive`, [1] `synced` (UE), [2] `synced_once`, [3] `timebase_lost`, [4] `ptt`, [5] `rxq_empty`, [6] `rxq_overflow`, [15:8] `sync_state` |
| 0x010 | `IRQ_STATUS` | W1C | [0] Subframe-Takt (`SCHED_SYM`), [1] RX-Datensatz vorhanden, [2] DLCTRL dekodiert (UE), [3] RACH erkannt (BS), [4] Sync gewonnen, [5] Sync verloren/Re-Sync fehlgeschlagen, [6] TX verspätet, [7] RX-FIFO-Überlauf, [8] Sättigung TX, [9] Zeitbasis verloren |
| 0x014 | `IRQ_ENABLE` | RW | Maske |
| 0x018 | `TIME_TX` | RO | {frame[16], sf[3], sym[6], smp[7]} (Snapshot) |
| 0x01C | `TIME_RX` | RO | wie oben |
| 0x020 | `SCHED_SYM` | RW | TX-Symbol des Subframe-Interrupts (Vorgabe 40; Referenz 48, `H/runtime/basestation.c:198`) |
| 0x024 | `TX_LATCH` | RW | [7:0] `sf_lead` in Symbolen vor Subframe-Start (BS, Vorgabe 4), [15:8] `slot_lead` in Symbolen vor Slotbeginn (UE, Vorgabe 3) |
| 0x028 | `BS_RX_OFFS` | RW | s16 Samples, Zusatzversatz RX gegen TX−34 Symbole |
| 0x02C | `UE_TX_OFFS` | RW | s16 Samples |
| 0x030 | `UE_TA` | RW | u13 Samples (Timing-Advance) |
| 0x034 | `PTT_CFG` | RW | [11:0] `lead`, [23:12] `lag` (Samples), [24] Polarität, [25] Freigabe |
| 0x038 | `UE_ID` | RW | [3:0] `userid`, [4] `associated`, [10:8] `mcs_dl` |
| 0x03C | `UE_RACH` | RW | [3:0] `rachuserid`, [15:8] `rach_try_cnt`, [31] Auslösen (sendet im nächsten Subframe 0 den RA-Burst; selbstlöschend) |
| 0x040 | `SYNCINFO_TX` | RW | [7:0] `rxgain`, [15:8] `txgain` (Byte 0 = rxgain, Byte 1 = txgain, `H/phy/phy_bs.c:135-136`) |
| 0x044 | `SYNCINFO_RX` | RO | [7:0] `bs_rxgain`, [15:8] `bs_txgain`, [16] CRC ok, [31:24] Frame-Zähler |
| 0x048 | `SYNC_THR` | RW | [15:0] Detektionsschwelle² (u16.6, Vorgabe 501,76), [31:16] S1-Schwelle² (Vorgabe 368,64) |
| 0x04C | `RSSI_E` | RO | `E` des letzten Detektionsfensters (u32, Einheit (1/2048)²·Samples; PS rechnet `10·log10(E/64/2048²)`) |
| 0x050 | `CFO` | RO | s32 NCO-Wort des aktiven Kontexts (2^32 ≙ 2π je Sample) |
| 0x054 | `CFO_SET` | RW | s32, optionales Vorladen (Test) |
| 0x058 | `RATE_PHASE` | RO | Phase `dac_valid` gegen `adc_valid` (2 bit), gemessene `adc_valid`-Periode |
| 0x060 | `DLCTRL_TX0_LO` | RW | Parität 0: Bytes 0..3 (DL0\|DL1<<4, DL2\|DL3<<4, UL0\|UL1<<4, UL2\|UL3<<4) |
| 0x064 | `DLCTRL_TX0_HI` | RW | Parität 0: Byte 4 (ULCTRL0\|ULCTRL1<<4) |
| 0x068/0x06C | `DLCTRL_TX1_LO/HI` | RW | Parität 1 |
| 0x070 | `TX_DESC` | RW | Schreibzugriff setzt einen Deskriptor: [0] Parität, [3:1] Kanal (0..3 Slot, 4/5 ULCTRL 0/1), [6:4] `mcs`, [7] `valid` |
| 0x074 | `TX_COMMIT` | W | [0]/[1] Parität 0/1 fertig (BS: Deskriptoren + DLCTRL; UE: Deskriptoren) |
| 0x078 | `DLCTRL_RX` | RO | UE: [9:0] 2 bit je DL-Slot (0 nichts, 1 Unicast, 2 Broadcast – wie `mac_ue_set_assignments`), [13:10] UL-Slots, [15:14] ULCTRL, [16] CRC ok, [19:17] `sf` |
| 0x07C | `DLCTRL_RX_RAW` | RO | UE: Bytes 0..3 roh; 0x080: Byte 4 |
| 0x084 | `USER_TAB` | RW | BS: Schreibzugriff {[3:0] `userid`, [4] `valid`, [7:5] `ul_mcs`} |
| 0x088 | `CTX_CMD` | W | BS: [3:0] `userid`, [5:4] Befehl (1 = RA-Kontext binden, 2 = Kontext löschen, 3 = RA-Kontext verwerfen) |
| 0x090–0x0AC | `CNT_*` | RO | Zähler: CRC-Fehler Daten/Steuer, TX verspätet, Sync-Versuche, S1-Fehlversuche, TX-Sättigung, RXQ-Überlauf, Viterbi-Warteschlange max. |
| 0x0C0 | `RXQ_DATA` | RO | Lesen holt ein Wort aus dem RX-Datensatz-FIFO |
| 0x0C4 | `RXQ_STAT` | RO | [12:0] Füllstand in Worten, [31] leer |
| 0x0D0–0x0DC | `DBG_*` | RW | Abgriffwahl, IQ-FIFO Daten/Status, `ref_last_erase`, `NCO_EXTRA_STEP` |
| 0x1000–0x1FFF | `TX_MEM` | W | Byte-RAM: Adresse = {Parität[1], Slot[2], Byte[9]}; wortweise beschreibbar (4 Bytes, Byte 0 in Bits 7:0) |
| 0x2000–0x201F | `TX_ULCTRL` | W | UE: {Parität, ULCTRL-Slot} × 3 Bytes inkl. CRC8 |

### 8.2 ADI-IP-Register, die die PS selbst setzen bzw. prüfen muss

`dac_data_sel = 2` in `0x79024418`/`0x79024458`, RATE = 3 in `0x7902404C`, ADC-Kanalregister `0x251` (Vorzeichenerweiterung,
Format, wertneutrale IQ-Korrektur), DAC-Sync `0x79024044` Bit 0 (D07 §4.2/4.3, §9.4). Ohne diese Werte bleibt der Sender stumm
bzw. der RX liefert vorzeichenlose Werte (D08 §3). Die PL verwendet nur `adc_data_*[11:0]` und ist damit unabhängig von der
Vorzeichenerweiterung; eine veränderte IQ-Korrektur/DC-Filterung würde die Abtastwerte ändern (D07 Risiken) und wird von der
Start-Software verifiziert.

### 8.3 Sendepfad PS → PL (Protokoll)

- **BS**, je Subframe N: die MAC schreibt nach dem Interrupt `SCHED_SYM` in Subframe N−1 in die Parität `N%2` (wie
  `txdata_f[2]`, `H/phy/phy_common.h:65-69`): Kanalbytes der Slots nach `TX_MEM`, Deskriptoren nach `TX_DESC`, die 10 Nibbles
  nach `DLCTRL_TXn`, dann `TX_COMMIT`. Die PL übernimmt zum Latch-Punkt (`sf_lead` Symbole vor Symbol 0 von N) Deskriptoren und
  DLCTRL in interne Register und löscht `valid`/Commit. Fehlt das Commit: DLCTRL mit lauter Nullen (keine Zuweisung), Zähler
  `CNT_TX_LATE`, IRQ 6 (die Referenz sendet in diesem Fall kein DLCTRL und hat keine Rückmeldung, D05 §2.6). Die gelatchten
  UL-/ULCTRL-Nibbles steuern zugleich den eigenen Empfang des Subframes N (§6.4 `hnap_slotctl`).
- **UE**: Deskriptor und Bytes je UL-Slot/ULCTRL; Latch `slot_lead` Symbole vor dem jeweiligen Slotbeginn (TX-Zeit). Die PL
  sendet nur, wenn (a) Deskriptor gültig **und** (b) das zuletzt dekodierte DLCTRL des passenden Subframes den Slot diesem
  `userid` zuweist – eine veraltete MAC-Schreibung kann so keinen fremden Slot stören (Verschärfung gegenüber der Referenz).
- Byteformat: exakt der Inhalt von `LogicalChannel.data` inkl. CRC (`H/mac/mac_channels.h:33-38`), Länge folgt aus der MCS:
  62/93/125/187/188/282/251 Bytes (`H/phy/phy_common.c:120-125`, D01 §6); ULCTRL 3 Bytes.

### 8.4 Empfangspfad PL → PS: Datensatzformat im `RXQ` (32-bit-Worte)

```
Wort 0  [31:28] Magic 0xA   [27:24] kind   [23:20] userid   [19:17] mcs   [16] crc_ok
        [15:13] sf          [12:11] slot   [10]  broadcast  [9:0] len (Bytes)
Wort 1  [31:16] frame       [15:0]  rssi_e (E >> 16, gesättigt)          – Messwerte zum Kanal
Wort 2  [31:0]  cfo (s32 NCO-Wort des Kontexts nach dem Slot)
Wort 3  [31:16] timing (s16 Samples; kind=RACH: rach_timing = offset + 68·(rx_symbol−53), H/phy/phy_bs.c:581)
        [15:0]  evm (u16, mittlerer quadratischer Pilot-Restfehler, Format u0.16)
Wort 4… ceil(len/4) Nutzworte, Byte 0 des Kanals in Bits [7:0] von Wort 4
```

`kind`: 1 UL-Daten, 2 ULCTRL, 3 RACH/Assoc-Request (BS); 4 DL-Unicast, 5 DL-Broadcast, 6 Sync-Info, 7 DLCTRL (UE);
8 Sync-Ereignis (ohne Nutzworte, `timing` = `rx_offset`-Äquivalent), 15 Debug-Abgriff. Die Bytes werden **immer** geliefert,
auch bei CRC-Fehler (die MAC prüft wie bisher selbst, `H/mac/mac_channels.c`). Negative `rach_timing` werden wie in der Referenz
verworfen (`H/phy/phy_bs.c:407-412`), aber gezählt. Datenmenge: höchstens 4 × (4 + 71) Worte je 17 ms; FIFO-Tiefe 4096 Worte.

### 8.5 Interrupts

Eine Leitung `IRQ_F2P[0]`, PS7 mit `PCW_IRQ_F2P_MODE = DIRECT` (openwifi hat REVERSE – dort landete eine einzelne Leitung auf
Bit 15, D07 §6). GIC-Nummer im DT: 29 + 0 (SPI 29) – am Board zu bestätigen (**OFFEN**, D07 O13).

---

## 9. Linux-/Userspace-Anbindung

### 9.1 Kernel/Boot

- Basis: vorhandenes LibreSDR-Abbild (FSBL mit vollständigem PS7-Parametersatz: 50-MHz-Quarz, DDR, Bankspannungen; D07 §6),
  Bitstrom per FPGA-Manager, danach `ad9361`/`cf_axi_adc` neu binden (D07 §7.3). Das „Zweifach-Laden“ aus tetra-v2 ist als
  bekannte, ungeklärte Notlösung einzuplanen (**OFFEN**, D07 O11).
- DT: openwifi-Knoten entfernen, ein `generic-uio`-Knoten `hnap_phy@43c00000` (64 KiB, Interrupt SPI 29). Ob `generic-uio` ohne
  Bootargument bindet: **OFFEN** (D07 O4). Stufe A (Meilenstein M1) kommt ohne DT-Änderung über `/dev/mem` aus.
- Kein DMA, kein eigener Kerneltreiber: der Durchsatz der Naht liegt unter 100 kB/s (§8.4).

### 9.2 Andocken des bestehenden HNAP-C-MAC

Der HNAP-Baum bleibt unverändert; unter `fpga/sw/` entsteht ein Überlagerungs-Build, der `H/mac/*` unverändert übersetzt und
`H/phy/phy_bs.c`, `H/phy/phy_ue.c`, `H/platform/pluto.c` (Streaming-Teil) und die Runtime-Threads ersetzt:

| Neu | ersetzt | Inhalt |
|---|---|---|
| `phy_pl_bs.c` | `phy_bs.c` | gleiche Signaturen: `phy_map_dlslot` (Bytes → `TX_MEM`, Deskriptor), `phy_assign_dlctrl_dd/ud/uc` (Nibbles sammeln), `phy_map_dlctrl` (`DLCTRL_TXn` schreiben + `TX_COMMIT`) (`H/phy/phy_bs.h:78-82`); `get_tbs_size` bleibt aus `phy_common.c` |
| `phy_pl_ue.c` | `phy_ue.c` | `phy_map_ulslot`, `phy_map_ulctrl`, `phy_ue_set_mcs_dl`, `phy_ue_reset_symbol_allocation` (`H/phy/phy_ue.h:100-105`); `phy->userid`, `rach_try_cnt` als Registerzugriffe |
| `pl_event_loop.c` | RX/TX/Slot-Threads in `H/runtime/basestation.c:361-401`, `client.c` | blockierendes `read()` auf `/dev/uioN`; je IRQ: `RXQ` leeren und verteilen an `mac_bs_rx_channel`, `mac_bs_add_new_ue`, `mac_ue_set_assignments`, `mac_ue_rx_channel` (D05 §2.3/2.5); bei Subframe-Takt den Scheduler aufrufen (`mac_bs_run_scheduler`, `mac_ue_run_scheduler`) |
| `pl_radio.c` | `pluto.c` Steuerteil | LO/Gain/FIR/Rate über libiio oder sysfs des `ad9361-phy`, ADI-IP-Register (§8.2), AGC-Regel aus `RSSI_E`, LO-Nachstimmung aus `CFO` |

Notwendige kleine Anpassungen an der MAC-Schnittstelle (als Patch im Überlagerungs-Build, nicht im HNAP-Baum):
`mac_bs_add_new_ue(…, ofdmframesync fs, …)` (`H/mac/mac_bs.h:102`) bekommt statt des Objekts ein Kontext-Handle; beim Binden
schreibt die Schicht `CTX_CMD`. Die Referenz behält bei wiederholter Assoziation den alten Synchronizer (D02 §6) – hier
entscheidet die Schicht bewusst „neu binden“. `mac_bs_get_receiver` (`:101`) entfällt. `USER_TAB` wird bei jedem Wechsel von
`ul_mcs` geschrieben. `phy->common->tx_subframe/tx_symbol` (von der MAC gelesen, `H/mac/mac_bs.c:517-523`) werden aus `TIME_TX`
gespiegelt; der Scheduler läuft mit `tx_symbol != 0`, plant also `next_sfn = tx_subframe + 1` wie auf der Pluto-Hardware.

Echtzeit: ein Thread mit SCHED_FIFO; Fristen BS ≈ (64 − `SCHED_SYM` − `sf_lead`) Symbole = 20 Symbole = 5,3 ms mit den Vorgaben,
UE ≈ 25–28 Symbole (§7.2). Ein PREEMPT-RT-Kernel wie beim Pluto (D10 §8) ist voraussichtlich nicht nötig; Nachweis über
`CNT_TX_LATE` im Dauerlauf (Abnahme M7).

---

## 10. Verifikationsstrategie

### 10.1 Grundsatz: drei Vergleichsebenen

| Ebene | Vergleich | Kriterium |
|---|---|---|
| A | HDL ↔ **C-Referenz-Vektoren** (`REF/vectors/`, 238 Dateien, D09 §8) für alles Ganzzahlige | **bitgenau** |
| B | HDL ↔ **Festkomma-Golden-Model** (`fpga/model/hnap_fxp.py` bzw. C, neu; rechnet mit denselben Wortbreiten/Rundungen wie die HDL) für alle Float-Blöcke | **bitgenau** |
| C | Festkomma-Model ↔ Float-Referenz (liquid, Build „portable“, `REF/prefix`) | Toleranzen (§10.3) und identische Entscheidungen/Bytes |

Ebene C ist nötig, weil die Float-Referenz schon zwischen zwei eigenen Builds abweicht (I16 ±1 LSB in 62 von 278 528 Werten,
entzerrte Symbole bis 1,5e-2, Softbits bis 22 LSB; dekodierte Bytes identisch – D09 §9). Das Python-Sendemodell
`REF/harness/check_vectors.py` ist bereits unabhängig von liquid gegen alle Vektoren bestätigt (D09 §9) und wird die Basis des
TX-Teils des Golden-Models.

### 10.2 Blocktests (iverilog, selbstprüfend, Exit-Code ≠ 0 bei Abweichung; zusätzlich Verilator-Lint `-Wall`)

| Block | Stimulus → Soll | Ebene |
|---|---|---|
| `hnap_crc_liquid` | Prüfwerte 0x23/0xB4D3/0x24 + Zufallsnachrichten 0..299 Byte aus liquid | A |
| `hnap_mseq` | `tables/pilot_pn.txt`, S0/S1-Frequenzwerte `S0_freq.txt`/`S1_freq.txt` | A |
| `hnap_tx_coder` | Stufen s0→s1→s2 aller Sätze `dl_mcs0..6`, `dl_mix`, `ul_mix`, `ul_rach`; Golden-Vektor DLCTRL `32 10 04 05 76 ca → 86 7a 8f c0 c2 a0 → df 16 00 57 71 0a 81 97 e8 ea 20 1e c0 00` (D01 §7) | A |
| `hnap_ilv_rom` | `tables/intlv_perm_mcs0..6.txt`; Stufe s2→s3 | A |
| `hnap_mapper` + `hnap_cellmap` | s3→s4 (Symbolindizes), s5 (64 Bins), s6 (IFFT-Eingang inkl. Piloten) – s6 nach Rückrechnung der ROM-Skala exakt | A |
| `hnap_ofdm_tx` | s6→s7: I16 gegen Festkomma-Model exakt (B); gegen Referenz `\|Δ\| ≤ 1 LSB`, I12 (`I16>>4`) höchstens in 0,1 % der Werte verschieden (C) | B, C |
| `hnap_viterbi27` | (i) `b3_bs_fecin_soft → b4_bs_dec_bytes` aus `loop_mcs0/6`; (ii) neue Vektoren: je Rate ≥ 2000 Blöcke mit stark gestörten Zufalls-Softbits aus `fec_decode_soft` (Harness-Erweiterung, wie in D01 §8 bereits für das Modell gemacht) | A (bytegleich) |
| Deinterleaver/`hnap_softbuf` | `b2_bs_llr → b3_bs_fecin_soft` | A |
| `hnap_demap_soft` | Zellen → Softbits gegen liquid (`modem_demodulate_soft`), 400 000 Punkte je Modulation (Vorgehen wie D04 §5): QPSK exakt, QAM `\|Δ\| ≤ 1 LSB` (C); gegen Festkomma-Model exakt (B) | B, C |
| `hnap_nco` | Phase/Index bitgenau zu `nco.c` bei gleichem 32-bit-Frequenzwort; Mischerausgang ±1 LSB | A/C |
| `hnap_fft64` | Zufallsvektoren gegen Model (B), gegen naive DFT relativ ≤ 2^-14 (C) | B, C |
| `hnap_sync` | Sample-Ströme (Referenz-TX s7 mit Verzögerung, CFO, Pegel, AWGN; 330 Vorlauflängen wie D04 §4.8) → Sample-Indizes `t0`, S1-Akzeptanz `s`, `rx_offset` **identisch** zur Referenz (C); `nu_hat` innerhalb 1e-4 rad/Sample; gegen Model exakt (B) | B, C |
| `hnap_chest`, `hnap_eq_track` | gegen Model exakt (B); gegen Referenz: `R` relativ ≤ 1e-3, entzerrte Zellen EVM ≤ −50 dB rauschfrei (C) – benötigt neue Dumps der Zwischenwerte aus `ofdmframesync` (heute nicht gedumpt, D09 §11; Harness-Erweiterung per Struct-Spiegel) | B, C |

### 10.3 Bekannte Nichtdeterminismen der Referenz und ihr Umgang

| Stelle | Umgang |
|---|---|
| letzte `bps` Softbits je Slot uninitialisiert (`H/phy/phy_common.c:184`) | Vektoren enthalten dort 127 (D09 §9); HDL-Schalter `ref_last_erase` für den Vergleich, Normalbetrieb demoduliert alles |
| `rand()`-Füllbytes (`H/mac/mac_channels.c:112-114`) | Kanalbytes werden aus den Vektoren (s1) eingespielt, nie nachgebildet |
| `nco_crcf_constrain` (float, UB) | NCO-Wort wird als Stimulus aus der Referenz übernommen, wo Blocktests den NCO-Zustand brauchen; im Systemtest Toleranz ±256 LSB je Korrektur (D04 §4.12) |
| pufferabhängiger NCO-Zusatzschritt | Parameter `NCO_EXTRA_STEP` |
| x86-Referenz ≠ ARM-Ziel (`-ffast-math`, NEON; D09 §10) | Aussagen gelten für die x86-Referenz „portable“; NEON-Viterbi-Gleichheit ist nur am Quelltext begründet (**OFFEN**) |

### 10.4 Systemtests in Simulation (Verilator, C++-Testbench)

1. **HDL-TX → C-RX:** HDL-BS erzeugt 16 Subframes (Stimulus = Kanalbytes/Zuweisungen aus `dl_mix`), Samples als I12-Datei;
   der C-Empfänger (`phy_ue` im Harness, Modus „dl“-Loopback mit Datei-Eingang – **Harness-Erweiterung nötig**) dekodiert alle
   Slots CRC-richtig. Analog HDL-UE-TX → C-BS-RX.
2. **C-TX → HDL-RX:** Referenz-Samples (`b0_bs_rxin_i12.txt` aus `loop_mcs0/6`; DL-Sätze s7) in die HDL; dekodierte Bytes
   identisch zu `b4_bs_dec_bytes` bzw. s1.
3. **HDL-BS ↔ HDL-UE:** zwei Instanzen desselben Kerns (Rolle 0/1) mit Kanalmodell (Verzögerung in Samples inkl. Bruchteilen,
   CFO, Pegel, AWGN, optional der 18-Tap-Kanal aus `H/platform/platform_simulation.c:129-168`); Ablauf Sync → RA →
   Assoziation → Daten beider Richtungen, zunächst mit skriptgesteuerten Zuweisungen, dann mit dem echten C-MAC über eine
   Register-Brücke (Verilator-Modell als „Gerät“ hinter denselben Zugriffsfunktionen wie `phy_pl_*.c`).
4. **Regressionsmaß:** BER/PER-Kurven HDL gegen `test_mac` (nur UL, SNR 25..39 dB, D09 §5); Erwartung: HDL ≥ Referenz, bei
   MCS 5 besser (Referenz hat dort den Softbit-Fehlerboden, D09 §5).

### 10.5 Hardwaretests

IQ-Einspeisung/-Mitschnitt (`hnap_dbg_iq`) fährt dieselben Vektoren auf dem Gerät; digitaler Rückschluss; Kabel-Loopback
BS-LibreSDR ↔ UE-LibreSDR; optional Gegenstelle Original-Pluto mit HNAP v1.0.0 (Verfügbarkeit **OFFEN**, D10 §12).

---

## 11. Umgang mit Referenz-Eigenheiten (Entscheidungstabelle)

| Nr. | Eigenheit (Beleg) | Entscheidung | on-air-wirksam? |
|---|---|---|---|
| 1 | Nicht-Standard-CRC mit 32-bit-Register (`L/src/fec/src/crc.c:251-293`) | **nachbilden** (in PL nur Prüfung) | ja |
| 2 | DLCTRL-Nibble-Lage `slot[i] \| slot[i+1]<<4` (`H/phy/phy_common.h:42-48`) | **nachbilden**; ARM-Original nicht gemessen (**OFFEN**, nur Mischbetrieb) | ja |
| 3 | DL-Datenbereich ein Symbol neben dem Pilotraster, 504 von 512 Zellen (`H/phy/phy_common.c:219` gegen `H/phy/phy_bs.c:212`) | **nachbilden**, Schalter `dl_pilot_shift` für v2 | ja |
| 4 | DL-Pilot-PN frei laufend, Reset nur bei S0a; UL-Reset je Pilot-Symbol; Piloten auch in leeren DL-Slots | **nachbilden**, Schalter für v2 | ja |
| 5 | TX-Skalierung 8196, Abschneiden zur Null (`H/platform/pluto.c:219-220`) | **nachbilden**; Überlauf → Sättigung (Abweichung nur jenseits \|x\| ≈ 3,998) | ja (Pegel) |
| 6 | Viterbi-Arithmetik SSE2/NEON | **nachbilden** | nein (nur Vergleich) |
| 7 | QAM256-Nachbartabelle ohne Symbol 0 (`modem_common.c`, D01 §8) | **nachbilden** (ROM aus Dump), damit Softbits vergleichbar bleiben; Leistungseinfluss klein (4197 von 4,8 Mio. Softbits, D01) | nein |
| 8 | UE löscht `txdata_f` nie, Altdaten bei MCS 1/3/5; RA-Symbol 54 wiederholt Pufferinhalt (`H/phy/phy_ue.c:519-533`, D03 §10) | **korrigieren** (Nullen); Vergleich der UE-Samples maskiert diese Zellen/Symbole | ja, aber nur Störenergie |
| 9 | letzte Zelle je Slot nicht demoduliert (`H/phy/phy_common.c:184`) | **korrigieren**, Vergleichsschalter | nein |
| 10 | PTT-Lücke vor ULCTRL (`H/phy/phy_ue.c:635-636,711-712`) | **korrigieren** (Bursts verschmelzen) | ja (positiv) |
| 11 | RA mit Verzögerung k·68 Samples geht verloren (`rach_timing % 68 == 0`, D02 §6) | **korrigieren**: Fall wird als gültige Messung gemeldet; **OFFEN**, ob die MAC damit richtig umgeht (TA nur 8 bit im `associate_response`) |  nein |
| 12 | `nco_constrain`-Float-Raster, UB | **nicht nachbilden** | nein |
| 13 | CFO-Regler teilt durch 64 statt 68; keine Phasenextrapolation in pilotlosen Symbolen | **nachbilden** (Vergleichbarkeit), spätere Verbesserung als Option | nein |
| 14 | Kein Timing-Backoff (`backoff = 0`, `ofdmframesync.c:237`) | **nachbilden**; Register `RX_BACKOFF` (0..3 Samples, Vorgabe 0) als vorbereitete Option, Wirkung auf `R` (lineare Phase) dann im Model mitzuführen | nein |
| 15 | Division durch 0 bei digitaler Stille | definiertes Verhalten: keine Detektion, `RSSI_E = 0` | nein |
| 16 | BS-Kontext bei Doppel-Assoziation | Entscheidung in der PS-Schicht (neu binden) | nein |

---

## 12. BS- und UE-Rolle

**Ein Bitstrom, ein Kern**, Rolle über `CTRL.role` (nur bei `phy_en = 0` umschaltbar). Gemeinsam: Ratenwandler, Ringpuffer, NCO,
beide FFTs, Sync-FSM (UE: DL-Sync je Frame; BS: RA-Detektion im Fenster ab `rx_symbol` 48 in Subframe 0 mit Kontext 0),
Kanalschätzung, Entzerrer, Demapper, Viterbi, Coder, Mapper. Rollenspezifisch sind nur:

| | BS | UE |
|---|---|---|
| Zeitbasis | TX frei laufend, RX = TX − 34 Symbole − Offset | RX durch Sync gesetzt, TX = RX − 34 Symbole + Offset − TA |
| TX | DLCTRL, 4 DL-Slots, Sync-Block, Dauerpiloten | UL-Slots, ULCTRL, RA-Burst, PTT |
| RX | Kontextwechsel je Symbol (`hnap_ctx_ram`), UL-MCS aus Nutzertabelle, RA-Fenster | ein Kontext, Re-Sync je Frame (Reset bei Subframe 0/Symbol 48), DLCTRL-Parser, Sync-Info |
| Mehraufwand | Kontext-RAM (1 BRAM), RA-Logik | CFO-Filter, PTT |

Der rollenspezifische Anteil liegt geschätzt unter 10 % der Logik; zwei Bitströme lohnen nicht und würden die Verifikation
verdoppeln. Der Rückschluss-Test „BS-HDL ↔ UE-HDL“ nutzt genau diese Eigenschaft.

---

## 13. Phasenplan

| Phase | Inhalt | Meilenstein / Abnahmekriterium |
|---|---|---|
| **P0 Plattform** | Minimal-BD (PS7 + `axi_ad9361` + `hnap_top`-Gerüst) nach D07 §9, XDC neu, Registerbank, `SCLK_ALIVE`, Messregister | **M0:** Bitstrom lädt; `l_clk` = 8,192 MHz gemessen, `adc_valid`/`dac_valid`-Periode 4, `dig_tune` bestanden (klärt D07 O1, O5); Gehäuse CLG400 am Gerät bestätigt; Synthesebericht |
| **P1 Golden-Model + Vektoren** | Festkomma-Model TX+RX; Harness-Erweiterungen (Viterbi-Stressvektoren, `ofdmframesync`-Zwischenwerte, Datei-Eingang für C-RX, Kanal-Sätze mit CFO/Verzögerung/AWGN) | **M1:** Model-TX = alle 238 Vektordateien bitgenau (s0–s6), s7 ±1 LSB; Model-RX dekodiert `loop_*`/`dl_*` bytegleich; Toleranzen §10.2 erfüllt und protokolliert |
| **P2 TX-Kette HDL** | `hnap_crc_liquid`, `hnap_mseq`, `hnap_tx_coder`, `hnap_ilv_rom`, `hnap_mapper`, `hnap_cellmap`, `hnap_fft64`, `hnap_ofdm_tx`, `hnap_timebase` (BS), `hnap_tx_ctl` | **M2:** Blocktests Ebene A/B grün; HDL-BS-TX über 16 Subframes `dl_mix`: s6 bitgenau, I16 = Model; C-UE dekodiert die HDL-Samples 59/59 Slots CRC-richtig (wie D09 §9) |
| **P3 RX-Backend HDL** | `hnap_demap_soft`, `hnap_softbuf`, `hnap_viterbi27`, `hnap_descr_crc` | **M3:** `b1_bs_rxfreq` → Bytes = `b4_bs_dec_bytes` für `loop_mcs0/6`; Viterbi bytegleich über ≥ 2000 gestörte Blöcke je Rate; Softbits ±1 LSB; Durchsatzassertions (Viterbi ≤ 7 Symbole je Slot) |
| **P4 RX-Frontend HDL (UE)** | `hnap_rx_ringbuf`, `hnap_nco`, `hnap_rx_load`, `hnap_sync`, `hnap_cordic`, `hnap_divu`, `hnap_chest`, `hnap_eq_track`, UE-Zeitbasis, Re-Sync, DLCTRL-Pfad | **M4:** Sync-Indizes identisch zur Referenz in ≥ 990 Läufen (Vorlauf × CFO × Pegel); C-BS-TX (s7, I12) → HDL-UE: alle Slots aller MCS bytegleich; mit CFO ±0,04 rad/Sample und SNR 30 dB PER nicht schlechter als die C-Referenz |
| **P5 UE-TX, BS-RX, RA** | UE-Sender, TA, PTT, `hnap_ctx_ram`, RA-Detektion, `hnap_slotctl` BS | **M5:** Simulation HDL-BS ↔ HDL-UE mit Kanalmodell: Sync, RA mit `rach_timing` = eingestellte Verzögerung (0..140 Samples, exakt wie D02 §6), Daten beider Richtungen für MCS 0..6 ohne CRC-Fehler bei 35 dB; C-UE-TX (`ul_mix`, `ul_rach`) → HDL-BS bytegleich; voller Synthesebericht ≤ 30 % LUT |
| **P6 PS-Software** | `phy_pl_*.c`, Ereignisschleife, Funksteuerung, DT/UIO; Verilator-Kosimulation mit echtem MAC | **M6:** Kosimulation: Assoziation + Ping über TAP zwischen zwei Prozessen; auf Hardware digitaler Rückschluss mit eingespielten Vektoren = Simulationsergebnis |
| **P7 Hardware-Integration** | Ratenwandler-Abgleich, Latenzmessung → `BS_RX_OFFS`/`UE_TX_OFFS`, PTT-Stift, AGC, LO-Nachstimmung | **M7:** zwei LibreSDR über Kabel/Dämpfung: Assoziation, 1 h Dauerlauf MCS 0..4 ohne CRC-Fehler bei gutem SNR, `CNT_TX_LATE = 0`; Durchsatz ≥ Labormesswerte des Originals für MCS 0 (86 kbit/s UDP, D10 §9) |
| **P8 optional** | Mischbetrieb mit Original-Pluto (v1.0.0), v2-Schalter, Leistungsverbesserungen (Backoff, Phasenextrapolation) | **M8:** Assoziation und Daten LibreSDR-UE ↔ Pluto-BS und umgekehrt |

Reihenfolgebegründung: TX zuerst, weil vollständig bitgenau prüfbar und Stimulusquelle für alle RX-Tests; RX-Backend vor
Frontend, weil es gegen vorhandene Vektoren (`loop_*`) exakt prüfbar ist; das toleranzbehaftete Frontend zuletzt, wenn alles
dahinter feststeht.

---

## 14. Risiken

| Nr. | Risiko | Wirkung | Gegenmaßnahme |
|---|---|---|---|
| R1 | Falscher Referenzstand (v1.0.0 gegen `develop`, D10 §7) | on-air-inkompatibel | Schalter `dl_pilot_shift`, `pn_reset_per_slot`, `dl_blank_idle` vorbereitet; MAC-Unterschiede (ARQ) liegen in der PS |
| R2 | `l_clk` = 8,192 MHz am Board nicht gemessen; `dig_tune` bei dieser Rate ungeprüft (D07 O1) | P0 scheitert | Stufe 0 zuerst; Ausweichraten R = 16/32 (Taktkette **OFFEN**) |
| R3 | 32 Takte je Abtastwert zu knapp (Entzerrer ≈ 1160 von 2176, Viterbi belegt DLCTRL-Pfad) | Latenz, FIFO-Überlauf | Budget-Assertions in jeder Testbench; `P` des Viterbi parametrierbar; R = 16 verdoppelt das Budget ohne Architekturänderung |
| R4 | Festkomma-Sync/Kanalschätzung weicht nahe Schwellen von der Float-Referenz ab (Detektionsindex, ±1 Sample bei `tau`) | Systemvergleich uneindeutig | zweistufige Verifikation (B exakt, C statistisch); Schwellennähe-Fälle gesondert auswerten; Abnahme über dekodierte Bytes |
| R5 | Glättungsprojektor schlecht konditioniert (cond ≈ 2e6, D04 §4.7) | Festkommafehler in `R` | Projektor `H = X(XᵀX)⁻¹Xᵀ` offline in Langzahlarithmetik berechnen (max\|H\| = 0,47, gut skalierbar), nicht die Normalgleichung in der PL lösen |
| R6 | Retrospektive Verarbeitung/NCO-am-Lader ist eine Umformung der Referenz; Äquivalenz nur hergeleitet | subtile Phasenfehler | früher Nachweis im Golden-Model gegen die Referenz (M1), bevor HDL entsteht |
| R7 | Latenzen der LibreSDR-Kette unbekannt (`BS_RX_OFFS`, `UE_TX_OFFS`; D07 O2) | UL trifft Fenster nicht | Register in Samples, Messung in P7 über RA-Timing (`rach_timing`) im Kabelaufbau |
| R8 | DC-Träger trägt Daten; AD9361-LO-Leck/DC-Korrektur (D10 §12) | BER auf Bin 0 | Messung in P7; Treiber-Tracking-Einstellungen dokumentieren; **OFFEN** |
| R9 | Ratenwandler-Filter ≠ Pluto-Original (Pegel, Maske, Gruppenlaufzeit; D07 O8) | AGC-Arbeitspunkt, Nachbarkanal | DC-Gewinn 1,0 definiert; Pegelvergleich gegen Pluto-Mitschnitt, falls verfügbar |
| R10 | CFO-Fangbereich nur ±0,04 rad/Sample ≈ ±1,6 kHz (D04 §4, gemessen rauschfrei) | kein Sync bei > 3,7 ppm Summenfehler | PS-LO-Nachstimmung wie Original; Referenzoszillator des LibreSDR **OFFEN** (D10 §12) |
| R11 | PS-Fristen (BS 5,3 ms, UE ≥ 6,6 ms) unter Standard-Linux | verspätete Slots | Rückmeldung `CNT_TX_LATE`/IRQ (fehlt in der Referenz); SCHED_FIFO; notfalls RT-Kernel |
| R12 | NEON- gegen SSE2-Viterbi und ARM-Float nur am Quelltext begründet (D01, D04 §8) | Mischbetrieb verhält sich in Grenzfällen anders | betrifft nur Vergleichbarkeit, nicht die Funktion |
| R13 | Lizenz: Tabellen (Interleaver-Permutation, Nachbartabellen, S0/S1) stammen inhaltlich aus liquid (MIT) bzw. Arithmetik aus libfec (LGPL 2.1); rechtliche Einordnung nicht erfolgt (D01 §13, D04 §9) | Lizenzwahl des HDL-Teils | ROM-Inhalte durch eigene Generatorskripte aus den dokumentierten Algorithmen erzeugen und nur gegen Dumps prüfen; Ausnahme QAM256-Nachbartabelle (Fehlerbild der Referenz) – **OFFEN** |
| R14 | Plattform: IRQ-Modus, fehlender PTT-Stift, Zweifach-Laden des Bitstroms, Kernel-/Treiberstand des Boards (D07 O3, O6, O11, O13) | Inbetriebnahme verzögert | alles in P0/P7 als eigene Prüfschritte |
| R15 | Gehäuseangabe CLG484 der Aufgabenstellung gegen CLG400 in allen Quellen (D07 §1, D08 §5) | falsches Projekt-Part | am Gerät bestätigen (IDCODE/Aufdruck), Build mit `xc7z020clg400-1` |
| R16 | Protokollschwächen werden geerbt: kein UL-Resync, keine UL-AGC, TA nur einmal (D10 §9, D05 §2.3) | Verbindungsabbruch bei Drift | nicht Gegenstand der PHY-Portierung; Messwerte (`cfo`, `timing`, `evm` je Datensatz) schaffen die Grundlage für spätere MAC-Erweiterungen |

---

## 15. Offene Punkte dieses Entwurfs (gesammelt)

1. Gehäuse CLG400/CLG484 am Gerät (R15).
2. `l_clk` 8,192 MHz, `dig_tune`, `dac_valid`-Sync durch den Board-Treiber (D07 O1, O5/O15).
3. Koeffizienten, Gewinn und Gruppenlaufzeit des eigenen ×8/÷8-Filters; Pegelbezug zum Pluto-FIR (D07 O8).
4. Werte für `BS_RX_OFFS`, `UE_TX_OFFS`, `PTT_CFG`; PTT-Stift (D07 O6).
5. Zwischenwert-Dumps aus `ofdmframesync` und Datei-Eingang für den C-Empfänger existieren noch nicht (D09 §11) – Voraussetzung
   für M1/M4.
6. Alle Ressourcen- und Taktzahlen in §7 sind Schätzungen ohne Syntheselauf.
7. Äquivalenz der retrospektiven Verarbeitung (§5.3) ist hergeleitet, nicht gemessen.
8. Umgang der MAC mit korrigiertem RA-Fall k·68 Samples (§11 Nr. 11).
9. Nibble-Lage des DLCTRL und Viterbi-Gleichheit auf dem ARM-Original (nur Mischbetrieb).
10. Lizenz des HDL-Teils und der übernommenen Tabellen (R13).
11. Unterstützung anderer Träger-Allokationen als der Default-Allokation (E2).
