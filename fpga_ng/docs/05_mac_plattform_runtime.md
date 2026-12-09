# 05 – MAC, Plattformschicht und Runtime von HNAP4PlutoSDR (Analyse für den PS/PL-Schnitt)

Stand der Quelle: `HNAP4PlutoSDR` Commit `8c70b68`, Submodule `liquid-dsp` `a255462`, `libfec` `b870f83`.
Alle Pfade ohne Präfix sind relativ zu `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`.
Belege in der Form `Datei:Zeile`. Was nicht im Code belegt ist, steht als **OFFEN** im Text und gesammelt in Abschnitt 9.

Gelesen wurden vollständig: `src/mac/*`, `src/platform/*`, `src/runtime/*`, `src/util/*`, `src/phy/*` (wegen der Schnittstelle), `startup_scripts/*`, `config-firmware.sh`, `config.txt`, `AD9361_256kSPS.ftr`, `CMakeLists.txt`, `README.md`, `CHANGELOG.md`; dazu gezielt aus `liquid-dsp` die Teile CRC, Scrambler, Kanalmodell und Zufallsgenerator, aus dem ADI-HDL-Baum das Pluto-Blockdesign und aus dem ADI-Kernel die Parser für die Filterdatei.

---

## 0. Kurzfassung

- HNAP ist ein reines Software-SDR. Die einzige Hardware-Naht ist `struct platform_s` mit `platform_rx`, `platform_tx_prep`, `platform_tx_push`, `ptt_set_tx/rx` (`src/platform/platform.h:53-61`). Darüber laufen `float complex`-Samples bei 256 kHz in Puffern von 2 OFDM-Symbolen = 136 Samples (`src/runtime/basestation.c:42,294`, `src/runtime/client.c:43,422`).
- Die PHY↔MAC-Schnittstelle ist ein **Transportblock-Interface**: die MAC übergibt pro Slot einen fertigen `LogicalChannel` (Bytes inklusive CRC) und pro Subframe die Slot-Zuweisungen; die PHY liefert pro empfangenem Slot einen dekodierten `LogicalChannel` zurück. Genau dort liegt die natürliche PS/PL-Naht.
- Die Echtzeitanforderung an die Software ist nach dem Schnitt gering: die BS-MAC hat heute 16 OFDM-Symbole = 4,25 ms Vorlauf pro Subframe (`src/runtime/basestation.c:198`), der UE-Scheduler hat nach dem DLCTRL etwa 6 ms (Hardware) bzw. 8 ms (Simulation). Alles, was heute Sample-genau in Software ausgerichtet wird (TX-Verschiebung um `rx_offset`, Timing Advance, PTT-Verzögerung, Kompensation der Kernel-Puffer mit `DL_UL_SHIFT_COMP_*`), wird in der PL zu deterministischen Zählern.
- 256 kHz entstehen in zwei Stufen: AD9361 auf 2,048 MS/s (Filterdatei, FIR ÷4 bzw. ×4) und danach ein ×8/÷8-FIR **im Pluto-FPGA**, den der Treiber über `sampling_frequency` am Streaming-Device einschaltet (`src/platform/pluto.c:193,363-364`). Das openwifi-LibreSDR-Blockdesign hat diese Stufe nicht; sie muss für HNAP in der PL neu gebaut werden.
- Für die bitgenaue Verifikation ist `test_mac` der richtige Ausgangspunkt: BS und UE laufen in einer Schleife, Symbol für Symbol, ohne Threads, mit `DL_UL_SHIFT_COMP_* = 0`. Der Lauf ist reproduzierbar, weil `test_mac` kein `srand()` aufruft. Mehrere Eigenheiten müssen beim Abgreifen der Vektoren beachtet werden (Abschnitt 6).

---

## 1. Zahlenbasis (aus dem Code abgeleitet)

| Größe | Wert | Beleg |
|---|---|---|
| Samplerate | 256 000 Hz | `src/phy/phy_config.h:38`, `config.txt:6` |
| FFT / CP | 64 / 4 → 68 Samples je Symbol = 265,625 µs | `src/phy/phy_config.h:36-37` |
| Subframe | 64 Symbole = 4352 Samples = 17 ms | `src/phy/phy_config.h:45` |
| Frame | 8 Subframes = 34 816 Samples = 136 ms | `src/phy/phy_config.h:48` |
| Slots je Subframe | 4 Datenslots à 14 Symbole, 1 Symbol Guard | `src/phy/phy_config.h:41-43` |
| UL-Control-Slots | 2 je Subframe, je 1 Symbol | `src/phy/phy_config.h:44`, `src/phy/phy_ue.c:628` |
| DLCTRL | 2 Symbole am Subframe-Anfang | `src/phy/phy_config.h:46` |
| Sync | 4 Symbole (S0a, S0b, S1, Sync-Info) nur in Subframe 0 | `src/phy/phy_config.h:47`, `src/phy/phy_bs.c:530-538` |
| UL gegen DL verschoben | 34 Symbole | `src/phy/phy_config.h:49` |
| Unterträger | 32 Daten + 8 Pilot, Rest null | `src/phy/phy_config.c:107-123` |
| Nutzer | `MAX_USER 16`, ID 0 = unbenutzt, ID 1 = Broadcast → 14 Clients | `src/mac/mac_config.h:36,54,56`, `README.md:10` |
| IIO-Puffer | 2 Symbole = 136 Samples = 531,25 µs | `src/runtime/basestation.c:42,294` |

### 1.1 Subframe-Raster

**Downlink** (Index = `tx_symbol` der BS):

| Symbol | Inhalt | Beleg |
|---|---|---|
| 0–1 | DLCTRL, beide Symbole mit Piloten | `src/phy/phy_common.c:215`, `src/phy/phy_bs.c:257` |
| 2 | leer | – |
| 3, 18, 33, 48 | Pilotsymbol vor dem jeweiligen Slot, ohne Daten | `src/phy/phy_common.c:218-221` |
| 4–17, 19–32, 34–47, 49–62 | DL-Datenslot 0…3 | `src/phy/phy_bs.c:212-213`, `src/phy/phy_ue.c:272-273` |
| 59, 60, 61, 62 (nur Subframe 0) | S0a, S0b, S1, Sync-Info | `src/phy/phy_bs.c:530-538` |
| 63 | leer | – |

Das Pilotmuster eines Slots wird ab Symbol `DLCTRL_LEN+SLOT_GUARD_INTERVAL+15·k = 3+15k` aufgelegt (`src/phy/phy_common.c:219`), die Daten aber ab `DLCTRL_LEN+2+15·k = 4+15k` (`src/phy/phy_bs.c:212`). Das Slot-Muster selbst ist `pilot_symbols[i] = 1` für i = 0, 2, …, 12, also 7 Pilot-Symbole je 14 (`src/phy/phy_config.c:124-127`; `config.txt:28` lässt die Liste leer, es gilt der Default). Im DL sind dadurch in einem gemappten Slot 6 Symbole Pilot-Symbole (für Slot 0 die absoluten Symbole 5, 7, …, 15) und 8 ohne Piloten (4, 6, …, 16 und 17); die Kapazität wäre 6·32 + 8·40 = 512 Symbole, `get_tbs_size` rechnet aber mit 7·40 + 7·32 = 504 (`src/phy/phy_common.c:122`), und `phy_mod` bricht bei `buf_len` ab (`src/phy/phy_common.c:160-162`). Im Uplink liegen Muster und Daten deckungsgleich. Das ist eine PHY-Eigenheit, sie gehört aber in die Symbol-Tabellen, die über die Naht konfiguriert oder fest verdrahtet werden.

Weil `phy_bs_write_symbol` jedes als `PILOT` markierte Symbol mit `ofdmframegen_writesymbol` erzeugt (`src/phy/phy_bs.c:539-540`) und den Frequenzpuffer danach nullt (`src/phy/phy_bs.c:547`), sendet die BS auch in unbelegten Slots auf den Pilot-Symbolen reine Pilot-Symbole und sonst Nullen. Die BS sendet durchgehend, ohne PTT.

**Uplink** (Index = `tx_symbol` des UE bzw. `rx_symbol` der BS):

| Symbol | Inhalt | Beleg |
|---|---|---|
| 0–13 | UL-Slot 0 | `src/phy/phy_ue.c:679-680` |
| 15–28 | UL-Slot 1 | `src/phy/phy_ue.c:679-680` |
| 30 | ULCTRL-Slot 0 | `src/phy/phy_ue.c:628` |
| 32 | ULCTRL-Slot 1 | `src/phy/phy_ue.c:628` |
| 34–47 | UL-Slot 2 | `src/phy/phy_ue.c:682-685` |
| 49–62 | UL-Slot 3; in Subframe 0 Random-Access-Slot. Die BS öffnet ihr RA-Fenster schon bei `rx_symbol` 48 (`SUBFRAME_LEN-SLOT_LEN-2`) und hält es bis Symbol 63 offen | `src/phy/phy_ue.c:519-533`, `src/phy/phy_bs.c:567,576` |

Random Access im UE: PTT ein bei Symbol 49, S0a 50, S0b 51, S1 52, Association Request 53, PTT aus 54 (`src/phy/phy_ue.c:519-533`). **Achtung:** bei Symbol 49 und 54 schreibt `phy_ue_write_symbol` den Zeitpuffer nicht (kein `memset`, `src/phy/phy_ue.c:519-521,532-533`); gesendet wird der alte Pufferinhalt. In `test_mac` (ein Symbol je Puffer, `src/runtime/test_mac.c:79,169-172`) ist das bei Symbol 49 das Nullsymbol 48 und bei Symbol 54 **eine Wiederholung des Association Request**; in `client.c` (zwei Symbole je Puffer, `src/runtime/client.c:188-189`) steht an der Pufferposition das Symbol von zwei Symbolen zuvor (bei ungeradem Startwert `tx_symbol = 37` also S1 bei Symbol 54). Details in `03_phy_ue.md`, Abschnitt 10.4. Die BS wertet das nicht mehr aus, weil sie nach dem ersten Datensymbol `fs_rach = NULL` setzt (`src/phy/phy_bs.c:445,587`).

### 1.2 Halbduplex-Kollisionen

Mit `DL_UL_SHIFT = 34` liegt UL-Symbol *u* zeitgleich mit DL-Symbol *u*+34. Daraus folgt:

| UL | zeitgleich im DL |
|---|---|
| UL-Slot 0 (0–13) von Subframe N | DL-Slot 2 (34–47) von Subframe N |
| UL-Slot 1 (15–28) von N | DL-Slot 3 (49–62) von N |
| ULCTRL 0/1 (30, 32) von N | DL-Symbole 0 und 2 von N+1, also das DLCTRL |
| UL-Slot 2 (34–47) von N | DL-Slot 0 von N+1 |
| UL-Slot 3 (49–62) von N | DL-Slot 1 von N+1 |

Genau diese Tabelle prüft `dl_ul_overlap_check` (`src/mac/mac_bs.c:476-500`): DL-Slot < 2 gegen UL-Slot+2 des Vorgänger-Subframes, UL-Slot < 2 gegen DL-Slot+2 desselben Subframes (auch gegen Broadcast), UL-Slot 1 in Subframe 0 gegen den Sync-Bereich, und ein Nutzer mit ULCTRL im Vorgänger-Subframe bekommt gar keinen Slot, weil er das DLCTRL nicht hören kann.

### 1.3 Transportblockgrößen

`get_tbs_size` = `(504·bps − 16) · Rate`, als `int` abgeschnitten (`src/phy/phy_common.c:120-125`); die MAC legt den Kanal mit `tbs/8` Bytes an (`src/mac/mac_bs.c:371-372`).

| MCS | Modem | FEC | TBS Bit | Kanal Bytes (inkl. CRC16) | kodiert Bytes |
|---|---|---|---|---|---|
| 0 | QPSK | V27 (1/2) | 496 | 62 | 126 |
| 1 | QPSK | V27P34 (3/4) | 744 | 93 | 125 |
| 2 | QAM16 | V27 | 1000 | 125 | 252 |
| 3 | QAM16 | V27P34 | 1500 | 187 | 251 |
| 4 | QAM64 | V27 | 1504 | 188 | 378 |
| 5 | QAM64 | V27P34 | 2256 | 282 | 377 |
| 6 | QAM256 | V27 | 2008 | 251 | 504 |

Modem- und FEC-Zuordnung: `src/phy/phy_common.c:47-71`. Kodierte Längen nach `liquid-dsp/src/fec/src/fec.c:225,230,324-331` (V27: `2·n + 2`; V27P34: `(8n+6) + ⌊(8n+6+2)/3⌋` Bit, aufgerundet auf Bytes). TBS und kodierte Längen sind mit `fec_get_enc_msg_length`/`fec_get_rate`/`modem_get_bps` der gebauten Bibliothek nachgerechnet (`fpga/scratch/05_check/check.c`) und stimmen mit der Tabelle überein. Belegte Modulationssymbole je Slot (`ceil(8·enc/bps)`, `src/phy/phy_bs.c:207`): 504, 500, 504, 502, 504, 503, 504 für MCS 0…6 bei 504 Plätzen; bei MCS 1, 3, 5 bleiben die letzten 4, 2 bzw. 1 Plätze unbeschrieben. ULCTRL, Sync-Info und Association Request: `(32·2 − 16)/2 = 24` Bit = 3 Bytes inklusive CRC8 (`src/phy/phy_common.c:128-134`), kodiert 8 Bytes. DLCTRL: 5 Bytes + CRC8 = 6 Bytes (`src/phy/phy_bs.c:237-248`), kodiert 14 Bytes = 56 QPSK-Symbole bei 64 Plätzen.

---

## 2. PHY↔MAC-Schnittstelle

### 2.1 Datenobjekt `LogicalChannel`

```c
typedef struct { uint payload_len; uint writepos; uint crc_type; uint8_t* data; } LogicalChannel_s;
```
(`src/mac/mac_channels.h:33-38`). `payload_len` ist die Gesamtlänge **inklusive** CRC; `crc_type` ist 1 oder 2 Bytes (`src/mac/mac_channels.c:30-34,52`). Der nutzbare Platz ist `payload_len − writepos − crc_type` (`src/mac/mac_channels.c:101-104`).

Aufbau eines gesendeten Kanals:

```
[ Nachricht 1 ][ Nachricht 2 ] … [ 0x00 ][ Zufallsbytes … ][ CRC ]
```

- Nach jeder Nachricht wird das Folgebyte auf 0 gesetzt, sofern noch Platz ist; das ist die Ende-Marke für den Parser (`src/mac/mac_channels.c:76-80`).
- `lchan_calc_crc` füllt ab `writepos+1` bis zum Ende mit `rand()` und überschreibt dann die letzten 1 oder 2 Bytes mit dem CRC (`src/mac/mac_channels.c:112-123`). Die Füllbytes sind also nicht deterministisch aus dem Inhalt ableitbar. Die Schleife läuft bis `payload_len`, zieht also auch für die CRC-Positionen Zufallszahlen: je Kanal `max(0, payload_len − writepos − 1)` Aufrufe von `rand()`. Bei den 3-Byte-Kanälen mit `writepos = 2` (Sync-Info, Association Request) wird kein `rand()` gezogen.
- Scrambling gibt es nur für DLCTRL und Sync-Info (`src/phy/phy_bs.c:141,243`). Datenslots, ULCTRL und Association Request werden unverwürfelt kodiert (`src/phy/phy_bs.c:196-203`, `src/phy/phy_ue.c:617-620,664-671,472-475`).
- CRC16 wird Big-Endian abgelegt, oberes Byte zuerst (`src/mac/mac_channels.c:118-119`).
- Der CRC geht über `payload_len − crc_type` Bytes (`src/mac/mac_channels.c:117,121`).

**CRC-Definition (Achtung, weicht vom Standard ab).** `crc8_generate_key`/`crc16_generate_key` arbeiten LSB-zuerst mit reflektiertem Polynom (0x07 → 0xE0, 0x8005 → 0xA001), Startwert `~0` und invertiertem Ergebnis (`liquid-dsp/src/fec/src/crc.c:251-265,279-293`, `liquid-dsp/include/liquid.internal.h:83-84`). Der Zustand ist aber ein 32-Bit-`unsigned int` und wird mit `~0` initialisiert; beim Rechtsschieben laufen die oberen Einsen in das CRC-Register nach. Das Ergebnis ist deshalb **nicht** das Standard-CRC-8 bzw. CRC-16/USB. Eine Python-Nachbildung der Schleife liefert für `"123456789"` CRC8 = 0x23 und CRC16 = 0xB4D3 und stimmt für 2000 Zufallsnachrichten mit folgendem Modell überein: Standard-CRC mit w-Bit-Register, zusätzlich nach Byte 0, 1, 2 (CRC8) bzw. nach Byte 0, 1 (CRC16) die obersten 8 Bit des Registers mit 0xFF XOR-verknüpft. Gegen die gebaute Bibliothek geprüft (`fpga/scratch/05_check/check.c`, gelinkt gegen `fpga/ref/prefix`): `crc_generate_key` liefert für `"123456789"` ebenfalls 0x23 bzw. 0xB4D3 (Standard wäre 0x2F bzw. 0xB4C8), und das Modell stimmt für 200 000 Zufallsnachrichten der Länge 0…299 in beiden CRC-Breiten ohne Abweichung. Zu beachten: beim CRC8 über nur 2 Bytes (Sync-Info, Association Request, ULCTRL mit 2 Nutzbytes) wirken nur zwei der drei Zusatz-XOR. Am einfachsten baut man in HDL ein 32-Bit-Register nach, Startwert 0xFFFFFFFF, Polynom in den unteren Bits, Ausgabe = invertierte untere 8 bzw. 16 Bit.

### 2.2 Basisstation: MAC → PHY

Alle Aufrufe kommen aus `mac_bs_run_scheduler` (`src/mac/mac_bs.c:502-648`), einmal pro Subframe, für das Ziel-Subframe `next_sfn`.

| Funktion | Daten | Beleg |
|---|---|---|
| `phy_map_dlslot(phy, chan, subframe%2, slot_nr, userid, mcs)` | `chan->data` mit `tbs/8` Bytes inkl. CRC16; FEC → Interleaver → Repack → Mapping nach `txdata_f[subframe%2][sym][sc]`. `userid` wird im Rumpf nicht benutzt. | `src/phy/phy_bs.c:172-228`, Aufruf `src/mac/mac_bs.c:382,556` |
| `phy_assign_dlctrl_dd(phy, uint8[4])` | DL-Slot-Zuweisungen, userid je Slot | `src/phy/phy_bs.c:264-270`, Aufruf `src/mac/mac_bs.c:628` |
| `phy_assign_dlctrl_ud(phy, sf%2, uint8[4])` | UL-Slot-Zuweisungen; merkt sie zusätzlich für den eigenen Empfang (`ulslot_assignments`, `ul_symbol_alloc`) | `src/phy/phy_bs.c:273-288`, Aufruf `src/mac/mac_bs.c:629` |
| `phy_assign_dlctrl_uc(phy, sf%2, uint8[2])` | ULCTRL-Zuweisungen, ebenfalls für den Empfang gemerkt | `src/phy/phy_bs.c:291-304`, Aufruf `src/mac/mac_bs.c:630` |
| `phy_map_dlctrl(phy, sf%2)` | CRC8 über 5 Bytes, Scrambling über 6 Bytes, FEC MCS0, Mapping auf Symbole 0–1 | `src/phy/phy_bs.c:230-261`, Aufruf `src/mac/mac_bs.c:632` |
| `get_tbs_size(common, mcs)` | Kanalgröße | `src/phy/phy_common.c:120-125` |
| Lesezugriff `phy->common->tx_symbol`, `tx_subframe` | Bestimmung von `next_sfn` | `src/mac/mac_bs.c:517-523,530` |
| `phy->rxgain`, `phy->txgain` | von der Runtime gesetzt, gehen in den Sync-Info-Slot | `src/runtime/basestation.c:319-320`, `src/phy/phy_bs.c:135-136` |

**Doppelpufferung nach Parität.** `txdata_f` hat zwei Subframe-Puffer (gerade/ungerade, `src/phy/phy_common.h:65-69`), ebenso `ulslot_assignments`, `ulctrl_assignments`, `ul_symbol_alloc` (`src/phy/phy_bs.h:35-45`). Die MAC schreibt immer in den Puffer `next_sfn%2`, während die PHY den anderen abarbeitet. `dlctrl_buf` ist dagegen einfach vorhanden (`src/phy/phy_bs.h:47`) und wird in `phy_map_dlctrl` in-place verwürfelt (`src/phy/phy_bs.c:243`); das ist nur deshalb unschädlich, weil der Scheduler vor jedem Aufruf alle 5 Bytes neu setzt.

**DLCTRL-Inhalt** (5 Bytes + CRC8, `src/phy/phy_bs.c:237-240`):

| Byte | Inhalt |
|---|---|
| 0 | DL-Slot 0 (Bits 3:0) / DL-Slot 1 (Bits 7:4) |
| 1 | DL-Slot 2 (Bits 3:0) / DL-Slot 3 (Bits 7:4) |
| 2 | UL-Slot 0 (Bits 3:0) / UL-Slot 1 (Bits 7:4) |
| 3 | UL-Slot 2 (Bits 3:0) / UL-Slot 3 (Bits 7:4) |
| 4 | ULCTRL-Slot 0 (Bits 3:0) / ULCTRL-Slot 1 (Bits 7:4) |
| 5 | CRC8 über Byte 0–4 |

Jedes Byte ist ein `dlctrl_alloc_t` mit den Bitfeldern `h4:4` und danach `l4:4` (`src/phy/phy_common.h:42-48`); das jeweils erste Slot-Paar-Element geht nach `h4`, das zweite nach `l4` (`src/phy/phy_bs.c:267-268`). Bei GCC auf Little-Endian belegt das zuerst deklarierte Bitfeld die niederwertigen Bits, das Byte ist also `slot[i] | slot[i+1] << 4` – entgegen dem, was die Namen `h4`/`l4` nahelegen. Auf x86-64/GCC per Experiment bestätigt (`h4 = 2, l4 = 1` ergibt 0x12, `fpga/scratch/05_check/check.c`); das ist die Plattform, auf der die Referenzvektoren entstehen. Für das ARM-Ziel (GCC, little-endian) gilt nach ABI dieselbe Zuordnung, am Gerät gemessen ist das nicht: **OFFEN** nur noch für den Mischbetrieb mit einem Original-Pluto. Beispiel: DL-Slots `[2, 1, 0, 0]` ergeben Byte 0 = 0x12, Byte 1 = 0x00. Der Client vergleicht die Nibbles mit `phy->userid` (−1, solange nicht assoziiert) und bei DL-Slots zusätzlich mit `USER_BROADCAST` (`src/phy/phy_ue.c:215-234`). Der Scrambler ist ein statisches XOR mit `B4 6A 8B C5`, zyklisch über den Byteindex (`liquid-dsp/src/random/src/scramble.c:32-52`, `liquid-dsp/include/liquid.internal.h:1830-1833`; per Lauf bestätigt: `scramble_data` auf 9 Nullbytes ergibt `B4 6A 8B C5 B4 6A 8B C5 B4`). Für das DLCTRL (6 Bytes) ist die Maske also `B4 6A 8B C5 B4 6A`, für Sync-Info (3 Bytes) `B4 6A 8B`. Kodiert wird das DLCTRL mit `mcs_fec[0]`, dekodiert im Client mit `fec_ctrl` (`src/phy/phy_bs.c:248`, `src/phy/phy_ue.c:198`).

**Sync-Info-Slot** (PHY-intern, kein MAC-Objekt): 3 Bytes `[rxgain, txgain, CRC8]`, verwürfelt, FEC MCS0, ohne Interleaver, auf die 32 Daten-Unterträger von Symbol 62 in Subframe 0 (`src/phy/phy_bs.c:123-164`).

### 2.3 Basisstation: PHY → MAC

| Funktion | Wann, aus welchem Thread | Beleg |
|---|---|---|
| `mac_bs_rx_channel(mac, chan, userid)` für Datenslots | nach dem letzten Symbol eines UL-Slots (`rx_symbol` 13, 28, 47, 62), im RX-Slot-Thread | `src/phy/phy_bs.c:459-506,358` |
| `mac_bs_rx_channel(mac, chan, userid)` für ULCTRL | bei `rx_symbol` 30 und 32, direkt im RX-Thread | `src/phy/phy_bs.c:479-486,395` |
| `mac_bs_add_new_ue(mac, rachuserid, rach_try_cnt, fs, timing_diff)` | nach erfolgreichem CRC des Association Request, im RX-Thread | `src/phy/phy_bs.c:433-438` |
| `mac_bs_get_receiver(mac, userid)` | für jedes empfangene Symbol; liefert das `ofdmframesync`-Objekt des Nutzers | `src/phy/phy_bs.c:596-597`, `src/mac/mac_bs.c:184-191` |
| direkter Lesezugriff `phy->mac->UE[userid]->ul_mcs` | beim Dekodieren eines UL-Slots | `src/phy/phy_bs.c:317-323` |

Wesentliche Folgen für die PL:

- **Die PHY-Empfängerzustände liegen in der MAC-Nutzerstruktur.** Jeder Nutzer hat ein eigenes `ofdmframesync` (`src/mac/mac_bs.h:36`), das beim Random Access entsteht (`src/phy/phy_bs.c:572`) und an die MAC übergeben wird (`src/phy/phy_bs.c:437-438`). Zu Slotbeginn wird es nur weich zurückgesetzt (`src/phy/phy_bs.c:601-604`): `ofdmframesync_reset_soft` setzt ausschließlich die Pilot-PN-Folge zurück (`msequence_reset(ms_pilot)`) und löscht `first_pilots_received` (`liquid-dsp/src/multichannel/src/ofdmframesync.c:393-397`). Alles andere bleibt erhalten: Zustand `RXSYMBOLS`, NCO (CFO und Phase), Symbol-Timer, Entzerrer-Gains `G[]` und die Pilot-Regelgrößen – im Unterschied zum vollen `ofdmframesync_reset` (`ofdmframesync.c:347-379`). Die PL braucht also einen Kontext je Nutzer mit genau diesen Größen (Umfang siehe `04_liquid_dsp_algorithmen.md`).
- **Empfangen wird nur, was zugewiesen ist.** Ohne Nutzer in `ul_symbol_alloc` gibt es kein `fs`, also keinen Callback (`src/phy/phy_bs.c:596-598`).
- **Die UL-MCS wird zum Dekodierzeitpunkt gelesen**, nicht zum Zuweisungszeitpunkt (`src/phy/phy_bs.c:323`).
- `timing_diff` ist die Verspätung des RACH-Bursts in Samples: `offset + 68·(rx_symbol − 53)` (`src/phy/phy_bs.c:581`); negative Werte werden verworfen (`src/phy/phy_bs.c:407-412`).
- `mac_bs_update_timingadvance` ist definiert (`src/mac/mac_bs.c:216-225`), wird aber nirgends aufgerufen. Timing Advance wird also nur einmal bei der Assoziation gesetzt.

### 2.4 Client: MAC → PHY

Aufrufe aus `mac_ue_run_scheduler` (`src/mac/mac_ue.c:181-280`):

| Funktion | Daten | Beleg |
|---|---|---|
| `phy_ue_reset_symbol_allocation(phy, next_sfn%2)` | löscht `ul_symbol_alloc` des Ziel-Subframes | `src/mac/mac_ue.c:209`, `src/phy/phy_ue.c:502-505` |
| `phy_map_ulslot(phy, chan, next_sfn, slot, ul_mcs)` | Kanal mit `tbs/8` Bytes inkl. CRC16; setzt `ul_symbol_alloc` auf `DATA` und trägt `PTT_UP`/`PTT_DOWN` in die Nachbarsymbole ein | `src/mac/mac_ue.c:242`, `src/phy/phy_ue.c:647-718` |
| `phy_map_ulctrl(phy, chan, next_sfn, slot)` | Kanal mit 3 Bytes inkl. CRC8, kein Interleaver, kein Scrambling | `src/mac/mac_ue.c:272`, `src/phy/phy_ue.c:601-644` |
| `phy_ue_set_mcs_dl(phy, mcs)` | DL-MCS für Unicast-Empfang | `src/mac/mac_ue.c:86,107`, `src/phy/phy_ue.c:130-137` |
| direkte Schreibzugriffe `phy->userid`, `phy->rach_try_cnt` | bei Assoziation und Session-Ende | `src/mac/mac_ue.c:81,90,134` |
| Lesezugriffe `phy->rachuserid`, `phy->common->tx_subframe` | | `src/mac/mac_ue.c:69,186` |

### 2.5 Client: PHY → MAC

| Funktion | Wann | Beleg |
|---|---|---|
| `mac_ue_set_assignments(mac, dl[4], ul[4], ulctrl[2])` | nach DLCTRL-Dekodierung (`rx_symbol == 2`), Werte sind `NOT_ASSIGNED/UE_ASSIGNED/BRCST_ASSIGNED`, nicht die userids | `src/phy/phy_ue.c:212-239`, `src/mac/mac_ue.c:170-175` |
| `phy->mac_rx_cb(mac, chan, is_broadcast)` = `mac_ue_rx_channel` | nach jedem zugewiesenen DL-Slot (`rx_symbol` 18, 33, 48, 63), im RX-Slot-Thread | `src/phy/phy_ue.c:363-412,301` |
| `mac_ue_is_associated(mac)` | bei jedem TX-Symbol | `src/phy/phy_ue.c:517` |
| Lesezugriff `phy->mac->timing_advance` | im TX-Thread der Runtime | `src/runtime/client.c:208` |

Schlägt der DLCTRL-CRC fehl, werden alle Zuweisungen genullt (`src/phy/phy_ue.c:203-210`). Broadcast-Slots werden immer mit MCS 0 dekodiert, Unicast mit `phy->mcs_dl` (`src/phy/phy_ue.c:264`). Es gibt **keine In-Band-Signalisierung der MCS**: beide Seiten müssen denselben Zustand haben, und der wird über MAC-Nachrichten umgeschaltet (Abschnitt 3.4).

### 2.6 Scheduling-Vorlauf

**Basisstation.** Der TX-Thread weckt den MAC-Thread, nachdem Puffer-Iteration 23 erzeugt wurde, also wenn `tx_symbol == 48` ist (`src/runtime/basestation.c:189-200`). Weil `tx_symbol != 0`, plant der Scheduler `next_sfn = tx_subframe + 1` (`src/mac/mac_bs.c:517-523`). Bis der TX-Thread Symbol 0 des Ziel-Subframes erzeugt, vergehen 16 Symbole = 8 Puffer = **4,25 ms**. Die Laufzeitüberwachung warnt ab 3500 µs (`src/runtime/basestation.c:237`). Zwischen MAC-Thread (schreibt `txdata_f`) und TX-Thread (liest und nullt `txdata_f`) gibt es keine Sperre; der Mutex des Schedulers schützt nur die Condition (`src/runtime/basestation.c:221-239`). Kommt der Scheduler zu spät, fehlt das DLCTRL oder ein Teil der Slots im Sendesignal. Ist der MAC-Thread beim `pthread_cond_signal` noch nicht wieder im `pthread_cond_wait`, geht das Signal verloren und ein Subframe bleibt ungeplant.

In `test_mac` läuft der Scheduler dagegen bei `tx_symbol == 0` (`src/runtime/test_mac.c:131-132`) und plant damit das **laufende** Subframe (`src/mac/mac_bs.c:517-520`), unmittelbar bevor Symbol 0 geschrieben wird. Die ULCTRL-Zuweisung `id = tx_subframe·2` (`src/mac/mac_bs.c:530-532`) bezieht sich in beiden Fällen auf das aktuelle `tx_subframe`: auf der Hardware bekommt Nutzer *u* seinen ULCTRL-Slot in Subframe ⌊u/2⌋+1, in der Simulation in Subframe ⌊u/2⌋. Vektoren aus `test_mac` und Mitschnitte vom echten Gerät unterscheiden sich an dieser Stelle.

**Client.** Der RX-Thread weckt den Scheduler, wenn nach einem Puffer `rx_symbol` 2 oder 3 ist (`src/runtime/client.c:136-141`). Der Scheduler plant `next_sfn = (tx_subframe+1) % 2` (`src/mac/mac_ue.c:186`). Der TX-Zähler wird bei der ersten Synchronisation auf `rx_symbol + 1 − DL_UL_SHIFT + DL_UL_SHIFT_COMP_UE` gesetzt (`src/phy/phy_ue.c:153,160`), also mit `rx_symbol = 62` auf 37 (Hardware, COMP 8) bzw. 29 (Simulation, COMP 0). Der TX-Zähler läuft dem RX-Zähler um 25 bzw. 33 Symbole nach. Bei `rx_symbol = 2` steht der TX-Zähler bei Symbol 41 bzw. 33 des Vorgänger-Subframes; bis Symbol 0 des Ziel-Subframes bleiben 23 Symbole ≈ **6,1 ms** (Hardware) bzw. 31 Symbole ≈ 8,2 ms (Simulation). Für UL-Slot 0 muss schon ein Symbol früher `PTT_UP` gesetzt sein, und zwar in Symbol 63 des Puffers der **anderen** Parität, den der TX-Pfad gerade abarbeitet (`src/phy/phy_ue.c:694-698`). Die Zahlen gelten für den Idealfall, dass RX- und TX-Thread im Gleichtakt laufen; eine Kopplung der beiden Threads gibt es im Code nicht. Überwachungsgrenze wieder 3500 µs (`src/runtime/client.c:275`).

---

## 3. MAC-Schicht

### 3.1 Nachrichtenformate

Jede Nachricht beginnt mit 3 Bit Control-ID in den obersten Bits von Byte 0 (`src/mac/mac_messages.c:379`). ID 0 ist die Ende-Marke (`src/mac/mac_messages.c:381-384`). Uplink-Nachrichten haben im Enum einen Offset von 8, der beim Parsen über `ul_flag` addiert wird (`src/mac/mac_messages.c:385-388`, `src/mac/mac_messages.h:31-49`). Bitfolge unten: MSB zuerst.

**Downlink**

| Nachricht | ID | Länge | Layout | Beleg |
|---|---|---|---|---|
| `associate_response` | 1 | 3 | B0 `[id:3][userid:4][rachuserid[3]:1]`, B1 `[rachuserid[2:0]:3][response:3][protoVersion:2]`, B2 `timing_advance[7:0]` | `src/mac/mac_messages.c:84-90` |
| `dl_mcs_info` | 2 | 1 | `[id:3][mcs:5]` | `src/mac/mac_messages.c:106-107` |
| `ul_mcs_info` | 3 | 1 | `[id:3][mcs:5]` | `src/mac/mac_messages.c:119-120` |
| `timing_advance` | 4 | 2 | B0 `[id:3][TA[12:8]:5]`, B1 `TA[7:0]` | `src/mac/mac_messages.c:132-134` |
| `session_end` | 5 | 1 | `[id:3][0:5]` | `src/mac/mac_messages.c:145` |
| `dl_data` | 7 | 3 + n | B0 `[id:3][len[11:7]:5]`, B1 `[len[6:0]:7][final:1]`, B2 `[seqNr:3][fragNr:5]`, dann n Datenbytes | `src/mac/mac_messages.c:157-162` |

**Uplink**

| Nachricht | Enum / ID auf dem Kanal | Länge | Layout | Beleg |
|---|---|---|---|---|
| `ul_req` | 9 / 1 | 2 | B0 `[id:3][queue[12:8]:5]`, B1 `queue[7:0]` | `src/mac/mac_messages.c:180-182` |
| `channel_quality` | 10 / 2 | 1 | fehlerhaft, siehe unten | `src/mac/mac_messages.c:194` |
| `keepalive` | 11 / 3 | 1 | `[id:3][0:5]` | `src/mac/mac_messages.c:206` |
| `control_ack` | 12 / 4 | 1 | `[id:3][acked_ctrl_id:3][0:2]` | `src/mac/mac_messages.c:218-219` |
| `mcs_chance_req` | 13 / 5 | 1 | `[id:3][ul_flag:1][mcs:4]` | `src/mac/mac_messages.c:231-233` |
| `ul_data` | 15 / 7 | 3 + n | wie `dl_data` | `src/mac/mac_messages.c:248-253` |

Auffälligkeiten, die eine Referenz-Nachbildung kennen muss:

- `mac_msg_create_channel_quality` schiebt nach rechts statt nach links (`>> 5`, `src/mac/mac_messages.c:194`); Byte 0 wird 0 und würde als Ende-Marke gelesen. Die Funktion wird nirgends aufgerufen, der Parser dazu ist leer (`src/mac/mac_messages.c:339-342`).
- `associate_response` trägt Timing Advance nur mit 8 Bit (`src/mac/mac_messages.c:90`), die eigene `timing_advance`-Nachricht hätte 13 Bit. Mehr als 255 Samples Verspätung beim RACH werden abgeschnitten.
- `PROTO_VERSION` ist 0 (`src/mac/mac_messages.h:29`).
- `control_ack` trägt als `acked_ctrl_id` die 3-Bit-ID der bestätigten Nachricht, also 2 für `dl_mcs_info` und 3 für `ul_mcs_info` (`src/mac/mac_ue.c:101,117`, `src/mac/mac_bs.c:230-240`).
- `mcs_chance_req` hat 4 Bit für die MCS, gültig sind 0…6. Die BS prüft den Wert nicht (`src/mac/mac_bs.c:154-180,274`): bei UL schaltet sie sofort auf den angeforderten Wert, ein Wert ≥ 7 führt beim nächsten `get_tbs_size` auf ein nicht angelegtes Modem. Der Client prüft empfangene `dl_mcs_info`/`ul_mcs_info` dagegen (`src/mac/mac_ue.c:96,112`).
- Unbekannte IDs beenden das Parsen des Kanals: im DL ID 6, im UL ID 6 (Enum 14) (`src/mac/mac_messages.c:390-395`, `src/mac/mac_messages.h:35-49`).
- Die „Association Request“ ist keine MAC-Nachricht, sondern ein von der PHY gebauter 3-Byte-Kanal `[rachuserid, rach_try_cnt, CRC8]`, unverwürfelt (`src/phy/phy_ue.c:462-475`, Gegenstück `src/phy/phy_bs.c:433-438`). `rachuserid = rand() % 16`, gewählt beim ersten Versuch (`src/phy/phy_ue.c:463-466`).

### 3.2 Kanalbefüllung und Parser

- `lchan_add_all_msgs` hängt Kontrollnachrichten an, solange mehr als 1 Byte frei ist (`src/mac/mac_common.c:57-65`). Die Nachricht wird aus der Queue genommen und danach in jedem Fall zerstört; passt sie nicht (zum Beispiel eine 3-Byte-`associate_response` bei 2 freien Bytes), geht sie verloren (`src/mac/mac_channels.c:65-75`).
- `lchan_parse_next_msg` liest ab `writepos`, ohne CRC-Bereich, bis ID 0 oder ein unbekannter Typ kommt (`src/mac/mac_channels.c:86-97`).
- Kontroll-Queues fassen 31 Einträge: `MAC_CTRL_MSG_BUF_SIZE 32`, der Ringpuffer nutzt Größe − 1 (`src/mac/mac_config.h:23`, `src/util/ringbuf.h:27`, `src/util/ringbuf.c:72-79`). Der Ringpuffer hat keine Sperre, wird aber von mehreren Threads benutzt (TAP-Thread schreibt, MAC-Thread liest; `src/mac/mac_bs.c:678`, `src/mac/mac_fragmentation.c:115`).

### 3.3 Fragmentierung und Reassemblierung

- Eingang ist ein `MacDataFrame` (Länge + Bytes, `src/mac/mac_common.h:37-40`), maximal `MAC_MTU = 1550` Bytes (`src/mac/mac_config.h:41`, `src/mac/mac_fragmentation.c:68-71`). Die Frame-Queue fasst 31 Frames (`src/mac/mac_config.h:25`).
- `mac_frag_get_fragment(frag, max_frag_size, is_uplink)`: holt bei Bedarf einen neuen Frame, erhöht dann `seqNr` modulo 4 und setzt `fragNr = 0` (`src/mac/mac_fragmentation.c:113-126`). `MAX_SEQNR` ist 4, obwohl das Feld 3 Bit hat (`src/mac/mac_fragmentation.c:24`, `src/mac/mac_messages.h:85`); die Folge ist 1, 2, 3, 0, …
- Passt der Rest samt 3 Byte Header, ist es das letzte Fragment (`final = 1`), sonst werden `max_frag_size − 3` Bytes genommen (`src/mac/mac_fragmentation.c:129-135`). Bei weniger als 3 freien Bytes läuft diese Subtraktion ins Negative (unsigned, also knapp 2³²). Bis zu `lchan_add_message` kommt der Code dann praktisch nicht mehr: `mac_msg_create_dl_data`/`_ul_data` ruft mit dieser Länge `malloc` und `memcpy` auf (`src/mac/mac_messages.c:169-170,260-261`), liest also weit über den Frame hinaus (undefiniertes Verhalten, in der Praxis Absturz); zusätzlich wird `payload_len` auf 16 Bit abgeschnitten (`src/mac/mac_messages.h:142`). Der Fall setzt voraus, dass Kontrollnachrichten den Kanal bis auf 0…2 Bytes füllen (`src/mac/mac_common.c:60`), bzw. im Client, dass nach der zusätzlichen `ul_req` weniger als 3 Bytes bleiben (`src/mac/mac_ue.c:221-230`). Abgefangen wird er nirgends.
- Bei MCS 0 passen 62 − 2 (CRC) − 3 (Header) = 57 Nutzbytes in einen Slot; ein 1514-Byte-Ethernet-Frame braucht 27 Slots, bei 32 möglichen Fragmentnummern (`src/mac/mac_fragmentation.c:25`).
- Reassemblierung nur in Reihenfolge: `seqNr` und `fragNr` müssen passen, sonst wird verworfen; ein Fragment 0 startet neu (`src/mac/mac_fragmentation.c:169-237`). Kein ARQ: ein verlorener Slot kostet den ganzen Frame.
- Der Client hat getrennte Reassembler für Unicast und Broadcast (`src/mac/mac_ue.h:40-41`, `src/mac/mac_ue.c:138-141`).

### 3.4 Prozeduren

**Assoziation.** Der Client sendet, solange er nicht assoziiert ist, in jedem Frame im RA-Slot Präambel und Request (`src/phy/phy_ue.c:517-534`). Die BS vergibt die erste freie userid ≥ 2 (`src/mac/mac_bs.c:125-128`), legt `user_s` an, speichert `fs` und `timingadvance` und stellt eine `associate_response` in die **Broadcast**-Kontroll-Queue (`src/mac/mac_bs.c:138-148`). Wiederholte Anfragen desselben `rachuserid` werden erkannt (`src/mac/mac_bs.c:115-122`). Der Client prüft `rachuserid` und Protokollversion und übernimmt userid und Timing Advance (`src/mac/mac_ue.c:67-94`).

**MCS-Wechsel.** DL: BS sendet `dl_mcs_info`, merkt `dl_mcs_pending` und eine Frist von `MAX_RESPONSE_TIME = 32` Subframes (`src/mac/mac_bs.c:162-168`), wiederholt die Nachricht in jedem Scheduler-Lauf bis zum ACK (`src/mac/mac_bs.c:437-444`) und schaltet erst beim `control_ack` um (`src/mac/mac_bs.c:231-235`). Der Client schaltet sofort beim Empfang um (`src/mac/mac_ue.c:101-109`). Zwischen Empfang und ACK benutzen beide Seiten verschiedene DL-MCS. UL: BS schaltet sofort um und fällt nach Fristablauf zurück (`src/mac/mac_bs.c:170-178,460-466`). Die Fristenprüfung läuft nur über die userids 0…14 (`userid<MAX_USER-1`, `src/mac/mac_bs.c:434`); für Nutzer 15 wird weder wiederholt noch zurückgeschaltet. Der Client kann per `mcs_chance_req` einen Wechsel anfordern (`src/mac/mac_ue.c:323-330`, `src/mac/mac_bs.c:273-277`); so werden die Optionen `-u`/`-d` umgesetzt (`src/runtime/client.c:246-249`).

**Inaktivität.** BS: nach `TMR_USER_INACTIVE = 200` Subframes (3,4 s) ohne korrekt empfangenen Kanal wird `session_end` eingereiht und der Nutzer entfernt, sobald seine Kontroll-Queue leer ist (`src/mac/mac_bs.c:388-429`). Client: nach 200 Subframes ohne Zuweisung gilt die Verbindung als verloren (`src/mac/mac_ue.c:202-206`); dabei wird `phy->userid` – anders als bei `session_end` (`src/mac/mac_ue.c:130-136`) – nicht zurückgesetzt. Als Zuweisung zählt jeder UL-Daten- oder ULCTRL-Slot und jeder empfangene DL-Kanal, auch mit CRC-Fehler (`src/mac/mac_ue.c:213,251,288`).

### 3.5 Scheduler der Basisstation

Ablauf von `mac_bs_run_scheduler` (`src/mac/mac_bs.c:502-648`):

1. MCS-Fristen und Inaktivität prüfen (`:512-515`).
2. `next_sfn` bestimmen (`:517-523`).
3. ULCTRL: Nutzer `2·tx_subframe` und `2·tx_subframe+1`, falls vorhanden (`:530-532`). Jeder Nutzer bekommt damit genau einen ULCTRL-Slot pro Frame.
4. DL: alle Slots auf 0. In Subframe 0 sind nur 3 Slots verfügbar (`:526`). Liegt Broadcast an, geht es mit MCS 0 in den letzten verfügbaren Slot (`:543-560`).
5. Übrige DL-Slots reihum an Nutzer mit DL-Daten oder Kontrollnachrichten, sofern keine Halbduplex-Kollision vorliegt (`:566-588`). Die Suche beginnt in jedem Subframe wieder vorn: `get_next_user(mac,0)` liefert den ersten Nutzer, und weil die Schleife vor der Prüfung noch einmal weiterschaltet (`:577`), wird als Erster der **zweite** vorhandene Nutzer geprüft (bei nur einem Nutzer dieser selbst). Ein Slot bleibt leer, wenn die Runde wieder beim zuletzt bedienten Nutzer ankommt (`:584-586`). Derselbe Nutzer kann mehrere Slots eines Subframes bekommen. Das TODO im Code (`:565`) benennt die Benachteiligung hoher userids.
6. UL: alle Slots auf 0, in Subframe 0 bleibt Slot 3 für Random Access frei (`:603`). Reihum an Nutzer mit `ul_queue > 0`, gleiche Schleifenlogik wie im DL; je Zuweisung wird `ul_queue` um `tbs/8 − 5` verringert (`:605-625`). Gegen einen ULCTRL-Slot desselben Nutzers im **selben** Subframe wird nicht geprüft (Folge für PTT: Abschnitt 4.5).
7. Zuweisungen in die PHY schreiben und DLCTRL mappen (`:628-632`).
8. Entfernen inaktiver Nutzer, `subframe_cnt++` (`:643-647`).

`ul_queue` stammt aus der `ul_req` des Clients (`src/mac/mac_bs.c:259-263`).

### 3.6 Scheduler des Clients

`mac_ue_run_scheduler` (`src/mac/mac_ue.c:181-280`): für jeden zugewiesenen UL-Slot einen Kanal bauen – erst alle wartenden Kontrollnachrichten, dann im letzten zugewiesenen Slot bei Restdaten eine `ul_req` mit der Restmenge, dann ein Datenfragment; ohne Daten ein `keepalive` (`:212-246`). Bei zugewiesenem ULCTRL-Slot: `ul_req` mit der aktuellen Queue-Größe oder `keepalive` (`:250-277`).

### 3.7 TAP

- Gerät `tap0`, `IFF_TAP | IFF_NO_PI`, ganze Ethernet-Frames, Lesepuffer 1514 Bytes (`src/mac/tap_dev.c:79-93`, `src/mac/tap_dev.h:31`). Nur aktiv mit `MAC_ENABLE_TAP_DEV`, gesetzt für `basestation` und `client`, nicht für `test_mac` (`CMakeLists.txt:42,47,53`).
- Das Gerät wird vorab per Init-Skript angelegt und mit der IP aus der U-Boot-Variablen `hnap_tap_ip` versehen (`startup_scripts/S42network_tap.sh:5-9`).
- BS: lernt Quell-MAC-Adresse → userid aus empfangenen UL-Frames (`src/mac/mac_bs.c:284-302`) und leitet TAP-Frames an den passenden Nutzer, sonst an Broadcast (`src/mac/mac_bs.c:668-681`). Der Vergleich nutzt `strncmp`/`strncpy` über 6 Bytes (`:289,295,673`) und endet daher an einem Nullbyte in der Adresse.
- Client: TAP-Thread wartet, solange die Fragment-Queue voll ist, und reicht dann jeden Frame an `mac_ue_add_txdata` (`src/mac/mac_ue.c:338-366`).
- Rufzeichen-Aussendung läuft außerhalb des Modems über LLDP alle 60 s (`startup_scripts/S90transceiver.sh:10-13`, `CHANGELOG.md:17`).

---

## 4. Thread-Modell und Echtzeit-Timing

### 4.1 Threads

**Basisstation** (`src/runtime/basestation.c`):

| Thread | CPU | Scheduling | Aufgabe | Beleg |
|---|---|---|---|---|
| `thread_phy_bs_rx` | 1 | `SCHED_FIFO` 2 | `platform_rx` (136 Samples), 2× `phy_bs_rx_symbol` | `:111-139,383-386` |
| `thread_phy_bs_tx` | 1 | `SCHED_FIFO` 2 | `platform_tx_push`, 2× `phy_bs_write_symbol`, `platform_tx_prep`; weckt MAC bei Puffer 23 | `:165-208,395-398` |
| `thread_phy_bs_rx_slot` | 0 | `SCHED_FIFO` 1 | `phy_bs_proc_slot` (Demod, Deinterleaver, Viterbi, MAC-RX) | `:141-162,367-374` |
| `thread_mac_bs_scheduler` | 0 | `SCHED_FIFO` 2 | `mac_bs_run_scheduler` | `:210-242,407-410` |
| `mac_bs_tap_rx_th` | 0 | Standard | TAP lesen, in Fragmenter einreihen | `:413-422`, `src/mac/mac_bs.c:650-685` |
| `main` | – | Standard | alle 60 s Statistik | `:446-465` |

**Client** (`src/runtime/client.c`):

| Thread | CPU | Scheduling | Aufgabe | Beleg |
|---|---|---|---|---|
| `main` | – | `SCHED_FIFO` 3 | Start, `phy_carrier_sync`, danach Statistik | `:353-355,475,606-617` |
| `thread_phy_ue_rx` | 1 | `SCHED_FIFO` 2 | `platform_rx`, `phy_ue_do_rx`, weckt MAC, AGC | `:112-158,542-545` |
| `thread_phy_ue_tx` | 1 | `SCHED_FIFO` 2 | Symbolerzeugung, TX-Ausrichtung, Timing Advance, PTT-Verzögerung | `:161-235,554-557` |
| `thread_phy_ue_rx_slot` | 0 | `SCHED_FIFO` 1 | `phy_ue_proc_slot` | `:282-298,526-533` |
| `thread_mac_ue_scheduler` | 0 | `SCHED_FIFO` 2 | `mac_ue_run_scheduler` | `:237-280,566-569` |
| `mac_ue_tap_rx_th` | 0 | nicht gesetzt (siehe Hinweis) | TAP lesen | `:572-580`, `src/mac/mac_ue.c:338-366` |
| Monitor | – | nicht gesetzt (siehe Hinweis) | Über-/Unterlauf der DMA einmal pro Sekunde | `:487`, `src/platform/pluto.c:538-588` |
| GPIO/PTT | 1 | `SCHED_FIFO` 3 | zeitverzögertes Schalten des PTT-Pins | `src/platform/pluto_gpio.c:36-37,120-128,202-240` |

Hinweis zur Priorität: Der Client-Hauptthread setzt sich vor dem Anlegen aller Threads auf `SCHED_FIFO` 3 (`src/runtime/client.c:353-355`), und alle Threads werden mit Attribut `NULL` erzeugt. Nach dem POSIX-/glibc-Standard (`PTHREAD_INHERIT_SCHED`) erben sie damit zunächst `SCHED_FIFO` 3; TAP- und Monitor-Thread behalten das, weil für sie kein `pthread_setschedparam` folgt. Das Erben selbst steht nicht im HNAP-Code und ist am Gerät nicht gemessen.

Der Slot-Thread existiert nur mit `USE_RX_SLOT_THREAD`; das Makro ist gesetzt, solange `SIM_LOG_BER` nicht definiert ist (`src/phy/phy_config.h:23-29`). In `test_mac` läuft die Slot-Dekodierung daher im Aufrufer.

Kopplung zwischen den Threads:

- TX → MAC und RX → MAC: `pthread_cond_signal` ohne Prädikat (`src/runtime/basestation.c:198-200`, `src/runtime/client.c:136-141`).
- RX → Slot-Thread: `phy->rx_slot_nr` plus `pthread_cond_signal` (`src/phy/phy_bs.c:461-467`). Es gibt keine Warteschlange; ist der Slot-Thread noch beschäftigt, geht der Auftrag verloren.
- Gemeinsame Daten (`txdata_f`, `rxdata_f`, Zuweisungstabellen, MAC-Queues, Nutzerliste) sind nicht gesperrt. Das funktioniert nur über die zeitliche Staffelung und die Paritäts-Doppelpuffer.

### 4.2 Laufzeitgrenzen im Code

| Messpunkt | Warnschwelle | Bedeutung | Beleg |
|---|---|---|---|
| BS RX je Puffer | 530 µs | ein Puffer dauert 531,25 µs | `src/runtime/basestation.c:135` |
| BS TX je Puffer | 530 µs | | `src/runtime/basestation.c:201` |
| BS Slot-Dekodierung | 3500 µs | ein Slot samt Guard dauert 15 Symbole = 3,98 ms | `src/runtime/basestation.c:158` |
| BS Scheduler | 3500 µs | Vorlauf 4,25 ms | `src/runtime/basestation.c:237` |
| UE RX je Puffer | 1050 µs | | `src/runtime/client.c:154` |
| UE TX je Puffer | 530 µs | | `src/runtime/client.c:194` |
| UE Scheduler | 3500 µs | | `src/runtime/client.c:275` |
| UE Slot-Dekodierung | 3500 µs | | `src/phy/phy_ue.c:306` |

### 4.3 Puffer und Latenzen der Sample-Strecke

- IIO-Puffer: 136 Samples, nicht zyklisch, je einer für RX und TX (`src/platform/pluto.c:384,389`).
- Kernel-Puffer: 4 für TX, 6 für RX (`src/platform/pluto.h:32-33`, `src/platform/pluto.c:345-350`).
- Die Software rechnet selbst mit einer TX-Latenz von `KERNEL_BUF_TX` Puffern: PTT-Verzögerung `(buflen·4 + tx_shift)/samplerate` = 2,125 ms + `tx_shift`·3,9 µs, abzüglich `ptt_delay_comp` (`src/runtime/client.c:229-230`, `src/platform/pluto.c:495-499`).
- `DL_UL_SHIFT_COMP_BS = 9` und `DL_UL_SHIFT_COMP_UE = 8` Symbole gleichen diese Pipeline aus; in der Simulation sind beide 0 (`src/phy/phy_config.h:60-71`). 8 Symbole entsprechen genau 4 Kernel-Puffern à 2 Symbole. Dass das die Herkunft der Konstanten ist, ist eine Deutung; der Kommentar nennt nur „FIR filters, buffers etc.“ (`src/phy/phy_config.h:60-63`): **OFFEN**.

### 4.4 Ausrichtung von TX und RX

**Basisstation.** RX- und TX-Thread treffen sich an einer Barriere, schlafen 1 s, dann liest RX 7 Puffer leer und TX schiebt 5 Nullpuffer nach, danach starten beide an einer zweiten Barriere (`src/runtime/basestation.c:121-127,177-184`). Der RX-Zähler startet bei Subframe 7, Symbol `64 − 34 − 9 = 21` (`src/phy/phy_bs.c:78-79`), der TX-Zähler bei 0/0 (`src/phy/phy_common.c:75-78`). Der RX-Zähler läuft dem TX-Zähler also fest um 43 Symbole nach (34 in der Simulation). Eine Ausrichtung feiner als ein Symbol gibt es auf BS-Seite nicht (`INTER_SYMB_OFFSET 0`, `src/runtime/basestation.c:47`); der Rest wird über die Timing Advance des Clients geregelt.

**Client.** Der RX-Pfad sucht die Präambel und merkt sich in `phy->rx_offset`, an welcher Sample-Position im 136er-Puffer das Symbol nach der Präambel beginnt (`src/phy/phy_ue.c:576-580`). Der TX-Thread sendet vor der Synchronisation Nullen (`src/runtime/client.c:172-175`) und setzt danach `tx_shift = rx_offset`. Jeder TX-Puffer besteht aus den letzten `tx_shift` Samples des vorigen Symbolpaars und den ersten `136 − tx_shift` des neuen (`src/runtime/client.c:178-197`). Die Symbolgrenzen im TX-Strom liegen so im selben Raster wie im RX-Strom.

**Timing Advance.** In Subframe 0 prüft der TX-Thread nach jedem Puffer ab `tx_symbol ≥ 29` (wirksam also höchstens einmal pro Frame, sobald sich TA oder `rx_offset` geändert haben) und berechnet `diff = ΔTA − Δrx_offset` und setzt `tx_shift −= diff`; über- oder unterschreitet das den Puffer, wird `tx_symbol` um ±2 korrigiert (`src/runtime/client.c:200-227`). Auflösung 1 Sample = 3,9 µs. Der TA-Wert kommt aus `timing_diff` der BS (Abschnitt 2.3). Er enthält auf dem Pluto neben der Laufzeit vermutlich auch den Versatz zwischen RX- und TX-Pufferraster des Clients und den Rest, den `DL_UL_SHIFT_COMP_*` nicht ausgleicht; das ist eine Deutung, im Code steht dazu nichts (**OFFEN**). Fest steht: der Wertebereich im `associate_response` ist 0…255 Samples = 3,75 Symbole (`src/mac/mac_messages.c:90`), größere Werte werden modulo 256 übertragen, und `test_mac` rechnet dieselbe Korrektur nur bei `tx_symbol == 29` (`src/runtime/test_mac.c:178-198`).

Der Client synchronisiert einmal pro Frame neu: nach DL-Slot 2 von Subframe 0 wird das `ofdmframesync` zurückgesetzt, RSSI und CFO werden gesichert (`src/phy/phy_ue.c:422-431`), und `phy_ue_do_rx` sucht die Präambel erneut (`src/phy/phy_ue.c:575-583`).

### 4.5 PTT

- Nur der Client schaltet PTT: `pluto_enable_ptt` in `src/runtime/client.c:435`. Die BS ruft keine PTT-Funktion auf.
- Ausgelöst wird in `phy_ue_write_symbol`, wenn das mit `PTT_UP` bzw. `PTT_DOWN` markierte Symbol erzeugt wird – das Symbol direkt vor bzw. nach dem Datenblock (`src/phy/phy_ue.c:546-551`, Markierung `src/phy/phy_ue.c:635-639,692-713`), beim Random Access Symbol 49 und 54 (`src/phy/phy_ue.c:519-521,532-533`). Aufeinanderfolgende Datenslots werden zusammengezogen (`src/phy/phy_ue.c:697-698,702-703`). Ausnahme mit Folgen: Der Client-Scheduler mappt erst die Datenslots, dann das ULCTRL (`src/mac/mac_ue.c:212-247,250-277`). Hat der Client im selben Subframe UL-Slot 1 (Symbole 15–28) und ULCTRL-Slot 0 (Symbol 30), setzt `phy_map_ulslot` Symbol 29 auf `PTT_DOWN` (Symbol 30 ist da noch frei, `src/phy/phy_ue.c:711-712`), und `phy_map_ulctrl` lässt Symbol 29 unverändert, weil Symbol 28 belegt ist (`src/phy/phy_ue.c:635-636`). Ergebnis: PTT fällt bei Symbol 29 ab, das ULCTRL-Symbol 30 wird ohne PTT gesendet. Die BS schließt diese Kombination nicht aus (Abschnitt 3.5). Eine PL-Lösung, die PTT aus der Belegung ableitet, hat das Problem nicht, weicht hier aber vom Original ab.
- Bei Random Access werden die PTT-Symbole 49 und 54 nicht genullt (Abschnitt 1.1).
- Der Pin ist MIO0 über sysfs-GPIO 906 (`src/platform/pluto_gpio.h:27-29`, `src/platform/pluto_gpio.c:88-113`). Geschaltet wird in einem eigenen Thread per `pthread_cond_timedwait` um `ptt_delay` Mikrosekunden verzögert (`src/platform/pluto_gpio.c:165-195,202-240`). Anfangswert `136·3/256000 s` ≈ 1593 µs (`src/platform/pluto.c:399`).
- Die Konfigurationsschlüssel passen nicht zusammen: der Code liest `ptt_delay_comp`, `rx_bandwdith`, `tx_bandwdith`, `enable_ptt` (`src/platform/pluto.c:319-322`), `config.txt` enthält `ptt_delay_comp_us`, `rx_bandwidth`, `tx_bandwdith` (`config.txt:55-57`). Aus dem `platform`-Block der Datei trifft nur `tx_bandwdith` einen Schlüssel, den der Code liest. Außerdem startet das Autostart-Skript die BS ohne `-c` (`startup_scripts/S92basestation.sh:11`); `config.txt` wird dann gar nicht gelesen, es gelten `phy_config_default_64` und die Defaults in `init_generic` (`src/runtime/basestation.c:249,272-276`, `src/platform/pluto.c:286-300`). `ptt_delay_comp` bleibt damit beim Default 200 µs (`src/platform/pluto.h:38`, `src/platform/pluto.c:297`); wirksam wird er erst mit dem ersten Aufruf von `pluto_ptt_set_switch_delay`, der Anfangswert 1593 µs ist unkorrigiert (`src/platform/pluto.c:399,495-499`).

---

## 5. Plattformschicht

### 5.1 `platform.h`

```c
struct platform_s {
    int  (*platform_tx_push)(struct platform_s*);
    int  (*platform_tx_prep)(struct platform_s*, float complex*, unsigned int offset, unsigned int num_samples);
    int  (*platform_rx)(struct platform_s*, float complex*);
    void (*end)(struct platform_s*);
    void (*ptt_set_tx)(struct platform_s*);
    void (*ptt_set_rx)(struct platform_s*);
    void* data;
};
```
(`src/platform/platform.h:53-61`). `tx_prep` schreibt `num_samples` ab `offset` in den Sendepuffer, `tx_push` gibt ihn frei, `rx` liefert einen vollen Puffer. Zwei Implementierungen: `pluto.c` und `platform_simulation.c`.

### 5.2 AD9361-Konfiguration über libiio (`pluto.c`)

Reihenfolge in `init_generic` (`src/platform/pluto.c:281-411`):

| Schritt | IIO-Gerät / Attribut | Wert | Beleg |
|---|---|---|---|
| FIR einschalten | `ad9361-phy` `voltage0` (in und out) `filter_fir_en` | 1 | `:338-341` |
| Kernel-Puffer | `cf-ad9361-dds-core-lpc` / `cf-ad9361-lpc` | 4 / 6 | `:345-350` |
| RF-Port | `rf_port_select` | RX `A_BALANCED`, TX `A` | `:191,289,295` |
| Analogbandbreite | `rf_bandwidth` | RX 1 703 632 Hz, TX 1 701 126 Hz | `:192,286,292` |
| Abtastrate AD9361 | `ad9361-phy` `sampling_frequency` | `fs_hz·8` = 2 048 000 | `:193` |
| LO | `altvoltage0` (RX), `altvoltage1` (TX) `frequency` | zunächst 430 MHz, danach von der Runtime überschrieben | `:177-178,198,288,294` |
| ×8/÷8 im FPGA | Streaming-Geräte `voltage0` `sampling_frequency` | `fs_hz` = 256 000 | `:363-364` |
| TX-Gain | `hardwaregain` | 0 dB | `:368-369` |
| RX-Gain-Modus | `gain_control_mode` | `slow_attack` | `:372-373` |
| Kanäle | `voltage0`/`voltage1` der Streaming-Geräte = I/Q von Kanal 0 | aktiviert | `:357-360,377-380` |
| Puffer | `iio_device_create_buffer(…, buf_len, false)` | 136 Samples | `:384,389` |

Die FIR-Koeffizienten müssen vorher geladen sein; das erledigt das Init-Skript mit `cat /root/AD9361_256kSPS.ftr > /sys/bus/iio/devices/iio:device1/filter_fir_config` (`startup_scripts/S90transceiver.sh:16`).

Frequenzen danach: BS sendet auf `dl_lo` = 439,7 MHz und empfängt auf `ul_lo` = 434,9 MHz (`src/runtime/basestation.c:311-312`, `src/phy/phy_config.h:32-33`); der Client umgekehrt (`src/runtime/client.c:438-439`) und verstimmt nach der Grobsynchronisation beide LOs um die gemessene CFO (`src/runtime/client.c:339-340`). Duplexabstand 4,8 MHz, FDD mit Halbduplex-Clients.

Die Client-Option `-f` rechnet die UL-Frequenz aus dem Startwert −1 (`src/runtime/client.c:79,382`) und liefert damit keinen brauchbaren Wert; bei der BS ist die Rechnung korrekt (`src/runtime/basestation.c:297-300`).

### 5.3 Wie 256 kHz entstehen

**Stufe 1 – AD9361, Datei `AD9361_256kSPS.ftr`.**

| Zeile | Inhalt | Bedeutung |
|---|---|---|
| 4 | `Data Sample Frequency = 2048000 Hz` | Ausgangsrate des Chips ist 2,048 MS/s, nicht 256 kS/s |
| 5 | `TX 3 GAIN 0 INT 4` | TX-FIR für beide Kanäle, 0 dB, Interpolation 4 |
| 6 | `RX 3 GAIN -6 DEC 4` | RX-FIR für beide Kanäle, −6 dB, Dezimation 4 |
| 7 | `RTX 1048576000 65536000 32768000 16384000 8192000 2048000` | Taktkette TX |
| 8 | `RRX 1048576000 65536000 32768000 16384000 8192000 2048000` | Taktkette RX |
| 9–10 | `BWTX 1701126`, `BWRX 1703632` | Eckfrequenz der Analogfilter |
| 11–138 | 128 Zeilen `tx,rx` | Koeffizienten, 16 Bit |

Das Format liest der Kernel-Treiber mit `sscanf` Zeile für Zeile (`/home/kevin/Original/ADI/kernel/linux/drivers/iio/adc/ad9361.c:5451-5527`). Die sechs Zahlen passen zu BBPLL 1048,576 MHz → ÷16 → 65,536 MHz (ADC/DAC) → drei Halbbandfilter ÷2 → 8,192 MHz → FIR ÷4 → 2,048 MHz. Die Zuordnung der sechs Positionen folgt aus dem Treiber: Index 0…5 = `BBPLL_FREQ`, `ADC_FREQ` (TX: `DAC_FREQ`), `R2_FREQ` (`T2`), `R1_FREQ` (`T1`), `CLKRF_FREQ` (`CLKTF`), `RX_SAMPL_FREQ` (`TX_SAMPL_FREQ`) (`/home/kevin/Original/ADI/kernel/linux/drivers/iio/adc/ad9361.c:4089-4091,4373-4385`). Also: BBPLL 1048,576 MHz, ADC/DAC 65,536 MHz, nach HB3 32,768 MHz, nach HB2 16,384 MHz, nach HB1 8,192 MHz (FIR-Seite), Datenrate 2,048 MHz.

Eigenschaften der Koeffizienten (aus der Datei berechnet): beide Sätze 128 Taps, symmetrisch (lineare Phase); Summe TX 124 472, RX 127 770; Maximum 23 470 bzw. 24 174. Bezogen auf die FIR-Arbeitsrate 8,192 MHz ist der Durchlassbereich bis etwa 0,5 MHz innerhalb ±1 dB, −3 dB bei etwa 0,72 MHz, Dämpfung bei 1,024 MHz etwa 78 dB (TX) bzw. 75 dB (RX); zur halben FIR-Rate hin steigt die Antwort wieder an (−41 dB bzw. −34 dB bei 4 MHz, schlechtester Wert oberhalb 1,024 MHz −39 dB bzw. −32 dB), dort wirken die Halbbandfilter und das Analogfilter (nachgerechnet mit `fpga/scratch/05_check/filt.py`). Dieser FIR ist also der Anti-Alias-Filter für 2,048 MS/s und formt den 200-kHz-Kanal **nicht**. Der absolute Gewinn der Stufe hängt von der chipinternen Normierung ab: **OFFEN**.

**Stufe 2 – ×8 / ÷8 im Pluto-FPGA.** `pluto.c` setzt am AD9361 `fs_hz·8` (`:193`) und an den Streaming-Geräten `fs_hz` (`:363-364`). Die Streaming-Treiber kennen genau die Faktoren 1 und 8 und schalten dafür Bit 0 eines GP-Registers bzw. einen GPIO (`/home/kevin/Original/ADI/kernel/linux/drivers/iio/adc/cf_axi_adc_core.c:40,307-335`, `/home/kevin/Original/ADI/kernel/linux/drivers/iio/frequency/cf_axi_dds.c:44,416-443`). Im Pluto-Blockdesign sind das zwei Xilinx-FIR-Compiler-Instanzen `tx_fir_interpolator` und `rx_fir_decimator`, beide mit Rate 8 und derselben Koeffizientendatei `coefile_int.coe`, umschaltbar über `active` (`/home/kevin/openwifi/openwifi-hw/adi-hdl/projects/pluto/system_bd.tcl:205-206,220-221,266-267,302-303`; Parameter in `/home/kevin/openwifi/openwifi-hw/adi-hdl/projects/common/xilinx/adi_fir_filter_bd.tcl:37-60,145-168`: 16-Bit-Koeffizienten, 16-Bit-Ausgang, „Symmetric Rounding to Zero“).

Die Koeffizientendatei hat 129 Taps, symmetrisch, Summe 131 074, Maximum 16 384. Bezogen auf 2,048 MS/s: 0,0 dB bei 80 kHz, −0,2 dB bei 100 kHz, −6,0 dB bei 128 kHz, −33,8 dB bei 156 kHz, ab 200 kHz durchgehend unter −84 dB, ab 176 kHz (Spiegel der Bandkante 80 kHz) unter −80 dB (nachgerechnet mit `fpga/scratch/05_check/filt.py`; Summe der Beträge 210 634). **Das ist der kanalformende Filter.** Das HNAP-Signal belegt die Unterträger 0…19 und 44…63 (`src/phy/phy_config.c:107-115`), also etwa −80 kHz bis +76 kHz, und liegt im flachen Teil.

Einschränkungen:

- Der gelesene ADI-HDL-Stand (`d0336c0f6`, 2023) ist nicht zwingend der, mit dem die HNAP-Firmware gebaut wurde (`config-firmware.sh:9` nennt `pluto-0.31.sysroot`). Ob dort dieselben Koeffizienten gelten: **OFFEN**.
- Der exakte Gewinn und die Bitbreiten-Behandlung des FIR-Compilers bei „Output_Width 16“ sind aus dem Tcl nicht ablesbar (gesetzt sind `Coefficient_Fractional_Bits 0`, `Data_Fractional_Bits 15`, `Quantization Integer_Coefficients`, `adi_fir_filter_bd.tcl:46-57,154-165`): **OFFEN**. Für den Port ist das unkritisch, weil die bitgenaue Referenz erst bei 256 kHz beginnt.
- Im openwifi-LibreSDR-Blockdesign findet sich kein `fir_decim`/`fir_interp` (`/home/kevin/claude-ralph/hnap/refs/openwifi-hw/boards/libresdr/src/system.bd`, Suche ohne Treffer). Die Stufe muss für HNAP neu in die PL.
- Unterträger 0 (DC) trägt Daten (`config.txt:16,21`). DC-Offset und LO-Durchschlag des AD9361 fallen damit auf einen Nutzträger.

### 5.4 Sample-Format und Skalierung

| Richtung | Umrechnung | Beleg |
|---|---|---|
| TX | `int16 = (int16_t)(8196.0 · x)` für I und Q, Abschneiden zur Null hin; Faktor ist 8196, nicht 8192 | `src/platform/pluto.c:219-220` |
| TX-Warnung | bei `|x| ≥ 4`; 4·8196 = 32 784 liegt schon außerhalb von `int16` | `src/platform/pluto.c:223-226` |
| RX | `x = int16 / 2048.0` | `src/platform/pluto.c:264` |

Float 1,0 entspricht im RX der Vollaussteuerung eines 12-Bit-Werts, im TX einem Viertel der 16-Bit-Vollaussteuerung. Der Code-Kommentar nennt das TX-Format „12-bit, MSB aligned“ (`src/platform/pluto.c:217-218`). Speicherlayout je Sample: I, dann Q, je `int16` (`src/platform/pluto.c:219-220,264`). Die RSSI-Grenzen `[-66 0]` dB im Kommentar zu `agc_desired_rssi` (`src/phy/phy_config.h:105-107`) passen zu 20·log10(1/2048) = −66,2 dB.

Ob der RX-Wert nach dem FPGA-Dezimator noch im 12-Bit-Bereich liegt, hängt vom Gewinn dieser Stufe ab: **OFFEN**, am Gerät messen.

Nebenbefund zur Konfiguration: `pluto.c` liest `samplerate` und die Bandbreiten mit `config_setting_lookup_int64` (`src/platform/pluto.c:314-320`), obwohl die Werte in `config.txt` ohne `L`-Suffix stehen. Mit der für die Referenz gebauten libconfig (1.7.x) liefert der Aufruf den `int`-Wert korrekt als `long long` (Experiment `fpga/scratch/05_check/check.c`). Welche libconfig-Version die Pluto-Firmware enthält, ist nicht belegt: **OFFEN**.

### 5.5 Gain-Steuerung

- Grenzen: RX −1…73 dB, TX −89…0 dB (`src/platform/pluto.h:26-29`).
- `pluto_set_rxgain` schaltet auf `manual` und setzt `hardwaregain` (`src/platform/pluto.c:424-437`); `pluto_set_txgain` setzt `hardwaregain` (`:440-451`).
- BS: feste Werte, Standard RX 70 dB, TX 0 dB (`src/runtime/basestation.c:76-77,309-310`; Autostart mit `-t 0 -g 70`, `startup_scripts/S92basestation.sh:11`). Die Werte werden im Sync-Info-Slot ausgestrahlt.
- Client beim Start: liest den Wert der AD9361-AGC und addiert `agc_desired_rssi` (`src/runtime/client.c:444-450`); TX = RX − 70, wenn nicht vorgegeben (`:452-453`).
- Client nach Grobsynchronisation: RX-Gain um die mittlere RSSI-Abweichung korrigiert, TX-Gain = `bs_txgain + (rxgain − bs_rxgain)` (`src/runtime/client.c:326-336`).
- Client im Betrieb: `phy->rssi` wird einmal pro Frame exponentiell geglättet (`src/phy/phy_ue.c:426`, α = 0,25 nach `src/phy/phy_config.h:56`); weicht es um mehr als 3 dB vom letzten Stand ab, wird der RX-Gain nachgeführt (`src/runtime/client.c:142-153`).

### 5.6 Überwachung

Der Monitor liest einmal pro Sekunde Register `0x80000088` beider Streaming-Geräte: Bit 0 = TX-Unterlauf, Bit 2 = RX-Überlauf (`src/platform/pluto.c:548-573`). Nur der Client startet ihn (`src/runtime/client.c:487`).

### 5.7 Build und Firmware

`config-firmware.sh` baut `libfec`, `liquid-dsp` und die drei Programme für ARM und kopiert Programme, Init-Skripte, Filterdatei und `config.txt` in das Root-Overlay der PlutoSDR-Firmware (`config-firmware.sh:40-97`). Sysroot und Toolchain sind auf das Heimatverzeichnis des Autors verdrahtet (`CmakeArmToolchain.cmake:5,10`).

### 5.8 Lizenzen der gelesenen Quellen

| Teil | Lizenz | Beleg |
|---|---|---|
| HNAP4PlutoSDR (`src/*`) | GNU LGPL, Version 3.0 | `LICENSE:1-2`, Dateiköpfe z. B. `src/mac/mac_bs.c:8` |
| `liquid-dsp` (Fork) | MIT-Lizenztext, Copyright Joseph Gaeddert | `liquid-dsp/LICENSE:1-5` |
| `libfec` | GNU LGPL, Version 2.1 | `libfec/README` (Abschnitt COPYRIGHT), `libfec/lesser.txt:3-4` |

Was daraus für eine HDL-Neuimplementierung folgt, die diese Quellen als Vorlage nutzt, ist eine Rechtsfrage und hier nicht bewertet: **OFFEN**.

---

## 6. Simulation und Testvektoren

### 6.1 `platform_simulation.c`

- Jede Instanz hat einen Empfangspuffer `rxbuf`, einen Sendepuffer `tx_prep_buf` und ein eigenes Kanalobjekt (`src/platform/platform_simulation.c:34-42,124-127`). `simulation_connect` setzt das Sendeziel jeder Seite auf den `rxbuf` der anderen (`:99-106`).
- `simulation_prep_tx` kopiert in `tx_prep_buf` (`:53-62`); `simulation_tx` schickt den ganzen Puffer durch den Kanal direkt in den `rxbuf` der Gegenseite (`:64-74`); `simulation_receive` kopiert `rxbuf` heraus und gibt 1 zurück, nicht die Sample-Zahl (`:46-51`).
- Beide Puffer kommen aus `malloc` und werden nicht initialisiert (`:124-125`). Bis der Client zum ersten Mal sendet, liest die BS undefinierten Speicher – und lässt im RA-Fenster von Subframe 0 das `ofdmframesync` darauf laufen (`src/phy/phy_bs.c:576-586`).
- **Der Zustand des Kanal-FIR ist ebenfalls uninitialisiert.** `channel_cccf_create` legt ein 1-Tap-Filter an, `channel_cccf_add_multipath` ruft `firfilt_recreate` mit anderer Länge; dort wird der Verzögerungspuffer neu mit `malloc` angelegt und nicht genullt (`LIQUID_FIRFILT_USE_WINDOW` ist 0; `liquid-dsp/src/channel/src/channel.c:83-87,245`, `liquid-dsp/src/filter/src/firfilt.c:38,313-330`). Die ersten `h_len − 1` Ausgangswerte jeder Richtung (17 mit GSM-Profil, 3 mit `{0,1,0,0}`) hängen damit vom Heap-Inhalt ab. Im Experiment `fpga/scratch/05_check/check.c` lieferte ein Kanal, der nach einem zuvor freigegebenen angelegt wurde, für einen Einheitsimpuls Müll (|y[0]| = 1,9 statt 0,0016); in einem frischen Prozess (`imp.c`) kommt exakt die Tap-Folge heraus. Abhilfe im Harness: nach `platform_init_simulation` einmal `firfilt`-Zustand nullen bzw. Kanal mit Nullen vorspülen.
- PTT ist leer implementiert (`:76-84`).

**Kanalmodell** (`:129-180`), Reihenfolge der Stufen nach `liquid-dsp/src/channel/src/channel.c:287-340`:

1. Mehrwege-FIR mit 18 komplexen Taps „GSM typical urban“, Hauptenergie bei Index 7 und 8 (`0.1526+0.9226i`, `0.8225+0.4973i`), also rund 7,5 Samples Verzögerung je Richtung (`:137-159`; gemessen: Energieschwerpunkt der Impulsantwort bei 7,49 Samples, Summenenergie 1,847, der Kanal verstärkt also um 2,66 dB). Mit `USE_GSM_MULTIPATH 0` wird daraus `{0,1,0,0}`, eine reine Verzögerung um 1 Sample (`:161-163`).
2. Frequenzversatz: `dphi = 2·3.1415·cfo/256000` rad/Sample, Startphase 0,5 rad (`:166-168`).
3. AWGN: Rauschboden −100 dB, Signal mit `gamma = 10^((snr−100)/20)` skaliert, dazu `nstd·(randnf() + j·randnf())/√2` mit `nstd = 10^(−100/20) = 10⁻⁵` (`:133-134`, `liquid-dsp/src/channel/src/channel.c:130-144,329-333`). Bei 30 dB SNR wird das Signal also mit 3,2·10⁻⁴ multipliziert. Jedes Sample verbraucht 4 Aufrufe von `rand()` (zwei je `randnf`, mehr nur wenn `u1 == 0` gezogen wird; `liquid-dsp/src/random/src/randn.c:34-46`; per Lauf bestätigt: 100 Samples = 400 Aufrufe), und zwar auch dann, wenn die Gegenseite nur Nullen sendet.
4. Shadowing auskommentiert, Rayleigh abgeschaltet (`:170-178`, `ENABLE_RAYLEIGH 0` in `:30`).

Der Kanal hat Zustand (FIR, NCO) und läuft über die Aufrufe hinweg weiter. DL und UL haben je ein eigenes Objekt mit gleichem SNR und gleichem Vorzeichen der CFO.

Eingebaute Mitschnitt-Option: `TX_ENABLE_FILE_LOG 1` hängt jeden gesendeten Puffer als rohe `float complex` (2× float32 je Sample) an `dldata.bin` an (`:26,70-72`). Beide Instanzen schreiben in dieselbe Datei; BS- und Client-Symbole stehen dann abwechselnd darin.

### 6.2 `test_mac.c`

Übersetzt mit `USE_SIM`, `SIM_LOG_BER`, `SIM_LOG_DELAY` (`CMakeLists.txt:39-42`). Folgen: `DL_UL_SHIFT_COMP_* = 0`, kein Slot-Thread, BER-Zählung in der PHY, Laufzeitmessung in der MAC (`src/phy/phy_config.h:23-29,64-71`, `src/mac/mac_config.h:44-46`). Kein TAP.

Eine Schleifenrunde entspricht **einem** OFDM-Symbol (`buflen = nfft+cp_len = 68`, `src/runtime/test_mac.c:282`):

1. Sobald **mehr als** 20 ms simulierter Zeit vergangen sind (Vergleich `>` auf ganzen Millisekunden, effektiv also alle 21 ms = 79 bis 80 Symbole), einen 62-Byte-Frame einreihen: 62 Aufrufe `rand() & 0xFF`, danach die ersten 4 Bytes mit der laufenden Nummer überschrieben; standardmäßig nur im Uplink (`:27-33,62-66,102-128`).
2. Bei `tx_symbol == 0`: `mac_bs_run_scheduler` (`:131-132`).
3. `phy_bs_write_symbol` → `tx_prep` → `tx_push` (Kanal) (`:135-137`).
4. Client: vor der ersten Synchronisation `phy_ue_initial_sync` und Rest-Empfang (`:140-153`), danach `phy_ue_do_rx` und bei `rx_symbol == 2` der Client-Scheduler (`:156-162`).
5. Client-TX mit `tx_shift`-Mechanik wie in `client.c`, hier mit einem Symbol je Puffer (`:164-175`); Anpassung der Timing Advance bei `tx_symbol == 29` in Subframe 0 (`:178-198`).
6. `bs->platform_rx` → `phy_bs_rx_symbol` (`:202-203`).

Weitere Eigenschaften:

- Der Client-Sendepuffer `ul_data_tx` ist ein nicht initialisiertes Stack-Array (`:79`). Im ersten Durchlauf nach der Synchronisation kopiert `platform_tx_prep` daraus `tx_shift` Samples, bevor das erste Symbol erzeugt ist (`:167`); diese Samples sind undefiniert.
- Im RA-Slot wird bei `tx_symbol == 54` der Association Request ein zweites Mal gesendet, weil der Puffer nicht neu beschrieben wird (Abschnitt 1.1).
- Die DL-BER-Zählung beginnt erst bei `global_sfn > 50` (`src/phy/phy_ue.c:292`).
- Die MCS wird in jeder Runde hart gesetzt, nicht signalisiert (`:88-99`); Broadcast bleibt bei MCS 0 (`src/mac/mac_bs.c:546,556`); der erste Client bekommt userid 2 (`src/mac/mac_bs.c:125-128`).
- `main` läuft über SNR 25…39 dB mit 100 Hz CFO und je 75 000 Subframes (`:295-300`, `src/runtime/test.h:38`). Für Vektoren ist das viel zu lang.
- Ergebnisdateien gehen nach `sim/…`; das Verzeichnis muss existieren (`:302-315`).
- BER-Haken: gesendete Kanalbytes werden in `phy_dl`/`phy_ul` kopiert (`src/phy/phy_bs.c:190-192`, `src/phy/phy_ue.c:660-662`) und beim Empfang verglichen (`src/phy/phy_ue.c:289-298`, `src/phy/phy_bs.c:349-355`).

### 6.3 Reproduzierbarkeit

`test_mac` ruft kein `srand()` auf; das tut nur `client.c:464`. Aus demselben `rand()`-Strom bedienen sich:

- Nutzdaten des Tests (`src/runtime/test_mac.c:119`),
- Füllbytes jedes Kanals (`src/mac/mac_channels.c:112-114`),
- `rachuserid` (`src/phy/phy_ue.c:465`),
- das Kanalrauschen, denn `randnf` → `randf` → `rand()` (`liquid-dsp/src/random/src/randn.c:34-46`, `liquid-dsp/include/liquid.internal.h:1822`).

`randf` ist `rand()/RAND_MAX` (`liquid-dsp/include/liquid.internal.h:1822`, `liquid-dsp/src/random/src/rand.c:34-36`), hängt also zusätzlich von `RAND_MAX` der C-Bibliothek ab. Andere Stellen der benutzten liquid-Pfade rufen `rand()` nicht auf (Suche in `ofdmframe*.c`, `modem/`, `fec_conv*.c`; einziger weiterer Treffer ist `modem_gen_rand_sym`, das HNAP nicht benutzt).

Ein Lauf ist auf derselben C-Bibliothek reproduzierbar – abgesehen von den drei Quellen undefinierten Speichers (Simulationspuffer, Kanal-FIR-Zustand, `ul_data_tx`; Abschnitte 6.1 und 6.2), die das Harness beseitigen muss. Jeder zusätzliche oder entfallende `rand()`-Aufruf verschiebt aber alles danach. Vektoren müssen deshalb in **einem** Lauf an allen Abgriffen gleichzeitig mitgeschrieben werden; man kann sie nicht stufenweise nachrechnen.

### 6.4 Abgriffe für HDL-Vektoren

| Nr. | Abgriff | Stelle im Code | Format |
|---|---|---|---|
| A1 | Slot-Zuweisungen je Subframe (BS) | `mac->dl_data_assignments`, `ul_data_assignments`, `ul_ctrl_assignments` nach `src/mac/mac_bs.c:628-630` | 10 Nibbles |
| A2 | DLCTRL roh vor CRC/Scrambling und danach | `phy->dlctrl_buf` in `src/phy/phy_bs.c:240-243` | 5 bzw. 6 Bytes |
| A3 | Kanalbytes TX je Slot (inkl. Füllung und CRC) | `chan->data` am Eingang von `phy_map_dlslot`, `phy_map_ulslot`, `phy_map_ulctrl` (`src/phy/phy_bs.c:172`, `src/phy/phy_ue.c:647,601`) | `tbs/8` Bytes + MCS, Subframe, Slot |
| A4 | Zwischenstufen TX | `enc_b`, `interleaved_b`, `repacked_b` in `src/phy/phy_bs.c:196-209` | Bytes bzw. Symbolindizes |
| A5 | Frequenzbereich TX | `txdata_f[sfn][sym][0..63]` in `phy_bs_write_symbol`/`phy_ue_write_symbol` vor dem Nullen (`src/phy/phy_bs.c:540-547`) | 64× complex float |
| A6 | Zeitbereich TX | `txbuf_time`, 68 Samples je Symbol, oder `tx_prep_buf` in `simulation_tx` | 68× complex float |
| A7 | Zeitbereich RX nach Kanal | `rxbuf` in `simulation_receive` | 68× complex float |
| A8 | Frequenzbereich RX nach Sync/Entzerrung | `X` in `_ue_rx_symbol_cb` / `_bs_rx_symbol_cb` (`src/phy/phy_ue.c:356-361`, `src/phy/phy_bs.c:451-456`) | 64× complex float |
| A9 | Soft-Bits, deinterleavt, dekodiert | `demod_buf`, `deinterleaved_b`, `chan->data` (`src/phy/phy_ue.c:275-286`, `src/phy/phy_bs.c:338-347`) | Bytes |
| A10 | Ergebnis an die MAC | CRC-Ergebnis in `mac_*_rx_channel`, Nachrichtenliste | Text |
| A11 | Zeitgrößen | `rx_offset`, `timing_advance`, `rach_timing`, `tx_shift`, Zählerstände | Text je Symbol |

Empfehlungen für das Vektor-Harness (als Kopie unter `fpga/ref`, die Originalquelle bleibt unangetastet):

1. Kurzer Lauf, zum Beispiel 4 Frames = 32 Subframes: reicht für Synchronisation, Random Access, `associate_response` über Broadcast und die ersten Datenslots.
2. Zuerst ein rauschfreier Satz: AWGN aus, `USE_GSM_MULTIPATH 0`, CFO 0. Damit lassen sich TX-Kette und RX-Kette getrennt und bitgenau prüfen. Danach Sätze mit Mehrwege, CFO und Rauschen für die Synchronisation.
3. `rxbuf` und `tx_prep_buf` vor Gebrauch nullen, ebenso den Zustand des Kanal-FIR (Abschnitt 6.1) und `ul_data_tx` (Abschnitt 6.2), sonst hängt der Anfang des Laufs vom Speicherinhalt ab.
4. Die Mitschnitte von BS und Client in getrennte Dateien schreiben.
5. Die Skalierung für Festkomma festlegen. Das Simulationssignal ist am Empfänger um `gamma` ≈ 10⁻⁴…10⁻³ kleiner als am Sender. Für HDL-Eingangsvektoren entweder den Rauschboden im Harness anheben oder mit einem festen Faktor auf den 12-Bit-Bereich skalieren und dieselbe Quantisierung wie `pluto.c` anwenden (TX ×8196 mit Abschneiden, RX /2048). Ob die Schwellen im `ofdmframesync` pegelunabhängig sind, klärt die PHY-Analyse: **OFFEN**.
6. Für jede Stufe festhalten, was „genau“ heißt: Bits und Indizes (A1–A4, A9 dekodiert, A10) müssen identisch sein; Samples (A5–A8) können gegen die Float-Referenz nur mit Toleranz verglichen werden, bitgenau erst gegen ein Festkomma-Modell.
7. Der Scheduler-Zeitpunkt in `test_mac` (bei `tx_symbol == 0` für das laufende Subframe) ist in Hardware nicht nachbildbar. Die Testbench sollte deshalb Zuweisungen und Kanalbytes **je Subframe** aus der Vektordatei einspielen; dann spielt der Zeitpunkt keine Rolle.

---

## 7. Vorschlag für den PS/PL-Schnitt

### 7.1 Grundsatz

Der Schnitt liegt auf der heutigen PHY↔MAC-Schnittstelle: **Kanalbytes und Zuweisungen** gehen von der Software in die PL, **dekodierte Kanalbytes und Ereignisse** kommen zurück. Die Software verliert alles, was mit Samples und Sample-Zeit zu tun hat. Begründung:

- Diese Schnittstelle existiert bereits als Funktionssatz (Abschnitt 2); die MAC-Quellen können weitgehend unverändert bleiben, nur `phy_bs.c`/`phy_ue.c` werden durch eine dünne Schicht ersetzt, die Register und Speicher bedient.
- Die Datenmenge ist klein: höchstens 4 Slots × 282 Bytes je 17 ms und Richtung (Abschnitt 1.3).
- Die Fristen sind im Millisekundenbereich (Abschnitt 2.6) und damit für einen Linux-Prozess mit Echtzeitpriorität erreichbar. Die heutigen 530-µs-Fristen der RX/TX-Threads entfallen.

### 7.2 Was in Software bleiben muss

| Funktion | Grund | Quelle heute |
|---|---|---|
| TAP-Gerät, Ethernet-Adresstabelle | Kernel-Schnittstelle | `src/mac/tap_dev.c`, `src/mac/mac_bs.c:284-302,650-685` |
| Fragmentierung, Reassemblierung, Queues | dynamischer Speicher, variable Längen | `src/mac/mac_fragmentation.c` |
| MAC-Nachrichten bauen und parsen | Protokolllogik, ändert sich am ehesten | `src/mac/mac_messages.c`, `src/mac/mac_channels.c` |
| Zustandsautomaten: Assoziation, MCS-Wechsel, Inaktivität | Zeitkonstanten in Subframes, Nutzerverwaltung | `src/mac/mac_bs.c:108-151,432-469`, `src/mac/mac_ue.c:61-167` |
| Scheduler BS und Client | Strategie, Halbduplex-Regeln | `src/mac/mac_bs.c:502-648`, `src/mac/mac_ue.c:181-280` |
| Kanal-CRC erzeugen samt Füllbytes | Füllung per `rand()`, CRC mit Bibliotheks-Eigenheit; die PL prüft nur | `src/mac/mac_channels.c:108-124` |
| AD9361-Steuerung: LO, Gain, FIR laden, Bandbreite | läuft über den Kernel-Treiber (SPI) | `src/platform/pluto.c:184-200,424-471` |
| AGC-Entscheidung, TX-Leistungsregel | langsam (einmal pro Frame), braucht IIO-Schreibzugriffe | `src/runtime/client.c:142-153,326-336` |
| Grobe CFO-Korrektur durch LO-Verstimmung, XO-Kalibrierung | IIO-Schreibzugriffe | `src/runtime/client.c:302-348`, `src/runtime/client-calib.c` |
| Konfiguration, Statistik, Syslog, LLDP | Betriebssystem | `src/phy/phy_config.c`, `startup_scripts/` |

### 7.3 Was in die PL kann

| Funktion | Bemerkung |
|---|---|
| Ratenwandlung 2,048 MS/s ↔ 256 kS/s | muss in die PL, weil der Pluto-Baustein im LibreSDR-Design fehlt (Abschnitt 5.3) |
| TX-Kette: FEC, Interleaver, Bit-Repack, Mapping, Piloten, IFFT, CP | Eingang: Kanalbytes + MCS je Slot |
| Präambel S0a/S0b/S1, Sync-Info-Slot (BS), Association Request (Client) | Inhalte aus Registern: `rxgain`, `txgain` bzw. `rachuserid`, `rach_try_cnt` |
| DLCTRL: BS baut es aus 10 Nibbles; Client dekodiert und wertet es selbst aus | der Client muss selbst auswerten, weil DL-Slot 0 schon 2 Symbole nach dem DLCTRL beginnt |
| RX-Kette: Präambelsuche, CFO, FFT, Kanalschätzung, Soft-Demod, Deinterleaver, Viterbi | Ausgang: Kanalbytes + CRC-Status + Messwerte |
| Empfängerkontext je Nutzer (BS) | ersetzt die `ofdmframesync`-Objekte in `user_s` |
| Rahmenzähler TX und RX, DL/UL-Versatz, Timing Advance | ersetzt `tx_shift`, `DL_UL_SHIFT_COMP_*` und die Barrieren-Synchronisation |
| PTT | aus der Symbolbelegung abgeleitet, mit einstellbarem Vor- und Nachlauf in Samples; ersetzt den GPIO-Thread |
| CRC-Prüfung der empfangenen Kanäle | als Statusbit; die Bytes gehen trotzdem unverändert an die Software |
| RSSI- und CFO-Messung | als Register für AGC und Grobabgleich |

### 7.4 Die Naht im Einzelnen

**a) Sendespeicher (PS → PL).** Speicherabbild mit Doppelpuffer nach Subframe-Parität, wie heute `txdata_f[2]`:

- BS: `[Parität 0/1][DL-Slot 0…3]`, je bis 282 Bytes, dazu ein Deskriptor `{gültig, mcs[2:0]}`. Die Länge folgt aus der MCS (Tabelle 1.3).
- Client: `[Parität 0/1][UL-Slot 0…3]` wie oben und `[Parität][ULCTRL]` mit 3 Bytes und `{gültig, Slot 0/1}`.
- Ein Blockspeicher mit Bus-Zugriff reicht bei dieser Datenmenge; ein DMA-Kanal ist nicht nötig.

**b) Zuweisungen.**

- BS: je Parität ein Register mit 10 Nibbles in der Reihenfolge des DLCTRL (Abschnitt 2.2). Die PL erzeugt daraus CRC8, Scrambling, FEC und Mapping und benutzt dieselben Werte für den eigenen Empfang (heute `ulslot_assignments`, `ulctrl_assignments`, `ul_symbol_alloc`).
- Client: die PL legt das dekodierte DLCTRL (5 Bytes, CRC-Status) und die ausgewerteten Zuweisungen in Statusregister und löst einen Interrupt aus. Das ersetzt `mac_ue_set_assignments`.

**c) Nutzertabelle (BS).** 16 Einträge `{gültig, ul_mcs[2:0]}`; die PL liest die MCS zum Dekodierzeitpunkt, wie heute `phy_bs.c:323`. Dazu ein Befehl „RACH-Kontext an userid binden“, der `mac_bs_add_new_ue` mit dem Empfängerkontext verknüpft, und „Nutzer löschen“.

**d) Empfangs-FIFO (PL → PS).** Je Kanal ein Deskriptor und die Bytes:

| Feld | Inhalt |
|---|---|
| Art | UL-Daten, ULCTRL, RACH (BS); DL-Unicast, DL-Broadcast, Sync-Info (Client) |
| Subframe, Slot | Stand des RX-Zählers |
| userid, MCS | wie dekodiert |
| Länge, CRC-Status | |
| Messwerte | RSSI, CFO, Zeitversatz in Samples (beim RACH = `timing_diff`) |

**e) Zeit- und Betriebsregister.**

| Register | Ersetzt |
|---|---|
| Betriebsart BS/Client, TX-Freigabe | getrennte Programme, `tx_active` |
| `userid`, `assoziiert`, `mcs_dl` (Client) | `phy->userid`, `mac_ue_is_associated`, `phy_ue_set_mcs_dl` |
| `rachuserid`, `rach_try_cnt` (Client) | `src/phy/phy_ue.c:463-468` |
| `rxgain`, `txgain` für Sync-Info (BS); empfangene Werte (Client) | `phy->rxgain/txgain`, `bs_rxgain/bs_txgain` |
| `timing_advance` in Samples (Client) | `tx_shift`-Rechnung in `client.c:200-227` |
| DL/UL-Versatz in Symbolen plus Feinabgleich in Samples | `DL_UL_SHIFT`, `DL_UL_SHIFT_COMP_*` |
| Symbolnummer für den Scheduler-Interrupt | `symbol==23` in `basestation.c:198` |
| PTT-Vorlauf und -Nachlauf in Samples, Polarität | `ptt_delay`, `ptt_delay_comp` |
| Zählerstände TX/RX (Subframe, Symbol), Sync-Status, `rx_offset` | `phy->common->*`, `has_synced_once` |
| Fehlerzähler: verspätete Schreibzugriffe, FIFO-Überlauf, CRC-Fehler | Monitor-Thread, `TIMECHECK` |

**f) Interrupts.** Scheduler-Takt je Subframe; Kanal empfangen; DLCTRL dekodiert (Client); RACH erkannt (BS); Sync gewonnen/verloren; Fehler.

**g) Prüfzugänge.** Ein Abgriff und eine Einspeisung für IQ-Samples bei 256 kHz (zum Beispiel über DMA) – damit lassen sich die Vektoren A6/A7 auf dem Gerät gegen die PL fahren. Dazu ein digitaler TX→RX-Rückschluss.

### 7.5 Fristen für die Software nach dem Schnitt

- **BS:** Die PL übernimmt Zuweisungen und Sendespeicher der Parität `(N+1)%2` zu einem festen Zeitpunkt vor Symbol 0 von Subframe N+1. Mit dem Interrupt bei Symbol 48 wie heute bleiben bis zu 4,25 ms abzüglich der Kodierlatenz der PL. Weil die PL-Empfangslatenz viel kleiner ist als die heutigen 43 Symbole Nachlauf, kann der Interrupt auch früher liegen; deshalb als Register.
- **Client:** Auf der Luft liegt UL-Symbol 0 von Subframe N zeitgleich mit DL-Symbol 34 von Subframe N (Abschnitt 1.2). Vom Ende des DLCTRL (Beginn DL-Symbol 2) bis dahin sind es 32 Symbole = 8,5 ms, bis zum PTT-Symbol davor 31 Symbole ≈ 8,2 ms; abzuziehen sind die Dekodierlatenz des DLCTRL in der PL, Timing Advance, PTT-Vorlauf und Kodierlatenz.
- Schreibt die Software zu spät, muss die PL den Slot leer lassen und das melden. Heute fehlt diese Rückmeldung ganz (Abschnitt 2.6).

### 7.6 Was sich gegenüber dem heutigen Verhalten bewusst ändert

- `DL_UL_SHIFT_COMP_BS/UE` werden zu einem Abgleichwert der PL-Pipeline; auf der Luft bleibt `DL_UL_SHIFT = 34`.
- Die Timing Advance enthält nicht mehr den zufälligen Pufferversatz des Clients (Abschnitt 4.4), wird also kleiner und stabil.
- PTT schaltet sample-genau statt per Software-Timer.
- Ein gemischter Betrieb (PL-Gerät gegen Original-Pluto) verlangt, dass die Luftschnittstelle exakt gleich bleibt, einschließlich der Eigenheiten aus Abschnitt 1.1 (Pilotsymbol vor dem DL-Slot, 504 statt 512 Symbole), 2.1 (CRC), 2.2 (Nibble-Reihenfolge) und 3.1.

---

## 8. Eigenheiten und Fehler der Referenz, die der Port kennen muss

| Nr. | Befund | Beleg |
|---|---|---|
| E1 | CRC8/CRC16 weichen wegen des 32-Bit-Startwerts vom Standard ab | `liquid-dsp/src/fec/src/crc.c:254,282` |
| E2 | Füllbytes eines Kanals sind `rand()`-Werte; das Byte bei `writepos` bleibt 0 | `src/mac/mac_channels.c:76-80,112-114` |
| E3 | TX-Skalierung 8196 statt 8192; Warnschwelle 4,0 liegt über dem `int16`-Bereich | `src/platform/pluto.c:219-226` |
| E4 | ULCTRL-Zuordnung hängt vom Scheduler-Zeitpunkt ab (Hardware gegen `test_mac`) | `src/mac/mac_bs.c:517-532`, `src/runtime/test_mac.c:131` |
| E5 | `associate_response` überträgt Timing Advance nur mit 8 Bit | `src/mac/mac_messages.c:90` |
| E6 | Kontrollnachricht geht verloren, wenn sie nicht mehr in den Kanal passt | `src/mac/mac_common.c:60-64` |
| E7 | Fragmentgröße unterläuft bei weniger als 3 freien Bytes; danach `malloc`/`memcpy` mit knapp 2³² Bytes | `src/mac/mac_fragmentation.c:133`, `src/mac/mac_messages.c:169-170` |
| E8 | `channel_quality` wird falsch kodiert, ist aber unbenutzt | `src/mac/mac_messages.c:194` |
| E9 | `seqNr` läuft modulo 4 trotz 3-Bit-Feld | `src/mac/mac_fragmentation.c:24,123` |
| E10 | DL-MCS: Client schaltet sofort, BS erst beim ACK | `src/mac/mac_ue.c:106-107`, `src/mac/mac_bs.c:233` |
| E11 | Keine Sperren zwischen MAC-, TX-, RX-, Slot- und TAP-Thread; verlorene Condition-Signale möglich | `src/runtime/basestation.c:198-200`, `src/phy/phy_bs.c:461-467` |
| E12 | Konfigurationsschlüssel im Code und in `config.txt` stimmen nicht überein | `src/platform/pluto.c:319-322`, `config.txt:55-57` |
| E13 | Client-Option `-f` berechnet die UL-Frequenz falsch | `src/runtime/client.c:79,382` |
| E14 | Simulationspuffer uninitialisiert | `src/platform/platform_simulation.c:124-125` |
| E15 | Ethernet-Adressvergleich mit `strncmp` | `src/mac/mac_bs.c:289,673` |
| E16 | `mac_bs_update_timingadvance` wird nie aufgerufen: keine Nachführung der Timing Advance nach der Assoziation | `src/mac/mac_bs.c:216` |
| E17 | UE-RA-Burst: Zeitpuffer bei `tx_symbol` 49 und 54 nicht beschrieben; in `test_mac` wird der Association Request doppelt gesendet | `src/phy/phy_ue.c:519-521,532-533`, `src/runtime/test_mac.c:169-172` |
| E18 | PTT fällt vor dem ULCTRL-Symbol 30 ab, wenn derselbe Client im Subframe auch UL-Slot 1 hat | `src/phy/phy_ue.c:635-636,711-712`, `src/mac/mac_ue.c:212-277` |
| E19 | Zustand des Kanal-FIR der Simulation nach `firfilt_recreate` uninitialisiert | `liquid-dsp/src/filter/src/firfilt.c:313-330` |
| E20 | `ul_data_tx` in `test_mac` uninitialisiert; erste `tx_shift` Samples des Client-Sendestroms undefiniert | `src/runtime/test_mac.c:79,167` |
| E21 | Fristenprüfung des MCS-Wechsels lässt userid 15 aus | `src/mac/mac_bs.c:434` |
| E22 | `mcs_chance_req` wird von der BS ohne Bereichsprüfung übernommen | `src/mac/mac_bs.c:154-180,274` |
| E23 | BS-Autostart ohne `-c`: `config.txt` wird nicht gelesen | `startup_scripts/S92basestation.sh:11` |
| E24 | BS-Scheduler prüft als Erstes den zweiten Nutzer, nicht den ersten | `src/mac/mac_bs.c:566,577` |
| E25 | „Alle 20 ms“ in `test_mac` ist wegen `>` auf ganzen Millisekunden effektiv alle 21 ms | `src/runtime/test_mac.c:62-66,102` |

---

## 9. Offene Punkte

1. Nibble-Reihenfolge im DLCTRL-Byte: auf x86-64/GCC bestätigt (Abschnitt 2.2); offen nur noch die Messung am ARM-Original für den Mischbetrieb.
2. Herkunft von `DL_UL_SHIFT_COMP_BS = 9` und `_UE = 8`; für die PL als Abgleichwert neu zu bestimmen.
3. Gewinn und Bitbreiten der Pluto-FIR-Stufen ×8/÷8 und des AD9361-FIR; Pegel der RX-Samples nach der Dezimation.
4. Ob die Pluto-Firmware 0.31 dieselben ×8-Koeffizienten benutzt wie der gelesene ADI-HDL-Stand.
5. Pegelabhängigkeit der Synchronisationsschwellen (für die Skalierung der RX-Vektoren).
6. Amplitude des `ofdmframegen`-Ausgangs, also die tatsächliche DAC-Aussteuerung bei Faktor 8196.
7. libconfig-Version der Pluto-Firmware und damit die Wirkung von `config_setting_lookup_int64` auf Werte ohne `L`-Suffix (`src/platform/pluto.c:314-320`); mit libconfig 1.7.x unkritisch (Abschnitt 5.4).
8. PTT-Pin, Datenschnittstelle (LVDS/CMOS, 1R1T/2R2T) und Taktung des AD9361 auf dem LibreSDR bei 2,048 MS/s.
9. Ob TAP- und Monitor-Thread des Clients am Gerät tatsächlich mit `SCHED_FIFO` 3 laufen (Vererbung nach POSIX-Standard, Abschnitt 4.1; nicht gemessen).
10. Zusammensetzung des Timing-Advance-Werts auf dem Pluto (Laufzeit, Pufferraster, Rest von `DL_UL_SHIFT_COMP_*`; Abschnitt 4.4).
11. Lizenzfolgen für eine HDL-Neuimplementierung (Abschnitt 5.8).

Erledigt gegenüber der ersten Fassung: CRC-Modell gegen die Bibliothek geprüft (2.1), kodierte Längen per Lauf bestätigt (1.3), Umfang von `ofdmframesync_reset_soft` belegt (2.3), Zuordnung der `RTX`/`RRX`-Positionen belegt (5.3).

---

## Verifikationsprotokoll

Adversariale Prüfung gegen den Quelltext (HNAP `8c70b68`, liquid-dsp `a255462`, libfec `b870f83`). Vollständig gelesen: `src/mac/*`, `src/platform/*`, `src/util/*`, `src/phy/*`, `src/runtime/basestation.c`, `client.c`, `test_mac.c`, `test.h`, `startup_scripts/*`, `CMakeLists.txt`, `config.txt`, `config-firmware.sh`, `CmakeArmToolchain.cmake`, `README.md`, `CHANGELOG.md`; aus liquid-dsp `crc.c` (CRC8/16), `scramble.c`, `randn.c`, `rand.c`, `channel.c`, `firfilt.c` (recreate), `ofdmframesync.c` (Reset-Funktionen), `fec.c` (Längen); aus dem ADI-Kernel der Filterdatei-Parser und die Dezimations-/Interpolationsumschaltung; aus adi-hdl `projects/pluto/system_bd.tcl` und `adi_fir_filter_bd.tcl`. Nur stichprobenartig gelesen: `client-calib.c`, `test_cfo_estimation.c`.

Experimente liegen unter `fpga/scratch/05_check/` (`check.c`, `imp.c` gegen `fpga/ref/prefix` gelinkt; `filt.py`).

### Geprüft und bestätigt

- Zahlenbasis Abschnitt 1 (Samplerate, Symbol-, Subframe-, Frame-Länge, Slot-Raster DL/UL, ULCTRL bei Symbol 30/32, Sync bei 59–62 in Subframe 0).
- Halbduplex-Tabelle 1.2 gegen `dl_ul_overlap_check` und gegen den Zählerversatz der BS (RX-Start Subframe 7, Symbol 30 bzw. 21).
- TBS-Tabelle 1.3 einschließlich kodierter Längen (Lauf gegen die Bibliothek): 62/93/125/187/188/282/251 Bytes, kodiert 126/125/252/251/378/377/504; ULCTRL 3 → 8 Bytes, DLCTRL 6 → 14 Bytes.
- `LogicalChannel`-Aufbau, Ende-Marke, Füllung ab `writepos+1`, CRC16 Big-Endian.
- CRC-Sonderverhalten: Bibliothek liefert 0x23 / 0xB4D3 für `"123456789"`; Modell mit Zusatz-XOR stimmt für 200 000 Zufallsnachrichten.
- Scrambler-Maske `B4 6A 8B C5` (Lauf).
- Nibble-Zuordnung `h4` = Bits 3:0, `l4` = Bits 7:4 (Lauf auf x86-64).
- Alle Nachrichtenlayouts in 3.1 Bit für Bit gegen `mac_messages.c`; Fehler in `channel_quality`; 8-Bit-TA im `associate_response`.
- Fragmentierung (seqNr modulo 4, erster Wert 1; 57 Nutzbytes bei MCS 0; 27 Slots für 1514 Bytes), Reassemblierung, Ringpuffer-Kapazität 31.
- Prozeduren 3.4 und Scheduler-Ablauf 3.5/3.6 Zeile für Zeile.
- Thread-Tabellen 4.1 (CPU, Priorität, Zeilen), Warnschwellen 4.2, Kernel-Puffer 4/6, Barrieren-Ablauf, `tx_shift`-Mechanik, PTT-Verzögerung `(136·4 + tx_shift)/256000`.
- IIO-Konfiguration 5.2 in Reihenfolge und Werten; TX-Faktor 8196 mit Abschneiden, RX 1/2048; Gain-Grenzen und -Regeln; Monitor-Register.
- Filterdatei: 128 Taps, symmetrisch, Summen 124 472 / 127 770, Maxima 23 470 / 24 174; `coefile_int.coe`: 129 Taps, symmetrisch, Summe 131 074, Maximum 16 384.
- Kanalmodell der Simulation (Reihenfolge der Stufen, `gamma`, `nstd`, `dphi`, Startphase), `test_mac`-Schleifenreihenfolge, Compile-Definitionen, Herkunft aller `rand()`-Aufrufe, kein `srand()` in `test_mac`.
- Zeitangaben 2.6: 16 Symbole = 4,25 ms (BS), 23 bzw. 31 Symbole (Client Hardware/Simulation).

### Korrigiert

- 1.3: Zeilenangabe `fec.c:224` → `225`; „nicht durch einen Lauf bestätigt“ ersetzt durch das Ergebnis des Laufs; belegte Symbolzahlen ergänzt.
- 2.1: CRC-Modell von „ungeprüft“ auf „gegen Bibliothek geprüft“; Anzahl der `rand()`-Aufrufe je Kanal und Scrambling-Umfang ergänzt.
- 2.2: Nibble-Reihenfolge von OFFEN auf bestätigt (x86-64) mit Restvorbehalt ARM; Tabelle um Bitlagen ergänzt.
- 2.3: Umfang von `ofdmframesync_reset_soft` aus dem Code belegt statt OFFEN.
- 3.3 / E7: Die Aussage, `lchan_add_message` weise das unterlaufene Fragment ab, war falsch; vorher laufen `malloc`/`memcpy` mit knapp 2³² Bytes.
- 3.5: Die Aussage, die Suche beginne beim ersten Nutzer, präzisiert (geprüft wird zuerst der zweite).
- 4.4: „Einmal pro Frame“ präzisiert; die Erklärung der 8-Bit-TA als Deutung gekennzeichnet.
- 5.3: Zuordnung der `RTX`/`RRX`-Positionen belegt; Sperrdämpfung des ×8-Filters von „unter −90 dB ab 200 kHz“ auf den gerechneten Wert „unter −84 dB“ korrigiert; Wiederanstieg der AD9361-FIR-Antwort oberhalb 1,024 MHz ergänzt.
- 6.2: „alle 20 ms“ → effektiv alle 21 ms.
- 7.5: Client-Frist genau angegeben (32 bzw. 31 Symbole).

### Neu aufgenommen

- Nicht beschriebener Zeitpuffer im UE-RA-Burst (Symbole 49/54), in `test_mac` doppelter Association Request (1.1, E17).
- PTT-Lücke bei UL-Slot 1 plus ULCTRL-Slot 0 (4.5, E18).
- Uninitialisierter Kanal-FIR-Zustand der Simulation (6.1, E19) und uninitialisiertes `ul_data_tx` (6.2, E20).
- 4 `rand()`-Aufrufe je Kanal-Sample; Abhängigkeit von `RAND_MAX`.
- Lücken in der BS-MAC: userid 15 ohne Fristenprüfung (E21), ungeprüfte MCS aus `mcs_chance_req` (E22).
- BS-Autostart ohne Konfigurationsdatei (E23); Thread-Prioritätsvererbung im Client (4.1).
- Lizenzübersicht (5.8).

### Weiter offen

Siehe Abschnitt 9. Nicht geprüft wurden die Entwurfsvorschläge in Abschnitt 7 (sie sind Vorschläge, keine Aussagen über den Bestand) und alles, was nur am Gerät messbar ist (Pegel, FIR-Gewinn, Prioritäten zur Laufzeit, ARM-Bitfeldlage).
