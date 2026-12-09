# HNAP-NG – MAC-Protokollentwurf (Entwurf 1)

Stand 2026-11-26. Nur Entwurf: Formate, Bitbudgets, Abläufe, Rechnungen – kein Code. Das Zeitraster bleibt (256 kS/s, FFT 64, CP 4, Symbol 68 Abtastwerte, Schlitz 14 Symbole, Teilrahmen 64 Symbole = 17 ms, Rahmen 8 Teilrahmen = 136 ms). Datenschlitz nach `ng/sim/schlitz.py:1-10` (Symbol 0 Referenz, 13 Datensymbole mit 4 Piloten = 468 Datenzellen, `schlitz.py:60`), Stufen nach `ng/sim/ergebnis/stufenleiter.txt`. UE = Endgerät, BS = Basisstation.

**Zeitachse.** Gezählt wird in DL-Symbolen an der BS („DL m/s" = Teilrahmen m, Symbol s). UL-Symbol u von UL-Teilrahmen m kommt gleichzeitig mit DL-Symbol u+34 an, ab 64 in Teilrahmen m+1 (`fpga/docs/05_mac_plattform_runtime.md:70-80`).
**Halbduplex-Regel:** Zwischen letztem Empfangs- und erstem Sendesymbol eines UE liegt mindestens ein Symbol, ebenso umgekehrt (Umschaltfenster 1 Symbol, `fpga/docs/10_hnap_manual.md:486`). Das reicht, solange 2·Entfernung/c + Umschaltzeit ≤ 265,6 µs ist; bei 50 µs Umschaltzeit ergibt das 32,3 km Zellradius [R1].
**Schätzverfahren für kurze Steuerblöcke:** Normalapproximation (NA, Polyanskiy, komplexer AWGN, 1 % Blockfehler) + 1,5 dB. Die 1,5 dB entsprechen dem gemessenen Abstand des LDPC-Prüfstands zur NA bei 504 Zellen (1,08–1,46 dB, [R0] gegen `stufenleiter.txt`). Für den Faltungskode der Steuerworte ist das eine Annahme; simuliert ist er nicht.
[R0]–[R5] sind eigene deterministische Rechnungen ohne Monte-Carlo, Ausgabe und Skript liegen jeweils nebeneinander in `/tmp/claude-1000/-home-kevin-claude-ralph-hnap/0a799b79-c390-411d-bf86-43e0153a7575/scratchpad/`: `na.txt` [R0], `rechnung.txt` [R1], `toene.txt` [R2], `verzoegerung.txt` [R3], `bilanz.txt` [R4], `rest.txt` [R5]. Der Ordner ist flüchtig, weil nur diese Datei geschrieben werden durfte.

## Kurzfassung

- **(b) Zuteilung mit Stufe, LTE-Muster:** Jede Zuteilung ist ein UE-eigenes Steuerwort (DCI) aus 20 Bit + CRC-16, verknüpft mit der UE-Kennung. Es liegt in einem Steuerbereich aus 4 Symbolen (DL 0–3) mit Bündelungsstufe 1/2/4. Stufe, HARQ-Prozess, NDI und RV stehen in jeder Zuteilung; eine Aushandlung gibt es nicht mehr.
- **(a) HARQ mit Zusatzredundanz:** asynchron, 3-Bit-Prozessnummer, 8 Prozesse je UE und Richtung. DL-Quittung als Ton im UL-Symbol 30, im UL wie bei NR über NDI. RTT 2 Teilrahmen = 34 ms.
- **(e) UL-Steuerung = zwei Tonsymbole** (UL 14 und UL 30, je 40 Töne, je Botschaft ein Ton mit voller Leistung, nichtkohärent): zwei SR-Gelegenheiten je Teilrahmen statt einer je Rahmen. UL-Verzögerung im Mittel 114,2 → 26,0 ms, maximal 182,2 → 34,5 ms [R3].
- **(c) Stufenwahl** über Kanalgüte-Meldung und äußere Schleife auf 10 % Erstversuch-Blockfehler. **(d) Nachführung** von Zeitvorhalt (1/8 Abtastwert), Leistung (TPC) und Frequenz aus Referenzsymbol und Sondierung.
- **Robustheit (Schätzung):** Steuerwort AL4 −3,3 dB, Ton −3,6 dB, Systemblock −5,0 dB, RA-Anfrage −3,55 dB. Die robusteste Datenstufe liegt bei −2,44 dB, die heutigen Steuerkanäle bei +1,9 bis +2,7 dB [R1].
- **Steueranteil** an Daten- und Steuerzellen: DL 3,36 → 9,23 %, UL 3,36 → 6,11 % [R4]. Kein Datenschlitz wird dafür kleiner.
- **(f) Anmeldung:** 16-bit-UE-Kennung (EK), Zufallszugriff mit 24-bit-Anmeldekennung und Zurückweichen. Steuernachrichten laufen nur noch als MAC-Steuerelemente in HARQ-gesicherten Blöcken.

## 1. Steuerkanäle heute (Original v1.0.0)

| Kanal | Lage | Zellen | Nutzbit (+CRC) | Kode | Schätzung 1 % | Beleg |
|---|---|---|---|---|---|---|
| DL-Steuerschlitz | DL 0–1, jeder Teilrahmen | 2 × (32 Daten + 8 Piloten), 56 von 64 belegt | 40 (+8): 10 Nibbles = 4 DL-, 4 UL-, 2 ULCTRL-Kennungen | Faltung K=7 r=1/2, verwürfelt, ohne Verschachtelung | +1,9 dB | 05_mac:96,140-151; 10_manual:229,251 |
| UL-Steuerschlitz | UL 30 und 32, je 1 UE | 1 × 32 | 16 (+8): `ul_req` 13 Bit, `keepalive`, `control_ack` | dto., unverwürfelt | +2,7 dB | 05_mac:96; 10_manual:232 |
| Sync-Info | DL 62, Teilrahmen 0 | 1 × 32 | 16 (+8): `rxgain`, `txgain` | dto., verwürfelt | +2,7 dB | 05_mac:153; 10_manual:228 |
| RA-Anfrage | UL 53, Teilrahmen 0, nach S0a S0b S1 | 1 × 32 | 16 (+8): `rachuserid` (4 Bit), Versuchszähler | dto. | +2,7 dB | 05_mac:243; 10_manual:233 |
| MAC-Nachrichten | im Datenschlitz | – | 3-Bit-ctrlID + Felder, nur Schlitz-CRC, keine Wiederholung | Stufe des Schlitzes | – | 05_mac:211-233,247 |

Die neue robusteste Datenstufe (QPSK 1/5, −2,44 dB, `stufenleiter.txt:2`) trägt damit 4 bis 5 dB weiter als jeder heutige Steuerkanal. Wer heute ULCTRL sendet, hört das DLCTRL des Folge-Teilrahmens nicht (05_mac:80; 10_manual:261).
**Physikalische Grenze:** Bei −3,5 dB je Zelle tragen 64 Zellen nur 10,9 Bit und 144 Zellen 34,5 Bit, jeweils mit Prüfsumme [R1]. Eine gemeinsame, für alle UE robuste Zuteilungstabelle (8 Schlitze × etwa 15 Bit) passt in keinen denkbaren Steuerbereich. Folge: UE-eigene Steuerworte, deren Bündelungsstufe dem Kanal des Empfängers folgt (Muster LTE-PDCCH).

## 2. Neue Formate

### 2.1 Belegung des Teilrahmens (nur Änderungen, die Datenschlitze bleiben an ihrer Stelle)

| Symbol | heute | neu |
|---|---|---|
| DL 0, 1 / DL 2 / DL 3 | DLCTRL / leer / Pilotsymbol (Code) | Steuerelemente SE0, SE1 / SE2 / SE3 |
| DL 4 | Beginn D0 | Referenzsymbol von D0, zugleich Kanalschätzung für SE0–SE3; wird immer gesendet |
| DL 49–58, Teilrahmen 0 | leer (D3 entfällt wegen Sync) | Systemblock (49 Referenz, 50–58 Daten, 324 Zellen) |
| DL 59–62, Teilrahmen 0 | S0a S0b S1, Sync-Info | S0a S0b S1 unverändert; DL 62 frei für die PHY |
| UL 14 / UL 30 / UL 32 | Schutz / ULCTRL 0 / ULCTRL 1 | Tonsymbol T1 (SR, frühe Quittung) / Tonsymbol T2 (Quittung, SR) / Sondierung (1 UE, Referenzsymbol wie `schlitz.py`) |
| UL 49–62, Teilrahmen 0 | Zufallszugriff (4 von 14 Symbolen) | PTT 49, S0a S0b S1 50–52, Anfrage 53–56, PTT-Ende 57 |

SE = 1 Symbol mit 36 Datenzellen und 4 Piloten (Lage wie `schlitz.py`) = 72 QPSK-Bit.

```
DL-Symbol an BS : ..62 | 63 |  0  |  1  |  2  |  3  | 4 ..          ..47 | 48 | 49 ..
DL              :  D3  |  - | SE0 | SE1 | SE2 | SE3 | D0(Ref) ..    D2  |  - | D3(Ref)
UL-Symbol       : ..28 | 29 | 30  | 31  | 32  | 33  | 34 ..          ..13 | 14 | 15 ..
UL              :  U1  |  - | T2  |  -  | Sond|  -  | U2 ..           U0  | T1 | U1
```
**Warum DL 0–3 und nicht D0?** Wer in UL m U2 sendet, tastet ab DL m+1/3 auf und sendet über die ganze Dauer von D0; Steuerung in D0 wäre für ihn unlesbar. DL 2 ist das einzige Symbol, das jedes UE lesen kann.

### 2.2 Lesbarkeit der Steuerelemente (Halbduplex)

| Tätigkeit des UE in UL m | keine Sendung in UL 30, 32 und kein U2 | Ton in T2 | U2 (Vorlauf DL 3) | T2 und U2 | Sondierung UL 32 |
|---|---|---|---|---|---|
| lesbar in DL m+1 | SE0–SE3 | SE2, SE3 | SE0–SE2 | SE2 | SE0 |

Die BS kennt die Klasse jedes UE beim Planen: In T2 senden nur UE, die dort ohnehin quittieren (Regel 3e), U2 und Sondierung teilt die BS selbst zu. Kandidaten: AL1 in jedem SE (4), AL2 = {SE0,SE1} oder {SE2,SE3}, AL4 über alle; zusammen höchstens 7 Blindversuche, das UE probiert nur die für es lesbaren.

### 2.3 Steuerwort (DCI)

Format Z (Zuteilung): 20 Bit + CRC-16 (Polynom 0x1021); die 16 Prüfbit werden mit der EK des Empfängers per XOR verknüpft.

| Feld | Bit | Inhalt |
|---|---|---|
| R | 1 | 0 = DL-Schlitze dieses Teilrahmens; 1 = UL-Schlitze von UL m (U0 beginnt bei DL m/34) |
| Maske | 4 | Bit k = Schlitz k zugeteilt |
| Stufe | 4 | 0–14 = die 15 nicht übertroffenen Stufen aus `stufenleiter.txt` (64QAM 1/2 entfällt, Zeile 11); 15 reserviert |
| HARQ | 3 | Prozess des ersten Schlitzes; die weiteren Schlitze zählen fortlaufend (mod 8) |
| NDI | 4 | je Schlitz; umgeschaltetes Bit = neuer Block |
| RV | 2 | Index auf die Redundanzversionen (0, 2, 3, 1) für Wiederholungen; neue Blöcke immer RV 0 |
| F | 2 | UL: Leistungsstellbefehl −1/0/+1/+3 dB (akkumuliert wie LTE); DL: Bit 0 „Kanalgüte melden", Bit 1 reserviert |

**Weitere Formate:** Format G (Gruppenstellbefehl, EK 0xFFF0+g) trägt 4 × (TPC 2 Bit + TA 3 Bit, −4…+3 in 1/8 Abtastwert) = 20 Bit; jedes UE hat darin einen festen Platz (g, i). Sonderkennungen: 0xFFFF Rundsendung, 0xFFFE Anmeldeantwort.
**Kode:** Faltungskode K=7, Rate 1/3, tail-biting wie beim LTE-PDCCH (Generatoren 133/171/165 oktal), Ratenanpassung auf 72·AL Bit, QPSK. Den Viterbi für K=7 gibt es schon (`ng/sim/conv27.py`). Schwellen [R1]:

| Bündelung | Zellen | Rate | NA | Schätzung 1 % |
|---|---|---|---|---|
| AL1 / AL2 / AL4 | 36 / 72 / 144 | 1/2 / 1/4 / 1/8 | +2,38 / −1,45 / −4,84 dB | +3,9 / +0,05 / −3,3 dB |

AL4 trägt damit etwa 0,9 dB weiter als die robusteste Datenstufe.
**Fehlalarm:** 7 × 2⁻¹⁶ = 1,07·10⁻⁴ je Teilrahmen und UE; bei 14 UE im Mittel ein Scheinsteuerwort alle 11,4 s [R5]. Eine Plausibilitätsprüfung (Klasse, NDI) senkt die Rate weiter.
**Blockgröße:** TBS aus Stufe und 468 Zellen. Bei einer Wiederholung gilt die TBS des Erstversuchs, die das UE je Prozess speichert. Block-CRC 16 Bit bei TBS ≤ 3824 (TS 38.212 §7.2.1); die größte Stufe hat 420 Byte = 3360 Bit (`stufenleiter.txt:17`).

### 2.4 Tonsymbole T1 (UL 14) und T2 (UL 30)

Je 40 Töne, ein Ton belegt einen Träger. (Stand C2: je 44 Töne, Ton t auf Trägerindex 13·t mod 44; SR-Töne 8–43, davon 22 vergebbar, in fester Vergabereihenfolge – `ng/fpga/c2_naht.md` §2.1, §10 H17.)
- **Quittungsressourcen** Q0–Q3 auf Ton 0–7, je zwei Töne: Ton 2k = „ACK", Ton 2k+1 = „ACK+SR". In T1 stehen Q0/Q1 für D0/D1 von DL m. In T2 stehen Q0–Q2 für D0–D2 von DL m und Q3 für D3 von DL m−1.
- **SR-Töne** auf Ton 8–39, einer je UE (32 Plätze, vergeben bei der Anmeldung).
- **Kein Ton** = NACK oder DTX; diese Unterscheidung wird nicht gebraucht.

**Leistung:** Das UE legt seine ganze Symbolleistung auf die Töne, die es sendet. Bei −3,5 dB je Datenzelle hat ein Ton +12,5 dB; Energieerkennung mit 10⁻³ Fehlalarm findet ihn zu 99,1 % [R2]. Bei 5 Tönen (4 Quittungen + SR) braucht 99 % Erkennung ≥ +3,4 dB je Datenzelle [R2]. Daraus folgen drei Quittungsarten, die die BS per Steuerelement festlegt:

| Quittungsart | Regel | für |
|---|---|---|
| E einzeln | je korrekt dekodiertem Block Ton 2k; SR auf dem eigenen SR-Ton | Es/N0 ≥ +3,5 dB |
| B gebündelt | genau ein Ton. Alle Blöcke korrekt → 2k* (mit SR: 2k*+1), k* = kleinster Schlitz; sonst nur SR-Ton oder nichts | darunter |
| F früh | wie B, aber in T1; die BS teilt nur D0/D1 zu. Neben dem eigenen starken UL-Datensender trägt T1 nur mit der Pegelprobe der BS (Messung C2.2: sonst 4,9·10⁻² falsche Quittungen bei 34 dB; `c2_naht.md` §10 H17) | Randgeräte, die AL4 brauchen |

Preis der Bündelung bei 10 % Erstversuch-Fehlern: 3 Blöcke je Bericht verursachen 0,81 statt 0,30 Wiederholungen [R5].

### 2.5 Sondierung, Systemblock, Zufallszugriff, MAC-PDU

- **Sondierung (UL 32):** Referenzsymbol wie `schlitz.py` Symbol 0, ein UE je Teilrahmen nach Plan (Periode und Versatz per Steuerelement). Liefert Zeitlage, Frequenz und Pegel und dient als Lebenszeichen.
- **Systemblock (DL 49–58, Teilrahmen 0):** 48 Bit + CRC-16 in 324 Zellen, Schätzung −5,0 dB (NA −6,49 dB) [R4]. Inhalt: Rahmennummer 8, Zellkennung 8, BS-Sendepegel 6, RA-Zielpegel 6, Rückzugsfaktor B 2 (1/2/4/8), Systeminfo-Stand 3, SR-Periode 1, reserviert 14. Die ausführliche Systeminfo (Rufzeichen, Tabellen) kommt als Rundsendung.
- **RA-Anfrage:** 24-bit-Anmeldekennung (zufällig je Anmeldeserie) + 2 Bit Anlass + CRC-8 = 34 Bit in 144 Zellen, Schätzung −3,55 dB [R1]. Gleicher Kode wie die Steuerworte, Kanalschätzung aus S1.
- **MAC-PDU:** Datensegment-Kopf 3 Byte (Typ 00, Folgenummer 10, Anfang 1, Ende 1, Länge 10); Steuerelement-Kopf 1 Byte (Typ 01, Art 6), danach feste Länge; Typ 11 = Füllung mit Nullen statt `rand()` (E2, 05_mac:677). Kopf und Block-CRC kosten wie heute 5 Byte je Block. Umgeordnet wird über die Folgenummer, Frist 4 Versuche × 51 ms = 204 ms.

| Steuerelement | Richtung | Nutzlast |
|---|---|---|
| Pufferstand / Kanalgüte | UL | 1 Byte (logarithmische Stufen, Tabelle offen) / 1 Byte: DL-SNR 6 Bit (0,75 dB, −8…+39,25; bis zur Luftprobe 2 am 2026-11-28: 0,5 dB, −8…+23,5 – der Rand lag unter dem Bedarf der Stufe 14) + Streuung über die Schlitze 2 Bit |
| Nachführung | DL | 3 Byte: TA 8 Bit (1/8 Abtastwert, ±16), Leistung 6 Bit (0,5 dB, ±16), Frequenz 10 Bit (1 Hz, ±512) |
| Anmeldeantwort | DL | 8 Byte: Anmeldekennung 24, EK 16, TA 9 (1/8, bis 63,9 Abtastwerte), Leistung 5, SR-Ton 6 (nicht 5: die Töne zählen bis 43), Quittungsart 2, reserviert 2 |
| Konfiguration / Feste Zuteilung / Abmeldung | DL / DL / beide | Quittungsart, Sondierungsplan, Gruppenplatz, SR-Periode / ein-aus, Periode, Versatz, Schlitz, Stufe / – |

## 3. Abläufe

**a) HARQ, DL:**
1. In DL m stehen das Steuerwort (R=0) und der Block in D_k ab DL m/4+15k.
2. Das UE dekodiert, kombiniert mit dem Puffer des Prozesses (IR) und quittiert per Ton: D0–D2 in T2 von UL m (= DL m+1/0), D3 in T2 von UL m+1, weil D3 erst bei DL 63 endet. Für D2 bleiben 15 Symbole = 4 ms.
3. Die BS liest T2 bei DL m+1/0 und plant ab DL m+1/50. Die Wiederholung kommt in DL m+2 (gleicher Prozess, NDI unverändert; im eigenen Wort RV 2, 3, 1, gezählt nach den RV, die der Empfänger nachweislich hat; bis Stufe 2 auch im gemischten Wort mit RV 0; nach einem Neuanfang des Puffers wieder RV 0 – Messung C2.1, `ng/fpga/c2_naht.md` §10 H4, H12).
4. RTT 2 Teilrahmen = 34 ms, für D3 51 ms; mit Quittungsart F (Ton bei DL m/48) folgt die Wiederholung in DL m+1 (17 ms). Nach 3 Wiederholungen wird verworfen.

**a) HARQ, UL:**
1. Steuerwort (R=1) in DL m; das UE sendet U_k von UL m.
2. Die BS hat die Schlitze dekodiert bis U0 DL m/48, U1 m+1/0, U2 m+1/18, U3 m+1/33, plant ab DL m+1/50 und setzt das Steuerwort in DL m+2.
3. Gleicher Prozess mit unverändertem NDI = Wiederholung, umgeschaltetes NDI = neuer Block (implizites ACK wie bei NR). RTT 2 Teilrahmen.
4. Kommt kein Steuerwort für den Prozess, hält das UE den Block, bis der Prozess neu vergeben wird.

**a) Prozesse, Puffer, Halbduplex:**
- **Prozesse:** UL braucht 4 × 2 = 8. Im DL braucht ein UE in allen 4 DL-Schlitzen dauerhaft 3 × 2 + 1 × 3 = 9 [R5]; 8 Prozesse (3 Bit) begrenzen nur diesen Grenzfall auf 8/9, und ein Halbduplex-UE mit TCP-Rückweg bekommt ohnehin nie alle 4 DL-Schlitze.
- **Halbduplex:** T2 berührt keinen Datenschlitz; T1 sendet nur ein UE, das in DL m weder D2 noch D3 empfängt. Wiederholungen prüft der Planer wie heute gegen Überlappung (05_mac:70-80) und zusätzlich gegen die Klassen aus 2.2.
- **Puffer der BS:** 8 Blöcke × 468 Zellen × 8 Bit × 6-Bit-LLR = 180 kbit [R1]; das passt in Blockspeicher.
- **Wirkung auf den Messfall** (12 % Blockfehler, TCP 316 → 86 kbit/s laut Aufgabe): QPSK 1/5 fällt um etwa eine Dekade je 0,5 dB (12,7 % bei −3,0 dB, 1,5 % bei −2,5, 0,05 % bei −2,0; `stufenleiter.tsv`). Schon Chase-Kombination bringt +3 dB, der Restfehler nach einer Wiederholung sollte also weit unter 1 % liegen. Gemessen in C2.1 (Festkomma, Rauschkanal, `ng/sim/ergebnis/harq_fest.txt` §4.1): die Stufe 0 erreicht 1 % nach zwei Sendungen bei −5,65 dB (RV 0, 2) bzw. −5,55 dB (RV 0, 0) gegen −2,55 dB nach einer – 3,1 dB Gewinn, Zusatzredundanz und Chase liegen dort gleichauf.

**b) Stufenwechsel ohne Aushandlung:**
1. Jede Zuteilung trägt ihre Stufe; einen Stufenzustand außerhalb des Steuerworts gibt es nicht.
2. Geht ein Steuerwort verloren, dekodiert das UE den Schlitz nicht, sendet keinen Ton, der Block wird wiederholt. Es gibt keinen gemeinsamen Zustand, der auseinanderlaufen und beide Richtungen blockieren könnte.
3. Bei einer Wiederholung bleibt die Stufe die des Erstversuchs.
Entfallen: `dl_mcs_info`, `ul_mcs_info`, `control_ack`, `mcs_change_req` (05_mac:264).

**c) Stufenwahl:**
1. Das UE misst das DL-SNR an jedem Referenzsymbol: Kanal aus den geraden, Rauschen aus den ungeraden Trägern (`schlitz.py:4-6`). Die D0-Referenz kommt in jedem Teilrahmen, auch ohne eigene Daten.
2. Gemeldet wird die Kanalgüte im nächsten UL-Block bei einer Änderung um ≥ 1 dB, bei DL-Verkehr sonst alle 16 Teilrahmen, und auf Anforderung (F-Bit).
3. Die BS wählt die höchste Stufe s mit S10(s) ≤ SNR_gemeldet + Δ. Δ steigt je ACK um 0,1 dB und fällt je NACK/DTX um 0,9 dB; Gleichgewicht 10 % Erstversuch-Fehler [R5]. Δ ist auf −10…+3 dB begrenzt und startet bei −1 dB.
4. Im UL gilt dasselbe; das SNR misst die BS selbst (Referenzsymbol jedes UL-Schlitzes, Sondierung), Δ läuft über die UL-CRC.

S10 (AWGN, 10 %) für Stufe 0…14 [R1]: −2,94 −0,68 1,44 3,26 4,35 6,35 8,94 10,25 11,59 13,75 15,39 17,02 18,36 20,25 22,21 dB. Die 1-%-Schwellen liegen 0,19–0,50 dB höher. Verluste durch die Kanalschätzung gleicht Δ aus.

**d) Zeitvorhalt, Pegel, Frequenz:**
1. **Messung:** Die BS misst an jedem UL-Empfang (Schlitzreferenz, Sondierung, RA-Präambel) die Zeitlage aus der Phasensteigung über die geraden Träger (Bruchteile eines Abtastwerts), die Frequenz aus den Symbolhälften, dazu Pegel und SNR (`schlitz.py`, `empfange`).
2. **Bei der Anmeldung:** TA absolut, 9 Bit in 1/8 Abtastwert, bis 63,9 Abtastwerte = 250 µs; mehr lässt die Schutzzeit nicht zu.
3. **Nachführung:** Filter je UE (α = 1/4). Ein Stellbefehl geht raus, wenn |Fehler| > 2/8 Abtastwert ist – im Nachführungs-Element (±16 Abtastwerte) oder in Format G (−4…+3/8). Er wirkt ab UL-Teilrahmen n+2, wenn der Block in DL n korrekt ankam; das erfährt die BS über die Quittung.
4. **Umsetzung im UE-FPGA:** Der Sendebeginn wird im 2,048-MS/s-Takt der ×8-Interpolation verschoben (05_mac:16). Das gibt Schritte von 1/8 Abtastwert = 0,488 µs [R1] ohne Zusatzaufwand.
5. **Pegel:** Bei der Anmeldung offene Schleife, P_RA = RA-Zielpegel + BS-Sendepegel − gemessener DL-Pegel. Danach geschlossen: TPC in jedem UL-Steuerwort, Format G für ruhende UE, das Nachführungs-Element für große Sprünge. Ziel ist der gleiche Empfangspegel aller UE an der BS (Sollwert wie heutige AGC −15 dB, 10_manual:167); die BS-Verstärkung bleibt fest (10_manual:169).
6. **Frequenz:** Nachführungs-Element (±512 Hz, 1-Hz-Schritte). Es ersetzt die fehlende UL-Schleife (10_manual:160).
7. **Ruhende UE:** Sondierung etwa alle 64 Teilrahmen (1,09 s). Fehlt sie 200 Teilrahmen lang, wird das UE abgemeldet (wie heute, 10_manual:273).

**e) UL-Zugriff:**
1. Ein UE, das in DL m weder D2 noch D3 empfängt, setzt seinen SR-Ton in T1 (DL m/48). Das Paket muss bis DL m/46 vorliegen.
2. Die BS plant ab DL m/50, setzt das Steuerwort in DL m+1 und teilt U0 von UL m+1 zu (DL m+1/34–47).
3. Ein UE mit DL-Verkehr sendet SR in T2 nur zusammen mit seiner Quittung (Ton 2k+1 oder SR-Ton); die Zuteilung kommt dann in DL m+2.
4. Ein UE mit UL-Zuteilung meldet den Pufferstand im Block (wie heute „fast uplink request").
5. Feste Zuteilung ohne Anfrage per Element (Periode P, Schlitz U0); die BS schaltet sie ab, wenn sie ungenutzt bleibt. Wahlweise Vorrang im PL: Ein SR in T2 lässt das PL ein vorbereitetes Steuerwort in SE2/SE3 von DL m+1 einsetzen.
6. Falsche SR (10⁻³): bei 14 UE 1,65 je Sekunde, also etwa 0,7 % von 235 UL-Schlitzen/s verschenkt [R5]. Gemessen in C2.2 mit der Schwelle c = 8,0: 4,8·10⁻⁴ je leerem Ton, damit rund die Hälfte (Schätzung: 1,65 · 0,476 = 0,79 je Sekunde).

**f) Anmeldung und Sicherung:**
1. Das UE synchronisiert (S0/S1) und liest den Systemblock aus dem Puffer der letzten 10 Symbole oder im nächsten Rahmen. Zufallszugriff in UL-Teilrahmen 0 mit Sendepegel aus der offenen Schleife.
2. Die BS antwortet binnen 2 Rahmen: Steuerwort mit EK 0xFFFE (AL4) plus Block mit Anmeldeantworten (mehrere je Block möglich).
3. Ohne Antwort mit eigener Anmeldekennung weicht das UE zurück: zufällig 0…W−1 RA-Gelegenheiten, W = B·2^min(v,4), v = Versuch. Gleiche 24-bit-Kennung bei zwei UE: Wahrscheinlichkeit 2⁻²⁴.
4. Die EK hat 16 Bit (0x0001–0xFFEF). Die Grenze setzen jetzt die 32 SR-Töne; mit SR-Periode 2 sind es 64 UE. (Stand C2: 22 vergebbare SR-Töne, mit SR-Periode 2 also 44 UE; `einbau_plan_c.md` §7 Nr. 11.)
5. Alle Steuernachrichten sind MAC-Steuerelemente in HARQ-Blöcken. Ein Element bleibt in der Warteschlange, bis sein Block quittiert ist (behebt E6, 05_mac:681). Steuerworte tragen CRC-16 statt CRC-8.

## 4. Rechnungen

### 4.1 UL-Verzögerung: Paketankunft bis zum letzten Symbol des UL-Schlitzes an der BS [R3]

**Modell:** Ankunft gleichverteilt (Raster ½ Symbol über 8 Rahmen); ein Schlitz je Paket; 4 UL-Schlitze je Teilrahmen, in Teilrahmen 0 nur 3; Dekodierzeit nicht enthalten. Heute nach Code: ULCTRL von UE u in Teilrahmen ⌊u/2⌋+1 (05_mac:201), Frist DL-Symbol 2, Zuteilung zwei Teilrahmen später. „Stoß" = alle N UE bekommen gleichzeitig ein Paket.
**Prüfung:** Das Modell ergibt für heute 114,2 ms Mittel und 39,3 ms Streuung; die Thesis nennt 113,9 / 39,3 ms (10_manual:421).

Angaben in ms, Mittel/Maximum:

| Verfahren | Einzel N=1 | Einzel N=4 | Einzel N=14 | Stoß N=4 | Stoß N=14 |
|---|---|---|---|---|---|
| heute (ULCTRL 1× je Rahmen) | 114,2/182,2 | 114,2/182,2 | 114,2/182,2 | 116,2/186,1 | 116,2/186,1 |
| SR in T2 (UL 30) | 38,8/47,2 | 38,8/47,2 | 38,8/47,2 | 45,4/64,2 | 67,3/107,2 |
| SR in T1 (UL 14) | 26,0/34,5 | 26,0/34,5 | 26,0/34,5 | 32,7/51,5 | 54,6/94,5 |
| SR in T2 + Vorrang im PL | 21,8/30,2 | 21,8/30,2 | 21,8/30,2 | 37,8/56,2 | 62,0/102,2 |
| fest, Periode P = N (1 Schlitz/Teilrahmen reserviert) | 19,4/27,8 | 44,9/78,8 | 129,9/248,8 | 44,9/78,8 | 129,9/248,8 |
| SR in T1 + fest P = N | 19,4/27,8 | 24,4/34,5 | 25,6/34,5 | 28,7/47,5 | 50,0/94,5 |

Die Wartezeit auf den eigenen Steuerschlitz (0–136 ms) fällt weg; übrig bleibt das 17-ms-Planungsraster. Die Streuung des Einzelpakets sinkt von 39,3 auf 4,9 ms [R3].
Fest zugesagte Schlitze lohnen nur für wenige UE oder einzelne Sprachverbindungen; bei 14 UE sind sie schlechter als SR und binden 25 % der UL-Schlitze. Jede HARQ-Wiederholung kostet 34 ms. Die DL-Verzögerung (Thesis 12,4 ms) ändert sich kaum, weil die Zuteilung im selben Teilrahmen steht.

### 4.2 Steueraufwand je Rahmen und Richtung (20 480 Zellen) [R4]

| | Daten | Steuerung | Ref./Piloten | leer | Steuerung/(Daten+Steuerung) |
|---|---|---|---|---|---|
| heute DL / neu DL | 15 624 / 14 508 | 544 / 1 476 | 1 872 / 2 416 | 2 320 / 1 960 | 3,36 % / 9,23 % |
| heute UL / neu UL | 15 624 / 14 508 | 544 / 944 | 1 872 / 2 248 | 2 320 / 2 660 | 3,36 % / 6,11 % |

**Herkunft:** Sync bzw. RA-Präambel belegen je Seite 120 Zellen. Neue Steuerung im DL: 8 × 4 SE × 36 + Systemblock 324; im UL: 16 Tonsymbole × 40 + 8 Sondierungen × 20 + RA-Anfrage 144.
**Lesart:** Die Datenzellen sinken nur durch den neuen Schlitz (468 statt 504 = 0,929, `schlitz.py`), nicht durch die Steuerung; alle neuen Steuerzellen liegen in Symbolen, die heute leer sind oder schon der Steuerung dienen. Die Steuerkapazität im DL steigt von 40 Bit je Teilrahmen bei etwa +1,9 dB auf bis zu 4 × 20 Bit (AL1, +3,9 dB) oder 1 × 20 Bit bei −3,3 dB.
**Rechenlast und Fristen:** Das UE dekodiert höchstens 4 × 3360 Bit / 17 ms = 0,79 Mbit/s [R1]. BS: Planung ab DL 50, Übergabe ans PL bis DL 63 = 3,45 ms (heute 4,25 ms, 05_mac:199). UE: Steuerwort fertig ab DL 5, PTT für U0 bei DL 33 = 7,44 ms (heute 6,1 ms, 05_mac:203) [R5].

## 5. Prozessor (PS) und FPGA (PL)

| PL (taktgenau, Frist unter einem Schlitz) | PS (Software, Fristen im ms-Bereich) |
|---|---|
| Steuerworte kodieren (BS); Blindsuche über 7 Kandidaten mit CRC gegen die eigene EK (UE); Auswertung für Empfang und Sendung im laufenden Teilrahmen | Planer der BS: Stufenwahl mit äußerer Schleife, Klassen aus 2.2, feste Zuteilungen, Rundsendung |
| HARQ-Puffer, Ratenanpassung mit RV, Kombination; CRC → Quittungston binnen 4 ms (UE) | HARQ-Prozessverwaltung: Prozessnummer, NDI, RV, Abbruch, Prozess → Pufferplatz/TBS |
| Tonsymbole erzeugen (UE) und erkennen (BS) → Bitfeld Quittung/SR je Tonsymbol ans PS | Regelschleifen TA/Leistung/Frequenz (Filter, Befehle); grobe Leistung über die AD9361-Dämpfung (SPI, langsam) |
| Sondierung, RA-Burst, Systemblock und Sync erzeugen bzw. auswerten | MAC-PDU bauen und zerlegen, Segmentierung, Umordnung, Steuerelemente, Pufferstand, Kanalgüte |
| Messwerte je Empfang (Zeitlage in 1/8, Frequenz, Pegel, SNR) im Empfangsdeskriptor | Anmeldung, EK-Vergabe, Zurückweichen (UE), Inhalt der Systeminfo, Sitzungsende |
| Stellwerte zum vereinbarten Teilrahmen anwenden: TA-Phase, digitale Sendeverstärkung, NCO, PTT | Konfiguration: Quittungsart, Sondierungsplan, Gruppenplätze, SR-Töne |

Die Naht folgt 05_mac §7.4. Dazu kommen eine Steuerwort-Tabelle je Parität (statt der 10 Nibbles), Quittungs- und SR-Bitfelder je Tonsymbol, Messwertfelder, Stellregister mit Wirkungs-Teilrahmen und eine HARQ-Prozesstabelle.

## 6. Offene Entscheidungen (mit Empfehlung)

1. **Kode der Steuerworte:** Faltungskode K=7 1/3 tail-biting mit vorhandenem Viterbi, oder Polar mit Listendekoder (hier nicht gemessen). Empfehlung: Faltungskode. Die Schwellen aus 2.3 simulieren (AWGN und mit der Kanalschätzung aus `schlitz.py`); Polar erst, wenn AL4 die −3,3 dB um mehr als 1 dB verfehlt.
2. **Randgeräte mit AL4** sind nur in der Klasse „keine Sendung" erreichbar: Quittungsart F (nur D0/D1, Quittung in T1) oder DL nur jeden zweiten Teilrahmen. Empfehlung: F (RTT dann 17 ms).
3. **Schwelle +3,5 dB** zwischen gebündelter und einzelner Quittung stammt aus [R2]. Messung C2.2: fünf Töne erreichen 1 % im Rauschkanal bei +3,43 dB, auf der Strecke vom 2026-11-28 (Pegel ±8 dB) erst bei +9,05 dB im Mittel; die Schwelle ist dafür noch nicht nachgezogen. Empfehlung: am Gerät mit realer Tonleistung bestätigen (Spitzenwert der PA bei einem einzelnen Ton).
4. **Vorrang im PL** senkt das Mittel beim Einzelpaket von 26,0 auf 21,8 ms. Empfehlung: zurückstellen, bis T1 im Betrieb ist.
5. **Ziel-Blockfehlerrate** 10 % (Durchsatz) oder 1 % (Verzögerung, jede Wiederholung kostet 34 ms). Empfehlung: 10 %, für Sprach-UE 1 % (Schritte 0,01/0,99 dB).
6. **HARQ-Prozesse** 8 (3 Bit) oder 16. Empfehlung: 8; 16 nur, wenn ein UE dauerhaft alle 4 DL-Schlitze bekommen soll.
7. **ARQ oberhalb von HARQ:** Empfehlung keins; Restfehler zählen, TCP regelt den Rest.
8. **Gleichzeitige Töne mehrerer UE** setzen voraus: Zeitlage innerhalb der CP (4 Abtastwerte), Frequenzfehler um 1 % Trägerabstand, Pegel ±3 dB; das Einschwingen der PA von U1-Sendern in UL 14 darf nicht stören. Die Thesis hat OFDMA wegen solcher Toleranzen verworfen (10_manual:257). Empfehlung: Messung mit zwei UE vor der Festlegung. Rückfall: SR-Töne nur auf jedem zweiten Träger. Stand C2.2 (nur im Modell gemessen): feste Vergabereihenfolge der SR-Töne (`c2_naht.md` §10 H17) – bis 10 SR-Nutzer liegt kein SR-Ton neben einem anderen; die Ablage muss bei höchstens ±100 Hz bleiben, der Zeitversatz in −2 … +1 Abtastwerten.
9. **Zuordnung Ton → Träger** festlegen; die Q-Töne über das Band verteilen. (Festgelegt: `c2_naht.md` §2.1.)
10. **Sync-Lage** (D3 fehlt in Teilrahmen 0, DL 62 frei) ist Sache der PHY. Der Systemblock passt in jedem Fall in die heute leeren Symbole.
