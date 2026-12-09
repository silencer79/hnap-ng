# 02 – Basisstations-PHY (`phy_bs.c` / `phy_bs.h`) – vollständige Analyse

Stand der Quellen: HNAP4PlutoSDR `8c70b68`, Submodul `liquid-dsp` `a255462` (Fork
`HAMNET-Access-Protocol/liquid-dsp`, mit HNAP-spezifischen Erweiterungen in `ofdmframesync`),
Submodul `libfec` `b870f83`.

Alle Pfade relativ zu `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`. Schreibweise der Belege:
`Datei:Zeile`. Abkürzungen: `lq/` = `liquid-dsp/`.

Vollständig gelesen wurden: `src/phy/phy_bs.c`, `src/phy/phy_bs.h`, `src/phy/phy_common.c/.h`,
`src/phy/phy_config.c/.h`, `src/runtime/basestation.c`, `src/mac/mac_bs.c/.h`, `src/mac/mac_channels.c/.h`,
`src/mac/mac_config.h`, `src/platform/platform.h`, `src/platform/pluto.c/.h`,
`lq/src/multichannel/src/ofdmframegen.c`, `ofdmframesync.c` (Z. 1–1366), `ofdmframe.common.c`,
`lq/src/fec/src/fec_conv.c`, `fec_conv_punctured.c` (Z. 36–300), `interleaver.c`, `lq/src/random/src/scramble.c`,
`lq/src/modem/src/modem_qpsk.c`, `modem_qam.c`, Teile von `modem_common.c`, `pack_bytes.c`, `crc.c`, `msequence.c`, `nco.c`.
Nicht im Detail analysiert (hier als OFFEN bzw. Verweis markiert): Viterbi-Decoder in `libfec`, `polyf_fit`/Matrixinversion,
`platform_simulation.c`, die UE-Seite (`phy_ue.c`, nur punktuell zum Gegenprüfen gelesen).

Kennzeichnungen im Text:
- **[LIQUID]** = Aufruf in liquid-dsp (Funktion + Parameter).
- **[FALLE]** = Stelle, an der eine naive HDL-Umsetzung von der C-Referenz abweichen würde.
- **[OFFEN]** = nicht im Code belegt bzw. nicht abschließend geklärt.
- **[ABGELEITET]** = von mir aus dem Code berechnet (Python-Nachbildung/Handrechnung), nicht durch einen Lauf der C-Referenz bestätigt.
- **[VERIFIZIERT]** = in der adversarialen Prüfung zusätzlich durch einen Lauf gegen die gebaute C-Referenz
  (`fpga/ref/prefix`, liquid-Fork + libfec; Prüfprogramme `fpga/scratch/02_check/chk1.c … chk4.c`) bestätigt, siehe
  Abschnitt „Verifikationsprotokoll“ am Ende.

Lizenzen der analysierten Quellen (für eine HDL-Neuimplementierung relevant, da Tabellen/Algorithmen übernommen werden):
HNAP4PlutoSDR steht unter LGPL Version 3.0 (Dateikopf z. B. `src/phy/phy_bs.c:7-8`, `LICENSE:1-2`); liquid-dsp unter
MIT/X11 (`lq/LICENSE:1-3`, `lq/README.md:189`); libfec unter LGPL („copyright 2006 by Phil Karn, KA9Q“, `libfec/README:3-5`,
Lizenztext `libfec/lesser.txt` = LGPL Version 2.1). Eine rechtliche Bewertung für die HDL-Portierung ist **[OFFEN]**.

---

## 1. Parameter und abgeleitete Größen

### 1.1 Konstanten und Laufzeit-Konfiguration

| Größe | Wert (Default) | Beleg |
|---|---|---|
| `nfft` | 64 | `src/phy/phy_config.h:36`, `phy_config.c:98` |
| `cp_len` | 4 | `phy_config.h:37`, `phy_config.c:99` |
| `samplerate` | 256000 Hz | `phy_config.h:38`, `phy_config.c:100` |
| Taper-Länge | 0 (kein Fenster/Overlap) | `src/phy/phy_bs.c:52` (3. Argument von `ofdmframegen_create`) |
| `SLOT_LEN` | 14 OFDM-Symbole | `phy_config.h:41` |
| `NUM_SLOT` | 4 Datenslots je Subframe | `phy_config.h:42` |
| `SLOT_GUARD_INTERVAL` | 1 Symbol | `phy_config.h:43` |
| `NUM_ULCTRL_SLOT` | 2 | `phy_config.h:44` |
| `SUBFRAME_LEN` | 64 OFDM-Symbole | `phy_config.h:45` |
| `DLCTRL_LEN` | 2 OFDM-Symbole | `phy_config.h:46` |
| `SYNC_SYMBOLS` | 4 | `phy_config.h:47` |
| `FRAME_LEN` | 8 Subframes | `phy_config.h:48` |
| `DL_UL_SHIFT` | 34 Symbole | `phy_config.h:49` |
| `DL_UL_SHIFT_COMP_BS` | 9 Symbole (Hardware), 0 (`USE_SIM`) | `phy_config.h:64-71` |
| `MAX_USER` | 16 | `phy_config.h:50`, `src/mac/mac_config.h:36` |
| `NUM_MCS_SCHEMES` | 7 | `src/phy/phy_common.h:33` |
| `num_data_sc` / `num_pilot_sc` | 32 / 8 | `phy_config.c:122-123` |
| `pilot_symbols_per_slot` | 7 | `phy_config.c:124` |
| DL-/UL-Trägerfrequenz | 439,7 MHz / 434,9 MHz | `phy_config.h:32-33` |
| `USE_RX_SLOT_THREAD` | definiert, außer bei `SIM_LOG_BER` | `phy_config.h:23-29` |
| `USE_ROBUST_PILOT` | nirgends definiert → `#if` ergibt 0, es wird immer `gen_pilot_symbols()` benutzt; `gen_pilot_symbols_robust*` ist nur deklariert, nicht implementiert | `phy_bs.c:46-50`, `phy_common.h:110-111`, `phy_common.c:193` |

`nfft`, `cp_len`, `samplerate`, `subcarrier_alloc`, `pilot_symbols` sind **globale Laufzeitvariablen**
(`phy_config.h:78-88`), die per Config-Datei überschrieben werden können (`phy_config.c:24-91`).
**[FALLE]** Für die HDL muss entschieden werden, ob diese Größen fest (Default) oder parametrierbar sind.
**[FALLE]** Der Referenz-Build für Vektoren (`test_mac`, Harness unter `fpga/ref`) wird mit `USE_SIM` übersetzt; dort ist
`DL_UL_SHIFT_COMP_BS = 0` und der RX-Startwert `rx_symbol = 30` statt 21 [VERIFIZIERT: `chk2` meldet `sf=7 sym=30`].
**[FALLE]** `phy_config_load_file()` zählt in der `pilot_symbols`-Schleife fälschlich `num_data_sc++` hoch und setzt
`pilot_symbols_per_slot` nur auf 0 (`phy_config.c:79-88`); eine nicht-leere `pilot_symbols`-Liste in der Config
verändert also die TBS-Berechnung unbeabsichtigt. Die mitgelieferte `config.txt` hat `pilot_symbols = []`
(`config.txt`, Abschnitt `phy`), d. h. der Default bleibt aktiv.

### 1.2 Zeitgrößen [ABGELEITET]

| Größe | Wert |
|---|---|
| Samples je OFDM-Symbol | `nfft + cp_len` = 68 (`phy_bs.c:564`) |
| Symboldauer | 68 / 256000 = 265,625 µs |
| Subträgerabstand | 256000 / 64 = 4 kHz |
| Subframe | 64 Symbole = 4352 Samples = 17,0 ms |
| Frame | 8 Subframes = 34816 Samples = 136 ms |
| Sample-Puffer BS | `SYMBOLS_PER_BUF`·68 = 136 Samples (`src/runtime/basestation.c:42`, `:294`) |

### 1.3 Subträger-Belegung (Frequenzachse)

Default-Belegung (`phy_config.c:101-121`), identisch zur `config.txt`. Index = FFT-Bin (0 = DC, 1…31 positive,
32…63 negative Frequenzen); Typen `OFDMFRAME_SCTYPE_NULL=0`, `PILOT=1`, `DATA=2` (`lq/include/liquid.h:7573-7575`).

| FFT-Bin | Typ |
|---|---|
| 0…19 | DATA, außer 2, 7, 12, 17 = PILOT |
| 20…43 | NULL (24 Träger) |
| 44…63 | DATA, außer 46, 51, 56, 61 = PILOT |

→ 32 DATA, 8 PILOT, 24 NULL. **[FALLE]** Der DC-Träger (Bin 0) ist ein **Datenträger** (`phy_config.c:108-110`),
es gibt keinen DC-Null. Beim AD9361 (LO-Leakage/DC-Offset-Tracking) ist das zu beachten.

`phy->common->pilot_sc` ist eine Kopie von `subcarrier_alloc` (`phy_common.c:196`) und wird sowohl
für die Mapper (`phy_mod`, `phy_demod_soft`) als auch als Subträger-Allokation an `ofdmframegen`/`ofdmframesync` übergeben.

### 1.4 Pilot-Symbole (Zeitachse)

`pilot_symbols[i] = 1` für gerade `i` in 0…13 (`phy_config.c:125-127`; der Wert `DATA`=1 aus dem Enum
`{NOT_USED, DATA, PTT_UP, PTT_DOWN}` `phy_config.h:74` wird hier als `PILOT`=1 aus `{NO_PILOT, PILOT}`
`phy_common.h:50` interpretiert). Ein Slot hat also Pilot-Symbole an den Slot-Positionen 0, 2, 4, 6, 8, 10, 12.

`gen_pilot_symbols(common, is_bs=1)` (`phy_common.c:193-233`) belegt für die BS
`pilot_symbols_tx` = DL-Muster, `pilot_symbols_rx` = UL-Muster (`phy_common.c:202-204`):

- DL: Symbole 0…1 (DLCTRL) = PILOT (`:215`); je Slot `slot_start = DLCTRL_LEN + SLOT_GUARD_INTERVAL + slot_nr·(SLOT_LEN+SLOT_GUARD_INTERVAL)`
  = 3, 18, 33, 48 (`:218-221`).
  DL-Pilot-Symbole [VERIFIZIERT]: 0, 1, 3, 5, 7, 9, 11, 13, 15, 18, 20, …, 30, 33, 35, …, 45, 48, 50, …, 60 (30 Stück).
- UL: Slot-Starts 0, 15, 34, 49 (`:225-228`), ULCTRL-Symbole 30 und 32 = PILOT (`:231-232`).
  UL-Pilot-Symbole [VERIFIZIERT]: 0, 2, …, 12, 15, 17, …, 27, 30, 32, 34, 36, …, 46, 49, 51, …, 61 (ebenfalls 30 Stück).

---

## 2. Rahmenstruktur

### 2.1 Downlink-Subframe aus Sicht der BS-TX (Index = `common->tx_symbol`)

| Symbol | Inhalt | Beleg |
|---|---|---|
| 0…1 | DLCTRL (MCS 0, nur DATA-Träger, mit Piloten) | `phy_bs.c:257` |
| 2 | Guard (leer) | – |
| 3 | nur Piloten (Pilot-Symbol laut Muster, aber **keine** Daten gemappt) | `phy_common.c:219`, `phy_bs.c:212` |
| 4…17 | DL-Datenslot 0 | `phy_bs.c:212-213` |
| 18 | nur Piloten | wie oben |
| 19…32 | DL-Datenslot 1 | |
| 33 | nur Piloten | |
| 34…47 | DL-Datenslot 2 | |
| 48 | nur Piloten | |
| 49…62 | DL-Datenslot 3 (in Subframe 0 nicht nutzbar, s. u.) | |
| 63 | leer | |

**[FALLE] Versatz zwischen Daten-Mapping und Pilot-Muster im DL:** Das Daten-Mapping benutzt
`first_symb = DLCTRL_LEN+2+(SLOT_LEN+1)·slot_nr` = 4, 19, 34, 49 und
`last_symb = DLCTRL_LEN+2+(SLOT_LEN+1)·(slot_nr+1)-2` = 17, 32, 47, 62 (`phy_bs.c:212-213`),
das Pilot-Muster beginnt aber eine Position früher (3, 18, 33, 48; `phy_common.c:219`).
Folge [VERIFIZIERT mit `phy_map_dlslot()` für alle 7 MCS, `chk2`]: Innerhalb der 14 gemappten Symbole eines DL-Slots sind die Symbole mit Offset
1, 3, 5, 7, 9, 11 Pilot-Symbole (6 Stück, je 32 Datenträger), die Offsets 0, 2, 4, 6, 8, 10, 12, 13 sind
Nicht-Pilot-Symbole (8 Stück, je 40 Träger). Kapazität 6·32 + 8·40 = 512 ≥ 504 benötigte Symbole; das letzte
Symbol (Offset 13) wird nur mit 32 Modulationssymbolen (Bins 0…19, dann 44…55) belegt (MCS 0, 2, 4, 6); bei MCS 1 sind es
28 (Bins 0…19, 44…51), bei MCS 3 30 (bis Bin 53), bei MCS 5 31 (bis Bin 54). Die UE verwendet dieselbe
Formel (`src/phy/phy_ue.c:272-273`), das Verhalten ist also systemkonsistent, weicht aber von der in
`get_tbs_size()` unterstellten 7/7-Aufteilung (`phy_common.c:122`) ab. Ob das beabsichtigt ist: **[OFFEN]**.

Nur in **Subframe 0** (echter Subframe-Zähler `tx_subframe == 0`, nicht modulo 2) werden die Symbole 59…62
durch das Sync-Signal ersetzt (`phy_bs.c:530-538`):

| Symbol (Subframe 0) | Inhalt | Beleg |
|---|---|---|
| 59 = `SUBFRAME_LEN-1-SYNC_SYMBOLS` | S0a | `phy_bs.c:530-532` |
| 60 | S0b | `phy_bs.c:533-534` |
| 61 | S1 | `phy_bs.c:535-536` |
| 62 | Sync-Info-Symbol (rxgain/txgain + CRC8) | `phy_bs.c:537-538` |

Der MAC-Scheduler vergibt deshalb in Subframe 0 den DL-Slot 3 nicht (`src/mac/mac_bs.c:525-526`).

### 2.2 Uplink-Subframe aus Sicht der BS-RX (Index = `common->rx_symbol`)

| Symbol | Inhalt | Beleg |
|---|---|---|
| 0…13 | UL-Datenslot 0 | `phy_bs.c:331-332`, `:284` |
| 14 | Guard | |
| 15…28 | UL-Datenslot 1 | `phy_bs.c:285` |
| 29 | Guard | |
| 30 | ULCTRL-Slot 0 (1 Symbol) | `phy_bs.c:384-385`, `:301` |
| 31 | Guard | |
| 32 | ULCTRL-Slot 1 (1 Symbol) | `phy_bs.c:302` |
| 33 | Guard | |
| 34…47 | UL-Datenslot 2 (`+4` wegen ULCTRL) | `phy_bs.c:334-337`, `:286` |
| 48 | Guard | |
| 49…62 | UL-Datenslot 3 | `phy_bs.c:287` |
| 63 | leer | |

In **Subframe 0** ist der Bereich `rx_symbol ≥ SUBFRAME_LEN-SLOT_LEN-2 = 48` (Symbole 48…63) das
**Random-Access-Fenster** (`phy_bs.c:567`, `:576`); UL-Slot 3 wird dort nicht vergeben (`mac_bs.c:602-603`),
UL-Slot 1 in Subframe 0 ebenfalls nicht (Überlappung mit dem Sync-Slot der halbduplexen UE, `mac_bs.c:489-491`).

Im UL stimmen Daten-Mapping und Pilot-Muster überein (Slot-Starts 0/15/34/49 in beiden): 7 Pilot-Symbole à 32
+ 7 Nicht-Pilot-Symbole à 40 Träger = 504 Modulationssymbole je Slot – genau die Annahme von `get_tbs_size()`.

### 2.3 Lage UL relativ zu DL

Initialisierung (`phy_bs.c:77-79`, `phy_common.c:75-78`): `tx_subframe=0`, `tx_symbol=0`,
`rx_subframe = FRAME_LEN-1 = 7`, `rx_symbol = SUBFRAME_LEN - DL_UL_SHIFT - DL_UL_SHIFT_COMP_BS = 64-34-9 = 21`.

[ABGELEITET] Die RX-Zähler laufen den TX-Zählern damit um 64−21 = **43 Symbole** nach: UL-Symbol `(n, r)` wird in
dem Software-Takt verarbeitet, in dem DL-Symbol `(n, r+43)` (mit Übertrag in den nächsten Subframe) erzeugt wird.
Nominell (über die Luft) ist der UL um `DL_UL_SHIFT` = 34 Symbole gegen den DL verschoben; die zusätzlichen
9 Symbole kompensieren laut Kommentar FIR-/Puffer-Laufzeiten der Pluto-Kette (`phy_config.h:60-66`).
**[FALLE]** In einer FPGA-Implementierung entfallen die libiio-Kernelpuffer; `DL_UL_SHIFT_COMP_BS` (und ggf. ein
Sample-genauer Rest) muss für die LibreSDR-Kette neu bestimmt werden. **[OFFEN]**: Sample-genaue Herleitung der „9“.

---

## 3. Datenstrukturen

### 3.1 `struct PhyBS_s` (`src/phy/phy_bs.h:30-67`)

| Feld | Bedeutung | Verwendung |
|---|---|---|
| `PhyCommon common` | gemeinsame PHY-Objekte (s. 3.2) | überall |
| `ofdmframegen fg` | ein OFDM-Generator für den gesamten DL | `phy_bs.c:52`, `:163`, `:531-542` |
| `ofdmframesync fs_rach` | Synchronizer für das RA-Fenster; `NULL`, solange nicht angelegt bzw. nachdem er an einen Nutzer übergeben wurde | `phy_bs.c:55`, `:569-573`, `:438`, `:445` |
| `uint8_t** ulslot_assignments` | `[subframe%2][slot]` → userid der 4 UL-Datenslots | `phy_bs.c:275`, `:312` |
| `uint8_t** ulctrl_assignments` | `[subframe%2][ctrlslot]` → userid der 2 ULCTRL-Slots | `phy_bs.c:293`, `:375` |
| `uint8_t** ul_symbol_alloc` | `[subframe%2][symbol]` → userid je UL-OFDM-Symbol (0 = frei); wählt den Empfänger je Symbol | `phy_bs.c:284-287`, `:301-302`, `:596-602` |
| `dlctrl_alloc_t* dlctrl_buf` | DLCTRL-Nutzdaten; allokiert `(num_data_sc+num_pilot_sc)·DLCTRL_LEN/8` = 10 Byte, genutzt werden 6 | `phy_bs.c:58`, `:237-248` |
| `float complex* rach_buffer` | 64 entzerrte Frequenzwerte des RA-Datensymbols | `phy_bs.c:75`, `:35`, `:421` |
| `int rach_timing` | Timing-Offset der RA-Anfrage in Samples | `phy_bs.c:581`, `:36` |
| `int rach_remaining_samps` | initialisiert, sonst **unbenutzt** | `phy_bs.c:81` |
| `struct MacBS_s* mac` | Rückzeiger auf MAC | `phy_bs.c:114` |
| `pthread_cond_t* rx_slot_signal`, `int rx_slot_nr` | Übergabe an den Slot-Dekodier-Thread | `phy_bs.c:120`, `:462-464` |
| `int8_t rxgain, txgain` | im Sync-Info-Symbol gesendete Gain-Werte; Init −128, von `main` gesetzt | `phy_bs.c:83-84`, `basestation.c:319-320` |

### 3.2 `PhyCommon_s` (`src/phy/phy_common.h:54-83`)

| Feld | Bedeutung |
|---|---|
| `rx_subframe`, `rx_symbol`, `tx_subframe`, `tx_symbol` | Zähler (s. Abschnitt 7) |
| `tx_active` | nur UE; in der BS unbenutzt |
| `pilot_sc[64]` | Subträger-Typen (1.3) |
| `pilot_symbols_rx[64]`, `pilot_symbols_tx[64]` | Pilot-Symbol-Maske je Subframe-Symbol (1.4) |
| `txdata_f[2][64][64]` | TX-Frequenzbereichspuffer `[subframe%2][symbol][bin]`, `float complex` (`phy_common.c:29-39`) |
| `rxdata_f[64][64]` | RX-Frequenzbereichspuffer `[symbol][bin]` (nur ein Subframe!) |
| `mcs_modem[8]` | Modems je MCS (7 angelegt) |
| `fec_ctrl` | separater V27-Coder für Control-Slots (wegen paralleler Threads, `phy_common.h:76-77`) |
| `mcs_fec[8]`, `mcs_fec_scheme[8]` | FEC je MCS |
| `mcs_interlvr[8]` | Interleaver je MCS |

### 3.3 `dlctrl_alloc_t` (`phy_common.h:42-48`)

```c
typedef union { uint8_t byte; struct { uint8_t h4 : 4; uint8_t l4 : 4; }; } dlctrl_alloc_t;
```

**[FALLE] Nibble-Reihenfolge:** Mit GCC auf Little-Endian (x86 und ARM) liegt das zuerst deklarierte Bitfeld `h4`
in den **niederwertigen** Bits 3…0, `l4` in den Bits 7…4 – die Namen sind also irreführend. Mit einem
Testprogramm auf dem Analyse-Host (x86-64, gcc) verifiziert: `h4=0xA, l4=0x5` → `byte == 0x5A`.
Für die HDL gilt daher: `byte = (assignment[i+1] << 4) | assignment[i]`
[VERIFIZIERT über `phy_assign_dlctrl_*`: DL-Slots {2,3,4,5}, UL-Slots {6,7,8,9}, ULCTRL {10,11} → `dlctrl_buf` = `32 54 76 98 ba`]. Das Layout ist
implementierungsabhängig (C-Standard), für den Pluto-ARM-Build nicht separat ausgeführt, aber durch die
GCC-ABI (Little-Endian: erstes Bitfeld = LSB) festgelegt.

### 3.4 `LogicalChannel_s` (`src/mac/mac_channels.h:33-38`)

`payload_len` (Bytes inkl. CRC), `writepos`, `crc_type` (1 oder 2 **Bytes**, `mac_channels.c:30-33`, `:52`),
`data` (Byte-Array). Der CRC steht in den letzten `crc_type` Bytes (`mac_channels.c:116-123`).

---

## 4. Initialisierung

`phy_bs_init()` (`phy_bs.c:41-87`):

1. `phy_common_init()` (`phy_common.c:24-88`): Puffer anlegen und
   - **[LIQUID]** `modem_create(LIQUID_MODEM_QPSK)` für MCS 0, 1; `modem_create(LIQUID_MODEM_QAM16)` für MCS 2, 3;
     `modem_create(LIQUID_MODEM_QAM64)` für MCS 4, 5; `modem_create(LIQUID_MODEM_QAM256)` für MCS 6 (`phy_common.c:47-53`).
   - **[LIQUID]** `fec_create(LIQUID_FEC_CONV_V27, NULL)` für `fec_ctrl` und MCS 0, 2, 4, 6;
     `fec_create(LIQUID_FEC_CONV_V27P34, NULL)` für MCS 1, 3, 5 (`phy_common.c:56-63`).
   - **[LIQUID]** je MCS `interleaver_create(enc_size)` mit
     `enc_size = fec_get_enc_msg_length(scheme, get_tbs_size(phy,mcs)/8)` (`phy_common.c:81-85`).
2. `gen_pilot_symbols(phy->common, 1)` (`phy_bs.c:49`).
3. **[LIQUID]** `ofdmframegen_create(nfft=64, cp_len=4, taper_len=0, phy->common->pilot_sc)` (`phy_bs.c:52`).
4. Puffer für DLCTRL, Slot-Zuweisungen, `ul_symbol_alloc`, `rach_buffer` (`phy_bs.c:58-75`).
5. RX-Zählerstart (`phy_bs.c:78-79`), Gains = −128 (`phy_bs.c:83-84`).

`fs_rach` wird erst beim ersten RA-Fenster angelegt (`phy_bs.c:572`).

---

## 5. TX-Kette (Downlink)

### 5.1 Überblick

```
MAC-Scheduler-Thread (einmal je Subframe)            TX-Thread (je OFDM-Symbol)
---------------------------------------------         -----------------------------------
LogicalChannel (Bytes inkl. CRC16)                    phy_bs_write_symbol():
  -> fec_encode            (Faltungscode)               Sync-Symbole S0a/S0b/S1/Sync-Info ODER
  -> interleaver_encode    (Byte/Bit-Interleaver)       txdata_f[sfn%2][sym][0..63]
  -> liquid_repack_bytes   (8 bit -> bps bit)            -> ofdmframegen_writesymbol[_nopilot]
  -> phy_mod / modem_modulate                               (Pilot-Einfügung, Skalierung 1/sqrt(40),
  -> txdata_f[sfn%2][sym][bin]                               IFFT 64, CP 4)
                                                         -> 68 Zeitbereichs-Samples (float complex)
                                                         -> txdata_f[...] wird danach genullt
```

Der Frequenzbereichspuffer `txdata_f` ist die Schnittstelle zwischen beiden Threads. Er hat zwei Ebenen
(gerader/ungerader Subframe), damit der Scheduler den nächsten Subframe befüllen kann, während der aktuelle
gesendet wird (`phy_common.h:65-69`).

### 5.2 DL-Datenslot: `phy_map_dlslot()` (`phy_bs.c:172-228`)

Signatur: `int phy_map_dlslot(PhyBS phy, LogicalChannel chan, uint subframe, uint8_t slot_nr, uint userid, uint mcs)`;
`subframe` ist bereits `next_sfn%2` (`mac_bs.c:382`, `:556`), `userid` wird in der Funktion nicht benutzt.

| Schritt | Operation | Beleg |
|---|---|---|
| 0 | `blocksize = get_tbs_size(common, mcs)` (Bits); Abbruch mit −1, wenn `blocksize/8 != chan->payload_len` | `phy_bs.c:183-188` |
| 1 | CRC: **nicht in der PHY** – der CRC16 wurde von der MAC per `lchan_calc_crc()` in die letzten 2 Bytes geschrieben | `mac_bs.c:381`, `mac_channels.c:108-124` |
| 2 | Scrambling: **keines** für Datenslots | (kein `scramble_data`-Aufruf in `phy_map_dlslot`) |
| 3 | **[LIQUID]** `enc_len = fec_get_enc_msg_length(common->mcs_fec_scheme[mcs], chan->payload_len)` | `phy_bs.c:196` |
| 4 | **[LIQUID]** `fec_encode(common->mcs_fec[mcs], blocksize/8, chan->data, enc_b)` | `phy_bs.c:198` |
| 5 | **[LIQUID]** `interleaver_encode(common->mcs_interlvr[mcs], enc_b, interleaved_b)` | `phy_bs.c:203` |
| 6 | `num_repacked = ceil(enc_len·8.0 / bps)` mit **[LIQUID]** `modem_get_bps(common->mcs_modem[mcs])` | `phy_bs.c:207` |
| 7 | **[LIQUID]** `liquid_repack_bytes(interleaved_b, 8, enc_len, repacked_b, bps, num_repacked, &bytes_written)` | `phy_bs.c:209` |
| 8 | `first_symb = DLCTRL_LEN+2+(SLOT_LEN+1)·slot_nr`, `last_symb = DLCTRL_LEN+2+(SLOT_LEN+1)·(slot_nr+1)−2` | `phy_bs.c:212-213` |
| 9 | `phy_mod(common, subframe, 0, nfft-1, first_symb, last_symb, mcs, repacked_b, num_repacked, &total_samps)` | `phy_bs.c:216` |

#### CRC der MAC (zur Vollständigkeit, da für Bit-Vektoren nötig)

`lchan_calc_crc()` (`mac_channels.c:108-124`): füllt zunächst `data[writepos+1 … payload_len-1]` mit `rand()`
(Robustheits-Padding; **[FALLE]** für Vektorvergleich müssen die Nutzbytes aus der C-Referenz übernommen
werden, sie sind nicht deterministisch), dann
**[LIQUID]** `crc_generate_key(LIQUID_CRC_16, chan->data, payload_len-2)`; Ablage Big-Endian (High-Byte in
`data[payload_len-2]`). CRC8 analog mit **[LIQUID]** `crc_generate_key(LIQUID_CRC_8, data, payload_len-1)`.
Algorithmen (`lq/src/fec/src/crc.c:251-293`): bitweise, LSB-first (reflektiert), Ergebnis invertiert und auf 8 bzw. 16 Bit
maskiert; Polynome `CRC8_POLY 0x07`, `CRC16_POLY 0x8005` in bit-reversierter Form (0xE0 bzw. 0xA001;
`lq/include/liquid.internal.h:83-84`, `crc.c:255`, `:283`).

**[FALLE] Das ist kein Standard-CRC mit Startwert 0xFF/0xFFFF** [VERIFIZIERT, `chk1`/`chk3`]: Das Register ist ein
`unsigned int` (32 Bit) mit Startwert `~0` = 0xFFFFFFFF (`crc.c:254`, `:282`), geschoben wird über die volle Breite
(`key = (key>>1) ^ (poly & mask)`, `crc.c:261`, `:289`). Die Einsen aus den Bits oberhalb der CRC-Breite wandern während
der ersten Bytes in das CRC-Register nach. Ein 8- bzw. 16-Bit-Register mit Startwert „alle Einsen“ liefert daher
**andere** Werte (Gegenprobe: für 60 Byte Zufallsdaten liquid-CRC16 = 0x0359, Standard-CRC-16 init 0xFFFF/refin/refout/xorout
0xFFFF = 0xA60F; liquid-CRC8 = 0x21, Standard = 0x99). Äquivalente Beschreibungen:
- HDL-Variante 1 (direkt wie C): 32-Bit-Schieberegister, Startwert 0xFFFFFFFF, reflektiertes Polynom in den unteren Bits,
  je Byte `reg ^= byte`, dann 8× Schieben; Ergebnis `~reg[7:0]` bzw. `~reg[15:0]`.
- HDL-Variante 2 (für Nachrichten ≥ 4 Byte, d. h. CRC16 der Datenslots und CRC8 des DLCTRL über 5 Byte): reflektierter
  Standard-CRC mit Startwert **0**, wobei die **ersten 4 Nachrichtenbytes invertiert** werden, Ergebnis invertiert
  (für n = 4, 5, 60, 249 Byte gegen liquid bestätigt).
- Für die 2-Byte-Nachrichten (Sync-Info, ULCTRL, RA-Anfrage; CRC8 über `payload_len−1 = 2` Byte) gilt Variante 2 **nicht**
  (die restlichen Einsen stehen am Ende noch im Register): dort ist `CRC8 = CRC8_refl(init 0)(~b0, ~b1)` **ohne**
  Schluss-Invertierung (bestätigt: Bytes `46 00` → 0xDF). Am einfachsten Variante 1 implementieren.

#### Faltungscode (`lq/src/fec/src/fec_conv.c:79-132`, `fec_conv_punctured.c:88-158`)

- K = 7, R = 2 (`fec_conv.c:237-247`), Polynome `V27POLYA = 0x6d`, `V27POLYB = 0x4f` (`libfec/fec.h:13-14`,
  `lq/src/fec/src/fec_conv_poly.c:32-33`).
- Schieberegister `sr = (sr << 1) | bit`, Eingabebits **MSB-first** je Byte; Ausgabe je Eingabebit erst
  `parity(sr & poly[0])`, dann `parity(sr & poly[1])`, MSB-first in Bytes gepackt (`fec_conv.c:92-108`).
- Terminierung: K−1 = 6 Null-Bits (`fec_conv.c:110-121`), danach Auffüllen mit Null-Bits bis zur Bytegrenze (`:123-129`).
- Start `sr = 0` bei jedem Block (`fec_conv.c:85`) → Encoder ist zustandslos zwischen Blöcken.
- Rate 3/4 (`LIQUID_FEC_CONV_V27P34`): Punktierungsmatrix P = 3, Zeile Poly A `[1 1 0]`, Zeile Poly B `[1 0 1]`
  (`lq/src/fec/src/fec_conv_pmatrix.c:32-35`, `fec_conv_punctured.c:328-335`); Spaltenindex `p` läuft über Daten-
  **und** Tail-Bits durch (`fec_conv_punctured.c:112-145`).
- Längen: V27: `2·n + 2` Bytes (`lq/src/fec/src/fec.c:225`); V27P34: `fec_conv_get_enc_msg_len(n,7,3)`
  = `ceil((N + (N+2)/3)/8)` mit `N = 8n+6` (`fec.c:230`, `:324-341`).

#### Interleaver (`lq/src/fec/src/interleaver.c`)

Blockinterleaver über `n = enc_len` Bytes, `depth = 4` (`interleaver.c:85`),
`M = 1 + floor(sqrt(n))`, `N = n/M`, dann `N++` solange `n >= M·N` (`:88-91`).
`interleaver_encode` (`:123-134`): 1) Byte-Permutation `interleaver_permute(x, n, M, N)`, 2) maskierte
Permutation mit `(M, N+2, 0x0f)`, 3) `(M, N+4, 0x55)`, 4) `(M, N+8, 0x33)`. Permutationsvorschrift
(`:192-219`): für `i = 0 … n/2-1` wird `j = m·N + n'` (Start `m=0`, `n' = n/3`) fortgeschaltet bis `j < n/2`,
dann Tausch `x[2j+1] ↔ x[2i]`; die maskierten Varianten tauschen nur die Bits der Maske (`:254-284`).
Die Soft-Varianten arbeiten identisch auf 8 Softbits je Byte, Bit `k` der Maske ↔ Softbit-Index `k`
(MSB zuerst, `:287-321`). Der Deinterleaver wendet dieselben vier Schritte in umgekehrter Reihenfolge an (`:157-185`);
Hin- und Rückweg heben sich auf [VERIFIZIERT für alle 7 Blocklängen, `chk4`].
**[FALLE]** Bei **ungerader** Blocklänge (MCS 1, 3, 5: 125, 251, 377 Byte) wird das **letzte Byte nie vertauscht**
(Indizes laufen nur bis `2·(n/2)−1`, `:201-217`) [VERIFIZIERT].

#### Repacking (`lq/src/utility/src/pack_bytes.c:270-339`)

Bitstrom MSB-first aus den Bytes, je `bps` Bits ein Symbolwert (erstes Bit = MSB des Symbols). Ist die Bitzahl kein
Vielfaches von `bps`, wird das letzte Symbol rechts mit Nullen aufgefüllt (`:331-336`).

#### MCS-Tabelle [VERIFIZIERT mit `fec_get_rate`/`fec_get_enc_msg_length` der Referenz, `chk1`; Quellen `phy_common.c:47-71`, `:120-125`, `fec.c:225-341`, `:419-424`, `interleaver.c:88-91`]

`get_tbs_size()`: `symbols = (SLOT_LEN−7)·(32+8) + 7·32 = 504`; `enc_bits = 504·bps`;
`TBS = (enc_bits − 16)·rate` (Bits, `float`→`int`), genutzt wird `TBS/8` (Ganzzahldivision) als Payload-Länge in Bytes.

| MCS | Modem | bps | FEC | TBS [bit] | Payload [Byte] (inkl. 2 Byte CRC16) | codierte Bits (ohne Pad) | `enc_len` [Byte] | `num_repacked` | Interleaver M×N |
|---|---|---|---|---|---|---|---|---|---|
| 0 | QPSK | 2 | V27 (1/2) | 496 | 62 | 1004 | 126 | 504 | 12×11 |
| 1 | QPSK | 2 | V27P34 (3/4) | 744 | 93 | 1000 | 125 | 500 | 12×11 |
| 2 | QAM16 | 4 | V27 | 1000 | 125 | 2012 | 252 | 504 | 16×16 |
| 3 | QAM16 | 4 | V27P34 | 1500 | 187 (1500/8 abgeschnitten) | 2003 | 251 | 502 | 16×16 |
| 4 | QAM64 | 6 | V27 | 1504 | 188 | 3020 | 378 | 504 | 20×19 |
| 5 | QAM64 | 6 | V27P34 | 2256 | 282 | 3016 | 377 | 503 (letztes Symbol: 4 Datenbits + 2 Null-Bits) | 20×19 |
| 6 | QAM256 | 8 | V27 | 2008 | 251 | 4028 | 504 | 504 | 23×22 |

ULCTRL / Sync-Info / RA-Anfrage (`get_ulctrl_slot_size()`, `phy_common.c:128-134`): `(32·2 − 16)·0,5 = 24 bit`
= 3 Byte (2 Nutzbytes + CRC8) → 8 Byte codiert → 32 QPSK-Symbole = genau die 32 DATA-Träger eines Symbols.

Bei MCS 1, 3, 5 werden weniger als 504 Modulationssymbole erzeugt; die restlichen Träger des Slots bleiben 0
(siehe `phy_mod`-Abbruch und das Nullen des Puffers in 5.6).

### 5.3 Mapping: `phy_mod()` (`phy_common.c:151-166`)

```c
for (sym_idx = first_symb; sym_idx <= last_symb; sym_idx++)
  for (i = first_sc; i <= last_sc; i++)
    if ((pilot_symbols_tx[sym_idx] == NO_PILOT && pilot_sc[i] != OFDMFRAME_SCTYPE_NULL) ||
        (pilot_sc[i] == OFDMFRAME_SCTYPE_DATA)) {
      modem_modulate(mcs_modem[mcs], data[(*written_samps)++], &txdata_f[subframe][sym_idx][i]);
      if (*written_samps >= buf_len) return;
    }
```

- Reihenfolge: Symbol für Symbol, innerhalb eines Symbols **aufsteigender FFT-Bin-Index 0…63**
  (also erst DC und positive Frequenzen 0…19, dann negative 44…63) – kein fftshift.
- In Pilot-Symbolen nur DATA-Träger (32), in Nicht-Pilot-Symbolen DATA **und** PILOT-Träger (40).
- **[LIQUID]** `modem_modulate(common->mcs_modem[mcs], (uint)data[k], &txdata_f[subframe][sym_idx][i])` (`phy_common.c:159`).

Konstellationen:
- QPSK (`lq/src/modem/src/modem_qpsk.c:53-60`): `Re = (sym & 1) ? −1/√2 : +1/√2`, `Im = (sym & 2) ? −1/√2 : +1/√2`.
  Mit dem Repacking (erstes Bit = MSB): **erstes Bit → Vorzeichen Im, zweites Bit → Vorzeichen Re**, Bit 1 = negativ.
- QAM (`lq/src/modem/src/modem_qam.c:103-119`): `s_i = sym >> m_q` (obere Bits → I), `s_q = sym & (2^m_q − 1)` (untere Bits → Q),
  jeweils `gray_decode()`, Pegel `(2·s − M + 1)·alpha`; `alpha` = 1/√10 (QAM16), 1/√42 (QAM64), 1/√170 (QAM256)
  (`lq/include/liquid.internal.h:1325-1342`; Auswahl `modem_qam.c:57-64`). Moduliert wird über eine vorab berechnete
  Tabelle `symbol_map[sym]` (`modem_qam.c:89-91`, `modem_common.c:346-380`).
- Mittlere Symbolenergie in allen Fällen 1.
- [VERIFIZIERT, `chk1`] QPSK: Symbol 0 → (+,+), 1 → (−,+), 2 → (+,−), 3 → (−,−) (Re, Im; Betrag je 0,7071).
  QAM16 (Pegel in Einheiten von `alpha`, Format `sym:(I,Q)`): 0:(−3,−3) 1:(−3,−1) 2:(−3,+3) 3:(−3,+1) 4:(−1,−3) 5:(−1,−1)
  6:(−1,+3) 7:(−1,+1) 8:(+3,−3) 9:(+3,−1) 10:(+3,+3) 11:(+3,+1) 12:(+1,−3) 13:(+1,−1) 14:(+1,+3) 15:(+1,+1).
  QAM64: I-Pegel für `s_i` = 0…7: −7, −5, −1, −3, +7, +5, +1, +3. QAM256: Pegel für 4-Bit-Teilsymbol 0…15:
  −15, −13, −9, −11, −1, −3, −7, −5, +15, +13, +9, +11, +1, +3, +7, +5. (Vollständige Tabellen liegen als Dump unter
  `fpga/ref/liquid_dump/const_*.txt` bzw. `fpga/ref/vectors/tables/const_*.txt`.)

### 5.4 DL-Control: Zuweisung und `phy_map_dlctrl()`

**Inhalt** (`dlctrl_buf`, 6 Bytes; gesetzt durch die MAC über drei Funktionen):

| Byte | Bits 3…0 (`h4`) | Bits 7…4 (`l4`) | Setter |
|---|---|---|---|
| 0 | DL-Slot 0 userid | DL-Slot 1 userid | `phy_assign_dlctrl_dd()` `phy_bs.c:264-270` |
| 1 | DL-Slot 2 | DL-Slot 3 | dito |
| 2 | UL-Slot 0 | UL-Slot 1 | `phy_assign_dlctrl_ud()` `phy_bs.c:273-288` (Offset `NUM_SLOT/2`) |
| 3 | UL-Slot 2 | UL-Slot 3 | dito |
| 4 | ULCTRL-Slot 0 | ULCTRL-Slot 1 | `phy_assign_dlctrl_uc()` `phy_bs.c:291-304` (Offset `NUM_SLOT`) |
| 5 | CRC8 über Bytes 0…4 | | `phy_bs.c:240` |

userid 0 = unbenutzt (`USER_UNUSED`), 1 = Broadcast (`USER_BROADCAST`), 2…15 = Nutzer (`mac_config.h:53-56`).
Nibble-Lage siehe 3.3.

`phy_assign_dlctrl_ud()` und `_uc()` pflegen zusätzlich die BS-internen RX-Tabellen:
`ulslot_assignments[subframe]` / `ulctrl_assignments[subframe]` (Kopien, `phy_bs.c:275`, `:293`) und
`ul_symbol_alloc[subframe][…]`: Symbole 0…13 ← Slot 0, 15…28 ← Slot 1, 34…47 ← Slot 2, 49…62 ← Slot 3
(`phy_bs.c:284-287`), Symbol 30 ← ULCTRL 0, Symbol 32 ← ULCTRL 1 (`phy_bs.c:301-302`).

**Codierung** `phy_map_dlctrl(phy, subframe)` (`phy_bs.c:230-261`), `buf_size = (2·NUM_SLOT+NUM_ULCTRL_SLOT)/2 = 5`:

| Schritt | Operation | Beleg |
|---|---|---|
| 1 | **[LIQUID]** `dlctrl_buf[5].byte = crc_generate_key(LIQUID_CRC_8, (uint8_t*)dlctrl_buf, 5)` | `phy_bs.c:240` |
| 2 | **[LIQUID]** `scramble_data((uint8_t*)dlctrl_buf, 6)` – **in place** | `phy_bs.c:243` |
| 3 | **[LIQUID]** `enc_len = fec_get_enc_msg_length(mcs_fec_scheme[0], 6)` = 14 Byte | `phy_bs.c:246` |
| 4 | **[LIQUID]** `fec_encode(common->mcs_fec[0], 6, (uint8_t*)dlctrl_buf, buf_enc)` | `phy_bs.c:248` |
| 5 | kein Interleaving | – |
| 6 | **[LIQUID]** `liquid_repack_bytes(buf_enc, 8, 14, repacked_b, 2, 56, &bytes_written)` → 56 QPSK-Symbole | `phy_bs.c:252-254` |
| 7 | `phy_mod(common, subframe, 0, nfft-1, 0, DLCTRL_LEN-1, 0, repacked_b, 56, &total_samps)` | `phy_bs.c:257` |

Scrambler (`lq/src/random/src/scramble.c:33-53`): Byte `i` wird mit der Maske `{0xb4, 0x6a, 0x8b, 0xc5}[i mod 4]`
XOR-verknüpft (`lq/include/liquid.internal.h:1830-1833`).

[VERIFIZIERT mit `phy_map_dlctrl()`, `chk2`] 6 Byte → 96 + 12 Tail = 108 codierte Bits + 4 Pad-Bits = 112 Bit → 56 QPSK-Symbole. Symbole 0 und 1
sind Pilot-Symbole → nur DATA-Träger: 32 Symbole in OFDM-Symbol 0, 24 in OFDM-Symbol 1 (Bins 0…19 ohne Piloten = 16,
dann 44, 45, 47, 48, 49, 50, 52, 53); die übrigen 8 DATA-Träger von Symbol 1 bleiben 0.

**[FALLE]** Da in place gescrambelt wird, enthält `dlctrl_buf` nach dem Aufruf die gescrambelten Werte; weil alle
5 Bytes + CRC in jedem Scheduler-Lauf komplett neu geschrieben werden (`mac_bs.c:628-632`), bleibt das folgenlos.

### 5.5 Sync-Signal und Sync-Info

Nur in `tx_subframe == 0`, Symbole 59…62 (`phy_bs.c:530-538`):

| Symbol | Aufruf | Inhalt |
|---|---|---|
| 59 | **[LIQUID]** `ofdmframegen_reset(phy->fg)`; **[LIQUID]** `ofdmframegen_write_S0a(phy->fg, txbuf_time)` | 68 Samples `y[i] = s0[(i + M − 2·cp) mod M]`, d. h. Start bei `s0[56]` (`lq/…/ofdmframegen.c:237-250`) |
| 60 | **[LIQUID]** `ofdmframegen_write_S0b(phy->fg, txbuf_time)` | `y[i] = s0[(i + M − cp) mod M]`, Start bei `s0[60]` → nahtlose periodische Fortsetzung von S0a (`ofdmframegen.c:252-264`) |
| 61 | **[LIQUID]** `ofdmframegen_write_S1(phy->fg, txbuf_time)` | `s1` mit CP (letzte 4 Samples vorangestellt) (`ofdmframegen.c:266-272`, `:380-396`) |
| 62 | `phy_bs_write_sync_info(phy, txbuf_time)` | 1 OFDM-Symbol mit Gain-Information |

**Erzeugung von S0/S1** (`lq/src/multichannel/src/ofdmframe.common.c:41-167`), einmalig in `ofdmframegen_create`
(`ofdmframegen.c:145-146`):
- `m = liquid_nextpow2(64) = 6`; S0 nutzt `msequence_create_default(6)`, S1 `m+1 = 7` (`ofdmframe.common.c:50-55`, `:118-128`).
- Für jedes Bin `i = 0…63` (auch NULL-Träger verbrauchen Sequenzbits): `s = msequence_generate_symbol(ms, 3) & 1`
  (3 Bits ziehen, niederwertigstes verwenden; `ofdmframe.common.c:64`, `:137`).
- S0: `S0[i] = ±1` nur für **gerade** `i` auf Nicht-NULL-Trägern, sonst 0 (`:66-78`) → `M_S0 = 20`; Zeitbereich periodisch mit M/2 = 32.
- S1: `S1[i] = ±1` auf allen Nicht-NULL-Trägern (`:139-145`) → `M_S1 = 40`.
- `s0 = IFFT(S0)/sqrt(M_S0)`, `s1 = IFFT(S1)/sqrt(M_S1)`; IFFT unnormiert, `LIQUID_FFT_BACKWARD` (`:94-99`, `:161-166`).
- m-Sequenz (`lq/src/sequence/src/msequence.c:41-59`, `:166-177`): Register `v`, Startwert `a = 2^(m−1)`;
  `b = parity(v & g)`; `v = ((v << 1) | b) & (2^m − 1)`; Ausgabe `b`. Generatoren: m=6: `g=0x21`, m=7: `g=0x44`, m=8: `g=0x8E`.

[VERIFIZIERT: mit `msequence_create_default`/`msequence_generate_symbol` der Referenzbibliothek nachgerechnet (`chk1`) und
identisch zum Dump `fpga/ref/liquid_dump/s0_s1.txt`; `M_S0 = 20`, `M_S1 = 40`, `liquid_nextpow2(64) = 6`]
```
S0[0..19]  = +1 0 -1 0 -1 0 +1 0 -1 0 +1 0 -1 0 -1 0 -1 0 -1 0
S0[44..63] = -1 0 -1 0 +1 0 -1 0 +1 0 -1 0 -1 0 -1 0 -1 0 -1 0
S1[0..19]  = -1 -1 -1 -1 +1 +1 -1 -1 +1 +1 -1 +1 +1 -1 -1 -1 +1 +1 +1 -1
S1[44..63] = +1 -1 +1 -1 +1 -1 +1 +1 -1 +1 -1 -1 +1 -1 -1 +1 -1 +1 -1 -1
```
Zeitbereichswerte `s0[k]`, `s1[k]` (float) stehen im genannten Dump. Mittlere Leistung der erzeugten 68-Sample-Symbole in
der Referenz: S0a 0,973, S0b 0,982, S1 0,976, Sync-Info 1,002 (nominal 1; Abweichung durch den 68er-Ausschnitt).

**Sync-Info-Symbol** `phy_bs_write_sync_info()` (`phy_bs.c:123-164`):

| Schritt | Operation | Beleg |
|---|---|---|
| 1 | `blocksize = get_ulctrl_slot_size()` = 24 bit; `chan = lchan_create(3, CRC8)` | `phy_bs.c:131-133` |
| 2 | `data[0] = (uint8_t)rxgain`, `data[1] = (uint8_t)txgain` (int8, Zweierkomplement), `writepos = 2` | `phy_bs.c:135-137` |
| 3 | `lchan_calc_crc(chan)` → `data[2] = CRC8(data[0..1])` (kein Zufalls-Padding, da `writepos+1 == payload_len`) | `phy_bs.c:138`, `mac_channels.c:112-123` |
| 4 | **[LIQUID]** `scramble_data(chan->data, 3)` (Masken 0xb4, 0x6a, 0x8b) | `phy_bs.c:141` |
| 5 | **[LIQUID]** `fec_get_enc_msg_length(mcs_fec_scheme[0], 3)` = 8; **[LIQUID]** `fec_encode(common->mcs_fec[0], 3, chan->data, enc_b)` | `phy_bs.c:144-146` |
| 6 | **[LIQUID]** `liquid_repack_bytes(enc_b, 8, 8, repacked_b, 2, 32, &bytes_written)` | `phy_bs.c:149-152` |
| 7 | für `i = 0…63`: falls `pilot_sc[i] == DATA`: **[LIQUID]** `modem_modulate(mcs_modem[0], repacked_b[k++], &subcarriers[i])` | `phy_bs.c:157-161` |
| 8 | **[LIQUID]** `ofdmframegen_writesymbol(phy->fg, subcarriers, txbuf_time)` (mit Piloten) | `phy_bs.c:163` |

Kein Interleaving. Das lokale Array `subcarriers[nfft]` ist nicht initialisiert; das ist unkritisch, weil
`ofdmframegen_writesymbol` NULL- und PILOT-Träger selbst setzt (`ofdmframegen.c:292-301`).
(Nebenbei: `chan`, `enc_b`, `repacked_b` werden nicht freigegeben – Speicherleck einmal pro Frame, für die HDL irrelevant.)

### 5.6 OFDM-Symbolerzeugung: `phy_bs_write_symbol()` (`phy_bs.c:523-555`)

Pro Aufruf genau ein OFDM-Symbol (68 Samples) in `txbuf_time`:

```c
tx_symb = common->tx_symbol;  sfn = common->tx_subframe % 2;
if      (tx_subframe==0 && tx_symb==59) { ofdmframegen_reset(fg); ofdmframegen_write_S0a(fg, txbuf_time); }
else if (tx_subframe==0 && tx_symb==60)   ofdmframegen_write_S0b(fg, txbuf_time);
else if (tx_subframe==0 && tx_symb==61)   ofdmframegen_write_S1(fg, txbuf_time);
else if (tx_subframe==0 && tx_symb==62)   phy_bs_write_sync_info(phy, txbuf_time);
else if (pilot_symbols_tx[tx_symb]==PILOT) ofdmframegen_writesymbol(fg, txdata_f[sfn][tx_symb], txbuf_time);
else                                       ofdmframegen_writesymbol_nopilot(fg, txdata_f[sfn][tx_symb], txbuf_time);
memset(txdata_f[sfn][tx_symb], 0, sizeof(float complex)*nfft);
tx_symbol++; if (tx_symbol >= SUBFRAME_LEN) { tx_symbol = 0; tx_subframe = (tx_subframe+1) % FRAME_LEN; }
```

**[LIQUID]** `ofdmframegen_writesymbol(_q, _x, _y)` (`lq/src/multichannel/src/ofdmframegen.c:279-311`):
- Schleife `i = 0…63`, `k = (i + M/2) mod M` (Durchlauf also k = 32…63, 0…31):
  NULL → `X[k] = 0`; PILOT → `X[k] = (msequence_advance(ms_pilot) ? +1 : −1)·g_data`; DATA → `X[k] = _x[k]·g_data`.
- `g_data = 1/sqrt(M_pilot + M_data) = 1/sqrt(40)` (`ofdmframegen.c:165`).
- Pilot-Sequenz: `msequence_create_default(8)` (`ofdmframegen.c:168`); Pilot-Reihenfolge wegen `k`-Durchlauf:
  Bins **46, 51, 56, 61, 2, 7, 12, 17** [ABGELEITET].
- IFFT unnormiert (`FFT_DIR_BACKWARD`, `ofdmframegen.c:138`, `:307`), dann `ofdmframegen_gensymbol`
  (`:380-396`): CP = letzte 4 Samples vorangestellt; mit `taper_len = 0` kein Fenster/Overlap.

**[LIQUID]** `ofdmframegen_writesymbol_nopilot(_q, _x, _y)` (`ofdmframegen.c:317-346`): wie oben, aber PILOT-Träger
werden wie DATA behandelt (`X[k] = _x[k]·g_data`), die Pilot-Sequenz wird **nicht** weitergeschaltet.

Pegel [ABGELEITET]: bei 40 belegten Trägern mit |X|² = 1/40 und unnormierter IFFT ist die mittlere Leistung der
Zeit-Samples 1 (Effektivwert 1,0); S0/S1 ebenfalls Leistung 1. Skalierung zum DAC siehe Abschnitt 9.

**[FALLE] Pilot-Sequenz im DL läuft frei durch:** `ofdmframegen_reset()` (→ `msequence_reset`, `ofdmframegen.c:214-222`)
wird in der BS nur einmal pro Frame aufgerufen (Subframe 0, Symbol 59; `phy_bs.c:531`). S0a/S0b/S1 verbrauchen keine
Pilot-Bits. Das Sync-Info-Symbol (62) verwendet also die ersten 8 Bits nach Reset, danach wird in **jedem** Pilot-Symbol
des DL – auch in unbelegten Slots – um 8 Bits weitergeschaltet. [ABGELEITET] Pro Frame sind das 1 + 7·30 + 29 = 240
Pilot-Symbole = 1920 Bits bei Periode 255 (m = 8, Startzustand 0x80). Erste 32 Pilot-Bits nach Reset [VERIFIZIERT, `chk1`]:
`1 0 1 1 0 0 0 1 | 1 1 1 0 1 0 0 0 | 0 1 1 1 1 1 1 1 | 1 0 0 1 0 0 0 0` → Sync-Info-Symbol: Bins 46, 51, 56, 61, 2, 7, 12, 17 = `+ − + + − − − +`;
das nächste Pilot-Symbol (Subframe 1, Symbol 0) trägt `+ + + − + − − −` [beides VERIFIZIERT per FFT der von
`phy_bs_write_symbol()` erzeugten Zeit-Samples, `chk2`]. Da 1920 kein Vielfaches von 255 ist, wiederholt sich das Muster nur
dank des Resets frame-periodisch; die HDL braucht also entweder das LFSR mit Reset bei (Subframe 0, Symbol 59) oder eine
1920-Bit-Tabelle.
(Im UL setzt die UE die Sequenz dagegen vor jedem Pilot-Symbol zurück, `phy_ue.c:541` – passend zum
`ofdmframesync_reset_msequence` der BS, 6.1.)

**[FALLE] Piloten werden immer gesendet:** Da für jedes DL-Pilot-Symbol `ofdmframegen_writesymbol` aufgerufen wird,
strahlt die BS auf den 8 Pilot-Trägern auch dann, wenn `txdata_f` leer ist (mittlere Leistung eines leeren Pilot-Symbols
8/40 = 0,2 [VERIFIZIERT]). Nur Nicht-Pilot-Symbole ohne Daten sind
wirklich 0. Der DL ist ein Dauersender (FDD, kein PTT in der BS-Schleife).

**[FALLE] Einmal-Puffer:** `txdata_f[sfn][tx_symb]` wird nach jedem Symbol genullt (`phy_bs.c:547`). Verpasst der
Scheduler einen Subframe, werden DLCTRL und Slots nicht wiederholt, sondern leer (nur Piloten) gesendet.

---

## 6. RX-Kette (Uplink)

### 6.1 Hauptfunktion `phy_bs_rx_symbol()` (`phy_bs.c:561-623`)

Wird pro OFDM-Symbol mit genau 68 Zeit-Samples aufgerufen (feste Blockgröße, `phy_bs.c:557-560`). `sfn = common->rx_subframe`.

```
(A) sfn==0 && rx_symbol==48:  fs_rach != NULL ? ofdmframesync_reset(fs_rach)
                                              : fs_rach = ofdmframesync_create(64, 4, 0, pilot_sc, _ofdm_rx_rach_cb, phy)
(B) sfn==0 && rx_symbol>=48:  (RA-Fenster, Symbole 48..63 von Subframe 0)
      fs_rach && !ofdmframesync_is_synced(fs_rach):
          offset = ofdmframesync_find_data_start(fs_rach, rxbuf_time, 68)
          offset != -1:  rach_timing = offset + 68*(rx_symbol - (SUBFRAME_LEN-SLOT_LEN+SYNC_SYMBOLS-1))   // = rx_symbol - 53
                         ofdmframesync_execute(fs_rach, rxbuf_time+offset, 68-offset)
      sonst falls fs_rach (bereits synchron):
          rach_timing <= 0 ? ofdmframesync_execute(fs_rach, rxbuf_time, 68)
                           : ofdmframesync_execute(fs_rach, rxbuf_time, rach_timing % 68)
(C) sonst (normaler Empfang):
      userid = ul_symbol_alloc[sfn%2][rx_symbol]
      fs = mac_bs_get_receiver(mac, userid)            // NULL, wenn kein solcher Nutzer (auch userid 0)
      fs != NULL:
          rx_symbol==0 || ul_symbol_alloc[sfn%2][(rx_symbol-1)%64]==0  ->  ofdmframesync_reset_soft(fs)
          pilot_symbols_rx[rx_symbol]==PILOT:  ofdmframesync_reset_msequence(fs); ofdmframesync_execute(fs, rxbuf_time, 68)
          sonst:                               ofdmframesync_execute_nopilot(fs, rxbuf_time, 68)
(D) rx_symbol++; bei 64: rx_symbol=0, rx_subframe=(rx_subframe+1)%FRAME_LEN
```

Belege: (A) `phy_bs.c:567-574`; (B) `:576-593`; (C) `:594-615`; (D) `:617-622`.

Kernaussagen:
- **Pro Nutzer existiert ein eigenes `ofdmframesync`-Objekt** (`user_s.fs`, `src/mac/mac_bs.h:36`), das CFO (NCO),
  Kanalschätzung (`R[]`), Pilot-Phasen-/Gain-Zustand hält. Die BS wählt je OFDM-Symbol anhand von `ul_symbol_alloc`
  das Objekt des zugewiesenen Nutzers (`phy_bs.c:596-597`).
- **Symbole ohne Zuweisung werden gar nicht verarbeitet** (keine FFT, kein Callback, `rxdata_f` bleibt alt).
- Im RA-Fenster (Subframe 0, Symbole 48…63) findet **kein** normaler Empfang statt.
- `ofdmframesync_reset_soft` (HNAP-Erweiterung, `lq/…/ofdmframesync.c:393-397`): setzt nur die Pilot-m-Sequenz zurück
  und `first_pilots_received = 0` – CFO, Kanalschätzung, Timer, `phi_prime`, `p1_prime`, `g_prime`, `g1_prime` bleiben erhalten.
  Weil die Symbole 14, 29, 31, 33, 48 und 63 in `ul_symbol_alloc` nie beschrieben werden (immer 0, `phy_bs.c:284-287`,
  `:301-302`; per `chk2` geprüft), trifft die Bedingung `phy_bs.c:602` am ersten Symbol **jedes** UL-Slots und jedes
  ULCTRL-Symbols zu – auch wenn derselbe Nutzer zwei aufeinanderfolgende Slots belegt.
- `ofdmframesync_reset_msequence` (HNAP-Erweiterung, `ofdmframesync.c:384-387`): Pilot-Sequenz vor **jedem** UL-Pilot-Symbol
  auf Anfang → jedes UL-Pilot-Symbol trägt dieselben 8 Pilot-Werte (erste 8 Bits der m=8-Sequenz).

### 6.2 Wie synchronisiert die BS auf den UL?

**Nur einmal, beim Random Access.** Die UE sendet im RA-Fenster von Subframe 0 die Präambel S0a, S0b, S1 und ein
Datensymbol (UE-TX-Symbole 50, 51, 52, 53; `src/phy/phy_ue.c:522-531`). Die BS sucht sie mit einem frischen bzw.
zurückgesetzten `ofdmframesync` (`fs_rach`). Danach gilt:

1. `ofdmframesync_find_data_start()` (HNAP-Erweiterung, `ofdmframesync.c:411-461`) führt die Standard-Zustandsmaschine
   SEEKPLCP → PLCPSHORT0 → PLCPSHORT1 → PLCPLONG aus und liefert den Index des ersten Samples **nach** erkannter
   S1 (Zustand RXSYMBOLS) bzw. `_n`, wenn die Synchronisation genau mit dem letzten Sample erreicht wurde, sonst −1.
   Der Rückgabewert liegt damit immer in 1…68 (nie 0) und ist der Index des ersten Samples des RA-Datensymbols
   (inkl. dessen CP) im aktuellen 68er-Block [VERIFIZIERT, `chk2`].
2. `rach_timing = offset + 68·(rx_symbol − 53)` (`phy_bs.c:581`) ist der Versatz in Samples zwischen tatsächlichem
   Beginn des RA-Datensymbols und dem Sollbeginn (BS-Symbol 53, Sample 0). Positiv = UE zu spät.
   [VERIFIZIERT, `chk2`: rauscharme Präambel mit künstlicher Verzögerung d ergibt `rach_timing = d` für alle getesteten
   d = 0…140; bei d = 0 wird die Synchronisation mit dem letzten Sample von Symbol 52 erreicht → `offset = 68`,
   `rach_timing = 0`.]
3. Das RA-Datensymbol wird mit den restlichen `68−offset` Samples dieses Puffers und `rach_timing % 68` (= `offset`,
   solange `offset < 68` und `rx_symbol ≥ 53`) Samples des nächsten Puffers gelesen; bei `rach_timing ≤ 0` wird der ganze
   nächste Puffer eingespeist (`phy_bs.c:585`, `:589-592`); sobald 68 Samples beisammen sind, feuert der
   Callback `_ofdm_rx_rach_cb` (`phy_bs.c:32-39`), der `X` nach `rach_buffer` kopiert und `phy_bs_proc_rach(phy, rach_timing)` aufruft.
4. `phy_bs_proc_rach()` (`phy_bs.c:400-447`):
   - `timing_diff < 0` → Anfrage verwerfen, `fs_rach = NULL` (`:407-412`).
   - Demodulation: für `i = 0…63`, DATA-Träger: **[LIQUID]** `modem_demodulate_soft(mcs_modem[0], rach_buffer[i], &symbol, &demod_buf[k])`,
     `k += 2` (`:419-424`) – hier werden alle 32 Symbole demoduliert (anders als in `phy_demod_soft`, s. 6.6).
   - **[LIQUID]** `fec_decode_soft(common->fec_ctrl, 3, demod_buf, chan->data)` (`:428`); kein Deinterleaving, kein Descrambling.
   - `lchan_verify_crc(chan)` (CRC8, `:433`); bei Erfolg: `rach_userid = data[0]`, `rach_try_cnt = data[1]`,
     **[LIQUID]** `ofdmframesync_set_cb(phy->fs_rach, _bs_rx_symbol_cb, phy)` (HNAP-Erweiterung, `ofdmframesync.c:287-293`),
     `mac_bs_add_new_ue(mac, rach_userid, rach_try_cnt, phy->fs_rach, timing_diff)` (`:434-438`).
   - In jedem Fall `phy->fs_rach = NULL` (`:445`) – das Objekt gehört nun dem neuen Nutzer (oder ist verwaist, wenn CRC falsch).
5. Die MAC legt den Nutzer an, speichert `fs` und `timingadvance = timing_diff` und stellt eine Associate-Response mit
   dem Timing-Advance in die Broadcast-Queue (`src/mac/mac_bs.c:108-151`).

**Symbol-Timing nach dem RA** [ABGELEITET aus `phy_bs.c:585-592`, `ofdmframesync.c:876-913`]: Nach dem RA-Datensymbol
steht der interne `timer` des Synchronizers auf `M + cp_len = 68` (`ofdmframesync.c:910`). Vom Folgepuffer werden nur
`rach_timing % 68` Samples eingespeist, der Rest des BS-Puffers wird übersprungen (danach ist `fs_rach` ohnehin `NULL`). Alle späteren Aufrufe liefern genau
68 Samples pro BS-Symbol, sodass der Timer immer exakt am Ende eines BS-Symbolpuffers 0 erreicht. Damit ist das
FFT-Fenster des Nutzers ab jetzt **fest auf das BS-Symbolraster** gelegt: FFT über die Samples 4…67 des Puffers
(`memmove(x, &rc[cp_len - backoff], M)` mit `backoff = 0`, `ofdmframesync.c:886`, `:237`).
Die zeitliche Ausrichtung des UL-Signals auf dieses Raster geschieht ausschließlich über den **Timing-Advance der UE**;
die BS führt das Symboltiming später **nicht** nach. `mac_bs_update_timingadvance()` existiert (`mac_bs.c:216-225`),
wird aber nirgends aufgerufen (per `grep` über `src/` geprüft). Rest-Timingfehler erscheinen als lineare Phasenrampe
über der Frequenz und werden vom Pilot-Fit (6.3) kompensiert – bei nur 4 Samples CP und ohne Timing-Backoff ist die
Toleranz gegen zu spätes Eintreffen aber null. **[OFFEN]**: quantitatives Verhalten der UE-TA-Nachführung
(`src/runtime/client.c:199-231`) – gehört in die UE-Analyse.

**[FALLE] RA-Anfragen mit Verzögerung = k·68 Samples (k ≥ 1) gehen verloren** [VERIFIZIERT, `chk2`: d = 136 → `offset = 68`,
`rach_timing = 136`, Callback bleibt aus]: Wird die Synchronisation genau mit dem letzten Sample eines Blocks erreicht
(`offset = 68`) und ist `rx_symbol ≥ 53`, dann ist `rach_timing` ein positives Vielfaches von 68; der erste
`ofdmframesync_execute` erhält 0 Samples (`phy_bs.c:585`) und in allen Folgeaufrufen ist `rach_timing % 68 = 0`
(`phy_bs.c:592`) – das Datensymbol wird nie eingelesen, `fs_rach` bleibt bis zum nächsten RA-Fenster im Zustand RXSYMBOLS
hängen und wird dort zurückgesetzt (`phy_bs.c:569-570`). Nur der Sonderfall `rach_timing = 0` (perfektes Timing, Symbol 52)
funktioniert über den Zweig `rach_timing <= 0` (`phy_bs.c:589-590`). Eine HDL sollte stattdessen einen Restzähler führen
(das unbenutzte Feld `rach_remaining_samps` deutet auf diese ursprüngliche Absicht hin, `phy_bs.h:54-55`); das ist dann
eine bewusste Abweichung von der Referenz.

**[FALLE] Wiederholte Assoziation verwirft den neuen Synchronizer:** Kommt eine RA-Anfrage mit `rach_try_cnt > 0` und der
zuletzt vergebenen `rachuserid`, behält die MAC den **alten** `fs` des Nutzers (CFO, `R[]` aus der ersten RA) und
übernimmt nur das neue `timing_diff` (`mac_bs.c:115-122`); der frisch synchronisierte `fs_rach` wird nicht gespeichert
(Speicherleck, da `phy->fs_rach = NULL`, `phy_bs.c:445`). Gleiches gilt, wenn keine userid frei ist (`mac_bs.c:129-135`).
In der HDL muss für diesen Fall entschieden werden, ob der Nutzerkontext überschrieben wird (sinnvoll) oder wie in der
Referenz erhalten bleibt.

**Wertebereich des Timing-Advance:** `timing_diff` wird in der Associate-Response nur mit 8 Bit übertragen
(`timing_advance & 0xff`, `src/mac/mac_messages.c:90`; Feld `timing_advance : 8`, `src/mac/mac_messages.h:63`). RA-Anfragen mit
`rach_timing ≥ 256` Samples (1 ms) führen also zu einem falschen Timing-Advance bei der UE.

**[FALLE]** `ofdmframesync_find_data_start` schiebt das Sample mit dem zurückgegebenen Index bereits in den
Eingangspuffer und schaltet den NCO einen Schritt weiter, bevor es zurückkehrt (`ofdmframesync.c:417-450`); der
anschließende `ofdmframesync_execute(fs_rach, rxbuf_time+offset, …)` verarbeitet dasselbe Sample erneut. Für den
Fensterinhalt ist das folgenlos (68er-Schiebefenster), der NCO hat aber einen Phasenschritt mehr gemacht
(konstanter Phasenversatz `nu_hat`, wird vom Pilot-Fit entfernt). Eine bitgenaue Nachbildung muss das berücksichtigen.

### 6.3 Innenleben von `ofdmframesync` (Erfassung, CFO, Kanalschätzung, Entzerrung)

Objektzustand: `lq/src/multichannel/src/ofdmframesync.c:44-135`. Skalierungen bei M = 64 (`:207-209`):
`g_data = sqrt(64)/sqrt(40)`, `g_S0 = sqrt(64)/sqrt(20)`, `g_S1 = sqrt(64)/sqrt(40)`. Schwellwerte für M > 44:
`plcp_detect_thresh = 0,35`, `plcp_sync_thresh = 0,30` (`:375-376`). Timing-Backoff ist im Fork abgeschaltet
(`backoff = 0`, `B[i] = 1`, `:237-241`). NCO: `nco_crcf_create(LIQUID_NCO)` (`:252`) – Tabellen-NCO mit 1024 Sinus-Stützstellen
und 32-Bit-Phasenakkumulator (`uint32_t theta, d_theta`; `lq/src/nco/src/nco.c:40-42`, `:64`, `:137-140`, `:168-180`) – das ist
direkt als DDS in HDL abbildbar; Pilot-Sequenz `msequence_create_default(8)` (`:255`).
NCO-Details (`lq/src/nco/src/nco.c`): Tabelle `sintab[i] = sin(2π·i/1024)` (`:63-64`); Tabellenindex mit Rundung
`((theta + 2^21) >> 22) & 0x3ff` (`:359-363`); Kosinus = `sintab[(index+256) & 0x3ff]` (`:178-179`); keine Interpolation.
Umrechnung rad → uint32 in `nco_crcf_constrain` (`:343-356`): `p = θ·0,159154943…` (float), Nachkommaanteil auf [0,1),
dann `(uint32_t)(fpart · 0xffffffff)`. `set_frequency` **ersetzt** `d_theta` (`:109-113`), `adjust_frequency` **addiert**
modulo 2^32 (`:116-120`). **[FALLE]** Wegen der float-Zwischenrechnung werden **negative** Frequenzkorrekturen grob
quantisiert (fpart knapp unter 1,0 hat nur ≈ 2^-24 Auflösung): [VERIFIZIERT, `chk3`] `set_frequency(+1e-6)` → +0,9992e-6,
`set_frequency(−1e-6)` → −1,2557e-6, `set_frequency(−1e-8)` → 0. Die CFO-Feinregelung (Schritt (e) 6) ist dadurch in der
Referenz leicht unsymmetrisch; eine Festkomma-HDL kann und soll das nicht nachbilden (Toleranzvergleich).

Jedes Eingangssample wird – außer im Zustand SEEKPLCP – erst mit dem NCO heruntergemischt
(`nco_crcf_mix_down`: `y = x·conj(e^{jθ})`, dann `nco_crcf_step`: `θ += dθ`; `ofdmframesync.c:473-476`, `nco.c:137-140`, `:251-262`)
und dann in ein Schiebefenster der Länge `M + cp_len = 68` geschoben (`windowcf_push`, `:479`, `:196`).

**(a) Detektion – `ofdmframesync_execute_seekplcp()`** (`:580-653`): alle `M = 64` Samples:
- `g = M / Σ_{i=cp…M+cp-1} |rc[i]|²` (Leistungsnormierung, `:596-601`), gespeichert als `g0` (`:630`; daraus RSSI `−10·log10(g0)`, `:558-561`).
- `G0a = FFT(rc[cp…]) · conj(S0) · sqrt(M_S0)/M` auf geraden Nicht-NULL-Trägern (`ofdmframesync_estimate_gain_S0`, `:979-1006`).
- Metrik `s_hat = g · Σ_{i gerade} G0a[(i+2) mod M]·conj(G0a[i]) / M_S0` (`:955-973`, `:617-618`).
- `tau_hat = arg(s_hat)·M2/(2π)`; falls `|s_hat| > 0,35`: `timer = (M + round(tau_hat)) mod M2 + M`, Zustand PLCPSHORT0 (`:620-639`).

**(b) S0a – `ofdmframesync_execute_S0a()`** (`:656-701`): `timer++`, weiter sobald `timer ≥ M2`. **[FALLE]** Da der Timer
aus (a) bereits ≥ 64 ist, wird S0a schon beim **nächsten Sample** ausgewertet (die im Kommentar `:638` beabsichtigte
Verzögerung wirkt nicht). `s_hat_0` = Metrik·`g0`; Zustand PLCPSHORT1, `timer = 0`. Die aus `tau_hat` berechnete Timer-Voreinstellung aus (a)
ist damit wirkungslos; Zeitablauf ab Detektion bei Sample n0: S0a-Auswertung bei n0+1, S0b-Auswertung bei n0+33,
S1-Auswertung bei n0+33+68−round(tau') (siehe (c)).

**(c) S0b + CFO – `ofdmframesync_execute_S0b()`** (`:704-782`): nach weiteren `M2 = 32` Samples:
- `G0b`, `s_hat_1` wie oben; `timer = M + cp_len − backoff − round(arg(s_hat_0 + s_hat_1)·M2/(2π))` (`:713`, `:742-743`).
- **CFO-Grobschätzung** im Zeitbereich (ML): `t0 = Σ_{i=0}^{M2-1} conj(rc[i])·s0[i]·rc[i+M2]·conj(s0[i+M2])`,
  `nu_hat = arg(t0)/M2` [rad/Sample] (`:766-771`); `nco_crcf_set_frequency(nco_rx, nu_hat)` (`:779`).
  [ABGELEITET] Eindeutigkeitsbereich ±π/32 rad/Sample = ±4 kHz bei 256 kS/s (ein Subträgerabstand).
- Zustand PLCPLONG.

**(d) S1 + Kanalschätzung – `ofdmframesync_execute_S1()`** (`:784-874`): Timer läuft herunter; bei 0:
- `G = FFT(rc[cp…]) · conj(S1) · sqrt(M_S1)/M` auf Nicht-NULL-Trägern (`ofdmframesync_estimate_gain_S1`, `:1012-1038`).
- `g_hat = g0 · Σ_i G[(i+1) mod M]·conj(G[i]) / M_S1` (`:803-813`).
- Akzeptanz, wenn `|g_hat| > 0,30` **und** `|arg(g_hat)| < 0,1π` (`:822`): Zustand RXSYMBOLS, `timer = M + cp_len + backoff = 68`,
  `num_symbols = 0`; `G[i] *= M/sqrt(M_pilot+M_data)` (`:830-834`);
  Glättung `ofdmframesync_estimate_eqgain_poly(q, 4)` (`:843-846`): Betrag und (entrollte) Phase von `G` über die 40 belegten
  Träger (Frequenzachse `k/M`, fftshift-Reihenfolge) je mit einem Polynom 4. Ordnung gefittet (**[LIQUID]** intern `polyf_fit`,
  `polyf_val`; `:1105-1187`), `G[i] = A(f)·e^{jθ(f)}`;
  **Entzerrerkoeffizienten** `R[i] = B[i]/G[i]` (`:852-853`).
- Sonst: `timer = M2` (halbes Symbol später erneut versuchen); nach 16 Fehlversuchen `ofdmframesync_reset` (`:865-873`).

**[FALLE] Kanalschätzung nur beim RA:** `R[]` wird ausschließlich aus der S1 der RA-Präambel berechnet. Im späteren
Betrieb sendet die UE keine S1 mehr; `R[]` bleibt für die gesamte Lebensdauer der Assoziation eingefroren. Nachgeführt
werden pro Pilot-Symbol nur eine **lineare** Phase und ein **linearer** Betrag über der Frequenz (siehe (e)).

**(e) Datensymbol mit Piloten – `ofdmframesync_execute_rxsymbols()` → `ofdmframesync_rxsymbol()`** (`:876-913`, `:1190-1322`):
bei `timer == 0`: `x = rc[cp_len…]` (64 Samples), FFT (unnormiert, vorwärts), dann
1. `X[i] *= R[i]` für alle `i` (`:1194-1195`).
2. Für die 8 Pilot-Träger in der Reihenfolge `k = (i + M2) mod M` (also 46, 51, 56, 61, 2, 7, 12, 17):
   `pilot = msequence_advance(ms_pilot) ? +1 : −1`; `x_polyfit[n] = k > M2 ? k − M : k` (Trägerindex mit Vorzeichen:
   −18, −13, −8, −3, 2, 7, 12, 17); `y_phase[n] = arg(X[k]·conj(pilot))`; `y_gain[n] = |X[k]|` (`:1207-1232`).
3. Phasen entrollen (`:1240-1245`); lineare Fits **[LIQUID]** `polyf_fit(x_polyfit, y_phase, 8, p_phase, 2)` und
   `polyf_fit(x_polyfit, y_gain, 8, p_gain, 2)` (`:1248-1251`).
4. Steigungsfilter: `p_phase[1] = 0,3·p_phase[1] + 0,7·p1_prime`; `p1_prime = p_phase[1]` (`:1254-1256`).
   `g_prime = p_gain[0]`, `g1_prime = p_gain[1]` (ungefiltert, `:1260-1261`). In Schritt 5 wird die **gefilterte** Steigung,
   aber der **ungefilterte** Achsenabschnitt `p_phase[0]` verwendet. `p1_prime` wird weder von `reset_soft` noch zwischen
   Slots zurückgesetzt (nur von `ofdmframesync_reset`, `:366`) – das Filter läuft über Slot-Grenzen hinweg.
5. Kompensation für alle Nicht-NULL-Träger: `fx = i > M2 ? i − M : i`;
   `X[i] *= exp(−j·(p_phase[0] + p_phase[1]·fx)) / (p_gain[0] + p_gain[1]·fx)`; NULL-Träger = 0 (`:1280-1290`).
6. **CFO-Feinregelung**: falls `first_pilots_received`: `dphi = p_phase[0] − phi_prime` (auf ±π entrollt),
   `cfo_correction = dphi / (num_symbols − last_pilot) / M · 0,1`; `nco_crcf_adjust_frequency(nco_rx, cfo_correction)` (`:1293-1307`).
7. `phi_prime = p_phase[0]`; `last_pilot = num_symbols`; `num_symbols++`; `first_pilots_received = 1` (`:1309-1315`).
8. Callback `callback(X, p, M, userdata)` (`:902-907`); `timer = 68` (`:910`).

Die Pilot-Träger selbst bleiben (entzerrt) in `X` stehen; sie werden vom Demapper übersprungen.

**(f) Datensymbol ohne Piloten – `ofdmframesync_execute_nopilot()` → `ofdmframesync_rxsymbol_nopilot()`**
(HNAP-Erweiterung, `:510-555`, `:915-952`, `:1326-1366`): `X[i] *= R[i]`, dann dieselbe Kompensation wie in Schritt 5
mit den **gespeicherten** Werten `phi_prime`, `p1_prime`, `g_prime`, `g1_prime`; `num_symbols++`; Callback; keine
CFO-Anpassung, kein Verbrauch von Pilot-Bits.

Konsequenzen für den UL-Slot (Pilot-Symbole an Slot-Offsets 0, 2, …, 12):
- Erstes Symbol jedes Slots ist ein Pilot-Symbol; davor `ofdmframesync_reset_soft` (falls das Vorgänger-Symbol unbelegt war)
  → dort keine CFO-Korrektur (kein Phasenvergleich über die Lücke), nur Neubestimmung von Phase/Gain.
- Zwischen zwei Pilot-Symbolen liegt `num_symbols − last_pilot = 2` → CFO-Korrektur = 0,1·Δφ/(2·64) rad/Sample.
- Der NCO läuft zwischen den Slots eines Nutzers **nicht** weiter (es werden keine Samples eingespeist); die Phase
  am Slot-Anfang ist daher beliebig und wird vom ersten Pilot-Symbol aufgefangen.
- Der auskommentierte Hinweis in `phy_bs.c:610` dokumentiert ein bekanntes Problem: wird ein zugewiesener Slot von der
  UE nicht genutzt, „korrigiert“ die BS den CFO anhand von Rauschen.

**[FALLE] Gleitkomma-Algorithmen:** `cargf`, `cabsf`, Phasen-Entrollen, Polynom-Fit per Matrixinversion (`polyf_fit`,
`lq/src/math/src/poly.common.c:46 ff.`), Division durch den Gain-Fit und der Tabellen-NCO sind in `float` gerechnet.
Eine HDL in Festkomma kann hier nicht bit-, sondern nur toleranzgenau gegen die C-Referenz verifiziert werden.
Für die 8 festen Pilot-Positionen lassen sich die linearen Fits als konstante Gewichtsvektoren vorberechnen
(x-Werte −18, −13, −8, −3, 2, 7, 12, 17 sind konstant). Vergleichskriterium: **[OFFEN]**.

### 6.4 Symbol-Callback `_bs_rx_symbol_cb()` (`phy_bs.c:451-519`)

Signatur (liquid-Callback): `int cb(float complex* X, unsigned char* p, uint M, void* userd)`.
`memcpy(common->rxdata_f[common->rx_symbol], X, 64·sizeof(float complex))` (`:456`), danach abhängig von `rx_symbol`:

| `rx_symbol` | Aktion | Beleg |
|---|---|---|
| 13 (`SLOT_LEN-1`) | Slot 0 fertig → `rx_slot_nr = 0`; `pthread_cond_signal(rx_slot_signal)` bzw. direkt `phy_bs_proc_slot(phy, 0)` | `:459-468` |
| 28 (`2*SLOT_LEN`) | Slot 1 fertig → `phy_bs_proc_slot(phy, 1)` | `:469-478` |
| 30 (`2*(SLOT_LEN+1)`) | `phy_bs_proc_ulctrl(phy, 0)` (immer inline im RX-Thread) | `:479-482` |
| 32 | `phy_bs_proc_ulctrl(phy, 1)` | `:483-486` |
| 47 (`2*(SLOT_LEN+1)+4+SLOT_LEN-1`) | Slot 2 fertig | `:487-496` |
| 62 (`3*(SLOT_LEN+1)+4+SLOT_LEN-1`) | Slot 3 fertig | `:497-506` |

Rückgabewert immer 0 (ein Wert ≠ 0 würde in liquid einen `ofdmframesync_reset` auslösen, `ofdmframesync.c:905-906`).
Der Callback läuft synchron innerhalb von `ofdmframesync_execute*`, also innerhalb von `phy_bs_rx_symbol()` und damit
**vor** dem Inkrement von `rx_symbol` (`phy_bs.c:618`); der Index ist also der des gerade empfangenen Symbols.

### 6.5 UL-Datenslot: `phy_bs_proc_slot(phy, slotnr)` (`phy_bs.c:307-366`)

| Schritt | Operation | Beleg |
|---|---|---|
| 1 | `sfn = rx_subframe % 2`; `userid = ulslot_assignments[sfn][slotnr]`; Abbruch bei `userid == 0` oder `mac->UE[userid] == NULL` | `:310-321` |
| 2 | `mcs = mac->UE[userid]->ul_mcs`; `blocksize = get_tbs_size(common, mcs)` | `:323-324` |
| 3 | **[LIQUID]** `buf_len = 8·fec_get_enc_msg_length(mcs_fec_scheme[mcs], blocksize/8)` (Anzahl Softbits) | `:326` |
| 4 | `first_symb = (SLOT_LEN+1)·slotnr`, `last_symb = (SLOT_LEN+1)·(slotnr+1)−2`; für `slotnr ≥ 2` beide `+4` | `:331-337` |
| 5 | `phy_demod_soft(common, 0, nfft-1, first_symb, last_symb, mcs, demod_buf, buf_len, &written_samps)` | `:338-339` |
| 6 | **[LIQUID]** `interleaver_decode_soft(common->mcs_interlvr[mcs], demod_buf, deinterleaved_b)` | `:343` |
| 7 | `chan = lchan_create(blocksize/8, CRC16)`; **[LIQUID]** `fec_decode_soft(common->mcs_fec[mcs], blocksize/8, deinterleaved_b, chan->data)` | `:346-347` |
| 8 | `mac_bs_rx_channel(phy->mac, chan, userid)` (CRC-Prüfung + Nachrichten-Parsing in der MAC; gibt `chan` frei) | `:358` |
| 9 | bei CRC-Fehler nur Log: **[LIQUID]** `ofdmframesync_get_cfo(fs)·samplerate/6.28` | `:359-363` |

Kein Descrambling für Datenslots. Viterbi (`lq/src/fec/src/fec_conv.c:172-203`, `fec_conv_punctured.c:224-274`):
Softbits 0…255 (0 = sichere „0“, 255 = sichere „1“, 127 = Auslöschung; `lq/include/liquid.h:1030-1032`);
bei V27P34 werden an punktierten Stellen Auslöschungen (127) eingefügt (`fec_conv_punctured.c:238-250`);
libfec-Aufrufe `init_viterbi27(vp, 0)`, `update_viterbi27_blk(vp, enc_bits, 8·n + 6)`, `chainback_viterbi27(vp, msg, 8·n, 0)`.
Der Decoder liest damit bei V27 genau `2·(8n+6)` Softbits (ULCTRL: 60 von 64; MCS 0: 1004 von 1008) und bei V27P34 genau
die Zahl der unpunktierten Codebits (MCS 1: 1000, MCS 3: 2003 von 2008, MCS 5: 3016); die Softbits der Pad-Bits am Blockende
werden nie gelesen. Der Referenz-Build unter `fpga/ref` übersetzt libfec mit `viterbi27_port.c` **und** `viterbi27_sse2.c`
(`fpga/ref/logs/libfec_make.log`); die Variante wird zur Laufzeit per `find_cpu_mode()` gewählt (`libfec/viterbi27.c:11-40`).
Metrikbreite/Traceback der Varianten und ob sie bitgleich entscheiden: **[OFFEN]**
(nicht Teil dieser Analyse).

### 6.6 Soft-Demapper `phy_demod_soft()` (`phy_common.c:170-190`)

Gleiche Träger-/Symbolreihenfolge wie `phy_mod` (aufsteigende FFT-Bins; in Pilot-Symbolen nur DATA-Träger), mit
`pilot_symbols_rx`:
**[LIQUID]** `modem_demodulate_soft(common->mcs_modem[mcs], common->rxdata_f[sym_idx][i], &symbol, &llr[*written_samps])`
(`phy_common.c:182`), `written_samps += bps`.

**[FALLE] Abbruchbedingung:** `if (*written_samps + bps >= num_llr) return;` (`phy_common.c:184`). Dadurch wird das
**letzte** Modulationssymbol nie demoduliert; die letzten `bps` (bzw. bei nicht aufgehender Teilung die restlichen)
Softbits bleiben **uninitialisiert** (`malloc` ohne Nullen, `phy_bs.c:327`, `:380`). Die Bedingung verhindert zugleich einen
Pufferüberlauf bei MCS 5 (das 503. Symbol würde die Softbits 3012…3017 schreiben, der Puffer hat 3016).
[VERIFIZIERT: Zählung per `chk1`, Lage nach dem Deinterleaver per `interleaver_decode_soft` mit Markerwerten, `chk4`]:

| Fall | `num_llr` | demodulierte Symbole | undefinierte Softbits (vor Deinterleaver) | Position am Viterbi-Eingang (nach Deinterleaver) | echte Codebits betroffen |
|---|---|---|---|---|---|
| ULCTRL (MCS 0) | 64 | 31 von 32 | 62, 63 | 62, 63 (kein Interleaver) | 0 (nur Pad-Bits, nicht gelesen) |
| MCS 0 | 1008 | 503 von 504 | 1006, 1007 | 86, 559 | 2 |
| MCS 1 | 1000 | 499 von 500 | 998, 999 | 998, 999 (letztes Byte wird nicht vertauscht) | 2 |
| MCS 2 | 2016 | 503 von 504 | 2012…2015 | 303, 668, 677, 1654 | 4 |
| MCS 3 | 2008 | 501 von 502 | 2004…2007 | 2004…2007 (letztes Byte wird nicht vertauscht) | 0 (nur Pad-Bits, nicht gelesen) |
| MCS 4 | 3024 | 503 von 504 | 3018…3023 | 1514, 2405, 2435, 2470, 2495, 2924 | 6 |
| MCS 5 | 3016 | 502 von 503 | 3012…3015 | 3012…3015 (letztes Byte wird nicht vertauscht) | 4 |
| MCS 6 | 4032 | 503 von 504 | 4024…4031 | 99, 149, 1942, 2073, 2524, 3200, 3322, 3919 | 8 |

Bei den Datenslots liegen die undefinierten Softbits **vor** dem Deinterleaver; nach `interleaver_decode_soft` landen sie
(außer bei MCS 3 und beim ULCTRL) auf echten Codebits. Die C-Referenz ist an diesen Stellen nicht deterministisch. Für die HDL-Verifikation
müssen diese Softbit-Positionen im Vergleich maskiert werden; funktional sinnvoll ist, das letzte Symbol in der HDL
korrekt zu demodulieren (weicht dann bewusst von der Referenz ab). `phy_bs_proc_rach` hat diesen Fehler nicht (`phy_bs.c:419-424`).

Softbit-Berechnung:
- QPSK (`lq/src/modem/src/modem_qpsk.c:77-108`): `soft[0] = clamp((int)(−2·Im(x)·5,8·16 + 127), 0, 255)`,
  `soft[1] = clamp((int)(−2·Re(x)·5,8·16 + 127), 0, 255)`; Konversion `float`→`int` schneidet Richtung 0 ab.
  Reihenfolge passend zum Mapping (erstes Bit ↔ Im).
- QAM16/64/256 (`lq/src/modem/src/modem_common.c:392-515`): Hard-Entscheidung, dann für jedes Bit minimale quadratische
  Distanz zu Symbolen mit Bit 0 bzw. 1 unter den `p = 4` nächsten Nachbarn des entschiedenen Symbols (Tabelle aus
  `modem_demodsoft_gentab(q, 4)`, `modem_qam.c:94-95`, `modem_common.c:606-666`), Startwerte `dmin = 8,0`;
  `soft[k] = clamp((int)((dmin_0[k] − dmin_1[k])·1,2·M·16 + 127), 0, 255)`, Bit `k = 0` = MSB des Symbols.
  Die Distanz des hart entschiedenen Symbols geht zusätzlich ein (`:472-477`); hat kein Kandidat das Gegenbit, bleibt
  `dmin = 8,0` und das Softbit sättigt auf 0 bzw. 255.
  **[FALLE]** Die Nachbartabelle hängt von Gleichstands-Auflösung bei `cabsf`-Distanzen ab (erste gefundene, `:659-662`);
  für Bitgenauigkeit sollte die Tabelle aus der C-Referenz gedumpt statt neu berechnet werden
  (Dumps: `fpga/ref/liquid_dump/softtab_16/64/256.txt`).
  **[FALLE] QAM256:** Die Tabelle ist `unsigned char` und wird mit dem „ungültig“-Wert `M` initialisiert (`:634-638`); für
  M = 256 läuft das auf 0 über, wodurch **Symbol 0 nie als Nachbar eingetragen wird** (`:651-654`) [VERIFIZIERT: im Dump
  `softtab_256.txt` kommt 0 nie vor; Empfang exakt auf Symbol 1 liefert für das LSB 255 statt der erwarteten 242, `chk3`].
  Eine neu berechnete „korrekte“ Nachbartabelle weicht also von der Referenz ab.

Die Softbits setzen voraus, dass `rxdata_f` nach der Entzerrung Einheits-Konstellationsenergie hat (Normierung über `R[]`
und den Pilot-Gain-Fit).

### 6.7 UL-Control: `phy_bs_proc_ulctrl(phy, slotnr)` (`phy_bs.c:369-397`)

| Schritt | Operation | Beleg |
|---|---|---|
| 1 | `userid = ulctrl_assignments[rx_subframe%2][slotnr]` (keine Prüfung auf 0 – implizit gesichert, da der Callback nur für existierende Nutzer feuert) | `:372-375` |
| 2 | `blocksize = get_ulctrl_slot_size()` = 24; `buf_len = 8·8 = 64` | `:377-380` |
| 3 | `first_symb = last_symb = (SLOT_LEN+1)·2 + 2·slotnr` = 30 bzw. 32 | `:384-385` |
| 4 | `phy_demod_soft(common, 0, nfft-1, first_symb, last_symb, 0, demod_buf, 64, &written_samps)` | `:387-388` |
| 5 | `chan = lchan_create(3, CRC8)`; **[LIQUID]** `fec_decode_soft(common->fec_ctrl, 3, demod_buf, chan->data)` | `:391-392` |
| 6 | `mac_bs_rx_channel(phy->mac, chan, userid)` | `:395` |

(`mac_bs_rx_channel` dereferenziert `mac->UE[userid]` ohne Prüfung, `mac_bs.c:332`, `:347-348`; ein Aufruf mit nicht
existierendem Nutzer wäre ein Absturz. In der HDL/PS-Schnittstelle userid-Gültigkeit explizit prüfen.)

Format: 1 OFDM-Symbol mit Piloten, 32 QPSK-Symbole auf den DATA-Trägern, V27 (1/2), 3 Byte (2 Byte MAC-Nachrichten
+ CRC8), **kein** Interleaving, **kein** Scrambling. Decoder ist `fec_ctrl` (eigenes Objekt, weil die Datenslots parallel
im Slot-Thread mit `mcs_fec[]` dekodiert werden, `phy_common.h:76-77`).

---

## 7. Zeitablauf, Threads, Zustandsvariablen

### 7.1 Threads der Basisstation (`src/runtime/basestation.c`)

| Thread | Funktion | Takt | Priorität / CPU |
|---|---|---|---|
| RX | `thread_phy_bs_rx` (`:111-139`): `platform_rx()` liefert 136 Samples → 2× `phy_bs_rx_symbol()` | je 2 Symbole (531 µs) | SCHED_FIFO 2, CPU 1 (`:383-386`) |
| TX | `thread_phy_bs_tx` (`:165-208`): `tx_push`, 2× `phy_bs_write_symbol()`, `tx_prep` | je 2 Symbole | SCHED_FIFO 2, CPU 1 (`:395-398`) |
| RX-Slot | `thread_phy_bs_rx_slot` (`:141-162`): wartet auf `rx_slot_signal`, ruft `phy_bs_proc_slot(phy, phy->rx_slot_nr)` | je empfangenem UL-Slot | SCHED_FIFO 1, CPU 0 (`:367-374`) |
| MAC | `thread_mac_bs_scheduler` (`:210-242`): wartet auf `scheduler_signal`, ruft `mac_bs_run_scheduler()` | 1× je Subframe | SCHED_FIFO 2, CPU 0 (`:407-410`) |
| TAP | `mac_bs_tap_rx_th` (`mac_bs.c:650 ff.`): Ethernet-Frames vom TAP-Device → `mac_bs_add_txdata()` | asynchron | normal, CPU 0 |

Zeitbudgets laut `TIMECHECK_STOP_CHECK`: RX- und TX-Puffer je 530 µs (`basestation.c:135`, `:201`), Slot-Dekodierung
und Scheduler je 3500 µs (`:158`, `:237`).

Start-Synchronisation: RX und TX warten an einer `pthread_barrier`; RX verwirft `KERNEL_BUF_RX+1 = 7` Puffer
(`basestation.c:122-127`), TX schiebt `KERNEL_BUF_TX+1 = 5` Null-Puffer (`:178-184`). Die feste Phasenlage zwischen
RX- und TX-Zählern hängt an dieser Startsequenz und den Kernel-Puffergrößen (→ `DL_UL_SHIFT_COMP_BS`).

### 7.2 TX-Schleife je Subframe (`basestation.c:186-206`)

```
for symbol = 0 .. SUBFRAME_LEN/2-1:            // 32 Iterationen je Subframe
    platform_tx_push()                         // den in der vorigen Iteration vorbereiteten Puffer abschicken
    platform_tx_prep(txbuf+buflen-0, 0, 0)     // INTER_SYMB_OFFSET = 0 -> wirkungslos
    phy_bs_write_symbol(phy, txbuf)            // Symbol 2*symbol
    phy_bs_write_symbol(phy, txbuf+68)         // Symbol 2*symbol+1
    platform_tx_prep(txbuf, 0, 136)            // in den IIO-Puffer kopieren (float -> int16)
    if symbol == 23: pthread_cond_signal(scheduler_signal)
```

Der Scheduler wird also geweckt, nachdem die TX-Symbole 46 und 47 erzeugt wurden (`tx_symbol == 48`). Er plant den
**nächsten** Subframe (`next_sfn = (tx_subframe+1) % FRAME_LEN`, weil `tx_symbol != 0`; `mac_bs.c:517-523`) und muss
fertig sein, bevor die TX-Schleife dessen Symbol 0 erzeugt: 16 Symbole ≈ 4,25 ms Zeit [ABGELEITET].

### 7.3 Ereignisse im TX-Subframe (Zähler `tx_subframe`, `tx_symbol`)

| `tx_symbol` | Ereignis |
|---|---|
| 0…1 | DLCTRL aus `txdata_f[sfn%2][0..1]` (vom Scheduler im vorigen Subframe befüllt) |
| 3, 18, 33, 48 | Pilot-only-Symbole |
| 4…17, 19…32, 34…47, 49…62 | DL-Slots 0…3 |
| 47 → 48 | Scheduler-Signal (nach Erzeugung von Symbol 47) |
| 59…62 (nur `tx_subframe == 0`) | S0a (mit `ofdmframegen_reset`), S0b, S1, Sync-Info |
| 63 → 0 | `tx_subframe = (tx_subframe+1) % 8` (`phy_bs.c:550-554`) |

### 7.4 Ereignisse im RX-Subframe (Zähler `rx_subframe`, `rx_symbol`)

| `rx_symbol` | Ereignis |
|---|---|
| 0…13 | UL-Slot 0; bei 13: Slot-Dekodierung anstoßen |
| 15…28 | UL-Slot 1; bei 28 anstoßen |
| 30 / 32 | ULCTRL 0 / 1, sofort dekodiert |
| 34…47 | UL-Slot 2; bei 47 anstoßen |
| 49…62 | UL-Slot 3; bei 62 anstoßen (nicht in Subframe 0) |
| 48 (nur `rx_subframe == 0`) | `fs_rach` anlegen/zurücksetzen |
| 48…63 (nur `rx_subframe == 0`) | RA-Suche; nominelle Lage der UE-Präambel: S0a 50, S0b 51, S1 52, Daten 53 |
| 63 → 0 | `rx_subframe = (rx_subframe+1) % 8` (`phy_bs.c:618-622`) |

### 7.5 Parität und Gültigkeit der Zuweisungstabellen [ABGELEITET]

Der Scheduler-Lauf in Subframe N (bei `tx_symbol` = 48, RX-Zähler dann bei `(N, 5)`) schreibt
`txdata_f[(N+1)%2]`, `ulslot_assignments[(N+1)%2]`, `ulctrl_assignments[(N+1)%2]`, `ul_symbol_alloc[(N+1)%2]`
(`mac_bs.c:628-632`). Der RX von UL-Subframe N−1 (gleiche Parität) ist zu diesem Zeitpunkt abgeschlossen, der von
Subframe N benutzt die andere Parität – die zwei Ebenen genügen also gerade. Die im DLCTRL von DL-Subframe N+1
gesendeten UL-Zuweisungen gelten für UL-Subframe N+1, der (Zählersicht) 43 Symbole später beginnt.

**[FALLE] Race im Slot-Thread:** `phy_bs_proc_slot()` liest `common->rx_subframe % 2` und `rxdata_f` erst, wenn der
Slot-Thread läuft (`phy_bs.c:310`). Für Slot 3 (Abschluss bei `rx_symbol` 62) wechselt `rx_subframe` schon zwei Symbole
(≈ 0,5 ms) später; kommt der Slot-Thread später dran, wird die falsche Paritätsebene gelesen. `pthread_cond_signal`
ohne Prädikat kann außerdem Weckrufe verlieren. In der HDL muss die Slot-Zuordnung (Parität, userid, MCS) beim
Slot-Ende **gelatcht** werden.

### 7.6 Zustandsvariablen im Überblick

| Variable | Ort | Geschrieben von | Gelesen von |
|---|---|---|---|
| `tx_subframe`, `tx_symbol` | `PhyCommon_s` | TX-Thread (`phy_bs.c:550-554`) | Scheduler (`mac_bs.c:517-530`) |
| `rx_subframe`, `rx_symbol` | `PhyCommon_s` | RX-Thread (`phy_bs.c:618-622`) | Callback, Slot-Thread, Log-Makros |
| `txdata_f[2][64][64]` | `PhyCommon_s` | Scheduler (`phy_mod`), TX-Thread (Nullen) | TX-Thread |
| `rxdata_f[64][64]` | `PhyCommon_s` | RX-Thread (Callback) | RX-Thread (ULCTRL), Slot-Thread |
| `dlctrl_buf[6]` | `PhyBS_s` | Scheduler | Scheduler |
| `ulslot_assignments`, `ulctrl_assignments`, `ul_symbol_alloc` | `PhyBS_s` | Scheduler | RX-Thread, Slot-Thread |
| `fs_rach`, `rach_timing`, `rach_buffer` | `PhyBS_s` | RX-Thread | RX-Thread |
| `rx_slot_nr` | `PhyBS_s` | RX-Thread (Callback) | Slot-Thread |
| je Nutzer `fs` (NCO-Phase/-Frequenz, `R[64]`, `phi_prime`, `p1_prime`, `g_prime`, `g1_prime`, `num_symbols`, `last_pilot`, `first_pilots_received`, `timer`, 68er-Fenster, Pilot-LFSR) | `user_s.fs` → `ofdmframesync_s` | RX-Thread | RX-Thread, Slot-Thread (nur Log) |
| je Nutzer `ul_mcs` | `user_s` | MAC | Slot-Thread (`phy_bs.c:323`) |
| Pilot-LFSR TX, (Taper-Postfix unbenutzt) | `ofdmframegen_s` | TX-Thread | TX-Thread |

---

## 8. Schnittstelle PHY ↔ MAC

### 8.1 MAC → PHY (Aufrufe aus `mac_bs_run_scheduler()`, `src/mac/mac_bs.c:502-648`)

| Funktion | Parameter | Zweck | Aufrufstelle |
|---|---|---|---|
| `get_tbs_size(phy->common, mcs)` | MCS | Kanalgröße in Bits | `mac_bs.c:371`, `:546`, `:618` |
| `phy_map_dlslot(phy, chan, subframe%2, slot, userid, mcs)` | fertiger `LogicalChannel` (inkl. CRC16) | DL-Slot codieren und mappen | `mac_bs.c:382`, `:556` |
| `phy_assign_dlctrl_dd(phy, dl_data_assignments[next_sfn])` | 4 userids | DL-Zuweisung ins DLCTRL | `mac_bs.c:628` |
| `phy_assign_dlctrl_ud(phy, next_sfn%2, ul_data_assignments[next_sfn])` | 4 userids | UL-Zuweisung + RX-Tabellen | `mac_bs.c:629` |
| `phy_assign_dlctrl_uc(phy, next_sfn%2, ul_ctrl_assignments[next_sfn])` | 2 userids | ULCTRL-Zuweisung + RX-Tabellen | `mac_bs.c:630` |
| `phy_map_dlctrl(phy, next_sfn%2)` | – | DLCTRL codieren und mappen | `mac_bs.c:632` |
| direkter Lesezugriff `phy->common->tx_symbol`, `tx_subframe` | – | Bestimmung von `next_sfn`, ULCTRL-Rotation | `mac_bs.c:517-530` |

Scheduler-Regeln, soweit sie die PHY-Belegung bestimmen:
- ULCTRL: `id = tx_subframe·2` (aktueller, **nicht** der geplante Subframe); Slot 0 → Nutzer `id`, Slot 1 → Nutzer `id+1`,
  falls vorhanden (`mac_bs.c:530-532`); eingetragen wird für `next_sfn = tx_subframe+1`, d. h. Nutzer `u` sendet sein ULCTRL
  in UL-Subframe `(u/2 + 1) mod 8`, Slot `u mod 2`. Jeder Nutzer 2…15 erhält damit einen ULCTRL-Slot pro Frame (136 ms).
- Broadcast: höchstens 1 DL-Slot je Subframe, immer MCS 0, im letzten verfügbaren Slot (`mac_bs.c:543-560`).
- DL-/UL-Slots: Round-Robin über aktive Nutzer mit Halbduplex-Überlappungsprüfung (`mac_bs.c:476-500`, `:566-625`).
- In `next_sfn == 0`: nur 3 DL-Slots (Sync) und 3 UL-Slots (RA), UL-Slot 1 gesperrt (`mac_bs.c:526`, `:603`, `:490`).

### 8.2 PHY → MAC

| Funktion | Parameter | Zweck | Aufrufstelle |
|---|---|---|---|
| `mac_bs_get_receiver(mac, userid)` → `ofdmframesync` | userid | Synchronizer des Nutzers holen (`NULL`, wenn Nutzer fehlt) | `phy_bs.c:597`, `:360`; Impl. `mac_bs.c:184-191` |
| `mac_bs_rx_channel(mac, chan, userid)` → 1/0 | dekodierter `LogicalChannel` | CRC prüfen, Nachrichten parsen, Statistik, `last_seen` | `phy_bs.c:358`, `:395`; Impl. `mac_bs.c:326-350` |
| `mac_bs_add_new_ue(mac, rachuserid, rach_try_cnt, fs, timing_diff)` | RA-Daten, Synchronizer, Timing in Samples | Nutzer anlegen, Associate-Response einreihen | `phy_bs.c:438`; Impl. `mac_bs.c:108-151` |
| direkter Lesezugriff `mac->UE[userid]`, `mac->UE[userid]->ul_mcs` | – | Existenzprüfung, UL-MCS | `phy_bs.c:317`, `:323` |

Verknüpfung: `phy_bs_set_mac_interface(phy, mac)` / `mac_bs_set_phy_interface(mac, phy)` (`phy_bs.c:112-115`,
`mac_bs.c:103-106`, `basestation.c:322-323`); Slot-Thread-Signal `phy_bs_set_rx_slot_th_signal(phy, &cond)` (`phy_bs.c:118-121`).

**[FALLE]** Die Grenze PHY/MAC ist nicht sauber: der **CRC** wird in der MAC erzeugt und geprüft (`lchan_calc_crc`,
`lchan_verify_crc`), das **`ofdmframesync`-Objekt gehört der MAC** (`user_s.fs`, wird in `ue_destroy` zerstört,
`mac_bs.c:55`), und die PHY liest MAC-Felder direkt. Für eine PL/PS-Aufteilung braucht es eine explizite
Schnittstelle: PS→PL: codierfertige Transportblöcke je (Subframe-Parität, Slot, MCS), 5 Zuweisungsbytes, je UL-Slot
(userid, MCS); PL→PS: dekodierte Blöcke (oder Softbits) je Slot/ULCTRL mit userid, RA-Ereignis (2 Datenbytes, CRC-Status,
`timing_diff`), dazu ein Kontext-Slot je Nutzer (bis 14 Nutzer) für den Synchronizer-Zustand.

---

## 9. Schnittstelle zur Plattform

Abstraktion `struct platform_s` (`src/platform/platform.h:53-61`): `platform_tx_push`, `platform_tx_prep(hw, buf, offset, num)`,
`platform_rx(hw, buf)`, `end`, `ptt_set_tx`, `ptt_set_rx`, `data`. `phy_bs.c` selbst ruft die Plattform **nicht** auf
(nur `#include`, `phy_bs.h:24`); die Kopplung erfolgt in `basestation.c`.

Pluto-Implementierung (`src/platform/pluto.c`):

| Aspekt | Verhalten | Beleg |
|---|---|---|
| TX-Skalierung | `int16 = (int16_t)(8196.0·Re)`, ebenso Im; Warnung bei \|Wert\| ≥ 4 | `pluto.c:219-226` |
| RX-Skalierung | `float = int16/2048.0` | `pluto.c:264` |
| Puffer | nicht-zyklische IIO-Puffer mit `buf_len` = 136 Samples; `KERNEL_BUF_TX = 4`, `KERNEL_BUF_RX = 6` | `pluto.c:345-350`, `:384-393`, `pluto.h:32-33` |
| Abtastrate | AD9361 `sampling_frequency = fs·8` (2,048 MS/s), anschließend `cf-ad9361-lpc`/`-dds-core-lpc` `sampling_frequency = fs` (256 kS/s) → 8-fache Dezimation/Interpolation in der Pluto-PL | `pluto.c:193`, `:362-364` |
| FIR | `filter_fir_en = 1` für RX und TX. Die Koeffizienten lädt nicht `pluto.c`, sondern das Startskript (`cat /root/AD9361_256kSPS.ftr > …/filter_fir_config`). Filterdatei: Datenrate 2,048 MS/s, `TX 3 GAIN 0 INT 4`, `RX 3 GAIN -6 DEC 4` | `pluto.c:335-341`, `startup_scripts/S90transceiver.sh:5`, `:16`, `AD9361_256kSPS.ftr:4-6` |
| Bandbreite | `rf_bandwidth` 1 703 632 Hz (RX) / 1 701 126 Hz (TX); per Config überschreibbar, wobei der Code die Schlüssel `tx_bandwdith`/`rx_bandwdith` (Tippfehler) liest, `config.txt` aber `rx_bandwidth` schreibt → der RX-Wert der Config wird ignoriert | `pluto.c:286`, `:292`, `:192`, `:319-320` |
| Gain | RX zunächst `slow_attack`, durch `pluto_set_rxgain()` auf `manual` + fester Wert (Default 70 dB); TX `hardwaregain` (Default 0 dB) | `pluto.c:369-373`, `:424-451`, `basestation.c:76-77`, `:309-310` |
| LO | TX = `dl_lo`, RX = `ul_lo` (FDD) | `basestation.c:311-312` |
| PTT | optional über MIO0-GPIO; in der BS-Schleife nicht verwendet | `pluto.c:473-499` |

**[FALLE]** TX-Faktor 8196 (nicht 8192) und RX-Faktor 1/2048 sind asymmetrisch; mit Effektivwert 1,0 des OFDM-Signals
(5.6) ergibt sich ein DAC-Effektivwert von ca. 8196 LSB (int16), also ≈ 12 dB Aussteuerungsreserve bis zur
16-Bit-Grenze. `(int16_t)` schneidet Richtung 0 ab (kein Runden, keine Sättigung; ab |Wert| ≥ 32768/8196 ≈ 3,998 läuft die
Konversion über, die Warnung kommt erst bei ≥ 4). Der Kommentar `pluto.c:217` („12-bit sample needs to be MSB aligned“)
bedeutet: der AD9361-DAC nutzt die oberen 12 der 16 Bit, effektiv also ≈ 512 LSB (12 Bit) Effektivwert. RX: der 12-Bit-ADC-Wert
liegt vorzeichenerweitert im int16, Vollaussteuerung ≙ ±1,0. Für bitgenaue TX-Vektoren ist der
Vergleichspunkt festzulegen (float vor der Skalierung oder int16 danach) – **[OFFEN]**.

**[OFFEN]** Ob das LibreSDR-Referenzdesign die 8×-Interpolation/Dezimation der Pluto-PL (`sampling_frequency`-Attribut
der `cf-ad9361`-Cores) enthält bzw. wie 256 kS/s dort erzeugt werden, ist in dieser Analyse nicht geprüft.

`platform_simulation.c` (Simulationsplattform für `test_mac`) wurde hier nicht analysiert – **[OFFEN]**; sie ist als
Quelle für Referenzvektoren relevant (`CMakeLists.txt:39-42`: Ziel `test_mac` mit `USE_SIM SIM_LOG_BER SIM_LOG_DELAY`,
dann `DL_UL_SHIFT_COMP_BS = 0` und kein Slot-Thread).

---

## 10. Vollständige Liste der liquid-dsp-Aufrufe der BS-PHY

### 10.1 Direkt in `phy_bs.c`

| Zeile | Aufruf | Parameter |
|---|---|---|
| 52 | `ofdmframegen_create` | `(nfft, cp_len, 0, phy->common->pilot_sc)` |
| 92 | `ofdmframegen_destroy` | `(phy->fg)` |
| 94 | `ofdmframesync_destroy` | `(phy->fs_rach)` |
| 141 | `scramble_data` | `((uint8_t*)chan->data, chan->payload_len)` (= 3) |
| 144 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[0], blocksize/8)` (= 3 → 8) |
| 146 | `fec_encode` | `(common->mcs_fec[0], blocksize/8, chan->data, enc_b)` |
| 149, 151 | `modem_get_bps` | `(common->mcs_modem[0])` (= 2) |
| 151 | `liquid_repack_bytes` | `(enc_b, 8, enc_len, repacked_b, 2, num_repacked, &bytes_written)` |
| 159 | `modem_modulate` | `(common->mcs_modem[0], (uint)repacked_b[k], &subcarriers[i])` |
| 163 | `ofdmframegen_writesymbol` | `(phy->fg, subcarriers, txbuf_time)` |
| 196 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[mcs], chan->payload_len)` |
| 198 | `fec_encode` | `(common->mcs_fec[mcs], blocksize/8, chan->data, enc_b)` |
| 203 | `interleaver_encode` | `(common->mcs_interlvr[mcs], enc_b, interleaved_b)` |
| 207, 209 | `modem_get_bps` | `(common->mcs_modem[mcs])` |
| 209 | `liquid_repack_bytes` | `(interleaved_b, 8, enc_len, repacked_b, bps, num_repacked, &bytes_written)` |
| 240 | `crc_generate_key` | `(LIQUID_CRC_8, (uint8_t*)phy->dlctrl_buf, buf_size)` (= 5) |
| 243 | `scramble_data` | `((uint8_t*)phy->dlctrl_buf, buf_size+1)` (= 6) |
| 246 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[0], buf_size+1)` (→ 14) |
| 248 | `fec_encode` | `(common->mcs_fec[0], buf_size+1, (uint8_t*)phy->dlctrl_buf, buf_enc)` |
| 252, 254 | `modem_get_bps` | `(common->mcs_modem[0])` |
| 254 | `liquid_repack_bytes` | `(buf_enc, 8, enc_len, repacked_b, 2, num_repacked, &bytes_written)` |
| 326 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[mcs], blocksize/8)` |
| 343 | `interleaver_decode_soft` | `(common->mcs_interlvr[mcs], demod_buf, deinterleaved_b)` |
| 347 | `fec_decode_soft` | `(common->mcs_fec[mcs], blocksize/8, deinterleaved_b, chan->data)` |
| 352 | `liquid_count_ones` | nur bei `PHY_TEST_BER` |
| 362 | `ofdmframesync_get_cfo` | `(fs)` – nur Log |
| 379 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[0], blocksize/8)` |
| 392 | `fec_decode_soft` | `(common->fec_ctrl, blocksize/8, demod_buf, chan->data)` |
| 414 | `fec_get_enc_msg_length` | `(common->mcs_fec_scheme[0], blocksize/8)` |
| 421 | `modem_demodulate_soft` | `(common->mcs_modem[0], phy->rach_buffer[i], &symbol, &demod_buf[written_samps])` |
| 422 | `modem_get_bps` | `(common->mcs_modem[0])` |
| 428 | `fec_decode_soft` | `(common->fec_ctrl, blocksize/8, demod_buf, chan->data)` |
| 437 | `ofdmframesync_set_cb` | `(phy->fs_rach, _bs_rx_symbol_cb, phy)` |
| 531 | `ofdmframegen_reset` | `(phy->fg)` |
| 532 | `ofdmframegen_write_S0a` | `(phy->fg, txbuf_time)` |
| 534 | `ofdmframegen_write_S0b` | `(phy->fg, txbuf_time)` |
| 536 | `ofdmframegen_write_S1` | `(phy->fg, txbuf_time)` |
| 540 | `ofdmframegen_writesymbol` | `(phy->fg, common->txdata_f[sfn][tx_symb], txbuf_time)` |
| 542 | `ofdmframegen_writesymbol_nopilot` | `(phy->fg, common->txdata_f[sfn][tx_symb], txbuf_time)` |
| 570 | `ofdmframesync_reset` | `(phy->fs_rach)` |
| 572 | `ofdmframesync_create` | `(nfft, cp_len, 0, phy->common->pilot_sc, _ofdm_rx_rach_cb, phy)` |
| 578 | `ofdmframesync_is_synced` | `(phy->fs_rach)` |
| 579 | `ofdmframesync_find_data_start` | `(phy->fs_rach, rxbuf_time, rx_sym)` (= 68) |
| 583, 609 | `ofdmframesync_get_cfo` | nur Log |
| 585 | `ofdmframesync_execute` | `(phy->fs_rach, rxbuf_time+offset, rx_sym-offset)` |
| 590 | `ofdmframesync_execute` | `(phy->fs_rach, rxbuf_time, nfft+cp_len)` |
| 592 | `ofdmframesync_execute` | `(phy->fs_rach, rxbuf_time, phy->rach_timing % rx_sym)` |
| 603 | `ofdmframesync_reset_soft` | `(fs)` |
| 607 | `ofdmframesync_reset_msequence` | `(fs)` |
| 608 | `ofdmframesync_execute` | `(fs, rxbuf_time, rx_sym)` |
| 612 | `ofdmframesync_execute_nopilot` | `(fs, rxbuf_time, rx_sym)` |

### 10.2 In den aufgerufenen Teilen von `phy_common.c`

| Zeile | Aufruf | Parameter |
|---|---|---|
| 47-53 | `modem_create` | `LIQUID_MODEM_QPSK` (×2), `LIQUID_MODEM_QAM16` (×2), `LIQUID_MODEM_QAM64` (×2), `LIQUID_MODEM_QAM256` |
| 56-63 | `fec_create` | `(LIQUID_FEC_CONV_V27, NULL)` bzw. `(LIQUID_FEC_CONV_V27P34, NULL)` |
| 83 | `fec_get_enc_msg_length` | `(phy->mcs_fec_scheme[mcs], payload_size)` |
| 84 | `interleaver_create` | `(enc_size)` |
| 111-113 | `modem_destroy`, `fec_destroy`, `interleaver_destroy` | je MCS |
| 123, 131 | `modem_get_bps` | `(phy->mcs_modem[mcs])` |
| 124, 132 | `fec_get_rate` | `(phy->mcs_fec_scheme[mcs])` |
| 159 | `modem_modulate` | `(common->mcs_modem[mcs], (uint)data[k], &common->txdata_f[subframe][sym_idx][i])` |
| 174 | `modem_get_bps` | `(common->mcs_modem[mcs])` |
| 182 | `modem_demodulate_soft` | `(common->mcs_modem[mcs], common->rxdata_f[sym_idx][i], &symbol, &llr[*written_samps])` |

### 10.3 Über die MAC, aber PHY-relevant

| Stelle | Aufruf | Parameter |
|---|---|---|
| `mac_channels.c:117` | `crc_generate_key` | `(LIQUID_CRC_16, chan->data, payload_len-2)` |
| `mac_channels.c:121` | `crc_generate_key` | `(LIQUID_CRC_8, chan->data, payload_len-1)` |
| `mac_channels.c:132`, `:135` | `crc_validate_message` | `(LIQUID_CRC_16 / LIQUID_CRC_8, data, len, crc)` |
| `mac_bs.c:55` | `ofdmframesync_destroy` | `(ue->fs)` |

HNAP-spezifische Erweiterungen des liquid-Forks, die die BS nutzt (im Upstream-liquid nicht vorhanden):
`ofdmframesync_set_cb`, `ofdmframesync_reset_msequence`, `ofdmframesync_reset_soft`, `ofdmframesync_is_synced`,
`ofdmframesync_find_data_start`, `ofdmframesync_execute_nopilot`, `ofdmframegen_writesymbol_nopilot`, der
Pilot-Gain-Fit und die geänderte CFO-Regelung in `ofdmframesync_rxsymbol`, `backoff = 0`.
(Einordnung „nicht im Upstream“ beruht auf den Fork-Kommentaren und meiner Kenntnis von liquid-dsp, nicht auf einem Diff – **[OFFEN]**.)

---

## 11. Zusammenfassung der HDL-relevanten Fallen

1. DL-Datenslots sind gegenüber dem Pilot-Muster um ein Symbol verschoben (2.1) – Belegung 8×40 + 6×32, letztes Symbol teilbelegt.
2. `dlctrl_alloc_t`: `h4` = Low-Nibble, `l4` = High-Nibble (3.3).
3. DL-Pilot-LFSR wird nur einmal pro Frame zurückgesetzt und läuft über alle Pilot-Symbole durch; UL-Pilot-LFSR wird vor jedem Pilot-Symbol zurückgesetzt (5.6, 6.1).
4. Pilot-Reihenfolge im LFSR: Bins 46, 51, 56, 61, 2, 7, 12, 17 (fftshift-Durchlauf), Daten-Mapping dagegen in natürlicher Bin-Reihenfolge 0…63 (5.3, 5.6).
5. Piloten werden im DL in jedem Pilot-Symbol gesendet, auch ohne Daten (5.6).
6. DC-Träger ist Datenträger (1.3).
7. `phy_demod_soft` demoduliert das letzte Symbol nicht → undefinierte Softbits in der Referenz (6.6).
8. Scrambling nur für DLCTRL und Sync-Info; Interleaving nur für Datenslots; CRC16 (Daten) / CRC8 (Control) liegt in der MAC (5.2–5.5, 6.5, 6.7).
9. Kanalschätzung `R[]` und Symboltiming stammen ausschließlich aus dem RA; danach nur lineare Phasen-/Gain-Nachführung und CFO-Regelung über Piloten (6.2, 6.3).
10. Je Nutzer ein kompletter Synchronizer-Kontext; Auswahl je OFDM-Symbol über `ul_symbol_alloc` (6.1).
11. TX-Puffer `txdata_f` wird nach dem Senden genullt; zwei Paritätsebenen (5.6, 7.5).
12. Gleitkomma-Fits, `atan2`, Tabellen-NCO → nur toleranzgenaue Verifikation möglich (6.3).
13. RX/TX-Zählerversatz 43 Symbole enthält 9 Symbole Pluto-spezifische Latenzkompensation (2.3).
14. Race beim Lesen von `rx_subframe` im Slot-Thread – in HDL Slot-Kontext latchen (7.5).
15. Zufalls-Padding (`rand()`) der MAC in ungenutzten Payload-Bytes → Testvektoren müssen die Bytes der Referenz verwenden (5.2).
16. liquid-CRC8/CRC16 rechnen mit 32-Bit-Register und Startwert 0xFFFFFFFF – kein Standard-CRC mit Init 0xFF/0xFFFF; 2-Byte-Nachrichten (Sync-Info, ULCTRL, RA) verhalten sich nochmals anders als lange Nachrichten (5.2).
17. Interleaver lässt bei ungerader Blocklänge (MCS 1, 3, 5) das letzte Byte unverändert (5.2).
18. RA-Anfragen mit Verzögerung k·68 Samples (k ≥ 1) gehen in der Referenz verloren; `timing_diff` wird nur mit 8 Bit signalisiert (6.2).
19. Wiederholte Assoziation: die MAC behält den alten Synchronizer-Kontext, der neue wird verworfen (6.2).
20. QAM256-Soft-Nachbartabelle enthält Symbol 0 nie (uint8-Überlauf) – Tabelle aus der Referenz dumpen (6.6).
21. NCO-Frequenzumrechnung in float quantisiert negative Korrekturen grob (6.3).
22. Referenzvektoren entstehen mit `USE_SIM` (`DL_UL_SHIFT_COMP_BS = 0`, RX-Start bei Symbol 30 statt 21) (1.1).

## 12. Offene Punkte

1. Ist der Ein-Symbol-Versatz zwischen DL-Daten-Mapping und DL-Pilot-Muster Absicht? (2.1)
2. Sample-genaue Herleitung von `DL_UL_SHIFT_COMP_BS = 9` und Neubestimmung für die LibreSDR-Kette (2.3).
3. Verhalten der UE-Timing-Advance-Nachführung und Toleranz des BS-FFT-Fensters (6.2).
4. Verifikationskriterium (Toleranz) für die Gleitkomma-Teile des Synchronizers; Vergleichspunkt der TX-Samples (6.3, 9).
5. ~~S0/S1-Vektoren und Pilot-Bits nicht gegen einen C-Lauf geprüft~~ – erledigt, siehe Verifikationsprotokoll (5.5, 5.6).
6. libfec-Viterbi (Softbit-Metrik, Traceback, Gleichheit der SSE2-/Port-Variante) nicht analysiert (6.5).
7. FFT-Backend: Der Referenz-Build unter `fpga/ref` ist mit `LIQUID_FFTOVERRIDE 1` konfiguriert
   (`fpga/ref/logs/liquid_config_summary.txt`), benutzt also die liquid-interne FFT statt FFTW
   (`lq/include/liquid.internal.h:762-778`). Offen bleibt, welches Backend der Pluto-Zielbuild verwendet (für die
   HDL-Verifikation unerheblich, solange gegen `fpga/ref` verglichen wird) und welche Rundungsabweichung eine
   Festkomma-FFT gegenüber der float-FFT haben darf.
8. `platform_simulation.c` als Vektorquelle nicht analysiert (9).
9. 8×-Interpolation/Dezimation auf 256 kS/s im LibreSDR-Design (9).
10. Einordnung der Fork-Erweiterungen gegenüber Upstream-liquid ohne Diff (10.3); das Submodul ist ein flacher Klon mit nur
    einem Commit (`a255462`), ein Diff ist lokal nicht möglich.
11. Rechtliche Bewertung der Lizenzen (LGPL-3.0 HNAP, MIT liquid-dsp, LGPL-2.1 libfec) für eine HDL-Neuimplementierung (Kopf).
12. Soll die HDL die Referenz-Fehler (verlorene RA bei k·68, undefinierte letzte Softbits, QAM256-Tabelle ohne Symbol 0,
    verworfener Kontext bei Doppel-Assoziation) nachbilden oder korrigieren? Für Vektorvergleiche müssen die betroffenen
    Stellen in jedem Fall maskiert bzw. gesondert behandelt werden (6.2, 6.6).

---

## Verifikationsprotokoll

Adversariale Prüfung dieses Dokuments gegen den Quelltext (HNAP `8c70b68`, liquid-dsp `a255462`, libfec `b870f83`).
Vollständig gegengelesen: `src/phy/phy_bs.c/.h`, `phy_common.c/.h`, `phy_config.c/.h`, `src/runtime/basestation.c`,
`src/mac/mac_bs.c/.h`, `mac_channels.c/.h`, `mac_config.h`, `src/platform/platform.h`, `pluto.h`, `pluto.c` (Z. 170–460),
`lq/…/ofdmframegen.c`, `ofdmframesync.c` (Z. 36–1366), `ofdmframe.common.c`, `fec_conv.c`, `fec_conv_punctured.c`,
`interleaver.c`, `scramble.c`, `msequence.c`, `nco.c`, `modem_qpsk.c`, `modem_qam.c`, `modem_common.c` (Z. 330–680),
`pack_bytes.c` (Z. 262–339), `crc.c` (Z. 100–140, 245–293), `poly.common.c` (Z. 28–91), `fec.c` (Z. 215–235, 318–341, 410–430); von `phy_ue.c` die Z. 255–300, 395–598.
Experimente: `fpga/scratch/02_check/chk1.c` (liquid-Tabellen, CRC, FEC, Modems), `chk2.c` (HNAP-Funktionen `phy_bs_init`,
`phy_assign_dlctrl_*`, `phy_map_dlctrl`, `phy_map_dlslot`, `phy_bs_write_symbol` sowie RA-Ablauf mit
`ofdmframesync_find_data_start`; Build mit `-DUSE_SIM`), `chk3.c` (QAM256-Softtabelle, NCO, CRC8 über 2 Byte),
`chk4.c` (Lage der undefinierten Softbits nach dem Deinterleaver). Alle gegen `fpga/ref/prefix` gelinkt.
Eine Kopie des Dokuments vor der Prüfung liegt unter `fpga/scratch/02_check/02_phy_bs.before_review.md`.

### Geprüft und bestätigt

- Konstanten und Zeitgrößen aus 1.1/1.2, Subträger-Belegung 1.3 (32 DATA / 8 PILOT / 24 NULL; Pilot-Bins 2, 7, 12, 17, 46, 51, 56, 61).
- Pilot-Symbol-Masken DL/UL (1.4) – per Lauf von `gen_pilot_symbols()`.
- Rahmenstruktur DL/UL (2.1, 2.2), Ein-Symbol-Versatz DL-Daten gegen DL-Pilot-Muster, Belegung 8×40 + 6×32 je DL-Slot – per Lauf von `phy_map_dlslot()` für MCS 0…6.
- RX/TX-Zählerversatz 43 Symbole (Hardware) bzw. 34 (`USE_SIM`) (2.3).
- `dlctrl_alloc_t`-Nibble-Lage (3.3), DLCTRL-Byte-Layout und 32 + 24 Trägerverteilung (5.4), `ul_symbol_alloc`-Belegung.
- MCS-Tabelle (TBS, Payload, `enc_len`, `num_repacked`, Interleaver-Dimensionen) (5.2).
- Faltungscode: Polynome 0x6d/0x4f, Bit-Reihenfolge, Tail, Punktierung – eigenes Bitmodell stimmt mit `fec_encode()` für V27 und V27P34 überein.
- Scrambler-Masken b4 6a 8b c5; Repacking MSB-first mit Null-Auffüllung.
- QPSK-/QAM-Zuordnung, QPSK-Softbit-Formel (Beispielwert 164/71 nachgerechnet), mittlere Symbolenergie 1.
- S0/S1 im Frequenzbereich, `M_S0 = 20`, `M_S1 = 40`; Pilot-m-Sequenz (erste 32 Bits, Periode 255, Startzustand 0x80).
- Pilot-Reihenfolge 46, 51, 56, 61, 2, 7, 12, 17 und frei durchlaufendes DL-Pilot-LFSR (Sync-Info `+ − + + − − − +`, Folgesymbol `+ + + − + − − −`).
- `ofdmframesync`-Zustandsmaschine, Schwellwerte, CFO-Schätzung, Kanalschätzung, Pilot-Fit, CFO-Regelung (6.3) – Zeile für Zeile gegen den Quelltext; alle Zeilenangaben stichprobenartig bis vollständig geprüft.
- RA-Ablauf: `rach_timing` = Verzögerung des RA-Datensymbols in Samples (Lauf mit d = 0…140).
- Abbruchbedingung in `phy_demod_soft()` und Anzahl demodulierter Symbole je MCS (6.6).
- Thread-/Zeitablauf (7), Scheduler-Aufrufe (8.1), Plattform-Skalierungen 8196 bzw. 1/2048 (9), liquid-Aufrufliste (10).

### Korrigiert bzw. ergänzt

1. **CRC (5.2):** Die Aussage „Startwert alle Einsen“ war für eine HDL irreführend – liquid rechnet mit 32-Bit-Register;
   Standard-CRC8/16 mit Init 0xFF/0xFFFF liefern andere Werte. Äquivalente Formulierungen ergänzt und gegen liquid geprüft.
2. **Interleaver (5.2):** letztes Byte bei ungerader Blocklänge unverändert; Deinterleaver-Reihenfolge ergänzt.
3. **DL-Slot-Belegung (2.1):** Teilbelegung des letzten Symbols für MCS 1, 3, 5 (28/30/31 Träger) ergänzt.
4. **S0/S1, Pilot-Bits (5.5, 5.6):** Status von „Python-Nachbildung, zu verifizieren“ auf verifiziert geändert; vierte
   Pilot-Bit-Gruppe, Leistungswerte und Hinweis 1920 ≠ k·255 ergänzt.
5. **RA (6.2):** Wertebereich von `offset` (1…68) präzisiert; neue Fallen „Verlust bei k·68 Samples“, „Doppel-Assoziation
   verwirft neuen Synchronizer“, „Timing-Advance nur 8 Bit“ ergänzt; Aussage `rach_timing % 68 = offset` eingeschränkt.
6. **NCO (6.3):** vormals OFFEN (`nco_constrain`) aufgelöst: Index-Rundung, Umrechnung, set/adjust-Semantik, float-Quantisierung.
7. **Synchronizer (6.1, 6.3):** `reset_soft` trifft an jedem Slot-Anfang zu; S0a-Zeitablauf; gefilterte Steigung vs.
   ungefilterter Achsenabschnitt; `p1_prime` überlebt Slot-Grenzen.
8. **Soft-Demapper (6.6):** Tabelle um die Lage der undefinierten Softbits am Viterbi-Eingang erweitert; die pauschale
   Aussage „können echte Codebits betreffen“ präzisiert (MCS 3 und ULCTRL sind **nicht** betroffen, alle anderen ja);
   QAM256-Tabellenfehler (Symbol 0 fehlt) ergänzt; Zweck der Abbruchbedingung (Überlaufschutz MCS 5) ergänzt.
9. **Viterbi (6.5):** Anzahl gelesener Softbits ergänzt; Build-Varianten von libfec benannt.
10. **Scheduler (8.1):** ULCTRL-Rotation benutzt den aktuellen `tx_subframe`, wirkt aber auf `next_sfn`.
11. **Plattform (9):** FIR-Koeffizienten werden vom Startskript geladen (nicht von `pluto.c`); Filterparameter
    (INT 4/DEC 4 bei 2,048 MS/s); Tippfehler-Schlüssel `rx_bandwdith`; int16-Überlaufgrenze; 12-Bit-Ausrichtung.
12. **Allgemein:** `USE_SIM`-Hinweis (1.1), Lizenzangaben (Kopf), Fallen 16–22 (Abschnitt 11), offene Punkte aktualisiert.

Sachlich falsche Zahlen (Indizes, Tabellenwerte, Formeln) wurden im ursprünglichen Text nicht gefunden; die Korrekturen
betreffen unvollständige bzw. für die HDL irreführende Aussagen (v. a. CRC) und fehlende Fallstricke.

### Weiter offen

- Sample-genaue Latenz der LibreSDR-Kette (Ersatz für `DL_UL_SHIFT_COMP_BS = 9`); Absicht des DL-Pilot-Versatzes.
- libfec-Viterbi im Detail; zulässige Toleranz für die Gleitkomma-Teile (FFT, `polyf_fit`, `cargf`, NCO) und Vergleichspunkt der TX-Samples.
- `platform_simulation.c` und die UE-Seite (TA-Nachführung `client.c:199-231`, hier nur gelesen, nicht bewertet).
- Erzeugung von 256 kS/s im LibreSDR-Design; Fork-Diff gegen Upstream-liquid; Lizenzbewertung.
- Die Softbit-Skalierung der QAM-Demapper wurde nur an Einzelwerten geprüft (QAM16 Symbol 9 und 1, QAM256 Symbol 1 und 3), nicht flächig.
- Die Aussage zur GCC-Bitfeld-Reihenfolge wurde nur auf x86-64 ausgeführt, nicht auf dem ARM-Ziel.
