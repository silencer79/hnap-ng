# 06 – openofdm als Spender-IP für den HNAP-FPGA-Port: Analyse und Empfehlung

Stand: 2026-11-23, adversarial gegen die Quellen nachgeprüft und korrigiert (siehe Abschnitt »Verifikationsprotokoll« am Ende). Reine Lese-Analyse; an den Spenderbäumen wurde nichts verändert.

## 0. Kurzfassung

**Ergebnis: openofdm ist für HNAP ein Architektur- und Ideen-Spender, kein Code-Spender.** Kein einziger Signalverarbeitungsblock lässt sich unverändert übernehmen; die wenigen unverändert brauchbaren Module sind triviale Hilfsmodule (`delayT`, `dpram`, `calc_mean`, `complex_to_mag`). Die Gründe, jeweils unten belegt:

1. **802.11 ist tief hartverdrahtet** – Trägermasken, Pilotlagen, LTS-Koeffizienten, GI-Längen, SIGNAL/HT-SIG-Zustandsautomat, Interleaver-ROM, Fs = 20 MHz stehen als Konstanten im Code.
2. **Die HNAP-Algorithmen (liquid-dsp `ofdmframesync`) sind strukturell anders** – Detektion und Timing im Frequenzbereich, CFO aus S0-Hälften, Kanalglättung per Polynom-Fit 4. Ordnung, Pilot-Fit von Phase *und* Betrag, Block-Interleaver über den ganzen Transportblock, 8-Bit-Softbits, Block-Viterbi mit vollständigem Chainback.
3. **Der Viterbi-Decoder ist ein kostenpflichtiger Xilinx-Core** (`paymentRequired=true`), der mit Evaluierungslizenz nach einiger Zeit im Betrieb stehen bleibt. Die lokal vorhandene Evaluierungslizenz ist zudem abgelaufen.
4. **Der RX hängt an Xilinx-IP und XPM** (xfft, cmpy, div_gen, blk_mem_gen, xpm_fifo_sync) und ist damit mit iverilog/verilator nicht simulierbar – das kollidiert mit dem Ziel der bit-/vektorgenauen Verifikation gegen die C-Referenz.
5. **Lizenz:** openofdm_rx ist Apache-2.0 (unkritisch), openofdm_tx liegt im AGPLv3-Repo openwifi-hw (abgeleiteter Code würde das HNAP-FPGA-Design unter AGPLv3 ziehen) und enthält LGPLv3-/GPLv3-Fremdcode.

**Empfehlung:** alle Funktionsblöcke neu schreiben, an liquid-dsp/libfec ausgerichtet und rein in Verilog (ohne Xilinx-IP im Datenpfad). Von openofdm übernehmen: das Strobe-Pipeline-Schema, die Idee »gemeinsame Phasen-/Rotationseinheit«, die Entzerrer-Rechenstruktur `X·conj(H)/|H|²` und das ROM-Prinzip für Zeitbereichs-Präambeln. Details je Block in Abschnitt 8.

## 1. Quellenstand, Pfadkürzel, Abdeckung

| Kürzel | Pfad | Stand |
|---|---|---|
| `RX/` | `/home/kevin/openwifi/openwifi-hw/ip/openofdm_rx/` (nur gelesen) | Submodul `open-sdr/openofdm`, ausgecheckt auf Commit `232199c…` (Zweig `dot11zynq`, 2026-02-24; `RX/verilog/openofdm_rx_git_rev.v:1`), Build-Define `libresdr` gesetzt (`RX/verilog/openofdm_rx_pre_def.v:8`). **Achtung:** openwifi-hw `13806b5` pinnt eigentlich `39cec9f…`; `git submodule status` zeigt dort `+232199c…`, der analysierte RX ist also neuer als der vom Hauptrepo referenzierte Stand. `RX/ip_repo/` und die beiden `openofdm_rx_*.v`-Hilfsdateien sind ungetrackte Build-Erzeugnisse (`git status`), die `.xci` darin stammen aus dem lokalen Vivado-Lauf. |
| `TX/` | `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/ip/openofdm_tx/` | openwifi-hw Commit `13806b5…` (2024-12-23) |
| `HNAP/` | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/` | |
| `LIQ/` | `HNAP/liquid-dsp/` | modifizierter liquid-Fork (enthält `ofdmframesync_find_data_start`, `…_nopilot`) |
| `VIV/` | `/opt/Xilinx/Vivado/2022.2/data/ip/xilinx/` | |

Im Referenzklon `refs/openwifi-hw` ist das Submodul `ip/openofdm_rx` nicht ausgecheckt (`git submodule status` zeigt `-39cec9f…`); der RX wurde deshalb ausschließlich im vollständigen Baum `/home/kevin/openwifi` gelesen.

**Vollständig gelesen (RX):** `sync_short.v`, `sync_long.v`, `equalizer.v`, `phase.v`, `rotate.v`, `rot_after_fft.v`, `stage_mult.v`, `ofdm_decoder.v`, `deinterleave.v`, `descramble.v`, `viterbi.v`, `dot11.v`, `complex_mult.v`, `complex_to_mag.v`, `complex_to_mag_sq.v`, `divider.v`, `mv_avg.v`, `mv_avg_dual_ch.v`, `running_sum.v`, `fifo_sample_delay.v`, `delayT.v`, `dpram.v`, `calc_mean.v`, `bits_to_bytes.v`, `power_trigger.v`, `rate_to_idx.v`, `phy_len_calculation.v`, `ht_sig_crc.v`, `common_defs.v`, `common_params.v`, `openofdm_rx.v`, alle `.xci` unter `RX/ip_repo/`, `scripts/gen_atan_lut.py`, `scripts/gen_rot_lut.py`.
**Vollständig gelesen (TX):** `dot11_tx.v`, `convenc.v`, `modulation.v`, `ifftmain.v`, `ram_simo.v`.

**Nur teilweise gelesen (ehrlich ausgewiesen):**
- `RX/verilog/demodulate.v`: Der Zweig `HAS_OLD_SOFT_BITS_METHOD` (alte Hart-Partitionierung) reicht von Zeile 678 (`` `ifdef ``) bis 1271 (`` `else `` in 1272, `` `endif `` in 1283) und ist im vorliegenden Build nicht definiert (`RX/verilog/openofdm_rx_pre_def.v:1-8`). Dieser Zweig wurde nur stichprobenartig gelesen; der aktive Teil (1–677, 1272–1285) vollständig.
- `RX/verilog/signal_watchdog.v` (nur Kopf), `openofdm_rx_s_axi.v`, `running_sum_dual_ch.v`, `crc32.v` (nur Kopf), `intf_64bit.v`, Testbenches, `scripts/gen_deinter_lut.py` (nur Formatbeschreibung Z. 1–60).
- `TX/src/punc_interlv_lut.v` (Kopf + Struktur), FFT-Untermodule `ifftstage.v`, `hwbfly.v`, `butterfly.v`, `qtrstage.v`, `laststage.v`, `bitreverse.v`, `convround.v`, `bimpy.v`, `longbimpy.v` (nur Köpfe/Parameter), Präambel-ROMs (nur Kopf), `axi_fifo_bram.v`, `openofdm_tx_s_axi.v`.
- `TX/src/openofdm_tx_pre_def.v` existiert im Klon nicht; die Datei wird von `TX/openofdm_tx.tcl:49-75` erzeugt und enthält ausschließlich optionale Zeilen `` `define OPENOFDM_TX_<Argument> `` (Tcl-Argumente 3–7), ohne Argumente nur Leerzeilen. In den gelesenen TX-Quellen wird kein `OPENOFDM_TX_*`-Makro ausgewertet (`grep` über `TX/src/*.v`: nur `FORMAL`-/Modulnamen-Makros der FFT).

## 2. Anforderungsprofil HNAP (aus dem Code belegt)

Diese Punkte sind der Maßstab für die Bewertung. Tiefergehende HNAP-Analysen stehen in den Nachbardokumenten; hier nur, was für den Vergleich nötig ist.

| Eigenschaft | Wert | Beleg |
|---|---|---|
| FFT-Größe / CP / Abtastrate | 64 / 4 / 256 000 Hz | `HNAP/src/phy/phy_config.h:36-38` |
| Aktive Träger | FFT-Bins 0…19 und 44…63 (40 Stück), **Bin 0 (DC) ist belegt** | `HNAP/src/phy/phy_config.c:107-115` |
| Piloten | Bins 2, 7, 12, 17 und 61, 56, 51, 46 (8 Stück); 32 Datenträger | `HNAP/src/phy/phy_config.c:117-123` |
| Piloten nur in manchen OFDM-Symbolen | jedes zweite Symbol eines Slots (`pilot_symbols[i]` für gerades `i`, also Slot-Symbole 0, 2, …, 12); in Symbolen ohne Piloten tragen auch die Pilot-Bins Daten. Stolperstein: der Default schreibt `pilot_symbols[i]=DATA` aus dem Enum `{NOT_USED, DATA, PTT_UP, PTT_DOWN}` (`phy_config.h:74`); der Wert 1 wird später als `PILOT` aus `{NO_PILOT, PILOT}` (`phy_common.h:50`) gelesen | `HNAP/src/phy/phy_config.c:124-127`, `HNAP/src/phy/phy_common.c:157-159` |
| Präambel | S0a, S0b (nur gerade Bins belegt), S1 (alle aktiven Bins), jeweils BPSK aus m-Sequenz | `LIQ/src/multichannel/src/ofdmframe.common.c:61-79`, `:134-146`; Sendereihenfolge `HNAP/src/phy/phy_ue.c:524-529` |
| Modulation | 7 MCS: QPSK, QPSK, QAM16, QAM16, QAM64, QAM64, QAM256 | `HNAP/src/phy/phy_common.c:47-53` |
| FEC | `LIQUID_FEC_CONV_V27` (r = 1/2; MCS 0, 2, 4, 6 und Steuerkanäle `fec_ctrl`) und `LIQUID_FEC_CONV_V27P34` (r = 3/4; MCS 1, 3, 5). Die beiden Schemata laufen durch **verschiedene** liquid-Dateien: `fec_conv.c` (unpunktiert) bzw. `fec_conv_punctured.c` (punktiert) | `HNAP/src/phy/phy_common.c:56-63`, `LIQ/src/fec/src/fec_conv_punctured.c:38-51` |
| Polynome | `V27POLYA = 0x6d`, `V27POLYB = 0x4f` (Reihenfolge A, dann B: `fec_conv27_poly`), Schieberegister `sr = (sr<<1)\|bit`, MSB des Bytes zuerst; Ausgabebit = `parity(sr & poly[r])`, Ausgabe ebenfalls MSB-zuerst in Bytes gepackt | `HNAP/libfec/fec.h:13-14`, `LIQ/src/fec/src/fec_conv_poly.c:32-33`, `LIQ/src/fec/src/fec_conv.c:96-105` |
| Punktierung 3/4 | Matrix `{1,1,0; 1,0,1}` (Zeile 0 = Polynom A, Zeile 1 = Polynom B, Spaltenindex `p` läuft je Eingangsbit modulo 3 und **läuft über die Tailbits weiter**); gesendete Folge je 3 Eingangsbits: A0 B0 A1 B2 | `LIQ/src/fec/src/fec_conv_pmatrix.c:32-35`, `LIQ/src/fec/src/fec_conv_punctured.c:112-124`, `:130-145` |
| Terminierung | K−1 = 6 Null-Tailbits, danach Auffüllen mit Nullbits auf Bytegrenze (bei r = 3/4 ebenso, Tailbits werden mitpunktiert) | `LIQ/src/fec/src/fec_conv.c:110-129`, `LIQ/src/fec/src/fec_conv_punctured.c:129-154` |
| Softbits | 8 Bit, 0 = sicher 0, 255 = sicher 1, 127 = Auslöschung | `LIQ/include/liquid.h:1030-1032` |
| Viterbi | Block-Decoder: `init_viterbi(vp,0)` (Startzustand 0), `update_viterbi_blk` über `8·num_dec_bytes + 6` Trellis-Schritte, dann `chainback` über den ganzen Block mit **Endzustand 0** (kein Argmin über die Pfadmetriken). Bei r = 3/4 werden vorher an den punktierten Stellen Auslöschungen (127) eingefügt. Die Metrik-Arithmetik hängt von der libfec-Variante ab, siehe 4.9 | `LIQ/src/fec/src/fec_conv.c:194-196`, `LIQ/src/fec/src/fec_conv_punctured.c:232-267` |
| Interleaver | Block-Interleaver über den gesamten codierten Transportblock (Byte-Permutation plus drei maskierte Permutationen, Tiefe 4) | `HNAP/src/phy/phy_common.c:81-84`, `LIQ/src/fec/src/interleaver.c:123-134`, `:192-219` |
| Scrambler | byteweises XOR mit festen Masken 0xb4, 0x6a, 0x8b, 0xc5 (kein LFSR) | `LIQ/src/random/src/scramble.c:33-53`, `LIQ/include/liquid.internal.h:1830-1833` |
| CRC | liquid CRC-8 / CRC-16 | `HNAP/src/mac/mac_channels.c:117-121`, `HNAP/src/phy/phy_bs.c:240` |
| Detektion | alle 64 Abtastwerte FFT, Metrik `s_hat = Σ G[i+2]·conj(G[i]) / M_S0 · g`, Schwelle 0,35; Timing aus `arg(s_hat)` | `LIQ/src/multichannel/src/ofdmframesync.c:580-653`, `:955-973`, `:375` |
| CFO-Schätzung | Zeitbereich über die zwei S0-Hälften: `nu = arg(Σ conj(rc[i])·s0[i]·rc[i+32]·conj(s0[i+32])) / 32` (aktiver `#else`-Zweig) | `LIQ/src/multichannel/src/ofdmframesync.c:761-779` |
| Kanalschätzung | aus S1; Glättung per Polynom-Fit 4. Ordnung über Betrag und (entrollte) Phase; `R[i] = B[i]/G[i]` | `LIQ/src/multichannel/src/ofdmframesync.c:842-853`, `:1105-1173` |
| Pilot-Nachführung | linearer Fit von Phase **und** Betrag über die 8 Piloten (Abszisse = Bin-Index, Bins > 32 als negativ; Reihenfolge ab Bin 32 aufsteigend), Steigung gefiltert (α = 0,3), NCO-Nachstellung `dphi/(Symbolabstand)/M·0,1`; Korrektur je Träger `X·exp(−jθ)/g`. Pilotwerte: **eine** gemeinsame m-Sequenz `ms_pilot` (`msequence_create_default(8)`), je Pilot ein `msequence_advance` | `LIQ/src/multichannel/src/ofdmframesync.c:1190-1315`, `:255` |
| NCO | Mischen jedes Eingangsabtastwerts, Frequenz als Float | `LIQ/src/multichannel/src/ofdmframesync.c:421-424`, `:779`, `:1306` |
| QPSK-Abbildung | Bit = 1 → **negativ**; Symbolbit 0 → I, Symbolbit 1 → Q | `LIQ/src/modem/src/modem_qpsk.c:58-59` |
| QAM-Abbildung | obere Symbolbits → I, untere → Q, Gray, Pegel `2·gray_decode(s) − M + 1` | `LIQ/src/modem/src/modem_qam.c:109-118` |
| Soft-Demapper | QPSK: `LLR = −2·x·5,8`, `soft = LLR·16 + 127`; QAM: Nächste-Nachbarn-Tabelle, `γ = 1,2·M`, `soft = (dmin0 − dmin1)·γ·16 + 127` | `LIQ/src/modem/src/modem_qpsk.c:83-101`, `LIQ/src/modem/src/modem_common.c:453`, `:507-509` |

Abgeleitet und nachgerechnet: Ein Datenslot hat `7·40 + 7·32 = 504` Modulationssymbole (`HNAP/src/phy/phy_common.c:122`, mit `SLOT_LEN 14`, `pilot_symbols_per_slot 7`). Die Blocklängen je MCS folgen aus `get_tbs_size` (`phy_common.c:120-125`), `fec_get_enc_msg_length` (`LIQ/src/fec/src/fec.c:225`, `:230`) und `interleaver_create` (`LIQ/src/fec/src/interleaver.c:88-91`); berechnet mit `fpga/scratch/06_check/tbs.c` gegen die gebaute Referenz-liquid (`fpga/ref/prefix`):

| MCS | Modulation / Rate | Bits im Slot | TBS (Bit) | Nutzbytes | codierte Bytes | ungenutzte Slot-Bits | Trellis-Schritte (`8·Bytes+6`) | Interleaver `M`×`N` |
|---|---|---|---|---|---|---|---|---|
| 0 | QPSK 1/2 | 1008 | 496 | 62 | 126 | 0 | 502 | 12×11 |
| 1 | QPSK 3/4 | 1008 | 744 | 93 | 125 | 8 | 750 | 12×11 |
| 2 | QAM16 1/2 | 2016 | 1000 | 125 | 252 | 0 | 1006 | 16×16 |
| 3 | QAM16 3/4 | 2016 | 1500 | 187 | 251 | 8 | 1502 | 16×16 |
| 4 | QAM64 1/2 | 3024 | 1504 | 188 | 378 | 0 | 1510 | 20×19 |
| 5 | QAM64 3/4 | 3024 | 2256 | 282 | 377 | 8 | **2262** | 20×19 |
| 6 | QAM256 1/2 | 4032 | 2008 | 251 | 504 | 0 | 2014 | 23×22 |

Ein Block-Viterbi muss also bis zu 2262 Trellis-Schritte (MCS 5) verarbeiten; der Interleaver arbeitet auf bis zu 504 Bytes (4032 Softbits). Bei den 3/4-MCS bleibt ein Byte des Slots uncodiert übrig; wie HNAP diese 8 Bit füllt bzw. ignoriert, ist hier nicht belegt: OFFEN (Nachbardokumente). Dasselbe Programm bestätigt: 24 Null-, 8 Pilot-, 32 Datenträger, Piloten in Bins 2, 7, 12, 17, 46, 51, 56, 61, `M_S0 = 20`, `M_S1 = 40`, und `s0[n] = s0[n+32]` exakt (Periode 32).

## 3. Architektur von openofdm_rx

Top `openofdm_rx` (`RX/verilog/openofdm_rx.v:13-88`) = AXI-Lite-Register + `signal_watchdog` + Kern `dot11` (`:209-321`). Der Kern läuft mit einem einzigen Takt (`s00_axi_aclk`, `:211`).

**Schnittstellenkonvention (durchgängig):**
- Abtastwerte 32 Bit: `sample_in[31:16]` = I, `sample_in[15:0]` = Q, je 16 Bit vorzeichenbehaftet (`RX/verilog/sync_short.v:75-76`).
- Kein Ready/Valid-Handshake, nur **ein Takt breite Strobes** (`sample_in_strobe`, `…_stb`) ohne Rückstau. Ausgelegt auf 20 MS/s bei 100 MHz, also ein Abtastwert alle 5 Takte (`RX/Readme.rst:27-30`). `sync_long` braucht diese Lücke tatsächlich: die Kreuzkorrelation läuft in vier Multiplizierstufen zwischen zwei Strobes (`RX/verilog/sync_long.v:534-632`).
- Phasen 16 Bit vorzeichenbehaftet in Einheiten von 1/512 rad: `PI = 1608` (`RX/verilog/common_params.v:6`, `RX/verilog/common_defs.v:1-3`).
- Reset synchron, aktiv hoch; zusätzlich `enable` je Modul. Ausnahmen: `mv_avg`/`mv_avg_dual_ch` haben ein aktiv-niedriges `rstn` (`RX/verilog/mv_avg.v:10`), die FFT ein `aresetn`, das mindestens zwei Takte niedrig gehalten wird (`RX/verilog/sync_long.v:108-111`).
- Multiplizierer-Konvention: `complex_mult` rechnet `a·b` **ohne** Konjugation (`RX/verilog/complex_mult.v:18-29`); wer `conj` braucht, negiert Q vorher von Hand (z. B. `sync_short.v:175-177`, `equalizer.v:149`, `:366`).

**Datenfluss** (`RX/verilog/dot11.v:358-509`):
`sample_in` → `sync_short` (STS-Detektion) → `sync_long` (LTS-Suche, CFO-Korrektur, FFT) → `rot_after_fft` (SFO-Rampe) → `equalizer` (Kanalschätzung, CPE, Entzerrung) → `ofdm_decoder` (`demodulate` → `deinterleave` → Xilinx-Viterbi → `descramble` → `bits_to_bytes`) → Bytes + FCS.
Gemeinsam genutzt werden eine `phase`-Instanz (zwischen `sync_long` und `equalizer` per Zustand umgeschaltet, `RX/verilog/dot11.v:228-251`) und ein Dual-Port-ROM `rot_lut` (`:194-205`).

Der Zustandsautomat in `dot11.v` (`:620-1186`) bildet den 802.11-Rahmenaufbau ab: Power-Trigger, SIGNAL-Decodierung mit Paritäts-/Ratenprüfung (`:745-781`), HT-Erkennung über gedrehte Konstellation (`:790-825`), HT-SIG mit CRC (`:827-905`), A-MPDU-Delimiter (`:1004-1103`), FCS-Vergleich (`:1127-1137`).

## 4. Modulbewertung RX

Bewertungsskala: **(a)** unverändert nutzbar, **(b)** mit Anpassung, **(c)** nicht wiederverwendbar.

### 4.1 Übersicht

| Modul | Funktion | Xilinx-Abhängigkeit | 802.11-Hartverdrahtung | HNAP |
|---|---|---|---|---|
| `sync_short` | Verzögerungs-Autokorrelation, Plateau-Detektor | cmpy, xpm_fifo_sync | Verzögerung/Fenster 16 | **(b)** nur als alternativer Vordetektor, nicht referenzgenau |
| `sync_long` | LTS-Kreuzkorrelation, CFO, FFT-Speisung | cmpy ×10 (1 direkt, 8 in `stage_mult`, 1 in `rotate`), xfft, xpm_fifo_sync | LTS-Koeffizienten, GI 16/8, Zähler | **(c)** |
| `rot_after_fft` | SFO-Phasenrampe je Träger | div_gen, cmpy | Fs = 20 MHz, Symbolnummern | **(c)** |
| `equalizer` | LTS-Mittelung, Glättung, CPE, Division | cmpy ×4 (3 direkt, 1 in `rotate`), div_gen ×2 | Masken, Piloten, Polarität, 48/52 Träger | **(c)** |
| `phase` | atan2 über Division + LUT | div_gen, blk_mem_gen | keine | **(b)**, besser ersetzen (CORDIC) |
| `rotate` | Drehung per cos/sin-LUT | cmpy (+ externes ROM) | keine | **(c)** für NCO (Auflösung), **(b)** für grobe Drehungen |
| `demodulate` | Hard-/Soft-Demapper BPSK…64QAM | keine (inferierte Multiplizierer) | Raten-Codierung, Schwellen, Skalierung | **(c)** |
| `deinterleave` + `deinter_lut` | Deinterleaver + Depunktierung per ROM | blk_mem_gen | ROM-Inhalt, 48/52 Träger | **(c)** |
| Viterbi (`viterbi_v7_0`) | Faltungsdecoder K = 7 | **viterbi 9.1, kostenpflichtig** | – | **(c)** |
| `descramble` | additiver (rahmensynchroner) Scrambler x⁷+x⁴+1; Startwert aus den ersten 7 Empfangsbits | keine | ja | **(c)** |
| `ofdm_decoder` | Verdrahtung der Decoderkette, CSI/Rausch-Gewichtung | div_gen, cmpy | SERVICE-Bits, Flush | **(c)** |
| `dot11` | Rahmen-Zustandsautomat | – | vollständig | **(c)** |
| `complex_mult`, `stage_mult`, `complex_to_mag_sq` | komplexe Multiplikation | cmpy 6.0 | keine | **(b)** neu als inferierte Multiplizierer |
| `divider` | 32/24-Division | div_gen 5.1 (Block-Design) | keine | **(b)** |
| `mv_avg`, `mv_avg_dual_ch`, `running_sum`, `fifo_sample_delay` | gleitender Mittelwert, Verzögerung | xpm_fifo_sync | keine | **(b)** |
| `complex_to_mag` | Betragsnäherung max + min/4 | keine | keine | **(a)** (nur für Schwellen) |
| `delayT`, `dpram`, `calc_mean` | Verzögerung, RAM, Mittelwert zweier Werte (mit optionaler Negation über `sign`) | keine | keine | **(a)** |
| `bits_to_bytes` | Bit→Byte, LSB zuerst | keine | Bitreihenfolge | **(b)** |
| `power_trigger`, `viterbi.v` | alt | – | – | toter Code, siehe 4.14 |

### 4.2 `sync_short` – Kurzpräambel-Detektion

- **Funktion:** `prod = x[n]·conj(x[n−16])` (`RX/verilog/sync_short.v:94-118`, Konjugation `:175-177`), gleitender Mittelwert über 16 (`:120-132`, `WINDOW_SHIFT = 4` `:25`), Betragsnäherung (`:134-144`), Vergleich mit 0,75 (`threshold_scale = 0`) bzw. 0,375 (`threshold_scale = 1`) × mittlerer Leistung (`:184`). Detektion, wenn das Plateau länger als `min_plateau` ist und sowohl die Zahl positiver als auch die Zahl negativer I-Werte im Plateau `min_plateau/4` übersteigt (`:179-201`).
- **Schnittstelle:** `sample_in[31:0]` + Strobe, `min_plateau[31:0]`, `threshold_scale`; Ausgang 1-Takt-Puls `short_preamble_detected` (`:9-22`).
- **Hartverdrahtung:** Verzögerung 16 als Literal `delay_ctl(16)` bei FIFO-Tiefe 2⁵ (`:94-97`); `DELAY_SHIFT` ist deklariert, wird aber nicht benutzt (`:26`).
- **HNAP:** S0 belegt nur gerade Bins (`LIQ/…/ofdmframe.common.c:70-77`), ist im Zeitbereich also mit Periode 32 periodisch; ein Autokorrelator mit Verzögerung 32 würde physikalisch funktionieren. liquid detektiert aber anders (FFT-Metrik im 64er-Raster, Timing aus der Metrikphase, `LIQ/…/ofdmframesync.c:580-639`). Ein umgebauter `sync_short` liefert daher **andere Detektionszeitpunkte als die C-Referenz** – brauchbar höchstens als zusätzlicher Vordetektor.
- **Bewertung: (b)**, nicht empfohlen als Hauptpfad.

### 4.3 `sync_long` – Langpräambel, CFO, FFT

- **Funktion:** Zustände `S_SKIPPING_TAIL … S_FFT` (`RX/verilog/sync_long.v:51-56`). Kreuzkorrelation mit 32 festen LTS-Koeffizienten in vier Stufen à 8 Multiplizierern (`:554-624`, `stage_mult` `:189-216`), Maximumsuche (`:396-399`). CFO aus `x[n]·conj(x[n−64])`, gemittelt über 32 (`:126-164`), Phase/64 mit Rundung (`:367`, `:423-426`). Danach Abtastwerte aus Ringpuffer (`dpram` 256×32, `:251-262`), Derotation mit linear wachsender Phase (`:457-488`), FFT.
- **FFT-Anbindung:** `xfft_v9` mit AXI-Stream (`:310-330`); Eingang wird um 1 Bit hochgeschoben (`:282-283`), Eingangswort `{im, re}` (Imaginärteil in den oberen 16 Bit, `:316`), Ausgang 23 Bit je Achse (unskalierte FFT: 16 + 6 + 1), davon `[22:7]` übernommen (`:234`) – netto also FFT-Summe · 2 / 128 = Summe/64. `tlast` über 10 Takte verzögert (`:284-290`). Die Abtastwert-Schnittstelle bleibt dabei `{I[31:16], Q[15:0]}` (`:234`, `:516`).
- **Hartverdrahtung:** `NUM_STS_TAIL = 32`, `NUM_ADD_SP_TO_SKIP = 22` (`:49-50`); GI-Sprung 17 bzw. 9 (`:65`); Schwelle `num_input_avail > 88` (`:447`); Symbollänge 64 als Literal (`:493-500`); Phasenvorschub über das GI als `<<<4` / `<<<3` (`:463`).
- **Schnittstelle:** Eingang Samples + Strobe, `phase_out[15:0]` von der geteilten `phase`-Einheit, ROM-Adresse/-Daten für `rotate`; Ausgang `sample_out[31:0]` (FFT-Bins, I oben) + Strobe, `num_ofdm_symbol[15:0]` (`:9-44`).
- **HNAP:** nur ein S1-Symbol statt doppelter LTS; S1-Prüfung in liquid im Frequenzbereich (`LIQ/…/ofdmframesync.c:800-822`); CFO aus S0, nicht aus der Langpräambel (`:766-771`); CP 4. Außer dem Grundmuster »Ringpuffer → Derotation → FFT« bleibt nichts.
- **Bewertung: (c).**

### 4.4 `rot_after_fft`

- **Funktion:** Abtasttaktfehler-Kompensation: pro Träger linear wachsende Phase, deren Steigung aus dem CFO und der Trägerfrequenz abgeleitet wird (`RX/verilog/rot_after_fft.v:192-211`), plus feste Rampe für `fft_win_shift` (`:86-106`).
- **Hartverdrahtung:** `Fs = 20000000`, `Fs_DIV_2PI = 6217` (`:39-40`), `Fc_in_MHz` als Eingang (`:14`), Symbolnummern 0…7 mit 802.11-Bedeutung (`:115-147`). Braucht `div_for_rotafft` (`:227-235`).
- **HNAP:** liquid führt Timingdrift über die Steigung des Pilot-Phasenfits nach (`LIQ/…/ofdmframesync.c:1248-1256`), nicht über Fc. **(c).**

### 4.5 `equalizer`

- **Funktion:** erste LTS speichern, mit zweiter mitteln (`calc_mean`: `±(a>>>1 + b>>>1)`, jeder Operand wird **vor** der Addition einzeln abgeschnitten, `RX/verilog/calc_mean.v:38-41`; Ablauf `RX/verilog/equalizer.v:481-536`), optional 3-Träger-Glättung mit Division durch 3 (`:539-583`), je Symbol: Pilot-Polarität (`:585-617`), Pilot-Korrelation → Summe → `phase` → CPE (`:619-685`), dann alle Träger drehen und `X·conj(H)/|H|²` rechnen (`:341-408`, `:687-719`).
- **Skalierung:** Zähler `prod << 11` (`CONS_SCALE_SHIFT + 1`, `:179-180`), Nenner `mag_sq[23:0]` (`:199-200`), Dividierer ganzzahlig (Quotient = Bits `[55:24]` des 56-Bit-Ergebnisses, `RX/ip_repo/div_gen_new/src/div_gen_xlslice_0_0/div_gen_xlslice_0_0.xci`: `DIN_FROM 55`, `DIN_TO 24`), Ausgang `{Vorzeichen, [14:0]}` je Achse (`:706-707`). Konstellationspunkt ±1 entspricht am Ausgang 1024 (`RX/verilog/common_defs.v:9`; passend dazu `QAM_16_DIV = 648 ≈ 2·1024/√10` in `RX/verilog/demodulate.v:26`). Der Schiebewert 11 statt 10 gleicht aus, dass `rotate` das Signal halbiert (siehe 4.6); der Code kommentiert das als »+1 to fix the bug threshold for demodulate.v« (`:180`).
- **Hartverdrahtung:** `SUBCARRIER_MASK`, `PILOT_MASK` (±7, ±21), `LTS_REF`, 127-Bit-`POLARITY` (`:42-69`), Pilotzahl 4 (`:661`), 48/52 Datenträger (`:423`, `:622`), DC ausgeblendet (Masken-Bit 0).
- **Schnittstelle:** Eingang FFT-Bins + Strobe, Ausgang entzerrte Datenträger + Strobe, CSI- und Rauschschätzung für den Demapper (`:3-38`).
- **HNAP:** 40 Träger inklusive DC, 8 Piloten, deren Vorzeichen aus **einer** fortlaufenden m-Sequenz kommen (je Pilot ein `msequence_advance`, `LIQ/…/ofdmframesync.c:1217`; Generator `msequence_create_default(8)`, `:255`), Piloten nur in manchen Symbolen, Betragskorrektur aus Pilot-Fit, Polynom-Glättung des Kanals. Die Reihenfolge und Arithmetik weichen in jedem Schritt ab. Für den Entwurf wichtig: Im Uplink wird die Sequenz vor **jedem** Pilotsymbol zurückgesetzt (Sender `HNAP/src/phy/phy_ue.c:541`, Empfänger `HNAP/src/phy/phy_bs.c:607`), die 8 Pilotwerte sind dort also Konstanten; im Downlink setzt der Sender sie nur beim Sync-Symbol zurück (`HNAP/src/phy/phy_bs.c:531`), die Sequenz läuft danach über die Pilotsymbole weiter. Ob und wo der UE-Empfänger sie zurücksetzt, ist in diesem Dokument nicht geprüft: OFFEN (Nachbardokumente).
- **Bewertung: (c).** Übernehmenswert ist nur die Rechenstruktur der Division.

### 4.6 `phase` und `rotate`

- **`phase`:** Betragsbildung, Oktantenwahl, `512·min/max` per Dividierer, 512×9-Bit-ROM, Oktantenkorrektur (`RX/verilog/phase.v:96-131`). Ausgang 16 Bit, π = 1608. Die Oktanten-Verzögerung ist fest auf die Dividiererlatenz abgestimmt (`delayT … DELAY(37)`, `:81`) – wer den Dividierer tauscht, muss diese Zahl mitziehen. Hinweis: Das Skript `RX/scripts/gen_atan_lut.py:13` erzeugt 256 Einträge, das ROM ist laut `RX/ip_repo/atan_lut/atan_lut.xci` 512 tief; Skript und ROM sind nicht deckungsgleich.
- **`rotate`:** Phase auf [0, π/4] falten (`RX/verilog/rotate.v:102-119`), cos/sin aus ROM (512 Einträge, `{cos[31:16], sin[15:0]}`, Skala 2048, `RX/scripts/gen_rot_lut.py:14-15`, `:27-38`), Oktantenkorrektur (`:126-158`), komplexe Multiplikation, Ausgang `p[26:11]` (`:45-46`). Drehrichtung: positives `phase` multipliziert mit `cos + j·sin`, dreht also um **+phase**; Derotation entsteht durch negierte Phase beim Aufrufer (`sync_long.v:366`, `:423-426`). **Verstärkung 1/2:** der `cmpy`-Kern liefert bei 16×16 Bit nur 32 von 33 Ergebnisbits (Abschneiden, `complex_multiplier.xci`: `OutputWidth 32`, `RoundMode Truncate`), d. h. `p` ist das halbe Produkt, und `p[26:11]` ergibt `in·e^{jφ}/2`. Belegt ist das indirekt durch die Kompensation `rot_out << 1` in `RX/verilog/rot_after_fft.v:256-257` und den Schiebewert 11 im `equalizer` (4.5); eine Simulation des Xilinx-Kerns wurde nicht durchgeführt.
- **HNAP:** Phasenauflösung 1/512 rad. Als NCO-Schrittweite sind das bei 256 kS/s rund 80 Hz (bei 20 MS/s entsprechend 6217 Hz, vgl. `Fs_DIV_2PI`). liquid stellt die NCO-Frequenz in sehr viel feineren Schritten nach (`LIQ/…/ofdmframesync.c:1303-1306`). Für den NCO ist `rotate` damit **(c)**; `phase` ist funktional **(b)**, aber ein CORDIC ist die bessere Wahl: reines Verilog, höhere Auflösung, liefert den Betrag gleich mit (liquid braucht `cabsf` und `cargf` je Träger, `LIQ/…/ofdmframesync.c:1141-1142`).

### 4.7 `demodulate`

- **Funktion:** Hard-Bits und stückweise lineare LLRs für BPSK, QPSK, 16-QAM, 64-QAM (`RX/verilog/demodulate.v:354-507`), Gewichtung mit CSI²/Rauschvarianz (`:516-521`), Quantisierung auf 3 Bit über 7 Schwellen (`:524-632`). Latenz: Ausgangs-Strobe = Eingangs-Strobe um 4 Takte verzögert (`:256`, `:313-314`).
- **Hartverdrahtung:** 802.11-Ratencodes (`:330-352`), Schwellen 413 / 550 für Legacy / HT (`:145-161`), Konstellationsskala 1024.
- **HNAP:** kein 256-QAM; QPSK-Vorzeichen und Achsenzuordnung sind in liquid umgekehrt (`LIQ/…/modem_qpsk.c:58-59`, Softbit 0 aus dem Imaginärteil `:90-94`); 8-Bit-Softwerte ohne CSI-Gewichtung; QAM-LLR aus Nachbarschaftstabelle (`LIQ/…/modem_common.c:440-509`). **(c).**

### 4.8 `deinterleave` + `deinter_lut`

- **Funktion:** Ein Symbol in `dpram` puffern, dann über ein 4096×22-Bit-ROM je Ausgangsbitpaar Adresse, Bitposition und Auslöschungs-Flags nachschlagen (`RX/verilog/deinterleave.v:124-156`, Format `RX/scripts/gen_deinter_lut.py:15-29`). Das ROM kombiniert 802.11-Deinterleaving und Depunktierung.
- **HNAP:** liquid-Interleaver arbeitet über den ganzen Transportblock, nicht je OFDM-Symbol (`LIQ/src/fec/src/interleaver.c:79-93`), Soft-Variante vertauscht 8-Byte-Gruppen (`:222-248`). **(c).**

### 4.9 Viterbi-Anbindung

- `ofdm_decoder` instanziiert `viterbi_v7_0` direkt mit AXI-Stream (`RX/verilog/ofdm_decoder.v:202-212`): `tdata = {5'b0, in1[2:0], 5'b0, in0[2:0]}`, `tuser[1:0] = erase`, Ausgang 1 Bit. Softwert-Konvention: 0 = sicher »0«, 7 = sicher »1« (passend zu `Offset_Binary` des Kerns). `demodulate` bildet dazu `raw_llr = −Konstante·cons` (`RX/verilog/demodulate.v:361`, `:377`) und quantisiert stark negative Werte auf 7 (`:532-533`); harte Entscheidungen werden als 7 (Bit = 1) bzw. 0 (Bit = 0) eingespeist (`RX/verilog/deinterleave.v:104-112`). Das ist dieselbe Richtung wie bei liquid (0 = »0«, 255 = »1«), nur mit 3 statt 8 Bit. `aclken` ist dauerhaft 1, »um das Einfrieren des Decoders zu vermeiden« (`:76`). `tready` wird nicht ausgewertet, stattdessen statisch ein Takt Verzögerung (`:307-315`).
- Am Paketende wird der Decoder mit Füllsymbolen `3'b011` gespült (`:274-284`).
- Core-Konfiguration (`RX/ip_repo/viterbi/viterbi_v7_0.xci`): Xilinx Viterbi 9.1, K = 7, Codes `1011011` / `1111001`, Soft-Breite 3, Offset-Binary, externe Punktierung, Traceback 84, »Reduced Latency«, parallele Architektur.
- **Polynomvergleich:** `1011011` = 133 oktal, `1111001` = 171 oktal. libfec `0x6d` = `1101101` mit jüngstem Bit als LSB ist bitgespiegelt `1011011` = 133 oktal, `0x4f` = `1001111` gespiegelt `1111001` = 171 oktal; Reihenfolge A (133) vor B (171) wie bei 802.11. **Der Code selbst ist also identisch**, ebenso das 3/4-Punktierungsmuster (`{1,1,0;1,0,1}`, gesendet A0 B0 A1 B2).
- Trotzdem **(c)**: Lizenz (Abschnitt 5), 3 statt 8 Bit Softbreite, gleitendes Traceback statt Block-Chainback (Ergebnisse können bei Fehlern von libfec abweichen), nicht mit iverilog/verilator simulierbar.
- **Wichtig für die Bitgenauigkeit – libfec hat mehrere Viterbi-Varianten mit unterschiedlicher Arithmetik** (Auswahl zur Laufzeit in `HNAP/libfec/viterbi27.c:10-36`):
  - *Portable Variante* (`viterbi27_port.c`): Pfadmetriken `unsigned int` (32 Bit, keine Renormierung), Startwert 63 für alle Zustände, 0 für den Startzustand (`:35-41`); Zweigmetrik `(Branchtab[0]^sym0) + (Branchtab[1]^sym1)`, Bereich 0…510, Gegenzweig `510 − metric` (`:119-121`); Entscheidung `(signed)(m0−m1) > 0` (`:122`).
  - *SSE2* (x86_64, also der PC, auf dem die C-Referenz läuft; `cpu_mode_x86_64.c:23`) und *NEON* (ARM, also der Pluto/Zynq; `cpu_mode_arm.c:23`): Pfadmetriken 8 Bit mit Modulo-Arithmetik, Zweigmetrik = gerundeter Mittelwert der beiden XOR-Abstände, um 4 Bit nach rechts geschoben (Bereich 0…15), Gegenzweig `15 − metric` (`viterbi27_sse2.c:142-154`, `viterbi27_neon.c:168-183`).
  - Die Varianten quantisieren die Softbits also verschieden (9 Bit gegenüber 4 Bit Zweigmetrik) und können bei verrauschten Eingängen **unterschiedliche Bits** liefern. Für die HDL muss festgelegt werden, welche Variante nachgebildet wird; naheliegend ist SSE2/NEON (identische Formel, das ist auch das Verhalten des echten Geräts). Dass SSE2 und NEON bitgleich sind, wurde hier nur am Quelltext der Metrikformel abgelesen, nicht durch einen Vergleichslauf belegt: OFFEN.
  - Chainback in allen Varianten ab Endzustand 0 (`fec_conv.c:196`), Entscheidungsbits je Schritt 64 Stück (`decision_t`), Speicher `len + 6` Schritte (`viterbi27_port.c:65`).

### 4.10 `descramble`, `bits_to_bytes`, `ofdm_decoder`

- `descramble`: lädt die ersten 7 Bits als LFSR-Zustand, danach frei laufendes LFSR `x⁷ + x⁴ + 1` (`feedback = state[6]^state[3]`, Rückführung nur aus dem Zustand, nicht aus dem Eingang – also additiv, nicht selbstsynchronisierend; `RX/verilog/descramble.v:19`, `:29-41`). HNAP: byteweise XOR mit vier festen Masken im Abstand 4; auf Softbits wird stattdessen `255 − x` an den Maskenstellen gerechnet, MSB der Maske gehört zum ersten Softbit des Bytes (`LIQ/src/random/src/scramble.c:65-99`). **(c)**, Neuimplementierung trivial.
- `bits_to_bytes`: erstes Bit landet im LSB (`RX/verilog/bits_to_bytes.v:24-28`). liquid packt MSB zuerst (`LIQ/src/fec/src/fec_conv.c:98`). **(b)** – einfacher neu.
- `ofdm_decoder`: überspringt 9 SERVICE-Bits (`RX/verilog/ofdm_decoder.v:256`), CSI²/Rausch-Division (`:118-137`). **(c).**

### 4.11 Rechen-Hilfsmodule

- `complex_mult` (`RX/verilog/complex_mult.v:18-29`): Hülle um Xilinx `cmpy` 6.0, 16×16 → 32 Bit, Latenz 3, Abschneiden (`RX/ip_repo/complex_multiplier/complex_multiplier.xci`). Das volle Produkt hätte 33 Bit; bei 32 Bit Ausgangsbreite fällt das unterste Bit weg, die Ausgänge sind also das **halbe** Produkt (Herleitung und Beleg in 4.6). `enable`/`reset` sind nicht angeschlossen. Achtung Benennung: In `stage_mult.v:31-63` heißen die oberen 16 Bit `_q` und die unteren `_i`, obwohl oben I liegt; durch doppeltes Vertauschen stimmt das Ergebnis. **(b)** – als vier inferierte Multiplikationen neu schreiben.
- `divider` (`RX/verilog/divider.v:19-26`): Hülle um ein Block-Design aus `div_gen` 5.1 + `xlslice` (`RX/ip_repo/div_gen_new/src/div_gen.v`), 32 / 24 Bit vorzeichenbehaftet, Radix-2, feste Latenz 36 Takte, ganzzahliger Quotient (die 24 Nachkommabits werden vom `xlslice` verworfen), Strobe rein/raus. **(b)** – bei 256 kS/s reicht ein serieller Dividierer.
- `mv_avg`, `mv_avg_dual_ch`, `running_sum`, `fifo_sample_delay`: gleitende Summe über `xpm_fifo_sync` (`RX/verilog/mv_avg.v:40-82`), Fertig-Erkennung über steigenden `wr_data_count` (`:36`). Mindesttiefe 16 (`:45`). Funktional generisch, aber an XPM gebunden. **(b).**
- `complex_to_mag`: `max + min/4`, 3 Takte Latenz (`RX/verilog/complex_to_mag.v:50-60`). **(a)**, aber nur dort, wo eine Näherung genügt (liquid rechnet mit exaktem `cabsf`).
- `delayT`, `dpram`, `calc_mean`: reines Verilog, generisch. **(a).** `dpram` trägt eine eigene Fremdlizenz mit Namensnennungspflicht (`RX/verilog/dpram.v:1-16`).

### 4.12 Simulierbarkeit

Der RX-Kern setzt für die Simulation Xilinx-Modelle voraus. Das Icarus-Makefile im Baum ist veraltet: `RX/verilog/dot11_modules.list` verweist auf `moving_avg.v`, `delay_sample.v`, `./usrp2/…` und ISE-12.2-Netzlisten, die zum heutigen Code nicht mehr passen (aktuelle Module nutzen `xfft_v9`, `div_gen`, `xpm_fifo_sync`). Der gepflegte Weg ist Vivado (`RX/openofdm_rx.tcl:301-314`, `:884`). Für die geforderte Verifikation mit iverilog/verilator ist das ein eigenständiges Argument gegen die Übernahme.

### 4.13 Ressourcen

Ein Auslastungsbericht für `openofdm_rx` auf dem Z-7020 liegt im Baum nicht vor (unter `/home/kevin/openwifi/openwifi-hw/boards/libresdr` keine `*util*.rpt` gefunden). Ressourcenzahlen: OFFEN.

### 4.14 Toter Code im RX-Baum

- `RX/verilog/viterbi.v` verwendet die alte Core-Schnittstelle (`clk/ce/sclr/data_in0`, `:20-29`) und wird im Projekt-Tcl nicht eingebunden (kein Treffer für `viterbi.v` in `RX/openofdm_rx.tcl`).
- `RX/verilog/power_trigger.v` instanziiert `setting_reg` (`:35-47`), das im Baum fehlt; `dot11.v` bildet den Power-Trigger stattdessen aus dem RSSI (`RX/verilog/dot11.v:292`).

## 5. Xilinx-IP-Abhängigkeiten und Lizenzpflicht

| Core (Instanz) | VLNV | Verwendet in | Lizenzpflichtig? | Beleg |
|---|---|---|---|---|
| `viterbi_v7_0` | `xilinx.com:ip:viterbi:9.1` | `ofdm_decoder.v:202` | **ja** – `licenseKey viterbi@2014.10`, `paymentRequired true` | `VIV/viterbi_v9_1/component.xml:1601-1604` |
| `xfft_v9` | `xfft:9.1`, 64 Punkte, Pipelined Streaming, unskaliert, 16 Bit, natürliche Reihenfolge | `sync_long.v:310` | nein – kein `licenseKeys`/`paymentRequired`-Eintrag | `VIV/xfft_v9_1/component.xml` (Suche ohne Treffer), `RX/ip_repo/xfft/xfft_v9.xci` |
| `complex_multiplier` | `cmpy:6.0` | `complex_mult.v:21`, `stage_mult.v:82-160` | nein (ebenso) | `VIV/cmpy_v6_0/component.xml` |
| `div_gen_div_gen_0_0`, `div_for_rotafft`, `div_gen_csi_over_nova` | `div_gen:5.1` | `divider.v:19`, `rot_after_fft.v:227`, `ofdm_decoder.v:129` | nein (ebenso) | `VIV/div_gen_v5_1/component.xml` |
| `atan_lut`, `rot_lut`, `deinter_lut` | `blk_mem_gen:8.4` (ROM) | `phase.v:89`, `dot11.v:197`, `deinterleave.v:144` | nein (ebenso) | `VIV/blk_mem_gen_v8_4/component.xml` |
| `xpm_fifo_sync` | XPM-Makro | `mv_avg*.v`, `running_sum.v`, `fifo_sample_delay.v` | nein | `RX/openofdm_rx.tcl:248` |

**Viterbi im Detail:**
- Die openofdm-Dokumentation sagt selbst: der Core ist »not free«, mit Evaluierungslizenz bleibt er einige Stunden nach dem Einschalten stehen (`RX/docs/source/decode.rst:184-187`). openwifi nennt etwa 2 Stunden und empfiehlt Neuladen des FPGA (`/home/kevin/openwifi/openwifi/README.md:114`); die Installation der Evaluierungslizenz ist Build-Voraussetzung (`/home/kevin/openwifi/openwifi-hw/README.md:41`).
- Lokal existiert unter `~/.Xilinx/Xilinx.lic` eine Lizenzdatei mit `INCREMENT viterbi` (plus `FEATURE viterbi_v3_0` … `viterbi_v7`), Typ `Hardware_Evaluation`, Ablaufdatum 30-aug-2026; `~/.flexlmrc` verweist mit `XILINXD_LICENSE_FILE` auf dieses Verzeichnis. Stand heute (2026-11-23) ist sie abgelaufen. Ob Vivado 2022.2 damit noch synthetisiert, wurde nicht getestet: OFFEN.
- Für einen Dauerbetriebs-Funkzugang ist ein Decoder, der nach Stunden anhält, unbrauchbar. Ein eigener Decoder ist damit zwingend, unabhängig von allen technischen Argumenten.

## 6. openofdm_tx

Der TX kommt **ohne Xilinx-IP** aus (`TX/openofdm_tx.tcl:198` setzt `xpm_libraries` leer; DSP48 werden nur inferiert, `TX/src/hwbfly.v:155`, `:190`).

| Modul | Funktion / Schnittstelle | 802.11-Hartverdrahtung | HNAP |
|---|---|---|---|
| `dot11_tx` | drei Automaten: Bits sammeln/scramblen/codieren (`TX/src/dot11_tx.v:208-376`), Punktieren/Interleaven/Mappen/IFFT (`:493-624`), Ausgabe mit Präambel-ROMs und CP-FIFO (`:736-828`). Eingang: 64-Bit-BRAM (`bram_din`, `bram_addr[9:0]`), Ausgang `result_i/q[15:0]` mit `valid`/`ready` (`:10-29`) | SIGNAL/HT-SIG-Felder, SERVICE, FCS, Tail, Pad; Trägerzuordnung über `iq_cnt` (`:458-473`, `:569-597`); CP 16 bzw. 8 (`:687`, `:726`); Präambellängen 160/160/80 (`:755-815`) | **(c)** |
| `convenc` | K = 7, `bits_out[0]` = 171 oktal, `bits_out[1]` = 133 oktal (aus den Abgriffen `TX/src/convenc.v:22-25` abgeleitet) | keine | technisch **(a)**; 27 Zeilen, wegen AGPL neu schreiben |
| `punc_interlv_lut` | kombinatorische Tabelle Rate × Bitindex → zwei Schreibadressen + Punktier-Flags (`TX/src/punc_interlv_lut.v:7-17`), 16 Raten | vollständig | **(c)** |
| `modulation` | kombinatorischer Mapper, `IQ = {I[31:16], Q[15:0]}`, BPSK ±0x4000, QPSK ±0x2D41 (`TX/src/modulation.v:20-35`) | 802.11-Abbildung (Bit 1 → positiv), kein 256-QAM | **(c)** |
| `ifftmain` + Stufen | generierte 64-Punkt-IFFT, 16 Bit rein/raus, ein Abtastwert je Takt mit `i_ce`, `o_sync` markiert Rahmenbeginn (`TX/src/ifftmain.v:37`, `:77-91`) | keine | technisch **(a)/(b)**, Lizenz LGPLv3 |
| `l_stf_rom`, `l_ltf_rom`, `ht_*_rom` | Zeitbereichs-Präambeln als `case`-ROM | Inhalt | **(c)**, Prinzip übernehmen |
| `ram_simo`, `crc32_tx`, `axi_fifo_bram`, `ram_2port` | Hilfsmodule | teils | nicht nötig |

Anmerkungen:
- **IFFT-Skalierung (per Simulation ermittelt):** Die Ausgangsbreite ist auf 16 Bit begrenzt (`TX/src/ifftmain.v:85`, erzeugt mit `fftgen -i -f 64 -p 12 -n 16 -m 16`, `:37`). Ein iverilog-Lauf des unveränderten Kerns (`fpga/scratch/06_check/ifft_tb.v`, Auswertung `ifft_an.py`) ergibt: `x[n] = (1/32)·Σ_k X[k]·e^{+j2πkn/64}`, Ein- und Ausgabe in natürlicher Bin-/Zeitreihenfolge, Wortformat `{I[31:16], Q[15:0]}`. Ein einzelner Bin der Amplitude 8192 liefert einen Ton der Amplitude 256; 64 Bins zu je 256 liefern einen Impuls von 512. **Keine Sättigung:** 64 Bins zu je 16384 ergeben −32768 statt +32768 (Überlauf wickelt um). Rundungsverhalten im LSB wurde nicht weiter untersucht. liquid normiert im Sender dagegen mit `g_data = 1/sqrt(M_pilot + M_data) = 1/√40` vor einer unnormierten Rück-FFT (`LIQ/src/multichannel/src/ofdmframegen.c:165`, `:297-307`).
- **Präambel-ROM:** Für HNAP sind `s0` und `s1` bei fester Trägerbelegung Konstanten (`LIQ/…/ofdmframe.common.c:94-99`, `:161-166`); je 64 komplexe Werte im ROM sind der einfachste Weg (für `s0` genügen wegen der Periode 32 sogar 32 Werte). S0a/S0b sind zyklisch verschobene Lesefolgen desselben ROM, je 68 Abtastwerte: S0a liest `s0[(i + 64 − 8) % 64]`, S0b liest `s0[(i + 64 − 4) % 64]` für `i = 0…67` (`LIQ/…/ofdmframegen.c:242-243`, `:257-258`); HNAP erzeugt den Generator mit `taper_len = 0` (`HNAP/src/phy/phy_ue.c:49`, `HNAP/src/phy/phy_bs.c:52`), das Fenster entfällt also.

## 7. Software-Lizenzen und Folgen

Keine Rechtsberatung; Einordnung nach den Lizenztexten im Baum.

| Komponente | Lizenz | Beleg | Folge für abgeleiteten HNAP-Code |
|---|---|---|---|
| openofdm_rx | Apache-2.0 | `RX/LICENSE.txt:1-2`, `RX/Readme.rst:36` | Übernahme und Änderung erlaubt; Lizenztext beilegen, Urhebervermerke erhalten, Änderungen kennzeichnen. Apache-2.0 lässt sich in ein (L)GPLv3-Projekt einbringen. |
| – darin `dpram.v` | eigene permissive Lizenz (K. Wilke) | `RX/verilog/dpram.v:3-16` | Vermerk muss erhalten bleiben |
| – darin `crc32.v` | OutputLogic-Hinweis | `RX/verilog/crc32.v:1-10` | Vermerk muss erhalten bleiben |
| openwifi-hw inkl. `openofdm_tx` (eigene Dateien) | AGPLv3, daneben kommerzielle Zweitlizenz | `refs/openwifi-hw/LICENSE:1`, `refs/openwifi-hw/README.md:20` | Abgeleiteter Code muss AGPLv3 werden; ein Bitstream mit solchem Code zieht das gesamte kombinierte Design unter AGPLv3 (Quelloffenlegung, auch bei Netzzugriff). |
| – darin FFT (`ifftmain.v` usw.) | LGPLv3 (Gisselquist) | `TX/src/ifftmain.v:47-67` | Nutzung möglich; LGPL-Pflichten (Quellen der FFT, Austauschbarkeit) sind bei einem Bitstream praktisch nur erfüllbar, wenn das Gesamtdesign offen liegt. |
| – darin `axi_fifo_bram.v` | LGPL-3.0-or-later (Ettus) | Dateikopf | wie oben |
| – darin `ram_2port.v` | GPLv3+ (Ettus) | `TX/src/ram_2port.v:6` | GPL-Copyleft |
| HNAP4PlutoSDR | LGPLv3 | `HNAP/LICENSE:1-2`, `HNAP/src/phy/phy_config.c:7-8` | Maßstab für das Zielprojekt |
| liquid-dsp | MIT | `LIQ/LICENSE` | unkritisch |
| libfec | LGPL (ohne Versionsangabe im Dateikopf; beigelegt ist `lesser.txt`) | `HNAP/libfec/README:85-86`, `HNAP/libfec/fec.h:2-3` | Algorithmus nachbauen ist unkritisch; Code-Übersetzung wäre abgeleitetes Werk |

Dateien im RX-Baum, die imec/UGent nachträglich ergänzt hat (`mv_avg.v`, `fifo_sample_delay.v`, `openofdm_rx.v` u. a.), tragen nur Autorenzeilen ohne eigenen Lizenzvermerk; sie fallen nach Lage der Dinge unter die `LICENSE.txt` des Submoduls (Apache-2.0). Ein ausdrücklicher Vermerk fehlt: OFFEN.

**Konsequenz:** Aus `openofdm_tx` nichts kopieren. Die brauchbaren Teile (`convenc`, ROM-Prinzip, CP-Einfügung) sind so klein, dass eine unabhängige Neuimplementierung nach liquid-Vorbild weniger Aufwand ist als die Lizenzprüfung. Aus `openofdm_rx` darf übernommen werden, es lohnt sich aber nur für Hilfsmodule.

## 8. Fazit: wiederverwenden oder neu schreiben, je Funktionsblock

| Funktionsblock | Empfehlung | Begründung |
|---|---|---|
| Rahmendetektion, Grob-Timing | **neu** nach `ofdmframesync_execute_seekplcp` / `_S0a` / `_S0b` | Algorithmus arbeitet im Frequenzbereich im 64er-Raster; `sync_short` liefert andere Zeitpunkte als die Referenz (4.2). |
| CFO-Schätzung | **neu** | Schätzer über S0-Hälften mit bekannter Sequenz; `sync_long` schätzt aus der doppelten LTS (4.3). |
| NCO / Derotation | **neu**, Phasenakkumulator ≥ 24 Bit, CORDIC oder feine sin/cos-Tabelle | `rotate` löst nur 1/512 rad auf, bei 256 kS/s etwa 80 Hz Schrittweite, und halbiert nebenbei die Amplitude (4.6). |
| arg / Betrag | **neu** als CORDIC | `phase` braucht Dividierer-IP und ist an dessen Latenz gekoppelt; liquid braucht Betrag und Phase gemeinsam (4.6). |
| FFT (RX) und IFFT (TX) | **neu**: ein gemeinsamer, sequenzieller 64-Punkt-Kern mit bitgenauem C-Modell | Bei 256 kS/s stehen pro Abtastwert sehr viele Takte zur Verfügung, ein einzelner Butterfly genügt. `xfft` wäre lizenzfrei und passend konfiguriert, ist aber nicht mit iverilog/verilator simulierbar; die Gisselquist-FFT ist mit iverilog simulierbar (Abschnitt 6: Faktor 1/32, kein Sättigen), aber LGPLv3 und in der LSB-Rundung nicht untersucht. Rückfallebene: `xfft` nur für Hardware-Vergleichstests. |
| S1-Kanalschätzung + Glättung | **neu** | Polynom-Fit 4. Ordnung über Betrag/Phase hat im `equalizer` keine Entsprechung (4.5). |
| Pilot-Nachführung | **neu** | 8 Piloten, eigene m-Sequenz, Fit von Phase und Betrag, Piloten nur in manchen Symbolen (4.5). |
| Entzerrung | **neu**, Rechenstruktur `X·conj(H)/|H|²` von openofdm als Vorlage | liquid multipliziert mit vorab berechnetem `R[i] = B[i]/G[i]` (`B ≡ 1`, weil `backoff = 0`, `LIQ/…/ofdmframesync.c:237-241`, `:853`) und danach je Träger mit `exp(−jθ)/g` aus dem Pilot-Fit (`:1285-1288`); Dividierer seriell. |
| Demapper | **neu** nach liquid | andere Abbildung (QPSK), 256-QAM fehlt, 8-Bit-Softbits, anderes LLR-Verfahren (4.7). |
| Deinterleaver / Depunktierung | **neu** | Block-Interleaver über den Transportblock statt Symbol-ROM (4.8). |
| Viterbi K = 7 | **neu**: Block-Decoder nach libfec (8-Bit-Softbits, Metrik-Arithmetik der gewählten libfec-Variante, vollständiges Chainback ab Zustand 0) | Xilinx-Core kostenpflichtig und zeitbegrenzt (5), nicht referenzgenau (4.9). Der vorhandene `tetra_viterbi_decoder.v` (K = 5, Rate 1/3, 3-Bit-Softbits, blockbasiert, `/home/kevin/claude-ralph/tetra-zynq-phy/rtl/lmac/tetra_viterbi_decoder.v:1-60`) taugt nur als Strukturvorlage: er startet das Traceback beim Zustand mit minimaler Metrik (`:22`), libfec dagegen fest bei Zustand 0, und seine Survivor-Register (`:27`) müssen für bis zu 2262 Schritte × 64 Zustände (≈ 145 kBit) in Block-RAM wandern. |
| Faltungscodierer + Punktierer (TX) | **neu** | trivial; `convenc` ist AGPL (7). |
| Scrambler, CRC | **neu** | anderes Verfahren, trivial (4.10). |
| Mapper (TX) | **neu** | andere Abbildung und Skalierung, 256-QAM fehlt (6). |
| Präambel S0/S1 (TX) | **neu**, ROM-Prinzip von `l_ltf_rom` | Inhalte aus liquid erzeugen. |
| CP-Einfügung, Symboltakt | **neu** | CP 4 statt 16/8; HNAP-Rahmenraster statt Paketbetrieb. |
| Rahmen-/Slot-Steuerung | **neu** | `dot11.v` / `dot11_tx.v` sind reine 802.11-Automaten. |
| Hilfsmodule | `delayT`, `dpram`, `calc_mean` **können übernommen werden** (Apache-2.0); gleitende Mittelwerte und komplexe Multiplikation **neu ohne XPM/cmpy** | Aufwand jeweils wenige Zeilen; eigene Fassungen halten das Projekt frei von Fremdvermerken und simulierbar. |

**Was von openofdm tatsächlich mitgenommen werden sollte:**
1. Das einheitliche Schnittstellenschema `{I[31:16], Q[15:0]}` + 1-Takt-Strobe, ohne Rückstau im RX – passt gut zu 256 kS/s.
2. Die geteilte Phasen-/Rotationseinheit (eine Instanz, mehrere Nutzer über Multiplexer, `RX/verilog/dot11.v:228-251`).
3. Den Ringpuffer vor der FFT mit Lesezeiger-Korrektur (`RX/verilog/sync_long.v:251-262`, `:429`).
4. Die Praxis, zu jedem Block eine Software-Referenz mitzuführen (`RX/scripts/decode.py`) – für HNAP übernimmt diese Rolle die C-Referenz.
5. Die Warnungen aus dem Code: feste Verzögerungsketten, die an IP-Latenzen hängen (`phase.v:81`, `ofdm_decoder.v:307-315`), sind eine Fehlerquelle; im Neuentwurf Valid-Signale durchreichen statt Latenzen zu zählen.

## 9. Offene Punkte

- Synthese-Fähigkeit des Xilinx-Viterbi mit der abgelaufenen lokalen Evaluierungslizenz – nicht getestet (für die Empfehlung unerheblich).
- Ressourcenbedarf von `openofdm_rx` auf dem XC7Z020 – kein Bericht im Baum.
- Rundungsverhalten der Gisselquist-IFFT im LSB (`-p 12 -n 16 -m 16`) – Verstärkung 1/32 und Vorzeichen sind per Simulation geklärt (Abschnitt 6), die Rundung nicht.
- Welche libfec-Viterbi-Variante die HDL bitgenau nachbildet (portabel mit 9-Bit-Zweigmetrik oder SSE2/NEON mit 4-Bit-Zweigmetrik) und ob SSE2 und NEON bitgleich sind (4.9).
- Verstärkung 1/2 von `rotate`/`cmpy` ist aus dem Code hergeleitet, nicht mit dem Xilinx-Kern simuliert (4.6).
- Verwendung der 8 ungenutzten Slot-Bits bei den 3/4-MCS und Rücksetzzeitpunkte der Pilot-m-Sequenz im UE-Empfänger (Abschnitt 2, 4.5).
- Lizenzstatus der von imec ergänzten RX-Dateien ohne Dateikopf-Vermerk.
- Der Polynom-Fit (Kanalglättung) und die QAM-Nachbarschaftstabelle des liquid-Demappers brauchen ein eigenes Festkomma-Konzept; openofdm liefert dafür keine Vorlage.
- Der PL-Systemtakt des LibreSDR-Designs und damit die Zahl der Takte je Abtastwert ist hier nicht festgelegt.
- `demodulate.v:678-1271` (inaktiver Zweig) und die in Abschnitt 1 genannten Dateien wurden nicht vollständig gelesen.

## Verifikationsprotokoll

Adversariale Nachprüfung am 2026-11-23. Alle zitierten Quelldateien wurden erneut direkt gelesen; Hilfsprogramme und Simulationen liegen unter `/home/kevin/claude-ralph/hnap/fpga/scratch/06_check/` (`tbs.c`, `ifft_tb.v`, `ifft_an.py`; `apply_fixes*.py` sind die Korrekturskripte für dieses Dokument). An den Spenderbäumen wurde nichts geschrieben; die `.mem`-Dateien der IFFT sind im Scratch-Verzeichnis nur per Symlink eingebunden.

### Geprüft und bestätigt

- **HNAP-Profil (Abschnitt 2):** FFT 64 / CP 4 / 256 kS/s; Trägerbelegung (24 Null, 8 Pilot, 32 Daten; Piloten 2, 7, 12, 17, 46, 51, 56, 61 – zusätzlich mit `ofdmframe_validate_sctype` nachgerechnet); MCS-Tabelle; Polynome 0x6d/0x4f und ihre Entsprechung 133/171 oktal (von Hand bitgespiegelt nachgerechnet); Punktiermatrix; Softbit-Konstanten 0/255/127; Scrambler-Masken; CRC-Aufrufe; Detektionsmetrik und Schwelle 0,35; CFO-Formel (aktiver `#else`-Zweig); Polynom-Fit 4. Ordnung; Pilot-Fit mit α = 0,3 und Faktor 0,1; QPSK- und QAM-Abbildung (QPSK und QAM16 zusätzlich mit `modem_modulate` ausgegeben); Soft-Demapper-Formeln.
- **S0-Periodizität:** `s0[n] = s0[n+32]` numerisch exakt bestätigt; `M_S0 = 20`, `M_S1 = 40`.
- **openofdm_rx:** alle Zeilenangaben zu `sync_short`, `sync_long`, `rot_after_fft`, `equalizer`, `phase`, `rotate`, `demodulate` (aktiver Teil), `deinterleave`, `ofdm_decoder`, `descramble`, `bits_to_bytes`, `complex_mult`, `stage_mult`, `divider`, `mv_avg`, `complex_to_mag`, `dpram`, `viterbi.v`, `power_trigger.v`, `dot11.v`, `openofdm_rx.v` stimmen bis auf die unten korrigierten Stellen. Die `stage_mult`-Benennung (I/Q vertauscht benannt, Ergebnis korrekt) wurde nachvollzogen.
- **IP-Konfiguration:** alle `.xci` per Skript ausgelesen – Viterbi 9.1 (K = 7, `1011011`/`1111001`, Soft 3 Bit, Offset-Binary, externe Punktierung, Traceback 84, Reduced Latency, parallel), xfft 9.1 (64, Pipelined Streaming, unskaliert, 16 Bit, natürliche Reihenfolge, Abschneiden), cmpy 6.0 (16×16→32, Truncate, Latenz 3), div_gen 5.1 (drei Instanzen), ROMs 512×9, 512×32, 4096×22. `atan_lut.coe` hat 512 Einträge (letzter Wert 402), das Skript erzeugt 256 – Abweichung bestätigt.
- **Lizenzpflicht:** `paymentRequired true` und `licenseKey viterbi@2014.10` in `viterbi_v9_1/component.xml:1601-1604`; in den `component.xml` von xfft, cmpy, div_gen, blk_mem_gen (und xlslice) kein solcher Eintrag. Lokale Lizenzdatei: `Hardware_Evaluation`, Ablauf 30-aug-2026.
- **Lizenztexte:** Apache-2.0 (RX), AGPLv3 (openwifi-hw), LGPLv3 (Gisselquist-FFT, HNAP), LGPL-3.0-or-later (`axi_fifo_bram.v`), GPLv3+ (`ram_2port.v`), MIT (liquid), Kenneth-Wilke-Lizenz (`dpram.v`), OutputLogic-Vermerk (`crc32.v`).
- **openofdm_tx:** Portliste, Zustandsautomaten, `convenc`-Abgriffe (`bits_out[0]` = 171, `bits_out[1]` = 133 oktal – der Dateikopf nennt sie in der Reihenfolge »g0 = 133, g1 = 171«), `modulation`-Konstanten, CP-Logik, Präambellängen, 16 Raten in `punc_interlv_lut`, leere `xpm_libraries`.
- **Kein Auslastungsbericht** für openofdm_rx im Baum (`find … -name "*util*.rpt"` ohne Treffer).

### Korrigiert

1. **`descramble`** war als »selbstsynchronisierend« beschrieben. Tatsächlich ist es ein additiver Scrambler, dessen Startwert aus den ersten 7 Bits geladen wird (Übersicht 4.1 und 4.10).
2. **Pilotsequenz:** »eigene m-Sequenz pro Pilot« war falsch; es ist eine gemeinsame, fortlaufende Sequenz. Ergänzt: Uplink setzt sie je Pilotsymbol zurück, Downlink-Sender nur beim Sync (4.5, Abschnitt 2).
3. **Viterbi-Arithmetik:** Die Angabe »8-Bit-Metriken« galt nur für die SSE2/NEON-Variante von libfec; die portable Variante rechnet mit 32-Bit-Pfadmetriken und 9-Bit-Zweigmetriken. Unterschied und Folge für die Bitgenauigkeit ergänzt (4.9, Abschnitt 8).
4. **Punktierter Code:** Für r = 3/4 ist `fec_conv_punctured.c` maßgeblich, nicht `fec_conv.c`; Belege, Sendereihenfolge A0 B0 A1 B2 und das Weiterlaufen des Punktierindex über die Tailbits ergänzt (Abschnitt 2).
5. **Blocklängen:** die als OFFEN markierte Tabelle (TBS, codierte Bytes, Trellis-Schritte, Interleaver-Dimensionen je MCS) wurde berechnet; »rund 2300 Schritte« ist jetzt exakt 2262 (MCS 5).
6. **IFFT-Skalierung:** vorher OFFEN, jetzt per iverilog gemessen (Faktor 1/32, positives Exponenten-Vorzeichen, Überlauf ohne Sättigung).
7. **`rotate`/`cmpy`-Verstärkung 1/2** fehlte; damit war die Begründung für `<< 11` im Entzerrer unvollständig (4.5, 4.6, 4.11).
8. **Multiplizierer-Zählung:** `sync_long` 10 statt 9, `equalizer` 4 statt 3 (jeweils einschließlich der `rotate`-Instanz).
9. **`demodulate.v`:** der inaktive `ifdef`-Zweig liegt in den Zeilen 678–1271, nicht 708–1199.
10. **RX-Quellenstand:** der analysierte RX (`232199c`) ist nicht der vom Hauptrepo gepinnte Stand (`39cec9f`); `ip_repo/` ist ungetrackt.
11. **`openofdm_tx_pre_def.v`:** Inhalt aus dem Tcl-Skript hergeleitet statt OFFEN.
12. **Zeilenangaben:** `RX/Readme.rst:27-30` (statt 29-30), `RX/docs/source/decode.rst:184-187` (statt 185-188), `HNAP/libfec/README:85-86` (statt 86), TETRA-Decoder Traceback-Zeile.
13. **Ergänzt:** Pilot-Enum-Stolperstein (`DATA` = 1 = `PILOT`), FFT-Wortformat `{im, re}` am xfft-Eingang, Reset-Ausnahmen, Softbit-Richtung von openofdm, Dividierer-Details, S0a/S0b-Leseindizes, `R = B/G` mit `B ≡ 1`, Traceback-Unterschied zum TETRA-Decoder.

### Weiter offen

- Synthese des Xilinx-Viterbi mit der abgelaufenen Evaluierungslizenz – nicht getestet.
- Ressourcenbedarf von `openofdm_rx` auf dem XC7Z020 – kein Bericht vorhanden.
- LSB-Rundung der Gisselquist-IFFT.
- Verstärkung 1/2 des `cmpy`-Kerns: aus Konfiguration und Kompensationsstellen im Code hergeleitet, nicht mit dem Xilinx-Simulationsmodell geprüft.
- Bitgleichheit der libfec-Varianten SSE2 und NEON untereinander; Wahl der Variante für die HDL.
- Füllung der 8 ungenutzten Slot-Bits bei MCS 1/3/5; Rücksetzen der Pilotsequenz im UE-Empfänger.
- Lizenzstatus der imec-Ergänzungen im RX-Baum ohne Dateikopf-Vermerk.
- PL-Systemtakt und damit Takte je Abtastwert im LibreSDR-Design.
- Nicht vollständig gelesen: `demodulate.v:678-1271`, `signal_watchdog.v`, `openofdm_rx_s_axi.v`, `running_sum_dual_ch.v`, `crc32.v` (Rumpf), `intf_64bit.v`, Testbenches, `gen_deinter_lut.py` ab Zeile 71, `punc_interlv_lut.v` (Rumpf), FFT-Untermodule (nur simuliert, nicht gelesen), Präambel-ROMs, `axi_fifo_bram.v`, `openofdm_tx_s_axi.v`. Aussagen über diese Dateien beschränken sich auf Kopf, Schnittstelle und Lizenzvermerk.

