# Gegenprüfung LDPC-RTL und Festkommamodell (HNAP-NG), 2026-11-27

**Urteil:** Das Ergebnis trägt. Kodierer, Decoderkern und Decoder mit Wiederholungspuffer stimmen in allen eigenen
Läufen (eigene Startwerte, Grenzfälle, Gegendruck, Resets, Icarus) Bit für Bit mit dem Modell überein. Der Kodierer
stimmt auch mit einem eigenen Kodierer und einer wörtlichen Ratenanpassung nach TS 38.212 überein. Zwei Schwellen
habe ich nachgemessen, sie bestätigen die Angaben. Einen Funktionsfehler habe ich nicht gefunden. Gefunden habe ich
zwei falsche Zeitangaben in RTL-Köpfen und eine Aussage zum Abbruch, die über die Stichprobe der Autoren hinaus nicht
gilt (Befunde B1–B3).

## 1. Prüfstände der Autoren, frisch gelaufen (make clean; make all, in hnap.slice)
| Prüfstand | Ergebnis (Lauf heute) | Fallzahlen | Protokoll |
|---|---|---|---|
| ldpc_enc | `PASS checks=971 failed=0` (03:06, 28 s) | je Lauf 302/302 Aufträge, 707 200/707 200 Bits; 5/5 Mutanten; Umlauf 14/14 | log/autor_ldpc_enc.log |
| ldpc_dec_core | `PASS checks=1361 failed=0` (03:08, 87 s) | 3 × 422/422 Blöcke, je 23 110 572 Speicherworte, 83 Resets | log/autor_ldpc_dec_core.log |
| ldpc_dec | `PASS checks=1671 failed=0` (03:10, 103 s) | 465/465, 465/465, 604/604 (24 Resets), Umlauf 37/37; K6j 1604/1604 | log/autor_ldpc_dec.log |

Gegenüber den alten `ergebnis.txt` (Kopie in `original/`) ändern sich nur Datum und Laufzeiten. **Bestätigt.**
Nicht neu gelaufen sind die Ziele `mutanten` (Kern 14, Decoder 11), `icarus` (Kern) und `synth` (alle drei).

## 2. Eigene Vektoren und Grenzfälle (eigene Prüfstände, die nur die Ports sehen; Vergleich in Python)
* **Kodierer** (`gp_enc.py`, `tb_gp_enc.v`, Protokoll log/gp_enc.txt): 15 Stufen × rv 0–3 × 7 Nutzlasten (nur
  Nullen, nur Einsen, nur erstes Bit, nur letztes Bit, 3 zufällige; Startwert 4711), dazu 11 Aufträge auf dem leeren
  Platz 15 und 17 Resets mitten im Auftrag. Drei Läufe: ohne Lücken; mit Lücken, Pausen und zufälligen Anfangswerten;
  mit out_ready nur in etwa 1/4 der Takte. Jeweils 420/420 Aufträge bitgleich (990 080 Bits), job_err 11/11, nach
  jedem Reset ist der nächste Auftrag richtig, 0 Protokollfehler. **Bestätigt.**
* **Decoder** (`gp_dec.py`, `tb_gp_dec.v`, log/gp_dec.txt; Startwert 90210). Die Kodewörter kommen aus dem eigenen
  Kodierer, die Softwerte aus einem BI-AWGN-Kanal mit 6 bit, darunter auch −32. 137 Fälle: 45 Fälle mit
  Redundanzversionen in den Reihenfolgen 0,2,3,1 / 0,1,2,3 / 2,0 / 3,1 / 0,0 / 1,3,0 / 3,2,1,0 / 0,0,2 / nur 2 /
  nur 3; max_it 0, 1, 2 und 31; alle Softwerte 0; voll ausgesteuert mit +31/−32; 10 × rv0 bis zur Sättigung, dann
  einmal umgekehrt; reine Zufallswerte mit 20 und 31 Durchläufen; „neue Daten“ auf demselben Platz.
  Liste A: 322 Aufträge (126 auf Plätzen, die vorher eine andere Stufe hatten; 73 erste Sendungen mit neu = 0), dazu
  4 Aufträge auf dem leeren Platz. Liste B: 502 Aufträge mit 20 Resets in Phase A, beim Laden und beim
  Dekodieren/Ausgeben.
  Fünf Läufe: `voll` (Latenz 1, Aufträge direkt hintereinander); `gegendruck` (Latenz bis 20 > SB_OFFEN, out_ready etwa
  1/4, Pausen bis 4095 Takte, zufällige Anfangswerte); `luecken` (Liste B); `latenz4` und `latenz8` (feste Latenz).
  Ergebnis: 318/318 (zweimal), 478/478, 318/318, 318/318 Sendungen gleich dem Modell in Bytes, Durchläufen und Merker.
  job_err kam 4/4-mal, jeweils im 24. Takt. 20/20 Resets, 0 Protokoll- und 0 Anforderungsfehler. max_it = 0 wirkt
  wie 1, −32 wirkt wie −31, alle Softwerte 0 ergeben 1 Durchlauf mit Merker 1 und Nutzlast 0 (wie im Modell).
  Unabhängig vom Modell: Alle 134 Sendungen mit Merker 1 (ohne die Fälle null, sattw und rausch) liefern die wahre
  Nutzlast. **Bestätigt.**
* **Icarus 12** (vierwertig, Register beginnen mit X; `gp_icarus.py`, log/gp_icarus.txt): Decoder 39/39 Aufträge
  (35 Sendungen der Stufen 0/1/3/4, 2 leere Aufträge, 2 Resets), Kodierer 40/40 Aufträge. Damit gibt es die bei den
  Autoren fehlende Icarus-Gegenprobe jetzt für die Eingangsstufe und den Puffer.
* **Erkennen die Prüfstände der Autoren Fehler?** (`gp_injekt.py`, log/gp_injekt.txt): Eigene kleine Fälle laufen durch
  die unveränderten Prüfstände tb_ldpc_enc, tb_ldpc_dec_core und tb_ldpc_dec. Ohne Eingriff ergeben alle drei PASS.
  Danach wurde jeweils ein Sollwert verfälscht: ein Sendebit; ein Nutzbyte; die Durchlaufzahl +1; der Merker; ein
  Wort des Softwertspeichers nach Durchlauf 1; der letzte Startwert; ein abgedeckter Pufferwert; Maskenbit 6.
  12/12 Verfälschungen führen zu FAIL, jeweils mit dem passenden Zähler. **Bestätigt.**

## 3. Ist das Modell unabhängig richtig?
* **Kodierer gegen eigene Rechnung.** Basisgraph über `nrldpc.lade_sionna`; Zc und iLS selbst bestimmt (§5.2.2,
  Tab. 5.3.2-1). Die Kernparität kommt aus einer eigenen GF(2)-Elimination, die Erweiterungsparität Zeile für Zeile;
  das Syndrom über alle M Zeilen ist erfüllt. Ratenanpassung §5.4.2.1 als wörtliche Schleife, Bitverschachteler
  §5.4.2.2 als Doppelschleife. Ergebnis: RTL 420/420 Aufträge; Abweichungen gegen ldpc_fest 0; rv0 gegen
  `nrldpc.NRLDPC.kodiere/sende` 0 von 105. BG, Zc, K, Ncb und k0 aller 15 Stufen stimmen mit ldpc_fest überein.
  NCB_MAX = 8192 ist ein Projektwert anstelle von N_ref nach LBRM. **Bestätigt.**
* **Schwellen mit eigenen Zufallszahlen** (`gp_schwelle.py`, log/gp_schwelle.txt; nur rv0, Festkomma und G0.8
  an denselben Blöcken, 1 % BLER, log-lineare Interpolation):

| Stufe | Blöcke | G0.8 eigen / Autoren (B; A) | Festkomma eigen / Autoren (B; A) | Differenz eigen / Autoren (A) |
|---|---|---|---|---|
| 0 QPSK 1/5 | 6 × 40 000 | −2,24 / −2,21; −2,29 dB | −2,56 / −2,55; −2,58 dB | −0,31 / −0,28 ± 0,03 dB |
| 14 256QAM 5/6 | 5 × 32 000 | 22,48 / 22,50; 22,45 dB | 22,51 / 22,52; 22,50 dB | +0,02 / +0,05 ± 0,02 dB |
  **Bestätigt** innerhalb der Zählstatistik.
* Selbstprüfung `ldpc_fest.py --selbsttest`: 45 × ok, 0 Befunde, 16 s (log/gp_selbsttest.log). `ldpc_vektoren.py
  --ohne-app` erzeugt 63 Decoder-Fälle mit 154 Sendungen und 60 Kodierer-Fälle, 92 s (log/gp_vektoren.log).
  **Bestätigt.**

## 4. Synthesefähigkeit (gelesen; Lint selbst gelaufen)
`verilator --lint-only -Wall` mit jedem der 9 Module als Wurzel: rc = 0, keine Meldung, kein lint_off
(log/gp_lint.txt). Beim Lesen von ng_ldpc_enc/rom/dec/dec_in/dec_harq/dec_core/dec_spur/dec_vz/dec_ram gefunden:
* keine Latches; das einzige `always @(*)` in ng_ldpc_enc.v:344 setzt Vorgabewerte;
* kein asynchroner Reset und kein mehrfach getriebenes Signal;
* alle `case` haben einen `default`;
* Blockspeicher ohne Reset, mit registriertem Lesen und Ausgaberegister (dec_ram, dec_harq, enc cmem, rom);
* kombinatorisches Lesen nur bei Speichern, die ausdrücklich als verteilter Speicher markiert sind (coltab, acc, zst,
  ff);
* der einzige `initial`-Block ist der `$readmemh` im ROM; keine Simulationskonstrukte.
**Bestätigt.** Vivado habe ich nicht neu laufen lassen; WNS, LUT und RAMB sind ungeprüfte Angaben der Autoren.

## 5. Zeitangaben
Das Budget stimmt: 1 Symbol = 68/256 000 s × 100 MHz = 26 562,5 Takte; × 15 = 398 437,5 → 398 438; × 2 = 53 125.
* Kodierer: Die Takte je Stufe sind gleich der Tabelle der Autoren; Höchstwert Stufe 14 mit 11 413 Takten = 21,5 %.
  **Bestätigt.**
* Decoder: Die Formel T = 30 + c0 + L + E + T_Kern trifft bei L = 1 alle 318 von 318 und bei L = 4 alle 318 von 318
  Sendungen taktgenau (mit dem Zuschlag für Maskenlücken aus dem Kopf des Kerns). rv0 mit 20 Durchläufen höchstens
  104 624 Takte (26,3 %). **Bestätigt.**
* Ungünstigster Fall bei 20 Durchläufen: 229 440 Takte, gemessen (Stufe 14, Sendung endet mit rv3, c0 = 45), nicht die
  angegebenen 229 410 (B2). Der Port erlaubt max_it bis 31; dann sind es 346 832 Takte = 87,0 % des Budgets (gemessen,
  rausch31). Je Stufe nach der bestätigten Formel: log/gp_takte_formel.txt.

## Befunde
* **B1 Zeitformel gilt nicht bis L = SB_OFFEN** (ng_ldpc_dec_in.v:47, ng_ldpc_dec.v:42–44, :51). Bei fester Latenz
  L = 8 = SB_OFFEN dauert jede Sendung länger als die Formel, und zwar um E/8 − 1 Takte: gemessen +129, +259, +389 und
  +519 Takte für E = 1040, 2080, 3120 und 4160 (318/318 Sendungen, Lauf latenz8). Die Grenze der offenen Anforderungen
  bremst also schon ab L = SB_OFFEN, mit einem Durchsatz von SB_OFFEN/(L + 1) und nicht SB_OFFEN/L. Richtig wäre
  „L ≤ SB_OFFEN − 1“. Nur die Angabe ist falsch; die Funktion stimmt, und es geht um höchstens 0,13 % des Budgets.
* **B2 „ungünstigster Fall 229 410“** (ng_ldpc_dec.v:48–50, ergebnis.txt): Endet die Sendung mit rv3 (c0 = 45 statt
  15), sind es 229 440 Takte. Der Unterschied ist für das Budget belanglos (57,6 % bleibt), die Angabe ist aber nicht
  das Maximum. Die Angabe „57,6 %“ gilt außerdem nur für max_it = 20.
* **B3 „0 falsche Kodewörter mit Merker 1“** (Festkomma-Zusammenfassung, ldpc_fest.txt Teil B) gilt nicht allgemein.
  An Stufe 0 meldete das Modell in 240 000 Blöcken (−2,9 … −1,9 dB) 5-mal Merker 1 mit 4–6 falschen Nutzbits; G0.8
  hatte an denselben Blöcken 6 unerkannte Fehler. Bei allen 5 ist das Syndrom erfüllt (eigene Prüfmatrix) und der
  Hartvektor ein Kodewort der falschen Nutzbits (`gp_falsch.py`). Die Abbruchregel arbeitet also richtig, aber
  Merker 1 heißt nicht „richtig dekodiert“; das entscheidet die CRC.

## Offen (nicht geprüft)
* Vivado-Synthese und -Timing, Simulation nach der Synthese.
* Die Mutantenläufe der Autoren für Kern und Decoder.
* H ≠ 8 und SB_OFFEN ≠ 8.
* Umlauf E > R: nur die Läufe der Autoren, nicht meine.
* Schwellen der übrigen 13 Stufen, Teil C (Wiederholung, NCB_MAX-Verlust) und Teil E.
* Mehrwegekanal und geschätztes N0.
* Bei Kern und Decoder vergleiche ich gegen dasselbe Modell wie die Autoren. Unabhängig davon sind nur die Prüfung
  gegen die wahre Nutzlast und die Schwellen.

## Dateien, Aufruf (jeweils mit `systemd-run --user --scope --quiet --collect --slice=hnap.slice --`)
`python3 ng/tb/gp_ldpc/gp_enc.py` · `gp_dec.py` · `gp_injekt.py` · `gp_icarus.py` · `gp_schwelle.py STUFE ES,… N` ·
`gp_falsch.py STUFE ES,… N` · `bash gp_lint.sh`. Gemeinsame Hilfen stehen in `gp_gemein.py`, die Prüfstände in
`tb_gp_enc.v` und `tb_gp_dec.v`. Protokolle liegen in `log/`, die alten Ergebnisse der Autoren in `original/`.
