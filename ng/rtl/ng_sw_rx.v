// ng_sw_rx.v - Steuerwort-Empfang des Endgeräts, Empfang von Systemblock (UE) und Anfrage (BS) mit dem Kode T3
//              (HNAP-NG Stufe C; Meilenstein C1 Arbeitspaket C1.8, C2 Arbeitspaket C2.9, C3 Arbeitspaket C3.9)
//
// Verbindlich: ng/fpga/c3_naht.md §1 Nr. 5, §5.1, §6, §10 („C3-Naht“), ng/fpga/c1_naht.md §5 („C1-Naht“: Kandidaten,
// Kennungsarten, Sätze, Paket Typ 10), ng/fpga/c2_naht.md §5.2 (HARQ-Felder der Sätze); Rechenvorschrift im Kopf von
// ng/sim/steuer_fest.py: S1, S5–S7 (Kandidaten, Kennung, Treffer) und „T3 und Blockarten“ T1–T5 (Ringsumme, Softbit,
// Dekoder, Prüfung), Dekoder ng/sim/tbv_fest.py (E2–E10). Vektoren ng/tb/sw_rx/vek_c3 (schlitz_vektoren.py --steuer --t3
// und --block: sw3_ring, sw3_soft, sw3_aus, swb_*).
//
//   Softwerte s6 (ng_rx_slot, Form 1, 2, 3) ─► Speicher 1024 × 6 (RAMB18) ─► je Kandidat: Ringsumme S[r] ─► Softbit
//   {z, m} (256 × 5, verteilter Speicher, belegt L Plätze) ─► ng_tbv (tv_*): Anforderung (Strom i, Kodebit k) →
//   {z, m}[sw_perm3[{Blockart, k}] + K·i] ─► K Blockbit ─► Blockart 0: CRC16 ⊕ Kennung, Treffer, Doppeltreffer,
//   Schlitzsätze, Paket Typ 10;  Blockart 1/2: CRC16 bzw. CRC8, „gültig“, Paket Typ 11 bzw. 12
//
// Blockarten (C3-Naht §1 Nr. 5; sr_form des Auftrags → Blockart: 0, 1 → 0; 2 → 1; 3 → 2)
//   Blockart       Auftrag   K   Ring L  Softwerte E             Nutzbit  Prüfung            Paket
//   0 Steuerwort   Form 1    36  108     80·n je Kandidat        20       CRC16 ⊕ Kennung    Typ 10, len 8·Treffer
//   1 Systemblock  Form 2    64  192     720 (ein Kandidat)      48       CRC16, block ≠ 0   Typ 11, len 8
//   2 Anfrage      Form 3    34  102     320 (ein Kandidat)      26       CRC8, block ≠ 0    Typ 12, len 5
//
// Ablauf je Auftrag (nur bei sw_en = 1, sonst ist das Modul still)
//   1. sr_mess (Puls von ng_rx_ctl, zugleich mit mess_valid des Auftrags oder als Meldung „Auftrag verloren“):
//      übernimmt sr_form, sr_frame, sr_sf, sr_maske, sr_timing, NG_UE_ID (ng_ue_id: ek, associated, bc) und bei
//      sr_fehl = 0 die Messwerte der Referenz (mess_dtheta, mess_tau8, mess_e_hi, mess_pg, mess_pu; gültig im Takt von
//      mess_valid). sr_fehl ≠ 0 (1 Fenster, 2 Rückstau, 3 Auftrag verfallen, 5 nicht hörbar): keine Auswertung, sofort
//      das leere Paket (Typ 10, 11 oder 12 mit len 0, W2–W4 = 0, W5.verloren = sr_fehl); nur bei Blockart 0 dazu
//      sw_fertig (alle Sätze art 0). sr_mess außerhalb des Ruhezustands wird übergangen.
//   2. sw_start (übernimmt bei Blockart 0 sw_maske), Softwerte sw_w_en/sw_w_addr/sw_w_data, sw_ende. Kommt sw_ende
//      nicht binnen 2^WACHE_W Takten nach sr_mess, endet der Auftrag wie bei sr_fehl = 3 (Wachhund; die Werte kommen
//      bei allen drei Formen nach mess_valid: E1 ≤ 600 Takte + 21 + 240/720/320 Werte, C3-Naht §4.3).
//   3. Kandidaten. Blockart 0: c = 0 … 4 = (erstes SE s0, Zahl n) (0,1) (1,1) (2,1) (0,2) (0,3), ausgewertet nur, wenn
//      alle SE in der Maske liegen (S1). Blockart 1, 2: einer mit allen Softwerten e = 0 … E − 1 (T1). Je Kandidat:
//      T2  Ringsumme S[r] = Σ q_e über e = Basis + k, k < E, k mod L = r; gelesen je Ringplatz r = 0 … L − 1
//          nacheinander die Werte k = r, r + L, … (einer je Takt); Softwert e liegt an der Speicheradresse
//          {e[0], e[9:1]} (= {i, j[8:0]}; Schreibadresse {sw_w_addr[10], sw_w_addr[8:0]}, j ≤ 359). Ein Ringplatz ohne
//          Softwert (AL1: r = 80 … 107) geht mit S = 0 durch dieselben Stufen (ein Takt, Merker „leer“).
//      T3  Softbit nach TV E3: z[r] = (S < 0), m[r] = min((3·|S| + 4) >> 3, 12); Wort {z, m[3:0]} (|S| ≤ 124, also
//          3·|S| + 4 ≤ 376, u9). m = 0 ist Löschung; z = (S < 0) auch dort (wie das Modell).
//      T4  Auftrag an ng_tbv: tv_job_k = K. Antwort auf die Anforderung (tv_sb_strom i, tv_sb_k k) genau 2 Takte
//          später: {z, m}[sw_perm3[{Blockart, k}] + K·i] (Tafel und Softbit-Speicher je mit Ausgangsregister).
//          Blockbit: block[K − 1 − tv_out_idx] = tv_out_bit (K Pulse; die Reihenfolge wird nicht vorausgesetzt).
//      T5  Blockart 0: Kennung = CRC16(block[35:16], MSB zuerst; Polynom 0x1021, Register 0) ⊕ block[15:0], dann
//          S6 (Kennungsart 0 bei K = ek ∧ associated, sonst 1 bei K = 0xFFFF ∧ bc, sonst 2 bei K = 0xFFFE ∧
//          ¬associated) und S7 (ein Treffer zählt nicht, wenn ein früher angenommener Treffer dasselbe block[35:0]
//          hat; höchstens 5 Treffer).
//          Blockart 1: Prüfsumme stimmt ⇔ CRC16(block[63:16]) = block[15:0]. Blockart 2: CRC8(block[33:8], Polynom
//          0x9B, Register 0) = block[7:0]. gültig = Prüfsumme stimmt ∧ block ≠ 0 (C3-Naht §0 Nr. 20: Softwerte 0
//          dekodieren zum Block aus lauter Nullen, und der besteht beide Prüfsummen).
//   4. Blockart 0: sw_fertig (Puls, vor dem Paket), Schlitzsätze sw_satz und sw_sf, Zählerpulse; Paket Typ 10 über
//      den k-Eingang von ng_rxq_pack (k_req … k_start … Bytes … k_done), danach ue_dlctrl_stb mit ue_dlctrl in der
//      alten Form. Blockart 1: Zählerpuls cnt_sb_ok bzw. cnt_sb_bad, Paket Typ 11. Blockart 2: cnt_ra_ok bzw.
//      cnt_ra_bad, Paket Typ 12, einen Takt nach k_done der Puls ev_ra.
//
// Schlitzsätze (C1-Naht §5.3; ENTSCHEIDUNGEN dieses Moduls mit (E) markiert) – unverändert seit C2
//   je DL-Schlitz k in sw_satz[31k+30:31k] = {kennung[15:0], prozess[2:0], platz[2:0], neu, rv[1:0], stufe[3:0], art[1:0]}.
//   Angenommene Treffer mit R = block[35] = 0 in Kandidatenfolge; Schlitz k gehört dem ersten solchen Treffer mit
//   Maskenbit block[31 + k] und Stufe block[30:27] ≠ 15. Ein Treffer mit Stufe 15 teilt keinen Schlitz zu und sperrt ihn
//   auch nicht für ein späteres Wort (ng/sim/rahmen_fest_rx.py, steuer_saetze). Der Satz eines nicht zugeteilten
//   Schlitzes ist art 0 mit allen übrigen Feldern 0 (neu = 1). art = 1 bei Kennungsart 0, 2 bei Kennungsart 1 oder 2;
//   rv = (0, 2, 3, 1)[block[19:18]]; prozess = (block[26:24] + Zahl der gesetzten Maskenbits unter k) mod 8;
//   kennung = K. harq_en = 1: platz = Prozess, neu = NDI-Bit block[20 + k] des zuteilenden Treffers (nicht zugeteilt:
//   platz 0, neu 0); harq_en = 0: platz 0, neu 1 (C2-Naht §5.2; harq_en wirkt kombinatorisch auf sw_satz).
//   (E) Die Sätze sind die Arbeitsregister: gültig ab sw_fertig bis zum nächsten angenommenen sr_mess EINES
//   STEUERBEREICHS (dort gelöscht). C3: ein Auftrag der Form 2 oder 3 lässt Sätze, Treffer und sw_sf unberührt.
// ue_dlctrl (alte Form, hnap_descr_crc.v:292): [7:0] art je DL-Schlitz ([2k+1:2k]), [11:8] ODER der Masken block[34:31]
//   aller angenommenen Treffer mit R = 1 und Kennungsart 0, [13:12] 0, [16] 1, [26:24] sf, Rest 0; neu gesetzt im Takt
//   von ue_dlctrl_stb (nur nach einem Paket Typ 10).
// Pakete über k_* (ng_rxq_pack setzt parity = k_sf[0], userid = stufe = rv = syn_ok = 0):
//   Typ 10 (C1-Naht §7.6): len = 8·Treffer, crc_ok = (Treffer ≥ 1), durchlaeufe = Kandidatenzahl, W2–W4 aus der SREF
//     (0 bei verloren ≠ 0), W5 = {ek, 9'd0, verloren, 1'b0, maske}; je Treffer 8 Byte: block[7:0], block[15:8],
//     block[23:16], block[31:24], {4'd0, block[35:32]}, {5'd0, kand}, {6'd0, kennungsart}, 0.
//   Typ 11 (C3-Naht §10 Nr. 2): len = 8, crc_ok = gültig, durchlaeufe = 1, W2–W4 aus der Referenz DL-SF0/49,
//     W5 = {ek, 9'd0, verloren, 4'd0}; Nutzbytes Byte b = block[8b + 7 : 8b], b = 0 … 7 (auch bei falscher Prüfsumme).
//   Typ 12 (C3-Naht §10 Nr. 3): len = 5, crc_ok = gültig, durchlaeufe = 1, W2–W4 aus der Referenz UL-SF0/53,
//     W5 = {sr_timing (rach_timing, s16), 9'd0, verloren, 4'd0}; Byte 0 … 3 = block[7:0] … block[31:24], Byte 4 =
//     {6'd0, block[33:32]}.
//   Typ 11/12 bei verloren ≠ 0 (sr_fehl ≠ 0 oder Wachhund): len = 0, crc_ok = 0, durchlaeufe = 0, W2–W4 = 0.
// Zähler (Pulse): cnt_treffer je angenommenem Treffer, cnt_leer je Steuerbereich ohne Treffer und ohne Verlust;
//   cnt_sb_ok/cnt_sb_bad bzw. cnt_ra_ok/cnt_ra_bad je AUSGEWERTETEM Systemblock bzw. je ausgewerteter Anfrage (gültig/
//   ungültig). ev_ra je Paket Typ 12, auch je leerem (einen Takt nach k_done: das Paket steht dann in der RXQ).
// ABWEICHUNG von der C1-Naht §5.3 (seit C1): das Paket meldet ng_sw_rx unmittelbar am k-Eingang von ng_rxq_pack an
//   (k_req/k_start, eigene Kopffelder k_*); ng_rxq_pack gibt k_req Vorrang (Kopf von ng_rxq_pack.v).
//
// C3: ENTSCHEIDUNGEN, die die C3-Naht offen lässt
//   (C3-E1) Softbit-Antwort fest 2 Takte nach der Anforderung (Tafel sw_perm3 mit Register, Softbit-Speicher mit
//           Register), ohne Reset und ohne Zustandsbedingung: jede Anforderung bekommt genau eine Antwort (ng_tbv hält
//           nach rst 3 Takte Ruhe, ng_tbv.v E5). Zulässig sind 1 … 3 Takte (C3-Naht §5.1).
//   (C3-E2) Blockbits über die Adresse K − 1 − tv_out_idx in ein 64-bit-Register (beim Auftrag gelöscht), nicht über
//           ein Schieberegister: die Reihenfolge der Pulse von ng_tbv wird so nicht vorausgesetzt.
//   (C3-E3) Ringplätze ohne Softwert (nur AL1) laufen mit S = 0 durch den Summenpfad und werden in jedem Kandidaten neu
//           geschrieben (je Platz ein Takt); der Softbit-Speicher braucht so keinen Reset und kein Vorwissen über den
//           vorigen Kandidaten.
//   (C3-E4) Zählerpulse cnt_sb_bad/cnt_ra_bad nur für ausgewertete Blöcke (verloren = 0); ein verlorener Auftrag
//           (Fenster, Rückstau, verfallen, nicht hörbar, Wachhund) zählt in ng_rx_ctl.cnt_verl bzw. gar nicht (wie
//           cnt_leer beim Steuerbereich), sein Paket trägt crc_ok = 0.
//   (C3-E5) Paket Typ 11: W5[2:0] (maske) = 0, sr_maske und sw_maske wirken bei Form 2/3 nicht (C3-Naht §4.2).
//   (C3-E6) sr_form = 0 gilt wie 1 (Blockart 0): ein Treiber ohne den neuen Eingang verhält sich wie in C2.
//   (C3-E7) Der Wachhund 2^WACHE_W gilt für alle drei Formen (mess_valid kommt bei jeder Form erst am Ende des
//           Auftrags, ng_rx_slot.v „Messwerte je Schlitz“; danach folgen die Softwerte binnen rund 1 400 Takten).
// C4 (Arbeitspaket C4.8; ng/fpga/c4_naht.md §2.3, §4.4, §7, §17 B15; Änderungen mit "// C4:" markiert). Ohne gültige
// Gruppe (ng_ue_grp[4] = 0) und ohne sr_nref verhält sich das Modul wie in C3 (kein Bit, kein Takt anders).
//   Kennungsart 3 (Gruppe, Format G): in T5 nach den Kennungsarten 0, 1, 2 geprüft: K = {12'hFFF, gruppe} ∧ g_gilt ∧
//     associated (ng_ue_grp = {g_gilt, gruppe[3:0]} = NG_UE_ID[24], [23:20], übernommen mit sr_mess wie ng_ue_id). Der
//     Treffer zählt in cnt_treffer, steht im Paket Typ 10 (Byte 6 = kennungsart 3) und unterliegt S7 (Doppeltreffer);
//     er ändert keinen Schlitzsatz und nicht ue_dlctrl (in Format G stehen an der Stelle von R und Maske die Felder von
//     Platz 0). ENTSCHEIDUNG: eine Gruppe 14 oder 15 (die Software setzt nur 0 … 13) trifft nie – sonst fiele sie auf
//     die Kennungen 0xFFFE/0xFFFF.
//   Paket Typ 9 „Sondierung“ (BS; Blockart 3 intern): sr_mess ∧ sr_nref (Vorrang vor sr_form): sofort das Paket ohne
//     Nutzdaten – k_type 9, k_len 0, k_ok = (sr_fehl = 0), k_its 0, W2–W4 = Messwerte der Referenz (0 bei sr_fehl ≠ 0),
//     k_w5 = {10'd0, sr_nutzer[5:0], 9'd0, verloren[2:0], 4'd0}; kein Softwertstrom, kein Dekoder, kein Wachhund;
//     danach ev_sond (Puls einen Takt nach k_done). Sätze, Treffer und sw_sf bleiben unberührt; kein sw_fertig.
//     k_slot legt der k-Arbiter in ng_rx_chain an (C4-Naht §17 B15).
// C3: Entfallen ist der x-Anschluss des Viterbi (sx_*, C1-Naht §5.2) samt u8-Speicher und Tafel sw_perm (T2).
//
// Taktrechnung (aus dem Ablauf gezählt, NICHT gemessen; gemessen wird in ng/tb/sw_rx und ng/tb/c3)
//   Dekoder ng_tbv bei Antwort nach 2 Takten (ng_tbv.v „Takte“: 8·T + 73 + 2 + (T − t0) von der Annahme bis
//   tv_out_last): D = 1 317 (K 36), 2 283 (K 64), 1 248 (K 34).
//   je Kandidat: Wahl 1 + Summen S + Nachlauf 5 + Auftrag 1 + D + CRC (Nutzbit + 1) + Rest, mit S = max(E, L) Takten
//   (AL1 108, AL2 160, AL3 240, Systemblock 720, Anfrage 320) und Rest = 1 (kein Treffer) bzw. 2 + Zahl der schon
//   abgelegten Treffer (Vergleich, Ablage):
//     Steuerwort  1 346 + S (kein Treffer): AL1 1 454, AL2 1 506, AL3 1 586 Takte.
//     Klasse K0 (5 Kandidaten): sw_ende → sw_fertig = 5·1 346 + 724 + 3 = 7 457 Takte ohne Treffer, je Treffer 1 … 6
//     mehr (C2 mit hnap_viterbi27 gemessen 6 467 … 6 482; Zuwachs rund 980 gegen die 1 310 der C3-Naht §6.2, die mit
//     der Zeitvorgabe 1 400 rechnet). KU (3 Kandidaten, 2 übergangen): 3·1 346 + 376 + 2 + 3 = 4 419. KT (einer,
//     4 übergangen): 1 346 + 108 + 4 + 3 = 1 461. Ein nicht lesbarer Kandidat kostet einen Takt. (Diese Zahlen kommen
//     auch aus einer taktgenauen Python-Abschrift dieses Moduls über 173 Fälle heraus; das ist keine RTL-Messung.)
//     Systemblock: sw_ende → k_req 1 + 720 + 5 + 1 + 2 283 + 49 + 1 + 1 = 3 061 Takte (C3-Naht §6.2: ≈ 3 200).
//     Anfrage:     sw_ende → k_req 1 + 320 + 5 + 1 + 1 248 + 27 + 1 + 1 = 1 604 Takte (C3-Naht §6.2: ≈ 1 700).
//   Danach das Paket: 6 Kopfworte + ⌈len/4⌉ Nutzworte, je 2 Takte, + 2 Takte je Nutzbyte (ng_rxq_pack); dann
//   ue_dlctrl_stb (Typ 10) bzw. ev_ra (Typ 12) einen Takt nach k_done.
//   Ist ng_tbv nicht bereit (kommt nicht vor: einziger Auftraggeber), bleibt tv_job_valid stehen.
//
// Fläche (S, Rechenweg: Bauteile gezählt, keine Synthese): Softwertspeicher 1 RAMB18 (= 0,5 Kacheln, unverändert);
//   Softbit-Speicher 256 × 5 ≈ 40 LUT (C2: u8 72 × 8 ≈ 32), Tafel sw_perm3 256 × 8 als LUT-ROM ≈ 40 (C2: ≈ 14),
//   Summenpfad mit Betrag und 3·|S| + 4 ≈ 60 (C2: Skala 17 und Klemme ≈ 90), Zähler 10 bit, Konstanten je Blockart ≈ 45,
//   Blockregister 64 bit mit Bitadresse ≈ 75 (C2: Schieberegister, ≈ 10), CRC16 + CRC8 mit Bitwahl 64:1 ≈ 50 (C2: ≈ 20),
//   Nulltest und Prüfung ≈ 20, Kennungs- und Doppelvergleich ≈ 30, Sätze ≈ 90, Treffer 8 × 41 ≈ 28, Ablauf ≈ 90,
//   Paketbytes ≈ 40: ≈ 610 LUT (C2: ≈ 480, also rund +130; C3-Naht §14 rechnet +150); Register ≈ 660 FF (C2: ≈ 600).
// Speicher: Softwerte und Softbits ohne Reset (nicht gehörte SE bleiben unbestimmt; ihre Kandidaten werden nicht
//   ausgewertet; der Softbit-Speicher wird je Kandidat auf allen L Plätzen neu geschrieben).
// Beobachtung: der Prüfstand ng/tb/sw_rx liest über Hierarchienamen vC_r, rC_r, sC_r (Ringsumme je Platz), vE_r, rE_r,
//   zE_r, m_w (Softbit-Wort beim Schreiben), art_r, c_r, st_r – diese Namen nicht umbenennen.
`timescale 1ns/1ps
`default_nettype none

module ng_sw_rx #(
    parameter         PERM_FILE = "sw_perm3.hex",   // ng/rtl/rom: 256 × 8 bit, {Blockart[1:0], k[5:0]} → Ringplatz (Strom 0)
    parameter integer WACHE_W   = 15                // Wachhund: sw_ende spätestens 2^WACHE_W Takte nach sr_mess
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1 (ng_rst in ng_rx_chain)
    input  wire               sw_en,            // NG_CFG.sw_en; 0 = still
    input  wire               harq_en,          // C2: NG_CFG.harq_en (mit sw_en verundet): Satz platz = Prozess, neu = NDI
    input  wire [17:0]        ng_ue_id,         // {bc, associated, ek[15:0]} (NG_UE_ID), übernommen mit sr_mess
    // ---- Begleitung durch ng_rx_ctl (Auftrag der Form 1, 2 oder 3) --------------------------------------------
    input  wire               sr_mess,          // Puls: Messwerte des Auftrags oder Auftrag verloren
    input  wire [2:0]         sr_fehl,          // 0 gültig, 1 Fenster, 2 Rückstau, 3 Auftrag verfallen/abgelehnt,
                                                // C2: 5 nicht hörbar (KTU; C3: Systemblock unter U1)
    input  wire [1:0]         sr_form,          // C3: 1 Steuerbereich (auch 0), 2 Systemblock, 3 Anfrage
    input  wire [15:0]        sr_frame,
    input  wire [2:0]         sr_sf,
    input  wire [2:0]         sr_maske,         // Form 1: gehörte SE (job_maske des Auftrags)
    input  wire [15:0]        sr_timing,        // C3: Form 3: rach_timing (s16) → W5[31:16] des Pakets Typ 12
    input  wire               sr_nref,          // C4: Auftrag „nur Referenz“ (Sondierung) → Paket Typ 9 (Vorrang vor sr_form)
    input  wire [5:0]         sr_nutzer,        // C4: Nutzer laut Sondierplan (lat_sond[5:0]) → W5[21:16] des Pakets Typ 9
    input  wire [4:0]         ng_ue_grp,        // C4: {g_gilt, gruppe[3:0]} (NG_UE_ID[24], [23:20]), übernommen mit sr_mess
    // ---- Messwerte der Referenz von ng_rx_slot (gültig im Takt von mess_valid = sr_mess mit sr_fehl = 0) --------
    input  wire [31:0]        mess_dtheta,
    input  wire signed [8:0]  mess_tau8,
    input  wire [15:0]        mess_e_hi,        // ld_res_energy[37:22] (wie ng_rx_ctl)
    input  wire [39:0]        mess_pg,
    input  wire [39:0]        mess_pu,
    // ---- Softwerte von ng_rx_slot (C1-Naht §4, C3-Naht §4.2) -----------------------------------------------------
    input  wire               sw_start,
    input  wire [2:0]         sw_maske,
    input  wire               sw_w_en,
    input  wire [12:0]        sw_w_addr,        // {i[2:0], j[9:0]}, j ≤ 359
    input  wire [5:0]         sw_w_data,        // s6, positiv = Bit 0
    input  wire               sw_ende,
    // ---- C3: T3-Dekoder ng_tbv (C3-Naht §5.1; unmittelbar verbunden, einziger Auftraggeber) ---------------------
    output wire               tv_job_valid,
    input  wire               tv_job_ready,
    output wire [6:0]         tv_job_k,         // 36, 64 oder 34
    input  wire               tv_sb_re,
    input  wire [1:0]         tv_sb_strom,
    input  wire [5:0]         tv_sb_k,
    output reg                tv_sb_valid,      // genau 2 Takte nach tv_sb_re
    output reg  [4:0]         tv_sb_data,       // {z, m[3:0]}
    input  wire               tv_out_valid,
    input  wire [5:0]         tv_out_idx,
    input  wire               tv_out_bit,
    input  wire               tv_out_last,
    // ---- an ng_rx_ctl -------------------------------------------------------------------------------------------
    output reg                sw_fertig,        // Puls je ausgewertetem Steuerbereich (nur Form 1)
    output wire [123:0]       sw_satz,          // 31 bit je DL-Schlitz
    output reg  [2:0]         sw_sf,
    // ---- Paket Typ 10, 11, 12 über den zweiten Eingang von ng_rxq_pack --------------------------------------------
    output wire               k_req,            // Pegel: Paket steht an (Vorrang im Paketbau)
    input  wire               k_start,          // Puls: ng_rxq_pack hat das Paket angenommen (Kopffelder übernommen)
    input  wire               k_done,           // ng_rxq_pack.done (das nächste nach k_start gehört diesem Paket)
    output wire [3:0]         k_type,
    output reg  [15:0]        k_frame,
    output wire [2:0]         k_sf,
    output reg  [31:0]        k_cfo,
    output reg  signed [8:0]  k_tau8,
    output reg  [15:0]        k_rssi_e_hi,
    output reg  [39:0]        k_pg,
    output reg  [39:0]        k_pu,
    output wire [31:0]        k_w5,
    output wire [5:0]         k_len,
    output wire               k_ok,
    output wire [5:0]         k_its,
    output wire               k_valid,
    input  wire               k_ready,
    output reg  [7:0]         k_data,
    output wire               k_last,
    // ---- alte Form (Weiche in ng_rx_chain bei sw_en = 1) ---------------------------------------------------------
    output reg  [31:0]        ue_dlctrl,
    output reg                ue_dlctrl_stb,
    // ---- Zähler, Ereignis, Zustand --------------------------------------------------------------------------------
    output reg                cnt_treffer,      // → cnt_ng[0]
    output reg                cnt_leer,         // → cnt_ng[1]
    output reg                cnt_sb_ok,        // C3: Systemblock gültig   → cnt_inc[4] (ab Stufe 2)
    output reg                cnt_sb_bad,       // C3: Systemblock ungültig → cnt_inc[5]
    output reg                cnt_ra_ok,        // C3: Anfrage gültig       → cnt_inc[6]
    output reg                cnt_ra_bad,       // C3: Anfrage ungültig     → cnt_inc[7]
    output reg                ev_ra,            // C3: Paket Typ 12 steht in der RXQ → IRQ_STATUS[3], cnt_inc[9]
    output reg                ev_sond,          // C4: Paket Typ 9 steht in der RXQ (einen Takt nach k_done) → cnt_c4[0]
    output wire               busy
);
    localparam [3:0] Z_IDLE = 4'd0,     // wartet auf sr_mess
                     Z_SOFT = 4'd1,     // Softwerte kommen, wartet auf sw_ende
                     Z_KAND = 4'd2,     // nächsten lesbaren Kandidaten wählen
                     Z_SUM  = 4'd3,     // Ringsumme lesen (ein Softwert je Takt)
                     Z_NACH = 4'd4,     // Summen- und Softbit-Stufen leerlaufen lassen
                     Z_JOB  = 4'd5,     // Auftrag an ng_tbv steht an
                     Z_VIT  = 4'd6,     // ng_tbv rechnet: Softbits liefern, Blockbits annehmen
                     Z_CRC  = 4'd7,     // Prüfsumme bitseriell (20, 48 oder 26 Takte), dann Kennung bzw. „gültig“
                     Z_DUP  = 4'd8,     // Blockart 0: Vergleich mit den abgelegten Treffern
                     Z_ANN  = 4'd9,     // Blockart 0: Treffer ablegen, Satz bzw. UL-Maske
                     Z_FERT = 4'd10,    // Blockart 0: sw_fertig, Zähler
                     Z_PREQ = 4'd11,    // Paket angemeldet (k_req)
                     Z_BYTE = 4'd12,    // Nutzbytes
                     Z_DONE = 4'd13,    // wartet auf k_done
                     Z_STB  = 4'd14,    // ue_dlctrl_stb (Typ 10) bzw. ev_ra (Typ 12)
                     Z_BLK  = 4'd15;    // C3: Blockart 1, 2: Zählerpuls gültig/ungültig
    localparam [15:0] POLY   = 16'h1021;                // CRC16 (Steuerwort, Systemblock)
    localparam [7:0]  POLY8  = 8'h9B;                   // C3: CRC8 (Anfrage)
    localparam [15:0] K_RUND = 16'hFFFF;                // Rundsendung
    localparam [15:0] K_ANM  = 16'hFFFE;                // Anmeldeantwort
    localparam [1:0]  BA_SW  = 2'd0,                    // C3: Blockart Steuerwort
                      BA_SB  = 2'd1,                    //     Systemblock
                      BA_RA  = 2'd2,                    //     Anfrage
                      BA_SO  = 2'd3;                    // C4: Sondierung (Paket Typ 9, keine Softwerte)
    localparam [9:0]  E_SB   = 10'd720;                 // C3: Softwerte des Systemblocks (9 Symbole × 80)
    localparam [9:0]  E_RA   = 10'd320;                 // C3: Softwerte der Anfrage (4 Symbole × 80)
    localparam [3:0]  M_MAX  = 4'd12;                   // C3: Betragsgrenze des Softbits (TV E3, VM)

    // Kandidat c → erster Softwert e = 80·s0, Ende 80·(s0 + n) (steuer_fest.KAND), lesbar bei maske (steuer_fest.lesbar)
    function [7:0] f_base;
        input [2:0] c;
        begin
            case (c)
                3'd1:    f_base = 8'd80;
                3'd2:    f_base = 8'd160;
                default: f_base = 8'd0;
            endcase
        end
    endfunction
    function [7:0] f_ende;
        input [2:0] c;
        begin
            case (c)
                3'd0:    f_ende = 8'd80;
                3'd1:    f_ende = 8'd160;
                3'd3:    f_ende = 8'd160;
                default: f_ende = 8'd240;
            endcase
        end
    endfunction
    function f_lesbar;
        input [2:0] c;
        input [2:0] m;
        begin
            case (c)
                3'd0:    f_lesbar = m[0];
                3'd1:    f_lesbar = m[1];
                3'd2:    f_lesbar = m[2];
                3'd3:    f_lesbar = m[0] & m[1];
                3'd4:    f_lesbar = &m;
                default: f_lesbar = 1'b0;
            endcase
        end
    endfunction
    // rv aus dem RV-Index: (0, 2, 3, 1)[idx]
    function [1:0] f_rv;
        input [1:0] idx;
        begin
            f_rv = {idx[1] ^ idx[0], idx[1]};
        end
    endfunction
    // HARQ-Prozess von Schlitz k: (erster Prozess + Zahl der Maskenbits unter k) mod 8
    // (m = Maskenbits der Schlitze 0 … 2, das Bit von Schlitz 3 liegt unter keinem Schlitz)
    function [2:0] f_proz;
        input [2:0] h;
        input [2:0] m;
        input integer k;
        begin
            f_proz = h + {2'b00, (k > 0) && m[0]} + {2'b00, (k > 1) && m[1]} + {2'b00, (k > 2) && m[2]};
        end
    endfunction

    // ================================================================== Register
    reg  [3:0]          st_r;
    reg  [1:0]          art_r;              // C3: Blockart des laufenden Auftrags
    reg  [15:0]         ek_r;
    reg                 assoc_r, bc_r;
    reg  [2:0]          sf_r, maske_r, verl_r;
    reg  [15:0]         tim_r;              // C3: rach_timing des Auftrags Form 3
    reg  [5:0]          snu_r;              // C4: Nutzer des Pakets Typ 9
    reg  [3:0]          grp_r;              // C4: Gruppe (Kennungsart 3)
    reg                 ggi_r;              // C4: g_gilt
    reg  [WACHE_W-1:0]  wd_r;
    reg  [2:0]          c_r;                // Kandidat
    reg  [2:0]          kz_r;               // ausgewertete Kandidaten
    reg  [2:0]          nh_r;               // angenommene Treffer
    // Summenpfad: Stufe A (Leseadresse), B (Summe), C (Ringsumme), D (Betrag), E (3·|S| + 4, Softbit schreiben)
    reg  [9:0]          ea_r, eb_r, ende_r; // C3: 10 bit (e bis 719)
    reg  [7:0]          ra_r;               // C3: 8 bit (Ringplatz bis 191)
    reg                 fa_r;
    reg                 vB_r, fB_r, lB_r, nB_r;
    reg  [7:0]          rB_r;
    reg  [7:0]          acc_r;
    reg                 vC_r;
    reg  [7:0]          sC_r;
    reg  [7:0]          rC_r;
    reg                 vD_r, zD_r;
    reg  [7:0]          aD_r;
    reg  [7:0]          rD_r;
    reg                 vE_r, zE_r;
    reg  [8:0]          tE_r;
    reg  [7:0]          rE_r;
    // Softbit-Antwort an ng_tbv
    reg                 pv_r;
    reg  [7:0]          pq_r, po_r;
    // Block, Prüfsumme, Kennung
    reg  [63:0]         blk_r;              // C3: block[K − 1:0], darüber 0
    reg  [5:0]          cb_r;               // C3: Bitadresse der Prüfsumme (zählt von K − 1 abwärts)
    reg  [15:0]         crc_r;
    reg  [7:0]          c8_r;               // C3: CRC8
    reg  [5:0]          ccnt_r;
    reg                 gut_r;              // C3: Blockart 1, 2: gültig
    reg  [15:0]         kenn_r;
    reg                 tr_r;
    reg  [1:0]          kart_r;
    reg  [2:0]          didx_r;
    // Sätze je DL-Schlitz, UL-Maske
    reg  [3:0]          bel_r;
    reg  [7:0]          s_art_r;
    reg  [15:0]         s_stufe_r;
    reg  [7:0]          s_rv_r;
    reg  [11:0]         s_proz_r;
    reg  [63:0]         s_kenn_r;
    reg  [3:0]          s_ndi_r;            // C2: NDI-Bit je DL-Schlitz (block[20 + k] des zuteilenden Treffers)
    reg  [3:0]          ul_r;
    // Paket
    reg  [5:0]          bi_r;

    // ================================================================== Konstanten je Blockart (C3-Naht §1 Nr. 5)
    wire [6:0]  k_w   = (art_r == BA_SB) ? 7'd64  : ((art_r == BA_RA) ? 7'd34  : 7'd36);      // Blockbit K
    wire [5:0]  km1_w = (art_r == BA_SB) ? 6'd63  : ((art_r == BA_RA) ? 6'd33  : 6'd35);      // K − 1
    wire [7:0]  l_w   = (art_r == BA_SB) ? 8'd192 : ((art_r == BA_RA) ? 8'd102 : 8'd108);     // Ring L = 3·K
    wire [7:0]  lm1_w = (art_r == BA_SB) ? 8'd191 : ((art_r == BA_RA) ? 8'd101 : 8'd107);     // L − 1
    wire [5:0]  nz_w  = (art_r == BA_SB) ? 6'd48  : ((art_r == BA_RA) ? 6'd26  : 6'd20);      // Nutzbit vor der Prüfsumme

    // ================================================================== Speicher
    reg  [5:0]  smem  [0:1023];             // Softwerte {i, j[8:0]} (Blockspeicher, Leseregister)
    reg  [5:0]  q_r;
    (* ram_style = "distributed" *)
    reg  [4:0]  zmmem [0:255];              // C3: Softbit {z, m} je Ringplatz (verteilter Speicher, Leseregister)
    (* rom_style = "distributed" *)
    reg  [7:0]  perm  [0:255];              // C3: sw_perm3 (LUT-ROM, Leseregister)
    reg  [40:0] hmem  [0:7];                // Treffer {kennungsart[1:0], kand[2:0], block[35:0]}

    initial begin
        $readmemh(PERM_FILE, perm, 0, 255);
    end

    wire        s_we = sw_en && sw_w_en && (sw_w_addr[12:11] == 2'b00) && !sw_w_addr[9];
    wire [9:0]  s_wa = {sw_w_addr[10], sw_w_addr[8:0]};
    wire [9:0]  s_ra = {ea_r[0], ea_r[9:1]};

    always @(posedge clk) begin
        if (s_we)
            smem[s_wa] <= sw_w_data;
        q_r <= smem[s_ra];
    end

    // ================================================================== Summen und Softbits
    wire [10:0] ea_l     = {1'b0, ea_r} + {3'b000, l_w};
    wire        leer_w   = !(ea_r < ende_r);                        // C3: Ringplatz ohne Softwert (nur beim ersten Wert)
    wire        weiter_m = (ea_l < {1'b0, ende_r});                 // noch ein Wert für diesen Ringplatz
    wire [7:0]  q8       = {{2{q_r[5]}}, q_r};
    wire [7:0]  sum_w    = (fB_r ? 8'd0 : acc_r) + (nB_r ? 8'd0 : q8);   // s8 (|S| ≤ 124)
    // C3: Softbit nach TV E3: z = (S < 0), m = min((3·|S| + 4) >> 3, 12)
    wire [7:0]  abs_w    = sC_r[7] ? (8'd0 - sC_r) : sC_r;
    wire [8:0]  p3_w     = {1'b0, aD_r} + {aD_r, 1'b0};             // 3·|S| ≤ 372
    wire [5:0]  mr_w     = tE_r[8:3];
    wire [3:0]  m_w      = (mr_w > {2'b00, M_MAX}) ? M_MAX : mr_w[3:0];

    always @(posedge clk) begin
        if (vE_r)
            zmmem[rE_r] <= {zE_r, m_w};
    end

    // ================================================================== C3: Anschluss an ng_tbv
    // Softbit-Antwort genau 2 Takte nach jeder Anforderung – ohne Reset und ohne Zustandsbedingung (C3-E1): Stufe 1
    // Tafel sw_perm3[{Blockart, k}] und K·Strom, Stufe 2 Softbit-Speicher am Ringplatz perm + K·Strom.
    wire [7:0]  ks_w = (tv_sb_strom == 2'd0) ? 8'd0 : ((tv_sb_strom == 2'd1) ? {1'b0, k_w} : {k_w, 1'b0});
    wire [7:0]  za_w = pq_r + po_r;                                 // ≤ 191
    always @(posedge clk) begin
        pv_r        <= tv_sb_re;
        pq_r        <= perm[{art_r, tv_sb_k}];
        po_r        <= ks_w;
        tv_sb_valid <= pv_r;
        tv_sb_data  <= zmmem[za_w];
    end
    assign tv_job_valid = (st_r == Z_JOB);
    assign tv_job_k     = k_w;
    // Blockbit: block[K − 1 − tv_out_idx] = tv_out_bit (C3-Naht §5.1)
    wire [5:0]  bp_w = km1_w - tv_out_idx;

    // ================================================================== Prüfsumme, Kennung, Treffer
    wire        cbit_w  = blk_r[cb_r];                              // C3: Blockbit b_m, m = 0 … Nutzbit − 1 (MSB zuerst)
    wire        crc_fb  = crc_r[15] ^ cbit_w;
    wire        c8_fb   = c8_r[7] ^ cbit_w;                         // C3
    wire [15:0] kenn_w  = crc_r ^ blk_r[15:0];
    wire        ka0     = (kenn_w == ek_r) && assoc_r;
    wire        ka1     = (kenn_w == K_RUND) && bc_r;
    wire        ka2     = (kenn_w == K_ANM) && !assoc_r;
    wire        ka3     = (kenn_w == {12'hFFF, grp_r}) && ggi_r && assoc_r && (grp_r <= 4'd13);   // C4: Gruppe
    // C3: Blockart 1: CRC16(block[63:16]) = block[15:0]; Blockart 2: CRC8(block[33:8]) = block[7:0]; block ≠ 0
    wire        pruef_w = (art_r == BA_RA) ? (c8_r == blk_r[7:0]) : (kenn_w == 16'd0);
    wire        null_w  = (blk_r == 64'd0);

    wire [2:0]  hm_a = (st_r == Z_BYTE) ? bi_r[5:3] : didx_r;
    wire [40:0] hm_q = hmem[hm_a];

    always @(posedge clk) begin
        if (st_r == Z_ANN)
            hmem[nh_r] <= {kart_r, c_r, blk_r[35:0]};
    end

    // ================================================================== Ausgänge
    // C2: platz = Prozess und neu = NDI bei harq_en (nicht zugeteilt: 0, 0), sonst platz 0, neu 1 wie C1
    genvar gk;
    generate
        for (gk = 0; gk < 4; gk = gk + 1) begin : g_satz
            assign sw_satz[31*gk +: 31] = {s_kenn_r[16*gk +: 16], s_proz_r[3*gk +: 3],
                                           (harq_en ? s_proz_r[3*gk +: 3] : 3'd0), (harq_en ? s_ndi_r[gk] : 1'b1),
                                           s_rv_r[2*gk +: 2], s_stufe_r[4*gk +: 4], s_art_r[2*gk +: 2]};
        end
    endgenerate

    // C3: Kopffelder je Blockart (Typ 10, 11, 12)
    wire        da_w   = (verl_r == 3'd0);                          // Block ausgewertet (Nutzbytes vorhanden)
    wire [5:0]  len_w  = (art_r == BA_SW) ? {nh_r, 3'b000} :
                         ((!da_w || (art_r == BA_SO)) ? 6'd0 : ((art_r == BA_SB) ? 6'd8 : 6'd5));      // C4: Typ 9 len 0
    wire [5:0]  len_m1 = len_w - 6'd1;
    assign k_req   = (st_r == Z_PREQ);
    assign k_type  = (art_r == BA_SB) ? 4'd11 : ((art_r == BA_RA) ? 4'd12 : ((art_r == BA_SO) ? 4'd9 : 4'd10));
    assign k_sf    = sf_r;
    assign k_w5    = (art_r == BA_SO) ? {10'd0, snu_r, 9'd0, verl_r, 4'd0}                       // C4: Typ 9
                                      : {((art_r == BA_RA) ? tim_r : ek_r), 9'd0, verl_r, 1'b0, maske_r};
    assign k_len   = len_w;
    assign k_ok    = (art_r == BA_SW) ? (nh_r != 3'd0) : ((art_r == BA_SO) ? da_w : gut_r);    // C4: Typ 9
    assign k_its   = {3'd0, kz_r};                                  // C4: Typ 9: kz_r = 0
    assign k_valid = (st_r == Z_BYTE);
    assign k_last  = (bi_r == len_m1);
    assign busy    = (st_r != Z_IDLE);

    // Nutzbytes: Blockart 0 je Treffer 8 Byte aus hmem; C3: Blockart 1, 2 Byte b = block[8b + 7 : 8b]
    reg  [7:0] bb_w;
    always @* begin
        case (bi_r[2:0])
            3'd0:    bb_w = blk_r[7:0];
            3'd1:    bb_w = blk_r[15:8];
            3'd2:    bb_w = blk_r[23:16];
            3'd3:    bb_w = blk_r[31:24];
            3'd4:    bb_w = blk_r[39:32];
            3'd5:    bb_w = blk_r[47:40];
            3'd6:    bb_w = blk_r[55:48];
            default: bb_w = blk_r[63:56];
        endcase
    end
    always @* begin
        if (art_r != BA_SW) begin
            k_data = bb_w;
        end else begin
            case (bi_r[2:0])
                3'd0:    k_data = hm_q[7:0];
                3'd1:    k_data = hm_q[15:8];
                3'd2:    k_data = hm_q[23:16];
                3'd3:    k_data = hm_q[31:24];
                3'd4:    k_data = {4'd0, hm_q[35:32]};
                3'd5:    k_data = {5'd0, hm_q[38:36]};
                3'd6:    k_data = {6'd0, hm_q[40:39]};
                default: k_data = 8'd0;
            endcase
        end
    end

    // ================================================================== Ablauf
    integer k;
    always @(posedge clk) begin
        if (rst) begin
            st_r          <= Z_IDLE;
            art_r         <= BA_SW;
            ek_r          <= 16'd0;
            assoc_r       <= 1'b0;
            bc_r          <= 1'b0;
            sf_r          <= 3'd0;
            maske_r       <= 3'd0;
            verl_r        <= 3'd0;
            tim_r         <= 16'd0;
            wd_r          <= {WACHE_W{1'b0}};
            c_r           <= 3'd0;
            kz_r          <= 3'd0;
            nh_r          <= 3'd0;
            ea_r          <= 10'd0;
            eb_r          <= 10'd0;
            ende_r        <= 10'd0;
            ra_r          <= 8'd0;
            fa_r          <= 1'b0;
            vB_r          <= 1'b0;
            fB_r          <= 1'b0;
            lB_r          <= 1'b0;
            nB_r          <= 1'b0;
            rB_r          <= 8'd0;
            acc_r         <= 8'd0;
            vC_r          <= 1'b0;
            sC_r          <= 8'd0;
            rC_r          <= 8'd0;
            vD_r          <= 1'b0;
            zD_r          <= 1'b0;
            aD_r          <= 8'd0;
            rD_r          <= 8'd0;
            vE_r          <= 1'b0;
            zE_r          <= 1'b0;
            tE_r          <= 9'd0;
            rE_r          <= 8'd0;
            blk_r         <= 64'd0;
            cb_r          <= 6'd0;
            crc_r         <= 16'd0;
            c8_r          <= 8'd0;
            ccnt_r        <= 6'd0;
            gut_r         <= 1'b0;
            kenn_r        <= 16'd0;
            tr_r          <= 1'b0;
            kart_r        <= 2'd0;
            didx_r        <= 3'd0;
            bel_r         <= 4'd0;
            s_art_r       <= 8'd0;
            s_stufe_r     <= 16'd0;
            s_rv_r        <= 8'd0;
            s_proz_r      <= 12'd0;
            s_kenn_r      <= 64'd0;
            s_ndi_r       <= 4'd0;                  // C2
            ul_r          <= 4'd0;
            bi_r          <= 6'd0;
            sw_fertig     <= 1'b0;
            sw_sf         <= 3'd0;
            k_frame       <= 16'd0;
            k_cfo         <= 32'd0;
            k_tau8        <= 9'sd0;
            k_rssi_e_hi   <= 16'd0;
            k_pg          <= 40'd0;
            k_pu          <= 40'd0;
            ue_dlctrl     <= 32'd0;
            ue_dlctrl_stb <= 1'b0;
            cnt_treffer   <= 1'b0;
            cnt_leer      <= 1'b0;
            cnt_sb_ok     <= 1'b0;
            cnt_sb_bad    <= 1'b0;
            cnt_ra_ok     <= 1'b0;
            cnt_ra_bad    <= 1'b0;
            ev_ra         <= 1'b0;
            ev_sond       <= 1'b0;                  // C4
            snu_r         <= 6'd0;                  // C4
            grp_r         <= 4'd0;                  // C4
            ggi_r         <= 1'b0;                  // C4
        end else begin
            sw_fertig     <= 1'b0;
            ue_dlctrl_stb <= 1'b0;
            cnt_treffer   <= 1'b0;
            cnt_leer      <= 1'b0;
            cnt_sb_ok     <= 1'b0;
            cnt_sb_bad    <= 1'b0;
            cnt_ra_ok     <= 1'b0;
            cnt_ra_bad    <= 1'b0;
            ev_ra         <= 1'b0;
            ev_sond       <= 1'b0;                  // C4

            // ---- Summenpfad (läuft frei; gültig nur mit vB/vC/vD/vE)
            vB_r <= (st_r == Z_SUM);
            fB_r <= fa_r;
            lB_r <= !weiter_m;
            nB_r <= leer_w;
            rB_r <= ra_r;
            if (vB_r)
                acc_r <= sum_w;
            vC_r <= vB_r && lB_r;
            sC_r <= sum_w;
            rC_r <= rB_r;
            vD_r <= vC_r;
            zD_r <= sC_r[7];
            aD_r <= abs_w;
            rD_r <= rC_r;
            vE_r <= vD_r;
            zE_r <= zD_r;
            tE_r <= p3_w + 9'd4;
            rE_r <= rD_r;

            case (st_r)
            Z_IDLE: begin
                if (sw_en && sr_mess) begin
                    art_r     <= sr_nref ? BA_SO :                                  // C4: Vorrang vor sr_form
                                 ((sr_form == 2'd2) ? BA_SB : ((sr_form == 2'd3) ? BA_RA : BA_SW));
                    k_frame   <= sr_frame;
                    sf_r      <= sr_sf;
                    maske_r   <= (sr_form[1] || sr_nref) ? 3'd0 : sr_maske;
                    snu_r     <= sr_nutzer;                                         // C4
                    grp_r     <= ng_ue_grp[3:0];                                    // C4
                    ggi_r     <= ng_ue_grp[4];                                      // C4
                    tim_r     <= sr_timing;
                    ek_r      <= ng_ue_id[15:0];
                    assoc_r   <= ng_ue_id[16];
                    bc_r      <= ng_ue_id[17];
                    kz_r      <= 3'd0;
                    gut_r     <= 1'b0;
                    wd_r      <= {WACHE_W{1'b0}};
                    verl_r    <= sr_fehl;
                    if (!sr_form[1] && !sr_nref) begin
                        // Steuerbereich: Treffer und Sätze beginnen neu (Form 2, 3 und C4: Sondierung lassen sie stehen)
                        nh_r      <= 3'd0;
                        ul_r      <= 4'd0;
                        bel_r     <= 4'd0;
                        s_art_r   <= 8'd0;
                        s_stufe_r <= 16'd0;
                        s_rv_r    <= 8'd0;
                        s_proz_r  <= 12'd0;
                        s_kenn_r  <= 64'd0;
                        s_ndi_r   <= 4'd0;              // C2
                    end
                    if (sr_fehl == 3'd0) begin
                        k_cfo       <= mess_dtheta;
                        k_tau8      <= mess_tau8;
                        k_rssi_e_hi <= mess_e_hi;
                        k_pg        <= mess_pg;
                        k_pu        <= mess_pu;
                        st_r        <= sr_nref ? Z_FERT : Z_SOFT;                   // C4: Typ 9 ohne Softwerte
                    end else begin
                        k_cfo       <= 32'd0;
                        k_tau8      <= 9'sd0;
                        k_rssi_e_hi <= 16'd0;
                        k_pg        <= 40'd0;
                        k_pu        <= 40'd0;
                        st_r        <= Z_FERT;
                    end
                end
            end
            Z_SOFT: begin
                wd_r <= wd_r + {{(WACHE_W-1){1'b0}}, 1'b1};
                if (sw_start && (art_r == BA_SW))
                    maske_r <= sw_maske;
                if (sw_ende) begin
                    c_r  <= 3'd0;
                    st_r <= Z_KAND;
                end else if (&wd_r) begin
                    // Wachhund: keine Softwerte – wie „Auftrag verfallen“, Messwerte verworfen
                    verl_r      <= 3'd3;
                    k_cfo       <= 32'd0;
                    k_tau8      <= 9'sd0;
                    k_rssi_e_hi <= 16'd0;
                    k_pg        <= 40'd0;
                    k_pu        <= 40'd0;
                    st_r        <= Z_FERT;
                end
            end
            Z_KAND: begin
                if (art_r != BA_SW) begin
                    // C3: Systemblock, Anfrage: ein Kandidat mit allen Softwerten
                    ea_r   <= 10'd0;
                    eb_r   <= 10'd0;
                    ende_r <= (art_r == BA_SB) ? E_SB : E_RA;
                    ra_r   <= 8'd0;
                    fa_r   <= 1'b1;
                    kz_r   <= 3'd1;
                    st_r   <= Z_SUM;
                end else if (c_r > 3'd4) begin
                    st_r <= Z_FERT;
                end else if (f_lesbar(c_r, maske_r)) begin
                    ea_r   <= {2'b00, f_base(c_r)};
                    eb_r   <= {2'b00, f_base(c_r)};
                    ende_r <= {2'b00, f_ende(c_r)};
                    ra_r   <= 8'd0;
                    fa_r   <= 1'b1;
                    kz_r   <= kz_r + 3'd1;
                    st_r   <= Z_SUM;
                end else begin
                    c_r <= c_r + 3'd1;
                end
            end
            Z_SUM: begin
                if (weiter_m) begin
                    ea_r <= ea_l[9:0];
                    fa_r <= 1'b0;
                end else if (ra_r == lm1_w) begin
                    st_r <= Z_NACH;
                end else begin
                    ra_r <= ra_r + 8'd1;
                    eb_r <= eb_r + 10'd1;
                    ea_r <= eb_r + 10'd1;
                    fa_r <= 1'b1;
                end
            end
            Z_NACH: begin
                // letzter Wert: B im ersten, C im zweiten, D im dritten, E (Schreiben) im vierten Takt nach Z_SUM
                if (!vB_r && !vC_r && !vD_r && !vE_r)
                    st_r <= Z_JOB;
            end
            Z_JOB: begin
                if (tv_job_ready) begin
                    blk_r <= 64'd0;
                    st_r  <= Z_VIT;
                end
            end
            Z_VIT: begin
                if (tv_out_valid) begin
                    blk_r[bp_w] <= tv_out_bit;
                    if (tv_out_last) begin
                        crc_r  <= 16'd0;
                        c8_r   <= 8'd0;
                        cb_r   <= km1_w;
                        ccnt_r <= 6'd0;
                        st_r   <= Z_CRC;
                    end
                end
            end
            Z_CRC: begin
                if (ccnt_r != nz_w) begin
                    crc_r  <= {crc_r[14:0], 1'b0} ^ (crc_fb ? POLY : 16'd0);
                    c8_r   <= {c8_r[6:0], 1'b0} ^ (c8_fb ? POLY8 : 8'd0);
                    cb_r   <= cb_r - 6'd1;
                    ccnt_r <= ccnt_r + 6'd1;
                end else if (art_r == BA_SW) begin
                    kenn_r <= kenn_w;
                    tr_r   <= ka0 || ka1 || ka2 || ka3;                        // C4: + Gruppe
                    kart_r <= ka0 ? 2'd0 : (ka1 ? 2'd1 : (ka2 ? 2'd2 : 2'd3));
                    didx_r <= 3'd0;
                    st_r   <= Z_DUP;
                end else begin
                    gut_r  <= pruef_w && !null_w;           // C3: gültig = Prüfsumme stimmt und block ≠ 0
                    st_r   <= Z_BLK;
                end
            end
            Z_DUP: begin
                if (!tr_r) begin
                    c_r  <= c_r + 3'd1;
                    st_r <= Z_KAND;
                end else if (didx_r == nh_r) begin
                    st_r <= Z_ANN;
                end else if (hm_q[35:0] == blk_r[35:0]) begin
                    c_r  <= c_r + 3'd1;                             // Doppeltreffer: zählt nicht
                    st_r <= Z_KAND;
                end else begin
                    didx_r <= didx_r + 3'd1;
                end
            end
            Z_ANN: begin
                // hmem[nh_r] wird in diesem Takt geschrieben (oben)
                nh_r        <= nh_r + 3'd1;
                cnt_treffer <= 1'b1;
                if (kart_r == 2'd3) begin
                    // C4: Gruppenbefehl (Format G): kein Schlitzsatz, keine UL-Maske (nur Paket Typ 10)
                end else if (blk_r[35]) begin
                    if (kart_r == 2'd0)
                        ul_r <= ul_r | blk_r[34:31];
                end else begin
                    for (k = 0; k < 4; k = k + 1) begin
                        // Stufe 15 teilt nicht zu und sperrt den Schlitz nicht (rahmen_fest_rx.steuer_saetze, Naht §5.3)
                        if (blk_r[31 + k] && !bel_r[k] && (blk_r[30:27] != 4'd15)) begin
                            bel_r[k]            <= 1'b1;
                            s_stufe_r[4*k +: 4] <= blk_r[30:27];
                            s_art_r[2*k +: 2]   <= (kart_r == 2'd0) ? 2'd1 : 2'd2;
                            s_rv_r[2*k +: 2]    <= f_rv(blk_r[19:18]);
                            s_proz_r[3*k +: 3]  <= f_proz(blk_r[26:24], blk_r[33:31], k);
                            s_kenn_r[16*k +: 16] <= kenn_r;
                            s_ndi_r[k]          <= blk_r[20 + k];   // C2: NDI n[4 + k] (Format Z [7:4])
                        end
                    end
                end
                c_r  <= c_r + 3'd1;
                st_r <= Z_KAND;
            end
            Z_BLK: begin
                // C3: Systemblock bzw. Anfrage ausgewertet
                cnt_sb_ok  <= (art_r == BA_SB) && gut_r;
                cnt_sb_bad <= (art_r == BA_SB) && !gut_r;
                cnt_ra_ok  <= (art_r == BA_RA) && gut_r;
                cnt_ra_bad <= (art_r == BA_RA) && !gut_r;
                st_r       <= Z_PREQ;
            end
            Z_FERT: begin
                if (art_r == BA_SW) begin
                    sw_fertig <= 1'b1;
                    sw_sf     <= sf_r;
                    cnt_leer  <= (verl_r == 3'd0) && (nh_r == 3'd0);
                end
                st_r <= Z_PREQ;
            end
            Z_PREQ: begin
                if (k_start) begin
                    bi_r <= 6'd0;
                    st_r <= (len_w == 6'd0) ? Z_DONE : Z_BYTE;
                end
            end
            Z_BYTE: begin
                if (k_ready) begin
                    bi_r <= bi_r + 6'd1;
                    if (k_last)
                        st_r <= Z_DONE;
                end
            end
            Z_DONE: begin
                if (k_done)
                    st_r <= Z_STB;
            end
            Z_STB: begin
                if (art_r == BA_SW) begin
                    ue_dlctrl     <= {5'd0, sf_r, 7'd0, 1'b1, 2'd0, 2'd0, ul_r, s_art_r};
                    ue_dlctrl_stb <= 1'b1;
                end
                ev_ra <= (art_r == BA_RA);                          // C3: Paket Typ 12 steht in der RXQ
                ev_sond <= (art_r == BA_SO);                        // C4: Paket Typ 9 steht in der RXQ
                st_r  <= Z_IDLE;
            end
            default: st_r <= Z_IDLE;
            endcase
        end
    end

    // nicht benutzt: die drei Bruchbits von 3·|S| + 4
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, tE_r[2:0]};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
