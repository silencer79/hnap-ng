# AP-H1 – Abweichungen, Präzisierungen und Formatbeschreibung der erweiterten Vektoren

Stand: 2026-11-23. ARCHITEKTUR.md und IMPLEMENTIERUNGSPLAN.md sind unverändert; die Abnahmekriterien von AP-H1 sind
unverändert geprüft (Protokoll `tb/aph1/RESULT.md`). Dieses Dokument legt fest, was der PLAN offen lässt, und beschreibt
die neuen Modi, Optionen und Dateien (Ergänzung zu D09 §7/§8; D09 selbst ist nicht geändert).

Kürzel: `REF/` = `fpga/ref/`, `X` = `REF/build/harness/hnap_vecdump`, `H/`, `L/` wie im PLAN.

## 1. Geänderte und neue Dateien

| Datei | Änderung |
|---|---|
| `REF/harness/hnap_vecdump.c` | neue Modi `inject`, `synctest`, `vitstress`, `demap`; Zusatz-Optionen für `dl`/`loop`; 942 → 2054 Zeilen |
| `REF/harness/Makefile` | 13 zusätzliche `--wrap`-Symbole (`phy_map_*`, `ofdmframesync_*`); Binärdatei wird über `.tmp` + `mv` ersetzt, damit parallel laufende Pakete nie eine halb geschriebene Datei sehen |
| `REF/harness/check_ext.py` | **zusätzlich** (im PLAN nicht genannt): Vergleichshilfen der Selbsttests |
| `REF/gen_vectors_ext.sh` | erzeugt `REF/vectors_ext/` und prüft mit 273 Selbsttests; Unterkommando `per` für weitere Kanal-Sätze |
| `REF/vectors_ext/` | 538 `.txt` + `SHA256SUMS` + `selftest.log`, 494 MB |

`REF/gen_vectors.sh`, `REF/build_ref.sh`, `REF/harness/check_vectors.py` und `REF/vectors/` sind unverändert.

**Rückwirkungsfreiheit.** Ohne die neuen Optionen laufen `tables/dl/ul/rach/loop` durch denselben Code wie zuvor: alle
neuen Wraps reichen bei abgeschaltetem Schalter direkt an die Originalfunktion durch, neue Felder im Abgriff-Puffer werden
nicht ausgegeben. Nachweis: Neuerzeugung aller 238 Basisdateien mit dem erweiterten Harness, 0 abweichende Summen.

## 2. Aufrufe

```
X inject <out> --in <i12.txt> [--side ue] [--assign dl_assign.txt] [--expect s1_fecin_bytes.txt]
               [--mcs N] [--user U] [--delay D] [--nsf N] [--syncdump]
X inject <out> --in <b0_bs_rxin_i12.txt> --side bs --mcs N [--nsf N] [--seed S] [--syncdump]
X synctest  <out> [--nlead 330] [--seed S]
X vitstress <out> [--nblk 2000] [--seed S]
X demap     <out> [--npts 400000]
X dl|loop   <out> …  [--delay D] [--cfo W] [--gain G] [--snr S] [--chseed X] [--chphase P] [--syncdump] [--ext] [--lean]
```

### 2.1 `inject --side ue` (PLAN Inhalt 1)

- Eingabe: Datei im Format von `r0_rxin_i12.txt` (Kopfzeilen `#` werden überlesen, je Zeile `I Q`, −2048…2047). Die
  Abtastwerte werden wie in `pluto.c:264` als `I/2048.0` in Blöcken zu 68 an `phy_ue_do_rx` übergeben (ein Rest < 68 am
  Dateiende ebenfalls).
- Die MCS ist in HNAP nicht signalisiert (D09 §7.2). `--assign` (Format `dl_assign.txt`) liefert sie je Subframe/Slot
  wie im `dl`-Loopback: vor jedem Block wird `mcs_dl` auf die MCS des Slots gesetzt, zu dem der letzte Abtastwert des
  Blocks gehört, sofern der Slot dem Nutzer `--user` (Vorgabe 2) gehört. Ohne `--assign` gilt `--mcs N` für alles.
  `--delay D` teilt dem Harness eine bekannte Kanalverzögerung mit (nur für diese Zuordnung und für `--expect`).
- `--expect` (Format `s1_fecin_bytes.txt`): Soll-Nutzdaten je `sf`/`slot`; dann `payload_match` 0/1, sonst −1.
- Ausgabe: `r1…r5` im Format des `dl`-Modus (D09 §8.4), zusätzlich
  - `i5_channels.txt`: je dekodiertem Kanal eine Zeile `fed_sf= fed_sym= kind=dlslot|dlctrl|syncinfo … crc_ok=`,
    für DLCTRL/Sync-Info mit den entscrambelten Bytes;
  - `summary.txt`: `inject_slots_crc_ok/_fail`, `inject_slots_expected_after_sf0`, `inject_slots_payload_mismatch`,
    `inject_dlctrl_crc_ok/_fail`, `inject_syncinfo_crc_ok/_fail`, `inject_sync_count`.
- Der Exit-Code ist 0, auch wenn Kanäle fehlschlagen; ausgewertet wird `summary.txt`.

### 2.2 `inject --side bs`

`phy_bs_rx_symbol` braucht den Zustand, den nur der BS-MAC herstellt (Nutzerkontext nach RACH, UL-Zuweisungen). Deshalb
ist dieser Modus die `loop`-Schleife **ohne UE**: BS-Scheduler und `phy_bs_write_symbol` laufen wie in `loop`, das
UL-Signal kommt aus der Datei (ein Datensatz zu 68 je Schleifendurchlauf, wie `b0_bs_rxin_i12.txt`). Die Nutzdaten-PRNG
wird wie in `loop` gezogen. Ausgabe wie `loop` (`b0…b4`, `d1`, `events.txt`) plus `i5_channels.txt`
(`kind=rach|ulctrl|ulslot`, `crc_ok`, Bytes) und `inject_*`-Zeilen in `summary.txt`.

Einschränkung: `d1_bs_fecin_bytes.txt` ist **nicht** bytegleich zum `loop`-Lauf, weil das Auffüllen der DL-Kanäle über
`rand()` läuft (`H/mac/mac_channels.c:113`) und der UE dieselbe `rand()`-Folge mitbenutzt. Die Empfangsseite (`b1…b4`) ist
davon unabhängig (gemessen: identisch).

### 2.3 Kanal (PLAN Inhalt 2)

```
y[n] = gain · x[n − delay] · exp(j·(cfo·n + phase)) + w[n]        x[<0] = 0,  n ab dem ersten Abtastwert des Stroms
E|w|² = gain² · 10^(−snr/10)      (Bezugsleistung 1,0 = voll belegtes OFDM-Symbol, D09 §10 Nr. 11)
```

- Rechnung in `double`, Ergebnis `float`, danach 12-Bit-Quantisierung wie `pluto.c:219-220` (`(int16)(8196·x) >> 4`),
  hier **mit Sättigung** auf int16 statt Überlauf; übersteuerte Komponenten werden gezählt
  (`channel_clipped_components`, in allen abgelegten Sätzen 0).
- Rauschen: xorshift32 + Box-Muller, Seed `--chseed` (Vorgabe `0x0C0FFEE1`); in `loop` DL mit Seed, UL mit Seed + 1.
  Ohne `--snr` kein Rauschen. `--cfo` in rad/Abtastwert, `--delay` 0…4095 Abtastwerte, `--gain` linear.
- `dl`: Kanal zwischen BS-TX und UE-Loopback; `r0_rxin_i12.txt` enthält das Signal **nach** Kanal und Quantisierung
  (weiter 68 Werte je Datensatz, Kopf `sf/sym` = Zähler des eingespeisten Blocks, nicht des verzögerten Signals).
  Die TX-Stufen `s0…s7` sind vom Kanal unabhängig. `cfg.txt` trägt `channel_*`-Zeilen.
- `loop`: derselbe Kanal in beiden Richtungen (wie `platform_simulation`), `b0` ist das UL-Signal nach dem Kanal.
  Mit Verzögerung `D` je Richtung misst die BS `rach_timing = 2·D` (gemessen für D = 3, 5, 20).
- Die mittlere Signalleistung der Sätze ist 0,88 (leere Symbole eingerechnet); das tatsächliche SNR über den ganzen
  Strom liegt also 0,55 dB unter `--snr`.

### 2.4 `--syncdump`: Zwischenwerte von `ofdmframesync` (PLAN Inhalt 3)

Technik: Struct-Spiegel von `ofdmframesync_s` (`L/src/multichannel/src/ofdmframesync.c:44-131`) und `nco_crcf_s`
(`L/src/nco/src/nco.c:38-47`), beim Anlegen jedes Objekts gegen bekannte Feldwerte geprüft (Abbruch bei Abweichung).
`ofdmframesync_execute/_execute_nopilot/_find_data_start` werden abtastwertweise an die Originalfunktion durchgereicht
und der Zustand davor/danach verglichen; der Symbol-Callback läuft über ein Trampolin, das **vor** dem HNAP-Callback
protokolliert (der UE-Callback setzt das Objekt in Subframe 0 zurück). `find_data_start` ist dabei exakt nachgebildet,
inklusive des doppelt eingeschobenen Abtastwerts nach der Akquisition (D04 §4.8). Nachweis der Rückwirkungsfreiheit:
`dl --syncdump` liefert dieselben Dateien wie ohne (bis auf Abschnitt 4), `inject` und `dl` liefern identische `q0…q3`.

`q0_sync_events.txt` – eine Textzeile je Ereignis, `key=value`, nicht im Datensatzformat:

| `ev=` | wann | Felder |
|---|---|---|
| `seek` | SEEK-Auswertung ohne Detektion | `E` (Fensterenergie), `g0`, `s_hat=re,im`, `s_abs`, `tau_hat` |
| `detect` | SEEK-Auswertung mit Detektion; `abs` = Detektionsindex `t0` | wie `seek`, dazu `dt`, `timer` |
| `s0a` | S0a-Auswertung | `s_hat_0=re,im` |
| `s0b` | S0b-Auswertung | `s_hat_1`, `tau` (= `tau_prime`), `dtau`, `timer`, `t0=re,im` (CFO-Korrelation), `nu_hat`, `dtheta` (NCO-Frequenzwort hex), `cfo` (`get_cfo`) |
| `s1` | jeder S1-Versuch | `try`, `acq` 0/1, `g_hat=re,im`, `g_abs`, `g_arg`, `g0`, `reset` (1 = 16. Fehlversuch), bei `acq=1` `acqno` und `dtheta`; `abs` = S1-Akzeptanzindex |
| `sym` | jedes verarbeitete Symbol | `pilot` 1/0 (`execute`/`execute_nopilot`), `nsym`, `p0` (= `phi_prime`), `p1` (= `p1_prime`), `gain` (= `g_prime`), `gain1` (= `g1_prime`), `dtheta`, `cfo`, `last_pilot` |
| `reset`, `reset_soft`, `set_cfo` | Aufrufe aus HNAP | `dtheta`, `cfo`, `g0` bzw. `val` |

Gemeinsame Felder: `abs` = Index des Abtastwerts im Eingangsstrom **dieses** Empfängers, nach dessen Einschieben
ausgewertet wurde (UE: Index in `r0`/`a0`; BS: Index in `b0`; `synctest`: Index im Lauf; −1 außerhalb des Stroms);
`fs` = laufende Objektnummer; `role` = `ue`, `rach`, `user<N>` (BS-Nutzerkontext), `run<N>` (`synctest`).

Herkunft der Werte:

- **aus dem Struct gelesen:** Zustandsübergänge, `timer`, `g0`, `s_hat_0`, `s_hat_1`, `G`, `R`, rohe S1-FFT, `phi_prime`,
  `p1_prime`, `g_prime`, `g1_prime`, `num_symbols`, `last_pilot`, NCO-Frequenzwort.
- **im Harness nachgerechnet** (lokale Variablen von liquid, nicht abgreifbar; gleiche Formel in `float` aus den
  Struct-Feldern bzw. dem Fensterpuffer): `E`, `s_hat`, `tau_hat`, `dt`, `tau`, `dtau`, `t0`, `nu_hat`, `g_hat`.
  Konsistenz mit den Entscheidungen der Bibliothek ist Selbsttest (`check_ext.py synccons`): `timer` passt zu `dt` bzw.
  `dtau`, `nco_constrain(nu_hat)` ist **gleich** dem NCO-Frequenzwort, `acq` passt zu `g_hat` – über alle Sätze
  1 271 Detektionen, 1 271 S0b-, 4 099 S1-Ereignisse, 0 Abweichungen.

Präzisierung zum PLAN („je Pilot-Symbol `p0`, `p1`“): `p1` ist die **gefilterte** Steigung `p1_prime`
(`0,3·p1_roh + 0,7·p1_alt`); der ungefilterte Fit-Wert ist eine lokale Variable und nicht im Struct. Er lässt sich aus
aufeinanderfolgenden `sym`-Zeilen zurückrechnen (`(p1 − 0,7·p1_alt)/0,3`), aber nur mit `float`-Rundung.

Datensatz-Dateien (D09 §8.2, je Akquisition ein Datensatz zu 64 Zeilen `re im`, FFT-Reihenfolge, Kopf
`abs= fs= role= acq=`):

| Datei | Inhalt |
|---|---|
| `q1_sync_s1fft.txt` | rohe, unnormierte FFT des S1-Fensters (`X` vor `conj(S1)`), wie sie zur Akquisition geführt hat |
| `q2_sync_G.txt` | `G` nach Skalierung `M/√40` und Polynom-Glättung |
| `q3_sync_R.txt` | `R = 1/G`; NULL-Träger (in C `inf`/`NaN`) als `0 0` |

### 2.5 `synctest`

`ofdmframesync` allein, Aufbau wie `scratch/04_verify/v3_liquid.c` (D04 §4.8), aber mit 12-Bit-quantisiertem Eingang:
S0a, S0b, S1 und 8 QPSK-Symbole aus dem `ofdmframegen` der BS, davor `lead` Abtastwerte gleichverteiltes Rauschen
(Amplitude ±0,005). Varianten 0 ideal, 1 CFO 0,02 rad/Abtastwert, 2 Pegel 0,25 (je 330 Vorlauflängen = 990 Läufe),
3 SEEK-Raster: S0a + S0b **ohne S1**, 700 Abtastwerte Rauschen, dann vollständige Präambel (64 Läufe).
`x0_rxin_i12.txt` (Datensatz je Lauf, Kopf `run= variant= lead= expect= len=`), `x1_sync_result.txt` (je Lauf
`expect`, `off` = Rückgabe von `find_data_start`, `match`, `cfo`, `rssi`, `rms` des ersten Datensymbols), `q0…q3` mit
`role=run<N>`.

### 2.6 `vitstress` (PLAN Inhalt 4)

Je Blockgröße (MCS 0…6 und die Steuergrößen 3 und 6 Byte) `--nblk` Blöcke: Zufallsbytes → `fec_encode` → Softbits
`200/55 + σ·N(0,1)` mit σ = 40 + 12·(blk mod 10), begrenzt auf 0…255; jeder 7. Block (blk mod 7 = 3) zusätzlich 5 %
Auslöschungen (127), jeder 50. Block reines Rauschen. Dateien `vit_<set>_msg_bytes.txt`, `vit_<set>_in_soft.txt`
(Eingang `fec_decode_soft`, bei r = 3/4 **punktiert**), `vit_<set>_out_bytes.txt` (Ausgang `fec_decode_soft`);
Kopf `blk= set= mcs= sigma= noise= erasures= dec_len= len=`. `vit_model` (aus `v3_liquid.c`, Depunktierung
`[1 1 0; 1 0 1]`, Lücken = 127) wird im Harness je Block gegen die Bibliothek verglichen; Exit-Code 3 bei Abweichung.
Der Schlüssel heißt `set=` und nicht `kind=`, weil `tools/vec2hex.py` für `kind` eine feste Aufzählung hat.

### 2.7 `demap` (PLAN Inhalt 5)

Je Modulation (Modem-Objekte `mcs_modem[0,2,4,6]`) 400 000 Punkte → `modem_demodulate_soft`: erste Hälfte
gleichverteilt in [−1,5; 1,5]², zweite Hälfte Konstellationspunkt + Gauß-Rauschen mit σ ∈ {0,02; 0,05; 0,1; 0,2}
reihum. `dem_<mod>_in.txt` (`re im`, `%.9e`), `dem_<mod>_llr.txt` (`bps` Zeilen je Punkt, erstes Bit zuerst),
`dem_<mod>_sym.txt` (harte Entscheidung). Je Datei ein Datensatz.

### 2.8 `loop --ext` (PLAN Inhalt 6)

Zusätzlich zu den Dateien aus D09 §8.5:

| Datei | Inhalt |
|---|---|
| `bs_s0…s7_*.txt`, `ue_s0…s7_*.txt` | TX-Stufen beider Seiten im Format D09 §8.3. Kanal-Stufen (`s0…s4`): Kopf `sf= sym=` (Schleifendurchlauf des MAC-Aufrufs) + `kind= slot= mcs= user= tsf=`; `tsf` = Argument `subframe` des `phy_map_*`-Aufrufs (BS: Parität, UE: `next_sfn`). Symbol-Stufen (`s5…s7`): ein Datensatz je Schleifendurchlauf, Kopf `sf= sym= tx_subframe= tx_symbol= type= pn_reset=` |
| `a0_ue_rxin_i12.txt` | DL-Signal am UE-Eingang (12 Bit, nach dem Kanal) |
| `a2_ue_llr.txt`, `a3_ue_fecin_soft.txt`, `a4_ue_dec_bytes.txt` | Empfangsstufen des UE (wie `r2…r4`) |

Kopfzeilen von `b2…b4`, `a2…a4`, `u1`, `d1` tragen zusätzlich `kind`, `slot`, `mcs`, `user` (bzw. `rach_timing`) und
die Symbolzähler des Empfängers (`bs_rx_subframe/bs_rx_symbol` bzw. `ue_rx_subframe/ue_rx_symbol`). Die Datenzeilen
von `b0, b1, b4, u1, d1` und `events.txt` sind identisch zum Lauf ohne `--ext`.

Abweichung von der Konvention des `ul`-Modus: Für UE-Symbole ohne erzeugtes OFDM-Symbol steht in `ue_s7_*` der
**tatsächliche Pufferinhalt** (`type=zero`: HNAP hat geschrieben; `type=unwritten`: Puffer unverändert, also das
vorherige Symbol – genau das, was die Schleife sendet, D09 §10 Nr. 12), nicht Nullen. UE-Datensätze beginnen mit dem
ersten Sendeaufruf nach dem Sync.

### 2.9 `--lean`

`dl --lean` schreibt nur `cfg, dl_assign, s0_prescramble_bytes, s1_fecin_bytes, r0, r4, r5, summary` (+ `q0…q3`).

## 3. Abgelegte Sätze (`REF/vectors_ext/`)

| Satz | Aufruf | Zweck |
|---|---|---|
| `inj_dl_mix`, `inj_dl_mcs0…6` | `inject` der Basis-`r0` mit `--assign --expect --syncdump` | Abnahme `inject`; Zwischenwerte zu den Basis-Sätzen |
| `inj_bs_loop_mcs0/6` | `inject --side bs` der Basis-`b0`, `--syncdump` | BS-Empfänger aus Datei; Zwischenwerte RACH/Nutzerkontext |
| `dlch_mix` | `dl --mcs mix --nsf 16 --delay 23 --cfo 0.02 --gain 0.5 --snr 35 --syncdump` | alle Stufen unter Kanal |
| `dlch_mcs<m>_cfop/_cfon` | `dl --mcs m --nsf 63 --delay 17 --cfo ±0.04 --snr 30 --lean --syncdump` | Kanalpunkte des PLAN (AP-M3), je 241 Slots |
| `loop_mcs0_ext`, `loop_mcs6_ext` | `loop --nsf 48 --ext --syncdump` | TX-Stufen + Zuordnung, idealer Kanal |
| `loop_mcs0_ta` | … `--delay 5` | `rach_timing = 10`, Timing-Advance-Anpassung |
| `loop_mcs6_ch` | … `--delay 3 --cfo 0.01 --gain 0.5 --snr 35` | `rach_timing = 6` unter Kanal |
| `synctest`, `vitstress`, `demap` | Vorgaben | siehe 2.5–2.7 |

Für die PER-Messvorschrift des PLAN (≥ 1000 Slots je MCS und Kanalpunkt) reicht ein abgelegter Satz (241 Slots) nicht.
Weitere Läufe erzeugt `REF/gen_vectors_ext.sh per <out-dir> [nseeds]` (Vorgabe 5 Läufe = 1205 Slots je MCS und
CFO-Vorzeichen, ca. 37 MB je Seed-Durchgang); sie sind bewusst nicht abgelegt.

Alle Datensatz-Dateien werden von `tools/vec2hex.py` angenommen (geprüft über alle 538 Dateien; nicht im
Datensatzformat sind `cfg.txt`, `summary.txt`, `r5_result.txt`, `events.txt`, `dl_assign.txt`, `q0_sync_events.txt`,
`x1_sync_result.txt`, `i5_channels.txt`). Neue Kopfzeilen-Schlüssel (`abs`, `fs`, `acq`, `blk`, `tsf`, `run`, `lead`,
`variant`, `expect`, …) müssen mit `-k` angefordert werden.

## 4. Ungeschriebene Softbits: Abweichung zwischen Basis- und erweiterten Sätzen

D09 §7.3 sagt, die von `phy_demod_soft` nicht geschriebenen letzten Softbits stünden wegen `M_PERTURB` als 127 in den
Vektoren. Das gilt in den **Basisvektoren nicht durchgehend** (gemessen): `M_PERTURB` wirkt nicht auf Treffer im
glibc-tcache, kleine Puffer (MCS 0, 1008 Byte) erhalten dann alten Heap-Inhalt.

| Basisdatei | Datensätze | davon ungeschriebene Positionen ≠ 127 |
|---|---:|---:|
| `dl_mcs0/r2_llr.txt` | 4 | 3 (Wert 0) |
| `dl_mix/r2_llr.txt` | 59 | 9 (alle MCS 0, Wert 0) |
| `loop_mcs0/b2_bs_llr.txt` | 69 | 69 |
| `dl_mcs1…6`, `loop_mcs6` | 4 bzw. 33 | 0 |

Festlegung für AP-H1: Bei jeder Erweiterung (neuer Modus oder Zusatz-Option) startet sich der Harness mit
`GLIBC_TUNABLES=glibc.malloc.tcache_count=0` neu; dann sind die ungeschriebenen Positionen **immer 127** (Selbsttest
`tail127`). Die erweiterten Sätze unterscheiden sich deshalb von den Basis-Sätzen in `r2/r3` bzw. `b2/b3` genau an
diesen Positionen und nirgends sonst (Selbsttests `softtail`/`softcnt`); `r1`, `r4`, `r5`, `b1`, `b4` sind identisch.
Wer gegen die Basis-`r2`/`b2` vergleicht (AP-M2, AP-18), muss die Positionen maskieren oder die `inj_*`-Sätze nehmen.

Zusätzlich gefunden: Auch der **ULCTRL-Empfang der BS** läuft über `phy_demod_soft` (`H/phy/phy_bs.c:386-387`) und
lässt die Softbits 62 und 63 des 64er-Blocks ungeschrieben. Der Decoder benutzt nur die ersten 60, das Ergebnis hängt
davon nicht ab; in `b3` der Basisvektoren stehen dort heap-abhängige Werte.

## 5. Beobachtungen für die Folgepakete (gemessen, nicht Teil der Abnahme)

- In allen DL-Sätzen (Basis-`r0`, ideal) scheitert der **erste** S1-Versuch (`|g_hat| = 0,377`, `arg = 2,86`), die
  Akquisition gelingt beim zweiten, 32 Abtastwerte später (`q0`: `ev=s1 try=2 acq=1`). Der S1-Akzeptanzindex liegt in
  `dl_mix` bei `abs = 4215` und `39031`.
- SEEK-Raster nach 16 Fehlversuchen (`synctest` Variante 3, Lauf 990): letzter S1-Versuch bei `abs = 651`, nächste
  SEEK-Auswertung bei 683 (+32), danach 747, 811, 875 (+64) – wie ARCH §6.5.
- C-Referenz unter Kanal: alle 14 Sätze `dlch_mcs*_cfo[pn]` (CFO ±0,04 rad/Abtastwert, SNR 30 dB, Verzögerung 17)
  dekodieren 241/241 Slots, zusammen 3374/3374; `PER(C) = 0` an diesen Punkten.
- `rach_timing = 2·D` für Kanalverzögerung `D` je Richtung; nach der Timing-Advance-Anpassung in Subframe 8 laufen
  `loop_mcs0_ta` (BS 74/0, UE 75/0) und `loop_mcs6_ch` (BS 38/0, UE 38/0) ohne CRC-Fehler.
