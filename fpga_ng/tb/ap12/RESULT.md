# AP-12 Interleaver-ROM `hnap_ilv_rom` – Ergebnisprotokoll

Stand: 2026-11-23. Lauf: `make -C tb/ap12 all` → **Exit-Code 0**, letzte Zeile `HNAP_TB_RESULT ap12 PASS`
(279 Einzelprüfungen, 0 fehlgeschlagen; Laufzeit 1,5 min allein, 3,3 min bei gleichzeitig laufender Synthese).
Werkzeuge: Icarus Verilog 12.0, Verilator 5.020, `xvlog` aus Vivado 2022.2, Python 3 (nur Standardbibliothek).

Messwerte je Einzelprüfung: `tb/ap12/build/checks.txt`; Zusammenfassung: `tb/ap12/build/criteria.txt`;
Werkzeugausgaben: `tb/ap12/build/log/`. Abweichungen/Präzisierungen zu ARCH: `docs/abweichungen/ap12.md`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_ilv_rom.v` | ROM 16 104 × 12 bit aus `rtl/rom/ilv_tab.hex`, zwei Leseports `x_en, x_mcs[2:0], x_i[11:0] → x_tab[11:0]`, Latenz 1, Adresse `BASE[mcs] + i` |
| `tb/ap12/ap12_tx_wrap.v` | TB-Hülle „TX schreibt nach `tab[i]`“ (Bitspeicher 4096 × 1) |
| `tb/ap12/ap12_rx_wrap.v` | TB-Hülle „RX liest `tab[i]`“ (Softbit-Puffer 4096 × 8, kein zweiter Speicher) |
| `tb/ap12/tb_ap12.v` | beide Hüllen gleichzeitig an je einem Port desselben ROMs, Vergleich über `hnap_tb_cmp` |
| `tb/ap12/tb_ap12_tab.v` | vollständiger Tabellenvergleich über beide Ports |
| `tb/ap12/ap12_feed.v`, `ap12_prep.py`, `corrupt.py`, `run_ap12.sh`, `Makefile`, `expect/coverage.txt` | Stimulusquelle, Datensatzauswahl (rechnet nichts), Negativproben, Ablauf |
| `docs/abweichungen/ap12.md` | Adressierung, Ports, Testumfang |

## Abnahmekriterium (PLAN §3, AP-12)

„Ebene A: beide Richtungen 0 Abweichungen für MCS 0…6; ungerade Blocklängen (MCS 1, 3, 5: letztes Byte bleibt,
D09 §10 Nr. 9) ausdrücklich geprüft“ – in Teilkriterien zerlegt:

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | Senderichtung `s2_fecout_bits → s3_intlv_bits` (`kind = dlslot/ulslot`), 0 Abweichungen | **erfüllt** | 9 Sätze (`dl_mix`, `dl_mcs0…6`, `ul_mix`): 171 Blöcke, 389 528 Bits, 0 Abweichungen, 0 doppelt beschriebene Adressen. Je Satz Bericht `PASS n n 0 -1` mit `n` = Zeilenzahl der Sollwertdatei (unabhängig gezählt). `ul_rach`: `s3_intlv_bits.txt` hat 0 Zeilen (kein Datenslot) |
| K2 | Empfangsrichtung `r2_llr → r3_fecin_soft` (Datenslots), 0 Abweichungen | **erfüllt** | 8 Sätze (`dl_mix`, `dl_mcs0…6`): 87 Blöcke, 201 312 Softbits, 0 Abweichungen, 0 doppelt gelesene Adressen. Zusatz (nicht im PLAN): `b2_bs_llr → b3_bs_fecin_soft` aus `loop_mcs0` (69 Blöcke, 69 552 Softbits) und `loop_mcs6` (33 Blöcke, 133 056 Softbits), 0 Abweichungen |
| K3 | MCS 0…6 in beiden Richtungen | **erfüllt** | Menge der gelaufenen (Richtung, MCS, Länge) = `expect/coverage.txt` (14 Zeilen: 1008/1000/2016/2008/3024/3016/4032 je Richtung). Blöcke je MCS 0…6 in den Läufen (ul_mix zweimal gezählt): TX 36/33/34/31/33/32/32, RX 83/11/12/12/12/13/46 |
| K4 | ungerade Blocklängen (MCS 1, 3, 5): letztes Byte bleibt | **erfüllt** | In jedem Block mit ungerader MCS: `tab[i] = i` für die letzten 8 Bits (Adressmitschrift) **und** Ausgangswert = Eingangswert an diesen 8 Stellen. TX: 71 Blöcke in den 9 Sätzen (in den Läufen 96, da ul_mix zweimal), je 8 + 8 Prüfungen, 0 Fehler; RX: 36 Blöcke, 288 + 288 Prüfungen, 0 Fehler. Blockzahlen stimmen mit den Kopfzeilen der Vektoren überein. Tabelle direkt: 24 von 24 je Port. Gegenstück: bei keinem Block gerader MCS bleiben alle 8 letzten Bits am Platz (0 von 135 TX-, 153 RX-Blöcken) |
| K5 | ganze Tabelle über beide Ports gegen `tables/intlv_perm_mcs0..6.txt` | **erfüllt** | Port a (aufsteigend) und Port b (MCS 6…0, absteigend, gleichzeitig): je `PASS 16104 16104 0 -1`; je MCS Permutation von `0…len−1` (0 Werte außerhalb/doppelt); Summen der Tabellenlängen = `rtl/rom/ilv_base.hex` (7 von 7, Gesamt 16 104) |
| K6 | Ergebnis unabhängig vom Zugriffsraster; `x_tab` hält ohne `x_en` | **erfüllt** | Alle 10 Datenläufe zusätzlich mit Pseudozufallslücken und **getauschten Ports**: Ausgaben bytegleich (`cmp`). Ein Zugriff je `smp_stb`, Raster 128 fest und 390/391: ganze Tabelle sowie `dl_mcs1`, `dl_mcs2`, Ausgaben bytegleich. Halten geprüft in 16 064 / 16 063 Takten (Lücken), 2 045 089 / 2 045 084 (128) und 6 272 125 / 6 272 120 (390/391), 0 Fehler |
| K7 | Negativproben liefern Exit-Code ≠ 0 | **erfüllt** | 9 Datenproben, 3 ROM-Veränderungen, 6 RTL-Mutanten – alle erkannt, Einzelheiten unten |
| K8 | drei Werkzeugstufen | **erfüllt** | `tools/lint.sh rtl/hnap_ilv_rom.v` (ohne `--tb`), `--tb -t tb_ap12 …`, `--tb -t tb_ap12_tab …`: je `iverilog=OK verilator=OK xvlog=OK` |
| K0 | Prüfsummen der Vektoren (PLAN §1 Regel 7) | **erfüllt** | `sha256sum -c --quiet SHA256SUMS` Exit-Code 0 |

Alle Sollwerte stammen aus den C-Vektoren. Die Testbenches rechnen keine Permutation nach; `ap12_prep.py` wählt nur
Datensätze aus und kopiert Zeilen.

### Messwerte je Lauf (ohne Pausen)

| Lauf (TX-Satz + RX-Satz) | TX Blöcke / Bits | RX Blöcke / Softbits | ungerade TX / RX | Takte |
|---|---|---|---|---|
| dl_mix | 62 / 140 920 | 59 / 136 896 | 25 / 24 | 281 914 |
| dl_mcs0 | 7 / 7 056 | 4 / 4 032 | 0 / 0 | 14 130 |
| dl_mcs1 | 7 / 7 000 | 4 / 4 000 | 7 / 4 | 14 018 |
| dl_mcs2 | 7 / 14 112 | 4 / 8 064 | 0 / 0 | 28 242 |
| dl_mcs3 | 7 / 14 056 | 4 / 8 032 | 7 / 4 | 28 130 |
| dl_mcs4 | 7 / 21 168 | 4 / 12 096 | 0 / 0 | 42 354 |
| dl_mcs5 | 7 / 21 112 | 4 / 12 064 | 7 / 4 | 42 242 |
| dl_mcs6 | 7 / 28 224 | 4 / 16 128 | 0 / 0 | 56 466 |
| ul_mix + loop_mcs0 | 60 / 135 880 | 69 / 69 552 | 25 / 0 | 271 832 |
| ul_mix + loop_mcs6 | 60 / 135 880 | 33 / 133 056 | 25 / 0 | 271 832 |

`ul_mix` hat keinen Empfangsvektor; die Senderichtung läuft deshalb zusammen mit dem BS-Empfang der `loop`-Sätze
(und damit zweimal). Sender und Empfänger arbeiten in jedem Lauf gleichzeitig auf verschiedenen Ports, in `dl_mix`,
`ul_mix + loop_*` mit verschiedenen MCS.

Budget (PLAN §1 Regel 6): das ROM hat keine FIFO und keinen Zustand; Latenz genau 1 Takt (von den Hüllen fest
vorausgesetzt, von K5/K6 geprüft). Ein Zugriff je Takt und Port möglich. Strobe-Läufe: Tabelle 2 061 220 Takte
(128) bzw. 6 288 256 (390/391); `dl_mcs1` 1 023 906 / 3 123 642; `dl_mcs2` 2 064 290 / 6 297 626.

### K7 im Einzelnen

| Probe | Veränderung | Wirkung |
|---|---|---|
| N1 | TX-Stimulusbit 100 von `dl_mcs1` gekippt | Exit 1; 1 Abweichung bei Ausgangsbit 932 |
| N2 | TX-Sollbit 999 gekippt | Exit 1; Bericht `FAIL 7000 7000 1 999` |
| N3 | RX-Stimulus-Softbit 2500 verändert | Exit 1; 1 Abweichung bei Index 2756 |
| N4 | RX-Sollwert 3999 verändert | Exit 1; Bericht `FAIL 4000 4000 1 3999` |
| N5 | TX mit Tabelle der MCS 3 statt 1 | Exit 1 |
| N6 | RX mit Tabelle der MCS 0 statt 1 | Exit 1 (Adressen doppelt gelesen) |
| N7 | TX-Sollwertdatei um ein Wort gekürzt | Exit 1 (`n_exp=6999 n_cmp=7000`) |
| N8 | `ap12_prep.py rx` mit dem Sendesatz `dl_mcs3` | Exit ≠ 0 (MCS passt nicht zum gesendeten Slot) |
| N9 | falsche Tabellenrichtung: `s2` durch die Empfangshülle (`out[i] = in[tab[i]]`) gegen `s3` | Exit 1; 2906 von 7000 Bits falsch – bestätigt ARCH §1.3 Nr. 1 |
| R1 | ROM-Wort 2007 (MCS 1, `i = 999`): 999 → 998 | Tabellen-TB und Daten-TB (`dl_mcs1`) Exit 1 |
| R2 | ROM-Worte 9066/9067 (MCS 5) vertauscht | Tabellen-TB Exit 1 (je Port 2 Abweichungen) |
| R3 | ROM-Worte 6030/6031 (letzte zwei der MCS 3) vertauscht | Tabellen-TB Exit 1 („letztes Byte bleibt nicht“) |
| M1 | RTL: Port b benutzt `a_mcs` | Tabellen-TB Exit 1 |
| M2 / M5 | RTL: Port a / b ohne Lesefreigabe | Tabellen-TB (Lücken) Exit 1 („ändert sich ohne x_en“) |
| M3 / M6 | RTL: Basisadresse MCS 3 = 4032 / MCS 6 = 12064 | Tabellen-TB Exit 1 |
| M4 | RTL: Port b liest mit der Adresse von Port a | Tabellen-TB Exit 1 |

Bei jedem Mutanten wird geprüft, dass die veränderte Datei sich vom Original unterscheidet; `rtl/` und `rtl/rom/`
bleiben unberührt (Kopien in `tb/ap12/build/`).

## Entscheidungen

- **Adressierung `ilv_base[mcs] + i` übernommen** (Frage aus AP-01): nur so passen 16 104 Worte / 6 RAMB36 aus
  ARCH §6.3/§7; `{mcs, i}` bräuchte 28 672 Worte. Basisadressen als Konstanten im Modul, gegen `ilv_base.hex` und die
  C-Tabellen geprüft. Einzelheiten: `docs/abweichungen/ap12.md` §1.
- **Zusätzliche Ports `a_en`/`b_en`** (Lesefreigabe, Ausgang hält) und Parameter `TAB_FILE`; kein Reset.
- `rtl/rom/*`, `tools/*`, `tb/common/*` nur gelesen, nichts geändert.

## Nebenbefund (kein Abnahmekriterium)

Probesynthese außerhalb des Projekts (Vivado 2022.2, `synth_design -mode out_of_context`, `xc7z020clg400-1`, nur dieses
Modul): **6 RAMB36E1, 22 LUT, 0 FF**; `$readmemh` der Datei von Vivado gelesen (`Synth 8-3876`). Bestätigt die
gerechnete Zahl aus ARCH §7. Zeitverhalten wurde dabei nicht bewertet (Eingänge ohne Randbedingungen).

## OFFEN

1. **Timing im Gesamtentwurf:** der 14-bit-Addierer `BASE[mcs] + i` liegt vor dem Adressregister des Block-RAM. Ob
   das bei 100 MHz im Zusammenspiel mit `hnap_tx_coder`/`hnap_viterbi27` hält, zeigt erst die Implementierung
   (AP-31). Rückfall: Adresse einen Takt früher registrieren (Latenz 2) – wäre eine Schnittstellenänderung.
2. **Pfad der ROM-Datei im Vivado-Projekt** (`TAB_FILE`, Vorgabe `"ilv_tab.hex"`): muss das Build-Skript setzen bzw.
   die Datei als Quelle eintragen (AP-31).
3. **Unzulässige Eingaben** (`mcs = 7`, `i ≥ Länge`) sind weder abgefangen noch getestet; die Aufrufer müssen sie
   ausschließen.
4. **Strobe-Raster nur für einen Teil der Daten** (ganze Tabelle, `dl_mcs1`, `dl_mcs2`); die übrigen Sätze laufen ohne
   Pausen und mit Zufallslücken. Das Modul ist nicht strobe-getaktet (PLAN §1 Regel 5 trifft nicht unmittelbar zu).
   Mehr Sätze: `AP12_STB_SETS="dl_mcs0 … dl_mcs6" make -C tb/ap12 all`.
5. **`r2_llr.txt` ohne MCS in der Kopfzeile:** die MCS wird aus der Blocklänge bestimmt und für die `dl_*`-Sätze gegen
   den gesendeten Slot geprüft; für `loop_mcs0/6` gibt es diese Gegenprobe nicht (nur Länge).
6. Die Hüllen `ap12_tx_wrap`/`ap12_rx_wrap` sind Testbench-Code (X-Markierung der Speicher), kein Vorgriff auf
   `hnap_tx_coder` (AP-13/-16) oder `hnap_viterbi27`.
