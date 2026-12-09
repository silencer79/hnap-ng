# 01 – PHY-Common: Parameter, Ressourcenraster, MCS und Hilfsfunktionen (HNAP4PlutoSDR)

Ziel dieses Dokuments: alle Festlegungen aus `src/phy/phy_common.[ch]`, `src/phy/phy_config.[ch]` und `config.txt`,
die eine HDL-Implementierung in der PL des LibreSDR (Zynq-7020 + AD9361) bit- bzw. vektorgenau nachbilden muss.

## 0. Quellenstand, Schreibweise, Methode

| Baum | Stand |
|---|---|
| `HNAP4PlutoSDR` | Commit `8c70b6856facca2182fe565f00e3595148be66c4` |
| `HNAP4PlutoSDR/liquid-dsp` (Fork `HAMNET-Access-Protocol/liquid-dsp`, `.gitmodules:1-3`) | Commit `a25546291c3ea0e0dc2c8885b007dea4cf9dc2f7` |
| `HNAP4PlutoSDR/libfec` (Fork `HAMNET-Access-Protocol/libfec`, `.gitmodules:4-6`) | Submodul-Stand des obigen Commits |

Pfad-Kürzel in den Belegen (alle relativ zu `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`):
`phy/` = `src/phy/`, `mac/` = `src/mac/`, `rt/` = `src/runtime/`, `liquid/` = `liquid-dsp/`, `libfec/` = `libfec/`.

Kennzeichnung der Aussagen:

* **[C]** = direkt im Quelltext belegt (Datei:Zeile).
* **[R]** = zusätzlich durch einen Lauf der *unveränderten* C-Referenz bestätigt. Dazu wurden `phy_common.c` und
  `phy_config.c` unverändert gegen den liquid-/libfec-Fork übersetzt (x86-64, außerhalb des Quellbaums gebaut).
  Programm: `/home/kevin/claude-ralph/hnap/fpga/ref/phy_common_dump/dump.c` (Start über `build.sh`),
  Ausgabe: `/home/kevin/claude-ralph/hnap/fpga/docs/data/01_phy_common/dump_stdout.txt` plus Tabellen-Dateien (Liste in Abschnitt 12).
* **OFFEN** = nicht im Code belegt bzw. nicht geprüft.

* **[V]** = bei der adversarialen Gegenprüfung mit einem **zweiten, unabhängig geschriebenen** Programm nachgerechnet
  (`/home/kevin/claude-ralph/hnap/fpga/scratch/01_verify/`, gelinkt gegen `/home/kevin/claude-ralph/hnap/fpga/ref/prefix`;
  Einzelheiten im Abschnitt „Verifikationsprotokoll“ am Ende).

Nicht geprüft wurde in diesem Dokument: das Laufzeitverhalten auf dem ARM-Ziel. Wichtig für alle Decoder-Vergleiche:
libfec wählt die Viterbi-Variante fest nach Zielarchitektur – auf x86-64 immer **SSE2** (`libfec/cpu_mode_x86_64.c:23`,
`libfec/CMakeLists.txt:70-72`, `libfec/viterbi27.c:27-30`), auf ARM immer **NEON** (`libfec/cpu_mode_arm.c:23`,
`libfec/CMakeLists.txt:73-75`, `libfec/viterbi27.c:31-34`). Die portable Variante `viterbi27_port.c` läuft in keinem der
beiden Fälle (Abschnitt 8.3).

### 0.1 Lizenzen der gelesenen Quellen

| Baum | Lizenz | Beleg |
|---|---|---|
| `HNAP4PlutoSDR` (`src/…`) | GNU LGPL, **Version 3.0** („version 3.0“, ohne „or later“) | Dateikopf z. B. `phy/phy_common.c:7-8`, `LICENSE:1-2` |
| `liquid-dsp` (Fork) | MIT | `liquid/LICENSE:1-19` |
| `libfec` (Fork) | GNU LGPL (Phil Karn), beigelegter Text Version 2.1 | `libfec/README:4,86`, `libfec/lesser.txt:1-4`, `libfec/viterbi27_port.c:3` |

Eine HDL, die nur die hier beschriebenen Algorithmen/Tabellen nachbildet, übernimmt keinen Quelltext; ob Tabellen
(z. B. Interleaver-Permutation) als abgeleitetes Werk gelten, ist **OFFEN** (keine Rechtsberatung, nur Fundstellen).

---

## 1. Grundparameter

| Größe | Wert | Beleg |
|---|---|---|
| FFT-Größe `nfft` | 64 | `phy/phy_config.h:36`, `config.txt:7` |
| Cyclic Prefix `cp_len` | 4 Samples | `phy/phy_config.h:37`, `config.txt:8` |
| Abtastrate `samplerate` | 256 000 Hz | `phy/phy_config.h:38`, `config.txt:6` |
| Trägerabstand | 256 000 / 64 = 4 000 Hz | abgeleitet; README nennt „4kHz subcarrier spacing“ (`README.md:8`) |
| OFDM-Symbol | 64 + 4 = 68 Samples = 265,625 µs | `phy/phy_bs.c:564` (`rx_sym = nfft+cp_len`) |
| Taper (Fensterung) | 0 | `phy/phy_bs.c:52`, `phy/phy_ue.c:49,52` (`taperlen = 0`) |
| `SUBFRAME_LEN` | 64 OFDM-Symbole = 4 352 Samples = 17,0 ms | `phy/phy_config.h:45` |
| `FRAME_LEN` | 8 Subframes = 512 Symbole = 34 816 Samples = 136 ms | `phy/phy_config.h:48` |
| `SLOT_LEN` | 14 OFDM-Symbole je Daten-Slot | `phy/phy_config.h:41` |
| `NUM_SLOT` | 4 Daten-Slots je Subframe (DL und UL) | `phy/phy_config.h:42` |
| `SLOT_GUARD_INTERVAL` | 1 Symbol | `phy/phy_config.h:43` |
| `NUM_ULCTRL_SLOT` | 2 | `phy/phy_config.h:44` |
| `DLCTRL_LEN` | 2 Symbole | `phy/phy_config.h:46` |
| `SYNC_SYMBOLS` | 4 Symbole (S0a, S0b, S1, Sync-Info) | `phy/phy_config.h:47`, `phy/phy_bs.c:530-538` |
| `DL_UL_SHIFT` | 34 Symbole = 2 312 Samples ≈ 9,03 ms | `phy/phy_config.h:49` |
| `DL_UL_SHIFT_COMP_BS` / `_UE` | 9 / 8 Symbole (Hardware), 0 / 0 (`USE_SIM`) | `phy/phy_config.h:64-71` |
| `MAX_USER` | 16 (4-bit-User-ID) | `phy/phy_config.h:50`, `mac/mac_config.h:36` |
| `NUM_MCS_SCHEMES` | 7 (MCS 0…6) | `phy/phy_common.h:33` |
| LO-Frequenzen | DL 439,7 MHz, UL 434,9 MHz (FDD) | `phy/phy_config.h:32-33`, `config.txt:10-11` |
| Träger-Typen | `NULL`=0, `PILOT`=1, `DATA`=2 | `liquid/include/liquid.h:7573-7575` |
| Symbol-Typen | `NO_PILOT`=0, `PILOT`=1 | `phy/phy_common.h:50` |
| UL-Symbolbelegung (UE) | `NOT_USED`=0, `DATA`=1, `PTT_UP`=2, `PTT_DOWN`=3 | `phy/phy_config.h:74` |

Besonderheit: `pilot_symbols[]` (Slot-Muster) wird mit dem Wert `DATA` (=1) aus dem Enum `{NOT_USED, DATA, PTT_UP, PTT_DOWN}`
gefüllt (`phy/phy_config.c:126-127`) und später gegen `PILOT` (=1) aus dem Enum `{NO_PILOT, PILOT}` verglichen
(`phy/phy_common.c:157,180`, `phy/phy_bs.c:539`). Beide Konstanten sind zufällig 1 – das Muster bedeutet also „1 = Symbol mit Piloten“.

## 2. Konfiguration (`phy_config.[ch]`, `config.txt`)

* Alle PHY-Parameter sind **globale Variablen**, definiert im Header (`phy/phy_config.h:78-88`).
* Reihenfolge beim Start: zuerst `phy_config_default_64()`, danach optional `phy_config_load_file()` bei Option `-c`
  (`rt/basestation.c:249,273`, `rt/client.c:360,402`).
* `phy_config_default_64()` (`phy/phy_config.c:94-133`) setzt: `nfft=64`, `cp_len=4`, `samplerate=256000`,
  `num_data_sc=32`, `num_pilot_sc=8`, `pilot_symbols_per_slot=7` (`:122-124`), die Träger-Allokation (`:101-121`)
  und das Slot-Pilotmuster `pilot_symbols[i]=1` für `i = 0,2,4,…,12` (`:125-127`).
* `config.txt` enthält dieselbe Träger-Allokation noch einmal explizit (`config.txt:21-24`) – elementweise identisch zur
  Default-Allokation **[R]** – und ein **leeres** `pilot_symbols = []` (`config.txt:28`); wegen der Längenprüfung
  (`phy/phy_config.c:76`) bleibt damit das Default-Muster aktiv.
* `phy_config_load_file()` liest `dl_lo`, `ul_lo`, `nfft`, `cp_len`, `samplerate`, `coarse_cfo_filt_param`,
  `agc_rssi_filt_param`, `agc_change_threshold`, `agc_desired_rssi` (`phy/phy_config.c:40-48`) und zählt beim Einlesen von
  `subcarrier_alloc` die Daten-/Pilot-Träger neu (`:50-74`).
* **Fehler in der Referenz:** der Zweig für ein nicht-leeres `pilot_symbols` (`phy/phy_config.c:75-89`) setzt
  `pilot_symbols_per_slot = 0` (`:79`) und erhöht es nie wieder; stattdessen wird pro Pilot-Symbol fälschlich
  `num_data_sc++` ausgeführt (`:82-83`). Ein per Datei gesetztes Slot-Pilotmuster ergäbe also falsche Transportblockgrößen.
  **Konsequenz für die HDL:** das Slot-Pilotmuster `1 0 1 0 1 0 1 0 1 0 1 0 1 0` ist faktisch fest.
* Übrige Parameter (für die PL nur als Register relevant): `coarse_cfo_filt_param = 0.8` (`config.txt:36`),
  `agc_rssi_filt_param = 0.25` (`:41`), `agc_change_threshold = 3` dB (`:45`), `agc_desired_rssi = -15` (`:49`);
  Plattform: `tx_bandwdith = 1701126`, `rx_bandwidth = 1703632`, `ptt_delay_comp_us = 200` (`config.txt:55-57`).
* `gen_pilot_symbols_robust()` / `gen_pilot_symbols_robust2()` sind nur deklariert (`phy/phy_common.h:110-111`), eine
  Definition existiert im Baum nicht; `USE_ROBUST_PILOT` wird nirgends definiert, also wird immer `gen_pilot_symbols()`
  verwendet (`phy/phy_bs.c:46-50`, `phy/phy_ue.c:42-46`).

## 3. Subcarrier-Allokation

### 3.1 Indexkonvention

Der liquid-Index `i` (0…63) von `subcarrier_alloc[i]`, `txdata_f[..][..][i]` und `rxdata_f[..][i]` **ist der natürliche
FFT-Bin** `i` (ohne fftshift): `ofdmframegen_writesymbol()` schreibt `X[k] = _x[k]·g_data` und führt die IFFT direkt auf `X`
aus; der Ausdruck `k = (i + M/2) % M` bestimmt nur die **Reihenfolge**, in der die Träger besucht werden
(`liquid/src/multichannel/src/ofdmframegen.c:287-307`).

* Bin `i` für `i = 0…31` ↔ Frequenz `+i · 4 kHz` (Bin 0 = DC).
* Bin `i` für `i = 32…63` ↔ Frequenz `(i − 64) · 4 kHz` (−128 kHz … −4 kHz).
* „fftshift-Position“ `p = (i + 32) mod 64` (p = 0 ist −128 kHz).

Das deckt sich mit dem Kommentar in `config.txt:16-17` („erste Hälfte = obere Spektrumshälfte, beginnend mit DC bei Position 0“).

### 3.2 Allokation (Default = `config.txt`)

Erzeugung: Index 0…19 und 44…63 sind belegt (`phy/phy_config.c:108-115`), Piloten bei `i = 2, 7, 12, 17` und gespiegelt bei
`63−i = 61, 56, 51, 46` (`phy/phy_config.c:118-121`). **[R]** (Dump `subcarrier_alloc.txt`):

```
liquid idx:  0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15
Typ:         2  2  1  2  2  2  2  1  2  2  2  2  1  2  2  2
liquid idx: 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31
Typ:         2  1  2  2  0  0  0  0  0  0  0  0  0  0  0  0
liquid idx: 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47
Typ:         0  0  0  0  0  0  0  0  0  0  0  0  2  2  1  2
liquid idx: 48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63
Typ:         2  2  2  1  2  2  2  2  1  2  2  2  2  1  2  2
```

| liquid-Index (= FFT-Bin, unsigned) | FFT-Bin (signed) | Typ |
|---|---|---|
| 0 | 0 (**DC**) | DATA |
| 1 | +1 | DATA |
| 2 | +2 | **PILOT** |
| 3 … 6 | +3 … +6 | DATA |
| 7 | +7 | **PILOT** |
| 8 … 11 | +8 … +11 | DATA |
| 12 | +12 | **PILOT** |
| 13 … 16 | +13 … +16 | DATA |
| 17 | +17 | **PILOT** |
| 18, 19 | +18, +19 | DATA |
| 20 … 43 | +20 … +31, −32 … −21 | NULL (24 Träger) |
| 44, 45 | −20, −19 | DATA |
| 46 | −18 | **PILOT** |
| 47 … 50 | −17 … −14 | DATA |
| 51 | −13 | **PILOT** |
| 52 … 55 | −12 … −9 | DATA |
| 56 | −8 | **PILOT** |
| 57 … 60 | −7 … −4 | DATA |
| 61 | −3 | **PILOT** |
| 62, 63 | −2, −1 | DATA |

Zusammenfassung: 32 DATA + 8 PILOT + 24 NULL (`phy/phy_config.c:122-123`). Belegt sind die Bins **−20 … +19** (40 Träger,
160 kHz), also **unsymmetrisch** und **einschließlich DC** (Bin 0 ist ein Daten-Träger). Pilot-Bins (signed):
−18, −13, −8, −3, +2, +7, +12, +17 (Abstand 5).

### 3.3 Zwei Träger-Rollen je Symboltyp

Ob die 8 Pilot-Träger Piloten oder Daten tragen, hängt vom **OFDM-Symbol** ab:

| Symboltyp (`pilot_symbols_tx/rx[sym]`) | Pilot-Träger | Daten-Zellen im Symbol | Generator |
|---|---|---|---|
| `PILOT` (1) | BPSK-Piloten | 32 (nur Typ DATA) | `ofdmframegen_writesymbol()` (`phy/phy_bs.c:539-540`) |
| `NO_PILOT` (0) | **Daten** | 40 (Typ DATA und PILOT) | `ofdmframegen_writesymbol_nopilot()` (`phy/phy_bs.c:541-542`, `liquid/…/ofdmframegen.c:333-336`) |

Die Auswahlbedingung in Mapper und Demapper lautet identisch (`phy/phy_common.c:157-158` und `:180-181`):
`(pilot_symbols[sym]==NO_PILOT && pilot_sc[i]!=NULL) || pilot_sc[i]==DATA`.

## 4. Pilot-Symbolmuster und Pilot-Werte

### 4.1 Slot-Muster und Subframe-Muster

Slot-Muster (14 Symbole): `1 0 1 0 1 0 1 0 1 0 1 0 1 0` (`phy/phy_config.c:125-127`), 7 Pilot-Symbole je Slot (`:124`).

`gen_pilot_symbols(phy, is_bs)` (`phy/phy_common.c:193-233`) erzeugt daraus zwei Tabellen der Länge 64; die DL-Tabelle ist
für die BS `pilot_symbols_tx` und für das UE `pilot_symbols_rx`, die UL-Tabelle umgekehrt (`:201-208`):

* DL: Symbole 0,1 = PILOT (`:215`); Slot-Muster kopiert ab `slot_start = DLCTRL_LEN + SLOT_GUARD_INTERVAL + slot·15 = 3, 18, 33, 48` (`:218-221`).
* UL: Slot-Muster ab Symbol 0, 15, 34, 49 (`:225-228`); ULCTRL-Symbole 30 und 32 = PILOT (`:231-232`).

**[R]** (Dump `pilot_symbols_subframe.txt`; 1 = Symbol mit Piloten):

```
Symbol:  0 1 2 3 4 5 6 7 8 9 ...                                      (je Zeile 16 Symbole)
DL  0-15: 1 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1
DL 16-31: 0 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0
DL 32-47: 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 0
DL 48-63: 1 0 1 0 1 0 1 0 1 0 1 0 1 0 0 0
UL  0-15: 1 0 1 0 1 0 1 0 1 0 1 0 1 0 0 1
UL 16-31: 0 1 0 1 0 1 0 1 0 1 0 1 0 0 1 0
UL 32-47: 1 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0
UL 48-63: 0 1 0 1 0 1 0 1 0 1 0 1 0 1 0 0
```

DL-Pilot-Symbole: 0, 1, 3, 5, …, 15, 18, 20, …, 30, 33, 35, …, 45, 48, 50, …, 60 (30 Stück).
UL-Pilot-Symbole: 0, 2, …, 12, 15, 17, …, 27, 30, 32, 34, 36, …, 46, 49, 51, …, 61 (30 Stück).

### 4.2 Wichtig: DL-Datenbereich ist gegenüber dem Pilotmuster um ein Symbol versetzt

Das Pilotmuster beginnt im DL bei Symbol `3 + 15·slot` (`phy/phy_common.c:219`), die Daten eines DL-Slots werden aber auf
`first_symb = DLCTRL_LEN + 2 + 15·slot = 4 + 15·slot` bis `last_symb = 17 + 15·slot` abgebildet
(`phy/phy_bs.c:212-213`, Empfang identisch `phy/phy_ue.c:272-273`). Folgen **[C]+[R]**:

* Symbol `3 + 15·slot` (3, 18, 33, 48) ist ein **reines Pilot-Symbol** (Piloten, alle Daten-Träger Null).
* Der DL-Datenbereich `4+15·slot … 17+15·slot` hat das Muster `N P N P N P N P N P N P N N` (6 Pilot-Symbole, 8 Nicht-Pilot-Symbole)
  = 6·32 + 8·40 = **512** verfügbare Zellen; `get_tbs_size()` rechnet aber mit 7·32 + 7·40 = **504** (`phy/phy_common.c:122`).
  Die letzten 8 Zellen des letzten Slot-Symbols (Symbol `17 + 15·slot`) bleiben immer unbenutzt; das sind die
  liquid-Indizes **56…63** (Bins −8…−1), bei MCS 1/3/5 entsprechend mehr (Tabelle 6.3, Abschnitt 8.6) **[V]**.
* Im UL sind Datenbereich und Pilotmuster deckungsgleich (`phy/phy_ue.c:679-685`, `phy/phy_bs.c:331-337`): Muster
  `P N P N … P N`, genau 504 Zellen.

### 4.3 Pilot-Werte (m-Sequenz)

* Generator: `msequence_create_default(8)` (`liquid/src/multichannel/src/ofdmframegen.c:168`, Empfänger `ofdmframesync.c:255`).
  Tabelleneintrag m=8: `g = 0x8E`, Startzustand `a = 0x80`, Länge 255 (`liquid/src/sequence/src/msequence.c:51`).
* Schritt (`msequence.c:166-177`): `b = parity(v & 0x8E)`; `v = ((v << 1) | b) & 0xFF`; Ausgabe `b`.
  Startwert `v = 0x80`. **[R]** Ein LFSR-Nachbau stimmt über 255 Bits mit liquid überein; die ersten 32 Bits:
  `10110001 11101000 01111111 10010000` (vollständig: `pilot_msequence_m8.txt`).
* Pilot-Wert: Bit 1 → `+1`, Bit 0 → `−1`, rein reell, multipliziert mit `g_data` (`ofdmframegen.c:297`).
* **Reihenfolge innerhalb eines Pilot-Symbols:** die Träger werden in der Reihenfolge `k = (i+32) mod 64`, `i = 0…63`
  besucht (`ofdmframegen.c:289`), d. h. frequenzaufsteigend von −128 kHz. Pro Pilot-Symbol werden genau 8 Bits verbraucht,
  in der Bin-Reihenfolge **46, 51, 56, 61, 2, 7, 12, 17** **[R]**. Der Empfänger benutzt dieselbe Reihenfolge
  (`liquid/src/multichannel/src/ofdmframesync.c:1207-1217`).
* **[R]** Erste vier Pilot-Symbole nach einem Reset (Wert je Bin):

| Pilot-Symbol nach Reset | X[46] | X[51] | X[56] | X[61] | X[2] | X[7] | X[12] | X[17] |
|---|---|---|---|---|---|---|---|---|
| #0 | +1 | −1 | +1 | +1 | −1 | −1 | −1 | +1 |
| #1 | +1 | +1 | +1 | −1 | +1 | −1 | −1 | −1 |
| #2 | −1 | +1 | +1 | +1 | +1 | +1 | +1 | +1 |
| #3 | +1 | −1 | −1 | +1 | −1 | −1 | −1 | −1 |

### 4.4 Wann die Pilot-Sequenz zurückgesetzt wird (richtungsabhängig!)

| Strecke | Sender | Empfänger | Wirkung |
|---|---|---|---|
| DL (BS → UE) | `ofdmframegen_reset()` nur beim S0a-Symbol in Subframe 0 (`phy/phy_bs.c:530-532`) | `ofdmframesync_reset()` in Subframe 0, nachdem Symbol 47 empfangen wurde (`phy/phy_ue.c:423-431`, Reset der Sequenz in `ofdmframesync.c:358`) | Sequenz läuft **durchgehend** über den ganzen Frame; Pilot-Symbol #p seit dem Reset benutzt die Bits `8p … 8p+7` (mod 255). Pilot-Symbol #0 ist das Sync-Info-Symbol (Subframe 0, Symbol 62). |
| UL-Daten/-CTRL (UE → BS) | `ofdmframegen_reset()` vor **jedem** Pilot-Symbol (`phy/phy_ue.c:540-542`, dort als TODO markiert) | `ofdmframesync_reset_msequence()` vor jedem Pilot-Symbol (`phy/phy_bs.c:606-608`) | **Jedes** UL-Pilot-Symbol trägt die Werte von „Pilot-Symbol #0“ aus 4.3. |
| RACH (UE → BS) | `ofdmframegen_reset()` beim S0a (`phy/phy_ue.c:522-524`) | neuer bzw. zurückgesetzter Sync-Automat (`phy/phy_bs.c:567-574`) | Assoc-Request-Symbol = Pilot-Symbol #0. |

DL-Zählung (aus `phy/phy_bs.c:530-543` und der DL-Tabelle): nach dem Reset bei (Subframe 0, Symbol 59) folgen als Pilot-Symbole
Sync-Info (0/62), dann je Subframe 1…7 die 30 DL-Pilot-Symbole, dann in Subframe 0 die Symbole 0, 1, die 21 Pilot-Symbole
der Slots 0–2 und 48, 50, …, 58 – insgesamt 1 + 210 + 29 = 240 Pilot-Symbole (1 920 Bits) pro Frame.
Die BS sendet Piloten auf **jedem** DL-Pilot-Symbol, unabhängig davon, ob der Slot vergeben ist (`phy/phy_bs.c:539-540`);
die Frequenzbereichs-Puffer werden nach dem Schreiben genullt (`phy/phy_bs.c:547`).

## 5. Rahmenstruktur

### 5.1 Hierarchie

* Frame = 8 Subframes (`FRAME_LEN`), Subframe-Zähler 0…7 (`phy/phy_bs.c:553`, `phy/phy_ue.c:441`).
* Subframe = 64 OFDM-Symbole zu je 68 Samples; Symbol `s` beginnt bei Sample `68·s` relativ zum Subframe-Anfang.
* Zuweisungen (wer darf welchen Slot nutzen) stehen im DLCTRL jedes Subframes; die Frequenzbereichs-Puffer `txdata_f` gibt es
  doppelt für gerade/ungerade Subframes (`phy/phy_common.c:28-39`, Index `subframe % 2`, z. B. `phy/phy_bs.c:527`).
* Sync-Sequenz + Sync-Info nur in **Subframe 0** (einmal pro Frame, alle 136 ms) (`phy/phy_bs.c:530-538`).

### 5.2 Tabelle „Subframe-Symbol-Index → Inhalt“ – Downlink (BS sendet)

Belege: DLCTRL auf Symbol 0…1 (`phy/phy_bs.c:257`), Daten-Slot `k` auf `4+15k … 17+15k` (`phy/phy_bs.c:212-213`),
Pilot-Flags aus `gen_pilot_symbols()` (`phy/phy_common.c:211-221`), Sync in Subframe 0 auf Symbol
`SUBFRAME_LEN-1-SYNC_SYMBOLS = 59` bis 62 (`phy/phy_bs.c:530-538`); Slot 3 wird in Subframe 0 vom MAC nicht vergeben
(`mac/mac_bs.c:525-526`). Spalte „P“: `P` = Symbol mit Piloten, `–` = ohne. Zellen-Nummern = Position im Strom der
Modulationssymbole eines Slots (Abschnitt 8.6). Leere Symbole werden als Nullsamples gesendet (genullter Puffer,
`phy/phy_bs.c:547`).

| Sym | Sample-Offset | P | Inhalt (jedes Subframe) | Abweichung in Subframe 0 |
|---|---|---|---|---|
| 0 | 0 | P | **DLCTRL** Symbol 0: Daten-Zellen 0..31 (QPSK, MCS 0); belegt werden 56 von 64 Zellen |  |
| 1 | 68 | P | **DLCTRL** Symbol 1: Daten-Zellen 32..63 (QPSK, MCS 0); belegt werden 56 von 64 Zellen |  |
| 2 | 136 | – | leer (Guard nach DLCTRL; Nullsymbol) |  |
| 3 | 204 | P | **nur Piloten** (Vorlauf-Pilotsymbol vor Slot 0; Daten-Träger = 0) |  |
| 4 | 272 | – | **Slot 0** Daten, Slot-Symbol 0: Zellen 0..39 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 5 | 340 | P | **Slot 0** Daten, Slot-Symbol 1: Zellen 40..71 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 6 | 408 | – | **Slot 0** Daten, Slot-Symbol 2: Zellen 72..111 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 7 | 476 | P | **Slot 0** Daten, Slot-Symbol 3: Zellen 112..143 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 8 | 544 | – | **Slot 0** Daten, Slot-Symbol 4: Zellen 144..183 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 9 | 612 | P | **Slot 0** Daten, Slot-Symbol 5: Zellen 184..215 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 10 | 680 | – | **Slot 0** Daten, Slot-Symbol 6: Zellen 216..255 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 11 | 748 | P | **Slot 0** Daten, Slot-Symbol 7: Zellen 256..287 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 12 | 816 | – | **Slot 0** Daten, Slot-Symbol 8: Zellen 288..327 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 13 | 884 | P | **Slot 0** Daten, Slot-Symbol 9: Zellen 328..359 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 14 | 952 | – | **Slot 0** Daten, Slot-Symbol 10: Zellen 360..399 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 15 | 1020 | P | **Slot 0** Daten, Slot-Symbol 11: Zellen 400..431 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 16 | 1088 | – | **Slot 0** Daten, Slot-Symbol 12: Zellen 432..471 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 17 | 1156 | – | **Slot 0** Daten, Slot-Symbol 13: Zellen 472..511 (40 Zellen, Pilot-Träger tragen Daten); davon höchstens 32 genutzt (504 − 472) |  |
| 18 | 1224 | P | **nur Piloten** (Vorlauf-Pilotsymbol vor Slot 1; Daten-Träger = 0) |  |
| 19 | 1292 | – | **Slot 1** Daten, Slot-Symbol 0: Zellen 0..39 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 20 | 1360 | P | **Slot 1** Daten, Slot-Symbol 1: Zellen 40..71 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 21 | 1428 | – | **Slot 1** Daten, Slot-Symbol 2: Zellen 72..111 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 22 | 1496 | P | **Slot 1** Daten, Slot-Symbol 3: Zellen 112..143 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 23 | 1564 | – | **Slot 1** Daten, Slot-Symbol 4: Zellen 144..183 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 24 | 1632 | P | **Slot 1** Daten, Slot-Symbol 5: Zellen 184..215 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 25 | 1700 | – | **Slot 1** Daten, Slot-Symbol 6: Zellen 216..255 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 26 | 1768 | P | **Slot 1** Daten, Slot-Symbol 7: Zellen 256..287 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 27 | 1836 | – | **Slot 1** Daten, Slot-Symbol 8: Zellen 288..327 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 28 | 1904 | P | **Slot 1** Daten, Slot-Symbol 9: Zellen 328..359 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 29 | 1972 | – | **Slot 1** Daten, Slot-Symbol 10: Zellen 360..399 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 30 | 2040 | P | **Slot 1** Daten, Slot-Symbol 11: Zellen 400..431 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 31 | 2108 | – | **Slot 1** Daten, Slot-Symbol 12: Zellen 432..471 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 32 | 2176 | – | **Slot 1** Daten, Slot-Symbol 13: Zellen 472..511 (40 Zellen, Pilot-Träger tragen Daten); davon höchstens 32 genutzt (504 − 472) |  |
| 33 | 2244 | P | **nur Piloten** (Vorlauf-Pilotsymbol vor Slot 2; Daten-Träger = 0) |  |
| 34 | 2312 | – | **Slot 2** Daten, Slot-Symbol 0: Zellen 0..39 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 35 | 2380 | P | **Slot 2** Daten, Slot-Symbol 1: Zellen 40..71 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 36 | 2448 | – | **Slot 2** Daten, Slot-Symbol 2: Zellen 72..111 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 37 | 2516 | P | **Slot 2** Daten, Slot-Symbol 3: Zellen 112..143 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 38 | 2584 | – | **Slot 2** Daten, Slot-Symbol 4: Zellen 144..183 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 39 | 2652 | P | **Slot 2** Daten, Slot-Symbol 5: Zellen 184..215 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 40 | 2720 | – | **Slot 2** Daten, Slot-Symbol 6: Zellen 216..255 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 41 | 2788 | P | **Slot 2** Daten, Slot-Symbol 7: Zellen 256..287 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 42 | 2856 | – | **Slot 2** Daten, Slot-Symbol 8: Zellen 288..327 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 43 | 2924 | P | **Slot 2** Daten, Slot-Symbol 9: Zellen 328..359 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 44 | 2992 | – | **Slot 2** Daten, Slot-Symbol 10: Zellen 360..399 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 45 | 3060 | P | **Slot 2** Daten, Slot-Symbol 11: Zellen 400..431 (32 Zellen, 8 Pilot-Träger = Piloten) |  |
| 46 | 3128 | – | **Slot 2** Daten, Slot-Symbol 12: Zellen 432..471 (40 Zellen, Pilot-Träger tragen Daten) |  |
| 47 | 3196 | – | **Slot 2** Daten, Slot-Symbol 13: Zellen 472..511 (40 Zellen, Pilot-Träger tragen Daten); davon höchstens 32 genutzt (504 − 472) |  |
| 48 | 3264 | P | **nur Piloten** (Vorlauf-Pilotsymbol vor Slot 3; Daten-Träger = 0) | nur Piloten (Slot 3 wird nicht vergeben) |
| 49 | 3332 | – | **Slot 3** Daten, Slot-Symbol 0: Zellen 0..39 (40 Zellen, Pilot-Träger tragen Daten) | leer (Nullsymbol) |
| 50 | 3400 | P | **Slot 3** Daten, Slot-Symbol 1: Zellen 40..71 (32 Zellen, 8 Pilot-Träger = Piloten) | nur Piloten |
| 51 | 3468 | – | **Slot 3** Daten, Slot-Symbol 2: Zellen 72..111 (40 Zellen, Pilot-Träger tragen Daten) | leer (Nullsymbol) |
| 52 | 3536 | P | **Slot 3** Daten, Slot-Symbol 3: Zellen 112..143 (32 Zellen, 8 Pilot-Träger = Piloten) | nur Piloten |
| 53 | 3604 | – | **Slot 3** Daten, Slot-Symbol 4: Zellen 144..183 (40 Zellen, Pilot-Träger tragen Daten) | leer (Nullsymbol) |
| 54 | 3672 | P | **Slot 3** Daten, Slot-Symbol 5: Zellen 184..215 (32 Zellen, 8 Pilot-Träger = Piloten) | nur Piloten |
| 55 | 3740 | – | **Slot 3** Daten, Slot-Symbol 6: Zellen 216..255 (40 Zellen, Pilot-Träger tragen Daten) | leer (Nullsymbol) |
| 56 | 3808 | P | **Slot 3** Daten, Slot-Symbol 7: Zellen 256..287 (32 Zellen, 8 Pilot-Träger = Piloten) | nur Piloten |
| 57 | 3876 | – | **Slot 3** Daten, Slot-Symbol 8: Zellen 288..327 (40 Zellen, Pilot-Träger tragen Daten) | leer (Nullsymbol) |
| 58 | 3944 | P | **Slot 3** Daten, Slot-Symbol 9: Zellen 328..359 (32 Zellen, 8 Pilot-Träger = Piloten) | nur Piloten |
| 59 | 4012 | – | **Slot 3** Daten, Slot-Symbol 10: Zellen 360..399 (40 Zellen, Pilot-Träger tragen Daten) | **S0a** (Sync, kurze Sequenz, 1. Teil) |
| 60 | 4080 | P | **Slot 3** Daten, Slot-Symbol 11: Zellen 400..431 (32 Zellen, 8 Pilot-Träger = Piloten) | **S0b** (Sync, kurze Sequenz, 2. Teil) |
| 61 | 4148 | – | **Slot 3** Daten, Slot-Symbol 12: Zellen 432..471 (40 Zellen, Pilot-Träger tragen Daten) | **S1** (Sync, lange Sequenz) |
| 62 | 4216 | – | **Slot 3** Daten, Slot-Symbol 13: Zellen 472..511 (40 Zellen, Pilot-Träger tragen Daten); davon höchstens 32 genutzt (504 − 472) | **Sync-Info** (Piloten + 32 Daten-Zellen, QPSK) |
| 63 | 4284 | – | leer (Nullsymbol) |  |

DLCTRL-Belegung **[V]**: 56 QPSK-Symbole → Symbol 0 voll (32 Daten-Träger), Symbol 1 nur die ersten 24 Daten-Träger
(liquid-Index 0, 1, 3…6, 8…11, 13…16, 18, 19, 44, 45, 47…50, 52, 53); die Daten-Träger **54, 55, 57…60, 62, 63** von
Symbol 1 bleiben Null. Der Empfänger demoduliert trotzdem alle 64 Zellen (128 Softbits), der Decoder liest davon die
ersten 108 (`phy/phy_ue.c:191-198`).

Hinweis zur Spalte „P“ in Subframe 0: die Sync-Symbole 59…62 haben in `phy_bs_write_symbol()` Vorrang vor dem Pilot-Flag
(`else if`-Kette, `phy/phy_bs.c:530-543`); Symbol 60 ist dort also S0b und kein Pilot-Symbol, Symbol 62 wird trotz Flag „–“
mit Piloten erzeugt (`ofdmframegen_writesymbol`, `phy/phy_bs.c:163`). Das UE empfängt Symbol 62 in Subframe 0 entsprechend
als Pilot-Symbol (`phy/phy_ue.c:587-589`).

Kurzform DL: `0-1 DLCTRL | 2 leer | 3 Pilot | 4-17 Slot 0 | 18 Pilot | 19-32 Slot 1 | 33 Pilot | 34-47 Slot 2 | 48 Pilot | 49-62 Slot 3 | 63 leer`;
Subframe 0: `… | 48-58 nur Piloten/leer | 59 S0a | 60 S0b | 61 S1 | 62 Sync-Info | 63 leer`.

Auslösepunkte der Slot-Verarbeitung im UE (Zähler wird *vor* dem Vergleich erhöht, `phy/phy_ue.c:361-363`): DLCTRL nach
Symbol 1 (`:364-367`), Slot 0/1/2/3 nach Symbol 17/32/47/62 (`:368-412`); in Subframe 0 wird statt Slot 3 die Sync-Info
decodiert (`:401-402`) und nach Symbol 47 der Synchronisierer für die neue Sync-Suche zurückgesetzt (`:423-431`).

### 5.3 Tabelle „Subframe-Symbol-Index → Inhalt“ – Uplink (UE sendet)

Belege: Daten-Slot `k` auf `15k … 15k+13`, für `k ≥ 2` um 4 Symbole verschoben (`phy/phy_ue.c:679-685`, `phy/phy_bs.c:331-337`);
ULCTRL-Slot `n` auf Symbol `30 + 2n` (`phy/phy_ue.c:628`, `phy/phy_bs.c:384-385`); PTT-Symbole vor/nach belegten Slots
(`phy/phy_ue.c:634-639`, `:692-713`, Auswertung `:546-551`); Random-Access in Subframe 0 ab Symbol
`SUBFRAME_LEN-SLOT_LEN = 50` (`phy/phy_ue.c:519-533`), RA-Fenster der BS ab `rx_symbol >= 48` (`phy/phy_bs.c:567,576`);
in Subframe 0 vergibt der MAC UL-Slot 3 nicht (`mac/mac_bs.c:602-603`) und UL-Slot 1 nicht (`mac/mac_bs.c:489-491`).
Letzte Spalte: nominell zeitgleiches DL-Symbol `(s + 34) mod 64` (Abschnitt 5.4), „(n+1)“ = im folgenden DL-Subframe.

| Sym | Sample-Offset | P | Inhalt (jedes Subframe) | Abweichung in Subframe 0 | zeitgleiches DL-Symbol |
|---|---|---|---|---|---|
| 0 | 0 | P | **Slot 0** Daten, Slot-Symbol 0: Zellen 0..31 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 34 |
| 1 | 68 | – | **Slot 0** Daten, Slot-Symbol 1: Zellen 32..71 (40 Zellen, Pilot-Träger tragen Daten) |  | 35 |
| 2 | 136 | P | **Slot 0** Daten, Slot-Symbol 2: Zellen 72..103 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 36 |
| 3 | 204 | – | **Slot 0** Daten, Slot-Symbol 3: Zellen 104..143 (40 Zellen, Pilot-Träger tragen Daten) |  | 37 |
| 4 | 272 | P | **Slot 0** Daten, Slot-Symbol 4: Zellen 144..175 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 38 |
| 5 | 340 | – | **Slot 0** Daten, Slot-Symbol 5: Zellen 176..215 (40 Zellen, Pilot-Träger tragen Daten) |  | 39 |
| 6 | 408 | P | **Slot 0** Daten, Slot-Symbol 6: Zellen 216..247 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 40 |
| 7 | 476 | – | **Slot 0** Daten, Slot-Symbol 7: Zellen 248..287 (40 Zellen, Pilot-Träger tragen Daten) |  | 41 |
| 8 | 544 | P | **Slot 0** Daten, Slot-Symbol 8: Zellen 288..319 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 42 |
| 9 | 612 | – | **Slot 0** Daten, Slot-Symbol 9: Zellen 320..359 (40 Zellen, Pilot-Träger tragen Daten) |  | 43 |
| 10 | 680 | P | **Slot 0** Daten, Slot-Symbol 10: Zellen 360..391 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 44 |
| 11 | 748 | – | **Slot 0** Daten, Slot-Symbol 11: Zellen 392..431 (40 Zellen, Pilot-Träger tragen Daten) |  | 45 |
| 12 | 816 | P | **Slot 0** Daten, Slot-Symbol 12: Zellen 432..463 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 46 |
| 13 | 884 | – | **Slot 0** Daten, Slot-Symbol 13: Zellen 464..503 (40 Zellen, Pilot-Träger tragen Daten) |  | 47 |
| 14 | 952 | – | Guard (PTT_DOWN nach vorherigem / PTT_UP vor nächstem Slot bzw. Nullsymbol bei Slot-Verkettung) |  | 48 |
| 15 | 1020 | P | **Slot 1** Daten, Slot-Symbol 0: Zellen 0..31 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 49 |
| 16 | 1088 | – | **Slot 1** Daten, Slot-Symbol 1: Zellen 32..71 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 50 |
| 17 | 1156 | P | **Slot 1** Daten, Slot-Symbol 2: Zellen 72..103 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 51 |
| 18 | 1224 | – | **Slot 1** Daten, Slot-Symbol 3: Zellen 104..143 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 52 |
| 19 | 1292 | P | **Slot 1** Daten, Slot-Symbol 4: Zellen 144..175 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 53 |
| 20 | 1360 | – | **Slot 1** Daten, Slot-Symbol 5: Zellen 176..215 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 54 |
| 21 | 1428 | P | **Slot 1** Daten, Slot-Symbol 6: Zellen 216..247 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 55 |
| 22 | 1496 | – | **Slot 1** Daten, Slot-Symbol 7: Zellen 248..287 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 56 |
| 23 | 1564 | P | **Slot 1** Daten, Slot-Symbol 8: Zellen 288..319 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 57 |
| 24 | 1632 | – | **Slot 1** Daten, Slot-Symbol 9: Zellen 320..359 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 58 |
| 25 | 1700 | P | **Slot 1** Daten, Slot-Symbol 10: Zellen 360..391 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 59 |
| 26 | 1768 | – | **Slot 1** Daten, Slot-Symbol 11: Zellen 392..431 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 60 |
| 27 | 1836 | P | **Slot 1** Daten, Slot-Symbol 12: Zellen 432..463 (32 Zellen, 8 Pilot-Träger = Piloten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 61 |
| 28 | 1904 | – | **Slot 1** Daten, Slot-Symbol 13: Zellen 464..503 (40 Zellen, Pilot-Träger tragen Daten) | Slot 1 wird nicht vergeben (zeitgleich DL-Sync) | 62 |
| 29 | 1972 | – | Guard (PTT_DOWN nach Slot 1 / PTT_UP vor ULCTRL 0) |  | 63 |
| 30 | 2040 | P | **ULCTRL 0** (Piloten + 32 Daten-Zellen, QPSK, MCS 0) |  | 0 (n+1) |
| 31 | 2108 | – | Guard (PTT_DOWN nach ULCTRL 0 / PTT_UP vor ULCTRL 1) |  | 1 (n+1) |
| 32 | 2176 | P | **ULCTRL 1** (Piloten + 32 Daten-Zellen, QPSK, MCS 0) |  | 2 (n+1) |
| 33 | 2244 | – | Guard (PTT_DOWN nach ULCTRL 1 / PTT_UP vor Slot 2) |  | 3 (n+1) |
| 34 | 2312 | P | **Slot 2** Daten, Slot-Symbol 0: Zellen 0..31 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 4 (n+1) |
| 35 | 2380 | – | **Slot 2** Daten, Slot-Symbol 1: Zellen 32..71 (40 Zellen, Pilot-Träger tragen Daten) |  | 5 (n+1) |
| 36 | 2448 | P | **Slot 2** Daten, Slot-Symbol 2: Zellen 72..103 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 6 (n+1) |
| 37 | 2516 | – | **Slot 2** Daten, Slot-Symbol 3: Zellen 104..143 (40 Zellen, Pilot-Träger tragen Daten) |  | 7 (n+1) |
| 38 | 2584 | P | **Slot 2** Daten, Slot-Symbol 4: Zellen 144..175 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 8 (n+1) |
| 39 | 2652 | – | **Slot 2** Daten, Slot-Symbol 5: Zellen 176..215 (40 Zellen, Pilot-Träger tragen Daten) |  | 9 (n+1) |
| 40 | 2720 | P | **Slot 2** Daten, Slot-Symbol 6: Zellen 216..247 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 10 (n+1) |
| 41 | 2788 | – | **Slot 2** Daten, Slot-Symbol 7: Zellen 248..287 (40 Zellen, Pilot-Träger tragen Daten) |  | 11 (n+1) |
| 42 | 2856 | P | **Slot 2** Daten, Slot-Symbol 8: Zellen 288..319 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 12 (n+1) |
| 43 | 2924 | – | **Slot 2** Daten, Slot-Symbol 9: Zellen 320..359 (40 Zellen, Pilot-Träger tragen Daten) |  | 13 (n+1) |
| 44 | 2992 | P | **Slot 2** Daten, Slot-Symbol 10: Zellen 360..391 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 14 (n+1) |
| 45 | 3060 | – | **Slot 2** Daten, Slot-Symbol 11: Zellen 392..431 (40 Zellen, Pilot-Träger tragen Daten) |  | 15 (n+1) |
| 46 | 3128 | P | **Slot 2** Daten, Slot-Symbol 12: Zellen 432..463 (32 Zellen, 8 Pilot-Träger = Piloten) |  | 16 (n+1) |
| 47 | 3196 | – | **Slot 2** Daten, Slot-Symbol 13: Zellen 464..503 (40 Zellen, Pilot-Träger tragen Daten) |  | 17 (n+1) |
| 48 | 3264 | – | Guard (PTT_DOWN nach vorherigem / PTT_UP vor nächstem Slot bzw. Nullsymbol bei Slot-Verkettung) | Beginn RA-Fenster der BS (`rx_symbol >= 48`) | 18 (n+1) |
| 49 | 3332 | P | **Slot 3** Daten, Slot-Symbol 0: Zellen 0..31 (32 Zellen, 8 Pilot-Träger = Piloten) | RA: PTT_UP; Sendepuffer wird **nicht beschrieben** (effektiv Nullen, s. Hinweis unten) | 19 (n+1) |
| 50 | 3400 | – | **Slot 3** Daten, Slot-Symbol 1: Zellen 32..71 (40 Zellen, Pilot-Träger tragen Daten) | RA: **S0a** | 20 (n+1) |
| 51 | 3468 | P | **Slot 3** Daten, Slot-Symbol 2: Zellen 72..103 (32 Zellen, 8 Pilot-Träger = Piloten) | RA: **S0b** | 21 (n+1) |
| 52 | 3536 | – | **Slot 3** Daten, Slot-Symbol 3: Zellen 104..143 (40 Zellen, Pilot-Träger tragen Daten) | RA: **S1** | 22 (n+1) |
| 53 | 3604 | P | **Slot 3** Daten, Slot-Symbol 4: Zellen 144..175 (32 Zellen, 8 Pilot-Träger = Piloten) | RA: **Assoc-Request** (Piloten + 32 Daten-Zellen, QPSK) | 23 (n+1) |
| 54 | 3672 | – | **Slot 3** Daten, Slot-Symbol 5: Zellen 176..215 (40 Zellen, Pilot-Träger tragen Daten) | RA: PTT_DOWN; Sendepuffer wird **nicht beschrieben** → alter Pufferinhalt wird erneut gesendet (s. Hinweis unten) | 24 (n+1) |
| 55 | 3740 | P | **Slot 3** Daten, Slot-Symbol 6: Zellen 216..247 (32 Zellen, 8 Pilot-Träger = Piloten) | RA-Fenster (UE sendet Nullen) | 25 (n+1) |
| 56 | 3808 | – | **Slot 3** Daten, Slot-Symbol 7: Zellen 248..287 (40 Zellen, Pilot-Träger tragen Daten) | RA-Fenster (UE sendet Nullen) | 26 (n+1) |
| 57 | 3876 | P | **Slot 3** Daten, Slot-Symbol 8: Zellen 288..319 (32 Zellen, 8 Pilot-Träger = Piloten) | RA-Fenster (UE sendet Nullen) | 27 (n+1) |
| 58 | 3944 | – | **Slot 3** Daten, Slot-Symbol 9: Zellen 320..359 (40 Zellen, Pilot-Träger tragen Daten) | RA-Fenster (UE sendet Nullen) | 28 (n+1) |
| 59 | 4012 | P | **Slot 3** Daten, Slot-Symbol 10: Zellen 360..391 (32 Zellen, 8 Pilot-Träger = Piloten) | RA-Fenster (UE sendet Nullen) | 29 (n+1) |
| 60 | 4080 | – | **Slot 3** Daten, Slot-Symbol 11: Zellen 392..431 (40 Zellen, Pilot-Träger tragen Daten) | RA-Fenster (UE sendet Nullen) | 30 (n+1) |
| 61 | 4148 | P | **Slot 3** Daten, Slot-Symbol 12: Zellen 432..463 (32 Zellen, 8 Pilot-Träger = Piloten) | RA-Fenster (UE sendet Nullen) | 31 (n+1) |
| 62 | 4216 | – | **Slot 3** Daten, Slot-Symbol 13: Zellen 464..503 (40 Zellen, Pilot-Träger tragen Daten) | RA-Fenster (UE sendet Nullen) | 32 (n+1) |
| 63 | 4284 | – | Guard (PTT_DOWN nach Slot 3 / PTT_UP vor Slot 0 des Folge-Subframes) | RA-Fenster (UE sendet Nullen) | 33 (n+1) |

Kurzform UL: `0-13 Slot 0 | 14 G | 15-28 Slot 1 | 29 G | 30 ULCTRL 0 | 31 G | 32 ULCTRL 1 | 33 G | 34-47 Slot 2 | 48 G | 49-62 Slot 3 | 63 G`;
Subframe 0: `… | 49 PTT | 50 S0a | 51 S0b | 52 S1 | 53 Assoc-Request | 54 PTT aus`.

**Korrektur (Gegenprüfung) – RA-Symbole 49 und 54 sind keine garantierten Nullsymbole [C]:** In den Zweigen
`tx_symb == SUBFRAME_LEN-SLOT_LEN-1` (49) und `== SUBFRAME_LEN-SLOT_LEN+4` (54) ruft `phy_ue_write_symbol()` nur
`ptt_set_tx()` bzw. `ptt_set_rx()` auf und schreibt `txbuf_time` **nicht** (`phy/phy_ue.c:519-521`, `:532-533`; nur der
`else`-Zweig `:534-537` nullt). Gesendet wird, was an dieser Pufferstelle noch steht:

* `rt/client.c` (Hardware): ein Puffer fasst 2 Symbole (`SYMBOLS_PER_BUF 2`, `rt/client.c:43,422`) und wird jedes Mal
  an denselben zwei Stellen neu beschrieben (`rt/client.c:188-189`) → Symbol `s` erbt den Inhalt von Symbol `s − 2`.
  Symbol 49 erbt Symbol 47 (Nullen, `else`-Zweig) → Nullen. **Symbol 54 erbt Symbol 52 = S1** → S1 wird ein zweites
  Mal abgestrahlt, während PTT bereits auf Empfang geschaltet wird.
* `rt/test_mac.c` (Simulation): ein Symbol je Puffer (`rt/test_mac.c:169`) → Symbol 54 wiederholt Symbol 53 (Assoc-Request).

Nicht durch einen Lauf bestätigt (nur Quelltext). Für die HDL ist das eine Entwurfsentscheidung: sauber Nullen senden
(Abweichung von der Referenz im Symbol 54) oder die Wiederholung nachbilden. Die assoziierten Zweige `PTT_UP`/`PTT_DOWN`
nullen den Puffer dagegen ausdrücklich (`phy/phy_ue.c:546-551`).

**Ergänzung – PTT-Markierung um die ULCTRL-Symbole [C]:** `phy_map_ulctrl()` setzt das Guard-Symbol davor nur dann auf
`PTT_UP`, wenn `ul_symbol_alloc[first_symb-2] == NOT_USED` ist, und das Guard-Symbol danach nur dann auf `PTT_DOWN`, wenn
`ul_symbol_alloc[first_symb+2] == NOT_USED` ist; es setzt nie `DATA` (`phy/phy_ue.c:634-639`). Der MAC bildet zuerst alle
Daten-Slots (aufsteigend), danach die ULCTRL-Slots ab (`mac/mac_ue.c:212-247`, `:249-277`). Hat ein UE im selben Subframe
Daten-Slot 1 **und** ULCTRL 0, bleibt Symbol 29 daher auf dem von Slot 1 gesetzten `PTT_DOWN` stehen (PTT fällt ein Symbol
vor dem ULCTRL-Symbol 30 ab und wird nicht wieder gesetzt); dasselbe gilt für Symbol 31 bei ULCTRL 0 **und** ULCTRL 1.
Ob der BS-Scheduler solche Kombinationen vergibt, ist hier **OFFEN** (MAC-Dokument).

Guard-Symbole im UL: das UE setzt im Guard vor einem belegten Slot `PTT_UP`, danach `PTT_DOWN`; folgt direkt ein weiterer eigener
Slot, wird das Guard-Symbol als `DATA` markiert und – da es kein Pilot-Symbol ist und der Puffer dort nie beschrieben wird –
als Nullsymbol gesendet (`phy/phy_ue.c:694-704`, `:538-545`). In allen Fällen sind die Guard-Samples Null (`:547`, `:550`, `:554`).

Auslösepunkte der BS (`phy/phy_bs.c:458-509`, Zähler wird *nach* dem Vergleich erhöht): Slot 0 nach Symbol 13, Slot 1 nach 28,
ULCTRL 0 nach 30, ULCTRL 1 nach 32, Slot 2 nach 47, Slot 3 nach 62.

### 5.4 Zeitbezug DL ↔ UL (`DL_UL_SHIFT`)

* BS-Initialisierung: beim TX-Stand (Subframe 0, Symbol 0) steht der RX-Zähler auf Subframe 7, Symbol
  `SUBFRAME_LEN − DL_UL_SHIFT − DL_UL_SHIFT_COMP_BS` (`phy/phy_bs.c:78-79`). Ohne Kompensation (`USE_SIM`): Symbol 30.
  Nominell gilt also **UL-Symbol s ↔ DL-Symbol s + 34** (UL-Subframe n beginnt 34 Symbole = 2 312 Samples nach DL-Subframe n).
* UE: beim Sync wird `tx_symbol = rx_symbol + 1 − DL_UL_SHIFT + DL_UL_SHIFT_COMP_UE` mit `rx_symbol = 62` gesetzt
  (`phy/phy_ue.c:153-161`), also 29 (Simulation) bzw. 37 (Hardware); im Code als „TODO clarify“ markiert (`:160`).
* Die Werte 9 (BS) und 8 (UE) kompensieren laut Kommentar FIR-/Puffer-Laufzeiten der Pluto-Plattform (`phy/phy_config.h:60-63`).
  Für eine FPGA-Implementierung müssen sie neu bestimmt werden → **OFFEN**.
* Plausibilitätskontrolle über die MAC-Kollisionsprüfung (UE ist halbduplex): DL-Slot 0/1 von Subframe n kollidiert mit
  UL-Slot 2/3 von Subframe n−1, UL-Slot 0/1 mit DL-Slot 2/3 desselben Subframes (`mac/mac_bs.c:476-492`). Mit „+34“ ergibt
  sich genau das: UL-Slot 2 (34…47) ↔ DL-Symbole 4…17 (n+1) = DL-Slot 0; UL-Slot 3 (49…62) ↔ 19…32 = DL-Slot 1;
  UL-Slot 0 (0…13) ↔ 34…47 = DL-Slot 2; UL-Slot 1 (15…28) ↔ 49…62 = DL-Slot 3 bzw. in Subframe 0 die Sync-Symbole 59…62.
  ULCTRL 0 (UL-Symbol 30) fällt auf DL-Symbol 0 des Folge-Subframes (DLCTRL) – deshalb bekommt ein UE mit ULCTRL-Zuweisung
  im Folge-Subframe keine Slots (`mac/mac_bs.c:493-498`).

### 5.5 Random Access und Sync in Samples

* DL-Sync (Subframe 0): S0a ab Sample 59·68 = 4 012, S0b ab 4 080, S1 ab 4 148, Sync-Info ab 4 216, Ende 4 284 (relativ zum Subframe-Anfang).
* UL-RA (Subframe 0, nur nicht-assoziierte UEs): PTT ein bei Symbol 49, S0a 50, S0b 51, S1 52, Assoc-Request 53, PTT aus 54
  (`phy/phy_ue.c:519-533`; zum Pufferinhalt der Symbole 49/54 siehe Korrektur in Abschnitt 5.3). Die BS erwartet den Datenbeginn bei Symbol `SUBFRAME_LEN−SLOT_LEN+SYNC_SYMBOLS−1 = 53` und berechnet
  daraus den Timing-Vorhalt in Samples (`phy/phy_bs.c:581`).

## 6. MCS-Tabelle und Transportblockgrößen

### 6.1 Definition

| MCS | Modulation (`modem_create`) | bit/Symbol | FEC-Schema | Coderate | Beleg |
|---|---|---|---|---|---|
| 0 | `LIQUID_MODEM_QPSK` | 2 | `LIQUID_FEC_CONV_V27` | 1/2 | `phy/phy_common.c:47,57,65` |
| 1 | `LIQUID_MODEM_QPSK` | 2 | `LIQUID_FEC_CONV_V27P34` | 3/4 | `:48,58,66` |
| 2 | `LIQUID_MODEM_QAM16` | 4 | `LIQUID_FEC_CONV_V27` | 1/2 | `:49,59,67` |
| 3 | `LIQUID_MODEM_QAM16` | 4 | `LIQUID_FEC_CONV_V27P34` | 3/4 | `:50,60,68` |
| 4 | `LIQUID_MODEM_QAM64` | 6 | `LIQUID_FEC_CONV_V27` | 1/2 | `:51,61,69` |
| 5 | `LIQUID_MODEM_QAM64` | 6 | `LIQUID_FEC_CONV_V27P34` | 3/4 | `:52,62,70` |
| 6 | `LIQUID_MODEM_QAM256` | 8 | `LIQUID_FEC_CONV_V27` | 1/2 | `:53,63,71` |

Zusätzlich existiert ein eigener Decoder `fec_ctrl` (`LIQUID_FEC_CONV_V27`) für die Steuerkanäle (`phy/phy_common.c:56`,
Begründung Multithreading `phy/phy_common.h:76-77`). Steuerkanäle und Broadcast-Slots benutzen immer MCS 0
(`phy/phy_bs.c:129,235`, `phy/phy_ue.c:264,319,457,608`).

### 6.2 Berechnung (`get_tbs_size`, `phy/phy_common.c:120-125`)

```
symbols  = (SLOT_LEN - pilot_symbols_per_slot)*(num_data_sc + num_pilot_sc) + pilot_symbols_per_slot*num_data_sc
         = 7*40 + 7*32 = 504 Zellen
enc_bits = symbols * bps
tbs_bits = (int)((enc_bits - 16) * rate)        // rate ist float (fec_get_rate: 1./2. bzw. 3./4.,
                                                //  liquid/src/fec/src/fec.c:419,424)
tbs_bytes = tbs_bits / 8                        // Ganzzahldivision, überall als blocksize/8 benutzt
                                                //  (phy/phy_bs.c:183-185, phy/phy_ue.c:265-267)
```

Codierte Länge (Bytes):

* `V27`: `enc_bytes = 2·n + 2` (`liquid/src/fec/src/fec.c:225`). Tatsächlich entstehen `2·(8n+6) = 16n+12` Codebits plus
  **4 Null-Füllbits** (`liquid/src/fec/src/fec_conv.c:110-129`).
* `V27P34`: `N = 8n + 6`; `enc_bits = N + (N+2)/3` (Ganzzahl); `enc_bytes = ceil(enc_bits/8)` (`fec.c:230`, `:324-341`).

Anzahl Modulationssymbole: `num_repacked = ceil(enc_bytes·8 / bps)` (`phy/phy_bs.c:207`, `phy/phy_ue.c:674`).

### 6.3 Ergebnis **[R]** (`dump_stdout.txt`, Abschnitt „MCS TABLE“)

| MCS | Mod. | Rate | TBS [bit] | **TBS [Byte]** (inkl. 2 Byte CRC16) | Codebits ohne Füllbits | Füllbits (FEC) | `enc_bytes` | `enc_bits` | Mod.-Symbole | Füllbits im letzten Mod.-Symbol | ungenutzte Zellen von 504 | Interleaver M × N |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | QPSK | 1/2 | 496 | **62** | 1004 | 4 | 126 | 1008 | 504 | 0 | 0 | 12 × 11 |
| 1 | QPSK | 3/4 | 744 | **93** | 1000 | 0 | 125 | 1000 | 500 | 0 | 4 | 12 × 11 |
| 2 | 16QAM | 1/2 | 1000 | **125** | 2012 | 4 | 252 | 2016 | 504 | 0 | 0 | 16 × 16 |
| 3 | 16QAM | 3/4 | 1500 | **187** (1496 bit; 4 bit verschenkt) | 2003 | 5 | 251 | 2008 | 502 | 0 | 2 | 16 × 16 |
| 4 | 64QAM | 1/2 | 1504 | **188** | 3020 | 4 | 378 | 3024 | 504 | 0 | 0 | 20 × 19 |
| 5 | 64QAM | 3/4 | 2256 | **282** | 3016 | 0 | 377 | 3016 | 503 | 2 | 1 | 20 × 19 |
| 6 | 256QAM | 1/2 | 2008 | **251** | 4028 | 4 | 504 | 4032 | 504 | 0 | 0 | 23 × 22 |

Hinweise:

* Nutzlast für MAC-Nachrichten = TBS − 2 Byte CRC16 (`mac/mac_channels.c:90,103,116-119`).
* MCS 6 (251 Byte) liegt unter MCS 5 (282 Byte).
* Im DL kommen zu den „ungenutzten Zellen“ weitere 8 hinzu (512 statt 504 verfügbar, Abschnitt 4.2).
* Brutto-Durchsatz eines Subframes bei MCS 5: 4 Slots · 282 Byte / 17 ms ≈ 531 kbit/s je Richtung (abgeleitet).

### 6.4 Steuerkanäle

| Kanal | Nutzbytes | Rechnung | Codiert | QPSK-Symbole | Zellen | Beleg |
|---|---|---|---|---|---|---|
| ULCTRL / Sync-Info / Assoc-Request | **3** (2 Daten + CRC8) | `get_ulctrl_slot_size`: `(32·2 − 16)·0.5 = 24 bit` | 8 Byte (60 Codebits + 4 Füllbits) | 32 | 32 Daten-Zellen eines Pilot-Symbols (voll) | `phy/phy_common.c:128-134`; **[R]** |
| DLCTRL | **6** (5 Daten + CRC8) | `(2·NUM_SLOT + NUM_ULCTRL_SLOT)/2 + 1` | 14 Byte (108 Codebits + 4 Füllbits) | 56 | 64 Daten-Zellen in Symbol 0+1, die letzten 8 bleiben Null | `phy/phy_bs.c:237-257`; **[R]** |

## 7. Verarbeitungsketten je Kanal

„Scr“ = `scramble_data`, „Ilv“ = Interleaver. Senderichtung; der Empfänger kehrt die Reihenfolge um.

| Kanal | CRC | Scr | FEC | Ilv | Modulation | Abbildung | Beleg Sender | Beleg Empfänger |
|---|---|---|---|---|---|---|---|---|
| DL-/UL-Daten-Slot | CRC16 (im MAC, `lchan_calc_crc`) | nein | MCS-abhängig | **ja** | MCS-abhängig | `phy_mod` über 14 Symbole | `phy/phy_bs.c:172-228`, `phy/phy_ue.c:647-718` | `phy/phy_ue.c:251-312`, `phy/phy_bs.c:307-366` |
| DLCTRL | CRC8 über 5 Byte | **ja** (6 Byte) | V27 | nein | QPSK | `phy_mod` Symbole 0…1 | `phy/phy_bs.c:230-261` | `phy/phy_ue.c:184-244` |
| Sync-Info (DL, Subframe 0, Symbol 62) | CRC8 über 2 Byte | **ja** (3 Byte) | V27 | nein | QPSK | alle 32 DATA-Träger, Index aufsteigend | `phy/phy_bs.c:123-164` | `phy/phy_ue.c:315-352` |
| ULCTRL | CRC8 über 2 Byte (im MAC, `mac/mac_ue.c:266-268`) | nein | V27 | nein | QPSK | `phy_mod` Symbol 30 bzw. 32 | `phy/phy_ue.c:601-644` | `phy/phy_bs.c:369-397` |
| Assoc-Request (RACH) | CRC8 über 2 Byte | nein | V27 | nein | QPSK | alle 32 DATA-Träger, Index aufsteigend | `phy/phy_ue.c:450-497` | `phy/phy_bs.c:400-447` |

Reihenfolge im Daten-Slot (Sender): `fec_encode` → `interleaver_encode` → `liquid_repack_bytes(8 → bps)` → `phy_mod`
(`phy/phy_bs.c:196-216`). Empfänger: `phy_demod_soft` → `interleaver_decode_soft` → `fec_decode_soft`
(`phy/phy_bs.c:338-347`, `phy/phy_ue.c:275-286`), CRC-Prüfung im MAC.

Inhalte der Steuerkanäle:

* **DLCTRL** (`phy/phy_bs.c:264-304`), Typ `dlctrl_alloc_t` = Byte mit zwei 4-bit-Feldern (`phy/phy_common.h:42-48`):

  | Byte | Feld `h4` | Feld `l4` |
  |---|---|---|
  | 0 | DL-Slot 0 User-ID | DL-Slot 1 User-ID |
  | 1 | DL-Slot 2 | DL-Slot 3 |
  | 2 | UL-Slot 0 | UL-Slot 1 |
  | 3 | UL-Slot 2 | UL-Slot 3 |
  | 4 | ULCTRL-Slot 0 | ULCTRL-Slot 1 |
  | 5 | CRC8 über Byte 0…4 (`phy/phy_bs.c:240`) | |

  **Achtung Bitfeld-Lage:** `h4` ist das zuerst deklarierte Bitfeld und liegt mit GCC (x86-64 und `arm-linux-gnueabihf`,
  beide per Compiler-Test geprüft: `h4=0xA, l4=0x5 → 0x5A`) in den **niederwertigen** 4 Bits; `l4` in den höherwertigen.
  Also `byte = (l4 << 4) | h4` – entgegen der Namensgebung. User-ID 0 = unbenutzt, 1 = Broadcast (`mac/mac_config.h:54-56`).
  Der Puffer wird **in place** verwürfelt (`phy/phy_bs.c:243`) und vor dem nächsten Subframe komplett neu beschrieben.
* **Sync-Info:** `data[0] = rxgain`, `data[1] = txgain` der BS (int → uint8), `data[2] = CRC8` (`phy/phy_bs.c:135-138`).
* **Assoc-Request:** `data[0] = rachuserid` (Zufallswert 0…15), `data[1] = rach_try_cnt`, `data[2] = CRC8` (`phy/phy_ue.c:463-470`).

**[R]** Golden-Vektoren (aus `dump_stdout.txt`):

```
DLCTRL dd={2,3,0,1} ud={4,0,5,0} uc={6,7}
  roh+crc8  : 32 10 04 05 76 ca
  scrambled : 86 7a 8f c0 c2 a0
  encoded   : df 16 00 57 71 0a 81 97 e8 ea 20 1e c0 00
  qpsk syms : 3 1 3 3 0 1 1 2 0 0 0 0 1 1 1 3 1 3 0 1 0 0 2 2 2 0 0 1 2 1 1 3 3 2 2 0 3 2 2 2 0 2 0 0 0 1 3 2 3 0 0 0 0 0 0 0
SYNC-INFO rxgain=70 txgain=0
  roh+crc8  : 46 00 df
  scrambled : f2 6a 54
  encoded   : e6 64 b8 2b 2a 40 7b 00
  qpsk syms : 3 2 1 2 1 2 1 0 2 3 2 0 0 2 2 3 0 2 2 2 1 0 0 0 1 3 2 3 0 0 0 0
```

## 8. Hilfsfunktionen im Detail

Durchgängige Bitreihenfolge: **MSB zuerst** – beim Einlesen in den Faltungscodierer (`liquid/src/fec/src/fec_conv.c:98`),
beim Packen der Codebits (`:103-104`) und beim Umpacken auf Modulationssymbole (`liquid/src/utility/src/pack_bytes.c:303-317`).
„Bitindex“ in diesem Dokument: `b = 8·Byte + k`, `k = 0` ist das MSB.

### 8.1 CRC (`crc_generate_key`, `liquid/src/fec/src/crc.c`)

| | CRC8 (`LIQUID_CRC_8`) | CRC16 (`LIQUID_CRC_16`) |
|---|---|---|
| Polynom | 0x07 (`liquid/include/liquid.internal.h:83`), bit-reflektiert benutzt: **0xE0** (`crc.c:255`) | 0x8005 (`liquid.internal.h:84`), reflektiert: **0xA001** (`crc.c:283`) |
| Register | `unsigned int key = ~0` → **32 bit, 0xFFFFFFFF** (`crc.c:254`) | ebenso (`crc.c:282`) |
| Schritt | `key ^= Byte; 8×: mask = -(key&1); key = (key>>1) ^ (poly & mask)` (`crc.c:256-263`) | (`crc.c:284-291`) |
| Ausgang | `(~key) & 0xFF` (`crc.c:264`) | `(~key) & 0xFFFF` (`crc.c:292`) |
| Ablage | 1 Byte am Blockende (`mac/mac_channels.c:121-122`, `phy/phy_bs.c:240`) | High-Byte zuerst (`mac/mac_channels.c:117-119`) |

**Falle:** weil das Register 32 bit breit mit lauter Einsen startet, schieben sich in den ersten 24 (CRC8) bzw. 16 (CRC16)
Bit-Schritten Einsen von oben in das eigentliche CRC-Register. Das ist **kein** Standard-CRC mit Init 0xFF/0xFFFF. **[R]**:

* Ein Nachbau mit 32-bit-Register stimmt für 5 000 Zufallsblöcke mit liquid überein.
* Äquivalent (per Python geprüft, nur für Längen ≥ 4 Byte): Standard-CRC (reflektiert, Init 0xFF bzw. 0xFFFF, Ausgang invertiert)
  über die Nachricht, in der bei CRC8 die Bytes 1…3 und bei CRC16 die Bytes 2…3 invertiert wurden.
  Für die 2-Byte-Steuerblöcke gilt diese Umformung nicht → in der HDL das 32-bit-Schieberegister nachbilden.
* Prüfwerte: `CRC8("123456789") = 0x23`, `CRC16("123456789") = 0xB4D3`, `CRC8(5×0x00) = 0xD7`, `CRC8(2×0x00) = 0x24`, `CRC16(2×0x00) = 0xB001`.

`lchan_calc_crc()` füllt vorher unbenutzte Nutzbytes ab `writepos+1` mit `rand()` (`mac/mac_channels.c:112-114`); das bleibt Sache des MAC.

### 8.2 Scrambler / Whitening (`scramble_data`, `liquid/src/random/src/scramble.c:33-53`)

Kein LFSR, sondern XOR mit einer festen 4-Byte-Maske, byteweise periodisch: Byte `i` wird mit
`{0xB4, 0x6A, 0x8B, 0xC5}[i mod 4]` verknüpft (`liquid/include/liquid.internal.h:1830-1833`).
`unscramble_data` = dieselbe Operation (`scramble.c:55-60`). Angewendet **nur** auf DLCTRL (6 Byte) und Sync-Info (3 Byte),
jeweils **vor** der FEC (`phy/phy_bs.c:141,243`; Gegenstück `phy/phy_ue.c:201,339`). Daten-Slots, ULCTRL und RACH werden
nicht verwürfelt. **[R]** `scramble_data(10×0x00) = b4 6a 8b c5 b4 6a 8b c5 b4 6a`.

### 8.3 Faltungscode K=7 (`LIQUID_FEC_CONV_V27`) und Punktierung 3/4 (`V27P34`)

* Schieberegister: `sr = (sr << 1) | bit` (neues Bit = LSB), Ausgabe je Eingangsbit `parity(sr & poly[0])`, dann `parity(sr & poly[1])`
  (`liquid/src/fec/src/fec_conv.c:96-107`); `poly = {V27POLYA, V27POLYB} = {0x6D, 0x4F}`
  (`liquid/src/fec/src/fec_conv_poly.c:32-33`, `libfec/fec.h:13-14`), ohne Invertierung.
* In üblicher Notation (aktuelles Bit = höchstwertige Stelle): `0x6D` ≙ **133 oktal** (`d0⊕d2⊕d3⊕d5⊕d6`), `0x4F` ≙ **171 oktal**
  (`d0⊕d1⊕d2⊕d3⊕d6`), Ausgabereihenfolge **A (133) vor B (171)** – das entspricht dem Codierer aus IEEE 802.11a/g.
  **[R]** Ein unabhängiger Nachbau in dieser Notation stimmt für je 2 000 Zufallsblöcke mit `fec_encode` überein.
* Terminierung: Startzustand 0, **6 Null-Tailbits** (`fec_conv.c:110-121`), danach Auffüllen mit Nullbits auf die Bytegrenze (`:123-129`).
* Punktierung 3/4: Matrix `{1,1,0 ; 1,0,1}` (Zeile 0 = Ausgang A, Zeile 1 = Ausgang B), Periode `P = 3`
  (`liquid/src/fec/src/fec_conv_pmatrix.c:32-35`, `fec_conv_punctured.c:328-335`). Gesendet wird pro 3 Eingangsbits
  **A0 B0 A1 B2**; der Spaltenzähler `p` läuft **über die Tailbits weiter** (`fec_conv_punctured.c:112-124`, `:130-145`).
  Polynome, Ausgabereihenfolge und dieses Punktierungsmuster wurden mit einem eigenen Modell über 3 000 Zufallsblöcke je Rate
  gegen `fec_encode` bestätigt **[V]**.
* Hinweis zur Wiederverwendung von openofdm_tx: dort ist `bits_out[1] = d0⊕d2⊕d3⊕d5⊕d6` (= HNAP-Ausgang **A**, 133) und
  `bits_out[0] = d0⊕d1⊕d2⊕d3⊕d6` (= HNAP-Ausgang **B**, 171)
  (`/home/kevin/claude-ralph/hnap/refs/openwifi-hw/ip/openofdm_tx/src/convenc.v:24-25`). Welche der beiden Leitungen dort
  zuerst gesendet wird und wie dort punktiert wird, ist hier **OFFEN** (Dokument 06).
* **[R]** Prüfwerte: `V27(0x80) → df 2c 00 00`, `V27P34(0x80) → dc c0 00`.
* Decoder: Depunktierung fügt an den gelöschten Stellen `LIQUID_SOFTBIT_ERASURE = 127` ein (`fec_conv_punctured.c:238-250`);
  Viterbi über `8n + 6` Schritte mit Startzustand 0 und Rückverfolgung ab Endzustand 0
  (`fec_conv.c:194-196`, `fec_conv_punctured.c:264-267`); die Füllbits am Blockende werden nicht gelesen.
* **Korrektur (Gegenprüfung) – tatsächlich benutzte Viterbi-Arithmetik.** Die frühere Fassung beschrieb hier die portable
  Variante (`libfec/viterbi27_port.c`: 32-bit-Pfadmetriken, Zweigmetrik `(Branchtab[0]^sym0) + (Branchtab[1]^sym1)` mit
  voller 8-bit-Auflösung, `:119-129`). Diese Variante wird weder auf dem x86-Referenzrechner noch auf dem ARM benutzt
  (Abschnitt 0). Die real laufenden Varianten SSE2 und NEON rechnen beide so (`libfec/viterbi27_sse2.c:27-41`, `:43-51`,
  `:121-171`; `libfec/viterbi27_neon.c:29-43`, `:45-53`, `:148-209`):

  ```
  Branchtab[r][i] = parity((2*i) & poly[r]) ? 255 : 0        // i = 0..31, poly = {0x6D, 0x4F}
  Pfadmetrik: 8 bit, modulo 256; Start: alle 63, Zustand 0 = 0
  je Codebit-Paar (sym0, sym1) und i = 0..31:
      metric = ((((Branchtab[0][i] ^ sym0) + (Branchtab[1][i] ^ sym1) + 1) >> 1) >> 4)    // 0..15 (rundender Mittelwert, dann >>4)
      m0 = old[i]    + metric;        m1 = old[i+32] + (15 - metric);
      m2 = old[i]    + (15 - metric); m3 = old[i+32] + metric;                            // alles 8 bit mit Überlauf
      dec0 = (int8)(m0 - m1) > 0;  new[2i]   = dec0 ? m1 : m0;     // Entscheidungsbit für Zustand 2i
      dec1 = (int8)(m2 - m3) > 0;  new[2i+1] = dec1 ? m3 : m2;     // Entscheidungsbit für Zustand 2i+1
  Rückverfolgung über den ganzen Block ab Endzustand 0:
      endstate = 0; für nbits = 8n-1 … 0:  k = dec[nbits + 6][endstate >> 2];
                                           endstate = (endstate >> 1) | (k << 7);  data[nbits >> 3] = endstate
  ```

  (Rückverfolgung: `viterbi27_sse2.c:79-107`, identisch `viterbi27_port.c:75-104`.) Die Softbits gehen also effektiv nur
  mit **4 bit Zweigmetrik je Codebit-Paar** ein; eine Auslöschung 127 ergibt `127^0 = 127` bzw. `127^255 = 128`.
  **[V]** Ein eigenes C-Modell genau dieser Arithmetik liefert für je 4 000 Blöcke (Rate 1/2 und 3/4, Blocklängen
  3/6/62/93/125/187/188/282/251 Byte, von fehlerfrei bis stark gestört, darunter 1 929 bzw. 2 820 Blöcke mit
  Decodierfehlern) **byteidentische** Ausgaben wie `fec_decode_soft`; das Modell der portablen Variante weicht bei
  gestörten Blöcken in 1 906 bzw. 2 771 Fällen ab (`scratch/01_verify/vit.c`, `vit_out.txt`).
  Folgerung: Ein HDL-Viterbi mit 8-bit-Modulo-Pfadmetrik, 4-bit-Zweigmetrik und vollständiger Rückverfolgung kann die
  Referenz **bitgenau** treffen (auch im Fehlerfall). Ein Viterbi mit begrenzter Rückverfolgungstiefe oder anderer
  Metrik-Quantisierung (z. B. openofdm) liefert nur bei eindeutigem Überlebenspfad dieselben Bytes → dann Vergleich auf
  Byte-/CRC-Ebene bei ungestörten Vektoren.

### 8.4 Interleaver (`liquid/src/fec/src/interleaver.c`)

* Pro MCS ein Objekt `interleaver_create(enc_bytes)` (`phy/phy_common.c:81-85`); Tiefe fest 4 (`interleaver.c:85`).
* Dimensionen: `M = 1 + floor(sqrt(n))`; `N = n / M; while (n >= M*N) N++` (`interleaver.c:88-91`), Werte siehe Tabelle 6.3.
* `interleaver_encode` (`:123-134`) = 4 nacheinander ausgeführte Tausch-Durchläufe auf dem **Byte**-Feld:
  1. `interleaver_permute(x, n, M, N)` – tauscht ganze Bytes,
  2. `interleaver_permute_mask(x, n, M, N+2, 0x0F)` – tauscht nur die unteren 4 Bits,
  3. `interleaver_permute_mask(x, n, M, N+4, 0x55)`,
  4. `interleaver_permute_mask(x, n, M, N+8, 0x33)`.
* Ein Durchlauf (`:192-219`, mit Maske `:254-284`):

  ```
  m = 0; nn = n/3; n2 = n/2;
  for (i = 0; i < n2; i++) {
      do { j = m*N + nn; m++; if (m == M) { nn = (nn+1) % N; m = 0; } } while (j >= n2);
      tausche x[2*j+1] <-> x[2*i]          // mit Maske: nur die Bits, die in der Maske gesetzt sind
  }
  ```

  Bei ungeradem `n` (MCS 1, 3, 5) bleibt das letzte Byte unberührt (Indizes reichen nur bis `2·n2 − 1`).
* Die Decodierung führt dieselben vier Durchläufe in umgekehrter Reihenfolge aus (`:157-168`); die Soft-Variante arbeitet auf
  8 Softbits je Byte, Maskenbit `(mask >> (7−k)) & 1` ↔ Softbit `k` (`:174-185`, `:287-321`).
* **[R]** Für jedes MCS ist das Ganze eine **feste Bit-Permutation**: `out_bit[p] = in_bit[perm[p]]`; der Soft-Deinterleaver ist
  exakt die Umkehrung (`deint[perm[p]] = llr[p]`). Beides gegen liquid geprüft (Zufallsdaten). Die Tabellen liegen als
  `interleaver_perm_mcs0…6.txt` vor (1008 / 1000 / 2016 / 2008 / 3024 / 3016 / 4032 Einträge, zusammen 16 104 Einträge
  zu je ≤ 12 bit ≈ 193 kbit ROM, falls alle MCS in der PL liegen sollen).
* Der Interleaver wirkt **nur** auf Daten-Slots, nicht auf Steuerkanäle (Abschnitt 7).

### 8.5 Umpacken und Modulation

`liquid_repack_bytes(in, 8, enc_bytes, out, bps, …)` (`liquid/src/utility/src/pack_bytes.c:270-339`): der Bitstrom wird MSB-zuerst
in Gruppen zu `bps` Bits geschnitten; das zuerst gesendete Bit ist das **MSB des Modulationssymbols**; ein unvollständiges
letztes Symbol wird rechts mit Nullen aufgefüllt (`:331-336`, betrifft nur MCS 5).

**QPSK** (`liquid/src/modem/src/modem_qpsk.c:53-60`): Symbolwert `s = (b1 b0)`, `b1` = zuerst gesendetes Bit.
`Re = (b0 ? −1 : +1)/√2`, `Im = (b1 ? −1 : +1)/√2`. Also: **erstes Bit → Q, zweites Bit → I; Bit 0 ↔ positiv.**

| s | Bits (b1 b0) | I | Q |
|---|---|---|---|
| 0 | 00 | +0,7071 | +0,7071 |
| 1 | 01 | −0,7071 | +0,7071 |
| 2 | 10 | +0,7071 | −0,7071 |
| 3 | 11 | −0,7071 | −0,7071 |

**QAM16/64/256** (`liquid/src/modem/src/modem_qam.c:103-119`): die **oberen** `bps/2` Bits (zuerst gesendet) bestimmen **I**, die
unteren **Q**; je Achse `g = gray_decode(Teilwort)` (`liquid/src/modem/src/modem_utilities.c:250-268`), Pegel
`(2·g − L + 1)·α` mit `L = 2^(bps/2)`. `α = 1/√10`, `1/√42`, `1/√170` (`liquid/include/liquid.internal.h:1327-1331`, Auswahl
`modem_qam.c:60-64`) → mittlere Leistung 1. Abbildung Teilwort → Pegel (in Einheiten von α), identisch für I und Q **[R]**:

| Modulation | Teilwort → Pegel |
|---|---|
| 16QAM | 00→−3, 01→−1, 11→+1, 10→+3 |
| 64QAM | 000→−7, 001→−5, 011→−3, 010→−1, 110→+1, 111→+3, 101→+5, 100→+7 |
| 256QAM | Gray-Folge entsprechend, −15 … +15 (vollständig in `const_qam256.txt`) |

Achtung: Vorzeichenkonvention von QPSK (Bit 0 ↔ **positiv**) und QAM (Teilwort 0…0 ↔ **negativster** Pegel) ist verschieden,
ebenso die Achsenzuordnung des ersten Bits (QPSK: Q, QAM: I). Vollständige Tabellen: `const_qpsk.txt`, `const_qam16.txt`,
`const_qam64.txt`, `const_qam256.txt`.

### 8.6 `phy_mod` (`phy/phy_common.c:151-166`) – Zellen-Reihenfolge

```
for sym_idx = first_symb .. last_symb:
  for i = first_sc .. last_sc:                 // Aufrufer übergeben immer 0 .. nfft-1
    if ((pilot_symbols_tx[sym_idx]==NO_PILOT && pilot_sc[i]!=NULL) || pilot_sc[i]==DATA):
        txdata_f[subframe][sym_idx][i] = modem_modulate(mcs, data[n++])
        if (n >= buf_len) return
```

* Reihenfolge: Symbol für Symbol; innerhalb eines Symbols **aufsteigender liquid-Index 0…63**, d. h. zuerst die Bins 0…+19,
  dann −20…−1 (nicht frequenzaufsteigend!).
* `subframe` ist 0/1 (gerade/ungerade), `data[]` enthält ein Modulationssymbol je Byte.
* Werte in `txdata_f` sind die unskalierten Konstellationspunkte; die Skalierung `g_data` folgt erst im OFDM-Generator (Abschnitt 10).
* Nicht beschriebene Zellen: bei der BS Null (Puffer wird nach jedem gesendeten Symbol gelöscht, `phy/phy_bs.c:547`);
  beim UE wird `txdata_f` **nicht** gelöscht (`phy/phy_ue.c:509-564` enthält kein `memset` auf `txdata_f`) – dort bleiben in
  ungenutzten Zellen alte Werte früherer Slots stehen.
* Vollständige Zellenlisten **[R]**: `cell_order_dl_slot0.txt` (512 Zellen, Symbole 4…17) und `cell_order_ul_slot0.txt`
  (504 Zellen, Symbole 0…13).

Zellen je Slot-Symbol (j = 0…13):

| | j=0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | Summe |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DL (Symbole 4+15k+j) | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 40 | 512 |
| UL (Slot-Symbol j) | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 32 | 40 | 504 |

Belegung des letzten Slot-Symbols (j = 13): DL `Mod.-Symbole − 472` → 32 / 28 / 32 / 30 / 32 / 31 / 32 Zellen für MCS 0…6;
UL `Mod.-Symbole − 464` → 40 / 36 / 40 / 38 / 40 / 39 / 40 Zellen.

Für die Einzelsymbol-Kanäle (Sync-Info, Assoc-Request) wird nicht `phy_mod` benutzt, sondern eine eigene Schleife über alle
Träger mit `pilot_sc[i]==DATA` in aufsteigendem Index (`phy/phy_bs.c:157-161`, `phy/phy_ue.c:486-490`) – gleiche Reihenfolge
wie `phy_mod` auf einem Pilot-Symbol.

### 8.7 `phy_demod_soft` (`phy/phy_common.c:170-190`) und Softbit-Format

* Gleiche Zellen-Reihenfolge und -Auswahl wie `phy_mod`, Quelle `rxdata_f[sym_idx][i]` (entzerrte Träger aus dem Callback des
  Synchronisierers, `phy/phy_ue.c:361`, `phy/phy_bs.c:456`).
* Je Zelle `bps` Softbits, in der Reihenfolge der gesendeten Bits (Softbit 0 = MSB des Symbols = zuerst gesendet).
* **Softbit-Format:** `unsigned char`, **0 = sicher „0“, 255 = sicher „1“, 127 = Auslöschung** (`liquid/include/liquid.h:1030-1032`).
* Abbruchbedingung: nach jeder Zelle `written += bps; if (written + bps >= num_llr) return;` (`phy/phy_common.c:183-186`).
  → **Die letzte Zelle wird nie demoduliert** (Abschnitt 11, Punkt 1).

**QPSK-Softdemapper** (`liquid/src/modem/src/modem_qpsk.c:77-108`), `gamma = 5.8`:

```
soft[0] = clip_0_255( (int)( (-2*Im(x)*5.8)*16 + 127 ) )     // erstes Bit aus Q
soft[1] = clip_0_255( (int)( (-2*Re(x)*5.8)*16 + 127 ) )     // zweites Bit aus I
```

d. h. `soft = 127 − 185,6·Komponente` in `float`, Umwandlung nach `int` schneidet zur Null hin ab. **Korrektur
(Gegenprüfung):** die Sättigung ist unsymmetrisch – Softbit 0 ab Komponente > 126/185,6 = **+0,6789**, Softbit 255 ab
Komponente ≤ −128/185,6 = **−0,6897** (die frühere Angabe „±0,684“ war der Mittelwert) **[V]**. Ein idealer Punkt ±0,7071
liefert 0 bzw. 255, der Wert 0 liefert 127 **[V]**.

**QAM-Softdemapper** (`liquid/src/modem/src/modem_common.c:392-411`, `:440-515`):

1. Harte Entscheidung je Achse per sukzessiver Schwellen (`:570-602`, Schwellen `ref[k] = 2^k·α`, `modem_qam.c:82-83`),
   Gray-Codierung, `s = (s_i << bps/2) + s_q`, `x_hat = x − Rest` (`modem_qam.c:122-144`).
2. `dmin_0[k] = dmin_1[k] = 8.0`; Abstand² zum entschiedenen Punkt wird für jedes Bit `k` in `dmin_{Bitwert}` eingetragen (`:458-477`).
3. Für die **4 nächsten Nachbarn** des entschiedenen Symbols (Tabelle `demod_soft_neighbors`, erzeugt in `:606-666`, `p = 4` für
   `bps ≥ 4`, `modem_qam.c:94-95`) Abstand² berechnen und die Minima je Bit/Bitwert nachführen (`:480-503`).
4. `soft[k] = clip_0_255( (int)( ((dmin_0[k] − dmin_1[k]) · gamma) · 16 + 127 ) )` mit `gamma = 1.2·M` = 19,2 / 76,8 / 307,2
   für 16/64/256QAM (`:453`, `:506-511`).

Hat keiner der 4 Nachbarn den komplementären Bitwert, bleibt der Startwert 8.0 stehen → Sättigung auf 0 bzw. 255.

**Ergänzung (Gegenprüfung) – Eigenheit der 256QAM-Nachbartabelle [C]+[V]:** `demod_soft_neighbors` ist ein
`unsigned char`-Feld und wird mit dem „ungültig“-Marker `M` vorbelegt (`modem_common.c:617`, `:634-638`). Für 256QAM ist
`M = 256`, als `unsigned char` also **0**. Solange in einer Zeile noch ein unbelegter Eintrag (= 0) steht, gilt Symbol 0
als „schon enthalten“ (`:650-654`) – **Symbol 0 wird deshalb nie als Nachbar eingetragen**. Betroffen sind 8 Tabelleneinträge
(Zeilen der Symbole um die Ecke −15/−15), z. B. Symbol 1: liquid `17, 3, 16, 19` statt geometrisch `0, 17, 3, 16`;
Symbol 16: liquid `17, 48, 1, 49` statt `0, 17, 48, 1`. Mit einer „sauber“ berechneten Tabelle weichen 4 197 von
4 800 000 Softbits ab, mit der liquid-Eigenheit 0. Die Datei `const_qam256.txt` enthält die liquid-Tabelle (mit Eigenheit)
und ist für eine bitgenaue HDL **unverändert als ROM** zu übernehmen. 16QAM/64QAM sind nicht betroffen (Marker 16 bzw. 64
passt in `unsigned char`). Die Reihenfolge der Auswahl bei gleichen Abständen folgt `d < dmin` mit `float`-`cabsf`
(`:657-662`) – auch deshalb Tabelle übernehmen statt neu berechnen.

**[V]** Softbits **idealer** Konstellationspunkte (nützlich als Testwerte): 16QAM nur 0 / 4 / 249 / 255, 64QAM nur
0 / 9 / 244 / 255, 256QAM nur 0 / 11 / 242 / 255 (die Zwischenwerte entstehen aus `dmin = (2α)²` zum nächsten Nachbarn).
**[R]** Ein Nachbau dieses Algorithmus inklusive selbst erzeugter Nachbartabelle stimmt für je 400 000 Zufallspunkte mit
`modem_demodulate_soft` überein (0 Abweichungen bei QPSK, 16QAM, 64QAM, 256QAM; `float`-Arithmetik, x86-64). Die Nachbartabellen
stehen in `const_qam16/64/256.txt` (Spalten „nachbar0..3“). Eine Festkomma-HDL wird diese `float`-Rechnung an
Rundungsgrenzen nicht in jedem Fall treffen → Toleranz ±1 LSB einplanen.

## 9. Sync-Sequenzen S0 / S1 (Erzeugung)

Beide Sequenzen hängen von der Träger-Allokation ab und werden in `ofdmframegen_create()`/`ofdmframesync_create()` berechnet
(`liquid/src/multichannel/src/ofdmframegen.c:141-146`).

**S0 (kurze Sequenz)**, `ofdmframe_init_S0()` (`liquid/src/multichannel/src/ofdmframe.common.c:41-100`):

* m-Sequenz mit `m = liquid_nextpow2(64) = 6` (`:50-55`); Tabelle: `g = 0x21`, `a = 0x20`, Länge 63 (`msequence.c:49`).
* Für **jeden** Index `i = 0…63` (auch NULL-Träger) werden 3 Bits erzeugt, benutzt wird das zuletzt erzeugte:
  `s = msequence_generate_symbol(ms,3) & 1` (`:64`).
* `S0[i] = 0` für NULL-Träger und für **ungerade** `i`; sonst `S0[i] = s ? +1 : −1` (`:66-78`). Ergebnis `M_S0 = 20` **[R]**.
* Zeitbereich: `s0 = IFFT_unnormiert(S0) / sqrt(M_S0)` (`:94-99`). Da nur gerade Bins belegt sind, ist `s0` mit 32 Samples periodisch.

**S1 (lange Sequenz)**, `ofdmframe_init_S1()` (`ofdmframe.common.c:109-167`): wie S0, aber `m = 7` (`:125`; Tabelle `g = 0x44`,
`a = 0x40`, `msequence.c:50`), **alle** Nicht-NULL-Träger belegt (`:139-145`), `M_S1 = 40` **[R]**, `s1 = IFFT(S1)/sqrt(40)` (`:161-166`).

**[R]** Frequenzbereichswerte (liquid-Index 0…63, je Zeile 16; `0` = nicht belegt). Ein LFSR-Nachbau
(`b = parity(v & g); v = ((v<<1)|b) & (2^m − 1)`, Start `v = a`) reproduziert beide Folgen exakt.

```
S0:  +1  0 -1  0 -1  0 +1  0 -1  0 +1  0 -1  0 -1  0
     -1  0 -1  0  0  0  0  0  0  0  0  0  0  0  0  0
      0  0  0  0  0  0  0  0  0  0  0  0 -1  0 -1  0
     +1  0 -1  0 +1  0 -1  0 -1  0 -1  0 -1  0 -1  0

S1:  -1 -1 -1 -1 +1 +1 -1 -1 +1 +1 -1 +1 +1 -1 -1 -1
     +1 +1 +1 -1  0  0  0  0  0  0  0  0  0  0  0  0
      0  0  0  0  0  0  0  0  0  0  0  0 +1 -1 +1 -1
     +1 -1 +1 +1 -1 +1 -1 -1 +1 -1 -1 +1 -1 +1 -1 -1
```

Zeitbereichswerte (float) stehen in `sync_S0_S1.txt`.

Aussenden (je 68 Samples, `ofdmframegen.c:237-272`):

* S0a: `y[i] = s0[(i + 64 − 2·cp_len) mod 64]`, `i = 0…67` (`:242-245`) → `s0[56…63], s0[0…59]`.
* S0b: `y[i] = s0[(i + 64 − cp_len) mod 64]` (`:257-260`) → `s0[60…63], s0[0…63]`. S0a + S0b = 136 Samples lückenlos periodisches `s0`.
* S1: `s1` mit normalem Cyclic Prefix (`:266-272`, `:384-385`): `s1[60…63], s1[0…63]`.
* Position: DL Subframe 0, Symbole 59/60/61 (`phy/phy_bs.c:530-536`); UL-RACH Subframe 0, Symbole 50/51/52 (`phy/phy_ue.c:522-529`).

Die Erkennung (Korrelation, CFO, Entzerrer) ist nicht Gegenstand dieses Dokuments.

## 10. Skalierung (Sender)

* `g_data = 1/sqrt(M_pilot + M_data) = 1/sqrt(40)` (`ofdmframegen.c:165`); angewendet auf Daten **und** Piloten (`:297`, `:300`, `:335`).
* IFFT unnormiert; **[R]**: FFT64 eines erzeugten Pilot-Trägers = 10,1193 = 64/√40.
* Daraus: ein voll belegtes Symbol (40 Träger mit mittlerer Leistung 1) hat im Zeitbereich die mittlere Leistung 1 je Sample;
  S0 und S1 ebenfalls (Normierung auf `sqrt(M_S0)` bzw. `sqrt(M_S1)`). Ein reines Pilot-Symbol (8 Träger) hat 8/40 = 0,2.
* Cyclic Prefix: `y[0…3] = x[60…63]`, `y[4…67] = x[0…63]` (`ofdmframegen.c:384-385`); wegen `taper_len = 0` keine Fensterung/Überlappung.
* **[V]** Gemessen mit `ofdmframegen`: voll belegtes QPSK-Symbol 0,9994 mittlere Leistung je Sample, reines Pilot-Symbol 0,2000,
  S0a/S0b/S1 (68 Samples) 0,973 / 0,982 / 0,976; größter beobachteter Betrag einer I- oder Q-Komponente über 20 000
  zufällige 256QAM-Symbole: 3,56. Träger mit liquid-Index 1 dreht +2π/64 je Sample, Index 63 −2π/64; ein einzelner
  DC-Träger (Index 0, Wert 1) ergibt konstant 1/√40 = 0,158114 je Sample; Werte auf NULL-Trägern werden verworfen.
* Umsetzung float → Sendewert in der Plattformschicht: `(int16_t)(8196.0 * Re)` bzw. `Im` (Faktor **8196**, nicht 8192;
  Abschneiden zur Null), Warnung bei |Re| oder |Im| ≥ 4 (`src/platform/pluto.c:219-225`). Bedeutung der 16-bit-Werte am
  AD9361 (12 bit, MSB-bündig laut Kommentar `:217-218`) und Empfangsrichtung → **OFFEN** (Plattform-Dokument).

## 11. Auffälligkeiten der Referenz, die die Verifikation betreffen

1. **Letzte Zelle wird nicht demoduliert → uninitialisierte Softbits.** Wegen `written + bps >= num_llr`
   (`phy/phy_common.c:184`) bricht `phy_demod_soft` eine Zelle zu früh ab; der Puffer stammt aus `malloc` und wird nicht
   vorbelegt (`phy/phy_ue.c:267-268`, `phy/phy_bs.c:326-327`, `:379-380`). **[R]** (Marker-Test im Dump):

   | MCS | geschrieben / `num_llr` | nicht beschriebene LLR-Indizes | nach Deinterleaving an Codebit-Position |
   |---|---|---|---|
   | 0 | 1006 / 1008 | 1006, 1007 | 86, 559 (echte Codebits) |
   | 1 | 998 / 1000 | 998, 999 | 998, 999 (echte Codebits, Tail-Bereich) |
   | 2 | 2012 / 2016 | 2012 … 2015 | 668, 677, 1654, 303 (echte Codebits) |
   | 3 | 2004 / 2008 | 2004 … 2007 | 2004 … 2007 (nur Füllbits, unschädlich) |
   | 4 | 3018 / 3024 | 3018 … 3023 | 1514, 2435, 2924, 2405, 2470, 2495 (echte Codebits) |
   | 5 | 3012 / 3016 | 3012 … 3015 | 3012 … 3015 (echte Codebits, Tail-Bereich) |
   | 6 | 4024 / 4032 | 4024 … 4031 | 3200, 2073, 3322, 99, 2524, 149, 1942, 3919 (echte Codebits) |
   | ULCTRL | 62 / 64 | 62, 63 | nur Füllbits (unschädlich, kein Interleaver) |

   Der Inhalt dieser Softbits ist in der C-Referenz **undefiniert** (Heap-Reste). Eine HDL kann das nicht nachbilden;
   sinnvoll ist, die letzte Zelle regulär zu demodulieren oder 127 einzusetzen. Vergleiche gegen die C-Referenz daher auf
   decodierten Bytes/CRC oder mit ausmaskierten Positionen (in den Golden-Vektoren als `xx` markiert).
   Nicht betroffen: DLCTRL (`num_llr = 160` > 128 erzeugte Softbits, `phy/phy_ue.c:191-194`), Sync-Info und RACH
   (eigene Schleife mit `written_samps < buf_len`, `phy/phy_ue.c:328-333`, `phy/phy_bs.c:419-424`).
2. **DL-Slot gegenüber Pilotmuster um ein Symbol versetzt** (Abschnitt 4.2): 512 statt 504 Zellen, reines Pilot-Symbol vor jedem DL-Slot.
3. **CRC mit 32-bit-Startwert** (Abschnitt 8.1).
4. **Bitfeld-Lage `h4`/`l4`** im DLCTRL (Abschnitt 7) ist compilerabhängig; geprüft für GCC x86-64 und GCC ARM (little endian).
5. **Pilot-Sequenz:** DL fortlaufend über den Frame, UL in jedem Pilot-Symbol neu gestartet (Abschnitt 4.4).
6. **Pilot-Träger tragen in Nicht-Pilot-Symbolen Daten** (Abschnitt 3.3); **DC-Träger (Bin 0) trägt Daten** (Abschnitt 3.2).
7. `phy_config_load_file()` behandelt ein nicht-leeres `pilot_symbols` falsch (Abschnitt 2).
8. UE löscht `txdata_f` nicht → alte Werte in ungenutzten Zellen (Abschnitt 8.6).
9. `phy_mod`/`phy_demod_soft` benutzen `pilot_symbols_tx` bzw. `_rx` der jeweiligen Instanz – für BS und UE sind die Tabellen
   spiegelbildlich belegt (`phy/phy_common.c:201-208`).
10. Der Kommentar „Subtract 16bit for conv encoding“ (`phy/phy_common.c:124`) ist nur eine Reserve; tatsächlich fallen 12 Tail-Codebits
    (Rate 1/2) bzw. 8 (Rate 3/4) plus Füllbits an (Tabelle 6.3).
11. **Viterbi der Referenz arbeitet mit 4-bit-Zweigmetrik und 8-bit-Modulo-Pfadmetrik** (SSE2/NEON), nicht mit der
    portablen 32-bit-Variante (Abschnitt 8.3) – nur damit ist ein bitgenauer Decoder-Vergleich bei gestörten Vektoren möglich.
12. **256QAM-Soft-Demapper:** Symbol 0 fehlt systematisch in der Nachbartabelle (Abschnitt 8.7).
13. **UE-RACH:** in den PTT-Symbolen 49 und 54 wird der Sendepuffer nicht beschrieben; Symbol 54 wiederholt auf der
    Hardware-Laufzeit den Inhalt von Symbol 52 (S1) (Abschnitt 5.3).
14. **PTT-Markierung bei Daten-Slot 1 + ULCTRL 0 bzw. ULCTRL 0 + ULCTRL 1** desselben UE (Abschnitt 5.3).

## 12. Erzeugte Referenzdateien

Verzeichnis `/home/kevin/claude-ralph/hnap/fpga/docs/data/01_phy_common/` (alle aus dem Lauf der C-Referenz erzeugt):

| Datei | Inhalt |
|---|---|
| `dump_stdout.txt` | Gesamtprotokoll (Konfiguration, MCS-Tabelle, Pilot-Tabellen, Modellprüfungen, Golden-Vektoren Steuerkanäle) |
| `subcarrier_alloc.txt` | je liquid-Index: signed Bin, fftshift-Position, Typ, Zellenindex im Pilot- und im Nicht-Pilot-Symbol |
| `pilot_symbols_subframe.txt` | Pilot-Flag je Subframe-Symbol für DL und UL |
| `pilot_msequence_m8.txt` | 255 Bits der Pilot-m-Sequenz |
| `sync_S0_S1.txt` | S0/S1 im Frequenzbereich (±1/0) und Zeitbereich (float) |
| `const_qpsk.txt`, `const_qam16.txt`, `const_qam64.txt`, `const_qam256.txt` | Konstellationen (Symbolwert, Bits, ganzzahlige Pegel, float-Werte) und Nachbartabellen des Soft-Demappers |
| `interleaver_perm_mcs0.txt` … `mcs6.txt` | Bit-Permutation des Interleavers je MCS |
| `cell_order_dl_slot0.txt`, `cell_order_ul_slot0.txt` | Zellen-Reihenfolge (Subframe-Symbol, Träger) eines Daten-Slots |
| `tv_dlslot0_mcs0.txt` … `mcs6.txt` | Golden-Vektoren Sendekette DL-Slot 0: Nutzlast inkl. CRC16, FEC-Ausgang, Interleaver-Ausgang, Modulationssymbole, Zellenwerte, ideale Softbits (`xx` = von der Referenz nicht beschrieben) |

Quelltext des Dump-Programms: `/home/kevin/claude-ralph/hnap/fpga/ref/phy_common_dump/` (`dump.c`, `build.sh`, `stub/`).
Es liest die HNAP-Quellen nur; liquid-dsp und libfec wurden in einem temporären Verzeichnis gebaut.

## 13. OFFEN

1. Reale Luftschnittstellen-Ausrichtung DL ↔ UL in Samples: `DL_UL_SHIFT_COMP_BS = 9` / `_UE = 8` sind empirische Pluto-Werte
   (`phy/phy_config.h:60-71`); für die FPGA-Kette neu zu bestimmen. Auch das „+1“ in `phy/phy_ue.c:160` ist im Code als ungeklärt markiert.
2. NEON-Viterbi (`libfec/viterbi27_neon.c`) gegenüber SSE2 (`libfec/viterbi27_sse2.c`): laut Quelltext dieselbe Arithmetik
   (rundender Mittelwert `vrhaddq_u8` ↔ `_mm_avg_epu8`, `>> 4`, `15 − metric`, vorzeichenbehafteter 8-bit-Vergleich,
   `viterbi27_neon.c:168-189` ↔ `viterbi27_sse2.c:142-158`), und das SSE2-Verhalten ist per Modell bestätigt (Abschnitt 8.3).
   Ein Lauf auf ARM-Hardware (Bytegleichheit NEON ↔ SSE2 bei gestörten Vektoren) steht aus.
3. Soft-Demapper wurde nur auf x86-64 gegen liquid verglichen; `float`-Verhalten auf ARM (Cortex-A9) nicht geprüft.
4. Skalierung der Empfangswerte in `rxdata_f` (Entzerrer, `g_data` des Empfängers `ofdmframesync.c:207`) und damit der
   Arbeitspunkt der festen Demapper-Konstanten (`gamma`) – gehört zur Analyse von `ofdmframesync` (anderes Dokument).
5. Umsetzung float ↔ 12-bit-AD9361-Samples und Filter (`AD9361_256kSPS.ftr`) – Plattformschicht, hier nicht analysiert.
6. Ob Bin 0 (DC) als Daten-Träger mit der DC-Offset-/LO-Leck-Korrektur des AD9361 im LibreSDR verträglich ist – Messung nötig.
7. Ob andere Träger-Allokationen als die Default-Allokation unterstützt werden sollen (S0/S1, `g_data`, TBS und Interleaver
   hängen davon ab) – Entwurfsentscheidung.

## Verifikationsprotokoll

Adversariale Gegenprüfung dieses Dokuments (zweiter Agent). Methode: alle zitierten Quelldateien selbst gelesen
(`src/phy/phy_common.[ch]`, `phy_config.[ch]`, `phy_bs.c`, `phy_ue.c` vollständig; aus liquid-dsp `ofdmframegen.c`,
`ofdmframe.common.c`, `msequence.c`, `crc.c`, `scramble.c`, `fec.c`, `fec_conv.c`, `fec_conv_punctured.c`,
`fec_conv_pmatrix.c`, `fec_conv_poly.c`, `interleaver.c`, `pack_bytes.c`, `modem_qpsk.c`, `modem_qam.c`, `modem_common.c`,
`modem_utilities.c` und die zitierten Stellen von `ofdmframesync.c`; aus libfec `viterbi27.c`, `viterbi27_port.c`,
`viterbi27_sse2.c`, `viterbi27_neon.c`, `cpu_mode_*.c`, `CMakeLists.txt`; dazu die zitierten Stellen in `src/mac/` und
`src/runtime/`). Zusätzlich neue, unabhängig geschriebene Prüfprogramme unter
`/home/kevin/claude-ralph/hnap/fpga/scratch/01_verify/` (das ursprüngliche `dump.c` wurde dafür **nicht** gelesen):

| Datei | Zweck |
|---|---|
| `verify.c` → `verify_out.txt` | unveränderte `phy_common.c`/`phy_config.c` + liquid/libfec aus `fpga/ref/prefix`; eigene Modelle für LFSR, CRC, Faltungscode/Punktierung, Konstellationen, Soft-Demapper (mit/ohne `unsigned char`-Eigenheit), Interleaver-Permutation, Abbruch in `phy_demod_soft`, Zellen-Reihenfolge, Skalierung; Vergleich mit allen Tabellen-Dateien aus Abschnitt 12 |
| `vit.c` → `vit_out.txt` | bitgenaues Modell des SSE2/NEON-Viterbi und der portablen Variante gegen `fec_decode_soft` |
| `tvcheck.c` | rechnet alle sieben `tv_dlslot0_mcsN.txt` nach (CRC16, FEC, Interleaver, Repack, Zellen, Softbits, Rückdecodierung) |
| `crc_eq.py` | Äquivalenzaussage zum 32-bit-CRC (Abschnitt 8.1) |
| `01_phy_common.before_review.md` | Fassung vor dieser Prüfung |

### Geprüft und bestätigt

* Alle Datei:Zeile-Belege der Abschnitte 1–11 gegen den Quelltext (Stichtag: Commits aus Abschnitt 0) – bis auf die unten
  genannten Korrekturen zutreffend.
* Abschnitt 1/2: Konstanten, Enum-Werte, Lade-Reihenfolge, Fehler im `pilot_symbols`-Zweig von `phy_config_load_file()`,
  fehlende Definition von `gen_pilot_symbols_robust*`.
* Abschnitt 3: Träger-Allokation (32/8/24), Index = natürlicher FFT-Bin (Phasendrehung +2π/64 für Index 1, −2π/64 für Index 63),
  Auswahlbedingung Mapper/Demapper.
* Abschnitt 4: DL-/UL-Pilottabellen (je 30 Pilot-Symbole, BS/UE spiegelbildlich), Versatz DL-Slot ↔ Pilotmuster (512/504 Zellen),
  m-Sequenz m=8 (255 Bits, Datei identisch), Bin-Reihenfolge 46, 51, 56, 61, 2, 7, 12, 17, die vier Tabellenzeilen aus 4.3,
  300 fortlaufende Pilot-Symbole gegen eigenes LFSR; `writesymbol_nopilot`, `write_S0a/S0b/S1` schalten die Sequenz nicht weiter;
  Reset stellt Symbol #0 wieder her; 240 DL-Pilot-Symbole je Frame (Nachzählung der `else if`-Kette).
* Abschnitt 5: beide Symboltabellen (Zeile für Zeile gegen `gen_pilot_symbols()`, `phy_map_*`, `phy_*_proc_*`, Callback-Schalter),
  Auslösepunkte, `DL_UL_SHIFT`-Rechnung, MAC-Kollisionsregeln.
* Abschnitt 6: komplette MCS-Tabelle (TBS, `enc_bytes`, Codebits, Füllbits, Mod.-Symbole, Interleaver-Dimensionen), Steuerkanalgrößen.
* Abschnitt 7: Ketten je Kanal, Bitfeld-Lage `h4`/`l4` (x86-64 per Lauf `0x5A`; `arm-linux-gnueabihf-gcc` aus Vitis 2022.2 faltet dieselbe Funktion zu `mov r0, #90` = `0x5A`, `scratch/01_verify/bf.c`), beide Golden-Vektoren
  (DLCTRL, Sync-Info) Byte für Byte reproduziert.
* Abschnitt 8.1: 32-bit-CRC-Modell gegen liquid (20 000 Blöcke, Länge 1…290), alle Prüfwerte, Äquivalenzaussage (gilt ab 4 Byte,
  für 1…3 Byte nicht – bestätigt). 8.2: Scrambler. 8.3: Polynome 133/171, A vor B, Punktierung A0 B0 A1 B2 mit durchlaufendem
  Zähler, Prüfwerte; Füllbits werden vom Decoder nicht gelesen (Test mit Zufallswerten an den Füllbit-Positionen).
  8.4: Interleaver-Permutation aller 7 MCS per Einzelbit-Impulsen neu bestimmt = Dateien; Soft-Deinterleaver = Umkehrung;
  letztes Byte bei ungeradem `n` fix. 8.5: Konstellationen (Regel gegen `modem_modulate`, mittlere Leistung 1,000000), Repack.
  8.6: Zellen-Reihenfolge DL/UL = Dateien, Zellen je Symbol. 8.7: QPSK- und QAM-Soft-Demapper-Modelle (0 Abweichungen in
  1,2 Mio. bzw. 2,4/3,6/4,8 Mio. Softbits), Nachbartabellen = Dateien.
* Abschnitt 9: S0/S1 im Frequenzbereich (eigenes LFSR, 3 Bits je Index), `M_S0 = 20`, `M_S1 = 40`, Zeitbereichs-Datei,
  Sample-Zuordnung S0a/S0b/S1, 32er-Periodizität von `s0`.
* Abschnitt 10: `g_data`, unnormierte IFFT, Leistungen. Abschnitt 11 Punkt 1: nicht beschriebene LLR-Indizes und ihre Positionen
  nach dem Deinterleaving für alle MCS (DL und UL), ULCTRL, DLCTRL – identisch zur Tabelle.
* Abschnitt 12: `tv_dlslot0_mcs0…6.txt` vollständig nachgerechnet (0 Abweichungen; Rückdecodierung mit 127 an den `xx`-Stellen fehlerfrei).

### Korrigiert bzw. ergänzt

1. **Viterbi (8.3, Abschnitt 0, 11, 13):** beschrieben war die portable libfec-Variante; tatsächlich laufen SSE2 (x86-Referenz) bzw.
   NEON (ARM) mit 4-bit-Zweigmetrik und 8-bit-Modulo-Pfadmetrik. Algorithmus eingetragen und per Modell bitgenau bestätigt;
   die portable Variante weicht bei gestörten Blöcken ab.
2. **RA-Symbole 49/54 (5.3, 5.5, 11):** nicht „Nullsymbol“, sondern unbeschriebener Sendepuffer; Symbol 54 wiederholt in
   `client.c` das S1-Symbol.
3. **256QAM-Nachbartabelle (8.7, 11):** `unsigned char`-Marker 256 → 0, Symbol 0 nie Nachbar; 8 Tabelleneinträge betroffen.
4. **QPSK-Sättigungsschwelle (8.7):** +0,6789 / −0,6897 statt „±0,684“.
5. Ergänzt: Softbits idealer QAM-Punkte; unbenutzte Träger im letzten DL-Slot-Symbol und im DLCTRL-Symbol 1; PTT-Markierung um
   ULCTRL; openofdm-`convenc`-Zuordnung; Plattform-Skalierung `8196.0`; gemessene Leistungen/Spitzenwert; Lizenz-Abschnitt 0.1;
   Kennzeichnung **[V]**; Beleg `mac/mac_ue.c:266-268`.

### Weiter offen

* Alle Punkte aus Abschnitt 13 (Punkt 2 präzisiert: NEON ↔ SSE2 nur am Quelltext verglichen, kein ARM-Lauf).
* RA-Symbol 54 und die PTT-Markierung um ULCTRL sind nur am Quelltext belegt, nicht durch einen Lauf von `client`/`test_mac`.
* Ob der BS-Scheduler Daten-Slot 1 + ULCTRL 0 bzw. beide ULCTRL-Slots demselben UE zuteilt.
* `float`-Verhalten des Soft-Demappers auf ARM (Cortex-A9) – nur x86-64 gemessen.
* Zuordnung/Sendereihenfolge und Punktierung in openofdm_tx (nur `convenc.v` gelesen).
* Lizenzrechtliche Einordnung übernommener Tabellen.

