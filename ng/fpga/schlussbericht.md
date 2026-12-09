# HNAP-NG – Schlussbericht

Stand 2026-12-02 abends. Endstand **C4p** (`ng/stand/c4p_sw`, Prüfsummen in `programme.sha256`), Bitstrom **C4b**
(`hnap_ng_c4b.bit.bin`). Der Stand liegt auf beiden Boards unter `/root/hnap_ng`. Die Boards laufen wieder auf TETRA.
Die sechs Schritte der Roadmap (`ng/fpga/roadmap_ende.md`) sind geschlossen.

## Was das System kann

Gemessen am 2026-12-02 mit zwei Boards im selben Raum: BS (192.168.2.156) mit PA, Sendepegel −25 dB; UE (192.168.2.36)
mit Sendeverstärker, Sendegrenze −25 dB. Mitschriften in `ng/funk/c4_2026-12-02/`.

| Eigenschaft | Messwert |
|---|---|
| Anmeldung nach Programmstart des UE | 12 von 12 mit der ersten Anfrage, angemeldet nach 0,4 – 3,1 s |
| Durchsatz, 10 min Last je Richtung mit 800 kbit/s Angebot | UL 725 kbit/s, DL 662 kbit/s |
| Falsche Blöcke in diesen 10 min | UL 97 von 66 170 (0,15 %), DL 2 von 58 345; kein Block verloren, die Wiederholung fängt alle ab |
| Laufzeit (Ping, 50 Pakete) | 22 / 37 / 55 ms (kleinste / mittlere / größte) |
| Zeitlage des UL an der BS | 592 von 592 Sekunden im Soll (−4 ± 2 Achtel Abtastwert) |
| Rastersprünge des UE in 10 min | 0 (vor der Taktnachführung 112 in 5 min) |
| Wiederanmeldung nach 10 s ohne DL | 6 von 6 innerhalb rund 1 s, bei −25 dB und bei −83 dB BS-Pegel |

Verhalten bei sinkendem DL-Pegel (BS-Sendepegel im laufenden Verkehr abgesenkt und wieder angehoben; der UL blieb bis
−75 dB bei 724 kbit/s):

| BS-Sendepegel | SREF am UE | DL-Durchsatz |
|---|---|---|
| −25 bis −55 dB | 38 – 31 dB | 665 kbit/s |
| −65 dB | 22 dB | 480 kbit/s |
| −75 dB | 12 dB | 230 kbit/s |
| −85 dB | 2,3 dB | 44 kbit/s |
| −87 dB | 0,7 dB | 28 kbit/s |
| −89 dB | −1 dB | Abriss: die Anmeldung geht etwa einmal je Minute verloren und steht nach rund 1 s wieder |

Die Regelungen, die dabei arbeiten:

- **Empfang des UE:** regelt auf −18 dB am Synchronsymbol (hier 11 – 14 dB Verstärkung, am Rand 71 dB). Ohne
  Synchronisation sucht das UE mit der Verstärkung nach unten, damit es auch bei sehr starkem DL anläuft.
- **Sendeleistung des UE:** die BS regelt sie auf 26 dB UL-SNR.
- **Zeitvorhalt:** in Achteln eines Abtastwerts, die BS brauchte in 10 min keinen Stellbefehl.
- **Frequenz und Takt des UE:** der LO wird der BS nachgestimmt (hier +616 Hz), der Abtasttakt folgt mit (+1,4 ppm).
- **Empfang der BS:** regelt bis zur Obergrenze 34 dB und nimmt die Verstärkung bei starken Signalen zurück – bei
  eigenen UE, bei Fremdsignalen im Kanal und, über den Breitbandpegel des Funkbausteins, auch daneben. Probe mit
  Obergrenze 64 dB und einem Fremdträger: in 1 s auf 35 – 37 dB, 10 s nach dem Ende wieder 64 dB, das UE meldet sich
  danach mit der ersten Anfrage an.

## Bekannte Grenzen

- Betrieb mit mehreren UE, Sondierung und Gruppenbefehl sind nur simuliert; es gibt zwei Boards.
- Bei SREF um 22 dB wählt die BS für den DL eine zu hohe Stufe: die Hälfte der Blöcke in Stufe 14 ist falsch. Die
  Wiederholung fängt sie ab, der Durchsatz liegt dort bei 480 statt 665 kbit/s.
- Im UL bleiben einzelne falsche Blöcke, je nach Lauf 0,03 – 0,6 %, teils in kurzen Stößen. Keiner geht verloren.
- Ab SREF unter 0 dB (BS −89 dB) wandert die Zeitlage des UL und die Anmeldung reißt zeitweise ab.
- Der leise Anmeldebeginn (`--ra-leise 1`) bringt in diesem Aufbau nichts (zwei Anfragen statt einer) und bleibt aus.
- Die Synchronisation des UE meldet alle 256 Rahmen einen Rahmen lang die Lage +1. Die Ursache im PL ist nicht gesucht;
  das UE verwirft die Meldung, solange seine Zeitlage steht.
- Die Taktnachführung schreibt direkt in ein Register des Funkbausteins (debugfs). Fehlt der Zugriff, läuft das UE
  ohne sie wie im Stand C4n.
- Die Probe mit dem Fremdsignal lief mit Obergrenze 64 dB; bei den üblichen 34 dB konnte der Testsender die BS nicht
  übersteuern.
- Nach 10 s ohne DL senkte das UE in einer von sechs Proben seine Verstärkung fälschlich auf 0 dB; nach 5 s stand sie
  wieder auf dem Startwert, die Anmeldung kam trotzdem sofort.
- Das UE meldet in manchen Läufen einige verspätete Sendeaufträge (0 bis 31 je Lauf); in der Schlussmessung kam keiner
  dazu.
- Prüfstände auf dem Stand vom 2026-12-02: Systemprobe 436 Prüfpunkte bestanden, MAC-Simulation 1506 von 1506 (ein
  alter Mutant wird dort nicht erkannt). Das Hauptprogramm und die Ansteuerung des Funkbausteins – darin die Änderungen
  C4n, C4o, C4p – deckt kein Prüfstand ab; sie sind am Gerät geprüft.

## Startbefehle

Vom Rechner aus (`ng/funk/werkzeug`, das Passwort liegt nur in `/run/user/1000/hnap_pw`):

```
./c4b_hoch.sh bs ; ./c4b_hoch.sh ue                       # TETRA anhalten, Bitstrom C4b laden, Funkbaustein einstellen
BSARGS="--fein --ul-snr-soll 26 --erstfehler 20" ./c2_pl.sh hnap_ng_mac --fein   # beide Seiten starten, BS −25, UE −25 dB
FDIR=<ordner> ./c4_verkehr.sh <name> 290                  # 10 min Last je Richtung mit Auswertung
```

Auf den Boards startet `c2_pl.sh` diese Programme (danach `tap0` mit 10.123.0.1 an der BS, 10.123.0.2 am UE):

```
/root/hnap_ng/hnap_ng_mac -r bs -d mem --no-rf-enable -g 22 -t -25 --fein --ul-snr-soll 26 --erstfehler 20
/root/hnap_ng/hnap_ng_mac -r ue -d mem --no-rf-enable -g 40 -t -25 --lo-correct --fein
```

- Sendepegel: an der BS hängt die PA, `-t` nie über −25 dB (`c2_pl.sh` weist Höheres ab). UE mit Verstärker höchstens
  −25 dB, im selben Raum auch −30 dB.
- Schalter der letzten Stände: `--takt 0` (UE, ohne Taktnachführung), `--rx-breit 0` (BS, ohne Breitbandpegel),
  `--rx-gain-max N` (BS, Obergrenze der Verstärkung), `--ra-leise 1` (UE).
- Zurück auf TETRA: Board neu starten. Vor dem Neustart der BS `grep TX_ATT_OP_DB /etc/tetra/cell.conf` prüfen.
- Rückwege auf den Boards: `/root/hnap_ng/<programm>.c4o` (Stand C4o), `.c4n`, `.c4m`, `.c4l`.

## Weboberfläche

Seit 2026-12-02 spät läuft auf beiden Boards der Dienst `hnap-web` (Port 8080, startet mit dem Board, auch im
TETRA-Betrieb): `http://192.168.2.156:8080/` (BS) und `http://192.168.2.36:8080/` (UE). Quellen in `ng/web`,
aufgespielt mit `ng/funk/werkzeug/web_uebertrage.sh BOARD bs|ue GEGENSTELLE`.

- **Werte, jede Sekunde:** Anmeldung, SNR, Empfangspegel, Empfangsverstärkung, Sendepegel, Frequenzablage, Zeitlage,
  Datenrate und Blöcke je Richtung, Anteil falscher Blöcke, am UE der Abtasttakt; dazu der Verlauf von SNR und
  Datenrate über 10 Minuten, die wichtigsten Werte der Gegenstelle und die Ereignisse des Programms. Die Werte kommen
  aus den Sekundenzeilen des Programms, den Zählern von `tap0` und dem Funkbaustein; das Programm ist unverändert C4p.
- **Einstellungen:** Sendepegel, Startverstärkung, Soll des UL-SNR, Erstfehlerziel, Obergrenze der BS-Verstärkung,
  Frequenzen und die Schalter der letzten Stände. Sie stehen in `/etc/hnap_ng/hnap.conf`; „Übernehmen“ startet das
  Programm neu. Der Sendepegel lässt sich nicht über `TX_GRENZE_DB` aus `/etc/hnap_ng/web.conf` stellen (−25 dB,
  nur von Hand zu ändern).
- **Umschalten:** „Auf HNAP umschalten“ hält TETRA an, lädt den Bitstrom und startet das Programm (rund 15 s). „Auf
  TETRA umschalten“ startet das Board neu (rund eine Minute) und tut das nur, wenn `TX_ATT_OP_DB` in
  `/etc/tetra/cell.conf` nicht über der Grenze liegt. Nach dem Einschalten läuft weiterhin TETRA.
- **Gegenstelle über Funk:** Jedes Board fragt den Webdienst des anderen über die Funkstrecke ab (`tap0`,
  10.123.0.1 / 10.123.0.2, 420 Byte je Antwort, Vorgabe alle 2 s, einstellbar, 0 = aus; antwortet die Gegenstelle
  langsam, fragt es von selbst seltener). Die Seite braucht dafür keine LAN-Adresse des anderen Boards und geht auch,
  wenn das UE nicht im LAN hängt. Das Umschalten „auch die Gegenstelle“ läuft ebenfalls über Funk; nur HNAP dort
  einschalten geht über das LAN, mit der Adresse, die das Board zuletzt über Funk gelernt hat
  (`/etc/hnap_ng/gegenstelle.gelernt`). Im Leerlauf zeigt die Datenrate deshalb 2 bis 5 kbit/s.
- **Routing über die Funkstrecke** (gilt nur, solange HNAP läuft; Schalter in den Einstellungen): Die BS setzt
  Verkehr, der über Funk hereinkommt, auf ihre eigene Adresse um und gibt ihn ins LAN (`NAT`). Das UE legt seine
  Standardroute über die BS (`FUNK_STANDARD`) und trägt auf `eth0` zusätzlich 192.168.20.1/24 als Netz für Geräte
  (`GERAETE_NETZ`, die Zahl ist das dritte Oktett, 0 = aus). Ein Gerät am UE bekommt von Hand zum Beispiel
  192.168.20.2/24, Gateway 192.168.20.1, DNS 192.168.2.1. Der Kernel der Boards kann nicht nach Absender routen:
  mit der Standardroute über Funk geht auch der eigene Verkehr des UE über Funk, Ziele im eigenen LAN bleiben auf dem
  Kabel. Hängt das UE am selben LAN wie die BS, erreicht ein Gerät im Gerätenetz Adressen dieses LAN deshalb direkt
  über das Kabel und nur alles andere über Funk. Geprüft: vom UE aus und mit Absender aus dem Gerätenetz Pings ins
  Internet über Funk (43 – 64 ms, auch mit 1400 Byte); Pakete, die am Anschluss des UE ankommen, gehen mit der Adresse
  des UE über Funk zur BS. Der ganze Hin- und Rückweg mit einem dritten Gerät ist von Kevin bestätigt (2026-12-02: gesamter Verkehr seines Rechners über die Funkstrecke, Videos laufen). Eine
  Adressvergabe (DHCP) am UE gibt es nicht.
- Geprüft am Gerät: Anzeige gegen `iperf3` (UL 732 gegen 725 kbit/s, DL 680 gegen 673 kbit/s), Einstellung übernommen
  (Soll 23 dB → gemessen 23,0 dB), −20 dB Sendepegel abgewiesen, Umschalten in beide Richtungen auf beiden Boards,
  Stopp und Start, Abfrage und Umschalten der Gegenstelle über Funk ohne eingetragene LAN-Adresse. Schreibzugriffe brauchen keine Anmeldung, solange `PASSWORT` in `web.conf` leer ist.

## Spitzenbegrenzung im Sender (Stand C4q, 2026-12-03)

Nach dem Abschluss von Kevin beauftragt. Der Sender kappt die seltenen hohen Spitzen des OFDM-Signals schon digital,
damit der Sendeverstärker sie nicht stutzen muss oder das Mittel bei gleicher Spitzenleistung höher liegen kann.

- **Verfahren:** hinter dem Ratenwandler, bei 2,048 MS/s, wird an jeder Spitze über der Schwelle ein bandbegrenzter
  Impuls (81 Abgriffe, auf die Kanalbreite begrenzt) abgezogen; der Fehler bleibt damit im eigenen Kanal. Baustein
  `ng/rtl/ng_spitze.v` (ng_top/u_spitze), Modell `ng/sim/spitze_fest.py`, Prüfstand `ng/tb/spitze` (24 von 24, Ausgang
  Wert für Wert wie das Modell). Die einfachere Bauform (Betrag begrenzen vor dem Sendetiefpass) wurde verworfen: die
  Spitzen wachsen nach dem Filtern um rund 2 dB nach (`ng/sim/ergebnis/spitze.txt`).
- **Bedienung:** Weboberfläche, Einstellung „Spitzenbegrenzung im Sender" in Zehntel dB über dem Mittel (`SPITZE_DB10`:
  75 = 7,5 dB, 0 = aus, erlaubt 40 bis 120), wirkt mit dem nächsten Start des Programms; Programmoption `--spitze DB`.
  Die Kachel zeigt die Schwelle und die gekappten Spitzen je Sekunde. Vorgabe: aus.
- **Rechnung an der Wellenform** (voll belegte Schlitze, gemessen am Ausgang des Ratenwandlers):

  | Schwelle | höchste Spitze über dem Mittel | Störung im Kanal | Schulter bei ±120 kHz |
  |---|---|---|---|
  | ohne | 11,1 dB | – | −75 dB |
  | 8,0 dB | 8,1 dB | −36 dB | −61 dB |
  | 7,5 dB | 7,6 dB | −33 dB | −58 dB |
  | 7,0 dB | 7,2 dB | −30 dB | −55 dB |
  | 6,0 dB | 6,9 dB | −25 dB | −50 dB |

- **Die Schwelle ist ein fester Betrag**, bezogen auf den Effektivwert des voll belegten Signals ohne digitale
  Sendedämpfung. Nimmt die Leistungsregelung den Pegel des UE digital zurück, greift die Begrenzung dort entsprechend
  seltener (am Gerät: 10 dB zurückgenommen, keine Spitze gekappt).
- **Laufzeit:** mit Begrenzung kommt das Sendesignal 41 Abtastwerte bei 2,048 MS/s = 20 µs später. Die Regelung des
  Zeitvorhalts gleicht das aus (Zeitvorhalt 203/8 Abtastwerte mit Begrenzung auf beiden Seiten, Zeitlage an der BS im
  Soll).
- **Bitstrom:** `ng/stand/c4q_bau` – 59,61 % LUT (C4b 58,91 %), 54 DSP, 67 RAMB36 + 21 RAMB18, Zeitreserve +0,164 ns;
  der Baustein braucht 325 LUT, 6 Multiplizierer, 3 RAMB18. FEATURES 0xF9B (Bit 11 = Spitzenbegrenzung), VERSION
  unverändert. Bauprüfungen ap41 67 von 67, ap42 49 von 49; Systemprobe `c4_fein` mit Begrenzung aus unverändert.
  Programme `ng/stand/c4q_sw`, Übertragung `ng/funk/werkzeug/c4q_uebertrage.sh` (Rückweg: Programme `.c4p`, Bitstrom
  `hnap_ng_c4b.bit.bin`).
- **Am Gerät (2026-12-03, beide Boards mit C4q, BS −25 dB):** Anmeldung mit Begrenzung auf beiden Seiten in Ordnung,
  BS kappt bei 7,5 dB rund 800 bis 850 Spitzen je Sekunde, keine verworfen. DL bei rund 520 kbit/s Last, Stufe 14:
  mit 7,5 dB 0,3 bis 0,4 % falsche Blöcke, ohne 0,0 %; Stufe und Durchsatz gleich – die Strecke war dabei nicht
  ausgelastet.
- **Mit Dauerlast und großer PA (Kevins Messung am Funkmessplatz, BS −15 dB = rund 6 bis 7 W im Mittel):** die
  Schultern werden durch 7,5 dB Begrenzung nur 1 bis 2 dB besser (Abstand Dach zu Schulter 29 → 31 dB im Mittelwertbild,
  bei −20 dB kein ablesbarer Unterschied): die PA wird schon im häufigen mittleren Aussteuerbereich krumm, nicht erst
  an den seltenen Spitzen. Der DL verliert dabei Durchsatz: ohne Begrenzung 200 Blöcke/s richtig und 0,0 % falsch
  (685 kbit/s), mit 7,5 dB 152 richtig und 26 falsch je Sekunde (14,6 %, 517 kbit/s), beide Male Stufe 14 und angezeigtes
  SNR 38 dB (die Anzeige misst an den Referenzsymbolen und sieht die Störung nicht). Bei −25 dB kostete dieselbe
  Schwelle nur 0,3 bis 0,4 %: erst die Summe aus Begrenzung und Verzerrung der PA reicht für Stufe 14 nicht mehr.
  Nutzen der Begrenzung bleibt die um rund 3,5 dB kleinere Spitzenleistung bei gleichem Mittel.

## Kennlinie der BS-Endstufe (2026-12-04)

Von Kevin beauftragt, als Vorarbeit für eine Vorverzerrung. Messung mit einem RTL-SDR als unabhängigem Empfänger:
ein bekanntes, periodisches Testsignal (32 voll belegte 256QAM-Schlitze, Effektivwert wie im Betrieb) läuft über den
TX-Ring der BS (`iqplay`), der Stick schneidet mit, die Auswertung gleicht Takt und Ablage aus und mittelt über die
Perioden. Werkzeug `ng/funk/pa` (`pa_messen.sh NAME VERSTAERKUNG`, `pa_kennlinie.py`), Ergebnisse `ng/funk/pa/ergebnis`.

- **Eine Kennlinie aus drei Pegeln** (−25, −20, −15 dB, `kennlinie_bs.png`): weiche Krümmung von unten an. Bei −15 dB
  fehlen im Mittel 0,3 dB, 1 dB bei rund 5,6 dB über dem Mittel (rund 43 dBm), 2,8 dB an der höchsten gemessenen Spitze
  (+9,4 dB). Die Phase bleibt bis +5 dB innerhalb +0,6 Grad und dreht bis zur Spitze auf −2,6 Grad.
- **Eine Tabelle Verstärkung(Betrag) erklärt die Verzerrung fast ganz:** bei −15 dB liegt die Verzerrung im Kanal
  28 dB unter dem Dach, der Rest nach der Tabelle 48 dB; in den Schultern (100 bis 180 kHz) 32 dB gegen 54 dB. Ein
  Modell mit Gedächtnis bringt nichts dazu. Bei −20 dB: im Kanal 37 gegen 49 dB, Schultern 41 gegen 56 dB.
- **Gegenproben:** zwei Verstärkungen des Sticks (15,7 und 8,7 dB) geben dieselbe Kennlinie (0,04 dB, 0,1 Grad); die
  Schultern im Stick (31,6 dB bei −15 dB, 37,9 dB bei −20 dB) passen zu Kevins Analysator (29 bis 31, 35 bis 38 dB);
  künstliche Aufnahme mit bekannter Kennlinie: Abweichung 0,04 dB und 0,3 Grad.
- **Grenze der Aussage:** das ist, was ein Modell erklärt, nicht was eine Vorverzerrung am Gerät erreicht. Das
  Testsignal reicht bis 9,9 dB über dem Mittel, das Betriebssignal bis 11,1 dB; nahe der Sättigung lässt sich nicht
  mehr voll ausgleichen.
- **Vorverzerrung am Gerät geprüft (2026-12-04, BS −15 dB, je zwei Läufe ohne und mit, gleiche mittlere Leistung):**
  aus der gemessenen Kennlinie ein vorverzerrtes Testsignal gerechnet (`pa_vorverzerrung.py`) und über den TX-Ring
  gespielt. Der Ring speist vor dem Ratenwandler ein und lässt nur rund ±110 kHz durch: ausgleichen lässt sich so die
  Verzerrung im Kanal, nicht die Schultern. Gemessen: im Kanal 28,4 → 35,3 dB unter dem Dach, Schultern 100 bis
  180 kHz unverändert 32,2 dB; das Modell sagte 35,3 und 32,2 dB voraus. Die Gesamtkennlinie ist mit Vorverzerrung bis
  +5,5 dB über dem Mittel auf 0,2 dB gerade (ohne: 1,0 dB), darüber fehlt der Endstufe die Leistung (ausgleichbar bis
  +7,2 dB). Aus demselben Modell für eine Tabelle bei 2,048 MS/s im FPGA, nicht am Gerät geprüft: Tabelle allein im
  Kanal 36 dB, Schultern 39 dB; Spitzenbegrenzung 7,0 dB + Tabelle im Kanal 29 dB, Schultern 51 dB; 7,5 dB + Tabelle
  31 und 50 dB; Tabelle bei 1 dB weniger Leistung 42 und 44,5 dB (ohne Tabelle dort 30,5 und 34 dB).

## Vorverzerrung im Sender (Stand C4r, 2026-12-04)

Von Kevin beauftragt. Hinter der Spitzenbegrenzung multipliziert der Sender jeden Wert mit einem Tabellenwort, das von
seinem Betrag abhängt, und gleicht so die Krümmung der Endstufe aus. Festlegungen: `ng/fpga/c4r_naht.md`.

- **Baustein:** `ng/rtl/ng_vorverz.v` (ng_top/u_vorverz), 512 Tabellenworte (Verstärkung als komplexe Zahl, Stufe nach
  dem Betragsquadrat), 7 Takte Laufzeit, ausgeschaltet ohne Verzug durchgeschaltet. Modell `ng/sim/vorverz_fest.py`,
  Prüfstand `ng/tb/vorverz` (58 von 58: aus = Werte unverändert, ein = Wert für Wert wie das Modell). Fenster VORVERZ
  bei 0x05000, FEATURES 0x1F9B (Bit 12).
- **Bitstrom:** `ng/stand/c4r_bau` – 31 768 LUT = 59,71 % (C4q 59,61 %), 59 DSP, 67 RAMB36 + 22 RAMB18, Zeitreserve
  +0,115 ns; der Baustein braucht 41 LUT, 5 Multiplizierer, 1 RAMB18. Bauprüfungen ap41 67 von 67, ap42 49 von 49;
  Systemprobe `c4_fein` mit ausgeschalteter Vorverzerrung Wert für Wert wie C4q. Die LUT-Grenze der Bauprüfung hat
  Kevin am 2026-12-04 von 60 auf 70 % gelockert. Programme `ng/stand/c4r_sw`, Übertragung
  `ng/funk/werkzeug/c4r_uebertrage.sh` (Rückweg: Programme `.c4q`, Bitstrom `hnap_ng_c4q.bit.bin`).
- **Kalibrierdaten und Bedienung:** die Kennlinie der Endstufe liegt als `/etc/hnap_ng/kennlinie.txt` auf dem Board
  (Ansteuerung in dB, Verstärkung, Phase). Die Weboberfläche nimmt sie in der Kachel „Vorverzerrung" entgegen (Textfeld
  oder Datei, auch `POST /api/kennlinie`), rechnet daraus die Tabelle für den eingestellten Sendepegel
  (`ng/web/vorverz_tab.py`, bei jeder Änderung der Einstellungen neu) und schaltet mit `VORVERZ`. Das Programm lädt die
  Tabelle beim Start (`--vorverz`) und lässt die Vorverzerrung aus, wenn Tabelle und Sendepegel nicht zusammenpassen.
  Reicht die Kennlinie für einen Pegel nicht bis 6 dB über das Mittel, gibt es keine Tabelle.
- **Kalibrieren vom PC:** `ng/funk/pa/pa_kalibrieren.sh` – schaltet Vorverzerrung und Spitzenbegrenzung aus, misst mit
  dem RTL-Stick, lädt die Kennlinie hoch und stellt die Einstellungen zurück. Eine unsaubere Messung (Rest nach der
  Tabelle im Kanal über −38 dB) wird nicht geladen.
- **Am Gerät (BS −15 dB, Testsignal über den TX-Ring, Abstand zum Dach):**

  | | Verzerrung im Kanal | 100 bis 180 kHz | 180 bis 270 kHz |
  |---|---|---|---|
  | ohne | 28,8 dB | 32,6 dB | 39,9 dB |
  | Tabelle | 36,5 dB | 39,0 dB | 43,7 dB |
  | Begrenzung 7,5 dB + Tabelle | 31,2 dB | 46,6 dB | 59,3 dB |
  | Begrenzung 7,0 dB + Tabelle | 28,9 dB | 47,2 dB | 55,4 dB |

  Das Modell hatte für die Tabelle allein 36,0 / 38,9 / 43,6 dB vorhergesagt. Unter Last (1200 kbit/s Angebot, 50 s
  nach dem Start, Stufe 14): Tabelle allein 0,0 % falsche Blöcke, mit Begrenzung 7,5 dB 0,5 %, mit 7,0 dB 2,1 %
  (Begrenzung 7,5 dB ohne Tabelle: 14,6 %).
- **Beobachtung beim Einspielen:** nach einem der Starts (Bitstrom laden, Funkbaustein einstellen) sendete die BS einen
  Trägerrest von −7 dBc in der Kanalmitte; nach einem weiteren Start mit demselben Bitstrom −36 dBc. Das hängt am
  Abgleich des Funkbausteins beim Start, nicht am Bitstrom; die Ursache ist nicht gesucht. Messen:
  `ng/funk/pa/traeger.py`.
- **Stand danach:** beide Boards mit C4r; BS −15 dB (so vorgefunden), Vorverzerrung ein mit der Kennlinie vom
  2026-12-04 02:13, Spitzenbegrenzung aus.
