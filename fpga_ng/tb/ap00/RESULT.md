# AP-00 Gerüst, Testinfrastruktur – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap00 all` → **Exit-Code 0**, letzte Zeile `HNAP_TB_RESULT ap00 PASS`
(69 Einzelprüfungen, 0 fehlgeschlagen; Laufzeit ca. 32 s, davon der größte Teil `xvlog`-Starts).
Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2, Python 3.12.3 (nur Standardbibliothek).

Messwerte je Einzelprüfung: `tb/ap00/build/checks.txt`; Zusammenfassung: `tb/ap00/build/criteria.txt`;
Werkzeugausgaben: `tb/ap00/build/log/`.

## Abnahmekriterien (PLAN §3, AP-00)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | `sha256sum -c` aller 238 Dateien ok | **erfüllt** | Exit-Code 0; `SHA256SUMS` hat 238 Einträge, unter `ref/vectors/` liegen 238 `.txt`. Gegenprobe: Kopie von `dl_mcs0/s1_fecin_bytes.txt` mit einem veränderten Byte → `sha256sum -c` Exit-Code 1 |
| K2 | Rundlauf bytegleich | **erfüllt** | `dl_mcs0/s1_fecin_bytes.txt` (10 Datensätze, 449 Bytes) → `vec2hex.py` → `$readmemh` in `tb_ap00.v` → Ausgabe → `vec2hex.py --reverse` → `cmp` mit dem Original: gleich, in beiden Strobe-Rastern. Details unten |
| K3 | Negativprobe mit einem verfälschten Byte liefert Exit-Code ≠ 0 | **erfüllt** | Stimulus-Wort 100 (0x8d → 0x8c): `vvp` Exit-Code 1, Bericht `FAIL 449 449 1 100` (449 Soll, 449 verglichen, 1 Fehler, erster bei Index 100); auf Dateiebene `cmp` Exit-Code 1, genau 1 abweichendes Byte |
| K4 | `run_all.sh` meldet 0 bzw. 1 korrekt | **erfüllt** | Attrappen-Bäume `fixture/all_pass` → 0, `fixture/one_fail` → 1, `fixture/two_fail` → 2; genanntes, nicht vorhandenes Paket → 1; Ausgabezeilen bytegleich zu `expect/runall_*.txt`. Echter Baum: `tb/run_all.sh` → `HNAP_RUN ap00 PASS rc=0`, `HNAP_RUN_ALL failed=0 of 1`, Exit-Code 0 |
| K5 | `lint.sh` läuft mit iverilog, verilator und `xvlog` auf einer Beispieldatei | **erfüllt** | `tools/lint.sh tb/ap00/ap00_passthru.v` → Exit-Code 0, `iverilog=OK verilator=OK xvlog=OK`. Gegenproben siehe unten |

### K2 im Einzelnen (23 Prüfungen)

- `vec2hex.py` zweimal auf dieselbe Datei: `.hex`, `.idx`, `.hdr`, `.meta` bytegleich (deterministisch).
- Unabhängig von `vec2hex.py`: Datenzeilen der Quelle (`grep -v '^#'`) = Datenworte der `.hex` (`grep -v '^//'`), `cmp` gleich.
- Simulation, Strobe-Raster 128 fest: Vergleichsbericht `PASS 449 449 0 -1`; gemessen 452 Strobes, 451 Abstände,
  min = max = 128 Takte, 0 falsche Abstände, 449 Ausgabeworte, Latenz `in_valid` → `out_valid` höchstens 128 Takte.
- Simulation, Strobe-Raster 390/391 im Wechsel: Vergleichsbericht `PASS 449 449 0 -1`; 452 Strobes, 451 Abstände,
  min 390, max 391, 0 Abweichungen von der Folge 390, 391, 390, …, 449 Ausgabeworte, Latenz höchstens 391 Takte.
  Das Sollraster steht in `tb_ap00.v` als eigene Konstante aus ARCH §4.2 und wird nicht aus dem Generator übernommen.
- Strobe-Vertrag (PLAN §1 Regel 5): Ausgabe-`.hex` und Ausgabe-`.idx` beider Läufe bytegleich.
- Zurückgewandelte Textdatei beider Läufe bytegleich zu `ref/vectors/dl_mcs0/s1_fecin_bytes.txt`.
- Zusatz (über das Plan-Kriterium hinaus): alle 238 Dateien durch `vec2hex.py` vor und zurück:
  **195 bytegleich, 0 ungleich**; 43 Dateien ohne Datensatzformat (`cfg.txt`, `summary.txt`, `r5_result.txt`,
  `events.txt`, `dl_assign.txt`) werden wie verlangt mit Exit-Code 2 abgelehnt, 0 falsch behandelt. Damit sind auch
  die Formate dezimal mit/ohne Vorzeichen, Gleitkomma (`%.9e` ↔ IEEE-754-single) und mehrspaltige Zeilen geprüft.

### K3 im Einzelnen (19 Prüfungen)

| Probe | Erwartung | gemessen |
|---|---|---|
| Stimulus Wort 100 XOR 0x01, Sollwerte unverändert | Exit ≠ 0, Bericht `FAIL 449 449 1 100` | Exit 1, Bericht gleich |
| verfälschte `.hex` zurückgewandelt, `cmp` gegen Original | Exit ≠ 0, genau 1 Byte verschieden | Exit 1, 1 Byte |
| Sollwertdatei um ein Wort gekürzt | Exit ≠ 0, Bericht `FAIL 448 0 0 -1` | Exit 1, Bericht gleich |
| Wort 100 +1, Toleranz 0 | Exit ≠ 0 | Exit 1 |
| Wort 100 +1, `+cmp_tol=1` | Exit 0 | Exit 0 |
| Wort 100 +2, `+cmp_tol=1` | Exit ≠ 0 | Exit 1 |
| Wort 100 XOR 0x80, Maske 0xff | Exit ≠ 0 | Exit 1 |
| Wort 100 XOR 0x80, `+cmp_mask=7f` | Exit 0 | Exit 0 |
| Wort 100 XOR 0x01, `+cmp_mask=7f` | Exit ≠ 0 | Exit 1 |
| `vec2hex.py` auf Datei mit einer Datenzeile zu wenig | Exit 2 | Exit 2 |
| `vec2hex.py` auf Datei mit einer Datenzeile zu viel | Exit 2 | Exit 2 |

### K5 im Einzelnen (17 Prüfungen)

| Datei | Erwartung | gemessen |
|---|---|---|
| `tb/ap00/ap00_passthru.v` | 0, alle drei OK | Exit 0, `iverilog=OK verilator=OK xvlog=OK` |
| `tb/common/hnap_tb_strobe.v`, `hnap_tb_cmp.v`, `hnap_tb_vecrd.v` (je `--tb`) | 0 | je Exit 0, alle drei OK |
| `tb_ap00.v` mit allen Untermodulen (`--tb -t tb_ap00`) | 0 | Exit 0, alle drei OK |
| `lint_neg/lint_neg_ubd.v` (Benutzung vor Deklaration, D08 §8.1) | 1, nur `xvlog` FAIL | Exit 1, `iverilog=OK verilator=OK xvlog=FAIL` |
| `lint_neg/lint_neg_width.v` (8 bit auf 4 bit) | 1, nur Verilator FAIL | Exit 1, `iverilog=OK verilator=FAIL xvlog=OK` |
| `lint_neg/lint_neg_syntax.v` | 3 | Exit 3, alle drei FAIL |
| `XVLOG` auf nicht vorhandenen Pfad gesetzt | 1 (Stufe gilt als FAIL, wird nicht übersprungen) | Exit 1 |

Die Probe `lint_neg_ubd.v` bestätigt D08 §8.1 auf diesem Rechner: iverilog 12 und Verilator 5.020 lassen Benutzung
vor Deklaration durch, `xvlog` bricht ab.

## Gelieferte Dateien

| Datei | Zweck |
|---|---|
| `Makefile` | Einstieg: `make vectors`, `make test`, `make ap00`, `make lint`, `make clean` |
| `tools/vec2hex.py` | Vektordatei (D09 §8.2) → `<präfix>.hex`, `.idx`, `.hdr`, `.meta`; `--reverse` zurück |
| `tools/lint.sh` | drei Werkzeugstufen; Exit-Code = Zahl fehlgeschlagener Stufen |
| `tb/common/hnap_tb_strobe.v` | Strobe-Generator: 128 fest (Parameter `CPS_FIXED`, für Ratenwandler 160) bzw. 390/391; `+hnap_strobe_mode=0\|1` |
| `tb/common/hnap_tb_cmp.v` | Vergleich Datenstrom ↔ `$readmemh`-Sollwertdatei mit Maske und Toleranz; `$fatal` → Exit-Code 1; Berichtsdatei |
| `tb/common/hnap_tb_vecrd.v` | Vektorleser für `.hex`/`.idx` (zusätzlich, siehe `docs/abweichungen/ap00.md`) |
| `tb/run_all.sh` | `make all` je Paket; Exit-Code = Zahl fehlgeschlagener Pakete |
| `tb/ap00/` | `Makefile`, `run_ap00.sh`, `tb_ap00.v`, `ap00_passthru.v` (Beispielmodul), `corrupt.py`, `expect/`, `fixture/`, `lint_neg/` |
| Verzeichnisse | `rtl/rom/`, `board/constraints/`, `board/scripts/`, `model/hnap_fxp/`, `model/c/`, `tools/`, `tb/common/`, `sw/tools/` (leer, mit `.gitkeep`) |
| `docs/abweichungen/ap00.md` | Präzisierungen gegenüber PLAN/ARCH |

## Hinweise für Folgepakete

- Aufruf: `python3 tools/vec2hex.py [-f FMT] [-k KEYS] <vektor.txt> <präfix>`. Ohne `-f` wird das Format gewählt
  (`*_bytes.txt` → `h8`; Gleitkomma → `f32`; sonst dezimal mit kleinster durch 4 teilbarer Breite über die ganze Datei).
  Wer feste Breiten braucht, gibt sie an, z. B. `-f s16,s16,s12,s12` für `s7_time_i16.txt`. Mehrere Spalten werden zu
  einem Wort verkettet, Spalte 0 in den oberen Bits.
- `.idx`: je Datensatz `NF` 32-bit-Worte: Offset, Länge, dann die Schlüssel aus `-k` (Standard
  `sf,sym,kind,slot,mcs,user,type,pn_reset`); fehlender Schlüssel = `0x80000000`; `kind`/`type` als Aufzählung
  (Tabelle im Kopf von `vec2hex.py`). Andere Schlüssel (`fed_sf`, `bs_rx_symbol`, `bps`, …) über `-k` anfordern.
- `.meta` ist `KEY=VALUE` und lässt sich in Makefiles/Shell lesen (`NWORDS`, `NREC`, `NF`, `WIDTH`, `MAXLEN`).
- `hnap_tb_cmp` vergleicht nur bis zum `done`-Puls; die Testbench braucht einen eigenen Watchdog mit `$fatal`.
- `$readmemh` meldet in iverilog „Not enough words in the file“ für jede Datei, die kürzer als der Speicher ist. Das ist
  hier beabsichtigt (die Länge wird am ersten nicht geladenen Wort erkannt) und kein Fehler.
- `lint.sh` ohne `--tb` für alles unter `rtl/`; `--tb` nur für Testbench-Code.

## OFFEN

1. `xsim` wurde nicht gefahren; `xvlog` prüft nur das Parsen (so im PLAN verlangt). Ob `hnap_tb_cmp`/`hnap_tb_vecrd`
   unter `xsim` laufen (`$value$plusargs` mit zusammengesetztem Formatstring), ist nicht geprüft.
2. Die Simulationsbausteine laufen nur unter iverilog; Verilator wird nur als Lint benutzt.
3. `tb/common` enthält laut PLAN-Verzeichnisstruktur außerdem AXI-Lite-BFM und Kanalmodell. Beides steht nicht in der
   Dateiliste von AP-00 und ist nicht geliefert.
4. `hnap_tb_cmp` vergleicht einen Datenstrom mit einer Datei, nicht zwei Dateien miteinander. Ein Vergleich Datei gegen
   Datei geht über `cmp` (bitgenau) bzw. müsste für Toleranzen ergänzt werden, falls ein Paket ihn braucht.
5. Das Raster 390/391 im strengen Wechsel hat im Mittel 390,5 Takte; FCLK0 liefert 390,625 (ARCH §4.2). Der PLAN verlangt
   den Wechsel, die Testbench bildet ihn so ab; ein Raster mit exakt 390,625 im Mittel gibt es nicht.
6. Die Budget-Regel (PLAN §1 Regel 6) ist hier nur am Beispielmodul gemessen (Latenz = ein Strobe-Abstand); ein
   FIFO gibt es in AP-00 nicht.
7. `tb/run_all.sh` wurde im echten Baum nur mit dem einen vorhandenen Paket `ap00` gefahren.
