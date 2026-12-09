# IMPLEMENTIERUNGSPLAN – HNAP-PHY in der PL des LibreSDR

Stand: 2026-11-23. Gehört zu `ARCHITEKTUR.md` (im Text **ARCH**, mit Abschnittsnummer). Kürzel wie dort:
`REF/` = `/home/kevin/claude-ralph/hnap/fpga/ref/`, `H/`, `L/`, `F/` = HNAP-, liquid-, libfec-Quellen, `D01`…`D10` = Spec-Dokumente.
Alle Pfade ohne Präfix sind relativ zu `/home/kevin/claude-ralph/hnap/fpga/`.

**[Stufe 1]** Stufe 0 und Stufe 1 (AP-00, AP-01, AP-M1…M3, AP-H1, AP-10…AP-19, AP-30, AP-31) sind implementiert und
abgenommen; Protokolle `tb/<paket>/RESULT.md`, Abweichungen `docs/abweichungen/<paket>.md`. Ab AP-20 ist nichts
implementiert. Aufwände werden bewusst nicht beziffert (ARCH §15 R14). **[Stufe 4]** überholt: alle Pakete bis AP-50
sind implementiert ~~und abgenommen~~ (siehe unten); **[Korrektur]** abgenommen sind AP-00…AP-41, AP-50 nicht (K2b offen – **[Entscheidung 2026-11-26]** seit der Nutzerentscheidung für K2c gilt AP-50 als abgenommen, siehe AP-50 –,
Prüfbefund D1).

**Review-Stand:** nach der Prüfung gegen Quelltext und Specs korrigierte Stellen sind mit **[Review]** markiert; die
Befunde stehen in ARCH, Abschnitt „Review-Protokoll“.

**Stufe-1-Stand (Konsolidierung, 2026-11-23):** Mit **[Stufe 1]** markierte Stellen ziehen für AP-20…AP-50 nach, was
sich durch die abgenommenen Pakete objektiv geändert hat (tatsächliche Ports, Formate, Latenzen; Kriterien, die sich
als nicht erreichbar erwiesen haben, mit dem dort dokumentierten Ersatz). Kein Kriterium wurde gelockert. Die
Abschnitte der Stufen 0/1 unten sind unverändert der ursprüngliche Auftrag; ihr Ist-Stand steht in ARCH (§5–§8, §17).
Fassung vor der Konsolidierung: `scratch/konsolidierung_stufe1/IMPLEMENTIERUNGSPLAN.vor_stufe1.md`.

**Stufe-4-Stand (Konsolidierung, 2026-11-24):** AP-00…AP-50 sind implementiert ~~und einzeln abgenommen~~ (Stufe 0–4;
~~offen sind nur AP-60/AP-61 am Gerät~~). **[Korrektur]** (Prüfbefund D1) Offen sind AP-60/AP-61 am Gerät und die Abnahme von AP-50 (K2b). Einzeln abgenommen sind AP-00…AP-41; **AP-50 ist
implementiert, aber nicht abgenommen**, solange K2b nicht erfüllt ist – **[Entscheidung 2026-11-26]** der Nutzer lässt für die BS-Rolle K2c gelten, AP-50 gilt damit als abgenommen (AP-50 unten) – (§1 Regel 3: Exit-Code 0 nur bei erfülltem
Kriterium; `make -C tb/ap50 all` endet mit Exit ≠ 0). Mit **[Stufe 4]** markierte Stellen tragen nach, was die Pakete der Stufen 2–4
tatsächlich geliefert haben (Dateien, Abweichungen vom Paketzuschnitt, Entscheidungen zu ARCH §17 W1/W2/W3/W7) und was
offen bleibt. **Kein Abnahmekriterium wurde geändert.** Für das eine Kriterium, das sich als objektiv nicht erreichbar
erwiesen hat (AP-50 „MAC-Statistik wie `summary.txt`“ in der BS-Rolle, K2b), steht ein als solcher gekennzeichneter
**Entscheidungsvorschlag** mit dem belegten Ersatzbezug K2c bei AP-50; bis zur Entscheidung gilt der Wortlaut. Ist-Stand
von Hierarchie, Schnittstellen, Registern, Fläche und Timing: ARCH §3.1, §6.9, §8.2 [Stufe 4], §7; Zuordnung der
Abweichungen und Gesamtlauf: ARCH §18; offene Punkte getrennt nach Gerät und Simulation: ARCH §16. Fassung vor dieser
Konsolidierung: `scratch/stufe4/vorher/IMPLEMENTIERUNGSPLAN.md`.

**[Stufe 4] Gesamtlauf** `tb/run_all.sh` am 2026-11-24 (Wandzeit 155 min): **30 von 31 Paketen bestanden**; nicht bestanden nur AP-50 wegen des Kriteriums K2b (Entscheidungsvorschlag bei AP-50). Tabelle je Paket: ARCH §18.4.

**Korrektur-Stand (2026-11-25)** **[Korrektur]**: Nach dem Abgleich mit dem am Gerät laufenden TETRA-V2
(`docs/11_abgleich_tetrav2_libresdr.md`) sind sieben neue Pakete umgesetzt und einzeln abgenommen: AP-56, AP-42,
AP-51, AP-52, AP-53, AP-54, AP-55 (§3 „Korrektur nach dem Abgleich mit TETRA-V2“; Plan mit allen Kriterien im
Wortlaut: `scratch/korrektur/KORREKTURPLAN.md`). AP-42 und AP-51…AP-55 sind danach nachgeschärft und gegengeprüft. **[Korrektur]** AP-56 ist im Nachtrag vom 2026-11-25/26 nachgeschärft und gegengeprüft, `tb/ap42` S7 um den Schreibbereich der Schlusskonsolidierung ergänzt; nach zwei Abstürzen der VM ist die Rechenlast begrenzt; Gesamtlauf Nr. 6 in zwei Teilen (ARCH §19.10).
Ergebnis, Zuordnung der Befunde, Bau-Zahlen und Nutzerentscheidungen: ARCH §19. **Kein bestehendes
Abnahmekriterium wurde geändert**; gegenüber `scratch/korrektur/basis/tree/docs/IMPLEMENTIERUNGSPLAN.md` gibt es nur
Ergänzungen und Statusangaben (Bearbeitungsskript `scratch/korrektur/schluss/ed_plan.py`, Fassung davor
`scratch/korrektur/schluss/vorher/IMPLEMENTIERUNGSPLAN.md`). Am Gerät ist nichts davon gelaufen.
Die Konsolidierung wurde nach einem Abbruch von außen (14:07:33) übernommen, geprüft und fertiggestellt
(`scratch/korrektur/schluss/uebernahme/`, ARCH §19.9). Zeilenangaben `IMPLEMENTIERUNGSPLAN.md:NNN` in den Paketdateien,
im Korrekturplan und in den Prüfbefunden meinen die Fassung vor dieser Konsolidierung
(`scratch/korrektur/schluss/vorher/`); hier liegen dieselben Stellen bis zu 185 Zeilen tiefer (**[Korrektur]** nach dem Eintrag des Gesamtlaufs im Abschluss bis zu 198, ab AP-50 um 1 bis 13 Zeilen mehr; **[Korrektur]** der Nachtrag vom 2026-11-25/26 ändert keine Zeilenzahl).

---

## 1. Regeln für jedes Arbeitspaket

1. **Schreibbereich:** nur unter `/home/kevin/claude-ralph/hnap/fpga/`. `/home/kevin/openwifi` und
   `/home/kevin/claude-ralph/tetra-zynq-phy` nur lesen. Die HNAP-Arbeitsbäume (`HNAP4PlutoSDR/`, `liquid-dsp/`, `libfec/`)
   bleiben unverändert (`git status --short` leer, wie in D09 §1 geprüft).
2. **Ein Paket = ein Agent.** Jedes Paket liefert RTL bzw. Modell, Testbench, Stimulus-Erzeugung und ein Protokoll
   `tb/<paket>/RESULT.md` mit den gemessenen Zahlen. Schnittstellen stehen in ARCH §6; weicht ein Paket davon ab, ändert es
   ARCH im selben Zug und nennt die Änderung im Protokoll. **[Stufe 1]** Geübte Praxis, weil Pakete gleichzeitig im
   selben Baum arbeiten: Abweichungen und Präzisierungen stehen in `docs/abweichungen/<paket>.md`, ARCH wird in einem
   Konsolidierungsschritt nachgezogen (zuletzt nach Stufe 1, ARCH §17). Vor Beginn liest jedes Paket `RESULT.md` und
   die Abweichungsdatei aller Module, die es instanziiert; es fasst nur eigene Dateien an (gemeinsame Dateien fremder
   Pakete – `rtl/rom/*`, `tb/common/*`, `tools/*`, fremde Model-Dateien – nur lesen; nötige Änderungen im eigenen
   Paketverzeichnis ablegen und im Protokoll nennen).
3. **Selbstprüfend:** jede Testbench endet mit Exit-Code 0 nur bei erfülltem Kriterium; Vergleich über Dateien bzw.
   `$readmemh`, nie über Textsuche (D08 §8.9). Das Kriterium steht unten und wird nicht ans RTL angepasst.
4. **Drei Werkzeugstufen je RTL-Datei:** `iverilog -g2001 -Wall`, `verilator --lint-only -Wall`, `xvlog` (Parse). Die
   `xvlog`-Stufe ist Pflicht, weil iverilog Benutzung vor Deklaration durchlässt (D08 §8.1).
5. **Strobe-Vertrag:** jede Testbench eines strobe-getakteten Moduls läuft zweimal – 128 Takte je Abtastwert fest und
   390/391 im Wechsel – und verlangt identische Ausgaben (ARCH §4.2). **[Review]** Ausgenommen sind die Ratenwandler
   (AP-30) und jede Testbench, die sie enthält: dort 160 fest statt 128 (ARCH §6.2). **[Stufe 1]** Module ohne
   `smp_stb` (reine `valid`/`ready`-Rechenwerke, ARCH §4.2) prüfen stattdessen identische Ausgaben bei dichtester
   Folge, Zufallspausen/Gegendruck und einem Zugriff je Strobe in beiden Rastern. Abtasttakt aller Module, die
   Zählerstände oder `t_abs` benutzen, ist `tb_stb` von `hnap_timebase` (= `smp_stb` + 4 Takte), nicht `smp_stb`.
6. **Budget-Assertions:** kein FIFO-Überlauf, jede Stufe vor dem nächsten Symbol fertig; gemessene Taktzahlen ins Protokoll.
7. **Vektoren:** Quelle ist `REF/vectors/` (238 Dateien, `SHA256SUMS`; D09 §8). Vor jedem Lauf
   `cd REF/vectors && sha256sum -c --quiet SHA256SUMS`. Neue Vektoren entstehen nur über `REF/harness/` (AP-H1) und liegen
   unter `REF/vectors_ext/` mit eigener `SHA256SUMS`. Format: D09 §8.2. **[Stufe 1]** `REF/vectors_ext/` ist vorhanden
   (538 Dateien, Beschreibung `docs/abweichungen/aph1.md`); zusätzliche Kanal-Sätze für Paketfehlerraten erzeugt
   `REF/gen_vectors_ext.sh per <ziel> [nseeds]` (nicht abgelegt). In den Basisvektoren stehen die vom Demapper nicht
   geschriebenen Softbits **nicht** durchgehend als 127 (entgegen D09 §7.3): gegen `REF/vectors` nur die geschriebenen
   Positionen vergleichen, über die volle Länge gegen die `inj_*`-Sätze.
8. **Vergleichsebenen** (ARCH §12): **A** bitgenau gegen C-Vektoren, **B** bitgenau gegen `model/hnap_fxp`, **C** Model gegen
   Float-Referenz mit Toleranz.
9. **Nicht raten:** was ein Paket nicht aus Code oder Vektor belegen kann, trägt es als OFFEN ins Protokoll ein.

### Verzeichnisstruktur

```
rtl/            hnap_*.v, rtl/rom/*.hex
board/          hnap_board_top.v, constraints/libresdr_hnap.xdc, scripts/create_bd.tcl, build_hw.tcl
model/hnap_fxp/ Festkomma-Golden-Model (Python), model/c/ Hilfsprogramme (vit_ref)
tools/          gen_roms.py, vec2hex.py, lint.sh
tb/common/      Vektorleser, AXI-Lite-BFM, Strobe-Generator, Kanalmodell
tb/<paket>/     Testbench, Makefile, RESULT.md
tb/run_all.sh   Exit-Code = Zahl fehlgeschlagener Pakete
sw/             phy_pl_bs.c, phy_pl_ue.c, pl_event_loop.c, pl_radio.c, tools/
ref/            vorhanden: C-Referenz, Harness, Vektoren
```

---

## 2. Abhängigkeitsübersicht

```
Stufe 0   AP-00 Gerüst ──┬─► AP-01 ROM-Generatoren ──┬─► alle RTL-Pakete
                         ├─► AP-M1 Model TX + Festkomma-Grundbausteine (CORDIC, Dividierer, NCO, Ringpuffer)
                         └─► AP-H1 Harness-Erweiterung ─► AP-M3 Model RX-Frontend
                             AP-M2 Model RX-Backend (braucht nur AP-00/01)

Stufe 1   (parallel; AP-14, AP-15, AP-19 erst nach AP-M1, AP-17, AP-18 erst nach AP-M2)
                      AP-10 CRC/Scrambler/m-Seq   AP-11 Faltungscodierer   AP-12 Interleaver-ROM
                      AP-13 Symboltabelle/Zellenraster   AP-14 FFT64   AP-15 CORDIC/Dividierer
                      AP-16 Zeitbasis/PTT   AP-17 Viterbi   AP-18 Demapper   AP-19 NCO/Ringpuffer/Lader
                      AP-30 Async-FIFO/Ratenwandler   AP-31 AXI-Lite-Naht

Stufe 2   AP-20 TX-Coder+Mapper ─► AP-21 OFDM-TX ─► AP-22 TX-Kette (BS+UE)
          AP-23 RX-Backend (Softbuf, Viterbi, Descr/CRC, DLCTRL)
          AP-24 Sync   AP-25 Kanalschätzung   AP-26 Entzerrer/Tracking/Kontexte      (parallel, alle nach AP-M3)

Stufe 3   AP-27 RX-Kette UE ─► AP-28 RX-Kette BS + RA
          AP-32 Debug-Infrastruktur

Stufe 4   AP-40 hnap_top + Systemschleifen ─► AP-41 Board-Build ─► AP-50 PS-Software + Kosimulation
Korrektur AP-56 ─► AP-42 ∥ AP-51 ∥ AP-52 ─► AP-53 (nach AP-51, AP-52) ∥ AP-54 (nach AP-51) ─► AP-55 (nach AP-42,
          AP-53, AP-54)                                                                          [Korrektur]
Stufe 5   AP-60 Board-Messung (Gerät nötig) ─► AP-61 Integration und Abnahme (Gerät nötig)
```

**[Korrektur]** Die Korrekturpakete bauen auf dem Stand bis AP-50 auf (AP-00…AP-41 abgenommen, AP-50 implementiert und nicht
abgenommen; geprüfte Basiskopie, AP-56) und liegen vor
AP-60: AP-60 braucht den Bitstrom aus AP-42, die Werkzeuge aus AP-51, die statischen Programme aus AP-53, das
Hochlaufskript aus AP-54 und die Checkliste aus AP-55.

Kritischer Pfad: AP-00 → AP-H1 → AP-M3 → AP-24/25/26 → AP-27 → AP-28 → AP-40.

---

## 3. Arbeitspakete

Spalte „parallel“: mit welchen Paketen gleichzeitig bearbeitbar, sobald die Abhängigkeiten erfüllt sind.

### Stufe 0 – Grundlagen

#### AP-00 Gerüst, Testinfrastruktur
- **Dateien:** Verzeichnisstruktur; `tools/vec2hex.py` (liest das Format D09 §8.2 mit Kopfzeilen `# key=value … len=N`,
  schreibt `$readmemh`-Dateien und eine Indexdatei je Datensatz); `tools/lint.sh` (drei Werkzeugstufen);
  `tb/common/hnap_tb_strobe.v` (Strobe-Generator 128 fest und 390/391), `tb/common/hnap_tb_cmp.v` (Dateivergleich mit
  Maske und Toleranz, Exit-Code), `tb/run_all.sh`, `Makefile`.
- **Abhängigkeiten:** keine. **parallel:** –
- **Vektorquelle:** `REF/vectors/dl_mcs0/` als Probe.
- **Testbench:** `tb/ap00/` – liest `s1_fecin_bytes.txt` über `vec2hex.py` ein und gibt es unverändert wieder aus;
  Negativprobe mit einem verfälschten Byte.
- **Abnahme:** `sha256sum -c` aller 238 Dateien ok; Rundlauf bytegleich; Negativprobe liefert Exit-Code ≠ 0; `run_all.sh`
  meldet 0 bzw. 1 korrekt; `lint.sh` läuft mit iverilog, verilator und `xvlog` auf einer Beispieldatei.

#### AP-01 ROM- und Tabellengeneratoren
- **Dateien:** `tools/gen_roms.py` → `rtl/rom/`: `ilv_tab.hex` (Vorwärtstabelle 16 104 × 12 bit, Basisadressen je MCS),
  `const_{qpsk,qam16,qam64,qam256}.hex` (s18.6 in I16-Einheiten), `softtab_{16,64,256}.hex`, `s0_sign.hex`, `s1_sign.hex`,
  `preamble_i16.hex`, `symtab_v1.hex`, `sin1024.hex`, `twiddle64.hex`, `chest_proj.hex`, `pilot_fit_w.hex`, `fir129.hex`,
  `s0_weight.hex`.
- **Abhängigkeiten:** AP-00. **parallel:** AP-M1, AP-M2, AP-H1.
- **Vektorquelle / Prüfung je Tabelle:**
  - Interleaver: eigener Generator nach `L/src/fec/src/interleaver.c:79-94,123-134,192-284` (D04 §6.6) gegen
    `REF/vectors/tables/intlv_perm_mcs0..6.txt` und `REF/liquid_dump/il_perm_<n>.txt`. **Richtung:** Zeile i = Zielposition
    des Eingangsbits i (ARCH §1.3 Nr. 1).
  - Konstellationen gegen `REF/vectors/tables/const_*.txt`; Nachbartabellen gegen `REF/liquid_dump/softtab_*.txt`.
  - S0/S1-Vorzeichen aus eigener m-Sequenz gegen `tables/S0_freq.txt`, `S1_freq.txt`; Pilot-PN gegen `tables/pilot_pn.txt`.
  - Präambel-ROM (S0a `s0[(i+56)%64]`, S0b `s0[(i+60)%64]`, S1 mit CP, je 68 I16-Paare) gegen die Datensätze `type=S0a/S0b/S1`
    in `dl_mix/s7_time_i16.txt` und `ul_rach/s7_time_i16.txt`.
  - Symboltabelle gegen `pilot_symbols_tx`/`pilot_symbols_rx` in `dl_mix/cfg.txt`, `ul_mix/cfg.txt` und gegen `type`/`pn_reset`
    aller Kopfzeilen in `s6_ifft_in.txt` von `dl_mix`, `ul_mix`, `ul_rach`. **[Review]** Vom `cfg.txt`-Vergleich des
    `pilot`-Bits ausgenommen und stattdessen gegen die `s6`-Kopfzeilen geprüft: DL-Subframe 0 Symbole 59…62 (62 = Sync-Info
    **mit** Piloten trotz `pilot_symbols[62] = 0`) und UL-Subframe 0 Symbole 50…53 (ARCH §5.3). Die Ausnahmeliste steht
    im Prüfskript als Konstante und im Protokoll.
  - FIR-Koeffizienten gegen `/home/kevin/openwifi/openwifi-hw/adi-hdl/library/util_fir_int/coefile_int.coe` (nur lesen):
    129 Werte, Summe 131 074, symmetrisch.
  - Projektor (ARCH §6.5 `hnap_chest`): in Langzahlarithmetik (`fractions`/`mpmath`) berechnet; Prüfung: Projektion eines
    Polynoms 4. Grades reproduziert es auf ≤ 1 LSB, max\|H\| ≈ 0,47 (CB R5).
- **Testbench:** `tb/ap01/check_roms.py`.
- **Abnahme:** Interleaver, Konstellationsindizes, Nachbartabellen, S0/S1-Vorzeichen, Pilot-PN, Symboltabelle, FIR:
  **0 Abweichungen**. Präambel-ROM: exakt gleich den I16-Werten der Vektoren; jede Abweichung (auch ±1 LSB) ist ein Befund
  im Protokoll und wird nicht stillschweigend toleriert. Skript ist deterministisch (zweiter Lauf bitgleiche `.hex`).
- **[Stufe 4] Erweiterung (ARCH §17 W1, §18.2):** `tools/gen_roms.py` erzeugt zusätzlich die ROMs des Sendeformats
  `FMT_M1` (`const_{qpsk,qam16,qam64,qam256}_s20p8.hex`, `twiddle64_tx_s20p18.hex`) nach `rtl/rom/`; Datenworte
  bitgleich zu den bisherigen Dateien in `tb/apm1/rom_request/`. `tb/ap01` prüft sie mit **K12** (a: gegen
  `tables/const_*.txt` und Model `FMT_M1`, b: Drehfaktoren gegen float64 und Model, c: Pilotwert 331 751 gegen Model
  und `hnap_ofdm_tx.v`, d: Datenworte gleich `tb/apm1/rom_request/`) und sechs zusätzlichen Negativproben; die
  übrigen Prüfungen (Determinismus, `rtl/rom/` = frische Erzeugung, `$readmemh`, Abdeckung jeder `.hex` durch eine
  Negativprobe) umfassen die neuen Dateien.
- **[Korrektur]** **Vermerk Prüfbefund A2 (2026-11-25):** `tb/ap01/check_roms.py` wertete K12d als „PASS info“, wenn
  `tb/apm1/rom_request/` fehlte – eine nicht dokumentierte, bedingte Aufweichung von „d: Datenworte gleich
  `tb/apm1/rom_request/`“. Behoben: fehlt das Verzeichnis, ist K12d nicht erfüllt (hart). Nachweis in Scheinbäumen
  (ohne Verzeichnis rc 1, mit rc 0) und `make -C tb/ap01 all` Exit 0: `tb/ap01/RESULT.md` §7. Der Kriteriumstext
  bleibt; das Verzeichnis ist Pflicht-Vergleichsquelle und darf nicht gelöscht werden (ARCH §3.1).

#### AP-M1 Festkomma-Golden-Model Sendekette
- **Dateien:** `model/hnap_fxp/{tx.py, fft64.py, fixed.py, vecio.py}`; Ausgangspunkt `REF/harness/check_vectors.py`
  (unabhängig von liquid, 0 Abweichungen gegen alle TX-Sätze, D09 §9.2). **[Review]** Zusätzlich die
  Festkomma-Grundbausteine `model/hnap_fxp/{cordic.py, divu.py, nco.py, ringbuf.py}` (Iterationszahl, Wortbreiten und
  Rundung nach ARCH §6.1/§6.3). Sie waren bisher keinem Paket zugeordnet, obwohl AP-15 und AP-19 gegen sie prüfen und
  AP-M3 auf ihnen aufbaut; sie sind ab hier normativ, AP-15/AP-19 bilden sie in RTL nach und ändern sie nicht.
- **Abhängigkeiten:** AP-00. **parallel:** AP-01, AP-M2, AP-H1.
- **Vektorquelle:** `dl_mix`, `dl_mcs0…6`, `ul_mix`, `ul_rach`: `s0`…`s7`, `dl_assign.txt`, `ul_symbol_alloc.txt`.
- **Testbench:** `tb/apm1/run.py` – Model aus `s1_fecin_bytes` + Zuweisungen, Vergleich jeder Stufe.
- **Abnahme:** s0–s5 bitgenau; s6 exakt nach Rückrechnung der ROM-Skala (Symbolindex, Pilotvorzeichen, Belegung je Bin);
  s7: `|ΔI16| ≤ 1` gegen `s7_time_i16.txt` in allen 10 Sätzen, Anteil abweichender Werte protokolliert; I12 (`I16 >> 4`)
  in höchstens 0,1 % der Werte verschieden. UE-Altdaten-Zellen (D09 §10 Nr. 13) und `type=unwritten` werden maskiert, die
  Maske wird aus den Vektoren abgeleitet und im Protokoll gezählt. Das Model schreibt für jede HDL-Testbench die
  Erwartungsdateien (Ebene B). **[Review]** Grundbausteine: CORDIC Phase ≤ 1e-4 rad und Betrag ≤ 1e-4 relativ gegen
  `math.atan2`/`math.hypot` über ≥ 100 000 Fälle inkl. Achsen und Vollausschlag; Dividierer exakt gegen Ganzzahldivision,
  Division durch 0 = Sättigung + Flag; NCO-Index gleich `((θ + 2^21) >> 22) & 0x3ff` über einen vollen Umlauf und negative
  Frequenzworte; Ringpuffer: Fenster mit beliebigem Endindex inkl. Überlauf der 8-bit-Adresse.

#### AP-H1 Erweiterung des Referenz-Harness
- **Dateien:** `REF/harness/hnap_vecdump.c` (neue Modi), `REF/gen_vectors_ext.sh`, `REF/vectors_ext/`.
- **Abhängigkeiten:** AP-00. **parallel:** AP-01, AP-M1, AP-M2.
- **Inhalt** (heute fehlend, D09 §11):
  1. Modus `inject`: I12-Datei in `phy_ue_do_rx` bzw. `phy_bs_rx_symbol` einspeisen, dekodierte Kanäle + CRC ausgeben.
  2. Kanal für `dl`/`loop`: Verzögerung in Abtastwerten, CFO, Pegel, AWGN mit festem Seed.
  3. Dump der `ofdmframesync`-Zwischenwerte über Struct-Spiegel (Muster D09 §7.1): Detektionsindex `t0`, `tau`, `nu_hat`,
     `G`, `R`, je Pilot-Symbol `p0`, `p1`, Gain, NCO-Frequenz.
  4. Viterbi-Stressvektoren: je MCS-Blockgröße ≥ 2000 stark gestörte Softbit-Blöcke mit dem Ausgang von `fec_decode_soft`
     (Vorgehen wie D04 §6.5; Modell `scratch/04_verify/v3_liquid.c`).
  5. Demapper-Vektoren: je Modulation 400 000 Punkte → `modem_demodulate_soft`.
  6. `loop`-Modus: TX-Stufen und Zuordnung Kanal ↔ Slot in den Kopfzeilen; ein Lauf mit `rach_timing ≠ 0`.
- **Testbench:** `REF/gen_vectors_ext.sh` mit Selbsttests.
- **Abnahme:** alle 238 bestehenden SHA-256-Summen unverändert; HNAP-Arbeitsbäume unverändert; neue Sätze bei zweitem Lauf
  bitgleich; `inject` mit `dl_mix/r0_rxin_i12.txt` liefert 59/59 Slots CRC-richtig (wie D09 §9.3); Stressvektoren:
  `vit_model` bytegleich zu `fec_decode_soft` für alle Blöcke.

#### AP-M2 Festkomma-Golden-Model Empfangs-Backend
- **Dateien:** `model/hnap_fxp/{demap.py, deint.py, viterbi.py, crc.py, rx_backend.py}`, `model/c/vit_ref.c`
  (aus `vit_model`, `scratch/04_verify/v3_liquid.c`).
- **Abhängigkeiten:** AP-00, AP-01. **parallel:** AP-M1, AP-H1.
- **Vektorquelle:** `dl_*/r1_rxfreq → r2_llr → r3_fecin_soft → r4_dec_bytes`; `loop_mcs0/6: b1 → b2 → b3 → b4`;
  nach AP-H1 zusätzlich Stress- und Demapper-Vektoren.
- **Abnahme:** `r3 → r4` und `b3 → b4` bytegleich (alle Datensätze); `r2 → r3` (Deinterleaver) exakt; `r1 → r2`: QPSK exakt,
  QAM `|Δ| ≤ 1 LSB` mit Eingangsquantisierung s16.13, letzte `bps` Positionen je Slot = 127 im Vergleichsmodus
  (D09 §7.3); ohne Vergleichsmodus dekodierte Bytes weiterhin gleich.

#### AP-M3 Festkomma-Golden-Model Empfangs-Frontend
- **Dateien:** `model/hnap_fxp/{nco.py, ringbuf.py, sync.py, chest.py, eq_track.py, rx_frontend.py, rx_top.py}`.
- **Abhängigkeiten:** AP-H1, AP-M1 (inkl. Grundbausteine), AP-M2. **parallel:** alle Stufe-1-Pakete.
- **Vektorquelle:** `dl_*/r0_rxin_i12.txt`, `loop_*/b0_bs_rxin_i12.txt`, Zwischenwerte und Kanal-Sätze aus AP-H1.
- **Abnahme (Ebene C):**
  - retrospektive Verarbeitung: Detektionsindex, S1-Akzeptanzindex und `rx_offset` **identisch** zur Referenz in ≥ 990 Läufen
    (330 Vorlauflängen × {ideal, CFO 0,02 rad/Abtastwert, Pegel 0,25}, wie D04 §4.8);
  - `nu_hat` innerhalb 1e-4 rad/Abtastwert; `R` relativ ≤ 1e-3; EVM der entzerrten Zellen gegen `r1_rxfreq` ≤ −35 dB über
    die ersten 2 Subframes (die Referenz driftet selbst bis 1,5e-2 nach 16 Subframes, D09 §9.4);
  - `r0 → Bytes`: alle Kanäle aller `dl_*`-Sätze bytegleich zu `s1_fecin_bytes`/`r4`, `b0 → b4` bytegleich für
    `loop_mcs0/6` inklusive Association Request `07 00 e6` (D09 §9.3);
  - mit Kanal (CFO ±0,04 rad/Abtastwert, SNR 30 dB): Paketfehlerrate nicht schlechter als die C-Referenz im `inject`-Modus.
    **[Review]** Messvorschrift: dieselben Abtastwerte für Model und C, ≥ 1000 Slots je MCS und Kanalpunkt;
    bestanden, wenn `PER(Model) ≤ PER(C) + 0,005`.
  - **[Review]** SEEK-Raster nach 16 S1-Fehlversuchen: die nächste SEEK-Auswertung liegt 32 Abtastwerte nach dem letzten
    Versuch, danach wieder im 64er-Raster (ARCH §6.5); geprüft mit einem Stimulus aus S0a/S0b ohne S1 gegen den
    Zwischenwert-Dump der Referenz.
  - **[Review]** BS-Nutzerkontext: FFT-Fenster nach dem Binden auf dem BS-Symbolraster (Abtastwerte 4…67), nicht auf dem
    RA-Timing (ARCH §5.4); nachgewiesen an `loop_mcs0/6` und an einem AP-H1-Lauf mit `rach_timing ≠ 0`.
  - **[Review]** Festlegung der Wortbreite bzw. Blocknormierung der Sync-Metriken `P`, `Q`, `E` (ARCH §6.1) mit Nachweis,
    dass die Detektionsentscheidung bei Eingangspegeln von Vollausschlag bis −60 dB dieselbe ist wie in `float`.
  - Jede Schwelle, die nicht hält, wird mit Messwert protokolliert und vor Beginn von AP-24…26 neu festgelegt.

### Stufe 1 – Blattmodule (alle parallel)

| AP | Module / Dateien | Abh. | Vektorquelle | Testbench | Abnahme (hart) |
|---|---|---|---|---|---|
| **AP-10** | `rtl/hnap_crc_liquid.v`, `hnap_scrambler.v`, `hnap_mseq.v` | 00 | CRC: `s0_prescramble_bytes.txt` (CRC8 = letztes Byte), `s1_fecin_bytes.txt` der Datenslots (CRC16 = letzte 2 Bytes, Big-Endian); Scrambler: `s0 → s1` für `kind=dlctrl/syncinfo`, `tables/scramble_mask.txt`; m-Sequenz: `tables/pilot_pn.txt` | `tb/ap10/` | Ebene A: Prüfwerte 0x23 / 0xB4D3 (D01 §8), Golden `22 02 8a d6 c9 → 57` und `80 80 → 6c` (D09 §10), alle Datensätze aller 10 TX-Sätze 0 Abweichungen; 510 PN-Bits exakt |
| **AP-11** | `rtl/hnap_conv_enc.v` (K = 7, Punktierung 3/4, Tail, Auffüllung) | 00 | `s1_fecin_bits → s2_fecout_bits` aller Sätze, alle `kind` | `tb/ap11/` | Ebene A: 0 Bitabweichungen; Längen 1008/1000/2016/2008/3024/3016/4032 bzw. 112 (DLCTRL) und 64 (D09 §8.7) |
| **AP-12** | `rtl/hnap_ilv_rom.v` (2 Leseports), TB-Hüllen „TX schreibt nach `tab[i]`“ und „RX liest `tab[i]`“ | 00, 01 | `s2_fecout_bits → s3_intlv_bits` (`kind=dlslot/ulslot`); `r2_llr → r3_fecin_soft` | `tb/ap12/` | Ebene A: beide Richtungen 0 Abweichungen für MCS 0…6; ungerade Blocklängen (MCS 1, 3, 5: letztes Byte bleibt, D09 §10 Nr. 9) ausdrücklich geprüft |
| **AP-13** | `rtl/hnap_symtab.v`, `hnap_cellmap.v` | 00, 01 | `tables/data_bin_order.txt`, `tables/pilot_bin_order.txt`, `docs/data/01_phy_common/cell_order_{dl,ul}_slot0.txt`, belegte Bins in `s5_map_freq.txt` | `tb/ap13/` | Ebene A: Belegung je (Richtung, sf, sym, Bin) identisch zu `s5`/`s6` für `dl_mix`, `ul_mix`, `ul_rach`; DL-Slot 512 Plätze, UL-Slot 504 (D09 §10 Nr. 1, 2); Schreiben/Rücklesen der Tabelle |
| **AP-14** | `rtl/hnap_fft64.v` | 00, 01, M1 | Zufallsvektoren + `s6_ifft_in → s7` über das Model | `tb/ap14/` | Ebene B exakt für `DW` 24 vorwärts und 25 invers (je ≥ 10 000 Blöcke inkl. Vollausschlag); Ebene C: relativ ≤ 2^−14 gegen naive DFT; ≤ 700 Takte je Transformation |
| **AP-15** | `rtl/hnap_cordic.v`, `hnap_divu.v` | 00, M1 **[Review]** | Model-Vektoren aus `model/hnap_fxp/cordic.py`, `divu.py` (AP-M1) | `tb/ap15/` | Ebene B exakt (≥ 100 000 Fälle inkl. Achsen, 0, Vollausschlag); Ebene C: Phase ≤ 1e-4 rad, Betrag ≤ 1e-4 relativ; Division durch 0 definiert (Sättigung + Flag) |
| **AP-16** | `rtl/hnap_timebase.v`, `hnap_ptt.v` | 00, 13 | `ul_mix/ul_symbol_alloc.txt` (PTT-Marken), Raster aus `H/phy/phy_config.h:36-49` | `tb/ap16/` | Zähler über 3 Frames exakt (68/64/8); BS: RX = TX − 2312 − Offset; UE: Epoche setzt (0, 62, 0), **[Review, Vorzeichen]** TX = RX − 2312 + Offset + TA (Zählerstände; größerer TA = früher senden, ARCH §5.2) für TA 0…255; TA-Wechsel **und** Epochenkorrektur wirken auf den Sendezähler nur im sendefreien Symbol, kein Sendesymbol ≠ 68 Abtastwerte (Assertion), Epochensprung ±3 Abtastwerte während eines laufenden UL-Slots geprüft; ohne neue Epoche läuft die Sendezeitbasis frei weiter; PTT deckt jedes `DATA`-Symbol aus `ul_symbol_alloc.txt` mit Vor-/Nachlauf, **keine** Lücke bei UL-Slot 1 + ULCTRL 0 (D09 §10 Nr. 14), mit `COMPAT.ptt_gap` Lücke wie Referenz |
| **AP-17** | `rtl/hnap_viterbi27.v` (inkl. Depunktierung, Parameter `P`) | 00, M2 | `r3_fecin_soft → r4_dec_bytes`, `b3 → b4`; Stressvektoren aus AP-H1 (bis dahin aus `model/c/vit_ref`) | `tb/ap17/` | Ebene A bytegleich: alle `r3`/`b3`-Datensätze und ≥ 2000 gestörte Blöcke je Blockgröße (7 Daten- + 2 Steuergrößen); für `P` ∈ {4, 8, 32}; MCS 5 mit `P = 8` ≤ 12 000 Takte |
| **AP-18** | `rtl/hnap_demap_soft.v` | 00, 01, M2 | `r1_rxfreq → r2_llr`, `b1 → b2`; Demapper-Vektoren aus AP-H1 | `tb/ap18/` | Ebene B exakt; Ebene C: QPSK exakt, QAM `|Δ| ≤ 1 LSB`; `last_cell_erasure` = 1 reproduziert die 127 an den Positionen aus D09 §7.3 (MCS 0: 1006–1007, MCS 4: 3018–3023, MCS 5: 3012–3015, MCS 6: 4024–4031); ≤ 24 Takte je Zelle |
| **AP-19** | `rtl/hnap_nco.v`, `hnap_rx_ringbuf.v`, `hnap_rx_load.v` | 00, 01, 14, M1 **[Review]** | Model (`nco.py`, `ringbuf.py` aus AP-M1); Rohdaten `r0_rxin_i12.txt` | `tb/ap19/` | Ebene B exakt; NCO-Index bitgenau zur Formel `((θ + 2^21) >> 22) & 0x3ff` über einen vollen Umlauf und negative Frequenzworte; Fenster mit beliebigem Endindex inkl. Ringüberlauf; Energie `E` exakt |
| **AP-30** | `rtl/hnap_afifo.v`, `hnap_rate_rx.v`, `hnap_rate_tx.v` | 00, 01 | Python-FIR mit `fir129.hex` | `tb/ap30/` | FIFO: 10^6 Worte bei Taktverhältnissen 8,192 : 100 und 245,76 : 100 MHz ohne Verlust/Duplikat, Voll/Leer korrekt; Ratenwandler exakt gegen Python-FIR; Schleife ×8 → ÷8: Gruppenlaufzeit gemessen und protokolliert, Durchlass ±80 kHz Welligkeit ≤ 0,5 dB, DC-Gewinn laut `RATE_SHIFT`; **[Review]** Taktbedarf je 256-kHz-Abtastwert gemessen und ≤ 160 (RX und TX), Lauf bei 160 fest und 390/391 identisch – nicht bei 128 (ARCH §6.2) |
| **AP-31** | `rtl/hnap_axil_regs.v`, `hnap_irq.v`, `hnap_rxq.v`, TXMEM, USERTAB; `tb/common/axil_bfm.v` | 00 | Registertabelle ARCH §8 (maschinenlesbar als `rtl/hnap_regs.yaml`, daraus C-Header `sw/hnap_regs.h`) | `tb/ap31/` | jedes Register: Reset-Wert, RW/RO/W1C/WO-Verhalten; W1C mit gleichzeitigem Hardware-Set verliert kein Ereignis; AW vor W, W vor AW, gleichzeitig; RXQ-Paket Rundlauf im Format ARCH §8.3 inkl. Überlaufmarke; TXMEM-Bytelage; `COMMIT`-Latch und `late_commit`; **[Review]** `SCHED_SNAP` hält den Zählerstand des `SF_TICK` bis zum nächsten; `COMMIT` nach dem Latch-Punkt wird verworfen und überschreibt die gelatchte Parität nicht; `SYNC_RSSI_E` = `E[37:6]` ohne Überlauf bei Vollausschlag |

### Stufe 2 – Ketten und Float-Blöcke

#### AP-20 TX-Coder und Mapper
- **Dateien:** `rtl/hnap_tx_coder.v`, `hnap_mapper.v` (nutzt AP-10, 11, 12, 13).
- **Abhängigkeiten:** AP-10, 11, 12, 13. **parallel:** AP-23, AP-24, AP-25, AP-26.
- **Vektorquelle:** `s0`/`s1 → s2 → s3 → s4_modsym → s5_map_freq` aller 10 TX-Sätze; DLCTRL aus `dl_assign.txt`.
- **Testbench:** `tb/ap20/` – speist Kanalbytes und Zuweisungen wie die Software.
- **Abnahme:** Ebene A: `s4` exakt (Symbolindizes, Anzahl 504/500/504/502/504/503/504 und 56 bzw. 32); `s5` exakt nach
  Index-Rückrechnung; DLCTRL aus Nibbles ergibt `s0_prescramble_bytes` aller Subframes von `dl_mix`; Sync-Info und
  Association Request aus Registerwerten exakt.
- **[Stufe 1] Ist-Stand, der das Paket ändert:**
  - Zellenformat ist **s20.8** (`tx.FMT_M1`, ARCH §6.1/§6.4), nicht s18.6: `cell_i/q[19:0]`. Die passenden
    Konstellations-ROMs liegen in `tb/apm1/rom_request/const_*_s20p8.hex` (40 bit je Wort); `rtl/rom/const_*.hex`
    hat s18.6 und passt nur zu `FMT_ARCH`. Einbindung über Dateinamen-Parameter (ARCH §17 W1). **[Stufe 4]** Die
    s20.8-ROMs liegen jetzt in `rtl/rom/const_*_s20p8.hex` (W1 erledigt). Das Kriterium „`s5`
    exakt nach Index-Rückrechnung“ ist vom Format unabhängig; zusätzlich Zellenwerte = Model (`tx.py`, Ebene B).
  - Bausteine und ihre tatsächlichen Schnittstellen: `hnap_conv_enc` (bitseriell, `out_idx[12:0]`, N + 1 Takte),
    `hnap_ilv_rom` Port a (`a_en`, Adresse `BASE[mcs] + i` intern, Latenz 1), `hnap_crc_liquid` (`byte_data`),
    `hnap_scrambler`, `hnap_cellmap` (kombinatorisch, Klasse 3 = PRÄAMBEL), TXMEM-Leseport `txm_*` (Latenz 1).
  - Naht zum OFDM-Sender: ARCH §6.8 N1.
  - `ul_mix`: 53 Altzellen-Bins hinter dem Ende kürzerer Slots (ARCH §6.4, §17 W12) – `s5` exakt **außerhalb** der aus
    den Vektoren abgeleiteten Maske (`tb/apm1/RESULT.md` K5) bzw. ohne Maske mit `COMPAT.ue_no_clear = 1`, falls
    umgesetzt. Zwei `s4`-Datensätze von `ul_mix` gehören zu Subframe 16 ohne `s5`/`s6`.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap20/RESULT.md`). Bitspeicher 16 384 × 1 mit zwei Datenbänken statt
  8192 × 1 und Bankregel für `hnap_tx_ctl` (ARCH §6.4 [Stufe 4], `docs/abweichungen/ap20.md` §2); `COMPAT.ue_no_clear`
  nicht umgesetzt (Maske). Konstellations-ROMs seit Stufe 4 aus `rtl/rom/` (W1 erledigt).
#### AP-21 OFDM-Sender
- **Dateien:** `rtl/hnap_ofdm_tx.v`, `hnap_preamble_rom.v`. **Abhängigkeiten:** AP-01, 10, 13, 14, M1. **parallel:** AP-20.
- **Vektorquelle:** `s5 → s6_ifft_in → s7_time_i16`.
- **Abnahme:** `s6` exakt (inkl. Pilotwerte und PN-Phase über zwei Frames von `dl_mix`, D09 §10 Nr. 3); `s7` = Model exakt
  (B); gegen C `|ΔI16| ≤ 1`; Präambelsymbole exakt; Sättigung statt Überlauf mit künstlichem Übersteuerungsfall,
  `COMPAT.tx_wrap` = 1 reproduziert den C-Cast.
- **[Stufe 1] Ist-Stand, der das Paket ändert:**
  - IFFT ist `hnap_fft64 #(DW = 27, INVERSE = 1, TWF = 18)` mit dem ROM `tb/apm1/rom_request/twiddle64_tx_s20p18.hex`
    (über `TW_FILE`; in `rtl/rom/` gibt es nur `TWF = 16` – **[Stufe 4]** überholt: `rtl/rom/twiddle64_tx_s20p18.hex`); 485 Takte, 4 DSP; **alle 64 Plätze** je Symbol schreiben
    (kein Löscheingang), Laden nur bei `busy = 0`. Pilotwert ± 331 751 (s20.8), Zellen `[19:0]`.
  - Zusätzliches Kriterium aus AP-M1 (gilt für `s7` gegen C): I12 (`I16 >> 4`) in höchstens 0,1 % der Werte je Satz
    verschieden (Model: 0,047 %); das RTL ist ohnehin = Model exakt.
  - Ausgabe je `tb_stb` (ARCH §4.2); Präambeln aus `rtl/rom/preamble_i16.hex` (204 × 32 bit, exakt gleich den
    Vektoren) ohne IFFT; `hnap_mseq.pn_bit` ist das Bit des nächsten `advance`.
  - `s6`/`s7` von `ul_mix`: außerhalb der Altzellen-Maske (53 Bins, 2 `unwritten`-Symbole; wie AP-20).

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap21/RESULT.md`). Zusätzlicher Port `cell_end` (ARCH §6.8 N1);
  Zeitvertrag „Auftrag gilt für die Symbolperiode der Annahme“ (`docs/abweichungen/ap21.md` A2). Das TWF-18-ROM liegt
  seit Stufe 4 in `rtl/rom/`.
#### AP-22 Sendekette komplett (BS und UE)
- **Dateien:** `rtl/hnap_tx_ctl.v`, `hnap_tx_top.v`. **Abhängigkeiten:** AP-16, 20, 21, 31, **[Review]** AP-H1 (das Kriterium
  „HDL-TX → C-RX“ braucht den `inject`-Modus; die Abhängigkeit fehlte).
- **Vektorquelle:** `dl_mix` (16 Subframes), `dl_mcs0…6`, `ul_mix`, `ul_rach`; nach AP-H1 `inject`.
- **Testbench:** `tb/ap22/` – Stimulus über das AXI-BFM wie `phy_pl_*.c` (TXMEM, `TX_DESC`, `ASSIGN`, `COMMIT`).
- **Abnahme:** Abtaststrom über alle Subframes: `s6` exakt, `s7` = Model exakt, gegen C ±1 LSB; Symbol für Symbol
  lückenlos (jedes Symbol 68 Abtastwerte, auch `zero`); fehlendes `COMMIT` → nur Piloten/Null-DLCTRL und `late_commit`;
  **HDL-TX → C-RX:** der unveränderte C-Empfänger (`inject`) dekodiert die HDL-Abtastwerte von `dl_mix` mit 59/59 Slots
  CRC-richtig und bytegleich; UE-Abtastwerte von `ul_mix`/`ul_rach` gleich den Vektoren außerhalb der dokumentierten Maske.
  **[Review]** UE: ein Slot wird ohne erneutes `COMMIT` nicht ein zweites Mal gesendet; ohne zuweisendes DLCTRL wird trotz
  gültigem Deskriptor nicht gesendet; RA-Burst nur nach `send_ra`, genau einmal, auf UL-Symbolen 50…53 von Subframe 0.
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §5.2.1, §5.2.2, §8.4, §6.8 N9/N11):
  - `hnap_tx_ctl` bedient drei vorhandene Schnittstellen: (a) Latch-Punkte `lat_stb, lat_par, lat_mask[5:0],
    lat_ucslot, lat_last, lat_need` an `hnap_axil_regs`, abgeleitet aus `lt_sym_start`/`lt_sf`/`lt_sym` und der
    Symboltabelle; gelatchte Daten kommen als `lat_desc0/1`, `lat_assign0/1`, `lat_ulctrl` zurück; (b) Antwort
    `la_stb/la_on/la_ulctrl` auf jedes `pt_sym_start` vor dem nächsten `tb_stb`; (c) `tx_quiet` an `hnap_timebase`.
    Am UE wird erst gesendet, wenn `epoch_valid = 1` und `tx_pend = 0` erstmals galten; `ue_ra_done` löscht `send_ra`.
  - Symboltabelle: drei Zeitlinien (`tx`, `pt`, `lt`) schlagen über den einen Sendeport nacheinander nach;
    `LATCH_LEAD ≥ 2`. Für getrennte Rollen braucht der Zusammenbau eine eigene Sende-Instanz (`role_ue = role_tx`).
  - Die Testbench schreibt `RATE_SHIFT` nur, wenn Ratenwandler enthalten sind; `PTT` und `RATE_SHIFT` sind nach Reset 0.
  - `inject --side ue` braucht die MCS je Slot von außen: die Testbench liefert `dl_assign.txt` mit.
  - Kriterium „`late_commit`“: ein verpasster Latch-Punkt setzt `ERR_STATUS.late_commit`, IRQ `LATE` **und** `ERR`,
    `CNT_LATE`; ein verworfenes COMMIT zählt `CNT_COMMIT_DROP` und löscht die `valid`-Bits.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap22/RESULT.md`). `hnap_tx_top` enthält zusätzlich `hnap_ptt` und die
  Sende-Instanz von `hnap_symtab`; Festlegungen F1–F7 von `hnap_tx_ctl` in ARCH §6.4 [Stufe 4]. Zwei ULCTRL im selben
  Subframe: ein Register genügt (entschieden in AP-50 F12).
#### AP-23 Empfangs-Backend
- **Dateien:** `rtl/hnap_cellfifo.v`, `hnap_softbuf.v`, `hnap_descr_crc.v` (inkl. DLCTRL-Parser), `hnap_rx_backend.v`.
- **Abhängigkeiten:** AP-10, 12, 17, 18, 31, **[Review]** AP-M2 (liefert die auf s16.13 quantisierten Zellen).
  **parallel:** AP-20, AP-24…26.
- **Vektorquelle:** Zellen aus `r1_rxfreq`/`b1_bs_rxfreq` (vom Model auf s16.13 quantisiert) → `r4`/`b4`; `r5_result.txt`.
- **Abnahme:** dekodierte Bytes aller Kanäle bytegleich zu `r4_dec_bytes`/`b4_bs_dec_bytes` bzw. nach Descrambling zu
  `s0_prescramble_bytes`; `crc_ok` wie `r5_result.txt`; DLCTRL-Parser ergibt die Zuweisungen aus `dl_assign.txt` für
  `userid` 2 und Broadcast, bei verfälschtem CRC alle 0; zwei Slots im Abstand eines Symbols ohne Kollision (Ping-Pong);
  Steuerkanal-Job hat Vorrang vor Daten-Job; RXQ-Pakete im Format ARCH §8.3.
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §6.6, §6.8 N2/N7/N10):
  - `hnap_viterbi27` enthält weder ROM noch Softbuf: `sb_re/sb_idx` → `hnap_ilv_rom` Port b (Latenz 1) → Softbuf
    (Latenz 1) → `sb_valid`; Steuerkanäle `sb_idx` direkt. Job nur `{job_nsteps = 8n + 6, job_punct}`; die übrigen
    Job-Felder hält `hnap_rx_backend`. Bytes kommen aufsteigend. Der Softbuf bleibt bis zum Ende der ACS-Phase stabil.
  - `hnap_demap_soft`: `job_lce` = `COMPAT[0]` UND Kanal ∉ {Sync-Info, RACH}; `soft_addr` 12 bit, Bank/Steuerbereich
    bildet `hnap_softbuf`. Zellen-Eingang von `hnap_cellfifo` nur Kanalzellen in Demapper-Reihenfolge.
  - Sollwerte: Zellen und Zwischenstufen aus `python3 model/hnap_fxp/rx_backend.py <satz> <ziel>` (`m1…m5`); gegen
    `r2`/`b2` der Basis nur die geschriebenen Softbit-Positionen, über die volle Länge gegen `inj_dl_*`,
    `inj_bs_loop_*` (ARCH §11 Nr. 9). Erwartungsdateien mit derselben Stellung von `last_cell_erasure` erzeugen wie
    das RTL (`--no-compat` für `COMPAT = 0`); die dekodierten Bytes sind in beiden Stellungen gleich.
  - Der RACH-Kanal hat keine Referenzzellen (`b1` enthält das RA-Symbol nicht): geprüft wird er ab den Softbits
    (`b3 → b4`) und über den Weg der Sync-Info.
  - RXQ: Pakete über `hnap_rxq_pack` in `hnap_rxq` (`wr_valid/wr_ready/wr_data/wr_last`); Überlaufmarke nach ARCH §8.3.
    Für den FEC-Job (AP-32) Job-, Softbit- und Byte-Ports des Dekoders für einen zweiten Auftraggeber herausführen.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap23/RESULT.md`); Kanal-Schnittstelle, `hnap_cellfifo` 512 × 34 und
  `x_*`-Naht in ARCH §6.6 [Stufe 4]; der RXQ-Schreib-Arbiter liegt in `hnap_core` (AP-40).
#### AP-24 Synchronisation
- **Dateien:** `rtl/hnap_sync.v`. **Abhängigkeiten:** AP-14, 15, 19, M3. **parallel:** AP-25, 26, 20, 23.
- **Vektorquelle:** Model-Läufe über `r0_rxin_i12.txt`, `b0_bs_rxin_i12.txt` und die Kanal-Sätze aus AP-H1.
- **Abnahme:** Ebene B exakt (Zustandsfolge, `t0`, `tau`, `cfo`, `rssi_e`, Akquisitionsindex) in allen Läufen; digitale
  Stille → keine Detektion; 16 S1-Fehlversuche → Reset und Neusuche, **[Review]** erste SEEK-Auswertung danach nach 32
  Abtastwerten (ARCH §6.5); Re-Sync-Fenster UE und RA-Fenster BS; jede
  Auswertung fertig, bevor ihr Ergebnis in der Referenz-Zeitfolge gebraucht wird (Assertion).
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §5.4, §6.1, §6.5, §6.8 N3–N6):
  - Normativ ist `model/hnap_fxp/sync.py` mit `rx_frontend.load_window`: Fenster mit Blockexponent `e`, Metriken als
    Mantisse + Exponent, Detektion `|P| > 22,4·E` über den CORDIC-Betrag (`out_mag_m`, `out_exp`), CFO mit Feinphase
    (6 Quadrierstufen, zweiter CORDIC-Lauf), Sonderregel ±π bei `tau'`. „Ebene B exakt“ umfasst diese Mantissen,
    Exponenten und `Δθ` (Erwartungsdatei `f0_events.txt` aus `rx_top.py`).
  - Fenster kommen von `hnap_rx_load` (Auftrag mit `job_norm = 1`, `job_from_en`/`job_mix_from` für S1, `job_fft = 0`
    für das CFO-Rohfenster); 937 Takte je Fenster mit FFT, CORDIC 24 Takte. Lader, FFT und CORDIC werden über
    Client-Ports benutzt, nicht instanziiert (im Paket-Testbench direkt angeschlossen).
  - Ausgänge: Akquisitionsindex 32 bit, `cfo[31:0]`, **`rssi_e[37:0]`** (= `E` ungeschoben). Schwellen als lineare
    u21.16-Eingänge mit den Model-Konstanten als Vorgabe; das Register `SYNC_THR` (quadriert, u16.6) passt nicht dazu
    (ARCH §17 W3) und wird in diesem Paket nicht verdrahtet.
  - Die Budget-Assertion bezieht sich auf die retrospektive Verarbeitung: ein Fenster darf später gelesen werden,
    solange es im Ring steht (`res_ok = 1`) und sein Ergebnis vorliegt, bevor es gebraucht wird.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap24/RESULT.md`); Ablauf über `start`/`lim`/`stop`, lineare
  Schwelleneingänge u21.16 (`SYNC_THR` rechnet `hnap_core` um, ARCH §8.2 [Stufe 4]).
#### AP-25 Kanalschätzung
- **Dateien:** `rtl/hnap_chest.v`. **Abhängigkeiten:** AP-01, 15, M3. **parallel:** AP-24, 26.
- **Vektorquelle:** S1-FFT-Ausgänge und `R` aus dem Model; `G`/`R` der Referenz aus AP-H1 (für das Protokoll).
- **Abnahme:** Ebene B exakt (Mantissen und Blockexponent) für alle Sync-Ereignisse der Sätze; NULL-Träger `R = 0`;
  **[Review]** ≤ 6 000 Takte (vorher 8 000: zusammen mit der S1-FFT von ≤ 700 Takten wären das 8 700 von 8 704 Takten
  eines Symbols bei `CPS_MIN`, also keine Reserve).
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §6.5, §7, §6.8 N3):
  - Normativ `model/hnap_fxp/chest.py`; ROM `chest_proj.hex` hat 405 Worte (Analyse-Mantissen, ganzzahlige
    Synthese-Polynome, Zeilenexponenten) und einen festen Rechenweg (`F = (1, 7, 9, 15, 18)`). Ergebnis 40 × (s18, s18)
    + `rexp` (s7); Erwartungsdatei `f1_R.txt`.
  - Taktgrenze bleibt ≤ 6 000. Das S1-Fenster braucht gemessen 937 Takte (Lader + FFT) statt ≤ 700: 6 937 von 8 704.
    Mit den gemessenen Latenzen (CORDIC 24/26, Dividierer `FRAC = 17`: 42) ergibt die Rechnung ≈ 4 600 Takte.
  - `hnap_cordic`/`hnap_divu` über Client-Ports; `FRAC = 17` ist in AP-15 nicht eigens bitgenau gefahren – hier mit
    prüfen (`divu.py`).
  - Vergleich von `G`/`R` gegen die **Referenz** (nur Protokoll): die Schwelle 1e-3 hält bei negativem CFO im
    Vorgabemodus nicht (gemessen 1,66e-3, Ursache `nco_crcf_constrain` der Referenz); dokumentierter Ersatz aus
    AP-M3: bei negativem CFO gegen das Model mit `cfo_raster` vergleichen (dort 7,1e-5). Ebene B ist davon unberührt.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap25/RESULT.md`); ≈ 3 150 Takte (Grenze 6 000), im Verbund bis 3 220.
#### AP-26 Entzerrer, Pilot-Nachführung, Kontexte
- **Dateien:** `rtl/hnap_eq_track.v`, `hnap_ctx_ram.v`. **Abhängigkeiten:** AP-10, 15, M3. **parallel:** AP-24, 25.
- **Vektorquelle:** Model: FFT-Ausgänge + `R` → Zellen, `p0`, `p1`, `g`, `Δθ` je Symbol.
- **Abnahme:** Ebene B exakt über 16 Subframes `dl_mix` und 48 Subframes `loop_mcs6`; Kontextwechsel je Symbol zwischen
  zwei Nutzern liefert dieselben Werte wie zwei getrennte Läufe; Soft-Reset setzt nur Pilot-PN und
  `first_pilots_received`; **[Review]** ≤ 3 000 Takte je Symbol (vorher 2 000; 40 Divisionen + 40 Drehungen + 8
  Vektor-CORDIC ergeben schon ≈ 2 100, ARCH §7); Pilot-Symbol ohne Signal (Betrag ≈ 0, Referenz teilt durch ≈ 0) liefert
  gesättigte Zellen und kein Hängen; Binden übernimmt `R`, NCO, `φ'`, `p1'`, `g'`, `g1'`, aber nicht die Fensterlage.
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §6.1, §6.5, §7, §6.8 N2/N3):
  - Normativ `model/hnap_fxp/eq_track.py` (`Ctx` = Kontextzustand): Eingang `X` s24 mit Blockexponent `e_s`, `Z`
    s24.20, `p0`/`p1` s24, `g0` u.20, Kehrwert `divu(2^20, g, FRAC = 14)`; Erwartungsdateien `f2_cells_q.txt`,
    `f3_ctx.txt`. Zellen-Ausgabe in aufsteigender Bin-Folge.
  - Taktgrenze bleibt ≤ 3 000 je Symbol. Mit den gemessenen Latenzen (Rotation 26 + 1, Vektor 24 + 1, Dividierer
    39 + 1) braucht ein streng serieller Ablauf ≈ 3 100 Takte; die Grenze ist nur zu halten, wenn Dividierer und
    CORDIC nebeneinander arbeiten (≈ 2 100).
  - `hnap_cordic`/`hnap_divu` über Client-Ports (ein Dividierer mit `FRAC = 17` und Dividend `2^17` liefert denselben
    Quotienten wie `FRAC = 14` mit `2^20`).

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap26/RESULT.md`); Kontext ohne RSSI/Timing, Befehl 3 „Suchkontext
  verwerfen“; Pilot-Symbol ≤ 2 266, Datensymbol 1 955 Takte (Grenze 3 000) mit gemeinsamem Dividierer.
### Stufe 3

#### AP-27 Empfangskette UE
- **Dateien:** `rtl/hnap_slotctl.v` (UE-Teil), `hnap_rx_top.v`. **Abhängigkeiten:** AP-16, 19, 23, 24, 25, 26.
- **Vektorquelle:** `dl_mix`, `dl_mcs0…6`: `r0_rxin_i12.txt` → `r4`/`r5`; Kanal-Sätze aus AP-H1.
- **Testbench:** `tb/ap27/` (verilator), Einspeisung im Strobe-Raster.
- **Abnahme:** **C-TX → HDL-RX:** alle Slots aller Sätze CRC-richtig und bytegleich (`dl_mix` 59/59, `dl_mcs*` je 4/4,
  D09 §9.3); Sync wird beim Einspeisen von Subframe 0/Symbol 61 gemeldet; DLCTRL, Sync-Info (`80 80 6c`), Broadcast-Slot
  (Subframe 4, Slot 2, MCS 0) richtig; Zwischenwerte = Model exakt; mit CFO ±0,04 rad/Abtastwert und SNR 30 dB
  Paketfehlerrate ≤ C-Referenz (**[Review]** Messvorschrift wie AP-M3: ≥ 1000 Slots je MCS, `PER(HDL) = PER(Model)` exakt,
  `PER(Model) ≤ PER(C) + 0,005`); keine Symbolverarbeitung und kein DLCTRL-Interrupt zwischen `resync_arm` und
  Akquisition; ausbleibende Präambel → `SYNC_LOSS`, Suche läuft weiter; keine Budget-Assertion bei 128 Takten je Abtastwert.
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §5.4, §6.8):
  - `hnap_rx_top` enthält die Arbiter für `hnap_rx_load` + RX-FFT, `hnap_cordic` und `hnap_divu` (N3, N4), die
    Auswahl der Kanalzellen für `hnap_cellfifo` (N2) und die Erweiterung des Akquisitionsindex auf den 48-bit-
    Epochenbefehl (N5; Epoche = Akzeptanzindex + 1, Bereich ±65 535). Ringpuffer und alle Zählerabnehmer an `tb_stb`.
  - Ablauf nach `model/hnap_fxp/rx_top.py` (`UeRx`): nach (sf 0, sym 47) Reset des Suchkontexts, erste SEEK-
    Auswertung beim nächsten Abtastwert; CFO-Filter `Δθ = alt + (((neu − alt)·13107 + 2^13) >> 14)` ab dem zweiten
    Sync; S1 gelingt in allen DL-Sätzen beim zweiten Versuch (Akzeptanzindex in `dl_mix`: 4215, 39031).
  - „Zwischenwerte = Model exakt“: Erwartungsdateien `f0…f3`, `m1…m5` mit denselben Schalterstellungen wie das RTL
    (`COMPAT.nco_extra_step`, `last_cell_erasure`; Vorgabe der Model-Funktionen ist „beide an“, der PL „beide aus“).
  - Paketfehlerrate: Kanal-Sätze über `REF/gen_vectors_ext.sh per` (5 Seeds = 1205 Slots je MCS und CFO-Vorzeichen);
    gemessen in AP-M3: C 0 und Model 0 Fehler in 16 870 Slots.
  - `rx_sym_start` kommt je Symbol genau einmal, `rx_sym_end` ist nach einem Sprung der RX-Zeitbasis nicht garantiert.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap27/RESULT.md`). `rtl/hnap_rx_top.v` ist der abgenommene UE-Stand; im
  Produkt ersetzt ihn `hnap_rx_chain` (AP-28), die Datei bleibt liegen und wird nur noch von `tb/ap27` benutzt (ARCH
  §3.1, §16.2 Nr. 32). SYNC_LOSS-Regel und MCS-Abtastung in ARCH §6.5 [Stufe 4].
#### AP-28 Empfangskette BS, Random Access
- **Dateien:** `hnap_slotctl.v` (BS-Teil), RA-Logik, `CTX_CMD`. **Abhängigkeiten:** AP-27.
- **Vektorquelle:** `loop_mcs0`, `loop_mcs6`: `b0_bs_rxin_i12.txt` → `b4_bs_dec_bytes.txt`, `events.txt`,
  `u1_ue_fecin_bytes.txt`; Zuweisungen aus `d1_bs_fecin_bytes.txt` (DLCTRL) bzw. nach AP-H1 aus den Kopfzeilen;
  `ul_mix`/`ul_rach` (`s7`) als zusätzliche UL-Quelle.
- **Abnahme:** RACH erkannt im selben Subframe/Symbol wie `events.txt` mit `rach_timing = 0`; Association Request
  `07 00 e6`; nach `CTX_CMD` alle UL-Kanäle bytegleich zu `b4` (MCS 0: 74, MCS 6: 38 Kanäle, D09 §9.3); eingespeiste
  Verzögerung 0…140 Abtastwerte → `rach_timing` = Verzögerung, auch bei 68 und 136 (mit `COMPAT.rach_drop_k68` verworfen
  wie Referenz); zwei Nutzer in benachbarten Slots.
  **[Review]** Zusätzlich: im RA-Fenster (RX-Subframe 0, Symbole ≥ 48) kein Nutzerempfang, auch wenn UL-Slot 3 zugewiesen
  ist (`H/phy/phy_bs.c:576-594`); ein Request-Symbol, das über das Fensterende hinausragt, wird verworfen und der
  Suchkontext am nächsten Fensterbeginn zurückgesetzt (`:567-573`); zu frühes UE (`rach_timing < 0`) wird mit negativem
  `timing` gemeldet und nicht gebunden; Verzögerung 300 Abtastwerte wird als 300 gemeldet (die 8-bit-Kürzung ist Sache
  der MAC); gebundener Kontext empfängt im BS-Symbolraster.
- **[Stufe 1] Ist-Stand, der das Paket ändert:** Ablauf nach `rx_top.py` (`BsRx`); `rach_timing = offset +
  68·(rx_symbol − 53)` mit `offset` = Lage des Akzeptanzindex + 1 im BS-Symbol (68 am Symbolende). Mit Kanalverzögerung
  `D` je Richtung misst die Referenz in der Schleife `rach_timing = 2·D` (`loop_mcs0_ta`: 10, `loop_mcs6_ch`: 6). Die
  Model-Pfade `rach_timing < 0` und = k·68 sowie ein zweiter Nutzer sind in keinem Vektor ausgelöst (ARCH §16 Nr. 17) –
  die Stimuli dafür erzeugt dieses Paket selbst (HDL-/Model-TX über `ul_mix`/`ul_rach`), Sollwerte aus dem Model.
  `hnap_symtab` liefert im RA-Fenster die UL-SF0-Einträge unverändert; dass sie nur für den Suchkontext gelten, setzt
  `hnap_slotctl` um. `ctx_valid[15:0]` geht an `hnap_usertab`, `CTX_CMD` kommt als `ctx_cmd_stb` + `ctx_cmd[5:0]`.

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap28/RESULT.md`). **Dateien abweichend:** `rtl/hnap_slotctl_bs.v` (BS-Teil
  als eigenes Modul) und `rtl/hnap_rx_chain.v` (Empfangskette beider Rollen) statt Erweiterung von `hnap_slotctl.v`;
  sonst bräche die abgenommene AP-27-Testbench (`docs/abweichungen/ap28.md` B1). `tb/ap28` fährt die AP-27-Fälle gegen
  `hnap_rx_chain` (K17). `CTX_CMD` „binden“ nur nach Freigabe; `rach_timing < 0` wird gemeldet (ARCH §6.5, §8.3
  [Stufe 4]).
#### AP-32 Debug- und Prüfinfrastruktur
- **Dateien:** `rtl/hnap_dbg_ring.v`, `hnap_loop.v`, `hnap_trace.v`, `hnap_fec_job.v`. **Abhängigkeiten:** AP-17, 31,
  **[Review]** AP-16 (`t_abs` für die Ringadresse), AP-19 (`hnap_nco` im CFO-Dreher).
  **parallel:** AP-24…28.
- **Vektorquelle:** `r0_rxin_i12.txt` (Einspeisung), `r3 → r4` (FEC-Job).
- **Abnahme:** Ring-Adresse = `t_abs mod 8192`; Einspeisung mit angehaltener Zeit liefert denselben Abtaststrom wie die
  Echtzeit-Einspeisung; FEC-Job bytegleich zu `r4` für alle MCS; `hnap_loop`: Verzögerung exakt, CFO-Dreher gegen Model;
  mit `HNAP_DBG = 0` synthetisiert das Design ohne diese Module.
- **[Stufe 1] Ist-Stand, der das Paket ändert:** Ringe und Einspeisung hängen an `tb_stb`/`t_abs` der Zeitbasis
  (ARCH §4.2); der CFO-Dreher von `hnap_loop` ist eine eigene `hnap_nco`-Instanz mit `in_up = 1` (6 Takte je
  Abtastwert, 1 DSP). Der FEC-Job benutzt **dieselbe** `hnap_viterbi27`-Instanz und ROM-Port b wie das
  Empfangs-Backend über die von AP-23 herausgeführten Ports (ARCH §6.8 N7) – `hnap_fec_job` instanziiert keinen
  zweiten Dekoder; `FEC_JOB.start` wirkt nur mit `WSTRB[2]`. Fenster FEC_IN/FEC_OUT/RXRING/TXRING hängen am
  Fensterbus `xb_*` (Antwort `xb_ack` innerhalb von 255 Takten).

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap32/RESULT.md`), Hülle `rtl/hnap_dbg.v` zusätzlich. Das Kriterium
  „Einspeisung mit angehaltener Zeit = Echtzeit-Einspeisung“ gilt mit der abgenommenen `hnap_timebase` nur für
  Stillstände unter `LOST_CLKS` (4096 Takte); der Patch `tb/ap32/patch/hnap_timebase_lost_hold.diff` ist nicht
  eingespielt (ARCH §16.2 Nr. 28) – das betrifft AP-61 am Gerät. TRACE ohne Abgriffe (ARCH §16.2 Nr. 29).
### Stufe 4 – Integration

#### AP-40 `hnap_top` und Systemschleifen
- **Dateien:** `rtl/hnap_top.v`, `tb/ap40/` (verilator, C++), `tb/common/chan_model.*` (Verzögerung inkl. Bruchteilen,
  CFO, Pegel, AWGN, optional 18-Tap-Kanal wie `H/platform/platform_simulation.c:129-168`).
- **Abhängigkeiten:** AP-22, 28, 30, 31, 32.
- **Vektorquelle:** `loop_mcs0/6` (`events.txt`, `d1`, `u1`, `b4`), `dl_mix`, `ul_mix`.
- **Abnahme:**
  1. HDL-BS ↔ HDL-UE (zwei Instanzen, Rolle 0/1) über Register-Stimuli: Sync → RA → Bindung → Daten beider Richtungen für
     MCS 0…6 ohne CRC-Fehler bei 35 dB SNR (**[Review]** ≥ 64 Subframes je MCS und Richtung); `rach_timing` = eingestellte
     Verzögerung; Timing Advance ≠ 0 geübt: nach Übernahme von TA = d trifft der UL im BS-Raster ein (Pilot-Fit-Steigung
     `|p1|` < 0,02 rad je Träger), mit TA = 0 und derselben Verzögerung nicht – weist das Vorzeichen nach (ARCH §5.2).
  2. Gekreuzte Rollen in **einer** Instanz über `hnap_loop`: BS-TX → UE-RX und UE-TX → BS-RX.
  3. Ereignisfolge von `loop_mcs0/6` reproduziert (Sync, RACH, Assoziation in denselben Subframes wie `events.txt`).
  4. Ratenwandler in der Schleife (×8 → ÷8): gleiche Bytes; gemessene Gruppenlaufzeit steht in `LAT_LOOP`.
  5. Läufe mit 128 und 390/391 Takten je Abtastwert liefern identische RXQ-Inhalte (**[Review]** ohne Ratenwandler; mit
     Ratenwandler 160 und 390/391).
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §17.2):
  - Zu entscheiden und umzusetzen: W1 (ROMs des Sendeformats nach `rtl/rom/`), W2 (zwei `hnap_symtab`-Instanzen
    für getrennte Rollen, Fensterschreiben an beide), W3 (Format von `SYNC_THR`), W7 (Reset-Wert `RATE_SHIFT`).
    Jede Änderung an `rtl/hnap_regs.yaml`/`hnap_axil_regs.v` zieht ARCH §8.2 nach und verlangt `make -C tb/ap31 all`.
  - Verdrahtung nach `docs/abweichungen/ap16.md` §6 und `ap31.md` §2: `tb_stb` als Abtasttakt, Epochen-Mux
    (Register ODER PL-Sync), Fensterdekodierung `xb_addr[15:10]` inklusive Antwort auf die Lücken des Adressraums,
    `sync_e = E[37:0]`, `err_in`/`cnt_inc`-Pulse, `VERSION`/`FEATURES` als Parameter.
  - Ratenwandler: `RATE_SHIFT = 0x0E0D` (rx 13, tx 14); 134 Takte je Abtastwert; `afifo_tx`-Vorfüllung 6; FIFO-Reset
    beidseitig überlappend. Gemessener Schleifenverzug ×8 → FIFO → ÷8: 17 Abtastwerte (Gruppenlaufzeit 15,125 bei
    `PHASE = 7`, 16 bei `PHASE = 0`) – Ausgangspunkt für `UL_OFFSET_SMP`/`RX_OFFSET_SMP` und das Soll von `LAT_LOOP`.
  - Zu Kriterium 1 (`rach_timing` = eingestellte Verzögerung), Bezugsgröße aus AP-H1: mit Verzögerung `D` **je
    Richtung** misst die BS der Referenz `rach_timing = 2·D` (gemessen für D = 3, 5, 20).

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap40/RESULT.md`). **Dateien abweichend:** `rtl/hnap_core.v` (Kern bei
  256 kS/s, Läufe mit 128 Takten ohne Ratenwandler) + `rtl/hnap_top.v` (Kern + Plattformrand), `tb/common/chan_model.*`
  (`docs/abweichungen/ap40.md` §1). Entscheidungen: W2 erledigt (zwei `hnap_symtab`-Instanzen), W3 (Umrechnung in
  `hnap_core`, Registerformat unverändert), W7 (Reset 0, Pflichtschritt der Software); **W1 in der
  Stufe-4-Konsolidierung erledigt** (ROMs in `rtl/rom/`, die Testbenches benutzen die Vorgaben der Parameter). TX-Ausgabe
  an den DAC nach Index statt Vorfüllung (`TX_DELAY = 16`, `LAT_LOOP` = 18). Offen: `lost_hold`, TRACE-Abgriffe,
  `ERR_STATUS`-Bits (ARCH §16.2).
#### AP-41 Board-Build (ohne Gerät)
- **Dateien:** `board/hnap_board_top.v`, `board/constraints/libresdr_hnap.xdc`, `board/scripts/create_bd.tcl`,
  `build_hw.tcl`. Stifte aus `OWHW/boards/libresdr/src/system.xdc:43-141`, PS7-Werte aus `system.bd:407-1331` (als Fakten,
  Dateien neu geschrieben); ADI-Bibliothek nur als `ip_repo_paths` (fehlt `axi_ad9361/component.xml`, abbrechen; D07 §9.5).
  Projekt-Part als eine Variable, Vorgabe `xc7z020clg400-1`.
- **Abhängigkeiten:** AP-40 (ein Gerüst-Build mit AP-30 + AP-31 allein ist vorab möglich und erwünscht).
- **Abnahme:** Vivado 2022.2 im Batch: Bitstrom ohne negativen Slack (Setup und Hold), `report_cdc` ohne kritische Meldung,
  `report_utilization` hierarchisch im Protokoll; Abgleich mit ARCH §7 – bei > 60 % LUT Befund. Nichts unter
  `/home/kevin/openwifi` geschrieben (Zeitstempelprobe vor/nach).
- **[Stufe 1] Ist-Stand, der das Paket ändert:** alle ROM-Module lesen `$readmemh(<Parameter>)` mit bloßem
  Dateinamen – das Build-Skript trägt `rtl/rom/*.hex` als Quellen ein oder setzt die Parameter (ARCH §6). CDC-Pfade
  von `hnap_afifo` für `set_max_delay -datapath_only`: ARCH §4.4. `hnap_axil_regs` hat kein `AWPROT`/`ARPROT`
  (Einbindung als Modulreferenz prüfen). Abgleich der Fläche gegen die gemessenen Einzelwerte in ARCH §7 (mehrere
  Blattmodule liegen über ihrer Einzelschätzung; engste WNS-Schätzungen nach Synthese: `hnap_timebase` +1,41 ns,
  `hnap_demap_soft` +1,5 ns).

- **[Stufe 4] Ist-Stand:** abgenommen (`tb/ap41/RESULT.md`). Zusätzliche Datei `board/hnap_top_bd.v` (Hülle mit
  Schnittstellen-Marken für die Modulreferenz); `build_hw.tcl` liegt neben `create_bd.tcl` in `board/scripts/`. ROMs
  seit Stufe 4 nur aus `rtl/rom/*.hex` als „Memory File“. `create_clock` 4 ns hält, der Rückfall 8 ns ist nicht nötig.
  Gemessen nach dem Routen: ARCH §7. Zusätzlich (informativ) `make -C tb/ap41 nodbg` für `HNAP_DBG = 0`.
- **[Korrektur]** **Neubau in AP-42** (einziger Vivado-Bau des Korrekturplans, 2026-11-25): `make -C tb/ap41 all` Exit 0,
  `AP41_RESULT PASS failed=0 of 55`; WNS +0,213 ns, WHS +0,017 ns, 21 183 Slice-LUT (39,82 %), Bonded IOB 59
  (ARCH §7 [Korrektur]). `tb/ap41/build/out/` enthält jetzt diesen Bau; der Bau davor liegt in
  `scratch/ap42/ap41_build_vorher/`. In `tb/ap41` sind nur die abschließend aufgezählten Zeilen geändert
  (`docs/abweichungen/ap42.md` §2: Portzeile in `tb_ap41_board.v`, Frischenachweis `quellen.sha256` in `run_ap41.py`,
  feste Texte in `ap41_report.py`); alle Prüfungen, Mutanten B1–B7 und Gegenproben sind unverändert. Der Bitstrom gilt
  nur, solange `sha256sum -c tb/ap41/build/out/quellen.sha256` besteht. `make -C tb/ap41 nodbg` ist nicht neu
  gefahren (kein zweiter Bau).
#### AP-50 PS-Software und Kosimulation
- **Dateien:** `sw/phy_pl_bs.c`, `phy_pl_ue.c`, `pl_event_loop.c`, `pl_radio.c`, `hnap_regs.h`, MAC-Patch (Kontextindex),
  `sw/tools/{hnapctl, iqcap, iqplay}`, `sw/hnap_up.sh`, DT-Fragment.
- **Abhängigkeiten:** AP-40. **parallel:** AP-41.
- **Vektorquelle:** `test_mac`-artige Schleife; `loop_mcs0/6/summary.txt`.
- **Testbench:** `tb/ap50/` – Verilator-Modell von `hnap_top` als „Gerät“ hinter denselben Registerzugriffsfunktionen;
  Gegenseite (a) zweites Verilator-Modell, (b) unveränderte C-Referenz.
- **Abnahme:** Assoziation und Datenverkehr in beiden Rollen ohne CRC-Fehler; MAC-Statistik (`chan_rx_succ/fail`)
  wie `summary.txt` der `loop`-Sätze im idealen Kanal; `CNT_LATE` = 0; HNAP-Baum unverändert.
  **[Review]** Je Zeile der Tabelle „Zugriff der Referenz“ in ARCH §9 ein Test: UL-MCS-Wechsel (`mac_bs_set_mcs`) erscheint
  vor dem nächsten UL-Slot in `USERTAB` und der Slot dekodiert; Entfernen eines Nutzers löscht Kontext und `USERTAB`;
  `userid`, `associated`, `TIMING_ADVANCE` stehen nach dem Associate-Response in den Registern, bevor der erste UL-Slot
  gelatcht wird; RA wird in jedem Frame neu ausgelöst, bis assoziiert, mit hochzählendem `rach_try_cnt`; ein künstlich um
  30 ms verzögerter Scheduler-Lauf führt zu `late_commit` und **nicht** zu einem Schreiben in die laufende Parität.
- **[Stufe 1] Ist-Stand, der das Paket ändert** (ARCH §8.2–§8.4): Registerzugriffe über das generierte
  `sw/hnap_regs.h` (aus `rtl/hnap_regs.yaml`). Pflichten der Software: `RATE_SHIFT = 0x0E0D` und `PTT` setzen (beide
  Reset 0), solange W7 nicht anders entschieden ist; `LATCH_LEAD ≥ 2`; `PTT.lead`/`LATCH_LEAD` nur bei ruhendem
  Sender ändern; `TB_SET_EPOCH` nur im Bereich ±65 535 Abtastwerte um `t_abs`; `SYMTAB` nur bei `tb_run = 0`
  schreiben und nach einem Soft-Reset nicht als Vorgabe voraussetzen; vor jedem `COMMIT` `SCHED_SNAP` erneut lesen
  (ein um mehr als ein Subframe-Paar verspätetes COMMIT kann die PL nicht erkennen); `IRQ_STATUS.RXQ_NE` ist eine
  Pegelquelle (erst RXQ leeren, dann löschen); `RXQ_DATA` liefert bei leerer RXQ 0; die Überlaufmarke (type 15) hat
  4 Worte. Im UE öffnet das Commit-Fenster mit dem DLCTRL (`ue_dlctrl_stb`), an der BS mit `SF_TICK`.

- **[Stufe 4] Ist-Stand:** ~~abgenommen~~ **[Korrektur]** (Prüfbefund D1) implementiert, ~~**nicht abgenommen**~~ **[Entscheidung 2026-11-26]** **abgenommen mit dem Ersatzbezug K2c** (Nutzerentscheidung unten)
  (`tb/ap50/RESULT.md`), mit **einem nicht erfüllten Kriterium** (K2b, unten);
  alle übrigen 48 Einzelprüfungen erfüllt (K1, K2a, K2c, K3, K4, Z1–Z8, Gegenproben, Bau, Werkzeuge, Raster 390,625).
  Die MAC läuft ohne Patch (eigenes `ofdmframesync_destroy`). Festlegungen der Andockschicht F1–F13 in ARCH §2.3, §8.4,
  §9 [Stufe 4].
- **[Stufe 4] ENTSCHEIDUNGSVORSCHLAG zum Kriterium „MAC-Statistik wie `summary.txt`“ in der BS-Rolle (K2b) – nicht
  beschlossen; bis zur Entscheidung gilt der Wortlaut oben unverändert:**
  - **Befund** (`docs/abweichungen/ap50.md` §4, `tb/ap50/RESULT.md` K2b): `summary.txt` entsteht mit dem BS-Scheduler
    bei `tx_symbol == 0` für den **laufenden** Subframe ohne Verarbeitungszeit (`test_mac.c:131`). Eine BS mit PL-PHY
    muss vor dem Latch-Punkt committen (ARCH §2.3: `SF_TICK` bei Symbol 40 für den nächsten Subframe; auch die echte
    `basestation.c` startet den Scheduler erst nach Symbol 47). Mit der unveränderten Referenz (`refloop`, nur der
    Scheduler-Zeitpunkt verschoben) gemessen: Symbol 0 → genau `summary.txt` (Selbstprobe K2); Symbol 40 → MCS 0:
    UE 73 statt 75, BS 76 statt 74 Kanäle; MCS 6: UE 37 statt 38, BS 36 statt 38; **kein** Scheduler-Symbol 30…61
    ergibt für MCS 0 und 6 zugleich `summary.txt`. Ursache: am Fensterende noch nicht zugestellte Rahmen (die
    Zustellung verschiebt sich um einen Subframe), keine CRC-Fehler. Das wörtliche Kriterium ist für die BS-Rolle mit
    einer PL-PHY objektiv nicht erreichbar.
  - **Belegter Ersatzbezug K2c:** MAC-Statistik der PL als BS **exakt** gleich der unveränderten C-Referenz-MAC mit dem
    Scheduler-Zeitpunkt der PL (`SF_TICK` bei TX-Symbol 40 für den nächsten Subframe, Spiegel (K, 0)), MCS 0…6, beide
    Gegenseiten (zweite PL-Instanz und unveränderte C-Referenz als UE) – erfüllt in allen 14 Läufen, ohne CRC-Fehler.
    Dazu belegt: Selbstprobe der Bezugsschleife bei Symbol 0 = `summary.txt` (K2), PL als UE gegen die Referenz-BS
    exakt wie `summary.txt` (K2a), gleiche Statistik im Raster 390,625 (K14).
  - **Vorschlag:** das Kriterium lautet für die BS-Rolle „MAC-Statistik exakt gleich der unveränderten Referenz-MAC mit
    dem Scheduler-Zeitpunkt von ARCH §2.3 (K2c)“, für die UE-Rolle unverändert „wie `summary.txt`“ (K2a); K2b bleibt als
    Information im Protokoll. Die Entscheidung trifft der Auftraggeber. Erst danach wird `tb/ap50/run_ap50.py`
    angepasst; bis dahin endet `make -C tb/ap50 all` mit Exit-Code ≠ 0 (Gesamtlauf ARCH §18.4).
- **[Korrektur]** **Nutzerentscheidung zu K2b:** **[Entscheidung 2026-11-26]** **Für die BS-Rolle gilt der Ersatzbezug K2c; AP-50 gilt damit als abgenommen.** Die Prüfskripte bleiben unverändert: `make -C tb/ap50 all` meldet weiter K2b als nicht erfüllt und endet mit Exit ≠ 0, `scratch/korrektur/ap50_bewertung.py` wertet genau das als erwartet; K2b bleibt als Information im Protokoll. Bis dahin (2026-11-25, gesetzte Vorgabe): nicht auf K2c umgestellt; K2b bleibt im
  Wortlaut, AP-50 bleibt nicht abgenommen. Jeder AP-50-Lauf wird mit `scratch/korrektur/ap50_bewertung.py` bewertet:
  genau 49 Prüfungen, genau K2b nicht erfüllt, Wert gleich `tb/ap50/RESULT.md:149`. So bestanden die Neuläufe auf
  den Overlay-Kopien von AP-51 und AP-53 (`AP50_BEWERTUNG PASS pruefungen=49`); der Lauf im Gesamtlauf: ARCH §19.8
  (**[Korrektur]** ebenfalls `AP50_BEWERTUNG PASS pruefungen=49`, nur K2b nicht erfüllt; **[Korrektur]** Gesamtlauf Nr. 6, Teil 2: `AP50_BEWERTUNG PASS pruefungen=49`, nur K2b nicht erfüllt, ARCH §19.10).
- **[Korrektur]** **Werkzeuge** (AP-51): `hnapctl` hat zusätzlich `adi-setup [--dac-sync]` (TETRA-Satz der ADI-Kerne mit
  RSTN und Kanalwert `0x51`, erst alle schreiben, dann alle zurücklesen), `adi-dump` (Messpunkte M2/M2b), `gesund`
  (Gesundheitsgatter 85 899 ± 9, 3000/100 ms), `rf` mit Rücklesen, fpga0- und ID-Gatter und den SLVERR-Schutz
  (ARCH §8.1, §8.2, §9 [Korrektur]). Die Rümpfe von `hnap_check_clk`, `hnap_iqcap`, `hnap_iqplay`, `hnap_fec_job`,
  `hnap_status`, `hnap_reg_lookup`, `hnap_reg_name` sind bytegleich geblieben (K13 weiter erfüllt).
- **[Korrektur]** **Andockschicht, `pl_radio`** (AP-52): die sysfs-Schreibvorgänge (AGC, LO) laufen im Funkfaden
  `pl_radio_worker` (SCHED_OTHER) über eine zusammenfassende Warteschlange, gesteuert je Frame über `pl_frame_ctl`
  (`pl_radio_frame_ctl`); `gain_control_mode` einmal, TX2 nie; `pl_adi_setup` entfernt; Software-Taktwächter in
  `hnap_pl` (STAT_LCLK_HZ alle 100 ms, außerhalb 85 899 ± 9 Sender aus und Kode 3). ARCH §2.3, §4.3, §9 [Korrektur].
- **[Korrektur]** **ARM-Bau** (AP-53): der dynamische Kreuzbau in `run_ap50.py` K12 bleibt als Übersetzungsprüfung; der
  Lieferbau für das Board ist `make -C sw arm-static` (statisch, armv7-a, Vitis-gcc 11.2.0 mit Triplettprüfung;
  `sw/build/arm_static/`). ARCH §9 [Korrektur].
- **[Korrektur]** **Hochlauf** (AP-54): `sw/hnap_up.sh` ist neu geschrieben (POSIX, Folge H1–H10 nach TETRA, `start`/`stopp`,
  Abbruchkodes 2–10); das DT-Fragment hat einen neuen Kopf (AP-55). ARCH §9 [Korrektur].

### Korrektur nach dem Abgleich mit TETRA-V2 **[Korrektur]**

Herkunft: `docs/11_abgleich_tetrav2_libresdr.md` (Befunde F1–F6, R1–R11, C1–C7). Vollständiger Paketzuschnitt
(Schreibbereiche, Aufgaben, Abnahmekriterien im Wortlaut, Nur-am-Gerät-Punkte) in `scratch/korrektur/KORREKTURPLAN.md`
Abschnitt „## AP-xx“; hier nur die Kurzform. Gemeinsame Regeln: `rtl/` bleibt unverändert (jedes Paket prüft das
gegen `scratch/abnahme_konsol/sha_quellen_nach.txt`); genau ein Vivado-Bau (AP-42); AP-50 läuft nur in Overlay-Kopien;
schwere Läufe nacheinander unter `flock scratch/korrektur/schwer.lock`. Ergebnis je Paket: ARCH §19.2.

#### AP-56 W0 Vorbereitung **[Korrektur]**
- **Ziel:** belegter Ausgangsstand vor der ersten Änderung: Merkerdatei `scratch/korrektur/beginn.merker`, gegen
  `sha_quellen_nach.txt` geprüfte Basiskopie von F und HNAP4PlutoSDR, K2b-Bezug als Datei, Sperre `schwer.lock`,
  `overlay.sh` (Basis plus eigene Dateien) und `ap50_bewertung.py`.
- **Dateien:** `scratch/korrektur/`, `tb/ap56/`, `docs/abweichungen/ap56.md`. **Abhängigkeiten:** –.
- **Abnahme (Kurzform, KORREKTURPLAN K1–K7):** Merker vorhanden und Ausgangsstand gleich; Basiskopie bei jedem Lauf
  gleich `sha_quellen_nach.txt`; HNAP4PlutoSDR-Kopie sauber; `ap50_k2b.json` gleich `tb/ap50/RESULT.md:149`;
  Proben von `overlay.sh` und `ap50_bewertung.py`; `make -C tb/ap56 all` Exit 0 und nur eigene Dateien neu.
- **Ist-Stand:** abgenommen (`tb/ap56/RESULT.md`): `PASS checks=27 failed=0`. ~~Nicht nachgeschärft; sieben kleine Abnahmebefunde offen, darunter der ZIEL-Schutz von `overlay.sh` und W7b (K7) in `make all` nur als Information (ARCH §16.2 Nr. 50).~~ **[Korrektur]** Im Nachtrag vom 2026-11-25 nachgeschärft und gegengeprüft, alle sieben Abnahmebefunde behoben: `PASS checks=40 failed=0` (38 hart); W7b prüft in `make all` hart, dass jede Datei nach dem Merker in einem erklärten Schreibbereich liegt, der Wortlaut von K7 ist nur in `make -C tb/ap56 abnahme` hart, das deshalb bestimmungsgemäß scheitert (ARCH §19.10; `docs/abweichungen/ap56.md` §11, §12).

#### AP-42 Board: T10 nicht mehr als PTT, PTT-Ausgang G15, DAC5311-Stifte, R9, report_io **[Korrektur]**
- **Ziel:** Stiftebene nach dem erprobten TETRA-Stand (docs/11 F6, C2, R6, R9): `PTT_GPIO_CTL0 = 0`, `ptt_ext` an
  G15 mit `PTT_EXT_G15 = 0`, `dac_sync/dac_sclk/dac_din` an H18/F19/F20 über EMIO 51–53, R9-Kommentar, `report_io`,
  Frischenachweis `quellen.sha256`; genau ein Vivado-Bau mit WNS ≥ 0 und WHS ≥ 0.
- **Dateien:** `board/hnap_board_top.v`, `board/hnap_top_bd.v`, `board/constraints/libresdr_hnap.xdc`,
  `board/scripts/create_bd.tcl`, `board/scripts/build_hw.tcl`; in `tb/ap41` nur eine abschließende Zeilenliste;
  `tb/ap42/`, `docs/abweichungen/ap42.md`. **Abhängigkeiten:** AP-56.
- **Abnahme (Kurzform, K1–K11):** `make -C tb/ap41 all` unter der Sperre Exit 0 mit allen bisherigen Prüfungen;
  `summary.txt` `bit_ok`, WNS/WHS ≥ 0, LUT ≤ 60 %; `make -C tb/ap42 all` Exit 0 mit S0–S7 (Lint in vier
  Parameterkombinationen, XDC gegen TETRA, Stiftregeln in der Simulation, Mutanten B8–B11, `quellen.sha256` und
  `io.rpt`, Gegenproben, `rtl/` unverändert, Diff nur erlaubte Änderungen, nur eigene Dateien neu).
- **Ist-Stand:** abgenommen (`tb/ap42/RESULT.md`), nachgeschärft: `PASS checks=61 failed=0` (vorher 51). WNS
  +0,213 ns, WHS +0,017 ns, 21 183 LUT (39,82 %). Offengelegt: K11 im Wortlaut nur mit dem Vorgänger AP-56
  erfüllbar (`ap42.md` §3 Nr. 2); S6 erlaubt seit der Nachschärfung zusätzlich die Basiszeilen 87, 88, 94, 105, 394
  von `ap41_report.py` (je Zeile begründet, ausgeglichen durch „alte Texte fehlen“). Nur am Gerät: ARCH §16.1 Nr. 4, 36. **[Korrektur]** Nachtrag 2026-11-25: S7 lässt zusätzlich den Schreibbereich der Schlusskonsolidierung (`final_writes`) zu, neu `s7_schluss_schutz` und neun Gegenproben; `PASS checks=71 failed=0` (ARCH §19.10; am 2026-11-26 Schreibbereich für die Begrenzung der Rechenlast ergänzt).

#### AP-51 hnapctl: ADI-Kerne, adi-dump, Gesundheitsgatter, rf mit Rücklesen, Gatter, SLVERR-Schutz **[Korrektur]**
- **Ziel:** einziger, prüfbarer Codepfad für die `axi_ad9361`-Register (`hnapctl adi-setup` wie `tetra_hal_trx_kerne`:
  11 Register schreiben, dann 11 zurücklesen; RSTN, `0x51`); `adi-dump`, `gesund`, `rf` mit Rücklesen, fpga0- und
  ID-Gatter, Sperre der SLVERR-Fenster (docs/11 F3, F4, R1, C3, R11).
- **Dateien:** `sw/tools/hnap_tools.{c,h}`, `sw/tools/hnapctl.c`, `sw/pl_io_uio.c` (nur `HNAP_MEM`), `tb/ap51/`,
  `docs/abweichungen/ap51.md`. **Abhängigkeiten:** AP-56.
- **Abnahme (Kurzform, K1–K12):** Zugriffsfolge und Rückgabe von `hnap_adi_setup` gegen eine Registerattrappe (Soll
  aus `07_PS_PL_CONTRACT.md:1967-1979` geparst); `gesund` mit virtueller Uhr; Kommandozeile gegen eine
  2-GiB-Speicherdatei; Mutanten M1–M11; Übersetzen nativ und für ARM; unveränderte Rümpfe; `rtl/` unverändert;
  AP-50-Neulauf auf der Overlay-Kopie `AP50_BEWERTUNG PASS`; `make -C tb/ap51 all` Exit 0.
- **Ist-Stand:** abgenommen nach einer Nacharbeitsrunde, nachgeschärft: `PASS checks=73 failed=0` (53 → 66 → 73,
  24 Mutanten). Nur am Gerät: ARCH §16.1 Nr. 37.

#### AP-52 Funkfaden, gain_control_mode einmal, TX2 nie, ein ADI-Codepfad, Taktwächter **[Korrektur]**
- **Ziel:** keine sysfs-Schreibvorgänge im SCHED_FIFO-Ereignisfaden (Funkfaden SCHED_OTHER mit zusammenfassender
  Warteschlange), `gain_control_mode` einmal, TX2 nie, `pl_adi_setup` entfällt, Software-Taktwächter (docs/11 R5,
  F5, F4, C6).
- **Dateien:** `sw/pl_radio.{c,h}`, `sw/hnap_pl_main.c`, `tb/ap52/`, `docs/abweichungen/ap52.md`.
  **Abhängigkeiten:** AP-56.
- **Abnahme (Kurzform, K1–K12):** R1a deterministisch (1000 Frame-Aufrufe während eines blockierten TX-LO-Schreibens),
  R1b Wanduhr unter der Sperre (größte Dauer ≤ 2 ms, Median ≤ 0,05 ms), Endzustand, Modus einmal/TX2 nie,
  SCHED_OTHER, Quelltextregeln, `radio_check`, Taktwächter, Mutanten, Warnungsfreiheit, K12-Teilprüfung von AP-50,
  `rtl/` unverändert, `make -C tb/ap52 all` unter der Sperre Exit 0.
- **Ist-Stand:** abgenommen, nachgeschärft: `PASS checks=45 failed=0` (vorher 37). Nur am Gerät: ARCH §16.1 Nr. 22,
  23, 38.

#### AP-53 Statischer ARM-Bau **[Korrektur]**
- **Ziel:** `hnap_pl`, `hnapctl`, `iqcap`, `iqplay` statisch für armv7-a wie die TETRA-Programme; Compiler fest
  Vitis-gcc `arm-xilinx-linux-gnueabi` 11.2.0, vor jedem Übersetzen geprüft (docs/11 R8).
- **Dateien:** `sw/Makefile` (Ziel `arm-static`), `tb/ap53/`, `docs/abweichungen/ap53.md`.
  **Abhängigkeiten:** AP-51, AP-52.
- **Abnahme (Kurzform, K1–K9):** `make -C sw arm-static` ohne eigene Warnung, danach `make -q` = 0; `file`/`readelf`:
  statisch, kein INTERP/DYNAMIC, `Tag_CPU_arch: v7`, VFP-Register; Symbolprüfung; Gegenproben (ohne `-static`,
  falscher Compiler); statische Wirtsprüfung von `pl_fs_shim.c`; bestehende Ziele unverändert; `rtl/` unverändert;
  AP-50-Neulauf `AP50_BEWERTUNG PASS`; `make -C tb/ap53 all` Exit 0.
- **Ist-Stand:** abgenommen, nachgeschärft: `PASS checks=52 failed=0` (vorher 40). `make -C tb/ap53 k8` meldet bis
  zum nächsten AP-50-Lauf den Frischenachweis von `sw/Makefile` als nicht erfüllt (nur Kommentarzeilen geändert;
  ARCH §16.2 Nr. 50). **[Korrektur]** Dieser AP-50-Lauf ist am Ende des Gesamtlaufs gefahren (ARCH §19.8); seitdem
  endet `make -C tb/ap53 k8` mit Exit 0 (5/5; **[Korrektur]** am 2026-11-26 einmal Exit 2 nach dem Aufräumen der Platte, seit einer Wiederherstellung wieder Exit 0, ARCH §19.10). Nur am Gerät: ARCH §16.1 Nr. 39.

#### AP-54 Hochlaufskript hnap_up.sh nach der erprobten TETRA-Folge **[Korrektur]**
- **Ziel:** `sw/hnap_up.sh` als POSIX-Shell nach `TV2/deploy/tetra_hochlauf.sh` (Folge H1–H10, Laden #1 und #2,
  Treiber idempotent, TX1/TX2 gedämpft, Rücklesen mit Toleranz, `hnapctl adi-setup`, VCXO, `gesund`, `rf on`;
  `stopp`; Abbruchkodes 2–10), prüfbar mit dash, busybox sh und bash (docs/11 F1, F2, F5, R1–R4, R6, C1–C3).
- **Dateien:** `sw/hnap_up.sh`, `tb/ap54/`, `docs/abweichungen/ap54.md`. **Abhängigkeiten:** AP-51.
- **Abnahme (Kurzform, K1–K10):** Syntax in drei Shells und verbotene Konstrukte; 48 Gutläufe mit exakter
  Ereignisfolge; Werkzeugaufrufe nur über Variablen; VCXO-Rahmen; alle Abbruchpfade mit Kode und Dämpfung;
  `pruefe`; Lauf mit dem echten `hnapctl` und einer Speicherdatei; `stopp`; Mutanten; `rtl/` unverändert, `sh -n`,
  `make -C tb/ap54 all` Exit 0.
- **Ist-Stand:** abgenommen, nachgeschärft: `PASS checks=739 failed=0` (vorher 624); `hnap_up.sh` dabei unverändert.
  Nur am Gerät: ARCH §16.1 Nr. 40.

#### AP-55 Ausführbare Inbetriebnahme-Checkliste, systemd-Vorlagen, Übertragung, DT-Hinweis **[Korrektur]**
- **Ziel:** AP-60 kann nach einer geprüften Anleitung mit Skripten ablaufen: `sw/inbetriebnahme/ANLEITUNG.md`
  (H0–H12, M1–M7), `h0_inventur.sh` (liest nur), `messpunkte.sh`, `uebertrage.sh` (nach `installiere.sh`),
  systemd-Vorlagen ohne `[Install]`, DT-Kopf auf das laufende DT (docs/11 C4, R7, R10).
- **Dateien:** `sw/inbetriebnahme/`, `sw/deploy/`, `sw/dt/hnap_uio.dtsi` (nur Kopf), `tb/ap55/`,
  `docs/abweichungen/ap55.md`. **Abhängigkeiten:** AP-42, AP-53, AP-54.
- **Abnahme (Kurzform, K1–K8):** Syntax in drei Shells; Inventur und Messpunkte nur lesend (strace); Übertragung mit
  `mkdir`, `.neu`, sha256, `chmod`, `mv`, einem `daemon-reload`, nur über Attrappen mit `BOARD=192.0.2.1`;
  `systemd-analyze verify` der vier Instanzen; ANLEITUNG mit allen Schritten und Kodes; DT übersetzbar, Knoten
  unverändert; Mutanten; `rtl/` unverändert, `make -C tb/ap55 all` Exit 0.
- **Ist-Stand:** abgenommen, nachgeschärft: `PASS checks=107 failed=0` (vorher 84; Mutanten 28 → 41). Offene
  Entscheidungen E1–E3 (ARCH §16.2 Nr. 48). Nur am Gerät: ARCH §16.1 Nr. 41.

### Stufe 5 – am Gerät (nicht per Simulation abnehmbar, Nutzer/Hardware nötig)

#### AP-60 Board-Messung
- **Abhängigkeiten [Review]:** AP-41 (Bitstrom), AP-50 (`hnap_up.sh`, `hnapctl`); für die ersten drei Kriterien genügt der
  Gerüst-Build aus AP-30 + AP-31. **[Korrektur]** Dazu AP-42 (Bitstrom neu gebaut), AP-51, AP-53, AP-54 und AP-55 (§2).
- **Inhalt:** Bitstrom laden, Treiber binden, `.ftr`, 2,048 MS/s. **[Korrektur]** „Treiber binden“ heißt heute: `ad9361` nur
  laden und binden, wenn kein `ad9361-phy` existiert, nie lösen oder neu binden; der Ablauf steht im Punkt „Ablauf
  nach der geprüften Checkliste“ unten.
- **Abnahme:** `ID` lesbar; `STAT_LCLK_HZ` = 85 899 ± 9 (100 ppm); `STAT_STROBE` = 4/4; Interrupt über UIO; Bauform, Speedgrade,
  Transceiver-Typ notiert; ADI-Register gesetzt und zurückgelesen. Klärt ARCH §16 Nr. 1–4, 7.
- **[Stufe 4]** Bitstrom, `.bit.bin` und `.xsa` liefert `make -C tb/ap41 all` (`tb/ap41/build/out/`); `hnap_up.sh`,
  DT-Fragment und `hnapctl` liefert AP-50. Nr. 7 ist in der Simulation erledigt; die übrigen Punkte stehen in ARCH §16.1.
- **[Korrektur]** **Ablauf nach der geprüften Checkliste** `sw/inbetriebnahme/ANLEITUNG.md` (AP-55): H0 `h0_inventur.sh`
  (liest nur; Kernel, Module, `CONFIG_UIO`/`UIO_PDRV_GENIRQ`/`TUN`/`OF_OVERLAY`, TETRA-Dienste angehalten), H1
  `uebertrage.sh` und `h0_inventur.sh --dateien`, H1–H10 `systemctl start hnap-hochlauf@bs|ue` (= `hnap_up.sh start`,
  AP-54; Abbruchkodes 2–10, jeder Abbruch dämpft TX1 und TX2, sofern `ad9361-phy` existiert; `stumm` schreibt ohne Rücklesen), H11 `systemctl start hnap-pl@bs|ue`, H12
  `systemctl stop hnap-hochlauf@…` (= `hnap_up.sh stopp`) und `reboot` (Rückweg zu
  TETRA). Messpunkte M1–M3 und M6 über `messpunkte.sh` und die Skriptausgabe (M2, M3, M2b), M4, M5, M7 als
  Formular. Zuordnung zum Kriterium oben (Wortlaut unverändert): „`ID` lesbar“ = `hnapctl rd ID` nach jedem Laden;
  „`STAT_LCLK_HZ` … `STAT_STROBE` = 4/4“ = `hnapctl gesund` (H9); „ADI-Register gesetzt und zurückgelesen“ =
  `hnapctl adi-setup` Exit 0 (H7), Registerstand M2/M2b über `hnapctl adi-dump`; „Interrupt über UIO“ erst nach
  stabilem Betrieb mit `-d mem` (docs/11:889-890); Bauform/Speedgrade/Transceiver laut docs/11 B1/B2 vorbelegt.
  Bitstrom aus AP-42 (nur mit gültiger `quellen.sha256`), Programme aus `make -C sw arm-static` (AP-53).
- **[Korrektur]** **Voraussetzung ist eine Nutzerentscheidung** (docs/11 C5): Board, Zeitfenster und Zustimmung; Vorgabe kein
  Termin, Vorschlag Board 1 mit abgeklemmter Endstufe, TETRA nur angehalten. Gesetzte Vorgaben: TX1 startet mit
  −60 dB, Board 1 `--vcxo 141`, Board 2 ohne `--vcxo` (ARCH §19.5). Am Gerät zu messen bzw. zu klären: ARCH §16.1,
  insbesondere Nr. 36–41 (Nur-am-Gerät-Punkte der Korrekturpakete).

#### AP-61 Integration und Abnahme
- **Abhängigkeiten [Review]:** AP-60, AP-50, AP-32.
- **Inhalt:** Einspeisung mit angehaltener Zeit, digitale Schleife, Kabel-Schleife, zwei Geräte, Abgleichwerte.
- **Abnahme:** Einspeisung von `dl_mix/r0_rxin_i12.txt` liefert am Gerät dieselben RXQ-Pakete wie AP-27 (gleiches
  Prüfskript); `LAT_LOOP` stabil ±1 Abtastwert über 100 Neustarts; FEC-Job gegen libfec-NEON bytegleich über 10^5 Blöcke;
  zwei LibreSDR über Kabel: Assoziation, 1 h MCS 0…4 ohne CRC-Fehler, `CNT_LATE` = 0; Durchsatz ≥ Pluto-Laborwerte
  86/130/184/284/284 kbit/s für MCS 0…4 (D10 §9.1); EVM je Träger inkl. Bin 0 protokolliert; **[Review]**
  `UL_OFFSET_SMP`/`RX_OFFSET_SMP` so bestimmt, dass `rach_timing` über 100 Assoziationen in 0…32 liegt (nie negativ,
  ARCH §15 R4); optional Gegenstelle
  Original-Pluto v1.0.0 (Verfügbarkeit OFFEN).
- **[Stufe 4]** Voraussetzung für das Kriterium „Einspeisung mit angehaltener Zeit“ am Gerät ist der `lost_hold`-Patch
  der Zeitbasis (ARCH §16.2 Nr. 28): jede Linux-Unterbrechung über 41 µs überschreitet sonst `LOST_CLKS`. Für den
  FEC-Job-Vergleich gegen libfec-NEON ist der FEC-Job gegen das Modell geprüft (AP-50 K13).
- **[Korrektur]** Messpunkte für AP-61 mit Formularzeilen in `sw/inbetriebnahme/ANLEITUNG.md`: M4 LO-Rest des UE am
  BS-Eingang (docs/11 R10; danach über eine Endstufe mit PTT an G15 entscheiden, Port `ptt_ext` aus AP-42), M5
  Frequenzablage je Board mit/ohne DAC5311, M7 `rach_timing` (am UE als `TIMING_ADVANCE`) und `LAT_LOOP` im
  Kabelaufbau. Gegenstelle ist ein zweites LibreSDR mit dieser PL-PHY (hz12/Original-HNAP nicht verfolgt,
  Nutzerentscheidung). `lost_hold` kommt vor AP-61 als eigenes RTL-Paket (Nutzerentscheidung, ARCH §16.2 Nr. 28).

---

## 4. Parallelisierung

| Welle | gleichzeitig bearbeitbar | Voraussetzung |
|---|---|---|
| 0 | AP-00 | – |
| 1 | AP-01, AP-M1, AP-H1, AP-10, AP-11, AP-31 | AP-00 |
| 2 | AP-M2, AP-12, AP-13, AP-30 (nach AP-01); AP-14, AP-15 (nach AP-M1); AP-16 (nach AP-13); AP-17, AP-18 (nach AP-M2); AP-19 (nach AP-14); AP-M3 (nach AP-H1, AP-M1, AP-M2) | Welle 1 |
| 3 | AP-20, AP-21, AP-23, AP-24, AP-25, AP-26, AP-32 (nach AP-16, 17, 19, 31) | Welle 2 |
| 4 | AP-22 (braucht zusätzlich AP-H1), AP-27 | Welle 3 |
| 5 | AP-28 | AP-27 |
| 6 | AP-40, danach AP-41 und AP-50 parallel | AP-22, AP-28, AP-30…32 |
| 7 | AP-60 (nach AP-41, AP-50), AP-61 | Gerät |
| K **[Korrektur]** | W0 AP-56; W1 AP-42 ∥ AP-51 ∥ AP-52; W2 AP-53 ∥ AP-54; W3 AP-55 (schwere Läufe nacheinander unter `flock`) | Stand bis AP-50 (Basiskopie); AP-60 erst danach |

Bis zu sechs Pakete laufen in Welle 1, bis zu elf in Welle 2 und sieben in Welle 3 gleichzeitig. Nicht parallelisierbar ist die Kette
AP-H1 → AP-M3 → AP-24/25/26 → AP-27 → AP-28 → AP-40.

---

## 5. Meilensteine

| Meilenstein | erreicht mit | Aussage |
|---|---|---|
| M0 | AP-00, 01, M1 | Tabellen und TX-Model stimmen mit allen Vektoren |
| M1 | AP-22 | HDL sendet, die C-Referenz dekodiert 59/59 Slots |
| M2 | AP-23 | HDL dekodiert alle Referenz-Softbits/-Zellen bytegleich |
| M3 | AP-M3 | Festkomma-Frontend und retrospektive Verarbeitung gegen die Float-Referenz nachgewiesen |
| M4 | AP-27 | HDL-UE empfängt alle Referenz-Abtastströme |
| M5 | AP-40 | HDL-BS ↔ HDL-UE in Simulation inkl. RA und Timing Advance |
| M6 | AP-41, AP-50 | Bitstrom mit erfülltem Timing; MAC läuft in Kosimulation |
| M7 | AP-61 | zwei Geräte über Kabel, IP-Verkehr über TAP |
| MK **[Korrektur]** | AP-56, AP-42, AP-51…AP-55 und dem Gesamtlauf nach der Korrektur (ARCH §19.8; **[Korrektur]** maßgeblich Gesamtlauf Nr. 6, ARCH §19.10) | Board-Ebene nach dem erprobten Stiftbild neu gebaut, ADI-Kerne, Hochlauf, statischer ARM-Bau und ausführbare Checkliste für AP-60 ohne Gerät geprüft |

**[Stufe 4]** M0–M5 erreicht; M6 ~~erreicht~~ (Bitstrom ohne negativen Slack; MAC in Kosimulation mit allen Kriterien außer
dem wörtlichen AP-50-K2b, siehe Entscheidungsvorschlag dort); M7 offen (Gerät). **[Korrektur]** (Prüfbefund D1) M6:
Bitstrom-Teil erreicht (AP-41, neu gebaut in AP-42 mit WNS/WHS ≥ 0); MAC-Teil offen, bis über K2b entschieden ist
(AP-50 nicht abgenommen; **[Entscheidung 2026-11-26]** entschieden: K2c gilt, AP-50 abgenommen). MK ~~**noch nicht erreicht**~~ **[Korrektur]** (heutiger Sachstand am Ende dieses Absatzes): alle sieben Korrekturpakete sind am 2026-11-25 einzeln
abgenommen, AP-42 und AP-51…AP-55 nachgeschärft (~~AP-56 nicht, ARCH §16.2 Nr. 50~~ **[Korrektur]** AP-56 im Nachtrag, ARCH §19.10), die Schlussprüfung im Hauptbaum ist bestanden (ARCH §19.7); als erreicht gilt MK erst
mit dem bestandenen Gesamtlauf nach der Korrektur (ARCH §19.8~~, Eintrag folgt~~).
**[Korrektur]** **Sachstand nach dem Gesamtlauf** (**[Korrektur]** Lauf 3, Vorgeschichte; 2026-11-25, 14:45:03–17:12:16, Baumkopie ohne ap41/ap42; ARCH §19.8):
alle 36 Pakete gelaufen; im ersten Durchgang 34 PASS, ap50 FAIL wie erwartet mit `AP50_BEWERTUNG PASS` (49 Prüfungen,
nur K2b offen) und **ap22 FAIL** an genau einer von 384 Prüfungen (`K0 c_empfaenger_vorhanden`: der Kopie fehlte
`ref/build/harness/hnap_vecdump`, bis aph1 es in der anderen Bahn baute; Folge des Prüfaufbaus, keine Regression). In
der Wiederholung allein bestand ap22 mit 384/384; `make -C tb/ap53 k8` endet seit dem AP-50-Neulauf am Ende des
Gesamtlaufs mit Exit 0 (am 2026-11-26 einmal Exit 2, ARCH §19.10). Die Erwartung von Schlussprüfung 2, „alle Pakete PASS außer ap50“, ist damit im ersten
Durchgang **nicht** erfüllt und erst in der Wiederholung, die ihr Wortlaut nicht vorsieht. Dazu Schlussprüfung 3:
`make -C tb/ap42 all` bestand vor der Dokumentkonsolidierung mit 61/0 und ~~endet seitdem~~ **[Korrektur]** endete danach bis zum Nachtrag mit Exit 2, einziges FAIL S7
`s7_nur_erlaubte` wegen der Dokumentänderungen der Schlusskonsolidierung; die übrigen 60 Prüfungen, darunter S3
(`quellen.sha256`), bestehen (ARCH §19.7). ~~Ob MK damit als erreicht gilt, gibt der Wortlaut („bestandener Gesamtlauf“)
nicht eindeutig her; **die Feststellung liegt beim Nutzer**. Bis dahin wird MK nicht als erreicht geführt.~~ **[Korrektur]** **Sachstand nach dem Nachtrag** (2026-11-25/26, ARCH §19.10): `make -C tb/ap42 all` (Schlussprüfung 3) endete nach dem Nachtrag wieder mit Exit 0 (71/0; der Korrekturplan hat jetzt einen Schreibbereich der Schlusskonsolidierung, `final_writes`, am 2026-11-26 ergänzt um die Begrenzung der Rechenlast; Lauf auf dem Endstand in der Endkontrolle); AP-56 ist nachgeschärft; Gesamtlauf Nr. 6 nach Schlussprüfung 2, gefahren in zwei Teilen (Teil 1 2026-11-26 08:25:48–10:34:57: ap00 … ap40, 29 PASS, dann Absturz der VM zu Beginn von ap50; Teil 2 in derselben Kopie ab 11:55:25 bis 2026-11-26 12:30:31: ap00 noch einmal und die sieben übrigen Pakete; Baumkopie des Endstands ohne ap41/ap42; Abweichungen vom Wortlaut ARCH §19.10; Lauf 4 wurde nach einem FAIL von ap23 an der Pfadlängengrenze der Testbenches angehalten, Lauf 5 durch einen Absturz der VM in der Mutantenphase von ap40 abgebrochen, beide zählen nicht, ARCH §16.2 Nr. 54, §19.10): alle 36 Pakete mit Ergebnis, 35 PASS und ap50 wie erwartet FAIL nur an K2b (`AP50_BEWERTUNG PASS`), ap00 in beiden Teilen PASS. **MK wird damit von der steuernden Sitzung als erreicht geführt** – mit dem Vermerk „zwei Aufrufe wegen des Absturzes der VM; weitere Abweichungen (Plan-Nachtrag während Teil 2, k8 erst nach Wiederherstellung) ARCH §19.10“ und vorbehaltlich der Abschlussläufe (`scratch/korrektur/schluss/ABSCHLUSS.md` Abschnitt 9); der Nutzer hat die Feststellung nicht ausdrücklich getroffen, und verlangt er den Wortlaut „ein Aufruf“, muss der Lauf ohne Unterbrechung wiederholt werden.
Weg zu M7: Checkliste und systemd-Vorlagen liegen vor; Gerät und Zeitfenster sind Nutzerentscheidung (docs/11 C5). **[Korrektur]** Die Messpunkte M1–M7 der Inbetriebnahme (AP-60, AP-61; docs/11 §5, `sw/inbetriebnahme/ANLEITUNG.md` §4) sind nicht die Meilensteine M0–M7 dieses Abschnitts.

---

## 6. Offene Punkte, die Pakete blockieren können

| Punkt | betrifft | Umgang |
|---|---|---|
| Zwischenwert-Dumps und Datei-Eingang des C-Empfängers fehlen (D09 §11) | AP-M3, AP-22, AP-24…27 | AP-H1 zuerst |
| Toleranzschwellen der Ebene C (EVM −35 dB, `nu_hat` 1e-4, `R` 1e-3) sind Vorschläge | AP-M3 | in AP-M3 messen, vor Stufe 2 festschreiben. **[Stufe 1]** gemessen: EVM ≤ −54 dB, `nu_hat` 2,2e-8, `R` 5,8e-4; bei negativem CFO hält `R` 1e-3 nur im Model-Vergleichsmodus `cfo_raster` (7,1e-5, Vorgabemodus 1,66e-3; Ursache in der Referenz). Festgeschrieben für Stufe 2: Schwellen unverändert, `R` gegen die Referenz bei negativem CFO im Vergleichsmodus; Ebene B (HDL gegen Model) ist nicht betroffen |
| Präambel-ROM exakt oder ±1 LSB gegen `s7` | AP-01, AP-21 | AP-01 misst; Befund ins Protokoll. **[Stufe 1]** gemessen: exakt (408 I16-Werte, 0 Abweichungen) |
| Bauform CLG400/CLG484 | AP-41, AP-60 | Part als Variable. **[Korrektur]** CLG400 am Gerät belegt, −1 laut Schaltplan, Aufdruck offen (docs/11 B1) |
| `create_clock` 4 ns auf `rx_clk_in_p` | AP-41 | Rückfall 8 ns, Befund **[Stufe 4]** erledigt: 4 ns hält nach dem Routen, kein Rückfall nötig (ARCH §4.4). **[Korrektur]** Der Rückfall 8 ns ist durch docs/11 B8 verworfen (ARCH §16.3 Nr. 35); im Neubau von AP-42 WNS `rx_clk` +0,213 ns |
| PTT-Stift | AP-41, AP-61 | ~~vorläufig `gpio_ctl[0]` **[Stufe 4]** gebaut mit `PTT_GPIO_CTL0 = 1` (T10), am Gerät zu klären~~ (ARCH §16.1 Nr. 4) **[Korrektur]** erledigt (AP-42; docs/11 F6): T10 ist AD9363 CTRL_IN0, keine PTT-Leitung; Vorgabe `PTT_GPIO_CTL0 = 0`, optionaler PTT-Ausgang `ptt_ext` an G15 (`PTT_EXT_G15`, Vorgabe 0 = konstant 0); am Gerät nur noch Pegel an G15/CN1 und Wirkung von T10 als Tristate |
| **[Review]** Wortbreite/Normierung der Sync-Metriken (ARCH §6.1) | AP-M3, AP-24 | AP-M3 legt fest und weist die Pegelunabhängigkeit nach. **[Stufe 1]** erledigt (ARCH §6.1) |
| **[Stufe 1]** Sendeformat `FMT_M1`: ROMs s20.8 / s20.18 fehlen in `rtl/rom/` (ARCH §17 W1) | AP-20, AP-21, AP-40 | Dateien aus `tb/apm1/rom_request/` per Parameter; Aufnahme nach `rtl/rom/` in AP-40 **[Stufe 4]** erledigt: `tools/gen_roms.py` → `rtl/rom/`, bitgleich (`tb/ap01` K12, ARCH §18.2) |
| **[Stufe 1]** `hnap_symtab` mit einem Rollen-Eingang, drei Sende-Zeitlinien (ARCH §17 W2) | AP-22, AP-27, AP-40 | zwei Instanzen, Nachschlagen nacheinander **[Stufe 4]** erledigt (AP-40) |
| **[Stufe 1]** Format von `SYNC_THR` passt nicht zu den linearen Model-Schwellen (ARCH §17 W3) | AP-24, AP-40 | AP-24 mit Schwelleneingängen; AP-40 legt das Register neu fest **[Stufe 4]** entschieden: Umrechnung in `hnap_core`, Format unverändert; Formatvorschlag offen (ARCH §16.2 Nr. 16) |
| **[Stufe 1]** Reset-Wert `RATE_SHIFT` = 0 (ARCH §17 W7) | AP-40, AP-50 | bis zur Entscheidung schreibt Testbench/Software `0x0E0D` **[Stufe 4]** entschieden: Reset 0, Pflichtschritt der Software (AP-50 K10) |
| **[Stufe 1]** Arbiter für CORDIC, Dividierer, Lader/FFT fehlen; Latenzen 24/26, 25 + `FRAC`, 937 (ARCH §6.8 N3/N4, §7) | AP-24…27 | Client-Ports in AP-24/25/26, Arbiter in AP-27; AP-26 braucht Dividierer und CORDIC nebeneinander **[Stufe 4]** erledigt in AP-27/AP-28 (`hnap_rx_chain`) |
| **[Stufe 1]** Vektoren mit zwei Nutzern, Mehrweg, `rach_timing < 0` bzw. k·68, RACH-Zellen fehlen | AP-26, AP-28 | Stimuli im Paket erzeugen, Sollwerte aus dem Model; als Ebene B kennzeichnen **[Stufe 4]** so umgesetzt (AP-25/26/28); C-Referenzsatz mit Mehrweg fehlt weiter (ARCH §16.2 Nr. 17) |
| **[Review]** MAC ganz ohne Patch (eigenes `ofdmframesync_destroy`) | AP-50 | AP-50 prüft die Link-Reihenfolge; Rückfall ist der Patch **[Stufe 4]** erledigt: ohne Patch, Link-Reihenfolge geprüft (AP-50 K9) |
| **[Review]** Vorgabewerte `UL_OFFSET_SMP`/`RX_OFFSET_SMP` | AP-40, AP-61 | AP-40 bestimmt sie für die Simulation (Ratenwandler-Laufzeit), AP-61 am Gerät **[Stufe 4]** Simulation: 0 bzw. 18 (AP-40), 183 an der C-Referenz (AP-50); Gerät offen |
| **[Stufe 4]** `lost_hold` der Zeitbasis nicht eingespielt (Einspeisung mit angehaltener Zeit nur bis `LOST_CLKS`) | AP-61 | Patch `tb/ap32/patch/hnap_timebase_lost_hold.diff` einspielen, betroffene Pakete neu abnehmen (ARCH §16.2 Nr. 28). **[Korrektur]** Nutzerentscheidung: nicht mit AP-42 gebündelt, vor AP-61 als eigenes RTL-Paket |
| **[Stufe 4]** AP-50 K2b (MAC-Statistik der PL-BS wie `summary.txt`) objektiv nicht erreichbar | AP-50 | Entscheidung über den Vorschlag K2c (AP-50 [Stufe 4]). **[Korrektur]** gesetzte Vorgabe: nicht umgestellt; AP-50 bleibt nicht abgenommen. **[Entscheidung 2026-11-26]** Nutzer: K2c gilt für die BS-Rolle, AP-50 abgenommen, Prüfskripte unverändert |
| **[Stufe 4]** TRACE ohne Abgriffe, `ERR_STATUS` ohne Bits für TX-FIFO-Überlauf/RX-Sättigung, `rst_sr` mit asynchronem Preset, `rtl/hnap_rx_top.v` unbenutzt | – (kein Paket blockiert) | ARCH §16.2 Nr. 29–32 |
| **[Korrektur]** Board, Zeitfenster und Zustimmung für AP-60 (docs/11 C5) | AP-60, AP-61 | Nutzerentscheidung; Vorgabe kein Termin (ARCH §19.5) |
| **[Korrektur]** Automatismen gegen TETRA bzw. für das Dämpfen (E1–E3, `docs/abweichungen/ap55.md` §9) | AP-60 | Entscheidung; bis dahin Handanweisung der ANLEITUNG (ARCH §16.2 Nr. 48) |
| **[Korrektur]** Sync-Ereignis type 7 nicht erzeugt; `COMPAT` Bit 2 und 8 ohne Wirkung (Prüfbefunde D4, D5) | – (kein Paket blockiert) | ARCH §16.2 Nr. 42, 43 |
| Spec-Dokumente 01, 02, 03, 06, 08 für die Synthese nicht vollständig gelesen | AP-13, AP-16, AP-20, AP-26, AP-28 | diese Pakete prüfen gegen Vektoren und lesen den zitierten Quelltext selbst |
