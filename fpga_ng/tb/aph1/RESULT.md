# AP-H1 Erweiterung des Referenz-Harness – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/aph1 all` → **Exit-Code 0** (15 Prüfpunkte erfüllt, 0 nicht erfüllt; Laufzeit ca. 40 s).
Über den Gesamtlauf: `tb/run_all.sh aph1` → `HNAP_RUN aph1 PASS rc=0`.
Werkzeuge: gcc 13.3.0, liquid-dsp/libfec aus `ref/prefix` (Variante „portable“), Python 3.12.3 + numpy 1.26.4 (nur im
Selbsttest `synccons`).

Messwerte: `tb/aph1/build/criteria.txt`; Selbsttests von `gen_vectors_ext.sh`: `tb/aph1/build/selftest.log`
(273 Zeilen); `summary.txt` jedes neu erzeugten Satzes: `tb/aph1/build/run2_summaries/`.
Format und Aufrufe der neuen Modi: `docs/abweichungen/aph1.md`.

AP-H1 hat kein RTL; die Regeln 4–6 aus PLAN §1 (Lint-Stufen, Strobe-Vertrag, Budget-Assertions) sind nicht anwendbar.
„Testbench“ ist laut PLAN `REF/gen_vectors_ext.sh` mit Selbsttests; `tb/aph1/run_aph1.sh` ruft sie auf und prüft die
Abnahmekriterien gegen die abgelegten Summen.

## Abnahmekriterien (PLAN §3, AP-H1)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | alle 238 bestehenden SHA-256-Summen unverändert | **erfüllt** | (a) `sha256sum -c` über `ref/vectors/`: 238 Summen, 238 Dateien, 0 Abweichungen. (b) Neuerzeugung aller Basisvektoren mit dem **erweiterten** Harness (`gen_vectors.sh` in ein Arbeitsverzeichnis): 238 Summen, 0 abweichende Zeilen gegen `ref/vectors/SHA256SUMS`; `check_vectors.py` dabei 0 Fehler |
| K2 | HNAP-Arbeitsbäume unverändert | **erfüllt** | `git status --short` leer in `HNAP4PlutoSDR` (8c70b68), `liquid-dsp` (a255462), `libfec` (b870f83) – 0 geänderte Einträge |
| K3 | neue Sätze bei zweitem Lauf bitgleich | **erfüllt** | Abgelegt: `ref/vectors_ext/`, 538 Dateien, `sha256sum -c` 0 Abweichungen. Zweiter Lauf in `tb/aph1/build/ext_run2`: 538 Dateien, 0 abweichende Summen. (Während der Entwicklung zusätzlich drei weitere Läufe in andere Verzeichnisse, ebenfalls gleich) |
| K4 | `inject` mit `dl_mix/r0_rxin_i12.txt` liefert 59/59 Slots CRC-richtig | **erfüllt** | 59 von 59 Slots CRC-richtig, 0 CRC-Fehler, 0 Nutzdaten-Abweichungen gegen `dl_mix/s1_fecin_bytes.txt`; außerdem 15/15 DLCTRL und 2/2 Sync-Info CRC-richtig. `r1`, `r4`, `r5` bytegleich zu `ref/vectors/dl_mix/` |
| K5 | Stressvektoren: `vit_model` bytegleich zu `fec_decode_soft` für alle Blöcke | **erfüllt** | 18 000 Blöcke (9 Blockgrößen × 2000: MCS 0…6, Steuerkanal 3 und 6 Byte), **0** abweichend. Der Test ist nicht trivial: die Bibliothek hinterlässt 6 896 561 Restbitfehler in 19 152 000 Bit; je Blockgröße 1119…1917 von 2000 Blöcken mit Restfehlern |
| K6 | Testbench `gen_vectors_ext.sh` mit Selbsttests | **erfüllt** | Exit-Code 0, 273 Selbsttests bestanden, 0 fehlgeschlagen |

### Lieferumfang je Inhaltspunkt des PLAN

| # | Inhalt | Ergebnis | Messwert |
|---|---|---|---|
| L1 | Modus `inject` (UE und BS), dekodierte Kanäle + CRC | **erfüllt** | UE: `dl_mix` 59 Slots, `dl_mcs0…6` je 4 Slots CRC-richtig. BS (`loop_mcs0/b0`): 75 Kanäle ok / 0 Fehler (69 UL-Slots, 5 ULCTRL, 1 RACH `07 00 e6`); `loop_mcs6/b0`: 39 / 0. `b0`, `b1`, `b4` bytegleich zur Basis |
| L2 | Kanal für `dl`/`loop` | **erfüllt** | 14 Sätze `dlch_mcs<m>_cfo[pn]` (Verzögerung 17, CFO ±0,04 rad/Abtastwert, SNR 30 dB): C-Referenz 3374/3374 Slots richtig; `dlch_mix` (Verzögerung 23, CFO 0,02, Pegel 0,5, SNR 35 dB) 59/59, gemeldetes `rx_offset = 23`; `loop_mcs6_ch` BS 38/0, UE 38/0. `inject` auf jedes `dlch_*/r0` liefert `r4`/`r5` bytegleich zum Loopback (28 Vergleiche). 0 übersteuerte Komponenten |
| L3 | Dump der `ofdmframesync`-Zwischenwerte | **erfüllt** | `q0…q3` in 30 Sätzen. `inj_dl_mix`: 2 Detektionen (`t0`, `tau_hat`), 2 S0b-Auswertungen (`tau`, `nu_hat`), 2 Akquisitionen mit `G`/`R`/roher S1-FFT, 445 Pilot-Symbole (`p0`, `p1`, Gain, NCO-Frequenzwort). Konsistenz der nachgerechneten Werte mit `timer`, NCO-Wort und Akquisitionsentscheidung: 1271 Detektionen, 1271 S0b, 4099 S1-Versuche, 0 Abweichungen (NCO-Wort exakt gleich). Dump rückwirkungsfrei: `dl --syncdump` gegen Basis `dl_mix` identisch (bis auf OFFEN 1), `q0…q3` aus `dl` und `inject` identisch |
| L4 | Viterbi-Stressvektoren | **erfüllt** | 9 Blockgrößen × 2000 Blöcke, je Größe `msg_bytes`, `in_soft`, `out_bytes` (124 MB) |
| L5 | Demapper-Vektoren | **erfüllt** | QPSK, 16-, 64-, 256-QAM je 400 000 Punkte; `in`, `llr`, `sym` (79 MB); 256-QAM: 3 200 000 Softbits |
| L6 | `loop`: TX-Stufen, Zuordnung Kanal ↔ Slot, Lauf mit `rach_timing ≠ 0` | **erfüllt** | `loop_mcs0_ext`, `loop_mcs6_ext`: `bs_s0…s7`, `ue_s0…s7`, alle Kopfzeilen von `b4`, `a4`, `u1`, `d1` tragen `kind=`; Datenzeilen von `b0, b1, b4, u1, d1` und `events.txt` identisch zur Basis. `loop_mcs0_ta`: `rach_timing = 10` (Kanalverzögerung 5 je Richtung), Timing-Advance 10, BS 74 ok / 0 Fehler, UE 75 / 0; `inject --side bs` auf dessen `b0` reproduziert `b4` |
| – | `synctest` (für AP-M3, im PLAN als „wie D04 §4.8“ verlangt) | geliefert | 990 Läufe (330 Vorlauflängen × ideal / CFO 0,02 / Pegel 0,25) mit 12-Bit-Eingang: 0 ohne Sync, 0 mit falschem Index; 64 SEEK-Raster-Läufe mit je 16 S1-Fehlversuchen |

### Gegenproben (einmalig von Hand, nicht Teil von `make all`)

- `check_ext.py softtail` mit einem veränderten Softbit außerhalb der ungeschriebenen Positionen → Exit-Code 1;
  `check_ext.py data` mit einem veränderten Byte → Exit-Code 1.
- `inject` mit einem `dl_mix/r0`, in dem 399 Abtastwerte auf 0 gesetzt sind → 58 Slots CRC-richtig, 1 Fehler
  (der Modus meldet Fehler, statt die Sollwerte durchzureichen).
- Erster Versuch der Selbsttests schlug an vier Stellen an (`b3`, ULCTRL-Datensätze) und führte auf den Befund in
  OFFEN 2 – die Prüfungen sind also scharf.

## Abweichungen vom PLAN (Details: `docs/abweichungen/aph1.md`)

1. Zusätzliche Datei `ref/harness/check_ext.py`; `ref/harness/Makefile` um 13 Wraps erweitert.
2. `inject --side bs` ist die `loop`-Schleife ohne UE (der BS-Empfänger braucht den MAC-Zustand); `d1` ist dabei nicht
   bytegleich zum `loop`-Lauf (gemeinsame `rand()`-Folge), `b1…b4` schon.
3. `p1` im Dump ist die gefilterte Steigung `p1_prime`; der ungefilterte Wert steht nicht im Struct.
4. `E`, `s_hat`, `tau_hat`, `t0`, `nu_hat`, `g_hat` sind im Harness nachgerechnet (lokale Variablen von liquid), nicht
   abgegriffen; `G`, `R`, S1-FFT, Zustände, `timer`, NCO-Wort, Pilot-Werte sind aus dem Struct gelesen.
5. Für alle Erweiterungen wird der glibc-tcache abgeschaltet (siehe OFFEN 1).
6. PER-Sätze mit ≥ 1000 Slots je MCS und Kanalpunkt sind nicht abgelegt (abgelegt: 241 Slots je Punkt); sie entstehen
   mit `ref/gen_vectors_ext.sh per <out-dir>` (5 Seeds = 1205 Slots, geprüft mit 1 Seed: 14 Läufe, je 241/241).
7. `ref/vectors_ext/` ist 494 MB groß (PLAN nennt keine Grenze); `make -C tb/aph1 all` braucht vorübergehend
   dieselbe Menge noch einmal und räumt sie wieder ab (`KEEP_RUN2=1` behält sie).

## OFFEN

1. **Basisvektoren: ungeschriebene Softbits sind nicht durchgehend 127** (Widerspruch zu D09 §7.3, betrifft AP-M2 und
   AP-18, die „127 an den Positionen MCS 0: 1006–1007“ erwarten). Gemessen: `dl_mcs0/r2` 3 von 4, `dl_mix/r2` 9 von 59
   (alle MCS 0), `loop_mcs0/b2` 69 von 69 Datensätzen tragen dort andere Werte (meist 0); Ursache glibc-tcache. Die
   Basisvektoren sind nicht geändert worden (Kriterium K1). In den erweiterten Sätzen (`inj_*`, `dlch_*`, `loop_*`)
   stehen dort immer 127. Entscheidung, ob AP-M2/AP-18 gegen die Basis mit Maske oder gegen `inj_*` prüfen, liegt bei
   diesen Paketen.
2. Der ULCTRL-Empfang der BS lässt die Softbits 62/63 ungeschrieben (`phy_bs.c:386-387`); der Decoder benutzt sie
   nicht. In D09/ARCH bisher nicht erwähnt.
3. In allen 123 Akquisitionen der DL-Sätze (ideal und mit Kanal) gelingt S1 erst beim **zweiten** Versuch; ob AP-M3
   mit „S1-Akzeptanzindex“ den ersten Versuchs- oder den Akzeptanzzeitpunkt meint, ist dort festzulegen – der Dump
   enthält beide (`ev=s1 try=1 acq=0`, `try=2 acq=1`).
4. Kanalmodell ohne Mehrweg und ohne Abtasttakt-Versatz (PLAN verlangt nur Verzögerung, CFO, Pegel, AWGN). Verzögerung
   nur ganzzahlig.
5. `inject --side ue` braucht die MCS je Slot von außen (`--assign` oder `--mcs`), weil HNAP sie nicht signalisiert;
   für ein HDL-TX-Signal ohne `dl_assign.txt` (AP-22) muss die Testbench diese Datei mitliefern.
6. Der Struct-Spiegel hängt an der internen liquid-Struktur (wie D09 §7.1); er wird beim Anlegen geprüft, in der
   Variante „native“ (FFTW) ist er nicht gelaufen.
7. Reproduzierbarkeit ist nur auf diesem Host gezeigt. Rauschen und Stress-Softbits benutzen `log/cos/sin/lrint` aus
   libm; auf einem anderen Host können sich `r0`/`b0` der Kanal-Sätze und `vit_*_in_soft` in einzelnen Werten
   unterscheiden (die abgelegten Dateien sind maßgeblich).
