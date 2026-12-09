# AP-M3 – Festlegungen, Präzisierungen und Abweichungen (Festkomma-Golden-Model Empfangs-Frontend)

Stand: 2026-11-23. ARCHITEKTUR.md und IMPLEMENTIERUNGSPLAN.md sind unverändert. Normativ sind ab jetzt
`model/hnap_fxp/{sync, chest, eq_track, rx_frontend, rx_top}.py`; `nco.py` und `ringbuf.py` (AP-M1) sind unverändert.
Messwerte: `tb/apm3/RESULT.md`. Kürzel wie im PLAN.

## 1. Dateien

| Datei | Inhalt | normativ für |
|---|---|---|
| `model/hnap_fxp/sync.py` | Zustandsautomat SEEK → S0a → S0b → S1, Metriken, CFO-Schätzung | `hnap_sync` (AP-24) |
| `model/hnap_fxp/chest.py` | Kanalglättung mit `chest_proj.hex`, `R = e^{−jθ}/A` | `hnap_chest` (AP-25) |
| `model/hnap_fxp/eq_track.py` | Entzerrer, Pilot-Fit, Regler, Kontextzustand | `hnap_eq_track`, `hnap_ctx_ram` (AP-26) |
| `model/hnap_fxp/rx_frontend.py` | Fenster laden (Blocknormierung, Mischen), FFT, Verdrahtung | `hnap_rx_load` (Ergänzung zu AP-19), AP-27 |
| `model/hnap_fxp/rx_top.py` | Ablauf UE (`UeRx`), BS (`BsRx`), Sync allein (`SyncRun`); Erwartungsdateien | `hnap_slotctl`, AP-27, AP-28 |
| `tb/apm3/{run.py, result_md.py, sync_float.py, Makefile}` | Abnahme; `sync_float.py` ist eine Gleitkomma-Nachbildung nur für die Pegelprüfung | – |

Die Module lesen `rtl/rom/{s0_sign, s1_sign, s0_weight, chest_proj, pilot_fit_w, pilot_pn}.hex` (AP-01) direkt.
Zusätzlich zum PLAN: `tb/apm3/sync_float.py`, `result_md.py`.

## 2. Fenster laden – Ergänzung zu `ringbuf.load` / `hnap_rx_load` (betrifft AP-19)

`rx_frontend.load_window(rb, end, mix)`:

1. `w` = die 64 Rohwerte `end−63 … end`; `E = Σ i² + q²` über die **Rohwerte** (u38).
2. **Blockexponent** `e = max(0, 14 − bitlen(m))`, `m` = ODER über `|i|`, `|q|` aller 64 Werte (0…14). Jeder Wert
   wird vor dem Mischen um `e` nach links geschoben; danach gilt max |Komponente| < 2^14 (bei `e = 0` nur < 2^15).
3. **Roh vor `mix_from`:** `mix = (n_ref, θ_ref, Δθ, mix_from)`. Abtastwerte mit Index `< mix_from` bleiben
   ungemischt, die übrigen laufen durch `nco.mix_down` mit `θ_ref + Δθ·(t − n_ref)`. Nötig, weil das erste
   S1-Fenster bei `round(tau') ≥ 5` vor den S0b-Index zurückreicht und die Referenz dort mit Frequenz 0 mischt.
   `ringbuf.load` mischt alle Werte linear und kennt keinen Blockexponenten.
4. `X = fft64(x)` (s24, vorwärts). Wahrer Wert in der Skala s24.15 von ARCH §6.1: `X / 2^e`.

In RTL sind das zwei Durchläufe über 64 Ringpuffer-Adressen (ODER/Energie, dann Laden). Größter Rückgriff ist das
CFO-Fenster (68 Abtastwerte); bei 256 Einträgen bleiben 188 Abtastwerte Rechenverzug.

## 3. Sync-Metriken – Festlegung zu ARCH §6.1 (offener Punkt des PLAN §6)

Entschieden: exakte Akkumulation, danach **Mantisse + Exponent**, Betrag per CORDIC, ganzzahlig exakter Vergleich.

| Größe | Format |
|---|---|
| `E` | u38, Rohwerte |
| `P` (S0), `Q` (S1) | exakt akkumuliert (≤ s55 je Komponente), dann Mantisse s23 (`>> sh`, arithmetisch); Wert = Mantisse · 2^(sh − 2e) |
| Schwellen | `THR_DET = round(22,4·2^16) = 1 468 006`, `THR_SYNC = round(19,2·2^16) = 1 258 291` (u21.16) |
| Vergleich | `mag_m · 2^(16 + sh − 2e − exp − 2) > THR · E` mit `(mag_m, exp)` aus `cordic.vector`; die Schiebung wird auf die Seite gelegt, auf der sie nach links geht |

- Die Form `|P|² > 501,76·E²` aus ARCH §6.5 entfällt. `E = 0` ergibt „keine Detektion“.
- `dt = round(tau_hat)` wird nicht gebildet: der Timer steht nach der Detektion immer auf ≥ 64, S0a folgt beim
  nächsten Abtastwert (D04 §4.4).
- `tau'`: beide Mantissen auf den größeren Exponenten gebracht, Summe s24, CORDIC-Phase s18,
  `round(tau') = sgn·((|phase| + 4096) >> 13)`. **Sonderregel:** `phase = −2^17` und Imaginärteil ≥ 0 → `+16`.
- S1: zusätzlich `|phase| ≤ 13107` (0,1π = 13107,2 Einheiten). `E0` ist die Energie des letzten SEEK-Fensters.
- **Pegelunabhängigkeit:** Skalierung des Eingangs um 2^j ändert keine Mantisse. Gemessen von Vollausschlag bis
  −60 dB in 10-dB-Schritten: 7378/7378 Ereignisfolgen gleich der Gleitkomma-Nachbildung.

## 4. CFO-Schätzung

`t0 = Σ_{i<32} w[i]·conj(rc[i])·rc[i+32]` über die Rohwerte `n−67 … n−4`, exakt. Mantisse `z0` (s24),
Grobphase `ph0` = CORDIC. Feinphase: `z_j = Mantisse_s24(z_{j−1}²)`, j = 1…6; `phk` = CORDIC-Phase von `z_6`;
`m = ((ph0 << 6) − phk + 2^17) >> 18`; `A = phk + (m << 18)`; `Δθ = A << 3`. NCO-Phase 0 für den Abtastwert `n + 1`.
Begründung und Messwerte: RESULT C2.

## 5. Kanalschätzung

Rechenweg im Kopf von `chest.py`. Festlegungen: `G = X·S1` (die beiden Normierungsfaktoren heben sich auf);
Betrag als u25-Ganzzahl des CORDIC, blockweise auf 17 bit gebracht; Phase entrollt, Geradenanteil
`b = ((yp[39] − yp[0])·105 + 2048) >> 12` abgezogen und nach der Projektion wieder addiert; Projektor genau nach
`docs/abweichungen/ap01.md` §4; Kehrwert über `divu(2^23, d, frac = 17)`; gemeinsamer Blockexponent; Drehung über
`cordic.rotate`. Ergebnis je Kontext: 40 × (s18, s18) und `rexp = e + nb` (s7, rechnerisch −1…37; in den Vektoren 7…8).
`R_float = R·2^(rexp − 25)` in der Skala von `q3_sync_R.txt`.

## 6. Entzerrer und Regler

Rechenweg im Kopf von `eq_track.py`. Abweichend von den Startwerten in ARCH §6.1:

| Größe | ARCH | Model |
|---|---|---|
| Zwischenwert `Z = X·R` | – | s24.20, `sat24(rshr(X·R, 20 + e_s − rexp))` |
| `p0` | s18 | s24 (2^24 = 2π, Umlauf) |
| `p1` | s24 (6 Zusatzbits) | s24-Einheiten je Träger, Filter `(19661·neu + 45875·alt + 2^15) >> 16` |
| Gain `g` | u16.14 | u.20 (`g0`), Steigung mit 6 Zusatzbits; Kehrwert u17.14 über `divu(2^20, g, frac = 14)` |
| Regler | `Δθ += 0,1·wrap(p0 − φ')/(Δsym·64)` | `Δθ += (wrap24(p0 − φ')·K + 2^15) >> 16`, `K = floor((262144 + 5d)/(10d))` |
| entzerrte Zelle | s16.13 | s16.13, `sat16((x·ig + 2^20) >> 21)` – unverändert |

Kontextzustand: `R[40]`, `rexp`, `θ`, `Δθ`, `n_ref`, `p0`, `p1`, `g0`, `g1`, `nsym`, `last_pilot`, `first_pilots`,
PN-Index (0…254). Reset-Werte: `p0 = p1 = g1 = 0`, `g0 = 2^20`.

## 7. Nachzuziehen in ARCH §6.1 / §6.5 (Vorschlag, nicht editiert)

- RX-FFT-Ausgang: s24 mit Blockexponent `e` je Fenster statt „s24.15 unnormiert“.
- Zeile „Sync-Metriken“: Abschnitt 3 dieses Dokuments.
- `hnap_rx_load`-Job: zusätzlich `mix_from`; Ausgang zusätzlich `e`.
- `hnap_sync`: Detektion als `|P| > 22,4·E` (Mantisse/CORDIC) statt `|P|² > 501,76·E²`.
- Phasen `p0`/`p1` s24; `R` mit `rexp` s7.

## 8. Ablauf (rx_top.py)

**UE.** Epoche: Akzeptanzindex `s` → `(sf 0, sym 62)` beginnt bei `s + 1`, Fensterende des ersten Symbols `s + 68`.
`rx_offset = (s + 1) mod 68`, 68 statt 0. Nach `(sf 0, sym 47)` Reset; die erste SEEK-Auswertung liegt beim
**nächsten** Abtastwert (Timer der Referenz steht nach dem Reset im Callback auf 68), danach im 64er-Raster –
gegen den Dump bestätigt. CFO-Filter ab dem zweiten Sync: `Δθ = alt + (((neu − alt)·13107 + 2^13) >> 14)`.
Die MCS eines Slots kommt wie in der Software aus der Konfiguration: Zeile
`(n − 68·sym − 67) div 4352` von `dl_assign.txt` (n = Fensterende des letzten Slot-Symbols).

**BS.** Je BS-Symbol 68 Abtastwerte mit `(rx_subframe, rx_symbol, alloc_user)` aus den Kopfzeilen von `b0`
(= Zuweisung der MAC). RA-Fenster `(sf 0, sym ≥ 48)`: Suchkontext neu, `rach_timing = offset + 68·(rx_symbol − 53)`
mit `offset` = Lage von `s + 1` im BS-Symbol (68 am Symbolende). RA-Symbol mit Fensterende `s + 68`, nur wenn dieser
Index im RA-Fenster liegt und die Referenz ihn noch einspeist (`rach_timing ≤ 0`: volle Symbole; sonst
`rach_timing mod 68` Abtastwerte je Symbol). `rach_timing < 0` → verworfen. Bei richtiger CRC wird der Kontext an
die Nutzernummer gebunden (Parameter `userid`, in den Sätzen 2); danach gilt für jedes Nutzersymbol
`n_ref` = Symbolbeginn, Fensterende = Symbolbeginn + 67, `θ += 68·Δθ` nur für verarbeitete Symbole.
Soft-Reset und PN-Reset wie `H/phy/phy_bs.c:601-608`.

**Vergleichsmodi.** `extra_step` (= `COMPAT.nco_extra_step`, ARCH §5.4): ein NCO-Schritt zusätzlich nach der
Akquisition, außer wenn `s` der letzte Abtastwert des 68er-Blocks ist. `compat` (= `last_cell_erasure`, AP-M2).
**Neu, nur im Model:** `cfo_raster` bildet das 256-LSB-Raster von `nco_crcf_constrain` für negative Frequenzworte
und Korrekturen nach (`sync.constrain_ref`); Vorgabe aus, nicht für die PL vorgesehen (RESULT C1).
Ohne `extra_step` und `compat` bleiben die dekodierten Bytes gleich (RESULT Z1).

## 9. Erwartungsdateien der Ebene B

`python3 model/hnap_fxp/rx_top.py ue <r0> <ziel> [--assign dl_assign.txt] [--userid N] [--mcs N]` bzw.
`… bs <b0> <ziel> [--mcs N] [--userid N]` schreibt

| Datei | Inhalt |
|---|---|
| `f0_events.txt` | je Sync-Auswertung und Symbol eine Zeile `key=value` (Mantissen, Phasen, `e`, `dtheta`) |
| `f1_R.txt` | je Akquisition 40 × `re im` (s18), Kopf `abs rexp dtheta`; Folge n = 0…39 ↔ Bin 44…63, 0…19 |
| `f2_cells_q.txt` | je Symbol 64 × `I Q` (s16.13), Kopf `abs sf sym rx_subframe rx_symbol` |
| `f3_ctx.txt` | Kontextzustand nach jedem Symbol (`p0 p1 g0 g1 dtheta theta nsym last_pilot`) |
| `m1…m5` | wie `rx_backend.write_expect` (AP-M2) |

`f0` und `f3` sind Textzeilen, nicht im Datensatzformat. `make -C tb/apm3 expect` erzeugt Beispiele.

## 10. Taktbedarf (SCHÄTZUNG, nicht simuliert)

Je Symbol: Laden 2 × 64, FFT ≈ 600, 40 komplexe Produkte, 8 + 40 CORDIC-Läufe (≈ 22), 40 Divisionen (38 Schritte),
80 Produkte: ≈ 3500 Takte, bei 128 Takten je Abtastwert stehen 8704 je Symbol zur Verfügung. Kanalschätzung einmal je
Akquisition: 40 + 40 CORDIC, 2 × 400 Produkte, 40 Divisionen (41 Schritte): ≈ 4500 Takte vor dem ersten Symbol
(68 Abtastwerte später).
