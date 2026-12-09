# AP-23 Empfangs-Backend – Ergebnisprotokoll

Stand: 2026-11-24. Lauf: `make -C tb/ap23 all` → **Exit-Code 0**, letzte Zeile
`HNAP_TB_RESULT ap23 PASS checks=36 failed=0 (13.6 min)` (24 Kerne, 20 Simulationen parallel).
Werkzeuge: Verilator 5.020 (Massenläufe), Icarus Verilog 12.0 (Querprobe), `xvlog` Vivado 2022.2 (Lint),
Vivado 2022.2 (informative Synthese, `make synth`), Python 3.12.3 (Standardbibliothek; das Golden-Model
benutzt numpy 1.26.4 nicht auf diesem Weg).

Messwerte maschinenlesbar: `build/checks.txt` (jede Prüfung), `build/criteria.txt` (je Kriterium),
`build/runs.txt` (158 Läufe mit Takten, Füllständen, Überlappung), `build/latency.txt` (Zeit Kanalende → fertig),
`build/mutants.txt` (Negativproben); Konsolenausgabe des Abnahmelaufs: `make_all.out`.
Schnittstellen, Festlegungen und Auslegung der Kriterien: `docs/abweichungen/ap23.md`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_cellfifo.v` | Zellen-FIFO 512 × 34 bit `{tag, data}` (Zelle / CFO-Marke / Kanalende-Marke), VR, first-word-fall-through |
| `rtl/hnap_softbuf.v` | Softbuf 2 × 4096 × 8 (Ping-Pong) + 128 × 8 Steuerbereich, Belegungsverwaltung |
| `rtl/hnap_descr_crc.v` | Descrambler, CRC8/CRC16-Prüfung, DLCTRL-Parser (`ue_dlctrl`, Rohbytes), Sync-Info-Register, Paketbau über `hnap_rxq_pack`, CRC-Zählerpulse |
| `rtl/hnap_rx_backend.v` | Integrator: Auftrags-FIFO, Zellen-FIFO → `hnap_demap_soft` → Softbuf → `hnap_viterbi27` (ROM-Port b außen) → `hnap_descr_crc` → Paketstrom; Vorrang Steuerkanal > Daten > FEC-Auftrag; Ports für den zweiten Auftraggeber (AP-32) |
| `tb/ap23/tb_ap23.v` | skriptgesteuerte Testbench: DUT + `hnap_ilv_rom` + `hnap_rxq`, vier Zufuhrraster, Nachbildung des FEC-Auftraggebers, Kollisionsmonitor, Protokolldatei |
| `tb/ap23/ap23_prep.py` | Stimuli (Befehlsdateien) und Sollwerte: Ebene A aus den C-Vektoren, Ebene B aus dem Golden-Model, konstruierte Kanäle |
| `tb/ap23/ap23_check.py` | Auswertung eines Laufs gegen die Sollwerte (rechnet keinen Sollwert nach) |
| `tb/ap23/run_ap23.py`, `Makefile` | Ablauf aller Kriterien, Exit-Code |
| `tb/ap23/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (`make synth`) |
| `docs/abweichungen/ap23.md` | Schnittstellen und Präzisierungen |

Altbestand (abgebrochener früherer Lauf): `rtl/hnap_{cellfifo,softbuf,descr_crc,rx_backend}.v` und
`tb/ap23/tb_ap23.v` wurden gelesen; der Aufbau ist übernommen, Schnittstelle des zweiten Auftraggebers,
Sync-Info-Register, `init`-Steuerung, Ereignisbit-Reihenfolge, Abgriffe und die gesamte Prüfung sind neu bzw.
korrigiert (ap23.md, Vorspann). Keine Datei eines anderen Pakets wurde geändert.

## Prüfumfang

Läufe: 54 Prüfsätze, zusammen **158 Simulationen** (Verilator), dazu 7 Icarus-Läufe und 17 × 7 Mutantenläufe.

| Gruppe | Sätze | Kanäle je Lauf | Modi |
|---|---|---|---|
| Basis (`ref/vectors`) | `dl_mcs0…6`, `dl_mix` (UE, Auftrag mit dem ersten Symbol), `loop_mcs0/6` (BS, Auftrag nach der Endemarke, RACH aus `b3`), je `last_cell_erasure` 0 und 1 | 232: 22 DLCTRL, 9 Sync-Info, 87 DL-Slots, 10 ULCTRL, 102 UL-Slots, 2 RACH | 0, 1, 2, 3 |
| Erweitert (`ref/vectors_ext`) | `inj_dl_mcs0…6`, `inj_dl_mix`, `dlch_mix`, `inj_bs_loop_mcs0/6`, `loop_mcs0_ext`, `loop_mcs0_ta`, `loop_mcs6_ch`, `loop_mcs6_ext`, je LCE 0/1 | 536 | 0, 2 |
| Nutzernummer | `dl_mix` mit `userid` 5 und 12 | 19 | 0 |
| konstruiert (`syn`) | 72 DLCTRL (userid 2/5/13, 24 richtig, 48 mit falschem CRC), 10 Sync-Info, 4 ULCTRL, 4 RACH, 55 Datenslots MCS 0…6 (richtig / CRC-Byte falsch / Nutzbyte falsch, Auftrag vor/mitten/nach den Zellen), 2 verworfen, 3 ungültig, 4 mit Zellen-Unterlauf, 2 mit Überzahl, ohne/doppelte CFO-Marke, reservierte Einträge | 150 | 0, 1, 2, 3 |
| Szenarien | `pingpong` (4 Slots + FEC-Auftrag), `prio` (9 Kanäle in 3 Folgen), `xjob` (25 FEC-Aufträge aus `r3`/`r2`, gemischt mit 9 eigenen Kanälen) | – | 0, 1, 2, 3 |

Modi (PLAN §1 Regel 5 in der [Stufe-1]-Form für Module ohne `smp_stb`): 0 dichteste Folge (VR), 1 Zufallspausen,
zufälliger Gegendruck an RXQ- und x-Byteausgang, Zufallslatenz des x-Softbitports, 2 ein Zugriff je Strobe bei
128 Takten, 3 bei 390/391 Takten. In 2 und 3 läuft der Zellenstrom ohne Gegendruck (V) im Symbolraster der
Vektoren (68 Strobes je Symbol, Zellen eines Symbols nach dessen Ende; Lücken > 128 Symbole gekürzt).

## Abnahmekriterien (PLAN §3, AP-23)

| # | Kriterium (PLAN) | Ergebnis | Messwert |
|---|---|---|---|
| K1 | dekodierte Bytes aller Kanäle bytegleich zu `r4_dec_bytes` / `b4_bs_dec_bytes` | **erfüllt** | Basis: 1856 Kanal-Läufe (232 Kanäle × 2 LCE × 4 Modi), **0** Abweichungen; erweiterte Sätze 2144, 0; konstruierte/Szenario-Kanäle (Sollbytes aus der Konstruktion bzw. `r4`) 690, 0 |
| K2 | … bzw. nach Descrambling zu `s0_prescramble_bytes` | **erfüllt** | 2322 Prüfungen (Klartext DLCTRL/Sync-Info = `s0`, Nutzbytes DL-Slots = `s1`, konstruierter Klartext), 0 Abweichungen |
| K3 | `crc_ok` wie `r5_result.txt` | **erfüllt** | 5074 Prüfungen, 0 Abweichungen; bestätigt je Quelle: `r5` 1284 (crc 1), `s0` 474, `u1` 1824, `i5` 928, Konstruktion 224 (crc 1) und **340 (crc 0)** |
| K4 | DLCTRL-Parser = Zuweisungen aus `dl_assign.txt` für `userid` 2 und Broadcast; bei verfälschtem CRC alle 0 | **erfüllt** | 354 dekodierte DLCTRL gegen `dl_assign` (userid 2, 5, 12), 0 Abweichungen; 192 DLCTRL mit falschem CRC-Byte bzw. nach der CRC veränderten Nutzbytes → Zuweisungen 0 und `crc_ok` 0 in 192 von 192; `ue_dlctrl`/Rohbytes gegen das Model 2012 Prüfungen, `ue_syncinfo` 322 (Gains bleiben bei CRC-Fehler stehen), 0 Abweichungen |
| K5 | zwei Slots im Abstand eines Symbols ohne Kollision (Ping-Pong) | **erfüllt** | Monitor über **jeden** Softbit-Schreibzugriff aller 158 Läufe: 0 Schreibzugriffe in den Bereich, den der Dekoder liest; 8480 Bereichsprüfungen (Demapper-Bank = Dekoder-Bank, Steuerkanal im Steuerbereich), 0 Fehler. Szenario `pingpong` (Slots im Raster mit einem Lückensymbol, A durch FEC-Auftrag verzögert): Demapper schreibt Bank B, während der Dekoder Bank A liest – **320** solche Schreibzugriffe bei 128 Takten/Abtastwert, 8055 im dichten Modus, 7539 im Zufallsmodus; bei 390/391 Takten ist A fertig, bevor B kommt (0, erwartet); alle Slots bytegleich zu `r4` |
| K6 | Steuerkanal-Job hat Vorrang vor Daten-Job | **erfüllt** | Szenario `prio`, dichter Modus: Dekodierreihenfolge (Paketkennungen) `[0, 2, 1]` = A, C (DLCTRL), B (Daten) obwohl B früher bereit; Gegenprobe ohne Steuerkanal `[3, 4]`; zwei bereite Datenbänke + Steuerkanal + wartender Slot `[5, 7, 6, 8]` – 3 von 3 |
| K7 | RXQ-Pakete im Format ARCH §8.3 | **erfüllt** | jedes aus `hnap_rxq` gelesene Paket aller Läufe wortweise gegen das aus den Sollfeldern gepackte Paket (W0…W3, Länge, Bytelage, Füllbytes 0) und je Paket genau ein richtiger CRC-Zählerpuls: 9886 Prüfungen, 0 Fehler |

Zusätzlich aus dem [Stufe-1]-Ist-Stand des PLAN und PLAN §1 (gehen in den Exit-Code ein):

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Prüfsummen, HNAP-Baum unverändert | erfüllt | `sha256sum -c` in `ref/vectors` und `ref/vectors_ext`: rc 0; `git status --short` in `HNAP4PlutoSDR`: 0 Zeilen |
| K8 | Ebene B gegen `rx_backend.py` (m1…m5) in derselben LCE-Stellung | erfüllt | Zellen am Demapper, Softbits (Adresse und Wert, volle Länge), harte Symbole, Dekodereingang, Bytes, Klartext, `crc_ok`, Zuweisungen, `err_cell_short`/`err_job`: 42 670 Prüfungen, 0 Fehler |
| K8 | Softbits gegen die C-Vektoren (`r2`/`b2` Datenslots, `r3`/`b3` Steuerkanäle; Basis an den geschriebenen Positionen, `inj_*` im Vergleichsmodus volle Länge) | erfüllt | QPSK 1 748 032 Softbits, max \|Δ\| **0**; QAM 4 243 296, max \|Δ\| **1** (88 424 ≠, wie AP-18/AP-M2) |
| K9 | Strobe-Vertrag: gleiche Ausgaben in allen Modi | erfüllt | Inhaltsdigest (Zellen, Softbits, Dekodereingang, Bytes, Pakete, `ue_dlctrl`, `ue_syncinfo`, x-Bytes; je Kanal, ohne Zeitpunkte und Bankwahl) in **54 von 54** Sätzen über alle Modi gleich |
| K10 | Budget: kein Überlauf, jede Stufe rechtzeitig fertig | erfüllt | Zellen-FIFO im V-Strom (Modi 2, 3) 0 Überläufe, RXQ 0 verworfene Pakete, `err_len` 0; bei 128 Takten/Abtastwert (8704 Takte je Symbol): DLCTRL Endemarke → `ue_dlctrl_stb` ≤ **284** Takte (Grenze 2 Symbole), Sync-Info ≤ 173, ULCTRL/RACH ≤ 431 (Grenze 2 Symbole), DL-Slot ≤ **12 170** (1,40 Symbole), UL-Slot (Auftrag erst nach der Endemarke) ≤ **21 047** (2,42 Symbole; Grenze 15 Symbole = nächstes Slotende). 1930 Einzelprüfungen, 0 Fehler |
| K11 | drei Werkzeugstufen (PLAN §1 Regel 4) | erfüllt | `hnap_rx_backend`, `hnap_cellfifo`, `hnap_softbuf`, `hnap_descr_crc`, `tb_ap23`: je iverilog OK, verilator OK, xvlog OK |
| K12 | zweiter Auftraggeber (FEC-Job, ARCH §6.8 N7) | erfüllt | 25 FEC-Aufträge je Lauf (Softbits aus `r3` ohne ROM und aus `r2` mit Deinterleaving über `x_rom_*`), allein und zwischen eigenen Kanälen, alle Modi: Bytes = `r4`, `x_out_last` richtig, Port-Protokoll (Anforderungen nur bei `x_active`, ≤ 8 offen): 524 Prüfungen, 0 Fehler |
| K13 | RACH ab den Softbits (`b3 → b4`) | erfüllt | 20 RACH-Läufe: Softbits im Softbuf = `b3` exakt (auch bei LCE 1), Bytes = `b4` |
| K14 | Negativproben | erfüllt | **17 von 17** RTL-Mutanten erkannt (u. a. LCE für Sync-Info/RACH, Vorrang vertauscht, Bank bei Dekoderstart freigegeben → Kollision, ohne ROM, Sync-Info nicht entscrambelt, FEC ohne Nachrang, CFO-Marke ignoriert, CRC16 Little-Endian, Zuweisungen bei CRC-Fehler nicht 0, Broadcast nicht erkannt, Nibble-Tausch, Gains überschrieben, RACH-Zähler, FIFO-Lesefehler, eine Bank doppelt vergeben); 6 von 6 verfälschten Sollwerten (Bytes, Softbit, Dekodereingang, CFO, Zuweisung, Klartext) schlagen an |
| K15 | Querprobe Icarus Verilog | erfüllt | 7 Läufe (`dl_mcs5` LCE 1 Modus 0, `dl_mcs6` Modus 3, `loop_mcs6` Modus 1, `prio`, `pingpong` Modus 2, `xjob` Modus 1, `uid_u5`): alle bestanden, Inhaltsdigest gleich dem Verilator-Lauf in 7 von 7 |

Informativ (kein Kriterium): Sätze mit Kanal (`dlch_mix`, `loop_mcs6_ch`, Referenz mit unquantisiertem
Float-Eingang): QPSK 76 832 Softbits, 4 mit \|Δ\| = 1; QAM 1 011 488, max \|Δ\| 1 – Ursache die
s16.13-Quantisierung (AP-18 B1, AP-M2 B3); dekodierte Bytes dort 0 Abweichungen.

## Zeit und Füllstände

| Größe | gemessen |
|---|---|
| Zellen-FIFO, UE-Ablauf (Auftrag mit dem ersten Symbol), Modi 2/3 | max. 1 Eintrag |
| Zellen-FIFO, BS-Ablauf (Auftrag nach der Endemarke), Modi 2/3 | max. **506 von 512** (504 Zellen + CFO + Endemarke) |
| Viterbi-Warteschlange (`vit_qlevel`) | Raster: max 1; dichter Modus: max 2 |
| Dekoder MCS 5 (aus AP-17) | 11 593 Takte; DLCTRL 277 |
| ganzer Satz `dl_mix` (16 Subframes) | 8,37 Mio. Takte bei 128, 25,5 Mio. bei 390/391 Takten je Abtastwert |

## Informativ: Out-of-context-Synthese (`make synth`, xc7z020clg400-1, 10 ns, kein Abnahmekriterium)

| Modul | LUT | FF | BRAM-Kacheln | DSP | WNS |
|---|---:|---:|---:|---:|---:|
| `hnap_rx_backend` gesamt (ohne ROM und RXQ) | 3 470 | 3 027 | 10 (7 RAMB36 + 6 RAMB18) | 3 | +1,55 ns |
| darin `hnap_demap_soft` / `hnap_viterbi27` | 1 720 / 1 142 | 1 235 / 1 139 | 1 / 5,5 | 3 / 0 | – |
| `hnap_cellfifo` | 38 | 22 | 0,5 | 0 | +4,49 ns |
| `hnap_softbuf` | 20 | 5 | 2,5 | 0 | +7,82 ns |
| `hnap_descr_crc` (mit Scrambler, CRC, `hnap_rxq_pack`) | 332 | 518 | 0,5 | 0 | +4,91 ns |

Der kritische Pfad liegt im Demapper (AP-18, dort ebenfalls +1,5 ns). ARCH §7 schätzt für Demapper + Softbuf
1000 LUT / 3 BRAM, für `hnap_descr_crc` 400 LUT; Demapper-Überschreitung siehe AP-18 B3.

## OFFEN

1. **Kanal-Schnittstelle zu `hnap_slotctl` (AP-27):** Auftragsformat, CFO-/Endemarke und Reihenfolgeregel sind
   hier festgelegt (ap23.md §2), aber noch gegen keinen Erzeuger geprüft. Im BS-Ablauf bleiben 6 FIFO-Plätze
   Reserve; mehr Zusatzeinträge je Kanal brauchen ein größeres FIFO.
2. **RXQ-Schreib-Arbiter:** `hnap_rxq` ist nicht im Backend; der Zusammenbau (AP-27/AP-40) muss den Paketstrom
   mit TRACE und Sync-Ereignis auf `hnap_rxq` zusammenführen (paketweise, `wr_last`).
3. **Zweiter Auftraggeber:** die x-Ports folgen ARCH §6.8 N7 wörtlich (Dekoderports + ROM-Port-b-Mux); gegen das
   tatsächliche `hnap_fec_job` von AP-32 (parallel entstanden) ist die Naht nicht simuliert – geprüft mit einer
   Nachbildung in der Testbench.
4. **„Abstand eines Symbols“:** bei der Referenz-Zeitfolge überlappen Dekodieren und Demappen zweier Datenslots
   nicht von selbst (Abstand 12 288 Takte bei 128 Takten/Abtastwert gegen 11 593 Takte Viterbi MCS 5 – knapp);
   die Überlappung ist mit einem verzögernden FEC-Auftrag erzwungen und gemessen (K5). Ob AP-27 weitere Verzögerer
   (z. B. Sync-Ereignispakete) hat, ist dort zu prüfen.
5. **Ressourcen/Timing** nur nach Synthese außerhalb des Zusammenhangs, nicht platziert.
6. ARCH §6.6/§6.8 N7/§8.2/§8.3 sind nicht nachgezogen (Liste in ap23.md §8).
