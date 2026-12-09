// tb_ap19_load.v - Testbench hnap_rx_ringbuf + hnap_rx_load (+ hnap_nco) + hnap_fft64 (AP-19)
//
// Ebene B gegen model/hnap_fxp/ringbuf.py, nco.py, fft64.py (Satz "ext": rx_frontend.load_window).
// Dateien aus ap19_prep.py:
//   +smp_hex=   32 bit {i, q}, Abtastwert j hat t_abs = t0 + j        (+t0=<hex>)
//   +job_hex=   200 bit {flags, jw, end, nref, theta, dtheta, mix_from}
//   +ld_exp=    Sollwerte der Laderausgabe  56 bit {0, raw, idx, re[23:0], im[23:0]}
//   +fo_exp=    Sollwerte des FFT-Ausgangs  56 bit {00, idx, re[23:0], im[23:0]}
//   +rs_exp=    Sollwerte je Auftrag        80 bit {000, ok, exp, 00, energy[37:0], theta_next}
//   +out_pre=   Praefix der Ausgabedateien <p>.ld.hex, <p>.fo.hex, <p>.rs.hex (alle DUT-Worte)
//   +tb_rpt=    KEY=VALUE-Bericht (Taktzahlen)
// +gate=1  "angehalten": der Abtasttakt ruht, solange ein faelliger Auftrag wartet oder laeuft. Das ist
//          die Lesevorschrift des Models (Fenster wird nach dem Schreiben von t_wr - 1 gelesen, bevor
//          t_wr geschrieben wird); so sind auch Fenster am Rand der Gueltigkeit und ungueltige Fenster
//          eindeutig pruefbar. Der Kern-Vertrag erlaubt jede Pause zwischen zwei smp_stb >= CPS_MIN.
// +gate=0  "Echtzeit": der Abtasttakt laeuft frei; faellige Auftraege warten, bis der Lader frei ist
//          (retrospektive Verarbeitung, ARCH §5.4). Erwartet werden nur Fenster mit Reserve.
// Strobe-Raster ueber +hnap_strobe_mode=0|1 (128 fest bzw. 390/391).
// +rst_every=K (K > 0, nur mit +gate=1): bei jedem K-ten Auftrag ein Reset des Laders mitten im
//          Auftrag, abwechselnd 30 Takte (Kopierphase) und 200 Takte (Ausgabephase) nach der Annahme;
//          der Auftrag wird danach neu gestellt. Schon vor dem Reset ausgegebene Worte des Auftrags
//          sind verglichen; ihre Wiederholung wird uebersprungen, alle weiteren Worte, das Ergebnis und
//          der FFT-Ausgang werden verglichen. Der Ringpuffer und die FFT werden nicht zurueckgesetzt.
// Ein Auftrag ist faellig, sobald jw Abtastwerte geschrieben sind (jw = t_wr - t0).
// Ueberlauf der FFT (ovf) oder ein Auftrag, der nie faellig wird, beendet den Lauf mit $fatal.
`timescale 1ns/1ps
`default_nettype none

module tb_ap19_load;
    parameter NSMP     = 16;
    parameter NJOB     = 1;
    parameter NLD      = 64;
    parameter NFO      = 64;
    parameter ROM_FILE = "sin1024.hex";
    parameter TW_FILE  = "twiddle64.hex";
    localparam TW = 32;
    localparam DW = 24;

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst;
    reg rst_inj;
    wire rst_ld = rst | rst_inj;

    reg  [31:0]   smp_mem [0:NSMP];
    reg  [199:0]  job_mem [0:NJOB];
    reg  [8*1024-1:0] smp_file;
    reg  [8*1024-1:0] job_file;
    reg  [8*1024-1:0] out_pre;
    reg  [8*1024-1:0] rpt_file;
    reg  [31:0]   t0;
    integer       gate;
    integer       rst_every;
    integer       n_fire;
    integer       n_reset;
    integer       inj_at;
    integer       ld_job_cnt;               // im laufenden Auftrag ausgegebene Worte
    integer       skip_cnt;                 // nach einem Reset zu ueberspringende Wiederholungen
    reg           redo_r;                   // laufender Auftrag ist eine Wiederholung nach Reset
    integer       fd_ld;
    integer       fd_fo;
    integer       fd_rs;
    integer       fd_rpt;

    integer       written;                  // Zahl der geschriebenen Abtastwerte
    integer       job_idx;                  // naechster zu stellender Auftrag
    integer       n_done;
    integer       n_fft_done;
    integer       cyc;
    integer       t_job;
    integer       t_job_fft;
    integer       wait_fft;
    integer       t_last_stb;
    integer       job_clk_min;
    integer       job_clk_max;
    integer       tot_clk_max;              // Auftragsannahme bis FFT-done
    integer       fftw_max;                 // davon Warten auf die FFT (Zustand L_WAIT)
    integer       fftw;
    integer       qwait_max;                // Abtastwerte zwischen Faelligkeit und Annahme
    integer       cps_min;
    integer       cps_max;
    integer       n_stb_in_copy;            // smp_stb waehrend der Kopierphase
    integer       idle_cyc;
    reg           fft_act_r;
    reg           fin_r;

    wire [195:0]  jw_word  = job_mem[job_idx][195:0];
    wire [3:0]    j_flags  = jw_word[195:192];        // [199:196] unbenutzt
    wire [31:0]   j_jw     = jw_word[191:160];
    wire          job_due  = (job_idx < NJOB) && (j_jw <= written);
    wire          job_valid = job_due && !rst_ld;
    wire          job_ready;
    wire          job_fire = job_valid && job_ready;

    wire          ld_busy;
    wire          ld_done;
    wire          hold_w   = job_due || ld_busy || fft_act_r;
    wire          run_w    = !rst && (written < NSMP) && !((gate != 0) && hold_w);

    wire          smp_stb;
    wire [31:0]   stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(run_w), .smp_stb(smp_stb), .smp_cnt(), .mode_o(stb_mode));

    wire [31:0]   smp_w   = smp_mem[written];
    wire [TW-1:0] t_abs_w = t0 + written[31:0];

    wire [7:0]    rb_addr;
    wire signed [15:0] rb_i;
    wire signed [15:0] rb_q;
    wire [TW-1:0] rb_t_wr;

    hnap_rx_ringbuf #(.TW(TW)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(smp_stb), .t_abs(t_abs_w), .in_i(smp_w[31:16]), .in_q(smp_w[15:0]),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    wire          fft_busy;
    wire          out_fft_valid;
    wire          out_raw_valid;
    wire [5:0]    out_idx;
    wire signed [DW-1:0] out_re;
    wire signed [DW-1:0] out_im;
    wire          fft_start;
    wire [37:0]   res_energy;
    wire [3:0]    res_exp;
    wire          res_ok;
    wire [31:0]   res_theta_next;

    hnap_rx_load #(.TW(TW), .DW(DW), .ROM_FILE(ROM_FILE)) u_ld (
        .clk(clk), .rst(rst_ld),
        .job_valid(job_valid), .job_ready(job_ready),
        .job_end(jw_word[159:128]), .job_fft(j_flags[0]), .job_norm(j_flags[1]), .job_mix_en(j_flags[2]),
        .job_from_en(j_flags[3]), .job_mix_from(jw_word[31:0]), .job_nref(jw_word[127:96]),
        .job_theta(jw_word[95:64]), .job_dtheta(jw_word[63:32]),
        .rb_addr(rb_addr), .rb_i(rb_i), .rb_q(rb_q), .rb_t_wr(rb_t_wr),
        .fft_busy(fft_busy), .out_fft_valid(out_fft_valid), .out_raw_valid(out_raw_valid),
        .out_idx(out_idx), .out_re(out_re), .out_im(out_im), .fft_start(fft_start),
        .busy(ld_busy), .done(ld_done), .res_energy(res_energy), .res_exp(res_exp), .res_ok(res_ok),
        .res_theta_next(res_theta_next)
    );

    wire          fo_valid;
    wire [5:0]    fo_idx;
    wire signed [DW-1:0] fo_re;
    wire signed [DW-1:0] fo_im;
    wire          fft_done;
    wire          fft_ovf;

    hnap_fft64 #(.DW(DW), .INVERSE(0), .TWF(16), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst), .in_valid(out_fft_valid), .in_idx(out_idx), .in_re(out_re), .in_im(out_im),
        .start(fft_start), .busy(fft_busy), .out_valid(fo_valid), .out_idx(fo_idx), .out_re(fo_re),
        .out_im(fo_im), .done(fft_done), .ovf(fft_ovf)
    );

    wire          ld_any   = (out_fft_valid | out_raw_valid) && !rst_ld;
    wire          ld_valid = ld_any && (skip_cnt == 0);
    wire [55:0]   ld_word  = {1'b0, out_raw_valid, out_idx, out_re, out_im};
    wire [55:0]   fo_word  = {2'b00, fo_idx, fo_re, fo_im};
    wire [79:0]   rs_word  = {3'b000, res_ok, res_exp, 2'b00, res_energy, res_theta_next};
    wire          ld_fin;
    wire          fo_fin;
    wire          rs_fin;

    hnap_tb_cmp #(.NAME("ld"), .WIDTH(56), .DEPTH(NLD), .NFIELD(1), .TOL(0), .SIGNED(0)) u_cmp_ld (
        .clk(clk), .rst(rst), .valid(ld_valid), .data(ld_word), .done(fin_r),
        .finished(ld_fin), .n_cmp(), .n_err()
    );
    hnap_tb_cmp #(.NAME("fo"), .WIDTH(56), .DEPTH(NFO), .NFIELD(1), .TOL(0), .SIGNED(0)) u_cmp_fo (
        .clk(clk), .rst(rst), .valid(fo_valid), .data(fo_word), .done(fin_r),
        .finished(fo_fin), .n_cmp(), .n_err()
    );
    hnap_tb_cmp #(.NAME("rs"), .WIDTH(80), .DEPTH(NJOB), .NFIELD(2), .TOL(0), .SIGNED(0)) u_cmp_rs (
        .clk(clk), .rst(rst), .valid(ld_done), .data(rs_word), .done(fin_r),
        .finished(rs_fin), .n_cmp(), .n_err()
    );

    initial begin
        if (!$value$plusargs("smp_hex=%s", smp_file))
            $fatal(1, "tb_ap19_load: +smp_hex= fehlt");
        if (!$value$plusargs("job_hex=%s", job_file))
            $fatal(1, "tb_ap19_load: +job_hex= fehlt");
        if (!$value$plusargs("out_pre=%s", out_pre))
            $fatal(1, "tb_ap19_load: +out_pre= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap19_load: +tb_rpt= fehlt");
        if (!$value$plusargs("t0=%h", t0))
            $fatal(1, "tb_ap19_load: +t0= fehlt");
        if (!$value$plusargs("gate=%d", gate))
            gate = 1;
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        if (rst_every != 0 && gate == 0)
            $fatal(1, "tb_ap19_load: +rst_every nur mit +gate=1");
        $readmemh(smp_file, smp_mem);
        $readmemh(job_file, job_mem);
        if ((^smp_mem[NSMP-1]) === 1'bx || (^smp_mem[NSMP]) !== 1'bx)
            $fatal(1, "tb_ap19_load: Abtastwertdatei hat nicht NSMP=%0d Worte", NSMP);
        if ((^job_mem[NJOB-1]) === 1'bx || (^job_mem[NJOB]) !== 1'bx)
            $fatal(1, "tb_ap19_load: Auftragsdatei hat nicht NJOB=%0d Worte", NJOB);
        fd_ld = $fopen({out_pre, ".ld.hex"}, "w");
        fd_fo = $fopen({out_pre, ".fo.hex"}, "w");
        fd_rs = $fopen({out_pre, ".rs.hex"}, "w");
        if (fd_ld == 0 || fd_fo == 0 || fd_rs == 0)
            $fatal(1, "tb_ap19_load: Ausgabedateien nicht schreibbar");
        rst           = 1'b1;
        rst_inj       = 1'b0;
        n_fire        = 0;
        n_reset       = 0;
        inj_at        = -1;
        ld_job_cnt    = 0;
        skip_cnt      = 0;
        redo_r        = 1'b0;
        t_job_fft     = 0;
        wait_fft      = 0;
        written       = 0;
        job_idx       = 0;
        n_done        = 0;
        n_fft_done    = 0;
        cyc           = 0;
        t_job         = 0;
        t_last_stb    = -1;
        job_clk_min   = 1000000;
        job_clk_max   = 0;
        tot_clk_max   = 0;
        fftw_max      = 0;
        fftw          = 0;
        qwait_max     = 0;
        cps_min       = 1000000;
        cps_max       = 0;
        n_stb_in_copy = 0;
        idle_cyc      = 0;
        fft_act_r     = 1'b0;
        fin_r         = 1'b0;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst = 1'b0;
    end

    always @(posedge clk) begin
        cyc <= cyc + 1;
        if (!rst) begin
            if (smp_stb) begin
                if (t_last_stb >= 0 && gate == 0) begin
                    if (cyc - t_last_stb < cps_min) cps_min = cyc - t_last_stb;
                    if (cyc - t_last_stb > cps_max) cps_max = cyc - t_last_stb;
                end
                t_last_stb = cyc;
                written <= written + 1;
                if (u_ld.st_r == 3'd1)
                    n_stb_in_copy = n_stb_in_copy + 1;
            end
            rst_inj <= 1'b0;
            if (ld_any) begin
                if (skip_cnt != 0)
                    skip_cnt = skip_cnt - 1;
                else
                    $fwrite(fd_ld, "%h\n", ld_word);
                ld_job_cnt = ld_job_cnt + 1;
            end
            if (fo_valid)
                $fwrite(fd_fo, "%h\n", fo_word);
            if (u_ld.st_r == 3'd2)
                fftw = fftw + 1;
            if (fft_start) begin
                fft_act_r <= 1'b1;
                t_job_fft = cyc - t_job - (fftw - 1);      // Annahme bis start, ohne Warten auf die FFT
            end
            if (ld_done) begin
                $fwrite(fd_rs, "%h\n", rs_word);
                n_done = n_done + 1;
                // Annahmetakt bis done-Takt, ohne die Wartetakte auf die FFT (einer ist immer dabei)
                if (!redo_r) begin
                    if (cyc - t_job - (fftw - 1) < job_clk_min) job_clk_min = cyc - t_job - (fftw - 1);
                    if (cyc - t_job - (fftw - 1) > job_clk_max) job_clk_max = cyc - t_job - (fftw - 1);
                end
                if (fftw - 1 > fftw_max) fftw_max = fftw - 1;
            end
            if (fft_done) begin
                fft_act_r  <= 1'b0;
                n_fft_done = n_fft_done + 1;
                // Annahme bis FFT-done ohne Wartezeit = (Annahme bis start) + (start bis done)
                if (!redo_r && t_job_fft + (cyc - wait_fft) > tot_clk_max) tot_clk_max = t_job_fft + (cyc - wait_fft);
                if (fft_ovf) begin
                    $display("HNAP_TB_RESULT tb_ap19_load FAIL FFT-Ueberlauf bei Auftrag %0d", n_done);
                    $fatal(1, "tb_ap19_load: FFT-Ueberlauf");
                end
            end
            if (fft_start)
                wait_fft = cyc;                             // Takt des start
            if (job_fire) begin
                t_job = cyc;
                fftw  = 0;
                ld_job_cnt = 0;
                if (written - j_jw > qwait_max) qwait_max = written - j_jw;
                job_idx <= job_idx + 1;
                redo_r  <= (inj_at == -2);
                if (inj_at == -2) begin
                    inj_at = -1;                            // Wiederholung: kein weiterer Reset
                end else begin
                    inj_at = -1;
                    n_fire = n_fire + 1;
                    if (rst_every > 0 && (n_fire % rst_every) == 0)
                        inj_at = cyc + (((n_fire / rst_every) % 2 == 0) ? 30 : 200);
                end
            end
            if (inj_at >= 0 && cyc == inj_at) begin
                if (ld_busy && !fft_act_r) begin
                    rst_inj  <= 1'b1;
                    job_idx  <= job_idx - 1;
                    skip_cnt = ld_job_cnt;
                    n_reset  = n_reset + 1;
                    inj_at   = -2;                          // naechste Annahme ist die Wiederholung
                end else
                    inj_at = -1;
            end

            // Ende: alle Auftraege gestellt und abgearbeitet
            fin_r <= (job_idx == NJOB) && !ld_busy && !fft_act_r && !fft_start && !fin_r
                     && !(ld_fin && fo_fin && rs_fin);
            if (ld_fin && fo_fin && rs_fin) begin
                $fclose(fd_ld);
                $fclose(fd_fo);
                $fclose(fd_rs);
                fd_rpt = $fopen(rpt_file, "w");
                $fwrite(fd_rpt, "N_JOB=%0d\nN_FFT=%0d\nJOB_CLK_MIN=%0d\nJOB_CLK_MAX=%0d\nTOT_CLK_MAX=%0d\n",
                        n_done, n_fft_done, job_clk_min, job_clk_max, tot_clk_max);
                $fwrite(fd_rpt, "FFT_WAIT_MAX=%0d\nQWAIT_MAX_SMP=%0d\nCPS_MIN=%0d\nCPS_MAX=%0d\n",
                        fftw_max, qwait_max, cps_min, cps_max);
                $fwrite(fd_rpt, "N_STB_IN_COPY=%0d\nWRITTEN=%0d\nCYCLES=%0d\nSTROBE_MODE=%0d\nGATE=%0d\nN_RESET=%0d\n",
                        n_stb_in_copy, written, cyc, stb_mode, gate, n_reset);
                $fclose(fd_rpt);
                $display("HNAP_TB_RESULT tb_ap19_load PASS auftraege=%0d fft=%0d takte_je_auftrag=%0d..%0d",
                         n_done, n_fft_done, job_clk_min, job_clk_max);
                $finish;
            end

            // Watchdog: nichts laeuft, nichts wird faellig
            if (!ld_busy && !fft_act_r && !smp_stb && written >= NSMP && job_idx < NJOB && !job_due)
                idle_cyc = idle_cyc + 1;
            if (idle_cyc > 1000 || cyc > 500 * NSMP + 4000 * NJOB + 100000) begin
                $display("HNAP_TB_RESULT tb_ap19_load FAIL Watchdog (auftrag %0d von %0d, abtastwert %0d von %0d)",
                         job_idx, NJOB, written, NSMP);
                $fatal(1, "tb_ap19_load: Watchdog");
            end
        end
    end
endmodule

`default_nettype wire
