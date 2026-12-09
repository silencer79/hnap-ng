// ng_rx_ctl.v - Steuerung des NG-Empfangs neben der unveränderten alten Ablaufsteuerung (ng/fpga/einbau_plan.md
// §1.4, Schritt A9; Entscheidungen und Belege: ng/fpga/einbau_m2.md §2)
//
// Dieses Modul rechnet nichts. Es
//   1. hört bei hnap_slotctl (UE) bzw. hnap_slotctl_bs (BS) mit, wann ein Datenschlitz beginnt (Tabelleneintrag
//      Typ 11 = NG_REF des gerade nachgeschlagenen Symbols) und entscheidet, ob und mit welcher Stufe empfangen wird;
//   2. gibt den Schlitzauftrag an ng_rx_slot (job_n0, Stufe, Kennung, Startwert des Frequenzworts);
//   3. merkt je Schlitz die Kopffelder und die Messwerte unter einer 4-bit-Marke (Kennung des Schlitzes);
//   4. gibt je voller Bank des Softwertpuffers einen Dekodierauftrag an ng_ldpc_dec, gibt die Bank frei, sobald der
//      Decoder alle E Softwerte geholt hat, und startet ng_rxq_pack mit den Kopffeldern des Schlitzes.
// Die alten Module bleiben unberührt (kein Eingriff in ihre Signale, nur Mithören): Steuerkanäle und Synchronisation
// laufen bitgleich weiter; die Typen 11/12 lösen im alten Pfad weiterhin nichts aus.
//
// Schlitzwahl (dieselbe Entscheidung, die die alten Module für Datenschlitze treffen)
//   Ereignis: st_valid (Antwort von hnap_symtab auf das Nachschlagen der alten Ablaufsteuerung) mit st_ent[11:8] = 11
//     bei rx_en = 1; Slot = st_ent[7:6]. In diesem Takt gelten die cur_*-Ausgänge der alten Steuerung für das Symbol.
//   UE (role_ue = 1; hnap_slotctl.v:249-250, 511-555): Zuweisung asg = dl_asg[2·slot +: 2] des letzten DLCTRL
//     (Schattenregister von ue_dlctrl[7:0], übernommen mit ue_dlctrl_stb). Steht das DLCTRL-Ergebnis noch aus
//     (Schatten von dlc_pend_r: gesetzt mit dem angenommenen DLCTRL-Auftrag an das Backend, gelöscht mit
//     ue_dlctrl_stb bzw. einer neuen Akquisition), wird darauf gewartet. asg = 1: Unicast, Stufe ue_stufe
//     (UE_ID[11:8]), Pakettyp 0, userid = ue_userid; asg = 2: Broadcast, Stufe bc_stufe (NG_CFG[3:0]), Pakettyp 1,
//     userid 1; sonst kein Empfang.
//   BS (role_ue = 0; hnap_slotctl_bs.v:337-342, 613-624): Nutzer = Nibble LO[16 + 4·slot +: 4] der gelatchten
//     Zuweisung der Parität rx_sf[0]; empfangen wird, wenn Nutzer ≠ 0, ctx_valid[Nutzer] = 1 und USERTAB.valid = 1
//     (das alte Backend verwarf den Kanal sonst, hnap_slotctl_bs.v:722); Stufe = USERTAB.ul_stufe, Pakettyp 4.
//     ABWEICHUNG: USERTAB wird am Schlitzbeginn gelesen, nicht am Schlitzende (ng_rx_slot braucht die Stufe mit dem
//     Auftrag), und zwar zwei Takte nach dem Ereignis (Wartetakt J_UT: die Abfrage liegt dann einen vollen Takt
//     an). Die Abfrage der USERTAB (ut_user) gehört jetzt diesem Modul; die alte BS-Steuerung braucht sie nur
//     für Datenschlitze, die es in symtab_ng1 nicht mehr gibt.
//   Stufe 15 (ungültig): kein Auftrag.
// Schlitzlage job_n0 (erster Wert der Schutzzeit des Referenzsymbols, Kopf von ng_rx_slot.v) – Stand bis C2; seit C3
//   in beiden Rollen n0 = cur_base + N0_KORR (Abschnitt C3 unten; in Stufe 1 legt ng_rx_chain cur_base = ue_cur_n − 67 an):
//   UE: n0 = ue_cur_n − 67 + N0_KORR_UE. ue_cur_n = Fensterende des alten Laders für dieses Symbol = Symbolbeginn
//       + 67 (hnap_slotctl.v:491: erstes Symbol endet bei s + 68, Epoche s + 1 = erster Wert der Schutzzeit).
//   BS: n0 = bs_cur_base + N0_KORR_BS. bs_cur_base = Beginn b des BS-Symbols (hnap_slotctl_bs.v:245, 563).
//   ng_rx_slot lädt daraus die Fenster n0 + 68·s + 2 … n0 + 68·s + 65 (BS: b + 2 … b + 65 wie Plan §1.4).
// Vorwissen (Stufe A): jeder Schlitz läuft als Anfangsschlitz (ktx_n = 0, außerhalb verdrahtet); sj_dtheta ist nur
//   der Startwert der Schätzung aus dem Referenzsymbol (eindeutig bis ±4000 Hz um den Startwert, ng_ref_est.v:7):
//   UE dth_ue (Δθ des alten Kontexts 0 = SYNC_CFO), BS 0.
// Kennung sj_kenn[7:0] = {Verbindung[3:0], Marke[3:0]}: Verbindung = Nutzer (BS) bzw. 0 (UE) – für einen späteren
//   Kontextspeicher je Verbindung (slot_kenn[7:4] von ng_rx_slot); Marke = laufende Nummer des Auftrags mod 16.
//   Gleichzeitig unterwegs sind höchstens 5 Schlitze (Ablauf, Demapper, 2 Bänke, Decoder), 16 Plätze reichen.
// Dekodierauftrag: Stufe = r_stufe der Bank, rv/neu/Platz aus der Marke (Stufe A fest rv = 0, neu = 1, Platz 0;
//   die Felder laufen bis zum Paketkopf mit), höchstens MAXIT Durchläufe. Nacheinander: ein neuer Auftrag erst, wenn
//   der Decoder sein letztes Byte abgegeben hat und ng_rxq_pack wieder frei ist. ng_rxq_pack wird mit dem ersten
//   Byte des Decoders gestartet (kein Abbruchweg nötig, falls der Decoder den Auftrag mit dj_err ablehnt).
// Nie hängen: ein Schlitzauftrag, den ng_rx_slot nicht annimmt, verfällt mit dem nächsten Schlitzbeginn; kommt der
//   Decoder nicht nach, füllen sich beide Bänke, ng_rx_slot bricht den folgenden Schlitz mit mess_fehl[1] ab.
//   err_slot pulst für jeden verlorenen Schlitz (mess_fehl ≠ 0, verfallener Auftrag, sj_err, dj_err, fehlende
//   Bankfreigabe) → ERR_STATUS.budget; ein Paket gibt es dann nicht.
//
// C1: Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §2.1 Nr. 9; ng/fpga/c1_naht.md §4, §6.2, §7.5); Änderungen mit
// C1: "// C1:" markiert. Mit sw_en = 0 verhält sich das Modul wie im Stand M2 (gleiche Aufträge, gleiche Pakete, gleiche
// C1: Takte; neu sind nur die Zählerpulse cnt_verl, Naht §2).
// C1: Ereignisse: Datenschlitz = Typ 11 mit Art st_ent[1:0] = 0 (Art ≠ 0 bei sw_en = 0: wie LEER, Naht §1.2);
// C1:   Steuerbereich = Typ 11 mit Art 1 (SREF, DL 2) bei sw_en = 1, nur am UE. Auftrag Form 1 (sj_form = 1, Stufe 0,
// C1:   sj_maske = ue_u2_akt ? 011 (KU) : 111 (K0), abgetastet beim Ereignis; n0, Kennung, Startwert wie ein Datenschlitz).
// C1:   Ab dem Ereignis bis sw_fertig von ng_sw_rx steht der Merker „Steuerbereich offen“ (sw_offen_r).
// C1: UE, sw_en = 1: ein Datenschlitz wartet in J_ENT, solange der Merker steht (Halten von D0), und nimmt dann den Satz
// C1:   seines Schlitzes aus sw_satz, wenn sw_fertig dieses Unterrahmens kam (sw_gilt_r: gesetzt mit sw_fertig, gelöscht
// C1:   beim nächsten Ereignis Steuerbereich und bei rx_en = 0) und sw_sf = sf des Schlitzes: art 0 → kein Auftrag;
// C1:   art 1 → Pakettyp 0, art 2 → Pakettyp 1; Stufe, rv, neu, Platz, Prozess, Kennung aus dem Satz; W0.userid = 0.
// C1:   UE_ID, bc_stufe, das DLCTRL-Schattenregister wirken dann nicht.
// C1: BS, sw_en = 1: Eintrag e = lat_rxd<bs_cur_sf[0]>[16·slot +: 16] zum Ereignis: Stufe e[15:12] (15 → kein Auftrag),
// C1:   rv e[11:10], Pakettyp 4, W0.userid = e[3:0], sj_kenn[7:4] = e[3:0], W5.kennung = {10'd0, e[5:0]}; neu = 1,
// C1:   Platz = 0 fest (Naht §6.2, LDPC_H = 1). USERTAB, ctx_valid und die UL-Nibbles wirken dann nicht.
// C1: Begleitung von ng_sw_rx (sr_*): sr_mess = mess_valid des Form-1-Auftrags (kombinatorisch, ng_sw_rx übernimmt die
// C1:   Messwerte im selben Takt) mit sr_fehl = 0/1/2 (gültig/Fenster/Rückstau), oder ein Takt nach dem Verfall bzw.
// C1:   job_err eines Form-1-Auftrags mit sr_fehl = 3; sr_frame/sr_sf/sr_maske = die des Form-1-Auftrags.
// C1: Verlorene Schlitze (Naht §6.2 „Verloren“): Puls in cnt_verl je Ursache – [0] mess_fehl[0] Fenster, [1] mess_fehl[1]
// C1:   Rückstau, [2] Auftrag verfallen oder sj_err, [3] dj_err – für alle Aufträge (auch Form 1, auch bei sw_en = 0).
// C1:   Bei sw_en = 1 zusätzlich je angeordnetem Datenschlitz ohne Datenpaket ein Paket 0xA7 mit len 0 über
// C1:   ng_rxq_pack.v_start: W0/W1 wie angeordnet (Typ, Nutzer, Stufe, frame, sf, slot, rv), W5 mit verloren = 1 … 4.
// C1:   Vorgemerkt wird je Ursache ein Paket (Platz „Messwerte“ für Fenster/Rückstau, Platz „Auftrag“ für Verfall und
// C1:   sj_err; dj_err geht ohne Platz direkt in den Paketbau); abgegeben in D_IDLE vor der nächsten Bank. ENTSCHEIDUNG:
// C1:   ein zweiter Verlust derselben Ursache vor der Abgabe überschreibt den Platz (nur der Zähler zählt beide) – bei
// C1:   einem Schlitz je 13 Symbole und einem Paketbau von höchstens 1 100 Takten kommt das nur bei voller RXQ vor.
// C1:   ENTSCHEIDUNG: ein Datenschlitz, der in J_ENT auf sw_fertig wartet und dabei verfällt, war noch nicht angeordnet:
// C1:   Zählerpuls [2], aber kein Paket. Verfällt ein angeordneter Auftrag (J_JOB), wird seine Marke vergeben (Kopffelder
// C1:   in der Tafel), damit das Paket sie lesen kann. Die Bankfreigabe ohne alle Softwerte (darf nicht vorkommen) zählt
// C1:   nur in err_slot: ihr Datenpaket ist schon gestartet.
// C1: Paketkopf: pk_c = sw_en (0xA7) und pk_w5 = {kennung, prozess, neu, sendungen 0, platz, verloren, 0, maske 0}
// C1:   (Naht §7.5) zu jedem Daten- und Verlustpaket; Kennung/Prozess stehen dafür in der Tafel je Marke.
//
// C2: Meilenstein C2, Arbeitspaket C2.9 (ng/fpga/c2_naht.md §5.3, §7.5, §7.6, §11 Nr. 2, 3, 7; einbau_plan_c.md §5.2);
// C2: Änderungen mit "// C2:" markiert. Mit harq_en = 0 und ue_t2_akt = 0 (ton_en = 0) verhält sich das Modul wie im
// C2: Stand C1a (gleiche Aufträge, gleiche Pakete, gleiche Takte; Prüfstand ng/tb/sw_rx Teil ctl, C7).
// C2:   Klasse beim Ereignis Steuerbereich: sj_maske = {!ue_u2_akt, !ue_t2_akt, !ue_t2_akt} – K0 111, KU 011, KT 100,
// C2:   KTU 000. KTU: kein Form-1-Auftrag; einen Takt nach dem Ereignis sr_mess mit sr_fehl = 5 („nicht hörbar“),
// C2:   sr_maske 000 und Rahmen/sf des Ereignisses, ohne Zählerpuls; ng_sw_rx meldet sofort sw_fertig (alle Sätze art 0)
// C2:   und das leere Paket Typ 10 mit W5.verloren = 5. Die Datenschlitze warten wie immer auf sw_fertig.
// C2:   UE, harq_en = 1: je DL-Prozess p drei Merker b[p] (bekannt), n[p] (NDI), g[p] (Pufferplatz p trägt den laufenden
// C2:   Block). Schlitz mit art 1 (Satz: platz = Prozess p, neu = NDI-Bit d, ng_sw_rx): Wechsel = !b[p] ∨ (n[p] ≠ d) →
// C2:   n[p] ← d, b[p] ← 1, g[p] ← 0; Dekodierauftrag mit Platz p, rv aus dem Satz, neu = !g[p]; mit der Annahme
// C2:   g[p] ← 1. art 2 (Rundsendung, Anmeldeantwort): Platz = Satz.platz (die BS sendet Prozess 7), neu = 1, mit der
// C2:   Annahme g[Platz] ← 0; b, n unberührt. BS, harq_en = 1: rv, neu, Platz = RX_DESC [11:10], [9], [8:6], keine
// C2:   Merker, Prozess 0. harq_en = 0: neu 1, Platz 0 wie C1.
// C2:   Sendungszähler s[q] je Platz q (2 bit, rst): mit der Annahme eines Dekodierauftrags sendungen = neu ? 0 : s[q],
// C2:   danach s[q] ← neu ? 1 : min(s[q] + 1, 3); bei neu = 0 ein Puls cnt_komb (→ cnt_ng[7], CNT_HARQ_KOMB).
// C2:   W5 = {kennung, prozess, neu, sendungen, platz, verloren, 0, 000}; ein Verlustpaket trägt neu und sendungen so, wie
// C2:   sie der Dekodierauftrag gehabt hätte, ohne Merker und Zähler zu ändern. ng_harq_st = {g, b, n} (UE; BS 0).
// C2: ENTSCHEIDUNGEN (von der Naht offen gelassen):
// C2:   (E1) Die Merker eines Schlitzes ändern sich einen Takt nach seiner Entscheidung in J_ENT (Register hm_set_r); ein
// C2:        Ereignis oder rx_en = 0 im Takt der Entscheidung hebt beides auf (der Schlitz bekommt dann keinen Auftrag).
// C2:   (E2) ng_harq_clr und rst löschen auch n (bei b = 0 wirkt n nicht; NG_HARQ liest danach 0). Kommen clr und ein
// C2:        anderes Ereignis in einem Takt, gewinnt clr.
// C2:   (E3) Lehnt der Decoder einen Auftrag mit Merkern ab (dj_err, Verlust 4), wird g[p] wieder 0: der Decoder hat den
// C2:        Platz nicht angefasst (ng_ldpc_dec.v:25-26) – mit g = 1 würde die nächste Sendung mit dem alten Inhalt
// C2:        kombiniert. Das Verlustpaket trägt neu und sendungen des abgelehnten Auftrags (Register dj_neu, send_r).
// C2:   (E4) Fällt das Ereignis KTU auf den Verfall eines älteren Form-1-Auftrags (kommt nicht vor: das Ereignis D0 jedes
// C2:        Unterrahmens lässt einen offenen Form-1-Auftrag vorher verfallen), meldet sr_mess den Verfall (sr_fehl 3), die
// C2:        Meldung KTU entfällt; kein Datenschlitz dieses Unterrahmens bekommt einen Auftrag.
// C2:   (E5) Verlustpakete (Befund C1.16: bei längerem Rückstau zählte CNT_VERLOREN_STAU mehr, als Pakete kamen, weil ein
// C2:        zweiter Verlust derselben Ursache den vorgemerkten überschrieb). Entschieden nach C1-Naht §6.2 („je
// C2:        angeordnetem Schlitz … ein Paket“), weil die MAC in C2 jede Sendung bucht (C2-Naht §10 H12): bei harq_en = 1
// C2:        geht der überschriebene ältere Eintrag in einen Überlaufspeicher mit 4 Plätzen; abgegeben werden zuerst dessen
// C2:        Einträge (der älteste zuerst), dann die beiden Vormerkplätze, dann die nächste Bank. Ist der Speicher voll,
// C2:        verdrängt ein neuer Eintrag den ältesten (sonst läge seine Marke bei stehender RXQ bald 16 Aufträge zurück und
// C2:        die Tafel je Marke wäre überschrieben). Zähler = Pakete, solange höchstens 4 überschriebene Einträge zugleich
// C2:        warten (Rückstau allein: bis 5 verlorene Schlitze bei stehender RXQ, 4 Schlitze je Unterrahmen, also gut ein
// C2:        Unterrahmen = 17 ms); überschreiben beide Ursachen im selben Takt, nimmt der Speicher nur den Eintrag
// C2:        „Messwerte“ auf. Bei harq_en = 0 bleibt das Überschreiben wie in C1.
// C2:   (E6) Der Sendungszähler läuft auch bei harq_en = 0 und an der BS; sichtbar ist er nur über W5.sendungen bei neu = 0.
//
// C3: Meilenstein C3, Arbeitspaket C3.9 (ng/fpga/c3_naht.md §1 Nr. 8, §3.2, §4.1, §8; einbau_plan_c.md §5.3 Zeile C3.9);
// C3: Änderungen mit "// C3:" markiert. Mit ra_stb = 0, sb_lesen = 0 und ue_u1_akt = 0 verhält sich das Modul wie im
// C3: Stand C2 (gleiche Aufträge, gleiche Pakete, gleiche Takte), wenn cur_base den Symbolbeginn trägt.
// C3:   Ein Symbolraster für beide Rollen: cur_base (Abtastnummer des ersten Werts der Schutzzeit des nachgeschlagenen
// C3:   Symbols), cur_frame, cur_sf ersetzen ue_cur_n, ue_cur_frame, ue_cur_sf, bs_cur_base, bs_cur_frame, bs_cur_sf.
// C3:   Schlitzlage n0 = cur_base + N0_KORR_UE bzw. + N0_KORR_BS (der Abzug 67 am UE entfällt; C3-Naht §3.2).
// C3:   ZUSAMMENBAU Stufe 1 „T3“ (C3-Naht §8.1, alter Ablauf hnap_slotctl/hnap_slotctl_bs mit symtab_ng3):
// C3:     cur_base = role_rx ? ue_cur_n − 32'd67 : bs_cur_base, cur_frame = role_rx ? ue_cur_frame : bs_cur_frame,
// C3:     cur_sf = role_rx ? ue_cur_sf : bs_cur_sf; Ruhewerte ra_stb = 0, ra_n0 = 0, ra_frame = 0, ra_timing = 0,
// C3:     ra_cfo = 0, ra_vorw = 0, sb_lesen = 0, ue_u1_akt = 0; sj_vorw0 bleibt 0 (offen), sr_form ist immer 1,
// C3:     sr_timing = 0; beide gehen an ng_sw_rx. Alle übrigen Anschlüsse wie C2.
// C3:   ZUSAMMENBAU Stufe 2 „Umschaltung“ (C3-Naht §8.2): cur_base/cur_frame/cur_sf, ra_stb, ra_n0, ra_frame,
// C3:     ra_timing, ra_cfo von ng_slotctl (gelten im Takt von st_valid bzw. von ra_stb bis zum nächsten ra_stb);
// C3:     ra_vorw = ng_sync[11], sb_lesen = ng_ue_id[18], ue_u1_akt von ng_tx_ctl; st_valid/st_ent weiter von
// C3:     hnap_symtab (Port rx, nachgeschlagen von ng_slotctl); dth_ue = ng_slotctl.sync_cfo; die Mithör-Eingänge des
// C3:     Zweigs sw_en = 0 auf Ruhe: bs_cur_rach = 0, ue_acq = 0, ue_dlc_job = 0, ue_dlctrl_stb = 0, ue_dl_asg = 0
// C3:     (lat_assign0/1, ctx_valid, ut_*, ue_userid, ue_stufe, bc_stufe bleiben bis Stufe 3 verdrahtet).
// C3:     sj_vorw0 = 1 mit dem Auftrag: ng_rx_chain legt an ng_rx_slot den Kontext n = 1, dtheta = 0, cf = 0.
// C3:   Ereignis Systemblock (UE): Typ 11 mit Art 2 bei sw_en = 1, role_ue = 1, sb_lesen = 1. Auftrag Form 2 (sj_form 2,
// C3:     Stufe 0, sj_maske 0, n0 und Startwert wie jeder UE-Auftrag, sj_vorw0 = 0), Marke 11 in der Tafel. Steht beim
// C3:     Ereignis ue_u1_akt (das UE sendet U1 von UL-SF0): kein Auftrag, einen Takt nach dem Ereignis sr_mess mit
// C3:     sr_fehl = 5, sr_form = 2, Rahmen und sf des Ereignisses, ohne Zählerpuls (wie KTU). Ohne sb_lesen ist der
// C3:     Eintrag wie LEER. An der BS löst Art 2 und Art 3 nichts aus, am UE Art 3 nichts.
// C3:   Ereignis Anfrage (BS): ra_stb bei sw_en = 1, role_ue = 0, rx_en = 1. Auftrag Form 3 (sj_form 3, Stufe 0,
// C3:     sj_maske 0, sj_n0 = ra_n0 + N0_KORR_BS, sj_vorw0 = ra_vorw, sj_dtheta = ra_vorw ? 0 : ra_cfo), Marke 12;
// C3:     Begleitung sr_form = 3, sr_frame = ra_frame, sr_sf = 0, sr_timing = ra_timing.
// C3:   Begleitung (sr_*): die Register des Form-1-Auftrags (f1_*) tragen jetzt den offenen Auftrag der Form 1, 2
// C3:     oder 3 (höchstens einer zugleich: mess_valid eines Auftrags kommt vor dem nächsten Ereignis dieser Art);
// C3:     sr_form nennt die Form. sr_mess/sr_fehl laufen für alle drei Formen gleich (0 gültig, 1 Fenster, 2 Rückstau,
// C3:     3 Auftrag verfallen oder abgelehnt, 5 nicht hörbar); cnt_verl zählt mit. Ein Datenschlitz wartet nur auf einen
// C3:     offenen Steuerbereich (Form 1). Aufträge der Formen 2 und 3 geben weder Dekodierauftrag noch Datenpaket noch
// C3:     Verlustpaket (das Paket Typ 11 bzw. 12 baut ng_sw_rx).
// C3: ENTSCHEIDUNGEN (von der C3-Naht offen gelassen):
// C3:   (F1) Fällt ra_stb auf ein Ereignis Datenschlitz desselben Takts (kommt nicht vor: die RA-Akquisition wird in
// C3:        UL-SF0/53 … 54 gemeldet, der nächste Typ-11-Eintrag mit Art 0 der BS liegt in UL-SF1), gewinnt die Anfrage;
// C3:        das Ereignis Datenschlitz entfällt ohne Zähler. Ein älterer, noch nicht angenommener Auftrag verfällt mit
// C3:        ra_stb wie mit jedem Ereignis, und ein nicht angenommener Auftrag Form 3 verfällt mit dem nächsten Ereignis
// C3:        (sr_fehl = 3 → Paket Typ 12 mit verloren = 3; so gibt es je ra_stb genau ein Paket).
// C3:   (F2) sr_timing ist ra_timing unmittelbar (kein eigenes Register): ng_slotctl hält die Werte bis zum nächsten
// C3:        ra_stb, also mindestens einen Rahmen; ng_sw_rx übernimmt mit sr_mess.
// C3:   (F3) ra_vorw und ra_cfo werden bei der Entscheidung gelesen (zwei Takte nach ra_stb, Zustand J_ENT), ra_n0 und
// C3:        ra_frame im Takt von ra_stb; ue_u1_akt wird beim Ereignis abgetastet (wie ue_u2_akt).
// C3:   (F4) sr_form steht nach rst auf 1 (in Stufe 1 gibt es nur die Form 1).
// C3:   (F5) Trifft die Meldung „Systemblock nicht hörbar“ auf den Verfall eines älteren Auftrags der Form 1 … 3 im
// C3:        selben Takt, meldet sr_mess den Verfall (sr_fehl 3), die Meldung „nicht hörbar“ entfällt (wie E4 bei KTU).
//
// C4: Meilenstein C4, Arbeitspaket C4.8 (ng/fpga/c4_naht.md §2.2, §4.3, §6, §7, §17 F2); Änderungen mit "// C4:"
// C4: markiert. Mit lat_sond0[6] = lat_sond1[6] = 0 und ue_sond_akt = 0 verhält sich das Modul wie im Stand C3
// C4: (gleiche Aufträge, gleiche Pakete, gleiche Takte).
// C4:   Ereignis Sondierung (BS): st_valid ∧ Typ 14 ∧ BS ∧ rx_en ∧ lat_sond<cur_sf[0]>[6] (lat_sond = mit lat_mask[4]
// C4:     gelatchtes RX_SOND der Parität: {valid, nutzer[5:0]}). Auftrag „nur Referenz“: sj_nref = 1, sj_n0 = cur_base +
// C4:     N0_KORR_BS, sj_form 0, sj_stufe 0, sj_maske 0, sj_dtheta 0, sj_vorw0 0, sj_idx = nutzer, sj_kenn = {nutzer[3:0],
// C4:     Marke}; in der Tafel Pakettyp PT_SOND = 9. Ohne gültigen Eintrag kein Auftrag. Am UE löst Typ 14 nichts aus.
// C4:     Gilt ohne sw_en (der Schalter ist lat_sond.valid; das Paket baut ng_sw_rx nur bei sw_en = 1).
// C4:   Begleitung: die Register f1_* nehmen auch einen Auftrag mit sj_nref auf (sj_fire ∧ (sj_form ≠ 0 ∨ sj_nref));
// C4:     sr_nref = 1, sr_nutzer = nutzer des Eintrags, sr_frame/sr_sf des Ereignisses, sr_form 0, sr_maske 0;
// C4:     sr_fehl wie bei Form 1 … 3 (0 gültig, 1 Fenster, 3 verfallen oder abgelehnt). Ein Auftrag „nur Referenz“ gibt
// C4:     weder Dekodierauftrag noch Daten- noch Verlustpaket (das Paket Typ 9 baut ng_sw_rx); cnt_verl zählt mit.
// C4:   Klasse KS (UE): Ereignis Steuerbereich bei ue_sond_akt = 1 → sj_maske 000 wie KTU: kein Auftrag, einen Takt
// C4:     nach dem Ereignis sr_mess mit sr_fehl = 5 („nicht hörbar“).
// C4: ENTSCHEIDUNGEN (von der C4-Naht offen gelassen):
// C4:   (G1) Fällt ra_stb auf ein Ereignis Sondierung desselben Takts (kommt nicht vor: UL 32 gegen UL-SF0/53 … 54),
// C4:        gewinnt die Anfrage wie in C3 (F1); die Sondierung entfällt ohne Zähler.
// C4:   (G2) Ein nicht angenommener Auftrag „nur Referenz“ verfällt mit dem nächsten Ereignis: sr_mess mit sr_fehl = 3,
// C4:        sr_nref = 1 und dem Nutzer des Eintrags (→ Paket Typ 9 mit verloren = 3), kein Verlustpaket.
`timescale 1ns/1ps
`default_nettype none

module ng_rx_ctl #(
    parameter integer N0_KORR_UE = 0,           // Zuschlag zu job_n0 am UE in Abtastwerten (vorzeichenbehaftet)
    parameter integer N0_KORR_BS = 0,           // ebenso an der BS (z. B. +2, wenn das UE mit --ta-korr -2 sendet)
    parameter [4:0]   MAXIT      = 5'd20        // LDPC-Durchläufe höchstens (ng/tb/kette: 20)
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // ---- Konfiguration --------------------------------------------------------------------------------------
    input  wire               rx_en,            // CTRL.rx_enable
    input  wire               role_ue,          // ROLE[1]
    input  wire [3:0]         ue_userid,        // wie an hnap_slotctl (UE_ID[3:0] bzw. 1 ohne Anmeldung)
    input  wire [3:0]         ue_stufe,         // UE_ID[11:8] stufe_dl
    input  wire [3:0]         bc_stufe,         // NG_CFG[3:0]
    input  wire [31:0]        dth_ue,           // Δθ des alten Kontexts 0 (hnap_slotctl.sync_cfo)
    input  wire               sw_en,            // C1: NG_CFG.sw_en (ng_cfg[4])
    input  wire               ue_u2_akt,        // C1: ng_tx_ctl: UL-Schlitz 2 entschieden (Klasse KU), Pegel
    input  wire               harq_en,          // C2: NG_CFG.harq_en (ng_cfg[5] & sw_en), Pegel
    input  wire               ue_t2_akt,        // C2: ng_tx_ctl: PTT für T2 angefordert (Klasse KT), Pegel
    input  wire               ng_harq_clr,      // C2: Puls: NG_HARQ.clr – alle DL-Prozesse unbekannt
    input  wire               sb_lesen,         // C3: NG_UE_ID.sb_lesen (ng_ue_id[18]): Systemblock empfangen, Pegel
    input  wire               ue_u1_akt,        // C3: ng_tx_ctl: UL-Schlitz 1 entschieden (überdeckt den Systemblock), Pegel
    input  wire               ra_vorw,          // C3: NG_SYNC.ra_vorw (ng_sync[11]): Anfrage mit Vorwissen „Ablage 0“, Pegel
    // ---- Mithören: Symboltabelle, Ablaufsteuerung -----------------------------------------------------------
    input  wire               st_valid,
    input  wire [11:0]        st_ent,
    input  wire [31:0]        cur_base,         // C3: Beginn des nachgeschlagenen Symbols (erster Wert der Schutzzeit)
    input  wire [15:0]        cur_frame,        // C3
    input  wire [2:0]         cur_sf,           // C3
    input  wire               ra_stb,           // C3: ng_slotctl: RA-Akquisition im zulässigen Bereich (BS), Puls
    input  wire [31:0]        ra_n0,            // C3: erster Wert der Schutzzeit der Referenz der Anfrage (s + 1)
    input  wire [15:0]        ra_frame,         // C3: Rahmen des RA-Fensters
    input  wire [15:0]        ra_timing,        // C3: rach_timing (s16)
    input  wire [31:0]        ra_cfo,           // C3: Frequenzwort der Sync zur Akquisition
    input  wire               ue_acq,           // hnap_slotctl.ev_acq
    input  wire               ue_dlc_job,       // DLCTRL-Auftrag vom Backend angenommen (bj_valid & bj_ready, Typ 3)
    input  wire               ue_dlctrl_stb,
    input  wire [7:0]         ue_dl_asg,        // ue_dlctrl[7:0]
    input  wire               bs_cur_rach,
    input  wire [39:0]        lat_assign0,
    input  wire [39:0]        lat_assign1,
    input  wire [15:0]        ctx_valid,
    output wire [3:0]         ut_user,          // -> ng_usertab.q_user
    input  wire               ut_valid,
    input  wire [3:0]         ut_stufe,
    input  wire [63:0]        lat_rxd0,         // C1: BS: gelatchtes {RX_DESC0_HI, RX_DESC0_LO} (ng_axil_regs)
    input  wire [63:0]        lat_rxd1,         // C1: ebenso Parität 1
    input  wire [6:0]         lat_sond0,        // C4: BS: gelatchtes RX_SOND der Parität 0 {valid, nutzer[5:0]}
    input  wire [6:0]         lat_sond1,        // C4: ebenso Parität 1
    input  wire               ue_sond_akt,      // C4: ng_tx_top: Sondierung angefordert (Klasse KS), Pegel
    // ---- C1: Steuerwort-Empfang ng_sw_rx --------------------------------------------------------------------
    input  wire               sw_fertig,        // C1: Puls: Steuerbereich ausgewertet
    input  wire [123:0]       sw_satz,          // C1: 31 bit je DL-Schlitz (Kopf von ng_sw_rx.v)
    input  wire [2:0]         sw_sf,            // C1: Unterrahmen der Sätze
    output wire               sr_mess,          // C1: Puls: Messwerte des Form-1-Auftrags bzw. Auftrag verloren
    output wire [2:0]         sr_fehl,          // C1: 0 gültig, 1 Fenster, 2 Rückstau, 3 Auftrag; C2: 5 nicht hörbar (KTU)
    output wire [1:0]         sr_form,          // C3: Form des Auftrags der Begleitung: 1 Steuerbereich, 2 Systemblock, 3 Anfrage
    output wire [15:0]        sr_frame,         // C1
    output wire [2:0]         sr_sf,            // C1
    output wire [2:0]         sr_maske,         // C1
    output wire [15:0]        sr_timing,        // C3: Form 3: rach_timing (= ra_timing)
    output wire               sr_nref,          // C4: die Begleitung gehört einem Auftrag „nur Referenz“ (→ Paket Typ 9)
    output wire [5:0]         sr_nutzer,        // C4: dessen Nutzer (lat_sond[5:0]) → W5 des Pakets Typ 9
    // ---- Schlitzauftrag an ng_rx_slot -----------------------------------------------------------------------
    output reg                sj_valid,
    input  wire               sj_ready,
    output reg  [31:0]        sj_n0,
    output reg  [3:0]         sj_stufe,
    output reg  [7:0]         sj_kenn,
    output reg  [5:0]         sj_idx,           // C4.16: Verbindung für ng_ctx_ram (BS: RX_DESC.nutzer 6 bit; sonst 0)
    output reg  [31:0]        sj_dtheta,
    output reg  [1:0]         sj_form,          // C1: 0 Datenschlitz, 1 Steuerbereich; C3: 2 Systemblock, 3 Anfrage
    output reg  [2:0]         sj_maske,         // C1: Form 1: gehörte SE
    output reg                sj_vorw0,         // C3: mit dem Auftrag: Kontext „Vorwissen Ablage 0“ (n = 1, dtheta = 0, cf = 0)
    output reg                sj_nref,          // C4: Auftrag „nur Referenz“ (Sondierung, ng_rx_slot.job_nref; Kontext a_ohne)
    input  wire               sj_err,
    // ---- Messwerte von ng_rx_slot (gültig mit mess_valid) ---------------------------------------------------
    input  wire               mess_valid,
    input  wire [7:0]         mess_kenn,
    input  wire signed [8:0]  mess_tau8,
    input  wire [31:0]        mess_dtheta,
    input  wire [39:0]        mess_pg,
    input  wire [39:0]        mess_pu,
    input  wire [15:0]        mess_e_hi,        // ld_res_energy[37:22] von ng_rx_slot
    input  wire [1:0]         mess_fehl,
    // ---- Softwertpuffer (Leseseite von ng_rx_slot) ----------------------------------------------------------
    input  wire               r_valid,
    input  wire [3:0]         r_stufe,
    input  wire [7:0]         r_kenn,
    output reg                r_frei,
    input  wire               sb_valid,
    // ---- Decoder ng_ldpc_dec ----------------------------------------------------------------------------------
    output reg                dj_valid,
    input  wire               dj_ready,
    output reg  [3:0]         dj_stufe,
    output reg  [1:0]         dj_rv,
    output reg                dj_neu,
    output reg  [2:0]         dj_platz,
    output wire [4:0]         dj_maxit,
    input  wire               dj_err,
    input  wire               d_out_valid,
    input  wire               d_out_ready,
    input  wire               d_out_last,
    // ---- Paketbau ng_rxq_pack ---------------------------------------------------------------------------------
    output wire               pk_start,
    input  wire               pk_idle,
    output reg  [3:0]         pk_type,
    output reg  [3:0]         pk_userid,
    output reg  [3:0]         pk_stufe,
    output reg  [15:0]        pk_frame,
    output reg  [2:0]         pk_sf,
    output reg  [1:0]         pk_slot,
    output reg  [1:0]         pk_rv,
    output reg                pk_parity,
    output reg  [31:0]        pk_cfo,
    output reg  signed [8:0]  pk_tau8,
    output reg  [15:0]        pk_rssi_e_hi,
    output reg  [39:0]        pk_pg,
    output reg  [39:0]        pk_pu,
    output reg                pk_c,             // C1: → ng_rxq_pack.h_c (Paket 0xA7)
    output reg  [31:0]        pk_w5,            // C1: → ng_rxq_pack.h_w5
    output wire               pv_start,         // C1: → ng_rxq_pack.v_start (verlorener Schlitz, len 0)
    // ---- Status -------------------------------------------------------------------------------------------------
    output reg  [3:0]         cnt_verl,         // C1: Pulse → cnt_ng[5:2] (Fenster, Rückstau, Auftrag, Dekoder)
    output reg                cnt_komb,         // C2: Puls je angenommenem Dekodierauftrag mit neu = 0 → cnt_ng[7]
    output wire [23:0]        ng_harq_st,       // C2: {gilt[7:0], bekannt[7:0], ndi[7:0]} je DL-Prozess → NG_HARQ (BS: 0)
    output wire               err_slot,         // Puls: ein Schlitz ging verloren
    output wire               busy
);
    localparam [3:0]  T_NGREF = 4'd11;                          // Symboltyp NG_REF (symtab_ng1)
    localparam [3:0]  PT_DLU  = 4'd0, PT_DLB = 4'd1, PT_UL = 4'd4;   // Pakettypen (ng_regs.yaml rxq.types)
    localparam [3:0]  PT_SW   = 4'd10;                          // C1: Marke eines Form-1-Auftrags (kein Datenpaket)
    localparam [3:0]  PT_SB   = 4'd11, PT_RA = 4'd12;           // C3: Marken der Aufträge Form 2 und 3 (kein Datenpaket)
    localparam [3:0]  PT_SOND = 4'd9;                           // C4: Marke eines Auftrags „nur Referenz“ (kein Datenpaket)
    localparam [3:0]  T_SOND  = 4'd14;                          // C4: Symboltyp der Sondierung (UL 32)
    localparam [31:0] OFF_UE  = N0_KORR_UE;                      // C3: cur_base = Symbolbeginn (war cur_n − 67)
    localparam [31:0] OFF_BS  = N0_KORR_BS;
    // Stufe A: keine Wiederholung mit Zusatzredundanz – jede Sendung ist neu, rv 0, Pufferplatz 0
    localparam [1:0]  RV_A    = 2'd0;
    localparam        NEU_A   = 1'b1;
    localparam [2:0]  PLATZ_A = 3'd0;
    // C2: Wirkung eines Dekodierauftrags auf den Merker g des Platzes (Tafel je Marke, Bits 59:58)
    localparam [1:0]  HOP_KEIN = 2'd0,  // ohne Merker: neu aus der Tafel (C1, BS, harq_en = 0)
                      HOP_SETZ = 2'd1,  // UE, art 1: neu = !g[Platz], mit der Annahme g ← 1
                      HOP_LOES = 2'd2;  // UE, art 2: neu = 1, mit der Annahme g ← 0

    localparam [1:0]  J_IDLE = 2'd0,    // kein Schlitzbeginn offen
                      J_ENT  = 2'd1,    // Entscheidung (UE: ggf. auf das DLCTRL-Ergebnis bzw. C1: auf sw_fertig warten)
                      J_JOB  = 2'd2,    // Auftrag steht an ng_rx_slot an
                      J_UT   = 2'd3;    // ein Wartetakt: Abfrage der USERTAB (ut_user = Nutzer des Schlitzes) liegt an
    localparam [2:0]  D_IDLE = 3'd0,    // wartet auf eine volle Bank und den freien Paketbau   // C1: 3 bit
                      D_LES  = 3'd1,    // Tafeln der Marke lesen
                      D_JOB  = 3'd2,    // Dekodierauftrag steht an
                      D_RUN  = 3'd3,    // Decoder läuft
                      D_VLES = 3'd4,    // C1: Verlustpaket: Tafel der Marke lesen
                      D_VERL = 3'd5;    // C1: Verlustpaket: v_start, sobald der Paketbau frei ist

    // E = 520·Qm Sendebits je Stufe (ng/sim/stufen.py: Qm = 2/4/6/8 für Stufe 0–4 / 5–8 / 9–11 / 12–14)
    function [12:0] f_e;
        input [3:0] st;
        begin
            if (st <= 4'd4)
                f_e = 13'd1040;
            else if (st <= 4'd8)
                f_e = 13'd2080;
            else if (st <= 4'd11)
                f_e = 13'd3120;
            else
                f_e = 13'd4160;
        end
    endfunction

    // ================================================================== Schlitzbeginn: Mithören
    wire        ev_ng  = st_valid && rx_en && (st_ent[11:8] == T_NGREF);                         // C1: Typ 11 (gemeinsam)
    wire        ev_anf = ra_stb && rx_en && sw_en && !role_ue;                                     // C3: Anfrage (BS)
    wire        ev_hit = ev_ng && (st_ent[1:0] == 2'd0) && (role_ue || !bs_cur_rach) && !ev_anf;   // C1: + Art 0; C3: (F1)
    wire [6:0]  sond_w = cur_sf[0] ? lat_sond1 : lat_sond0;                                         // C4
    wire        ev_sond = st_valid && rx_en && (st_ent[11:8] == T_SOND) && !role_ue && sond_w[6] && !ev_anf;   // C4 (G1)
    wire        ev_sw  = ev_ng && sw_en && role_ue && (st_ent[1:0] == 2'd1);                       // C1: Steuerbereich
    wire        ev_sb  = ev_ng && sw_en && role_ue && (st_ent[1:0] == 2'd2) && sb_lesen;           // C3: Systemblock (UE)
    wire        ev_neu = ev_hit || ev_sw || ev_sb || ev_anf || ev_sond;                            // C1; C3: + ev_sb, ev_anf; C4: + ev_sond
    wire [1:0]  e_slot = st_ent[7:6];
    wire [39:0] asg_w  = cur_sf[0] ? lat_assign1 : lat_assign0;
    wire [3:0]  e_user = asg_w[{2'b01, e_slot, 2'b00} +: 4];        // LO[16 + 4·slot +: 4]
    wire        e_uok  = (e_user != 4'd0) && ctx_valid[e_user];
    wire [63:0] rxd_w  = cur_sf[0] ? lat_rxd1 : lat_rxd0;           // C1
    wire [15:0] e_rxd  = rxd_w[{e_slot, 4'b0000} +: 16];            // C1: RX_DESC-Eintrag des Schlitzes

    reg  [1:0]  js;
    reg  [3:0]  tag_r;              // Marke des nächsten Auftrags
    reg  [7:0]  dl_asg_r;           // Schatten von hnap_slotctl.dl_asg_r
    reg         dlc_pend_r;         // Schatten von hnap_slotctl.dlc_pend_r
    reg  [31:0] ev_n0_r;
    reg  [15:0] ev_frame_r;
    reg  [2:0]  ev_sf_r;
    reg  [1:0]  ev_slot_r;
    reg  [3:0]  ev_user_r;          // BS: Nutzer des Schlitzes
    reg         ev_uok_r;
    reg  [1:0]  ev_form_r;          // C1: Ereignis Steuerbereich (Form 1); C3: 2 bit – 2 Systemblock, 3 Anfrage
    reg         ev_still_r;         // C3: Systemblock nicht hörbar (ue_u1_akt beim Ereignis): kein Auftrag
    reg         ev_nref_r;          // C4: Ereignis Sondierung (Auftrag „nur Referenz“)
    reg  [5:0]  ev_snu_r;           // C4: dessen Nutzer
    reg         f1_nref_r;          // C4: der offene Auftrag der Begleitung ist „nur Referenz“ (sr_nref)
    reg  [5:0]  f1_snu_r;           // C4: dessen Nutzer (sr_nutzer)
    reg  [2:0]  ev_maske_r;         // C1: Klasse beim Ereignis
    reg  [15:0] ev_rxd_r;           // C1: BS: RX_DESC-Eintrag
    reg  [3:0]  jb_type_r, jb_user_r;
    reg  [15:0] jb_frame_r;
    reg  [2:0]  jb_sf_r;
    reg  [1:0]  jb_slot_r;
    reg  [15:0] jb_kenn_r;          // C1: W5.kennung
    reg  [2:0]  jb_proz_r;          // C1: W5.prozess
    reg  [1:0]  jb_rv_r;            // C1: rv (Stufe A: RV_A)
    reg         jb_neu_r;           // C1
    reg  [2:0]  jb_platz_r;         // C1
    reg  [1:0]  jb_hop_r;           // C2: HOP_* des Auftrags
    reg         err_job_r;
    reg         sw_offen_r;         // C1: Steuerbereich offen (Ereignis bis sw_fertig)
    reg         sw_gilt_r;          // C1: sw_satz gehört zum zuletzt ausgewerteten Steuerbereich
    reg         f1_auf_r;           // C1: Form-1-Auftrag angenommen, Messwerte stehen aus; C3: Auftrag der Form 1, 2 oder 3
    reg  [1:0]  f1_form_r;          // C3: dessen Form (sr_form)
    reg  [3:0]  f1_tag_r;           // C1
    reg  [15:0] f1_frame_r;         // C1
    reg  [2:0]  f1_sf_r;            // C1
    reg  [2:0]  f1_maske_r;         // C1
    reg         srx_r;              // C1: Form-1-Auftrag verloren (sr_fehl = 3), Puls
    reg         srk_r;              // C2: Steuerbereich nicht hörbar (KTU, sr_fehl = 5), Puls
    reg         hm_set_r;           // C2: Entscheidung eines Schlitzes mit art 1 bei harq_en (Merker im Folgetakt)
    reg  [2:0]  hm_p_r;             // C2: dessen Prozess
    reg         hm_d_r;             // C2: dessen NDI-Bit
    reg  [2:0]  ds;                 // Zustand Dekodierauftrag (unten); C1: 3 bit, hier deklariert (cnt_verl liest ihn)

    wire [1:0]  asg     = dl_asg_r[{ev_slot_r, 1'b0} +: 2];
    wire        sj_fire = sj_valid && sj_ready;

    // C1: Satz des Schlitzes (UE): {kennung[30:15], prozess[14:12], platz[11:9], neu[8], rv[7:6], stufe[5:2], art[1:0]}
    reg  [30:0] s_w;
    always @* begin
        case (ev_slot_r)
            2'd0:    s_w = sw_satz[30:0];
            2'd1:    s_w = sw_satz[61:31];
            2'd2:    s_w = sw_satz[92:62];
            default: s_w = sw_satz[123:93];
        endcase
    end

    // C1: Verlust und Begleitung (Bedingungen; Wirkung in den Abläufen unten)
    wire        sj_verf  = ev_neu && (js != J_IDLE) && !sj_fire;                // älterer Auftrag verfällt (wie bisher)
    wire        verf_dat = sw_en && sj_verf && (js == J_JOB) && (ev_form_r == 2'd0) && !ev_nref_r;   // C4: + !ev_nref_r
    wire [3:0]  tag_m1   = tag_r - 4'd1;                                        // Marke des zuletzt angenommenen Auftrags
    wire        mf_f1    = mess_valid && f1_auf_r && (mess_kenn[3:0] == f1_tag_r);
    wire        err_f1   = sj_err && f1_auf_r && (f1_tag_r == tag_m1);
    wire        set_mf   = sw_en && mess_valid && (mess_fehl != 2'd0) && !mf_f1;
    wire        set_au   = verf_dat || (sw_en && sj_err && !err_f1);
    wire [3:0]  au_tag   = verf_dat ? tag_r : tag_m1;

    assign ut_user  = ev_user_r;
    assign sr_mess  = mf_f1 || srx_r || srk_r;                                  // C1; C2: + srk_r (KTU)
    assign sr_fehl  = srx_r ? 3'd3 : (srk_r ? 3'd5 :                            // C2: 5 = nicht hörbar
                      (mess_fehl[0] ? 3'd1 : (mess_fehl[1] ? 3'd2 : 3'd0)));
    assign sr_form  = f1_form_r;                                                // C3
    assign sr_frame = f1_frame_r;
    assign sr_sf    = f1_sf_r;
    assign sr_maske = f1_maske_r;
    assign sr_timing = ra_timing;                                               // C3: steht bis zum nächsten ra_stb (F2)
    assign sr_nref   = f1_nref_r;                                               // C4
    assign sr_nutzer = f1_snu_r;                                                // C4

    // ================================================================== Tafeln je Marke (verteilter Speicher)
    // Kopffelder: {neu, platz[2:0], rv[1:0], type[3:0], userid[3:0], frame[15:0], sf[2:0], slot[1:0]}, mit der Annahme
    // C1: davor {stufe[3:0] (57:54), kennung[15:0] (53:38), prozess[2:0] (37:35)}; auch beim Verfall eines angeordneten
    // C1: Datenschlitzes geschrieben (Verlustpaket)
    // C2: davor hop[1:0] (59:58), die Wirkung auf den Merker g des Platzes (HOP_*)
    reg  [59:0]  meta_mem [0:15];                                               // C1: war [34:0]; C2: war [57:0]
    // Messwerte: {E[37:22], pu[39:0], pg[39:0], tau8[8:0], dtheta[31:0]}, mit mess_valid (lange vor w_commit des Schlitzes)
    reg  [136:0] mess_mem [0:15];
    reg  [3:0]   dtag_r;            // Marke des Schlitzes im Decoder

    always @(posedge clk) begin
        if (sj_fire || verf_dat)                                                // C1: + verf_dat
            meta_mem[tag_r] <= {jb_hop_r, sj_stufe, jb_kenn_r, jb_proz_r, jb_neu_r, jb_platz_r, jb_rv_r, jb_type_r,
                                jb_user_r, jb_frame_r, jb_sf_r, jb_slot_r};     // C1: war {NEU_A, PLATZ_A, RV_A, …}
        if (mess_valid)
            mess_mem[mess_kenn[3:0]] <= {mess_e_hi, mess_pu, mess_pg, mess_tau8, mess_dtheta};
    end
    wire [59:0]  meta_q = meta_mem[dtag_r];                                     // C1: 58 bit; C2: 60 bit
    wire [136:0] mess_q = mess_mem[dtag_r];

    // ================================================================== Schlitzauftrag
    always @(posedge clk) begin
        if (rst) begin
            js         <= J_IDLE;
            tag_r      <= 4'd0;
            dl_asg_r   <= 8'd0;
            dlc_pend_r <= 1'b0;
            ev_n0_r    <= 32'd0;
            ev_frame_r <= 16'd0;
            ev_sf_r    <= 3'd0;
            ev_slot_r  <= 2'd0;
            ev_user_r  <= 4'd0;
            ev_uok_r   <= 1'b0;
            ev_form_r  <= 2'd0;
            ev_still_r <= 1'b0;                                                  // C3
            ev_nref_r  <= 1'b0;                                                  // C4
            ev_snu_r   <= 6'd0;                                                  // C4
            f1_nref_r  <= 1'b0;                                                  // C4
            f1_snu_r   <= 6'd0;                                                  // C4
            sj_nref    <= 1'b0;                                                  // C4
            ev_maske_r <= 3'd0;
            ev_rxd_r   <= 16'd0;
            jb_type_r  <= 4'd0;
            jb_user_r  <= 4'd0;
            jb_frame_r <= 16'd0;
            jb_sf_r    <= 3'd0;
            jb_slot_r  <= 2'd0;
            jb_kenn_r  <= 16'd0;
            jb_proz_r  <= 3'd0;
            jb_rv_r    <= RV_A;
            jb_neu_r   <= NEU_A;
            jb_platz_r <= PLATZ_A;
            jb_hop_r   <= HOP_KEIN;                                              // C2
            sj_valid   <= 1'b0;
            sj_n0      <= 32'd0;
            sj_stufe   <= 4'd0;
            sj_kenn    <= 8'd0;
            sj_idx     <= 6'd0;                                                  // C4.16
            sj_dtheta  <= 32'd0;
            sj_form    <= 2'd0;
            sj_maske   <= 3'd0;
            sj_vorw0   <= 1'b0;                                                  // C3
            err_job_r  <= 1'b0;
            sw_offen_r <= 1'b0;
            sw_gilt_r  <= 1'b0;
            f1_auf_r   <= 1'b0;
            f1_form_r  <= 2'd1;                                                  // C3 (F4)
            f1_tag_r   <= 4'd0;
            f1_frame_r <= 16'd0;
            f1_sf_r    <= 3'd0;
            f1_maske_r <= 3'd0;
            srx_r      <= 1'b0;
            srk_r      <= 1'b0;                                                  // C2
            hm_set_r   <= 1'b0;                                                  // C2
            hm_p_r     <= 3'd0;                                                  // C2
            hm_d_r     <= 1'b0;                                                  // C2
            cnt_verl   <= 4'd0;
        end else begin
            // verlorene Schlitze: Fensterfehler oder Rückstau in ng_rx_slot, abgelehnter Auftrag
            err_job_r <= sj_err || (mess_valid && (mess_fehl != 2'd0));
            // C1: Zählerpulse je Ursache (alle Aufträge, auch bei sw_en = 0)
            cnt_verl  <= {dj_err && (ds == D_RUN), sj_err || sj_verf, mess_valid && !mess_fehl[0] && mess_fehl[1],
                          mess_valid && mess_fehl[0]};
            srx_r     <= 1'b0;
            srk_r     <= 1'b0;                                                   // C2
            hm_set_r  <= 1'b0;                                                   // C2

            // Schatten der DLCTRL-Zuweisung (Reihenfolge wie hnap_slotctl.v:374-377, 495, 576-577: Setzen gewinnt)
            if (ue_dlctrl_stb) begin
                dl_asg_r   <= ue_dl_asg;
                dlc_pend_r <= 1'b0;
            end
            if (ue_acq)
                dlc_pend_r <= 1'b0;
            if (ue_dlc_job)
                dlc_pend_r <= 1'b1;

            // C1: Steuerbereich ausgewertet: Sätze gelten, D0 darf entscheiden
            if (sw_fertig) begin
                sw_offen_r <= 1'b0;
                sw_gilt_r  <= 1'b1;
            end
            // C1: Form-1-Auftrag: Messwerte da, abgelehnt, angenommen (ein neuer Auftrag gewinnt); C3: ebenso Form 2, 3
            if (mf_f1)
                f1_auf_r <= 1'b0;
            if (err_f1) begin
                f1_auf_r <= 1'b0;
                srx_r    <= 1'b1;
            end
            if (sj_fire && ((sj_form != 2'd0) || sj_nref)) begin                // C3: war sj_form == 1; C4: + sj_nref
                f1_auf_r   <= 1'b1;
                f1_form_r  <= sj_form;                                           // C3
                f1_nref_r  <= sj_nref;                                           // C4
                f1_snu_r   <= sj_idx;                                            // C4
                f1_tag_r   <= tag_r;
                f1_frame_r <= jb_frame_r;
                f1_sf_r    <= jb_sf_r;
                f1_maske_r <= sj_maske;
            end

            // Auftrag von ng_rx_slot angenommen (die Kopffelder gehen im selben Takt in die Tafel)
            if (sj_fire) begin
                sj_valid <= 1'b0;
                tag_r    <= tag_r + 4'd1;
                js       <= J_IDLE;
            end

            case (js)
            J_ENT: begin
                jb_frame_r <= ev_frame_r;
                jb_sf_r    <= ev_sf_r;
                jb_slot_r  <= ev_slot_r;
                sj_n0      <= ev_n0_r;
                sj_vorw0   <= 1'b0;                                              // C3: nur der Auftrag Form 3 setzt es
                sj_nref    <= 1'b0;                                              // C4: nur der Auftrag Sondierung setzt es
                if (ev_nref_r) begin
                    // C4: Sondierung (BS): Auftrag „nur Referenz“, Stufe 0, Form 0, Startwert 0, ohne Warten
                    sj_kenn    <= {ev_snu_r[3:0], tag_r};
                    sj_idx     <= ev_snu_r;
                    sj_dtheta  <= 32'd0;
                    sj_stufe   <= 4'd0;
                    sj_form    <= 2'd0;
                    sj_maske   <= 3'd0;
                    sj_nref    <= 1'b1;
                    jb_type_r  <= PT_SOND;
                    jb_user_r  <= ev_snu_r[3:0];
                    jb_kenn_r  <= {10'd0, ev_snu_r};
                    jb_proz_r  <= 3'd0;
                    jb_rv_r    <= 2'd0;
                    jb_neu_r   <= 1'b1;
                    jb_platz_r <= 3'd0;
                    jb_hop_r   <= HOP_KEIN;
                    sj_valid   <= 1'b1;
                    js         <= J_JOB;
                end else if (ev_form_r[1]) begin
                    // C3: Systemblock (UE, Form 2) bzw. Anfrage (BS, Form 3): Stufe 0 (QPSK), ohne Maske, ohne Warten
                    sj_kenn    <= {4'd0, tag_r};
                    sj_idx     <= 6'd0;                                      // C4.16
                    sj_dtheta  <= ev_form_r[0] ? (ra_vorw ? 32'd0 : ra_cfo) : dth_ue;
                    sj_stufe   <= 4'd0;
                    sj_form    <= ev_form_r;
                    sj_maske   <= 3'd0;
                    sj_vorw0   <= ev_form_r[0] && ra_vorw;
                    jb_type_r  <= ev_form_r[0] ? PT_RA : PT_SB;
                    jb_user_r  <= 4'd0;
                    jb_kenn_r  <= 16'd0;
                    jb_proz_r  <= 3'd0;
                    jb_rv_r    <= 2'd0;
                    jb_neu_r   <= 1'b1;
                    jb_platz_r <= 3'd0;
                    jb_hop_r   <= HOP_KEIN;
                    if (!ev_still_r) begin
                        sj_valid <= 1'b1;
                        js       <= J_JOB;
                    end else begin
                        js       <= J_IDLE;                                      // nicht hörbar – kein Auftrag (srk_r meldet)
                    end
                end else if (ev_form_r[0]) begin
                    // C1: Steuerbereich (nur UE, sw_en = 1): Form 1, Stufe 0 (QPSK), Maske der Klasse, ohne Warten
                    sj_kenn    <= {4'd0, tag_r};
                    sj_idx     <= 6'd0;                                      // C4.16
                    sj_dtheta  <= dth_ue;
                    sj_stufe   <= 4'd0;
                    sj_form    <= 2'd1;
                    sj_maske   <= ev_maske_r;
                    jb_type_r  <= PT_SW;
                    jb_user_r  <= 4'd0;
                    jb_kenn_r  <= 16'd0;
                    jb_proz_r  <= 3'd0;
                    jb_rv_r    <= 2'd0;
                    jb_neu_r   <= 1'b1;
                    jb_platz_r <= 3'd0;
                    jb_hop_r   <= HOP_KEIN;                                      // C2
                    if (ev_maske_r != 3'd0) begin
                        sj_valid <= 1'b1;
                        js       <= J_JOB;
                    end else begin
                        js       <= J_IDLE;                                      // C2: KTU – kein Auftrag (srk_r meldet)
                    end
                end else if (role_ue) begin
                    sj_kenn   <= {4'd0, tag_r};
                    sj_idx    <= 6'd0;                                       // C4.16
                    sj_dtheta <= dth_ue;
                    sj_form   <= 2'd0;                              // C1
                    sj_maske  <= 3'd0;                              // C1
                    if (sw_en) begin
                        // C1: Schlitz, Stufe, rv aus dem Satz des Steuerbereichs; wartet, solange er offen ist
                        if (!sw_offen_r) begin
                            if (sw_gilt_r && (sw_sf == ev_sf_r) && (s_w[1:0] != 2'd0)) begin
                                jb_type_r  <= (s_w[1:0] == 2'd1) ? PT_DLU : PT_DLB;
                                jb_user_r  <= 4'd0;
                                sj_stufe   <= s_w[5:2];
                                jb_rv_r    <= s_w[7:6];
                                jb_neu_r   <= harq_en | s_w[8];             // C2: bei harq_en neu aus g (art 1) bzw. 1
                                jb_platz_r <= s_w[11:9];                    // C2: bei harq_en = Prozess
                                jb_proz_r  <= s_w[14:12];
                                jb_kenn_r  <= s_w[30:15];
                                // C2: Merker (Naht C2 §5.3): art 1 setzt g mit der Annahme, art 2 löscht g; Wechsel im
                                // C2: Folgetakt aus Prozess s_w[11:9] und NDI s_w[8] (E1)
                                jb_hop_r   <= !harq_en ? HOP_KEIN : ((s_w[1:0] == 2'd1) ? HOP_SETZ : HOP_LOES);
                                hm_set_r   <= harq_en && (s_w[1:0] == 2'd1);
                                hm_p_r     <= s_w[11:9];
                                hm_d_r     <= s_w[8];
                                sj_valid   <= 1'b1;
                                js         <= J_JOB;
                            end else begin
                                js         <= J_IDLE;
                            end
                        end
                    end else if (!dlc_pend_r) begin
                        jb_kenn_r  <= 16'd0;                        // C1: Stufe A wie bisher
                        jb_proz_r  <= 3'd0;
                        jb_rv_r    <= RV_A;
                        jb_neu_r   <= NEU_A;
                        jb_platz_r <= PLATZ_A;
                        jb_hop_r   <= HOP_KEIN;                     // C2
                        if ((asg == 2'd1) && (ue_stufe != 4'd15)) begin
                            jb_type_r <= PT_DLU;
                            jb_user_r <= ue_userid;
                            sj_stufe  <= ue_stufe;
                            sj_valid  <= 1'b1;
                            js        <= J_JOB;
                        end else if ((asg == 2'd2) && (bc_stufe != 4'd15)) begin
                            jb_type_r <= PT_DLB;
                            jb_user_r <= 4'd1;
                            sj_stufe  <= bc_stufe;
                            sj_valid  <= 1'b1;
                            js        <= J_JOB;
                        end else begin
                            js        <= J_IDLE;
                        end
                    end
                end else begin
                    sj_dtheta <= 32'd0;
                    sj_form   <= 2'd0;                              // C1
                    sj_maske  <= 3'd0;                              // C1
                    jb_type_r <= PT_UL;
                    if (sw_en) begin
                        // C1: Eintrag aus RX_DESC der Parität (beim Ereignis abgetastet)
                        sj_kenn    <= {ev_rxd_r[3:0], tag_r};
                        sj_idx     <= ev_rxd_r[5:0];                     // C4.16: ganzer Nutzerindex (sj_kenn trägt nur 4 bit)
                        jb_user_r  <= ev_rxd_r[3:0];
                        sj_stufe   <= ev_rxd_r[15:12];
                        jb_kenn_r  <= {10'd0, ev_rxd_r[5:0]};
                        jb_proz_r  <= 3'd0;
                        jb_rv_r    <= ev_rxd_r[11:10];
                        jb_neu_r   <= harq_en ? ev_rxd_r[9] : 1'b1;              // C2: neu aus RX_DESC
                        jb_platz_r <= harq_en ? ev_rxd_r[8:6] : 3'd0;            // C2: Platz aus RX_DESC
                        jb_hop_r   <= HOP_KEIN;                                  // C2: BS ohne Merker
                        if (ev_rxd_r[15:12] != 4'd15) begin
                            sj_valid <= 1'b1;
                            js       <= J_JOB;
                        end else begin
                            js       <= J_IDLE;
                        end
                    end else begin
                        // ut_valid/ut_stufe gehören zu ev_user_r: die Abfrage liegt seit J_UT an, also einen vollen Takt
                        // (heute antwortet ng_usertab kombinatorisch; der Wartetakt macht ein Register dort unschädlich)
                        sj_kenn    <= {ev_user_r, tag_r};
                        sj_idx     <= {2'd0, ev_user_r};                 // C4.16
                        jb_user_r  <= ev_user_r;
                        sj_stufe   <= ut_stufe;
                        jb_kenn_r  <= 16'd0;                        // C1: Stufe A wie bisher
                        jb_proz_r  <= 3'd0;
                        jb_rv_r    <= RV_A;
                        jb_neu_r   <= NEU_A;
                        jb_platz_r <= PLATZ_A;
                        jb_hop_r   <= HOP_KEIN;                     // C2
                        if (ev_uok_r && ut_valid && (ut_stufe != 4'd15)) begin
                            sj_valid <= 1'b1;
                            js       <= J_JOB;
                        end else begin
                            js       <= J_IDLE;
                        end
                    end
                end
            end
            J_UT: js <= J_ENT;          // Wartetakt (USERTAB-Abfrage steht)
            default: ;                  // J_IDLE: nichts; J_JOB: wartet auf sj_fire (oben)
            endcase

            // neuer Schlitzbeginn: ein älterer, noch nicht angenommener Auftrag verfällt
            if (ev_neu) begin                                                    // C1: war ev_hit
                if (sj_verf) begin
                    err_job_r <= 1'b1;
                    if ((ev_form_r != 2'd0) || ev_nref_r) begin                 // C4: + Sondierung (G2)
                        // C1: Form-1-Auftrag verfallen → ng_sw_rx (sr_fehl = 3) mit Rahmen, sf, Maske des Ereignisses
                        // C3: ebenso ein Auftrag der Form 2 oder 3 (Maske 0); C4: ebenso „nur Referenz“ (Maske 0)
                        srx_r      <= 1'b1;
                        f1_form_r  <= ev_form_r;                                 // C3
                        f1_frame_r <= ev_frame_r;
                        f1_sf_r    <= ev_sf_r;
                        f1_maske_r <= (ev_form_r[1] || ev_nref_r) ? 3'd0 : ev_maske_r;
                        f1_nref_r  <= ev_nref_r;                                 // C4
                        f1_snu_r   <= ev_snu_r;                                  // C4
                    end
                    if (verf_dat)
                        tag_r <= tag_r + 4'd1;                                   // C1: Marke vergeben (Verlustpaket)
                end
                // C3: ein Raster für beide Rollen (cur_base = Symbolbeginn); Anfrage: Lage und Rahmen von ng_slotctl
                ev_n0_r    <= (ev_anf ? ra_n0 : cur_base) + (role_ue ? OFF_UE : OFF_BS);
                ev_frame_r <= ev_anf ? ra_frame : cur_frame;
                ev_sf_r    <= ev_anf ? 3'd0 : cur_sf;
                ev_slot_r  <= ev_anf ? 2'd0 : e_slot;
                ev_user_r  <= e_user;
                ev_uok_r   <= e_uok;
                ev_form_r  <= ev_anf ? 2'd3 : (ev_sb ? 2'd2 : (ev_sw ? 2'd1 : 2'd0));   // C1; C3: 2 bit
                ev_still_r <= ev_sb && ue_u1_akt;                                // C3: U1 von UL-SF0 überdeckt den Systemblock
                ev_nref_r  <= ev_sond && !ev_hit && !ev_sw && !ev_sb;            // C4 (Typ 14 schließt Typ 11 aus)
                ev_snu_r   <= sond_w[5:0];                                       // C4
                // C2: Klasse aus ue_u2_akt (U2 entschieden) und ue_t2_akt (PTT für T2): SE0/SE1 hört nur, wer in T2
                // C2: nicht sendet, SE2 nur, wer U2 nicht sendet – K0 111, KU 011, KT 100, KTU 000 (Naht C2 §5.3)
                // C4: Klasse KS (ue_sond_akt): 000 wie KTU – kein Auftrag, Meldung „nicht hörbar“
                ev_maske_r <= ue_sond_akt ? 3'd0 : {!ue_u2_akt, !ue_t2_akt, !ue_t2_akt};
                ev_rxd_r   <= e_rxd;                                             // C1
                sj_valid   <= 1'b0;
                js         <= J_UT;
                hm_set_r   <= 1'b0;                                              // C2: Entscheidung aufgehoben (E1)
                if (ev_sw) begin                                                 // C1: D0 hält bis sw_fertig
                    sw_offen_r <= 1'b1;
                    sw_gilt_r  <= 1'b0;
                end
                // C2: KTU: kein Wort lesbar – Meldung an ng_sw_rx einen Takt nach dem Ereignis (sr_fehl 5, Maske 000),
                // C2: außer ein älterer Form-1-Auftrag verfällt in diesem Takt (dann meldet srx_r, E4)
                if (ev_sw && ((ue_u2_akt && ue_t2_akt) || ue_sond_akt)                // C4: + Klasse KS
                    && !(sj_verf && ((ev_form_r != 2'd0) || ev_nref_r))) begin
                    srk_r      <= 1'b1;
                    f1_form_r  <= 2'd1;                                          // C3
                    f1_nref_r  <= 1'b0;                                          // C4
                    f1_frame_r <= cur_frame;
                    f1_sf_r    <= cur_sf;
                    f1_maske_r <= 3'd0;
                end
                // C3: Systemblock nicht hörbar (das UE sendet U1 von UL-SF0): Meldung wie KTU mit sr_form = 2 (F5)
                if (ev_sb && ue_u1_akt && !(sj_verf && ((ev_form_r != 2'd0) || ev_nref_r))) begin
                    srk_r      <= 1'b1;
                    f1_form_r  <= 2'd2;
                    f1_nref_r  <= 1'b0;                                          // C4
                    f1_frame_r <= cur_frame;
                    f1_sf_r    <= cur_sf;
                    f1_maske_r <= 3'd0;
                end
            end

            // Empfang abgeschaltet: nichts Neues beginnen (laufende Schlitze enden von selbst)
            if (!rx_en) begin
                sj_valid   <= 1'b0;
                js         <= J_IDLE;
                sw_offen_r <= 1'b0;                                              // C1
                sw_gilt_r  <= 1'b0;                                              // C1
                f1_auf_r   <= 1'b0;                                              // C1
                hm_set_r   <= 1'b0;                                              // C2 (E1)
            end
        end
    end

    // ================================================================== Dekodierauftrag und Paketstart
    reg  [12:0] e_r;                // Softwerte des Blocks
    reg  [12:0] scnt_r;             // beantwortete Softwert-Anforderungen
    reg         frei_da_r;          // Bank dieses Blocks ist zurückgegeben
    reg         pk_on_r;            // Paketbau für diesen Block gestartet
    reg         err_dec_r;
    reg         pend_mf_v;          // C1: Verlustpaket vorgemerkt: Fenster/Rückstau (Marke, Ursache)
    reg  [3:0]  pend_mf_tag;        // C1
    reg  [2:0]  pend_mf_code;       // C1
    reg         pend_au_v;          // C1: Verlustpaket vorgemerkt: Auftrag verfallen / sj_err
    reg  [3:0]  pend_au_tag;        // C1
    reg  [2:0]  vcode_r;            // C1: Ursache des Verlustpakets im Bau
    reg  [1:0]  send_r;             // C2: W5.sendungen des laufenden Dekodierauftrags (für sein Verlustpaket, E3)
    reg  [27:0] ub_mem_r;           // C2: Überlauf der Verlustvormerkung (E5): 4 × {Marke[3:0], Ursache[2:0]}
    reg  [1:0]  ub_rp_r;            // C2: Platz des ältesten Eintrags
    reg  [2:0]  ub_n_r;             // C2: Zahl der Einträge 0 … 4
    // C2: HARQ-Merker je DL-Prozess (UE) und Sendungszähler je Pufferplatz (beide Rollen); Block unten
    reg  [7:0]  hn_r;               // C2: n[p] NDI
    reg  [7:0]  hb_r;               // C2: b[p] bekannt
    reg  [7:0]  hg_r;               // C2: g[p] Pufferplatz p trägt den laufenden Block
    reg  [15:0] hs_r;               // C2: s[q] Sendungen auf Platz q, [2q+1:2q]

    assign dj_maxit = MAXIT;
    assign pk_start = (ds == D_RUN) && d_out_valid && pk_idle && !pk_on_r;
    assign pv_start = (ds == D_VERL) && pk_idle;                                // C1
    wire   d_ende   = d_out_valid && d_out_ready && d_out_last;

    // C2: neu und sendungen eines Auftrags aus der Tafel der Marke dtag_r und den Merkern (Naht C2 §5.3)
    wire [1:0]  mq_hop  = meta_q[59:58];
    wire [2:0]  mq_platz = meta_q[33:31];
    wire        mq_g    = hg_r[mq_platz];
    wire [1:0]  mq_s    = hs_r[{mq_platz, 1'b0} +: 2];
    wire        neu_w   = (mq_hop == HOP_SETZ) ? !mq_g : meta_q[34];
    wire [1:0]  send_w  = neu_w ? 2'd0 : mq_s;
    wire        v_neu   = (vcode_r == 3'd4) ? dj_neu : neu_w;                   // C2: Verlust 4: wie der Auftrag (E3)
    wire [1:0]  v_send  = (vcode_r == 3'd4) ? send_r : send_w;
    wire        dj_fire = (ds == D_JOB) && dj_valid && dj_ready;                // C2: Annahme des Dekodierauftrags
    wire        dj_abl  = (ds == D_RUN) && dj_err;                              // C2: vom Decoder abgelehnt
    wire [1:0]  dj_s    = hs_r[{dj_platz, 1'b0} +: 2];

    // C2: Überlauf der Verlustvormerkung (nur harq_en = 1, E5). Abgabe in D_IDLE vor den beiden Vormerkplätzen.
    wire        ub_pop  = (ds == D_IDLE) && pk_idle && (ub_n_r != 3'd0);
    wire        tk_mf   = (ds == D_IDLE) && pk_idle && (ub_n_r == 3'd0) && pend_mf_v;
    wire        tk_au   = (ds == D_IDLE) && pk_idle && (ub_n_r == 3'd0) && !pend_mf_v && pend_au_v;
    wire        ub_pmf  = harq_en && set_mf && pend_mf_v && !tk_mf;            // vorgemerkter Eintrag würde überschrieben
    wire        ub_pau  = harq_en && set_au && pend_au_v && !tk_au;
    wire        ub_push = ub_pmf || ub_pau;
    wire [6:0]  ub_ein  = ub_pmf ? {pend_mf_tag, pend_mf_code} : {pend_au_tag, 3'd3};
    wire [1:0]  ub_rp1  = ub_rp_r + {1'b0, ub_pop};
    wire [2:0]  ub_n1   = ub_n_r - {2'b00, ub_pop};
    wire [1:0]  ub_wa   = ub_rp1 + ub_n1[1:0];                                  // bei 4 Einträgen: der älteste
    reg  [6:0]  ub_q;
    always @* begin
        case (ub_rp_r)
            2'd0:    ub_q = ub_mem_r[6:0];
            2'd1:    ub_q = ub_mem_r[13:7];
            2'd2:    ub_q = ub_mem_r[20:14];
            default: ub_q = ub_mem_r[27:21];
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            ds           <= D_IDLE;
            dtag_r       <= 4'd0;
            e_r          <= 13'd0;
            scnt_r       <= 13'd0;
            frei_da_r    <= 1'b0;
            pk_on_r      <= 1'b0;
            err_dec_r    <= 1'b0;
            r_frei       <= 1'b0;
            dj_valid     <= 1'b0;
            dj_stufe     <= 4'd0;
            dj_rv        <= 2'd0;
            dj_neu       <= 1'b0;
            dj_platz     <= 3'd0;
            pk_type      <= 4'd0;
            pk_userid    <= 4'd0;
            pk_stufe     <= 4'd0;
            pk_frame     <= 16'd0;
            pk_sf        <= 3'd0;
            pk_slot      <= 2'd0;
            pk_rv        <= 2'd0;
            pk_parity    <= 1'b0;
            pk_cfo       <= 32'd0;
            pk_tau8      <= 9'sd0;
            pk_rssi_e_hi <= 16'd0;
            pk_pg        <= 40'd0;
            pk_pu        <= 40'd0;
            pk_c         <= 1'b0;
            pk_w5        <= 32'd0;
            pend_mf_v    <= 1'b0;
            pend_mf_tag  <= 4'd0;
            pend_mf_code <= 3'd0;
            pend_au_v    <= 1'b0;
            pend_au_tag  <= 4'd0;
            vcode_r      <= 3'd0;
            send_r       <= 2'd0;                                               // C2
            ub_mem_r     <= 28'd0;                                              // C2
            ub_rp_r      <= 2'd0;                                               // C2
            ub_n_r       <= 3'd0;                                               // C2
            cnt_komb     <= 1'b0;                                               // C2
        end else begin
            r_frei    <= 1'b0;
            err_dec_r <= 1'b0;
            cnt_komb  <= dj_fire && !dj_neu;                                    // C2: Kombination mit dem Puffer
            if (sb_valid)
                scnt_r <= scnt_r + 13'd1;
            if (pk_start)
                pk_on_r <= 1'b1;

            case (ds)
            D_IDLE: begin
                // C1: zuerst vorgemerkte Verlustpakete (nur bei sw_en = 1 vorgemerkt), dann die nächste Bank
                // C2: davor der Überlauf (nur bei harq_en = 1 belegt), der älteste Eintrag zuerst
                if (ub_pop) begin
                    dtag_r    <= ub_q[6:3];
                    vcode_r   <= ub_q[2:0];
                    ds        <= D_VLES;
                end else if (pend_mf_v && pk_idle) begin
                    dtag_r    <= pend_mf_tag;
                    vcode_r   <= pend_mf_code;
                    pend_mf_v <= 1'b0;
                    ds        <= D_VLES;
                end else if (pend_au_v && pk_idle) begin
                    dtag_r    <= pend_au_tag;
                    vcode_r   <= 3'd3;
                    pend_au_v <= 1'b0;
                    ds        <= D_VLES;
                // r_valid/r_kenn gelten erst im Takt nach einer Freigabe wieder (ng_softbuf wechselt die Lesebank)
                end else if (r_valid && !r_frei && pk_idle) begin
                    dtag_r   <= r_kenn[3:0];
                    dj_stufe <= r_stufe;
                    ds       <= D_LES;
                end
            end
            D_LES: begin
                dj_neu       <= neu_w;                                          // C2: war meta_q[34]
                send_r       <= send_w;                                         // C2
                dj_platz     <= meta_q[33:31];
                dj_rv        <= meta_q[30:29];
                pk_rv        <= meta_q[30:29];
                pk_type      <= meta_q[28:25];
                pk_userid    <= meta_q[24:21];
                pk_frame     <= meta_q[20:5];
                pk_sf        <= meta_q[4:2];
                pk_parity    <= meta_q[2];              // Parität = sf[0] (wie hnap_slotctl*.v: bj_parity)
                pk_slot      <= meta_q[1:0];
                pk_stufe     <= dj_stufe;
                pk_rssi_e_hi <= mess_q[136:121];
                pk_pu        <= mess_q[120:81];
                pk_pg        <= mess_q[80:41];
                pk_tau8      <= mess_q[40:32];
                pk_cfo       <= mess_q[31:0];
                pk_c         <= sw_en;                                          // C1
                pk_w5        <= {meta_q[53:38], meta_q[37:35], neu_w, send_w, meta_q[33:31], 3'd0, 1'b0, 3'd0}; // C1; C2
                e_r          <= f_e(dj_stufe);
                scnt_r       <= 13'd0;
                frei_da_r    <= 1'b0;
                pk_on_r      <= 1'b0;
                dj_valid     <= 1'b1;
                ds           <= D_JOB;
            end
            D_JOB: begin
                if (dj_valid && dj_ready) begin
                    dj_valid <= 1'b0;
                    ds       <= D_RUN;
                end
            end
            D_RUN: begin                // C1: war default
                // Bank zurückgeben, sobald der Decoder alle E Softwerte hat (er rechnet danach ohne den Puffer)
                if (!frei_da_r && (scnt_r == e_r)) begin
                    r_frei    <= 1'b1;
                    frei_da_r <= 1'b1;
                end
                if (dj_err) begin
                    // Auftrag abgelehnt (Stufenplatz leer, Pufferplatz ≥ H): keine Bytes, Block verwerfen
                    err_dec_r <= 1'b1;
                    if (!frei_da_r) begin
                        r_frei    <= 1'b1;
                        frei_da_r <= 1'b1;
                    end
                    vcode_r <= 3'd4;                                            // C1: Ursache Dekoder
                    ds      <= sw_en ? D_VLES : D_IDLE;                         // C1: Verlustpaket (Marke dtag_r)
                end else if (d_ende) begin
                    if (!frei_da_r && (scnt_r != e_r)) begin
                        // darf nicht vorkommen: Bytes fertig, aber nicht alle Softwerte geholt
                        err_dec_r <= 1'b1;
                        r_frei    <= 1'b1;
                        frei_da_r <= 1'b1;
                    end
                    ds <= D_IDLE;
                end
            end
            D_VLES: begin
                // C1: Kopf des verlorenen Schlitzes aus der Tafel; W2–W4 setzt ng_rxq_pack bei v_start auf 0
                pk_rv     <= meta_q[30:29];
                pk_type   <= meta_q[28:25];
                pk_userid <= meta_q[24:21];
                pk_frame  <= meta_q[20:5];
                pk_sf     <= meta_q[4:2];
                pk_parity <= meta_q[2];
                pk_slot   <= meta_q[1:0];
                pk_stufe  <= meta_q[57:54];
                pk_c      <= 1'b1;
                pk_w5     <= {meta_q[53:38], meta_q[37:35], v_neu, v_send, meta_q[33:31], vcode_r, 1'b0, 3'd0}; // C2
                ds        <= D_VERL;
            end
            D_VERL: begin
                if (pk_idle)                                                    // pv_start in diesem Takt
                    ds <= D_IDLE;
            end
            default: ds <= D_IDLE;
            endcase

            // C1: Verlustpakete vormerken (nach dem Abholen oben: Setzen gewinnt im selben Takt)
            if (set_mf) begin
                pend_mf_v    <= 1'b1;
                pend_mf_tag  <= mess_kenn[3:0];
                pend_mf_code <= mess_fehl[0] ? 3'd1 : 3'd2;
            end
            if (set_au) begin
                pend_au_v   <= 1'b1;
                pend_au_tag <= au_tag;
            end

            // C2: Überlauf (E5): ein vorgemerkter Eintrag, der überschrieben würde, kommt in den Speicher; voll → der
            // C2: älteste wird verdrängt (überschrieben, Lesezeiger weiter)
            ub_rp_r <= ub_rp1;
            ub_n_r  <= ub_n1;
            if (ub_push) begin
                case (ub_wa)
                    2'd0:    ub_mem_r[6:0]   <= ub_ein;
                    2'd1:    ub_mem_r[13:7]  <= ub_ein;
                    2'd2:    ub_mem_r[20:14] <= ub_ein;
                    default: ub_mem_r[27:21] <= ub_ein;
                endcase
                if (ub_n1[2])
                    ub_rp_r <= ub_rp1 + 2'd1;
                else
                    ub_n_r  <= ub_n1 + 3'd1;
            end
        end
    end

    // ================================================================== C2: HARQ-Merker (UE) und Sendungszähler
    // Reihenfolge im Takt: Annahme bzw. Ablehnung eines Dekodierauftrags, dann die Entscheidung eines Schlitzes (der neuere
    // Block gewinnt), zuletzt ng_harq_clr (E2). Annahme und Entscheidung desselben Prozesses in einem Takt kommen nicht vor
    // (ein Prozess ist frühestens zwei Unterrahmen nach seiner Sendung wieder dran, Naht C2 §8 Umlauf).
    always @(posedge clk) begin
        if (rst) begin
            hn_r <= 8'd0;
            hb_r <= 8'd0;
            hg_r <= 8'd0;
            hs_r <= 16'd0;
        end else begin
            if (dj_fire) begin
                hs_r[{dj_platz, 1'b0} +: 2] <= dj_neu ? 2'd1 : ((dj_s == 2'd3) ? 2'd3 : (dj_s + 2'd1));
                if (mq_hop == HOP_SETZ)
                    hg_r[dj_platz] <= 1'b1;
                else if (mq_hop == HOP_LOES)
                    hg_r[dj_platz] <= 1'b0;
            end
            if (dj_abl && (mq_hop == HOP_SETZ))
                hg_r[dj_platz] <= 1'b0;                                         // E3
            if (hm_set_r && (!hb_r[hm_p_r] || (hn_r[hm_p_r] != hm_d_r))) begin
                hn_r[hm_p_r] <= hm_d_r;                                         // Wechsel: neuer Block
                hb_r[hm_p_r] <= 1'b1;
                hg_r[hm_p_r] <= 1'b0;
            end
            if (ng_harq_clr) begin
                hn_r <= 8'd0;
                hb_r <= 8'd0;
                hg_r <= 8'd0;
            end
        end
    end
    assign ng_harq_st = role_ue ? {hg_r, hb_r, hn_r} : 24'd0;

    assign err_slot = err_job_r | err_dec_r;
    assign busy     = (js != J_IDLE) || (ds != D_IDLE) || pend_mf_v || pend_au_v    // C1: + vorgemerkte Verlustpakete
                      || (ub_n_r != 3'd0);                                      // C2: + Überlauf

    // nicht benutzte Bits: Tabelleneintrag außer Typ, Slot und Art, Verbindungsnibble der Kennungen (nur für einen
    // späteren Kontextspeicher), nicht adressierte Teile der Zuweisung
    /* verilator lint_off UNUSEDSIGNAL */
    // C2: neu[9] und platz[8:6] aus RX_DESC wirken jetzt (bei harq_en), ev_rxd_r ist ganz benutzt
    wire unused_ok = &{1'b0, st_ent[5:2], mess_kenn[7:4], r_kenn[7:4], asg_w[39:32], asg_w[15:0]};   // C1: st_ent[1:0] benutzt
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
