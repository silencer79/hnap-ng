# HNAP-NG – verbindliche Roadmap bis zum Ende

Festgelegt am 2026-12-02 auf Kevins Wort („Ich will eine verbindliche Roadmap bis zum Ende!“). Diese Datei ist die einzige
Arbeitsliste. Die Zeilen „Offen“ in `einbau_plan_c.md` und in den Notizen sind keine Arbeitsliste mehr.

## Ausgangsstand (fertig und gemessen)

Stand C4l auf beiden Boards, Bitstrom C4b: Anmeldung 1,1 s, 10 min Last in beide Richtungen (UL 0,03 % falsche Blöcke,
DL keiner), beide Empfänger und die Sendeleistung geregelt. Stand C4m (leiser Anmeldebeginn) gebaut und simuliert, nicht
auf den Boards.

## Regeln

1. Es gibt genau die sechs Schritte unten. Es kommt keiner dazu.
2. Jeder Schritt hat ein Kriterium und eine feste Grenze. Ist die Grenze erreicht, wird der Schritt geschlossen – mit dem
   gemessenen Ergebnis, auch wenn es schlechter ist als erhofft. Das Ergebnis steht dann im Schlussbericht unter
   „bekannte Grenzen“, nicht auf einer Liste offener Punkte.
3. Fällt unterwegs etwas Neues auf: Verhindert es das Kriterium des laufenden Schritts, wird es in diesem Schritt
   behoben. Alles andere kommt als ein Satz in den Schlussbericht. Neue Schritte setzt nur Kevin.
4. Keine neuen Prüfstände, Mutanten oder Prüfläufe. Nach einer Änderung am Programm laufen die vorhandenen Prüfläufe
   einmal (MAC-Simulation; Systemprobe nur, wenn die Andockschicht geändert wurde).
5. Sendepegel: BS nie über −25 dB, UE mit Verstärker höchstens −25 dB. Boards nach jeder Sitzung zurück auf TETRA.

## Schritte

Voraussetzung für alles: PA an, Kevin gibt Bescheid. Davor wird am Projekt nichts gearbeitet.

**Sitzung 1 (rund 4 Stunden, läuft weitgehend ohne Aufsicht)**

1. **Leiser Anmeldebeginn.** C4m auf beide Boards, `c4m_probe.sh` (je 8 Neustarts ohne und mit `--ra-leise 1`).
   Kriterium: mit der Option gelingen alle 8 Anmeldungen und brauchen im Mittel nicht mehr Anfragen als ohne → Vorgabe 1.
   Sonst bleibt die Vorgabe 0. In beiden Fällen ist der Schritt damit geschlossen.
2. **Feineinstellung.** `c4m_fein.sh` mit sechs Fällen zu je 10 min (UL-SNR-Soll 26/27, Erstfehlerziel 10/20/30 %).
   Kriterium: der Fall mit dem höchsten Durchsatz ohne Restfehler ist als Vorgabe eingetragen; bei Gleichstand bleibt
   die heutige Einstellung.
3. **Regelungen an den Rändern messen.** BS-Sendepegel im laufenden Verkehr in Stufen von −25 dB bis zum Abriss und
   zurück (`c4e_pegel.sh`). Kriterium: Messreihe liegt vor (Fehleranteil je Stufe, Pegel des Abrisses, Zeit bis zur
   Wiederanmeldung). Behoben wird nur, was im Bereich bis 6 dB über dem Abriss die Verbindung abreißen lässt.
   Nebenbei werden die Daten für die Schritte 4 und 5 aufgenommen (Verlauf am Rasterschritt, Überlastmelder des AD9361).

**Zwischen den Sitzungen (ohne Gerät):** Programmänderungen für die Schritte 4 und 5 aus den Daten von Sitzung 1.

**Sitzung 2 (rund 3 Stunden)**

4. **Falsche UL-Blöcke am Rasterschritt.** Kriterium: 10 min Last, nach einem Rasterschritt kein falscher UL-Block
   mehr. Grenze: ein Lösungsweg in Software, in dieser Sitzung geprüft. Geht es nur mit neuem Bitstrom, bleibt es bei
   0,03 – 0,07 % (die Wiederholung fängt die Blöcke ab) und steht als bekannte Grenze im Schlussbericht.
5. **BS richtet sich auch nach Fremdsignalen.** Das UE sendet als Fremdsender einen Dauerträger (`iqplay`, höchstens
   −25 dB). Kriterium: die BS nimmt ihre Verstärkung zurück, bis ihr Empfänger nicht mehr übersteuert, geht nach dem
   Ende wieder auf den Ausgangswert, und das UE meldet sich danach in unter 2 s an. Grenze wie bei Schritt 4: ein
   Lösungsweg, in dieser Sitzung geprüft.
6. **Abschluss.** Stand einfrieren und auf beiden Boards ablegen, Boards zurück auf TETRA. Schlussbericht auf einer
   Seite: was das System kann (mit Messwerten), bekannte Grenzen, Startbefehle. Danach meldet Claude: **fertig.**

## Nach dem Ende

Kevins Teil, hängt nicht an den Schritten oben: Filter am UE, Reichweitenversuch. Fällt dabei etwas
aus, das im Schlussbericht als gemessen steht, wird es nachgebessert. Alles andere ist eine neue Aufgabe, die Kevin
stellt.

Bekannte Grenzen, die schon feststehen: Betrieb mit mehreren UE, Sondierung und Gruppenbefehl sind nur simuliert (es
gibt zwei Boards). Prüfstände und Mutanten bleiben auf dem Stand vom 2026-12-02 (Systemprobe 436 Prüfpunkte bestanden;
in der MAC-Simulation wird ein alter Mutant nicht erkannt).

## Stand

Alle sechs Schritte sind am 2026-12-02 geschlossen; die Schritte 4 und 5 liefen in derselben Sitzung, weil die PA noch an war.

| Schritt | Stand |
|---|---|
| 1 Leiser Anmeldebeginn | **geschlossen 2026-12-02:** Vorgabe bleibt 0. Ohne Option 8 von 8 Anmeldungen mit je einer Anfrage (1,1 – 3,1 s), mit Option 8 von 8 mit je zwei (2,1 – 5,1 s; die leise Anfrage wird bei RA-SNR 26 – 35 dB nicht gehört). Im Schritt behoben, weil er sonst nicht messbar war: mit der PA an der BS übersteuerte das UE beim Startwert 40 dB und fand die Synchronisation nicht (26 von 32 Starts); **Stand C4n** (`ng/stand/c4n_sw`, auf beiden Boards, Rückweg `.c4m`) sucht ohne Synchronisation nach unten – 8 von 8 in 2,1 – 3,1 s. Mitschriften `ng/funk/c4_2026-12-02/` |
| 2 Feineinstellung | **geschlossen 2026-12-02:** Einstellung bleibt UL-SNR-Soll 26 dB, Erstfehlerziel 20 % (Gleichstand). Je Fall 10 min Last, UL / DL in kbit/s, falsche UL-Blöcke (alle von der Wiederholung abgefangen, kein Block verloren): 26:20 722 / 656, 0,64 % – 26:10 725 / 663, 0,14 % – 26:30 724 / 660, 0,20 % – 27:20 696 / 660, 3,4 % – 27:10 654 / 654, 4,8 % – 27:30 691 / 654, 4,5 %. Der DL streut ohne Zutun um 1,4 %, die drei Fälle mit 26 dB liegen im UL 0,4 % auseinander. Soll 27 dB ist durchweg schlechter. Mitschrift `ng/funk/c4_2026-12-02/fein_lauf.txt` |
| 3 Regelungen an den Rändern | **geschlossen 2026-12-02:** nichts zu beheben. BS-Sendepegel unter Last von −25 dB bis −89 dB (tiefer geht der Funkbaustein nicht) und zurück; UL die ganze Zeit 724 kbit/s bis −75 dB. DL-Durchsatz / SREF / falsche DL-Erstsendungen: −25 bis −55 dB 665 kbit/s / 38 – 31 dB / 0 %; −65 dB 480 kbit/s / 22 dB / 20 % (Stufe 14 zur Hälfte falsch); −75 dB 230 kbit/s / 12 dB / 17 %; −85 dB 44 kbit/s / 2,3 dB / 15 %, UL 510 kbit/s; −87 dB 28 kbit/s / 0,7 dB. **Abriss bei −89 dB (SREF −1 dB):** die Anmeldung geht etwa einmal je Minute verloren und steht nach rund 1 s wieder. Bis 6 dB darüber (−83 dB) reißt nichts ab. Rückweg: dieselben Werte wie abwärts. Wiederanmeldung nach 10 s ohne DL (Sender-LO der BS aus): 6 von 6 innerhalb rund 1 s nach Rückkehr des DL (Messauflösung 1 s), bei −25 dB und bei −83 dB. Mitschriften `rand_grob.txt`, `rand_fein.txt` in `ng/funk/c4_2026-12-02/`, Werkzeuge `c4n_rand.sh`, `c4n_abriss.sh` |
| 4 Rasterschritt | **geschlossen 2026-12-02 (vorgezogen, die PA war noch an):** Kriterium erfüllt. Ursache: die Referenzen der Boards liegen 1,4 ppm auseinander, das Raster des UE sprang alle 2,6 s (112 Sprünge in 5 min UL-Last, rund jeder zehnte kostete einen UL-Block). **Stand C4o** (`ng/stand/c4o_sw`, auf beiden Boards, Rückweg `.c4n`; `--takt 0` schaltet ab): das UE führt seinen Abtasttakt der BS nach (Teilerwort des AD9361, Fang aus der LO-Ablage mit +77 Schritten = 1,4 ppm, dann Regelung der DL-Zeitlage auf 0) und verwirft mit stehender Zeitlage Einzelmeldungen der Synchronisation (alle 256 Rahmen meldet sie einen Rahmen lang die Lage +1 – auch das gab vorher Sprünge). 10 min Last: **kein Rastersprung**, UL 726 kbit/s mit 20 von 66 336 Blöcken falsch (0,03 %, einzeln verteilt, keiner verloren), Zeitlage an der BS −5 … −3 Achtel, DL 659 kbit/s ohne falschen Block. 4 von 4 Neustarts mit der ersten Anfrage angemeldet. MAC-Simulation einmal gelaufen: 1506 von 1506. Mitschrift `takt_10min_*` in `ng/funk/c4_2026-12-02/` |
| 5 Fremdsignale | **geschlossen 2026-12-02 (vorgezogen):** Kriterium erfüllt. Fremdsender war das UE mit dem Testton seines Funkbausteins (TX1 −25 dB, Pegelstufe −12 dB; `iqplay` läuft ohne das Hauptprogramm nicht, die Zeitbasis des PL steht dann). Die Obergrenze der BS-Verstärkung stand für die Probe auf 64 dB – bei den üblichen 34 dB kann dieser Ton die BS nicht übersteuern. **Ton im Kanal (+64 kHz):** schon die bisherige Regel senkt die Verstärkung (64 → 37 dB in 1 s), weil das PL laufend Tonpakete meldet. **Ton neben dem Kanal (+192 kHz):** vorher blieb die BS auf 64 dB stehen, der Wandler war übersteuert (Breitbandpegel −9 dBFS, Übersteuerungsmelder gesetzt). **Stand C4p** (`ng/stand/c4p_sw`, auf beiden Boards, Rückweg `.c4o`; `--rx-breit 0` schaltet ab): die BS liest alle 100 ms den Breitbandpegel des Funkbausteins und wertet ihn wie ein Paket – 64 → 35 dB in 1 s, hält bei 41 dB (Pegel −20 dB, Melder frei), 10 s nach dem Ton wieder 64 dB; das UE meldet sich danach mit der ersten Anfrage an (1,4 – 1,8 s nach Programmstart), in beiden Fällen. Normalbetrieb unverändert (60 s je Richtung: UL 720, DL 663 kbit/s, kein Schritt aus dem Breitbandpegel). Vorhandener Prüfstand der Regel einmal gelaufen: 21 von 21. Mitschriften `fremd_*` in `ng/funk/c4_2026-12-02/`, Werkzeuge `c4o_fremd.sh`, `c4o_bsmess.sh` |
| 6 Abschluss | **geschlossen 2026-12-02:** Endstand C4p eingefroren (`ng/stand/c4p_sw`) und auf beiden Boards (Prüfsummen verglichen). Schlussmessung 10 min Last: UL 725, DL 662 kbit/s, UL 97 von 66 170 Blöcken falsch, keiner verloren, kein Rastersprung. Boards per Neustart zurück auf TETRA (Dienste aktiv, BS-Sendepegel −35 dB aus `cell.conf`). Schlussbericht: `ng/fpga/schlussbericht.md`. **Die Roadmap ist damit abgearbeitet: fertig.** |
