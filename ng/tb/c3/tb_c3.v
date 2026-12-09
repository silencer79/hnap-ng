// tb_c3.v - Prüfstandshülle des Prüfstands C3 (ng/tb/c3, Arbeitspaket C3.14; Läufe C3.16, C3.18, C3.21, C3.22): Kopie von
//           ng/tb/c2/tb_c2.v (dort unverändert) mit dem Modulnamen tb_c3 und den zusätzlichen Abgriffen d_c3_* am Ende der
//           Portliste (nur lesend, kein Eingriff; Namen nach ng/fpga/c3_naht.md §1 Nr. 6, §3.1, §5.1, §7):
//             Stufe 1 (immer): d_c3_tvj/_tvk  Dekodierauftrag von ng_tbv angenommen (u_rx.u_ntv.tv_job_valid & tv_job_ready),
//                                              Blocklänge K -> Zeile TVJ (Takte bis tv_out_last: Zeitvorgabe 36·K + 104)
//                              d_c3_tvl        tv_out_last (letztes Blockbit) -> Zeile TVL
//                              d_c3_u1         u_tx.ue_u1_akt (Port von ng_tx_top seit C3.10; UL-Schlitz 1 zur Sendung entschieden)
//                              d_c3_sbtx       u_tx.cnt_sb_tx (BS: Systemblock mit Zellen gesendet)
//             Stufe 2 (`ifdef C3_STUFE2, bau.sh mit C3_STUFE >= 2; ng_slotctl u_nsc gibt es erst ab C3.17):
//                              d_c3_epo/_ra    u_nsc.epoch_stb, ra_stb mit ra_timing, ra_n0 -> Zeilen EPO3, RA3
//                              d_c3_akq/_verl  u_nsc.ev_acq, ev_loss; d_c3_st u_nsc.sync_st; d_c3_cnt u_nsc.cnt_sy -> ST3, CSY
//             Ohne C3_STUFE2 liegen die Abgriffe der Stufe 2 auf 0. Mit C3_STUFE2 entfallen die Abgriffe an hnap_slotctl u_sc
//             (Schatten der DLCTRL-Zuweisung, Sync-Info, Ladeauftrag des alten Symbolpfads) und liegen auf 0; mit C3_STUFE3 dazu
//             die an u_be, u_eq, u_ctx und rach_timing (c3_naht.md §8.2, §8.3). Die Hierarchienamen der Stufen 2 und 3 sind aus
//             der Naht genommen, nicht aus einem RTL dieser Stufen (es gab es beim Schreiben nicht) – C3.18/C3.21 ziehen nach.
// Herkunft (tb_c2.v): Prüfstandshülle des Prüfstands C2 (ng/tb/c2, Arbeitspaket C2.12; Läufe C2.15): Kopie von ng/tb/c1/tb_c1.v mit
//           dem Modulnamen tb_c2 und den zusätzlichen Abgriffen d_c2_* am Ende der Portliste (nur lesend, kein Eingriff):
//             d_c2_t2       ue_t2_akt am Eingang von ng_rx_chain (Pegel, Klasse KT; C2-Naht §3.1) -> Zeile T2AKT
//             d_c2_qok*     q_ok_stb/q_ok_slot/q_ok_sf (Prüfsumme eines DL-Pakets Typ 0 richtig; Naht §3.1) -> QOK
//             d_c2_tp/_tb   Punkt P und Punkt B eines Tonsymbols in ng_tx_ctl (u_tx.u_ctl.t_p, t_b; Naht §3.2), dazu
//                           d_c2_tsym (e_slot[0]: 0 = T1, 1 = T2) und d_c2_tpr (tp_r: PTT angefordert) -> TONP, TONB
//             d_c2_tfd/_tkq t_fft_done des Tonauftrags und k_req von ng_ton_det (u_rx.t_fft_done, u_rx.tk_req) -> TFD, TKQ
//           Diese Hierarchienamen stammen aus ng/rtl im Stand des Zusammenbaus C2.11 (ng_rx_chain.v, ng_tx_ctl.v); mit
//           einem eingefrorenen Stand davor (NG_RTL = …/c1b_rtl) baut tb_c2 nicht.
//           Herkunft (tb_c1.v): Prüfstandshülle des Prüfstands C1 (Arbeitspaket C1.10/C1.11), Kopie von ng/tb/m2/tb_m2.v, nur der
//           Modulname geändert. Zwei Kerne ng_core, Instanz 0 = Basisstation, Instanz 1 = Endgerät; die Software (hnap_ng im
//           Musterbetrieb) stellt NG_CFG.sw_en = 1 und lädt symtab_ng2. Die Abgriffe d_* sind die von M2 (hierarchische
//           Namen des Stands M2, die ng/tb/m2 unverändert braucht). C1.11: dazu die Abgriffe d_c1_* (ue_u2_akt, Form und Maske
//           des Schlitzauftrags, sw_start/sw_ende/sw_fertig/sr_mess, Ladeauftrag der SE-Fenster mit Fensteralter, Kontextregister).
// C1.16: Eingang slot_halt für den Lauf verlust: slot_halt[k] = 1 verhindert die Annahme eines Schlitzauftrags in der
//           Instanz k, als wäre der Schlitzablauf belegt: force auf beide Seiten des Handschlags, job_fire in ng_rx_slot
//           und sj_fire in ng_rx_ctl (wie beim Eingang stau; ein force auf job_ready allein wirkt im Verilator-Modell
//           nur auf die Abgriffe, nicht auf die Module – erprobt). Ein angeordneter Auftrag verfällt dann am nächsten
//           Schlitzbeginn (W5.verloren 3), ein später als 190 Abtastwerte nach seinem Referenzfenster angenommener
//           verliert das Fenster (W5.verloren 1). Am RTL selbst ändert das nichts.
// Herkunft (tb_m2.v):
// Neu gegenüber tb_m1.v: Abgriffe des NG-Zweigs (d_ng_*: Schlitzbeginn, Schlitzauftrag, Messwerte, Softwertpuffer,
// Dekodierauftrag, Paketbau, Fehlerpulse), des RXQ-Schreib-Arbiters (d_rq_*) und der Eingang stau: stau[k] = 1 hält
// den Paketstrom 0xA6 der Instanz k vor der RXQ an (force auf die Zuteilung g_ng des Schreib-Arbiters in ng_core, nur
// zwischen zwei Paketen angelegt und gelöst: der Arbiter gibt dem NG-Erzeuger dann weder das Wort an die RXQ weiter
// noch ein wr_ready) - damit laufen Paketbau, Decoder und beide Bänke des Softwertpuffers voll (Fall Überlast).
//
// Die Stimuli kommen aus dem C++-Rahmen (m1_main.cpp, Verilator): Takt, je Instanz AXI4-Lite (die PS-Software aus
// fpga_ng/sw läuft dort als Koroutine und greift nur über diese Naht und irq zu), Abtaststrobe ant_stb mit ant_i/q
// (256 kS/s, Kanalmodell fpga_ng/tb/common/chan_model.*). Die d_*-Ausgänge sind reine Beobachtung (hierarchisch
// gelesen); bewertet wird in run_m1.py. Alle Vektor-Ports sind je Instanz k gepackt: Feld [W*k +: W].
// Mit dem Makro M1_TOP (bau.sh … top) stehen statt der Kerne zwei ng_top (Kern + Plattformrand: Ratenwandler,
// Async-FIFOs, l_clk-Logik); der Rahmen bedient dann lclk/adc/dac (2,048 MS/s) statt ant_*, die Abgriffe gehen in
// den Kern der Hülle (t.u_core). Vorlage: fpga_ng/tb/ap50/tb_ap50.v.
// ROM-Dateien: Arbeitsverzeichnis des Laufs ist build/rom/ (Verweise auf fpga_ng/rtl/rom/*.hex und ng/rtl/rom/*.hex),
// die Kerne laufen mit den Vorgaben ihrer Parameter (bloße Dateinamen) - so wie der Board-Bau sie einträgt.
`timescale 1ns/1ps
`default_nettype none
/* verilator lint_off UNUSEDSIGNAL */

module tb_c3 #(
    parameter HNAP_DBG = 1,
    // Arbiter-Probe [2k+1]: Takte vom angenommenen DLCTRL-Auftrag des Backends bis zum Lösen des Halts. Das
    // DLCTRL-Ergebnis kommt 17 998 Takte nach dem Auftrag, das Paket 2 Takte später (gemessen, Mitschrift BJ/DLCSTB/
    // ALTP des Laufs last14): gelöst wird 500 Takte davor, ein NG-Paket der Stufe 14 (1 095 Takte) läuft dann noch.
    parameter HALT_BJ  = 17500,
    // Lauf takorr: Verschiebung des NG-Fensters der BS (Instanz 0) bzw. des UE (Instanz 1) in Abtastwerten
    // (Parameter NG_N0_KORR_BS / NG_N0_KORR_UE von ng_core und ng_top; Vorgabe 0)
    parameter N0K_BS   = 0,
    parameter N0K_UE   = 0
) (
    input  wire        clk,
    input  wire        lclk,            // nur M1_TOP: Takt der Wandlerseite
    input  wire [1:0]  rst,
    // AXI4-Lite je Instanz
    input  wire [35:0] awaddr,
    input  wire [1:0]  awvalid,
    output wire [1:0]  awready,
    input  wire [63:0] wdata,
    input  wire [7:0]  wstrb,
    input  wire [1:0]  wvalid,
    output wire [1:0]  wready,
    output wire [3:0]  bresp,
    output wire [1:0]  bvalid,
    input  wire [1:0]  bready,
    input  wire [35:0] araddr,
    input  wire [1:0]  arvalid,
    output wire [1:0]  arready,
    output wire [63:0] rdata,
    output wire [3:0]  rresp,
    output wire [1:0]  rvalid,
    input  wire [1:0]  rready,
    output wire [1:0]  irq,
    // Abtastwerte 256 kS/s
    input  wire [1:0]  ant_stb,
    input  wire [31:0] ant_i,
    input  wire [31:0] ant_q,
    output wire [1:0]  tx_stb,
    output wire [31:0] tx_i,
    output wire [31:0] tx_q,
    output wire [1:0]  ptt,
    // nur M1_TOP: Wandlerseite (axi_ad9361), 12 bit in [11:0] (ADC) bzw. [15:4] (DAC)
    input  wire [1:0]  adc_valid,
    input  wire [31:0] adc_i,
    input  wire [31:0] adc_q,
    input  wire [1:0]  dac_valid,
    output wire [31:0] dac_i,
    output wire [31:0] dac_q,
    output wire [1:0]  d_ant_stb,       // Abtaststrobe am Kern (M1_TOP: Ausgang von hnap_rate_rx, sonst = ant_stb)
    // Beobachtung: Zeitbasis
    output wire [1:0]  d_tb_stb,
    output wire [63:0] d_t_abs,         // t_abs[31:0]
    output wire [1:0]  d_tx_sym_start,
    output wire [31:0] d_tx_frame,
    output wire [5:0]  d_tx_sf,
    output wire [11:0] d_tx_sym,
    output wire [13:0] d_tx_smp,
    output wire [1:0]  d_rx_sym_start,
    output wire [31:0] d_rx_frame,
    output wire [5:0]  d_rx_sf,
    output wire [11:0] d_rx_sym,
    output wire [1:0]  d_epoch_pl,      // Epochenbefehl des PL-Sync
    output wire [63:0] d_epoch_t,
    output wire [1:0]  d_tx_jump_big,
    output wire [1:0]  d_tb_lost,
    // Beobachtung: Sendeweg
    output wire [1:0]  d_txp_stb,       // Ausgang von ng_tx_top (vor hnap_dbg)
    output wire [1:0]  d_tx_sat,        // Sättigungsmerker von ng_tx_top beim txp_stb
    output wire [19:0] d_tx_errvec,     // ng_tx_ctl err_vec je Instanz (10 bit)
    output wire [1:0]  d_lat_stb,
    output wire [1:0]  d_lat_par,
    output wire [11:0] d_lat_mask,
    output wire [1:0]  d_lat_need,
    output wire [1:0]  d_lat_last,
    output wire [3:0]  d_commit_pending,
    output wire [1:0]  d_ue_ra_done,
    output wire [1:0]  d_ptt_state,
    output wire [1:0]  d_cj_valid,      // Coder-Auftrag angenommen (ng_tx_coder job_valid & job_ready)
    output wire [5:0]  d_cj_kind,
    output wire [7:0]  d_cj_stufe,
    // Beobachtung: Empfangskette
    output wire [1:0]  d_ev_sync_gain,
    output wire [1:0]  d_ev_sync_loss,
    output wire [1:0]  d_ev_rach,
    output wire [31:0] d_rach_timing,
    output wire [1:0]  d_dlctrl_stb,
    output wire [63:0] d_ue_dlctrl,
    output wire [1:0]  d_syncinfo_stb,
    output wire [63:0] d_ue_syncinfo,
    output wire [1:0]  d_ctx_cmd_stb,
    output wire [11:0] d_ctx_cmd,
    output wire [31:0] d_ctx_valid,
    output wire [11:0] d_err_in,        // err_in[7:2] je Instanz
    output wire [1:0]  d_rxq_ovf,
    output wire [1:0]  d_sy_ev,         // hnap_sync Ereignis (ev_valid)
    output wire [5:0]  d_sy_kind,       // 0 seek, 1 detect, 2 s0a, 3 s0b, 4 s1
    output wire [63:0] d_sy_n,
    output wire [1:0]  d_sy_acq,
    output wire [1:0]  d_sy_reset,
    output wire [9:0]  d_sy_try,
    output wire [63:0] d_sy_cfo,        // hnap_sync cfo (gilt beim acq)
    output wire [1:0]  d_st_valid,      // Antwort der Empfangs-Symboltafel
    output wire [23:0] d_st_ent,        // Tafeleintrag (12 bit; [11:8] Typ)
    output wire [5:0]  d_st_sf,
    output wire [11:0] d_st_sym,
    output wire [1:0]  d_ld_job,        // Lader-Auftrag des Symbolpfads angenommen
    output wire [1:0]  d_eq_job,        // Entzerrer-Auftrag angenommen
    output wire [1:0]  d_eq_pilot,
    output wire [1:0]  d_eq_done,
    output wire [63:0] d_eq_dtheta,     // Frequenzwort nach dem Symbol (eq_res_dtheta)
    output wire [1:0]  d_bj,            // Backend-Auftrag angenommen
    output wire [7:0]  d_bj_type,
    output wire [1:0]  d_bj_drop,
    output wire [1:0]  d_eq_cell,       // entzerrte Zelle vom Entzerrer (eq_cell_valid)
    output wire [31:0] d_rx_i,          // Empfangsabtastwert am Kern (hinter hnap_dbg), gilt beim tb_stb
    output wire [31:0] d_rx_q,
    // ---- M2: NG-Zweig der Empfangskette (ng_rx_chain, Abschnitt NG) ----------------------------------------
    input  wire [1:0]  stau,            // 1: Paketstrom 0xA6 vor der RXQ anhalten (Überlast erzwingen)
    input  wire [3:0]  halt,            // Arbiter-Probe je Instanz k: [2k] 0xA6 anhalten, bis ein altes Paket läuft;
                                        // [2k+1] 0xA6 anhalten bis kurz vor dem DLCTRL-Paket (HALT_VOR Takte davor)
    input  wire [1:0]  slot_halt,       // C1.16: 1: ng_rx_slot nimmt keinen Schlitzauftrag an (Handschlag gesperrt)
    output wire [1:0]  d_stau_akt,      // Anhalten wirkt (force liegt an)
    output wire [1:0]  d_ng_ev,         // Schlitzbeginn erkannt (ng_rx_ctl.ev_hit)
    output wire [1:0]  d_ng_job,        // Schlitzauftrag von ng_rx_slot angenommen
    output wire [63:0] d_ng_n0,
    output wire [7:0]  d_ng_stufe,
    output wire [15:0] d_ng_kenn,
    output wire [63:0] d_ng_dth,
    output wire [1:0]  d_ng_mess,       // Messwerte des Schlitzes (mess_valid)
    output wire [15:0] d_ng_mkenn,
    output wire [3:0]  d_ng_fehl,
    output wire [1:0]  d_ng_commit,     // Softwerte eines Schlitzes in den Puffer übernommen (w_commit, nicht verworfen)
    output wire [3:0]  d_ng_voll,       // Bänke des Softwertpuffers belegt
    output wire [1:0]  d_ng_dj,         // Dekodierauftrag angenommen
    output wire [7:0]  d_ng_dtag,       // Marke des Schlitzes im Decoder
    output wire [7:0]  d_ng_dstufe,
    output wire [1:0]  d_ng_dend,       // letztes Byte des Decoders abgenommen
    output wire [9:0]  d_ng_its,
    output wire [1:0]  d_ng_pstart,     // Paketbau gestartet
    output wire [1:0]  d_ng_pdone,      // letztes Paketwort in der RXQ
    output wire [1:0]  d_ng_cnt_ok,
    output wire [1:0]  d_ng_cnt_bad,
    output wire [1:0]  d_ng_err_slot,   // ng_rx_ctl.err_slot (verlorener Schlitz)
    output wire [1:0]  d_ng_err_len,
    output wire [1:0]  d_ng_err_p,      // neuer Fehlermerker von ng_rx_slot
    output wire [13:0] d_ng_errvec,
    output wire [1:0]  d_ng_sjerr,
    output wire [1:0]  d_ng_djerr,
    output wire [1:0]  d_ng_rst,        // NG-Zweig im Neustart (tb_restart)
    output wire [1:0]  d_tb_restart,
    output wire [1:0]  d_rq_alt_wait,   // altes Paketwort wartet auf den Arbiter (rxc_wr_valid & !rxc_wr_ready)
    output wire [1:0]  d_rq_ng_wait,    // NG-Paketwort wartet
    output wire [3:0]  d_rq_own,
    output wire [1:0]  d_rq_busy,
    output wire [1:0]  d_rx_en,
    // Schatten der DLCTRL-Zuweisung: Original (hnap_slotctl) und Kopie (ng_rx_ctl), einbau_m2.md §4 Nr. 4
    output wire [1:0]  d_dlc_pend_o,
    output wire [1:0]  d_dlc_pend_s,
    output wire [15:0] d_dl_asg_o,
    output wire [15:0] d_dl_asg_s,
    // ---- C1 (Systemprobe C1.11): Abgriffe für die Fristen Plan §1.3 Nr. 1, 2 und den Verlauf des Kontexts
    output wire [1:0]  d_c1_u2,          // ue_u2_akt (Pegel, Klasse KU)
    output wire [3:0]  d_c1_form,        // ng_sj_form des Schlitzauftrags
    output wire [5:0]  d_c1_maske,       // ng_sj_maske
    output wire [1:0]  d_c1_sw_start,    // ng_rx_slot -> ng_sw_rx: Softwerte beginnen
    output wire [1:0]  d_c1_sw_ende,     // alle 240 Softwerte geschrieben
    output wire [1:0]  d_c1_sw_fertig,   // ng_sw_rx: Steuerbereich ausgewertet
    output wire [1:0]  d_c1_sr_mess,     // ng_rx_ctl -> ng_sw_rx: Messwerte bzw. Verlust des Form-1-Auftrags
    output wire [5:0]  d_c1_sr_fehl,
    output wire [1:0]  d_c1_ld,          // ng_rx_slot: Ladeauftrag eines SE-Fensters (Form 1) angenommen
    output wire [7:0]  d_c1_ld_sym,      // sym_r dabei (1 = SE0, 2 = SE1, 3 = SE2)
    output wire [63:0] d_c1_ld_alter,    // wd_r dabei: Alter des Fensters in Abtastwerten
    output wire [7:0]  d_c1_kx_n,        // Kontextregister kx_n_r
    output wire [63:0] d_c1_kx_dth,      // kx_dth_r
    // ---- C2 (Systemprobe C2.15): Abgriffe für Klasse KT, Fristen Z1, Z2, Z6, Z8 der C2-Naht §8 (Kopf)
    output wire [1:0]  d_c2_t2,          // ue_t2_akt (Pegel, Klasse KT)
    output wire [1:0]  d_c2_qok,         // q_ok_stb (Puls)
    output wire [3:0]  d_c2_qok_slot,    // q_ok_slot
    output wire [5:0]  d_c2_qok_sf,      // q_ok_sf
    output wire [1:0]  d_c2_tp,          // ng_tx_ctl: Punkt P eines Tonsymbols
    output wire [1:0]  d_c2_tb,          // ng_tx_ctl: Punkt B eines Tonsymbols
    output wire [1:0]  d_c2_tsym,        // dabei e_slot[0]: 0 = T1, 1 = T2
    output wire [1:0]  d_c2_tpr,         // tp_r: P hat die PTT angefordert (gilt bei Punkt B)
    output wire [1:0]  d_c2_tfd,         // ng_rx_chain: t_fft_done (FFT des Tonfensters fertig)
    output wire [1:0]  d_c2_tkq,         // ng_ton_det: k_req (Paket Typ 8 steht an, Pegel)
    // ---- C3 (Systemprobe C3.16/C3.18): Abgriffe für ng_tbv, Sender und ng_slotctl (Kopf)
    output wire [1:0]  d_c3_tvj,         // ng_tbv: Dekodierauftrag angenommen
    output wire [13:0] d_c3_tvk,         // dabei tv_job_k (7 bit je Instanz)
    output wire [1:0]  d_c3_tvl,         // ng_tbv: tv_out_last
    output wire [1:0]  d_c3_u1,          // ng_tx_top: ue_u1_akt (Pegel)
    output wire [1:0]  d_c3_sbtx,        // ng_tx_top: cnt_sb_tx (Puls)
    output wire [1:0]  d_c3_epo,         // Stufe 2: ng_slotctl epoch_stb
    output wire [1:0]  d_c3_ra,          // Stufe 2: ng_slotctl ra_stb
    output wire [31:0] d_c3_ra_timing,   // dabei ra_timing (16 bit je Instanz)
    output wire [63:0] d_c3_ra_n0,       // dabei ra_n0
    output wire [1:0]  d_c3_akq,         // Stufe 2: ev_acq
    output wire [1:0]  d_c3_verl,        // Stufe 2: ev_loss
    output wire [53:0] d_c3_st,          // Stufe 2: sync_st (27 bit je Instanz)
    output wire [9:0]  d_c3_cnt          // Stufe 2: cnt_sy (5 bit je Instanz)
);
    reg [1:0] stau_akt = 2'b00;
    reg [1:0] sh_akt = 2'b00;           // C1.16: force auf den Handschlag des Schlitzauftrags liegt an
    reg [1:0] hn_akt = 2'b00, hn_stb = 2'b00;
    reg [15:0] hn_cnt [0:1];
    assign d_stau_akt = stau_akt | hn_akt;
    genvar k;
    generate
        for (k = 0; k < 2; k = k + 1) begin : g
`ifdef M1_TOP
            ng_top #(
                .HNAP_DBG(HNAP_DBG)
            ) t (
                .clk(clk), .rst_n(!rst[k]),
                .s_axi_awaddr(awaddr[18*k +: 18]), .s_axi_awvalid(awvalid[k]), .s_axi_awready(awready[k]),
                .s_axi_wdata(wdata[32*k +: 32]), .s_axi_wstrb(wstrb[4*k +: 4]), .s_axi_wvalid(wvalid[k]),
                .s_axi_wready(wready[k]), .s_axi_bresp(bresp[2*k +: 2]), .s_axi_bvalid(bvalid[k]),
                .s_axi_bready(bready[k]), .s_axi_araddr(araddr[18*k +: 18]), .s_axi_arvalid(arvalid[k]),
                .s_axi_arready(arready[k]), .s_axi_rdata(rdata[32*k +: 32]), .s_axi_rresp(rresp[2*k +: 2]),
                .s_axi_rvalid(rvalid[k]), .s_axi_rready(rready[k]), .irq_o(irq[k]),
                .l_clk(lclk), .adc_valid(adc_valid[k]), .adc_data_i(adc_i[16*k +: 16]),
                .adc_data_q(adc_q[16*k +: 16]), .dac_valid(dac_valid[k]), .dac_data_i(dac_i[16*k +: 16]),
                .dac_data_q(dac_q[16*k +: 16]), .ptt_o(ptt[k])
            );
            assign tx_stb[k]          = t.core_tx_stb;
            assign tx_i[16*k +: 16]   = t.core_tx_i;
            assign tx_q[16*k +: 16]   = t.core_tx_q;
            assign d_ant_stb[k]       = t.ant_stb;
`define KERN t.u_core
`else
            ng_core #(
                .HNAP_DBG(HNAP_DBG), .NG_N0_KORR_BS(N0K_BS), .NG_N0_KORR_UE(N0K_UE)
            ) u (
                .clk(clk), .rst(rst[k]),
                .s_axi_awaddr(awaddr[18*k +: 18]), .s_axi_awvalid(awvalid[k]), .s_axi_awready(awready[k]),
                .s_axi_wdata(wdata[32*k +: 32]), .s_axi_wstrb(wstrb[4*k +: 4]), .s_axi_wvalid(wvalid[k]),
                .s_axi_wready(wready[k]), .s_axi_bresp(bresp[2*k +: 2]), .s_axi_bvalid(bvalid[k]),
                .s_axi_bready(bready[k]), .s_axi_araddr(araddr[18*k +: 18]), .s_axi_arvalid(arvalid[k]),
                .s_axi_arready(arready[k]), .s_axi_rdata(rdata[32*k +: 32]), .s_axi_rresp(rresp[2*k +: 2]),
                .s_axi_rvalid(rvalid[k]), .s_axi_rready(rready[k]), .irq_o(irq[k]),
                .ant_stb(ant_stb[k]), .ant_i(ant_i[16*k +: 16]), .ant_q(ant_q[16*k +: 16]),
                .tx_stb(tx_stb[k]), .tx_i(tx_i[16*k +: 16]), .tx_q(tx_q[16*k +: 16]), .ptt_o(ptt[k]),
                .rf_enable(), .rst_fifo(), .rate_shift_rx(), .rate_shift_tx(),
                .pf_lclk_alive(1'b1), .pf_stat_lclk_hz(32'd0), .pf_stat_strobe(18'd0),
                .pf_err_rx_ovf(1'b0), .pf_err_tx_unf(1'b0), .pf_err_tx_sat(1'b0),
                .pf_err_lclk_stop(1'b0), .pf_err_budget(1'b0)
            );
            assign dac_i[16*k +: 16]  = 16'd0;
            assign dac_q[16*k +: 16]  = 16'd0;
            assign d_ant_stb[k]       = ant_stb[k];
`define KERN u
`endif
            assign d_tb_stb[k]            = `KERN.tb_stb;
            assign d_t_abs[32*k +: 32]    = `KERN.t_abs[31:0];
            assign d_tx_sym_start[k]      = `KERN.tx_sym_start;
            assign d_tx_frame[16*k +: 16] = `KERN.tx_frame;
            assign d_tx_sf[3*k +: 3]      = `KERN.tx_sf;
            assign d_tx_sym[6*k +: 6]     = `KERN.tx_sym;
            assign d_tx_smp[7*k +: 7]     = `KERN.u_tb.tx_smp;
            assign d_rx_sym_start[k]      = `KERN.rx_sym_start;
            assign d_rx_frame[16*k +: 16] = `KERN.rx_frame;
            assign d_rx_sf[3*k +: 3]      = `KERN.rx_sf;
            assign d_rx_sym[6*k +: 6]     = `KERN.rx_sym;
            assign d_epoch_pl[k]          = `KERN.rxc_epoch_stb;
            assign d_epoch_t[32*k +: 32]  = `KERN.rxc_epoch_t[31:0];
            assign d_tx_jump_big[k]       = `KERN.tx_jump_big;
            assign d_tb_lost[k]           = `KERN.tb_lost;
            assign d_txp_stb[k]           = `KERN.txp_stb;
            assign d_tx_sat[k]            = `KERN.u_tx.tx_sat;
            assign d_tx_errvec[10*k +: 10] = `KERN.u_tx.err_vec;
            assign d_lat_stb[k]           = `KERN.lat_stb;
            assign d_lat_par[k]           = `KERN.lat_par;
            assign d_lat_mask[6*k +: 6]   = `KERN.lat_mask;
            assign d_lat_need[k]          = `KERN.lat_need;
            assign d_lat_last[k]          = `KERN.lat_last;
            assign d_commit_pending[2*k +: 2] = `KERN.commit_pending;
            assign d_ue_ra_done[k]        = `KERN.ue_ra_done;
            assign d_ptt_state[k]         = `KERN.ptt_state;
            assign d_cj_valid[k]          = `KERN.u_tx.u_coder.job_valid & `KERN.u_tx.u_coder.job_ready;
            assign d_cj_kind[3*k +: 3]    = `KERN.u_tx.u_coder.job_kind;
            assign d_cj_stufe[4*k +: 4]   = `KERN.u_tx.u_coder.job_stufe;
            assign d_ev_sync_gain[k]      = `KERN.ev_sync_gain;
            assign d_ev_sync_loss[k]      = `KERN.ev_sync_loss;
            assign d_ev_rach[k]           = `KERN.ev_rach;
`ifdef C3_STUFE3
            assign d_rach_timing[16*k +: 16] = 16'd0;                  // C3 Stufe 3: Port entfallen (Kopf)
`else
            assign d_rach_timing[16*k +: 16] = `KERN.rach_timing;
`endif
            assign d_dlctrl_stb[k]        = `KERN.ue_dlctrl_stb;
            assign d_ue_dlctrl[32*k +: 32] = `KERN.ue_dlctrl;
`ifdef C3_STUFE2
            assign d_syncinfo_stb[k]      = 1'b0;                        // C3 Stufe 2: hnap_slotctl entfallen (Kopf)
            assign d_ue_syncinfo[32*k +: 32] = 32'd0;
`else
            assign d_syncinfo_stb[k]      = `KERN.u_rx.ue_syncinfo_stb;
            assign d_ue_syncinfo[32*k +: 32] = `KERN.ue_syncinfo;
`endif
`ifdef C3_STUFE3
            assign d_ctx_cmd_stb[k]       = 1'b0;                        // C3 Stufe 3: hnap_ctx_ram entfallen (Kopf)
            assign d_ctx_cmd[6*k +: 6]    = 6'd0;
            assign d_ctx_valid[16*k +: 16] = 16'd0;
`else
            assign d_ctx_cmd_stb[k]       = `KERN.ctx_cmd_stb;
            assign d_ctx_cmd[6*k +: 6]    = `KERN.ctx_cmd;
            assign d_ctx_valid[16*k +: 16] = `KERN.ctx_valid;
`endif
            assign d_err_in[6*k +: 6]     = `KERN.err_in;
            assign d_rxq_ovf[k]           = `KERN.rxq_ovf;
            assign d_sy_ev[k]             = `KERN.u_rx.u_sync.ev_valid;
            assign d_sy_kind[3*k +: 3]    = `KERN.u_rx.u_sync.ev_kind;
            assign d_sy_n[32*k +: 32]     = `KERN.u_rx.u_sync.ev_n;
            assign d_sy_acq[k]            = `KERN.u_rx.u_sync.ev_acq;
            assign d_sy_reset[k]          = `KERN.u_rx.u_sync.ev_reset;
            assign d_sy_try[5*k +: 5]     = `KERN.u_rx.u_sync.ev_try;
            assign d_sy_cfo[32*k +: 32]   = `KERN.u_rx.u_sync.cfo;
            assign d_st_valid[k]          = `KERN.st_valid;
            assign d_st_ent[12*k +: 12]   = `KERN.st_ent;
            assign d_st_sf[3*k +: 3]      = `KERN.st_sf;
            assign d_st_sym[6*k +: 6]     = `KERN.st_sym;
`ifdef C3_STUFE2
            assign d_ld_job[k]            = 1'b0;                        // C3 Stufe 2: alter Symbolpfad entfallen (Kopf)
`else
            assign d_ld_job[k]            = `KERN.u_rx.y_ld_valid & `KERN.u_rx.g_y & `KERN.u_rx.ld_job_ready;
`endif
`ifdef C3_STUFE3
            assign d_eq_job[k]            = 1'b0;                        // C3 Stufe 3: hnap_eq_track, hnap_rx_backend entfallen
            assign d_eq_pilot[k]          = 1'b0;
            assign d_eq_done[k]           = 1'b0;
            assign d_eq_dtheta[32*k +: 32] = 32'd0;
            assign d_bj[k]                = 1'b0;
            assign d_bj_type[4*k +: 4]    = 4'd0;
            assign d_bj_drop[k]           = 1'b0;
            assign d_eq_cell[k]           = 1'b0;
`else
            assign d_eq_job[k]            = `KERN.u_rx.eq_job_valid & `KERN.u_rx.eq_job_ready;
            assign d_eq_pilot[k]          = `KERN.u_rx.eq_job_pilot;
            assign d_eq_done[k]           = `KERN.u_rx.eq_done;
            assign d_eq_dtheta[32*k +: 32] = `KERN.u_rx.eq_res_dtheta;
            assign d_bj[k]                = `KERN.u_rx.bj_valid & `KERN.u_rx.bj_ready;
            assign d_bj_type[4*k +: 4]    = `KERN.u_rx.bj_type;
            assign d_bj_drop[k]           = `KERN.u_rx.bj_drop;
            assign d_eq_cell[k]           = `KERN.u_rx.eq_cell_valid;
`endif
            assign d_rx_i[16*k +: 16]     = `KERN.rx_i;
            assign d_rx_q[16*k +: 16]     = `KERN.rx_q;
            // ---- M2
            assign d_ng_ev[k]             = `KERN.u_rx.u_ngc.ev_hit;
            assign d_ng_job[k]            = `KERN.u_rx.u_ngc.sj_fire;      // C1.16: der Handschlag selbst (mit slot_halt 0)
            assign d_ng_n0[32*k +: 32]    = `KERN.u_rx.ng_sj_n0;
            assign d_ng_stufe[4*k +: 4]   = `KERN.u_rx.ng_sj_stufe;
            assign d_ng_kenn[8*k +: 8]    = `KERN.u_rx.ng_sj_kenn;
            assign d_ng_dth[32*k +: 32]   = `KERN.u_rx.ng_sj_dtheta;
            assign d_ng_mess[k]           = `KERN.u_rx.ng_mess_valid;
            assign d_ng_mkenn[8*k +: 8]   = `KERN.u_rx.ng_mess_kenn;
            assign d_ng_fehl[2*k +: 2]    = `KERN.u_rx.ng_mess_fehl;
            assign d_ng_commit[k]         = `KERN.u_rx.u_ngs.w_commit & ~`KERN.u_rx.u_ngs.dm_drop_r;
            assign d_ng_voll[2*k +: 2]    = `KERN.u_rx.u_ngs.u_sb.voll;
            assign d_ng_dj[k]             = `KERN.u_rx.ng_dj_valid & `KERN.u_rx.ng_dj_ready;
            assign d_ng_dtag[4*k +: 4]    = `KERN.u_rx.u_ngc.dtag_r;
            assign d_ng_dstufe[4*k +: 4]  = `KERN.u_rx.ng_dj_stufe;
            assign d_ng_dend[k]           = `KERN.u_rx.u_ngc.d_ende;
            assign d_ng_its[5*k +: 5]     = `KERN.u_rx.ng_do_its;
            assign d_ng_pstart[k]         = `KERN.u_rx.ng_pk_start;
            assign d_ng_pdone[k]          = `KERN.u_rx.ng_pk_done;
            assign d_ng_cnt_ok[k]         = `KERN.u_rx.ng_cnt_ok;
            assign d_ng_cnt_bad[k]        = `KERN.u_rx.ng_cnt_bad;
            assign d_ng_err_slot[k]       = `KERN.u_rx.ng_err_slot;
            assign d_ng_err_len[k]        = `KERN.u_rx.ng_err_len;
            assign d_ng_err_p[k]          = `KERN.u_rx.ng_err_p_r;
            assign d_ng_errvec[7*k +: 7]  = `KERN.u_rx.ng_err_vec;
            assign d_ng_sjerr[k]          = `KERN.u_rx.ng_sj_err;
            assign d_ng_djerr[k]          = `KERN.u_rx.ng_dj_err;
            assign d_ng_rst[k]            = `KERN.u_rx.ng_rst;
            assign d_tb_restart[k]        = `KERN.tb_restart;
            assign d_rq_alt_wait[k]       = `KERN.rxc_wr_valid & ~`KERN.rxc_wr_ready;
            assign d_rq_ng_wait[k]        = `KERN.u_rx.u_ngp.o_valid_r & ~`KERN.u_rx.u_ngp.wr_ready;
            assign d_rq_own[2*k +: 2]     = `KERN.rq_own_r;
            assign d_rq_busy[k]           = `KERN.rq_busy_r;
            assign d_rx_en[k]             = `KERN.ctrl[3];
`ifdef C3_STUFE2
            assign d_dlc_pend_o[k]        = 1'b0;                        // C3 Stufe 2: hnap_slotctl entfallen (Kopf)
            assign d_dl_asg_o[8*k +: 8]   = 8'd0;
`else
            assign d_dlc_pend_o[k]        = `KERN.u_rx.u_sc.dlc_pend_r;
            assign d_dl_asg_o[8*k +: 8]   = `KERN.u_rx.u_sc.dl_asg_r;
`endif
            assign d_dlc_pend_s[k]        = `KERN.u_rx.u_ngc.dlc_pend_r;
            assign d_dl_asg_s[8*k +: 8]   = `KERN.u_rx.u_ngc.dl_asg_r;
            // ---- C1
            assign d_c1_u2[k]             = `KERN.u_rx.ue_u2_akt;
            assign d_c1_form[2*k +: 2]    = `KERN.u_rx.ng_sj_form;
            assign d_c1_maske[3*k +: 3]   = `KERN.u_rx.ng_sj_maske;
            assign d_c1_sw_start[k]       = `KERN.u_rx.ng_sw_start;
            assign d_c1_sw_ende[k]        = `KERN.u_rx.ng_sw_ende;
            assign d_c1_sw_fertig[k]      = `KERN.u_rx.ng_sw_fertig;
            assign d_c1_sr_mess[k]        = `KERN.u_rx.ng_sr_mess;
            assign d_c1_sr_fehl[3*k +: 3] = `KERN.u_rx.ng_sr_fehl;
            assign d_c1_ld[k]             = `KERN.u_rx.u_ngs.i_ld_fire & `KERN.u_rx.u_ngs.f1_r & (`KERN.u_rx.u_ngs.st == 4'd8);
            assign d_c1_ld_sym[4*k +: 4]  = `KERN.u_rx.u_ngs.sym_r;
            assign d_c1_ld_alter[32*k +: 32] = `KERN.u_rx.u_ngs.wd_r;
            assign d_c1_kx_n[4*k +: 4]    = `KERN.u_rx.kx_n_r;
            assign d_c1_kx_dth[32*k +: 32] = `KERN.u_rx.kx_dth_r;
            // ---- C2
            assign d_c2_t2[k]             = `KERN.u_rx.ue_t2_akt;
            assign d_c2_qok[k]            = `KERN.u_rx.q_ok_stb;
            assign d_c2_qok_slot[2*k +: 2] = `KERN.u_rx.q_ok_slot;
            assign d_c2_qok_sf[3*k +: 3]  = `KERN.u_rx.q_ok_sf;
            assign d_c2_tp[k]             = `KERN.u_tx.u_ctl.t_p;
            assign d_c2_tb[k]             = `KERN.u_tx.u_ctl.t_b;
            assign d_c2_tsym[k]           = `KERN.u_tx.u_ctl.e_slot[0];
            assign d_c2_tpr[k]            = `KERN.u_tx.u_ctl.tp_r;
            assign d_c2_tfd[k]            = `KERN.u_rx.t_fft_done;
            assign d_c2_tkq[k]            = `KERN.u_rx.tk_req;
            // ---- C3 (Kopf)
            assign d_c3_tvj[k]            = `KERN.u_rx.u_ntv.tv_job_valid & `KERN.u_rx.u_ntv.tv_job_ready;
            assign d_c3_tvk[7*k +: 7]     = `KERN.u_rx.u_ntv.tv_job_k;
            assign d_c3_tvl[k]            = `KERN.u_rx.u_ntv.tv_out_valid & `KERN.u_rx.u_ntv.tv_out_last;
            assign d_c3_u1[k]             = `KERN.u_tx.ue_u1_akt;
            assign d_c3_sbtx[k]           = `KERN.u_tx.cnt_sb_tx;
`ifdef C3_STUFE2
            assign d_c3_epo[k]            = `KERN.u_rx.u_nsc.epoch_stb;
            assign d_c3_ra[k]             = `KERN.u_rx.u_nsc.ra_stb;
            assign d_c3_ra_timing[16*k +: 16] = `KERN.u_rx.u_nsc.ra_timing;
            assign d_c3_ra_n0[32*k +: 32] = `KERN.u_rx.u_nsc.ra_n0;
            assign d_c3_akq[k]            = `KERN.u_rx.u_nsc.ev_acq;
            assign d_c3_verl[k]           = `KERN.u_rx.u_nsc.ev_loss;
            assign d_c3_st[27*k +: 27]    = `KERN.u_rx.u_nsc.sync_st;
            assign d_c3_cnt[5*k +: 5]     = `KERN.u_rx.u_nsc.cnt_sy;
`else
            assign d_c3_epo[k]            = 1'b0;
            assign d_c3_ra[k]             = 1'b0;
            assign d_c3_ra_timing[16*k +: 16] = 16'd0;
            assign d_c3_ra_n0[32*k +: 32] = 32'd0;
            assign d_c3_akq[k]            = 1'b0;
            assign d_c3_verl[k]           = 1'b0;
            assign d_c3_st[27*k +: 27]    = 27'd0;
            assign d_c3_cnt[5*k +: 5]     = 5'd0;
`endif
            // Überlast erzwingen: Paketstrom 0xA6 vor dem Arbiter anhalten. Angelegt und gelöst wird nur, wenn kein
            // NG-Paket läuft und kein NG-Wort ansteht (sonst ginge ein Wort verloren oder doppelt in die RXQ).
            // Arbiter-Proben (halt): derselbe Halt, gelöst aber erst, wenn das nächste NG-Wort ansteht UND
            //   [2k]   ein altes Paket läuft – das NG-Wort muss dann auf dessen Ende warten;
            //   [2k+1] HALT_BJ Takte nach dem DLCTRL-Auftrag an das Backend (kurz vor dessen Ergebnis) – das NG-Paket
            //          läuft los, das alte DLCTRL-Paket trifft mitten hinein und muss warten.
            // C1.16: Schlitzablauf belegt (Kopf, slot_halt). Angelegt und gelöst mit der fallenden Flanke: an der steigenden
            // sähen die Register von ng_rx_slot, ng_ref_est und ng_rx_ctl den Handschlag im Takt des Lösens verschieden
            // (erprobt: ng_ref_est verpasste den Auftrag, der Schlitzablauf blieb hängen – ein Fehler des Eingriffs).
            always @(negedge clk) begin
                if (slot_halt[k] && !sh_akt[k]) begin
                    force `KERN.u_rx.u_ngs.job_fire = 1'b0;
                    force `KERN.u_rx.u_ngc.sj_fire = 1'b0;
                    sh_akt[k] <= 1'b1;
                end else if (!slot_halt[k] && sh_akt[k]) begin
                    release `KERN.u_rx.u_ngs.job_fire;
                    release `KERN.u_rx.u_ngc.sj_fire;
                    sh_akt[k] <= 1'b0;
                end
            end
            always @(posedge clk) begin
                if (!stau_akt[k] && !hn_akt[k]) begin
                    if ((stau[k] || halt[2*k] || halt[2*k+1]) && !(`KERN.rq_busy_r && (`KERN.rq_own_r == 2'd1)) &&
                        !`KERN.u_rx.u_ngp.o_valid_r) begin
                        force `KERN.g_ng = 1'b0;
                        if (stau[k]) begin
                            stau_akt[k] <= 1'b1;
                        end else begin
                            hn_akt[k] <= 1'b1;
                            hn_stb[k] <= halt[2*k+1];
                        end
                    end
                end else if (stau_akt[k]) begin
                    if (!stau[k]) begin
                        release `KERN.g_ng;
                        stau_akt[k] <= 1'b0;
                    end
                end else if (hn_stb[k] ? (hn_cnt[k] == HALT_BJ) : (`KERN.rq_busy_r && (`KERN.rq_own_r == 2'd0))) begin
                    // gelöst auch dann, wenn gerade kein NG-Wort ansteht (dann ohne Wartefall, aber ohne Rückstau)
                    release `KERN.g_ng;
                    hn_akt[k] <= 1'b0;
                end
`ifdef C3_STUFE3
                if (1'b0)                                              // C3 Stufe 3: kein Backend mehr (Kopf)
`else
                if (`KERN.u_rx.bj_valid && `KERN.u_rx.bj_ready && (`KERN.u_rx.bj_type == 4'd3))
`endif
                    hn_cnt[k] <= 16'd1;
                else if (hn_cnt[k] != 16'd0 && hn_cnt[k] != 16'hFFFF)
                    hn_cnt[k] <= hn_cnt[k] + 16'd1;
            end
        end
    endgenerate
endmodule

`default_nettype wire
