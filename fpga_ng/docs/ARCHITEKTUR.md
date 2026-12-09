# ARCHITEKTUR – HNAP-PHY in der PL des LibreSDR (endgültige Fassung)

Stand: 2026-11-23. Dieses Dokument ist die Synthese der drei Entwürfe `entwurf_clean-bitexact.md` (im Text **CB**),
`entwurf_reuse-openofdm.md` (**RO**) und `entwurf_risk-first-incremental.md` (**RF**). Es ist die verbindliche Vorgabe für den
`IMPLEMENTIERUNGSPLAN.md`.

**Kürzel:** `H/` = `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/src/`, `L/` = `…/HNAP4PlutoSDR/liquid-dsp/`,
`F/` = `…/HNAP4PlutoSDR/libfec/`, `REF/` = `/home/kevin/claude-ralph/hnap/fpga/ref/`, `D01`…`D10` = Spec-Dokumente
`fpga/docs/01_…md` … `10_…md`, `ADI/` = `/home/kevin/openwifi/openwifi-hw/adi-hdl/` (nur lesend),
`OWHW/` = `/home/kevin/claude-ralph/hnap/refs/openwifi-hw/`.

**Kennzeichnung:** *belegt* = Datei:Zeile oder Spec-Abschnitt angegeben. **[gemessen]** = in dieser Sitzung per Lauf geprüft.
**FESTLEGUNG** = Entscheidung dieses Dokuments. **SCHÄTZUNG** = nicht synthetisiert/simuliert. **OFFEN** = nicht belegt.

**Lesestand (ehrlich):** Vollständig gelesen wurden die drei Entwürfe und `09_referenz_build.md`. Aus `04`, `05`, `07`, `10`
wurden die entscheidungsrelevanten Abschnitte gelesen (D04 §4.8, §4.13, §6.5, §6.6, §7, §8; D05 §7.4–§9; D07 §5.4, §5.5, §9.3–§10;
D10 §7, §11.2–§11.4). `01`, `02`, `03`, `06`, `08` wurden **nicht** vollständig gelesen; Aussagen daraus sind über die Entwürfe
übernommen und mit `Dxx` zitiert. Wo ein Arbeitspaket von einem solchen Detail abhängt, verlangt der Implementierungsplan die
Prüfung gegen Vektoren statt gegen Text.

Nichts in diesem Dokument ist synthetisiert oder simuliert, außer den ausdrücklich als **[gemessen]** markierten Punkten.
**[Korrektur]** Das gilt nur für den ursprünglichen Entwurfsstand: Die mit **[Stufe 1]**, **[Stufe 4]** und **[Korrektur]**
markierten Stellen beruhen auf Simulation, Synthese und Vivado-Bau (Stände unten); am Gerät ist nichts davon gelaufen.

**Review-Stand:** Das Dokument wurde nachträglich gegen den HNAP-Quelltext und die Specs geprüft; die dabei korrigierten
Stellen sind im Text mit **[Review]** markiert und am Ende im Abschnitt „Review-Protokoll“ aufgelistet.

**Stufe-1-Stand (Konsolidierung, 2026-11-23):** Stufe 0/1 des Plans (AP-00…AP-19, AP-30, AP-31, AP-M1…M3, AP-H1) ist
implementiert und abgenommen. Alle dort festgelegten Abweichungen und Präzisierungen (`docs/abweichungen/<paket>.md`,
`tb/<paket>/RESULT.md`) sind hier eingearbeitet und mit **[Stufe 1]** markiert; die Portlisten wurden gegen
`rtl/*.v` geprüft. Für Module mit **[Stufe 1]** beschreibt dieses Dokument den Ist-Stand von RTL und Golden-Model;
bei Widerspruch gilt der Quelltext (`rtl/`, `model/hnap_fxp/`). Zusammenfassung, Zuordnung der Quellen und die
zwischen den Paketen gefundenen Widersprüche stehen in §17, die Nähte der Folgepakete in §6.8. Zahlen mit
**[Stufe 1]** sind Messwerte der Paket-Testbenches; Flächen- und Timingangaben dort sind Out-of-context-Schätzungen
nach der Synthese (Vivado 2022.2, xc7z020clg400-1, 10 ns), nicht platziert.

**Stufe-4-Stand (Konsolidierung, 2026-11-24):** Alle Pakete AP-00…AP-50 (Stufe 0 bis 4 des Plans: AP-20…AP-28,
AP-32, AP-40, AP-41, AP-50 dazu) sind implementiert ~~und einzeln abgenommen~~. **[Korrektur]** (Prüfbefund D1) Einzeln
abgenommen sind AP-00…AP-41; **AP-50 ist implementiert, aber nicht abgenommen**, solange sein Kriterium K2b nicht
erfüllt ist (`make -C tb/ap50 all` endet mit Exit ≠ 0; PLAN §1 Regel 3; §16.2 Nr. 27, PLAN AP-50). **[Entscheidung 2026-11-26]** Der Nutzer lässt für die BS-Rolle den Ersatzbezug K2c gelten; AP-50 gilt damit als abgenommen, die Prüfskripte bleiben unverändert (§16.2 Nr. 27). Eingearbeitet sind
`docs/abweichungen/ap2*.md`, `ap32.md`, `ap40.md`, `ap41.md`, `ap50.md` und die OFFEN-Listen der zugehörigen
`tb/<paket>/RESULT.md`; die Stellen sind mit **[Stufe 4]** markiert. Die tatsächliche Modulhierarchie steht in §3.1,
die Schnittstellen der Zusammenbau-Module in §6.9, die nach dem Routen gemessenen Ressourcen und das Timing in §7,
die Zuordnung der Quellen, die Entscheidungen zu den Widersprüchen und das Ergebnis des Gesamtlaufs in §18, die
offenen Punkte getrennt nach „nur am Gerät klärbar“ und „noch in Simulation/RTL zu tun“ in §16. Außerhalb der
Dokumente wurde nur §17 W1 umgesetzt (`tools/gen_roms.py` erzeugt die ROMs des Sendeformats `FMT_M1` nach `rtl/rom/`,
Prüfung in `tb/ap01`, Bauskript und Testbenches lesen `rtl/rom/`, §18.2); das RTL-Verhalten ist unverändert (in drei
RTL-Dateien nur Kommentare). Fassung vor dieser
Konsolidierung: `scratch/stufe4/vorher/ARCHITEKTUR.md` (ebenso `IMPLEMENTIERUNGSPLAN.md`, die Ersetzungsskripte
`scratch/stufe4/ed_*.py`). Bei Widerspruch gilt weiterhin der Quelltext.

**Korrektur-Stand (Konsolidierung, 2026-11-25)** **[Korrektur]**: Nach dem Abgleich mit dem am Gerät laufenden TETRA-V2
(`docs/11_abgleich_tetrav2_libresdr.md`) sind die sieben Pakete des Korrekturplans AP-56, AP-42, AP-51, AP-52,
AP-53, AP-54 und AP-55 umgesetzt und einzeln abgenommen, AP-42 und AP-51…AP-55 danach nachgeschärft
(`scratch/korrektur/KORREKTURPLAN.md`, `wf_umsetzung_ergebnis.json`, `wf_nachschaerfung_ergebnis.json`; §19). **[Korrektur]** Im Nachtrag vom 2026-11-25/26 sind auch AP-56 nachgeschärft und `tb/ap42` S7 um den Schreibbereich der Schlusskonsolidierung ergänzt; nach zwei Abstürzen der VM ist die Rechenlast von `tb/ap40` und `tb/run_all.sh` begrenzt; maßgeblich ist Gesamtlauf Nr. 6 in zwei Teilen (§19.10).
Eingearbeitet sind die Abschnitte „Dokumentabschnitte“ und „Nachschärfung 2026-11-25“ von
`docs/abweichungen/ap42.md`, `ap51.md`…`ap56.md` sowie die Befunde A1–A4, H1–H4, D1–D11 der unabhängigen Prüfung
der Stufe-4-Konsolidierung (`scratch/korrektur/wf_pruefung_plan_ergebnis.json`); die Stellen sind mit **[Korrektur]**
markiert, überholte Aussagen durchgestrichen oder ausdrücklich als überholt gekennzeichnet. `rtl/` ist unverändert
(115 von 115 Dateien gleich der Basis, `scratch/korrektur/schluss/SCHLUSSPRUEFUNG.md` P6); geändert sind die
Board-Ebene (AP-42, der einzige Vivado-Bau), die PS-Software, das Hochlaufskript und die Inbetriebnahme-Unterlagen.
**Nichts davon ist am Gerät gelaufen.** Fassung vor dieser Konsolidierung: `scratch/korrektur/schluss/vorher/ARCHITEKTUR.md`;
Stand vor den Korrekturpaketen: `scratch/korrektur/basis/tree/docs/ARCHITEKTUR.md` (bytegleich; kein Paket hat die
Dokumente geändert); Bearbeitungsskripte `scratch/korrektur/schluss/ed_arch.py`, `ed_arch19.py` und, nach der
Übernahme der von außen abgebrochenen Arbeit, `scratch/korrektur/schluss/uebernahme/ed_uebernahme.py` (§19.9); **[Korrektur]** im Nachtrag `scratch/korrektur/schluss/nachtrag/doku6/ed_nachtrag6.py` (§19.10).
**Zeilenangaben:** Verweise der Form `ARCHITEKTUR.md:NNN`, `IMPLEMENTIERUNGSPLAN.md:NNN`, `docs/07…:NNN` und
`docs/11:NNN` in den Paketdateien, im Korrekturplan, in den Prüfbefunden und in Quelltextkommentaren (auch unter
`board/`, wo jede Änderung einen neuen Vivado-Bau verlangte) meinen die Fassungen **vor** dieser Konsolidierung, also die Dateien in
`scratch/korrektur/schluss/vorher/`. In den heutigen Fassungen liegen dieselben Stellen tiefer (dieses Dokument ist
um 642 Zeilen gewachsen, davon 37 in der Nacharbeit nach der Dokumentprüfung, §19.9; **[Korrektur]** im Abschluss mit dem Eintrag des Gesamtlaufs um weitere 120, davon 1 in §16.2 Nr. 50 und 119 in §19, zusammen 762; **[Korrektur]** im Nachtrag vom 2026-11-25/26 um weitere 319 – 11 in der neuen §16.2 Nr. 54 (die Zeilen 1 bis 1977 stehen an derselben Stelle wie nach dem Abschluss, die Zeilen 1978 bis 2516 liegen 11 Zeilen tiefer, das Review-Protokoll 319), die übrigen im neuen §19.10 vor dem Review-Protokoll –, zusammen 1081); für docs/11 steht die Umrechnung im Statusblock dort. Abschnittsverweise (§…)
gelten unverändert.

---

## 0. Kurzfassung

1. **Schnitt:** Die gesamte PHY (Ratenwandlung ×8/÷8, Zeitbasis, PTT, komplette Sendekette, Sync, CFO, Kanalschätzung,
   Entzerrung, Soft-Demapper, Deinterleaver, Viterbi, CRC-Prüfung, DLCTRL-Auswertung, RA-Detektion, Empfängerkontexte) liegt in
   der PL. Auf dem ARM bleiben MAC, TAP, CRC-Erzeugung der MAC-Kanäle, AD9361-Steuerung, AGC-Entscheidung, LO-Nachstimmung
   (§2.2, §14). Die Naht ist die vorhandene PHY↔MAC-Funktionsschnittstelle (`H/phy/phy_bs.h:78-82`, `H/phy/phy_ue.h:100-105`).
2. **Takt:** Der PHY-Kern rechnet in **FCLK0 (100 MHz)**; in der `l_clk`-Domäne des AD9361 liegen nur die ADI-IP und zwei kleine
   asynchrone FIFOs. **Zeitbasis sind ausschließlich gezählte 256-kHz-Abtast-Strobes**, nie FCLK-Takte. Der Kern ist
   „strobe-getaktet“ geschrieben und funktioniert für jede Taktzahl je Abtastwert ≥ 128 (§4).
3. **Rechenkern:** eigene, reine Verilog-2001-Module ohne Xilinx-IP/XPM (eigene 64er-FFT, CORDIC, Dividierer, Block-Viterbi in
   libfec-SSE2/NEON-Arithmetik, Async-FIFO). Retrospektive Verarbeitung aus einem Roh-Ringpuffer mit NCO am FFT-Lader, damit
   die Sample-Indizes aller Sync-Entscheidungen mit der Referenz übereinstimmen.
4. **Verifikation in drei Ebenen:** (A) Ganzzahliges bitgenau gegen die C-Vektoren, (B) Float-Blöcke bitgenau gegen ein neues
   Festkomma-Golden-Model, (C) dieses Model mit Toleranzen gegen die Float-Referenz. Alles mit iverilog/verilator; `xvlog` nur
   als Parse-Stufe, Vivado nur für den Board-Build.
5. **Ein Bitstrom für BS und UE**, Sende- und Empfangsrolle getrennt wählbar (gekreuzt = Selbsttest in einem Gerät).
6. **Referenzstand:** HNAP `master` 8c70b68 (= v1.0.0 on-air). Die drei v2-Unterschiede (Pilotlage, PN-Reset, DL-Austastung)
   sind über eine ladbare Symboltyp-Tabelle und Schalter vorbereitet.
7. **Ressourcen (SCHÄTZUNG):** ≈ 17,5 k LUT (33 %), 22,6 k FF (21 %), 47 DSP48 (21 %), 46 RAMB36 (33 %) des XC7Z020
   inklusive `axi_ad9361`; ohne Debug-Infrastruktur 28 RAMB36 (20 %). **[Stufe 1]** Die Blattmodule liegen nach
   Synthese teils über ihren Einzelschätzungen (Zeitbasis, Demapper, CORDIC, Lader; §7); die Summe ist noch nicht
   neu gemessen (AP-41). **[Stufe 4] Gemessen nach dem Routen** (AP-41, ganzer Bitstrom inklusive PS7,
   Interconnect und `axi_ad9361`, `HNAP_DBG = 1`): 21 193 LUT (39,84 %), 21 558 FF (20,26 %), 35 DSP48
   (15,91 %), 45 RAMB36 + 21 RAMB18 = 55,5 Kacheln (39,64 %); WNS +0,247 ns, WHS +0,014 ns
   bei `clk` 10 ns und `rx_clk` 4 ns. Unter der Umbauschwelle 60 % LUT (§7). **[Korrektur]** Nach dem Neubau von AP-42 (nur
   Board-Ebene geändert): 21 183 LUT (39,82 %), 21 557 FF (20,26 %), 35 DSP48, 45 RAMB36 + 21 RAMB18; WNS +0,213 ns,
   WHS +0,017 ns (§7 [Korrektur]).
8. **Drei Korrekturen an allen drei Entwürfen** (§1.3): Richtung der Interleaver-Tabelle **[gemessen]**, Größe des
   Permutations-ROM, `l_clk`-Verhalten während `dig_tune`.

---

## 1. Bewertung der drei Entwürfe

### 1.1 Gegenüberstellung

| Kriterium | CB clean-bitexact | RO reuse-openofdm | RF risk-first-incremental |
|---|---|---|---|
| Korrektheit ggü. Specs | Rahmen, Eigenheiten-Tabelle (16 Einträge), Sample-Index-Buchführung am gründlichsten; ROM-Größe 16 104 richtig | Wiederverwendungsbilanz ehrlich („openofdm trägt nicht“); ROM-Größe 16 128 falsch | Symboltyp-Tabelle trifft die fehleranfälligsten Stellen; ROM-Größe 17 104 falsch |
| Machbarkeit XC7Z020 | Fläche klein, aber 32 Takte je Abtastwert: Kanalschätzung > 1 Symbol, Viterbi 6,2 Symbole, DLCTRL-Ergebnis verzögert (CB §7.2) | 41 % LUT, teils per OOC-Synthese belegt; gleiche 32-Takte-Enge wie CB | 41 % LUT geschätzt; 390 Takte je Abtastwert, kein Block zeitkritisch (RF §7) |
| Verifizierbarkeit | drei Ebenen A/B/C, alles iverilog/verilator | Xilinx-IP erzwingt `xsim` (verschlüsselte Netzlisten, RO §9.2), zwei Simulationswege | wie CB plus Prüfung auf dem Gerät mit „angehaltener Zeit“ und Schattenbetrieb |
| Lizenzlage | kein Fremdcode im Kern; nur Tabellenfrage offen | Apache-2.0-Hilfsmodule, ADI-BSD-Pflicht, TETRA-Vorlagen ohne Lizenz, Vivado-EULA ungelesen (RO §1.3) | wie CB |
| Aufwand | hoch (alles neu + Golden-Model), nicht beziffert | ≈ 187 Personentage (RO §11) | ≈ 88 Personentage (RF §12), wirkt optimistisch |
| Inbetriebnahme-Risiko | PHY steht mit `l_clk`; Register brauchen CDC mit Timeout | wie CB; Board-Bring-up gut belegt (gemessene `axi_ad9361`-Größe) | am geringsten: PHY unabhängig von `l_clk`, Messregister, Latenzmessung; aber Phase 1 hängt an Linux-Echtzeit |

### 1.2 Ergebnis

**Basis ist CB** (Modulzerlegung, retrospektive Verarbeitung, Viterbi-Arithmetik, Drei-Ebenen-Verifikation, Eigenheiten-Tabelle).
Übernommen werden:

- aus **RF**: PHY-Takt FCLK0 mit Strobe-Zeitbasis und zwei CDC-FIFOs; eine einzige AXI-Lite-Naht ohne Register-CDC; ladbare
  Symboltyp-Tabelle; getrennte TX-/RX-Rolle; IQ-Ringe mit Zeitstempel-Adressierung; Einspeisung mit „angehaltener Zeit“;
  Latenzmessung `LAT_LOOP`; Messregister für `l_clk`; FEC-Coprozessor-Zugang (klärt NEON gegen SSE2 am Gerät).
- aus **RO**: Board-Fakten und Bring-up-Rezept (PS7-Werte, Stifte, Hochlauf-Reihenfolge, ADI-Registerliste); die am selben
  Board gemessene Größe von `axi_ad9361`; die Pluto-Koeffizienten `coefile_int.coe` für den Ratenwandler; das Prinzip „dünne
  Hülle je Rechenkern“, damit ein Kern später gegen Xilinx-IP tauschbar bleibt; `xvlog`-Parse als Pflichtstufe.

Nicht übernommen: Xilinx-IP im Kern (RO), eigener Filterentwurf statt Pluto-Koeffizienten (CB), PHY in `l_clk` (CB, RO),
Software-Rückfallebenen B1/B2 mit eigener Andockschicht und „unverändertes Software-Modem auf dem LibreSDR“ als Pflichtphase
(RF) – Begründungen in §13.

### 1.3 Befunde, die alle drei Entwürfe korrigieren

1. **Interleaver-Tabelle hat die umgekehrte Richtung [gemessen].** Alle drei Entwürfe schreiben
   `out_bit[p] = in_bit[perm[p]]`. Die gelieferten Tabellen `REF/vectors/tables/intlv_perm_mcs0..6.txt` sind aber die
   Vorwärtsabbildung „Zeile i = Ausgangs-Bitindex des Eingangsbits i“ (Kopfzeile der Datei; D09 §8.6; ebenso
   `REF/liquid_dump/il_perm_<n>.txt`, D04 §6.6). Nachgerechnet für MCS 0, 1, 5, 6 auf `dl_mcsN/s2_fecout_bits.txt` →
   `s3_intlv_bits.txt`: `out[tab[i]] = in[i]` stimmt in allen Bits, `out[i] = in[tab[i]]` stimmt nicht. Folge für die
   Architektur (§6.3, §6.4): **ein** ROM mit der Vorwärtstabelle genügt für beide Richtungen – der Sender **schreibt** Codebit
   `i` an Adresse `tab[i]`, der Empfänger **liest** für Codebit `i` das Softbit an Adresse `tab[i]`.
2. **ROM-Größe:** 1008 + 1000 + 2016 + 2008 + 3024 + 3016 + 4032 = **16 104** Einträge (codierte Bytes 126/125/252/251/378/377/504,
   D09 §8.7). CB ist richtig, RF (17 104) und RO (16 128) nicht.
3. **`l_clk` während `dig_tune`:** Der Treiber stellt beim Binden nacheinander 25, 40 und 61,44 MS/s ein (D07 §5.4,
   `ad9361_conv.c:452,465-468,697-698`); in 2R2T-LVDS ist `l_clk` = 4 × Rate (D07 §5.4), also bis 245,76 MHz. Ein PHY in
   `l_clk` mit `create_clock` 30 ns (CB §4.1, RO §5.4) würde in dieser Zeit weit außerhalb seines Constraints getaktet.
   Das ist der ausschlaggebende Grund für FCLK0 (§4, §13 E2).

---

## 2. PS/PL-Schnitt

### 2.1 In der PL

| Funktion | heute | Beleg |
|---|---|---|
| Ratenwandlung 2,048 MS/s ↔ 256 kS/s | Pluto-FPGA (`fir_compiler`, 129 Abgriffe) | D05 §5.3, D07 §5.4 |
| Zeitbasis TX/RX, DL/UL-Versatz 34 Symbole, Timing Advance, PTT | Threads, `tx_shift`, GPIO-Thread | `H/phy/phy_bs.c:78-79`, `H/phy/phy_ue.c:153-160`, `H/runtime/client.c:199-231` |
| Sendekette: Scrambler, Faltungscode, Punktierung, Interleaver, Repack, Mapping, Piloten, IFFT, CP, S0a/S0b/S1; Bau von DLCTRL, Sync-Info, Association Request inkl. deren CRC8 | `phy_bs.c`, `phy_ue.c`, `ofdmframegen` | `H/phy/phy_bs.c:123-304,530-547`, `H/phy/phy_ue.c:462-475,509-564,601-718` |
| Empfangskette: Präambelsuche, CFO, NCO, FFT, Kanalschätzung mit Polynomglättung, Pilot-Nachführung, Entzerrung, Soft-Demapper, Deinterleaver, Depunktierung, Viterbi, Descrambler, CRC-**Prüfung** | `ofdmframesync`, `phy_*`, libfec | `L/src/multichannel/src/ofdmframesync.c`, `H/phy/phy_common.c:166-190`, `H/phy/phy_ue.c:184-352`, `H/phy/phy_bs.c:306-506` |
| DLCTRL-Auswertung im UE | `phy_ue_proc_dlctrl` | `H/phy/phy_ue.c:212-239`; DL-Slot 0 beginnt 2 Symbole nach dem DLCTRL (D05 §7.3) |
| Empfängerkontext je Nutzer (BS), RA-Detektion, `rach_timing` | `ofdmframesync fs` in `H/mac/mac_bs.h:36`; `H/phy/phy_bs.c:567-581` | D05 §7.4 c |
| CFO-Filter beim Re-Sync (0,8/0,2), RSSI-Rohwert | `H/phy/phy_ue.c:168-173,426-430` | – |

### 2.2 Auf dem ARM

| Funktion | Grund |
|---|---|
| MAC: Scheduler, Assoziation, MCS-Wechsel, Fragmentierung, Queues, Nachrichten (`H/mac/*`), TAP | Protokolllogik mit dynamischem Speicher, Fristen im ms-Bereich (D05 §7.2, §7.5) |
| CRC16/CRC8-**Erzeugung** der MAC-Kanäle samt `rand()`-Füllbytes (`H/mac/mac_channels.c:108-124`) | liegt in der Referenz in der MAC; so bleiben die MAC-Quellen unverändert und die Kanalbytes der Vektoren (`s1_fecin_bytes`) sind unverändert einspielbar |
| AD9361: LO, Gain, FIR-Datei, Rate, ADI-IP-Register | Kernel-Treiber über SPI (D07 §9.4). **[Korrektur]** Die ADI-IP-Register (RSTN, Kanalwert, RATE, `dac_data_sel`) setzt nicht der Treiber, sondern `hnapctl adi-setup` über `/dev/mem` (AP-51, §8.2) |
| AGC-Entscheidung (`H/runtime/client.c:142-153`), TX-Gain-Regel `txgain = bs_txgain + (rxgain − bs_rxgain)` (`H/runtime/client.c:333-336`) | einmal je Frame bzw. einmal beim Start, braucht IIO-Schreibzugriff und `log10` |
| LO-Grobabgleich `phy_carrier_sync` (`H/runtime/client.c:302-348`) | IIO-Schreibzugriff, Mittelung über 16 Subframes |
| RSSI in dB | PL liefert den Energie-Rohwert, die PS rechnet `10·log10` |

### 2.3 Fristen der Software (FESTLEGUNG, Zahlen SCHÄTZUNG)

| Rolle | Interrupt | Frist | Reserve |
|---|---|---|---|
| BS | `SF_TICK` bei TX-Symbol `SCHED_SYM` (Vorgabe 40) von Subframe N | `COMMIT` der Parität (N+1)%2 bis `LATCH_LEAD` (Vorgabe 2) Symbole vor Symbol 0 von N+1 | 22 Symbole ≈ 5,8 ms (Referenz: 4,25 ms, D05 §7.5) |
| UE | `DLCTRL` nach Dekodierung (Ende DL-Symbol 1) | `COMMIT` je UL-Slot bis `LATCH_LEAD` Symbole vor dessen erstem Sendesymbol | ≈ 29 Symbole ≈ 7,7 ms abzüglich Timing Advance und PTT-Vorlauf (32 Symbole von DLCTRL-Ende bis UL-Slot 0, D10 §11.2) |

Fehlt das `COMMIT`: der Slot bleibt leer (BS: nur Piloten, DLCTRL mit Null-Zuweisungen), `ERR_STATUS.late_commit`,
`CNT_LATE`, Interrupt. Diese Rückmeldung fehlt in der Referenz (D05 §7.5).

**[Review] Zielsubframe nie aus dem laufenden Zähler ableiten.** Der BS-Scheduler bestimmt sein Ziel aus
`phy->common->tx_symbol/tx_subframe` (`H/mac/mac_bs.c:517-523`), der UE-Scheduler aus `(tx_subframe+1) % 2`
(`H/mac/mac_ue.c:186`). Läse die Andockschicht dafür `TB_TX` „live“, würde ein verspäteter Scheduler nach der
Subframe-Grenze die Parität des **gerade gesendeten** Subframes beschreiben. Deshalb latcht die PL beim `SF_TICK` den
Zählerstand in `SCHED_SNAP` (§8.2); die Andockschicht spiegelt `tx_subframe`/`tx_symbol` ausschließlich daraus (BS) bzw.
aus `UE_DLCTRL.sf` (UE: `tx_subframe = (sf − 1) mod 8`, damit `(tx_subframe+1) % 2` die Parität des DLCTRL-Subframes
ergibt). Ein `COMMIT` auf eine Parität, deren Latch-Punkt verstrichen ist, verwirft die PL und setzt `late_commit`.

**[Stufe 4] Umsetzung in der Andockschicht** (AP-50, `docs/abweichungen/ap50.md` F1, F3, F4): Beim `SF_TICK`
zeigt die BS-Andockschicht der MAC **(K, 0)** mit K = Subframe aus `SCHED_SNAP` + 1, nicht den Schnappschuss 1:1.
`mac_bs_run_scheduler` rechnet aus `tx_subframe` auch die ULCTRL-Rotation (`H/mac/mac_bs.c:517-531`); mit dem
Schnappschuss 1:1 (Symbol 40) bekäme ein eben angelegter Nutzer den ULCTRL-Slot, bevor er sein Associate-Response
dekodieren kann (gemessen mit der unveränderten Referenz: CRC-Fehler). Zielsubframe und Parität sind in beiden Fällen
gleich. **Zeitschutz:** BS – beim `SF_TICK` `SCHED_SNAP` und `TB_TX` lesen; liegt `TB_TX` nicht mehr vor Symbol
`64 − LATCH_LEAD − 1` des Schnappschuss-Subframes, wird der Lauf ausgelassen; vor jedem Slot-Schreiben und vor dem
`COMMIT` erneut `TB_TX`, vor dem `COMMIT` zusätzlich `SCHED_SNAP`. UE – `TB_TX` muss im UL-Subframe `sf − 1` vor
Symbol `64 − LATCH_LEAD − ⌈(PTT.lead + 1)/68⌉ − 1` liegen. Nachgewiesen mit einem um 30 ms verzögerten Lauf (AP-50 Z8).

**[Korrektur]** (AP-52, `docs/abweichungen/ap52.md` §2, §9) Die Fristen 5,8 ms / 7,7 ms gelten für den Ereignisfaden
(SCHED_FIFO). Die sysfs-Schreibvorgänge der AGC und der LO-Nachstimmung laufen nicht mehr in ihm, sondern im
Funkfaden `pl_radio_worker` (SCHED_OTHER) über eine zusammenfassende Warteschlange; am Gerät dauern sie bei TETRA
7 ms bis 1,4 s (docs/11:241). Ohne Gerät nachgewiesen in `tb/ap52` (§9 [Korrektur]); am Gerät offen (§16.1 Nr. 22, 38).

---

## 3. Blockdiagramm

```
                                   PS (ARM, Linux)
   tap0 ── HNAP-MAC (unverändert) ── phy_pl_bs.c / phy_pl_ue.c ── pl_event_loop.c ── pl_radio.c (sysfs/libiio: ad9361-phy)
                                           │ /dev/uioN: mmap 256 KiB + Interrupt                 │ SPI0 (EMIO)
───────────────────────────────────────────┼─────────────────────────────────────────────────────┼──────────────────────
                  M_AXI_GP0 (AXI4-Lite, FCLK0)         IRQ_F2P[0] (DIRECT)                         │
                                           ▼                  ▲                                    │
 ┌──────────────────────────── hnap_top  (clk = FCLK0 100 MHz, Zeitbasis = smp_stb 256 kHz) ─────┐ │
 │ hnap_axil_regs: REG │ SYMTAB │ TXMEM │ USERTAB │ CTX(ro) │ FEC_IN/OUT │ RXRING │ TXRING ── hnap_irq
 │      │                                                                                         │ │
 │ hnap_timebase (TX-/RX-Zähler smp/sym/sf/frame, t_abs) ── hnap_symtab ── hnap_ptt ──► ptt_o     │ │
 │      │                                                                                         │ │
 │ TX:  hnap_tx_ctl ─► hnap_tx_coder (CRC8, Scrambler, K=7, Punktierung; schreibt Bit i nach tab[i])
 │           TXMEM ┘        │ tx_bit_ram            ▲ hnap_ilv_rom (Vorwärtstabelle, 2 Ports)     │ │
 │                          ▼                       │                                             │ │
 │      hnap_mapper (Repack, Konstellations-ROM, Zellenraster) ─► hnap_ofdm_tx (Piloten hnap_mseq,
 │           S0/S1-ROM, hnap_fft64 invers, CP, trunc0, Sättigung) ─► tx_iq s16 ─┬─► hnap_rate_tx ×8 ─► afifo_tx
 │                                                                             │                  │ │
 │      hnap_dbg: TXRING(B0-Einspeisung) · hnap_loop(Verzögerung/CFO/Pegel/Rauschen) ◄─┘          │ │
 │                          ▼ rx_iq-Mux {Antenne, hnap_loop, Einspeise-Ring}                      │ │
 │ RX:  hnap_rx_ringbuf (256 roh) ─► hnap_rx_load (hnap_nco am Lader, Energie E) ─► hnap_fft64 (vorwärts)
 │           │ RXRING(B0-Abgriff)                              │ X[k]                             │ │
 │           ▼                                 ┌───────────────┼───────────────────┐              │ │
 │      hnap_sync (SEEK/S0a/S0b/S1, tau, CFO) ─┘        hnap_chest (G, Rang-5-Glättung, R=1/G)    │ │
 │           │ Epoche → hnap_timebase                          │ R[40]                            │ │
 │           ▼                                                 ▼                                  │ │
 │      hnap_slotctl ◄── DLCTRL-Parser      hnap_eq_track (X·R, Pilot-Fit, e^{-jθ}/g, CFO-Regler) ◄─► hnap_ctx_ram (16)
 │      geteilt: hnap_cordic, hnap_divu                        │ Zellen Q3.13                     │ │
 │                                                             ▼                                  │ │
 │      hnap_cellfifo ─► hnap_demap_soft ─► hnap_softbuf A/B ─► hnap_viterbi27 (liest Softbit tab[i], Depunktierung)
 │                                              ▲ FEC_IN (Coprozessor)        │ Bytes             │ │
 │                                                        hnap_descr_crc (Descrambler, CRC, DLCTRL) ─► hnap_rxq
 │                                                                                                │ │
 │      hnap_rate_rx ÷8 ◄──────────── afifo_rx                                    afifo_tx        │ │
 └──────────────────────────────────────▲──────────────────────────────────────────┼─────────────┘ │
                 l_clk-Domäne (8,192 MHz) │ adc_data_i0/q0, adc_valid_i0             ▼ dac_data_i0/q0 je dac_valid_i0
                                 axi_ad9361 (ADI, LVDS, 2R2T, clk = l_clk, AXI-Lite 0x7902_0000) ◄──────────┘ ◄═ LVDS ═► AD9361
```

### 3.1 Ist-Hierarchie **[Stufe 4]**

Das Blockbild oben ist die Funktionssicht. Die tatsächliche Instanzhierarchie (aus `rtl/*.v` und `board/*.v`
ausgelesen; Instanzname : Modul) ist:

```
hnap_board_top                       board/hnap_board_top.v   Stiftebene (EMIO, SPI0, LEDs, DAC5311 H18/F19/F20, ptt_ext G15; PTT_GPIO_CTL0 = 0, PTT_EXT_G15 = 0) [Korrektur]
└ i_system_wrapper : hnap_system_wrapper   von Vivado aus board/scripts/create_bd.tcl erzeugt (Block-Design hnap_system)
  ├ sys_ps7, sys_rstgen, axi_ic_ctrl (1 → 2), axi_ad9361_0 (clk = l_clk, 0x7902_0000)
  └ hnap_top_0 : hnap_top_bd         board/hnap_top_bd.v      Modulreferenz, nur Schnittstellen-Marken, keine Logik
    └ u_top : hnap_top               Kern + Plattformrand: Reset-Synchronisierer, l_clk-Seite, STAT_LCLK_HZ/STAT_STROBE
      ├ u_afifo_rx : hnap_afifo      24 bit × 16 (verteiltes RAM)
      ├ u_rate_rx  : hnap_rate_rx    ÷8
      ├ u_rate_tx  : hnap_rate_tx    ×8
      ├ u_afifo_tx : hnap_afifo      32 bit × 32 (RAMB18), Ausgabe nach Index (§4.2)
      └ u_core : hnap_core           clk-Domäne bei 256 kS/s (Testbenches ohne Ratenwandler instanziieren hnap_core)
        ├ u_regs : hnap_axil_regs    (u_txmem : hnap_txmem, u_usertab : hnap_usertab, u_irq/u_err : hnap_irq)
        ├ u_dbg  : hnap_dbg          Generic HNAP_DBG: u_ring : hnap_dbg_ring, u_loop : hnap_loop (u_nco : hnap_nco),
        │                            u_fec : hnap_fec_job (hnap_scrambler, hnap_crc_liquid), u_trace : hnap_trace (hnap_rxq_pack)
        ├ u_tb   : hnap_timebase
        ├ u_tx   : hnap_tx_top       u_symtab : hnap_symtab (Sende-Instanz), u_ctl : hnap_tx_ctl,
        │                            u_coder : hnap_tx_coder (hnap_crc_liquid, hnap_scrambler, hnap_conv_enc),
        │                            u_mapper : hnap_mapper (hnap_cellmap), u_ofdm : hnap_ofdm_tx (hnap_cellmap,
        │                            hnap_mseq, hnap_fft64 invers, hnap_preamble_rom), u_ptt : hnap_ptt
        ├ u_strx : hnap_symtab       Empfangs-Instanz (role_ue = ROLE[1], nur Port rx; Fenster schreibt beide)
        ├ u_ilv  : hnap_ilv_rom      Port a Sendekette, Port b Empfangskette/FEC-Job
        ├ u_rx   : hnap_rx_chain     Empfangskette beider Rollen: u_rb : hnap_rx_ringbuf, u_ld : hnap_rx_load (hnap_nco),
        │                            u_fft : hnap_fft64 vorwärts, u_cor : hnap_cordic, u_div : hnap_divu (je eine Instanz,
        │                            Arbiter in hnap_rx_chain), u_sync : hnap_sync, u_chest : hnap_chest, u_eq : hnap_eq_track,
        │                            u_ctx : hnap_ctx_ram, u_sc : hnap_slotctl (UE; u_cm : hnap_cellmap),
        │                            u_sb : hnap_slotctl_bs (BS; u_cm : hnap_cellmap)   [Korrektur D11: u_cm ergänzt],
        │                            u_be : hnap_rx_backend (hnap_cellfifo, hnap_demap_soft, hnap_softbuf, hnap_viterbi27,
        │                            u_dc : hnap_descr_crc mit hnap_scrambler, hnap_crc_liquid, hnap_rxq_pack)
        └ u_rxq  : hnap_rxq          mit paketweisem Schreib-Arbiter in hnap_core (Empfangskette vor TRACE)
```

Abweichungen vom Blockbild und von den ursprünglichen Dateinamen des Plans:

- **`hnap_core` + `hnap_top`** statt einer Datei `hnap_top.v` (AP-40, `docs/abweichungen/ap40.md` §1): `hnap_core` ist
  der Kern ohne Ratenwandler (Läufe mit 128 Takten je Abtastwert, ARCH §4.2), `hnap_top` = `hnap_core` +
  Plattformrand. Die Board-Ebene liegt in `board/` (`hnap_board_top.v`, `hnap_top_bd.v`), nicht in `rtl/`.
- **`hnap_rx_chain` statt `hnap_rx_top`:** die Empfangskette beider Rollen ist `rtl/hnap_rx_chain.v` (AP-28,
  `ap28.md` B1/B2): Aufbau und Signalnamen von `hnap_rx_top` (AP-27) plus `hnap_slotctl_bs`, Rollen-Mux, Suchbegrenzung,
  `CTX_CMD`-Freigabe und BS-Ports. **`rtl/hnap_rx_top.v` wird im Produkt nicht mehr instanziiert**; die Datei bleibt
  als abgenommener AP-27-Stand liegen (benutzt nur von `tb/ap27`, und `tb/ap28` leitet daraus seine UE-Testbench ab),
  das Bauskript und die OOC-Synthese von AP-40 lassen sie aus. Sie wird nicht gelöscht (Entscheidung offen, §16.2).
  **[Korrektur]** Gesetzte Vorgabe der Nutzerentscheidung: behalten (§16.2 Nr. 32, §19.5).
- `hnap_ptt` liegt in `hnap_tx_top` (gespeist nur von `hnap_tx_ctl`), nicht neben der Zeitbasis (AP-22).
- `hnap_symtab` ist **zweimal** instanziiert (Sende-Instanz in `hnap_tx_top`, Empfangs-Instanz in `hnap_core`), die
  Lösung von §17 W2 ohne RTL-Änderung (§6.8 N9).
- `hnap_cordic` und `hnap_divu` gibt es je **einmal** in der Empfangskette (Arbiter für `hnap_sync`, `hnap_chest`,
  `hnap_eq_track`, §6.8 N3); `hnap_fft64` zweimal (TX invers in `hnap_ofdm_tx`, RX vorwärts in `hnap_rx_chain`).
- `hnap_trace` ist instanziiert, bekommt aber keine Abgriffe (`FEATURES.trace = 0`, §6.7, §16.2).
- Alle übrigen 50 der 51 Dateien `rtl/hnap_*.v` sind im Produkt instanziiert. ~~Weitere nicht mehr benutzte Dateien:~~
  **[Korrektur]** (Prüfbefunde A1/D3) Vergleichsquellen, **nicht löschen**:
  `tb/apm1/rom_request/*.hex` und `tb/apm2/rom_request/*.hex` sind Ausgaben der Model-Pakete AP-M1/AP-M2; das RTL liest
  sie nicht mehr (die FMT_M1-ROMs kommen seit Stufe 4 aus `rtl/rom/`, die Demapper-Konstanten stehen als Funktionen in
  `hnap_demap_soft.v`); ~~`tb/ap01` (K12d) und `tb/ap18` (K6) vergleichen gegen sie.~~
  **[Korrektur]** Gegen sie vergleichen `tb/ap01` K12d (seit der Korrektur hart: fehlt `tb/apm1/rom_request/`, scheitert K12d;
  Prüfbefund A2, `tb/ap01/RESULT.md` §7), `tb/ap14` K10 `rom18_gleich_vorschlag_apm1` (`tb/ap14/run_ap14.sh:126-129`)
  und `tb/ap18` K6 (`tb/apm2/rom_request/`, `tb/ap18/gen_consts.py:20`); wer die Verzeichnisse löscht, bricht diese
  drei Prüfungen. `rtl/rom/.Xil/` ist ein
  Vivado-Arbeitsrest ohne Funktion. Gelöscht wurde nichts.
  **[Korrektur]** (Prüfbefunde A4/H4) `rtl/rom/.Xil/` umfasst 12 MB in 36 Dateien (`du -sh`, `find -type f` am 2026-11-25;
  Unterverzeichnisse `Vivado-2737297-SDR`, `Vivado-2737299-SDR`). Er entsteht bei Läufen von `tb/ap32` neu, weil
  `tb/ap32/synth_dbg.tcl:11` die Synthese mit dem Arbeitsverzeichnis `rtl/rom/` startet; auch die Simulationen von
  `tb/ap32` laufen dort (`tb/ap32/run_ap32.sh:157,355`). Kein Bau und keine Prüfung liest ihn (`build_hw.tcl` trägt
  nur `rtl/rom/*.hex` ein); er bleibt liegen, die Abhilfe gehört zur nächsten Bearbeitung von AP-32 (§16.2 Nr. 44).
  Die verwaiste leere Datei `X5_late_b.chk` im Wurzelverzeichnis (0 Byte, Rest der Abnahme von AP-50, Prüfbefund A3)
  liegt seit 2026-11-25 im Papierkorb (`gio trash`).

---

## 4. Takt-, Reset- und CDC-Konzept

### 4.1 Takte

| Takt | Quelle | Frequenz | Trägt |
|---|---|---|---|
| `clk` | PS7 FCLK0 | 100 MHz (`OWHW/boards/libresdr/src/system.bd:615`, D07 §6) | gesamte HNAP-Logik, AXI-Lite, alle Register und Speicher |
| `l_clk` | AD9361 `DATA_CLK` über IBUFGDS + BUFG in der ADI-IP | 8,192 MHz bei 2,048 MS/s, 2R2T-LVDS (D07 §5.4); am Board nicht gemessen (**OFFEN**, D07 O1) | `axi_ad9361/clk` (muss an `l_clk`, nicht an FCLK0 – Fehler des TETRA-BD, D08), Schreibseite `afifo_rx`, Leseseite `afifo_tx` |
| `clk_200` | PS7 FCLK1 | 200 MHz | nur IDELAYCTRL der ADI-IP (D07 §6) |

Kein MMCM/PLL. AD9361 mit 2,048 MS/s und unverändertem `AD9361_256kSPS.ftr` (R = 8, D07 §5.4: „identische analoge und
Chip-digitale Vorfilterung wie das Referenzsystem“).

### 4.2 Strobe-Zeitbasis (FESTLEGUNG)

- RX: jedes `adc_valid_i0` (alle 4 `l_clk`-Perioden, `ADI/library/axi_ad9361/xilinx/axi_ad9361_lvds_if.v:229-250`) schreibt
  `{I[11:0], Q[11:0]}` in `afifo_rx` (Tiefe 16). In `clk` erzeugt jedes gelesene Wort den Strobe `s2m_stb` (2,048 MS/s).
  Es werden nur die 12 Datenbits benutzt und im FIFO-Eingang selbst vorzeichenerweitert – unabhängig vom Kanalregister der
  ADI-IP (D08: fehlende Vorzeichenerweiterung war dort eine Falle).
- `hnap_rate_rx` gibt nach je 8 Eingangswerten einen Abtastwert mit `smp_stb` aus. **`smp_stb` ist die einzige Zeitbasis.**
  FCLK0 liefert 390,625 Takte je Abtastwert, nicht ganzzahlig (D07 §5.4) – deshalb zählt nichts im Kern FCLK-Takte.
- TX: je `smp_stb` verlangt die Zeitbasis genau einen TX-Abtastwert; `hnap_rate_tx` erzeugt 8 Werte nach `afifo_tx`. Die
  `l_clk`-Seite entnimmt genau ein Wort je `dac_valid_i0` und hält es sonst (D07 §4.3, §9.3 Regel 1). Zu- und Abfluss stammen
  vom selben Chip-Takt, der Füllstand bleibt konstant; Anlauf mit definierter Vorfüllung (4 Worte). Unter-/Überlauf setzen
  `ERR_STATUS`-Bits.
- **Kern-Vertrag:** jedes PHY-Modul hat `clk`, `rst`, `smp_stb` und setzt nur voraus, dass zwischen zwei `smp_stb`
  mindestens `CPS_MIN = 128` Takte liegen. Jede Testbench läuft mit (a) 128 Takten fest und (b) 390/391 Takten im Wechsel
  (Jitter) und muss **identische** Ausgaben liefern. Damit bleibt R = 16 oder ein langsamerer FCLK0 (50 MHz = 195 Takte)
  ohne Architekturänderung möglich.
- Latenz-Determinismus: Stift → PHY → Stift ist bis auf die FIFO-Synchronisierphase (< 1 Abtastwert bei 2,048 MS/s) und die
  Phase `adc_valid`↔`dac_valid` konstant. Letztere wird über den DAC-Sync (`0x79024044` Bit 0,
  `ADI/library/axi_ad9361/axi_ad9361_tx.v:165-178`, D07 §4.3) definiert; ob der Board-Treiber ihn auslöst: **OFFEN** (D07 O15).
  Die PL misst die Schleifenlatenz (`LAT_LOOP`) und die Strobe-Perioden (`STAT_STROBE`).

**[Stufe 1] Ist-Stand der Strobe-Kette** (AP-16, AP-30):

- **`tb_stb` ist der Abtasttakt aller Abnehmer von Zählerständen.** `hnap_timebase` gibt `smp_stb` um 4 Takte
  verzögert als `tb_stb` aus; `t_abs`, alle Zählerstände und alle Ereignispulse gelten gemeinsam im Takt `tb_stb` und
  stehen bis zum nächsten. Wer `t_abs` benutzt (`hnap_rx_ringbuf` schreibt an `t_abs[7:0]`, Debug-Ringe,
  `hnap_ofdm_tx`, `hnap_ptt`), hängt an `tb_stb`, nicht an `smp_stb` – sonst ist `t_abs` einen Abtastwert alt. Die
  Abtastwerte selbst (`rx_i/q` aus `hnap_rate_rx`, Einspeise-Ring, `hnap_loop`) müssen dafür von `smp_stb` bis
  `tb_stb` stehen bleiben (`hnap_rate_rx` hält sie bis zum nächsten Wert).
- **Blattmodule ohne Zeitbezug haben keinen `smp_stb`-Port** (`hnap_crc_liquid`, `hnap_scrambler`, `hnap_mseq`,
  `hnap_conv_enc`, `hnap_ilv_rom`, `hnap_symtab`, `hnap_cellmap`, `hnap_fft64`, `hnap_cordic`, `hnap_divu`,
  `hnap_nco`, `hnap_rx_load`, `hnap_viterbi27`, `hnap_demap_soft`, alle Module der AXI-Naht). Sie laufen über
  `valid`/`ready`; der Kern-Vertrag gilt für sie als „Ergebnis unabhängig vom Handshake-Raster“ und ist so geprüft.
- **Ratenwandler:** je 134 Takte vom auslösenden Strobe bis zum Ergebnis (RX und TX, gemessen; Grenze 160).
  `hnap_rate_tx` gibt seine 8 Werte im Bündel aus (22, 38, …, 134 Takte nach `smp_stb`); mit Vorfüllung 4 schwankt
  `afifo_tx` zwischen 2 und 7 Worten (100 MHz) – **empfohlene Vorfüllung 6** (rechnerisch 3…9 von 16). Wer die
  DAC-Entnahme startet (Schwelle auf `rd_level`), ist Sache von `hnap_top` (AP-40).
- **`RATE_SHIFT`** hat den Reset-Wert 0 (Gewinn 131 074, sättigt sofort). Betriebswert `rx = 13`, `tx = 14`
  (Registerwert `0x0E0D`): die Software schreibt ihn, bevor `rx_enable`/`tx_enable` gesetzt werden (§17 W7).
- Gemessen im Verbund ×8 → FIFO → ÷8 bei 100 MHz / 8,192 MHz: `smp_stb`-Abstand 390…391 Takte, `afifo_rx`-Füllstand
  ≤ 1, Schleifenverzug Sendewert → Empfangswert 17 Abtastwerte (Gruppenlaufzeit der Filter 15,125 bei `PHASE = 7`).

**[Stufe 4] Ist-Stand im Zusammenbau** (AP-40/41, `docs/abweichungen/ap40.md` §3, F5–F9):

- **Abtasttakt:** `hnap_rate_rx` → `ant_stb` → `hnap_dbg` → `smp_stb_o` ist die einzige Quelle von
  `hnap_timebase.smp_stb`; `tb_stb`/`t_abs` gehen an alle Abnehmer (Ringpuffer, Debug-Ringe, Sendekette).
- **ADC-Eingang:** `{adc_data_i[11:0], adc_data_q[11:0]}` je `adc_valid` in `afifo_rx` (F7); die Bits `[15:12]` sind
  wirkungslos (geprüft mit Fremdinhalt).
- **TX-Ausgabe nach Index statt nach Füllstand (F5, ersetzt die Vorfüllungsregel oben):** jedes TX-Wort trägt den Index
  (2,048 MS/s, mod 256) des ADC-Worts, das den zugehörigen 256-kS/s-Abtastwert ausgelöst hat, plus die Phase 0…7. Die
  `l_clk`-Seite gibt es an der `dac_valid` aus, nach der ADC-Wort `Index + TX_DELAY` (Parameter, 16) geschrieben ist;
  zu spät kommende Worte werden verworfen, fehlende als 0 gesendet (beides `ERR_STATUS.afifo_tx_unf`). TX-FIFO 32 × 32
  bit (RAMB18). Damit ist die Latenz unabhängig vom Verhältnis `clk : l_clk`: `LAT_LOOP` = 18 Abtastwerte bei 160 und
  390,625 Takten je Abtastwert, RXQ-Inhalte identisch (AP-40 K5). Der „fällig“-Vergleich ist eine Registerstufe tief
  (4-ns-Ziel der `l_clk`-Seite); in der Testbench liegt die Ausgabe 2 `l_clk`-Takte nach `adc_valid` (`STAT_STROBE.phase`).
  Gilt, solange die Zeitbasis von `ant_stb` lebt (nicht in der Einspeisung mit angehaltener Zeit).
- **Strobe-Vertrag im System:** ohne Ratenwandler (`hnap_core`) 128 und 390/391 Takte je Abtastwert, mit
  Ratenwandlern (`hnap_top`) 160 und 390/391 – jeweils identische RXQ-Inhalte (AP-40, AP-50 K14).
- **Abgleichwerte in der Simulation (F9):** Kern ohne Ratenwandler `UL_OFFSET_SMP = RX_OFFSET_SMP = 0`; mit
  Ratenwandlern `= LAT_LOOP = 18`, dann `rach_timing = 2·D`. Am Gerät bestimmt sie AP-61.

### 4.3 Reset

- `FCLK_RESET0_N` → Reset-Synchronisierer → `rst` (synchron in `clk`).
- `l_clk`-Seite: eigener 2-FF-Synchronisierer, zusätzlich gehalten durch `CTRL.rf_enable`; die Software setzt das Bit erst nach
  FIR, Rate und `dig_tune`. Nichts in `clk` wartet auf ein Ereignis aus `l_clk`. `STAT_LCLK_HZ` (Tor 2^20 `clk`-Takte) meldet
  stehenden oder falschen Takt; Soll bei 8,192 MHz: 85 899 Flanken je Tor (RO §7.2). **[Korrektur]** Ausgewertet wird es
  zweimal in der Software: vor `rf on` vom Gesundheitsgatter `hnapctl gesund` (85 899 ± 9, Frist 3000 ms, Raster
  100 ms; AP-51, Aufruf in `hnap_up.sh` H9) und im Betrieb vom Software-Taktwächter in `hnap_pl` alle 100 ms
  (außerhalb 85 899 ± 9: `CTRL.rf_enable` löschen, TX1 auf −89 dB beauftragen, Ende mit Kode 3; AP-52,
  `docs/abweichungen/ap52.md` §3, §5). Ein hartes RTL-Tor wie bei TETRA ist zurückgestellt (§16.2 Nr. 46).
- Teil-Resets in `CTRL` (TX, RX, Zeitbasis, FIFOs). Fällt `l_clk` aus, bleiben die Strobes aus: `ERR_STATUS.lclk_stopped`,
  `STATUS.timebase_lost`; UE fällt in die Suche, BS startet den Rahmenzähler neu.

**[Stufe 4] Ist-Stand** (AP-40 F6, AP-41): `hnap_top.rst_n` = `peripheral_aresetn` von `proc_sys_reset`
(FCLK0-synchron), in `hnap_top` noch einmal synchronisiert. FIFO-Reset: Anforderung `rst | CTRL.rst_fifo |
~CTRL.rf_enable`, auf ≥ 255 `clk` gestreckt, 2-FF nach `l_clk`, Rückmeldung nach `clk`; die `clk`-Seite bleibt im
Reset, bis die `l_clk`-Seite ihn verlassen hat (ohne `l_clk` bleiben beide Seiten im Reset). Die Ratenwandler hängen
an der `clk`-Seite. Befund AP-41 (`report_drc` REQP-1839/1840, ohne funktionale Folge): das Synchronisierregister
`rst_sr` hat einen asynchronen Preset aus `rst_n` und speist Steuereingänge von Block-RAMs; Vorschlag synchron setzen
(§16.2).

### 4.4 CDC (vollständige Liste)

| Übergang | Mittel |
|---|---|
| RX-Abtastwerte `l_clk` → `clk` | `hnap_afifo` (eigener Gray-Zeiger-FIFO, 24 bit × 16) |
| TX-Abtastwerte `clk` → `l_clk` | ~~`hnap_afifo` (24 bit × 16; …)~~ **[Korrektur]** (D2) `hnap_afifo` 32 bit × 32 (RAMB18) mit `{Index, I12, Q12}`, Ausgabe nach Index (§4.2 [Stufe 4]; `rtl/hnap_top.v:6,228`); es wirken nur `[15:4]` der 16 bit, `ADI/library/axi_ad9361/axi_ad9361_tx_channel.v:284` |
| `rf_enable`, FIFO-Fehlerbits, ~~`l_clk`-Frequenzzähler~~ | 2-FF-Synchronisierer bzw. Toggle **[Korrektur]** (D2: fünf 2-FF-Synchronisierer mit `set_false_path`, §4.4 [Stufe 4]; der Frequenzzähler steht in der nächsten Zeile) |
| **[Korrektur]** `STAT_LCLK_HZ` (Flankenzähler) `l_clk` → `clk` | Gray-Zähler (`rtl/hnap_top.v:19`), `set_max_delay -datapath_only 4.000` |
| **[Korrektur]** `STAT_STROBE`-Schnappschuss `l_clk` → `clk` | Datenwort mit Toggle-Übergabe alle 256 `adc_valid`, `set_max_delay -datapath_only 10.000` (§8.2 [Stufe 4]) |
| alles andere | keine CDC (außer den Übergängen in `axi_ad9361`, die die IP selbst beschränkt) |

XDC: `create_clock` auf `rx_clk_in_p` mit **4 ns** (deckt 61,44 MS/s × 4 beim `dig_tune`; ADI constraint das LVDS-Design mit
4 ns, `ADI/projects/fmcomms2/zed/system_constr.xdc:73`, RF §4.4). Ob die ADI-IP damit auf dem −1-Baustein Timing schafft:
**OFFEN**, im ersten Board-Build zu prüfen; Rückfall 8 ns (`ADI/projects/adrv9364z7020/common/adrv9364z7020_constr_lvds.xdc:40`).
Kein pauschales `set_clock_groups`; `set_max_delay -datapath_only` auf die Gray-Zeiger, `set_false_path` nur auf benannte
2-FF-Eingänge (Lehre aus D08: pauschale Ausnahme verdeckt vergessene Synchronisierer). `report_cdc` ist Abnahmekriterium.

**[Stufe 1]** CDC-Pfade von `hnap_afifo` (für das XDC in AP-41): `wr_gray_r → wr_gray_r1_r` und
`rd_gray_r → rd_gray_w1_r` (`set_max_delay -datapath_only`; die Synchronisier-FF tragen `ASYNC_REG`) sowie der
Speicherausgang `mem → rd_data` (verteiltes RAM, Schreibtakt `wr_clk`, gelesen in `rd_clk`; das Wort ist stabil,
bevor `empty` fällt). Beide Seiten werden nur gemeinsam zurückgesetzt (`CTRL.rst_fifo` über je einen Synchronisierer,
überlappend ≥ 3 Takte der langsameren Seite). Geprüft bei den Taktverhältnissen 8,192 : 100 und 245,76 : 100 MHz
(je 4·10^6 Worte ohne Verlust).

**[Stufe 4] Umgesetzt** (AP-41, `board/constraints/libresdr_hnap.xdc`, `docs/abweichungen/ap41.md` §6):
`create_clock -period 4.000` auf `rx_clk_in_p` hält auf dem −1-Baustein (nach dem Routen WNS `rx_clk`
+0,260 ns; **[Korrektur]** im Neubau von AP-42 +0,213 ns, `summary.txt` `wns_rx_clk`); der Rückfall 8 ns ist nicht nötig und
nicht vorbereitet (**[Korrektur]** durch docs/11 B8 verworfen, §16.3 Nr. 35). Kein `set_clock_groups`. Gray-Zeiger beider
FIFOs und der Gray-Zähler von `STAT_LCLK_HZ` → `set_max_delay -datapath_only 4.000`; Speicherausgang des RX-FIFO und
Schnappschuss `STAT_STROBE` → `set_max_delay -datapath_only 10.000`; fünf 2-FF-Synchronisierer mit benannter Quelle
→ `set_false_path`; die Übergänge in `axi_ad9361` tragen die Ausnahmen der IP. **Präzisierung:** Vivado legt das
höchste Gray-Bit mit dem höchsten Binärbit zusammen (`gray[MSB] = bin[MSB]`); die Quelle des Gray-MSB ist
`*_bin_r_reg[AW]`, die `-from`-Listen nennen deshalb Gray- **und** Binärregister. Alle Zellmengen sind auf
`IS_SEQUENTIAL` eingeschränkt. `report_cdc`: 0 Critical, 0 unsafe/unknown, ~~alle 599 Endpunkte mit Ausnahme~~.
**[Korrektur]** (Prüfbefund H1; nachgezählt am Bericht des AP-42-Baus `tb/ap41/build/out/reports/cdc_details.rpt` und
`cdc.rpt`, im Bau davor gleich): **alle 599 Übergänge** (Zeilen von `report_cdc -details`: 143 `rx_clk` → `clk_fpga_0`,
455 `clk_fpga_0` → `rx_clk`, 1 `clk_fpga_0` → `clk_fpga_1`) tragen eine Ausnahme (548 False Path, 51 Max Delay
Datapath Only). Sie decken **636 Endpunkte** (`cdc.rpt`: 173 + 462 + 1, alle Safe, 0 Unsafe, 0 Unknown, 0 ohne
`ASYNC_REG`), weil 5 mehrbittige CDC-6-Zeilen zusammen 42 Endpunkte fassen (`l_gray_r_reg[23:0]`, zweimal `[3:0]`,
zweimal `[4:0]` der FIFO-Gray-Zeiger): 599 − 5 + 42 = 636.

---

## 5. Zeitbasis und Ablaufsteuerung

### 5.1 Raster (belegt)

68 Abtastwerte je Symbol, 64 Symbole = 4352 je Subframe, 8 Subframes = 34 816 je Frame (`H/phy/phy_config.h:36-48`).
DL: Symbole 0–1 DLCTRL (32 + 24 QPSK-Zellen, D09 §10 Nr. 6), 2 leer, `3+15s` reines Pilot-Symbol, `4+15s … 17+15s` Slot s
(6 Pilot- + 8 Nicht-Pilot-Symbole = 512 Plätze für 504 Zellen, D09 §10 Nr. 1); Subframe 0: 59 S0a, 60 S0b, 61 S1,
62 Sync-Info, 63 leer, Slot 3 frei (D09 §10 Nr. 5, `H/phy/phy_bs.c:530-538`). UL: Slots `15s (+4 für s ≥ 2) … +13`
(7 + 7 Symbole = 504 Plätze), ULCTRL auf 30 und 32 (D09 §10 Nr. 2); RA in Subframe 0: 49 PTT, 50 S0a, 51 S0b, 52 S1,
53 Association Request, 54 PTT aus (`H/phy/phy_ue.c:519-533`). UL-Symbol u liegt zeitgleich mit DL-Symbol u+34
(`H/phy/phy_config.h:49`).

### 5.2 `hnap_timebase`

Zählersätze `{frame[15:0], sf[2:0], sym[5:0], smp[6:0]}` für TX und RX, dazu `t_abs[47:0]` (Abtastwerte seit Freigabe).

- **TX-Rolle BS:** frei laufend. **RX-Rolle BS:** `rx = tx − (34·68 + RX_OFFSET_SMP)`; ersetzt `DL_UL_SHIFT_COMP_BS = 9`
  (`H/phy/phy_config.h:64-66`), dessen Herleitung nicht belegt ist (D05 §9 Nr. 2).
- **RX-Rolle UE:** Epochenbefehl `TB_SET_EPOCH(t_abs)` vom PL-Sync (oder testweise aus Software): der Abtastwert nach der
  S1-Akquisition wird `(sf 0, sym 62, smp 0)` (`H/phy/phy_ue.c:153-154`; `find_data_start` liefert exakt den Index des ersten
  CP-Abtastwerts nach S1, D04 §4.8). **TX-Rolle UE [Review, Vorzeichen korrigiert]:** Zählerstände zum selben Zeitpunkt,
  in Abtastwerten modulo Frame: `tx = rx − 34·68 + UL_OFFSET_SMP + TIMING_ADVANCE`. Ein größerer Timing Advance lässt
  den Sendezähler **vor**eilen, das UE sendet also **früher** – wie in der Referenz, wo `tx_shift −= (ΔTA − Δrx_offset)`
  die Symbolgrenze im Puffer nach vorn schiebt (`H/runtime/client.c:208-223`, D03 §11.2). Dieselbe Konvention wie bei der
  BS (`rx = tx − …`: der RX-Zähler hinkt nach). Ersetzt `DL_UL_SHIFT_COMP_UE` und die `tx_shift`-Rechnung
  (`H/runtime/client.c:200-227`). Die drei Entwürfe schreiben einheitlich „− TA“, ohne die Konvention zu nennen; in der
  hier festgelegten Zählerstand-Konvention wäre das „später senden“ und damit falsch.
- **[Review] Übernahme von Epoche und TA in den Sendezähler:** Eine neue RX-Epoche (jeder Re-Sync verschiebt sie um
  einige Abtastwerte) und ein neuer TA-Wert wirken auf den **Sendezähler** nur im nächsten sendefreien Symbol (PTT aus);
  bis dahin läuft der Sendezähler mit dem alten Versatz weiter. Bezugspunkt der Referenz ist UL-Symbol 29 von Subframe 0
  (`tx_symbol >= 29 && tx_subframe == 0`, `H/runtime/client.c:200`); die Epoche trifft bei DL (0, 62) = UL (0, 28) ein,
  und UL-Slot 1 von Subframe 0 wird von der MAC nie vergeben (`H/mac/mac_bs.c:489-491`), das Symbol ist also sendefrei.
  Kein Sendesymbol wird je gekürzt oder gedehnt.
- **[Review] `UL_OFFSET_SMP` darf das UE nie zu früh senden lassen:** die BS verwirft einen Association Request mit
  `rach_timing < 0` (`H/phy/phy_bs.c:407-412`), und der Associate-Response überträgt nur 0…255 Abtastwerte
  (`H/mac/mac_messages.h:63`, `H/mac/mac_messages.c:90`). Die Vorgabe wird so gewählt, dass im Kabelaufbau
  `rach_timing` in 0…32 liegt (§15 R4).
- **[Review] Suche des UE:** zwischen `resync_arm` und der Akquisition verarbeitet der UE-Empfänger keine Symbole
  (Referenz: `H/phy/phy_ue.c:575-583`, DL-Symbole 48…61 von Subframe 0 werden nie demoduliert). Bleibt die Akquisition
  aus, sucht die PL unbegrenzt weiter (`STATUS.synced = 0`, `SYNC_LOSS`), die Symbolverarbeitung und der
  DLCTRL-Interrupt bleiben aus, die Sendezeitbasis läuft mit der letzten Epoche frei weiter (`tx_active` wird in der
  Referenz nur einmal gesetzt, `H/phy/phy_ue.c:157-161`). Gesendet wird in dieser Zeit nichts, weil kein DLCTRL einen
  Slot zuweist (§11 Nr. 18).
- Ereignisse: `tx_sym_start`, `rx_sym_end`, `sf_tick` (bei `tx_sym == SCHED_SYM`), Latch-Punkte, `resync_arm`
  (UE: `rx_sf == 0 && rx_sym == 48`, entspricht `H/phy/phy_ue.c:426-430`), `ra_window` (BS: `rx_sf == 0 && rx_sym ≥ 48`,
  `H/phy/phy_bs.c:567-576`).

#### 5.2.1 Ist-Stand `hnap_timebase` **[Stufe 1]** (AP-16)

```
hnap_timebase #(LOST_CLKS = 4096) (
  clk, rst, smp_stb,
  run,                                   // CTRL.tb_run; rst | CTRL.rst_tb gehört in rst
  role_tx, role_rx,                      // ROLE[0], ROLE[1]: 0 = BS, 1 = UE
  rx_offset_smp[15:0], ul_offset_smp[15:0], timing_advance[12:0], ptt_lead[11:0],
  sched_sym[5:0], latch_lead[3:0], smp_tick_n[12:0],
  epoch_stb, epoch_t[47:0],              // TB_SET_EPOCH (Register) ODER Epoche des PL-Sync; Mux in hnap_top
                                         // [Korrektur D7e: die Verknüpfung steht in hnap_core, rtl/hnap_core.v:298-300]
  tx_idle,                               // von hnap_ptt
  tx_quiet,                              // von hnap_tx_ctl (fest 0 erlaubt)
  -> tb_stb, tb_valid, t_abs[47:0],
     {tx,rx,pt,lt}_frame[15:0], _sf[2:0], _sym[5:0], _smp[6:0],
     tb_tx[31:0], tb_rx[31:0],           // Format TB_TX/TB_RX, direkt an hnap_axil_regs
     tx_sym_start, rx_sym_start, rx_sym_end, pt_sym_start, lt_sym_start,
     sf_tick, resync_arm, ra_window, smp_tick,
     tx_jump, tx_jump_big, rx_jump, rx_jump_big, pt_jump_big, lt_jump_big, tb_restart,
     tb_lost, epoch_valid, epoch_err, tx_pend, cfg_upd[3:0] )
```

- **Aufbau:** ein frei laufender Grundzähler `M` (= `t_abs`) und **vier** Zeitlinien als `M` + Versatz: `tx`, `rx`
  (§5.2), dazu **`pt`** (PTT-Vorschau, `tx + 68 + V`) und **`lt`** (Latch-Vorschau, `tx + LATCH_LEAD·68 + V`) mit
  `V = PTT.lead + 1` am UE, 0 an der BS. Die Beziehungen aus §5.2 gelten per Konstruktion in jedem Abtastwert, auch
  in der Frame-Nummer. Registerwerte (Abtastwerte) werden im Hintergrund in Symbole + Rest umgerechnet (serieller
  Dividierer, Umlauf ≤ 66 Takte).
- **`tb_stb`** = `smp_stb` + 4 Takte (§4.2). `t_abs` = 0 beim ersten Abtastwert nach der Freigabe; vorher
  `tb_valid = 0`.
- **Ereignisse:** `<z>_sym_start` wird vom Wechsel des Symbolindex ausgelöst (je Symbol genau ein Puls, auch über
  kleine Sprünge ≤ 67 Abtastwerte); `rx_sym_end` = `rx_smp == 67`, kann bei einem Sprung der RX-Zeitbasis ausfallen
  oder doppelt kommen; `sf_tick` = `tx_sym_start` bei `tx_sym == SCHED_SYM`; `resync_arm` = `rx_sym_start` bei
  (sf 0, sym 48) am UE; `ra_window` = Pegel `rx_sf == 0 && rx_sym ≥ 48` an der BS; `smp_tick` jeder
  `SMP_TICK_N`-te Abtastwert (0 schaltet ab). `lt_sym_start` mit `lt_sf`/`lt_sym` ist der Latch-Punkt des Kanals,
  der mit Symbol `lt_sym` beginnt (BS: `lt_sym == 0`, Parität `lt_sf[0]`); `pt_sym_start` kündigt Symbol
  `pt_sf`/`pt_sym` für `hnap_ptt` an.
- **Epochenbefehl:** `epoch_t` = `t_abs` des ersten Abtastwerts von (sf 0, sym 62) der RX-Zeitbasis (= S1-
  Akzeptanzindex `s` + 1 des Golden-Models, §6.5); zulässig nur für `−65 536 ≤ t_abs − epoch_t ≤ 65 535` und
  `role_rx = 1`, sonst Puls `epoch_err` ohne Wirkung. Wirkt auf `rx` ab dem nächsten Abtastwert. Die RX-Frame-Nummer
  läuft lokal weiter (die Epoche legt nur die Lage im Frame fest). `epoch_valid` = 1 nach dem ersten übernommenen
  Befehl (entspricht `tx_active` der Referenz); das UE sendet vorher nichts.
- **Übernahme in den Sendezähler** (Umsetzung des **[Review]**-Absatzes oben): der Sollversatz wird laufend gebildet
  (`tx_pend` = Soll ≠ wirksam) und nur an einer Symbolgrenze der Sendezeitbasis bei `tx_idle = 1` übernommen, **je
  Grenze höchstens 67 Abtastwerte** (größere Differenzen über mehrere Grenzen). Nur bei `tx_quiet = 1` („kein
  Sendeauftrag gelatcht oder anstehend“, von `hnap_tx_ctl`) wird eine beliebig große Differenz in einem Schritt
  übernommen (`tx_jump_big`; erste Akquisition, erster TA). Die PL ist nicht an UL-Symbol 29 von Subframe 0 gebunden,
  sie nimmt die erste sendefreie Symbolgrenze. Ohne sendefreies Fenster bleibt der alte Versatz stehen.
- **`tb_lost`** (= `STATUS.timebase_lost`, Pegel): seit `LOST_CLKS` Takten kein `smp_stb`; der nächste `smp_stb`
  startet `M`/`t_abs` bei 0 (`tb_restart`), Epoche und Sendeversatz bleiben erhalten, das UE muss neu
  synchronisieren.
- **Gekreuzte Rollen:** `role_tx = 0, role_rx = 1`: `tx = M`, `rx` aus der Epoche. `role_tx = 1, role_rx = 0`:
  `tx = M − 34·68 + UL_OFFSET_SMP + TA`, `rx = tx − 34·68 − RX_OFFSET_SMP`.
- **Registeränderungen im Betrieb:** `RX_OFFSET_SMP`, `SCHED`, `PTT.lead` wirken ab dem nächsten Abtastwert;
  `PTT.lead` und `LATCH_LEAD` nur bei ruhendem Sender ändern; **`LATCH_LEAD ≥ 2`** (sonst ist der Kanal zum
  `pt`-Zeitpunkt seines ersten Symbols noch nicht gelatcht).

#### 5.2.2 Ist-Stand `hnap_ptt` **[Stufe 1]** (AP-16)

```
hnap_ptt ( clk, rst, tb_stb, role_tx,
           lead[11:0], tail[11:0], pol, force_on, src,     // PTT[11:0], [23:12], [24], [25], [26]
           compat_gap,                                     // COMPAT.ptt_gap
           la_stb, la_on, la_ulctrl,                       // Antwort von hnap_tx_ctl auf pt_sym_start
           -> ptt_o, ptt_state, ptt_auto, tx_idle )
```

- **Vorschau-Protokoll:** zu jedem `pt_sym_start` antwortet `hnap_tx_ctl` **vor dem nächsten `tb_stb`** mit `la_stb`
  und `la_on` (Symbol wird gesendet) und `la_ulctrl` (Symboltyp ULCTRL). Keine Antwort = nicht gesendet.
- `lead`/`tail` in Abtastwerten (256 kS/s). PTT ein von (erster Abtastwert des ersten Sendesymbols − `lead`) bis
  (letzter Abtastwert des letzten Sendesymbols + `tail`), abtastgenau, wechselt nur mit `tb_stb`. Ein einzelnes nicht
  gesendetes Symbol zwischen zwei gesendeten wird überbrückt („Bursts verschmolzen“, §10); `compat_gap = 1` bildet die
  Marken der Referenz nach (mit `lead = 68`, `tail = 0` genau deren Schaltfolge; gegen `ul_mix`/`ul_rach` geprüft).
- `ptt_state = src ? force : (Automatik | force)`, `ptt_o = ptt_state ^ pol`; BS (`role_tx = 0`): Automatik aus.
  `STATUS.ptt` = `ptt_state`. Der Symboltyp `PTT_MARK` der Tabelle wird nicht gebraucht (zählt als nicht gesendet).
- `tx_idle`: PTT aus, kein Sendesymbol unter den zuletzt angekündigten und seit dem letzten aktiven Symbol
  mindestens `tail + 68` Abtastwerte vergangen.
- `PTT` ist nach Reset 0; Empfehlung für den Betriebswert `lead = 68`, `tail = 0` (Feinabgleich am Gerät, §16 Nr. 6).

### 5.3 `hnap_symtab` – ladbare Symboltyp-Tabelle (aus RF)

4 × 64 Einträge (DL, DL-Subframe 0, UL, UL-Subframe 0), je 12 bit: `type[3:0]` (LEER, NUR_PILOT, DATA, DLCTRL, S0A, S0B, S1,
SYNCINFO, ULCTRL, RA_REQ, PTT_MARK), `slot[1:0]`, `pilot`, `pn_reset`, `first_of_slot`, `last_of_slot`. Vorgabe per
`$readmemh` = v1.0.0 (§5.1); `pn_reset` im DL nur bei S0A, im UL bei jedem Pilot-Symbol (`H/phy/phy_bs.c:530-532`,
`H/phy/phy_ue.c:541`, D09 §10 Nr. 3). Die Vorgabe wird gegen `pilot_symbols_tx/rx` in `REF/vectors/*/cfg.txt` und gegen die
`type`/`pn_reset`-Felder der `s5…s7`-Kopfzeilen geprüft (D09 §8.3). v2.0.0-rc1 ändert genau diese drei Punkte (D10 §7).

**[Review] Das `pilot`-Bit ist nicht überall gleich `pilot_symbols_tx/rx`.** Vier Stellen weichen von der Tabelle aus
`gen_pilot_symbols` (`H/phy/phy_common.c:193-232`) ab und müssen in der Vorgabe ausdrücklich gesetzt und beim Vergleich
gegen `cfg.txt` ausgenommen werden: (a) DL-Subframe 0, Symbol 62 (Sync-Info) wird **mit** Piloten gesendet und
empfangen, obwohl `pilot_symbols[62] = NO_PILOT` (`H/phy/phy_bs.c:537-538` → `ofdmframegen_writesymbol`, `:163`;
Empfang `H/phy/phy_ue.c:587-589`); (b) DL-Subframe 0, Symbole 59/60/61 sind S0a/S0b/S1 – Symbol 60 stünde in der
Tabelle als Pilot-Symbol (`H/phy/phy_bs.c:530-536`); (c) UL-Subframe 0, Symbole 50/51/52 sind S0a/S0b/S1, 53 ist der
Association Request mit Piloten (`H/phy/phy_ue.c:522-531,492`); (d) im RA-Fenster der BS (RX-Subframe 0, Symbole ≥ 48)
gilt die UL-Subframe-0-Tabelle nur für den Suchkontext, normale Nutzersymbole werden dort nicht empfangen (§6.5).

**[Stufe 1] Ist-Stand `hnap_symtab` und Tabelleninhalt** (AP-01, AP-13):

```
Eintrag  [11:8] type   0 LEER  1 NUR_PILOT  2 DATA  3 DLCTRL  4 S0A  5 S0B  6 S1  7 SYNCINFO  8 ULCTRL  9 RA_REQ  10 PTT_MARK
         [7:6]  slot   [5] pilot   [4] pn_reset   [3] first_of_slot   [2] last_of_slot   [1:0] reserviert = 0
Adresse  T·64 + sym,  T = {ul, sf == 0}  (0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0);  rtl/rom/symtab_v1.hex, 12 × 256

hnap_symtab #(INIT_FILE = "symtab_v1.hex") (
  clk, rst, role_ue,
  tx_req, tx_sf[2:0], tx_sym[5:0] -> tx_valid, tx_ent[11:0], tx_type/_slot/_pilot/_pn_reset/_first/_last
  rx_req, rx_sf[2:0], rx_sym[5:0] -> rx_valid, rx_ent[11:0], rx_type/_slot/_pilot/_pn_reset/_first/_last
  xb_sel, xb_we, xb_addr[9:0], xb_wdata, xb_wstrb -> xb_ack, xb_rdata )
```

- Nachschlagen: `<p>_valid` mit Eintrag einen Takt nach `<p>_req`; der Eintrag bleibt bis zum nächsten `req` stehen.
- **Tabellenwahl über einen einzigen Eingang `role_ue`:** Port `tx` liest `{role_ue, sf == 0}`, Port `rx` liest
  `{~role_ue, sf == 0}`. Getrennte Rollen (`role_tx ≠ role_rx`, §8.2 `ROLE`) lassen sich mit **einer** Instanz nicht
  abbilden, und am Sender schlagen drei Zeitlinien (`tx`, `pt`, `lt`) nach – siehe §6.8 N9, §17 W2.
- Fensterbus: `xb_sel` = `xb_req` und Fenster dekodiert (`xb_addr[15:10] == 1`; die Dekodierung gehört in
  `hnap_top`), `xb_ack` genau zwei Takte nach dem ersten Takt mit `xb_sel`. Worte 0…255 `{20'd0, Eintrag}`, Worte
  256…1023 lesen 0, Schreiben dorthin wirkungslos (mit `xb_ack`). `WSTRB[0]` → Bits `[7:0]`, `WSTRB[1]` → `[11:8]`.
- **`rst` löscht den Tabelleninhalt nicht** (RAM); die Vorgabe v1.0.0 gilt nur nach der FPGA-Konfiguration. Kein
  Schreibschutz bei laufender Zeitbasis; die Software ändert die Tabelle nur bei `CTRL.tb_run = 0`.
- Umsetzung als verteiltes RAM (207 LUT, 0 BRAM).
- **Inhalt der Vorgabe:** DL: 0/1 `DLCTRL` (first/last), 2 `LEER`, `3+15s` `NUR_PILOT`, `4+15s…17+15s` `DATA`,
  63 `LEER`. DL-SF0: 49…58 ohne Slot (`NUR_PILOT` an Pilot-Symbolen, sonst `LEER`; `slot = 3` bleibt eingetragen),
  59 `S0A` (`pn_reset`), 60 `S0B`, 61 `S1`, 62 `SYNCINFO` (`pilot = 1`, first+last), 63 `LEER`. UL: Slots `DATA` mit
  `pn_reset = pilot`; 30/32 `ULCTRL` mit `slot` = ULCTRL-Nummer (first+last); 14, 29, 31, 33, 48, 63 `LEER`. UL-SF0:
  49 `PTT_MARK` (first), 50 `S0A` (`pn_reset`), 51 `S0B`, 52 `S1`, 53 `RA_REQ` (`pilot = 1`, `pn_reset = 0`,
  first+last), 54 `PTT_MARK` (last), 55…62 `LEER`.
- **`pilot` trägt den Wert aus `gen_pilot_symbols` an allen Stellen außer DL-SF0 59…62 und UL-SF0 50…53** – also auch
  an nicht gesendeten Symbolen (UL-SF0 49, 55, 57, 59, 61). Wer „Piloten erzeugen“ ableitet, wertet `type` mit aus
  (`LEER`/`PTT_MARK` senden nichts); `hnap_cellmap` (§6.3) tut das. `PTT_MARK` steht nur im RA-Block; die PTT-Marken
  eines assoziierten UE hängen von der Zuweisung ab (§5.2.2).
- Schutzsymbole zwischen zwei belegten UL-Slots (14, 48, 63) sind `LEER`; die Referenz sendet dort ein Nullsymbol.
- Abdeckung: DL und DL-SF0 sind vollständig gegen `s6`-Kopfzeilen geprüft, UL 61/64 und UL-SF0 34/64 Plätze; 869 von
  3072 Tabellenbits sind nur gegen die Soll-Tabelle des Prüfskripts abgesichert (`tb/ap01/RESULT.md` §4).

### 5.4 Retrospektive Verarbeitung (aus CB)

`hnap_rx_ringbuf` speichert die letzten 256 Abtastwerte **roh**, adressiert mit `t_abs[7:0]`. Jede Auswertung der Referenz ist
durch (Endindex des Fensters, NCO-Zustand) bestimmt; `hnap_rx_load` liest das Fenster nachträglich, mischt beim Auslesen
(`θ(n) = θ_ref + Δθ·(n − n_ref)`) und lädt die FFT. Die Sample-Indizes von Detektion `t0`, S0a `t0+1`, S0b `t0+33`,
S1-Versuchen `t0+33+68−round(tau')+32n` und Akquisition `s` (Tabelle D04 §4.8) bleiben damit identisch zur Referenz, obwohl
die Rechnung einige Abtastwerte nachläuft – auch bei 390 Takten je Abtastwert ist eine serielle 64er-FFT (≈ 600 Takte) nicht
in einem Abtastwert fertig. Die NCO-Phase ist **Kontextzustand** und wird nur über die für diesen Kontext verarbeiteten
Abtastwerte fortgeschrieben (in der Referenz laufen unbelegte UL-Symbole nicht durch den Synchronizer,
`H/phy/phy_bs.c:596-598`).

**[Review] Fensterlage der BS-Nutzerkontexte.** Nur der Suchkontext (RA) hat ein eigenes, aus S1 gewonnenes
Symboltiming. Nach dem Association Request steht der Symboltimer des Synchronizers auf 68
(`L/src/multichannel/src/ofdmframesync.c:910`), der Rest des BS-Symbols wird nicht mehr eingespeist
(`H/phy/phy_bs.c:589-592`, danach `fs_rach = NULL`, `:445`), und jedes spätere Nutzersymbol liefert genau 68
Abtastwerte (`:608,612`). Das FFT-Fenster eines **gebundenen** Kontexts liegt deshalb fest auf dem BS-Symbolraster:
Abtastwerte 4…67 des BS-RX-Symbols (D02 §6.2). `CTX_CMD` „binden“ übernimmt also `R[40]`, NCO-Phase und -Frequenz,
`φ'`, `p1'`, `g'`, `g1'` aus dem Suchkontext, **nicht** dessen Fensterlage. Die BS führt das Symboltiming danach nicht
nach (`mac_bs_update_timingadvance` wird nie aufgerufen, D05 §8 E16); ein Restfehler erscheint als Phasenrampe im
Pilot-Fit, bei 4 Abtastwerten CP und `backoff = 0` ohne Reserve gegen zu spätes Eintreffen.

Die Äquivalenz dieser Umformung ist hergeleitet, nicht gemessen; sie wird im Golden-Model gegen die Referenz nachgewiesen,
bevor HDL entsteht (Plan AP-M3). Die pufferabhängige Eigenheit „ein NCO-Schritt zu viel“ in `find_data_start` (konstanter
Phasenversatz `−Δθ`, höchstens π/32, vom Pilot-Fit aufgefangen; D04 §4.8) ist über `COMPAT.nco_extra_step` wählbar.

**[Stufe 1] Ist-Stand der retrospektiven Verarbeitung** (AP-M1, AP-M3, AP-19; nachgewiesen in AP-M3: Detektions-,
S1-Akzeptanzindex und `rx_offset` in 990/990 Läufen identisch zur Referenz, alle Kanäle der Sätze bytegleich):

- **Fenster:** (end, 64) = Indizes `end − 63 … end`, Adresse = Index mod 256; gültig, solange
  `(t_wr − 1 − end) mod 2^32 ≤ 192` (`t_wr` = `t_abs + 1` des letzten Schreibens). Die Empfangskette rechnet mit
  **32-bit-Abtastindizes** (untere 32 bit von `t_abs`), Abstände < 2^31 Abtastwerte.
- **`hnap_rx_load` kopiert das Fenster zuerst** (65 Takte) in einen eigenen 64er-Puffer und arbeitet danach vom
  Ringpuffer unabhängig; `res_ok` meldet, ob jeder der 64 Werte beim Lesen geschrieben und nicht überschrieben war.
- **Auftrag mit Bezugspunkt** statt `θ_start`: `θ(t) = job_theta + job_dtheta·(t − job_nref)`; der Lader liefert
  `res_theta_next` = Phase für den ersten Abtastwert nach dem Fenster (Kontextzustand).
- **Blockexponent** (`job_norm`): `e = max(0, 14 − bitlen(ODER über |i|, |q| der 64 Rohwerte))`; gemischt und in die
  FFT geladen wird `x << e`, die Energie `E` bleibt die der Rohwerte (u38). Damit sind alle Sync-Entscheidungen und
  Schätzwerte pegelunabhängig (nachgewiesen von Vollausschlag bis −60 dB).
- **„roh vor `mix_from`“** (`job_from_en`): gemischt wird nur für `t ≥ job_mix_from`, ältere Werte bleiben `x << e`
  – nötig, weil das erste S1-Fenster bei `round(tau') ≥ 5` vor den S0b-Index zurückreicht und die Referenz dort mit
  Frequenz 0 mischt.
- **Rohfenster** (`job_fft = 0`): dieselben 64 Werte ohne FFT (CFO-Schätzung aus den Rohwerten `n−67 … n−4`).
- **Zeit:** 454 Takte je Fenster, mit FFT 937 Takte; größter Rückgriff ist das CFO-Fenster (68 Abtastwerte). Bei 128
  Takten je Abtastwert stauen sich Aufträge auf aufeinanderfolgenden Abtastwerten (im AP-19-Testsatz bis 25
  Abtastwerte Rückstau bei 192 Abtastwerten Reserve, kein Fenster überschrieben).
- **UE-Ablauf (`rx_top.py`):** Akzeptanzindex `s` → (sf 0, sym 62) beginnt bei `s + 1`, Fensterende des ersten
  Symbols `s + 68`; `rx_offset = (s + 1) mod 68`, 68 statt 0. Nach (sf 0, sym 47) Reset des Suchkontexts; die erste
  SEEK-Auswertung liegt beim **nächsten** Abtastwert, danach im 64er-Raster. In allen DL-Sätzen gelingt S1 erst beim
  zweiten Versuch (32 Abtastwerte nach dem ersten).
- **BS-Ablauf:** `rach_timing = offset + 68·(rx_symbol − 53)` mit `offset` = Lage von `s + 1` im BS-Symbol (68 am
  Symbolende); gebundener Kontext: `n_ref` = Symbolbeginn, Fensterende = Symbolbeginn + 67, `θ += 68·Δθ` nur für
  verarbeitete Symbole (nachgewiesen an `loop_mcs0/6` und Läufen mit `rach_timing` 6 und 10).
- **`COMPAT.nco_extra_step`** (Model-Schalter `extra_step`): ein NCO-Schritt zusätzlich nach der Akquisition, außer
  wenn `s` der letzte Abtastwert des 68er-Blocks ist. Die dekodierten Bytes sind mit und ohne Schalter gleich.

---

## 6. Module

Konventionen (FESTLEGUNG): Verilog-2001; `clk`, `rst` (synchron, aktiv 1), `smp_stb`. „V“ = nur `valid` (Senke garantiert
schneller), „VR“ = `valid`/`ready`. Valid wird durchgereicht, keine gezählten Latenzen (Lehre aus `phase.v`, D06). Speicher als
inferierte RAM-Arrays; ROM-Inhalte als `$readmemh` aus `rtl/rom/*.hex`, erzeugt von eigenen Generatorskripten und gegen
`REF/vectors/tables/` geprüft. Deklaration vor Benutzung (iverilog lässt das Gegenteil durch, Vivado nicht; D08 §8.1).
Festkomma `sW.F` = W bit vorzeichenbehaftet mit F Nachkommabits, `uW.F` vorzeichenlos. Rundung, wenn nicht anders genannt:
„halb aufrunden“ (0,5 LSB addieren, abschneiden). **Normativ für jede Wortbreite und Rundung ist das Festkomma-Golden-Model
(`model/hnap_fxp/`); die Zahlen hier sind dessen Startwerte.** Ändert AP-M2/M3 einen Wert, wird diese Tabelle nachgezogen.

**[Stufe 1] Ergänzungen zu den Konventionen:**

- Die Tabellen in §6.1–§6.6 sind nachgezogen; normativ sind `model/hnap_fxp/{tx, fft64, cordic, divu, nco, ringbuf,
  demap, deint, viterbi, crc, rx_backend, sync, chest, eq_track, rx_frontend, rx_top}.py`.
- Blattmodule ohne Zeitbezug haben keinen `smp_stb` (§4.2). „VR“-Rechenwerke nehmen einen Auftrag zur Zeit an
  (`in_ready` nur im Ruhezustand) und halten das Ergebnis, bis `out_ready = 1`.
- Portnamen `byte`/`bit` gibt es nicht (SystemVerilog-Schlüsselwörter, Verilator lehnt sie ab): `byte_data`, `pn_bit`.
- **ROM-Dateien:** jedes Modul mit ROM hat einen Dateinamen-Parameter (`ROM_FILE`, `TAB_FILE`, `TW_FILE`,
  `INIT_FILE`, `S0_FILE`, `S1_FILE`, `SOFTTAB<M>_FILE`) mit dem bloßen Dateinamen als Vorgabe. Simulationen laufen
  mit Arbeitsverzeichnis `rtl/rom/` oder setzen den Parameter auf einen gültigen Pfad; für die Synthese muss das
  Build-Skript `rtl/rom/*.hex` als Quellen eintragen oder die Parameter setzen (AP-41). Format aller ROMs: ein Wort
  je Zeile, hex, `ceil(Breite/4)` Stellen, drei `//`-Kopfzeilen, Tiefe = Wortzahl; mehrere Felder: erstes Feld in den
  oberen Bits; Kurzform in `rtl/rom/roms.meta`. **[Stufe 4]** Alle 25 ROM-Dateien liegen in `rtl/rom/` und
  stammen aus `tools/gen_roms.py` (geprüft von `tb/ap01`), seit Stufe 4 auch die fünf Dateien des Sendeformats
  `FMT_M1` (`const_{qpsk,qam16,qam64,qam256}_s20p8.hex`, `twiddle64_tx_s20p18.hex`; §17 W1, §18.2). ~~Kein RTL-Modul,~~
  ~~kein Bauskript und keine Testbench liest mehr aus `tb/*/rom_request/`.~~ **[Korrektur]** (A1/D3) Kein RTL-Modul
  und kein Bauskript lädt ROM-Inhalte aus `tb/*/rom_request/`; als Vergleichsquelle lesen sie `tb/ap01` K12d,
  `tb/ap14` K10 (`rom18_gleich_vorschlag_apm1`) und `tb/ap18` K6 (§3.1). Das Bauskript trägt `rtl/rom/*.hex` mit
  `FILE_TYPE = "Memory File"` ein – mit dem Vorgabetyp „Unknown“ meldet Vivado `[Synth 8-4445]` und legt das ROM mit
  Null an (gemessen, AP-41).
- Testbenches mit vielen Takten laufen als Verilator-Kompilat; `tb/common/hnap_tb_cmp` erkennt die Dateilänge an
  X-Worten und arbeitet deshalb nur in iverilog (Ersatz: Sollwortzahl als Plusarg, Dateivergleich mit `cmp`).

### 6.1 Festkommaformate der Hauptsignale

| Signal | Format | Bezug zur C-Referenz |
|---|---|---|
| ADC am IP-Port | s12 | `int16/2048.0` (`H/platform/pluto.c:264`) → LSB = 1/2048 |
| `rx_i/q` (256 kS/s) | s16.15 (Vollausschlag ±1,0), sättigend | Vektor-Einspeisung: `I12 << 4` ist exakt; der Dezimator liefert 4 zusätzliche Nachkommabits **[Stufe 1]** Nennwert `RATE_SHIFT.rx = 13` (Gewinn 131 074/8192 = 16,0002) |
| NCO | Phase u32, Frequenzwort s32, 2^32 ≙ 2π; Sinus-ROM 1024 × s16.15; Index `((θ + 2^21) >> 22) & 0x3ff`, cos = Index + 256 **[Stufe 1]** ROM `clamp(round(32768·sin), ±32 767)` (begrenzt nur i = 256, 768); `mix_down`: `yi = sat16((xi·c + xq·s + 2^14) >> 15)`, `yq = sat16((xq·c − xi·s + 2^14) >> 15)`, Phase wird nach dem Mischen fortgeschaltet; Index im RTL `theta[31:22] + theta[21]` | `L/src/nco/src/nco.c:359-363,170-180` (CB §6.2); Index bitgenau, Tabellenwert quantisiert |
| RX-FFT-Ausgang `X[k]` | **[Stufe 1]** s24 je Komponente mit **Blockexponent `e` (0…14) je Fenster**: geladen wird `x << e` (§5.4); wahrer Wert in der Skala s24.15 = `X/2^e`. Ohne `job_norm` (`e = 0`) wie bisher s24.15 unnormiert | vorwärts `exp(−j2πkn/64)` ohne 1/N (D04 §2.2); Betrag ≤ 64·√2·2^15 < 2^22 |
| **[Review]** Sync-Metriken `P`, `Q`, Energie `E` | **[Stufe 1]** **entschieden (AP-M3):** `E` u38 über die Rohwerte; `P` (S0), `Q` (S1) exakt akkumuliert (≤ s55 je Komponente), danach Mantisse s23 (`>> sh`, arithmetisch), Wert = Mantisse·2^(sh − 2e); CFO-Korrelation `t0` exakt, Mantisse s24; Schwellen `THR_DET = round(22,4·2^16) = 1 468 006`, `THR_SYNC = round(19,2·2^16) = 1 258 291` (u21.16); Vergleich `mag_m·2^(16 + sh − 2e − exp − 2) > THR·E` mit `(mag_m, exp)` aus dem CORDIC-Vektormodus, ganzzahlig exakt | **[Stufe 1]** Die Form `\|P\|² > thr²·E²` entfällt. Pegelunabhängig: 7378/7378 Ereignisfolgen von Vollausschlag bis −60 dB gleich der Gleitkomma-Nachbildung. Die Schwellen sind hier **linear** in u21.16; das Register `SYNC_THR` trägt quadrierte u16.6-Werte (§17 W3) |
| FFT-Drehfaktoren | RX: s18.16 (1,0 = 65 536 exakt darstellbar), `rtl/rom/twiddle64.hex` (36 × 32, `{cos, sin}`). **[Stufe 1]** Sende-IFFT: s20.18 (`TWF = 18`, 40 × 32) | **[Stufe 1]** Butterfly `p = (w·b + 2^(TWF−1)) >> TWF`; mit s18.16 in der Sendekette hält das I12-Kriterium nicht (Messreihe `docs/abweichungen/apm1.md` A1) |
| Phasen (CORDIC, Pilot-Fit) | CORDIC-Phase s18, 2^18 ≙ 2π (+π erscheint als −2^17). **[Stufe 1]** Pilot-Fit: `p0` s24 (2^24 ≙ 2π, Umlauf), `p1` in s24-Einheiten je Träger (Filter `(19661·neu + 45875·alt + 2^15) >> 16`); Trägerphase `θ = wrap18(rshr(p0 + p1·fx, 6))`; CFO-Feinphase 2π/2^24 | `cargf` mit Toleranz ≤ 1e-3 rad (D04 §4.13) |
| Entzerrer `R[k] = 1/G` | **[Stufe 1]** Mantisse 2 × s18 je belegtem Träger (n = 0…39 ↔ Bin 44…63, 0…19) + gemeinsamer Exponent `rexp` s7 je Kontext (= `e` des S1-Fensters + `nb`; rechnerisch −1…37, in den Vektoren 7…8); Zelle = `X·R·2^(rexp − e_s − 40)`, `R_float = R·2^(rexp − 25)` | `G = 64·g_data·H`; NULL-Träger `R = 0` (Referenz: inf/NaN, später genullt, `ofdmframesync.c:1282-1283`) |
| Gain `g` | **[Stufe 1]** `g0` u.20 (1,0 = 2^20, begrenzt auf 1…2^24 − 1), Steigung `g1` mit 6 Zusatzbits; Kehrwert `ig` u17.14 = `min(divu(2^20, g, FRAC = 14), 2^17 − 1)` | – |
| **[Stufe 1]** Zwischenwert `Z = X·R` | s24.20 je Komponente: `sat24(rshr(X·R, 20 + e_s − rexp))` (`e_s` = Blockexponent des Symbol-Fensters) | Eingang von Pilot-CORDIC (Vektor) und Träger-Drehung (Rotation, s24 → s25) |
| entzerrte Zelle | 2 × s16.13 (Bereich ±4); **[Stufe 1]** `sat16((x·ig + 2^20) >> 21)` | `rxdata_f`; größter Sollwert 256-QAM ≈ 1,15 je Achse |
| Softbit | u8: 0 = sicher 0, 255 = sicher 1, 127 = Auslöschung | identisch (D09 §8.4) |
| **[Stufe 1]** Demapper intern | Schwellen s16 (`floor(2k·α·8192)`), Stufenwert s22.20 (7 Schutzbits), Abstand u46 exakt (Einheit 2^−40), Faktor `KG = 78 643` (u17), `S = 2·20 + 12 − bps` | ersetzt `γ·16 = 19,2·2^bps` (relativer Fehler 2,5e-6); bei identischem s16.13-Eingang QPSK exakt, QAM `\|Δ\| ≤ 1` gegen die Bibliothek |
| Viterbi | 64 Pfadmetriken u8 modulo 256, Start 63, Zustand 0 = 0; Zweigmetrik 0…15 | D04 §6.5 |
| TX-Zelle `X[k]` | **[Stufe 1]** **s20.8** in I16-Einheiten (`tx.FMT_M1`, normativ): `round(Pegel·α·g_data·8196·256)`, `g_data = 1/√40` (`L/src/multichannel/src/ofdmframegen.c:165`) | **[Stufe 1]** größter Betrag 256-QAM-Achse 381 660 < 2^19; Pilot ± 331 751. Der Startwert s18.6 (`tx.FMT_ARCH`, Achse 95 415, Pilot 82 938) hält `\|ΔI16\| ≤ 1`, aber nicht das I12-Kriterium ≤ 0,1 % (gemessen 0,17…0,26 % je Satz; `FMT_M1`: 0,047 %) |
| IFFT intern | **[Stufe 1]** **s27.8** (`hnap_fft64` mit `DW = 27`, `INVERSE = 1`, `TWF = 18`); kein Überlauf auch bei Belegung aller 64 Träger | `x[n] = Σ X[k]·e^{+j2πkn/64}` ohne 1/N (D09 §9.1) |
| `tx_i/q` (256 kS/s) | s16 = Abschneiden **zur Null**, **sättigend** | `(int16_t)(8196.0·x)` (`H/platform/pluto.c:219-220`); Referenz läuft ab \|x\| ≈ 3,998 über (D07 §9.3 Regel 4), Vektorspitze 3,06 (D09 §10 Nr. 11) |

### 6.2 Plattformrand und Naht

| Modul | Zweck | Ports / Formate | Bemerkung |
|---|---|---|---|
| `hnap_board_top` | Stifte, ~~`ad_iobuf`~~ **[Korrektur]** (D7d) Tristate ohne `ad_iobuf` direkt im Modul (`board/hnap_board_top.v:100-113`), SPI0 direkt, BD-Instanz, `ptt_o` | Stiftliste aus `OWHW/boards/libresdr/src/system.xdc:43-141` (Fakten) | neu geschrieben (AGPL der Quelle, D07 §11); ~~PTT-Stift **OFFEN** (D07 O6), vorläufig `gpio_ctl[0]`~~ **[Korrektur]** (AP-42, docs/11 F6) T10 = `gpio_ctl[0]` ist der Steuereingang CTRL_IN0 des AD9363, keine PTT-Leitung; Vorgabe `PTT_GPIO_CTL0 = 0` (Tristate); PTT optional über `ptt_ext` an G15 mit `PTT_EXT_G15` (Vorgabe 0 = konstant 0); DAC5311 des VCTCXO an H18/F19/F20 |
| Block-Design (Tcl) | PS7 + Reset + AXI-Interconnect 1→2 + `axi_ad9361` + `hnap_top` (Modulreferenz) | `axi_ad9361` @ `0x7902_0000` (DT erwartet das, D07 §9.2), `hnap_top` @ `0x43C0_0000`/256 KiB; `PCW_IRQ_F2P_MODE = DIRECT` (D07 §6) | PS7-Werte aus `OWHW/…/system.bd:407-1331`; ADI-Bibliothek nur als `ip_repo_paths` gelesen (D07 §9.5 Schritt 0) |
| `hnap_afifo` | Async-FIFO, Gray-Zeiger | **[Stufe 1]** `#(W = 24, AW = 4)` (Tiefe 2^AW, AW ≥ 2): `wr_clk, wr_rst, wr_en, wr_data[W-1:0], full, wr_ovf, wr_level[AW:0]; rd_clk, rd_rst, rd_en, rd_data[W-1:0], empty, rd_unf, rd_level[AW:0]` | **[Stufe 1]** eigene Implementierung, verteiltes RAM (56 LUT, 66 FF). **Lesen ist registriert:** `rd_en & ~empty` entnimmt ein Wort, es steht ab dem Folgetakt an `rd_data` und bleibt bis zur nächsten Entnahme (nach Reset 0); RX-Strobe `s2m_stb <= rd_en & ~empty`. `full`/`empty` sind Register der eigenen Seite, sicher und ≤ 3 eigene Takte pessimistisch. `wr_ovf`/`rd_unf`: ein Takt je verworfenem Zugriff → `ERR_STATUS.afifo_rx_ovf`/`afifo_tx_unf`. Reset nur beidseitig (§4.4) |
| `hnap_rate_rx` | ÷8-FIR, 129 Abgriffe symmetrisch, 1 MAC je I/Q | **[Stufe 1]** `#(ROM_FILE = "fir129.hex", PHASE = 7)`: ein `shift[4:0], s2m_stb, s2m_i/q` s12; aus `smp_stb, rx_i/q` s16.15, `sat, busy, err_ovr` | Koeffizienten wie `ADI/library/util_fir_int/coefile_int.coe` (129 Werte, Summe 131 074, symmetrisch, RF §5.2); Ausgang = Vollbreite >> `RATE_SHIFT.rx`, Rundung zur Null; Pegelbezug zum Pluto-`fir_compiler` **OFFEN** (D07 O8). Außerhalb des gegen die C-Referenz geprüften Kerns (D07 §5.4) **[Stufe 1]** Rechenvorschrift (= `tb/ap30/ap30_fir.py`): nach jedem Eingangswert mit `n mod 8 = PHASE` `v = Σ_{j=0..128} c[j]·x[n−j]`, `y = sat16(v / 2^shift)` zur Null; **ungefaltet, 134 Takte** bis `smp_stb`; Nennwert `shift = 13`; `err_ovr` (Auslöser während der Rechnung) → `ERR_STATUS.budget`; je Wandler 2 DSP, 2 RAMB18 |
| `hnap_rate_tx` | ×8-FIR, Polyphase (8 × 17 Produkte je Eingangswert) | **[Stufe 1]** `#(ROM_FILE = "fir129.hex")`: ein `shift[4:0], smp_stb, tx_i/q` s16; aus `d2m_stb, d2m_i/q` s16 (an `afifo_tx` wirken `[15:4]`), `sat, busy, err_ovr` | dieselben Koeffizienten; `RATE_SHIFT.tx`. **[Review]** Mit einem MAC je Komponente sind das 136 Produkte je 256-kHz-Abtastwert (RX gefaltet 65, ungefaltet 129): die Ratenwandler sind vom Kern-Vertrag `CPS_MIN = 128` (§4.2) **ausgenommen** und verlangen ≥ 160 Takte je Abtastwert. Das ist bei 100 MHz (390) und beim Rückfall 50 MHz (195) erfüllt; Testbenches mit 128 Takten laufen ohne Ratenwandler **[Stufe 1]** Ist: `v[8n+p] = Σ_k c[p+8k]·x[n−k]`, `y = sat16(v / 2^shift)` zur Null, Nennwert `shift = 14`; **129 statt 136 Produkte** (Phasen 1…7 haben 16 Koeffizienten), 134 Takte; Ausgabe im Bündel (§4.2); ±Vollausschlag am Eingang sättigt in den Phasen mit Σc = 16 385; `smp_stb` während `busy` wird verworfen (`err_ovr`) |
| `hnap_axil_regs` | AXI4-Lite-Slave, Fenster §8, W1C mit Hardware-Vorrang | `s_axi_*` 18 bit Adresse, 32 bit Daten (ohne `AWPROT`/`ARPROT`), `irq_o`. **[Stufe 1]** Fensterbus `xb_req, xb_we, xb_addr[15:0]` (= Adresse `[17:2]`), `xb_wdata, xb_wstrb → xb_ack, xb_rdata`; RXQ-Leseseite `rxq_level[12:0], rxq_rdata, rxq_pop, rxq_ovf`; TXMEM-Leseport `txm_en, txm_par, txm_slot[1:0], txm_idx[8:0] → txm_valid, txm_byte[7:0]` (Latenz 1); USERTAB `ut_user[3:0] → ut_valid, ut_mcs[2:0]`, `ut_valid_vec[15:0]`, Eingang `ctx_valid[15:0]`; Registerausgänge je Register ein Port (`ctrl[11:0], role[1:0], compat[8:0], rxsel, loop_*, rate_shift[12:0], rx_offset_smp, ul_offset_smp, timing_advance, sched[28:0], ptt_cfg[26:0], sync_thr, ue_id, ue_rach, bs_syncinfo, ring_ctrl, fec_job, trace_sel`), Pulse `tb_set_epoch_stb` + `tb_set_epoch[47:0]`, `ctx_cmd_stb` + `ctx_cmd[5:0]`, `fec_start`; Latch-Schnittstelle (§8.4); Status-/Ereigniseingänge (`st_*`, `tb_tx, tb_rx, t_abs[47:0], ue_syncinfo, ue_dlctrl, ue_dlctrl_stb, ue_dlctrl_raw0/1, ring_wptr, fec_done, fec_crc_ok, sync_cfo, sync_e[37:0], sync_t, lat_loop, stat_lclk_hz, stat_strobe, ev_*, err_in[7:2], cnt_inc[9:0], vit_qlevel[7:0], ue_ra_done, sf_tick`). Vollständig: Kopf von `rtl/hnap_axil_regs.v` | AW/W getrennt gelatcht (Muster `tetra_axi_lite_regs.v`, D08 §3), Code neu **[Stufe 1]** Parameter `VERSION`, `FEATURES`, `XB_TIMEOUT`. REG, TXMEM, USERTAB sind intern; `hnap_rxq` ist **nicht** instanziiert (Empfangs-Backend) **[Korrektur]** (D7f: gemeint ist „nicht in `hnap_axil_regs`“; `hnap_rxq` liegt als `u_rxq` in `hnap_core`, §3.1, §6.6); `hnap_irq` zweimal (IRQ_STATUS 11 Quellen, ERR_STATUS 8). Maschinenlesbare Registertabelle `rtl/hnap_regs.yaml` → `sw/hnap_regs.h` (`sw/tools/gen_regs_h.py`); `tb/ap31/check_yaml_arch.py` gleicht sie bei jedem Lauf mit dem Text von §8.1/§8.2 ab. **[Korrektur]** (D10) Prüfumfang (`tb/ap31/check_yaml_arch.py:105-148`): Fensternamen und -offsets (§8.1); je Registerzeile Offset, Name und Zugriffsart, auf Registerebene in beiden Richtungen; Felder nur in Richtung ARCH → YAML und nur in der Backtick-Form `` `[hi:lo] name` `` bzw. `` `[n] name` ``; im Text genannte Vorgaben nur sieben (`SCHED` dreimal, `SYNC_THR` zweimal, `ID`, `COMPAT`). Rücksetzwerte YAML ↔ RTL prüft AP-31 K1 per Simulation; ARCH-Text ↔ YAML bleibt für Rücksetzwerte und für nicht in Backticks gefasste Felder ungeprüft (§16.2 Nr. 50) |
| `hnap_irq` | Interruptquellen sammeln | **[Stufe 1]** `#(W = 16)`: `irq_src[W-1:0], w1c[W-1:0], enable[W-1:0] → status[W-1:0], irq_o` (Pegel) | – |
| **[Stufe 1]** `hnap_txmem` | TXMEM 2 × 4 × 512 Byte, Port a Fenster, Port b Sendekette | `a_en, a_we[3:0], a_addr[9:0], a_wdata → a_rdata`; `b_en, b_par, b_slot[1:0], b_idx[8:0] → b_valid, b_byte[7:0]` | byteweises Schreiben (`WSTRB`), Lesen Latenz 1; in `hnap_axil_regs` instanziiert |
| **[Stufe 1]** `hnap_usertab` | USERTAB 16 Einträge | `a_we, a_addr[3:0], a_wdata[3:0] → a_rdata[4:0]`; `ctx_valid[15:0]`; `q_user[3:0] → q_valid, q_mcs[2:0]`; `valid_vec[15:0]` | in `hnap_axil_regs` instanziiert; `ctx_valid` kommt von `hnap_ctx_ram` |

**[Stufe 4] Ist-Stand Plattformrand** (AP-40, AP-41; `docs/abweichungen/ap40.md` §2, `ap41.md` §2–§4):

- `hnap_board_top` liegt in `board/` (nicht `rtl/`). PTT über Parameter `PTT_GPIO_CTL0` ~~(Vorgabe 1: Stift T10 =~~
  ~~`gpio_ctl[0]` dauerhaft Ausgang `ptt_o`, EMIO 40 liest zurück; 0 = openwifi-Zustand)~~. **[Korrektur]** (AP-42) Vorgabe 0 =
  openwifi-Zustand: T10 ist Tristate-Stift (EMIO 40) wie EMIO 41–46; 1 legt `ptt_o` dauerhaft als Ausgang an T10
  (EMIO 40 liest zurück). Zweiter Parameter `PTT_EXT_G15` (Vorgabe 0): 1 legt `ptt_o` an `ptt_ext` = G15, sonst ist
  `ptt_ext` konstant 0. `gpio_status[7:0]` an EMIO
  39…32; `up_enable`/`up_txnrx` aus EMIO 47/48 wie openwifi (keine slotgenaue Tastung des AD9361); kein PL-IIC.
- **[Korrektur]** **Stiftebene nach AP-42** (`docs/abweichungen/ap42.md` §1, §4; docs/11 F6, C2, R6, R9): vier neue Ausgänge
  von `hnap_board_top`: `dac_sync`, `dac_sclk`, `dac_din` = `gpio_o[51]`, `[52]`, `[53]` an H18/F19/F20 (LVCMOS33,
  wörtlich wie `TV2/rtl/tetra_board_top.v:168-170`; Linux-GPIO 1011–1013) für den DAC5311 des 40-MHz-VCTCXO, und
  `ptt_ext` an G15 (IO_L19N_T3_VREF_35, EXT_GPIO0 an CN1, LVCMOS33, ohne DRIVE/SLEW). Rückführung
  `gpio_i[63:51] = gpio_o[63:51]` bleibt (wie TETRA). Bonded IOB 59 statt 55 (`io.rpt`: jeder XDC-Port auf seinem
  Stift, `gpio_ctl[0]` auf T10 LVCMOS25 BIDIR). Block-Design, `rtl/` und alle Zeitrandbedingungen unverändert.
  `create_bd.tcl` trägt nur den R9-Kommentar (PS7-Bank 1 bleibt LVCMOS 1.8V wie `system.bd`, wirkt nur mit eigenem
  FSBL; vor einem eigenen FSBL auf LVCMOS 2.5V stellen), `build_hw.tcl` schreibt zusätzlich `report_io` (`io.rpt`).
  `tb/ap41/run_ap41.py` legt beim Bau `tb/ap41/build/out/quellen.sha256` an (81 Quelldateien: `board/*.v`,
  `board/constraints/*.xdc`, `board/scripts/*.tcl`, `rtl/hnap_*.v`, `rtl/rom/*.hex`): **der Bitstrom gilt nur, solange
  `sha256sum -c tb/ap41/build/out/quellen.sha256` (von F aus) besteht**; `tb/ap42` S3 prüft das.
- `hnap_top` ist über die Hülle **`board/hnap_top_bd.v`** als Modulreferenz eingebunden (nur `X_INTERFACE_*`-Marken:
  `ASSOCIATED_BUSIF s_axi`, `ASSOCIATED_RESET rst_n`, `FREQ_HZ 100000000`, AXI4-Lite ohne PROT, Interrupt
  `LEVEL_HIGH`; Datenleitungen `X_INTERFACE_IGNORE`). Die Marken lassen sich an den Pins einer Modulreferenz im
  Tcl nicht nachtragen (`[BD 41-1411]`).
- Block-Design `hnap_system`: `sys_ps7` mit 271 Parametern aus `system.bd` in **einem** `set_property -dict`
  (einzeln gesetzt scheitern 38 MIO-Pegel und 19 Werte werden verworfen); Abweichungen `PCW_IRQ_F2P_MODE = DIRECT`,
  `PCW_USE_M_AXI_GP1 = 0`, `PCW_USE_S_AXI_ACP = 0`, `PCW_USE_S_AXI_HP3 = 0`. `hnap_top.rst_n` an
  `peripheral_aresetn`. Adressen `hnap_top` 0x43C0_0000 / 256 KiB, `axi_ad9361` 0x7902_0000 / 64 KiB.
- `.xsa` ohne eingebetteten Bitstrom (`-include_bit` verlangt im Projektmodus `launch_runs`); Bitstrom als `.bit`
  und `.bit.bin` daneben (FPGA-Manager).

### 6.3 Gemeinsame Rechenwerke

| Modul | Zweck | Ports / Formate | Zeit (SCHÄTZUNG) |
|---|---|---|---|
| `hnap_fft64` | 64-Punkt-FFT/IFFT, Radix-2, in-place, ein Butterfly, unnormiert | Parameter `DW` (RX 24, **[Stufe 1]** TX 27), `INVERSE`, **[Stufe 1]** `TWF` (RX 16, TX 18), `TW_FILE`; `in_valid, in_idx[5:0], in_re/im`; `start`; `out_valid, out_idx[5:0]` (natürliche Bin-Folge), `out_re/im`; `done`; **[Stufe 1]** `busy`, `ovf` (Butterfly-Ergebnis passt nicht in `DW`, gültig ab `done`) | **[Stufe 1]** `start` → `done` **485 Takte** (datenunabhängig), mit dichtestem Laden 549; 2 Instanzen (BS sendet und empfängt gleichzeitig). Radix-2 DIT, `in_idx = n` an Adresse `bitrev6(n)`; Laden und `start` nur bei `busy = 0` (sonst ignoriert), `start` darf mit dem letzten `in_valid` zusammenfallen; **kein Löscheingang – alle 64 Plätze müssen je Transformation geschrieben werden**; Ausgabe 64 Takte in Folge ohne Gegendruck, `done` im Takt von `out_idx = 63`. Bitgenau geprüft für (DW, INVERSE, TWF) = (24, 0, 16), (25, 1, 16), (27, 1, 18); nach Synthese 355/366/416 LUT, 2/3/4 DSP, je 1 RAMB36 |
| `hnap_nco` | Phasenakkumulator + Sinus-ROM, `mix_down` `y = x·conj(e^{jθ})` | **[Stufe 1]** `#(ROM_FILE = "sin1024.hex")`: `in_set, in_theta[31:0]` (Phase laden; ohne `in_valid`: nur Akkumulator), `dtheta[31:0]` s32, `in_valid/in_ready`, `in_up` (0 `mix_down`, 1 `mix_up`), `in_bypass` (y = x, Phase läuft weiter), `in_i/q` s16.15 → `out_valid, out_i/q` s16.15, Diagnose `out_theta, out_idx[9:0], out_sin, out_cos`; `theta[31:0]` = Phase des nächsten Abtastwerts | **[Stufe 1]** Ergebnis 7 Takte nach der Übernahme, dichteste Folge **6 Takte je Abtastwert** (ein 16×16-Multiplizierer, 1 DSP48; Schätzung war 4). Eine Instanz steckt in `hnap_rx_load`, eine weitere im CFO-Dreher von `hnap_loop`. Die Float-Quantisierung von `nco_crcf_constrain` (256-LSB-Raster, UB bei kleinen negativen Werten, D04 §4.12) wird nicht nachgebildet (nur im Model als Vergleichsschalter `cfo_raster`) |
| `hnap_cordic` | Vektor- und Rotationsmodus in **einem** Modul, 18 Iterationen, seriell; **[Stufe 1]** Vorrotation um π, Blocknormierung (Linksschiebung 0…23), intern 30 bit, Winkelakkumulator 24 bit, Gewinnausgleich `(v·79594 + 2^16) >> 17` | **[Stufe 1]** `#(TAGW = 4)`: `in_valid/in_ready, in_mode` (0 Vektor, 1 Rotation), `in_x/in_y[23:0]` s24, `in_angle[17:0]` s18, `in_tag` → `out_valid/out_ready, out_mode, out_tag`; Vektor: `out_phase[17:0]` (+π als −2^17), `out_mag[24:0]` u25, `out_mag_m[27:0]` u28 + `out_exp[4:0]` (Betrag = `mag_m/2^(exp+2)`), `out_zero`; Rotation: `out_xr/out_yr[24:0]` s25 = `(x + jy)·e^{j·angle}`; nicht zum Modus gehörende Ausgänge 0 | **[Stufe 1]** **24 Takte (Vektor) / 26 Takte (Rotation)** Latenz, datenunabhängig; dichteste Folge Latenz + 1 je Auftrag; 863 LUT, 1 DSP. ~~Arbiter für `hnap_sync`, `hnap_chest`, `hnap_eq_track` ist nicht geliefert (§6.8 N3).~~ **[Korrektur]** überholt (D7a): der Arbiter sitzt in `hnap_rx_chain` (§3.1, §6.5 [Stufe 4]). Genauigkeit: Phase ≤ 2,04e-5 rad; Betrag aus Mantisse/Exponent ≤ 1,95e-6 relativ, `out_mag` ≤ 3,2e-5 relativ ab 2^14 (darunter bis 0,53 LSB absolut) |
| `hnap_divu` | serieller Dividierer | **[Stufe 1]** `#(FRAC = 0, TAGW = 4)`: `in_valid/in_ready, in_n[23:0], in_d[23:0], in_tag` → `out_valid/out_ready, out_q[23:0] = floor(n·2^FRAC/d), out_r[23:0], out_ovf, out_dbz, out_tag`; Überlauf (q ≥ 2^24) oder d = 0: q = 0xFFFFFF, r = 0, `ovf = 1` (bei d = 0 zusätzlich `dbz`) | **[Stufe 1]** **25 + `FRAC` Takte** (Kanalschätzung `FRAC = 17`: 42; Entzerrer `FRAC = 14`: 39); bitgenau geprüft für `FRAC` 0, 14, 24; 144 LUT, 0 DSP |
| `hnap_mseq` | m-Sequenz nach liquid: `b = parity(v & g)`, `v = ((v<<1)\|b) & mask` (`L/src/sequence/src/msequence.c:166-177`) | Parameter `M`, `G`, `A`; **[Stufe 1]** `clk, rst, reset, advance → pn_bit`: `pn_bit` ist kombinatorisch das Bit, das der **nächste** `advance` liefert (lesen im Takt von `advance`); `reset`/`rst` setzen auf `A` und haben Vorrang | Pilot: m = 8, g = 0x8E, a = 0x80; Prüfdatei `tables/pilot_pn.txt` (510 bit) |
| `hnap_crc_liquid` | CRC8/CRC16 der Referenz: 32-bit-Register, Start `~0`, reflektiert, Schluss-XOR `~0` (`L/src/fec/src/crc.c:251-293`); Polynome 0x07 / 0x8005 (`L/include/liquid.internal.h:83-84`, D09 §10 Nr. 7) **[Stufe 1]** gespeichert sind 8 + 16 bit und ein bei 3 sättigender Bytezähler (die oberen Registerbits der Referenz hängen nur von der Bytezahl ab), Verhalten für jede Länge identisch zur Referenz | **[Stufe 1]** byte-seriell `clk, rst, init, byte_valid, byte_data[7:0]` → `crc8[7:0]`, `crc16[15:0]`; Ergebnis gültig ab dem Takt nach dem letzten Byte; `init` zusammen mit `byte_valid` = erstes Byte eines neuen Blocks; ohne Byte seit `init`: 0 | Prüfwerte CRC8(„123456789“) = 0x23, CRC16 = 0xB4D3 (D01 §8); CRC16 Big-Endian in den letzten zwei Kanalbytes (`H/mac/mac_channels.c:116-119`) |
| **[Stufe 1]** `hnap_scrambler` | Scrambler und Descrambler: Byte `i` des Blocks XOR `{B4, 6A, 8B, C5}[i mod 4]` (`L/src/random/src/scramble.c:33-53`) | `clk, rst, init, en, in_valid, in_byte[7:0] → out_valid, out_byte[7:0]`; `en = 0` reicht unverändert durch, die Byteposition zählt bei jedem `in_valid` | Latenz 1 Takt; `init` wie beim CRC |
| **[Stufe 1]** `hnap_conv_enc` | Faltungscodierer K = 7 mit Punktierung 3/4, Tail und Auffüllung (Kern von `hnap_tx_coder`, §6.4) | `clk, rst, punct` (mit dem ersten Bit übernommen); `in_valid/in_ready, in_bit, in_last` (MSB des Bytes zuerst) → `out_valid, out_bit, out_idx[12:0], out_last`; `busy, done, out_len[12:0]` | bitseriell, höchstens ein Codebit je Takt (ein Trellis-Schritt = 2 bzw. 2/1/1 Takte); N Codebits in N + 1 Takten (größter Block 4033); `out_idx` = Index `i` für `tab[i]`; Blöcke ohne Datenbit nicht unterstützt |
| `hnap_ilv_rom` | Interleaver-**Vorwärtstabelle** je MCS (§1.3 Nr. 1) | **[Stufe 1]** `#(TAB_FILE = "ilv_tab.hex")`, 2 gleichwertige Leseports x = a, b: `x_en, x_mcs[2:0], x_i[11:0]` → `x_tab[11:0]`, Latenz 1, hält bei `x_en = 0`; kein Reset | 16 104 × 12 bit ≈ 193 kbit (6 RAMB36); Inhalt aus eigenem Generator nach `L/src/fec/src/interleaver.c:123-134,192-284` (D04 §6.6), geprüft gegen `tables/intlv_perm_mcs0..6.txt` **[Stufe 1]** Adresse intern **`BASE[mcs] + i`** mit BASE = 0, 1008, 2008, 4024, 6032, 9056, 12072 (nicht `{mcs, i}` – das bräuchte 7 × 4096 Worte); `mcs = 7` und `i ≥ Länge(mcs)` werden nicht abgefangen. Sender: Codebit `i` → einen Takt später `tx_bit_ram[tab] <= Bit`; Empfänger: Codebit `i` → einen Takt später Leseadresse `softbuf[tab]` |
| `hnap_cellmap` | Zellenraster je Symbol | **[Stufe 1]** rein kombinatorisch, `#(S0_FILE, S1_FILE)`: `ent[11:0]` (Symboltabellen-Eintrag), `bin[5:0]` → `cls[1:0]` (0 NULL, 1 PILOT, 2 DATA, **3 PRÄAMBEL**), `sc_type[1:0]` (Trägerbelegung 0 NULL, 1 PILOT, 2 DATA, unabhängig vom Eintrag), `pilot_idx[2:0]` (Platz in der PN-Folge 46, 51, 56, 61, 2, 7, 12, 17 = Index von `pilot_fit_w.hex`), `ndata[5:0]` (DATA-Plätze des Symbols: 32 mit Pilot, 40 ohne, sonst 0) | Bin-Folge aufsteigend 0…63; belegt, wenn „(Symbol ohne Pilot und Träger ≠ NULL) oder Träger = DATA“ (`H/phy/phy_common.c:151-166`); Allokation: Daten/Piloten auf Bins 0…19 und 44…63, Piloten 2, 7, 12, 17, 46, 51, 56, 61 (D09 §8.2, `H/phy/phy_config.c:101-121`); Prüfdatei `tables/data_bin_order.txt` **[Stufe 1]** Regeln je `type`: Kanal-Symbole (`DATA`, `DLCTRL`, `SYNCINFO`, `ULCTRL`, `RA_REQ`) nach der Bedingung von `phy_mod` mit dem `pilot`-Bit **der Tabelle**; `NUR_PILOT`: nur die 8 Pilot-Träger bei `pilot = 1`; `LEER`, `PTT_MARK`, Typen 11…15: alles NULL, auch bei `pilot = 1`; `S0A`/`S0B`/`S1`: Klasse PRÄAMBEL an den belegten Bins aus `s0_sign.hex`/`s1_sign.hex`. „Belegt“ heißt „Platz im Raster“ – ob ein Platz eine Zelle trägt und ob gesendet wird, entscheiden `hnap_tx_ctl`/`hnap_mapper` bzw. `hnap_slotctl`. Der Abnehmer zählt `bin` selbst 0…63. Trägerbelegung fest, nicht ladbar |

### 6.4 Sendekette

| Modul | Zweck | Ports / Formate | Prüfstufe (D09 §8.3) |
|---|---|---|---|
| `hnap_tx_ctl` | Jobs aus Zeitbasis und gelatchten Deskriptoren: BS: DLCTRL, 4 DL-Slots, Sync-Block in Subframe 0, Piloten immer (auch in leeren Slots, `H/phy/phy_bs.c:539-540`); UE: UL-Slots, ULCTRL, RA-Burst | Coder-Job VR `{kind[2:0], mcs[2:0], parity, slot[1:0]}`; Symbol-Job V | s0/s1 |
| `hnap_tx_coder` | Bytes → Codebits. Quelle `TXMEM` bzw. Register. DLCTRL: 5 Bytes aus 10 Nibbles, Byte = `slot[i] \| slot[i+1] << 4` (D09 §10 Nr. 6, Golden `22 02 8a d6 c9` + CRC8 `57`), CRC8 über 5 Bytes, Scrambler über 6 (`H/phy/phy_bs.c:237-243`); Sync-Info `{rxgain, txgain, CRC8}` gescrambelt (Golden `80 80 6c` → `34 ea e7`, D09 §10 Nr. 5); Association Request `{rachuserid, rach_try_cnt, CRC8}` (Golden `07 00 e6`, D09 §9.3). Scrambler: XOR `B4 6A 8B C5` zyklisch, nur DLCTRL/Sync-Info (`L/src/random/src/scramble.c:33-53`). Faltungscode K = 7: `sr = (sr<<1)\|bit`, Ausgabe `parity(sr & 0x6d)` dann `parity(sr & 0x4f)`, MSB-first, 6 Tailbits, Nullauffüllung auf Bytegrenze (`L/src/fec/src/fec_conv.c:79-132`, `F/fec.h:13-14`); Rate 3/4: Matrix `[1 1 0; 1 0 1]`, Spaltenindex läuft über den Tail (`L/src/fec/src/fec_conv_punctured.c:88-158`) | ein Trellis-Schritt je Takt; schreibt Codebit `i` an `tx_bit_ram[tab[i]]` (Datenslots) bzw. `[i]` (Steuerkanäle, kein Interleaver, D09 §8.3). `tx_bit_ram` 8192 × 1: Slot 0…4031, Steuerbereich ab 4096 **[Stufe 1]** Bausteine: `hnap_crc_liquid`, `hnap_scrambler`, `hnap_conv_enc` (bitseriell; `out_idx` → `hnap_ilv_rom` Port a → einen Takt später Schreiben), Kanalbytes über `txm_*` (Latenz 1). Codebit-Längen 1008/1000/2016/2008/3024/3016/4032, DLCTRL 112, übrige Steuerkanäle 64 | s2, s3 |
| `hnap_mapper` | Bits sequenziell aus `tx_bit_ram`, MSB-first in `bps`-Gruppen, Nullauffüllung der letzten Gruppe (`L/src/utility/src/pack_bytes.c:331-338`, D09 §10 Nr. 10); Konstellations-ROM (QPSK/16/64/256-QAM, **[Stufe 1]** s20.8, `{I[19:0], Q[19:0]}` je Symbolindex); bricht nach `ceil(8·enc_len/bps)` Zellen ab (504/500/504/502/504/503/504, D09 §8.7); Rest bleibt 0 | aus: **[Stufe 1]** `cell_i/q[19:0]`, `bin[5:0]` (Naht §6.8 N1) | s4, s5 |
| `hnap_ofdm_tx` | Piloten `± g_data` (**[Stufe 1]** ± 331 751 in s20.8, Konstante des Moduls) aus `hnap_mseq` in Bin-Folge 46, 51, 56, 61, 2, 7, 12, 17 (`L/src/multichannel/src/ofdmframegen.c:287-297`), PN-Reset laut Symboltabelle; `hnap_fft64` invers (**[Stufe 1]** `DW = 27`, `TWF = 18`; alle 64 Plätze schreiben, auch Nullträger); CP = letzte 4 Abtastwerte; S0a `s0[(i+56)%64]`, S0b `s0[(i+60)%64]`, S1 mit CP (`L/src/multichannel/src/ofdmframegen.c:237-272`) aus `hnap_preamble_rom` (I16); Abschneiden zur Null, Sättigung, Zähler | aus: `tx_i/q[15:0]` je **[Stufe 1]** `tb_stb` (§4.2) | s6 exakt; s7 = Model exakt, gegen C ±1 LSB (D09 §9.4) |

Leere Zellen sendet die PL als Null. Die UE-Eigenheit „alte Zellen bleiben stehen“ (D09 §10 Nr. 13) wird nicht nachgebildet.

**[Stufe 1] Sendeformat `FMT_M1` und seine ROMs.** Normativ ist `tx.FMT_M1` (Zelle s20.8, IFFT s27.8, Drehfaktoren
s20.18; Ausgang unverändert Abschneiden zur Null auf s16, sättigend). Gemessen gegen alle 10 TX-Sätze: s0–s6 exakt,
`|ΔI16| ≤ 1` (0,80 % der Werte), I12 in höchstens 0,047 % je Satz verschieden. In `rtl/rom/` liegen die
Konstellationen aber noch im Startformat (`const_*.hex`, 36 bit = s18.6) und nur die Drehfaktoren s18.16; die
`FMT_M1`-Inhalte liegen als `tb/apm1/rom_request/{const_qpsk, const_qam16, const_qam64, const_qam256}_s20p8.hex`,
`twiddle64_tx_s20p18.hex` (von AP-14 gegen `fft64.twiddle_table(18)` bestätigt) und `pilot_s20p8.txt` vor. AP-20/21
binden sie über die Dateinamen-Parameter ein; die Aufnahme nach `rtl/rom/` (Generator `tools/gen_roms.py`) ist offen
(§17 W1). **[Stufe 4] erledigt:** die fünf ROM-Dateien erzeugt `tools/gen_roms.py` nach `rtl/rom/` (bitgleich, §18.2);
der Pilotwert ist `localparam PILOT` in `hnap_ofdm_tx` (`pilot_s20p8.txt` ist nur noch Model-Ausgabe). `rtl/rom/preamble_i16.hex` (32 × 204, Adresse `t·68 + n`, t = 0 S0a, 1 S0b, 2 S1, `{I16, Q16}`) ist exakt
gleich den Vektoren und wird ohne IFFT ausgegeben. **Altzellen:** `ul_mix` enthält 53 belegte Bins hinter dem Ende
kürzerer Slots (22 Symbole) und 2 `unwritten`-Symbole; die PL sendet dort Null, der Vektorvergleich maskiert sie
(Maske aus den Vektoren abgeleitet, `tb/apm1/RESULT.md` K5) ~~oder läuft mit `COMPAT.ue_no_clear`~~. **[Korrektur]**
(Prüfbefund D5) `COMPAT.ue_no_clear` ist nicht umgesetzt, Bit 2 hat keinen Verbraucher (§8.2 [Korrektur], §16.2 Nr. 43);
es bleibt nur die Maske.

**[Stufe 4] Ist-Stand Sendekette** (AP-20…AP-22; `docs/abweichungen/ap20.md`, `ap21.md`, `ap22.md`):

- **`hnap_tx_top`** = `hnap_tx_ctl` + Sende-Instanz `hnap_symtab` (`role_ue = role_tx`, nur Port `tx`) +
  `hnap_tx_coder` + `hnap_mapper` + `hnap_ofdm_tx` + `hnap_ptt`; außerhalb liegen `hnap_timebase`, `hnap_axil_regs`
  (TXMEM, Latch-Register), `hnap_ilv_rom` (Port a) und `hnap_rate_tx`. Verdrahtung: §6.9.
- **Bitspeicher `tx_bit_ram` 16 384 × 1 mit zwei Datenbänken** (Abweichung von „8192 × 1“ oben, AP-20 §2):
  Datenslot `{1'b0, slot[0], tab[i]}`, Steuerkanäle ab 8448 (DLCTRL 8448, Sync-Info 8704, ULCTRL 9216/9344, RACH
  9472). Damit codiert der Coder Slot s + 1, während der Mapper Slot s liest; Bankregel für `hnap_tx_ctl`: ein
  Datenslot startet erst, wenn der vorige Kanal derselben Bank abgebildet ist. Kosten: weiterhin ein RAMB18.
- **`hnap_tx_ctl`** (AP-22 F1–F7): `CTRL.tx_enable` wirkt an der BS je Subframe, am UE je Kanal am Latch-Punkt (ohne
  Freigabe nichts senden, Latch-Punkte laufen mit `lat_need = 0`); nach einer Sendepause beginnt die Pilot-PN neu
  (`pn_reset` im ersten Auftrag); die BS-Freigabe wird mit dem Auftrag für Symbol 63 verbraucht; ein nicht
  rechtzeitig codierter Kanal wird ohne Zellen gesendet (`err_vec[2]`); erstes Symbol nach dem Start ohne Auftrag;
  UE-Freigabe `ue_go` je `tb_stb`, nur wenn `epoch_valid` schon beim vorigen `tb_stb` galt. `err_vec[7:0]` →
  `ERR_STATUS.budget` (ODER). Zeitverhalten bei `CPS_MIN`: Auftrag ≤ 13 Takte nach `tx_sym_start` angenommen,
  Symbol ≤ 1 019 Takte, Coder ≤ 4 538 Takte (MCS 6); `LATCH_LEAD = 2` reicht, 1 nicht.
- **`hnap_ofdm_tx`** (AP-21 A1–A5): Zeitvertrag „Auftrag gilt für die Symbolperiode, in der er angenommen wird“;
  ein verworfener Auftrag verbraucht die Pilot-PN wie ein gesendeter; Präambeln ohne IFFT aus `hnap_preamble_rom`;
  Pilotwert `localparam PILOT = 331 751` (s20.8, geprüft gegen das Model in `tb/ap01` K12c).
- **Mapper-ROM s20.8 / Drehfaktoren s20.18** aus `rtl/rom/` (§17 W1 erledigt). `COMPAT.ue_no_clear` ist nicht
  umgesetzt (Altzellen werden nicht nachgebildet; Vektorvergleich maskiert, 53 Zellen in 22 Symbolen von `ul_mix`).
- **Zwei ULCTRL im selben Subframe:** ein Register `UE_ULCTRL`; nur der passende wird gesendet. Entschieden in AP-50
  (F12): ausreichend, weil die BS-MAC einem Nutzer je Subframe höchstens einen ULCTRL zuweist (`H/mac/mac_bs.c:530-532`)
  und die UE-MAC dieselben Bytes in jeden Platz schreibt.

### 6.5 Empfangs-Frontend (bitgenau gegen `hnap_fxp`, toleranzgenau gegen die Float-Referenz)

| Modul | Zweck | Ports / Formate |
|---|---|---|
| `hnap_rx_ringbuf` | 256 Rohabtastwerte, wahlfrei lesbar | **[Stufe 1]** `#(TW = 32)`: `smp_stb` (anzuschließen: **`tb_stb`**), `t_abs[TW-1:0]` (untere 32 bit), `in_i/q[15:0]` → Schreiben an Adresse `t_abs[7:0]`; `rd_addr[7:0]` → `rd_i/q` s16.15, Leselatenz 1, read-first; `t_wr[TW-1:0]` = `t_abs + 1` des letzten Schreibens (nach Reset 0). Der Speicher wird vom Reset nicht gelöscht: Fenster erst anfordern, wenn ihre 64 Werte seit dem Reset geschrieben sind |
| `hnap_rx_load` | Fenster laden, mischen, Energie; **[Stufe 1]** kopiert das Fenster zuerst in einen eigenen Puffer, enthält die `hnap_nco`-Instanz und treibt `hnap_fft64` direkt (§5.4) | **[Stufe 1]** `#(TW = 32, DW = 24, ROM_FILE)`: Auftrag (VR, `job_ready` nur im Ruhezustand) `job_end[TW-1:0]` (Fenster `job_end − 63 … job_end`), `job_fft`, `job_norm`, `job_mix_en`, `job_from_en`, `job_mix_from[TW-1:0]`, `job_nref[TW-1:0]`, `job_theta[31:0]`, `job_dtheta[31:0]`; Ringpuffer `rb_addr[7:0], rb_i, rb_q, rb_t_wr`; FFT `fft_busy` → `out_fft_valid` bzw. `out_raw_valid` (`job_fft = 0`), `out_idx[5:0], out_re/im[DW-1:0], fft_start` (mit dem 64. Wert); `busy, done`; Ergebnis mit `done`: `res_energy[37:0]` (Σ i² + q² der Rohwerte), `res_exp[3:0]`, `res_ok`, `res_theta_next[31:0]`. Ohne `job_norm`/`job_from_en` und mit `job_fft = 1` Verhalten genau wie `ringbuf.load`. 454 Takte bis `done`, mit FFT 937; 2 DSP |
| `hnap_sync` | Zustandsautomat SEEKPLCP → S0a → S0b → S1 → RXSYMBOLS nach `L/src/multichannel/src/ofdmframesync.c:580-874`. SEEK alle 64 Abtastwerte seit Reset: `P` über gerade Bins, **[Stufe 1]** Detektion `\|P\| > 22,4·E` über Mantisse/Exponent und CORDIC-Betrag, ganzzahlig exakt (§6.1; die Form `\|P\|² > 501,76·E²` entfällt; `dt = round(tau_hat)` wird nicht gebildet); `tau` aus `arg(P)` (**[Stufe 1]** `tau'` aus `arg(P_a + P_b)`: `round(tau') = sgn·((\|phase\| + 4096) >> 13)`, Sonderregel `phase = −2^17` und Imaginärteil ≥ 0 → +16); S0b: CFO `t0 = Σ_{i<32} \|s0[i]\|²·conj(rc[i])·rc[i+32]` über das Fenster `t0−34…t0+29`, `ν = arg/32` (**[Stufe 1]** `w = s0_weight.hex`; Grobphase per CORDIC, Feinphase über 6 Quadrierstufen der Mantisse und einen zweiten CORDIC-Lauf: `m = ((ph0 << 6) − phk + 2^17) >> 18`, `A = phk + (m << 18)`, `Δθ = A << 3`; NCO-Phase 0 für den Abtastwert nach dem S0b-Index); S1: `\|Q\| > 19,2·E0` und `\|arg Q\| < 0,1π` (**[Stufe 1]** `\|phase\| ≤ 13107`; `E0` = Energie des letzten SEEK-Fensters), höchstens 16 Versuche im 32-Abtastwert-Raster, danach Reset (`:865-873`). **[Review]** Nach diesem Abbruch setzt die Referenz den Timer trotz Reset auf 32 (kein `return` vor `:873`): die erste SEEK-Auswertung folgt 32 statt 64 Abtastwerte nach dem 16. Fehlversuch, erst danach gilt wieder das 64er-Raster (D04 §4.6) – nachbilden, sonst verschieben sich alle folgenden Detektionsindizes. Kein Fehlalarm-Schutz nach S0 – wie Referenz (D04 §7 Nr. 8). `E = 0` (digitale Stille; Referenz: Division durch 0) → definiert „keine Detektion“. UE: CFO-Filter `cfo = prev + 0,8·(ν − prev)` ab dem zweiten Sync (`H/phy/phy_ue.c:157-173`) auf 32-bit-Worten (**[Stufe 1]** `Δθ = alt + (((neu − alt)·13107 + 2^13) >> 14)`) | aus: `acq`, `t_abs` der Akquisition, `cfo[31:0]`, **[Stufe 1]** `rssi_e[37:0]` (= `E` des Detektionsfensters ungeschoben, direkt an `sync_e` von `hnap_axil_regs`), Zustand; Schwellen als Eingänge (**[Stufe 1]** linear u21.16, Vorgabe `THR_DET`/`THR_SYNC`; ~~Bezug zum Register `SYNC_THR` offen, §17 W3~~ **[Korrektur]** überholt (D7c): entschieden in AP-40, §8.2 [Stufe 4] `SYNC_THR`); Rechenwerke über Client-Ports (§6.8 N3, N4); `t_abs`-Indizes 32 bit (§6.8 N5); S0/S1-Vorzeichen-ROM aus `tables/S0_freq.txt`, `S1_freq.txt` |
| `hnap_chest` | nach S1: `G[k] = X[k]·S1[k]`; 40 × CORDIC (Betrag, Phase), Entrollen in Folge k = 44…63, 0…19; Glättung als konstanter Rang-5-Projektor (Analyse 5 × 40, Synthese 40 × 5, s18-Konstanten; äquivalent zu `polyf_fit`/`polyf_val` 4. Ordnung, `ofdmframesync.c:1105-1187`, D04 §4.7); `R = e^{−jφ}/A` über `hnap_divu` + CORDIC **[Stufe 1]** Rechenweg normativ nach `chest.py`: `(phase s18, mag u25)` je Träger aus dem CORDIC-Vektormodus von `G`; Betrag blockweise auf 17 bit gebracht und projiziert; Phase entrollt, Geradenanteil `b = ((yp[39] − yp[0])·105 + 2048) >> 12` vor der Projektion abgezogen und danach wieder addiert; Projektor aus `chest_proj.hex` (**405 Worte**: 0…199 Analyse-Mantissen `A[j][n]`, 200…399 exakte ganzzahlige Synthese-Polynome `S[n][j]`, 400…404 Zeilenexponenten 22, 26, 28, 33, 36) mit `c_j = rshr(Σ A·y, E_j − F_j)`, `F = (1, 7, 9, 15, 18)`, `y'[n] = rshr(Σ_j (S·c_j) << (18 − F_j), 18)` (≤ 1 LSB gegen das Polynom, nur für genau diesen Rechenweg nachgewiesen); Kehrwert `q = divu(2^23, d, FRAC = 17)` mit `d` = normierter Betrag, gemeinsamer Blockexponent `nb`; Drehung `cordic.rotate(rm << 5, 0, −θ)`, `R = sat18(rshr(·, 5))` | Ergebnis nach `hnap_ctx_ram`. Projektor wird offline in Langzahlarithmetik berechnet (Normalgleichung hat cond ≈ 2e6, max\|H\| = 0,47; CB R5) **[Stufe 1]** Ergebnis: 40 × (s18, s18) und `rexp = e + nb` (s7). Gegen die Referenz: `R` relativ ≤ 5,8e-4 (ohne negatives CFO), EVM der entzerrten Zellen ≤ −54 dB |
| `hnap_eq_track` | `ofdmframesync_rxsymbol`/`_nopilot` (`ofdmframesync.c:1190-1366`): `X·R`; Pilot-Symbol: `arg(X·pilot)` und `\|X\|` der 8 Piloten bei x = −18, −13, −8, −3, 2, 7, 12, 17, Entrollen, Geradenfit `p0 = Σ y·(1052 + 4x)/8400`, `p1 = Σ y·(8x + 4)/8400` (D03), `p1 = 0,3·neu + 0,7·alt`, Korrektur `X·e^{−jθ}/g` auf allen Nicht-NULL-Trägern; CFO-Regler `Δθ += 0,1·wrap(p0 − φ')/(Δsym·64)` nur nach dem ersten Pilot-Symbol (Divisor 64 wie Referenz); pilotlose Symbole mit gespeicherten Werten, ohne Extrapolation (D04 §7 Nr. 5) **[Stufe 1]** Festkomma nach `eq_track.py`: `Z = X·R` s24.20; Pilot: CORDIC-Vektor von `±Z` (PN aus `pilot_pn.hex`-Folge, Bit 1 → +1), Entrollen; Fit mit `pilot_fit_w.hex` (`w0 = 1052 + 4x`, `w1 = 8x + 4`, `RECIP = round(2^32/8400) = 511 306`): `p0 = (Σ y·w0·64·RECIP + 2^31) >> 32` (s24), `p1` roh ebenso mit `w1`, `g0 = (Σ m·w0·RECIP + 2^31) >> 32`, `g1` mit `w1·64`; je Träger `θ = wrap18(rshr(p0 + p1·fx, 6))`, `g = g0 + rshr(g1·fx, 6)`, `ig = min(divu(2^20, g, FRAC = 14), 2^17 − 1)`, Drehung im CORDIC-Rotationsmodus, Zelle `sat16((x·ig + 2^20) >> 21)`; Regler `Δθ += (wrap24(p0 − φ')·K + 2^15) >> 16`, `K = floor((262144 + 5d)/(10d))`, `d` = Symbolabstand zum letzten Pilot-Symbol | ein: `X[k]` s24 mit Blockexponent `e_s` (**[Stufe 1]**); aus: Zellen s16.13 + `bin` in aufsteigender Bin-Folge (§6.8 N2), Tag `{frame, sf, sym, ctx}` |
| `hnap_ctx_ram` | 16 Kontexte (0 = Suchkontext: RA der BS bzw. einziger Kontext des UE; 2…15 Nutzer): `R[40]`, `θ`, `Δθ`, `φ'`, `p1'`, `g'`, `g1'`, Symbolzähler, `first_pilots_received`, RSSI, Timing **[Stufe 1]** Zustand je Kontext laut Model (`eq_track.Ctx`): `R[40]` (2 × s18), `rexp` (s7), `θ` (u32, gilt für den Abtastwert `n_ref`), `Δθ` (s32), `n_ref` (32 bit), `p0` (s24), `p1` (s24), `g0` (u.20, ≤ 24 bit), `g1`, `nsym`, `last_pilot`, `first_pilots`, PN-Index (0…254); Reset-Werte `p0 = p1 = g1 = 0`, `g0 = 2^20`. `ctx_valid[15:0]` geht an `hnap_usertab` | 16 × 64 × 36 bit. Befehle `CTX_CMD`: „Kontext 0 → userid binden“ (ersetzt die Objektübergabe in `mac_bs_add_new_ue`, `H/mac/mac_bs.h:102`), „löschen“. Soft-Reset am Beginn jedes UL-Slots/ULCTRL-Symbols: nur Pilot-PN und `first_pilots_received` (`ofdmframesync.c:393-397`, `H/phy/phy_bs.c:601-604`) |
| `hnap_slotctl` | welches Symbol für wen, welche MCS, wann Job. BS: aus den beim TX gelatchten UL-Zuweisungen der Parität (ersetzt `ulslot_assignments`/`ul_symbol_alloc`, `H/phy/phy_bs.h:35-45`), UL-MCS aus `USERTAB` zum Slotende (wie `H/phy/phy_bs.c:323`); UE: aus DLCTRL-Parser, Broadcast immer MCS 0 (`H/phy/phy_ue.c:264`), Unicast `mcs_dl` | Subframe-Nummer und Parität werden beim Slotende eingefroren (Race der Referenz, D03). **[Review]** BS: im RA-Fenster (RX-Subframe 0, Symbole 48…63) findet kein normaler Empfang statt, auch nicht für einen zugewiesenen Nutzer (`H/phy/phy_bs.c:576-594`); die MAC vergibt UL-Slot 3 von Subframe 0 deshalb nie (`H/mac/mac_bs.c:602-603`). Soft-Reset-Bedingung der Referenz: erstes Symbol des Subframes oder Vorgängersymbol unbelegt (`H/phy/phy_bs.c:601-604`); das trifft genau den Beginn jedes UL-Slots und jedes ULCTRL-Symbols, weil die Symbole 14, 29, 31, 33, 48, 63 nie belegt werden (`:284-287,301-302`) |

RACH-Zeitmessung: `rach_timing = offset + 68·(rx_symbol − 53)` (`H/phy/phy_bs.c:581`), in der PL direkt aus `t_abs`.

**[Stufe 4] Ist-Stand Empfangskette** (AP-24…AP-28; `docs/abweichungen/ap24.md`…`ap28.md`):

- **`hnap_rx_chain`** ist die Empfangskette beider Rollen (§3.1): `hnap_slotctl` (UE) und `hnap_slotctl_bs` (BS),
  Auswahl mit `role_rx`; die jeweils andere Ablaufsteuerung ruht, Muxe vor Lader, Sync, Kanalschätzung, Kontext-RAM,
  Entzerrer und Backend. Je eine Instanz Lader/RX-FFT, `hnap_cordic`, `hnap_divu` mit Arbiter (N3/N4; `hnap_chest`
  hält `div_in_n = 2^23`, der Arbiter reicht `in_n` je Auftraggeber durch).
- **`hnap_sync`** (AP-24): Ablaufsteuerung über `start`/`lim`/`stop`; BS-RA-Fenster `start_n = b + 63`,
  `lim_n = b + 1087`; lineare Schwellen `thr_det`/`thr_sync` u21.16 (aus `SYNC_THR`, §8.2 [Stufe 4]); jede
  Akquisition vor `s + 68` gemeldet.
- **`hnap_chest`** (AP-25): gemessen ≈ 3 150 Takte (im Verbund bis 3 220), Ausgang R als V-Strom (40 Takte),
  eigener 64-Bin-Eingangspuffer.
- **`hnap_eq_track`/`hnap_ctx_ram`** (AP-26): Pilot-Symbol 2 262…2 266, Datensymbol 1 955 Takte (`FRAC = 17`, im
  Verbund bis 2 266); der Kontext führt **kein** RSSI und kein Timing (Worte 50…63 frei), dazu `dcnt` und
  `nsym mod 2^16`; `CTX_CMD`-Befehl 3 „Suchkontext verwerfen“; ein Befehl dauert 128 Takte.
- **UE-Ablauf** (AP-27 A4–A7): Auftrag an das Backend beim ersten Symbol des Kanals; Datenslot wartet auf das
  DLCTRL desselben Subframes; `UE_ID.mcs_dl` wird beim Auftrag abgetastet. **SYNC_LOSS:** nach dem Re-Sync-Start
  bei `n + 1` (n = Fensterende sf 0, sym 47) muss die Akquisition bis `s ≤ n + 1088` kommen; sonst `ev_sync_loss`
  (`synced = 0`) spätestens bei `n + 1156`, die Suche läuft unbegrenzt weiter; SYNC_GAIN bei jeder Akquisition mit
  `synced = 0`. Der „68er-Block“ von `COMPAT.nco_extra_step` ist `t_abs mod 68`.
- **BS-Ablauf** (`hnap_slotctl_bs`, AP-28 B3–B5): BS-Symbol-FIFO aus der RX-Zeitbasis (16 Einträge, gemessen nie über
  1); RA-Fenster ab (sf 0, sym 48), in sf 0 ab sym 48 **nie** Nutzerempfang; `rach_timing = d − 339`; Soft-Reset =
  `first`, PN-Reset = `pn_reset` des UL-Eintrags; Nutzerentscheidung am ersten Symbol des Kanals (Nibble aus
  `lat_assign` der Parität `rx_sf[0]`, `ctx_valid`); Datenslot-Auftrag mit `USERTAB.ul_mcs` zum Slotende,
  `job_drop = !ut_valid`. **`CTX_CMD` „binden“ wirkt nur nach Freigabe** (RA-Symbol mit `rach_timing ≥ 0`, gelöscht
  von der nächsten Akquisition und vom ersten ausgeführten Binden): „zu frühes UE wird nicht gebunden“ ist eine
  Eigenschaft der PL. `rach_timing < 0` wird verarbeitet und als Paket Typ 6 **gemeldet** (Referenz verwirft ohne
  Meldung); k·68 ohne `COMPAT.rach_drop_k68` empfangen und bindbar; ein RA-Symbol, das nach (sf 0, sym 63) endet
  (`rach_timing ≥ 681`), wird verworfen.

### 6.6 Empfangs-Backend (bitgenau)

| Modul | Zweck | Speicher / Zeit (SCHÄTZUNG) |
|---|---|---|
| `hnap_cellfifo` | 512 entzerrte Zellen + Slotende-Marke; UE: Demapper wartet, bis das DLCTRL dekodiert und die MCS bekannt ist | 1 RAMB18 |
| `hnap_demap_soft` | QPSK: `soft = clip(trunc(127 − 185,6·Komponente))`, erstes Softbit aus Q (`L/src/modem/src/modem_qpsk.c:77-108`); QAM: harte Entscheidung + 4 Nachbarn aus ROM, `dmin`-Start 8,0, `gamma = 1,2·M`, `soft = clip(trunc((dmin0 − dmin1)·gamma·16 + 127))` (`L/src/modem/src/modem_common.c:440-515`). Nachbar-ROM aus `REF/liquid_dump/softtab_{16,64,256}.txt` inklusive der Eigenheit „Symbol 0 nie Nachbar“ bei 256-QAM (D04 §7 Nr. 4). **Alle** Zellen werden demoduliert; `COMPAT.last_cell_erasure` schreibt an den letzten `bps` Positionen 127 wie die Vektoren (D09 §7.3) **[Stufe 1]** **Ist (bitgenau zu `demap.py`, Ganzzahlrechnung):** QPSK `u = 162 560 − 29·n`, `soft = 0` für `u ≤ 0`, sonst `min(255, floor(u/1280))`, `soft[0]` aus Q, `soft[1]` aus I; QAM: harte Entscheidung über Schwellen `floor(2k·α·8192)` und Gray-Index, Stufenwerte s22.20, Abstände exakt (u46), harter Punkt ohne Minimum zugewiesen, 4 Nachbarn mit striktem `<`, `soft = clip(trunc0(((dmin0 − dmin1)·78 643 + (127 << S)) / 2^S))`. Konstanten (141) stehen im RTL, nicht in `rtl/rom/`. **Ports:** `job_start` (nur bei `busy = 0`), `job_mod[1:0]` (0 QPSK … 3 256-QAM), `job_nsoft[12:0]` (1…4096), `job_lce`; `busy`, `done`; `cell_valid/cell_ready, cell_i/q[15:0]` s16.13; `soft_we, soft_addr[11:0], soft_data[7:0]`; `hard_valid, hard_sym[7:0]` (für TRACE). Je Auftrag genau `ceil(nsoft/bps)` Zellen und genau `nsoft` Softbits. **`job_lce` bildet der Aufrufer:** `COMPAT[0]` UND Kanal ∉ {Sync-Info, RACH}; es ersetzt die Softbits der letzten Zelle durch 127 – das sind die Positionen `W … nsoft−1`, `W = bps·ceil((nsoft − bps)/bps)` (bei MCS 5 nur 4 Positionen 3012–3015, DLCTRL 126–127, ULCTRL 62–63); die letzte Zelle wird trotzdem abgenommen | **[Stufe 1]** gemessen 4 / 16 / 18 / 20 Takte je Zelle (QPSK / 16- / 64- / 256-QAM); schreibt Softbit `p` sequenziell nach `hnap_softbuf[p]`; 1707 LUT, 3 DSP, 2 RAMB18 |
| `hnap_softbuf` | 2 × 4096 × 8 (Ping-Pong) + 128 × 8 Steuerbereich | Job an Viterbi `{kind, userid, sf, slot, parity, mcs, n_steps, punct, descramble, crc_type}` **[Stufe 1]** Größen: Datenslot `8·enc` (1008…4032), DLCTRL 128, übrige Steuerkanäle 64. `hnap_viterbi27` nimmt nur `{n_steps, punct}`; die übrigen Job-Felder hält der Integrator (`hnap_rx_backend`) bis `busy = 0` und reicht sie an `hnap_descr_crc` weiter. Der Puffer muss bis zum Ende der ACS-Phase stabil bleiben (MCS 5 ≈ 9 050 Takte nach Job-Übernahme) |
| `hnap_viterbi27` | Block-Viterbi K = 7 exakt nach `vit_model` (`fpga/scratch/04_verify/v3_liquid.c`; `F/viterbi27_sse2.c:142-160`, `F/viterbi27_neon.c:168-199`): Zweigmetrik `(((B0^s0)+(B1^s1)+1)>>1)>>4`, `15 − metric`, Entscheidung `(int8)(m0 − m1) > 0`, Chainback ab Zustand 0 über den ganzen Block (D04 §6.5). Liest Codebit `i` als `softbuf[tab[i]]` (Deinterleaving ohne Zusatzspeicher), Depunktierung fügt 127 ein (`L/src/fec/src/fec_conv_punctured.c:232-267`) | **[Stufe 1]** `#(P = 8, DEPTH = 2304)`: Job (VR) `job_valid/job_ready, job_nsteps[11:0]` (= 8n + 6: 30, 54, 502, 750, 1006, 1502, 1510, 2262, 2014), `job_punct`; Softbit-Leseport `sb_re, sb_idx[11:0]` → `sb_valid, sb_data[7:0]` (`sb_idx` = Codebit-Index `i` aufsteigend ab 0; Antworten in gleicher Reihenfolge, Latenz beliebig ≥ 1, nie mehr als 8 offen); Ausgang (VR) `out_valid, out_data[7:0], out_last, out_ready` (Bytes **aufsteigend**); `busy`. **Die Abbildung `i → tab[i]` (`hnap_ilv_rom`) und der Softbuf-Zugriff liegen außerhalb des Moduls** (Steuerkanäle lesen `softbuf[i]`). Entscheidungs-RAM 2048 × 64 + 256 × 64 (5 RAMB36), Bytepuffer 512 × 8 (1 RAMB18, dreht die Chainback-Reihenfolge um); gemessen MCS 5: **11 593 Takte** (`P = 8`), DLCTRL 277, Steuerkanal 3 Byte 154; 1308 LUT. `job_nsteps` wird nicht geprüft |
| `hnap_descr_crc` | Descrambler (nur DLCTRL/Sync-Info), CRC-Prüfung → `crc_ok`, Bytes unverändert weiter; UE: DLCTRL-Parser (Nibble = eigene `userid` oder 1 = Broadcast, `H/phy/phy_ue.c:212-239`; bei CRC-Fehler alle Zuweisungen 0, `:203-210`) | schreibt Pakete in `hnap_rxq` **[Stufe 1]** erhält die Bytes aufsteigend vom Viterbi; Bausteine `hnap_scrambler`, `hnap_crc_liquid`, `hnap_rxq_pack`; im DLCTRL hat Broadcast (Nibble 1) Vorrang vor der eigenen Nutzernummer |
| `hnap_rxq` | Paket-FIFO 4096 × 32, Format §8.3 | **[Stufe 1]** `#(AW = 12, RESERVE = 4)`: `wr_valid/wr_ready, wr_data[31:0], wr_last`; `level[AW:0]`, `rd_data[31:0]`, `rd_pop`, `ovf`, `n_drop[31:0]`; ein Paket wird erst mit seinem letzten Wort sichtbar; nutzbar 4092 Worte; 4 RAMB36 |
| **[Stufe 1]** `hnap_rxq_pack` | einzige Stelle der PL mit dem Paketformat §8.3: Kopffelder (VR `hdr_valid/hdr_ready`) `h_type[3:0], h_userid[3:0], h_mcs[2:0], h_crc_ok, h_len[11:0], h_frame[15:0], h_sf[2:0], h_slot[1:0], h_kind[2:0], h_parity, h_flags[6:0], h_cfo[31:0], h_timing[15:0], h_rssi_e_hi[15:0]` + Bytes `b_valid/b_ready/b_data[7:0]` → `wr_valid/wr_ready/wr_data[31:0]/wr_last` | 110 LUT; alle Erzeuger (`hnap_descr_crc`, TRACE, ~~Sync-Ereignis~~) benutzen es. **[Korrektur]** (D4) Instanziiert ist es nur zweimal (in `hnap_descr_crc` und `hnap_trace`); ein Sync-Ereignis-Paket (type 7) erzeugt die PL nicht – die Ereignisports von `hnap_sync` sind in `hnap_rx_chain` offen (`rtl/hnap_rx_chain.v:339-340`), §16.2 Nr. 42 |

**[Stufe 4] Ist-Stand Backend** (AP-23, `docs/abweichungen/ap23.md` §1–§5, §8): `hnap_rx_backend` enthält
`hnap_cellfifo` (512 × 34 bit, Tag 0…3, CFO-Marke W2, Endemarke `{timing, rssi_e_hi}` W3; im BS-Ablauf 6 Plätze
Reserve), `hnap_demap_soft`, `hnap_softbuf` (Belegung `alloc/free`; den Auftrag hält das Backend),
`hnap_viterbi27` und `hnap_descr_crc` (Paketstrom über `hnap_rxq_pack`; DLCTRL/Sync-Info entscrambelt; `flags[6]` =
Zellen-Unterlauf; `mcs` = 0 bei Steuerkanälen). `hnap_rxq` mit Schreib-Arbiter liegt in `hnap_core`. Zweiter
Auftraggeber des Dekoders (FEC-Job) über die `x_*`-Ports samt Mux für ROM-Port b; Vergabe nur, wenn kein eigener
Bereich bereitsteht. Die Demapper-Konstanten (Schwellen, Stufenwerte) stehen als Funktionen in `hnap_demap_soft.v`
(gegen die Model-Ausgabe `tb/apm2/rom_request/` geprüft, `tb/ap18` K6), nicht als ROM.

### 6.7 Debug- und Prüfinfrastruktur (Generic `HNAP_DBG`, im Produktiv-Bitstrom abschaltbar)

| Mittel | Funktion |
|---|---|
| `role_tx ≠ role_rx` | Selbsttest in einem Gerät: BS-Sender gegen UE-Empfänger bzw. UE-Sender gegen BS-Empfänger |
| `hnap_loop` | TX 256 kS/s → Verzögerung 0…4095 Abtastwerte → Pegel → CFO-Dreher → optional LFSR-Rauschen → RX-Eingang |
| RXRING / TXRING | je 8192 × 32 bit `{I[31:16], Q[15:0]}`, Adresse = `t_abs mod 8192`; TXRING ist B0-Einspeisung (TX) oder RX-Einspeise-Quelle |
| Einspeisung mit angehaltener Zeit | RX-Eingang aus dem Einspeise-Ring, `smp_stb` wird vom Füllstand erzeugt: Referenzvektoren laufen ohne Echtzeit bitgenau auf dem Gerät durch die PL – gleiches Prüfskript wie in der Simulation |
| TRACE | wählbarer Abgriff in die `RXQ` (Zellen, Softbits, Sync-Metriken, Pilot-Fit) |
| FEC-Job | Softbits aus `FEC_IN` → Viterbi → `FEC_OUT`; erlaubt am Zynq den Vergleich PL gegen libfec-NEON (heute nur am Quelltext begründet, D04 §8) |
| Messwerte | `STAT_LCLK_HZ`, `STAT_STROBE`, `LAT_LOOP`, Zähler `CNT_*` |

**[Stufe 4] Ist-Stand Debug** (AP-32, AP-40, AP-41; `docs/abweichungen/ap32.md`, `ap40.md` F4):

- `hnap_dbg #(HNAP_DBG, STALL_CPS = 128, POST = 4096)` fasst `hnap_dbg_ring`, `hnap_loop`, `hnap_fec_job` und
  `hnap_trace` in einem `generate`-Zweig zusammen. `HNAP_DBG = 0` baut ohne diese Module (Gesamtentwurf in AP-41
  nachgewiesen, §7); `FEATURES` = `0x1F` bzw. `0x03`, die Fenster FEC/RXRING/TXRING sind dann Lücken.
- RXRING schreibt je `tb_stb` an `t_abs[12:0]`; Einspeise-Ring = TXRING mit Nullen nach dem Verbrauch;
  `RING_WPTR = {tw[15:0], 3'b0, tw[12:0]}`. Trigger `RING_CTRL[3:1]`: 1 SYNC_GAIN, 2 SYNC_LOSS, 3 CRC-Fehler einer
  beliebigen Kanalart, 4 RACH, 5 DLCTRL, 6 SMP_TICK, 7 sofort; nach dem Ereignis noch `POST` Abtastwerte.
- **Einspeisung mit angehaltener Zeit:** Strobe nur bei Füllstand > 0 und ≥ `STALL_CPS` Takten Abstand. Mit der
  abgenommenen `hnap_timebase` gilt sie nur für Stillstände < `LOST_CLKS` (4096 Takte); der Vorschlag
  `tb/ap32/patch/hnap_timebase_lost_hold.diff` (`lost_hold = stall_active`) ist **nicht** eingespielt (§16.2).
- **TRACE:** `hnap_trace` ist instanziiert, `hnap_rx_chain` führt aber keine Abgriffe heraus (`FEATURES.trace = 0`,
  `TRACE_SEL` ohne Wirkung; §16.2).
- **`LAT_LOOP`** (F4): im gekreuzten Betrieb BS-TX/UE-RX (`ROLE = 2`) bei jedem Epochenbefehl des PL-Sync
  `LAT_LOOP = epoch_t − t_abs(Beginn von TX-Symbol 62 in Subframe 0)`, 32 bit; in den anderen Rollen bleibt der Wert
  stehen. Gemessen 18 Abtastwerte mit Ratenwandlern.

### 6.8 Nähte zwischen den Folgepaketen **[Stufe 1]** (FESTLEGUNG der Konsolidierung)

Stufe 1 hat Blattmodule geliefert. Die folgenden Nähte liegen zwischen Paketen, die parallel entstehen, und standen
bisher in keiner Portliste. Wer davon abweichen muss, nennt es in `docs/abweichungen/<paket>.md` **und** im Abschnitt
OFFEN seines Protokolls, damit das zusammenbauende Paket es sieht.

| Nr. | Naht (Pakete) | Festlegung |
|---|---|---|
| N1 | `hnap_mapper` → `hnap_ofdm_tx` (AP-20 → AP-21, Zusammenbau AP-22) | V-Strom je Symbol: `cell_valid, cell_bin[5:0], cell_i[19:0], cell_q[19:0]` (s20.8), Bins aufsteigend, nur DATA-Plätze, die eine Zelle tragen (= Inhalt von `s5_map_freq` des Symbols). `hnap_ofdm_tx` schreibt alle übrigen der 64 IFFT-Plätze selbst (Null, Piloten; Präambeln aus `preamble_i16.hex`). Der Symbol-Auftrag (Tabelleneintrag, gesendet ja/nein, Kanal, Parität) kommt von `hnap_tx_ctl` (AP-22); AP-20 und AP-21 legen ihre Auftragsports in ihrer Abweichungsdatei offen |
| N2 | `hnap_eq_track` → `hnap_cellfifo` (AP-26 → AP-23, Zusammenbau AP-27) | `hnap_eq_track` gibt je Symbol die Zellen in **aufsteigender Bin-Folge** aus: `cell_valid, cell_bin[5:0], cell_i/q[15:0]` s16.13 (Ebene-B-Datei `f2_cells_q.txt`: 64 Bins je Symbol, NULL-Träger 0). Intern rechnet der Kontext in der Folge n = 0…39 ↔ Bin 44…63, 0…19 (`R`, Projektor). Die Auswahl der Kanalzellen (`hnap_cellmap.cls = DATA`, Zellenzahl je Kanal, Kanalende) macht `hnap_rx_top`/`hnap_slotctl` (AP-27); `hnap_cellfifo` (AP-23) bekommt nur Kanalzellen in Demapper-Reihenfolge (= `m1_cells_q.txt` von `rx_backend.py`) |
| N3 | `hnap_cordic`, `hnap_divu` (AP-24, 25, 26 → AP-27) | Je **eine** Instanz für die Empfangskette (§7). `hnap_sync`, `hnap_chest`, `hnap_eq_track` instanziieren die Rechenwerke nicht selbst, sondern führen Client-Ports mit den Signalen der Modulports nach außen (Auftrag VR mit `tag`, Ergebnis VR); die Paket-Testbenches schließen `hnap_cordic`/`hnap_divu` direkt an, der Arbiter sitzt in `hnap_rx_top` (AP-27) **[Korrektur]** (D7b: im Produkt in `hnap_rx_chain`, §3.1). Ein Dividierer mit `FRAC = 17` bedient beide Verbraucher bitgleich, weil `divu(2^20, g, 14) = divu(2^17, g, 17)` (gleicher Quotient, Rest, Überlauf); `FRAC = 17` ist in AP-15 nicht eigens gegen `divu.py` gefahren worden – AP-25 prüft es mit |
| N4 | Lader + RX-FFT (AP-24, 26 → AP-27) | Eine Instanz `hnap_rx_load` + `hnap_fft64` (DW 24). `hnap_sync` (SEEK, S0a, S0b, S1; CFO-Rohfenster mit `job_fft = 0`) und die Symbolverarbeitung stellen Aufträge über Client-Ports (Auftrag wie die `job_*`-Ports, Ergebnis `res_*` + FFT-Ausgabestrom); je Fenster 937 Takte. Aufträge auf aufeinanderfolgenden Abtastwerten stauen sich bei 128 Takten je Abtastwert – zulässig, solange `res_ok = 1` |
| N5 | Abtastindex (AP-24/27 → AP-16) | Empfangskette 32 bit (untere 32 bit von `t_abs[47:0]`); der Epochenbefehl an `hnap_timebase` ist 48 bit breit: `hnap_rx_top`/`hnap_top` ergänzt die oberen 16 bit aus dem laufenden `t_abs` (vorzeichenrichtig, Abstand < 2^31). Epoche = S1-Akzeptanzindex + 1 |
| N6 | RSSI (AP-24 → AP-31) | `hnap_sync` liefert `E` ungeschoben, 38 bit; `hnap_axil_regs.sync_e[37:0]` bildet `SYNC_RSSI_E = E[37:6]`, `hnap_rxq_pack.h_rssi_e_hi = E[37:22]` |
| N7 | Softbuf, ROM, Viterbi (AP-23, AP-20, AP-32) | `hnap_ilv_rom` Port a gehört dem Sender (`hnap_tx_coder`), Port b dem Empfänger. Softbit-Pfad: `sb_re/sb_idx` → ROM Port b (Latenz 1) → Softbuf (Latenz 1) → `sb_valid`; Steuerkanäle `sb_idx` direkt. `hnap_demap_soft.soft_addr` ist 12 bit: Bankwahl (Ping-Pong) und Steuerbereich setzt `hnap_softbuf`. Der FEC-Job (AP-32) benutzt **dieselbe** Viterbi-Instanz und ROM-Port b über einen Mux; `hnap_rx_backend` (AP-23) führt dafür Job-, Softbit- und Byte-Ports des Dekoders für einen zweiten Auftraggeber nach außen |
| N8 | Abtasttakt (alle) | `tb_stb` statt `smp_stb` für alles, was Zählerstände oder `t_abs` benutzt (§4.2); `hnap_ofdm_tx` gibt je `tb_stb` einen Abtastwert an `hnap_rate_tx.smp_stb` |
| N9 | Symboltabelle (AP-22, AP-27, AP-40) | Eine `hnap_symtab`-Instanz kann getrennte Rollen nicht abbilden (§5.3). Ohne RTL-Änderung: Sende-Instanz mit `role_ue = role_tx` (nur Port `tx`; die drei Nachschlagevorgänge für `tx`, `pt`, `lt` laufen nacheinander) und Empfangs-Instanz mit `role_ue = role_rx` (nur Port `rx`); Schreibzugriffe des Fensters gehen an beide, gelesen wird eine. Kosten ≈ 207 LUT je Instanz |
| N10 | Vergleichsmodi Model ↔ PL | Die Model-Funktionen haben als Vorgabe `compat = True`, `extra_step = True` (so stimmen sie mit den Vektoren überein); die PL hat nach Reset `COMPAT = 0`. Erwartungsdateien der Ebene B werden mit denselben Schalterstellungen erzeugt, mit denen das RTL läuft (`rx_backend.py --no-compat`, Parameter von `rx_top.run_ue/run_bs`). `cfo_raster` gibt es nur im Model |
| N11 | Latch-/Vorschau-Signale (AP-22 ↔ AP-16, AP-31) | `hnap_tx_ctl` erzeugt aus `lt_sym_start` + Symboltabelle die Latch-Punkte `lat_*` für `hnap_axil_regs` (§8.4), antwortet auf `pt_sym_start` mit `la_*` (§5.2.2), liefert `tx_quiet` und sendet am UE erst, wenn `epoch_valid = 1` und `tx_pend = 0` erstmals galten |

**[Stufe 4] Stand der Nähte:** N1–N11 sind im Zusammenbau umgesetzt und im Verbund simuliert (AP-22 für N1, N8,
N11; AP-27/AP-28 für N2–N5, N9 (Empfangs-Instanz), N10; ~~AP-40 für N6, N7 (FEC-Job über das echte Backend),~~ AP-40 für N9
(beide Instanzen, Fensterschreiben), N5 (48-bit-Epoche aus `hnap_rx_chain`)). **[Korrektur]** (Prüfbefund D8) N6 und N7 belegt `tb/ap40` nicht (dort keine FEC- und keine
RSSI-Prüfung): N6 belegen AP-31 K9 (`SYNC_RSSI_E = E[37:6]`, RXQ-Kopf `W3[15:0] = E[37:22]`) und AP-23/AP-27
(Paketkopf), N7 im Verbund AP-50 K13 (FEC-Job über `hnap_top`, `tb/ap50/RESULT.md:32`) und AP-32 (informativ). Ergänzungen: `cell_end` zwischen
Mapper und `hnap_ofdm_tx` (N1, AP-21), `x_rom_*`-Mux und `x_active` (N7, AP-23), `in_n` je Auftraggeber (N3, AP-25).

### 6.9 Schnittstellen der Zusammenbau-Module **[Stufe 4]**

Aus den Modulköpfen ausgelesen (`rtl/hnap_top.v`, `rtl/hnap_core.v`); die Portlisten der übrigen Zusammenbau-Module
stehen dort, wo sie festgelegt wurden.

```
hnap_top #(HNAP_DBG = 1, VERSION = 32'h0001_0040, LOST_CLKS = 4096, STALL_CPS = 128, P = 8, TX_DELAY = 16,
           RX_PHASE = 7, FIR_FILE = "fir129.hex", <19 ROM-Dateinamen wie hnap_core, Vorgabe bloßer Dateiname>)
  clk                          FCLK0 100 MHz
  rst_n                        peripheral_aresetn (wird synchronisiert)
  s_axi_aw/w/b/ar/r*           AXI4-Lite, Adresse [17:0], Daten 32 bit, ohne AWPROT/ARPROT
  irq_o                        Pegel, an IRQ_F2P[0] (DIRECT)
  l_clk                        axi_ad9361 l_clk
  adc_valid, adc_data_i/q[15:0]   genutzt [11:0]
  dac_valid  -> dac_data_i/q[15:0] = {I12, 4'b0}
  ptt_o

hnap_core #(HNAP_DBG, VERSION, LOST_CLKS, STALL_CPS, P, SYMTAB_FILE, QPSK_FILE, QAM16_FILE, QAM64_FILE,
            QAM256_FILE, S0_FILE, S1_FILE, TXTW_FILE, PRE_FILE, SIN_FILE, RXTW_FILE, W_FILE, PROJ_FILE,
            PN_FILE, FITW_FILE, SOFTTAB16_FILE, SOFTTAB64_FILE, SOFTTAB256_FILE, ILV_FILE)
  clk, rst, s_axi_*, irq_o
  ant_stb, ant_i/q[15:0]       256-kS/s-Abtastwert (aus hnap_rate_rx bzw. Testbench)
  tx_stb, tx_i/q[15:0]         an hnap_rate_tx
  ptt_o, rf_enable, rst_fifo, rate_shift_rx/tx[4:0]          an den Plattformrand
  pf_lclk_alive, pf_stat_lclk_hz[31:0], pf_stat_strobe[17:0],
  pf_err_rx_ovf, pf_err_tx_unf, pf_err_tx_sat, pf_err_lclk_stop, pf_err_budget   vom Plattformrand
```

| Modul | Portliste festgelegt in | Verdrahtung im Zusammenbau |
|---|---|---|
| `hnap_board_top` | `docs/abweichungen/ap41.md` §4 (Stiftnamen wie `system.xdc`); **[Korrektur]** dazu `ap42.md` §1 (`dac_sync`, `dac_sclk`, `dac_din`, `ptt_ext`, Parameter `PTT_EXT_G15`) | BD-Hülle, EMIO, SPI0, PTT, DAC5311 |
| `hnap_tx_top` | `docs/abweichungen/ap22.md` §1 | Tabelle dort; Teil-Reset `rst \| CTRL.rst_tx`, `tx_flush = tx_jump_big \| tb_restart` |
| `hnap_rx_chain` | `docs/abweichungen/ap27.md` A2 (wie `hnap_rx_top`) + `ap28.md` B2 (BS-Ports) | `docs/abweichungen/ap40.md` §3 |
| `hnap_dbg` | `docs/abweichungen/ap32.md` §1 | `smp_stb_o` → Zeitbasis, `x_*` ↔ `hnap_rx_chain` |
| `hnap_rx_backend` | `docs/abweichungen/ap23.md` §2 (Kanal), §5 (`x_*`) | in `hnap_rx_chain` |
| `hnap_sync`, `hnap_chest`, `hnap_eq_track`, `hnap_ctx_ram` | `ap24.md` S2, `ap25.md` §2, `ap26.md` A1/A3 | in `hnap_rx_chain` |
| `hnap_tx_coder`, `hnap_mapper`, `hnap_ofdm_tx` | `ap20.md` §1, `ap21.md` A1 | in `hnap_tx_top` |

**[Korrektur]** (Prüfbefund D9) Ergänzungen zur Tabelle:

- **`hnap_slotctl`** (UE, Instanz `u_sc`) und **`hnap_slotctl_bs`** (BS, Instanz `u_sb`) stehen in keiner Portliste
  der Abweichungsdateien; maßgeblich ist der Modulkopf (`rtl/hnap_slotctl.v:42-163`, 105 `input`/`output`-Zeilen;
  `rtl/hnap_slotctl_bs.v:57-200`, 122 Zeilen), Verdrahtung in `hnap_rx_chain` (`rtl/hnap_rx_chain.v:463`, `:512`).
  `hnap_slotctl_bs` hat die Parameter `JTAGW = 16`, `QAW = 4`, `S0_FILE`, `S1_FILE` und die Portgruppen: Takt/Reset;
  Konfiguration `rx_en`, `compat_extra` (`COMPAT[5]`), `compat_k68` (`COMPAT[3]`); Zeitbasis `tb_stb`, `t_abs[31:0]`,
  `rx_sym_start`, `rx_frame/sf/sym/smp`, `rb_t_wr`; `lat_assign0/1[39:0]`; USERTAB `ut_user` → `ut_valid`, `ut_mcs`;
  `ctx_valid[15:0]`; `hnap_sync` (`sy_*`: Start/Grenze/Stopp, Akquisition, CFO, Energie); `hnap_chest` (`ch_*`);
  `hnap_ctx_ram` (`init_*`, `nco_rd_*`, `nco_wr_*`); Lader-Client (`ld_*`); `hnap_eq_track` (`eq_*`); Symboltabelle
  (`st_*`); Backend-Auftrag und Zellen-FIFO (`bj_*`, `cf_*`); CTX_CMD-Freigabe (`c0_bind_ok`, `c0_bound`); Ereignisse und
  Register (`ev_acq`, `ev_rach`, `ev_rach_drop`, `sync_cfo`, `sync_t`, `sync_e`, `rach_timing`, `err_win`, `err_fifo`);
  Diagnose (`cur_*`, `rach_end_n`, `rach_pending`, `fifo_level`, `state`). `hnap_slotctl` ist ebenso gegliedert
  (Konfiguration, Ringpuffer/Zeitbasis, `hnap_sync`, `hnap_chest`, Kontext 0, Lader, `hnap_eq_track`, Symboltabelle,
  Backend, Zustand/Register/Ereignisse). Beide instanziieren je ein `hnap_cellmap` (`u_cm`, §3.1).
- **Unbeschaltete Diagnoseausgänge im Zusammenbau:** `hnap_tx_top.tx_sat`, `tx_n[6:0]` und `err_vec[7:0]`
  (`rtl/hnap_core.v:377,379`; nicht in der Tabelle von `ap22.md` §1; `err_vec` geht als ODER in `err_budget` ein,
  §6.4) sowie `hnap_dbg.fec_busy` und `stall_active` (`rtl/hnap_core.v:269-270`; `fec_busy` nicht in `ap32.md` §1;
  `stall_active` wird erst mit dem `lost_hold`-Patch gebraucht, §16.2 Nr. 28).

**Verdrahtung `hnap_core`** (`docs/abweichungen/ap40.md` §3): Epoche = `TB_SET_EPOCH` ODER Epoche der Empfangskette
(Register gewinnt im selben Takt); Teil-Resets `hnap_timebase`: `rst | CTRL.rst_tb`, `hnap_tx_top`: `rst |
CTRL.rst_tx`, `hnap_rx_chain`/`hnap_rxq`/Arbiter: `rst | CTRL.rst_rx`; `ROLE[0]` → `role_tx`, `ROLE[1]` → `role_rx`
und Empfangs-Symboltabelle; `lat_assign0/1` zusätzlich an `hnap_rx_chain`; DLCTRL der Empfangskette an
`hnap_axil_regs` **und** `hnap_tx_top`; `ut_user`/`ut_valid`/`ut_mcs` zwischen `hnap_rx_chain` und USERTAB.
**Festlegungen F1–F3** (AP-40): vor der Assoziation (`UE_ID.associated = 0`) wertet die Empfangskette das DLCTRL mit
Nutzernummer 1 (`USER_BROADCAST`) statt `UE_ID.userid` aus; im gekreuzten Betrieb UE-TX/BS-RX (`ROLE = 1`) gilt
`hnap_tx_top.epoch_valid = 1`, und die Software setzt `RX_OFFSET_SMP = −2312`, damit `rach_timing` die
Schleifenlaufzeit ist.

---

## 7. Ressourcen und Zeitbudget (**[Stufe 4]** gemessen nach dem Routen; Entwurfsschätzung und Stufe-1-Einzelwerte zum Vergleich)

Bauteil XC7Z020: 53 200 LUT, 106 400 FF, 220 DSP48E1, 140 RAMB36 (RO §6: `tetra-v2/build/reports/impl_utilization.rpt:35,40,106,121`).

**[Stufe 4] Gemessen nach dem Routen** ~~(maßgeblich)~~ **[Korrektur]** (maßgeblich nur bis AP-42). AP-41, Gesamtlauf der Stufe-4-Konsolidierung
(`make -C tb/ap41 all`, Vivado 2022.2, xc7z020clg400-1; ganzer Bitstrom `hnap_board_top` mit PS7, Reset,
Interconnect und `axi_ad9361`; `HNAP_DBG = 1`; `clk` 10 ns, `rx_clk` 4 ns; Berichte `tb/ap41/build/out/reports/`).
**[Korrektur]** Das ist der **Bau vor AP-42** (heute `scratch/ap42/ap41_build_vorher/out/reports/`); `tb/ap41/build/out/` enthält
jetzt den Neubau von AP-42, Werte im Block [Korrektur] unten:

| Betriebsmittel | belegt | vorhanden | Anteil |
|---|---:|---:|---:|
| Slice-LUT (davon als Speicher) | 21 193 (772) | 53 200 | 39,84 % |
| FF | 21 558 | 106 400 | 20,26 % |
| DSP48E1 | 35 | 220 | 15,91 % |
| Block-RAM-Kacheln (RAMB36 + RAMB18/2) | 55,5 (45 + 21/2) | 140 | 39,64 % |

Timing nach dem Routen: WNS +0,247 ns (`clk_fpga_0` +0,247 ns, `rx_clk` +0,260 ns), WHS +0,014 ns, 0 verletzte
Endpunkte. Ohne Debug-Infrastruktur (`HNAP_DBG = 0`, `make -C tb/ap41 nodbg`, informativ): 20 106 LUT (37,79 %), 20 794 FF, 34 DSP, 23 RAMB36 + 19 RAMB18; WNS +0,215 ns, WHS +0,008 ns, Bitstrom gebaut (`bit_ok`). Die Debug-Infrastruktur kostet damit rund 1 087 LUT und 22 RAMB36.
Die Umbauschwelle „> 60 % LUT“ ist nicht erreicht. **Zeitreserve klein** (rund +0,25 ns in beiden Taktbereichen;
**[Korrektur]** im Bau von AP-42 +0,338 ns `clk_fpga_0` / +0,213 ns `rx_clk`, Block [Korrektur] unten):
spätere RTL-Änderungen können den Bau kippen; dann zuerst `impl_timing.rpt` lesen.

**[Korrektur]** **Gemessen nach dem Neubau von AP-42 (maßgeblich).** Einziger Vivado-Bau des Korrekturplans
(`GIT_OPTIONAL_LOCKS=0 flock …/scratch/korrektur/schwer.lock make -C tb/ap41 all`, 2026-11-25, Ende 03:36:59, Exit 0,
`AP41_RESULT PASS failed=0 of 55`; `docs/abweichungen/ap42.md` §4). Geändert war nur die Board-Ebene (§6.2
[Korrektur]); `rtl/` und Block-Design sind unverändert. Berichte `tb/ap41/build/out/reports/`; sie gelten, solange
`sha256sum -c tb/ap41/build/out/quellen.sha256` besteht (Schlussprüfung P3: 81 OK). Die Werte vor AP-42 stammen aus
`scratch/ap42/ap41_build_vorher/out/reports/` (gleich der Tabelle oben).

| Größe | vor AP-42 | nach AP-42 | Beleg (nach AP-42) |
|---|---:|---:|---|
| Slice-LUT (davon als Speicher) | 21 193 (772) = 39,84 % | 21 183 (772) = 39,82 % | `impl_utilization.rpt:35,37` |
| FF | 21 558 = 20,26 % | 21 557 = 20,26 % | `impl_utilization.rpt:40` |
| DSP48E1 | 35 = 15,91 % | 35 = 15,91 % | `impl_utilization.rpt:121` |
| Block-RAM-Kacheln (RAMB36 + RAMB18/2) | 55,5 (45 + 21/2) = 39,64 % | 55,5 (45 + 21/2) = 39,64 % | `impl_utilization.rpt:106,210,212` |
| Bonded IOB | 55 = 44,00 % | 59 = 47,20 % | `impl_utilization.rpt:132` |
| WNS gesamt | +0,247 ns | +0,213 ns | `summary.txt:6`; `impl_timing.rpt:139` |
| WNS `clk_fpga_0` / `rx_clk` / `clk_fpga_1` | +0,247 / +0,260 / +3,826 ns | +0,338 / +0,213 / +3,532 ns | `summary.txt:8,12,10`; `impl_timing.rpt:164-166` |
| WHS gesamt | +0,014 ns | +0,017 ns | `summary.txt:7` |
| WHS `clk_fpga_0` / `rx_clk` / `clk_fpga_1` | +0,014 / +0,036 / +0,131 ns | +0,017 / +0,065 / +0,185 ns | `summary.txt:9,13,11` |
| verletzte Endpunkte Setup / Hold | 0 / 0 | 0 / 0 (von 62 070 / 62 006) | `summary.txt:14-15`; `impl_timing.rpt:139` |
| `report_methodology` TIMING-18, HPDR-1 / `report_drc` RPBF-3 | 36, 1 / 1 | 32, 0 / 0 | `methodology.rpt:30` (kein HPDR-1 mehr), `drc.rpt:31-37` (kein RPBF-3 mehr); im alten Bau `methodology.rpt:30-31` und `drc.rpt:37`; `ap42.md` §4 |

Gruppen wie in der Tabelle unten, im AP-42-Bau (`impl_utilization_hier.rpt`, gleiche Instanzen; Total LUTs / FFs):
`axi_ad9361` 2 563 / 5 155; PS7, Reset, Interconnect 541 / 701; FIFOs, Ratenwandler, Plattformrand 945 / 895;
Register, RXQ 1 736 / 1 657; Zeitbasis, Symboltabellen, PTT, `tx_ctl`, Ablaufsteuerungen 2 720 / 3 031 (`u_ptt`
58 / 35, vorher 58 / 36); Sendekette 893 / 864; `hnap_ilv_rom` 10 / 0; RX-FFT 293 / 282; Ringpuffer, Lader, Sync
3 155 / 1 961; CORDIC, Dividierer, Kanalschätzung 2 095 / 1 376; Entzerrer, Kontexte 1 916 / 1 544; Backend
3 447 / 2 998; Debug 848 / 821; Differenz Summe − Gruppen 21 / 272. DSP und Block-RAM je Gruppe wie unten.
Die Debug-freie Variante (`make -C tb/ap41 nodbg`) ist im Korrekturplan **nicht** neu gebaut (kein zweiter
Vivado-Bau); ihre Werte oben stammen aus dem Bau vor AP-42. **Zeitreserve** nach AP-42 im 4-ns-Takt kleiner:
`rx_clk` +0,213 ns (vorher +0,260 ns), `clk_fpga_0` +0,338 ns; jede Änderung an `board/` oder `rtl/` macht
`quellen.sha256` ungültig und verlangt einen neuen `make -C tb/ap41 all` (§16.3 Nr. 35).

**[Korrektur]** (Prüfbefund H2) Der Schlüssel `lut` in `summary.txt` (25 879, `summary.txt:16`, vor und nach AP-42 gleich)
zählt die LUT-Primitive LUT1…LUT6 **vor** dem LUT-Combining (Summe der Zeilen LUT1…LUT6 in `impl_utilization.rpt`
§8: 6 905 + 5 929 + 4 522 + 4 060 + 3 376 + 1 087 = 25 879), nicht die Slice-LUTs. Maßgeblich für Fläche und
Umbauschwelle ist `Slice LUTs` aus `impl_utilization.rpt:35` (21 183). Erzeugt wird der Schlüssel in
`board/scripts/build_hw.tcl:188` (`get_cells -hier … PRIMITIVE_GROUP == LUT`); Umbenennung erst beim nächsten
Board-Bau (§16.2 Nr. 45).

Gruppen der Entwurfsschätzung gegen die gemessenen Instanzen (Schätzung / **gemessen**; LUT = „Total LUTs“, Block-RAM
in Kacheln):

| Gruppe ARCH §7 | Instanzen | LUT | FF | DSP | Block-RAM |
|---|---|---:|---:|---:|---:|
| axi_ad9361 (LVDS, 2R2T) | `axi_ad9361_0` | 2 869 / **2 565** | 6 107 / **5 155** | 20 / **14** | 0 / **0** |
| PS7, Reset, AXI-Interconnect 1->2 | `sys_ps7`, `sys_rstgen`, `axi_ic_ctrl` | 550 / **540** | 700 / **701** | 0 / **0** | 0 / **0** |
| hnap_afifo x2, hnap_rate_rx/tx (+ l_clk-Logik/Messregister von hnap_top) | `(u_top)`, `u_afifo_rx`, `u_afifo_tx`, `u_rate_rx`, `u_rate_tx` | 800 / **944** | 1 100 / **895** | 4 / **4** | 1 / **2** |
| hnap_axil_regs, hnap_irq, TXMEM, USERTAB, hnap_rxq | `u_regs`, `u_rxq` | 1 500 / **1 733** | 2 000 / **1 657** | 0 / **0** | 5 / **5** |
| hnap_timebase, hnap_symtab (x2), hnap_ptt, hnap_tx_ctl, hnap_slotctl (UE + BS) | `u_tb`, `u_strx`, `u_tx/u_symtab`, `u_tx/u_ptt`, `u_tx/u_ctl`, `u_rx/u_sc`, `u_rx/u_sb` | 1 500 / **2 721** | 1 600 / **3 032** | 0 / **0** | 1 / **0,5** |
| TX: Coder, Mapper, hnap_ofdm_tx, ROMs + TX-FFT (halbe Gruppe "hnap_fft64 x2") | `u_tx/u_coder`, `u_tx/u_mapper`, `u_tx/u_ofdm` | 1 550 / **893** | 1 800 / **864** | 3 / **4** | 2,5 / **3,5** |
| hnap_ilv_rom | `u_ilv` | 50 / **10** | 50 / **0** | 0 / **0** | 6 / **6** |
| RX-FFT (halbe Gruppe "hnap_fft64 x2") | `u_rx/u_fft` | 450 / **292** | 600 / **282** | 3 / **2** | 0,5 / **1** |
| hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_sync | `u_rx/u_rb`, `u_rx/u_ld`, `u_rx/u_sync` | 1 800 / **3 152** | 2 000 / **1 961** | 5 / **4** | 1 / **1** |
| hnap_cordic, hnap_divu, hnap_chest | `u_rx/u_cor`, `u_rx/u_div`, `u_rx/u_chest` | 1 300 / **2 096** | 1 400 / **1 376** | 2 / **2** | 1 / **0,5** |
| hnap_eq_track, hnap_ctx_ram (hnap_cellfifo steckt im Backend) | `u_rx/u_eq`, `u_rx/u_ctx` | 1 500 / **1 914** | 1 800 / **1 544** | 5 / **1** | 2 / **3** |
| Backend: hnap_demap_soft, hnap_softbuf, hnap_viterbi27, hnap_descr_crc, CRC, m-Seq. (hnap_rx_backend) | `u_rx/u_be` | 2 700 / **3 458** | 2 400 / **2 998** | 3 / **3** | 8 / **10** |
| Debug: Ringe, hnap_loop, TRACE, FEC-Job (hnap_dbg) | `u_dbg` | 900 / **852** | 1 000 / **821** | 2 / **1** | 18 / **23** |
| Differenz Summe − Gruppen (Hüllen, eigene Logik von `hnap_core`/`hnap_rx_chain`/`hnap_tx_top`, hierarchieübergreifend zusammengelegte LUTs) | – | – / **23** | – / **272** | – / **0** | – / **0** |
| **Summe** | `hnap_board_top` | 17 500 / **21 193** | 22 600 / **21 558** | 47 / **35** | 46 / **55,5** |

Über der Schätzung liegen vor allem die Steuer- und Sync-Gruppen (zwei Ablaufsteuerungen und zwei Symboltabellen,
`hnap_timebase` allein ≈ 1 160 LUT; `hnap_sync` ≈ 2 390 LUT; CORDIC/Dividierer/Kanalschätzung ≈ 2 100 LUT), das
Backend und der Block-RAM-Bedarf von Debug (23 statt 18 Kacheln) und Backend; darunter `axi_ad9361`, die
Sendekette und die DSP-Zahl. Die Tabellen unten sind die ursprüngliche Schätzung und die Stufe-1-Einzelwerte; sie
bleiben zum Vergleich stehen.

**Ursprüngliche Entwurfsschätzung (überholt durch die Messung oben):**

| Block | LUT | FF | DSP | RAMB36 | Herkunft |
|---|---:|---:|---:|---:|---|
| `axi_ad9361` (LVDS, 2R2T) | 2 869 | 6 107 | 20 | 0 | gemessen am tetra-v2-Build derselben Platine (RO §6) |
| PS7, Reset, AXI-Interconnect 1→2 | 550 | 700 | 0 | 0 | gemessen 515/675 für 1→2 (RO §6) |
| `hnap_afifo` ×2, `hnap_rate_rx/tx` | 800 | 1 100 | 4 | 1 | Schätzung RF §6 |
| `hnap_axil_regs`, `hnap_irq`, TXMEM, USERTAB, `hnap_rxq` | 1 500 | 2 000 | 0 | 5 | Schätzung |
| `hnap_timebase`, `hnap_symtab`, `hnap_ptt`, `hnap_tx_ctl`, `hnap_slotctl` | 1 500 | 1 600 | 0 | 1 | Schätzung |
| TX: Coder, Mapper, `hnap_ofdm_tx`, ROMs | 1 100 | 1 200 | 0 | 2 | Schätzung |
| `hnap_ilv_rom` | 50 | 50 | 0 | 6 | gerechnet: 193 kbit |
| `hnap_fft64` ×2 | 900 | 1 200 | 6 | 1 | Schätzung |
| `hnap_rx_ringbuf`, `hnap_rx_load`, `hnap_nco`, `hnap_sync` | 1 800 | 2 000 | 5 | 1 | Schätzung |
| `hnap_cordic`, `hnap_divu`, `hnap_chest` | 1 300 | 1 400 | 2 | 1 | Schätzung |
| `hnap_eq_track`, `hnap_ctx_ram`, `hnap_cellfifo` | 1 500 | 1 800 | 5 | 2 | Schätzung |
| `hnap_demap_soft`, `hnap_softbuf` | 1 000 | 1 000 | 3 | 3 | Schätzung |
| `hnap_viterbi27` (P = 8) | 1 300 | 1 000 | 0 | 5 | Schätzung CB §7.1; RAM gerechnet 147 kbit |
| `hnap_descr_crc`, CRC, m-Sequenz | 400 | 400 | 0 | 0 | Schätzung |
| Debug: Ringe, `hnap_loop`, TRACE, FEC-Job | 900 | 1 000 | 2 | 18 | Schätzung RF §6 |
| **Summe** | **≈ 17 500** | **≈ 22 600** | **≈ 47** | **≈ 46** | |
| Anteil XC7Z020 | 33 % | 21 % | 21 % | 33 % | |
| ohne Debug | 31 % | 20 % | 20 % | 20 % | |

**[Stufe 1] Gemessen nach Synthese** (out-of-context je Modul, nicht platziert; die Schätztabelle oben ist nicht
neu summiert):

| Modul | LUT | FF | DSP | Block-RAM | Schätzung oben (Gruppe) |
|---|---:|---:|---:|---|---|
| `hnap_afifo` (je Instanz) | 56 | 66 | 0 | 0 (verteiltes RAM) | zusammen mit den Ratenwandlern 933 LUT / 518 FF / 4 DSP / 2 Kacheln gegen 800 / 1 100 / 4 / 1 |
| `hnap_rate_rx` / `hnap_rate_tx` | 407 / 414 | 197 / 189 | 2 / 2 | je 2 RAMB18 | |
| `hnap_axil_regs` (mit TXMEM, USERTAB, 2 × `hnap_irq`) | 1 260 | 1 488 | 0 | 1 RAMB36 | mit `hnap_rxq` (148 / 155 / 4 RAMB36) und `hnap_rxq_pack` (110 / 172): 1 518 / 1 815 / 5 gegen 1 500 / 2 000 / 5 |
| `hnap_timebase` | 1 054 | 875 | 0 | 0 | allein ≈ 70 % der Gruppe „Zeitbasis, Symboltabelle, PTT, `tx_ctl`, `slotctl`“ (1 500 LUT) |
| `hnap_ptt` / `hnap_symtab` / `hnap_cellmap` | 83 / 207 / 13 | 36 / 52 / 0 | 0 | 0 (Symboltabelle als verteiltes RAM) | |
| `hnap_fft64` RX (24, vorwärts, 16) | 355 | 291 | 2 | 1 RAMB36 | beide Instanzen zusammen 771 LUT / 646 FF / **6 DSP / 2 RAMB36** gegen 900 / 1 200 / 6 / 1 |
| `hnap_fft64` TX (27, invers, 18) | 416 | 355 | 4 | 1 RAMB36 | |
| `hnap_cordic` | 863 | 236 | 1 | 0 | mit `hnap_divu` (144 / 111 / 0) schon ≈ 1 010 LUT der Gruppe mit `hnap_chest` (1 300 LUT) |
| `hnap_rx_ringbuf` | 1 | 32 | 0 | 1 | |
| `hnap_rx_load` (enthält `hnap_nco`: 215 LUT, 1 DSP, 1 RAM) | 830 | 511 | 2 | 1 | die 5 DSP der Gruppe gelten für `hnap_sync` zusätzlich |
| `hnap_viterbi27` (P = 8) | 1 308 | 1 137 | 0 | 5 RAMB36 + 1 RAMB18 | 1 300 / 1 000 / 0 / 5 |
| `hnap_demap_soft` | 1 707 | 1 242 | 3 | 2 RAMB18 | Demapper **und** Softbuf: 1 000 / 1 000 / 3 / 3 |

Schlechteste WNS-Schätzung nach Synthese bei 10 ns: `hnap_timebase` +1,41 ns, `hnap_demap_soft` +1,5 ns,
`hnap_viterbi27` +2,2 ns, `hnap_fft64` (TX) +2,2 ns. Nicht synthetisiert: `hnap_crc_liquid`, `hnap_scrambler`,
`hnap_mseq`, `hnap_conv_enc`, `hnap_ilv_rom`.

Schwelle für Umbau: > 60 % LUT im ersten vollständigen Synthesebericht.

Zeitbudget bei 100 MHz (26 562 Takte je Symbol; bei `CPS_MIN` 8 704):

| Vorgang | Takte | Frist |
|---|---:|---|
| FFT/IFFT 64 | **[Stufe 1]** 485 (gemessen); RX-Fenster mit Lader 937 | 1 Symbol; im Sync 32 Abtastwerte = 4 096 Takte bei `CPS_MIN` |
| Kanalschätzung nach S1 | ≈ 6 000 (Grenze AP-25); **[Stufe 1]** mit den gemessenen Latenzen ≈ 4 600 (40 Vektor-CORDIC à 25, 40 Divisionen `FRAC = 17` à 43, 40 Drehungen à 27, 2 Projektionen à 400 Produkte) | erste Daten-FFT 68 Abtastwerte später (D04 §4.8) |
| Entzerrer + Pilot-Fit je Symbol | **[Stufe 1]** streng nacheinander ≈ 3 100 (40 Divisionen `FRAC = 14` à 40 + 40 Drehungen à 27 + 8 Vektor-CORDIC à 25 + ≈ 240 Produkte) – **über** der Grenze 3 000 von AP-26; mit Dividierer und CORDIC nebeneinander (Division für Träger n+1 während der Drehung von Träger n) ≈ 2 100. Die frühere Schätzung 2 100 rechnete mit 26 bzw. 20 Takten | 1 Symbol |
| Demapper je Symbol | **[Stufe 1]** ≤ 800 (40 Zellen à 4 / 16 / 18 / 20 Takte) | 1 Symbol |
| Viterbi + CRC je Slot (MCS 5) | **[Stufe 1]** 11 593 (gemessen, P = 8) + CRC | nächster Slot endet 15 Symbole später |
| DLCTRL dekodieren (UE) | **[Stufe 1]** ≈ 550 (56 Zellen à 4 + Viterbi 277 + Descrambler/CRC); frühere Schätzung 1 500 | DL-Slot 0 beginnt 2 Symbole später |
| Slot kodieren (TX) | ≈ 3 000; **[Stufe 1]** Faltungscodierer allein N + 1 Takte = 4 033 für MCS 6 (bitseriell), dazu CRC/Bytezerlegung | innerhalb `LATCH_LEAD` = 2 Symbole |

**[Review]** Bei `CPS_MIN` ist die Kette S1-FFT (≤ 700) + Kanalschätzung die engste Stelle: sie muss zusammen unter
8 704 Takten bleiben, deshalb ist die Kanalschätzung im Plan auf ≤ 6 000 Takte begrenzt (AP-25). Je Symbol summieren
sich FFT 700 + Entzerrer 2 100 + Demapper 960 auf ≈ 3 800 von 8 704 Takten. Die Ratenwandler sind von `CPS_MIN`
ausgenommen (§6.2).

**[Stufe 1]** Mit den Messwerten: S1-Fenster laden + FFT 937 Takte, dazu Kanalschätzung ≤ 6 000 = 6 937 von 8 704
Takten bei `CPS_MIN`. Je Symbol: Fenster + FFT 937, Entzerrer ≤ 3 000 (Grenze AP-26), Demapper ≤ 800 = 4 737 von
8 704. Die Ratenwandler brauchen 134 Takte je Abtastwert (Grenze 160).

**[Stufe 4] Gemessen im Verbund** (Budget-Assertionen der Paket-Testbenches, 128 und 390/391 Takte je
Abtastwert): Kanalschätzung ≈ 3 150 Takte (AP-25; im Verbund bis 3 220, AP-27), Entzerrer Pilot-Symbol 2 262…2 266,
Datensymbol 1 955 Takte (AP-26; im Verbund bis 2 266, mit gemeinsamem Dividierer und CORDIC), Sendesymbol ≤ 1 019
Takte und Coder ≤ 4 538 Takte (MCS 6, AP-22). Keine Budget-Assertion in AP-22, AP-27, AP-28, AP-40, AP-50 (alle
Raster); der größte Rückstand einer Akquisition hinter der Referenz-Zeitfolge liegt bei 10 Abtastwerten (AP-27).

Sonst ist kein Block zeitkritisch; das Timing-Risiko liegt bei 10 ns Periode in Multiplizierer-/CORDIC-Pfaden → DSP-Ein- und
-Ausgänge durchgehend registrieren. Jede Testbench prüft per Assertion, dass kein FIFO überläuft und jede Stufe vor dem
nächsten Symbol fertig ist.

---

## 8. PS/PL-Naht

Basis `0x43C0_0000`, 256 KiB, AXI4-Lite 32 bit, Little-Endian, wortweise. Eine Leitung `IRQ_F2P[0]` (SPI 29 bei `DIRECT`;
am Board zu bestätigen, **OFFEN**, D07 O13). Kein DMA, kein Kerneltreiber: Nutzlast < 100 kB/s, IQ-Strom 1 MB/s (D07 §9.4).

**[NG Stufe A]** Dieser Baum (`fpga_ng`) beschreibt die Naht für den NG-Datenschlitz im alten Rahmen
(`ng/fpga/einbau_plan.md` §1.5). Maschinenlesbar ist jetzt `ng/rtl/ng_regs.yaml` (Ausgangspunkt `rtl/hnap_regs.yaml`,
die im Baum bytegleich bleibt), daraus `sw/hnap_regs.h`. Geändert gegenüber der HNAP-Naht: Paketgrößen in TXMEM
(§8.1), `USERTAB`, `UE_ID`, `TX_DESC0/1`, `VERSION`/`FEATURES`, neues Register `NG_CFG` (§8.2) und das
RXQ-Paketformat `0xA6` für NG-Datenpakete (§8.3). Alles Übrige gilt unverändert; die Steuerkanäle (DLCTRL, ULCTRL,
Sync-Info, RA) laufen im alten Format. `[NG]` kennzeichnet die Sollwerte für `ng_top` – umgesetzt ist im RTL noch
nichts davon (Stand 2026-11-27).

**[C1]** Stufe C, Meilenstein C1 (`ng/fpga/einbau_plan_c.md` §3; Signale, Formate und Zeitverhalten zwischen den
Modulen: `ng/fpga/c1_naht.md`): neues Steuerprotokoll neben dem alten, umgeschaltet mit `NG_CFG.sw_en`. Bei
`sw_en` = 0 gilt alles Bisherige unverändert (Symboltafel `symtab_ng1`, Pakete `0xA6`, alte MAC `hnap_pl`). Neu:
Ringe der Steuerworte im TXMEM (§8.1), `NG_CFG.sw_en`, `NG_UE_ID`, `NG_KTX`, `NG_KTX_ST`, `SW_TAB0/1`,
`RX_DESC0/1_LO/_HI`, sechs Zähler, `VERSION` 3.0, `FEATURES[7]` (§8.2), Pakete `0xA7` mit sechstem Kopfwort und
Typ 10 (§8.3), Latch von `SW_TAB`/`RX_DESC` (§8.4). `[C1]` kennzeichnet den Stand der Registerkarte
(`ng_regs.yaml`, `ng_axil_regs.v`) vom 2026-11-28; die übrigen Module folgen in den Arbeitspaketen C1.6–C1.8.

**[C2]** Stufe C, Meilenstein C2 (`ng/fpga/einbau_plan_c.md` §3, §5.2; Signale, Formate und Zeitverhalten:
`ng/fpga/c2_naht.md`): Wiederholung mit Soft-Kombination (HARQ, 8 Pufferplätze) und Tonsymbole T1/T2 (Quittung und
Anforderung im UL), eingeschaltet mit `NG_CFG.harq_en` bzw. `ton_en` (nur zusammen mit `sw_en`). Bei
`harq_en` = `ton_en` = 0 gilt der Stand C1 unverändert, bei `sw_en` = 0 der Stand M2. Neu: Symboltafel `symtab_ng3`
(§8.1), `UE_TON`, `NG_TON`, `NG_HARQ`, `CNT_TON`, `CNT_HARQ_KOMB`, `VERSION` 4.0, `FEATURES[8]`, Wirkung von
`RX_DESC.neu`/`platz` und `TX_DESC.rv` (§8.2), Paket Typ 8 und Verlustkode 5 (§8.3). `[C2]` kennzeichnet den Stand
der Registerkarte (`ng_regs.yaml`, `ng_axil_regs.v`) und der Tafeln vom 2026-11-28 (Arbeitspaket C2.5); die übrigen
Module folgen in C2.8–C2.12.

**[C3]** Stufe C, Meilenstein C3 (`ng/fpga/einbau_plan_c.md` §5.3; Signale, Formate und Zeitverhalten:
`ng/fpga/c3_naht.md`): neue Ablaufsteuerung `ng_slotctl` mit Freilauf der Synchronisation, Systemblock (BS → UE, einmal
je Rahmen in DL-SF0/49…58), Anfrage im RA-Burst (UE → BS, UL-SF0/53…57), Steuerworte mit dem Kode T3 und eigenem
Dekoder `ng_tbv`, danach Abbau des alten Empfangs in drei geprüften Stufen (§8 der Naht). Das Arbeitspaket C3.5 legt
die Register **nur an** – umbenannt oder entfernt wird erst mit Stufe 3 (C3.19), damit `hnap_pl` und die Programme des
Stands C2 mit `sw/hnap_regs.h` weiter übersetzen. Neu: Ringe von Systemblock und Anfrage im TXMEM (§8.1),
`SYNC_CFO_ROH`, `NG_SYNC`, `SYNC_ST`, fünf Zähler `CNT_SYNC_*`, `SW_TABp.sb_valid`/`sb_l`, `NG_UE_ID.sb_lesen`,
`VERSION` 5.0, `FEATURES[10]` (§8.2), Pakete Typ 11 und 12 (§8.3), `lat_sw<p>` mit 28 bit (§8.4). Mit unbeschriebenen
neuen Feldern und den neuen Eingängen des Registerblocks auf 0 gilt der Stand C2 unverändert. `[C3]` kennzeichnet den
Stand der Registerkarte (`ng_regs.yaml`, `ng_axil_regs.v`) vom 2026-11-29 (Arbeitspaket C3.5); was erst ab Stufe 2
(C3.17) wirkt, steht jeweils dabei.

### 8.1 Adressfenster

| Offset | Fenster | Inhalt |
|---|---|---|
| `0x00000` | REG | §8.2 |
| `0x01000` | SYMTAB | 4 × 64 Worte (DL, DL-SF0, UL, UL-SF0), Bits `[11:0]` nach §5.3 **[C2]** Tafel `symtab_ng3` (`ng/rtl/rom/symtab_ng3.hex`, `sw/gen/symtab_ng3.h`, Generator `tools/gen_symtab_ng3.py`) = `symtab_ng2` mit vier geänderten Worten: UL und UL-SF0 Symbol 14 = `0xD0C` (T1: Typ 13 NG_TON, slot 0, first, last), Symbol 30 = `0xD4C` (T2: Typ 13, slot 1); UL 32 bleibt ULCTRL. Die Software lädt sie genau dann, wenn sie `ton_en` = 1 setzt; Typ 13 bei `ton_en` = 0 oder `sw_en` = 0 ist LEER **[C3]** Tafel `symtab_ng4` (Arbeitspaket C3.4, `c3_naht.md` §2.1; die Software lädt sie ab Stufe 2) mit Art 2 (Systemblock: Referenz DL-SF0/49 = `0xB0A`, Blocksymbole 50…58) und Art 3 (Anfrage: Referenz UL-SF0/53 = `0xB0B`, Blocksymbole 54…57) |
| `0x02000` | TXMEM | Offset = Parität·`0x800` + Slot·`0x200`; Transportblock inkl. CRC16, Byte i in Bits `[8·(i mod 4)+7 : 8·(i mod 4)]` von Wort i/4; **[NG]** Längen 26/43/65/86/97/130/173/195/216/260/292/325/346/390/433 Bytes für Stufe 0…14 (k/8 aus `ng/sim/stufen.py`; HNAP: 62/93/125/187/188/282/251 für MCS 0…6, D09 §8.7); größter Block 433 < 512 Bytes je Slot **[C1]** Ringe der Steuerworte: Eintrag k = 0…2 von `SW_TABp` ab Byte 448 + 16·k von Slot 3 der Parität p (Offset p·`0x800` + `0x7C0` + `0x10`·k, je 16 Bytes Platz), Ringbit j = Bit (j mod 8) von Byte (j div 8) **[C3]** Ringe T3: Steuerwort 108 bit (14 Bytes im 16-Byte-Platz); Ring des Systemblocks (BS, 192 bit = 24 Bytes) ab Byte 448 von Slot 2 der Parität 0 (Offset `0x5C0`; der Block D2 von SF0 belegt höchstens 433 Bytes); Ring der Anfrage (UE, 102 bit = 13 Bytes) ab Byte 448 von Slot 3 der Parität 0 (Offset `0x7C0`, dieselbe Adresse wie Ring 0 der BS) |
| `0x03000` | ~~USERTAB~~ | 16 Worte: `[0] valid`, `[4:1] ul_stufe`, `[5] ctx_valid` (RO) **[NG]** (HNAP: `[3:1] ul_mcs`, `[4] ctx_valid`) **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung (Lücke, `ng_core` antwortet) |
| `0x04000` | ~~CTX~~ | Empfängerkontexte, nur lesen (Debug). **[Review]** 36-bit-Einträge belegen je zwei Worte (`[31:0]`, dann `[35:32]`): 16 × 64 × 2 Worte = 8 KiB, Ende `0x05FFF` **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung (Lücke, `ng_core` antwortet) |
| `0x04000` | SPITZE | **[C4q]** Spitzenbegrenzung `ng_spitze`: 512 Tafelworte (nur schreiben, `[15:0]` = 1 − Schwelle/Betrag mit 16 Bruchbits, Stufe `m2 >> 22`), Steuerwort bei `0x04800` (schreiben `[0]` en, lesen `{cnt_verw, cnt_gipfel, 0, en}`) |
| `0x05000` | VORVERZ | **[C4r]** Vorverzerrung `ng_vorverz`: 512 Tafelworte (nur schreiben, `[31:16]` gr, `[15:0]` gi, je s16 mit 14 Bruchbits, Stufe `min(m2 >> 21, 511)`), Steuerwort bei `0x05800` (schreiben `[0]` en, jedes Schreiben löscht sat; lesen `{0, sat, en}`); `ng/fpga/c4r_naht.md` |
| `0x08000` | ~~FEC_IN~~ | 4096 Softbits (u8, 4 je Wort, erstes in `[7:0]`) **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung (Lücke, `ng_core` antwortet) |
| `0x09000` | ~~FEC_OUT~~ | 512 Bytes **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung (Lücke, `ng_core` antwortet) |
| `0x10000` | RXRING | 8192 Worte `{I[31:16], Q[15:0]}` |
| `0x18000` | TXRING | 8192 Worte, gleiches Format |

**[Stufe 1] Fensterbus.** REG, TXMEM und USERTAB bedient `hnap_axil_regs` selbst. Alle anderen Fenster (SYMTAB, CTX,
FEC_IN, FEC_OUT, RXRING, TXRING) und die Lücken des Adressraums (`0x06000`–`0x07FFF`, `0x0A000`–`0x0FFFF`) laufen über
den Fensterbus `xb_*`: `xb_req` steht mit `xb_we`, `xb_addr[15:0]` (= AXI-Adresse `[17:2]`), `xb_wdata`, `xb_wstrb`,
bis `xb_ack` (ein Takt, mit `xb_rdata`) kommt. Bleibt `xb_ack` aus (Parameter `XB_TIMEOUT`, Vorgabe 255 Takte),
antwortet der Slave mit SLVERR und Lesedaten 0. `hnap_top` (AP-40) dekodiert `xb_addr[15:10]` (SYMTAB = 1) und
beantwortet auch die Lücken, wenn dort kein SLVERR gewünscht ist. Nicht belegte Adressen im REG-Fenster lesen 0,
Schreiben ist wirkungslos, Antwort OKAY. USERTAB-Wort: `[0] valid`, `[3:1] ul_mcs` schreibbar, `[4] ctx_valid` nur
lesbar (aus `hnap_ctx_ram`). **[NG]** `[0] valid`, `[4:1] ul_stufe` schreibbar, `[5] ctx_valid` nur lesbar
(`ng_usertab`); die Empfangskette liest `ul_stufe` weiter zum Slotende. TXMEM: byteweises Schreiben über `WSTRB`; Schreibzugriffe werden nie gesperrt (ein
verspätet beschriebener Block wird nicht gesendet, weil sein Deskriptor nicht gelatcht wird).

**[Stufe 4] Fensterdekodierung in `hnap_core`** (`docs/abweichungen/ap40.md` §4): `xb_addr[15:10]` = 1 → SYMTAB (an
beide `hnap_symtab`-Instanzen, gelesen wird die Empfangs-Instanz; bei `CTRL.rst_tx = 1` wird das Fenster nicht
angelegt → SLVERR nach `XB_TIMEOUT`, sonst liefen die Tabellen auseinander); 4, 5 → CTX (`hnap_rx_chain`,
`xb_addr[10:0] = {ctx, idx, hi}`); 8, 9 und 16…31 → FEC_IN/FEC_OUT bzw. RXRING/TXRING (`hnap_dbg`, bei
`HNAP_DBG = 0` Lücke). Lücken (`0x06000`–`0x07FFF`, `0x0A000`–`0x0FFFF`, `0x20000`–`0x3FFFF`) antworten einen Takt
nach `xb_req` mit OKAY und Lesedaten 0, Schreiben wirkungslos.

**[Korrektur]** (AP-51; docs/11 R11 zurückgestellt) SLVERR bleibt in der RTL (SYMTAB bei `CTRL.rst_tx = 1`, CTX bei
`CTRL.rst_rx = 1` oder belegtem CTX, jeweils nach `XB_TIMEOUT`). `hnapctl rd`/`wr` sperren die beiden aus `CTRL`
erkennbaren Fälle – SYMTAB-Fenster (`0x01000`–`0x01FFF`) bei `CTRL[8] rst_tx` und CTX-Fenster (`0x04000`–`0x05FFF`)
bei `CTRL[9] rst_rx` – mit Klartext und Exit 3; `--force` hebt nur diese Sperre auf. Ein belegter CTX
(`rtl/hnap_ctx_ram.v:174`) ist nicht abfangbar. `hnap_pl` greift so nicht zu (`sw/pl_common.c:49-53`). Die Folge
eines SLVERR über `/dev/mem` am Zynq ist nur am Gerät klärbar (§16.1 Nr. 37); RTL-Änderung zurückgestellt (§16.2 Nr. 47).

### 8.2 Register (REG)

| Offset | Name | Art | Felder |
|---|---|---|---|
| 0x000 | `ID` | RO | `0x484E4150` („HNAP“) |
| 0x004 | `VERSION` | RO | `{major[8], minor[8], build[16]}` |
| 0x008 | `FEATURES` | RO | Bit je vorhandenem Block: `[0] tx`, `[1] rx`, `[2] fec_job`, `[3] rings`, `[4] loop`, `[5] ng`, `[6] trace`, `[7] sw`, `[8] ton_harq`, `[10] c3` **[NG]** Bit 5 = NG-Datenschlitz (HNAP: Bit 5 TRACE, nie gesetzt); TRACE jetzt Bit 6 **[C1]** Bit 7 = Steuerworte (`sw_en`, `SW_TAB`, `RX_DESC`, Pakete `0xA7`) **[C2]** Bit 8 = Töne und HARQ (`harq_en`, `ton_en`, `UE_TON`, `NG_TON`, `NG_HARQ`, Paket Typ 8) **[C3]** Bit 10 = Stufe C3 (T3, Systemblock, Anfrage, `NG_SYNC`, `SYNC_ST`, Pakete Typ 11/12); `hnap_ng` ab C3 startet nur damit. Mit Stufe 3 (C3.19) werden Bit 5 und Bit 2 zu 0 – ältere Programme brechen dann ohne Schreibzugriff ab (`c3_naht.md` §0 Nr. 5) |
| 0x00C | `SCRATCH` | RW | Test |
| 0x010 | `CTRL` | RW | `[0] rf_enable`, `[1] tb_run`, `[2] tx_enable`, `[3] rx_enable`, `[8] rst_tx`, `[9] rst_rx`, `[10] rst_tb`, `[11] rst_fifo` |
| 0x014 | `ROLE` | RW | `[0] role_tx` (0 = BS, 1 = UE), `[1] role_rx`; nur bei `tb_run = 0` änderbar |
| 0x018 | `STATUS` | RO | `[0] lclk_alive`, `[1] synced`, `[2] synced_once`, `[3] timebase_lost`, `[4] ptt`, `[5] rxq_empty`, `[15:8] sync_state`, `[23:16]` S1-Versuche **[C3]** ab Stufe 2 (C3.17) kommt `sync_state` aus `ng_slotctl`: `{0, zustand[2:0], 0, sy_state[2:0]}` (`zustand` wie in `SYNC_ST`); `synced`/`synced_once` ebenso |
| 0x01C | `COMPAT` | RW | `[0] last_cell_erasure`, `[1] tx_wrap`, `[2] ue_no_clear`, `[3] rach_drop_k68`, `[4] ptt_gap`, `[5] nco_extra_step`, `[8] dl_blank_idle` (v2); Vorgabe alle 0; **[Korrektur]** Bits 2 und 8 sind im RTL ohne Wirkung (§16.2 Nr. 43) |
| 0x020 | `RXSEL` | RW | `[1:0]` RX-Eingang (0 Antenne, 1 `hnap_loop`, 2 Einspeise-Ring), `[4] inject_stall` |
| 0x024 | `LOOP_DELAY` | RW | `[11:0]` Abtastwerte |
| 0x028 | `LOOP_CFO` | RW | s32 Δθ |
| 0x02C | `LOOP_GAIN` | RW | `[3:0]` Rechtsschieben, `[15:8]` Rauschpegel |
| 0x030 | `RATE_SHIFT` | RW | `[4:0] rx`, `[12:8] tx` **[Stufe 1]** Reset 0; Betriebswert `0x0E0D` (rx 13, tx 14) schreibt die Software vor `rx_enable`/`tx_enable` (§4.2) |
| 0x040 | `IRQ_STATUS` | W1C | 0 `SF_TICK`, 1 `RXQ_NE`, 2 `DLCTRL`, 3 `RACH`, 4 `SYNC_GAIN`, 5 `SYNC_LOSS`, 6 `LATE`, 7 `ERR`, 8 `FEC_DONE`, 9 `SMP_TICK`, 10 `TRIG` **[C1]** mit `sw_en` gesetzt heißt Bit 2 am UE „Steuerbereich des Unterrahmens ausgewertet“: in jedem Unterrahmen, auch ohne Treffer, nachdem das Paket Typ 10 in der RXQ steht (§8.3) **[C3]** ab Stufe 2 (C3.17) heißt Bit 3 an der BS „Paket Typ 12 steht in der RXQ“ (Puls `ev_ra`), Bit 4 und Bit 5 kommen dann von `ng_slotctl` (angenommene erste Akquisition bzw. Verlust nach dem Freilauf); Bit 2 bleibt |
| 0x044 | `IRQ_ENABLE` | RW | Maske |
| 0x048 | `ERR_STATUS` | W1C | 0 `late_commit`, 1 `rxq_ovf`, 2 `afifo_rx_ovf`, 3 `afifo_tx_unf`, 4 `tx_sat`, 5 `ring_ovr`, 6 `lclk_stopped`, 7 `budget` (Stufe nicht rechtzeitig fertig) |
| 0x04C | `SCHED_SNAP` | RO | **[Review]** beim `SF_TICK` gelatchter TX-Zählerstand im Format von `TB_TX`; einzige Quelle für `tx_subframe`/`tx_symbol` der BS-MAC (§2.3) |
| 0x050 | `TB_TX` | RO | `[6:0] smp`, `[13:8] sym`, `[18:16] sf`, `[31:20] frame[11:0]`, konsistent gelatcht |
| 0x054 | `TB_RX` | RO | wie `TB_TX` |
| 0x058 / 0x05C | `T_ABS_LO` / `_HI` | RO | `t_abs[31:0]` (latcht HI) / `[15:0]` |
| 0x060 / 0x064 | `TB_SET_EPOCH_LO` / `_HI` | RW / WO | `t_abs` des ersten Abtastwerts von (sf 0, sym 62) der RX-Zeitbasis; HI löst aus (Test) **[Stufe 1]** zulässig nur im Bereich ±65 535 Abtastwerte um den aktuellen `t_abs` (sonst `epoch_err`, keine Wirkung, §5.2.1); HI liest 0 und löst nur aus, wenn Byte 0 geschrieben wird |
| 0x068 | `RX_OFFSET_SMP` | RW | s16, BS |
| 0x06C | `UL_OFFSET_SMP` | RW | s16, UE |
| 0x070 | `TIMING_ADVANCE` | RW | `[12:0]` Abtastwerte, vorzeichenlos; größer = früher senden (§5.2). 13 bit in der Timing-Advance-Nachricht, 8 bit im Associate-Response (`H/mac/mac_messages.h:63,76-79`); die BS sendet die Timing-Advance-Nachricht nie (D05 §8 E16), praktisch also 0…255 |
| 0x074 | `SCHED` | RW | `[5:0] SCHED_SYM` (Vorgabe 40), `[11:8] LATCH_LEAD` (Vorgabe 2), `[28:16] SMP_TICK_N` (Vorgabe 136) **[Stufe 1]** `LATCH_LEAD ≥ 2` nötig (§5.2.1) |
| 0x078 | `PTT` | RW | `[11:0] lead`, `[23:12] tail`, `[24] pol`, `[25] force`, `[26] src` **[Stufe 1]** Reset 0; `lead`/`tail` in Abtastwerten (256 kS/s); empfohlener Betriebswert `lead = 68`, `tail = 0` (§5.2.2) |
| 0x07C | `SYNC_THR` | RW | `[15:0]` S0-Schwelle² u16.6 (Vorgabe 501,76), `[31:16]` S1-Schwelle² (368,64); Vorgaben aus 22,4 und 19,2 (`ofdmframesync.c:375-376`, D04). **[Review]** Beide Werte sind in u16.6 nicht exakt darstellbar (32 113/64 = 501,7656; 23 593/64 = 368,6406; relativer Fehler ≈ 1e-5), ebenso wenig wie 0,35 und 0,30 in `float`; normativ ist der Registerwert des Golden-Model **[Stufe 1]** Das Golden-Model und `hnap_sync` vergleichen **linear** mit u21.16-Schwellen (1 468 006 und 1 258 291, §6.1); die quadrierten u16.6-Werte dieses Registers lassen sich ohne Wurzel nicht darauf abbilden – Registerformat ist neu festzulegen, bevor `hnap_top` es verdrahtet (§17 W3) |
| ~~0x080~~ | `UE_ID` | RW | `[3:0] userid`, `[4] associated`, `[11:8] stufe_dl` **[NG]** Stufe 0…14 der DL-Unicast-Schlitze (HNAP: Bits 10:8 mcs_dl) **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| 0x084 | `UE_RA` | RW | **[C3 Stufe 3]** (war `UE_RACH`: `rachuserid` 7:0, `rach_try_cnt` 15:8, `send_ra` 16) `[6:0] ring_l` (Ringlänge der Anfrage, 102), `[16] send` (selbstlöschend: bleibt 1, bis die Sendekette `ue_ra_done` pulst; schreibt die Software im selben Takt erneut 1, gewinnt die Software); die Bits 15…7 lesen 0. Die Software schreibt erst den Ring (§8.1), dann `0x0001_0066` |
| ~~0x088~~ | `BS_SYNCINFO` | RW | `[7:0] rxgain`, `[15:8] txgain` (Byte 0 = rxgain, `H/phy/phy_bs.c:135-136`) **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| ~~0x08C~~ | `UE_SYNCINFO` | RO | `[7:0] bs_rxgain`, `[15:8] bs_txgain`, `[16] crc_ok`, `[31:24]` Frame-LSB **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| ~~0x090 / 0x094~~ | `ASSIGN0_LO` / `_HI` | RW | Parität 0: `{ul3, ul2, ul1, ul0, dl3, dl2, dl1, dl0}` (dl0 in `[3:0]`) / `[3:0] ulctrl0`, `[7:4] ulctrl1` **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| ~~0x098 / 0x09C~~ | `ASSIGN1_LO` / `_HI` | RW | Parität 1 **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| 0x0A0 / 0x0A4 | `TX_DESC0` / `1` | RW | je Slot s ein Byte `[8s+7:8s] = {valid, stufe[3:0], rv[1:0], 1'b0}` **[NG]** (HNAP: `{valid, mcs[2:0], 4'b0}`); Slot 0: `[7] valid0`, `[6:3] stufe0`, `[2:1] rv0`; rv = 0 bis Stufe B **[Stufe 1]** die PL löscht `valid` beim Latch und bei einem verworfenen `COMMIT` **[C2]** `rv` wird gesetzt: die RV selbst, (0, 2, 3, 1)[RV-Index des Worts] (der Kodierer kann alle vier); Prozess und NDI stehen nur im Steuerwort |
| ~~0x0A8~~ | `UE_ULCTRL` | RW | `[23:0]` 3 Bytes inkl. CRC8, `[24] valid`, `[25] slot`, `[26] parity` **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| 0x0AC | `COMMIT` | WO | `[0]` Parität 0, `[1]` Parität 1 **[Stufe 1]** löst nur aus, wenn Byte 0 geschrieben wird; bei geschlossenem Commit-Fenster verworfen (§8.4) |
| 0x0B0 | `COMMIT_STATUS` | RO | `[1:0] pending`, `[2] late`, `[15:8] CNT_LATE` **[Stufe 1]** zusätzlich `[5:4] open` (Commit-Fenster je Parität offen); `late` = der letzte Latch-Punkt fand kein COMMIT bzw. ein COMMIT wurde verworfen, gelöscht vom nächsten Latch-Punkt mit COMMIT; `CNT_LATE` zählt verpasste Latch-Punkte, sättigend bei 255 |
| 0x0B4 | `UE_DLCTRL` | RO | `[7:0]` 2 bit je DL-Slot (0 nichts, 1 Unicast, 2 Broadcast – wie `mac_ue_set_assignments`), `[11:8]` UL-Slots, `[13:12]` ULCTRL, `[16] crc_ok`, `[26:24] sf` |
| ~~0x0B8 / 0x0BC~~ | `UE_DLCTRL_RAW0` / `1` | RO | Bytes 0…3 / Byte 4 und CRC **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| ~~0x0C0~~ | `CTX_CMD` | WO | `[3:0] userid`, `[5:4]` Befehl (1 binden, 2 löschen, 3 Suchkontext verwerfen) **[Stufe 1]** Puls `ctx_cmd_stb` mit `ctx_cmd[5:0]`, nur wenn Byte 0 geschrieben wird **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| 0x0C4 | `RXQ_LEVEL` | RO | Worte im FIFO |
| 0x0C8 | `RXQ_DATA` | RO | Lesen entnimmt ein Wort **[Stufe 1]** bei leerer RXQ 0 ohne Entnahme (W0 jedes Pakets beginnt mit 0xA5, **[NG]** NG-Datenpakete mit 0xA6) |
| 0x0D0 | `RING_CTRL` | RW | `[0] freeze`, `[3:1]` Trigger, `[4] tx_ring_play` |
| 0x0D4 | `RING_WPTR` | RO | `[12:0]` Schreibzeiger RX-Ring, `[31:16] t_abs[15:0]` |
| ~~0x0D8~~ | `FEC_JOB` | RW | `[2:0] mcs`, `[3] ctrl_kind`, `[4] descramble`, `[5] deintlv`, `[16] start`; lesen `[30] done`, `[31] crc_ok` **[C3 Stufe 3]** entfällt (C3.19): lesen 0, schreiben ohne Wirkung |
| 0x0DC | `TRACE_SEL` | RW | Abgriffwahl; **[Stufe 1]** `[7:0] sel` |
| 0x0E0 | `SYNC_CFO` | RO | s32 Δθ des Kontexts 0 |
| 0x0E4 | `SYNC_RSSI_E` | RO | **[Review, Format korrigiert]** u32 = `E[37:6]`, also die mittlere Leistung `E/64` des Detektionsfensters in Einheiten 2^−30 (Vollausschlag ±1,0). Die PS rechnet `rssi = 10·log10(SYNC_RSSI_E·2^−30)` = `−10·log10(g0)` der Referenz (`ofdmframesync.c:601,630,558-561`). Die ungeschobene Energie (u38) hätte ein u32-Register schon bei −12 dB überlaufen lassen – 3 dB über dem AGC-Sollwert −15 dB (`H/phy/phy_config.h:58`) |
| 0x0E8 | `SYNC_T` | RO | `t_abs[31:0]` der letzten Akquisition |
| 0x0EC | `LAT_LOOP` | RO | gemessene Schleifenlatenz in Abtastwerten |
| 0x0F0 | `CNT_SOND` | RO | **[C4]** BS: Pakete Typ 9 (Sondierung), UE: gesendete Sondiersymbole (Eingang `cnt_c4[0]`); `[31:0] cnt`, 32 bit, umlaufend, nur durch `rst` gelöscht |
| 0x0F4 | `CNT_KTX_NEU` | RO | **[C4]** Empfangskontext neu begonnen (Eingang `cnt_c4[1]`); `[31:0] cnt` |
| 0x100–0x104 | `CNT_*` | RO | CRC gut/schlecht je Kanalart, Sync, RACH, verspätet, Überläufe, TX-Sättigung, max. Viterbi-Warteschlange **[Stufe 1]** Belegung: 0x100 `CRC_OK_DATA`, 0x104 `CRC_BAD_DATA`, 0x108 `CRC_OK_CTRL`, 0x10C `CRC_BAD_CTRL`, 0x110 `CRC_OK_SYNCINFO`, 0x114 `CRC_BAD_SYNCINFO`, 0x118 `CRC_OK_RACH`, 0x11C `CRC_BAD_RACH`, 0x120 `SYNC`, 0x124 `RACH` (Eingänge `cnt_inc[0…9]`), 0x128 `LATE` (verpasste Latch-Punkte), 0x12C `COMMIT_DROP`, 0x130 `RXQ_OVF` (verworfene Pakete), 0x134 `AFIFO_ERR`, 0x138 `TX_SAT`, 0x13C `VIT_QMAX` (8 bit, Maximum von `vit_qlevel`); 32 bit, umlaufend, nur durch `rst` gelöscht **[C3]** Namen bleiben; ab Stufe 2 (C3.17) neue Quellen (`c3_naht.md` §9): 0x110/0x114 am UE Systemblock gültig/ungültig, an der BS 0x110 gesendete Systemblöcke; 0x118/0x11C an der BS Anfrage gültig/ungültig, am UE 0x118 gesendete RA-Bursts; 0x120 angenommene Akquisitionen (BS: RA-Akquisitionen); 0x124 Pakete Typ 12. Bis dahin wie bisher **[C3 Stufe 3]** 0x108 `CRC_OK_CTRL`, 0x10C `CRC_BAD_CTRL` und 0x13C `VIT_QMAX` entfallen (lesen 0) |
| 0x110–0x138 | `CNT_*` | RO | Fortsetzung der Zeile davor (0x110 `CRC_OK_SYNCINFO` … 0x138 `TX_SAT`) |
| 0x140 | `STAT_LCLK_HZ` | RO | `l_clk`-Flanken je 2^20 `clk`-Takte |
| 0x144 | `STAT_STROBE` | RO | `[7:0]` `adc_valid`-Periode, `[15:8]` `dac_valid`-Periode, `[17:16]` Phase |
| 0x148 | `SYNC_CFO_ROH` | RO | **[C3]** s32 Frequenzwort `sy_cfo` der letzten Akquisition von `hnap_sync`, auch einer von `ng_slotctl` verworfenen (`SYNC_CFO` trägt nur angenommene); Reset 0. Eingang `sync_cfo_roh`, bis Stufe 2 fest 0. Zum Vergleich mit `NG_KTX` beim Fehlstart (`c3_naht.md` §9) |
| 0x14C | `NG_KTX_CFG` | RW | **[C4]** `[0] mitteln`, `[1] ktx_bs`, `[2] pu_mitte`, `[5:4] sh_max`, `[11:8] tau_sprung` (Achtel, 0 = aus); Reset `0x0000_0020`, Schreibmaske `0x0000_0F37`; Ausgang `ng_ktx_cfg[11:0]`; wirkt mit dem nächsten Auftrag |
| 0x150 | `NG_CFG` | RW | **[NG]** `[3:0] bc_stufe` (Stufe der DL-Broadcast-Schlitze am UE), `[8] win_en` (Fenster W1 an den IFFT-Symbolen), `[9] txlp_en` (Sendetiefpass G33; 0 reicht durch); Reset 0 = Altverhalten für die alten Vektoren; Pflichtschritt der Software wie `RATE_SHIFT`: Betriebswert `0x302` (bc_stufe 2 = Stufe von MAC-Index 0, W1 und G33 an) vor `rx_enable`/`tx_enable`, zurückgelesen **[C1]** `[4] sw_en` (neues Steuerprotokoll; 0 = Stand M2), `[5] harq_en` und `[6] ton_en` (in C1 nur gespeichert, ohne Wirkung); das neue Programm `hnap_ng` setzt zusätzlich Bit 4 (`0x312`; `bc_stufe` wirkt dann nicht mehr), `hnap_pl` schreibt weiter den Wert oben **[C2]** `harq_en` (Wiederholung mit Soft-Kombination) und `ton_en` (Tonsymbole T1/T2) wirken, je nur zusammen mit `sw_en` und unabhängig voneinander; wie `sw_en` nur bei `CTRL.tb_run` = 0 ändern. `hnap_ng` mit HARQ und Tönen schreibt `0x372`, auf einem Bitstrom ohne `FEATURES[8]` weiter `0x312` **[C3]** `sw_en` bleibt beschreibbar, wirkt ab Stufe 2 (C3.17) aber nicht mehr (der Kern legt 1 an); die Software schreibt weiter `0x372` |
| 0x154 | `NG_SYNC` | RW | **[C3]** Vorgaben der Synchronisation für `ng_slotctl` (`c3_naht.md` §3.3, §3.4): `[4:0] halt` (so viele Rahmen ohne angenommene Akquisition hält das UE die Epoche, Freilauf; 0 = Verlust beim ersten verfehlten Rahmen), `[13:8] fenster` (eine Akquisition der Neusuche gilt nur ± `fenster` Abtastwerte um die erwartete Lage), `[16] ra_vorw` (BS: Anfrage mit Vorwissen „Ablage 0“ dekodieren), `[31] neu` (1 schreiben gibt den Puls `ng_sync_neu`: das UE verwirft die Epoche und sucht frei neu; braucht `WSTRB[3]`, liest 0). Reset `0x0001_0410` (halt 16, fenster 4, ra_vorw 1; Vorgaben bis zur Messung C3.2). Schreibmaske `0x8001_3F1F`, Lesemaske `0x0001_3F1F`; Ausgang `ng_sync[11:0]` = `{ra_vorw, fenster, halt}`. Wirkt ab Stufe 2 |
| 0x158 | `SYNC_ST` | RO | **[C3]** Zustand von `ng_slotctl`: `[4:0] frei` (Rahmen seit der letzten angenommenen Akquisition, hält bei 31), `[7:5] zustand` (UE: 0 Ruhe, 1 Suche, 2 folgt, 3 Neusuche; BS: 4 läuft, 5 RA-Suche), `[15:8] dt` (s8: Lage der letzten angenommenen Akquisition einer Neusuche gegen die Soll-Epoche), `[23:16] dt_abgel` (s8, gesättigt: der letzten verworfenen; BS: `rach_timing` außerhalb −16…+64), `[26:24] letzte` (letzte Neusuche: 001 angenommen, 010 verworfen, 100 keine Akquisition); Reset 0. Eingang `sync_st[26:0]` in derselben Lage, bis Stufe 2 fest 0 |
| 0x15C | `CNT_SYNC_FREI` | RO | **[C3]** Rahmen ohne angenommene Akquisition (`cnt_sy[0]`); wie alle Zähler 32 bit, umlaufend, nur durch `rst` gelöscht; Eingänge `cnt_sy[0…4]` für 0x15C…0x16C, bis Stufe 2 fest 0. 0x170…0x17C bleiben für C4 frei |
| 0x160 | `CNT_SYNC_ABGEL` | RO | **[C3]** Akquisition verworfen (`cnt_sy[1]`; UE: außerhalb `fenster`, BS: `rach_timing` außerhalb −16…+64) |
| 0x164 | `CNT_SYNC_VERLUST` | RO | **[C3]** Verlust der Synchronisation nach dem Freilauf (`cnt_sy[2]`, `frei` > `halt`) |
| 0x168 | `CNT_SYNC_DET` | RO | **[C3]** SEEK-Detektion von `hnap_sync` (`cnt_sy[3]`, Ereignis mit `sy_ev_kind` = 1) |
| 0x16C | `CNT_SYNC_S1FEHL` | RO | **[C3]** S1-Reihe ohne Akquisition (`cnt_sy[4]`, `sy_ev_reset`) |
| 0x170 | `NG_TA` | RW | **[C4]** UE: `[15:0] soll` (u16 = 13.3, Zeitvorhalt in 1/8 Abtastwert, Ausgang `ng_ta_soll`), `[31:16] ist` (nur lesen, Eingang `ng_ta_ist`); Schreiben von `TIMING_ADVANCE` setzt `soll` = `{ta, 3'd0}` |
| 0x174 | `NG_PEGEL` | RW | **[C4]** UE: `[6:0] soll` (Dämpfung in 0,25 dB, Ausgang `ng_pegel_soll`), `[22:16] ist` (nur lesen, Eingang `ng_pegel_ist`); 0x178 `NG_FREQ` ist reserviert und liest 0 |
| 0x17C | `NG_STELL_AB` | RW | **[C4]** UE: `[2:0] sf`, `[18:3] frame`, `[30] wirksam` (nur lesen, Eingang `stell_wirksam`), `[31] scharf` (die PL löscht es bei der Übernahme, Puls `stell_done`, und beim Schreiben von `TIMING_ADVANCE`); Schreiben gibt den Puls `ng_stell_wr`; Ausgang `ng_stell_ab[19:0]` = `{scharf, frame, sf}`; Schreibmaske `0x8007_FFFF` |
| 0x180 | `CNT_SW_TREFFER` | RO | **[C1]** UE: gültige Steuerworte (Treffer in den Paketen Typ 10); wie alle Zähler 32 bit, umlaufend, nur durch `rst` gelöscht; Eingänge `cnt_ng[0…5]` für 0x180…0x194 |
| 0x184 | `CNT_SW_LEER` | RO | **[C1]** UE: Steuerbereich ausgewertet, kein Treffer |
| 0x188 | `CNT_VERLOREN_FENSTER` | RO | **[C1]** Schlitz oder Steuerbereich verloren: ein Fenster stand beim Laden nicht mehr im Ringpuffer |
| 0x18C | `CNT_VERLOREN_STAU` | RO | **[C1]** verloren: Rückstau vor dem Entzerrer |
| 0x190 | `CNT_VERLOREN_AUFTRAG` | RO | **[C1]** verloren: Schlitzauftrag verfallen oder abgelehnt |
| 0x194 | `CNT_VERLOREN_DEKODER` | RO | **[C1]** verloren: Dekodierauftrag abgelehnt oder Bank nicht freigegeben (alle vier bisher nur als `ERR_STATUS.budget` sichtbar) |
| 0x198 | `CNT_TON` | RO | **[C2]** BS: je erkanntem Ton, UE: je gesendetem Ton (Eingang `cnt_ng[6]` = `cnt_ton` ODER `cnt_ton_tx`); in C1 las die Adresse 0 |
| 0x19C | `CNT_HARQ_KOMB` | RO | **[C2]** Dekodieraufträge mit `job_neu` = 0, also kombinierte Sendungen (Eingang `cnt_ng[7]` = `cnt_komb` von `ng_rx_ctl`); in C1 las die Adresse 0 |
| 0x1A0 / 0x1A4 | `RX_DESC0_LO` / `_HI` | RW | **[C1]** BS, Parität 0: je UL-Schlitz s 16 bit `{stufe[3:0], rv[1:0], neu, platz[2:0], nutzer[5:0]}`, Schlitz 0 und 1 in `_LO`, 2 und 3 in `_HI`, der gerade Schlitz unten: `[5:0] nutzer0`, `[8:6] platz0`, `[9] neu0`, `[11:10] rv0`, `[15:12] stufe0`, `[21:16] nutzer1`, `[31:28] stufe1`, in `_HI` ebenso `[15:12] stufe2`, `[31:28] stufe3`. Stufe 15 = kein Empfang; Reset `0xF000F000`. `rv` wirkt an der BS schon seit C1 (Decoder und W1.rv, `ng/fpga/c1_naht.md` §6.2). Ersetzt bei `sw_en` = 1 die UL-Nibbles in `ASSIGNp` und `USERTAB.ul_stufe` **[C2]** `neu` und `platz` wirken mit `harq_en` = 1 (Dekodierauftrag `dj_neu`/`dj_platz`; sonst neu 1, Platz 0); `rv` = die RV selbst, (0, 2, 3, 1)[RV-Index des Worts]; `neu` = 1 bei der Erstsendung und bei jedem Neuanfang des Platzes |
| 0x1A8 / 0x1AC | `RX_DESC1_LO` / `_HI` | RW | **[C1]** Parität 1 |
| 0x1B0 / 0x1B4 | `SW_TAB0` / `1` | RW | **[C1]** BS: Steuerworte der Parität: Eintrag k = 0…2 mit `[2:0] kand0`, `[3] valid0`, `[6:4] kand1`, `[7] valid1`, `[10:8] kand2`, `[11] valid2`; `[22:16] ring_l` = Ringlänge L in Bit (72). `kand`: 0 SE0, 1 SE1, 2 SE2, 3 SE0+SE1, 4 SE0+SE1+SE2. Der Ring steht im TXMEM (§8.1); die PL löscht `valid` beim Latch und bei einem verworfenen `COMMIT` **[C3]** `ring_l` = 108 (T3), bleibt 7 bit. `[12] sb_valid` (Systemblock senden; wirkt nur im gelatchten `SW_TAB` von SF0, ohne `sb_valid` bleiben DL-SF0/49…58 leer, auch die Referenz; die PL löscht es wie `valid`), `[31:24] sb_l` (Ringlänge des Systemblocks, 192; im Rückfall T2 128). Schreibmaske `0xFF7F_1FFF`. Rechenbeispiel: ein AL3-Wort in Eintrag 0 mit Systemblock = `0xC06C100C`, ohne Systemblock `0x006C000C` |
| 0x1B8 / 0x1BC | `NG_MITTEL_LO` / `_HI` | RW | **[C4]** BS: `[31:0] mittel`, Bit u = Kanalmittelung für Nutzer u (LO 0…31, HI 32…63); Ausgang `ng_mittel[63:0]` |
| 0x1C0 | `RX_SOND` | RW | **[C4]** BS: Sondierung je Parität p ein Byte: `[5:0] nutzer0`, `[7] valid0`, `[13:8] nutzer1`, `[15] valid1`; Latch mit `lat_mask[4]` nach `lat_sond<p>` = `{valid, nutzer}` (ohne `pending` 0); `valid` löscht die PL beim Latch und bei verworfenem `COMMIT[p]`; Schreibmaske `0x0000_BFBF` |
| 0x1E0 | `UE_TON` | RW | **[C2]** UE (wirkt mit `ton_en`): `[0] sr` (Anforderung senden; das PL löscht es, sobald sie in ein Tonsymbol aufgenommen ist, Puls `ue_sr_done`; ein Schreibzugriff im selben Takt gewinnt für die Bytes, die er schreibt), `[1] sr_t1` (SR auch in T1 ohne Quittungsgelegenheit erlaubt), `[5:4] qart` (Quittungsart: 0 E einzeln in T2, 1 B gebündelt in T2, 2 F früh in T1, 3 aus), `[13:8] srton` (eigener SR-Ton 8…43, 0 = keiner); nur lesen: `[23:16] t2_q` (Quittungstöne 0…7 des zuletzt ausgewerteten T2), `[24] t2_sr`, `[28:25] t1_q` (Töne 0…3 des letzten T1), `[29] t1_sr` (je 0 ohne Ton). Schreibmaske `0x0000_3F33`; das PL tastet die Bits 13…0 am Punkt P des Tonsymbols ab (`c2_naht.md` §3.2) |
| 0x1E4 | `NG_UE_ID` | RW | **[C1]** UE: `[15:0] ek` (Kennung), `[16] associated` (1: Steuerworte mit `ek` suchen; 0: mit `0xFFFE`, Anmeldeantwort), `[17] bc` (zusätzlich mit `0xFFFF`, Rundsendung). Bei `sw_en` = 1 wirken `UE_ID.stufe_dl` und `NG_CFG.bc_stufe` nicht mehr **[C3]** `[18] sb_lesen` (Systemblock in DL-SF0/49…58 lesen: Auftrag Form 2, Paket Typ 11; ohne `sb_lesen` verdürbe ein nicht gesendeter Systemblock den Empfangskontext). Maske `0x0007_FFFF`; Beispiel `0x0005_1234` = ek `0x1234`, associated, sb_lesen |
| 0x1E8 | `NG_KTX` | RW | **[C1]** UE: s32 Δθ des Empfangskontexts (wie W2 der Pakete; der Speicher liegt in `ng_rx_chain`, die PL schreibt ihn nach jedem Schlitz und Steuerbereich fort); gültig bei `NG_KTX_ST.n` ≥ 1. Schreiben setzt Δθ und n = 1 |
| 0x1EC | `NG_KTX_ST` | RW | **[C1]** `[3:0] n` (nur lesen: Zählerstand des Kontexts, 0 = kein Vorwissen), `[8] clr` (1 schreiben setzt n = 0, braucht `WSTRB[1]`, liest 0) |
| 0x1F0 | `NG_TON` | RW | **[C2]** BS: Schwellen der Tonerkennung `ng_ton_det` (`ng/sim/ton_fest.py` E-T9): `[7:0] c16` (absolute Schwelle c in 1/16, Werte ≥ 64), `[15:8] xn` (gegen die Nachbarträger), `[23:16] xm` (gegen den stärksten Ton), je in 0,5 dB, 255 = Kriterium aus; Reset `0x003C_2480` (c16 128 = 8,0, xn 36 = 18 dB, xm 60 = 30 dB; Vorgabe nach der Messung C2.2); übernommen mit dem Ereignis des Tonsymbols |
| 0x1F4 | `NG_HARQ` | RW | **[C2]** UE: Merker je DL-Prozess p (Bit p) in `ng_rx_ctl`, nur lesen: `[7:0] ndi` (NDI der laufenden Sendung), `[15:8] bekannt` (Prozess seit dem Rücksetzen gesehen), `[23:16] gilt` (Pufferplatz p trägt den laufenden Block); BS liest 0. `[31] clr`: 1 schreiben (braucht `WSTRB[3]`) macht alle Prozesse unbekannt, liest 0 – nach jeder Anmeldung (`c2_naht.md` §10 H2) |

**[Stufe 1] Festlegungen zur Registertabelle** (AP-31; maschinenlesbar `rtl/hnap_regs.yaml`, C-Header
`sw/hnap_regs.h`): Die Interruptquelle `RXQ_NE` ist eine **Pegelquelle** (`RXQ_LEVEL != 0`) – das Bit lässt sich erst
löschen, wenn die RXQ leer ist; alle anderen Quellen sind Ein-Takt-Pulse. `ERR` pulst bei jedem neu gesetzten
`ERR_STATUS`-Bit, `LATE` zusammen mit `late_commit` (ein verspätetes COMMIT setzt beide), `FEC_DONE` mit der steigenden
Flanke von `fec_done`. Bei W1C- und WO-Registern gelten nicht geschriebene Bytes als 0; `FEC_JOB.start` braucht
`WSTRB[2]` und liest 0. `ROLE` ist bei `CTRL.tb_run = 1` nicht schreibbar (kein Fehlerbit). `VERSION` und `FEATURES`
sind Parameter von `hnap_axil_regs` (Vorgabe `0x0001_0000` bzw. 0), `hnap_top` setzt sie. **[NG]** Parameter von
`ng_axil_regs` mit Vorgabe `0x0002_0000` bzw. 0 (so in `ng/rtl/ng_regs.yaml`); `ng_top` setzt sie. **[C1]** Vorgabe
von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0003_0000` (minor + 1 je Meilenstein der Stufe C).
**[C2]** Vorgabe von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0004_0000`. `UE_TON.sr` löscht das PL
mit dem Puls `ue_sr_done`; ein Schreibzugriff im selben Takt gewinnt nur für die Bytes, die er schreibt (ohne
`WSTRB[0]` bleibt die Löschung). `NG_HARQ.clr` braucht `WSTRB[3]`. `CNT_TON` und `CNT_HARQ_KOMB` zählen wie alle
Zähler 32 bit umlaufend und werden nur durch `rst` gelöscht.
**[C3]** Vorgabe von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0005_0000`. `NG_SYNC.neu` braucht
`WSTRB[3]` (wie `NG_HARQ.clr`), der Puls `ng_sync_neu` kommt einen Takt nach dem Schreibzugriff. `SW_TABp.sb_valid`
löscht die PL bei jedem Latch mit `lat_mask[4]` und bei einem verworfenen `COMMIT[p]` wie `valid` (Hardware vor
Software im selben Takt); dass es nur in SF0 wirkt, entscheidet der Sender. Die neuen Eingänge `sync_st`,
`sync_cfo_roh`, `cnt_sy` des Registerblocks liegen bis Stufe 2 (C3.17) im Kern fest auf 0, die Ausgänge `ng_sync`,
`ng_sync_neu` dürfen bis dahin offen bleiben.
`STATUS` liest nach Reset
`0x20` (`rxq_empty`). `ERR_STATUS`-Quellen: `err_in[7:2]` = `afifo_rx_ovf`, `afifo_tx_unf`, `tx_sat`, `ring_ovr`,
`lclk_stopped`, `budget` (u. a. `err_ovr` der Ratenwandler), dazu `rxq_ovf` und `late_commit` aus der Naht selbst.

**[Stufe 4] Ist-Stand der Register im Zusammenbau** (AP-40, AP-28, AP-27, AP-50; `rtl/hnap_regs.yaml` und
`hnap_axil_regs` sind seit Stufe 1 unverändert, `tb/ap31` prüft diese Tabelle weiter gegen die YAML-Datei;
**[Korrektur]** Prüfumfang §6.2 Zeile `hnap_axil_regs`, Prüfbefund D10):

- **`VERSION`** = `0x0001_0040` (Parameter von `hnap_top`), **`FEATURES`** = `0x1F` (TX, RX, FEC-Job, Ringe, Loop) bei
  `HNAP_DBG = 1`, `0x03` bei `HNAP_DBG = 0`; das TRACE-Bit bleibt 0 (keine Abgriffe). **[NG]** Soll für `ng_top`:
  `VERSION` = `0x0002_0000`, `FEATURES` = `0x3F` bei `HNAP_DBG = 1`, `0x23` bei `HNAP_DBG = 0` (Bit 5 NG immer 1,
  TRACE jetzt Bit 6 und weiter 0). Die NG-Software (`sw/pl_common.c`) bricht ab, wenn `FEATURES[5]` = 0 oder
  `VERSION[31:16]` < `0x0002` ist – ein HNAP-Bitstrom (`0x1F`/`0x0001_0040`) wird so erkannt, bevor ein Register
  geschrieben wird.
- **`SYNC_THR`** (§17 W3, entschieden in AP-40): Registerformat unverändert (quadriert u16.6). `hnap_core` bildet je
  Feld die lineare Schwelle u21.16 = `floor(sqrt(v · 2^26))` (serielle Wurzel, 21 Takte nach jeder Registeränderung,
  bis dahin gilt der alte Wert) – **außer** den Resetcodes 32 113 bzw. 23 593: sie stehen für 22,4² bzw. 19,2² und
  ergeben exakt die Model-Konstanten 1 468 006 und 1 258 291 (ohne Sonderfall wären es 1 468 014 / 1 258 292).
  Vorschlag für eine spätere Formatänderung (offen, §16.2): lineares Format, dann entfällt der Sonderfall.
- **`RATE_SHIFT`** (§17 W7, entschieden): Reset bleibt 0; Pflichtschritt der Software ist `0x0E0D` vor
  `rf_enable`/`rx_enable`/`tx_enable` (so in `sw/pl_common.c`, geprüft in AP-50 K10).
- **[NG] `NG_CFG`** (`einbau_plan.md` §5 Nr. 10): Reset 0 (W1 und G33 aus, Broadcast-Stufe 0) – dieselbe Falle wie
  `RATE_SHIFT`. Pflichtschritt in `pl_init_common` direkt nach `RATE_SHIFT`: `0x302` schreiben und zurücklesen
  (Abbruch bei Abweichung); `bc_stufe` ist die Stufe von MAC-Index 0 aus der Index-Tafel in `sw/pl_tbs.c`, damit
  BS (sendet Broadcast mit Index 0) und UE (empfängt mit `bc_stufe`) nicht auseinanderlaufen. `hnapctl status` zeigt
  `NG_CFG` mit seinen Feldern.
- **[C1] `VERSION`/`FEATURES`** (`einbau_plan_c.md` §3): Soll für `ng_top` ab C1 `0x0003_0000` und `FEATURES` =
  `0xBF` bei `HNAP_DBG = 1`, `0xA3` bei `HNAP_DBG = 0` (Bit 7 immer 1). `hnap_ng` startet nur mit `FEATURES[7]` = 1
  und `VERSION[31:16]` ≥ 3; `hnap_pl` vom Stand M2 läuft auf demselben Bitstrom mit `sw_en` = 0 weiter.
- **[C1] Wer schreibt was** (bei `sw_en` = 1): die BS je Unterrahmen Ringe (TXMEM), `SW_TABp`, `RX_DESCp_LO/_HI`,
  Daten, `TX_DESCp`, dann `COMMIT[p]`; `ASSIGNp` und `USERTAB` bleiben 0. Das UE einmal `NG_UE_ID`, je Unterrahmen
  nach `IRQ_STATUS[2]` Daten, `TX_DESCp`, `COMMIT[p]`; `UE_ID` und `UE_ULCTRL` bleiben unbenutzt. `UE_DLCTRL` zeigt
  bei `sw_en` = 1 in der alten Form, was der Steuerwort-Empfang gefunden hat: `[7:0]` Art je DL-Schlitz (0 nichts,
  1 mit der eigenen Kennung, 2 mit `0xFFFF`/`0xFFFE`), `[11:8]` UL-Schlitze, `[13:12]` 0, `[16]` 1, `[26:24]` sf.
  `NG_KTX` liest die Software einmal je Rahmen für die LO-Nachstimmung (statt `SYNC_CFO`).
- **[C2] `VERSION`/`FEATURES`** (`c2_naht.md` §1 Nr. 4): Soll für `ng_top` ab C2 `0x0004_0000` und `FEATURES` =
  `0x1BF` bei `HNAP_DBG = 1`, `0x1A3` bei `HNAP_DBG = 0` (Bit 8 immer 1). `hnap_ng` schaltet HARQ und Töne nur mit
  `FEATURES[8]` = 1 und `VERSION[31:16]` ≥ 4 ein, sonst läuft es wie C1 (`harq_en` = `ton_en` = 0, `symtab_ng2`)
  und meldet es.
- **[C2] Wer schreibt was** (bei `sw_en` = 1 und `harq_en`/`ton_en`): beim Start `NG_CFG` (`0x372` mit beiden),
  `symtab_ng3` bei `ton_en`, an der BS `NG_TON` mit den Vorgaben – alles vor `CTRL`. Die BS je Unterrahmen wie C1,
  dazu `RX_DESCp` mit `rv`/`neu`/`platz` und `TX_DESCp` mit `rv`; den Block einer Wiederholung schreibt sie neu ins
  TXMEM (der Sender hält nichts). Das UE schreibt `UE_TON` nur bei einer Änderung (und `sr` je Anforderung neu),
  `NG_HARQ.clr` nach jeder Anmeldung und nach dem Rücksetzen der MAC, `TX_DESCp` mit `rv`; einmal je Lauf liest es
  `UE_TON` für die Statistik (dann stehen T1 und T2 des UL-Unterrahmens K−1 beide an). Tonpakete (Typ 8) melden
  sich über `RXQ_NE` bzw. werden beim `SF_TICK` gelesen; `IRQ_STATUS` bleibt unverändert.
- **[C3] `VERSION`/`FEATURES`** (`c3_naht.md` §0 Nr. 5, §8): Soll für `ng_top` ab C3 (Stufe 1 und 2) `0x0005_0000` und
  `FEATURES` = `0x5BF` bei `HNAP_DBG = 1`, `0x5A3` bei `HNAP_DBG = 0` (Bit 10 immer 1); mit Stufe 3 (C3.19) werden
  Bit 5 und Bit 2 zu 0: `0x59B` bzw. `0x583`. `hnap_ng` ab C3 startet nur mit `FEATURES[10]` = 1 und
  `VERSION[31:16]` ≥ 5; sonst bricht es ohne Schreibzugriff ab und verweist auf Bitstrom und Programme des Stands C2.
- **[C3] Wer schreibt was** (`c3_naht.md` §12): beim Start wie C2, dazu `NG_SYNC` (beide Rollen) und am UE
  `NG_UE_ID` mit `sb_lesen` – alles vor `CTRL`. Die BS schreibt im Plan für SF0 (K mod 8 = 0) den Ring des
  Systemblocks (6 Worte ab TXMEM-Offset `0x5C0`) und setzt in `SW_TAB0` `sb_valid` und `sb_l` = 192; `ring_l` ist
  108. Das UE schreibt für den RA-Burst erst den Ring der Anfrage (TXMEM-Offset `0x7C0`), dann `UE_RACH` =
  `0x0001_0066`, nur bei gelöschtem Bit 16. `NG_SYNC.neu` schreibt die Andockschicht des UE nach 24 Steuerbereichen
  ohne Signal (einmal je Verlust). Die Sekundenzeile liest `SYNC_ST`, `SYNC_CFO_ROH` und die Zähler 0x15C…0x16C.
  Bis Stufe 2 (C3.17) liefern `SYNC_ST`, `SYNC_CFO_ROH` und `CNT_SYNC_*` 0; `NG_SYNC` wirkt erst mit `ng_slotctl`,
  `sb_lesen` und `sb_valid` erst mit Einträgen der Art 2 in der Symboltafel (`symtab_ng4`).
- **`ERR_STATUS`-Quellen** (`err_in[7:2]`): 2 RX-FIFO-Überlauf, 3 TX-FIFO-Fehler (Unterlauf, verspätetes oder
  fehlendes Wort an der DAC-Seite **oder** Überlauf an der Schreibseite), 4 Sättigung der Sendekette oder von
  `hnap_rate_tx`, 5 `hnap_dbg.err_ring_ovr`, 6 `lclk_stopped`, 7 Budget von Sendekette, Empfangskette, `hnap_dbg`
  und `err_ovr` beider Ratenwandler. Ein eigenes Bit für TX-FIFO-Überlauf und eines für die Sättigung des
  RX-Ratenwandlers gibt es nicht (§16.2).
- **`STATUS.synced`/IRQ `SYNC_LOSS`/`SYNC_GAIN`:** Regel aus §6.5 [Stufe 4] (AP-27 A7); `CNT_SYNC` zählt jede
  Akquisition (UE: DL-Sync, BS: RA-Präambel), `CNT_RACH` jeden gemeldeten Association Request.
- **`UE_ID.associated`** wirkt auf die DLCTRL-Auswertung der PL: bei 0 gilt Nutzernummer 1 (AP-40 F1). **`UE_ID.mcs_dl`**
  ist ein Register und genügt (die Referenz-MAC führt eine DL-MCS je Nutzer, AP-50 F13); es wird beim ersten Symbol
  eines Slots abgetastet. **[NG]** An seine Stelle tritt `UE_ID.stufe_dl` (4 bit); die Software schreibt dort, in
  `USERTAB.ul_stufe` und in `TX_DESC.stufe` die Stufe, nicht den MAC-Index: Index 0 → Stufe 2, 1 → 0, 2 → 1,
  n ≥ 3 → n (`sw/pl_tbs.c`, `einbau_plan.md` §1.7).
- **`CTX_CMD`** „binden“ wirkt nur nach Freigabe durch `hnap_slotctl_bs` (§6.5 [Stufe 4]); „löschen“ und „Suchkontext
  verwerfen“ wirken immer. Nach jedem Befehl wartet die Software auf `USERTAB.ctx_valid` (128 Takte je Befehl).
  `COMPAT[3]` (`rach_drop_k68`) wirkt in der BS-Rolle.
- **[Korrektur]** **`COMPAT` (Prüfbefund D5):** wirksam sind nur Bit 0 `last_cell_erasure` (`rtl/hnap_rx_chain.v:620`),
  Bit 1 `tx_wrap` und Bit 4 `ptt_gap` (`rtl/hnap_core.v:359`), Bit 3 `rach_drop_k68` und Bit 5 `nco_extra_step`
  (`rtl/hnap_rx_chain.v:465,514`). Bit 2 `ue_no_clear` ist bewusst nicht umgesetzt (§6.4 [Stufe 4], §17 W12),
  Bit 8 `dl_blank_idle` (v2) ist nicht umgesetzt. Für Bit 2 und Bit 8 gibt es keinen Verbraucher: `hnap_core.v`
  reicht nur Bit 1 und 4 an `hnap_tx_top` (Verwendungen von `compat` nur in `hnap_core.v:141,206,359,491`), und
  `rtl/hnap_rx_chain.v:654-656` führt `compat[8:6]` und `compat[4:1]` im Lint-Sammelsignal `unused_ok` (§16.2 Nr. 43).
- **`RING_CTRL[3:1]`** Triggerquellen: 1 SYNC_GAIN, 2 SYNC_LOSS, 3 CRC-Fehler einer beliebigen Kanalart, 4 RACH,
  5 DLCTRL, 6 SMP_TICK, 7 sofort. **`TRACE_SEL`** ist ohne Wirkung (keine Abgriffe).
- **`LAT_LOOP`** Definition §6.7 [Stufe 4]. **`STAT_LCLK_HZ`**: Gray-Zähler der `l_clk`-Flanken, Tor 2^20 `clk`
  (Simulation: 85 899 bei 8,192 MHz, 209 715 bei 20 MHz). **`STAT_STROBE`** = `{phase, dac_valid-Periode,
  adc_valid-Periode}` in `l_clk`-Takten, `phase` = `l_clk`-Takte von `adc_valid` bis `dac_valid` mod 4, Übergabe
  alle 256 `adc_valid` (Toggle). `STATUS.lclk_alive` = Flanke innerhalb 256 `clk`; `ERR_STATUS.lclk_stopped` pulst
  beim Ausbleiben.
- Im selben Takt wie ein Epochenbefehl des PL-Sync geht `TB_SET_EPOCH` der Software vor (der PL-Befehl ist verloren,
  die nächste Akquisition setzt ihn neu).

~~ADI-IP-Register, die die Start-Software selbst setzt und zurückliest (D07 §9.4): `dac_data_sel = 2` in `0x79024418` und~~
~~`0x79024458`, RATE = 3 in `0x7902404C`, je ADC-Kanal `0x251`, `r1_mode = 0`, optional DAC-Sync `0x79024044` Bit 0.~~

**[Korrektur]** überholt (AP-51; docs/11 F3, F4, R1): **Einziger Codepfad für die ADI-IP-Register ist `hnapctl adi-setup`**
(`sw/tools/hnap_tools.c`, `docs/abweichungen/ap51.md` §1.1). Es schreibt den am Gerät erprobten TETRA-Satz
(`TV2/docs/spec/07_PS_PL_CONTRACT.md:1967-1979`) wie `tetra_hal_trx_kerne` (`TV2/sw/hal/tetra_hal.c:400-415`): erst
alle 11 Register, dann alle 11 in derselben Reihenfolge zurücklesen und als ganzes Wort vergleichen, ADC-Kern vor
DAC-Kern – RSTN `0x79020040` ← 3, `r1_mode` `0x79020044` ← 0, ADC-Kanäle 0–3 (`0x79020400`, `…0440`, `…0480`,
`…04C0`) ← `0x51` (Format, Vorzeichenerweiterung, Enable, **ohne** IQ-Korrektur; der frühere Wert `0x251` liefert ohne
Koeffizienten Nullen, docs/11 R1), RSTN `0x79024040` ← 3, `r1_mode` `0x79024048` ← 0, RATE `0x7902404C` ← 3,
`dac_data_sel` `0x79024418` und `0x79024458` ← 2. Jede Abweichung wird mit Adresse, Soll und Ist gemeldet (Exit 1, in
`hnap_up.sh` Abbruch 7). DAC-Sync `0x79024044` ← 1 nur mit `adi-setup --dac-sync` und nur ohne Abweichung (Rücklesewert
nur gemeldet). Nie geschrieben: `0x251`, `0x0414`/`0x0454`, `0x4498`/`0x44D8`. `hnapctl adi-dump` liest 16 Adressen
(Messpunkte M2/M2b); `hnapctl gesund` prüft zusätzlich `0x7902005C` Bit 0 und `0x7902405C` Bit 0. Vor jedem Zugriff
gelten das fpga0-Gatter und das ID-Gatter (§9 [Korrektur]). Geprüft gegen Registerattrappen und eine Speicherdatei
(`tb/ap51`); am Gerät offen (§16.1 Nr. 21, 37).

### 8.3 RXQ-Paketformat (PL → PS)

```
W0  [31:24] 0xA5   [23:20] type   [19:16] userid   [15:13] mcs   [12] crc_ok   [11:0] len
W1  [31:16] frame  [15:13] sf     [12:11] slot     [10:8] kind   [7] parity    [6:0] flags
W2  [31:0]  cfo    (s32 Δθ des Kontexts nach dem Slot)
W3  [31:16] timing (s16 Abtastwerte; RACH: rach_timing)   [15:0] SYNC_RSSI_E >> 16 (= E[37:22])
W4… Nutzdaten, ceil(len/4) Worte, Element 0 in [7:0]
```

`type`: 0 DL-Unicast, 1 DL-Broadcast, 2 Sync-Info, 3 DLCTRL, 4 UL-Daten, 5 ULCTRL, 6 Association Request, 7 Sync-Ereignis,
14 TRACE, 15 Überlaufmarke. `kind`: 0 Bytes (inkl. CRC), 1 Softbits, 2 Zellen (`{I[31:16], Q[15:0]}` s16.13), 3 Sync-Metriken,
4 Pilot-Fit. Das erste dekodierte Bit steht im MSB von Byte 0 (D09 §8.2). Bytes werden immer geliefert, auch bei CRC-Fehler.
**[Korrektur]** (Prüfbefund D4) `type` 7 (Sync-Ereignis) ist definiert (`rtl/hnap_regs.yaml:69`, `sw/hnap_regs.h:940`,
`sw/phy_pl.h:43`), wird von der PL aber **nicht erzeugt** (§6.6, §16.2 Nr. 42).

**[Stufe 1]** `len` zählt immer Bytes (Zellen: 4 Bytes je Zelle, niederwertiges Byte zuerst); größtes Paket
`len = 4095` → 1028 Worte. `RXQ_LEVEL` zählt nur Worte vollständiger Pakete. Ein Wort wird nur angenommen, wenn danach
noch 4 Worte frei bleiben; passt ein Wort nicht, wird das ganze Paket verworfen (`ERR_STATUS.rxq_ovf`,
`CNT_RXQ_OVF`). **Überlaufmarke** (4 Worte, an der Stelle des ersten verworfenen Pakets): `W0 = 0xA5F0_0000`
(type 15, len 0), `W1 = 0`, `W2` = W0 des ersten verworfenen Pakets, `W3` = Zahl der bis dahin verworfenen Pakete;
weitere Verluste vor dem nächsten angenommenen Paket erzeugen keine zweite Marke. Das Format steht im RTL nur in
`hnap_rxq_pack` (§6.6).

**[Stufe 4] Paketköpfe im Ist-Stand** (AP-23 §4, AP-27 A4, AP-28 B6): DLCTRL und Sync-Info werden entscrambelt
geliefert; `flags[6]` = Zellen-Unterlauf; `mcs` = 0 bei Steuerkanälen. UE-Pakete: W1 `frame` = Rahmenzähler der
RX-Zeitbasis, W3 `timing` = `rx_offset`. BS-Pakete: Typ 4 (UL-Daten) mit `userid` = Nutzer, `mcs` =
`USERTAB.ul_mcs` zum Slotende, W2 = Δθ des Kontexts nach dem Slot, **W3 = 0** (der Kontext führt weder Timing noch
RSSI); Typ 5 (ULCTRL) `slot` = ULCTRL-Nummer, W3 = 0; Typ 6 (Association Request) `userid` = 0, W2 = Δθ von
Kontext 0, W3 = `{rach_timing[15:0], E[37:22]}` – auch bei **`rach_timing < 0`** gemeldet (die Referenz verwirft
ohne Meldung; die Andockschicht verwirft wie `phy_bs.c:407-412`). Schreib-Arbiter der RXQ: paketweise, Empfangskette
vor TRACE.

**[NG] NG-Datenpakete** (`einbau_plan.md` §1.5, §5 Nr. 9; maschinenlesbar `rxq_ng` in `ng/rtl/ng_regs.yaml`): Die
Datenschlitze (Typ 0 DL-Unicast, 1 DL-Broadcast, 4 UL-Daten) liefert der NG-Empfangspfad (`ng_rxq_pack`) mit eigenem
Kopf `0xA6` und **5** Kopfworten; Steuerkanäle (Typ 2, 3, 5, 6), Überlaufmarke und TRACE bleiben `0xA5` mit 4 Worten.

```
W0  [31:24] 0xA6   [23:20] type   [19:16] userid   [15:12] stufe   [11:0] len
W1  [31:16] frame  [15:13] sf     [12:11] slot     [10:9] rv   [8] crc_ok   [7] parity   [6] syn_ok   [5:0] durchlaeufe
W2  [31:0]  cfo    (s32 Δθ' des Schlitzes)
W3  [31:16] tau    (s16 Zeitlage in 1/8 Abtastwert)   [15:0] E[37:22]
W4  [31:16] sum_yg (Mantisse Σ|Y|² der 22 geraden Träger des REF)   [15:0] sum_yu (Mantisse Σ|Y|² der 22 ungeraden)
W5… Nutzdaten, ceil(len/4) Worte, Element 0 in [7:0]
```

`len` = Bytes inkl. CRC16 (26…433 nach `stufe`), immer geliefert, auch bei CRC-Fehler. `syn_ok` = Syndrom aller
benutzten Zeilen erfüllt (`out_merker` von `ng_ldpc_dec`; heißt nicht „richtig dekodiert“, gültig ist der Block erst
mit `crc_ok`), `durchlaeufe` = LDPC-Durchläufe (`out_its`). **FESTLEGUNG [NG]:** `sum_yg` und `sum_yu` sind
Mantissen mit **gemeinsamem** Exponenten, damit die PS das SNR je Datenzelle ohne Exponent rechnet:
SNR = (`sum_yg` − `sum_yu`)/(2·`sum_yu`) – dieselbe Größe, gegen die R7 die Wiener-Matrix wählt
(`ng/fpga/schlitz_architektur.md:61`; Faktor 2, weil das REF je geradem Träger die doppelte Leistung einer
Datenzelle trägt). `CNT_CRC_OK_DATA`/`CNT_CRC_BAD_DATA` zählen die NG-Datenpakete. Die Software
(`sw/pl_common.c`, `pl_read_pkt`) unterscheidet die Formate am ersten Kopfbyte und führt `stufe`, `rv`, `syn_ok`,
`durchlaeufe`, `tau` und das SNR in ihrer Statistik.

**[C1] Pakete `0xA7`** (`einbau_plan_c.md` §3; maschinenlesbar `rxq_c` in `ng/rtl/ng_regs.yaml`): Bei `sw_en` = 1
liefert der NG-Empfang statt `0xA6` Pakete mit Kopf `0xA7` und **6** Kopfworten; `0xA5` bleibt für Sync-Info, RA,
Überlaufmarke und TRACE. Die Software erkennt die Kopflänge am ersten Kopfbyte (`0xA5` 4, `0xA6` 5, `0xA7` 6 Worte).

```
W0–W4 wie 0xA6 (Feld für Feld), nur W0[31:24] = 0xA7
W5  [31:16] kennung   [15:13] prozess   [12] neu   [11:10] sendungen   [9:7] platz   [6:4] verloren   [2:0] maske
W6… Nutzdaten, ceil(len/4) Worte, Element 0 in [7:0]
```

- **Typ 0, 1, 4 (Datenschlitz):** wie `0xA6`. Typ 0 = Zuteilung mit der eigenen Kennung, Typ 1 = mit `0xFFFF`
  (Rundsendung) oder `0xFFFE` (Anmeldeantwort), Typ 4 = UL an der BS. `kennung` = getroffene Kennung (UE) bzw.
  Nutzerindex 0…63 (BS, W0 `userid` trägt dessen untere 4 bit; am UE ist `userid` 0). `prozess` = HARQ-Prozess des
  Schlitzes aus dem Steuerwort (BS: 0); `neu`, `sendungen`, `platz` sind in C1 fest 1, 0, 0 (ab C2 mit `harq_en` = 1
  die Werte des Dekodierauftrags, [C2] unten).
  `verloren`: 0 gültig, 1 Fenster, 2 Rückstau, 3 Auftrag verfallen, 4 Dekoder. Für jeden angeordneten, aber
  verlorenen Schlitz kommt ein Paket mit `len` = 0, `crc_ok` = `syn_ok` = `durchlaeufe` = 0, W2…W4 = 0 und
  `verloren` ≠ 0 (bei `0xA6` kam keines); `maske` = 0.
- **Typ 10 (Steuerworte, UE):** je Unterrahmen genau ein Paket, bevor `IRQ_STATUS[2]` gesetzt wird. W0: `userid` =
  `stufe` = 0, `len` = 8 × Zahl der Treffer (0…40). Im zweiten Kopfwort: `frame`/`sf` des Steuerbereichs, `slot` =
  `rv` = 0, `crc_ok` = 1 bei mindestens einem Treffer, `parity` = sf[0], `syn_ok` = 0, `durchlaeufe` = Zahl der
  ausgewerteten Kandidaten (0…5). W2…W4 = Messwerte der Steuerreferenz (DL-Symbol 2) in der Form der Datenpakete.
  W5: `kennung` = `NG_UE_ID.ek`, `maske` Bit s = SE s gehört, `verloren` ≠ 0 = Steuerbereich nicht ausgewertet (dann
  `len` = 0, W2…W4 = 0). Je Treffer zwei Nutzworte in der Reihenfolge der Kandidaten: erstes Wort `block[31:0]`,
  zweites `[3:0]` = `block[35:32]`, `[10:8]` = `kand` (wie `SW_TAB`), `[17:16]` = Kennungsart (0 eigene Kennung,
  1 Rundsendung, 2 Anmeldeantwort, 3 Gruppe ab C4). `block[35:16]` = 20 Nutzbit des Steuerworts (Format Z:
  `[35]` R, `[34:31]` Schlitzmaske, `[30:27]` Stufe, `[26:24]` Prozess, `[23:20]` NDI, `[19:18]` RV-Index,
  `[17:16]` F), `block[15:0]` = CRC16 ⊕ Kennung.

**[C2] Pakete `0xA7` mit HARQ und Tönen** (`c2_naht.md` §5.3, §7.5–§7.8; maschinenlesbar `rxq_c` in
`ng/rtl/ng_regs.yaml`):

- **Typ 0, 1, 4 bei `harq_en` = 1:** W1 `rv` = RV des Dekodierauftrags; W5 `neu` = `job_neu` des Decoders,
  `sendungen` = Zahl der vorher auf diesem Platz kombinierten Sendungen (0…3, sättigend), `platz` = Pufferplatz
  (UE: = Prozess; BS: aus `RX_DESC`), `prozess` am UE aus dem Steuerwort, an der BS 0. Ein verlorener Schlitz trägt
  `neu` und `sendungen` so, wie sie der Auftrag gehabt hätte. Mit `harq_en` = 0 wie C1 (`neu` 1, `sendungen` 0,
  `platz` 0).
- **Typ 10, Klasse KTU** (das UE sendet in U2 und T2 und kann keinen Teil des Steuerbereichs hören): `len` = 0,
  W2…W4 = 0, W5 `verloren` = **5** (nicht hörbar), `maske` = 0; bei Klasse KT ist `maske` = 100 (nur SE2).
- **Typ 8 Ton (BS, je Tonsymbol T1/T2 genau eines, Erzeuger `ng_ton_det`):** W0 `userid` = `stufe` = 0, `len` = 52
  (0 bei `verloren` ≠ 0). Im zweiten Kopfwort: `frame`/`sf` = UL-Unterrahmen des Tonsymbols, `slot` = 0 für T1, 1 für
  T2, `rv` = 0, `crc_ok` = mindestens ein Ton erkannt, `parity` = sf[0], `syn_ok` = 0, `durchlaeufe` = Zahl der
  erkannten Töne (0…44). W2 = 0, W3 = `{16'd0, E[37:22]}` des Tonfensters, W4 = 0, W5 = `verloren` (0 oder
  1 = Fenster) sonst 0. Nutzdaten nach `ng/sim/ton_fest.py` E-T10: Byte 0…5 Maske (Bit t mod 8 von Byte t div 8 =
  Ton t erkannt, Bits 44…47 = 0), Byte 6 + t = Pegel des Tons t in 0,5 dB über dem Rauschen je Platz (u8),
  Byte 50, 51 = Rauschbezug (u16, niederwertiges Byte zuerst; 0 = kein Rauschbezug, dann sind Maske und Pegel 0).
- **Pakettypen und Verlustkodes:** `type` 8 = Ton, 10 = Steuerworte; `verloren` 0 gültig, 1 Fenster, 2 Rückstau,
  3 Auftrag verfallen, 4 Dekoder, 5 nicht hörbar (KTU).

**[C3] Pakete `0xA7` Typ 11 und 12** (`c3_naht.md` §0 Nr. 6, §6.1, §10 Nr. 2, 3; maschinenlesbar `rxq_c` in
`ng/rtl/ng_regs.yaml`, im C-Header jetzt als `HNAP_RXQ_C_*`; Erzeuger `ng_sw_rx` über den k-Eingang von
`ng_rxq_pack`; es gibt sie erst mit der Tafel `symtab_ng4`, also ab Stufe 2):

- **Typ 11 Systemblock (UE, je Auftrag Form 2 und je „nicht hörbar“ genau eines):** W0 `userid` = `stufe` = 0,
  `len` = 8 (bei `verloren` ≠ 0: 0). Im zweiten Kopfwort `frame` des Ereignisses, `sf` = `slot` = `rv` = 0, `crc_ok` =
  gültig (die Prüfsumme CRC16 stimmt **und** der Block ist nicht 0, `c3_naht.md` §0 Nr. 20), `parity` = `syn_ok` = 0,
  `durchlaeufe` = 1 (bei `verloren` ≠ 0: `crc_ok` = `durchlaeufe` = 0). W2…W4 = Messwerte der Referenz DL-SF0/49 in
  der Form der Datenpakete (bei `verloren` ≠ 0: 0), W5 = `{ek, 0, verloren, 0}`; `verloren` = 5, wenn das UE dabei U1
  von UL-SF0 sendet. Nutzbyte b = `block[8b+7:8b]`, b = 0…7, auch bei falscher Prüfsumme; `block[63:16]` = 48 Nutzbit
  des Systemblocks (`c3_naht.md` §2.2), `block[15:0]` = CRC16.
- **Typ 12 Anfrage (BS, je RA-Akquisition im Bereich −16…+64 genau eines):** `len` = 5 (bzw. 0), `frame` = Rahmen
  des RA-Fensters, `sf` = 0, `crc_ok` wie Typ 11 mit CRC8; W2 = Frequenzwort und W3 = `{tau, E[37:22]}` der Referenz
  UL-SF0/53 (wie in jedem Paket `0xA7`), W4 = deren Summen, W5[31:16] = `rach_timing` (s16, Abtastwerte; statt
  `kennung`, `w5_ra` in der YAML-Datei), W5[6:4] = `verloren`. Nutzbyte 0…3 = `block[7:0]`…`block[31:24]`, Byte 4 =
  `{0, block[33:32]}`; `block[33:8]` = 24 bit Anmeldekennung und 2 bit Anlass, `block[7:0]` = CRC8.
- **Pakettypen:** `type` 11 = Systemblock, 12 = Anfrage (auch in `rxq.types`: `HNAP_RXQ_TYPE_SB` 11, `HNAP_RXQ_TYPE_RA`
  12); Verlustkodes unverändert.

### 8.4 Sendeprotokoll

- **BS**, Subframe N: nach `SF_TICK` in N−1 schreibt die MAC in die Parität `N % 2` (wie `txdata_f[2]`,
  `H/phy/phy_common.h:65-69`) Kanalbytes, `TX_DESCp`, `ASSIGNp`, dann `COMMIT[p]`. Die PL latcht `LATCH_LEAD` Symbole vor
  Symbol 0 von N und löscht `valid`. Die gelatchten UL-/ULCTRL-Nibbles steuern zugleich den eigenen Empfang.
- **UE**: Deskriptor und Bytes je UL-Slot/ULCTRL; die PL sendet nur, wenn der Deskriptor gültig ist **und** das zuletzt
  dekodierte DLCTRL des passenden Subframes den Slot dieser `userid` zuweist.
  **[Review]** Latch je Slot bzw. ULCTRL-Symbol: `LATCH_LEAD` Symbole plus `PTT.lead` vor dem ersten Sendesymbol. Ist
  die Parität dann nicht committet, bleibt genau dieser Slot leer; `late_commit` wird nur gesetzt, wenn das DLCTRL ihn
  zugewiesen hatte. Die PL löscht `valid` beim Latch – ein Slot wird nie zweimal gesendet (§11 Nr. 18).
- **[Review] Random Access (UE):** die Referenz sendet den RA-Burst in **jedem** Frame, solange die MAC nicht assoziiert
  ist, zählt `rach_try_cnt` je Burst hoch und würfelt `rachuserid = rand() % 16` beim Versuch 0
  (`H/phy/phy_ue.c:463-468,517-533`); die MAC setzt `rach_try_cnt` nach Erfolg auf 0 (`H/mac/mac_ue.c:81`).
  `UE_RACH.send_ra` ist selbstlöschend, die Andockschicht muss es also je Frame neu setzen (beim DLCTRL-Interrupt von
  Subframe 0) und beide Felder selbst führen.

**[Stufe 1] Signale des Sendeprotokolls** (AP-31, AP-16; die Erzeugung der Latch-Punkte ist Aufgabe von
`hnap_tx_ctl`, AP-22):

- **Commit-Fenster je Parität.** Es öffnet an der BS (`role_tx = 0`) beim `sf_tick` für die Parität des **nächsten**
  Subframes (`~tb_tx[16]`), am UE (`role_tx = 1`) beim Puls `ue_dlctrl_stb` für die Parität `ue_dlctrl[24]` (Bit 0
  von `UE_DLCTRL.sf`). Es schließt beim Latch-Punkt mit `lat_last = 1`. Nach `rst` sind beide Fenster zu.
- **`COMMIT[p]`** bei offenem Fenster setzt `pending[p]`. Bei geschlossenem Fenster – oder im selben Takt wie der
  Latch-Punkt dieser Parität – wird es verworfen: `ERR_STATUS.late_commit`, IRQ `LATE`, `CNT_COMMIT_DROP`; zusätzlich
  löscht die PL die `valid`-Bits von `TX_DESCp` (und von `UE_ULCTRL`, wenn dessen `parity = p`). Die gelatchten
  Ausgaben bleiben unverändert. Nicht unterscheidbar ist ein COMMIT, das so spät kommt, dass es in das nächste Fenster
  derselben Parität fällt (zwei Subframes später) – die Andockschicht liest deshalb vor dem COMMIT `SCHED_SNAP`
  erneut (AP-50).
- **Latch-Punkt** = Eingänge `lat_stb`, `lat_par`, `lat_mask[5:0]`, `lat_ucslot`, `lat_last`, `lat_need` von
  `hnap_tx_ctl` (abgeleitet aus `lt_sym_start`/`lt_sf`/`lt_sym` der Zeitbasis und der Symboltabelle). Je Maskenbit
  wird bei `pending[lat_par] = 1` der Schattenwert in ein Ausgangsregister übernommen, sonst 0: `[3:0]`
  Deskriptor-Byte je Slot → `lat_desc0/1[31:0]` (`valid` im Schatten wird gelöscht), `[4]` `ASSIGNp` →
  `lat_assign0/1[39:0]` (`{HI[7:0], LO[31:0]}`), `[5]` `UE_ULCTRL` → `lat_ulctrl[26:0]` (nur wenn dessen
  `parity`/`slot` zu `lat_par`/`lat_ucslot` passen). BS: ein Latch-Punkt je Subframe mit Maske `0x1F` und
  `lat_last = 1`. UE: ein Latch-Punkt je Slot bzw. ULCTRL-Symbol mit `lat_last = 0`, am Ende des Subframes einer mit
  `lat_last = 1` (Maske 0 erlaubt).
- **`lat_need`:** fehlt `pending` und ist `lat_need = 1`, gilt der Latch-Punkt als verpasst (`late_commit`,
  `CNT_LATE`, `COMMIT_STATUS.late`). Die BS setzt es immer, das UE nur, wenn das DLCTRL den Slot zugewiesen hatte.
- Die gelatchten Kopien je Parität bleiben bis zum nächsten Latch-Punkt derselben Parität stehen; der BS-Empfang, der
  34 Symbole nachläuft, liest daraus die UL-Nibbles. `ASSIGNp` wird von der PL nie gelöscht.
- Der Latch-Zeitpunkt am UE ist `lt = tx + LATCH_LEAD·68 + PTT.lead + 1` Abtastwerte Vorlauf (§5.2.1); weitere
  Ausgänge der Naht: `commit_pending[1:0]`, `commit_open[1:0]`.
- **[C1]** Mit dem Maskenbit `[4]` (BS, einmal je Unterrahmen) werden außer `ASSIGNp` auch `SW_TABp` →
  `lat_sw0/1[18:0]` (`{ring_l[6:0], valid2, kand2, valid1, kand1, valid0, kand0}`; `valid0…2` im Schatten werden
  gelöscht, ebenso bei einem verworfenen `COMMIT[p]`) und `{RX_DESCp_HI, RX_DESCp_LO}` → `lat_rxd0/1[63:0]`
  (Schlitz s in `[16s+15:16s]`) übernommen. Ohne `pending` wird `lat_sw` = 0 und `lat_rxd` = „kein Empfang“
  (Stufe 15 in allen vier Schlitzen). `lat_rxd` bleibt bis zum nächsten Latch-Punkt der Parität stehen, der
  BS-Empfang 34 Symbole später liest daraus; `RX_DESCp` wird von der PL nie gelöscht. Am UE öffnet bei `sw_en` = 1
  der Steuerwort-Empfang das Commit-Fenster (ein Puls je Unterrahmen auf `ue_dlctrl_stb` mit `ue_dlctrl` in der
  alten Form, §8.2 [C1]); alles Übrige oben gilt unverändert.
- **[C2]** Latch, Commit-Fenster und Deskriptoren bleiben wie in C1; neu wirken nur Inhalte: `TX_DESCp.rv` (die RV
  der Sendung) und bei `harq_en` = 1 `rv`/`neu`/`platz` von `lat_rxd<p>`. Ein Tonsymbol (Typ 13 in `symtab_ng3`) hat
  keinen Deskriptor und keinen Latch-Punkt: das UE-PL bildet die Maske selbst aus den Prüfsummen der DL-Pakete und
  `UE_TON` (`c2_naht.md` §2.3, §3.2; `UE_TON` am Punkt P abgetastet, die Maske am Punkt B, 68 Abtastwerte vor dem
  Sendebeginn des Tonsymbols), danach pulst `ue_sr_done`, wenn die Anforderung dabei war.
- **[C3]** Latch und Commit-Fenster bleiben; `lat_sw0/1` ist jetzt 28 bit breit: `{sb_l[7:0], sb_valid,
  ring_l[6:0], Einträge[11:0]}` = `SW_TABp` Bits 31…24, 12, 22…16, 11…0 (die Bits 18…0 liegen wie bisher).
  `sb_valid` wird beim Latch und bei einem verworfenen `COMMIT[p]` im Schatten gelöscht wie `valid0…2`; ohne
  `pending` ist `lat_sw` = 0. Rechenbeispiel (`c3_naht.md` §15 Nr. 5): `SW_TAB0` = `0xC06C100C` mit `COMMIT[0]` gibt
  `lat_sw0` = `0x0C0EC00C`, danach liest `SW_TAB0` `0xC06C0004`. Den Systemblock sendet der Sender nur, wenn im
  gelatchten `SW_TAB` von SF0 `sb_valid` steht und `sb_l` ≠ 0 ist (Kodierauftrag kind 7, `c3_naht.md` §7). Die
  Anfrage (UE) hat keinen Latch-Punkt: sie folgt aus `UE_RACH[16]` am S0A-Symbol wie der bisherige RA-Burst.

**[Stufe 4] Random Access in der Andockschicht** (AP-50 F2): `UE_RACH.send_ra` wird beim DLCTRL-Interrupt von
**Subframe 1** gesetzt (nicht Subframe 0, wie oben im [Review]-Absatz), solange `mac_ue_is_associated() = 0`, und
nur, wenn `send_ra` gelesen 0 ist; `rachuserid = rand() % 16` beim Versuch 0, `rach_try_cnt` je Burst + 1. Der
RA-Burst liegt in UL-Subframe 0 = DL-Subframe 1 Symbol 16…19; das erste DLCTRL nach dem Erstsync (S1 in Subframe 0)
ist das von Subframe 1 – nur so geht der erste Burst im selben Frame wie bei der Referenz hinaus. Bei Assoziation
nimmt die Software einen ausstehenden Burst zurück (`UE_RACH = 0`). Reihenfolge je Ereignis: erst RXQ leeren, dann
`SF_TICK` bzw. `DLCTRL`, danach RXQ erneut leeren und `RXQ_NE` löschen (F11). Zeitschutz und Spiegel: §2.3 [Stufe 4].

---

## 9. Linux- und Userspace-Anbindung

- **System:** vorhandenes openwifi-LibreSDR-Abbild (FSBL trägt den PS7-Parametersatz, D07 §6); Bitstrom per FPGA-Manager,
  ~~danach `ad9361`/`cf_axi_adc` neu binden (D07 §7.3)~~. Zweifach-Laden ist empirisch nötig, Ursache **OFFEN** (D07 O11).
  **[Korrektur]** (AP-54; docs/11 F1, F2, R2) Geladen wird in der TETRA-Folge zweimal – vor dem Treiber und nach der ersten
  AD9361-Konfiguration; `ad9361` wird nur gebunden (`insmod`, `spidev` lösen, `ad9361` binden), wenn kein
  `ad9361-phy` existiert; ein gebundener Treiber wird nie gelöst, `cf_axi_adc` wird nicht gebunden. Auf dem
  Abbild laufen TETRA-Dienste; sie werden für HNAP nur angehalten, ein Neustart bringt TETRA zurück (AP-55).
- **DT:** ~~openwifi-Knoten entfernen (`kernel.patch:682-809`),~~ **[Korrektur]** (Grundlage ist das laufende DT, nicht
  `kernel.patch`, siehe unten und `sw/dt/hnap_uio.dtsi:3-6`; zu den openwifi-Knoten §16.1 Nr. 3) ein Knoten `hnap@43c00000`, `compatible = "generic-uio"`,
  `reg = <0x43c00000 0x40000>`, Interrupt SPI 29. Ob `generic-uio` ohne Bootargument bindet: **OFFEN** (D07 O4);
  Rückfall `/dev/mem` + Abfragen von `IRQ_STATUS`. **[Korrektur]** (AP-55; docs/11 R7) Ausgangspunkt ist das **laufende DT**
  des Abbilds (aus `/boot` bzw. `/proc/device-tree`), nicht `kernel.patch` (passt nicht zum Board-Kernel,
  docs/11:266-268); vorher die Bootpartition sichern. Betrieb zuerst mit `-d mem` (`/dev/mem`), UIO erst nach
  stabilem Betrieb (docs/11:889-890). `sw/dt/hnap_uio.dtsi` hat einen neuen Kopf (Zeilen 3–6), der Knoten ist
  unverändert. H0 (`sw/inbetriebnahme/h0_inventur.sh`) liest `CONFIG_UIO`, `CONFIG_UIO_PDRV_GENIRQ`, `CONFIG_TUN`,
  `CONFIG_OF_OVERLAY` am Gerät.
- **Hochlauf `hnap_up.sh`:** ~~Bitstrom laden → Treiber binden → `AD9361_256kSPS.ftr` laden und einschalten → **danach** Rate~~
  ~~2 048 000 (Reihenfolge-Falle, D07 §5.5) → LO, Bandbreite, Gain manuell → ADI-Register setzen/prüfen → `STAT_LCLK_HZ` und~~
  ~~`STAT_STROBE` prüfen → `CTRL.rf_enable` → Programm starten. Jeder Schritt bricht mit Klartext ab.~~
  **[Korrektur]** überholt (AP-54; docs/11 F1, F2, F5, R1–R4, R6, C1–C3; `docs/abweichungen/ap54.md` §1): `sw/hnap_up.sh` ist
  eine POSIX-Shell nach `TV2/deploy/tetra_hochlauf.sh`, Aufruf `hnap_up.sh start -r bs|ue [-b NAME] [-f FTR]
  [--dl-lo HZ] [--ul-lo HZ] [-g RX_DB] [-t TX1_DB] [--vcxo WERT] [--dac-sync] [-d mem|/dev/uioN]` bzw.
  `hnap_up.sh stopp [-d …]`. Folge von `start`: Aufruf und Werte prüfen → Laden #1 (H1: `fpga0/flags`, `firmware`,
  `state = operating`, `hnapctl rd ID` = `0x484e4150`) → Treiber idempotent (H2) → TX1 und TX2 auf −89 dB (H3) →
  M2 (dmesg, `hnapctl adi-dump`) → Konfiguration #1 mit Rücklesen (H4: FIR-Datei und `filter_fir_en` **vor** der Rate
  2 048 000, Reihenfolge-Falle D07 §5.5; LOs ±100 Hz mit Ziffernprüfung; Gain `manual`; RF-Bandbreiten 1 703 632 /
  1 701 126; `ensm_mode fdd`; `calib_mode auto`) → M3 → Laden #2 (H5) → stumm + Konfiguration #2 (H6) → M3, M2b →
  `hnapctl adi-setup [--dac-sync]` (H7) → VCXO-Rahmen nur mit `--vcxo` (H8: DAC5311 über GPIO 1011–1013, Wert << 6,
  MSB zuerst) → `hnapctl gesund 85899 9 3000 100` (H9) → TX1 auf den Betriebspegel (Vorgabe −60 dB), TX2 −89 dB
  (H10) → `hnapctl rf on`. Abbruchkodes 2–10 (2 Aufruf, 3 Laden/ID, 4 Wert/Datei, 5 `insmod`, 6 kein `ad9361-phy`,
  7 Schreiben/Rücklesen/FIR/ADI/`rf on`, 8 VCXO, 9 `/dev/mem` belegt, 10 Gesundheitsgatter); **jeder** Abbruch dämpft
  TX1 und TX2, sofern `ad9361-phy` existiert (ohne Treiber gibt es nichts zu dämpfen; `stumm` schreibt ohne Rücklesen,
  `sw/hnap_up.sh:31-32,108-112`). `stopp` (ExecStop der Einheit) dämpft und schreibt `CTRL ← 0` nur bei `state = operating` und
  richtiger ID. Kein `devmem`, kein `--twice`, kein Lösen eines gebundenen Treibers; `hnap_pl` startet die
  systemd-Einheit, nicht das Skript. Geprüft gegen Attrappen-sysfs unter dash, busybox sh und bash mit
  aufgezeichneter Zugriffsfolge und mit dem echten `hnapctl` (`tb/ap54`, 739 Prüfungen); am Gerät nie gelaufen.
- **Andocken des C-Codes** (Überlagerungs-Build unter `fpga/sw/`, HNAP-Baum unverändert):

| Neu | ersetzt | Inhalt |
|---|---|---|
| `phy_pl_bs.c` | `phy_bs.c` | gleiche Signaturen: `phy_map_dlslot` (Bytes → TXMEM, Deskriptor), `phy_assign_dlctrl_dd/ud/uc`, `phy_map_dlctrl` (`ASSIGNp` + `COMMIT`) (`H/phy/phy_bs.h:78-82`) |
| `phy_pl_ue.c` | `phy_ue.c` | `phy_map_ulslot`, `phy_map_ulctrl`, `phy_ue_set_mcs_dl`, `phy_ue_reset_symbol_allocation` (`H/phy/phy_ue.h:100-105`) |
| `pl_event_loop.c` | RX-/TX-/Slot-Threads (`H/runtime/basestation.c:361-401`, `client.c`) | blockierendes `read()` auf `/dev/uioN`; `SF_TICK` → Scheduler; `RXQ_NE` → `mac_bs_rx_channel` / `mac_ue_rx_channel` / `mac_bs_add_new_ue` + `CTX_CMD`; `DLCTRL` → `mac_ue_set_assignments` |
| `pl_radio.c` | Steuerteil von `pluto.c` | LO/Gain/FIR/Rate über sysfs bzw. libiio, ~~ADI-Register~~, AGC aus `SYNC_RSSI_E`, LO-Nachstimmung aus `SYNC_CFO`. **[Korrektur]** (AP-52) keine ADI-Register mehr (`pl_adi_setup` entfernt, einziger Pfad `hnapctl adi-setup`); die sysfs-Schreibvorgänge laufen im Funkfaden `pl_radio_worker` (SCHED_OTHER); `in_voltage0_gain_control_mode` wird genau einmal geschrieben, TX2 (`out_voltage1_hardwaregain`) nie |

  ~~Einzige nötige MAC-Anpassung (als Patch im Überlagerungs-Build): `ofdmframesync fs` in `user_s` (`H/mac/mac_bs.h:36`) und~~
  ~~in `mac_bs_add_new_ue` (`:102`) wird zum Kontextindex.~~ **[Korrektur]** überholt (Prüfbefund D6): kein Patch nötig – eigenes
  `ofdmframesync_destroy` in `sw/pl_fs_shim.c`, Rückfall-Patch `sw/patch/mac_bs_ctxidx.patch` (§9 [Stufe 4] unten,
  §16.3 Nr. 14, `tb/ap50/RESULT.md` K9). `phy->common->tx_subframe/tx_symbol` (von der MAC gelesen,
  `H/mac/mac_bs.c:517-523`) werden aus `SCHED_SNAP` gespiegelt (§2.3).

  **[Review] Die Naht ist breiter als die Funktionsliste.** MAC und Runtime greifen an folgenden Stellen direkt in
  PHY-Strukturen bzw. die PHY in MAC-Strukturen; die Andockschicht muss jede davon bedienen, sonst läuft die
  „unveränderte“ MAC mit veralteten PL-Registern:

  | Zugriff der Referenz | Beleg | Umsetzung |
  |---|---|---|
  | PHY liest `mac->UE[userid]->ul_mcs` zum Dekodierzeitpunkt; die MAC ändert den Wert ohne PHY-Aufruf | `H/phy/phy_bs.c:323`, `H/mac/mac_bs.c:175-176,465` | `USERTAB` nach jedem Scheduler-Lauf und nach jedem `mac_bs_rx_channel` aus `mac->UE[]` neu schreiben |
  | Nutzer entfernen: `ue_destroy` ruft `ofdmframesync_destroy(ue->fs)` | `H/mac/mac_bs.c:46-55,406-414` | Patch: stattdessen `CTX_CMD` „löschen“ und `USERTAB.valid = 0`. Ob ein eigenes `ofdmframesync_destroy` in der Andockschicht den Patch erspart: **OFFEN** (Link-Reihenfolge ungeprüft). **[Stufe 4]** ja: `sw/pl_fs_shim.c` (eigene Handles → `CTX_CMD` löschen, `USERTAB = 0`; fremde → `dlsym(RTLD_NEXT)`), geprüft mit libliquid dynamisch und statisch; Rückfall-Patch `sw/patch/mac_bs_ctxidx.patch` |
  | MAC schreibt `phy->userid`, `phy->rach_try_cnt`, liest `phy->rachuserid` | `H/mac/mac_ue.c:69,81,90,134` | `PhyUE_s` bleibt als Schattenstruktur erhalten; nach jedem `mac_ue_rx_channel` nach `UE_ID`/`UE_RACH` spiegeln |
  | PHY fragt `mac_ue_is_associated()` je Sendesymbol | `H/phy/phy_ue.c:517` | `UE_ID.associated` nach jedem MAC-Aufruf spiegeln |
  | Runtime liest `mac->timing_advance` | `H/runtime/client.c:208` | nach jedem `mac_ue_rx_channel` nach `TIMING_ADVANCE` schreiben; bei Verbindungsende 0 (`H/mac/mac_ue.c:133,204`) |
  | MAC ruft `get_tbs_size(mac->phy->common, mcs)` | `H/mac/mac_bs.c:546,618`, `H/mac/mac_ue.c:184` | `phy_common.c` bleibt im Build (damit liquid-dsp als Abhängigkeit der PS) oder wird durch eine Konstantentabelle 62/93/125/187/188/282/251 ersetzt. **[Stufe 4]** Konstantentabelle `sw/pl_tbs.c` in **Bit** 496/744/1000/1500/1504/2256/2008, ULCTRL 24 (MCS 3 = 1500 bit = 187,5 Byte; eine Bytetabelle × 8 wäre falsch); liquid nur noch für CRC |
  | Scheduler-Auslösung UE: nach dem DLCTRL, einmal je Subframe | `H/runtime/client.c:136-141` | `DLCTRL`-Interrupt → erst `mac_ue_set_assignments`, dann `mac_ue_run_scheduler` |
  **[Stufe 4] Umsetzung** (AP-50, `docs/abweichungen/ap50.md` §1, §2): Dateien `sw/phy_pl_bs.c`, `phy_pl_ue.c`,
  `pl_common.c`, `pl_event_loop.{c,h}`, `pl_radio.{c,h}`, `phy_pl.h`, `pl_tbs.c`, `pl_fs_shim.c`, `pl_io.h`,
  `pl_io_uio.c` (die einzigen Registerzugriffsfunktionen; UIO, Rückfall `/dev/mem`), `hnap_pl_main.c` (Programm
  `hnap_pl -r bs|ue`), `sw/tools/{hnapctl,iqcap,iqplay}`, `sw/hnap_up.sh`, `sw/dt/hnap_uio.dtsi`. **Die MAC bleibt
  ohne Patch.** `USERTAB` wird nach jedem Scheduler-Lauf, jedem `mac_bs_rx_channel` und jeder Bindung nur bei
  Änderung neu geschrieben (F5); der Empfängerkontext `fs` ist ein Zeiger in einen Pool der Andockschicht
  (Kontextindex = userid, F6); UE-Spiegel `UE_ID`/`TIMING_ADVANCE` nach jedem MAC-Aufruf und bei jedem DLCTRL (F9);
  SYMTAB wird bei jedem Start (`tb_run = 0`) vollständig geschrieben (F10). Geprüft in der Kosimulation `tb/ap50`
  mit `hnap_top` als Gerät und der unveränderten HNAP-MAC (Z1–Z8).
- **[Korrektur]** **Werkzeug `hnapctl`** (AP-51; `sw/tools/hnapctl.c`, `hnap_tools.c`, `docs/abweichungen/ap51.md` §1):
  Aufruf `hnapctl [-d dev] [--force] BEFEHL`, Unterbefehle laut Usage-Text (`sw/tools/hnapctl.c:40-51`): `status`,
  `rd REG`, `wr REG VAL` (Wert geprüft), `check-clk [SOLL] [TOL]`, `rf on|off` (mit Rücklesen von `CTRL` Bit 0), `fec …`,
  neu `adi-setup [--dac-sync]`, `adi-dump`, `gesund [SOLL TOL FRIST_MS RASTER_MS]` (Vorgaben 85 899, 9, 3000, 100).
  Vor jedem Zugriff das fpga0-Gatter (`/sys/class/fpga_manager/fpga0/state` = `operating`, sonst Exit 3; Muster
  `TV2/sw/hal/tetra_hal.c:189-206`), für `adi-setup`, `adi-dump`, `gesund` zusätzlich das ID-Gatter (`0x484E4150`,
  sonst Exit 3 ohne ADI-Zugriff); SLVERR-Schutz §8.1 [Korrektur]. Exit-Kodes 0 in Ordnung, 1 Befund oder
  Gerätefehler, 2 Aufruf, 3 gesperrt. `HNAP_MEM` und `HNAP_WURZEL` sind Prüfhaken, am Board nicht gesetzt.
- **[Korrektur]** **Bau für das Ziel** (AP-53; `docs/abweichungen/ap53.md` §2, §5): `make -C sw arm-static` erzeugt
  `sw/build/arm_static/{hnap_pl,hnapctl,iqcap,iqplay}` statisch für armv7-a (`-march=armv7-a -pthread -static`, wie
  `TV2/sw/Makefile:249`), ungestrippt, mit dem Vitis-gcc `arm-xilinx-linux-gnueabi` 11.2.0, dessen Triplett und Version
  vor jedem Übersetzen geprüft werden (`TV2/toolchain.conf:80-87`); liquid nur mit `crc.c` und `byte_utilities.c`;
  immer die ungepatchte MAC mit `pl_fs_shim.c` (`dlsym(RTLD_NEXT)` liefert statisch NULL, ohne Folge, weil `hnap_pl`
  nur eigene Handles erzeugt). Die bestehenden Ziele von `sw/Makefile` (nativ, `PATCHED=1`, `STATIC_LIQUID=1`,
  dynamischer Kreuzbau) bleiben; der dynamische Kreuzbau ist nur noch die Übersetzungsprüfung von AP-50 K12. Kein
  Probelauf (kein `qemu-arm`), §16.1 Nr. 39.
- **[Korrektur]** **Betrieb über systemd, Übertragung, Checkliste** (AP-55; `docs/abweichungen/ap55.md` §1, §3):
  `sw/deploy/hnap-hochlauf@.service` (`Type=oneshot`, `RemainAfterExit=yes`, `EnvironmentFile=-/etc/hnap/hnap.env`,
  `ExecStart=/root/hnap/hnap_up.sh start -r %i $HNAP_UP_ARGS`, `ExecStop=/root/hnap/hnap_up.sh stopp`) und
  `sw/deploy/hnap-pl@.service` (`Requires`/`After`/`PartOf` auf `hnap-hochlauf@%i`, `ExecStart=/root/hnap/hnap_pl -r %i
  -d mem --no-rf-enable $HNAP_PL_ARGS`, `Restart=no`), beide **ohne `[Install]`**, damit ein Neustart TETRA
  zurückbringt. Übertragung `sw/inbetriebnahme/uebertrage.sh` nach `TV2/deploy/installiere.sh:210-224` (`mkdir -p`,
  `scp` nach `.neu`, sha256 lokal und entfernt, `chmod`, `mv -f`, einmal `daemon-reload`; nie `enable`, `start` oder
  `reboot`; nur Bitstrom mit `result=bit_ok` und gültiger `quellen.sha256`, nur 32-bit-ARM-EABI5-Programme, nur
  `hnap-*.service`). Checkliste `sw/inbetriebnahme/ANLEITUNG.md` (H0–H12, M1–M7), H0 `h0_inventur.sh` (liest nur),
  `messpunkte.sh` (M1–M3, M6). Endet `hnap_pl` mit Kode 0, 1 oder 2, ist der Sender **nicht** gedämpft; das fängt
  nur die Anleitung ab (H11, H12), Automatismen sind offene Entscheidungen (§16.2 Nr. 48).
- **Echtzeit:** ein Ereignis-Thread mit SCHED_FIFO; Fristen 5,8 ms / 7,7 ms statt 531 µs. PREEMPT-RT ist voraussichtlich nicht
  nötig; Nachweis über `CNT_LATE` im Dauerlauf (**OFFEN** bis gemessen). **[Korrektur]** (AP-52; `docs/abweichungen/ap52.md`
  §2, §3) Im SCHED_FIFO-Ereignisfaden läuft kein sysfs-Schreibvorgang mehr: AGC- und LO-Aufträge gehen über eine
  zusammenfassende Warteschlange (Mutex mit PTHREAD_PRIO_INHERIT; der jüngere Auftrag gewinnt; Schreibfolge rxgain,
  txgain, RX-LO, TX-LO) an den Funkfaden `pl_radio_worker` (SCHED_OTHER), so wie TETRA T-RX (SCHED_FIFO) von T-CTL
  trennt (`TV2/docs/spec/13_SW_ARCHITECTURE.md:52,625,841-844`); `gain_control_mode` einmal, TX2 nie
  (`13_SW_ARCHITECTURE.md:2078-2079`). Software-Taktwächter alle 100 ms (§4.3 [Korrektur]). Ohne Gerät nachgewiesen
  in `tb/ap52` (R1a deterministisch über einen Semaphor, R1b mit Wanduhr ohne Echtzeitvorrang, `ulimit -r = 0`).

---

## 10. BS- und UE-Rolle

Ein Bitstrom, ein Kern. Gemeinsam: Ratenwandler, Ringpuffer, NCO, beide FFTs, Sync (UE: DL-Präambel je Frame; BS:
RA-Detektion im Fenster ab `rx_sym` 48 in Subframe 0 mit Kontext 0), Kanalschätzung, Entzerrer, Demapper, Viterbi, Coder,
Mapper. Rollenabhängig:

| Punkt | BS | UE |
|---|---|---|
| Zeitbasis | TX frei, RX = TX − 34 Symbole − Abgleich | RX aus Sync, TX = RX − 34 Symbole + Abgleich + TA (Zählerstände; größerer TA = früher senden, §5.2) |
| Symboltabelle TX / RX | DL / UL | UL / DL |
| Pilot-PN TX | fortlaufend, Reset nur bei S0a; Piloten auch in leeren Slots (D09 §10 Nr. 3, 4) | Reset vor jedem Pilot-Symbol |
| Suchfenster | Subframe 0 ab RX-Symbol 48 | dauernd bis Sync, danach Re-Sync je Frame |
| Kontexte | Suchkontext + bis 14 Nutzer | nur Kontext 0 |
| DLCTRL | erzeugen | dekodieren, auswerten |
| PTT | aus (Dauersender) | aus der UL-Belegung, Bursts verschmolzen |

---

## 11. Umgang mit Referenz-Eigenheiten

| Nr. | Eigenheit (Beleg) | Entscheidung | on-air-wirksam |
|---|---|---|---|
| 1 | Nicht-Standard-CRC mit 32-bit-Register (`L/src/fec/src/crc.c:251-293`) | nachbilden | ja |
| 2 | DLCTRL-Nibble-Lage `slot[i] \| slot[i+1]<<4` (D09 §10 Nr. 6); ARM-Original nicht gemessen (**OFFEN**, D05 §9 Nr. 1) | nachbilden | ja |
| 3 | DL-Datenbereich ein Symbol neben dem Pilotraster, 504 von 512 Plätzen (D09 §10 Nr. 1) | nachbilden; über Symboltabelle auf v2 umstellbar | ja |
| 4 | DL-Pilot-PN frei laufend, UL-Reset je Pilot-Symbol, Piloten in leeren DL-Slots | nachbilden; Symboltabelle / `dl_blank_idle` **[Korrektur]** (D5) `COMPAT.dl_blank_idle` ist im RTL ohne Wirkung (nicht umgesetzt, §16.2 Nr. 43) | ja |
| 5 | Faktor 8196, Abschneiden zur Null (`H/platform/pluto.c:219-220`) | nachbilden; Überlauf → Sättigung, `COMPAT.tx_wrap` für Vergleich | ja (Pegel) |
| 6 | Viterbi-Arithmetik SSE2/NEON (D04 §6.5) | nachbilden | nein |
| 7 | 256-QAM-Nachbartabelle ohne Symbol 0 | nachbilden (ROM aus Dump) | nein |
| 8 | UE löscht `txdata_f` nie; RA-Symbole 49/54 unbeschrieben (D09 §10 Nr. 12, 13) | korrigieren (Nullen); `COMPAT.ue_no_clear` **[Korrektur]** (D5) ohne Wirkung, bewusst nicht umgesetzt (§6.4 [Stufe 4], §16.2 Nr. 43); Vektorvergleich maskiert | nur Störenergie |
| 9 | letzte Zelle je Slot nicht demoduliert (`H/phy/phy_common.c:184`; Ursache des MCS-5-Fehlerbodens, D09 §5.5) **[Stufe 1]** gilt auch für DLCTRL und ULCTRL (Softbits 126–127 bzw. 62–63, vom Dekoder nicht gelesen), nicht für Sync-Info und RACH. In den Basisvektoren stehen die ungeschriebenen Softbits **nicht** durchgehend als 127 (glibc-tcache; entgegen D09 §7.3): Vergleich gegen `REF/vectors` nur an den geschriebenen Positionen, über die volle Länge gegen die `inj_*`-Sätze in `REF/vectors_ext/` | korrigieren; `COMPAT.last_cell_erasure` | nein |
| 10 | PTT-Lücke vor ULCTRL (D09 §10 Nr. 14) | korrigieren; `COMPAT.ptt_gap` | ja (positiv) |
| 11 | RA bei Verzögerung k·68 Abtastwerte geht verloren (D02 §6) | korrigieren; `COMPAT.rach_drop_k68`; Verhalten der MAC damit **OFFEN** **[Stufe 4]** PL meldet und bindet k·68 wie jeden anderen Versatz (AP-28 B5); die MAC-Seite ist nicht simuliert (§16.2) | nein |
| 12 | `nco_crcf_constrain`-Raster/UB (D04 §4.12) | nicht nachbilden; **[Stufe 1]** Folge: bei negativem CFO weicht `R` gegen die Referenz bis 1,66e-3 ab (Schwelle 1e-3), mit dem Model-Vergleichsschalter `cfo_raster` 7,1e-5; Sync-Indizes, EVM, Bytes und Paketfehlerrate sind nicht betroffen | nein |
| 13 | CFO-Regler teilt durch 64 statt 68; keine Phasenextrapolation in pilotlosen Symbolen | nachbilden | nein |
| 14 | kein Timing-Backoff (`ofdmframesync.c:237`) | nachbilden | nein |
| 15 | Division durch 0 bei digitaler Stille | definiert: keine Detektion | nein |
| 16 | NCO-Zusatzschritt in `find_data_start` (D04 §4.8) | Vorgabe „sampleweise“; `COMPAT.nco_extra_step` | nein |
| 17 | BS-Kontext bei Doppel-Assoziation (D02 §6) | Entscheidung in der PS-Schicht (neu binden); **[Stufe 4]** umgesetzt: die Andockschicht bindet den Kontext neu (`CTX_CMD`, AP-50 F6) | nein |
| 18 | **[Review]** UE sendet bei Sync-Verlust die alte UL-Belegung weiter: `ul_symbol_alloc` wird nur vom Scheduler gelöscht (`H/mac/mac_ue.c:209`), der nur nach einem empfangenen DLCTRL läuft (`H/runtime/client.c:136-141`), und `txdata_f` des UE wird nie gelöscht (`H/phy/phy_ue.c:538-545`). Aus dem Code abgeleitet, nicht gemessen | korrigieren: Deskriptor wird beim Latch gelöscht, ohne gültiges DLCTRL wird nicht gesendet | ja (positiv) |
| 19 | **[Review]** Fehlt der Scheduler-Lauf, sendet die BS-Referenz **kein** DLCTRL (nur Piloten, weil `txdata_f` nach dem Senden genullt ist, `H/phy/phy_bs.c:547`); das UE sieht einen CRC-Fehler und setzt alle Zuweisungen auf 0 (`H/phy/phy_ue.c:203-210`) | abweichen: gültiges DLCTRL mit Null-Zuweisungen (§2.3); Wirkung im UE gleich, aber ohne CRC-Fehlermeldung | ja |

---

## 12. Verifikationsstrategie (Kurzfassung; Einzelheiten im Implementierungsplan)

| Ebene | Vergleich | Kriterium |
|---|---|---|
| A | HDL ↔ C-Referenz-Vektoren (`REF/vectors/`, 238 Dateien, D09 §8) für alles Ganzzahlige | bitgenau |
| B | HDL ↔ Festkomma-Golden-Model `model/hnap_fxp/` | bitgenau |
| C | Golden-Model ↔ Float-Referenz (Build „portable“) | I16 ±1 LSB, Softbits ±1 LSB, Sync-Indizes identisch, dekodierte Bytes identisch |

Ebene C ist nötig, weil die Float-Referenz schon zwischen zwei eigenen Builds abweicht: I16 ±1 LSB in 62 von 278 528 Werten,
entzerrte Symbole bis 1,5e-2, Softbits bis 22 LSB, dekodierte Bytes identisch (D09 §9.4). Regeln: selbstprüfende Testbenches
mit Exit-Code (keine Textsuche, D08 §8.9); Kriterien stehen vorab fest und werden nie ans RTL angepasst; drei Werkzeugstufen
iverilog → `verilator --lint-only -Wall` → `xvlog`. Systemschleifen: HDL-TX → C-RX, C-TX → HDL-RX, HDL-BS ↔ HDL-UE mit
Kanalmodell, zuletzt Kosimulation mit dem echten C-MAC.

---

## 13. Entscheidungstabelle mit verworfenen Alternativen

| Nr. | Thema | Entscheidung | Verworfen | Grund |
|---|---|---|---|---|
| E1 | Referenzstand | HNAP `master` 8c70b68 = v1.0.0, liquid a255462, libfec b870f83 | v2.0.0-rc1/`develop` | nur dafür existieren bitgenaue Vektoren (D09); v2 ist on-air-inkompatibel (D10 §7); Schalter vorbereitet |
| E2 | PHY-Taktdomäne | FCLK0 100 MHz, Strobe-Zeitbasis, 2 CDC-FIFOs (RF) | PHY in `l_clk` mit 32 Takten je Abtastwert (CB, RO) | `l_clk` steht ohne AD9361-Konfiguration, läuft beim `dig_tune` mit bis zu 245,76 MHz (§1.3 Nr. 3) und ist bei 8,192 MHz nicht gemessen (D07 O1); 32 Takte sind an mehreren Stellen eng (CB §7.2); Register und Speicher brauchen in FCLK0 keine CDC |
| E3 | AD9361-Rate | 2,048 MS/s, R = 8, `.ftr` unverändert | R = 3/4/16/32 | Taktketten ungeprüft (D07 §5.4); gleiche Chip-Filterung wie die Referenz |
| E4 | Ratenwandler | eigener serieller FIR mit den Pluto-Koeffizienten (RF, RO) | eigener Filterentwurf (CB); Xilinx `fir_compiler` (RO) | gleiche spektrale Formung wie Pluto (D10 §11.3 Nr. 2); iverilog-simulierbar |
| E5 | Rechenkerne | eigene FFT, CORDIC, Dividierer in Verilog (CB, RF), hinter dünnen Hüllen (RO) | `xfft`, `cordic`, `div_gen` (RO) | verschlüsselte Simulationsnetzlisten binden an `xsim` (RO §9.2); zwei Simulationswege; Hüllen erlauben späteren Tausch |
| E6 | Viterbi | eigener Block-Viterbi in libfec-Fork-Arithmetik | Xilinx `viterbi` (kostenpflichtig, Evaluierungslizenz abgelaufen, D06 §5); Standard-Metrik | nur so bytegleich bei gestörten Blöcken (D04 §6.5) |
| E7 | Sync-Verarbeitung | retrospektiv aus Roh-Ringpuffer, NCO am Lader (CB) | sampleweise mit FFT im Abtasttakt | keine FFT ist in einem Abtastwert fertig; Indizes bleiben referenzgleich |
| E8 | Kanalglättung | Rang-5-Projektor in der PL (alle drei) | Glättung in der PS (D03 §14.2) | Association Request bzw. Sync-Info folgen direkt auf S1 |
| E9 | Interleaver | ein ROM mit Vorwärtstabelle; TX schreibt, RX liest über `tab[i]` | getrennte Deinterleaver-RAM-Stufe; Rechenwerk der vier Tauschdurchgänge | ein ROM, kein zweiter Speicher; Rechenwerk bleibt Sparoption (−6 RAMB36, D04 §6.6) |
| E10 | Rahmenstruktur | ladbare Symboltyp-Tabelle (RF) | fest verdrahtete Zählervergleiche (CB, RO) | fehleranfälligste Stellen werden Daten; v2 ohne Neubau |
| E11 | PS/PL-Naht | ein AXI4-Lite-Slave, UIO, ein IRQ | `axi_bram_ctrl` + `axi_fifo_mm_s` (RO: 4 UIO-Knoten, ≈ 2 000 LUT, 14 RAMB36); DMA | weniger Fläche, ein Knoten, in iverilog mitprüfbar |
| E12 | Rollen | ein Bitstrom, `role_tx`/`role_rx` getrennt (RF) | zwei Bitströme; ein gemeinsames Rollenbit | gekreuzter Selbsttest; rollenspezifischer Anteil < 10 % (CB §12) |
| E13 | Migrationsweg | Zielbild B3 direkt; B0-Ringe, TRACE und FEC-Job als Prüfmittel | vollständige Software-Rückfallebenen B1/B2 mit eigener Andockschicht; „unverändertes Software-Modem auf dem LibreSDR“ als Pflichtphase (RF) | Auftrag ist „soweit möglich in den FPGA“; die Rückfallpfade haben nur Debug-Wert, und RF-Phase 1 hängt an Linux-Echtzeit (RF R3). Der Software-Modem-Betrieb über die Ringe bleibt als optionales Paket möglich |
| E14 | Golden-Model | Python/numpy `hnap_fxp`, aufbauend auf `check_vectors.py`; Viterbi-Kern optional als C-Hilfsprogramm aus `vit_model` | reines C-Modell (RF) | TX-Modell existiert bereits in Python und ist gegen alle Vektoren bestätigt (D09 §9.2) |
| E15 | Allokation | nur `phy_config_default_64` | andere Träger-Allokationen | nur diese ist vermessen (D09 §11); ROMs hängen daran |
| E16 | openofdm | kein Code | `openofdm_rx` als Basis; `openofdm_tx` | 802.11 hartverdrahtet, 205 von ≈ 5 500 Zeilen brauchbar; TX ist AGPLv3 (RO §1.2) |
| E17 | Lizenz ADI-IP | ADI-BSD-Option | GPLv2-Option | mit (L)GPLv3-Ziellizenz kombinierbar (RO §1.3); Ziellizenz selbst **OFFEN** |

---

## 14. Was NICHT in den FPGA kann oder soll

| Funktion | kann nicht / soll nicht | Grund |
|---|---|---|
| 256 kS/s direkt aus dem AD9361 | kann nicht | der Chip liefert die Rate nicht (D07 §5.3); er läuft mit 2,048 MS/s, die ÷8/×8-Stufe kommt in die PL |
| AD9361-Konfiguration (LO, Gain, FIR, Rate, `dig_tune`) | soll nicht | läuft über den Kernel-Treiber und SPI; eine PL-eigene SPI-Steuerung würde den Treiber ersetzen müssen |
| AGC-Stellentscheidung, TX-Gain-Regel | soll nicht | einmal je Frame, braucht IIO-Schreibzugriff und `log10`; PL liefert den Energie-Rohwert |
| LO-Grobabgleich, XO-Kalibrierung (`phy_carrier_sync`) | soll nicht | IIO-Schreibzugriffe, Mittelung über 16 Subframes |
| MAC: Scheduler, Assoziation, Fragmentierung, Queues, Nachrichten, ARQ (v2) | soll nicht | dynamischer Speicher, Protokolllogik, Fristen im ms-Bereich; bleibt unverändertes C |
| CRC-Erzeugung der MAC-Kanäle mit `rand()`-Füllbytes | soll nicht | liegt in der Referenz in der MAC (`H/mac/mac_channels.c:108-124`); in der PL nicht reproduzierbar und für die Vektoren schädlich |
| TAP, Konfigurationsdatei, Syslog | kann nicht | Kernel-/Dateisystem-Schnittstellen |
| Bitgenaue Nachbildung des Float-Frontends (Sync-Metriken, Kanalschätzung, Pilot-Fit, QAM-Softbits) | kann nicht | die Referenz ist dort selbst zwischen zwei Builds nicht bitgleich (D09 §9.4); erreichbar ist Bitgleichheit gegen das Festkomma-Model und Bytegleichheit nach dem Viterbi |
| `nco_crcf_constrain`-Verhalten, uninitialisierte Softbits, UE-Altdaten | soll nicht | undefiniertes bzw. speicherabhängiges Verhalten der Referenz |
| Andere Träger-Allokationen als die Default-Allokation | vorerst nicht | nicht vermessen (D09 §11) |
| Analoge und Chip-digitale Filterung (128-Tap-FIR im AD9361) | kann nicht | liegt im Transceiver; `.ftr` bleibt unverändert |

---

## 15. Risiken

| Nr. | Risiko | Gegenmaßnahme |
|---|---|---|
| R1 | `l_clk` 8,192 MHz / `dig_tune` am Board ungeprüft (D07 O1) | erster Board-Schritt misst `STAT_LCLK_HZ`, `STAT_STROBE`; `hnap_rate` in R parametrierbar, PHY unberührt. **[Korrektur]** Die Werkzeuge dafür liegen vor und sind ohne Gerät geprüft: `hnapctl gesund` vor `rf on` (H9, Abbruch 10; AP-51, AP-54) und der Software-Taktwächter im Betrieb (AP-52, §4.3); am Gerät weiter ungeprüft (§16.1 Nr. 2, 37, 38) |
| R2 | Festkomma-Frontend weicht nahe Schwellen ab (`tau` ±1 Abtastwert, D04 §4.13) | Ebene B exakt, Ebene C statistisch; Abnahme über dekodierte Bytes; Schwellen als Register |
| R3 | Äquivalenz der retrospektiven Verarbeitung nur hergeleitet | Nachweis im Golden-Model vor der HDL (AP-M3) |
| R4 | Latenzwerte (`RX_OFFSET_SMP`, `UL_OFFSET_SMP`) unbekannt (D05 §9 Nr. 2, D07 O2). **[Review]** Einseitige Toleranz: `rach_timing < 0` wird verworfen (`H/phy/phy_bs.c:407-412`), > 255 wird abgeschnitten (`H/mac/mac_messages.c:90`), und nach dem RA gibt es keine Nachführung | Register in Abtastwerten, `LAT_LOOP`, Messung über RA-Timing im Kabelaufbau; Vorgabe so, dass `rach_timing` in 0…32 liegt |
| R5 | 100-MHz-Timing in DSP-Pfaden | registrierte DSP-Stufen; Rückfall FCLK0 = 50 MHz (195 Takte ≥ `CPS_MIN`) |
| R6 | Ratenwandler-Pegel ≠ Pluto (D07 O8) | `RATE_SHIFT`-Register; Pegelvergleich gegen Pluto-Mitschnitt, falls verfügbar |
| R7 | DC-Träger trägt Daten (D04 §7 Nr. 2) | EVM je Träger aus Mitschnitt; AD9361-Tracking ist Software |
| R8 | CFO-Fangbereich nur ±1,6 kHz (D04 §7 Nr. 9) | LO-Nachstimmung in der PS wie im Original. **[Korrektur]** (docs/11 R6) Ungetrimmt lag die TETRA-Zelle am Gerät bei ≈ −14 ppm (≈ −6 kHz bei 440 MHz), also außerhalb des Fangbereichs; deshalb VCXO-Abgleich über den DAC5311 (Stifte AP-42, Rahmen `hnap_up.sh --vcxo` AP-54, Vorgabe Board 1 `--vcxo 141`, §19.5 Nr. 8). Wirkung am HNAP-Bitstrom und Ablage von Board 2 (TCXO) nur am Gerät (M5, §16.1 Nr. 36, 41) |
| R9 | Viterbi NEON ↔ SSE2 nur am Quelltext begründet (D04 §8) | FEC-Job-Parallellauf am Zynq |
| R10 | Zwischenwert-Dumps und Datei-Eingang des C-Empfängers fehlen (D09 §11) | eigenes Arbeitspaket AP-H1 vor den Frontend-Paketen |
| R11 | Lizenz: Tabellen aus liquid (MIT), Arithmetik aus libfec (LGPL 2.1), Board-Fakten aus AGPL-Repo | ROM-Inhalte aus eigenen Generatoren, nur gegen Dumps geprüft; XDC/Top/BD neu geschrieben; Ausnahme 256-QAM-Nachbartabelle (**OFFEN**) |
| R12 | Bauform: Aufgabe nennt CLG484, alle Quellen CLG400 (`OWHW/boards/libresdr/src/system.bd:1131-1132`, D07 §1.1) | Projekt-Part als eine Variable; am Gerät bestätigen. **[Korrektur]** CLG400 am Gerät belegt, −1 laut Schaltplan, Aufdruck offen (docs/11 B1; §16.1 Nr. 1) |
| R13 | Plattformfallen: IRQ-Modus, `dac_data_sel`, Vorzeichenerweiterung, Zweifach-Laden (D07) | Hochlaufskript prüft jeden Punkt. **[Korrektur]** (AP-51, AP-54) `dac_data_sel`, RATE, RSTN und Kanalwert `0x51` setzt `hnapctl adi-setup` und liest sie zurück (Abweichung → Abbruch 7); Zweifach-Laden in der TETRA-Folge (H1/H5); jeder Attributwert wird zurückgelesen (Frequenzen ±100 Hz); vor `rf on` das Gesundheitsgatter `hnapctl gesund` (Abbruch 10); der IRQ-Modus kommt erst im UIO-Schritt (AP-60) |
| R14 | Aufwand: RF-Schätzung 88 Tage wirkt zu niedrig, RO 187 Tage enthält IP-Arbeit, die entfällt | keine eigene Zahl; der Plan ist nach Paketen mit harten Kriterien geschnitten |

---

## 16. Offene Punkte

**[Stufe 4] Neu geordnet** nach dem Ort der Klärung: §16.1 „nur am Gerät klärbar“, §16.2 „noch in Simulation/RTL
(oder am Schreibtisch) zu tun“, §16.3 erledigt. Die Nummern 1–20 sind die bisherigen – Verweise wie „ARCH §16 Nr. 7“
bleiben gültig –, ab Nr. 21 neu aus den OFFEN-Listen der Stufen 2–4 (`tb/<paket>/RESULT.md`,
`docs/abweichungen/<paket>.md`). Fassung vor der Neuordnung: `scratch/stufe4/vorher/ARCHITEKTUR.md`.

**[Korrektur]** **Nach der Korrektur neu geordnet** (2026-11-25): erledigte Punkte stehen in §16.3 (an der alten Stelle bleibt
ein Verweis); §16.1 ist um die Nur-am-Gerät-Punkte der Korrekturpakete ergänzt (Nr. 36–41); §16.2 trägt je Punkt die
Einordnung aus `scratch/korrektur/KORREKTURPLAN.md` „Einordnung aller Befunde“ (zurückgestellt mit Grund,
Nutzerentscheidung mit gesetzter Vorgabe, erledigt) und die neuen Punkte Nr. 42–53 (Prüfbefunde D4, D5, A4, H2,
zurückgestellte Teile von C6 und R11, offene Entscheidungen E1–E3, verbliebene kleine Prüflücken). Die Nummern 1–35
bleiben gültig.

### 16.1 Nur am Gerät klärbar (AP-60/AP-61; LibreSDR und Nutzer nötig)

- **Nr. 1** Bauform CLG400/CLG484, Speedgrade, AD9361 oder AD9363 am Gerät (D07 O9, O12). **[Stufe 4]** Gebaut ist
   `xc7z020clg400-1` aus den Board-Quellen (AP-41, `PART` als Variable); am Gerät nicht bestätigt. **[Korrektur]** CLG400 ist
   am Gerät belegt (der TETRA-Bitstrom für `xc7z020clg400-1` läuft auf zwei Boards), Speedgrade −1 nur laut
   Schaltplan, Aufdruck offen; bestückt ist ein AD9363, betrieben mit dem AD9361-Treiber (docs/11 B1, B2, :336-354).
   Kommentar `board/scripts/build_hw.tcl:9` nachgezogen (AP-42).
- **Nr. 2** `l_clk` 8,192 MHz, `dig_tune`, Strobe-Perioden, DAC-Sync durch den Board-Treiber (D07 O1, O5, O15).
   **[Stufe 4]** Messregister `STAT_LCLK_HZ`/`STAT_STROBE` und `hnapctl check-clk` sind gegen das Modell geprüft
   (AP-40 F8, AP-50 K13); `phase` hängt am Gerät vom festen Abstand `adc_valid` → `dac_valid` ab (§4.2 [Stufe 4]).
   **[Korrektur]** Der DAC-Sync wird nur optional geschrieben (`hnapctl adi-setup --dac-sync`, AP-51); `STAT_LCLK_HZ`,
   `STAT_STROBE` und `STATUS.lclk_alive` prüft vor `rf on` das Gatter `hnapctl gesund` (AP-51, `hnap_up.sh` H9).
- **Nr. 3** Kernel-/Treiberstand, `generic-uio`-Bindung (Bootargument `uio_pdrv_genirq.of_id=generic-uio`), IRQ-Nummer (SPI 29
   bei `DIRECT`), Zweifach-Laden (D07 O3, O4, O11, O13). **[Stufe 4]** DT-Fragment `sw/dt/hnap_uio.dtsi` nur mit
   `dtc` in einem Minimalbaum geprüft, ~~`sw/hnap_up.sh` nur mit `sh -n`~~ (**[Korrektur]** überholt, siehe unten); mit dem HNAP-Bitstrom müssen die
   openwifi-Knoten einschließlich `i2c@41600000` entfernt werden (kein PL-IIC). Die PS7-Parameter des Bitstroms wirken
   nur über einen FSBL aus der `.xsa`; beim Laden zur Laufzeit gilt das Boot-Abbild (gleich bis auf die vier
   PL-seitigen Abweichungen, §6.2 [Stufe 4]). **[Korrektur]** Zweifach-Laden: Folge bekannt und umgesetzt (H1/H5 in
   `hnap_up.sh`, AP-54), Ursache weiter offen. `sw/hnap_up.sh` ist gegen Attrappen-sysfs unter dash, busybox sh und
   bash mit aufgezeichneter Zugriffsfolge und mit dem echten `hnapctl` geprüft (`tb/ap54`). Kernel am Board
   `5.10.0-98248-g1bbe32fa5182`, `OF_OVERLAY` aus (docs/11:695). H0 (`h0_inventur.sh`, AP-55) liest UIO,
   UIO_PDRV_GENIRQ, TUN und OF_OVERLAY am Gerät; das DT-Fragment geht vom laufenden DT aus (§9 [Korrektur]).
- **Nr. 4** PTT-Stift und Polarität (D07 O6). ~~**[Stufe 4]** Gebaut mit `PTT_GPIO_CTL0 = 1` (T10 = `gpio_ctl[0]` als Ausgang);~~
   ~~ob die Leitung einen Sende-/Empfangsumschalter erreicht oder nur als AD9361-CTRL_IN0 wirkt, ist ohne Schaltplan~~
   ~~offen. `PTT_GPIO_CTL0 = 0` stellt den openwifi-Zustand her.~~ **[Korrektur]** beantwortet (docs/11 F6; AP-42): T10 ist
   laut Schaltplan der Steuereingang CTRL_IN0 des AD9363, die Platine hat keine PTT-Leitung. Gebaut mit
   `PTT_GPIO_CTL0 = 0` (T10 Tristate) und `PTT_EXT_G15 = 0`; ein PTT für eine externe Endstufe geht nur über `ptt_ext`
   an G15 (CN1) mit `PTT_EXT_G15 = 1` und passendem `PTT.pol`. Am Gerät offen bleiben nur: Pegel an G15/CN1 mit der
   Vorgabe 0 gegen eine etwaige Beschaltung von CN1, mit `PTT_EXT_G15 = 1` an einer Endstufe, und die Wirkung von T10
   als Tristate am AD9363.
- **Nr. 5** Pegel der Pluto-FIR-Stufen → `RATE_SHIFT` (D07 O8, D05 §9 Nr. 3); zusammen mit Nr. 20.
- **Nr. 6** Werte für `RX_OFFSET_SMP`, `UL_OFFSET_SMP`, `PTT` am Gerät. **[Stufe 4]** Für die Simulation bestimmt (§4.2
   [Stufe 4]: 0 ohne, 18 mit Ratenwandlern; Kopplung an die C-Referenz in AP-50: 183); am Gerät AP-61.
- **Nr. 8** Zielstand v1.0.0 oder v2.0.0-rc1 für die On-Air-Abnahme; Verfügbarkeit einer Pluto-Gegenstelle (D10 §7, §12).
   **[Korrektur]** Gesetzte Vorgabe (docs/11 C7, §19.5): die hz12-Firmware als Gegenstelle mit Original-HNAP wird nicht
   verfolgt; Gegenstelle ist ein zweites LibreSDR mit dieser PL-PHY (docs/11 C5); die Option „Pluto-Gegenstelle“ bleibt offen.
- **Nr. 15** **[Review]** Vorgabewerte `UL_OFFSET_SMP`/`RX_OFFSET_SMP`, mit denen `rach_timing` im Kabelaufbau in 0…32 liegt
    (§5.2) – wie Nr. 6.
- **Nr. 18** **[Stufe 1]** Nachbartabellen (`softtab_*`) stammen aus dem x86-64-Build; ob `cabsf` der ARM-libm dieselbe
    Reihenfolge ergibt, ist nicht gemessen. NEON gegen SSE2 beim Viterbi: Vergleich FEC-Job gegen libfec-NEON am
    Gerät (AP-61, R9; der FEC-Job selbst ist gegen das Modell geprüft, AP-50 K13).
- **Nr. 20** **[Stufe 1]** Pegelbezug der Ratenwandler zum Pluto-`fir_compiler` (D07 O8): Nennwerte 13/14 folgen aus der
    Koeffizientensumme, nicht aus einer Messung. **[Stufe 4]** Dazu der Pegel am DAC: die PL gibt I16 = 8196·x aus,
    an `axi_ad9361` wirken nur `[15:4]` (AP-21 OFFEN 5).
- **Nr. 21** **[Stufe 4]** Inbetriebnahme des Bitstroms (AP-60): laden, `ID` lesen, Interrupt über UIO, ADI-Register
    (`dac_data_sel`, RATE, Kanalregister) setzen und zurücklesen (AP-41 OFFEN 1). **[Korrektur]** Werkzeuge liegen vor und
    sind ohne Gerät geprüft: `hnap_up.sh start` (ID nach jedem Laden, AP-54), `hnapctl adi-setup` mit RSTN und
    Rücklesen (AP-51, `tb/ap51` gegen Attrappen und Speicherdatei), Ablauf `sw/inbetriebnahme/ANLEITUNG.md` H0–H12
    (AP-55). Am Gerät offen: Nr. 36–41.
- **Nr. 22** **[Stufe 4]** Echtzeit der PS-Software: Ereignis-Thread mit SCHED_FIFO, `CNT_LATE` = 0 im Dauerlauf (in der
    Kosimulation 0 in allen 26 regulären Läufen, AP-50 K3; dort ohne Linux-Latenzen). **[Korrektur]** Die sysfs-Schreibvorgänge
    laufen im Funkfaden; ohne Gerät nachgewiesen mit R1a (deterministisch: 1000 weitere `pl_radio_frame_ctl`-Aufrufe,
    während ein TX-LO-Schreibvorgang blockiert) und R1b (Wanduhr, ohne Echtzeitvorrang) in `tb/ap52` (AP-52).
- **Nr. 23** **[Stufe 4]** AGC und LO-Abgleich (`sw/pl_radio.c`; nur die Rechnungen sind gegen die Referenzformeln geprüft),
    ADI-Registerstand nach dem Binden, TAP-Verkehr über zwei Geräte (AP-50 OFFEN 1, AP-61). **[Korrektur]** AGC- und
    LO-Aufträge laufen im Funkfaden (AP-52); den ADI-Registerstand nach dem Binden und nach Laden #2 hält
    `hnapctl adi-dump` fest (Messpunkte M2/M2b, AP-51/AP-54).
- **Nr. 24** → §16.3 **[Korrektur]** (durch die Bauart erledigt, docs/11:699).
- **Nr. 25** **[Stufe 4]** PS-Software für das Ziel: übersetzt und gelinkt mit dem Xilinx-Kreuzcompiler, aus liquid nur `crc.c`
    und `byte_utilities.c`; ~~mit der liquid-Bibliothek des Geräts nicht gebaut (AP-50 OFFEN 3)~~ (**[Korrektur]** entfällt als
    Frage: der Lieferbau `make -C sw arm-static` ist statisch für armv7-a und braucht keine Bibliothek des Geräts, AP-53,
    docs/11 R8, :700; offen bleibt nur der Lauf am Board, Nr. 39). `iqplay` ist gebaut,
    aber nicht gegen das Modell geprüft (würde den laufenden Sender überschreiben, AP-50 OFFEN 2).
- **Nr. 26** **[Stufe 4]** Einspeisung mit angehaltener Zeit am Gerät (AP-61): jede Linux-Unterbrechung > 41 µs überschreitet
    `LOST_CLKS`; ohne Nr. 28 (§16.2) ist das Kriterium „Einspeisung = AP-27“ am Gerät nicht erreichbar. **[Korrektur]**
    Nutzerentscheidung: Nr. 28 nicht mit AP-42 gebündelt, zurückgestellt bis vor AP-61.
- **Nr. 36** **[Korrektur]** (AP-42) Wirkung des DAC5311 über H18/F19/F20 auf den VCTCXO (Messpunkt M5; die Ablage < 5 Hz mit
    dem Wert 141 an Board 1 ist nur für TETRA belegt, `TV2/docs/spec/01_PLATFORM.md:2345-2349`); ob der DAC5311
    seinen Wert beim Umladen des PL behält (docs/11:258-259); Laden dieses Bitstroms über den FPGA-Manager (Ladeweg
    nur für TETRA belegt, docs/11:425-430). Pegel an G15/CN1 und T10: Nr. 4.
- **Nr. 37** **[Korrektur]** (AP-51) ADI-Kerne am HNAP-Bitstrom: Rücklesewerte nach Laden #2 (TETRA las `0x005C = 0x5`,
    `0x405C = 0x1`; für HNAP ist nichts gemessen); ob `0x405C` Bit 0 nach `adi-setup` innerhalb von 3 s 1 wird (das
    DAC-Gatter ist bei TETRA nicht erprobt und könnte einen falschen Abbruch 10 auslösen); ob die RX-Werte mit `0x51`
    von null verschieden sind (M1/M2); Wirkung des DAC-Sync `0x4044` (D07 O15); Verhalten bei SLVERR über `/dev/mem`
    am Zynq und beim nicht abfangbaren belegten CTX (R11); Wirkung von `O_SYNC` auf die `/dev/mem`-Abbildung.
- **Nr. 38** **[Korrektur]** (AP-52) tatsächliche sysfs-Dauern am Board (7 ms bis 1,4 s sind TETRA-Messungen, docs/11:241);
    `CNT_LATE` während der LO-Nachstimmung und ob sie in eine sendefreie Phase gehört (M6, docs/11:244-245,886);
    Wirkung des Taktwächters bei einem Takt- oder Ratenwechsel; Wirkung der Prioritätsvererbung der Auftragssperre
    unter SCHED_FIFO; beim Programmende kommt `pl_radio_worker_stop` vor „Sender aus“ (bei SIGTERM während eines
    TX-LO-Schreibvorgangs verzögert sich „Sender aus“ um dessen Restdauer, am Gerät bis etwa 1,4 s).
- **Nr. 39** **[Korrektur]** (AP-53) Lauf der statischen Programme am Board (kein `qemu-arm`, gehört in AP-60 H0/H1); die
    ELF-Kernel-Mindestversion 3.2.0 gegen den Board-Kernel 5.10 ist nur abgeleitet; `dlsym(RTLD_NEXT)` mit der
    statischen glibc 2.34 auf ARM nur abgeleitet; TUN/`tap0` der MAC (`CONFIG_TUN`, H0).
- **Nr. 40** **[Korrektur]** (AP-54) vollständiger Lauf von `hnap_up.sh` am LibreSDR: ENODEV beim Bind (docs/11 F12),
    „Tuning RX/TX FAILED!“, Wartezeiten 2 s / 0,5 s / 3 s (TETRA-Werte); Rücklesewerte von Rate und LOs bei
    2,048 MS/s (M3); ob `in_voltage_rf_bandwidth` 1 703 632, `out_voltage_rf_bandwidth` 1 701 126 und
    `in_out_voltage_filter_fir_en` genau zurückgelesen werden (sonst Abbruch 7 = Befund M3); Annahme von
    `AD9361_256kSPS.ftr` bei 2,048 MS/s (docs/11 R4); Nutzen der zwei Ladevorgänge (O-01-1); ob
    `in_voltage0_hardwaregain` im Modus `manual` als `40.000000 dB` zurückkommt; ob die Gatter mit dem echten
    `hnapctl` am Bitstrom bestehen; Wirkung des VCXO-Rahmens (M5).
- **Nr. 41** **[Korrektur]** (AP-55) Ausführung von H0–H12 am Board (auch `sh -s` mit dem dash des Abbilds); systemd 247
    des Abbilds (`EnvironmentFile=-`, `$VAR`-Zerlegung, `PartOf=`, `RemainAfterExit=`; am Host mit systemd 255 geprüft);
    ssh/scp/sshpass im Labor; M4 LO-Rest des UE am BS-Eingang (docs/11 R10, AP-61); M5 Frequenzablage je Board mit/ohne
    DAC5311 (R6); M7 `rach_timing` (am UE als `TIMING_ADVANCE`) und `LAT_LOOP` im Kabelaufbau; UIO-Bindung und
    IRQ-Nummer (D07 O4/O13, bis dahin `-d mem`); was nach dem Ende von `hnap_pl` mit Kode 0, 1 oder 2 am Ausgang
    steht; ob `systemctl stop tetra-web` die Oberfläche bis zum Neustart schließt; ob die Journal-Ausgabe von
    `hnap_pl` wegen der Vollpufferung nur in Blöcken erscheint; die Schrittweite 10 dB in H10 ist eine eigene
    Festlegung von AP-55 ohne Primärquelle.

### 16.2 Noch in Simulation/RTL (oder am Schreibtisch) zu tun

- **Nr. 9** Lizenz des HNAP-FPGA-Teils und Einordnung der übernommenen Tabellen (Entscheidung, keine Simulation).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung; Vorgabe: offen, keine Änderung (keine Veröffentlichung bis zur Entscheidung).
- **Nr. 10** Verhalten der MAC beim korrigierten RA-Fall k·68 Abtastwerte. **[Stufe 4]** Die PL meldet und bindet ihn wie jeden
    anderen Versatz (AP-28 B5); `mac_bs_add_new_ue` mit `timing = 68·k` ist in der Kosimulation (AP-50) nicht gefahren.
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung über den Umfang; Vorgabe: nicht in diesem Korrekturplan (betrifft AP-61).
- **Nr. 12** Die Spec-Dokumente 01, 02, 03, 06, 08 wurden für diese Synthese nicht vollständig gelesen (siehe Lesestand);
    die Pakete haben gegen Vektoren und den zitierten Quelltext geprüft. **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung über den
    Umfang; Vorgabe: nicht in diesem Korrekturplan (Schreibtischarbeit ohne Bezug zu AP-60).
- **Nr. 16** **[Stufe 1]** Widersprüche W1, W2, W3, W7 (§17). **[Stufe 4]** W1 erledigt (§18.2), W2 erledigt (AP-40, zwei
    Instanzen), W7 entschieden (Reset 0, Pflichtschritt der Software). **W3:** umgesetzt als Umrechnung mit Sonderfall
    der Resetcodes (§8.2 [Stufe 4]); offen ist nur der Formatvorschlag „lineares `SYNC_THR`“ – er ändert
    `rtl/hnap_regs.yaml`, `hnap_axil_regs`, §8.2 und `sw/hnap_regs.h` und verlangt `make -C tb/ap31 all`.
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt – die heutige Umrechnung ist für die Resetcodes exakt; eine Formatänderung
    verlangte AP-31 bis AP-50 neu und einen Board-Bau.
- **Nr. 17** **[Stufe 1]** Vektoren mit Mehrwegekanal, mit zwei Nutzern, mit `rach_timing < 0` bzw. = k·68 und RACH-Zellen
    fehlen. **[Stufe 4]** In AP-25/26/28 synthetisch erzeugt und als Ebene B gegen das Model geprüft; ein
    C-Referenzsatz mit Mehrwegekanal fehlt weiterhin (Pfade `sp > 0`, große Betragsdynamik nur synthetisch).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung über den Umfang; Vorgabe: nicht in diesem Korrekturplan (Harness-Arbeit für AP-61).
- **Nr. 19** **[Stufe 1]** Sendefreies Fenster für die Übernahme von Epoche/TA in den Sendezähler: ob die MAC im Betrieb
    Belegungen ohne solches Fenster erzeugt, ist nicht untersucht (in Subframe 0 ist UL-Slot 1 immer frei).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung über den Umfang; Vorgabe: nicht in diesem Korrekturplan (Betriebsfrage von AP-61).
- **Nr. 27** **[Stufe 4] Entscheidung zum PLAN-Kriterium AP-50 „MAC-Statistik wie `summary.txt`“ in der BS-Rolle (K2b):**
    mit einer PL-PHY objektiv nicht erreichbar (der Scheduler muss vor dem Latch-Punkt laufen; kein Scheduler-Symbol
    30…61 ergibt für MCS 0 und 6 zugleich `summary.txt`). Entscheidungsvorschlag mit belegtem Ersatzbezug K2c:
    PLAN AP-50 [Stufe 4]. Bis zur Entscheidung meldet `make -C tb/ap50 all` K2b als nicht erfüllt (Exit-Code ≠ 0).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung; Vorgabe: **nicht umgestellt**, K2b bleibt im Wortlaut, AP-50 bleibt damit
    **nicht abgenommen** (Prüfbefund D1). **[Entscheidung 2026-11-26]** **Der Nutzer hat entschieden: für die BS-Rolle gilt K2c, AP-50 gilt als abgenommen.** Die Prüfskripte bleiben unverändert (`make -C tb/ap50 all` meldet weiter K2b, Exit ≠ 0; die folgende Bewertung gilt weiter). Jeder AP-50-Lauf verlangt über `scratch/korrektur/ap50_bewertung.py` genau K2b
    als nicht erfüllt, mit dem Wert aus `tb/ap50/RESULT.md:149`, bei 49 Prüfungen; so bewertet in den Neuläufen von
    AP-51 und AP-53 (`AP50_BEWERTUNG PASS pruefungen=49`, `scratch/ap51/ap50_bewertung.txt`,
    `scratch/ap53/ap50_bewertung.txt`). `tb/run_all.sh` meldet deshalb dauerhaft FAIL für ap50.
- **Nr. 28** **[Stufe 4] `lost_hold` der Zeitbasis** (AP-32 OFFEN 1, AP-40 OFFEN 1): Patch
    `tb/ap32/patch/hnap_timebase_lost_hold.diff` nicht eingespielt. Einspielen heißt: Port an `hnap_timebase`,
    `.lost_hold(1'b0)` in `tb_ap16/22/27/28/32`, Anpassung von `tb/ap32/run_ap32.sh` (patcht selbst eine Kopie), dann
    `hnap_core`: `lost_hold = hnap_dbg.stall_active`; danach AP-16, AP-22, AP-27, AP-28, AP-32, AP-40, AP-41 neu abnehmen.
    Bis dahin gilt die Einspeisung mit angehaltener Zeit nur für Stillstände < `LOST_CLKS` (Folge: Nr. 26).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt; Nutzerentscheidung: nicht mit dem Board-Neubau AP-42 gebündelt, vor AP-61 als
    eigenes RTL-Paket (dann zweiter Board-Bau und Neuabnahme von AP-16, 22, 27, 28, 32, 40, 41, 50).
- **Nr. 29** **[Stufe 4] TRACE-Abgriffe:** `hnap_rx_chain` führt keine `tK_*` heraus; `hnap_trace` bekommt nur Nullen,
    `FEATURES.trace = 0`, `TRACE_SEL` wirkungslos (AP-40 OFFEN 2, AP-32 OFFEN 4). Braucht eine Portänderung von
    `hnap_rx_chain` (und neue Prüfung AP-28/AP-40). **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt (reine Diagnose, AP-60 braucht
    sie nicht; Neuabnahme AP-28/40/41/50).
- **Nr. 30** **[Stufe 4] `ERR_STATUS`** hat kein eigenes Bit für TX-FIFO-Überlauf (zusammen mit dem Unterlauf in
    `afifo_tx_unf`) und keines für die Sättigung des RX-Ratenwandlers (AP-40 OFFEN 4). Ein neues Bit ändert YAML,
    `hnap_axil_regs`, §8.2 und verlangt `make -C tb/ap31 all`. **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt (alle 8 Bits
    belegt; für AP-60 genügen `afifo_tx_unf` und `CNT_AFIFO_ERR`).
- **Nr. 31** **[Stufe 4] Reset-Synchronisierer `rst_sr` in `hnap_top`** mit asynchronem Preset aus `rst_n` speist
    Block-RAM-Steuereingänge (`report_drc` REQP-1839/1840, AP-41 §8 Nr. 1); ohne funktionale Folge, weil `rst_n`
    FCLK0-synchron ist. Vorschlag: synchron setzen; danach AP-40/AP-41 neu. **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt (Muster
    wie TETRAs am Gerät erprobte Reset-Synchronisierer; im AP-42-Bau weiter REQP-1839 12-mal und REQP-1840 20-mal,
    `drc.rpt:35-36`; bei REQP-1840 ist damit die Meldegrenze der Regel erreicht, `drc.rpt:44`).
- **Nr. 32** **[Stufe 4] `rtl/hnap_rx_top.v`** ist im Produkt nicht mehr instanziiert (§3.1). Entscheidung: entfernen (dann
    `tb/ap27` auf `hnap_rx_chain` mit `role_rx = 1` umstellen – `tb/ap28` K17 fährt die AP-27-Fälle bereits gegen
    `hnap_rx_chain`) oder als abgenommenen Teilstand behalten. Nicht gelöscht. **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung;
    Vorgabe: behalten (`build_hw.tcl` schließt die Datei aus dem Bitstrom aus).
- **Nr. 33** **[Stufe 4] Nicht stimulierte Fälle** aus den Paketprotokollen: Änderung von `RX_OFFSET_SMP` im laufenden
    BS-Empfang (AP-28); `job_drop` bei `USERTAB.valid = 0` (umgesetzt, nie ausgelöst, AP-28); `err_cmd_ovr`,
    Schreibzugriffe auf das Fenster CTX, `rst` mitten in einem Auftrag von `hnap_eq_track` (AP-26); UL-Daten im
    gekreuzten Betrieb UE-TX/BS-RX (ohne UE-Empfänger kein DLCTRL, Systemgrenze, AP-40 OFFEN 3); Iverilog-Lauf des
    Empfangsverbunds (nur Verilator, AP-27); Mehrwegemodell und Bruchteil-Verzögerungen nur informativ (AP-40).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): Nutzerentscheidung über den Umfang; Vorgabe: nicht in diesem Korrekturplan.
- **Nr. 34** **[Stufe 4] Ringe:** ein Überlauf des RXRING (PS liest zu langsam) ist ohne PS-Lesezeiger nicht erkennbar; der
    Unterlauf des TXRING wird nur erkannt, solange die PS höchstens 8191 Worte voraus schreibt (AP-32 OFFEN 7).
    **[Korrektur]** Einordnung (KORREKTURPLAN „Einordnung aller Befunde“): zurückgestellt (RTL-Grenze; `iqcap` friert den Ring vor dem Lesen ein, `iqplay` schreibt
    höchstens 8000 Worte voraus, `sw/tools/hnap_tools.c`).
- **Nr. 35** → §16.3 **[Korrektur]** (erledigt: 8-ns-Rückfall durch docs/11 B8 verworfen; Neubau von AP-42 mit WNS/WHS ≥ 0).
- **Nr. 42** **[Korrektur]** (Prüfbefund D4) **Sync-Ereignis-Paket (type 7) wird nicht erzeugt.** §8.3 und §6.6 beschrieben es,
    YAML, `sw/hnap_regs.h` und `sw/phy_pl.h` definieren es; die Ereignisports `ev_*` von `hnap_sync` sind in
    `hnap_rx_chain` offen (`rtl/hnap_rx_chain.v:339-340`), `hnap_rx_backend` lässt nur die Typen 0–6 zu, `hnap_trace`
    erzeugt fest Typ 14. Übergeben von AP-27 an AP-40 (`tb/ap27/RESULT.md:235`), dort nicht geführt. Umsetzung
    braucht eine RTL-Änderung (Erzeuger und RXQ-Arbiter) mit Neuabnahme AP-28/AP-40/AP-41/AP-50; AP-60 braucht sie
    nicht (die Andockschicht wertet type 7 nicht aus).
- **Nr. 43** **[Korrektur]** (Prüfbefund D5) **`COMPAT` Bit 2 `ue_no_clear` und Bit 8 `dl_blank_idle` sind ohne Wirkung**
    (§8.2 [Korrektur]): `ue_no_clear` bewusst nicht umgesetzt (Altzellen werden nicht nachgebildet, §6.4 [Stufe 4],
    §17 W12); `dl_blank_idle` (v2-Verhalten „DL-Austastung“, §11 Nr. 4) ist nicht umgesetzt und war bisher in keiner
    Liste geführt. Umsetzung nur mit RTL-Änderung und Neuabnahme der Sendekette (AP-22, AP-40, AP-41, AP-50).
- **Nr. 44** **[Korrektur]** (Prüfbefunde A4, H4) **`rtl/rom/.Xil/`** entsteht bei Läufen von `tb/ap32` im Quellverzeichnis
    (§3.1 [Korrektur]). Abhilfe bei der nächsten Bearbeitung von AP-32: Synthese (`tb/ap32/synth_dbg.tcl:11`) und
    Simulationen (`tb/ap32/run_ap32.sh:157,355`) im Build-Verzeichnis starten und die ROM-Dateien als Pfad oder Kopie
    übergeben, wie `tb/ap40/Makefile:23`; danach `rtl/rom/.Xil/` entfernen. Bis dahin bleibt der Rest liegen.
- **Nr. 45** **[Korrektur]** (Prüfbefund H2) Schlüssel `lut` in `summary.txt` zählt LUT-Primitive vor dem Combining (§7
    [Korrektur]); beim nächsten Board-Bau in `board/scripts/build_hw.tcl:188` in `lut_prims` umbenennen oder
    zusätzlich `slice_lut` ausgeben (jede Änderung an `board/` verlangt einen neuen Bau, `quellen.sha256`).
- **Nr. 46** **[Korrektur]** (docs/11 C6, zurückgestellter Teil) **Hartes RTL-Sendetor am Takt** wie TETRA
    (`TV2/rtl/infra/tetra_clk_monitor.v:50-54`): zurückgestellt, es änderte `hnap_top`/`hnap_core` im 100-MHz-Pfad und
    verlangte die Neuabnahme von AP-40/41/50. Umgesetzt ist der Software-Taktwächter in `hnap_pl` (AP-52, §4.3
    [Korrektur]); er wirkt nur, solange `hnap_pl` läuft, und erst nach bis zu 100 ms.
- **Nr. 47** **[Korrektur]** (docs/11 R11, zurückgestellt) **SLVERR in der RTL** bleibt (§8.1 [Korrektur]); eine Änderung
    verlangte die Neuabnahme von AP-31, AP-40, AP-41 (mit Board-Bau) und AP-50. Schutz in `hnapctl` (AP-51, Exit 3);
    der belegte CTX ist nicht abfangbar.
- **Nr. 48** **[Korrektur]** (AP-55, `docs/abweichungen/ap55.md` §9) **Offene Entscheidungen E1–E3** über Automatismen gegen
    TETRA bzw. für das Dämpfen, alle am Gerät unerprobt und daher nicht eingebaut: E1 `Conflicts=` (mit
    `Before=`/`After=`) der HNAP-Einheiten gegen `tetra-hochlauf`, `tetra-bsd`, `tetra-telefon`; E2
    `Conflicts=tetra-web.service`; E3 `ExecStopPost=/root/hnap/hnap_up.sh stopp` in `hnap-pl@.service` (oder
    `hnap_pl` löscht beim Ende `CTRL.rf_enable`). Vorgabe: nicht umgesetzt; bis zur Entscheidung gilt die
    Handanweisung der ANLEITUNG (`systemctl stop tetra-web` zuerst, H0 prüft alle fünf Dienste, nach Kode 0/1/2
    von `hnap_pl` sofort H12 bzw. `hnap_up.sh stopp`). Bei Ja: vorher am Gerät erproben.
- **Nr. 49** **[Korrektur]** (AP-53) Nutzerentscheidung: `-Wextra` als harte Schranke für eigene Quellen im ARM-Bau
    (heute 0 Meldungen, nur als Information `k1_info_eigene_quellen_mit_wextra` gemessen).
- **Nr. 50** **[Korrektur]** **Verbliebene kleine Prüflücken** (ohne Gerät schließbar; aus den Gegenprüfungen der
    Nachschärfung, `scratch/korrektur/wf_nachschaerfung_ergebnis.json`, aus der Abnahme von AP-56,
    `scratch/korrektur/wf_umsetzung_ergebnis.json` Eintrag AP-56 `open_issues`, und Prüfbefund D10; kein Kriterium ist
    davon unerfüllt, ~~bei AP-56 ist K7 in `make all` aber nicht hart, Punkt 4~~ **[Korrektur]** AP-56 im Nachtrag vom 2026-11-25 nachgeschärft, der Wortlaut von K7 ist in `make all` aber weiter nicht hart – W7b prüft dort hart nur gegen die erklärten Schreibbereiche –, §19.10):
    ~~AP-56 – nicht nachgeschärft (AP-56 war nicht im Nachschärfungslauf), sieben kleine Abnahmebefunde offen; betroffen
    sind auch die weiter benutzten Werkzeuge `scratch/korrektur/overlay.sh` und `ap50_bewertung.py`: (1) W5x prüft das
    `--delete` im Basis-rsync von `overlay.sh` (`:112`) nicht (Mutant ohne `--delete` überlebt); der Satz in
    `tb/ap56/RESULT.md:40`, die K5-Änderung sei „durch `--delete` zurückgesetzt“, stimmt nicht (`rsync -a` überschreibt
    die geänderte Datei auch ohne). (2) W5 räumt `probe/w5/ziel` vor der Probe nicht (`tb/ap56/run_ap56.py:175-190`); ein
    Vorlauf verdeckt so einen fehlenden rsync von HNAP4PlutoSDR. (3) Der ZIEL-Schutz von `overlay.sh` (`:74-89`) ist
    unvollständig: ein ZIEL, dessen Unterordner `HNAP4PlutoSDR` das nur zu lesende Original ist
    (`/home/kevin/claude-ralph/hnap`), ebenso `/home/kevin/openwifi`, `/home/kevin/claude-ralph/tetra-v2` und PFAD `.`
    werden angenommen. (4) W7b (nur eigene Dateien nach `beginn.merker`) ist in `make all` nur Information und nur in
    `make -C tb/ap56 abnahme` hart (`run_ap56.py:346-354`, `ap56.md` §6); K7 ist in `make all` also nicht hart (bei der
    Abnahme hart nachgeprüft: erfüllt). (5) `ap50_bewertung.py:125` vergleicht `k` und `name`, aber keine Gegenprobe
    prüft `k = K2b` mit falschem `name` (Mutant „nur `k`“ überlebt). (6) Ein PFAD unter einem `build/`-Verzeichnis
    (z. B. `sw/build/arm_static/`) wird wegen `--exclude=build/` (`overlay.sh:118`) stillschweigend nicht übernommen,
    trotzdem Exit 0 `OVERLAY OK`; in `ap56.md` nicht als Grenze genannt. (7) Ungenaue Belege in `ap56.md`: §4 Nr. 1
    („`sort -c` ohne Befund“ gilt nur für die Pfadspalte), §5 („20 Jobs“ stammt aus `tb/ap50/run_ap50.py:26`, nicht aus
    `tb/ap50/RESULT.md:3`), §7 (`fmt` steht in `tb/ap50/ap50_report.py:25-28`, nicht :24-27).~~ **[Korrektur]** AP-56 – im Nachtrag vom 2026-11-25 nachgeschärft und gegengeprüft, alle sieben Befunde behoben; (6) traf im Wortlaut nicht zu (ein PFAD *unterhalb* von `build/` wird übernommen), behoben ist die tatsächliche Lücke (PFAD ist selbst `build/` oder `__pycache__/`: jetzt Exit 1), dazu eine Nachprüfung jedes PFADs mit Exit 4. Einzelheiten und was bewusst offen bleibt: §19.10. Die Zeilenangaben im durchgestrichenen Text meinen die Fassungen vor dem Nachtrag (`scratch/korrektur/schluss/nachtrag/ap56/vorher/`).
    AP-42 – `s3_ap41_lieferumfang` sucht nur Basisnamen, die schon im Grundtext stehen; `s3_ap41_zeitreserve` vergleicht
    nur die Zahlenfolge ohne Beschriftung; `s3_ap41_methodik` ohne Indexbereiche; `s7_streng_w1` ohne Untergrenze des
    Zeitfensters; die erlaubte Zeilenmenge von `s6_ap41_report.py` ist um die Basiszeilen 87, 88, 94, 105, 394
    erweitert (offengelegt, ausgeglichen durch „alte Texte fehlen“). **[Korrektur]** Seit dem Nachtrag (§19.10) schützt `s7_schluss_schutz` den Schreibbereich `final_writes` nur gegen `rtl/` und `board/`; ob er sonst eng genug ist, prüft das Paket nicht (`ap42.md` §8).
    AP-51 – die Reihenfolge „fpga0-Gatter vor `pl_open`“ prüft nichts (Mutant G5: Exit 1 statt 3 bei gesperrtem
    `state` und fehlendem Gerät; der Code ist richtig); `check-clk` und `fec` lesen ihre Zahlen ungeprüft (Aufgabe 9).
    AP-52 – Satz zu X6 in `ap52.md` §10 („Futex-Wort 1“) ungenau (1 oder 2; Prüfung nicht betroffen).
    AP-53 – ein per `-` oder `.IGNORE` ignoriertes `ARM_CHECK` in einzelnen Regeln wird nicht erkannt; `make -C tb/ap53
    k8` endet bis zum AP-50-Neulauf mit Exit 2 (nur Kommentarzeilen 4 und 78 von `sw/Makefile` geändert), das
    Gesamtergebnis in `tb/ap53/RESULT.md` nennt das nicht. **[Korrektur]** Der AP-50-Neulauf ist am Ende des
    Gesamtlaufs gefahren (§19.8); seitdem endet `make -C tb/ap53 k8` mit Exit 0 (5/5) – **[Korrektur]** am 2026-11-26 einmal Exit 2 (in `scratch/ap53/tree` fehlten nach dem Aufräumen der Platte 16 leere Verzeichnisse), seit ihrer Wiederherstellung wieder Exit 0 (§19.10).
    AP-54 – `ap54.md` §8 Zeile 3 belegt das Rücklesen von FIR- und Bandbreitenattributen weiter, als die zitierten
    Zeilen hergeben (die Einschränkung steht im selben Abschnitt); das K2T-Protokoll kürzt Attributnamen; die
    Nachschärfung legte `scratch/abnahme_ap54/__pycache__/mutanten.cpython-312.pyc` in einem Lesebereich ab.
    AP-55 – K2 verfolgt `rmdir` nicht; `k5x_keine_verbotenen_systemctl_befehle` übersieht einen Befehl in
    Anführungszeichen mit nur einer Einheit; `k5x_hnap_pl_ende…` prüft nur Teilzeichenketten; die Belegstelle im
    Kommentar von `hnap-pl@.service` passt für Kode 2 nicht.
    AP-31 (D10) – Felder nur ARCH → YAML, Rücksetzwerte im Text nur für sieben Vorgaben (§6.2 [Korrektur]).
- **Nr. 51** **[Korrektur]** (AP-42) Der R9-Kommentar in `board/scripts/create_bd.tcl:47` nennt `tb/ap41/ap41_check.py:438-450`;
    der Block `d_ps7` beginnt bei 436. Erst beim nächsten Board-Bau berichtigen (jede Änderung an `board/` macht
    `quellen.sha256` ungültig).
- **Nr. 52** **[Korrektur]** **Bezüge auf Arbeitskopien:** `tb/ap51` (T9, `gesund`-Vorgaben), `tb/ap55` K6 und `make -C tb/ap53 all`
    lesen `scratch/korrektur/basis/`, `make -C tb/ap53 k8` liest `scratch/ap53/`; nach dem Abräumen dieser Kopien
    (Schlussprüfung 11 des Korrekturplans, nur auf Wunsch, mit `gio trash`) scheitern diese Prüfungen mangels Bezug.
- **Nr. 53** **[Korrektur]** **Nutzerentscheidungen ohne Simulation vor AP-60/AP-61:** Board, Zeitfenster und Zustimmung für AP-60
    (docs/11 C5; Vorgabe kein Termin); hz12-Firmware als Gegenstelle mit Original-HNAP (docs/11 C7; Vorgabe nicht
    verfolgt). Alle gesetzten Vorgaben: §19.5.
- **Nr. 54** **[Korrektur]** (Nachtrag 2026-11-26, Gesamtlauf Nr. 4) **Pfadlängengrenze der Testbenches.** Einige
    Testbenches halten Dateinamen aus `$value$plusargs("…=%s", …)` in `reg [1023:0]`, also höchstens 128 Zeichen:
    `tb/ap17/tb_ap17.v:43-48`, `tb/ap20/tb_ap20.v:42-43`, `tb/ap20/tb_ap20_misc.v:141`, `tb/ap22/tb_ap22.v:45`,
    `tb/ap23/tb_ap23.v:73-75`, `tb/ap24/tb_ap24.v:289` (in tb/ap26, ap27, ap28 und ap32 512 Zeichen, in den übrigen
    Testbenches mit solchen Dateinamen 1024). Ein längerer Pfad wird abgeschnitten, und `$fopen` scheitert – so ap23 in
    Gesamtlauf Nr. 4 (§19.10): der längste Protokollpfad seiner Mutantenphase hat im Hauptbaum 98 Zeichen, in
    `scratch/korrektur/gesamt/tree` (Wortlaut von Schlussprüfung 2) genau 128, in `scratch/korrektur/gesamt4/tree` 129.
    Ob in Lauf 3 weitere Pfade knapp an der Grenze lagen, ist nicht gemessen. Zurückgestellt: die Testbenches gehören
    abgenommenen Paketen außerhalb aller Schreibbereiche des Korrekturplans, und im Hauptbaum sind die Pfade gut 30
    Zeichen kürzer. Bis zu ihrer nächsten Bearbeitung Baumkopien nicht tiefer als `scratch/korrektur/gesamt/tree`
    anlegen; die Treiber der Gesamtläufe Nr. 5 und 6 prüfen das (`scratch/korrektur/lauf6/gesamtlauf6.sh:58-60`).

### 16.3 Erledigt

- **Nr. 7** `create_clock`-Periode 4 ns für `rx_clk_in_p` auf dem −1-Baustein: **[Stufe 4]** hält nach dem Routen (§4.4, §7).
- **Nr. 11** Summen in §7: **[Stufe 4]** nach dem Routen gemessen (§7); unter der Umbauschwelle.
- **Nr. 13** **[Review]** Wortbreite bzw. Normierung der Sync-Metriken `P`, `Q`, `E` (§6.1) – **[Stufe 1]** erledigt (AP-M3).
- **Nr. 14** **[Review]** MAC ganz ohne Patch: **[Stufe 4]** ja, eigenes `ofdmframesync_destroy` (§9 [Stufe 4], AP-50 F7).
- **Nr. 24** **[Korrektur]** (aus §16.1; AP-42) Ein- und Ausgangsverzögerungen der LVDS-Schnittstelle sind wie bei openwifi/ADI
    nicht vorgegeben (Abgleich zur Laufzeit über IDELAY/`dig_tune`; `report_methodology` TIMING-18, im AP-42-Bau
    32-mal, `methodology.rpt:30`), AP-41 OFFEN 5. Durch die Bauart erledigt: der Treiber stimmt ab, am Gerät bei TETRA
    gemessen `0x006 = 0x02`, `0x007 = 0x50`; die Fensterbreite ist nie gemessen (docs/11:699, B8).
- **Nr. 35** **[Korrektur]** (aus §16.2) Alter Wortlaut, überholt:
    ~~**[Stufe 4] Zeitreserve** nach dem Routen rund +0,25 ns (§7); jede RTL-Änderung verlangt einen neuen `make -C tb/ap41 all`.~~
    ~~Der Rückfall `rx_clk` 8 ns ist nicht vorbereitet (würde `dig_tune` bei 61,44 MS/s nicht mehr abdecken).~~
    Zeitreserve und Rückfall 8 ns heute: der Rückfall `rx_clk` 8 ns ist durch docs/11 B8 verworfen
    (docs/11:402-413, :701: 8 ns deckt den Abgleich nicht). Die Regel „jede Änderung an `board/` oder `rtl/` → neuer
    `make -C tb/ap41 all`“ hat AP-42 mit dem einen Neubau erfüllt; Reserve danach WNS +0,213 ns (`rx_clk`), `clk_fpga_0`
    +0,338 ns, WHS +0,017 ns (§7 [Korrektur]). Die Regel gilt weiter; Frischenachweis `quellen.sha256`.

---

## 17. Konsolidierung nach Stufe 1 **[Stufe 1]**

Stand: 2026-11-23. Grundlage: alle 18 Dateien `docs/abweichungen/*.md`, alle 18 `tb/*/RESULT.md` und die Modulköpfe
aller 26 Dateien `rtl/hnap_*.v`. Fassung vor der Konsolidierung: `fpga/scratch/konsolidierung_stufe1/ARCHITEKTUR.vor_stufe1.md`
(ebenso `IMPLEMENTIERUNGSPLAN.vor_stufe1.md` und die Ersetzungsskripte `ed_*.py`). Die Abweichungsdateien bleiben als Quelle
der Begründungen und Messreihen stehen. RTL, Model, ROMs und Testbenches wurden nicht verändert.

### 17.1 Wo welche Abweichung eingearbeitet ist

| Paket | Inhalt | eingearbeitet in |
|---|---|---|
| AP-00 | `vec2hex.py` (4 Dateien je Vektor: `.hex/.idx/.hdr/.meta`, `--reverse`), `hnap_tb_cmp` (Strom gegen Datei, Maske, Toleranz), `hnap_tb_strobe` (128 fest bzw. 390/391), `lint.sh`, `run_all.sh` | §6 (Konventionen); Einzelheiten nur in `docs/abweichungen/ap00.md` |
| AP-01 | ROM-Formate, Symboltabellen-Bitlage, Projektor 405 Worte, `ilv_base`, Sinus-Begrenzung | §5.3, §6 (Konventionen), §6.1, §6.3, §6.4, §6.5 |
| AP-10 | Ports `byte_data`/`pn_bit`, `init`-Bedeutung, `hnap_scrambler`, kompaktes CRC-Register | §6.3 |
| AP-11 | `hnap_conv_enc` (bitseriell, `out_idx`) | §6.3, §6.4, §7 |
| AP-12 | Adressierung `BASE[mcs] + i`, Lesefreigaben | §6.3 |
| AP-13 | `hnap_symtab`-Schnittstelle, `hnap_cellmap` mit Klasse PRÄAMBEL | §5.3, §6.3 |
| AP-14 | `TWF`, `TW_FILE`, `busy`, `ovf`, 485 Takte | §6.1, §6.3, §7 |
| AP-15 | Latenzen 24/26 und 25 + `FRAC`, Tag, Mantisse/Exponent | §6.3, §7, §6.8 N3 |
| AP-16 | vier Zeitlinien, `tb_stb`, Epochenbereich, Übernahme ≤ 67, `tx_quiet`, PTT-Vorschau | §4.2, §5.2.1, §5.2.2, §8.2, §8.4 |
| AP-17 | Job/Softbit/Byte-Ports, ROM außerhalb, Bytepuffer, 11 593 Takte | §6.6, §7, §6.8 N7 |
| AP-18 | Ports, `job_lce`, Takte je Zelle | §6.6, §7 |
| AP-19 | NCO 6 Takte, Lader mit `n_ref`, Fensterkopie, `job_norm`/`job_from_en`/`job_fft` | §5.4, §6.1, §6.3, §6.5, §7 |
| AP-30 | FIFO-Ports und -Flags, Rechenvorschrift und Nennwerte der Ratenwandler, 134 Takte, Vorfüllung | §4.2, §4.4, §6.2, §7 |
| AP-31 | Fensterbus, Registerfestlegungen, CNT-Belegung, Commit-Fenster/Latch, RXQ-Überlauf, `hnap_txmem`/`usertab`/`rxq_pack` | §6.2, §6.6, §8.1–§8.4 |
| AP-H1 | Harness-Modi `inject`/`synctest`/`vitstress`/`demap`, Kanal, `--syncdump`, `REF/vectors_ext/` (538 Dateien); ungeschriebene Softbits | §11 Nr. 9, §16; Formatbeschreibung nur in `docs/abweichungen/aph1.md` |
| AP-M1 | Sendeformat `FMT_M1`, CORDIC/Dividierer/NCO/Ringpuffer-Model | §6.1, §6.3, §6.4 |
| AP-M2 | Ganzzahl-Demapper, Positionen ab `W`, Erwartungsdateien `m1…m5` | §6.1, §6.6, §11 Nr. 9, §6.8 N2 |
| AP-M3 | Blockexponent, Sync-Metriken, CFO-Feinphase, Kanalschätzung, Entzerrer-Formate, Ablauf UE/BS, Erwartungsdateien `f0…f3` | §5.4, §6.1, §6.5, §7, §11 Nr. 12 |

### 17.2 Widersprüche zwischen den Paketen

„Offen“ heißt: nicht durch Text zu beheben, ein Folgepaket muss entscheiden oder eine Datei ändern.

| Nr. | Widerspruch | Beteiligte | Stand |
|---|---|---|---|
| W1 | **Sendeformat:** das Model (`FMT_M1`) verlangt Zellen s20.8 und Drehfaktoren s20.18; `rtl/rom/const_*.hex` hat s18.6 (36 bit), und ein `twiddle64`-ROM mit `TWF = 18` gibt es in `rtl/rom/` nicht. Der PLAN nannte für AP-01/20/21 noch s18.6 | AP-M1, AP-01, AP-14 → AP-20, AP-21 | **offen:** Inhalte liegen in `tb/apm1/rom_request/`; AP-20/21 binden sie per Dateinamen-Parameter ein, Aufnahme nach `rtl/rom/` (Erweiterung von `tools/gen_roms.py`, danach `make -C tb/ap01 all`) spätestens in AP-40/41 **[Stufe 4] erledigt:** `tools/gen_roms.py` erzeugt die fünf Dateien nach `rtl/rom/`, Datenworte bitgleich zu `tb/apm1/rom_request/` (`tb/ap01` K12); RTL-Vorgaben, Bauskript und Testbenches benutzen `rtl/rom/` (§18.2) |
| W2 | **Symboltabelle und Rollen:** `hnap_symtab` hat einen Eingang `role_ue` für beide Ports (TX-Tabelle = `role_ue`, RX-Tabelle = `~role_ue`); `ROLE`, `hnap_timebase` und AP-40 Nr. 2 verlangen getrennte `role_tx`/`role_rx`. Außerdem zwei Nachschlage-Ports für vier Zeitlinien (tx, pt, lt am Sender; rx) | AP-13 ↔ AP-16, AP-31 → AP-22, AP-27, AP-40 | **offen**, Weg ohne RTL-Änderung in §6.8 N9 (zwei Instanzen) **[Stufe 4] erledigt** (AP-40): zwei Instanzen, Fensterschreiben an beide, gelesen wird die Empfangs-Instanz; bei `CTRL.rst_tx = 1` kein Fensterzugriff (SLVERR) |
| W3 | **Sync-Schwellen:** Register `SYNC_THR` = quadrierte Schwellen u16.6 (32 113, 23 593); Model/`hnap_sync` vergleichen linear mit u21.16 (1 468 006, 1 258 291). Die Registerwerte sind ohne Wurzel nicht umrechenbar | AP-31 ↔ AP-M3 → AP-24, AP-40 | **offen:** `hnap_sync` bekommt lineare Schwelleneingänge (Vorgabe = Model-Konstanten); das Registerformat (`rtl/hnap_regs.yaml`, §8.2, `check_yaml_arch.py` prüft die alten Vorgaben) wird in AP-40 neu festgelegt, danach `make -C tb/ap31 all` **[Stufe 4] entschieden** (AP-40): Registerformat unverändert, `hnap_core` rechnet um (Resetcodes → Model-Konstanten exakt, §8.2 [Stufe 4]); Formatvorschlag offen (§16.2 Nr. 16) |
| W4 | **RSSI-Breite:** ARCH/AP-24-Plan nannten `rssi_e[31:0]`, `hnap_axil_regs` erwartet `sync_e[37:0]` (ungeschoben) | AP-31 ↔ AP-24 | gelöst: `hnap_sync` liefert 38 bit (§6.5, §6.8 N6) |
| W5 | **Indexbreite:** `hnap_timebase` führt `t_abs[47:0]` und erwartet `epoch_t[47:0]`; Model, `hnap_rx_ringbuf` und `hnap_rx_load` rechnen mit 32 bit | AP-16 ↔ AP-19, AP-M3 → AP-24, AP-27 | gelöst durch Festlegung §6.8 N5 (Erweiterung im Zusammenbau); nicht gegeneinander simuliert **[Stufe 4]** im Verbund simuliert: `hnap_rx_chain` liefert die 48-bit-Epoche (AP-27/28/40) |
| W6 | **Abtasttakt:** die Ports von `hnap_rx_ringbuf` und `hnap_rate_tx` heißen `smp_stb`, die Zählerstände gelten aber erst mit `tb_stb` (4 Takte später) | AP-16 ↔ AP-19, AP-30 → AP-21, 27, 32, 40 | gelöst durch Festlegung §4.2, §6.8 N8 **[Stufe 4]** so verdrahtet (`tb_stb` aus `hnap_timebase`, AP-40) |
| W7 | **`RATE_SHIFT`:** Reset-Wert 0 laut `rtl/hnap_regs.yaml`, die Ratenwandler brauchen 13/14 (mit 0 sättigt alles) | AP-31 ↔ AP-30 → AP-40, AP-50 | **offen:** entweder Reset-Wert `0x0E0D` in YAML/RTL (dann `make -C tb/ap31 all`) oder Pflichtschritt der Software; bis dahin setzt jede Testbench mit Ratenwandlern das Register **[Stufe 4] entschieden** (AP-40): Reset bleibt 0, Pflichtschritt der Software (`sw/pl_common.c`, AP-50 K10) |
| W8 | **CORDIC-Betrag:** AP-15 empfiehlt Verbrauchern Mantisse/Exponent (ganzzahliger Betrag unter 2^14 ungenau); `chest.py` und `eq_track.py` benutzen den ganzzahligen `out_mag` (u25), nur `sync.py` Mantisse/Exponent | AP-15 ↔ AP-M3 | kein Bitkonflikt (das Model ist normativ, das RTL bitgleich). Die Beträge sind dort groß (blocknormierter FFT-Ausgang bzw. `Z` ≈ 2^20); bei sehr kleinem `\|Z\|` sinkt die Genauigkeit von `g` |
| W9 | **Taktannahmen:** AP-M3 schätzt je Symbol ≈ 3 500 Takte mit CORDIC ≈ 22 und Divisionen mit 38/41 Schritten; gemessen sind 24/26 und 39/42 (+1 je Auftrag) | AP-M3 ↔ AP-15 → AP-25, AP-26 | Budgets in §7 nachgezogen; AP-26 hält seine Grenze nur mit parallel arbeitendem Dividierer und CORDIC |
| W10 | **Lader und AP-M3:** AP-19 wurde gegen `rx_frontend.load_window` geprüft, bevor AP-M3 abgenommen war | AP-19 ↔ AP-M3 | geprüft: die Definition in `docs/abweichungen/apm3.md` §2 ist die von AP-19 umgesetzte; `rx_frontend.py` ist älter als der Abnahmelauf von AP-19 – kein Widerspruch |
| W11 | **Softbits ab `W`:** PLAN (AP-M2, AP-18) und D09 §7.3 erwarten 127 an den ungeschriebenen Positionen der Basisvektoren; dort stehen bei kleinen Puffern alte Heap-Werte. „QPSK exakt“ gegen `vectors_ext/demap` (Float-Eingang) ist nicht erreichbar (0,23 % der Softbits ±1) | AP-H1 ↔ AP-M2, AP-18 → AP-23 | Ersatz dokumentiert: Basis nur an geschriebenen Positionen, volle Länge gegen `inj_*`; „QPSK exakt“ gilt bei identischem s16.13-Eingang und gegen `r1 → r2`/`b1 → b2` |
| W12 | **Altzellen:** PLAN AP-13/AP-20 verlangen Gleichheit mit `s5`/`s6` „aller Sätze“, ARCH §6.4 sendet leere Zellen als Null – in `ul_mix` weichen 53 Bins ab | AP-13, AP-M1 → AP-20, AP-21, AP-22 | Maske aus den Vektoren (AP-M1 K5) bzw. `COMPAT.ue_no_clear`; im PLAN nachgezogen **[Stufe 4]** `COMPAT.ue_no_clear` nicht umgesetzt; Maske in AP-20/21/22 (53 Zellen in 22 Symbolen) |
| W13 | **Model-Vorgaben gegen PL-Reset:** Model `compat = True`, `extra_step = True`; PL `COMPAT = 0` | AP-M2, AP-M3 → AP-23…28 | Festlegung §6.8 N10 |
| W14 | **Fenster-Zeitverhalten:** `hnap_symtab` antwortet genau 2 Takte nach `xb_sel`; der Slave wartet `XB_TIMEOUT` (255) Takte; Lücken des Adressraums ergeben ohne Antwort SLVERR | AP-13 ↔ AP-31 → AP-40 | verträglich; `hnap_top` muss dekodieren und die Lücken beantworten **[Stufe 4]** `hnap_core` dekodiert und beantwortet die Lücken mit OKAY (§8.1 [Stufe 4]) |
| W15 | **Softbit-Adressen:** `hnap_demap_soft.soft_addr[11:0]` und `hnap_viterbi27.sb_idx[11:0]` adressieren einen Kanal; der Softbuf hat 2 × 4096 + 128 Plätze | AP-17, AP-18 → AP-23 | kein Widerspruch; Bank und Steuerbereich bildet `hnap_softbuf` (§6.8 N7) |
| W16 | **`FRAC = 17`:** `chest.py` braucht `divu(·, ·, 17)`, AP-15 hat 0, 14, 24 bitgenau gefahren | AP-M3 ↔ AP-15 → AP-25 | Parameter ist generisch; AP-25 prüft `FRAC = 17` mit (§6.8 N3) |

### 17.3 Nicht eingearbeitet, weil es Stufe 2 und später betrifft

Die Zeilen der noch nicht vorhandenen Module (`hnap_tx_ctl`, `hnap_tx_coder`, `hnap_mapper`, `hnap_ofdm_tx`,
`hnap_sync`, `hnap_chest`, `hnap_eq_track`, `hnap_ctx_ram`, `hnap_slotctl`, `hnap_cellfifo`, `hnap_softbuf`,
`hnap_descr_crc`, Debug-Module, `hnap_top`) beschreiben weiterhin das Soll; nur ihre Bezüge auf die vorhandenen
Blattmodule und auf das Golden-Model sind nachgezogen. Ihre tatsächlichen Portlisten tragen die Folgepakete bei.
**[Stufe 4] überholt:** alle Module sind vorhanden; Ist-Stand in §3.1, §6.2–§6.9 und §18.

## 18. Konsolidierung nach Stufe 2–4 **[Stufe 4]**

Stand: 2026-11-24. Grundlage: `docs/abweichungen/ap20.md`…`ap28.md`, `ap32.md`, `ap40.md`, `ap41.md`, `ap50.md`, die
OFFEN-Listen der zugehörigen `tb/<paket>/RESULT.md`, die Modulköpfe aller 51 Dateien `rtl/hnap_*.v` und
`board/*.v` sowie der Gesamtlauf `tb/run_all.sh` dieser Konsolidierung (§18.4). Die Abweichungsdateien bleiben als
Quelle der Begründungen und Messreihen stehen; die Tabellen hier nennen nur, wo der Inhalt in ARCH steht.

### 18.1 Wo welche Abweichung eingearbeitet ist

| Paket | Inhalt | eingearbeitet in |
|---|---|---|
| AP-20 | Auftragsports Coder/Mapper, Bitspeicher 16 K × 1 mit zwei Bänken und Bankregel, Zellenformat s20.8, Altzellen nicht nachgebildet | §6.4 [Stufe 4], §17 W12; Ports `ap20.md` §1 (§6.9) |
| AP-21 | Schnittstelle `hnap_ofdm_tx`, Zeitvertrag Auftrag ↔ Symbolperiode, `cell_end`, `tx_wrap`/C-Cast, Präambel-ROM | §6.4 [Stufe 4], §6.8 [Stufe 4] (N1) |
| AP-22 | `hnap_tx_top` (mit `hnap_ptt` und Sende-Symboltabelle), `hnap_tx_ctl` F1–F7, Fehlervektor, Zeitverhalten | §3.1, §6.4 [Stufe 4], §6.9, §7 [Stufe 4] |
| AP-23 | Backend-Modulgrenzen, Kanal-Schnittstelle, `hnap_cellfifo` 512 × 34, `hnap_descr_crc` über `hnap_rxq_pack`, `x_*`-Naht | §6.6 [Stufe 4], §6.8 [Stufe 4] (N7), §8.3 [Stufe 4] |
| AP-24 | `hnap_sync`-Schnittstelle, `start`/`lim`/`stop`, BS-RA-Fenster, lineare Schwellen | §6.5 [Stufe 4], §8.2 [Stufe 4] (`SYNC_THR`) |
| AP-25 | `hnap_chest`-Ports, 3 150 Takte, `div_in_n = 2^23` | §6.5 [Stufe 4], §6.8 [Stufe 4] (N3), §7 [Stufe 4] |
| AP-26 | `hnap_eq_track`, Wortbelegung `hnap_ctx_ram`, kein RSSI/Timing im Kontext, Befehl 3, Zeitbudget | §6.5 [Stufe 4], §7 [Stufe 4] |
| AP-27 | `hnap_rx_top` (UE), Arbiter, UE-Ablauf, Epoche, MCS je Slot, SYNC_LOSS-Regel | §3.1, §6.5 [Stufe 4], §8.2 [Stufe 4], §8.3 [Stufe 4] |
| AP-28 | `hnap_rx_chain` (beide Rollen), `hnap_slotctl_bs`, `CTX_CMD`-Freigabe, `rach_timing < 0`/k·68/Fensterende, BS-Paketköpfe | §3.1, §6.5 [Stufe 4], §8.2 [Stufe 4], §8.3 [Stufe 4], §11 Nr. 11 |
| AP-32 | `hnap_dbg` (Generic), Ringe, Trigger, Einspeisung mit angehaltener Zeit, `lost_hold`-Befund, FEC-Job, TRACE | §6.7 [Stufe 4], §16.2 Nr. 28/29/34 |
| AP-40 | `hnap_core` + `hnap_top`, Verdrahtung, Fensterdekodierung, W1/W2/W3/W7, F1–F10, Kanalmodell | §3.1, §4.2–§4.3 [Stufe 4], §6.7, §6.9, §8.1/§8.2 [Stufe 4], §17.2 |
| AP-41 | Board-Ebene, `hnap_top_bd`, Block-Design, XDC/CDC (Gray-MSB-Quelle), Bauablauf, gemessene Fläche und Timing | §4.4 [Stufe 4], §6.2 [Stufe 4], §7, §16 |
| AP-50 | Andockschicht F1–F13, Kosimulation, MAC ohne Patch, Befund K2b | §2.3 [Stufe 4], §8.4 [Stufe 4], §9 [Stufe 4], §11 Nr. 17, §16.2 Nr. 27, PLAN AP-50 |

### 18.2 W1 erledigt: ROMs des Sendeformats in `rtl/rom/`

- **Generator:** `tools/gen_roms.py` erzeugt zusätzlich `const_{qpsk,qam16,qam64,qam256}_s20p8.hex` (40 bit
  `{I[19:0], Q[19:0]}`, `round(Pegel·α·g_data·8196·256)`) und `twiddle64_tx_s20p18.hex` (40 bit `{cos, sin}` s20.18)
  mit demselben Algorithmus wie die s18.6-/s18.16-Fassungen (mpmath, halb aufrunden), nur mit 8 bzw. 18
  Nachkommabits. `rtl/rom/` hat jetzt 25 `.hex`-Dateien + `roms.meta`.
- **Bitgleichheit nachgewiesen:** die Datenworte aller fünf Dateien (372 Worte) sind textlich identisch mit den
  bisherigen Dateien `tb/apm1/rom_request/` (die aus dem Golden-Model geschrieben werden); verschieden sind nur die
  zwei Kommentarkopfzeilen, die WIDTH/DEPTH-Zeile ist gleich. Die 20 bisherigen Dateien in `rtl/rom/` sind
  bytegleich geblieben. Prüfung dauerhaft in `tb/ap01` **K12**: K12a Konstellationen gegen `tables/const_*.txt`
  (≤ 0,5 LSB) und bitgleich gegen `model/hnap_fxp/tx.py` `FMT_M1.const_rom`; K12b Drehfaktoren gegen float64
  (≤ 0,5 LSB), bitgleich gegen `fft64.twiddle_table(18)` und gegen `twiddle64.hex` (×4, ±2); K12c Pilotwert
  331 751 = Model = `localparam PILOT` in `rtl/hnap_ofdm_tx.v`; K12d Datenworte gleich `tb/apm1/rom_request/`.
  Dazu sechs Negativproben (jede neue Datei mindestens eine), Ladbarkeit mit `$readmemh` und Determinismus wie bisher.
- **Verbraucher umgestellt:** die RTL-Vorgaben waren schon bloße Dateinamen (nur Kommentare in `hnap_fft64.v`,
  `hnap_mapper.v`, `hnap_tx_top.v` nachgezogen); `board/scripts/build_hw.tcl` trägt nur noch `rtl/rom/*.hex` ein
  (Pflichtprüfung der fünf Dateien); Testbenches `tb/ap20` (`CROM_DIR`), `tb/ap21` (`ap21_prep.py`, `run_ap21.py`,
  `synth_ooc.tcl`), `tb/ap22` (`tb_ap22.v`, `run_ap22.py`, `synth_ooc.tcl`), `tb/ap40` (`tb_ap40_core.v`,
  `tb_ap40_top.v`: Überschreibungen entfernt, Vorgaben gelten; `Makefile` synth), `tb/ap50` (`tb_ap50.v`),
  `tb/ap14` (benutzt jetzt `rtl/rom/twiddle64_tx_s20p18.hex`, neuer Vergleich gegen die Model-Fassung). Die
  Protokollgeneratoren von AP-14, AP-21, AP-22, AP-40, AP-41, AP-M1 nennen W1 als erledigt.
- `tb/apm2/rom_request/` (Demapper-Schwellen) liest das RTL nicht per Parameter (Konstanten in
  `hnap_demap_soft.v`); es bleibt Vergleichsquelle von `tb/ap18` K6.

### 18.3 Entscheidungen und Widersprüche aus Stufe 2–4

| Nr. | Widerspruch | Stand |
|---|---|---|
| W17 | **TX-Ausgabe an den DAC:** §4.2 [Stufe 1] empfiehlt Vorfüllung 6 des TX-FIFO; damit hängt die Latenz vom Verhältnis `clk : l_clk` ab | entschieden (AP-40 F5): Ausgabe nach Index mit `TX_DELAY`, §4.2 [Stufe 4] |
| W18 | **Empfangskette:** PLAN/ARCH nennen `hnap_rx_top` (AP-27); die BS-Teile ließen sich ohne Bruch der AP-27-Testbench nicht ergänzen | entschieden (AP-28): `hnap_rx_chain` im Produkt; `hnap_rx_top.v` bleibt liegen, Entfernen offen (§16.2 Nr. 32) |
| W19 | **RA-Auslösung:** §8.4 [Review] „beim DLCTRL-Interrupt von Subframe 0“ | entschieden (AP-50 F2): Subframe 1, §8.4 [Stufe 4] |
| W20 | **Spiegel für die BS-MAC:** §2.3 „ausschließlich aus `SCHED_SNAP`“ (1:1) | entschieden (AP-50 F1): (K, 0), §2.3 [Stufe 4] |
| W21 | **PLAN AP-50 „MAC-Statistik wie `summary.txt`“** gilt für die PL als BS wörtlich nicht (K2b) | Entscheidungsvorschlag K2c in PLAN AP-50 [Stufe 4]; offen (§16.2 Nr. 27); **[Entscheidung 2026-11-26]** entschieden: K2c gilt |
| W22 | **`tx_bit_ram`:** §6.4 nennt 8192 × 1 mit einem Datenbereich | entschieden (AP-20): 16 384 × 1, zwei Bänke, §6.4 [Stufe 4] |
| W23 | **`lost_hold`:** AP-32 braucht einen Eingang an `hnap_timebase`, dessen Portliste fünf Testbenches fremder Pakete binden | offen (§16.2 Nr. 28) |
| W24 | **Kontext „RSSI, Timing“** (§6.5) gegen `eq_track.Ctx` ohne beides | entschieden (AP-26/28): nicht gespeichert, W3 der UL-Pakete = 0, §8.3 [Stufe 4] |
| W25 | **`UE_ID.mcs_dl`** ein Register, die Referenzsätze ändern die MCS je Slot | entschieden (AP-50 F13): ein Register genügt (eine DL-MCS je Nutzer in der MAC) |
| W26 | **`UE_ULCTRL`** ein Register für zwei mögliche ULCTRL je Subframe | entschieden (AP-50 F12), §6.4 [Stufe 4] |
| W27 | **PLAN AP-41 Rückfall `rx_clk` 8 ns** | nicht nötig (4 ns hält, §4.4 [Stufe 4]) |

### 18.4 Gesamtlauf `tb/run_all.sh` der Stufe-4-Konsolidierung

Lauf `bash tb/run_all.sh` am 2026-11-24, 21:12–23:46 Uhr (Wandzeit 155 min, sequenziell, 24 Kerne), nach der Umstellung von §18.2 und während der Bearbeitung dieses Dokuments; Mitschriften `tb/.run_all/<paket>.log`, Ausgabe `scratch/stufe4/run_all.out`. **Ergebnis: 30 von 31 Paketen bestanden, 1 nicht bestanden (AP-50, K2b).** Bewertet wird nur der Exit-Code von `make -C tb/<paket> all`. Kein Paket ist durch die Umstellung der ROMs auf `rtl/rom/` gescheitert; alle von ihr berührten Pakete (AP-01, AP-14, AP-20, AP-21, AP-22, AP-40, AP-41, AP-50) sind gelaufen.

| Paket | Ergebnis | Dauer | Bemerkung |
|---|---|---:|---|
| ap00 | PASS | 0 min 33 s |  |
| ap01 | PASS | 1 min 41 s | mit K12 (FMT_M1-ROMs in `rtl/rom/`, bitgleich), 47 Negativproben, 25 `.hex` |
| ap10 | PASS | 1 min 53 s |  |
| ap11 | PASS | 2 min 12 s |  |
| ap12 | PASS | 1 min 04 s |  |
| ap13 | PASS | 1 min 06 s |  |
| ap14 | PASS | 5 min 39 s | `TWF = 18` jetzt mit `rtl/rom/twiddle64_tx_s20p18.hex`; K10 gleich Model und gleich `tb/apm1/rom_request/` |
| ap15 | PASS | 1 min 16 s |  |
| ap16 | PASS | 7 min 56 s |  |
| ap17 | PASS | 2 min 35 s |  |
| ap18 | PASS | 2 min 02 s |  |
| ap19 | PASS | 4 min 37 s |  |
| ap20 | PASS | 5 min 28 s | Mapper-ROMs aus `rtl/rom/` (`CROM_DIR`) |
| ap21 | PASS | 2 min 38 s | Mapper-/TW-ROM aus `rtl/rom/` |
| ap22 | PASS | 6 min 53 s | ROMs aus `rtl/rom/` |
| ap23 | PASS | 4 min 50 s |  |
| ap24 | PASS | 7 min 22 s |  |
| ap25 | PASS | 4 min 48 s |  |
| ap26 | PASS | 1 min 28 s |  |
| ap27 | PASS | 19 min 54 s |  |
| ap28 | PASS | 8 min 14 s |  |
| ap30 | PASS | 0 min 50 s |  |
| ap31 | PASS | 2 min 35 s | prüft ARCH §8 ~~nach der Stufe-4-Bearbeitung~~ gegen `hnap_regs.yaml`; **[Korrektur]** lief vor dem Endstand der Stufe-4-Fassung (Prüfbefund H3, Vermerk unter der Tabelle) |
| ap32 | PASS | 1 min 35 s |  |
| ap40 | PASS | 24 min 16 s | Testbench-Hüllen ohne ROM-Überschreibung (Vorgaben aus `rtl/rom/`) |
| ap41 | PASS | 7 min 59 s | Board-Build frisch, ROMs nur aus `rtl/rom/` (25 Memory Files); Zahlen §7 |
| ap50 | **FAIL** (rc=2) | 18 min 26 s | **K2b nicht erfüllt** (48 von 49 erfüllt): bekannter Befund, nicht durch W1 verursacht (Ursache §18.3 W21, PLAN AP-50); Messwerte identisch mit dem Abnahmelauf vor der Konsolidierung |
| aph1 | PASS | 0 min 45 s |  |
| apm1 | PASS | 0 min 43 s |  |
| apm2 | PASS | 1 min 14 s |  |
| apm3 | PASS | 1 min 45 s |  |

Nach dem Gesamtlauf zusätzlich (informativ): `make -C tb/ap41 nodbg` (frischer Bau mit `HNAP_DBG = 0`, §7) und `make -C tb/ap40 synth` (Out-of-context-Synthese, Abschnitt 5 von `tb/ap40/RESULT.md`).

**[Korrektur]** (Prüfbefund H3) ap31 lief in diesem Gesamtlauf von 22:46:52 bis 22:49:28; ARCH wurde danach bis 23:56:29
weiter bearbeitet, PLAN bis 23:47:34. Dass ap31 auf dem Endstand der Stufe-4-Fassung besteht, belegt erst die
Stichprobe der Prüfung vom 2026-11-25 (lane B, `HNAP_RUN ap31 PASS rc=0` um 01:06:34, in einer Baumkopie mit
demselben `docs/`). Ein Fehler lag nicht vor. Die Zeile „ap41 … Zahlen §7“ gilt für den Bau vor AP-42; heute liegt in
`tb/ap41/build/out/` der Neubau von AP-42 (§7 [Korrektur]). Den Gesamtlauf nach der Korrektur (ohne ap41/ap42, in
einer Baumkopie) und den Lauf von ap31 auf dem Endstand dieser Fassung nennt §19.


---

## 19. Korrektur nach dem Abgleich mit TETRA-V2 **[Korrektur]**

Stand: 2026-11-25, **[Korrektur]** Nachtrag 2026-11-25/26 in §19.10. Grundlage: `scratch/korrektur/KORREKTURPLAN.md` (maschinenlesbar `korrekturplan.json`),
`scratch/korrektur/wf_umsetzung_ergebnis.json` (Umsetzung und unabhängige Abnahme je Paket),
`scratch/korrektur/wf_nachschaerfung_ergebnis.json` (Nachschärfung mit Gegenprüfung), `docs/abweichungen/ap42.md`,
`ap51.md`…`ap56.md`, `tb/ap42`, `tb/ap51`…`tb/ap56/RESULT.md`, `scratch/korrektur/schluss/SCHLUSSPRUEFUNG.md` und die
Prüfbefunde der Stufe-4-Konsolidierung (`scratch/korrektur/wf_pruefung_plan_ergebnis.json`). **Am Gerät ist nichts
davon gelaufen**; alle Aussagen beruhen auf Simulation, Attrappen, Quelltextprüfungen und dem einen Vivado-Bau.

### 19.1 Anlass

`docs/11_abgleich_tetrav2_libresdr.md` (2026-11-24) hat den HNAP-Board-Stand mit dem seit 2026-10-15 auf demselben
LibreSDR laufenden TETRA-V2 und mit hz12/libresdr verglichen: 6 Fehler (F1–F6), 11 Risiken (R1–R11), 15 bestätigte
Punkte (B1–B15) und 7 Chancen (C1–C7). Der Korrekturplan (Workflow `wf_e6e414d2-221`: Planer, zwei Kritiker,
Endfassung; 32 Kritikpunkte übernommen) setzt die ohne Gerät umsetzbaren Befunde in sieben Paketen und vier Wellen um:
W0 AP-56; W1 AP-42 ∥ AP-51 ∥ AP-52; W2 AP-53 ∥ AP-54; W3 AP-55. Regeln: `rtl/` bleibt unverändert; genau ein
Vivado-Bau (AP-42); AP-50 läuft nur in Overlay-Kopien (Basis plus eigene Dateien, `scratch/korrektur/overlay.sh`) und
wird einheitlich mit `scratch/korrektur/ap50_bewertung.py` bewertet; schwere Läufe nur nacheinander unter
`flock scratch/korrektur/schwer.lock`.

### 19.2 Pakete und Ergebnis

Prüfungen = `HNAP_TB_RESULT … checks=N failed=0` von `make -C tb/<paket> all` (bei der Abnahme → Endstand nach der
Nacharbeit bzw. Nachschärfung). Nacharbeitsrunden laut `wf_umsetzung_ergebnis.json` (`rounds`). Alle sieben Pakete
sind abgenommen (`final: bestanden`, `status: erfuellt`).

| Paket | deckt | Inhalt | Prüfungen | Nacharbeit | Nachschärfung | Belege |
|---|---|---|---|---|---|---|
| AP-56 | – | W0: Merkerdatei `beginn.merker`, geprüfte Basiskopie von F (4656 Dateien = `sha_quellen_nach.txt`) und HNAP4PlutoSDR, Sperre `schwer.lock`, `overlay.sh`, `ap50_bewertung.py`, K2b-Bezug `ap50_k2b.json` | 27 (K1–K7); **[Korrektur]** Nachtrag: 40 (38 hart) | 0 Runden | ~~keine (nicht im Nachschärfungslauf); 7 kleine Abnahmebefunde offen (§16.2 Nr. 50)~~ **[Korrektur]** im Nachtrag: 7 Abnahmebefunde behoben, Gegenprüfung mit Nacharbeit (Fehler B-1 im neuen ZIEL-Schutz behoben); Mutanten 45 von 47 (2 gleichwertig) (§19.10) | `tb/ap56/RESULT.md:3-8`, §8, §9; `ap56.md` §11, §12; Schlussprüfung P7: 27/0 |
| AP-42 | F6, C2, R6, R9 | Stiftebene (§6.2 [Korrektur]): `PTT_GPIO_CTL0 = 0`, `ptt_ext` an G15, DAC5311 an H18/F19/F20, R9-Kommentar, `report_io`, Frischenachweis `quellen.sha256`; der einzige Vivado-Bau (`AP41_RESULT PASS failed=0 of 55`) | 51 → 61 (K1–K11) → **[Korrektur]** 71 (Nachtrag) | 0 Runden | 4 Punkte: 2 Prüflücken geschlossen, 1 Prozesshinweis, 1 begründet offen (+10 Prüfungen); offen §16.2 Nr. 50, 51; **[Korrektur]** Nachtrag: S7 lässt `final_writes` zu, `s7_schluss_schutz` und 9 Gegenproben (+10), Mutanten 28/28 (§19.10) | `tb/ap42/RESULT.md`, `ap42.md` §4, §7; K11 im Wortlaut nur mit dem Vorgänger AP-56 erfüllbar (offengelegt, `ap42.md` §3 Nr. 2); Schlussprüfung P3: 61/0, nach der Dokumentkonsolidierung Exit 2 (S7), **[Korrektur]** im Nachtrag 71/0 (§19.7, §19.10) |
| AP-51 | F3, F4, R1, C3, R11 | `hnapctl adi-setup`, `adi-dump`, `gesund`, `rf` mit Rücklesen, fpga0- und ID-Gatter, SLVERR-Schutz (§8.2, §9 [Korrektur]) | 53 → 66 → 73 (K1–K12; 24 Mutanten) | 1 Runde (5 Mängel, `ap51.md` §9) | 2 Prüflücken geschlossen (+7) | AP-50-Neulauf (Overlay): `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/…` (`scratch/ap51/ap50_bewertung.txt`) |
| AP-52 | R5, F5, F4, C6 | Funkfaden `pl_radio_worker`, `gain_control_mode` einmal, TX2 nie, `pl_adi_setup` entfernt, Software-Taktwächter (§4.3, §9 [Korrektur]) | 37 → 45 (K1–K12; 14 Mutanten) | 0 Runden | 4 Prüflücken geschlossen (+8) | `tb/ap52/RESULT.md:6`, `ap52.md` §10 |
| AP-53 | R8 | `make -C sw arm-static`: statisch, armv7-a, Vitis-gcc 11.2.0 mit Triplett-/Versionsprüfung (§9 [Korrektur]) | 40 → 52 (K1–K9); `make k8` 5 (vor der Nachschärfung) | 0 Runden | 4 Punkte (+12) | AP-50-Neulauf (Overlay): `AP50_BEWERTUNG PASS pruefungen=49 …` (`scratch/ap53/ap50_bewertung.txt`); `k8` siehe §16.2 Nr. 50 |
| AP-54 | F1, F2, F5, R1–R4, R6, C1–C3 | `sw/hnap_up.sh` neu (POSIX) nach `tetra_hochlauf.sh`, Folge H1–H10 (§9 [Korrektur]) | 624 → 739 (K1–K10, dazu K2T, K11) | 0 Runden | 4 Prüflücken geschlossen (+115); `hnap_up.sh` unverändert | `tb/ap54/RESULT.md:6-8`, `ap54.md` §8 |
| AP-55 | C4, R7, R10 | `sw/inbetriebnahme/` (ANLEITUNG H0–H12, M1–M7; `h0_inventur.sh`, `messpunkte.sh`, `uebertrage.sh`), `sw/deploy/` (systemd-Vorlagen), DT-Kopf (§9 [Korrektur]) | 84 → 107 (K1–K8; Mutanten 28 → 41) | 0 Runden | 5 Abnahmepunkte in 11 Einzelpunkten, davon 3 Produktkorrekturen (`uebertrage.sh`, `h0_inventur.sh`), 1 begründet offen (E1–E3); +23 Prüfungen | `tb/ap55/RESULT.md:8-10`, `ap55.md` §10 |

Die volle AP-50-Kosimulation lief nur in Overlay-Kopien (AP-51, AP-53) und ~~läuft~~ **[Korrektur]** lief im
Gesamtlauf (§19.8: `AP50_BEWERTUNG PASS`, dazu ein weiteres Mal in `scratch/ap53/tree` für `make -C tb/ap53 k8`, das
seitdem Exit 0 meldet – am 2026-11-26 einmal Exit 2, nach einer Wiederherstellung wieder Exit 0, §19.10); sie verlangt genau K2b als nicht erfüllt (§16.2 Nr. 27). **[Korrektur]** Ebenso in Gesamtlauf Nr. 6 (Teil 2): `AP50_BEWERTUNG PASS pruefungen=49`, nur K2b nicht erfüllt (§19.10).

### 19.3 Zuordnung der Befunde

Nach `KORREKTURPLAN.md` „Einordnung aller Befunde“ (`KORREKTURPLAN.md:518-560`); umgesetzt heißt: ohne Gerät
umgesetzt und geprüft, die Wirkung am Gerät steht in §16.1.

| Befund | Einordnung | Paket bzw. Ort |
|---|---|---|
| F1 Treibermodul nicht geladen | Paket | AP-54 (`treiber` idempotent, `insmod` über `HNAP_INSMOD`) |
| F2 Zweifach-Laden nicht in der erprobten Folge | Paket | AP-54 (Laden #1 → Treiber → stumm → Konfiguration → Laden #2 → stumm + Konfiguration → ADI-Kerne; `--twice` entfällt) |
| F3 RSTN der ADI-Kerne nie gelöst | Paket | AP-51 (`hnapctl adi-setup`), Aufruf AP-54 H7 |
| F4 `devmem` fehlt im Abbild | Paket | AP-51 (einziger Codepfad), AP-52 (`pl_adi_setup` entfernt), AP-54 (kein `devmem`) |
| F5 TX1/TX2 beim Hochlauf nicht stumm | Paket | AP-54 (−89 dB nach dem Treiber, nach Laden #2, bei jedem Abbruch, sofern `ad9361-phy` existiert, in `stopp`), AP-52 (`pl_radio` schreibt nie `out_voltage1`) |
| F6 „PTT-Stift“ T10 = CTRL_IN0 | Paket | AP-42 (`PTT_GPIO_CTL0 = 0`, `ptt_ext` an G15, `PTT_EXT_G15 = 0`) |
| R1 Kanalwert `0x251` | Paket | AP-51 (`0x51`, ohne IQ-Korrektur) + AP-54 (M2, M2b) |
| R2 Neubinden | Paket | AP-54 (Erfolg nur an `ad9361-phy`, kein Lösen, kein `cf_axi_adc`) |
| R3 Rücklesen der Rate genau | Paket | AP-54 (±100 Hz mit Ziffernprüfung) |
| R4 FIR bei 2,048 MS/s nie betrieben | Paket (Code) + nur am Gerät | AP-54 (FIR-Fehler = Abbruch 7, M3), Formular AP-55; Messung M3 am Gerät |
| R5 sysfs im SCHED_FIFO-Faden | Paket | AP-52 (Funkfaden) |
| R6 Frequenzablage ohne VCXO | Paket + nur am Gerät | AP-42 (Stifte), AP-54 (H8 `--vcxo`); Wirkung M5 am Gerät |
| R7 UIO/DT/IRQ ohne Vorbild | Paket + nur am Gerät | AP-55 (H0-Inventur, DT-Kopf, `-d mem`); UIO und IRQ am Gerät |
| R8 PS-Software dynamisch | Paket | AP-53 (`make arm-static`) |
| R9 PS7-Bank 1 mit 1,8 V | Paket | AP-42 (nur Kommentar; Wert bleibt, wirkt nur mit eigenem FSBL) |
| R10 LO-Restträger des UE | nur am Gerät | M4 in AP-61, Formularzeile AP-55; danach Entscheidung über eine Endstufe mit PTT an G15 |
| R11 SLVERR bei Zeitüberschreitung | zurückgestellt | RTL unverändert, Schutz in `hnapctl` (AP-51), §16.2 Nr. 47 |
| C1 Hochlaufskript nach TETRA | Paket | AP-54 |
| C2 VCXO-Abgleich über DAC5311 | Paket | AP-42 (Stifte, EMIO 51–53) + AP-54 (Rahmen Wert << 6, MSB zuerst, GPIO 1011–1013) |
| C3 Gesundheitsgatter vor `rf on` | Paket | AP-51 (`hnapctl gesund`) + AP-54 (H9, Abbruch 10) |
| C4 Betrieb über systemd | Paket | AP-55 |
| C5 zwei Boards als BS/UE-Paar | Nutzerentscheidung | §19.5 Nr. 2 |
| C6 taktgesteuertes Sendetor | Paket (Software) + zurückgestellt (RTL) | AP-52 (Taktwächter); RTL-Tor §16.2 Nr. 46 |
| C7 hz12 als Gegenstelle | Nutzerentscheidung | §19.5 Nr. 7 |
| ARCH §16.2 Nr. 9, 10, 12, 17, 19, 27, 32, 33 | Nutzerentscheidung | §16.2 je Nummer, §19.5 |
| ARCH §16.2 Nr. 16, 28, 29, 30, 31, 34 | zurückgestellt | §16.2 je Nummer (Begründung dort) |
| ARCH §16.2 Nr. 35 | erledigt | §16.3 Nr. 35 (docs/11 B8; Neubau AP-42) |

### 19.4 Bau-Zahlen vorher/nachher

Der eine Vivado-Bau (AP-42): WNS +0,247 → **+0,213 ns** (`rx_clk` +0,260 → +0,213 ns, `clk_fpga_0` +0,247 → +0,338 ns),
WHS +0,014 → **+0,017 ns**, 0 verletzte Endpunkte; Slice-LUT 21 193 → **21 183 (39,82 %)**, FF 21 558 → 21 557,
DSP 35, Block-RAM 55,5 Kacheln unverändert; Bonded IOB 55 → 59. Tabelle mit Belegen: §7 [Korrektur]. Bitstrom
`tb/ap41/build/out/hnap_libresdr.bit` (SHA-256 `583fa237…`), `.bit.bin` (`79b10e90…`), `.xsa` (`9ab8e074…`); gültig,
solange `cd F && sha256sum -c --quiet tb/ap41/build/out/quellen.sha256` besteht (81 Einträge).

### 19.5 Nutzerentscheidungen und gesetzte Vorgaben

Nach `KORREKTURPLAN.md` „Entscheidungen des Nutzers“ (`KORREKTURPLAN.md:562-593`). Die Pakete sind nach diesen
Vorgaben umgesetzt; jede Vorgabe gilt, bis der Nutzer anders entscheidet.

1. **AP-50 K2b auf K2c umstellen?** **[Entscheidung 2026-11-26]** Nutzer: ja – K2c gilt für die BS-Rolle, AP-50 gilt als abgenommen; nur als Entscheidung, die Prüfskripte bleiben unverändert. Bis dahin Vorgabe: nein. K2b bleibt im Wortlaut, `make -C tb/ap50 all` endet mit Exit ≠ 0,
   AP-50 bleibt **nicht abgenommen** (§16.2 Nr. 27); `tb/run_all.sh` meldet dauerhaft FAIL für ap50, erwartet, solange
   nur K2b betroffen ist.
2. **Board, Zeitfenster und Zustimmung für AP-60 (docs/11 C5)?** Vorgabe: kein Termin. Vorschlag: Board 1 (VCTCXO mit
   DAC5311, docs/11:509; Wert 141 nach `TV2/docs/spec/01_PLATFORM.md:2345-2349`), externe 10-W-Endstufe abgeklemmt, TETRA nur angehalten, nicht deaktiviert; ein
   Neustart bringt TETRA zurück. Ohne diese Entscheidung können AP-60 und alle Punkte aus §16.1 nicht beginnen.
3. **TX1-Startpegel von `hnap_up.sh`?** Vorgabe: −60 dB (Vorgabe von `-t`, docs/11:854); die Anleitung beschreibt das
   schrittweise Erhöhen.
4. **PTT-Ausgang G15 im Zustand „aus“?** Vorgabe: konstant 0 (`PTT_EXT_G15 = 0`; Ruhepegel von `ptt_o` bei `PTT.pol = 0`).
5. **`lost_hold`-Patch (§16.2 Nr. 28) mit AP-42 bündeln?** Vorgabe: nein, zurückgestellt bis vor AP-61.
6. **Lizenz des HNAP-FPGA-Teils (§16.2 Nr. 9)?** Vorgabe: offen, keine Änderung.
7. **hz12-Firmware als Gegenstelle mit Original-HNAP (docs/11 C7)?** Vorgabe: nicht verfolgt; Gegenstelle ist ein
   zweites LibreSDR mit dieser PL-PHY.
8. **VCXO-Wert je Board?** Vorgabe: Board 1 `--vcxo 141`; Board 2 ohne `--vcxo` (TCXO); die Ablage von Board 2 misst M5.
9. **Umfang: §16.2 Nr. 10, 12, 17, 19, 33 jetzt als eigene Pakete?** Vorgabe: nein, nicht Teil dieses Korrekturplans.
10. **`rtl/hnap_rx_top.v` entfernen (§16.2 Nr. 32)?** Vorgabe: behalten.

Aus den Paketen neu zur Entscheidung gestellt (Vorgabe jeweils „nicht umgesetzt“): E1–E3, Automatismen gegen TETRA
bzw. für das Dämpfen (AP-55, §16.2 Nr. 48); `-Wextra` als harte Schranke im ARM-Bau (AP-53, §16.2 Nr. 49).

### 19.6 Prüfbefunde der Stufe-4-Konsolidierung (A1–A4, H1–H4, D1–D11)

| Befund | Inhalt (kurz) | behandelt in |
|---|---|---|
| A1 | Leser von `tb/*/rom_request/` falsch angegeben | §3.1, §6 Vorspann [Korrektur] |
| A2 | K12d wurde bei fehlendem `tb/apm1/rom_request/` zu „PASS info“ | `tb/ap01/check_roms.py` (hartes FAIL), Nachweis und Lauf `tb/ap01/RESULT.md` §7, `docs/abweichungen/ap01.md`, PLAN AP-01 |
| A3 | verwaiste leere Datei `X5_late_b.chk` | mit `gio trash` in den Papierkorb gelegt; §3.1 |
| A4 | Vivado-Rest `rtl/rom/.Xil` | bleibt; Ursache benannt §3.1, Abhilfe §16.2 Nr. 44 |
| H1 | „599 Endpunkte“ sind 599 Übergänge / 636 Endpunkte | §4.4 [Korrektur], nachgezählt am AP-42-Bau; `tb/ap41/RESULT.md:79,324` und `docs/abweichungen/ap41.md:120,156` sagen weiter „599 Endpunkte“ (gemeint: Übergänge) und werden laut Befund erst bei der nächsten Bearbeitung von AP-41 angepasst |
| H2 | `summary.txt` `lut` = LUT-Primitive | §7 [Korrektur], §16.2 Nr. 45 |
| H3 | ap31 lief vor dem Endstand der Stufe-4-Fassung | §18.4 [Korrektur]; Lauf auf dem Endstand dieser Fassung §19.9 |
| H4 | Schreiben in `rtl/rom` während des Gesamtlaufs | §3.1, §16.2 Nr. 44 |
| D1 | AP-50 als „abgenommen“, M6 als „erreicht“ geführt | Kopf, §16.2 Nr. 27; PLAN Kopf, AP-50, §5 |
| D2 | CDC-Tabelle §4.4 veraltet | §4.4 Tabelle |
| D3 | Leser von `tb/*/rom_request` (= A1) | §3.1, §6 Vorspann |
| D4 | Sync-Ereignis type 7 nicht erzeugt | §6.6, §8.3, §16.2 Nr. 42 |
| D5 | `COMPAT` Bit 2 und 8 ohne Wirkung | §8.2, §11 Nr. 4/8, §16.2 Nr. 43 |
| D6 | Altaussage „MAC-Patch nötig“ | §9 |
| D7 | unmarkierte Altaussagen in §5/§6 | §6.3 (a), §6.8 N3 (b), §6.5 (c), §6.2 (d, f), §5.2.1 (e) |
| D8 | N6/N7 fälschlich AP-40 zugeschrieben | §6.8 [Stufe 4] |
| D9 | Portlisten `hnap_slotctl(_bs)`, offene Diagnoseausgänge | §6.9 |
| D10 | Prüfumfang von `tb/ap31` überzeichnet | §6.2 (`hnap_axil_regs`), §8.2 [Stufe 4], §16.2 Nr. 50 |
| D11 | `hnap_cellmap` in den Ablaufsteuerungen fehlte | §3.1 |

### 19.7 Schlussprüfung im Hauptbaum

`scratch/korrektur/schluss/SCHLUSSPRUEFUNG.md` (2026-11-25, 13:27–13:34): alle bewerteten Punkte erfüllt – P1 keine
Vivado-Prozesse, `run_all`/Vtb nur vom Gesamtlauf; P3 `make -C tb/ap42 all` Exit 0 (61/0), `quellen.sha256` 81 OK,
`summary.txt` `result=bit_ok`, WNS 0,213, WHS 0,017; P4 `make -q -C sw arm-static` Exit 0, alle vier Programme
„ELF 32-bit LSB … ARM, EABI5 … statically linked“, kein INTERP/DYNAMIC, `Tag_CPU_arch: v7`; P6 Quelltreue
(`sha_ende.txt`, 4709 Zeilen: 19 geändert, 53 neu, 0 entfernt, 0 Verstöße; `rtl/` 115/115 gleich); P7 `make -C tb/ap56
all` 27/0; P8 Fremdbäume unverändert; P9 Schnittstellenabgleich `hnap_up.sh`/`hnapctl`/ANLEITUNG/Einheiten/
`uebertrage.sh` inklusive Trockenlauf mit `BOARD=192.0.2.1` (keine echten Netzaufrufe); Z1, Z2. Hinweise dort (in der Schlussprüfung „H1–H5“ genannt; hier „Hinweis 1–5“,
damit sie nicht mit den Prüfbefunden H1–H4 aus §19.6 und den Inbetriebnahmeschritten H0–H12 verwechselt werden):
Hinweis 1 – die `.pyc` unter `tb/ap41/__pycache__` ist älter als `ap41_report.py` und wird beim nächsten `make -C tb/ap41 …` neu
geschrieben (erwartete Änderung); Hinweis 2 – die `run_all`-Prozesse des Gesamtlaufs laufen mit dem Hauptbaum als
Arbeitsverzeichnis (unschädlich, nur absolute Pfade); Hinweis 3 – für `iqcap`, `iqplay` und `.xsa` gibt es erst dort einen
Bezugswert; Hinweis 4 – Schlussprüfung 2 und 5, der Gesamtlauf-Teil von 4 und `make -C tb/ap53 k8` hängen am Gesamtlauf
(§19.8; **[Korrektur]** inzwischen gefahren, Ergebnis dort; maßgeblich ist Gesamtlauf Nr. 6, §19.10); Hinweis 5 – dünn besetzte Dateien unter `scratch/abnahme_ap54` und `scratch/ap54` nur sparse-fähig sichern,
und `gio trash` gibt erst nach dem Leeren des Papierkorbs Platz frei.

**[Korrektur]** **Schlussprüfung 3 seit der Dokumentkonsolidierung.** `make -C tb/ap42 all` bestand um 13:28 mit 61/0
(P3 oben, `scratch/korrektur/schluss/p3_make_ap42.log`), also **vor** der Dokumentkonsolidierung. ~~Seitdem endet er~~ **[Korrektur]** Danach endete er bis zum Nachtrag (§19.10) mit
Exit 2 und genau einem FAIL, S7 `s7_nur_erlaubte` (~~`tb/ap42/run_ap42.py:737-770`~~ **[Korrektur]** damals `scratch/ap42/nachtrag/vorher/run_ap42.py:737-770`, heute `tb/ap42/run_ap42.py` `s7_teile` :818-838 und `s7_auswerten` :847-897: jede Datei außerhalb von `scratch/`,
die neuer als `beginn.merker` ist, muss im Schreibbereich eines Korrekturpakets liegen). Erneut gefahren im Abschluss
(2026-11-25 17:33:39–17:33:52, `scratch/korrektur/schluss/abschluss/ap42_make.log`): Exit 2, `HNAP_TB_RESULT ap42 FAIL
checks=61 failed=1`, die übrigen 60 Prüfungen PASS (darunter S3 `s3_quellen_aktuell` 81 OK, `k2_summary` `bit_ok`,
WNS 0,213, WHS 0,017; S5 `rtl/` unverändert; `s7_streng_w1` PASS). Die 978 beanstandeten Dateien fallen sämtlich in
erwartete Gruppen (`scratch/korrektur/schluss/abschluss/s7_zuordnung.out`): die vier Dokumente, `UEBERGABE.md`,
`docs/abweichungen/ap01.md`, `tb/ap01/check_roms.py` und `tb/ap01/RESULT.md` (A2), `tb/ap01/build/` (139 Dateien) und
`tb/ap31/build/` (831) aus den Prüfläufen der Dokumentkette. Die Dokumentänderungen der Schlusskonsolidierung hat der
Korrekturplan so nicht vorhergesehen (S7 ~~kennt~~ **[Korrektur]** kannte bis zum Nachtrag nur die Schreibbereiche der sieben Pakete); das Kriterium ist nicht
geändert. ~~Wie Schlussprüfung 3 künftig geführt wird, entscheidet der Nutzer.~~ **[Korrektur]** Gelöst im Nachtrag (§19.10): Der Korrekturplan hat jetzt einen Schreibbereich der Schlusskonsolidierung (`final_writes`), S7 lässt ihn zu; `make -C tb/ap42 all` endete danach mit Exit 0 (71/0, 2026-11-25 21:28 und 21:37). Für die Begrenzung der Rechenlast vom 2026-11-26 ist der Bereich ein zweites Mal ergänzt (§19.10); den Lauf auf dem Endstand nennt der Nachtrag in `scratch/korrektur/schluss/ABSCHLUSS.md`.

### 19.8 Gesamtlauf nach der Korrektur

**[Korrektur]** (Nachtrag) Dieser Abschnitt beschreibt den dritten Anlauf (Lauf 3); maßgeblich ist seit dem Nachtrag Gesamtlauf Nr. 6, gefahren in zwei Teilen und mit offengelegten Abweichungen vom Wortlaut von Schlussprüfung 2 (§19.10). **[Korrektur]** **Ergebnis** (Schlussprüfung 2, `KORREKTURPLAN.md:598`). Auswertung
`scratch/korrektur/gesamt/ERGEBNIS.md`; Rohdaten `ERGEBNIS.tsv`, `gesamtlauf.out`, `logs/`, `logs/wiederholung/`,
`ergebnisse/` im selben Verzeichnis. **Datum:** 2026-11-25, dritter Anlauf 14:45:03–17:12:16, regulär beendet
(`ENDE.txt`; letzte Zeile `GESAMTLAUF_ENDE`, `gesamtlauf.out:140`). **Ort:** Baumkopie `scratch/korrektur/gesamt/tree`
(Stand 08:21:37, `KOPIE_ERSTELLT.txt`) mit der HNAP4PlutoSDR-Kopie als Schwester; Paketliste: alle 36 Verzeichnisse
unter `tb/` mit Makefile **außer ap41 und ap42** (kein zweiter Vivado-Bau, kein abgenommenes `RESULT.md` im Hauptbaum
überschrieben). Treiber `scratch/korrektur/gesamt/gesamtlauf.sh` unter `flock schwer.lock`: Bahn A (21 Pakete) und
Bahn B (9) gleichzeitig, danach ap51…ap56 einzeln (E), je Paket `tb/run_all.sh -d tree/tb <paket>` in eigener
systemd-Scope; danach die Wiederholung (W) und AP-53 K8 im Hauptbaum.

**Im ersten Durchgang liefen alle 36 Pakete: 34 PASS, 2 FAIL – ap50 (erwartet) und ap22 (nicht erwartet).** Die
Erwartung des Korrekturplans „alle Pakete PASS (darunter ap51–ap56) außer ap50“ ist damit **im ersten Durchgang nicht
erfüllt**. ap22 scheiterte an genau einer von 384 Prüfungen (Ursache unten) und bestand in der Wiederholung allein
vollständig; eine Wiederholung sieht der Wortlaut von Schlussprüfung 2 nicht vor. Ergebniszeilen aus
`logs/<paket>.log` (Abgleich `ERGEBNIS.tsv` ↔ Protokolle: 0 Abweichungen, `ERGEBNIS.md` §1):

| Paket | Bahn | Ergebnis | s | Beleg (Ergebniszeile) |
|---|---|---|---:|---|
| ap00 | A | PASS | 43 | `HNAP_TB_RESULT ap00 PASS` (`ap00.log:77`) |
| ap01 | A | PASS | 106 | `AP-01: 0 nicht erfuellt` (`ap01.log:11`) – Fassung vor der Dokumentkonsolidierung, s. u. |
| ap10 | A | PASS | 122 | `ap10.log:257` |
| ap11 | A | PASS | 176 | `ap11.log:200` |
| ap12 | A | PASS | 130 | `ap12.log:291` |
| ap13 | A | PASS | 140 | `ap13.log:252` |
| ap14 | A | PASS | 542 | `ap14.log:187` |
| ap15 | A | PASS | 101 | `ap15.log:107` |
| ap16 | A | PASS | 733 | `ap16.log:520` |
| ap17 | A | PASS | 173 | `checks=84 failed=0` (`ap17.log:87`) |
| ap18 | A | PASS | 157 | `ap18.log:192` |
| ap19 | A | PASS | 429 | `ap19.log:216` |
| ap20 | A | PASS | 448 | `pruefungen=322` (`ap20.log:338`) |
| ap21 | A | PASS | 192 | `pruefungen=333 fehlgeschlagen=0` (`ap21.log:336`) |
| **ap22** | A | **FAIL** (rc 2) | 487 | `HNAP_TB_RESULT ap22 FAIL pruefungen=384 fehlgeschlagen=1` (`ap22.log:387`); nur `K0 c_empfaenger_vorhanden` (`ap22.log:5`) |
| ap23 | A | PASS | 301 | `checks=36 failed=0` (`ap23.log:52`) |
| ap24 | A | PASS | 443 | `0 Kriterien nicht erfuellt` (`ap24.log:17`) |
| ap25 | A | PASS | 286 | `AP25_RESULT PASS` (`ap25.log:103`; „P1 FAIL“ ist reine Protokollprüfung, bekannter Fall AP-M3 C1) |
| ap26 | A | PASS | 87 | `27 Pruefungen, 0 fehlgeschlagen` (`ap26.log:177`) |
| ap27 | A | PASS | 1321 | `15 Kriterien, 0 nicht erfuellt` (`ap27.log:18`) |
| ap28 | A | PASS | 508 | `21 Kriterien, 0 nicht erfuellt` (`ap28.log:24`) |
| ap30 | B | PASS | 53 | `ap30.log:122` |
| ap31 | B | PASS | 160 | `HNAP_AP31_RESULT PASS` (`ap31.log:60`) – Fassung von §8 vor der Dokumentkonsolidierung, s. u. |
| ap32 | B | PASS | 101 | `checks=261 failed=0` (`ap32.log:275`) |
| ap40 | B | PASS | 1823 | `checks=49 failed=0` (`ap40.log:129`) |
| **ap50** | B | **FAIL** (rc 2, erwartet) | 1391 | 49 Prüfungen, nicht erfüllt nur K2b (`ap50.log:62,95`); `AP50_BEWERTUNG PASS` |
| aph1 | B | PASS | 109 | `15 Kriterien erfüllt, 0 nicht erfüllt` (`aph1.log:18`) |
| apm1 | B | PASS | 50 | `13 von 13 Kriterien` (`apm1.log:51`) |
| apm2 | B | PASS | 77 | `15 Kriterien, 0 nicht erfüllt` (`apm2.log:34`) |
| apm3 | B | PASS | 179 | `GESAMT: bestanden` (`apm3.log:21`) |
| ap51 | E | PASS | 52 | `checks=73 failed=0` (`ap51.log:78`) |
| ap52 | E | PASS | 115 | `checks=45 failed=0` (`ap52.log:48`) |
| ap53 | E | PASS | 40 | `checks=52 failed=0` (`ap53.log:59`) |
| ap54 | E | PASS | 115 | `checks=739 failed=0` (`ap54.log:755`) |
| ap55 | E | PASS | 74 | `checks=107 failed=0` (`ap55.log:111`) |
| ap56 | E | PASS | 94 | `checks=27 failed=0` (`ap56.log:30`) |
| ap22 (Wiederholung, allein) | W | PASS | 420 | `HNAP_TB_RESULT ap22 PASS pruefungen=384 fehlgeschlagen=0` (`logs/wiederholung/ap22.log:387`) |
| ap53 K8 (Hauptbaum) | K8 | PASS | 944 | `HNAP_TB_RESULT ap53-k8 PASS checks=5 failed=0` (`logs/ap53_k8.log:9`) |

**ap50:** FAIL rc=2 wie erwartet. `ap50_bewertung.py` lief auf `tree/tb/ap50/build/summary.json`, bevor der Treiber
`build/` abräumte (Datei gesichert als `ergebnisse/ap50/summary.json`): `AP50_BEWERTUNG PASS pruefungen=49
nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json` – **nur K2b offen**, Wert gleich
`scratch/korrektur/basis/ap50_k2b.json`; K2c besteht. AP-50 bleibt nicht abgenommen (§16.2 Nr. 27, §19.5 Nr. 1); **[Entscheidung 2026-11-26]** seit der Nutzerentscheidung für K2c gilt AP-50 als abgenommen.

**ap22 (erster Durchgang FAIL):** K0 prüft gleich zu Beginn nur, ob `ref/build/harness/hnap_vecdump` existiert
(`tb/ap22/run_ap22.py:26,206`); die Kopie ist nach Vorschrift ohne `build/` angelegt, und das Programm baut nur aph1
(`tb/aph1/run_aph1.sh:27`), das in Bahn B erst um 15:43:55 begann – `hnap_vecdump` entstand um 15:43:58, die K0-Prüfung
von ap22 (Start 15:43:21) lag vor 15:43:42 (`ergebnisse/ap22/vl.log`). Auch in alphabetischer Reihenfolge liefe ap22
vor aph1. Keine Regression (kein Eingang von ap22 seit `beginn.merker` geändert, `rtl/` der Kopie gleich dem
Hauptbaum), keine Last (reine Existenzprüfung). Die zehn Prüfungen, die den C-Empfänger benutzen (K5, K6 ×8,
K12-Gegenprobe), bestanden in beiden Durchgängen. **Wiederholung** allein 16:49:27–16:56:27: PASS 384/384. ap27 und
apm3 brauchen `hnap_vecdump` mittelbar (`ref/gen_vectors_ext.sh per`) und liefen erst nach 15:43:58. Für künftige
Gesamtläufe: aph1 vor ap22 und ap27 fahren oder `ref/build` mitkopieren (`ERGEBNIS.md` §8 Nr. 8).

**AP-53 K8:** vorher `make -C tb/ap53 k8` Exit 2 (nur `k8_quellen_beim_lauf…`, weil `sw/Makefile` in der Nachschärfung
in zwei Kommentarzeilen geändert wurde); dann `scratch/ap53/lauf_ap50.sh` im Hauptbaum (16:56:32–17:12:16; AP-50 in
`scratch/ap53/tree` 934 s, make rc=2, `AP50_BEWERTUNG PASS pruefungen=49`, `ap50_lauf_rc=0`); danach `make -C tb/ap53
k8` **Exit 0** (5/5). Abweichungen: `AP50_SPERRE=scratch/korrektur/gesamt/innen.lock` statt `schwer.lock` (der
Gesamtlauf hielt `schwer.lock` selbst; sinngemäß wie `ap50_lauf.sh:12-13` für tb/ap56, ohne Wirkung auf das Ergebnis)
und synchroner Aufruf statt `setsid nohup`.

**Was der Lauf nicht belegt:** (a) die Dokumente nach der Konsolidierung – die Kopie enthält die vier Dokumente,
`tb/ap01/check_roms.py`, `tb/ap01/RESULT.md` und `docs/abweichungen/ap01.md` in den Fassungen **vor** der
Dokumentkonsolidierung (Absatz unten); ap01 prüft also nicht die A2-Korrektur von K12d, ap31 nicht die heutige Fassung
von §8 – das belegen nur die Läufe im Hauptbaum (§19.9; die letzten auf dem Endstand in
`scratch/korrektur/schluss/ABSCHLUSS.md`); (b) den Bitstrom (ap41/ap42 bewusst nicht gefahren; seine Frische zeigt
`quellen.sha256`, zu Beginn und am Ende des Laufs rc=0, `gesamtlauf.out:6,138`; Schlussprüfung 3 in §19.7); (c) den
Übertragungsteil von ap55 mit Erzeugnissen der Kopie (ap55 nimmt Bitstrom und `sw/build/arm_static` aus dem Hauptbaum,
`logs/ap55.log:3`). Für die übrigen 34 Pakete war der geprüfte Quellstand (rtl, board, sw, tb ohne `RESULT.md`, ref,
tools, model) gleich dem heutigen Hauptbaum (`logs/zustand_*.txt`). **Abweichungen vom Wortlaut** (`ERGEBNIS.md` §8):
Treiberskript mit einem `run_all.sh`-Aufruf je Paket; zwei Bahnen gleichzeitig (loadavg bis 36,15, mehr
Gleichzeitigkeit als „je höchstens 8 Prozesse“, `KORREKTURPLAN.md:7`); paketweises Abräumen der `build/`-Verzeichnisse
der Kopie; je Paket eine Scope; Wiederholung von ap22; K8 mit `innen.lock`; die Kopie lief zeitgleich mit der
Dokumentkette (Schlussprüfung 1 verlangt den Lauf vor jeder Dokumentänderung). Seit 14:45 keine Einträge von
`systemd-oomd`; kleinster freier Platz 4,7 GiB (15:50:50).

Der Gesamtlauf lief in der Baumkopie `scratch/korrektur/gesamt/tree` (alle Pakete mit Makefile außer ap41 und ap42,
damit der Bau aus AP-42 der einzige bleibt und kein abgenommenes `RESULT.md` im Hauptbaum überschrieben wird). Erwartet
nach dem Korrekturplan: alle Pakete PASS (darunter ap51–ap56) außer ap50; `ap50_bewertung.py` auf
`…/gesamt/tree/tb/ap50/build/summary.json` meldet PASS (genau K2b nicht erfüllt, 49 Prüfungen).

**[Korrektur]** **Stand der Kopie** (bei der Auswertung beachtet, oben (a)): `scratch/korrektur/gesamt/KOPIE_ERSTELLT.txt` nennt
2026-11-25 08:21:37. Die Kopie enthält deshalb die vier Dokumente und `tb/ap01/check_roms.py` in den Fassungen **vor**
der Dokumentkonsolidierung (bytegleich `scratch/korrektur/schluss/vorher/`). ap01 und ap31 des Gesamtlaufs prüfen also
weder die A2-Korrektur von K12d noch diese Fassung von §8; beides belegen die Läufe im Hauptbaum (§19.9). Der Lauf
ist der dritte Anlauf (Start 14:45 in einer eigenen systemd-Scope); die Anläufe von 08:30 und 13:32 endeten um
08:35 und 14:07:33 von außen, als `systemd-oomd` wegen Speicherdrucks den Terminal-Tab der steuernden Sitzung
beendete – kein Fehler der Läufe (Kopfkommentar von `scratch/korrektur/gesamt/gesamtlauf.sh`). Zum Schluss fuhr
er im Hauptbaum den AP-50-Lauf für `make -C tb/ap53 k8` neu (§16.2 Nr. 50; Ergebnis oben).

### 19.9 Dokumentkonsolidierung nach den Korrekturen

Am 2026-11-25 nachgezogen: dieses Dokument, `docs/IMPLEMENTIERUNGSPLAN.md`, `docs/07_libresdr_plattform.md` und in
`docs/11_abgleich_tetrav2_libresdr.md` ein Statusblock und je Befund eine Zeile (Fassungen davor in
`scratch/korrektur/schluss/vorher/`).

**Zwei Teile.** Der erste Teil (13:38–14:07:33; Bearbeitungsskripte `scratch/korrektur/schluss/ed_arch.py`,
`ed_arch19.py`, `ed_plan.py`, `ed_d07.py`, `ed_d11.py`) wurde kurz vor seinem Ende von außen abgebrochen (derselbe
`systemd-oomd`-Vorfall wie beim Gesamtlauf, §19.8) und gab kein Ergebnis zurück. Der zweite Teil (Übernahme, ab
15:27) hat den Stand geprüft und fertiggestellt, nicht neu begonnen. Befund zum Abbruch: die vier Dokumente waren
bytegleich dem Ergebnis der fünf Skripte auf den Fassungen aus `vorher/`, dazu zwei vollständige Handänderungen in
diesem Dokument (§3.1 Vorgabe zu `hnap_rx_top`, §16.1 Nr. 8) – keine abgeschnittene Datei, keine doppelte
Einfügung, kein halber Satz, kein verwaister Marker; Abschnittsnummern und Tabellen sind geprüft. Jeder Prüfbefund
(§19.6) und jede eingetragene Zahl ist in der Übernahme an der Quelle nachgeprüft; eigene Zählungen:
`scratch/korrektur/schluss/uebernahme/cdc_zaehlen.py` (H1), `hier_gruppen.py` (§7, an der Tabelle des alten Baus
geeicht), `tabellen_pruefen.py`. Berichtigt bzw. ergänzt hat die Übernahme (`scratch/korrektur/schluss/uebernahme/ed_uebernahme.py` und zwei Handänderungen danach; alle Änderungen der Übernahme als Diff in `scratch/korrektur/schluss/uebernahme/aenderung_uebernahme_*.diff`): in §7 die
Zuordnung von HPDR-1 zum Methodikbericht, in §16.2 Nr. 31 die Meldegrenze bei REQP-1840, in §16.3 Nr. 35 den alten
Wortlaut (er war beim Verschieben entfallen), §15 R1 und R8, in §19.6 den Vermerk zu H1, den Hinweis
zu den Zeilenangaben (Kopf; Umrechnung im Statusblock von docs/11), den Stand der Gesamtlauf-Kopie (§19.8), die
Benennung der Hinweise in §19.7 und diesen Abschnitt; in PLAN die Fassung von MK („noch nicht erreicht“), §2, AP-60
und §6; in D07 §9.4.

**Außerhalb der Dokumente.** Prüfbefund A2: in `tb/ap01/check_roms.py` ist K12d ein hartes FAIL, wenn
`tb/apm1/rom_request/` fehlt (vorher „PASS info“). Nachweis in Scheinbäumen, in der Übernahme wiederholt: ohne das
Verzeichnis rc 1 und `KRIT K12d FAIL hart`, mit ihm rc 0 und `KRIT K12d PASS hart`, Gegenprobe mit der alten Fassung
ohne Verzeichnis rc 0 und `KRIT K12d PASS info` (`scratch/korrektur/schluss/uebernahme/a2_probe_{ohne,mit,alt}.log`; erster Nachweis
`scratch/korrektur/schluss/a2/`). `make -C tb/ap01 all` im Hauptbaum: 13:42:52–13:48:31 Exit 0 und in der Übernahme
erneut 15:37:46–15:41:04 Exit 0, `AP-01: 0 nicht erfuellt`, K12a–K12d `PASS hart` (`scratch/korrektur/schluss/uebernahme/ap01_make.log`).
Prüfbefund A3: `X5_late_b.chk` liegt im Papierkorb (`gio trash`; `trash::deletion-date` 2026-11-25T13:43:04,
Herkunftspfad im Wurzelverzeichnis von F, 0 Byte). `scratch/korrektur/sha_ende.txt` (13:27) führt die Datei noch in
Zeile 4709; eine neue Liste weicht deshalb um genau diese Zeile ab, dazu um die hier geänderten Dateien (die vier
Dokumente, `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`, `docs/abweichungen/ap01.md`).

**Abschlussläufe.** `make -C tb/ap31 all` (prüft §8 gegen `rtl/hnap_regs.yaml`, Umfang §6.2 [Korrektur]) ist auf dem
Endstand dieser Fassung gefahren, also nach dem letzten Eintrag in dieses Dokument: Exit 0, `HNAP_AP31_RESULT PASS`;
Mitschrift mit Zeiten und der sha256 dieses Dokuments zum Laufzeitpunkt: `scratch/korrektur/schluss/uebernahme/ap31_endstand.log`. (Der Lauf
des ersten Teils, Start 14:04:51, blieb durch den Abbruch unvollendet.) Jede spätere Änderung an diesem Dokument –
auch der Eintrag des Gesamtlaufs in §19.8 – verlangt einen neuen Lauf von ap31. `cd F && sha256sum -c --quiet
tb/ap41/build/out/quellen.sha256` besteht danach weiter (81 Einträge; `board/` und `rtl/` sind nicht berührt).

**Nacharbeit nach der unabhängigen Dokumentprüfung** (2026-11-25, ab 16:34; zwei Fehler, sieben Hinweise). Ergänzt
bzw. berichtigt in diesem Dokument: Kopf (Satz „Nichts … simuliert“ eingeordnet), §6.4 (`COMPAT.ue_no_clear`), §7
(nur noch ein Block „maßgeblich“, Zeitreserve des AP-42-Baus), §9 (DT-Grundlage; Dämpfen nur mit `ad9361-phy`),
§16.2 Nr. 50 (sieben offene Abnahmebefunde von AP-56), §18.4 (Zeile ap31), §19.2 (Nachschärfung AP-56), §19.3 (F5),
Kopf-Hinweis zu den Zeilenangaben (Wachstum) und dieser Absatz; in PLAN Stufe-4-Stand, AP-56, AP-60 und §5 (MK;
Messpunkte M1–M7 ≠ Meilensteine M0–M7); in docs/11 der Statusblock (Nachschärfung ohne AP-56; Zeilenangaben auf ARCH
und D07) und die F5-Zeile, ohne die Zeilenzahl von docs/11 zu ändern (die Umrechnung im Statusblock gilt weiter).
D07 und `tb/ap01` sind nicht geändert; H1 in `tb/ap41/RESULT.md` und `ap41.md` bleibt wie in §19.6 bis zur nächsten
Bearbeitung von AP-41. Fassungen davor und Diff: `scratch/korrektur/schluss/nacharbeit/vorher/`, `nacharbeit.diff`.
Danach `make -C tb/ap31 all` erneut auf dem Endstand: Exit 0, `HNAP_AP31_RESULT PASS` (Mitschrift mit Zeiten und der
sha256 dieses Dokuments: `scratch/korrektur/schluss/nacharbeit/ap31_nacharbeit.log`); `uebernahme/ap31_endstand.log`
gilt für die Fassung davor.

~~`UEBERGABE.md` und `BERICHT.md` stehen weiter auf dem Stand 23./24.11. und sind veraltet; sie sind in diesem Schritt
nicht geändert.~~ **[Korrektur]** `UEBERGABE.md` ist am 2026-11-25 neu geschrieben (16:36, `scratch/korrektur/schluss/uebergabe/`),
unabhängig geprüft (`scratch/korrektur/schluss/pruefung_ueb/`), nachgearbeitet und im Abschluss um das Ergebnis des
Gesamtlaufs ergänzt; sie ist nicht mehr veraltet. ~~**`BERICHT.md` (Stand 24.11.) bleibt veraltet** und ist nicht
nachgezogen.~~ **[Korrektur]** `BERICHT.md` ist am 2026-11-26 neu geschrieben (Stand nach Gesamtlauf Nr. 6). ~~Eine neue Prüfsummenliste als Bezug (`scratch/korrektur/sha_nach_doku.txt`, Schlussprüfung 10) folgt
erst nach dem Eintrag des Gesamtlaufs (§19.8), weil dieses Dokument dann noch einmal geändert wird.~~

**[Korrektur]** **Abschluss der Korrekturrunde** (2026-11-25, ab 17:30; Sicherung der Fassungen davor:
`scratch/korrektur/schluss/abschluss/vorher/`). Eingetragen: in diesem Dokument das Ergebnis des Gesamtlaufs (§19.8),
der Stand von Schlussprüfung 3 (§19.7), die durch den Gesamtlauf überholten Sätze in §16.2 Nr. 50 (AP-53 `k8`), §19.2
und §19.7 (Hinweis 4) sowie dieser Absatz; in PLAN der Sachstand von MK (§5) und AP-53; in `UEBERGABE.md` §4 und die
dadurch überholten Sätze. Danach im Hauptbaum, nacheinander: `quellen.sha256`, `make -C tb/ap56 all`, `make -C tb/ap01
all`, `make -q -C sw arm-static`, `make -C tb/ap53 k8` und zuletzt, nach der letzten Änderung an diesem Dokument,
`make -C tb/ap31 all`; Befehle, Exit-Codes und Messwerte, der sha256 dieses Dokuments vor und nach dem ap31-Lauf und
die Prüfsummenlisten des Endstands (`scratch/korrektur/sha_schluss.txt`, als neuer Bezug nach Schlussprüfung 10
`scratch/korrektur/sha_nach_doku.txt`) mit der Liste der seit `sha_ende.txt` geänderten Pfade stehen in
`scratch/korrektur/schluss/ABSCHLUSS.md`. ~~**Der letzte ap31-Lauf auf dem Endstand dieses Dokuments ist dort belegt.**~~ **[Korrektur]** Das gilt für die Fassung vor dem Nachtrag; die Abschlussläufe auf dem heutigen Endstand und die neue Prüfsummenliste, die `sha_nach_doku.txt` als Bezug ablöst, stehen im Nachtrag am Ende derselben Datei (§19.10).

### 19.10 Nachtrag: Schlussprüfung 3, AP-56, Rechenlast, Gesamtläufe Nr. 4 (angehalten), Nr. 5 (abgebrochen) und Nr. 6 (zwei Teile)

Stand: 2026-11-25/26. Überblick und Reihenfolge: `scratch/korrektur/schluss/nachtrag/STAND.md`. **Anlass:** Der
Abschluss (§19.7–§19.9, `scratch/korrektur/schluss/ABSCHLUSS.md` Abschnitt 8) hatte vier Punkte nur vermerkt: Lauf 3
bestand nur mit Vermerken (ap22 erst in der Wiederholung PASS, zwei Bahnen, Kopie vom Stand vor der
Dokumentkonsolidierung, paketweises Abräumen), MK wurde deshalb nicht als erreicht geführt; `make -C tb/ap42 all`
endete seit der Dokumentkonsolidierung mit Exit 2 (S7); die sieben Abnahmebefunde von AP-56 (§16.2 Nr. 50) waren offen;
`BERICHT.md` war veraltet. Auf die Vorgabe des Nutzers „Mach das ordentlich“ (beheben statt vermerken) ist
nachgearbeitet, was folgt (zu `BERICHT.md` §19.9); die Platte hat der Nutzer dafür um 32 GB vergrößert (gelöscht wurde
dafür am 2026-11-25 nichts; zum Aufräumen am 2026-11-26 siehe Lauf 5 und die Tabellenzeile K8). Die Abnahmekriterien sind im Wortlaut unverändert, ergänzt ist der Plan um einen Schreibbereich und dessen
zweiten Nachtrag (unten); `board/` und `rtl/` sind unberührt, kein Vivado-Lauf. Am 2026-11-26 ist die VM zweimal während eines Laufs
abgestürzt (02:22 und 10:37; ein weiterer Start 11:09:58–11:12:10 endete ohne Herunterfahren, Ursache nicht protokolliert); das hat Gesamtlauf Nr. 5 abgebrochen und Gesamtlauf Nr. 6 in zwei Teile getrennt, die Rechenlast ist
seitdem begrenzt (unten).

**Schreibbereich der Schlusskonsolidierung.** Schlussprüfung 10 verlangt nach der Abnahme aller Pakete Änderungen an
ARCH, PLAN, D07 und docs/11 und lässt `UEBERGABE.md` und `BERICHT.md` neu schreiben, Prüfbefund A2 die Nachbesserung
von `tb/ap01/check_roms.py` mit neuem Lauf von tb/ap01 – dafür gab es keinen Schreibbereich. Nachgetragen in
`scratch/korrektur/korrekturplan.json` als Schlüssel `final_writes` (id SCHLUSS) und in `KORREKTURPLAN.md:644-661`
(am Ende angefügt; die sieben Pakete und die Schlussprüfungen sind unverändert; Fassungen davor
`scratch/korrektur/schluss/nachtrag/vorher/`). Elf Einträge: `docs/ARCHITEKTUR.md`, `docs/IMPLEMENTIERUNGSPLAN.md`,
`docs/07_libresdr_plattform.md`, `docs/11_abgleich_tetrav2_libresdr.md`, `UEBERGABE.md`, `BERICHT.md`,
`tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`, `tb/ap01/build/`, `docs/abweichungen/ap01.md`, `tb/ap31/build/` – keiner
unter `rtl/` oder `board/`, von tb/ap01 nicht das ganze Paket (nach Hinweis A-2 der Gegenprüfung enger gefasst, zuerst
neun Einträge mit ganz `tb/ap01/`). Die strengen Prüfungen (`tb/ap42` `s7_streng`, `s7_streng_w1`; `tb/ap56` W7b nach
dem Wortlaut von K7 in `make abnahme`) benutzen ihn nicht. Am 2026-11-26 um fünf Einträge erweitert (zweiter Nachtrag,
unten unter „Begrenzung der Rechenlast“).

**Schlussprüfung 3 (`tb/ap42`).** Geändert sind nur `tb/ap42/run_ap42.py`, ein Kommentar in `tb/ap42/Makefile`,
`tb/ap42/RESULT.md` §10 und `docs/abweichungen/ap42.md` §8 (Fassungen davor `scratch/ap42/nachtrag/vorher/`).
`s7_nur_erlaubte` lässt zusätzlich `final_writes.files_write` zu und nennt diese Dateien im Messwert getrennt; neu ist
die harte Prüfung `s7_schluss_schutz`: ein Eintrag unter oder über `rtl/`/`board/`, außerhalb der Normalform oder
absolut lässt sie scheitern, und dann gilt der **ganze** Schlussbereich nicht (`run_ap42.py` `schluss_eintrag_fehler`
:777-795, `s7_bereiche` :798-815, Zuordnung `s7_teile` :818-838, Auswertung `s7_auswerten` :847-897); dazu neun
Gegenproben in S4 (`s4_schluss` :926-1003, `s4_s7_selbst` :1006-1141). `s7_streng`, `s7_streng_w1` und S0–S6 sind
wortgleich (Quelltextvergleich; `scratch/ap42/nachtrag/gleichwertigkeit.log`: ohne `final_writes` alle drei
S7-Prüfungen in Ergebnis, Härte und Messwert wie vorher, mit `final_writes` nur `s7_nur_erlaubte` FAIL → PASS).
`make -C tb/ap42 all` 21:28:26 und 21:37:25 (`scratch/ap42/nachtrag/ap42_all_4.log`, `ap42_all_ende3.log`):
**Exit 0**, `HNAP_TB_RESULT ap42 PASS checks=71 failed=0` (vorher 61; neu `s7_schluss_schutz` und neun Gegenproben,
keine Prüfung entfernt oder entschärft). S7 ordnet 978 Dateien dem Schlussbereich zu (die vier Dokumente,
`UEBERGABE.md`, `docs/abweichungen/ap01.md`, `tb/ap01/check_roms.py`, `tb/ap01/RESULT.md`, `tb/ap01/build/` 139,
`tb/ap31/build/` 831), außerhalb aller Bereiche keine; S3 unverändert (`quellen.sha256` 81 OK, `bit_ok`, WNS 0,213,
WHS 0,017). Mutanten 28 von 28 erkannt (`scratch/ap42/nachtrag/mutanten.log`). Offengelegte Grenze (`ap42.md` §8): der
Schutz gilt nur `rtl/` und `board/`; ob `final_writes` sonst eng genug ist, prüft das Paket nicht, das liegt beim Plan.
Diese Läufe liegen vor der Begrenzung der Rechenlast; den Lauf auf dem Endstand nennt die Endkontrolle (unten).

**AP-56 nachgeschärft.** Die sieben Abnahmebefunde aus §16.2 Nr. 50 sind behoben (je Befund Änderung, Prüfung und
Mutant: `docs/abweichungen/ap56.md` §11). Geändert: `scratch/korrektur/overlay.sh`, `tb/ap56/run_ap56.py`,
`tb/ap56/Makefile` (Kommentare), `tb/ap56/RESULT.md`, `docs/abweichungen/ap56.md` (Fassungen davor
`scratch/korrektur/schluss/nachtrag/ap56/vorher/`); `ap50_bewertung.py` und `ap50_lauf.sh` unverändert (sha256
`28e5f49f…`/`fe9cb8b1…`). (1) W5x prüft das `--delete` beider Basis-rsyncs mit überzähligen Dateien in `ZIEL/tree` und
`ZIEL/HNAP4PlutoSDR`; der Satz in `tb/ap56/RESULT.md:40` ist berichtigt (die K5-Änderung setzt schon `rsync -a`
zurück). (2) W5 räumt `probe/w5/ziel` vor der Probe. (3) `overlay.sh` nimmt ein ZIEL nur noch unterhalb von
`F/scratch/` an (nicht `scratch/korrektur` selbst, nicht `basis/`, `scratch/korrektur/gesamt*`, `scratch/abnahme_konsol`),
löst es vor und nach `mkdir` physisch auf und lässt `tree`/`HNAP4PlutoSDR` nicht als Verweis zu; PFADe mit Bestandteil
`.`, unter `scratch/` oder selbst `build/`/`__pycache__/` ergeben Exit 1; W5s prüft das nur mit Attrappen von `rsync`,
`mkdir` und den übrigen Schreibwerkzeugen. (4) W7b prüft in `make all` hart, dass jede Datei nach dem Merker in einem
Paketbereich oder in `final_writes` liegt; der Wortlaut von K7 („nur `tb/ap56/` und `ap56.md`“) bleibt in `make all`
Information und ist nur in `make -C tb/ap56 abnahme` hart, das deshalb bestimmungsgemäß an genau dieser Prüfung
scheitert (19:23: `checks=38 failed=1`, `scratch/korrektur/schluss/nachtrag/ap56/make_abnahme.log`; nach der
Nacharbeit zur Gegenprüfung nicht erneut gefahren). (5) W6x p und q prüfen `k = K2b` mit falschem Namen.
(6) Traf im Wortlaut nicht zu: ein PFAD *unterhalb* von `build/` wird übernommen
(gemessen mit rsync 3.2.7); behoben ist die tatsächliche Lücke (PFAD ist selbst `build/`/`__pycache__/`) und,
unabhängig von rsync, eine Nachprüfung jedes PFADs nach dem Kopieren (sonst Exit 4, kein „OVERLAY OK“). (7) Die drei
Belege in `ap56.md` sind an Ort und Stelle berichtigt und werden von Z3 hart nachgemessen (deshalb in `ap56.md` vor
Zeile 157 nichts einfügen). Die Gegenprüfung fand im neuen ZIEL-Schutz einen Fehler (B-1: dashs `echo` wertete
Rückstrich-Folgen aus, ein ZIEL mit `\057..` erreichte ein `mkdir` außerhalb von `F/scratch/`); behoben mit `printf`
statt `echo` und Ablehnung von Rückstrich und Steuerzeichen (`ap56.md` §12). Für die bestehenden Aufrufer (tb/ap52,
tb/ap53, `scratch/ap53/lauf_ap50.sh`, `scratch/ap51/ap50_neulauf.sh`, tb/ap56) verhält sich `overlay.sh` gleich: alt
gegen neu 8 von 8 Aufrufen gleich (Exit, letzte Zeile, Bestandsliste mit 6478 Einträgen;
`…/nachtrag/ap56/vergleich_c.log`). `make -C tb/ap56 all` 22:12:39 (`…/nachtrag/ap56/make_all_c_ende.log`):
**Exit 0**, `HNAP_TB_RESULT ap56 PASS checks=40 failed=0` (38 harte Prüfungen, Information: W7b-Wortlaut und I1;
vorher 27). Mutanten 45 von 47 erkannt; nicht erkannt nur B1c und Q10, gleichwertig (die `..`-Prüfung an Pfaden aus
`pwd -P`, die kein `..` enthalten können). Ausdrücklich offen: der K7-Wortlaut ist nur in `make abnahme` hart; die
Nachprüfung (6) vergleicht reguläre Dateien inhaltlich und Verweise nur auf ihr Vorhandensein; dass rsync die
Ausschlüsse nicht auf Elternverzeichnisse anwendet, ist für rsync 3.2.7 gemessen, nicht dokumentiert. Belege:
`tb/ap56/RESULT.md` §8, §9, `docs/abweichungen/ap56.md` §11, §12, `scratch/korrektur/schluss/nachtrag/ap56/`.

**Gegenprüfung und Nachkontrolle.** Zwei unabhängige Gegenprüfungen mit je einer Nachprüfung
(`scratch/korrektur/schluss/nachtrag/gegenpruefung/`): `a/` für tb/ap42 – sieben ihrer Mutanten überlebten
(`a/mutanten_a.log`), in der Nachprüfung zwei (P6, P7; `a/mutanten_a2.log`); `b/` für AP-56 – Fehler B-1 und sieben
überlebende Mutanten (`b/zielproben.out`, `b/mutanten_b.log`), in der Nachprüfung drei Hinweise (`b/zielproben2.out`,
`b/mutanten_b2.log`). Alle geschlossen bis auf die gleichwertigen Mutanten (`tb/ap42/RESULT.md` §10, `ap56.md` §12).
Nachkontrolle der steuernden Sitzung im Hauptbaum um 23:04
(`scratch/korrektur/schluss/nachtrag/endkontrolle_vor_lauf4/ERGEBNIS.txt`): `make -C tb/ap42 all` 71/0,
`make -C tb/ap56 all` 40/0, `make -C tb/ap53 k8` 5/0, `quellen.sha256` rc 0; Vorprobe der sechs Korrekturpakete
ap56, ap51 … ap55 in einer frischen Baumkopie (`…/nachtrag/vorprobe3/vorprobe.out`): 6 von 6 PASS.

**Gesamtlauf Nr. 4 (angehalten, nicht gewertet).** Gestartet 2026-11-25 23:12:43 in `scratch/korrektur/gesamt4/` mit
dem Treiber `gesamtlauf4.sh` (Scope `hnap-gesamtlauf4-2312`, sonst wie Lauf 5 unten; Lauf 4 noch ohne Pfadlängenprüfung, beide in `app.slice` und mit unbegrenztem ap40). Gelaufen
sind 22 Pakete: 21 PASS (ap00 … ap22 in der Reihenfolge der Liste), dann ap23 FAIL rc=2 um 00:14:03
(`gesamt4/run_all.out:1-22`); ap24 lief noch, als die steuernde Sitzung die Scope anhielt (`systemctl --user stop`,
Journal „Stopped“ 2026-11-26 00:15:55; `gesamt4/ABBRUCH.txt`); kein `ENDE.txt`, kein `GESAMTLAUF4_ENDE`, ap25 … ap55
nicht gelaufen. Ursache: `tb/ap23/tb_ap23.v:73-75`
hält die Dateinamen aus `+cmd`, `+xs` und `+log` in `reg [1023:0]`, also höchstens 128 Zeichen; der längste
Protokollpfad der Mutantenphase (`<Kopie>/tb/ap23/build/mut/fifo_lesen_vorzeitig/base_loop_mcs0_c1_m0.log`) hat in
`scratch/korrektur/gesamt/tree` (Wortlaut) genau 128 Zeichen, in `gesamt4/tree` 129 (im Hauptbaum 98, in `lauf5/tree`
und `lauf6/tree` 127). Der Name wird abgeschnitten, `$fopen` scheitert (`tb_ap23.v:286`, „Protokolldatei nicht
schreibbar“), und `run_ap23.py:180` findet das Protokoll nicht (`FileNotFoundError`, `gesamt4/logs/ap23.log:44-75`);
die 41 Zeilen davor (`ap23.log:3-43`) melden OK. Kein Fehler des Entwurfs und keiner von ap23 im Hauptbaum, sondern die
Folge des um ein Zeichen längeren Verzeichnisnamens `gesamt4` (eine Abweichung vom Wortlaut); in diesem Verzeichnis
könnte ap23 auch in einer Wiederholung nicht bestehen. Die 21 PASS von Lauf 4 zählen nicht als Ergebnis. Belege
bleiben in `scratch/korrektur/gesamt4/` liegen (`du -sh`: 6,3 G mit Build-Resten am 2026-11-26 um 00:19, ohne Belegdatei;
2,3 G um 13:00, `scratch/korrektur/schluss/nachtrag/doku6/du_2026-11-26.txt`). Grenze: §16.2 Nr. 54.

**Gesamtlauf Nr. 5 (abgebrochen, zählt nicht).** Gestartet 2026-11-26 00:16:34 in `scratch/korrektur/lauf5/` mit dem
Treiber `gesamtlauf5.sh` (Vorprüfung der Pfadlänge :53-55, Scope `hnap-gesamtlauf5-0016`,
`AP50_JOBS=8 AP50_BUILD_JOBS=8`). 28 Pakete PASS, ap00 … ap32 in der Reihenfolge der Liste, zuletzt ap32 um
02:02:05 (`lauf5/run_all.out:1-28`; dort zuletzt 14 599 052 kB frei). ap40 lief und hatte die Mutantenphase
begonnen – 12 Mutanten gleichzeitig, je mit `verilator --build -j 16`, letzte geschriebene Dateien
`tree/tb/ap40/build/mut/M1…M12/obj/` –, als die VM um 02:22 abstürzte (Journal endet 02:22:42, Neustart 07:39;
`lauf5/ABBRUCH.txt:1`, :4-6). Kein `ENDE.txt`, kein `GESAMTLAUF5_ENDE`; ap40 ohne Ergebnis, ap50, ap56,
ap51 … ap55 nicht gelaufen. Der Lauf zählt nicht. Am Vormittag wurden die Build-Ordner unter `lauf5/tree/tb/` gelöscht
und `tree/tb/ap40` auf die Begrenzung gebracht und unter `lauf5/ap40probe/` gegengeprüft; `logs/`, `run_all.out` und
`gesamtlauf.out` sind unverändert (`ABBRUCH.txt:12-14`; `du -sh` 1,2 G um 13:00, `…/doku6/du_2026-11-26.txt`).

**Begrenzung der Rechenlast (2026-11-26).** Nach dem ersten Absturz im Hauptbaum geändert, nur Rechenlast, keine
Prüfung und kein Kriterium (`docs/abweichungen/ap40.md` §12, :192-210): `tb/ap40/build.sh:8`
`verilator --build -j 16` → `-j 4`; `tb/ap40/run_ap40.py:270` Mutanten-Pool `min(JOBS, 12)` → `min(JOBS, 4)`,
also höchstens 16 Compiler (gemessen in Teil 1 von Lauf 6: `memory.current` der Slice bis 12,6 GB); `tb/run_all.sh:19-35` legt jeden Lauf in die cgroup `hnap.slice` mit harter
Speichergrenze (ein zu großer Lauf endet mit Exit 137, statt die VM mitzureißen). Nach dem zweiten Absturz (Teil 1 von
Lauf 6, unten) hat der Nutzer die VM von 26 GB (`ap40.md:198`) auf 25000 MB verkleinert (im Gast 24 437 MB,
`scratch/speichertest/vollast.log:1`; nach mehreren Neustarts läuft sie seit 11:15:27, `journalctl --list-boots`); ein
Volltest des Speichers ist bestanden (11:27–11:29: 20000 MB belegt und 45 s gehalten, Inhalt 40 von 40 Blöcken geprüft,
`vollast.log:42-53`). Seitdem gilt fest `MemoryMax` 18 GB, kein `MemoryHigh`, kein Swap
(`~/.config/systemd/user/hnap.slice`; Vorgabe `MemoryMax=${HNAP_MEM_MAX:-18G}` in `tb/run_all.sh:31`; Regeln
in `/home/kevin/claude-ralph/hnap/CLAUDE.md`, Abschnitt „Rechenlast“ (gleichzeitige Builds × `-j` höchstens 16 Compiler, neue Läufe mit höchstens 6 beginnen); dazu die Sperre
`/home/kevin/claude-ralph/hnap/.claude/hooks/schwere-laeufe.sh`: je Befehl `-j` höchstens 6, `AP*_JOBS` höchstens 4, schwere
Befehle nur mit `--slice=hnap.slice`; Ausnahme im Bestand: `scratch/korrektur/ap50_lauf.sh` setzt intern 8/8, offen). Dafür sind `tb/run_all.sh` (Vorgabewerte und Kommentar der Speichergrenze) und
`docs/abweichungen/ap40.md` (Vermerk am Ende von §12, :206-208) ein zweites Mal geändert. Nachweis der Grenze (`scratch/speichertest/grenze.log`, 12:32–12:33, Lastskript `scratch/speichertest/memlast.py`): 12000 MB belegt und 10 s gehalten laufen in der Slice mit Exit 0 durch; ein Lauf, der auf 19000 MB steigen soll, wird nach 18250 MB vom Kernel beendet (Exit 137, eine Zeile „Memory cgroup out of memory“, `oom_kill` +1, kein Eingriff von systemd-oomd). Mit der Zwischenfassung vom späten Vormittag (`MemoryHigh` 6 GB, `MemoryMax` 8 GB) wurde ein zu großer Lauf nicht beendet, sondern bei rund 6,5 GB bis zum Stillstand gedrosselt (beobachtet 11:20–11:23, ohne Belegdatei); deshalb gibt es kein `MemoryHigh` mehr.
Die vier geänderten Dateien lagen in keinem erklärten Schreibbereich; der zweite Nachtrag zum Korrekturplan
(2026-11-26 12:01, `KORREKTURPLAN.md:663-682`; `korrekturplan.json` `final_writes`, jetzt 16 Einträge, und
`final_writes.nachtrag2`; Fassungen davor `scratch/korrektur/schluss/nachtrag/vorher2/`) nimmt sie und `tb/ap00/build/`
in den Schreibbereich SCHLUSS auf, eingetragen bevor tb/ap56 in Teil 2 von Lauf 6 an der Reihe war (tb/ap56 W7b prüft
den Hauptbaum). Ob `make -C tb/ap42 all` damit auf dem Endstand besteht, zeigt die Endkontrolle (Nachtrag in
`scratch/korrektur/schluss/ABSCHLUSS.md`).

**Gesamtlauf Nr. 6, in zwei Teilen** (Schlussprüfung 2, `KORREKTURPLAN.md:598`, mit den unten offengelegten
Abweichungen vom Wortlaut; Rohdaten in `scratch/korrektur/lauf6/`: Teil 1 `gesamtlauf.out` Mitschrift des Treibers,
`run_all.out` Paketzeilen mit Zeitstempel, freiem Platz und loadavg, `verlauf.tsv` Messreihe alle 10 s (Uhrzeit,
`memory.current` von `hnap.slice` in Byte, MemAvailable in kB, loadavg, Spalte 5 ungeklärt; Spaltenbedeutung nach Angabe der steuernden Sitzung, das Messskript der Vorsitzung ist nicht erhalten), `logs/zustand_vorher.txt`,
`logs/ap50_abbruch_1037.log`; Teil 2 `gesamtlauf_teil2.out`, `run_all_teil2.out`, `verlauf_teil2.tsv` (dazu MemFree in
kB und PSI `some avg10`), `logs/zustand_teil2_vorher.txt`, `logs/zustand_nachher.txt`, `logs/ap53_k8_hauptbaum.log`,
`ap50_bewertung.txt`, `ENDE.txt`; aus beiden `logs/<paket>.log`).

**Teil 1.** Treiber `scratch/korrektur/lauf6/gesamtlauf6.sh` (Kopfkommentar: warum Nr. 6 :26-29, Unterschiede
zu Lauf 3 :16-24, Aufruf :31-35 – tatsächlich mit `--slice=hnap.slice` gestartet, `gesamtlauf.out:4` –; der Kommentar stammt zum Teil aus `gesamtlauf5.sh` und nennt in
:13, :17, :18 noch `lauf5/`, der Code arbeitet in `lauf6/`, :40) in der Scope `hnap-gesamtlauf6-0825`, die in
`hnap.slice` lag (`gesamtlauf.out:4`; welche Grenzwerte die Slice damals hatte, protokolliert der Treiber
nicht), unter `flock schwer.lock` (:5), ohne Terminal (:4), mit `HNAP_RUN_LOGDIR=…/lauf6/logs
GIT_OPTIONAL_LOCKS=0 AP50_JOBS=8 AP50_BUILD_JOBS=8` (:3). **Ort:** frische Kopie `scratch/korrektur/lauf6/tree`
(rsync wie in Schlussprüfung 2, ohne `scratch/`, `build/`, `.run_all/`) mit der HNAP4PlutoSDR-Kopie als Schwester;
Stand = Hauptbaum nach dem Nachtrag zu tb/ap42 und AP-56 und nach der ersten Begrenzung der Rechenlast, beim Start 0
Unterschiede (`logs/zustand_vorher.txt` leer, `gesamtlauf.out:9`; verglichen ohne `scratch`, `build`,
`.run_all`, `__pycache__`), `quellen.sha256` rc 0 (:7), 44 176 712 kB frei (:8), kein run_all-, vivado-
oder Vtb-Prozess (:6); die Kopie liegt nicht tiefer als nach Wortlaut (`lauf6/tree/tb` 66 Zeichen,
`gesamt/tree/tb` 67; :2, Vorprüfung `gesamtlauf6.sh:58-60`). **Ablauf:** ein `run_all.sh`-Aufruf mit
allen 36 Paketen mit Makefile außer ap41 und ap42 (`gesamtlauf.out:10-11`; damit kein zweiter
Vivado-Bau entsteht und kein abgenommenes `RESULT.md` im Hauptbaum überschrieben wird) in der Stufenreihenfolge des
PLAN §2 – aph1 baut den C-Empfänger vor ap22, ap27 und apm3 –, eine Bahn, nichts gleichzeitig, nichts abgeräumt.
Start 2026-11-26 08:25:48 (`RUN_ALL START`, `gesamtlauf.out:11`). **Ergebnis von Teil 1:** 29
Pakete in Folge PASS, ap00 … ap40 in der Reihenfolge der Liste, letztes Paketende ap40 um 10:34:57
(`run_all.out:1-29`, 2 h 09 min). ap50 begann um 10:34:57; sein Protokoll
(`logs/ap50_abbruch_1037.log`, 17 Zeilen) endet nach den Prüfzeilen (:3-16, alle PASS) mit
`[run] assoc ok 69.3s`. Die VM stürzte etwa 2,5 min nach dem Start von ap50 ab: das Journal dieses Starts endet
10:37:28 (`journalctl --list-boots`), die letzte vollständige Zeile von `verlauf.tsv` ist 10:37:27
(:788, danach nur Nullbytes, :789). Kein `ENDE.txt`, kein `GESAMTLAUF6_ENDE`; `gesamtlauf.out` endet mit der Paketzeile von ap40
(:40), `run_all.out` ohne `HNAP_RUN_ALL`-Zeile. **Speicher in Teil 1** (`verlauf.tsv`): `memory.current`
von `hnap.slice` höchstens 12 555 988 992 B (10:31:36, in ap40), MemAvailable nie unter 18 777 256 kB (10:08:32, in ap28); ab dem Start von ap50 MemAvailable nie unter
24 233 776 kB und `memory.current` höchstens 9 381 376 000 B. In der VM gab es also keine Speichernot; aus der VM heraus ist
der Absturz nicht erklärt (die VM hatte damals 26 GB, der Rechner darunter hat 32 GB). **Verlust:** das Protokoll von
ap00 aus Teil 1 (`logs/ap00.log`, 08:26) hat die Wiederholung in Teil 2 überschrieben; Beleg für ap00 in Teil 1 sind
nur `run_all.out:1` und `gesamtlauf.out:12`.

**Teil 2.** Treiber `scratch/korrektur/lauf6/gesamtlauf6b.sh` (Kopfkommentar :2-26: Teil 1 und Absturz
:4-7, Umfang :9-10, Abweichungen :12-20, Aufruf :22-26) in derselben Kopie, Scope
`hnap-gesamtlauf6b-1155` in `hnap.slice` (`gesamtlauf_teil2.out:4`, Prüfung `gesamtlauf6b.sh:55`;
`memory.max` 19 327 352 832 B = 18 GiB, `memory.high` max, `memory.swap.max` 0, MemTotal 25 024 452 kB, :5),
unter `flock schwer.lock` (:6), ohne Terminal (:4), mit `AP50_JOBS=4 AP50_BUILD_JOBS=4`
(:3; dort auch `AP40_JOBS=2`, ohne Wirkung, ap40 lief in Teil 2 nicht). Treiber gestartet 11:55:23
(:1). Vorprüfungen: Teil 1 laut `run_all.out` 29 PASS, 0 FAIL (:2, `gesamtlauf6b.sh:49-51`),
kein run_all-, vivado- oder Vtb-Prozess (:7), `quellen.sha256` rc 0 (:8), 31 917 696 kB frei
(:9), Kopie und Hauptbaum 14 Unterschiede, alle `tb/<paket>/RESULT.md`, die Teil 1 neu geschrieben hat
(:10; `logs/zustand_teil2_vorher.txt`: ap14, ap15, ap19, ap21, ap22, ap24, ap25, ap26, ap27, ap28, ap40, apm1, apm2, apm3) – die beiden zwischen den Teilen geänderten und
nachgezogenen Dateien sind also gleich dem Hauptbaum –, `ref/build/harness/hnap_vecdump` aus Teil 1 vorhanden
(`gesamtlauf6b.sh:72`). Vor dem Lauf gelöscht: `tree/tb/ap50/build` des abgebrochenen Versuchs
(187 MB) und `tree/sw/build` (2 MB, von ap50 K12 angelegt) (:11-12; `gesamtlauf6b.sh:74-84`,
dort auch das Umbenennen des ap50-Protokolls in `logs/ap50_abbruch_1037.log`). **Ablauf:** ein `run_all.sh`-Aufruf mit
`ap00 ap50 ap56 ap51 ap52 ap53 ap54 ap55` (`gesamtlauf_teil2.out:13`, 11:55:25): ap00 noch einmal, weil
`tb/run_all.sh` zwischen den Teilen geändert wurde und ap00 dessen Abnahme ist, danach die sieben in Teil 1 nicht
gelaufenen Pakete in der Reihenfolge der Liste; danach `ap50_bewertung.py`, Vergleich Kopie/Hauptbaum,
`make -C tb/ap53 k8` und `quellen.sha256` im Hauptbaum, dazu `memory.peak` und `memory.events` der Slice
(`gesamtlauf6b.sh:104-117`). **Zeit:** Teil 1 08:25:48–10:34:57 (2 h 09 min bis zum letzten
Paketende, dann Absturz), Teil 2 11:55:25 bis 2026-11-26 12:30:31 (35 min ab `RUN_ALL START` von Teil 2 (`secs=2099`, `gesamtlauf_teil2.out:23`)). Regulär beendet ist nur Teil 2:
`ENDE.txt` existiert und `gesamtlauf_teil2.out` endet mit der Zeile `GESAMTLAUF6_TEIL2_ENDE run_all_rc=…`
(`gesamtlauf6b.sh:118-119`) – `ENDE.txt` = `2026-11-26 12:30:31`, letzte Zeile `GESAMTLAUF6_TEIL2_ENDE run_all_rc=1` (`gesamtlauf_teil2.out:31`), Scope `hnap-gesamtlauf6b-1155.scope` nicht aktiv.
**Erwartet** nach Schlussprüfung 2: alle Pakete PASS (darunter ap51–ap56) außer ap50; `ap50_bewertung.py` auf
`…/lauf6/tree/tb/ap50/build/summary.json` meldet PASS (genau K2b nicht erfüllt, Wert gleich
`scratch/korrektur/basis/ap50_k2b.json`, 49 Prüfungen). Ergebniszeilen aus `logs/<paket>.log`; s = Abstand der
Zeitstempel in `run_all.out` bzw. `run_all_teil2.out` (Paketende minus Ende des vorigen Pakets bzw. `RUN_ALL START`
des Teils):

| Nr. | Teil | Paket | Ergebnis | s | Beleg (Ergebniszeile in `logs/<paket>.log`) |
|---:|---:|---|---|---:|---|
| 1 | 1 | ap00 | PASS | 35 | Protokoll von Teil 1 überschrieben (`logs/ap00.log` ist von 11:55); Beleg nur `run_all.out:1` und `gesamtlauf.out:12` |
| 2 | 1 | ap01 | PASS | 101 | `AP-01: 0 nicht erfuellt` (`ap01.log:11`) |
| 3 | 1 | apm1 | PASS | 39 | `== PASS: 13 von 13 Kriterien erfüllt, Laufzeit 38.6 s ==` (`apm1.log:51`) |
| 4 | 1 | apm2 | PASS | 66 | `AP-M2: 15 Kriterien, 0 nicht erfüllt, Laufzeit 65 s` (`apm2.log:34`) |
| 5 | 1 | aph1 | PASS | 42 | `AP-H1: 15 Kriterien erfüllt, 0 nicht erfüllt` (`aph1.log:18`) |
| 6 | 1 | apm3 | PASS | 166 | `GESAMT: bestanden (95 s)` (`apm3.log:21`) |
| 7 | 1 | ap10 | PASS | 114 | `ap10.log:257` |
| 8 | 1 | ap11 | PASS | 133 | `ap11.log:200` |
| 9 | 1 | ap12 | PASS | 65 | `ap12.log:291` |
| 10 | 1 | ap13 | PASS | 64 | `ap13.log:252` |
| 11 | 1 | ap14 | PASS | 323 | `ap14.log:187` |
| 12 | 1 | ap15 | PASS | 75 | `ap15.log:107` |
| 13 | 1 | ap16 | PASS | 479 | `ap16.log:520` |
| 14 | 1 | ap17 | PASS | 159 | `checks=84 failed=0 laufzeit=159s` (`ap17.log:87`) |
| 15 | 1 | ap18 | PASS | 124 | `ap18.log:192` |
| 16 | 1 | ap19 | PASS | 274 | `ap19.log:216` |
| 17 | 1 | ap30 | PASS | 51 | `ap30.log:122` |
| 18 | 1 | ap31 | PASS | 156 | `HNAP_AP31_RESULT PASS` (`ap31.log:60`) |
| 19 | 1 | ap20 | PASS | 324 | `pruefungen=322` (`ap20.log:338`) |
| 20 | 1 | ap21 | PASS | 163 | `pruefungen=333 fehlgeschlagen=0` (`ap21.log:336`) |
| 21 | 1 | ap22 | PASS | 408 | `pruefungen=384 fehlgeschlagen=0 (408 s)` (`ap22.log:387`) |
| 22 | 1 | ap23 | PASS | 281 | `checks=36 failed=0 (4.7 min)` (`ap23.log:52`) |
| 23 | 1 | ap24 | PASS | 434 | `run_ap24.sh: 0 Kriterien nicht erfuellt (Dauer 434 s)` (`ap24.log:17`) |
| 24 | 1 | ap25 | PASS | 283 | `AP25_RESULT PASS` (`ap25.log:103`) |
| 25 | 1 | ap26 | PASS | 87 | `AP-26: 27 Pruefungen, 0 fehlgeschlagen, 87 s` (`ap26.log:177`) |
| 26 | 1 | ap27 | PASS | 1263 | `AP27_RESULT PASS (15 Kriterien, 0 nicht erfuellt, 1263 s)` (`ap27.log:18`) |
| 27 | 1 | ap28 | PASS | 489 | `AP28_RESULT PASS (21 Kriterien, 0 nicht erfuellt, 489 s)` (`ap28.log:24`) |
| 28 | 1 | ap32 | PASS | 100 | `checks=261 failed=0` (`ap32.log:275`) |
| 29 | 1 | ap40 | PASS | 1451 | `checks=49 failed=0 secs=1451` (`ap40.log:129`) |
| – | 1 | ap50 (Versuch) | kein Ergebnis: Absturz der VM etwa 2,5 min nach dem Start | – | `logs/ap50_abbruch_1037.log` (17 Zeilen; Prüfzeilen :3-16 alle PASS, zuletzt `[run] assoc ok 69.3s`) |
| 30 | 2 | ap00 (Wiederholung) | PASS | 34 | `ap00.log:77` |
| 31 | 2 | ap50 | **FAIL** (rc 2, erwartet) | 1597 | 49 Prüfungen, nicht erfüllt nur K2b (`ap50.log:62,95`); `AP50_BEWERTUNG PASS` |
| 32 | 2 | ap56 | PASS | 62 | `checks=40 failed=0 secs=61` (`ap56.log:43`) |
| 33 | 2 | ap51 | PASS | 50 | `checks=73 failed=0 secs=50` (`ap51.log:78`) |
| 34 | 2 | ap52 | PASS | 119 | `checks=45 failed=0 secs=119` (`ap52.log:48`) |
| 35 | 2 | ap53 | PASS | 54 | `checks=52 failed=0 secs=53` (`ap53.log:59`) |
| 36 | 2 | ap54 | PASS | 110 | `checks=739 failed=0 secs=110` (`ap54.log:755`) |
| 37 | 2 | ap55 | PASS | 73 | `checks=107 failed=0 secs=73` (`ap55.log:111`) |
| – | – | ap53 K8 (Hauptbaum, nach Teil 2) | erst **FAIL** (Exit 2), nach Wiederherstellung von 16 leeren Verzeichnissen PASS (Exit 0) | – | `HNAP_TB_RESULT ap53-k8 FAIL checks=5 failed=1 secs=6` (`logs/ap53_k8_hauptbaum.log:9`, 12:30:31; `gesamtlauf_teil2.out:28`): nur `k8_overlay_tree_nur_basis_plus_dateien` – in `scratch/ap53/tree` fehlten gegenüber `scratch/korrektur/basis/tree` 16 Verzeichnisbäume ohne eine einzige Datei (CMake- und Vivado-Reste); die Elternordner trugen die mtime 2026-11-26 07:55, die Zeit des Aufräumens der Platte am Morgen. Festgestellt von der steuernden Sitzung (`logs/ap53_k8_befund.txt`; das Protokoll kürzt die Liste, die mtime ist seit dem Wiederherstellen nicht mehr nachprüfbar). Mit `mkdir` nach dem Vorbild der Basis wiederhergestellt, danach `HNAP_TB_RESULT ap53-k8 PASS checks=5 failed=0` (`logs/ap53_k8_hauptbaum_wdh.log`, 12:31:47) |

**Zahl:** Teil 1: von 36 aufgerufenen Paketen 29 beendet, alle PASS, 0 FAIL (`run_all.out:1-29`; keine `HNAP_RUN_ALL`-Zeile); ap50 ohne Ergebnis (Absturz der VM etwa 2,5 min nach seinem Start), ap56, ap51 … ap55 nicht begonnen; Teil 2: 8 von 8 gelaufen (ap00 als Wiederholung), 7 PASS, 1 FAIL (ap50); `HNAP_RUN_ALL failed=1 of 8` (`run_all_teil2.out:9`). Zusammen 36 verschiedene Pakete mit Ergebnis, ap00 zweimal. **Erwartung von Schlussprüfung 2:** in der Summe beider Teile erfüllt (alle 36 Pakete außer ap50 PASS, ap00 auch in der Wiederholung, `ap50_bewertung.py` PASS); dass der Lauf in zwei Teilen lief, ist in den Abweichungen vom Wortlaut offengelegt.

**ap50:** `AP50_BEWERTUNG PASS pruefungen=49 nicht_erfuellt=K2b/mac_statistik_pl_bs_gleich_summary_txt wert=gleich_ap50_k2b.json` (`lauf6/ap50_bewertung.txt`; `gesamtlauf_teil2.out:25`). **[Entscheidung 2026-11-26]** Der Nutzer hat am selben Tag entschieden, dass für die BS-Rolle K2c gilt; AP-50 gilt damit als abgenommen, die Prüfskripte bleiben unverändert (§16.2 Nr. 27,
§19.5 Nr. 1).

**Kopie und Hauptbaum, Rechner:** nach Teil 2 16 Unterschiede Kopie/Hauptbaum, alle `tb/<paket>/RESULT.md`, die der Lauf in der Kopie neu geschrieben hat (die 14 aus Teil 1, dazu ap50 und ap52; erwartet, kein abgenommenes `RESULT.md` des Hauptbaums ist berührt), sonst gleich (`gesamtlauf_teil2.out:26`) (`logs/zustand_nachher.txt`); `rtl/` der
Kopie gleich dem Hauptbaum (`diff -rq` ohne Ausgabe, `gesamtlauf_teil2.out:27`); `quellen.sha256` des Hauptbaums am Ende rc 0 (`gesamtlauf_teil2.out:29`). systemd-oomd und
Kernel seit dem Start von Teil 1: systemd-oomd: kein „Killed“; Kernel: OOM-Meldungen nur von den zwei absichtlichen Grenzproben in `hnap.slice` außerhalb des Laufs (11:37:39 und 12:32:58, je `python3 invoked oom-killer` mit `constraint=CONSTRAINT_MEMCG`; `scratch/speichertest/grenze.log`), keine während Teil 1 oder Teil 2 (`journalctl -u systemd-oomd` und `journalctl _TRANSPORT=kernel --since "2026-11-26 08:25"`). `hnap.slice` am Ende von Teil 2: `memory.peak` 19 327 352 832 B und `memory.events` low 0, high 12410, max 35, oom 1, oom_kill 1 (`gesamtlauf_teil2.out:24`) sind Zählerstände der Slice seit ihrem Anlegen um 11:20, nicht des Laufs: sie stammen aus den Speicherproben davor (Drosselung an der damaligen Schwelle `MemoryHigh` 6 GB, Grenzprobe um 11:37 mit dem einen `oom_kill`); `memory.high` stand in Teil 2 auf `max`, und der Kernel meldet in Teil 2 keinen Kill. Teil 2 selbst hat die Grenze nicht erreicht (Messreihe). Messreihe
`verlauf_teil2.tsv`: 211 Messungen 11:55:25–12:30:26; `memory.current` höchstens 4 916 903 936 B (12:30:16), MemAvailable nie unter 21 681 048 kB (11:56:45), PSI `some avg10` höchstens 0,00 (11:55:25). Freier Platz beim Start von Teil 1 44 176 712 kB, von Teil 2 31 917 696 kB, kleinster
Wert an den Paketenden 31 390 480 kB (12:30:24, nach ap55, Teil 2), am Ende 31 390 160 kB (`gesamtlauf_teil2.out:30`); loadavg an den Paketenden höchstens
22,22 (nach ap25, Teil 1).

**Abweichungen vom Wortlaut** (aus `gesamtlauf6.sh`, `gesamtlauf6b.sh:12-20` und den Mitschriften):
(1) Zielverzeichnis `scratch/korrektur/lauf6/` statt `scratch/korrektur/gesamt/` (dort liegt Lauf 3; ein Zeichen
kürzer, damit die Pfadgrenze aus §16.2 Nr. 54 nicht enger wird als nach Wortlaut). (2) Statt des bloßen Aufrufs zwei
Treiberskripte mit Vorprüfungen (Sperre gehalten, Pfadlänge, keine run_all-/vivado-/Vtb-Prozesse, `quellen.sha256`,
mindestens 20 GB frei, Kopie gleich Hauptbaum, Paketliste) und Nachprüfungen (`ap50_bewertung.py`, Vergleich
Kopie/Hauptbaum, `make -C tb/ap53 k8` und `quellen.sha256` im Hauptbaum), je in eigener systemd-Scope. (3) Beide
Teile in der cgroup `hnap.slice`; Teil 2 mit `memory.max` 18 GiB (`gesamtlauf_teil2.out:5`), die Grenzwerte in Teil 1 sind nicht protokolliert. (4) **Zwei `run_all.sh`-Aufrufe statt einem**, weil die VM
zwischen ap40 und ap50 abgestürzt ist; zwischen den Teilen liegen Neustarts der VM und die Verkleinerung ihres
Speichers von 26 GB auf 25000 MB. (5) **ap00 zweimal** (Teil 1 und Wiederholung zu Beginn von Teil 2); das Protokoll
von Teil 1 ist dabei überschrieben worden (oben). (6) Teil 2 mit `AP50_JOBS=4 AP50_BUILD_JOBS=4` statt 8/8
(`gesamtlauf6b.sh:14`; Regel seit dem Absturz). (7) Zwischen den Teilen sind im Hauptbaum `tb/run_all.sh`
(nur Vorgabewerte und Kommentar der Speichergrenze) und `docs/abweichungen/ap40.md` (Vermerk am Ende von §12) geändert
und vor Teil 2 in die Kopie nachgezogen worden; Teil 1 hat also die Fassungen vom Start (08:25), Teil 2 die vom
Mittag geprüft. Nach `gesamtlauf6b.sh:15-18` liest kein anderes schon bestandenes Paket diese Dateien als
Prüfgegenstand; von den Paketskripten (`tb/*/*.py`, `tb/*/*.sh`, `tb/*/Makefile`) nennen sie nur
`tb/ap00/run_ap00.sh` (Prüfgegenstand `tb/run_all.sh`) und `tb/ap40/ap40_report.py` (Verweis auf
`docs/abweichungen/ap40.md` im erzeugten `RESULT.md`). (8) Vor Teil 2 sind die Bauordner des abgebrochenen
ap50-Versuchs gelöscht worden (Treiber `gesamtlauf6.sh:21`: nichts abräumen; das Aufräumen regelt `KORREKTURPLAN.md:607`). (9) Die Reihenfolge von Schlussprüfung 1 („vor jeder
Dokumentänderung“) war für einen neuen Lauf nicht mehr einzuhalten – Lauf 6 prüft dafür den Endstand nach der
Dokumentkonsolidierung, dem Nachtrag zu tb/ap42 und AP-56 und der Begrenzung der Rechenlast.
(10) Während Teil 2 (12:01, in ap50) ist der Korrekturplan um den zweiten Nachtrag ergänzt worden (`final_writes` 11 → 16 Einträge, oben); tb/ap56 lief danach und hätte ohne ihn an W7b nicht bestanden. (11) Die Nachprüfung `make -C tb/ap53 k8` im Hauptbaum bestand erst im zweiten Aufruf, nachdem 16 leere Verzeichnisse in `scratch/ap53/tree` wiederhergestellt waren (Tabelle, letzte Zeile).

**Was der Lauf belegt:** Alle 36 Pakete (ohne ap41/ap42) haben in einer frischen Kopie des Hauptbaums vom 2026-11-26 08:25 (vor Teil 2 um die zwei geänderten Dateien ergänzt) ein Ergebnis und bestehen bis auf ap50: 29 in Teil 1 (darunter ap40 mit der Begrenzung der Rechenlast), ap56 und ap51 … ap55 in Teil 2, ap00 in beiden Teilen; ap50 mit genau K2b offen (`AP50_BEWERTUNG PASS`). Kein Paket des Laufs ist an einer Prüfung gescheitert und deshalb wiederholt worden (ap00 lief zweimal, weil `tb/run_all.sh` geändert war); gescheitert und nach einer Wiederherstellung wiederholt ist nur die Nachprüfung `make -C tb/ap53 k8` im Hauptbaum (Abweichung 11). `rtl/` der Kopie ist gleich dem Hauptbaum, `quellen.sha256` besteht zu Beginn beider Teile und am Ende. **Was er nicht belegt:** (a) den Bitstrom – ap41/ap42 sind bewusst nicht
gefahren; seine Frische zeigen `quellen.sha256` zu Beginn beider Teile (`gesamtlauf.out:7`,
`gesamtlauf_teil2.out:8`) und am Ende und `make -C tb/ap42 all` im Hauptbaum (S3); (b) den Übertragungsteil
von ap55 mit Erzeugnissen der Kopie: der Kopie fehlt der Bitstrom, deshalb nimmt ap55 Bitstrom und
`sw/build/arm_static` aus dem Hauptbaum (`tb/ap55/run_ap55.py:517-523`, wie in Lauf 3, §19.8 (c)); (c) die
Dokumentänderungen dieses Nachtrags – die Kopie hat ARCH, PLAN, docs/11 und `UEBERGABE.md` im Stand vor ihnen; von den
Prüfungen des Laufs liest nur ap31 eines dieser Dokumente (ARCH §8, das dieser Nachtrag nicht berührt); den Endstand
belegen die Abschlussläufe im Hauptbaum (unten); (d) am Gerät ist nichts davon gelaufen; (e) einen ununterbrochenen
Lauf auf genau einem Stand: zwischen den Teilen liegen ein Absturz, Neustarts und die Änderung zweier Dateien, und auf
dem Stand von Teil 2 ist nur ap00 wiederholt.

**Meilenstein MK:** von der steuernden Sitzung als erreicht geführt, mit Vermerk: der maßgebliche Gesamtlauf Nr. 6 lief wegen des Absturzes der VM in zwei Aufrufen, der Korrekturplan wurde während Teil 2 ergänzt, und die Nachprüfung k8 bestand erst nach einer Wiederherstellung (Abweichungen (1)–(11) oben); kein Paket des Laufs außer ap50 ist an einer Prüfung gescheitert. Vorbehalt: die Abschlussläufe müssen bestehen (Nachtrag von `scratch/korrektur/schluss/ABSCHLUSS.md`). Der Nutzer hat die Feststellung nicht ausdrücklich getroffen; verlangt er den Wortlaut „ein Aufruf“, muss der Lauf ohne Unterbrechung wiederholt werden (PLAN §5).

**Dokumente dieses Nachtrags** (Fassungen davor mit sha256: `scratch/korrektur/schluss/nachtrag/doku6/vorher/`, gleich
`…/doku/vorher/`; Bearbeitung `…/doku6/ed_nachtrag6.py`, Werte des Laufs eingesetzt mit `…/doku6/fuelle.py`; die für
Lauf 5 vorbereitete Fassung in `…/doku/` ist überholt): in diesem Dokument Kopf (Korrektur-Stand,
Bearbeitungsskripte, Zeilenwachstum), §16.2 Nr. 50 (AP-56 durchgestrichen und berichtigt, AP-42 Grenze des Schutzes)
und Nr. 54 (neu), §19 Kopf, §19.2 (AP-56, AP-42, AP-50), §19.7 (Hinweis 4, Schlussprüfung 3), §19.8 (Lauf 3 als
Vorgeschichte), §19.9 (`BERICHT.md`, letzter ap31-Lauf) und dieser Abschnitt, bis Zeile 1977 ohne Zeilenverschiebung,
danach bis zum Ende von §19.9 um 11 Zeilen tiefer, das Review-Protokoll um 319; in PLAN Kopf, AP-56, AP-42, AP-50 und §5 (MK), ohne
Zeilenverschiebung; in docs/11 der Statusblock (Zeile 5), ohne Zeilenverschiebung; `UEBERGABE.md` (Kopf, §1, §3, §4, §5a, §5b, §5c,
§6, §7, §8, §9, §10); `BERICHT.md` neu geschrieben (Stand 2026-11-26); `scratch/korrektur/schluss/ABSCHLUSS.md` Abschnitt 9 (Nachtrag, Liste
der geänderten Stellen dort).

**Abschlussläufe.** Nach der letzten Änderung an diesem Dokument im Hauptbaum, nacheinander, die make-Befehle je in eigener Scope in
`hnap.slice`: `sha256sum -c --quiet tb/ap41/build/out/quellen.sha256` (direkt), `make -C tb/ap42 all`, `make -C tb/ap56 all`,
`make -C tb/ap01 all`, `make -q -C sw arm-static`, `make -C tb/ap53 k8` und zuletzt `make -C tb/ap31 all`; Befehle,
Exit-Codes, Messwerte, der sha256 dieses Dokuments vor und nach dem ap31-Lauf und die neue Prüfsummenliste
`scratch/korrektur/sha_nach_nachtrag.txt` (Bezug für künftige Änderungen anstelle von `scratch/korrektur/sha_nach_doku.txt`) stehen im
Nachtrag von `scratch/korrektur/schluss/ABSCHLUSS.md`.

---

## Review-Protokoll

Stand: 2026-11-23. Vollständigkeits- und Korrektheitsprüfung von `ARCHITEKTUR.md` und `IMPLEMENTIERUNGSPLAN.md` gegen den
HNAP-Quelltext (`master` 8c70b68) und die Specs. Korrigierte Stellen sind im Text mit **[Review]** markiert. Fassungen vor
der Prüfung: `fpga/scratch/review_final/ARCHITEKTUR.before_review.md`, `IMPLEMENTIERUNGSPLAN.before_review.md`; die
Ersetzungen selbst stehen in `fpga/scratch/review_final/fix_arch.py` (25) und `fix_plan.py` (36).

### Was gelesen wurde

- **Vollständig:** beide geprüften Dokumente; `H/phy/phy_bs.c`, `phy_ue.c`, `phy_common.c`, `phy_common.h`,
  `phy_config.c`, `phy_config.h`, `phy_bs.h`, `phy_ue.h`; `H/mac/mac_channels.c`, `mac_common.c`, `mac_bs.h`,
  `mac_config.h`; `H/platform/pluto_gpio.c`.
- **In den für die PHY und die Naht maßgeblichen Teilen:** `L/src/multichannel/src/ofdmframesync.c:150-1400`,
  `ofdmframegen.c:95-397`; `H/mac/mac_bs.c:60-300,380-685`, `mac_ue.c:60-366`, `mac_messages.h:25-130`;
  `H/runtime/client.c:40-420`, `basestation.c:36-60,95-330`; `H/platform/pluto.c:180-300`.
- **Stichproben:** CRC-Polynome, Scrambler-Maske, Faltungscode-Polynome, m-Sequenz, NCO-Index, QPSK- und QAM-Softbit-Formel
  (`L/include/liquid.internal.h:83-84,1830-1833`, `F/fec.h:13-14`, `L/src/sequence/src/msequence.c:51,166-177`,
  `L/src/nco/src/nco.c:359-363`, `L/src/modem/src/modem_qpsk.c:77-108`, `L/src/modem/src/modem_common.c:440-515`).
- **Specs:** D02 §6.2, §11, §12; D03 §11, §12, §14, §15; D04 §4.6–§4.9; D05 §7–§9; von D01, D02, D03, D05 außerdem die
  Gliederung. **Nicht** erneut gelesen: D06–D10, `test_mac.c`, `platform_simulation.c`, die liquid-Quellen von FEC,
  Interleaver und Modem über die Stichproben hinaus, alle ADI-/openwifi-Quellen. Aussagen des Dokuments zu Plattform,
  Takt, ADI-IP und Linux (§4, §9 erster Teil, §15 R1/R12/R13) sind **ungeprüft übernommen**.

### Nachgerechnet bzw. gemessen in dieser Prüfung

| Punkt | Ergebnis |
|---|---|
| Richtung der Interleaver-Tabelle (§1.3 Nr. 1) | erneut gemessen für MCS 0, 1, 5, 6, je 7 DL-Slots aus `dl_mcsN/s2_fecout_bits.txt` → `s3_intlv_bits.txt`: `out[tab[i]] = in[i]` 7/7, `out[i] = in[tab[i]]` 0/7. Bestätigt |
| ROM-Größe 16 104 | Summe nachgerechnet, stimmt |
| Transportblockgrößen 62/93/125/187/188/282/251 Bytes | aus `get_tbs_size` (`H/phy/phy_common.c:120-125`) mit 504 Zellen nachgerechnet, stimmen |
| DLCTRL 6 Bytes → 112 Codebits → 56 Zellen (32 + 24); Sync-Info/ULCTRL/RA 3 Bytes → 64 Codebits → 32 Zellen | nachgerechnet, stimmen |
| Slotlagen DL `4+15s…17+15s`, UL `15s(+4)…+13`, ULCTRL 30/32, RA 49…54, Sync 59…62, RA-Fenster ab 48, `rach_timing`-Formel | gegen `phy_bs.c:212-213,331-337,384,530-538,567,581`, `phy_ue.c:519-533,628,679-685` geprüft, stimmen |
| Pilot-Fit-Gewichte `(1052 + 4x)/8400`, `(8x + 4)/8400` | aus Σx = −4, Σx² = 1052, n = 8 nachgerechnet, stimmen |
| Schwellen 501,76 = (0,35·64)², 368,64 = (0,30·64)² | aus `ofdmframesync.c:601,618,633,809-810,822` hergeleitet, stimmen |
| Sample-Indizes S0a `t0+1`, S0b `t0+33`, CFO-Fenster `t0−34…t0+29`, S1 `t0+33+68−round(tau')+32n` | aus den Timern (`:637-638,661,709-713,743,786-788,873`) nachvollzogen, stimmen |
| TX-Pegel: 256-QAM-Achse ≈ 95 400, Pilot 82 938 (s18.6), Viterbi 2 262 Schritte bei MCS 5, 147 kbit Entscheidungs-RAM, Adressfenster §8.1 überlappungsfrei | nachgerechnet, stimmen |
| Fristen 4,25 ms (Referenz), 22 Symbole (BS), 29 Symbole (UE) | aus `basestation.c:198` und dem Raster nachgerechnet, stimmen |
| Vektorbestand 238 Dateien + `SHA256SUMS`, `dl_mix` 59/59, `dl_mcs0` 4/4 | Dateizahl und `summary.txt`/`r5_result.txt` gelesen, stimmen |

### Gefundene Fehler und Lücken (alle im Text korrigiert)

| Nr. | Befund | Beleg | Korrektur |
|---|---|---|---|
| F1 | **Vorzeichen des Timing Advance.** `tx = rx − 34·68 + Offset − TA` lässt das UE mit wachsendem TA **später** senden. Die Referenz sendet früher. Der Fehler steht gleichlautend in allen drei Entwürfen | `H/runtime/client.c:208-223`, D03 §11.2 | ARCH §5.2, §8.2 (`TIMING_ADVANCE`), §10; Plan AP-16, AP-40 (Nachweis des Vorzeichens) |
| F2 | **`SYNC_RSSI_E` läuft über.** Die Energie des Fensters ist u38; als u32 mit LSB² = 2^−30 läuft sie ab −12 dB über, 3 dB über dem AGC-Sollwert | `ofdmframesync.c:596-601`, `H/phy/phy_config.h:58` | ARCH §8.2: Register = `E[37:6]`; §8.3; Plan AP-31 |
| F3 | **Ratenwandler verletzen `CPS_MIN = 128`.** ×8-Polyphase braucht 136 Produkte je 256-kHz-Abtastwert und Komponente, der ungefaltete ÷8-FIR 129 | ARCH §6.2 selbst | ARCH §6.2, §7: ausgenommen, ≥ 160 Takte; Plan Regel 5, AP-30, AP-40 Nr. 5 |
| F4 | **SEEK-Raster nach 16 S1-Fehlversuchen** fehlte: erste Auswertung nach 32 statt 64 Abtastwerten | `ofdmframesync.c:865-873`, D04 §4.6 | ARCH §6.5; Plan AP-M3, AP-24 |
| F5 | **Fensterlage der BS-Nutzerkontexte** war nicht festgelegt. Ein gebundener Kontext empfängt im BS-Symbolraster, nicht im RA-Timing | `H/phy/phy_bs.c:585-592,608,612`, `ofdmframesync.c:910`, D02 §6.2 | ARCH §5.4; Plan AP-M3, AP-26, AP-28 |
| F6 | **`pilot`-Bit der Symboltabelle ≠ `pilot_symbols`** an DL-SF0-Symbol 62 (Sync-Info mit Piloten) und an den Präambelsymbolen; die verlangte Prüfung gegen `cfg.txt` hätte dort einen Scheinfehler oder eine falsche Vorgabe erzeugt | `H/phy/phy_bs.c:537-538,163`, `H/phy/phy_ue.c:587-589` | ARCH §5.3; Plan AP-01 |
| F7 | **Kein normaler UL-Empfang im RA-Fenster** (RX-SF0, Symbole ≥ 48) war nicht genannt | `H/phy/phy_bs.c:576-594`, `H/mac/mac_bs.c:602-603` | ARCH §6.5 (`hnap_slotctl`); Plan AP-28 |
| F8 | **Übernahme der RX-Epoche in den Sendezähler** war ungeregelt (nur für TA genannt); jeder Re-Sync hätte ein laufendes Sendesymbol kürzen oder dehnen können | `H/runtime/client.c:200-227`, `H/mac/mac_bs.c:489-491` | ARCH §5.2; Plan AP-16 |
| F9 | **Scheduler-Ziel aus dem laufenden Zähler:** ein verspäteter Lauf hätte die gerade gesendete Parität beschrieben | `H/mac/mac_bs.c:517-523`, `H/mac/mac_ue.c:186` | ARCH §2.3, §8.2 (`SCHED_SNAP`), §9; Plan AP-31, AP-50 |
| F10 | **„Einzige MAC-Anpassung“ war zu optimistisch:** sieben direkte Strukturzugriffe zwischen MAC, Runtime und PHY laufen an der Funktionsschnittstelle vorbei (UL-MCS, `ue_destroy`, `userid`, `rach_try_cnt`, `is_associated`, `timing_advance`, `get_tbs_size`) | `H/phy/phy_bs.c:323`, `H/mac/mac_bs.c:46-55,175-176`, `H/mac/mac_ue.c:69,81,90,134`, `H/phy/phy_ue.c:517`, `H/runtime/client.c:208` | ARCH §9 (Tabelle); Plan AP-50 |
| F11 | **RA-Auslösung:** die Referenz sendet den RA-Burst in jedem Frame selbsttätig; `send_ra` ist einmalig. Wer neu auslöst und `rach_try_cnt` zählt, stand nirgends | `H/phy/phy_ue.c:463-468,517-533` | ARCH §8.4; Plan AP-22, AP-50 |
| F12 | **UE-Latch je Slot** war unbestimmt (`COMMIT` kennt nur Paritäten), der PTT-Vorlauf fehlte im Latch-Zeitpunkt | ARCH §8.2/§8.4 | ARCH §8.4 |
| F13 | **Einseitige Toleranz von `UL_OFFSET_SMP`:** zu frühes UE wird verworfen, mehr als 255 Abtastwerte werden abgeschnitten | `H/phy/phy_bs.c:407-412`, `H/mac/mac_messages.c:90` | ARCH §5.2, §15 R4, §16 Nr. 15; Plan AP-61 |
| F14 | **Wortbreite der Sync-Metriken** fehlte in §6.1; der divisionsfreie Vergleich braucht ≈ 100 bit oder eine Blocknormierung | hergeleitet aus §6.1 | ARCH §6.1, §16 Nr. 13; Plan AP-M3 |
| F15 | **Zeitbudget:** Kanalschätzung ≤ 8 000 + S1-FFT ≤ 700 = 8 700 von 8 704 Takten bei `CPS_MIN`; Entzerrer-Schätzung 1 500 und DLCTRL 600 zu niedrig | ARCH §7 | ARCH §7; Plan AP-25 (≤ 6 000), AP-26 (≤ 3 000) |
| F16 | **Zwei Referenz-Eigenheiten fehlten** in §11: Weitersenden alter UL-Belegung bei Sync-Verlust; fehlendes DLCTRL bei ausgefallenem Scheduler | `H/mac/mac_ue.c:209`, `H/runtime/client.c:136-141`, `H/phy/phy_bs.c:547` | ARCH §11 Nr. 18, 19 |
| F17 | **Belege:** TX-Gain-Regel stand unter der Zeilenangabe der AGC; `SYNC_THR`-Vorgaben in u16.6 nicht exakt; CTX-Fenster mit 36-bit-Einträgen in 32-bit-Worten nicht bemessen | `H/runtime/client.c:142-153,333-336` | ARCH §2.2, §8.1, §8.2 |
| P1 | **Plan: Model-Bausteine ohne Paket.** `cordic.py`, `divu.py`, `nco.py`, `ringbuf.py` waren Prüfquelle von AP-15/AP-19, aber keinem Paket zugeordnet; AP-19 hing damit unausgesprochen an AP-M3 | Plan §3 | AP-M1 liefert sie; AP-15, AP-19 hängen an AP-M1; Wellen angepasst |
| P2 | **Plan: fehlende Abhängigkeiten.** AP-22 → AP-H1 (`inject`), AP-23 → AP-M2, AP-32 → AP-16, AP-19, AP-60 → AP-41, AP-50, AP-61 → AP-60 | Plan §3 | ergänzt |
| P3 | **Plan: nicht prüfbare Kriterien.** „Paketfehlerrate nicht schlechter“ ohne Stichprobe und Schwelle (AP-M3, AP-27); „ohne CRC-Fehler“ ohne Dauer (AP-40); „Timing Advance geübt“ ohne Sollwert | Plan §3 | Messvorschriften ergänzt |

### Geprüft und ohne Befund

Scrambling (nur DLCTRL und Sync-Info, über 6 bzw. 3 Bytes), Interleaving (nur Datenslots), CRC-Aufteilung PS/PL (die in der
PL gebauten Kanäle haben keine `rand()`-Füllbytes, weil `writepos + 1 = payload_len`), DLCTRL-Nibble-Lage (`h4` = unteres
Nibble), Zellenreihenfolge 0…63, Pilot-Reihenfolge 46…61, 2…17, PN-Reset-Regeln DL/UL, Piloten in leeren DL-Slots,
Guard-Symbole, S0a/S0b-Lagen `(i+56)%64`/`(i+60)%64`, Soft-Reset-Umfang, CFO-Regler mit Divisor 64, CFO-Filter 0,8/0,2,
Re-Sync-Punkt (nach DL-Symbol 47 von Subframe 0), RSSI-Quelle `g0`, AGC und LO-Abgleich in der PS, PTT-Lücke, Kontextzahl
(Nutzer 2…15), Softbuf-/Cellfifo-/Viterbi-Größen, Festkommaformate der Sende- und Empfangszellen.

### Nicht geklärt (bleibt OFFEN)

1. Die Ressourcenzahlen in §7 sind weiterhin Schätzungen; nichts wurde synthetisiert. Die 5 DSP für `hnap_sync` gelten nur
   mit Blocknormierung (F14).
2. Befund §11 Nr. 18 ist aus dem Code abgeleitet, nicht in einem Lauf beobachtet.
3. Ob ein eigenes `ofdmframesync_destroy` den MAC-Patch ersetzt (§16 Nr. 14).
4. Die Symbol-Zuordnung „UL u zeitgleich mit DL u+34“ ist für die BS belegt (`H/phy/phy_bs.c:78-79`); auf der UE-Seite
   steht `tx_symbol = rx_symbol + 1 − 34 + COMP` mit einem unkommentierten „+1“ (`H/phy/phy_ue.c:160`, TODO im Quelltext).
   Ob daraus ein Symbol Versatz gegenüber der BS-Sicht folgt, wurde nicht nachgemessen; es geht in `UL_OFFSET_SMP` auf und
   wird in AP-40 über `rach_timing` sichtbar.
5. `UE_ULCTRL` ist ein einziges Register für beide Paritäten. Nach den Halbduplex-Regeln der MAC
   (`H/mac/mac_bs.c:493-498`) ist höchstens ein ULCTRL anhängig; nicht gegen einen Lauf geprüft.
6. Alle Plattformaussagen (AD9361-Taktung, ADI-IP-Register, UIO, Bauform) – siehe §16 Nr. 1–7.
