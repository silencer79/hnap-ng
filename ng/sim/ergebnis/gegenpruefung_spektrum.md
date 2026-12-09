# Gegenprüfung „Spektrumsformung“ (spektrum_form.py)

Geprüft: `ng/sim/spektrum_form.py`, `ergebnis/spektrum_form.txt`, `ergebnis/spektrum_form.tsv`.
Eigene Rechnung: `ng/sim/gp_spektrum_check.py` (Teile A–D) und `ng/sim/gp_spektrum_extra.py`.
Protokolle: `gp_spektrum_A.log`, `gp_spektrum_B.log`, `gp_spektrum_CD.log`, `gp_spektrum_extra.log` (alle in `ng/sim/`).

## Vorgehen

Ich habe den Code gelesen und alles unabhängig vom Original nachgerechnet:

- **Spektrum analytisch, ohne Zufall (B):** Bei unabhängigen Symbolen ist die Leistungsdichte genau
  Σₖ |Qₖ(f)|² · |G(f)|² · |H_TX(f)|² · |F(f)|². Dabei ist Qₖ die DTFT des (gefensterten) Trägerimpulses der Länge 68 + W.
  Daraus folgt der Erwartungswert der Welch-Schätzung (Faltung mit |Hann-Spektrum|²) mit derselben Glättung über ±1 Bin.
  Zusätzlich die exakte Dichte ohne jede Glättung.
- **EVM (C):** eigener Sender mit einer Schleife je Symbol und Überlappung, eigener Empfänger, Startwert 4242, 3000 Symbole.
- **PAPR (D):** eigene Symbolerzeugung. Die Formung läuft im Zeitbereich (zyklische Faltung), Startwert 999, 6000 Symbole.
- **Zusatz:** längere Tiefpässe bei 256 kS/s (G49, G65) für N = 23 und 24. Das Original hat sie nicht untersucht.

## Ergebnis je Kernzahl

| Aussage des Autors | Eigene Rechnung | Urteil |
|---|---|---|
| Ist: −18,4 dB bei 100 kHz, −24,5 dB bei 120 kHz, −45,6 dB bei 150 kHz, Reserve 8,4 dB | −18,45 / −24,59 / −45,54 dB, Reserve 8,45 dB (B, Welch-Erwartung) | bestätigt |
| Fensterung W1/W4: 100 kHz −20,1 / −22,0 dB; 120 kHz −29,0 / −33,9 dB | −20,21 / −21,91 dB; −28,95 / −33,83 dB (B) | bestätigt |
| EVM-Fehlerboden ohne Fenster −48 dB (r = 0), Ursache Sende- und Empfangs-FIR | −48,00 / −47,53 / −47,39 dB (C). fir129: −0,96 dB bei 110 kHz, −3,00 dB bei 120 kHz (A) | bestätigt |
| EVM bei r = 2: W1 −51,3, W2 −51,3, W3 −39,7, W4 −27,0 dB | W1 −51,62 dB (C). Die TSV des Autors nennt selbst −51,589. W3 −39,69 dB (C) | W3 bestätigt. Die Zahl für W1 ist falsch zitiert (richtig ist −51,6). Das ist unerheblich. |
| W = 3 und 4 verderben das um 2 Abtastwerte vorgezogene FFT-Fenster | W3: r = 2 −39,7 dB gegenüber r = 0/1 −54,3 dB (C) | bestätigt |
| G33: −56,9 dB bei 100 kHz, EVM −33,9 dB; F257: −57,8 dB | G33 −56,82 dB, EVM max −33,99 dB; F257 −57,81 dB (B, C) | bestätigt |
| G33 braucht „1/16 der Multiplikationen“ von F257 | 33 · 256 k = 8,4 M/s gegenüber 257 · 2048 k = 526,3 M/s, also Faktor 62,3 (A). Die Zahlen des Autors (8,4 und 526,3 M) ergeben dasselbe. | **widerlegt** (der Aufwand ist sogar kleiner, rund 1/62) |
| Tiefpass: „fester Fehler, unabhängig von der Fensterlage“ | G33 allein: r = 0/1/2 −33,99 / −35,20 / −36,73 dB, also 2,7 dB Spanne (C). Erst mit W1 ist die EVM flach. | teilweise widerlegt: Es gibt keine Klippe wie bei W3/W4, aber eine Abhängigkeit bis 2,7 dB |
| N = 22, W1+G33: −25,8 dB, Reserve 15,7 dB, EVM −36,8 dB, Rand-EVM −31,6 dB, Randträger −0,08 dB | −25,82 dB, 15,71 dB (B); EVM −36,86 dB, Rand −31,62 dB, Randträger −0,08 dB (C) | bestätigt |
| SNR-Verlust 0,13 dB bei 256QAM 3/4 | 10·lg(1 + 10^((21,59 − 36,8)/10)) = 0,129 dB | Rechnung bestätigt; das Modell (EVM wirkt wie Rauschen) ist eine Näherung |
| N = 23: bestenfalls 8,4 dB, „Grenzfall“ | W1+G33 8,46 dB (B), EVM −36,86 dB (C). **Aber W1+G49 (49 Abgriffe bei 256 kS/s): Reserve 12,77 dB, EVM max −35,34 dB, Randträger −0,16 dB** (extra.log) | **widerlegt**: Nach den eigenen Regeln des Autors (EVM ≤ −35 dB, Rand ≥ −1 dB, W ≤ 2, Reserve ≥ 8,4 + 1 dB) ist N = 23 vertretbar. Der Befund kommt daher, dass nur G17/G33 untersucht wurden. |
| N = 24: höchstens 2,4 dB, nicht vertretbar | W2+G33 2,41 dB (B). G49 3,25 dB / EVM −35,30 dB; G65 4,40 dB / EVM −34,42 dB (extra.log) | bestätigt (auch mit längeren Filtern) |
| Datenzellen +11,1 % (468 → 520; 504 → 560) | (44 − 4)/(40 − 4) = 1,111; 504 · 40/36 = 560. Belegung −20…+19 mit Bandmitte bestätigt in HNAP4PlutoSDR/src/phy/phy_config.c:107-115 | bestätigt (Rechnung; gilt nur, wenn es bei 4 Piloten je Symbol bleibt) |
| PAPR 0,1 %: OFDM QPSK 8,3 dB, 64QAM 8,3 dB | 8,24 / 8,33 dB (D). Gauß-Theorie: 10·lg(ln 1000) = 8,39 dB | bestätigt (die Faustregel „um 10 dB“ gilt eher für 10⁻⁴; 8,3 dB passen zur Theorie) |
| DFT-gespreizt QPSK 5,8 dB, π/2-BPSK 4,5 dB, mit Formung 2,2 dB | 5,83 / 4,55 / 2,17 dB (D) | bestätigt |
| Freie Bandmitte: QPSK 6,2 dB, π/2-BPSK mit Formung 6,1 dB | 6,21 / 6,14 dB (D) | bestätigt |
| Gewinn an mittlerer Leistung +2,5 dB / +6,1 dB | Differenzen 8,33 − 5,83 = 2,5 und 8,33 − 2,17 = 6,2 dB | bestätigt (reine Rechnung; vergleicht π/2-BPSK mit 64QAM, also Verfahren mit sehr verschiedener Bitrate) |
| fir129: −0,18 dB bei 100 kHz, −6,02 dB bei 128 kHz, −42,1 dB bei 160 kHz | −0,18 / −6,02 / −42,06 dB (A). Dazu passend fpga/docs/05_mac_plattform_runtime.md:436 („−0,2 dB bei 100 kHz, −6,0 dB bei 128 kHz“) | bestätigt |
| AD936x-FIR bis 450 kHz auf ±1 dB flach | TX-Satz, 128 Abgriffe bei 8,192 MS/s: 0,00 … +0,93 dB (A) | bestätigt |
| Abgleich Gerät: 96 kHz 1,2 bis 2,1 dB unter −17 dBc | Rechnung −17 − (−19,07) = 2,07 und −17 − (−18,18) = 1,18 dB, richtig. Für −17/−30 dBc gibt es keine Quelldatei. | unklar (Bezugswert nicht belegt) |
| Thesis: −16 dB bei 100 kHz, gemessen ohne Endstufe | thesis_p.txt:2359-2361: „At 100 kHz … down by 16 dB … At 240 kHz … down by 58 dB“ | Zitat bestätigt. Die Bezugsbandbreite der Messung ist unbekannt, die Abweichung von 2,4 dB lässt sich daher nicht deuten. |
| Maske −10 / −43 / −50 dB ab 100 / 240 / 450 kHz | thesis_p.txt:827-829 | Zitat bestätigt |

## Weitere Befunde

1. **Auflösung des Spektrums.** Alle Reserven gelten für die Welch-Schätzung mit 750 Hz Rauschbandbreite und Glättung über ±500 Hz.
   Die exakte Dichte (B, „exakt“) liegt um 0,4 bis 0,8 dB näher an der Maske. Beispiele: Ist 8,04 statt 8,45 dB,
   N = 22 W1+G33 15,09 statt 15,71 dB, N = 23 W1+G33 7,78 statt 8,46 dB.
   Für den Vergleich zwischen den Fällen ist das gleichgültig. Bei einer Messung mit grober Auflösung (z. B. 4 kHz) wären die Werte eher günstiger.
2. **Theorie der Nebenzipfel.** Von 100 auf 120 kHz (Abstand zur Bandkante 20 → 40 kHz) fällt die Dichte um 6,1 dB.
   Davon stammen 3,0 dB von fir129 (A). Das reine OFDM fällt also um etwa 3 dB je Verdopplung des Abstands.
   Das ist für einen Block vieler Träger nahe der Kante zu erwarten (Summe der sinc²-Ausläufer ~ 1/Δf), es ist kein Fehler.
3. **Empfehlung fest im Code.** `bericht()` legt die Empfehlung auf `W1G33` fest (spektrum_form.py:500).
   Die Auswahl in Teil 4 deckt nur G17/G33 bzw. F65/F129/F257 ab (spektrum_form.py:327-328).
   Deshalb fehlt die günstige Zwischenstufe G49 (12,5 M Multiplikationen/s), mit der N = 23 die Grenzen einhält.
   Die EVM von −35,3 dB liegt aber nur 0,3 dB unter der selbst gesetzten Grenze. N = 23 ist damit kein klarer Fall,
   aber auch kein „bestenfalls gleichauf mit heute“.

## Fehler im Code / Bericht

- `spektrum_form.py:530`: Der Text „mit 1/16 der Multiplikationen“ ist fest eingetragen und falsch. Die eigenen Zahlen in Zeile 685
  (8,4 gegenüber 526,3 M/s) ergeben 1/62.
- `spektrum_form.py:327-328`: Die Filterliste für Teil 4 hat bei 256 kS/s nur 17 und 33 Abgriffe. Die Aussage „N = 23 bestenfalls 8,4 dB“
  ist eine Folge dieser Auswahl. Mit G49 ergibt die eigene Rechnung 12,8 dB bei EVM −35,3 dB.
- Kernzahlen-Text des Autors: „EVM bei r = 2: −51,3 / −51,3 …“. Für W1 steht in der TSV −51,589 (Zeile ist_W1); die Zahl ist falsch abgeschrieben.

## Urteil

Die Messkette ist richtig gebaut. Die Spektrums-, EVM- und PAPR-Zahlen ließen sich mit einer unabhängigen, analytischen
bzw. eigenen Monte-Carlo-Rechnung auf 0,1 dB nachrechnen.

Die Empfehlung N = 22 mit W1+G33 trägt. Die Abgrenzung „N = 23 nur Grenzfall“ trägt nicht. Sie folgt aus der kleinen
Filterauswahl: Mit 49 Abgriffen bei 256 kS/s erfüllt N = 23 alle Regeln des Autors, wenn auch knapp bei der EVM.
Die Angabe „1/16 der Multiplikationen“ ist falsch, richtig ist rund 1/62.
