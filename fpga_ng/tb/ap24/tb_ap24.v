// tb_ap24.v - Testbench AP-24: hnap_sync mit hnap_rx_ringbuf, hnap_rx_load, hnap_fft64 und hnap_cordic
// direkt an den Client-Ports (ARCH §6.8 N3/N4). Echtzeitbetrieb: der Abtasttakt laeuft frei
// (hnap_tb_strobe, 128 Takte fest bzw. 390/391 im Wechsel), das Modul rechnet retrospektiv aus dem Ring.
//
//   +stim=<datei>   Stimulus (Format: ap24_gen.py)
//   +out=<datei>    Ereignisse des DUT, zeilengleich zur Erwartungsdatei des Models (E/A/X-Zeilen)
//   +stat=<datei>   KEY=VALUE: Zaehler und gemessene Taktzahlen (Budget-Assertions)
//   +hnap_strobe_mode=<0|1>
//   +pi=1           Fehlerinjektion: das Ergebnis des ersten CORDIC-Laufs jeder S0b-Auswertung (tau')
//                   bekommt die Phase -2^17 (Gegenstueck: ap24_gen.py synctest --pi)
//   +ld_stall=N     Negativprobe der Budget-Assertion: der erste Lader-Auftrag wird N Takte zurueckgehalten
//
// Die Testbench bewertet die Ereignisse nicht selbst; verglichen wird ausserhalb per cmp gegen die
// Erwartungsdatei aus model/hnap_fxp. Budget- und Protokollverletzungen werden gezaehlt (stat) und
// beenden den Lauf am Ende mit $fatal (Exit-Code != 0):
//   JOB_NOT_OK   ein Fenster war beim Laden nicht mehr vollstaendig im Ring (res_ok = 0)
//   ACQ_LATE     Akquisition s erst gemeldet, nachdem Abtastwert s + 68 geschrieben war (das erste Symbol
//                nach der Akquisition endet bei s + 68, ARCH §5.4)
//   FFT_OVF, PROTO_ERR (Lader und CORDIC gleichzeitig, falscher Modus/Kennung, acq ohne Ereignis,
//                Auswertung waehrend des Auslesens des S1-Fensters, Auftrag ohne geschriebenen Abtastwert)
`timescale 1ns/1ps
`default_nettype none
/* verilator lint_off UNUSEDSIGNAL */

module tb_ap24;
    parameter S0_FILE = "s0_sign.hex";
    parameter S1_FILE = "s1_sign.hex";
    parameter W_FILE  = "s0_weight.hex";
    parameter SIN_FILE = "sin1024.hex";
    parameter TW_FILE = "twiddle64.hex";
    localparam [3:0] COR_TAG = 4'd5;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg         rst_stb = 1'b1;
    reg         rst     = 1'b1;
    wire        smp_stb;
    wire [31:0] smp_cnt;
    wire [31:0] mode_o;

    hnap_tb_strobe #(.MODE(0), .CPS_FIXED(128)) u_stb (
        .clk(clk), .rst(rst_stb), .run(1'b1), .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(mode_o)
    );

    // ---------------------------------------------------------------- Ringpuffer
    reg               wr = 1'b0;                 // Abtasttakt (tb_stb) mit gueltigem Abtastwert
    reg [31:0]        t_abs = 32'd0;
    reg signed [15:0] in_i = 16'sd0, in_q = 16'sd0;
    wire [7:0]        rb_addr;
    wire signed [15:0] rb_i, rb_q;
    wire [31:0]       rb_t_wr;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(wr), .t_abs(t_abs), .in_i(in_i), .in_q(in_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    // ---------------------------------------------------------------- Steuerung
    reg               start = 1'b0, stop = 1'b0;
    reg [31:0]        start_n = 32'd0, lim_n = 32'd0;
    reg               lim_en = 1'b0, cfo_filt_en = 1'b0;
    reg [31:0]        cfo_prev = 32'd0;
    reg [20:0]        thr_det = 21'd1468006, thr_sync = 21'd1258291;

    // ---------------------------------------------------------------- Lader + FFT
    wire        ld_valid, ld_ready, ld_fft, ld_norm, ld_mix_en, ld_from_en;
    wire [31:0] ld_end, ld_mix_from, ld_nref, ld_theta, ld_dtheta;
    wire        ld_done, ld_ok, ld_busy;
    wire [37:0] ld_energy;
    wire [3:0]  ld_exp;
    wire [31:0] ld_theta_next;
    wire        lo_fft_valid, lo_raw_valid, lo_start;
    wire [5:0]  lo_idx;
    wire signed [23:0] lo_re, lo_im;
    wire        fft_busy, fft_valid, fft_done, fft_ovf;
    wire [5:0]  fft_idx;
    wire signed [23:0] fft_re, fft_im;

    integer ld_stall, stall_cnt;
    reg     stall_on = 1'b0, stall_done = 1'b0;
    wire    ld_valid_g = ld_valid & ~stall_on;
    wire    ld_ready_g = ld_ready & ~stall_on;

    hnap_rx_load #(.TW(32), .DW(24), .ROM_FILE(SIN_FILE)) u_ld (
        .clk(clk), .rst(rst),
        .job_valid(ld_valid_g), .job_ready(ld_ready), .job_end(ld_end), .job_fft(ld_fft), .job_norm(ld_norm),
        .job_mix_en(ld_mix_en), .job_from_en(ld_from_en), .job_mix_from(ld_mix_from), .job_nref(ld_nref),
        .job_theta(ld_theta), .job_dtheta(ld_dtheta),
        .rb_addr(rb_addr), .rb_i(rb_i), .rb_q(rb_q), .rb_t_wr(rb_t_wr),
        .fft_busy(fft_busy), .out_fft_valid(lo_fft_valid), .out_raw_valid(lo_raw_valid), .out_idx(lo_idx),
        .out_re(lo_re), .out_im(lo_im), .fft_start(lo_start),
        .busy(ld_busy), .done(ld_done), .res_energy(ld_energy), .res_exp(ld_exp), .res_ok(ld_ok),
        .res_theta_next(ld_theta_next)
    );

    hnap_fft64 #(.DW(24), .INVERSE(0), .TWF(16), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst), .in_valid(lo_fft_valid), .in_idx(lo_idx), .in_re(lo_re), .in_im(lo_im),
        .start(lo_start), .busy(fft_busy), .out_valid(fft_valid), .out_idx(fft_idx), .out_re(fft_re),
        .out_im(fft_im), .done(fft_done), .ovf(fft_ovf)
    );

    // ---------------------------------------------------------------- CORDIC (+ Fehlerinjektion fuer +pi)
    wire        cd_valid, cd_ready, cd_mode, cr_valid, cr_ready, cr_zero, cr_mode;
    wire signed [23:0] cd_x, cd_y;
    wire signed [17:0] cd_angle, cr_phase;
    wire [3:0]  cd_tag, cr_tag;
    wire [27:0] cr_mag_m;
    wire [4:0]  cr_exp;
    wire [24:0] cr_mag;
    wire signed [24:0] cr_xr, cr_yr;

    hnap_cordic #(.TAGW(4)) u_cd (
        .clk(clk), .rst(rst), .in_valid(cd_valid), .in_ready(cd_ready), .in_mode(cd_mode), .in_x(cd_x),
        .in_y(cd_y), .in_angle(cd_angle), .in_tag(cd_tag), .out_valid(cr_valid), .out_ready(cr_ready),
        .out_mode(cr_mode), .out_tag(cr_tag), .out_phase(cr_phase), .out_mag(cr_mag), .out_mag_m(cr_mag_m),
        .out_exp(cr_exp), .out_zero(cr_zero), .out_xr(cr_xr), .out_yr(cr_yr)
    );

    integer pi_mode;
    integer s0b_cnt = 0;                            // CORDIC-Ergebnisse in der laufenden S0b-Auswertung
    wire [2:0] state;
    wire       busy;
    wire       pi_force = (pi_mode != 0) && (state == 3'd2) && (s0b_cnt == 0);
    wire signed [17:0] cr_phase_dut = pi_force ? -18'sd131072 : cr_phase;
    // Zaehler mit der Uebernahmeflanke: das DUT liest in derselben Flanke noch den alten Stand
    always @(posedge clk) begin
        if (rst || !busy)
            s0b_cnt <= 0;
        else if (cr_valid && cr_ready && state == 3'd2)
            s0b_cnt <= s0b_cnt + 1;
    end

    // ---------------------------------------------------------------- DUT
    wire        acq, active, win_err, ev_valid, ev_acq, ev_reset;
    wire [31:0] acq_n, cfo, cfo_coarse, acq_theta, ev_n, ev_dtheta;
    wire [37:0] rssi_e, ev_energy;
    wire [3:0]  acq_exp, ev_e;
    wire [2:0]  ev_kind;
    wire [4:0]  tries, ev_try;
    wire signed [22:0] ev_mr, ev_mi;
    wire signed [6:0]  ev_x;
    wire signed [17:0] ev_phase, ev_phase_cfo;
    wire signed [5:0]  ev_dtau;
    wire [6:0]  ev_timer;
    reg  [5:0]  x_rd_addr = 6'd0;
    wire signed [23:0] x_rd_re, x_rd_im;

    hnap_sync #(.TAGW(4), .COR_TAG(COR_TAG), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .W_FILE(W_FILE)) dut (
        .clk(clk), .rst(rst),
        .start(start), .start_n(start_n), .lim_en(lim_en), .lim_n(lim_n), .cfo_filt_en(cfo_filt_en),
        .cfo_prev(cfo_prev), .stop(stop), .thr_det(thr_det), .thr_sync(thr_sync),
        .rb_t_wr(rb_t_wr),
        .ld_job_valid(ld_valid), .ld_job_ready(ld_ready_g), .ld_job_end(ld_end), .ld_job_fft(ld_fft),
        .ld_job_norm(ld_norm), .ld_job_mix_en(ld_mix_en), .ld_job_from_en(ld_from_en),
        .ld_job_mix_from(ld_mix_from), .ld_job_nref(ld_nref), .ld_job_theta(ld_theta), .ld_job_dtheta(ld_dtheta),
        .ld_done(ld_done), .ld_res_energy(ld_energy), .ld_res_exp(ld_exp), .ld_res_ok(ld_ok),
        .ld_res_theta_next(ld_theta_next),
        .ld_raw_valid(lo_raw_valid), .ld_out_idx(lo_idx), .ld_out_re(lo_re), .ld_out_im(lo_im),
        .fft_out_valid(fft_valid), .fft_out_idx(fft_idx), .fft_out_re(fft_re), .fft_out_im(fft_im),
        .fft_done(fft_done),
        .cor_in_valid(cd_valid), .cor_in_ready(cd_ready), .cor_in_mode(cd_mode), .cor_in_x(cd_x),
        .cor_in_y(cd_y), .cor_in_angle(cd_angle), .cor_in_tag(cd_tag),
        .cor_out_valid(cr_valid), .cor_out_ready(cr_ready), .cor_out_phase(cr_phase_dut),
        .cor_out_mag_m(cr_mag_m), .cor_out_exp(cr_exp), .cor_out_zero(cr_zero),
        .acq(acq), .acq_n(acq_n), .cfo(cfo), .cfo_coarse(cfo_coarse), .rssi_e(rssi_e),
        .acq_theta(acq_theta), .acq_exp(acq_exp),
        .x_rd_addr(x_rd_addr), .x_rd_re(x_rd_re), .x_rd_im(x_rd_im),
        .state(state), .tries(tries), .active(active), .busy(busy), .win_err(win_err),
        .ev_valid(ev_valid), .ev_kind(ev_kind), .ev_n(ev_n), .ev_mr(ev_mr), .ev_mi(ev_mi), .ev_x(ev_x),
        .ev_phase(ev_phase), .ev_e(ev_e), .ev_energy(ev_energy), .ev_acq(ev_acq), .ev_reset(ev_reset),
        .ev_try(ev_try), .ev_dtau(ev_dtau), .ev_timer(ev_timer), .ev_phase_cfo(ev_phase_cfo),
        .ev_dtheta(ev_dtheta)
    );

    // ---------------------------------------------------------------- Messung
    reg [63:0] cyc = 64'd0;
    always @(posedge clk) cyc <= cyc + 64'd1;

    reg [63:0] wr_time [0:255];             // Takt, in dem der Abtastwert geschrieben wurde
    integer fd_s, fd_o, fd_t;
    integer n_ev, n_acq, n_job, n_job_bad, n_winerr, n_ovf, n_proto, n_acq_late, n_raw;
    integer max_job_wait, xr_k, k;
    integer lag, dclk, dur;
    integer max_lag [0:4];
    integer max_dclk [0:4];
    integer max_dur [0:4];
    integer min_dur [0:4];
    integer cnt_kind [0:4];
    integer max_acq_lag, max_acq_dclk;
    reg [63:0] job_t, busy_t, t64;
    reg        job_pend, busy_d, xr_busy;

    always @(negedge clk) begin
        if (rst) begin
            job_pend = 1'b0;
            busy_d   = 1'b0;
            xr_busy  = 1'b0;
        end else begin
            // Negativprobe: ersten Auftrag zurueckhalten
            if (ld_stall > 0 && ld_valid && !stall_done && !stall_on) begin
                stall_on  = 1'b1;
                stall_cnt = ld_stall;
            end
            if (stall_on) begin
                stall_cnt = stall_cnt - 1;
                if (stall_cnt <= 0) begin
                    stall_on   = 1'b0;
                    stall_done = 1'b1;
                end
            end
            // Auftraege an den Lader
            if (ld_valid && !job_pend) begin
                job_pend = 1'b1;
                job_t    = cyc;
            end
            if (ld_valid_g && ld_ready) begin
                job_pend = 1'b0;
                n_job = n_job + 1;
                if (!ld_fft) n_raw = n_raw + 1;
                t64 = cyc - job_t;
                if ($signed(t64[31:0]) > max_job_wait) max_job_wait = t64[31:0];
                // Auftrag nur fuer einen geschriebenen Abtastwert (Endindex <= t_wr - 1)
                if ($signed(rb_t_wr - 32'd1 - ld_end) < 0 || rb_t_wr == 32'd0) n_proto = n_proto + 1;
            end
            if (ld_done && !ld_ok) n_job_bad = n_job_bad + 1;
            if (win_err) n_winerr = n_winerr + 1;
            if (fft_done && fft_ovf) n_ovf = n_ovf + 1;
            // Protokoll der Client-Ports
            if (cd_valid && ld_valid) n_proto = n_proto + 1;
            if (cd_valid && (cd_mode !== 1'b0 || cd_angle !== 18'sd0 || cd_tag !== COR_TAG)) n_proto = n_proto + 1;
            if (cr_valid && cr_ready && (cr_mode !== 1'b0 || cr_tag !== COR_TAG)) n_proto = n_proto + 1;
            // Dauer je Auswertung: Beginn (busy steigt) bis Ereignis
            if (busy && !busy_d) busy_t = cyc;
            busy_d = busy;
            if (ev_valid) begin
                n_ev = n_ev + 1;
                $fwrite(fd_o, "E %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
                        ev_kind, ev_n, ev_mr, ev_mi, ev_x, ev_phase, ev_e, ev_energy, ev_acq, ev_reset,
                        ev_try, ev_dtau, ev_timer, ev_phase_cfo, $signed(ev_dtheta), state);
                k    = (ev_kind <= 3'd1) ? 0 : {29'd0, ev_kind} - 32'd1;  // 0 seek/detect, 1 s0a, 2 s0b, 3 s1
                cnt_kind[k] = cnt_kind[k] + 1;
                lag  = rb_t_wr - 32'd1 - ev_n;
                t64  = cyc - busy_t;
                dur  = t64[31:0];
                if (lag > max_lag[k]) max_lag[k] = lag;
                if (dur > max_dur[k]) max_dur[k] = dur;
                if (dur < min_dur[k]) min_dur[k] = dur;
                if (lag >= 0 && lag < 256) begin
                    t64  = cyc - wr_time[ev_n[7:0]];
                    dclk = t64[31:0];
                    if (dclk > max_dclk[k]) max_dclk[k] = dclk;
                end
            end
            if (acq) begin
                n_acq = n_acq + 1;
                $fwrite(fd_o, "A %0d %0d %0d %0d %0d %0d\n", acq_n, $signed(cfo), $signed(cfo_coarse), rssi_e,
                        acq_theta, acq_exp);
                if (!ev_valid || !ev_acq || ev_n !== acq_n) n_proto = n_proto + 1;
                lag = rb_t_wr - 32'd1 - acq_n;
                if (lag > max_acq_lag) max_acq_lag = lag;
                if (lag < 0 || lag > 67) n_acq_late = n_acq_late + 1;
                if (lag >= 0 && lag < 256) begin
                    t64  = cyc - wr_time[acq_n[7:0]];
                    dclk = t64[31:0];
                    if (dclk > max_acq_dclk) max_acq_dclk = dclk;
                end
            end
            // S1-Fenster der Akquisition ueber den Leseport (Latenz 1 Takt)
            if (xr_busy) begin
                $fwrite(fd_o, "X %0d %0d %0d\n", xr_k, x_rd_re, x_rd_im);
                if (busy || active) n_proto = n_proto + 1;
                if (xr_k == 63) begin
                    xr_busy = 1'b0;
                end else begin
                    xr_k = xr_k + 1;
                    x_rd_addr = xr_k[5:0];
                end
            end
            if (acq) begin
                xr_busy   = 1'b1;
                xr_k      = 0;
                x_rd_addr = 6'd0;
            end
        end
    end

    // ---------------------------------------------------------------- Stimulus
    reg [1023:0] stim_fn, out_fn, stat_fn;
    integer rc, op, a, b, c, d, e, idle, n_smp, n_rst, n_start, i;

    initial begin
        n_ev = 0; n_acq = 0; n_job = 0; n_job_bad = 0; n_winerr = 0; n_ovf = 0; n_proto = 0; n_acq_late = 0;
        n_raw = 0; max_job_wait = 0; max_acq_lag = 0; max_acq_dclk = 0;
        n_smp = 0; n_rst = 0; n_start = 0; xr_k = 0;
        job_t = 64'd0; busy_t = 64'd0;
        for (i = 0; i < 5; i = i + 1) begin
            max_lag[i] = 0; max_dclk[i] = 0; max_dur[i] = 0; min_dur[i] = 1000000000; cnt_kind[i] = 0;
        end
        for (i = 0; i < 256; i = i + 1) wr_time[i] = 64'd0;
        if (!$value$plusargs("pi=%d", pi_mode)) pi_mode = 0;
        if (!$value$plusargs("ld_stall=%d", ld_stall)) ld_stall = 0;
        stall_cnt = 0;
        if (!$value$plusargs("stim=%s", stim_fn)) $fatal(1, "tb_ap24: +stim fehlt");
        if (!$value$plusargs("out=%s", out_fn))   $fatal(1, "tb_ap24: +out fehlt");
        if (!$value$plusargs("stat=%s", stat_fn)) $fatal(1, "tb_ap24: +stat fehlt");
        fd_s = $fopen(stim_fn, "r");
        fd_o = $fopen(out_fn, "w");
        if (fd_s == 0 || fd_o == 0) $fatal(1, "tb_ap24: Datei nicht zu oeffnen");
        repeat (8) @(negedge clk);
        rst_stb = 1'b0;
        rst     = 1'b0;
        rc = 6;
        while (rc == 6) begin
            rc = $fscanf(fd_s, "%d %d %d %d %d %d\n", op, a, b, c, d, e);
            if (rc == 6) begin
                case (op)
                0: begin                                        // Abtastwert zum naechsten Abtasttakt
                    @(posedge smp_stb);
                    @(negedge clk);
                    wr    = 1'b1;
                    in_i  = a[15:0];
                    in_q  = b[15:0];
                    wr_time[t_abs[7:0]] = cyc + 64'd1;
                    @(negedge clk);
                    wr    = 1'b0;
                    t_abs = t_abs + 32'd1;
                    n_smp = n_smp + 1;
                end
                1: begin
                    while (xr_busy) @(negedge clk);
                    start = 1'b1;  start_n = a;  lim_en = b[0];  lim_n = c;  cfo_filt_en = d[0];  cfo_prev = e;
                    n_start = n_start + 1;
                    @(negedge clk);
                    start = 1'b0;
                end
                2: begin
                    thr_det = a[20:0];  thr_sync = b[20:0];
                end
                3: begin
                    while (xr_busy) @(negedge clk);
                    rst = 1'b1;
                    repeat (4) @(negedge clk);
                    rst   = 1'b0;
                    t_abs = a;
                    n_rst = n_rst + 1;
                    @(negedge clk);
                end
                4: begin
                    while (xr_busy) @(negedge clk);
                    stop = 1'b1;
                    @(negedge clk);
                    stop = 1'b0;
                end
                5: begin
                    idle = 0;
                    while (idle < 8) begin
                        @(negedge clk);
                        if (busy || xr_busy) idle = 0; else idle = idle + 1;
                    end
                end
                default: $fatal(1, "tb_ap24: unbekannter Befehl %0d", op);
                endcase
            end
        end
        repeat (4) @(negedge clk);
        $fclose(fd_o);
        fd_t = $fopen(stat_fn, "w");
        $fwrite(fd_t, "MODE=%0d\nSAMPLES=%0d\nRESETS=%0d\nSTARTS=%0d\nEVENTS=%0d\nACQ=%0d\nJOBS=%0d\nJOBS_RAW=%0d\n",
                mode_o, n_smp, n_rst, n_start, n_ev, n_acq, n_job, n_raw);
        $fwrite(fd_t, "JOB_NOT_OK=%0d\nWIN_ERR=%0d\nFFT_OVF=%0d\nPROTO_ERR=%0d\nACQ_LATE=%0d\n",
                n_job_bad, n_winerr, n_ovf, n_proto, n_acq_late);
        $fwrite(fd_t, "MAX_JOB_WAIT=%0d\nMAX_ACQ_LAG_SMP=%0d\nMAX_ACQ_CLK=%0d\nCYCLES=%0d\n",
                max_job_wait, max_acq_lag, max_acq_dclk, cyc);
        for (i = 0; i < 4; i = i + 1)
            $fwrite(fd_t, "N_K%0d=%0d\nMAX_LAG_K%0d=%0d\nMAX_CLK_K%0d=%0d\nMAX_DUR_K%0d=%0d\nMIN_DUR_K%0d=%0d\n",
                    i, cnt_kind[i], i, max_lag[i], i, max_dclk[i], i, max_dur[i], i,
                    (cnt_kind[i] == 0) ? 0 : min_dur[i]);
        $fwrite(fd_t, "DONE=1\n");
        $fclose(fd_t);
        if (n_job_bad != 0 || n_ovf != 0 || n_proto != 0 || n_acq_late != 0 || n_winerr != 0)
            $fatal(1, "tb_ap24: Budget-/Protokollverletzung (JOB_NOT_OK=%0d FFT_OVF=%0d PROTO_ERR=%0d ACQ_LATE=%0d)",
                   n_job_bad, n_ovf, n_proto, n_acq_late);
        $finish;
    end
endmodule

`default_nettype wire
