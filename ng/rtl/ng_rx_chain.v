// ng_rx_chain.v - Empfangskette BS und UE mit NG-Zweig, Stand M2 (Kopie von fpga/rtl/hnap_rx_chain.v, AP-28;
//                 Aenderungen mit "// NG:" markiert; ng/fpga/einbau_plan.md §1.4, ng/fpga/einbau_m2.md)
// ARCH §3, §5.4, §6.5, §6.6, §6.8 N2-N5/N9, §8.3, §10
//
// NG: Der alte Empfang (Sync, RA, DLCTRL, Sync-Info, ULCTRL) bleibt mit allen Modulen unverändert und wird nur
// NG: beobachtet. Daneben sitzt der Empfang der NG-Datenschlitze (Abschnitt "NG" am Ende):
// NG:   rx_i/q (tb_stb) -> ng_rx_slot (eigener Ringpuffer, Lader, FFT, CORDIC, Teiler; Softwerte in ng_softbuf)
// NG:        -> ng_ldpc_dec (Tabellen über Port b von ng_ldpc_rom, außen) -> ng_rxq_pack (CRC16, Paket 0xA6)
// NG:        -> zweiter Paketstrom ngq_wr_* (Arbiter alt > NG > TRACE in ng_core)
// NG:   ng_rx_ctl: Schlitzwahl (hört bei hnap_slotctl bzw. hnap_slotctl_bs mit: Tabelleneintrag Typ 11 des gerade
// NG:        nachgeschlagenen Symbols, cur_n/cur_base, DLCTRL-Zuweisung bzw. gelatchte Zuweisung), Schlitzauftrag,
// NG:        Dekodierauftrag, Paketstart.
// NG: Änderungen an der Vorlage: (1) Ports ut_mcs/mcs_dl entfallen (alte Datenaufträge gibt es nicht mehr: die
// NG: Eingänge von hnap_slotctl/hnap_slotctl_bs liegen auf 0, ut_valid der alten BS-Steuerung auf 0 = Datenkanal
// NG: verwerfen); neu stufe_dl, bc_stufe, ut_stufe. (2) ut_user (Abfrage der USERTAB) treibt jetzt ng_rx_ctl.
// NG: (3) Diagnoseausgänge cur_n/cur_frame/cur_sf (UE) und cur_base/cur_frame/cur_sf/cur_rach (BS) der alten
// NG: Ablaufsteuerungen sind angeschlossen. (4) cnt_inc[1:0] und err_budget bekommen die Pulse des NG-Zweigs dazu.
// NG: (5) Eingang ng_abbruch (tb_restart der Zeitbasis): setzt nur den NG-Zweig zurück (ng_rx_slot wartet sonst auf
// NG: ein Fenster der alten Abtastnummern, bis t_abs sie wieder erreicht); der alte Empfang bleibt, wie er ist.
// NG: Instanznamen der alten Module sind unverändert (Prüfstände lesen sie über die Hierarchie).
//
// C1: Stufe C, Meilenstein C1 – Zusammenbau (ng/fpga/einbau_plan_c.md §2.1 Nr. 8–10; ng/fpga/c1_naht.md §1 Nr. 5, §2,
// C1: §5.2, §5.3, §6.1); Änderungen mit "// C1:" markiert. Mit sw_en = 0 (NG_CFG[4]) ist jedes bisherige Signal
// C1: bitgleich zum Stand M2; neu sind dann nur die Zählerpulse cnt_ng[5:2] und die lesbaren Kontextausgänge.
// C1:   - neue Ports: ein sw_en, ng_ue_id, lat_rxd0/1, ng_ktx_wr/_wdata/_clr, ue_u2_akt; aus ktx_dtheta, ktx_n, cnt_ng.
// C1:     Neue Parameter FORM_FILE (schlitz_form.hex → ng_rx_slot) und SWPERM_FILE (sw_perm.hex → ng_sw_rx).
// C1:   - ng_sw_rx (u_ngw, Reset ng_rst): Softwerte des Steuerbereichs von ng_rx_slot (sw_*), Begleitung von ng_rx_ctl
// C1:     (sr_*), Schlitzsätze an ng_rx_ctl (sw_fertig, sw_satz, sw_sf), Paket Typ 10 über den zweiten Eingang k_* von
// C1:     ng_rxq_pack (die Wahl zwischen den Paketen von ng_sw_rx und ng_rx_ctl liegt dort, Naht §5.3).
// C1:   - Weiche am x-Anschluss des Viterbi (Naht §5.2): u_be bekommt bx_*; Besitzmerker xs_r (1 = ng_sw_rx; Reset rst
// C1:     wie u_be): gesetzt mit sx_job_valid && bx_job_ready, gelöscht mit dem Handschlag des Bytes mit bx_out_last
// C1:     bei xs_r = 1. ng_sw_rx hat Vorrang vor dem FEC-Job (x_* außen). Bei sw_en = 0 gibt ng_sw_rx nie einen Auftrag,
// C1:     xs_r bleibt 0 und die Weiche reicht x_* unverändert durch.
// C1:   - Ausgangsweiche ue_dlctrl/ue_dlctrl_stb: bei sw_en = 1 aus ng_sw_rx (Puls, nachdem das Paket Typ 10 in der RXQ
// C1:     steht), sonst vom Backend. hnap_slotctl (u_sc) und der sw_en = 0-Zweig von ng_rx_ctl bleiben am Backend
// C1:     (be_ue_dlctrl, be_ue_dlctrl_stb); ue_dlctrl_raw0/1 und ue_syncinfo kommen immer vom Backend.
// C1:   - Kontextregister des UE-Empfangs (Naht §6.1; eine Verbindung, ohne Kanalmittelung), Reset rst (nicht ng_rst):
// C1:     kx_n_r, kx_dth_r, kx_cfr_r, kx_cfi_r und der Merker kx_sw_r. Vorrang je Takt:
// C1:       1. ng_ktx_wr: kx_dth_r ← ng_ktx_wdata, kx_n_r ← 1; ng_ktx_clr: kx_n_r ← 0; beide setzen kx_sw_r
// C1:          (ENTSCHEIDUNG: fallen beide in einen Takt, gilt das Schreiben – über AXI-Lite kommt das nicht vor)
// C1:       2. ev_sync_gain (Akquisition ohne bestehende Synchronisation): kx_n_r ← 0; das Re-Sync je Rahmen lässt
// C1:          den Kontext stehen
// C1:       3. ng_kout_valid bei sw_en && role_rx && !kx_sw_r: Register ← kout_n/kout_dtheta/kout_cfr/kout_cfi
// C1:          (Form 0 und Form 1 gemeinsam; ein gestörter Schlitz liefert kout_n = 0, Kopf von ng_rx_slot.v)
// C1:     Annahme eines Schlitzauftrags (ng_sj_valid && ng_sj_ready) löscht kx_sw_r (das Setzen gewinnt im selben
// C1:     Takt): der Schlitz, der beim Schreiben der Software lief, schreibt den Kontext nicht mehr fort.
// C1:     An ng_rx_slot mit kx_an = sw_en && role_rx && kx_n_r != 0: ktx_n = kx_an ? kx_n_r : 0, ktx_dtheta = kx_an ?
// C1:     kx_dth_r : ng_sj_dtheta (UE: SYNC_CFO, BS: 0), ktx_cfr/cfi = kx_an ? Register : 0; ktx_e, ktx_nn, kin_hg = 0,
// C1:     job_mitteln = 0 wie bisher. Die BS läuft immer mit n = 0. Ausgänge ktx_n = kx_n_r, ktx_dtheta = kx_dth_r
// C1:     (Register NG_KTX_ST[3:0], NG_KTX).
// C1:   - cnt_ng = {ng_rx_ctl.cnt_verl[3:0] (Dekoder, Auftrag, Stau, Fenster), ng_sw_rx.cnt_leer, .cnt_treffer}.
// C1: Instanznamen u_ngs, u_ngd, u_ngp, u_ngc bleiben (Prüfstände ng/tb/m2 und ng/tb/c1 lesen sie über die Hierarchie).
//
// C1b: Rückweg (a) – geteilte Rechenwerke (Arbeitspaket C2.3; ng/fpga/einbau_plan_c.md §5.2 und §7 Nr. 3,
// C1b: ng/fpga/c2_naht.md §0 Nr. 9, §4.3, §12); Änderungen mit "// C1b:" markiert. Gelintet, gegengeprüft und im
// C1b: Messbau C1b gebaut (C2.4, 2026-11-28: ng/stand/c1b_bau, Plan §2.2 Zeile gemessen C1b).
// C1b: Die fünf Rechenwerke des alten Zweigs entfallen (hnap_rx_ringbuf u_rb, hnap_rx_load u_ld, hnap_fft64 u_fft,
// C1b: hnap_cordic u_cor, hnap_divu u_div). hnap_sync, hnap_chest, hnap_eq_track und der Symbolpfad von hnap_slotctl
// C1b: bzw. hnap_slotctl_bs rechnen auf Lader, FFT, CORDIC und Teiler von ng_rx_slot (u_ngs) über dessen fremde
// C1b: Anschlüsse x_ld_*, x_cq_*/x_ca_*, x_dq_*/x_da_* (ng_rx_slot.v:88-101, 263-321; dort Vorrang fremd > eigen, je
// C1b: Rechenwerk ein Auftrag zur Zeit). Ports, Parameter, Backend, NG-Zweig und die Instanzen der Auftraggeber sind
// C1b: unverändert. Jeder Wert bleibt bitgleich (die Rechenwerke sind je Auftrag zustandslos; der Ringpuffer von u_ngs
// C1b: wird mit denselben tb_stb/t_abs/rx_i/rx_q beschrieben wie der entfallene); es ändert sich nur, WANN ein Auftrag
// C1b: läuft. Im Einzelnen:
// C1b:   1. Arbiter mit Auftragsregister. Vorrang und Kennungen wie bisher (Lader: hnap_sync > Symbolpfad; CORDIC:
// C1b:      0 hnap_sync > 1 hnap_chest > 2 hnap_eq_track; Teiler: 1 > 2; eigene Kennungen von ng_rx_slot sind 3, 4).
// C1b:      Neu ist je Rechenwerk ein Auftragsregister (la_*, cq_*, dq_*): der gewählte Auftrag wird mit allen
// C1b:      Feldern übernommen und steht unverändert an x_*_valid, bis x_*_ready kommt – so ist die Wahl des
// C1b:      Auftraggebers gehalten (Vertrag ng_rx_slot.v:90-100). ENTSCHEIDUNG (Register statt nur gehaltener Weiche):
// C1b:      vor Lader, CORDIC und Teiler liegt damit keine zusätzliche kombinatorische Weiche – der zweitknappste Weg
// C1b:      des Bitstroms C1a lief hnap_sync → hnap_chest → hnap_cordic (+0,384 ns, Bericht C1.12) und endet jetzt
// C1b:      am Register cq_y_r; die Wahl des Auftraggebers in ng_rx_slot (ls_x_r, cs_x_r, dg_x) hängt nur noch an
// C1b:      Registern dieser Datei. Der Vertrag der Auftraggeber erlaubt das Register (alle VR: hnap_sync.v:488-490,
// C1b:      772-774; hnap_chest.v:47; hnap_eq_track.v:544-555; hnap_slotctl.v:605-611; hnap_slotctl_bs.v:654-660).
// C1b:      Der Auftraggeber sieht „angenommen“, sobald sein Auftrag im Register steht.
// C1b:      Angenommen wird wie bisher nur, wenn in diesem Rechenwerk kein früherer Auftrag des alten Empfangs mehr
// C1b:      ansteht oder läuft (bisher: in_ready des eigenen Rechenwerks nur im Ruhezustand; hnap_eq_track verlässt
// C1b:      sich darauf, dass eine Annahme nie mit einer noch offenen Antwort zusammenfällt, hnap_eq_track.v:544-549).
// C1b:      Merker „läuft“: own_v_r (Lader und FFT, bis fft_done bzw. done des Laders – wie bisher), cq_lf_r, dq_lf_r
// C1b:      (von x_*_ready bis zur Abnahme der Antwort). Ergebnisse gehen wie bisher nach Besitz (own_r) bzw. Kennung.
// C1b:   2. rb_t_wr bleibt ein eigenes Register dieser Datei mit genau dem Verhalten des Schreibstands des entfallenen
// C1b:      u_rb (Reset rst, t_abs + 1 je tb_stb). ENTSCHEIDUNG: u_ngs wird mit ng_rst zurückgesetzt – einen Takt
// C1b:      später als rst und nach ng_abbruch –, sein Schreibstand kann dann einen Abtastwert lang 0 zeigen, wo der
// C1b:      alte schon zählte; hnap_slotctl bildet aus rb_t_wr den ersten Suchindex (hnap_slotctl.v:422-424). Der
// C1b:      Lader selbst prüft res_ok weiter mit dem Schreibstand von u_ngs (gleich bis auf diesen einen Abtastwert,
// C1b:      in dem noch kein Fenster von 64 Werten geladen werden kann).
// C1b:   3. ng_ld_energy (Kopfwert E der NG-Pakete, abgetastet mit mess_valid) ist die Energie des letzten EIGENEN
// C1b:      Laderauftrags von u_ngs. ENTSCHEIDUNG: res_energy des gemeinsamen Laders wird jetzt auch von Aufträgen des
// C1b:      alten Empfangs überschrieben – am UE lädt der alte Symbolpfad jedes Symbol (hnap_slotctl.v:583-611), sein
// C1b:      done käme rund 1 396 Takte nach dem letzten Fenster eines Schlitzes, mess_valid erst nach 1 602 … 1 614
// C1b:      (ng_rx_slot.v:118). Deshalb ein Schattenregister ld_e_eig_r: es folgt res_energy, solange der angezeigte
// C1b:      Wert einem eigenen Auftrag von u_ngs gehört, und hält ihn ab dem done eines fremden Auftrags, bis wieder
// C1b:      ein eigener fertig ist. Das done eines eigenen Auftrags ist an den Anschlüssen von ng_rx_slot nicht
// C1b:      sichtbar; es wird aus dem Zähler der Laderausgabe lo_idx abgeleitet (Umlauf 63 → 0 genau einmal je
// C1b:      Auftrag, done zwei Takte später, hnap_rx_load.v:310-331) – außerhalb eines fremden Besitzes (own_v_r = 0)
// C1b:      ist es ein eigener Auftrag. Ohne fremde Aufträge ist ng_ld_energy in jedem Takt gleich res_energy.
// C1b:      Die alten Auftraggeber übernehmen res_* im Takt ihres done (hnap_sync.v:493-501, hnap_slotctl.v:613-619,
// C1b:      hnap_slotctl_bs.v:662-667), ng_rx_slot ebenso – dort ändert sich nichts.
// C1b:   4. ng_rst (Neustart des NG-Zweigs nach ng_abbruch) setzt jetzt auch die Rechenwerke zurück, auf denen der alte
// C1b:      Empfang rechnet. ENTSCHEIDUNG: der Neustart wartet, bis kein Auftrag des alten Empfangs mehr ansteht oder
// C1b:      läuft (Merker ng_abw_r; so lange wird kein neuer angenommen), und kommt dann wie bisher 4 Takte lang.
// C1b:      Ohne einen solchen Auftrag ist ng_rst taktgleich zu vorher. Während ng_rst wird nichts an x_*_valid
// C1b:      angeboten (hnap_divu und hnap_cordic melden im Reset in_ready = 1 und würden den Auftrag verlieren). Kein
// C1b:      Auftrag des alten Empfangs geht so verloren; der alte Empfang bleibt bei ng_abbruch, wie er ist.
// C1b:   5. Wartezeiten (Takte bei 100 MHz; GERECHNET aus den gemessenen Taktzahlen der Rechenwerke). GEMESSEN in
// C1b:      C2.4 (ng/tb/c1 mit ng/stand/c1b_rtl): SE0-Fenster beim Laden 166 Abtastwerte alt im Raster 128 (gerechnet
// C1b:      166 … 169) und 143 im Betrieb, DLCTRL 58 Takte später; die übrigen Wartezeiten bleiben gerechnet.
// C1b:      „Wartezeit“ = Takt der Annahme im Rechenwerk minus Takt der Anforderung, bisher 0 bei freiem Rechenwerk:
// C1b:        Lader   2 bei freiem Lader (1 Auftragsregister + 1 registrierte Wahl, ng_rx_slot.v:419-433); hinter einem
// C1b:                laufenden NG-Auftrag bis zu dessen Ende: Rohfenster 454 (hnap_rx_load.v:38), Fenster mit FFT 937
// C1b:                (ng_rx_slot.v:117) → höchstens 939. Am UE endet das Fenster des alten Symbolpfads 2 Abtastwerte
// C1b:                nach dem des NG-Schlitzes (ng_rx_ctl.v:32): in jedem Datensymbol eines NG-Schlitzes wartet der
// C1b:                alte Auftrag rund 680 Takte (Raster 128) bzw. 155 (Betrieb, 390,625 Takte je Abtastwert). Am
// C1b:                Referenzsymbol läuft im Raster 128 der alte Auftrag zwischen Rohfenster und FFT-Fenster des
// C1b:                Schlitzes (Wartezeit rund 200; das FFT-Fenster des Schlitzes und damit H kommen rund 890 … 900
// C1b:                Takte später), im Betrieb wartet der alte Auftrag rund 650 Takte hinter dem FFT-Fenster.
// C1b:                Weil ein neuer Auftrag des alten Empfangs erst nach dem Ende des vorigen ins Auftragsregister
// C1b:                kommt, kann zwischen zwei alten Aufträgen ein wartender NG-Auftrag laufen: stünden hnap_sync
// C1b:                und Symbolpfad zugleich an, wartete der zweite bis rund 2 815 Takte (NG, alt, NG). Im Betrieb
// C1b:                schließen sich die beiden aus (Neusuche bzw. RA-Fenster ohne Symbolverarbeitung,
// C1b:                hnap_slotctl.v:31-35, hnap_slotctl_bs.v:32-35).
// C1b:        CORDIC  2 bei freiem CORDIC (Auftragsregister + registrierte Wahl, ng_rx_slot.v:503-520); hinter einem
// C1b:                NG-Auftrag höchstens 28 (Latenz 24 Vektor/26 Rotation, hnap_cordic.v:26).
// C1b:        Teiler  1 bei freiem Teiler (Auftragsregister; die Wahl in ng_rx_slot ist kombinatorisch, :571-574);
// C1b:                hinter einem NG-Auftrag höchstens 43 (Latenz 42, hnap_divu.v:13).
// C1b:      Folgen (obere Schranken ohne NG-Auftrag davor): hnap_sync je Auswertung + 4 (S0a + 2, S0b + 10);
// C1b:      hnap_chest 3 187 + 80·2 + 40·1 = 3 387 von 6 000 (fpga_ng/tb/ap25/RESULT.md:29); hnap_eq_track je
// C1b:      Pilotsymbol 2 266 + 48·2 + 40 = 2 402 von 3 000 (fpga_ng/tb/ap26/RESULT.md:26). Der alte UE-Symbolpfad ist
// C1b:      in einem NG-Schlitz im Raster 128 je Datensymbol rund 3 950 Takte nach dem Fenster des NG-Schlitzes fertig
// C1b:      (bisher rund 3 150); das nächste alte Fenster ist nach 8 960 Takten vollständig. Alle Auswertungen des
// C1b:      alten Empfangs sind rückwirkend über Abtastnummern bestimmt (hnap_sync.v:4-8, hnap_slotctl_bs.v:10-12) –
// C1b:      Sync, RA, DLCTRL, Sync-Info und ULCTRL liefern dieselben Werte, nur entsprechend später.
// C1b:      Für den NG-Schlitz ist der alte Empfang jetzt ein fremder Auftraggeber wie im Lauf haupt_128_stoer von
// C1b:      ng/tb/rx_slot. Knappste Stelle im Raster 128: Form 1, Fenster von SE0 beim Laden rund 166 … 169
// C1b:      Abtastwerte alt statt 159 … 161 (Grenze 192, ng_rx_slot.v:131-134); im Betrieb unverändert rund 144.
// C1b:   6. Hierarchienamen der Prüfstände bleiben: y_ld_valid, g_y, ld_job_ready (ihr Produkt ist weiter ein Takt
// C1b:      je angenommenem Laderauftrag des Symbolpfads – jetzt die Annahme ins Auftragsregister), ng_rst, u_sync,
// C1b:      eq_*, bj_* (ng/tb/m2/tb_m2.v:274-323, ng/tb/c1/tb_c1.v:300-345).
// C1b:      Mutanten-Anker dieser Änderung sind die fünf Zeilen mit dem Vermerk „Anker MA1“ … „Anker MA5“ (Besitz des
// C1b:      Laders, Schattenregister der Energie, wartender Neustart, Divisor des Teilers, Schreibstand). Ihr Wortlaut
// C1b:      steht absichtlich nur dort: die Mutantenläufe verlangen genau eine Fundstelle (ng/tb/m2/run_m2.py:1220).
// C1b:   7. ng_ton_det als Client 2 am Lader (C2-Naht §4.3) ist mit C2.11 eingebaut – siehe den Abschnitt C2 unten.
//
// C2: Stufe C, Meilenstein C2 – Zusammenbau (Arbeitspaket C2.11; ng/fpga/einbau_plan_c.md §5.2, ng/fpga/c2_naht.md
// C2: §1 Nr. 6, §3.1, §4.1, §4.3, §5, §6); Änderungen mit "// C2:" markiert. Grundlage ist der Stand C1b (Rückweg (a),
// C2: ng/stand/c1b_rtl/ng_rx_chain.v, bytegleich übernommen). Mit harq_en = ton_en = 0 (und ue_t2_akt = 0,
// C2: ng_harq_clr = 0) ist jedes Signal wie im Stand C1b: ng_ton_det steht still (en = 0, kein Ladeauftrag, kein
// C2: Paket), der Decoder bekommt wie bisher nur Aufträge mit neu = 1 auf Platz 0, die Rollenweiche reicht an der BS
// C2: nur Nullen durch (ng_sw_rx stellte dort nie k_req).
// C2:   - neue Ports: ein harq_en (NG_CFG[5] & sw_en, im Kern verundet), ton_en (NG_CFG[6] & sw_en), ng_ton[23:0]
// C2:     (NG_TON {xm, xn, c16}), ue_t2_akt (ng_tx_ctl: Klasse KT), ng_harq_clr (Puls NG_HARQ.clr); aus q_ok_stb,
// C2:     q_ok_slot[1:0], q_ok_sf[2:0], ng_harq_st[23:0], cnt_ng[7:0] (war [5:0]): [6] cnt_ton von ng_ton_det,
// C2:     [7] cnt_komb von ng_rx_ctl. Neuer Parameter TON_FILE (schlitz_ton.hex → ng_ton_det); LDPC_H Vorgabe 8.
// C2:   - ng_ton_det (u_ngt, Reset ng_rst): en = sw_en && ton_en && !role_rx; hört wie u_ngc bei hnap_slotctl_bs mit
// C2:     (rx_en, st_valid, st_ent, bs_cur_base/_frame/_sf); Rauschring aus den Messwerten der UL-Referenzen
// C2:     (nr_stb = ng_mess_valid && !role_rx && ng_mess_fehl == 0, nr_pu/nr_pg/nr_eref = ng_mess_pu/_pg/_eref).
// C2:   - Lader-Arbiter: ng_ton_det ist Client 2 mit dem niedrigsten Vorrang (g_t = !s_ld_valid && !y_ld_valid &&
// C2:     t_ld_valid). Sein Auftrag läuft wie die beiden alten über das Auftragsregister la_*: x_ld_end = t_ld_end,
// C2:     fft = 1, norm = 1, mix_en = 0, from_en = 0, mix_from = nref = theta = dtheta = 0 (Naht §4.3). t_ld_ready ist
// C2:     die Annahme ins Auftragsregister (wie bei hnap_sync und dem Symbolpfad); t_ld_done, t_fft_valid, t_fft_done
// C2:     sind ld_done, fft_valid, fft_done mit Besitz own_t. Halten der Wahl, wartender Neustart (xw_bel) und das
// C2:     Schattenregister der Energie gelten unverändert auch für diesen Auftraggeber (own_v_r).
// C2:     ENTSCHEIDUNG (Besitz): la_y_r und own_r bleiben ein Bit (0 hnap_sync, 1 Symbolpfad; Mutanten-Anker MA1
// C2:     wörtlich erhalten und der Mutant M19 von ng/tb/m2 ohne Breitenmeldung baubar), dazu je ein eigenes Bit
// C2:     la_t_r bzw. own_t_r für ng_ton_det – gleichwertig zu den „zwei Bit“ der Naht §4.3. own_s und own_y
// C2:     verlangen own_t_r = 0.
// C2:     Schreibstand: ng_ton_det bekommt wie die alten Auftraggeber das eigene Register rb_t_wr dieser Datei (Naht
// C2:     §4.3 Zusatz (1), Stand vom 2026-11-28 abends; Bericht C2.10 nannte den Schreibstand von u_ngs – beide sind
// C2:     gleich bis auf den einen Abtastwert nach ng_rst, in dem der von u_ngs 0 zeigt). rb_t_wr von u_ngs bleibt offen.
// C2:     Nach einem Neustart (ng_rst) steht in rb_t_wr bis zum ersten tb_stb noch der alte Stand; ein Ereignis des
// C2:     Tonsymbols kommt erst mit dem Symbolraster der Zeitbasis, also nach diesem tb_stb.
// C2:   - Rollenweiche am k-Eingang von ng_rxq_pack (Naht §4.3): role_rx = 1 → ng_sw_rx (ng_k_*, Paket Typ 10),
// C2:     0 → ng_ton_det (tk_*, Paket Typ 8); k_slot = role_rx ? 0 : tk_slot. k_start und k_ready gehen torlos an
// C2:     beide (wirksam nur für die Seite, die k_req bzw. k_valid stellt: ng_sw_rx stellt an der BS nie k_req,
// C2:     ng_ton_det am UE nie, weil dort en = 0 ist), k_done = ng_pk_done ebenso.
// C2:   - q_ok_* (Naht §3.1, ohne Moduländerung): q_ok_stb = ng_cnt_ok && sw_en && role_rx && ng_pk_type == 0,
// C2:     q_ok_slot = ng_pk_slot, q_ok_sf = ng_pk_sf. Die Kopfregister pk_* von ng_rx_ctl stehen von D_LES bis zum
// C2:     nächsten Paketstart, also noch im Takt von cnt_ok; k-Pakete und Verlustpakete geben kein cnt_ok.
// C2:   - HARQ: harq_en, ue_t2_akt, ng_harq_clr → ng_rx_ctl (u_ngc), harq_en → ng_sw_rx (u_ngw); ng_harq_st und
// C2:     cnt_komb ← u_ngc. ng_ldpc_dec mit H = 8 Pufferplätzen (Naht §5.1).
// C2: Neue Namen: u_ngt, t_ld_*, t_fft_*, g_t, la_t_r, own_t_r, own_t, tk_*, mk_* (k-Eingang hinter der Weiche),
// C2: ngt_en, ngt_nr, ng_cnt_ton, ng_cnt_komb. Alle bisherigen Hierarchienamen bleiben.
//
// C3: Stufe C, Meilenstein C3 – Zusammenbau Stufe 1 „T3“ (Arbeitspaket C3.15; ng/fpga/einbau_plan_c.md §5.3,
// C3: ng/fpga/c3_naht.md §1 Nr. 6, 8, §5.1, §6.3, §8.1, §18.2.1); Änderungen mit "// C3:" markiert. Grundlage ist der
// C3: Stand C2 (ng/stand/c2_rtl/ng_rx_chain.v, bytegleich übernommen). Der alte Empfang (hnap_slotctl, hnap_slotctl_bs,
// C3: Sync-Info, alter RA-Weg, Backend) bleibt in Stufe 1 ganz. Mit sw_en = 0 ist jedes Signal wie im Stand C2; mit
// C3: sw_en = 1 ändert sich nur der Kode der Steuerworte (T3 statt T2) und damit, wann sw_fertig, das Paket Typ 10
// C3: und ue_dlctrl_stb kommen (c3_naht.md §6.2, §11 Y1).
// C3:   - ng_tbv (u_ntv, Reset ng_rst wie u_ngw): T3-Dekoder der Steuerworte. ng_sw_rx (u_ngw) ist sein einziger
// C3:     Auftraggeber; die Netze tv_* verbinden beide unmittelbar, ohne Weiche. tv_busy liest hier niemand (Sammelnetz).
// C3:   - Die Weiche am x-Anschluss des Viterbi (C1: sx_*, bx_*, Besitzmerker xs_r) entfällt mit allen zwölf
// C3:     sx_*-Anschlüssen von u_ngw. u_be bekommt den FEC-Job (x_* außen) wieder unmittelbar wie im Stand M2. Mit
// C3:     sw_en = 0 reichte die Weiche x_* schon unverändert durch (xs_r blieb 0) – für den FEC-Job ändert sich nichts.
// C3:   - ng_rx_ctl (u_ngc) mit einem Symbolraster cur_base/cur_frame/cur_sf: in Stufe 1 hier nach der Rolle aus den
// C3:     alten Ablaufsteuerungen gewählt (UE: ue_cur_n − 67 – der Abzug stand bis C2 in ng_rx_ctl –, ue_cur_frame,
// C3:     ue_cur_sf; BS: bs_cur_base, bs_cur_frame, bs_cur_sf). Die neuen Eingänge, die erst Stufe 2 treibt, liegen auf
// C3:     ihren Ruhewerten: ra_stb = 0, ra_n0 = 0, ra_frame = 0, ra_timing = 0, ra_cfo = 0, ra_vorw = 0, sb_lesen = 0,
// C3:     ue_u1_akt = 0. Damit gibt es weder einen Auftrag Form 2 noch Form 3; sj_vorw0 bleibt 0 (Sammelnetz), sr_form
// C3:     ist immer 1, sr_timing immer 0 (beide an u_ngw).
// C3:   - ng_sw_rx (u_ngw): Tafel SWPERM_FILE mit der Vorgabe sw_perm3.hex (war sw_perm.hex); ng_ue_id[17:0]; die Pulse
// C3:     cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad und ev_ra kommen in Stufe 1 nie (keine Form 2/3) und liegen im
// C3:     Sammelnetz. cnt_inc und st_sync_state bleiben wie im Stand C2 (ng/tb/m2 liest die Zähler der alten Kanäle).
// C3:   - Port ng_ue_id 19 bit (war 18): Bit 18 = NG_UE_ID.sb_lesen, in Stufe 1 ohne Wirkung (Sammelnetz).
// C3:   - Neuer Parameter TON_RING_REGEL (Vorgabe 1 = Stand C2) → ng_ton_det.RING_REGEL (C3.25); TON_FILE bleibt die
// C3:     Tafel des Stands C2. u_ngt hört in Stufe 1 weiter bei hnap_slotctl_bs mit (bs_cur_base, _frame, _sf).
// C3:   - Die Rollenweiche am k-Eingang von ng_rxq_pack bleibt in Stufe 1: an der BS stellt ng_sw_rx ohne ra_stb kein
// C3:     k_req (das Paket Typ 12 gibt es erst mit Stufe 2, dann mit dem Arbiter der Naht §6.3).
// C3: ENTSCHEIDUNGEN (von Naht und Anschlussliste offen gelassen):
// C3:   (1) Die Netze heißen wie in den Tabellen der Naht (§1 Nr. 6): tv_*, cur_base, cur_frame, cur_sf, cnt_sb_ok,
// C3:       cnt_sb_bad, cnt_ra_ok, cnt_ra_bad, ev_ra; nach dem Muster ng_sj_*/ng_sr_* dazu ng_sj_vorw0, ng_sr_form,
// C3:       ng_sr_timing. cur_base/cur_frame/cur_sf sind eigene Netze (nicht Ausdrücke am Anschluss von u_ngc, wie die
// C3:       Anschlussliste sie schreibt – gleiche Werte), damit Stufe 2 nur ihre Quelle tauscht.
// C3:   (2) Die Ruhewerte stehen als Konstanten unmittelbar an den Anschlüssen von u_ngc (keine Hilfsnetze); Stufe 2
// C3:       ersetzt sie dort, die Stellen tragen den Vermerk „Stufe 2:“.
// C3:   (3) sb_lesen liegt in Stufe 1 auf 0, obwohl ng_ue_id[18] schon ankommt (Anschlussliste §18.2.1): mit den
// C3:       Tafeln symtab_ng1 … ng3 gibt es keinen Eintrag Art 2, und der Kern soll sich bis auf den Kode wie C2 verhalten.
// C3: STUFE 2 (C3.17, Naht §18.2.2) ändert an denselben Stellen: die Quelle von cur_* (ng_slotctl u_nsc, dann auch für
// C3: u_ngt), die Ruhewerte an u_ngc (ra_* von u_nsc, ra_vorw = ng_sync[11], sb_lesen = ng_ue_id[18], ue_u1_akt als
// C3: neuer Eingang dieser Datei), die Weiche sj_vorw0 vor ng_kx_*, cnt_inc[9:4], den k-Arbiter, st_sync_state und
// C3: TON_FILE/TON_RING_REGEL.
// C3: Neue Namen: u_ntv, tv_*, cur_base, cur_frame, cur_sf, ng_sr_form, ng_sr_timing, ng_sj_vorw0, cnt_sb_ok,
// C3: cnt_sb_bad, cnt_ra_ok, cnt_ra_bad, ev_ra. Entfallen: sx_*, bx_*, xs_r. Alle übrigen Hierarchienamen bleiben.
//
//   rx_i/q (tb_stb) -> Ringpuffer, hnap_rx_load + hnap_fft64 von ng_rx_slot (C1b; Arbiter: hnap_sync / Symbolpfad)
//        hnap_sync (UE: Suche/Re-Sync; BS: RA-Suche im Fenster sf 0, sym >= 48) -> hnap_chest (R)
//        -> hnap_ctx_ram (Kontext 0)
//        Symbolpfad -> hnap_eq_track -> Kanalzellen -> hnap_rx_backend -> Paketstrom RXQ
//   Ablaufsteuerung je Rolle (ROLE.role_rx): hnap_slotctl (UE, AP-27) bzw. hnap_slotctl_bs (BS, AP-28);
//   die jeweils andere ruht (rx_en = 0). Ihre Ausgaenge werden mit role_rx ausgewaehlt.
//   hnap_cordic und hnap_divu FRAC = 17 von ng_rx_slot (C1b; Arbiter: hnap_sync, hnap_chest, hnap_eq_track bzw.
//   hnap_chest n = 2^23, hnap_eq_track n = 2^17), ARCH §6.8 N3/N4.
//
// Warum ein neues Modul: hnap_rx_top (AP-27, abgenommen) ist die UE-Kette; ihre Portliste (und die
// von hnap_slotctl) laesst sich nicht erweitern, ohne dass die abgenommene Testbench tb/ap27 an
// PINMISSING/portbind scheitert. hnap_rx_chain enthaelt denselben Aufbau mit gleichen Signalnamen und
// ersetzt hnap_rx_top im Zusammenbau (AP-40); der UE-Betrieb ist gegen die AP-27-Erwartungen
// nachgeprueft (tb/ap28, Regression UE). docs/abweichungen/ap28.md.
//
// Nicht enthalten (Zusammenbau AP-40): hnap_timebase (liefert tb_stb, t_abs, die RX-Zaehlerstaende und
// nimmt den Epochenbefehl), hnap_symtab (Empfangs-Instanz mit role_ue = role_rx, Port rx, ARCH §6.8 N9),
// hnap_ilv_rom (Port b), hnap_rxq (Schreibseite), hnap_axil_regs (Register, lat_assign0/1, USERTAB).
//
// Arbiter (fester Vorrang, ein Auftrag zur Zeit je Rechenwerk; alle Rechenwerke sind VR):
//   CORDIC  Kennung 0 hnap_sync > 1 hnap_chest > 2 hnap_eq_track; Ergebnis an den Auftraggeber mit
//           out_tag (Gegendruck vom Auftraggeber). Eine unbekannte Kennung wird verworfen.
//   divu    Kennung 1 hnap_chest > 2 hnap_eq_track; in_n wird durchgereicht.
//   Lader   hnap_sync > Symbolpfad. Ab der Annahme gehoeren Lader UND FFT dem Auftraggeber bis zum
//           fft_done (job_fft = 1) bzw. bis zum done des Laders (job_fft = 0); nur er sieht done/res_*,
//           den Roh- und den FFT-Ausgabestrom (docs/abweichungen/ap24.md S2).
//   C1b: Die Rechenwerke selbst stehen in ng_rx_slot; die Arbiter hier wählen unter den Auftraggebern des alten
//   C1b: Empfangs und geben den gewählten Auftrag über ein Auftragsregister an den fremden Anschluss (Kopf, Nr. 1).
// CTX_CMD (BS): "binden" (Befehl 1) wirkt nur, wenn hnap_slotctl_bs den Suchkontext freigibt
//   (c0_bind_ok: nach der Meldung eines Association Request mit rach_timing >= 0, einmal); sonst wird
//   der Befehl unterdrueckt. "loeschen"/"Suchkontext verwerfen" wirken immer. Im UE-Betrieb wird
//   "binden" immer unterdrueckt.
// Ports, Ablauf und Messwerte: docs/abweichungen/ap27.md (UE), docs/abweichungen/ap28.md (BS),
// tb/ap27/RESULT.md, tb/ap28/RESULT.md.
//
// C3: Stufe 3 „Abbau“ (C3-Naht §8.3, Paket C3.19): Der alte Empfang ist entfernt – hnap_rx_backend (u_be, mit
// C3: Viterbi, Demapper, CRC, Softpuffer, Zellen-FIFO), hnap_chest (u_chest), hnap_ctx_ram (u_ctx), hnap_eq_track (u_eq),
// C3: am CORDIC-Arbiter die Kennungen 1 und 2, der Teiler-Arbiter ganz (x_dq_valid = 0), dazu die Ports lat_assign0/1,
// C3: ut_*, ue_userid, stufe_dl, bc_stufe, ilv_*, ctx_*, ue_dlctrl_raw0/1, ue_syncinfo*, x_*, vit_qlevel, rach_timing
// C3: und die Parameter P, PROJ_FILE, PN_FILE, FITW_FILE, SOFTTAB*_FILE. Was oben über den alten Empfang steht, gilt
// C3: nur noch für die Geschichte. Es bleiben der Lader-Arbiter (hnap_sync, ng_ton_det), das CORDIC-Auftragsregister
// C3: (nur hnap_sync), rb_t_wr, das Schattenregister der Energie und der wartende Neustart ng_abw_r. rxq_wr_* (Pakete
// C3: 0xA5 des alten Empfangs) liegen auf 0; die Pakete kommen nur noch über ngq_wr_*. Das Verhalten bleibt gleich:
// C3: die entfernten Module waren seit Stufe 2 stillgelegt (Auftragseingänge 0, keine Antwort an sie).
`timescale 1ns/1ps
`default_nettype none

module ng_rx_chain #(                                // NG: Modulname
    parameter SIN_FILE        = "sin1024.hex",       // C3 Stufe 3: P, PROJ_FILE, PN_FILE, FITW_FILE, SOFTTAB*_FILE entfallen
    parameter TW_FILE         = "twiddle64.hex",
    parameter S0_FILE         = "s0_sign.hex",
    parameter S1_FILE         = "s1_sign.hex",
    parameter W_FILE          = "s0_weight.hex",
    // NG: Tafeln von ng_rx_slot (ng/rtl/rom), Decoder und Schlitzlage
    parameter REF_FILE        = "schlitz_ref.hex",   // NG
    parameter VT_FILE         = "schlitz_vt.hex",    // NG
    parameter V_FILE          = "schlitz_v.hex",     // NG
    parameter W64_FILE        = "schlitz_w64.hex",   // NG
    parameter PIL_FILE        = "schlitz_pilot.hex", // NG
    parameter AB2_FILE        = "schlitz_ab2.hex",   // NG
    parameter AB4_FILE        = "schlitz_ab4.hex",   // NG
    parameter AB6_FILE        = "schlitz_ab6.hex",   // NG
    parameter AB8_FILE        = "schlitz_ab8.hex",   // NG
    parameter FORM_FILE       = "schlitz_form.hex",  // C1: ng_rx_slot/ng_eq (Formtafel, Konstanten Form 1)
    parameter SWPERM_FILE     = "sw_perm3.hex",      // C1: ng_sw_rx (Kodebit → Ringplatz); C3: Tafel T3 (war sw_perm.hex)
    parameter TON_FILE        = "schlitz_ton4.hex",  // C2: ng_ton_det (Tontafel, c2_naht.md §2.1); C3 Stufe 2: Tafel 4 (war schlitz_ton.hex)
    parameter integer TON_RING_REGEL = 2,            // C3: ng_ton_det.RING_REGEL; Stufe 2: Regel 2 (war 1 = Stand C2, c3_naht.md §2.7)
    parameter integer LDPC_H     = 8,                // NG: Pufferplätze von ng_ldpc_dec; C2: 8 (war 1: nur rv 0, Platz 0)
    parameter [4:0]   LDPC_MAXIT = 5'd20,            // NG: Durchläufe höchstens (wie ng/tb/kette)
    parameter integer N0_KORR_UE = 0,                // NG: Zuschlag zur Schlitzlage am UE (Abtastwerte)
    parameter integer N0_KORR_BS = 0                 // NG: ebenso an der BS
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1 (rst | CTRL.rst_rx)
    input  wire                 ng_abbruch,     // NG: Puls (tb_restart): NG-Zweig neu starten, angefangenen Schlitz verwerfen
    // Abtastwerte (hnap_timebase: tb_stb, t_abs; Werte stehen von smp_stb bis tb_stb)
    input  wire                 tb_stb,
    input  wire [47:0]          t_abs,
    input  wire signed [15:0]   rx_i,           // s16.15
    input  wire signed [15:0]   rx_q,
    // Rolle und BS-Symbolraster (hnap_timebase, RX-Zeitlinie; nur BS)
    input  wire                 role_rx,        // ROLE[1]: 0 = BS, 1 = UE
    input  wire                 rx_sym_start,
    input  wire [15:0]          rx_frame,
    input  wire [2:0]           rx_sf,
    input  wire [5:0]           rx_sym,
    input  wire [6:0]           rx_smp,
    // BS: gelatchte Empfangsbeschreibung RX_DESC (C3 Stufe 3: lat_assign0/1 und USERTAB entfallen)
    input  wire [63:0]          lat_rxd0,       // C1: BS: gelatchtes {RX_DESC0_HI, RX_DESC0_LO}, UL-Schlitz s in [16s+15:16s]
    input  wire [63:0]          lat_rxd1,       // C1: ebenso Parität 1
    // Konfiguration (REG)
    input  wire                 rx_en,          // CTRL.rx_enable
    input  wire [8:0]           compat,         // COMPAT; C3 Stufe 3: ohne Wirkung (nur Senke)
    input  wire                 sw_en,          // C1: NG_CFG[4]: Steuerworte (0 = Stand M2)
    input  wire [18:0]          ng_ue_id,       // C1: NG_UE_ID: [15:0] ek, [16] associated, [17] bc; C3: [18] sb_lesen (war [17:0])
    input  wire                 ue_u2_akt,      // C1: ng_tx_ctl: UL-Schlitz 2 zur Sendung entschieden (Klasse KU), Pegel
    input  wire                 harq_en,        // C2: NG_CFG[5] & NG_CFG[4]: Wiederholung (0 = Stand C1)
    input  wire                 ton_en,         // C2: NG_CFG[6] & NG_CFG[4]: Tonsymbole Typ 13 (0 = Stand C1)
    input  wire [23:0]          ng_ton,         // C2: NG_TON {xm[7:0], xn[7:0], c16[7:0]} (Schwellen von ng_ton_det, BS)
    input  wire                 ue_t2_akt,      // C2: ng_tx_ctl: PTT für T2 angefordert (Klasse KT), Pegel
    input  wire                 ng_harq_clr,    // C2: Puls: NG_HARQ.clr (alle DL-Prozesse unbekannt)
    input  wire                 ng_ktx_wr,      // C1: Puls: NG_KTX geschrieben (Kontext Δθ ← ng_ktx_wdata, n ← 1)
    input  wire [31:0]          ng_ktx_wdata,   // C1: gilt im Takt des Pulses
    input  wire                 ng_ktx_clr,     // C1: Puls: NG_KTX_ST[8] = 1 geschrieben (Kontext n ← 0)
    input  wire [11:0]          ng_sync,        // C3: NG_SYNC {ra_vorw, fenster[5:0], halt[4:0]} -> ng_slotctl, ng_rx_ctl (Stufe 2)
    input  wire                 ng_sync_neu,    // C3: Puls: NG_SYNC[31] = 1 geschrieben (freie Neusuche am UE)
    input  wire                 ue_u1_akt,      // C3: ng_tx_ctl: UL-Schlitz 1 entschieden (Pegel) -> ng_rx_ctl
    input  wire [11:0]          ng_ktx_cfg,     // C4.14: NG_KTX_CFG: [0] mitteln (UE), [1] ktx_bs, [2] pu_mitte, [5:4] sh_max, [11:8] tau_sprung
    input  wire [63:0]          ng_mittel,      // C4.14: NG_MITTEL: job_mitteln je Nutzer (BS, nur mit ktx_bs)
    input  wire [5:0]           ng_ktx_idx,     // C4.14: NG_KTX_ST[21:16] -> u_ctx.c_idx
    input  wire                 ng_ktx_hg_neu,  // C4.14: Puls -> u_ctx.c_hg_neu
    input  wire                 ng_ktx_alle,    // C4.14: Puls -> u_ctx.c_alle
    input  wire [6:0]           lat_sond0,      // C4.14: BS: gelatchtes RX_SOND Parität 0 {valid, nutzer[5:0]} -> ng_rx_ctl
    input  wire [6:0]           lat_sond1,      // C4.14: ebenso Parität 1
    input  wire                 ue_sond_akt,    // C4.14: ng_tx_ctl: Sondierung entschieden (Klasse KS, Pegel) -> ng_rx_ctl
    input  wire [4:0]           ng_ue_grp,      // C4.14: {g_gilt, gruppe[3:0]} = NG_UE_ID[24], [23:20] -> ng_sw_rx
    output wire [3:0]           ktx_m,          // C4.14: u_ctx.s_m -> NG_KTX_ST[7:4]
    output wire [5:0]           ktx_idx_akt,    // C4.14: u_ctx.s_idx -> NG_KTX_ST[27:22]
    output wire [1:0]           cnt_c4,         // C4.14: {cnt_neu, ev_sond} (das ODER mit ue_sond_done bildet ng_core, §17 B22)
    output wire [26:0]          sync_st,        // C3: ng_slotctl.sync_st -> SYNC_ST
    output wire [31:0]          sync_cfo_roh,   // C3: ng_slotctl.sync_cfo_roh -> SYNC_CFO_ROH
    output wire [4:0]           cnt_sy,         // C3: ng_slotctl.cnt_sy -> CNT_SYNC_*
    output wire [31:0]          ktx_dtheta,     // C1: Kontextregister Δθ (-> NG_KTX)
    output wire [3:0]           ktx_n,          // C1: Kontextregister n (-> NG_KTX_ST[3:0])
    output wire [7:0]           cnt_ng,         // C1: Pulse: [0] Treffer, [1] leer, [2] verloren Fenster, [3] Stau, [4] Auftrag, [5] Dekoder; C2: [6] Ton erkannt, [7] HARQ-Kombination (war [5:0])
    output wire                 q_ok_stb,       // C2: Puls: DL-Datenpaket Typ 0 mit crc_ok = 1 (UE, sw_en) -> ng_tx_ctl
    output wire [1:0]           q_ok_slot,      // C2: dessen Schlitz
    output wire [2:0]           q_ok_sf,        // C2: dessen Unterrahmen
    output wire [23:0]          ng_harq_st,     // C2: {gilt[7:0], bekannt[7:0], ndi[7:0]} je DL-Prozess (-> NG_HARQ; BS: 0)
    input  wire [20:0]          thr_det,        // u21.16 (Vorgabe 1 468 006)
    input  wire [20:0]          thr_sync,       // u21.16 (Vorgabe 1 258 291)
    // hnap_symtab, Port rx (Empfangs-Instanz, role_ue = role_rx)
    output wire                 st_req,
    output wire [2:0]           st_sf,
    output wire [5:0]           st_sym,
    input  wire                 st_valid,
    input  wire [11:0]          st_ent,
    // NG: ng_ldpc_rom Port b (Decoder des NG-Zweigs; Latenz 2)
    output wire                 lrom_ten,       // NG
    output wire [9:0]           lrom_taddr,     // NG
    input  wire [17:0]          lrom_tdata,     // NG
    output wire                 lrom_ken,       // NG
    output wire [11:0]          lrom_kaddr,     // NG
    input  wire [17:0]          lrom_kdata,     // NG
    // Paketstrom zur RXQ (ARCH §8.3); C3 Stufe 3: alter Empfang entfernt, liegt auf 0
    output wire                 rxq_wr_valid,
    input  wire                 rxq_wr_ready,
    output wire [31:0]          rxq_wr_data,
    output wire                 rxq_wr_last,
    // NG: zweiter Paketstrom zur RXQ: NG-Datenpakete 0xA6 (ng_rxq_pack); Arbiter in ng_core
    output wire                 ngq_wr_valid,   // NG
    input  wire                 ngq_wr_ready,   // NG
    output wire [31:0]          ngq_wr_data,    // NG
    output wire                 ngq_wr_last,    // NG
    // Epochenbefehl an hnap_timebase (epoch_t = Akzeptanzindex + 1, 48 bit, N5)
    output wire                 epoch_stb,
    output wire [47:0]          epoch_t,
    // Auswertung -> hnap_axil_regs
    output wire [31:0]          ue_dlctrl,
    output wire                 ue_dlctrl_stb,  // IRQ DLCTRL
    output wire [9:0]           cnt_inc,        // [7:0] CRC je Kanalart, [8] SYNC (Akquisition), [9] RACH
    output wire [31:0]          sync_cfo,       // SYNC_CFO
    output wire [37:0]          sync_e,         // -> sync_e (SYNC_RSSI_E = E[37:6])
    output wire [31:0]          sync_t,         // SYNC_T
    output wire                 st_synced,      // STATUS[1]
    output wire                 st_synced_once, // STATUS[2]
    output wire [7:0]           st_sync_state,  // STATUS[15:8]
    output wire [7:0]           st_s1_tries,    // STATUS[23:16]
    output wire                 ev_sync_gain,   // IRQ SYNC_GAIN
    output wire                 ev_sync_loss,   // IRQ SYNC_LOSS
    output wire                 err_budget,     // -> ERR_STATUS.budget (Puls)
    output wire                 ev_rach         // IRQ RACH; C3: Paket Typ 12 in der RXQ (ev_ra)
);
    localparam TAGW = 4;
    localparam [TAGW-1:0] T_SYNC = 4'd0;                     // C3 Stufe 3: T_CHEST, T_EQ entfallen

    /* verilator lint_off PINCONNECTEMPTY */   // offene Ausgaenge (Diagnose, Abgriffe) sind gewollt

    // ================================================================== Ringpuffer
    // C1b: hnap_rx_ringbuf u_rb entfällt – die Abtastwerte liest der Lader aus dem Ringpuffer von u_ngs. Hier bleibt
    // C1b: nur der Schreibstand für hnap_sync, hnap_slotctl und hnap_slotctl_bs, genau wie t_wr des entfallenen u_rb
    // C1b: (hnap_rx_ringbuf.v: nach rst 0, mit jedem tb_stb t_abs + 1; Kopf, Nr. 2).
    reg  [31:0]        rb_t_wr;                              // C1b: war Ausgang von u_rb
    always @(posedge clk) begin                              // C1b
        if (rst)
            rb_t_wr <= 32'd0;
        else if (tb_stb)
            rb_t_wr <= t_abs[31:0] + 32'd1;                  // C1b: Anker MA5
    end

    // C1b: Neustart des NG-Zweigs. ng_rst setzt auch die gemeinsamen Rechenwerke in u_ngs zurück; die Arbiter unten
    // C1b: brauchen ihn deshalb (Sperre der Anschlüsse im Reset) und den Merker „Neustart wartet“. Die Register werden
    // C1b: hinter den Arbitern beschrieben (Abschnitt „Neustart des NG-Zweigs“).
    reg                ng_rst;                               // C1b: Vereinbarung von hier unten nach oben gezogen
    reg                ng_abw_r;                             // C1b: Neustart verlangt, wartet auf das Ende fremder Aufträge

    // ================================================================== Lader + FFT mit Arbiter
    // Client 0: hnap_sync
    wire        s_ld_valid, s_ld_fft, s_ld_norm, s_ld_mix_en, s_ld_from_en;
    wire [31:0] s_ld_end, s_ld_mix_from, s_ld_nref, s_ld_theta, s_ld_dtheta;
    // C3 Stufe 3: Client 1 (Symbolpfad des alten Empfangs, y_ld_*) entfällt; die Nummer 2 bleibt für ng_ton_det
    // C2: Client 2: ng_ton_det (Fenster eines Tonsymbols, ohne Mischung; niedrigster Vorrang, Naht §4.3)
    wire        t_ld_valid;                                  // C2
    wire [31:0] t_ld_end;                                    // C2

    // C1b: Lader und FFT stehen in u_ngs (ng_rx_slot, fremder Anschluss x_ld_*). Die folgenden Netze tragen die alten
    // C1b: Namen und kommen von dort; ld_done, lo_raw_valid, fft_valid und fft_done sind schon auf die Aufträge des
    // C1b: alten Empfangs beschränkt (x_ld_done, x_raw_valid, x_fft_valid, x_fft_done), die Datenleitungen und res_*
    // C1b: sind die gemeinsamen des Laders und der FFT.
    wire        ld_done, ld_res_ok;                          // C1b: ld_done = u_ngs.x_ld_done
    wire [37:0] ld_res_energy;
    wire [3:0]  ld_res_exp;
    wire [31:0] ld_res_theta_next;
    wire        lo_raw_valid;                                // C1b: = u_ngs.x_raw_valid
    wire [5:0]  lo_idx;
    wire signed [23:0] lo_re, lo_im;
    wire        fft_valid, fft_done;                         // C1b: = u_ngs.x_fft_valid, x_fft_done
    wire [5:0]  fft_idx;
    wire signed [23:0] fft_re, fft_im;
    wire        x_ld_ready;                                  // C1b: u_ngs nimmt den Auftrag des Auftragsregisters an

    // C1b: Auftragsregister la_*: der gewählte Auftrag steht mit unveränderten Feldern an x_ld_valid, bis x_ld_ready
    // C1b: kommt. Die Datenfelder laufen mit, solange das Register leer ist (Freigabe nur aus la_v_r), und stehen ab
    // C1b: der Annahme. ld_job_ready heißt jetzt „Auftragsregister frei, kein früherer Auftrag des alten Empfangs im
    // C1b: Lader oder in der FFT, kein Neustart wartet“.
    reg         la_v_r;             // C1b: Auftragsregister belegt (Anforderung an x_ld_valid)
    reg         la_t_r;             // C2: sein Auftraggeber ist ng_ton_det (dann la_y_r = 0)
    reg         la_fft_r, la_norm_r, la_mix_r, la_from_r;                // C1b
    reg  [31:0] la_end_r, la_mfrom_r, la_nref_r, la_theta_r, la_dth_r;   // C1b
    reg         own_v_r;            // Lader/FFT vergeben
    reg         own_t_r;            // C2: Lader/FFT gehören ng_ton_det (sonst hnap_sync; C3 Stufe 3: own_r entfällt)
    reg         own_fft_r;          // Auftrag mit FFT
    wire        ld_job_ready = !la_v_r && !own_v_r && !ng_abw_r;         // C1b: war job_ready von u_ld
    wire        g_s   = s_ld_valid;                                      // C1b: !own_v_r steckt jetzt in ld_job_ready
    wire        g_t   = !s_ld_valid && t_ld_valid;                       // C2: ng_ton_det; C3 Stufe 3: ohne g_y
    wire        ld_jv = g_s || g_t;                                      // C2: + g_t; C3 Stufe 3: ohne g_y
    wire        la_set     = ld_jv && ld_job_ready;                      // C1b: Auftrag ins Auftragsregister
    wire        x_ld_valid = la_v_r && !ng_rst;                          // C1b: im Reset von u_ngs nichts anbieten
    wire        x_ld_fire  = x_ld_valid && x_ld_ready;                   // C1b: Annahme durch den Lader von u_ngs
    wire        own_s = own_v_r && !own_t_r;                             // C2: + !own_t_r; C3 Stufe 3: ohne own_r
    wire        own_t = own_v_r && own_t_r;                              // C2: Besitz von ng_ton_det
    wire        t_ld_ready  = g_t && ld_job_ready;                       // C2: Annahme ins Auftragsregister
    wire        t_ld_done   = ld_done && own_t;                          // C2: nur der eigene Auftrag
    wire        t_fft_valid = fft_valid && own_t;                        // C2
    wire        t_fft_done  = fft_done && own_t;                         // C2

    always @(posedge clk) begin                                          // C1b: Datenfelder ohne Reset
        // C2: dritte Wahl g_t (ng_ton_det): Fensterende t_ld_end, FFT und Normierung an, keine Mischung, Rest 0.
        // C2: Ohne t_ld_valid (ton_en = 0) ist g_t = 0 und jedes Feld wie im Stand C1b.
        if (!la_v_r) begin
            la_t_r     <= g_t;                                                           // C2
            la_end_r   <= g_s ? s_ld_end      : t_ld_end;                                // C2: + g_t; C3 Stufe 3: ohne y_ld_end
            la_fft_r   <= g_s ? s_ld_fft      : 1'b1;
            la_norm_r  <= g_s ? s_ld_norm     : 1'b1;
            la_mix_r   <= g_s ? s_ld_mix_en   : !g_t;                                    // C2: war 1'b1
            la_from_r  <= g_s ? s_ld_from_en  : !g_t;                                    // C2: war 1'b1
            la_mfrom_r <= g_s ? s_ld_mix_from : 32'd0;                                   // C2: + g_t; C3 Stufe 3: ohne y_ld_*
            la_nref_r  <= g_s ? s_ld_nref     : 32'd0;                                   // C3 Stufe 3: ebenso
            la_theta_r <= g_s ? s_ld_theta    : 32'd0;                                   // C3 Stufe 3: ebenso
            la_dth_r   <= g_s ? s_ld_dtheta   : 32'd0;                                   // C3 Stufe 3: ebenso
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            la_v_r    <= 1'b0;                                           // C1b
            own_v_r   <= 1'b0;
            own_t_r   <= 1'b0;                                           // C2
            own_fft_r <= 1'b0;
        end else begin
            if (la_set)                                                  // C1b
                la_v_r <= 1'b1;
            else if (x_ld_fire)
                la_v_r <= 1'b0;
            if (x_ld_fire) begin                                         // C1b: war ld_jv && ld_job_ready
                own_v_r   <= 1'b1;
                own_t_r   <= la_t_r;                                     // C2
                own_fft_r <= la_fft_r;
            end else if (own_v_r && (own_fft_r ? fft_done : ld_done)) begin
                own_v_r   <= 1'b0;
            end
        end
    end

    // ================================================================== CORDIC mit Auftragsregister
    // C3 Stufe 3: Einziger Auftraggeber ist hnap_sync (Kennung 0); die Clients 1 (hnap_chest) und 2 (hnap_eq_track)
    // C3: und mit ihnen die Auswahl entfallen. Das Auftragsregister cq_* bleibt unverändert (gleiche Takte wie vorher,
    // C3: als die beiden anderen Clients schon stillgelegt waren).
    wire               s_cin_v, s_cin_r, s_cin_mode, s_cout_v, s_cout_r;
    wire signed [23:0] s_cin_x, s_cin_y;
    wire signed [17:0] s_cin_ang;
    wire [TAGW-1:0]    s_cin_tag;

    // C1b: Der CORDIC steht in u_ngs (fremder Anschluss x_cq_*/x_ca_*). cor_out_valid ist dessen x_ca_valid (nur
    // C1b: Antworten mit fremder Kennung 0 … 2), cor_out_ready geht als x_ca_ready dorthin; cor_out_* sind die
    // C1b: gemeinsamen Ausgänge des Rechenwerks. cor_in_ready heißt jetzt „Auftragsregister frei, keine Antwort an den
    // C1b: alten Empfang mehr offen, kein Neustart wartet“.
    wire               cor_out_valid, cor_out_mode, cor_out_zero;
    wire [TAGW-1:0]    cor_out_tag;
    wire signed [17:0] cor_out_phase;
    wire [24:0]        cor_out_mag;
    wire [27:0]        cor_out_mag_m;
    wire [4:0]         cor_out_exp;
    wire signed [24:0] cor_out_xr, cor_out_yr;
    wire               x_cq_ready;                           // C1b: u_ngs nimmt den Auftrag des Auftragsregisters an

    reg                cq_v_r;      // C1b: Auftragsregister belegt (Anforderung an x_cq_valid)
    reg                cq_lf_r;     // C1b: ein Auftrag des alten Empfangs läuft im CORDIC (bis zur Abnahme der Antwort)
    reg                cq_mode_r;                            // C1b
    reg  signed [23:0] cq_x_r, cq_y_r;                       // C1b
    reg  signed [17:0] cq_ang_r;                             // C1b
    reg  [TAGW-1:0]    cq_tag_r;                             // C1b
    wire               cor_in_ready = !cq_v_r && !cq_lf_r && !ng_abw_r;      // C1b: war in_ready von u_cor

    assign s_cin_r  = cor_in_ready && s_cin_v;                                   // C3 Stufe 3: war cg_s
    assign s_cout_v = cor_out_valid && (cor_out_tag == T_SYNC);
    wire   cor_out_ready = (cor_out_tag == T_SYNC) ? s_cout_r : 1'b1;              // C3 Stufe 3: ohne T_CHEST, T_EQ
    wire               cq_set       = s_cin_v && cor_in_ready;                  // C1b: Auftrag ins Auftragsregister
    wire               x_cq_valid   = cq_v_r && !ng_rst;                         // C1b: im Reset von u_ngs nichts anbieten
    wire               x_cq_fire    = x_cq_valid && x_cq_ready;                  // C1b: Annahme durch den CORDIC

    always @(posedge clk) begin                              // C1b: Operanden ohne Reset; laufen mit, solange leer
        if (!cq_v_r) begin
            cq_mode_r <= s_cin_mode;                         // C3 Stufe 3: ohne Auswahl
            cq_x_r    <= s_cin_x;
            cq_y_r    <= s_cin_y;
            cq_ang_r  <= s_cin_ang;
            cq_tag_r  <= s_cin_tag;
        end
    end

    always @(posedge clk) begin                              // C1b
        if (rst) begin
            cq_v_r  <= 1'b0;
            cq_lf_r <= 1'b0;
        end else begin
            if (cq_set)
                cq_v_r <= 1'b1;
            else if (x_cq_fire)
                cq_v_r <= 1'b0;
            if (x_cq_fire)
                cq_lf_r <= 1'b1;
            else if (cor_out_valid && cor_out_ready)
                cq_lf_r <= 1'b0;
        end
    end

    // C3 Stufe 3: Der Teiler-Arbiter (Clients hnap_chest, hnap_eq_track) entfällt ganz: x_dq_valid = 0, Antworten des
    // C3: Teilers werden angenommen (x_da_ready = 1) und verworfen; es kommen keine, weil nie ein Auftrag gestellt wird.
    wire               div_out_valid, div_out_ovf, div_out_dbz;
    wire [23:0]        div_out_q, div_out_r;
    wire [TAGW-1:0]    div_out_tag;
    wire               x_dq_ready;

    // ================================================================== C1b: Neustart des NG-Zweigs
    // C1b: (von unten hierher gezogen, weil er jetzt am Zustand der Arbiter hängt.) Wie bisher: ng_rst ist ein Register,
    // C1b: einen Takt nach rst bzw. ng_abbruch (tb_restart, t_abs beginnt neu bei 0) und dann 4 Takte lang; ng_rx_slot,
    // C1b: Decoder, Steuerung und ng_sw_rx werden zurückgesetzt, der Paketbau verwirft ein unvollständiges Paket.
    // C1b: Neu: ng_rst setzt auch Lader, FFT, CORDIC und Teiler zurück, auf denen der alte Empfang rechnet. Steht oder
    // C1b: läuft dort ein Auftrag des alten Empfangs (xw_bel), wartet der Neustart auf dessen Ende (ng_abw_r); so lange
    // C1b: nehmen die Auftragsregister nichts Neues an, die Wartezeit ist damit auf die laufenden Aufträge begrenzt
    // C1b: (Lader: höchstens ein NG-Auftrag davor und der eigene, rund 2 × 939 Takte; CORDIC, Teiler: Dutzende Takte).
    // C1b: Im Takt, in dem der Neustart ausgelöst wird, steht nichts an x_*_valid (xw_bel = 0); was danach ins
    // C1b: Auftragsregister kommt, wird erst nach ng_rst angeboten. Ohne Auftrag des alten Empfangs taktgleich zu vorher.
    reg  [2:0]         ng_rst_sr;
    wire               xw_bel    = la_v_r | own_v_r | cq_v_r | cq_lf_r;      // C1b; C3 Stufe 3: ohne dq_v_r, dq_lf_r
    wire               ng_abb    = ng_abbruch | ng_abw_r;                                       // C1b: Neustart verlangt
    wire               ng_abb_go = ng_abb && !xw_bel;                                           // C1b: … und jetzt möglich
    always @(posedge clk) begin
        if (rst) begin
            ng_rst_sr <= 3'd0;
            ng_rst    <= 1'b1;
            ng_abw_r  <= 1'b0;                               // C1b
        end else begin
            ng_abw_r  <= ng_abb && xw_bel;                   // C1b: Anker MA3
            ng_rst_sr <= {ng_rst_sr[1:0], ng_abb_go};        // C1b: war ng_abbruch
            ng_rst    <= ng_abb_go | (|ng_rst_sr);           // C1b: war ng_abbruch | (|ng_rst_sr)
        end
    end

    // C1b: Energie des letzten EIGENEN Laderauftrags von u_ngs (Kopf, Nr. 3). ld_ausg_ende: der Zähler der Laderausgabe
    // C1b: lo_idx läuft von 63 auf 0 um – genau einmal je Auftrag, einen Takt vor dem Zustand L_DONE des Laders und
    // C1b: zwei Takte vor done und den neuen res_* (hnap_rx_load.v:310-331). Gehört der Lader dabei nicht dem alten
    // C1b: Empfang (own_v_r = 0), ist es ein eigener Auftrag von u_ngs: ld_eig_r steht im Takt seines done.
    // C1b:   ld_fr_r     der angezeigte Wert res_energy gehört einem Auftrag des alten Empfangs (ab ld_done bis zum
    // C1b:               nächsten eigenen done)
    // C1b:   ld_e_eig_r  res_energy des letzten eigenen Auftrags (folgt res_energy, solange ld_fr_r = 0)
    // C1b: Rücksetzen mit ng_rst wie der Lader (dessen res_energy ist dann 0). Ein Takt Versatz der Erkennung wäre
    // C1b: ohne Folgen: abgetastet wird ng_ld_energy erst mit mess_valid, über 600 Takte nach dem letzten eigenen done.
    reg                ld_i63_r;                             // C1b: lo_idx stand im Vortakt auf 63
    reg                ld_eig_r;                             // C1b: Takt mit done eines eigenen Laderauftrags von u_ngs
    reg                ld_fr_r;                              // C1b
    reg  [37:0]        ld_e_eig_r;                           // C1b
    wire               ld_ausg_ende = ld_i63_r && (lo_idx == 6'd0);                             // C1b
    always @(posedge clk) begin                              // C1b
        if (ng_rst) begin
            ld_i63_r   <= 1'b0;
            ld_eig_r   <= 1'b0;
            ld_fr_r    <= 1'b0;
            ld_e_eig_r <= 38'd0;
        end else begin
            ld_i63_r <= (lo_idx == 6'd63);
            ld_eig_r <= ld_ausg_ende && !own_v_r;            // C1b: Anker MA2
            if (ld_done)
                ld_fr_r <= 1'b1;
            else if (ld_eig_r)
                ld_fr_r <= 1'b0;
            if (!ld_done && (!ld_fr_r || ld_eig_r))
                ld_e_eig_r <= ld_res_energy;
        end
    end
    wire [37:0]        ng_ld_energy = (ld_done || (ld_fr_r && !ld_eig_r)) ? ld_e_eig_r : ld_res_energy;   // C1b

    // ================================================================== Synchronisation
    wire        sy_start, sy_filt, sy_stop, sy_acq, sy_active, sy_busy, sy_win_err, sy_lim_en;
    wire [31:0] sy_start_n, sy_prev, sy_acq_n, sy_cfo, sy_coarse, sy_theta, sy_lim_n;
    wire [37:0] sy_rssi_e;
    wire [3:0]  sy_exp;
    wire [5:0]  sy_xa;
    wire signed [23:0] sy_xre, sy_xim;
    wire [2:0]  sy_state;
    wire [4:0]  sy_tries;
    wire        sy_ev_valid, sy_ev_reset;                    // C3: Ereignisse von u_sync an u_nsc (Stufe 2)
    wire [2:0]  sy_ev_kind;                                  // C3

    hnap_sync #(.TAGW(TAGW), .COR_TAG(0), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .W_FILE(W_FILE)) u_sync (
        .clk(clk), .rst(rst),
        .start(sy_start), .start_n(sy_start_n), .lim_en(sy_lim_en), .lim_n(sy_lim_n), .cfo_filt_en(sy_filt),
        .cfo_prev(sy_prev), .stop(sy_stop), .thr_det(thr_det), .thr_sync(thr_sync),
        .rb_t_wr(rb_t_wr),
        .ld_job_valid(s_ld_valid), .ld_job_ready(g_s && ld_job_ready), .ld_job_end(s_ld_end),
        .ld_job_fft(s_ld_fft), .ld_job_norm(s_ld_norm), .ld_job_mix_en(s_ld_mix_en),
        .ld_job_from_en(s_ld_from_en), .ld_job_mix_from(s_ld_mix_from), .ld_job_nref(s_ld_nref),
        .ld_job_theta(s_ld_theta), .ld_job_dtheta(s_ld_dtheta),
        .ld_done(ld_done && own_s), .ld_res_energy(ld_res_energy), .ld_res_exp(ld_res_exp),
        .ld_res_ok(ld_res_ok), .ld_res_theta_next(ld_res_theta_next),
        .ld_raw_valid(lo_raw_valid && own_s), .ld_out_idx(lo_idx), .ld_out_re(lo_re), .ld_out_im(lo_im),
        .fft_out_valid(fft_valid && own_s), .fft_out_idx(fft_idx), .fft_out_re(fft_re), .fft_out_im(fft_im),
        .fft_done(fft_done && own_s),
        .cor_in_valid(s_cin_v), .cor_in_ready(s_cin_r), .cor_in_mode(s_cin_mode), .cor_in_x(s_cin_x),
        .cor_in_y(s_cin_y), .cor_in_angle(s_cin_ang), .cor_in_tag(s_cin_tag),
        .cor_out_valid(s_cout_v), .cor_out_ready(s_cout_r), .cor_out_phase(cor_out_phase),
        .cor_out_mag_m(cor_out_mag_m), .cor_out_exp(cor_out_exp), .cor_out_zero(cor_out_zero),
        .acq(sy_acq), .acq_n(sy_acq_n), .cfo(sy_cfo), .cfo_coarse(sy_coarse), .rssi_e(sy_rssi_e),
        .acq_theta(sy_theta), .acq_exp(sy_exp),
        .x_rd_addr(sy_xa), .x_rd_re(sy_xre), .x_rd_im(sy_xim),
        .state(sy_state), .tries(sy_tries), .active(sy_active), .busy(sy_busy), .win_err(sy_win_err),
        .ev_valid(sy_ev_valid), .ev_kind(sy_ev_kind), .ev_n(), .ev_mr(), .ev_mi(), .ev_x(), .ev_phase(), .ev_e(),   // C3: ev_valid/_kind/_reset an u_nsc (Stufe 2)
        .ev_energy(), .ev_acq(), .ev_reset(sy_ev_reset), .ev_try(), .ev_dtau(), .ev_timer(), .ev_phase_cfo(),
        .ev_dtheta()
    );

    // C3: Stufe 2 „Umschaltung“ (C3-Naht §8.2, §18.2.2): ng_slotctl (u_nsc) ist die Ablaufsteuerung beider Rollen und
    // C3: ersetzt hnap_slotctl (u_sc) und hnap_slotctl_bs (u_sb) samt der Rollenauswahl ihrer Ausgänge. Reset rst wie
    // C3: u_sync, rx_en ungetort, role_ue = role_rx (Bericht C3.7/C3.12). cur_sym hat keinen Abnehmer (Sammelnetz).
    wire [3:0]         kx_n_r;                                                  // C1; C3: hierher gezogen; C4.14: Netz = u_ctx.s_n
    wire [31:0]        kx_dth_r;                                                // C1; C3: ebenso; C4.14: Netz = u_ctx.s_dtheta
    wire               nsc_st_req;                                              // C3
    wire [2:0]         nsc_st_sf;                                               // C3
    wire [5:0]         nsc_st_sym;                                              // C3
    wire [31:0]        cur_base;                                                // C3: Symbolraster für u_ngc, u_ngt
    wire [15:0]        cur_frame;                                               // C3
    wire [2:0]         cur_sf;                                                  // C3
    wire [5:0]         nsc_cur_sym;                                             // C3: kein Abnehmer
    wire               nsc_epoch_stb;                                           // C3
    wire [47:0]        nsc_epoch_t;                                             // C3
    wire               ra_stb;                                                  // C3: -> u_ngc
    wire [31:0]        ra_n0, ra_cfo;                                           // C3
    wire [15:0]        ra_frame, ra_timing;                                     // C3
    wire               nsc_synced, nsc_synced_once, ev_acq, ev_gain, ev_loss;   // C3
    wire [31:0]        nsc_sync_cfo, nsc_sync_t;                                // C3
    wire [37:0]        nsc_sync_e;                                              // C3

    ng_slotctl u_nsc (                                                          // C3
        .clk(clk), .rst(rst),
        .rx_en(rx_en), .role_ue(role_rx), .ng_sync(ng_sync), .ng_sync_neu(ng_sync_neu),
        .ktx_n(kx_n_r), .ktx_dtheta(kx_dth_r),
        .ng_abbruch(ng_abbruch), .tb_stb(tb_stb), .t_abs(t_abs), .rx_sym_start(rx_sym_start),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp), .rb_t_wr(rb_t_wr),
        .sy_start(sy_start), .sy_start_n(sy_start_n), .sy_lim_en(sy_lim_en), .sy_lim_n(sy_lim_n),
        .sy_cfo_filt_en(sy_filt), .sy_cfo_prev(sy_prev), .sy_stop(sy_stop),
        .sy_acq(sy_acq), .sy_acq_n(sy_acq_n), .sy_cfo(sy_cfo), .sy_rssi_e(sy_rssi_e), .sy_active(sy_active),
        .sy_ev_valid(sy_ev_valid), .sy_ev_kind(sy_ev_kind), .sy_ev_reset(sy_ev_reset),
        .st_req(nsc_st_req), .st_sf(nsc_st_sf), .st_sym(nsc_st_sym),
        .cur_base(cur_base), .cur_frame(cur_frame), .cur_sf(cur_sf), .cur_sym(nsc_cur_sym),
        .epoch_stb(nsc_epoch_stb), .epoch_t(nsc_epoch_t),
        .ra_stb(ra_stb), .ra_n0(ra_n0), .ra_frame(ra_frame), .ra_timing(ra_timing), .ra_cfo(ra_cfo),
        .synced(nsc_synced), .synced_once(nsc_synced_once), .ev_acq(ev_acq), .ev_gain(ev_gain),
        .ev_loss(ev_loss), .sync_cfo(nsc_sync_cfo), .sync_t(nsc_sync_t), .sync_e(nsc_sync_e),
        .sync_cfo_roh(sync_cfo_roh), .sync_st(sync_st), .cnt_sy(cnt_sy)
    );

    // ================================================================== Ablaufsteuerung UE / BS
    // C3: Stufe 2: u_sc (hnap_slotctl), u_sb (hnap_slotctl_bs) und die Rollenauswahl ihrer Ausgänge sind entfallen; die
    // C3: Synchronisation steuert u_nsc (oben). Stufe 3: u_chest, u_eq, u_ctx und u_be samt ihren Ruhewerten sind
    // C3: entfernt (C3-Naht §8.3); das S1-Fenster von hnap_sync liest niemand (Adresse 0).
    wire        ue_mode = role_rx;

    assign sy_xa        = 6'd0;                 // C3: S1-Fenster liest niemand mehr
    assign st_req       = nsc_st_req;           // C3: Symboltafel-Port rx an u_nsc
    assign st_sf        = nsc_st_sf;
    assign st_sym       = nsc_st_sym;
    assign epoch_stb    = nsc_epoch_stb;        // C3: Epochenbefehl von u_nsc (UE)
    assign epoch_t      = nsc_epoch_t;
    assign ev_sync_gain = ev_gain;
    assign ev_sync_loss = ev_loss;
    // C3: SYNC_CFO: am UE mit gültigem Kontext (kx_n_r ≠ 0) dessen Δθ, sonst das Frequenzwort von u_nsc (C3-Naht §18.2.2)
    assign sync_cfo     = (role_rx && (kx_n_r != 4'd0)) ? kx_dth_r : nsc_sync_cfo;
    assign sync_t       = nsc_sync_t;
    assign sync_e       = nsc_sync_e;
    assign ev_rach      = ev_ra;                // C3: IRQ_STATUS[3] = ev_ra (Paket Typ 12 in der RXQ)

    // C3 Stufe 3: Paketstrom 0xA5 des alten Empfangs (war u_be) entfällt; der Anschluss bleibt mit 0 belegt
    assign rxq_wr_valid = 1'b0;
    assign rxq_wr_data  = 32'd0;
    assign rxq_wr_last  = 1'b0;

    // ================================================================== NG: Empfang der NG-Datenschlitze
    // NG: Der ganze Abschnitt ist neu. Ablauf je Schlitz: ng_rx_ctl gibt den Schlitzauftrag (job_n0, Stufe, Kennung,
    // NG: Startwert des Frequenzworts) an ng_rx_slot; dessen Softwerte liegen danach in einer Bank von ng_softbuf
    // NG: (in ng_rx_slot); ng_rx_ctl gibt den Dekodierauftrag an ng_ldpc_dec (liest die Bank unmittelbar über
    // NG: sb_*, Tabellen über lrom_*), die Nutzbytes gehen an ng_rxq_pack (CRC16, Paket 0xA6 -> ngq_wr_*).
    wire               ng_sj_valid, ng_sj_ready, ng_sj_err;
    wire               ng_job_ready;                                            // C4.14: u_ngs.job_ready -> u_ctx.b_ready
    wire [31:0]        ng_sj_n0, ng_sj_dtheta;
    wire [3:0]         ng_sj_stufe;
    wire [7:0]         ng_sj_kenn;
    wire [5:0]         ng_sj_idx_c;                                             // C4.16: Verbindung aus ng_rx_ctl
    wire               ng_kin_rd, ng_kout_we, ng_kout_valid, ng_slot_akt;
    wire [4:0]         ng_kin_addr, ng_kout_addr;
    wire [35:0]        ng_kout_hg;
    wire [3:0]         ng_kout_n, ng_kout_e;
    wire [31:0]        ng_kout_dtheta;
    wire [39:0]        ng_kout_nn;
    wire signed [23:0] ng_kout_cfr, ng_kout_cfi;
    wire [7:0]         ng_slot_kenn;
    wire               ng_mess_valid, ng_mess_verloren;
    wire [7:0]         ng_mess_kenn;
    wire [3:0]         ng_mess_stufe, ng_mess_eref;
    wire signed [8:0]  ng_mess_tau8;
    wire [31:0]        ng_mess_dtheta;
    wire signed [17:0] ng_mess_a;
    wire [39:0]        ng_mess_pg, ng_mess_pu, ng_mess_ph, ng_mess_nn;
    wire [15:0]        ng_mess_snr_s, ng_mess_snr_n;
    wire [4:0]         ng_mess_snr_e;
    wire [1:0]         ng_mess_wahl, ng_mess_sh, ng_mess_fehl;
    wire [39:0]        ng_mess_pus;                                             // C4.7: noch ohne Abnehmer
    wire               ng_mess_sprung;                                          // C4.7
    wire [3:0]         ng_kout_m;                                               // C4.7
    wire signed [8:0]  ng_kout_tau;                                             // C4.7
    wire               ng_r_valid, ng_r_frei, ng_sb_re, ng_sb_valid;
    wire [3:0]         ng_r_stufe;
    wire [7:0]         ng_r_kenn;
    wire [12:0]        ng_sb_idx;
    wire [5:0]         ng_sb_data;
    wire               ng_slot_busy;                                            // C1b: ng_ld_energy steht jetzt oben (Schattenregister)
    wire [6:0]         ng_err_vec;
    // C1: Form und Maske des Schlitzauftrags, Softwerte des Steuerbereichs, Begleitung und Ergebnis von ng_sw_rx
    wire [1:0]         ng_sj_form;                                              // C1
    wire [2:0]         ng_sj_maske;                                             // C1
    wire               ng_sw_start, ng_sw_w_en, ng_sw_ende;                     // C1: ng_rx_slot -> ng_sw_rx
    wire [7:0]         ng_sw_kenn;                                              // C1: (ng_sw_rx braucht sie nicht)
    wire [2:0]         ng_sw_maske;                                             // C1
    wire [12:0]        ng_sw_w_addr;                                            // C1
    wire [5:0]         ng_sw_w_data;                                            // C1
    wire               ng_sr_mess;                                              // C1: ng_rx_ctl -> ng_sw_rx
    wire [2:0]         ng_sr_fehl, ng_sr_sf, ng_sr_maske;                       // C1
    wire [15:0]        ng_sr_frame;                                             // C1
    wire               ng_sw_fertig;                                            // C1: ng_sw_rx -> ng_rx_ctl
    wire [123:0]       ng_sw_satz;                                              // C1
    wire [2:0]         ng_sw_sf;                                                // C1
    wire [31:0]        sw_ue_dlctrl;                                            // C1: alte Form aus ng_sw_rx
    wire               sw_ue_dlctrl_stb, sw_cnt_treffer, sw_cnt_leer, ng_sw_busy;   // C1
    wire [3:0]         ng_cnt_verl;                                             // C1: ng_rx_ctl.cnt_verl
    wire [15:0]        ng_e_hi = ng_ld_energy[37:22];                           // C1: E[37:22] für ng_sw_rx (wie mess_e_hi von u_ngc)
    // C3: T3-Dekoder ng_tbv ↔ ng_sw_rx (Naht §5.1), Form und rach_timing der Begleitung, Ausgänge, die erst Stufe 2 braucht
    wire               tv_job_valid, tv_job_ready;                              // C3: ng_sw_rx -> ng_tbv / zurück
    wire [6:0]         tv_job_k;                                                // C3: Blocklänge K (Stufe 1: nur 36)
    wire               tv_sb_re, tv_sb_valid;                                   // C3: Softbit-Anforderung / Antwort
    wire [1:0]         tv_sb_strom;                                             // C3
    wire [5:0]         tv_sb_k;                                                 // C3
    wire [4:0]         tv_sb_data;                                              // C3: {z, m[3:0]}
    wire               tv_out_valid, tv_out_bit, tv_out_last;                   // C3: Blockbits ng_tbv -> ng_sw_rx
    wire [5:0]         tv_out_idx;                                              // C3
    wire               tv_busy;                                                 // C3: nur Beobachtung (Sammelnetz)
    wire [1:0]         ng_sr_form;                                              // C3: ng_rx_ctl -> ng_sw_rx (Stufe 1: immer 1)
    wire [15:0]        ng_sr_timing;                                            // C3: ebenso (Stufe 1: 0)
    wire               ng_sj_vorw0;                                             // C3: ng_rx_ctl: Vorwissen „Ablage 0“ (Stufe 1: 0)
    wire               cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad, ev_ra;     // C3: ng_sw_rx (Stufe 1: nie; Stufe 2: cnt_inc, IRQ)
    // C3: ein Symbolraster für ng_rx_ctl und ng_ton_det (Naht §8.1): Stufe 2: cur_base, cur_frame, cur_sf von u_nsc
    // C3: (Netze oben bei u_nsc).

    // NG: Kontext je Verbindung - Stufe A OHNE Speicher. Jeder Schlitz läuft als Anfangsschlitz (ktx_n = 0): das
    // NG: Frequenzwort kommt aus dem Referenzsymbol (Startwert ng_sj_dtheta, eindeutig bis ±4000 Hz darum,
    // NG: ng_ref_est.v:7), nichts wird über Schlitze gemittelt (job_mitteln = 0). ng_rx_slot liest dann nie über
    // NG: kin_rd; was es über kout_* ausgibt, wird verworfen. Ein Kontextspeicher je Verbindung (Plan §5 Nr. 7)
    // NG: schließt hier an: ng_kx_* und ng_mitteln aus dem Speicher der Verbindung ng_sj_kenn[7:4] zum Auftrag,
    // NG: ng_kin_hg am Leseport (ng_kin_rd/ng_kin_addr), ng_kout_* in den Speicher der Verbindung ng_slot_kenn[7:4]
    // NG: (gültig, solange ng_slot_akt = 1).
    // NG: Neustart des NG-Zweigs nach tb_restart (t_abs beginnt neu bei 0): ng_rx_slot, Decoder und Steuerung werden
    // NG: 4 Takte zurückgesetzt, der Paketbau verwirft nur ein Paket, dessen Bytes noch nicht vollständig sind (ein
    // NG: fertig empfangenes läuft zu Ende – die RXQ darf kein halbes Paket sehen). Verlorene Schlitze melden sich
    // NG: nicht eigens: tb_restart setzt STATUS.timebase_lost/den Sendeweg ohnehin neu auf.
    // NG: ng_rst ist ein Register (kurzer Weg in die Rücksetzeingänge): einen Takt nach rst bzw. ng_abbruch, 4 Takte lang.
    // C1b: Die Register ng_rst_sr/ng_rst stehen jetzt oben hinter den Arbitern (Abschnitt „Neustart des NG-Zweigs“):
    // C1b: der Neustart wartet dort auf das Ende eines Auftrags des alten Empfangs in den gemeinsamen Rechenwerken.

    // C4.14: Kontextspeicher u_ctx (ng_ctx_ram, c4_naht.md §3.5, §4.5) am Schlitzauftrag zwischen u_ngc und u_ngs. Er
    // C4.14: ersetzt die Kontextregister kx_* und die Weiche sj_vorw0 vor ng_kx_* (beides jetzt in u_ctx). kx_n_r und
    // C4.14: kx_dth_r bleiben als Netze (= s_n, s_dtheta) für ng_slotctl, SYNC_CFO und die Hierarchienamen von ng/tb/c3.
    // C4.14: a_idx: UE 0 (u_ctx rechnet dort ohnehin mit 0), BS der Nutzer aus ng_sj_kenn[7:4] (sj_idx von ng_rx_ctl
    // C4.14: fehlt noch, Sondierung/Gruppe folgen). a_ohne zusätzlich bei sw_en = 0 (Stand M2: ohne Kontext, wie kx_an).
    // C4.14: sj_nref von ng_rx_ctl (Auftrag „nur Referenz“ der Sondierung) -> u_ngs.job_nref und a_ohne von u_ctx.
    wire               ng_sj_nref;                                              // C4.14: von ng_rx_ctl
    wire               ng_sr_nref_c, ng_ev_sond_c;                              // C4.14: -> ng_sw_rx, cnt_c4[0]
    wire [5:0]         ng_sr_nutzer_c;
    // C4.16: Index der Verbindung = RX_DESC.nutzer[5:0] (vorher ng_sj_kenn[7:4] = nutzer[3:0]: Nutzer 16 … 63 trafen den
    // C4.16: Kontext, das Bit von NG_MITTEL und die Befehle von NG_KTX_ST eines anderen Nutzers – Nutzer u und u mod 16 teilten
    // C4.16: sich einen Kontext)
    wire [5:0]         ng_sj_idx   = role_rx ? 6'd0 : ng_sj_idx_c;              // C4.14, C4.16
    wire               ctx_a_ohne  = ng_sj_nref || !sw_en || (!role_rx && !ng_ktx_cfg[1]) || (ng_sj_form == 2'd3);   // C4.14
    wire               ctx_a_mitt  = role_rx ? ng_ktx_cfg[0] : (ng_ktx_cfg[1] && ng_mittel[ng_sj_idx]);              // C4.14
    wire               ctx_b_valid;                                             // C4.14: u_ctx -> u_ngs.job_valid
    wire [3:0]         ng_kx_n, ng_kx_m, ng_kx_e;                               // C4.14: von u_ctx
    wire [31:0]        ng_kx_dth;                                               // C4.14
    wire [39:0]        ng_kx_nn;                                                // C4.14
    wire signed [23:0] ng_kx_cfr, ng_kx_cfi;                                    // C4.14
    wire signed [8:0]  ng_kx_tau;                                               // C4.14
    wire [35:0]        ng_kin_hg;                                               // C4.14
    wire               ng_mitteln;                                              // C4.14
    wire [3:0]         ctx_s_m;                                                 // C4.14
    wire [5:0]         ctx_s_idx;                                               // C4.14
    wire               ctx_cnt_neu;                                             // C4.14

    ng_ctx_ram u_ctx (                                                          // C4.14
        .clk(clk), .rst(rst), .ng_rst(ng_rst), .rolle_ue(role_rx),
        .a_valid(ng_sj_valid), .a_ready(ng_sj_ready), .a_idx(ng_sj_idx), .a_ohne(ctx_a_ohne),
        .a_mitteln(ctx_a_mitt), .a_dtheta0(ng_sj_dtheta), .a_vorw0(ng_sj_vorw0),
        .b_valid(ctx_b_valid), .b_ready(ng_job_ready), .b_err(ng_sj_err),
        .ktx_n(ng_kx_n), .ktx_m(ng_kx_m), .ktx_dtheta(ng_kx_dth), .ktx_e(ng_kx_e), .ktx_nn(ng_kx_nn),
        .ktx_cfr(ng_kx_cfr), .ktx_cfi(ng_kx_cfi), .ktx_tau(ng_kx_tau), .job_mitteln(ng_mitteln),
        .kin_rd(ng_kin_rd), .kin_addr(ng_kin_addr), .kin_hg(ng_kin_hg),
        .kout_we(ng_kout_we), .kout_addr(ng_kout_addr), .kout_hg(ng_kout_hg), .kout_valid(ng_kout_valid),
        .kout_n(ng_kout_n), .kout_m(ng_kout_m), .kout_dtheta(ng_kout_dtheta), .kout_e(ng_kout_e),
        .kout_nn(ng_kout_nn), .kout_cfr(ng_kout_cfr), .kout_cfi(ng_kout_cfi), .kout_tau(ng_kout_tau),
        .kout_sprung(ng_mess_sprung),
        .ev_gain(ev_sync_gain), .c_idx(ng_ktx_idx), .c_wr(ng_ktx_wr), .c_wdata(ng_ktx_wdata), .c_clr(ng_ktx_clr),
        .c_hg_neu(ng_ktx_hg_neu), .c_alle(ng_ktx_alle),
        .s_n(kx_n_r), .s_m(ctx_s_m), .s_dtheta(kx_dth_r), .s_idx(ctx_s_idx), .cnt_neu(ctx_cnt_neu)
    );
    assign ktx_n       = kx_n_r;                                                // C1; C4.14: = u_ctx.s_n
    assign ktx_dtheta  = kx_dth_r;                                              // C1; C4.14: = u_ctx.s_dtheta
    assign ktx_m       = ctx_s_m;                                               // C4.14
    assign ktx_idx_akt = ctx_s_idx;                                             // C4.14
    assign cnt_c4      = {ctx_cnt_neu, ng_ev_sond_c};                           // C4.14: [0] ev_sond (BS: Paket Typ 9)

    // NG: Schlitz-Empfänger. Abtaststrom wie der alte Ringpuffer (tb_stb, t_abs[31:0]); die Anschlüsse für fremde
    // NG: Auftraggeber an Lader, CORDIC und Teiler bleiben unbenutzt (der alte Empfang behält seine Rechenwerke).
    // NG: Schalter wie in ng/tb/kette: sh_max 2, gerade 1, komplex 1.
    // C1b: Die fremden Anschlüsse sind jetzt belegt: x_ld_* aus dem Auftragsregister la_*, x_cq_* aus cq_*, x_dq_* aus
    // C1b: dq_* (Arbiter oben; C3 Stufe 3: x_dq_* auf 0, x_da_ready = 1); die Antworten und die gemeinsamen Datenleitungen tragen die Namen des alten Zweigs
    // C1b: (ld_done, lo_*, fft_*, ld_res_*, cor_out_*, div_out_*). rb_t_wr von u_ngs bleibt offen (eigenes Register oben).
    // C2: Auch ng_ton_det bekommt das eigene Register rb_t_wr (Kopf, Abschnitt C2); rb_t_wr von u_ngs bleibt offen.
    ng_rx_slot #(.SIN_FILE(SIN_FILE), .TW_FILE(TW_FILE), .REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .V_FILE(V_FILE),
                 .W64_FILE(W64_FILE), .PIL_FILE(PIL_FILE), .AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE),
                 .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .FORM_FILE(FORM_FILE),                      // C1: FORM_FILE
                 .KW(8), .STAU(128), .BEOB(0)) u_ngs (
        .clk(clk), .rst(ng_rst),
        .smp_stb(tb_stb), .t_abs(t_abs[31:0]), .rx_i(rx_i), .rx_q(rx_q),
        .job_valid(ctx_b_valid), .job_ready(ng_job_ready), .job_n0(ng_sj_n0), .job_stufe(ng_sj_stufe),
        .job_kenn(ng_sj_kenn), .job_mitteln(ng_mitteln), .job_sh_max(ng_ktx_cfg[5:4]), .job_gerade(1'b1),
        .job_komplex(1'b1), .job_form(ng_sj_form), .job_maske(ng_sj_maske), .job_err(ng_sj_err),      // C1: job_form, job_maske
        .job_nref(ng_sj_nref),                                                                        // C4.14: von ng_rx_ctl
        .ktx_n(ng_kx_n), .ktx_dtheta(ng_kx_dth), .ktx_e(ng_kx_e), .ktx_nn(ng_kx_nn), .ktx_cfr(ng_kx_cfr),  // C1: ng_kx_dth
        .ktx_cfi(ng_kx_cfi),
        .ktx_m(ng_kx_m), .ktx_tau(ng_kx_tau), .job_tau_sprung(ng_ktx_cfg[11:8]),  // C4.7; C4.14: von u_ctx, Wächter aus NG_KTX_CFG
        .kin_rd(ng_kin_rd), .kin_addr(ng_kin_addr), .kin_hg(ng_kin_hg),
        .kout_we(ng_kout_we), .kout_addr(ng_kout_addr), .kout_hg(ng_kout_hg), .kout_valid(ng_kout_valid),
        .kout_n(ng_kout_n), .kout_dtheta(ng_kout_dtheta), .kout_e(ng_kout_e), .kout_nn(ng_kout_nn),
        .kout_cfr(ng_kout_cfr), .kout_cfi(ng_kout_cfi),
        .kout_m(ng_kout_m), .kout_tau(ng_kout_tau),                               // C4.7: noch ohne Abnehmer
        .slot_akt(ng_slot_akt), .slot_kenn(ng_slot_kenn),
        .mess_valid(ng_mess_valid), .mess_kenn(ng_mess_kenn), .mess_stufe(ng_mess_stufe),
        .mess_tau8(ng_mess_tau8), .mess_dtheta(ng_mess_dtheta), .mess_a(ng_mess_a), .mess_pg(ng_mess_pg),
        .mess_pu(ng_mess_pu), .mess_ph(ng_mess_ph), .mess_nn(ng_mess_nn), .mess_snr_s(ng_mess_snr_s),
        .mess_snr_n(ng_mess_snr_n), .mess_snr_e(ng_mess_snr_e), .mess_wahl(ng_mess_wahl), .mess_sh(ng_mess_sh),
        .mess_verloren(ng_mess_verloren), .mess_eref(ng_mess_eref), .mess_fehl(ng_mess_fehl),
        .mess_pus(ng_mess_pus), .mess_sprung(ng_mess_sprung),                     // C4.7: noch ohne Abnehmer
        .r_valid(ng_r_valid), .r_stufe(ng_r_stufe), .r_kenn(ng_r_kenn), .sb_re(ng_sb_re), .sb_idx(ng_sb_idx),
        .sb_valid(ng_sb_valid), .sb_data(ng_sb_data), .r_frei(ng_r_frei),
        .sw_start(ng_sw_start), .sw_kenn(ng_sw_kenn), .sw_maske(ng_sw_maske), .sw_w_en(ng_sw_w_en),   // C1: Softwerte Form 1
        .sw_w_addr(ng_sw_w_addr), .sw_w_data(ng_sw_w_data), .sw_ende(ng_sw_ende),                     // C1
        .x_ld_valid(x_ld_valid), .x_ld_ready(x_ld_ready), .x_ld_end(la_end_r), .x_ld_fft(la_fft_r),        // C1b: ab hier
        .x_ld_norm(la_norm_r), .x_ld_mix_en(la_mix_r), .x_ld_from_en(la_from_r), .x_ld_mix_from(la_mfrom_r),
        .x_ld_nref(la_nref_r), .x_ld_theta(la_theta_r), .x_ld_dtheta(la_dth_r),
        .x_ld_done(ld_done), .x_fft_done(fft_done), .x_raw_valid(lo_raw_valid), .x_fft_valid(fft_valid),
        .lo_idx(lo_idx), .lo_re(lo_re), .lo_im(lo_im),
        .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im), .ld_res_energy(ld_res_energy), .ld_res_exp(ld_res_exp),
        .ld_res_ok(ld_res_ok), .ld_res_theta_next(ld_res_theta_next), .rb_t_wr(),
        .x_cq_valid(x_cq_valid), .x_cq_ready(x_cq_ready), .x_cq_mode(cq_mode_r), .x_cq_x(cq_x_r), .x_cq_y(cq_y_r),
        .x_cq_angle(cq_ang_r), .x_cq_tag(cq_tag_r), .x_ca_valid(cor_out_valid), .x_ca_ready(cor_out_ready),
        .cor_out_mode(cor_out_mode), .cor_out_tag(cor_out_tag), .cor_out_phase(cor_out_phase),
        .cor_out_mag(cor_out_mag), .cor_out_mag_m(cor_out_mag_m), .cor_out_exp(cor_out_exp),
        .cor_out_zero(cor_out_zero), .cor_out_xr(cor_out_xr), .cor_out_yr(cor_out_yr),
        .x_dq_valid(1'b0), .x_dq_ready(x_dq_ready), .x_dq_n(24'd0), .x_dq_d(24'd0), .x_dq_tag(4'd0),          // C3 Stufe 3: Teiler ohne fremden Auftraggeber
        .x_da_valid(div_out_valid), .x_da_ready(1'b1), .div_out_q(div_out_q), .div_out_r(div_out_r),
        .div_out_ovf(div_out_ovf), .div_out_dbz(div_out_dbz), .div_out_tag(div_out_tag),                   // C1b: bis hier
        .busy(ng_slot_busy), .err_vec(ng_err_vec)
    );

    // NG: LDPC-Decoder; Softwerte unmittelbar von der Leseseite des Softwertpuffers (Latenz 3 < SB_OFFEN)
    wire        ng_dj_valid, ng_dj_ready, ng_dj_err, ng_dj_neu;
    wire [3:0]  ng_dj_stufe;
    wire [1:0]  ng_dj_rv;
    wire [2:0]  ng_dj_platz;
    wire [4:0]  ng_dj_maxit;
    wire        ng_do_valid, ng_do_ready, ng_do_last, ng_do_merker, ng_dec_busy;
    wire [7:0]  ng_do_data;
    wire [4:0]  ng_do_its;

    ng_ldpc_dec #(.H(LDPC_H), .SB_OFFEN(8)) u_ngd (
        .clk(clk), .rst(ng_rst),
        .job_valid(ng_dj_valid), .job_ready(ng_dj_ready), .job_stufe(ng_dj_stufe), .job_rv(ng_dj_rv),
        .job_neu(ng_dj_neu), .job_platz(ng_dj_platz), .job_maxit(ng_dj_maxit), .job_err(ng_dj_err),
        .sb_re(ng_sb_re), .sb_idx(ng_sb_idx), .sb_valid(ng_sb_valid), .sb_data(ng_sb_data),
        .out_valid(ng_do_valid), .out_data(ng_do_data), .out_last(ng_do_last), .out_ready(ng_do_ready),
        .out_its(ng_do_its), .out_merker(ng_do_merker), .busy(ng_dec_busy), .it_puls(),
        .rom_ten(lrom_ten), .rom_taddr(lrom_taddr), .rom_tdata(lrom_tdata),
        .rom_ken(lrom_ken), .rom_kaddr(lrom_kaddr), .rom_kdata(lrom_kdata)
    );

    // NG: Paketbau 0xA6 (Bytepuffer, CRC16, Kopf mit 5 Worten)
    wire               ng_pk_start, ng_pk_idle, ng_pk_parity, ng_pk_done, ng_cnt_ok, ng_cnt_bad, ng_err_len;
    wire [3:0]         ng_pk_type, ng_pk_userid, ng_pk_stufe;
    wire [15:0]        ng_pk_frame, ng_pk_rssi;
    wire [2:0]         ng_pk_sf;
    wire [1:0]         ng_pk_slot, ng_pk_rv;
    wire [31:0]        ng_pk_cfo;
    wire signed [8:0]  ng_pk_tau8;
    wire [39:0]        ng_pk_pg, ng_pk_pu;
    // C1: Paket 0xA7: Kopfwort W5 und Verluststart von ng_rx_ctl, zweiter Eingang k_* von ng_sw_rx (Paket Typ 10)
    wire               ng_pk_c, ng_pv_start;                                    // C1
    wire [31:0]        ng_pk_w5;                                                // C1
    wire               ng_k_req, ng_k_start, ng_k_ok, ng_k_valid, ng_k_ready, ng_k_last;   // C1
    wire [3:0]         ng_k_type;                                               // C1
    wire [15:0]        ng_k_frame, ng_k_rssi;                                   // C1
    wire [2:0]         ng_k_sf;                                                 // C1
    wire [31:0]        ng_k_cfo, ng_k_w5;                                       // C1
    wire signed [8:0]  ng_k_tau8;                                               // C1
    wire [39:0]        ng_k_pg, ng_k_pu;                                        // C1
    wire [5:0]         ng_k_len, ng_k_its;                                      // C1
    wire [7:0]         ng_k_data;                                               // C1

    // C2: k-Eingang von ng_rxq_pack: ng_sw_rx (ng_k_*, Pakete Typ 10/11/12) und ng_ton_det (tk_*, Paket Typ 8).
    // C3: Stufe 2: Arbiter mit Besitzregister statt der Rollenweiche (Naht §6.3, §18.2.2): im Ruhezustand ng_sw_rx vor
    // C3: ng_ton_det (ng_sw_rx stellt an der BS jetzt k_req für Typ 12); mit k_start geht der Besitz an den Gewählten
    // C3: und hält bis k_done (das nächste done nach k_start gehört diesem Paket); k_start und k_ready nur an den Besitzer.
    wire               tk_req, tk_ok, tk_valid, tk_last;                        // C2: von ng_ton_det
    wire [3:0]         tk_type;                                                 // C2
    wire [15:0]        tk_frame, tk_rssi;                                       // C2
    wire [2:0]         tk_sf;                                                   // C2
    wire [1:0]         tk_slot;                                                 // C2
    wire [31:0]        tk_cfo, tk_w5;                                           // C2
    wire signed [8:0]  tk_tau8;                                                 // C2
    wire [39:0]        tk_pg, tk_pu;                                            // C2
    wire [5:0]         tk_len, tk_its;                                          // C2
    wire [7:0]         tk_data;                                                 // C2
    reg                kb_v_r;                                                  // C3: k-Eingang belegt (k_start … k_done)
    reg                kb_t_r;                                                  // C3: Besitzer: 0 ng_sw_rx, 1 ng_ton_det
    wire               k_sel_t  = kb_v_r ? kb_t_r : !ng_k_req;                  // C3: gewählte Quelle (1 = ng_ton_det)
    wire               k_st_w   = ng_k_start && !k_sel_t;                       // C3: k_start an ng_sw_rx
    wire               k_st_t   = ng_k_start &&  k_sel_t;                       // C3: k_start an ng_ton_det
    wire               k_rd_w   = ng_k_ready && !k_sel_t;                       // C3: k_ready an ng_sw_rx
    wire               k_rd_t   = ng_k_ready &&  k_sel_t;                       // C3: k_ready an ng_ton_det
    always @(posedge clk) begin                                                 // C3
        if (ng_rst) begin
            kb_v_r <= 1'b0;
            kb_t_r <= 1'b0;
        end else if (ng_k_start) begin
            kb_v_r <= 1'b1;
            kb_t_r <= k_sel_t;
        end else if (kb_v_r && ng_pk_done) begin
            kb_v_r <= 1'b0;
        end
    end
    wire               mk_req   = k_sel_t ? tk_req : ng_k_req;   // C2; C3: k_sel_t
    wire [3:0]         mk_type  = k_sel_t ? tk_type : ng_k_type;   // C2; C3: k_sel_t
    wire [15:0]        mk_frame = k_sel_t ? tk_frame : ng_k_frame;   // C2; C3: k_sel_t
    wire [2:0]         mk_sf    = k_sel_t ? tk_sf : ng_k_sf;   // C2; C3: k_sel_t
    wire [1:0]         mk_slot  = k_sel_t ? tk_slot : 2'd0;   // C2: ng_sw_rx legt 0 an (Naht §5.4); C3: k_sel_t
    wire [31:0]        mk_cfo   = k_sel_t ? tk_cfo : ng_k_cfo;   // C2; C3: k_sel_t
    wire signed [8:0]  mk_tau8  = k_sel_t ? tk_tau8 : ng_k_tau8;   // C2; C3: k_sel_t
    wire [15:0]        mk_rssi  = k_sel_t ? tk_rssi : ng_k_rssi;   // C2; C3: k_sel_t
    wire [39:0]        mk_pg    = k_sel_t ? tk_pg : ng_k_pg;   // C2; C3: k_sel_t
    wire [39:0]        mk_pu    = k_sel_t ? tk_pu : ng_k_pu;   // C2; C3: k_sel_t
    wire [31:0]        mk_w5    = k_sel_t ? tk_w5 : ng_k_w5;   // C2; C3: k_sel_t
    wire [5:0]         mk_len   = k_sel_t ? tk_len : ng_k_len;   // C2; C3: k_sel_t
    wire               mk_ok    = k_sel_t ? tk_ok : ng_k_ok;   // C2; C3: k_sel_t
    wire [5:0]         mk_its   = k_sel_t ? tk_its : ng_k_its;   // C2; C3: k_sel_t
    wire               mk_valid = k_sel_t ? tk_valid : ng_k_valid;   // C2; C3: k_sel_t
    wire [7:0]         mk_data  = k_sel_t ? tk_data : ng_k_data;   // C2; C3: k_sel_t
    wire               mk_last  = k_sel_t ? tk_last : ng_k_last;   // C2; C3: k_sel_t

    ng_rxq_pack u_ngp (
        .clk(clk), .rst(rst),
        .start(ng_pk_start), .abbruch(ng_rst), .idle(ng_pk_idle), .h_type(ng_pk_type), .h_userid(ng_pk_userid),
        .h_stufe(ng_pk_stufe), .h_frame(ng_pk_frame), .h_sf(ng_pk_sf), .h_slot(ng_pk_slot), .h_rv(ng_pk_rv),
        .h_parity(ng_pk_parity), .h_cfo(ng_pk_cfo), .h_tau8(ng_pk_tau8), .h_rssi_e_hi(ng_pk_rssi),
        .h_pg(ng_pk_pg), .h_pu(ng_pk_pu),
        .h_c(ng_pk_c), .h_w5(ng_pk_w5), .v_start(ng_pv_start),                                        // C1
        .k_req(mk_req), .k_start(ng_k_start), .k_type(mk_type), .k_frame(mk_frame), .k_sf(mk_sf),           // C1; C2: mk_* (Rollenweiche)
        .k_slot(mk_slot),                                                                                   // C2
        .k_cfo(mk_cfo), .k_tau8(mk_tau8), .k_rssi_e_hi(mk_rssi), .k_pg(mk_pg), .k_pu(mk_pu),                // C1; C2: mk_*
        .k_w5(mk_w5), .k_len(mk_len), .k_ok(mk_ok), .k_its(mk_its), .k_valid(mk_valid),                     // C1; C2: mk_*
        .k_ready(ng_k_ready), .k_data(mk_data), .k_last(mk_last),                                           // C1; C2: mk_*
        .in_valid(ng_do_valid), .in_ready(ng_do_ready), .in_data(ng_do_data), .in_last(ng_do_last),
        .in_its(ng_do_its), .in_merker(ng_do_merker),
        .done(ng_pk_done), .cnt_ok(ng_cnt_ok), .cnt_bad(ng_cnt_bad), .err_len(ng_err_len),
        .wr_valid(ngq_wr_valid), .wr_ready(ngq_wr_ready), .wr_data(ngq_wr_data), .wr_last(ngq_wr_last)
    );

    // NG: Steuerung: Schlitzwahl durch Mithören (UE: Nachschlagen von hnap_slotctl, DLCTRL-Zuweisung; BS:
    // NG: Nachschlagen von hnap_slotctl_bs, gelatchte Zuweisung, ctx_valid, USERTAB), Aufträge, Paketstart.
    // NG: Startwert des Frequenzworts am UE: Δθ des alten Kontexts 0 (ue_sync_cfo = SYNC_CFO), an der BS 0.
    // NG: Wert E[37:22] im Paketkopf: Energie des zuletzt geladenen Fensters des Schlitzes (res_energy des
    // NG: Laders in ng_rx_slot steht bis zum nächsten Ladeauftrag, also noch im Takt von mess_valid).
    // C1b: Der Lader lädt jetzt auch Fenster des alten Empfangs; ng_ld_energy ist deshalb das Schattenregister mit der
    // C1b: Energie des letzten eigenen Auftrags von u_ngs (oben, hinter dem Neustart) – derselbe Wert wie bisher.
    // C3: Das Symbolraster kommt über cur_base/cur_frame/cur_sf (oben; Stufe 1: aus hnap_slotctl bzw. hnap_slotctl_bs
    // C3: gewählt), die Eingänge für Systemblock und Anfrage liegen auf ihren Ruhewerten (Naht §18.2.1).
    wire [3:0]  ng_ut_user;
    wire        ng_err_slot, ng_ctl_busy;
    wire        ng_cnt_komb;                                                    // C2: ng_rx_ctl.cnt_komb -> cnt_ng[7]
    wire        ng_cnt_ton;                                                     // C2: ng_ton_det.cnt_ton -> cnt_ng[6]

    ng_rx_ctl #(.N0_KORR_UE(N0_KORR_UE), .N0_KORR_BS(N0_KORR_BS), .MAXIT(LDPC_MAXIT)) u_ngc (
        .clk(clk), .rst(ng_rst),
        .rx_en(rx_en), .role_ue(ue_mode), .ue_userid(4'd0), .ue_stufe(4'd15), .bc_stufe(4'd15),           // C3 Stufe 3: ohne Wirkung bei sw_en = 1 (Ruhewerte)
        .dth_ue(nsc_sync_cfo),                                                                        // C3: u_nsc.sync_cfo
        .sw_en(sw_en), .ue_u2_akt(ue_u2_akt),                                                         // C1
        .harq_en(harq_en), .ue_t2_akt(ue_t2_akt), .ng_harq_clr(ng_harq_clr),                          // C2
        .sb_lesen(ng_ue_id[18]), .ue_u1_akt(ue_u1_akt), .ra_vorw(ng_sync[11]),                         // C3: Stufe 2
        .st_valid(st_valid), .st_ent(st_ent),
        .cur_base(cur_base), .cur_frame(cur_frame), .cur_sf(cur_sf),                                  // C3: ein Symbolraster (waren ue_cur_n/_frame/_sf, bs_cur_base/_frame/_sf)
        .ra_stb(ra_stb), .ra_n0(ra_n0), .ra_frame(ra_frame), .ra_timing(ra_timing), .ra_cfo(ra_cfo),  // C3: Stufe 2: von u_nsc
        .ue_acq(1'b0), .ue_dlc_job(1'b0), .ue_dlctrl_stb(1'b0), .ue_dl_asg(8'd0),                     // C3: Mithör-Eingänge des toten Zweigs: Ruhewerte
        .bs_cur_rach(1'b0),                                                                           // C3: ebenso
        .lat_assign0(40'd0), .lat_assign1(40'd0), .ctx_valid(16'd0),                                  // C3 Stufe 3: Register entfallen, Ruhewerte
        .ut_user(ng_ut_user), .ut_valid(1'b0), .ut_stufe(4'd15),                                      // C3 Stufe 3: USERTAB entfallen
        .lat_rxd0(lat_rxd0), .lat_rxd1(lat_rxd1),                                                     // C1
        .sw_fertig(ng_sw_fertig), .sw_satz(ng_sw_satz), .sw_sf(ng_sw_sf),                             // C1
        .sr_mess(ng_sr_mess), .sr_fehl(ng_sr_fehl), .sr_frame(ng_sr_frame), .sr_sf(ng_sr_sf),         // C1
        .sr_maske(ng_sr_maske),                                                                       // C1
        .sr_form(ng_sr_form), .sr_timing(ng_sr_timing),                                               // C3: Form und rach_timing an ng_sw_rx
        .lat_sond0(lat_sond0), .lat_sond1(lat_sond1), .ue_sond_akt(ue_sond_akt),                     // C4.14
        .sj_nref(ng_sj_nref), .sr_nref(ng_sr_nref_c), .sr_nutzer(ng_sr_nutzer_c),                     // C4.14
        .sj_valid(ng_sj_valid), .sj_ready(ng_sj_ready), .sj_n0(ng_sj_n0), .sj_stufe(ng_sj_stufe),
        .sj_kenn(ng_sj_kenn), .sj_idx(ng_sj_idx_c), .sj_dtheta(ng_sj_dtheta), .sj_form(ng_sj_form), .sj_maske(ng_sj_maske), // C1: sj_form, sj_maske
        .sj_vorw0(ng_sj_vorw0), .sj_err(ng_sj_err),                                                   // C3: sj_vorw0 (Stufe 2: Weiche vor ng_kx_*)
        .mess_valid(ng_mess_valid), .mess_kenn(ng_mess_kenn), .mess_tau8(ng_mess_tau8),
        .mess_dtheta(ng_mess_dtheta), .mess_pg(ng_mess_pg), .mess_pu(ng_mess_pu),
        .mess_e_hi(ng_ld_energy[37:22]), .mess_fehl(ng_mess_fehl),
        .r_valid(ng_r_valid), .r_stufe(ng_r_stufe), .r_kenn(ng_r_kenn), .r_frei(ng_r_frei),
        .sb_valid(ng_sb_valid),
        .dj_valid(ng_dj_valid), .dj_ready(ng_dj_ready), .dj_stufe(ng_dj_stufe), .dj_rv(ng_dj_rv),
        .dj_neu(ng_dj_neu), .dj_platz(ng_dj_platz), .dj_maxit(ng_dj_maxit), .dj_err(ng_dj_err),
        .d_out_valid(ng_do_valid), .d_out_ready(ng_do_ready), .d_out_last(ng_do_last),
        .pk_start(ng_pk_start), .pk_idle(ng_pk_idle), .pk_type(ng_pk_type), .pk_userid(ng_pk_userid),
        .pk_stufe(ng_pk_stufe), .pk_frame(ng_pk_frame), .pk_sf(ng_pk_sf), .pk_slot(ng_pk_slot),
        .pk_rv(ng_pk_rv), .pk_parity(ng_pk_parity), .pk_cfo(ng_pk_cfo), .pk_tau8(ng_pk_tau8),
        .pk_rssi_e_hi(ng_pk_rssi), .pk_pg(ng_pk_pg), .pk_pu(ng_pk_pu),
        .pk_c(ng_pk_c), .pk_w5(ng_pk_w5), .pv_start(ng_pv_start), .cnt_verl(ng_cnt_verl),             // C1
        .cnt_komb(ng_cnt_komb), .ng_harq_st(ng_harq_st),                                              // C2
        .err_slot(ng_err_slot), .busy(ng_ctl_busy)
    );

    // C1: Steuerwort-Empfang des Endgeräts (Naht §5): Softwerte des Steuerbereichs → Kandidaten → Dekoder → Treffer,
    // C1: Schlitzsätze, Paket Typ 10, ue_dlctrl in der alten Form. Bei sw_en = 0 still.
    // C3: Der Dekoder ist ng_tbv (u_ntv, Kode T3) über tv_* statt hnap_viterbi27 über den x-Anschluss (C3-Naht §5, §6);
    // C3: sr_form/sr_timing nennen die Blockart (Stufe 1: immer Steuerwort). Die Pulse für Systemblock und Anfrage
    // C3: (cnt_sb_*, cnt_ra_*, ev_ra) braucht erst Stufe 2.
    ng_sw_rx #(.PERM_FILE(SWPERM_FILE)) u_ngw (
        .clk(clk), .rst(ng_rst),
        .sw_en(sw_en), .ng_ue_id(ng_ue_id[17:0]),                                                     // C3: [17:0] (Bit 18 sb_lesen geht an ng_rx_ctl, Stufe 2)
        .harq_en(harq_en),                                                                            // C2
        .sr_mess(ng_sr_mess), .sr_fehl(ng_sr_fehl), .sr_frame(ng_sr_frame), .sr_sf(ng_sr_sf), .sr_maske(ng_sr_maske),
        .sr_form(ng_sr_form), .sr_timing(ng_sr_timing),                                               // C3
        .sr_nref(ng_sr_nref_c), .sr_nutzer(ng_sr_nutzer_c), .ng_ue_grp(ng_ue_grp),                    // C4.14
        .mess_dtheta(ng_mess_dtheta), .mess_tau8(ng_mess_tau8), .mess_e_hi(ng_e_hi), .mess_pg(ng_mess_pg),
        .mess_pu(ng_mess_pu),
        .sw_start(ng_sw_start), .sw_maske(ng_sw_maske), .sw_w_en(ng_sw_w_en), .sw_w_addr(ng_sw_w_addr),
        .sw_w_data(ng_sw_w_data), .sw_ende(ng_sw_ende),
        .tv_job_valid(tv_job_valid), .tv_job_ready(tv_job_ready), .tv_job_k(tv_job_k),                // C3: ab hier ng_tbv (waren zwölf sx_*)
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k), .tv_sb_valid(tv_sb_valid),
        .tv_sb_data(tv_sb_data), .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit),
        .tv_out_last(tv_out_last),                                                                    // C3: bis hier
        .sw_fertig(ng_sw_fertig), .sw_satz(ng_sw_satz), .sw_sf(ng_sw_sf),
        .k_req(ng_k_req), .k_start(k_st_w), .k_done(ng_pk_done), .k_type(ng_k_type), .k_frame(ng_k_frame),
        .k_sf(ng_k_sf), .k_cfo(ng_k_cfo), .k_tau8(ng_k_tau8), .k_rssi_e_hi(ng_k_rssi), .k_pg(ng_k_pg), .k_pu(ng_k_pu),
        .k_w5(ng_k_w5), .k_len(ng_k_len), .k_ok(ng_k_ok), .k_its(ng_k_its), .k_valid(ng_k_valid),
        .k_ready(k_rd_w), .k_data(ng_k_data), .k_last(ng_k_last),                                    // C3: k_start/k_ready vom Arbiter
        .ue_dlctrl(sw_ue_dlctrl), .ue_dlctrl_stb(sw_ue_dlctrl_stb),
        .cnt_treffer(sw_cnt_treffer), .cnt_leer(sw_cnt_leer),
        .cnt_sb_ok(cnt_sb_ok), .cnt_sb_bad(cnt_sb_bad), .cnt_ra_ok(cnt_ra_ok), .cnt_ra_bad(cnt_ra_bad),   // C3: Stufe 2: cnt_inc[7:4]
        .ev_ra(ev_ra), .ev_sond(ng_ev_sond_c), .busy(ng_sw_busy)                                      // C3: ev_ra (Stufe 2: cnt_inc[9], IRQ_STATUS[3]); C4 B2: ev_sond
    );

    // C3: T3-Dekoder der Steuerworte (C3-Naht §5; ab Stufe 2 auch Systemblock und Anfrage). Einziger Auftraggeber ist
    // C3: ng_sw_rx: Auftrag tv_job_*, Softbits auf Anforderung (tv_sb_*, Antwort von u_ngw genau 2 Takte später),
    // C3: K Blockbits tv_out_* ohne Gegendruck. Reset ng_rst wie u_ngw (tv_job_ready ist während ng_rst und 3 Takte
    // C3: danach 0). ng/tb/c3 liest u_ntv.tv_job_valid, tv_job_ready, tv_job_k, tv_out_valid, tv_out_last.
    ng_tbv u_ntv (                                                              // C3
        .clk(clk), .rst(ng_rst),
        .tv_job_valid(tv_job_valid), .tv_job_ready(tv_job_ready), .tv_job_k(tv_job_k),
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k),
        .tv_sb_valid(tv_sb_valid), .tv_sb_data(tv_sb_data),
        .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit), .tv_out_last(tv_out_last),
        .tv_busy(tv_busy)
    );

    // C2: Tonerkennung der Basisstation (Naht §4): hört bei hnap_slotctl_bs mit (Tafeleintrag Typ 13), holt das Fenster
    // C2: des Tonsymbols als Client 2 über den Lader-Arbiter oben, rechnet auf den 64 FFT-Werten und gibt das Paket
    // C2: Typ 8 über die Rollenweiche an den k-Eingang von ng_rxq_pack. Rauschring aus den Messwerten der
    // C2: UL-Referenzen. Bei ton_en = 0, sw_en = 0 oder am UE still (en = 0).
    wire        ngt_en = sw_en && ton_en && !role_rx;                           // C2
    // C4.14: Rauschring nur aus Aufträgen mit sj_nref = 0 (c4_naht.md §4.5): Merker des von u_ngs angenommenen Auftrags
    // C4.14: (Aufträge laufen nacheinander, der nächste frühestens 11 Takte nach mess_valid, §17 B2)
    reg         ngt_nref_r;
    always @(posedge clk) begin
        if (ng_rst)
            ngt_nref_r <= 1'b0;
        else if (ctx_b_valid && ng_job_ready)
            ngt_nref_r <= ng_sj_nref;
    end
    wire        ngt_nr = ng_mess_valid && !role_rx && (ng_mess_fehl == 2'd0) && !ngt_nref_r;   // C2; C4.14: ohne Sondierung

    ng_ton_det #(.N0_KORR_BS(N0_KORR_BS), .TON_FILE(TON_FILE), .RING_REGEL(TON_RING_REGEL)) u_ngt (     // C2; C3: RING_REGEL (Vorgabe 1 = Stand C2)
        .clk(clk), .rst(ng_rst),
        .en(ngt_en), .ng_ton(ng_ton),
        .rx_en(rx_en), .st_valid(st_valid), .st_ent(st_ent),
        .bs_cur_base(cur_base), .bs_cur_frame(cur_frame), .bs_cur_sf(cur_sf),                          // C3: Raster von u_nsc
        .nr_stb(ngt_nr), .nr_pu(ng_ktx_cfg[2] ? ng_mess_pus : ng_mess_pu),   // C4.14: pu_mitte
        .nr_pg(ng_mess_pg), .nr_eref(ng_mess_eref),
        .t_ld_valid(t_ld_valid), .t_ld_ready(t_ld_ready), .t_ld_end(t_ld_end),
        .t_ld_done(t_ld_done), .t_fft_valid(t_fft_valid), .t_fft_done(t_fft_done),
        .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im),
        .ld_res_exp(ld_res_exp), .ld_res_ok(ld_res_ok), .ld_res_energy(ld_res_energy), .rb_t_wr(rb_t_wr),
        .k_req(tk_req), .k_start(k_st_t), .k_done(ng_pk_done), .k_type(tk_type), .k_frame(tk_frame),
        .k_sf(tk_sf), .k_slot(tk_slot), .k_cfo(tk_cfo), .k_tau8(tk_tau8), .k_rssi_e_hi(tk_rssi),
        .k_pg(tk_pg), .k_pu(tk_pu), .k_w5(tk_w5), .k_len(tk_len), .k_ok(tk_ok), .k_its(tk_its),
        .k_valid(tk_valid), .k_ready(k_rd_t), .k_data(tk_data), .k_last(tk_last),
        .cnt_ton(ng_cnt_ton)
    );

    // C1: Ausgangsweiche (Naht §2, §5.3): IRQ_STATUS[2], Commit-Fenster (ng_axil_regs) und ng_tx_ctl sehen bei
    // C1: sw_en = 1 das Ergebnis von ng_sw_rx, sonst das DLCTRL des Backends (wie M2)
    // C3 Stufe 3: ohne Backend; bei sw_en = 0 liegt 0 an (ng_core legt sw_en seit Stufe 2 fest auf 1)
    assign ue_dlctrl     = sw_en ? sw_ue_dlctrl     : 32'd0;                    // C1; C3 Stufe 3: war be_ue_dlctrl
    assign ue_dlctrl_stb = sw_en && sw_ue_dlctrl_stb;                           // C1; C3 Stufe 3: war be_ue_dlctrl_stb
    assign cnt_ng        = {ng_cnt_komb, ng_cnt_ton, ng_cnt_verl, sw_cnt_leer, sw_cnt_treffer};     // C1; C2: + [7], [6]
    // C2: Prüfsumme eines DL-Datenpakets an ng_tx_ctl (Naht §3.1): Puls cnt_ok des Paketbaus, Kopfregister von u_ngc
    assign q_ok_stb      = ng_cnt_ok && sw_en && role_rx && (ng_pk_type == 4'd0);                   // C2
    assign q_ok_slot     = ng_pk_slot;                                                              // C2
    assign q_ok_sf       = ng_pk_sf;                                                                // C2

    // NG: Fehlermerker von ng_rx_slot (bleiben dort bis rst, dürfen im Betrieb nie kommen): jeder neu gesetzte
    // NG: Merker gibt einen Puls auf err_budget
    reg  [6:0]  ng_err_r;
    reg         ng_err_p_r;
    always @(posedge clk) begin
        if (rst) begin
            ng_err_r   <= 7'd0;
            ng_err_p_r <= 1'b0;
        end else begin
            ng_err_r   <= ng_err_vec;
            ng_err_p_r <= |(ng_err_vec & ~ng_err_r);
        end
    end

    // NG: Ende des neuen Abschnitts

    /* verilator lint_on PINCONNECTEMPTY */

    // ================================================================== Register-/Statusausgaenge
    // NG: CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA (cnt_inc[0]/[1]) zählen die NG-Datenpakete (das alte Backend bekommt
    // NG: keine Datenaufträge mehr, seine beiden Pulse bleiben 0 und sind nur der Form halber verodert)
    // C3: Stufe 2 (Naht §9): [4] Systemblock gültig, [5] ungültig, [6] Anfrage gültig, [7] ungültig, [8] ev_acq von
    // C3: u_nsc, [9] ev_ra; [2]/[3] 0. cnt_sb_tx ([4]) und ue_ra_done ([6]) kommen in ng_core dazu (ODER dort).
    assign cnt_inc        = {ev_ra, ev_acq, cnt_ra_bad, cnt_ra_ok, cnt_sb_bad, cnt_sb_ok, 2'b00,
                             ng_cnt_bad, ng_cnt_ok};                                       // NG: war {..., be_cnt_crc}; C3: Stufe 2; Stufe 3: ohne be_cnt_crc
    assign st_synced      = nsc_synced;                                                     // C3: u_nsc
    assign st_synced_once = nsc_synced_once;                                                // C3: u_nsc
    assign st_sync_state  = {1'b0, sync_st[7:5], 1'b0, sy_state};                           // C3: {0, zustand, 0, sy_state}
    assign st_s1_tries    = {3'd0, sy_tries};
    // NG: + verlorener NG-Schlitz (ng_rx_ctl.err_slot), Längenfehler im Paketbau, neuer Fehlermerker von ng_rx_slot
    assign err_budget     = sy_win_err |                                                    // C3: ohne u_sc/u_sb; Stufe 3: ohne u_be, u_eq
                            ng_err_slot | ng_err_len | ng_err_p_r;                          // NG

    // nicht weiter benutzte Ausgaenge der Teilmodule (Diagnose)
    /* verilator lint_off UNUSEDSIGNAL */
    // C1b: ld_busy und fft_ovf gibt es hier nicht mehr (Lader und FFT in u_ngs); cor_out_mode, div_out_r, div_out_dbz
    // C1b: kommen jetzt von dort
    wire unused_ok = &{1'b0, cor_out_mode, div_out_r, div_out_dbz, sy_active, sy_busy, compat};   // C3 Stufe 3: ganzes compat
    // C3: Stufe 3: Ausgänge von hnap_sync und u_ngs, die nur der entfernte alte Empfang las (Kanalschätzung, Entzerrer,
    // C3: Teiler); Kennung des Nutzers aus ng_rx_ctl (USERTAB entfallen); rxq_wr_ready (kein Paket 0xA5 mehr)
    wire unused_s3 = &{1'b0, sy_coarse, sy_theta, sy_exp, sy_xre, sy_xim, cor_out_mag, cor_out_xr, cor_out_yr,
                       div_out_valid, div_out_ovf, div_out_q, div_out_tag, x_dq_ready, ng_ut_user, rxq_wr_ready};
    // NG: Kontext aus und Beobachtungswerte von ng_rx_slot (Anschluss eines Kontextspeichers, Statistik), Status
    // C1: kout_valid/_n/_dtheta/_cfr/_cfi und ng_pk_done sind jetzt benutzt (Kontextregister, ng_sw_rx); dazu sw_kenn, busy
    wire unused_ng = &{1'b0, ng_slot_akt,                                       // C4.14: kin_*, kout_* an u_ctx
                       ng_slot_kenn, ng_mess_stufe, ng_mess_a, ng_mess_ph, ng_mess_nn, ng_mess_snr_s,
                       ng_mess_snr_n, ng_mess_snr_e, ng_mess_wahl, ng_mess_sh, ng_mess_verloren,
                       ng_ld_energy[21:0], ng_slot_busy, ng_dec_busy, ng_ctl_busy, ng_sw_kenn, ng_sw_busy,   // C2: ng_mess_eref ist benutzt (ng_ton_det)
                       tv_busy, nsc_cur_sym,
                       ng_ktx_cfg[7:6], ng_ktx_cfg[3]};                                           // C4.14: Sondierung angeschlossen                                                                           // C4.14: Ruhewert                                                                // C3: Stufe 2: tv_busy und cur_sym ohne Abnehmer
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
