# Kurzbericht: Ein Funkmodem vom Prozessor in den FPGA verlagern – mit KI-Agenten

Stand: 26. November 2026 · privates Projekt · Entwurf, Simulation und FPGA-Bau fertig, am Gerät noch nichts gelaufen

## Worum es geht

HNAP ist ein Open-Source-Datenfunkmodem aus dem Amateurfunk: Es überträgt IP-Verkehr im 70-cm-Band mit
einem OFDM-Verfahren, ähnlich einem sehr schmalbandigen WLAN mit festen Zeitschlitzen. Bisher läuft die
gesamte Signalverarbeitung als Software auf dem kleinen ARM-Prozessor eines SDR-Funkmoduls.

Mein Ziel: Die Signalverarbeitung in den FPGA eines LibreSDR-Boards (Xilinx Zynq 7020 mit AD936x-Transceiver)
verlagern. Der Prozessor behält nur noch die Protokolllogik. Das entlastet den Prozessor und macht das Zeitverhalten
deterministisch.

## Wie gearbeitet wird

Die Arbeit erledigt nicht ein einzelner KI-Assistent, sondern ein gesteuertes Team von KI-Agenten
(Claude Code mit Workflows):

1. **Analyse:** Zehn Agenten haben parallel je ein Teilgebiet gelesen – den Modem-Quelltext, die verwendete
   Signalverarbeitungsbibliothek, die Zielplattform und mögliche wiederverwendbare Bausteine. Jedes Ergebnis
   hat ein zweiter Agent gegen den Quelltext gegengeprüft und korrigiert.
2. **Entwurf:** Drei Agenten haben unabhängig voneinander je eine Architektur vorgeschlagen. Ein vierter hat
   daraus die endgültige Architektur und einen Plan mit Arbeitspaketen gebaut, ein fünfter hat beides
   auf Lücken geprüft.
3. **Umsetzung:** Je Arbeitspaket schreibt ein Agent die Hardwarebeschreibung samt Test. Ein zweiter,
   unabhängiger Agent nimmt das Paket ab – unter anderem baut er absichtlich Fehler ein und prüft, ob der
   Test sie findet. Bei Mängeln gibt es Nacharbeit.
4. **Korrektur:** Vor dem ersten Einschalten wurde der Entwurf mit einem zweiten Projekt verglichen, das auf
   demselben Board schon läuft. Das ergab sieben Korrekturpakete (Stiftbelegung, Hochlauf, Prozessor-Programme),
   die genauso umgesetzt und abgenommen wurden.
5. **Gesamtprüfung:** Zum Schluss laufen alle Prüfpakete noch einmal in einer frischen Kopie des Endstands.

Grundlage der Prüfung ist die Original-Software: Sie wurde auf dem PC gebaut und liefert Referenzdaten für
jede Verarbeitungsstufe. Die Hardware muss diese Daten bitgenau bzw. innerhalb enger Toleranzen treffen.

## Stand

| Abschnitt | Status |
|---|---|
| Analyse, Architektur, Plan | fertig |
| Referenz-Software und Testdaten | fertig |
| Grundbausteine, Sende- und Empfangsketten, Synchronisation, Gesamtsystem | fertig, alle Pakete abgenommen |
| FPGA-Bau | fertig: ein Bitstrom, Zeitvorgaben eingehalten (Reserve 0,2 ns), 40 % des Bausteins belegt |
| Prozessor-Software (Andockschicht für das unveränderte HNAP-Protokoll) | gebaut, gegen das simulierte FPGA geprüft und abgenommen; ein Kriterium ersetzt (unten) |
| Korrekturrunde nach dem Vergleich mit dem laufenden Projekt | fertig, sieben Pakete abgenommen |
| Gesamtprüfung auf dem Endstand | 36 Prüfpakete, 35 bestanden; das letzte meldet nur das ersetzte Kriterium, wie erwartet |
| Messung und Abnahme am echten Gerät | offen, braucht Hardware und mich |

**Das ersetzte Kriterium:** Die Statistik des Protokollstapels soll in der Simulation wörtlich mit einem Lauf der
Original-Software übereinstimmen. Das ist in einer von zwei Rollen aus Gründen des Aufbaus nicht erreichbar; ein
Ersatzvergleich unter gleichen Bedingungen ist exakt erfüllt. Ich habe entschieden, dass dieser Ersatz gilt.

**Die Einschränkung der Gesamtprüfung:** Sie lief in zwei Teilen, weil der Rechner dazwischen abgestürzt ist. Kein
Paket ist an einer Prüfung gescheitert; für eine Prüfung „in einem Zug“ müsste der Lauf wiederholt werden (rund drei Stunden).

Bisher ist alles nur simuliert. Auf dem Board gelaufen ist noch nichts.

## Aufwand

- Analyse und Entwurf: 23 Agenten, knapp 1,5 Stunden Laufzeit.
- Grundbausteine: 38 Agenten, knapp 4 Stunden Laufzeit.
- Ketten, Gesamtsystem, FPGA-Bau, Prozessor-Software und Korrekturrunde: nicht mehr einzeln gezählt. Diese Abschnitte
  liefen vom 24. bis 26. November; dazu kamen sechs Anläufe der Gesamtprüfung von bis zu drei Stunden Rechenzeit.
- Mein eigener Anteil: Ziel vorgeben, Zwischenstände lesen, über Rechenkontingent und Rechner entscheiden.

## Was ich daraus mitnehme

- **Gegenprüfung ist der entscheidende Teil.** Die unabhängige Abnahme hat mehrfach Abweichungen gefunden,
  die der schreibende Agent nicht gemeldet hatte, und drei Fehler korrigiert, die in allen drei
  Architekturentwürfen gleich falsch standen. Der Vergleich mit dem laufenden Projekt hat sechs Fehler in Hochlauf
  und Stiftbelegung aufgedeckt, mit denen das Gerät nicht oder falsch gelaufen wäre – die Simulation hatte sie nicht gefunden.
- **Die Agenten melden auch, was nicht geht.** Mehrere Abnahmekriterien waren objektiv nicht erreichbar, etwa
  weil die Referenz-Software selbst Rundungs-Eigenheiten hat. Das wurde mit Messwert dokumentiert statt
  passend gemacht.
- **Eine prüfbare Referenz ist Voraussetzung.** Ohne die Original-Software als Maßstab wäre diese
  Arbeitsweise nicht möglich.
- **Der Rechner ist eine echte Grenze.** Die Agenten haben die Prüfläufe nach der Zahl der Prozessorkerne ausgelegt,
  nicht nach dem Arbeitsspeicher. Der Rechner ist dabei an einem Tag zweimal abgestürzt; das hat rund einen Tag
  gekostet. Seitdem gibt es eine gemessene, harte Speichergrenze für alle Läufe.
- **Auch der Prüfaufbau macht Fehler.** In zwei der sechs Anläufe lag ein Fehlschlag nicht am Entwurf, sondern an der
  Prüfung selbst (ein zu langer Verzeichnisname, zwei Pakete in falscher Reihenfolge).
- **Grenzen:** Rechenkontingent und Rechner sind der Engpass, und die Abnahme am echten Funkgerät bleibt Handarbeit.
