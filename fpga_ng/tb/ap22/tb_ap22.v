// tb_ap22.v - Testbench AP-22: Sendekette komplett (hnap_tx_top mit hnap_tx_ctl), BS und UE
//
// Aufbau (wie hnap_top, ohne Empfangskette und Ratenwandler):
//   hnap_tb_strobe -> hnap_timebase (run = CTRL.tb_run) -> hnap_tx_top (tx_ctl, symtab, coder, mapper,
//   ofdm_tx, ptt) ; axil_bfm -> hnap_axil_regs (Register, TXMEM, Commit/Latch) ; hnap_ilv_rom (Port a)
// Die Testbench spielt nur die Software (phy_pl_bs.c / phy_pl_ue.c, ARCH §8.4) und - am UE - den
// DLCTRL-Dekoder der Empfangskette (ue_dlctrl_stb/ue_dlctrl bei rx_sym_start von DL-Symbol 2).
//
// Software (Befehlsdatei +ops, 32-bit-Worte, erzeugt von ap22_prep.py):
//   Initialisierung bis END_INIT, danach Interrupt-Schleife: warten auf irq_o, IRQ_STATUS lesen und
//   quittieren; BS: bei SF_TICK SCHED_SNAP lesen, Ziel K = frame*8 + sf + 1; UE: bei DLCTRL UE_DLCTRL und
//   TB_RX lesen, K = frame*8 + sf (Pruefung UE_DLCTRL.sf == K % 8). Dann den Block fuer K abarbeiten.
//   [31:28] 1 AXW   [17:0] Adresse, Folgewort Daten (WSTRB 1111)
//           2 WAIT  [5:0] Symbol: TB_TX lesen, bis tx_sym == Symbol (Polling)
//           3 LOG   [17:0] Adresse, [27:20] Kennung: Register lesen und protokollieren
//           11 BLK  [27:0] K (Beginn eines Blocks)    14 ENDB    12 END_INIT    0 Ende der Datei
// DLCTRL-Liste (+dl, UE): Paare (K, ue_dlctrl), Ende K = ffffffff.
//
// Ausgaben (Bewertung in ap22_check.py; die Testbench bewertet nichts ausser Protokollverletzungen):
//   <out>.smp   je tx_stb "K sym n I Q sat ptt" (K = tx_frame*8 + tx_sf des Symbols, 0 <= K < kend)
//   <out>.s6    je IFFT-Start "# K sym" + 64 Zeilen "re im" (Eingang der IFFT)
//   <out>.ord   je angenommenem Symbol-Auftrag "K sym send cells ent takte_bis_job_done"
//   <out>.lat   je Latch-Punkt "K par mask ucslot last need took"
//   <out>.cod   je Coder-Auftrag "kind mcs par slot takte"
//   <out>.log   je LOG-Befehl "kennung adresse wert" und Ereignisse der Software
//   <out>.sum   KEY=VALUE
// Plusargs: +ops +dl +out +kend +pace=<0|1> +seed +hnap_strobe_mode=<0|1>
`timescale 1ns/1ps
`default_nettype none

module tb_ap22;
    parameter ROM_DIR  = "../../rtl/rom/";
    parameter CROM_DIR = "../../rtl/rom/";       // FMT_M1-ROMs, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    integer cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    // Nicht jeder Ausgang der instanziierten Module wird beobachtet (Zeitbasis, Registerfelder): gewollt
    /* verilator lint_off UNUSEDSIGNAL */
    // ---- Plusargs ------------------------------------------------------------------------------------
    reg [1023:0] ops_file, dl_file, out_pre;
    integer      kend, pace, seed;
    reg          have_dl;
    reg [31:0]   ops   [0:65535];
    reg [31:0]   dlmem [0:4095];

    // ---- Strobe ----------------------------------------------------------------------------------------
    wire smp_stb;
    wire [31:0] stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(1'b1), .smp_stb(smp_stb), .smp_cnt(), .mode_o(stb_mode));

    // ---- AXI4-Lite ---------------------------------------------------------------------------------------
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

    // ---- Verbindungen ----------------------------------------------------------------------------------
    wire        irq_o;
    wire [11:0] ctrl;
    wire [1:0]  role;
    wire [8:0]  compat;
    wire [15:0] rx_offset_smp, ul_offset_smp;
    wire [12:0] timing_advance;
    wire [28:0] sched;
    wire [26:0] ptt_cfg;
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire        tb_set_epoch_stb;
    wire [47:0] tb_set_epoch;
    wire        lat_stb, lat_par, lat_ucslot, lat_last, lat_need;
    wire [5:0]  lat_mask;
    wire [39:0] lat_assign0, lat_assign1;
    wire [31:0] lat_desc0, lat_desc1;
    wire [26:0] lat_ulctrl;
    wire [1:0]  commit_pending;
    wire        ue_ra_done;
    wire        txm_en, txm_par, txm_valid;
    wire [1:0]  txm_slot;
    wire [8:0]  txm_idx;
    wire [7:0]  txm_byte;
    reg         ue_dlctrl_stb = 1'b0;
    reg  [31:0] ue_dlctrl = 32'd0;
    wire        err_tx_sat, err_budget;
    wire [7:0]  err_vec;
    wire        ptt_state;

    // Zeitbasis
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

    hnap_axil_regs u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(irq_o),
        .xb_req(), .xb_we(), .xb_addr(), .xb_wdata(), .xb_wstrb(), .xb_ack(1'b0), .xb_rdata(32'd0),
        .rxq_level(13'd0), .rxq_rdata(32'd0), .rxq_pop(), .rxq_ovf(1'b0),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctx_valid(16'd0), .ut_user(4'd0), .ut_valid(), .ut_mcs(), .ut_valid_vec(),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(), .loop_delay(), .loop_cfo(), .loop_gain(),
        .rate_shift(), .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp),
        .timing_advance(timing_advance), .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(),
        .ue_id(), .ue_rach(ue_rach), .bs_syncinfo(bs_syncinfo), .ring_ctrl(), .fec_job(), .trace_sel(),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch), .ctx_cmd_stb(), .ctx_cmd(),
        .fec_start(),
        .sf_tick(sf_tick), .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),
        .lat_ucslot(lat_ucslot), .lat_last(lat_last), .lat_need(lat_need),
        .lat_assign0(lat_assign0), .lat_assign1(lat_assign1), .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .commit_open(), .ue_ra_done(ue_ra_done),
        .st_lclk_alive(1'b0), .st_synced(1'b0), .st_synced_once(1'b0), .st_timebase_lost(1'b0),
        .st_ptt(ptt_state), .st_sync_state(8'd0), .st_s1_tries(8'd0), .tb_tx(tb_tx), .tb_rx(tb_rx),
        .t_abs(t_abs), .ue_syncinfo(32'd0), .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),
        .ue_dlctrl_raw0(32'd0), .ue_dlctrl_raw1(16'd0), .ring_wptr(32'd0), .fec_done(1'b0),
        .fec_crc_ok(1'b0), .sync_cfo(32'd0), .sync_e(38'd0), .sync_t(32'd0), .lat_loop(32'd0),
        .stat_lclk_hz(32'd0), .stat_strobe(18'd0), .ev_rach(1'b0), .ev_sync_gain(1'b0),
        .ev_sync_loss(1'b0), .ev_smp_tick(1'b0), .ev_trig(1'b0),
        .err_in({err_budget, 1'b0, 1'b0, err_tx_sat, 1'b0, 1'b0}), .cnt_inc(10'd0), .vit_qlevel(8'd0)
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

    wire        ilv_en;
    wire [2:0]  ilv_mcs;
    wire [11:0] ilv_i, ilv_tab;
    hnap_ilv_rom #(.TAB_FILE({ROM_DIR, "ilv_tab.hex"})) u_ilv (
        .clk(clk), .a_en(ilv_en), .a_mcs(ilv_mcs), .a_i(ilv_i), .a_tab(ilv_tab),
        .b_en(1'b0), .b_mcs(3'd0), .b_i(12'd0), .b_tab()
    );

    /* verilator lint_on UNUSEDSIGNAL */
    wire               tx_stb, tx_sat;
    wire signed [15:0] tx_i, tx_q;
    wire [6:0]         tx_n;

    hnap_tx_top #(
        .SYMTAB_FILE ({ROM_DIR, "symtab_v1.hex"}),
        .QPSK_FILE   ({CROM_DIR, "const_qpsk_s20p8.hex"}),
        .QAM16_FILE  ({CROM_DIR, "const_qam16_s20p8.hex"}),
        .QAM64_FILE  ({CROM_DIR, "const_qam64_s20p8.hex"}),
        .QAM256_FILE ({CROM_DIR, "const_qam256_s20p8.hex"}),
        .S0_FILE     ({ROM_DIR, "s0_sign.hex"}),
        .S1_FILE     ({ROM_DIR, "s1_sign.hex"}),
        .TW_FILE     ({CROM_DIR, "twiddle64_tx_s20p18.hex"}),
        .PRE_FILE    ({ROM_DIR, "preamble_i16.hex"})
    ) u_top (
        .clk(clk), .rst(rst | ctrl[8]),
        .role_tx(role[0]), .tx_enable(ctrl[2]), .compat_tx_wrap(compat[1]), .compat_ptt_gap(compat[4]),
        .ptt_cfg(ptt_cfg),
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_jump_big | tb_restart), .epoch_valid(epoch_valid), .tx_pend(tx_pend),
        .tx_quiet(tx_quiet), .tx_idle(tx_idle),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask), .lat_ucslot(lat_ucslot),
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .ue_rach(ue_rach), .ue_ra_done(ue_ra_done),
        .bs_syncinfo(bs_syncinfo), .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0), .xb_ack(), .xb_rdata(),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_n(tx_n),
        .ptt_o(), .ptt_state(ptt_state),
        .err_tx_sat(err_tx_sat), .err_budget(err_budget), .err_vec(err_vec)
    );

    // ---- Beobachtung (hierarchisch, nur gelesen) -------------------------------------------------------
    wire               o_acc    = u_top.u_ofdm.job_valid & u_top.u_ofdm.job_ready;
    wire               o_done   = u_top.u_ofdm.job_done;
    wire               fi_v     = u_top.u_ofdm.u_fft.in_valid;
    wire [5:0]         fi_idx   = u_top.u_ofdm.u_fft.in_idx;
    wire signed [26:0] fi_re    = u_top.u_ofdm.u_fft.in_re;
    wire signed [26:0] fi_im    = u_top.u_ofdm.u_fft.in_im;
    wire               fi_start = u_top.u_ofdm.u_fft.start;
    wire               c_acc    = u_top.u_coder.job_valid & u_top.u_coder.job_ready;
    wire               c_done   = u_top.u_coder.done;
    wire               m_start  = u_top.u_mapper.sym_start;
    wire               m_done   = u_top.u_mapper.sym_done;
    wire [15:0]        ord_frame = u_top.u_ctl.ord_frame;
    wire [2:0]         ord_sf    = u_top.u_ctl.ord_sf;
    wire [5:0]         ord_sym   = u_top.u_ctl.ord_sym;
    wire [2:0]         cq_level  = u_top.u_ctl.cq_level;
    wire               la_stb_o  = u_top.u_ctl.la_stb;
    wire               ev_late   = u_regs.irq_set[6];       // Quelle IRQ LATE (= ERR_STATUS.late_commit)
    wire               ev_err    = u_regs.irq_set[7];       // Quelle IRQ ERR

    // ---- Mitschriften ----------------------------------------------------------------------------------
    integer f_smp, f_s6, f_ord, f_lat, f_cod, f_log, f_sum;
    reg     files_open = 1'b0;
    integer cur_k, cur_sym, ord_k, ord_s;
    integer o_t0, c_t0, m_t0;
    /* verilator lint_off UNUSEDSIGNAL */
    reg [31:0] ord_info;
    reg signed [26:0] x_re [0:63];
    reg signed [26:0] x_im [0:63];
    integer n_ev [0:7];
    integer n_out = 0, n_symstart = 0, n_ord = 0, n_lat = 0, n_late_irq = 0, n_err_irq = 0, n_ra_done = 0;
    integer n_tx_jump = 0, n_tx_jump_big = 0, n_txsat = 0, n_budget = 0, n_la = 0, n_cod = 0, n_ifft = 0;
    integer max_ord = 0, max_cod = 0, max_map = 0, max_cq = 0, n_epoch_err = 0, n_dlctrl = 0, n_sw_err = 0;
    integer n_blocks = 0, n_axw = 0, n_axr = 0, n_miss_block = 0, n_flush = 0, n_ev_late = 0, n_ev_err = 0;
    integer k, j;
    // Zeitvertrag (docs/abweichungen/ap21.md A2, ARCH §5.2.2): tx_stb 3 Takte nach tb_stb; Auftrag fuer Symbol p + 1
    // nach tx_sym_start von p; Mapper-Start nicht vor der Annahme des Symbol-Auftrags; la_stb vor dem naechsten tb_stb
    integer n_txstb_bad = 0, n_ordseq_bad = 0, n_map_early = 0, n_la_late = 0, max_la_dly = 0, max_acc_dly = 0;
    integer t_stb = 0, t_symgo = 0;
    reg [3:0] stb_sr = 4'd0;
    /* verilator lint_on UNUSEDSIGNAL */
    reg       o_acc_d = 1'b0, la_pend = 1'b0;
    integer   nk, ns;
    reg     o_busy_r = 1'b0, c_busy_r = 1'b0, m_busy_r = 1'b0;

    // K = frame * 8 + sf mit Frame 65535 = -1 (vor der ersten Epoche am UE); nur integer (vorzeichenbehaftet)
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

    always @(posedge clk) begin
        if (files_open) begin
            if (tb_stb && tx_sym_start) begin
                cur_k   = kof(tx_frame, tx_sf);
                cur_sym = {26'd0, tx_sym};
                n_symstart = n_symstart + 1;
                t_symgo = cyc;
            end
            stb_sr  <= {stb_sr[2:0], tb_stb};
            if (tx_stb != stb_sr[2]) n_txstb_bad = n_txstb_bad + 1;
            if (tb_stb) begin
                if (la_pend) n_la_late = n_la_late + 1;
                la_pend = pt_sym_start;
                t_stb   = cyc;
            end
            if (la_stb_o) begin
                la_pend = 1'b0;
                if (cyc - t_stb > max_la_dly) max_la_dly = cyc - t_stb;
            end
            o_acc_d <= o_acc;
            if (m_start && !o_acc_d) n_map_early = n_map_early + 1;
            if (o_acc) begin
                nk = (cur_sym == 63) ? cur_k + 1 : cur_k;
                ns = (cur_sym == 63) ? 0 : cur_sym + 1;
                if (kof(ord_frame, ord_sf) != nk || {26'd0, ord_sym} != ns || (tb_stb && tx_sym_start))
                    n_ordseq_bad = n_ordseq_bad + 1;
                if (cyc - t_symgo > max_acc_dly) max_acc_dly = cyc - t_symgo;
            end
            if (tx_stb) begin
                if (cur_k >= 0 && cur_k < kend)
                    $fdisplay(f_smp, "%0d %0d %0d %0d %0d %0d %0d", cur_k, cur_sym, tx_n, tx_i, tx_q, tx_sat, ptt_state);
                n_out = n_out + 1;
            end
            if (tb_stb && tx_jump) n_tx_jump = n_tx_jump + 1;
            if (tb_stb && tx_jump_big) n_tx_jump_big = n_tx_jump_big + 1;
            if (tb_stb && (tx_jump_big || tb_restart)) n_flush = n_flush + 1;
            if (tb_stb && epoch_err) n_epoch_err = n_epoch_err + 1;
            for (k = 0; k < 8; k = k + 1)
                if (err_vec[k]) n_ev[k] = n_ev[k] + 1;
            if (err_budget) n_budget = n_budget + 1;
            if (err_tx_sat) n_txsat = n_txsat + 1;
            if (ue_ra_done) n_ra_done = n_ra_done + 1;
            if (ev_late) n_ev_late = n_ev_late + 1;
            if (ev_err) n_ev_err = n_ev_err + 1;
            if (la_stb_o) n_la = n_la + 1;
            if ({29'd0, cq_level} > max_cq) max_cq = {29'd0, cq_level};
            // Symbol-Auftrag
            if (o_acc) begin
                ord_k    = kof(ord_frame, ord_sf);
                ord_s    = {26'd0, ord_sym};
                ord_info = {18'd0, u_top.u_ofdm.job_send, u_top.u_ofdm.job_cells, u_top.u_ofdm.job_ent};
                o_t0     = cyc;
                o_busy_r = 1'b1;
                n_ord    = n_ord + 1;
            end
            if (o_done && o_busy_r) begin
                o_busy_r = 1'b0;
                if (cyc - o_t0 > max_ord) max_ord = cyc - o_t0;
                if (ord_k >= 0 && ord_k < kend)
                    $fdisplay(f_ord, "%0d %0d %0d %0d %03x %0d", ord_k, ord_s, ord_info[13], ord_info[12],
                              ord_info[11:0], cyc - o_t0);
            end
            // IFFT-Eingang
            if (fi_v) begin
                x_re[fi_idx] = fi_re;
                x_im[fi_idx] = fi_im;
            end
            if (fi_start) begin
                n_ifft = n_ifft + 1;
                if (ord_k >= 0 && ord_k < kend) begin
                    $fdisplay(f_s6, "# %0d %0d", ord_k, ord_s);
                    for (j = 0; j < 64; j = j + 1)
                        $fdisplay(f_s6, "%0d %0d", x_re[j], x_im[j]);
                end
            end
            // Coder und Mapper
            if (c_acc) begin
                c_t0 = cyc;
                c_busy_r = 1'b1;
                $fwrite(f_cod, "%0d %0d %0d %0d", u_top.u_coder.job_kind, u_top.u_coder.job_mcs,
                        u_top.u_coder.job_par, u_top.u_coder.job_slot);
            end
            if (c_done && c_busy_r) begin
                c_busy_r = 1'b0;
                $fdisplay(f_cod, " %0d %0d", cyc - c_t0, u_top.u_coder.err);
                if (cyc - c_t0 > max_cod) max_cod = cyc - c_t0;
                n_cod = n_cod + 1;
            end
            if (m_start) begin
                m_t0 = cyc;
                m_busy_r = 1'b1;
            end
            if (m_done && m_busy_r) begin
                m_busy_r = 1'b0;
                if (cyc - m_t0 > max_map) max_map = cyc - m_t0;
            end
            // Latch-Punkte
            if (lat_stb) begin
                $fdisplay(f_lat, "%0d %0d %02x %0d %0d %0d %0d", kof(lt_frame, lt_sf), lat_par, lat_mask, lat_ucslot,
                          lat_last, lat_need, commit_pending[lat_par]);
                n_lat = n_lat + 1;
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
                $display("tb_ap22: AXI-Schreibantwort %0d bei %05x", resp, addr);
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
                $display("tb_ap22: AXI-Leseantwort %0d bei %05x", resp, addr);
                n_sw_err = n_sw_err + 1;
            end
            n_axr = n_axr + 1;
        end
    endtask

    integer pc;
    reg [31:0] w;

    // Block ab pc bis ENDB ausfuehren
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
                        $display("tb_ap22: unbekannter Befehl %08x bei %0d", w, pc);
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
        if (!$value$plusargs("ops=%s", ops_file)) $fatal(1, "tb_ap22: +ops fehlt");
        if (!$value$plusargs("out=%s", out_pre))  $fatal(1, "tb_ap22: +out fehlt");
        if (!$value$plusargs("kend=%d", kend))    $fatal(1, "tb_ap22: +kend fehlt");
        have_dl = $value$plusargs("dl=%s", dl_file);
        if (!$value$plusargs("pace=%d", pace)) pace = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        for (k = 0; k < 65536; k = k + 1) ops[k] = 32'd0;
        $readmemh(ops_file, ops);
        dlmem[0] = 32'hFFFF_FFFF;
        if (have_dl) $readmemh(dl_file, dlmem);
        for (k = 0; k < 8; k = k + 1) n_ev[k] = 0;
        cur_k = -1000; cur_sym = 0; ord_k = -1000; ord_s = 0; ord_info = 32'd0;
        o_t0 = 0; c_t0 = 0; m_t0 = 0;
        f_smp = $fopen({out_pre, ".smp"}, "w");
        f_s6  = $fopen({out_pre, ".s6"}, "w");
        f_ord = $fopen({out_pre, ".ord"}, "w");
        f_lat = $fopen({out_pre, ".lat"}, "w");
        f_cod = $fopen({out_pre, ".cod"}, "w");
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
            axw(18'h00040, irq_st);             // quittieren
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
                if (rd[26:24] != w[18:16]) begin
                    $display("tb_ap22: UE_DLCTRL.sf %0d passt nicht zu TB_RX.sf %0d", rd[26:24], w[18:16]);
                    n_sw_err = n_sw_err + 1;
                end
            end
            if (tk != -1000) begin
                while (ops[pc][31:28] == 4'd11 && $signed({4'd0, ops[pc][27:0]}) < tk) begin
                    $display("tb_ap22: Block fuer K = %0d verpasst", ops[pc][27:0]);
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
            $fdisplay(f_sum, "PACE=%0d", pace);
            $fdisplay(f_sum, "CYCLES=%0d", cyc);
            $fdisplay(f_sum, "N_OUT=%0d", n_out);
            $fdisplay(f_sum, "N_SYMSTART=%0d", n_symstart);
            $fdisplay(f_sum, "N_ORD=%0d", n_ord);
            $fdisplay(f_sum, "N_IFFT=%0d", n_ifft);
            $fdisplay(f_sum, "N_COD=%0d", n_cod);
            $fdisplay(f_sum, "N_LAT=%0d", n_lat);
            $fdisplay(f_sum, "N_LA=%0d", n_la);
            $fdisplay(f_sum, "N_DLCTRL=%0d", n_dlctrl);
            for (k = 0; k < 8; k = k + 1)
                $fdisplay(f_sum, "N_ERRVEC%0d=%0d", k, n_ev[k]);
            $fdisplay(f_sum, "N_BUDGET=%0d", n_budget);
            $fdisplay(f_sum, "N_TXSAT=%0d", n_txsat);
            $fdisplay(f_sum, "N_RA_DONE=%0d", n_ra_done);
            $fdisplay(f_sum, "N_LATE_IRQ=%0d", n_late_irq);
            $fdisplay(f_sum, "N_EV_LATE=%0d", n_ev_late);
            $fdisplay(f_sum, "N_EV_ERR=%0d", n_ev_err);
            $fdisplay(f_sum, "N_ERR_IRQ=%0d", n_err_irq);
            $fdisplay(f_sum, "N_TX_JUMP=%0d", n_tx_jump);
            $fdisplay(f_sum, "N_TX_JUMP_BIG=%0d", n_tx_jump_big);
            $fdisplay(f_sum, "N_FLUSH=%0d", n_flush);
            $fdisplay(f_sum, "N_EPOCH_ERR=%0d", n_epoch_err);
            $fdisplay(f_sum, "N_BLOCKS=%0d", n_blocks);
            $fdisplay(f_sum, "N_MISS_BLOCK=%0d", n_miss_block);
            $fdisplay(f_sum, "N_SW_ERR=%0d", n_sw_err);
            $fdisplay(f_sum, "N_AXW=%0d", n_axw);
            $fdisplay(f_sum, "N_AXR=%0d", n_axr);
            $fdisplay(f_sum, "MAX_ORD=%0d", max_ord);
            $fdisplay(f_sum, "MAX_COD=%0d", max_cod);
            $fdisplay(f_sum, "MAX_MAP=%0d", max_map);
            $fdisplay(f_sum, "MAX_CQ=%0d", max_cq);
            $fdisplay(f_sum, "EPOCH_VALID=%0d", epoch_valid);
            $fdisplay(f_sum, "N_TXSTB_BAD=%0d", n_txstb_bad);
            $fdisplay(f_sum, "N_ORDSEQ_BAD=%0d", n_ordseq_bad);
            $fdisplay(f_sum, "N_MAP_EARLY=%0d", n_map_early);
            $fdisplay(f_sum, "N_LA_LATE=%0d", n_la_late);
            $fdisplay(f_sum, "MAX_LA_DLY=%0d", max_la_dly);
            $fdisplay(f_sum, "MAX_ACC_DLY=%0d", max_acc_dly);
            $fdisplay(f_sum, "FINISHED=1");
            $fclose(f_sum);
            $fclose(f_smp); $fclose(f_s6); $fclose(f_ord); $fclose(f_lat); $fclose(f_cod); $fclose(f_log);
            $finish;
        end
    end
endmodule

`default_nettype wire
