# AP-32 Debug- und Prüfinfrastruktur – Ergebnisprotokoll

Stand: 2026-11-24. Lauf: `make -C tb/ap32 all` → **Exit-Code 0**, letzte Zeile
`HNAP_TB_RESULT ap32 PASS checks=261 failed=0` (Dauer 9 min 41 s Wandzeit auf 24 Kernen; 40 Simulationen in 176 s,
dazu 4 + 14 Verilator-Kompilate und zwei Vivado-Synthesen nebenher). Werkzeuge: Verilator 5.020, Icarus Verilog 12.0,
`xvlog`/Vivado 2022.2, Python 3 (Standardbibliothek).

Messwerte je Einzelprüfung: `build/checks.txt` (eine Zeile je Prüfung mit Messwert), Zusammenfassung
`build/criteria.txt`, Zusatzwerte `build/info.txt`, Synthese `build/synth/`, Mitschriften `build/run/`.
Festlegungen über ARCH hinaus: `docs/abweichungen/ap32.md`.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_dbg.v` | Hülle mit Generic `HNAP_DBG` (0: keines der Module, nur Durchreichen), Fensterdekodierung FEC_IN/FEC_OUT/RXRING/TXRING |
| `rtl/hnap_dbg_ring.v` | RXRING/TXRING (je 8192 × 32, Adresse `t_abs mod 8192`), RX-Eingangswahl (Antenne/Schleife/Einspeisung), Einspeisung mit angehaltener Zeit, TX-Abspielen mit Nullen, Trigger/Einfrieren, `RING_WPTR`, `err_ring_ovr` |
| `rtl/hnap_loop.v` | Schleife TX → Verzögerung (1…4095) → Pegel → CFO-Dreher (eigene `hnap_nco`, `in_up = 1`) → xorshift-Rauschen → RX |
| `rtl/hnap_trace.v` | TRACE: Abgriffe Softbits/Zellen/Sync-Metriken/Pilot-Fit als RXQ-Pakete `type = 14` über eigene `hnap_rxq_pack` |
| `rtl/hnap_fec_job.v` | FEC-Job FEC_IN → (Deinterleaving über ROM-Port b) → **gemeinsamer** Viterbi über die Naht `x_*` von `hnap_rx_backend` → Descrambler/CRC → FEC_OUT, `FEC_JOB.done/crc_ok` |
| `model/hnap_fxp/loop.py` | Golden-Model der Schleife (Dreher = `nco.mix_up`, AP-M1) |
| `tb/ap32/tb_ap32.v`, `tb_ap32_vithost.v` | Testbench (AXI-Lite über `hnap_axil_regs` + `axil_bfm`, echte `hnap_timebase`, `hnap_viterbi27`, `hnap_ilv_rom`, `hnap_rxq`); Nachbau der Naht `x_*` |
| `tb/ap32/ap32_prep.py`, `ap32_check.py`, `run_ap32.sh`, `Makefile`, `synth_dbg.tcl` | Stimuli/Sollwerte, Auswertung, Ablauf, Vivado-OOC-Synthese |
| `tb/ap32/patch/hnap_timebase_lost_hold.diff` | Änderungsvorschlag für `hnap_timebase` (nicht eingespielt, §OFFEN 1) |
| `docs/abweichungen/ap32.md` | Schnittstellen, Festlegungen, Befund Zeitbasis |

## Abnahmekriterien (PLAN §3, AP-32)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K1 | Ring-Adresse = `t_abs mod 8192` | **erfüllt** | RXRING-Abzug (8192 Worte über AXI) nach der Einspeisung gegen den Vektor `r0_rxin_i12` (Ebene A): 9 Abzüge (`dl_mix` Echtzeit 128 / 390-391, angehalten 128 / 390-391, angehalten mit langen Pausen; `dl_mcs3` 4 Läufe), je 8192 Worte geprüft, **0 Abweichungen**; `RING_WPTR`-Format `{tw[15:0], 000, tw[12:0]}` stimmt (z. B. `0x10001000` bei tw = 69 632). Dazu Antennenbetrieb: 2 Abzüge nach dem Trigger gegen den mitgeschriebenen Strom (K9, 0 Abweichungen), Antennenstrom lückenlos (19 218 / 18 527 Werte) |
| K2 | Einspeisung mit angehaltener Zeit liefert denselben Abtaststrom wie die Echtzeit-Einspeisung | **erfüllt** | `dl_mix` (69 632 Abtastwerte) und `dl_mcs3` (8 704): Strom Index → Wert an der Empfangskette in allen Läufen = Vektor (**0 Abweichungen**, Index lückenlos) und paarweise gleich: Echtzeit 128 und 390/391 Takte je Abtastwert; angehaltene Zeit mit abgenommener Zeitbasis (Zeit stand 3 094 / 3 102 / 1 182 / 1 184 mal, zusammen bis 5,7 Mio. Takte, längste Pause 3 705 Takte < `LOST_CLKS`); angehaltene Zeit mit Zeitbasis + `lost_hold`-Patch (581 Stillstände, längste Pause **39 514 Takte** > 4096, kein `tb_lost`). Einschränkung siehe OFFEN 1: ohne Patch springt `t_abs` bei Pausen > `LOST_CLKS` (Gegenbeispiel unter NEG) |
| K3 | FEC-Job bytegleich zu `r4` für alle MCS | **erfüllt** | 2 630 Aufträge über AXI (FEC_IN schreiben, `FEC_JOB.start` mit `WSTRB[2]`, `done` abfragen, FEC_OUT lesen): Basis 350 (`dl_mcs0…6`, `dl_mix`, `loop_mcs0/6`; davon 232 `r3/b3 → r4/b4`, 31 mit Descrambler, 87 mit `deintlv` aus `r2_llr`), Erweiterung 1 380 (`inj_*`, `dlch_mix`, `loop_*_ext/_ta/_ch` a- und b-Seite), 900 gestörte Blöcke (`vitstress`, 100 je Größe): **280 730 Bytes, 0 Abweichungen**, `crc_ok` 0 Abweichungen gegen `crc.py`, `done` in allen Aufträgen; alle 7 MCS und beide Steuerkanalgrößen. Fensterrandfälle (FEC_OUT-Wort 128 liest 0, FEC_OUT nicht beschreibbar, FEC_IN mit `WSTRB`, `start` ohne `WSTRB[2]` wirkungslos, unzulässige Aufträge → `done`, `crc_ok = 0`, kein Dekoderauftrag) erfüllt |
| K4 | `hnap_loop`: Verzögerung exakt, CFO-Dreher gegen Model | **erfüllt** | Ebene B gegen `loop.py` in 8 Läufen × 2 Strobe-Rastern (23 300 Abtastwerte je Raster, **0 Abweichungen**), darunter ein Lauf mit 15 Registeränderungen während des Betriebs (Verzögerung 300→37→2048→1, CFO ±, 0x7FFFFFFF, 0x80000000, 0, Pegel 2/5/15, Rauschen 0/7/20/255, Vollausschlag-Strom mit Sättigung). Verzögerung unabhängig vom Model (`rx[t] = tx[t − D]`, davor 0): `LOOP_DELAY` = 1, 2, 68, 1000, 4095 exakt, 0 wirkt wie 1 (festgelegt, ap32.md §6), 0 Abweichungen. Dreher Ebene C: Drehfrequenz aus dem Strom 0,018 847 rad/Abtastwert, Soll 0,018 850 (`LOOP_CFO = 0x00C49BA6`), positives Vorzeichen |
| K5 | mit `HNAP_DBG = 0` synthetisiert das Design ohne diese Module | **erfüllt** | Vivado 2022.2, OOC, xc7z020clg400-1, `hnap_dbg` mit `-flatten_hierarchy none`: `HNAP_DBG = 0` → **keine** Unterinstanz, 1 LUT, 66 FF (Durchreich-Register), 0 Block-RAM, 0 DSP; `HNAP_DBG = 1` → alle 8 Modulinstanzen, 1 382 LUT, 1 084 FF, 22 RAMB36 + 2 RAMB18, 1 DSP, WNS +3,31 ns (10 ns). Simulation mit `HNAP_DBG = 0`: RX- und TX-Strom unverändert durchgereicht (1 508 bzw. 1 500 Werte), Fenster unbelegt (`xb_hit = 0`, SLVERR nach `XB_TIMEOUT`), `RING_WPTR` = 0 |

Bezugsgrößen der Sollwerte: FEC aus `r4`/`b4`/`a4`/`vit_*_out_bytes` der C-Referenz (Ebene A), `crc_ok` aus
`model/hnap_fxp/crc.py`; Einspeisung und Ring aus `r0_rxin_i12` (I12 << 4, Ebene A); Schleife aus `loop.py`
(Ebene B, Dreher = `nco.py`) und zusätzlich modellfrei. Kein Sollwert stammt aus dem RTL.

## Weitere Kriterien (PLAN §1)

| # | Kriterium | Ergebnis | Messwert |
|---|---|---|---|
| K0 | Vektorbestand (Regel 7) | erfüllt | `sha256sum -c`: `ref/vectors` 238 Dateien, `ref/vectors_ext` 538 Dateien, rc = 0 |
| K6 | drei Werkzeugstufen (Regel 4) | erfüllt | `tools/lint.sh` für `hnap_fec_job`, `hnap_dbg_ring`, `hnap_loop`, `hnap_trace`, `hnap_dbg`: je `iverilog=OK verilator=OK xvlog=OK`; `hnap_dbg` mit `HNAP_DBG = 0`: iverilog ohne Meldung, `verilator --lint-only -Wall` rc 0; Testbench mit `--tb` OK |
| K7 | Strobe-Vertrag (Regel 5) | erfüllt | Schleife (8 Läufe), Abspielen, Trigger-Ringabzug, Echtzeit-Ringabzug: Mitschriften mit 128 fest und 390/391 **dateigleich** (21 Dateivergleiche; Echtzeit-Einspeisung zusätzlich Strom gleich); FEC-Job (VR) mit zufälliger Annahmeverzögerung 0…3000 Takte je Auftrag: 350/350 Ergebnisse gleich |
| K8 | Budget (Regel 6) | erfüllt | `err_budget` 0 Pulse in allen Läufen; Schleife `tb_stb` → neuer Ausgangswert max. **17 Takte** (Grenze 120); Fensterantwort `xb_req` → `xb_ack` max. **3 Takte** (`XB_TIMEOUT` 255); FEC-Job MCS 5 Start → `done` (inkl. Abfrageraster) **11 605 Takte** (Viterbi allein 11 593, AP-17); TRACE ohne RXQ-Verlust (`n_drop` = 0) |
| K9 | Zusatz | erfüllt | TX-Abspielen: erster Umlauf 8 192 Werte gleich dem Ring, danach genullt bzw. nachgeschrieben (1 000 Werte, 0 Abweichungen), Schleife D = 1 auf dem Abspielstrom (9 192 Werte); Unterlaufmeldung genau einmal beim ersten fälligen ungeschriebenen Wort (t = 8 292), in der Echtzeit-Einspeisung erst hinter dem Vektorende, sonst nie; Trigger über `trig_src[3]`: `tw = t_trig + POST + 1` (14 097), danach eingefroren; Sofort-Trigger nach Neuschärfen ±1; `freeze`-Bit; TRACE: 11 870 RXQ-Worte (37 Pakete inkl. Verlust-, Kürzungs-, Abbruch- und Auswahlwechselfällen) gleich dem Format ARCH §8.3 |
| NEG | Empfindlichkeit | erfüllt | 14 RTL-Mutanten alle erkannt (Ringadresse +1: 7 656 Worte falsch; Einspeiseindex: 8 083; Füllstand ohne 2-Takt-Vorlauf: 1 253; ohne Nullen: 900; Trigger-Nachlauf −1; Pegel abschneiden: 2 206; Dreher-Richtung: 2 905; Verzögerung −1: 1 465; Rauschskala: 3 539; FEC ohne Descrambler: 31 Aufträge; CRC16-Bytelage: 276 CRC; ohne Deinterleaving: 87 Aufträge; TRACE ohne `lost`: 2 Worte; ohne Kürzung); 4 verfälschte Soll-/Bezugswerte (je 1 Abweichung erkannt); angehaltene Zeit mit abgenommener Zeitbasis und Pausen bis 60 000 Takte: `tb_restart` nach 281 Abtastwerten, Strom weicht ab (erwartet, OFFEN 1) |

Informativ (nicht im Exit-Code, weil AP-23 parallel entsteht): derselbe FEC-Test über das **echte**
`rtl/hnap_rx_backend.v` (SHA-256 `f5cf20af…`, Stand 2026-11-24 10:42) statt des Nachbaus: Basis 350 und
Erweiterung 1 380 Aufträge, 161 030 Bytes, **0 Abweichungen**, 16/16 Prüfungen (`build/rxbe.txt`).

## Ressourcen (Vivado 2022.2, OOC, nur Synthese)

| Instanz | LUT | FF | RAMB36 | RAMB18 | DSP |
|---|---:|---:|---:|---:|---:|
| `hnap_dbg` (`HNAP_DBG = 1`) | 1 382 | 1 084 | 22 | 2 | 1 |
| ├ `hnap_dbg_ring` | 285 | 243 | 16 | 0 | 0 |
| ├ `hnap_loop` (mit `hnap_nco` 160/121/1 RAMB18/1 DSP) | 543 | 369 | 4 | 1 | 1 |
| ├ `hnap_trace` (mit `hnap_rxq_pack` 102/161) | 335 | 336 | 1 | 0 | 0 |
| └ `hnap_fec_job` (mit CRC 52/26, Scrambler 8/11) | 183 | 136 | 1 | 1 | 0 |
| `hnap_dbg` (`HNAP_DBG = 0`) | 1 | 66 | 0 | 0 | 0 |

ARCH §7 schätzt „Debug: Ringe, `hnap_loop`, TRACE, FEC-Job“ mit 900 LUT / 1 000 FF / 2 DSP / 18 RAMB36; gemessen
1 382 / 1 084 / 1 / 22 + 2 RAMB18 (Mehrbedarf: Verzögerungsspeicher der Schleife 4 RAMB36, TRACE-Puffer 1).
WNS nach Synthese +3,31 ns. Hinweis der Synthese: der TXRING (13 bit Adresse) wird ohne Byte-Write-Enable-Primitive
gebaut (Synth 8-6841, funktional ohne Belang).

## OFFEN

1. **Zeitbasis während der angehaltenen Zeit (für AP-40 zu entscheiden).** `hnap_timebase` erkennt nach
   `LOST_CLKS` = 4096 Takten ohne Strobe einen Taktausfall und startet `t_abs` neu. In der Einspeisung mit
   angehaltener Zeit (Gerät: jede Unterbrechung der PS > 41 µs) zerstört das den Strom. Vorschlag
   `tb/ap32/patch/hnap_timebase_lost_hold.diff` (Eingang `lost_hold = stall_active`), mit dem K2 auch bei Pausen
   bis 39 514 Takten erfüllt ist; eingespielt ist er nicht (abgenommenes Modul fremder Pakete). Mit den abgenommenen
   Modulen gilt K2 nur, solange die Zeit kürzer als `LOST_CLKS` steht (ap32.md §3).
2. Die Naht `x_*` folgt dem Stand von `hnap_rx_backend.v` (AP-23, parallel); die Abnahme benutzt einen Nachbau der
   Naht mit den echten Modulen `hnap_viterbi27`/`hnap_ilv_rom`, die Prüfung über das echte Backend ist informativ.
   Ändert AP-23 die Naht, sind `hnap_fec_job` und `tb_ap32_vithost.v` nachzuziehen. Der Vorrang zwischen eigenen
   Kanälen und FEC-Job liegt im Backend (dort zu prüfen).
3. `LAT_LOOP` (Schleifenlatenz-Messung, ARCH §6.7) ist nicht Teil dieser Dateien; Sache von AP-40.
4. Belegung von `trig_src[6:1]` und die Zuordnung der Abgriffe der Erzeuger (AP-23/24/26) zu den TRACE-Ports
   `tK_*` sowie die paketweise Zusammenführung von `rxq_wr_*` mit den anderen RXQ-Erzeugern macht `hnap_top`
   (AP-40); Vorschläge in ap32.md §2/§5.
5. Der Nachweis „ohne diese Module“ ist für `hnap_dbg` erbracht; für das Gesamtdesign (`hnap_top`) steht er mit
   AP-41 aus (dort zusätzlich `FEATURES` passend setzen und die Fensteradressen bei `HNAP_DBG = 0` beantworten).
6. Nur Synthese (OOC), keine Platzierung; keine Gatter-Simulation des Synthese-Ergebnisses.
7. Ein Überlauf des RXRING (PS liest zu langsam) ist ohne PS-Lesezeiger nicht erkennbar und wird nicht gemeldet;
   der Unterlauf des TXRING wird nur erkannt, solange die PS höchstens 8191 Worte voraus schreibt (ap32.md §2).
8. Vergleich FEC-Job gegen libfec-NEON am Gerät (ARCH R9) gehört zu AP-61.
