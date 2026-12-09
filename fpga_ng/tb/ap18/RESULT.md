# AP-18 Soft-Demapper `hnap_demap_soft` – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap18 all` → **Exit-Code 0** (9 Prüfgruppen K0…K8, 180 Einzelprüfungen, 0
fehlgeschlagen; Laufzeit etwa 2,5 Minuten). Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, xvlog (Vivado 2022.2),
Python 3.12.3 mit numpy 1.26.4 (nur `ap18_check.py`), gcc 13.3.0 (nur `demap_ref`).

Messwerte maschinenlesbar: `tb/ap18/build/checks.txt` (jede Einzelprüfung), `build/criteria.txt` (je Gruppe).
Festlegungen zur Schnittstelle und Abweichungen von ARCH: `docs/abweichungen/ap18.md`.

Sollwerte: Ebene B aus dem Golden-Model (`model/hnap_fxp/demap.py`, `rx_backend.py`, nur aufgerufen, nicht geändert),
Ebene C aus `ref/vectors`, `ref/vectors_ext` und dem unveränderten liquid-Demapper (`tb/apm2/demap_ref.c`, hier nach
`tb/ap18/build/` übersetzt). Das RTL teilt keinen Code mit dem Model.

## Abnahmekriterien (PLAN §3, AP-18)

| PLAN | Kriterium | Prüfgruppe | Ergebnis | Messwert |
|---|---|---|---|---|
| P1 | Ebene B exakt | K1 | **erfüllt** | 2 928 254 Zellen, 14 444 272 Softbits und alle harten Symbole bytegleich zum Model, **0** Abweichungen (Aufschlüsselung unten) |
| P2a | Ebene C, `r1 → r2`, `b1 → b2`: QPSK exakt, QAM `\|Δ\| ≤ 1` | K2 `basis_r2_b2_maskiert`, `inject_ohne_maske` | **erfüllt** | Basis, an allen von der Referenz geschriebenen Positionen: 230 Kanäle; QPSK 98 136 Softbits, max \|Δ\| = 0; QAM16 48 192, max 1 (1161 ≠); QAM64 75 372, max 1 (1085 ≠); QAM256 185 104, max 1 (4136 ≠). Gegen `inj_*` ohne Maske über die volle Länge (Eingang 10/10 bytegleich zur Basis): QPSK 98 344, max 0; QAM16 48 288, max 1; QAM64 75 496, max 1; QAM256 185 472, max 1 |
| P2b | Ebene C, Demapper-Vektoren aus AP-H1: QAM `\|Δ\| ≤ 1` | K2 `demapper_vektoren_*` | **erfüllt** | je 400 000 Punkte; bei gleicher harter Entscheidung max \|Δ\| = 1 (QAM16 7573 von 1 599 880 ≠, QAM64 17 161 von 2 399 658, QAM256 34 940 von 3 199 120); 30 / 57 / 110 Punkte mit anderer harter Entscheidung, alle als Schwellen-Fall der Eingangsquantisierung nachgewiesen, auch dort max \|Δ\| = 1 |
| P2c | Ebene C, Demapper-Vektoren aus AP-H1: **QPSK exakt** | K2 `demapper_vektoren_qpsk` | **wörtlich nicht erfüllt** (nicht erreichbar, Befund B1) | gegen die Referenz mit **unquantisiertem Float-Eingang**: 1802 von 799 988 Softbits (0,225 %) weichen um 1 ab, 6 Punkte mit anderer harter Entscheidung (Schwellen-Fälle). Bei **identischem Eingang** (liquid auf dieselben s16.13-Zellen): 400 000 + 231 342 Zellen, **0** Abweichungen, harte Entscheidung immer gleich |
| P3 | `last_cell_erasure` = 1 reproduziert die 127 an MCS 0: 1006–1007, MCS 4: 3018–3023, MCS 5: 3012–3015, MCS 6: 4024–4031 | K3 | **erfüllt** | Basis: MCS 0 83 Kanäle / 166 Positionen, MCS 4 12 / 72, MCS 5 13 / 52, MCS 6 46 / 368 – alle = 127; ohne `job_lce` sind dieselben Positionen in allen 658 Fällen ≠ 127 (echt demoduliert); 407 112 übrige Softbits in beiden Läufen gleich. Übrige Kanäle (MCS 1…3, DLCTRL, ULCTRL): 182 Positionen ab `W`, alle 127. Sätze mit Kanal: 20 / 48 / 36 / 336 Positionen, alle 127. Die Referenz (`inj_*`) trägt an denselben 796 Positionen 127 (K2) |
| P4 | ≤ 24 Takte je Zelle | K4 | **erfüllt** | Periode Annahme → Annahme bei lückenloser Zufuhr (min = max über 2 928 254 Zellen): QPSK **4**, 16-QAM **16**, 64-QAM **18**, 256-QAM **20** Takte; Latenz Annahme → `cell_ready` in den Läufen mit Lücken gleich groß |

### Aufschlüsselung K1 (Ebene B, je Lauf Softbits und harte Symbole per `cmp` gegen die Model-Dateien)

| Lauf | Inhalt | Aufträge | Zellen | Softbits |
|---|---|---:|---:|---:|
| `chan_c1` | alle Kanäle von `dl_mix`, `dl_mcs0…6`, `loop_mcs0`, `loop_mcs6` (Datenslots, DLCTRL, Sync-Info, ULCTRL), Vergleichsmodus | 230 | 97 191 | 407 952 |
| `chan_c0` | dieselben, ohne Vergleichsmodus | 230 | 97 191 | 407 952 |
| `chx_c1`, `chx_c0` | `dlch_mix` (Verzögerung, CFO, Rauschen), `loop_mcs6_ch`; mit / ohne Vergleichsmodus | 2 × 114 | 2 × 47 499 | 2 × 272 320 |
| `dem_<mod>` | je 400 000 Zellen aus `vectors_ext/demap`, auf s16.13 quantisiert | 196 / 391 / 587 / 782 | 4 × 400 000 | 0,8 / 1,6 / 2,4 / 3,2 Mio. |
| `rand_<mod>` | 100 000 Zufallszellen über den vollen s16-Bereich, Durchlauf aller 65 536 Werte je Achse, Zellen um jede Entscheidungsschwelle (±2) | 113 / 226 / 341 / 461 | 231 342 / 231 342 / 232 262 / 236 022 | 462 684 / 925 368 / 1 393 572 / 1 888 176 |
| `edge` | 46 Softbuf-Längen 1…4096 (auch nicht durch `bps` teilbar) × 4 Modulationen × `job_lce` 0/1 | 368 | 107 906 | 413 928 |

### Weitere Prüfgruppen (gehen in den Exit-Code ein)

| Gruppe | Inhalt | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Prüfsummen `ref/vectors`, `ref/vectors_ext`; HNAP-Arbeitsbaum unverändert | **erfüllt** | beide `sha256sum -c` Exit 0; `git status --short` leer |
| K2 (Zusatz) | liquid bei identischem Eingang über den vollen Bereich (`rand_*`); Sätze mit Kanal gegen ihre `r2`/`b2` | **erfüllt** | harte Entscheidung 0 abweichend in 930 968 Zellen (231 342 + 231 342 + 232 262 + 236 022); QPSK 0 von 462 684 ≠; QAM16 46 von 925 368 ≠, QAM64 118 von 1 393 572, QAM256 449 von 1 888 176, jeweils max \|Δ\| = 1. `dlch_mix`/`loop_mcs6_ch`: 114 Kanäle, max \|Δ\| = 1 (QPSK 1 von 19 208 ≠ – Float-Eingang, B1), 528 Positionen ab `W` = 127 |
| K5 | Zugriffsraster: lückenlos / Zufallslücken 0…3 Takte / Lücken bis 63 Takte, Pausen zwischen Aufträgen und Störpulse auf `job_start` während `busy` | **erfüllt** | Ausgabedateien in allen Rastern bytegleich (`chan_c1`, `chan_c0`, `edge` in 3 Rastern, `rand_*` in 2); iverilog (`dl_mix` lückenlos, `edge_s` mit Lücken; mit `hnap_tb_cmp` in der Simulation) = Verilator = Model, gleiche Taktzahlen |
| K6 | Konstanten im RTL (`f_th`, `f_lvl`, `f_lsq`) gegen `tb/apm2/rom_request/demap_{th,lvl}_<M>.hex` | **erfüllt** | 45 Schwellen, 48 Stufenwerte, 48 Quadrate, 0 Abweichungen; Funktionsblock im RTL bytegleich zur Ausgabe von `gen_consts.py verilog` |
| K7 | Negativproben | **erfüllt** | 22 RTL-Mutationen (19 im Datenvergleich, 3 im Konstantenvergleich) und ein verfälschtes Nachbar-ROM (256-QAM, Zeile Symbol 1) alle erkannt; Rückprobe mit unverändertem RTL besteht; 8 Proben mit verfälschten Daten (QPSK +1, QAM +3, 127 → 126 an Position 1006, `job_lce` = 0 statt 1, liquid-Vergleich +1, Sollwert +1 in `hnap_tb_cmp`, Budgetgrenze 19) schlagen an |
| K8 | drei Werkzeugstufen | **erfüllt** | `rtl/hnap_demap_soft.v` (ohne `--tb`), `tb_ap18.v`, `tb_ap18_const.v`: je iverilog, verilator, xvlog OK |

Die Regeln aus PLAN §1: Regel 5 (Strobe-Vertrag) ist nicht unmittelbar anwendbar – das Modul hat kein `smp_stb`, es läuft
über `valid`/`ready`; an ihre Stelle tritt K5 (drei Zufuhrraster, identische Ausgaben). Regel 6 (Budget): die Testbench
bricht ab, wenn eine Zelle mehr als 24 Takte braucht; ein OFDM-Symbol mit 40 Zellen kostet höchstens 800 Takte
(256-QAM) gegenüber 8704 Takten je Symbol bei 128 Takten je Abtastwert.

## Befunde

**B1 – „QPSK exakt“ gegen die Demapper-Vektoren mit Float-Eingang ist nicht erreichbar.** Der Eingang des Moduls ist
nach ARCH §6.1 s16.13. Die Referenz hat für `dem_qpsk_llr.txt` den unquantisierten Float gesehen; die Rundung auf s16.13
verschiebt ein nicht gesättigtes Softbit um bis zu 0,011 LSB und damit in 0,225 % der Fälle über eine Ganzzahlgrenze
(gleiches Ergebnis wie AP-M2, K9/B3). Das RTL ist bei identischem Eingang exakt gleich der Bibliothek (631 342 Zellen,
darunter jeder der 65 536 Werte beider Komponenten) und gegen `r1 → r2` / `b1 → b2` exakt. Das Kriterium wurde nicht
umformuliert; es steht oben als wörtlich nicht erfüllt.

**B2 – Basisvektoren tragen an den ungeschriebenen Positionen nicht überall 127** (AP-M2 B1): in `ref/vectors` sind es
616 von 796 Werten. Der Vergleich gegen die Basis läuft deshalb an den geschriebenen Positionen, der Vergleich über die
volle Länge gegen `inj_*` (dort 796 von 796 = 127, Zellen bytegleich zur Basis).

**B3 – Ressourcen über der Schätzung in ARCH §7.** Eine Synthese außerhalb von `make all` (Vivado 2022.2,
`synth_design -mode out_of_context`, xc7z020clg400-1, 10 ns) ergibt für das Modul allein 1707 LUT, 1242 FF, 3 DSP48E1,
2 RAMB18, WNS +1,5 ns (Schätzung nach Synthese, ohne Platzierung). ARCH §7 nennt für Demapper **und** Softbuf zusammen
1000 LUT / 1000 FF / 3 DSP / 3 BRAM. Die 16 dmin-Register zu 46 bit mit ihren Vergleichern und die Softbit-Stufe
(60 bit) machen den Großteil aus. Nicht optimiert, weil der Zeitplan mit 20 statt 24 Takten Luft lässt und kein
Kriterium daran hängt; denkbar wäre, die dmin-Fortschreibung über mehrere Takte zu verteilen (nicht untersucht).

**B4 – Eine nicht nachweisbare Mutation.** „`<`“ → „`<=`“ beim Nachbar-Minimum ändert die Ausgabe nicht (bei
Gleichstand wird derselbe Wert geschrieben); sie steht deshalb nicht in der Mutationsliste.

## Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_demap_soft.v` | Soft-Demapper, Verilog-2001; Konstanten als Funktionen, Nachbar-ROM aus `rtl/rom/softtab_{16,64,256}.hex` (AP-01, unverändert) |
| `tb/ap18/tb_ap18.v` | Testbench: Auftragsliste, drei Zufuhrraster, Protokoll- und Budgetprüfung, Ausgabe in Dateien, `hnap_tb_cmp` (iverilog) |
| `tb/ap18/tb_ap18_const.v` | Konstantenvergleich über hierarchische Funktionsaufrufe |
| `tb/ap18/ap18_prep.py` | Stimulus und Sollwerte der Ebene B aus dem Golden-Model |
| `tb/ap18/ap18_check.py` | Ebene C gegen die C-Vektoren und liquid, Positionen des Vergleichsmodus |
| `tb/ap18/gen_consts.py` | Konstanten aus `demap.py` als Verilog-Funktionen bzw. Sollwertdateien |
| `tb/ap18/ap18_mut.py`, `ap18_rpt.py` | Mutationen; Auswertung der Taktzahlen, Hilfen für Negativproben |
| `tb/ap18/run_ap18.sh`, `Makefile` | Ablauf, Ziel `all` |
| `docs/abweichungen/ap18.md` | Schnittstelle, Zeitverhalten, Abweichungen von ARCH |

Fremde Dateien wurden nur gelesen. `tb/apm2/rom_request/*.hex` ist nicht nach `rtl/rom/` übernommen worden: die 141
Konstanten stehen im RTL selbst, ein Eintrag in `tools/gen_roms.py` (AP-01) ist nicht nötig.

## OFFEN

1. **P2c / B1:** „QPSK exakt“ gegen `vectors_ext/demap` ist mit s16.13-Eingang nicht erreichbar. Entweder das Kriterium
   im PLAN auf „bei identischem Eingang exakt“ präzisieren (so geprüft) oder Demapper-Vektoren mit bereits
   quantisiertem Eingang in AP-H1 nachziehen.
2. **RACH:** keine Referenzzellen (`b1` enthält das RA-Symbol nicht, AP-M2 B5); der Weg ist derselbe wie Sync-Info
   (QPSK, 64 Softbits, `job_lce` = 0) und nur so geprüft.
3. **`job_lce` bildet der Aufrufer** (AP-23): `COMPAT.last_cell_erasure` UND Kanal ≠ Sync-Info/RACH. Im
   Vergleichsmodus nimmt das Modul die letzte Zelle trotzdem ab; AP-23 muss sie also nicht selbst verwerfen.
4. **Ressourcen (B3):** über der Schätzung; Entscheidung über eine Optimierung bei AP-31/Integration.
5. **Zeitverhalten nach Platzierung** ist nicht gemessen (nur Syntheseschätzung, B3).
