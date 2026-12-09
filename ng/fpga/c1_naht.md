# C1-Naht: Software ↔ PL und zwischen den PL-Modulen (Arbeitspaket C1.4)

Stand 2026-11-28. Verbindlich für C1.3, C1.5–C1.8, C1.10. Grundlage `einbau_plan_c.md` („Plan“) §2.1 Nr. 1–10, §3; Registerkarte `ng/rtl/ng_regs.yaml`, Registerblock `ng/rtl/ng_axil_regs.v` (beide Stand C1, geschrieben, nicht übersetzt). Kürzel: `N/` = `ng/`, `FN/` = `fpga_ng/`, SP = `N/sim/steuer.py` (wird von C1.1 gerade erweitert – deshalb Funktionsnamen statt Zeilen), PE = `N/mac/protokoll_entwurf.md`. Fundstellen `Datei:Zeile` gelten für den Stand M2 (`ng_axil_regs.v`: Stand C1); **(F)** = Festlegung dieser Naht, die der Plan offen lässt. „Puls“ = ein Takt lang 1; „Pegel“ = steht. Alles in der `clk`-Domäne. **(Z)** = beim Zusammenbau am 2026-11-28 auf den gebauten Stand gebracht (Lint ohne Meldung, `FN/tb/ap31` PASS, `N/tb/m2` Teil 1 mit `sw_en` = 0 PASS; `sw_en` = 1 ist noch nicht simuliert).

## 1. Grundregeln

1. **Schalter** `sw_en` = `ng_cfg[4]` (`NG_CFG` 0x150). Bei `sw_en` = 0 ist jedes Modul bitgleich zum Stand M2; neue Eingänge dürfen dann nichts bewirken. Die Software ändert `sw_en` nur bei `CTRL.tb_run` = 0 (`FN/sw/pl_common.c:134` schreibt `NG_CFG` vor `CTRL`, `:166`).
2. **Art-Bits** der Symboltafel = `ent[1:0]` (bisher 0, `FN/rtl/hnap_symtab.v:9`; alle 12 bit gespeichert, `:74, 102-110`): 0 Datenschlitz, 1 Steuerbereich. `symtab_ng2` (C1.3) ändert gegenüber `symtab_ng1` nur DL und DL-SF0, Symbol 0–3 **(F)**: `0xC09` (SE0: Typ 12, slot 0, first, Art 1), `0xC41` (SE1: Typ 12, slot 1, Art 1), `0xB01` (SREF: Typ 11, Art 1), `0xC85` (SE2: Typ 12, slot 2, last, Art 1); pilot = pn_reset = 0. Der alte Empfang behandelt Typ 11/12 wie LEER (`FN/rtl/hnap_slotctl.v:249, 525`). Art ≠ 0 bei `sw_en` = 0 wird nicht unterstützt: die Module behandeln den Eintrag dann wie LEER **(F)**.
3. **Namen:** `ng_core` (C1.8) verdrahtet jedes Signal unter dem Namen der Tabellen unten; `ng_core`/`ng_top`: Parameter `VERSION` → `32'h0003_0000` (`N/rtl/ng_core.v:75`, `ng_top.v:36`), `FEATURES` → `0xBF`/`0xA3` (`ng_core.v:168`).
4. **Nicht ändern:** `ng_mapper`, `ng_demap_ml`, `ng_softbuf`, `ng_wiener`, `ng_ref_est`, `ng_ldpc_*` (Plan §2.1 Nr. 7). Folgen: `ng_cellmap` bekommt **keine neuen Ports** (es ist in `ng_mapper.v:112-115` mit voller Portliste instanziiert; Art und slot liest `ng_ofdm_tx` selbst aus `ent_r`), und `ng_demap_ml` rechnet auch beim Steuerbereich alle 520 Zellen (`ng_demap_ml.v:4`; 1 061 Takte, `:36-37`). `ng_eq` nimmt so lange keinen Auftrag an (`ng_eq.v:31-32`); das stört D0 nicht, dessen Auftrag an `ng_eq` erst ≥ 2 955 Takte nach dem Referenzfenster DL 4 kommt (`ng_rx_slot.v:87-88`).
5. **Neue Ports je Modul** (Namen bindend; Bedeutung in den Tabellen): `ng_tx_top`: ein `sw_en`, `lat_sw0`, `lat_sw1`; aus `ue_u2_akt`. `ng_rx_chain`: ein `sw_en`, `ng_ue_id`, `lat_rxd0`, `lat_rxd1`, `ng_ktx_wr`, `ng_ktx_wdata`, `ng_ktx_clr`, `ue_u2_akt`; aus `ktx_dtheta`, `ktx_n`, `cnt_ng`. `ng_rx_slot`: ein `job_form`, `job_maske`; aus `sw_start`, `sw_kenn`, `sw_maske`, `sw_w_en`, `sw_w_addr`, `sw_w_data`, `sw_ende`. `ng_eq`: ein `job_form`, `job_maske`, `job_vorw`. **Jeder neue Eingang ist so gepolt, dass 0 den Stand M2 ergibt:** die bestehenden Prüfstände bleiben unverändert und lassen die neuen Ports offen (Verilator legt offene Eingänge auf 0 und baut mit `-Wno-fatal`: `N/tb/rx_slot/run_rx_slot.py:662`, `tx_top/run_tx_top.py:355`, `m2/bau.sh:39`). Die Portliste von `ng_core`/`ng_top` ändert sich nicht. Nur `FN/tb/ap31` (iverilog) muss die neuen Eingänge von `ng_axil_regs` anschließen (C1.9). **(Z)** Neue Parameter (bloße Dateinamen wie `AB8_FILE`): `FORM_FILE` = `schlitz_form.hex` an `ng_eq`, `ng_rx_slot`, `ng_rx_chain`, `ng_core`, `ng_top`; `SWPERM_FILE` = `sw_perm.hex` an `ng_rx_chain`, `ng_core`, `ng_top` → `ng_sw_rx.PERM_FILE`. Ohne den Parameter rechnet Form 1 mit einer leeren Tafel – Prüfstände für `sw_en` = 1 müssen beide Dateien finden (Arbeitsverzeichnis mit den ROM-Dateien wie `N/tb/m2/bau.sh`, oder `-G`). `SYMTAB_FILE` bleibt in der Vorgabe `symtab_ng1.hex`; die Software lädt `symtab_ng2` über das Fenster SYMTAB.

## 2. `ng_axil_regs` ↔ `ng_core` (alles Neue; Feldlagen `ng_regs.yaml`)

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `ng_cfg` | [9:0] | regs → core | unverändert breit; neu `[4]` sw_en → `ng_tx_top.sw_en`, `ng_rx_chain.sw_en`; `[6:5]` (harq_en, ton_en) und `[7]` in `unused_ok` (heute `[7:4]`, `ng_core.v:667-669`) | Pegel |
| `ng_ue_id` | [17:0] | regs → core → `ng_rx_chain` → `ng_sw_rx` | `[15:0]` ek, `[16]` associated, `[17]` bc | Pegel; `ng_sw_rx` übernimmt mit `sr_mess` **(Z)** (nicht mit `sw_start`: W5.ek steht so auch im Paket eines verlorenen Steuerbereichs) |
| `lat_sw0`, `lat_sw1` | [18:0] | regs → core → `ng_tx_top` | gelatchtes `SW_TABp`: `[18:12]` ring_l, Eintrag k: `[4k+3]` valid, `[4k+2:4k]` kand | ändert sich nur im Takt nach `lat_stb` mit `lat_mask[4]` und `lat_par` = p (BS: `lt_sym` = 0, `ng_tx_ctl.v:586-593`); ohne `pending` 0; gilt 2 Takte nach `lat_stb` wie `lat_desc` (`ng_tx_ctl.v:576, 616-621`) |
| `lat_rxd0`, `lat_rxd1` | [63:0] | regs → core → `ng_rx_chain` → `ng_rx_ctl` | gelatchtes `{RX_DESCp_HI, RX_DESCp_LO}`, UL-Schlitz s in `[16s+15:16s]` (§7.4) | wie `lat_sw`; ohne `pending` und nach Reset `64'hF000_F000_F000_F000`; steht bis zum nächsten Latch der Parität (wie `lat_assign`, ARCH §8.4) |
| `ng_ktx_wr`, `ng_ktx_wdata` | 1, [31:0] | regs → core → `ng_rx_chain` | `NG_KTX` geschrieben: neuer Kontextwert Δθ (s32) | Puls; `ng_ktx_wdata` gilt im Takt des Pulses und steht danach |
| `ng_ktx_clr` | 1 | regs → core → `ng_rx_chain` | `NG_KTX_ST[8]` = 1 geschrieben: n = 0 | Puls |
| `ktx_dtheta`, `ktx_n` | [31:0], [3:0] | `ng_rx_chain` → core → regs | Kontextregister (§6.1), gelesen als `NG_KTX`, `NG_KTX_ST[3:0]` | Pegel (Register) |
| `cnt_ng` | [5:0] | `ng_rx_chain` → core → regs | `[0]` Treffer, `[1]` leer, `[2]` verloren Fenster, `[3]` Stau, `[4]` Auftrag, `[5]` Dekoder → 0x180…0x194 | Pulse, je Puls + 1; `[0]` ein Puls je Treffer (nacheinander) |
| `ue_dlctrl`, `ue_dlctrl_stb` | [31:0], 1 | `ng_rx_chain` → core → regs, `ng_tx_top` | Ports unverändert (`ng_core.v:272, 427`); bei `sw_en` = 1 aus `ng_sw_rx` (§5.3) | Puls je Unterrahmen; setzt `IRQ_STATUS[2]` und öffnet das Commit-Fenster (`ng_axil_regs.v:431-433, 556-557`) |

`SW_TABp.valid` wird beim Latch und bei verworfenem `COMMIT[p]` gelöscht (`ng_axil_regs.v:783-790, 843-854`) **(F)**; `RX_DESCp` (Reset `0xF000F000`) nie. Zählt auch bei `sw_en` = 0: `cnt_ng[5:2]` **(F)**.

## 3. Sender: `ng_core` → `ng_tx_top` → `ng_tx_ctl` / `ng_tx_coder` / `ng_ofdm_tx` (C1.6)

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `sw_en` | 1 | core → `ng_tx_top` → `ng_tx_ctl` | Art-1-Einträge sind der Kanal „Steuerbereich“ | Pegel |
| `lat_sw0`, `lat_sw1` | [18:0] | core → `ng_tx_top` → `ng_tx_ctl` | §2 | §2 |
| `ue_u2_akt` | 1 | `ng_tx_ctl` → `ng_tx_top` → core → `ng_rx_chain` → `ng_rx_ctl` | UE: `role_tx && (sd_data_r[2] \|\| sd_data_r[6])` (`ng_tx_ctl.v:238, 623-624, 665-666`): ein UL-Schlitz 2 ist zur Sendung entschieden und nicht zu Ende gesendet → Klasse KU | Pegel; steht ab dem lt-Punkt des NG_REF von U2: 4·68 − (2·68 + 68 + 1) − Vorlauf = 67 − Vorlauf Abtastwerte nach Beginn von DL 0 (ARCH §8.4 `lt`, `LATCH_LEAD` 2, `PTT.lead` 68). Das SREF-Ereignis kommt frühestens 135 Abtastwerte nach Beginn von DL 0 (`hnap_slotctl` schlägt DL 2 erst nach dem Fenster von DL 1 nach, `FN/rtl/hnap_slotctl.v:498-505`, `ng_rx_ctl.v:32-33`), also ≥ 68 Abtastwerte später |
| `cj_sw` → `src_sw` | [18:0] | `ng_tx_ctl` → `ng_tx_coder` | `lat_sw<par>` des Auftrags (wie `cj_assign`, `ng_tx_ctl.v:407`) | mit `job_valid & job_ready` übernommen |
| `cj_kind` = 6 | [2:0] | `ng_tx_ctl` → `ng_tx_coder` | Auftrag „Steuerworte“ (heute unzulässig, `ng_tx_coder.v:32, 177`); eigener Bitspeicher-Bereich 7 in `ng_tx_ctl` (`area_of`, `:172, 179-191`; `ast_r`/`atag_r` um einen Bereich breiter) | BS, am lt-Punkt des Art-1-Eintrags mit first (DL 0), wenn `en_r[par]` und mindestens ein `valid`; `done` wie heute |
| `ns_sw`, `ns_se` | 1, [1:0] | `ng_tx_top` → `ng_tx_coder` | mit `ns_start`: Leser auf Adresse 9728 + 80·`ns_se`, Bitzähler 0, **`ns_last` bleibt 0** (`ng_mapper` erwartet `bit_last` nur an Zelle 519, sonst `err_last` → `ERR_STATUS.budget`; `ng_mapper.v:122, 164`, `ng_tx_top.v:336`) | wie `ns_first` (`ng_tx_coder.v:521-529`) |
| `mj_*` für SE | – | `ng_tx_ctl` → `ng_tx_top` | `mj_kind` = 6, `mj_slot` = SE = `ent[7:6]`, `mj_first` = 1 in jedem SE (Zellenzähler 0, `ng_mapper.v:174-175`), `mj_stufe` = 0 (QPSK); `ns_sw` = (`mj_kind` == 6) | wie heute (`ng_tx_ctl.v:652-656`) |

- **Kodierauftrag kind 6:** für k = 0, 1, 2 mit valid: kand → (erstes SE s0, Zahl n) = 0 → (0, 1), 1 → (1, 1), 2 → (2, 1), 3 → (0, 2), 4 → (0, 3); kand 5–7 oder L = 0 oder L > 128: Eintrag übergehen **(F)**. Für j = 0 … 80n − 1: Bitspeicher[9728 + 80·s0 + j] = Ring_k[j mod L], L = `src_sw[18:12]`. Ring_k[i] = Bit (i mod 8) von TXMEM-Byte `txm_par` = Parität, `txm_slot` = 3, `txm_idx` = 448 + 16k + (i div 8) (`FN/rtl/hnap_txmem.v:35, 55-58`; Fensteroffset p·0x800 + 0x7C0 + 0x10·k). 9728 = `{1'b1, 2'b00, 3'd6, 8'd0}` (`ng_tx_coder.v:40, 464-466`). Überdecken zwei Einträge ein SE, gilt der mit dem größeren k **(F)**. Kein Kodierer im PL.
- **Senden (BS, `sw_en` = 1):** alle vier Art-1-Symbole mit `oj_send` = `en_r` (wie alle Symbole des Unterrahmens, `ng_tx_ctl.v:15-16`): SREF immer, jedes SE immer mit seinen 4 Piloten **(F, entschieden: in jedem Unterrahmen, auch ohne Steuerwort)**; `oj_cells` nur für ein SE, das ein gültiger Eintrag überdeckt und dessen Bereich kodiert ist. Der Empfänger rechnet seine Pilotgerade über alle gehörten SE, ob belegt oder nicht.
- **`ng_ofdm_tx`:** Typ 12 mit `ent[1:0]` ≠ 0: Pilotzeile = `ent[7:6]` (0, 1, 2) statt `mcnt_r` (`ng_ofdm_tx.v:12-13, 339-343`), `mcnt_r` unberührt; Typ 11 mit Art ≠ 0 wie NG_REF. UE-Sender: unverändert (keine Art-1-Einträge in den UL-Tafeln).

## 4. Empfang des Steuerbereichs: `ng_rx_ctl` → `ng_rx_slot` → `ng_eq`, `ng_rx_slot` → `ng_sw_rx`

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `job_form` | [1:0] | `ng_rx_ctl` (`sj_form`) → `ng_rx_slot` → `ng_eq` | 0 Datenschlitz (wie heute), 1 Steuerbereich; 2, 3 (C3) → `job_err` wie Stufe 15 (`ng_rx_slot.v:689-690`) | mit `job_valid & job_ready` übernommen (`ng_rx_slot.v:136-145`) |
| `job_maske` | [2:0] | `ng_rx_ctl` (`sj_maske`) → `ng_rx_slot` → `ng_eq` | Form 1: Bit s = SE s gehört; C1: `ue_u2_akt` ? `3'b011` : `3'b111` (Klassen KU/K0 aus Plan §1.2; abgetastet beim Ereignis). Andere Werte (KT `100` mit C2) muss C1 nicht können; Form 0: ohne Wirkung | wie `job_form` |
| `job_vorw` | 1 | `ng_rx_slot` → `ng_eq` | `ktx_n` ≠ 0 bei der Annahme: Zweig „wiener“ (Zeitkonstanten 0,15/0,03 – entschieden, bleiben), sonst „dreh“ (Plan §2.1 Nr. 5) | mit dem Auftrag an `ng_eq` (`ng_rx_slot.v:570-571`) |
| `sw_start`, `sw_kenn`, `sw_maske` | 1, [KW-1:0], [2:0] | `ng_rx_slot` → `ng_sw_rx` | Softwerte eines Steuerbereichs beginnen (= `ng_eq.done` eines Form-1-Auftrags ohne Fensterfehler) | Puls; nach `mess_valid` desselben Auftrags (`ng_eq.v:72-74`) |
| `sw_w_en`, `sw_w_addr`, `sw_w_data` | 1, [12:0], [5:0] | `ng_rx_slot` → `ng_sw_rx` | `w_en/w_addr/w_data` von `ng_demap_ml` (`:72-75`), nur bei Form 1 und nur Zellen j = `w_addr[9:0]` < 120; Adresse `{i[2:0], j[9:0]}`, i = 0, 1; Wert s6, positiv = Bit 0 (`ng_softbuf.v:10-11`) | ein Wert je Takt, j aufsteigend, je Zelle i = 0 dann 1 (`ng_demap_ml.v:10-11, 35`); SE s = Zellen 40s … 40s + 39: Anfang `{3'd0, 40s}`, Ende `{3'd1, 40s + 39}` |
| `sw_ende` | 1 | `ng_rx_slot` → `ng_sw_rx` | alle 240 Softwerte geschrieben | Puls im Takt nach dem Wert `{3'd1, 10'd119}` |

- **Ereignis Steuerbereich (`ng_rx_ctl`, UE, `sw_en` = 1):** `st_valid && rx_en && role_ue && st_ent[11:8] == 11 && st_ent[1:0] == 1` (heute `ev_hit`, `ng_rx_ctl.v:176`; das Datenschlitz-Ereignis bekommt zusätzlich `st_ent[1:0] == 0`). Auftrag: `sj_n0` wie heute aus `ue_cur_n` (`:144, 314`) = erster Wert der Schutzzeit des SREF, `sj_stufe` = 0, `sj_form` = 1, `sj_maske`; Kennung/Marke wie heute (`:39-41`). Die BS gibt keinen Form-1-Auftrag.
- **Form 1 in `ng_rx_slot` (C1.7):** Referenzteil (Rohfenster, Δθ, FFT, `ng_ref_est`, `ng_wiener`) wie heute; statt der 13 Datensymbole die Fenster der gehörten SE: SE0 bei d = −2, SE1 bei −1, SE2 bei +1 Symbolen, Fensterende `n0 + 68·d + 65` (heute `n0 + 68·s + 65`, `ng_rx_slot.v:22, 693`), Reihenfolge −2, −1, +1; nicht gehörte SE werden nicht geladen, ihre Softwerte sind unbestimmt. Zelle j = 40·s + Lage, Pilotzeile s (SP `LAGE_C`, `ZEILE_C`). `job_stufe` = 0 → Qm = 2. `mess_*`/`kout_*` (Messwerte der SREF, Kontext) wie heute mit `kout_valid`; `mess_fehl` ≠ 0 (`:52-56`) → kein `sw_start`, keine Softwerte. Weiche: bei Form ≠ 0 bekommt `ng_softbuf` weder `w_en` noch `w_commit`, und `w_ready` an `ng_demap_ml` ist 1 (`ng_rx_slot.v:592-621`). `job_ready` und `r_valid`/`sb_*` unverändert.
- **Halten von D0 (`ng_rx_ctl`):** Merker „Steuerbereich offen“ ab dem Ereignis bis `sw_fertig` (§5.3). Ein Datenschlitz-Ereignis des UE wartet in `J_ENT`, solange er steht (wie heute auf `dlc_pend_r`, `ng_rx_ctl.v:273`), und wählt dann aus den Schlitzsätzen. Zeit: Plan §1.3 Nr. 1 (Auftrag bis 190 Abtastwerte nach dem Referenzfenster, `ng_rx_slot.v:21`). Ein verfallener Auftrag verfällt wie heute (`ng_rx_ctl.v:311-313`).

## 5. `ng_sw_rx` (neu, C1.8; Instanz in `ng_rx_chain`, Reset `ng_rst`)

### 5.1 Ablauf
Nach `sw_ende`: Kandidaten in der Folge kand 0, 1, 2, 3, 4; ausgewertet wird ein Kandidat nur, wenn alle seine SE in `sw_maske` liegen (K0: alle fünf; KU `011`: 0, 1, 3). Je Kandidat mit (s0, n) aus §3: Ringsumme S[r] = Σ der Softwerte q = 80·s0 + j über alle j < 80n mit j mod 72 = r (Softwert q liegt an `{2'b00, q[0], q div 2}`); daraus Softbit u8 je Ringplatz (Rechenvorschrift mit Skala 24 und Löschung 127 aus C1.2; SP `softbits_fest`); Viterbi über den x-Anschluss (§5.2); 36 Blockbit; Kennung K = CRC16(Nutzbit) ⊕ `block[15:0]` (SP `kennung_aus`; Folge und Lesbarkeit wie SP `KANDIDATEN_C`, `lesbar_c`, Doppeltreffer wie `annahme_c`). Treffer, wenn K = ek und associated = 1 (Kennungsart 0), K = `0xFFFF` und bc = 1 (Art 1), K = `0xFFFE` und associated = 0 (Art 2) **(F)**. Ein Treffer mit demselben `block[35:0]` wie ein früherer Treffer zählt nicht (AL1-Wort erscheint auch unter AL2/AL3). Höchstens 5 Treffer.

### 5.2 x-Anschluss des Viterbi (`FN/rtl/hnap_rx_backend.v:57-68, 136-152`; heute nur der FEC-Job von `hnap_dbg`, `ng_core.v:325-329, 592-596`)
Mux in `ng_rx_chain` zwischen den Ports `x_*` (FEC-Job, außen) und `u_be`, mit Besitzmerker `xs_r` (1 = `ng_sw_rx`; Reset `rst` wie `u_be`, nicht `ng_rst` **(Z)**): gesetzt bei `sx_job_valid && bx_job_ready`, gelöscht beim Handschlag des Bytes mit `bx_out_last` bei `xs_r` = 1. `ng_sw_rx` hat Vorrang:

| an `u_be` (`bx_*`) | Wert | zurück | Wert |
|---|---|---|---|
| `x_job_valid` | `sx_job_valid \|\| x_job_valid` | `sx_job_ready` | `bx_job_ready` |
| `x_job_nsteps`, `x_job_punct` | `sx_job_valid` ? (12'd222, 0) : außen | `x_job_ready` (außen) | `bx_job_ready && !sx_job_valid` |
| `x_sb_valid`, `x_sb_data` | `xs_r` ? `sx_sb_*` : außen | `sx_sb_re` / `x_sb_re` (außen) | `bx_sb_re && xs_r` / `&& !xs_r`; `x_sb_idx` an beide |
| `x_out_ready` | `xs_r` ? `sx_out_ready` : außen | `sx_out_valid` / `x_out_valid` (außen) | `bx_out_valid && xs_r` / `&& !xs_r`; Daten, `last` an beide |
| `x_rom_en` | `!xs_r && x_rom_en` | `x_active` (außen) | `bx_active && !xs_r` |

Protokoll aus dem Code: `x_job_ready` ist kombinatorisch = Dekoder frei und kein eigener Bereich des Backends bereit (`:372-375, 406`; Sync-Info und RA gehen vor – `sx_job_valid` muss stehen bleiben, bis `sx_job_ready` kommt). Der Viterbi übernimmt den Auftrag im selben Takt (`:426-428`), `v_x_r` = 1 ab dem Folgetakt bis zum letzten Byte (`:544-553`); die erste Anforderung kommt frühestens im Folgetakt (`FN/rtl/hnap_viterbi27.v:153-156, 346-348`). `x_sb_re` mit `x_sb_idx[11:0]` = i, aufsteigend 0 … 443 (2 je Schritt), höchstens 8 offen (`hnap_viterbi27.v:26-30`); Antwort `x_sb_valid/x_sb_data[7:0]` in derselben Reihenfolge, Latenz ≥ 1 Takt, je Anforderung genau eine. Softbit i gehört zu Schritt t = i div 2, Strom i mod 2 (Strom 0 = Polynom 0x6D, `:75-76`), Kodebit c = 36·(i mod 2) + (t mod 36), Ringplatz = `sw_perm`[c] (§7.2). Ausgabe: 27 Bytes über `x_out_valid/x_out_data/x_out_last`, `sx_out_ready` = 1; das Bit von Schritt t steht in Byte t div 8, Bit 7 − (t mod 8) (`:15-17`). Blockbit b_(t mod 36) = Bit von Schritt t für t = 90 … 125 (SP `_zurueckverfolgen` mit t0 = 90 aus `viterbi_fest`); `block[35 − m]` = b_m. Dauer je Kandidat 1 138 Takte (Plan §1.3 Nr. 1).

### 5.3 Ausgänge von `ng_sw_rx`

| Signal | Breite | treibt → liest | Bedeutung | Zeitverhalten |
|---|---|---|---|---|
| `sw_fertig` | 1 | `ng_sw_rx` → `ng_rx_ctl` | Steuerbereich des Unterrahmens ausgewertet (auch ohne Treffer, auch bei Verlust) | Puls, genau einer je Form-1-Ereignis; nach dem letzten Kandidaten, **vor** dem Paket |
| `sw_satz` | [123:0] | `ng_sw_rx` → `ng_rx_ctl` | je DL-Schlitz k der Satz `[31k+30:31k]` = `{kennung[15:0], prozess[2:0], platz[2:0], neu, rv[1:0], stufe[3:0], art[1:0]}`; art 0 kein Empfang, 1 Zuteilung mit ek (Pakettyp 0), 2 mit `0xFFFF`/`0xFFFE` (Pakettyp 1) | Pegel, gültig ab `sw_fertig` bis zum nächsten angenommenen `sr_mess` (dort gelöscht) **(Z)**; `ng_rx_ctl` benutzt die Sätze nur mit seinem Merker `sw_gilt_r` (gesetzt bei `sw_fertig`, gelöscht beim nächsten Ereignis Steuerbereich und bei `rx_en` = 0) |
| `sw_sf` | [2:0] | `ng_sw_rx` → `ng_rx_ctl` | Unterrahmen, zu dem `sw_satz` gehört | wie `sw_satz`; `ng_rx_ctl` benutzt den Satz nur bei gleichem sf des Schlitzes |
| `ue_dlctrl`, `ue_dlctrl_stb` | [31:0], 1 | `ng_sw_rx` → Weiche in `ng_rx_chain` (Ausgänge `ue_dlctrl*` bei `sw_en` = 1; `hnap_slotctl` und der `sw_en` = 0-Zweig von `ng_rx_ctl` bleiben am Backend, `ng_rx_chain.v:543, 862`) → `ng_axil_regs`, `ng_tx_ctl` | alte Form (`FN/rtl/hnap_descr_crc.v:292`): `[7:0]` art je DL-Schlitz (`[2k+1:2k]`), `[11:8]` ODER der Masken aller Treffer mit R = 1 und Kennungsart 0, `[13:12]` 0, `[16]` 1, `[26:24]` sf, Rest 0 | Puls, **nachdem** `ng_rxq_pack.done` das Paket Typ 10 gemeldet hat (heute kam der Puls vor dem Paket, `hnap_descr_crc.v:24`) **(F)**: beim Interrupt steht das Paket in der RXQ |
| `k_req` / `k_start` **(Z, entschieden: ersetzt `sp_req`/`sp_start`)** | 1 / 1 | `ng_sw_rx` → `ng_rxq_pack` / zurück | Paket Typ 10 steht an / angenommen, Kopffelder `k_*` übernommen | `k_req` Pegel bis `k_start` (kombinatorischer Puls im Ruhezustand von `ng_rxq_pack`; Vorrang vor `start` und `v_start` von `ng_rx_ctl`). Solange `k_req` steht, meldet `ng_rxq_pack.idle` 0 – `ng_rx_ctl` startet dann nichts. Die Wahl zwischen den Paketen liegt in `ng_rxq_pack`, `ng_rx_chain` verdrahtet nur (keine Weiche über `h_*`); `k_done` = `ng_rxq_pack.done` |
| `cnt_treffer`, `cnt_leer` | 1, 1 | `ng_sw_rx` → `cnt_ng[0]`, `[1]` | je Treffer / je Auswertung ohne Treffer und ohne Verlust | Pulse |

- **Satzbildung:** Treffer mit R = 0 (`block[35]`) in Kandidatenfolge; Schlitz k mit Maskenbit `block[31 + k]`: art nach Kennungsart, stufe = `block[30:27]` (15 → art 0), rv = (0, 2, 3, 1)[`block[19:18]`] (PE:75), prozess = (`block[26:24]` + Zahl der gesetzten Maskenbits unter k) mod 8 (PE:73), kennung = K; C1: neu = 1, platz = 0. Der erste Treffer, der einen Schlitz zuteilt, gilt **(F)**. **(Z)** Ein Treffer mit Stufe 15 teilt keinen Schlitz zu und sperrt ihn nicht für ein späteres Wort (so das Modell `rahmen_fest_rx.steuer_saetze`; `ng_sw_rx` beim Zusammenbau angeglichen); der Satz eines nicht zugeteilten Schlitzes ist art 0, alle übrigen Felder 0, neu = 1.
- **Begleitung durch `ng_rx_ctl`:** `sr_mess` (Puls = `mess_valid` des Form-1-Auftrags, oder Auftrag verfallen/abgelehnt) mit `sr_fehl[2:0]` (0 gültig, 1 Fenster, 2 Stau, 3 Auftrag), `sr_frame[15:0]`, `sr_sf[2:0]`, `sr_maske[2:0]` (**(Z, entschieden)** Maske des Form-1-Auftrags: auch das Paket eines verlorenen Steuerbereichs trägt W5.maske; `sw_maske` mit `sw_start` überschreibt sie); bei 0 übernimmt `ng_sw_rx` `mess_dtheta/tau8/pg/pu/e_hi` (`ng_rx_chain.v:868-870`) für W2–W4. Bei `sr_fehl` ≠ 0 folgt sofort `sw_fertig` (alle art = 0) und das leere Paket.
- **`ng_rxq_pack`, zweiter Eingang (Z, wie gebaut):** `h_c` (1 = `0xA7`, 6 Kopfworte = `sw_en`; 0 = `0xA6` bitgleich; von `ng_rx_ctl.pk_c`), `h_w5[31:0]` (`pk_w5`); `v_start` (Puls bei `idle`, von `ng_rx_ctl.pv_start`): verlorener Datenschlitz – Paket mit `len` = 0 aus den Kopffeldern `h_*`, W2–W4 = 0, `crc_ok` = `syn_ok` = `durchlaeufe` = 0. Eingang von `ng_sw_rx` mit eigenen Kopffeldern `k_type[3:0]`, `k_frame[15:0]`, `k_sf[2:0]`, `k_cfo[31:0]`, `k_tau8` (s9), `k_rssi_e_hi[15:0]`, `k_pg[39:0]`, `k_pu[39:0]`, `k_w5[31:0]`, `k_len[5:0]` (Nutzbytes 0 … 40), `k_ok` (→ `crc_ok`), `k_its[5:0]` (→ `durchlaeufe`), übernommen mit `k_start`; W0.userid = W0.stufe = 0, W1.slot = W1.rv = 0, parity = `k_sf[0]`, syn_ok = 0; Bytes über `k_valid/k_ready/k_data[7:0]/k_last`, ohne CRC, ohne `cnt_ok/cnt_bad`. `done` wie heute. Der RXQ-Arbiter in `ng_core` bleibt (`ng_core.v`, Abschnitt RXQ).

## 6. `ng_rx_chain` und `ng_rx_ctl`

### 6.1 Kontextregister des UE-Empfangs (`ng_rx_chain`, eine Verbindung, ohne Kanalmittelung)
Register `kx_n_r[3:0]`, `kx_dth_r[31:0]`, `kx_cfr_r/kx_cfi_r` (s24), Reset 0, an `rst` (nicht `ng_rst`). Ausgänge `ktx_n` = `kx_n_r`, `ktx_dtheta` = `kx_dth_r`.

| Ereignis | Wirkung | Vorrang |
|---|---|---|
| `ng_kout_valid` bei `sw_en && role_rx` und Merker `kx_sw_r` = 0 | `kx_n_r/kx_dth_r/kx_cfr_r/kx_cfi_r` ← `kout_n/kout_dtheta/kout_cfr/kout_cfi` (`ng_rx_slot.v:160-166`; Form 0 und 1 gemeinsam) | 3 |
| Akquisition ohne bestehende Synchronisation = `ev_sync_gain` (`ng_rx_chain.v:661`; `FN/rtl/hnap_slotctl.v:453-457`) | `kx_n_r` ← 0 (Startwert ist dann `SYNC_CFO`, s. u.). Das Re-Sync je Rahmen (`sc_acq`, `hnap_slotctl.v:449`) lässt den Kontext stehen **(F)** – sonst liefe der Steuerbereich von Unterrahmen 1 in jedem Rahmen ohne Vorwissen | 2 |
| `ng_ktx_wr` / `ng_ktx_clr` | `kx_dth_r` ← `ng_ktx_wdata`, `kx_n_r` ← 1 / `kx_n_r` ← 0; beide setzen `kx_sw_r`; fallen beide in einen Takt, gilt das Schreiben **(Z)** | 1 (höchster) |
| Annahme eines Schlitzauftrags (`ng_sj_valid && ng_sj_ready`) | `kx_sw_r` ← 0 (im selben Takt gewinnt das Setzen): der Schlitz, der beim Schreiben lief, schreibt den Kontext nicht mehr fort **(F)** | – |

An `ng_rx_slot` (heute fest 0 bzw. `ng_sj_dtheta`, `ng_rx_chain.v:758-764, 777-778`): mit `kx_an` = `sw_en && role_rx && kx_n_r != 0`: `ktx_n` = `kx_an` ? `kx_n_r` : 0; `ktx_dtheta` = `kx_an` ? `kx_dth_r` : `ng_sj_dtheta` (UE: `SYNC_CFO`, BS: 0, `ng_rx_ctl.v:272, 294`); `ktx_cfr/cfi` = `kx_an` ? Register : 0; `ktx_e`, `ktx_nn`, `kin_hg` = 0, `job_mitteln` = 0 wie heute. BS: immer n = 0. Mit n ≥ 1 schätzt `ng_ref_est` Δθ nicht neu, sondern führt über die Steigung a nach (`ng_ref_est.v:6, 19-20`).

### 6.2 Wahl von Schlitz, Stufe, rv in `ng_rx_ctl` bei `sw_en` = 1 (bei 0: `ng_rx_ctl.v:270-304` unverändert)
- **UE:** Satz k = slot des Ereignisses, nur bei `sw_sf` = sf des Schlitzes und nach `sw_fertig` dieses Unterrahmens; art 0 → kein Auftrag. `sj_stufe` = stufe, Pakettyp 0/1 nach art, `W0.userid` = 0, W5.kennung/prozess aus dem Satz. `UE_ID`, `bc_stufe`, `dl_asg_r` wirken nicht.
- **BS:** Eintrag = `lat_rxd<bs_cur_sf[0]>[16·slot +: 16]` zum Ereignis (wie heute `asg_w`, `ng_rx_ctl.v:178-179`): stufe = `[15:12]` (15 → kein Auftrag), rv = `[11:10]` (**entschieden:** wirkt schon in C1 an Decoder und W1.rv, die Software schreibt in C1 immer rv = 0; Modell `rahmen_fest_rx.RV_BS_C1` = True), Pakettyp 4, `W0.userid` = `[3:0]`, W5.kennung = `{10'd0, [5:0]}`, `sj_kenn[7:4]` = `[3:0]`. `ctx_valid`, USERTAB und die UL-Nibbles wirken nicht.
- **Decoder (C1, `LDPC_H` = 1, `ng_core.v:94`):** `dj_rv` = rv aus Satz bzw. `[11:10]`; `dj_neu` = 1, `dj_platz` = 0 fest (heute `ng_rx_ctl.v:146-149`); W5 trägt neu = 1, sendungen = 0, platz = 0.
- **Verloren:** je angeordnetem Schlitz (UE: art ≠ 0, BS: stufe ≠ 15), der kein Datenpaket liefert, ein Paket mit `len` = 0 (§7.5) und ein Puls: `mess_fehl[0]` → `cnt_ng[2]`, verloren 1; `mess_fehl[1]` → `[3]`, 2; Auftrag verfallen/`sj_err` (`ng_rx_ctl.v:245, 311-313`) → `[4]`, 3; `dj_err`/fehlende Bankfreigabe (`:425-439`) → `[5]`, 4. Dieselben Ursachen beim Form-1-Auftrag zählen ebenfalls (ohne Datenpaket; das Paket Typ 10 trägt `verloren`). `err_slot` → `ERR_STATUS.budget` bleibt (`ng_rx_chain.v:913-914`). Bei `sw_en` = 0 nur die Pulse, kein Paket.

## 7. Formate

1. **Steuerwort, Format Z (PE:66-76), Bitlage (F):** 20 Nutzbit `n[19:0]`: `[19]` R (0 DL-Schlitze dieses Unterrahmens, 1 UL-Schlitze von UL m), `[18:15]` Maske (Bit 15 + k = Schlitz k), `[14:11]` Stufe 0…14, `[10:8]` HARQ-Prozess des ersten Schlitzes, `[7:4]` NDI (Bit 4 + k), `[3:2]` RV-Index, `[1:0]` F. `block[35:0]` = `{n, c}`, c = CRC16(n) ⊕ Kennung; CRC16: Polynom 0x1021, Register 0, die 20 Bit MSB zuerst, ohne Spiegelung/Schluss-XOR (SP `crc`, `steuerwort`). Kodebit-Eingang t = `block[35 − t]`.
2. **Ring (L = 72):** Ring[j] = e_j der Ratenanpassung für E = 72 (SP `anpassen(kodiere(block, "T2"), 72)`); Sendebits eines Kandidaten e_j = Ring[j mod 72]. Im Byte: Ringbit j = Bit (j mod 8) von Byte (j div 8), 9 Bytes, Bytes 9–15 des Platzes = 0. `sw_perm` (Kodebit c → Ringplatz, c = 36·Strom + k): Strom 0: 25, 7, 34, 16, 18, 0, 27, 9, 22, 4, 31, 13, 20, 2, 29, 11, 24, 6, 33, 15, 19, 1, 28, 10, 23, 5, 32, 14, 21, 3, 30, 12, 26, 8, 35, 17; Strom 1: dasselbe + 36. **Prüfvektor** (nachgerechnet mit den Funktionen aus SP, 0,13 s): n = `0x8A153`, Kennung `0x1234` → CRC16(n) = `0xED78`, block = `0x8A153FF4C`, Ringbytes `a9 52 de f8 37 1b ee cc 1c`; n = `0x48C24`, Kennung `0xFFFE` → block = `0x48C24192D`, Ring `ad 09 f4 75 0c 00 29 b7 6c`.
3. **`SW_TABp`** (0x1B0 + 4p): `[4k+2:4k]` kand, `[4k+3]` valid (k = 0…2), `[22:16]` ring_l = 72. kand: 0 SE0, 1 SE1, 2 SE2, 3 SE0+SE1 (AL2), 4 SE0+SE1+SE2 (AL3).
4. **`RX_DESCp_LO/_HI`** (0x1A0 + 8p, + 4): Schlitz s = 0, 1 in `_LO[15:0]`, `[31:16]`; s = 2, 3 in `_HI`; je `{stufe[15:12], rv[11:10], neu[9], platz[8:6], nutzer[5:0]}`, `0xF000` = kein Empfang.
5. **Paket `0xA7`:** W0–W4 wie `0xA6` (`ng_rxq_pack.v:179-182`), W0[31:24] = `0xA7`; **W5** = `{kennung[31:16], prozess[15:13], neu[12], sendungen[11:10], platz[9:7], verloren[6:4], 0, maske[2:0]}`. Verlorener Datenschlitz: `len` = 0, W1 mit frame/sf/slot/rv, `crc_ok` = `syn_ok` = `durchlaeufe` = 0, W2–W4 = 0 **(F)**, W0.type/stufe wie angeordnet.
6. **Paket Typ 10:** W0 = `{0xA7, 4'd10, 4'd0, 4'd0, len}`, `len` = 8·Treffer; W1 = `{frame, sf, 2'd0, 2'd0, Treffer ≥ 1, sf[0], 1'b0, Kandidatenzahl[5:0]}`; W2–W4 aus der SREF (bei verloren ≠ 0: 0); W5 = `{ek, 9'd0, verloren, 1'b0, maske}`. Je Treffer 8 Byte: Byte 0–3 = `block[7:0]` … `block[31:24]`, Byte 4 = `{4'd0, block[35:32]}`, Byte 5 = `{5'd0, kand}`, Byte 6 = `{6'd0, kennungsart}`, Byte 7 = 0.

## 8. C-Schnittstelle (C1.5 MAC, C1.10 Andockschicht)

```c
/* N/mac/src/ngm_typen.h, ngm_dci.c (C1.5) - nur <stdint.h>, kein PL-Header */
typedef struct { uint8_t r, maske, stufe, harq, ndi, rv, f; } ngm_sw;     /* Felder des Formats Z (§7.1), rv = RV-Index */
#define NGM_RING_BYTES 16u                                                /* Platz je Ring im TXMEM */
uint32_t ngm_dci_pack(const ngm_sw *w);                                   /* -> n[19:0] */
void     ngm_dci_unpack(uint32_t n, ngm_sw *w);
uint64_t ngm_dci_block(uint32_t n, uint16_t kennung);                     /* -> block[35:0] = {n, crc16(n) ^ kennung} */
uint16_t ngm_dci_kennung(uint64_t block);                                 /* crc16(block[35:16]) ^ block[15:0] */
unsigned ngm_dci_ring(uint64_t block, uint8_t ring[NGM_RING_BYTES]);      /* T2 umlaufend + Ratenanpassung; liefert L = 72 */

/* FN/sw/phy_pl.h, pl_common.c (C1.10) */
#ifndef HNAP_RXQ_C_MAGIC                 /* bis gen_regs_h.py den Abschnitt rxq_c ausgibt */
#define HNAP_RXQ_C_MAGIC        0xA7u
#define HNAP_RXQ_C_HEADER_WORDS 6u
#endif
enum { PL_VERL_GUELTIG = 0, PL_VERL_FENSTER, PL_VERL_STAU, PL_VERL_AUFTRAG, PL_VERL_DEKODER };
#define PL_RX_DESC_KEIN 0xF000u
/* pl_pkt (phy_pl.h:96-109): w[6]; 0xA7 setzt ng = 1 und c = 1 (sonst c = 0); neu: c, kennung, prozess, neu, sendungen,
 * platz, verloren, maske (aus HNAP_RXQ_NG_W5_*); HNAP_RXQ_TYPE_SW = 10 */
typedef struct { uint64_t block; unsigned kand, art; } pl_sw_treffer;
int      pl_read_pkt(pl_dev *dev, pl_pkt *p, uint32_t *level);            /* Aufruf unverändert (pl_common.c:197) */
unsigned pl_pkt_sw(const pl_pkt *p, pl_sw_treffer *t, unsigned max);      /* Typ 10: Treffer aus p->b, liefert ihre Zahl */
void     pl_write_ring(pl_dev *dev, unsigned par, unsigned k, const uint8_t ring[16]);   /* 4 Worte ab HNAP_TXMEM_OFFSET(par, 3) + 0x1C0 + 0x10*k */
uint32_t pl_sw_tab_wert(unsigned ring_l, const int kand[3]);              /* kand[k] < 0: Eintrag k ungültig */
void     pl_write_sw_tab(pl_dev *dev, unsigned par, uint32_t wert);
uint16_t pl_rx_desc_wert(unsigned stufe, unsigned rv, unsigned neu, unsigned platz, unsigned nutzer);
void     pl_write_rx_desc(pl_dev *dev, unsigned par, const uint16_t d[4]);               /* d[s] je UL-Schlitz, _LO dann _HI */
unsigned pl_ktx_lesen(pl_dev *dev, int32_t *dtheta);                      /* liefert n; *dtheta gilt nur bei n >= 1 */
void     pl_ktx_schreiben(pl_dev *dev, int32_t dtheta);                   /* setzt n = 1 */
void     pl_ktx_loeschen(pl_dev *dev);                                    /* NG_KTX_ST = 0x100 */
int      pl_c1_bitstrom(pl_dev *dev, uint32_t *features, uint32_t *version);   /* 1 = FEATURES[7] und VERSION >= 3.0 */
```

Reihenfolge je Lauf: **BS** nach `SF_TICK` für die Parität p des Ziel-Unterrahmens: `pl_write_ring` (je Eintrag), `pl_write_sw_tab`, `pl_write_rx_desc` (immer alle vier, sonst gilt der alte Wert weiter), Daten (`pl_write_txmem`, `pl_common.c:184`), `TX_DESCp`, `COMMIT[p]`; `ASSIGNp` bleibt 0. **UE** nach `IRQ_STATUS[2]`: RXQ leeren (das Paket Typ 10 dieses Unterrahmens ist da), R = 1-Treffer mit Kennungsart 0 → Block bauen, TXMEM, `TX_DESCp` (Stufe aus dem Steuerwort), `COMMIT[p]` mit p = sf[0] wie heute (`FN/sw/phy_pl_ue.c:234-275`). `NG_CFG` = `0x312` (hnap_ng), `SCHED.SCHED_SYM` = 50 (Plan §3). Die MAC ruft keine PL-Funktion; die Andockschicht reicht `ngm_sw`/Ringe/Pakete durch.

## 9. Was andere Pakete nachziehen müssen (nicht Teil von C1.4)

- **(Z) erledigt beim Zusammenbau:** `FN/tb/ap31` (alle Punkte der folgenden Zeile, dazu Modell und Prüfstand für die neuen Register, Latches, Pulse und Zähler; PASS), Sollwert `VERSION`/`FEATURES` in `N/tb/m2/run_m2.py` (neuer Prüfpunkt K2) und `N/tb/m1/run_m1.py`. **Offen für den Board-Bau:** `FN/board/hnap_top_bd.v` gibt seine eigene Vorgabe `VERSION` = `32'h0002_0000` an `ng_top` weiter – dort auf `32'h0003_0000` stellen, sonst meldet der Bitstrom 2.0 und `hnap_ng` startet nicht; die Modullisten `NG_MODULE` in `FN/board/scripts/build_hw.tcl:167` und `FN/tb/ap41/run_ap41.py:50` brauchen `ng_sw_rx`; `schlitz_form.hex` und `sw_perm.hex` kommen über `ng/rtl/rom/*.hex` schon mit (`build_hw.tcl:194`), fehlen aber in der Liste der Pflichtdateien (`:188-191`).
- **C1.9, `FN/tb/ap31`:** `check_yaml_arch.py:183` und `ap31_model.py:659` prüfen `VERSION` = `0x00020000`; die Bereichszeile `CNT_*` (`check_yaml_arch.py:73-76`) nimmt alle Register mit `CNT_` und muss auf ihren Adressbereich begrenzt werden; `ap31_model.py:634` (`reg_end == 0x154`), `:665` (Maske `0x30F`), `:261-262` (Zählerindex ab 0x100); `tb_ap31.v:126-166` schließt `ktx_dtheta`, `ktx_n`, `cnt_ng` und die neuen Ausgänge an; `run_ap31.sh:294, 298` (Mutanten auf `M_NG_CFG = 32'h0000_030F` und die `VERSION`-Zeile); `hdr_test.c:62`. Die Textanker der übrigen 17 Mutanten auf `ng_axil_regs.v` stehen unverändert.
- **Generator `FN/sw/tools/gen_regs_h.py`:** kennt `rxq_c` nicht; bis er `HNAP_RXQ_C_MAGIC`/`_HEADER_WORDS` ausgibt, gilt der `#ifndef`-Block aus §8. W5 und Typ 10 stehen schon in `hnap_regs.h` (`HNAP_RXQ_NG_W5_*`, `HNAP_RXQ_TYPE_SW`).
- **C1.2/C1.3 (Modelle):** `sw_perm.hex` = Tafel aus §7.2; Rechenvorschrift Softwert s6 → Ringsumme → u8; `symtab_ng2` mit den vier Worten aus §1; `rahmen_fest_rx` mit Paket Typ 10, W5 und den Verlustpaketen aus §7.5/§7.6; `N/tb/m2` bekommt einen neuen Sollwert für `VERSION` (Plan §5).
- ARCH §8 ist 67 Zeilen länger: die im Plan zitierten Stellen ARCH:1494-1515 stehen jetzt bei 1553-1575.
