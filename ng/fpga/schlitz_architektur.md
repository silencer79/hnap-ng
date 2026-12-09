# Sender und Empfänger des HNAP-NG-Schlitzes im bestehenden FPGA-Design – Entwurf auf Papier

Stand 2026-11-26. Kein RTL, kein Bau, keine Simulation. **(L)** = eigener deterministischer Rechenlauf in `ng/fpga/rechnung/`: `schlitz_wiener.py` → `schlitz_wiener.txt` (Kanalfilter, Schätzfehler), `schlitz_kette.py` → `schlitz_kette.txt` (Softwerte, Sender, Tiefpass, Skalierungen, Speicher, Takte).
**(S)** = Schätzung mit Rechenweg; sonst `Datei:Zeile`. `fpga/` = `/home/kevin/claude-ralph/hnap/fpga/` (nur gelesen), ARCH = `fpga/docs/ARCHITEKTUR.md`, hier = `fpga/tb/ap41/build/out/reports/impl_utilization_hier.rpt`. Grundlage: `ng/sim/schlitz.py` mit `Schlitz(n_pilot=4, n_seite=22)` (44 Träger, 520 Datenzellen, `ng/sim/stufen.py`).

## 0. Ergebnis

- **Der Empfänger passt mit großer Zeitreserve in die vorhandene Kette.** Referenzsymbol ≈ 2 760 Takte (10 % eines Symbols), Datensymbol ≈ 1 030 (4 %), Phasengerade ≈ 1 550, Demapper ≤ 5 720 (256QAM).
  Der Softpuffer ist 0,31 Symbole nach dem Schlitzende voll (L). Bei `CPS_MIN` (8 704 Takte je Symbol) bleiben die Schritte je Symbol unter 32 %, und E1 + E2 (≤ 8 305) passen in die 2 Symbole bis zur nächsten Belegung des Zellpuffers.
- **Keine neue Pufferung für die Frequenzablage.** Ringpuffer (256 Abtastwerte, Reserve 192, ARCH:674-675) und retrospektiver Lader mit NCO (`hnap_rx_load.v:8-13`) korrigieren auch das Referenzsymbol selbst.
  Ablauf: Rohfenster laden → Hälften korrelieren → CORDIC → Frequenzwort = Phase ≪ 9 → dasselbe Fenster gemischt in die FFT laden.
- **Kanalfilter:** W = D_t·V·D_g^H mit reeller, punktsymmetrischer Matrix V und Rampen aus 64. Einheitswurzeln (L). Speicher 4 × 22 × 22 × 18 bit = **1 RAMB36 statt 3,78**; 1 936 reelle Produkte je Schlitz, ≈ 1 150 Takte.
- **Kein Teiler je Zelle:** LLR = (A/n0)·(α·x + β·G) mit x aus z = Y·conj(H)·e^{−jφ}, G = A·|H|² und einer Tafel (harter Index, Bit) → (α, β); bitgleich zu `qam.py` bis 5·10⁻⁸ (L).
  Geteilt wird nur je Schlitz: einmal 1/n0, zweimal in der Phasengerade (vorhandener `hnap_divu`).
- **Aufwand (S):** netto ≈ +1 200 LUT, +1 500 FF, +7 DSP, +1,5 Kacheln. Mit LDPC-Variante A: 43,3 % LUT, 43,2 % BRAM, 19,1 % DSP; fallen `hnap_eq_track` und `hnap_chest` weg: 37,7 % LUT.
  Der heutige schlechteste Pfad (`hnap_demap_soft`, +0,338 ns) entfällt.
- **Nachführung:** Mittelt das Endgerät Hg über K = 7 DL-Referenzen, sinkt der Kanalschätzverlust bei ruhendem Kanal von 0,43…0,64 dB auf 0,08…0,10 dB (L).
  Die Näherung erklärt aber bei QPSK 1/5 nur ≈ 0,6 von ≈ 2,1 dB (§5); die Zerlegung des Verlusts ist zuerst im Modell zu messen.

## 1. Bestehende Module (`fpga/rtl` ist eingefroren: jede Änderung entsteht als Kopie `ng/rtl/ng_<name>.v`)

| Modul (heute) | Fundstelle | NG | Art |
|---|---|---|---|
| `hnap_rate_rx`, `hnap_afifo` | ARCH:764-765 | unverändert | bleibt |
| `hnap_rx_ringbuf` 256 Abtastwerte | ARCH:674-675 | puffert das Referenzsymbol für die Frequenzkorrektur | bleibt |
| `hnap_rx_load` (Mischen θ(t), 454/937 Takte) | `hnap_rx_load.v:8-13,38-39` | Fensterende = Symbolbeginn + 65 (rueck 2, `schlitz.py:104-105`); Rohfenster des Referenzsymbols | bleibt |
| `hnap_fft64` RX (s24, 485 Takte), `hnap_nco` | `hnap_fft64.v:32-33`, `hnap_nco.v:19-21` | unverändert | bleibt |
| `hnap_cordic` (24/26 Takte), `hnap_divu` (25 + FRAC) | `hnap_cordic.v:26-27`, `hnap_divu.v:13-14` | neue Auftraggeber am Arbiter | bleibt |
| `hnap_sync` (S0/S1, CFO aus S0b) | `hnap_sync.v:35-38` | Präambel bleibt (`protokoll_entwurf.md:42`) | bleibt |
| `hnap_chest` (R = e^{−jθ}/A, 40 Träger) | `hnap_chest.v:5-23` | nur noch, solange die RA-Anfrage aus S1 geschätzt wird (`protokoll_entwurf.md:110`) | bedingt entfällt |
| `hnap_eq_track` (8 Piloten, X·R/g, CFO-Regler) | `hnap_eq_track.v:6-27` | ersetzt durch `ng_eq`; CFO-Regler wird zum Kontextfilter aus der Steigung a (§5) | bedingt entfällt |
| `hnap_ctx_ram` 16 × 64 × 36 bit, R[40] in Worten 0…39 | `hnap_ctx_ram.v:3-6` | neue Belegung: Hg-Mittel 22 Worte, Δθ, τ-Filter, n0-Mittel, α | bleibt (Inhalt neu) |
| `hnap_slotctl`, `hnap_slotctl_bs` | hier:205-206 | Referenzauftrag, 13 Datensymbole, Schlitzende, Kontextwahl | ändert |
| `hnap_rx_chain` (Arbiter Lader/CORDIC/divu) | `hnap_rx_chain.v:23-29` | Arbiter zusätzlich für `ng_ref_est`, `ng_eq` | ändert |
| `hnap_cellfifo` 512 × 34 bit | ARCH:915 | Zellpuffer 1K × 36 in `ng_eq` | entfällt |
| `hnap_demap_soft` (liquid, Nachbar-ROM) | `hnap_demap_soft.v:33-48` | `ng_demap_ml` (Max-Log, gewichtet) | entfällt |
| `hnap_softbuf` 2 × 4096 × 8 | `hnap_softbuf.v:4,23` | 2 × 8192 × 6, Adresse {i, j}; Steuerbereich ≥ 288 (SE mit Bündelung 4) | ändert |
| `hnap_viterbi27`, `hnap_ilv_rom` | `ldpc_architektur.md:154-155` | LDPC | entfällt |
| `hnap_descr_crc`, `hnap_rxq_pack` | ARCH:919, 921 | Paketkopf neu: τ in 1/8, Δf, Steigung a, n0, SNR | bleibt / Kopf neu |
| `hnap_timebase` (TA u13), `hnap_ptt`, `hnap_tx_ctl` | `hnap_timebase.v:77,221` | TA = ganzzahliger Teil; `PTT.tail` + 33 (W1 1, Nachlauf G33 32) | bleibt |
| `hnap_symtab` (Typen 0–10) | `hnap_symtab.v:7-9` | Inhalt neu; Typen 11–15 frei für REF, SE, TON, SOND | bleibt (Inhalt neu) |
| `hnap_mapper` (Bins 0…63, liquid-QAM) | `hnap_mapper.v:3-9,24-26` | ROM nach TS 38.211 (`qam.py`), Skala 1/√44; Binfolge 42…63, 1…22; 40 Zellen je Symbol | ändert |
| `hnap_cellmap` (Bins 0…19/44…63, Piloten 2, 7, …) | `hnap_cellmap.v:8-9,70-86` | `ng_cellmap`: Bins 1…22/42…63; Piloten 6, 17, 47, 58; REF = gerade Träger | ersetzt |
| `hnap_ofdm_tx` (Pilot 331 751, PN aus `hnap_mseq`) | `hnap_ofdm_tx.v:6-11,18` | Pilot und REF aus Tafel (316 312); Fenster W1 am Ausgang | ändert |
| `hnap_mseq` (Pilot-PN) | `hnap_ofdm_tx.v:8` | feste Folgen (`schlitz.py:35-48,77`): Tafel mit 44 + 52 bit | entfällt |
| `hnap_rate_tx` (≥ 134 Takte) | `hnap_rate_tx.v:18-21` | davor `ng_txlp` (G33) | bleibt |
| `hnap_top` (`txf_tag`, `TX_DELAY` = 16) | `hnap_top.v:33,226` | `txf_tag − ta_frac` (Zeitvorhalt in 1/8) | ändert |
| `hnap_loop` (Verzögerung, CFO, Rauschen) | `hnap_loop.v:3` | Prüfquelle am Gerät | bleibt |
| **neu** | – | `ng_ref_est`, `ng_wiener` + V-ROM, `ng_eq`, `ng_demap_ml`, `ng_softbuf`, `ng_txlp`, `ng_cellmap` | neu |

## 2. Empfänger: Datenfluss je Schlitz (Takte bei 100 MHz, L `schlitz_kette.txt` E; Latenzen ARCH:688, 806, 808-809, 1198)

| Schritt | Rechnung (`schlitz.py`) | Umsetzung | Takte |
|---|---|---|---:|
| R1 Rohfenster Ref | s0 (:105) | Lader `job_fft = 0`, gemischt mit dem Vorwissen Δθ₀ aus dem Kontext | 454 |
| R2 Hälftenkorrelation | c = Σ s[n+32]·conj s[n] (:107) | 32 komplexe Produkte im Ausgabestrom, Puffer 32 × 32 bit | 10 |
| R3 Ablage | ε = arg c/(2π·32) (:108) | CORDIC-Vektor; Δθ = Δθ₀ + (p18 ≪ 9), eindeutig bis ±4 000 Hz (L) | 25 |
| R4 Ref mischen + FFT | (:111-114) | dasselbe Fenster gemischt (`hnap_rx_load.v:8-13`); Blockexponent e_ref gilt für den ganzen Schlitz | 937 |
| R5 Hg, n0, P | Hg = Y/REF (:115), n0 (:116) | REF = ±1±j: Hg = (±Y_re ± Y_im)/2, nur Vorzeichen; Σ\|Y_ungerade\|², Σ\|Y_gerade\|² | 64 |
| R6 Zeitlage | Steigung, τ (:117-119) | 20 komplexe Produkte + CORDIC; τ = −(p18 ≫ 10) − 16 in 1/8 Abtastwert (L) | 105 |
| R7 Matrixwahl | snr, argmin (:123-124) | ohne log und Teiler: Σ\|Y_g\|²/2 gegen (c + ½)·Σ\|Y_u\|², c = 2,512 / 15,85 / 100 (L) | 10 |
| R8 Wiener | H = W·Hg (:125-129) | Hg' = Hg·e^{+j2π·3g/64}; H' = V·Hg'; H = H'·e^{−j2π·3t/64}; g = \|H\|² | 1 154 |
| D1 Datensymbol m | (:139, 153-155) | FFT; Ausgleich e_s − e_ref (Schieben); z = Y·conj(H) → Zellpuffer; Piloten: z[m] += ±Y_p·conj(H_p) | 1 033 |
| E1 Phasengerade | a, b, Rest, gewichtete Gerade (:140-150) | CORDIC (1 + 14 + 26 + 13 Aufträge), 5 Summen, 2 Divisionen `hnap_divu`, 13 Dreher c_m = e^{−jφ_m} | 1 552 |
| E2 Demapper | (:153-156), `qam.py:42-58` | x + jy = z·c_m; harter Index; LLR = s·(α·x + β·G) | ≤ 5 720 |
| E3 Adresse | f[i + j·Qm] = e[i·E/Qm + j] (`nrldpc.py:113-116`) | Bit i der Zelle j → e = i·520 + j → Softpuffer-Adresse {i[2:0], j[9:0]} | im Strom |

**Zeitverträge.** Datensymbol 1 wird 68 Abtastwerte nach dem Referenzsymbol geladen; bis dahin sind Δθ und H fertig (≈ 2 760 Takte gegen 8 704 bei `CPS_MIN`).
Der Zellpuffer wird frühestens 2 Symbole nach dem Schlitzende wieder beschrieben (Lücke + nächste Referenz; DL `4+15s…17+15s`, UL mit mindestens einer Lücke, ARCH:471-474). E1 + E2 brauchen ≤ 8 305 Takte < 2 × 8 704, ein Zellpuffer reicht also.
Den Lader teilt sich der Schlitz mit `hnap_sync` (Vorrang); der gemessene Rückstau von höchstens 25 Abtastwerten (ARCH:688-690) bleibt weit unter der Reserve von 192.

**Wiener-Filter (L, `schlitz_wiener.txt` 1–3).** Wegen r(Δk) = e^{−jαΔk}·sinc(Δk·6/64) gilt W = D_t·V·D_g^H mit D = diag(e^{−jαk})
und α = 2π·3/64. V = S_hp·(S_pp + σ²I)⁻¹ ist reell (|Im V| < 10⁻¹³) und punktsymmetrisch: V[43−i, 21−j] = V[i, j].

| Speicherform | bit | RAMB36 | reelle Produkte je Schlitz |
|---|---:|---:|---:|
| 4 × 44 × 22 komplex, 2 × s18 | 139 392 | 3,78 | 3 872 |
| V reell, s18 | 69 696 | 1,89 | 1 936 + 264 Rampen |
| **V reell mit Punktsymmetrie (22 × 22 je Matrix, Spiegeladresse)** | **34 848** | **0,95 (2K × 18)** | 1 936 + 264 |

- |V| ≤ 0,38 / 0,56 / 0,70 / 0,80 bei 0 / 8 / 16 / 24 dB, Zeilensumme von |V| ≤ 1,88 (1 Schutzbit). Quantisierung s18 (F = 17…18): relativer Fehler ≤ 2·10⁻⁵ (−94 dB); s12: −58 dB.
- Die Rampen sind Index (3k mod 64) in eine Tafel der 64 Einheitswurzeln (wie `twiddle64.hex`, 32 Worte + Vorzeichen). Die Symmetrie könnte auch die Hälfte der Produkte sparen; bei 1 154 Takten lohnt das nicht.
- Den ROM-Inhalt erzeugt ein Skript aus `Schlitz(n_seite=22).W`, wie beim Basisgraph-ROM (`ldpc_architektur.md:107-111`).

**Softwerte ohne Division (L, `schlitz_kette.txt` A).** Bezeichnungen: u = x/g, Pegel A·c (c ungerade), harter Punkt c_h, nächster
Pegel mit anderem Bitwert c_n. Dann gilt L_k = (g/n0)·[(u − A c_n)² − (u − A c_h)²] = (A/n0)·[α·x + β·G] mit α = ∓2(c_n − c_h),
β = ±(c_n² − c_h²), G = A·g. Der harte Index entsteht aus Vergleichen x > 2t·G (t ganzzahlig, nur Schieben und Addieren).

| Qm | Pegel je Achse | A | Tafel (b, k) | max \|α\| | max \|β\| | Abweichung zu `qam.py` |
|---:|---:|---:|---:|---:|---:|---:|
| 2 / 4 / 6 | 2 / 4 / 8 | 0,70711 / 0,31623 / 0,15430 | 2×1 / 4×2 / 8×3 | 4 / 8 / 16 | 0 / 8 / 48 | ≤ 4,2·10⁻⁸ |
| 8 | 16 | 0,07670 | 16 × 4 | 32 (7 bit) | 224 (9 bit) | 5,2·10⁻⁸ |

**Gewicht und Skala.** Das Gewicht |H|²/n0 steckt schon in x und G; es gibt kein 1/|H|² und kein n0 je Zelle wie `schlitz.py:155-156`. Je Schlitz eine Division: s = K_Qm / Σ|Y_ungerade|² (`hnap_divu`; 22 und A stecken in K_Qm), dann LLR_q = sat6(round(s·(α·x + β·G))), LLR > 0 = Bit 0 (`nrldpc.py:7`).
`ng/sim/ergebnis/ldpc_fest.txt` liegt nicht vor: Es gelten 6 bit (±31) nach `ldpc_architektur.md:87`. Die Schnittstelle passt zum begonnenen Modell `ng/sim/ldpc_fest.py:31-34` (q = sat_WK(rund(S_Qm·λ)), rund = halb weg von null, Reihenfolge e[0…E−1], Verschachteler über die Schreibadresse). Daraus folgt K_Qm = 22·A_Qm·S_Qm; die Skala von Y kürzt sich. S_Qm ist dort vorläufig 4/4/2/1 (`ldpc_fest.py:152-153`); K_Qm ist offen. Normiertes Min-Sum ist gegen einen gemeinsamen Faktor unempfindlich; ein Fehler in n0 wirkt nur über Sättigung bzw. Rundung, die Kombination bei Wiederholungen (HARQ) und die Matrixwahl.

**Softpuffer.** E ≤ 4 160 = 8 × 520 (L). Linear adressiert bräuchten zwei Bänke 2 × 4 160 = 8 320 > 8 192 Plätze; das passt in keine Kachelform. Vorschlag: Adresse {i, j}, je Bank 8 192 × 6 bit, zusammen 98 304 bit = **3 RAMB36** (heute 2), ohne Addierer; der Decoder liest e = i·520 + j mit zwei Zählern.
Option mit 2 RAMB36: 6 Werte je 36-bit-Wort, je Zeile i 87 Worte; dafür braucht der Demapper Qm Sammelregister (≈ 288 FF), weil 520 kein Vielfaches von 6 ist. Ping-Pong wie `hnap_softbuf.v:10-18`.

## 3. Wortbreiten (Vorschlag – im Festkommamodell zu messen)

| Stelle | heute | Vorschlag NG | Begründung |
|---|---|---|---|
| `rx_i/q`, Ringpuffer, NCO | s16.15, Phase u32 (ARCH:741-742) | unverändert | Kette bis zur FFT bleibt |
| FFT-Ausgang | s24 + Blockexponent je Fenster (ARCH:743) | s24, **e je Schlitz** aus dem Referenzsymbol; Datensymbole um e_s − e_ref schieben | z und H brauchen eine gemeinsame Skala über 14 Fenster |
| Y | – | s18 = sat18(rshr(X, 1)) | (S): Normierung auf \|x\| < 2^14 (ARCH:681); Scheitelfaktor ≈ 3 → Effektivwert 2^12,4; belegter Träger ≈ 8·2^12,4·√(64/44) = 2^15,7, je Komponente nach ≫1 ≈ 2^14,2; Reserve 2,8 bit; DSP-Port 18 bit |
| Hg | – | s18 = (±Y_re ± Y_im)/2 | exakt, ohne Multiplizierer |
| Σ\|Y\|² (n0, P) | – | u40 → Mantisse u24 für `hnap_divu` | 22 Summanden zu s18² |
| V | – | s18, F = 17 | \|V\| ≤ 0,80; Fehler −94 dB (L) |
| H | R 2 × s18 + Exponent (ARCH:747) | 2 × s18 in der Skala von Y | Zeilensumme \|V\| ≤ 1,88 → 1 Schutzbit (L) |
| g = \|H\|², G = A·g | g0 u.20 (ARCH:748) | u24 | Mantisse des Produkts s18² |
| z = Y·conj(H) im Zellpuffer | Z = X·R s24.20 (ARCH:749) | 2 × s18 | 1K × 36 = 1 RAMB36 |
| Phase, Dreher c_m | CORDIC s18 (ARCH:746) | φ s18, c_m 2 × s18 (F = 16) | vorhandener CORDIC |
| Pilotsummen z[m] | – | 2 × s24 | Eingang des CORDIC s24 (`hnap_cordic.v:15-20`) |
| x·s, G·s | Zelle s16.13 (ARCH:750) | s18 | danach α, β ganzzahlig (≤ 7 bzw. 9 bit) |
| LLR | Softbit u8 (ARCH:751) | s6, ±31 | `ldpc_architektur.md:87`; ohne `ldpc_fest.txt` offen |
| Sendezelle | s20.8 mit 1/√40 (ARCH:754) | s20.8 mit 1/√44: Einheit 316 312; 256QAM-Achse 363 900 < 2^19 | (L) |
| G33-Koeffizienten | – | s18, F = 17 | max\|h\| = 0,77; Dämpfung bei 100/120 kHz −7,7/−82 dB wie ungerundet (L) |
| Zeitvorhalt | u13 Abtastwerte (`hnap_timebase.v:77`) | u16 = 13.3 (1/8 Abtastwert) | `protokoll_entwurf.md:156-158` |

## 4. Sender

| Teil | Umsetzung | Aufwand (S) |
|---|---|---|
| Träger und Raster | `ng_cellmap`: Bins 1…22 und 42…63, Null 0 und 23…41. Piloten −17, −6, 6, 17 = Bins 47, 58, 6, 17 (`schlitz.py:31`). REF = 22 gerade Träger. Daten: 40 je Symbol, 13 Symbole | ≈ 30 LUT |
| Referenzsymbol | (±1 ± j)·316 312 aus fester Folge (`schlitz.py:46-48`, LFSR x⁹+x⁵+1, Start 0x155), Tafel 44 bit. Zeitbereichsleistung wie ein Datensymbol (22·2 = 44) | Tafel im LUT |
| Piloten | BPSK ±316 312, 13 × 4 = 52 bit (`schlitz.py:77`, Start 0x0B7), fest je Schlitz statt fortlaufender PN | ersetzt `hnap_mseq` |
| Mapper | Bits wie heute sequenziell aus `tx_bit_ram`, dort schon verschachtelt (`ldpc_architektur.md:128-130`). ROM nach TS 38.211 (gerade Bits auf I, ungerade auf Q, `qam.py:1-4`) mit 1/√44; Binfolge wie `schlitz.py:75` | ROM-Inhalt, Zähler |
| IFFT | `hnap_fft64` s27.8, unverändert (ARCH:755) | 0 |
| Fenster W = 1 | Abtastwert 0 des Symbols m = ½·x_m[60] + ½·x_{m−1}[0] (L); am Burstende ½·x_last[0] in die Folgeperiode; ein Register je Komponente in `ng_ofdm_tx` (`hnap_ofdm_tx.v:18`) | ≈ 40 LUT, 40 FF |
| Tiefpass G33 | `ng_txlp` zwischen `ng_ofdm_tx` (s16) und `hnap_rate_tx`. 33 Abgriffe bei 256 kS/s, symmetrisch (17 Werte), fp 90 kHz, fc 98,9 kHz. 16,9 M Produkte/s ungefaltet (8,7 M gefaltet). Ein DSP48 rechnet I und Q nacheinander: 66 Takte je Abtastwert < 128 (`CPS_MIN`). Danach sat16 | 1 DSP, ≈ 150 LUT (SRL 33 × 32 bit), 120 FF |
| Zeitvorhalt 1/8 | Ganzzahliger Teil wie heute im Sendezähler (`hnap_timebase.v:221`). Bruchteil: `txf_tag = tx_idx_r + tx_p_r − ta_frac` (`hnap_top.v:226`), 1/8 Abtastwert = 1 Wort bei 2,048 MS/s. Übernahme nur bei ruhendem Sender (wie ARCH:554-559) | ≈ 10 LUT |

Die Gruppenlaufzeit von G33 beträgt 16 Abtastwerte (62,5 µs, L); sie verschiebt `LAT_LOOP`, `UL_OFFSET_SMP` und den PTT-Nachlauf (Abgleich am Gerät, ARCH:399-400). Ungünstigste Überhöhung Σ\|h\| = 2,02 (+6,1 dB, L); für das bandbegrenzte Signal viel kleiner, aber nicht gerechnet.
Laut `ng/sim/ergebnis/spektrum_form.txt` hält W1 + G33 bei N = 22 eine Reserve von 15,7 dB zur Maske, bei EVM −36,8 dB.

## 5. Nachführung gegen den Schätzverlust bei kleinem Signal-Rausch-Abstand

**Wie viel die Kanalschätzung erklärt (L, `schlitz_wiener.txt` 4).** MSE bei einem Weg mit Fensterrampe 2 (Leiterkanal,
`leiter_messung.py:45`); Verlust genähert als 10·lg(1 + MSE·Es/N0).

| Stufe | Es/N0 (1 %) | Matrix | Kanal allein | ICI der Restablage (L, `schlitz_kette.txt` D) | gemessen gesamt | unerklärt |
|---|---:|---:|---:|---:|---:|---:|
| QPSK 1/5 | −0,31 dB | 0 dB | 0,43 dB | 0,15 dB (424 Hz) | ≈ 2,1 dB¹ | ≈ 1,5 dB |
| QPSK 1/2 / 64QAM 3/4 / 256QAM 3/4 | 2,78 / 16,48 / 21,50 dB | 0 / 16 / 24 dB | 0,48 / 0,60 / 0,64 dB | 0,11 / 0,08 / 0,08 dB | 1,07 / 0,86 / 0,94 dB (`leiter.txt:6,13,16`) | 0,48 / 0,18 / 0,22 dB |

¹ `stufenleiter.txt:2` (504 Zellen, ideal, −2,44 dB) gegen `leiter.txt:4` (520 Zellen, geschätzt, −0,31 dB). Die Blockgröße ist
nicht dieselbe, der Wert ist nur grob.

Die Ablagestreuung (390…610 Hz bei 0…−2 dB) stammt aus `schlitz.txt:14-22` (40 Träger), zwischen den Messpunkten linear interpoliert. Bei QPSK 1/5 bleiben ≈ 1,5 dB unerklärt. Kandidaten: Ausreißer in der Phasengerade (`schlitz.py:143` setzt „kein Umlauf“ voraus), Matrixwahl nach verrauschtem n0 (±0,93 dB Streuung aus 22 Trägern, L), Fehler der Näherung.
Zerlegen lässt sich der Verlust mit `Schlitz.empfange(h_ideal, cfo_ideal)` (`schlitz.py:96-99`).

**Mittelung über K Schlitze** (ruhender Kanal, Phase je Schlitz ausgerichtet; L): Kanalverlust bei K = 1 / 2 / 4 / 7: 0,43 / 0,25 / 0,14 / 0,08 dB (QPSK 1/5) bzw. 0,64 / 0,33 / 0,17 / 0,10 dB (256QAM 3/4).
Die vier festen Matrizen liegen dabei bis auf 0,01 dB an der exakten Wiener-Lösung. K = 7 entspricht einem Filter mit α = 1/4.

| Größe | Endgerät (hört die BS dauernd) | Basisstation (hört jedes UE nur in dessen Schlitzen) | PL | PS |
|---|---|---|---|---|
| Frequenzablage | Vorwissen Δθ im Kontext (NCO des Laders), je Schlitz nachgeführt mit der Feinablage aus der Steigung a: Δf = a/(2π)·3 764,7 Hz, eindeutig bis ±1 882 Hz, Δθ += k·a18·2^14/68 (L). Die Hälftenschätzung dient nur zu Akquisition und Plausibilität. Ohne die Streuung von 390…610 Hz gewinnt QPSK 1/5 ≈ 0,15 dB (L) | Vorwissen je UE-Kontext. Das UE führt seine Sendefrequenz nach dem DL; den Rest korrigiert das Nachführungs-Element (±512 Hz, `protokoll_entwurf.md:160`). Messwert a je Schlitz | Messung, Kontextfilter (α als Schiebung), Anwendung im selben Schlitz | Frequenzbefehle, LO/VCTCXO (ARCH:176), Rücksetzen nach Befehlen |
| Zeitlage | τ je DL-Referenz (1/8) → Filter; Fenster nur an Schlitzgrenzen in ganzen Abtastwerten verschieben. Toleranz ±2 Abtastwerte (`schlitz.txt:6-8`) | τ je UE und Schlitz in den Empfangsdeskriptor; Fenster fest im BS-Raster (ARCH:661-662) | Messung, Filter (UE) | TA-Schleife α = 1/4, Befehl ab \|Fehler\| > 2/8 (`protokoll_entwurf.md:157`) |
| Kanal | Hg über die DL-Referenzen mitteln (4 je Teilrahmen, ≈ 4 ms Abstand). Vorher die gemeinsame Phase ausrichten (1 CORDIC + 22 Drehungen). Voraussetzung: Die BS sendet alle vier DL-Referenzen immer, wie heute die Piloten (ARCH:821), ohne Vorcodierung und mit festem Pegel | Hg je UE-Kontext über dessen Schlitze (≥ 17 ms Abstand). Phase und Pegel (Leistungsregelung) springen zwischen Bursts; erst nach Messung mit Doppler und Phasenrauschen einschalten, Vorgabe α = 1 | Hg-Mittel 22 Worte je Kontext; Matrixwahl nach gemitteltem SNR | α je Kontext; Rücksetzen bei Pause > T_max, nach Leistungsbefehl, nach AGC-Wechsel |
| Rauschleistung n0 | Mittel über die DL-Referenzen; Rücksetzen bei AGC-Wechsel | **Gemeinsam für alle UE** über alle UL-Schlitze, weil Kette und Verstärkung fest sind (`protokoll_entwurf.md:159`) | Mittel, Matrixwahl, Skala s | SNR-Bericht, Stufenwahl (`protokoll_entwurf.md:146-152`) |
| Phasengerade | je Schlitz neu (Phasenrauschen), keine Mittelung | ebenso | E1 | – |

Aufteilung nach `protokoll_entwurf.md:210-221`: Was innerhalb eines Schlitzes wirkt, liegt im PL; Regelschleifen mit Befehlen an das UE liegen im PS. Die Kontextfilter gehören ins PL, weil das Vorwissen schon vor R8 desselben Schlitzes gebraucht wird;
zwischen zwei DL-Schlitzen liegen 4 ms, die Fristen des PS liegen im ms-Bereich (ARCH:179-184).

## 6. Aufwand gegen Reserve und Zeitrisiko

Ist: 21 183 LUT, 21 557 FF, 55,5 Kacheln, 35 DSP (`impl_utilization.rpt:35,40,106,121`). LDPC-Variante A ohne deren Demapper-Zeile (`ldpc_architektur.md:147-156`): +642 LUT, +933 FF, +3,5 Kacheln, 0 DSP.

| Block (S) | LUT | FF | DSP | Kacheln | Rechenweg |
|---|---:|---:|---:|---:|---|
| `ng_ref_est` (R1–R7) | 450 | 400 | 1 | 0 | LUTRAM 32 × 32 + 64 × 36 60, Vorzeichenaddierer 40, Summen \|Y\|² 80, Ablauf 100, Matrixwahl 60, CORDIC-Anschluss 30, Rest 80 |
| `ng_wiener` (R8) + V-ROM | 300 | 250 | 2 | 1 | Rampentafel 36, Hg'/H-Speicher 90, Spiegeladressen 40, Ablauf 80, Runden 60 |
| `ng_eq` (D1, E1, Zellpuffer) | 650 | 700 | 2 | 1 | Exponentausgleich 80, Pilotsummen 50, z[m]/c_m 45, 5 Summen 48 bit 150, Division mit Vorzeichen 60, Ablauf 150, Rest 115 |
| `ng_demap_ml` (E2, E3) | 400 | 400 | 4 | 0 | Drehung 2 DSP, Skala 1, α·x + β·G 1; harter Index 60, Tafel 30, Runden/Sättigen 20, Ablauf 100, Rest 190 |
| `ng_softbuf` 2 × 8192 × 6 | 60 | 20 | 0 | 3 | §2 |
| Ablaufsteuerung, Arbiter (`ng_slotctl*`, `ng_rx_chain`) | 250 | 250 | 0 | 0 | Referenzauftrag, Schlitzende, Kontextwahl |
| `ng_txlp`, Fenster, `ng_cellmap`/Tafeln, TA 1/8 | 260 | 183 | 1 | 0 | §4 |
| Summe + 25 % (wie `ldpc_architektur.md:144`) | ≈ 2 950 | ≈ 2 750 | 10 | 5 | |
| entfällt `hnap_demap_soft` (OOC, ARCH:1186) | −1 707 | −1 242 | −3 | −1 | 2 RAMB18 |
| entfällt Speicher `hnap_softbuf` + `hnap_cellfifo` | −30 | 0 | 0 | −2,5 | `hnap_softbuf.v:23`, ARCH:915 |
| **netto (sicher)** | **+1 213** | **+1 508** | **+7** | **+1,5** | |
| mit LDPC A → Belegung | 23 038 = 43,3 % | 23 998 = 22,6 % | 42 = 19,1 % | 60,5 = 43,2 % | |
| bedingt: `hnap_eq_track` (hier:201), `hnap_chest` (hier:197) | −3 004 | −2 325 | −2 | −2,5 | wenn die RA-Anfrage ein Referenzsymbol bekommt |
| → Belegung dann | 20 034 = 37,7 % | 21 673 = 20,4 % | 40 = 18,2 % | 58 = 41,4 % | |

Ein gemeinsames komplexes Rechenwerk (2 DSP) für R8, D1 und E2 würde 4 DSP sparen, weil die drei zeitlich getrennt laufen (§2); bei 185 freien DSP lohnt der zusätzliche Arbiter nicht.

**Zeitrisiko.** Die sechs schlechtesten Pfade von `clk_fpga_0` liegen in `hnap_demap_soft` (+0,338…+0,483 ns, `impl_timing.rpt:235-596`); der schlechteste geht von der harten Entscheidung zur Adresse des Nachbar-ROM (RAMB18), 9 Stufen, 8,704 ns.
Mit `ng_demap_ml` entfallen sie; danach folgen `u_rxq` mit +0,537 ns (`impl_timing.rpt:667`) und `u_sync` mit +0,576 ns (`:746`). Regeln für die neuen Module: harten Index registriert bilden, (α, β)-Tafel im LUT, keine BRAM-Adresse aus mehrstufiger Logik (genau das ist der heutige Pfad);
alle DSP mit A-, B-, M- und P-Register; Ziel nach OOC-Synthese WNS ≥ +1,5 ns (heute wurden aus +1,5 ns OOC nach dem Routen +0,338 ns, ARCH:1188).

## 7. Vor dem RTL im Festkommamodell zu messen, Risiken

1. **Zerlegung des Schätzverlusts** mit `h_ideal`/`cfo_ideal` je Stufe (QPSK 1/5, QPSK 1/2, 64QAM 3/4, 256QAM 5/6). Bei QPSK 1/5 sind ≈ 1,5 dB unerklärt (§5); erst danach lohnt die Nachführung.
2. **Wortbreiten §3** gegen Gleitkomma an den Schwellen: Y-Skalierung (rshr 1), Blockexponent je Schlitz, V s18 oder s12, z s18, LLR 6 bit mit K_Qm je Stufe – zusammen mit `ldpc_fest` (W_K, Skala; liegt noch nicht vor).
3. **Phasengerade:** gewichtet mit `hnap_divu` oder ungewichtet mit festen Konstanten (det = 13·650 − 78² = 2 366); Ausreißer bei kleinem SNR.
4. **Mittelung** von Kanal, n0 und Ablage in einem Kanalmodell mit Doppler und Phasenrauschen (`schlitz.kanal` hat beides nicht): α je Rolle, Ausrichtung der Phase zwischen Bursts an der BS.
5. **Frequenznachführung aus a:** Schleifenverstärkung, Fangbereich, Umschaltung auf die Hälftenschätzung.
6. **Sender:** Spitzen nach W1 + G33 (Sättigung s16), EVM in Festkomma, Abgleich der Gruppenlaufzeit (16 Abtastwerte). Reicht `TX_DELAY` = 16, wenn der Bruchteil bis −7/8 und die Latenz von G33 dazukommen? Prüfen wie in AP-40.
7. **Zellreihenfolge** für Bitgleichheit Modell ↔ RTL festlegen: Frequenz aufsteigend (`schlitz.py:75`) oder FFT-Folge. Vorschlag: wie `schlitz.py`.

**Risiken und Widersprüche**
- `protokoll_entwurf.md` rechnet mit 40 Trägern (468 Zellen, SE = 36 Zellen; Zeilen 3, 46, 87); bei 44 Trägern sind es 520 Zellen und SE = 40. Die RA-Anfrage (144 Zellen, geschätzt aus S1) passt nicht zum neuen Raster.
- SE0–SE3 (DL 0–3) brauchen die Referenz aus DL 4, 4 Symbole später; 340 Abtastwerte sind mehr als der Ringpuffer (256). Abhilfe: Y der SE-Symbole mit Vorwissen Δθ in den Zellpuffer legen (Platz 520…695 von 1 024).
- `ng_eq` muss 1, 9 oder 13 Datensymbole je Referenz verarbeiten (SE, Systemblock DL 49–58, Schlitz).
- Die Zahlen in `schlitz.txt` (Ablage, Zeitlage) gelten für 40 Träger.
- Alle Aufwandszahlen sind Schätzungen. Die Zeitreserve nach dem Routen zeigt erst ein Bau.
