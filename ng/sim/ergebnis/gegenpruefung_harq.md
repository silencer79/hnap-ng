# Gegenprüfung HARQ (harq.py, harq_messung.py, ergebnis/harq.txt, harq.tsv)

Stand 2026-11-26. Geprüft wurden Code, Theorie-Plausibilität und Stichproben mit einer eigenen, unabhängigen Nachmessung.

## Eigene Läufe

| Datei | Inhalt |
|---|---|
| `ng/sim/gp_harq_nachmessung.py` | eigenes Prüfskript: echte Kodewörter (Kodierer `nrldpc.NRLDPC` über alle Zeilen, kein verwürfeltes Nullkodewort), eigene Ratenanpassung als wörtliche Schleife nach TS 38.212 §5.4.2.1, eigener Bitverschachteler §5.4.2.2, Decoder `nrldpc.NRLDPC.dekodiere` über **alle** Zeilen (ohne die Zeilenauswahl aus harq.py), eigene Zufallszahlen (Startwert 20261126 + Punktnummer). Zusatzverfahren: Wiederholung mit exakten Log-MAP-Bit-Softwerten („WdhExakt") und mit Mittelung der Empfangssymbole („WdhSym"). |
| `ng/sim/gp_harq_nachmessung.log` | 13 Punkte zu je 5000 Blöcken, 4 Prozesse in hnap.slice, 157 s |
| `ng/sim/gp_harq_nachmessung_exakt.log` | 4 Punkte zu je 3000 Blöcken (WdhExakt, n = 4), 66 s |
| `ng/sim/gp_harq_punkt_64qam34_825.log` | Punkt des Autors mit `harq_messung.py punkt 64qam34 8.25 1000 3000` neu gerechnet |

Gemessen wurde nur nach der letzten Sendung n; an allen gewählten Punkten ist laut harq.tsv R(n−1) = 1, dort ist „Fehler nach n" gleich dem Restfehler Rn. Schwelle wie beim Autor: 1 %, linear in log10 interpoliert.

## Stichproben: eigene Schwelle gegen Autor

| | Stufe | Verfahren | n | eigene Messung | eigene Schwelle | Autor (harq.txt Teil a) | Differenz |
|---|---|---|---|---|---|---|---|
| A | 256QAM 5/6 | IR | 2 | 13,25 dB: 96/5000; 13,50 dB: 0/5000 | 13,28 dB | 13,33 dB | −0,05 dB |
| B | 64QAM 3/4 | IR | 4 | 4,25 dB: 246/5000; 4,50 dB: 17/5000 | 4,40 dB | 4,39 dB | +0,01 dB |
| C | 64QAM 3/4 | Wdh | 2 | 12,75 dB: 79/5000; 13,00 dB: 0/5000 | 12,77 dB | 12,78 dB | −0,01 dB |
| D | QPSK 1/2 | IR | 2 | −2,00 dB: 66/5000; −1,75 dB: 9/5000 | −1,97 dB | −1,95 dB | −0,02 dB |
| E | 256QAM 5/6 | Wdh | 2 | 19,50 dB: 137/5000; 19,75 dB: 4/5000 | 19,57 dB | 19,57 dB | 0,00 dB |

Quelle: `gp_harq_nachmessung.log`. Punktweise liegen die Fehlerraten innerhalb von etwa 1,5 Sigma der harq.tsv-Zeilen (z. B. 256QAM IR 13,25 dB: 72/3000 = 0,0240 gegen 96/5000 = 0,0192; 64QAM IR 4,25 dB: 111/2000 = 0,0555 gegen 246/5000 = 0,0492). Einzige leichte Spannung: 256QAM IR 13,50 dB, Autor 2/1250, eigene 0/5000 – bei so kleinen Zahlen nicht aussagekräftig. Die vom Autor geschätzte Unsicherheit von etwa ±0,05 dB passt zu diesen Abweichungen.

Damit sind auch zwei Dinge unabhängig bestätigt, die im Code nur innerhalb von harq.py geprüft waren: (1) die Ratenanpassung rv0–3 (eigene Schleife, echte Kodewörter, eigener Verschachteler liefern dieselben Schwellen); (2) das Weglassen der Zeilen ohne empfangene Grad-1-Spalte ändert nichts (eigener Lauf dekodiert über alle 42/46 Zeilen).

Erzeugungsprüfung: `harq_messung.py punkt 64qam34 8.25 1000 3000` liefert IR R2 = 0,6040 (604/1000), Wdh R1..4 = 1 – gleich der Zeile in harq.tsv (`gp_harq_punkt_64qam34_825.log`). Die Schwellen in harq.txt Teil a lassen sich mit `harq_messung.schwelle` aus harq.tsv exakt nachrechnen (ohne Schreiben, Ausgabe gleich allen 24 Werten).

## Ursache des Wiederholungsverlusts bei QAM

Der Autor nennt 0,11–0,61 dB „Verlust durch Max-Log-Softwert-Addition". Eigene Messung:

| Stufe, n | Max-Log-Addition (Autor) | exakte Log-MAP-Addition (eigen) | Symbolmittelung (eigen) |
|---|---|---|---|
| 64QAM 3/4, n=2 | 12,78 dB (eigen nachgemessen 12,77) | 12,77 dB (12,75 dB: 71/5000; 13,00 dB: 2/5000) | bei 12,50 dB: 227/5000 = 0,045 (Max-Log-Wdh dort 155/1000 = 0,155, harq.tsv) |
| 64QAM 3/4, n=4 | 10,27 dB | 10,21 dB (10,00 dB: 315/3000; 10,25 dB: 18/3000) | – |
| 256QAM 5/6, n=4 | 16,95 dB | 16,95 dB (16,75 dB: 362/3000; 17,00 dB: 16/3000) | – |

Quellen: `gp_harq_nachmessung.log`, `gp_harq_nachmessung_exakt.log`. Die Symbolmittelung bei 12,50 dB entspricht einer Sendung bei 15,51 dB; der Autor misst dort für eine Sendung 0,0565 (harq_selbsttest.log:19), also ist die volle Energieaddition von 3,01 dB auch bei 64QAM erreicht.

Folgerung: Die Zahlen (0,11–0,61 dB) stimmen, die Ursache nicht. Fast der ganze Verlust kommt von der **bitweisen** Addition der Softwerte (die Bits eines Symbols werden getrennt kombiniert, die gemeinsame Information im Symbol geht verloren); die Max-Log-Näherung macht höchstens etwa 0,06 dB aus (64QAM n=4), bei 256QAM n=4 gar nichts Messbares. Eine Verbesserung „exakte Softwerte statt Max-Log" brächte also nichts; nur Symbolmittelung (Chase auf Symbolebene) holt den Verlust zurück.

## Theorie-Plausibilität

- Zwei gleiche Sendungen bei QPSK = 3,01 dB: Autor 2,98/4,76/6,03 dB gegen 3,01/4,77/6,02 dB – stimmig.
- Obergrenze für den IR-Vorteil bei QPSK 1/2, n=2 (Gaußkanal-Kapazität): Shannon bei 1 Bit/Zelle 0,00 dB, bei 0,5 Bit/Zelle −3,83 dB, also höchstens etwa 3,83 − 3,01 = 0,82 dB mehr als Chase (Rechnung mit 10·log10(2^eta − 1)). Gemessen 0,75 dB – plausibel.
- Bei 256QAM 5/6 ist der mögliche Abstand viel größer (Shannon n=2: 9,58 dB gegen Chase-Grenze 22,46 − 3,01 = 19,45 dB); 6,23 dB gemessener IR-Vorteil – plausibel.
- Mutterkodrate nach vollem Ringumlauf: 64QAM 3/4 2264/6840 = 0,331, 256QAM 5/6 3360/10400 = 0,323 (eigene Rechnung aus harq.py-Objekt); nach 3–4 Sendungen wird der Ring also umlaufen, weitere Bits sind Wiederholung. Die abflachenden Shannon-Abstände (3,04 → 3,80 → 3,67 dB bei 64QAM) passen dazu.

## Code

- k0 nach Tabelle 5.4.2.1-2 (BG1 0/17/33/56, BG2 0/13/25/43, Ncb = N): richtig (harq.py:24, 48); Werte im Protokoll stimmen (13·64 = 832, 17·104 = 1768, 56·160 = 8960 …).
- Füllbits als NULL übersprungen (harq.py:50, d_k = c_(k+2Zc)): richtig.
- Verschachteler §5.4.2.2 (nrldpc.py:113–116): richtig, mit eigener Umsetzung gleiche Ergebnisse.
- Rauschen und Softwerte: Es = 1, komplexes Rauschen Leistung N0, LLR = (d1 − d0)/N0 (qam.py:48, harq_messung.py:108, 119): richtig.
- Min-Sum-Umstellung (harq.py:120–134) mit Gleichstands-Behandlung gleichwertig zu nrldpc.py:204–213; Bitgleichheit im Protokoll und durch die eigene Nachmessung bestätigt.
- E[N] = 1 + R1 + R2 + R3 und D = K/8·(1 − R4)/E[N] (harq_messung.py:152–155): richtig (Erneuerungsansatz).
- Keine Rechenfehler gefunden. Kleinere Mängel:
  - harq_messung.py:275 und :483 (und harq.txt:31) schreiben den Wdh-Verlust der Max-Log-Näherung zu; gemessen ist es die bitweise Addition (siehe oben).
  - Selbstprüfung b/c (harq_messung.py:224, 243–244) nennt „eigene Zufallszahlen", benutzt aber denselben Startwert wie die Messpunkte (harq_messung.py:109): 64QAM 15,50 dB ergibt 113/2000 in Selbsttest und harq.tsv gleich. Kein Fehler im Ergebnis, nur keine unabhängige Stichprobe gegen die Messdaten.

## Urteil je Kernzahl

| Nr. | Aussage | Urteil |
|---|---|---|
| 1 | QPSK 1/2 Schwellen IR 1,78/−1,95/−3,92/−4,88, Wdh 1,78/−1,20/−2,98/−4,25 dB | bestätigt (IR n=2 nachgemessen −1,97 dB; übrige aus harq.tsv exakt nachgerechnet) |
| 2 | 64QAM 3/4 Schwellen IR 15,67/8,78/6,41/4,39, Wdh …/12,78/11,27/10,27 dB | bestätigt (IR n=4: 4,40 dB; Wdh n=2: 12,77 dB) |
| 3 | 256QAM 5/6 Schwellen IR 22,46/13,33/10,40/7,48, Wdh …/19,57/18,01/16,95 dB | bestätigt (IR n=2: 13,28 dB; Wdh n=2: 19,57 dB) |
| 4 | Erstsendung weicht −0,02/+0,03/−0,03 dB von stufenleiter.txt ab; ±0,05 dB | bestätigt (stufenleiter.txt:4/13/17; eigene Abweichungen −0,05 … +0,01 dB) |
| 5 | IR gegen Wdh 0,75/0,94/0,63; 4,00/4,87/5,88; 6,23/7,61/9,48 dB | bestätigt (Differenzen aus 1–3; eigene Werte für 256QAM n=2: 19,57 − 13,28 = 6,29 dB) |
| 6 | IR gegen Erstsendung 3,73/5,70/6,66; 6,90/9,27/11,29; 9,13/12,07/14,99 dB | bestätigt (Rechnung aus Teil a) |
| 7 | Wdh gegen Erstsendung, 0,11–0,61 dB „Verlust durch Max-Log-Softwert-Addition" | Zahlen bestätigt; **Ursache widerlegt**: exakte Bit-Softwerte verlieren gleich viel (12,77/10,21/16,95 dB gegen 12,78/10,27/16,95 dB) |
| 8 | Treppe 256QAM 420/210/140/105 Byte ab 22,46/13,33/10,40/7,48 dB | bestätigt als Näherung (an der Schwelle n selbst ist D etwa 1 % kleiner, z. B. 207,5 Byte bei 13,25 dB, harq.txt:136) |
| 9 | Treppe 64QAM 283/141,5/94,3/70,8 Byte | bestätigt (gleiche Einschränkung) |
| 10 | 22,00 dB: E[N] 1,465, 286,7 gegen 224,7 Byte; 1 Byte/Schlitz = 1,882 kbit/s | bestätigt (420/1,465 = 286,7; 420·0,535 = 224,7; 32 bit/17 ms = 1,882 kbit/s) |
| 11 | Shannon-Abstände IR 1,88–2,35 / 3,04–3,80 / 3,75–4,75 dB, Wdh 7,04–13,58 dB | bestätigt (Formel nachgerechnet, harq.txt:172–192) |
| 12 | Mehrbedarf gegen passende Erststufe IR +1,15…+2,86 dB, Wdh +5,15…+11,58 dB | bestätigt als Schätzung (Interpolation nachgerechnet: 7,63/4,70/2,48 dB aus stufenleiter.txt) |
| 13 | Selbstprüfung b bitgleich; BLER 0,0800/0,0565/0,4675 gegen 0,0801/0,0480/0,4258 | bestätigt (harq_selbsttest.log:15–20); Stichprobe nicht unabhängig von harq.tsv |
| 14 | Selbstprüfung c: QPSK 0,0767 gegen 0,0800; 64QAM 0,1523 gegen 0,0565; 256QAM 0,6877 gegen 0,4675 | bestätigt (harq_selbsttest.log:22–24) |
| 15 | k0-Werte; QPSK 1/2 deckt 2920 von 3064 Ringbits; 144 nie gesendete Bits „Spalten 43–44" | k0 und 2920/3064 bestätigt; **Spaltenangabe widerlegt**: die 144 Bits sind c-Index 2736–2879, also 16 Bits aus Spalte 42 und je 64 aus Spalten 43 und 44 (eigene Rechnung mit harq.HARQLDPC). Benutzte Zeilen 40 von 42 (Zeilen 33, 34 fehlen) stimmt. |
| 16 | 108 Punkte, 155 250 Blöcke, 9 Läufe, je unter 4 Minuten; Erzeugungsprüfung | bestätigt (harq.tsv: 216 Zeilen = 108 Punkte, Summe 155 250; längster Lauf 203 s, harq_256qam56_fein_a.log; Punkt 64QAM 8,25 dB bitgleich reproduziert) |

Aussagen der Zusammenfassung: „IR ist Sicherheitsnetz, ersetzt keine Stufenanpassung" – folgt aus 12 (Schätzung), bestätigt. „Decoder nimmt nur Zeilen mit empfangener Grad-1-Spalte, bitgleich zu nrldpc für rv0" – bestätigt, zusätzlich durch Dekodierung über alle Zeilen gestützt.

## Offen (nicht geprüft)

- Nur AWGN; Schwund nicht gemessen (vom Autor genannt).
- Festes Limit 20 Iterationen: an den Schwellen nach 3–4 Sendungen im Mittel 9–10 Iterationen (harq.tsv, iter-Spalten); ob mehr Iterationen den IR-Gewinn bei niedriger wirksamer Rate erhöhen, ist nicht untersucht.
- Ob die Protokolle zur älteren Programmfassung gehören, lässt sich nur über die Reproduktion eines Punkts stützen (gelungen); die übrigen Punkte wurden nicht einzeln neu gerechnet.

## Gesamturteil

Das Ergebnis trägt. Alle fünf nachgemessenen Schwellen liegen innerhalb von 0,05 dB des Autors, obwohl der eigene Aufbau Kodierung, Ratenanpassung, Verschachtelung, Zeilenauswahl und Zufallszahlen unabhängig ersetzt. Zu korrigieren sind zwei Nebenaussagen: Der Wiederholungsverlust bei QAM kommt von der bitweisen Softwert-Addition, nicht von Max-Log; die nie gesendeten 144 Ringbits bei QPSK 1/2 liegen in den Spalten 42–44, nicht 43–44.
