// ng_core.v - HNAP-NG-PHY-Kern in der clk-Domaene (FCLK0) ohne Plattformrand, Stand M1
//             (Kopie von fpga/rtl/hnap_core.v, AP-40, ARCH §3, §4, §6.7, §8; Aenderungen mit "// NG:" markiert)
//
// NG: Stand M1 (ng/fpga/einbau_plan.md §4 Schritt A5): NEUER Sendeweg (ng_tx_top: Datenschlitze Typ 11/12 ueber
// NG: ng_ldpc_enc, ng_mapper, ng_ofdm_tx, Fenster W1, Tiefpass G33), ALTE Empfangskette (hnap_rx_chain unveraendert).
// NG:   - Register: ng_axil_regs (ng_regs.yaml): ue_id 12 bit, ut_stufe 4 bit, NG_CFG -> win_en [8], txlp_en [9];
// NG:     VERSION 0x0002_0000, FEATURES Bit 5 = NG (Bit 6 = TRACE, nicht gesetzt).
// NG:   - ng_ldpc_rom: Port a an den Kodierer in ng_tx_top, Port b frei fuer den Decoder (hier still gelegt).
// NG:     hnap_ilv_rom bleibt fuer den FEC-Job und die Steuerkanaele des Empfaengers (Port b); Port a ist still.
// NG:   - Alter Empfang und die Typen 11/12 (am Quelltext gelesen, nicht simuliert): hnap_slotctl_bs ueberspringt
// NG:     sie (e_chan = DATA | ULCTRL, hnap_slotctl_bs.v:340, 613-628: kein Lader-, Entzerrer- oder Backend-Auftrag);
// NG:     hnap_slotctl (UE) behandelt sie wie LEER (r_chan = 0, hnap_slotctl.v:249, 559-565: Lader und Entzerrer
// NG:     laufen je Symbol mit pilot = 0 aus der Tabelle, keine Zellen ins FIFO, kein Backend-Auftrag). Sync, DLCTRL,
// NG:     Sync-Info, ULCTRL und RA laufen unveraendert. Es gibt deshalb keine Datenauftraege mehr; die Eingaenge
// NG:     mcs_dl und ut_mcs der alten Kette liegen fest auf 0. Kopien ng_slotctl*/ng_rx_chain sind fuer M1 nicht noetig.
// NG:   - Zeit (einbau_plan.md §1.8): ant_stb -> tx_stb des Kerns 10 Takte (1 hnap_dbg + 4 hnap_timebase + 3 OFDM
// NG:     + 1 ng_txlp + 1 hnap_dbg; Vorlage 9), Vertrag "< 16 Takte, vor dem naechsten ant_stb" von ng_top haelt.
// NG:     Mit txlp_en = 1 kommt jedes Symbol (auch Praeambel und Steuerkanaele) 17 Abtastwerte spaeter (16 Gruppe
// NG:     G33 + 1 Vorausrechnung): LAT_LOOP misst das von selbst mit (erwartet 18 + 17 = 35), RX_OFFSET_SMP und
// NG:     UL_OFFSET_SMP stellt die Software wie bisher auf LAT_LOOP; PTT.tail >= 34 (32 Nachlauf G33 + 1 Auslauf W1
// NG:     + 1 Vorausrechnung) ist Sache der Software (Register PTT). Kein Festwert im RTL.
// NG: Im unveraenderten Text unten stehen hnap_core / hnap_top / hnap_tx_top / hnap_axil_regs fuer ihre ng_-Kopien;
// NG: "hnap_ilv_rom (a: TX, b: RX)" gilt nur noch fuer b, Port a (TX) hat jetzt ng_ldpc_rom.
// NG: Stand M2 (einbau_plan.md §4 Schritte A9/A10; ng/fpga/einbau_m2.md): NG-EMPFANG. Der Kopf oben beschreibt für
// NG: den Empfang noch den Stand M1; es gilt jetzt:
// NG:   - ng_rx_chain (Kopie von hnap_rx_chain) statt hnap_rx_chain: alter Empfang unverändert (Sync, RA, DLCTRL,
// NG:     Sync-Info, ULCTRL), daneben der NG-Zweig ng_rx_slot -> ng_ldpc_dec -> ng_rxq_pack, gesteuert von ng_rx_ctl.
// NG:     Stufe UE = UE_ID[11:8] (Unicast) bzw. NG_CFG[3:0] (Broadcast), Stufe BS = USERTAB.ul_stufe des Nutzers;
// NG:     die Abfrage der USERTAB (ut_user) kommt jetzt aus dem NG-Zweig.
// NG:   - ng_ldpc_rom Port b gehört dem Decoder in ng_rx_chain.
// NG:   - RXQ: drei Erzeuger, paketweise mit festem Vorrang alt (0xA5 der Empfangskette) > NG (0xA6) > TRACE.
// NG:   - CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA zählen die NG-Datenpakete (cnt_inc[0]/[1] aus ng_rx_chain); ein verlorener
// NG:     NG-Schlitz (Rückstau, Fensterfehler) setzt ERR_STATUS.budget (err_budget der Empfangskette).
// NG:   - Neue Tafeln (ng/rtl/rom): schlitz_vt, schlitz_v, schlitz_w64, schlitz_ab2/4/6/8; schlitz_ref und
// NG:     schlitz_pilot teilen sich Sender und Empfänger.
// C1: Stufe C, Meilenstein C1 – Zusammenbau (ng/fpga/einbau_plan_c.md §2.1 Nr. 10, §3; ng/fpga/c1_naht.md §1 Nr. 3,
// C1: §2); Änderungen mit "// C1:" markiert. Die Portliste des Kerns ist unverändert.
// C1:   - VERSION 0x0003_0000, FEATURES Bit 7 = Steuerworte (0xBF mit, 0xA3 ohne HNAP_DBG).
// C1:   - Schalter sw_en = NG_CFG[4] an ng_tx_top und ng_rx_chain; mit sw_en = 0 verhält sich der Kern bitgleich zum
// C1:     Stand M2 (neu sind dann nur die Register selbst und die Zähler CNT_VERLOREN_*).
// C1:   - Registerblock ↔ Sendekette: lat_sw0/1 (gelatchtes SW_TABp) → ng_tx_top.
// C1:   - Registerblock ↔ Empfangskette: lat_rxd0/1 (gelatchtes RX_DESCp), ng_ue_id (NG_UE_ID), ng_ktx_wr/_wdata/_clr
// C1:     (Schreiben von NG_KTX / NG_KTX_ST.clr) → ng_rx_chain; ktx_dtheta, ktx_n (Kontextregister) und cnt_ng
// C1:     (Zählerpulse 0x180 … 0x194) ← ng_rx_chain.
// C1:   - ue_u2_akt: ng_tx_top → ng_rx_chain (Klasse KU des Steuerbereichs).
// C1:   - ue_dlctrl/ue_dlctrl_stb kommen bei sw_en = 1 aus ng_sw_rx (Weiche in ng_rx_chain); Anschlüsse unverändert.
// C1:   - neue Tafeln (ng/rtl/rom): schlitz_form (FORM_FILE → ng_rx_slot/ng_eq), sw_perm (SWPERM_FILE → ng_sw_rx).
// C1:     symtab_ng2 (Steuerbereich DL 0–3) wählt, wer den Kern einbaut, über SYMTAB_FILE; die Vorgabe bleibt symtab_ng1.
// C2: Stufe C, Meilenstein C2 – Zusammenbau (Arbeitspaket C2.11; ng/fpga/einbau_plan_c.md §5.2, ng/fpga/c2_naht.md
// C2: §1 Nr. 4, 6, §3.1, §6); Änderungen mit "// C2:" markiert. Die Portliste des Kerns ist unverändert.
// C2:   - VERSION 0x0004_0000, FEATURES Bit 8 = ton_harq (0x1BF mit, 0x1A3 ohne HNAP_DBG).
// C2:   - Schalter (beide nur zusammen mit sw_en wirksam, hier verundet): harq_en = NG_CFG[5] & NG_CFG[4] → ng_rx_chain;
// C2:     ton_en = NG_CFG[6] & NG_CFG[4] → ng_tx_top und ng_rx_chain. Mit harq_en = ton_en = 0 verhält sich der Kern
// C2:     wie im Stand C1 (bis auf Wartezeiten des alten Empfangs durch den Rückweg (a), Kopf von ng_rx_chain.v).
// C2:   - Registerblock ↔ Sendekette: ue_ton (UE_TON) → ng_tx_top; ue_sr_done, ue_ton_st ← ng_tx_top.
// C2:   - Registerblock ↔ Empfangskette: ng_ton (NG_TON), ng_harq_clr (NG_HARQ.clr) → ng_rx_chain; ng_harq_st ←
// C2:     ng_rx_chain.
// C2:   - Sendekette ↔ Empfangskette: q_ok_stb/_slot/_sf (Prüfsumme eines DL-Datenpakets) ng_rx_chain → ng_tx_top;
// C2:     ue_t2_akt (Klasse KT) ng_tx_top → ng_rx_chain.
// C2:   - cnt_ng 8 bit an den Registerblock: [5:0] wie C1 und [7] cnt_komb aus ng_rx_chain (cnt_ng_rx),
// C2:     [6] = Ton erkannt (ng_rx_chain, BS) ODER Ton gesendet (cnt_ton_tx von ng_tx_top, UE) → CNT_TON.
// C2:   - Neuer Parameter TON_FILE (schlitz_ton.hex → ng_ofdm_tx in ng_tx_top und ng_ton_det in ng_rx_chain);
// C2:     NG_LDPC_H Vorgabe 8 (8 Pufferplätze, 16 RAMB36 im Decoder). Die Symboltafel symtab_ng3 (Typ 13 an UL 14
// C2:     und UL 30) lädt die Software, wenn sie ton_en setzt; SYMTAB_FILE bleibt symtab_ng1.hex (Naht §1 Nr. 2).
// C3: Stufe C, Meilenstein C3 – Zusammenbau Stufe 1 „T3“ (Arbeitspaket C3.15; ng/fpga/einbau_plan_c.md §5.3,
// C3: ng/fpga/c3_naht.md §0 Nr. 5, §1 Nr. 6, 8, §8.1, §18.2.1); Änderungen mit "// C3:" markiert. Die Portliste des
// C3: Kerns ist unverändert. Mit sw_en = 0 verhält sich der Kern wie im Stand C2 (bis auf VERSION/FEATURES); mit
// C3: sw_en = 1 tragen die Steuerworte den Kode T3 (ng_tbv in ng_rx_chain; die Ringe liefert die Software).
// C3:   - VERSION 0x0005_0000, FEATURES Bit 10 = c3 (0x5BF mit, 0x5A3 ohne HNAP_DBG; gilt für die Stufen 1 und 2).
// C3:   - Registerblock (C3.5): ng_ue_id 19 bit ([18] sb_lesen) → ng_rx_chain; lat_sw0/1 28 bit ([19] sb_valid,
// C3:     [27:20] sb_l) → ng_tx_top. Die Eingänge sync_st, sync_cfo_roh, cnt_sy liegen in Stufe 1 auf 0 (ng_slotctl
// C3:     kommt mit Stufe 2), die Ausgänge ng_sync und ng_sync_neu bleiben offen: NG_SYNC lässt sich schreiben und
// C3:     lesen, wirkt aber nicht; SYNC_ST, SYNC_CFO_ROH und CNT_SYNC_* lesen 0.
// C3:   - Sendekette (C3.10): neue Ausgänge ue_u1_akt und cnt_sb_tx von ng_tx_top, in Stufe 1 im Sammelnetz. Die Kanäle
// C3:     Systemblock und Anfrage sind angeschlossen (lat_sw 28 bit, ue_rach), senden aber erst mit einer Symboltafel
// C3:     mit Einträgen der Art 2/3 (symtab_ng4, Stufe 2); mit symtab_ng1 … ng3 bleibt der Sendestrom der des Stands C2
// C3:     (der alte RA-Auftrag kommt drei Symbole später, Kopf von ng_tx_ctl.v).
// C3:   - Parameter: SWPERM_FILE Vorgabe sw_perm3.hex (Tafel T3 von ng_sw_rx; war sw_perm.hex); neu TON_RING_REGEL
// C3:     (Vorgabe 1 = Stand C2) → ng_rx_chain → ng_ton_det.RING_REGEL. TON_FILE und SYMTAB_FILE bleiben.
// C3:   - Unverändert in Stufe 1: sw_en = NG_CFG[4] als Schalter, harq_en/ton_en mit sw_en verundet, die Quellen von
// C3:     IRQ_STATUS und cnt_inc, hnap_ilv_rom und der FEC-Job (hat hnap_viterbi27 in u_rx.u_be wieder allein).
// C3: STUFE 2 (C3.17, Naht §18.2.2) ändert hier: ng_sync/ng_sync_neu an ng_rx_chain, sync_st/sync_cfo_roh/cnt_sy von
// C3: dort, ue_u1_akt an ng_rx_chain, cnt_sb_tx und ue_ra_done in cnt_inc, IRQ_STATUS[3], sw_en fest 1, harq_en/ton_en
// C3: ohne die Verundung, TON_FILE und TON_RING_REGEL.
// C3: STUFE 3 „Abbau“ (C3.19, Naht §8.3, §9): FEATURES 0x59B mit, 0x583 ohne HNAP_DBG ([5] NG und [2] FEC-Job 0).
// C4 (C4.10, c4_naht.md §0 Nr. 11, §6): VERSION 0x0006_0000, FEATURES + Bit 9 stell (0x79B mit, 0x783 ohne HNAP_DBG). Die
// C4: neuen Anschlüsse von u_regs sind vorläufig belegt (Ausgänge -> unused_c4, Eingänge 0); ng_ue_id und ue_ton gehen
// C4: mit [18:0] bzw. [9:0] weiter wie in C3. Die Verdrahtung mit ng_stell und ng_ctx_ram folgt im Zusammenbau.
// C4.14 (Zusammenbau, c4_naht.md §4.5, §5.3): u_stell (ng_stell) vor u_tb (TIMING_ADVANCE heißt hier jetzt ta_alt),
// C4.14: pegel an u_tx, neuer Ausgang ta_frac an ng_top; u_rx mit u_ctx (ng_ctx_ram). Sondierung und Gruppe (lat_sond0/1,
// C4.14: ng_ue_id[24:20], ue_ton[10], ue_sond_*) sind angeschlossen (Schritt B4 von C4b); NG_UE_ID[19] ist frei.
// C3: Entfernt: hnap_ilv_rom u_ilv (Parameter ILV_FILE), die Netze der entfallenen Register (UE_ID, BS_SYNCINFO,
// C3: UE_SYNCINFO, ASSIGNp, UE_ULCTRL, UE_DLCTRL*, CTX_CMD, FEC_JOB, USERTAB) und der alten Kanäle (lat_assign0/1,
// C3: lat_ulctrl, lat_ucslot, bs_syncinfo), der Fensteranschluss CTX und der FEC-Anschluss x_* zwischen hnap_dbg und
// C3: ng_rx_chain. hnap_dbg bleibt unverändert (fpga_ng/rtl): FEC-Job mit fec_job = 0, fec_start = 0 und ohne Dekoder
// C3: (x_job_ready = 0), die Fenster FEC_IN/FEC_OUT beantwortet die Lücke (lesen 0, Schreiben ohne Wirkung).
// C3: Parameter P, PROJ_FILE, PN_FILE, FITW_FILE, SOFTTAB*_FILE, QPSK_FILE … QAM256_FILE entfallen; SYMTAB_FILE =
// C3: symtab_ng4.hex. Pakete 0xA5 kommen nicht mehr (rxc_wr_valid = 0), der RXQ-Arbiter bleibt.
//
// Zusammenbau aller Kernmodule bei 256 kS/s. hnap_top (rtl/hnap_top.v) legt den Plattformrand darum
// (Ratenwandler, Async-FIFOs, l_clk-Logik, Messregister); Testbenches ohne Ratenwandler instanziieren
// hnap_core direkt (Strobe-Vertrag 128 / 390-391, PLAN §1 Regel 5, AP-40 Nr. 5).
//
//   hnap_axil_regs (REG, TXMEM, USERTAB, Commit/Latch, IRQ)  <- AXI4-Lite
//     Fensterbus xb_*: SYMTAB (beide hnap_symtab-Instanzen), CTX (hnap_rx_chain), FEC_IN/FEC_OUT/RXRING/
//     TXRING (hnap_dbg), alle uebrigen Adressen (Luecken) beantwortet hnap_core selbst (OKAY, lesen 0).
//   hnap_dbg (Generic HNAP_DBG): ant_* -> smp_stb_o (einzige Quelle des Abtasttakts) -> hnap_timebase
//   hnap_timebase: tb_stb, t_abs, Zeitlinien tx/rx/pt/lt; Epoche = TB_SET_EPOCH (Register) ODER PL-Sync
//   hnap_tx_top (Sendekette, Sende-Symboltabelle, PTT)  -> txp_* -> hnap_dbg -> tx_* (an hnap_rate_tx)
//   hnap_rx_chain (Empfangskette BS/UE) mit Empfangs-Symboltabelle (role_ue = role_rx), hnap_ilv_rom (a: TX,
//     b: RX), hnap_rxq (Schreibseite paketweise: Empfangskette vor TRACE)
//
// Festlegungen (docs/abweichungen/ap40.md):
//   - Teil-Resets: hnap_timebase rst|CTRL.rst_tb, hnap_tx_top rst|CTRL.rst_tx, hnap_rx_chain und hnap_rxq
//     rst|CTRL.rst_rx; Register, hnap_dbg, Empfangs-Symboltabelle und Interleaver-ROM nur rst.
//   - SYMTAB (ARCH §6.8 N9/§17 W2): Schreiben an beide Instanzen, gelesen wird die Empfangs-Instanz; bei
//     CTRL.rst_tx = 1 wird das Fenster nicht angelegt (sonst liefen die Tabellen auseinander) -> SLVERR.
//   - SYNC_THR (ARCH §17 W3): Format unveraendert (u16.6 quadriert); die PL rechnet je Feld
//     thr = floor(sqrt(v * 2^26)) (u21.16), die Vorgabecodes 32 113 / 23 593 stehen fuer die Model-Konstanten
//     1 468 006 / 1 258 291 (22,4 und 19,2 exakt, ARCH §8.2).
//   - Gekreuzte Rollen UE-TX/BS-RX (role_tx = 1, role_rx = 0): die Sendezeitbasis haengt dann nicht an einer
//     Epoche (hnap_timebase: tx = M - 34*68 + UL_OFFSET_SMP + TA), hnap_tx_top bekommt epoch_valid = 1.
//   - LAT_LOOP (ARCH §6.7, §8.2): gekreuzt BS-TX/UE-RX (role_tx = 0, role_rx = 1): mit jedem Epochenbefehl des
//     PL-Sync LAT_LOOP = epoch_t - t_abs(Beginn TX-Symbol 62 von Subframe 0) des letzten Frames, in
//     Abtastwerten (32 bit). In den anderen Rollen bleibt der Wert stehen.
//   - Interrupt-/Fehlerquellen: err_in[2] afifo_rx_ovf, [3] afifo_tx_unf, [4] tx_sat (Sendekette | Ratenwandler),
//     [5] ring_ovr, [6] lclk_stopped, [7] budget (Sende-, Empfangskette, hnap_dbg, Plattformrand).
//   - UE_ID.associated = 0: die Empfangskette bekommt die Nutzernummer 1 (USER_BROADCAST), wertet das DLCTRL also
//     wie die Referenz mit userid = -1 aus (nur Broadcast; sonst gaelten unbelegte Slots, Nibble 0, als eigene).
//   - TRACE-Abgriffe: hnap_rx_chain fuehrt keine heraus; die Eingaenge von hnap_trace liegen auf 0.
//   - Ausfallueberwachung der Zeitbasis: hnap_timebase hat keinen Eingang lost_hold (ap32.md §3); stall_active
//     von hnap_dbg bleibt offen (OFFEN, ap40.md).
`timescale 1ns/1ps
`default_nettype none

module ng_core #(                                           // NG: Modulname
    parameter        HNAP_DBG        = 1,
    parameter [31:0] VERSION         = 32'h0006_0000,       // NG: war 32'h0001_0040; C1: war 32'h0002_0000; C2: war 32'h0003_0000; C3: war 32'h0004_0000; C4: war 32'h0005_0000
    parameter        LOST_CLKS       = 4096,
    parameter        STALL_CPS       = 128,
    // ROM-Dateien (bloss Dateinamen; Simulation setzt Pfade, Synthese traegt die Dateien als Quellen ein)
    parameter        SYMTAB_FILE     = "symtab_ng4.hex",    // NG: war symtab_v1.hex (ng/rtl/rom); C3 Stufe 3: war symtab_ng1.hex
    parameter        MAP_FILE        = "schlitz_map.hex",   // NG: ng_mapper
    parameter        REF_FILE        = "schlitz_ref.hex",   // NG: ng_ofdm_tx
    parameter        NGPILOT_FILE    = "schlitz_pilot.hex", // NG: ng_ofdm_tx
    parameter        G33_FILE        = "schlitz_g33.hex",   // NG: ng_txlp
    parameter        PEGEL_FILE      = "schlitz_pegel.hex", // C4.9: ng_txlp (Sendeverstärkung)
    parameter        KANTEN_FILE     = "ldpc_kanten.hex",   // NG: ng_ldpc_rom
    parameter        TABELLE_FILE    = "ldpc_tabelle.hex",  // NG: ng_ldpc_rom
    parameter        VT_FILE         = "schlitz_vt.hex",    // NG: ng_ref_est (M2)
    parameter        V_FILE          = "schlitz_v.hex",     // NG: ng_wiener (M2)
    parameter        W64_FILE        = "schlitz_w64.hex",   // NG: ng_wiener (M2)
    parameter        AB2_FILE        = "schlitz_ab2.hex",   // NG: ng_demap_ml (M2)
    parameter        AB4_FILE        = "schlitz_ab4.hex",   // NG: ng_demap_ml (M2)
    parameter        AB6_FILE        = "schlitz_ab6.hex",   // NG: ng_demap_ml (M2)
    parameter        AB8_FILE        = "schlitz_ab8.hex",   // NG: ng_demap_ml (M2)
    parameter        FORM_FILE       = "schlitz_form.hex",  // C1: ng_rx_slot/ng_eq (Form 1)
    parameter        SWPERM_FILE     = "sw_perm3.hex",      // C1: ng_sw_rx; C3: Tafel T3 (war sw_perm.hex)
    parameter        TON_FILE        = "schlitz_ton4.hex",  // C2: ng_ofdm_tx, ng_ton_det (Tontafel); C3 Stufe 2: Tafel 4 (war schlitz_ton.hex)
    parameter integer TON_RING_REGEL = 2,                   // C3: ng_ton_det.RING_REGEL; Stufe 2: Regel 2 (war 1 = Stand C2)
    parameter integer NG_LDPC_H      = 8,                   // NG: Pufferplätze des LDPC-Decoders; C2: 8 (war 1)
    parameter integer NG_N0_KORR_UE  = 0,                   // NG: Zuschlag zur Schlitzlage am UE in Abtastwerten
    parameter integer NG_N0_KORR_BS  = 0,                   // NG: ebenso an der BS (einbau_m2.md §2)
    parameter        S0_FILE         = "s0_sign.hex",
    parameter        S1_FILE         = "s1_sign.hex",
    parameter        TXTW_FILE       = "twiddle64_tx_s20p18.hex",
    parameter        PRE_FILE        = "preamble_i16.hex",
    parameter        SIN_FILE        = "sin1024.hex",
    parameter        RXTW_FILE       = "twiddle64.hex",
    parameter        W_FILE          = "s0_weight.hex"      // C3 Stufe 3: ILV_FILE, SOFTTAB*, PROJ, PN, FITW, QPSK … QAM256 entfallen
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1

    // ---- AXI4-Lite (18 bit Adresse, 256 KiB) ---------------------------------------------------------------
    input  wire [17:0]        s_axi_awaddr,
    input  wire               s_axi_awvalid,
    output wire               s_axi_awready,
    input  wire [31:0]        s_axi_wdata,
    input  wire [3:0]         s_axi_wstrb,
    input  wire               s_axi_wvalid,
    output wire               s_axi_wready,
    output wire [1:0]         s_axi_bresp,
    output wire               s_axi_bvalid,
    input  wire               s_axi_bready,
    input  wire [17:0]        s_axi_araddr,
    input  wire               s_axi_arvalid,
    output wire               s_axi_arready,
    output wire [31:0]        s_axi_rdata,
    output wire [1:0]         s_axi_rresp,
    output wire               s_axi_rvalid,
    input  wire               s_axi_rready,
    output wire               irq_o,

    // ---- Abtastwerte 256 kS/s ------------------------------------------------------------------------------
    input  wire               ant_stb,          // hnap_rate_rx.smp_stb (Antenne)
    input  wire signed [15:0] ant_i,            // s16.15, stehen bis zum naechsten ant_stb
    input  wire signed [15:0] ant_q,
    output wire               tx_stb,           // -> hnap_rate_tx.smp_stb
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,
    output wire               ptt_o,

    // ---- Plattformrand (hnap_top) ---------------------------------------------------------------------------
    output wire               rf_enable,        // CTRL[0]
    output wire               rst_fifo,         // CTRL[11]
    output wire [4:0]         rate_shift_rx,    // RATE_SHIFT[4:0]
    output wire [4:0]         rate_shift_tx,    // RATE_SHIFT[12:8]
    input  wire               pf_lclk_alive,    // STATUS[0]
    input  wire [31:0]        pf_stat_lclk_hz,  // STAT_LCLK_HZ
    input  wire [17:0]        pf_stat_strobe,   // STAT_STROBE
    input  wire               pf_err_rx_ovf,    // Puls -> ERR_STATUS.afifo_rx_ovf
    input  wire               pf_err_tx_unf,    // Puls -> ERR_STATUS.afifo_tx_unf
    input  wire               pf_err_tx_sat,    // Puls -> ERR_STATUS.tx_sat (Ratenwandler TX)
    input  wire               pf_err_lclk_stop, // Puls -> ERR_STATUS.lclk_stopped
    input  wire               pf_err_budget,    // Puls -> ERR_STATUS.budget (err_ovr der Ratenwandler)
    output wire [2:0]         ta_frac,          // C4.14: u_stell.ta_frac -> ng_top (Bruchteil des Zeitvorhalts, c4_naht.md §5.4)
    // ---- C4q: Spitzenbegrenzung ng_spitze in ng_top (Fenster SPITZE 0x04000) ----------------------------------
    output wire               sp_en,            // Steuerwort [0]
    output wire               sp_tab_we,        // ein Takt je geschriebenem Tafelwort
    output wire [8:0]         sp_tab_addr,
    output wire [15:0]        sp_tab_data,
    input  wire [15:0]        sp_cnt_gipfel,
    input  wire [7:0]         sp_cnt_verw,
    // ---- C4r: Vorverzerrung ng_vorverz in ng_top (Fenster VORVERZ 0x05000) ------------------------------------
    output wire               vv_en,            // Steuerwort [0]
    output wire               vv_tab_we,        // ein Takt je geschriebenem Tafelwort
    output wire [8:0]         vv_tab_addr,
    output wire [31:0]        vv_tab_data,      // [31:16] gr, [15:0] gi
    output wire               vv_sat_clr,       // ein Takt je Schreiben des Steuerworts
    input  wire               vv_sat
);
    /* verilator lint_off PINCONNECTEMPTY */   // offene Diagnose-/Beobachtungsausgaenge sind gewollt

    localparam [20:0] THR_DET_M  = 21'd1468006;    // round(22,4 * 2^16), model/hnap_fxp/sync.py
    localparam [20:0] THR_SYNC_M = 21'd1258291;    // round(19,2 * 2^16)
    localparam [15:0] THR2_DET_R  = 16'd32113;     // Resetcode SYNC_THR[15:0]  (501,76 * 64, ARCH §8.2)
    localparam [15:0] THR2_SYNC_R = 16'd23593;     // Resetcode SYNC_THR[31:16] (368,64 * 64)
    localparam [31:0] FEATURES = (HNAP_DBG != 0) ? 32'h0000_1F9B : 32'h0000_1F83;      // C4r: + Bit 12 vorverz (war F9B / F83); C4q: + Bit 11 spitze (war 79B / 783)
    // FEATURES früher: NG: + Bit 5 (war 1F / 03); C1: + Bit 7 (war 3F / 23); C2: + Bit 8 (war BF / A3); C3: + Bit 10 (war 1BF / 1A3); C3 Stufe 3: ohne [5], [2] (war 5BF / 5A3); C4: + Bit 9 stell (war 59B / 583)
                                                   // [0] TX [1] RX [2] FEC-Job (Stufe 3: 0) [3] Ringe [4] Loop [5] NG (Stufe 3: 0) [6] TRACE [7] Steuerworte (C1) [8] ton_harq (C2) [9] stell (C4) [10] c3 (C3) [11] spitze (C4q) [12] vorverz (C4r)

    // =====================================================================================================
    // Registerblock
    // =====================================================================================================
    wire        xb_req, xb_we, xb_ack;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata, xb_rdata;
    wire [3:0]  xb_wstrb;
    wire [12:0] rxq_level;
    wire [31:0] rxq_rdata;
    wire        rxq_pop, rxq_ovf;
    wire        txm_en, txm_par, txm_valid;
    wire [1:0]  txm_slot;
    wire [8:0]  txm_idx;
    wire [7:0]  txm_byte;
    wire [11:0] ctrl;
    wire [1:0]  role;
    wire [8:0]  compat;
    wire [4:0]  rxsel;
    wire [11:0] loop_delay;
    wire [31:0] loop_cfo;
    wire [15:0] loop_gain;
    wire [12:0] rate_shift;
    wire [15:0] rx_offset_smp, ul_offset_smp;
    wire [12:0] timing_advance;                     // C4.14: von u_stell an hnap_timebase
    wire [12:0] ta_alt;                             // C4.14: TIMING_ADVANCE vom Register (war timing_advance) -> u_stell
    wire [28:0] sched;
    wire [26:0] ptt_cfg;
    wire [31:0] sync_thr;
    wire [16:0] ue_rach;
    wire [4:0]  ring_ctrl;
    wire [7:0]  trace_sel;
    wire [9:0]  ng_cfg;                             // NG: NG_CFG: [3:0] bc_stufe, [8] win_en, [9] txlp_en; C1: [4] sw_en
    wire [18:0] ng_ue_id;                           // C1: NG_UE_ID {bc, associated, ek[15:0]}; C3: 19 bit, [18] sb_lesen
    wire        ng_ktx_wr, ng_ktx_clr;              // C1: Pulse NG_KTX geschrieben / NG_KTX_ST.clr
    wire [31:0] ng_ktx_wdata;                       // C1
    wire [31:0] ktx_dtheta;                         // C1: Kontextregister der Empfangskette (-> NG_KTX)
    wire [3:0]  ktx_n;                              // C1: (-> NG_KTX_ST[3:0])
    wire [3:0]  ktx_m;                              // C4.14: u_rx -> NG_KTX_ST[7:4]
    wire [5:0]  ktx_idx_akt;                        // C4.14: u_rx -> NG_KTX_ST[27:22]
    wire [1:0]  cnt_c4_rx;                          // C4.14: u_rx -> CNT_SOND, CNT_KTX_NEU
    wire        ue_sond_done, ue_sond_st, ue_sond_akt;  // C4.14: u_tx -> u_regs (UE_TON.sond, CNT_SOND, UE_TON[30]), u_rx
    wire [15:0] ng_ta_ist;                          // C4.14: u_stell -> regs
    wire [6:0]  ng_pegel_ist, pegel;                // C4.14: u_stell -> regs, u_tx
    wire        stell_wirksam, stell_done;          // C4.14: u_stell -> regs
    wire [7:0]  cnt_ng;                             // C1: Zählerpulse (0x180 … 0x194); C2: 8 bit, + [6] CNT_TON 0x198, [7] CNT_HARQ_KOMB 0x19C
    wire [7:0]  cnt_ng_rx;                          // C2: Zählerpulse der Empfangskette ([6] Ton erkannt, [7] Kombination)
    wire [23:0] ng_ton;                             // C2: NG_TON {xm[7:0], xn[7:0], c16[7:0]}
    wire        ng_harq_clr;                        // C2: Puls NG_HARQ.clr
    wire        ue_sr_done;                         // C2: ng_tx_top: SR in ein Tonsymbol aufgenommen (löscht UE_TON.sr)
    wire [13:0] ue_ton_st;                          // C2: ng_tx_top: {t1_sr, t1_q[3:0], t2_sr, t2_q[7:0]} (-> UE_TON[29:16])
    wire [23:0] ng_harq_st;                         // C2: ng_rx_chain: {gilt, bekannt, ndi} (-> NG_HARQ[23:0])
    wire        q_ok_stb;                           // C2: ng_rx_chain -> ng_tx_top: DL-Datenpaket Typ 0 mit crc_ok = 1
    wire [1:0]  q_ok_slot;                          // C2
    wire [2:0]  q_ok_sf;                            // C2
    wire        ue_t2_akt;                          // C2: ng_tx_top -> ng_rx_chain (Klasse KT)
    wire        cnt_ton_tx;                         // C2: ng_tx_top: je gesendetem Ton ein Puls
    wire        harq_en = ng_cfg[5];                // C2: NG_CFG.harq_en; C3 Stufe 2: ohne Verundung mit sw_en (fest 1)
    wire        ton_en  = ng_cfg[6];                // C2: NG_CFG.ton_en; C3 Stufe 2: ebenso
    wire [11:0] ng_sync;                            // C3: NG_SYNC -> ng_rx_chain (ng_slotctl, ng_rx_ctl)
    wire        ng_sync_neu;                        // C3: Puls -> ng_rx_chain (ng_slotctl)
    wire [26:0] sync_st;                            // C3: ng_rx_chain (ng_slotctl) -> SYNC_ST
    wire [31:0] sync_cfo_roh;                       // C3: ebenso -> SYNC_CFO_ROH
    wire [4:0]  cnt_sy;                             // C3: ebenso -> CNT_SYNC_*
    wire [9:0]  cnt_inc_rx;                         // C3: cnt_inc von ng_rx_chain (ohne die Pulse von ng_tx_top)
    wire [27:0] lat_sw0, lat_sw1;                   // C1: gelatchtes SW_TAB0/1; C3: 28 bit
    wire [63:0] lat_rxd0, lat_rxd1;                 // C1: gelatchtes {RX_DESCp_HI, RX_DESCp_LO}
    wire        ue_u2_akt;                          // C1: ng_tx_top -> ng_rx_chain
    wire        ue_u1_akt;                          // C3: ng_tx_top -> ng_rx_chain (ab Stufe 2)
    wire        cnt_sb_tx;                          // C3: ng_tx_top: Systemblock gesendet (cnt_inc[4] ab Stufe 2)
    wire        tb_set_epoch_stb;
    wire [47:0] tb_set_epoch;
    wire        lat_stb, lat_par, lat_last, lat_need;          // C3 Stufe 3: ohne lat_ucslot
    wire [5:0]  lat_mask;
    wire [31:0] lat_desc0, lat_desc1;
    wire [1:0]  commit_pending;
    wire        ue_ra_done;

    // Zustand / Ereignisse
    wire        st_synced, st_synced_once, ptt_state;
    wire [7:0]  st_sync_state, st_s1_tries;
    wire [31:0] tb_tx, tb_rx;
    wire [47:0] t_abs;
    wire [31:0] ue_dlctrl;                          // C3 Stufe 3: ohne ue_syncinfo, ue_dlctrl_raw0/1
    wire        ue_dlctrl_stb;
    wire [31:0] ring_wptr;
    wire [31:0] sync_cfo, sync_t;
    wire [37:0] sync_e;
    reg  [31:0] lat_loop_r;
    wire        ev_rach, ev_sync_gain, ev_sync_loss, ev_trig;
    wire        smp_tick, sf_tick;
    wire [7:2]  err_in;
    wire [9:0]  cnt_inc;
    wire        tb_lost;
    // C4 (C4.10): neue Anschlüsse von u_regs, vorläufig belegt - die Ausgänge gehen in das Sammelnetz unused_c4, die
    // Eingänge liegen auf Ruhewerten; die Verdrahtung mit ng_stell und ng_ctx_ram kommt mit dem Zusammenbau (C4, Schritt 7)
    wire [24:0] ng_ue_id_c4;                        // C4: NG_UE_ID 25 bit; [18:0] -> ng_ue_id, [24:19] noch frei
    wire [10:0] ue_ton_c4;                          // C4: UE_TON {sond, srton[5:0], qart[1:0], sr_t1, sr} -> u_tx (C4.14: ganz)
    wire [11:0] ng_ktx_cfg;
    wire [63:0] ng_mittel;
    wire [6:0]  lat_sond0, lat_sond1;
    wire [15:0] ng_ta_soll;
    wire [6:0]  ng_pegel_soll;
    wire [19:0] ng_stell_ab;
    wire [5:0]  ng_ktx_idx;
    wire        ng_stell_wr, ta_alt_wr, ng_ktx_hg_neu, ng_ktx_alle;
    assign ng_ue_id = ng_ue_id_c4[18:0];

    ng_axil_regs #(.VERSION(VERSION), .FEATURES(FEATURES), .XB_TIMEOUT(8'd255)) u_regs (       // NG: ng_axil_regs
        .clk(clk), .rst(rst),
        .s_axi_awaddr(s_axi_awaddr), .s_axi_awvalid(s_axi_awvalid), .s_axi_awready(s_axi_awready),
        .s_axi_wdata(s_axi_wdata), .s_axi_wstrb(s_axi_wstrb), .s_axi_wvalid(s_axi_wvalid),
        .s_axi_wready(s_axi_wready), .s_axi_bresp(s_axi_bresp), .s_axi_bvalid(s_axi_bvalid),
        .s_axi_bready(s_axi_bready), .s_axi_araddr(s_axi_araddr), .s_axi_arvalid(s_axi_arvalid),
        .s_axi_arready(s_axi_arready), .s_axi_rdata(s_axi_rdata), .s_axi_rresp(s_axi_rresp),
        .s_axi_rvalid(s_axi_rvalid), .s_axi_rready(s_axi_rready),
        .irq_o(irq_o),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .rxq_level(rxq_level), .rxq_rdata(rxq_rdata), .rxq_pop(rxq_pop), .rxq_ovf(rxq_ovf),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(rxsel), .loop_delay(loop_delay),
        .loop_cfo(loop_cfo), .loop_gain(loop_gain), .rate_shift(rate_shift),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(ta_alt),   // C4.14: ta_alt
        .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(sync_thr), .ue_rach(ue_rach),                   // C3 Stufe 3: ohne ue_id, bs_syncinfo
        .ring_ctrl(ring_ctrl), .trace_sel(trace_sel),                                           // C3 Stufe 3: ohne fec_job
        .ng_cfg(ng_cfg),                                                                        // NG
        .ng_ue_id(ng_ue_id_c4),                                                                 // C1; C4: 25 bit
        .ue_ton(ue_ton_c4), .ng_ton(ng_ton),                                                    // C2; C4: 11 bit
        .ng_sync(ng_sync),                                                                      // C3: Stufe 2: -> ng_rx_chain (ng_slotctl, ng_rx_ctl)
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),
        .ng_ktx_wr(ng_ktx_wr), .ng_ktx_wdata(ng_ktx_wdata), .ng_ktx_clr(ng_ktx_clr),            // C1
        .ng_harq_clr(ng_harq_clr),                                                              // C2
        .ng_sync_neu(ng_sync_neu),                                                              // C3: Stufe 2: -> ng_rx_chain (ng_slotctl)
        .ng_ktx_cfg(ng_ktx_cfg), .ng_mittel(ng_mittel), .ng_ta_soll(ng_ta_soll),                // C4: vorläufig offen (unused_c4)
        .ng_pegel_soll(ng_pegel_soll), .ng_stell_ab(ng_stell_ab), .ng_ktx_idx(ng_ktx_idx),
        .ng_stell_wr(ng_stell_wr), .ta_alt_wr(ta_alt_wr), .ng_ktx_hg_neu(ng_ktx_hg_neu),
        .ng_ktx_alle(ng_ktx_alle), .lat_sond0(lat_sond0), .lat_sond1(lat_sond1),
        .ue_sond_done(ue_sond_done), .stell_done(stell_done),                                   // C4.14: von u_tx
        .ng_ta_ist(ng_ta_ist), .ng_pegel_ist(ng_pegel_ist), .stell_wirksam(stell_wirksam), .ue_sond_st(ue_sond_st),
        .ktx_m(ktx_m), .ktx_idx_akt(ktx_idx_akt),                                               // C4.14: von u_rx (u_ctx)
        .sf_tick(sf_tick), .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),
        .lat_last(lat_last), .lat_need(lat_need),                                               // C3 Stufe 3: ohne lat_ucslot
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),                                           // C3 Stufe 3: ohne lat_assign0/1, lat_ulctrl
        .lat_sw0(lat_sw0), .lat_sw1(lat_sw1), .lat_rxd0(lat_rxd0), .lat_rxd1(lat_rxd1),         // C1
        .commit_pending(commit_pending), .commit_open(), .ue_ra_done(ue_ra_done),
        .ue_sr_done(ue_sr_done),                                                                // C2
        .st_lclk_alive(pf_lclk_alive), .st_synced(st_synced), .st_synced_once(st_synced_once),
        .st_timebase_lost(tb_lost), .st_ptt(ptt_state), .st_sync_state(st_sync_state),
        .st_s1_tries(st_s1_tries), .tb_tx(tb_tx), .tb_rx(tb_rx), .t_abs(t_abs),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),                                   // C3 Stufe 3: ohne ue_syncinfo, raw0/1
        .ring_wptr(ring_wptr), .sync_cfo(sync_cfo), .sync_e(sync_e), .sync_t(sync_t),             // C3 Stufe 3: ohne fec_done/_crc_ok
        .lat_loop(lat_loop_r), .stat_lclk_hz(pf_stat_lclk_hz), .stat_strobe(pf_stat_strobe),
        .ktx_dtheta(ktx_dtheta), .ktx_n(ktx_n),                                                 // C1
        .ue_ton_st(ue_ton_st), .ng_harq_st(ng_harq_st),                                         // C2
        .sync_st(sync_st), .sync_cfo_roh(sync_cfo_roh),                                         // C3: Stufe 2: von ng_rx_chain (ng_slotctl)
        .ev_rach(ev_rach), .ev_sync_gain(ev_sync_gain), .ev_sync_loss(ev_sync_loss),
        .ev_smp_tick(smp_tick), .ev_trig(ev_trig), .err_in(err_in), .cnt_inc(cnt_inc),
        .cnt_ng(cnt_ng),                                                                        // C1; C2: 8 bit
        .cnt_sy(cnt_sy),                                                                        // C3: Stufe 2: von ng_rx_chain (ng_slotctl); Stufe 3: ohne vit_qlevel
        .cnt_c4({cnt_c4_rx[1], cnt_c4_rx[0] | ue_sond_done})                                    // C4.14: {cnt_neu, ev_sond ∨ ue_sond_done} (§17 B22)
    );
    // C4: Sammelnetz der Ausgänge von u_regs ohne Abnehmer (NG_UE_ID[19] ist frei)
    wire unused_c4 = &{1'b0, ng_ue_id_c4[19]};                                         // C4.14: Sondierung/Gruppe angeschlossen

    // C2: CNT_TON zählt an der BS die erkannten (ng_ton_det), am UE die gesendeten Töne (ng_tx_ctl) – ein Gerät hat
    // C2: eine Rolle, die beiden Pulse kommen nie zusammen (Naht §3.1, §6)
    assign cnt_ng = {cnt_ng_rx[7], cnt_ng_rx[6] | cnt_ton_tx, cnt_ng_rx[5:0]};                  // C2

    assign rf_enable     = ctrl[0];
    assign rst_fifo      = ctrl[11];
    assign rate_shift_rx = rate_shift[4:0];
    assign rate_shift_tx = rate_shift[12:8];

    wire rst_tb = rst | ctrl[10];
    wire rst_tx = rst | ctrl[8];
    wire rst_rx = rst | ctrl[9];

    // =====================================================================================================
    // Debug-Infrastruktur (liefert den Abtasttakt)
    // =====================================================================================================
    wire               smp_stb;
    wire signed [15:0] rx_i, rx_q;
    wire               tb_stb, tb_valid;
    wire [15:0]        rx_frame;
    wire [2:0]         rx_sf;
    wire               txp_stb;
    wire signed [15:0] txp_i, txp_q;
    wire               dbg_err_ring, dbg_err_budget, dbg_xb_hit, dbg_xb_ack;
    wire [31:0]        dbg_xb_rdata;
    wire               dbg_xb_req;                  // C3 Stufe 3: Fensterbus an hnap_dbg ohne FEC_IN/FEC_OUT
    wire               tr_wr_valid, tr_wr_ready, tr_wr_last;
    wire [31:0]        tr_wr_data;
    wire [6:1]         trig_src;

    hnap_dbg #(.HNAP_DBG(HNAP_DBG), .STALL_CPS(STALL_CPS), .POST(4096), .ROM_FILE(SIN_FILE)) u_dbg (
        .clk(clk), .rst(rst),
        .ant_stb(ant_stb), .ant_i(ant_i), .ant_q(ant_q),
        .smp_stb_o(smp_stb), .rx_i(rx_i), .rx_q(rx_q),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .tb_lost(tb_lost), .t_abs(t_abs[31:0]),
        .rx_frame(rx_frame), .rx_sf(rx_sf),
        .txp_stb(txp_stb), .txp_i(txp_i), .txp_q(txp_q),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q),
        .rxsel(rxsel), .loop_delay(loop_delay), .loop_cfo(loop_cfo), .loop_gain(loop_gain),
        .ring_ctrl(ring_ctrl), .fec_job(6'd0), .fec_start(1'b0), .trace_sel(trace_sel),           // C3 Stufe 3: FEC-Job still
        .trig_src(trig_src), .ring_wptr(ring_wptr), .fec_done(), .fec_crc_ok(),
        .fec_busy(), .ev_trig(ev_trig), .err_ring_ovr(dbg_err_ring), .err_budget(dbg_err_budget),
        .stall_active(),
        .xb_req(dbg_xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),   // C3 Stufe 3: dbg_xb_req
        .xb_hit(dbg_xb_hit), .xb_ack(dbg_xb_ack), .xb_rdata(dbg_xb_rdata),
        .x_job_valid(), .x_job_ready(1'b0), .x_job_nsteps(), .x_job_punct(),                    // C3 Stufe 3: kein Dekoder (u_be entfernt)
        .x_sb_re(1'b0), .x_sb_idx(12'd0), .x_sb_valid(), .x_sb_data(), .x_rom_en(), .x_rom_mcs(), .x_rom_i(),
        .x_rom_tab(12'd0), .x_out_valid(1'b0), .x_out_data(8'd0), .x_out_last(1'b0), .x_out_ready(),
        .t1_valid(1'b0), .t1_first(1'b0), .t1_last(1'b0), .t1_data(8'd0), .t1_meta(9'd0),
        .t2_valid(1'b0), .t2_first(1'b0), .t2_last(1'b0), .t2_data(32'd0), .t2_meta(9'd0),
        .t3_valid(1'b0), .t3_first(1'b0), .t3_last(1'b0), .t3_data(32'd0), .t3_meta(9'd0),
        .t4_valid(1'b0), .t4_first(1'b0), .t4_last(1'b0), .t4_data(32'd0), .t4_meta(9'd0),
        .rxq_wr_valid(tr_wr_valid), .rxq_wr_ready(tr_wr_ready), .rxq_wr_data(tr_wr_data),
        .rxq_wr_last(tr_wr_last), .trace_busy()
    );

    // =====================================================================================================
    // Zeitbasis
    // =====================================================================================================
    wire [15:0] tx_frame;
    wire [2:0]  tx_sf, pt_sf, lt_sf;
    wire [5:0]  tx_sym, rx_sym, pt_sym, lt_sym;
    wire [6:0]  rx_smp;
    wire        tx_sym_start, rx_sym_start, pt_sym_start, lt_sym_start;
    wire        tx_jump_big, tb_restart, epoch_valid, tx_pend;
    wire        tx_jump;                            // C4.14: -> u_stell (war offen)
    wire        tx_idle, tx_quiet;
    wire        rxc_epoch_stb;
    wire [47:0] rxc_epoch_t;
    // Epochenbefehl: Register ODER PL-Sync (ARCH §5.2.1; im selben Takt hat das Register Vorrang)
    wire        tb_epoch_stb = tb_set_epoch_stb | rxc_epoch_stb;
    wire [47:0] tb_epoch_t   = tb_set_epoch_stb ? tb_set_epoch : rxc_epoch_t;

    // C4.14: Stellwerk u_stell (ng_stell, c4_naht.md §5.3) vor der Zeitbasis: Zeitvorhalt (ganzer Teil an u_tb, Bruchteil
    // C4.14: an ng_top) und Pegel (an u_tx) werden an einer sendefreien Symbolgrenze wirksam. Reset rst wie u_regs.
    ng_stell u_stell (
        .clk(clk), .rst(rst),
        .ng_ta_soll(ng_ta_soll), .ng_pegel_soll(ng_pegel_soll), .ng_stell_ab(ng_stell_ab), .ng_stell_wr(ng_stell_wr),
        .ta_alt(ta_alt), .ta_alt_wr(ta_alt_wr),
        .tb_stb(tb_stb), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym_start(tx_sym_start),
        .tx_jump(tx_jump), .tx_pend(tx_pend), .tx_idle(tx_idle),
        .timing_advance(timing_advance), .ta_frac(ta_frac), .pegel(pegel),
        .ng_ta_ist(ng_ta_ist), .ng_pegel_ist(ng_pegel_ist), .stell_wirksam(stell_wirksam), .stell_done(stell_done)
    );

    hnap_timebase #(.LOST_CLKS(LOST_CLKS)) u_tb (
        .clk(clk), .rst(rst_tb), .smp_stb(smp_stb),
        .run(ctrl[1]), .role_tx(role[0]), .role_rx(role[1]),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .ptt_lead(ptt_cfg[11:0]), .sched_sym(sched[5:0]), .latch_lead(sched[11:8]),
        .smp_tick_n(sched[28:16]), .epoch_stb(tb_epoch_stb), .epoch_t(tb_epoch_t),
        .tx_idle(tx_idle), .tx_quiet(tx_quiet),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym), .tx_smp(),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(), .pt_sf(pt_sf), .pt_sym(pt_sym), .pt_smp(),
        .lt_frame(), .lt_sf(lt_sf), .lt_sym(lt_sym), .lt_smp(),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(tx_sym_start), .rx_sym_start(rx_sym_start), .rx_sym_end(),
        .pt_sym_start(pt_sym_start), .lt_sym_start(lt_sym_start), .sf_tick(sf_tick), .resync_arm(),
        .ra_window(), .smp_tick(smp_tick), .tx_jump(tx_jump), .tx_jump_big(tx_jump_big), .rx_jump(),
        .rx_jump_big(), .pt_jump_big(), .lt_jump_big(), .tb_restart(tb_restart), .tb_lost(tb_lost),
        .epoch_valid(epoch_valid), .epoch_err(), .tx_pend(tx_pend), .cfg_upd()
    );

    // =====================================================================================================
    // Fensterdekodierung (xb_addr = AXI-Adresse[17:2]; xb_addr[15:10] = Adresse[17:12])
    // =====================================================================================================
    wire sel_symtab = (xb_addr[15:10] == 6'd1);           // 0x01000 ... 0x01FFF
    // C3 Stufe 3: das Fenster CTX (0x04000 … 0x05FFF) entfällt mit hnap_ctx_ram, FEC_IN/FEC_OUT (0x08000 … 0x09FFF)
    // C3: mit dem FEC-Job: beide beantwortet die Lücke (lesen 0); hnap_dbg sieht FEC_IN/FEC_OUT nicht mehr
    wire sel_fec    = (xb_addr[15:11] == 5'b00100);       // C3 Stufe 3: 0x08000 ... 0x09FFF
    wire dbg_hit    = dbg_xb_hit && !sel_fec;             // C3 Stufe 3
    // C4q: Fenster SPITZE 0x04000 ... 0x04FFF (bis C3 Stufe 2 das Fenster CTX): Worte 0 ... 511 (0x04000 ... 0x047FC) =
    // C4q: Tafel von ng_spitze, nur schreiben ([15:0], WSTRB wird nicht beachtet), lesen 0; Worte 512 ... 1023 (0x04800
    // C4q: ... 0x04FFC) = Steuerwort: schreiben [0] en (WSTRB[0]); lesen {cnt_verw[7:0], cnt_gipfel[15:0], 7'd0, en}.
    wire sel_sp     = (xb_addr[15:10] == 6'd4);           // C4q
    // C4r: Fenster VORVERZ 0x05000 ... 0x05FFF (bis C3 Stufe 2 die zweite Hälfte von CTX): Worte 0 ... 511 (0x05000 ...
    // C4r: 0x057FC) = Tafel von ng_vorverz, nur schreiben ([31:16] gr, [15:0] gi; WSTRB wird nicht beachtet), lesen 0;
    // C4r: Worte 512 ... 1023 (0x05800 ... 0x05FFC) = Steuerwort: schreiben [0] en (WSTRB[0]), jedes Schreiben löscht sat
    // C4r: (vv_sat_clr, ein Takt); lesen {30'd0, sat, en}.
    wire sel_vv     = (xb_addr[15:10] == 6'd5);           // C4r
    wire sel_gap    = !sel_symtab && !dbg_hit && !sel_sp && !sel_vv; // C3 Stufe 3: ohne sel_ctx, dbg_hit statt dbg_xb_hit; C4q: ohne sel_sp; C4r: ohne sel_vv
    assign dbg_xb_req = xb_req && !sel_fec;               // C3 Stufe 3
    // REG (0), TXMEM (2), USERTAB (3) bedient hnap_axil_regs selbst, sie erscheinen nie auf dem Fensterbus.
    wire st_xb_sel  = xb_req && sel_symtab && !ctrl[8];   // bei CTRL.rst_tx = 1 keine Antwort (SLVERR)
    wire st_tx_ack, st_rx_ack;                            // C3 Stufe 3: ohne ctx_ack
    wire [31:0] st_tx_rdata, st_rx_rdata;                 // C3 Stufe 3: ohne ctx_rdata
    reg  gap_ack_r;

    always @(posedge clk) begin
        if (rst)
            gap_ack_r <= 1'b0;
        else
            gap_ack_r <= xb_req && sel_gap && !gap_ack_r;
    end

    // C4q: Fenster SPITZE
    reg  sp_ack_r, sp_en_r;
    wire sp_zugriff = xb_req && sel_sp && !sp_ack_r;
    always @(posedge clk) begin
        if (rst) begin
            sp_ack_r <= 1'b0;
            sp_en_r  <= 1'b0;
        end else begin
            sp_ack_r <= sp_zugriff;
            if (sp_zugriff && xb_we && xb_addr[9] && xb_wstrb[0])
                sp_en_r <= xb_wdata[0];
        end
    end
    assign sp_en       = sp_en_r;
    assign sp_tab_we   = sp_zugriff && xb_we && !xb_addr[9];
    assign sp_tab_addr = xb_addr[8:0];
    assign sp_tab_data = xb_wdata[15:0];
    wire [31:0] sp_rdata = xb_addr[9] ? {sp_cnt_verw, sp_cnt_gipfel, 7'd0, sp_en_r} : 32'd0;

    // C4r: Fenster VORVERZ
    reg  vv_ack_r, vv_en_r;
    wire vv_zugriff = xb_req && sel_vv && !vv_ack_r;
    always @(posedge clk) begin
        if (rst) begin
            vv_ack_r <= 1'b0;
            vv_en_r  <= 1'b0;
        end else begin
            vv_ack_r <= vv_zugriff;
            if (vv_zugriff && xb_we && xb_addr[9] && xb_wstrb[0])
                vv_en_r <= xb_wdata[0];
        end
    end
    assign vv_en       = vv_en_r;
    assign vv_tab_we   = vv_zugriff && xb_we && !xb_addr[9];
    assign vv_tab_addr = xb_addr[8:0];
    assign vv_tab_data = xb_wdata;
    assign vv_sat_clr  = vv_zugriff && xb_we && xb_addr[9];
    wire [1:0]  vv_rdata = xb_addr[9] ? {vv_sat, vv_en_r} : 2'd0;

    assign xb_ack   = st_rx_ack | dbg_xb_ack | gap_ack_r | sp_ack_r | vv_ack_r; // C3 Stufe 3: ohne ctx_ack; C4q: + sp_ack_r; C4r: + vv_ack_r
    assign xb_rdata = (st_rx_ack ? st_rx_rdata : 32'd0) | (dbg_xb_ack ? dbg_xb_rdata : 32'd0) |
                      (sp_ack_r ? sp_rdata : 32'd0) |                          // C4q
                      {30'd0, vv_ack_r ? vv_rdata : 2'd0};                     // C4r

    // =====================================================================================================
    // Sendekette
    // =====================================================================================================
    // NG: ng_ldpc_rom Port a (Kodierer in ng_tx_top) statt hnap_ilv_rom Port a
    wire        lrom_a_ten, lrom_a_ken;
    wire [9:0]  lrom_a_taddr;
    wire [11:0] lrom_a_kaddr;
    wire [17:0] lrom_a_tdata, lrom_a_kdata;
    wire tx_err_sat, tx_err_budget;

    ng_tx_top #(                                                                                // NG: ng_tx_top
        .SYMTAB_FILE(SYMTAB_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .TW_FILE(TXTW_FILE),     // C3 Stufe 3: ohne QPSK … QAM256
        .PRE_FILE(PRE_FILE),
        .MAP_FILE(MAP_FILE), .REF_FILE(REF_FILE), .PILOT_FILE(NGPILOT_FILE), .G33_FILE(G33_FILE),   // NG
        .TON_FILE(TON_FILE),                                                                        // C2
        .PEGEL_FILE(PEGEL_FILE)                                                                     // C4.9
    ) u_tx (
        .clk(clk), .rst(rst_tx),
        .role_tx(role[0]), .tx_enable(ctrl[2]), .compat_tx_wrap(compat[1]), .compat_ptt_gap(compat[4]),
        .ptt_cfg(ptt_cfg),
        .win_en(ng_cfg[8]), .lp_en(ng_cfg[9]),                                                  // NG: NG_CFG
        .sw_en(1'b1),                                                                           // C1: NG_CFG.sw_en; C3 Stufe 2: fest 1
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_jump_big | tb_restart),
        .epoch_valid(role[1] ? epoch_valid : 1'b1),     // gekreuzt UE-TX/BS-RX: keine Epoche noetig
        .tx_pend(tx_pend), .tx_quiet(tx_quiet), .tx_idle(tx_idle),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),                              // C3 Stufe 3: ohne lat_ucslot
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),                                           // C3 Stufe 3: ohne lat_assign0/1, lat_ulctrl
        .commit_pending(commit_pending), .ue_rach(ue_rach), .ue_ra_done(ue_ra_done),
        .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),                                   // C3 Stufe 3: ohne bs_syncinfo
        .lat_sw0(lat_sw0), .lat_sw1(lat_sw1), .ue_u2_akt(ue_u2_akt),                            // C1
        .ton_en(ton_en), .ue_ton(ue_ton_c4),                                                    // C2; C4.14: [10] sond
        .ue_sond_done(ue_sond_done), .ue_sond_st(ue_sond_st), .ue_sond_akt(ue_sond_akt),        // C4.14
        .pegel(pegel),                                                                          // C4.9; C4.14: von u_stell
        .q_ok_stb(q_ok_stb), .q_ok_slot(q_ok_slot), .q_ok_sf(q_ok_sf),                          // C2
        .ue_sr_done(ue_sr_done), .ue_ton_st(ue_ton_st), .ue_t2_akt(ue_t2_akt),                  // C2
        .cnt_ton_tx(cnt_ton_tx),                                                                // C2
        .ue_u1_akt(ue_u1_akt), .cnt_sb_tx(cnt_sb_tx),                                           // C3
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .lrom_ten(lrom_a_ten), .lrom_taddr(lrom_a_taddr), .lrom_tdata(lrom_a_tdata),            // NG: statt ilv_*
        .lrom_ken(lrom_a_ken), .lrom_kaddr(lrom_a_kaddr), .lrom_kdata(lrom_a_kdata),            // NG
        .xb_sel(st_xb_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(st_tx_ack), .xb_rdata(st_tx_rdata),
        .tx_stb(txp_stb), .tx_i(txp_i), .tx_q(txp_q), .tx_sat(), .tx_n(), .tx_first(),          // NG: + tx_first (offen)
        .ptt_o(ptt_o), .ptt_state(ptt_state),
        .err_tx_sat(tx_err_sat), .err_budget(tx_err_budget), .err_vec()
    );

    // =====================================================================================================
    // Empfangs-Symboltabelle (ARCH §6.8 N9: role_ue = role_rx, nur Port rx); C3 Stufe 3: ohne Interleaver-ROM
    // =====================================================================================================
    wire        st_req, st_valid;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire [11:0] st_ent;

    hnap_symtab #(.INIT_FILE(SYMTAB_FILE)) u_strx (
        .clk(clk), .rst(rst), .role_ue(role[1]),
        .tx_req(1'b0), .tx_sf(3'd0), .tx_sym(6'd0), .tx_valid(), .tx_ent(), .tx_type(), .tx_slot(),
        .tx_pilot(), .tx_pn_reset(), .tx_first(), .tx_last(),
        .rx_req(st_req), .rx_sf(st_sf), .rx_sym(st_sym), .rx_valid(st_valid), .rx_ent(st_ent), .rx_type(),
        .rx_slot(), .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(st_xb_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(st_rx_ack), .xb_rdata(st_rx_rdata)
    );

    // C3 Stufe 3: hnap_ilv_rom (u_ilv) entfällt mit dem alten Empfang (Port b) und dem FEC-Job

    // NG: Basisgraph- und Stufentabellen-ROM des LDPC-Wegs: Port a Kodierer (ng_tx_top), Port b Decoder (kommt mit
    // NG: dem NG-Empfang; bis dahin still). Kein Reset (Blockspeicher mit Ausgangsregister).
    // NG: M2: Port b gehört ng_ldpc_dec in ng_rx_chain (lrom_b_*).
    wire        lrom_b_ten, lrom_b_ken;                                                         // NG
    wire [9:0]  lrom_b_taddr;                                                                   // NG
    wire [11:0] lrom_b_kaddr;                                                                   // NG
    wire [17:0] lrom_b_tdata, lrom_b_kdata;                                                     // NG

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_FILE), .TABELLE_DATEI(TABELLE_FILE)) u_ldpc_rom (
        .clk(clk),
        .a_ken(lrom_a_ken), .a_kaddr(lrom_a_kaddr), .a_kdata(lrom_a_kdata),
        .a_ten(lrom_a_ten), .a_taddr(lrom_a_taddr), .a_tdata(lrom_a_tdata),
        .b_ken(lrom_b_ken), .b_kaddr(lrom_b_kaddr), .b_kdata(lrom_b_kdata),                     // NG: war still (M1)
        .b_ten(lrom_b_ten), .b_taddr(lrom_b_taddr), .b_tdata(lrom_b_tdata)                      // NG
    );

    // =====================================================================================================
    // Schwellen aus SYNC_THR (ARCH §17 W3): thr = floor(sqrt(v * 2^26)), Resetcodes -> Model-Konstanten
    // =====================================================================================================
    reg  [20:0] thr_det_r, thr_sync_r;
    reg  [31:0] thr_in_r;          // Registerwert, fuer den gerechnet wird
    reg         thr_busy_r;
    reg  [4:0]  thr_it_r;
    reg  [41:0] rad_d_r, rad_s_r;  // Radikand (wird links herausgeschoben)
    reg  [23:0] rem_d_r, rem_s_r;  // Rest (<= 2 * Teilergebnis < 2^22)
    reg  [20:0] res_d_r, res_s_r;  // Teilergebnis
    wire [25:0] rem_d_sh = {rem_d_r, rad_d_r[41:40]};
    wire [25:0] rem_s_sh = {rem_s_r, rad_s_r[41:40]};
    wire [25:0] try_d    = {3'b000, res_d_r, 2'b01};
    wire [25:0] try_s    = {3'b000, res_s_r, 2'b01};
    wire        ge_d     = (rem_d_sh >= try_d);
    wire [25:0] rem_d_nx = ge_d ? (rem_d_sh - try_d) : rem_d_sh;
    wire        ge_s     = (rem_s_sh >= try_s);
    wire [25:0] rem_s_nx = ge_s ? (rem_s_sh - try_s) : rem_s_sh;

    always @(posedge clk) begin
        if (rst) begin
            thr_det_r  <= THR_DET_M;
            thr_sync_r <= THR_SYNC_M;
            thr_in_r   <= {THR2_SYNC_R, THR2_DET_R};
            thr_busy_r <= 1'b0;
            thr_it_r   <= 5'd0;
            rad_d_r    <= 42'd0;
            rad_s_r    <= 42'd0;
            rem_d_r    <= 24'd0;
            rem_s_r    <= 24'd0;
            res_d_r    <= 21'd0;
            res_s_r    <= 21'd0;
        end else if (!thr_busy_r) begin
            if (sync_thr != thr_in_r) begin
                thr_in_r   <= sync_thr;
                thr_busy_r <= 1'b1;
                thr_it_r   <= 5'd20;
                rad_d_r    <= {sync_thr[15:0], 26'd0};
                rad_s_r    <= {sync_thr[31:16], 26'd0};
                rem_d_r    <= 24'd0;
                rem_s_r    <= 24'd0;
                res_d_r    <= 21'd0;
                res_s_r    <= 21'd0;
            end
        end else begin
            rad_d_r <= {rad_d_r[39:0], 2'b00};
            rad_s_r <= {rad_s_r[39:0], 2'b00};
            rem_d_r <= rem_d_nx[23:0];
            rem_s_r <= rem_s_nx[23:0];
            res_d_r <= {res_d_r[19:0], ge_d};
            res_s_r <= {res_s_r[19:0], ge_s};
            thr_it_r <= thr_it_r - 5'd1;
            if (thr_it_r == 5'd0) begin
                thr_busy_r <= 1'b0;
                thr_det_r  <= (thr_in_r[15:0]  == THR2_DET_R)  ? THR_DET_M  : {res_d_r[19:0], ge_d};
                thr_sync_r <= (thr_in_r[31:16] == THR2_SYNC_R) ? THR_SYNC_M : {res_s_r[19:0], ge_s};
            end
        end
    end

    // =====================================================================================================
    // Empfangskette
    // =====================================================================================================
    wire        rxc_wr_valid, rxc_wr_ready, rxc_wr_last;
    wire [31:0] rxc_wr_data;
    wire        ngq_wr_valid, ngq_wr_ready, ngq_wr_last;        // NG: Paketstrom 0xA6 des NG-Zweigs
    wire [31:0] ngq_wr_data;                                    // NG
    wire        rx_err_budget;
    // C3 Stufe 3: rach_timing und ue_userid_eff (UE_ID) entfallen

    ng_rx_chain #(                                                                              // NG: M2, war hnap_rx_chain
        .SIN_FILE(SIN_FILE), .TW_FILE(RXTW_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE),         // C3 Stufe 3: ohne P
        .W_FILE(W_FILE),                                                                        // C3 Stufe 3: ohne PROJ, PN, FITW, SOFTTAB*
        .REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .V_FILE(V_FILE), .W64_FILE(W64_FILE),           // NG: Tafeln von ng_rx_slot
        .PIL_FILE(NGPILOT_FILE), .AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE), .AB6_FILE(AB6_FILE), // NG
        .AB8_FILE(AB8_FILE), .LDPC_H(NG_LDPC_H), .LDPC_MAXIT(5'd20),                            // NG
        .FORM_FILE(FORM_FILE), .SWPERM_FILE(SWPERM_FILE),                                       // C1
        .TON_FILE(TON_FILE), .TON_RING_REGEL(TON_RING_REGEL),                                   // C2; C3: TON_RING_REGEL
        .N0_KORR_UE(NG_N0_KORR_UE), .N0_KORR_BS(NG_N0_KORR_BS)                                  // NG
    ) u_rx (
        .clk(clk), .rst(rst_rx), .ng_abbruch(tb_restart),                                       // NG: M2, NG-Zweig neu nach tb_restart
        .tb_stb(tb_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),
        .role_rx(role[1]), .rx_sym_start(rx_sym_start), .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym),
        .rx_smp(rx_smp),                                                                        // C3 Stufe 3: ohne lat_assign0/1
        .lat_rxd0(lat_rxd0), .lat_rxd1(lat_rxd1),                                               // C1: RX_DESC (BS)
        .rx_en(ctrl[3]), .compat(compat),                                                       // C3 Stufe 3: ohne ut_*, ue_userid, stufe_dl, bc_stufe
        .sw_en(1'b1), .ng_ue_id(ng_ue_id), .ue_u2_akt(ue_u2_akt),                               // C1; C3: ng_ue_id 19 bit; Stufe 2: sw_en fest 1
        .ng_sync(ng_sync), .ng_sync_neu(ng_sync_neu), .ue_u1_akt(ue_u1_akt),                    // C3: Stufe 2
        .sync_st(sync_st), .sync_cfo_roh(sync_cfo_roh), .cnt_sy(cnt_sy),                        // C3: Stufe 2
        .ng_ktx_wr(ng_ktx_wr), .ng_ktx_wdata(ng_ktx_wdata), .ng_ktx_clr(ng_ktx_clr),            // C1
        .ktx_dtheta(ktx_dtheta), .ktx_n(ktx_n), .cnt_ng(cnt_ng_rx),                             // C1; C2: cnt_ng_rx (8 bit)
        .ng_ktx_cfg(ng_ktx_cfg), .ng_mittel(ng_mittel), .ng_ktx_idx(ng_ktx_idx),                // C4.14
        .ng_ktx_hg_neu(ng_ktx_hg_neu), .ng_ktx_alle(ng_ktx_alle),                               // C4.14
        .lat_sond0(lat_sond0), .lat_sond1(lat_sond1), .ue_sond_akt(ue_sond_akt),                // C4.14: Sondierung
        .ng_ue_grp({ng_ue_id_c4[24], ng_ue_id_c4[23:20]}),                                      // C4.14: Gruppe
        .ktx_m(ktx_m), .ktx_idx_akt(ktx_idx_akt), .cnt_c4(cnt_c4_rx),                           // C4.14
        .harq_en(harq_en), .ton_en(ton_en), .ng_ton(ng_ton), .ue_t2_akt(ue_t2_akt),             // C2
        .ng_harq_clr(ng_harq_clr), .ng_harq_st(ng_harq_st),                                     // C2
        .q_ok_stb(q_ok_stb), .q_ok_slot(q_ok_slot), .q_ok_sf(q_ok_sf),                          // C2
        .thr_det(thr_det_r), .thr_sync(thr_sync_r),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .lrom_ten(lrom_b_ten), .lrom_taddr(lrom_b_taddr), .lrom_tdata(lrom_b_tdata),            // NG: ng_ldpc_rom Port b
        .lrom_ken(lrom_b_ken), .lrom_kaddr(lrom_b_kaddr), .lrom_kdata(lrom_b_kdata),            // NG
        .rxq_wr_valid(rxc_wr_valid), .rxq_wr_ready(rxc_wr_ready), .rxq_wr_data(rxc_wr_data),
        .rxq_wr_last(rxc_wr_last),
        .ngq_wr_valid(ngq_wr_valid), .ngq_wr_ready(ngq_wr_ready), .ngq_wr_data(ngq_wr_data),    // NG: Pakete 0xA6
        .ngq_wr_last(ngq_wr_last),                                                              // NG
        .epoch_stb(rxc_epoch_stb), .epoch_t(rxc_epoch_t),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),                                   // C3 Stufe 3: ohne ctx_*, raw0/1, ue_syncinfo*
        .cnt_inc(cnt_inc_rx), .sync_cfo(sync_cfo), .sync_e(sync_e), .sync_t(sync_t),             // C3 Stufe 3: ohne vit_qlevel
        .st_synced(st_synced), .st_synced_once(st_synced_once), .st_sync_state(st_sync_state),
        .st_s1_tries(st_s1_tries), .ev_sync_gain(ev_sync_gain), .ev_sync_loss(ev_sync_loss),
        .err_budget(rx_err_budget), .ev_rach(ev_rach)                                           // C3 Stufe 3: ohne rach_timing, x_*
    );

    // C3: Stufe 2 (Naht §9, §18.2.2): cnt_inc[4] = Systemblock gültig empfangen ODER gesendet (cnt_sb_tx, BS),
    // C3: cnt_inc[6] = Anfrage gültig empfangen ODER gesendet (ue_ra_done, UE); die ODER stehen hier, weil beide Pulse
    // C3: aus ng_tx_top kommen (Entscheidung C3.17).
    assign cnt_inc = cnt_inc_rx | {3'b000, ue_ra_done, 1'b0, cnt_sb_tx, 4'b0000};

    // =====================================================================================================
    // RXQ mit paketweisem Schreib-Arbiter (Empfangskette vor TRACE)
    // NG: M2: drei Erzeuger, fester Vorrang alt (rxc_*, Pakete 0xA5) > NG (ngq_*, Pakete 0xA6) > TRACE; gewählt wird
    // NG: nur zwischen zwei Paketen, ein begonnenes Paket läuft bis wr_last durch (wie in der Vorlage).
    // =====================================================================================================
    reg        rq_busy_r;           // ein Paket laeuft
    reg  [1:0] rq_own_r;            // 0 Empfangskette, 1 NG, 2 TRACE                           // NG: war 1 bit (0 Empfangskette, 1 TRACE)
    wire g_rx = rq_busy_r ? (rq_own_r == 2'd0) : rxc_wr_valid;                                  // NG: Vergleich statt !rq_own_r
    wire g_ng = rq_busy_r ? (rq_own_r == 2'd1) : (!rxc_wr_valid && ngq_wr_valid);               // NG
    wire g_tr = rq_busy_r ? (rq_own_r == 2'd2) : (!rxc_wr_valid && !ngq_wr_valid && tr_wr_valid);   // NG: + !ngq_wr_valid
    wire        rq_wr_valid = (g_rx && rxc_wr_valid) || (g_ng && ngq_wr_valid) || (g_tr && tr_wr_valid);    // NG: + NG
    wire [31:0] rq_wr_data  = g_rx ? rxc_wr_data : (g_ng ? ngq_wr_data : tr_wr_data);           // NG: + NG
    wire        rq_wr_last  = g_rx ? rxc_wr_last : (g_ng ? ngq_wr_last : tr_wr_last);           // NG: + NG
    wire        rq_wr_ready;

    assign rxc_wr_ready = g_rx && rq_wr_ready;
    assign ngq_wr_ready = g_ng && rq_wr_ready;                                                  // NG
    assign tr_wr_ready  = g_tr && rq_wr_ready;

    always @(posedge clk) begin
        if (rst_rx) begin
            rq_busy_r <= 1'b0;
            rq_own_r  <= 2'd0;                                                                  // NG: 2 bit
        end else if (rq_wr_valid && rq_wr_ready) begin
            rq_busy_r <= !rq_wr_last;
            rq_own_r  <= g_rx ? 2'd0 : (g_ng ? 2'd1 : 2'd2);                                    // NG: war g_tr
        end
    end

    hnap_rxq #(.AW(12), .RESERVE(4)) u_rxq (
        .clk(clk), .rst(rst_rx),
        .wr_valid(rq_wr_valid), .wr_ready(rq_wr_ready), .wr_data(rq_wr_data), .wr_last(rq_wr_last),
        .level(rxq_level), .rd_data(rxq_rdata), .rd_pop(rxq_pop), .ovf(rxq_ovf), .n_drop()
    );

    // =====================================================================================================
    // LAT_LOOP: gekreuzt BS-TX -> UE-RX, Epoche des PL-Sync gegen den Beginn von TX-Symbol 62 in Subframe 0
    // =====================================================================================================
    reg [31:0] t_s62_r;
    always @(posedge clk) begin
        if (rst) begin
            t_s62_r    <= 32'd0;
            lat_loop_r <= 32'd0;
        end else begin
            if (tb_stb && tb_valid && tx_sym_start && (tx_sf == 3'd0) && (tx_sym == 6'd62))
                t_s62_r <= t_abs[31:0];
            if (rxc_epoch_stb && !role[0] && role[1])
                lat_loop_r <= rxc_epoch_t[31:0] - t_s62_r;
        end
    end

    // =====================================================================================================
    // Ereignisse, Fehler, Trigger
    // =====================================================================================================
    assign err_in[2] = pf_err_rx_ovf;
    assign err_in[3] = pf_err_tx_unf;
    assign err_in[4] = tx_err_sat | pf_err_tx_sat;
    assign err_in[5] = dbg_err_ring;
    assign err_in[6] = pf_err_lclk_stop;
    assign err_in[7] = tx_err_budget | rx_err_budget | dbg_err_budget | pf_err_budget;

    // Triggerquellen RING_CTRL[3:1] (docs/abweichungen/ap32.md §2): 1 SYNC_GAIN, 2 SYNC_LOSS, 3 CRC-Fehler
    // (beliebige Kanalart), 4 RACH, 5 DLCTRL empfangen, 6 SMP_TICK
    assign trig_src = {smp_tick, ue_dlctrl_stb, ev_rach, (cnt_inc[1] | cnt_inc[3] | cnt_inc[5] | cnt_inc[7]),
                       ev_sync_loss, ev_sync_gain};

    // NG: + ue_id[11:8] (stufe_dl), ut_stufe, ng_cfg[7:0] (bc_stufe [3:0]): braucht erst der NG-Empfang
    // NG: M2: ue_id[11:8], ut_stufe und ng_cfg[3:0] sind jetzt benutzt (ng_rx_chain); übrig bleibt ng_cfg[7:4]
    // C1: ng_cfg[4] (sw_en) ist benutzt; übrig bleiben ng_cfg[7:5] ([5] harq_en, [6] ton_en speichern nur, C2)
    // C2: ng_cfg[5] (harq_en) und ng_cfg[6] (ton_en) sind benutzt; übrig bleibt ng_cfg[7]
    // C3: dazu ue_u1_akt und cnt_sb_tx von ng_tx_top, die erst Stufe 2 anschließt (ng_rx_chain bzw. cnt_inc[4])
    // C3 Stufe 3: ohne x_active, rach_timing, ue_id[7:5]; dazu ng_cfg[3:0] (bc_stufe wirkt nicht mehr)
    wire unused_ok = &{1'b0, st_tx_ack, st_tx_rdata, rate_shift[7:5], sched[7:6],
                       sched[15:12], ctrl[7:4], rem_d_nx[25:24], rem_s_nx[25:24],
                       ng_cfg[7], ng_cfg[4], ng_cfg[3:0]};                                        // NG: M2 (war ue_id[11:8], ut_stufe, ng_cfg[7:0]); C1: war ng_cfg[7:4]; C2: war ng_cfg[7:5]; C3: + ue_u1_akt, cnt_sb_tx
endmodule

`default_nettype wire
