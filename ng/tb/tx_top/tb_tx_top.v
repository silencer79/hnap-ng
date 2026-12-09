// tb_tx_top.v - Pruefstand ng/tb/tx_top: Sendekette von HNAP-NG (ng_tx_top mit ng_tx_ctl, ng_tx_coder) im Kernaufbau
//
// Aufbau wie in ng_core (ohne Empfangskette, Ratenwandler und Plattformrand), Vorlage fpga_ng/tb/ap22/tb_ap22.v:
//   hnap_tb_strobe -> hnap_timebase (run = CTRL.tb_run) -> ng_tx_top (ng_tx_ctl, hnap_symtab mit symtab_ng1, ng_tx_coder
//   mit ng_ldpc_enc, hnap_mapper, ng_mapper, hnap_ofdm_tx, ng_ofdm_tx, ng_txlp, hnap_ptt); axil_bfm -> ng_axil_regs
//   (Register, TXMEM, Commit/Latch, NG_CFG); ng_ldpc_rom Port a.
// Die Pruefstands-Software spielt phy_pl_bs.c / phy_pl_ue.c (TXMEM, ASSIGN, TX_DESC, UE_ULCTRL, UE_RACH, COMMIT je
// Unterrahmen) und - am UE - den DLCTRL-Dekoder der Empfangskette (ue_dlctrl_stb bei rx_sym_start von DL-Symbol 2).
//
// Befehlsdatei +ops (32-bit-Worte, erzeugt von run_tx_top.py), wie tb_ap22:
//   [31:28] 1 AXW [17:0] Adresse, Folgewort Daten   2 WAIT [5:0] Symbol (TB_TX pollen)   3 LOG [27:20] Kennung [17:0]
//   11 BLK [27:0] K   14 ENDB   12 END_INIT   0 Ende. BS: Block K bei SF_TICK von K - 1; UE: bei DLCTRL von K.
// DLCTRL-Liste +dl (UE): Paare (K, ue_dlctrl), Ende K = ffffffff.
// Ereignisliste +ev (Paare): (1, pos) tx_flush einen Takt beim tb_stb mit Sendeposition pos (pos = K*4352 + sym*68 +
//   smp); (2, pos) Symbol-Auftrag fuer das Symbol ab pos zurueckziehen: von dessen Vorperiode bis zu seinem
//   tx_sym_start werden die beiden job_ready der OFDM-Sender auf 0 gezwungen (force); Ende ffffffff.
//
// Ausgaben (Bewertung in run_tx_top.py; die Testbench bewertet nichts):
//   <out>.smp  je tx_stb "pos I Q sat first ptt" (pos = Sendeposition des zugehoerigen tb_stb)
//   <out>.log  E bit cyc pos (err_vec-Pulse), C kind stufe rv par slot cyc (Coder-Annahme), D cyc err len (Coder
//              fertig), S pos cyc (tx_sym_start), O pos send cells ent (Symbol-Auftrag angenommen), L ... (Latch),
//              T cyc (tx_stb-Abstand zu tb_stb != 4), LOG kennung adresse wert, BLK/BLKEND
//              C1: LT K cyc (lt-Ereignis von Symbol 0 des Unterrahmens K),
//              W adr bit cyc (Bitspeicher-Schreibzugriff des Coder-Auftrags kind 6), U wert cyc pos pos_rx
//              (ue_u2_akt wechselt; pos/pos_rx = Sende- bzw. Empfangsposition des letzten tb_stb), L ... cyc (Takt
//              des Latch-Pulses am Zeilenende)
//   <out>.sum  KEY=VALUE
//
// C1 (ng/fpga/c1_naht.md §3, Arbeitspaket C1.9): ng_tx_top bekommt sw_en = NG_CFG[4] und lat_sw0/lat_sw1 aus
//   ng_axil_regs; der Fensterbus von ng_axil_regs ist wie in ng_core an die Symboltafel von ng_tx_top angeschlossen
//   (Fenster SYMTAB 0x01000, ohne CTRL.rst_tx; andere Fenster antworten wie die Luecke in ng_core). So laedt die
//   Pruefstands-Software symtab_ng2 wie fpga_ng/sw (pl_common.c) ueber das Fenster; ohne Laden gilt symtab_ng1.
//
// C2 (ng/fpga/c2_naht.md §3, Arbeitspaket C2.8, geprueft in C2.14): ng_tx_top bekommt ton_en = NG_CFG[6] & NG_CFG[4]
//   (wie ng_core), ue_ton aus ng_axil_regs (UE_TON), ue_sr_done und ue_ton_st zurueck an ng_axil_regs, TON_FILE =
//   schlitz_ton.hex. q_ok_stb/q_ok_slot/q_ok_sf (sonst aus ng_rx_chain) spielt die Liste +qok: Paare (pos, {sf[2:0],
//   slot[1:0]}), Puls einen Takt nach dem tb_stb mit Sendeposition pos; Ende ffffffff. Die DL-Zuteilung (art je
//   DL-Schlitz in ue_dlctrl[7:0]) steht wie bisher in +dl.
//   Neue Logzeilen: TP pos sym la_on cyc (PTT-Vorschau von UL-Symbol 14/30 am UE), TO pos send ton sr srton cyc (Symbol-
//   Auftrag Typ 13 angenommen; ton hexadezimal), SD pos cyc (ue_sr_done), TS wert pos cyc (ue_ton_st wechselt,
//   hexadezimal), T2 wert cyc pos pos_rx (ue_t2_akt wechselt), TC pos cyc (cnt_ton_tx), QK pos wert cyc (q_ok_stb).
//
// C3 (ng/fpga/c3_naht.md §7, Arbeitspaket C3.10, geprüft in C3.12): lat_sw0/lat_sw1 28 bit ([19] sb_valid, [27:20]
//   sb_l aus ng_axil_regs, C3.5); neue Ausgänge ue_u1_akt und cnt_sb_tx von ng_tx_top. Die Prüfstands-Software schreibt
//   den Ring des Systemblocks ins TXMEM (Parität p, Schlitz 2 ab Byte 448) und SW_TAB<p> mit sb_valid/sb_l, am UE den
//   Ring der Anfrage (Parität 0, Schlitz 3 ab Byte 448) und dann UE_RACH = {send, ring_l} (Befehle in +ops).
//   Neue Logzeilen: WB adr bit cyc (Bitspeicher-Schreibzugriff des Coder-Auftrags kind 7), U1 wert cyc pos pos_rx
//   (ue_u1_akt wechselt), SB pos cyc (cnt_sb_tx); neue Summe N_SB_TX.
// C4.9 (Sondierung, ng/fpga/c4_naht.md §5.1): UE_TON ganz (11 bit) an ng_tx_top, ue_sond_done/ue_sond_st zurück an
//   ng_axil_regs; Zeilen SP pos la_on cyc (PTT-Vorschau UL 32), SN pos cyc (ue_sond_done), SA wert cyc pos pos_rx
//   (ue_sond_akt wechselt), SS wert pos cyc (ue_sond_st wechselt); neue Summe N_SOND_DONE.
`timescale 1ns/1ps
`default_nettype none

module tb_tx_top;
    parameter ROM_DIR  = "../../../fpga_ng/rtl/rom/";
    parameter NROM_DIR = "../../rtl/rom/";

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    integer cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    /* verilator lint_off UNUSEDSIGNAL */
    reg [1023:0] ops_file, dl_file, ev_file, out_pre;
    reg [1023:0] qk_file;                               // C2
    integer      kend, pace, seed;
    reg          have_dl, have_ev;
    reg          have_qk;                               // C2
    reg [31:0]   ops   [0:131071];
    reg [31:0]   dlmem [0:4095];
    reg [31:0]   evmem [0:1023];
    reg [31:0]   qkmem [0:4095];                        // C2

    wire smp_stb;
    wire [31:0] stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(1'b1), .smp_stb(smp_stb), .smp_cnt(), .mode_o(stb_mode));

    wire [17:0] awaddr, araddr;
    wire        awvalid, awready, wvalid, wready, bvalid, bready, arvalid, arready, rvalid, rready;
    wire [31:0] wdata, rdata;
    wire [3:0]  wstrb;
    wire [1:0]  bresp, rresp;

    axil_bfm #(.AW(18)) u_bfm (
        .clk(clk), .awaddr(awaddr), .awvalid(awvalid), .awready(awready), .wdata(wdata), .wstrb(wstrb),
        .wvalid(wvalid), .wready(wready), .bresp(bresp), .bvalid(bvalid), .bready(bready),
        .araddr(araddr), .arvalid(arvalid), .arready(arready), .rdata(rdata), .rresp(rresp),
        .rvalid(rvalid), .rready(rready)
    );

    wire        irq_o;
    wire [11:0] ctrl;
    wire [1:0]  role;
    wire [8:0]  compat;
    wire [15:0] rx_offset_smp, ul_offset_smp;
    wire [12:0] timing_advance;
    wire [28:0] sched;
    wire [26:0] ptt_cfg;
    wire [16:0] ue_rach;
    wire [9:0]  ng_cfg;
    wire        tb_set_epoch_stb;
    wire [47:0] tb_set_epoch;
    wire        lat_stb, lat_par, lat_last, lat_need;          // C3 Stufe 3: ohne lat_ucslot
    wire [5:0]  lat_mask;
    wire [31:0] lat_desc0, lat_desc1;                            // C3 Stufe 3: ohne lat_assign0/1, lat_ulctrl
    wire [1:0]  commit_pending;
    wire        ue_ra_done;
    wire        txm_en, txm_par, txm_valid;
    wire [1:0]  txm_slot;
    wire [8:0]  txm_idx;
    wire [7:0]  txm_byte;
    reg         ue_dlctrl_stb = 1'b0;
    reg  [31:0] ue_dlctrl = 32'd0;
    wire        err_tx_sat, err_budget;
    wire [9:0]  err_vec;
    wire        ptt_state, ptt_o;

    wire        tb_stb, tb_valid;
    wire [47:0] t_abs;
    wire [15:0] tx_frame, rx_frame, pt_frame, lt_frame;
    wire [2:0]  tx_sf, rx_sf, pt_sf, lt_sf;
    wire [5:0]  tx_sym, rx_sym, pt_sym, lt_sym;
    wire [6:0]  tx_smp, rx_smp, pt_smp, lt_smp;
    wire [31:0] tb_tx, tb_rx;
    wire        tx_sym_start, rx_sym_start, rx_sym_end, pt_sym_start, lt_sym_start, sf_tick;
    wire        tx_jump, tx_jump_big, tb_restart, epoch_valid, epoch_err, tx_pend;
    wire        tx_idle, tx_quiet;
    wire [27:0] lat_sw0, lat_sw1;                       // C1; C3: 28 bit
    wire        ue_u2_akt;                              // C1
    wire        ue_u1_akt;                              // C3
    wire        cnt_sb_tx;                              // C3
    wire [10:0] ue_ton_c4;                              // C4: UE_TON 11 bit; C4.9: ganz an ng_tx_top ([10] sond)
    wire        ue_sond_done, ue_sond_st, ue_sond_akt;  // C4.9: Sondierung (ng_tx_top -> ng_axil_regs bzw. Beobachtung)
    wire        ue_sr_done;                             // C2
    wire [13:0] ue_ton_st;                              // C2
    wire        ue_t2_akt;                              // C2
    wire        cnt_ton_tx;                             // C2
    reg         q_ok_stb = 1'b0;                        // C2: aus der Liste +qok
    reg  [1:0]  q_ok_slot = 2'd0;
    reg  [2:0]  q_ok_sf = 3'd0;
    // C1: Fensterbus wie ng_core (SYMTAB -> ng_tx_top, sonst Antwort der Luecke)
    wire        xb_req, xb_we, xb_tx_ack;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata, xb_tx_rdata;
    wire [3:0]  xb_wstrb;
    wire        xb_sel_st = xb_req && (xb_addr[15:10] == 6'd1) && !ctrl[8];
    reg         xb_gap_r = 1'b0;
    always @(posedge clk)
        xb_gap_r <= rst ? 1'b0 : (xb_req && (xb_addr[15:10] != 6'd1) && !xb_gap_r);

    ng_axil_regs u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(irq_o),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_tx_ack | xb_gap_r), .xb_rdata(xb_tx_ack ? xb_tx_rdata : 32'd0),                 // C1
        .rxq_level(13'd0), .rxq_rdata(32'd0), .rxq_pop(), .rxq_ovf(1'b0),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(), .loop_delay(), .loop_cfo(), .loop_gain(),
        .rate_shift(), .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp),
        .timing_advance(timing_advance), .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(),
        .ue_rach(ue_rach), .ring_ctrl(), .trace_sel(),                                              // C3 Stufe 3
        .ng_cfg(ng_cfg),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),                           // C3 Stufe 3
        .sf_tick(sf_tick), .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),
        .lat_last(lat_last), .lat_need(lat_need),                                                   // C3 Stufe 3
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .commit_pending(commit_pending), .commit_open(), .ue_ra_done(ue_ra_done),
        .lat_sw0(lat_sw0), .lat_sw1(lat_sw1),                                                       // C1
        .ue_ton(ue_ton_c4), .ue_sr_done(ue_sr_done), .ue_ton_st(ue_ton_st),                         // C2; C4: 11 bit
        .ue_sond_done(ue_sond_done), .stell_done(1'b0), .ng_ta_ist(16'd0), .ng_pegel_ist(7'd0),            // C4: Ruhewerte
        .stell_wirksam(1'b0), .ue_sond_st(ue_sond_st), .ktx_m(4'd0), .ktx_idx_akt(6'd0), .cnt_c4(2'd0),
        .ng_ktx_cfg(), .ng_mittel(), .ng_ta_soll(), .ng_pegel_soll(), .ng_stell_ab(), .ng_ktx_idx(),
        .ng_stell_wr(), .ta_alt_wr(), .ng_ktx_hg_neu(), .ng_ktx_alle(), .lat_sond0(), .lat_sond1(),
        .st_lclk_alive(1'b0), .st_synced(1'b0), .st_synced_once(1'b0), .st_timebase_lost(1'b0),
        .st_ptt(ptt_state), .st_sync_state(8'd0), .st_s1_tries(8'd0), .tb_tx(tb_tx), .tb_rx(tb_rx),
        .t_abs(t_abs), .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),                         // C3 Stufe 3
        .ring_wptr(32'd0), .sync_cfo(32'd0), .sync_e(38'd0), .sync_t(32'd0), .lat_loop(32'd0),
        .stat_lclk_hz(32'd0), .stat_strobe(18'd0), .ev_rach(1'b0), .ev_sync_gain(1'b0),
        .ev_sync_loss(1'b0), .ev_smp_tick(1'b0), .ev_trig(1'b0),
        .err_in({err_budget, 1'b0, 1'b0, err_tx_sat, 1'b0, 1'b0}), .cnt_inc(10'd0)                                       // C3 Stufe 3: ohne vit_qlevel
    );

    hnap_timebase u_tb (
        .clk(clk), .rst(rst | ctrl[10]), .smp_stb(smp_stb),
        .run(ctrl[1]), .role_tx(role[0]), .role_rx(role[1]),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .ptt_lead(ptt_cfg[11:0]), .sched_sym(sched[5:0]), .latch_lead(sched[11:8]), .smp_tick_n(sched[28:16]),
        .epoch_stb(tb_set_epoch_stb), .epoch_t(tb_set_epoch), .tx_idle(tx_idle), .tx_quiet(tx_quiet),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym), .tx_smp(tx_smp),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(pt_frame), .pt_sf(pt_sf), .pt_sym(pt_sym), .pt_smp(pt_smp),
        .lt_frame(lt_frame), .lt_sf(lt_sf), .lt_sym(lt_sym), .lt_smp(lt_smp),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(tx_sym_start), .rx_sym_start(rx_sym_start), .rx_sym_end(rx_sym_end),
        .pt_sym_start(pt_sym_start), .lt_sym_start(lt_sym_start), .sf_tick(sf_tick), .resync_arm(),
        .ra_window(), .smp_tick(), .tx_jump(tx_jump), .tx_jump_big(tx_jump_big), .rx_jump(), .rx_jump_big(),
        .pt_jump_big(), .lt_jump_big(), .tb_restart(tb_restart), .tb_lost(), .epoch_valid(epoch_valid),
        .epoch_err(epoch_err), .tx_pend(tx_pend), .cfg_upd()
    );

    wire        lrom_ten, lrom_ken;
    wire [9:0]  lrom_taddr;
    wire [11:0] lrom_kaddr;
    wire [17:0] lrom_tdata, lrom_kdata;

    ng_ldpc_rom #(.KANTEN_DATEI({NROM_DIR, "ldpc_kanten.hex"}), .TABELLE_DATEI({NROM_DIR, "ldpc_tabelle.hex"})) u_lrom (
        .clk(clk),
        .a_ken(lrom_ken), .a_kaddr(lrom_kaddr), .a_kdata(lrom_kdata),
        .a_ten(lrom_ten), .a_taddr(lrom_taddr), .a_tdata(lrom_tdata),
        .b_ken(1'b0), .b_kaddr(12'd0), .b_kdata(), .b_ten(1'b0), .b_taddr(10'd0), .b_tdata()
    );

    reg flush_inj = 1'b0;
    /* verilator lint_on UNUSEDSIGNAL */

    wire               tx_stb, tx_sat, tx_first;
    wire signed [15:0] tx_i, tx_q;
    wire [6:0]         tx_n;

    ng_tx_top #(
        .SYMTAB_FILE ({NROM_DIR, "symtab_ng1.hex"}),
        .S0_FILE     ({ROM_DIR, "s0_sign.hex"}),
        .S1_FILE     ({ROM_DIR, "s1_sign.hex"}),
        .TW_FILE     ({ROM_DIR, "twiddle64_tx_s20p18.hex"}),
        .PRE_FILE    ({ROM_DIR, "preamble_i16.hex"}),
        .MAP_FILE    ({NROM_DIR, "schlitz_map.hex"}),
        .REF_FILE    ({NROM_DIR, "schlitz_ref.hex"}),
        .PILOT_FILE  ({NROM_DIR, "schlitz_pilot.hex"}),
        .G33_FILE    ({NROM_DIR, "schlitz_g33.hex"}),
        .TON_FILE    ({NROM_DIR, "schlitz_ton.hex"}),                                              // C2
        .PEGEL_FILE  ({NROM_DIR, "schlitz_pegel.hex"})                                             // C4.9
    ) u_top (
        .clk(clk), .rst(rst | ctrl[8]),
        .role_tx(role[0]), .tx_enable(ctrl[2]), .compat_tx_wrap(compat[1]), .compat_ptt_gap(compat[4]),
        .ptt_cfg(ptt_cfg), .win_en(ng_cfg[8]), .lp_en(ng_cfg[9]),
        .sw_en(ng_cfg[4]), .lat_sw0(lat_sw0), .lat_sw1(lat_sw1), .ue_u2_akt(ue_u2_akt),            // C1
        .ton_en(ng_cfg[6] & ng_cfg[4]), .ue_ton(ue_ton_c4), .q_ok_stb(q_ok_stb), .q_ok_slot(q_ok_slot),  // C2
        .pegel(7'd0),                                                                               // C4.9: Stand C3
        .q_ok_sf(q_ok_sf), .ue_sr_done(ue_sr_done), .ue_ton_st(ue_ton_st), .ue_t2_akt(ue_t2_akt),
        .cnt_ton_tx(cnt_ton_tx),
        .ue_u1_akt(ue_u1_akt), .cnt_sb_tx(cnt_sb_tx),                                               // C3
        .ue_sond_done(ue_sond_done), .ue_sond_st(ue_sond_st), .ue_sond_akt(ue_sond_akt),            // C4.9
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_jump_big | tb_restart | flush_inj), .epoch_valid(role[1] ? epoch_valid : 1'b1),
        .tx_pend(tx_pend), .tx_quiet(tx_quiet), .tx_idle(tx_idle),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),                                  // C3 Stufe 3
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .commit_pending(commit_pending), .ue_rach(ue_rach), .ue_ra_done(ue_ra_done),
        .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .lrom_ten(lrom_ten), .lrom_taddr(lrom_taddr), .lrom_tdata(lrom_tdata),
        .lrom_ken(lrom_ken), .lrom_kaddr(lrom_kaddr), .lrom_kdata(lrom_kdata),
        .xb_sel(xb_sel_st), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_tx_ack), .xb_rdata(xb_tx_rdata),                                                 // C1
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_n(tx_n), .tx_first(tx_first),
        .ptt_o(ptt_o), .ptt_state(ptt_state),
        .err_tx_sat(err_tx_sat), .err_budget(err_budget), .err_vec(err_vec)
    );

    // ---- Beobachtung (hierarchisch, nur gelesen) -------------------------------------------------------
    /* verilator lint_off UNUSEDSIGNAL */
    wire        o_acc    = u_top.u_ctl.oj_valid & u_top.u_ctl.oj_ready;
    wire        c_acc    = u_top.u_coder.job_valid & u_top.u_coder.job_ready;
    wire        c_done   = u_top.u_coder.done;
    wire [15:0] ord_frame = u_top.u_ctl.ord_frame;
    wire [2:0]  ord_sf    = u_top.u_ctl.ord_sf;
    wire [5:0]  ord_sym   = u_top.u_ctl.ord_sym;

    function integer kof;
        input [15:0] fr;
        input [2:0]  sf;
        integer      f, s;
        begin
            f = {16'd0, fr};
            if (fr[15])
                f = f - 65536;
            s = {29'd0, sf};
            kof = f * 8 + s;
        end
    endfunction

    integer f_smp, f_log, f_sum;
    reg     files_open = 1'b0;
    integer pos_q, k;
    // Sendeposition des anliegenden Abtastwerts (gilt mit tb_stb): K * 4352 + sym * 68 + smp, K = frame * 8 + sf
    wire signed [31:0] pos_tb = kof(tx_frame, tx_sf) * 4352 + {26'd0, tx_sym} * 68 + {25'd0, tx_smp};
    // C1: Empfangsposition (Zeitlinie rx der Zeitbasis), gilt mit tb_stb
    wire signed [31:0] pos_rx_tb = kof(rx_frame, rx_sf) * 4352 + {26'd0, rx_sym} * 68 + {25'd0, rx_smp};
    integer pos_rx_q = -1000000;
    reg     u2_q = 1'b0;
    integer n_ev [0:9];
    integer n_out = 0, n_txsat = 0, n_budget = 0, n_ra_done = 0, n_lat = 0, n_ord = 0, n_cod = 0, n_flush = 0;
    integer n_txstb_bad = 0, n_sw_err = 0, n_blocks = 0, n_miss_block = 0, n_axw = 0, n_axr = 0, n_wd = 0;
    integer n_tx_jump_big = 0, n_epoch_err = 0, n_dlctrl = 0, n_late_irq = 0, n_err_irq = 0, n_force = 0;
    integer c_t0 = 0, n_stb_ungleich = 0;
    integer w_n = 0, w_erst = -1, w_letzt = -1, m_t0 = 0;
    reg     w_vor = 1'b0;               // Schreibzugriff auf den Bitspeicher im Vortakt
    reg [3:0] stb_sr = 4'd0;
    integer n_sr_done = 0, n_ton_tx = 0, n_qok = 0;      // C2
    reg     t2_q = 1'b0;                                 // C2: ue_t2_akt im Vortakt
    reg [13:0] ts_q = 14'd0;                             // C2: ue_ton_st im Vortakt
    integer n_sb_tx = 0;                                 // C3
    reg     u1_q = 1'b0;                                 // C3: ue_u1_akt im Vortakt
    reg     sa_q = 1'b0, ss_q = 1'b0;                    // C4.9: ue_sond_akt, ue_sond_st im Vortakt
    integer n_sond_done = 0;                             // C4.9
    /* verilator lint_on UNUSEDSIGNAL */

    always @(posedge clk) begin
        if (files_open) begin
            if (tb_stb) begin
                pos_q  <= pos_tb;
                pos_rx_q <= pos_rx_tb;                  // C1
                if (lt_sym_start && lt_sym == 6'd0)     // C1: lt-Ereignis von Symbol 0 (Unterrahmen K der lt-Linie)
                    $fdisplay(f_log, "LT %0d %0d", kof(lt_frame, lt_sf), cyc);
                if (tx_sym_start)
                    $fdisplay(f_log, "S %0d %0d", pos_tb, cyc);
                if (tx_jump_big) n_tx_jump_big = n_tx_jump_big + 1;
                if (epoch_err) n_epoch_err = n_epoch_err + 1;
            end
            stb_sr <= {stb_sr[2:0], tb_stb};
            if (tx_stb != stb_sr[3]) begin
                n_txstb_bad = n_txstb_bad + 1;
                $fdisplay(f_log, "T %0d", cyc);
            end
            if (tx_stb) begin
                $fdisplay(f_smp, "%0d %0d %0d %0d %0d %0d", pos_q, tx_i, tx_q, tx_sat, tx_first, ptt_state);
                n_out = n_out + 1;
            end
            for (k = 0; k < 10; k = k + 1)
                if (err_vec[k]) begin
                    n_ev[k] = n_ev[k] + 1;
                    $fdisplay(f_log, "E %0d %0d %0d", k, cyc, pos_q);
                end
            if (err_budget) n_budget = n_budget + 1;
            if (err_tx_sat) n_txsat = n_txsat + 1;
            if (ue_ra_done) n_ra_done = n_ra_done + 1;
            if (flush_inj) n_flush = n_flush + 1;
            if (o_acc) begin
                n_ord = n_ord + 1;
                $fdisplay(f_log, "O %0d %0d %0d %03x", kof(ord_frame, ord_sf) * 4352 + {26'd0, ord_sym} * 68,
                          u_top.u_ctl.oj_send, u_top.u_ctl.oj_cells, u_top.u_ctl.oj_ent);
            end
            // Bitspeicher-Schreibzugriffe je Coder-Auftrag (Zahl, erste und letzte Adresse, Zugriff im Takt vor done)
            if (u_top.u_coder.mon_bw_en) begin
                if (w_n == 0) w_erst = {18'd0, u_top.u_coder.mon_bw_addr};
                w_letzt = {18'd0, u_top.u_coder.mon_bw_addr};
                w_n = w_n + 1;
            end
            if (c_acc) begin
                c_t0 = cyc;
                w_n = 0;
                w_erst = -1;
                w_letzt = -1;
                $fdisplay(f_log, "C %0d %0d %0d %0d %0d %0d", u_top.u_coder.job_kind, u_top.u_coder.job_stufe,
                          u_top.u_coder.job_rv, u_top.u_coder.job_par, u_top.u_coder.job_slot, cyc);
            end
            if (c_done) begin
                n_cod = n_cod + 1;
                $fdisplay(f_log, "D %0d %0d %0d %0d %0d %0d %0d %0d", cyc, u_top.u_coder.err, u_top.u_coder.done_len,
                          cyc - c_t0, w_n, w_erst, w_letzt, w_vor);
            end
            w_vor <= u_top.u_coder.mon_bw_en;
            // C1: Schreibzugriffe des Steuerwort-Auftrags (kind 6) einzeln
            if (u_top.u_coder.mon_bw_en && u_top.u_coder.sw_act_r)
                $fdisplay(f_log, "W %0d %0d %0d", u_top.u_coder.mon_bw_addr, u_top.u_coder.mon_bw_bit, cyc);
            // C1: ue_u2_akt (Pegel) mit Sende- und Empfangsposition des letzten tb_stb
            u2_q <= ue_u2_akt;
            if (ue_u2_akt != u2_q)
                $fdisplay(f_log, "U %0d %0d %0d %0d", ue_u2_akt, cyc, pos_q, pos_rx_q);
            // C2: Töne - PTT-Vorschau von UL 14/30 (UE), Aufträge Typ 13, ue_sr_done, ue_ton_st, ue_t2_akt, cnt_ton_tx
            if (role[0] && u_top.la_stb && (u_top.u_ctl.cur_sym_r == 6'd14 || u_top.u_ctl.cur_sym_r == 6'd30))
                $fdisplay(f_log, "TP %0d %0d %0d %0d", pos_q, u_top.u_ctl.cur_sym_r, u_top.la_on, cyc);
            if (o_acc && u_top.u_ctl.oj_ent[11:8] == 4'd13)
                $fdisplay(f_log, "TO %0d %0d %02x %0d %0d %0d", kof(ord_frame, ord_sf) * 4352 + {26'd0, ord_sym} * 68,
                          u_top.u_ctl.oj_send, u_top.u_ctl.oj_ton, u_top.u_ctl.oj_sr, u_top.u_ctl.oj_srton, cyc);
            if (ue_sr_done) begin
                n_sr_done = n_sr_done + 1;
                $fdisplay(f_log, "SD %0d %0d", pos_q, cyc);
            end
            ts_q <= ue_ton_st;
            if (ue_ton_st != ts_q)
                $fdisplay(f_log, "TS %04x %0d %0d", ue_ton_st, pos_q, cyc);
            t2_q <= ue_t2_akt;
            if (ue_t2_akt != t2_q)
                $fdisplay(f_log, "T2 %0d %0d %0d %0d", ue_t2_akt, cyc, pos_q, pos_rx_q);
            if (cnt_ton_tx) begin
                n_ton_tx = n_ton_tx + 1;
                $fdisplay(f_log, "TC %0d %0d", pos_q, cyc);
            end
            if (q_ok_stb) begin
                n_qok = n_qok + 1;
                $fdisplay(f_log, "QK %0d %0d %0d", pos_q, {q_ok_sf, q_ok_slot}, cyc);
            end
            // C3: Schreibzugriffe des Block-Auftrags (kind 7) einzeln, ue_u1_akt (Pegel), cnt_sb_tx (Puls)
            if (u_top.u_coder.mon_bw_en && u_top.u_coder.bk_act_r)
                $fdisplay(f_log, "WB %0d %0d %0d", u_top.u_coder.mon_bw_addr, u_top.u_coder.mon_bw_bit, cyc);
            u1_q <= ue_u1_akt;
            if (ue_u1_akt != u1_q)
                $fdisplay(f_log, "U1 %0d %0d %0d %0d", ue_u1_akt, cyc, pos_q, pos_rx_q);
            if (cnt_sb_tx) begin
                n_sb_tx = n_sb_tx + 1;
                $fdisplay(f_log, "SB %0d %0d", pos_q, cyc);
            end
            // C4.9: Sondierung - PTT-Vorschau von UL 32, Aufträge Typ 14, ue_sond_done (Puls), ue_sond_st, ue_sond_akt
            if (role[0] && u_top.la_stb && u_top.u_ctl.cur_sym_r == 6'd32)
                $fdisplay(f_log, "SP %0d %0d %0d", pos_q, u_top.la_on, cyc);
            if (ue_sond_done) begin
                n_sond_done = n_sond_done + 1;
                $fdisplay(f_log, "SN %0d %0d", pos_q, cyc);
            end
            sa_q <= ue_sond_akt;
            if (ue_sond_akt != sa_q)
                $fdisplay(f_log, "SA %0d %0d %0d %0d", ue_sond_akt, cyc, pos_q, pos_rx_q);
            ss_q <= ue_sond_st;
            if (ue_sond_st != ss_q)
                $fdisplay(f_log, "SS %0d %0d %0d", ue_sond_st, pos_q, cyc);
            // ng_mapper je Datensymbol: Takte von sym_start bis sym_done, Modulation, Zellen
            if (u_top.u_ngmap.sym_start && !u_top.u_ngmap.sym_busy)
                m_t0 = cyc;
            if (u_top.u_ngmap.sym_done)
                $fdisplay(f_log, "M %0d %0d %0d", cyc - m_t0, u_top.u_ngmap.mod_r, u_top.u_ngmap.sym_ncell);
            if (u_top.ho_stb != u_top.no_stb)
                n_stb_ungleich = n_stb_ungleich + 1;
            if (lat_stb) begin
                n_lat = n_lat + 1;
                $fdisplay(f_log, "L %0d %0d %02x %0d %0d %0d %0d %0d", kof(lt_frame, lt_sf), lat_par, lat_mask, 1'b0,   // C3 Stufe 3: lat_ucslot entfällt (Format bleibt)
                          lat_last, lat_need, commit_pending[lat_par], cyc);                       // C1: + cyc
            end
        end
    end

    // ---- Ereignisse: Flush, zurueckgezogener Symbol-Auftrag ---------------------------------------------
    integer ev_ptr = 0, wd_pos = 0;
    reg     wd_on = 1'b0;
    always @(posedge clk) begin
        flush_inj <= 1'b0;
        if (files_open && have_ev && tb_stb) begin
            if (wd_on && tx_sym_start) begin
                release u_top.ho_ready;
                release u_top.no_ready;
                wd_on = 1'b0;
            end
            if (evmem[ev_ptr] == 32'd1 && $signed(evmem[ev_ptr + 1]) == pos_tb) begin
                flush_inj <= 1'b1;
                ev_ptr = ev_ptr + 2;
            end else if (evmem[ev_ptr] == 32'd2 && tx_sym_start && $signed(evmem[ev_ptr + 1]) == pos_tb + 68) begin
                force u_top.ho_ready = 1'b0;
                force u_top.no_ready = 1'b0;
                wd_on = 1'b1;
                n_force = n_force + 1;
                ev_ptr = ev_ptr + 2;
            end
        end
    end

    // ---- DLCTRL-Dekoder (UE): bei rx_sym_start von DL-Symbol 2 -----------------------------------------
    integer dl_ptr = 0;
    integer rk;
    always @(posedge clk) begin
        ue_dlctrl_stb <= 1'b0;
        if (files_open && have_dl && tb_stb && rx_sym_start && rx_sym == 6'd2) begin
            rk = kof(rx_frame, rx_sf);
            while (dlmem[dl_ptr] != 32'hFFFF_FFFF && $signed(dlmem[dl_ptr]) < rk)
                dl_ptr = dl_ptr + 2;
            if (dlmem[dl_ptr] != 32'hFFFF_FFFF && $signed(dlmem[dl_ptr]) == rk) begin
                ue_dlctrl     <= dlmem[dl_ptr + 1];
                ue_dlctrl_stb <= 1'b1;
                n_dlctrl = n_dlctrl + 1;
                dl_ptr = dl_ptr + 2;
            end
        end
    end

    // ---- C2: Pruefsummen der DL-Datenpakete (+qok): q_ok_stb einen Takt nach dem tb_stb mit Sendeposition pos --------
    integer    qk_ptr = 0;
    reg [31:0] qk_w;
    always @(posedge clk) begin
        q_ok_stb <= 1'b0;
        if (files_open && have_qk && tb_stb) begin
            while (qkmem[qk_ptr] != 32'hFFFF_FFFF && $signed(qkmem[qk_ptr]) < pos_tb)
                qk_ptr = qk_ptr + 2;
            if (qkmem[qk_ptr] != 32'hFFFF_FFFF && $signed(qkmem[qk_ptr]) == pos_tb) begin
                qk_w = qkmem[qk_ptr + 1];
                q_ok_stb  <= 1'b1;
                q_ok_slot <= qk_w[1:0];
                q_ok_sf   <= qk_w[4:2];
                qk_ptr = qk_ptr + 2;
            end
        end
    end

    // ---- Software ------------------------------------------------------------------------------------------
    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    reg [1:0]  resp;
    reg [31:0] rd;

    task axw;
        input [17:0] addr;
        input [31:0] data;
        reg   [1:0]  mode;
        integer      g;
        begin
            mode = 2'd0;
            g = 0;
            if (pace == 1) begin
                g = {$random(seed)} % 3;
                mode = g[1:0];
                g = {$random(seed)} % 3;
                u_bfm.b_delay = {$random(seed)} % 3;
                repeat ({$random(seed)} % 4) tick;
            end
            u_bfm.write(addr, data, 4'hF, mode, g, resp);
            if (resp != 2'b00) begin
                $display("tb_tx_top: AXI-Schreibantwort %0d bei %05x", resp, addr);
                n_sw_err = n_sw_err + 1;
            end
            n_axw = n_axw + 1;
        end
    endtask

    task axr;
        input  [17:0] addr;
        output [31:0] data;
        begin
            if (pace == 1)
                u_bfm.r_delay = {$random(seed)} % 3;
            u_bfm.read(addr, data, resp);
            if (resp != 2'b00) begin
                $display("tb_tx_top: AXI-Leseantwort %0d bei %05x", resp, addr);
                n_sw_err = n_sw_err + 1;
            end
            n_axr = n_axr + 1;
        end
    endtask

    integer pc;
    reg [31:0] w;

    task run_block;
        reg fin;
        begin
            fin = 1'b0;
            while (!fin) begin
                w = ops[pc];
                case (w[31:28])
                    4'd1: begin
                        axw(w[17:0], ops[pc + 1]);
                        pc = pc + 2;
                    end
                    4'd2: begin
                        rd = 32'd0;
                        axr(18'h00050, rd);
                        while (rd[13:8] != w[5:0]) begin
                            repeat (32) tick;
                            axr(18'h00050, rd);
                        end
                        pc = pc + 1;
                    end
                    4'd3: begin
                        axr(w[17:0], rd);
                        $fdisplay(f_log, "LOG %0d %05x %08x", w[27:20], w[17:0], rd);
                        pc = pc + 1;
                    end
                    4'd14, 4'd12: begin
                        pc  = pc + 1;
                        fin = 1'b1;
                    end
                    default: begin
                        $display("tb_tx_top: unbekannter Befehl %08x bei %0d", w, pc);
                        n_sw_err = n_sw_err + 1;
                        pc  = pc + 1;
                        fin = 1'b1;
                    end
                endcase
            end
        end
    endtask

    reg [31:0] irq_st;
    integer    tk;

    initial begin
        if (!$value$plusargs("ops=%s", ops_file)) $fatal(1, "tb_tx_top: +ops fehlt");
        if (!$value$plusargs("out=%s", out_pre))  $fatal(1, "tb_tx_top: +out fehlt");
        if (!$value$plusargs("kend=%d", kend))    $fatal(1, "tb_tx_top: +kend fehlt");
        have_dl = $value$plusargs("dl=%s", dl_file);
        have_ev = $value$plusargs("ev=%s", ev_file);
        have_qk = $value$plusargs("qok=%s", qk_file);                 // C2
        if (!$value$plusargs("pace=%d", pace)) pace = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        for (k = 0; k < 131072; k = k + 1) ops[k] = 32'd0;
        $readmemh(ops_file, ops);
        dlmem[0] = 32'hFFFF_FFFF;
        if (have_dl) $readmemh(dl_file, dlmem);
        evmem[0] = 32'hFFFF_FFFF;
        if (have_ev) $readmemh(ev_file, evmem);
        qkmem[0] = 32'hFFFF_FFFF;                                      // C2
        if (have_qk) $readmemh(qk_file, qkmem);
        for (k = 0; k < 10; k = k + 1) n_ev[k] = 0;
        pos_q = -1000000;
        f_smp = $fopen({out_pre, ".smp"}, "w");
        f_log = $fopen({out_pre, ".log"}, "w");
        repeat (8) tick;
        rst = 1'b0;
        repeat (4) tick;
        files_open = 1'b1;
        pc = 0;
        run_block;                              // Initialisierung bis END_INIT
        $fdisplay(f_log, "INIT_DONE %0d", cyc);
        forever begin
            while (!irq_o) tick;
            if (pace == 1) repeat ({$random(seed)} % 200) tick;
            axr(18'h00040, irq_st);
            axw(18'h00040, irq_st);
            if (irq_st[6]) n_late_irq = n_late_irq + 1;
            if (irq_st[7]) n_err_irq = n_err_irq + 1;
            tk = -1000;
            if (irq_st[0]) begin                // SF_TICK (BS)
                axr(18'h0004C, rd);
                tk = kof({4'd0, rd[31:20]}, rd[18:16]) + 1;
            end
            if (irq_st[2]) begin                // DLCTRL (UE)
                axr(18'h000B4, rd);
                axr(18'h00054, w);
                tk = kof({4'd0, w[31:20]}, w[18:16]);
            end
            if (tk != -1000) begin
                while (ops[pc][31:28] == 4'd11 && $signed({4'd0, ops[pc][27:0]}) < tk) begin
                    $display("tb_tx_top: Block fuer K = %0d verpasst", ops[pc][27:0]);
                    n_miss_block = n_miss_block + 1;
                    pc = pc + 1;
                    run_block;
                end
                if (ops[pc][31:28] == 4'd11 && $signed({4'd0, ops[pc][27:0]}) == tk) begin
                    $fdisplay(f_log, "BLK %0d %0d", tk, cyc);
                    pc = pc + 1;
                    run_block;
                    n_blocks = n_blocks + 1;
                    $fdisplay(f_log, "BLKEND %0d %0d", tk, cyc);
                end
            end
        end
    end

    // ---- Ende ------------------------------------------------------------------------------------------
    always @(posedge clk) begin
        if (files_open && tb_stb && tx_sym_start && kof(tx_frame, tx_sf) >= kend) begin
            f_sum = $fopen({out_pre, ".sum"}, "w");
            $fdisplay(f_sum, "STROBE_MODE=%0d", stb_mode);
            $fdisplay(f_sum, "CYCLES=%0d", cyc);
            $fdisplay(f_sum, "N_OUT=%0d", n_out);
            for (k = 0; k < 10; k = k + 1)
                $fdisplay(f_sum, "N_ERRVEC%0d=%0d", k, n_ev[k]);
            $fdisplay(f_sum, "N_BUDGET=%0d", n_budget);
            $fdisplay(f_sum, "N_TXSAT=%0d", n_txsat);
            $fdisplay(f_sum, "N_RA_DONE=%0d", n_ra_done);
            $fdisplay(f_sum, "N_LAT=%0d", n_lat);
            $fdisplay(f_sum, "N_ORD=%0d", n_ord);
            $fdisplay(f_sum, "N_COD=%0d", n_cod);
            $fdisplay(f_sum, "N_FLUSH=%0d", n_flush);
            $fdisplay(f_sum, "N_FORCE=%0d", n_force);
            $fdisplay(f_sum, "N_STB_UNGLEICH=%0d", n_stb_ungleich);
            $fdisplay(f_sum, "N_TXSTB_BAD=%0d", n_txstb_bad);
            $fdisplay(f_sum, "N_SW_ERR=%0d", n_sw_err);
            $fdisplay(f_sum, "N_BLOCKS=%0d", n_blocks);
            $fdisplay(f_sum, "N_MISS_BLOCK=%0d", n_miss_block);
            $fdisplay(f_sum, "N_AXW=%0d", n_axw);
            $fdisplay(f_sum, "N_AXR=%0d", n_axr);
            $fdisplay(f_sum, "N_TX_JUMP_BIG=%0d", n_tx_jump_big);
            $fdisplay(f_sum, "N_EPOCH_ERR=%0d", n_epoch_err);
            $fdisplay(f_sum, "N_DLCTRL=%0d", n_dlctrl);
            $fdisplay(f_sum, "N_LATE_IRQ=%0d", n_late_irq);
            $fdisplay(f_sum, "N_ERR_IRQ=%0d", n_err_irq);
            $fdisplay(f_sum, "N_SR_DONE=%0d", n_sr_done);              // C2
            $fdisplay(f_sum, "N_TON_TX=%0d", n_ton_tx);                // C2
            $fdisplay(f_sum, "N_QOK=%0d", n_qok);                      // C2
            $fdisplay(f_sum, "N_SB_TX=%0d", n_sb_tx);                  // C3
            $fdisplay(f_sum, "N_SOND_DONE=%0d", n_sond_done);          // C4.9
            $fdisplay(f_sum, "FINISHED=1");
            $fclose(f_sum);
            $fclose(f_smp);
            $fclose(f_log);
            $finish;
        end
    end
endmodule

`default_nettype wire
