// tb_ap16.v - Testbench AP-16: hnap_timebase + hnap_ptt (+ hnap_symtab fuer die Vorschau)
//
// Ein Stimulusprogramm (<s>.prog.hex, ap16_model.py) setzt Rollen und Register und gibt
// Befehle zu bestimmten Abtastwerten; die Belegung (<s>.plan.hex, aus ul_symbol_alloc.txt)
// bestimmt zusammen mit der Symboltabelle, welche Symbole "gesendet" werden - das ist der
// Teil von hnap_tx_ctl (AP-22), den diese Testbench nachbildet:
//   Antwort auf pt_sym_start: la_on = plan[{pt_frame[0], pt_sf, pt_sym}] && Typ in
//   {DATA, S0A, S0B, S1, ULCTRL, RA_REQ}, la_ulctrl = Typ == ULCTRL, 24 Takte nach tb_stb.
// Je Abtastwert entstehen vier Worte (Stroeme a...d) und im Fenster [pa_n0, pa_n1) ein
// Wort des Ebene-A-Stroms pa; ap16_cmp vergleicht mit den Solldateien.
//   a = {tb_tx, tb_rx}                                   b = {t_abs, tx_frame}
//   c = {rx_frame, pt{sf,sym,smp}, lt{sf,sym,smp}, ev}   d = {pt_frame, lt_frame, 26'd0, flags}
//   ev: 0 tx_sym_start 1 rx_sym_start 2 rx_sym_end 3 pt_sym_start 4 lt_sym_start 5 sf_tick
//       6 resync_arm 7 ra_window 8 smp_tick 9 tx_jump 10 tx_jump_big 11 rx_jump
//       12 rx_jump_big 13 epoch_valid 14 ptt_o 15 tx_idle
//   flags: 0 tb_valid 1 tx_pend 2 epoch_err (seit dem letzten Abtastwert) 3 tb_restart
//          4 pt_jump_big 5 lt_jump_big
//   pa = {ptt_state, tx{frame[0], sf, sym}, tx_smp}
// Assertion (PLAN AP-16): jedes gesendete Symbol der Sendezeitbasis hat genau 68
// aufeinanderfolgende Abtastwerte smp 0...67; kein Sprung landet in einem Sendesymbol.
// +force_idle=1 schaltet die Sperre der Sendezeitbasis ab (Negativprobe der Assertion);
// +assert_rpt=<datei> erhaelt dann die Art der ausgeloesten Assertion, +skip_jump_chk=1
// laesst nur die Laengenpruefung uebrig.
//
// Befehle {when[31:0], op[7:0], arg[47:0]}; when = ffffffff: vor dem Start. op: 1 ROLE
// {role_rx, role_tx}  2 RUN  3 RX_OFFSET_SMP  4 UL_OFFSET_SMP  5 TIMING_ADVANCE  6 PTT
// 7 COMPAT.ptt_gap  8 TB_SET_EPOCH  9 SCHED  10 Belegung ein/aus  11 Strobe-Pause (Takte)
// 12 tx_quiet. Befehle zum Abtastwert n werden ab 4 Takte nach tb_stb(n) ausgefuehrt.
//
// tb_rpt: "<abtastwerte> <gepruefte sendesymbole> <max. Takte zwischen zwei Abschluessen
//   derselben Umrechnung> <max. Takte Epochenbefehl bis neuer Sollversatz> <Takte smp_stb
//   bis tb_stb> <tb_restart> <epoch_err> <tx_jump> <tx_jump_big> <rx_jump> <tb_lost-Flanken>"
`timescale 1ns/1ps
`default_nettype none

module tb_ap16;
    localparam DEPTH = 200000;
    localparam [31:0] INIT = 32'hffffffff;

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    integer nsamp, nprog, pa_n0, pa_n1, force_idle_i, skip_i, fd_out, fd_rpt, fd_as, i;
    reg [8*1024-1:0] prog_file, plan_file, out_file, rpt_file, as_file;
    reg [87:0] prog [0:1023];
    reg        plan [0:1023];
    reg        sent [0:1023];

    // ---------------------------------------------------------------- Strobe
    reg         stb_run = 1'b0;
    wire        smp_stb;
    wire [31:0] smp_cnt, stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(stb_run), .smp_stb(smp_stb),
                          .smp_cnt(smp_cnt), .mode_o(stb_mode));

    // ---------------------------------------------------------------- Register
    reg         run = 1'b0;
    reg  [1:0]  role = 2'd0;            // {role_rx, role_tx}
    reg  [15:0] rx_off = 16'd0, ul_off = 16'd0;
    reg  [12:0] ta = 13'd0;
    reg  [26:0] ptt_cfg = 27'd0;
    reg         compat_gap = 1'b0;
    reg  [28:0] sched = 29'h00880228;
    reg         plan_en = 1'b0;
    reg         quiet = 1'b0;
    reg         epoch_stb = 1'b0;
    reg  [47:0] epoch_t = 48'd0;
    reg         force_idle = 1'b0;
    reg         skip_jump_chk = 1'b0;

    // ---------------------------------------------------------------- DUT
    wire        tb_stb, tb_valid;
    wire [47:0] t_abs;
    wire [15:0] tx_frame, rx_frame, pt_frame, lt_frame;
    wire [2:0]  tx_sf, rx_sf, pt_sf, lt_sf;
    wire [5:0]  tx_sym, rx_sym, pt_sym, lt_sym;
    wire [6:0]  tx_smp, rx_smp, pt_smp, lt_smp;
    wire [31:0] tb_tx, tb_rx;
    wire        tx_sym_start, rx_sym_start, rx_sym_end, pt_sym_start, lt_sym_start;
    wire        sf_tick, resync_arm, ra_window, smp_tick;
    wire        tx_jump, tx_jump_big, rx_jump, rx_jump_big, pt_jump_big, lt_jump_big, tb_restart;
    wire        tb_lost, epoch_valid, epoch_err, tx_pend;
    wire [3:0]  cfg_upd;
    wire        ptt_o, ptt_state, ptt_auto, ptt_idle;
    wire        tx_idle = force_idle | ptt_idle;
    reg         la_stb = 1'b0, la_on = 1'b0, la_ulctrl = 1'b0;

    hnap_timebase dut (
        .clk(clk), .rst(rst), .smp_stb(smp_stb),
        .run(run), .role_tx(role[0]), .role_rx(role[1]),
        .rx_offset_smp(rx_off), .ul_offset_smp(ul_off), .timing_advance(ta),
        .ptt_lead(ptt_cfg[11:0]), .sched_sym(sched[5:0]), .latch_lead(sched[11:8]),
        .smp_tick_n(sched[28:16]), .epoch_stb(epoch_stb), .epoch_t(epoch_t),
        .tx_idle(tx_idle), .tx_quiet(quiet),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym), .tx_smp(tx_smp),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(pt_frame), .pt_sf(pt_sf), .pt_sym(pt_sym), .pt_smp(pt_smp),
        .lt_frame(lt_frame), .lt_sf(lt_sf), .lt_sym(lt_sym), .lt_smp(lt_smp),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(tx_sym_start), .rx_sym_start(rx_sym_start), .rx_sym_end(rx_sym_end),
        .pt_sym_start(pt_sym_start), .lt_sym_start(lt_sym_start), .sf_tick(sf_tick),
        .resync_arm(resync_arm), .ra_window(ra_window), .smp_tick(smp_tick),
        .tx_jump(tx_jump), .tx_jump_big(tx_jump_big), .rx_jump(rx_jump), .rx_jump_big(rx_jump_big),
        .pt_jump_big(pt_jump_big), .lt_jump_big(lt_jump_big), .tb_restart(tb_restart),
        .tb_lost(tb_lost), .epoch_valid(epoch_valid), .epoch_err(epoch_err), .tx_pend(tx_pend),
        .cfg_upd(cfg_upd)
    );

    hnap_ptt u_ptt (
        .clk(clk), .rst(rst), .tb_stb(tb_stb), .role_tx(role[0]),
        .lead(ptt_cfg[11:0]), .tail(ptt_cfg[23:12]), .pol(ptt_cfg[24]), .force_on(ptt_cfg[25]),
        .src(ptt_cfg[26]), .compat_gap(compat_gap),
        .la_stb(la_stb), .la_on(la_on), .la_ulctrl(la_ulctrl),
        .ptt_o(ptt_o), .ptt_state(ptt_state), .ptt_auto(ptt_auto), .tx_idle(ptt_idle)
    );

    // Symboltabelle (UL-Tabellen ueber den Sendeport, role_ue = 1) fuer die PTT-Vorschau
    wire        st_valid, st_rx_valid, st_ack;
    wire [11:0] st_ent, st_rx_ent;
    wire [3:0]  st_type, st_rx_type;
    wire [1:0]  st_slot, st_rx_slot;
    wire        st_pilot, st_pn, st_first, st_last, st_rx_pilot, st_rx_pn, st_rx_first, st_rx_last;
    wire [31:0] st_rdata;
    hnap_symtab u_st (
        .clk(clk), .rst(rst), .role_ue(1'b1),
        .tx_req(pt_sym_start), .tx_sf(pt_sf), .tx_sym(pt_sym),
        .tx_valid(st_valid), .tx_ent(st_ent), .tx_type(st_type), .tx_slot(st_slot),
        .tx_pilot(st_pilot), .tx_pn_reset(st_pn), .tx_first(st_first), .tx_last(st_last),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0),
        .rx_valid(st_rx_valid), .rx_ent(st_rx_ent), .rx_type(st_rx_type), .rx_slot(st_rx_slot),
        .rx_pilot(st_rx_pilot), .rx_pn_reset(st_rx_pn), .rx_first(st_rx_first), .rx_last(st_rx_last),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0),
        .xb_ack(st_ack), .xb_rdata(st_rdata)
    );
    wire type_tx = (st_type == 4'd2) || (st_type == 4'd4) || (st_type == 4'd5) || (st_type == 4'd6) ||
                   (st_type == 4'd8) || (st_type == 4'd9);

    // ---------------------------------------------------------------- Vergleich
    reg         cap_v = 1'b0, pa_v = 1'b0, cmp_done = 1'b0;
    reg  [63:0] wa, wb, wc, wd;
    reg  [19:0] wpa;
    wire        fin_a, fin_b, fin_c, fin_d, fin_pa;
    ap16_cmp #(.NAME("sa"), .WIDTH(64), .DEPTH(DEPTH)) u_ca (
        .clk(clk), .rst(rst), .valid(cap_v), .data(wa), .done(cmp_done), .finished(fin_a));
    ap16_cmp #(.NAME("sb"), .WIDTH(64), .DEPTH(DEPTH)) u_cb (
        .clk(clk), .rst(rst), .valid(cap_v), .data(wb), .done(cmp_done), .finished(fin_b));
    ap16_cmp #(.NAME("sc"), .WIDTH(64), .DEPTH(DEPTH)) u_cc (
        .clk(clk), .rst(rst), .valid(cap_v), .data(wc), .done(cmp_done), .finished(fin_c));
    ap16_cmp #(.NAME("sd"), .WIDTH(64), .DEPTH(DEPTH)) u_cd (
        .clk(clk), .rst(rst), .valid(cap_v), .data(wd), .done(cmp_done), .finished(fin_d));
    ap16_cmp #(.NAME("pa"), .WIDTH(20), .DEPTH(DEPTH)) u_cpa (
        .clk(clk), .rst(rst), .valid(pa_v), .data(wpa), .done(cmp_done), .finished(fin_pa));

    // ---------------------------------------------------------------- Ablauf
    integer n_tb, ph, pp, pause_cnt;
    reg     ended, started;
    reg  [47:0] lt_t;
    reg  [31:0] lt_tbtx, lt_tbrx;
    reg  [15:0] lt_txf, lt_rxf, lt_ptf, lt_ltf, lt_ptp, lt_ltp;
    reg  [12:0] lt_ev;
    reg  [3:0]  lt_fl;
    reg         err_sticky, pt_ev;
    reg  [9:0]  pt_idx, lt_txidx;
    reg  [6:0]  lt_txsmp;
    wire [9:0]  tx_idx = {tx_frame[0], tx_sf, tx_sym};

    // Sendesymbol-Pruefung
    reg         sy_seen, sy_on, sy_ok;
    reg  [9:0]  sy_idx;
    integer     sy_cnt, n_onsym;
    // Messwerte
    integer     gap0, gap1, gap2, max_gap, ep_cnt, max_ep, stb_cnt, stb_lat, n_restart, n_err, n_txj, n_txb,
                n_rxj, n_lost;
    reg         ep_run, ep_seen3, g0v, g1v, g2v, lost_q, stb_run_m;
    reg  [87:0] pw;

    // Markerdatei fuer die Negativprobe: "<1 = Symbollaenge | 2 = Sprung im Sendesymbol>"
    task assert_report;
        input integer kind;
        begin
            if (as_file != 0) begin
                fd_as = $fopen(as_file, "w");
                if (fd_as != 0) begin
                    $fwrite(fd_as, "%0d\n", kind);
                    $fclose(fd_as);
                end
            end
        end
    endtask

    task do_op;
        input [7:0]  op;
        input [47:0] arg;
        begin
            case (op)
                8'd1:  role       <= arg[1:0];
                8'd2:  run        <= arg[0];
                8'd3:  rx_off     <= arg[15:0];
                8'd4:  ul_off     <= arg[15:0];
                8'd5:  ta         <= arg[12:0];
                8'd6:  ptt_cfg    <= arg[26:0];
                8'd7:  compat_gap <= arg[0];
                8'd8:  begin epoch_stb <= 1'b1; epoch_t <= arg; end
                8'd9:  sched      <= arg[28:0];
                8'd10: plan_en    <= arg[0];
                8'd11: begin stb_run <= 1'b0; pause_cnt = arg[31:0]; end
                8'd12: quiet      <= arg[0];
                default: begin
                    $display("HNAP_TB_RESULT ap16 FAIL unbekannter Befehl %0d", op);
                    $fatal(1, "tb_ap16: Befehl");
                end
            endcase
        end
    endtask

    always @(posedge clk) begin
        cap_v     <= 1'b0;
        pa_v      <= 1'b0;
        cmp_done  <= 1'b0;
        epoch_stb <= 1'b0;
        la_stb    <= 1'b0;
        if (!rst && !started) begin
            // ---- Befehle vor dem Start, einer je Takt
            pw = prog[pp];
            if (pp < nprog && pw[87:56] == INIT) begin
                do_op(pw[55:48], pw[47:0]);
                pp = pp + 1;
            end else begin
                started <= 1'b1;
                stb_run <= 1'b1;
            end
        end else if (!rst && !ended) begin
            // ---- Messungen
            if (epoch_err) begin err_sticky = 1'b1; n_err = n_err + 1; end
            lost_q <= tb_lost;
            if (tb_lost && !lost_q) n_lost = n_lost + 1;
            gap0 = gap0 + 1; gap1 = gap1 + 1; gap2 = gap2 + 1;
            if (cfg_upd[0]) begin if (g0v && gap0 > max_gap) max_gap = gap0; gap0 = 0; g0v = 1'b1; end
            if (cfg_upd[1]) begin if (g1v && gap1 > max_gap) max_gap = gap1; gap1 = 0; g1v = 1'b1; end
            if (cfg_upd[2]) begin if (g2v && gap2 > max_gap) max_gap = gap2; gap2 = 0; g2v = 1'b1; end
            if (!run) begin g0v = 1'b0; g1v = 1'b0; g2v = 1'b0; end
            if (ep_run) begin
                ep_cnt = ep_cnt + 1;
                if (epoch_err) ep_run = 1'b0;
                if (cfg_upd[3]) ep_seen3 = 1'b1;
                else if (cfg_upd[0] && ep_seen3) begin
                    if (ep_cnt > max_ep) max_ep = ep_cnt;
                    ep_run = 1'b0;
                end
            end
            if (epoch_stb) begin ep_run = 1'b1; ep_seen3 = 1'b0; ep_cnt = 0; end
            stb_cnt = stb_cnt + 1;
            if (smp_stb) begin stb_cnt = 0; stb_run_m = 1'b1; end

            // ---- Strobe-Pause
            if (!stb_run && run) begin
                if (pause_cnt <= 1) stb_run <= 1'b1;
                else pause_cnt = pause_cnt - 1;
            end

            // ---- Abtastwert
            if (ph != 0) ph = ph + 1;
            if (tb_stb) begin
                if (ph != 0 && ph < 40) begin
                    $display("HNAP_TB_RESULT ap16 FAIL Abtastwert vor Ende der Bearbeitung");
                    $fatal(1, "tb_ap16: Budget");
                end
                if (stb_run_m) begin
                    if (stb_lat != 0 && stb_cnt != stb_lat) begin
                        $display("HNAP_TB_RESULT ap16 FAIL Latenz smp_stb -> tb_stb nicht konstant");
                        $fatal(1, "tb_ap16: Latenz");
                    end
                    stb_lat = stb_cnt;
                end
                ph      = 1;
                lt_t    <= t_abs;
                lt_tbtx <= tb_tx;
                lt_tbrx <= tb_rx;
                lt_txf  <= tx_frame;
                lt_rxf  <= rx_frame;
                lt_ptf  <= pt_frame;
                lt_ltf  <= lt_frame;
                lt_ptp  <= {pt_sf, pt_sym, pt_smp};
                lt_ltp  <= {lt_sf, lt_sym, lt_smp};
                lt_ev   <= {rx_jump_big, rx_jump, tx_jump_big, tx_jump, smp_tick, ra_window, resync_arm,
                            sf_tick, lt_sym_start, pt_sym_start, rx_sym_end, rx_sym_start, tx_sym_start};
                lt_fl   <= {lt_jump_big, pt_jump_big, tb_restart, err_sticky};
                err_sticky = 1'b0;
                pt_ev   <= pt_sym_start;
                pt_idx  <= {pt_frame[0], pt_sf, pt_sym};
                lt_txidx <= tx_idx;
                lt_txsmp <= tx_smp;
                if (tb_restart) n_restart = n_restart + 1;
                if (tx_jump)     n_txj = n_txj + 1;
                if (tx_jump_big) n_txb = n_txb + 1;
                if (rx_jump)     n_rxj = n_rxj + 1;

                // Sendesymbol: genau 68 Abtastwerte in Folge
                if (tb_restart) sy_seen = 1'b0;
                if (!sy_seen || sy_idx != tx_idx) begin
                    if (sy_seen && sy_on) begin
                        if (sy_cnt != 68 || !sy_ok) begin
                            $display("HNAP_TB_RESULT ap16 FAIL Sendesymbol %0d mit %0d Abtastwerten (Folge ok=%0d) t_abs=%0d",
                                     sy_idx, sy_cnt, sy_ok, t_abs);
                            assert_report(1);
                            $fatal(1, "tb_ap16: Sendesymbol != 68 Abtastwerte");
                        end
                        n_onsym = n_onsym + 1;
                    end
                    if (sy_seen) sent[sy_idx] = 1'b0;
                    sy_seen = 1'b1;
                    sy_idx  = tx_idx;
                    sy_on   = sent[tx_idx];
                    sy_cnt  = 1;
                    sy_ok   = (tx_smp == 7'd0);
                end else begin
                    sy_ok  = sy_ok && ({25'd0, tx_smp} == sy_cnt);
                    sy_cnt = sy_cnt + 1;
                end
                if (tx_jump && sy_on && !skip_jump_chk) begin
                    $display("HNAP_TB_RESULT ap16 FAIL Sprung der Sendezeitbasis in ein Sendesymbol t_abs=%0d", t_abs);
                    assert_report(2);
                    $fatal(1, "tb_ap16: Sprung im Sendesymbol");
                end
            end
            if (ph == 3) begin
                // ptt_auto und ptt_o haben den Abtastwert uebernommen
                cap_v <= 1'b1;
                wa <= {lt_tbtx, lt_tbrx};
                wb <= {lt_t, lt_txf};
                wc <= {lt_rxf, lt_ptp, lt_ltp, tx_idle, ptt_o, epoch_valid, lt_ev};
                wd <= {lt_ptf, lt_ltf, 26'd0, lt_fl[3:2], lt_fl[1], lt_fl[0], tx_pend, tb_valid};
                if ((n_tb >= pa_n0 && n_tb < pa_n1) || (pa_n1 == 0 && n_tb == nsamp - 1)) begin
                    pa_v <= 1'b1;
                    wpa  <= (pa_n1 == 0) ? 20'd0 : {2'b00, ptt_state, lt_txidx, lt_txsmp};
                end
            end
            if (ph == 4 && out_file != 0)
                $fwrite(fd_out, "%h %h %h %h %h\n", wa, wb, wc, wd, pa_v ? wpa : 20'hfffff);
            if (ph >= 4 && ph < 20) begin
                pw = prog[pp];
                if (pp < nprog && pw[87:56] == n_tb[31:0]) begin
                    do_op(pw[55:48], pw[47:0]);
                    pp = pp + 1;
                end
            end
            if (ph == 20) begin
                pw = prog[pp];
                if (pp < nprog && pw[87:56] <= n_tb[31:0]) begin
                    $display("HNAP_TB_RESULT ap16 FAIL zu viele Befehle zum Abtastwert %0d", n_tb);
                    $fatal(1, "tb_ap16: Programm");
                end
            end
            if (ph == 24 && pt_ev) begin
                la_stb       <= 1'b1;
                la_on        <= plan_en && plan[pt_idx] && type_tx;
                la_ulctrl    <= (st_type == 4'd8);
                sent[pt_idx] = plan_en && plan[pt_idx] && type_tx;
            end
            if (ph == 40) begin
                ph   = 0;
                n_tb = n_tb + 1;
                if (n_tb == nsamp) begin
                    cmp_done <= 1'b1;
                    ended    <= 1'b1;
                end
            end
        end
    end

    initial begin
        if (!$value$plusargs("prog=%s", prog_file)) $fatal(1, "tb_ap16: +prog fehlt");
        if (!$value$plusargs("plan=%s", plan_file)) $fatal(1, "tb_ap16: +plan fehlt");
        if (!$value$plusargs("nsamp=%d", nsamp)) $fatal(1, "tb_ap16: +nsamp fehlt");
        if (!$value$plusargs("nprog=%d", nprog)) $fatal(1, "tb_ap16: +nprog fehlt");
        if (nprog < 1 || nprog > 1023) $fatal(1, "tb_ap16: nprog ausserhalb 1..1023");
        if (!$value$plusargs("pa_n0=%d", pa_n0)) pa_n0 = 0;
        if (!$value$plusargs("pa_n1=%d", pa_n1)) pa_n1 = 0;
        if (!$value$plusargs("force_idle=%d", force_idle_i)) force_idle_i = 0;
        if (!$value$plusargs("out_file=%s", out_file)) out_file = 0;
        if (!$value$plusargs("tb_rpt=%s", rpt_file)) rpt_file = 0;
        if (!$value$plusargs("assert_rpt=%s", as_file)) as_file = 0;
        if (nsamp < 1 || nsamp > DEPTH) $fatal(1, "tb_ap16: nsamp ausserhalb 1..%0d", DEPTH);
        force_idle = (force_idle_i != 0);
        if (!$value$plusargs("skip_jump_chk=%d", skip_i)) skip_i = 0;
        skip_jump_chk = (skip_i != 0);
        for (i = 0; i < 1024; i = i + 1) begin
            prog[i] = 88'd0;
            sent[i] = 1'b0;
        end
        $readmemh(prog_file, prog, 0, nprog - 1);
        $readmemh(plan_file, plan);
        n_tb = 0; ph = 0; pp = 0; pause_cnt = 0; ended = 1'b0; started = 1'b0;
        err_sticky = 1'b0; pt_ev = 1'b0;
        sy_seen = 1'b0; sy_on = 1'b0; sy_ok = 1'b0; sy_idx = 10'd0; sy_cnt = 0; n_onsym = 0;
        gap0 = 0; gap1 = 0; gap2 = 0; max_gap = 0; ep_cnt = 0; max_ep = 0; stb_cnt = 0; stb_lat = 0;
        n_restart = 0; n_err = 0; n_txj = 0; n_txb = 0; n_rxj = 0; n_lost = 0;
        ep_run = 1'b0; ep_seen3 = 1'b0; g0v = 1'b0; g1v = 1'b0; g2v = 1'b0; lost_q = 1'b0; stb_run_m = 1'b0;
        if (out_file != 0) begin
            fd_out = $fopen(out_file, "w");
            if (fd_out == 0) $fatal(1, "tb_ap16: out_file nicht schreibbar");
        end
        repeat (4) @(posedge clk);
        #1 rst = 1'b0;
        wait (fin_a && fin_b && fin_c && fin_d && fin_pa);
        @(posedge clk);
        if (out_file != 0) $fclose(fd_out);
        if (pp != nprog) begin
            $display("HNAP_TB_RESULT ap16 FAIL Programm nicht vollstaendig ausgefuehrt (%0d)", pp);
            $fatal(1, "tb_ap16: Programm");
        end
        if (rpt_file != 0) begin
            fd_rpt = $fopen(rpt_file, "w");
            if (fd_rpt == 0) $fatal(1, "tb_ap16: tb_rpt nicht schreibbar");
            $fwrite(fd_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", n_tb, n_onsym, max_gap, max_ep, stb_lat,
                    n_restart, n_err, n_txj, n_txb, n_rxj, n_lost);
            $fclose(fd_rpt);
        end
        $display("HNAP_TB_RESULT ap16 PASS abtastwerte=%0d sendesymbole=%0d max_umlauf=%0d max_epoche=%0d latenz=%0d",
                 n_tb, n_onsym, max_gap, max_ep, stb_lat);
        $finish;
    end

    // Watchdog: 391 Takte je Abtastwert, dazu Pausen; grosszuegig das Dreifache
    initial begin
        #(3.0 * DEPTH * 391 * 10);
        $display("HNAP_TB_RESULT ap16 FAIL Watchdog");
        $fatal(1, "tb_ap16: Watchdog");
    end

    wire unused_ok = &{1'b0, smp_cnt, stb_mode, st_valid, st_ent, st_slot, st_pilot, st_pn, st_first, st_last,
                       st_rx_valid, st_rx_ent, st_rx_type, st_rx_slot, st_rx_pilot, st_rx_pn, st_rx_first,
                       st_rx_last, st_ack, st_rdata, ptt_auto,
                       tx_smp, rx_sf, rx_sym, rx_smp, lt_sf, cfg_upd, tx_sym, lt_sym, lt_smp, pt_smp,
                       sched[15:12], sched[7:6]};
endmodule

`default_nettype wire
