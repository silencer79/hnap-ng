// ng_tx_ctl.v - Ablaufsteuerung der Sendekette von HNAP-NG (Kopie von fpga/rtl/hnap_tx_ctl.v, AP-22, ARCH §5.2.1,
//               §5.2.2, §6.4, §6.8 N1/N9/N11, §8.4; Aenderungen mit "// NG:" markiert, ng/fpga/einbau_plan.md §1.3)
//
// NG: Datenkanal sind die Symboltypen 11 NG_REF (erstes Symbol des Schlitzes, first_of_slot, ohne Zellen) und
// NG: 12 NG_DATA (13 Datensymbole, das letzte mit last_of_slot); Typ 2 DATA der alten Tabelle ist hier kein Kanal mehr
// NG: (symtab_ng1 enthaelt ihn nicht). Was sich gegenueber der Vorlage aendert:
// NG:   - Deskriptor-Byte {valid, stufe[3:0], rv[1:0], 0}; Coder-Auftrag cj_stufe[3:0], cj_rv[1:0] (ng_tx_coder ->
// NG:     ng_ldpc_enc), Mapper-Auftrag mj_stufe[3:0] (ng_mapper). Stufe 15 gilt als ungueltiger Deskriptor.
// NG:   - Latch-Punkt (UE), Sendeentscheidung und Coder-Auftrag des Datenschlitzes am lt-Zeitpunkt des NG_REF.
// NG:   - Zellen traegt erst das Symbol nach dem NG_REF: "codiert" wird deshalb am Auftrag des ERSTEN DATENSYMBOLS
// NG:     geprueft (tx_sym_start des NG_REF), nicht am ersten Symbol des Kanals. Frist des Coders = LATCH_LEAD
// NG:     Symbole + V ab dem lt-Ereignis des NG_REF: BS 2 * 68 Abtastwerte = 17 408 Takte bei CPS_MIN (UE dazu
// NG:     V = PTT.lead + 1 Abtastwerte), Bedarf <= 11 850 Takte (ng_tx_coder, Stufe 14). LATCH_LEAD >= 2 ist Pflicht.
// NG:   - mj_first = 1 am Datensymbol unmittelbar nach dem NG_REF (Zellen- und Bitzaehler des Schlitzes auf 0).
// NG:   - BS: NG_REF und NG_DATA werden wie alle Symbole des Subframes gesendet (oj_send = 1: Referenz und NG-Piloten
// NG:     auch in leeren Schlitzen), Zellen (oj_cells) nur bei gueltigem Deskriptor und codiertem Kanal.
// NG:     UE: nur zugewiesen UND gueltig (unveraendert); la_on fuer 11/12 wie bisher fuer DATA.
// NG: Die Bankregel (Schlitz s -> Bank s[0], naechster Auftrag der Bank erst nach dem letzten abgebildeten Symbol) und
// NG: alle Steuerkanaele (DLCTRL, Sync-Info, ULCTRL, RA) sind unveraendert.
// C3: STUFE 3 „Abbau“ (C3.19, c3_naht.md §8.3): Die alten Kanäle DLCTRL (Typ 3), Sync-Info (7), ULCTRL (8) und der
// C3: alte Association Request RA_REQ (9, Auftrag kind 5) sind entfernt, mit ihnen die Eingänge lat_assign0/1, lat_ulctrl,
// C3: die Ausgänge cj_assign, cj_ulctrl, la_ulctrl, lat_ucslot und die Bereiche DLCTRL, Sync-Info, ULCTRL 0/1 des
// C3: Bitspeichers. Einträge dieser Typen sind kein Kanal mehr (keine Zellen, kein Auftrag); als Sendesymbole für die
// C3: PTT-Vorschau zählen die Typen 1 … 9 weiter (e_txtype). symtab_ng4 enthält keinen dieser Typen: das Verhalten
// C3: mit ihr bleibt gleich. Was unten über diese Kanäle steht, gilt nur noch für die Geschichte.
//
// C1: Kanal "Steuerbereich" (ng/fpga/einbau_plan_c.md §2.1 Nr. 3, ng/fpga/c1_naht.md §1, §3), nur BS mit sw_en = 1:
// C1:   - Art-Bits ent[1:0] der Symboltafel: Art 1 an Typ 11/12 = Steuerbereich (symtab_ng2: DL 0 SE0 mit first, DL 1
// C1:     SE1, DL 2 SREF, DL 3 SE2 mit last). Jedes andere Art != 0 - auch Art 1 bei sw_en = 0, am UE oder an einem
// C1:     anderen Typ - wird wie LEER behandelt (Eintrag 0, Festlegung der Naht §1 Nr. 2). Mit symtab_ng1 (Art 0) und
// C1:     sw_en = 0 ist jeder Eintrag unverändert und das Modul bitgleich zum Stand M2.
// C1:   - Latch wie heute am lt-Punkt von DL 0 (lat_mask 0x1F; [4] latcht SW_TAB<p> -> lat_sw<p>, ng_axil_regs). Am
// C1:     lt-Punkt des Art-1-Eintrags mit first (SE0) Coder-Auftrag kind 6 (K_STEUER, eigener Bereich 7 = A_STEUER),
// C1:     wenn en[p] und mindestens ein Eintrag valid ist; zugleich die Überdeckung sd_se[{p, s}] = ein auswertbarer
// C1:     Eintrag (valid, kand <= 4, L != 0) überdeckt SE s (kand 0 SE0, 1 SE1, 2 SE2, 3 SE0+1, 4 SE0+1+2).
// C1:     cj_sw = lat_sw<par> des Auftrags (wie cj_assign).
// C1:   - Senden: SREF und die drei SE mit en[p] wie jedes Symbol des Unterrahmens (SREF = Referenz, SE mit den vier
// C1:     Piloten der Zeile = slot-Feld, ng_ofdm_tx). Zellen (oj_cells) nur in einem überdeckten SE bei kodiertem
// C1:     Bereich 7. Mapper-Auftrag: mj_kind 6, mj_slot = SE, mj_first = 1 in jedem SE, mj_stufe 0 (QPSK).
// C1:   - Frist: Bereich 7 muss bei der Auswertung von SE0 (tx_sym_start von DL 63 des Vorgänger-Unterrahmens) kodiert
// C1:     sein, sonst wird der Auftrag dort verworfen - auch wenn SE0 nicht überdeckt ist (wie ng/sim/rahmen_fest.py:
// C1:     eine Entscheidung je Unterrahmen) -, und jedes überdeckte SE sendet nur Piloten und gibt einen Puls
// C1:     err_vec[2]. Bereich 7 wird nach dem letzten SE (last) frei: mit Zellen nach dessen Mapper-Ende, ohne Zellen
// C1:     mit der Annahme seines Symbol-Auftrags (bzw. beim Zurückziehen wie bisher).
// C1:   - UE unverändert (ue_dlctrl/ue_dlctrl_stb liefert bei sw_en = 1 ng_sw_rx über die Weiche in ng_rx_chain).
// C1:     Neu nur der Ausgang ue_u2_akt = role_tx && (sd_data[2] || sd_data[6]): ein UL-Schlitz 2 ist zur Sendung
// C1:     entschieden und noch nicht zu Ende gesendet (Klasse KU, c1_naht.md §3; Pegel ab dem lt-Punkt des NG_REF
// C1:     von U2 bis zur Auswertung seines letzten Symbols).
//
// C2: Tonsymbole T1/T2 des UE (Typ 13, ng/fpga/c2_naht.md §2.3, §3.1, §3.2; Regel = ng/sim/ton_fest.py quittungsmaske):
// C2:   - ton_on = ton_en && sw_en && role_tx. Ein Eintrag Typ 13 bleibt nur mit ton_on, Art 0 und slot-Feld 0 (T1) oder
// C2:     1 (T2) stehen, sonst wird er LEER (Naht §1 Nr. 2). Ohne ton_on ist das Modul bitgleich zum Stand C1 (symtab_ng1/2
// C2:     enthalten keinen Typ 13; alle Merker und neuen Ausgänge bleiben 0).
// C2:   - Merker (gelöscht bei rst, tx_flush, ton_on = 0): Ereignis A = ue_dlctrl_stb: z[2:0] = (art D0..D2 == 1),
// C2:     ok[2:0] = 0, z3n = (art D3 == 1), sfm = ue_dlctrl[26:24], e23 = (art D2 != 0 oder art D3 != 0). q_ok_stb:
// C2:     Schlitz q <= 2: ok[q] = 1, wenn z[q] und q_ok_sf == sfm; Schlitz 3: ok3 = 1, wenn z3 und q_ok_sf == sf3.
// C2:     Nach Punkt B von T1 bei Art F: z[1:0] = 0. Nach Punkt B von T2: z, ok, e23 = 0, z3 = z3n, sf3 = sfm, ok3 = 0,
// C2:     z3n = 0. FESTLEGUNG: im selben Takt hat Ereignis A Vorrang vor B und B Vorrang vor q_ok (ein q_ok im Takt von B
// C2:     zählt für dieses B nicht, B wertet die Merker vor dem Takt aus).
// C2:   - Punkt P = pt-Ereignis des Tonsymbols (S_PT_W): UE_TON wird gelatcht (srton, qart), la_on = PTT-Spalte der Regel
// C2:     (mit ue_go und tx_enable), „SR nimmt teil“ (tsp) wird festgehalten (nur bei la_on). Mit la_on sperrt ein Merker
// C2:     tx_quiet bis zur Annahme (oder zum Zurückziehen) des Symbol-Auftrags; bei T2 setzt la_on ue_t2_akt (Klasse KT),
// C2:     gelöscht am Latch-Punkt mit lat_last (lt_sym = 63), bei tx_flush und ohne ton_on.
// C2:   - Punkt B = tx-Auswertung des Tonsymbols (S_TX_W, also tx_sym_start des Symbols davor): Maske nach der Regel mit
// C2:     dem bei P gelatchten UE_TON und den Merkern dieses Takts; Symbol-Auftrag mit oj_ent = Eintrag, oj_send =
// C2:     (mindestens ein Ton), oj_cells = 0, oj_ton (Töne 0 … 7), oj_sr (SR-Ton), oj_srton. Kein Coder-, Mapper-,
// C2:     Latch-Auftrag. Dazu ue_sr_done (Puls, wenn SR im Symbol steckt: Ton srton oder 2q* + 1), ue_ton_st
// C2:     ({t1_sr, t1_q[3:0], t2_sr, t2_q[7:0]}, neu je B) und n Pulse cnt_ton_tx nacheinander ab dem Takt nach B.
// C2:   - Regel (Naht §2.3): S = {q <= 1: z_q} in T1, {q <= 2: z_q} u {3: z3} in T2; srg = srton in 8 … 43.
// C2:       T1, Art F:      Quittung 2q* (+1 mit SR), wenn S != {} und alle ok; sonst SR-Ton; PTT !e23 & (S != {} | SR)
// C2:       T1, E/B/aus:    nur SR-Ton (sr & srg & sr_t1); PTT !e23 & SR
// C2:       T2, Art E:      2q je q in S mit ok; SR-Ton, wenn S != {} & sr & srg; PTT S != {}
// C2:       T2, Art B:      2q* (+1 mit SR), wenn alle ok; sonst SR-Ton; PTT S != {}
// C2:       T2, F/aus:      nichts.
// C2:     q* = kleinstes q in S. Höchstens 5 Töne. FESTLEGUNG: B sendet nur, wenn P die PTT angefordert hat (tp_r);
// C2:     ein zwischen P und B geändertes UE_TON wirkt erst am nächsten Tonsymbol.
// C2:   - Annahme an die Zeitbasis: P von T2 liegt nach B von T1 (PTT.lead + 1 < 16·68 Abtastwerte).
//
// C3: Kodierauftrag kind 7 „Block“, Kanäle Systemblock (BS) und Anfrage (UE) (ng/fpga/c3_naht.md §1 Nr. 4/5, §2.1-§2.3,
// C3: §7; Tafel symtab_ng4). Ohne Art 2/3 in der Tafel (symtab_ng1 … ng3) ist der Sendestrom bitgleich zum Stand C2.
// C3:   - Art-Maske: Art 2 (Systemblock) nur an der BS, Art 3 (Anfrage) nur am UE, beide nur mit sw_en = 1 und nur an
// C3:     Typ 11/12; sonst LEER (Naht §1 Nr. 4). e_blk = Eintrag des Kanals (Art 2 oder 3, schon maskiert). Blocksymbole
// C3:     zählen wie Datensymbole als NG-Symbole (e_ng): erstes Zellen-Symbol = Typ 12 nach dem Typ 11 (e_cfirst),
// C3:     mj_first nur dort, Pilotzeile aus dem Zähler m in ng_ofdm_tx, mj_stufe 0 (QPSK), mj_kind 7.
// C3:   - Systemblock (BS, DL-SF0 49 … 58): am lt-Punkt der Referenz (Typ 11, Art 2, first) mit dem gelatchten SW_TAB der
// C3:     Parität: Kanal aktiv (sd_sb) = en ∧ sb_valid; Zellen (sd_blk) und Coder-Auftrag kind 7, Schlitz 2 (cq) = en ∧
// C3:     sb_valid ∧ sb_l ≠ 0. FESTLEGUNG (Naht §2.2, §7 lassen „gesendet“ und „sb_l = 0“ offen): ein aktiver Kanal sendet
// C3:     Referenz und alle neun Blocksymbole mit Piloten, Zellen nur bei sd_blk und rechtzeitig kodiertem Bereich; ein
// C3:     inaktiver Kanal sendet keines der zehn Symbole (oj_send = 0, wie nicht gesendet; die Sendung des Unterrahmens
// C3:     läuft weiter, die alte Pilot-PN beginnt nicht neu).
// C3:   - Anfrage (UE, UL-SF0 53 … 57): gehört zum RA-Burst; gesendet mit sd_ra (Entscheidung am lt-Punkt von S0A wie
// C3:     heute). Am lt-Punkt der Referenz (Typ 11, Art 3, first): Coder-Auftrag kind 7, Schlitz 3, wenn sd_ra; Zellen
// C3:     (sd_blk) = sd_ra ∧ ra_l ≠ 0 (ra_l = UE_RACH[6:0]). FESTLEGUNG: mit ra_l = 0 läuft der Auftrag (der Coder endet
// C3:     ohne Bits, ue_ra_done kommt), Referenz und Blocksymbole gehen mit Piloten, ohne Zellen. ue_ra_done mit der
// C3:     Annahme des Auftrags kind 7 Schlitz 3 (Naht §7). Der Burst endet mit dem Eintrag last (57).
// C3:   - Der alte Auftrag kind 5 (Association Request) wird jetzt am lt-Punkt des Eintrags Typ 9 (RA_REQ, first;
// C3:     UL-SF0 53 in symtab_ng1 … ng3) gestellt statt am lt-Punkt von S0A (Naht §0 Nr. 19: „ausgelöst nur von einem
// C3:     Tafeleintrag Typ 9“), wenn der Burst an S0A entschieden ist. Die Sendeentscheidung bleibt bei S0A. Folge
// C3:     gegenüber C2: Annahme des Auftrags und ue_ra_done kommen drei Symbole später (vor der Auswertung von RA_REQ
// C3:     bleiben >= 68 + PTT.lead + 1 Abtastwerte, Coder < 1 000 Takte); Sendestrom und Auftragsfolge bleiben gleich.
// C3:   - Bereich des Bitspeichers: kind 7 teilt die Buchführung mit dem alten RA (A_RACH, Kennung {Parität, 00}); beide
// C3:     kommen nie in derselben Tafel vor, der Bitspeicher selbst ist getrennt (ng_tx_coder: 9472 … bzw. 10240 …).
// C3:   - Frist und Verwerfen wie beim Datenschlitz: kodiert sein muss der Bereich bei der Auswertung des ersten
// C3:     Blocksymbols; sonst wird der Auftrag verworfen (tx_kill) und jedes Blocksymbol mit Zellen gibt err_vec[2] und
// C3:     sendet nur Piloten. Der Bereich wird nach dem letzten Blocksymbol frei (mit Zellen nach dessen Mapper-Ende,
// C3:     ohne Zellen mit der Annahme des Symbol-Auftrags, zurückgezogen beim nächsten tx_sym_start).
// C3:   - Neue Ausgänge: ue_u1_akt = role_tx ∧ (sd_data[1] ∨ sd_data[5]) (UL-Schlitz 1 zur Sendung entschieden; Pegel
// C3:     wie ue_u2_akt, Naht §4.1); cnt_sb_tx (BS) = Puls mit der Annahme des Symbol-Auftrags des letzten Blocksymbols
// C3:     eines Systemblocks mit Zellen. Neuer Eingang ra_l (Ringlänge der Anfrage, UE_RACH[6:0]; nicht in der Naht,
// C3:     intern zwischen ng_tx_top und ng_tx_ctl).
// C3:   - Zeit (Bericht C3.10; ng/stand/c2_bau/reports/wege_checkpoint.txt): (a) Die Auswahl des gelatchten Deskriptors
// C3:     und des gelatchten SW_TAB nach (Parität, Schlitz) des Eintrags (desc_of, c_swv) liegt jetzt in Registern
// C3:     c_desc_r/c_swv_r/c_sbl_r (dieses: sb_l != 0), die jeden Takt neu laden; die Entscheidung S_LT_C liest die
// C3:     Register. Das Verhalten bleibt gleich: S_LT_C kommt drei Takte nach S_LT_W; cur_ent_r/cur_sf_r stehen seit
// C3:     S_LT_W bzw. davor, lat_desc<p>
// C3:     und lat_sw<p> ändern sich nur im Takt nach lat_stb (ng_axil_regs), und lat_stb kommt aus S_LT_W – im Takt vor
// C3:     S_LT_C haben die Register also schon die Werte, die S_LT_C bisher kombinatorisch las. Damit liegt zwischen
// C3:     lat_ucslot (= cur_ent_r[6]) bzw. lat_desc und den Einträgen cq_mem kein Auswahlnetz mehr (C2: 7 Stufen,
// C3:     +0,216 ns). (b) Die Art-Maske liest Rolle und Schalter aus eigenen Registern cf_bs_r = sw_en ∧ ¬role_tx,
// C3:     cf_ue_r = sw_en ∧ role_tx, cf_ton_r = ton_en ∧ sw_en ∧ role_tx statt aus ng_axil_regs (C2: r_ng_cfg[4] ->
// C3:     cq_val_r, 9 Stufen, +0,445 ns). Sie folgen NG_CFG/ROLE einen Takt später; die Software schreibt beide nur vor
// C3:     CTRL (pl_init_common), bei unveränderten Werten ist das Verhalten an den Ports gleich. ton_on für die Merker
// C3:     bleibt kombinatorisch. Ab Stufe 2 ist sw_en fest 1 (Naht §1 Nr. 2), der Weg von r_ng_cfg[4] entfällt ganz.
//
// C4.9: Kanal „Sondierung“ des UE (Typ 14, ng/fpga/c4_naht.md §2.2, §5.1 mit §17 B14/B23; Tafel symtab_ng5 UL 32):
// C4.9:   - Ein Eintrag Typ 14 bleibt nur mit ton_on (wie Typ 13, Register cf_ton_r) stehen, sonst LEER (also an der BS
// C4.9:     immer LEER). Ohne Typ 14 in der Tafel oder ohne ton_on ist das Modul bitgleich zum Stand C4a; die neuen
// C4.9:     Ausgänge bleiben 0.
// C4.9:   - Punkt P = pt-Ereignis des Typ-14-Symbols: ue_ton[10] (UE_TON.sond) wird abgetastet; la_on = sp = sond ∧ ue_go
// C4.9:     ∧ tx_enable. Mit sp: ue_sond_akt (Klasse KS) = 1 bis zum Latch-Punkt mit lat_last (lt_sym = 63), gelöscht auch
// C4.9:     bei tx_flush und ohne ton_on (wie ue_t2_akt, §17 B14); tx_quiet gesperrt bis zur Annahme des Symbol-Auftrags.
// C4.9:   - Punkt B = tx-Auswertung des Typ-14-Symbols: Symbol-Auftrag oj_ent = Eintrag, oj_send = sp, oj_cells = 0 (kein
// C4.9:     Coder-, Mapper-, Latch-Auftrag); ue_sond_done = Puls bei sp (löscht UE_TON.sond, zählt CNT_SOND),
// C4.9:     ue_sond_st = sp (Register, neu je B). Ein zwischen P und B geändertes sond wirkt erst am nächsten Typ-14-Symbol.
// C4.9:     ng_ofdm_tx sendet das Referenzsymbol des Typs 11 ohne tx_first und ohne den Zähler m zu ändern.
//
// Bedient drei Zeitlinien von hnap_timebase (alle Ereignisse gelten mit tb_stb):
//   lt  Latch-Vorschau (LATCH_LEAD Symbole + V vor tx): Latch-Punkte an hnap_axil_regs, Sendeentscheidung je
//       Kanal, Coder-Auftrag je Kanal (ng_tx_coder).       NG: Modulname
//   pt  PTT-Vorschau (68 + V vor tx): Antwort la_stb/la_on/la_ulctrl an hnap_ptt (vor dem naechsten tb_stb).
//   tx  Sendezeitbasis: auf tx_sym_start von Symbol p der Symbol-Auftrag fuer Symbol p + 1 an hnap_ofdm_tx
//       und, einen Takt nach dessen Annahme, der Mapper-Auftrag (hnap_mapper, sym_done = cell_end).
// Jedes Ereignis schlaegt den Eintrag seines Symbols in der Sende-Symboltabelle nach (ein Port, nacheinander
// lt, pt, tx; ARCH §6.8 N9). Ein Kanal beginnt an einem Eintrag mit first_of_slot und endet an einem mit
// last_of_slot (Kanal-Typen NG_REF/NG_DATA, DLCTRL, SYNCINFO, ULCTRL, RA_REQ); der RA-Burst beginnt am Eintrag S0A.
// NG: (in der Zeile darueber NG_REF/NG_DATA statt DATA)
//
// BS (role_tx = 0): ein Latch-Punkt je Subframe N bei lt_sym == 0 (ARCH §8.4): lat_par = N % 2,
//   lat_mask = 0x1F, lat_last = 1, lat_need = tx_enable; en[p] = tx_enable gilt fuer den ganzen Subframe und
//   wird mit dem Auftrag fuer Symbol 63 verbraucht (ohne Latch-Punkt wird der Subframe nicht gesendet).
//   Gesendet wird dann jedes Symbol (Piloten auch in leeren Slots; DLCTRL aus lat_assign<p>, ohne COMMIT also
//   mit Null-Zuweisungen; Sync-Block in Subframe 0 mit BS_SYNCINFO), Datenslot s mit Zellen nur bei gueltigem
//   Deskriptor in lat_desc<p>.
// UE (role_tx = 1): ein Latch-Punkt je Datenslot (Maske 1 << s) bzw. ULCTRL-Symbol (Maske 0x20, lat_ucslot) am
//   lt-Zeitpunkt seines ersten Symbols mit lat_need = zugewiesen; bei lt_sym == 63 einer mit lat_last = 1.
//   Zugewiesen: das zuletzt dekodierte DLCTRL dieser Paritaet (ue_dlctrl_stb, ue_dlctrl[24] = Paritaet) gehoert
//   zu diesem Subframe (ue_dlctrl[26:24] == sf), crc_ok ([16]) und weist den Slot ([11:8]) bzw. den ULCTRL
//   ([13:12]) zu; es verfaellt mit dem lat_last seiner Paritaet. Gesendet wird ein Kanal nur, wenn zugewiesen
//   UND Deskriptor gueltig (lat_desc<p>; lat_ulctrl valid/slot/parity) UND tx_enable UND die Sendezeitbasis
//   freigegeben ist (ue_go: epoch_valid = 1 und tx_pend = 0 galten erstmals, ARCH §6.8 N11; ausgewertet je tb_stb,
//   wenn die Epoche schon beim vorigen tb_stb galt - tx_pend folgt der Epoche erst nach <= 33 Takten). Der Latch loescht
//   den Deskriptor immer (ein Slot wird nie zweimal gesendet, ARCH §11 Nr. 18).
//   RA-Burst (S0A, S0B, S1, RA_REQ): nur bei UE_RACH.send_ra (ue_rach[16]), entschieden am lt-Zeitpunkt des
//   S0A-Symbols; ue_ra_done pulst mit der Annahme des RACH-Auftrags durch den Coder (loescht send_ra).
//
// Coder-Auftraege (docs/abweichungen/ap20.md §1, §2): je zu sendendem Kanal einer, in der Reihenfolge der
//   lt-Ereignisse (FIFO, 4 Plaetze). Bereiche des Bitspeichers: Bank 0/1 (Datenslot s -> Bank s[0]), DLCTRL,
//   Sync-Info, ULCTRL 0, ULCTRL 1, RACH. Ein Auftrag startet erst, wenn sein Bereich frei ist, d. h. das letzte
//   Symbol des vorigen Kanals dieses Bereichs abgebildet ist (Bankregel). src_assign = lat_assign<par>,
//   src_ulctrl = beim Latch kopiertes lat_ulctrl[23:0].
//   Ist ein Kanal beim Auftrag seines ersten Symbols nicht codiert (Budgetfehler, err_vec[2]), wird er ohne
//   Zellen gesendet und sein Coder-Auftrag verworfen (aus der FIFO entfernt bzw. Ergebnis verworfen).
// Symbol-Auftrag (hnap_ofdm_tx, docs/abweichungen/ap21.md A1/A2): job_ent = Tabelleneintrag, job_send,
//   job_cells. War die Sendung seit dem letzten gesendeten Symbol abgeschaltet (BS: en[p] = 0; UE:
//   tx_enable = 0 oder ue_go = 0), setzt der naechste gesendete Auftrag zusaetzlich Bit 4 (pn_reset): die
//   Pilot-PN beginnt wie bei der Referenz nach dem Start frisch. Ein bis zum naechsten tx_sym_start nicht
//   angenommener Auftrag wird zurueckgezogen (err_vec[1]); er wuerde sonst ein Symbol zu spaet gesendet.
// Mapper-Auftrag: sym_ent, sym_en = 1, sym_first = first_of_slot, sym_kind, sym_stufe (lat_desc<p>[8s+6:8s+3]),
//   sym_slot; nur wenn der Kanal codiert ist.
//   NG: sym_stufe statt sym_mcs; bei NG_DATA ist sym_first = "Symbol nach dem NG_REF" (siehe oben).
//
// tx_quiet (an hnap_timebase): UE, kein Kanal zum Senden entschieden, kein Coder-Auftrag offen, kein
//   Bitspeicher-Bereich belegt, kein gesendeter Symbol-Auftrag offen, kein COMMIT anstehend.
// tx_flush (tx_jump_big | tb_restart der Zeitbasis): verwirft alle Kanalzustaende.
//
// Fehler (err_vec, Ein-Takt-Pulse; err_budget = ODER, an ERR_STATUS.budget):
//   0 hnap_ofdm_tx.err_underrun   1 Symbol-Auftrag nicht rechtzeitig angenommen   2 Kanal mit Zellen nicht
//   rechtzeitig codiert   3 Coder-FIFO voll   4 Coder err   5 Mapper sym_ovr   6 hnap_ofdm_tx.err_cell
//   7 hnap_ofdm_tx.err_fft_ovf
`timescale 1ns/1ps
`default_nettype none

module ng_tx_ctl (                         // NG: Modulname
    input  wire        clk,
    input  wire        rst,                // synchron, aktiv 1
    // ---- Konfiguration ----------------------------------------------------------------------------------
    input  wire        role_tx,            // ROLE[0]: 0 = BS, 1 = UE
    input  wire        tx_enable,          // CTRL[2]
    input  wire [1:0]  commit_pending,     // hnap_axil_regs (nur fuer tx_quiet)
    input  wire        sw_en,              // C1: NG_CFG[4]: Art-1-Einträge sind der Kanal "Steuerbereich" (nur BS)
    input  wire        ton_en,             // C2: NG_CFG[6] (in ng_core mit NG_CFG[4] verundet): Typ 13 = Tonsymbol (UE)
    input  wire [10:0] ue_ton,             // C2: UE_TON {srton[5:0], qart[1:0], sr_t1, sr}, abgetastet am Punkt P;
                                           // C4.9: [10] sond, abgetastet am Punkt P des Typ-14-Symbols
    // ---- Zeitbasis (gueltig mit tb_stb) ---------------------------------------------------------------
    input  wire        tb_stb,
    input  wire        tx_sym_start,
    input  wire [15:0] tx_frame,
    input  wire [2:0]  tx_sf,
    input  wire [5:0]  tx_sym,
    input  wire        pt_sym_start,
    input  wire [2:0]  pt_sf,
    input  wire [5:0]  pt_sym,
    input  wire        lt_sym_start,
    input  wire [2:0]  lt_sf,
    input  wire [5:0]  lt_sym,
    input  wire        tx_flush,
    input  wire        epoch_valid,
    input  wire        tx_pend,
    output wire        tx_quiet,
    // ---- PTT-Vorschau (hnap_ptt) ------------------------------------------------------------------------
    output reg         la_stb,
    output reg         la_on,
    // ---- Symboltabelle, Port tx (hnap_symtab mit role_ue = role_tx) -------------------------------------
    output reg         st_req,
    output reg  [2:0]  st_sf,
    output reg  [5:0]  st_sym,
    input  wire        st_valid,
    input  wire [11:0] st_ent,
    // ---- Latch-Punkte (hnap_axil_regs) ------------------------------------------------------------------
    output reg         lat_stb,
    output reg         lat_par,
    output reg  [5:0]  lat_mask,
    output reg         lat_last,
    output reg         lat_need,
    input  wire [31:0] lat_desc0,
    input  wire [31:0] lat_desc1,
    input  wire [27:0] lat_sw0,            // C1: gelatchtes SW_TAB0: [18:12] L, Eintrag k: [4k+3] valid, [4k+2:4k] kand;
                                           // C3: [19] sb_valid, [27:20] sb_l (c3_naht.md §7)
    input  wire [27:0] lat_sw1,            // C1: gelatchtes SW_TAB1 (C3: 28 bit)
    input  wire        send_ra,            // UE_RA[16] (C3 Stufe 3: war UE_RACH)
    input  wire [6:0]  ra_l,               // C3: UE_RA[6:0] = Ringlänge der Anfrage (hier nur: L != 0)
    output reg         ue_ra_done,
    input  wire        ue_dlctrl_stb,
    input  wire [31:0] ue_dlctrl,
    output wire        ue_u2_akt,          // C1: UE: UL-Schlitz 2 zur Sendung entschieden (Klasse KU, Pegel)
    output wire        ue_u1_akt,          // C3: UE: UL-Schlitz 1 zur Sendung entschieden (Pegel, an ng_rx_ctl)
    output reg         cnt_sb_tx,          // C3: BS: Systemblock mit Zellen gesendet (Puls, -> cnt_inc[4] ab Stufe 2)
    // ---- C2: Töne (c2_naht.md §3.1) ---------------------------------------------------------------------
    input  wire        q_ok_stb,           // C2: DL-Datenpaket Typ 0 mit crc_ok = 1 (ng_rx_chain, Puls)
    input  wire [1:0]  q_ok_slot,          // C2: sein Schlitz D0 … D3
    input  wire [2:0]  q_ok_sf,            // C2: sein Unterrahmen
    output reg         ue_sr_done,         // C2: Puls am Punkt B: SR steckt im Tonsymbol (löscht UE_TON.sr)
    output reg  [13:0] ue_ton_st,          // C2: {t1_sr, t1_q[3:0], t2_sr, t2_q[7:0]} -> UE_TON[29:16]
    output wire        ue_t2_akt,          // C2: PTT für T2 angefordert (Klasse KT, Pegel)
    output wire        cnt_ton_tx,         // C2: je gesendetem Ton ein Puls (nacheinander, nach Punkt B)
    // ---- C4.9: Sondierung (c4_naht.md §5.1) -------------------------------------------------------------
    output reg         ue_sond_done,       // C4.9: Puls am Punkt B: Sondierung im Symbol (löscht UE_TON.sond, CNT_SOND)
    output reg         ue_sond_st,         // C4.9: das zuletzt ausgewertete Typ-14-Symbol wurde gesendet (UE_TON[30])
    output wire        ue_sond_akt,        // C4.9: Klasse KS (Pegel von P bis zum Latch-Punkt mit lat_last)
    // ---- Coder-Auftrag (ng_tx_coder) --------------------------------------------------------------------
    output wire        cj_valid,
    input  wire        cj_ready,
    output wire [2:0]  cj_kind,
    output wire [3:0]  cj_stufe,           // NG: Stufe des Datenschlitzes (war cj_mcs[2:0])
    output wire [1:0]  cj_rv,              // NG: Redundanzversion des Datenschlitzes (Stufe A: 0)
    output wire        cj_par,
    output wire [1:0]  cj_slot,
    output wire [27:0] cj_sw,              // C1: lat_sw<par> des Auftrags kind 6 (an ng_tx_coder.src_sw); C3: 28 bit
                                           // C3: (kind 7 Schlitz 2 liest sb_l = [27:20])
    input  wire        c_done,
    input  wire        c_err,
    // ---- Mapper-Auftrag (hnap_mapper fuer die Steuerkanaele, ng_mapper fuer NG_DATA) --------------------
    output reg         mj_start,
    output reg  [11:0] mj_ent,
    output reg  [2:0]  mj_kind,
    output reg  [3:0]  mj_stufe,           // NG: war mj_mcs[2:0]
    output reg  [1:0]  mj_slot,
    output reg         mj_first,
    input  wire        m_busy,
    input  wire        m_done,
    input  wire        m_ovr,
    // ---- Symbol-Auftrag (hnap_ofdm_tx) ------------------------------------------------------------------
    output wire        oj_valid,
    input  wire        oj_ready,
    output reg  [11:0] oj_ent,
    output reg         oj_send,
    output reg         oj_cells,
    output reg  [7:0]  oj_ton,             // C2: Typ 13: Quittungstöne 0 … 7 (Bit t), gültig wie oj_ent
    output reg         oj_sr,              // C2: Typ 13: SR-Ton senden
    output reg  [5:0]  oj_srton,           // C2: Typ 13: Nummer des SR-Tons
    input  wire        o_underrun,
    input  wire        o_err_cell,
    input  wire        o_fft_ovf,
    // ---- Status -----------------------------------------------------------------------------------------
    output reg         err_budget,
    output reg  [7:0]  err_vec,
    output reg         ord_stb,            // Puls: Symbol-Auftrag angenommen (Beobachtung)
    output reg  [15:0] ord_frame,          // Zielsymbol des zuletzt berechneten Auftrags
    output reg  [2:0]  ord_sf,
    output reg  [5:0]  ord_sym,
    output wire [2:0]  cq_level            // Fuellstand der Coder-FIFO (Beobachtung)
);
    // ------------------------------------------------------------------ Konstanten
    localparam [3:0] T_LEER = 4'd0, T_S0A = 4'd4, T_S0B = 4'd5, T_S1 = 4'd6,  // C3 Stufe 3: T_DLCTRL 3, T_SYNCINFO 7, T_ULCTRL 8 entfallen
                     T_RA_REQ = 4'd9,                          // C3 Stufe 3: nur noch Obergrenze der Sendesymbole (e_txtype)
                     T_NG_REF = 4'd11, T_NG_DATA = 4'd12;      // NG: neue Typen; T_DATA = 2 entfaellt als Kanal
    localparam [3:0] T_TON = 4'd13;                            // C2: Tonsymbol T1 (slot 0) / T2 (slot 1)
    localparam [3:0] T_SOND = 4'd14;                           // C4.9: Sondiersymbol (UE, UL 32)
    localparam [2:0] K_DLSLOT = 3'd0, K_ULSLOT = 3'd3,        // C3 Stufe 3: K_DLCTRL 1, K_SYNCINFO 2, K_ULCTRL 4 entfallen
                     K_KEIN = 3'd5;                            // C3 Stufe 3: Art eines Eintrags ohne Kanal (war K_RACH, gleicher Wert)
    localparam [2:0] K_STEUER = 3'd6;                          // C1: Steuerworte
    localparam [2:0] K_BLOCK = 3'd7;                           // C3: Block (Systemblock, Anfrage)
    localparam [2:0] A_RACH = 3'd6;                            // C3 Stufe 3: A_DLCTRL 2, A_SYNC 3, A_ULC0 4 entfallen
    localparam [2:0] A_STEUER = 3'd7;                          // C1: Bitspeicher 9728 ... 9967 (ng_tx_coder)
    localparam [1:0] AS_FREE = 2'd0, AS_CODING = 2'd1, AS_CODED = 2'd2;
    localparam [2:0] S_IDLE = 3'd0, S_LT_W = 3'd1, S_LT_B = 3'd2, S_LT_C = 3'd3, S_PT_W = 3'd4,
                     S_TX_W = 3'd5;

    // ------------------------------------------------------------------ Hilfsfunktionen
    // Bereich des Bitspeichers je Kanal (Bank 0/1, Steuerworte, Block; C3 Stufe 3: ohne DLCTRL, Sync-Info, ULCTRL 0/1)
    function [2:0] area_of;
        input [2:0] kind;
        input       slot0;
        begin
            case (kind)
                K_DLSLOT, K_ULSLOT: area_of = {2'b00, slot0};
                K_STEUER:           area_of = A_STEUER;                 // C1
                K_BLOCK:            area_of = A_RACH;                   // C3: Buchführung mit dem alten RA geteilt
                default:            area_of = A_RACH;
            endcase
        end
    endfunction

    // C1: Steuerelemente eines Kandidaten (Bit s = SE s; c1_naht.md §3, §7.3); kand 5 ... 7: keins (übergangen)
    function [2:0] se_of;
        input [2:0] kand;
        begin
            case (kand)
                3'd0:    se_of = 3'b001;
                3'd1:    se_of = 3'b010;
                3'd2:    se_of = 3'b100;
                3'd3:    se_of = 3'b011;
                3'd4:    se_of = 3'b111;
                default: se_of = 3'b000;
            endcase
        end
    endfunction

    // Kennung eines Kanals in seinem Bereich: {Paritaet, Slot}
    function [2:0] tag_of;
        input [2:0] kind;
        input       par;
        input [1:0] slot;
        begin
            case (kind)
                K_DLSLOT, K_ULSLOT: tag_of = {par, slot};          // C3 Stufe 3: ohne K_ULCTRL
                default:            tag_of = {par, 2'b00};
            endcase
        end
    endfunction

    // Deskriptor-Byte {valid, stufe[3:0], rv[1:0], 0} des Slots      // NG: war {valid, mcs[2:0], 4'b0}
    function [7:0] desc_of;
        input [31:0] d0;
        input [31:0] d1;
        input        par;
        input [1:0]  slot;
        reg   [31:0] d;
        begin
            d = par ? d1 : d0;
            desc_of = d[8 * slot +: 8];
        end
    endfunction

    // Kanal-Art eines Tabelleneintrags
    function [2:0] kind_of;
        input [3:0] typ;
        input       ue;
        begin
            case (typ)
                T_NG_REF, T_NG_DATA: kind_of = ue ? K_ULSLOT : K_DLSLOT;      // NG: war T_DATA
                default:    kind_of = K_KEIN;                                  // C3 Stufe 3: ohne DLCTRL, Sync-Info, ULCTRL
            endcase
        end
    endfunction

    // ------------------------------------------------------------------ Zustaende
    // je Paritaet p bzw. Bereich a als Vektor: [p], [{p, slot}], [2a +: 2], [3a +: 3]
    reg  [1:0]  en_r;                     // BS: Subframe der Paritaet wird gesendet
    reg  [7:0]  sd_data_r;                // Datenslot wird mit Zellen gesendet
    reg  [1:0]  sd_ra_r;                  // RA-Burst wird gesendet (UE)
    reg  [1:0]  asg_v_r;                  // UE: DLCTRL der Paritaet gespeichert
    reg  [5:0]  asg_sf_r;
    reg  [7:0]  asg_ul_r;
    reg  [15:0] ast_r;                    // Bereichszustand            C1: 8 Bereiche (war [13:0], 7 Bereiche)
    reg  [23:0] atag_r;                   // Kanal im Bereich           C1: war [20:0]
    reg  [7:0]  sd_se_r;                  // C1: BS: SE {Parität, SE} trägt Zellen (Überdeckung aus lat_sw)
    reg  [1:0]  sd_sb_r;                  // C3: BS: Systemblock der Parität aktiv (Referenz und Blocksymbole gesendet)
    reg  [1:0]  sd_blk_r;                 // C3: Blocksymbole der Parität tragen Zellen (Systemblock bzw. Anfrage, L != 0)
    reg         ord_sb_r;                 // C3: wartender Symbol-Auftrag = letztes Blocksymbol eines Systemblocks mit Zellen
    reg         cf_bs_r;                  // C3 (Zeit): sw_en && !role_tx (Art 1, 2 erlaubt)
    reg         cf_ue_r;                  // C3 (Zeit): sw_en && role_tx (Art 3 erlaubt)
    reg         cf_ton_r;                 // C3 (Zeit): ton_en && sw_en && role_tx (Typ 13 erlaubt)
    reg  [7:0]  c_desc_r;                 // C3 (Zeit): desc_of(lat_desc0, lat_desc1, c_par, c_slot), jeden Takt geladen
    reg  [19:0] c_swv_r;                  // C3 (Zeit): (c_par ? lat_sw1 : lat_sw0)[19:0], jeden Takt geladen
    reg         c_sbl_r;                  // C3 (Zeit): sb_l != 0 derselben Auswahl, jeden Takt geladen
    reg        ue_go_r;
    reg        ev_seen_r;              // epoch_valid beim vorigen tb_stb
    reg        pn_fresh_r;
    reg        ng_first_r;             // NG: das zuletzt ausgewertete tx-Symbol war NG_REF
    // C2: Töne (Kopf, c2_naht.md §3.2)
    reg  [2:0] tz_r;                   // z[2:0]: D0 … D2 von DL K mit der EK zugeteilt, noch nicht gemeldet
    reg  [2:0] tok_r;                  // ok[2:0]: Paket dazu mit crc_ok
    reg        tz3n_r;                 // D3 von DL K zugeteilt (rückt mit B von T2 nach z3)
    reg        tz3_r;                  // D3 von DL K - 1 zugeteilt
    reg        tok3_r;                 // dessen Paket mit crc_ok
    reg  [2:0] tsfm_r;                 // sf des Ereignisses A
    reg  [2:0] tsf3_r;                 // sf von D3 (DL K - 1)
    reg        te23_r;                 // in DL K ist D2 oder D3 irgendwie zugeteilt (sperrt T1)
    reg  [7:0] tut_r;                  // bei P gelatcht: {srton[5:0], qart[1:0]}
    reg        tp_r;                   // P hat die PTT für das Tonsymbol angefordert
    reg        tsp_r;                  // SR nimmt am Tonsymbol teil (nur mit tp_r)
    reg        tq_r;                   // sperrt tx_quiet von P bis zur Annahme des Symbol-Auftrags
    reg        t2_akt_r;               // ue_t2_akt
    reg  [3:0] tcnt_r;                 // noch auszugebende Pulse cnt_ton_tx
    reg        ord_ton_r;              // der wartende Symbol-Auftrag ist ein Tonsymbol (C4.9: oder ein Sondiersymbol)
    // C4.9: Sondierung
    reg        sp_r;                   // P hat die Sondierung angefordert (la_on)
    reg        sond_akt_r;             // ue_sond_akt

    // Ereignisse
    reg        ev_lt_r, ev_pt_r, ev_tx_r;
    reg  [2:0] ev_lt_sf_r, ev_pt_sf_r;
    reg  [5:0] ev_lt_sym_r, ev_pt_sym_r;
    reg [15:0] ev_q_frame_r;
    reg  [2:0] ev_q_sf_r;
    reg  [5:0] ev_q_sym_r;

    // Nachschlage-Ablauf
    reg  [2:0] ph_r;
    reg  [2:0] cur_sf_r;
    reg  [5:0] cur_sym_r;
    reg [11:0] cur_ent_r;
    reg        cur_asg_r;              // UE: Kanal zugewiesen (beim Latch bestimmt)
    reg        lt_wait_r;

    // Symbol-Auftrag (Halteregister) und Mapper
    reg        ord_v_r;
    reg        ord_cells_r;
    reg        ord_last_r;             // letztes Symbol eines Kanals, dessen Bereich frei wird
    reg  [2:0] ord_area_r;
    reg        map_last_r;
    reg  [2:0] map_area_r;

    // Coder-FIFO: Eintrag {kind[2:0], stufe[3:0], rv[1:0], par, slot[1:0], ulctrl[23:0]}
    // NG: 36 bit (war 33 bit mit mcs[2:0]); par, slot und ulctrl liegen unveraendert in [26:0], kind in [35:33]
    reg [35:0] cq_mem [0:3];
    reg  [3:0] cq_val_r;               // Eintrag nicht verworfen
    reg  [1:0] cq_rd_r, cq_wr_r;
    reg  [2:0] cq_n_r;
    reg        c_run_r;
    reg  [2:0] c_area_r;
    reg        c_stale_r;              // Ergebnis des laufenden Auftrags verwerfen

    // ------------------------------------------------------------------ naechstes Symbol nach tx
    wire        tx_wrap_sym = (tx_sym == 6'd63);
    wire [5:0]  q_sym_n     = tx_sym + 6'd1;
    wire [2:0]  q_sf_n      = tx_wrap_sym ? tx_sf + 3'd1 : tx_sf;
    wire [15:0] q_frame_n   = (tx_wrap_sym && tx_sf == 3'd7) ? tx_frame + 16'd1 : tx_frame;
    wire        sym_go      = tb_stb & tx_sym_start;

    // ------------------------------------------------------------------ Nachschlage-Ergebnis (st_ent)
    // C1: Art-Maske: Art 0 unverändert; Art 1 nur an der BS mit sw_en = 1 an Typ 11/12 (Steuerbereich); sonst LEER
    // C3: dazu Art 2 (Systemblock) wie Art 1 nur an der BS, Art 3 (Anfrage) nur am UE (sw_en, Rolle: cf_*_r, Kopf)
    wire        e_t1112  = (st_ent[11:8] == T_NG_REF) || (st_ent[11:8] == T_NG_DATA);
    wire        e_art_ok = (st_ent[1:0] == 2'd0) || (e_t1112 && ((st_ent[1:0] == 2'd3) ? cf_ue_r : cf_bs_r));
    // C2: Typ 13 nur mit ton_on und slot-Feld 0/1 (T1/T2), sonst LEER (Art != 0 macht schon e_art_ok zu LEER)
    // C3: Maske mit dem Register cf_ton_r (= ton_on einen Takt zuvor); ton_on bleibt für die Merker
    wire        ton_on   = ton_en && sw_en && role_tx;
    wire        e_ton_ok = (st_ent[11:8] != T_TON) || (cf_ton_r && !st_ent[7]);
    wire        e_snd_ok = (st_ent[11:8] != T_SOND) || cf_ton_r;       // C4.9: Typ 14 nur mit ton_on (am UE)
    wire [11:0] e_ent    = (e_art_ok && e_ton_ok && e_snd_ok) ? st_ent : 12'd0;    // C1: statt st_ent; C2: + e_ton_ok;
                                                                                   // C4.9: + e_snd_ok
    wire        e_sw     = (e_ent[1:0] == 2'd1);                       // C1: SREF oder SE (Steuerbereich)
    wire        e_blk    = e_ent[1];                                   // C3: Systemblock (Art 2) oder Anfrage (Art 3)
    wire [3:0] e_type  = e_ent[11:8];                                  // C1: e_ent statt st_ent (auch die drei folgenden)
    wire [1:0] e_slot  = e_ent[7:6];
    wire       e_first = e_ent[3];
    wire       e_last  = e_ent[2];
    wire       e_par   = cur_sf_r[0];
    wire       e_ton   = (e_type == T_TON);                            // C2: Tonsymbol (nur mit ton_on), T2 = e_slot[0]
    wire       e_sond  = (e_type == T_SOND);                           // C4.9: Sondiersymbol (nur mit ton_on)
    wire       p_son   = ue_go_r && tx_enable && ue_ton[10];           // C4.9: Punkt P: Sondierung anfordern

    // C2: Punkt P (Regel im Kopf): UE_TON live; t_s1/t_s2 = Menge S von T1 bzw. T2 nicht leer
    wire [5:0] p_srton = ue_ton[9:4];
    wire       p_qf    = (ue_ton[3:2] == 2'd2);                        // Art F
    wire       p_qeb   = !ue_ton[3];                                   // Art E (0) oder B (1)
    wire       p_srg   = (p_srton >= 6'd8) && (p_srton <= 6'd43);
    wire       t_s1    = tz_r[0] || tz_r[1];
    wire       t_s2    = (tz_r != 3'd0) || tz3_r;
    wire       p_sp    = ue_ton[0] && p_srg && (e_slot[0] ? (p_qeb && t_s2) : (p_qf || ue_ton[1]));
    wire       p_on    = ue_go_r && tx_enable &&
                         (e_slot[0] ? (p_qeb && t_s2) : (!te23_r && ((p_qf && t_s1) || p_sp)));

    // C2: Punkt B (Regel im Kopf): UE_TON von P (tut_r), Merker dieses Takts; nichts ohne tp_r
    wire [1:0] b_qart  = tut_r[1:0];
    wire [3:0] b_s     = e_slot[0] ? {tz3_r, tz_r} : {2'b00, tz_r[1:0]};               // Menge S
    wire [3:0] b_ok    = {tok3_r, tok_r} & b_s;
    wire       b_voll  = (b_s != 4'd0) && (b_ok == b_s);                                // alle zugeteilten richtig
    wire [1:0] b_qs    = b_s[0] ? 2'd0 : (b_s[1] ? 2'd1 : (b_s[2] ? 2'd2 : 2'd3));      // q* = kleinstes q in S
    wire       b_bund  = e_slot[0] ? (b_qart == 2'd1) : (b_qart == 2'd2);             // gebündelt: B in T2, F in T1
    wire       b_einz  = e_slot[0] && (b_qart == 2'd0);                                 // einzeln: E in T2
    wire [2:0] b_tq    = {b_qs, tsp_r};                                                 // Ton 2q* (+ 1 mit SR)
    wire [7:0] b_ton   = !tp_r ? 8'd0 :
                         b_einz ? {1'b0, b_ok[3], 1'b0, b_ok[2], 1'b0, b_ok[1], 1'b0, b_ok[0]} :
                         (b_bund && b_voll) ? (8'd1 << b_tq) : 8'd0;
    wire       b_sr    = tp_r && tsp_r && !(b_bund && b_voll);                          // SR-Ton srton
    wire       b_any   = (b_ton != 8'd0) || b_sr;
    wire [3:0] b_n     = {3'd0, b_ton[0]} + {3'd0, b_ton[1]} + {3'd0, b_ton[2]} + {3'd0, b_ton[3]} +
                         {3'd0, b_ton[4]} + {3'd0, b_ton[5]} + {3'd0, b_ton[6]} + {3'd0, b_ton[7]} +
                         {3'd0, b_sr};

    wire       asg_hit = asg_v_r[e_par] && (asg_sf_r[3 * e_par +: 3] == cur_sf_r);
    wire       asg_dat = asg_hit && asg_ul_r[{e_par, e_slot}];

    wire       e_ng      = ((e_type == T_NG_REF) || (e_type == T_NG_DATA)) && !e_sw;   // NG: Symbol eines NG-Datenschlitzes
                                                                               // C1: ohne Steuerbereich (Art 1)
                                                                               // C3: mit den Blocksymbolen (e_blk)
    wire       e_is_ra   = (e_type == T_S0A) || (e_type == T_S0B) || (e_type == T_S1);    // C3 Stufe 3: ohne T_RA_REQ
    wire       e_chan    = e_ng || e_sw;                                       // NG: e_ng statt T_DATA; C1: + e_sw; C3 Stufe 3: ohne alte Kanäle
    // C1: SE: Zellen nur bei Überdeckung; SREF trägt keine
    // C3: Blocksymbole: Zellen nach sd_blk (Referenz: e_cells schließt Typ 11 aus)
    wire       e_has     = e_sw                 ? ((e_type == T_NG_DATA) && sd_se_r[{e_par, e_slot}]) :
                           e_blk                ? sd_blk_r[e_par] :
                           e_ng                 ? sd_data_r[{e_par, e_slot}] : 1'b0;   // NG: e_ng statt T_DATA; C3 Stufe 3: ohne ULCTRL, RA_REQ
    // C2: Tonsymbol: an der PTT-Vorschau die PTT-Spalte der Regel (p_on), an der tx-Auswertung "mindestens ein Ton"
    // C3: Anfrage (Art 3): gesendet mit dem RA-Burst (sd_ra), Zellen davon unabhängig (e_has)
    // C4.9: Sondiersymbol: an der PTT-Vorschau sond (p_son), an der tx-Auswertung die Anforderung von P (sp_r)
    wire       e_sent_ue = e_ton ? ((ph_r == S_PT_W) ? p_on : b_any) :
                           e_sond ? ((ph_r == S_PT_W) ? p_son : sp_r) :
                           e_blk ? sd_ra_r[e_par] :
                           e_ng ? e_has :                                      // C3 Stufe 3: ohne ULCTRL, RA_REQ
                           (e_is_ra && sd_ra_r[e_par]);                        // NG: e_ng statt T_DATA
    wire       e_send    = role_tx ? e_sent_ue : en_r[e_par];
    // C3: BS: Referenz und Blocksymbole eines inaktiven Systemblocks werden nicht gesendet (Kopf); e_send bleibt für
    // C3: e_cells (dort sperrt schon sd_blk), e_sendo gilt für Symbol-Auftrag, PTT-Vorschau und Pilot-PN
    wire       e_sendo   = e_send && !(!role_tx && e_blk && !sd_sb_r[e_par]);
    wire       e_dis     = role_tx ? !(tx_enable && ue_go_r) : !en_r[e_par];
    wire       e_txtype  = ((e_type != T_LEER) && (e_type <= T_RA_REQ)) || e_ng || e_sw || e_ton ||  // NG: 11/12 sind
                           e_sond;                                                   // Sendesymbole (PTT); C1: + e_sw;
                                                                                     // C2: + e_ton; C4.9: + e_sond
    wire [2:0] e_kind    = e_blk ? K_BLOCK : (e_sw ? K_STEUER : kind_of(e_type, role_tx));   // C1: + K_STEUER; C3
    // NG: das Referenzsymbol gehoert zum Kanal (e_chan, e_has), traegt aber keine Zellen
    wire       e_cells   = e_send && e_chan && e_has && (e_type != T_NG_REF);  // Symbol eines Kanals mit Zellen
    wire [2:0] e_area    = area_of(e_kind, e_slot[0]);
    wire [2:0] e_tag     = tag_of(e_kind, e_par, e_slot);
    wire       e_owned   = (atag_r[3 * e_area +: 3] == e_tag);
    wire       e_coded   = (ast_r[2 * e_area +: 2] == AS_CODED) && e_owned;
    wire [7:0] e_desc    = desc_of(lat_desc0, lat_desc1, e_par, e_slot);
    wire [3:0] e_stufe   = e_desc[6:3];                                        // NG: war e_mcs = e_desc[6:4]
    // NG: erstes Symbol des Kanals MIT Zellen: bei NG das Datensymbol unmittelbar nach dem NG_REF, sonst first_of_slot
    wire       e_cfirst  = e_ng ? ((e_type == T_NG_DATA) && ng_first_r) : e_first;
    // C1: mj_first: jedes SE beginnt seine 40 Zellen neu (Zellenzähler von ng_mapper auf 0, c1_naht.md §3)
    // C3: Blocksymbole wie Datensymbole: mj_first nur am ersten (e_cfirst), danach zählen Mapper und Leser weiter
    wire       e_mfirst  = e_sw || e_cfirst;

    // tx-Auftrag: Kanalbeginn ohne codierten Kanal -> Kanal aufgeben (FIFO-Eintraege, laufender Auftrag)
    wire       tx_eval   = (ph_r == S_TX_W) && st_valid;
    wire       tx_late   = tx_eval && e_cells && !e_coded;
    // C1: Steuerbereich: entschieden wird einmal je Unterrahmen an SE0 (first), auch wenn SE0 nicht überdeckt ist
    wire       tx_swkill = tx_eval && e_sw && e_first && !e_coded;
    wire       tx_kill   = (tx_late && e_cfirst) || tx_swkill;                 // NG: war e_first; C1: + tx_swkill

    // C2: Ereignisse der Töne: P (pt-Auswertung des Tonsymbols), B (tx-Auswertung), Latch-Punkt mit lat_last (UE)
    wire       t_p       = (ph_r == S_PT_W) && st_valid && e_ton;
    wire       t_b       = tx_eval && e_ton;
    wire       t_l63     = (ph_r == S_LT_W) && st_valid && role_tx && (cur_sym_r == 6'd63);
    wire       t_sp      = (ph_r == S_PT_W) && st_valid && e_sond;       // C4.9: Punkt P des Sondiersymbols
    wire       t_sb      = tx_eval && e_sond;                            // C4.9: Punkt B des Sondiersymbols
    wire [2:0] qok_hit   = {(q_ok_slot == 2'd2), (q_ok_slot == 2'd1), (q_ok_slot == 2'd0)} & tz_r &
                           {3{q_ok_stb && (q_ok_sf == tsfm_r)}};
    wire       qok_3     = q_ok_stb && (q_ok_slot == 2'd3) && tz3_r && (q_ok_sf == tsf3_r);

    // ------------------------------------------------------------------ Entscheidung nach dem Latch (cur_ent)
    wire [3:0] c_type  = cur_ent_r[11:8];
    wire [1:0] c_slot  = cur_ent_r[7:6];
    wire       c_first = cur_ent_r[3];
    wire       c_par   = cur_sf_r[0];
    wire [7:0] c_desc  = c_desc_r;                            // C3 (Zeit): war desc_of(lat_desc0, lat_desc1, c_par, c_slot)
    wire       c_dval  = c_desc[7];
    wire [3:0] c_stufe = c_desc[6:3];                         // NG: war c_mcs = c_desc[6:4]
    wire [1:0] c_rv    = c_desc[2:1];                         // NG
    wire       c_dok   = c_dval && (c_stufe != 4'd15);        // NG: Stufe 15 ist unbelegt (war mcs != 7)
    wire       c_ue_ok = ue_go_r && tx_enable;
    wire       lt_dec  = (ph_r == S_LT_C);
    // C1: Steuerbereich: Eintrag (cur_ent_r ist schon maskiert), gelatchtes SW_TAB der Parität, Überdeckung der SE
    wire        c_sw     = (cur_ent_r[1:0] == 2'd1);
    wire [19:0] c_swv    = c_swv_r;                           // C3 (Zeit): war c_par ? lat_sw1 : lat_sw0 (19 bit)
    wire        c_sw_any = c_swv[3] || c_swv[7] || c_swv[11];
    wire [2:0]  c_cov    = (c_swv[18:12] == 7'd0) ? 3'b000 :
                           ((c_swv[3]  ? se_of(c_swv[2:0])  : 3'b000) |
                            (c_swv[7]  ? se_of(c_swv[6:4])  : 3'b000) |
                            (c_swv[11] ? se_of(c_swv[10:8]) : 3'b000));
    // C3: Systemblock (BS) bzw. Anfrage (UE): Eintrag Art 2/3 (cur_ent_r ist schon maskiert), sb_valid, sb_l != 0 des
    // C3: gelatchten SW_TAB der Parität, Ringlänge der Anfrage != 0
    wire        c_blk    = cur_ent_r[1];
    wire        c_sbv    = c_swv[19];
    wire        c_sbl    = c_sbl_r;                           // sb_l != 0 (Register, unten)
    wire        c_ral    = (ra_l != 7'd0);

    // C3 (Zeit, Kopf): Auswahl der gelatchten Werte nach (Parität, Schlitz) des Eintrags als Register, jeden Takt neu;
    // C3: S_LT_C liest sie drei Takte nach S_LT_W, wenn lat_desc/lat_sw seit einem Takt stehen
    // C3.12: die Funktion desc_of als Netz (ihre blockierende Zuweisung im getakteten Block meldete Verilator als BLKSEQ)
    wire [27:0] c_swv_n  = c_par ? lat_sw1 : lat_sw0;
    wire [7:0]  c_desc_n = desc_of(lat_desc0, lat_desc1, c_par, c_slot);
    always @(posedge clk) begin
        c_desc_r <= c_desc_n;
        c_swv_r  <= c_swv_n[19:0];
        c_sbl_r  <= (c_swv_n[27:20] != 8'd0);
    end

    // NG: Eintrag 36 bit {kind, stufe[3:0], rv[1:0], par, slot, ulctrl}; Steuerkanaele mit stufe = rv = 0 (6'd0)
    reg        cq_push;
    reg [35:0] cq_din;
    always @* begin
        cq_push = 1'b0;
        cq_din  = 36'd0;
        if (lt_dec && c_first) begin
            if (!role_tx) begin
                case (c_type)
                    T_NG_REF: begin                                                     // NG: war T_DATA
                        cq_push = en_r[c_par] && c_dok;
                        cq_din  = {K_DLSLOT, c_stufe, c_rv, c_par, c_slot, 24'd0};      // NG: Stufe, rv
                    end
                    default: ;
                endcase
            end else begin
                case (c_type)
                    T_NG_REF: begin                                                     // NG: war T_DATA
                        cq_push = c_ue_ok && cur_asg_r && c_dok;
                        cq_din  = {K_ULSLOT, c_stufe, c_rv, c_par, c_slot, 24'd0};      // NG: Stufe, rv
                    end
                    default: ;
                endcase
            end
        end
        // C3 Stufe 3: der alte Association Request (kind 5 am Eintrag Typ 9) entfällt
        // C1: Steuerbereich (nur BS, sw_en = 1): Coder-Auftrag kind 6 am lt-Punkt von SE0, wenn gesendet wird und
        // C1: mindestens ein Eintrag valid ist (auch wenn keiner auswertbar ist, wie rahmen_fest)
        if (lt_dec && c_first && c_sw) begin
            cq_push = en_r[c_par] && c_sw_any;
            cq_din  = {K_STEUER, 6'd0, c_par, 2'd0, 24'd0};
        end
        // C3: Block (kind 7) am lt-Punkt der Referenz mit Art 2/3: BS Systemblock (Schlitz 2) bei en, sb_valid und
        // C3: sb_l != 0; UE Anfrage (Schlitz 3), wenn der RA-Burst an S0A entschieden ist
        if (lt_dec && c_first && c_blk) begin
            cq_push = role_tx ? sd_ra_r[c_par] : (en_r[c_par] && c_sbv && c_sbl);
            cq_din  = {K_BLOCK, 6'd0, c_par, role_tx ? 2'd3 : 2'd2, 24'd0};
        end
    end

    // ------------------------------------------------------------------ Coder
    wire [35:0] cq_head   = cq_mem[cq_rd_r];                 // NG: 36 bit
    wire        cq_h_val  = cq_val_r[cq_rd_r];
    wire [2:0]  cq_h_kind = cq_head[35:33];                  // NG: war [32:30]
    wire        cq_h_par  = cq_head[26];
    wire [1:0]  cq_h_slot = cq_head[25:24];
    wire [2:0]  cq_h_area = area_of(cq_h_kind, cq_h_slot[0]);
    wire [2:0]  cq_h_tag  = tag_of(cq_h_kind, cq_h_par, cq_h_slot);
    wire        cq_any    = (cq_n_r != 3'd0);
    wire        cq_drop   = cq_any && !cq_h_val;                 // verworfenen Eintrag ueberspringen

    assign cj_valid  = cq_any && cq_h_val && !c_run_r && (ast_r[2 * cq_h_area +: 2] == AS_FREE);
    assign cj_kind   = cq_h_kind;
    assign cj_stufe  = cq_head[32:29];                       // NG: war cj_mcs = cq_head[29:27]
    assign cj_rv     = cq_head[28:27];                       // NG
    assign cj_par    = cq_h_par;
    assign cj_slot   = cq_h_slot;
    assign cj_sw     = cq_h_par ? lat_sw1 : lat_sw0;         // C1: wie cj_assign; C3: auch für kind 7 (sb_l); Stufe 3: ohne cj_assign/_ulctrl
    assign cq_level  = cq_n_r;
    wire   cj_fire   = cj_valid & cj_ready;
    wire   cq_pop    = cj_fire | cq_drop;
    wire   cq_full   = (cq_n_r == 3'd4);
    wire   cq_take   = cq_push && !cq_full;

    // ------------------------------------------------------------------ Symbol-Auftrag
    assign oj_valid = ord_v_r & ~(ord_cells_r & m_busy) & ~sym_go;
    wire   oj_fire  = oj_valid & oj_ready;

    // ------------------------------------------------------------------ tx_quiet
    wire any_area = |ast_r;                                   // AS_FREE = 0
    wire any_sd   = (|sd_data_r) | (|sd_ra_r);               // C3 Stufe 3: ohne sd_ulc_r
    assign tx_quiet = role_tx && !any_sd && !any_area && !cq_any && !c_run_r &&
                      !(ord_v_r && oj_send) && (commit_pending == 2'b00) && !tq_r;       // C2: + !tq_r

    // C1: Klasse KU des UE (c1_naht.md §3): UL-Schlitz 2 einer Parität zur Sendung entschieden
    assign ue_u2_akt = role_tx && (sd_data_r[2] || sd_data_r[6]);
    // C3: UL-Schlitz 1 einer Parität zur Sendung entschieden (überdeckt den Systemblock, c3_naht.md §4.1)
    assign ue_u1_akt = role_tx && (sd_data_r[1] || sd_data_r[5]);

    // C2: Klasse KT (PTT für T2 angefordert) und Tonzähler
    assign ue_t2_akt  = t2_akt_r;
    assign cnt_ton_tx = (tcnt_r != 4'd0);
    assign ue_sond_akt = sond_akt_r;                                   // C4.9: Klasse KS

    // ------------------------------------------------------------------ Fehler
    wire [7:0] err_n = {o_fft_ovf, o_err_cell, m_ovr, c_done && c_run_r && c_err, cq_push && cq_full,
                        tx_late, sym_go && ord_v_r, o_underrun};

    // ------------------------------------------------------------------ Takt
    integer i;
    always @(posedge clk) begin
        la_stb     <= 1'b0;
        st_req     <= 1'b0;
        lat_stb    <= 1'b0;
        ue_ra_done <= 1'b0;
        mj_start   <= 1'b0;
        ord_stb    <= 1'b0;
        ue_sr_done <= 1'b0;                        // C2: Puls
        cnt_sb_tx  <= 1'b0;                        // C3: Puls
        ue_sond_done <= 1'b0;                      // C4.9: Puls

        if (rst) begin
            la_on        <= 1'b0;
            st_sf        <= 3'd0;
            st_sym       <= 6'd0;
            lat_par      <= 1'b0;
            lat_mask     <= 6'd0;
            lat_last     <= 1'b0;
            lat_need     <= 1'b0;
            mj_ent       <= 12'd0;
            mj_kind      <= 3'd0;
            mj_stufe     <= 4'd0;                  // NG: war mj_mcs
            mj_slot      <= 2'd0;
            mj_first     <= 1'b0;
            oj_ent       <= 12'd0;
            oj_send      <= 1'b0;
            oj_cells     <= 1'b0;
            err_budget   <= 1'b0;
            err_vec      <= 8'd0;
            ord_frame    <= 16'd0;
            ord_sf       <= 3'd0;
            ord_sym      <= 6'd0;
            ue_go_r      <= 1'b0;
            ev_seen_r    <= 1'b0;
            pn_fresh_r   <= 1'b1;
            ng_first_r   <= 1'b0;                  // NG
            ev_lt_r      <= 1'b0;
            ev_pt_r      <= 1'b0;
            ev_tx_r      <= 1'b0;
            ev_lt_sf_r   <= 3'd0;
            ev_pt_sf_r   <= 3'd0;
            ev_lt_sym_r  <= 6'd0;
            ev_pt_sym_r  <= 6'd0;
            ev_q_frame_r <= 16'd0;
            ev_q_sf_r    <= 3'd0;
            ev_q_sym_r   <= 6'd0;
            ph_r         <= S_IDLE;
            cur_sf_r     <= 3'd0;
            cur_sym_r    <= 6'd0;
            cur_ent_r    <= 12'd0;
            cur_asg_r    <= 1'b0;
            lt_wait_r    <= 1'b0;
            ord_v_r      <= 1'b0;
            ord_cells_r  <= 1'b0;
            ord_last_r   <= 1'b0;
            ord_area_r   <= 3'd0;
            map_last_r   <= 1'b0;
            map_area_r   <= 3'd0;
            cq_val_r     <= 4'd0;
            cq_rd_r      <= 2'd0;
            cq_wr_r      <= 2'd0;
            cq_n_r       <= 3'd0;
            c_run_r      <= 1'b0;
            c_area_r     <= 3'd0;
            c_stale_r    <= 1'b0;
            en_r         <= 2'd0;
            sd_data_r    <= 8'd0;
            sd_ra_r      <= 2'd0;
            asg_v_r      <= 2'd0;
            asg_sf_r     <= 6'd0;
            asg_ul_r     <= 8'd0;
            ast_r        <= 16'd0;                 // C1: Breite
            atag_r       <= 24'd0;                 // C1: Breite
            sd_se_r      <= 8'd0;                  // C1
            oj_ton       <= 8'd0;                  // C2
            oj_sr        <= 1'b0;
            oj_srton     <= 6'd0;
            ue_ton_st    <= 14'd0;
            tz_r         <= 3'd0;
            tok_r        <= 3'd0;
            tz3n_r       <= 1'b0;
            tz3_r        <= 1'b0;
            tok3_r       <= 1'b0;
            tsfm_r       <= 3'd0;
            tsf3_r       <= 3'd0;
            te23_r       <= 1'b0;
            tut_r        <= 8'd0;
            tp_r         <= 1'b0;
            tsp_r        <= 1'b0;
            tq_r         <= 1'b0;
            t2_akt_r     <= 1'b0;
            tcnt_r       <= 4'd0;
            ord_ton_r    <= 1'b0;
            sd_sb_r      <= 2'd0;                  // C3
            sd_blk_r     <= 2'd0;
            ord_sb_r     <= 1'b0;
            cf_bs_r      <= 1'b0;
            cf_ue_r      <= 1'b0;
            cf_ton_r     <= 1'b0;
            sp_r         <= 1'b0;                  // C4.9
            sond_akt_r   <= 1'b0;
            ue_sond_st   <= 1'b0;
        end else begin
            err_vec    <= err_n;
            err_budget <= |err_n;

            // ---------------- C3 (Zeit, Kopf): Rolle und Schalter der Art-Maske, einen Takt nach ROLE/NG_CFG
            cf_bs_r  <= sw_en && !role_tx;
            cf_ue_r  <= sw_en && role_tx;
            cf_ton_r <= ton_on;

            // ---------------- Freigabe der Sendezeitbasis am UE (ARCH §6.8 N11)
            // epoch_valid steigt, bevor hnap_timebase den neuen Sollversatz berechnet hat (<= 33 Takte, AP-16);
            // tx_pend gilt deshalb erst ab dem tb_stb, vor dem die Epoche schon galt (>= 128 Takte spaeter)
            if (tb_stb)
                ev_seen_r <= epoch_valid;
            if (!role_tx || !epoch_valid)
                ue_go_r <= 1'b0;
            else if (tb_stb && ev_seen_r && !tx_pend)
                ue_go_r <= 1'b1;

            // ---------------- Ereignisse der Zeitbasis
            if (tb_stb && lt_sym_start) begin
                ev_lt_r     <= 1'b1;
                ev_lt_sf_r  <= lt_sf;
                ev_lt_sym_r <= lt_sym;
            end
            if (tb_stb && pt_sym_start) begin
                ev_pt_r     <= 1'b1;
                ev_pt_sf_r  <= pt_sf;
                ev_pt_sym_r <= pt_sym;
            end
            if (sym_go) begin
                ev_tx_r      <= 1'b1;
                ev_q_frame_r <= q_frame_n;
                ev_q_sf_r    <= q_sf_n;
                ev_q_sym_r   <= q_sym_n;
                ord_v_r      <= 1'b0;           // nicht angenommener Auftrag des vorigen Symbols
                // NG: zurueckgezogener Auftrag des letzten Symbols eines codierten Kanals: Bereich freigeben (map_last_r
                // NG: kommt ohne Annahme nie; in der Vorlage blieb die Bank bis zum naechsten tx_flush belegt und jeder
                // NG: spaetere Kanal dieser Bank verfiel - gefunden in ng/tb/tx_top, Lauf "fehler")
                if (ord_v_r && ord_last_r)
                    ast_r[2 * ord_area_r +: 2] <= AS_FREE;
            end

            // ---------------- Nachschlagen und Entscheiden
            case (ph_r)
            S_IDLE: begin
                if (ev_lt_r && !(tb_stb && lt_sym_start)) begin
                    ev_lt_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_lt_sf_r;
                    st_sym    <= ev_lt_sym_r;
                    cur_sf_r  <= ev_lt_sf_r;
                    cur_sym_r <= ev_lt_sym_r;
                    ph_r      <= S_LT_W;
                end else if (ev_pt_r && !(tb_stb && pt_sym_start)) begin
                    ev_pt_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_pt_sf_r;
                    st_sym    <= ev_pt_sym_r;
                    cur_sf_r  <= ev_pt_sf_r;
                    cur_sym_r <= ev_pt_sym_r;
                    ph_r      <= S_PT_W;
                end else if (ev_tx_r && !sym_go) begin
                    ev_tx_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_q_sf_r;
                    st_sym    <= ev_q_sym_r;
                    cur_sf_r  <= ev_q_sf_r;
                    cur_sym_r <= ev_q_sym_r;
                    ord_frame <= ev_q_frame_r;
                    ord_sf    <= ev_q_sf_r;
                    ord_sym   <= ev_q_sym_r;
                    ph_r      <= S_TX_W;
                end
            end

            // ---- lt: Latch-Punkt (Entscheidung zwei Takte spaeter, wenn lat_desc/lat_ulctrl gelten)
            S_LT_W: begin
                if (st_valid) begin
                    cur_ent_r  <= e_ent;                       // C1: war st_ent (Art-Maske)
                    cur_asg_r  <= 1'b0;
                    lat_par    <= e_par;
                    lat_last   <= 1'b0;
                    lat_mask   <= 6'd0;
                    lat_need   <= 1'b0;
                    if (!role_tx) begin
                        if (cur_sym_r == 6'd0) begin
                            lat_stb     <= 1'b1;
                            lat_mask    <= 6'h1F;
                            lat_last    <= 1'b1;
                            lat_need    <= tx_enable;
                            en_r[e_par] <= tx_enable;
                        end
                    end else begin
                        if (e_first && e_type == T_NG_REF && !e_blk) begin     // NG: war T_DATA; C3: ohne Anfrage
                            lat_stb   <= 1'b1;
                            lat_mask  <= 6'd1 << e_slot;
                            lat_need  <= asg_dat && tx_enable;
                            cur_asg_r <= asg_dat;
                        end                                                    // C3 Stufe 3: ohne Latch-Punkt ULCTRL
                        if (cur_sym_r == 6'd63) begin
                            lat_stb        <= 1'b1;
                            lat_last       <= 1'b1;
                            asg_v_r[e_par] <= 1'b0;        // DLCTRL dieser Paritaet verfaellt
                        end
                    end
                    lt_wait_r <= 1'b1;
                    ph_r      <= S_LT_B;
                end
            end
            S_LT_B: begin
                lt_wait_r <= 1'b0;
                if (!lt_wait_r)
                    ph_r <= S_LT_C;
            end
            S_LT_C: begin
                ph_r <= S_IDLE;
                if (c_first && c_type == T_NG_REF && !c_sw && !c_blk)  // NG: war T_DATA; C1: + !c_sw; C3: + !c_blk
                    sd_data_r[{c_par, c_slot}] <= role_tx ? (c_ue_ok && cur_asg_r && c_dok) : (en_r[c_par] && c_dok);
                if (c_first && c_sw)                                   // C1: Überdeckung der SE dieses Unterrahmens
                    sd_se_r[4 * c_par +: 4] <= {1'b0, c_cov & {3{en_r[c_par]}}};
                if (role_tx && c_type == T_S0A)
                    sd_ra_r[c_par] <= c_ue_ok && send_ra;
                if (c_first && c_blk) begin                            // C3: Systemblock (BS) bzw. Anfrage (UE)
                    sd_sb_r[c_par]  <= !role_tx && en_r[c_par] && c_sbv;
                    sd_blk_r[c_par] <= role_tx ? (sd_ra_r[c_par] && c_ral) : (en_r[c_par] && c_sbv && c_sbl);
                end
            end

            // ---- pt: Vorschau fuer hnap_ptt
            S_PT_W: begin
                if (st_valid) begin
                    la_stb    <= 1'b1;
                    la_on     <= e_sendo && e_txtype;                  // C3: e_sendo (gleich e_send außer BS, Art 2)
                    ph_r      <= S_IDLE;
                end
            end

            // ---- tx: Symbol-Auftrag fuer das naechste Symbol
            S_TX_W: begin
                if (st_valid) begin
                    ph_r        <= S_IDLE;
                    ord_v_r     <= 1'b1;
                    oj_ent      <= e_ent | ((pn_fresh_r && e_sendo) ? 12'h010 : 12'h000);  // C1: e_ent; C3: e_sendo
                    oj_send     <= e_sendo;                                // C3: war e_send
                    oj_cells    <= e_cells && e_coded;
                    oj_ton      <= e_ton ? b_ton : 8'd0;                   // C2: Punkt B (Maske der Regel)
                    oj_sr       <= e_ton && b_sr;
                    oj_srton    <= e_ton ? tut_r[7:2] : 6'd0;
                    ord_ton_r   <= e_ton || e_sond;                        // C4.9: + Sondiersymbol (tq_r)
                    ord_cells_r <= e_cells && e_coded;
                    // C1: das letzte SE gibt Bereich 7 auch ohne Zellen frei (sonst gleich: e_cells && e_coded && e_last)
                    // C3: ebenso das letzte Blocksymbol (Anfrage mit L = 0: kodiert, aber ohne Zellen)
                    ord_last_r  <= (e_cells || e_sw || e_blk) && e_coded && e_last;
                    ord_area_r  <= e_area;
                    // C3: cnt_sb_tx mit der Annahme des letzten Blocksymbols eines Systemblocks mit Zellen
                    ord_sb_r    <= !role_tx && e_blk && e_last && e_cells && e_coded;
                    mj_ent      <= e_ent;                              // C1: war st_ent
                    mj_kind     <= e_kind;
                    mj_stufe    <= (e_ng && !e_blk) ? e_stufe : 4'd0;  // NG: war mj_mcs (nur T_DATA); C1: SE; C3: Block QPSK
                    mj_slot     <= e_slot;
                    mj_first    <= e_mfirst;                           // NG: war e_first; C1: war e_cfirst
                    ng_first_r  <= (e_type == T_NG_REF);               // NG: das naechste NG_DATA ist das erste des Schlitzes
                    if (!e_sendo && e_dis)                             // C3: e_sendo (BS: e_dis = 0, also gleich)
                        pn_fresh_r <= 1'b1;
                    // BS: Subframe-Freigabe mit dem letzten Symbol verbrauchen (ein ausgefallener Latch-Punkt
                    // fuehrt so zu einem nicht gesendeten Subframe statt zum Senden des alten Latch-Inhalts)
                    if (!role_tx && cur_sym_r == 6'd63)
                        en_r[e_par] <= 1'b0;
                    // Kanal endet mit diesem Symbol: Sendeentscheidung verbrauchen
                    if (e_last && e_ng && !e_blk)                      // NG: war T_DATA; C3: + !e_blk
                        sd_data_r[{e_par, e_slot}] <= 1'b0;
                    if (e_last && e_sw)                                // C1: Steuerbereich endet mit SE2
                        sd_se_r[4 * e_par +: 4] <= 4'd0;
                    if (e_last && e_blk) begin                         // C3: Systemblock bzw. RA-Burst endet (58 / 57)
                        sd_sb_r[e_par]  <= 1'b0;
                        sd_blk_r[e_par] <= 1'b0;
                        if (role_tx)
                            sd_ra_r[e_par] <= 1'b0;
                    end
                end
            end
            default: ph_r <= S_IDLE;
            endcase

            // ---------------- Kanal nicht rechtzeitig codiert: aufgeben
            if (tx_kill) begin
                for (i = 0; i < 4; i = i + 1)
                    if (area_of(cq_mem[i][35:33], cq_mem[i][24]) == e_area &&                   // NG: kind in [35:33]
                        tag_of(cq_mem[i][35:33], cq_mem[i][26], cq_mem[i][25:24]) == e_tag)     // NG: kind in [35:33]
                        cq_val_r[i] <= 1'b0;
                if (c_run_r && c_area_r == e_area && e_owned)
                    c_stale_r <= 1'b1;
            end

            // ---------------- Symbol-Auftrag angenommen, Mapper
            if (oj_fire) begin
                ord_v_r  <= 1'b0;
                ord_stb  <= 1'b1;
                mj_start <= ord_cells_r;
                if (oj_send)
                    pn_fresh_r <= 1'b0;
                if (ord_last_r && ord_cells_r) begin                    // C1: + ord_cells_r (sonst gleich)
                    map_last_r <= 1'b1;
                    map_area_r <= ord_area_r;
                end
                if (ord_last_r && !ord_cells_r)                         // C1: letztes SE ohne Zellen: Bereich sofort frei
                    ast_r[2 * ord_area_r +: 2] <= AS_FREE;
                if (ord_sb_r)                                           // C3: Systemblock mit Zellen gesendet
                    cnt_sb_tx <= 1'b1;
            end
            if (m_done && map_last_r) begin
                map_last_r                  <= 1'b0;
                ast_r[2 * map_area_r +: 2]  <= AS_FREE;
            end

            // ---------------- Coder-FIFO
            if (cq_take) begin
                cq_mem[cq_wr_r]   <= cq_din;
                cq_val_r[cq_wr_r] <= 1'b1;
                cq_wr_r           <= cq_wr_r + 2'd1;
            end
            if (cq_pop)
                cq_rd_r <= cq_rd_r + 2'd1;
            cq_n_r <= cq_n_r + (cq_take ? 3'd1 : 3'd0) - (cq_pop ? 3'd1 : 3'd0);
            if (cj_fire) begin
                c_run_r           <= 1'b1;
                c_area_r          <= cq_h_area;
                c_stale_r         <= 1'b0;
                ast_r[2 * cq_h_area +: 2]  <= AS_CODING;
                atag_r[3 * cq_h_area +: 3] <= cq_h_tag;
                if ((cq_h_kind == K_BLOCK) && cq_h_slot[0])           // C3: Anfrage (Schlitz 3); Stufe 3: ohne K_RACH
                    ue_ra_done <= 1'b1;
            end
            if (c_done && c_run_r) begin
                c_run_r         <= 1'b0;
                ast_r[2 * c_area_r +: 2] <= (c_stale_r || c_err) ? AS_FREE : AS_CODED;
            end

            // ---------------- Zeitlinie springt: Kanalzustaende verwerfen
            if (tx_flush) begin
                cq_n_r     <= 3'd0;
                cq_rd_r    <= 2'd0;
                cq_wr_r    <= 2'd0;
                cq_val_r   <= 4'd0;
                c_stale_r  <= c_run_r || cj_fire;
                map_last_r <= 1'b0;
                ord_v_r    <= 1'b0;
                en_r       <= 2'd0;
                sd_data_r  <= 8'd0;
                sd_ra_r    <= 2'd0;
                sd_se_r    <= 8'd0;                 // C1
                ast_r      <= 16'd0;                // C1: Breite
                sd_sb_r    <= 2'd0;                 // C3
                sd_blk_r   <= 2'd0;
            end

            // ---------------- DLCTRL (UE) speichern (nach dem Verfall: neues DLCTRL gewinnt)
            if (ue_dlctrl_stb) begin
                asg_v_r[ue_dlctrl[24]]          <= 1'b1;
                asg_sf_r[3 * ue_dlctrl[24] +: 3] <= ue_dlctrl[26:24];
                asg_ul_r[4 * ue_dlctrl[24] +: 4] <= ue_dlctrl[16] ? ue_dlctrl[11:8] : 4'd0;
            end

            // ---------------- C2: Töne (Kopf; c2_naht.md §3.2); im selben Takt gewinnt die spätere Zuweisung
            // ---------------- (Ereignis A vor B vor q_ok)
            if (t_p) begin                                              // Punkt P
                tut_r <= ue_ton[9:2];
                tp_r  <= p_on;
                tsp_r <= p_on && p_sp;
            end else if (t_b) begin                                     // Punkt B verbraucht die Vorschau
                tp_r  <= 1'b0;
                tsp_r <= 1'b0;
            end
            if ((t_p && p_on) || (t_sp && p_son))                      // C4.9: + Sondierung
                tq_r <= 1'b1;
            else if (ord_ton_r && (oj_fire || (sym_go && ord_v_r)))    // angenommen oder zurückgezogen
                tq_r <= 1'b0;
            if (t_p && p_on && e_slot[0])
                t2_akt_r <= 1'b1;
            else if (t_l63)
                t2_akt_r <= 1'b0;
            if (t_b && tp_r && tsp_r)
                ue_sr_done <= 1'b1;
            if (t_b) begin
                if (e_slot[0])
                    ue_ton_st[8:0]  <= {b_sr, b_ton};
                else
                    ue_ton_st[13:9] <= {b_sr, b_ton[3:0]};
            end
            if (t_b)
                tcnt_r <= b_n;
            else if (tcnt_r != 4'd0)
                tcnt_r <= tcnt_r - 4'd1;
            tok_r <= tok_r | qok_hit;
            if (qok_3)
                tok3_r <= 1'b1;
            if (t_b && !e_slot[0] && (tut_r[1:0] == 2'd2))             // nach T1 bei Art F
                tz_r[1:0] <= 2'b00;
            if (t_b && e_slot[0]) begin                                 // nach T2
                tz_r   <= 3'd0;
                tok_r  <= 3'd0;
                te23_r <= 1'b0;
                tz3_r  <= tz3n_r;
                tsf3_r <= tsfm_r;
                tok3_r <= 1'b0;
                tz3n_r <= 1'b0;
            end
            if (ue_dlctrl_stb) begin                                    // Ereignis A
                tz_r   <= {(ue_dlctrl[5:4] == 2'd1), (ue_dlctrl[3:2] == 2'd1), (ue_dlctrl[1:0] == 2'd1)};
                tok_r  <= 3'd0;
                tz3n_r <= (ue_dlctrl[7:6] == 2'd1);
                tsfm_r <= ue_dlctrl[26:24];
                te23_r <= (ue_dlctrl[5:4] != 2'd0) || (ue_dlctrl[7:6] != 2'd0);
            end
            // ---------------- C4.9: Sondierung (Kopf; c4_naht.md §5.1, §17 B14)
            if (t_sp)                                                   // Punkt P
                sp_r <= p_son;
            else if (t_sb)                                              // Punkt B verbraucht die Anforderung
                sp_r <= 1'b0;
            if (t_sp && p_son)
                sond_akt_r <= 1'b1;
            else if (t_l63)
                sond_akt_r <= 1'b0;
            if (t_sb) begin
                ue_sond_done <= sp_r;
                ue_sond_st   <= sp_r;
            end
            if (!ton_on || tx_flush) begin
                sp_r       <= 1'b0;                                     // C4.9
                sond_akt_r <= 1'b0;
                tz_r     <= 3'd0;
                tok_r    <= 3'd0;
                tz3n_r   <= 1'b0;
                tz3_r    <= 1'b0;
                tok3_r   <= 1'b0;
                te23_r   <= 1'b0;
                tp_r     <= 1'b0;
                tsp_r    <= 1'b0;
                tq_r     <= 1'b0;
                t2_akt_r <= 1'b0;
                tcnt_r   <= 4'd0;
            end
        end
    end

    // NG: e_desc[2:0], c_desc[0] statt e_desc[3:0], c_desc[3:0] (Stufe 4 bit, rv aus c_desc[2:1])
    // C2: ue_dlctrl[7:0] (art je DL-Schlitz) wird jetzt gelesen und steht nicht mehr in der Senke
    // C3 Stufe 3: dazu ue_dlctrl[13:12] (ULCTRL-Zuweisung) und das frühere ulctrl-Feld der Coder-FIFO (cq_head[23:0])
    wire unused_ok = &{1'b0, cur_ent_r[5:4], cur_ent_r[2:0], ue_dlctrl[31:27], ue_dlctrl[23:17],
                       ue_dlctrl[15:12], e_desc[7], e_desc[2:0], c_desc[0], cq_head[23:0]};
endmodule

`default_nettype wire
