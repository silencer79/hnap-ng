# AP-10 CRC / Scrambler / m-Sequenz – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap10 all` → **Exit-Code 0**, letzte Zeile `HNAP_TB_RESULT ap10 PASS`
(244 Einzelprüfungen, 0 fehlgeschlagen; Laufzeit ca. 1 min 50 s). Ebenso `tb/run_all.sh ap10` → `HNAP_RUN ap10 PASS rc=0`.
Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2, Python 3.12 (nur Standardbibliothek), gcc.

Messwerte je Einzelprüfung: `tb/ap10/build/checks.txt`; je Kriterium: `build/criteria.txt`; je Simulationslauf:
`build/measure.txt`; Werkzeugausgaben: `build/log/`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_crc_liquid.v` | CRC8 + CRC16 der Referenz, byte-seriell (`init`, `byte_valid`, `byte_data[7:0]` → `crc8`, `crc16`) |
| `rtl/hnap_scrambler.v` | XOR-Maske `B4 6A 8B C5` zyklisch, byte-seriell, mit `init` und `en` (Scrambler = Descrambler) |
| `rtl/hnap_mseq.v` | m-Sequenz nach liquid, Parameter `M`, `G`, `A`; `advance`, `reset`, `pn_bit` |
| `tb/ap10/tb_ap10_crc.v`, `tb_ap10_scr.v`, `tb_ap10_mseq.v` | Testbenches (nutzen `tb/common/hnap_tb_{strobe,cmp,vecrd}`) |
| `tb/ap10/run_ap10.sh`, `Makefile` | Ablauf, Ziel `all` |
| `tb/ap10/ap10_prep.py` | reine **Auswahl** der Sollbytes aus den C-Vektoren (kein CRC, kein XOR), Negativ-Stimuli |
| `tb/ap10/ap10_cref.c` | Zusatz-Sollwerte direkt aus `REF/prefix/lib/libliquid.a` (`crc_generate_key`, `scramble_data`) |
| `tb/ap10/golden/` | Dokument-Prüfwerte (D01 §8.1, D09 §9.3/§10) als Stimulus-/Sollwertdateien |
| `docs/abweichungen/ap10.md` | Präzisierungen gegenüber ARCH §6.3 |

## Abnahmekriterien (PLAN §3, AP-10 – Ebene A)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | Prüfwerte CRC8(„123456789“) = 0x23, CRC16 = 0xB4D3 (D01 §8) | **erfüllt** | DUT liefert `23` und `b4d3`, 0 Abweichungen in allen drei Rastern |
| K2 | Golden `22 02 8a d6 c9 → 57` und `80 80 → 6c` (D09 §10) | **erfüllt** | DUT liefert `57`, `6c`; zusätzlich `07 00 → e6`, CRC8(5×00) = `d7`, CRC8(2×00) = `24`, CRC16(2×00) = `b001`; 0 Abweichungen |
| K3 | CRC: alle Datensätze aller 10 TX-Sätze 0 Abweichungen | **erfüllt** | 18 Dateien (10 × `s1_fecin_bytes`, 8 × `s0_prescramble_bytes`), **254 Datensätze, 29 065 Bytes: 83 CRC8 + 171 CRC16, 0 Abweichungen**, je in 3 Rastern (54 Läufe). Jede der 254 Kopfzeilen hat genau einen Sollwert |
| K4 | Scrambler: `s0 → s1` für `kind=dlctrl/syncinfo`, `tables/scramble_mask.txt` | **erfüllt** | 8 DL-Sätze, 39 Datensätze (30 DLCTRL à 6 Byte, 9 Sync-Info à 3 Byte: `dl_mix` 16 + 2, `dl_mcs0…6` je 2 + 1), 207 Bytes, 0 Abweichungen; 16 Nullbytes → 16 Bytes der Maskentabelle, 0 Abweichungen; Durchreichbetrieb `en = 0` mit `ul_mix/s1` (9 984 Bytes) unverändert |
| K5 | 510 PN-Bits exakt (`tables/pilot_pn.txt`) | **erfüllt** | 510 von 510 Bits gleich nach `rst`; nochmals 510 von 510 nach `reset` mitten in der Periode (nach 547 Bits, `reset` gleichzeitig mit `advance`) |

### K3 im Einzelnen

- `s0_prescramble_bytes.txt` (nur `dl_*`): CRC8 über die ersten `len − 1` Bytes gegen das letzte Byte; 39 Datensätze.
- `s1_fecin_bytes.txt`, `kind=dlslot/ulslot`: CRC16 über `len − 2` Bytes gegen die letzten zwei Bytes (Big-Endian);
  171 Datensätze, alle MCS 0…6 (Längen 62/93/125/187/188/282/251 Byte).
- `s1_fecin_bytes.txt`, `kind=ulctrl` (4) und `rach` (1): CRC8 gegen das letzte Byte (über den Plan-Wortlaut hinaus;
  diese Blöcke sind nicht gescrambelt).
- `s1_fecin_bytes.txt`, `kind=dlctrl/syncinfo` (39): stehen dort **nach** dem Scrambler. Die Testbench descrambelt sie mit
  `hnap_scrambler` (`en = 1`) und vergleicht den CRC8 mit dem letzten Byte des zugehörigen `s0`-Datensatzes – das ist die
  Empfangsrichtung (Descrambler → CRC), wie sie `hnap_descr_crc` später benutzt.
- Je Satz (Datensätze `s0` + `s1`): `dl_mix` 18 + 80, `dl_mcs0…6` je 3 + 10, `ul_mix` 64, `ul_rach` 1.

### Zusätzliche Prüfungen

| # | Prüfung | Ergebnis | Messwert |
|---|---|---|---|
| K0 | `sha256sum -c` der Vektoren vor dem Lauf (PLAN §1 Regel 7) | **erfüllt** | Exit-Code 0, 238 Einträge |
| K6 | CRC8, CRC16, Scrambler gegen die liquid-Bibliothek, Längen 1…64 Byte | **erfüllt** | 256 Nachrichten (je Länge: 00…00, ff…ff, 2 × Pseudozufall), 8 320 Bytes: 256 CRC8 + 256 CRC16 + 8 320 Scrambler-Bytes, 0 Abweichungen. Belegt die Gleichwertigkeit der kompakten Registerform (siehe unten) für **jede** Länge, auch 1…4 Byte |
| K7 | Strobe-Vertrag (PLAN §1 Regel 5) | **erfüllt** | jede der 34 Simulationen in drei Rastern – 128 Takte fest, 390/391 im Wechsel, 1 Takt je Wort –; Ausgabedateien paarweise bytegleich (68 Vergleiche) |
| K8 | Negativproben (18 Prüfungen) | **erfüllt** | Tabelle unten; jede endet mit `vvp`-Exit-Code 1 |
| K9 | Lint, drei Stufen (PLAN §1 Regel 4) | **erfüllt** | `tools/lint.sh` für die 3 RTL-Dateien (ohne `--tb`) und die 3 Testbenches (`--tb`): je `iverilog=OK verilator=OK xvlog=OK`; alle `iverilog -Wall`-Kompilate ohne Meldung |

### K8 Negativproben

| Probe | gemessen |
|---|---|
| 1 Bit in einem Datenslot von `dl_mcs0/s1` verfälscht | CRC16-Vergleich `FAIL 7 7 1`, erster Fehler Datensatz 1 |
| 1 Bit im ersten DLCTRL von `dl_mcs0/s0` verfälscht | CRC8-Vergleich `FAIL 3 3 1`, erster Fehler Datensatz 0 |
| 1 Bit in einem CRC16-Sollwert verfälscht | `FAIL 7 7 1`, erster Fehler Index 3 |
| `s1` ohne Descrambler geprüft | alle 3 CRC8 falsch |
| RTL-Mutant CRC8: Einsen nur 0 statt 3 Bytes nachgeschoben (= 8-bit-Register, Standard-Start) | alle 3 CRC8 von `dl_mcs0/s0` falsch |
| RTL-Mutant CRC16: Einsen 3 statt 2 Bytes nachgeschoben | alle 7 CRC16 von `dl_mcs0/s1` falsch |
| 1 Bit im Scrambler-Sollwert verfälscht | `FAIL 15 15 1`, Index 7 |
| Scrambler abgeschaltet (`en = 0`) gegen `s1` | 15 von 15 Bytes falsch |
| 1 PN-Sollbit verfälscht (nach `rst` bzw. nach `reset`) | je 1 Fehler bei Index 300, der jeweils andere Vergleich besteht |
| m-Sequenz mit `G = 0x8D` statt `0x8E` | 256 von 510 Bits falsch |

Die Vektoren unterscheiden also das 32-bit-Register der Referenz vom Standard-CRC (die „Falle“ aus D01 §8.1).

## Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- K1/K2: Zahlen aus D01 §8.1 und D09 §9.3/§10, als Dateien unter `tb/ap10/golden/`.
- K3/K4/K5: Bytes/Bits der C-Vektoren unter `REF/vectors/`. `ap10_prep.py` wählt nur aus (letzte 1 bzw. 2 Bytes eines
  Datensatzes, Datensätze einer `kind`), `tools/vec2hex.py` wandelt das Format. Keine Testbench enthält einen CRC, eine
  Maske oder ein LFSR.
- K6: `crc_generate_key` und `scramble_data` aus `REF/prefix/lib/libliquid.a`, zur Laufzeit von `ap10_cref.c` erzeugt.
- Verglichen wird mit `hnap_tb_cmp` (`$readmemh`), bewertet werden Exit-Codes und `cmp`.

## Zeitverhalten (PLAN §1 Regel 6)

| Modul | Durchsatz | Latenz | gemessen |
|---|---|---|---|
| `hnap_crc_liquid` | 1 Byte je Takt, keine Wartezeit | Ergebnis im Takt nach dem letzten Byte | Abgriff in der Testbench genau 1 Takt nach dem letzten Byte; im Raster „1 Takt je Wort“ `dl_mix/s1` (80 Datensätze, 10 450 Bytes, 10 308 im CRC) in 10 459 Takten. Längster Block (MCS 5, 282 Byte) = 282 Takte |
| `hnap_scrambler` | 1 Byte je Takt | 1 Takt (`out_valid` = `in_valid` verzögert, in jedem Takt geprüft) | 8 320 Bytes in 8 329 Takten |
| `hnap_mseq` | 1 Bit je Takt | 0 (`pn_bit` kombinatorisch aus dem Zustand) | 1 058 Ticks in 1 063 Takten |

Die Module haben keine FIFOs und keinen `smp_stb`-Eingang; sie hängen nur von ihren Freigabesignalen ab. Der
Strobe-Vertrag ist trotzdem geprüft (K7).

## Abweichungen/Präzisierungen gegenüber ARCH (Einzelheiten: `docs/abweichungen/ap10.md`)

1. Portnamen `byte_data` statt `byte` und `pn_bit` statt `bit` (`byte`/`bit` sind SystemVerilog-Schlüsselwörter;
   Verilator liest `.v` als SystemVerilog und lehnt sie ab).
2. `hnap_crc_liquid` speichert statt zweier 32-bit-Register 8 + 16 bit und einen 2-bit-Bytezähler; funktional identisch
   zur Referenz (K6: Längen 1…64 gegen die Bibliothek, K8: Mutanten fallen auf).
3. `init` zusammen mit `byte_valid` bzw. `in_valid` = erstes Byte eines neuen Blocks (lückenlose Blockfolge möglich).
4. `hnap_scrambler` ist in ARCH §6 kein eigenes Modul; Schnittstelle hier festgelegt (`init`, `en`, `in_*`, `out_*`).
5. `hnap_mseq.pn_bit` ist das Bit, das der nächste `advance` verbraucht (Lesen und `advance` im selben Takt).

## OFFEN

- `hnap_mseq` ist nur für `M = 8`, `G = 0x8E`, `A = 0x80` gegen Vektoren geprüft; andere Parameter sind ungeprüft
  (in der PHY nicht benutzt).
- Nachrichtenlänge 0 ist nicht simuliert (der Vektorleser überspringt leere Datensätze); nach `init` liefert das Modul
  `0x00`/`0x0000`, das entspricht `(~0xFFFFFFFF) & Maske` der Referenz, ist aber nur aus dem Code abgeleitet.
- CRC16 für Längen < 60 Byte und CRC8 für andere Längen als 2 und 5 Byte kommen in `REF/vectors/` nicht vor; sie sind
  nur über K6 (Bibliothek) abgedeckt.
- Keine Synthese gefahren: Ressourcen (Erwartung: CRC 26 FF, Scrambler 11 FF, m-Sequenz 8 FF) und Timing bei 100 MHz
  sind nicht gemessen. Der CRC rechnet 8 Bit-Schritte kombinatorisch in einem Takt.
- Das Raster „1 Takt je Wort“ prüft lückenlose Bytefolgen; beliebige unregelmäßige `valid`-Muster darüber hinaus sind
  nicht eigens getestet (die Module haben außer `init`/`valid` keinen zeitabhängigen Zustand).
