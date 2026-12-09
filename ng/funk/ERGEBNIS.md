# Funkversuch HNAP-NG, 2026-11-27 nachts

Das neue Schlitzformat (44 Träger, Referenzsymbol, 13 Datensymbole, LDPC) lief über die Luft zwischen den beiden
Boards, ohne neues RTL: Abspielen über den TX-Ring des Bestands (`iqplay`), Aufnahme über den RX-Ring (`iqcap`),
Auswertung auf dem PC mit `ng/sim/funkversuch.py` (Empfänger `schlitz.py`, Decoder = Festkommamodell `ldpc_fest.py`
mit 6/9/6 bit). Board 1 (BS) sendet auf 439,7 MHz mit −10 dB, Board 2 empfängt mit fester Verstärkung 61 dB.

## Ergebnis

1. **Alle 15 Stufen werden über Funk dekodiert.** Stufenleiter aus 6 655 Schlitzen (`leiter_funk.txt`), Es/N0 je Schlitz
   gemessen (Schlitzleistung gegen das Rauschen der Sendepausen), Schwelle bei 10 % Blockfehlern gegen die Simulation
   (`ng/sim/ergebnis/leiter.txt`):

   | Stufe | Funk | Simulation | Mehrbedarf |
   |---|---:|---:|---:|
   | QPSK 1/5 … 3/4 | −0,5 / 0,5 / 2,5 / 4,4 / 5,4 dB | −1,2 / 0,5 / 2,3 / 4,0 / 5,1 dB | +0,7 / 0,0 / +0,2 / +0,5 / +0,4 dB |
   | 16QAM 1/2 … 5/6 | 7,0 / 9,7 / 11,6 / 12,5 dB | 7,1 / 9,6 / 11,0 / 12,2 dB | −0,1 / +0,1 / +0,6 / +0,3 dB |
   | 64QAM 2/3 … 5/6 | 15,3 / 16,9 / 18,9 dB | 14,5 / 16,1 / 17,7 dB | +0,8 / +0,8 / +1,1 dB |
   | 256QAM 2/3 … 5/6 | 20,7 / 23,6 / 27,6 dB | 19,1 / 21,1 / 23,0 dB | +1,6 / +2,5 / +4,5 dB |

   Je Stufe 300 bis 650 Schlitze in 1-dB-Klassen; die Schwellen sind auf etwa ±0,5 dB genau. Für 1 % reicht die Menge nicht.
2. **Der Empfänger braucht im Schlitz eine komplexe Gerade statt der Phasengeraden.** Die Strecke schwankt im Betrag
   (bis etwa 0,5 dB je ms, ±2,5 dB über Sekunden; auch im Normalbetrieb sichtbar). Nur mit Phasengerade:
   Fehlervektor −19 … −22 dB, bei Nennpegel 256QAM 5/6 mit 47 % Blockfehlern (`flach_phasengerade.txt`). Mit komplexer
   Gerade (`schlitz.empfange(phase_glatt=-1)`): −23,5 … −25 dB, alle Stufen bis 256QAM 2/3 fehlerfrei, 256QAM 3/4 1 von 20,
   256QAM 5/6 3 von 19 (`flach_komplexgerade.txt`). Kosten im reinen Rauschen höchstens 0,1 dB
   (`ng/sim/ergebnis/komplexgerade.txt`). Ein Ausgleich nur der Phase je Symbol hilft nicht.
3. **Eine Phasenmodulation von etwa ±0,067 rad (±3,8°) mit 3,70 kHz begrenzt die Signalgüte auf etwa 26 dB.**
   Gemessen an einem reinen Ton (`aufnahmen/ton_40khz.txt.gz`): Seitenlinien bei ±3,70 kHz mit je −29,7 dBc, bei
   ±7,4 kHz −45 dBc; die Frequenz schwankt zwischen den Aufnahmen (3 693 … 3 703 Hz), ist also nicht quarzgenau.
   Sie liegt fast auf dem Trägerabstand (4 kHz) und wirkt als Nachbarträger-Störung; daher der Mehrbedarf der
   256QAM-Stufen. Thermisch wären bei Nennpegel 39 dB da. Welches Board sie erzeugt (Sender von Board 1 oder Empfänger
   von Board 2), ist mit zwei Boards nicht zu trennen – dazu braucht es einen dritten Empfänger.
4. **44 Träger kommen sauber durch die vorhandenen Ratenwandler und Filter:** Fehlervektor je Träger gleichmäßig, die
   Randträger ±21, ±22 sind nicht schlechter (`laeufe/untersuchung_schlitze.py`).
5. Pegel: Nennpegel des Stroms (Effektivwert 8 196) entspricht den stärksten Symbolen des Normalbetriebs
   (am Empfänger gemessen: 9 500 gegen 9 600 … 12 000); der Abspielring wurde nie darüber ausgesteuert.

## Nicht gemessen
- Schwellen bei 1 % Blockfehlern, Nachführung über mehrere Schlitze, Wiederholung mit Zusatzredundanz, Uplink.
- Ursache der Betragsschwankung der Strecke (sieht aus wie ein bewegter Reflektor, z. B. Lüfter; nicht geklärt).

## Wiederholen
```
python3 ng/sim/funkversuch.py erzeuge strom.txt leiter 240 -15.2      # oder: flach 90
# strom.txt nach Board 1 (/dev/shm), dort:  /root/hnap/iqplay -d mem -m tx strom.txt
# gleichzeitig auf Board 2:  for i in $(seq 1 175); do /root/hnap/iqcap -d mem /dev/shm/c.txt && cat /dev/shm/c.txt; sleep 0.035; done
python3 ng/sim/funkversuch.py werte strom.json aufnahmen.txt.gz lauf   # danach: funkversuch.py tabelle ...
```
Board 2 dafür ohne `--agc` mit fester Verstärkung starten (nach `systemctl restart hnap-hochlauf@ue`). Zwischen zwei
Aufnahmen mindestens 32 ms warten, sonst enthält der Ring alte Abschnitte. `laeufe/` enthält je Lauf die Beschreibung
des Stroms (`.json`) und die Schlitzliste (`.tsv`), `aufnahmen/` die Rohdaten (13 Läufe Stufenleiter, 1 Lauf
Nennpegel, 1 Messton).
