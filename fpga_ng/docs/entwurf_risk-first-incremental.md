# Entwurf „risk-first-incremental“ – HNAP-PHY in der PL des LibreSDR

Blickwinkel: **Risiko und Inbetriebnahme zuerst.** Die Architektur ist so geschnitten, dass nach jeder Phase etwas auf echter
Hardware läuft, dass die Luftschnittstelle zu HNAP-Pluto-Stationen (Stand v1.0.0 = lokaler `master` 8c70b68) unverändert bleibt und
dass jeder PHY-Block einzeln von der ARM-Software in die PL wandert – mit per Register schaltbarem Software-Rückfall.

Stand: 2026-11-23. Grundlage: Spec-Dokumente `01_phy_common.md` … `10_hnap_manual.md` im selben Verzeichnis (im Text `D01` … `D10`)
und Nachschlagen im Quelltext.

**Kürzel:** `HNAP/` = `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`, `LQ/` = `HNAP/liquid-dsp/`, `ADI/` =
`/home/kevin/openwifi/openwifi-hw/adi-hdl/` (nur lesend), `OWHW/` = `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/`,
`REF/` = `/home/kevin/claude-ralph/hnap/fpga/ref/`.

**Kennzeichnung:** *belegt* = Datei:Zeile angegeben (selbst nachgeschlagen oder aus dem verifizierten Spec-Dokument übernommen, dann
mit `Dxx §y`). **ENTWURF** = Festlegung dieses Dokuments. **SCHÄTZUNG** = nicht gemessen/synthetisiert. **OFFEN** = nicht belegt,
muss gemessen oder entschieden werden.

---

## 0. Kurzfassung

1. **Ein Bitstream für BS und UE.** Sende- und Empfangsrolle sind getrennt per Register wählbar (`ROLE_TX`, `ROLE_RX`); im
   Normalbetrieb gleich, im Selbsttest gekreuzt (TX = BS, RX = UE prüft den Downlink im selben Gerät, und umgekehrt).
2. **PHY-Takt = FCLK0 (100 MHz), Zeitbasis = gezählte Abtast-Strobes.** In der `l_clk`-Domäne des AD9361 liegen nur die ADI-IP
   und zwei kleine asynchrone FIFOs. Regel „ein TX-Abtastwert je RX-Abtastwert“ macht die Schleifenlatenz konstant.
3. **Vier Schnittebenen (B0 … B3) statt eines festen PS/PL-Schnitts.** B0 = IQ-Abtastwerte 256 kS/s, B1 = entzerrte Zellen,
   B2 = Softbits, B3 = Transportblock-Bytes. An jeder Ebene gibt es einen Abgriff (PL→PS) und eine Einspeisung (PS→PL). Die
   Software wählt je Richtung, ab welcher Ebene die PL rechnet. Endzustand: B3 in beiden Richtungen (gesamte PHY samt
   Sync/CFO/Kanalschätzung/FEC und TDMA-Timing in der PL, MAC/Scheduler/TAP auf dem ARM).
4. **Phase 1 bringt das unveränderte Software-Modem auf das LibreSDR** (nur Ratenwandlung, Zeitbasis, PTT und IQ-Ringe in der PL,
   neue Plattformdatei statt `pluto.c`). Damit sind die Board-Unbekannten (8,192-MHz-`l_clk`, Latenzen, DC-Träger, Pegel,
   Oszillator) geklärt, bevor PHY-HDL entsteht – und der IQ-Mitschnitt/-Einspeise-Pfad für alle späteren Vergleiche existiert.
5. **Migrationsreihenfolge nach Prüfbarkeit:** erst das bitgenau Prüfbare (TX-Kette, FEC-Decoder), dann das nur toleranzgenau
   Prüfbare (FFT/Entzerrer/Pilot-Nachführung, zuletzt Sync/Kanalschätzung). Für den Float-Teil entsteht zuerst ein
   **Festkomma-C-Modell** (`hnap_fx`), das gegen die Float-Referenz mit Toleranz und gegen die HDL bitgenau geprüft wird.
6. **Keine Fremd-HDL außer der ADI-IP `axi_ad9361`**, keine lizenzpflichtigen Xilinx-Kerne, alles mit iverilog/verilator
   simulierbar. Ressourcenbedarf (SCHÄTZUNG): ca. 21 k LUT, 26 k FF, 50 DSP, 42 BRAM36 – unter 40 % des XC7Z020.

Drei Befunde aus den Spec-Dokumenten, die die Aufgabenstellung korrigieren und im Entwurf berücksichtigt sind:

- Bauform ist **xc7z020clg400-1**, nicht CLG484 (`OWHW/boards/libresdr/src/system.bd:1131-1132`; D07 §1.1, D08). Am Gerät
  bestätigen: **OFFEN**.
- Der AD9361 liefert 256 kS/s nicht; er läuft mit 2,048 MS/s, die ÷8/×8-Stufe muss in die PL (`HNAP/src/platform/pluto.c:193`;
  D07 §5.3).
- Es gibt zwei on-air-inkompatible HNAP-Stände (v1.0.0 = lokaler `master`, v2.0.0-rc1/`develop`; D10). Referenz dieses Entwurfs ist
  v1.0.0; die Unterschiede (Pilotlage, Pilot-Reset, DL-Austastung) sind tabellengesteuert gehalten (§5.3). Welcher Stand
  on-air abgenommen wird: **OFFEN** (Nutzerentscheidung).

---

## 1. Leitentscheidungen und ihre Begründung

| Nr. | Entscheidung (ENTWURF) | Begründung / Beleg | Verworfen |
|---|---|---|---|
| E1 | AD9361 mit 2,048 MS/s, `AD9361_256kSPS.ftr` unverändert, R = 8 in der PL | identische Chip-Filterung wie das Referenzsystem (`HNAP/src/platform/pluto.c:193,335-341`; D07 §5.4) | R = 3/4/16/32: Taktketten ungeprüft (D07 §5.4) |
| E2 | PHY rechnet in `clk_sys` = FCLK0 100 MHz; `l_clk` trägt nur ADI-IP + CDC-FIFOs | `l_clk` steht, solange der AD9361 nicht konfiguriert ist, und wechselt beim `dig_tune` auf 25/40/61,44 MS/s (D07 §5.4, §9.3 Regel 6); 8,192 MHz ist auf der Platine nicht gemessen (D07 O1). Mit FCLK0 hängt der PHY an keinem dieser Risiken, Register brauchen keine CDC, und 390 Takte je Abtastwert erlauben serielle, ressourcenteilende Rechenwerke | PHY in `l_clk` (32 Takte/Abtastwert, null CDC im Datenpfad): Timing-Constraint müsste den `dig_tune`-Takt abdecken, AXI-Register bräuchten CDC |
| E3 | Zeitbasis sind gezählte 256-kHz-Strobes, nie FCLK-Takte | FCLK0 liefert 390,625 Takte je Abtastwert, nicht ganzzahlig (D07 §5.4); AD9361-Referenz und PS-Quarz sind asynchron (D07 §9.3 Regel 2) | – |
| E4 | Schnittebenen B0 … B3 mit Abgriff und Einspeisung, Rückfall per Register | Aufgabenstellung (hybride Migration); die Float-Kette ist nur toleranzgenau prüfbar (D04, D09 §9.4), also braucht jede Stufe einen Vergleichspunkt am Gerät | fester Schnitt nur auf PHY↔MAC (D05 §7): erst am Projektende lauffähig |
| E5 | PS/PL-Naht nur AXI4-Lite über `M_AXI_GP0` + 1 Interrupt, UIO/`mmap`, kein DMA, kein Kerneltreiber | Datenmenge ≤ 4 × 282 Byte je 17 ms (D05 §7.1); IQ-Strom 256 kS/s × 4 Byte = 1 MB/s (D07 §9.4); die TETRA-DMA-Brücke war tot (D07 §9.1) | `axi_dmac`/`axi_dma`: Treiber, DT-Knoten, HP-Port – unnötiges Inbetriebnahmerisiko |
| E6 | Rahmenstruktur als ladbare Symboltyp-Tabelle (je Richtung, je 64 Einträge + Variante Subframe 0) | der Ein-Symbol-Versatz DL-Daten/Pilotmuster (`HNAP/src/phy/phy_bs.c:212-213` gegen `phy_common.c:219`; D09 §10) und der richtungsabhängige Pilot-Reset sind die am leichtesten falsch nachgebauten Stellen (D01, D02 Risiken); v2.0.0-rc1 ändert genau diese (D10) | fest verdrahtete Zähler-Vergleiche |
| E7 | Bitgenau nachgebaut: CRC, Scrambler, Faltungscode/Punktierung, Interleaver, Mapping, Pilot-PN, S0/S1, Viterbi (4-bit-Zweigmetrik, 8-bit-Modulo-Pfadmetrik, volle Rückverfolgung ab Zustand 0), QAM-Nachbartabellen als ROM aus der Referenz | D01, D04, D06 (Viterbi-Variante SSE2/NEON: `HNAP/libfec/viterbi27_sse2.c:142-154`, `viterbi27_neon.c:168-183`) | Xilinx-Viterbi (lizenzpflichtig, D06 §5), Standard-CRC (inkompatibel, D03) |
| E8 | Float-Teile (Sync, Kanalschätzung, Pilot-Fit, NCO-Umrechnung) als Festkomma neu, geprüft über `hnap_fx`-Modell | Float-Referenz ist schon zwischen zwei liquid-Builds nur auf 1,5e-2 gleich (D09 §9.4) | Bitgenauigkeit gegen Float anstreben |
| E9 | Referenzfehler werden nicht blind nachgebaut, sondern über `COMPAT`-Bits schaltbar (§5.9); Vorgabe = luftkompatibel, aber sauber | D01–D05 „Offen“: Entscheidung nachbilden/korrigieren steht aus | – |
| E10 | Latenzkonstanten (`DL_UL_SHIFT_COMP_BS/UE` = 9/8, `HNAP/src/phy/phy_config.h:64-66`) werden durch gemessene Abgleichregister in Abtastwerten ersetzt | die Werte sind Pluto-Laufzeitwerte, Herleitung nicht belegt (D02, D03 Offen) | Konstanten übernehmen |

---

## 2. PS/PL-Schnitt

### 2.1 Zielbild (Endzustand, Ebene B3)

| Funktion | Ort | Heute | Bemerkung |
|---|---|---|---|
| TAP, Fragmentierung, Queues, MAC-Nachrichten, Assoziation, MCS-Wechsel, Scheduler BS/UE | ARM (unverändert) | `HNAP/src/mac/*.c` | D05 §7.2 |
| Kanal-CRC16/CRC8 **erzeugen** samt `rand()`-Füllbytes für Datenslots/ULCTRL | ARM | `HNAP/src/mac/mac_channels.c:108-124` | Abweichung vom Zielbild „alles PHY in PL“: der CRC liegt in der Referenz in der MAC, die PL **prüft** nur (Statusbit). So bleiben die MAC-Quellen unverändert und Vektoren vergleichbar |
| CRC8 von DLCTRL, Sync-Info, Association Request erzeugen | PL | `HNAP/src/phy/phy_bs.c:237-240,123-164`, `phy_ue.c:462-475` | liegt schon heute in der PHY |
| AD9361: LO, Gain, FIR, Bandbreite; AGC-Entscheidung; LO-Nachstimmung/XO-Kalibrierung | ARM | `HNAP/src/platform/pluto.c:184-200`, `HNAP/src/runtime/client.c:142-153` | braucht den Kernel-Treiber (SPI); langsam (einmal je Frame). PL liefert RSSI/CFO als Register |
| Ratenwandlung 2,048 MS/s ↔ 256 kS/s | PL | Pluto-FPGA | fehlt im LibreSDR-Design (D05 §5.3) |
| Rahmenzähler TX/RX, DL/UL-Versatz, Timing Advance, PTT | PL | `phy_bs.c:78-79`, `phy_ue.c:153-160`, `client.c:200-230` | sample-genau statt Puffer-/Timer-genau |
| TX: (Scrambler) → Faltungscode → Interleaver → Repack → Mapping → Piloten → IFFT → CP; S0a/S0b/S1; DLCTRL-/Sync-Info-/RA-Aufbau | PL | `phy_bs.c`, `phy_ue.c`, `LQ/…/ofdmframegen.c` | bitgenau prüfbar (D09 §9.2) |
| RX: Präambelsuche, Grob-CFO, NCO, FFT, Kanalschätzung, Pilot-Nachführung, Entzerrung, Soft-Demapper, Deinterleaver, Depunktierung, Viterbi, Descrambler, CRC-Prüfung | PL | `phy_*.c`, `LQ/…/ofdmframesync.c`, libfec | Frontend toleranzgenau, Backend bitgenau |
| DLCTRL-Auswertung am UE | PL (plus Meldung an ARM) | `phy_ue.c:184-244` | DL-Slot 0 beginnt 2 Symbole nach dem DLCTRL (D05 §7.3) |
| Empfängerkontext je Nutzer (BS) | PL (BRAM) | `ofdmframesync` in `HNAP/src/mac/mac_bs.h:36` | MAC bindet/löscht per Befehl |
| UL-MCS je Nutzer, DL-MCS am UE | Register, von der MAC geschrieben | `phy_bs.c:317-323`, `phy_ue.c:130-137` | keine In-Band-Signalisierung (D05) |

### 2.2 Schnittebenen für die Migration

```
Ebene   TX (PS → PL)                               RX (PL → PS)
B0      IQ 256 kS/s, int16 wie pluto.c:219-220     IQ 256 kS/s, 16 bit           SW rechnet die ganze PHY
B1      –  (TX springt von B0 direkt auf B3)       entzerrte Zellen (rxdata_f)   SW: Demapper, Deinterleaver, Viterbi
B2      –                                          Softbits vor Deinterleaver    SW: Deinterleaver, Viterbi
B3      Transportblock-Bytes + Zuweisungen         Bytes + CRC-Status + Messwerte  Endzustand
FEC-Job Softbits (PS → PL) → Bytes (PL → PS)       Viterbi als Coprozessor für eine SW-PHY, die noch auf B0/B1/B2 arbeitet
```

- `TX_LEVEL` ∈ {B0, B3}; `RX_LEVEL` ∈ {B0, B1, B2, B3}; unabhängig davon ist an jeder Ebene ein **Abgriff** zuschaltbar
  (Schattenbetrieb: PL rechnet bis B3, die Software bekommt parallel B0 und rechnet mit – beide Ergebnisse werden verglichen).
- TX hat keine Zwischenebenen, weil die Sendekette vollständig bitgenau gegen die Vektorstufen s1 … s7 prüfbar ist
  (D09 §8.3, §9.2); Zwischenabgriffe gibt es dort nur in der Simulation.
- Die **Zeitbasis liegt ab Phase 1 immer in der PL**, auch wenn die Software die PHY rechnet: die Software bekommt Abtastblöcke
  mit Zeitstempel und setzt (als UE) die Rahmenlage über einen Epochenbefehl (`TB_SET_EPOCH`). Später gibt der PL-Synchronizer
  denselben Befehl intern. Damit ändert sich beim Umschalten einer Ebene nie die Zeitführung.

### 2.3 Fristen der Software (Endzustand)

- **BS:** Scheduler-Interrupt bei einstellbarem TX-Symbol (Vorgabe 48 wie `HNAP/src/runtime/basestation.c:189-200`); die PL
  übernimmt Zuweisungen und Slot-Bytes der Zielparität bei `COMMIT`. Frist = Beginn von Symbol 62 des laufenden Subframes
  (ENTWURF; Kodierlatenz der PL < 1 Symbol, §7). Bleibt `COMMIT` aus, sendet die PL das Subframe ohne DLCTRL-/Slot-Daten (nur
  Piloten, wie die Referenz bei leerem `txdata_f`, `phy_bs.c:539-547`) und zählt `LATE_CNT`.
- **UE:** vom DLCTRL-Interrupt (Ende DL-Symbol 1) bis zum Beginn von UL-Slot 0 sind es 32 Symbole = 8,5 ms abzüglich Timing
  Advance und PTT-Vorlauf (D05 §7.5, D10). Frist für `COMMIT` der UL-Bytes: 2 Symbole vor dem ersten Sendesymbol (ENTWURF).
  Die PL sendet einen UL-Slot nur, wenn das dekodierte DLCTRL ihn zuweist **und** ein gültiger Puffer vorliegt.
- In beiden Rollen wird die Subframe-Parität beim Slot-Ende in den Deskriptor gelatcht; das beseitigt das Race des
  Slot-Threads (D03 Risiken).

---

## 3. Blockdiagramm

```
                                   PS (ARM, Linux)
  tap0 ── HNAP-MAC (unverändert) ── phy_pl_bs.c / phy_pl_ue.c (B3)   bzw.  phy_bs.c/phy_ue.c + platform_libresdr.c (B0)
                │  libiio (nur Attribute): ad9361-phy  LO/Gain/FIR/Rate            │ /dev/uioN: mmap + Interrupt
────────────────┼──────────────────────────────────────────────────────────────────┼───────────────────────────────
        SPI0 (EMIO)                                 M_AXI_GP0 (AXI4-Lite, 100 MHz)  │            IRQ_F2P[0] (DIRECT)
                │                                                                   ▼                  ▲
                │   ┌──────────────────────── hnap_top (clk_sys = FCLK0 100 MHz) ───────────────────────────────┐
                │   │ hnap_axil_regs ─ REG │ TBL │ TXBUF │ USERTBL │ RXQ │ IQ-Ringe │ FEC-Job │ TRACE ─ hnap_irq │
                │   │        │                                                                                   │
                │   │  hnap_timebase (TX-/RX-Zähler: Abtastwert 0..67, Symbol 0..63, Subframe 0..7, Frame)       │
                │   │        │ sym_type/pilot/reset aus hnap_symtab                                               │
                │   │        ▼                                                                                   │
                │   │  TX:  hnap_tx_ctrl ─► hnap_chan_enc ─► hnap_intlv ─► hnap_mapper ─► hnap_tx_symgen ─► hnap_fft64 ─► hnap_cp_scale ─┐
                │   │       (DLCTRL/SyncInfo/RA,   (CRC8, Scr.,   (Perm-ROM)   (Repack,     (Piloten, S0/S1-ROM)   (IFFT)   (CP, 8196, Sätt.)│
                │   │        Slot-Bytes)            K=7, Punkt.)                Konst.-ROM)                                                │
                │   │                                                                             TX_LEVEL-Mux ◄── TX-IQ-Ring (B0) ◄─ PS │
                │   │  ptt_o ◄─ hnap_ptt                                                               │                                 │
                │   │                                                        ┌─────── hnap_loop (Verzögerung, Pegel, CFO, Rauschen) ◄────┤
                │   │                                                        ▼                                                           ▼
                │   │  RX:  rx_in-Mux ◄─ {Antenne, hnap_loop, Einspeise-Ring}                                       hnap_rate_tx (×8 FIR)
                │   │        │──► RX-IQ-Ring (B0-Abgriff) ─► PS                                                              │
                │   │        ▼                                                                                               │
                │   │  hnap_nco_mix ─► hnap_sync (S0-Metrik, tau, Grob-CFO, S1-Test) ─► hnap_chest (Polynom-Glättung, R=1/G) │
                │   │        │                    │ Epoche → hnap_timebase                       │                           │
                │   │        ▼                    ▼                                              ▼                           │
                │   │  hnap_fft64 (FFT) ─► hnap_eq_track (·R, Pilot-Fit, exp(-jθ)/g, CFO-Regler) ◄─► hnap_rx_ctx (16 Kontexte, BRAM)
                │   │        ▼ B1-Abgriff                                                                                    │
                │   │  hnap_demap (QPSK/QAM-Nachbartabelle) ─► B2-Abgriff / FEC-Job-Einspeisung                              │
                │   │        ▼                                                                                               │
                │   │  hnap_deintlv ─► hnap_depunct ─► hnap_viterbi ─► hnap_descr_crc ─► hnap_rx_ctrl (DLCTRL-Auswertung) ─► RXQ (B3)
                │   │                                                                                                        │
                │   │  hnap_rate_rx (÷8 FIR) ◄──────────── afifo_rx ◄──┐                               afifo_tx ◄────────────┘
                │   └──────────────────────────────────────────────────┼───────────────────────────────────┼────────────────┘
                │                              l_clk-Domäne (8,192 MHz) │ adc_data_i0/q0, adc_valid_i0      ▼ dac_data_i0/q0 (bei dac_valid_i0)
                └──────────────────────────────►  axi_ad9361 (ADI, LVDS, 2R2T, clk = l_clk)  ◄══ LVDS ══► AD9361
```

---

## 4. Takt-, Reset- und CDC-Konzept

### 4.1 Takte

| Takt | Quelle | Frequenz | Trägt |
|---|---|---|---|
| `clk_sys` | PS7 FCLK0 | 100 MHz (`OWHW/boards/libresdr/src/system.bd:615`; D07 §6) | gesamte HNAP-Logik, AXI-Lite, Register |
| `l_clk` | AD9361 `DATA_CLK` über IBUFGDS+BUFG in der ADI-IP | 8,192 MHz bei 2,048 MS/s in 2R2T-LVDS (D07 §5.4; am Board **OFFEN**, O1) | `axi_ad9361/clk` (muss an `l_clk`, D08 „KRITISCH“; ADI-Vorlage `ADI/projects/pluto/system_bd.tcl:240`), `afifo_rx` Schreibseite, `afifo_tx` Leseseite |
| `clk_200` | PS7 FCLK1 | 200 MHz | nur IDELAYCTRL-Referenz der ADI-IP (D07 §6) |

Kein MMCM/PLL im Entwurf (das openwifi-`clk_wiz_0` rastet bei HNAP-Raten nicht ein, D07 §3.2).

### 4.2 Abtastfluss und Latenz-Determinismus (ENTWURF)

- RX: `adc_valid_i0` (alle 4 `l_clk`-Perioden, `ADI/library/axi_ad9361/xilinx/axi_ad9361_lvds_if.v:229-250`) schreibt
  `{I[11:0], Q[11:0]}` in `afifo_rx` (Tiefe 16). In `clk_sys` erzeugt jedes gelesene Wort einen Strobe `s2m_stb` (2,048 MS/s).
- `hnap_rate_rx` gibt nach je 8 Eingangswerten einen 256-kHz-Abtastwert mit Strobe `smp_stb` aus. **`smp_stb` ist die einzige
  Zeitbasis des PHY.**
- TX: je `smp_stb` verlangt die Zeitbasis genau einen TX-Abtastwert; `hnap_rate_tx` erzeugt daraus 8 Werte und schreibt sie in
  `afifo_tx`. Die `l_clk`-Seite entnimmt genau ein Wort je `dac_valid_i0` (Datenregister einmal je Strobe weiterschalten, sonst
  halten; D07 §4.3). Weil Zu- und Abfluss vom selben Chip-Takt abgeleitet sind, bleibt der Füllstand konstant; Anlauf mit
  definierter Vorfüllung (4 Worte) nach Freigabe. Unterlauf/Überlauf setzen `ERR`-Bits und gehen an `dac_dunf`/`adc_dovf`.
- Folge: Die Schleifenlatenz Stift→PHY→Stift ist bis auf die Phase `adc_valid`↔`dac_valid` konstant. Diese Phase wird über den
  DAC-Sync (`0x79024044` Bit 0, `ADI/…/axi_ad9361_tx.v:165-178`; D07 §4.3) definiert; ob der Board-Treiber das auslöst:
  **OFFEN** (D07 O5/O15). Restunschärfe < 1 Abtastwert bei 2,048 MS/s.

### 4.3 Reset

- `FCLK_RESET0_N` → `proc_sys_reset` → `rst_sys` (synchron in `clk_sys`).
- `l_clk`-Seite: eigener 2-FF-Reset-Synchronisierer, zusätzlich gehalten durch `CTRL.rf_enable` (Software setzt das Bit erst,
  nachdem FIR, Rate und `dig_tune` fertig sind). Nichts in `clk_sys` wartet auf ein Ereignis aus `l_clk`; ein
  Frequenzzähler (`STAT_LCLK_HZ`, Tor = 2^20 `clk_sys`-Takte) meldet stehenden oder falschen Takt.
- Soft-Resets je Teilblock in `CTRL` (TX-Kette, RX-Kette, Zeitbasis, FIFOs), damit ein Umschalten der Schnittebene ohne
  Neuladen des Bitstroms möglich ist.

### 4.4 CDC

| Übergang | Mittel |
|---|---|
| RX-Abtastwerte `l_clk` → `clk_sys` | `hnap_afifo` (eigenes Gray-Zeiger-FIFO, 24 bit × 16) |
| TX-Abtastwerte `clk_sys` → `l_clk` | `hnap_afifo` (24 bit × 16; nur `[15:4]` der 16 bit wirken, `ADI/…/axi_ad9361_tx_channel.v:280-287`) |
| `rf_enable`, FIFO-Fehlerbits | 2-FF-Synchronisierer, Fehler als Toggle |
| alles andere | keine CDC – eine Domäne |

XDC: `create_clock` auf `rx_clk_in_p`. Periodenvorgabe **OFFEN**: ADI constraint das LVDS-Design mit 4 ns
(`ADI/projects/fmcomms2/zed/system_constr.xdc:73`) bzw. 8 ns (`ADI/projects/adrv9364z7020/common/adrv9364z7020_constr_lvds.xdc:40`);
weil in `l_clk` nur ADI-IP und zwei FIFOs liegen, ist 4 ns der sichere Vorschlag (deckt 61,44 MS/s × 4 beim `dig_tune` ab).
Zwischen `rx_clk` und `clk_fpga_0` **kein** pauschales `set_clock_groups` (verdeckt vergessene Synchronisierer, D08), sondern
`set_max_delay -datapath_only` auf die Gray-Zeiger und `set_false_path` nur auf die benannten 2-FF-Eingänge.

---

## 5. Module

Konventionen (ENTWURF): Verilog-2001, eine Taktdomäne `clk_sys`, synchroner Reset; Datenströme mit `valid`/`ready`
(AXI-Stream-artig) und mitgeführtem Tag `{frame, subframe, symbol, ctx}`; **keine festen Verzögerungsketten**, Valid wird
durchgereicht (Lehre aus `phase.v`/`ofdm_decoder.v`, D06 Risiken); Speicher als inferierte RAM-Arrays (keine
„Registergräber“, D08); alle ROM-Inhalte als `$readmemh`-Dateien, erzeugt aus `REF/vectors/tables/` (D09 §8.6).

### 5.1 Festkommaformate

| Signal | Format | Bezug |
|---|---|---|
| ADC am IP-Port | s12 (in 16 bit vorzeichenerweitert, sofern Kanalregister `0x251` gesetzt, D07 §4.2, D08) | C: `int16/2048.0` (`HNAP/src/platform/pluto.c:264`) → LSB = 1/2048 |
| RX-Abtastwert 256 kS/s (`rx_i/q`) | s16 Q1.15 (= Q1.11 mit 4 Nachkommabits aus dem Dezimator), sättigend | Vollausschlag ±1,0 wie in C. `RX_FMT`-Bit schaltet den Ring auf „12 bit rechtsbündig“ (Wert >> 4), damit die Software unverändert `/2048.0` rechnen kann |
| TX-Zelle `X[k]` (IFFT-Eingang) | s18 = round(c · g_data · 8196 · 2^6), g_data = 1/sqrt(40) (`LQ/src/multichannel/src/ofdmframegen.c:165`) | größter Betrag 256QAM-Achse: 15/sqrt(170)·g_data·8196·64 ≈ 95 400 < 2^17; Pilot ±82 938 |
| IFFT intern | s25 Real/Imag (25 × 18-Multiplizierer), Drehfaktoren s18 Q1.17, unnormiert | Konvention x[n] = Σ X[k]·e^{+j2πkn/64} ohne 1/N (D09 §9.1) |
| TX-Abtastwert (`tx_i/q`) | s16 = Abschneiden zur Null von 8196·x, **sättigend** auf ±32767 | C: `(int16_t)(8196.0*x)` ohne Sättigung (`pluto.c:219-220`); Abweichung nur für |x| > 3,998 (D07), in den Vektoren kommt max. 3,06 vor (D09 §9.1). Vergleich gegen s7 mit ±1 LSB (D09 §9.4) |
| RX-FFT-Ausgang | s24 Real/Imag (s16 + 6 bit Wachstum + 2 Schutzbits), unnormiert | Vorwärts-FFT e^{-j…} ohne Normierung (D04) |
| Entzerrer `R[k]` = 1/G | Mantisse 2 × s18 + gemeinsamer Exponent 5 bit je Kontext | G = 64·g_data·H (D03: `ofdmframesync.c:1105-1187`) → Pegelbereich der AGC (Soll −15 dB, `HNAP/src/phy/phy_config.h:58`) |
| entzerrte Zelle (B1) | 2 × s16 Q3.13 (Bereich ±4) | Konstellationsskala wie `rxdata_f`; größter Sollwert 256QAM 1,15 je Achse |
| Phase | s18, 2^17 = π; NCO-Akkumulator u32 mit 2^32 = 2π | NCO-Tabelle 1024 Einträge, Index `((theta+2^21)>>22)&0x3ff` (D04; `LQ/src/nco/src/`) – Index bitgenau, Tabellenwerte s18 Q1.17 |
| Softbit (B2) | u8: 0 = sicher 0, 255 = sicher 1, 127 = Auslöschung | D01; Toleranz ±1 LSB gegen die Float-Referenz |
| Viterbi-Pfadmetrik | u8 modulo 256, Start 63, Zustand 0 = 0; Zweigmetrik 0…15 | D01, D04 (Golden-Model `fpga/scratch/04_verify/v3_liquid.c`) |

### 5.2 Plattform und Naht

| Modul | Zweck | Ports (Auszug, Breiten) | Herkunft |
|---|---|---|---|
| `hnap_board_top` | Stifte, `ad_iobuf` für GPIO, SPI0 direkt (nicht durch `xpu`), `ptt_o` | Stifte nach `OWHW/boards/libresdr/src/system.xdc:43-141` | neu geschrieben nach dem Muster `system_top.v` (EMIO-Zuordnung D07 §2.2); nicht kopieren (AGPL, D07 §11) |
| Block-Design (Tcl) | PS7 + `proc_sys_reset` + 1→2-AXI-Interconnect + `axi_ad9361` + `hnap_top` | `axi_ad9361` @ `0x79020000`, `hnap_top` @ `0x43C00000`/256 KiB; `PCW_IRQ_F2P_MODE = DIRECT` (D07 §6) | Struktur nach tetra-v2-Minimaldesign, PS7-Parameter aus openwifi-`system.bd:407-1331` (D07 §9.2) |
| `hnap_afifo` | asynchrones FIFO | `wr_clk, wr_en, wr_data[W-1:0], full; rd_clk, rd_en, rd_data, empty` | neu (ersetzt XPM, damit iverilog-simulierbar) |
| `hnap_rate_rx` | ÷8-FIR, 129 Abgriffe symmetrisch, 1 MAC-Einheit je I/Q (129 Produkte in 390 Takten) | ein: `s2m_stb, i[11:0], q[11:0]`; aus: `smp_stb, rx_i[15:0], rx_q[15:0]` | neu; Koeffizienten wie `ADI/library/util_fir_dec/coefile_dec.coe` (129 Werte, Summe 131 074, Maximum 16 384, symmetrisch – nachgerechnet). Ausgangsskalierung des Pluto-Originals (`Output_Width 16`, `Symmetric_Rounding_to_Zero`, `util_fir_dec_ip.tcl:24-25`) ist **OFFEN** (D07 O8) → `RATE_RX_SHIFT`-Register |
| `hnap_rate_tx` | ×8-FIR (Polyphase, 17 Produkte je Ausgangswert in 48 Takten) | ein: `smp_stb, tx_i[15:0], tx_q[15:0]`; aus: `d2m_stb, i[15:0], q[15:0]` → `afifo_tx` | neu; Koeffizienten wie `ADI/library/util_fir_int/coefile_int.coe` (identische Werte; `Truncate_LSBs`, `util_fir_int_ip.tcl:26-27`); Skalierung **OFFEN** → `RATE_TX_SHIFT` |
| `hnap_axil_regs` | AXI4-Lite-Slave, Adressfenster §8, W1C-Interruptstatus mit Hardware-Vorrang | `s_axi_*` (18 bit Adresse, 32 bit Daten), Registerbündel | neu; Protokollmuster wie `tetra_axi_lite_regs.v` (AW/W getrennt gelatcht, D08), aber ohne dessen „use before declaration“-Fehler |
| `hnap_irq` | Interruptquellen sammeln | `irq_src[15:0]`, `irq_o` | neu |
| `hnap_iq_ring` (2×) | RX-Abgriff bzw. TX-/Einspeise-Quelle, 8192 × 32 bit, Adresse = Abtastzähler mod 8192 | PL-Seite `addr[12:0], we, d[31:0], q[31:0]`; PS-Seite über Fenster | neu |

### 5.3 Zeitbasis, Rahmensteuerung, PTT

| Modul | Zweck / Verhalten | Ports |
|---|---|---|
| `hnap_timebase` | Zwei Zählersätze (TX, RX): `smp` 0…67, `sym` 0…63, `sf` 0…7, `frame` 16 bit, dazu absoluter Abtastzähler `t_abs` 48 bit. BS: TX läuft frei, RX = TX − (34·68 + `RX_OFFSET_SMP`) (entspricht `phy_bs.c:78-79`: RX-Start bei (7, 64−34−COMP)). UE: RX-Epoche durch `TB_SET_EPOCH` (vom PL-Sync oder von der Software): das Abtastfenster nach dem S1-Ende wird zu (Subframe 0, Symbol 62) (`phy_ue.c:153-154`); TX = RX + `UL_OFFSET_SMP` − `TIMING_ADVANCE` (ersetzt `phy_ue.c:160` und `client.c:200-227`) | ein: `smp_stb`, Epochenbefehl `{t_abs[47:0]}`; aus: `tx_*`, `rx_*`, `sym_start`, `sf_tick` |
| `hnap_symtab` | Symboltyp-Tabelle, 4 × 64 Einträge (DL normal, DL Subframe 0, UL normal, UL Subframe 0), je 12 bit: `type[3:0]` (LEER, NUR_PILOT, DATA, DLCTRL, S0A, S0B, S1, SYNCINFO, ULCTRL, RA_REQ, PTT_MARK), `slot[1:0]`, `pilot`, `pn_reset`, `first_of_slot`, `last_of_slot`. Vorgabeinhalt aus der Referenz: DL-Piloten 0,1,3+15k+2j; DL-Daten 4+15k…17+15k; UL-Piloten 0,2,…; `pn_reset` im DL nur bei S0A, im UL bei jedem Pilot-Symbol (D01; `phy_bs.c:530-532`, `phy_ue.c:541`) | Leseport je Richtung: `{dir, sf0, sym[5:0]}` → Eintrag; Schreibport von `hnap_axil_regs` |
| `hnap_ptt` | `ptt_o` aus der Belegung der kommenden Sendesymbole, Vorlauf/Nachlauf in Abtastwerten (`PTT_LEAD`, `PTT_TAIL`), Polarität; ersetzt den GPIO-Thread (`client.c:229-230`). Hält PTT, wenn zwischen zwei belegten Symbolen nur ein Guard liegt – das schließt die PTT-Lücke UL-Slot 1 → ULCTRL 0 (`phy_ue.c:635-636,711-712`) | `ptt_o`; Zielstift **OFFEN** (kein PTT-Stift im XDC, D07 O6) |

### 5.4 Sendekette

| Modul | Zweck | Ports / Format | Prüfstufe (D09 §8.3) |
|---|---|---|---|
| `hnap_tx_ctrl` | Quelle je Kanal: Slot-Bytes aus `TXBUF` (Parität/Slot), DLCTRL aus 10 Nibbles (`byte = slot[i] | slot[i+1]<<4`, D05 §2.2), Sync-Info `{rxgain, txgain}`, RA `{rachuserid, rach_try_cnt}`, ULCTRL 2 Byte + CRC8 aus der MAC. Startet die Kodierung 1 Symbol vor dem ersten Zellensymbol | aus: Bytestrom `d[7:0], valid, last`, `kind[2:0]`, `mcs[2:0]` | s0/s1 |
| `hnap_crc` | liquid-CRC8/CRC16 (32-bit-Register-Eigenheit: w-bit-Register, in den ersten 32−w Bitschritten nach dem Rechtsschieben MSB setzen; D03) | `d[7:0], valid, init, crc[15:0]` | Prüfwerte 0x23 / 0xB4D3 (D01) |
| `hnap_chan_enc` | optional CRC8 anhängen, Scrambler (XOR B4 6A 8B C5 zyklisch, nur DLCTRL/Sync-Info), Faltungscode K=7 (0x6d dann 0x4f, MSB-first, 6 Tailbits), Punktierung 3/4 (A0 B0 A1 B2, Zähler läuft über den Tail), Null-Auffüllen auf Bytegrenze | ein: Bytes; aus: Codebits seriell in Bit-RAM 4096 × 1 | s2; Golden: DLCTRL `32 10 04 05 76 ca` → `df 16 00 57 71 0a 81 97 e8 ea 20 1e c0 00` (D01) |
| `hnap_intlv` | `out_bit[p] = in_bit[perm[p]]` aus Permutations-ROM je MCS (17 104 Einträge × 12 bit, gemeinsam mit `hnap_deintlv`); nur Datenslots | Bit-RAM → Bitstrom | s3 |
| `hnap_mapper` | Repack MSB-first in bps-Gruppen, Konstellations-ROM (QPSK/16/64/256QAM, s18-Zellen nach §5.1), Zellenreihenfolge: je Symbol aufsteigender Bin 0…63; Zelle belegt, wenn (Symbol ohne Pilot und Träger ≠ NULL) oder Träger = DATA (D01); bricht nach ceil(8·enc/bps) Zellen ab | aus: `cell_i/q[17:0]`, `bin[5:0]`, `sym[5:0]` in Zellen-RAM 2 × 64 × 36 bit | s4, s5 |
| `hnap_tx_symgen` | Piloten (m-Sequenz m=8, g=0x8E, Start 0x80; 8 bit je Pilot-Symbol in Bin-Folge 46,51,56,61,2,7,12,17; Bit 1 → +g_data; Reset laut `pn_reset` der Tabelle), NULL-Träger, S0a/S0b/S1 aus Zeitbereichs-ROM (S0a = s0[(i+56)%64], S0b = s0[(i+60)%64], i = 0…67; D04) | aus: 64 Zellen an `hnap_fft64` oder 68 ROM-Abtastwerte direkt | s6 (exakt) |
| `hnap_fft64` | Radix-2, 1 Butterfly seriell (192 Butterflies ≈ 600 Takte), Richtungsbit; getrennte Instanz für TX und RX in der ersten Fassung | `in_i/q[24:0]`, `out_i/q[24:0]`, `start`, `done`, `inverse` | gegen naive DFT und s7 |
| `hnap_cp_scale` | CP = letzte 4 Abtastwerte voran, Abschneiden zur Null auf s16, Sättigung, Übersteuerungszähler | aus: `tx_i/q[15:0]` je `smp_stb` | s7 (±1 LSB) |

Leere Zellen sendet die PL als Null (BS löscht `txdata_f` nach jedem Symbol, `phy_bs.c:545-547`). Die UE-Eigenheit „alte
Zellen bleiben stehen“ (D03, D09 §10) wird nicht nachgebaut; sie betrifft nur Zellen, die die BS nicht auswertet.

### 5.5 Empfangs-Frontend (toleranzgenau, Referenz = `hnap_fx`)

| Modul | Zweck | Format / Speicher |
|---|---|---|
| `hnap_nco_mix` | `y = x·conj(e^{jθ})`, danach θ += Δθ; Zustand je Kontext; schaltet nur bei verarbeiteten Abtastwerten weiter (in der Referenz laufen unbelegte Symbole gar nicht durch den Synchronizer, `phy_bs.c:596-598`) | θ, Δθ u32; Sinus-ROM 1024 × 18 |
| `hnap_sync` | Zustandsautomat nach `ofdmframesync_find_data_start` (`LQ/…/ofdmframesync.c:411-461`): S0-Metrik alle 64 Abtastwerte über die FFT (Schwelle |P| > 22,4·E, also ohne Division; D04), `tau_hat`, S0b-Grob-CFO (Korrelation über 32 Abtastwerte, arg/32), S1-Test (|Q| > 19,2·E0 und |arg| < 0,1π), max. 16 S1-Versuche. Sample-weise Arbeitsweise (Variante „θ = 86·Δθ“, D03) – die pufferabhängige Zusatzdrehung der Referenz wird nicht nachgebaut. Eingang Null (E = 0) ist definiert „keine Detektion“ (D03 Risiken) | Fenster-RAM 68 × 32; nutzt `hnap_fft64` (RX) und `hnap_cordic` |
| `hnap_chest` | nach S1: G = FFT·conj(S1); Betrag und Phase per CORDIC, Phase entrollen, Glättung als konstanter Projektor H (40 × 40, Rang 5, max|H| = 0,47; D04) getrennt für Betrag und Phase – 3200 Produkte seriell ≈ 32 µs; R = e^{-jφ}/|G| über Dividierer + CORDIC | H-ROM 1600 × 18; Ergebnis in `hnap_rx_ctx` |
| `hnap_eq_track` | je Symbol: X·R; in Pilot-Symbolen Geradenfit über 8 Piloten mit festen Gewichten p0 = Σ y·(1052+4x)/8400, p1 = Σ y·(8x+4)/8400 (D03), Steigungsfilter 0,3/0,7, Korrektur e^{-jθ(k)}/g(k), CFO-Regler 0,1·dphi/(Symbolabstand·64) nicht beim ersten Pilot-Symbol nach Reset (D04). Pilotlose Symbole verwenden die gespeicherten Werte | aus: B1-Zellen 2 × s16 Q3.13 + `bin`, Tag |
| `hnap_rx_ctx` | 16 Empfängerkontexte (0 = Suchkontext RACH bzw. UE-DL, 2…15 = Nutzer): R[64], θ, Δθ, `phi_prime`, `p1_prime`, `g_prime`, `g1_prime`, Symbolzähler, `first_pilots_received`, RSSI, Timing. Befehle der MAC: „Kontext 0 an userid binden“ (ersetzt die Objektübergabe in `mac_bs_add_new_ue`, `HNAP/src/mac/mac_bs.h:102`), „löschen“. Soft-Reset am Slotanfang setzt nur Pilot-PN und `first_pilots_received` (`ofdmframesync.c:393-397`) | BRAM 16 × 64 × 36 bit + 16 × 256 bit |
| `hnap_cordic` | Vektor-/Rotationsmodus, 18 Iterationen, seriell, geteilt | s24 ein, s18 Phase |
| `hnap_div` | serieller Dividierer 24/24 | – |

BS-Besonderheit: Nach dem Random Access liegt das FFT-Fenster fest auf dem BS-Symbolraster (Abtastwerte 4…67), Kanalschätzung
bleibt eingefroren (D02); das Frontend der BS ist außerhalb des RA-Fensters also nur NCO + FFT + `hnap_eq_track`.
RACH-Zeitmessung: `rach_timing = offset + 68·(rx_symbol − 53)` (`phy_bs.c:581`), in der PL direkt aus `t_abs` berechnet –
damit entfällt der Referenzfehler bei Verzögerungen von k·68 Abtastwerten (D02).

### 5.6 Empfangs-Backend (bitgenau)

| Modul | Zweck | Speicher / Zeit |
|---|---|---|
| `hnap_demap` | QPSK: `soft = clip(trunc(127 − 185,6·Komponente))`, erstes Softbit aus Q (D04); QAM: harte Entscheidung + 4 Nachbarn aus den Referenztabellen `softtab_{16,64,256}` (256QAM-Tabelle ohne Symbol 0 – unverändert übernehmen, D01), Formel nach D04 §Soft-Demapper. Demoduliert **alle** Zellen (kein Abbruch wie `phy_common.c:184`); `COMPAT.last_cell_erasure` setzt stattdessen 127 wie in den RX-Vektoren (D09 §7.3) | ROM 256 × 4 × 8 + Konstellation; ≈ 20 Takte je Zelle |
| `hnap_deintlv` | `soft_out[perm[p]] = soft_in[p]`, zwei Softbit-RAMs (4096 × 8) im Wechsel, damit zwei Slots im Abstand von 1 Symbol nicht kollidieren | 2 BRAM + geteiltes Perm-ROM |
| `hnap_depunct` | fügt bei Rate 3/4 an den punktierten Stellen 127 ein (`LQ/src/fec/src/fec_conv_punctured.c:232-267`, D06) | – |
| `hnap_viterbi` | K=7, 64 Zustände parallel, 1 Trellis-Schritt je Takt, Entscheidungs-RAM 64 bit × 2304 (max. 2262 Schritte bei MCS 5, D06), Rückverfolgung ab Zustand 0 über den ganzen Block | 5 BRAM36; ≈ 4600 Takte = 46 µs je Slot |
| `hnap_descr_crc` | Descrambler (nur DLCTRL/Sync-Info), CRC-Prüfung → `crc_ok`; Bytes gehen unverändert weiter | – |
| `hnap_rx_ctrl` | Kanalzuordnung aus Symboltabelle + Zuweisungen; UE: DLCTRL auswerten (Nibble = eigene userid oder 1 = Broadcast), MCS je Slot aus Registern (Broadcast immer MCS 0, `phy_ue.c:264`); BS: `ul_mcs` aus `USERTBL` zum Dekodierzeitpunkt (`phy_bs.c:317-323`); schreibt Deskriptor + Nutzdaten in `RXQ` | RXQ-FIFO 2048 × 32 |
| `hnap_fec_job` | Coprozessor-Zugang: Softbits aus dem PS-Fenster → `hnap_deintlv`/`hnap_depunct`/`hnap_viterbi` → Bytes ins PS-Fenster, Interrupt | Fenster 4096 Byte ein, 512 Byte aus |

### 5.7 Debug- und Loopback-Infrastruktur

| Mittel | Funktion |
|---|---|
| `ROLE_TX` ≠ `ROLE_RX` | Selbsttest im Gerät: BS-Sender gegen UE-Empfänger (Sync, DLCTRL, DL-Slots) bzw. UE-Sender gegen BS-Empfänger (RACH, UL-Slots, ULCTRL) |
| `hnap_loop` (LB1) | TX 256 kS/s → Verzögerung 0…4095 Abtastwerte (BRAM) → Pegel (Schieben) → CFO-Dreher (eigener NCO) → optional Rauschen (LFSR) → RX-Eingang |
| LB2 | Schleife bei 2,048 MS/s: `hnap_rate_tx` → `hnap_rate_rx` (prüft Filter und Gruppenlaufzeit) |
| LB3 | AD9361-interne digitale Schleife (BIST-Loopback des Treibers) – Verfügbarkeit im Board-Kernel **OFFEN** |
| LB4 | HF-Kabel TX→RX mit Dämpfungsglied, beide LOs auf dieselbe Frequenz |
| RX-Ring-Abgriff | fortlaufend lesbar (1 MB/s) oder eingefroren auf Trigger (Sync, CRC-Fehler, manuell) |
| Einspeise-Betrieb | RX-Eingang aus dem Einspeise-Ring; `smp_stb` wird dann vom Füllstand erzeugt („angehaltene Zeit“), d. h. Referenzvektoren laufen ohne Echtzeit bitgenau **auf dem Gerät** durch die PL-Kette |
| TRACE | wählbarer Abgriff in die `RXQ` (Art 1 = Softbits, 2 = Zellen, 3 = Sync-Metriken, 4 = Pilot-Fit p0/p1/g) |
| Zähler | CRC gut/schlecht je Kanalart, Sync-Ereignisse, RACH, `LATE_CNT`, FIFO-Über-/Unterlauf, TX-Sättigung, `STAT_LCLK_HZ`, `STAT_ADC_PERIOD`, `STAT_DAC_PERIOD` |
| Latenzmessung | PL sendet S0a/S0b/S1 zu bekanntem `t_abs`, der eigene Sync meldet `t_abs` des S1-Endes → `LAT_LOOP` in Abtastwerten (über LB1, LB2, LB4) |
| Kennung | `ID` (Magic), `VERSION` (Git-Hash, Build-Datum), `FEATURES` (welche Blöcke im Bitstream sind) |

### 5.8 Rückfall-Schalter je Block

| Block in der PL | Schalter | Rückfall |
|---|---|---|
| Sendekette | `TX_LEVEL` = B0 | Software erzeugt Abtastwerte (`phy_*_write_symbol`), PL spielt sie zeitgestempelt aus |
| Viterbi/Deinterleaver | `RX_LEVEL` ≤ B2 und FEC-Job aus | `fec_decode_soft` in Software |
| Soft-Demapper | `RX_LEVEL` = B1 | `phy_demod_soft` in Software |
| FFT/Entzerrer/Nachführung | `RX_LEVEL` = B0 | `ofdmframesync_execute` in Software |
| Sync/Kanalschätzung | `SYNC_SRC` = SW | Software sucht auf B0 und setzt `TB_SET_EPOCH`, Δθ und (optional) R[k] des Kontexts per Registerfenster |
| PTT | `PTT_SRC` = Register | Software schaltet `ptt_o` direkt |

### 5.9 Kompatibilitätsschalter (`COMPAT`)

| Bit | Vorgabe | Wirkung | Beleg der Eigenheit |
|---|---|---|---|
| `last_cell_erasure` | 0 | 1: letzte Zelle je Slot liefert 127 statt Demodulation | `HNAP/src/phy/phy_common.c:184`; D09 §5.5 (MCS-5-Fehlerboden) |
| `tx_wrap` | 0 | 1: TX-Überlauf wickelt um wie der C-Cast statt zu sättigen | `pluto.c:219-220` |
| `ue_ra_sym54_repeat` | 0 | 1: im RA-Burst S1 in Symbol 54 wiederholen | `phy_ue.c:519-521,532-533`; nur am Quelltext belegt (D01) |
| `rach_drop_k68` | 0 | 1: RACH bei Verzögerung k·68 verwerfen wie die Referenz | D02 |
| `ptt_gap` | 0 | 1: PTT-Lücke vor ULCTRL wie die Referenz | `phy_ue.c:635-636,711-712` |
| Pilotlage/PN-Reset/DL-Austastung | Tabelle v1.0.0 | über `hnap_symtab` auf v2.0.0-rc1 umstellbar | D10 |

Nicht schaltbar, weil luftschnittstellen-bestimmend: CRC-Eigenheit, Nibble-Lage im DLCTRL, 504 von 512 Zellen im DL-Slot,
256QAM-Nachbartabelle (nur Empfängerqualität), Faktor 8196.

---

## 6. Ressourcenschätzung gegen den XC7Z020

Alle Zahlen sind **SCHÄTZUNG** (nichts davon ist synthetisiert; im Baum liegt auch für `axi_ad9361` und openofdm kein
Auslastungsbericht, D06 §4.13). Bauteilgrenzen XC7Z020: 53 200 LUT, 106 400 FF, 220 DSP48E1, 140 RAMB36 – Datenblattwerte, im
Baum nicht belegt (**OFFEN**, mit dem ersten `report_utilization` in P0 zu bestätigen).

| Block | LUT | FF | DSP | BRAM36 | Anmerkung |
|---|---:|---:|---:|---:|---|
| `axi_ad9361` (LVDS, 2R2T, DDS aus) | 4 000 | 7 000 | 16 | 0 | größte Unsicherheit; P0 misst |
| AXI-Interconnect, Reset | 600 | 800 | 0 | 0 | |
| `hnap_afifo` ×2, `hnap_rate_rx/tx` | 800 | 1 100 | 4 | 1 | 1 MAC je I/Q und Richtung |
| `hnap_axil_regs`, `hnap_irq`, TXBUF, USERTBL, RXQ | 1 500 | 2 000 | 0 | 3 | TXBUF 2 × 4 × 512 Byte, RXQ 2048 × 32 |
| IQ-Ringe 2 × 8192 × 32 | 200 | 200 | 0 | 16 | fällt im Endausbau auf Wunsch weg |
| `hnap_timebase`, `hnap_symtab`, `hnap_ptt`, `hnap_tx_ctrl`, `hnap_rx_ctrl` | 1 600 | 1 800 | 0 | 1 | |
| TX: `hnap_crc`, `hnap_chan_enc`, `hnap_intlv`, `hnap_mapper`, `hnap_tx_symgen`, `hnap_cp_scale` | 1 200 | 1 400 | 0 | 2 | Konstellations-, S0/S1-ROM, Zellen-RAM |
| Permutations-ROM (TX/RX gemeinsam) | 50 | 50 | 0 | 6 | 17 104 × 12 bit; später durch Rechenwerk ersetzbar |
| `hnap_fft64` ×2 | 1 000 | 1 400 | 6 | 2 | je 1 Butterfly |
| `hnap_nco_mix`, `hnap_sync` | 2 000 | 2 600 | 6 | 1 | |
| `hnap_chest`, `hnap_cordic`, `hnap_div` | 2 000 | 2 500 | 4 | 1 | H-ROM |
| `hnap_eq_track`, `hnap_rx_ctx` | 1 700 | 2 200 | 6 | 2 | |
| `hnap_demap` | 1 200 | 1 200 | 4 | 1 | |
| `hnap_deintlv`, `hnap_depunct`, `hnap_fec_job` | 500 | 600 | 0 | 2 | |
| `hnap_viterbi` (64 ACS parallel) | 2 500 | 1 200 | 0 | 5 | |
| `hnap_descr_crc`, `hnap_loop`, TRACE, Zähler | 1 000 | 1 200 | 2 | 2 | |
| **Summe** | **≈ 21 900** | **≈ 27 300** | **≈ 48** | **≈ 45** | |
| Anteil XC7Z020 | 41 % | 26 % | 22 % | 32 % | |
| mit Faktor 1,5 Unsicherheit | 62 % | 38 % | 33 % | 48 % | passt weiterhin |

Reserven, falls nötig: Viterbi halbseriell (≈ −1 800 LUT), eine gemeinsame FFT für TX und RX (−500 LUT, −3 DSP),
IQ-Ringe auf 4096 (−8 BRAM), Permutations-ROM durch Rechenwerk (−6 BRAM). Ein optionaler ILA kostet zusätzlich
ca. 2–3 k LUT und 4–8 BRAM (SCHÄTZUNG) und gehört nicht in den Standard-Bitstream.

---

## 7. Zeitbudget in der PL (SCHÄTZUNG, 100 MHz, 26 562 Takte je OFDM-Symbol)

| Vorgang | Takte | Zeit | Frist |
|---|---:|---:|---|
| IFFT/FFT 64 (seriell) | ≈ 600 | 6 µs | 1 Symbol = 265,6 µs |
| S0-Metrik (FFT + 20 Produkte) alle 64 Abtastwerte | ≈ 800 | 8 µs | 64 Abtastwerte = 250 µs |
| Kanalschätzung nach S1 (CORDIC 40×, Projektor 3200 Produkte, 40 Divisionen) | ≈ 6 000 | 60 µs | bis zur ersten Daten-FFT, 68 Abtastwerte später (D04) |
| Entzerrer + Pilot-Fit je Symbol | ≈ 1 500 | 15 µs | 1 Symbol |
| Demapper je Symbol (40 Zellen × 20) | ≈ 800 | 8 µs | 1 Symbol |
| Deinterleaver + Viterbi + CRC je Datenslot (MCS 5: 2262 Schritte vor, 2262 zurück) | ≈ 9 000 | 90 µs | nächster Slot endet 15 Symbole später; Software brauchte bis 3,3 ms (D10) |
| DLCTRL dekodieren (UE) | ≈ 500 | 5 µs | DL-Slot 0 beginnt 2 Symbole später |
| Slot kodieren (TX) | ≈ 8 000 | 80 µs | < 1 Symbol vor dem ersten Zellensymbol |

Damit ist kein Block zeitkritisch; alle Rechenwerke können seriell und geteilt gebaut werden. Das Timing-Risiko liegt
ausschließlich bei 100 MHz Taktperiode (10 ns) in Multiplizierer-/CORDIC-Pfaden → durchgehend registrierte DSP-Ein-/Ausgänge.

---

## 8. Register-Map und Stream-Formate der PS/PL-Naht

Basis `0x43C0_0000`, Fenster 256 KiB, AXI4-Lite 32 bit, Little-Endian. Alle Zugriffe wortweise. `RO`/`RW`/`W1C`/`WO`.

### 8.1 Adressfenster

| Offset | Fenster | Inhalt |
|---|---|---|
| `0x00000` | REG | Steuer-/Statusregister (§8.2) |
| `0x01000` | TBL | Symboltyp-Tabelle 4 × 64 Worte (DL, DL-SF0, UL, UL-SF0) |
| `0x02000` | TXBUF | `[Parität 0/1][Slot 0…3]` je 512 Byte: Offset = Parität·0x800 + Slot·0x200; Byte 0 des Transportblocks in `[7:0]` des ersten Wortes |
| `0x03000` | USERTBL | 16 Worte: `[0] valid`, `[3:1] ul_mcs`, `[4] ctx_valid` (RO) |
| `0x04000` | CTX | Empfängerkontext lesen/schreiben (Debug, `SYNC_SRC` = SW): je Kontext 0x100: R[0…63] (Mantisse I/Q je s16 im Wort), danach θ, Δθ, Exponent, Pilot-Zustände |
| `0x08000` | FEC_IN | 4096 Softbits (u8, 4 je Wort, erstes in `[7:0]`) |
| `0x09000` | FEC_OUT | 512 Byte |
| `0x10000` | RXRING | 8192 Worte `{I[31:16], Q[15:0]}` |
| `0x18000` | TXRING | 8192 Worte `{I[31:16], Q[15:0]}` (auch Einspeise-Quelle) |

### 8.2 Register (REG)

| Offset | Name | Art | Felder |
|---|---|---|---|
| 0x000 | `ID` | RO | `0x484E4150` („HNAP“) |
| 0x004 | `VERSION` | RO | `[31:0]` Git-Kurzhash |
| 0x008 | `FEATURES` | RO | Bit je vorhandenem Block (TX, FEC, DEMAP, EQ, SYNC, LOOP, RINGE) |
| 0x00C | `SCRATCH` | RW | Testregister |
| 0x010 | `CTRL` | RW | `[0] rf_enable`, `[1] tb_run`, `[2] tx_enable`, `[3] rx_enable`, `[8] rst_tx`, `[9] rst_rx`, `[10] rst_tb`, `[11] rst_fifo` |
| 0x014 | `ROLE` | RW | `[0] role_tx` (0 = BS, 1 = UE), `[1] role_rx` |
| 0x018 | `LEVEL` | RW | `[1:0] tx_level` (0 = B0, 3 = B3), `[5:4] rx_level` (0…3), `[8] tap_b0`, `[9] tap_b1`, `[10] tap_b2`, `[12] sync_src` (0 = PL, 1 = SW), `[13] ptt_src`, `[14] fec_job_en` |
| 0x01C | `COMPAT` | RW | §5.9 |
| 0x020 | `RXSEL` | RW | `[1:0]` RX-Eingang (0 = Antenne, 1 = LB1, 2 = Einspeise-Ring, 3 = LB2), `[4] rx_fmt12` |
| 0x024 | `LOOP_DELAY` | RW | `[11:0]` Abtastwerte |
| 0x028 | `LOOP_CFO` | RW | `[31:0]` Δθ (2^32 = 2π je Abtastwert) |
| 0x02C | `LOOP_GAIN` | RW | `[3:0]` Rechtsschieben, `[15:8]` Rauschpegel |
| 0x030 | `RATE_SHIFT` | RW | `[4:0] rx_shift`, `[12:8] tx_shift` |
| 0x040 | `IRQ_STATUS` | W1C | 0 `SF_TICK`, 1 `RXQ_NE`, 2 `DLCTRL`, 3 `RACH`, 4 `SYNC_CHG`, 5 `SMP_TICK`, 6 `FEC_DONE`, 7 `ERR`, 8 `TRIG` |
| 0x044 | `IRQ_ENABLE` | RW | wie oben |
| 0x048 | `ERR_STATUS` | W1C | 0 `late_commit`, 1 `rxq_ovf`, 2 `afifo_rx_ovf`, 3 `afifo_tx_unf`, 4 `tx_sat`, 5 `ring_ovr`, 6 `lclk_stopped` |
| 0x050 | `TB_TX` | RO | `[6:0] smp`, `[13:8] sym`, `[18:16] sf`, `[31:20] frame[11:0]` – beim Lesen konsistent gelatcht |
| 0x054 | `TB_RX` | RO | wie `TB_TX`, zusätzlich über `SYNC_STATUS` gültig |
| 0x058 | `T_ABS_LO` | RO | Abtastzähler `[31:0]` (latcht `T_ABS_HI`) |
| 0x05C | `T_ABS_HI` | RO | `[15:0]` |
| 0x060 | `TB_SET_EPOCH_LO` | RW | `t_abs[31:0]` des ersten Abtastwerts von (Subframe 0, Symbol 62) der RX-Zeitbasis |
| 0x064 | `TB_SET_EPOCH_HI` | WO | `[15:0]` + Auslösen |
| 0x068 | `RX_OFFSET_SMP` | RW | s16, BS: Zusatzversatz RX gegen TX in Abtastwerten (ersetzt `DL_UL_SHIFT_COMP_BS`·68) |
| 0x06C | `UL_OFFSET_SMP` | RW | s16, UE: TX gegen RX; Nennwert −34·68 + Abgleich (ersetzt `DL_UL_SHIFT_COMP_UE`) |
| 0x070 | `TIMING_ADVANCE` | RW | `[12:0]` Abtastwerte (13 bit wie die Timing-Advance-Nachricht, `HNAP/src/mac/mac_messages.h:76-79`; im Associate-Response nur 8 bit, `:63`) |
| 0x074 | `SF_TICK_SYM` | RW | `[5:0]` TX-Symbol des Scheduler-Interrupts (Vorgabe 48) |
| 0x078 | `SMP_TICK_N` | RW | `[12:0]` Abtastwerte je `SMP_TICK` (Vorgabe 136 = 2 Symbole, wie der IIO-Puffer, D05 §5.4) |
| 0x07C | `PTT` | RW | `[11:0] lead`, `[23:12] tail`, `[24] pol`, `[25] force` |
| 0x080 | `UE_ID` | RW | `[3:0] userid`, `[4] associated`, `[10:8] mcs_dl` |
| 0x084 | `UE_RACH` | RW | `[7:0] rachuserid`, `[15:8] rach_try_cnt`, `[16] send_ra` (ein Burst im nächsten RA-Fenster) |
| 0x088 | `BS_SYNCINFO` | RW | `[7:0] rxgain`, `[15:8] txgain` (Reihenfolge Byte 0 = rxgain, `phy_bs.c:135-136`) |
| 0x08C | `UE_SYNCINFO` | RO | empfangene `bs_rxgain`, `bs_txgain`, `[16] crc_ok` |
| 0x090 | `ASSIGN_DL` | RW | 4 Nibbles DL-Slot 0…3 (BS, schreibt in Zielparität) |
| 0x094 | `ASSIGN_UL` | RW | 4 Nibbles UL-Slot 0…3 |
| 0x098 | `ASSIGN_UC` | RW | 2 Nibbles ULCTRL 0/1 |
| 0x09C | `TX_DESC` | RW | je Slot 4 bit: `[0] valid`, `[3:1] mcs` (Slots 0…3 in `[15:0]`); UE: `[16] ulctrl_valid`, `[17] ulctrl_slot`, `[31:24]` frei |
| 0x0A0 | `UE_ULCTRL` | RW | `[23:0]` 3 Byte ULCTRL inkl. CRC8 |
| 0x0A4 | `COMMIT` | WO | `[0] parity`, `[1] go` – übernimmt `ASSIGN_*`, `TX_DESC`, TXBUF der Parität atomar |
| 0x0A8 | `COMMIT_STATUS` | RO | `[0] busy`, `[1] late`, `[15:8] LATE_CNT` |
| 0x0AC | `UE_DLCTRL` | RO | `[19:0]` 5 dekodierte Nibble-Paare gekürzt auf die Auswertung: `[3:0]` DL-Slots (1 Bit je Slot: eigen), `[7:4]` DL-Broadcast, `[11:8]` UL-Slots, `[13:12]` ULCTRL, `[16] crc_ok`, `[26:24] sf` |
| 0x0B0 | `UE_DLCTRL_RAW0` | RO | Bytes 0…3 |
| 0x0B4 | `UE_DLCTRL_RAW1` | RO | Byte 4, CRC |
| 0x0B8 | `CTX_CMD` | WO | `[3:0] userid`, `[5:4]` Befehl (1 = Kontext 0 → userid binden, 2 = löschen) |
| 0x0C0 | `RXQ_LEVEL` | RO | Worte im FIFO |
| 0x0C4 | `RXQ_DATA` | RO | Lesen entnimmt ein Wort |
| 0x0C8 | `RING_WPTR` | RO | `[12:0]` Schreibzeiger RX-Ring, `[31:16] t_abs[15:0]` beim Latchen |
| 0x0CC | `RING_CTRL` | RW | `[0] freeze`, `[3:1]` Trigger, `[4] tx_ring_play`, `[5] inject_stall` |
| 0x0D0 | `TXRING_RPTR` | RO | `[12:0]` Abspielzeiger |
| 0x0D4 | `FEC_JOB` | RW | `[2:0] mcs`, `[3] ctrl_kind`, `[4] descramble`, `[5] deintlv`, `[16] start`; lesen: `[30] done`, `[31] crc_ok` |
| 0x0D8 | `TRACE_SEL` | RW | Abgriff für TRACE |
| 0x0E0 | `SYNC_STATUS` | RO | `[0] synced`, `[1] searching`, `[7:4]` Zustand, `[15:8]` S1-Versuche |
| 0x0E4 | `SYNC_CFO` | RO | s32, Δθ des Kontexts 0 |
| 0x0E8 | `SYNC_RSSI` | RO | u16, 10·log10 in 1/256 dB, bzw. Rohenergie in `[31:16]` |
| 0x0EC | `SYNC_T` | RO | `t_abs[31:0]` der letzten Akquisition |
| 0x0F0 | `LAT_LOOP` | RO | gemessene Schleifenlatenz in Abtastwerten |
| 0x100…0x13C | `CNT_*` | RO | Zähler nach §5.7 |
| 0x140 | `STAT_LCLK_HZ` | RO | gemessene `l_clk`-Frequenz |
| 0x144 | `STAT_STROBE` | RO | `[7:0]` `adc_valid`-Periode, `[15:8]` `dac_valid`-Periode in `l_clk`-Takten |

### 8.3 RXQ-Paketformat (PL → PS)

```
W0  [31:24] 0xA5   [23:20] type   [19:16] userid   [15:13] mcs   [12] crc_ok   [11:0] len
W1  [31:16] frame  [15:13] subframe  [12:11] slot  [10:8] kind   [7] parity    [6:0] flags
W2  [31:0]  cfo    (s32, Δθ in 2^-32 Umdrehungen je Abtastwert)
W3  [31:16] timing (s16, Abtastwerte; RACH: rach_timing)   [15:0] rssi
W4… Nutzdaten, ceil(len/4) Worte, Element 0 in [7:0]
```

- `type`: 0 DL-Unicast, 1 DL-Broadcast, 2 Sync-Info, 3 DLCTRL, 4 UL-Daten, 5 ULCTRL, 6 Association Request (RACH), 14 TRACE,
  15 Überlaufmarke.
- `kind`: 0 Bytes (B3, `len` = Byte inkl. CRC), 1 Softbits (B2, `len` = Anzahl u8), 2 Zellen (B1, `len` = Anzahl Zellen, je
  Zelle ein Wort `{I[31:16], Q[15:0]}` Q3.13), 3 Sync-Metriken, 4 Pilot-Fit.
- Das erste dekodierte Bit steht im MSB von Byte 0 (MSB-first wie die Referenz, D09 §8.2) – ausdrücklich festgelegt, weil die
  TETRA-Vorlage hier Kommentar und Verhalten vertauscht hatte (D08).

### 8.4 IQ-Ringe (B0)

- RX: die PL schreibt jeden 256-kHz-Abtastwert an Adresse `t_abs mod 8192`. Die Software liest bis `RING_WPTR`; der Zeitstempel
  eines Wortes folgt aus der Adresse. `SMP_TICK` weckt die Software alle 136 Abtastwerte (531 µs).
- TX: die Software schreibt Abtastwerte für den Zeitpunkt `t` an Adresse `t mod 8192`; die PL spielt Adresse `t_abs mod 8192`
  aus und nullt sie danach (kein Wiederholen alter Daten bei verspäteter Software). Der Vorlauf ist frei wählbar
  (Vorgabe 4 × 136 Abtastwerte wie `KERNEL_BUF_TX`, `pluto.h:32`).
- TX-Wortformat = die int16-Werte, die `pluto.c:219-220` heute berechnet; RX mit `rx_fmt12` = Werte, die `pluto.c:264` erwartet.

---

## 9. Linux- und Userspace-Anbindung

### 9.1 System

- Boot-Abbild, FSBL, Kernel und DT stammen vom openwifi-LibreSDR-Abbild (PS-Parameter wirken nur über den FSBL, D07 Risiken);
  Bitstrom wird zur Laufzeit über den FPGA-Manager geladen, danach `ad9361` und `cf_axi_adc` neu binden
  (`load_fpga_img.sh:36-83`; D07 §7.3). Zweifach-Laden ist empirisch nötig, Ursache **OFFEN** (D07 O11).
- DT: openwifi-Knoten entfernen, ein Knoten `hnap@43c00000` mit `compatible = "generic-uio"`, `reg = <0x43c00000 0x40000>`,
  Interrupt SPI 29 (IRQ_F2P[0] bei `DIRECT`, D07 §6). Ob `generic-uio` ohne Bootargument bindet: **OFFEN** (D07 O4);
  Rückfall für P0: `/dev/mem` + Abfragen von `IRQ_STATUS`.
- AD9361: Treiber unverändert. Hochlaufskript `hnap_rf_init.sh`: FIR laden (vor der Rate, D07 §5.5), 2 048 000 S/s, LO,
  Bandbreite, dann IP-Register prüfen/setzen: `dac_data_sel = 2` in `0x79024418`/`0x79024458`, RATE = 3 in `0x7902404C`,
  Kanalregister `0x251`, optional DAC-Sync (D07 §9.4). Erst danach `CTRL.rf_enable`.
- Die Gain-/LO-Funktionen aus `pluto.c` (libiio-Attribute, `pluto.c:184-200,424-471`) werden mit lokalem IIO-Kontext
  weiterverwendet; nur der Pufferteil entfällt.

### 9.2 Andocken des bestehenden HNAP-C-Codes

| Stufe | Neue Datei(en) | Was ersetzt wird | MAC-/PHY-Quellen |
|---|---|---|---|
| B0 (Phase 1) | `sw/platform/platform_libresdr.c` | `pluto.c`-Pufferpfad hinter `struct platform_s` (`HNAP/src/platform/platform.h:53-61`): `platform_rx` = auf `SMP_TICK` warten, 136 Worte aus dem RX-Ring; `platform_tx_prep`/`platform_tx_push` = in den TX-Ring schreiben; `ptt_set_tx/rx` = `PTT.force` | unverändert (`phy_bs.c`, `phy_ue.c`, Runtime); nur `DL_UL_SHIFT_COMP_*` per `-D` neu gesetzt |
| FEC-Job (Phase 3) | `sw/phy/fec_pl.c` | `fec_decode_soft` per Linker-`--wrap` (dieselbe Technik wie der Vektor-Harness, D09 §7.1) | unverändert |
| B3-TX (Phase 2) | `sw/phy/phy_pl_bs.c`, `phy_pl_ue.c` (TX-Teil) | `phy_map_dlslot`, `phy_map_dlctrl`, `phy_assign_dlctrl_dd/ud/uc` (`HNAP/src/phy/phy_bs.h:78-82`), `phy_map_ulslot`, `phy_map_ulctrl` → Bytes nach TXBUF, Register, `COMMIT`; `phy_*_write_symbol` entfällt | MAC unverändert; gleiche Funktionssignaturen |
| B3-RX (Phase 4–6) | dieselben Dateien (RX-Teil), `sw/runtime/basestation_pl.c`, `client_pl.c` | ein Ereignis-Thread liest `/dev/uioN`: `SF_TICK` → `mac_bs_run_scheduler`; `RXQ_NE` → Deskriptor lesen → `mac_bs_rx_channel` / `mac_ue_rx_channel` / `mac_bs_add_new_ue` (mit `CTX_CMD` statt `ofdmframesync`-Zeiger); `DLCTRL` → `mac_ue_set_assignments` + `mac_ue_run_scheduler` | MAC: `ofdmframesync fs` in `user_s` (`mac_bs.h:36`) wird zum Kontextindex – einzige nötige MAC-Änderung; RX-/TX-/Slot-Threads entfallen |

Die Thread-Fristen von 530 µs (`HNAP/src/runtime/basestation.c:201`, `client.c:194`) entfallen ab B3; es bleiben die Millisekunden-Fristen aus
§2.3. Ein PREEMPT-RT-Kernel ist dann nicht mehr Voraussetzung (für Phase 1 dagegen schon – siehe Risiko R3).

AGC und TX-Leistungsregel bleiben in der Runtime (`client.c:142-153`); sie lesen `SYNC_RSSI` statt `phy->rssi`. Die PL
berechnet den Wert wie die Referenz aus dem Detektionsfenster (D04) – inklusive deren bekannter Verfälschung bis −6,4 dB, bis
eine Verbesserung beschlossen ist.

---

## 10. BS- und UE-Rolle: ein Bitstream

Gemeinsam sind alle Rechenwerke: Sendekette, FFT, Synchronizer (derselbe `ofdmframesync`-Algorithmus sucht am UE die
DL-Präambel und an der BS den RACH-Burst), Entzerrer, Demapper, Decoder. Rollenabhängig sind nur:

| Punkt | BS | UE |
|---|---|---|
| Zeitbasis | TX frei, RX nachgeführt um 34 Symbole + Abgleich | RX aus Sync, TX = RX + Versatz − TA |
| Symboltabelle TX/RX | DL / UL | UL / DL |
| Pilot-PN | TX fortlaufend je Frame; RX je Pilot-Symbol neu | TX je Pilot-Symbol neu; RX Reset bei Sync |
| Suchfenster | Subframe 0 ab RX-Symbol 48 (`phy_bs.c:567-576`) | Subframe 0, Symbole 48…61 (D03) bzw. dauernd, solange nicht synchron |
| Kontexte | bis 14 Nutzer + RACH | nur Kontext 0 |
| DLCTRL | erzeugen | dekodieren und auswerten |
| PTT | aus | an |

Mehrkosten des gemeinsamen Bitstreams gegenüber einem reinen UE-Bitstream: 15 zusätzliche Kontexte (≈ 1 BRAM) und etwas
Steuerlogik. Dafür: ein Build, ein Testobjekt, und der gekreuzte Selbsttest (§5.7) prüft beide Richtungen in einem Gerät.

---

## 11. Verifikationsstrategie

### 11.1 Grundsätze

- Jede Testbench prüft selbst und endet mit Exit-Code ≠ 0 bei Fehler (nicht per Textsuche; Lehre aus der TETRA-Methodik, D08).
- **Bitgenaue Zone:** Vergleich exakt. **Toleranzzone:** Kriterium steht vorab in der Testbench (unten), es wird nie
  nachträglich ans RTL angepasst.
- Vektorquelle ist ausschließlich `REF/vectors/` (238 Dateien, SHA256SUMS; D09 §8) bzw. neu erzeugte Sätze aus `hnap_vecdump`.
  Das unabhängige Python-Modell `REF/harness/check_vectors.py` ist das Golden-Model der Sendekette (D09 §9.2).
- Simulatoren: iverilog (Modultests), verilator (Kette, Co-Simulation). Kein Xilinx-Primitiv in den geprüften Modulen.

### 11.2 Stufen

| Stufe | Gegenstand | Referenz | Kriterium |
|---|---|---|---|
| V1 | `hnap_crc`, Scrambler, `hnap_chan_enc`, `hnap_intlv`, `hnap_mapper`, Pilot-PN, S0/S1-ROM | Vektorstufen s0…s6, `tables/` | exakt |
| V1 | `hnap_fft64`, `hnap_cp_scale` | s6 → s7 (I16) | ±1 LSB (D09 §9.4) |
| V1 | `hnap_viterbi`, `hnap_deintlv`, `hnap_depunct` | Softbit-/Byte-Paare der `loop_*`-Sätze; zusätzlich verrauschte Blöcke aus `fec_decode_soft` (SSE2-Build) und dem skalaren Modell `fpga/scratch/04_verify/v3_liquid.c` | exakt (Bytes) |
| V1 | `hnap_demap` | 400 000 Punkte je Modulation aus der Bibliothek (Verfahren wie D04) | ±1 LSB; Positionen der letzten Zelle maskiert (D01) |
| V1 | `hnap_rate_rx/tx` | Python-FIR mit denselben Koeffizienten | exakt |
| V2 | TX-Kette komplett, BS und UE | `dl_mix`, `dl_mcs0…6`, `ul_mix`, `ul_rach` | s6 exakt, s7 ±1 LSB |
| V2 | RX-Backend ab B1/B2 | RX-Dateien des Loopbacks (D09 §8.4) | Bytes exakt, CRC |
| V3 | `hnap_fx` (Festkomma-C-Modell des RX-Frontends) gegen Float-Referenz | `hnap_vecdump loop`, `test_mac` mit Kanal, `test_cfo_estimation` | Sync-Zeitpunkt exakt (Abtastindex), Grob-CFO ±5 Hz rauschfrei, EVM der entzerrten Zellen ≤ −35 dB rauschfrei, CRC-Erfolg identisch, BER-Kurve innerhalb 0,5 dB (Schwellen ENTWURF, in P4 zu bestätigen) |
| V3 | RX-Frontend-HDL gegen `hnap_fx` | dieselben Eingangsvektoren (I12) | exakt |
| V4 | HDL↔HDL: BS-`hnap_top` ↔ UE-`hnap_top` in verilator, Kanalmodell (Verzögerung, CFO, AWGN, 18-Tap-Mehrweg wie `platform_simulation.c:129-168`) | – | Sync, Assoziation über Register-Stimuli, alle MCS CRC-fehlerfrei bei hohem SNR; Timing-Advance ≠ 0 geübt (fehlt in den Referenzvektoren, D09 §11) |
| V5 | HDL↔C: verilator-Modell als PHY einer Seite in einer `test_mac`-artigen Schleife (`phy_pl_*.c` über simuliertes AXI), Gegenseite = unveränderte C-Referenz | `test_mac` | Assoziation, UL/DL-Daten ohne CRC-Fehler in beiden Rollen |
| V6 | Gerät: Einspeise-Betrieb mit „angehaltener Zeit“ | s7-Vektoren in den Einspeise-Ring, RXQ zurücklesen | Bytes exakt wie V2 – identisches Prüfskript für Simulation und Hardware |
| V7 | Gerät: LB1/LB2/LB4, gekreuzte Rollen | – | CRC-Zähler, `LAT_LOOP` stabil ±1 Abtastwert über 100 Neustarts |
| V8 | Gerät: Schattenbetrieb | PL (B3) und Software (B0) auf denselben Abtastwerten | gleiche CRC-Entscheidung je Kanal; Abweichungsquote protokolliert |
| V9 | Luft/Kabel gegen Original-Pluto (v1.0.0) | – | Assoziation, Ping, iperf je MCS |

Nichtdeterminismus der Referenz wird an der Quelle ausgeschaltet, nicht in der HDL nachgebildet: `rand()`-Füllbytes werden
als Vektorbytes übernommen (die PL sieht nur fertige Kanalbytes), uninitialisierte Softbits per `M_PERTURB` = 127
(D09 §7.3), `test_mac`-Puffer im Harness initialisiert (D05 Risiken).

---

## 12. Phasenplan

Jede Phase endet mit einem Bitstream, der die vorigen Fähigkeiten behält (Rückfall-Schalter), und mit einem Abnahmeprotokoll.

| Phase | Inhalt | Läuft danach auf Hardware | Abnahmekriterien | Klärt |
|---|---|---|---|---|
| **P0 Gerüst** | Minimal-BD (PS7 + `axi_ad9361` + `hnap_top` mit REG, `hnap_afifo`, Testton-NCO, Zählern, `STAT_*`), XDC, Build-Skripte, `hnap_rf_init.sh`, UIO | Registerzugriff, Interrupt, AD9361 auf 2,048 MS/s | Timing erfüllt; `STAT_LCLK_HZ` = 8 192 000 ± 100 ppm; `adc_valid`/`dac_valid`-Periode = 4; Testton (NCO von `hnap_loop` als TX-Quelle über `hnap_afifo`) am Spektrumanalysator bzw. im RX-Zähler eines zweiten Geräts; `report_utilization` der ADI-IP liegt vor | D07 O1, O3–O5, O9, O13; Bauform; CLG400 |
| **P1 Abtast-Naht (B0)** | `hnap_afifo`, `hnap_rate_rx/tx`, `hnap_timebase`, `hnap_ptt`, IQ-Ringe, `hnap_loop`, `platform_libresdr.c` | **unverändertes HNAP-Software-Modem** (BS oder UE) auf dem LibreSDR; IQ-Mitschnitt/-Einspeisung | LB2 fehlerfrei (Ring-Vergleich exakt bis auf Filter); Software-BS und Software-UE (zweites Gerät oder Pluto) assoziieren und pingen bei MCS 0; `DL_UL_SHIFT_COMP`-Ersatzwerte gemessen und dokumentiert; EVM je Träger inkl. Bin 0 aus Mitschnitt | Latenzen (D02/D03 Offen), DC-Träger (D01 Offen), Pegel/FIR-Skalierung (D07 O8), Oszillatorgenauigkeit (D10 Offen), PTT-Stift (O6) |
| **P2 Sender (B3-TX)** | komplette Sendekette, `hnap_symtab`, `hnap_tx_ctrl`, TXBUF/`COMMIT`, `phy_pl_*` TX-Teil | PL-Downlink der BS bzw. PL-Uplink des UE; Empfang weiter in Software | V1/V2-TX bestanden; V6: ausgespielte Abtastwerte (über LB1 in den RX-Ring) = s7 ±1 LSB; ein Software-/Pluto-UE synchronisiert auf die PL-BS und dekodiert DLCTRL + Broadcast; `LATE_CNT` = 0 über 1 h | Pilot-PN-Lauf über den Frame, DL-Versatz, Nibble-Lage on-air |
| **P3 FEC-Coprozessor** | `hnap_deintlv`, `hnap_depunct`, `hnap_viterbi`, `hnap_descr_crc`, `hnap_fec_job`, `fec_pl.c` | Software-PHY mit PL-Viterbi; MCS 5 wird rechenzeitlich tragbar (D10: Viterbi ist der Engpass) | V1-Decoder exakt (alle MCS, ≥ 10 000 verrauschte Blöcke); am Gerät: PL-Bytes = Software-Bytes im Parallellauf über 10^5 Slots | Viterbi-Variante SSE2 ↔ NEON am ARM (D01 Offen): Parallellauf auf dem Zynq vergleicht PL gegen libfec-NEON |
| **P4 RX-Datenpfad UE (B1…B3)** | `hnap_fx`-Modell, `hnap_fft64` (RX), `hnap_nco_mix`, `hnap_eq_track`, `hnap_demap`, `hnap_rx_ctrl`, RXQ; Sync noch wahlweise aus Software (`SYNC_SRC` = SW) | UE-Downlink-Empfang in der PL, Schattenbetrieb | V3 bestanden; V8: gleiche CRC-Entscheidungen wie die Software auf ≥ 99,9 % der Kanäle bei Kabelverbindung, alle MCS | Arbeitspunkt des Demappers (D01 Offen), Festkomma-Breiten |
| **P5 Sync + Kanalschätzung** | `hnap_sync`, `hnap_chest`, `hnap_cordic`, `hnap_div`; `SYNC_SRC` = PL | UE vollständig in der PL (B3 beide Richtungen), `client_pl` | V3-Sync: Detektionsindex wie Referenz in den 990 rauschfreien Fällen der Art D04; V4/V5 bestanden; am Gerät: Sync-Quote ≥ Software über 10 000 Frames; Fangbereich ±1,6 kHz nachgewiesen (D04) | Verhalten bei Mehrweg/Drift (D03 Offen) |
| **P6 BS-Empfang** | `hnap_rx_ctx` (16 Kontexte), RACH-Suche, `CTX_CMD`, `basestation_pl` | BS vollständig in der PL | V4/V5 in BS-Rolle; gekreuzter Selbsttest UE-TX → BS-RX; RACH-Zeitmessung = eingestellte `LOOP_DELAY` ±1 für 0…300 Abtastwerte; 2 UEs gleichzeitig | Kontextwechsel je Symbol, TA-Kette |
| **P7 Abnahme und Härtung** | Dauerlauf, V9 gegen Pluto, Durchsatz je MCS, Aufräumen (ROM → Rechenwerk, gemeinsame FFT), optionale Verbesserungen hinter `COMPAT`-Bits (TA-Nachführung, v2.0.0-Tabelle) | Produktiv-Bitstream | iperf-Durchsatz ≥ Pluto-Werte 86/130/184/284/284/434/380 kbps (D10) bei Kabel; 24 h ohne `ERR_STATUS`; MCS 5 ohne Fehlerboden (D09 §5.5) | – |

Reihenfolge-Begründung: P1 löst die Board- und Latenzrisiken mit null PHY-HDL; P2 und P3 sind vollständig bitgenau prüfbar
und liefern sofort Nutzen (stabiler Sender, Viterbi-Entlastung); die schwer prüfbaren Float-Blöcke (P4/P5) kommen, wenn
Mitschnitt, Einspeisung, Schattenbetrieb und `hnap_fx` als Werkzeuge bereitstehen. UE-RX vor BS-RX, weil der Downlink
dauernd Piloten trägt und nur einen Kontext braucht.

Aufwand (SCHÄTZUNG, Personentage einer geübten Person): P0 5, P1 10, P2 12, P3 8, P4 18, P5 15, P6 10, P7 10 – zusammen ≈ 88.

---

## 13. Risiken und Gegenmaßnahmen

| Nr. | Risiko | Wirkung | Gegenmaßnahme im Entwurf |
|---|---|---|---|
| R1 | `l_clk` = 8,192 MHz besteht `dig_tune` nicht oder die Strobe-Periode weicht ab (D07 O1) | kein Abtaststrom | P0 misst es als erstes; Ausweichrate R = 16 (16,384 MHz) – `hnap_rate` ist in R parametrierbar, PHY unberührt |
| R2 | Bauform/Speedgrade/Chip (CLG400, −1, AD9361 oder AD9363) anders als angenommen (D07 O9, O12) | Build unbrauchbar | P0; Projekt-Part als eine Variable im Build-Skript |
| R3 | Phase 1 scheitert an Linux-Echtzeit (Pluto braucht PREEMPT-RT + isolierten Kern, D10; Board-Kernel unbekannt, D07 O3) | kein Software-Modem on-air | Zeitgestempelte Ringe statt Pufferkette mildern Jitter; scheitert es dennoch, bleibt P1 als Mitschnitt-/Einspeise-Stufe gültig und der On-Air-Meilenstein verschiebt sich auf P2 (Sender) bzw. P5 |
| R4 | Latenz-/Versatzwerte falsch → UL im falschen Fenster (D03, D10) | keine Assoziation mit Pluto | `LAT_LOOP`-Messung, Register in Abtastwerten, Abgleich in P1 gegen ein Original-Gerät; ohne Pluto-Gegenstelle bleibt der Mischbetrieb **OFFEN** |
| R5 | Festkomma-Frontend schlechter als Float (Sync-Quote, EVM bei 256QAM) | Durchsatzverlust | `hnap_fx` vorab mit BER-Kurven; großzügige Breiten (s24/s18); Schattenbetrieb am Gerät; Rückfall `RX_LEVEL`/`SYNC_SRC` |
| R6 | Viterbi-HDL nicht byteidentisch zur ARM-Referenz (NEON ungeprüft, D01) | Vergleich unklar | P3-Parallellauf auf dem Zynq; Golden-Model ist das skalare C-Modell (D04) |
| R7 | DC-Träger (Bin 0) durch LO-Leck/DC-Offset gestört (D01, D10) | BER-Boden | P1-Messung EVM je Träger; AD9361-DC-Tracking-Einstellungen sind Software; notfalls MCS-Grenze dokumentieren – das Protokoll lässt sich nicht ändern, ohne die Kompatibilität zu verlieren |
| R8 | FIR-Skalierung/Pegel anders als beim Pluto (D07 O8) | AGC-Arbeitspunkt verschoben, TX-Leistung | `RATE_SHIFT`-Register; Pegelvergleich gegen Pluto-Mitschnitt in P1 |
| R9 | Falscher Referenzstand (v1.0.0 gegen v2.0.0-rc1, D10) | on-air inkompatibel | Symboltabelle ladbar; Entscheidung vor P7 |
| R10 | 100-MHz-Timing in DSP-Pfaden | Timing-Fehler | alle Rechenwerke seriell mit Registerstufen; notfalls FCLK0 auf 50 MHz (195 Takte je Abtastwert genügen laut §7) |
| R11 | Software kommt zu spät (`COMMIT`) | leere Slots | `LATE_CNT` sichtbar; BS-Tick-Symbol einstellbar; UE hat 8 ms |
| R12 | Lizenz: ADI-IP (GPLv2/ADI-BSD), Tabellen aus liquid (MIT)/libfec (LGPL), Board-Dateien aus AGPL-Repo (D06 §7, D07 §11) | Weitergabe eingeschränkt | nichts aus openofdm_tx/openwifi kopieren; Top/XDC neu schreiben; Lizenz des HNAP-FPGA-Teils ist Projektentscheidung – **OFFEN** |
| R13 | ADI-Kanalregister falsch (kein Sign-Extend, `dac_data_sel` ≠ 2; D08) | RX-Werte vorzeichenlos, Sender stumm | `hnap_rf_init.sh` setzt und liest zurück; `hnap_afifo`-Eingang nutzt nur die 12 Datenbits und erweitert selbst |
| R14 | Abhängigkeit von der paketierten ADI-Bibliothek im nur lesbaren openwifi-Baum (D07 Risiken) | Build bricht | Skript prüft `component.xml` und bricht ab; nichts dort schreiben |
| R15 | Ringe/Rückfallpfade bleiben als Dauerlast | BRAM, Komplexität | `FEATURES`-gesteuerte Generics; im Produktiv-Build abschaltbar |

---

## 14. Offene Punkte (gesammelt)

1. Gehäuse/Speedgrade/Transceiver-Typ des vorhandenen Geräts (D07 O9, O12; D08).
2. Besteht `dig_tune` bei 8,192 MHz `DATA_CLK`, pulst `adc_valid_i0` im 4er-Takt (D07 O1)?
3. Kernel-/Treiberstand des Boards, `generic-uio`-Bindung, RT-Fähigkeit (D07 O3, O4).
4. Setzt der Board-Treiber RATE = 3 und DAC-Sync (D07 O5/O15)?
5. `create_clock`-Periode für `rx_clk_in_p` (4 ns Vorschlag) und ob die ADI-IP damit auf dem −1-Baustein Timing schafft.
6. PTT-Stift am LibreSDR (D07 O6).
7. Ausgangsskalierung der Pluto-FIR-Stufen und damit `RATE_SHIFT` (D07 O8, D05 Offen).
8. Ersatzwerte für `DL_UL_SHIFT_COMP_BS/UE` in Abtastwerten; Zusammensetzung des Timing-Advance beim Pluto (D05 Offen).
9. Gibt es Original-Pluto-Gegenstellen für V9, und mit welchem Firmware-Stand (D10 Offen)?
10. Nachbilden oder Korrigieren der Referenzeigenheiten endgültig festlegen (Vorgaben in §5.9).
11. Schwellen der Toleranzprüfung V3 (EVM, CFO, BER-Abstand) – Vorschlagswerte, in P4 mit `hnap_fx` zu bestätigen.
12. Verfügbarkeit des AD9361-internen Loopbacks im Board-Kernel (LB3).
13. Ressourcen der ADI-IP und Bauteilgrenzen (erstes `report_utilization`).
14. Lizenz des HNAP-FPGA-Teils und Einordnung übernommener Tabellen (D01, D04, D06 Offen).
15. Andere Träger-Allokationen als `phy_config_default_64` werden nicht unterstützt (ROMs, TBS, Interleaver hängen daran,
    D01 Offen) – Bestätigung durch den Nutzer.

---

## 15. Verzeichnisstruktur (Vorschlag, alles unter `/home/kevin/claude-ralph/hnap/fpga/`)

```
rtl/          hnap_top.v und Module aus §5; rtl/rom/*.hex (aus ref/vectors/tables erzeugt)
board/        hnap_board_top.v, constraints/libresdr_hnap.xdc, scripts/create_bd.tcl, build_hw.tcl
model/        hnap_fx/ (Festkomma-C-Modell), py/ (Golden-Modelle, ROM-Generatoren)
tb/           unit/ (iverilog), chain/ und cosim/ (verilator), run_all.sh (Exit-Code = Fehlerzahl)
sw/           platform/platform_libresdr.c, phy/phy_pl_bs.c, phy_pl_ue.c, fec_pl.c, runtime/*_pl.c, tools/ (hnapctl, iqcap, iqplay)
ref/          vorhanden: C-Referenz, Harness, Vektoren
docs/         Spec-Dokumente 01…10, dieser Entwurf
```
