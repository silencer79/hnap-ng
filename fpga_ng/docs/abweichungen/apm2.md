# Abweichungen und Präzisierungen – AP-M2 (Festkomma-Golden-Model Empfangs-Backend)

Stand: 2026-11-23. Bezug: `ARCHITEKTUR.md` (ARCH) §1.3, §6.1, §6.6, §11 Nr. 9; `IMPLEMENTIERUNGSPLAN.md` (PLAN) §3 AP-M2,
AP-17, AP-18, AP-23. ARCH und PLAN wurden nicht geändert. Alle Zahlen stammen aus `tb/apm2/run.py` bzw.
`tb/apm2/sweep_guard.py`; das Protokoll ist `tb/apm2/RESULT.md`.

Normativ ist ab hier `model/hnap_fxp/{demap, deint, viterbi, crc, rx_backend}.py` (ARCH §6: „Normativ für jede Wortbreite
und Rundung ist das Festkomma-Golden-Model“). Dieses Dokument sagt, was das Model gegenüber dem Text von ARCH festlegt.

## 1. Soft-Demapper (Präzisierung von ARCH §6.6 `hnap_demap_soft`)

ARCH nennt die Formeln der Referenz in Gleitkomma. Das Model rechnet ausschließlich in Ganzzahlen.

**Eingang:** entzerrte Zelle `(I, Q)`, je Komponente s16.13 (unverändert ARCH §6.1). Die Float-Zellen der Vektoren werden
mit `floor(x · 8192 + 0,5)`, sättigend auf s16, quantisiert (`demap.quantize_cell`).

**QPSK** – exakt gleich der Bibliothek für alle 65 536 Werte einer Komponente `n` (gemessen, RESULT K8):

```
u    = 162 560 − 29·n                         (127 − 185,6·n/8192 = u/1280)
soft = 0                      für u ≤ 0
     = min(255, floor(u/1280)) sonst           floor(u/1280) = floor((u >> 8)/5)
soft[0] aus Q, soft[1] aus I;   sym = (I > 0 ? 0 : 1) + (Q > 0 ? 0 : 2)
```

Die Float-Rechnung der Referenz (`((−2·x)·5,8f)·16 + 127`, Abschneiden zur Null) weicht von der exakten rationalen
Rechnung an keiner der 65 536 Stellen ab; das ist gemessen, nicht hergeleitet.

**QAM 16/64/256** (`m = bps/2`, `L = 2^m`, `α = 1/√A2`, `A2` = 10 / 42 / 170):

| Größe | Festlegung | Format |
|---|---|---|
| Schwellen je Achse | `TH[k] = floor(2k·α·8192)`, `k = −(L/2−1) … L/2−1` | s16 (wie die Zelle) |
| harte Entscheidung | `b` = Anzahl der `TH[k]` mit `n > TH[k]`; Gray-Index `g = b ^ (b >> 1)`; `sym = (g_I << m) \| g_Q` | – |
| Stufenwert | `C = sign · round(\|Stufe\| · α · 2^FP)`, Stufe `= 2b − L + 1`, `FP = 13 + G = 20` | s22.20 |
| Abstand | `d(n) = (I·2^G − C_I(n))² + (Q·2^G − C_Q(n))²`, **exakt**, kein Abschneiden | u46 (Einheit 2⁻⁴⁰) |
| `dmin`-Start | `8 << 2·FP` | – |
| harter Punkt | `dmin_{Bit k von sym}[k] = d(sym)` – Zuweisung ohne Minimum (so die Referenz; für Zellen mit `d > 8` weit außerhalb der Konstellation entstehen dadurch „verkehrt“ gesättigte Softbits, die das Model mitmacht) | – |
| Nachbarn | 4 Einträge aus `rtl/rom/softtab_<M>.hex`, Minimum mit striktem `<` | – |
| Softbit | `clip(trunc0(((dmin0 − dmin1)·KG + (127 << S)) / 2^S))`, `KG = 78 643`, `S = 2·FP + 12 − bps` | u8 |

`KG / 2^(12−bps)` ersetzt `γ·16 = 19,2·2^bps` (relativer Fehler 2,5·10⁻⁶, also < 4·10⁻⁴ LSB im ungesättigten Bereich);
derselbe 17-bit-Faktor gilt für alle drei Modulationen. `trunc0` = Abschneiden zur Null wie der C-Cast.

Die Schwellen bilden die schrittweise Näherung der Referenz (`modem_demodulate_linear_array_ref`, `v == 0` zählt als
negativ) nach: für alle 65 536 Werte beider Komponenten und alle drei Modulationen ist die harte Entscheidung gleich der
Bibliothek (gemessen, K8).

Jede dazu arithmetisch gleichwertige Schaltung ist zulässig, zum Beispiel
`d(n) = |r|² − 2·(I·C_I + Q·C_Q)·2^G + C_I² + C_Q²` (Produkte 16 × 22 bit, `C²` aus einer kleinen Tabelle) und das
Begrenzen von `dmin0 − dmin1` auf den ungesättigten Bereich vor der Multiplikation mit `KG`.

Die Konstanten stehen als `$readmemh`-Vorschlag in `tb/apm2/rom_request/demap_th_<M>.hex` (Schwellen, aufsteigend) und
`demap_lvl_<M>.hex` (Stufenwert je Gray-Index der Achse); erzeugt mit `python3 model/hnap_fxp/rx_backend.py tables <ziel>`.
`rtl/rom/` gehört AP-01 und ist nicht angefasst.

## 2. Messreihe Schutzbits G

`python3 tb/apm2/sweep_guard.py`; Vergleich mit `modem_demodulate_soft` der Bibliothek bei identischem s16.13-Eingang.
Menge A: 100 000 Punkte aus `vectors_ext/demap` (|x| ≤ 1,5), Menge B: 100 000 Zufallspunkte über den vollen s16-Bereich
(|x| < 4). Je Feld: größtes |Δ| und Anteil der Softbits ≠ Referenz. Die harte Entscheidung war in allen Läufen gleich.

| G | FP | Stufenwert | QAM16 A | QAM16 B | QAM64 A | QAM64 B | QAM256 A | QAM256 B |
|---:|---:|---:|---|---|---|---|---|---|
| 0 | 13 | s15 | 1, 0,5670 % | 1, 0,7700 % | 1, 0,4483 % | 1, 0,7048 % | 1, 0,6866 % | **3**, 0,6355 % |
| 1 | 14 | s16 | 1, 0,0943 % | 1, 0,1895 % | 1, 0,2695 % | 1, 0,3025 % | 1, 0,4158 % | 1, 0,2085 % |
| 2 | 15 | s17 | 1, 0,0943 % | 1, 0,1895 % | 1, 0,1275 % | 1, 0,2195 % | 1, 0,1724 % | 1, 0,1151 % |
| 3 | 16 | s18 | 1, 0,0257 % | 1, 0,0257 % | 1, 0,0607 % | 1, 0,0325 % | 1, 0,0867 % | 1, 0,0844 % |
| 4 | 17 | s19 | 1, 0,0210 % | 1, 0,0250 % | 1, 0,0222 % | 1, 0,0168 % | 1, 0,0354 % | 1, 0,0730 % |
| 5 | 18 | s20 | 0, 0 % | 1, 0,0182 % | 1, 0,0160 % | 1, 0,0135 % | 1, 0,0288 % | 1, 0,0220 % |
| 6 | 19 | s21 | 1, 0,0090 % | 1, 0,0095 % | 1, 0,0047 % | 1, 0,0087 % | 1, 0,0191 % | 1, 0,0181 % |
| **7** | **20** | **s22** | 1, 0,0057 % | 1, 0,0057 % | 1, 0,0070 % | 1, 0,0098 % | 1, 0,0077 % | 1, 0,0169 % |
| 8 | 21 | s23 | 1, 0,0105 % | 1, 0,0047 % | 1, 0,0077 % | 1, 0,0047 % | 1, 0,0045 % | 1, 0,0156 % |
| 10 | 23 | s25 | 1, 0,0105 % | 1, 0,0047 % | 1, 0,0077 % | 1, 0,0047 % | 1, 0,0063 % | 1, 0,0150 % |
| 12 | 25 | s27 | 1, 0,0105 % | 1, 0,0047 % | 1, 0,0077 % | 1, 0,0047 % | 1, 0,0063 % | 1, 0,0150 % |

Befund:

- G = 0 (Stufenwerte auf dem Zellenraster) reißt die 1-LSB-Schranke bei 256-QAM für Zellen weit außerhalb der
  Konstellation (Fehler ∝ Abstand · Rundungsfehler des Stufenwerts · γ·16 = 4915).
- Ab G ≈ 7 ändert sich nichts mehr: der Rest (0,005…0,017 %) ist die Float-Rundung der **Referenz** selbst
  (`d` in `float`, Abschneiden per `(int)`), nicht ein Fehler des Models. Gewählt ist **G = 7**: kleinster Wert auf diesem
  Sockel, Stufenwert 22 bit (passt mit der 16-bit-Zelle in einen 25 × 18-Multiplizierer).
- Jedes G ≥ 1 hielte das Abnahmekriterium; ein kleineres G spart je Bit 2 Bit Abstandsbreite. Eine Änderung ist eine
  Änderung des Models (`demap.GUARD`) und braucht einen neuen Lauf von `tb/apm2`.

## 3. Vergleichsmodus `COMPAT.last_cell_erasure` (Präzisierung von ARCH §6.6, §11 Nr. 9, PLAN „letzte `bps` Positionen“)

Die Referenz verlässt `phy_demod_soft`, sobald `written + bps >= num_llr` (`H/phy/phy_common.c:184`). Geschrieben sind
dann `W = bps · ceil((num_llr − bps)/bps)` Softbits; die Positionen `W … num_llr−1` sind uninitialisiert.

| Kanal | `num_llr` | `W` | 127 im Vergleichsmodus | liest der Dekoder sie? |
|---|---:|---:|---|---|
| MCS 0 | 1008 | 1006 | 1006–1007 | ja (Deinterleaver verteilt sie) |
| MCS 1 | 1000 | 998 | 998–999 | ja (letztes Byte bleibt am Platz) |
| MCS 2 | 2016 | 2012 | 2012–2015 | ja |
| MCS 3 | 2008 | 2004 | 2004–2007 | ja |
| MCS 4 | 3024 | 3018 | 3018–3023 | ja |
| MCS 5 | 3016 | 3012 | 3012–3015 (**4**, nicht `bps` = 6) | ja |
| MCS 6 | 4032 | 4024 | 4024–4031 | ja |
| DLCTRL | 128 | 126 | 126–127 | nein (Dekoder liest 108) |
| ULCTRL | 64 | 62 | 62–63 | nein (Dekoder liest 60) |
| Sync-Info, RACH | 64 | 64 | – (eigene Schleife ohne Abbruch, `phy_ue.c:330-336`, `phy_bs.c:418-424`) | – |

Model: `rx_backend.demap_channel(..., compat=True)` setzt genau diese Positionen auf 127. Ohne Vergleichsmodus
(`compat=False`, Vorgabe der PL nach ARCH §11 Nr. 9) werden alle `ceil(num_llr/bps)` Zellen demoduliert; bei MCS 5
liefert die 503. Zelle 6 Softbits, von denen die ersten 4 in den Puffer passen (die beiden letzten gehören zu den
Füllbits des Repack, D09 §10 Nr. 10). Die übrigen Softbits sind in beiden Modi gleich.

**Abweichung der Basisvektoren von D09 §7.3:** In `ref/vectors` stehen an den Positionen ab `W` nicht überall 127
(kleine Puffer kommen aus dem glibc-tcache und tragen alten Inhalt; AP-H1 OFFEN 1 und 2). Betroffen sind MCS-0-Slots und
alle ULCTRL-Datensätze; Zahlen in RESULT K4. Die Testbench vergleicht deshalb gegen die Basis nur die geschriebenen
Positionen und zählt die übrigen; den Vergleich über die volle Länge ohne Maske fährt sie gegen die `inject`-Sätze aus
AP-H1 (`inj_dl_*`, `inj_bs_loop_*`), deren Zellen bytegleich zur Basis sind und die an den Positionen ab `W` definiert
127 tragen (RESULT K4b). AP-18 und AP-23 sollten gleich verfahren.

## 4. Toleranzen gegen die Float-Referenz (Präzisierung von PLAN „QPSK exakt, QAM |Δ| ≤ 1 LSB“)

- **Identischer Eingang** (Bibliothek bekommt dieselbe s16.13-Zelle): QPSK exakt, QAM |Δ| ≤ 1, harte Entscheidung
  immer gleich. Das ist die Eigenschaft des Models (RESULT K8).
- **Referenz mit unquantisiertem Float** (alle Vektordateien): die Rundung auf s16.13 kommt hinzu.
  QPSK: nicht gesättigte Softbits können um 1 abweichen (Verschiebung ≤ 185,6·2⁻¹⁴ = 0,011 LSB). In den Sätzen des PLAN
  (rauschfrei) 0 Fälle; in den Sätzen mit 35 dB SNR 1 Fall von 19 164; in gleichverteilten Punkten 0,23 % der Softbits.
  QAM: |Δ| ≤ 1, solange die harte Entscheidung gleich bleibt; liegt der Float-Punkt näher als ein halbes LSB an einer
  Schwelle, kippt sie, das Model benutzt dann eine andere Nachbarliste und die Schranke ist nicht mehr herleitbar. In den
  Vektorsätzen 0 Fälle; in 400 000 gleichverteilten Punkten je Modulation 30 (16-QAM), 57 (64-QAM), 110 (256-QAM), bei
  QPSK 6 – jeder ist in K9 einzeln als Schwellen-Fall nachgewiesen, und gemessen bleibt auch dort |Δ| ≤ 1.
- Für AP-18 („Ebene C: QPSK exakt“) heißt das: gegen `r1 → r2` und `b1 → b2` der Basis erfüllbar, gegen die
  Demapper-Vektoren mit Float-Eingang nur mit der hier beschriebenen Toleranz bzw. über `demap_ref`.

## 5. Deinterleaver, Depunktierung, Viterbi, CRC

- **Deinterleaver:** normativ ist der Tabellenweg `dec[i] = soft[tab[i]]` mit der Vorwärtstabelle (ARCH §1.3 Nr. 1);
  `deint.forward_table(n)` leitet sie aus `interleaver_encode` her und ist gleich `rtl/rom/ilv_tab.hex`,
  `tables/intlv_perm_mcs*.txt` und `liquid_dump/il_perm_*.txt` (16 104 Einträge). Die Adressierung
  `ilv_base[mcs] + i` aus AP-01 passt dazu.
- **Depunktierung:** Matrix `[1 1 0; 1 0 1]`, Spalte `p = t mod 3` je Trellis-Schritt `t` (läuft über den Tail weiter),
  Lücke = 127. Bei r = 1/2 liest der Dekoder die ersten `2·(8n+6)` Softbits; die letzten 4 des Blocks (Füllbits) nicht.
- **Viterbi:** unverändert ARCH §6.6 / D04 §6.5. `viterbi.decode()` (skalar) ist normativ, `decode_batch()` (numpy) und
  `model/c/vit_ref.c` sind dagegen und gegen die Referenz geprüft (18 000 Stressblöcke, alle `r3`/`b3`-Datensätze).
- **CRC/Descrambler/DLCTRL:** `crc.py`. DLCTRL-Auswertung wie `H/phy/phy_ue.c:203-239`: Broadcast (Nibble 1) hat
  Vorrang vor der eigenen Nutzernummer; bei CRC-Fehler sind alle Zuweisungen 0.

## 6. Schnittstelle für AP-17, AP-18, AP-23

```
python3 model/hnap_fxp/rx_backend.py <satz> <ziel> [--no-compat] [--userid N]
```

`<satz>` enthält `r1_rxfreq.txt` (UE-Empfang, dazu `dl_assign.txt` für die MCS je Slot) oder `b1_bs_rxfreq.txt`
(BS-Empfang, UL-MCS aus der Zeile `mcs N` in `cfg.txt`). Geschrieben werden im Format D09 §8.2 (Kopf
`sf= sym= kind= slot= mcs= [user=] [dec_len=] len=`, mit `tools/vec2hex.py` wandelbar):

| Datei | Inhalt | `vec2hex -f` |
|---|---|---|
| `m1_cells_q.txt` | Zellen des Kanals in Demapper-Reihenfolge, `I Q` s16.13 | `s16,s16` |
| `m2_llr.txt` | Softbuf-Inhalt (Softbit `p` an Adresse `p`) | `u8` |
| `m3_fecin_soft.txt` | Dekodereingang in Codebit-Reihenfolge (Datenslot: `m2[tab[i]]`) | `u8` |
| `m4_dec_bytes.txt` | dekodierte Bytes (DLCTRL/Sync-Info noch gescrambelt) | automatisch `h8` |
| `m5_result.txt` | Text: Klartext nach Descrambler, `crc_ok`, bei DLCTRL `dl= ul= ulctrl=` (0 nichts, 1 Nutzer, 2 Broadcast) | – |

Ablauf UE (`run_ue_set`, wie `_ue_rx_symbol_cb`): DLCTRL nach Symbol 1; Slot `s` nach Symbol `17 + 15·s`, nur wenn das
DLCTRL ihn dem Nutzer (MCS aus der Konfiguration) oder dem Broadcast (MCS 0) zuweist; in Subframe 0 statt Slot 3 die
Sync-Info. Ablauf BS (`run_bs_set`, wie `_bs_rx_symbol_cb`): UL-Slot nach Symbol 13/28/47/62, wenn zugewiesen; ULCTRL nach
jedem gelieferten Symbol 30/32. Der RACH-Kanal ist nicht enthalten (Zellen stehen nicht in `b1`).

Softbuf-Größen: Datenslot `8·enc` (1008…4032), DLCTRL 128, übrige Steuerkanäle 64 – passt in den Steuerbereich
128 × 8 aus ARCH §6.6.

## 7. Was in ARCH nachzuziehen wäre (nicht editiert)

| Stelle | Heute | Model |
|---|---|---|
| §6.6 `hnap_demap_soft` | Float-Formeln, „an den letzten `bps` Positionen 127“ | Ganzzahlformeln aus §1; Positionen ab `W` aus §3 (MCS 5: 4 Positionen; DLCTRL, ULCTRL je 2) |
| §6.1 | entzerrte Zelle s16.13, Softbit u8 | unverändert; zusätzlich Stufenwert s22.20, Abstand u46, Faktor `KG` u17 |
| §11 Nr. 9 | „letzte Zelle je Slot nicht demoduliert“ | gilt auch für DLCTRL und ULCTRL (dort ohne Wirkung auf den Dekoder) |
| D09 §7.3 | „stehen in den Vektoren als 127“ | gilt nur für große Puffer und für `vectors_ext`; siehe §3 |
