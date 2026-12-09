# AP-25 – `hnap_chest` (Kanalschätzung): Ergebnisprotokoll

Erzeugt von `tb/ap25/ap25_report.py` aus dem Lauf `make -C tb/ap25 all` (Start 2026-11-24 22:11, Ende 2026-11-24 22:16). Alle Zahlen sind Messwerte dieses Laufs (`build/checks.txt`, `build/criteria.txt`, `build/meas_*.txt`, `build/vec/events.meta`, `build/romcheck.meta`); die Synthesezahlen stammen aus `synth_result.txt` (`make -C tb/ap25 synth`).

**Gesamtergebnis: alle harten Kriterien erfüllt** (Exit-Code von `make all` = 0).

## 1. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_chest.v` | Kanalschätzung, bitgleich zu `model/hnap_fxp/chest.py`; ein DSP48-Multiplizierer-Akkumulator, Client-Ports für `hnap_cordic`/`hnap_divu` (ARCH §6.8 N3); **neu geschrieben** (der unfertige Altbestand war funktional richtig, verfehlte aber 10 ns um 4,3 ns, s. `docs/abweichungen/ap25.md` §1) |
| `tb/ap25/tb_ap25_chest.v` | Testbench: DUT + `hnap_cordic` + `hnap_divu #(FRAC = 17)` direkt, Sollwerte per `$readmemh`, Vergleich `tb/common/hnap_tb_cmp`, Raster dicht / Zufall+Gegendruck+Reset / ein Zugriff je Strobe (`hnap_tb_strobe`) |
| `tb/ap25/ap25_prep.py` | zeichnet Ein-/Ausgabe von `chest.estimate` während der Model-Läufe auf (Sollwerte), ROM-Prüfung, Dividierer-Vektoren, Aufteilung in Abschnitte |
| `tb/ap25/ap25_f1cmp.py` | DUT-Ausgang gegen die Erwartungsdateien `f1_R.txt` von `rx_top.py` |
| `tb/ap25/ap25_refcmp.py` | R/G des DUT gegen die C-Referenz (nur Protokoll), NULL-Träger |
| `tb/ap25/ap25_neg.py` | Dateien der Negativproben |
| `tb/ap25/run_ap25.sh`, `Makefile`, `ap25_report.py` | Ablauf, `make all` / `make synth` / `make clean`, dieses Protokoll |
| `tb/ap25/synth_ooc.tcl`, `hnap_chest_grp.v`, `synth_result.txt` | informative Out-of-context-Synthese (Modul allein und Gruppe mit CORDIC und Dividierer) |
| `docs/abweichungen/ap25.md` | Ports, Rechenweg im RTL, Abweichungen/Präzisierungen |

Mitbenutzt (nur gelesen): `rtl/hnap_cordic.v`, `rtl/hnap_divu.v` (AP-15), `rtl/rom/chest_proj.hex`, `rtl/rom/s1_sign.hex` (AP-01), `tb/common/hnap_tb_cmp.v`, `hnap_tb_strobe.v` (AP-00), `tb/ap15/tb_ap15_divu.v` und `tb/ap15/ap15_prep.py` (Dividierer-Testbench für `FRAC = 17`), `model/hnap_fxp/*` (AP-M1/M3).

## 2. Abnahmekriterien (PLAN §3, Zeile AP-25)

| Kriterium laut Plan | Messwert | Ergebnis |
|---|---|---|
| Ebene B exakt (Mantissen und Blockexponent) für alle Sync-Ereignisse der Sätze | 2052 Ereignisse = 82080 Worte `{rexp, n, bin, re, im}` bitgleich zu `chest.estimate` (dichteste Folge, 17 Abschnitte): alle 1207 Akquisitionen der Sätze in der Model-Vorgabe (synctest 1054 Läufe, `dl_*` 8, `dlch_*` 15, `loop_*` UE 4 / BS 6 – dieselben 1 207 wie AP-M3), 153 Akquisitionen in der PL-Schalterstellung (`compat = extra_step = 0`; S1-Fenster gleich der Vorgabe: 153/153), 114 Fenster im Vergleichsmodus `cfo_raster`, 578 synthetische Fenster (`rexp` 0…37, `e` 0…14, 119 Fenster mit `rm = 0`, 56 mit gesättigtem R). Gegenprobe gegen `f1_R.txt` von `rx_top.py`: 29 Sätze, 129/129 Datensätze gleich | erfüllt (K1) |
| NULL-Träger R = 0 | 49248 NULL-Plätze (24 je Ereignis) im 64-Bin-Abbild des Ausgangs, davon ≠ 0: 0; 131328 Bin-Worte gegen die Sollwertdatei (NULL = 0) verglichen; der Ausgang adressiert nur die 40 belegten Bins (`r_bin` im Vergleichswort) | erfüllt (K2) |
| ≤ 6 000 Takte | `start` → `done`: dicht 3154…3187, Strobe 128 3154…3187, Strobe 390/391 3154…3187 Takte über alle 2052 Ereignisse (Assertion je Ereignis in der Testbench); mit dem S1-Fenster (Lader + FFT 937 Takte, AP-19): 4124 von 8 704 | erfüllt (K3) |
| **[Stufe 1]** `FRAC = 17` mitprüfen (`divu.py`) | `hnap_divu #(FRAC = 17)` bitgenau (q, r, ovf, dbz): allgemeine Fälle aus `divu.py gen --frac 17`: soll=100000,verglichen=100000,abweichungen=0; Kehrwertbereich der Kanalschätzung `divu(2^23, d, 17)`, d ∈ [2^23, 2^24): soll=100000,verglichen=100000,abweichungen=0; ARCH §6.8 N3 `divu(2^17, g, 17)` gegen `divu(2^20, g, 14)`: soll=100000,verglichen=100000,abweichungen=0; Latenz min=42,max=42(soll:25+17=42) | erfüllt (K4) |
| **[Stufe 1]** G/R gegen die Referenz (nur Protokoll) | R relativ: synctest 5.8316e-04, übrige Sätze ohne negatives CFO 7.4185e-05, `dlch_*_cfon` im Vorgabemodus 1.6592e-03, dieselben im Model-Modus `cfo_raster` 7.1086e-05; G relativ entsprechend 5.8290e-04 / 7.4164e-05 / 1.6592e-03 / 7.1055e-05 (Tabelle §5) | Protokoll: 1e-3 gehalten außer `*_cfon` im Vorgabemodus (bekannt, AP-M3 C1; Ersatz `cfo_raster` gehalten) |

Regeln aus PLAN §1:

| Regel | Prüfung | Ergebnis |
|---|---|---|
| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` (rc=0,eintraege=238) und `ref/vectors_ext` (rc=0,eintraege=538) | erfüllt (K0) |
| 4 drei Werkzeugstufen | `tools/lint.sh` auf `hnap_chest.v` (ohne `--tb`), Testbench (`--tb`) und Synthese-Wrapper: rc=0(soll:0) / rc=0(soll:0) / rc=0(soll:0) | erfüllt (K5) |
| 5 Strobe-Vertrag (VR-Modul ohne `smp_stb`, [Stufe 1]) | Ausgabedatei aller Ereignisse bytegleich zwischen dicht und (a) Zufallspausen an allen vier Handshakes + Pausen im x-Strom + 285 Resets mitten in der Rechnung + 13490/222511 ignorierte `start`/`x_valid` während `busy`, (b) ein x-Wort und `start` je Strobe bei 128 Takten (gemessen 128…128) und (c) bei 390/391 (gemessen 390…391); Taktzahl `start` → `done` in (b), (c) gleich dicht | erfüllt (K6) |
| 6 Budget-Assertions | Testbench bricht ab, wenn `start` → `done` > 6 000 Takte (dicht und Strobe-Raster); Strobes je Schätzung: höchstens 24 bei 128 Takten, 8 bei 390/391 (68 Abtastwerte bis zum ersten Datensymbol) | erfüllt (K3) |
| 3 selbstprüfend | Negativproben (verfälschtes R-Sollwort, verfälschtes `rexp`, verfälschtes Stimulusbit, falscher Blockexponent, gekürzte Sollwertdatei, NULL-Sollwert ≠ 0) → Exit-Code ≠ 0; Kontrollprobe → 0 | erfüllt (K8) |
| (Rechenweg) ROM-Annahmen | `E_j − F_j` = 21,19,19,18,18 (RTL: 18…21), `S << v` max 65536,79872,126464,73112,82251 (< 2^17), \|A\| max 122760, Schranke \|c'\| 262145,629539,484699,918995,843738 (< 2^20), \|y'\| 1077756 (< 2^21), Akkumulator 40 bit | erfüllt (K7) |

## 3. Taktzahlen (gemessen)

`start` (übernommen) → `done` (Takt des letzten `r_valid`), CORDIC und Dividierer direkt angeschlossen:

| Raster | Ereignisse | min | max | simulierte Takte |
|---|---:|---:|---:|---:|
| dicht | 2052 | 3154 | 3187 | 6830977 |
| ein Zugriff je Strobe, 128 | 2052 | 3154 | 3187 | 23638383 |
| ein Zugriff je Strobe, 390/391 | 2052 | 3154 | 3187 | 58491502 |
| Zufallspausen/Gegendruck (Rechenwerke gebremst) | 2052 | 3186 | 3276 | 7628280 |

Die Taktzahl hängt nur über zwei serielle Schieber von den Daten ab: Normierung des ersten Divisors (1…23 Schritte) und `rshr(q, nb − nk)` des letzten Trägers (0…16 Schritte); alle übrigen Schritte liegen im Schatten des Dividierers (43 Takte je Träger) bzw. der Drehung. Ablauf und Engpass: `docs/abweichungen/ap25.md` §3. ARCH §7 schätzt ≈ 4 600 Takte; die Grenze 6 000 hält mit Abstand. Im Gesamtentwurf kommen Wartetakte am Arbiter von `hnap_rx_top` hinzu (AP-27); nach S1 ist die Kanalschätzung dort der einzige Nutzer von CORDIC und Dividierer.

## 4. Synthese (informativ, kein Abnahmekriterium)

`make -C tb/ap25 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, 10 ns; Zeitwerte sind Schätzungen nach der Synthese ohne Platzierung):

| Einheit | WNS [ns] | Slice-LUT (davon Speicher) | FF | DSP | Block-RAM |
|---|---:|---:|---:|---:|---|
| `hnap_chest` allein | 3.296 | 1307 (200) | 1055 | 1 | 1 RAMB18 |
| `hnap_chest` + `hnap_cordic` + `hnap_divu` (FRAC 17) | 2.839 | 2098 (200) | 1319 | 2 | 1 RAMB18 |

ARCH §7 schätzt für die Gruppe „`hnap_cordic`, `hnap_divu`, `hnap_chest`“ 1 300 LUT / 1 400 FF / 2 DSP / 1 RAMB36. Gemessen hält die Gruppe DSP und Block-RAM ein, liegt aber bei den LUT deutlich darüber (CORDIC und Dividierer allein schon ≈ 1 010 LUT, AP-15). Vier kleine Speicher 64 × {48, 27, 26, 24} bit liegen bewusst im verteilten RAM (ohne Vorgabe legt Vivado sie in 1 RAMB36 + 3 RAMB18 und spart ≈ 200 LUT). Die Schwelle für einen Umbau (ARCH §7: > 60 % LUT im ersten vollständigen Synthesebericht) ist davon nicht berührt; OFFEN-Punkt für AP-41.

## 5. Referenzvergleich (nur Protokoll)

R des DUT in der Skala der Referenz (`R·2^(rexp−25)`) gegen `q3_sync_R.txt`, G = 1/R gegen `q2_sync_G.txt`, Eingang X/2^(e+15) gegen `q1_sync_s1fft.txt` (Herkunft der Stimuli, DUT-unabhängig); je Klasse das Maximum über Ereignisse und die 40 belegten Träger:

| Klasse | Ereignisse | R relativ | G relativ | X relativ (Eingang) | schlechtestes Ereignis |
|---|---:|---:|---:|---:|---|
| synctest (alle Varianten) | 1054 | 5.8316e-04 | 5.8290e-04 | 7.6832e-04 | synctest:run762@305 |
| übrige Sätze ohne negatives CFO | 97 | 7.4185e-05 | 7.4164e-05 | 1.2352e-04 | loop_mcs6_ch:ue@4218 |
| `dlch_*_cfon` (CFO −0,04), Vorgabemodus | 56 | 1.6592e-03 | 1.6592e-03 | 2.0034e-03 | dlch_mcs0_cfon@247944 |
| `dlch_*_cfon`, Model-Modus `cfo_raster` | 56 | 7.1086e-05 | 7.1055e-05 | 1.1338e-04 | dlch_mcs0_cfon:raster@143496 |
| `dlch_*_cfop`/`dlch_mix`, `cfo_raster` | 58 | 5.7170e-05 | 5.7182e-05 | 1.2352e-04 | dlch_mcs0_cfop:raster@247944 |

Die Werte sind identisch mit AP-M3 (K2b: 5,832e-4 / 1,659e-3 / 7,109e-5), weil das RTL bitgleich zum Model ist. Die Schwelle 1e-3 hält bei negativem CFO im Vorgabemodus nicht – Ursache ist das 256-LSB-Raster von `nco_crcf_constrain` der Referenz (AP-M3 C1); der im PLAN genannte Ersatz (Vergleich mit dem Model im Modus `cfo_raster`) hält. Ebene B ist davon unberührt.

## 6. Schnittstelle (für AP-26/AP-27)

```
hnap_chest #(TAGW = 4, TAG = 0, PROJ_FILE = "chest_proj.hex", S1_FILE = "s1_sign.hex")
  clk, rst                                 rst synchron, aktiv 1
  x_valid, x_idx[5:0], x_re/x_im[23:0] s24 S1-Fenster (FFT-Ausgabestrom), nur bei busy = 0 übernommen
  start, start_e[3:0]                      Schätzung starten (nur bei busy = 0), e = res_exp des Fensters
  busy
  cor_in_valid/ready, cor_in_mode, cor_in_x/y[23:0], cor_in_angle[17:0], cor_in_tag      -> hnap_cordic
  cor_out_valid/ready, cor_out_phase[17:0], cor_out_mag[24:0], cor_out_xr/yr[24:0]       <- hnap_cordic
  div_in_valid/ready, div_in_n[23:0] (= 2^23), div_in_d[23:0], div_in_tag               -> hnap_divu (FRAC = 17)
  div_out_valid/ready, div_out_q[23:0]                                                  <- hnap_divu
  r_valid, r_idx[5:0] (n = 0..39), r_bin[5:0] (44..63, 0..19), r_re/r_im[17:0] s18, r_last, done (Typ V)
  rexp[6:0] s7 (gültig ab dem ersten r_valid bis zur nächsten Schätzung)
```

Zelle = X·R·2^(rexp − e_s − 40) für ein Symbolfenster mit Blockexponent `e_s` (chest.py). Einzelheiten und Zeitverhalten: `docs/abweichungen/ap25.md` §2.

## 7. Abweichungen / Präzisierungen

Vollständig in `docs/abweichungen/ap25.md`. Kurzfassung: Altbestand `hnap_chest.v` neu geschrieben (Timing); Portliste für ARCH §6.5 festgelegt (ARCH nennt keine Ports); Ergebnis als V-Strom von 40 Werten statt direkt nach `hnap_ctx_ram`; Rechenweg im RTL mit zwei ROM-Annahmen (geprüft, K7); Taktzahl ≈ 3 150 statt ≈ 4 600 geschätzt; LUT über der Schätzung von ARCH §7; Model und ROM unverändert.

## 8. OFFEN

- **Arbiter** für `hnap_cordic`/`hnap_divu` (ARCH §6.8 N3) und die Torung des FFT-Ausgabestroms auf das angenommene S1-Fenster gehören zu `hnap_rx_top` (AP-27); die Taktzahl oben gilt ohne Wartetakte am Arbiter.
- **Übergabe an `hnap_ctx_ram`** (AP-26): `hnap_chest` liefert R als V-Strom (40 Takte mit `r_valid`) und `rexp`; das Schreiben in den Kontext (Kontext 0 bzw. Suchkontext) verdrahtet AP-27.
- **Ressourcen/Timing** nur nach Synthese geschätzt (§4), nicht platziert; LUT der Gruppe über der Schätzung von ARCH §7 – maßgeblich wird AP-41.
- **Mehrwegekanal**: wie in AP-M3 (C4) gibt es keinen Referenzsatz mit Mehrwegekanal; die Pfade `sp > 0`, große Betragsdynamik und `rm = 0` sind nur durch die synthetischen Fenster (Ebene B) abgedeckt, nicht gegen die C-Referenz.
- **ROM-Annahmen**: Der Rechenweg des RTL setzt `E_j − F_j ∈ 18…21` und `S·2^v` in s18 voraus (K7). Wird `chest_proj.hex` neu erzeugt, muss `ap25_prep.py romcheck` weiter bestehen.

## 9. Einzelprüfungen dieses Laufs

```
K0 PASS pruefungen=2 fehlgeschlagen=0
K1 PASS pruefungen=36 fehlgeschlagen=0
K2 PASS pruefungen=1 fehlgeschlagen=0
K3 PASS pruefungen=4 fehlgeschlagen=0
K4 PASS pruefungen=17 fehlgeschlagen=0
K5 PASS pruefungen=3 fehlgeschlagen=0
K6 PASS pruefungen=10 fehlgeschlagen=0
K7 PASS pruefungen=7 fehlgeschlagen=0
K8 PASS pruefungen=8 fehlgeschlagen=0
P1 FAIL pruefungen=2 fehlgeschlagen=1
```

P1 ist Protokoll (PLAN: „nur Protokoll“) und geht nicht in den Exit-Code ein; `ref_r_1e3_cfon_vorgabe` ist der bekannte Fall negatives CFO im Vorgabemodus (AP-M3 C1), sein Ersatz `cfo_raster` hält (`ref_r_1e3_ohne_cfon_vorgabe`).

```
K0 PASS sha256_vectors rc=0,eintraege=238
K0 PASS sha256_vectors_ext rc=0,eintraege=538
K5 PASS lint_hnap_chest rc=0(soll:0)
K5 PASS lint_tb_chest rc=0(soll:0)
K5 PASS lint_chest_grp rc=0(soll:0)
K7 PASS romcheck rc=0(soll:0)
K7 PASS rom_ESH 21,19,19,18,18
K7 PASS rom_S_SHL_MAX 65536,79872,126464,73112,82251
K7 PASS rom_A_S18 max=122760
K7 PASS rom_C_MAX 262145,629539,484699,918995,843738
K7 PASS rom_YP_MAX 1077756
K7 PASS rom_ACC_MAX_BITS 40
K1 PASS iverilog_chest rc=0(soll:0)
K4 PASS model_divu_gen_frac17 rc=0(soll:0)
K4 PASS prep_divu_gen17 rc=0(soll:0)
K4 PASS prep_divu_kehrwert rc=0(soll:0)
K4 PASS prep_divu_n3 rc=0(soll:0)
K4 PASS abdeckung_divu_gen17 faelle=100000,dbz=3482,ovf=52846
K4 PASS abdeckung_divu_recip faelle=100000,d=8388608..16777215
K4 PASS abdeckung_divu_n3 faelle=100000,dbz=1476,ovf=13862
K4 PASS iverilog_divu17 rc=0(soll:0)
K1 PASS prep_events rc=0
K1 PASS split rc=0(soll:0)
K8 PASS neg_dateien rc=0(soll:0)
K1 PASS ebene_b_dicht laeufe=17/17,ereignisse=2052/2052,worte=82080,ref=1207,pl=153,raster=114,stress=578
K1 PASS alle_sync_ereignisse akquisitionen_ref=1207(soll:1207=AP-M3),synctest=1054,pl_gleich_ref=153/153
K1 PASS f1_dlch_mcs0_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs0_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs1_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs1_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs2_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs2_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs3_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs3_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs4_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs4_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs5_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs5_cfop rc=0(soll:0)
K1 PASS f1_dlch_mcs6_cfon rc=0(soll:0)
K1 PASS f1_dlch_mcs6_cfop rc=0(soll:0)
K1 PASS f1_dlch_mix rc=0(soll:0)
K1 PASS f1_dl_mcs0 rc=0(soll:0)
K1 PASS f1_dl_mcs1 rc=0(soll:0)
K1 PASS f1_dl_mcs2 rc=0(soll:0)
K1 PASS f1_dl_mcs3 rc=0(soll:0)
K1 PASS f1_dl_mcs4 rc=0(soll:0)
K1 PASS f1_dl_mcs5 rc=0(soll:0)
K1 PASS f1_dl_mcs6 rc=0(soll:0)
K1 PASS f1_dl_mix rc=0(soll:0)
K1 PASS f1_loop_mcs0_bs rc=0(soll:0)
K1 PASS f1_loop_mcs0_ext_bs rc=0(soll:0)
K1 PASS f1_loop_mcs0_ta_bs rc=0(soll:0)
K1 PASS f1_loop_mcs6_bs rc=0(soll:0)
K1 PASS f1_loop_mcs6_ch_bs rc=0(soll:0)
K1 PASS f1_loop_mcs6_ext_bs rc=0(soll:0)
K1 PASS f1_vergleich rc=0(soll:0)
K1 PASS f1_saetze saetze=29,datensaetze=129,gleich=129
K2 PASS null_traeger null_bins=49248,ungleich_0=0,bin_worte_verglichen=131328
K3 PASS takte_d0 min=3154,max=3187(grenze:6000)
K3 PASS takte_s128 min=3154,max=3187(grenze:6000)
K3 PASS takte_s390 min=3154,max=3187(grenze:6000)
K3 PASS mit_s1_fenster 937+3187=4124(grenze:8704)
K4 PASS divu_gen17 rc=0(soll:0)
K4 PASS divu_gen17_vergleich soll=100000,verglichen=100000,abweichungen=0
K4 PASS divu_gen17_latenz min=42,max=42(soll:25+17=42)
K4 PASS divu_recip rc=0(soll:0)
K4 PASS divu_recip_vergleich soll=100000,verglichen=100000,abweichungen=0
K4 PASS divu_recip_latenz min=42,max=42(soll:25+17=42)
K4 PASS divu_n3 rc=0(soll:0)
K4 PASS divu_n3_vergleich soll=100000,verglichen=100000,abweichungen=0
K4 PASS divu_n3_latenz min=42,max=42(soll:25+17=42)
K6 PASS ebene_b_hs1 laeufe=17/17,ereignisse=2052
K6 PASS ausgabe_identisch_d0_hs1 cmp:d0.all.out.hex=hs1.all.out.hex
K6 PASS ebene_b_s128 laeufe=17/17,ereignisse=2052
K6 PASS ausgabe_identisch_d0_s128 cmp:d0.all.out.hex=s128.all.out.hex
K6 PASS ebene_b_s390 laeufe=17/17,ereignisse=2052
K6 PASS ausgabe_identisch_d0_s390 cmp:d0.all.out.hex=s390.all.out.hex
K6 PASS resets_mitten_in_rechnung resets=285
K6 PASS stoerversuche_waehrend_busy start=13490,x_valid=222511
K6 PASS strobe_raster 128er:128..128,390er:390..391
K6 PASS takte_raster_unabhaengig d0=3154..3187,s128=3154..3187,s390=3154..3187
K8 PASS neg_ok rc=0(soll:0)
K8 PASS neg_exp_re rc=1(soll:nz)
K8 PASS neg_exp_rexp rc=1(soll:nz)
K8 PASS neg_stim_bit rc=1(soll:nz)
K8 PASS neg_stim_e rc=1(soll:nz)
K8 PASS neg_exp_kurz rc=1(soll:nz)
K8 PASS neg_null rc=1(soll:nz)
P1 PASS ref_r_1e3_ohne_cfon_vorgabe synctest=5.8316e-04,uebrige=7.4185e-05,cfon_raster=7.1086e-05
P1 FAIL ref_r_1e3_cfon_vorgabe cfon=1.6592e-03(bekannt:1.66e-3,AP-M3_C1)
```
