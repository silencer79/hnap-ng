# Prüfung des Simulationsprüfstands ng/sim (Faltungskode gegen 5G-LDPC)

Stand 2026-11-26. Geprüft: `qam.py`, `conv27.py`, `nrldpc.py`, `selbsttest.py`, `fec_vergleich.py`, `stufenleiter.py`,
`stufen_auswertung.py`. Gelesen, nicht geändert. Keine Simulation gestartet; nur kleine deterministische Rechnungen
(je ein Prozess, wenige Sekunden). Die Skripte dazu lagen im Scratchpad dieser Sitzung (`pruef1.py` … `pruef5.py`),
ihre Ausgaben stehen unten bei den Befunden, damit dieser Bericht ohne sie lesbar bleibt.

## Urteil

Kein Fehler gefunden, der die Ergebnisse spürbar verfälscht. Kodierer, Ratenanpassung, Bitverschachteler,
Decoder, Faltungskode, Viterbi und QAM entsprechen der Norm bzw. dem Original. Die gemeldeten Gewinne (1,56 bis
5,02 dB bei 1 % Blockfehlern, `ergebnis/fec_vergleich.txt:2-8`) halten. Die Schwellen sind auf etwa ±0,05 dB
(LDPC) bzw. ±0,1 dB (Faltungskode) genau, und die Interpolation verschiebt sie systematisch um höchstens 0,05 dB
zugunsten von LDPC (Befund 1). Der Faltungskode wird idealisiert simuliert (Befund 3). Damit ist der Gewinn gegenüber dem
echten HNAP v1 eher zu klein als zu groß angegeben.

## Befunde nach Schwere

### 1 (mittel) Schwellenschätzung: grobes Raster, Sehne in log10(BLER), wenige Fehler am unteren Stützpunkt

- Ort: `fec_vergleich.py:20-23` (`MAX_BLOECKE`, `ZIEL_FEHLER`, `ENDE_BLER`, `SCHRITT = 0.5`), `fec_vergleich.py:81-87` (`schwelle`).
- Was: Die LDPC-Kurven fallen je 0,5-dB-Schritt um 1,5 bis 2 Dekaden. Der Schnittpunkt mit 1 % wird zwischen einem Punkt
  mit rund 120 Fehlern und einem Punkt mit 0 bis 8 Fehlern in 8192 Blöcken linear in log10(BLER) interpoliert. Die
  Kurve log BLER(Es/N0) ist im Wasserfall konkav (log-konkav wie die Q-Funktion). Deshalb liegt die Sehne unter der
  Kurve, und die Schwelle wird zu niedrig geschätzt, bei steilen Kurven stärker.
- Wirkung (eigene Rechnung `pruef4.py` auf `ergebnis/fec_vergleich.tsv`/`stufenleiter.tsv`): Ich habe die Sehne mit
  einem Q-Modell durch dieselben zwei Punkte verglichen (BLER = Q(a·(x − x0))). Ergebnis bei 1 %:
  LDPC-Schwellen um 0,010 bis 0,037 dB zu niedrig, Faltungskode um 0,004 bis 0,009 dB. Der Gewinn ist also um
  0,00 bis 0,03 dB zu hoch (MCS 0: 1,772 statt 1,747 dB, MCS 6: 5,019 statt 4,991 dB). Bei 10 % sind es bis
  0,057 dB (LDPC MCS 5), der Gewinn bei 10 % ist um bis 0,05 dB zu hoch (MCS 2: 2,185 statt 2,139 dB).
  Stufenleiter: alle Schwellen um 0,004 bis 0,049 dB zu niedrig.
  Zufallsfehler (`pruef5.py`, 95-%-Poisson-Grenzen beider Stützpunkte eingesetzt): LDPC MCS 0 1,63…1,74 dB
  (gemeldet 1,68), MCS 5 15,58…15,69 dB (gemeldet 15,63). Faltungskode MCS 0 3,37…3,55 dB (gemeldet 3,45), dort
  mit breiterem Band, weil die Kurve flacher ist.
- Bewertung: klein gegenüber den Gewinnen. Für Unterschiede unter 0,2 dB, etwa zwischen benachbarten Stufen der
  Stufenleiter, reicht diese Genauigkeit nicht.
- Behebung: um die Schwelle mit 0,1–0,2 dB Schritt nachmessen, bis an beiden Stützpunkten mindestens etwa 50
  Fehler gezählt sind. Oder ein Q-Modell (bzw. erfc-Modell) über die Punkte im Bereich 10 %…0,1 % anpassen statt
  die Sehne zu ziehen.

### 2 (mittel, Ergebnisdokumentation) Ersatzwert für Punkte ohne Fehler; veraltetes Lauflog widerspricht dem Ergebnis

- Ort: `fec_vergleich.py:83` (`max(f, 0.5)`), `stufenleiter_lauf.log` gegen `ergebnis/stufenleiter.txt`.
- Was: Bei 16QAM 3/4 und 256QAM 3/4 hat der untere Stützpunkt 0 Fehler in 8192 Blöcken (`ergebnis/stufenleiter.tsv`,
  Nr. 107 bei 11,0 dB, Nr. 114 bei 21,0 dB). `stufenleiter_lauf.log` nennt dafür 11,00 dB und 21,00 dB, also den
  Rasterpunkt selbst. Das Log stammt offenbar von einer älteren Fassung von `schwelle`. `ergebnis/stufenleiter.txt`
  (neu ausgewertet mit `stufen_auswertung.py` und Ersatzwert 0,5 Fehler) nennt 10,56 und 20,55 dB.
- Wirkung: Nach der alten Zahl läge 16QAM 3/4 (11,00 dB) hinter 64QAM 1/2 (10,82 dB) bei gleicher Nutzlast von
  189 Byte. Die Dominanzaussage in `stufenleiter.txt` („64QAM 1/2 übertroffen von 16QAM 3/4") hätte sich dann
  umgekehrt. Die neue Zahl ist die richtige: Das Q-Modell ergibt 10,576 dB, die Poisson-Spanne 10,53…10,61 dB,
  gegen 64QAM 1/2 mit 10,78…10,87 dB (`pruef4.py`, `pruef5.py`). Der Ersatzwert 0,5 ist willkürlich, verschiebt
  die Schwelle hier aber nur um etwa 0,03 dB.
- Behebung: `stufenleiter_lauf.log` als überholt kennzeichnen oder löschen. Punkte ohne Fehler nicht als
  Stützpunkt benutzen, sondern feiner messen (siehe Befund 1).

### 3 (mittel, Fairness) Der Faltungskode ist idealisiert, das Original wäre schlechter

- Ort: `conv27.py:4-5, 46-71`, `fec_vergleich.py:37-41, 50-59`, `qam.py:42-49`.
- Was: Simuliert werden ein Viterbi mit Gleitkomma-Metrik, ein exakter Max-Log-Demapper über alle Punkte und ein
  Zufallsverschachteler. Das Original benutzt 4-bit-Zweigmetriken mit 8-bit-Modulo-Pfadmetriken
  (`fpga/docs/04_liquid_dsp_algorithmen.md:780-797`). Seine QPSK-Softbits sättigen schon am idealen Punkt
  (`:630`). Der QAM-Demapper prüft nur 5 Kandidaten (`:688`), der Verschachteler ist strukturiert und bytebasiert
  (`:801-831`), und die letzten Softbits bleiben uninitialisiert (`:883-894`). Die LDPC-Seite wird dagegen mit
  einem praxisnahen Decoder gerechnet (normiertes Min-Sum, α = 0,8, 20 Iterationen), allerdings ebenfalls in
  Gleitkomma.
- Wirkung: Die Faltungskode-Schwellen sind optimistisch gegenüber dem echten HNAP v1. Der gemessene Gewinn ist
  also eine Untergrenze für den Gewinn gegenüber dem Original. Gegenüber einem ideal gebauten Faltungsdecoder ist
  er ungefähr richtig. Wie groß der Unterschied ist, lässt sich ohne Lauf nicht sagen. Ohne Festkomma-LDPC
  unterschätzt der Prüfstand außerdem die LDPC-Schwelle für eine FPGA-Umsetzung leicht.
- Behebung: Das ist eine bewusste Wahl und im Kopf von `conv27.py` benannt. In Berichten „Gewinn gegenüber idealem
  K=7-Viterbi" schreiben, nicht „gegenüber HNAP v1". Wer den Gewinn gegenüber dem Original will, muss einmal das
  Referenzmodell `vit_model` (`04_liquid_dsp_algorithmen.md:797`) samt liquid-Demapper mitlaufen lassen.

### 4 (gering) Füllbits nur mit LLR 200 festgehalten

- Ort: `nrldpc.py:177, 190, 216`.
- Was: Füllbits sind sicher 0, bekommen aber nur L = +200, und alle Werte werden auf ±800 begrenzt. Bei 256QAM
  und 22,5 dB (höchster Punkt der Stufenleiter) erreicht schon das LLR eines ungestörten äußeren Punkts
  (16α)²/N0 = 268 (eigene Rechnung: α = 1/√170, N0 = 10^-2,25). Ab Es/N0 > 21,2 dB sind Kanal-LLR also sicherer als
  die Füllbits.
- Wirkung: In Min-Sum bestimmt das kleinste Eingangs-LLR die Nachricht, ein großes Füll-LLR ändert daran nichts.
  Ein Füllbit könnte nur bei einem ohnehin gescheiterten Block kippen. Keine messbare Wirkung zu erwarten.
- Behebung: Füllspalten nach jeder Schicht auf +gross zurücksetzen oder `gross` auf etwa 1e4 setzen (Begrenzung
  mitziehen).

### 5 (gering) Wahl des Basisgraphen mit B = A + L statt A

- Ort: `nrldpc.py:59-63`.
- Was: TS 38.212 §7.2.2 entscheidet mit der Transportblockgröße A ohne Prüfsumme. Der Code nimmt k samt
  Prüfsumme (so auch im Docstring beschrieben).
- Wirkung: Ein Unterschied entsteht nur für 292 < k ≤ 292 + L bzw. an der Grenze bei 3824. Keiner der 23 Fälle
  liegt dort (`pruef1.py`, Tabelle unten). Kein Einfluss auf die Ergebnisse.
- Behebung: der Ordnung halber `waehle_bg(k - 16, …)` mit HNAPs CRC16, oder die Abweichung so belassen.

### 6 (Schönheitsfehler) Totes Abbruchkriterium, Kopfzeile mit „%%"

- `fec_vergleich.py:61`: `bloecke >= 4*B and fehler == bloecke` greift nie, weil die Schleife schon nach dem ersten
  Stapel mit ≥ 120 Fehlern endet (`ZIEL_FEHLER` 120 < B = 256/500). Harmlos.
- `fec_vergleich.py:105`: `kopf` wird nicht %-formatiert, deshalb steht in `ergebnis/fec_vergleich.txt:1` wörtlich
  „1 %%". Einfaches `%` schreiben.

### 7 (gering) Selbsttest 4 ist schwach

- Ort: `selbsttest.py:58-77`.
- Was: Echte Daten und Nullwort werden an einem einzigen Punkt verglichen (MCS 5, 15,0 dB, laut
  `ergebnis/fec_vergleich.tsv` BLER ≈ 0,67). Die Toleranz 3·√(2·max) ≈ 3·√2000 ≈ 134 Blöcke bei etwa 1000 Fehlern
  deckt erst Abweichungen über rund 13 % auf.
- Ersatz: Ich habe den Decoder direkt auf Symmetrie geprüft (`pruef2.py`/`pruef3.py`). Gleiche LLR-Beträge mit
  Vorzeichen des Nullworts bzw. eines echten Kodeworts (k = 496 und 2256, je 64 Blöcke, verschiedene Störgrade,
  z. B. 38/64 und 8/64 Blockfehler) ergeben bitgleiche Ausgaben (Ausgabe XOR Daten = Nullwort-Ausgabe) und gleiche
  Iterationszahlen. Das Nullwort-Verfahren ist damit für diesen Decoder exakt gültig.
- Behebung: Die Symmetrieprüfung als Test 4 in den Selbsttest aufnehmen. Sie ist schärfer und braucht kein Monte-Carlo.

### 8 (Hinweis zur Deutung, kein Codefehler)

- `stufenleiter.py:48`, `stufen_auswertung.py:29`: Die „Shannon-Grenze" gilt für gaußsche Eingänge
  (log2(1+Es/N0)). Der „Abstand" enthält damit auch den Formverlust der QAM bzw. von BICM. Das erklärt einen Teil
  des wachsenden Abstands bei 256QAM (2,46 bis 2,75 dB gegen 1,80 dB bei QPSK 1/2, `ergebnis/stufenleiter.txt`).
- Es/N0 gilt je Datenzelle. Pilote und Schutzzeit sind nicht enthalten, die Zahlen sind kein Kanal-SNR in 200 kHz.
  Für den Vergleich ist das gleich und daher ohne Belang.
- Der Faltungskode belegt 1000/2003/3016 von 1008/2016/3024 Bits (MCS 1/3/5), die Restzellen bleiben leer wie im
  Original. Bei gleichem Es/N0 hat er damit 0,035/0,028/0,012 dB weniger Blockenergie (eigene Rechnung
  10·log10(e/n)). Das gehört zum Kode selbst (feste Rate) und ist fair.

## Geprüft und in Ordnung

LDPC (`nrldpc.py`) gegen TS 38.212:
- Tabellen: Sionna- und srsRAN-Quelle sind gleich, 316/197 Kanten (`pruef2.py`). Ankerwerte BG1 Zeile 0 Spalte 0 =
  250 307 73 223 211 294 0 135 und BG2 = 9 174 0 72 3 156 143 145 (`ext/sionna_bg/5G_bg1.csv:3`,
  `5G_bg2.csv:3`) entsprechen Tab. 5.3.2-2/-3. Die Satzspalten 0–7 entsprechen iLS 0–7, `P mod Zc` gemäß §5.3.2.
- Hubgrößen (Tab. 5.3.2-1), kb für BG2 (10/9/8/6 an den Grenzen 640/560/192 mit B), minimales Zc mit kb·Zc ≥ K',
  K = 22·Zc bzw. 10·Zc, Füllbits = 0 an den Stellen K'…K−1 (`nrldpc.py:86-94, 137-139`). Parameter aller 23
  Fälle (`pruef1.py`), z. B. MCS 0: BG2 Zc 64, MCS 1: BG1 Zc 36, MCS 5: BG1 Zc 104, MCS 6: BG2 Zc 208. Kein Fall
  wiederholt Bits, keiner braucht eine Kodeblock-Segmentierung (k ≤ 3360 < 3840).
- Ratenanpassung §5.4.2.1: Puffer ab Spalte 2 (die ersten 2·Zc Bits ausgelassen), Ncb = 66·Zc bzw. 50·Zc, k0 = 0
  für Redundanzversion 0, Füllbits übersprungen, zyklisches Weiterlesen bei Wiederholung (`nrldpc.py:97-99`).
- Bitverschachteler §5.4.2.2: f[i+j·Qm] = e[i·E/Qm+j]. Direkt gegen die Normschleife verglichen, gleich
  (`pruef2.py`). Die Umkehrung im Decoder stimmt (`nrldpc.py:181-184`).
- Verschiebungsrichtung: Eine unabhängig aufgebaute dichte Prüfmatrix mit I(P) = Einheitsmatrix P-mal nach rechts
  verschoben ergibt für 5 Fälle (BG1 und BG2, Zc 26…160) Syndrom null. Die Gegenprobe mit Linksverschiebung
  scheitert (`pruef2.py`). Kodierer, Syndrom und Decoder benutzen dieselbe Richtung (`np.roll(·, −P)` beim Lesen,
  `+P` beim Zurückschreiben).
- Erweiterungszeilen: Zeile r ≥ 4 hat die Paritätsspalte kb+r mit Verschiebung 0 und sonst nur Spalten < kb+4.
  Zeilen 0–3 haben nur Spalten < kb+4 (geprüft für beide Basisgraphen). Damit sind Kernlösung über die
  GF(2)-Inverse und direkte Berechnung der übrigen Paritäten richtig. Systematischer Teil gleich den Daten.
- Benutzte Zeilen: genau so viele, dass die höchste gesendete Spalte abgedeckt ist (`nrldpc.py:100-101`). Nicht
  gesendete Paritätsspalten haben Grad 1 und trügen nichts bei. Die ersten zwei Spalten gehen mit LLR 0 in den
  Decoder ein.
- Decoder: Variable-zu-Prüf-Nachricht = L − R_alt, Vorzeichen als Produkt aller mal Eigenvorzeichen, min1/min2
  richtig (beim eigenen Minimum min2), normiert mit α = 0,8, L = X + R_neu, Schichten in Zeilenfolge, Abbruch je
  Block nach voller Iteration bei erfülltem Syndrom. Falsche gültige Kodewörter werden als Blockfehler gezählt
  (Vergleich der Datenbits). Begrenzung symmetrisch. Gleichstände (argmin, L = 0) brechen die Symmetrie
  nachweislich nicht (Befund 7).
- Nullwort-Verfahren: gültig. Ein zufälliges s mit Vorzeichenumkehr entspricht einem verwürfelten Kodewort, und
  der Decoder ist exakt symmetrisch (Befund 7).

Faltungskode (`conv27.py`):
- Polynome 0x6d (zuerst) und 0x4f, neuestes Bit in Bit 0 (`libfec/fec.h:13-14`, `liquid-dsp/src/fec/src/fec_conv_poly.c`),
  Punktierung A 1 1 0 / B 1 0 1, die über die 6 Abschlussbits weiterläuft (`fec_conv_pmatrix.c:32`), Abschluss mit
  6 Nullbits. Mit dem gemessenen Testvektor aus `04_liquid_dsp_algorithmen.md:727, 741` bitgleich: Rate 1/2 →
  `df2c0003ae5a43d5884f197003714c79bb00`, 3/4 → `dcc00ef64f425d9c0d1267a0` (`pruef1.py`).
- Kodierte Längen gleich dem Original (`04_…md:747-755`): 1004/1000/2012/2003/3020/3016/4028 Bit ≤ e.
- Viterbi: Vorgänger und Zweigvorzeichen richtig, Korrelationsmetrik maximal, Rückverfolgung ab Zustand 0. Gegen
  vollständige ML-Suche (k = 6, 64 Kodewörter, je 200 zufällige LLR-Sätze) 200/200 gleich, ungepunktet wie
  punktiert (`pruef4.py`). Punktierte Stellen LLR 0.

QAM und Kanal (`qam.py`, `fec_vergleich.py`):
- Konstellation gleich TS 38.211 §5.1.3–5.1.5 für QPSK…256QAM, mittlere Energie 1,000000, Gray je Achse,
  LLR-Vorzeichen (positiv = 0) richtig (`pruef2.py`).
- Softwert = (d1 − d0)/N0 mit N0 je komplexem Symbol. Das ist das richtige Max-Log-LLR bei Rauschvarianz N0/2 je
  Achse. Rauschen `sqrt(n0/2)·(N + jN)`, n0 = 10^(−Es/N0/10), also Es/N0 je Datenzelle bei Es = 1.

Fairness und Statistik:
- Gleiche Nutzlast (496…2256 Bit wie die HNAP-Transportblöcke samt CRC16, `04_…md:747-755`), gleiche Zelle,
  gleicher Demapper, gleiche Rauschdefinition. LDPC nutzt alle e Bits, der Faltungskode höchstens e (Befund 8).
- Zufallszahlen: je Punkt eigener Startwert aus (Fall, Kode, Es/N0), reproduzierbar unabhängig von der Reihenfolge
  im Pool. Konvolutions- und LDPC-Ströme sind getrennt. Die Abbruchregel (≥ 120 Fehler oder ≥ 8000 Blöcke) ist
  ausreichend, die Verzerrung durch Stopp bei Fehlerzahl liegt bei etwa 1/120 relativ und ist vernachlässigbar.
- Startwerte: Die erste Messung liegt in allen 23 Kurven bei BLER ≥ 0,79, der Schnitt bei 1 % wird immer gefunden
  (kein NaN in den Ergebnisdateien).
- `stufenleiter.py`/`stufen_auswertung.py`: Nutzlast k = ⌊R·e⌋ auf ganze Bytes, beide Dateien rechnen gleich. Die
  Dominanzprüfung (gleiche oder größere Nutzlast bei kleinerer Schwelle) ist richtig.
