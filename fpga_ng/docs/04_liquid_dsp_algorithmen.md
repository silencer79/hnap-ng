# 04 – liquid-dsp- und libfec-Algorithmen als HDL-Implementierungsvorlage

Stand: 2026-11-23. Quelle: `HNAP4PlutoSDR` mit den Submodulen `liquid-dsp` (HAMNET-Fork, Commit `a255462`) und `libfec` (HAMNET-Fork, Commit `b870f83`).

Pfad-Kürzel in allen Belegen (relativ zu `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/`):

| Kürzel | Pfad |
|---|---|
| `H/` | `src/` (HNAP-Code) |
| `L/` | `liquid-dsp/` |
| `F/` | `libfec/` |

Belege stehen als `Datei:Zeile`. Aussagen, die nicht aus dem Code, sondern aus einem eigenen Lauf gegen die gebaute Fork-Bibliothek stammen, sind mit **[gemessen]** markiert; der Generator dazu liegt unter `fpga/ref/liquid_dump/dump_liquid_ref.c`, seine Ausgaben im selben Verzeichnis. Nicht Belegtes ist als **OFFEN** markiert.

Das Dokument wurde am 2026-11-23 adversarial gegen den Quelltext nachgeprüft (unabhängige Python-Modelle und ein C-Prüfprogramm gegen `fpga/ref/prefix`, alles unter `fpga/scratch/04_verify/`). Korrekturen sind eingearbeitet; was geprüft, korrigiert und offen geblieben ist, steht im Abschnitt „Verifikationsprotokoll" am Ende. Mit **[nachgemessen]** markierte Werte stammen aus dieser zweiten Prüfung.

Durchgängige Parameter der HNAP-Standardkonfiguration (für alle Zahlenbeispiele): `nfft = M = 64`, `cp_len = 4`, `samplerate = 256000` (`H/phy/phy_config.h:36-38`), `taper_len = 0` (`H/phy/phy_ue.c:49`, `H/phy/phy_bs.c:52`), 32 Daten- und 8 Pilotträger (`H/phy/phy_config.c:122-123`).

---

## 0. Was HNAP tatsächlich aus liquid-dsp/libfec benutzt

Ermittelt per `grep` über `src/` (alle `.c`/`.h`).

### 0.1 Direkt aufgerufene Funktionen

| Gruppe | Funktion / Typ | Aufrufstellen in HNAP |
|---|---|---|
| OFDM-TX | `ofdmframegen_create(nfft, cp_len, 0, pilot_sc)` | `H/phy/phy_ue.c:49`, `H/phy/phy_bs.c:52` |
| | `ofdmframegen_reset` | `H/phy/phy_ue.c:523,541`, `H/phy/phy_bs.c:531` |
| | `ofdmframegen_write_S0a` / `_S0b` / `_S1` | `H/phy/phy_ue.c:524,527,529`, `H/phy/phy_bs.c:532,534,536` |
| | `ofdmframegen_writesymbol` | `H/phy/phy_ue.c:492,542`, `H/phy/phy_bs.c:163,540` |
| | `ofdmframegen_writesymbol_nopilot` (Fork) | `H/phy/phy_ue.c:544`, `H/phy/phy_bs.c:542` |
| | `ofdmframegen_destroy` | `H/phy/phy_ue.c:97`, `H/phy/phy_bs.c:92` |
| OFDM-RX | `ofdmframesync_create(nfft, cp_len, 0, pilot_sc, cb, phy)` | `H/phy/phy_ue.c:52`, `H/phy/phy_bs.c:572` |
| | `ofdmframesync_find_data_start` (Fork) | `H/phy/phy_ue.c:151`, `H/phy/phy_bs.c:579` |
| | `ofdmframesync_execute` | `H/phy/phy_ue.c:589`, `H/phy/phy_bs.c:585,590,592,608` |
| | `ofdmframesync_execute_nopilot` (Fork) | `H/phy/phy_ue.c:592`, `H/phy/phy_bs.c:612` |
| | `ofdmframesync_is_synced` (Fork) | `H/phy/phy_ue.c:575`, `H/phy/phy_bs.c:578` |
| | `ofdmframesync_reset` | `H/phy/phy_ue.c:429`, `H/phy/phy_bs.c:570` |
| | `ofdmframesync_reset_soft` (Fork) | `H/phy/phy_bs.c:603` |
| | `ofdmframesync_reset_msequence` (Fork) | `H/phy/phy_bs.c:607` |
| | `ofdmframesync_set_cb` (Fork) | `H/phy/phy_bs.c:437` |
| | `ofdmframesync_get_cfo` | `H/phy/phy_ue.c:164,168,419,428,590`, `H/phy/phy_bs.c:362,583,609`, `H/runtime/client.c:324`, `H/runtime/client-calib.c:110,244` |
| | `ofdmframesync_set_cfo` | `H/phy/phy_ue.c:173,430` (`H/phy/phy_bs.c:610` nur auskommentiert) |
| | `ofdmframesync_get_rssi` | `H/phy/phy_ue.c:426`, `H/runtime/client.c:326`, `H/runtime/client-calib.c:112,283` |
| | `ofdmframesync_destroy` | `H/phy/phy_ue.c:98`, `H/phy/phy_bs.c:94`, `H/mac/mac_bs.c:55` |
| Modem | `modem_create(LIQUID_MODEM_QPSK/QAM16/QAM64/QAM256)` | `H/phy/phy_common.c:47-53` |
| | `modem_modulate` | `H/phy/phy_common.c:159`, `H/phy/phy_ue.c:488`, `H/phy/phy_bs.c:159` |
| | `modem_demodulate_soft` | `H/phy/phy_common.c:182`, `H/phy/phy_ue.c:330`, `H/phy/phy_bs.c:421` |
| | `modem_get_bps` | `H/phy/phy_common.c:123,131,174` u. a. |
| | `modem_destroy` | `H/phy/phy_common.c:111` |
| FEC | `fec_create(LIQUID_FEC_CONV_V27 / _V27P34, NULL)` | `H/phy/phy_common.c:56-63` |
| | `fec_encode` | `H/phy/phy_ue.c:475,620,667`, `H/phy/phy_bs.c:146,198,248` |
| | `fec_decode_soft` | `H/phy/phy_ue.c:198,286,336`, `H/phy/phy_bs.c:347,392,428` |
| | `fec_get_enc_msg_length` | `H/phy/phy_common.c:83`, `H/phy/phy_ue.c:267,322,473,618,665`, `H/phy/phy_bs.c:144,196,246,326,379,414` |
| | `fec_get_rate`, `fec_destroy` | `H/phy/phy_common.c:124,132` bzw. `:112` |
| Interleaver | `interleaver_create(enc_size)`, `interleaver_destroy` | `H/phy/phy_common.c:84`, `:113` |
| | `interleaver_encode` | `H/phy/phy_ue.c:671`, `H/phy/phy_bs.c:203` |
| | `interleaver_decode_soft` | `H/phy/phy_ue.c:281`, `H/phy/phy_bs.c:343` |
| CRC | `crc_generate_key(LIQUID_CRC_8 / LIQUID_CRC_16, …)` | `H/mac/mac_channels.c:117,121`, `H/phy/phy_bs.c:240` |
| | `crc_validate_message` | `H/mac/mac_channels.c:132,135`, `H/phy/phy_ue.c:203` |
| Scrambler | `scramble_data` / `unscramble_data` | `H/phy/phy_bs.c:141,243`, `H/phy/phy_ue.c:201,339` |
| Bit-Hilfen | `liquid_repack_bytes(…, 8, …, bps, …)` | `H/phy/phy_ue.c:480,625,676`, `H/phy/phy_bs.c:151,209,254` |
| | `liquid_count_ones` (nur `PHY_TEST_BER`) | `H/phy/phy_ue.c:294`, `H/phy/phy_bs.c:352` |

Die Treffer `agc_desired_rssi`, `agc_rssi_filt_param`, `agc_change_threshold` sind HNAP-eigene Konfigurationsvariablen (`H/phy/phy_config.h:101-107`), **kein** liquid-`agc`-Objekt.

Nur im Simulations-Target (kein Pluto-Code, aber Teil der C-Referenz für Kanaltests) wird zusätzlich der liquid-Kanalemulator benutzt: `channel_cccf_create`, `_add_awgn`, `_add_multipath`, `_add_carrier_offset`, `_add_rayleigh_flat` (Fork-Erweiterung, siehe 1), `_execute_block` (`H/platform/platform_simulation.c:68,130,134,159,163,168,177`).

### 0.2 Indirekt (über die obigen Objekte) benutzt

`msequence` (S0/S1/Piloten), FFT (`FFT_CREATE_PLAN`/`FFT_EXECUTE`, `fft_run`), `nco_crcf` (CFO-Korrektur), `windowcf` (Eingangspuffer), `polyf_fit`/`polyf_val` (Kanal- und Pilot-Fit, dahinter `matrixf_trans`, `matrixf_mul`, `matrixf_inv`/`matrixf_gjelim`), `gray_encode`/`gray_decode`, libfec `create/init/update/chainback_viterbi27`.

**Nicht** benutzt (im PHY-/MAC-Code): `ofdmflexframe*`, `packetizer`, `qpacketmodem`, liquid-`agc`, Filter/Resampler, Reed-Solomon, alle anderen FEC-Schemata. `channel_cccf` wird nur von der Simulationsplattform benutzt (siehe 0.1).

### 0.3 MCS-Tabelle (HNAP-Zuordnung der liquid-Objekte)

`H/phy/phy_common.c:47-71`:

| MCS | Modem | FEC | bps |
|---|---|---|---|
| 0 | QPSK | `CONV_V27` (r=1/2) | 2 |
| 1 | QPSK | `CONV_V27P34` (r=3/4) | 2 |
| 2 | QAM16 | `CONV_V27` | 4 |
| 3 | QAM16 | `CONV_V27P34` | 4 |
| 4 | QAM64 | `CONV_V27` | 6 |
| 5 | QAM64 | `CONV_V27P34` | 6 |
| 6 | QAM256 | `CONV_V27` | 8 |

Steuerkanäle (DLCTRL, ULCTRL, RACH, Sync-Info) nutzen immer MCS 0 mit eigenem Decoder-Objekt `fec_ctrl` (`H/phy/phy_common.c:56`).

---

## 1. Was der HAMNET-Fork gegenüber Upstream ändert

Methode: Das Submodul ist ein flacher Klon mit genau einem Commit (`git log`: `a255462 ofdmframesync: store phase and timing during soft reset`, lukasostendorf, 2020-05-11), ein Verlaufs-Diff ist daher lokal nicht möglich. Verglichen wurde gegen einen temporär geholten Upstream-Stand `jgaeddert/liquid-dsp` Tag `v1.3.2` (der Fork meldet `LIQUID_VERSION "1.3.2"`, `L/include/liquid.h:52`).

Ergebnis für die HNAP-relevanten Module:

- **Identisch zu Upstream v1.3.2:** `src/modem/src/*`, `src/fec/src/*`, `src/sequence/src/*`, `src/nco/src/*`, `src/random/src/*` (Scrambler), `src/utility/src/*`, `src/buffer/src/*`, `src/fft/src/fft_*.c`, `src/multichannel/src/ofdmframe.common.c`. Für Modem, FEC, Interleaver, CRC, Scrambler, NCO, FFT gilt also unverändertes Upstream-Verhalten.
- **Vom Fork geändert (HNAP-spezifisch):** `src/multichannel/src/ofdmframegen.c`, `src/multichannel/src/ofdmframesync.c` und `src/channel/src/channel.c` (neue Funktion `channel_cccf_add_rayleigh_flat`, Jakes-Modell, `L/src/channel/src/channel.c:146-177` und Anwendung `:316-327`), plus die zugehörigen Deklarationen in `include/liquid.h` und `include/liquid.internal.h` (dort nur die zwei Prototypen `ofdmframesync_execute_rxsymbols_nopilot` und `ofdmframesync_rxsymbol_nopilot`). `channel.c` betrifft nur das Simulations-Target (`H/platform/platform_simulation.c:177`), nicht den PHY.
- Der Fork-Basisstand liegt etwas **nach** v1.3.2 (weitere Unterschiede in `src/filter/src/{firdecim,firdes,firfarrow,firfilt,firinterp,firpfb,resamp2}.c`, `src/framing/src/{dsssframegen,flexframesync,framegen64,framesync64,fskframesync,gmskframegen,ofdmflexframesync,qpilotsync}.c`, `src/fft/src/spgram.c`, `src/fft/src/spwaterfall.c`, `src/math/src/poly.lagrange.c`, `src/math/src/windows.c`, `src/optim/src/gradsearch.c` sowie einige Autotests); keine dieser Dateien wird von HNAP erreicht. Der exakte Upstream-Basiscommit ist **OFFEN**. **[nachgemessen]**: `diff -rq` gegen einen frischen Klon von `jgaeddert/liquid-dsp` Tag `v1.3.2` (Commit `4892ebb`) bestätigt diese Liste vollständig.

### 1.1 `ofdmframegen.c`

Einzige Änderung: neue Funktion `ofdmframegen_writesymbol_nopilot` (`L/src/multichannel/src/ofdmframegen.c:317-346`) – wie `writesymbol`, aber Pilotträger tragen Nutzdaten aus `_x[k]`.

### 1.2 `ofdmframesync.c` (alle Unterschiede)

| # | Änderung | Beleg |
|---|---|---|
| 1 | `DEBUG_OFDMFRAMESYNC` von 1 auf 0 | `L/src/multichannel/src/ofdmframesync.c:37` |
| 2 | Neue Zustandsvariablen `g_prime`, `g1_prime`, `first_pilots_received`, `last_pilot` (zusätzlich werden `phi_prime`, `p1_prime` jetzt schon in `create` initialisiert) | `:97-100`, Init `:219-227`, Reset `:367-372` |
| 3 | **Timing-Backoff abgeschaltet:** `q->backoff = 0` (Upstream: `cp_len < 2 ? cp_len : 2`) | `:237` |
| 4 | Neu: `ofdmframesync_set_cb` | `:287-293` |
| 5 | Neu: `ofdmframesync_reset_msequence`, `ofdmframesync_reset_soft` | `:384-397` |
| 6 | Neu: `ofdmframesync_is_synced` | `:404-408` |
| 7 | Neu: `ofdmframesync_find_data_start` (Suche bis `RXSYMBOLS`, liefert Sample-Index) | `:411-461` |
| 8 | Neu: `ofdmframesync_execute_nopilot`, `…_execute_rxsymbols_nopilot`, `…_rxsymbol_nopilot` | `:510-555`, `:915-952`, `:1326-1366` |
| 9 | `rxsymbol`: zusätzlich **linearer Gain-Fit über die Piloten** und Division durch den gefitteten Gain | `:1201-1202`, `:1227`, `:1251`, `:1260-1261`, `:1287-1288` |
| 10 | `rxsymbol`: NCO-Nachführung neu: Bedingung `first_pilots_received` statt `num_symbols > 0`; Korrektur `dphi/(num_symbols-last_pilot)/M*0.1` statt `1e-3*dphi`; Phasen-Wrap mit `2π` statt (fehlerhaft) `M_2_PI` | `:1293-1307` |
| 11 | `rxsymbol` setzt neu `last_pilot = num_symbols` und `first_pilots_received = 1` (das Hochzählen von `num_symbols` gab es dort schon in Upstream); die neue Funktion `rxsymbol_nopilot` zählt `num_symbols` ebenfalls hoch | `:1313-1315`, `:1359` |

Konsequenz für die HDL: Als Referenz zählt **ausschließlich der Fork**; Upstream-Dokumentation zu `ofdmframesync` (Backoff 2 Samples, PLL-artige NCO-Nachführung, kein Gain-Fit) trifft nicht zu.

### 1.3 libfec-Fork gegenüber Upstream

Auch `libfec` ist ein flacher Klon mit einem Commit (`b870f83 Fix compilation error in vtest27`, lukasostendorf, 2020-06-03). **[nachgemessen]** per `diff -rq` gegen `quiet/libfec` (Commit `9750ca0`, 2016-10-03):

- Neu: `viterbi27_neon.c`, `cpu_mode_arm.c`, `cpu_mode_x86_64.c`; angepasst: `viterbi27.c` (Dispatch), `fec.h`, `configure.in`, `makefile.in`, `CMakeLists.txt`, `vtest27.c`.
- **`viterbi27_sse2.c` wurde algorithmisch geändert:** Upstream bildet eine 5-Bit-Zweigmetrik (`_mm_srli_epi16(metric,3)`, Maske 31, `m_metric = 31 - metric`), der Fork eine **4-Bit-Zweigmetrik** (`_mm_srli_epi16(metric,4)`, Maske 15, `m_metric = 15 - metric`, `F/viterbi27_sse2.c:146-148`); außerdem ist die C-Variante von `update_viterbi27_blk_sse2` im Fork aktiv (Upstream: `#if 0`, dort Assembler `sse2bfly27.s`). Begründung im Fork-Kommentar: 5-Bit-Metriken funktionieren bei hohem Eb/N0 schlecht (`F/viterbi27_neon.c:172-175`).

Konsequenz: Ein gegen ein **Upstream**-libfec (z. B. Distributionspaket) gebauter Referenzlauf liefert bei verrauschten Eingängen andere Decoder-Entscheidungen als die HNAP-Referenz. Für Vektoren immer den Fork aus dem Submodul bauen (so macht es `fpga/ref/build_ref.sh`).

---

## 2. Gemeinsame Grundlagen

### 2.1 Subträger-Indizierung und Typen

- Typcodes: `OFDMFRAME_SCTYPE_NULL = 0`, `_PILOT = 1`, `_DATA = 2` (`L/include/liquid.h:7573-7575`).
- Index `k = 0…M-1` ist der **FFT-Bin-Index ohne fftshift**: `k = 0` ist DC, `k = 1…M/2-1` positive Frequenzen, `k = M/2…M-1` negative Frequenzen. Vorzeichenbehaftete Frequenz überall als `fx = (k > M/2) ? k - M : k` (`L/src/multichannel/src/ofdmframesync.c:1139,1168,1225,1285,1350`); der Bin `k = M/2 = 32` bekäme danach `+32` (bei HNAP ohne Bedeutung, weil NULL-Träger).
- HNAP-Standardbelegung (`H/phy/phy_config.c:108-124`): `k = 0…19` und `k = 44…63` belegt (40 Träger), `k = 20…43` NULL. Piloten bei `k = 2, 7, 12, 17` und `k = 61, 56, 51, 46`. **Der DC-Träger `k = 0` ist ein Datenträger** (Schleife beginnt bei `i = 0`, `H/phy/phy_config.c:108-109`).
- Zähler aus `ofdmframe_validate_sctype` (`L/src/multichannel/src/ofdmframe.common.c:278-308`): `M_null = 24`, `M_pilot = 8`, `M_data = 32`.

### 2.2 FFT-Konvention

- `LIQUID_FFT_FORWARD = +1`, `LIQUID_FFT_BACKWARD = -1` sind nur Richtungs-Kennungen (`L/include/liquid.h:1370-1371`).
- Interne FFT für `nfft = 64`: **nicht** die Radix-2-Routine, sondern die Mixed-Radix-Variante (Cooley-Tukey): `liquid_fft_estimate_method` liefert für Zweierpotenzen > 16 `LIQUID_FFT_METHOD_MIXED_RADIX` (`L/src/fft/src/fft_utilities.c:45-52`; der Radix-2-Zweig steht dort unter `#if 0`), `fft_estimate_mixed_radix(64)` wählt `Q = 16` (`L/src/fft/src/fft_mixed_radix.c:232`), also `P = 4`. Ablauf (`fft_mixed_radix.c:128-191`): 16 DFTs der Länge 4 (Codelet `fft_execute_dft_4`, `L/src/fft/src/fft_dft.c:238-271`), Multiplikation mit Twiddle `twiddle[i·k]`, dann 4 DFTs der Länge 16 (Codelet `fft_execute_dft_16`, `fft_dft.c:430 ff.`) mit Transposition. Twiddle `exp(j·d·2π·i/nfft)` mit `d = -1` für FORWARD, `d = +1` für BACKWARD (`fft_mixed_radix.c:103-105`; dieselbe Konvention hat `fft_radix2.c:68-70`). Damit:
  - Vorwärts: `X[k] = Σ_n x[n]·exp(-j2πkn/M)`
  - Rückwärts: `x[n] = Σ_k X[k]·exp(+j2πkn/M)`
  - **Keine Normierung in beiden Richtungen** (kein `1/M`), `fft_mixed_radix.c:128-191`. **[nachgemessen]**: Eine explizite DFT `(1/M)·Σ y[n]·exp(-j2πkn/M)` über ein von `ofdmframegen_writesymbol` erzeugtes Symbol liefert auf den Pilotträgern exakt `±g_data`.
  - Für eine float-genaue Nachbildung der Referenz-FFT (nicht für die HDL, aber für ein Software-Golden-Model) zählt die Operationsreihenfolge dieser Mixed-Radix-Zerlegung, nicht die eines Radix-2-Butterfly-Netzes.
- Ist beim Bau `fftw3.h` vorhanden und `LIQUID_FFTOVERRIDE` nicht gesetzt, werden `ofdmframegen`/`ofdmframesync` auf FFTW umgestellt (`L/include/liquid.internal.h:762-779`); FFTW hat dieselbe Vorzeichen- und (Nicht-)Normierungskonvention. `ofdmframe_init_S0/S1` benutzen immer `fft_run` der internen Implementierung (`L/src/multichannel/src/ofdmframe.common.c:94,161`).
- **OFFEN:** Ob auf dem Pluto-Zielsystem FFTW im Sysroot vorhanden war (`config-firmware.sh:57` ruft nur `./configure` auf). Betrifft nur Rundung im letzten Float-Bit, nicht die Konvention.

HDL: Xilinx-FFT-IP (`xfft`) Vorwärts = `exp(-j…)`, invers = `exp(+j…)`, passt direkt. Unskaliert wächst die Wortbreite um `log2(64) = 6` Bit; siehe Abschnitte 3.6 und 4.10.

### 2.3 `msequence` (LFSR)

Struktur und Default-Tabelle: `L/src/sequence/src/msequence.c:41-59`, Felder `{m, g, a, n, v, b}`. `msequence_create_default(m)` kopiert den Tabelleneintrag unverändert (`:121-137`).

Schritt (`msequence_advance`, `:166-177`):

```
b = parity(v & g)          // XOR aller Bits von (v AND g)
v = ((v << 1) | b) & n     // n = 2^m - 1
return b
```

`msequence_generate_symbol(ms, bps)` schiebt `bps` Bits MSB-first zusammen (`:183-193`). `msequence_reset`: `v = a` (`:196-199`).

Benutzte Generatoren:

| Zweck | m | g | a = Startwert v | Periode n | Beleg |
|---|---|---|---|---|---|
| S0 | 6 | `0x21` | `0x20` | 63 | `msequence.c:49`, `ofdmframe.common.c:50-55` |
| S1 | 7 | `0x44` | `0x40` | 127 | `msequence.c:50`, `ofdmframe.common.c:118-128` |
| Piloten | 8 | `0x8E` | `0x80` | 255 | `msequence.c:51`, `ofdmframegen.c:168`, `ofdmframesync.c:255` |

`m` für S0 ist `liquid_nextpow2(M)` begrenzt auf `[4, 8]` (`ofdmframe.common.c:50-52`); `liquid_nextpow2(64) = 6` (`L/src/math/src/math.c:135-149`). Für S1 `m + 1 = 7` (`ofdmframe.common.c:125`).

Erste Ausgabebits **[gemessen]**:

- m=6: `111111010101100110111011…`
- m=7: `100100110100111101110000…`
- m=8: `1011000111101000011111111001000010100111110101010111000001100010…` (alle 255 Bits in `fpga/ref/liquid_dump/pilot_ms8.txt`)

HDL: 6/7/8-Bit-Schieberegister mit XOR-Baum; S0/S1 besser als Konstanten-ROM (Abschnitt 3.2), nur die Pilotfolge läuft zur Laufzeit.

---

## 3. `ofdmframegen` (Sender)

### 3.1 Objektparameter

`ofdmframegen_create` (`L/src/multichannel/src/ofdmframegen.c:85-171`):

- `g_data = 1 / sqrt(M_pilot + M_data) = 1/sqrt(40) ≈ 0,158114` (`:165`).
- IFFT-Plan `X → x`, Richtung BACKWARD (`:138`).
- Pilot-LFSR `msequence_create_default(8)` (`:168`).
- Taper-Fenster `taper[i] = sin²(π/2·(i+0,5)/taper_len)` (`:151-155`); bei HNAP `taper_len = 0`, also **kein Fenster, keine Überlappung**: alle Schleifen über `taper_len` laufen null Mal (`:248-249`, `:389-392`), `postfix` wird nie benutzt. `ofdmframegen_writetail` wird von HNAP nicht aufgerufen.

### 3.2 Präambel S0 und S1

**S0** (`ofdmframe_init_S0`, `L/src/multichannel/src/ofdmframe.common.c:41-100`):

```
ms = msequence_create_default(6)
für i = 0 … M-1:
    s = msequence_generate_symbol(ms, 3) & 1      // 3 LFSR-Schritte je Träger, letztes Bit zählt (Z.64)
    wenn p[i] == NULL:      S0[i] = 0
    sonst wenn i gerade:    S0[i] = s ? +1 : -1 ; M_S0++
    sonst:                  S0[i] = 0
s0 = IFFT_unnormiert(S0)                           // Z.94
s0[n] *= 1/sqrt(M_S0)                              // Z.97-99
```

Das LFSR wird auch für NULL- und ungerade Träger weitergeschaltet (Aufruf in Z.64 steht vor der Typabfrage Z.66). Weil nur gerade Träger belegt sind, ist `s0` im Zeitbereich **M/2-periodisch**: `s0[n] = s0[n + M/2]` **[gemessen: Abweichung exakt 0]**.

**S1** (`ofdmframe_init_S1`, `:109-167`): identisch, aber `m = 7`, alle Nicht-NULL-Träger belegt (`S1[i] = s ? +1 : -1`, Z.143), Normierung `1/sqrt(M_S1)` (Z.164-166).

Werte für die HNAP-Standardbelegung **[gemessen]**, `M_S0 = 20`, `M_S1 = 40`:

```
S0[k], k = 0…19:   +1  0 -1  0 -1  0 +1  0 -1  0 +1  0 -1  0 -1  0 -1  0 -1  0
S0[k], k = 20…43:   0 (24×)
S0[k], k = 44…63:  -1  0 -1  0 +1  0 -1  0 +1  0 -1  0 -1  0 -1  0 -1  0 -1  0

S1[k], k = 0…19:   -1 -1 -1 -1 +1 +1 -1 -1 +1 +1 -1 +1 +1 -1 -1 -1 +1 +1 +1 -1
S1[k], k = 20…43:   0 (24×)
S1[k], k = 44…63:  +1 -1 +1 -1 +1 -1 +1 +1 -1 +1 -1 -1 +1 -1 -1 +1 -1 +1 -1 -1
```

Zeitbereichswerte (`s0[n]`, `s1[n]`, je 64 komplexe Float-Werte) stehen in `fpga/ref/liquid_dump/s0_s1.txt`. Kennwerte **[gemessen]**: `Σ|s0|² = Σ|s1|² = 64` (mittlere Leistung 1,0 je Sample), `max|s0| = 2,2361` (bei `n = 0`: `s0[0] = -2,236068`), `max|s1| = 1,5080`.

Schreibreihenfolge im Zeitbereich (`L/src/multichannel/src/ofdmframegen.c:237-272`), jeweils `M + cp_len = 68` Samples:

| Symbol | Formel | Inhalt bei M=64, cp=4 |
|---|---|---|
| `write_S0a` | `y[i] = s0[(i + M - 2·cp) mod M]`, `i = 0…67` (`:242-245`) | `s0[56…63], s0[0…59]` |
| `write_S0b` | `y[i] = s0[(i + M - cp) mod M]` (`:257-260`) | `s0[60…63], s0[0…63]` |
| `write_S1` | `x = s1`, dann `gensymbol`: `y = [s1[60…63], s1[0…63]]` (`:270-271`, `:384-385`) | CP + `s1` |

S0a und S0b zusammen sind also ein lückenlos periodisch fortgesetztes `s0` über 136 Samples (Periode 32 Samples), mit insgesamt `2·cp = 8` Samples Vorlauf.

HNAP-Sendefolge der Sync-Sequenz: `reset` + S0a, S0b, S1, danach ein Datensymbol mit Piloten (`H/phy/phy_bs.c:530-538`, `H/phy/phy_ue.c:522-531`).

### 3.3 Datensymbol mit Piloten (`ofdmframegen_writesymbol`)

`L/src/multichannel/src/ofdmframegen.c:279-311`:

```
für i = 0 … M-1:
    k = (i + M/2) mod M                 // Reihenfolge k = 32…63, 0…31
    NULL :  X[k] = 0
    PILOT:  X[k] = (msequence_advance(ms_pilot) ? +1 : -1) · g_data
    DATA :  X[k] = _x[k] · g_data
x = IFFT_unnormiert(X)
y = [ x[M-cp … M-1], x[0 … M-1] ]       // gensymbol, Z.384-385
```

- Eingabe `_x[k]` ist mit dem **FFT-Bin-Index** `k` adressiert (HNAP füllt `txdata_f[..][k]`, `H/phy/phy_common.c:159`).
- Reihenfolge, in der Pilotbits verbraucht werden **[gemessen]**: `k = 46, 51, 56, 61, 2, 7, 12, 17` – 8 LFSR-Bits je Pilotsymbol.
- Direkt nach `ofdmframegen_reset` (LFSR auf `0x80`) lauten die Pilotwerte daher (Bits `1,0,1,1,0,0,0,1`): `k=46:+1, 51:-1, 56:+1, 61:+1, 2:-1, 7:-1, 12:-1, 17:+1`, jeweils mal `g_data`.
- `ofdmframegen_reset` setzt nur das Pilot-LFSR zurück (und den bei HNAP leeren `postfix`), `:214-222`.

Wann HNAP das LFSR zurücksetzt:

- **BS-TX (Downlink):** nur einmal je Frame vor S0a (`H/phy/phy_bs.c:531`); danach läuft die Pilotfolge über alle Pilotsymbole der 8 Subframes weiter (Periode 255 Bits, 8 Bits je Pilotsymbol).
- **UE-TX (Uplink):** vor **jedem** Pilotsymbol (`H/phy/phy_ue.c:541`) und vor der RACH-Präambel (`H/phy/phy_ue.c:523`) – im Uplink trägt jedes Pilotsymbol dieselben 8 Pilotwerte.

### 3.4 Datensymbol ohne Piloten (`ofdmframegen_writesymbol_nopilot`)

`L/src/multichannel/src/ofdmframegen.c:317-346`: wie 3.3, aber PILOT-Träger werden wie DATA behandelt (`X[k] = _x[k]·g_data`), das LFSR wird **nicht** weitergeschaltet. Alle 40 Träger tragen Nutzsymbole.

### 3.5 Pegel

- Mittlere Leistung je Zeitsample bei Einheitsleistung der Konstellation und 40 belegten Trägern: `Σ_k |X[k]|² = 40 · g_data² = 1,0` (unnormierte IFFT) **[gemessen: 1,000000]**.
- Theoretischer Spitzenwert eines Datensymbols: `Σ_k |X[k]| = sqrt(40)·|c|max`; QPSK 6,32, 256-QAM-Ecke (`|c| = 15·sqrt(2)/sqrt(170) = 1,627`) 10,29.
- HNAP wandelt mit `int16 = 8196,0 · x` (sic, nicht 8192) und warnt bei `|Re|` oder `|Im| ≥ 4` (`H/platform/pluto.c:219-224`).

### 3.6 HDL-Umsetzung Sender

| Teil | Vorschlag |
|---|---|
| S0a/S0b/S1 | Zeitbereichs-ROM: `s0` 32 Einträge (Periode M/2) und `s1` 64 Einträge, komplex je 16 Bit (Q2.13 deckt ±4 ab; `max|s0| = 2,236`). Adressierung nach Tabelle 3.2. Kein IFFT nötig. |
| Mapping | Konstellations-ROM je Modulation (Abschnitt 5), Ausgabe in Einheiten von `α`; `g_data` und `α` in **eine** Skalierungskonstante je Modulation zusammenziehen. |
| Pilot-LFSR | 8-Bit-LFSR, Reset-Eingang, Enable genau 8× je Pilotsymbol in der Reihenfolge `k = 46,51,56,61,2,7,12,17`. Da die Bins ohnehin in Reihenfolge `k = 0…63` in die IFFT gehen, die 8 Bits vorab in ein Register ziehen. |
| IFFT | 64-Punkt, invers, unskaliert, Eingang z. B. 12 Bit (ganzzahlige Konstellationskoordinaten ±15 passen in 5 Bit; mit Skalierung 12 Bit), Ausgang 12 + 6 = 18 Bit, danach auf 16 Bit DAC-Format (AD9361: 12 Bit signifikant) runden. |
| CP | Symbol in RAM puffern, zuerst `x[60…63]`, dann `x[0…63]` ausgeben. |
| Genauigkeit | Bitgenau zur C-Referenz ist der Sender nur bis auf Rundung (Float-IFFT → `int16`-Abschneiden in `pluto.c:219`). Verifikation über Fehlerbetrag ≤ 1–2 LSB bzw. EVM, nicht über Gleichheit. |

---

## 4. `ofdmframesync` (Empfänger)

Alle Zeilenangaben in diesem Abschnitt beziehen sich, wenn nicht anders genannt, auf `L/src/multichannel/src/ofdmframesync.c`.

### 4.1 Objektzustand und Konstanten

`ofdmframesync_create` (`:144-284`):

| Größe | Wert (HNAP) | Beleg |
|---|---|---|
| `M2 = M/2` | 32 | `:167` |
| `g_data = sqrt(M)/sqrt(M_pilot+M_data)` | 1,2649 (wird im Empfangspfad nicht verwendet) | `:207` |
| `g_S0`, `g_S1` | (nicht verwendet) | `:208-209` |
| `backoff` | **0** | `:237` |
| `B[i] = exp(j·i·backoff·2π/M)` | 1 für alle `i` | `:238-241` |
| Eingangspuffer `windowcf_create(M + cp_len)` | 68 Samples | `:196` |
| `plcp_detect_thresh` | 0,35 (für `M > 44`) | `:375` |
| `plcp_sync_thresh` | 0,30 (für `M > 44`) | `:376` |
| NCO | `nco_crcf_create(LIQUID_NCO)` | `:252` |
| Pilot-LFSR | `msequence_create_default(8)` | `:255` |

`ofdmframesync_reset` (`:347-380`) setzt NCO (Phase und Frequenz auf 0), Pilot-LFSR, `timer`, `num_symbols`, `s_hat_0/1`, `phi_prime`, `p1_prime`, `first_pilots_received`, `last_pilot` auf 0, `g_prime = 1`, `g1_prime = 0`, Zustand `SEEKPLCP`. **Nicht** zurückgesetzt werden `g0`, `G`, `R` und der Fensterpuffer.

`ofdmframesync_reset_soft` (`:393-397`): nur Pilot-LFSR zurück und `first_pilots_received = 0`. `ofdmframesync_reset_msequence` (`:384-387`): nur Pilot-LFSR.

Fensterpuffer (`L/src/buffer/src/window.c:173-214`): `windowcf_read` liefert einen Zeiger `rc` auf die letzten 68 eingeschobenen Samples, `rc[0]` ältestes, `rc[67]` neuestes.

### 4.2 Sample-Schleife

Alle drei Einsprünge (`find_data_start` `:411-461`, `execute` `:463-508`, `execute_nopilot` `:510-555`) tun je Eingangssample dasselbe:

```
x = _x[i]
wenn state != SEEKPLCP:  x = x · conj(nco) ; nco.theta += nco.d_theta     // Z.421-424
windowcf_push(x)
Zustandsfunktion aufrufen
```

Unterschiede: `execute` ruft im Zustand `RXSYMBOLS` `execute_rxsymbols` (mit Piloten), `execute_nopilot` ruft `execute_rxsymbols_nopilot`, `find_data_start` kehrt im Zustand `RXSYMBOLS` mit dem aktuellen Index zurück.

Zustandsfolge: `SEEKPLCP → PLCPSHORT0 → PLCPSHORT1 → PLCPLONG → RXSYMBOLS` (`:84-90`).

### 4.3 Zustand `SEEKPLCP` – Detektion

`ofdmframesync_execute_seekplcp` (`:580-653`), wird nur **alle M = 64 Samples** ausgewertet (`:582-588`):

1. Energie / Gain (`:596-601`):
   `E = Σ_{i=cp}^{M+cp-1} |rc[i]|²` (die neuesten 64 Samples), `g = M / E`.
2. S0-Gain-Schätzung `G0a` aus `rc[cp … cp+M-1]` (`ofdmframesync_estimate_gain_S0`, `:979-1006`):
   `X = FFT(rc[cp…])`; für gerade, nicht-NULL `i`: `G[i] = X[i]·conj(S0[i])·sqrt(M_S0)/M`, sonst `G[i] = 0`.
3. Metrik (`ofdmframesync_S0_metrics`, `:955-973`):
   `s_hat = (1/M_S0) · Σ_{i = 0,2,…,M-2} G[(i+2) mod M]·conj(G[i])`, anschließend `s_hat *= g` (`:618`).
4. Zeitversatz-Schätzung: `tau_hat = arg(s_hat)·M2/(2π)` (`:620`), Wertebereich `(-16, +16]`. Vorzeichen (hergeleitet, durch die Timing-Messung in 4.8 bestätigt): Beginnt das FFT-Fenster `τ` Samples **nach** einem Periodenanfang von `s0`, ist `tau_hat = τ` (modulo 32). `roundf` (`:635`, `:743`) rundet halbe Werte von Null weg.
5. `g0 = g` wird **immer** gespeichert (`:630`) – das ist die Basis von `ofdmframesync_get_rssi`.
6. Detektion, wenn `|s_hat| > plcp_detect_thresh` (`:633`):
   `dt = round(tau_hat)`; `timer = (M + dt) mod M2`; `timer += M`; Zustand `PLCPSHORT0` (`:635-639`).

Äquivalente divisionsfreie Form (für HDL): mit `P = Σ_{i gerade} X[i+2]·S0[i+2]·conj(X[i]·S0[i])` (S0 ∈ {±1, 0}, also nur Vorzeichenwechsel) gilt

```
s_hat = P / (M · E)
Detektion  ⇔  |P| > 0,35 · M · E = 22,4 · E        ⇔  |P|² > 501,76 · E²
```

(Herleitung: `G·conj(G)`-Produkt trägt Faktor `M_S0/M²`, geteilt durch `M_S0`, mal `g = M/E`.) Von den 20 geraden belegten Trägern sind 19 Nachbarpaare ungleich 0 (inkl. Umlauf `62 → 0`), der Idealwert von `|s_hat|` ist also `19/20 = 0,95`.

Wichtig:

- In `SEEKPLCP` wird **nicht** mit dem NCO gemischt und der NCO nicht weitergeschaltet (`:421`).
- `ofdmframesync_get_rssi` = `-10·log10(g0)` = `10·log10(E/M)` (`:558-561`), also die mittlere Sampleleistung in dB relativ zu 1,0. `g0` wird nur in `SEEKPLCP` aktualisiert und behält nach der Detektion den Wert des Detektionsfensters. HNAP skaliert RX-Samples mit `int16/2048` (`H/platform/pluto.c:264`), 0 dB entspricht also Vollaussteuerung eines 12-Bit-Kanals. **[nachgemessen]** bei Einheitsleistung ohne Rauschen, je 330 Vorlauflängen: Ist vor der Präambel **Stille**, liegt `get_rssi` je nach Lage des 64-Sample-Detektionsrasters zwischen **0,0 und −6,4 dB** (das Fenster überdeckt die Präambel dann nur teilweise; weil `s_hat` auf die Fensterenergie normiert ist, löst die Detektion schon bei rund einem Viertel Überdeckung aus). Liegt vor der Präambel Signal gleicher Leistung (laufender Downlink), ergibt sich **−0,97 … +0,48 dB**. Die frühere Angabe „−0,5 … −1,0 dB" galt nur für einen Einzelfall. Der RSSI-Wert ist also um bis zu 6,4 dB nach unten verfälscht, wenn dem Sync-Signal eine Sendepause vorausgeht (im Uplink/RACH der Normalfall).

### 4.4 Zustand `PLCPSHORT0` (S0a)

`ofdmframesync_execute_S0a` (`:656-701`): `timer++; if (timer < M2) return;`. Da `timer` in 4.3 auf `((M+dt) mod M2) + M ≥ 64` gesetzt wurde, ist die Bedingung schon beim **ersten** Sample nach der Detektion erfüllt – die im Kommentar `:638` genannte Verzögerung wirkt faktisch nicht. Dann:

`timer = 0`; `G0a` neu schätzen aus `rc[cp…]`; `s_hat_0 = S0_metrics(G0a) · g0`; Zustand `PLCPSHORT1`. Kein Schwellwerttest (Fehlalarm-Prüfung ist per `#if 0` deaktiviert, `:689-699`).

### 4.5 Zustand `PLCPSHORT1` (S0b) – Feintiming und CFO

`ofdmframesync_execute_S0b` (`:704-782`), ausgewertet `M2 = 32` Samples nach S0a (`:707-710`):

1. `timer = M + cp_len - backoff = 68` (`:713`).
2. `G0b` aus `rc[cp…]`; `s_hat_1 = S0_metrics(G0b) · g0` (`:720-726`).
3. Feintiming (`:742-743`):
   `tau_prime = arg(s_hat_0 + s_hat_1)·M2/(2π)`; `timer -= round(tau_prime)`.
4. CFO-Schätzung, ML-Variante (`:766-771`):

   ```
   t0 = Σ_{i=0}^{M2-1} conj(rc[i]) · s0[i] · rc[i+M2] · conj(s0[i+M2])
   nu_hat = arg(t0) / M2                      [rad/Sample]
   ```

   Achtung: hier wird `rc[0…63]` benutzt (die **ältesten** 64 der 68 Fenstersamples, nicht ab `cp`). Wegen `s0[i] = s0[i+M2]` ist `s0[i]·conj(s0[i+M2]) = |s0[i]|²` reell; `t0` ist also eine mit `|s0[i]|²` gewichtete Autokorrelation mit Lag 32 (Schmidl-Cox-artig). Eindeutigkeitsbereich des Schätzers `|nu_hat| < π/32 rad/Sample`, bei 256 kS/s ±4 kHz. Der **tatsächliche Fangbereich der gesamten Synchronisation ist deutlich kleiner**, weil die S0-Detektion (4.3) im Frequenzbereich **ohne** vorherige CFO-Korrektur arbeitet und nur jeden zweiten Träger auswertet: **[nachgemessen]** (rauschfrei, alle 64 Rasterlagen, Stille vor der Präambel) synchronisiert der Fork zuverlässig und mit korrektem Index nur für `|CFO| ≤ 0,040 rad/Sample` (≈ ±1,63 kHz, ≈ 0,41 Trägerabstände); bei ±0,045 treten erste Fehl-Indizes auf, bei ±0,050 erste Ausfälle, ab ±0,055 scheitert rund die Hälfte der Läufe, ab ±0,095 alle. Im Fangbereich stimmt `nu_hat` rauschfrei auf besser als `4e-7 rad/Sample` (für negative Werte begrenzt durch die Rücklese-Quantisierung von `get_cfo`, siehe 4.12).
5. `nco_crcf_set_frequency(nco_rx, nu_hat)` (`:779`); Zustand `PLCPLONG`.

Die Frequenzbereichs-Variante (`g_hat` aus `G0b·conj(G0a)`, `:756-763`) wird berechnet, aber nicht verwendet (`#if 0`).

### 4.6 Zustand `PLCPLONG` (S1) – Akquisition und Kanalschätzung

`ofdmframesync_execute_S1` (`:784-874`): `timer--`, Auswertung bei `timer == 0`.

1. `num_symbols++` (zählt hier die Versuche).
2. `G = estimate_gain_S1(rc[cp…])` (`:1012-1038`): `X = FFT(rc[cp…])`; für nicht-NULL `i`: `G[i] = X[i]·conj(S1[i])·sqrt(M_S1)/M`, sonst 0.
3. Detektor (`:803-813`):
   `g_hat = (g0/M_S1) · Σ_{i=0}^{M-1} G[(i+1) mod M]·conj(G[i])` (Rotation um `exp(j·backoff·2π/M) = 1`).
4. Akquisition, wenn `|g_hat| > plcp_sync_thresh` **und** `|arg(g_hat)| < 0,1·π` (`:822`). Ein Restversatz des FFT-Fensters um `d` Samples dreht `arg(g_hat)` um `2π·d/M`; die Phasenbedingung lässt also Fensterlagen bis `|d| ≤ 3` Samples zu (`0,1π/(2π/64) = 3,2`). Ein solcher Versatz wird von der Kanalschätzung als lineare Phase mitgelernt, verschiebt aber den von `find_data_start` gelieferten Index entsprechend und führt bei `d > 0` (Fenster zu spät) wegen `backoff = 0` zu Intersymbolinterferenz. Rauschfrei tritt kein Versatz auf (4.8).

Divisionsfreie Form: mit `Q = Σ_i X[i+1]·S1[i+1]·conj(X[i]·S1[i])` und `E0 = M/g0` (Energie des Detektionsfensters aus 4.3) gilt `g_hat = Q/(M·E0)`, also `|Q| > 19,2·E0` und `|arg Q| < 0,1π`. Idealwert `|g_hat| = 39/40`.

Bei Akquisition (`:824-856`):

```
state = RXSYMBOLS ; timer = M + cp_len + backoff = 68 ; num_symbols = 0
G[i] *= M / sqrt(M_pilot + M_data)        // = 64/sqrt(40) = 10,119      (Z.830-834)
G[i] *= B[i]                              // = 1
ofdmframesync_estimate_eqgain_poly(q, 4)  // Glättung, s. 4.7            (Z.843-846)
R[i] = B[i] / G[i] = 1 / G[i]             // Entzerrerkoeffizient        (Z.852-853)
```

Skalierungs-Plausibilisierung: Ein mit `g_data` gesendetes Symbol `c` kommt nach unnormierter RX-FFT als `X[k] = M·c·h[k]/sqrt(40)` an; `G[k] = h[k]·M/sqrt(40)`, also `X[k]·R[k] = c`. **[nachgemessen]**: rauschfrei (Stille vor der Präambel, 330 Vorlauflängen) wird das erste Datensymbol mit RMS-Fehler `≤ 8,2e-7` rekonstruiert.

Für NULL-Träger ist `G[i] = 0`, `R[i]` wird in C zu `inf/NaN`; diese Bins werden später explizit auf 0 gesetzt (`:1282-1283`). HDL: `R = 0` für NULL-Träger.

Keine Akquisition: `timer = M2` (erneuter Versuch 32 Samples später, `:873`). Nach dem 16. Fehlversuch (`num_symbols == 16`) erfolgt zuerst ein vollständiges `reset` (`:865-870`, Zustand `SEEKPLCP`, `timer = 0`), **danach wird `timer` trotzdem auf `M2 = 32` gesetzt** (kein `return`/`else` vor `:873`): Die erste `SEEKPLCP`-Auswertung nach diesem Abbruch kommt daher schon nach 32 statt 64 Samples.

Der erste S1-Versuch findet `68 - round(tau_prime)` Samples nach der S0b-Auswertung statt (4.5), jeder weitere 32 Samples später; maximal also 16 Versuche über `15·32 = 480` Samples.

### 4.7 Kanalglättung per Polynom-Fit (`ofdmframesync_estimate_eqgain_poly`)

`:1105-1187`, Aufruf mit Ordnung 4 (5 Koeffizienten), `N = M_pilot + M_data = 40` Stützstellen:

1. Stützstellen in fftshift-Reihenfolge `i = 0…M-1`, `k = (i + M2) mod M`, nur nicht-NULL (`:1128-1147`): also `k = 44…63`, dann `k = 0…19`.
   `x_freq[n] = fx(k)/M` (Werte `-20/64 … -1/64, 0 … 19/64`), `y_abs[n] = |G[k]|`, `y_arg[n] = arg(G[k])`.
2. Phasen-Unwrap sequentiell über `n` (`:1155-1160`).
3. `polyf_fit` getrennt für `y_abs` und `y_arg` (`:1163-1164`).
4. Neu berechnen für alle `i` (`:1167-1173`): `freq = fx(i)/M`, `A = polyf_val(p_abs, 5, freq)`, `θ = polyf_val(p_arg, 5, freq)`, `G[i] = A·exp(jθ)` (NULL-Träger 0).

`polyf_fit` (`L/src/math/src/poly.common.c:46-91`) ist die Normalgleichung in `float`: Vandermonde-Matrix `X` (`n×k`), `p = inv(XᵀX)·Xᵀ·y`, Inverse per Gauß-Jordan mit Spaltenpivotsuche (`L/src/matrix/src/matrix.inv.c:29-123`). `polyf_val` (`poly.common.c:34-44`): `y = Σ p[i]·x^i`, aufsteigende Potenzen.

Beobachtungen **[gemessen]**:

- Konditionszahl von `XᵀX` für diese 40 Stützstellen: `≈ 1,95e6`. In `float` bleibt der Fit eines exakten Polynoms 4. Grades an den Stützstellen auf einige `1e-6` genau (**[nachgemessen]** mit Koeffizienten `1; 0,3; -0,5; 0,7; -0,2`: größter Fehler `4,1e-6`, zurückgelieferte Koeffizienten `1,000000; 0,300000; -0,500061; 0,700005; -0,198975`); ein konstantes `y = 1` liefert `p[0] = 0,9999996` und Restkoeffizienten bis `2,4e-4` **[nachgemessen]**. Die Koeffizienten selbst sind also nur auf 3–4 Stellen reproduzierbar, die Funktionswerte an den Stützstellen deutlich besser.
- Weil die Stützstellen fest sind, ist die gesamte Glättung ein **konstanter linearer Operator**: `y_glatt = H·y` mit `H = X·inv(XᵀX)·Xᵀ` (40×40, Rang 5, `max|H| = 0,47`, maximale Zeilenbetragssumme 2,45).

HDL-Umsetzung:

- Je Sync einmalig: 40× CORDIC (Vektor-Modus) für Betrag und Phase, sequentielles Unwrap, zwei Matrix-Vektor-Produkte mit der konstanten `H` (40×40 als ROM mit 18-Bit-Koeffizienten, oder 5×40 „Analyse" + 40×5 „Synthese"), 40× Kehrwert des Betrags und CORDIC (Rotations-Modus) für `R = (1/A)·exp(-jθ)`.
- Zeitbudget unkritisch: Nach S1 folgt ein ganzes Symbol (68 Samples = 265,6 µs, bei 100 MHz Takt 26 562 Takte), bevor `R` gebraucht wird. Ein einziger sequentieller MAC reicht (2 × 1600 Multiply-Add).
- Alternative: diesen Schritt in der PS (ARM) rechnen und `R[40]` per Register in die PL schreiben – das bricht aber das Ziel „PHY vollständig in der PL".
- Bitgenau zur Float-Referenz ist dieser Schritt **nicht** erreichbar (schlecht konditionierte Float-Inverse). Verifikationskriterium: Fehler von `R` relativ ≤ etwa 1e-3 bzw. EVM-Vergleich.
- Wortbreiten: `G` 18 Bit komplex mit Blockexponent (Dynamik folgt dem RX-Pegel), `|G|` 18 Bit, Phase 16 Bit (2π ≙ 2^16), `R` 18 Bit komplex mit Exponent.

### 4.8 Zustand `RXSYMBOLS` – Symboltakt

`execute_rxsymbols` (`:876-913`) und `execute_rxsymbols_nopilot` (`:915-952`):

```
timer--                                   // je Eingangssample
wenn timer == 0:
    x = rc[cp_len - backoff … +M-1] = rc[4…67]        // die neuesten 64 Samples (Z.886)
    X = FFT(x)
    rxsymbol()  bzw.  rxsymbol_nopilot()
    callback(X, p, M, userdata)           // Rückgabe != 0 → reset
    timer = M + cp_len = 68
```

Gibt der Callback einen Wert ungleich 0 zurück, wird `ofdmframesync_reset` aufgerufen und anschließend trotzdem `timer = 68` gesetzt (`:905-910`); die nächste `SEEKPLCP`-Auswertung käme dann sofort beim nächsten Sample (`timer++` ergibt 69 ≥ 64). In HNAP geben alle drei Callbacks immer 0 zurück (`H/phy/phy_ue.c:444`, `H/phy/phy_bs.c:38,518`), dieser Pfad wird also nie durchlaufen.

Zeitablauf der Zustandsmaschine in Samples (aus 4.3–4.6, `t0` = Sample, bei dem die `SEEKPLCP`-Auswertung auslöst; alle Auswertungen laufen **nach** dem Einschieben des jeweiligen Samples):

| Ereignis | Sample | Fensterinhalt für die FFT |
|---|---|---|
| Detektion (`SEEKPLCP`) | `t0` (Raster 64 seit letztem `reset`) | `t0-63 … t0` |
| S0a-Auswertung | `t0 + 1` | `t0-62 … t0+1` |
| S0b-Auswertung, CFO-Schätzung | `t0 + 33` | FFT: `t0-30 … t0+33`; CFO: `t0-34 … t0+29` |
| 1. S1-Versuch | `t1 = t0 + 33 + 68 - round(tau_prime)` | `t1-63 … t1` |
| weitere S1-Versuche | `t1 + 32·n`, `n = 1…15` | |
| Akquisition bei Sample `s` | `s` | |
| 1. Datensymbol-FFT | `s + 68` | `s+5 … s+68` |
| weitere Symbole | alle 68 Samples | |

Der NCO mischt ab `t0 + 1` (Zustand ≠ `SEEKPLCP`), bis `t0 + 33` aber mit Frequenz 0 und Phase 0 (nach `reset`), danach mit `nu_hat`.

Timing-Bezug **[gemessen, nachgemessen]**, rauschfrei, 330 verschiedene Vorlauflängen, jeweils ideal, mit CFO 0,02 rad/Sample und mit Pegel 0,25 (990 Läufe, 0 Abweichungen): `ofdmframesync_find_data_start` liefert **exakt den Index des ersten CP-Samples des Symbols nach S1**. Das erste FFT-Fenster liegt damit genau auf den 64 Nutzsamples (kein Vorhalt in den CP, da `backoff = 0`).

Detail zu `find_data_start` (`:417-460`): Der Zustand wechselt bei Sample `s` auf `RXSYMBOLS`; in der nächsten Iteration wird Sample `s+1` noch gemischt (NCO ein Schritt weiter) und in den Puffer geschoben, **dann** erst wird `s+1` zurückgegeben. Der Aufrufer speist `s+1` erneut ein. Folge: ein doppelt gezähltes Sample im Fenster (fällt bis zur ersten FFT wieder heraus, das Timing bleibt korrekt) und **ein zusätzlicher NCO-Schritt** (konstanter Phasenversatz `-d_theta`, der vom Pilot-Fit aufgefangen wird). Im Randfall „Sync genau beim letzten Sample des Puffers" (`:457-458`) entfällt beides. Die HDL muss sich für eine Variante entscheiden; der Unterschied ist eine konstante Phase von höchstens `π/32`.

### 4.9 Symbolverarbeitung mit Piloten (`ofdmframesync_rxsymbol`)

`:1190-1322`:

1. Entzerrung: `X[i] *= R[i]` für alle `i` (`:1194-1195`).
2. Pilotauswertung in fftshift-Reihenfolge (`k = 46, 51, 56, 61, 2, 7, 12, 17`), `:1207-1232`:
   - `pilot = msequence_advance(ms_pilot) ? +1 : -1`
   - `x[n] = fx(k)` → `-18, -13, -8, -3, 2, 7, 12, 17` (**nicht** durch `M` geteilt, anders als in 4.7)
   - `y_phase[n] = arg(X[k]·conj(pilot))`
   - `y_gain[n] = |X[k]|`
3. Phasen-Unwrap sequentiell über `n = 1…7` (`:1240-1245`).
4. Zwei lineare Least-Squares-Fits (`:1248-1251`): `p_phase[0..1]` (Offset, Steigung je Träger), `p_gain[0..1]`.
5. Glättung nur der Phasen-**Steigung** (`:1254-1256`): `p_phase[1] = 0,3·p_phase[1] + 0,7·p1_prime`; `p1_prime = p_phase[1]`.
6. Gain-Koeffizienten ungefiltert merken (`:1260-1261`): `g_prime = p_gain[0]`, `g1_prime = p_gain[1]`.
7. Korrektur aller nicht-NULL-Träger (`:1280-1290`), mit `fx = fx(i)`:
   `θ = p_phase[0] + p_phase[1]·fx`, `g = p_gain[0] + p_gain[1]·fx`, `X[i] *= exp(-jθ)/g`; NULL-Träger `X[i] = 0`.
8. NCO-Nachführung, nur wenn `first_pilots_received` (`:1293-1307`):

   ```
   dphi = p_phase[0] - phi_prime ; auf (-π, π] gewrappt
   cfo_correction = dphi / (num_symbols - last_pilot) / M · 0,1
   nco_crcf_adjust_frequency(nco_rx, cfo_correction)
   ```
9. `phi_prime = p_phase[0]` (`:1309`); `last_pilot = num_symbols`; `num_symbols++`; `first_pilots_received = 1` (`:1313-1315`).

Geschlossene Form des linearen Fits für die festen Pilotpositionen (n = 8, `Σx = -4`, `Σx² = 1052`, Determinante `8·1052 - 16 = 8400`) – exakt nachgerechnet, deckt sich mit `polyf_fit` **[gemessen: Konstante 0,1 → p0 = 0,10000001, p1 = -2,9e-10]**:

```
p0 = Σ_n w0[n]·y[n],   w0 = [ 980, 1000, 1020, 1040, 1060, 1080, 1100, 1120 ] / 8400
p1 = Σ_n w1[n]·y[n],   w1 = [ -140, -100,  -60,  -20,   20,   60,  100,  140 ] / 8400
(Reihenfolge n ≙ k = 46, 51, 56, 61, 2, 7, 12, 17)
```

Anmerkungen zur Regelung:

- Der Divisor in Schritt 8 ist `M` statt `M + cp_len`; die CFO-Korrektur ist dadurch um den Faktor 64/68 zu klein. Mit dem Schleifenfaktor 0,1 ist das unkritisch, muss aber für Vergleichbarkeit so übernommen werden.
- `num_symbols - last_pilot` ist der Abstand (in von diesem Objekt verarbeiteten Symbolen) zum vorigen Pilotsymbol. Im Uplink-Datenslot ist er 2 (Piloten in den Slot-Symbolen 0, 2, …, 12, `H/phy/phy_config.c:126-127`, `H/phy/phy_common.c:225-228`). Im Downlink kommen 1 (DLCTRL-Symbole 0 und 1, `phy_common.c:215`), 2 (innerhalb des Pilotmusters ab Symbol `3 + 15·slot`, `phy_common.c:219-220`) und 3 (Übergang vom letzten Pilotsymbol eines Musters, z. B. 15, zum nächsten Pilot-only-Symbol 18) vor. Die Division erfolgt in `float` nach `unsigned`-Subtraktion (`:1303`).
- Bei der BS wird `first_pilots_received` am Anfang jedes Uplink-Slots durch `ofdmframesync_reset_soft` gelöscht (`H/phy/phy_bs.c:601-604`); das erste Pilotsymbol eines Slots stellt den NCO daher nie nach, sondern setzt nur `phi_prime`.
- Der Phasen-Offset `p_phase[0]` wird **nicht** gefiltert, sondern je Pilotsymbol neu geschätzt.

### 4.10 Symbolverarbeitung ohne Piloten (`ofdmframesync_rxsymbol_nopilot`)

`:1326-1366`: Entzerrung `X[i] *= R[i]`; danach dieselbe Korrektur wie in 4.9 Schritt 7, aber mit den **gespeicherten** Werten `p_phase = {phi_prime, p1_prime}`, `p_gain = {g_prime, g1_prime}`. Kein LFSR-Schritt, keine NCO-Nachführung, `num_symbols++`.

Die gemeinsame Phase wird also zwischen Pilotsymbolen **nicht extrapoliert**: Ein Rest-CFO `Δω` erzeugt im pilotlosen Symbol einen unkorrigierten Phasenfehler von `Δω·68` rad.

### 4.11 `get_cfo` / `set_cfo` und HNAP-Nutzung

- `ofdmframesync_get_cfo` = `nco_crcf_get_frequency` in rad/Sample, auf `(-π, π]` abgebildet (`:564-567`, `L/src/nco/src/nco.c:149-153`). Die Rückrechnung läuft über `float`: `d = 2π·(float)d_theta/2^32`, für `d > π` wird `2π` abgezogen. Negative Frequenzen liegen als `float` knapp unter `2π` vor (Raster dort `4,77e-7`), der zurückgelesene Wert ist deshalb auf etwa `±2,4e-7 rad/Sample` (≈ 0,01 Hz) ungenau, positive Werte nicht. Das betrifft alles, was HNAP über `get_cfo` weiterverarbeitet (`prev_cfo`, CFO-Filter, Logs), nicht den NCO selbst.
- `ofdmframesync_set_cfo` = `nco_crcf_set_frequency` (`:570-573`).
- UE: Vor der Sync-Sequenz wird die bisherige (pilotgestützte) CFO gemerkt, `reset`, CFO auf 0 (`H/phy/phy_ue.c:426-430`); nach neuer Sync wird `cfo_filt = (1-a)·prev_cfo + a·new_cfo` mit `a = coarse_cfo_filt_param = 0,8` gesetzt (`H/phy/phy_ue.c:168-173`, `H/phy/phy_config.h:53`). Beim allerersten Sync wird die grobe Schätzung unverändert benutzt (`H/phy/phy_ue.c:157-166`).
- Die RSSI-Glättung `rssi = (1-α)·rssi + α·get_rssi` (`H/phy/phy_ue.c:426`) liegt in HNAP, nicht in liquid.

### 4.12 NCO (`nco_crcf`)

`L/src/nco/src/nco.c`:

- Zustand: `uint32_t theta`, `uint32_t d_theta` (2^32 ≙ 2π), Sinustabelle `sintab[i] = sin(2π·i/1024)`, 1024 Einträge (`:38-47`, `:62-64`).
- Tabellenindex: `((theta + (1<<21)) >> 22) & 0x3ff` (gerundet auf 10 Bit, `:359-363`); `cos` = Index + 256 (`:170-180`).
- `mix_down`: `y = x · conj(cos + j·sin)` (`:251-261`); `step`: `theta += d_theta` (`:137-140`).
- Umrechnung rad → 32 Bit (`nco_constrain`, `:343-356`): `p = θ·0,159154943…` (als `float`), `fpart = p - (long)p`, negativ → `+1` (Ergebnis wieder auf `float` gerundet), Ergebnis `(uint32_t)(fpart · 0xffffffff)`. Die Konstante `0xffffffff` wird dabei nach `float` gewandelt und ist dann exakt `2^32` (nicht `2^32 - 1`); das Produkt wird zur Null hin abgeschnitten.
- `set_frequency`: `d_theta = constrain(f)`; `adjust_frequency`: `d_theta += constrain(df)` (`:109-120`).

Eigenheit **[nachgemessen]** (`constrain` nachgebaut und über die Phase nach `2^20` Schritten gegen die Bibliothek bestätigt): Negative Werte werden als `fpart = 1 - |p|` in `float` dargestellt und verlieren Auflösung (24-Bit-Mantisse knapp unter 1,0 ≙ Raster von **256 LSB** der 32-Bit-Phase = `3,745e-7 rad/Sample` ≈ 0,0153 Hz bei 256 kS/s); positive Werte werden mit voller Auflösung abgeschnitten.

| Aufruf | Inkrement von `d_theta` | effektiv [rad/Sample] | `get_frequency` liest |
|---|---|---|---|
| `adjust_frequency(+1e-6)` | `+683` | `+9,9917e-7` | `+9,9917e-7` |
| `adjust_frequency(-1e-6)` | `-768` (`0xfffffd00`) | `-1,1235e-6` | `-1,2557e-6` |
| `adjust_frequency(+1e-7)` | `+68` | `+9,948e-8` | `+9,948e-8` |
| `adjust_frequency(-1e-7)` | `0` | `0` | `0` |
| `adjust_frequency(+1e-8)` | `+6` | `+8,78e-9` | `+8,78e-9` |
| `adjust_frequency(-1e-8)` | `0` | `0` | `0` |
| `set_frequency(+0,01)` | `0x00684dc4` | `+9,999999e-3` | `+9,999999e-3` |
| `set_frequency(-0,01)` | `0xff97b200` | `-1,000009e-2` | `-1,000005e-2` |

(Die frühere Angabe „`adjust_frequency(-1e-6)` ergibt effektiv `-1,2557e-6`" und „`set_frequency(-0,01)` liefert `-0,010000054`" waren **Rücklesewerte** von `get_frequency`, nicht die wirksame NCO-Frequenz; siehe 4.11.)

Folgen:

- **Totzone für kleine negative Korrekturen:** Für `-2^-25·2π ≈ -1,87e-7 rad/Sample ≤ df < 0` rundet `fpart` auf exakt `1,0f`; das Produkt ist dann `2^32` und die Wandlung nach `uint32_t` liegt außerhalb des Wertebereichs (in C undefiniertes Verhalten). Auf x86-64 ergibt sich `0` **[nachgemessen]**; auf ARMv7 ist bei sättigender Wandlung `0xffffffff` (= −1 LSB) zu erwarten – **OFFEN**, auf dem Ziel nicht gemessen. In beiden Fällen geht die Korrektur praktisch verloren, während gleich große positive Korrekturen wirken. Mit `cfo_correction = dphi/Δ/64·0,1` (4.9) entspricht die Totzone bei `Δ = 2` Phasenänderungen `-2,4e-4 rad < dphi < 0`.
- Die Nachführung ist damit leicht unsymmetrisch (positiv fein, negativ in 256-LSB-Stufen mit Rundung zum nächsten Rasterpunkt). Das ist ein Float-Artefakt der Referenz und sollte in der HDL **nicht** nachgebildet werden; im Vergleich HDL ↔ Referenz ist für `d_theta` eine Toleranz von ±256 LSB je negativer Korrektur einzuplanen (bzw. der Referenz-NCO-Zustand als Stimulus zu übernehmen).

HDL: Der NCO ist bereits Festkomma und direkt übertragbar: 32-Bit-Phasenakkumulator, 1024×16-Bit-Sinus-ROM (oder Viertelwelle), ein komplexer Multiplizierer (2–4 DSP48). CFO-Werte als vorzeichenbehaftete 32-Bit-Zahl in Einheiten `2π/2^32`.

### 4.13 Festkomma-Umsetzung des Empfängers – Übersicht

| Block | Rechenkern | Wortbreiten (Vorschlag) | Bitgenau zur Referenz? |
|---|---|---|---|
| Eingang | AD9361 12 Bit I/Q | Q1.11 (entspricht `/2048`) | ja (Definition) |
| NCO-Mischer | 32-Bit-Phase, 1024er LUT, komplexe Multiplikation | LUT 16 Bit, Ausgang 16 Bit | bis auf LUT-Quantisierung |
| Fensterpuffer | 68 Samples Schieberegister/RAM | 2×16 Bit | ja |
| Energie `E` | gleitende Summe `|x|²` über 64 Samples | 16×16 → 32 Bit + 6 Bit | bis auf Rundung |
| FFT 64 | unskaliert, vorwärts | Eingang 16 Bit, Ausgang 22 Bit | bis auf Rundung |
| S0-Metrik `P` | 19 komplexe Produkte + Summe, alle 64 Samples | 44 Bit + 5 Bit Akku, danach normieren | Entscheidung ja (bis auf Schwellennähe) |
| Schwellwert | `|P|²` gegen `501,76·E²` oder CORDIC-Betrag gegen `22,4·E` | – | – |
| `tau_hat`, `tau_prime` | CORDIC-`arg`, mal `M2/(2π)`, runden | Phase 16 Bit | Rundungsgrenzen können ±1 Sample abweichen |
| CFO `t0` | 32 gewichtete Produkte `|s0[i]|²·conj(rc[i])·rc[i+32]`, CORDIC-`arg`, `/32` | Gewichte 16 Bit (ROM, 32 Werte) | nein (Toleranz) |
| S1-Metrik `Q` | 39 Produkte, Betrag und Phase | wie S0 | Entscheidung ja |
| Kanalglättung | s. 4.7 | 18 Bit | nein (Toleranz) |
| Entzerrung `X·R` | 40 komplexe Multiplikationen je Symbol | 18×18 | Toleranz |
| Pilot-Fit | 8× CORDIC (Betrag, Phase), Unwrap, 4 Skalarprodukte mit konstanten Gewichten | Phase 16 Bit, Gain Q2.14 | Toleranz |
| Phasen-/Gain-Korrektur | `θ` inkrementell (`θ += p1` je Träger), CORDIC-Rotation, Division durch `g` | `1/g` per Newton oder LUT (g ≈ 1) | Toleranz |
| CFO-Regler | `dphi · 0,1 / (Δsym · 64)` → 32-Bit-Addition auf `d_theta` | `Δsym` ∈ kleiner Wertebereich → Konstantentabelle | Toleranz (s. 4.12) |

Alle „Toleranz"-Blöcke rechnen in der Referenz in `float` mit `cargf`/`cabsf`/`cosf`/`sinf`; die HDL-Verifikation muss dort mit Fehlerschranken (Phase ≤ ca. 1e-3 rad, Betrag ≤ ca. 1e-3 relativ) arbeiten, bitgenaue Gleichheit ist erst ab den Soft-Bits (mit ±1-LSB-Toleranz) bzw. ab den decodierten Bytes sinnvoll.

Ressourcenabschätzung grob: 1 FFT-Kern (für RX-Daten und Sync zeitgeteilt nutzbar, da die Sync-FFTs nur alle 64 bzw. 32 Samples laufen), 1–2 CORDIC-Kerne im Zeitmultiplex, < 20 DSP48 – unkritisch für den XC7Z020 (220 DSP48, 140 BRAM36).

---

## 5. Modem

Quellen: `L/src/modem/src/modem_qpsk.c`, `modem_qam.c`, `modem_common.c`, `modem_utilities.c`.

### 5.1 Bit-zu-Symbol-Packung (HNAP)

`liquid_repack_bytes(in, 8, n, out, bps, …)` (`L/src/utility/src/pack_bytes.c:270-339`): Der Bytestrom wird **MSB-first** als Bitstrom gelesen und in Gruppen von `bps` Bits zerlegt; das zuerst gelesene Bit wird das **MSB** des Symbolindex (`s_out <<= 1; s_out |= bit`, `:305-316`). Ein unvollständiges letztes Symbol wird rechts mit Nullen aufgefüllt (`:332-336`).

Symbolreihenfolge im Zeit-Frequenz-Raster (`phy_mod`, `H/phy/phy_common.c:151-166`): äußere Schleife OFDM-Symbol aufsteigend, innere Schleife FFT-Bin `i = 0…63` aufsteigend (also erst `k = 0…19`, dann `k = 44…63`); belegt werden in pilotlosen Symbolen alle Nicht-NULL-Träger, in Pilotsymbolen nur DATA-Träger. Die Demodulation läuft in derselben Reihenfolge (`phy_demod_soft`, `H/phy/phy_common.c:170-190`).

### 5.2 QPSK

`modem_modulate_qpsk` (`L/src/modem/src/modem_qpsk.c:53-60`):

```
Re = (sym & 1) ? -1/√2 : +1/√2
Im = (sym & 2) ? -1/√2 : +1/√2
```

| sym (b1 b0) | Punkt |
|---|---|
| 0 (00) | (+0,7071, +0,7071) |
| 1 (01) | (−0,7071, +0,7071) |
| 2 (10) | (+0,7071, −0,7071) |
| 3 (11) | (−0,7071, −0,7071) |

Das zuerst gesendete codierte Bit ist `b1` und steuert das Vorzeichen von **Im**, das zweite (`b0`) das von **Re**.

Soft-Demodulation `modem_demodulate_soft_qpsk` (`:77-108`), `gamma = 5,8`:

```
soft[0] = clip_0..255( (int)( -2·Im·5,8·16 + 127 ) ) = clip( (int)(127 - 185,6·Im) )
soft[1] = clip_0..255( (int)( -2·Re·5,8·16 + 127 ) ) = clip( (int)(127 - 185,6·Re) )
```

`(int)` schneidet zur Null hin ab; Werte < 0 → 0, > 255 → 255. Sättigung auf 0 ab `Re`/`Im ≥ 0,679` (`127 - 185,6·x < 1`), auf 255 ab `Re`/`Im ≤ -0,690` (`127 + 185,6·|x| ≥ 255`) **[nachgemessen: `r = 0,675·(1+j)` → `{1,1}`, `0,680·(1+j)` → `{0,0}`]**; ein idealer Punkt (±0,7071) ist also gerade gesättigt. Das Modell `clip((int)(127 - 185,6·x))` in `float`-Arithmetik (Reihenfolge `((-2·x)·5,8)·16 + 127`) stimmt für 400 000 Zufallspunkte exakt mit der Bibliothek überein **[nachgemessen]**. Beispiel **[gemessen]**: `r = 0,3 + 0,1j` → `soft = {108, 71}`.

### 5.3 Rechteck-QAM (16/64/256)

`modem_create_qam` (`L/src/modem/src/modem_qam.c:30-100`): `m_i = m_q = m/2`, `M_i = M_q = 2^(m/2)`; Skalierung `alpha` (`L/include/liquid.internal.h:1325-1342`):

| Modulation | m | α | Koordinaten (Einheiten α) |
|---|---|---|---|
| QAM16 | 4 | 1/√10 = 0,316228 | ±1, ±3 |
| QAM64 | 6 | 1/√42 = 0,154303 | ±1 … ±7 |
| QAM256 | 8 | 1/√170 = 0,076697 | ±1 … ±15 |

Mittlere Symbolleistung jeweils 1.

`modem_modulate_qam` (`:103-119`):

```
s_i = sym >> m_q                    // obere Hälfte der Bits → I
s_q = sym & (2^m_q - 1)             // untere Hälfte → Q
s_i = gray_decode(s_i) ; s_q = gray_decode(s_q)
I = (2·s_i - M_i + 1)·α ; Q = (2·s_q - M_q + 1)·α
```

`gray_decode` (`L/src/modem/src/modem_utilities.c:250-268`) ist die Standard-Umkehrung von `g = b ^ (b >> 1)`: `b = g ^ (g>>1) ^ (g>>2) ^ …`. Pro Achse (Beispiel QAM16, 2 Bit): `00 → -3α`, `01 → -1α`, `11 → +1α`, `10 → +3α`. Für QAM64 (3 Bit): `000 → -7`, `001 → -5`, `011 → -3`, `010 → -1`, `110 → +1`, `111 → +3`, `101 → +5`, `100 → +7`. Vollständige Tabellen **[gemessen]** in `fpga/ref/liquid_dump/const_{4,16,64,256}.txt`; Stichprobe QAM16: `sym 0 → (-0,948683, -0,948683)`, `sym 1 → (-0,948683, -0,316228)`, `sym 2 → (-0,948683, +0,948683)`, `sym 10 → (+0,948683, +0,948683)`.

Die Modulation läuft über eine vorab berechnete Tabelle `symbol_map` (`modem_qam.c:88-91`, `modem_common.c:356-380`).

### 5.4 Soft-Demodulation QAM

Einsprung `modem_demodulate_soft` (`L/src/modem/src/modem_common.c:392-422`): QPSK → 5.2; QAM mit `m ≥ 4` → Tabellenverfahren mit `p = 4` Nachbarn (`modem_qam.c:94-95`).

**Harte Entscheidung** (`modem_demodulate_qam`, `modem_qam.c:122-144`, `modem_demodulate_linear_array_ref`, `modem_common.c:570-602`), je Achse mit `ref[k] = 2^k·α`:

```
s = 0
für i = 0 … m_achse-1:
    s <<= 1
    wenn v > 0:  s |= 1 ; v -= ref[m_achse-1-i]
    sonst:               v += ref[m_achse-1-i]        // v == 0 zählt als „negativ"
Rest = v
s = gray_encode(s) = s ^ (s >> 1)
sym = (s_i << m_q) + s_q ;  x_hat = r - (Rest_i + j·Rest_q)
```

**Soft-Bits** (`modem_demodulate_soft_table`, `modem_common.c:440-515`):

```
gamma = 1,2 · M                                  // 19,2 / 76,8 / 307,2
dmin_0[k] = dmin_1[k] = 8,0  für k = 0…bps-1
d = |r - x_hat|²                                 // Abstand zum hart entschiedenen Punkt
für k: Bit k von sym (MSB zuerst, bit = (sym >> (bps-k-1)) & 1) → dmin_bit[k] = d
für jeden der 4 Nachbarn n = tab[sym·4 + i]:
    d = |r - symbol_map[n]|²
    für k: Bit k von n → dmin_bit[k] = min(dmin_bit[k], d)
soft[k] = clip_0..255( (int)( (dmin_0[k] - dmin_1[k])·gamma·16 + 127 ) )
```

- `soft[0]` gehört zum **MSB** des Symbolindex, also zum zuerst gesendeten codierten Bit.
- Hat keiner der 4 Nachbarn in Bit `k` den Gegenwert, bleibt ein `dmin` bei 8,0 → das Soft-Bit ist voll gesättigt (0 oder 255). Das Verfahren ist also eine Max-Log-Näherung auf nur 5 Kandidatenpunkten.
- Beispiele **[gemessen]** für `r = 0,3 + 0,1j`: QAM16 → `sym = 15`, `soft = {243, 255, 165, 255}`; QAM64 → `sym = 54`, `soft = {255, 255, 120, 202, 255, 0}`; QAM256 → `sym = 220`, `soft = {255, 255, 116, 255, 255, 255, 0, 46}`.

**Nachbartabelle** (`modem_demodsoft_gentab`, `modem_common.c:606-666`): Für jedes Symbol `i` werden nacheinander 4 Mal das nächstgelegene, noch nicht eingetragene Symbol `j ≠ i` gesucht (strikt `d < dmin`, bei Gleichstand gewinnt der kleinere Index; Abstände per `cabsf` in `float`).

Eigenheit bei **QAM256**: Die Tabelle ist `unsigned char` und wird mit dem „ungültig"-Wert `M = 256` initialisiert (`:635-638`), der zu **0** abgeschnitten wird. Solange noch ein Platz den Wert 0 trägt, gilt Symbol 0 als „schon eingetragen" (`:651-654`) – **Symbol 0 erscheint daher bei QAM256 in keiner Nachbarliste** **[gemessen: 0 Vorkommen; z. B. Zeile für Symbol 1 lautet `17, 3, 16, 19` statt mit Nachbar 0]**. Bei QAM16/64 tritt das nicht auf.

Tabellen **[gemessen]** in `fpga/ref/liquid_dump/softtab_{16,64,256}.txt` (dort mit einer Kopie des Algorithmus erzeugt, nicht aus dem Modem-Objekt gelesen). **[nachgemessen]**: Ein Modell des Soft-Demappers aus diesem Abschnitt, das diese Dateien als Nachbartabelle benutzt, liefert für je 400 000 Zufallspunkte (`|Re|, |Im| ≤ 1,3`) bei QAM16/64/256 bitidentische Soft-Bits wie `modem_demodulate_soft` der Bibliothek – die Dateien entsprechen also den intern benutzten Tabellen (x86-64-Build); die ersten Zeilen: QAM16: `0: 1 4 5 3`, `1: 0 5 3 4`, `2: 3 6 7 1`; QAM64: `0: 1 8 9 3`, `1: 0 3 9 8`; QAM256: `0: 1 16 17 3`, `1: 17 3 16 19`, `2: 3 18 6 19`. Der größte Nachbarabstand beträgt in allen drei Tabellen 2 Gitterschritte (= `4α`).

### 5.5 HDL-Umsetzung Modem

- **Mapper:** ROM `2^bps` Einträge oder direkt kombinatorisch (Gray-Decode je Achse, `2·s - M + 1`), Koordinaten als kleine Ganzzahlen in Einheiten `α`; `α·g_data` als gemeinsame Konstante vor der IFFT.
- **Soft-Demapper, referenznah:** Eingang `r/α` (eine Konstantenmultiplikation je Modulation), dann liegen die Punkte auf ungeraden Ganzzahlen. Harte Entscheidung per Vergleicherkette wie oben, Nachbar-ROM (16×4, 64×4, 256×4 Einträge, 4/6/8 Bit), 5 Abstandsquadrate (10 Multiplizierer oder sequentiell), Minimum je Bit und Bitwert, Differenz, Skalierung. In Einheiten `α²` lautet der Skalierungsfaktor `α²·1,2·M·16`: QAM16 30,72, QAM64 29,257, QAM256 28,913; der Startwert 8,0 entspricht 80 / 336 / 1360 `α²`.
- **Wortbreiten:** `r/α` mit 6 Bit Ganzzahl (±31) + 8–10 Bit Nachkomma; Abstandsquadrate 24 Bit; Soft-Bit 8 Bit vorzeichenlos.
- **Genauigkeit:** Wegen `float`-Rundung und Abschneiden per `(int)` ist ±1 LSB Abweichung an Rundungsgrenzen zu erwarten. Die Nachbartabellen selbst hängen an `float`-Gleichstandsauflösung und müssen **aus der Referenz übernommen**, nicht neu hergeleitet werden.
- QPSK: zwei Konstantenmultiplikationen (`185,6`), Subtraktion, Sättigung.

---

## 6. FEC, Interleaver, CRC, Scrambler

### 6.1 Faltungscode K=7, r=1/2 (`LIQUID_FEC_CONV_V27`)

Polynome aus libfec: `V27POLYA = 0x6d`, `V27POLYB = 0x4f` (`F/fec.h:13-14`), in liquid übernommen als `fec_conv27_poly = {V27POLYA, V27POLYB}` (`L/src/fec/src/fec_conv_poly.c:32-33`); `R = 2`, `K = 7` (`L/src/fec/src/fec_conv.c:237-247`).

Encoder `fec_conv_encode` (`L/src/fec/src/fec_conv.c:79-132`):

```
sr = 0
für jedes Eingangsbyte, Bits MSB-first:
    sr = (sr << 1) | bit
    Ausgabe: parity(sr & 0x6d), dann parity(sr & 0x4f)      // MSB-first in Ausgabebytes gepackt
Tail: 6 Mal  sr = sr << 1  (Nullbits), je 2 Ausgabebits     // K-1 = 6 Schritte
Auffüllen mit Nullbits bis zur Bytegrenze
```

- Das neueste Bit steht in Bit 0 von `sr`. In der üblichen Schreibweise (neuestes Bit links) sind das die Generatoren **133 (oktal) zuerst, dann 171 (oktal)**, beide **nicht invertiert**.
- Terminierung: Null-Tail (6 Bit), Startzustand 0, Endzustand 0.
- Codierte Länge: `2·n + 2` Bytes für `n` Nutzbytes (`L/src/fec/src/fec.c:225`): `(8n + 6)·2 = 16n + 12` Bits + 4 Füllbits.
- Testvektor **[gemessen]** (`fpga/ref/liquid_dump/fec_vectors.txt`): Eingang `80 01 a5 5a ff 00 12 34` → `df 2c 00 03 ae 5a 43 d5 88 4f 19 70 03 71 4c 79 bb 00`.

### 6.2 Punktierung r=3/4 (`LIQUID_FEC_CONV_V27P34`)

Matrix (`L/src/fec/src/fec_conv_pmatrix.c:32-35`), `P = 3` (`L/src/fec/src/fec_conv_punctured.c:328-335`):

```
            p=0 p=1 p=2
Zeile r=0:   1   1   0      (Ausgang Polynom 0x6d)
Zeile r=1:   1   0   1      (Ausgang Polynom 0x4f)
```

Encoder `fec_conv_punctured_encode` (`fec_conv_punctured.c:88-158`): wie 6.1, aber ein Ausgabebit wird nur geschrieben, wenn `matrix[r·P + p] != 0`; `p = (p+1) mod 3` nach jedem Eingangsbit. Der Spaltenzähler läuft **über die Tail-Bits weiter** (`:130-145`). Gesendet wird also je 3 Eingangsbits: `A0 B0 A1 B2`.

Codierte Länge (`fec_conv_get_enc_msg_len`, `L/src/fec/src/fec.c:324-341`): `n_bits = 8n + 6`, `bits_out = n_bits + (n_bits + 2)/3` (Ganzzahldivision), auf Bytes aufgerundet. Testvektor **[gemessen]**: derselbe Eingang → 12 Bytes `dc c0 0e f6 4f 42 5d 9c 0d 12 67 a0`.

### 6.3 Blockgrößen in HNAP

`get_tbs_size` (`H/phy/phy_common.c:120-125`): `symbols = (14-7)·40 + 7·32 = 504`; `tbs = (symbols·bps - 16)·rate` Bits. `get_ulctrl_slot_size` (`:128-134`): `(32·2 - 16)·0,5 = 24` Bits. **[gemessen]**:

| MCS | Nutzbytes | codierte Bytes | codierte Bits | verfügbare Bits (504·bps) | Interleaver M × N |
|---|---|---|---|---|---|
| 0 | 62 | 126 | 1008 | 1008 | 12 × 11 |
| 1 | 93 | 125 | 1000 | 1008 | 12 × 11 |
| 2 | 125 | 252 | 2016 | 2016 | 16 × 16 |
| 3 | 187 | 251 | 2008 | 2016 | 16 × 16 |
| 4 | 188 | 378 | 3024 | 3024 | 20 × 19 |
| 5 | 282 | 377 | 3016 | 3024 | 20 × 19 |
| 6 | 251 | 504 | 4032 | 4032 | 23 × 22 |
| ULCTRL/RACH/Sync-Info | 3 | 8 | 64 | 64 (32 Träger) | – (kein Interleaver) |
| DLCTRL | 6 (5 + CRC8) | 14 | 112 | 128 (2 Symbole × 32 Träger) | – |

Steuerkanäle werden **nicht** verschachtelt (`H/phy/phy_ue.c:475-480`, `H/phy/phy_bs.c:246-254`).

Anmerkungen zur Spalte „verfügbare Bits":

- Die Zahl 504 ist die Rechengröße aus `get_tbs_size` (7 Symbole × 40 + 7 Symbole × 32). Sie trifft für **Uplink**-Datenslots exakt zu (Piloten in den Slot-Symbolen 0, 2, …, 12, `H/phy/phy_common.c:225-228`). Im **Downlink** beginnt das Pilotmuster ein Symbol **vor** dem Slot (`slot_start = 3 + 15·slot`, `phy_common.c:219-220`, Slot selbst ab Symbol `4 + 15·slot`, `H/phy/phy_bs.c:212-213`); der Slot enthält dadurch 6 Pilot- und 8 pilotlose Symbole, also `6·32 + 8·40 = 512` Ressourcenelemente. Gemappt werden trotzdem nur `ceil(8·enc_len/bps)` Symbole (`phy_bs.c:207-216`: 504/500/504/502/504/503/504 für MCS 0…6); die restlichen Träger des letzten Slot-Symbols bleiben 0. Details in `02_phy_bs.md` und `03_phy_ue.md`.
- Bei MCS 5 ist `3016/6` nicht ganzzahlig: Das 503. Symbol enthält nur 4 codierte Bits, `liquid_repack_bytes` füllt rechts mit 2 Nullbits auf (5.1).
- DLCTRL: 14 Bytes = 56 QPSK-Symbole auf die 64 DATA-Träger der Symbole 0 und 1; die letzten 8 DATA-Träger von Symbol 1 bleiben 0 (`phy_bs.c:252-257`). Der Empfänger demoduliert alle 64 (128 Soft-Bits, `H/phy/phy_ue.c:191-194`), der Decoder benutzt die ersten 108.

### 6.4 Soft-Decoder-Schnittstelle

- Soft-Bit-Format: `unsigned char`, `0` = sicher „0", `255` = sicher „1", `127` = Auslöschung (`L/include/liquid.h:1030-1032`). Ein Soft-Bit je codiertem Bit, in Sendereihenfolge.
- `fec_decode_soft` → `fec_conv_decode_soft` (`L/src/fec/src/fec_conv.c:172-187`): kopiert `8·enc_bytes` Soft-Bits, dann `fec_conv_decode` (`:190-203`):
  `init_viterbi27(vp, 0)`; `update_viterbi27_blk(vp, bits, 8n + 6)`; `chainback_viterbi27(vp, out, 8n, 0)`.
- Punktiert (`fec_conv_punctured_decode_soft`, `fec_conv_punctured.c:224-274`): Depunktierung auf `(8n + 6)·2` Soft-Bits, an punktierten Stellen `127` (`:238-250`), danach derselbe Viterbi-Aufruf.

### 6.5 Viterbi-Decoder (libfec)

Der HAMNET-Fork von libfec wählt die Implementierung zur Übersetzungszeit über `cpu_mode_*.c`: auf ARM fest `ARM_NEON` (`F/cpu_mode_arm.c:16-25`, `F/configure.in:77`), auf x86-64 fest `SSE2` (`F/cpu_mode_x86_64.c:16-25`). Dispatch in `F/viterbi27.c:10-198`.

NEON-Variante (`F/viterbi27_neon.c`, die auf dem Pluto laufende Referenz) – Algorithmus:

- 64 Zustände, Pfadmetriken **8 Bit, Modulo-Arithmetik** ohne Renormierung (`:12`, `:180-187`).
- Init: alle Metriken 63, Startzustand 0 (`:29-43`).
- Zweigtabelle: `Branchtab[j][s] = parity((2·s) & poly_j) ? 255 : 0` für `s = 0…31` (`:45-53`).
- Zweigmetrik je Schritt und `s` (`:168-178`):
  `metric = ( ((Branchtab[0][s] ^ sym0) + (Branchtab[1][s] ^ sym1) + 1) >> 1 ) >> 4` (rundender Mittelwert `vrhaddq_u8`, dann 4 Bit Rechtsschieben → **4-Bit-Zweigmetrik 0…15**), `m_metric = 15 - metric`.
- Add-Compare-Select (`:180-199`), alte Zustände `s` und `s + 32`, neue Zustände `2s` und `2s + 1`:

  ```
  m0 = old[s]    + metric    ; m1 = old[s+32] + m_metric
  m2 = old[s]    + m_metric  ; m3 = old[s+32] + metric
  dec0 = (int8)(m0 - m1) > 0 ; new[2s]   = dec0 ? m1 : m0
  dec1 = (int8)(m2 - m3) > 0 ; new[2s+1] = dec1 ? m3 : m2
  Entscheidungsbit für Zustand 2s = dec0, für 2s+1 = dec1   (64 Bit je Trellis-Schritt)
  ```
- Chainback über den gesamten Block (`:75-104`): Start bei `endstate = 0`, 6 Tail-Schritte werden übersprungen (`d += 6`), dann rückwärts
  `k = Entscheidungsbit[nbits][endstate >> 2]; endstate = (endstate >> 1) | (k << 7); data[nbits >> 3] = endstate`.

Die SSE2-Variante **des Forks** rechnet identisch (rundender Mittelwert `_mm_avg_epu8`, `>> 4`, `15 - metric`, 8-Bit-Modulo, `F/viterbi27_sse2.c:142-160`); ein auf dem x86-Host gebauter Referenzlauf verhält sich damit algorithmisch wie die NEON-Variante. Achtung: Upstream-libfec benutzt in der SSE2-Variante 5-Bit-Metriken (siehe 1.3). **[nachgemessen]**: Ein skalares C-Modell genau der oben beschriebenen Arithmetik (64 Pfadmetriken `uint8`, Init 63/0, Zweigmetrik `(((B0^s0)+(B1^s1)+1)>>1)>>4`, ACS mit `(int8)(m0-m1) > 0`, Chainback ab Entscheidungsindex `nbits+6-1` mit Endzustand 0) liefert für 420 stark verrauschte Blöcke (alle 7 MCS-Blockgrößen, r=1/2 und depunktiertes r=3/4, insgesamt rund 205 000 Restbitfehler, d. h. weit im Fehlerbereich) **bytegleiche** Ausgaben wie `fec_decode_soft` mit der SSE2-Variante des Forks. Dieses Modell (`fpga/scratch/04_verify/v3_liquid.c`, Funktion `vit_model`) ist als Golden-Model für die HDL verwendbar. Die portable Variante (`F/viterbi27_port.c:117-130`) nutzt dagegen volle 8-Bit-Zweigmetriken (Summe 0…510) und 32-Bit-Pfadmetriken und kann bei verrauschten Eingängen **andere** Entscheidungen liefern. Sie wird immer dann gewählt, wenn keine der Architektur-Weichen greift (`cpu_mode_unknown.c`), z. B. bei einem CMake-Build auf AArch64 (`CMAKE_SYSTEM_PROCESSOR` = `aarch64` passt nicht auf das Muster `arm`, `F/CMakeLists.txt:70-78`; außerdem ist der NEON-Zweig an `__arm__` gebunden, `F/viterbi27.c:31-34`). Der Pluto-Build benutzt `./configure arm …` (`config-firmware.sh:43`) und damit `viterbi27_neon.o cpu_mode_arm.o` (`F/configure.in:76-77`).

HDL-Umsetzung: Klassischer 64-Zustands-Viterbi; für Referenznähe die NEON-Arithmetik nachbilden (4-Bit-Zweigmetrik, 8-Bit-Modulo-Pfadmetrik, 32 Butterflies parallel oder seriell). Entscheidungsspeicher für den ganzen Block: maximal `(2256 + 6)·64 Bit ≈ 145 kbit` (MCS 5), also 4–5 BRAM36; Traceback über den vollen Block mit bekanntem Endzustand 0. Zeitbudget: ein Slot dauert 14 Symbole ≈ 3,7 ms; selbst vollseriell (64 Takte je Schritt) sind 2262 Schritte in 1,5 ms bei 100 MHz erledigt. Bei fehlerfreiem Eingang ist das Ergebnis unabhängig von der Metrikquantisierung bitgleich; bei Rauschen nur mit exakt nachgebildeter Arithmetik.

### 6.6 Interleaver

`L/src/fec/src/interleaver.c`. Erzeugung (`:79-94`): `n` = Blocklänge in Bytes, `depth = 4`, `M = 1 + floor(sqrt(n))`, `N = n / M`, dann `N++` solange `n ≥ M·N`.

Vorwärts (`interleaver_encode`, `:123-134`), vier Durchgänge auf dem Byte-Array:

```
1. permute(x, n, M, N)                       // ganze Bytes tauschen
2. permute_mask(x, n, M, N+2, 0x0f)          // nur die unteren 4 Bits tauschen
3. permute_mask(x, n, M, N+4, 0x55)          // Bits 6,4,2,0
4. permute_mask(x, n, M, N+8, 0x33)          // Bits 5,4,1,0
```

Ein Durchgang (`interleaver_permute`, `:192-219`; mit Maske `:254-284`):

```
m = 0 ; nn = n/3 ; n2 = n/2                  // Ganzzahldivision
für i = 0 … n2-1:
    wiederhole:
        j = m·N + nn
        m++ ; wenn m == M: nn = (nn+1) mod N ; m = 0
    solange j >= n2
    tausche x[2·j+1] ↔ x[2·i]                // mit Maske: nur die Maskenbits
```

Eigenschaften:

- Getauscht wird immer ein gerades Byte `2i` mit einem ungeraden Byte `2j+1`. Die Folge `j` durchläuft `0…n2-1` jeweils genau einmal, jeder Durchgang besteht also aus disjunkten Vertauschungen und ist **selbstinvers**.
- Bei ungeradem `n` bleibt das letzte Byte unberührt (z. B. `n = 125`: Bits 992…999 bleiben an ihrem Platz **[gemessen]**).
- Rückwärts (`interleaver_decode`, `:157-168`): dieselben vier Durchgänge in umgekehrter Reihenfolge.
- Soft-Variante (`interleaver_decode_soft`, `:174-185`; `permute_soft` `:222-250`, `permute_mask_soft` `:287-321`): identische Indexfolge, ein „Byte" sind 8 aufeinanderfolgende Soft-Bits; Maskenbit `(mask >> (7-k)) & 1` entscheidet über Soft-Bit `k` (MSB-first). **[gemessen]**: `decode_soft` ist für alle 7 Blocklängen exakt die Umkehrung von `encode` auf Bitebene.

Vollständige Bit-Permutationen für `n ∈ {126, 125, 252, 251, 378, 377, 504}` in `fpga/ref/liquid_dump/il_perm_<n>.txt` (Zeile `i`: Zielposition des Eingangsbits `i`). Stichprobe `n = 126`: `0→680, 1→1, 2→2, 3→683, 4→4, 5→685, 6→686, 7→7, 8→112, 9→473, 10→410, 11→307`.

HDL-Umsetzung: Permutations-ROM je MCS (Adressbreite 10–12 Bit; 7 Tabellen mit zusammen 16 104 Einträgen × 12 Bit ≈ 193 kbit, 6 BRAM36) oder – sparsamer – die vier Tauschdurchgänge als Zustandsmaschine auf einem Dual-Port-RAM (je Durchgang `n2` Tauschoperationen; Indexfolge `j` per Zähler `m`, `nn` wie oben, keine Multiplikation nötig, da `j` inkrementell um `N` wächst). Sender: Bit-RAM, Empfänger: 8-Bit-Soft-RAM. Bitgenau umsetzbar.

### 6.7 CRC

`L/src/fec/src/crc.c`, Polynome `CRC8_POLY = 0x07`, `CRC16_POLY = 0x8005` (`L/include/liquid.internal.h:83-84`).

`crc8_generate_key` (`:251-265`) und `crc16_generate_key` (`:279-293`):

```
key  = 0xFFFFFFFF                    // 32-Bit-Register (unsigned int, "~0")
poly = Bitspiegelung des Polynoms    // CRC8: 0xE0 ; CRC16: 0xA001
für jedes Byte b:
    key ^= b
    8 Mal:  mask = -(key & 1) ; key = (key >> 1) ^ (poly & mask)
return (~key) & 0xFF   bzw.   & 0xFFFF
```

Wichtige Abweichung vom Lehrbuch: Das Register ist **32 Bit breit** und mit lauter Einsen vorbelegt; die oberen Einsen werden während der ersten 24 (CRC8) bzw. 16 (CRC16) Schiebeschritte von oben in das Nutzregister nachgeschoben. Das Ergebnis ist deshalb **kein** Standard-CRC:

| Eingang | liquid CRC8 | Standard (reflektiert, Init FF, XorOut FF) | liquid CRC16 | Standard (reflektiert 0xA001, Init FFFF, XorOut FFFF) |
|---|---|---|---|---|
| ASCII `123456789` | `0x23` | `0x2f` | `0xb4d3` | `0xb4c8` |
| ein Byte `00` | `0xcf` | – | `0x4040` | – |

(liquid-Werte **[gemessen]**, per unabhängigem Python-Modell des obigen Pseudocodes reproduziert.)

HDL: genau das obige Schieberegister nachbauen (32-Bit-Register, Init alle Einsen, XOR des Datenbytes in die untersten 8 Bit, Polynommaske nur auf die untersten 8 bzw. 16 Bit), byteweise parallelisierbar. Bitgenau.

Einbettung in HNAP: CRC16 wird Big-Endian an das Ende des Transportblocks geschrieben (`H/mac/mac_channels.c:116-119`), CRC8 als letztes Byte (`:121-122`); DLCTRL: CRC8 über 5 Bytes, 6. Byte (`H/phy/phy_bs.c:237-240`).

### 6.8 Scrambler

`scramble_data` (`L/src/random/src/scramble.c:33-53`): byteweises XOR mit der festen, periodischen Maske `B4 6A 8B C5` (`L/include/liquid.internal.h:1830-1833`), beginnend bei Byte 0. `unscramble_data` ist dieselbe Operation (`:55-60`). Testvektor **[gemessen]**: `80 01 a5 5a ff 00 12 34` → `34 6b 2e 9f 4b 6a 99 f1`.

In HNAP wird **nur** der DLCTRL-Block (`H/phy/phy_bs.c:243`, `H/phy/phy_ue.c:201`) und der Sync-Info-Block (`H/phy/phy_bs.c:141`, `H/phy/phy_ue.c:339`) verwürfelt, und zwar auf den uncodierten Bytes nach der CRC. Datenslots, ULCTRL und RACH sind unverwürfelt.

HDL: 2-Bit-Bytezähler + XOR mit Konstanten-ROM. Bitgenau.

### 6.9 Reihenfolge der Verarbeitungskette (HNAP)

- Datenslot TX: Nutzbytes inkl. CRC16 → `fec_encode` → `interleaver_encode` → `liquid_repack_bytes(8 → bps)` → `phy_mod` (`H/phy/phy_bs.c:196-216`, `H/phy/phy_ue.c:665-689`).
- Datenslot RX: `phy_demod_soft` → `interleaver_decode_soft` → `fec_decode_soft` → CRC16-Prüfung in der MAC (`H/phy/phy_ue.c:275-286`, `H/phy/phy_bs.c:338-347`).
- Steuerkanäle: ohne Interleaver; DLCTRL/Sync-Info zusätzlich mit Scrambler vor dem Encoder.

---

## 7. Auffälligkeiten der Referenz, die die HDL-Verifikation betreffen

1. **Letztes Symbol wird nicht demoduliert.** `phy_demod_soft` bricht ab, sobald `written + bps >= num_llr` (`H/phy/phy_common.c:184-186`). Bei `num_llr = 8·enc_len` (`H/phy/phy_ue.c:267-276`, `H/phy/phy_bs.c:326-339`) bleiben die letzten `bps` (bzw. weniger) Soft-Bits des per `malloc` angelegten Puffers **uninitialisiert**. Bei geradem `enc_len` (MCS 0/2/4/6) verteilt der Deinterleaver diese undefinierten Werte mitten in das Codewort. Ein bitgenauer Vergleich der Soft-Bits ist an diesen Positionen prinzipiell unmöglich; die decodierten Bytes sind im fehlerfreien Fall in aller Regel trotzdem gleich (der Viterbi-Decoder korrigiert die wenigen Störstellen), garantiert ist das aber nicht, weil der Speicherinhalt beliebig ist.

   Betroffene Positionen **[gemessen, aus `il_perm_<n>.txt`]**:

   | MCS | demodulierte Soft-Bits | undefiniert im verschachtelten Strom | Position nach Deinterleaving (Index des codierten Bits) |
   |---|---|---|---|
   | 0 | 1006 von 1008 | 1006–1007 | 86, 559 |
   | 1 | 998 von 1000 | 998–999 | 998, 999 (letztes Byte, bleibt am Ende) |
   | 2 | 2012 von 2016 | 2012–2015 | 303, 668, 677, 1654 |
   | 3 | 2004 von 2008 | 2004–2007 | 2004–2007 |
   | 4 | 3018 von 3024 | 3018–3023 | 1514, 2405, 2435, 2470, 2495, 2924 |
   | 5 | 3012 von 3016 | 3012–3015 | 3012–3015 |
   | 6 | 4024 von 4032 | 4024–4031 | 99, 149, 1942, 2073, 2524, 3200, 3322, 3919 |

   Welche dieser Positionen der Decoder überhaupt liest **[nachgemessen, aus den Längen in 6.1/6.2]**: Bei r=1/2 benutzt der Viterbi-Decoder nur die ersten `2·(8n+6)` Soft-Bits (MCS 0: 1004, MCS 2: 2012, MCS 4: 3020, MCS 6: 4028) – alle oben genannten Positionen liegen darunter und gehen in die Decodierung ein. Bei r=3/4 werden `8n+6+⌈(8n+6)/3⌉` Soft-Bits gelesen: MCS 1 alle 1000 (die undefinierten Bits 998/999 sind die letzten beiden Tail-Codebits), MCS 5 alle 3016 (3012–3015 sind Tail-Codebits), **MCS 3 nur 2003** – dort liegen die undefinierten Bits 2004–2007 vollständig im Füllbereich und haben **keine** Wirkung.

   Derselbe Abbruch trifft auch den ULCTRL-Empfang der BS (`phy_demod_soft` mit `num_llr = 64`, `H/phy/phy_bs.c:379-388`): demoduliert werden 62 von 64 Soft-Bits. Der Decoder liest dort aber nur `2·(24+6) = 60`, die Lücke liegt also im Füllbereich und ist wirkungslos. RACH, Sync-Info und DLCTRL benutzen eigene Schleifen bzw. einen größeren Puffer und sind nicht betroffen (`phy_bs.c:419-424`, `H/phy/phy_ue.c:328-333`, `:191-194`).

   Eine HDL, die alle Symbole demoduliert, ist hier **besser** als die Referenz, weicht an diesen Stellen aber zwangsläufig von ihr ab.
2. **DC-Träger trägt Daten** (`H/phy/phy_config.c:108-109`), siehe 2.1.
3. **Nicht-Standard-CRC**, siehe 6.7.
4. **QAM256-Nachbartabelle ohne Symbol 0**, siehe 5.4.
5. **Pilotphase wird in pilotlosen Symbolen nicht extrapoliert**, siehe 4.10.
6. **NCO-Korrektur asymmetrisch quantisiert**, siehe 4.12.
7. **`find_data_start` schaltet den NCO einen Schritt zu viel**, siehe 4.8.
8. **Kein Fehlalarm-Schutz nach der S0-Detektion** (deaktivierte Prüfungen, `L/src/multichannel/src/ofdmframesync.c:689-699`, `:745-754`); erst der S1-Test verwirft, nach bis zu 16 Versuchen im 32-Sample-Raster (`:865-873`).
9. **CFO-Fangbereich nur etwa ±0,04 rad/Sample (±1,6 kHz bei 256 kS/s)**, nicht ±4 kHz, siehe 4.5.
10. **RSSI um bis zu 6,4 dB zu niedrig**, wenn vor der Präambel Stille liegt, siehe 4.3.
11. **`get_cfo` liest negative Frequenzen nur auf etwa ±2,4e-7 rad/Sample genau zurück**, siehe 4.11; **kleine negative NCO-Korrekturen gehen verloren**, siehe 4.12.
12. **libfec-Fork ≠ Upstream-libfec** (4-Bit- statt 5-Bit-Zweigmetrik in der SSE2-Variante), siehe 1.3; **portable Viterbi-Variante ≠ SIMD-Varianten**, siehe 6.5.
13. **Interne 64-Punkt-FFT ist Mixed-Radix (16 × 4), nicht Radix-2**, siehe 2.2 (nur für float-genaue Software-Modelle relevant).

---

## 8. Offene Punkte

- **OFFEN:** Exakter Upstream-Basiscommit des liquid-Forks (liegt nach Tag v1.3.2).
- **OFFEN:** FFT-Backend (FFTW oder intern) im tatsächlich ausgelieferten Pluto-Build.
- **OFFEN:** Ob die Soft-Demod-Nachbartabellen auf dem ARM-Ziel bei Gleichständen identisch zu den hier auf x86 erzeugten ausfallen (`cabsf`-Rundung); vor Übernahme ins ROM auf dem Ziel oder mit ARM-Toolchain gegenprüfen.
- **OFFEN:** Verhalten der NEON-Viterbi-Variante gegenüber SSE2 bei verrauschten Eingängen wurde nur am Quelltext verglichen (identische Arithmetik), nicht auf ARM gemessen. Gemessen ist: SSE2-Variante des Forks = skalares Modell der beschriebenen Arithmetik (6.5).
- **OFFEN:** Ergebnis von `nco_constrain` für kleine negative Argumente auf ARMv7 (Wandlung von `2^32` nach `uint32_t`: 0 wie auf x86-64 oder `0xffffffff`), siehe 4.12.
- **OFFEN:** CFO-Fangbereich, RSSI-Verfälschung und Timing-Toleranz (±3 Samples) wurden nur rauschfrei und ohne Mehrwegekanal gemessen; Verhalten bei realem SNR nicht untersucht.
- **OFFEN:** Ob der auf dem Pluto tatsächlich eingesetzte libliquid/libfec-Stand den Submodul-Commits entspricht (nur das Bauskript `config-firmware.sh` ist belegt, kein Binärstand).
- **OFFEN:** Wie mit Punkt 7.1 (undefinierte Soft-Bits) in der Verifikation umgegangen wird: Referenz patchen oder Positionen maskieren.

---

## 9. Lizenzlage der in diesem Dokument ausgewerteten Quellen

Nur Fundstellen, keine rechtliche Bewertung.

| Quelle | Lizenzangabe | Beleg |
|---|---|---|
| HNAP4PlutoSDR (`src/`) | GNU Lesser General Public License, Version 3.0 | `LICENSE:1-2`, Dateikopf z. B. `H/phy/phy_common.c:7-8` |
| liquid-dsp (HAMNET-Fork) | MIT-Lizenztext („Permission is hereby granted, free of charge …"), Copyright Joseph Gaeddert | `L/LICENSE:1-8`, Dateikopf z. B. `L/src/multichannel/src/ofdmframesync.c:1-6` |
| libfec (HAMNET-Fork) | GNU Lesser General Public License; beigelegter Lizenztext ist Version 2.1; Copyright Phil Karn, KA9Q | `F/lesser.txt:1-4`, `F/fec.h:2-3`, `F/viterbi27_neon.c:2-3`, `F/README:4` |

- Die Fork-Änderungen in `ofdmframegen.c`/`ofdmframesync.c`/`channel.c` tragen keinen eigenen Lizenzvermerk; die Dateiköpfe sind die unveränderten MIT-Köpfe von liquid-dsp (`ofdmframesync.c:1-6`).
- **OFFEN:** Welche Pflichten sich für eine HDL-Neuimplementierung ergeben, die Algorithmen und Konstanten (S0/S1-Folgen, Nachbartabellen, Viterbi-Arithmetik) aus diesen Quellen übernimmt, ist hier nicht bewertet.

---

## Verifikationsprotokoll

Adversariale Nachprüfung am 2026-11-23. Alle Quelldateien, auf die sich das Dokument stützt, wurden vollständig neu gelesen (`ofdmframe.common.c`, `ofdmframegen.c`, `ofdmframesync.c` bis Zeile 1380, `nco.c`, `msequence.c`, `window.c`, `poly.common.c`, `matrix.inv.c`, `fft_common.c`, `fft_radix2.c`, `fft_mixed_radix.c`, `fft_utilities.c`, `modem_qpsk.c`, `modem_qam.c`, `modem_common.c`, `modem_utilities.c`, `fec.c`, `fec_conv.c`, `fec_conv_punctured.c`, `fec_conv_poly.c`, `fec_conv_pmatrix.c`, `interleaver.c`, `crc.c`, `scramble.c`, `pack_bytes.c`; libfec `viterbi27.c`, `viterbi27_neon.c`, `viterbi27_sse2.c`, `viterbi27_port.c`, `cpu_mode_arm.c`, `cpu_mode_x86_64.c`, `CMakeLists.txt`; HNAP `phy_common.c/.h`, `phy_config.c/.h`, `phy_ue.c`, `phy_bs.c`, `mac_channels.c`, `pluto.c` (TX/RX-Skalierung), `config-firmware.sh`).

Prüfmittel (alle unter `fpga/scratch/04_verify/`):

| Datei | Inhalt |
|---|---|
| `v1_seq.py` | unabhängiges Python-Modell: `msequence`, S0/S1, Pilotreihenfolge, CRC8/16, Scrambler, Faltungscode r=1/2 und r=3/4 |
| `v2_il.py` | unabhängiges Bit-Modell des Interleavers, Vergleich mit `il_perm_<n>.txt`, Positionen aus 7.1 |
| `v3_liquid.c` | C-Prüfprogramm gegen `fpga/ref/prefix` (Fork, portable Variante, x86-64): Modem/Soft-Demapper, OFDM-Sender, Timing von `find_data_start`, NCO, Polynom-Fit, FEC-Vektoren, Viterbi-Modell |
| `v4_ofdm2.c` | RSSI über die Fensterlage, RMS-Fehler, CFO-Fangbereich |
| `v5_misc.py` | Konditionszahl und Projektor des Kanal-Fits, Pilot-Fit-Gewichte, abgeleitete Zahlen |
| `v6_tau.py` | Vorzeichen von `tau_hat` |
| `04_before_review.md` | Stand des Dokuments vor der Prüfung |

Zusätzlich: `diff -rq` des Forks gegen frische Klone von `jgaeddert/liquid-dsp` (Tag `v1.3.2`) und `quiet/libfec`.

### Geprüft und bestätigt

- Alle Aufrufstellen in 0.1 (per `grep` über `src/`), MCS-Tabelle 0.3, Blockgrößen 6.3 (Nutzbytes, codierte Bytes, Interleaver-Dimensionen: Bibliothek und Modell stimmen überein).
- Fork-Änderungsliste 1.1/1.2 Zeile für Zeile gegen den Upstream-Diff (mit den unten genannten Korrekturen).
- Subträgerbelegung, Typcodes, `M_null/M_pilot/M_data = 24/8/32`, `fx`-Formel.
- `msequence`: Tabelle, Schrittfunktion, Perioden 63/127/255, erste Ausgabebits aller drei Generatoren, `pilot_ms8.txt` (255 Bit identisch zum Python-Modell).
- S0/S1 im Frequenzbereich (Python-Modell = Dokument = `s0_s1.txt`), `M_S0 = 20`, `M_S1 = 40`, 19 bzw. 39 Nachbarpaare; `Σ|s0|² = Σ|s1|² = 64`, `max|s0| = 2,2361`, `s0[0] = -2,236068`, `max|s1| = 1,5080`, Periodizität `s0[n] = s0[n+32]` exakt; Indexformeln von `write_S0a`/`write_S0b`/`write_S1`.
- Datensymbol: Pilotreihenfolge `k = 46, 51, 56, 61, 2, 7, 12, 17`, Pilotwerte nach Reset `+ - + + - - - +`, zweites Pilotsymbol läuft im LFSR weiter, `nopilot` legt `_x[k]·g_data` auf Pilotträger, mittlere Sampleleistung 1,000000.
- FFT-Konvention (Vorzeichen, keine Normierung) per expliziter DFT über ein gesendetes Symbol.
- Synchronizer: Konstanten 4.1, Sample-Schleife 4.2, Formeln 4.3–4.10 gegen den Quelltext; divisionsfreie Formen (`22,4·E`, `19,2·E0`) nachgerechnet; Idealwert `|s_hat| = 0,95` numerisch bestätigt; `find_data_start` liefert in 990 rauschfreien Läufen exakt den Index des ersten CP-Samples nach S1; CFO-Schätzwert vorzeichenrichtig (`+0,02` → `+0,020000`).
- Pilot-Fit: `Σx = -4`, `Σx² = 1052`, Determinante 8400, Gewichte `w0`, `w1` exakt; geschlossene Form gegen `polyf_fit` (1000 Zufallsvektoren, Abweichung < 1e-7).
- Kanal-Fit: 40 Stützstellen in der Reihenfolge `k = 44…63, 0…19`, Konditionszahl `1,95e6`, Projektor Rang 5, `max|H| = 0,470`, Zeilenbetragssumme 2,45.
- Modem: Konstellationen QPSK/QAM16/64/256 (Dateien `const_*.txt` identisch zur Bibliothek, mittlere Leistung 1), Gray-Zuordnung, Soft-Bit-Beispiele für `r = 0,3 + 0,1j` (alle vier Modulationen), Nachbartabellen (erste Zeilen, größter Nachbarabstand 2 Gitterschritte, QAM256 ohne Symbol 0), Soft-Demapper-Modell = Bibliothek für je 400 000 Zufallspunkte.
- FEC: Polynome `0x6d`/`0x4f` = 133/171 oktal, Testvektoren r=1/2 und r=3/4 (Python-Modell = Bibliothek = Dokument), Punktierungsmuster `A0 B0 A1 B2`, Längenformeln.
- Viterbi: NEON- und SSE2-Quelltext des Forks Zeile für Zeile verglichen; skalares Modell der beschriebenen Arithmetik bytegleich zur Bibliothek (420 verrauschte Blöcke).
- Interleaver: alle 7 Permutationen (`il_perm_<n>.txt` = Python-Modell), Stichprobe `n = 126`, unverändertes letztes Byte bei `n = 125`, Index-Folge `j` ist in jedem Durchgang eine Permutation von `0…n/2-1` (Selbstinversität).
- CRC: alle Tabellenwerte (`0x23`/`0x2f`, `0xb4d3`/`0xb4c8`, `0xcf`, `0x4040`) mit Python-Modell und Bibliothek; Scrambler-Maske und Testvektor.
- Abschnitt 7.1: Zahl der demodulierten Soft-Bits und alle Positionen nach Deinterleaving für MCS 0…6.
- Abgeleitete Zahlen (Pegel, Skalierungsfaktoren des Demappers, Speicher- und Zeitabschätzungen).

### Korrigiert

| # | Stelle | vorher | jetzt |
|---|---|---|---|
| 1 | 2.2 | interne FFT sei Radix-2 (`fft_radix2.c`) | für `nfft = 64` wird Mixed-Radix (16 × 4, Codelets) benutzt; Konvention unverändert |
| 2 | 1 | Fork ändere nur `ofdmframegen.c`/`ofdmframesync.c` | zusätzlich `channel.c` (`channel_cccf_add_rayleigh_flat`, nur Simulation); Liste der Upstream-Abweichungen vervollständigt |
| 3 | 1.2 Nr. 11 | `rxsymbol` zähle `num_symbols` neu hoch | das gab es in Upstream schon; neu sind `last_pilot`, `first_pilots_received` |
| 4 | 1.3 (neu) | – | libfec-Fork gegen Upstream: SSE2-Variante auf 4-Bit-Zweigmetrik geändert |
| 5 | 4.3 | RSSI rauschfrei „−0,5 … −1,0 dB" | 0 … −6,4 dB bei Stille vor der Präambel, −0,97 … +0,48 dB bei vorausgehendem Signal |
| 6 | 4.5 | nur Eindeutigkeitsbereich ±4 kHz genannt | tatsächlicher Fangbereich ≈ ±0,04 rad/Sample (±1,6 kHz) |
| 7 | 4.6 | „nach 16 Versuchen reset, **sonst** `timer = M2`" | `timer = M2` wird auch nach dem `reset` gesetzt |
| 8 | 4.6 | RMS-Fehler `1,3e-6` | `≤ 8,2e-7` (330 Läufe) |
| 9 | 4.7 | Fit-Genauigkeit `≈ 1,4e-6` | einige `1e-6` (gemessen `4,1e-6`), Koeffizienten nur auf 3–4 Stellen |
| 10 | 4.9 | Pilotabstand sei 2 | 1, 2 oder 3 im Downlink, 2 im Uplink; BS löscht `first_pilots_received` je Slot |
| 11 | 4.12 | `adjust_frequency(-1e-6)` wirke als `-1,2557e-6`, `set_frequency(-0,01)` als `-0,010000054` | das waren Rücklesewerte von `get_frequency`; wirksam sind `-1,1235e-6` (−768 LSB) und `-1,000009e-2`; Totzone für kleine negative Korrekturen ergänzt |
| 12 | 5.2 | QPSK-Sättigung „ab ≳ 0,69" | 0 ab `≥ 0,679`, 255 ab `≤ -0,690` |
| 13 | 6.3 | „verfügbare Bits 504·bps" ohne Einschränkung | gilt für Uplink; Downlink-Slot hat 512 Ressourcenelemente, gemappt werden `ceil(8·enc_len/bps)` |
| 14 | 6.5 | SSE2 „rechnet identisch" ohne Hinweis auf Upstream | gilt nur für den Fork; portable Variante wird z. B. auf AArch64 gewählt |
| 15 | 7.1 | alle genannten Positionen seien wirksam | MCS 3 (und ULCTRL) liegen im Füllbereich und sind wirkungslos |
| 16 | 0.1 | Aufrufstellen von `get_cfo`/`set_cfo`/`get_rssi`/`fec_get_enc_msg_length` unvollständig bzw. vermischt | vollständig und getrennt; `channel_cccf_*` der Simulationsplattform ergänzt |

### Ergänzt

- Zeitablauf der Sync-Zustandsmaschine in Samples (4.8), Vorzeichen und Wertebereich von `tau_hat` (4.3), zulässiger Fensterversatz ±3 Samples beim S1-Test (4.6), Verhalten bei Callback-Rückgabe ≠ 0 (4.8).
- Rücklese-Quantisierung von `get_cfo` (4.11), Tabelle der wirksamen NCO-Inkremente (4.12).
- Nachweis, dass die Nachbartabellen-Dateien den intern benutzten Tabellen entsprechen (5.4).
- DLCTRL-/MCS-5-Auffüllung (6.3), Golden-Model-Hinweis für den Viterbi-Decoder (6.5).
- Neue Punkte 9–13 in Abschnitt 7, Lizenz-Fundstellen (Abschnitt 9).

### Weiter offen

- Exakter Upstream-Basiscommit des liquid-Forks; FFT-Backend (FFTW oder intern) und tatsächlicher Bibliotheksstand im ausgelieferten Pluto-Build.
- Alles ARM-Spezifische: Nachbartabellen bei Gleichständen (`cabsf`), `nco_constrain` für kleine negative Argumente, NEON-Viterbi gegen SSE2 auf echter Hardware. Die Messungen dieses Dokuments stammen ausschließlich von x86-64.
- Verhalten von Synchronisation, RSSI und CFO-Fangbereich unter Rauschen und Mehrwegeausbreitung (nur rauschfrei gemessen).
- Umgang mit den undefinierten Soft-Bits aus 7.1 in der HDL-Verifikation (Referenz patchen oder Positionen maskieren).
- `ofdmframesync.c` ab Zeile 1368 (Debug-Funktionen `debug_enable`/`debug_print`) wurde nicht ausgewertet; sie sind bei `DEBUG_OFDMFRAMESYNC = 0` ohne Funktion.
- Lizenzrechtliche Bewertung einer HDL-Neuimplementierung (Abschnitt 9).
