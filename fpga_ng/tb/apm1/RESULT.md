# AP-M1 – Festkomma-Golden-Model Sendekette und Grundbausteine: Ergebnis

Erzeugt von `tb/apm1/run.py` (Aufruf `make -C tb/apm1 all`), Laufzeit 43 s. Alle Zahlen sind in diesem Lauf gemessen.
Vektoren: `ref/vectors/` (`sha256sum -c SHA256SUMS` vor dem Lauf, 238 Dateien ok).

**Gesamtergebnis: alle harten Abnahmekriterien erfüllt** (13 von 13 Kriterien erfüllt, Exit-Code 0).

Wichtig für alle Folgepakete: Das Kriterium K4 (I12) ist mit den Startformaten aus ARCH §6.1
(TX-Zelle s18.6, IFFT s25.6, Drehfaktoren s18.16) **nicht** erreichbar (gemessen 0.259 % statt höchstens 0,1 %).
Das Model legt deshalb für die Sendekette das Format **s20.8 / IFFT s27.8 / Drehfaktoren s20.18** fest (`tx.FMT_M1`);
das ARCH-Format bleibt als `tx.FMT_ARCH` wählbar. Begründung, Messreihe und Folgen: `docs/abweichungen/apm1.md`.

## Abnahmekriterien (PLAN §3, AP-M1)

| Nr. | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | s0-s5 bitgenau (10 Sätze) | erfüllt | 1421813 Werte verglichen, 0 Abweichungen; Kopfzeilen (type, pn_reset) 0/3008 Abweichungen; Tabellen 0 Abweichungen |
| K2 | s6 exakt nach Rückrechnung der ROM-Skala (Symbolindex, Pilotvorzeichen, Belegung je Bin) | erfüllt | 192459 Bins, 0 Abweichungen; zusätzlich round(s6*Skala) = Zellenwert: 190539 Bins, 0 Abweichungen |
| K3 | s7: \|dI16\| <= 1 gegen s7_time_i16.txt in allen 10 Sätzen | erfüllt | max \|dI16\| = 1 über 405824 Werte; abweichend 3252 (0.801 %); Sättigungen 0, FFT-Überläufe 0 |
| K4 | s7: I12 (I16 >> 4) in höchstens 0,1 % der Werte verschieden (je Satz) | erfüllt | größter Anteil je Satz 0.0467 % (Grenze 0,1 %); gesamt 173 von 405824 = 0.0426 % |
| K5 | Maske (UE-Altdaten, type=unwritten) aus den Vektoren abgeleitet und gezählt | erfüllt | 53 Altdaten-Zellen in 22 Symbolen (alle gleich dem zuletzt im selben Puffer gesendeten Wert: 0 ungeklärt), 2 unwritten-Symbole; maskierte s7-Werte 3264 |
| K6 | Gegenprobe: verfälschter Wert je Stufe wird erkannt (Testbench prüft nicht gegen sich selbst) | erfüllt | s0 erkannt, s1 erkannt, s1 bits erkannt, s2 erkannt, s2 bits erkannt, s3 erkannt, s3 bits erkannt, s4 erkannt, s5 erkannt, s6 erkannt, s7 erkannt, crc16 erkannt |
| K7 | Model schreibt die Erwartungsdateien (Ebene B) im Vektorformat | erfüllt | 171 Dateien unter tb/apm1/build/expect/ (10 Sätze + ue_no_clear + Tabellen + Grundbausteine); tools/vec2hex.py liest 4 Stichproben: 0 Fehler |
| K8 | CORDIC Phase <= 1e-4 rad gegen math.atan2, >= 100 000 Fälle inkl. Achsen und Vollausschlag | erfüllt | 199997 Fälle (4267 auf Achsen, 45 mit Vollausschlag), max. Phasenfehler 2.044e-05 rad bei (x, y) = (2072709, 1615732); (0, 0) -> zero-Flag |
| K9 | CORDIC Betrag <= 1e-4 relativ gegen math.hypot (dieselben Fälle) | erfüllt | Mantisse/Exponent: max. 1.946e-06 über alle 199997 Fälle (Betrag 1 ... 2^23,5); ganzzahliger Ausgang mag: max. 3.207e-05 über 138880 Fälle mit Betrag >= 2^14 (darunter begrenzt die Ganzzahlauflösung: max. 0.53 LSB) |
| K10 | Dividierer exakt gegen Ganzzahldivision; Division durch 0 = Sättigung + Flag | erfüllt | 320000 Fälle (frac 0, 8, 16, 24), 0 Abweichungen; 11071 Divisionen durch 0 -> q = 2^24-1, dbz = 1; 55604 Überläufe -> Sättigung + ovf; serielle Fassung gegen direkte: 0 Abweichungen |
| K11 | NCO-Index gleich ((theta + 2^21) >> 22) & 0x3ff über einen vollen Umlauf und negative Frequenzworte | erfüllt | 117829 Phasen (10 Umläufe mit Frequenzworten beider Vorzeichen, alle 1024 Umschaltpunkte +-2, Zufall): gegen die C-Fassung der liquid-Zeile 0, gegen die Formel 0, gegen round(theta/2^22) mod 1024 0 Abweichungen; alle 1024 Indizes getroffen; Phasenfortschaltung gegen geschlossene Form 0 Abweichungen |
| K12 | Ringpuffer: Fenster mit beliebigem Endindex inkl. Überlauf der 8-bit-Adresse | erfüllt | 12529 Fenster über 10000 Abtastwerte (r0_rxin_i12 + Zufall, 32-bit-Index läuft um), alle 256 Endadressen, 3679 Fenster über den Adressüberlauf: Inhalt 0, Energie 0, Gültigkeit 0, nachträgliches Mischen 0 Abweichungen; Energie bei Vollausschlag = 2^37 (u38) |
| K13 | Nebenprüfungen ohne Befund (FFT gegen DFT <= 2^-14, kein Überlauf; NCO-Tabelle/Mischer) | erfüllt | FFT ok, NCO ok |

K1–K5, K7 und K8–K12 sind die Kriterien des Plans; K6 (Gegenprobe) und K13 (Nebenprüfungen) sind Zusätze dieser Testbench.

## Sendekette je Vektorsatz (Format FMT_M1, Vorgabe: Altdaten-Zellen werden als Null gesendet)

| Satz | Kanäle | Symbole | s0–s5 Abw. | s6 Abw. | s7-Werte | max \|ΔI16\| | I16 verschieden | Anteil | I12 verschieden | Anteil |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dl_mix | 80 | 1024 | 0 | 0 | 139264 | 1 | 1211 | 0.870 % | 65 | 0.0467 % |
| dl_mcs0 | 10 | 128 | 0 | 0 | 17408 | 1 | 126 | 0.724 % | 7 | 0.0402 % |
| dl_mcs1 | 10 | 128 | 0 | 0 | 17408 | 1 | 142 | 0.816 % | 7 | 0.0402 % |
| dl_mcs2 | 10 | 128 | 0 | 0 | 17408 | 1 | 183 | 1.051 % | 7 | 0.0402 % |
| dl_mcs3 | 10 | 128 | 0 | 0 | 17408 | 1 | 169 | 0.971 % | 6 | 0.0345 % |
| dl_mcs4 | 10 | 128 | 0 | 0 | 17408 | 1 | 137 | 0.787 % | 8 | 0.0460 % |
| dl_mcs5 | 10 | 128 | 0 | 0 | 17408 | 1 | 115 | 0.661 % | 8 | 0.0460 % |
| dl_mcs6 | 10 | 128 | 0 | 0 | 17408 | 1 | 135 | 0.776 % | 8 | 0.0460 % |
| ul_mix | 64 | 1024 | 0 | 0 | 136272 | 1 | 1032 | 0.757 % | 57 | 0.0418 % |
| ul_rach | 1 | 64 | 0 | 0 | 8432 | 1 | 2 | 0.024 % | 0 | 0.0000 % |

Verglichene Werte je Stufe (Summe über 10 Sätze):

| Stufe | Werte | Abweichungen |
|---|---:|---:|
| s0 Bytes vor dem Scrambler (aus dl_assign.txt bzw. Verstärkungen gerechnet) | 207 | 0 |
| s1 Bytes (Steuerkanäle gerechnet; Datenslots/ULCTRL sind Eingang und zählen hier mit) | 28858 | 0 |
| s1 Bits | 230864 | 0 |
| s2 Bytes | 49223 | 0 |
| s2 Bits | 393784 | 0 |
| s3 Bytes | 48691 | 0 |
| s3 Bits | 389528 | 0 |
| s4 Symbolindizes | 88146 | 0 |
| s5 Bins (Belegung + Konstellationspunkt) | 192512 | 0 |
| s6 Bins (Rückrechnung) | 192459 | 0 |
| s6 Bins (round(s6·Skala) = Zellenwert) | 190539 | 0 |
| Kopfzeilen s5–s7 (sf, sym, type, pn_reset) | 3008 | 0 |
| CRC16/CRC8/TBS der Eingangskanäle | 215 | 0 |

## Maske (aus den Vektoren abgeleitet)

Regel: Eine Zelle gilt als UE-Altdatum (D09 §10 Nr. 13), wenn das Model sie nicht belegt, `s5_map_freq.txt` dort aber
einen Wert ≠ 0 hat **und** dieser Wert gleich dem ist, der zuletzt im selben Puffer (`sf mod 2`) an dieser Stelle stand.
Symbole mit mindestens einer solchen Zelle und Symbole mit `type=unwritten` werden im s7-Vergleich ausgelassen.

| Satz | Altdaten-Zellen | davon ungeklärt | maskierte Symbole | unwritten-Symbole | maskierte s7-Werte |
|---|---:|---:|---:|---:|---:|
| dl_mix | 0 | 0 | 0 | 0 | 0 |
| dl_mcs0 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs1 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs2 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs3 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs4 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs5 | 0 | 0 | 0 | 0 | 0 |
| dl_mcs6 | 0 | 0 | 0 | 0 | 0 |
| ul_mix | 53 | 0 | 22 | 0 | 2992 |
| ul_rach | 0 | 0 | 0 | 2 | 272 |

Gegenprobe ohne Maske: mit `ue_no_clear=True` (COMPAT, Referenzverhalten) stimmt `ul_mix` in **allen** Stufen und allen Symbolen: 0 Abweichungen in s0–s6, s7 139264 Werte, max |ΔI16| = 1, I16 verschieden 1060, I12 verschieden 58 (0.0416 %).

## ARCH-Startformat zum Vergleich (`tx.FMT_ARCH`: s18.6 / s25.6 / s18.16) – nur Messung

| Satz | s7-Werte | max \|ΔI16\| | I16 verschieden | Anteil | I12 verschieden | Anteil | s0–s5 Abw. | s6 Abw. |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dl_mix | 139264 | 1 | 4743 | 3.406 % | 340 | 0.2441 % | 0 | 0 |
| dl_mcs0 | 17408 | 1 | 494 | 2.838 % | 30 | 0.1723 % | 0 | 0 |
| dl_mcs1 | 17408 | 1 | 504 | 2.895 % | 45 | 0.2585 % | 0 | 0 |
| dl_mcs2 | 17408 | 1 | 639 | 3.671 % | 34 | 0.1953 % | 0 | 0 |
| dl_mcs3 | 17408 | 1 | 605 | 3.475 % | 29 | 0.1666 % | 0 | 0 |
| dl_mcs4 | 17408 | 1 | 534 | 3.068 % | 32 | 0.1838 % | 0 | 0 |
| dl_mcs5 | 17408 | 1 | 525 | 3.016 % | 42 | 0.2413 % | 0 | 0 |
| dl_mcs6 | 17408 | 1 | 500 | 2.872 % | 34 | 0.1953 % | 0 | 0 |
| ul_mix | 136272 | 1 | 4204 | 3.085 % | 273 | 0.2003 % | 0 | 0 |
| ul_rach | 8432 | 1 | 12 | 0.142 % | 3 | 0.0356 % | 0 | 0 |

Das ARCH-Format hält |ΔI16| ≤ 1, überschreitet aber die I12-Grenze von 0,1 %. Ursache: Rundung der Zellen auf 1/64 LSB
und vor allem der Drehfaktoren auf 2^-16 (relativer Fehler bis 1,1e-5 je Multiplikation, bei Zeitwerten von einigen
tausend LSB also einige 0,01 LSB); jeder Fehler e verschiebt mit Wahrscheinlichkeit ≈ |e| einen Wert über eine
Ganzzahlgrenze. Messreihe über Zellen- und Drehfaktorbreite in `docs/abweichungen/apm1.md`.

## Weitere Messwerte (nicht abnahmerelevant)

- Interleaver-Tabellen MCS 0..6 gegen tables/intlv_perm_mcs*.txt: 16104 Einträge, 0 Abweichungen
- MCS-Tabelle, pilot_symbols_tx (DL/UL), subcarrier_alloc gegen cfg.txt: 0 Abweichungen
- Pilot-PN (m = 8) gegen tables/pilot_pn.txt: 510 Bits, 0 Abweichungen
- S0/S1-Vorzeichen gegen tables/S0_freq.txt, S1_freq.txt: 128 Bins, 0 Abweichungen
- Scrambler-Maske, CRC8 = 0x23, CRC16 = 0xB4D3, Goldens 22 02 8a d6 c9 57 / 80 80 6c -> 34 ea e7 / 07 00 e6: 0 Abweichungen
- Konstellations-ROM (s20.8 und s18.6) gegen tables/const_*.txt (round(Punkt*g*Skala)): 680 Einträge, 0 Abweichungen
- COMPAT ue_no_clear, ul_mix ohne Maske: alle Stufen 0 Abweichungen; s7 139264 Werte, max |dI16| 1, I12 verschieden 58 (0.0416 %)
- Präambel-Tabelle (eigene Rechnung in double) gegen alle S0a/S0b/S1-Datensätze: 4080 Werte, 0 Abweichungen
- ARCH-Startformat FMT_ARCH (s18.6 / s25.6 / s18.16), nur Messung: größter I12-Anteil je Satz 0.2585 % (Grenze 0,1 %), max |dI16| = 1
- fft64 vorwärts DW 24, s18.16 gegen DFT in double: 3000 Blöcke inkl. Vollausschlag, Überläufe 0, max. Fehler 12.90 LSB, relativ zum Blockmaximum 2.50e-05 (2^-14 = 6,1e-05); naive DFT (20 Blöcke) 2.50e-05
- fft64 invers DW 27, s20.18 gegen DFT in double: 3000 Blöcke inkl. Vollausschlag, Überläufe 0, max. Fehler 56.10 LSB, relativ zum Blockmaximum 4.99e-06 (2^-14 = 6,1e-05); naive DFT (20 Blöcke) 4.99e-06
- fft64 invers DW 25, s18.16 (ARCH) gegen DFT in double: 3000 Blöcke inkl. Vollausschlag, Überläufe 0, max. Fehler 52.95 LSB, relativ zum Blockmaximum 1.38e-05 (2^-14 = 6,1e-05); naive DFT (20 Blöcke) 1.38e-05
- CORDIC Rotationsmodus gegen komplexe Multiplikation (kein Plan-Kriterium): 100000 Fälle, relativer Fehler max. 4.17e-05 (Betrag >= 2^14), Fehler - 2e-5*|v| max. 0.70 LSB
- NCO Tabelle und Mischer: Sinus-ROM max. 1.000 LSB neben sin*32768 (Begrenzung auf +-32767), cos = Index + 256: 0 Abweichungen; mix_down gegen komplexe Rechnung 100000 Fälle (17368 gesättigt): max. 1.223 LSB; mix_up(mix_down) max. 2 LSB; Folge gegen phase_at: 0 Abweichungen
- rtl/rom/sin1024.hex (AP-01, nur gelesen): 1024 Worte, 0 Abweichungen zu nco.SIN_ROM
- rtl/rom/twiddle64.hex (AP-01, nur gelesen): 32 Worte, 0 Abweichungen zu fft64.twiddle_table(16) (s18.16, Empfang)
- rtl/rom/const_qpsk.hex (AP-01, nur gelesen): 4 Worte, 0 Abweichungen zu FMT_ARCH (s18.6); das normative Format FMT_M1 (s20.8) braucht eine neue ROM-Fassung
- rtl/rom/const_qam16.hex (AP-01, nur gelesen): 16 Worte, 0 Abweichungen zu FMT_ARCH (s18.6); das normative Format FMT_M1 (s20.8) braucht eine neue ROM-Fassung
- rtl/rom/const_qam64.hex (AP-01, nur gelesen): 64 Worte, 0 Abweichungen zu FMT_ARCH (s18.6); das normative Format FMT_M1 (s20.8) braucht eine neue ROM-Fassung
- rtl/rom/const_qam256.hex (AP-01, nur gelesen): 256 Worte, 0 Abweichungen zu FMT_ARCH (s18.6); das normative Format FMT_M1 (s20.8) braucht eine neue ROM-Fassung
- rtl/rom/preamble_i16.hex (AP-01, nur gelesen): 204 Worte, 0 Abweichungen zu tx.PREAMBLE_I16
- rtl/rom/ilv_tab.hex (AP-01, nur gelesen): 16104 Worte, 0 Abweichungen zu tx.ilv_table (MCS 0..6 hintereinander)

## Gelieferte Dateien

- `model/hnap_fxp/fixed.py` – Rundung, Sättigung, Umlauf (Ganzzahlen)
- `model/hnap_fxp/vecio.py` – Lesen/Schreiben des Vektorformats D09 §8.2
- `model/hnap_fxp/fft64.py` – 64er-FFT/IFFT, normativ für AP-14 (`fft64(re, im, dw, inverse, twf)`)
- `model/hnap_fxp/tx.py` – Sendekette s0…s7, `run_set()`, `write_expect()`, Formate `FMT_M1`/`FMT_ARCH`, COMPAT `ue_no_clear`, `tx_wrap`
- `model/hnap_fxp/cordic.py`, `divu.py`, `nco.py`, `ringbuf.py` – Grundbausteine, normativ für AP-15, AP-19, AP-M3
- `tb/apm1/run.py`, `Makefile`, `nco_index_ref.c`; Erwartungsdateien unter `tb/apm1/build/expect/` (werden bei jedem Lauf neu erzeugt)
- `tb/apm1/rom_request/` – ROM-Inhalte für das Format FMT_M1 aus dem Model (früher Änderungswunsch an AP-01; seit Stufe 4 erzeugt `tools/gen_roms.py` sie nach `rtl/rom/`, `tb/ap01` K12d vergleicht beide Fassungen)
- `docs/abweichungen/apm1.md` – Präzisierungen und Abweichungen gegenüber ARCH

Erwartungsdateien für HDL-Testbenches (Ebene B) erzeugen:

```
python3 model/hnap_fxp/tx.py ref/vectors/<satz> <ziel> [--ue-no-clear] [--tx-wrap] [--arch-format]
python3 model/hnap_fxp/tx.py tables <ziel>            # Konstellation, Pilot, Drehfaktoren, Interleaver, Präambel
python3 model/hnap_fxp/fft64.py gen <präfix> --dw 27 --twf 18 --inverse --n 10000
python3 model/hnap_fxp/cordic.py gen <präfix> --n 100000
python3 model/hnap_fxp/divu.py gen <datei> --n 100000 --frac 0
python3 model/hnap_fxp/nco.py gen <präfix>;  python3 model/hnap_fxp/ringbuf.py gen <präfix> --raw ref/vectors/dl_mcs0/r0_rxin_i12.txt
```

## OFFEN

1. **Formatänderung der Sendekette wirkt in andere Pakete.** ARCH §6.1/§6.3/§6.4 und PLAN AP-01/AP-14/AP-20/AP-21 nennen
   s18.6, s25.6 und Drehfaktoren s18.16. Das Model verlangt für die Sendekette s20.8, s27.8, s20.18. Folgen:
   `rtl/rom/const_*.hex` (AP-01) hat s18.6 und passt nur zu `FMT_ARCH`; `rtl/rom/twiddle64.hex` (s18.16) passt nur
   zur Empfangs-FFT. Die benötigten Inhalte liegen als Vorschlag in `tb/apm1/rom_request/`. `hnap_fft64` braucht
   einen Parameter für die Drehfaktorbreite; ein 27 × 20-bit-Produkt passt nicht in ein einzelnes DSP48E1 (25 × 18).
   ARCH und PLAN wurden nicht geändert (Vorgabe); die Entscheidung liegt beim Auftraggeber.
   **[Stufe 4] erledigt:** `FMT_M1` ist normativ (ARCH §6.1); `tools/gen_roms.py` erzeugt `const_*_s20p8.hex` und
   `twiddle64_tx_s20p18.hex` nach `rtl/rom/` (Datenworte bitgleich zu `tb/apm1/rom_request/`, ARCH §17 W1).
2. **Präambel-Tabelle:** eigene Rechnung in double, gegen die Vektoren ohne Abweichung. Die Referenz rechnet in float; bei anderer
   Belegung oder anderem Build kann ein Wert um 1 LSB kippen (D09 §9.4).
3. **CORDIC:** Betrag als Mantisse + Exponent ist eine Ergänzung gegenüber ARCH §6.3; der ganzzahlige Betrag hält 1e-4
   relativ erst ab Betrag 2^14 (Auflösungsgrenze, kein Rechenfehler). 22 statt 20 Takte geschätzt.
4. **Dividierer:** Parameter `frac` (Nachkommabits des Quotienten) ist eine Ergänzung; welche Instanz welches `frac`
   braucht (1/G, 1/g), legt AP-M3 fest. 24 + frac Schritte.
5. **NCO:** Sinus-ROM auf ±32767 begrenzt; Mischer-Ausgang s16 sättigend. Ob `hnap_rx_load` mit s16 oder breiter in
   die FFT lädt, legt AP-M3 fest. Wortbreite der Sync-Metriken bleibt offen (ARCH §16 Nr. 13).
6. **Ringpuffer:** Gültigkeitsregel `(t_wr − 1 − end) mod 2^32 ≤ 256 − n` ist eine Festlegung dieses Models.
7. **Sync-Info-Verstärkungen** sind im Vektor fest 0x80/0x80 (`phy_bs.c:83-84`); andere Werte sind nur über CRC8/Scrambler
   und die Kanalkette abgedeckt, nicht durch einen eigenen Vektor.
8. **UL-Belegung:** Das Model übernimmt `ul_symbol_alloc.txt` als Eingang; die Herleitung der Belegung aus den Slot-
   Zuweisungen (inkl. PTT-Marken, D09 §10 Nr. 14) gehört zu AP-16/AP-22 und ist hier nicht nachgebildet.
9. **Sättigung/`tx_wrap`:** in den Vektoren tritt keine Übersteuerung auf (Spitze 25 100); der Sättigungszweig ist
   nur durch die Funktion `fixed.sat` abgedeckt, nicht durch einen Vektor.

