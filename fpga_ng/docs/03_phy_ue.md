# 03 – Client-PHY (`phy_ue`) des HNAP4PlutoSDR: vollständige Analyse für die HDL-Portierung

Stand der Quelle: HNAP4PlutoSDR `8c70b68`, Submodul liquid-dsp `a255462` (HNAP-Fork, enthält
`ofdmframesync_find_data_start`, `*_execute_nopilot`, `*_reset_soft`, `*_set_cfo`), libfec `b870f83`.

Methode: Code-Lektüre (statische Analyse) der Erstfassung, danach **adversariale Gegenprüfung**
aller Aussagen am Quelltext plus Nachrechnen/Simulation gegen die gebaute C-Referenz
(`fpga/ref/prefix`, x86-64, Variante „portable"; Prüfprogramme in `fpga/scratch/03_check/`:
`tables.c`, `crc_model.c`, `sync_sim.c`, Bau mit `build.sh`). Mit **[gemessen]** markierte Aussagen
stammen aus diesen Läufen. Stellen, die weiterhin nicht belegt sind, sind mit **OFFEN** markiert.
Das Ergebnis der Prüfung steht im Abschnitt „Verifikationsprotokoll" am Ende.

Lizenzlage der betrachteten Quellen (für eine spätere Ableitung von HDL/Tabellen): HNAP4PlutoSDR
steht unter LGPL Version 3.0 (Dateikopf `ue.c:7-8`, `LICENSE:1-2`), liquid-dsp unter MIT-Lizenz
(`liquid-dsp/LICENSE`, Dateikopf `fsync.c:2-10`), libfec unter LGPL (`libfec/README:3-5`,
`libfec/lesser.txt`). Eine juristische Bewertung, ob eine HDL-Nachimplementierung ein
abgeleitetes Werk ist, ist **OFFEN** (nicht Gegenstand dieser Analyse).

## 0. Datei-Kürzel für Belegstellen

Alle Pfade relativ zu `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`.

| Kürzel | Datei |
|---|---|
| `ue.c` / `ue.h` | `src/phy/phy_ue.c` / `src/phy/phy_ue.h` |
| `common.c` / `common.h` | `src/phy/phy_common.c` / `src/phy/phy_common.h` |
| `config.c` / `config.h` | `src/phy/phy_config.c` / `src/phy/phy_config.h` |
| `bs.c` | `src/phy/phy_bs.c` (nur zum Gegenprüfen der DL-Struktur) |
| `client.c` | `src/runtime/client.c` |
| `calib.c` | `src/runtime/client-calib.c` |
| `cfotest.c` | `src/runtime/test_cfo_estimation.c` |
| `test_mac.c` | `src/runtime/test_mac.c` |
| `mac_ue.c`, `mac_channels.c`, `mac_config.h` | `src/mac/…` |
| `pluto.c`, `pluto.h`, `pluto_gpio.c`, `platform_simulation.c` | `src/platform/…` |
| `fsync.c` | `liquid-dsp/src/multichannel/src/ofdmframesync.c` |
| `fgen.c` | `liquid-dsp/src/multichannel/src/ofdmframegen.c` |
| `fcommon.c` | `liquid-dsp/src/multichannel/src/ofdmframe.common.c` |
| `nco.c` | `liquid-dsp/src/nco/src/nco.c` |
| `window.c` | `liquid-dsp/src/buffer/src/window.c` |
| `msequence.c` | `liquid-dsp/src/sequence/src/msequence.c` |
| `poly.c` | `liquid-dsp/src/math/src/poly.common.c` |
| `modem_common.c`, `modem_qpsk.c`, `modem_qam.c` | `liquid-dsp/src/modem/src/…` |
| `fec.c`, `fec_conv.c`, `fec_conv_poly.c`, `fec_conv_punctured.c`, `fec_conv_pmatrix.c`, `crc.c`, `interleaver.c` | `liquid-dsp/src/fec/src/…` |
| `viterbi27_port.c` | `libfec/viterbi27_port.c` |
| `scramble.c` | `liquid-dsp/src/random/src/scramble.c` |
| `pack_bytes.c` | `liquid-dsp/src/utility/src/pack_bytes.c` |
| `liquid.internal.h`, `liquid.h` | `liquid-dsp/include/…` |

---

## 1. Parameter und Rahmenstruktur (aus Sicht des Clients)

### 1.1 Grundparameter (Default `phy_config_default_64()`)

| Größe | Wert | Beleg |
|---|---|---|
| `nfft` (M) | 64 | `config.h:36`, `config.c:98` |
| `cp_len` | 4 | `config.h:37`, `config.c:99` |
| `samplerate` | 256000 Hz | `config.h:38`, `config.c:100` |
| OFDM-Symbol | 68 Samples = 265,625 µs | `nfft+cp_len`, z. B. `ue.c:586` |
| `SUBFRAME_LEN` | 64 Symbole = 4352 Samples = 17 ms | `config.h:45` |
| `FRAME_LEN` | 8 Subframes = 34816 Samples = 136 ms | `config.h:48` |
| `SLOT_LEN` / `NUM_SLOT` / `SLOT_GUARD_INTERVAL` | 14 / 4 / 1 | `config.h:41-43` |
| `NUM_ULCTRL_SLOT` | 2 | `config.h:44` |
| `DLCTRL_LEN` / `SYNC_SYMBOLS` | 2 / 4 | `config.h:46-47` |
| `DL_UL_SHIFT` | 34 Symbole | `config.h:49` |
| `DL_UL_SHIFT_COMP_BS` / `_UE` | 9 / 8 (Hardware), 0 / 0 (`USE_SIM`) | `config.h:64-71` |
| `coarse_cfo_filt_param` | 0,8 – als `double` gespeichert, aber aus der float-Konstante `0.8f` initialisiert, also exakt 0,800000011920929 (`1 − p` = 0,19999998807907104 **[gemessen]**) | `config.h:53,96`, `config.c:129` |
| `agc_rssi_filt_param` / `agc_change_threshold` / `agc_desired_rssi` | 0,25 / 3 dB / −15 dB | `config.h:56-58`, `config.c:130-132` |
| DL-LO / UL-LO | 439,7 MHz / 434,9 MHz (FDD) | `config.h:32-33` |

Subträger-Belegung (`subcarrier_alloc`, Index = FFT-Bin 0…63, Bin 0 = DC; `config.c:104-121`,
identisch in `config.txt:21-24`):

- `OFDMFRAME_SCTYPE_DATA` (=2): Bins 0…19 und 44…63, außer den Pilot-Bins. **Bin 0 (DC) ist ein Datenträger.**
- `OFDMFRAME_SCTYPE_PILOT` (=1): Bins 2, 7, 12, 17 und 61, 56, 51, 46.
- `OFDMFRAME_SCTYPE_NULL` (=0): Bins 20…43.
- `num_data_sc = 32`, `num_pilot_sc = 8` (`config.c:122-123`); Typ-Konstanten `liquid.h:7573-7575`.

Pilot-Symbolmuster je Slot (`pilot_symbols[14]`): Positionen 0,2,4,…,12 = 1 (Symbol mit Piloten),
ungerade = 0 (`config.c:125-127`; dort wird die Konstante `DATA`=1 aus dem enum `{NOT_USED, DATA,
PTT_UP, PTT_DOWN}` (`config.h:74`) als „Pilot" zweckentfremdet, numerisch gleich `PILOT`=1 aus
`common.h:50`). `pilot_symbols_per_slot = 7` (`config.c:124`).

Hinweis Konfig-Datei: `phy_config_load_file()` zählt beim Parsen von `pilot_symbols` fälschlich
`num_data_sc++` statt `pilot_symbols_per_slot` (`config.c:80-84`); mit der ausgelieferten
`config.txt` (`pilot_symbols = []`, `config.txt:28`) wird der Zweig nicht betreten (`config.c:76`).
Für die HDL gilt daher die Default-Tabelle.

### 1.2 Pilot-Symboltabellen (`gen_pilot_symbols(common, is_bs=0)`)

Aufruf im Client: `ue.c:42-46`. `USE_ROBUST_PILOT` ist nirgends definiert (Grep über `src/` und
`CMakeLists.txt` findet nur die `#if`-Stellen `ue.c:42`, `bs.c:46`), die Funktionen
`gen_pilot_symbols_robust*` sind nur deklariert (`common.h:110-111`), nicht implementiert. Aktiv ist
also immer `gen_pilot_symbols` (`common.c:193-233`).

Für den Client gilt `pilot_symbols_rx` = DL-Tabelle, `pilot_symbols_tx` = UL-Tabelle (`common.c:205-208`).

**DL (`pilot_symbols_rx`)** – `common.c:211-221`: Symbole 0,1 (DLCTRL) = PILOT; Slot-Muster ab
`slot_start = DLCTRL_LEN + SLOT_GUARD_INTERVAL + slot_nr*15` = 3, 18, 33, 48:

```
PILOT-Symbole DL: 0 1 | 3 5 7 9 11 13 15 | 18 20 22 24 26 28 30 | 33 35 37 39 41 43 45 | 48 50 52 54 56 58 60
```

**UL (`pilot_symbols_tx`)** – `common.c:225-232`: Slot-Muster ab 0, 15, 34, 49; ULCTRL-Symbole 30 und 32:

```
PILOT-Symbole UL: 0 2 4 6 8 10 12 | 15 17 19 21 23 25 27 | 30 | 32 | 34 36 38 40 42 44 46 | 49 51 53 55 57 59 61
```

### 1.3 DL-Subframe aus Sicht des Clients (Symbolindex 0…63)

| Symbole | Inhalt | Beleg |
|---|---|---|
| 0–1 | DLCTRL (MCS 0, mit Piloten) | `bs.c:257`, `ue.c:194`, `ue.c:364` |
| 2 | leer (ohne Piloten, Nullsymbol) | folgt aus Tabelle 1.2 + `bs.c:539-543` |
| 3 | **nur Piloten** (Pilot-Flag gesetzt, keine Daten gemappt) | Tabelle 1.2, `bs.c:539-540` |
| 4–17 | DL-Datenslot 0 | `first_symb = DLCTRL_LEN+2+15*slot`, `last_symb = …-2`: `ue.c:272-273`, `bs.c:212-213` |
| 18 | nur Piloten | Tabelle 1.2 |
| 19–32 | DL-Datenslot 1 | wie oben |
| 33 | nur Piloten | |
| 34–47 | DL-Datenslot 2 | |
| 48 | nur Piloten | |
| 49–62 | DL-Datenslot 3 (nur Subframe ≠ 0) | `ue.c:398-412` |
| 63 | leer | |
| **Subframe 0:** 59, 60, 61, 62 | S0a, S0b, S1, Sync-Info-Symbol | `bs.c:530-538` (`SUBFRAME_LEN-1-SYNC_SYMBOLS` = 59) |

**Wichtige Inkonsistenz (bit-genau nachzubilden):** Das Pilotmuster ist um ein Symbol gegenüber den
Datenslots verschoben (Muster beginnt bei 3, Daten bei 4). Ein DL-Datenslot enthält deshalb
**6 Pilot-Symbole und 8 Symbole ohne Piloten** (Slot 0: Piloten in 5,7,9,11,13,15), das
„Guard"-Symbol davor (3/18/33/48) trägt Piloten ohne Daten. Die Kapazität eines DL-Slots ist
8·40 + 6·32 = 512 QAM-Symbole, `get_tbs_size()` rechnet aber mit 7·40 + 7·32 = 504
(`common.c:122`). `phy_mod()` bricht nach 504 Symbolen ab (`common.c:160-162`); im letzten
Slotsymbol (Offset 13, ohne Piloten) werden nur die ersten 32 Nicht-Null-Träger in Bin-Reihenfolge
belegt (Bins 0…19, 44…55), Bins 56…63 bleiben 0. Im UL passt das Muster (7 + 7 Symbole, Kapazität
exakt 504, siehe 1.2).

In Subframe 0 belegt der BS-MAC den DL-Slot 3 nicht (`src/mac/mac_bs.c:525-526`).

### 1.4 UL-Subframe (Sendeseite des Clients)

| Symbole | Inhalt | Beleg |
|---|---|---|
| 0–13 | UL-Datenslot 0 | `ue.c:679-680` |
| 14 | Guard / PTT | |
| 15–28 | UL-Datenslot 1 | |
| 29 | Guard / PTT | |
| 30 | ULCTRL-Slot 0 (1 Symbol, mit Piloten) | `ue.c:628` (`2*(SLOT_LEN+1) + 2*slot_nr`) |
| 31 | Guard / PTT | |
| 32 | ULCTRL-Slot 1 | |
| 33 | Guard / PTT | |
| 34–47 | UL-Datenslot 2 | `ue.c:682-685` (+4) |
| 48 | Guard / PTT | |
| 49–62 | UL-Datenslot 3 | |
| 63 | Guard / PTT | |
| **Subframe 0, nicht assoziiert:** 49 PTT, 50 S0a, 51 S0b, 52 S1, 53 Assoc-Request, 54 PTT aus | Random-Access | `ue.c:519-533` |

---

## 2. Datenstrukturen und Zustandsvariablen

### 2.1 `struct PhyUE_s` (`ue.h:34-86`)

| Feld | Typ | Init (`phy_ue_init`, `ue.c:37-92`) | geschrieben von | gelesen von / Zeitverhalten |
|---|---|---|---|---|
| `common` | `PhyCommon` | `phy_common_init()` (`ue.c:41`) | – | überall |
| `fg` | `ofdmframegen` | `ofdmframegen_create(nfft, cp_len, 0, pilot_sc)` (`ue.c:49`) | TX-Pfad | `phy_ue_write_symbol` |
| `fs` | `ofdmframesync` | `ofdmframesync_create(nfft, cp_len, 0, pilot_sc, _ue_rx_symbol_cb, phy)` (`ue.c:52`) | RX-Pfad | `phy_ue_do_rx`, Runtime (`get_cfo`, `get_rssi`) |
| `dlslot_assignments[2][4]` | `uint8_t` (`assignment_t`) | 0 | `phy_ue_proc_dlctrl` (`ue.c:217-220`) je Subframe, Index `rx_subframe%2` | `phy_ue_proc_slot` (`ue.c:259`) |
| `ulslot_assignments[2][4]` | dito | 0 | `ue.c:225-226` | nur Weitergabe an MAC (`ue.c:237-239`) |
| `ulctrl_assignments[2][2]` | dito | 0 | `ue.c:231-232` | Weitergabe an MAC |
| `ul_symbol_alloc[2][64]` | `uint8_t` ∈ {NOT_USED, DATA, PTT_UP, PTT_DOWN} | 0 | `phy_ue_reset_symbol_allocation` (`ue.c:502-505`), `phy_map_ulslot`, `phy_map_ulctrl` | `phy_ue_write_symbol` (`ue.c:538-551`) |
| `mcs_dl` | `uint` | 0 | `phy_ue_set_mcs_dl` (`ue.c:130-137`), vom MAC (`mac_ue.c:86`, `mac_ue.c:107`) | `phy_ue_proc_slot` (`ue.c:264`) |
| `mac_rx_cb`, `mac` | Callback/Zeiger | NULL | `phy_ue_set_mac_interface` (`ue.c:116-120`) | `ue.c:301`, `ue.c:237`, `ue.c:517` |
| `platform` | Zeiger | – | `phy_ue_set_platform_interface` (`ue.c:124-127`) | PTT (`ue.c:521,533,548,551`) |
| `prev_cfo` | `float` [rad/Sample] | 0.0 | erster Sync (`ue.c:164`); vor jedem Re-Sync (`ue.c:428`) | CFO-Filter (`ue.c:172`) |
| `has_synced_once` | `int` | 0 | `ue.c:163` (einmalig 0→1) | `ue.c:157`; TX-Thread-Start (`client.c:172`); Carrier-Sync (`client.c:312`) |
| `rx_offset` | `int` [Samples], Wertebereich 1…136 (siehe 4.1) | 0 | `phy_ue_do_rx` (`ue.c:580`) bei jedem (Re-)Sync | TX-Thread (`client.c:178-179,202,224`) |
| `rachuserid` | `int` | −1 | `ue.c:465` (`rand() % MAX_USER`, wenn `rach_try_cnt==0`) | `ue.c:467`, MAC (`mac_ue.c:69`) |
| `rach_try_cnt` | `int` | 0 | `ue.c:468` (Post-Inkrement je Assoc-Request), Reset durch MAC (`mac_ue.c:81`) | `ue.c:463,468` |
| `userid` | `int` | −1 | MAC (`mac_ue.c:90`, `mac_ue.c:134`) | DLCTRL-Auswertung (`ue.c:217-232`) |
| `rx_slot_signal`, `rx_slot_nr` | `pthread_cond_t*`, `uint` | NULL, 0 | `ue.c:140-143`; Callback (`ue.c:371,381,391,405`) | Slot-Thread (`client.c:293`) |
| `bs_rxgain`, `bs_txgain` | `int8_t` | −128 | `phy_ue_proc_sync_info` (`ue.c:342-343`) einmal je Frame | `client.c:335` (TX-Gain-Berechnung) |
| `rssi` | `float` [dB] | `agc_desired_rssi` (`ue.c:90`) | Callback, einmal je Frame (`ue.c:426`) | AGC im RX-Thread (`client.c:143-152`) |

Der Enum `phy_states {NO_SYNC, HAS_SYNC}` (`ue.h:26`) wird nirgends benutzt; der Sync-Zustand
steckt ausschließlich in `fs->state` (liquid) und `has_synced_once`.

### 2.2 `PhyCommon_s` (`common.h:54-83`), soweit vom Client benutzt

| Feld | Bedeutung | Init | Zeitverhalten im Client |
|---|---|---|---|
| `rx_subframe`, `rx_symbol` | Zähler des **nächsten** zu empfangenden DL-Symbols | 0 (`common.c:75-76`) | bei (Re-)Sync auf (0, 62) gesetzt (`ue.c:153-154`); Post-Inkrement im Callback (`ue.c:361`); Wrap bei 64 → `rx_subframe = (rx_subframe+1) % 8` (`ue.c:439-442`) |
| `tx_subframe`, `tx_symbol` | Zähler des nächsten zu erzeugenden UL-Symbols | 0 (`common.c:77-78`) | einmalig beim ersten Sync gesetzt (`ue.c:160-161`); danach frei laufend, +1 je `phy_ue_write_symbol` (`ue.c:559-563`); Korrektur ±2 durch TX-Thread (`client.c:216,220`) |
| `tx_active` | TX erst nach erstem Sync | 0 (calloc) | 0→1 beim ersten Sync (`ue.c:159`), **wird nie zurückgesetzt** |
| `pilot_sc[64]` | Subträgertypen | `gen_pilot_symbols` (`common.c:196`) | konstant |
| `pilot_symbols_rx[64]`, `pilot_symbols_tx[64]` | Tabellen 1.2 | `common.c:211-232` | konstant |
| `txdata_f[2][64][64]` | UL-Frequenzbereichspuffer, Index [Subframe-Parität][Symbol][Bin] | 0 (`common.c:36-37`) | geschrieben von `phy_mod` (`common.c:159`); vom Client **nie gelöscht** (anders als BS, `bs.c:547`) – Schutz gegen Altdaten nur über `ul_symbol_alloc`; Folge für MCS 1/3/5 siehe 10.1 Nr. 6 |
| `rxdata_f[64][64]` | DL-Frequenzbereichspuffer, **nur ein Subframe** | 0 | je Symbol per `memcpy` aus dem Callback (`ue.c:361`); wird 64 Symbole später überschrieben |
| `mcs_modem[0..6]` | QPSK, QPSK, QAM16, QAM16, QAM64, QAM64, QAM256 | `modem_create(...)` (`common.c:47-53`) | |
| `fec_ctrl` | eigener V27-Decoder für Control-Slots | `fec_create(LIQUID_FEC_CONV_V27, NULL)` (`common.c:56`) | DLCTRL und Sync-Info |
| `mcs_fec[0..6]`, `mcs_fec_scheme[0..6]` | V27, V27P34, V27, V27P34, V27, V27P34, V27 | `common.c:57-71` | |
| `mcs_interlvr[0..6]` | `interleaver_create(enc_size)` je MCS | `common.c:81-85` | nur Datenslots |

### 2.3 Zustand im `ofdmframesync`-Objekt (`fsync.c:44-135`) – der eigentliche PHY-Zustand

| Feld | Bedeutung | Reset-Wert (`ofdmframesync_reset`, `fsync.c:347-380`) |
|---|---|---|
| `state` | SEEKPLCP=0, PLCPSHORT0, PLCPSHORT1, PLCPLONG, RXSYMBOLS (`fsync.c:84-90`) | SEEKPLCP |
| `timer` | Sample-Zähler (Bedeutung zustandsabhängig) | 0 |
| `num_symbols` | S1-Versuchszähler bzw. Symbolzähler seit Sync | 0 |
| `nco_rx` | NCO: `theta`, `d_theta` (je uint32) | beide 0 (`nco.c:98-106`) |
| `ms_pilot` | m-Sequenz m=8 für Pilotvorzeichen | Startzustand |
| `s_hat_0`, `s_hat_1` | S0-Metriken | 0 |
| `phi_prime` | letzte Pilot-Phase (Offset p[0]) | 0 |
| `p1_prime` | gefilterte Pilot-Phasensteigung | 0 |
| `g_prime`, `g1_prime` | letzter Pilot-Gain (Offset, Steigung) | 1, 0 |
| `first_pilots_received`, `last_pilot` | Steuerung der CFO-Nachführung | 0, 0 |
| `plcp_detect_thresh`, `plcp_sync_thresh` | 0,35 / 0,30 für M > 44 (`fsync.c:375-376`) | – |
| `g0` | 1/mittlere Leistung der letzten SEEKPLCP-Auswertung | **nicht** zurückgesetzt (Init 1.0, `fsync.c:212`) |
| `G0a`, `G0b`, `G`, `R`, `B` | Kanalschätzungen / Entzerrer; `B[i] = 1` da `backoff = 0` (`fsync.c:237-241`) | **nicht** zurückgesetzt |
| `input_buffer` | `windowcf` der Länge M+cp_len = 68 (`fsync.c:196`) | **nicht** gelöscht |

Im Create-Aufruf wird `G1` nie alloziert (`fsync.c:213-217`) und nie benutzt.

---

## 3. RX-Datenfluss im Überblick

```
platform_rx (136 Samples = 2 Symbole, int16/2048 → float complex; pluto.c:264)
   └─ phy_ue_do_rx(phy, buf, 136)                                   ue.c:568
        ├─ !ofdmframesync_is_synced → phy_ue_initial_sync            ue.c:575-583
        │      └─ ofdmframesync_find_data_start (SEEKPLCP→S0a→S0b→S1) fsync.c:411
        └─ synced: je 68 Samples                                      ue.c:586-595
               ├─ Pilot-Symbol → ofdmframesync_execute                fsync.c:463
               └─ sonst        → ofdmframesync_execute_nopilot        fsync.c:510
                       └─ je Symbol: _ue_rx_symbol_cb (memcpy → rxdata_f) ue.c:356
                              ├─ rx_symbol==2  → phy_ue_proc_dlctrl    ue.c:364-367
                              ├─ rx_symbol==18/33/48/63 → phy_ue_proc_slot(0..3) (ggf. Thread)
                              ├─ Subframe 0, rx_symbol==63 → phy_ue_proc_sync_info
                              └─ Subframe 0, rx_symbol==48 → RSSI-Filter, prev_cfo, Reset → Re-Sync
```

`phy_ue_do_rx` (`ue.c:568-598`) arbeitet auf beliebig langen Sample-Blöcken. Im synchronisierten
Zustand werden je Schleifendurchlauf `rx_sym = fmin(nfft+cp_len, remaining_samps)` Samples
verarbeitet (`ue.c:586`); die Auswahl „mit/ohne Piloten" erfolgt **zu Beginn des Blocks** anhand
von `common->rx_symbol` (`ue.c:587-593`):

```c
if (common->pilot_symbols_rx[common->rx_symbol] == PILOT ||
    (common->rx_subframe==0 && common->rx_symbol==SUBFRAME_LEN-2))
        ofdmframesync_execute(phy->fs, rxbuf_time, rx_sym);
else    ofdmframesync_execute_nopilot(phy->fs, rxbuf_time, rx_sym);
```

Die Sonderbedingung deckt das Sync-Info-Symbol 62 in Subframe 0 ab (Symbol 62 ist in der
Pilot-Tabelle kein Pilot-Symbol, wird von der BS aber mit `ofdmframegen_writesymbol`, also mit
Piloten, erzeugt: `bs.c:163`).

Liegt die Symbolgrenze nicht auf der Puffergrenze (`rx_offset ≠ 0`), fällt die FFT mitten in einen
68er-Block; da die FFT genau dann ausgelöst wird, wenn `timer` 0 erreicht (`fsync.c:879-881`),
und `rx_symbol` erst im Callback erhöht wird, entscheidet weiterhin der richtige Symbolindex über
die Variante. Für die HDL genügt: *Variante = f(Symbolindex des gerade abgeschlossenen Symbols)*.

---

## 4. Initial-Sync und Re-Sync (Zustandsautomat)

### 4.1 Ebene `phy_ue` (`phy_ue_initial_sync`, `ue.c:147-179`)

liquid-Aufrufe: **`ofdmframesync_find_data_start(phy->fs, rxbuf_time, num_samples)`** (`ue.c:151`),
**`ofdmframesync_get_cfo(phy->fs)`** (`ue.c:164,168`), **`ofdmframesync_set_cfo(phy->fs, cfo_filt)`** (`ue.c:173`).

Rückgabe −1: kein Sync im Block → `phy_ue_do_rx` verwirft den Rest (`ue.c:581-583`).
Rückgabe `offset` = Index des ersten Samples nach der Sync-Sequenz im übergebenen Block. Der Wert
ist immer ≥ 1 (frühestens bei `i = 1`, `fsync.c:449-450`; `phy_ue_do_rx` ruft die Funktion nur
im nicht synchronisierten Zustand auf, `ue.c:575`) und höchstens `_n` (`fsync.c:457-458`):

1. `rx_symbol = SUBFRAME_LEN-1-1 = 62`, `rx_subframe = 0` (`ue.c:153-154`) – es folgen noch
   Sync-Info (62) und ein Leersymbol (63).
2. **Erster Sync** (`has_synced_once == 0`, `ue.c:157-166`):
   - `tx_active = 1`
   - `tx_symbol = rx_symbol + 1 - DL_UL_SHIFT + DL_UL_SHIFT_COMP_UE` = 62+1−34+8 = **37**
     (Hardware) bzw. **29** (`USE_SIM`); `tx_subframe = 0`
   - `has_synced_once = 1`, `prev_cfo = ofdmframesync_get_cfo(fs)` (ungefilterte Grobschätzung)
3. **Jeder weitere Sync** (`ue.c:167-176`):
   - `new_cfo = ofdmframesync_get_cfo(fs)` (Grobschätzung aus S0, siehe 4.4)
   - `cfo_filt = (1 − coarse_cfo_filt_param)·prev_cfo + coarse_cfo_filt_param·new_cfo`
     ≈ 0,2·prev_cfo + 0,8·new_cfo. **Rechnung in `double`** (`coarse_cfo_filt_param` ist `double`,
     `config.h:96`; die float-Operanden werden hochgestuft), erst das Ergebnis wird auf `float`
     gerundet (`ue.c:172`). Koeffizienten exakt 0,19999998807907104 und 0,800000011920929 (siehe 1.1).
   - `ofdmframesync_set_cfo(fs, cfo_filt)` → NCO-Frequenz wird überschrieben, NCO-Phase bleibt.
   - optionales Logging des rohen `new_cfo` (`ue.c:169-170`).

In `phy_ue_do_rx` wird anschließend `rx_offset = num_samples − remaining_samps` gesetzt
(`ue.c:578-580`) = Sample-Position der Symbolgrenze (erstes Sample des Sync-Info-Symbols)
innerhalb des RX-Puffers. Wertebereich **1…136** (nicht 0…136): 0 kann nicht auftreten, eine
Symbolgrenze genau auf der Puffergrenze ergibt 136. **[gemessen]** mit `sync_sim` (136er-Puffer,
Rasterversatz 1/37/136): `rx_offset` = 47/11/48 = (Position der Symbolgrenze − Pufferanfang).

**Achtung:** Der Entzerrer `G`/`R` wurde aus S1 mit der *Grob*-CFO im NCO geschätzt; erst danach
wird die NCO-Frequenz auf `cfo_filt` umgesetzt. Die HDL muss diese Reihenfolge einhalten.

### 4.2 Re-Sync-Auslösung alle 8 Subframes (`ue.c:422-431`)

Im Callback, **nach** dem Inkrement von `rx_symbol`, wenn `rx_subframe == 0` und
`rx_symbol == DLCTRL_LEN+1+(SLOT_LEN+1)*3 = 48` (d. h. unmittelbar nach Empfang von Symbol 47,
Ende DL-Slot 2 von Subframe 0):

```c
phy->rssi = (1-agc_rssi_filt_param)*phy->rssi + agc_rssi_filt_param*ofdmframesync_get_rssi(phy->fs);
phy->prev_cfo = ofdmframesync_get_cfo(phy->fs);   // pilot-verfeinerte CFO des abgelaufenen Frames
ofdmframesync_reset(phy->fs);
ofdmframesync_set_cfo(phy->fs,0);                 // redundant, reset setzt d_theta bereits auf 0
```

Folgen:

- Der Client ist von Symbol 48 bis 61 in Subframe 0 „blind" (Suche). DL-Slot 3 von Subframe 0
  existiert daher nicht; der Callback-Fall 63 verarbeitet in Subframe 0 stattdessen das
  Sync-Info-Symbol (`ue.c:398-412`).
- `rx_symbol` bleibt während der Suche auf 48 stehen (kein Callback) und springt beim Re-Sync auf 62.
- Wird die Sync-Sequenz verpasst, bleibt der Empfänger bis zum nächsten Frame in der Suche; die
  TX-Zähler laufen weiter (`tx_active` bleibt 1). Eine explizite „Sync-verloren"-Behandlung gibt es
  in der PHY nicht (nur der MAC-Inaktivitätstimer, `mac_ue.c:202-206`).
- Der Reset erfolgt *innerhalb* von `ofdmframesync_execute_rxsymbols*`; nach Rückkehr des Callbacks
  wird dort noch `timer = M + cp_len = 68` gesetzt (`fsync.c:909-910` bzw. `fsync.c:948-949`).
  Im Zustand SEEKPLCP gilt `timer++; if (timer < M) return;` (`fsync.c:582-585`) → **die erste
  SEEKPLCP-Auswertung erfolgt bereits mit dem ersten Sample nach dem Reset** (69 ≥ 64), danach im
  64-Sample-Raster.

### 4.3 liquid-Zustandsautomat `ofdmframesync_find_data_start` (`fsync.c:411-461`)

Pro Eingangssample (`fsync.c:417-455`):

1. Wenn `state != SEEKPLCP`: **`nco_crcf_mix_down(nco_rx, x, &x)`** und **`nco_crcf_step(nco_rx)`**
   (`fsync.c:421-424`). In SEEKPLCP wird nicht gemischt, der NCO steht.
2. **`windowcf_push(input_buffer, x)`** (`fsync.c:427`). `windowcf_read` liefert einen Zeiger `rc`
   mit `rc[0]` = ältestes, `rc[67]` = jüngstes Sample (`window.c:173-177`, `window.c:200-214`).
3. Zustandsfunktion; im Zustand RXSYMBOLS: `return i` (`fsync.c:449-450`).

**Randeffekt (bit-genau relevant):** Der Zustand wechselt bei Sample `i0` nach RXSYMBOLS. Die
Schleife läuft zu `i0+1` weiter, **mischt und pusht dieses Sample noch** (Schritte 1–2) und kehrt
erst dann mit `i0+1` zurück. `phy_ue_do_rx` übergibt Sample `i0+1` anschließend erneut an
`ofdmframesync_execute*` (`ue.c:578-579`). Das Sample steht damit zweimal im Fenster (unkritisch:
bis zur FFT nach 68 weiteren Samples ist das Duplikat herausgeschoben), aber der **NCO wird einmal
zusätzlich weitergeschaltet** (konstanter Phasenversatz von `d_theta`, wird durch die Pilotphase
aufgefangen). Fällt der Wechsel auf das letzte Sample des Blocks, wird `_n` ohne Duplikat
zurückgegeben (`fsync.c:456-458`).

**[gemessen]** (`sync_sim`, CFO 1500 Hz): Nach `find_data_start` ist `theta = 86·d_theta`, wenn
die Samples einzeln eingespeist werden (Wechsel immer am Blockende), und `theta = 87·d_theta` bei
136er-Puffern. Das Verhalten der C-Referenz hängt also von der **Pufferaufteilung** ab; für
Vektorvergleiche muss die HDL-Testbench dieselbe Aufteilung annehmen (oder den Zusatzschritt
konfigurierbar machen). (86 = Samples von S0b bis zur Akzeptanz, 952 − 866, siehe 4.6.)

#### 4.3.1 SEEKPLCP – Präambel-Detektion (`ofdmframesync_execute_seekplcp`, `fsync.c:580-653`)

Alle 64 Samples (`timer` zählt hoch bis M):

- Leistung über die jüngsten 64 Samples: `g = M / Σ_{i=cp_len}^{M+cp_len-1} |rc[i]|²` (`fsync.c:595-601`).
- `ofdmframesync_estimate_gain_S0(q, &rc[cp_len], G0a)` (`fsync.c:614`, Funktion `fsync.c:979-1006`):
  64-Punkt-FFT (vorwärts, unnormiert) der jüngsten 64 Samples;
  `G[i] = X[i]·conj(S0[i])·sqrt(M_S0)/M` für Nicht-Null-Träger mit geradem `i`, sonst 0.
- `ofdmframesync_S0_metrics` (`fsync.c:955-973`): `s_hat = (Σ_{i=0,2,…,62} G[(i+2)%M]·conj(G[i])) / M_S0`.
- `s_hat *= g` (`fsync.c:618`); `tau_hat = arg(s_hat)·M2/(2π)` mit M2 = 32 (`fsync.c:620`).
- `g0 = g` wird **bei jeder Auswertung** gespeichert (`fsync.c:630`) → Basis für `get_rssi`.
- Detektion, wenn `cabsf(s_hat) > plcp_detect_thresh` (= 0,35): `dt = (int)roundf(tau_hat)`;
  `timer = (M + dt) % M2; timer += M; state = PLCPSHORT0` (`fsync.c:633-639`).
- Sonderfall Null-Eingang: Sind alle 64 Samples exakt 0, wird `g = 64/0 = inf` und
  `s_hat = 0·inf = NaN`; der Vergleich mit der Schwelle ist dann falsch (keine Detektion), `g0`
  wird aber `inf` und `get_rssi` liefert −inf (`fsync.c:601,618,630,633,560`). Eine HDL braucht
  hier eine definierte Behandlung (Division durch 0).

Für die Default-Belegung: `M_S0 = 20` (gerade Nicht-Null-Bins 0…18 und 44…62), `M_S1 = 40`.
S0/S1 werden in `ofdmframe_init_S0/S1` erzeugt (`fcommon.c:41-100`, `fcommon.c:109-167`):
m-Sequenz `msequence_create_default(m)` mit m = `liquid_nextpow2(64)` = 6 (S0) bzw. m+1 = 7 (S1),
je Subträger `msequence_generate_symbol(ms,3) & 1` → ±1 (auch für Null-Träger wird die Sequenz
weitergeschaltet), Zeitbereich = unnormierte IFFT · 1/sqrt(M_S0) bzw. 1/sqrt(M_S1). Die IFFT wird
hier immer mit liquids eigenem `fft_run` gerechnet (`fcommon.c:94,161`), unabhängig von FFTW.

**[gemessen]** (`tables.c`, über `ofdmframe_init_S0/S1` der Referenz): `M_S0 = 20`, `M_S1 = 40`,
`liquid_nextpow2(64) = 6`; `s0` ist exakt 32-periodisch (Σ|s0[i] − s0[i+32]| = 0); mittlere
Leistung von `s0` und `s1` je 1,0000. Vorzeichen S0 auf den geraden Bins 0…18:
`+ − − + − + − − − −`; S1 auf den Bins 0…9: `− − − − + + − − + +`. Vollständige Tabellen:
`fpga/ref/vectors/tables/S0_freq.txt`, `S1_freq.txt`, `s0_time.txt`, `s1_time.txt`.

#### 4.3.2 PLCPSHORT0 (`ofdmframesync_execute_S0a`, `fsync.c:656-701`)

`timer++; if (timer < M2) return;` – da `timer` nach der Detektion ≥ 64 ist, feuert S0a **schon
beim nächsten Sample** (die im Kommentar `fsync.c:638` beabsichtigte Verzögerung wirkt nicht).
Dann `timer = 0`, `G0a` aus den jüngsten 64 Samples, `s_hat_0 = metric·g0`, `state = PLCPSHORT1`.

#### 4.3.3 PLCPSHORT1 – Timing und Grob-CFO (`ofdmframesync_execute_S0b`, `fsync.c:704-782`)

Feuert 32 Samples nach S0a (`timer` 0 → M2):

- `timer = M + cp_len − backoff = 68` (`fsync.c:713`).
- `G0b`, `s_hat_1 = metric·g0` (`fsync.c:720-726`).
- **Timing-Schätzung:** `tau_prime = arg(s_hat_0 + s_hat_1)·M2/(2π)`; `timer -= (int)roundf(tau_prime)`
  (`fsync.c:742-743`) → Auflösung 1 Sample, Bereich ±16 Samples (S0 ist 32-periodisch).
- **Grobe CFO-Schätzung (ML, Zeitbereich)** (`fsync.c:766-771`):

  ```c
  t0 = Σ_{i=0}^{M2-1} conjf(rc[i]) * s0[i] * rc[i+M2] * conjf(s0[i+M2]);
  nu_hat = cargf(t0) / (float)M2;          // rad/Sample
  ```

  Achtung: indiziert wird `rc[i]` (ab dem **ältesten** Fensterelement, ohne `cp_len`-Offset),
  während die FFT-Schätzungen `&rc[cp_len]` verwenden. Eindeutigkeitsbereich |nu_hat| ≤ π/32
  rad/Sample ≙ ±4 kHz bei 256 kS/s. Weil `s0` 32-periodisch ist, gilt
  `s0[i]·conj(s0[i+32]) = |s0[i]|²` (reell, ≥ 0): die Summe ist eine mit |s0[i]|² gewichtete
  Autokorrelation über 32 Samples Abstand. Vorzeichen **[gemessen]**: ein Kanal-CFO von +1500 Hz
  (0,036816 rad/Sample) ergibt `nu_hat` ≈ +0,0362 … +0,0363 rad/Sample (20 dB SNR).
- **`nco_crcf_set_frequency(nco_rx, nu_hat)`** (`fsync.c:779`); `state = PLCPLONG`.
- `g_hat` (`fsync.c:756-759`) wird berechnet, aber nicht verwendet.

Ab S0a werden die Samples bereits durch den NCO geführt, dessen Frequenz bis hierhin 0 ist.

#### 4.3.4 PLCPLONG – S1-Korrelation, Kanalschätzung (`ofdmframesync_execute_S1`, `fsync.c:784-874`)

`timer--; if (timer > 0) return;` → feuert `68 − round(tau_prime)` Samples nach S0b. Dann:

- `num_symbols++` (Versuchszähler).
- `ofdmframesync_estimate_gain_S1(q, &rc[cp_len], G)` (`fsync.c:800`, Funktion `fsync.c:1012-1038`):
  `G[i] = FFT(x)[i]·conj(S1[i])·sqrt(M_S1)/M` für Nicht-Null-Träger, sonst 0.
- `g_hat = (Σ_{i=0}^{63} G[(i+1)%M]·conj(G[i])) / M_S1 · g0` (`fsync.c:803-810`).
- **Akzeptanz:** `cabsf(g_hat) > plcp_sync_thresh (0,30)` **und** `fabsf(cargf(g_hat)) < 0.1·π`
  (`fsync.c:822`). Dann:
  - `state = RXSYMBOLS`, `timer = M + cp_len + backoff = 68`, `num_symbols = 0` (`fsync.c:824-827`).
  - Skalierung `G[i] *= M / sqrtf(M_pilot + M_data)` (= 64/√40) und `*= B[i]` (=1) (`fsync.c:830-834`).
  - **Glättung:** `ofdmframesync_estimate_eqgain_poly(q, 4)` (`fsync.c:843-846`, Funktion
    `fsync.c:1105-1187`): über die 40 aktiven Träger in fftshift-Reihenfolge (`k = (i+M2)%M`),
    `x = k/M` bzw. `(k−M)/M` für `k > M2`; getrennte Ausgleichspolynome **4. Ordnung** für
    `|G|` und für die entrollte Phase `arg(G)` mit **`polyf_fit(x_freq, y_abs, N, p_abs, 5)`** und
    **`polyf_fit(x_freq, y_arg, N, p_arg, 5)`** (`fsync.c:1163-1164`); danach
    `G[i] = A(f)·exp(jθ(f))` mit **`polyf_val`** für alle Nicht-Null-Träger (`fsync.c:1167-1173`).
    `polyf_fit` ist eine Normalgleichungs-Lösung mit Matrixinversion in float (`poly.c:46-91`).
  - **Entzerrer:** `R[i] = B[i] / G[i]` (`fsync.c:852-853`). Für Null-Träger ist `G[i] = 0` →
    `R[i] = inf/NaN`; unschädlich, weil diese Bins später auf 0 gesetzt werden (`fsync.c:1282-1283`).
- **Ablehnung:** bei `num_symbols == 16` → `ofdmframesync_reset()` (`fsync.c:865-870`); in jedem
  Fall `timer = M2` → erneuter Versuch 32 Samples später (`fsync.c:873`). Die S1-Suche tastet also
  ein 32-Sample-Raster ab, bis zu 16 Versuche. Nach dem 16. Fehlversuch ist der Zustand wieder
  SEEKPLCP (NCO-Frequenz und -Phase 0), der Zähler steht aber auf `timer = 32` – die nächste
  SEEKPLCP-Auswertung folgt dann schon nach 32 statt 64 Samples (`fsync.c:869,873,582-585`).
- **[gemessen]** (`sync_sim`): Im Normalfall schlagen die ersten S1-Versuche fehl und erst der
  Versuch am letzten S1-Sample wird akzeptiert (Erst-Sync: Versuche bei t = 888, 920, **952**;
  Re-Sync: t = 920, **952**; Zeitachse siehe 4.6).

Skalierungs-Check (hergeleitet): S1 im Zeitbereich = IFFT(S1)/√40; unnormierte FFT ergibt
64·S1/√40; mit `sqrt(M_S1)/M` und anschließendem `M/sqrt(40)` ist `G = 64/√40 · H`. Datensymbole
werden mit `g_data = 1/√40` gesendet (`fgen.c:165`), FFT liefert 64·d·H/√40 → `X·R = d`.

### 4.4 Zusammenfassung CFO-Schätzung

| Stufe | Wann | Formel | Beleg |
|---|---|---|---|
| grob | je Sync in S0b | `nu_hat = arg(Σ conj(rc[i])·s0[i]·rc[i+32]·conj(s0[i+32]))/32` | `fsync.c:766-779` |
| Filter | je Re-Sync (nicht beim ersten) | `0,2·prev_cfo + 0,8·nu_hat` | `ue.c:172-173` |
| fein | jedes Pilot-Symbol außer dem ersten nach (Re-)Sync | `d_theta += 0,1·wrap(p0 − phi_prime)/(num_symbols − last_pilot)/M` | `fsync.c:1293-1307` |
| Übernahme | Subframe 0, nach Symbol 47 | `prev_cfo = get_cfo()` | `ue.c:428` |

`get_cfo` liefert `2π·d_theta/2³²`, bei > π um 2π reduziert (`nco.c:149-153`). Einheit überall
rad/Sample; Umrechnung in Hz in den Logs mit `·samplerate/6.28` (`ue.c:165`).

### 4.5 NCO-Details (`nco_crcf_create(LIQUID_NCO)`, `fsync.c:252`)

- Phase und Frequenz als `uint32_t` (`nco.c:38-47`); Schritt `theta += d_theta` (`nco.c:137-140`).
- Sinus-Tabelle mit 1024 Einträgen `sinf(2π·i/1024)` (`nco.c:63-64`); Index
  `((theta + (1<<21)) >> 22) & 0x3ff` (gerundet, `nco.c:359-363`); Cosinus = Index + 256
  (`nco.c:170-180`).
- `mix_down`: `y = x · conj(cos + j·sin)` (`nco.c:251-261`); `conj` ist die `double complex`-
  Variante, das Produkt wird also in double gebildet und auf float gerundet.
- `set_frequency`/`adjust_frequency` wandeln über `nco_crcf_constrain` (`nco.c:343-356`):
  `p = theta·0.159154943091895` (Produkt in double, Ablage in float); `fpart = p − (long)p`;
  negativ → `fpart += 1.` (Summe in double, Ablage in float); Ergebnis
  `(uint32_t)(fpart * 0xffffffff)`. Die Konstante `0xffffffff` wird dabei nach float gewandelt
  und ist dann exakt 2³² = 4294967296,0 – multipliziert wird also mit 2³², nicht mit 2³² − 1.
  Folgen der **float-Arithmetik (24 Bit Mantisse)**, **[gemessen]** auf x86-64 (`tables.c`):
  - Positive Werte werden mit voller relativer float-Genauigkeit gewandelt
    (`+1e-6` → `0x000002ab`, `+1e-8` → `0x00000006`, Abschneiden zur Null).
  - Negative Werte werden als `fpart` knapp unter 1,0 dargestellt und nur in Schritten von
    2⁻²⁴ ≙ **256 LSB** aufgelöst (`−1e-3` → `0xfff59200`, `−1e-6` → `0xfffffd00` statt ideal
    `0xfffffd54`).
  - Sehr kleine negative Werte (|x|/2π < ca. 2⁻²⁵, z. B. `−1e-7`, `−3e-8`, `−1e-8`) runden
    `fpart` auf exakt 1,0f; `1,0f·2³²` liegt außerhalb des `uint32_t`-Bereichs, die Wandlung ist
    **undefiniertes Verhalten**. x86-64 (GCC, Referenz-Build) liefert dafür `0x00000000`, die
    Korrektur geht also verloren. Was der ARM-Build des Originals liefert (dort ist eine
    sättigende Wandlung auf `0xffffffff` zu erwarten), ist **OFFEN** (nicht gemessen).
  - `set_frequency(+0,036816)` → `0x0180013c`, `set_frequency(−0,036816)` → `0xfe7fff00`.
  Für einen bitgenauen Vergleich muss die HDL bzw. das Testbench-Modell genau diese Wandlung
  (inkl. des x86-Verhaltens der Referenz) nachbilden; die Asymmetrie wirkt in jeder
  Pilot-CFO-Korrektur (`adjust_frequency`, 5.2 Nr. 7).

### 4.6 Zeitlicher Ablauf des Re-Sync in Samples **[gemessen]**

Bezug: t = 0 sei das letzte Sample von Symbol 47 in Subframe 0 (Sample 3263 des Rahmens; dort
erfolgt der Reset). S0a beginnt 11 Symbole später bei t = 749, S0a+S0b belegen t = 749…884
(32-periodische Sequenz, `fgen.c:237-264`), S1 t = 885…952 (CP 885…888), Sync-Info 953…1020.

Messung mit `fpga/scratch/03_check/sync_sim.c` (unveränderte HNAP-Quellen `phy_bs.c`/`phy_ue.c`
mit `USE_SIM`, BS-Signal mit zufälligen QPSK-Daten in DLCTRL und den DL-Slots, idealer Kanal mit
optional AWGN/CFO, Zustände über einen Struct-Spiegel von `ofdmframesync_s` beobachtet):

| Ereignis | Re-Sync (alle 59 von 59 Rahmen, SNR ∞ / 10 dB / 3 dB, CFO 800 Hz) | Erst-Sync (Beispiel, Suchraster zufällig) |
|---|---|---|
| Reset (RXSYMBOLS → SEEKPLCP) | t = 0 (Rahmen-Sample 3263) | – |
| SEEKPLCP-Auswertungen | t = 1, 65, …, 1+64n | 64er-Raster ab Start |
| Detektion (SEEKPLCP → PLCPSHORT0) | **t = 833** (n = 13, erstes vollständig in S0 liegendes Fenster); `timer` danach 77 (`dt` = 13) | t = 792 (bzw. 775) |
| S0a (→ PLCPSHORT1) | t = 834 | t = 793 |
| S0b (→ PLCPLONG), CFO gesetzt | t = 866, `tau_prime` ≈ 14,0 → `timer` = 54 | t = 825, `tau_prime` ≈ 5,0 → `timer` = 63 |
| S1-Versuche | t = 920 (abgelehnt), **952 (akzeptiert)** | t = 888, 920 (abgelehnt), **952** |
| Akzeptanz (→ RXSYMBOLS) | **t = 952 = letztes Sample von S1** (Rahmen-Sample 4215) | t = 952 |

Folgerungen:

- Der Akzeptanzzeitpunkt `i0` ist in allen Läufen exakt das letzte S1-Sample; das erste
  Nutzsymbol (Sync-Info) beginnt bei `i0+1`, die erste FFT läuft über die Samples
  `i0+5 … i0+68` (`rc[cp_len … cp_len+M-1]`, `fsync.c:885-887`). Die Symbolgrenzen des Empfängers
  liegen damit ohne Versatz auf den gesendeten Symbolgrenzen (kein Timing-Backoff, der CP wird
  vollständig verworfen; bei Mehrwegeausbreitung gibt es keine Reserve nach vorn).
- Eine frühere Detektion bei t = 769 (Fenster nur teilweise mit S0 gefüllt) trat in keinem der
  177 beobachteten Re-Syncs auf; ebenso keine Fehlauslösung durch das Datensymbol 47 oder die
  Pilot-only-Symbole 48…58. Das gilt für den simulierten Kanal (1 Tap, AWGN bis 3 dB SNR);
  Verhalten bei Mehrwege-/Fading-Kanälen ist **OFFEN**.
- Zwischen Reset und Akzeptanz liegen im Re-Sync konstant 952 Samples = 14 Symbole; der Client
  verpasst genau die Symbole 48…61 von Subframe 0.
- `get_rssi` nach der Detektion entspricht der mittleren Leistung des S0-Fensters
  (Amplitude 1,0 → 0,00 dB; Amplitude 0,1 bei 20 dB SNR → ≈ −19,9 … −20,1 dB).

---

## 5. Symbolempfang im Zustand RXSYMBOLS

### 5.1 FFT-Fenster (`fsync.c:876-913`, `fsync.c:915-952`)

Pro Sample: NCO-Mischen + Step, Push ins Fenster, `timer--`. Bei `timer == 0`:
`memmove(x, &rc[cp_len − backoff], M)` → die **jüngsten 64 Samples** (kein Timing-Backoff, CP wird
komplett verworfen), **`FFT_EXECUTE`** (64-Punkt, vorwärts, unnormiert; je nach Build FFTW oder
liquid-intern, `liquid.internal.h:762-779`; der Referenz-Build `fpga/ref/prefix` („portable")
enthält keine `fftwf_*`-Symbole in `libliquid.so`, benutzt also die liquid-interne FFT), dann `ofdmframesync_rxsymbol()` bzw.
`ofdmframesync_rxsymbol_nopilot()`, Callback, `timer = 68`.

### 5.2 Symbol mit Piloten (`ofdmframesync_rxsymbol`, `fsync.c:1190-1322`)

1. Entzerren: `X[i] *= R[i]` für alle 64 Bins (`fsync.c:1194-1195`).
2. Pilotauswertung in fftshift-Reihenfolge `k = (i + M2) % M`, i = 0…63 (`fsync.c:1207-1232`).
   Für die Default-Belegung ist die Reihenfolge der Pilot-Bins **46, 51, 56, 61, 2, 7, 12, 17**
   mit Abszissen `x = k − 64` für `k > 32`, sonst `k`: **−18, −13, −8, −3, 2, 7, 12, 17**.
   Je Pilot: `pilot = msequence_advance(ms_pilot) ? +1 : −1` (`fsync.c:1217`),
   `y_phase[n] = cargf(X[k]·conjf(pilot))`, `y_gain[n] = cabs(X[k])` (`fsync.c:1226-1227`).
3. Phasen entrollen (Differenz benachbarter Piloten auf ±π, `fsync.c:1240-1245`).
4. **`polyf_fit(x_polyfit, y_phase, 8, p_phase, 2)`** und **`polyf_fit(x_polyfit, y_gain, 8, p_gain, 2)`**
   (Ausgleichsgeraden, `fsync.c:1248-1251`). Da die Abszissen fest sind (Σx = −4, Σx² = 1052,
   Determinante 8·1052 − 16 = 8400), ist der Fit eine feste Linearkombination der 8 Messwerte:
   `p[0] = Σ_n y[n]·(1052 + 4·x[n])/8400`, `p[1] = Σ_n y[n]·(8·x[n] + 4)/8400`.
   **[gemessen]**: stimmt mit `polyf_fit` der Referenz auf 6 Nachkommastellen überein (float-
   Rundung der Matrixinversion ausgenommen). In der HDL genügen damit 2×8 Konstanten statt einer
   Matrixinversion.
5. Steigungsfilter: `p_phase[1] = 0,3·p_phase[1] + 0,7·p1_prime; p1_prime = p_phase[1]`
   (`fsync.c:1254-1256`). Gain: `g_prime = p_gain[0]; g1_prime = p_gain[1]` ungefiltert (`fsync.c:1260-1261`).
6. Kompensation für alle Nicht-Null-Bins: `fx = i` bzw. `i − 64` für `i > 32`;
   `X[i] *= liquid_cexpjf(−polyf_val(p_phase,2,fx)) / polyf_val(p_gain,2,fx)`; Null-Bins = 0
   (`fsync.c:1280-1290`).
7. CFO-Nachführung, nur wenn `first_pilots_received` (`fsync.c:1293-1307`):
   `dphi = p_phase[0] − phi_prime`, auf ±π gewickelt;
   `cfo_correction = dphi / (num_symbols − last_pilot) / M · 0.1`;
   **`nco_crcf_adjust_frequency(nco_rx, cfo_correction)`**.
   Hinweis: geteilt wird durch M = 64, nicht durch die Symbollänge 68 – Faktor geht in die
   Schleifenverstärkung ein.
8. `phi_prime = p_phase[0]; last_pilot = num_symbols; num_symbols++; first_pilots_received = 1`
   (`fsync.c:1309-1315`).

Pilot-m-Sequenz: `msequence_create_default(8)` (`fsync.c:255`) → Tabelleneintrag
`{m=8, g=0x008E, a=0x0080, n=255, v=0x0080}` (`msequence.c:51`); `msequence_advance`:
`b = parity(v & g); v = ((v<<1)|b) & n; return b` (`msequence.c:166-177`). Pro Pilot-Symbol 8
Schritte. **[gemessen]** Erste 24 Ausgabebits nach Reset: `1 0 1 1 0 0 0 1 | 1 1 1 0 1 0 0 0 |
0 1 1 1 1 1 1 1`; das erste Pilot-Symbol nach einem Reset trägt also auf den Bins
46, 51, 56, 61, 2, 7, 12, 17 die Pilotwerte `+1 −1 +1 +1 −1 −1 −1 +1` (vollständige Folge:
`fpga/ref/vectors/tables/pilot_pn.txt`). Die Sequenz wird im DL **nur** beim Sync zurückgesetzt (`ofdmframesync_reset`,
`fsync.c:358`; sendeseitig `ofdmframegen_reset` bei S0a, `bs.c:531`) und läuft sonst über alle
Pilot-Symbole des Frames durch. Das erste Pilot-Symbol nach dem Sync ist das Sync-Info-Symbol 62.
Die BS schaltet ihre Sequenz auch in den Pilot-Symbolen 48…58 von Subframe 0 weiter, die der
Client wegen der Suche nicht auswertet – ohne Folgen, da direkt danach beide Seiten zurücksetzen.

### 5.3 Symbol ohne Piloten (`ofdmframesync_rxsymbol_nopilot`, `fsync.c:1326-1366`)

Entzerren mit `R`, dann dieselbe Kompensation wie Schritt 6 mit den **gespeicherten** Werten
`p_phase = {phi_prime, p1_prime}`, `p_gain = {g_prime, g1_prime}` (`fsync.c:1338-1341`);
`num_symbols++`. Keine Phasen-Extrapolation zwischen Pilot-Symbolen, keine NCO-Änderung, keine
m-Sequenz-Schritte.

### 5.4 Callback `_ue_rx_symbol_cb` (`ue.c:356-445`)

`memcpy(common->rxdata_f[common->rx_symbol++], X, sizeof(float complex)*nfft)` (`ue.c:361`), danach
`switch (rx_symbol)` (Wert **nach** Inkrement):

| `rx_symbol` | Aktion | Beleg |
|---|---|---|
| 2 (`DLCTRL_LEN`) | `phy_ue_proc_dlctrl(phy)` synchron im RX-Thread | `ue.c:364-367` |
| 18 | DL-Slot 0 fertig → `rx_slot_nr = 0`, `pthread_cond_signal` bzw. `phy_ue_proc_slot(phy,0)` | `ue.c:368-377` |
| 33 | DL-Slot 1 | `ue.c:378-387` |
| 48 | DL-Slot 2 | `ue.c:388-397` |
| 63 | Subframe 0: `phy_ue_proc_sync_info(phy)`; sonst DL-Slot 3 | `ue.c:398-412` |

Danach optional CFO-Log je Symbol (`ue.c:418-421`), Re-Sync-Auslösung (4.2), Zähler-Wrap
(`ue.c:439-442`). Rückgabewert 0 (ein Wert ≠ 0 würde in liquid einen Reset auslösen, `fsync.c:905-906`).

`USE_RX_SLOT_THREAD` ist definiert, sofern nicht `SIM_LOG_BER` gesetzt ist (`config.h:23-29`).
Der Slot-Thread (`client.c:282-298`) ruft `phy_ue_proc_slot(phy, phy->rx_slot_nr)` auf und liest
dabei `common->rx_subframe` **zum Ausführungszeitpunkt** (`ue.c:259`). Für Slot 3 (Signal bei
`rx_symbol == 63`) bleibt bis zum Subframe-Wechsel nur ein Symbol (265 µs) – Race in der
Software, in der HDL deterministisch zu lösen (Subframe-Parität beim Slot-Ende einfrieren).

---

## 6. RX-Kette DL-Control (`phy_ue_proc_dlctrl`, `ue.c:184-244`)

Größen: `dlctrl_size = (NUM_SLOT*2 + NUM_ULCTRL_SLOT)/2 = 5` Bytes (`ue.c:187`), plus 1 Byte CRC8
→ 6 Bytes; codiert `fec_get_enc_msg_length(V27, 6) = 2·6+2 = 14` Bytes = 112 Bit (`fec.c:225`)
= 56 QPSK-Symbole. `sfn = rx_subframe % 2` (`ue.c:188`).

1. **Soft-Demod:** `llr_len = 2*DLCTRL_LEN*(num_data_sc+num_pilot_sc) = 160` (`ue.c:191`);
   **`phy_demod_soft(common, 0, nfft-1, 0, DLCTRL_LEN-1, 0, llr_buf, llr_len, &total_samps)`**
   (`ue.c:194`). Beide Symbole sind Pilot-Symbole → je 32 Datenträger in Bin-Reihenfolge
   0…63 → 64 Symbole → 128 Softbits; `llr_buf[128…159]` bleibt uninitialisiert, wird aber nicht
   gelesen. Gesendet werden nur 56 Symbole (Symbol 0 komplett, Symbol 1 die ersten 24 Datenträger).
2. **Viterbi:** **`fec_decode_soft(common->fec_ctrl, dlctrl_size+1, llr_buf, (uint8_t*)dlctrl_buf)`**
   (`ue.c:198`) – V27, 6 Bytes; kopiert 112 Softbits (`fec_conv.c:181-183`), decodiert
   8·6+6 = 54 Trellis-Schritte (`fec_conv.c:194-196`).
3. **Descrambling:** **`unscramble_data((uint8_t*)dlctrl_buf, dlctrl_size+1)`** (`ue.c:201`) –
   XOR mit den zyklischen Masken 0xB4, 0x6A, 0x8B, 0xC5 (`scramble.c:33-60`,
   `liquid.internal.h:1830-1833`), über alle 6 Bytes (CRC eingeschlossen; Gegenstück `bs.c:240-243`).
4. **CRC:** **`crc_validate_message(LIQUID_CRC_8, dlctrl_buf, dlctrl_size, dlctrl_buf[dlctrl_size].byte)`**
   (`ue.c:203`). CRC-8: Polynom 0x07, bitreflektiert (0xE0), Ausgabe invertiert
   (`crc.c:251-265`, `liquid.internal.h:83`). **Achtung, kein Standard-CRC-8 mit Init 0xFF:**
   das Register `key8` ist ein 32-Bit-`unsigned int` mit Startwert `~0` = 0xFFFFFFFF und wird
   32-bittig nach rechts geschoben (`crc.c:254,261`). In den ersten 24 Bit-Schritten (3 Bytes)
   wandert deshalb bei jedem Schritt eine 1 von oben in Bit 7; erst das Ergebnis wird mit `& 0xff`
   maskiert. Analog CRC-16 (`crc.c:279-292`): 32-Bit-Register, in den ersten 16 Bit-Schritten
   (2 Bytes) wird eine 1 in Bit 15 nachgeschoben. **[gemessen]** (`tables.c`, `crc_model.c`):
   die liquid-Werte weichen für alle getesteten Nachrichten vom Standard-CRC (8/16 Bit Register,
   Init 0xFF/0xFFFF) ab; ein Modell „w-Bit-Register, Init alle 1, in den ersten 32 − w
   Bit-Schritten nach dem Rechtsschieben das MSB setzen, dann ggf. Polynom-XOR (0xE0 bzw. 0xA001),
   Ausgabe invertiert" stimmt für 566 Zufallsnachrichten (0…282 Bytes) exakt. Prüfwerte:
   CRC-8(`00 00 00 00 00`) = 0xD7, CRC-8(`12 34`) = 0xC8, CRC-8("123456789") = 0x23,
   CRC-16(`12 34`) = 0xC70C, CRC-16("123456789") = 0xB4D3. Bei Fehler: Warnung und
   `memset(dlctrl_buf, 0, dlctrl_size)` → alle Zuweisungen „nicht zugewiesen" (`ue.c:203-210`).
5. **Auswertung** (`ue.c:214-234`), Byte-Layout:

   | Byte | Inhalt |
   |---|---|
   | 0, 1 | DL-Datenslots 0/1 und 2/3 |
   | 2, 3 | UL-Datenslots 0/1 und 2/3 |
   | 4 | ULCTRL-Slots 0/1 |
   | 5 | CRC-8 über Bytes 0…4 (vor dem Scrambling) |

   Je Byte: Slot 2i ← Feld `h4`, Slot 2i+1 ← Feld `l4`. **Achtung Bitfeld-Reihenfolge:**
   `dlctrl_alloc_t` deklariert `h4` zuerst (`common.h:42-48`); bei GCC auf Little-Endian (ARM,
   x86) liegt das zuerst deklarierte Bitfeld in den **niederwertigen** Bits. `h4` ist also
   Bit 3…0, `l4` Bit 7…4 – entgegen der Namensgebung (**[gemessen]** x86-64/GCC: Byte 0x21 →
   `h4` = 1, `l4` = 2). (Compiler-/ABI-abhängig; für die
   Zielplattformen ARM-Linux-GCC und x86-GCC gilt das Gesagte.)

   - DL: Nibble == `phy->userid` → `UE_ASSIGNED` (1); Nibble == `USER_BROADCAST` (=1,
     `mac_config.h:54`) → `BRCST_ASSIGNED` (2); sonst `NOT_ASSIGNED` (0). Broadcast hat Vorrang.
   - UL/ULCTRL: Nibble == `userid` → `UE_ASSIGNED`, sonst `NOT_ASSIGNED`.
   - Vor der Assoziierung ist `userid = −1` → nur Broadcast-Slots werden empfangen.
6. Übergabe an den MAC: `mac_ue_set_assignments(...)` (`ue.c:237-239`, `mac_ue.c:170-175`).

Rückgabewert ist immer 1 (`ue.c:243`), auch bei CRC-Fehler.

Nach `phy_ue_do_rx` stößt der RX-Thread bei `rx_symbol == 2` oder `== 3` den MAC-Scheduler an
(`client.c:136-141`), der die UL-Slots des Subframes `(tx_subframe+1) % 2` füllt (`mac_ue.c:186`).

---

## 7. RX-Kette DL-Datenslot (`phy_ue_proc_slot`, `ue.c:251-312`)

Nur wenn `dlslot_assignments[rx_subframe%2][slotnr] != NOT_ASSIGNED` (`ue.c:259-260`).
`mcs = (slot_type == UE_ASSIGNED) ? phy->mcs_dl : 0` – Broadcast immer MCS 0 (`ue.c:264`).

### 7.1 Größen je MCS (hergeleitet aus `get_tbs_size`, `common.c:120-125`, und `fec.c:225,230,324-341`)

`symbols = 504`; `enc_bits = 504·bps`; `tbs = (enc_bits − 16)·rate` (float → int abgeschnitten);
`blocksize/8` (Integer-Division) = Nutzbytes inkl. CRC16.

| MCS | Modem | FEC | TBS [Bit] | Bytes | `enc_len` [Byte] | Softbits `buf_len` | QAM-Symbole TX | Interleaver M×N |
|---|---|---|---|---|---|---|---|---|
| 0 | QPSK | V27 (1/2) | 496 | 62 | 126 | 1008 | 504 | 12×11 |
| 1 | QPSK | V27P34 (3/4) | 744 | 93 | 125 | 1000 | 500 | 12×11 |
| 2 | QAM16 | V27 | 1000 | 125 | 252 | 2016 | 504 | 16×16 |
| 3 | QAM16 | V27P34 | 1500 | **187** (1500/8 abgeschnitten) | 251 | 2008 | 502 | 16×16 |
| 4 | QAM64 | V27 | 1504 | 188 | 378 | 3024 | 504 | 20×19 |
| 5 | QAM64 | V27P34 | 2256 | 282 | 377 | 3016 | 503 (letztes Symbol mit 2 Füllbits) | 20×19 |
| 6 | QAM256 | V27 | 2008 | 251 | 504 | 4032 | 504 | 23×22 |

`buf_len = 8·fec_get_enc_msg_length(scheme, blocksize/8)` (`ue.c:267`). Interleaver-Dimensionen:
`M = 1 + floor(sqrt(n))`, `N = n/M`, erhöhen bis `M·N > n` (`interleaver.c:88-91`).

### 7.2 Schritte

1. **Soft-Demod:** `first_symb = DLCTRL_LEN+2+(SLOT_LEN+1)*slotnr`, `last_symb = …*(slotnr+1)-2`
   (`ue.c:272-273`); **`phy_demod_soft(common, 0, nfft-1, first_symb, last_symb, mcs, demod_buf, buf_len, &written_samps)`**
   (`ue.c:275-276`). Reihenfolge (`common.c:178-189`): Symbol außen, Bin `i` = 0…63 innen;
   verwendet wird ein Bin, wenn (Symbol ohne Piloten **und** Bin ≠ NULL) **oder** Bin == DATA.
   In Symbolen ohne Piloten tragen also auch die 8 Pilot-Bins Daten (40 Träger), in Pilot-Symbolen
   32 Träger. Je Träger: **`modem_demodulate_soft(common->mcs_modem[mcs], rxdata_f[sym][i], &symbol, &llr[written])`**
   (`common.c:182`), `written += bps`.

   **Abbruchbedingung mit Folgen:** `if (*written_samps+bps >= num_llr) return;` (`common.c:184`)
   bricht ab, **bevor** das letzte benötigte QAM-Symbol demoduliert wurde. Die letzten Softbits von
   `demod_buf` bleiben uninitialisiert (malloc ohne Löschen, `ue.c:268`):

   | MCS | geschriebene Softbits | fehlend (uninitialisiert) |
   |---|---|---|
   | 0 | 1006 von 1008 | 2 |
   | 1 | 998 von 1000 | 2 |
   | 2 | 2012 von 2016 | 4 |
   | 3 | 2004 von 2008 | 4 |
   | 4 | 3018 von 3024 | 6 |
   | 5 | 3012 von 3016 | 4 |
   | 6 | 4024 von 4032 | 8 |

   Das letzte gesendete QAM-Symbol eines Slots wird also nie demoduliert. Wohin die
   uninitialisierten Softbits nach dem Deinterleaving gelangen und ob der Viterbi sie liest,
   hängt vom MCS ab (**[gemessen]** mit `tables.c`: markierte Positionen durch
   `interleaver_decode_soft` der Referenz geschickt; „gelesen" = Zahl der Softbits, die der
   Decoder verwendet: V27 2·(8n+6), V27P34 (8n+6)+⌈(8n+6)/3⌉, `fec_conv.c:195`,
   `fec_conv_punctured.c:233-250`):

   | MCS | uninit. Softbits (interleavt) | Position nach Deinterleaving | vom Decoder gelesene Softbits | Wirkung |
   |---|---|---|---|---|
   | 0 | 1006, 1007 | 86, 559 | 0…1003 | gehen in den Viterbi ein |
   | 1 | 998, 999 | 998, 999 (unverändert) | 0…999 | letzte 2 Codebits (Tail) |
   | 2 | 2012…2015 | 303, 668, 677, 1654 | 0…2011 | gehen in den Viterbi ein |
   | 3 | 2004…2007 | 2004…2007 (unverändert) | 0…2002 | **keine** – liegen im Füllbereich, Ergebnis deterministisch |
   | 4 | 3018…3023 | 1514, 2405, 2435, 2470, 2495, 2924 | 0…3019 | gehen in den Viterbi ein |
   | 5 | 3012…3015 | 3012…3015 (unverändert) | 0…3015 | letzte 4 Codebits (Tail) |
   | 6 | 4024…4031 | 99, 149, 1942, 2073, 2524, 3200, 3322, 3919 | 0…4027 | gehen in den Viterbi ein |

   Bei ungerader Byte-Zahl (MCS 1, 3, 5: 125/251/377 Bytes) bleibt das letzte Byte vom
   Interleaver unberührt, weil alle Permutationsstufen nur die Indizes `2i` und `2j+1` mit
   `i, j < n/2` anfassen (`interleaver.c:200-217`, `296-318`). Für alle MCS außer 3 ist das
   Verhalten der C-Referenz an dieser Stelle **nicht deterministisch** (Heap-Inhalt von
   `malloc`, `ue.c:268`); für bitgenaue Vergleiche muss die Referenz gepatcht (z. B. `calloc`
   oder Erasure 127) oder der Vergleich erst nach dem Viterbi gezogen werden.

2. **Deinterleaving:** **`interleaver_decode_soft(common->mcs_interlvr[mcs], demod_buf, deinterleaved_b)`**
   (`ue.c:281`). Tiefe 4 (`interleaver.c:85`); Reihenfolge rückwärts: Maskenpermutation 0x33
   (N+8), 0x55 (N+4), 0x0f (N+2), dann Byte-Permutation (N) (`interleaver.c:174-185`). Der
   Interleaver arbeitet byteweise (je 8 Softbits) bzw. bitmaskiert innerhalb der Bytes
   (`interleaver.c:222-250`, `interleaver.c:287-321`); Tauschpartner `x[2i]` ↔ `x[2j+1]` mit
   `j = m·N + n`, Startwert `n = len/3`, `m` zählt 0…M−1, Überspringen von `j ≥ len/2`.
3. **Viterbi:** `chan = lchan_create(blocksize/8, CRC16)`;
   **`fec_decode_soft(common->mcs_fec[mcs], blocksize/8, deinterleaved_b, chan->data)`** (`ue.c:285-286`).
   - V27: K = 7, Rate 1/2, Polynome `V27POLYA = 0x6d`, `V27POLYB = 0x4f` in dieser Reihenfolge
     (`libfec/fec.h:13-14`, `fec_conv_poly.c:32-33`, `fec_conv.c:237-247`); Encoder:
     `sr = (sr<<1)|bit`, Ausgabebits `parity(sr & poly[0])`, dann `parity(sr & poly[1])`,
     MSB-first je Byte, 6 Tail-Bits, Auffüllen des letzten Bytes mit Nullbits, Start-/Endzustand 0
     (`fec_conv.c:79-132`, `fec_conv.c:190-203`). Softbits 0…255 (0 ≙ Bit 0, 255 ≙ Bit 1,
     `liquid.h:1030-1032`).
   - V27P34: Punktierungsmatrix `[1 1 0; 1 0 1]`, Periode 3 (`fec_conv_pmatrix.c:32-35`);
     beim Decodieren werden punktierte Stellen mit `LIQUID_SOFTBIT_ERASURE` (127) aufgefüllt
     (`fec_conv_punctured.c:224-250`).
   - Decoder: libfec `viterbi27` über `init_viterbi27(vp,0)`, `update_viterbi27_blk(vp, bits, 8·n+6)`,
     `chainback_viterbi27(vp, out, 8·n, 0)` (`fec_conv.c:194-196`). Zweigmetrik der portablen
     Variante: `(Branchtab27[0][i] ^ sym0) + (Branchtab27[1][i] ^ sym1)` mit Tabellenwerten 0/255
     (`viterbi27_port.c:49-50,119`), d. h. 8-Bit-XOR-Abstand; eine Erasure 127 kostet 127 bzw. 128.
     libfec wählt zur Laufzeit eine CPU-spezifische Variante (`libfec/viterbi27.c:11-32`): der
     x86-64-Referenz-Build benutzt `viterbi27_sse2.c` (`libfec/cpu_mode_x86_64.c:23`,
     `libfec/CMakeLists.txt:72`; Laufzeitmeldung „SIMD CPU detect: … SSE2" **[gemessen]**), ein
     ARM-Build `viterbi27_neon.c` (`libfec/CMakeLists.txt:75`). **OFFEN:** ob diese Varianten in
     allen Fällen (Metrik-Normierung, Gleichstände) dieselben Bits liefern wie
     `viterbi27_port.c`, wurde nicht geprüft.
4. **Übergabe an MAC:** `phy->mac_rx_cb(phy->mac, chan, slot_type==BRCST_ASSIGNED ? 1 : 0)`
   (`ue.c:301`). **Die CRC-16-Prüfung erfolgt erst im MAC** (`mac_ue.c:290-296` →
   `lchan_verify_crc`, `mac_channels.c:127-137`): CRC-16 Polynom 0x8005, bitreflektiert (0xA001),
   32-Bit-Register mit Init ~0 (Besonderheit siehe Abschnitt 6 Nr. 4 – kein Standard-CRC-16),
   Ausgabe invertiert (`crc.c:279-292`, `liquid.internal.h:84`), in den letzten 2 Bytes
   big-endian (`mac_channels.c:117-119`). Kein Scrambling in Datenslots. Sendeseitig füllt
   `lchan_calc_crc` ungenutzte Nutzbytes ab `writepos+1` mit `rand()` (`mac_channels.c:112-114`) –
   für Vektorvergleiche relevant (Seed).

Zeitbudget der Software: 3500 µs je Slot (`ue.c:306`); der RX-Thread selbst 1050 µs je
2-Symbol-Puffer (`client.c:154`).

### 7.3 Soft-Demapper (liquid)

**QPSK** (`modem_demodulate_soft_qpsk`, `modem_qpsk.c:77-108`): `gamma = 5.8`;
`soft[0] = clamp(int(−2·Im(x)·gamma·16 + 127), 0, 255)`, `soft[1]` analog mit `Re(x)`
(float → int schneidet zur Null hin ab). Sendeabbildung (`modem_qpsk.c:53-60`):
`Re = (sym & 1) ? −1/√2 : +1/√2`, `Im = (sym & 2) ? −1/√2 : +1/√2`. `soft[0]` gehört damit zum
höherwertigen Symbolbit (Im), `soft[1]` zum niederwertigen (Re).

**QAM16/64/256** (`modem_demodulate_soft_table`, `modem_common.c:440-515`): harte Entscheidung,
dann für die `p = 4` nächsten Nachbarn (`modem_qam.c:94-95`, Tabelle aus
`modem_demodsoft_gentab`, `modem_common.c:606-666`) minimale quadratische Distanzen je Bit;
`gamma = 1.2·M` (M = Konstellationsgröße); Startwert der Minima 8.0;
`soft[k] = clamp(int((dmin_0[k] − dmin_1[k])·gamma·16 + 127), 0, 255)`, Bit k = MSB-first
(`modem_common.c:474,496,506-511`). QAM-Abbildung (`modem_qam.c:103-119`): obere Hälfte der Bits
= I, untere = Q, jeweils Gray-decodiert, Pegel `(2·s − L + 1)·alpha` mit alpha = 1/√10, 1/√42,
1/√170 (`liquid.internal.h:1327,1329,1331`, über die Aliase `RQAM*_ALPHA`, `liquid.internal.h:1338-1342`,
`modem_qam.c:58-64`).

Besonderheit QAM256: Die Nachbartabelle ist `unsigned char`, der Platzhalter „ungültig" ist `M`
= 256 und läuft auf 0 über (`modem_common.c:617,637`); Symbol 0 gilt dadurch stets als „schon
eingetragen" und wird nie als Nachbar aufgenommen (`modem_common.c:650-654`). Die Tabelle ist
also aus dem Code zu generieren, nicht analytisch herzuleiten. **[gemessen]** (Algorithmus in
`tables.c` mit `unsigned char`- und `int`-Tabelle nachgebaut): bei QAM16/QAM64 sind beide
Tabellen identisch, bei QAM256 weichen 8 Einträge ab und der Wert 0 kommt in der
`unsigned char`-Tabelle nie vor (z. B. Nachbarn von Symbol 1: `17 3 16 19` statt `0 17 3 16`).

QPSK-Stichprobe **[gemessen]**: x = (0,01 − 0,02j) → `soft = {130, 125}`; x = (0,7071 + 0,7071j)
→ `{0, 0}` (Sättigung schon bei |Re|,|Im| ≥ 0,69).

---

## 8. RX-Kette Sync-Info (`phy_ue_proc_sync_info`, `ue.c:315-352`)

Nur in Subframe 0 nach Symbol 62. Größe wie ein ULCTRL-Slot: `get_ulctrl_slot_size` =
(32·2 − 16)·0,5 = 24 Bit = 3 Bytes (`common.c:128-134`); codiert 8 Bytes = 64 Bit = 32 QPSK-Symbole.

1. Demod über die 32 DATA-Bins von `rxdata_f[SUBFRAME_LEN-2]` in Bin-Reihenfolge:
   **`modem_demodulate_soft(common->mcs_modem[0], rxdata_f[62][i], &symbol, &demod_buf[written])`**
   (`ue.c:328-333`); hier ohne die Abbruch-Eigenheit aus 7.2 (alle 64 Softbits werden geschrieben).
2. **`fec_decode_soft(common->fec_ctrl, 3, demod_buf, chan->data)`** (`ue.c:336`).
3. **`unscramble_data(chan->data, chan->payload_len)`** über 3 Bytes (`ue.c:339`).
4. `lchan_verify_crc(chan)` (CRC-8 über die ersten 2 Bytes im letzten Byte,
   `mac_channels.c:133-136`; liquid-Sonderform der CRC siehe Abschnitt 6 Nr. 4). Bei Erfolg
   `bs_rxgain = data[0]`, `bs_txgain = data[1]` (`ue.c:341-344`); sonst nur Warnung.

Verwendung: einmalige Berechnung des Client-TX-Gains in `phy_carrier_sync` (Abschnitt 9.3).

---

## 9. AGC

### 9.1 RSSI-Messung

**`ofdmframesync_get_rssi(fs)`** = `−10·log10(g0)` (`fsync.c:558-561`) mit
`g0 = M / Σ|x|²` der 64 Samples der **letzten SEEKPLCP-Auswertung** (`fsync.c:595-601,630`), also
der Auswertung, die zur Präambel-Detektion geführt hat. Ergebnis = mittlere Leistung in dB
bezogen auf Vollaussteuerung 1,0 (RX-Skalierung int16/2048, `pluto.c:264`); Kommentar nennt den
Wertebereich [−66, 0] und den Sollwert ≈ −15 (`config.h:105-107`). Gemessen wird ohne
NCO-Korrektur (SEEKPLCP mischt nicht).

### 9.2 Filter und Regelung im Betrieb

- Filter, einmal je Frame im Callback (Subframe 0, nach Symbol 47, **vor** dem Reset):
  `rssi = (1 − 0,25)·rssi + 0,25·get_rssi()` (`ue.c:426`). Der Messwert stammt vom Sync des
  *abgelaufenen* Frames (ca. 7,75 Subframes alt). Startwert `agc_desired_rssi` (`ue.c:90`).
- Stellglied im RX-Thread nach jedem Puffer (`client.c:142-153`), nur wenn `enable_agc`
  (kein `--rxgain` angegeben, `client.c:447-450`):

  ```c
  if (fabsf(last_rssi - phy->rssi) > agc_change_threshold) {      // 3 dB
      int gain_diff = agc_desired_rssi - roundf(phy->rssi);
      rxgain += gain_diff;  clamp auf [RXGAIN_MIN=-1, RXGAIN_MAX=73];   // pluto.h:26-27
      pluto_set_rxgain(hw, rxgain);        // gain_control_mode "manual", hardwaregain (pluto.c:424-437)
      last_rssi = phy->rssi;
  }
  ```

  `last_rssi` startet bei `agc_desired_rssi` (`client.c:122`). Der RSSI-Filter wird nach einer
  Gain-Änderung nicht zurückgesetzt.

### 9.3 Startprozedur `phy_carrier_sync` (`client.c:302-348`; Variante in `calib.c:88-127`)

1. Start-Gain: `rxgain = pluto_get_rxgain() + agc_desired_rssi` (AD9361 zunächst im
   `slow_attack`-Modus, `pluto.c:373`; `client.c:444-450`); `txgain = −70 + rxgain`, falls nicht
   vorgegeben (`client.c:452-453`).
2. `KERNEL_BUF_RX` (=6) Puffer verwerfen (`client.c:308-309`), dann `phy_ue_do_rx` bis
   `has_synced_once` (`client.c:312-315`).
3. 16 Iterationen × 32 Puffer (= 16 Subframes): je Puffer
   `cfo_hz += ofdmframesync_get_cfo(fs)·samplerate/(2π)`; je Iteration
   `gain_diff += agc_desired_rssi − (int)ofdmframesync_get_rssi(fs)` (`client.c:318-327`).
   Mittelwert über 16·32 Puffer (`client.c:328`). In den Mittelwert gehen auch die Puffer während
   der Re-Sync-Suche ein, in denen `get_cfo` = 0 liefert.
4. `rxgain += gain_diff/16` (falls AGC), `pluto_set_rxgain` (`client.c:329-331`).
5. `txgain = bs_txgain + (rxgain − bs_rxgain)` (falls AGC), `pluto_set_txgain` (`client.c:334-336`).
6. LO-Nachstimmung: `pluto_set_tx_freq(ul_lo + (long)cfo_hz)`, `pluto_set_rx_freq(dl_lo + (long)cfo_hz)`
   (`client.c:339-340`).
7. `sleep(1)`, `phy_ue_destroy`, **neues** `phy_ue_init()` (`client.c:476-484`) – der eigentliche
   Betrieb beginnt mit frischem Zustand (`has_synced_once = 0`).

`client-calib` (`calib.c`): identische Prozedur mit 8·16 = 128 Iterationen, ohne TX-Gain
(`calib.c:105-117`); danach Dauerempfang mit Ausgabe von CFO-Mittel/-Min/-Max, dem Vorschlag
`corr_factor = round(cfo_avg/1000 · TCXO_HZ/dl_lo)` mit `TCXO_HZ = 40000000` (`calib.c:41,278-280`),
I/Q-Betragsstatistik (`·2048`, `calib.c:254-263`) und derselben AGC mit fester Schwelle 3
(`calib.c:266-276`). CFO-Umrechnung dort hart mit `·256000/6.28` (`calib.c:244`); Werte
`cfo == 0.0` werden übersprungen (`calib.c:245`).

`test_cfo_estimation` (`cfotest.c`): reine DL-Simulation BS→UE über `platform_init_simulation`
(AWGN, 4-Tap-Kanal `{0,1,0,0}` = 1 Sample Verzögerung, CFO-Parameter, fester Phasenoffset 0,5 rad;
`platform_simulation.c:161-168`), 8000 Subframes je SNR 5…40 dB in 5-dB-Schritten, CFO-Schleife
läuft nur für 0 Hz (`cfotest.c:117-118`), `buflen = nfft+cp_len` (`cfotest.c:114`). Protokolliert
wird mit `log_cfo_flag = 1` der Wert `ofdmframesync_get_cfo` **je empfangenem Symbol** als float32
in `cfo_est_snrXX.bin` (`cfotest.c:123-124`, `ue.c:418-421`); das Grob-CFO-Log ist abgeschaltet
(`cfotest.c:121`). Kein UL, kein MAC-Scheduler (`cfotest.c:56-77`). Dieses Programm ist die
naheliegende Referenz für Vektortests der Sync/CFO-Kette.

---

## 10. TX-Kette UL

### 10.1 Abbildung UL-Datenslot (`phy_map_ulslot`, `ue.c:647-718`)

Aufruf durch den MAC-Scheduler mit `subframe = (tx_subframe+1) % 2` (`mac_ue.c:186,242`).

1. `blocksize = get_tbs_size(common, mcs)`; Abbruch mit −1, wenn `blocksize/8 != chan->payload_len` (`ue.c:653-658`).
2. **`fec_encode(common->mcs_fec[mcs], blocksize/8, chan->data, enc_b)`**, `enc_len =
   fec_get_enc_msg_length(scheme, payload_len)` (`ue.c:665-667`). Kein Scrambling.
3. **`interleaver_encode(common->mcs_interlvr[mcs], enc_b, interleaved_b)`** (`ue.c:671`):
   Byte-Permutation (N), dann Maskenpermutationen 0x0f (N+2), 0x55 (N+4), 0x33 (N+8)
   (`interleaver.c:123-134`).
4. **`liquid_repack_bytes(interleaved_b, 8, enc_len, repacked_b, bps, num_repacked, &bytes_written)`**
   mit `num_repacked = ceil(enc_len·8/bps)` (`ue.c:674-676`): MSB-first, letztes Symbol mit
   Nullen aufgefüllt (`pack_bytes.c:270-338`).
5. `first_symb = 15·slot_nr`, `last_symb = 15·(slot_nr+1) − 2`, für `slot_nr ≥ 2` jeweils +4
   (`ue.c:679-685`).
6. **`phy_mod(common, sfn, 0, nfft-1, first_symb, last_symb, mcs, repacked_b, num_repacked, &total_samps)`**
   (`ue.c:689`): gleiche Träger-Auswahlregel wie beim Demod, aber mit `pilot_symbols_tx`;
   **`modem_modulate(common->mcs_modem[mcs], data[k], &txdata_f[sfn][sym][i])`** (`common.c:151-166`).
   **Altdaten bei MCS 1/3/5:** `phy_mod` bricht nach `num_repacked` Symbolen ab
   (`common.c:160-162`); bei 500/502/503 statt 504 Symbolen bleiben die letzten 4/2/1 Nicht-Null-
   Bins des letzten Slotsymbols (Bins 60…63 / 62…63 / 63) unbeschrieben. Da der Client `txdata_f`
   nie löscht (2.2), wird dort der Inhalt der letzten Belegung desselben `[sfn][Symbol][Bin]`
   erneut gesendet (0 nur, wenn der Platz seit `phy_common_init` nie beschrieben wurde). Die BS
   löscht dagegen nach jedem Symbol (`bs.c:547`).
7. `ul_symbol_alloc` (`ue.c:692-713`):
   - `[sfn][first…last] = DATA`.
   - Symbol davor: bei Slot 0 im **anderen** Paritäts-Subframe an Position 63
     (`(sfn-1)%2` in unsigned-Arithmetik = `1 − sfn`): `PTT_UP`, wenn dort Position 62 `NOT_USED`
     ist, sonst `DATA` (Slots verketten). Bei Slot ≥ 1 analog mit `[sfn][first−2]`/`[sfn][first−1]`.
   - Symbol danach: bei Slot 3 immer `[sfn][last+1] = PTT_DOWN`; sonst `PTT_DOWN`, wenn
     `[sfn][last+2] == NOT_USED`.

### 10.2 Abbildung ULCTRL (`phy_map_ulctrl`, `ue.c:601-644`)

MCS 0, 3 Bytes (inkl. CRC8), **ohne Interleaver, ohne Scrambling**:
**`fec_encode(common->mcs_fec[0], 3, chan->data, enc_b)`** (8 Bytes), **`liquid_repack_bytes(enc_b, 8, 8, repacked_b, 2, 32, …)`**,
**`phy_mod(common, sfn, 0, nfft-1, first_symb, first_symb, 0, repacked_b, 32, …)`** mit
`first_symb = 30 + 2·slot_nr` (`ue.c:618-632`). Allokation: `[first−1] = PTT_UP`, wenn
`[first−2] == NOT_USED`; `[first] = DATA`; `[first+1] = PTT_DOWN`, wenn `[first+2] == NOT_USED`
(`ue.c:635-639`).

### 10.3 Random Access / Association Request (`phy_ue_create_assoc_request`, `ue.c:450-497`)

3-Byte-Kanal: `data[0] = rachuserid` (bei `rach_try_cnt == 0` neu gewürfelt: `rand() % MAX_USER`),
`data[1] = rach_try_cnt++`, CRC-8 über 2 Bytes in `data[2]` (`lchan_calc_crc`,
`mac_channels.c:108-124`). Dann **`fec_encode(mcs_fec[0], 3, …)`**, **`liquid_repack_bytes(…, 2, 32, …)`**,
**`modem_modulate`** auf die 32 DATA-Bins in Bin-Reihenfolge in ein lokales (nicht initialisiertes)
Array `subcarriers[nfft]` (`ue.c:485-490`; Null- und Pilot-Bins werden von liquid überschrieben)
und **`ofdmframegen_writesymbol(phy->fg, subcarriers, txbuf_time)`** (`ue.c:492`). Kein Scrambling,
kein Backoff (TODO im Quelltext, `ue.c:448-449`).

### 10.4 Symbolerzeugung (`phy_ue_write_symbol`, `ue.c:509-564`)

Je Aufruf ein Zeitbereichssymbol (68 Samples) nach `txbuf_time`; nur wenn `tx_active`
(`ue.c:515`). `tx_symb = tx_symbol`, `sfn = tx_subframe % 2`.

**Nicht assoziiert** (`!mac_ue_is_associated`, `ue.c:517-537`), nur in `tx_subframe == 0`:

| `tx_symb` | Aktion | liquid-Aufruf |
|---|---|---|
| 49 (`SUBFRAME_LEN-SLOT_LEN-1`) | `ptt_set_tx` – **Puffer wird nicht beschrieben** | – |
| 50 | Präambel S0a | **`ofdmframegen_reset(fg)`**, **`ofdmframegen_write_S0a(fg, buf)`** |
| 51 | Präambel S0b | **`ofdmframegen_write_S0b(fg, buf)`** |
| 52 | Präambel S1 | **`ofdmframegen_write_S1(fg, buf)`** |
| 53 | Assoc-Request | `phy_ue_create_assoc_request` → **`ofdmframegen_writesymbol`** |
| 54 | `ptt_set_rx` – **Puffer wird nicht beschrieben** | – |
| sonst | 68 Nullsamples | – |

Da der TX-Thread zwei Symbole abwechselnd in dieselben Pufferhälften schreibt (`client.c:188-189`),
enthält die Pufferhälfte bei `tx_symb == 54` noch den Inhalt von zwei Symbolen zuvor (bei
Start-Parität 37/29: das S1-Symbol von `tx_symb == 52`), der damit erneut ausgegeben wird;
bei `tx_symb == 49` entsprechend der Inhalt von Symbol 47 (Nullen). **Code-Befund**, in der HDL
bewusst zu entscheiden (nachbilden oder Nullen senden).

**Assoziiert:**

| `ul_symbol_alloc[sfn][tx_symb]` | Aktion |
|---|---|
| `DATA`, `pilot_symbols_tx[tx_symb] == PILOT` | **`ofdmframegen_reset(fg)`**; **`ofdmframegen_writesymbol(fg, txdata_f[sfn][tx_symb], buf)`** (`ue.c:540-542`) |
| `DATA`, kein Pilot-Symbol | **`ofdmframegen_writesymbol_nopilot(fg, txdata_f[sfn][tx_symb], buf)`** (`ue.c:544`) |
| `PTT_UP` | Nullsymbol + `ptt_set_tx` (`ue.c:546-548`) |
| `PTT_DOWN` | Nullsymbol + `ptt_set_rx` (`ue.c:549-551`) |
| sonst | Nullsymbol (`ue.c:552-555`) |

Wegen des `ofdmframegen_reset` vor jedem UL-Pilot-Symbol beginnt die Pilot-m-Sequenz im UL **in
jedem Pilot-Symbol von vorn** (gleiche 8 Pilotwerte; TODO `ue.c:541`); die BS setzt entsprechend
vor jedem Pilot-Symbol `ofdmframesync_reset_msequence` (`bs.c:606-607`).

Danach Zähler: `tx_symbol++`, Wrap bei 64, `tx_subframe = (tx_subframe+1) % 8` (`ue.c:559-563`).

### 10.5 `ofdmframegen` (taper_len = 0)

- **`ofdmframegen_writesymbol`** (`fgen.c:279-311`): für `k = (i + 32) % 64`, i = 0…63: NULL → 0;
  PILOT → `(msequence_advance(ms_pilot) ? 1 : −1)·g_data`; DATA → `x[k]·g_data`;
  `g_data = 1/sqrtf(M_pilot + M_data) = 1/√40` (`fgen.c:165`). Pilotreihenfolge wie im Empfänger
  (Bins 46, 51, 56, 61, 2, 7, 12, 17). Unnormierte 64-Punkt-IFFT, dann
  `ofdmframegen_gensymbol`: CP = letzte 4 Samples vorangestellt (`fgen.c:380-396`).
- **`ofdmframegen_writesymbol_nopilot`** (`fgen.c:317-346`): wie oben, Pilot-Bins tragen Daten.
- **`ofdmframegen_write_S0a`** (`fgen.c:237-250`): `y[i] = s0[(i + M − 2·cp_len) % M]`, i = 0…67.
- **`ofdmframegen_write_S0b`** (`fgen.c:252-264`): `y[i] = s0[(i + M − cp_len) % M]`.
- **`ofdmframegen_write_S1`** (`fgen.c:266-272`): `s1` mit CP.
- **`ofdmframegen_reset`** (`fgen.c:214-222`): `msequence_reset(ms_pilot)`; Postfix-Puffer hat Länge 0.

Pegel: Bei 40 aktiven Trägern mit Betrag 1 ergibt sich im Zeitbereich eine mittlere Leistung von
etwa 1,0 (hergeleitet). DAC-Skalierung im Pluto-Backend: `(int16_t)(8196.0·x)` (sic, nicht 8192),
Clipping-Warnung ab |x| ≥ 4 (`pluto.c:219-226`).

---

## 11. UL-Timing: DL_UL_SHIFT, Kompensation, Timing-Advance

### 11.1 Symbolzähler-Versatz

- Client, einmalig beim ersten Sync: `tx_symbol = rx_symbol + 1 − DL_UL_SHIFT + DL_UL_SHIFT_COMP_UE`
  (`ue.c:160`) → im Moment, in dem das nächste zu empfangende DL-Symbol 62 ist, ist das nächste
  zu erzeugende UL-Symbol 37 (Hardware). Der UL-Erzeugungszähler liegt also 25 Symbole hinter dem
  DL-Empfangszähler (33 Symbole in der Simulation mit Kompensation 0). `tx_subframe` wird auf 0
  gesetzt; der Kommentar „TODO clarify what happens for offset=0" steht im Quelltext.
- BS: UL-RX-Zähler startet bei `rx_symbol = SUBFRAME_LEN − DL_UL_SHIFT − DL_UL_SHIFT_COMP_BS` = 21,
  `rx_subframe = FRAME_LEN − 1` = 7, während der DL-TX-Zähler bei (0, 0) steht (`bs.c:78-79`) →
  der UL-Rahmen wird an der BS 34 + 9 = 43 Symbole nach dem DL-Rahmen erwartet.
- Interpretation (nicht im Code als Rechnung belegt): Die Differenz (43 − 25 = 18 Symbole ≈ 4,8 ms) deckt die Latenzen der Software-/IIO-Puffer
  (u. a. `KERNEL_BUF_TX = 4`, `KERNEL_BUF_RX = 6` Puffer à 2 Symbole, `pluto.h:32-33`) und der
  AD9361-Filter ab. **Für die FPGA-Implementierung entfallen diese Latenzen; die Werte
  `DL_UL_SHIFT_COMP_*` sind hardware-/softwarespezifische Kalibrierwerte und müssen neu bestimmt
  werden.** Kommentar im Quelltext: Wertebereich [0, 15] Symbole (`config.h:60-63`).

### 11.2 Sample-genaue Ausrichtung im TX-Thread (`thread_phy_ue_tx`, `client.c:161-235`)

Puffer = 2 Symbole = 136 Samples (`SYMBOLS_PER_BUF 2`, `client.c:43,422`).

- Vor dem ersten Sync: Nullpuffer senden (`client.c:172-175`).
- Start: `rx_offset = −phy->rx_offset` (sic, negatives Vorzeichen; TODO im Quelltext),
  `tx_shift = phy->rx_offset`, `num_samples = buflen − tx_shift` (`client.c:178-180`).
- Je Durchlauf (`client.c:186-197`): die letzten `tx_shift` Samples des vorigen Symbolpaars an den
  Pufferanfang, zwei neue Symbole erzeugen, deren erste `num_samples` Samples ab Position
  `tx_shift`, Push. Die UL-Symbolgrenze liegt damit `tx_shift` Samples hinter der TX-Puffergrenze,
  analog zur DL-Symbolgrenze im RX-Puffer.
- Nachregelung, wenn `tx_symbol >= 29 && tx_subframe == 0` (`client.c:200-232`):

  ```c
  rx_offset_delta = phy->rx_offset - rx_offset;            // auf ±buflen/2 gewickelt
  ta_delta        = phy->mac->timing_advance - timing_advance;
  diff            = ta_delta - rx_offset_delta;
  while (tx_shift - diff < 0)       { tx_symbol += 2; diff -= buflen; }
  while (tx_shift - diff >= buflen) { tx_symbol -= 2; diff += buflen; }
  tx_shift -= diff;  rx_offset = phy->rx_offset;  timing_advance = phy->mac->timing_advance;
  num_samples = buflen - tx_shift;
  pluto_ptt_set_switch_delay(hw, (buflen*KERNEL_BUF_TX + tx_shift)*1e6/samplerate);
  ```

  Ein größerer Timing-Advance verkleinert `tx_shift` (früher senden), ein gewachsener RX-Offset
  vergrößert ihn. Über-/Unterlauf wird durch Überspringen/Wiederholen von je 2 Symbolen im
  Zähler aufgefangen. Die Bedingung ist in Subframe 0 für alle Durchläufe ab Symbol 29 wahr,
  ändert aber nur etwas, wenn `diff ≠ 0`.

- **Code-Befund:** Wegen `rx_offset = −phy->rx_offset` ist beim ersten Durchlauf
  `rx_offset_delta = 2·phy->rx_offset` (gewickelt), d. h. `tx_shift` wird sofort um diesen Betrag
  verändert. Der resultierende konstante Fehler wird im Betrieb durch den von der BS gemessenen
  Timing-Advance ausgeglichen. In `test_mac.c` ist die Logik anders formuliert
  (`new_offset = timing_advance − rx_offset`, `test_mac.c:178-197`).
- `tx_symbol += 2` kann den Zähler über 63 hinaus schieben; `phy_ue_write_symbol` indiziert dann
  `ul_symbol_alloc[sfn][tx_symb]` außerhalb des Feldes, bevor der Wrap greift (`ue.c:511,538,560`).

### 11.3 Timing-Advance

Quelle: MAC (`mac->timing_advance`), gesetzt aus der Associate-Response (`mac_ue.c:85`) und aus
Timing-Advance-Nachrichten (`mac_ue.c:126-128`), bei Verbindungsende 0 (`mac_ue.c:133,204`).
Einheit **Samples**: Die BS berechnet `rach_timing = offset + 68·(rx_symbol − 53)` in Samples
(`bs.c:581`) und verwirft negative Werte („Client sent too early", `bs.c:407-412`). Feldbreiten:
**8 Bit** in der Associate-Response (`src/mac/mac_messages.h:63`), **13 Bit** in der
Timing-Advance-Nachricht (`timingAdvance :13`, `src/mac/mac_messages.h:78`).

---

## 12. PTT-Steuerung

- Schnittstelle: `platform->ptt_set_tx` / `ptt_set_rx` (`src/platform/platform.h:58-59`); im
  Pluto-Backend GPIO MIO0 mit zeitverzögertem Schreiben (`pluto.c:473-493`,
  `pluto_gpio.c:165-195`), in der Simulation Dummy (`platform_simulation.c:76-84`). `client.c`
  aktiviert PTT immer (`client.c:435`).
- Auslöser in `phy_ue_write_symbol`: `PTT_UP`-/`PTT_DOWN`-Einträge in `ul_symbol_alloc` (ein
  Guard-Symbol vor bzw. nach einem Sendeblock) sowie fest `tx_symb` 49/54 in Subframe 0 beim
  Random Access (`ue.c:519-521,532-533,546-551`).
- Verzögerung: Die Symbole werden um die TX-Pufferkette vor der Abstrahlung erzeugt; das GPIO wird
  deshalb um `ptt_delay` µs verzögert geschaltet. Startwert
  `(int)(buflen·(KERNEL_BUF_TX−1)·1e6/samplerate)` = 136·3/256000 s = 1593,75 µs → **1593 µs**
  (Abschneiden, ohne Abzug von `ptt_delay_comp`; `pluto.c:399`); nach einer
  Timing-Korrektur `(buflen·KERNEL_BUF_TX + tx_shift)·1e6/samplerate − ptt_delay_comp` mit
  `ptt_delay_comp = 200 µs` Default (`client.c:229-230`, `pluto.c:495-499`, `pluto.h:38`).
- **Code-Befunde zur Allokationslogik** (Reihenfolge im Scheduler: erst Datenslots, dann ULCTRL,
  `mac_ue.c:212-277`):
  - UL-Slot 1 (15…28) gefolgt von ULCTRL 0 (30) desselben Clients: Slot 1 setzt `[29] = PTT_DOWN`
    (Symbol 30 ist zu dem Zeitpunkt noch `NOT_USED`), `phy_map_ulctrl` setzt wegen
    `[28] == DATA` kein `PTT_UP` → PTT fällt für Symbol 29 ab und wird vor Symbol 30 nicht wieder
    gesetzt.
  - ULCTRL 0 (30) und ULCTRL 1 (32) desselben Clients: `[31] = PTT_DOWN` bleibt stehen.
  - `PTT_DOWN` an Position 63 nach Slot 3 wird durch die Abbildung von Slot 0 des Folge-Subframes
    zu `DATA` überschrieben (`ue.c:694-698`).
- In der FPGA-Lösung kann PTT (bzw. TX-Enable/TXNRX des AD9361) sample-genau aus dem Symbolzähler
  abgeleitet werden; die µs-Verzögerungslogik entfällt.

---

## 13. Vollständige Liste der liquid-dsp-Aufrufe der Client-PHY

| Aufruf | Parameter im Client | Stelle |
|---|---|---|
| `ofdmframegen_create` | `(nfft=64, cp_len=4, taper_len=0, pilot_sc)` | `ue.c:49` |
| `ofdmframesync_create` | `(64, 4, 0, pilot_sc, _ue_rx_symbol_cb, phy)` | `ue.c:52` |
| `ofdmframegen_destroy`, `ofdmframesync_destroy` | – | `ue.c:97-98` |
| `ofdmframesync_find_data_start` | `(fs, rxbuf_time, num_samples)` | `ue.c:151` |
| `ofdmframesync_get_cfo` | `(fs)` | `ue.c:164,168,419,428,590`; `client.c:324`; `calib.c:110,244` |
| `ofdmframesync_set_cfo` | `(fs, cfo_filt)`, `(fs, 0)` | `ue.c:173,430` |
| `ofdmframesync_get_rssi` | `(fs)` | `ue.c:426`; `client.c:326`; `calib.c:112,283` |
| `ofdmframesync_reset` | `(fs)` | `ue.c:429` |
| `ofdmframesync_is_synced` | `(fs)` | `ue.c:575` |
| `ofdmframesync_execute` | `(fs, rxbuf_time, rx_sym ≤ 68)` | `ue.c:589` |
| `ofdmframesync_execute_nopilot` | `(fs, rxbuf_time, rx_sym ≤ 68)` | `ue.c:592` |
| `modem_create` | QPSK, QPSK, QAM16, QAM16, QAM64, QAM64, QAM256 | `common.c:47-53` |
| `modem_get_bps` | 2/2/4/4/6/6/8 | `common.c:123,131,174`; `ue.c:331,478,480,623,625,674,676` |
| `modem_demodulate_soft` | `(mcs_modem[mcs], rxdata_f[sym][i], &symbol, &llr[n])` | `common.c:182`; `ue.c:330` |
| `modem_modulate` | `(mcs_modem[mcs], data[k], &txdata_f[sf][sym][i])` bzw. `&subcarriers[i]` | `common.c:159`; `ue.c:488` |
| `fec_create` | `LIQUID_FEC_CONV_V27` / `LIQUID_FEC_CONV_V27P34`, `NULL` | `common.c:56-63` |
| `fec_get_enc_msg_length` | `(scheme, bytes)` | `common.c:83`; `ue.c:267,322,473,618,665` |
| `fec_get_rate` | 0,5 / 0,75 | `common.c:124,132` |
| `fec_decode_soft` | `(fec_ctrl, 6, llr, out)`; `(mcs_fec[mcs], blocksize/8, …)`; `(fec_ctrl, 3, …)` | `ue.c:198,286,336` |
| `fec_encode` | `(mcs_fec[0], 3, …)`; `(mcs_fec[mcs], blocksize/8, …)` | `ue.c:475,620,667` |
| `interleaver_create` | `(enc_size)` je MCS | `common.c:84` |
| `interleaver_decode_soft` | `(mcs_interlvr[mcs], demod_buf, deinterleaved_b)` | `ue.c:281` |
| `interleaver_encode` | `(mcs_interlvr[mcs], enc_b, interleaved_b)` | `ue.c:671` |
| `unscramble_data` | `(dlctrl_buf, 6)`; `(chan->data, 3)` | `ue.c:201,339` |
| `crc_validate_message` | `(LIQUID_CRC_8, dlctrl_buf, 5, key)`; über `lchan_verify_crc` CRC8/CRC16 | `ue.c:203`; `mac_channels.c:132,135` |
| `crc_generate_key` | `LIQUID_CRC_8` / `LIQUID_CRC_16` über `lchan_calc_crc` | `mac_channels.c:117,121` |
| `liquid_repack_bytes` | `(in, 8, enc_len, out, bps, num_repacked, &written)` | `ue.c:480,625,676` |
| `liquid_count_ones` | nur `PHY_TEST_BER` | `ue.c:294` |
| `ofdmframegen_reset` | `(fg)` | `ue.c:523,541` |
| `ofdmframegen_write_S0a` / `_S0b` / `_S1` | `(fg, txbuf_time)` | `ue.c:524,527,529` |
| `ofdmframegen_writesymbol` | `(fg, subcarriers, txbuf_time)` bzw. `(fg, txdata_f[sfn][sym], txbuf_time)` | `ue.c:492,542` |
| `ofdmframegen_writesymbol_nopilot` | `(fg, txdata_f[sfn][sym], txbuf_time)` | `ue.c:544` |

Innerhalb von liquid (implizit, für die HDL nachzubilden): `nco_crcf_create(LIQUID_NCO)`,
`nco_crcf_mix_down`, `nco_crcf_step`, `nco_crcf_set_frequency`, `nco_crcf_adjust_frequency`,
`nco_crcf_get_frequency`, `nco_crcf_reset`; `windowcf_create(68)`, `windowcf_push`,
`windowcf_read`; `msequence_create_default(8|6|7)`, `msequence_advance`,
`msequence_generate_symbol(ms,3)`, `msequence_reset`; `polyf_fit` (Ordnung 1 und 4), `polyf_val`;
FFT-Plan 64 vorwärts/rückwärts; `liquid_cexpjf`; libfec-`viterbi27`.

---

## 14. Konsequenzen für den HDL-Entwurf (aus dieser Analyse)

1. **Gleitkomma-Kern:** Die gesamte Sync-/Entzerrerkette rechnet in float32 (`cargf`, `cabsf`,
   `sqrtf`, `log10`, Matrixinversion in `polyf_fit`). Eine *bit*genaue Übereinstimmung einer
   Festkomma-HDL mit der C-Referenz ist dort nicht erreichbar; realistisch ist Bitgenauigkeit ab
   den Softbits bzw. ab den decodierten Bytes (Demapper-Quantisierung, Deinterleaver, Viterbi,
   CRC, Descrambler) und Toleranzvergleich davor.
2. **Kandidaten für die PS (ARM) statt PL:** Polynomglättung 4. Ordnung der Kanalschätzung
   (einmal je Frame), RSSI-Filter/AGC-Stellgröße (einmal je Frame, IIO-Zugriff),
   Start-Carrier-Sync mit LO-Nachstimmung.
3. **Feste Reihenfolgen** sind nachzubilden: Bin-Reihenfolge 0…63 für Mapping/Demapping,
   fftshift-Reihenfolge (ab Bin 32) für Pilotvorzeichen und Pilot-Fit, MSB-first-Bitpackung.
4. **Zu entscheidende Abweichungen von der Referenz** (jeweils Referenz patchen oder HDL
   „fehlerkompatibel" bauen): uninitialisierte letzte Softbits (7.2), Duplikat-Sample/NCO-Schritt
   beim Sync in Abhängigkeit von der Pufferaufteilung (4.3), float-Wandlung in
   `nco_crcf_constrain` inkl. undefiniertem Verhalten bei kleinen negativen Korrekturen (4.5),
   nicht standardkonforme CRC-8/CRC-16 mit 32-Bit-Register (6 Nr. 4 – diese **muss** nachgebildet
   werden, sonst keine Interoperabilität), UL-Altdaten in `txdata_f` bei MCS 1/3/5 (10.1),
   stale TX-Puffer bei `tx_symb` 49/54 (10.4), PTT-Lücken (12), `rx_offset`-Vorzeichen (11.2).
5. **Zeitverhalten:** Re-Sync einmal je 136 ms mit 14 Symbolen Suchfenster (gemessen: Reset bei
   Rahmen-Sample 3263, Akzeptanz bei 4215, siehe 4.6); Slot-Decodierung muss
   abgeschlossen sein, bevor `rxdata_f` nach 17 ms überschrieben wird (bzw. eigene Slot-Puffer in
   der PL).

## 15. Offene Punkte

- **OFFEN:** Sync-Verhalten (Detektionszeitpunkt, Fehlauslösungen von SEEKPLCP im Re-Sync-Fenster)
  bei Mehrwege-/Fading-Kanälen und bei Timing-Drift; gemessen wurde nur 1-Tap-Kanal mit AWGN/CFO
  (4.6). Die früheren offenen Punkte „Akzeptanzzeitpunkt von S1" und „Fehlauslösung durch die
  Pilot-only-Symbole 48…58" sind für diesen Kanal geklärt.
- **OFFEN:** Ergebnis von `nco_crcf_constrain` für sehr kleine negative Argumente auf dem
  ARM-Zielsystem des Originals (undefiniertes Verhalten, x86-64-Referenz liefert 0; 4.5).
- **OFFEN:** Bitgleichheit der CPU-spezifischen libfec-Viterbi-Varianten mit `viterbi27_port.c` (7.2).
- **OFFEN:** FFT-Implementierung eines Original-Builds auf dem Pluto (FFTW oder liquid-intern,
  `liquid.internal.h:762-779`) – hängt vom Build ab und beeinflusst die letzten float-Bits. Der
  Referenz-Build `fpga/ref/prefix` benutzt die liquid-interne FFT.
- **OFFEN:** Zeitliche Ausrichtung von TX- und RX-Puffer im Pluto-IIO-Pfad (Annahme der Software:
  gleiche Phase, `client.c:178-180`); für die PL durch einen gemeinsamen Sample-Zähler zu ersetzen.
- **OFFEN:** Neue Werte für `DL_UL_SHIFT_COMP_UE/BS` in der FPGA-Implementierung (11.1).
- **OFFEN:** Verhalten bei `--config` mit nichtleerem `pilot_symbols` (Zählfehler `config.c:80-84`,
  `malloc(nfft)` statt `SLOT_LEN`) – für die HDL nur die Default-Tabelle belegt.
- **OFFEN:** Bitfeld-Reihenfolge von `dlctrl_alloc_t` auf anderen Compilern/ABIs als GCC
  little-endian (auf x86-64 gemessen: Byte 0x21 → `h4` = 1, `l4` = 2; Abschnitt 6 Nr. 5).
- **OFFEN:** Lizenzrechtliche Einordnung einer HDL-Nachimplementierung (siehe Kopf des Dokuments).

## Verifikationsprotokoll

Adversariale Prüfung der Erstfassung gegen den Quelltext (HNAP4PlutoSDR `8c70b68`, liquid-dsp
`a255462`, libfec `b870f83`; alle im Dokument zitierten Quelldateien wurden vollständig bzw. in den
zitierten Funktionen vollständig gelesen) und gegen die gebaute C-Referenz `fpga/ref/prefix`
(x86-64, „portable"). Prüfprogramme: `fpga/scratch/03_check/` (`build.sh`, `tables.c`,
`crc_model.c`, `sync_sim.c`; `apply_fixes.py` dokumentiert die Textänderungen).

### Geprüft und bestätigt

- Parameter, Subträger-Belegung, Pilot-Tabellen DL/UL (1.1, 1.2) – Tabellen zusätzlich über
  `gen_pilot_symbols` der Referenz ausgegeben: DL `0 1 3 5 … 15 18 … 30 33 … 45 48 … 60`,
  UL `0 2 … 12 15 … 27 30 32 34 … 46 49 … 61`.
- DL-/UL-Subframe-Struktur, Versatz Pilotmuster/Datenslot im DL (6 Pilot- + 8 Nicht-Pilot-Symbole,
  Kapazität 512, genutzt 504; letztes Symbol nur Bins 0…19, 44…55) – nachgerechnet mit der
  `phy_mod`-Regel.
- MCS-Tabelle 7.1 (TBS, Bytes, `enc_len`, Softbits, QAM-Symbole, Interleaver M×N) – mit
  `get_tbs_size`, `fec_get_enc_msg_length` und den Interleaver-Objekten der Referenz nachgerechnet.
- Abbruchbedingung von `phy_demod_soft` und Zahl der fehlenden Softbits (2/2/4/4/6/4/8) – mit
  echtem `phy_demod_soft`-Aufruf bestätigt.
- Zustandsautomat `ofdmframesync` (SEEKPLCP/S0a/S0b/S1/RXSYMBOLS), Formeln für `s_hat`, `tau`,
  Grob-CFO, S1-Akzeptanz, Polynomglättung, Entzerrer, Pilot-Fit, CFO-Nachführung, NCO-Indexierung,
  Fensterindizes – Zeile für Zeile bestätigt.
- Erste SEEKPLCP-Auswertung direkt nach dem Reset (t = 1), S0a ein Sample nach der Detektion,
  S0b 32 Samples später – in der Simulation bestätigt.
- Duplikat-Sample/zusätzlicher NCO-Schritt nach `find_data_start` – gemessen (86 vs. 87 Schritte).
- Start der TX-Zähler (`tx_symbol` = 29 mit `USE_SIM`, 37 Hardware), `rx_symbol` = 62 nach Sync,
  Stillstand von `rx_symbol` auf 48 während der Suche – in der Simulation bestätigt (Hardware-Wert
  37 nur rechnerisch).
- DLCTRL-/Sync-Info-/ULCTRL-/RACH-Ketten, Scrambler-Masken, Bitfeld-Reihenfolge `h4`/`l4`,
  QPSK-/QAM-Demapper, QAM256-Tabellenüberlauf, Interleaver-Stufen, Punktierungsmatrix,
  Viterbi-Aufrufe, UL-Abbildung und `ul_symbol_alloc`-Logik inkl. der PTT-Befunde, TX-Thread-
  Timing, AGC, Carrier-Sync, `client-calib`, `test_cfo_estimation` – am Code bestätigt.
- Belegstellen (Datei:Zeile) stichprobenartig vollständig für `phy_ue.c`, `phy_common.c`,
  `phy_config.*`, `ofdmframesync.c`, `ofdmframegen.c`, `nco.c`, `client.c`, `mac_ue.c` geprüft.

### Korrigiert

| Nr. | Stelle | Fehler der Erstfassung | Korrektur |
|---|---|---|---|
| 1 | 6 Nr. 4, 7.2 Nr. 4, 8 | CRC-8/CRC-16 als gewöhnliche reflektierte CRC mit „Init ~0" beschrieben | liquid rechnet mit 32-Bit-Register; Ergebnis ≠ Standard-CRC. Modell und Prüfwerte ergänzt (gemessen) |
| 2 | 7.2 Nr. 1 | uninitialisierte Softbits würden stets verschoben und in den Viterbi eingehen | je MCS gemessen: MCS 3 unbeeinflusst (Füllbereich), MCS 1/5 unverschoben (letzte Codebits), MCS 0/2/4/6 an gemessene Positionen verschoben |
| 3 | 4.5 | NCO-Wandlung nur als „Asymmetrie" beschrieben | Faktor ist 2³² (nicht 2³² − 1); kleine negative Werte → undefiniertes Verhalten, x86-64 liefert 0; Messwerte ergänzt |
| 4 | 4.6, 15 | Akzeptanzzeitpunkt/Fehlauslösung als OFFEN | gemessen: Detektion t = 833, Akzeptanz t = 952 (letztes S1-Sample), keine Fehlauslösung in 177 Re-Syncs |
| 5 | 4.1 | `cfo_filt` als float-Rechnung mit 0,2/0,8 | double-Rechnung, Koeffizienten aus `0.8f` |
| 6 | 2.1, 4.1 | `rx_offset` 0…136, Rückgabe ≥ 0 | 1…136, Rückgabe ≥ 1 |
| 7 | 11.3 | Timing-Advance-Feld 8 Bit | 8 Bit nur in der Associate-Response, 13 Bit in der Timing-Advance-Nachricht |
| 8 | 12 | PTT-Startverzögerung ≈ 1594 µs | 1593 µs (Abschneiden auf `int`) |
| 9 | 7.3 | Zeilenangabe der QAM-Skalierung unvollständig | `RQAM*_ALPHA`-Aliase ergänzt |
| 10 | Kopf | „nichts gebaut oder simuliert" | Methode aktualisiert, Lizenzlage der Quellen ergänzt |

### Ergänzt

- S0/S1-Eigenschaften (32-Periodizität, Leistung 1,0, Vorzeichenbeispiele), Pilot-PN-Anfang,
  geschlossene Form des Pilot-Fits, Verhalten bei Null-Eingang, SEEKPLCP-Raster nach 16
  S1-Fehlversuchen, FFT-Variante des Referenz-Builds, V27-Polynomreihenfolge und Zweigmetrik,
  `rand()`-Füllbytes in `lchan_calc_crc`, UL-Altdaten in `txdata_f` bei MCS 1/3/5.

### Weiter offen

Siehe Abschnitt 15 (Mehrwege-/Fading-Verhalten des Sync, ARM-Verhalten von
`nco_crcf_constrain`, libfec-SIMD-Varianten, FFT-Variante des Originals, IIO-Pufferphase,
`DL_UL_SHIFT_COMP_*` für die PL, `--config` mit `pilot_symbols`, Bitfeld-ABI, Lizenzfrage).
Nicht nachgemessen (nur am Code geprüft): alles, was Pluto-Hardware, IIO, PTT-GPIO und den
MAC-Scheduler im Echtbetrieb betrifft (Abschnitte 9.3, 11.2, 12).
