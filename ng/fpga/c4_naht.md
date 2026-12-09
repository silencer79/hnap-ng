# C4-Naht: Kontext je Verbindung mit Kanalmittelung (`ng_ctx_ram`), Zeitvorhalt in Achteln, Sendeverstärkung, Sondierung, Gruppenbefehl (Format G), Regelschleifen der MAC – Software ↔ PL, zwischen den PL-Modulen und zwischen BS- und UE-MAC

Stand 2026-11-29 vormittags, geschrieben neben dem laufenden Meilenstein C3 (C3.1–C3.11, C3.14, C3.25 Schreibteil geschrieben; gebaut und bestanden nur `mac_sim` und `tbv`). Gelesen und gerechnet – kein RTL, kein C-Code, kein Bau, keine Simulation; Zahlen stammen aus gelesenen Dateien (`Datei:Zeile` bzw. Abschnitt), aus kleinen eigenen Rechnungen **(L)** (python3, ein Prozess, unter 1 s, mit den Funktionen aus `ng/sim/steuer.py` und `tbv_fest.py`; Skript flüchtig im Scratchpad, Ergebnisse hier) oder sind Schätzungen mit Rechenweg **(S)**. Verbindlich für die Arbeitspakete C4.1–C4.19 (`einbau_plan_c.md` §5.4). Grundlage: `einbau_plan_c.md` („Plan“) §1.1, §1.2, §2.1 Nr. 6, 16, 17, §2.2, §3, §4, §5 Zeile C4, §6, §7; die C3-Naht `c3_naht.md` (Endstand C3 = Stufe 3 des Abbaus, §8.3, §9, und der Schlussabsatz „Entschieden am 2026-11-29 08:20“); `c1_naht.md`, `c2_naht.md` gelten weiter, soweit hier nichts anderes steht. Kürzel wie im Plan (`N/` = `ng/`, `FN/` = `fpga_ng/`, PE = `N/mac/protokoll_entwurf.md`, SA = `N/fpga/schlitz_architektur.md`); **NF** = `N/sim/ergebnis/nachfuehrung.txt`, **SFT** = `N/sim/ergebnis/schlitz_fest.txt`, **SC3** = `N/sim/ergebnis/steuer_c3.txt`, **TC3** = `N/sim/ergebnis/tbv_c3.txt`, **SF** = `N/sim/schlitz_fest.py`, **LP1/LP2/LP3** = `N/funk/c1a_2026-11-28/ergebnis.txt` / `c1_2026-11-28/ergebnis.txt` / `c2_2026-11-29/ergebnis.txt`. **(F)** = Festlegung, die Plan und Quellen offen lassen; **(A)** = Abweichung vom Plan mit Grund. Dateien, die C3 gerade schreibt oder prüft (`ng_rx_slot.v`, `ng_rx_ctl.v`, `ng_sw_rx.v`, `ng_tx_ctl.v`, `ng_rx_chain.v`, `ng_core.v`, `ng_top.v`, `ng_axil_regs.v`, `N/mac/src`), sind nur mit Modul-, Port- und Feldnamen zitiert; Zeilennummern stehen nur bei Dateien, die C3 nicht anfasst (`ng_ref_est.v`, `ng_txlp.v`, `FN/rtl/hnap_timebase.v`, Modelle, Ergebnisse). „Puls“ = ein Takt lang 1, „Pegel“ = steht. Alles in der `clk`-Domäne, außer wo `l_clk` genannt ist.

**Gegengelesen am 2026-11-29 (§17)** gegen die Quellen, die der erste Durchgang ausgelassen hatte: C2-Naht und C1-Naht ganz, ARCH §5.2 und §8, die Köpfe und Portlisten von `ng_ref_est`, `ng_rx_slot`, `ng_rx_ctl`, `ng_sw_rx`, `ng_rx_chain`, `ng_core`, `ng_top`, `ng_tx_ctl`, `ng_txlp`, `ng_axil_regs` und `FN/rtl/hnap_timebase.v`, `hnap_ptt.v`. Berichtigte Stellen tragen im Text „Gegenlesen §17 …“ mit der Quelle; die Liste steht in §17. Seither nennt diese Naht auch Zeilennummern in Dateien, die C3 noch anfasst (`ng_rx_ctl.v`, `ng_rx_slot.v`, `ng_rx_chain.v`, `ng_core.v`, `ng_axil_regs.v`, `ng_tx_ctl.v`, `ng_top.v`) – sie gelten für den Stand von `N/rtl` am 2026-11-29 08:50 und können sich verschieben. **Die Portlisten von `ng_ctx_ram` (§3.5) und `ng_stell` (§5.3) sind seitdem endgültig.**

## 0. Entscheidungen und Abweichungen in Kurzform

1. **(F) Ein Zusammenbau, geprüft in Stufen über Schalter.** Jede neue Funktion hat einen eigenen Schalter, dessen Rücksetzwert den Stand C3 ergibt (§1 Nr. 2). Die Systemprobe fährt zuerst die Läufe von `N/tb/c3` mit allen Schaltern aus (jedes Paket wie C3), dann Stufe „Kontext“, „Stellwerte“, „Sondierung und Gruppe“. Anders als in C3 wird nichts abgebaut; getrennte Zusammenbau-Stände brächten nur zwei Durchgänge mehr auf der Bauspur.
2. **(A) Der Kontext bekommt zwei Größen mehr: einen eigenen Zähler m für die Kanalmittelung und die letzte Zeitlage tau** (Plan §2.1 Nr. 16: „`ktx_*`, `kin_*`, `kout_*`“). Grund: Frequenzkenntnis (n) und gemittelter Kanal (hg) veralten aus verschiedenen Gründen. `NG_KTX` schreiben setzt n = 1 ohne gültiges hg; ein Sprung der Zeitlage um einen Abtastwert lässt Δθ gültig, macht aber das Kanalmittel falsch (mittlerer Fehler +1,1 dB gegen das Signal, L §3.4); wird die Mittelung im Betrieb eingeschaltet, stimmt mit n allein der Rauschanteil VT nicht. Mit m = n und abgeschaltetem Wächter rechnet jedes Modul wie im Stand C3 (§3.1).
3. **(A) A4 wird als zweite Rauschsumme gebaut, nicht als Änderung von PU.** `ng_ref_est` gibt neben PU die Summe **PUS** aus (16 ungerade Träger mit |k| ≥ 7, auf 22 Zellen hochgerechnet); nur der Rauschring von `ng_ton_det` nimmt sie (Schalter `pu_mitte`). Der Datenweg (nn, Matrixwahl, Softwert-Skala, W4 der Pakete) bleibt bitgleich. Grund (L aus `ton_fest.py:962`, BUCKEL_LP3): der Buckel hebt PU um den Faktor 1,24 (+0,93 dB), das mittlere Rauschen aller 44 Träger um 1,19 (+0,77 dB) – für die Datenzellen ist PU also der passende Schätzwert, für die Töne (Tafel 4: kein Ton auf |k| ≤ 3) nicht. Der Schlussabsatz der C3-Naht nennt „PU ohne die Träger k = ±1, ±3, ±5 in `ng_ref_est`“; gebaut wird genau diese Summe, aber neben PU.
4. **(A) Der Sender-NCO wird nicht gebaut** (Plan §2.1 Nr. 17: nur, wenn die UL-Ablage mit der LO-Nachstimmung nicht in ± 30 Hz bleibt). Gemessen: Mittel +3,1 Hz, Sekundenmittel +1 … +6 Hz (LP1 Messpunkt d). `NG_FREQ` 0x178 bleibt reserviert und liest 0; die Frequenzschleife der MAC wirkt über die LO-Nachstimmung des UE (§10 RF). Bedingtes Paket C4.19, falls die Luftprobe 5 anderes zeigt. Dazu kommt die Fläche (Nr. 10).
5. **(A) Form „nur Referenz“ ist ein eigener Eingang `job_nref`**, kein fünfter Wert von `job_form` (2 bit, mit den Formen 0 … 3 voll). **Das Paket Typ 9 baut `ng_sw_rx`** über den k-Eingang von `ng_rxq_pack` wie die Typen 10 … 12 (Plan §3 nennt `ng_rx_slot` als Erzeuger; das Modul hat keinen Paketanschluss).
6. **(F) Neues Modul `ng_stell`** (in `ng_core`): hält Soll- und Istwert von Zeitvorhalt und Sendeverstärkung und übernimmt sie zum vereinbarten UL-Unterrahmen (§5.3). `TIMING_ADVANCE` 0x070 bleibt als sofort wirkender Weg in ganzen Abtastwerten (Musterbetrieb, Anmeldung vor der ersten Antwort). `hnap_timebase` bleibt unverändert (`FN/rtl` ist eingefroren); der Bruchteil wirkt in `ng_top` am Index der TX-FIFO (SA:132).
7. **(A) Die Leistungsregelung führt das UL-SNR an der BS, nicht einen Pegel in dBFS** (PE:159: „gleicher Empfangspegel aller UE“). Grund: im Paket steht kein Pegel der Referenz – W4 trägt nur die Mantissen von PG und PU ohne Exponent, E in W3 ist die Energie des zuletzt geladenen Fensters (C3-Naht §10 Nr. 2). Bei fester Empfangskette der BS (PE:159) ist das SNR bis rund 26 dB ein Maß des Pegels: die Dämpfungsreihe LP3 (a) gibt 20,6 / 12,6 / 8,4 / 6,7 / 4,6 dB bei −30 / −38 / −42 / −44 / −46 dB, also 1 dB je dB; darüber sättigt die Messung am Eigenrauschen des Senders (33,0 dB bei −10 dB; mit −33,8 dB Eigenrauschen, Bericht c3.25-toene-schreiben.md „Offen“, zeigt sie bei wahren 26 dB noch 25,3 dB, L).
8. **(F) Die Kanalmittelung hat einen Schalter je Verbindung für alle Auftragsformen** (UE: `NG_KTX_CFG.mitteln`, BS: `NG_MITTEL` je Nutzer); die SREF wird damit gemittelt, sobald der Schalter des UE steht (Plan §2.1 Nr. 16: „auch die SREF …, je Verbindung abschaltbar“). Einen eigenen Schalter nur für die SREF gibt es nicht: Steuerbereich und Datenschlitze teilen sich den Kontext (C1-Naht §6.1), ein Auftrag ohne Mittelung überschriebe das Mittel des anderen. Die MAC schaltet nach SNR und Streuung (§10 RM1) – auf der Strecke des Prüfplatzes schwankt der Pegel mit 30 … 90 Hz um 4 … 11 dB (Plan §6), dort schadet die Mittelung.
9. **(F) Sondierung:** Typ 14 in UL 32 beider UL-Tafeln (`symtab_ng5`, zwei Worte gegen `symtab_ng4`); Periode nur als Zweierpotenz 1 … 64 Unterrahmen; das UE sondiert unbedingt nach Plan; der Auftrag der BS läuft ohne Kontext (§2.2, §4.3). **Gruppen:** 14 Gruppen zu 4 Plätzen (Kennungen `0xFFF0` … `0xFFFD`), also 56 Plätze für 64 Nutzer (§2.3).
10. **(S) Fläche nach C4: 31 006 … 31 956 LUT = 58,3 … 60,1 %** ohne NCO (Plan §2.2: 30 861 … 31 528 = 58,0 … 59,3 % mit NCO). An der oberen Schätzung liegt C4 36 LUT über der 60-%-Schwelle, mit NCO 350 darüber (§11). 75 Kacheln, 48 DSP.
11. **(F) `VERSION` `0x0006_0000`, `FEATURES` + Bit 9 `stell`** (Plan §3): `0x79B` mit, `0x783` ohne `HNAP_DBG`. Ein Programm des Stands C3 läuft am C4-Bitstrom unverändert (alle Schalter 0, `symtab_ng4`); das Programm C4 läuft an einem C3-Bitstrom mit `pl_cfg.c4` = 0 wie C3.
12. **(F) Aus den Berichten von C3 geerbt** (§10 RD, §13): die Grenze `NGM_DELTA_MAX` = +3 dB der äußeren Schleife wird ein Feld der Konfiguration (Befund c3.13: auf der Schwundstrecke S4 erreicht die Schleife ihr Ziel nicht); ein Szenario mit Laufzeiten über den ganzen Bereich 0 … 276 Achtel (c3.13 „Offen“); mit dem Bruchteil liegt die Zeitlage nach der Anmeldung am Soll −4/8 statt in −8 … −1.

## 1. Ziel, Abgrenzung, Grundregeln

**Ziel (Plan §5 Zeile C4):** feine Nachführung der Zeitlage (1/8 Abtastwert), Leistung, Frequenz, Kanalmittelung, Sondierung, Gruppenbefehl. Am Gerät gemessen werden: Zeitlage an der BS in Soll ± 2/8, UL-Pegel am Soll, Gewinn der Mittelung bei Stufe 0 und bei AL3 (§14).
**Nicht in C4:** Systeminfo als Rundsendung, feste Zuteilung (PE:118, 168), Vorrang im PL (PE:228), gemeinsames Rauschmittel aller UE an der BS (SA:161), alles, was zwei Endgeräte braucht (Plan §7 letzter Absatz) – dort ist nur die Protokollseite in `mac_sim` prüfbar.

1. **Ausgangsstand** ist der Endstand C3 (Stufe 3, C3-Naht §8.3), eingefroren als `N/stand/c3_rtl`, `c3_sw`, `c3_bau` (anzulegen nach C3.22/C3.23 wie `c2_rtl`). Befunde aus C3.12–C3.24, die RTL oder MAC ändern, gehen vor.
2. **Schalter (Rücksetzwert = Stand C3):**

| Schalter | Ort | wirkt auf | Stufe |
|---|---|---|---|
| `mitteln` | `NG_KTX_CFG[0]` (UE) | `job_mitteln` aller Aufträge des UE | Kontext |
| `ktx_bs` | `NG_KTX_CFG[1]` (BS) | BS führt den Kontext je Nutzer (sonst jeder UL-Schlitz mit n = 0 wie C3) | Kontext |
| `NG_MITTEL` Bit u | 0x1B8/0x1BC (BS) | `job_mitteln` der Aufträge für Nutzer u (nur mit `ktx_bs`) | Kontext |
| `pu_mitte` | `NG_KTX_CFG[2]` (BS) | Rauschring der Töne aus PUS statt PU | Kontext |
| `sh_max` | `NG_KTX_CFG[5:4]`, Reset 2 | kleinstes Gewicht 2^−sh_max (`job_sh_max`, heute fest 2) | Kontext |
| `tau_sprung` | `NG_KTX_CFG[11:8]`, 0 = aus | Zeitlagewächter des Kontextfilters | Kontext |
| `NG_STELL_AB.scharf` | 0x17C (UE) | Übernahme von `NG_TA`, `NG_PEGEL`; ohne sie gilt `TIMING_ADVANCE` und Verstärkung 0 dB | Stellwerte |
| `symtab_ng5` | Software lädt die Tafel | Typ 14 in UL 32; mit `symtab_ng4` gibt es keine Sondierung | Sondierung |
| `NG_UE_ID.g_gilt` | 0x1E4[24] (UE) | Suche mit der Gruppenkennung | Gruppe |

3. **Symboltafel** `symtab_ng5` (§2.1; Generator `FN/tools/gen_symtab_ng5.py` nach dem Muster `gen_symtab_ng4.py`). `SYMTAB_FILE` der Module bleibt `symtab_ng4.hex`.
4. **Namen.** Instanzen: `u_ctx` (`ng_ctx_ram`, in `ng_rx_chain`; der Name ist nach dem Abbau von `hnap_ctx_ram` frei), `u_stell` (`ng_stell`, in `ng_core`). Jedes Signal heißt in `ng_core`/`ng_rx_chain`/`ng_tx_top` wie in den Tabellen unten.
5. **Nicht ändern:** `hnap_timebase`, `hnap_sync`, `hnap_symtab`, `hnap_ofdm_tx`, `hnap_rx_load`, `hnap_fft64`, `hnap_cordic`, `hnap_divu`, `hnap_rx_ringbuf`, `hnap_rate_tx` (alle `FN/rtl`), `ng_wiener`, `ng_eq`, `ng_demap_ml`, `ng_softbuf`, `ng_mapper`, `ng_cellmap`, `ng_ldpc_*`, `ng_rxq_pack` (Typ 9 läuft über seinen k-Eingang), `ng_tbv`, `ng_slotctl`, `ng_ton_det` (bekommt nur eine andere Quelle an `nr_pu`), `ng_tx_coder`.
6. **Neue und geänderte Ports je Modul** (Namen bindend; jeder neue Eingang ist so gepolt, dass 0 den Stand C3 ergibt – Ausnahmen `ktx_m` und `sh_max`, dort steht der Ruhewert dabei):
   - `ng_ctx_ram` (neu): §3.5. `ng_stell` (neu): §5.3. Beide Portlisten stehen dort seit dem Gegenlesen (§17) vollständig und endgültig; gegenüber der ersten Fassung neu: an `ng_ctx_ram` die Eingänge `ng_rst`, `b_err`, `kout_sprung`, an `ng_stell` der Eingang `tx_pend`.
   - `ng_ref_est`: ein `ktx_m` [3:0] (Ruhewert = `ktx_n`), `ktx_tau` s[8:0], `tau_sprung` [3:0]; aus `pus` [39:0], `sprung`, `kout_m` [3:0], `kout_tau` s[8:0]. Die Eingänge `mitteln`, `sh_max`, `kin_*` und die Ausgänge `kout_*` gibt es schon (`ng_ref_est.v:92-102, 151-160`).
   - `ng_rx_slot`: ein `job_nref`, `ktx_m` [3:0], `ktx_tau` s[8:0], `job_tau_sprung` [3:0]; aus `mess_pus` [39:0], `mess_sprung`, `kout_m` [3:0], `kout_tau` s[8:0]. `job_mitteln`, `job_sh_max`, `kin_*`, `kout_*`, `slot_akt`, `slot_kenn` gibt es schon. Nach dem Gegenlesen (§17 B16): bei gestörtem Schlitz (`mess_fehl` ≠ 0) gibt `ng_rx_slot` `kout_m` = 0 aus, wie heute `kout_n` = 0 (`ng_rx_slot.v:998-1001`; hg′ ist dann ohne Bedeutung, `:108-109`); `mess_sprung` gilt mit `kout_valid` und geht als `kout_sprung` auch an `u_ctx`.
   - `ng_rx_ctl`: ein `lat_sond0`, `lat_sond1` [6:0], `ue_sond_akt`; aus `sj_nref`, `sj_idx` [5:0], `sr_nref`, `sr_nutzer` [5:0].
   - `ng_sw_rx`: ein `sr_nref`, `sr_nutzer` [5:0], `ng_ue_grp` [4:0] = `{g_gilt, gruppe[3:0]}`; aus `ev_sond`. Kennungsart 3.
   - `ng_tx_ctl`: `ue_ton` [10:0] (heute [9:0]; Bit 10 = `sond`); aus `ue_sond_done`, `ue_sond_akt`, `ue_sond_st`. `ng_ofdm_tx`: kein Port neu (Typ 14 aus `job_ent`). `ng_tx_top`: `ue_ton` [10:0], ein `pegel` [6:0]; aus `ue_sond_done`, `ue_sond_akt`, `ue_sond_st`. `ng_txlp`: ein `pegel` [6:0], Parameter `PEGEL_FILE`. `ng_tx_slot`: ein `pegel` [6:0] (reicht durch). Nach dem Gegenlesen (§17 B23): `PEGEL_FILE` (Vorgabe `"schlitz_pegel.hex"`) wird wie `G33_FILE` durch `ng_top`, `ng_core`, `ng_tx_top` und `ng_tx_slot` an `ng_txlp` gereicht (Parameterlisten `ng_core.v`, `ng_tx_top.v`).
   - `ng_axil_regs`: aus `ng_ktx_cfg` [11:0], `ng_mittel` [63:0], `lat_sond0`, `lat_sond1` [6:0], `ng_ta_soll` [15:0], `ng_pegel_soll` [6:0], `ng_stell_ab` [19:0] = `{scharf, frame[15:0], sf[2:0]}`, `ng_stell_wr` (Puls beim Schreiben von `NG_STELL_AB`), `ta_alt_wr` (Puls beim Schreiben von `TIMING_ADVANCE`), `ue_ton` [10:0], `ng_ue_id` [24:0], `ng_ktx_idx` [5:0], `ng_ktx_hg_neu`, `ng_ktx_alle` (Pulse); ein `ng_ta_ist` [15:0], `ng_pegel_ist` [6:0], `stell_wirksam`, `stell_done` (Puls: löscht `scharf`), `ue_sond_done`, `ue_sond_st`, `ktx_m` [3:0], `ktx_idx_akt` [5:0], `cnt_c4` [1:0].
   - `ng_rx_chain`: ein `ng_ktx_cfg`, `ng_mittel`, `lat_sond0/1`, `ue_sond_akt`, `ng_ue_id` [24:0], `ng_ktx_idx`, `ng_ktx_hg_neu`, `ng_ktx_alle`; aus `ktx_m`, `ktx_idx_akt`, `cnt_c4` [1:0]. `ng_core`: neuer Ausgang `ta_frac` [2:0] an `ng_top`; `VERSION`, `FEATURES`; an `u_stell` gehen `tx_jump` (heute offen) und `tx_pend` von `u_tb` und `tx_idle` von `u_tx` (§5.3). `ng_top`: `txf_tag` mit `ta_frac` (§5.4; dort seit dem Gegenlesen auch, was beim Wechsel von `ta_frac` mit den Worten geschieht).

## 2. Luftformat

### 2.1 Symboltafel `symtab_ng5` (C4.3)

Gegenüber `symtab_ng4` ändern sich genau 2 Worte **(F; L: `symtab_ng4.hex` dekodiert – UL 32 und UL-SF0 32 sind `0x000`, T1/T2 sind `0xD0C`/`0xD4C`)**. Wortformat wie bisher (`[11:8]` Typ, `[7:6]` slot, `[5]` pilot, `[4]` pn_reset, `[3]` first, `[2]` last, `[1:0]` Art).

| Tafel | Symbol | alt | neu | Bedeutung |
|---|---|---|---|---|
| UL und UL-SF0 | 32 | `0x000` | **`0xE0C`** | Sondierung: Typ 14 (NG_SOND, Plan §1.1), slot 0, first, last, Art 0 |

UL 31 und 33 bleiben LEER (Umschaltzeit). In UL-SF0 liegt UL 32 vor dem RA-Fenster (ab 48) und stört es nicht. Der Generator bricht ab, wenn `symtab_ng4` an diesen Stellen nicht `0x000` hat.

### 2.2 Sondierung (UE → BS, UL 32, ein UE je Unterrahmen)

- **Sendesymbol:** ein Referenzsymbol wie Typ 11 (22 gerade Träger, Folge `schlitz_ref.hex`, Pegel wie jede Referenz; PE:108, Plan §1.1), ohne Datensymbole. Gesendet mit dem geltenden Zeitvorhalt und der geltenden Verstärkung.
- **Zeit:** UL 32 von UL m liegt gleichzeitig mit DL (m+1)/2, der SREF (L: 32 + 34 − 64). Das sondierende UE hört die SREF nicht: Klasse KS, kein Steuerwort in DL m+1 (Plan §1.2, Regel b). Preis: 1 von P Unterrahmen ohne DL, bei P = 64 1,56 % (L).
- **Auslöser am UE:** `UE_TON.sond` = 1 (Software, je Sondierung einmal; das PL löscht es mit `ue_sond_done`). Abgetastet am Punkt P des Typ-14-Symbols wie `sr` (C2-Naht §3). Das PL sendet nur bei `ton_en` **(F)**; dass nur ein angemeldetes UE sondiert, sichert die Software (sie setzt `sond` sonst nicht).
- **Empfang an der BS:** Ereignis Typ 14 mit gültigem Eintrag `lat_sond<p>` (p = `cur_sf[0]`) → Auftrag „nur Referenz“ (§4.2) ohne Kontext → Paket Typ 9 (§7). Ohne gültigen Eintrag kein Auftrag und kein Paket. Die Sondierung geht nicht in den Rauschring der Töne **(F)** (ihr Auftrag gibt kein `nr_stb`): ein fehlendes Sondiersymbol sähe sonst wie eine Referenz ohne Signal aus.
- **Messwerte:** Zeitlage τ8 (R6), Frequenzwort aus den Hälften (R3, Anfangsschlitz: eindeutig bis ± 4000 Hz, Streuung bei 0 dB 369 Hz effektiv, Plan §0 Nr. 4), PG, PU → SNR. Kein Kanalmittel, keine Nachführung aus der Steigung (ein einzelnes Symbol hat keine).

### 2.3 Format G – Gruppenbefehl (BS → bis zu 4 UE)

Steuerwort wie Format Z (36 bit = 20 Nutzbit + CRC16 ⊕ Kennung, Kode T3, Ring 108 bit, Kandidaten und Bündelung wie jedes Wort; C3-Naht §1 Nr. 5, §2.4). Was ein Wort zu Format G macht, ist allein die Kennung **`0xFFF0` + g**, g = 0 … 13 (PE:78). `0xFFFE` und `0xFFFF` bleiben Anmeldeantwort und Rundsendung; die EK endet bei `0xFFEF` (`ngm_typen.h` `NGM_EK_MAX`).

- **Nutzbit (F; Felder PE:78):** n[19:0] = `{P0, P1, P2, P3}`, Platz i in n[19 − 5i : 15 − 5i] = `{tpc[1:0], ta[2:0]}`. tpc wie Feld F der UL-Worte: 0 = −1 dB, 1 = 0 dB, 2 = +1 dB, 3 = +3 dB (akkumuliert). ta: s3 in 1/8 Abtastwert, −4 … +3, **Schritt auf den Zeitvorhalt** (positiv = früher senden). „Kein Befehl“ je Platz = `01000`; das Wort ohne Befehl ist n = `0x42108` (L). Bitbudget 4 × 5 = 20.
- **Platz:** Nutzerindex u < 56 hat Gruppe g = u div 4 und Platz i = u mod 4 **(F)**; u ≥ 56 hat keine Gruppe (er bekommt Stellbefehle nur über Feld F und das Nachführungs-Element). Zugeteilt mit dem Konfigurations-Element (§2.4).
- **Wirkung:** das UE wendet den Befehl seines Platzes an, wenn es das Wort mit der eigenen Gruppenkennung trifft; er gilt ab UL n + 2, n = DL-Unterrahmen des Worts (§2.6). Für ein Wort Format G gibt es keine Quittung; die BS sendet einem UE deshalb höchstens einen Gruppenbefehl je eigener Messung (§10 RG3).
- **PL:** ein Treffer mit der Gruppenkennung (Kennungsart 3) steht nur im Paket Typ 10. Er gibt keinen Schlitzsatz und geht nicht in die UL-Maske von `ue_dlctrl` ein – in Format G stehen an der Stelle von R und Maske die Felder von Platz 0 (§4.4).

### 2.4 Konfigurations-Element (BS → UE, Steuerelement 5, 4 Byte)

Das Format steht seit C1 (Kopf von `ngm_se.c`; Felder PE:118): `[31:30]` Quittungsart, `[29]` SR-Periode, `[28:23]` SR-Ton, `[22:16]` Sondierperiode in Unterrahmen (0 = aus), `[15:8]` Sondierversatz, `[7:4]` Gruppe, `[3:2]` Platz, `[1:0]` reserviert. Bitbudget 2 + 1 + 6 + 7 + 8 + 4 + 2 + 2 = 32. C4 legt fest **(F)**:
- **`[0]` g_gilt:** 1 = Gruppe und Platz gelten. Mit 0 (so senden die Stände C1 … C3 das Element, alle Felder außer Quittungsart und SR-Ton sind dort 0) hat das UE keine Gruppe. `[1]` bleibt reserviert.
- **Sondierperiode P:** gültig sind nur 1, 2, 4, 8, 16, 32, 64; jeder andere Wert gilt wie 0 **(F)**. **Versatz V** < P. Das UE sondiert in UL m, wenn (K_BS(m) mod P) = V, mit K_BS(m) = (8·rahmen_BS + sf) mod 2048; rahmen_BS = (Rahmen des UE + Rahmenversatz) mod 256 aus dem letzten gültigen Systemblock (C3-Naht §13 N2 merkt ihn „für C4“). P teilt 2048, die Bedingung läuft also über den Umlauf der 8-bit-Rahmennummer hinweg. Ohne gültigen Systemblock (älter als `NGM_SB_GILT_RAHMEN`) sondiert das UE nicht.
- Das Element gilt wie bisher sofort mit seiner Annahme; eine neue Periode gilt ab dem nächsten Unterrahmen.

### 2.5 Nachführungs-Element und Anmeldeantwort

- **Nachführung (Steuerelement 3, 3 Byte; Kopf von `ngm_se.c`, PE:116):** `[23:16]` TA s8 in 1/8 Abtastwert, `[15:10]` Leistung s6 in 0,5 dB, `[9:0]` Frequenz s10 in Hz – alle relativ. Bitbudget 8 + 6 + 10 = 24. Vorzeichen **(F, wie heute bei TA)**: TA positiv = Zeitvorhalt größer = früher senden; Leistung positiv = lauter; Frequenz positiv = die Sendefrequenz des UE wird um diesen Betrag angehoben. Bis C3 sind Leistung und Frequenz 0.
- **Anmeldeantwort (Steuerelement 4):** das Feld `[14:10]` Leistung (C3: 0) trägt ab C4 die **Anfangsdämpfung in dB, 0 … 31** **(F)**: das UE setzt `NG_PEGEL` = 4 × Wert. Das TA-Feld (u9 in 1/8) wird jetzt ganz gestellt: `NG_TA` = TA9 statt `TIMING_ADVANCE` = (TA9 + 4) >> 3. Die erwartete Zeitlage nach der Anmeldung ist damit das Soll −4/8 (bis C3: −8 … −1, C3-Naht §2.5).

### 2.6 Stellzeitpunkt (PE:157)

Ein Stellbefehl aus DL n (Element in einem richtig dekodierten Block, Feld F eines UL-Worts, Format G) **gilt ab dem ersten sendefreien Symbol von UL-Unterrahmen n + 2** (Plan §3 Zeile `NG_TA`). Das UE schreibt `NG_TA`, `NG_PEGEL` und dann `NG_STELL_AB` = `{scharf, frame, sf}` von UL n + 2. Mehrere Befehle desselben Laufs werden vorher summiert. **Wann geschrieben wird (Gegenlesen §17 B11):** im Lauf nach dem Steuerbereich von **DL n + 2**, nicht früher – die Befehle aus DL n warten dazu zwei Läufe. Grund: `NG_STELL_AB` hält nur einen Stellzeitpunkt (§6). Ein Befehl, der schon im Lauf von DL n geschrieben würde, wäre vom Befehl des nächsten Unterrahmens ersetzt, bevor er fällig ist – der Lauf von DL n + 1 kommt rund 4,35 Symbole nach dessen Beginn, fällig wird UL n + 2 erst bei DL (n + 2)/34 − Vorlauf (L) –, und Feld F kommt in jedem UL-Wort (RP2): mit einem Schritt je Unterrahmen würde so keiner wirksam, solange die Folge anhält. `NG_TA` und `NG_PEGEL` sind Absolutwerte; fällt ein Stellzeitpunkt aus (siehe unten), nimmt der nächste den Schritt mit. Die BS verwertet Messungen dieses Nutzers erst wieder ab UL n + 3 **(F)**: „sendefrei“ ist eine Symbolgrenze erst in einer Lücke von mindestens 5 ungesendeten Symbolen (§5.3) – unter voller UL-Last ohne Ton in T2 ist das allein die Grenze zu UL 31 (§8 Z2). Beim Feld F kennt die BS n aus dem eigenen Plan; beim Element aus der Quittung des Blocks (C2-Naht §10: das Element bleibt bis zur Quittung in der Schlange) – n ist der Unterrahmen der quittierten Sendung.

## 3. Kontext: Rechenvorschrift und `ng_ctx_ram`

### 3.1 Was es schon gibt

Der Kontextfilter K steht bitgenau in SF (Kopf „K“, `schlitz_fest.py:54-60`; Kontext aus `:100-101`) und ist in `ng_ref_est` gebaut (`ng_ref_est.v:13-21`, Eingänge `mitteln`, `sh_max`, Leseport `kin_*`, Schreibport `kout_*`). `ng_rx_chain` hält heute für das UE eine Verbindung in Registern (`kx_n_r`, `kx_dth_r`, `kx_cfr_r`, `kx_cfi_r`), ohne e, nn und hg, mit `job_mitteln` = 0; die BS läuft mit n = 0 (C1-Naht §6.1). Gemessen ist der Filter am ruhenden Kanal: Stufe 0 mit Mittelung −1,91 dB gegen −0,35 dB ohne Vorwissen (SFT Teil A), „Kanal nicht mitteln“ kostet +0,80 / +0,54 / +0,68 dB an den Stufen 0 / 10 / 14 (SFT Teil B). C4 baut also keinen neuen Filter, sondern den Speicher, die zwei Ergänzungen unten und die Regeln, wann gemittelt wird.

### 3.2 Kontext einer Verbindung (27 von 32 Worten zu 36 bit)

| Wort | Inhalt | Breite | Quelle |
|---|---|---|---|
| 0 … 21 | hg_j = `{Re s18, Im s18}`, j = 0 … 21 | 36 | `kout_hg`, wie heute |
| 22 | `{n[3:0], dtheta[31:0]}` | 36 | `kout_n`, `kout_dtheta` |
| 23 | `{m[3:0], e[3:0], cfr[23:0], 4'd0}` | 36 | `kout_m` (neu), `kout_e`, `kout_cfr` |
| 24 | `{tau[8:0], cfi[23:0], 3'd0}` | 36 | `kout_tau` (neu), `kout_cfi` |
| 25 | `{nn[35:0]}` | 36 | `kout_nn[35:0]` |
| 26 | `{32'd0, nn[39:36]}` | 36 | `kout_nn[39:36]` |
| 27 … 31 | frei | – | – |

Skalare zusammen 4 + 4 + 32 + 4 + 40 + 48 + 9 = 141 bit in 5 Worten **(F; L)**. 64 Verbindungen × 32 Worte × 36 bit = 73 728 bit = 2 RAMB36 genau (Plan §2.1 Nr. 16; L). Verbindung = Nutzerindex an der BS, 0 am UE.

### 3.3 Ergänzungen der Rechenvorschrift (C4.1 schreibt sie in SF; `ng_ref_est` folgt in C4.7)

Bezeichnungen wie SF Kopf „K“. Neu im Kontext: **m** (u4, Zahl der Schlitze im Kanalmittel, sättigt bei 15), **tau** (s9, Zeitlage τ8 des letzten Schlitzes).

- **Wächter:** sprung = (`tau_sprung` > 0) ∧ (m > 0) ∧ (|τ8 − tau| ≥ `tau_sprung`). m_e = sprung ? 0 : m.
- **K:** gemittelt wird bei `mitteln` ∧ (m_e > 0) (bisher: `mitteln` ∧ n > 0); Gewicht der Mittelung sh_k = min(SHTAB[m_e], `sh_max`) für hg und nn (bisher sh aus n). Sonst hg = Hg, nn = PU.
- **R7:** vn = (VT[`mitteln` ? `sh_max` : 0][m_e] · mn) >> 9 (bisher Index n).
- **Frequenz unverändert aus n:** Δθ, Grobaufsicht und dtheta′ = wrap32(Δθ + rshr(a·KF68, 10 + sh)) mit sh = min(SHTAB[n], `sh_max`).
- **Kontext aus:** n′ wie bisher; **m′ = verloren ? 0 : (`mitteln` ? min(m_e + 1, 15) : 1)**; tau′ = τ8.
- **Gleichheit mit C3:** mit `tau_sprung` = 0 und m = n am Eingang ist jede Ausgabe wie bisher – bei `mitteln` = 1 bleibt m′ = n′; bei `mitteln` = 0 geht m in nichts ein (VT-Zeile 0 ist für alle Indizes 256).
- **PUS (für die Töne, §0 Nr. 3):** PUA = Σ |Y0|² über die 16 ungeraden Träger mit |k| ≥ 7 (u40, exakt); **PUS = usat_40(PUA + (PUA >> 2) + (PUA >> 3))** (= 11/8 · PUA bis auf 2 Einheiten, also die Skala von 22 Zellen). PUS geht in keine andere Größe von SF ein.

Warum m: (1) `NG_KTX` schreiben setzt n = 1 (C1-Naht §6.1), im Speicher steht dann kein gültiges hg; (2) wird die Mittelung im Betrieb eingeschaltet, steht n bei 15, im Speicher aber nur die letzte Einzelschätzung – VT[sh_max][15] behauptete den Rauschanteil 0,143 statt 0,625 nach dem ersten gemittelten Schlitz (L: (1 − ¼)² + ¼²); (3) der Wächter und die Befehle der Software (§3.6) setzen nur das Kanalmittel zurück, die Frequenzkenntnis bleibt.

### 3.4 Wann das Kanalmittel neu beginnt (m ← 0) – und warum der Wächter

Mittlerer Fehler des gemittelten Kanals nach einem Sprung der Zeitlage um d Abtastwerte, Mittel von |1 − e^{j2πkd/64}|² über die 44 Träger (L): d = 1/8: −15,9 dB; 2/8: −9,9 dB; 1: +1,1 dB. Der Rauschanteil des eingeschwungenen Mittels (Gewicht 1/4, v = 1/7) liegt 8,5 dB unter dem Rauschen einer Zelle (L).

| Ereignis | Folge für das Mittel | wer setzt m ← 0 |
|---|---|---|
| Sprung um einen ganzen Abtastwert (Epochenbefehl am UE nach einer Neusuche mit d ≠ 0, LP2:26-28; an der BS der UL-Burst eines solchen UE) | unbrauchbar (+1,1 dB Fehler) | der Wächter im PL, im selben Schlitz (`tau_sprung` ≥ 1; Vorgabe 4 = ½ Abtastwert **(F)**, C4.2 misst die Fehlauslösungen) |
| Stellschritt 1/8 … 2/8 | −15,9 … −9,9 dB: bei kleinem SNR unter dem Schätzrauschen, bei großem SNR über dem Bedarf (Stufe 14 braucht 23,4 dB) | niemand, weil die Mittelung nur bei kleinem SNR läuft (§10 RM1); Messung C4.2 Teil E |
| Leistungsschritt (TPC, Element), AGC-Schritt am UE | Betrag springt um den Schritt | Software: `hg_neu` der Verbindung (§3.6); SA:160 |
| Pause der Verbindung über `NGM_HG_ALT_SF` | Kanal veraltet | Software: `hg_neu` vor der nächsten UL-Zuteilung (§10 RM3) |
| LO-Schritt | gemeinsame Phase ist je Schlitz frei (K richtet aus) – kein Schaden am Mittel; Δθ zieht die Software ab (`NG_KTX` schreiben, wie bisher) | – |
| neuer Nutzer auf einem Index, Programmstart | – | Software: `clr` bzw. `alle` |

### 3.5 `ng_ctx_ram` (neu, C4.6; Instanz `u_ctx` in `ng_rx_chain`, Reset `rst` wie die Kontextregister heute)

Das Modul liegt zwischen `ng_rx_ctl` und `ng_rx_slot` am Schlitzauftrag: es liest die Skalare der Verbindung, bevor es den Auftrag weitergibt (`ng_rx_slot` übernimmt `ktx_*` bei der Annahme), bedient den Leseport des Kanals und schreibt den Kontext zurück. Es ersetzt die Register `kx_*` von `ng_rx_chain`. Speicher: 2048 × 36 als einfacher Zweitorspeicher **ohne Ausgangsregister** (`kin_hg` genau einen Takt nach `kin_rd`, `ng_ref_est.v:36-38`), Adresse `{idx[5:0], wort[4:0]}`; der Inhalt wird durch `rst` nicht gelöscht – das macht die Software mit `alle` (§3.6).

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `a_valid`, `a_ready` | 1, 1 | `ng_rx_ctl` (`sj_valid`) ↔ `u_ctx` | Schlitzauftrag ein (die übrigen `sj_*` gehen an `u_ctx` vorbei an `ng_rx_slot`, `job_err` wie bisher unmittelbar an `sj_err`) | `a_ready` = `b_valid` ∧ `b_ready`, kombinatorisch: `sj_fire` (`ng_rx_ctl.v:390`) und `job_fire` (`ng_rx_slot.v:655`) fallen in denselben Takt. **`a_valid` kann ohne Annahme fallen** (Verfall beim nächsten Ereignis, `rx_en` = 0, `ng_rst`; `ng_rx_ctl.v:404, 692-721, 747-749`) – `u_ctx` geht dann in die Ruhe und liest für den nächsten Auftrag neu; zwischen zwei Aufträgen ist `sj_valid` mindestens 2 Takte 0 (`J_UT`, `J_ENT`, `:721, 687`). (Gegenlesen §17 B1; vorher: „`a_ready` = 1 im Takt der Weitergabe“) |
| `a_idx`, `a_ohne`, `a_mitteln`, `a_dtheta0`, `a_vorw0` | [5:0], 1, 1, [31:0], 1 | `ng_rx_ctl`/`ng_rx_chain` → `u_ctx` | Verbindung (`sj_idx`); „ohne Kontext“ (`sj_nref`, oder BS ohne `ktx_bs`, oder Form 3); Mittelung dieser Verbindung; Startwert der Schätzung bei n = 0 (`sj_dtheta`); Vorwissen „Ablage 0“ (`sj_vorw0`, C3-Naht §4.1) | stehen mit `a_valid` |
| `b_valid`, `b_ready` | 1, 1 | `u_ctx` ↔ `ng_rx_slot` (`job_valid`, `job_ready`) | Auftrag weiter, sobald die Skalare gelesen sind: `b_valid` = `a_valid` ∧ „gelesen“ – kombinatorisch an `a_valid`, damit ein verfallener Auftrag im selben Takt auch für `ng_rx_slot` verschwindet (Gegenlesen §17 B1) | „gelesen“ frühestens 6 Takte nach dem Lesebeginn (5 Lesetakte + Register; mit `a_ohne` 1 Takt, ohne Lesen). Lesebeginn = `a_valid` ∧ kein Auftrag läuft ∧ die Skalare des vorigen Auftrags sind geschrieben; ein schon wartender Auftrag geht also frühestens 11 Takte nach `kout_valid` weiter (5 Schreib- + 5 Lesetakte + Register; Gegenlesen §17 B2) |
| `ktx_n`, `ktx_m`, `ktx_dtheta`, `ktx_e`, `ktx_nn`, `ktx_cfr`, `ktx_cfi`, `ktx_tau`, `job_mitteln` | [3:0], [3:0], [31:0], [3:0], [39:0], s[23:0], s[23:0], s[8:0], 1 | `u_ctx` → `ng_rx_slot` | Kontext ein. n = 0: `ktx_dtheta` = `a_dtheta0`, übrige 0. `a_ohne`: alles 0 außer `ktx_dtheta` = `a_dtheta0`, `job_mitteln` = 0. `a_vorw0` (geht vor; kommt nur mit Form 3 vor, die immer `a_ohne` ist): n = 1, m = 0, dtheta = 0, cf = 0 | stehen mit `b_valid` bis zur Annahme |
| `kin_rd`, `kin_addr`, `kin_hg` | 1, [4:0], [35:0] | `ng_rx_slot` ↔ `u_ctx` | Leseport hg der laufenden Verbindung | Latenz 1 |
| `kout_we`, `kout_addr`, `kout_hg`, `kout_valid`, `kout_n`, `kout_m`, `kout_dtheta`, `kout_e`, `kout_nn`, `kout_cfr`, `kout_cfi`, `kout_tau`, `kout_sprung` | wie `ng_rx_slot` (`kout_sprung`, 1 bit, = `mess_sprung`; Gegenlesen §17 B5: fehlte, `cnt_neu` braucht ihn) | `ng_rx_slot` → `u_ctx` | Kontext aus. **hg:** `ng_ref_est` schreibt die 22 Worte in der PH-Schleife **vor** `hg_valid` und ohne Bedingung – `kout_we` jeden zweiten Takt, auch mit `mitteln` = 0 und bei „verloren“ (`ng_ref_est.v:1156-1175`); `u_ctx` schreibt sie in die Verbindung des laufenden Auftrags, außer er war `a_ohne`. **Skalare** (Worte 22 … 26) mit `kout_valid`: nur, wenn der Auftrag nicht `a_ohne` war und seit seiner Annahme kein Befehl der Software diese Verbindung traf (Merker wie `kx_sw_r`, C1-Naht §6.1). **Traf ein Befehl sie, schreibt `u_ctx` mit `kout_valid` statt der Skalare nur m ← 0** (Gegenlesen §17 B4: hg dieses Schlitzes steht dann schon im Speicher, e und nn aber nicht – nach `NG_KTX` schreiben, das m stehen lässt, passten hg und e sonst nicht mehr zusammen) | Skalare in 5 Takten nach `kout_valid`; `ng_rx_slot` nimmt den nächsten Auftrag frühestens danach (über `b_valid`; sein `job_ready` steigt schon einen Takt nach `kout_valid`, `ng_rx_slot.v:652-659, 984-986`) |
| `rolle_ue`, `ev_gain` | 1, 1 | `ng_rx_chain` → `u_ctx` | UE: `ev_sync_gain` setzt n ← 0, m ← 0 der Verbindung 0 (wie heute `kx_n_r` ← 0) | Puls |
| `c_idx`, `c_wr`, `c_wdata`, `c_clr`, `c_hg_neu`, `c_alle` | [5:0], 1, [31:0], 1, 1, 1 | regs → `ng_rx_chain` → `u_ctx` | Befehle der Software (§3.6) | Pulse; ausgeführt, sobald der Speicher frei ist – nicht in den 5 Lese- bzw. 5 Schreibtakten der Skalare eines Auftrags und nie in einem Takt mit `kin_rd` oder `kout_we` –, höchstens 8 Takte nach dem Puls (`c_alle`: 64 × 2 Schreibtakte, `kin_rd`/`kout_we` gehen dazwischen vor). Ein laufender Schlitz wird nicht angehalten: der Befehl setzt den Merker seiner Verbindung (Zeile `kout_*`). (Gegenlesen §17 B3; vorher: „ausgeführt, sobald kein Auftrag zwischen `a_valid` und `kout_valid` ist“ – ein Datenschlitz dauert 14 Symbole ≥ 121 856 Takte (L: 14 × 8 704), das widersprach den 8 Takten, dem Merker und Z10 „wirken sofort“) |
| `s_n`, `s_m`, `s_dtheta`, `s_idx` | [3:0], [3:0], [31:0], [5:0] | `u_ctx` → regs (`NG_KTX_ST`, `NG_KTX`) und → `ng_slotctl` (`ktx_n`, `ktx_dtheta`), `SYNC_CFO` | Arbeitsregister (nach `rst` 0). **UE (`rolle_ue` = 1):** n, m, dtheta der Verbindung 0 – am UE rechnet `u_ctx` überall mit idx = 0, gleich was `a_idx` und `c_idx` tragen. Sie sind die Signale `kx_n_r`/`kx_dth_r` von heute und ändern sich mit derselben Taktflanke wie diese (Befehl, `ev_gain`, `kout_valid` ohne Merker; `ng_rx_chain.v:1190-1206`) – `ng_slotctl` bildet `sy_cfo_prev` kombinatorisch daraus (C3-Naht §3.1); der Speicher folgt. **BS:** die mit `c_idx` gewählte Verbindung: `u_ctx` lädt sie aus dem Speicher, sobald `s_idx` ≠ `c_idx` ist oder die gewählte Verbindung geschrieben wurde (Befehl, `kout_valid`), und der Speicher frei ist; `s_idx` nennt die geladene Verbindung. (Gegenlesen §17 B6; vorher: „Skalare der zuletzt benutzten oder zuletzt mit `c_idx` gewählten Verbindung“ – `c_idx` ist ein Pegel ohne Schreibpuls, ein zweites Schreiben desselben idx nach einem fremden Schlitz wäre nicht zu erkennen) | Register; BS: geladen höchstens 8 Takte, nachdem der Speicher frei ist |
| `cnt_neu` | 1 | `u_ctx` → `cnt_c4[1]` | Kontext neu begonnen, je Auftrag mit Kontext höchstens ein Puls mit `kout_valid`: `kout_n` = 0 nach n > 0 (Grobaufsicht, gestörter Schlitz) oder `kout_sprung` | Puls |
| `ng_rst` | 1 | `ng_rx_chain` → `u_ctx` | **(Gegenlesen §17 B7, neu)** Neustart des NG-Zweigs: `ng_rx_slot` und `ng_rx_ctl` hängen an `ng_rst`, nicht an `rst` (`ng_rx_chain.v:1232, 1375`; 4 Takte nach `ng_abbruch`, `:685-697`) – ein laufender Schlitz endet dann **ohne** `kout_valid`. `u_ctx` geht in die Ruhe (kein Auftrag, Merker 0); lief ein Auftrag mit Kontext, m ← 0 seiner Verbindung (hg kann schon überschrieben sein). Speicher, Arbeitsregister und ein anstehender Befehl bleiben | Pegel (auch während `rst`) |
| `b_err` | 1 | `ng_rx_slot` (`job_err`) → `u_ctx` | **(Gegenlesen §17 B7, neu)** der eben angenommene Auftrag ist abgelehnt (Stufe 15, Form 1 mit Maske 0): kein Schlitz, kein `kout_valid` (`ng_rx_slot.v:871-874`) – `u_ctx` gibt den Auftrag frei, ohne zu schreiben | Puls im Takt nach der Annahme (`job_err` ist ein Register, `:243, 831`) |

Vorrang wie heute (C1-Naht §6.1): Befehl der Software vor `ev_gain` vor `kout_valid`. Fläche (S): 150 LUT (Adress- und Ablaufzähler 40, Packen und Entpacken der Skalare 60, Befehle 30, Auftragsweiche 20), 190 FF (141 Skalare, Rest Ablauf), 2 RAMB36, kein DSP. Prüfstand `N/tb/ctx_ram` (neu): ein Verhaltensmodell von `ng_rx_slot` am Kontextanschluss.

**Portliste von `ng_ctx_ram`, endgültig für C4.6 (Gegenlesen 2026-11-29, §17; Namen und Breiten bindend, kein Parameter):**
- Eingänge: `clk`, `rst`, `ng_rst`, `rolle_ue`, `a_valid`, `a_idx` [5:0], `a_ohne`, `a_mitteln`, `a_dtheta0` [31:0], `a_vorw0`, `b_ready`, `b_err`, `kin_rd`, `kin_addr` [4:0], `kout_we`, `kout_addr` [4:0], `kout_hg` [35:0], `kout_valid`, `kout_n` [3:0], `kout_m` [3:0], `kout_dtheta` [31:0], `kout_e` [3:0], `kout_nn` [39:0], `kout_cfr` s[23:0], `kout_cfi` s[23:0], `kout_tau` s[8:0], `kout_sprung`, `ev_gain`, `c_idx` [5:0], `c_wr`, `c_wdata` [31:0], `c_clr`, `c_hg_neu`, `c_alle`.
- Ausgänge: `a_ready`, `b_valid`, `ktx_n` [3:0], `ktx_m` [3:0], `ktx_dtheta` [31:0], `ktx_e` [3:0], `ktx_nn` [39:0], `ktx_cfr` s[23:0], `ktx_cfi` s[23:0], `ktx_tau` s[8:0], `job_mitteln`, `kin_hg` [35:0], `s_n` [3:0], `s_m` [3:0], `s_dtheta` [31:0], `s_idx` [5:0], `cnt_neu`.

**Regeln dazu (Gegenlesen; jede aus dem RTL des Bestands oder aus der C1-Naht §6.1 abgeleitet, §17):**
1. **Lebenslauf eines Auftrags:** Ruhe → Lesen (ab `a_valid`, wenn nichts läuft) → Warten (`b_valid`) → Annahme (`b_valid` ∧ `b_ready`) → läuft → Ende. Ende ist `kout_valid` (danach 5 Schreibtakte), `b_err` im Takt nach der Annahme, oder `ng_rst`. Fällt `a_valid` vor der Annahme, zurück in die Ruhe. Zwischen Annahme und Ende gehören `kin_*` und `kout_*` der Verbindung dieses Auftrags (`ng_rx_slot` bearbeitet genau einen Schlitz zwischen Annahme und `kout_valid`, `slot_akt`, `ng_rx_slot.v:106-107, 1002`).
2. **`kin_rd` und `kout_we` gehen jedem eigenen Zugriff von `u_ctx` vor:** `ng_ref_est` wartet nicht – `kin_hg` wird genau einen Takt nach `kin_rd` gelesen, `kin_rd` kommt in der Vorstufe je 5 Takte einmal (`ng_ref_est.v:677, 1035-1066`), `kout_we` je 2 Takte einmal ohne Gegendruck (`:1156-1175`). Leseadresse `{idx des laufenden Auftrags, kin_addr}`, beides Register (§11 „Zeitreserve“).
3. **Befehl gegen wartenden Auftrag:** trifft ein Befehl die Verbindung eines gelesenen, noch nicht angenommenen Auftrags, liest `u_ctx` neu (`b_valid` fällt so lange) – der Auftrag sieht den Befehl, wie heute die Leitungen `ng_kx_*` den Registern folgen. Trifft er sie im Takt der Annahme oder später, gilt der Merker (C1-Naht §6.1: „im selben Takt gewinnt das Setzen“; `ng_rx_chain.v:1190-1193`).
4. **Was der Schlitz zurückgibt:** mit `job_mitteln` = 0 ist hg′ = Hg und m′ = 1; bei „verloren“ und bei gestörtem Schlitz (`mess_fehl` ≠ 0) kommen `kout_n` = 0 und `kout_m` = 0, hg′ im Speicher ist dann ohne Bedeutung (`ng_rx_slot.v:108-109, 998-1001`; `kout_m` = 0 bei `mess_fehl` ≠ 0 bildet `ng_rx_slot` wie heute `kout_n`, §1 Nr. 6).
5. **Schreibzugriffe der Befehle:** `c_wr` schreibt Wort 22 = `{4'd1, c_wdata}` ganz; `c_clr` darf im Speicher die Worte 22 und 23 ohne Lesen mit 0 schreiben (mit n = 0 gehen dtheta, e, nn, cf, tau in nichts ein: Zeile `ktx_*` oben, SF Kopf R3) – das Arbeitsregister `s_dtheta` bleibt dabei am UE stehen wie heute `kx_dth_r` (`ng_rx_chain.v:1197-1198`); `c_hg_neu` und das m ← 0 der Zeilen `kout_*`/`ng_rst` brauchen Lesen–Ändern–Schreiben von Wort 23, weil e und cfr im selben Wort stehen (cfr gilt bei n > 0 weiter). Im selben Schreibwort von `NG_KTX_ST` gilt `alle` vor `clr` vor `hg_neu`.
6. **Kein Befehl geht verloren:** kommt ein Befehl, während `alle` läuft oder der Speicher belegt ist, hält `u_ctx` ihn samt `c_idx`/`c_wdata` fest – je Art (`c_wr`, `c_clr`, `c_hg_neu`) einen. Zwei Befehle derselben Art an verschiedene Verbindungen folgen einander frühestens im Abstand eines AXI-Lite-Schreibzugriffs; ob das immer mehr als 8 Takte sind, ist nicht gemessen (§17.5) – `N/tb/ctx_ram` prüft deshalb zwei Befehle derselben Art im Abstand von 9 Takten und je einen Befehl jeder Art, während `alle` läuft.
7. **`rst`** setzt Ablauf, Merker und Arbeitsregister zurück, nicht den Speicher. Der Stand C3 bleibt trotzdem erhalten: am UE geht jedem Auftrag ein `ev_gain` voraus (das Raster von `ng_slotctl` läuft nur mit `synced`, C3-Naht §3.2, §3.3), das n ← 0, m ← 0 der Verbindung 0 schreibt; an der BS ohne `ktx_bs` ist jeder Auftrag `a_ohne`.

### 3.6 Befehle der Software an den Kontext

`NG_KTX_ST.idx` wählt die Verbindung (UE: 0). `NG_KTX` schreiben: dtheta ← Wert, n ← 1 (m bleibt) – wie bisher. `NG_KTX_ST.clr`: n ← 0, m ← 0. **`hg_neu`** (neu): m ← 0. **`alle`** (neu): `clr` für alle 64 Verbindungen. Lesen von `NG_KTX`/`NG_KTX_ST` liefert die Arbeitsregister (`s_*`); `NG_KTX_ST.idx_akt` nennt deren Verbindung.

Nach dem Gegenlesen (§17 B4, B6): (a) An der BS liest die Software einen Kontext so: `idx` schreiben, `NG_KTX_ST` lesen, bis `idx_akt` = `idx` ist (die Arbeitsregister folgen `c_idx`, §3.5 Zeile `s_*`), dann `NG_KTX`. Am UE gilt immer Verbindung 0. (b) `NG_KTX` schreiben, während ein Schlitz derselben Verbindung läuft, lässt n = 1 und den geschriebenen Wert stehen (der Schlitz schreibt seine Skalare nicht, wie bisher) und setzt mit dem Ende dieses Schlitzes zusätzlich m ← 0 (§3.5 Zeile `kout_*`): die Mittelung beginnt dann neu. Außerhalb eines laufenden Schlitzes bleibt m. (c) `clr`, `hg_neu`, `alle` im selben Schreibwort: `alle` vor `clr` vor `hg_neu`. (d) `alle` dauert 128 Schreibtakte; ein Befehl einer anderen Art in dieser Zeit wird danach ausgeführt (§3.5 Regel 6).

## 4. Empfang: `ng_ref_est`, `ng_rx_slot`, `ng_rx_ctl`, `ng_sw_rx`, `ng_rx_chain`

### 4.1 `ng_ref_est` (C4.7)

Die Ergänzungen aus §3.3, Wort für Wort nach SF: `ktx_m`/`ktx_tau`/`tau_sprung` ein, `kout_m`/`kout_tau`/`sprung`/`pus` aus. `pus` und `sprung` gelten mit `hg_valid` wie `pu`. PUA entsteht im vorhandenen Summenlauf über die ungeraden Träger (Zwischenstand nach den 16 äußeren festhalten), PUS mit einem Addierer in zwei Takten (S: +90 LUT – Zähler m und Auswahl des Index 20, Wächter 25, PUS 45; +55 FF). Kein neues DSP, kein Speicher. Die Vektoren des Stands C3 (`N/tb/ref_est`, `rx_slot`, `kette`) müssen mit `ktx_m` = `ktx_n` und `tau_sprung` = 0 unverändert bestehen.

### 4.2 `ng_rx_slot`: Form „nur Referenz“ (C4.7; Plan §2.1 Nr. 6)

Auftrag mit `job_nref` = 1 (`job_form` = 0, `job_stufe` = 0, `job_mitteln` = 0): Schritte 1 bis 3 des Datenschlitzes (Rohfenster, Frequenzwort, FFT des Referenzsymbols, R4–R7), dann **kein `ng_wiener`, kein Auftrag an `ng_eq`, keine Datensymbole**; `ng_rx_slot` gibt `ng_ref_est` die Steigung a = 0 (wie bei einem abgebrochenen Schlitz, `ng_ref_est.v:52-53`), darauf folgen `kout_valid` und `mess_valid`. Keine Softwerte, kein `sw_start`. `mess_*` wie bei jedem Auftrag; `mess_a` = 0. Fensterfehler (`mess_fehl[0]`) wie sonst, Rückstau gibt es nicht. Takte (S, aus den gemessenen Takten des Referenzteils im Kopf von `ng_rx_slot.v`): `hg_valid` 1 742 … 1 777 Takte nach dem vollständigen Fenster, Kontext aus und Messwerte 9 Takte später – rund 1 790. `job_nref` = 0: kein Bit, kein Takt anders. Nach dem Gegenlesen (§17 B21): im Bestand startet `hg_valid` `ng_wiener` unmittelbar (`ng_rx_slot.v:693`), und der vorhandene Abbruchweg gibt a = 0 erst nach `done` von `ng_wiener` (Zustand `S_ABW`, `:977-981`, rund 1 200 Takte später) – der Zweig „nur Referenz“ muss beides umgehen (kein Auftrag an `ng_wiener`, a = 0 mit `hg_valid`), sonst gelten die 1 790 Takte nicht. Der Auftrag „nur Referenz“ läuft immer `a_ohne` (§4.5): `ktx_n` = 0, `ktx_dtheta` = 0, kein `kin_rd`; seine `kout_*` verwirft `u_ctx`.

### 4.3 `ng_rx_ctl` (C4.8)

| Ereignis | Bedingung | Auftrag | Begleitung |
|---|---|---|---|
| **Sondierung (BS)** | `st_valid` ∧ Typ 14 ∧ BS ∧ `rx_en` ∧ `lat_sond<cur_sf[0]>[6]` | `sj_nref` = 1, `sj_n0` = `cur_base` + N0_KORR_BS, `sj_form` = 0, `sj_stufe` = 0, `sj_dtheta` = 0, `sj_idx` = Nutzer; Pakettyp 9 in der Tafel der laufenden Marke (Gegenlesen §17 F2, vorher „Marke 9“: `ng_rx_ctl` führt keine festen Marken – jeder Auftrag trägt in `sj_kenn[3:0]` die laufende Marke `tag_r`, und 10, 11, 12 sind die Pakettypen `PT_SW`, `PT_SB`, `PT_RA`, die als `jb_type_r` unter dieser Marke in der Tafel stehen; `ng_rx_ctl.v:296-297, 434-436, 551, 557, 578`; für die Sondierung also `PT_SOND` = 4'd9) | `sr_nref` = 1, `sr_nutzer` = `lat_sond<p>[5:0]`, `sr_frame`/`sr_sf` des Ereignisses; `sr_mess`/`sr_fehl` wie bei Form 1 … 3 (0 gültig, 1 Fenster, 3 verfallen oder abgelehnt) |
| Steuerbereich (UE), sondierend | Typ 11 ∧ Art 1 ∧ `ue_sond_akt` | keiner (Klasse KS) | einen Takt nach dem Ereignis `sr_mess` mit `sr_fehl` = 5 („nicht hörbar“), wie KTU (C2-Naht §5.3): `sj_maske` = `ue_sond_akt` ? 000 : wie bisher |
| jeder Auftrag | – | `sj_idx` [5:0]: BS = Nutzer aus `lat_rxd` (6 bit; `sj_kenn[7:4]` trägt weiter nur 4 bit), UE = 0 | – |

Am UE löst Typ 14 im Empfang nichts aus, an der BS ohne gültigen Eintrag nichts. Ein Auftrag „nur Referenz“ gibt weder Dekodierauftrag noch Datenpaket noch Verlustpaket (das Paket Typ 9 baut `ng_sw_rx`); `cnt_verl` zählt mit. `lat_sond<p>` ist das mit `lat_mask[4]` gelatchte `RX_SOND` der Parität (§6). Nach dem Gegenlesen (§17 F2): die Begleitung `sr_*` hängt an den Registern `f1_*` des offenen Auftrags der Form 1, 2 oder 3 (höchstens einer zugleich; `ng_rx_ctl.v:376-381, 407-420, 526-533`) – sie müssen einen Auftrag mit `sj_nref` wie einen mit `sj_form` ≠ 0 aufnehmen (`sj_fire` ∧ (`sj_form` ≠ 0 ∨ `sj_nref`)), dann unterbleibt auch das Verlustpaket von `ng_rx_ctl` (`mf_f1`, `:407-409`). An der BS überschneidet sich das nicht mit der Anfrage (Form 3): die Sondierung ist rund 1 800 Takte nach dem Fenster von UL 32 fertig, die RA-Akquisition wird erst in UL-SF0/53 … 54 gemeldet (Kopf `ng_rx_ctl.v`, Entscheidung F1 von C3.9).

### 4.4 `ng_sw_rx` (C4.8)

- **Kennungsart 3 (Gruppe):** nach S6 (Kennung K aus dem dekodierten Block): Kennungsart 3 bei K = `{12'hFFF, gruppe}` ∧ `g_gilt` ∧ `associated` – geprüft nach den Kennungsarten 0, 1, 2 **(F)**. Der Treffer steht im Paket Typ 10 (`kennungsart` = 3, Feld besteht: `rxq_c.kennungsart` GRUPPE) und zählt in `CNT_SW_TREFFER`; er ändert **keinen Schlitzsatz** und **nicht** `ue_dlctrl`. Doppeltreffer wie bei jeder Kennung (ein AL1-Wort erscheint auch unter AL2/AL3). `ng_ue_grp` wird mit `sr_mess` übernommen wie `ng_ue_id`.
- **Paket Typ 9:** mit `sr_mess` ∧ `sr_nref`: sofort ein Paket ohne Nutzdaten (kein Softwertstrom, kein Dekoder): `k_type` 9, `k_len` 0, `k_ok` = (`sr_fehl` = 0), `k_its` 0, `k_slot` 0, Messwerte der Referenz wie bei Typ 10 (bei `sr_fehl` ≠ 0: 0), `k_w5` = `{10'd0, sr_nutzer, 9'd0, verloren, 4'd0}`; danach `ev_sond` (ein Takt nach `k_done`). `sr_nref` hat Vorrang vor `sr_form`. Nach dem Gegenlesen (§17 B15): `k_slot` ist kein Ausgang von `ng_sw_rx` – der k-Arbiter in `ng_rx_chain` legt für `ng_sw_rx` 0 an (C2-Naht §5.4; Portliste `ng_sw_rx.v:182-200`). Der Wachhund 2^`WACHE_W` (`sw_ende` spätestens so viele Takte nach `sr_mess`, `ng_sw_rx.v:98-99, 135`) wird für `sr_nref` nicht gestellt: es folgt kein Softwertstrom.

### 4.5 `ng_rx_chain` (C4.14)

- `u_ctx` am Schlitzauftrag (§3.5): `a_idx` = `sj_idx`; `a_ohne` = `sj_nref` ∨ (BS ∧ ¬`ktx_bs`) ∨ (`sj_form` = 3); `a_mitteln` = UE ? `ng_ktx_cfg[0]` : (`ng_ktx_cfg[1]` ∧ `ng_mittel[sj_idx]`); `job_sh_max` = `ng_ktx_cfg[5:4]`; `job_tau_sprung` = `ng_ktx_cfg[11:8]`. Die Register `kx_*` und die Weiche `sj_vorw0` vor den Leitungen `ng_kx_*` entfallen in `u_ctx` hinein; `ktx_n`/`ktx_dtheta` an `ng_slotctl` und die Quelle von `SYNC_CFO` sind `s_n`/`s_dtheta`. Nach dem Gegenlesen (§17 B5, B7): `u_ctx.rst` = `rst`, `.ng_rst` = `ng_rst` (das Register von `ng_rx_chain`, an dem `u_ngs` und `u_ngc` hängen), `.b_err` = `ng_sj_err` (`job_err` von `u_ngs`; geht wie bisher auch an `u_ngc.sj_err`), `.kout_sprung` = `mess_sprung` von `u_ngs`, `.rolle_ue` = `role_rx`, `.ev_gain` = `ev_sync_gain`. `N/tb/c3` liest `u_rx.kx_n_r` und `u_rx.kx_dth_r` über Hierarchienamen (C3-Naht §18.2.3): `ng_rx_chain` behält beide Namen als Netze (= `s_n`, `s_dtheta`), sonst stellt `N/tb/c4` diese Stellen um.
- Rauschring: `nr_pu` von `ng_ton_det` = `ng_ktx_cfg[2]` ? `mess_pus` : `mess_pu`; `nr_stb` nur für Aufträge mit `sj_nref` = 0 (wie bisher für Datenschlitze der BS und die Referenz der Anfrage, C3.4 F6).
- k-Arbiter unverändert (`ng_sw_rx` vor `ng_ton_det`); `ng_sw_rx` stellt an der BS jetzt auch Typ 9. `ng_ue_grp` an `ng_sw_rx` = `{ng_ue_id[24], ng_ue_id[23:20]}`; `ue_sond_akt` von `u_tx` an `ng_rx_ctl`.
- `cnt_c4` = `{cnt_neu, ev_sond ∨ ue_sond_done}`. Nach dem Gegenlesen (§17 B22): `ue_sond_done` kommt aus `u_tx` in `ng_core` und ist kein Eingang von `ng_rx_chain` (§1 Nr. 6) – `ng_rx_chain` gibt `cnt_c4` = `{cnt_neu, ev_sond}` aus, das ODER mit `ue_sond_done` bildet `ng_core` vor `u_regs`, wie in C2 `cnt_ton | cnt_ton_tx` für `cnt_ng[6]` (C2-Naht §1 Nr. 6).

## 5. Sender

### 5.1 Kanal „Sondierung“ (C4.9; `ng_tx_ctl`, `ng_ofdm_tx`, `ng_tx_top`)

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `ue_ton[10]` | 1 | regs → core → `ng_tx_top` → `ng_tx_ctl` | `UE_TON.sond`: im nächsten Typ-14-Symbol sondieren | Pegel, abgetastet am Punkt P des Symbols (wie `sr`) |
| `ue_sond_done` | 1 | `ng_tx_ctl` → … → regs | Sondierung ist in das Symbol aufgenommen: löscht `UE_TON.sond`; zählt in `CNT_SOND` | Puls am Punkt B (wie `ue_sr_done`) |
| `ue_sond_st` | 1 | `ng_tx_ctl` → regs (`UE_TON[30]`) | das zuletzt ausgewertete Typ-14-Symbol wurde gesendet | Register |
| `ue_sond_akt` | 1 | `ng_tx_ctl` → `ng_tx_top` → core → `ng_rx_chain` → `ng_rx_ctl` | Klasse KS: Sondierung entschieden | **Berichtigt (Gegenlesen §17 B14):** Pegel vom Punkt P des Typ-14-Symbols (mit `la_on` = 1) **bis zum Latch-Punkt mit `lat_last` (`lt_sym` = 63)**, gelöscht auch bei `tx_flush` und ohne `ton_on` – genau wie `ue_t2_akt` (C2-Naht §3.1; Kopf `ng_tx_ctl.v` „Punkt P“). Der Punkt P liegt 68 + V Abtastwerte vor dem Sendebeginn von UL 32; das Ereignis der SREF von DL m + 1 kommt seit C3 mit dem ersten Abtastwert von DL 2 (C3-Naht §3.2), das ist Vorlauf Abtastwerte **nach** dem Sendebeginn von UL 32 (`hnap_timebase.v:19`), also 68 + V + Vorlauf nach P und rund 27 Symbole vor dem Löschen (L: der Latch-Punkt von Symbol 63 liegt bei `LATCH_LEAD` 2 205 Abtastwerte vor dessen Sendebeginn, also in UL 59/60). Vorher stand „bis zur Auswertung des Symbols“: die tx-Auswertung eines Symbols (Punkt B) liegt 68 Abtastwerte **vor** seinem Sendebeginn (Kopf `ng_tx_ctl.v`: „auf `tx_sym_start` von Symbol p der Symbol-Auftrag für Symbol p + 1“) – der Pegel wäre beim Ereignis der SREF schon 68 + Vorlauf Abtastwerte gefallen, das sondierende UE hätte den Steuerbereich mit der eigenen Sendung im Fenster ausgewertet |

Am UE ist ein Eintrag Typ 14 mit `sond` = 1 und `ton_en` ein Sendesymbol mit PTT wie ein Tonsymbol; sonst LEER. `ng_ofdm_tx` erzeugt für Typ 14 das Referenzsymbol des Typs 11 (gleiche Zellen, gleiche Formung), **ohne den Zähler m der Datensymbole zu verändern (F)**. An der BS ist Typ 14 im Sender LEER. Fläche (S): +50 LUT. Nach dem Gegenlesen (§17 B23; Köpfe `ng_tx_top.v`, `ng_ofdm_tx.v`): (a) in `ng_tx_top` gehen Symbol-Aufträge an beide Sender, und die Weiche `oj_ng` entscheidet, wessen Typ es ist – sie muss Typ 14 bei `ton_en` aufnehmen wie in C2 den Typ 13 (C2-Naht §3.2), `hnap_ofdm_tx` sendet für die Typen 11 … 15 ohnehin ein Nullsymbol. (b) Ein Symbol des Typs 11 setzt in `ng_ofdm_tx` außer m ← 0 auch `tx_first` am Abtastwert n = 0 („erster Wert eines Schlitzes“; an `ng_txlp` der Merker `in_tag`); ob das Typ-14-Symbol `tx_first` setzt, legt diese Naht nicht fest – C4.5 (Modell) und C4.9 (RTL) müssen dasselbe tun und es melden (Vorschlag: nicht setzen, wie beim Tonsymbol, C2-Naht §3.3).

### 5.2 Sendeverstärkung in `ng_txlp` (C4.9; Plan §2.1 Nr. 17)

Neuer Eingang `pegel` [6:0] (p = Dämpfung in 0,25 dB, 0 … 127 = 0 … −31,75 dB), Tafel `schlitz_pegel.hex` (`PEGEL_FILE`, 128 Worte u16, LUT-ROM): **G[p] = round(32768 · 10^(−p/80))** – G[0] = 32768, G[1] = 31838, G[4] = 29205, G[24] = 16423, G[127] = 847; größte Abweichung eines Tafelwerts von seinem Sollpegel −p/4 dB 0,0045 dB (p = 123), ein einzelner Schritt weicht bis 0,0090 dB von 0,25 dB ab (Gegenlesen §17 B18, nachgerechnet; vorher: „größte Abweichung einer Stufe von 0,25 dB 0,0045 dB“); Σ G = 1 125 932 (L, nachgerechnet). Rechenvorschrift (Generator `N/rtl/gen/pegel_rom.py`, Funktion `verstaerke`): **out = sat_16(rshr(y · G[p], 15))** je Komponente, y = Ausgang des Tiefpasses (S5 von SF). p = 0 gibt y unverändert. Zwei Produkte mehr im selben DSP: 68 statt 66, das Ergebnis steht 72 statt 70 Takte nach `in_stb` (S aus `ng_txlp.v:11-14`; Grenze 128). `pegel` wird mit `in_stb` übernommen. Mit `en` = 0 (Tiefpass aus) wirkt die Verstärkung nicht **(F)**. Sie trifft alles, was das UE sendet, auch Präambel und Anfrage (der Tiefpass liegt hinter der Summe, `ng_tx_top`). An der BS liegt `pegel` auf 0. Fläche (S): +48 LUT (Tafel 128 × 16 im LUT 40, Auswahl 8).

### 5.3 `ng_stell` (neu, C4.6 schreibt das Modul, C4.14 baut es ein; Instanz `u_stell` in `ng_core`)

| Signal | Breite | treibt → liest | Bedeutung |
|---|---|---|---|
| `ng_ta_soll`, `ng_pegel_soll`, `ng_stell_ab`, `ng_stell_wr` | [15:0], [6:0], [19:0], 1 | regs → `u_stell` | Sollwerte; `{scharf, frame, sf}`; Puls beim Schreiben von `NG_STELL_AB` |
| `ta_alt`, `ta_alt_wr` | [12:0], 1 | regs (`TIMING_ADVANCE`) → `u_stell` | alter Weg: Soll des Zeitvorhalts ← `{ta_alt, 3'd0}`, **sofort fällig** (ohne Stellzeitpunkt), `scharf` gelöscht, die Dämpfung bleibt; `timing_advance` = `ta_alt` sofort, wie heute die Leitung vom Register. Wirksam (Ist, Bruchteil 0) wird er im Schritt (3) wie jeder Stellwert. (Gegenlesen §17 B9; vorher: „setzt Soll und Ist des Zeitvorhalts sofort“ – die Zeitbasis übernimmt einen neuen Wert erst an der sendefreien Symbolgrenze, `hnap_timebase.v:28-31, 418`; ein sofort gelöschter Bruchteil gälte bis dahin gemischt mit dem alten ganzen Teil) |
| `tb_stb`, `tx_frame`, `tx_sf`, `tx_sym_start`, `tx_jump`, `tx_pend`, `tx_idle` | 1, [15:0], [2:0], 1, 1, 1, 1 | `hnap_timebase`, `hnap_ptt` → `u_stell` | Sendezeitlinie (Ausgänge von `hnap_timebase`: `tx_jump` `:120`, `tx_pend` `:132`); `tx_jump` war in `ng_core` offen (`ng_core.v:466`), **`tx_pend` (Gegenlesen §17 B8, neu an `u_stell`)** gibt es dort als Netz (`:443, 468`); `tx_idle` ist der Eingang der Zeitbasis (`:84`) und kommt aus `hnap_ptt` in `ng_tx_top` (`ng_tx_top.v:412-417`; Netz `tx_idle` in `ng_core.v:444, 521`) |
| `timing_advance` | [12:0] | `u_stell` → `hnap_timebase` | ganzer Teil für die Zeitbasis (ersetzt die Leitung vom Register – die heißt in `ng_core` heute ebenfalls `timing_advance`, `ng_core.v:251, 337, 454`; C4.14 benennt die vom Register kommende um): bis *fällig* der Ist-Wert, ab *fällig* der Soll-Wert; wirksam macht ihn die Zeitbasis |
| `ta_frac` | [2:0] | `u_stell` → `ng_core` → `ng_top` | Bruchteil des Ist-Zeitvorhalts |
| `pegel` | [6:0] | `u_stell` → `ng_tx_top` → `ng_txlp` | Ist-Dämpfung |
| `ng_ta_ist`, `ng_pegel_ist`, `stell_wirksam`, `stell_done` | [15:0], [6:0], 1, 1 | `u_stell` → regs | Rücklesen; `stell_done` löscht `scharf` |

Ablauf **(F)**: (1) *fällig*, sobald `scharf` und die Sendezeitlinie den Unterrahmen erreicht hat: ({`tx_frame`, `tx_sf`} − {frame, sf}) mod 2¹⁹ < 2¹⁸, geprüft mit jedem `tb_stb`. (2) Bei *fällig* gibt `u_stell` den neuen ganzen Teil an `hnap_timebase`; die Zeitbasis übernimmt ihn von selbst an der nächsten Symbolgrenze mit `tx_idle` (`hnap_timebase.v:28-31`). (3) Bruchteil und Dämpfung werden im selben Schritt wie der ganze Teil wirksam – **berichtigt (Gegenlesen §17 B8):** im ersten `tb_stb`, frühestens dem zweiten nach *fällig*, in dem `tx_pend` = 0 ist und (`tx_jump` ∨ (`tx_sym_start` ∧ `tx_idle`)) gilt. (4) Dann `stell_done`, `stell_wirksam` ← 1 (bis zum nächsten Schreiben von `NG_STELL_AB`). So ändert sich mitten in einer Sendung nichts, und ganzer Teil und Bruchteil gelten nie gemischt. Nach `rst`: Ist = Soll = 0. Fläche (S): 60 LUT, 60 FF. Prüfstand `N/tb/stell` (neu): `ng_stell` am echten `hnap_timebase` **und am echten `hnap_ptt`** (mit einer Nachbildung der Antworten `la_stb`/`la_on` von `ng_tx_ctl`) – sonst ist `tx_idle` im Prüfstand nicht das des Geräts.

Zu (3), vorher: „ändert sich der ganze Teil, mit dem Puls `tx_jump`; sonst mit dem ersten `tx_sym_start` ∧ `tx_idle` nach *fällig*“. Gründe am RTL: (a) `tx_jump` kommt bei jeder Übernahme der Sendezeitbasis, auch der einer neuen Epoche (`hnap_timebase.v:500, 577`), und eine große Differenz wird in Schritten zu 67 Abtastwerten abgebaut (`:32-39, 408-412`) – erst `tx_pend` = 0 (`:413, 417`; steht zum `tb_stb` des Abtastwerts schon auf dem Stand nach der Übernahme) sagt, dass der Sollversatz samt dem neuen ganzen Teil ganz übernommen ist. (b) Nach `CTRL.rst_tb` oder `tb_run` = 0 übernimmt die Zeitbasis den Sollversatz ohne Sprung und ohne `tx_jump` (`:187, 429-430, 499-500`; `ng_core.v:382, 452`); ein Warten auf den Puls hinge dann für immer, `scharf` bliebe stehen. (c) Die Zeitbasis rechnet einen geänderten Eingang erst im Hintergrund um (≤ 55 Takte, `:57-60`); im ersten `tb_stb` nach *fällig* zeigt `tx_pend` ihn noch nicht sicher an – deshalb frühestens der zweite.

Ergänzt, weil sonst unbestimmt (Gegenlesen §17 B10; **(F)** dieses Gegenlesens): `u_stell` übernimmt `ng_ta_soll` und `ng_pegel_soll` mit dem Puls `ng_stell_wr` bei `scharf` = 1 in eigene Sollregister – spätere Schreibzugriffe auf `NG_TA`/`NG_PEGEL` wirken erst mit dem nächsten Schreiben von `NG_STELL_AB`. `ng_stell_wr` mit `scharf` = 0 nimmt einen noch nicht fälligen Auftrag zurück. Kommt `ng_stell_wr` (scharf) oder `ta_alt_wr`, während ein fälliger Auftrag auf seine Grenze wartet, bleibt es bei *fällig*, und es gelten die neuen Sollwerte (`ta_alt_wr`: nur der Zeitvorhalt). `u_stell` hängt am `rst` von `ng_core` wie `u_regs`, nicht an `rst_tb`/`rst_tx`.

**Wann `tx_idle` an einer Symbolgrenze 1 ist (Gegenlesen §17 F1; aus `hnap_ptt.v:72-76, 85, 109-126, 131-132` und `hnap_timebase.v:10, 418`, mit einer Python-Abschrift beider Stellen nachgerechnet, nicht im RTL simuliert):** `hnap_ptt` verschmilzt ein einzelnes ungesendetes Symbol zwischen zwei gesendeten (S = cur ∨ (prv ∧ nxt)) und gibt `tx_idle` erst `lead + tail + 68` Abtastwerte nach dem letzten aktiven Symbol der Vorschau frei, und nur bis das nächste Sendesymbol angekündigt ist. Mit `PTT.lead` 68, `tail` 34 (`FN/sw/phy_pl.h:93-94`) heißt das: **eine Übernahme gibt es nur in einer Lücke von mindestens 5 ungesendeten Symbolen, frühestens an der Grenze zum dritten Symbol der Lücke** (letztes Sendesymbol L → Grenze zu L + 3; Lücken von 1 … 4 Symbolen: keine). Folgen in §8 Z2.

**Portliste von `ng_stell`, endgültig für C4.6 (Gegenlesen 2026-11-29; Namen und Breiten bindend, kein Parameter):**
- Eingänge: `clk`, `rst`, `ng_ta_soll` [15:0], `ng_pegel_soll` [6:0], `ng_stell_ab` [19:0] = `{scharf, frame[15:0], sf[2:0]}`, `ng_stell_wr`, `ta_alt` [12:0], `ta_alt_wr`, `tb_stb`, `tx_frame` [15:0], `tx_sf` [2:0], `tx_sym_start`, `tx_jump`, `tx_pend`, `tx_idle`.
- Ausgänge: `timing_advance` [12:0], `ta_frac` [2:0], `pegel` [6:0], `ng_ta_ist` [15:0], `ng_pegel_ist` [6:0], `stell_wirksam`, `stell_done`.
- `ta_frac` = `ng_ta_ist[2:0]`, `pegel` = `ng_pegel_ist`; `timing_advance` = `ng_ta_ist[15:3]` bis *fällig*, danach der ganze Teil des Solls.

### 5.4 Bruchteil des Zeitvorhalts in `ng_top` (C4.14; SA:132)

`txf_tag` = `tx_idx_r` + `tx_p_r` − `ta_frac` (8 bit, umlaufend). Ein Wort der TX-FIFO entspricht 1/8 Abtastwert bei 2,048 MS/s = 0,488 µs (L); `ta_frac` = 1 lässt jedes Wort ein Wort früher hinaus. Vorzeichen wie der ganze Teil: größerer Zeitvorhalt = früher (`hnap_timebase.v:21`). Zeitvertrag: die l_clk-Seite gibt das Wort mit Index t aus, sobald das ADC-Wort t + `TX_DELAY` geschrieben ist (`TX_DELAY` = 16 Worte); mit `ta_frac` = 7 bleiben 9 Worte = 144 Takte im Raster 128, 439 im Betrieb, bis das erste Wort eines Abtastwerts in der FIFO stehen muss (L; SA §7 Nr. 6 fragt genau das). Der Kern antwortet 10 Takte nach `ant_stb` (Kopf von `ng_top.v`); die Rechenzeit von `hnap_rate_tx` bis zum ersten Wort ist nicht nachgelesen – Prüfpunkt Z4 (§8). Reicht es nicht, wird `TX_DELAY` größer (Parameter; `LAT_LOOP` am Gerät neu abgleichen). Fläche (S): +10 LUT.

**Wechsel von `ta_frac` (Gegenlesen §17 B13; aus `ng_top.v:228-259, 272-275, 294-337` – die Naht ließ den Wechsel aus):** `ng_top` übernimmt `ta_frac` mit `core_tx_stb` in ein eigenes Register (zusammen mit `tx_idx_r`), damit die acht Worte eines Abtastwerts dieselbe Verschiebung tragen; `u_stell` ändert `ta_frac` im Takt nach einem `tb_stb`, `core_tx_stb` folgt später (10 Takte nach `ant_stb`). **Die Marken der geschriebenen Worte müssen dabei lückenlos oder mit Lücke aufsteigen, nie zurückspringen:** die l_clk-Seite gibt je `dac_valid` höchstens ein Wort aus oder verwirft höchstens eines („zu spät“, mit Fehlerpuls), und der Strom läuft ohne Pause weiter – sprängen die Marken um d zurück, bliebe jedes folgende Wort d Worte zu spät, der Sender stumm und `CNT_AFIFO_ERR` zählte ohne Ende. Also: **wächst `ta_frac` um d, schreibt `ng_top` die ersten d Worte des ersten Abtastwerts mit dem neuen Wert nicht in die TX-FIFO** (ihre Marken lägen nicht über der zuletzt geschriebenen); sinkt `ta_frac` um d, springen die Marken um d vor, und die l_clk-Seite gibt d Worte lang 0 aus (ohne Fehlerpuls, der Vorgriff ist belegt). Beides fällt in ein sendefreies Symbol (§5.3 (3)). Derselbe Fall beim Übertrag: Zeitvorhalt x,7 → (x+1),0 ist ganzer Teil + 1 und `ta_frac` − 7 (7 Worte Null), (x+1),0 → x,7 ist ganzer Teil − 1 und `ta_frac` + 7 (7 Worte auslassen). Fläche damit eher 25 als 10 LUT (S: Register 3, Vergleich und Zähler der auszulassenden Worte). Prüfpunkt am Gerät: §14 (a), `CNT_AFIFO_ERR` steht über die ganze Treppe in beiden Richtungen.

### 5.5 Sender-NCO (nur C4.19)

Nicht gebaut (§0 Nr. 4). Falls doch: `hnap_nco` (229 LUT, 1 RAMB18, 1 DSP; Plan §2.1 Nr. 17) hinter `ng_txlp`, Frequenzwort aus `NG_FREQ` 0x178 über `ng_stell` zum selben Zeitpunkt wie die anderen Stellwerte.

## 6. Register (C4.10; Feldlagen danach in `ng_regs.yaml`)

Frei sind im Registerfenster 0x034, 0x038, 0x03C, 0x0CC, 0x0F0 … 0x0FC, 0x14C, 0x170 … 0x17C, 0x1B8 … 0x1DC, 0x1F8, 0x1FC **(L: aus `ng_regs.yaml` gezählt, 103 Adressen belegt)**. Die mit Stufe 3 von C3 entfallenen Adressen werden nicht neu vergeben (C3-Naht §9). 0x170 … 0x178 liegen heute in der Leseadresse der Zählerbank 0x15C ff. und lesen 0 (Bericht c3.5-register.md) – ihre Dekodierung geht der Bank vor. (Gegenlesen §17 B17: im geschriebenen `ng_axil_regs.v` wird die Bank nur über ihre fünf Adressen 0x15C … 0x16C gelesen, `:617-618`; 0x170 … 0x17C und 0x0F0/0x0F4 fallen in den Vorgabezweig und lesen 0, `:619-624`. Die neuen Register brauchen eigene Fälle im Lesemux, ein Vorrang gegen die Bank ist nicht nötig. Die Liste der freien Adressen oben ist aus `ng_regs.yaml` nachgezählt: 103 belegt, dieselben 25 frei.)

| Register (Adresse) | Felder | Rücksetzwert | Rolle |
|---|---|---|---|
| `VERSION` 0x004 / `FEATURES` 0x008 | `0x0006_0000` / + `[9]` stell: `0x79B` bzw. `0x783` | – | beide |
| `NG_TA` 0x170 **(neu)** | `[15:0]` soll (rw, u16 = 13.3: Zeitvorhalt in 1/8 Abtastwert, Plan §3, SA:119), `[31:16]` ist (ro) | 0 | UE |
| `NG_PEGEL` 0x174 **(neu)** | `[6:0]` soll (rw, Dämpfung in 0,25 dB), `[22:16]` ist (ro) | 0 | UE |
| `NG_FREQ` 0x178 | reserviert, liest 0 (§0 Nr. 4) | 0 | – |
| `NG_STELL_AB` 0x17C **(neu)** | `[2:0]` sf, `[18:3]` frame, `[30]` wirksam (ro), `[31]` scharf (rwhc: das PL löscht es bei der Übernahme) – Lage wie Plan §3 | 0 | UE |
| `TIMING_ADVANCE` 0x070 | unverändert `[12:0]` ta; Schreiben setzt `NG_TA.soll` auf `{ta, 3'd0}` (ganze Abtastwerte, Bruchteil 0), macht ihn sofort fällig und löscht `scharf`; der ganze Teil geht sofort an die Zeitbasis wie bisher, `NG_TA.ist` und der Bruchteil folgen an der sendefreien Symbolgrenze (§5.3, Gegenlesen §17 B9; vorher: „setzt Soll und Ist sofort“) | 0 | UE |
| `NG_KTX_CFG` 0x14C **(neu)** | `[0]` mitteln, `[1]` ktx_bs, `[2]` pu_mitte, `[5:4]` sh_max, `[11:8]` tau_sprung (Achtel, 0 = aus) | `0x0000_0020` | beide |
| `NG_MITTEL_LO` 0x1B8, `NG_MITTEL_HI` 0x1BC **(neu)** | Bit u (LO: 0 … 31, HI: 32 … 63): Kanalmittelung für Nutzer u | 0 | BS |
| `RX_SOND` 0x1C0 **(neu)** | je Parität p ein Byte in `[8p+7 : 8p]`: `[5:0]` nutzer, `[7]` valid (rwlc). Latch mit `lat_mask[4]` nach `lat_sond<p>` wie `RX_DESC`; `valid` wird beim Latch und bei verworfenem `COMMIT[p]` gelöscht wie `SW_TAB.valid<k>`; ohne `pending` der Parität wird `lat_sond<p>` beim Latch 0 (wie `lat_sw<p>`, `ng_axil_regs.v:887-888`; Gegenlesen §17) | 0 | BS |
| `UE_TON` 0x1E0 | + `[2]` sond (rwhc, löscht `ue_sond_done`), `[30]` sond_st (ro) | 0 | UE |
| `NG_UE_ID` 0x1E4 | + `[23:20]` gruppe (0 … 13), `[24]` g_gilt (Plan §3) | 0 | UE |
| `NG_KTX` 0x1E8 | unverändert; wirkt auf die Verbindung `NG_KTX_ST.idx` | 0 | beide |
| `NG_KTX_ST` 0x1EC | `[3:0]` n (ro), + `[7:4]` m (ro), `[8]` clr (wp, wie bisher; jetzt n ← 0 und m ← 0), + `[9]` hg_neu (wp), + `[10]` alle (wp), + `[21:16]` idx (rw), + `[27:22]` idx_akt (ro) | 0 | beide |
| `CNT_SOND` 0x0F0, `CNT_KTX_NEU` 0x0F4 **(neu)** | je 32 bit umlaufend an `cnt_c4[0]` (BS: Pakete Typ 9; UE: gesendete Sondiersymbole) und `cnt_c4[1]` (Kontext neu begonnen) | 0 | beide |

Masken: `NG_TA` schreiben `0x0000_FFFF`; `NG_PEGEL` `0x0000_007F`; `NG_STELL_AB` `0x8007_FFFF`; `NG_KTX_CFG` `0x0000_0F37`; `RX_SOND` `0x0000_BFBF`; `UE_TON` + `0x0000_0004`; `NG_UE_ID` `0x01F7_FFFF`; `NG_KTX_ST` schreiben `0x003F_0700`. `wp`-Bits in `NG_KTX_ST` brauchen `WSTRB[1]` wie bisher `clr`. Die Software setzt `NG_KTX_CFG`, `NG_MITTEL` und `NG_KTX_ST.alle` vor `CTRL` und darf `NG_KTX_CFG`, `NG_MITTEL` im Betrieb ändern (wirkt mit dem nächsten Auftrag).

## 7. Formate der Pakete an die Software

1. **Paket Typ 9 „Sondierung“ (BS; je gültigem `lat_sond`-Eintrag und Typ-14-Symbol genau eines; Erzeuger `ng_sw_rx`):** W0 = `{0xA7, 4'd9, 4'd0, 4'd0, 12'd0}` = **`0xA7900000`**; W1 = `{frame, sf des UL-Unterrahmens, slot 0, rv 0, crc_ok, parity = sf[0], syn_ok 0, durchlaeufe 0}`, `crc_ok` = 1 bei `verloren` = 0; W2 = Frequenzwort der Referenz (Hälftenschätzung); W3 = `{τ8, E[37:22]}`; W4 = `{sum_yg, sum_yu}`; **W5 = `{10'd0, nutzer[5:0], 9'd0, verloren[6:4], 4'd0}`** (Plan §3: „W5.kennung = Nutzer laut Plan“). Bei `verloren` ≠ 0 (1 Fenster, 3 Auftrag verfallen): W2–W4 = 0. Keine Nutzdaten. Ob ein Signal da war, entscheidet die MAC am SNR (§10 RS4).
2. **Paket Typ 10:** unverändert; Treffer mit `kennungsart` = 3 tragen einen Block Format G. `W5.verloren` = 5 auch in der Klasse KS.
3. **Typen 0/1/4, 8, 11, 12:** unverändert. `rxq_c.types` + `SOND: 9`; `HNAP_RXQ_TYPE_SOND` 9.
4. **`lat_sond<p>`** [6:0] = `{valid, nutzer[5:0]}`; **`ng_stell_ab`** [19:0] = `{scharf, frame[15:0], sf[2:0]}`; **`ue_ton`** [10:0] = `{sond, srton[5:0], qart[1:0], sr_t1, sr}`; **`ng_ue_grp`** [4:0] = `{g_gilt, gruppe[3:0]}` = `NG_UE_ID[24], [23:20]`.

## 8. Zeitverhalten und Fristen (Takte bei 100 MHz; „Raster 128“ = 8 704 Takte je Symbol, „Betrieb“ = 26 562,5)

| Nr. | Ereignis | wann | Frist | Reserve | Beleg |
|---|---|---|---|---|---|
| Z1 | UE-Software schreibt `NG_TA`, `NG_PEGEL`, `NG_STELL_AB` für UL n + 2 | **genau** im Lauf nach dem Steuerbereich von DL n + 2 (rund 4,35 Symbole nach Beginn, Plan §1.3 Nr. 1) – dann sind auch die Blöcke aus D3 von DL n zerlegt; nicht früher (§2.6, Gegenlesen §17 B11; vorher „spätestens“) | Beginn von UL n + 2 = DL (n+2)/34 − Vorlauf | 7,88 ms (L: 29,65 Symbole) abzüglich des Vorlaufs (am Gerät bis 113 Abtastwerte = 0,44 ms, Plan §1.3); die Software brauchte höchstens 347 µs je Lauf (LP2). Ein zu spät geschriebener Stellzeitpunkt ist sofort fällig (§5.3 (1)) | Prüfpunkt in `N/tb/c4` |
| Z2 | Übernahme der Stellwerte | erste Symbolgrenze der Sendezeitlinie mit `tx_idle` ab Beginn von UL n + 2. **Berichtigt (Gegenlesen §17 F1, B12; `tx_idle` nach `hnap_ptt.v:72-76, 85, 123-132`, §5.3):** eine solche Grenze gibt es nur in einer Lücke von mindestens 5 ungesendeten Symbolen, frühestens die Grenze zum dritten Symbol der Lücke (`PTT.lead` 68, `tail` 34). Also: ohne eigene Sendung um den Beginn von UL n + 2 an der Grenze zu UL 1; unter voller UL-Last (U0, T1, U1, U2, U3) **ohne** Ton in T2 nur an der Grenze zu UL 31 (Lücke UL 29 … 33); **mit** Ton in T2 hat das UE nach C2-Naht §10 H15 kein U2, die Übernahme liegt dann ab der Grenze zu UL 33; in einem Unterrahmen mit Sondierung (UL 32) **und** U1 und U2 gibt es keine Übernahme (Lücken UL 29 … 31 und UL 33) – sie fällt dann in UL n + 3, in dem das UE als Klasse KS ohne Steuerwort und damit ohne UL-Zuteilung ist. (Vorher: „unter voller UL-Last mit Ton in T2 bei UL 31“ mit der Begründung über die Ein-Symbol-Lücke.) | die BS misst ab UL n + 3 wieder | ein Unterrahmen; im Sondier-Unterrahmen unter voller Last keiner – dort misst die BS in UL n + 3 nichts von diesem UE (RS3) | `hnap_timebase.v:28-38, 418`; Prüfpunkt `N/tb/stell` (mit `hnap_ptt`), `N/tb/c4` |
| Z3 | `ng_txlp` mit Verstärkung | 72 Takte nach `in_stb` (S: gemessen 70, `ng_txlp.v:12-13`, + 2 Produkte) | 128 | 56 | Prüfpunkt `N/tb/tx_slot` |
| Z4 | erstes Wort eines Abtastwerts in der TX-FIFO bei `ta_frac` = 7 | zu messen | 144 Takte (Raster 128), 439 (Betrieb) nach dem auslösenden ADC-Wort | zu messen | §5.4; im Prüfstand nicht sichtbar (`N/tb/c4` verbindet zwei `ng_core`, der Bruchteil liegt in `ng_top`) – Prüfpunkt am Gerät vor der Luftprobe 5: Treppe `--ta8` über alle acht Bruchteile, `CNT_AFIFO_ERR` und `CNT_TX_SAT` stehen, τ an der BS fällt je Schritt um ein Achtel (§14 a) |
| Z5 | Paket Typ 9 | rund 1 800 Takte nach dem vollständigen Fenster von UL 32 (S: 1 790 + Paket 13) | Referenz von U2 in UL 34: `ng_rx_slot` nimmt ab `kout_valid` den nächsten Auftrag | > 15 000 Takte (Raster 128: 2 Symbole = 17 408) | §4.2 |
| Z6 | Tonsymbol T2 (UL 30) vor der Sondierung (UL 32) am Lader | `ng_ton_det` braucht ≤ 3 000 Takte (C2-Naht §4.4) | Fenster von UL 32 vollständig 2 Symbole nach dem von UL 30 | > 14 000 Takte | – |
| Z7 | Auftrag durch `ng_ctx_ram` | + 6 Takte bis zur Weitergabe; ein Auftrag, der beim `kout_valid` des vorigen schon wartet, geht frühestens 11 Takte danach weiter (5 Schreib- + 5 Lesetakte + Register; Gegenlesen §17 B2, vorher „+ 5 Takte nach `kout_valid` bis zur nächsten Annahme“). Im Ablauf der Tafel `symtab_ng5` wartet kein Auftrag: zwischen dem letzten Datensymbol eines Schlitzes und der Referenz des nächsten liegt mindestens ein Symbol, `kout_valid` kommt 1 602 … 1 614 Takte nach dem letzten Fenster (Kopf `ng_rx_slot.v`) | Auftrag bis 190 Abtastwerte nach dem Referenzfenster (Kopf `ng_rx_slot.v`) | unverändert (Abtastwerte gegen Takte) | §3.5 |
| Z8 | Referenzteil mit Mittelung | `hg_valid` bis 2 100 statt 1 777 Takte, H fertig bis 3 313 statt 2 990 (gemessen, Kopf `ng_rx_slot.v` „Takte“) | Form 1: Fenster von SE0 beim Laden höchstens 184 Abtastwerte alt | 161 statt 159 Abtastwerte im Raster 128, Reserve 23 (L: 136 + 3 317/128); `sw_fertig` rund 330 Takte später, Reserve von Y1 der C3-Naht rund 5 030 statt 5 360 (S) | zu messen in `N/tb/rx_slot` (C4.15) und `N/tb/c4` |
| Z9 | UE-Software setzt `UE_TON.sond` für UL m | im Lauf nach dem Steuerbereich von DL m | Punkt P von UL 32 = Sendebeginn − (68 + V) Abtastwerte, Sendebeginn = DL (m+1)/2 − Vorlauf | rund 15,4 ms (L: (66 − 4,35 − 250/68) Symbole bei Vorlauf 113, V = 69) | – |
| Z10 | BS-Software: `RX_SOND`, `NG_MITTEL`, Befehle an den Kontext | mit dem Plan beim Tick | wie jeder Plan (Plan §1.3 Nr. 6); `hg_neu`/`clr` wirken sofort – bis zu drei UL-Schlitze des Vorgänger-Unterrahmens desselben Nutzers früher als nötig, ohne Schaden | 2 … 4 Schreibzugriffe mehr je Tick | – |

## 9. C-Schnittstelle (C4.11 MAC-Kern, C4.13 Andockschicht)

```c
/* N/mac/src/ngm_typen.h, ngm_dci.h, ngm_regel.h, ngm_phy.h (C4.11) – alle neuen Felder am Ende der Strukturen, Vorgabe 0 = Stand C3 */
#define NGM_EK_GRUPPE0       0xFFF0u   /* Kennung der Gruppe g = NGM_EK_GRUPPE0 + g */
#define NGM_GRUPPEN          14u
#define NGM_GRUPPE_PLAETZE   4u
#define NGM_GW_NICHTS        0x42108u  /* Format G ohne Befehl */
#define NGM_SOND_PERIODE     64u       /* Vorgabe (PE:161) */
#define NGM_PEGEL_MAX        127       /* NG_PEGEL: 0 … −31,75 dB in 0,25 dB */
#define NGM_TAU_TOTBAND      2         /* Stellbefehl ab |Mittel − Soll| > 2/8 (PE:157) */
#define NGM_STELL_VORLAUF_SF 2u        /* Befehl aus DL n gilt ab UL n + 2 */
#define NGM_HG_ALT_SF        8u        /* BS: Kanalmittel älter als so viele Unterrahmen -> hg_neu (RM3) */
typedef struct { uint8_t tpc[NGM_GRUPPE_PLAETZE]; int8_t ta[NGM_GRUPPE_PLAETZE]; } ngm_gw;   /* tpc 0 … 3, ta −4 … +3 Achtel */
uint32_t ngm_gw_pack(const ngm_gw *g);                    /* -> 20 Nutzbit (Naht §2.3) */
void     ngm_gw_unpack(uint32_t n, ngm_gw *g);
uint16_t ngm_gruppe_kennung(unsigned g);                  /* 0xFFF0 + g; 0 bei g >= NGM_GRUPPEN */
int      ngm_tpc_db(unsigned tpc);                        /* −1, 0, +1, +3 */
int      ngm_sond_faellig(unsigned k_bs, unsigned periode, unsigned versatz);   /* 1 = sondieren; periode keine Zweierpotenz 1 … 64: 0 */

/* ngm_regel.h – Zeitlage in 1/8 (ersetzt für cfg.fein = 1 die Schritte von 8/8), Leistung, Frequenz */
void ngm_regel_wirksam(ngm_zeitlage *z, uint32_t sfz_ab);  /* Messungen vor sfz_ab + 1 verwerfen (Naht §2.6) */
int  ngm_regel_befehl8(ngm_zeitlage *z, uint32_t sfz);     /* Schritt in 1/8 (0 = keiner), begrenzt auf ±127 */
typedef struct { uint8_t gueltig; double mittel, soll; unsigned n; uint32_t sperre_bis; int daempfung4; uint64_t befehle; } ngm_pegel;
void ngm_pegel_init(ngm_pegel *p, double soll_db, int daempfung4);
void ngm_pegel_messung(ngm_pegel *p, uint32_t sfz, double snr_db);
unsigned ngm_pegel_tpc(ngm_pegel *p, uint32_t sfz);        /* Feld F des nächsten UL-Worts: 0 … 3, 1 = kein Schritt */
int  ngm_pegel_element(ngm_pegel *p, uint32_t sfz);        /* großer Schritt in 0,5 dB für das Nachführungs-Element, sonst 0 */
void ngm_pegel_wirksam(ngm_pegel *p, uint32_t sfz_ab, int schritt4);
typedef struct { uint8_t gueltig; double mittel; unsigned n; uint32_t sperre_bis; uint64_t befehle; } ngm_freq;
void ngm_freq_messung(ngm_freq *f, uint32_t sfz, double cfo_hz);
int  ngm_freq_befehl(ngm_freq *f, uint32_t sfz);           /* Schritt in Hz für das Nachführungs-Element, sonst 0 */
unsigned ngm_anfang_daempfung(double snr_ra_db, double soll_db);   /* Feld Leistung der Anmeldeantwort, 0 … 31 dB */

/* ngm_phy.h */
typedef struct {                 /* Paket 0xA7 Typ 9 (Naht §7 Nr. 1) */
    uint32_t sfz; uint8_t nutzer, verloren; double snr_db; int tau8; double cfo_hz;
} ngm_sond_paket;
void ngm_bs_sondierung(ngm_bs *bs, const ngm_sond_paket *s);   /* je Paket Typ 9, vor ngm_bs_tick */
/* ngm_plan bekommt am Ende: uint8_t sond_gueltig, sond_nutzer;  (erwartete Sondierung in UL K -> RX_SOND<p>)
 *                           uint64_t mitteln;                   (-> NG_MITTEL)
 *                           uint64_t hg_neu, ktx_clr;           (Befehle an den Kontext, vor COMMIT)
 * ngm_ue_regs bekommt am Ende: uint16_t ta8; uint8_t pegel; uint8_t stell; uint32_t stell_sfz;   (stell = 1: NG_TA, NG_PEGEL,
 *                           NG_STELL_AB für UL stell_sfz schreiben; ta bleibt wie bisher der gerundete ganze Wert für den
 *                           alten Weg über TIMING_ADVANCE, den die Andockschicht mit fein = 1 nicht mehr schreibt)
 *                           uint8_t sond;                       (UE_TON.sond in diesem Lauf setzen)
 *                           uint8_t g_gilt, gruppe;             (NG_UE_ID[24], [23:20])
 *                           uint8_t mitteln; uint8_t hg_neu;    (NG_KTX_CFG[0]; einmal NG_KTX_ST.hg_neu)
 *                           int16_t lo_schritt_hz;              (einmaliger Schritt für die LO-Nachstimmung, RF3)
 * ngm_bs_cfg bekommt am Ende: uint8_t fein; uint8_t ul_snr_soll; uint8_t sond_periode; uint8_t gruppen; uint8_t ktx_bs;
 *                           int8_t mitteln_ein_db, mitteln_aus_db; uint8_t delta_max;
 *                           (fein 1 = Regeln RZ/RP/RF dieser Naht; ul_snr_soll in dB, 0 = keine Leistungsregelung;
 *                            sond_periode 0 = keine Sondierung; gruppen 1 = Format G benutzen; delta_max in dB, 0 = 3)
 * ngm_ue_cfg bekommt am Ende: uint8_t fein; int8_t mitteln_ein_db, mitteln_aus_db;
 * ngm_sw_paket bekommt am Ende: uint8_t sfz_gilt; uint32_t k_bs;   (K_BS dieses Unterrahmens aus dem Systemblock, Naht §2.4)
 * ngm_bs_stat / ngm_ue_stat am Ende (uint64_t): ta_befehle8, tpc_schritte, pegel_elemente, freq_befehle, gw_gesendet,
 *   sond_erwartet, sond_gehoert, sond_stumm, hg_neu_befehle  /  gw_treffer, stell_geschrieben, sond_gesendet, sond_ohne_sb */

/* FN/sw/phy_pl.h, pl_common.c (C4.13) */
#define HNAP_RXQ_TYPE_SOND 9u
int      pl_c4_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[9] und VERSION >= 6.0 */
const uint16_t *pl_symtab_ng5(void);
uint32_t pl_ng_ktx_cfg_wert(int mitteln, int ktx_bs, int pu_mitte, unsigned sh_max, unsigned tau_sprung);
void     pl_write_ng_mittel(pl_dev *dev, uint64_t maske);
void     pl_ktx_waehlen(pl_dev *dev, unsigned idx);               /* NG_KTX_ST.idx */
void     pl_ktx_hg_neu(pl_dev *dev, unsigned idx);
void     pl_ktx_loeschen_idx(pl_dev *dev, unsigned idx);
void     pl_ktx_alle_loeschen(pl_dev *dev);
uint32_t pl_stell_ab_wert(unsigned frame, unsigned sf);           /* [31] scharf gesetzt */
void     pl_write_stell(pl_dev *dev, unsigned ta8, unsigned pegel, unsigned frame, unsigned sf);   /* NG_TA, NG_PEGEL, dann NG_STELL_AB */
void     pl_write_rx_sond(pl_dev *dev, unsigned p, int valid, unsigned nutzer);
typedef struct { unsigned nutzer; int verloren; } pl_sond;
int      pl_pkt_sond(const pl_pkt *p, pl_sond *s);                /* 1 = Paket Typ 9 zerlegt */
uint32_t pl_ue_ton_wert_c4(int sr, int sr_t1, unsigned qart, unsigned srton, int sond);
uint32_t pl_ng_ue_id_wert_c4(unsigned ek, int associated, int bc, int sb_lesen, int g_gilt, unsigned gruppe);
```

- **Start:** `pl_c4_bitstrom` = 0 → Betrieb wie C3 (`pl_cfg.c4` = 0, `symtab_ng4`, kein Schreibzugriff auf die neuen Register). Sonst vor `CTRL`: `NG_KTX_ST.alle`, `NG_KTX_CFG`, BS `NG_MITTEL` = 0, `symtab_ng5` (nur mit Sondierung, sonst `symtab_ng4`). Nach dem Gegenlesen (§17 B10): `u_stell` hängt wie die Register nur am `rst` des Kerns, nicht an `CTRL.rst_*` – Ist-Zeitvorhalt und Ist-Dämpfung überleben einen Neustart der Software. Das UE setzt sie deshalb beim Start ausdrücklich auf 0: `pl_write_stell(dev, 0, 0, frame, sf)` mit einem schon erreichten Stellzeitpunkt (sofort fällig; wirksam an der ersten sendefreien Symbolgrenze nach dem Start der Zeitbasis). Nach dem Rücksetzen der Zeitbasis beim Start (`CTRL.rst_tb`, C0) ist das (frame 0, sf 0). Im Betrieb nimmt die Andockschicht den 16-bit-Rahmen für `NG_STELL_AB` aus W1.frame der Pakete: `TB_TX` und `SCHED_SNAP` tragen nur frame[11:0] (ARCH §8.2), damit ließe sich kein Stellzeitpunkt bilden, der mit `tx_frame` [15:0] verglichen wird.
- **BS je Lauf:** RXQ leeren – dazu **Typ 9 → `ngm_bs_sondierung`** –, `ngm_bs_tick`; dann `plan.ktx_clr`/`plan.hg_neu` (je gesetztem Bit ein Befehl), `NG_MITTEL` bei Änderung, `RX_SOND<p>` aus `plan.sond_*`, danach wie bisher bis `COMMIT[p]`.
- **UE je Lauf:** wie C3; nach `ngm_ue_register`: `NG_UE_ID` (mit Gruppe), `UE_TON` (mit `sond`), bei `stell`: `pl_write_stell`, `NG_KTX_CFG.mitteln` bei Änderung, `hg_neu` einmal. Der Rahmenregler meldet AGC-Schritte an die MAC (`hg_neu`) und nimmt `lo_schritt_hz` als einmaligen Zuschlag zur nächsten LO-Nachstimmung. Nach dem Gegenlesen: (a) `stell` kommt von der MAC im Lauf nach dem Steuerbereich von DL n + 2 (§2.6, §17 B11). (b) `UE_TON.sond` liegt im selben Byte wie `sr` (beide rwhc), und nach C2-Naht §9 darf je Anforderung genau ein Schreibzugriff `sr` = 1 tragen (`sr` der MAC ist ein Pegel, die Andockschicht schreibt nur bei Änderung des Werts). Ein Schreibzugriff, den allein `sond` auslöst, trägt deshalb als `sr` den Stand des PL aus `pl_read_ue_ton` (noch offen 1, schon aufgenommen 0), nicht den Pegel der MAC – sonst sendete das UE mit jeder Sondierung bei stehender Anforderung einen zweiten SR-Ton (§17 B20).
- **Musterbetrieb** (`hnap_ng --muster …`), neue Optionen: UE `--ta8 N` (Zeitvorhalt in Achteln über `NG_TA`/`NG_STELL_AB`; `--ta N` bleibt), UE `--pegel P` (Dämpfung in 0,25 dB), beide `--mitteln 0|1`, `--sh-max N`, `--tau-sprung N`, BS `--ktx-bs`, `--pu-mitte`, UE `--sond P[,V]` mit BS `--sond P[,V]` (BS erwartet Nutzer 0), UE `--gruppe g,i` mit BS `--gruppe g` (die BS sendet je Unterrahmen ein Wort Format G mit einem Zählmuster; das UE zählt Treffer und wendet nichts an). Mit der MAC: `--fein`, `--ul-snr-soll N`, `--sond-periode P`, `--gruppen`, `--mitteln auto|0|1`, `--delta-max N`.

## 10. Regeln der MAC (C4.11; was BS und UE übereinstimmend tun)

**Zeitlage (ngm_regel, Plan §4, PE:155-158)**
- **RZ1 Messung:** τ8 aus W3 jedes UL-Pakets mit richtiger Prüfsumme und aus jedem Paket Typ 9 mit Signal (RS4); Filter mit Gewicht 1/4, Soll `NGM_TAU_SOLL` = −4/8.
- **RZ2 Befehl:** bei |Mittel − Soll| > 2/8 und mindestens `NGM_REGEL_MIN_N` Messungen seit dem letzten Befehl: Schritt s = round(Mittel − Soll) in Achteln (positiv = das UE sendet früher, wie heute +8). Weg: Nachführungs-Element (± 127); für ein UE ohne DL-Block und ohne UL-Wort im Plan Format G (−4 … +3, größere Fehler in mehreren Schritten).
- **RZ3 Gültigkeit:** der Befehl aus DL n gilt ab UL n + 2 (§2.6); die BS verschiebt ihr Mittel um −s und verwirft Messungen bis einschließlich UL n + 2 (`ngm_regel_wirksam`). Solange das Element unquittiert in der Schlange steht, gilt `ngm_regel_warten` wie heute.
- **RZ4 UE:** ta8 ← begrenzt(ta8 + s, 0, 8·`NGM_TA_MAX`); `ngm_ue_regs.ta8`, `stell` = 1, `stell_sfz` = UL n + 2 – **`stell` = 1 erst im Lauf nach dem Steuerbereich von DL n + 2** (§2.6, Gegenlesen §17 B11: die MAC hält den Befehl zwei Läufe und summiert, was im selben Lauf fällig wird; `ta8` und `pegel` sind Absolutwerte). Bei der Anmeldung: ta8 = TA9 der Antwort, `stell_sfz` = der nächste UL-Unterrahmen, `stell` sofort.
- **RZ5 Grobe Sprünge:** |Mittel − Soll| > 12/8 nach einer einzelnen Messung (Sprung der Epoche des UE um einen Abtastwert) → sofortiger Befehl ohne `NGM_REGEL_MIN_N` **(F)**.

**Leistung (PE:159; §0 Nr. 7)**
- **RP1 Messung:** UL-SNR je Paket Typ 4 (auch mit falscher Prüfsumme, wenn über `NGM_SIGNAL_MIN_DB`) und Typ 9; Filter 1/4 in dB; Soll `ul_snr_soll` (Vorgabe am Gerät 26 dB **(F)**: 2,6 dB über der 1-%-Schwelle der Stufe 14 von 23,43 dB, `leiter.txt:18`; darüber sättigt die Messung, §0 Nr. 7).
- **RP2 Feld F:** in jedem UL-Wort: Fehler e = Soll − Mittel; e ≥ +3 → +3 dB, e ≥ +1 → +1 dB, e ≤ −1 → −1 dB, sonst 0 (Kodes 3, 2, 0, 1; `ngm_typen.h` `ngm_sw.f`). Je Wort ein Schritt; das Mittel wird um den Schritt verschoben, Messungen gelten wieder ab UL n + 3.
- **RP3 Element und Format G:** |e| > 6 dB → Feld Leistung des Nachführungs-Elements (0,5 dB, ± 16 dB). UE ohne UL-Zuteilung: Format G nach einer Sondierung.
- **RP4 UE:** Dämpfung d4 (Viertel-dB) ← begrenzt(d4 − 4·Schritt_dB, 0, 127); `ngm_ue_regs.pegel`, Stellzeitpunkt wie RZ4; danach `hg_neu` an der BS für diesen Nutzer (die BS setzt es selbst beim Schritt, RM4). Steht d4 am Anschlag 0, bleibt ein Befehl „lauter“ ohne Wirkung – die BS merkt es an der Messung.
- **RP5 Anfang:** Feld Leistung der Anmeldeantwort = `ngm_anfang_daempfung(SNR der Anfrage, Soll)` = begrenzt(round(SNR − Soll), 0, 31) dB. Die grobe Sendeleistung (AD9361) stellt wie bisher die offene Schleife der Andockschicht aus dem Systemblock (C3-Naht §12); im Betrieb verstellt sie sie nur in Rahmen ohne eigene Sendung und gleicht den Schritt in d4 aus **(F)**. Nach der Entscheidung zu O13 (§17.4): im Regelbetrieb hält die Andockschicht d4 so in 0 … 48 (0 … −12 dB) – die Grenze 127 in RP4 und die 0 … 31 dB der Anmeldeantwort sind der Bereich von Register und Feld, nicht der Arbeitsbereich.

**Frequenz (PE:160; §0 Nr. 4)**
- **RF1 Messung:** UL-Ablage (W2) je Paket Typ 4 mit richtiger Prüfsumme; Filter 1/8 (Einzelwerte streuen −49 … +70 Hz bei 33 dB, LP1 d).
- **RF2 Befehl:** |Mittel| > 30 Hz über mindestens 16 Messungen → Feld Frequenz des Nachführungs-Elements = −round(Mittel) (± 512 Hz).
- **RF3 UE:** `lo_schritt_hz` an die Andockschicht; sie gibt den Schritt mit der nächsten LO-Nachstimmung auf den UL-LO. Kein Stellzeitpunkt (die Nachstimmung läuft im Funkfaden); die BS verwirft danach 16 Unterrahmen lang die Messungen.

**Kontext und Mittelung**
- **RM1 Schalten (BS je Nutzer, UE für sich):** Mittelung ein, wenn das gefilterte SNR der Verbindung unter `mitteln_ein_db` liegt und die Streuung klein ist (Kode ≤ 1 der Kanalgüte: Spanne der letzten 8 Werte unter 2 dB, Kopf von `ngm_se.c`); aus über `mitteln_aus_db` oder bei Streuung ≥ 2. Vorgaben +8 / +10 dB **(F, C4.2 Teil C setzt sie)**. Beim Einschalten kein Befehl nötig (m steht dann auf 1, §3.3).
- **RM2 Neuer Nutzer (BS):** mit der Annahme einer Anfrage `ktx_clr` für seinen Index; ebenso beim Entfernen.
- **RM3 Pause (BS):** bekommt ein Nutzer eine UL-Zuteilung und liegt sein letzter UL-Schlitz mehr als `NGM_HG_ALT_SF` = 8 Unterrahmen zurück, vorher `hg_neu` **(F)**.
- **RM4 Schritte:** `hg_neu` für den Nutzer mit jedem Leistungsbefehl (BS, zum Stellzeitpunkt); am UE mit jedem AGC-Schritt. Kein `hg_neu` bei Stellschritten der Zeitlage bis 2/8 (§3.4).
- **RM5** `ktx_bs`, `pu_mitte`, `sh_max`, `tau_sprung` setzt die Andockschicht beim Start aus ihren Optionen; die MAC ändert sie nicht.

**Sondierung (PE:108, 161)**
- **RS1 Plan (BS):** jeder angemeldete Nutzer mit Index u bekommt mit seinem ersten Konfigurations-Element Periode P = `sond_periode` (Vorgabe 64) und Versatz V = u mod P. Mit P = 64 hat jeder der 64 Nutzer seinen eigenen Unterrahmen; bei kleinerem P vergibt die BS nur an die ersten P Nutzer **(F)**. **Wann das Element kommt (Gegenlesen §17 B19):** mit Tönen sendet die BS das Konfigurations-Element heute nur beim Wechsel der Quittungsart und füllt nur Quittungsart und SR-Ton, alle anderen Felder 0 (`ngm_bs.c:643-651, 1227-1233`; C2-Naht §10 H10) – ein Nutzer, dessen Art nie wechselt, bekäme nie einen Plan. Deshalb: mit `sond_periode` ≠ 0 oder `gruppen` = 1 sendet die BS jedem Nutzer nach seinem ersten richtigen UL-Paket ein Konfigurations-Element mit der geltenden Quittungsart und dem geltenden SR-Ton, und **jedes** Konfigurations-Element – auch das des Wechsels H10 – trägt P, V, Gruppe, Platz und `g_gilt` des Nutzers: das Element gilt mit allen Feldern (§2.4), eines mit Nullen nähme dem UE Plan und Gruppe wieder. Die Sperre aus H10 (kein weiterer DL-Block bis zwei Unterrahmen nach der Quittung) braucht ein Element ohne Wechsel der Art nicht – die Quittungsart ist dann nicht zweideutig; ob C4.11 sie trotzdem einheitlich anwendet, entscheidet das Paket und meldet es.
- **RS2 UE:** sondiert in UL m, wenn `ngm_sond_faellig(K_BS(m), P, V)` und ein gültiger Systemblock vorliegt; setzt dazu im Lauf nach dem Steuerbereich von DL m `sond`. Unbedingt, auch mit eigenem Verkehr (§0 Nr. 9).
- **RS3 Planer (BS):** erwartet die Sondierung des Nutzers in UL K (`plan.sond_*` → `RX_SOND`) und gibt ihm in DL K + 1 kein Steuerwort (Klasse KS, Plan §1.2 Regel b); der Halbduplex-Prüfer von `mac_sim` kennt die Klasse.
- **RS4 Auswertung (BS):** Paket Typ 9 mit SNR ≥ `NGM_SIGNAL_MIN_DB` (−6 dB) und `verloren` = 0 = „gehört“: Lebenszeichen (`zuletzt_gehoert`), Messungen für RZ1, RP1. Sonst „stumm“ (Zähler). Die Frequenz der Sondierung (Hälftenschätzung) geht nicht in RF1.
- **RS5 Ruhende UE:** die Abmeldung nach `NGM_INAKTIV_SF` = 200 Unterrahmen ohne Lebenszeichen bleibt; mit P = 64 sind das drei verpasste Sondierungen (PE:161). **Die Abfrage reihum aus C2-Naht §10 H13 bleibt (Gegenlesen §17 S2):** H13 hält sie ausdrücklich als Quelle des Rauschbezugs der Tonerkennung („ohne eine UL-Referenz mit Signal erkennt `ng_ton_det` nichts“), und die Sondierung geht nach §2.2 **(F)** nicht in den Rauschring. Soll die Sondierung die Abfrage ruhender UE ersetzen (§14 (f): „bleibt ohne Abfrage angemeldet“), muss sie den Rauschring speisen wie die Referenz der Anfrage (C3-Naht §18.1, C3.4 F6) – das ist eine Entscheidung, keine Berichtigung (§17).

**Gruppenbefehl (PE:78)**
- **RG1 Vergabe:** Gruppe und Platz aus dem Nutzerindex (§2.3), mitgeteilt im Konfigurations-Element (`g_gilt` = 1).
- **RG2 Wann:** nach der Auswertung einer Sondierung, wenn für mindestens einen Nutzer der Gruppe RZ2 oder RP2 einen Schritt verlangt und er im nächsten Plan weder UL-Wort noch DL-Block bekommt. Bündelung: die höchste, die ein Mitglied mit Befehl braucht (`ngm_al_bedarf_kode` mit seinem SNR und der Klasse K0).
- **RG3 Einmal je Messung:** je Nutzer höchstens ein Gruppenbefehl zwischen zwei eigenen Messungen (das Wort wird nicht quittiert); das Mittel wird wie in RZ3/RP2 verschoben.
- **RG4 UE:** wendet tpc und ta seines Platzes aus jedem Treffer mit Kennungsart 3 an, Stellzeitpunkt UL n + 2. Ein Wort Format G ändert weder HARQ-Kenntnis noch Zuteilung.
- **RG5 Planer:** ein Wort Format G belegt einen der höchstens drei Wortplätze des Unterrahmens und kommt nach Wiederholungen, Anmeldeantwort und Steuerelementen.

**Äußere Schleife (geerbt, §0 Nr. 12)**
- **RD1** `NGM_DELTA_MAX` wird `ngm_bs_cfg.delta_max` (0 = 3 dB wie bisher). Der Messlauf Teil 17 von `mac_sim` bekommt die Werte 3 / 6 / 10 dB auf der Strecke S4 (Bericht c3.13: dort 6,0 % Erstfehler bei Ziel 10 %, der Planer höchstens bei 71,6 % der festen Stufe 8).

## 11. Fläche (S; Ausgang ist die Zeile „nach C3“ des Plans §2.2: 30 231 … 30 898 LUT, 73 Kacheln, 48 DSP)

| Teil | LUT | Rechenweg |
|---|---:|---|
| `ng_ctx_ram` | 150 | §3.5 (Plan: 150) |
| `ng_ref_est` | 90 | Zähler m 20, Wächter 25, PUS 45 |
| `ng_rx_slot` | 30 | Zweig „nur Referenz“, Durchreichen |
| `ng_rx_ctl` | 60 | Ereignis Typ 14, `lat_sond`, KS, `sj_idx` |
| `ng_sw_rx` | 45 | Vergleich mit der Gruppenkennung 20, Paket Typ 9 25 |
| Sender Typ 14 | 50 | §5.1 |
| `ng_txlp` | 48 | §5.2 (Plan: 40) |
| `ng_stell` | 60 | §5.3 |
| `ng_top` | 10 | §5.4 (Plan: 10) |
| `ng_axil_regs` | 212 | 7 Worte × 19 + 2 Zähler × 32 (Rechenregel Plan §2.1 Nr. 10) + 15 für die neuen Felder (Plan: 80) |
| `ng_rx_chain` | 20 | Weichen (die Register `kx_*` gehen in `ng_ctx_ram` auf) |
| **Summe** | **775** | mit dem Faktor 1,365 (um den C1 unterschätzt wurde, Plan §2.2): **1 058** |

- **Nach C4 ohne NCO: 31 006 … 31 956 LUT = 58,3 … 60,1 %** (53 200 LUT; L). Die 60-%-Schwelle liegt bei 31 920: die untere Schätzung hat 914 LUT Abstand, die obere liegt 36 darüber. Der Plan rechnet +630 (darin der NCO mit 230) und kommt auf 30 861 … 31 528 = 58,0 … 59,3 %; ohne NCO zählt er 400, diese Naht 775 – der Unterschied sind die Register nach der Rechenregel (212 statt 80), die Ergänzungen in `ng_ref_est`, `ng_rx_ctl`, `ng_rx_slot` und `ng_stell`.
- **Mit NCO:** + 230 … 314 → 31 236 … 32 270 LUT = 58,7 … 60,7 %.
- **Sparliste, falls der Bau C3.23 an der oberen Schätzung landet (S):** `NG_MITTEL` als ein Bit im Kontextspeicher statt zweier Register (−38), `CNT_KTX_NEU` (−32), Tafel der Verstärkung mit 24 Worten und Schieben um 6 dB statt 128 Worten (−20; Fehler dann bis 0,10 dB bei −31,75 dB, L: 5 × 0,0206 dB).
- **Blockspeicher:** + 2 RAMB36 → 66 RAMB36 + 18 RAMB18 = **75 Kacheln = 53,6 %** (Plan: 75,5 mit dem RAMB18 des NCO). **DSP: 48** (die Verstärkung benutzt den DSP von `ng_txlp`; Plan: 49 mit NCO).
- **Zeitreserve:** nicht vorhersagbar. Neue Wege, die zu beachten sind: Leseadresse des Kontextspeichers (aus Registern bilden, SA:191), Vergleich der Sendezeitlinie in `ng_stell` (19 bit, registriert), die Tafel der Verstärkung vor dem B-Eingang des DSP (Operandenregister wie bei den Koeffizienten).

## 12. Prüfvektoren und Rechenbeispiele (L: gerechnet mit `tbv_fest.block_bits`, `kodiere_ring`, `ring_bytes`; als Gegenprobe kam der erste Vektor der C3-Naht §15 Nr. 1 – n = `0x8A153`, Kennung `0x1234`, Block `0x8A153FF4C`, Ring `a9 52 de f8 …` – wieder heraus)

1. **Format G, Ring 108 bit (14 Byte):**
   - ohne Befehl, Gruppe 0: n = `0x42108`, Kennung `0xFFF0` → CRC16 = `0x681F`, block = `0x4210897EF`, Ring `77 82 5f 26 f7 09 ae 9c 62 8e 2c 65 89 0f`
   - Plätze (tpc, ta) = (2, −2), (1, 0), (3, +3), (0, −4), Gruppe 3: n = `0xB2364`, Kennung `0xFFF3` → CRC16 = `0x8F66`, block = `0xB23647095`, Ring `4e 87 61 ca 72 2c 04 f9 fe 50 18 1e 68 01`
   - dasselbe für Gruppe 13: Kennung `0xFFFD` → block = `0xB2364709B`, Ring `4e 86 65 ce 72 24 74 b9 3e d0 18 1b 6c 09`
2. **Konfigurations-Element:** Quittungsart 1, SR-Periode 0, SR-Ton 8, Sondierperiode 64, Versatz 5, Gruppe 3, Platz 2, g_gilt 1 → `0x44400539`, Bytes `44 40 05 39` (L, nach `ngm_se_konfig_packen` mit Bit 0 gesetzt).
3. **Nachführungs-Element:** TA −3, Leistung +2 (= +1 dB), Frequenz −45 Hz → Bytes `fd 0b d3` (L, nach `ngm_se_nachf_packen`). **Anmeldeantwort** mit Kennung `0xABCDEF`, EK `0x1234`, TA9 119, Leistung 6 dB, SR-Ton 8, Quittungsart 2 → `ab cd ef 12 34 3b 98 88` (L, nach `ngm_se_anmeld_packen`).
4. **Register:** `NG_TA` = 119 (`0x0077`): ganzer Teil 14, Bruchteil 7; `NG_STELL_AB` für frame `0x1234`, sf 5, scharf = `0x800091A5`; `NG_KTX_CFG` Betrieb UE mit Mittelung, Wächter 4 = `0x0000_0421`, BS mit Kontext und `pu_mitte` = `0x0000_0426`; `RX_SOND` Parität 1 erwartet Nutzer 5 = `0x0000_8500`; `UE_TON` mit sond, SR-Ton 8, Art F, sr_t1 = `0x0000_0826`; `NG_UE_ID` mit ek `0x1234`, associated, sb_lesen, Gruppe 3 gültig = `0x0135_1234`; `FEATURES` `0x79B`.
5. **Paket Typ 9:** W0 = `0xA7900000`; Nutzer 5, gültig: W5 = `0x0005_0000`; Fenster verloren: W5 = `0x0005_0010`.
6. **Stellzeitpunkt:** Element in DL-Unterrahmen K = 1000 quittiert → gilt ab UL 1002; `NG_STELL_AB` = frame 125, sf 2 = `0x800003EA`; die BS misst wieder ab UL 1003.
7. **Sondierplan:** P = 64, Nutzer 5 → V = 5; K_BS = 8·rahmen + sf: fällig bei rahmen 0 sf 5, rahmen 8 sf 5, …; beim Umlauf der Rahmennummer (255 → 0) bleibt der Abstand 64 (2048 = 32 · 64).
8. **Verstärkung:** p = 4 (−1 dB): G = 29205; y = 20000 → out = rshr(20000 · 29205, 15) = 17825 (L); p = 0: out = y.
9. **Kontext:** Zählerfolge (n − m) über 12 Schlitze mit Mittelung, `hg_neu` nach dem 5. Schlitz: 1-1, 2-2, 3-3, 4-4, 5-5, 6-1, 7-2, …; Sprung um +8 Achtel im 7. Schlitz mit `tau_sprung` = 4: dort m_e = 0, danach m = 1 (Sollfolgen für C4.1, Prüfpunkt K3).
10. **Tonschwelle mit PUS (L, c = M·(P^(−1/M) − 1)):** für P_FA 10⁻³ braucht der Ring aus 8 Referenzen mit je 22 Zellen (M = 176) c = 7,045, mit je 16 Zellen (M = 128) 7,098 – 0,03 dB mehr; mit `NG_TON.c16` = 128 (c = 8,0) ist P_FA 4,0·10⁻⁴ bzw. 4,3·10⁻⁴. Dagegen steht der Gewinn von rund 0,7 dB (Bericht c3.25, `ton_c3_probe.txt` Teil U: +0,66 … +0,74 dB).

## 13. Was diese Naht von den Modellen erwartet

- **C4.1 `N/sim/schlitz_fest.py` (Erweiterung, Vorgabe bytegleich), `nachfuehrung_fest.py`, `nachfuehrung_fest_messung.py` (neu).**
  - *SF:* (1) Konstante `UNGERADE_AUSSEN_I` (16 ungerade Träger mit |k| ≥ 7); in `empfange` nach R5 die Ergebnisfelder `PUA`, `PUS` (§3.3) – sie gehen in nichts ein. (2) `Kontext(B, getrennt=False)`: mit `getrennt=True` zusätzlich `m` und `tau` (Nullen), sonst `m` = `tau` = None; `FELDER` bleibt, `kopie()` nimmt beide mit. (3) `empfange`, `empfange_steuer`, `empfange_block` bekommen am Ende das Schlüsselwort `tau_sprung=0`; der Kontextfilter rechnet nach §3.3 mit m = `ktx.m` (bei None: `ktx.n`, Wächter aus); neue Ergebnisfelder `km`, `sprung`, `sh_k`; Kontext aus mit m′, tau′ nur bei getrenntem Kontext. (4) Kopfkommentar „C4“. Mit einem Kontext ohne m ist jedes bisherige Ergebnisfeld und der Kontext aus bitgleich zum Stand vorher (Prüfpunkt K2).
  - *`nachfuehrung_fest.py`:* Ablauf über Unterrahmen als Rechenvorschrift, wer wann welchen Kontext liest und schreibt. `kontext(B)`; `hg_neu(ktx, wahl=None)`; `loeschen(ktx, wahl=None)`; `ue_folge(rng, B, es, T, plan, kanal, schalter, ereignisse=None)` – je Unterrahmen der Steuerbereich (Form 1, ein T3-Wort der gewählten Bündelung und Klasse) und die Datenschlitze aus `plan[t]` (Form 0, gewählte Stufe), alle auf einem Kontext, Sender und Dekoder wie `steuer_messung.punkt_c3sw` und `punkt_stufe0`; `bs_folge(rng, B, es, T, abstand, kanal, schalter, ereignisse=None)` – ein Nutzer, ein UL-Schlitz alle `abstand` Unterrahmen, mit und ohne Kontext. `kanal`: Ablage, Versatz, Schwund 0/30/90 Hz mit durchlaufender Phase über die Unterrahmen (Konstanten `steuer.SCHWUND`, nur gelesen), Buckel (`ton_fest.rausch_buckel`, nur gelesen). `schalter`: `mitteln`, `sh_max`, `tau_sprung`, Stufe, Klasse, Bündelung. `ereignisse[t]`: Versatz in Achteln oder ganzen Abtastwerten, Pegelschritt, Frequenzschritt, `hg_neu`, Umschalten von `mitteln`. Rückgabe je Unterrahmen: Wortfehler, Blockfehler je Schlitz, τ8, Δθ, verloren, sprung, n, m. `--selbsttest` (ein Prozess, unter 60 s, Exit 0 nur bei Erfolg) mit den Prüfpunkten K2–K7; `--tabelle`.
  - *`nachfuehrung_fest_messung.py`:* Teile A (Daten am ruhenden Kanal: Stufen 0, 2, 5, 10, 14, Mittelung aus/ein, `sh_max` 1/2/3; Bezug SFT Teil A/B), B (Steuerworte T3 AL1/AL2/AL3 je Klasse und Systemblock mit Mittelung der SREF: Kontext nur aus der SREF und mit vier Datenschlitzen je Unterrahmen; Bezug SC3 Teil 3), C (Schwund 30/90 Hz: Stufen 0, 5, 10 und AL3, Mittelung aus/ein, `sh_max` 1/2 → Schwellen für RM1), D (BS: Abstand 1, 2, 4, 8, 64 Unterrahmen, `ktx_bs` und Mittelung; Erwartung für den Kontext allein 0,60 dB an Stufe 0, NF:6 Spalten A und f), E (Störungen: Zeitschritt 1/8, 2/8, 8/8; Pegelschritt 1 und 3 dB; Frequenzschritt 30 und 100 Hz – je mit und ohne `hg_neu` bzw. Wächter), F (PUS: weißes Rauschen und Buckel), G (Wächter: Fehlauslösungen gegen Es/N0 für `tau_sprung` 3, 4, 6). `--probe` (ein Prozess, unter 60 s, je Teil ein Punkt) → `ergebnis/nachfuehrung_fest_probe.txt`; der volle Lauf ist C4.2.
  - *Prüfpunkte C4.1:* **K1** `py_compile` der drei Dateien. **K2** Arbeitskopie gegen das Original (beide als Module geladen): Formen 0 … 3, Mittelung 0/1, Kontextstände n = 0, 1, 5, 15, alle gemeinsamen Ergebnisfelder und der Kontext aus gleich; `--tabelle` zeichengleich; `--selbsttest` der Arbeitskopie besteht (dauert er über 60 s, geht er an C4.2). **K3** Zähler: die Sollfolgen aus §12 Nr. 9; mit `mitteln` = 0 bleibt m = 1; nach „verloren“ m = 0. **K4** PUS: weißes Rauschen, mindestens 2 000 Referenzen: Mittel(PUS)/Mittel(PU) = 1 ± 0,02; mit dem Buckel 1/1,24 ± 0,03. **K5** Daten: Stufe 0 bei −1,5 dB, ruhender Kanal, D0 in jedem Unterrahmen, 14 Unterrahmen, gezählt ab dem 9., mindestens 600 Blöcke je Fall: Blockfehler mit Mittelung höchstens ein Drittel derer ohne (Bezug `nachfuehrung.tsv`: 7,07 % gegen 0,56 %). **K6** Steuerwort: AL3 bei −2,0 dB, Klasse K0, Kontext nur aus der SREF, mindestens 2 000 Worte je Fall auf denselben Strömen: Wortfehler mit Mittelung kleiner als ohne (Bezug SC3: 2 781 von 120 000 ohne). **K7** Wächter: Sprung um +8 Achtel wird bei 0 dB in mindestens 99 % der Verbindungen im selben Schlitz erkannt; ohne Sprung bei −2 dB höchstens 1 % der Schlitze (Zielwert; wird er verfehlt, melden – die Vorgabe `tau_sprung` ändert dann C4.2). **K8** jeder Aufruf ein Prozess unter 60 s.
- **C4.2 (Bauspur):** Teil 1 – voller Lauf der Teile A–G → `ergebnis/nachfuehrung_fest.txt`, `.tsv`; Ergebnis: Vorgaben `mitteln_ein_db`/`mitteln_aus_db`, `sh_max`, `tau_sprung`, ob `ktx_bs` Vorgabe wird, ob RM4 so bleibt. Ändert die Messung eine Rechenregel aus §3.3, zieht diese Naht nach, bevor C4.7 abschließt. Teil 2 (nach C4.4) – Töne mit PUS: `ton_messung.py`, neuer Teil.
- **C4.3:** `FN/tools/gen_symtab_ng5.py` (mit `--pruefe`, `--tabelle`), `N/rtl/gen/pegel_rom.py` (Tafel und `verstaerke`, mit `--pruefe`, `--selbsttest`: G[0] = 32768, Σ G = 1 125 932, die Werte aus §5.2, das Beispiel §12 Nr. 8).
- **C4.4:** `steuer.py` und `steuer_fest.py`: Kennung der Gruppe in Blindsuche und Annahme (`empfang_t3(…, gruppe=None)`: Kennungsart 3, kein Satz); Format G (packen, entpacken) als Vorbild für `ngm_gw_*`; Vektoren für `N/tb/sw_rx` und `mac_sim` (§12 Nr. 1). `ton_fest.py`/`ton_messung.py`: der Rauschring nimmt wahlweise PUS (Schalter, Vorgabe aus = bytegleich), Messteil „mit Buckel, PU gegen PUS“: Rauschbezug, verpasste Töne an der Schwelle, Fehlalarm je Platz.
- **C4.5:** `rahmen_fest.py`, `rahmen_fest_rx.py`: Tafel `symtab_ng5`; UE-Sendestrom mit Typ 14, Verstärkung (ganzzahlig nach `pegel_rom.verstaerke`), Stellzeitpunkt für den ganzen Teil des Zeitvorhalts (der Bruchteil liegt außerhalb von `ng_core` und damit außerhalb des Modells); BS-Empfang mit Paket Typ 9, Kontext je Nutzer mit m und tau, `NG_MITTEL`, Befehlen, PUS im Rauschring; UE-Empfang mit Klasse KS, Kennungsart 3, Mittelung; mit allen Schaltern aus bleiben die Belege von C3 gleich. `schlitz_vektoren.py`: Satz `vek_c4` (Kontext mit m und tau, Wächter, `pus`, „nur Referenz“).
- **Nach dem Gegenlesen (§17) für die Modelle:**
  - *C4.1:* die Rechenvorschrift §3.3, §12 Nr. 9 und die Prüfpunkte K1–K8 sind unverändert. Neu zu beachten in `nachfuehrung_fest.py` nur, soweit es die Fälle abbildet: (a) ein gestörter Schlitz (Fenster, Rückstau) gibt n′ = 0 **und m′ = 0** (§1 Nr. 6, §3.5 Regel 4); (b) `NG_KTX` schreiben während eines laufenden Schlitzes derselben Verbindung: der Schlitz schreibt seine Skalare nicht, und mit seinem Ende wird m = 0 (§3.5 Zeile `kout_*`, §3.6); (c) ein Schlitz „ohne Kontext“ (`a_ohne`) schreibt nichts, auch hg nicht.
  - *C4.3:* alle Zahlen sind nachgerechnet und bleiben (G[0] 32768, G[1] 31838, G[4] 29205, G[24] 16423, G[127] 847, Σ G 1 125 932, Beispiel §12 Nr. 8 = 17825; `symtab_ng4` hat an UL 32 und UL-SF0 32 `0x000`, neu `0xE0C`). Berichtigt ist nur der Wortlaut in §5.2: 0,0045 dB ist die größte Abweichung eines Tafelwerts von seinem Sollpegel, ein einzelner Schritt weicht bis 0,0090 dB von 0,25 dB ab.
  - *C4.5:* `rahmen_fest`/`rahmen_fest_rx` bilden zusätzlich ab: `ue_sond_akt` bis zum Latch-Punkt mit `lat_last` (§5.1); die Übernahme der Stellwerte nach §5.3 (3) mit der Lückenregel für `tx_idle` (mindestens 5 ungesendete Symbole) und dem Schreiben im Lauf von DL n + 2 (§2.6); am Kontext die Regeln 3 bis 5 aus §3.5 (Befehl gegen wartenden und laufenden Auftrag, m ← 0).

## 14. Prüfpunkte am Gerät – Luftprobe 5 (C4.18; Plan §5 Zeile C4)

Aufbau wie LP3; erst Musterbetrieb, dann MAC. Bitstrom C4 an beiden Geräten.
- **(a) Zeitlage in Achteln (Musterbetrieb, UL):** UE `--ta8 N` als Treppe über 16 Achtel um den Arbeitspunkt (LP1: `--ta 14` gab τ +3,1/8, `--ta 15` −4,9/8): τ an der BS je Stufe, Soll −1 Achtel je Schritt ohne Lücke am Übergang des ganzen Teils; `CNT_AFIFO_ERR`, `CNT_TX_SAT` stehen. Mit MAC: τ-Sekundenmittel an der BS über 10 min in Soll ± 2/8 (LP2: −7,6 … −2,3), Zahl der Stellbefehle; 8 Neuanmeldungen: Zeitlage danach am Soll.
- **(b) Leistung:** UE `--pegel P` als Treppe 0 … 48 (0 … −12 dB): UL-SNR je Stufe, Soll −0,25 dB je Schritt, solange das SNR unter rund 26 dB liegt. Mit MAC und `--ul-snr-soll 26`: TX1 des UE −10 / −20 / −30 dB – das UL-SNR bleibt am Soll ± 1 dB, solange Dämpfung übrig ist; Durchsatz der Stufe 14 und `CNT_TX_SAT` gegen eine Rücknahme um 1 und 2 dB (Plan §6).
- **(c) Gewinn der Mittelung im DL:** Dämpfungsreihe der BS wie Luftprobe 1 (b), je Schritt mit `--mitteln 0` und `1`: Paketerfolg der Stufe 0, Trefferquote AL3 und AL2, Fehlerrate des Systemblocks. Modell am ruhenden Kanal: Stufe 0 0,75 dB (NF:6, f gegen fk) bzw. 0,80 dB in Festkomma (SFT Teil B), gegen den Stand ohne jede Nachführung 1,54 dB (Plan §5); AL3 0,75 … 1,1 dB (S, §15 O2). Dazu bei vollem Pegel Stufe 10 … 14 mit und ohne Mittelung (Erwartung auf dieser Strecke: Verlust – die Grundlage von RM1).
- **(d) UL mit Kontext der BS:** Dämpfungsreihe des UE-Senders mit `--ktx-bs` aus/ein und Mittelung aus/ein: Paketerfolg der Stufe 0 im UL; UL-Ablage je Paket und im Sekundenmittel (Bedingung für C4.19: außerhalb ± 30 Hz).
- **(e) Töne mit `--pu-mitte`:** Rauschbezug aus dem Paket Typ 8 und verpasste Töne an der Schwelle wie LP3 (a), aus/ein; Soll: Rauschbezug rund 0,7 dB tiefer, falsche Töne je Platz weiter ≤ 10⁻³.
- **(f) Sondierung:** UE ohne Verkehr, P = 64: Pakete Typ 9 je Sekunde (Soll 0,92, L: 58,8/64), τ, SNR und Ablage daraus gegen die Werte aus Datenschlitzen; das UE bleibt ohne Abfrage angemeldet; verlorene DL-Unterrahmen unter Last (Soll 1/64).
- **(g) Gruppenbefehl:** ein UE in Gruppe 0, Platz 0: Treffer mit Kennungsart 3 gegen gesendete Worte je Bündelung; Wirkung von tpc und ta am UE (Zähler, `NG_TA`/`NG_PEGEL` ist).
- **(h) Stellzeitpunkt:** Sprung des Zeitvorhalts um 8 Achtel per Element: erster UL-Schlitz mit neuer Zeitlage gegen UL n + 2 (Mitschrift beider Seiten).
- **(i) Gegenprobe:** alle Schalter aus: Ping 50/50 und iperf3 je Richtung gegen Luftprobe 4; `CNT_VERLOREN_*`, `CNT_LATE`, `CNT_KTX_NEU`; Programme C3 am Bitstrom C4; Rückfall auf Bitstrom und Programme C3.
- **Nur mit zwei UE (Plan §7):** gleichzeitige Töne, Leistungsregelung nah/fern, zwei Versätze im Sondierplan, ein Gruppenwort an zwei Plätze.

## 15. Offene Entscheidungen mit Empfehlung

| Nr. | Frage | Zahlen | Empfehlung |
|---|---|---|---|
| O1 | Sender-NCO bauen? | UL-Ablage Mittel +3,1 Hz, Sekundenmittel +1 … +6 Hz, Einzelpakete −49 … +70 Hz (LP1 d), Soll ± 30 Hz; Fläche mit NCO bis 60,7 % (§11) | nicht bauen; C4.19 nur, wenn Luftprobe 5 (d) außerhalb ± 30 Hz liegt |
| O2 | Trägt das Steuerwort nach C4 so weit wie Stufe 0? | Stufe 0 mit Mittelung −1,91 dB (SFT Teil A); AL3 mit T3 und nachgeführter Ablage −1,59 dB (SC3 Teil 3): es fehlen 0,32 dB. Zwischen bekanntem und geschätztem Kanal liegen bei AL3 1,34 dB (TC3 Teil A: −3,06; SC3: −1,72). Mit dem Rauschanteil 1/7 des Mittels blieben davon 0,22 dB, Gewinn 1,12 dB (S: 10·lg(1 + c·v), c aus 1,34 dB); nach dem Anteil, den die Mittelung bei den Daten holt (0,75 von 1,34 dB = 56 %, NF:6), 0,75 dB (S) | die Mittelung der SREF bauen (kostet nichts extra); C4.2 Teil B misst den Wert – Erwartung AL3 bei −2,3 … −2,7 dB |
| O3 | Kanalmittelung: immer ein, immer aus oder nach RM1? | Gewinn am ruhenden Kanal 0,75 dB (Stufe 0) bis 0,46 dB (Stufe 5), NF:6; die Strecke am Prüfplatz schwankt mit 30 … 90 Hz um 4 … 11 dB (Plan §6), dort ungemessen | nach RM1 (SNR und Streuung), Rücksetzwert aus; die Schwellen setzt C4.2 Teil C |
| O4 | A4 als zweite Summe PUS nur für die Töne (§0 Nr. 3) oder PU selbst ändern? | Buckel: PU +0,93 dB, alle 44 Träger +0,77 dB (L); PUS aus 16 statt 22 Zellen kostet die Töne 0,03 dB (§12 Nr. 10) | zweite Summe; der Datenweg bleibt bitgleich |
| O5 | Leistungsregelung auf UL-SNR mit Soll 26 dB? | SNR folgt dem Pegel mit 1 dB je dB bis 20,6 dB gemessen, 33,0 dB bei vollem Pegel (LP3 a); bei wahren 26 dB zeigt die Messung 25,3 dB (L, §0 Nr. 7); Stufe 14 braucht 23,43 dB | ja; Soll als Option, am Gerät in (b) prüfen |
| O6 | Sondierung unbedingt nach Plan, auch bei eigenem Verkehr? | kostet 1,56 % der DL-Unterrahmen je UE bei P = 64; nur ruhende UE zu sondieren bräuchte ein Element je Wechsel | unbedingt; P = 64 |
| O7 | 56 Gruppenplätze für 64 Nutzer | 14 Kennungen × 4 Plätze (PE:78) | hinnehmen; die Indizes 56 … 63 bekommen Stellbefehle nur mit eigenem Verkehr |
| O8 | Zeitlagewächter im PL (`tau_sprung`) oder nur die MAC? | ein Sprung um einen Abtastwert macht das Mittel unbrauchbar (+1,1 dB Fehler); die MAC sähe ihn einen Unterrahmen später. Bei 1,64 ppm (C3-Naht §3.3) springt die Epoche rund alle 17,5 Rahmen = 2,4 s | Wächter mit Vorgabe 4, wenn C4.2 Teil G höchstens 1 % Fehlauslösungen bei −2 dB misst; sonst 6 |
| O9 | BS-Kontext je Nutzer (`ktx_bs`) als Vorgabe ein? | Gewinn aus der nachgeführten Ablage 0,60 dB an Stufe 0, 0,45 / 0,21 dB an den Stufen 1 / 2 (NF:6, A gegen f); Risiko: veralteter Kontext nach einer Pause | ein, sobald C4.2 Teil D den Gewinn mit Abständen bis 64 Unterrahmen bestätigt |
| O10 | 60-%-Schwelle an der oberen Schätzung | 31 956 LUT = 60,1 %, 36 über der Schwelle (§11) | nach dem Bau C3.23 mit der gemessenen Zahl neu rechnen; Sparliste §11 bereithalten |
| O11 | Ein Zusammenbau mit Schaltern statt Stufen wie in C3? | spart zwei Durchgänge der Systemprobe; jede Funktion ist einzeln abschaltbar | so bauen |
| O12 | `NGM_DELTA_MAX` der äußeren Schleife einstellbar machen (Befund c3.13)? | S4: 6,0 % Erstfehler bei Ziel 10 %, höchstens 71,6 % der festen Stufe 8 | Feld `delta_max`, Messlauf mit 3 / 6 / 10 dB in C4.12; Vorgabe erst nach dem Lauf ändern |
| O13 | Aufteilung digitale und grobe Sendeleistung | jede 6 dB digitale Dämpfung kosten ein Bit der 12 des DAC | digital 0 … −12 dB im Regelbetrieb; die Andockschicht zieht die grobe Stufe nach und gleicht aus (RP5) |

## 16. Was andere nachziehen; offen

- **Nachziehen (Bauspur):** `FN/tb/ap31` (neue Register, Masken, Rücksetzwerte), `FN/tb/ap41`/`ap42`, `build_hw.tcl` und `run_ap41.py` (+ `ng_ctx_ram.v`, `ng_stell.v`, `schlitz_pegel.hex`), ARCH §5, §8; Sollwerte `VERSION`/`FEATURES` in den Prüfständen; der Plan §2.2 Zeile „nach C4“ mit der Rechnung aus §11; PE:108, 116–118 mit den Festlegungen aus §2.
- **Offen, braucht eine Messung:** alle Vorgaben aus RM1, `tau_sprung`, `sh_max` (C4.2); Z4 (TX-FIFO mit `ta_frac` = 7); Fläche und Zeitreserve (C4.17); alles in §14.
- **Offen, nicht geklärt:** die Rechenzeit von `hnap_rate_tx` bis zum ersten Wort (§5.4) – die Wirkung des Bruchteils am DAC prüft kein Prüfstand dieses Plans, erst das Gerät (ein Lauf mit `ng_top` nach dem Muster `FN/tb/ap40`, das `hnap_top` prüft, wäre der Weg dazu; nicht geplant); ob `tx_idle` an einer Ein-Symbol-Lücke wirklich 0 ist, wie in Z2 aus der PTT-Vorschau gefolgert (Prüfpunkt `N/tb/stell`) – am RTL gelesen und nachgerechnet: ja, und ebenso in Lücken von 2 bis 4 Symbolen (Gegenlesen §17 F1; der Prüfpunkt in `N/tb/stell` bleibt, weil nur gerechnet); ob der Abtasttakt am Quarz des LO hängt (Annahme der Driftrechnung, C3-Naht §17) – daran hängt, wie oft die Epoche springt (O8).
- **Nicht in C4:** siehe §1.

## 17. Gegenlesen (2026-11-29)

Anlass: der Verfasser hatte Teile der Quellen nicht gelesen und drei Dinge nur gefolgert (Bericht `N/stand/c3_teil3_berichte/c4-plan-naht.md` „Offen“). Dieser Durchgang hat nur gelesen und gerechnet – kein Bau, kein Lint, keine Simulation. Rechnungen **(L)**: python3, ein Prozess, unter 5 s, Skripte flüchtig im Scratchpad (Prüfvektoren mit `tbv_fest.block_bits`/`kodiere_ring`/`ring_bytes`, Elemente nach `ngm_se.c:98-143`, Verstärkungstafel, freie Adressen aus `ng_regs.yaml`, eine Abschrift von `hnap_ptt.v` samt der Übernahmebedingung der Zeitbasis). Zeilennummern in `N/rtl` gelten für den Stand vom 2026-11-29 08:50.

**Gelesen:** diese Naht und Plan §5.4 ganz; `c2_naht.md` und `c1_naht.md` ganz; `c3_naht.md` §0 bis §4, §7 bis §11, §13, §18 und den Schlussabsatz; Plan Kopf, §1 bis §4, §5 Zeile C4; ARCH §8 ganz (§8.1 bis §8.4) und aus §5.2 die Absätze zur Übernahme in den Sendezähler und zu PTT; PE Zeilen 60–80, 100–120, 145–176; SA Zeilen 117–134, 158–162, 189–192, 201. RTL: `ng_ref_est.v` (Kopf, Portliste, Kontextfilter-Vorstufe, PH-Schleife, Kontext aus), `ng_rx_slot.v` (Kopf, Portliste, Schlitzablauf, Kontext aus), `ng_rx_ctl.v` (Kopf, Portliste, Schlitzauftrag samt Verfall), `ng_sw_rx.v` (Takte, Portliste), `ng_rx_chain.v` (Kontextregister, Instanzen `u_ngs`/`u_ngc`, Neustart `ng_rst`), `ng_core.v` (Kopf, Parameter- und Portliste, Zeitbasis, `u_tx`), `ng_top.v` (Index der TX-FIFO, l_clk-Seite), `ng_axil_regs.v` (Kopf, Lesemux, Latch, `UE_TON`, `NG_KTX`), `ng_tx_ctl.v` (Kopf ab C1, Portliste), `ng_tx_top.v` (Kopf, Portliste), `ng_ofdm_tx.v` (Kopf, Portliste), `ng_txlp.v`, `ng_rxq_pack.v`, `ng_wiener.v`, `ng_eq.v` (je der Kopf), `FN/rtl/hnap_timebase.v` (Kopf, Portliste, Umrechnung, Stufe 1, Ausgabe), `FN/rtl/hnap_ptt.v` (ganz); `ng_regs.yaml` (`rxq_c`, die Register ab 0x1B0, `TIMING_ADVANCE`); `ngm_se.c` (Kopf, Packfunktionen), `ngm_bs.c` (Stellen des Konfigurations-Elements).

### 17.1 Berichtigungen

| Nr. | Stelle | vorher | nachher | Quelle |
|---|---|---|---|---|
| B1 | §3.5 Zeilen `a_valid`/`a_ready`, `b_valid`/`b_ready` | „`a_ready` = 1 im Takt der Weitergabe“; nichts zum Zurücknehmen eines Auftrags | `a_ready` = `b_valid` ∧ `b_ready`, `b_valid` = `a_valid` ∧ „gelesen“ (beide kombinatorisch); fällt `a_valid` ohne Annahme, geht `u_ctx` in die Ruhe und liest neu | `ng_rx_ctl.v:390, 404, 536-540, 692-721, 747-749` (Verfall, `J_UT`, `J_ENT`); `ng_rx_slot.v:652-659` |
| B2 | §3.5 Zeile `b_valid`, §8 Z7 | „+ 5 Takte nach `kout_valid` bis zur nächsten Annahme“ | ein wartender Auftrag frühestens 11 Takte nach `kout_valid` (5 Schreib- + 5 Lesetakte + Register); im Ablauf der Tafel wartet keiner | gezählt aus §3.5; Kopf `ng_rx_slot.v:158` (Kontext aus 1 602 … 1 614 Takte nach dem letzten Fenster) |
| B3 | §3.5 Zeile `c_*` | „ausgeführt, sobald kein Auftrag zwischen `a_valid` und `kout_valid` ist, höchstens 8 Takte danach“ | ausgeführt, sobald der Speicher frei ist (nicht in den Lese-/Schreibtakten der Skalare, nie mit `kin_rd`/`kout_we`), höchstens 8 Takte nach dem Puls; der laufende Schlitz bekommt den Merker | innerer Widerspruch (Schlitz ≥ 121 856 Takte; Merker derselben Tabelle; Z10 „wirken sofort“); C1-Naht §6.1 |
| B4 | §3.5 Zeile `kout_*`, §3.6 | „geschrieben wird nur, wenn … kein Befehl der Software diese Verbindung traf“ – für hg nicht haltbar | hg wird immer geschrieben (außer `a_ohne`); traf ein Befehl die Verbindung, schreibt `u_ctx` mit `kout_valid` statt der Skalare m ← 0 | `ng_ref_est.v:1156-1175` (`kout_we` in der PH-Schleife vor `hg_valid`, ohne Bedingung); §3.6 (`NG_KTX` schreiben lässt m stehen) |
| B5 | §3.5 Zeilen `kout_*`, `cnt_neu`; §4.5 | `cnt_neu` aus `mess_sprung`, das kein Eingang von `u_ctx` war | neuer Eingang `kout_sprung` (= `mess_sprung`) | Portliste §3.5 gegen §1 Nr. 6 |
| B6 | §3.5 Zeile `s_*`, §3.6 | „Skalare der zuletzt benutzten oder zuletzt mit `c_idx` gewählten Verbindung“ | UE: Verbindung 0, taktgleich wie heute `kx_n_r`/`kx_dth_r`; BS: die mit `c_idx` gewählte Verbindung, nachgeladen bei `s_idx` ≠ `c_idx` und nach jedem Schreiben | §1 Nr. 6 (`ng_ktx_idx` ist ein Pegel ohne Schreibpuls); `ng_rx_chain.v:1190-1210`; C3-Naht §3.1 (`sy_cfo_prev` kombinatorisch) |
| B7 | §3.5 neue Zeilen `ng_rst`, `b_err`; §4.5 | fehlten: ein Schlitz kann ohne `kout_valid` enden | zwei neue Eingänge; `u_ctx` gibt den Auftrag frei (bei `ng_rst` m ← 0 der Verbindung) | `ng_rx_chain.v:685-697, 1232, 1375` (`u_ngs`, `u_ngc` an `ng_rst`); `ng_rx_slot.v:871-874` (`job_err`: kein Schlitz) |
| B8 | §5.3 Tabelle und Ablauf (3) | „ändert sich der ganze Teil, mit dem Puls `tx_jump`; sonst mit dem ersten `tx_sym_start` ∧ `tx_idle`“ | neuer Eingang `tx_pend`; wirksam im ersten `tb_stb` (frühestens dem zweiten nach *fällig*) mit `tx_pend` = 0 ∧ (`tx_jump` ∨ (`tx_sym_start` ∧ `tx_idle`)) | `hnap_timebase.v:32-39, 57-60, 132, 187, 408-418, 429-430, 499-500, 577`; `ng_core.v:382, 443, 452, 466, 468` |
| B9 | §5.3 Zeile `ta_alt`, §6 Zeile `TIMING_ADVANCE` | „setzt Soll und Ist des Zeitvorhalts sofort“ | Soll sofort und sofort fällig, ganzer Teil sofort an die Zeitbasis; Ist und Bruchteil im Schritt (3) | `hnap_timebase.v:28-31, 418`; ARCH §5.2 „Übernahme in den Sendezähler“ |
| B10 | §5.3 (ergänzt) | unbestimmt: wann die Sollwerte gelten, erneutes Schreiben vor der Übernahme | Schnappschuss mit `ng_stell_wr`; `scharf` = 0 nimmt zurück; ein fälliger Auftrag bleibt fällig und nimmt neue Sollwerte mit; Reset `rst` von `ng_core` | **(F)** dieses Gegenlesens, damit C4.6, C4.5 und C4.11 dasselbe annehmen |
| B11 | §2.6, §8 Z1, §9, §10 RZ4 | „spätestens im Lauf nach dem Steuerbereich von DL n + 2“ | genau in diesem Lauf, nicht früher | §6 (ein Register `NG_STELL_AB`), RP2 (Feld F in jedem UL-Wort); Zeitrechnung (L) in §2.6 |
| B12 | §8 Z2, §2.6 | „ohne eigene Sendung sofort, unter voller UL-Last mit Ton in T2 bei UL 31“ | ohne Sendung an der Grenze zu UL 1; volle Last ohne T2 an der Grenze zu UL 31; mit T2 (dann ohne U2) ab UL 33; mit Sondierung und U1, U2 keine | F1; C2-Naht §10 H15; Tafel `symtab_ng4`/`ng5` (L, dekodiert) |
| B13 | §5.4 (ergänzt), §1 Nr. 6 | nur „`txf_tag` = … − `ta_frac`“ | `ta_frac` mit `core_tx_stb` übernehmen; wächst es um d, d Worte nicht schreiben; sonst Dauer-Unterlauf | `ng_top.v:228-259, 272-275, 294-337, 363`; `ng_core.v:768` |
| B14 | §5.1 Zeile `ue_sond_akt` | „Pegel vom Punkt P … bis zur Auswertung des Symbols“ | bis zum Latch-Punkt mit `lat_last` wie `ue_t2_akt` | Kopf `ng_tx_ctl.v:54-58, 123` (tx-Auswertung = `tx_sym_start` des Symbols davor); C3-Naht §3.2 (Ereignis mit dem ersten Abtastwert); `hnap_timebase.v:19` |
| B15 | §4.4 | `k_slot` 0 als Ausgang von `ng_sw_rx`; Wachhund ungenannt | `k_slot` legt der k-Arbiter an; kein Wachhund für `sr_nref` | `ng_sw_rx.v:98-99, 135, 182-200`; C2-Naht §5.4 |
| B16 | §1 Nr. 6 (`ng_rx_slot`) | `kout_m` bei gestörtem Schlitz ungenannt | `kout_m` = 0 wie `kout_n` | `ng_rx_slot.v:108-109, 998-1001` |
| B17 | §6 Text vor der Tabelle | „0x170 … 0x178 liegen in der Leseadresse der Zählerbank … ihre Dekodierung geht der Bank vor“ | die Bank wird nur über ihre fünf Adressen gelesen; kein Vorrang nötig | `ng_axil_regs.v:454-458, 617-624` |
| B18 | §5.2 | „größte Abweichung einer Stufe von 0,25 dB 0,0045 dB“ | 0,0045 dB = Abweichung vom Sollpegel; ein Schritt bis 0,0090 dB | (L); so rechnet auch `N/rtl/gen/pegel_rom.py` (C4.3) |
| B19 | §10 RS1 (gilt auch für RG1) | „mit seinem ersten Konfigurations-Element“ | eigenes Element nach dem ersten richtigen UL-Paket; jedes Element trägt Plan und Gruppe | `ngm_bs.c:643-651, 1227-1233`; C2-Naht §10 H10 |
| B20 | §9 „UE je Lauf“ | – | ein nur von `sond` ausgelöster Schreibzugriff auf `UE_TON` trägt `sr` nach dem Stand des PL | C2-Naht §9 (`sr` als Pegel, ein Schreibzugriff je Anforderung), §6 (`sr` rwhc) |
| B21 | §4.2 | – | „nur Referenz“ muss den Start von `ng_wiener` und den Abbruchweg `S_ABW` umgehen | `ng_rx_slot.v:693, 977-981`; `ng_wiener.v` Kopf (1 213 Takte) |
| B22 | §4.5 `cnt_c4` | `ev_sond` ∨ `ue_sond_done` in `ng_rx_chain` | das ODER bildet `ng_core` | §1 Nr. 6 (`ue_sond_done` ist kein Eingang von `ng_rx_chain`); C2-Naht §1 Nr. 6 (`cnt_ton` ODER `cnt_ton_tx`) |
| B23 | §5.1 | – | `oj_ng` in `ng_tx_top` nimmt Typ 14 auf; `tx_first` am Typ-14-Symbol offen; `PEGEL_FILE` wird wie `G33_FILE` durchgereicht (§1 Nr. 6) | Köpfe `ng_tx_top.v:14-17`, `ng_ofdm_tx.v`, Parameterliste `ng_core.v`; C2-Naht §3.2, §3.3 |
| – | Plan §5.4 | Zeilen C4.6, C4.14, C4.15 und der erste Absatz | Verweis auf dieses Gegenlesen; `hnap_ptt` im Prüfstand `stell`; die neuen Anschlüsse; die Regel für `ta_frac` | wie oben |

### 17.2 Bestätigte Folgerungen des Verfassers

- **F1 `tx_idle` an einer Ein-Symbol-Lücke: bestätigt und verschärft.** `tx_idle` = 0 in jeder Lücke unter 5 ungesendeten Symbolen (`PTT.lead` 68, `tail` 34); die Übernahme liegt frühestens an der Grenze zum dritten Symbol der Lücke. Abschrift (L): Lücken 1 … 4 Symbole → keine Grenze; 5 → genau eine; volle UL-Last → nur UL 31; mit Sondierung → keine; T2 ohne U2 → UL 33 … 46. Mit `tail` 0 läge die erste Grenze ein Symbol früher. Nur gerechnet – Prüfpunkt `N/tb/stell` mit `hnap_ptt`.
- **F2 Marken in `ng_rx_ctl`: die Folgerung traf nicht zu, die Festlegung ist berichtigt (§4.3).** Es gibt nur die laufende Marke; 10, 11, 12 sind Pakettypen in der Tafel je Marke. Die Begleitung `sr_*` trägt einen offenen Auftrag der Formen 1 bis 3 und muss `sj_nref` aufnehmen.
- **F3 Auftragsweiche gegen den Verfall: verträglich unter den Bedingungen von B1.** `sj_valid` fällt beim nächsten Ereignis, bei `rx_en` = 0 und mit `ng_rst` auch ohne Annahme; mit kombinatorischem `b_valid`/`a_ready` sehen beide Seiten die Annahme im selben Takt, und ein Verfall im Takt der Annahme zählt wie bisher als Annahme (`sj_verf` nur bei `!sj_fire`).
- **Sonst bestätigt:** die Liste der freien Adressen (103 belegt, 25 frei) und alle Masken und Registerbeispiele aus §6 und §12 Nr. 4, 5, 6; die Feldlagen von `UE_TON`, `NG_UE_ID`, `NG_KTX_ST` gegen `ng_regs.yaml` (Bits 2 und 30 von `UE_TON`, 19 … 24 von `NG_UE_ID`, 4 … 7 und 9 … 27 von `NG_KTX_ST` sind frei); `rxq_c.kennungsart` kennt GRUPPE = 3, `k_len` 0 und `k_type` 9 passen in den k-Eingang von `ng_rxq_pack` (Paket ohne Nutzbytes 13 Takte); die Prüfvektoren §12 Nr. 1 bis 3 und 8 (nachgerechnet, samt der Gegenprobe gegen C3-Naht §15 Nr. 1); die 16 ungeraden Träger mit |k| ≥ 7 (`UNGERADE_I` in SF zählt nach k, nicht nach dem Index) und die Faktoren 1,24 und 1,19 des Buckels; die Ports und Breiten des Bestands, die §1 Nr. 6 nennt (`ng_ref_est.v:92-102, 151-160`, `ng_rx_slot.v:237-266`, `ue_ton` [9:0], `timing_advance` [12:0], `tx_frame` [15:0]); „Kontext aus 9 Takte nach `a_valid`“, `hg_valid` 1 742 … 1 777 bzw. bis 2 100 Takte, SE0-Fenster 159 … 161 Abtastwerte alt (Köpfe `ng_ref_est.v`, `ng_rx_slot.v`); `kin_hg` genau einen Takt nach `kin_rd`; die zitierten Messwerte aus LP1, LP2, LP3; `FEATURES` `0x79B`/`0x783` = Endwert C3 + Bit 9; gegen die Regeln der C2-Naht geprüft sind H9 (Format G trägt keine Schlitze, also kein zweites Bündel), H10 (B19), H13 (S2), H15 (B12), H17 (die Sendedämpfung trifft Töne und Daten gleich, das Verhältnis der Pegelprobe bleibt) und die Klassen aus §2.5 (S7); weitere Widersprüche habe ich nicht gefunden.

### 17.3 Festlegungen, die stehen bleiben, obwohl etwas dagegen spricht

- **S1 Speicherformat §3.2:** m steht mit e und cfr in Wort 23, deshalb brauchen `hg_neu` und jedes m ← 0 Lesen–Ändern–Schreiben. Stünde m neben `nn[39:36]` in Wort 26, genügte ein Schreibzugriff mit 0 (nn gilt nur mit m > 0). Nicht falsch, nur teurer – bleibt.
- **S2 Sondierung nicht im Rauschring (§2.2 F) gegen C2-Naht §10 H13:** H13 hält die Abfrage reihum als Quelle des Rauschbezugs. Ersetzt die Sondierung die Abfrage ruhender UE, fehlen der Tonerkennung die Referenzen. Die Begründung der Festlegung („ein fehlendes Sondiersymbol sähe wie eine Referenz ohne Signal aus“) trägt nicht weit: `ng_ton_det` lehnt eine Referenz ohne Signal ohnehin ab, sobald der Ring gefüllt ist (C2-Naht §4.1, TF E-T4; Ringregel 2 der C3-Naht §2.7). In §10 RS5 steht jetzt, dass H13 bleibt; ob die Sondierung den Ring speisen soll, ist eine Entscheidung.
- **S3 §0 Nr. 7 „im Paket steht kein Pegel“:** das gilt nur für die Referenz. W3.E ist die Energie des zuletzt geladenen Fensters, bei einem UL-Datenschlitz also des letzten Datensymbols desselben UE – ein Pegel (Signal + Rauschen) wäre da. Die Entscheidung O5 (Regelung auf das UL-SNR) ist davon unabhängig getroffen.
- **S4 Kennungsart 3 (§4.4):** das PL vergleicht mit `{12'hFFF, gruppe}`; mit gruppe = 14 oder 15 wären das `0xFFFE`/`0xFFFF`. Die Kennungsarten 1 und 2 gehen vor, aber sie gelten nur ohne `associated` bzw. mit `bc`: ein angemeldetes UE träfe mit gruppe = 14 die Anmeldeantworten anderer als „Gruppe“, mit gruppe = 15 ohne `bc` die Rundsendungen. Die Software setzt nur 0 … 13 (§6); eine Sperre im PL (gruppe ≤ 13) kostete zwei LUT.
- **S5 `UE_TON.sond` ist an keinen Unterrahmen gebunden:** bleibt das Bit stehen (keine Sendefreigabe, zu spät gesetzt), sendete das PL im Typ-14-Symbol des nächsten Unterrahmens – dem eines anderen UE. Es heilt sich, weil die Andockschicht `UE_TON` bei jeder Änderung schreibt und `sond` im Folgelauf wieder 0 ist (der Lauf kommt vor dem Punkt P von UL 32); das setzt voraus, dass C4.13 es so baut.
- **S6 Zwei Produkte mehr in `ng_txlp` (§5.2, Z3):** 72 statt 70 Takte ist eine Schätzung; die Verstärkung braucht den gesättigten Ausgang y als Operanden, also einen Rückweg an den A-Eingang und eine zweite Quelle am B-Eingang. Die Grenze 128 hält auch mit einigen Takten mehr.
- **S7 Gruppenwort und Klasse (§10 RG2):** RG2 wählt die Bündelung „mit der Klasse K0“. Ein Mitglied kann im Unterrahmen des Worts aber KT sein (es quittiert in T2 einen Block aus D3 des Vorgänger-Unterrahmens und liest dann nur SE2, C2-Naht §2.5) oder KS (eigene Sondierung, kein Wort lesbar). Ein AL2- oder AL3-Wort erreicht es dann nicht, und weil Format G nicht quittiert wird, merkt die BS es erst an der nächsten Messung (RG3 begrenzt den Schaden auf einen Schritt). Bleibt stehen; der Planer von C4.11 kennt die Klassen (C2-Naht §2.5) und kann das Wort verschieben.

### 17.4 Entscheidungen des Auftraggebers zu §15 (mit dem Auftrag dieses Gegenlesens mitgeteilt, 2026-11-29)

O1 kein Sender-NCO. O2 die Mittelung der SREF wird gebaut. O3 Regel RM1, Rücksetzwert aus. O4 zweite Rauschsumme PUS. O5 Leistungsregelung auf das UL-SNR. O6 Sondierung nach Plan, Periode 64. O7 56 Gruppenplätze hingenommen. O8 und O9 nach der Messung C4.2. O10 nach dem Bau C3.23 neu rechnen. O11 ein Zusammenbau mit Schaltern (Rücksetzwert = Stand C3). O12 Feld `delta_max`. O13 digitale Dämpfung 0 bis −12 dB (in §10 RP5 nachgetragen). Damit sind O1 bis O7 und O11 bis O13 keine offenen Punkte mehr; die Empfehlungen der Tabelle in §15 gelten wie dort genannt.

**Entschieden am 2026-11-29 09:15 zu S2 (Auftraggeber):** Die Sondierung speist den Rauschring der Töne – der Auftrag „nur Referenz“ gibt `nr_stb` wie die Referenz der Anfrage, aber nur mit Ringregel 2 (dort wird eine Referenz ohne Signal berichtigt statt abgelehnt, C3-Naht §2.7); §2.2 **(F)** und die Zeile zu `nr_stb` in §4 gelten in diesem Sinn. Die Abfrage reihum (C2-Naht H13) bleibt in C4 als Vorgabe bestehen und bekommt in der MAC einen Schalter (C4.11), mit dem die Sondierung sie für ruhende UE ersetzt; welcher Stand Vorgabe wird, entscheidet die Luftprobe 5 (§14 (f)). Betroffen: C4.7 (`ng_rx_slot`/`ng_ref_est`: `nr_stb` bei `sj_nref`), C4.8, C4.11, C4.5 (Modell).

### 17.5 Weiter ungeprüft

- **Nichts ist gebaut, gelintet oder simuliert.** Alle Aussagen über das Zeitverhalten des Bestands stammen aus dem Lesen des RTL; die Lückenregel für `tx_idle` (F1) und der Dauer-Unterlauf bei zurückspringenden Marken (B13) sind gerechnet bzw. aus dem Ablauf der l_clk-Seite abgeleitet, nicht gemessen.
- **Nicht oder nur in Teilen gelesen:** PE außerhalb der oben genannten Zeilen; ARCH außerhalb von §8 nur die genannten Absätze von §5.2; die Berichte von C3 nur über die C3-Naht §18 und einzelne Stichworte (c3.5, c3.13, c3.15); die Luftproben M1, C0 nicht; `ng_tx_ctl.v`, `ng_axil_regs.v`, `ng_core.v`, `ng_rx_chain.v` nicht Zeile für Zeile, sondern Köpfe, Portlisten und die genannten Stellen (gelesen im lebenden `N/rtl`, nicht in `N/stand/c2_rtl` – außer `ng_ref_est.v`, `ng_wiener.v`, `ng_eq.v`, `ng_txlp.v`, `ng_rxq_pack.v`); `ng_eq.v`, `ng_wiener.v` nur Köpfe und Portlisten (C4 ändert sie nicht); `ng_slotctl.v`, `ng_tbv.v`, `ng_ton_det.v`, `ng_tx_coder.v` nicht; `steuer.py`/`steuer_fest.py` nur die Regel S6 und die Funktionsnamen, `ton_fest.py` nur `BUCKEL_LP3`; der MAC-Kern außer `ngm_se.c` und den zwei Stellen in `ngm_bs.c` nicht – §9 und §10 sind gegen die C2-Naht (H1 bis H17) und PE geprüft, nicht gegen `ngm_*.c`.
- **Abstand zweier Kontextbefehle:** ob zwei AXI-Lite-Schreibzugriffe der Software immer mehr als 8 Takte auseinanderliegen, ist nicht gemessen (§3.5 Regel 6 hält deshalb je Art einen Befehl fest).
- **Der Endstand C3 als RTL** (Stufen 2 und 3) fehlt noch: `u_nsc`, der k-Arbiter und die Weiche `sj_vorw0` sind nach der C3-Naht §8, §18.2 angenommen, nicht gelesen. Ändert C3.17/C3.19 die Namen `ng_rst`, `ng_sj_err`, `ev_sync_gain` oder die Reset-Zuordnung von `u_ngs`/`u_ngc`, zieht §3.5/§4.5 nach.
- **`tx_first` am Typ-14-Symbol** (B23) und **die Sperre aus H10 für ein Konfigurations-Element ohne Wechsel der Art** (B19) sind den Paketen überlassen und kommen von dort zurück.
- **Mit zwei UE:** unverändert alles aus §14 letzter Punkt; dazu, ob ein verspätetes `sond` (S5) je in den Unterrahmen eines anderen UE fällt.

## Nachtrag 2026-11-30 (Stand C4c, nur Software; gemessen in `ng/funk/c4_2026-11-30/ergebnis.txt`)

- **ta_dl (neu, UE):** `cfg.ta_dl` ∈ {0, +1, −1}, Rücksetzwert 0, wirkt nur mit `fein`. NG_TA = ta8 − s · (Schätzwert der
  DL-Zeitlage − Wert beim Anmeldeburst), begrenzt auf 0 … 8·NGM_TA_MAX. Schätzer aus tau8 der SREF je Unterrahmen: |d| ≤ 3/8
  Rampe (Filter 1/4); |d ∓ 8| ≤ 2/8 Rastersprung (sofort in gewohnter Richtung, sonst mit der zweiten SREF); alles andere
  verworfen, 24 abweichende Werte in Folge verankern neu. Stellzeitpunkt einer Änderung = UL desselben Laufs; die
  Stellzeitpunkte der Befehle der BS (RZ4) bleiben. Option `--ta-dl`, Logteil „ta_dl N Ausgleich a/8 (Sprünge, Ausreißer)“.
- **RF3 geändert (Abweichung von §10):** `lo_schritt_hz` geht nicht mehr „mit der nächsten LO-Nachstimmung“, sondern sofort
  und nur auf den TX-LO (`pl_radio_req_lo_tx`). Grund: nach dem Start kommt keine Nachstimmung mehr, die Schritte liefen auf.

## Nachtrag 2026-11-30 (Stand C4d, nur Software; gemessen in `ng/funk/c4_2026-11-30/ergebnis.txt`, Luftprobe 7)

- **sync_eng (neu, UE-Andockschicht):** `pl_cfg.sync_eng`, Option `--sync-eng 0|1`, Rücksetzwert 0. Mit 1: NG_SYNC.fenster = 1.
  `ue_sync_wache` (je ngm_ue_register) liest CNT_SYNC, CNT_SYNC_ABGEL und SYNC_ST.dt_abgel; zwei verworfene Akquisitionen in
  Folge mit derselben Lage (± 1, Betrag ≤ 4; Rahmen ohne Akquisition zählen nicht) → NG_SYNC.fenster = 4, bis CNT_SYNC
  weiterzählt, dann wieder 1. Logteil „; sync_eng Fenster geöffnet +n“ an der Zeile „[UE] C4 …“.
- **ta_dl, Schätzer geändert:** NGM_DL_NEU_N 24 → 2 (der Nachtrag darüber nennt noch 24): verworfene, zueinander passende Werte
  verankern mit dem zweiten neu. Grund: das UL hängt auch bei Sprüngen um mehr als einen Abtastwert am Raster.

## Nachtrag 2026-11-30 abends (Stand C4e, nur Software; gemessen in `ng/funk/c4_2026-11-30/ergebnis.txt`, Luftprobe 8)

- **RZ5 geändert (Abweichung von §10):** mit `fein` misst die BS über `ngm_regel_messung8`. Eine Messung mit
  |tau8 − Mittel| > NGM_REGEL_GROB = 5/8 (ohne Mittel: gegen das Soll) wird zurückgehalten; passt die nächste solche dazu
  (± NGM_REGEL_GROB_PASST = 4/8), setzt sie die Reihe fort, sonst beginnt eine neue. Überspannt die Reihe von der ersten bis
  zur letzten Messung NGM_REGEL_GROB_SF = 3 Unterrahmen, beginnt das Mittel bei dieser Messung neu (danach RZ2/RZ5 wie
  bisher: über 12/8 sofort). Jede Messung innerhalb 5/8 beendet die Reihe. Ohne `fein` unverändert `ngm_regel_messung`.
- **Vorgabe am UE:** mit `--fein` (neue MAC, Bitstrom C4) gelten `--ta-dl 1` und `--sync-eng 1`, solange sie nicht
  ausdrücklich gesetzt sind; ein ausdrückliches `--sync-fenster N` gilt statt der Vorgabe `--sync-eng 1`. Ohne Stand C4
  bleibt das Fenster PL_SYNC_FENSTER.

## Nachtrag 2026-11-30 nachts (Stand C4f, nur Software; gemessen in `ng/funk/c4_2026-11-30/ergebnis.txt`, Luftprobe 9)

- **Raster aus dem PL (neu, Naht PHY → UE-MAC):** `ngm_sw_paket.raster_gilt` (1 = Angabe gilt) und `raster_dt` (int8, um so
  viele Abtastwerte hat die Synchronisation das Raster seit dem vorigen Paket verschoben; < 0 = früher). Die Andockschicht
  setzt sie mit `ta_dl` am Bitstrom C4 aus CNT_SYNC (genau eine neue Akquisition) und SYNC_ST.dt (Betrag ≤ 4, sonst 0).
  Die MAC übernimmt den Schritt sofort: Schätzwert der DL-Zeitlage += −8/8 · dt; SREF-Werte weiter als 3/8 vom Schätzwert
  werden verworfen, 8 solche in Folge, die zueinander passen, verankern neu. Ohne `raster_gilt` (Prüfstände ohne Raster)
  gilt der Schätzer des Nachtrags zu C4d. Zähler `ta_dl_pl`, `ta_dl_blind`, `ta_dl_pl_vor`; Logteil „vom PL +n, in der SREF
  nicht +b, davor +v“.
- **LO-Nachstimmung des UE (Rahmenregler, kein Teil der Naht, hier nur vermerkt):** nach der ersten Runde Schritt nur aus
  zwei aufeinanderfolgenden 16-Rahmen-Mitteln über 30 Hz mit demselben Vorzeichen, halbiert, höchstens 150 Hz. Beim Start
  wird ein vorhandener LO-Stand übernommen, wenn RX- und TX-LO höchstens 600 Hz auseinanderliegen (der Unterschied ist der
  Zuschlag aus RF3).

## Nachtrag 2026-12-01 (Stand C4g, nur Software; gemessen in `ng/funk/c4_2026-11-30/ergebnis.txt`, Luftprobe 10)

- **RF geändert (Abweichung von §10):** `ngm_freq_messung` mittelt die UL-Ablage über die Messungen seit dem letzten Befehl
  (Gewicht 1/(n + 1) bis n = NGM_FREQ_FENSTER = 32, danach 1/32); `ngm_freq_befehl` stellt erst ab NGM_FREQ_MIN_N = 64
  Messungen. Schwelle 30 Hz, Schritt −round(Mittel) (± 511 Hz) und die Sperre von 16 Unterrahmen bleiben. Grund: die Ablage
  je UL-Paket streut am Gerät um ± 60 Hz, die alte Regel (Gewicht 1/8 ab 16 Messungen) stellte aus dem Rauschen und pendelte.
- **Befund zur Naht PL → Software (nicht behoben):** die Ablage aus dem Empfangskontext des UE (NG_KTX, auch SYNC_CFO) ist
  am Gerät bei verstimmtem LO um den Faktor 1,1 (mit Datenschlitzen) bis 1,5 (nur Steuerbereich) zu groß, zeitweise mehr.
  Wer sie als Messwert benutzt (Rahmenregler, Sperre der Anmeldung unter 100 Hz), darf nicht mit dem vollen Wert stellen.

## Nachtrag C4i (2026-12-01): Empfangsverstärkung der BS

Nicht Teil der Naht zwischen PL und MAC, aber neues Verhalten der Andockschicht: die BS stellt den RX-Gain des AD9361
selbst (`fpga_ng/sw/pl_bsagc.h`). Eingang ist RSSI_E_HI (W3[15:0]) jedes Pakets der Typen UL-Daten, Ton, Sondierung,
Anfrage – E ist die Energie über 64 Abtastwerte in 2^-30, Vollaussteuerung = 16384 (am Gerät geprüft). Die MAC erfährt
nichts davon; die Leistungsregelung arbeitet auf dem SNR und ist vom Gain unabhängig. Ein Befehl an den Empfangskontext
(hg_neu) nach einem Schritt ist nicht nötig (gemessen: 6-dB-Sprünge kosten meist keinen Block). Ohne Funkteil
(Prüfstände) ist die Regel aus.

## Nachtrag C4m (2026-12-02): Anmeldung mit leisem Beginn

Nur Software (MAC `ng/mac/src`, Option `--ra-leise` am UE); der Bitstrom C4b bleibt. Zwei Felder ändern sich, beide so,
dass ohne leise Anfrage jedes Bit steht wie bisher:

- **Anfrage (C3-Naht §2.3), `anlass[1]`:** 1 = diese Anfrage wurde `NGM_RA_LEISE_DB` = 36 dB gedämpft gesendet. `anlass[0]`
  bleibt „war schon angemeldet“. Bisher war `anlass[1]` immer 0 und wurde an der BS nicht gelesen.
- **Anmeldeantwort (Element 4), Feld Leistung:** jetzt 7 bit statt 5 – die oberen zwei Bit stehen in den bisher freien
  Bits [1:0] des Elements. Inhalt: die ABSOLUTE Anfangsdämpfung in dB = Dämpfung der Anfrage (0 oder 36) + SNR der
  Anfrage − Soll, begrenzt auf 0 … 59 (bisher ohne Dämpfung der Anfrage, begrenzt auf 31).

Regel am UE (`ngm_ue.c`, Kopf „ra_leise“): Anfragen abwechselnd leise und voll, jede Anmeldung beginnt leise; die Leistung
wird im Rahmen nach einer Anfrage gestellt, die nächste Anfrage folgt frühestens zwei Rahmen später (die grobe Stufe RP5
folgt erst im nächsten Lauf des Rahmenreglers) – eine Anfrage kostet damit mindestens 3 statt 2 Rahmen. BS und UE
brauchen beide den Stand C4m, sobald das UE `--ra-leise 1` nutzt (eine BS mit älterem Stand läse `anlass[1]` nicht und
stellte das UE 36 dB zu laut). Vorgabe `--ra-leise 0`, bis es am Gerät gemessen ist.
