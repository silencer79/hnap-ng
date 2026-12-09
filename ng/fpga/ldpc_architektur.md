# LDPC-Decoder und -Kodierer (5G NR, BG1/BG2) für HNAP-NG auf dem Zynq-7020 – Entwurf auf Papier

Stand 2026-11-26. Kein RTL, kein Bau, keine Simulation. **(L)** = eigener Rechenlauf `ldpc_rechnung.py` →
`ldpc_rechnung.txt` im Scratchpad dieser Sitzung (flüchtig; deterministisch, nutzt `nrldpc.NRLDPC` mit
`ng/ext/sionna_bg/5G_bg{1,2}.csv` und die Formeln in §2.5/§6.1); **(S)** = Schätzung mit Rechenweg; sonst `Datei:Zeile`.
`fpga/` = `/home/kevin/claude-ralph/hnap/fpga/`, Berichte = `fpga/tb/ap41/build/out/reports/`.

## Stand nach dem Bau (2026-11-27) – gilt vor allem, was unten anders steht

Gebaut und geprüft: `ng/rtl/ng_ldpc_enc.v`, `ng_ldpc_dec.v` (mit `_in`, `_harq`, `_core`, `_spur`, `_vz`, `_ram`),
`ng_ldpc_rom.v`; verbindlich sind deren Kopfkommentare und `ng/sim/ldpc_fest.py`. Abweichungen vom Papierentwurf:

- Wortbreiten 6/9/6 (Kanal / Softwert und Puffer / Nachricht) mit Normierung ⌊3x/4⌋ statt 6/8/5 mit x − (x>>2)
  (`ng/sim/ergebnis/ldpc_fest.txt`); 520 Datenzellen statt 504; NCB_MAX = 8192.
- Decoder mit Wiederholungspuffer (8 Plätze): 2 060 LUT, 1 850 FF, 30,5 Kacheln (Puffer 16, Kern 12, ROM 2,5), 0 DSP,
  Zeitreserve +1,788 ns. Kodierer mit ROM: 577 LUT, 474 FF, 3 Kacheln, +2,876 ns (`ng/tb/ldpc_synth/ergebnis.txt`).
- Zeit: Kodierer höchstens 11 413 Takte; Decoder erste Sendung höchstens 104 624 Takte, vierte Sendung höchstens
  229 440 Takte = 57,6 % von 398 438 bei 20 Durchläufen (`ng/tb/ldpc_dec/ergebnis.txt`). `job_maxit` auf 20 halten
  (31 Durchläufe: 87 %).
- Tabellen: 14 Paare (BG, Zc), 3 591 Kanten; das Tabellen-ROM ist mit 1 014 von 1 024 Worten fast voll.
- `out_merker = 1` heißt nicht „richtig dekodiert"; gültig ist ein Block erst nach der Prüfsumme.
- Prüfstände: `ng/tb/ldpc_enc`, `ldpc_dec_core`, `ldpc_dec`, `ldpc_synth` (alle PASS), Gegenprüfung `ng/tb/gp_ldpc`.

## 0. Ergebnis

- **Kantenserieller, geschichteter Min-Sum-Decoder mit P = 4 Prüfknoten-Spuren** (P = ggT(4, Zc), also 2 bei Zc = 26)
  im PHY-Takt 100 MHz: ungünstigster Fall (Nr. 114, 20 Durchläufe, RV0) **90 280 Takte = 0,90 ms = 23 %** des Budgets
  von 398 438 Takten (15 Symbole); mit Zusatzredundanz RV0+RV2 höchstens 63 % (L).
- Aufwand (S): Decoder ≈ 1 500 LUT, ≈ 1 750 FF, 4 Kacheln Blockspeicher (RV0), 0 DSP; Kodierer ≈ 400 LUT, 1 Kachel;
  Basisgraph-ROM 2 Kacheln, von TX und RX geteilt. Es entfallen Viterbi (1 308 LUT, 5,5 Kacheln) und Interleaver-ROM
  (6 Kacheln). Netto ≈ +690 LUT und mit HARQ-Puffer für 8 Blöcke +3,5 Kacheln → ≈ 41 % LUT, 42 % BRAM.
- Vor dem RTL in der Simulation klären: Wortbreiten 6/8/5 bit, Normierung 0,75 statt 0,8, Abbruch im Lauf, Zahl der
  Durchläufe, Gewichtung der Softwerte mit |H|²/N0, Chase gegen IR.

## 1. Anforderung

k samt Prüfsumme = ⌊Rate·E⌋ auf ganze Bytes, E = 504·Qm (`ng/sim/stufenleiter.py:27-28`); BG, Zc, Zeilen nach
`nrldpc.py:59-63, 87-102`. Nr. 109 wird von Nr. 107 übertroffen (`ng/sim/ergebnis/stufenleiter.txt:11`) → 15 Stufen.
Größter Zeilengrad d_max: BG1 19, BG2 10. Alle Werte (L); T_D = Takte je Durchlauf, Block = 20 Durchläufe samt Ein-
und Auslesen (Modell §2.5), in Klammern Anteil am Budget B.

| Nr. | Stufe | k | BG | Zc | Zeilen | Kanten·Zc | Spalten·Zc | Prüfkn. | T_D P=4 | Block P=4 (RV0) | P=4 RV0+RV2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | QPSK 1/5 | 200 | 2 | 26 | 34 | 4 316 | 1 144 | 884 | 2 596¹ | 53 164 (13 %)¹ | 63 332 (16 %)¹ |
| 101 | QPSK 1/3 | 336 | 2 | 44 | 18 | 4 620 | 1 232 | 792 | 1 404 | 29 396 (7 %) | 54 044 (14 %) |
| 102 | QPSK 1/2 | 504 | 2 | 64 | 10 | 4 288 | 1 280 | 640 | 1 219 | 25 786 (6 %) | 63 238 (16 %) |
| 103 | QPSK 2/3 | 672 | 2 | 72 | 7 | 3 744 | 1 224 | 504 | 1 044 | 22 272 (6 %) | 66 980 (17 %) |
| 104 | QPSK 3/4 | 752 | 1 | 36 | 10 | 4 392 | 1 152 | 360 | 1 300 | 27 340 (7 %) | 67 616 (17 %) |
| 105 | 16QAM 1/2 | 1008 | 2 | 104 | 12 | 8 008 | 2 288 | 1 248 | 2 175 | 46 040 (12 %) | 107 180 (27 %) |
| 106 | 16QAM 2/3 | 1344 | 2 | 144 | 7 | 7 488 | 2 448 | 1 008 | 1 980 | 42 384 (11 %) | 125 900 (32 %) |
| 107 | 16QAM 3/4 | 1512 | 1 | 72 | 9 | 8 136 | 2 232 | 648 | 2 219 | 46 990 (12 %) | 122 814 (31 %) |
| 108 | 16QAM 5/6 | 1680 | 1 | 80 | 7 | 7 680 | 2 320 | 560 | 2 072 | 44 180 (11 %) | 130 820 (33 %) |
| 109 | 64QAM 1/2 | 1512 | 2 | 160 | 12 | 12 320 | 3 520 | 1 920 | 3 253 | 68 958 (17 %) | 156 178 (39 %) |
| 110 | 64QAM 2/3 | 2016 | 2 | 208 | 7 | 10 816 | 3 536 | 1 456 | 2 812 | 60 280 (15 %) | 181 840 (46 %) |
| 111 | 64QAM 3/4 | 2264 | 1 | 104 | 10 | 12 688 | 3 328 | 1 040 | 3 374 | 71 374 (18 %) | 177 286 (44 %) |
| 112 | 64QAM 5/6 | 2520 | 1 | 120 | 7 | 11 520 | 3 480 | 840 | 3 032 | 64 750 (16 %) | 190 270 (48 %) |
| 113 | 256QAM 2/3 | 2688 | 2 | 288 | 7 | 14 976 | 4 896 | 2 016 | 3 852 | 82 608 (21 %) | 243 740 (61 %) |
| 114 | 256QAM 3/4 | 3024 | 1 | 144 | 9 | **16 272** | 4 464 | 1 296 | 4 253 | **90 280 (23 %)** | 233 208 (59 %) |
| 115 | 256QAM 5/6 | 3360 | 1 | 160 | 7 | 15 360 | 4 640 | 1 120 | 3 992 | 85 320 (21 %) | **249 720 (63 %)** |

¹ Zc = 26 ist nicht durch 4 teilbar → P = 2.

**Größter Block** je nach Maß: Zc = 288 (Nr. 113); 16 272 Kantennachrichten je Durchlauf (Nr. 114); Softwertspeicher
Spalten·Zc = 4 896 (Nr. 113); 34 Schichten (Nr. 100). Keine Wiederholung im Ringpuffer, keine Segmentierung (k ≤ 3 360).
Kanten·Zc/E = 3,58 … 4,58 Kantennachrichten je gesendetem Kodebit (L): die Last eines Schlitzes hängt kaum davon ab,
wie viele Nutzer ihn sich teilen.

**Zeitbudget.** PHY-Takt FCLK0 = 100 MHz (`fpga/docs/ARCHITEKTUR.md:81`), 26 562,5 Takte je Symbol
(`ARCHITEKTUR.md:1194`). Datenschlitze einer Richtung enden höchstens alle 15 Symbole (DL `4+15s … 17+15s`,
UL `15s (+4 für s ≥ 2) … +13`, `ARCHITEKTUR.md:471-474`; Viterbi-Frist „nächster Slot endet 15 Symbole später“,
`ARCHITEKTUR.md:1202`). Mit Ping-Pong im Softpuffer gilt je Block **B = 15 · 26 562,5 = 398 438 Takte = 3,98 ms**.
Je Richtung 4 Blöcke je 17 ms; die Basisstation dekodiert alle 4 UL-Schlitze, gleich wie viele Nutzer (heute ein
Nutzer je Schlitz, Nibbles `dl0…3, ul0…3`, `fpga/rtl/hnap_tx_coder.v:14`). Bedarf höchstens 4 · 3 360 bit / 17 ms =
**0,79 Mbit/s** Nutzlast je Richtung (S).

## 2. Decoder

### 2.1 Wahl
- Zc-parallel mit Barrel-Shifter (bis 288 Prüfknoten-Einheiten) ist für 0,79 Mbit/s um Größenordnungen zu groß.
- **Kantenseriell, P Prüfknoten derselben Schicht parallel**, je Spur eine Kante je Takt. In einer Schicht berühren
  verschiedene Prüfknoten verschiedene Variablen (je Basisspalte ein Zirkulant) – keine Konflikte. Spuren l = 0…P−1
  nehmen die Prüfknoten j0+l (j0 Vielfaches von P); bei P | Zc liegen die Variablen (j0+l+s) mod Zc in P verschiedenen
  Bänken (Bank = Position mod P), nur um s mod P gedreht → **P Bänke mit eigener Adresse, je ein P×P-Rotator (8 bit)**.
- **P = 4**; alle Zc der Leiter außer 26 sind durch 4 teilbar (L). P = 1 schafft RV0 nur knapp, P = 2 keine IR (§2.5).

### 2.2 Datenpfad je Spur (normiertes Min-Sum wie `nrldpc.py:198-218`)
Lesephase (d Takte): L aus der Bank, alten R-Wert aus dem gestauchten Wort rekonstruieren, Q = L − R (sättigend) in
eine FIFO, |Q| laufend in min1/min2/Index, Vorzeichen-XOR. Schreibphase (d Takte, überlappt mit dem nächsten
Prüfknoten): R_neu = α·Vorzeichen·(min2 am Index, sonst min1), L_neu = Q + R_neu (sättigend) zurück, gestauchtes Wort
ablegen. An jeder Schichtgrenze läuft die Pipeline leer (Annahme d + 8 Takte, S).

### 2.3 Speicher (Werte L, Kachelzuordnung S: RAMB18 = 2K×9, RAMB36 = 4K×9 bzw. 512×72)
| Speicher | Inhalt, Breite | nur RV0 | RV0+RV2 (IR) |
|---|---|---|---|
| APP-RAM, 4 Bänke | L 8 bit, Bank = Position mod 4 | 4 896/4 = 1 224 je Bank → 4 RAMB18 = **2 Kacheln** | 11 808/4 = 2 952 → 4 RAMB36 |
| R-RAM gestaucht | je Prüfknoten min1 5 + min2 5 + Index 5 (BG2 4) + Vorzeichen 19 (BG2 10) = 34 bzw. 24 bit; Wort = 4 Prüfknoten, 144 bit | ≤ 2 016 Prüfknoten → ≤ 504 Worte → **2 RAMB36** | ≤ 8 928 (Nr. 113, 31 Zeilen) → 2 232 Worte → ≈ 10 RAMB36 (Kapazität allein 5,8) |
| Q-FIFO je Spur | 2 × 19 × 8 bit | SRL | SRL |
| Eingang | vorhandener `hnap_softbuf` 2 × 4096 × 8 (`fpga/rtl/hnap_softbuf.v:4,23`), E ≤ 4 032 | 0 | 0 |

Gestaucht statt je Kante: Nr. 114 braucht 1 296 · 34 = 44 064 bit statt 16 272 · 6 = 97 632 bit.

### 2.4 Wortbreiten (Vorschlag – in der Simulation zu prüfen)
Kanal-LLR 6 bit (±31); L und Q 8 bit (±127), sättigend; R-Betrag 5 bit; α = 0,75 (x − x≫2) oder 13/16 statt 0,8
(`nrldpc.py:177`), ohne DSP; Füllbits L = +127 (Simulation +200, `nrldpc.py:190`); punktierte Spalten 0, 1 starten mit
0; HARQ-Summe 8 bit.

### 2.5 Takte und Reserve
Modell (S): T_D = Σ_Schichten (⌈Zc/P⌉·d_r + d_r + 8); Block = Spalten·Zc (Einlesen, 1 Wert/Takt) + 20·T_D + ⌈k/P⌉.
Ergebnisse (L), Tabelle §1. Zum Vergleich: P = 1 bis 336 628 Takte (84 %, Nr. 114); P = 2 bis 172 396 (43 %), mit
RV0+RV2 aber bis 467 612 (117 %, Nr. 113) und mit allen vier RV bis 594 340 (149 %); P = 4 mit allen vier RV bis
309 988 (78 %, Nr. 113). Durchsatz P = 4, Nr. 115: 3 360 bit / 85 320 Takte · 100 MHz = 3,94 Mbit/s = 5 × Bedarf (S).

### 2.6 Vorzeitiger Abbruch
Die Simulation prüft nach jedem Durchlauf das volle Syndrom (`nrldpc.py:219-220`), höchstens 20 Durchläufe
(`nrldpc.py:177`); im Mittel 7,1 … 12,4 Durchläufe bei ≈ 1 % Blockfehlern (`ng/sim/ergebnis/fec_vergleich.txt:2-8`).
Im RTL ohne Zusatzdurchgang (≈ 10 LUT, S): je Prüfknoten die Parität der Vorzeichen der neu geschriebenen L, je
Variable ein Vorzeichenwechsel; ein Durchlauf ohne verletzte Parität und ohne Wechsel ⇒ Syndrom erfüllt ⇒ Abbruch,
typisch ein Durchlauf später als in der Simulation (zu messen). Ausgelegt wird auf 20 Durchläufe (Fehlblöcke laufen
immer bis zum Ende); der Abbruch spart Energie und schafft Zeit für IR-Blöcke. Gültig ist erst die CRC.

## 3. Basisgraph-Tabellen im ROM

Je Satz (iLS) 316 Kanten in BG1, 197 in BG2; Verschiebungen bis 383 bzw. 254 (L). Eintrag = Spalte 7 + Verschiebung
9 = 16 bit. **Vorschlag: vorberechnet je Paar (BG, Zc) der Leiter**, Verschiebung schon mod Zc wie `nrldpc.py:96`,
alle Zeilen (für IR): 16 Paare (7 BG1, 9 BG2) → 3 985 Einträge × 16 bit = 63 760 bit → **2 RAMB36** (2 × 2K×18), kein
Modulo-Werk, Inhalt per Skript aus derselben CSV wie die Simulation (L/S). Nur RV0-Zeilen: 1 458 Einträge → 1 RAMB36.
Allgemein (alle 8 Sätze beider BG): 4 104 Einträge, 8 mehr als 2 × 2048 → 2,5 Kacheln + Modulo-Werk ≈ 50 LUT (S).
Zweiport wie heute `hnap_ilv_rom` (`fpga/rtl/hnap_ilv_rom.v:3-7`): Port a Kodierer, Port b Decoder. Dazu eine
Stufentabelle 16 × ≈ 64 bit (BG, ROM-Basis, Zc, Zeilen, k, E, Qm, Füllbits) im verteilten RAM, per AXI-Lite ladbar
(≈ 30 LUT, S).

## 4. Kodierer

Aus der Tabelle (L): die Summe der vier Kernzeilen tilgt p1…p3 und lässt P^a·p0, a = 0 (BG1 außer iLS 6; BG2 iLS 3, 7),
1 (BG2 sonst), 105 (BG1 iLS 6). Ablauf: λ_r = Σ P^s·x_c über die Informationsspalten der Zeilen 0…3; p0 = P^−a·Σλ_r;
p1…p3 durch Einsetzen (je 1–2 Rotationen + XOR); jede Erweiterungsparität hängt nur von Information und p0…p3 ab
(`nrldpc.py:108-109, 149-155`).
- **W = 8 bit je Takt:** jede Spalte doppelt abgelegt (rotiertes Lesen ohne Umbruch), zwei Bänke gerade/ungerade
  Worte, 8-bit-Trichterschieber; 2 · 4 896 bit → 2 RAMB18 = **1 Kachel** (reicht auch für alle Spalten bei IR,
  2 · 14 976 bit). Takte (S): Kanten·⌈Zc/8⌉ ≤ 2 034 (L, Nr. 114) + Kern ≈ 9·18 + Eingabe 420 Bytes + Ausgabe 4 032 Bits
  ≈ **6 650**; Frist `LATCH_LEAD` 2 Symbole = 53 125 Takte (`ARCHITEKTUR.md:1204`) → 13 %. Bitseriell ≈ 22 000 (41 %).
- Aufwand (S): Trichterschieber 16, XOR-Akku 8, zwei Adressrechner mod Zc 50, Kernsteuerung 60, Byte-Eingang 40,
  Ausgabe 40, Ablauf/Auftrag 100 → ≈ 330, gerundet **≈ 400 LUT, ≈ 300 FF, 0 DSP**.
- Ausgabe durch den Bitverschachteler (`nrldpc.py:113-116`): e[i·E/Qm + j] → f[i + j·Qm], zwei Zähler statt
  `hnap_ilv_rom` Port a; `tx_bit_ram` 16384 × 1 (`hnap_tx_coder.v:30`) und Mapper bleiben. Für IR kodiert der Sender
  aus der Nutzlast neu (kein Sendepuffer).

## 5. Aufwand gegen Reserve

Ist (`impl_utilization.rpt:35,40,106,121`): 21 183/53 200 LUT, 21 557/106 400 FF, 55,5/140 Kacheln, 35/220 DSP →
frei 32 017 LUT, 84 843 FF, 84,5 Kacheln, 185 DSP. Die Zeitreserve 0,213 ns gilt für `rx_clk` (Vorgabe 4,000 ns =
250 MHz, ADI-LVDS-Schnittstelle, Pfad `tx_data_0_reg` → ODDR ohne Logikstufe, `impl_timing.rpt:154,166,6809-6818`),
**nicht** für den PHY: `clk_fpga_0` (10 ns) hat +0,338 ns (`impl_timing.rpt:164`), schlechtester Pfad in
`hnap_demap_soft` (8,704 ns, 9 Logikstufen, `impl_timing.rpt:235-244`) – genau der Block, der sich für LDPC ändert.
(`summary.txt:16` lut = 25 879 zählt doppelt genutzte LUT zweimal: 20 411 + 5 468, `impl_utilization.rpt:77,80`.)

Decoderspur (S): R rekonstruieren 10, Q = L − R 12, |Q| 8, min1/min2/Index 30, Vorzeichen 5, Q-FIFO 8, α/Sättigung 12,
R_neu 10, L_neu 12, Parität 4 → ≈ 110, mit Pipeline ≈ 150 LUT, ≈ 200 FF. Steuerung (S): 4 Bankadressen mod Zc 100,
zwei Rotatoren 64, Schichtablauf/ROM 80, Einlesen mit Ratenrückgewinnung und HARQ-Summe 120, Ausgabe 40, Abbruch 30,
Auftrag 150 → ≈ 600 LUT, ≈ 600 FF. Decoder 4·150 + 600 = 1 200 LUT, +25 % → **1 500 LUT, 1 750 FF** (Viterbi P = 8:
1 308 LUT, `ARCHITEKTUR.md:1185`).

| Variante A: RV0, Chase-HARQ, H = 8 | LUT | FF | Kacheln | DSP |
|---|---:|---:|---:|---:|
| LDPC-Decoder P = 4 | ≈ 1 500 | ≈ 1 750 | 4 | 0 |
| Basisgraph-ROM (TX + RX), Stufentabelle | ≈ 40 | 0 | 2 | 0 |
| LDPC-Kodierer W = 8 | ≈ 400 | ≈ 300 | 1 | 0 |
| Demapper: Gewicht je Zelle (§6 Nr. 2) | ≈ 50 | ≈ 50 | 0 | 1 |
| HARQ-Puffer 8 Blöcke (§6.1) | ≈ 20 | ≈ 20 | 8 | 0 |
| entfällt `hnap_viterbi27` (OOC, `ARCHITEKTUR.md:1185`) | −1 308 | −1 137 | −5,5 | 0 |
| entfällt `hnap_ilv_rom` (`impl_utilization_hier.rpt:187`) | −10 | 0 | −6 | 0 |
| **netto → Belegung danach** | **+692 → 41,1 %** | **+983 → 21,2 %** | **+3,5 → 59 = 42,1 %** | **+1 → 16,4 %** |

Variante B (IR RV0+RV2, H = 8): APP-RAM +2, R-RAM +8, HARQ-Puffer +8 Kacheln, ≈ +100 LUT → netto ≈ +790 LUT,
+21,5 Kacheln → 77 von 140 = 55 % (S). Der Hierarchiebericht endet bei Tiefe 8: `u_be` zeigt 3 447 LUT, 2 998 FF,
7 RAMB36, 6 RAMB18, 3 DSP (`impl_utilization_hier.rpt:196`); davon 5 RAMB36 + 1 RAMB18 Viterbi (`ARCHITEKTUR.md:918`)
und 2 RAMB36 Softpuffer (`hnap_softbuf.v:23`). Die LUT des Viterbi nach dem Verdrahten weist er nicht aus, daher die
OOC-Zahl. Nicht eingerechnet: Dekoder für die Steuerkanäle (§7 Nr. 5).

## 6. Einfügestelle und Schnittstellen

```
Zellen → hnap_cellfifo → hnap_demap_soft (+ Gewicht) ──Adresse i·E/Qm + j──► hnap_softbuf (Bank A/B)
   HARQ-Puffer ◄──► Einlesen/Ratenrückgewinnung (1 Wert/Takt, ohne ROM) ──► APP-RAM, 4 Bänke
   Basisgraph-ROM Port b ──► Schichtablauf ──► 4 Spuren ◄──► R-RAM, Abbruch
   Bytes aufsteigend ──► hnap_descr_crc ──► hnap_rxq_pack ──► hnap_rxq ──► AXI-Lite ──► ARM
```
Der Decoder ersetzt `hnap_viterbi27` in `hnap_rx_backend` (`hnap_rx_backend.v:4-7`); die Kette davor und dahinter bleibt.
1. **Demapper → Softpuffer:** Schreibadresse nach dem Bitverschachteler statt sequenziell (`hnap_demap_soft.v:9-10`);
   der Leseweg über `hnap_ilv_rom` Port b (`hnap_rx_backend.v:54-55`) entfällt.
2. **Softwert-Bedeutung:** heute nur I/Q als Eingang (`hnap_demap_soft.v:8`), Softbits nach liquid-Formel 0…255
   (`ARCHITEKTUR.md:916`), keine Zuverlässigkeit je Zelle. LDPC braucht Max-Log-Werte geteilt durch N0 je Zelle wie
   `qam.py:48` mit N0/|H|² aus `schlitz.py:115-117` → Gewichtseingang vom Entzerrer, 1 Multiplizierer (S); LLR > 0 =
   Bit 0 (`nrldpc.py:7`).
3. **Auftrag:** MCS 3 → 4 bit (`job_mcs[2:0]` `hnap_rx_backend.v:96`, `h_mcs[2:0]` `hnap_rxq_pack.v:26`, dazu
   USERTAB/DLCTRL); neu HARQ-Nummer, RV, „neue Daten“; statt `{n_steps, punct}` (`hnap_viterbi27.v:52-53`) ein Index
   in die Stufentabelle.
4. **Softpuffer frei** schon nach dem Einlesen (≤ 4 896 Takte bei RV0) statt mit dem letzten Ausgangsbyte
   (`hnap_rx_backend.v:50-52`) – entspannt das Ping-Pong.
5. **Ausgang** wie beim Viterbi (`out_valid/out_data/out_last/out_ready`, Bytes aufsteigend, `hnap_viterbi27.v:31`);
   `hnap_descr_crc` prüft weiter CRC16 (5G-Regel: CRC16 bis 3 824 bit, TS 38.212 §7.2.1 – aus dem Standard, nicht aus
   einer Projektdatei). Neu im Paketkopf: Durchläufe, Syndrom erfüllt (für die Ratenwahl) → Format `ARCHITEKTUR.md` §8.3.
6. **FEC-Job** (`hnap_rx_backend.v:57-68`) auf den LDPC-Auftrag umstellen: Vergleich PL gegen Festkommamodell am Gerät.

### 6.1 Wiederholung mit Zusatzredundanz – Speicher für ausstehende Blöcke
H = Blöcke einer Empfangsrichtung, die auf eine Wiederholung warten = Schlitze je HARQ-Umlauf, unabhängig von der
Nutzerzahl. Beispiel H = 8 (Wiederholung spätestens zwei Unterrahmen später, Annahme). 8 bit je Position; Positionen
(L) mit Startpunkten k0 = ⌊{17, 33, 56}/66⌋ (BG1) bzw. ⌊{13, 25, 43}/50⌋ (BG2) des Ringpuffers nach TS 38.212
Tab. 5.4.2.1-2 (aus dem Standard, gegen keine Projektdatei geprüft):

| Verfahren | Positionen je Block (max.) | je Block | H = 8 | H = 16 |
|---|---:|---:|---:|---:|
| Chase (RV0 wiederholt; Decoder unverändert) | E = 4 032 | 32 256 bit → 1 RAMB36 | 8 | 16 |
| IR RV0+RV2 (Decoder 31–43 Zeilen, P = 4 nötig) | 8 064 | 64 512 bit → 2 RAMB36 | 16 | 32 |
| IR alle vier RV (voller Ringpuffer 14 208) | 13 056 (Nr. 113) | 104 448 bit → 4 RAMB36 | 32 | 64 |

Beim Einlesen Softpuffer + HARQ-Puffer addieren, ins APP-RAM und zurück in den HARQ-Puffer schreiben; bei CRC gut
freigeben. Für großes H Ablage im DDR über AXI-HP (heute nur AXI-Lite, `ARCHITEKTUR.md:1229`) – nur falls nötig.

## 7. Risiken und vor dem RTL in der Simulation zu klären

1. **Festkommamodell** von `nrldpc.dekodiere` (in eigener Datei abgeleitet): 6/8/5 bit, α = 0,75 bzw. 13/16, Füllbits
   +127; Schwellenverlust bei 1 % Blockfehlern gegen Gleitkomma je Stufe; Skalierung Kanal-LLR → 6 bit je Modulation.
2. **Durchläufe:** Blockfehler über max_it 10/15/20 an den Arbeitspunkten; Mehrdurchlauf durch den Abbruch §2.6.
3. **Gewichtung** |H|²/N0 im Mehrwegekanal (`schlitz.kanal`) mit und ohne – entscheidet, ob §6 Nr. 2 Pflicht ist;
   zugleich Zeitrisiko, weil dort der kritische Pfad des PHY liegt (§5).
4. **Chase gegen IR** (Gewinn je Stufe) – entscheidet R-RAM (2 oder ≈ 10 Kacheln) und HARQ-Puffer (H oder 2H).
5. **Steuerkanäle** (heute Faltungskode, DLCTRL 128, sonst 64 Softbits, `hnap_softbuf.v:5`): kleinen Viterbi behalten,
   LDPC mit kleinem Zc (bei ungeradem Zc P = 1) oder ein anderer Kode (5G: Polar) – offen, nicht eingerechnet.
6. **Schlitzgröße:** die Leiter rechnet mit 504 Zellen, `schlitz.py:40-43` ergibt 13 · 36 = 468 bzw. 13 · 38 = 494
   Datenzellen → E und Takte um bis zu 7 % kleiner (468/504 = 0,93, S); Tabelle §1 dann neu rechnen.
7. **Pipeline** d + 8 Takte je Schicht ist angenommen (S); trifft vor allem Nr. 100 (34 Schichten), Reserve reicht.
8. **HARQ-Umlauf H** hängt am MAC-Entwurf (offen).
