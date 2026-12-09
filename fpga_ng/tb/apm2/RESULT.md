# AP-M2 Festkomma-Golden-Model Empfangs-Backend – Ergebnisprotokoll

Stand: 2026-11-24. Lauf: `make -C tb/apm2 all` → **Exit-Code 0** (15 Prüfpunkte, 15 erfüllt, 0 nicht erfüllt; Laufzeit 73 s).
Werkzeuge: Python 3.12.3, numpy 1.26.4 (nur `viterbi.decode_batch` und die Testbench), gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0; liquid-dsp/libfec aus `ref/prefix` (nur für das Vergleichsprogramm `build/demap_ref`).

Messwerte maschinenlesbar: `tb/apm2/build/criteria.txt`, Protokoll des Laufs: `tb/apm2/build/run.log`.
Festlegungen, Präzisierungen und Messreihe zur Wortbreite: `docs/abweichungen/apm2.md`.

AP-M2 hat kein RTL; die Regeln 4–6 aus PLAN §1 (drei Lint-Stufen, Strobe-Vertrag, Budget-Assertions) sind nicht anwendbar.
Erwartungswerte stammen ausschließlich aus der C-Referenz (Vektoren `ref/vectors`, `ref/vectors_ext`, `ref/liquid_dump`, unveränderte Bibliothek über `demap_ref`). Wo zwei Rechenwege des Models verglichen werden (Python/C, skalar/numpy, Tabelle/Tauschdurchgänge), ist jeder zusätzlich gegen die Referenz geprüft.

## Abnahmekriterien (PLAN §3, AP-M2)

| PLAN | Kriterium | Prüfpunkt | Ergebnis | Messwert |
|---|---|---|---|---|
| P1 | `r3 → r4` und `b3 → b4` bytegleich (alle Datensätze) | K1 `r3 → r4` und `b3 → b4` bytegleich, alle Datensätze (`viterbi.py`, skalare Fassung) | **erfüllt** | 232 Datensätze, 27576 Bytes, **0** abweichende Datensätze (dl_mix 76, dl_mcs0 6, dl_mcs1 6, dl_mcs2 6, dl_mcs3 6, dl_mcs4 6, dl_mcs5 6, dl_mcs6 6, loop_mcs0 75, loop_mcs6 39) |
|  |  | K1c `r3 → r4` und `b3 → b4` bytegleich mit `model/c/vit_ref.c` | **erfüllt** | 232 Datensätze, **0** abweichend; `vit_ref selftest` Exit 0 |
| P2 | `r2 → r3` (Deinterleaver) exakt | K2 `r2 → r3` (Deinterleaver) exakt; ebenso `b2 → b3` | **erfüllt** | 189 Datensätze, 403920 Softbits; Tabellenweg `dec[i] = soft[tab[i]]`: **0** Abweichungen; Nachbildung der vier Tauschdurchgänge: **0** Abweichungen; 0 Datensätze ohne Gegenstück |
| P3 | `r1 → r2`: QPSK exakt, QAM `\|Δ\| ≤ 1 LSB` mit Eingangsquantisierung s16.13 | K3 `r1 → r2` (und `b1 → b2`, Steuerkanäle `r1 → r3`): QPSK exakt, QAM `\|Δ\| ≤ 1 LSB`, Eingang auf s16.13 quantisiert, Vergleichsmodus; verglichen an allen von der Referenz geschriebenen Positionen | **erfüllt** | 230 Kanäle; QPSK: 98136 Softbits, max \|Δ\| = 0, 0 ≠ 0 (0,00 %); QAM16: 48192 Softbits, max \|Δ\| = 1, 1161 ≠ 0 (2,41 %); QAM64: 75372 Softbits, max \|Δ\| = 1, 1085 ≠ 0 (1,44 %); QAM256: 185104 Softbits, max \|Δ\| = 1, 4136 ≠ 0 (2,23 %); 0 Kanäle ohne Gegenstück |
| P4 | letzte `bps` Positionen je Slot = 127 im Vergleichsmodus (D09 §7.3) | K4 letzte Positionen je Kanal (ab `W`, von der Referenz nicht geschrieben) = 127 im Vergleichsmodus | **erfüllt** | Model: 199 Kanäle mit zusammen 796 solchen Positionen, davon **0** ≠ 127. Basisvektoren an denselben Positionen: 616 von 796 Werten = 127, 90 Kanäle tragen dort andere Werte (dl_mcs0 3/4, dl_mix 9/59, loop_mcs0 74/74, loop_mcs6 4/38) – uninitialisierter Speicher der Referenz, siehe Befund B1 |
|  |  | K4b Vergleichsmodus gegen die `inject`-Sätze aus AP-H1 (`inj_dl_*`, `inj_bs_loop_*`: Zellen bytegleich zur Basis, ungeschriebene Positionen dort definiert 127) **ohne Maske über die volle Länge**: QPSK exakt, QAM `\|Δ\| ≤ 1` | **erfüllt** | 10 von 10 Sätzen mit bytegleichem `r1`/`b1`; 230 Kanäle, 407600 Softbits; QPSK: 98344 Softbits, max \|Δ\| = 0, 0 ≠ 0 (0,00 %); QAM16: 48288 Softbits, max \|Δ\| = 1, 1161 ≠ 0 (2,40 %); QAM64: 75496 Softbits, max \|Δ\| = 1, 1085 ≠ 0 (1,44 %); QAM256: 185472 Softbits, max \|Δ\| = 1, 4136 ≠ 0 (2,23 %); 796 Positionen ab `W`, davon **0** nicht 127 (Model oder Referenz) |
| P5 | ohne Vergleichsmodus dekodierte Bytes weiterhin gleich | K5 dekodierte Bytes der ganzen Kette `r1 → r4` / `b1 → b4` gleich der Referenz – mit und **ohne** Vergleichsmodus | **erfüllt** | mit Vergleichsmodus 230 Kanäle, **0** abweichend; ohne Vergleichsmodus 230 Kanäle, **0** abweichend; 0 Kanäle ohne Zuordnung; 2 RACH-Datensätze nur über `b3 → b4` geprüft (Zellen stehen nicht in `b1`); ohne Vergleichsmodus ändern sich 0 von 406804 Softbits an geschriebenen Positionen (Soll 0) und 840 Positionen ab `W` werden echt demoduliert |
| P6 | nach AP-H1 zusätzlich Stress- und Demapper-Vektoren (PLAN, Vektorquelle) | K7 Viterbi-Stressvektoren aus AP-H1 (`vectors_ext/vitstress`, ≥ 2000 stark gestörte Blöcke je Blockgröße): Ausgang bytegleich zu `fec_decode_soft` | **erfüllt** | 18000 Blöcke in 9 Blockgrößen (mcs0 2000 (1583 mit Restfehlern); mcs1 2000 (1852 mit Restfehlern); mcs2 2000 (1617 mit Restfehlern); mcs3 2000 (1899 mit Restfehlern); mcs4 2000 (1634 mit Restfehlern); mcs5 2000 (1917 mit Restfehlern); mcs6 2000 (1645 mit Restfehlern); ctrl3 2000 (1119 mit Restfehlern); ctrl6 2000 (1314 mit Restfehlern)); `vit_ref.c`: **0** abweichend (Ausgabedatei bytegleich zur Referenzdatei); `viterbi.py` numpy-Fassung, alle Blöcke: **0** abweichend; `viterbi.py` skalare Fassung, Stichprobe 108 Blöcke: **0** abweichend; nicht trivial: 14580 Blöcke enthalten Restbitfehler |
|  |  | K8 Demapper bei **identischem** Eingang: `modem_demodulate_soft` der Bibliothek auf dieselben s16.13-Zellen (`build/demap_ref`): harte Entscheidung gleich, QPSK exakt, QAM `\|Δ\| ≤ 1` | **erfüllt** | QPSK: 565536 Zellen (400000 aus AP-H1 quantisiert + 100000 über den vollen s16-Bereich + 65536 Achsen-Durchlauf), harte Entscheidung 0 abweichend, max \|Δ\| = 0, 0 von 1131072 Softbits ≠ (0,0000 %); QAM16: 565536 Zellen (400000 aus AP-H1 quantisiert + 100000 über den vollen s16-Bereich + 65536 Achsen-Durchlauf), harte Entscheidung 0 abweichend, max \|Δ\| = 1, 178 von 2262144 Softbits ≠ (0,0079 %); QAM64: 565536 Zellen (400000 aus AP-H1 quantisiert + 100000 über den vollen s16-Bereich + 65536 Achsen-Durchlauf), harte Entscheidung 0 abweichend, max \|Δ\| = 1, 255 von 3393216 Softbits ≠ (0,0075 %); QAM256: 565536 Zellen (400000 aus AP-H1 quantisiert + 100000 über den vollen s16-Bereich + 65536 Achsen-Durchlauf), harte Entscheidung 0 abweichend, max \|Δ\| = 1, 502 von 4524288 Softbits ≠ (0,0111 %) |
|  |  | K9 Demapper-Vektoren aus AP-H1 (`vectors_ext/demap`, Referenz mit unquantisiertem Float-Eingang, Model mit s16.13): bei gleicher harter Entscheidung `\|Δ\| ≤ 1`; jede andere harte Entscheidung durch die Quantisierung erklärt | **erfüllt** | QPSK: 400000 Punkte; bei gleicher harter Entscheidung 800000 Softbits, max \|Δ\| = 1, 1808 ≠ (0,226 %), davon 0 nicht durch die Eingangsquantisierung erklärt; 6 Punkte mit anderer harter Entscheidung, weil die Quantisierung den Punkt über eine Entscheidungsschwelle schiebt (0 davon nicht so erklärbar); QAM16: 400000 Punkte; bei gleicher harter Entscheidung 1599880 Softbits, max \|Δ\| = 1, 7573 ≠ (0,473 %); 30 Punkte mit anderer harter Entscheidung, weil die Quantisierung den Punkt über eine Entscheidungsschwelle schiebt (0 davon nicht so erklärbar; größtes \|Δ\| dort 1); QAM64: 400000 Punkte; bei gleicher harter Entscheidung 2399658 Softbits, max \|Δ\| = 1, 17161 ≠ (0,715 %); 57 Punkte mit anderer harter Entscheidung, weil die Quantisierung den Punkt über eine Entscheidungsschwelle schiebt (0 davon nicht so erklärbar; größtes \|Δ\| dort 1); QAM256: 400000 Punkte; bei gleicher harter Entscheidung 3199120 Softbits, max \|Δ\| = 1, 34940 ≠ (1,092 %); 110 Punkte mit anderer harter Entscheidung, weil die Quantisierung den Punkt über eine Entscheidungsschwelle schiebt (0 davon nicht so erklärbar; größtes \|Δ\| dort 1) |

### Zusätzliche Prüfpunkte (gehen in den Exit-Code ein)

| Prüfpunkt | Ergebnis | Messwert |
|---|---|---|
| T Tabellen und Konstanten des Models gleich der Referenz (T1–T5) | **erfüllt** | 0 Abweichungen |
| K6 CRC-Prüfung, Descrambler und DLCTRL-Auswertung gegen die Referenz | **erfüllt** | DL-Slots: `crc_ok` und Länge gleich `r5_result.txt` in 87 von 87; DLCTRL/Sync-Info: Klartext nach Descrambler gleich `s0_prescramble_bytes` und CRC8 richtig in 31 von 31; DLCTRL-Zuweisungen (Nutzer 2, Broadcast) gleich `dl_assign.txt` und bei verfälschtem CRC alle 0 in 22 von 22; UL-Kanäle der BS: Bytes gleich einem gesendeten Kanal aus `u1_ue_fecin_bytes` und CRC richtig in 112 von 112; Kanäle mit `crc_ok = 0` insgesamt: 0 |
| K10 Sätze mit Kanal aus AP-H1 (`dlch_mix`: Verzögerung 23, CFO 0,02, Pegel 0,5, SNR 35 dB; `loop_mcs6_ch`: SNR 35 dB): Softbits `\|Δ\| ≤ 1`, dekodierte Bytes gleich (mit und ohne Vergleichsmodus) | **erfüllt** | 114 Kanäle; QPSK: 19164 Softbits, max \|Δ\| = 1, 1 ≠ 0 (0,01 %); QAM16: 32128 Softbits, max \|Δ\| = 1, 252 ≠ 0 (0,78 %); QAM64: 51252 Softbits, max \|Δ\| = 1, 618 ≠ 0 (1,21 %); QAM256: 169008 Softbits, max \|Δ\| = 1, 2748 ≠ 0 (1,63 %); QPSK-Softbits mit \|Δ\| = 1: 1 (nicht gesättigte Softbits; die Eingangsquantisierung verschiebt den Wert um bis zu 185,6 · 2⁻¹⁴ = 0,011 LSB und damit gelegentlich über eine Ganzzahlgrenze – bei identischem Eingang ist QPSK exakt, K8); dekodierte Kanäle 228, **0** abweichend, 0 mit CRC-Fehler; Positionen ab `W`: 528, Referenz dort überall 127: ja |
| N Negativproben: 9 gezielt verfälschte Modelle fallen an den Referenzdaten auf; unverfälscht danach wieder 0 | **erfüllt** | N1 Viterbi-Startmetrik 0 statt 63 → 6 Stressblöcke 0…9 (MCS 0); N2 Viterbi-Entscheidung `>= 0` statt `> 0` → 4 Stressblöcke 0…9 (MCS 0); N3 Zweigmetrik ohne `+ 1` (kein rundender Mittelwert) → 6 Stressblöcke 0…9 (MCS 0); N4 Deinterleaver schreibt statt zu lesen (`dec[tab[i]] = soft[i]`) → 2195 Softbits im ersten `r2`-Datensatz von `dl_mix`; N5 QPSK: erstes Softbit aus I statt aus Q → 864 Softbits in `dl_mix` (`r1 → r2`); N6 256-QAM-Nachbartabelle, Zeile 1 mit Symbol 0 statt 17 → 32 Zellen um Symbol 1 gegen `demap_ref`; N7 dmin-Startwert 4,0 statt 8,0 (16-QAM) → 438 Zellen gegen `demap_ref`; N8 Standard-CRC16 (16-bit-Register) statt liquid-CRC → 59 DL-Slots von `dl_mix` mit `crc_ok = 0`; N9 Schutzbits G = 0 statt 7 (256-QAM) → 449 Softbits ≠ gegen `demap_ref` (davon Zellen mit \|Δ\| > 1: 0); Rückprobe unverfälscht: 0 Abweichungen |
| E Model schreibt die Erwartungsdateien der Ebene B (`rx_backend.py <satz> <ziel>`: `m1`…`m5`), lesbar mit `tools/vec2hex.py` | **erfüllt** | 8 Dateien für `dl_mix` und `loop_mcs6` nach `tb/apm2/build/expect/` geschrieben und umgewandelt, 0 Fehler; Demapper-Konstanten nach `tb/apm2/rom_request/` (Exit 0) |

### Einzelmessungen ohne eigenes Kriterium

- T1 Interleaver-Vorwärtstabelle des Models (MCS 0…6) gegen `tables/intlv_perm_mcs*.txt`, `liquid_dump/il_perm_*.txt` und `rtl/rom/ilv_tab.hex`: 16104 Einträge, 0 abweichende Tabellen
- T2 Nachbar-ROM `rtl/rom/softtab_{16,64,256}.hex` (vom Model gelesen) gegen `liquid_dump/softtab_*.txt`: 1344 Einträge, 0 abweichende Zeilen; Symbol 0 in der 256-QAM-Tabelle 0-mal
- T3 MCS-Tabelle, Zellenzahl je Slot, Pilot-Tabellen (DL/UL), Trägerbelegung gegen `dl_mix/cfg.txt`: 0 Abweichungen
- T4 CRC8/CRC16-Prüfwerte (0x23, 0xB4D3, 0xCF, 0x4040), Scrambler-Testvektor und `tables/scramble_mask.txt`: 0 Abweichungen
- T5 Positionen des Vergleichsmodus: MCS 0: 1006–1007, MCS 4: 3018–3023, MCS 5: 3012–3015, MCS 6: 4024–4031 (D09 §7.3): 0 Abweichungen; außerdem MCS 1: 998–999, MCS 2: 2012–2015, MCS 3: 2004–2007, DLCTRL: 126–127, ULCTRL: 62–63
- Basis-Sätze: dl_mix, dl_mcs0, dl_mcs1, dl_mcs2, dl_mcs3, dl_mcs4, dl_mcs5, dl_mcs6, loop_mcs0, loop_mcs6; Schlüssel (sf, sym) je Datei eindeutig: ja
- HNAP-Arbeitsbaum unverändert (`git status --short` in `HNAP4PlutoSDR`): leer

## Befunde

**B1 – Basisvektoren tragen an den ungeschriebenen Softbit-Positionen nicht durchgehend 127 (Widerspruch zu D09 §7.3).**
Die Referenz bricht den Demapper ab, sobald `written + bps >= Pufferlänge` (`H/phy/phy_common.c:184`); die Positionen ab
`W = bps · ceil((Pufferlänge − bps)/bps)` bleiben uninitialisiert. In `ref/vectors` steht dort nur bei großen Puffern 127
(M_PERTURB), bei kleinen alter Heap-Inhalt (glibc-tcache; schon von AP-H1 als OFFEN 1/2 gemeldet). Zahlen: Prüfpunkt K4.
Folge für die Prüfung von P3/P4: gegen die Basisvektoren wird an allen **geschriebenen** Positionen verglichen (K3), die
ungeschriebenen werden gezählt statt verglichen (K4). Der vollständige Vergleich **ohne Maske** läuft gegen die
`inject`-Sätze aus AP-H1 (K4b), deren Zellen (`r1`/`b1`) bytegleich zur Basis sind und die dort definiert 127 tragen.
Das Kriterium ist damit nicht ans Model angepasst: das Model liefert 127, die Abweichung liegt in den Basisvektoren.

**B2 – „Letzte `bps` Positionen“ trifft nicht für alle Kanäle zu.** Genau ist: Positionen `W … Pufferlänge−1`. Das sind
`bps` Stück bei MCS 0, 2, 3, 4, 6 und beim MCS 1 (998–999), aber nur **4 statt 6** bei MCS 5 (3012–3015, so auch PLAN
AP-18); dazu DLCTRL 126–127 und ULCTRL 62–63 (vom Dekoder nicht gelesen). Sync-Info und RACH haben keinen Abbruch.

**B3 – „QPSK exakt“ gilt bei identischem Eingang, nicht gegen einen unquantisierten Float.** Die Ganzzahlformel des Models
ist für alle 65 536 Eingangswerte gleich der Bibliothek (K8, vollständiger Durchlauf beider Komponenten). Gegen Vektoren,
bei denen die Referenz den unquantisierten Float gesehen hat, verschiebt die s16.13-Rundung einen nicht gesättigten
Softbit-Wert um bis zu 0,011 LSB; gelegentlich fällt er über eine Ganzzahlgrenze (K9: Anteil der QPSK-Softbits mit
|Δ| = 1; K10: Anzahl im Satz mit Rauschen). In den Basisvektoren des PLAN (rauschfrei, Softbits gesättigt) tritt das
nicht auf: 0 Abweichungen (K3).

**B4 – QAM: harte Entscheidung kann durch die Eingangsquantisierung kippen.** Liegt der Float-Punkt näher als ein halbes
s16.13-LSB an einer Entscheidungsschwelle, entscheidet das Model für das Nachbarsymbol und benutzt damit eine andere
Nachbarliste als die Referenz; die 1-LSB-Schranke ist für solche Punkte nicht herleitbar. In den Sätzen des PLAN und in
den Sätzen mit Kanal kommt der Fall nicht vor (K3, K10). In den gleichverteilten Demapper-Vektoren aus AP-H1 ist jeder
solche Punkt einzeln als Schwellen-Fall nachgewiesen (K9: Anzahl je Modulation); gemessen bleibt auch dort |Δ| ≤ 1.
Bei identischem Eingang gibt es keinen einzigen Unterschied in der harten Entscheidung (K8).

**B5 – RACH-Zellen fehlen in `b1_bs_rxfreq`.** Die BS legt das RA-Symbol in einen eigenen Puffer (`H/phy/phy_bs.c:35`),
der Harness schreibt ihn nicht heraus. Der RACH-Kanal ist deshalb nur über `b3 → b4` geprüft (K1, K5), nicht `Zellen → b3`.
Der Demapper-Weg ist derselbe wie bei Sync-Info (nur DATA-Träger eines Symbols, kein Abbruch).

**B6 – `vecio.load_cfg` (AP-M1) scheitert an `cfg.txt` der `loop`-Sätze** (Zeile `mcs 6` überschreibt die MCS-Tabelle).
Fremde Datei, nicht geändert; `rx_backend.loop_ul_mcs()` liest die Zeile selbst.

## Lieferumfang

| Datei | Inhalt |
|---|---|
| `model/hnap_fxp/demap.py` | Soft-Demapper QPSK/16/64/256-QAM in Ganzzahlen, Eingang s16.13; `quantize_cell()`; Tabellen-Export |
| `model/hnap_fxp/deint.py` | Soft-Deinterleaver: Tabellenweg `dec[i] = soft[tab[i]]` (normativ) und Nachbildung der vier Tauschdurchgänge |
| `model/hnap_fxp/viterbi.py` | Depunktierung, Block-Viterbi (skalar normativ, numpy-Fassung für viele Blöcke), Längenformeln |
| `model/hnap_fxp/crc.py` | liquid-CRC8/16, Descrambler, CRC-Prüfung, DLCTRL-Auswertung |
| `model/hnap_fxp/rx_backend.py` | Kanaltabelle, Zellenfolge, Vergleichsmodus, Kette Zellen → Bytes, Abläufe UE/BS über einen Vektorsatz, Erwartungsdateien `m1`…`m5` |
| `model/c/vit_ref.c` | `vit_model` als eigenständiges Programm: `decode`, `gen` (Stressblöcke), `selftest` |
| `tb/apm2/run.py`, `result_md.py`, `Makefile` | Testbench, Protokollschreiber |
| `tb/apm2/demap_ref.c` | Vergleichsprogramm: unveränderter liquid-Demapper für s16.13-Zellen (kein Teil des Models) |
| `tb/apm2/sweep_guard.py` | Messreihe Schutzbits (nicht Teil von `make all`) |
| `tb/apm2/rom_request/demap_{th,lvl}_{16,64,256}.hex` | Vorschlag für `rtl/rom` (AP-01/AP-18): Schwellen und Stufenwerte des Demappers |
| `docs/abweichungen/apm2.md` | Festlegungen und Präzisierungen zu ARCH §6.1/§6.6/§11 |

Erwartungsdateien der Ebene B für AP-17/AP-18/AP-23: `python3 model/hnap_fxp/rx_backend.py <satz> <ziel> [--no-compat]`
(Format D09 §8.2, mit `tools/vec2hex.py` wandelbar; Beschreibung in `docs/abweichungen/apm2.md` §6).

## Abweichungen vom PLAN / von ARCH (Details: `docs/abweichungen/apm2.md`)

1. ARCH §6.6 nennt die Demapper-Formeln in Gleitkomma; das Model legt Ganzzahlformeln fest (QPSK exakt gleich der
   Referenz; QAM: Schwellen s16.13, Stufenwerte s22.20, Abstände exakt, Skalierung `78 643 / 2^(12−bps)`).
   ARCH und PLAN sind nicht editiert; die Tabelle in ARCH §6.1 braucht keine Änderung (Zelle s16.13, Softbit u8).
2. Der Vergleich P3/P4 gegen die Basisvektoren maskiert die von der Referenz nicht geschriebenen Positionen (B1); der
   unmaskierte Vergleich läuft gegen `inj_*` (K4b).
3. Zusätzliche Dateien, die der PLAN nicht nennt: `tb/apm2/demap_ref.c`, `sweep_guard.py`, `result_md.py`,
   `tb/apm2/rom_request/`.
4. `viterbi.py` enthält neben der normativen skalaren Fassung eine numpy-Fassung (`decode_batch`); nur sie braucht numpy.
5. Über den PLAN hinaus geprüft: Steuerkanäle `Zellen → r3/b3`, CRC/Descrambler/DLCTRL (K6), Sätze mit Kanal (K10),
   Negativproben (N).

## OFFEN

1. **Basisvektoren / D09 §7.3 (B1):** Entweder D09 §7.3 korrigieren oder `ref/vectors` mit abgeschaltetem tcache neu
   erzeugen (ändert die 238 Summen; Sache von AP-H1/Projektleitung). AP-18 und AP-23 sollten bis dahin wie hier prüfen
   (Maske ab `W` gegen die Basis, unmaskiert gegen `inj_*`).
2. **RACH `Zellen → Softbits`** ohne Referenzvektor (B5); ein Dump von `rach_buffer` im Harness würde das schließen.
3. **Ohne Vergleichsmodus** gibt es für die Softbits ab `W` keinen Referenzwert (die Referenz berechnet sie nie). Geprüft
   ist: die übrigen Softbits ändern sich nicht, die dekodierten Bytes bleiben gleich (K5), und der Demapper selbst ist
   gegen die Bibliothek geprüft (K8). Ob der korrigierte Modus bei niedrigem SNR den Fehlerboden von MCS 5 beseitigt
   (ARCH §11 Nr. 9), ist nicht gemessen – das gehört zur PER-Messung von AP-M3/AP-27.
4. **Demapper-Konstanten als ROM:** `tb/apm2/rom_request/` ist ein Vorschlag; ob AP-18 die Schwellen/Stufenwerte als
   ROM-Datei (dann über AP-01 nach `rtl/rom/`) oder als Konstanten im Modul führt, ist dort zu entscheiden. Die Werte
   sind in jedem Fall die des Models.
5. **Hardware-Aufwand des QAM-Demappers** (≤ 24 Takte je Zelle, AP-18) ist nicht nachgewiesen. Das Model verlangt je
   Zelle 5 Abstände; mit `d = |r|² − 2·(I·C_I + Q·C_Q)·2^G + C_I² + C_Q²` sind das 12 Produkte 16 × 22 bit. Schutzbits
   G = 7 sind nicht zwingend: in der Messreihe (`docs/abweichungen/apm2.md` §2) hält jedes G ≥ 1 die Schranke |Δ| ≤ 1,
   G = 0 reißt sie bei 256-QAM für Zellen weit außerhalb der Konstellation (max |Δ| = 3). Eine Verkleinerung wäre eine
   Änderung des Models und müsste hier neu abgenommen werden.
6. **Nicht geprüft, weil nicht verlangt:** die UE-Empfangsstufen der `loop_*_ext`-Sätze (`a2…a4`); `vit_ref gen` gegen
   die Bibliothek (der Codierer darin ist nur gegen die zwei Testvektoren aus D04 §6.1/§6.2 geprüft, der Dekoder gegen
   alle Vektoren).
7. **`vecio.load_cfg` und `loop`-`cfg.txt`** (B6): Korrektur in AP-M1 offen.
8. NEON gegen SSE2 (ARCH §15 R9) bleibt nur am Quelltext begründet; alle Viterbi-Vektoren stammen vom x86-Host.

## Reproduktion

```
make -C tb/apm2 all          # Prüfsummen, C-Hilfsprogramme, alle Prüfpunkte, schreibt RESULT.md
make -C tb/apm2 quick        # Teilmenge, kein RESULT.md
python3 tb/apm2/sweep_guard.py                                  # Messreihe Schutzbits
python3 model/hnap_fxp/rx_backend.py ref/vectors/dl_mix /tmp/x  # Erwartungsdateien m1…m5
tb/apm2/build/vit_ref decode ref/vectors/dl_mix/r3_fecin_soft.txt /tmp/r4.txt
```
