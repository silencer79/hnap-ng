// tb_ap27.v - Testbench AP-27: Empfangskette UE (hnap_rx_top) mit hnap_timebase, hnap_symtab (role_ue = 1,
// Port rx) und hnap_ilv_rom. Einspeisung im Strobe-Raster (hnap_tb_strobe: 128 Takte fest bzw. 390/391 im
// Wechsel), Echtzeitbetrieb: der Abtasttakt laeuft frei, die Kette rechnet retrospektiv aus dem Ring.
//
//   +stim=<datei>   Abtastwerte, $readmemh, ein Wort {I[15:0], Q[15:0]} s16.15 je Zeile (I12 << 4)
//   +nsmp=<n>       Zahl der Abtastwerte
//   +mcs=<datei>    MCS je Subframe des Stroms (12 bit: Slot s in [3s+2:3s]), Quelle dl_assign.txt; die
//                   Testbench legt damit UE_ID.mcs_dl an, wie es die Software je Slot taete
//   +out=<datei>    Ausgaben der Kette, eine Zeile je Ereignis (Format im Kopf von ap27_gen.py)
//   +stat=<datei>   KEY=VALUE: Zaehler, Budget-Messwerte
//   +compat=<n>     COMPAT (Vorgabe 0); +userid=<n> UE_ID.userid (Vorgabe 2)
//   +hnap_strobe_mode=<0|1>
// Die Testbench bewertet nichts selbst: Erwartung (Model, Ebene B) und Auswertung in ap27_check.py.
// Abbruch mit $fatal nur bei Haengen (Watchdog) oder fehlenden Dateien.
`timescale 1ns/1ps
`default_nettype none
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off WIDTHEXPAND */
/* verilator lint_off WIDTHTRUNC */

module tb_ap27;
    parameter MAXS  = 524288;           // Abtastwerte
    parameter MAXSF = 128;              // Subframes der MCS-Tabelle
    parameter IDLE_END = 300000;        // Takte ohne Aktivitaet nach dem letzten Abtastwert -> Ende
    parameter WDOG     = 4000000;       // Takte ohne Aktivitaet vor dem Ende -> Haengen

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    // ------------------------------------------------------------------ Parameter des Laufs
    reg [8*512-1:0] f_stim, f_mcs, f_out, f_stat;
    integer nsmp, compat_i, userid_i;
    reg [31:0] stim [0:MAXS-1];
    reg [11:0] mcs_tab [0:MAXSF-1];
    integer fo, fs, ii;
    reg     go = 1'b0;                      // Einspeisung erst, wenn die Zeitbasis bereit ist (rdy, <= 66 Takte)

    initial begin
        if (!$value$plusargs("stim=%s", f_stim)) $fatal(1, "tb_ap27: +stim fehlt");
        if (!$value$plusargs("mcs=%s", f_mcs))   $fatal(1, "tb_ap27: +mcs fehlt");
        if (!$value$plusargs("out=%s", f_out))   $fatal(1, "tb_ap27: +out fehlt");
        if (!$value$plusargs("stat=%s", f_stat)) $fatal(1, "tb_ap27: +stat fehlt");
        if (!$value$plusargs("nsmp=%d", nsmp))   $fatal(1, "tb_ap27: +nsmp fehlt");
        if (!$value$plusargs("compat=%d", compat_i)) compat_i = 0;
        if (!$value$plusargs("userid=%d", userid_i)) userid_i = 2;
        if (nsmp > MAXS) $fatal(1, "tb_ap27: zu viele Abtastwerte");
        for (ii = 0; ii < MAXSF; ii = ii + 1) mcs_tab[ii] = 12'd0;
        $readmemh(f_stim, stim, 0, nsmp - 1);
        $readmemh(f_mcs, mcs_tab);
        fo = $fopen(f_out, "w");
        fs = $fopen(f_stat, "w");
        if (fo == 0 || fs == 0) $fatal(1, "tb_ap27: Ausgabedatei nicht schreibbar");
        repeat (20) @(posedge clk);
        rst = 1'b0;
        repeat (300) @(posedge clk);
        go = 1'b1;
    end

    // ------------------------------------------------------------------ Abtasttakt und Einspeisung
    wire        smp_stb;
    wire [31:0] smp_cnt, mode_o;
    integer     k_fed = 0;
    wire        feed_on = go && (k_fed < nsmp);
    integer     n_align = 0;                // t_abs != Index des eingespeisten Abtastwerts
    reg signed [15:0] rx_i = 16'sd0, rx_q = 16'sd0;

    hnap_tb_strobe #(.MODE(0), .CPS_FIXED(128)) u_stb (
        .clk(clk), .rst(rst), .run(feed_on), .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(mode_o)
    );

    always @(posedge clk) begin
        if (smp_stb && (k_fed < nsmp)) begin
            rx_i  <= stim[k_fed][31:16];
            rx_q  <= stim[k_fed][15:0];
            k_fed <= k_fed + 1;
        end
    end

    // ------------------------------------------------------------------ Zeitbasis (UE)
    wire        tb_stb, tb_valid;
    wire [47:0] t_abs;
    wire [15:0] tx_frame, rx_frame, pt_frame, lt_frame;
    wire [2:0]  tx_sf, rx_sf, pt_sf, lt_sf;
    wire [5:0]  tx_sym, rx_sym, pt_sym, lt_sym;
    wire [6:0]  tx_smp, rx_smp, pt_smp, lt_smp;
    wire [31:0] tb_tx, tb_rx;
    wire        tx_sym_start, rx_sym_start, rx_sym_end, pt_sym_start, lt_sym_start, sf_tick, resync_arm,
                ra_window, smp_tick, tx_jump, tx_jump_big, rx_jump, rx_jump_big, pt_jump_big, lt_jump_big,
                tb_restart, tb_lost, epoch_valid, epoch_err, tx_pend;
    wire [3:0]  cfg_upd;
    wire        epoch_stb;
    wire [47:0] epoch_t;

    hnap_timebase u_tb (
        .clk(clk), .rst(rst), .smp_stb(smp_stb), .run(1'b1), .role_tx(1'b1), .role_rx(1'b1),
        .rx_offset_smp(16'd0), .ul_offset_smp(16'd0), .timing_advance(13'd0), .ptt_lead(12'd0),
        .sched_sym(6'd40), .latch_lead(4'd2), .smp_tick_n(13'd0), .epoch_stb(epoch_stb), .epoch_t(epoch_t),
        .tx_idle(1'b1), .tx_quiet(1'b1),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym), .tx_smp(tx_smp),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(pt_frame), .pt_sf(pt_sf), .pt_sym(pt_sym), .pt_smp(pt_smp),
        .lt_frame(lt_frame), .lt_sf(lt_sf), .lt_sym(lt_sym), .lt_smp(lt_smp),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(tx_sym_start), .rx_sym_start(rx_sym_start), .rx_sym_end(rx_sym_end),
        .pt_sym_start(pt_sym_start), .lt_sym_start(lt_sym_start), .sf_tick(sf_tick), .resync_arm(resync_arm),
        .ra_window(ra_window), .smp_tick(smp_tick), .tx_jump(tx_jump), .tx_jump_big(tx_jump_big),
        .rx_jump(rx_jump), .rx_jump_big(rx_jump_big), .pt_jump_big(pt_jump_big), .lt_jump_big(lt_jump_big),
        .tb_restart(tb_restart), .tb_lost(tb_lost), .epoch_valid(epoch_valid), .epoch_err(epoch_err),
        .tx_pend(tx_pend), .cfg_upd(cfg_upd)
    );

    // ------------------------------------------------------------------ Symboltabelle, Interleaver-ROM
    wire        st_req, st_valid;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire [11:0] st_ent;
    wire        tx_valid_u, xb_ack;
    wire [11:0] tx_ent_u;
    wire [3:0]  tx_type_u, rx_type;
    wire [1:0]  tx_slot_u, rx_slot;
    wire        tx_pilot_u, tx_pnr_u, tx_first_u, tx_last_u, rx_pilot, rx_pnr, rx_first, rx_last;
    wire [31:0] xb_rdata;

    hnap_symtab #(.INIT_FILE("symtab_v1.hex")) u_st (
        .clk(clk), .rst(rst), .role_ue(1'b1),
        .tx_req(1'b0), .tx_sf(3'd0), .tx_sym(6'd0), .tx_valid(tx_valid_u), .tx_ent(tx_ent_u), .tx_type(tx_type_u),
        .tx_slot(tx_slot_u), .tx_pilot(tx_pilot_u), .tx_pn_reset(tx_pnr_u), .tx_first(tx_first_u),
        .tx_last(tx_last_u),
        .rx_req(st_req), .rx_sf(st_sf), .rx_sym(st_sym), .rx_valid(st_valid), .rx_ent(st_ent), .rx_type(rx_type),
        .rx_slot(rx_slot), .rx_pilot(rx_pilot), .rx_pn_reset(rx_pnr), .rx_first(rx_first), .rx_last(rx_last),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0), .xb_ack(xb_ack),
        .xb_rdata(xb_rdata)
    );

    wire        ilv_en;
    wire [2:0]  ilv_mcs;
    wire [11:0] ilv_i, ilv_tab, ilv_a_tab;

    hnap_ilv_rom #(.TAB_FILE("ilv_tab.hex")) u_ilv (
        .clk(clk), .a_en(1'b0), .a_mcs(3'd0), .a_i(12'd0), .a_tab(ilv_a_tab),
        .b_en(ilv_en), .b_mcs(ilv_mcs), .b_i(ilv_i), .b_tab(ilv_tab)
    );

    // ------------------------------------------------------------------ MCS je Slot (UE_ID.mcs_dl)
    // Schluessel wie rx_top.UeRx: Subframe des Stroms = (n - 68 sym - 67) / 4352
    wire [31:0] q_n    = dut.u_sc.cur_n;
    wire [5:0]  q_sym  = dut.u_sc.cur_sym;
    wire [1:0]  q_slot = dut.u_sc.cur_slot;
    wire [31:0] q_base = q_n - 32'd68 * {26'd0, q_sym} - 32'd67;
    wire [31:0] q_key  = q_base / 32'd4352;
    wire [11:0] q_ent  = (q_key < MAXSF) ? mcs_tab[q_key] : 12'd0;
    wire [2:0]  mcs_dl = (q_slot == 2'd0) ? q_ent[2:0] : (q_slot == 2'd1) ? q_ent[5:3] :
                         (q_slot == 2'd2) ? q_ent[8:6] : q_ent[11:9];

    // ------------------------------------------------------------------ DUT
    wire        rxq_wr_valid, rxq_wr_last;
    wire [31:0] rxq_wr_data;
    wire        ctx_dbg_ack;
    wire [31:0] ctx_dbg_rdata;
    wire [15:0] ctx_valid;
    wire [31:0] ue_dlctrl, ue_dlctrl_raw0, ue_syncinfo, sync_cfo, sync_t;
    wire [15:0] ue_dlctrl_raw1;
    wire        ue_dlctrl_stb, ue_syncinfo_stb, st_synced, st_synced_once, ev_sync_gain, ev_sync_loss, err_budget;
    wire [9:0]  cnt_inc;
    wire [7:0]  vit_qlevel, st_sync_state, st_s1_tries;
    wire [37:0] sync_e;
    wire        x_job_ready, x_active, x_sb_re, x_out_valid, x_out_last;
    wire [11:0] x_sb_idx, x_rom_tab;
    wire [7:0]  x_out_data;
    reg         rx_en = 1'b0;
    wire [8:0]  compat = compat_i[8:0];

    hnap_rx_top dut (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),
        .rx_en(rx_en), .compat(compat), .ue_userid(userid_i[3:0]), .mcs_dl(mcs_dl),
        .thr_det(21'd1468006), .thr_sync(21'd1258291),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .rxq_wr_valid(rxq_wr_valid), .rxq_wr_ready(1'b1), .rxq_wr_data(rxq_wr_data), .rxq_wr_last(rxq_wr_last),
        .epoch_stb(epoch_stb), .epoch_t(epoch_t),
        .ctx_cmd_stb(1'b0), .ctx_cmd(6'd0), .ctx_dbg_req(1'b0), .ctx_dbg_addr(11'd0), .ctx_dbg_ack(ctx_dbg_ack),
        .ctx_dbg_rdata(ctx_dbg_rdata), .ctx_valid(ctx_valid),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl_raw0(ue_dlctrl_raw0),
        .ue_dlctrl_raw1(ue_dlctrl_raw1), .ue_syncinfo(ue_syncinfo), .ue_syncinfo_stb(ue_syncinfo_stb),
        .cnt_inc(cnt_inc), .vit_qlevel(vit_qlevel), .sync_cfo(sync_cfo), .sync_e(sync_e), .sync_t(sync_t),
        .st_synced(st_synced), .st_synced_once(st_synced_once), .st_sync_state(st_sync_state),
        .st_s1_tries(st_s1_tries), .ev_sync_gain(ev_sync_gain), .ev_sync_loss(ev_sync_loss),
        .err_budget(err_budget),
        .x_job_valid(1'b0), .x_job_ready(x_job_ready), .x_job_nsteps(12'd0), .x_job_punct(1'b0),
        .x_active(x_active), .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(1'b0), .x_sb_data(8'd0),
        .x_rom_en(1'b0), .x_rom_mcs(3'd0), .x_rom_i(12'd0), .x_rom_tab(x_rom_tab),
        .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last), .x_out_ready(1'b1)
    );

    always @(posedge clk) if (!rst) rx_en <= 1'b1;

    // ------------------------------------------------------------------ Mitschnitt und Messung
    reg [63:0] cyc = 64'd0;
    always @(posedge clk) cyc <= cyc + 64'd1;

    // Zaehlerstand der RX-Zeitbasis je Abtastwert (Pruefung des Epochenbefehls)
    reg [2:0]  tbsf  [0:MAXS-1];
    reg [5:0]  tbsym [0:MAXS-1];
    reg [6:0]  tbsmp [0:MAXS-1];
    reg [63:0] wrcyc [0:MAXS-1];       // Takt, in dem der Abtastwert in den Ring geschrieben wurde

    wire [31:0] rb_t_wr = dut.rb_t_wr;
    wire [31:0] rb_last = rb_t_wr - 32'd1;

    integer n_sym = 0, n_acq = 0, n_job_bad = 0, n_acq_late = 0, n_sym_late = 0, n_cell_ovf = 0, n_dlc_wait = 0;
    integer n_fft_ovf = 0, n_win_err = 0, n_x_busy = 0, n_err_job = 0, n_err_short = 0, n_err_len = 0;
    integer n_epoch_err = 0, n_tb_mis = 0, n_tb_chk = 0, n_resync_sym = 0, n_resync_dlc = 0, n_pk = 0;
    integer n_budget = 0, n_gain = 0, n_loss = 0, n_arm = 0, n_ch_end = 0, n_dec_late = 0;
    integer max_acq_lag = 0, max_sym_lag = 0, max_eq_clk = 0, max_ch_clk = 0, max_dec_lag = 0;
    integer max_sym_clk = 0, max_ld_wait = 0, lag, dclk;
    integer pk_w = 0;
    reg [31:0] pk [0:1031];
    reg        arm_open = 1'b0;           // zwischen resync_arm und Akquisition
    reg [31:0] arm_idx = 32'd0;
    reg [31:0] cur_sym_n = 32'd0;
    reg [63:0] eq_t0 = 64'd0, ch_t0 = 64'd0, sym_t0 = 64'd0;
    reg        ch_run = 1'b0;
    // Kanalenden (Fensterende des letzten Symbols) in Reihenfolge, fuer die Dekodier-Latenz
    reg [31:0] chend [0:4095];
    integer    chend_w = 0, chend_r = 0;
    integer    j;
    reg        eq_jv_d = 1'b0;

    always @(posedge clk) begin
        if (!rst) begin
            // Zeitbasis je Abtastwert
            if (tb_stb && (t_abs < MAXS)) begin
                tbsf[t_abs[18:0]]  <= rx_sf;
                tbsym[t_abs[18:0]] <= rx_sym;
                tbsmp[t_abs[18:0]] <= rx_smp;
                wrcyc[t_abs[18:0]] <= cyc;
            end
            if (epoch_err) n_epoch_err = n_epoch_err + 1;
            if (tb_stb && (t_abs != k_fed - 1)) n_align = n_align + 1;
            // resync_arm der Zeitbasis (Wiederholung der Suche ab sym 48)
            if (tb_stb && resync_arm) begin
                n_arm    = n_arm + 1;
                arm_open = 1'b1;
                arm_idx  = t_abs[31:0];
                $fwrite(fo, "W %0d\n", t_abs[31:0]);
            end
            // ---------------- Sync-Ereignisse (Ebene B, f0)
            if (dut.u_sync.ev_valid)
                $fwrite(fo, "E %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
                        dut.u_sync.ev_kind, dut.u_sync.ev_n, dut.u_sync.ev_mr, dut.u_sync.ev_mi, dut.u_sync.ev_x,
                        dut.u_sync.ev_phase, dut.u_sync.ev_e, dut.u_sync.ev_energy, dut.u_sync.ev_acq,
                        dut.u_sync.ev_reset, dut.u_sync.ev_try, dut.u_sync.ev_dtau, dut.u_sync.ev_timer,
                        dut.u_sync.ev_phase_cfo, $signed(dut.u_sync.ev_dtheta));
            if (dut.sy_start)
                $fwrite(fo, "N %0d %0d %0d\n", dut.sy_start_n, dut.sy_filt, $signed(dut.sy_prev));
            if (dut.u_sync.acq) begin
                n_acq = n_acq + 1;
                lag   = rb_last - dut.u_sync.acq_n;
                if (lag > max_acq_lag) max_acq_lag = lag;
                if (lag < 0 || lag > 67) n_acq_late = n_acq_late + 1;
                arm_open = 1'b0;
                $fwrite(fo, "A %0d %0d %0d %0d %0d %0d\n", dut.u_sync.acq_n, $signed(dut.u_sync.cfo),
                        $signed(dut.u_sync.cfo_coarse), dut.u_sync.acq_theta, dut.u_sync.acq_exp,
                        dut.u_sync.rssi_e);
                ch_t0  = cyc;
                ch_run = 1'b1;
            end
            if (epoch_stb)
                $fwrite(fo, "T %0d\n", epoch_t);
            // ---------------- Kanalschaetzung (f1)
            if (dut.u_chest.r_valid)
                $fwrite(fo, "R %0d %0d %0d\n", dut.u_chest.r_idx, dut.u_chest.r_re, dut.u_chest.r_im);
            if (dut.u_chest.done && ch_run) begin
                ch_run = 1'b0;
                dclk   = cyc - ch_t0;
                if (dclk > max_ch_clk) max_ch_clk = dclk;
            end
            if (dut.in_valid && dut.in_ready)
                $fwrite(fo, "I %0d %0d %0d %0d\n", dut.in_rexp, dut.in_theta, $signed(dut.in_dtheta), dut.in_nref);
            // ---------------- Symbole (f2, f3)
            if (dut.y_ld_valid && dut.g_y && dut.ld_job_ready) begin
                lag = rb_last - dut.y_ld_end;
                if (lag > max_ld_wait) max_ld_wait = lag;
            end
            if (dut.eq_job_valid && dut.eq_job_ready) begin
                n_sym     = n_sym + 1;
                cur_sym_n = dut.u_sc.cur_n;
                eq_t0     = cyc;
                $fwrite(fo, "Y %0d %0d %0d %0d\n", dut.u_sc.cur_n, dut.u_sc.cur_sf, dut.u_sc.cur_sym, dut.eq_job_pilot);
                // Zeitbasis: Fensterende = (sf, sym, smp 67) der RX-Zeitlinie
                if (dut.u_sc.cur_n < MAXS) begin
                    n_tb_chk = n_tb_chk + 1;
                    if (tbsf[dut.u_sc.cur_n[18:0]] != dut.u_sc.cur_sf || tbsym[dut.u_sc.cur_n[18:0]] != dut.u_sc.cur_sym ||
                        tbsmp[dut.u_sc.cur_n[18:0]] != 7'd67)
                        n_tb_mis = n_tb_mis + 1;
                end
                // keine Symbolverarbeitung zwischen resync_arm und Akquisition
                if (arm_open && ((dut.u_sc.cur_n - arm_idx) < 32'h80000000))
                    n_resync_sym = n_resync_sym + 1;
            end
            if (dut.eq_cell_valid)
                $fwrite(fo, "C %0d %0d %0d\n", dut.eq_cell_bin, dut.eq_cell_i, dut.eq_cell_q);
            if (dut.nw_valid && dut.nw_ready)
                $fwrite(fo, "H %0d %0d\n", dut.nw_theta, dut.nw_nref);
            if (dut.eq_done) begin
                $fwrite(fo, "S %0d %0d %0d %0d %0d %0d\n", dut.u_eq.res_p0, dut.u_eq.res_p1, dut.u_eq.res_g0,
                        dut.u_eq.res_g1, $signed(dut.u_eq.res_dtheta), dut.u_eq.res_corr);
                dclk = cyc - eq_t0;
                if (dclk > max_eq_clk) max_eq_clk = dclk;
                // jede Stufe vor dem naechsten Symbol fertig: Entzerrer fertig, bevor n + 68 geschrieben ist
                lag = rb_last - cur_sym_n;
                if (lag > max_sym_lag) max_sym_lag = lag;
                if (lag >= 68) n_sym_late = n_sym_late + 1;
                if (cur_sym_n < MAXS) begin
                    dclk = cyc - wrcyc[cur_sym_n[18:0]];
                    if (dclk > max_sym_clk) max_sym_clk = dclk;
                end
            end
            // ---------------- Backend: Auftraege, Zellen-FIFO, Abgriffe (m1...m5)
            if (dut.bj_valid && dut.bj_ready)
                $fwrite(fo, "B %0d %0d %0d %0d %0d %0d %0d\n", dut.bj_type, dut.bj_mcs, dut.bj_userid, dut.bj_frame,
                        dut.bj_sf, dut.bj_slot, dut.bj_parity);
            if (dut.cf_valid && dut.cf_tag == 2'd2) begin
                n_ch_end = n_ch_end + 1;
                chend[chend_w % 4096] = cur_sym_n;
                chend_w = chend_w + 1;
            end
            if (dut.cf_valid && dut.cf_tag != 2'd0)
                $fwrite(fo, "F %0d %0d\n", dut.cf_tag, dut.cf_data);
            if (dut.u_be.tap_ev[0]) $fwrite(fo, "M1S\n");
            if (dut.u_be.tap_cell_valid)
                $fwrite(fo, "M1 %0d %0d\n", $signed(dut.u_be.tap_cell_i), $signed(dut.u_be.tap_cell_q));
            if (dut.u_be.tap_soft_we)
                $fwrite(fo, "M2 %0d %0d\n", dut.u_be.tap_soft_addr, dut.u_be.tap_soft_data);
            if (dut.u_be.tap_ev[1]) $fwrite(fo, "M1E\n");
            if (dut.u_be.tap_ev[3]) $fwrite(fo, "M3S\n");
            if (dut.u_be.tap_fec_valid) $fwrite(fo, "M3 %0d\n", dut.u_be.tap_fec_data);
            if (dut.u_be.tap_dec_valid) $fwrite(fo, "M4 %0d %0d\n", dut.u_be.tap_dec_data, dut.u_be.tap_dec_last);
            if (dut.u_be.err_cell_ovf) n_cell_ovf = n_cell_ovf + 1;
            if (dut.u_be.err_cell_short) n_err_short = n_err_short + 1;
            if (dut.u_be.err_job) n_err_job = n_err_job + 1;
            if (dut.u_be.err_len) n_err_len = n_err_len + 1;
            // ---------------- Paketstrom
            if (rxq_wr_valid) begin
                pk[pk_w] = rxq_wr_data;
                pk_w = pk_w + 1;
                if (rxq_wr_last) begin
                    $fwrite(fo, "P");
                    for (j = 0; j < pk_w; j = j + 1) $fwrite(fo, " %08x", pk[j]);
                    $fwrite(fo, "\n");
                    n_pk = n_pk + 1;
                    pk_w = 0;
                    // Dekodier-Latenz: Paket fertig vor dem Ende des Kanals 15 Symbole spaeter
                    if (chend_r < chend_w) begin
                        lag = rb_last - chend[chend_r % 4096];
                        if (lag > max_dec_lag) max_dec_lag = lag;
                        if (lag >= 15 * 68) n_dec_late = n_dec_late + 1;
                        chend_r = chend_r + 1;
                    end
                end
            end
            if (ue_dlctrl_stb) begin
                $fwrite(fo, "D %0d %0d %0d\n", ue_dlctrl, ue_dlctrl_raw0, ue_dlctrl_raw1);
                if (arm_open) n_resync_dlc = n_resync_dlc + 1;
            end
            if (ue_syncinfo_stb)
                $fwrite(fo, "Z %0d\n", ue_syncinfo);
            // ---------------- Sync-Gewinn/-Verlust
            if (ev_sync_gain) begin
                n_gain = n_gain + 1;
                $fwrite(fo, "G %0d\n", sync_t);
            end
            if (ev_sync_loss) begin
                n_loss = n_loss + 1;
                $fwrite(fo, "L %0d\n", dut.u_sc.dl_r);
            end
            // ---------------- Budget
            if (dut.ld_done && !dut.ld_res_ok) n_job_bad = n_job_bad + 1;
            if (dut.fft_done && dut.u_fft.ovf) n_fft_ovf = n_fft_ovf + 1;
            if (dut.u_sync.win_err) n_win_err = n_win_err + 1;
            if (dut.eq_err_x) n_x_busy = n_x_busy + 1;
            if (dut.u_sc.dlc_wait) n_dlc_wait = n_dlc_wait + 1;
            if (err_budget) n_budget = n_budget + 1;
        end
    end

    // ------------------------------------------------------------------ Ende, Watchdog
    integer idle = 0;
    wire act = dut.u_sync.busy || dut.own_v_r || dut.ch_busy || dut.eq_busy || (dut.u_be.tap_ev != 6'd0) ||
               dut.u_be.tap_fec_valid || dut.u_be.tap_dec_valid || dut.u_be.tap_cell_valid || rxq_wr_valid ||
               dut.cf_valid || dut.bj_valid || smp_stb;
    always @(posedge clk) begin
        if (rst)
            idle <= 0;
        else if (act)
            idle <= 0;
        else
            idle <= idle + 1;
        if (!rst && (k_fed >= nsmp) && (idle >= IDLE_END)) begin
            $fwrite(fs, "MODE=%0d\nCOMPAT=%0d\nSAMPLES=%0d\nCYCLES=%0d\nALIGN_ERR=%0d\n", mode_o, compat_i, k_fed, cyc,
                    n_align);
            $fwrite(fs, "SYMBOLS=%0d\nACQ=%0d\nPACKETS=%0d\nGAIN=%0d\nLOSS=%0d\nARM=%0d\nCH_END=%0d\n",
                    n_sym, n_acq, n_pk, n_gain, n_loss, n_arm, n_ch_end);
            $fwrite(fs, "JOB_NOT_OK=%0d\nACQ_LATE=%0d\nSYM_LATE=%0d\nCELL_OVF=%0d\nDLC_WAIT=%0d\nDEC_LATE=%0d\n",
                    n_job_bad, n_acq_late, n_sym_late, n_cell_ovf, n_dlc_wait, n_dec_late);
            $fwrite(fs, "FFT_OVF=%0d\nWIN_ERR=%0d\nX_BUSY=%0d\nERR_JOB=%0d\nERR_SHORT=%0d\nERR_LEN=%0d\n",
                    n_fft_ovf, n_win_err, n_x_busy, n_err_job, n_err_short, n_err_len);
            $fwrite(fs, "EPOCH_ERR=%0d\nTB_CHK=%0d\nTB_MIS=%0d\nRESYNC_SYM=%0d\nRESYNC_DLC=%0d\nERR_BUDGET=%0d\n",
                    n_epoch_err, n_tb_chk, n_tb_mis, n_resync_sym, n_resync_dlc, n_budget);
            $fwrite(fs, "MAX_ACQ_LAG=%0d\nMAX_SYM_LAG=%0d\nMAX_EQ_CLK=%0d\nMAX_CHEST_CLK=%0d\nMAX_DEC_LAG=%0d\n",
                    max_acq_lag, max_sym_lag, max_eq_clk, max_ch_clk, max_dec_lag);
            $fwrite(fs, "MAX_SYM_CLK=%0d\nMAX_LD_WAIT=%0d\nVIT_QLEVEL_END=%0d\nDONE=1\n", max_sym_clk, max_ld_wait,
                    vit_qlevel);
            $fclose(fo);
            $fclose(fs);
            $finish;
        end
        if (!rst && (k_fed < nsmp) && (idle >= WDOG)) begin
            $display("HNAP_TB_RESULT ap27 FAIL Haengen bei Abtastwert %0d", k_fed);
            $fatal(1, "tb_ap27: Watchdog");
        end
    end
endmodule

`default_nettype wire
