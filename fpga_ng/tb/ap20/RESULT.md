# AP-20 TX-Coder und Mapper – Ergebnisprotokoll

Stand: 2026-11-24. Lauf: `make -C tb/ap20 all` → **Exit-Code 0**, letzte Zeile `HNAP_TB_RESULT ap20 PASS pruefungen=322`
(322 Einzelprüfungen, 0 fehlgeschlagen; 15 min 27 s bei 16 parallelen Simulationen und voll belasteter Maschine, davon
der Mutationstest etwa die Hälfte). Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2,
Python 3.12 (Standardbibliothek), gcc 13.3 gegen `REF/prefix` (liquid-dsp/libfec der Referenz).

Messwerte je Einzelprüfung: `tb/ap20/build/checks.txt`; je Kriterium: `build/criteria.txt`; Taktzahlen und Zähler:
`build/measure.txt`; Mutationstest: `build/mut.txt`; Werkzeugausgaben: `build/log/`. Abweichungen und Schnittstellen:
`docs/abweichungen/ap20.md`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_tx_coder.v` | Kanalbytes (TXMEM bzw. Register) → CRC8/Scrambler je Kanal → `hnap_conv_enc` → Codebit `i` nach `tx_bit_ram[tab[i]]` (`hnap_ilv_rom` Port a) bzw. Steuerbereich; Bitspeicher 16 K × 1 mit zwei Datenbänken und Leseport |
| `rtl/hnap_mapper.v` | Bitspeicher → bps-Gruppen MSB-first mit Nullauffüllung → Konstellations-ROM s20.8 → Zellenstrom `cell_valid/cell_bin/cell_i/cell_q` (Naht N1) über das Raster von `hnap_cellmap`, Abbruch nach 504/500/504/502/504/503/504 bzw. 56/32 Zellen |
| `tb/ap20/tb_ap20.v` | Testbench: `axil_bfm` → `hnap_axil_regs` (TXMEM, Register, Commit/Latch) → Coder → Mapper, `hnap_symtab`; spielt nur `hnap_tx_ctl` |
| `tb/ap20/tb_ap20_misc.v` | gerichtete Prüfungen (Goldens, unzulässige Aufträge, `sym_ovr`, `rst`, ULCTRL-Bereiche) |
| `tb/ap20/ap20_prep.py` | Stimulus „wie die Software“ + Sollwerte (Auswahl aus den C-Vektoren, `s5`-Rückrechnung per Textvergleich, Maske) |
| `tb/ap20/ap20_cref.c` | Sollwerte s0…s4 für Zufallsszenarien direkt aus der liquid-Bibliothek der Referenz |
| `tb/ap20/ap20_cmp.py`, `corrupt.py`, `ap20_negops.py`, `mut_ap20.py`, `run_ap20.sh`, `Makefile` | Vergleich, Negativproben, Mutationstest, Ablauf |
| `docs/abweichungen/ap20.md` | Auftragsports (für AP-22), Bitspeicher mit zwei Bänken, Pflichten von `hnap_tx_ctl`, Zeitverhalten |

## Harte Abnahmekriterien (PLAN §3, AP-20)

| Nr. | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | Ebene A: `s4` exakt (Symbolindizes), Anzahl 504/500/504/502/504/503/504 und 56 bzw. 32 | **erfüllt** | 10 TX-Sätze, 215 Kanäle, **88 146 Symbolindizes, 0 Abweichungen** (inkl. der 2 `ul_mix`-Kanäle von Subframe 16 ohne `s5`); Zellenzahl je Kanal 215/215 gleich der `s4`-Länge; vorkommende (Art, MCS, Zellen) = Soll-Tabelle: DL- und UL-Slot MCS 0…6 → 504/500/504/502/504/503/504, DLCTRL 56, Sync-Info/ULCTRL/RACH 32 (18 von 18 Einträgen) |
| K2 | Ebene A: `s5` exakt nach Index-Rückrechnung; `ul_mix` außerhalb der Maske | **erfüllt** | 192 512 Bins (3 008 Symbole × 64), 0 Abweichungen; Rückrechnung: 0 unbekannte Werte, rückgerechnete Indizes = `s4` (88 146 − 1 002 Werte mit `s5`, 0 Abw.); Ausgabefolge (Bins aufsteigend, nur Zellen) 87 144 Zellen, 0 Abw. **Maske `ul_mix`: 53 Altzellen in 22 Symbolen**, unabhängig aus den Vektoren abgeleitet, 0 ungeklärt (gleich AP-M1 K5, AP-13 K7); ohne Maske weichen genau diese 53 Bins ab (Gegenprobe K10) |
| K3 | DLCTRL aus Nibbles ergibt `s0_prescramble_bytes` aller Subframes von `dl_mix` | **erfüllt** | `dl_mix`: 16 DLCTRL (96 Bytes) + 2 Sync-Info (6 Bytes) = 102 Bytes, 0 Abweichungen; dazu `dl_mcs0…6` je 15 Bytes; gesamt 207 Bytes. Nibbles kommen als `ASSIGNp_LO/HI` über AXI → `lat_assign<p>` → Coder |
| K4 | Sync-Info und Association Request aus Registerwerten exakt | **erfüllt** | Vektoren: `BS_SYNCINFO = 0x8080` (9 Sync-Info in 8 Sätzen) und `UE_RACH = 0x0007` (`ul_rach`): s0/s1/s2/s4 0 Abw. Zufallswerte (`BS_SYNCINFO` ff00, a67d, 5162; `UE_RACH` a50f, 5b4d, 9ba5) gegen die liquid-Bibliothek (`ap20_cref`): 0 Abw. Der Generator reproduziert vorab alle 215 Kanäle der 10 C-Sätze (s0…s4, 900 523 Werte, 0 Abw.). Goldens (D09 §9.3/§10): `22 02 8a d6 c9 → 57 → 96 68 01 13 7d 3d`, `80 80 6c → 34 ea e7`, `07 00 e6` in `tb_ap20_misc` |
| K5 | [Stufe 1] Zellenwerte = Model (`tx.py`, Ebene B) | **erfüllt** | 192 512 Bins (I, Q s20.8) in 10 Sätzen, 0 Abweichungen; Zufallsszenarien 262 144 Bins, 0 Abw. |

## Weitere Prüfungen (PLAN §1 und Vektorquelle `s0/s1 → s2 → s3`)

| Nr. | Prüfung | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Regel 7: Prüfsummen; Regel 1: HNAP-Arbeitsbaum unverändert | erfüllt | `sha256sum -c` Exit-Code 0; `git status --short` in `HNAP4PlutoSDR` leer |
| K6 | Ebene A: `s1` (Codierer-Eingang), `s2` (Codebits mit Index), `s3` (Bitspeicher nach Interleaver, über den Leseport), Codebits je Auftrag | erfüllt | 28 858 Bytes, 393 784 Codebits, 393 784 Bits Bitspeicher (Datenslots = `s3_intlv_bits`, Steuerkanäle = `s2`), 215 Längen; je 0 Abweichungen |
| K7 | Regel 5 [Stufe 1] (Module ohne `smp_stb`): identische Ausgaben | erfüllt | je Satz (14) sechs Varianten: dicht; Zufallspausen + zufällige AXI-Reihenfolge; ein Auftrag je Strobe bei 128 fest und bei 390/391; Coder parallel zum Mapper (dicht und mit Pausen) – alle Stufen bytegleich (70/70). Gleichzeitigkeit gemessen: bis 55 243 Takte je Satz, in denen der Coder schreibt und der Mapper liest (`dl_mix`; `ul_rach` ohne Datenslot: 0) |
| K8 | Regel 6: Budget, keine Protokollverletzung | erfüllt | Coder max. **4 538 Takte** (MCS 6), Mapper max. **465 Takte** je Symbol (256-QAM), Grenze 8 704 (68 × 128); 0 `sym_ovr`, 0 `err`, 0 Zellen nach `sym_done`, alle Deskriptoren/Latch-Punkte gültig (14 Sätze) |
| K9 | Regel 4: drei Werkzeugstufen | erfüllt | `hnap_tx_coder` (+ Bausteine), `hnap_mapper` (+ `hnap_cellmap`), beide Testbenches: iverilog, verilator, xvlog je OK; `iverilog -Wall` ohne Meldung |
| K10 | Negativproben | erfüllt | 21 von 21 erkannt (Tabelle unten) |
| M | Mutationstest | erfüllt | 38 Mutanten, 38 erkannt, Original besteht; 35 davon auch von den Vektor-/Zufallsläufen (die drei übrigen – MCS 7 abweisen, `sym_ovr` melden, Auftrag während `busy` verwerfen – sind nur gerichtet erreichbar) |
| Z | Zusatz | erfüllt | 4 Zufallsszenarien (2 × DL, 2 × UL, 248 Kanäle, beliebige Nibbles inkl. 0x0/0xF, Nutzdaten, Registerwerte, ULCTRL 0/1, kürzere Blöcke nach längeren) in allen 6 Varianten: s0…s4 Ebene A (liquid), `s5`/Zellen Ebene B, 0 Abw.; `tb_ap20_misc` 33 Prüfungen PASS |

### Zeitverhalten (`build/measure.txt`, datenunabhängig, in allen Varianten gleich)

| Coder (Annahme → `done`) | MCS 0 | 1 | 2 | 3 | 4 | 5 | 6 | DLCTRL | Sync-Info / ULCTRL / RACH |
|---|---|---|---|---|---|---|---|---|---|
| Takte | 1 136 | 1 251 | 2 270 | 2 510 | 3 404 | 3 771 | 4 538 | 128 | 74 |

| Mapper (`sym_start` → `sym_done`, 40 Zellen) | QPSK | 16-QAM | 64-QAM | 256-QAM |
|---|---|---|---|---|
| Takte | 225 | 305 | 385 | 465 |

### Je Satz (Variante dicht)

| Satz | Kanäle | `s1` Bytes | Codebits | `s4` | Symbole | AXI-Schreibzugriffe |
|---|---:|---:|---:|---:|---:|---:|
| dl_mix | 80 | 10 450 | 142 840 | 32 151 | 1 024 | 2 681 |
| dl_mcs0…6 | je 10 | 449 / 666 / 890 / 1 324 / 1 331 / 1 989 / 1 772 | 7 344 / 7 288 / 14 400 / 14 344 / 21 456 / 21 400 / 28 512 | 3 672 / 3 644 / 3 672 / 3 658 / 3 672 / 3 665 / 3 672 | je 128 | 122…507 |
| ul_mix | 64 (60 Slots, 4 ULCTRL) | 9 984 | 136 136 | 30 308 | 1 052 | 2 558 |
| ul_rach | 1 | 3 | 64 | 32 | 64 | 4 |

### K10 Negativproben (alle müssen scheitern)

| Probe | gemessen |
|---|---|
| je eine Zeile der Solldatei `s0`, `s1`, `s2`, `s3`, `len`, `s4`, `s5`, `cell`, `seq` (`dl_mix`) gekippt | je FAIL mit genau 1 Abweichung an der gekippten Zeile |
| `cnt` gekürzt / 503 → 504 (`dl_mcs5`) | FAIL (Längen 10 ≠ 9) / FAIL mit 7 Abweichungen |
| `ul_mix` ohne Maske | genau 53 Abweichungen (Soll 53) |
| Software schreibt ein TXMEM-Bit falsch (`dl_mcs1`) | `s1` FAIL |
| ASSIGN-Nibble dl0 + 1 (`dl_mix`) | `s0` FAIL |
| `BS_SYNCINFO` txgain-Bit gekippt (`dl_mix`) | `s0` FAIL |
| `UE_RACH` rachuserid-Bit gekippt (`ul_rach`) | `s1` FAIL |
| `UE_ULCTRL` Byte-0-Bit gekippt (`ul_mix`) | `s1` FAIL |
| COMMIT fehlt (`dl_mcs0`) | Exit-Code 1 (Latch-Punkt ohne `commit_pending`) |
| falsche Rolle (`ul_mix` mit `ROLE` = BS → DL-Symboltabelle) | Exit-Code 1 |
| Coder-Ablauf verletzt die Bankregel (Zufallsszenario DL / UL) | `s4` FAIL mit 1 173 / 291 Abweichungen |

### Synthese (informativ, nicht Teil von `make all`)

Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, Takt 10 ns; `$readmem` aller ROM-Dateien „read
successfully“:

| Modul | LUT | FF | RAMB18 | DSP | WNS / WHS |
|---|---:|---:|---:|---:|---|
| `hnap_tx_coder` (mit `hnap_conv_enc`, CRC, Scrambler; Bitspeicher 16 K × 1) | 192 | 192 | 1 | 0 | +4,565 / +0,271 ns |
| `hnap_mapper` (mit `hnap_cellmap`; Konstellations-ROMs) | 143 | 123 | 2 | 0 | +3,057 / +0,256 ns |

ARCH §7 schätzt „Coder, Mapper, `hnap_ofdm_tx`, ROMs“ zusammen auf 1 100 LUT / 1 200 FF / 2 RAMB36; Coder + Mapper
belegen davon 335 LUT / 315 FF / 1,5 RAMB36.

## Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- Ebene A: `REF/vectors/` der 10 TX-Sätze. `ap20_prep.py` wählt aus und setzt Formate um; `s5` wird per exaktem
  Textvergleich mit `tables/const_*.txt` auf Symbolindizes zurückgerechnet (kein Konstellations-ROM im Prüfweg).
- Ebene A (Zufallsszenarien): `ap20_cref.c` ruft die liquid-Funktionen der Referenz in der Reihenfolge der HNAP-Quelle
  auf und wird in jedem Lauf gegen alle 10 C-Sätze geprüft.
- Ebene B: `model/hnap_fxp/tx.py` (Zellenwerte; Belegung nur bei Zufallsszenarien).
- Die Testbench enthält weder CRC, Scrambler, Faltungscode, Interleaver noch Konstellation; sie schreibt Ausgaben in
  Dateien, bewertet werden Exit-Codes und Dateivergleiche.

## OFFEN

1. **ROM-Dateien s20.8 (ARCH §17 W1):** der Mapper liest `tb/apm1/rom_request/const_*_s20p8.hex` über Parameter; die
   Aufnahme nach `rtl/rom/` (Generator `tools/gen_roms.py`, Prüfung AP-01) und das Eintragen ins Build-Skript sind
   AP-40/41. **[Stufe 4] erledigt** (2026-11-24): die Dateien erzeugt `tools/gen_roms.py` nach `rtl/rom/`
   (bitgleich, `tb/ap01` K12); `CROM_DIR` zeigt jetzt auf `rtl/rom/`, das Bauskript trägt `rtl/rom/*.hex` ein. Der Lauf
   im Gesamtlauf der Stufe-4-Konsolidierung: `HNAP_TB_RESULT ap20 PASS pruefungen=322`.
2. **`COMPAT.ue_no_clear` nicht umgesetzt** (ARCH §6.4: Altzellen werden nicht nachgebildet). `ul_mix` ist deshalb nur
   außerhalb der Maske (53 Zellen, 22 Symbole) gleich `s5`; AP-21/AP-22 erben die Maske.
3. **Zwei ULCTRL im selben Subframe:** `UE_ULCTRL` ist ein Register, `lat_ulctrl` ein gemeinsamer Ausgang
   (`hnap_axil_regs`). Die Referenz-MAC schreibt dieselben Bytes in jeden zugewiesenen ULCTRL-Platz
   (`H/mac/mac_ue.c:269-274`); ob die PL das abbildet (zweimal codieren aus demselben Register), entscheidet AP-22/AP-31.
   In den Vektoren kommt nur ein ULCTRL je Subframe vor.
4. **Ablaufsteuerung `hnap_tx_ctl` (AP-22):** MCS aus `lat_desc`, Parität für `src_assign`, `ue_ra_done`, Latch-Punkte
   und die Bankregel des Bitspeichers (`docs/abweichungen/ap20.md` §2, §3) sind hier nur von der Testbench nachgebildet.
5. **Abweichung von ARCH §6.4:** Bitspeicher 16 K × 1 mit zwei Datenbänken statt 8 K × 1 mit einem Datenbereich
   (Begründung und Adresskarte `docs/abweichungen/ap20.md` §2); im Konsolidierungsschritt in ARCH §6.4 nachzuziehen.
6. Synthese nur außerhalb des Kontexts, nicht platziert; kein Zusammenbau mit `hnap_ofdm_tx` (AP-21/AP-22).
