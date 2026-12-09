// tb_ap32.v - Testbench AP-32: Debug- und Pruefinfrastruktur (hnap_dbg mit hnap_dbg_ring, hnap_loop,
// hnap_trace, hnap_fec_job) im Verbund mit den abgenommenen Modulen hnap_axil_regs (PS-Zugang ueber
// AXI4-Lite, axil_bfm), hnap_timebase (t_abs, tb_stb), hnap_viterbi27 + hnap_ilv_rom (ueber
// tb_ap32_vithost, Vertrag x_*) und hnap_rxq (TRACE-Pakete). Nur Simulation (Verilator --timing).
//
// Ein Kompilat, die Pruefung waehlt +test=<name>:
//   fec    Auftragsliste +jobs=<hex>: FEC_IN schreiben, FEC_JOB.start (WSTRB[2]), auf done warten,
//          FEC_OUT lesen -> +out=<txt> (je Auftrag: index crc_ok done takte bytes...)
//   inj    Einspeisung +inj=<hex> (+n=N Abtastwerte) mit +inj_mode=0 (Echtzeit, Strobes des
//          Generators) oder 1 (angehaltene Zeit, Bloecke zufaelliger Laenge mit zufaelligen Pausen
//          bis +pause_max Takte); danach RXRING einfrieren und auslesen -> +ring=<txt>
//   loop   RXSEL = 1, TX-Quelle +txsrc=<hex>, Registerfahrplan +sched=<hex>, +n=N Abtastwerte
//   play   TXRING abspielen (RING_CTRL[4]) inkl. Nullen und Nachschreiben; RXSEL = 1, D = 1
//   trig   Antenne; Trigger ueber trig_src[3] zu bekanntem t_abs, danach sofort-Trigger (c = 7)
//   trace  Abgriffe aus +taps=<hex>, RXQ ueber RXQ_LEVEL/RXQ_DATA -> +out=<txt>
//   nodbg  (nur mit HNAP_DBG = 0 kompiliert) Durchreichen von RX/TX, Fenster nicht belegt
// Mitschriften (Vergleich in ap32_check.py, nie im Testbench selbst gegen eigene Werte):
//   +rxrec=<txt>  je tb_stb (tb_valid = 1): "t_abs {rx_i,rx_q}" (Eingang der Empfangskette)
//   +txrec=<txt>  je tx_stb: "t_abs {tx_i,tx_q}" (Ausgang an hnap_rate_tx)
//   +log=<txt>    Ereignisse, Messwerte, Fehlerzaehler; letzte Zeile "HNAP_TB_DONE ..."
`timescale 1ns/1ps
`default_nettype none
// Simulationscode: Adress-/Zaehlerrechnung mit integer und nicht benutzte Registerausgaenge von
// hnap_axil_regs sind gewollt (lint.sh --tb prueft sonst alles).
/* verilator lint_off WIDTHEXPAND */
/* verilator lint_off WIDTHTRUNC */
/* verilator lint_off UNUSEDSIGNAL */

module tb_ap32;
`ifdef AP32_NODBG
    localparam DBG = 0;
`else
    localparam DBG = 1;
`endif
    localparam POST = 4096;

    // ------------------------------------------------------------------ Takt, Reset
    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    integer errors = 0;
    integer flog;
    reg [8*256-1:0] test_name;
    reg [8*512-1:0] fname;

    // ------------------------------------------------------------------ AXI4-Lite
    wire [17:0] awaddr, araddr;
    wire        awvalid, awready, wvalid, wready, bvalid, bready, arvalid, arready, rvalid, rready;
    wire [31:0] wdata, rdata;
    wire [3:0]  wstrb;
    wire [1:0]  bresp, rresp;
    wire        irq;

    axil_bfm #(.AW(18), .TIMEOUT(20000)) u_bfm (
        .clk(clk), .awaddr(awaddr), .awvalid(awvalid), .awready(awready),
        .wdata(wdata), .wstrb(wstrb), .wvalid(wvalid), .wready(wready),
        .bresp(bresp), .bvalid(bvalid), .bready(bready),
        .araddr(araddr), .arvalid(arvalid), .arready(arready),
        .rdata(rdata), .rresp(rresp), .rvalid(rvalid), .rready(rready)
    );

    // ------------------------------------------------------------------ Antennenquelle
    // Strobe-Raster aus hnap_tb_strobe (+hnap_strobe_mode = 0: 128 fest, 1: 390/391). Wert des
    // k-ten Strobes: I = k*40503 + 11, Q = k*12345 + 777 (mod 2^16), wie hnap_rate_rx im Takt des
    // Strobes anliegend und bis zum naechsten gehalten.
    wire        gen_stb;
    wire [31:0] gen_cnt;
    wire [31:0] gen_mode;
    reg         ant_stb = 1'b0;
    reg  [15:0] ant_i = 16'd0, ant_q = 16'd0;
    reg  [31:0] ant_k = 32'd0;

    hnap_tb_strobe #(.MODE(0), .CPS_FIXED(128), .CPS_A(390), .CPS_B(391), .START_GAP(16)) u_stb (
        .clk(clk), .rst(rst), .run(1'b1), .smp_stb(gen_stb), .smp_cnt(gen_cnt), .mode_o(gen_mode)
    );

    always @(posedge clk) begin
        ant_stb <= gen_stb;
        if (gen_stb) begin
            ant_i <= ant_k[15:0] * 16'd40503 + 16'd11;
            ant_q <= ant_k[15:0] * 16'd12345 + 16'd777;
            ant_k <= ant_k + 32'd1;
        end
    end

    // ------------------------------------------------------------------ Register
    wire        xb_req, xb_we, xb_ack;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata, xb_rdata;
    wire [3:0]  xb_wstrb;
    wire [11:0] ctrl;
    wire [1:0]  role;
    wire [8:0]  compat;
    wire [4:0]  rxsel;
    wire [11:0] loop_delay;
    wire [31:0] loop_cfo;
    wire [15:0] loop_gain;
    wire [12:0] rate_shift;
    wire [15:0] rx_offset_smp, ul_offset_smp;
    wire [12:0] timing_advance;
    wire [28:0] sched;
    wire [26:0] ptt_cfg;
    wire [31:0] sync_thr;
    wire [10:0] ue_id;
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire [4:0]  ring_ctrl;
    wire [5:0]  fec_job;
    wire [7:0]  trace_sel;
    wire        tb_set_epoch_stb, ctx_cmd_stb, fec_start;
    wire [47:0] tb_set_epoch;
    wire [5:0]  ctx_cmd;
    wire [12:0] rxq_level;
    wire [31:0] rxq_rdata;
    wire        rxq_pop, rxq_ovf;
    wire [31:0] ring_wptr;
    wire        fec_done, fec_crc_ok, fec_busy, ev_trig, err_ring_ovr, err_budget, stall_active;
    wire [31:0] tb_tx, tb_rx;
    wire [47:0] t_abs;
    wire        sf_tick, smp_tick;
    wire        smp_stb_o;
    wire        tb_stb, tb_valid, tb_lost, tb_restart;
    wire [15:0] rx_frame;
    wire [2:0]  rx_sf;

    hnap_axil_regs u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(irq),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .rxq_level(rxq_level), .rxq_rdata(rxq_rdata), .rxq_pop(rxq_pop), .rxq_ovf(rxq_ovf),
        .txm_en(1'b0), .txm_par(1'b0), .txm_slot(2'd0), .txm_idx(9'd0), .txm_valid(), .txm_byte(),
        .ctx_valid(16'd0), .ut_user(4'd0), .ut_valid(), .ut_mcs(), .ut_valid_vec(),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(rxsel), .loop_delay(loop_delay),
        .loop_cfo(loop_cfo), .loop_gain(loop_gain), .rate_shift(rate_shift),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(sync_thr), .ue_id(ue_id), .ue_rach(ue_rach),
        .bs_syncinfo(bs_syncinfo), .ring_ctrl(ring_ctrl), .fec_job(fec_job), .trace_sel(trace_sel),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),
        .ctx_cmd_stb(ctx_cmd_stb), .ctx_cmd(ctx_cmd), .fec_start(fec_start),
        .sf_tick(sf_tick), .lat_stb(1'b0), .lat_par(1'b0), .lat_mask(6'd0), .lat_ucslot(1'b0),
        .lat_last(1'b0), .lat_need(1'b0),
        .lat_assign0(), .lat_assign1(), .lat_desc0(), .lat_desc1(), .lat_ulctrl(),
        .commit_pending(), .commit_open(), .ue_ra_done(1'b0),
        .st_lclk_alive(1'b1), .st_synced(1'b0), .st_synced_once(1'b0), .st_timebase_lost(tb_lost),
        .st_ptt(1'b0), .st_sync_state(8'd0), .st_s1_tries(8'd0),
        .tb_tx(tb_tx), .tb_rx(tb_rx), .t_abs(t_abs),
        .ue_syncinfo(32'd0), .ue_dlctrl(32'd0), .ue_dlctrl_stb(1'b0), .ue_dlctrl_raw0(32'd0),
        .ue_dlctrl_raw1(16'd0), .ring_wptr(ring_wptr), .fec_done(fec_done), .fec_crc_ok(fec_crc_ok),
        .sync_cfo(32'd0), .sync_e(38'd0), .sync_t(32'd0), .lat_loop(32'd0), .stat_lclk_hz(32'd0),
        .stat_strobe(18'd0),
        .ev_rach(1'b0), .ev_sync_gain(1'b0), .ev_sync_loss(1'b0), .ev_smp_tick(smp_tick),
        .ev_trig(ev_trig),
        .err_in({err_budget, 1'b0, err_ring_ovr, 3'b000}), .cnt_inc(10'd0), .vit_qlevel(8'd0)
    );

    // ------------------------------------------------------------------ Zeitbasis

    hnap_timebase u_tb (
        .clk(clk), .rst(rst || ctrl[10]), .smp_stb(smp_stb_o),
        .run(ctrl[1]), .role_tx(role[0]), .role_rx(role[1]),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .ptt_lead(ptt_cfg[11:0]), .sched_sym(sched[5:0]), .latch_lead(sched[11:8]),
        .smp_tick_n(sched[28:16]), .epoch_stb(tb_set_epoch_stb), .epoch_t(tb_set_epoch),
        .tx_idle(1'b1), .tx_quiet(1'b1),
`ifdef AP32_LOST_HOLD
        .lost_hold(stall_active),
`endif
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(), .tx_sf(), .tx_sym(), .tx_smp(),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(), .rx_smp(),
        .pt_frame(), .pt_sf(), .pt_sym(), .pt_smp(),
        .lt_frame(), .lt_sf(), .lt_sym(), .lt_smp(),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(), .rx_sym_start(), .rx_sym_end(), .pt_sym_start(), .lt_sym_start(),
        .sf_tick(sf_tick), .resync_arm(), .ra_window(), .smp_tick(smp_tick),
        .tx_jump(), .tx_jump_big(), .rx_jump(), .rx_jump_big(), .pt_jump_big(), .lt_jump_big(),
        .tb_restart(tb_restart), .tb_lost(tb_lost), .epoch_valid(), .epoch_err(), .tx_pend(),
        .cfg_upd()
    );

    // ------------------------------------------------------------------ TX-Quelle (statt hnap_ofdm_tx)
    // Je tb_stb (tb_valid) nach TXLAT = 3 Takten ein Abtastwert txsrc[t_abs] (0 hinter dem Ende).
    reg  [31:0] txsrc [0:131071];
    integer     txsrc_n = 0;
    reg  [3:0]  txd = 4'd0;
    reg  [31:0] txt = 32'd0;
    reg         txp_stb = 1'b0;
    reg  [15:0] txp_i = 16'd0, txp_q = 16'd0;

    always @(posedge clk) begin
        txp_stb <= 1'b0;
        txd     <= {txd[2:0], tb_stb && tb_valid};
        if (tb_stb && tb_valid)
            txt <= t_abs[31:0];
        if (txd[2]) begin
            txp_stb <= 1'b1;
            if (txt < txsrc_n) begin
                txp_i <= txsrc[txt][31:16];
                txp_q <= txsrc[txt][15:0];
            end else begin
                txp_i <= 16'd0;
                txp_q <= 16'd0;
            end
        end
    end

    // ------------------------------------------------------------------ TRACE-Abgriffe
    // Fahrplan +taps: je Element ein Wort {ctl[31:24], ...}: siehe ap32_prep.py (gen_trace).
    reg  [31:0] taps [0:262143];
    integer     taps_n = 0;
    reg         tp_run = 1'b0;
    reg         t1_valid = 1'b0, t1_first = 1'b0, t1_last = 1'b0;
    reg  [7:0]  t1_data = 8'd0;
    reg  [8:0]  t1_meta = 9'd0;
    reg         t2_valid = 1'b0, t2_first = 1'b0, t2_last = 1'b0;
    reg  [31:0] t2_data = 32'd0;
    reg  [8:0]  t2_meta = 9'd0;
    reg         t3_valid = 1'b0, t3_first = 1'b0, t3_last = 1'b0;
    reg  [31:0] t3_data = 32'd0;
    reg  [8:0]  t3_meta = 9'd0;
    reg         t4_valid = 1'b0, t4_first = 1'b0, t4_last = 1'b0;
    reg  [31:0] t4_data = 32'd0;
    reg  [8:0]  t4_meta = 9'd0;

    // ------------------------------------------------------------------ Dekoder, RXQ, Debug
    wire        x_job_valid, x_job_ready, x_job_punct, x_active;
    wire [11:0] x_job_nsteps;
    wire        x_sb_re, x_sb_valid, x_rom_en;
    wire [11:0] x_sb_idx, x_rom_i, x_rom_tab;
    wire [2:0]  x_rom_mcs;
    wire [7:0]  x_sb_data;
    wire        x_out_valid, x_out_last, x_out_ready;
    wire [7:0]  x_out_data;
    wire        vit_busy;
    wire [31:0] vh_jobs;
    reg  [15:0] acc_delay = 16'd0;
    wire        rq_wr_valid, rq_wr_ready, rq_wr_last;
    wire [31:0] rq_wr_data;
    wire [31:0] rq_ndrop;
    wire        trace_busy;
    wire        xb_hit;
    wire signed [15:0] rx_i, rx_q, tx_i, tx_q;
    wire        tx_stb;
    reg  [6:1]  trig_src = 6'd0;

`ifdef AP32_RXBE
    // Naht ueber das ECHTE Empfangs-Backend (AP-23, Stand der Datei rtl/hnap_rx_backend.v zum
    // Zeitpunkt des Laufs): keine eigenen Kanaele, der Dekoder steht dem FEC-Job zur Verfuegung.
    wire        be_ilv_en;
    wire [2:0]  be_ilv_mcs;
    wire [11:0] be_ilv_i, be_ilv_tab;
    reg  [31:0] be_jobs = 32'd0;
    assign vit_busy = x_active;
    assign vh_jobs  = be_jobs;
    always @(posedge clk)
        if (x_job_valid && x_job_ready) be_jobs <= be_jobs + 32'd1;

    hnap_rx_backend #(.P(8)) u_be (
        .clk(clk), .rst(rst), .compat_lce(1'b0), .ue_userid(4'd2),
        .job_valid(1'b0), .job_ready(), .job_type(4'd0), .job_mcs(3'd0), .job_drop(1'b0),
        .job_userid(4'd0), .job_frame(16'd0), .job_sf(3'd0), .job_slot(2'd0), .job_parity(1'b0),
        .job_flags(6'd0),
        .cf_valid(1'b0), .cf_ready(), .cf_tag(2'd0), .cf_data(32'd0), .cf_level(),
        .ilv_en(be_ilv_en), .ilv_mcs(be_ilv_mcs), .ilv_i(be_ilv_i), .ilv_tab(be_ilv_tab),
        .rxq_wr_valid(), .rxq_wr_ready(1'b1), .rxq_wr_data(), .rxq_wr_last(),
        .ue_dlctrl(), .ue_dlctrl_stb(), .ue_dlctrl_raw0(), .ue_dlctrl_raw1(), .ue_syncinfo(),
        .ue_syncinfo_stb(), .cnt_crc(), .vit_qlevel(), .busy(), .err_cell_ovf(), .err_cell_short(),
        .err_job(), .err_len(),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_active(x_active),
        .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data),
        .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab),
        .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last),
        .x_out_ready(x_out_ready),
        .tap_cell_valid(), .tap_cell_i(), .tap_cell_q(), .tap_soft_we(), .tap_soft_sel(),
        .tap_soft_addr(), .tap_soft_data(), .tap_hard_valid(), .tap_hard_sym(), .tap_fec_valid(),
        .tap_fec_data(), .tap_dec_valid(), .tap_dec_data(), .tap_dec_last(), .tap_dec_act(),
        .tap_dec_sel(), .tap_ev()
    );

    hnap_ilv_rom u_rom_be (
        .clk(clk), .a_en(1'b0), .a_mcs(3'd0), .a_i(12'd0), .a_tab(),
        .b_en(be_ilv_en), .b_mcs(be_ilv_mcs), .b_i(be_ilv_i), .b_tab(be_ilv_tab)
    );
`else
    tb_ap32_vithost u_vh (
        .clk(clk), .rst(rst), .acc_delay(acc_delay),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_active(x_active),
        .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data),
        .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab),
        .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last),
        .x_out_ready(x_out_ready), .vit_busy(vit_busy), .n_jobs(vh_jobs)
    );

`endif

    hnap_rxq u_rxq (
        .clk(clk), .rst(rst),
        .wr_valid(rq_wr_valid), .wr_ready(rq_wr_ready), .wr_data(rq_wr_data), .wr_last(rq_wr_last),
        .level(rxq_level), .rd_data(rxq_rdata), .rd_pop(rxq_pop), .ovf(rxq_ovf), .n_drop(rq_ndrop)
    );

    hnap_dbg #(.HNAP_DBG(DBG), .STALL_CPS(128), .POST(POST), .ROM_FILE("sin1024.hex")) u_dbg (
        .clk(clk), .rst(rst),
        .ant_stb(ant_stb), .ant_i(ant_i), .ant_q(ant_q),
        .smp_stb_o(smp_stb_o), .rx_i(rx_i), .rx_q(rx_q),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .tb_lost(tb_lost), .t_abs(t_abs[31:0]),
        .rx_frame(rx_frame), .rx_sf(rx_sf),
        .txp_stb(txp_stb), .txp_i(txp_i), .txp_q(txp_q),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q),
        .rxsel(rxsel), .loop_delay(loop_delay), .loop_cfo(loop_cfo), .loop_gain(loop_gain),
        .ring_ctrl(ring_ctrl), .fec_job(fec_job), .fec_start(fec_start), .trace_sel(trace_sel),
        .trig_src(trig_src),
        .ring_wptr(ring_wptr), .fec_done(fec_done), .fec_crc_ok(fec_crc_ok), .fec_busy(fec_busy),
        .ev_trig(ev_trig), .err_ring_ovr(err_ring_ovr), .err_budget(err_budget),
        .stall_active(stall_active),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_hit(xb_hit), .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct),
        .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data),
        .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab),
        .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last),
        .x_out_ready(x_out_ready),
        .t1_valid(t1_valid), .t1_first(t1_first), .t1_last(t1_last), .t1_data(t1_data), .t1_meta(t1_meta),
        .t2_valid(t2_valid), .t2_first(t2_first), .t2_last(t2_last), .t2_data(t2_data), .t2_meta(t2_meta),
        .t3_valid(t3_valid), .t3_first(t3_first), .t3_last(t3_last), .t3_data(t3_data), .t3_meta(t3_meta),
        .t4_valid(t4_valid), .t4_first(t4_first), .t4_last(t4_last), .t4_data(t4_data), .t4_meta(t4_meta),
        .rxq_wr_valid(rq_wr_valid), .rxq_wr_ready(rq_wr_ready), .rxq_wr_data(rq_wr_data),
        .rxq_wr_last(rq_wr_last), .trace_busy(trace_busy)
    );

    // ------------------------------------------------------------------ Mitschriften, Ueberwachung
    integer frx = 0, ftx = 0;
    reg     rec_en = 1'b1;
    integer n_budget = 0, n_ringerr = 0, n_trig = 0, n_lost = 0, n_restart = 0, n_tbstb = 0;
    integer max_gap = 0, gap = 0, n_xb_unhit = 0, n_stand = 0, stand_cyc = 0;
    reg [31:0] gap_tlim = 32'hFFFF_FFFF;    // Strobe-Luecken nur bis zu diesem Index zaehlen
    reg [31:0] cyc = 32'd0;
    reg        tb_lost_d = 1'b0;
    integer    first_ringerr = -1;

    always @(posedge clk) begin
        cyc <= cyc + 32'd1;
        if (!rst) begin
            if (tb_stb && tb_valid) begin
                n_tbstb = n_tbstb + 1;
                if (rec_en && frx != 0)
                    $fwrite(frx, "%0d %04x%04x\n", t_abs[31:0], rx_i, rx_q);
            end
            if (tx_stb && rec_en && ftx != 0)
                $fwrite(ftx, "%0d %04x%04x\n", t_abs[31:0], tx_i, tx_q);
            if (err_budget)   n_budget  = n_budget + 1;
            if (err_ring_ovr) n_ringerr = n_ringerr + 1;
            if (ev_trig)      n_trig    = n_trig + 1;
            if (tb_restart)   n_restart = n_restart + 1;
            if (tb_lost && !tb_lost_d) n_lost = n_lost + 1;
            tb_lost_d <= tb_lost;
            if (err_ring_ovr && first_ringerr < 0) first_ringerr = t_abs[31:0];
            if (xb_req && !xb_hit) n_xb_unhit = n_xb_unhit + 1;
            if (smp_stb_o) begin
                if (gap > max_gap && (!tb_valid || t_abs[31:0] + 1 < gap_tlim)) max_gap = gap;
                if (gap >= 256 && tb_valid && t_abs[31:0] + 1 < gap_tlim) begin
                    n_stand = n_stand + 1;
                    stand_cyc = stand_cyc + gap;
                end
                gap = 0;
            end else begin
                gap = gap + 1;
            end
        end
    end

    // Rechenzeit der Schleife: tb_stb -> neuer Ausgangswert von hnap_loop (Zustand S_OUT), und
    // FEC-Job: Fensterzugriff xb_req -> xb_ack (Takte)
    integer lp_cnt = -1, lp_max = 0, xb_cnt = 0, xb_max = 0;
`ifndef AP32_NODBG
    always @(posedge clk) begin
        if (!rst) begin
            if (tb_stb && tb_valid)
                lp_cnt = 0;
            else if (lp_cnt >= 0)
                lp_cnt = lp_cnt + 1;
            if (u_dbg.g_dbg.u_loop.st_r == 3'd4 && lp_cnt >= 0) begin
                if (lp_cnt > lp_max) lp_max = lp_cnt;
                lp_cnt = -1;
            end
            if (xb_req && xb_hit) begin
                xb_cnt = xb_cnt + 1;
                if (xb_ack) begin
                    if (xb_cnt > xb_max) xb_max = xb_cnt;
                    xb_cnt = 0;
                end
            end
        end
    end
`endif

    // Wachhund: +max_cycles (Vorgabe 400 Mio. Takte) beendet den Lauf mit einem Fehler
    reg [31:0] max_cyc = 32'd400_000_000;
    initial if (!$value$plusargs("max_cycles=%d", max_cyc)) max_cyc = 32'd400_000_000;
    always @(posedge clk) begin
        if (cyc == max_cyc) begin
            $fwrite(flog, "FEHLER wachhund nach %0d takten (t_abs=%0d)\n", cyc, t_abs[31:0]);
            $fwrite(flog, "budget=%0d ring_err=%0d trig=%0d tb_lost=%0d tb_restart=%0d tb_stb=%0d\n",
                    n_budget, n_ringerr, n_trig, n_lost, n_restart, n_tbstb);
            $fwrite(flog, "HNAP_TB_DONE test=%0s errors=%0d\n", test_name, errors + 1);
            $fclose(flog);
            if (frx != 0) $fclose(frx);
            if (ftx != 0) $fclose(ftx);
            $finish;
        end
    end

    // ------------------------------------------------------------------ AXI-Hilfen
    localparam [17:0] A_CTRL = 18'h010, A_RXSEL = 18'h020, A_LOOP_DELAY = 18'h024, A_LOOP_CFO = 18'h028,
                      A_LOOP_GAIN = 18'h02C, A_IRQ_STATUS = 18'h040, A_IRQ_ENABLE = 18'h044,
                      A_ERR_STATUS = 18'h048, A_T_ABS_LO = 18'h058, A_RXQ_LEVEL = 18'h0C4,
                      A_RXQ_DATA = 18'h0C8, A_RING_CTRL = 18'h0D0, A_RING_WPTR = 18'h0D4,
                      A_FEC_JOB = 18'h0D8, A_TRACE_SEL = 18'h0DC,
                      W_FEC_IN = 18'h08000, W_FEC_OUT = 18'h09000, W_RXRING = 18'h10000,
                      W_TXRING = 18'h18000;

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task wrs;
        input [17:0] a;
        input [31:0] d;
        input [3:0]  s;
        reg   [1:0]  resp;
        begin
            u_bfm.write(a, d, s, 2'd0, 0, resp);
            if (resp != 2'b00) begin
                errors = errors + 1;
                $fwrite(flog, "FEHLER axi_write addr=%05x resp=%0d\n", a, resp);
            end
        end
    endtask

    task wr;
        input [17:0] a;
        input [31:0] d;
        begin
            wrs(a, d, 4'hF);
        end
    endtask

    task rd;
        input  [17:0] a;
        output [31:0] d;
        reg    [1:0]  resp;
        begin
            u_bfm.read(a, d, resp);
            if (resp != 2'b00) begin
                errors = errors + 1;
                $fwrite(flog, "FEHLER axi_read addr=%05x resp=%0d\n", a, resp);
            end
        end
    endtask

    task wait_cycles;
        input integer n;
        integer i;
        begin
            for (i = 0; i < n; i = i + 1)
                tick;
        end
    endtask

    // warten, bis tb_stb mit t_abs >= t kam
    task wait_t;
        input [31:0] t;
        begin
            while (!(tb_valid && t_abs[31:0] >= t))
                tick;
        end
    endtask

    // 16-bit-Index tw aus RING_WPTR auf den vollen Index erweitern (Bezug: letzter Wert)
    function [31:0] ext16;
        input [31:0] ref_t;
        input [15:0] lo;
        reg   [31:0] c;
        begin
            c = {ref_t[31:16], lo};
            if (c + 32'd32768 < ref_t)
                c = c + 32'd65536;
            else if (c > ref_t + 32'd32768 && c >= 32'd65536)
                c = c - 32'd65536;
            ext16 = c;
        end
    endfunction

    // RXRING komplett lesen -> Datei (erste Zeile: RING_WPTR)
    task dump_ring;
        input [8*512-1:0] fn;
        integer f, a;
        reg [31:0] d;
        begin
            f = $fopen(fn, "w");
            rd(A_RING_WPTR, d);
            $fwrite(f, "wptr %08x\n", d);
            for (a = 0; a < 8192; a = a + 1) begin
                rd(W_RXRING + a * 4, d);
                $fwrite(f, "%08x\n", d);
            end
            $fclose(f);
        end
    endtask

    // ------------------------------------------------------------------ Einspeise-Daten
    reg  [31:0] inj [0:131071];
    integer     inj_n = 0;

    // ------------------------------------------------------------------ Pruefungen
    integer    seed = 1;
    integer    i, j, k, n, m, nw, nb, idx, cfg, wv, wcnt, t0, chunk, pause, mode, pause_max, chunk_max;
    integer    lead_max, cyc0, ncyc, fo, ft;
    integer    fu = 0;
    reg [31:0] d, d2, tw, wp, tfull;
    reg [31:0] jobs [0:1048575];

    // ------ FEC-Job
    task test_fec;
        integer p, nj;
        begin
            if (!$value$plusargs("jobs=%s", fname)) $fatal(1, "+jobs fehlt");
            $readmemh(fname, jobs);
            if (!$value$plusargs("out=%s", fname)) $fatal(1, "+out fehlt");
            fo = $fopen(fname, "w");
            wv = 0;
            if (!$value$plusargs("acc_delay_max=%d", wv)) wv = 0;
            p = 0;
            nj = 0;
            while (jobs[p][31:24] == 8'hA5) begin
                cfg = jobs[p][21:16];
                nw  = jobs[p][15:0];
                nb  = jobs[p + 1][31:16];
                idx = jobs[p + 1][15:0];
                p   = p + 2;
                for (i = 0; i < nw; i = i + 1)
                    wr(W_FEC_IN + i * 4, jobs[p + i]);
                p = p + nw;
                acc_delay = (wv == 0) ? 16'd0 : ($unsigned($random(seed)) % (wv + 1));
                // Start: Bit 16 nur mit WSTRB[2]; Bytes 0 und 2 schreiben
                tick;
                cyc0 = cyc;
                wrs(A_FEC_JOB, {15'd0, 1'b1, 10'd0, cfg[5:0]}, 4'b0101);
                d = 32'd0;
                k = 0;
                while (!d[30]) begin
                    rd(A_FEC_JOB, d);
                    k = k + 1;
                    if (k > 100000) begin
                        errors = errors + 1;
                        $fwrite(flog, "FEHLER fec_done bleibt aus (auftrag %0d)\n", idx);
                        d[30] = 1'b1;
                    end
                end
                ncyc = cyc - cyc0;
                $fwrite(fo, "%0d %0d %0d %0d", idx, d[31], d[30], ncyc);
                for (i = 0; i < (nb + 3) / 4; i = i + 1) begin
                    rd(W_FEC_OUT + i * 4, d2);
                    for (j = 0; j < 4; j = j + 1)
                        if (i * 4 + j < nb)
                            $fwrite(fo, " %02x", d2[8 * j +: 8]);
                end
                $fwrite(fo, "\n");
                nj = nj + 1;
            end
            // Fenster-Randfaelle: FEC_OUT-Wort >= 128 liest 0, Schreiben auf FEC_OUT wirkungslos
            rd(W_FEC_OUT + 128 * 4, d);
            $fwrite(fo, "#fec_out_w128 %08x\n", d);
            rd(W_FEC_OUT, d2);
            wr(W_FEC_OUT, ~d2);
            rd(W_FEC_OUT, d);
            $fwrite(fo, "#fec_out_ro %08x %08x\n", d2, d);
            // FEC_IN Rundlauf mit WSTRB
            wr(W_FEC_IN + 4 * 1023, 32'h11223344);
            wrs(W_FEC_IN + 4 * 1023, 32'hAABBCCDD, 4'b1010);
            rd(W_FEC_IN + 4 * 1023, d);
            $fwrite(fo, "#fec_in_wstrb %08x\n", d);
            // Start ohne WSTRB[2] wirkt nicht
            wrs(A_FEC_JOB, 32'h0001_0000, 4'b0011);
            wait_cycles(20);
            $fwrite(fo, "#start_ohne_wstrb2 busy=%0d jobs=%0d\n", fec_busy, vh_jobs);
            // unzulaessige Auftraege: MCS 7 und Steuerkanal mcs 2 -> done sofort, crc_ok 0
            wrs(A_FEC_JOB, 32'h0001_0007, 4'b0101);
            rd(A_FEC_JOB, d);
            wrs(A_FEC_JOB, 32'h0001_000A, 4'b0101);
            rd(A_FEC_JOB, d2);
            $fwrite(fo, "#unzulaessig %08x %08x jobs=%0d\n", d, d2, vh_jobs);
            $fclose(fo);
            $fwrite(flog, "fec auftraege=%0d dekoder_auftraege=%0d\n", nj, vh_jobs);
        end
    endtask

    // ------ Einspeisung
    task test_inj;
        begin
            if (!$value$plusargs("inj=%s", fname)) $fatal(1, "+inj fehlt");
            $readmemh(fname, inj);
            if (!$value$plusargs("n=%d", inj_n)) $fatal(1, "+n fehlt");
            if (!$value$plusargs("inj_mode=%d", mode)) mode = 0;
            if (!$value$plusargs("pause_max=%d", pause_max)) pause_max = 3000;
            if (!$value$plusargs("chunk_max=%d", chunk_max)) chunk_max = 600;
            if (!$value$plusargs("lead_max=%d", lead_max)) lead_max = 6000;
            gap_tlim = inj_n;
            wp = 0;
            tw = 0;
            if (mode == 0) begin
                wr(A_RXSEL, 32'h2);
                for (i = 0; i < 4096 && i < inj_n; i = i + 1) begin
                    wr(W_TXRING + 4 * (i % 8192), inj[i]);
                end
                wp = i;
            end else begin
                wr(A_RXSEL, 32'h12);        // Quelle 2, inject_stall
            end
            wr(A_CTRL, 32'h2);              // tb_run
            while (wp < inj_n) begin
                if (n_restart != 0) begin
                    // Zeitbasis neu gestartet (tb_lost): Einspeisung abbrechen, der Strom ist ab hier
                    // nicht mehr der eingespeiste (nur im Gegenbeispiel ohne lost_hold erwartet)
                    $fwrite(flog, "inj abbruch nach tb_restart bei wp=%0d\n", wp);
                    wp = inj_n;
                end
                rd(A_RING_WPTR, d);
                tw = ext16(tw, d[31:16]);
                if (mode == 0) begin
                    if (wp - tw < lead_max) begin
                        for (i = 0; i < 256 && wp < inj_n; i = i + 1) begin
                            wr(W_TXRING + 4 * (wp % 8192), inj[wp]);
                            wp = wp + 1;
                        end
                    end else begin
                        wait_cycles(2000);
                    end
                end else begin
                    chunk = 1 + ($unsigned($random(seed)) % chunk_max);
                    if (wp + chunk - tw > 8000)
                        chunk = 8000 - (wp - tw);
                    for (i = 0; i < chunk && wp < inj_n; i = i + 1) begin
                        wr(W_TXRING + 4 * (wp % 8192), inj[wp]);
                        wp = wp + 1;
                    end
                    pause = $unsigned($random(seed)) % (pause_max + 1);
                    wait_cycles(pause);
                end
            end
            // warten, bis alles verbraucht ist, dann sofort einfrieren
            tw = ext16(tw, ring_wptr[31:16]);
            while (tw < inj_n && n_restart == 0) begin
                rd(A_RING_WPTR, d);
                tw = ext16(tw, d[31:16]);
            end
            wr(A_RING_CTRL, 32'h1);
            rec_en = 1'b0;
            if ($value$plusargs("ring=%s", fname))
                dump_ring(fname);
            rd(A_ERR_STATUS, d);
            $fwrite(flog, "inj mode=%0d n=%0d err_status=%08x max_strobe_luecke=%0d zeit_stand_n=%0d zeit_stand_takte=%0d\n",
                    mode, inj_n, d, max_gap, n_stand, stand_cyc);
        end
    endtask

    // ------ Schleife
    task test_loop;
        integer ns, si;
        begin
            if (!$value$plusargs("txsrc=%s", fname)) $fatal(1, "+txsrc fehlt");
            $readmemh(fname, txsrc);
            if (!$value$plusargs("n=%d", txsrc_n)) $fatal(1, "+n fehlt");
            if (!$value$plusargs("sched=%s", fname)) $fatal(1, "+sched fehlt");
            $readmemh(fname, jobs);
            // jobs: je Eintrag 3 Worte {t, adresse, wert}, Ende: t = FFFFFFFF
            si = 0;
            while (jobs[si] == 32'd0 && jobs[si] != 32'hFFFFFFFF) begin
                wr(jobs[si + 1][17:0], jobs[si + 2]);
                si = si + 3;
            end
            wr(A_RXSEL, 32'h1);
            wr(A_CTRL, 32'h2);
            while (jobs[si] != 32'hFFFFFFFF) begin
                wait_t(jobs[si]);
                wait_cycles(40);
                wr(jobs[si + 1][17:0], jobs[si + 2]);
                si = si + 3;
            end
            wait_t(txsrc_n + 8);
            rec_en = 1'b0;
            rd(A_ERR_STATUS, d);
            $fwrite(flog, "loop n=%0d err_status=%08x\n", txsrc_n, d);
        end
    endtask

    // ------ TX-Abspielen
    task test_play;
        begin
            if (!$value$plusargs("inj=%s", fname)) $fatal(1, "+inj fehlt");
            $readmemh(fname, inj);
            // hoechstens 8191 Worte voraus (sonst ist "voll" nicht von "leer" zu unterscheiden, ap32.md §2)
            for (i = 0; i < 8191; i = i + 1)
                wr(W_TXRING + 4 * i, inj[i]);
            wr(A_LOOP_DELAY, 32'd1);
            wr(A_RXSEL, 32'h1);
            wr(A_RING_CTRL, 32'h10);        // tx_ring_play
            wr(A_CTRL, 32'h2);
            wait_t(10);
            wr(W_TXRING + 4 * 8191, inj[8191]);
            wait_t(5000);
            // die ersten 100 Adressen nach dem Abspielen neu beschreiben (Werte inj[8192 + a])
            for (i = 0; i < 100; i = i + 1)
                wr(W_TXRING + 4 * i, inj[8192 + i]);
            wait_t(8192 + 1000);
            rec_en = 1'b0;
            rd(A_ERR_STATUS, d);
            $fwrite(flog, "play err_status=%08x\n", d);
        end
    endtask

    // ------ Trigger
    task test_trig;
        begin
            wr(A_IRQ_ENABLE, 32'h400);
            wr(A_RING_CTRL, 32'h6);         // Trigger c = 3 (trig_src[3])
            wr(A_CTRL, 32'h2);
            wait_t(10000);
            wait_cycles(30);
            t0 = t_abs[31:0];
            trig_src[3] = 1'b1;
            tick;
            trig_src[3] = 1'b0;
            $fwrite(flog, "trig1 t_trig=%0d\n", t0);
            // auf IRQ TRIG warten
            d = 32'd0;
            while (!d[10]) begin
                wait_cycles(500);
                rd(A_IRQ_STATUS, d);
            end
            rd(A_RING_WPTR, d);
            $fwrite(flog, "trig1 wptr=%08x irq=%0d\n", d, irq);
            wait_cycles(128 * 400);
            rd(A_RING_WPTR, d2);
            $fwrite(flog, "trig1 wptr_spaeter=%08x\n", d2);
            if ($value$plusargs("ring=%s", fname))
                dump_ring(fname);
            wr(A_IRQ_STATUS, 32'h400);
            // neu scharf: c = 0, dann c = 7 (sofort)
            wr(A_RING_CTRL, 32'h0);
            wait_cycles(128 * 50);
            rd(A_RING_WPTR, d);
            $fwrite(flog, "trig2 wptr_vorher=%08x\n", d);
            wr(A_RING_CTRL, 32'hE);
            t0 = t_abs[31:0];
            $fwrite(flog, "trig2 t_set=%0d\n", t0);
            d = 32'd0;
            while (!d[10]) begin
                wait_cycles(500);
                rd(A_IRQ_STATUS, d);
            end
            rd(A_RING_WPTR, d);
            $fwrite(flog, "trig2 wptr=%08x\n", d);
            // freeze-Bit
            wr(A_RING_CTRL, 32'h0);
            wait_cycles(128 * 20);
            wr(A_RING_CTRL, 32'h1);
            t0 = t_abs[31:0];
            rd(A_RING_WPTR, d);
            wait_cycles(128 * 100);
            rd(A_RING_WPTR, d2);
            $fwrite(flog, "freeze t=%0d wptr=%08x wptr_spaeter=%08x\n", t0, d, d2);
            rec_en = 1'b0;
        end
    endtask

    // ------ TRACE
    task test_trace;
        integer p, nwd, gapc;
        begin
            if (!$value$plusargs("taps=%s", fname)) $fatal(1, "+taps fehlt");
            $readmemh(fname, taps);
            if (!$value$plusargs("out=%s", fname)) $fatal(1, "+out fehlt");
            fo = $fopen(fname, "w");
            if ($value$plusargs("ulog=%s", fname)) fu = $fopen(fname, "w");
            wr(A_CTRL, 32'h2);
            wait_t(10);
            // Fahrplan: Wort {op[31:28], ...}
            //   op 1: TRACE_SEL = [7:0]             op 2: Pause [27:0] Takte
            //   op 3: Element: [26:24] Abgriff k, [23] first, [22] last, [8:0] meta im Folgewort-1,
            //         Daten im Folgewort-2  (3 Worte)
            //   op 4: RXQ leeren                     op 0: Ende
            p = 0;
            while (taps[p][31:28] != 4'd0) begin
                case (taps[p][31:28])
                    4'd1: begin wr(A_TRACE_SEL, {24'd0, taps[p][7:0]}); p = p + 1; end
                    4'd2: begin wait_cycles(taps[p][27:0]); p = p + 1; end
                    4'd3: begin
                        @(posedge clk);
                        #1;
                        k = taps[p][26:24];
                        t1_valid = (k == 1); t2_valid = (k == 2); t3_valid = (k == 3); t4_valid = (k == 4);
                        t1_first = taps[p][23]; t2_first = taps[p][23]; t3_first = taps[p][23]; t4_first = taps[p][23];
                        t1_last = taps[p][22]; t2_last = taps[p][22]; t3_last = taps[p][22]; t4_last = taps[p][22];
                        t1_meta = taps[p + 1][8:0]; t2_meta = taps[p + 1][8:0];
                        t3_meta = taps[p + 1][8:0]; t4_meta = taps[p + 1][8:0];
                        t1_data = taps[p + 2][7:0]; t2_data = taps[p + 2]; t3_data = taps[p + 2]; t4_data = taps[p + 2];
                        if (taps[p][23] && fu != 0)
                            $fwrite(fu, "%0d %0d %0d %0d\n", k, t_abs[31:0], rx_frame, rx_sf);
                        p = p + 3;
                        // Elemente ohne Pause: naechstes Element im naechsten Takt
                        if (taps[p][31:28] != 4'd3) begin
                            @(posedge clk);
                            #1;
                            t1_valid = 1'b0; t2_valid = 1'b0; t3_valid = 1'b0; t4_valid = 1'b0;
                        end
                    end
                    4'd4: begin
                        // warten, bis TRACE fertig ist, dann RXQ leeren und mitschreiben
                        gapc = 0;
                        while (trace_busy || gapc < 50) begin
                            tick;
                            gapc = trace_busy ? 0 : gapc + 1;
                        end
                        rd(A_RXQ_LEVEL, d);
                        nwd = d;
                        for (i = 0; i < nwd; i = i + 1) begin
                            rd(A_RXQ_DATA, d2);
                            $fwrite(fo, "%08x\n", d2);
                        end
                        p = p + 1;
                    end
                    default: begin
                        errors = errors + 1;
                        p = p + 1;
                    end
                endcase
            end
            $fclose(fo);
            if (fu != 0) $fclose(fu);
            $fwrite(flog, "trace rxq_drop=%0d\n", rq_ndrop);
        end
    endtask

    // ------ ohne Debug (HNAP_DBG = 0)
    task test_nodbg;
        reg [1:0] rr;
        begin
            if (!$value$plusargs("n=%d", inj_n)) inj_n = 2000;
            if (!$value$plusargs("txsrc=%s", fname)) $fatal(1, "+txsrc fehlt");
            $readmemh(fname, txsrc);
            txsrc_n = inj_n;
            wr(A_RXSEL, 32'h2);             // ohne Debug ohne Wirkung: Antenne
            wr(A_RING_CTRL, 32'h10);        // ohne Wirkung
            wr(A_CTRL, 32'h2);
            wait_t(inj_n + 8);
            rec_en = 1'b0;
            // Fenster nicht belegt: ohne Antwort SLVERR nach XB_TIMEOUT (hnap_top beantwortet Luecken)
            u_bfm.read(W_FEC_IN, d, rr);
            rd(A_RING_WPTR, d2);
            $fwrite(flog, "nodbg fec_in=%08x resp=%0d ring_wptr=%08x xb_hit_zaehler=%0d\n", d, rr, d2, n_xb_unhit);
        end
    endtask

    // ------------------------------------------------------------------ Ablauf
    initial begin
        if (!$value$plusargs("log=%s", fname)) fname = "tb_ap32.log";
        flog = $fopen(fname, "w");
        if (!$value$plusargs("test=%s", test_name)) test_name = "fec";
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if ($value$plusargs("rxrec=%s", fname)) frx = $fopen(fname, "w");
        if ($value$plusargs("txrec=%s", fname)) ftx = $fopen(fname, "w");
        repeat (20) @(posedge clk);
        #1;
        rst = 1'b0;
        wait_cycles(20);
        if (test_name == "fec")        test_fec;
        else if (test_name == "inj")   test_inj;
        else if (test_name == "loop")  test_loop;
        else if (test_name == "play")  test_play;
        else if (test_name == "trig")  test_trig;
        else if (test_name == "trace") test_trace;
        else if (test_name == "nodbg") test_nodbg;
        else begin
            errors = errors + 1;
            $fwrite(flog, "FEHLER unbekannte Pruefung %0s\n", test_name);
        end
        if (frx != 0) $fclose(frx);
        if (ftx != 0) $fclose(ftx);
        $fwrite(flog, "erster_ring_err_t=%0d\n", first_ringerr);
        $fwrite(flog, "schleife_tbstb_bis_ausgang_max=%0d fenster_req_bis_ack_max=%0d\n", lp_max, xb_max);
        $fwrite(flog, "budget=%0d ring_err=%0d trig=%0d tb_lost=%0d tb_restart=%0d tb_stb=%0d xb_ohne_treffer=%0d takte=%0d strobe_mode=%0d\n",
                n_budget, n_ringerr, n_trig, n_lost, n_restart, n_tbstb, n_xb_unhit, cyc, gen_mode);
        $fwrite(flog, "HNAP_TB_DONE test=%0s errors=%0d\n", test_name, errors);
        $fclose(flog);
        $finish;
    end
endmodule

`default_nettype wire
