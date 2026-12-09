# RESULT – AP-19 `hnap_nco`, `hnap_rx_ringbuf`, `hnap_rx_load`

Erzeugt von `tb/ap19/ap19_report.py` aus dem Lauf `make -C tb/ap19 all` vom 2026-11-24 21:44. Alle Zahlen sind gemessen (Dateien unter `tb/ap19/build/`); erfüllt/nicht erfüllt stammt aus den Exit-Codes und Vergleichsberichten des Laufs, nicht aus diesem Skript.

**Gesamtergebnis: alle Kriterien erfüllt** (Exit-Code von `make all`: 0).

## 1. Abnahmekriterien des Plans (PLAN §3, Zeile AP-19)

| Plan-Kriterium | Ergebnis | Messwert |
|---|---|---|
| Ebene B exakt (gegen `nco.py`, `ringbuf.py`) | erfüllt | NCO: 62191/62191 Worte, 0 Abweichungen. Lader, amtlicher Satz (`ringbuf.py gen`, Rohdaten `dl_mcs0/r0_rxin_i12.txt`, 494 Fenster): Laderausgabe 31616/31616 Worte, 0 Abweichungen; FFT-Ausgang 31616/31616 Worte, 0 Abweichungen; Ergebnisworte (Energie, valid, θ_next) 494/494 Worte, 0 Abweichungen. Satz „basic“ (1110 Fenster): 71040/71040 Worte, 0 Abweichungen / 55424/55424 Worte, 0 Abweichungen / 1110/1110 Worte, 0 Abweichungen. Echtzeit-Satz „rt“ (901 Fenster): 57664/57664 Worte, 0 Abweichungen / 55808/55808 Worte, 0 Abweichungen / 901/901 Worte, 0 Abweichungen |
| NCO-Index bitgenau zur Formel `((θ + 2^21) >> 22) & 0x3ff` über einen vollen Umlauf und negative Frequenzworte | erfüllt | 20191 Phasenwerte aus `nco.py gen`: Formel gegen Model-Spalte 0 Abweichungen; DUT-Ausgang `out_idx` unabhängig vom Model nachgerechnet: 62191 Werte, 0 Abweichungen (sin gegen ROM: 0, cos gegen ROM: 0), 1024 verschiedene Indexwerte. Datensätze mit vollem Umlauf aller 1024 Indizes: 2 mit positivem, 2 mit negativem Frequenzwort (von je 5/5); Phasenüberläufe über 2^32: 556 aufwärts, 556 abwärts; 3072 Umschaltpunkte (θ = i·2^22 + 2^21 − 1, +0, +1) |
| Fenster mit beliebigem Endindex inkl. Ringüberlauf | erfüllt | amtlicher Satz: 494 Fenster, davon 131 mit Überlauf der 8-bit-Adresse, 4 über den Umlauf des 32-bit-Index, 229 am ältesten zulässigen Rand (Ende = t_wr − 193), 262 am jüngsten (Ende = t_wr − 1). Satz „basic“: 1110 Fenster, 242 / 5 / 167 / 154, dazu 279 ungültige Fenster (überschrieben bzw. noch nicht geschrieben; `res_ok` = Model-`valid`), 290 ohne Mischen, 244 Rohausgaben ohne FFT, 100 Fenster zum selben Abtastwert |
| Energie `E` exakt | erfüllt | Vergleich gegen `RingBuf.energy` in den Ergebnisworten (oben). Unabhängige Nachrechnung Σ i² + q² aus den Stimulusdateien: amtlich 494 Fenster / 0 Abweichungen, basic 1110 / 0, ext 1142 / 0. Darunter E = 0: 189 Fenster, E = 2^37 (Vollausschlag, 64 × (−32768, −32768)): 79 Fenster; größter Wert 137438953472 |

## 2. Alle Kriterien des Laufs

| Nr. | Kriterium | Ergebnis | Prüfungen | fehlgeschlagen |
|---|---|---|---|---|
| K0 | Vektorbestand `ref/vectors` unverändert (238 Einträge, PLAN §1 Regel 7) | erfüllt | 1 | 0 |
| K1 | `hnap_nco` Ebene B exakt gegen `nco.py` (sin/cos, `mix_down`, `mix_up`, Akkumulator) | erfüllt | 10 | 0 |
| K2 | NCO-Index bitgenau zur Formel `((θ + 2^21) >> 22) & 0x3ff`, voller Umlauf, negative Frequenzworte | erfüllt | 15 | 0 |
| K3 | `hnap_rx_ringbuf` + `hnap_rx_load` Ebene B exakt gegen `ringbuf.py`/`nco.py`/`fft64.py` | erfüllt | 21 | 0 |
| K4 | Fenster mit beliebigem Endindex inkl. Ringüberlauf (Abdeckung gezählt) | erfüllt | 14 | 0 |
| K5 | Energie `E` exakt (inkl. 0 und Vollausschlag 2^37, unabhängig nachgerechnet) | erfüllt | 11 | 0 |
| K6 | drei Werkzeugstufen je RTL-Datei (iverilog, verilator, xvlog), Testbenches mit `--tb` | erfüllt | 5 | 0 |
| K7 | Strobe-Vertrag: 128 fest und 390/391 identisch; NCO dicht/Zufallspausen; Reset mitten im Auftrag | erfüllt | 40 | 0 |
| K8 | Taktzahlen und Budget (PLAN §1 Regel 6) | erfüllt | 30 | 0 |
| K9 | Negativproben (verfälschter Sollwert/Stimulus → Exit-Code ≠ 0) | erfüllt | 20 | 0 |
| K10 | Mutationstest des RTL (jede Mutation erkannt) | erfüllt | 7 | 0 |
| K11 | Ergänzungen des Laders (Blockexponent, `mix_from`) exakt gegen `rx_frontend.load_window` (AP-M3) | erfüllt | 27 | 0 |

K0–K5 und K6–K8 gehen auf den Plan zurück (§3 Zeile AP-19, §1 Regeln 3–7). K9–K11 sind Zusätze dieses Pakets; sie gehen ebenfalls hart in den Exit-Code ein. K11 hängt an `model/hnap_fxp/rx_frontend.py` (AP-M3, zum Zeitpunkt des Laufs noch nicht abgenommen) – siehe OFFEN Nr. 1.

## 3. Testsätze

Sollwerte kommen ausschließlich aus dem Golden-Model (`ap19_prep.py` ruft es auf und packt die Worte). Benutzter Model-Stand (SHA-256):

```
5288b68d2eca0a0e16f7e73c35d517c16579c56b99f8f7d0c36e63e2f3d849bc  model/hnap_fxp/nco.py
b6211573265473d120c042fc3965f2d54107ca09f6745a30893a5e6f70fe72c5  model/hnap_fxp/ringbuf.py
40c8ef7d08c6253ec539cc5b2e67876c5ee8049714c59f8e6b7106b87f48f636  model/hnap_fxp/fft64.py
72b432b3671702198c4f61d49a9e7ba9d9808d9d6e39fcad668cd5261e6d7598  model/hnap_fxp/rx_frontend.py
```

NCO-Satz (`nco.py gen --n 20000 --seed 1` + `nco.mix_up`): 62191 Fälle = 20191 Index-/Akkumulatorfälle (10 Frequenzworte, davon 5 negativ, inkl. ±2^22, 0x7fffffff, −2^31; nur der erste Wert je Datensatz setzt die Phase, danach läuft der Akkumulator des DUT) + 20000 `mix_down` + 20000 `mix_up` + 2000 Bypass-/Mischfälle im Wechsel (1333 Bypass); 2338 Fälle mit Sättigung am Ausgang; in 14360 Fällen wird die Phase einen Takt vorher über `in_set` ohne `in_valid` geladen.

| Satz | Quelle | Betrieb | Abtastwerte | Fenster | mit FFT | roh | gemischt | ungültig | Adr.-Überlauf | 2^32-Umlauf | E = 0 | E = 2^37 | Exponent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| win | `ringbuf.py gen --n 500 --seed 1 --raw dl_mcs0/r0_rxin_i12.txt` (unverändert) | angehalten | 12000 | 494 | 494 | 0 | 494 | 0 | 131 | 4 | 0 | 0 | 0…0 |
| basic | `ap19_prep.py gen basic`, Rohdaten `dl_mix` | angehalten | 14000 | 1110 | 866 | 244 | 820 | 279 | 242 | 5 | 189 | 79 | 0…0 |
| rt | `ap19_prep.py gen rt`, Rohdaten `dl_mcs6` | Echtzeit | 14000 | 901 | 872 | 29 | 679 | 0 | 226 | 2 | 62 | 133 | 0…0 |
| ext | `ap19_prep.py gen ext`, Rohdaten `dl_mcs3` | angehalten | 14000 | 1142 | 1142 | 0 | 911 | 307 | 274 | 8 | 125 | 54 | 0…14 |

- **angehalten** (`+gate=1`): der Abtasttakt ruht, solange ein fälliger Auftrag wartet oder läuft. Das ist die Lesevorschrift des Models (`ringbuf.py`: „Die Fenster werden nach dem Schreiben von t_wr − 1 gelesen“) und nach dem Kern-Vertrag zulässig (nur ein Mindestabstand der Strobes ist garantiert). Nur so sind Fenster am Rand der Gültigkeit (Ende = t_wr − 193) und ungültige Fenster eindeutig prüfbar: der amtliche Satz enthält Fenster auf aufeinanderfolgenden Abtastwerten, und Lader + FFT brauchen 937 Takte, also gut 7 Abtastwerte bei 128 Takten.
- **Echtzeit** (`+gate=0`): der Abtasttakt läuft frei, fällige Aufträge warten in einer Schlange, bis der Lader frei ist (retrospektive Verarbeitung, ARCH §5.4); Fensterende höchstens 64 Abtastwerte zurück, 221 Aufträge auf unmittelbar aufeinanderfolgenden Abtastwerten.
- Alle Sätze: Abtastindex startet kurz vor 2^32 und läuft über. Abschnitte der eigenen Sätze: Rohdaten (I12 << 4), Zufall über den ganzen Bereich, Vollausschlag-Ecken, Stille, Dauer-Vollausschlag (−32768, −32768), leise Pegel, größter Betrag genau −2^k. `n_ref` bis ±2^31 vom Fenster entfernt, Δθ über den ganzen s32-Bereich inkl. 0, 0x7fffffff, −2^31.
- Im Satz „ext“ sind X, e und E die Rückgabewerte von `rx_frontend.load_window`. Die Sollwerte der Laderausgabe (FFT-Eingang) gibt das Model dort nicht heraus; `ap19_prep.py` setzt sie aus `nco.mix_down`/`nco.phase_at` nach der Definition im Kopf von `rx_frontend.py` zusammen und bricht ab, wenn `fft64.py` daraus nicht exakt das X des Models macht.

## 4. Strobe-Vertrag, Reset (K7)

| Lauf | Strobe | Betrieb | Aufträge | Takte gesamt | Resets mitten im Auftrag | Ausgaben identisch zu |
|---|---|---|---|---|---|---|
| win_m0 | 128 fest | angehalten | 494 | 1996323 | 0 | – |
| win_m1 | 390/391 | angehalten | 494 | 5140023 | 0 | win_m0 |
| basic_m0 | 128 fest | angehalten | 1110 | 2704280 | 0 | – |
| basic_m1 | 390/391 | angehalten | 1110 | 6375867 | 0 | basic_m0 |
| basic_m0_rst | 128 fest | angehalten | 1110 | 2727574 | 202 | basic_m0 |
| rt_m0 | 128 fest | Echtzeit | 901 | 1792065 | 0 | – |
| rt_m1 | 390/391 | Echtzeit | 901 | 5465227 | 0 | rt_m0 |
| ext_m0 | 128 fest | angehalten | 1142 | 2852917 | 0 | – |
| ext_m1 | 390/391 | angehalten | 1142 | 6521354 | 0 | ext_m0 |
| ext_m1_rst | 390/391 | angehalten | 1142 | 6540350 | 158 | ext_m0 |

„Identisch“ = `cmp` der drei Ausgabedateien (Laderausgabe, FFT-Ausgang, Ergebnisworte) ohne Unterschied. Im Echtzeitlauf mit 128 Takten fielen 196 Strobes in die Kopierphase eines Auftrags (gleichzeitiges Schreiben und Lesen des Rings). Reset-Läufe: abwechselnd 30 Takte (Kopierphase) und 200 Takte (Ausgabephase) nach der Annahme; der Auftrag wird neu gestellt, Ringpuffer und FFT bleiben unberührt.

`nco_hs0`: 62191 Fälle, Latenz 7…7 Takte, kleinster Abstand zweier Übernahmen 6 Takte, 0 Resets mitten in der Rechnung, 373153 Takte gesamt.

`nco_hs1`: 62191 Fälle, Latenz 7…7 Takte, kleinster Abstand zweier Übernahmen 6 Takte, 0 Resets mitten in der Rechnung, 431115 Takte gesamt.

`nco_hs1_rst`: 62191 Fälle, Latenz 7…7 Takte, kleinster Abstand zweier Übernahmen 6 Takte, 647 Resets mitten in der Rechnung, 434104 Takte gesamt.

## 5. Taktzahlen und Budget (K8)

| Größe | Messwert | Bezug |
|---|---|---|
| `hnap_nco`: Übernahmetakt → Takt mit `out_valid` | 7…7 Takte, datenunabhängig | – |
| `hnap_nco`: Takte je Abtastwert bei dichtester Folge | 6 | ARCH §6.3 schätzt 4 (Abweichung C1) |
| `hnap_rx_load`: Annahmetakt → Takt mit `done` (ohne Warten auf die FFT) | 454…454 Takte in allen 8 Läufen | 65 Kopieren + 1 + 64 × 6 + 4 |
| Lader + `hnap_fft64`: Annahme → FFT-`done` (ohne Wartezeit) | höchstens 937 Takte | ein Symbol = 68 Abtastwerte × 128 = 8 704 Takte |
| Echtzeit, 128 Takte: größter Rückstau zwischen Fälligkeit und Annahme | 25 Abtastwerte | Ring hält 192 Abtastwerte Reserve für ein 64er-Fenster |
| Echtzeit, 390/391 Takte: größter Rückstau | 5 Abtastwerte | – |
| Echtzeit: längstes Warten des Laders auf die FFT | 417 / 417 Takte (128 / 390) | FFT 485 Takte |
| Echtzeit: Fenster mit `res_ok` = 0 | 0 von 901 (Teil des Vergleichs) | Budget-Assertion: kein Fenster überschrieben |
| FFT-Überlauf (`ovf`) | 0 in allen Läufen (sonst `$fatal`) | Eingang s16, Ausgang ≤ 64 · 2 · 2^15 = 2^22 < 2^23 |

## 6. Negativproben (K9) und Mutationstest (K10)

Negativproben: je eine Datei mit genau einem gekippten Bit bzw. einem fehlenden Wort; erwartet Exit-Code ≠ 0, die unverfälschte Kontrollprobe Exit-Code 0. Einzelergebnisse in Abschnitt 10 (Zeilen `K9`).

Mutationstest (`ap19_mut.py`): 34 Mutationen an Kopien der drei RTL-Dateien, je Mutation NCO-Satz + Kurzsätze `sbasic`/`srt`/`sext`. Erkannt: 34, unerkannt: 0 (-), Fehler beim Übersetzen: 0; unverändertes RTL besteht alle vier Läufe: ja.

| Mutation | erkannt von |
|---|---|
| `nco_idx_ohne_rundung` | nco,sbasic,srt,sext |
| `nco_cos_versatz_255` | nco,sbasic,srt,sext |
| `nco_abschneiden_statt_runden` | nco,sbasic,srt,sext |
| `nco_saettigung_unten` | nco,sbasic,srt,sext |
| `nco_saettigung_oben` | nco,sbasic,srt,sext |
| `nco_akku_plus_1` | nco,sbasic,srt,sext |
| `nco_vorzeichen_i` | nco,sbasic,srt,sext |
| `nco_vorzeichen_q` | nco,sbasic,srt,sext |
| `nco_summe_nicht_geladen` | nco,sbasic,srt,sext |
| `nco_bypass_wirkungslos` | nco,sbasic,srt,sext |
| `nco_set_ohne_valid` | nco |
| `rb_t_wr_ohne_plus_1` | sbasic,srt,sext |
| `rb_tiefe_128` | sbasic,srt,sext |
| `ld_fenster_62` | sbasic,srt,sext |
| `ld_gueltig_rand_alt` | sbasic,sext |
| `ld_gueltig_immer` | sbasic,sext |
| `ld_betrag_ohne_plus_1` | sext |
| `ld_exponent_stufe` | sext |
| `ld_exponent_ende` | sext |
| `ld_dn_bit31` | sbasic,srt,sext |
| `ld_mul_a_schieben` | sbasic,srt,sext |
| `ld_mix_from_vorzeichen` | sext |
| `ld_mix_from_steht` | sext |
| `ld_energie_ohne_q` | sbasic,srt,sext |
| `ld_energie_37_bit` | sbasic,srt,sext |
| `ld_energie_nach_schiebung` | sext |
| `ld_ohne_schiebung` | sext |
| `ld_fft_start_frueh` | sbasic,srt,sext |
| `ld_phase_nicht_gesetzt` | sbasic,srt,sext |
| `ld_theta_next_start` | sbasic,srt,sext |
| `ld_wartet_nicht_auf_fft` | sbasic,srt,sext |
| `ld_kopie_versetzt` | sbasic,srt,sext |
| `ld_roh_als_fft` | sbasic,srt |
| `ld_vorzeichen_erweiterung` | sbasic,srt,sext |

## 7. Schnittstellen

```
hnap_nco #(ROM_FILE = "sin1024.hex")
  clk, rst
  in_set, in_theta[31:0]      Phase aus in_theta statt aus dem Akkumulator (ohne in_valid: Akkumulator laden)
  dtheta[31:0]                Frequenzwort s32
  in_valid, in_ready          Übernahme bei beiden = 1; in_ready im Ruhezustand und im letzten Rechentakt
  in_up                       0 = mix_down (y = x·e^-jθ), 1 = mix_up
  in_bypass                   1 = y = x; die Phase läuft weiter
  in_i, in_q [15:0]           s16.15
  out_valid, out_i, out_q     7 Takte nach der Übernahme, ein Takt, kein Gegendruck
  out_theta, out_idx[9:0], out_sin, out_cos   Phase, Tabellenindex, ROM-Werte desselben Abtastwerts
  theta[31:0]                 Akkumulator = Phase des nächsten Abtastwerts

hnap_rx_ringbuf #(TW = 32)
  clk, rst
  smp_stb, t_abs[TW-1:0], in_i, in_q [15:0]   Schreiben an Adresse t_abs[7:0]
  rd_addr[7:0] -> rd_i, rd_q [15:0]           Leselatenz 1 Takt, read-first
  t_wr[TW-1:0]                                t_abs + 1 des letzten Schreibens (nach Reset 0)

hnap_rx_load #(TW = 32, DW = 24, ROM_FILE = "sin1024.hex")     (enthält eine hnap_nco-Instanz)
  clk, rst
  job_valid, job_ready        Übernahme bei beiden = 1; job_ready nur im Ruhezustand
  job_end[TW-1:0]             Index des letzten Fensterwerts (Fenster = job_end-63 … job_end)
  job_mix_en                  1 = mischen mit θ(t) = job_theta + job_dtheta·(t − job_nref)
  job_nref[TW-1:0], job_theta[31:0], job_dtheta[31:0]
  job_fft                     1 = an hnap_fft64 (wartet auf fft_busy = 0, fft_start mit dem 64. Wert); 0 = nur out_raw_valid
  job_norm                    1 = Blockexponent e (rx_frontend.load_window), gemischt wird x << e
  job_from_en, job_mix_from[TW-1:0]   1 = mischen nur für t >= job_mix_from
  rb_addr[7:0], rb_i, rb_q, rb_t_wr[TW-1:0]   zum Ringpuffer
  fft_busy; out_fft_valid, out_raw_valid, out_idx[5:0], out_re, out_im [DW-1:0], fft_start
  busy, done (ein Takt)
  res_energy[37:0]            Σ i² + q² der 64 Rohwerte
  res_exp[3:0]                Blockexponent (0 ohne job_norm)
  res_ok                      alle 64 Werte waren beim Lesen geschrieben und nicht überschrieben
  res_theta_next[31:0]        job_theta + job_dtheta·(job_end + 1 − job_nref)
```

Simulation: `ROM_FILE` muss vom Arbeitsverzeichnis aus gültig sein (iverilog: `-P<tb>.ROM_FILE=\"/abs/pfad/rtl/rom/sin1024.hex\"`), wie `TW_FILE` bei `hnap_fft64`.

## 8. Synthese (informativ, kein Abnahmekriterium)

`make -C tb/ap19 synth` (Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns; Schätzung nach Synthese, nicht platziert):

```
[hnap_nco]
WNS_NS=3.996
LUT=215
LUTRAM=0
FF=227
DSP=1
RAMB=1
CARRY4=22
[hnap_rx_load]
WNS_NS=3.426
LUT=830
LUTRAM=55
FF=511
DSP=2
RAMB=1
CARRY4=88
[hnap_rx_ringbuf]
WNS_NS=
LUT=1
LUTRAM=0
FF=32
DSP=0
RAMB=1
CARRY4=8
```

`hnap_rx_load` enthält `hnap_nco`. Die Zahlen können älter sein als der Simulationslauf oben (eigenes Ziel).

## 9. Abweichungen, OFFEN

Abweichungen und Präzisierungen gegenüber ARCH §5.4/§6.1/§6.3/§6.5 stehen in `docs/abweichungen/ap19.md` (C1 NCO-Schnittstelle und 6 statt 4 Takte, C2 Ringpuffer, C3 Auftrag des Laders mit `n_ref`/`θ_ref` statt `θ_start`, C4 Ergänzungen nach AP-M3, C5 Prüfbetrieb „angehalten“). ARCH und PLAN wurden nicht editiert, das Model nicht geändert.

OFFEN:

1. **Abhängigkeit von AP-M3.** `job_norm`, `job_from_en` und die Rohausgabe folgen `rx_frontend.load_window` im oben genannten Stand; AP-M3 war beim Lauf nicht abgenommen. Ändert AP-M3 die Definition (Exponent, `mix_from`), schlägt K11 fehl und `hnap_rx_load` ist nachzuziehen. Die Plan-Kriterien (K1–K5) hängen daran nicht.
2. **ARCH nachziehen:** Auftrag des Laders (§6.5: `{n_end[7:0], mix_en, θ_start, Δθ}`), Zeit des NCO (§6.3: 4 Takte), DSP-Bedarf (§7: `hnap_nco` 1 + Energie im Lader 1, nach Synthese bestätigt; die 5 DSP der Zeile gelten laut ARCH §6.1 für `hnap_sync`).
3. **Indexbreite.** Model und RTL rechnen mit 32-bit-Abtastindizes; `hnap_timebase` liefert `t_abs[47:0]`. Der Auftraggeber (AP-24/AP-27) schließt die unteren 32 bit an. Alle Vergleiche sind Differenzen modulo 2^32 und setzen Abstände unter 2^31 Abtastwerten voraus (2,3 Stunden bei 256 kS/s). Nicht gegen `hnap_timebase` simuliert.
4. **Nach Reset/Neustart der Zeitbasis** gilt `t_wr` = 0 und der Ring behält seinen alten Inhalt; `res_ok` kann dann für Fenster vor dem ersten Schreiben 1 sein (das Model verhält sich gleich). Der Auftraggeber darf erst Fenster anfordern, deren 64 Werte seit dem Reset geschrieben wurden (die Referenz wertet frühestens nach 64 Abtastwerten aus).
5. **Echtzeit-Budget des Auftraggebers.** Lader + FFT brauchen 937 Takte je Fenster, bei 128 Takten je Abtastwert also gut 7 Abtastwerte. Folgen von Aufträgen auf aufeinanderfolgenden Abtastwerten (Detektion, S0a) stauen sich; gemessener Rückstau im Testsatz siehe Abschnitt 5. Die Schranke für die echte Auftragsfolge von `hnap_sync` ist Sache von AP-24/AP-27; `res_ok` = 0 meldet ein zu spät gelesenes Fenster.
6. **Fensterlänge** ist fest 64 (das Model erlaubt 1…256); andere Längen braucht nach ARCH kein Auftraggeber.
7. **Synthese** nur out-of-context geschätzt; ob Vivado das ROM als RAMB18 und die Fensterkopie als verteiltes RAM ableitet, steht in Abschnitt 8, Timing im Gesamtentwurf ist offen.

## 10. Einzelprüfungen (`build/checks.txt`)

```
K0 PASS sha256_238 rc=0,eintraege=238
K6 PASS lint_hnap_nco rc=0(soll:0)
K6 PASS lint_hnap_rx_ringbuf rc=0(soll:0)
K6 PASS lint_hnap_rx_load rc=0(soll:0)
K6 PASS lint_tb_nco rc=0(soll:0)
K6 PASS lint_tb_load rc=0(soll:0)
K1 PASS model_nco_gen rc=0(soll:0)
K1 PASS prep_nco rc=0(soll:0)
K3 PASS model_ringbuf_gen rc=0(soll:0)
K3 PASS prep_win rc=0(soll:0)
K3 PASS prep_basic rc=0(soll:0)
K3 PASS prep_rt rc=0(soll:0)
K11 PASS prep_ext rc=0(soll:0)
K9 PASS prep_sbasic rc=0(soll:0)
K10 PASS prep_srt rc=0(soll:0)
K10 PASS prep_sext rc=0(soll:0)
K1 PASS nco_faelle N=62191(soll:>=60000)
K1 PASS nco_mix_down_faelle N_MIX=20000(soll:>=20000)
K1 PASS nco_mix_up_faelle N_UP=20000(soll:>=20000)
K1 PASS nco_saettigung_faelle N_SAT=2338(soll:>=1)
K1 PASS nco_phase_laden_ohne_abtastwert N_PRE=14360(soll:>=1000)
K2 PASS index_faelle N_IDX=20191(soll:>=20000)
K2 PASS index_formel_gegen_model_abweichungen N_IDX_FORMULA_BAD=0(soll:0)
K2 PASS index_alle_1024_werte N_IDX_DISTINCT=1024(soll:1024)
K2 PASS voller_umlauf_positives_frequenzwort N_REC_POS_FULL=2(soll:>=1)
K2 PASS voller_umlauf_negatives_frequenzwort N_REC_NEG_FULL=2(soll:>=1)
K2 PASS negative_frequenzworte_datensaetze N_REC_NEG=5(soll:>=5)
K2 PASS phasenumlauf_aufwaerts N_WRAP_UP=556(soll:>=1)
K2 PASS phasenumlauf_abwaerts N_WRAP_DOWN=556(soll:>=1)
K2 PASS umschaltpunkte N_EDGE=3072(soll:>=3072)
K4 PASS win_fenster N_JOB=494(soll:>=400)
K4 PASS win_ueberlauf_8bit_adresse N_ADDR_WRAP=131(soll:>=50)
K4 PASS win_umlauf_32bit_index N_T32_WRAP=4(soll:>=1)
K4 PASS win_rand_aeltestes_fenster N_EDGE_OLD=229(soll:>=20)
K4 PASS win_rand_juengstes_fenster N_EDGE_NEW=262(soll:>=20)
K4 PASS basic_fenster N_JOB=1110(soll:>=400)
K4 PASS basic_ueberlauf_8bit_adresse N_ADDR_WRAP=242(soll:>=50)
K4 PASS basic_umlauf_32bit_index N_T32_WRAP=5(soll:>=1)
K4 PASS basic_rand_aeltestes_fenster N_EDGE_OLD=167(soll:>=20)
K4 PASS basic_rand_juengstes_fenster N_EDGE_NEW=154(soll:>=20)
K4 PASS basic_ungueltige_fenster N_INVALID=279(soll:>=100)
K4 PASS basic_ohne_mischen N_NOMIX=290(soll:>=50)
K4 PASS basic_rohausgabe_ohne_fft N_RAW=244(soll:>=50)
K4 PASS basic_mehrere_fenster_je_abtastwert N_SAME_JW=100(soll:>=10)
K5 PASS basic_energie_null N_E_ZERO=189(soll:>=1)
K5 PASS basic_energie_vollausschlag_2^37 N_E_MAX=79(soll:>=1)
K5 PASS basic_energie_maximum E_MAX=137438953472(soll:137438953472)
K11 PASS ext_fenster N_JOB=1142(soll:>=400)
K11 PASS ext_blockexponent N_NORM=1005(soll:>=200)
K11 PASS ext_exponent_min EXP_MIN=0(soll:0)
K11 PASS ext_exponent_max EXP_MAX=14(soll:14)
K11 PASS ext_mix_from N_FROM=698(soll:>=100)
K11 PASS ext_mix_from_im_fenster N_FROM_INSIDE=255(soll:>=30)
K3 PASS rt_fenster N_JOB=901(soll:>=400)
K3 PASS rt_auftraege_auf_folgeabtastwerten N_CONSEC=221(soll:>=50)
K1 PASS iverilog_nco rc=0(soll:0)
K9 PASS iverilog_nco_neg rc=0(soll:0)
K3 PASS iverilog_win rc=0(soll:0)
K3 PASS iverilog_basic rc=0(soll:0)
K3 PASS iverilog_rt rc=0(soll:0)
K11 PASS iverilog_ext rc=0(soll:0)
K9 PASS iverilog_sbasic rc=0(soll:0)
K9 PASS neg_dateien rc=0(soll:0)
K1 PASS nco_hs0 rc=0(soll:0)
K1 PASS nco_hs0_vergleich_cmp soll=62191,verglichen=62191,abweichungen=0
K2 PASS dut_index_gegen_formel rc=0(soll:0)
K2 PASS dut_index_faelle N=62191(soll:>=60000)
K2 PASS dut_index_abweichungen BAD_IDX=0(soll:0)
K2 PASS dut_sinus_gegen_rom_abweichungen BAD_SIN=0(soll:0)
K2 PASS dut_cosinus_gegen_rom_abweichungen BAD_COS=0(soll:0)
K2 PASS dut_index_alle_1024_werte IDX_DISTINCT=1024(soll:1024)
K3 PASS win_m0 rc=0(soll:0)
K3 PASS win_m0_vergleich_ld soll=31616,verglichen=31616,abweichungen=0
K3 PASS win_m0_vergleich_fo soll=31616,verglichen=31616,abweichungen=0
K3 PASS win_m0_vergleich_rs soll=494,verglichen=494,abweichungen=0
K3 PASS basic_m0 rc=0(soll:0)
K3 PASS basic_m0_vergleich_ld soll=71040,verglichen=71040,abweichungen=0
K3 PASS basic_m0_vergleich_fo soll=55424,verglichen=55424,abweichungen=0
K3 PASS basic_m0_vergleich_rs soll=1110,verglichen=1110,abweichungen=0
K3 PASS rt_m0 rc=0(soll:0)
K3 PASS rt_m0_vergleich_ld soll=57664,verglichen=57664,abweichungen=0
K3 PASS rt_m0_vergleich_fo soll=55808,verglichen=55808,abweichungen=0
K3 PASS rt_m0_vergleich_rs soll=901,verglichen=901,abweichungen=0
K5 PASS energie_win_unabhaengig rc=0(soll:0)
K5 PASS energie_win_abweichungen BAD_E=0(soll:0)
K5 PASS energie_basic_unabhaengig rc=0(soll:0)
K5 PASS energie_basic_abweichungen BAD_E=0(soll:0)
K5 PASS energie_ext_unabhaengig rc=0(soll:0)
K5 PASS energie_ext_abweichungen BAD_E=0(soll:0)
K5 PASS energie_vollausschlag_am_dut N_E_FULL=79(soll:>=1)
K5 PASS energie_null_am_dut N_E_ZERO=189(soll:>=1)
K7 PASS win_m1 rc=0(soll:0)
K7 PASS win_m1_vergleich_ld soll=31616,verglichen=31616,abweichungen=0
K7 PASS win_m1_vergleich_fo soll=31616,verglichen=31616,abweichungen=0
K7 PASS win_m1_vergleich_rs soll=494,verglichen=494,abweichungen=0
K7 PASS basic_m1 rc=0(soll:0)
K7 PASS basic_m1_vergleich_ld soll=71040,verglichen=71040,abweichungen=0
K7 PASS basic_m1_vergleich_fo soll=55424,verglichen=55424,abweichungen=0
K7 PASS basic_m1_vergleich_rs soll=1110,verglichen=1110,abweichungen=0
K7 PASS rt_m1 rc=0(soll:0)
K7 PASS rt_m1_vergleich_ld soll=57664,verglichen=57664,abweichungen=0
K7 PASS rt_m1_vergleich_fo soll=55808,verglichen=55808,abweichungen=0
K7 PASS rt_m1_vergleich_rs soll=901,verglichen=901,abweichungen=0
K7 PASS basic_m0_rst rc=0(soll:0)
K7 PASS basic_m0_rst_vergleich_ld soll=71040,verglichen=71040,abweichungen=0
K7 PASS basic_m0_rst_vergleich_fo soll=55424,verglichen=55424,abweichungen=0
K7 PASS basic_m0_rst_vergleich_rs soll=1110,verglichen=1110,abweichungen=0
K7 PASS win_128_gleich_390_ld cmp:win_m0.ld.hex=win_m1.ld.hex
K7 PASS win_128_gleich_390_fo cmp:win_m0.fo.hex=win_m1.fo.hex
K7 PASS win_128_gleich_390_rs cmp:win_m0.rs.hex=win_m1.rs.hex
K7 PASS basic_128_gleich_390_ld cmp:basic_m0.ld.hex=basic_m1.ld.hex
K7 PASS basic_128_gleich_390_fo cmp:basic_m0.fo.hex=basic_m1.fo.hex
K7 PASS basic_128_gleich_390_rs cmp:basic_m0.rs.hex=basic_m1.rs.hex
K7 PASS rt_128_gleich_390_ld cmp:rt_m0.ld.hex=rt_m1.ld.hex
K7 PASS rt_128_gleich_390_fo cmp:rt_m0.fo.hex=rt_m1.fo.hex
K7 PASS rt_128_gleich_390_rs cmp:rt_m0.rs.hex=rt_m1.rs.hex
K7 PASS basic_reset_gleich_ld cmp:basic_m0.ld.hex=basic_m0_rst.ld.hex
K7 PASS basic_reset_gleich_fo cmp:basic_m0.fo.hex=basic_m0_rst.fo.hex
K7 PASS basic_reset_gleich_rs cmp:basic_m0.rs.hex=basic_m0_rst.rs.hex
K7 PASS basic_resets_mitten_im_auftrag N_RESET=202(soll:>=100)
K7 PASS rt_strobe_128 CPS_MIN=128(soll:128)
K7 PASS rt_strobe_390 CPS_MIN=390(soll:390)
K7 PASS rt_strobe_391 CPS_MAX=391(soll:391)
K7 PASS rt_strobes_waehrend_kopierphase N_STB_IN_COPY=196(soll:>=1)
K7 PASS nco_hs1 rc=0(soll:0)
K7 PASS nco_hs1_vergleich_cmp soll=62191,verglichen=62191,abweichungen=0
K7 PASS nco_hs1_rst rc=0(soll:0)
K7 PASS nco_hs1_rst_vergleich_cmp soll=62191,verglichen=62191,abweichungen=0
K7 PASS nco_raster_identisch cmp:nco_hs0.out.hex=nco_hs1.out.hex
K7 PASS nco_reset_identisch cmp:nco_hs0.out.hex=nco_hs1_rst.out.hex
K7 PASS nco_resets_mitten_in_rechnung resets=647
K8 PASS latenz_nco_hs0 min=7,max=7(soll:7)
K8 PASS latenz_nco_hs1 min=7,max=7(soll:7)
K8 PASS nco_takte_je_abtastwert abstand_min=6(soll:6)
K8 PASS win_m0_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS win_m0_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS win_m0_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS win_m1_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS win_m1_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS win_m1_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS basic_m0_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS basic_m0_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS basic_m0_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS basic_m1_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS basic_m1_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS basic_m1_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS rt_m0_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS rt_m0_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS rt_m0_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS rt_m1_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS rt_m1_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS rt_m1_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS ext_m0_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS ext_m0_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS ext_m0_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS ext_m1_auftrag_takte_min JOB_CLK_MIN=454(soll:454)
K8 PASS ext_m1_auftrag_takte_max JOB_CLK_MAX=454(soll:454)
K8 PASS ext_m1_lader_plus_fft_takte TOT_CLK_MAX=937(soll:<=8704)
K8 PASS rt_m0_rueckstau_abtastwerte QWAIT_MAX_SMP=25(soll:<=128)
K8 PASS rt_m1_rueckstau_abtastwerte QWAIT_MAX_SMP=5(soll:<=128)
K8 PASS rt_ungueltige_fenster N_INVALID=0(soll:0)
K9 PASS neg_nco_ok rc=0(soll:0)
K9 PASS neg_nco_exp_y rc=1(soll:nz)
K9 PASS neg_nco_exp_idx rc=1(soll:nz)
K9 PASS neg_nco_stim_dth rc=1(soll:nz)
K9 PASS neg_nco_exp_kurz rc=1(soll:nz)
K9 PASS neg_ld_ok rc=0(soll:0)
K9 PASS neg_ld_exp_bit rc=1(soll:nz)
K9 PASS neg_fo_exp_bit rc=1(soll:nz)
K9 PASS neg_rs_energie rc=1(soll:nz)
K9 PASS neg_rs_ok_flag rc=1(soll:nz)
K9 PASS neg_rs_theta rc=1(soll:nz)
K9 PASS neg_smp_bit rc=1(soll:nz)
K9 PASS neg_job_end rc=1(soll:nz)
K9 PASS neg_job_nref rc=1(soll:nz)
K9 PASS neg_energie_nachrechnung rc=1(soll:nz)
K9 PASS neg_index_nachrechnung rc=1(soll:nz)
K11 PASS ext_m0 rc=0(soll:0)
K11 PASS ext_m0_vergleich_ld soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m0_vergleich_fo soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m0_vergleich_rs soll=1142,verglichen=1142,abweichungen=0
K11 PASS ext_m1 rc=0(soll:0)
K11 PASS ext_m1_vergleich_ld soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m1_vergleich_fo soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m1_vergleich_rs soll=1142,verglichen=1142,abweichungen=0
K11 PASS ext_m1_rst rc=0(soll:0)
K11 PASS ext_m1_rst_vergleich_ld soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m1_rst_vergleich_fo soll=73088,verglichen=73088,abweichungen=0
K11 PASS ext_m1_rst_vergleich_rs soll=1142,verglichen=1142,abweichungen=0
K11 PASS ext_128_gleich_390_ld cmp:ext_m0.ld.hex=ext_m1.ld.hex
K11 PASS ext_reset_gleich_ld cmp:ext_m0.ld.hex=ext_m1_rst.ld.hex
K11 PASS ext_128_gleich_390_fo cmp:ext_m0.fo.hex=ext_m1.fo.hex
K11 PASS ext_reset_gleich_fo cmp:ext_m0.fo.hex=ext_m1_rst.fo.hex
K11 PASS ext_128_gleich_390_rs cmp:ext_m0.rs.hex=ext_m1.rs.hex
K11 PASS ext_reset_gleich_rs cmp:ext_m0.rs.hex=ext_m1_rst.rs.hex
K11 PASS ext_resets_mitten_im_auftrag N_RESET=158(soll:>=100)
K10 PASS mutationstest rc=0(soll:0)
K10 PASS unveraendertes_rtl_besteht BASE_OK=1(soll:1)
K10 PASS mutationen N_MUT=34(soll:>=30)
K10 PASS mutationen_unerkannt N_SURVIVED=0(soll:0)
K10 PASS mutationen_fehler N_ERROR=0(soll:0)
```
