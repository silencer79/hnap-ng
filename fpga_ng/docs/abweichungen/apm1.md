# Abweichungen und Präzisierungen – AP-M1 (Festkomma-Golden-Model Sendekette + Grundbausteine)

Stand: 2026-11-23. Bezug: `ARCHITEKTUR.md` (ARCH) §6.1, §6.3, §6.4; `IMPLEMENTIERUNGSPLAN.md` (PLAN) §3 AP-M1.
ARCH und PLAN wurden nicht geändert. Alle Zahlen stammen aus `tb/apm1/run.py` bzw. `tb/apm1/sweep_format.py`.

## A1 – Zahlenformat der Sendekette (Abweichung von ARCH §6.1, §6.3, §6.4)

**ARCH:** TX-Zelle s18.6, IFFT intern s25.6 (`hnap_fft64`, `DW` = 25), Drehfaktoren s18.16.
**Model (normativ, `tx.FMT_M1`):** TX-Zelle **s20.8** (`round(Pegel·α·g_data·8196·256)`), IFFT intern **s27.8**
(`DW` = 27), Drehfaktoren der Sende-IFFT **s20.18** (`TWF` = 18). Ausgang unverändert: Abschneiden zur Null auf
s16, sättigend. Das ARCH-Format bleibt als `tx.FMT_ARCH` wählbar (`tx.py … --arch-format`).

**Grund:** Das harte Kriterium „I12 (`I16 >> 4`) in höchstens 0,1 % der Werte verschieden“ ist mit den
ARCH-Startwerten nicht erreichbar; ARCH §16 Nr. 11 nennt die Breiten ausdrücklich Startwerte ohne Simulationslauf.
Messreihe (`python3 tb/apm1/sweep_format.py`; alle 10 Sätze gegen `s7_time_i16.txt`; F = Nachkommabits der Zelle):

| F | DW | TWF | max \|ΔI16\| | I16 verschieden gesamt | I12 verschieden gesamt | größter I12-Anteil je Satz | Satz | FFT-Überläufe |
|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 6 | 25 | 16 | 1 | 3,147 % | 0,2116 % | **0,2585 %** | dl_mcs1 | 0 |
| 7 | 25 | 16 | 1 | 2,614 % | 0,1639 % | 0,2025 % | dl_mix | 0 |
| 8 | 27 | 16 | 1 | 2,341 % | 0,1460 % | 0,1759 % | dl_mix | 0 |
| 10 | 29 | 16 | 1 | 2,353 % | 0,1429 % | 0,1738 % | dl_mix | 0 |
| 6 | 25 | 17 | 1 | 2,441 % | 0,1607 % | 0,2011 % | dl_mcs1 | 0 |
| 6 | 25 | 18 | 1 | 2,187 % | 0,1475 % | 0,2011 % | dl_mcs1 | 0 |
| 6 | 25 | 22 | 1 | 2,232 % | 0,1517 % | 0,2011 % | dl_mcs1 | 0 |
| 7 | 25 | 17 | 1 | 1,585 % | 0,1054 % | 0,1723 % | dl_mcs1 | 0 |
| 7 | 25 | 18 | 1 | 1,347 % | 0,0817 % | 0,1264 % | dl_mcs1 | 0 |
| 7 | 25 | 20 | 1 | 1,227 % | 0,0771 % | 0,1379 % | dl_mcs1 | 0 |
| 8 | 26 | 17 | 1 | 1,092 % | 0,0609 % | 0,0747 % | dl_mcs2 | 0 |
| **8** | **27** | **18** | 1 | 0,802 % | 0,0426 % | **0,0467 %** | dl_mix | 0 |
| 8 | 27 | 20 | 1 | 0,478 % | 0,0245 % | 0,0402 % | dl_mcs6 | 0 |
| 9 | 28 | 18 | 1 | 0,765 % | 0,0352 % | 0,0460 % | dl_mcs0 | 0 |
| 12 | 31 | 30 | 1 | 0,092 % | 0,0037 % | 0,0115 % | dl_mcs2 | 0 |

Befund:

- \|ΔI16\| ≤ 1 gilt in jedem Format; es geht nur um den Anteil.
- Mehr Nachkommabits der Zelle allein helfen nicht (Zeilen 1–4): ab F = 8 begrenzen die **Drehfaktoren s18.16**
  (relativer Fehler je Multiplikation bis 1,1·10⁻⁵, bei Zeitwerten von einigen tausend LSB also einige 0,01 LSB).
  Breitere Drehfaktoren allein helfen ebenso wenig (Zeilen 5–7): bei F = 6 begrenzt die Zellenrundung.
- Jeder Fehler e (in I16-LSB) verschiebt einen Wert mit Wahrscheinlichkeit ≈ \|e\| über eine Ganzzahlgrenze; ein
  Sechzehntel davon trifft eine I12-Grenze. Für 0,1 % I12 muss der I16-Anteil unter 1,6 % liegen.
- Kleinste Kombination, die in allen 10 Sätzen unter 0,1 % bleibt: F = 8 mit TWF = 17 (0,075 %, 13 von höchstens
  17 zulässigen Werten in `dl_mcs2` – kaum Abstand). Gewählt ist **F = 8, TWF = 18** (0,047 %, Faktor 2 Abstand).
- `DW` = 27 statt 26: mit F = 8 ist die Schranke Σ\|X_k\| ≤ 40·95 400·4·√2 = 21,6·10⁶ < 2²⁵, `DW` = 26 würde für die
  Standardbelegung reichen. 27 erhält die Eigenschaft des ARCH-Formats, dass auch eine Belegung aller 64 Träger
  nicht überlaufen kann (34,5·10⁶ < 2²⁶).

**Folgen für andere Pakete** (nicht von AP-M1 umgesetzt, weil fremde Dateien):

| Betroffen | Heute | Nötig für `FMT_M1` |
|---|---|---|
| AP-01 `rtl/rom/const_{qpsk,qam16,qam64,qam256}.hex` | `{I[17:0], Q[17:0]}` s18.6 (gleich `FMT_ARCH`, 0 Abweichungen) | `{I[19:0], Q[19:0]}` s20.8; Vorschlag in `tb/apm1/rom_request/const_*_s20p8.hex` |
| AP-01 `rtl/rom/twiddle64.hex` | s18.16 (gleich `fft64.twiddle_table(16)`, bleibt für die Empfangs-FFT) | zusätzlich s20.18 für die Sende-IFFT; Vorschlag `tb/apm1/rom_request/twiddle64_tx_s20p18.hex` |
| AP-14 `hnap_fft64` | Parameter `DW`, `INVERSE`; Kriterium „`DW` 24 vorwärts und 25 invers“ | zusätzlicher Parameter Drehfaktor-Nachkommabits (`TWF`); Ebene B für (24, vorwärts, 16) und **(27, invers, 18)**. Ein 27 × 20-bit-Produkt braucht mehr als ein DSP48E1 (25 × 18) oder zwei Takte; die Sende-IFFT hat dafür Zeit (ein Symbol = 68 Abtastwerte ≥ 8704 Takte) |
| AP-13/AP-20/AP-21 | `cell_i/q[17:0]`, Pilot ±82 938 | `cell_i/q[19:0]`, Pilot ±331 751 (`tb/apm1/rom_request/pilot_s20p8.txt`) |

Wird stattdessen am ARCH-Format festgehalten, ist `tx.FMT_ARCH` das Model dafür (bitgenau definiert, s0–s6 exakt,
\|ΔI16\| ≤ 1); das I12-Kriterium von AP-M1 ist dann mit 0,17…0,26 % je Satz **nicht erfüllt**.

## A2 – `hnap_fft64` (Präzisierung ARCH §6.3)

Radix-2 DIT, Eingang `in_idx` an Adresse `bitrev6(in_idx)`, Butterfly `p = (w·b + 2^(TWF−1)) >> TWF` (Rundung halb
aufwärts, arithmetische Schiebung), `a' = a + p`, `b' = a − p`, Umlauf auf `DW` bit mit Flag `ovf`.
Drehfaktoren `round(cos/sin(2πt/64)·2^TWF)`, t = 0…31, Wortbreite TWF + 2. Vollständig in `model/hnap_fxp/fft64.py`.
Gemessen gegen DFT in double (3000 Blöcke inkl. Vollausschlag): relativ zum Blockmaximum 2,5·10⁻⁵ (vorwärts, DW 24),
5,0·10⁻⁶ (invers, DW 27, TWF 18), 1,4·10⁻⁵ (invers, DW 25, TWF 16); Grenze von AP-14: 2⁻¹⁴ = 6,1·10⁻⁵.

## A3 – `hnap_cordic` (Präzisierung/Ergänzung ARCH §6.3)

- Vorrotation um π, **Blocknormierung** (gemeinsame Linksschiebung s = 0…23, bis max(\|x\|, \|y\|) ≥ 2²³) plus
  2 Schutzbits, interne Breite 30 bit, Winkelakkumulator 24 bit (2²⁴ ≙ 2π), 18 Iterationen mit abschneidender
  Schiebung, Gewinnausgleich `(v·79594 + 2^16) >> 17`.
- **Ergänzung:** Der Vektormodus liefert den Betrag zusätzlich als Mantisse `mag_m` (u28) mit Exponent `exp` (u5):
  Betrag = `mag_m / 2^(exp+2)`. Ohne Normierung wäre die Phase kleiner Eingänge unbrauchbar, und ein ganzzahliger
  Betrag kann unterhalb von etwa 5000 schon wegen seiner Auflösung nicht auf 10⁻⁴ relativ stimmen.
  Gemessen (199 997 Fälle inkl. Achsen, Vollausschlag, Beträge ab 1): Phase max. 2,04·10⁻⁵ rad; Betrag aus
  Mantisse/Exponent max. 1,95·10⁻⁶ relativ über alle Fälle; ganzzahliger Betrag `mag` max. 3,2·10⁻⁵ für Beträge
  ≥ 2¹⁴, darunter max. 0,53 LSB absolut.
- Phase +π erscheint als −2¹⁷; Eingang (0, 0) liefert Phase 0, Betrag 0 und das Flag `zero`.
- Rotationsmodus: Ausgang s25, gewinnkompensiert, gerundet; gemessen Fehler ≤ 2·10⁻⁵·\|v\| + 0,70 LSB.
- Taktzahl: 22 statt 20 geschätzt (Normierung und Gewinnausgleich je ein Takt).

## A4 – `hnap_divu` (Präzisierung/Ergänzung ARCH §6.3)

`q = floor(n·2^frac / d)` (Abschneiden), Rest `r`, `ovf` bei Quotient ≥ 2²⁴ (q = 2²⁴ − 1), `dbz` bei d = 0
(q = 2²⁴ − 1, `ovf` = 1). **Ergänzung:** Instanzparameter `frac` (0…24 Nachkommabits des Quotienten); `frac` = 0 ist
die im Plan genannte Ganzzahldivision. 24 + `frac` Schritte in der seriellen Fassung (`divu_serial`).

## A5 – `hnap_nco` (Präzisierung ARCH §6.1/§6.3)

Sinus-ROM `clamp(round(sin(2πi/1024)·32768), ±32767)` (identisch zu `rtl/rom/sin1024.hex` aus AP-01, 0 Abweichungen).
`mix_down`: `yi = sat16((xi·c + xq·s + 2^14) >> 15)`, `yq = sat16((xq·c − xi·s + 2^14) >> 15)`; Phase wird nach dem
Mischen fortgeschaltet; `phase_at(θ_ref, Δθ, Δn) = (θ_ref + Δθ·Δn) mod 2³²` für `hnap_rx_load`.

## A6 – `hnap_rx_ringbuf` / Fenster von `hnap_rx_load` (Präzisierung ARCH §5.4)

Fenster (end, n) = Indizes end − n + 1 … end (Endindex eingeschlossen), Adresse = Index mod 256. Gültig, solange
`(t_wr − 1 − end) mod 2³² ≤ 256 − n`. Energie E = Σ(i² + q²), exakt (u38 bei n = 64, Vollausschlag = 2³⁷).

## A7 – Sendekette: was das Model als Eingang nimmt

- Datenslots und ULCTRL: Kanalbytes aus `s1_fecin_bytes.txt` (inkl. CRC; das Model prüft CRC16/CRC8 nur mit).
- DLCTRL aus `dl_assign.txt`, Sync-Info aus den Verstärkungen (Vektor: 0x80/0x80), Association Request aus
  `rachuserid`/`try` der Kopfzeile – diese drei Kanäle rechnet das Model ab s0 selbst.
- UL: welche Symbole gesendet werden, kommt aus `ul_symbol_alloc.txt` (Spalte `alloc` = DATA). Die Herleitung der
  Belegung aus den Slot-Zuweisungen gehört zu AP-16/AP-22.
- Präambeln: eigene Tabelle (IDFT in double, `trunc(8196·x)`), 0 Abweichungen gegen alle S0a/S0b/S1-Datensätze der
  Vektoren und gegen `rtl/rom/preamble_i16.hex`.
- UE-Altdaten (ARCH §11 Nr. 8): Vorgabe Null; `ue_no_clear=True` bildet die Referenz nach und stimmt dann ohne Maske
  in allen Stufen.
