# AP-11 Faltungscodierer `hnap_conv_enc` – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap11 all` → **Exit-Code 0**, letzte Zeile `HNAP_TB_RESULT ap11 PASS`
(191 Einzelprüfungen, 0 fehlgeschlagen; Laufzeit ca. 3 min, davon der größte Teil die Strobe-Läufe).
Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2, Python 3 (nur Standardbibliothek).

Messwerte je Einzelprüfung: `tb/ap11/build/checks.txt`; Zusammenfassung: `build/criteria.txt`; Werkzeugausgaben: `build/log/`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_conv_enc.v` | Codierer K = 7 (0x6d, 0x4f), Punktierung 3/4, 6 Tailschritte, Nullauffüllung auf Bytegrenze |
| `tb/ap11/tb_ap11.v` | Testbench (Ebene A), `tb/ap11/run_ap11.sh`, `Makefile` |
| `tb/ap11/expect/lengths.txt` | Soll-Längentabelle aus PLAN §3 / D09 §8.7 |
| `tb/ap11/hdr_lengths.py`, `corrupt.py` | Längentabelle direkt aus den Vektor-Kopfzeilen; Negativproben |
| `docs/abweichungen/ap11.md` | Schnittstelle und Präzisierungen |

## Abnahmekriterien (PLAN §3, AP-11)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| A1 | Ebene A: `s1_fecin_bits → s2_fecout_bits` aller Sätze, alle `kind`: 0 Bitabweichungen | **erfüllt** | 10 Sätze, 215 Datensätze, 230 864 Eingangsbits, **393 784 Codebits, 0 Abweichungen**; verglichene Wortzahl = Zahl der Datenzeilen der Vektordatei je Satz (Tabelle unten). Alle sechs `kind` kommen vor (dlslot, dlctrl, syncinfo, ulslot, ulctrl, rach) |
| A2 | Längen 1008/1000/2016/2008/3024/3016/4032 (MCS 0…6), 112 (DLCTRL), 64 (D09 §8.7) | **erfüllt** | je Datensatz `out_len`, gezählte Codebits und Position von `out_last` = Längenfeld des `s2`-Datensatzes (215/215); Menge der vorkommenden (kind, mcs, Bits ein, Bits aus) bytegleich zu `expect/lengths.txt` – sowohl aus der Simulation als auch unabhängig aus den Kopfzeilen der Vektoren |

Längentabelle (gemessen, `build/all.len.uniq`): dlslot und ulslot MCS 0…6: 496→1008, 744→1000, 1000→2016, 1496→2008,
1504→3024, 2256→3016, 2008→4032; dlctrl 48→112; syncinfo, ulctrl, rach 24→64.

| Satz | Datensätze | Bits ein | Codebits | Abweichungen | max. Takte je Block (`in_valid` dauernd) |
|---|---:|---:|---:|---:|---:|
| dl_mix | 80 | 83 600 | 142 840 | 0 | 4033 |
| dl_mcs0 | 10 | 3 592 | 7 344 | 0 | 1009 |
| dl_mcs1 | 10 | 5 328 | 7 288 | 0 | 1001 |
| dl_mcs2 | 10 | 7 120 | 14 400 | 0 | 2017 |
| dl_mcs3 | 10 | 10 592 | 14 344 | 0 | 2009 |
| dl_mcs4 | 10 | 10 648 | 21 456 | 0 | 3025 |
| dl_mcs5 | 10 | 15 912 | 21 400 | 0 | 3017 |
| dl_mcs6 | 10 | 14 176 | 28 512 | 0 | 4033 |
| ul_mix | 64 | 79 872 | 136 136 | 0 | 4033 |
| ul_rach | 1 | 24 | 64 | 0 | 65 |

## Regeln aus PLAN §1

| Regel | Ergebnis | Messwert |
|---|---|---|
| 3 selbstprüfend | erfüllt | Bewertung nur über Exit-Codes und `cmp`; Sollwerte ausschließlich aus `s2_fecout_bits.txt` (C-Referenz). Die Testbench rechnet keinen Code nach |
| 4 drei Werkzeugstufen | erfüllt | `tools/lint.sh rtl/hnap_conv_enc.v` (ohne `--tb`) und die Testbench (`--tb`): je iverilog, verilator, xvlog OK |
| 5 Strobe-Vertrag | sinngemäß erfüllt | Modul ist nicht strobe-getaktet (siehe `docs/abweichungen/ap11.md` §3). Ausgangsmitschrift (Bit, Index, `out_last`, `done`/`out_len`) bytegleich zwischen: `in_valid` dauernd; Pseudozufallslücken (alle 10 Sätze); ein Bit je `smp_stb` bei 128 Takten fest und bei 390/391 (8 Sätze: `dl_mcs0…6`, `ul_rach`) |
| 6 Budget | erfüllt | bei dauerndem `in_valid` dauert jeder der 215 Blöcke genau `len + 1` Takte (Assertion in der Testbench, 0 Abweichungen); Maximum 4033 Takte (MCS 6) < 8704 Takte eines OFDM-Symbols bei `CPS_MIN`. Mit Lücken: max. 6186 Takte; im Strobe-Betrieb bestimmt die Quelle die Dauer (bis 880 587 Takte bei 390/391) |
| 7 Vektoren | erfüllt | `sha256sum -c --quiet SHA256SUMS` Exit-Code 0 vor dem Lauf |

## Negativproben (alle müssen scheitern)

| Probe | gemessen |
|---|---|
| Stimulusbit 100 von `dl_mcs1` gekippt | Exit 1; `FAIL 7288 7288 7 134` (7 falsche Codebits ab Index 134) |
| Sollbit 999 gekippt | Exit 1; `FAIL 7288 7288 1 999` |
| `dl_mcs1` mit Rate 1/2 statt 3/4 | Exit 1; 10 816 statt 7288 Codebits |
| `dl_mcs0` mit Rate 3/4 statt 1/2 | Exit 1; 4888 statt 7344 Codebits |
| Sollwertdatei um ein Wort gekürzt | Exit 1; `FAIL 7287 7288 1 7287` |
| Längenfeld eines Datensatzes im Sollwert-Index verändert | Exit 1 (Längenprüfung der Testbench, 2 Fehler) |

## Hinweise zum Entwurf

- Quellstellen: `liquid-dsp/src/fec/src/fec_conv.c:79-132`, `fec_conv_punctured.c:88-158`, `fec_conv_pmatrix.c:32-35`,
  `libfec/fec.h:13-14` – vor dem Schreiben vollständig gelesen; der Spaltenindex der Punktiermatrix läuft über die
  Tailschritte weiter und wird je Block zurückgesetzt.
- Ein Fehler lag zwischenzeitlich in der Testbench, nicht im RTL: Stimuluszeiger mit blockierender Zuweisung an derselben
  Taktflanke (Wettlauf mit dem Prüfling). Behoben durch nichtblockierende Zuweisung; das RTL blieb unverändert.

## OFFEN

- Keine Synthese, kein Timing (nicht Teil von AP-11); Ressourcenbedarf ist nicht gemessen.
- Strobe-getakteter Betrieb für `dl_mix`/`ul_mix` (also für `ulslot`/`ulctrl`) nicht gefahren (Laufzeit); diese Sätze
  sind mit dauerndem `in_valid` und mit Zufallslücken geprüft.
- `loop_mcs0/6` haben keinen FEC-Ausgangsvektor und sind nicht Teil der Prüfung.
- Einbindung in `hnap_tx_coder` (Bytezerlegung, Schreiben nach `tx_bit_ram[tab[i]]`) ist Sache des Integrationspakets;
  die Schnittstelle dafür steht in `docs/abweichungen/ap11.md` §1.
- Blöcke mit 0 Datenbits sind nicht unterstützt und nicht geprüft.
