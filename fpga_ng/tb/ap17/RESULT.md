# AP-17 Block-Viterbi `hnap_viterbi27` – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap17 all` → **Exit-Code 0**, letzte Zeile
`HNAP_TB_RESULT ap17 PASS checks=84 failed=0` (Laufzeit 2,7 min allein, 3,4 min neben einer Synthese; 24 Kerne).
Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2, Python 3 (nur Standardbibliothek), `cc`.

Messwerte je Einzelprüfung: `tb/ap17/build/checks.txt`; Zusammenfassung: `build/criteria.txt`; Taktzahlen je
Blockgröße: `build/cycles.txt`; Werkzeugausgaben: `build/log/`, je Simulation `build/sim/<lauf>.{sum,rpt,log,out.hex}`.
Präzisierungen zu ARCH: `docs/abweichungen/ap17.md`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_viterbi27.v` | Block-Viterbi K = 7 mit Depunktierung, Parameter `P` (1, 2, 4, 8, 16, 32 Butterflies je Takt) und `DEPTH` (Entscheidungs-RAM, Vorgabe 2304) |
| `tb/ap17/tb_ap17.v` | Testbench: Softbit-Leseport mit einstellbarer/zufälliger Latenz, Gegendruck, Pausen; Bytevergleich, Protokollprüfungen, Taktmessung |
| `tb/ap17/run_ap17.py`, `Makefile` | Ablauf (Prüfsummen, Lint, `vec2hex`, Kompilate, Simulationen parallel, Mutanten, Auswertung) |
| `tb/ap17/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (`make synth`, nicht Teil von `all`) |
| `docs/abweichungen/ap17.md` | Schnittstelle, Aufbau, Präzisierungen |

## Abnahmekriterium (PLAN §3, AP-17)

„Ebene A bytegleich: alle `r3`/`b3`-Datensätze und ≥ 2000 gestörte Blöcke je Blockgröße (7 Daten- + 2
Steuergrößen); für `P` ∈ {4, 8, 32}; MCS 5 mit `P = 8` ≤ 12 000 Takte“ – in Teilkriterien:

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K2 | alle `r3 → r4`- und `b3 → b4`-Datensätze bytegleich, `P` = 4, 8, 32 | **erfüllt** | je `P`: 25 Sätze (10 aus `ref/vectors`: `dl_mcs0…6`, `dl_mix`, `loop_mcs0`, `loop_mcs6`; 15 aus `ref/vectors_ext`: `inj_dl_*`, `inj_bs_loop_*`, `dlch_mix`, `loop_*_ext/_ta/_ch`), 768 Datensätze, 90 510 Bytes, **0 Abweichungen**; Ausgangsdatei nach `vec2hex.py --reverse` bytegleich (`cmp`) zu `r4_dec_bytes.txt` / `b4_bs_dec_bytes.txt` in 25 von 25 Sätzen. Blockgrößen darin (dec_len: Anzahl): 3: 68, 6: 59, 62: 314, 93: 29, 125: 32, 187: 32, 188: 32, 251: 167, 282: 35 |
| K3 | ≥ 2000 gestörte Blöcke je Blockgröße (MCS 0…6, Steuerkanal 3 und 6 Byte), `P` = 4, 8, 32 | **erfüllt** | `ref/vectors_ext/vitstress` (AP-H1, Sollbytes = `fec_decode_soft` der C-Referenz): je `P` und Größe 2000 Blöcke; 124 000 / 186 000 / 250 000 / 374 000 / 376 000 / 564 000 / 502 000 / 6 000 / 12 000 Bytes, zusammen 2 394 000 Bytes je `P`, **0 Abweichungen** in allen 27 Läufen; Ausgangsdatei jeweils bytegleich zu `vit_*_out_bytes.txt`. Laut `vitstress/summary.txt` haben 1119…1917 der 2000 Blöcke je Größe Restbitfehler (die Blöcke sind also wirklich gestört) |
| K4 | MCS 5 mit `P = 8` ≤ 12 000 Takte | **erfüllt** | **11 593 Takte** (Job-Übernahme bis `out_last`, Softbit-Latenz 2 Takte = ROM + RAM, `out_ready` = 1); konstant über 2035 Blöcke. Latenz 1 / 3 / 4: 11 592 / 11 594 / 11 595 |

Zusätzlich geprüft (nicht wörtlich im PLAN, aber aus PLAN §1 bzw. zur Absicherung):

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Prüfsummen der Vektoren (PLAN §1 Regel 7) | erfüllt | `sha256sum -c` in `ref/vectors` und `ref/vectors_ext`: Exit-Code 0 |
| K1 | Vektorumsetzung konsistent | erfüllt | 43 Sätze umgesetzt; je Satz Datensatzzahl Ein = Aus und Σ `dec_len` = Zahl der Sollbytes |
| K5 | Ergebnis unabhängig von Softbit-Latenz, Gegendruck, Pausen | erfüllt | alle 34 Sätze (25 + 9 Stress) je `P` = 4, 8, 32 nochmals mit zufälliger Latenz 1…4 je Softbit, `out_ready` zufällig (75 %), 0…7 Takte Pause zwischen Jobs: 18 768 Blöcke, 2 484 510 Bytes je `P`, 0 Abweichungen, Ausgabe bytegleich zum Regelfall (34/34); 0 Protokollfehler (Ausgang stabil ohne `out_ready`, `out_last` an der richtigen Stelle, `busy` = ¬`job_ready`, nie mehr als 8 Softbit-Anforderungen offen) |
| K6 | Softbit-Zugriffe wie das Model (Ebene B) | erfüllt | 112 608 Blöcke: Indizes lückenlos aufsteigend ab 0, Anzahl = `viterbi.n_soft_used()` (r = 1/2: 2·(8n+6), die letzten 4 Softbits des Blocks werden nicht gelesen; r = 3/4: alle), nie ein Zugriff hinter dem Datensatz; 0 Abweichungen |
| K7 | Negativproben scheitern | erfüllt | 9 RTL-Mutanten (Lücke 128 statt 127; Startmetrik 0; Vergleich vorzeichenlos statt `(int8) > 0`; `≥` statt `>`; Zweigmetrik ohne `+1`; Punktierspalten vertauscht; Polynome vertauscht; Chainback-Bitindex; `16 − metric` statt `15 − metric`) – alle erkannt (5 682 … 182 054 abweichende Bytes); 1 verfälschtes Sollbyte → 1 Abweichung; 60 invertierte Softbits → 6 abweichende Bytes; fehlender Datensatz → FAIL über die Bytezahl |
| K8 | drei Werkzeugstufen (PLAN §1 Regel 4) | erfüllt | `tools/lint.sh -t hnap_viterbi27 rtl/hnap_viterbi27.v` (ohne `--tb`) und `--tb -t tb_ap17 …`: je `iverilog=OK verilator=OK xvlog=OK`; RTL zusätzlich mit `P` = 1, 2, 4, 16, 32: `iverilog -g2001 -Wall` ohne Meldung, `verilator --lint-only -Wall` ohne Warnung |
| K9 | Zusatz | erfüllt | (a) `P` = 1, 2, 16 auf `dl_mix`, Stress `ctrl3`, `ctrl6`, `mcs1`: 12 Läufe, 18 228 Blöcke, 0 Abweichungen. (b) Icarus Verilog statt Verilator: alle 10 Basissätze mit `P = 8`, `dl_mix` mit `P` = 4 und 32, `dl_mcs5` mit Zufallslatenz/Gegendruck: 14 Läufe, 0 Abweichungen, Taktzahlen je Block identisch zu Verilator (10/10 Sätze). (c) Ebene B: 9 × 500 weitere Stressblöcke aus `model/c/vit_ref gen` (Seed 20261123), `P = 8`: 4500 Blöcke, 598 500 Bytes, 0 Abweichungen |

Alle Sollbytes der Ebene A stammen aus den Vektordateien der C-Referenz. `run_ap17.py` rechnet keinen Sollwert;
aus dem Golden-Model kommt nur die erwartete Zahl gelesener Softbits (K6) und K9 (c).

Simulator: die Massenläufe laufen als Verilator-Kompilat derselben Testbench (`--binary --timing`); Icarus
schafft etwa 15 000 Takte/s (K9 b deckt die Basissätze damit ab).

## Gemessene Taktzahlen je Block (Latenz 2, `out_ready` = 1)

| Block | Schritte | P = 4 | P = 8 | P = 32 |
|---|---:|---:|---:|---:|
| Steuerkanal 3 Byte (r = 1/2) | 30 | 274 | 154 | 93 |
| DLCTRL 6 Byte (r = 1/2) | 54 | 493 | 277 | 168 |
| MCS 0 (62 Byte, r = 1/2) | 502 | 4 581 | 2 573 | 1 568 |
| MCS 1 (93 Byte, r = 3/4) | 750 | 6 844 | 3 844 | 1 843 |
| MCS 2 (125 Byte, r = 1/2) | 1 006 | 9 180 | 5 156 | 3 143 |
| MCS 3 (187 Byte, r = 3/4) | 1 502 | 13 706 | 7 698 | 3 692 |
| MCS 4 (188 Byte, r = 1/2) | 1 510 | 13 779 | 7 739 | 4 718 |
| MCS 5 (282 Byte, r = 3/4) | 2 262 | 20 641 | **11 593** | 5 560 |
| MCS 6 (251 Byte, r = 1/2) | 2 014 | 18 378 | 10 322 | 6 293 |

Formel (passt auf alle Zeilen): `n_steps · max(32/P, s) + 8n + n + c`, `s` = Softbits je Schritt (2 bzw. 4/3),
`c` ≈ 7 + Latenz. Bei `P = 32` begrenzt der Softbit-Leseport (ein Softbit je Takt). Weitere `P`: `build/cycles.txt`.
ARCH §6.6 nennt für MCS 5 „≈ 11 500 Takte“; gemessen 11 593 (9 048 ACS + 2 256 Chainback + 282 Ausgabe + 7).

## Informativ: Out-of-context-Synthese (`make synth`, xc7z020clg400-1, 10 ns, kein Abnahmekriterium)

| P | LUT | FF | RAMB36 | RAMB18 | WNS (Schätzung nach Synthese) |
|---:|---:|---:|---:|---:|---:|
| 4 | 1 108 | 1 226 | 5 | 1 | 2,27 ns |
| 8 | 1 308 | 1 137 | 5 | 1 | 2,23 ns |
| 32 | 1 951 | 655 | 5 | 1 | 3,64 ns |

ARCH §7 schätzt für `P = 8` 1 300 LUT / 1 000 FF / 5 BRAM. Die 5 RAMB36 sind das Entscheidungs-RAM (2048 × 64 +
256 × 64; als ein Feld 2304 × 64 baut Vivado 7 RAMB36 + 1 RAMB18), das RAMB18 der Bytepuffer 512 × 8.

## PLAN §1 Regel 5 (Strobe-Vertrag) und Regel 6 (Budget)

`hnap_viterbi27` hat keinen `smp_stb`-Eingang (blockweise, läuft mit `clk` frei durch); der Doppellauf 128 /
390-391 ist deshalb nicht anwendbar. An seine Stelle tritt K5 (beliebige Latenz/Gegendruck, identische Ausgabe).
Budget: MCS 5 braucht 11 593 Takte ≈ 116 µs bei 100 MHz; der nächste Slot endet 15 Symbole (3,98 ms) später.

## OFFEN

1. Das Zusammenspiel mit `hnap_ilv_rom` und `hnap_softbuf` (`softbuf[tab[i]]`) ist hier nur über die Schnittstelle
   abgedeckt: die Testbench liefert Softbit `i` der bereits deinterleavten Dateien `r3`/`b3` mit Latenz 1…4. Die
   Kette `r2 → r4` über das echte ROM gehört zu AP-23.
2. `job_nsteps` wird nicht geprüft: Werte, die nicht `8n + 6` mit `n ≥ 1` sind oder `DEPTH` überschreiten, ergeben
   undefiniertes Verhalten (der Integrator erzeugt sie aus der MCS-Tabelle). Kein Abbruch eines laufenden Jobs außer `rst`.
3. Zeitabschätzung nur nach Synthese (out of context), nicht nach Place & Route.
4. Der Parallellauf gegen libfec-NEON auf dem Zynq (ARCH R9, FEC-Job) ist Sache von AP-2x/Inbetriebnahme; hier ist
   die Arithmetik gegen die x86-Referenz (SSE2-Pfad der Vektoren) belegt.
