# AP-13 – Protokoll (`hnap_symtab`, `hnap_cellmap`)

Stand: 2026-11-23. Aufruf: `make -C tb/ap13 all` (auch über `tb/run_all.sh ap13`), Laufzeit etwa 75 s.
Ergebnis des letzten Laufs: **Exit-Code 0**, 239 Einzelprüfungen, 0 fehlgeschlagen (`build/checks.txt`,
`build/criteria.txt`). Bewertet werden nur Exit-Codes und Dateivergleiche.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_symtab.v` | ladbare Symboltyp-Tabelle 4 × 64 × 12 bit, Vorgabe `rtl/rom/symtab_v1.hex`; zwei Nachschlage-Ports (TX/RX), Fensterbus-Port für SYMTAB (0x01000) |
| `rtl/hnap_cellmap.v` | Zellenraster, kombinatorisch: Eintrag + Bin → Klasse (NULL/PILOT/DATA/PRÄAMBEL), Trägertyp, `pilot_idx`, `ndata` |
| `tb/ap13/tb_ap13.v` | Belegung gegen `s5_map_freq`/`s6_ifft_in` |
| `tb/ap13/tb_ap13_grid.v` | Zellenfolge, Platzzahlen, `data_bin_order`, `pilot_bin_order`, Präambel-Bins, Soll-Tabelle |
| `tb/ap13/tb_ap13_rw.v` | Schreiben/Rücklesen über den Fensterbus, Nachschlagen auf beiden Ports |
| `tb/ap13/tb_ap13_axi.v` | Schreiben/Rücklesen über `axil_bfm` → `hnap_axil_regs` → `hnap_symtab` |
| `tb/ap13/ap13_prep.py`, `corrupt.py`, `mut_ap13.py`, `run_ap13.sh`, `Makefile` | Sollwert-Umsetzung, Negativproben, Mutationstest, Ablauf |
| `docs/abweichungen/ap13.md` | Schnittstellen und Festlegungen über ARCH hinaus |

Fremde Dateien (`rtl/rom/*`, `tb/common/*`, `tools/*`, `rtl/hnap_axil_regs.v` …) wurden nur gelesen.
`HNAP4PlutoSDR`: `git status --short` leer.

## Harte Abnahmekriterien (PLAN §3, AP-13)

| Nr. | Kriterium | Messwert | Ergebnis |
|---|---|---|---|
| K1 | Ebene A: Belegung je (Richtung, sf, sym, Bin) identisch zu `s5`/`s6` für `dl_mix`, `ul_mix`, `ul_rach` | `dl_mix`: 65 536 Bins (16 Subframes), 0 Abweichungen (`s5` 32 151, `s6` 36 151 belegte Bins). `ul_mix`: 65 536 Bins, 0 Abweichungen (`s5` 29 359, `s6` 32 639) – **mit** dem Altzellen-Modell der Testbench, siehe unten. `ul_rach`: 4 096 Bins, 0 Abweichungen (`s5` 32, `s6` 120). Jeder Satz über den Sende- und über den Empfangsport (`role_ue` passend), Ausgaben identisch | **erfüllt** (Einschränkung `ul_mix` siehe „Altzellen“) |
| K2 | DL-Slot 512 Plätze, UL-Slot 504 (D09 §10 Nr. 1, 2); Tabellen `data_bin_order`, `pilot_bin_order`, `cell_order_{dl,ul}_slot0` | Zellenfolge (sym, Bin, pilot, first/last) für alle Slots aller vier Tabellen: 7 112 Zellen, 0 Abweichungen. Platzzahl: 7 Slots × 512 (DL, DL-SF0), 7 × 504 (UL, UL-SF0), Slot 3 der beiden Subframe-0-Tabellen 0. `data_bin_order` 64 Bins, `pilot_bin_order` 8 Bins, Präambel-Bins 192 (S0 20, S1 40 belegt): je 0 Abweichungen | **erfüllt** |
| K3 | Schreiben/Rücklesen der Tabelle | Fensterbus: 518 Schreib-, 1 292 Lesezugriffe, 0 Abweichungen (Vorgabe = `symtab_v1.hex`; Muster über alle 12 Bits; WSTRB in allen 16 Kombinationen; Worte ≥ 256 lesen 0 und verändern nichts; Inhalt bleibt über `rst`). Nachschlagen 4 × 1 024 (role × sf × sym, beide Ports), 0 Abweichungen. AXI über `hnap_axil_regs`: 513 gelesene Worte, 0 Abweichungen, alle Antworten OKAY | **erfüllt** |

## Regeln aus PLAN §1

| Nr. | Regel | Messwert | Ergebnis |
|---|---|---|---|
| K0 | Regel 7: Prüfsummen der Vektoren | `sha256sum -c` Exit-Code 0 | erfüllt |
| K4 | Regel 5/6: beide Strobe-Raster, Budget | je Satz und Port: Ausgaben bei 128 fest und 390/391 bytegleich; ein Symbol (Nachschlagen + 64 Bins) braucht 66 Takte (Budget 128). Die Module selbst haben keinen `smp_stb`-Eingang | erfüllt |
| K5 | Regel 4: drei Werkzeugstufen | `hnap_symtab.v`, `hnap_cellmap.v` (volles `-Wall`) und die vier Testbenches (`--tb`): iverilog, verilator, xvlog je OK | erfüllt |
| K6 | Regel 3: Testbench erkennt Fehler | 15 Negativproben (gekippte/gekürzte Solldateien aller Ströme, Zellenzahl 503 statt 504, falsche Richtung, fehlender Kanal): alle Exit-Code ≠ 0; N01 meldet genau einen Fehler an Wort 4 711 | erfüllt |
| M | Mutationstest (nicht im PLAN, wie AP-01) | 35 Mutationen des RTL (19 `hnap_cellmap`, 16 `hnap_symtab`), 35 erkannt; das unveränderte RTL besteht alle Läufe. 33 erkennt ein Ebene-A-Lauf bzw. der Schreib-/Rücklesetest, 2 nur die Zusatz-Soll-Tabelle (`c08` NUR_PILOT ohne pilot-Bit, `c17` PTT_MARK als Pilot-Symbol – beides Fälle, die in keinem Vektor gesendet werden) | erfüllt |

## Altzellen in `ul_mix` (K7) – Einschränkung zu K1

`s5`/`s6` von `ul_mix` enthalten **53 belegte Bins**, die nicht aus der aktuellen Zuweisung stammen: das UE löscht
`txdata_f` nicht (D09 §10 Nr. 13), hinter dem Ende eines kürzeren Slots (MCS 1, 3, 5) stehen Zellen aus dem Subframe
gleicher Parität zuvor. Tabelle und Raster können das nicht wissen. Die Testbench bildet es nach (Merker je Parität,
Symbol, Bin) und erreicht damit 0 Abweichungen; ohne das Modell weichen genau diese 53 Bins ab (gemessen: 53 von 65 536,
erstes bei Wort 9 084 = sf 2, sym 13, Bin 60; das Modell nutzt 53 Altzellen). Alle 53 liegen auf DATA-Plätzen des
Rasters. `dl_mix` und `ul_rach` brauchen das Modell nicht.

Folge für spätere Pakete: ARCH §6.4 legt fest, dass die PL Altzellen **nicht** sendet. AP-20/AP-22 werden an diesen 53
Bins von `s5`/`s6` (und damit `s7`) des Satzes `ul_mix` abweichen.

## Zusatz (Z, nicht im PLAN verlangt)

- `dl_mcs0` … `dl_mcs6` (je 2 Subframes, 8 192 Bins) wie K1: je 0 Abweichungen, beide Ports, beide Strobe-Raster.
- Vollständige Soll-Tabelle von `hnap_cellmap` (16 Typen × pilot × Restbits × 64 Bins = 4 096 Worte
  `{cls, sc_type, pilot_idx, ndata}`): 0 Abweichungen. Die Soll-Tabelle rechnet `ap13_prep.py truth` aus
  `subcarrier_alloc` in `tables/cfg.txt`, `pilot_bin_order.txt`, `S0_freq`/`S1_freq` und der Bedingung aus
  `H/phy/phy_common.c:156-157`; sie ist **nicht** Ebene A, sondern ein zweiter, unabhängig geschriebener Rechenweg.
- Synthese außerhalb des Kontexts (Vivado 2022.2, xc7z020, von Hand, nicht Teil von `make all`): `hnap_symtab` 207 LUT
  (160 als Speicher), 52 FF, 0 BRAM; `hnap_cellmap` 13 LUT; `$readmemh` aller drei Dateien „read successfully“.

## Was die Testbench über das RTL hinaus annimmt

Die Sollwerte kommen aus den C-Vektoren (`ap13_prep.py` setzt nur Formate um: Bin ≠ 0 → 1). Aus den Kopfzeilen von
`s4_modsym.txt` nimmt `tb_ap13.v` die Zellenzahl je Kanal und Subframe und leitet daraus ab, ob ein Symbol gesendet wird
(Kanal belegt; DL sendet immer, UL nur belegte Kanäle bzw. den RA-Block mit RACH). Das ist Verhalten von
`hnap_tx_ctl`/`hnap_mapper` (AP-20), hier nur als Rahmen für den Vergleich; Einzelheiten in `docs/abweichungen/ap13.md` §3.

## OFFEN

1. **Altzellen** (oben): Entscheidung liegt in ARCH §6.4, betrifft die Abnahme von AP-20/AP-22 gegen `ul_mix`.
2. **Tabelleninhalt übersteht `rst`.** Die Vorgabe gilt nur nach der FPGA-Konfiguration. Ob `hnap_top`/die Software
   nach einem Soft-Reset die Tabelle neu schreiben soll, ist nicht festgelegt.
3. **Kein Schreibschutz bei laufender Zeitbasis.** Ein Schreibzugriff während des Betriebs wirkt sofort; ARCH nennt
   keine Sperre (bei `ROLE` gibt es eine).
4. **v2.0.0-rc1** (ARCH §5.3, D10 §7): das Umladen der Tabelle ist geprüft (beliebige Muster), eine v2-Tabelle selbst
   gibt es nicht und wurde nicht geprüft. Die Trägerbelegung in `hnap_cellmap` ist fest.
5. **Fensterdekodierung** `xb_addr[15:10] == 1` steht bisher nur in `tb_ap13_axi.v`; sie gehört in `hnap_top` (AP-40).
6. **BS-Empfang im RA-Fenster** (ARCH §5.3 (d)): `hnap_symtab` liefert dort die UL-SF0-Einträge unverändert; dass sie
   nur für den Suchkontext gelten, muss `hnap_slotctl` (AP-26/AP-28) umsetzen.
7. **`loop_mcs0`/`loop_mcs6`** haben keine `s5`/`s6`-Dateien und sind hier nicht geprüft.
8. **ROM-Pfad:** die Module lesen `symtab_v1.hex`, `s0_sign.hex`, `s1_sign.hex` ohne Verzeichnis (Simulation läuft in
   `rtl/rom`). Eine projektweite Regel für ROM-Pfade gibt es noch nicht.
