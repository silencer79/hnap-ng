# AP-26 – Entzerrer, Pilot-Nachführung, Kontexte: Ergebnisprotokoll

Erzeugt von `tb/ap26/run_ap26.py` (Aufruf `make -C tb/ap26 all`) am 2026-11-24 22:17, Laufzeit 88 s. Alle Zahlen sind Messwerte dieses Laufs (`build/checks.txt`, `build/run/*.rpt`).

**Gesamtergebnis: alle harten Kriterien erfüllt** (Exit-Code von `make all` = 0).

## 1. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_eq_track.v` | Entzerrer `Z = X·R`, Pilot-Fit, CFO-Regler, Korrektur `e^{−jθ}/g`; bitgleich zu `model/hnap_fxp/eq_track.py` |
| `rtl/hnap_ctx_ram.v` | 16 Kontexte × 64 × 36 bit (1 RAMB36), Tor A Entzerrer, Tor B Kanalschätzung/Lader/Anlegen/`CTX_CMD`/Soft-Reset/Fenster CTX |
| `tb/ap26/tb_ap26.v` | Testbench (Verilator und iverilog): Auftragsstrom mit eingebetteten Sollwerten, X-Strom als eigener Prozess, Bremsen, Strobe-Raster |
| `tb/ap26/ap26_prep.py` | Stimuli und Sollwerte aus dem Golden-Model (Ebene B): Mitschnitt von `rx_top.run_ue/run_bs`, synthetische Sätze |
| `tb/ap26/run_ap26.py`, `Makefile` | Abnahme (`make all`), Protokoll; `make synth` informative OOC-Synthese (`synth_ooc.tcl`) |
| `docs/abweichungen/ap26.md` | Schnittstellen, Präzisierungen, Abweichungen gegenüber ARCH |

## 2. Abnahmekriterien (PLAN §3, AP-26)

| Nr. | Kriterium laut Plan | Messwert | Ergebnis |
|---|---|---|---|
| K1 | Ebene B exakt über 16 Subframes `dl_mix` | alle 948 Entzerrer-Aufträge, die der Model-UE-Empfänger in den 16 Subframes (0…15) ausführt (445 Pilot-Symbole, 2 Akquisitionen): Zellen (64 je Symbol), `p0`, `p1`, `g0`, `g1`, `Δθ`, Reglerkorrektur, `p1` roh, Kontextworte 40…49 und NCO-Zustand bitgleich; 8/8 Läufe (Betriebsarten 0…3, zwei Zufallssaaten, FRAC 17 und 14) ohne Abweichung, Ausgabedatei = Solldatei des Models (cmp) | erfüllt |
| K2 | Ebene B exakt über 48 Subframes `loop_mcs6` | alle 468 Aufträge des Model-BS-Empfängers über die 48 Subframes (1 RA-Symbol im Suchkontext, danach Binden an Nutzer 2 und 467 Nutzersymbole in 33 Subframes; 38 Soft-Resets, 236 PN-Resets): bitgleich, 10/10 Läufe (Betriebsarten 0…3, zwei Zufallssaaten, FRAC 17 und 14, Soft-Reset über `sr_*`) | erfüllt |
| K3 | Kontextwechsel je Symbol zwischen zwei Nutzern = zwei getrennte Läufe | Strom `two_ab`: Nutzer A (`loop_mcs6`, Kontext 2) und B (`loop_mcs6_ch`, Kanal mit CFO, Kontext 5) abwechselnd, 933 Wechsel 2↔5; Symbolblöcke je Kontext gleich den getrennten Läufen `two_a`/`two_b` (Kontext 2: 467, Kontext 5: 467, Kontext 0: 2 Blöcke) und gleich dem Model (Ebene B, im Paket erzeugt) | erfüllt |
| K4 | Soft-Reset setzt nur Pilot-PN und `first_pilots_received` | Abzug aller 64 Worte vor/nach Soft-Reset über `sr_*` (Kontext 7): geändert nur Wort [48] (PILOT 140 → 000); dazu 38 Soft-Resets im `loop_mcs6`-Ablauf über `job_soft_rst` und – gleiche Ausgabe – über `sr_*` (8/8 Läufe) | erfüllt |
| K5 | ≤ 3 000 Takte je Symbol | Auftragsannahme → `done`, Rechenwerke direkt angeschlossen: max **2266** Takte über 16146 Aufträge; FRAC 17 (gemeinsamer Dividierer): Pilot-Symbol 2262…2266, Datensymbol 1955…1955; FRAC 14: Pilot 2142…2146, Daten 1835…1835. Strobe-Raster: Auftrag fertig nach ≤ 17 (128 Takte) bzw. ≤ 5 (390/391) von 68 Strobes | erfüllt |
| K6 | Pilot-Symbol ohne Signal liefert gesättigte Zellen und kein Hängen | Satz `zero` (Tabelle §4): Pilot-Symbol mit X ≡ 0 → `g0 = 0`, `g` auf 1 begrenzt, Kehrwert gesättigt (Dividierer-Überlauf 40,40,40 von 40 Trägern), Zellen = 0 (Model ebenso); mit Signal auf den Datenträgern bei Piloten ≈ 0 bzw. nach einem Nullsignal-Pilot gesättigte Zellen (Z2, Z5); alle 36 Aufträge mit `done`, max 2266 Takte; bitgleich zum Model | erfüllt |
| K7 | Binden übernimmt `R`, NCO, `φ'`, `p1'`, `g'`, `g1'`, aber nicht die Fensterlage | `CTX_CMD` binden, Abzug Quelle (Kontext 0) vorher / Ziel nachher (64 Worte): abweichend nur Wort [42] (NREF 000019c4 → 0); `R[0..39]`, THETA, DTHETA, P0, P1, G0, G1, CNT, PILOT, REXP gleich; ebenso im echten Ablauf `loop_mcs6` (Wort [42]); Folge-Symbole im gebundenen Kontext bitgleich zum Model | erfüllt |

Regeln aus PLAN §1:

| Regel | Prüfung | Ergebnis |
|---|---|---|
| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` und `ref/vectors_ext` | erfüllt |
| 4 drei Werkzeugstufen | `tools/lint.sh` auf `hnap_eq_track.v`, `hnap_ctx_ram.v` (ohne `--tb`) und die Testbench (`--tb`) | erfüllt |
| 5 Strobe-Vertrag (VR-Module) | 75 Läufe: dichteste Folge, Zufallspausen mit Bremsblöcken an CORDIC/Dividierer (2 Saaten), ein X-Wert je Strobe im Raster 128 und 390/391, FRAC 14, Soft-Reset über `sr_*`, nebenläufige Befehle (Störer), iverilog: alle Ausgabedateien identisch | erfüllt |
| 6 Budget | Taktzahlen je Auftrag (K5), Strobe-Budget, `err_x_busy` = 0, `err_cmd_ovr` = 0 in allen Läufen | erfüllt |
| 3 selbstprüfend | gekipptes Sollwort → Exit-Code ≠ 0; gekippte Solldatei → cmp-Abweichung; 14 RTL-Mutanten (§5) | erfüllt |
| Zusatz | Verriegelung `ctx_claim`/`hold`/`lock`: Störer-Prozess löst während der Symbolrechnung 3366 Soft-Resets/Anlegen/Löschen auf dem freien Kontext 15 aus (7 Läufe, Betriebsart 1); Aufträge warteten 4522 Takte auf `lock`, Befehle 2961202 Takte auf den Entzerrer; nie `busy` und `lock` zugleich (0 Verletzungen); Ausgabedateien unverändert | erfüllt |
| Zusatz | Satz `rand` (Ebene B, im Paket erzeugt): zufällige Kontextzustände und Eingänge über alle 16 Kontexte, Schiebung der Z-Bildung im ganzen Bereich von `rexp` s7, Sättigung s24/s16, g-Begrenzung, PN-Umlauf, `dcnt`-Sättigung | erfüllt |

## 3. Taktzahlen (gemessen)

Takte von der Auftragsannahme (`job_valid & job_ready`) bis zum Takt mit `done`, Rechenwerke direkt angeschlossen (Betriebsarten 0, 2, 3); datenunabhängig bis auf ±4 Takte.

| Konfiguration | Pilot-Symbol | Datensymbol |
|---|---|---|
| `hnap_divu` FRAC = 17 (gemeinsamer Dividierer, ARCH §6.8 N3) | 2262…2266 | 1955…1955 |
| `hnap_divu` FRAC = 14 | 2142…2146 | 1835…1835 |
| Betriebsart 1 (Bremsen, nachgebildeter Arbiter; nur gemeldet) | 1892…2837 (alle Symbole) | |

Aufteilung (FRAC 17, aus dem Ablauf): Kontext lesen 9, Z-Bildung 160 Produkte + 6 Kette, je Pilot CORDIC-Vektor 24 + Handshake + 7 Produkte (8×), Geradenfit 4 × 7, p1-Filter 6, Regler 4, Korrektur 40 Träger zu je Division 42 + 2 (CORDIC-Drehung 26 läuft daneben), 24 NULL-Zellen, Zurückschreiben 7. Streng seriell wären es ≈ 3 100 (ARCH §7); die parallele Division/Drehung hält die Grenze.

## 4. Pilot-Symbol ohne Signal (Satz `zero`, Kontext 3 nach 20 echten Symbolen aus `dl_mix`)

| Fall | Pilot | Takte | Dividierer-Überlauf (von 40) | gesättigte Zellen (I oder Q = ±Vollausschlag) |
|---|---|---:|---:|---:|
| Z1 X=0 e_s=0 | 1 | 2266 | 40 | 0 |
| Z1 X=0 e_s=7 | 1 | 2266 | 40 | 0 |
| Z1 X=0 e_s=14 | 1 | 2266 | 40 | 0 |
| Z2 Daten nach Nullpilot | 0 | 1955 | 40 | 32 |
| Z3 Rauschen e_s=14 | 1 | 2266 | 40 | 0 |
| Z3 Rauschen e_s=0 | 1 | 2266 | 40 | 0 |
| Z4 Daten nach Rauschpilot | 0 | 1955 | 40 | 31 |
| Z5 Piloten 0, Daten mit Signal | 1 | 2266 | 40 | 30 |
| Z6 normal | 1 | 2266 | 0 | 0 |
| Z6 normal | 0 | 1955 | 0 | 0 |
| Z6 normal | 0 | 1955 | 0 | 0 |
| Z7 Vollausschlag Pilot +1 | 1 | 2266 | 0 | 0 |
| Z7 Vollausschlag Daten +1 | 0 | 1955 | 0 | 0 |
| Z7 Vollausschlag Pilot -1 | 1 | 2266 | 0 | 0 |
| Z7 Vollausschlag Daten -1 | 0 | 1955 | 0 | 0 |
| Z8 normal | 1 | 2266 | 0 | 0 |

„Gesättigt“: `g` wird auf 1 LSB (2^−20) begrenzt, der Kehrwert `ig` auf 2^17 − 1 (Dividierer-Überlauf), jede Zelle `sat16`. Bei X ≡ 0 ist die Zelle 0 (Rotation von 0), genau wie im normativen Model; sobald auf den Datenträgern Signal liegt (Z2, Z5) laufen die Zellen in die Sättigung. Kein Fall hängt (Watchdog 100 000 Takte nie ausgelöst, jede Rechnung hat datenunabhängige Latenz).

## 5. Negativproben und Mutanten

| Mutant | Änderung | scheitert in Satz |
|---|---|---|
| `m_alpha` | p1-Filter 0,3 um 1 LSB falsch | func, rand, zero, loop6_pl, loop6_pl (Stoerer) |
| `m_softfp` | Soft-Reset laesst first_pilots stehen | rand, loop6_pl, loop6_pl (Stoerer) |
| `m_bindnref` | Binden uebernimmt die Fensterlage (NREF) | func, loop6_pl, loop6_pl (Stoerer) |
| `m_srword` | Soft-Reset ueber sr_* loescht P0 statt PILOT | func |
| `m_cellrnd` | Rundung der Zelle 2^19 statt 2^20 | func, rand, zero, loop6_pl, loop6_pl (Stoerer) |
| `m_pnwrap` | PN-Index ohne Umlauf bei 255 | rand |
| `m_dcnt` | Symbolabstand ohne Saettigung | rand |
| `m_shoff` | Schiebung der Z-Bildung um 1 falsch | func, rand, zero, loop6_pl, loop6_pl (Stoerer) |
| `m_shrnd` | Rundungskonstante der Z-Bildung falsch | func, rand, zero, loop6_pl, loop6_pl (Stoerer) |
| `m_g0init` | Startwert g0 um 1 LSB falsch | func |
| `m_gclamp_lo` | ohne untere g-Grenze (g < 1) | rand |
| `m_gclamp_hi` | ohne obere g-Grenze (g >= 2^24) | rand |
| `m_claim` | Anlegen wartet nicht auf den Entzerrer (eq_claim) | loop6_pl (Stoerer) |
| `m_hold` | Entzerrer nimmt Auftraege trotz lock an (hold) | loop6_pl (Stoerer) |

## 6. Synthese (informativ, kein Abnahmekriterium)

`make -C tb/ap26 synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns; Schätzung nach der Synthese):

```
[hnap_eq_track]
WNS_NS=3.438
LUT=2133
LUTRAM=50
FF=1323
DSP=1
RAMB36=2
RAMB18=0
CARRY4=193
[hnap_ctx_ram]
WNS_NS=4.294
LUT=294
LUTRAM=0
FF=272
DSP=0
RAMB36=1
RAMB18=0
CARRY4=0
```

## 7. Abweichungen / Präzisierungen

Vollständig in `docs/abweichungen/ap26.md`. Kurzfassung: Ports von `hnap_eq_track` und `hnap_ctx_ram` festgelegt (Client-Ports für CORDIC/Dividierer nach N3; `x_free`; Verriegelung `ctx_claim`/`hold`/`lock`); im Kontext steht statt `last_pilot` der gesättigte Abstand `dcnt`; NREF des Ziels wird beim Binden 0; Zellen-Ausgabe aller 64 Bins in aufsteigender Folge. Model und Vorgängermodule unverändert.

## 8. OFFEN

- Arbiter für CORDIC/Dividierer/Lader (ARCH §6.8 N3/N4) gehört zu AP-27; hier direkt angeschlossen bzw. mit Bremsen nachgebildet. Unter Last eines anderen Auftraggebers wächst die Taktzahl (Betriebsart 1: bis 2837).
- Zeitliche Trennung, die der Zusammenbau (AP-27) einhalten muss: Fenster des nächsten Symbols eines Kontexts erst nach `done` laden (DTHETA wird erst beim Zurückschreiben aktuell); `r_*`/`nco_wr` nicht auf den Kontext eines laufenden Auftrags; X-Strom nur bei `x_free = 1`.
- Fensterlage eines gebundenen Kontexts: NREF = 0 nach dem Binden; der Lader nimmt für Nutzersymbole den Beginn des BS-Symbols (ARCH §5.4). Das prüft erst AP-28 im Verbund.
- Zeitverhalten/Ressourcen nur nach Synthese geschätzt, nicht platziert (maßgeblich AP-41). LUT-Zahl über der Gruppenschätzung von ARCH §7 (siehe §6 und `docs/abweichungen/ap26.md` A5).
- Nicht stimuliert: `err_cmd_ovr` (zweiter `CTX_CMD`-Puls, solange einer aussteht; die Testbench wartet jeweils `cmd_busy = 0` ab), Schreibzugriffe auf das Fenster CTX (werden wie Lesezugriffe beantwortet), `rst` mitten in einem Auftrag.

## 9. Einzelprüfungen dieses Laufs

```
K0 PASS sha256_vectors rc=0 eintraege=238
K0 PASS sha256_vectors_ext rc=0 eintraege=538
K9 PASS lint_hnap_eq_track HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K9 PASS lint_hnap_ctx_ram HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K9 PASS lint_tb_ap26 HNAP_LINT_RESULT PASS failed=0 iverilog=OK verilator=OK xvlog=OK
K1 PASS stimuli_golden_model rc=0
Z0 PASS stimuli_pl_gleich_model_vorgabe dlmix_pl=gleich loop6_pl=gleich
K9 PASS kompilat_vl17 rc=0
K9 PASS kompilat_vl14 rc=0
K9 PASS kompilat_iv17 rc=0
K1 PASS ebene_b_dl_mix_alle_laeufe laeufe=8/8 symbole=948 zeilen=73066
K2 PASS ebene_b_loop_mcs6_alle_laeufe laeufe=10/10 symbole=468 zeilen=36362
K3 PASS two_ab_two_a_two_b_ebene_b two_ab 10/10, two_a 8/8, two_b 8/8
K3 PASS kontextwechsel_gleich_getrennten_laeufen ctx2 467 Symbole gleich, ctx5 467 Symbole gleich, ctx0 gleich, Wechsel 2<->5: 933
K4 PASS soft_reset_nur_pn_und_first_pilots geaenderte Worte [48], PILOT vorher 140 (pn=64 fp=1) nachher 000
K4 PASS soft_reset_tor_gleich_auftragsbit 8/8 Laeufe mit sr_port=1 gleich der Solldatei (loop6_pl: 38 Soft-Resets)
K5 PASS takte_je_symbol_le_3000 max 2266 Takte ueber 16146 Auftraege (FRAC 17: Pilot 2262..2266, Daten 1955..1955; FRAC 14: Pilot 2142..2146, Daten 1835..1835)
K5 PASS strobe_raster_vor_naechstem_symbol max 17 Strobes (128 Takte) bzw. 5 Strobes (390/391) von 68
K6 PASS nullsignal_ebene_b_kein_haengen laeufe 9/9, 36 Auftraege mit done, max 2266 Takte
K6 PASS nullsignal_kehrwert_gesaettigt_zellen_gesaettigt Z1: Dividierer-Ueberlauf 40,40,40/40, Zellen = 0: True; gesaettigte Zellen Z2/Z5: 32,30
K7 PASS binden_uebernimmt_alles_ausser_fensterlage func: abweichende Worte [42] (NREF Quelle 000019c4 -> 0), v 0080; loop6: [42] (NREF 00001760 -> 0), v 0004
K7 PASS binden_loeschen_verwerfen_ebene_b laeufe 12/12
K8 PASS ausgaben_identisch_dicht_zufall_strobe128_strobe390 75 Laeufe (8 Saetze x Betriebsarten 0/1/2/3, Zufall 2 Saaten, FRAC 14, sr_port, Stoerer, iverilog), abweichend: keiner
K12 PASS zusatz_verriegelung_nebenlaeufige_befehle laeufe 7/7, Stoerbefehle 3366, Takte Auftrag wartet auf lock 4522, Takte Befehl wartet auf Entzerrer 2961202, Verletzungen 0
K11 PASS zusatz_zufall_extremwerte_ebene_b laeufe 10/10, 204 Symbole in 48+4 Kontextbelegungen
K10 PASS negativprobe_sollwort_gekippt rc=-6 fehler=1
K10 PASS negativprobe_solldatei_gekippt cmp meldet Abweichung
K10 PASS mutanten_erkannt 14/14 Mutanten scheitern
```

Läufe (Satz, Betriebsart, Ergebnis, Sekunden):

```
dlmix_pl_f14_m0            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 3.4s
dlmix_pl_f14_m1            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2650 maxc_daten=2384 strobe_max=0 3.7s
dlmix_pl_f17_m0            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 3.5s
dlmix_pl_f17_m1            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2837 maxc_daten=2425 strobe_max=0 3.1s
dlmix_pl_f17_m1_dist       rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2731 maxc_daten=2424 strobe_max=0 4.2s
dlmix_pl_f17_m1_s2         rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2822 maxc_daten=2411 strobe_max=0 3.1s
dlmix_pl_f17_m2            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 10.8s
dlmix_pl_f17_m3            rc=0   pass=1 cmp=1 symbole=948 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 25.0s
func_f14_m0                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 0.1s
func_f14_m1                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2591 maxc_daten=2103 strobe_max=0 0.2s
func_f17_m0                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.2s
func_f17_m0_srp            rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
func_f17_m1                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2722 maxc_daten=2279 strobe_max=0 0.2s
func_f17_m1_dist           rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2691 maxc_daten=2311 strobe_max=0 0.2s
func_f17_m1_s2             rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2728 maxc_daten=2282 strobe_max=0 0.2s
func_f17_m1_srp            rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2701 maxc_daten=2221 strobe_max=0 0.2s
func_f17_m2                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 0.4s
func_f17_m3                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 1.2s
func_iv_m0                 rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 3.0s
func_iv_m1                 rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2722 maxc_daten=2279 strobe_max=0 2.6s
loop6_pl_f14_m0            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 1.7s
loop6_pl_f14_m1            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2607 maxc_daten=2323 strobe_max=0 1.2s
loop6_pl_f17_m0            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.7s
loop6_pl_f17_m0_srp        rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.7s
loop6_pl_f17_m1            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2727 maxc_daten=2437 strobe_max=0 1.3s
loop6_pl_f17_m1_dist       rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 2.1s
loop6_pl_f17_m1_s2         rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2786 maxc_daten=2431 strobe_max=0 1.6s
loop6_pl_f17_m1_srp        rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2761 maxc_daten=2410 strobe_max=0 1.9s
loop6_pl_f17_m2            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 5.2s
loop6_pl_f17_m3            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 13.8s
m_alpha_func               rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.3s
m_alpha_loop6_pl           rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 6.2s
m_alpha_loop6_pl_dist      rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 5.1s
m_alpha_rand               rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.7s
m_alpha_zero               rc=-6  pass=0 cmp=0 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 2.1s
m_bindnref_func            rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 2.9s
m_bindnref_loop6_pl        rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 9.1s
m_bindnref_loop6_pl_dist   rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 10.1s
m_bindnref_rand            rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.8s
m_bindnref_zero            rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.2s
m_cellrnd_func             rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 9.6s
m_cellrnd_loop6_pl         rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.0s
m_cellrnd_loop6_pl_dist    rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 11.2s
m_cellrnd_rand             rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 10.6s
m_cellrnd_zero             rc=-6  pass=0 cmp=0 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_claim_func               rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_claim_loop6_pl           rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_claim_loop6_pl_dist      rc=-6  pass=0 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 11.2s
m_claim_rand               rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_claim_zero               rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_dcnt_func                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_dcnt_loop6_pl            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.0s
m_dcnt_loop6_pl_dist       rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_dcnt_rand                rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_dcnt_zero                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_g0init_func              rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_g0init_loop6_pl          rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_g0init_loop6_pl_dist     rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_g0init_rand              rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_g0init_zero              rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_gclamp_hi_func           rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_gclamp_hi_loop6_pl       rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.0s
m_gclamp_hi_loop6_pl_dist  rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_gclamp_hi_rand           rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_gclamp_hi_zero           rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_gclamp_lo_func           rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_gclamp_lo_loop6_pl       rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_gclamp_lo_loop6_pl_dist  rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_gclamp_lo_rand           rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_gclamp_lo_zero           rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_hold_func                rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_hold_loop6_pl            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_hold_loop6_pl_dist       rc=-6  pass=0 cmp=1 symbole=468 maxc_pilot=2719 maxc_daten=2389 strobe_max=0 1.1s
m_hold_rand                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_hold_zero                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_pnwrap_func              rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_pnwrap_loop6_pl          rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_pnwrap_loop6_pl_dist     rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_pnwrap_rand              rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_pnwrap_zero              rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_shoff_func               rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_shoff_loop6_pl           rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_shoff_loop6_pl_dist      rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 11.2s
m_shoff_rand               rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_shoff_zero               rc=-6  pass=0 cmp=0 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_shrnd_func               rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 10.2s
m_shrnd_loop6_pl           rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.9s
m_shrnd_loop6_pl_dist      rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_shrnd_rand               rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.4s
m_shrnd_zero               rc=-6  pass=0 cmp=0 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_softfp_func              rc=0   pass=1 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_softfp_loop6_pl          rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 7.0s
m_softfp_loop6_pl_dist     rc=-6  pass=0 cmp=0 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 9.0s
m_softfp_rand              rc=-6  pass=0 cmp=0 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 4.0s
m_softfp_zero              rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
m_srword_func              rc=-6  pass=0 cmp=0 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 6.3s
m_srword_loop6_pl          rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.0s
m_srword_loop6_pl_dist     rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 1.2s
m_srword_rand              rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.6s
m_srword_zero              rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.2s
neg_func                   rc=-6  pass=0 cmp=1 symbole=31 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 9.9s
rand_f14_m0                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 0.8s
rand_f14_m1                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2643 maxc_daten=2237 strobe_max=0 0.9s
rand_f17_m0                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.7s
rand_f17_m0_srp            rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.7s
rand_f17_m1                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2739 maxc_daten=2392 strobe_max=0 0.7s
rand_f17_m1_s2             rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2722 maxc_daten=2421 strobe_max=0 0.9s
rand_f17_m1_srp            rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2757 maxc_daten=2351 strobe_max=0 0.9s
rand_f17_m2                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 2.3s
rand_f17_m3                rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 6.9s
rand_iv_m0                 rc=0   pass=1 cmp=1 symbole=204 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 12.5s
two_a_f14_m0               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 1.7s
two_a_f14_m1               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2607 maxc_daten=2323 strobe_max=0 2.0s
two_a_f17_m0               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.7s
two_a_f17_m1               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2727 maxc_daten=2437 strobe_max=0 1.9s
two_a_f17_m1_dist          rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 2.1s
two_a_f17_m1_s2            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2786 maxc_daten=2431 strobe_max=0 1.1s
two_a_f17_m2               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 5.0s
two_a_f17_m3               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 14.8s
two_ab_f14_m0              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 2.3s
two_ab_f14_m1              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2700 maxc_daten=2391 strobe_max=0 3.6s
two_ab_f17_m0              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 2.6s
two_ab_f17_m0_srp          rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 2.8s
two_ab_f17_m1              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2798 maxc_daten=2380 strobe_max=0 3.0s
two_ab_f17_m1_dist         rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2782 maxc_daten=2375 strobe_max=0 3.6s
two_ab_f17_m1_s2           rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2808 maxc_daten=2479 strobe_max=0 3.6s
two_ab_f17_m1_srp          rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2763 maxc_daten=2469 strobe_max=0 3.7s
two_ab_f17_m2              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 10.1s
two_ab_f17_m3              rc=0   pass=1 cmp=1 symbole=936 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 22.6s
two_b_f14_m0               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 1.1s
two_b_f14_m1               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2607 maxc_daten=2323 strobe_max=0 1.8s
two_b_f17_m0               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 1.4s
two_b_f17_m1               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2727 maxc_daten=2437 strobe_max=0 1.3s
two_b_f17_m1_dist          rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2771 maxc_daten=2371 strobe_max=0 2.1s
two_b_f17_m1_s2            rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2786 maxc_daten=2431 strobe_max=0 1.8s
two_b_f17_m2               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 5.5s
two_b_f17_m3               rc=0   pass=1 cmp=1 symbole=468 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 13.3s
zero_f14_m0                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2146 maxc_daten=1835 strobe_max=0 0.1s
zero_f14_m1                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2547 maxc_daten=2148 strobe_max=0 0.2s
zero_f17_m0                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 0.1s
zero_f17_m1                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2723 maxc_daten=2346 strobe_max=0 0.2s
zero_f17_m1_dist           rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2631 maxc_daten=2373 strobe_max=0 0.2s
zero_f17_m1_s2             rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2636 maxc_daten=2304 strobe_max=0 0.2s
zero_f17_m2                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=17 0.5s
zero_f17_m3                rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=5 1.5s
zero_iv_m0                 rc=0   pass=1 cmp=1 symbole=36 maxc_pilot=2266 maxc_daten=1955 strobe_max=0 2.8s
```
