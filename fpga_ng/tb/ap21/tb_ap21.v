// tb_ap21.v - Testbench AP-21 (hnap_ofdm_tx + hnap_preamble_rom). Nur Simulation.
//
// Die Testbench spielt die Zeitbasis (tb_stb aus hnap_tb_strobe, sym_start bei jedem 68. Strobe),
// hnap_tx_ctl (je Symbolperiode p ein Auftrag fuer Symbol p + 1) und den Mapper (Zellenstrom nach
// ARCH §6.8 N1 plus cell_end). Stimulus aus dem Arbeitsverzeichnis (ap21_prep.py):
//   sym.hex   je Auftrag ein Wort: [31] spaeter Auftrag (Fehlerfall)  [30] job_cells  [29] job_send
//             [28] kein Auftrag  [27:16] job_ent  [15:8] Zahl der Zellen
//   cell.hex  je Zelle ein Wort: [45:40] bin  [39:20] I  [19:0] Q
// Ausgaben (Bewertung in ap21_check.py gegen die Erwartungsdateien; die Testbench bewertet nichts
// ausser dem Ablauf):
//   out.txt   je tx_stb "I Q sat n"
//   s6.txt    je IFFT-Start "# <auftrag>" + 64 Zeilen "re im" = was an den Eingang von u_fft geladen wurde
//   fft.txt   (+dumpfft=1) je IFFT "# <auftrag>" + 64 Zeilen "re im" = Ausgang von u_fft (s27.8)
//   job.txt   je job_done "<auftrag> <art> <praeambel> <takte> <uebernommen>"
//   sum.txt   KEY=VALUE (Zaehler, Ablauf)
// Der Treiber schaltet seine Signale auf der fallenden Flanke (das DUT uebernimmt auf der steigenden).
// Plusargs: +nsym=<n>  +ncells=<Worte in cell.hex>  +tmode=<0|1|2>  +seed=<n>  +tx_wrap=<0|1>
//           +dumpfft=<0|1>  +hnap_strobe_mode=<0|1> (hnap_tb_strobe: 128 fest / 390,391 im Wechsel)
//   tmode 0: Auftrag sofort nach sym_start, Zellen Takt an Takt, cell_end mit der letzten Zelle
//   tmode 1: Auftrag nach 0...1999 Takten, Zufallspausen zwischen den Zellen, cell_end getrennt oder zusammen
//   tmode 2: erste Zelle 100 Takte nach der Annahme, je Zelle eine Pause, cell_end getrennt
`timescale 1ns/1ps
`default_nettype none

`ifndef AP21_TW
`define AP21_TW "twiddle64_tx_s20p18.hex"
`endif

module tb_ap21;
    localparam MAXSYM  = 2048;
    localparam MAXCELL = 131072;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg rst = 1'b1;
    reg run = 1'b0;

    integer nsym, ncells, tmode, seed, wrap_arg, dumpfft;
    reg [31:0] rng;                          // eigener Zufallsgenerator (in jedem Simulator gleich)
    reg [31:0] symmem  [0:MAXSYM-1];
    reg [47:0] cellmem [0:MAXCELL-1];

    // ------------------------------------------------------------ Zeitbasis
    wire        stb;
    wire [31:0] stb_cnt;
    wire [31:0] stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(run), .smp_stb(stb), .smp_cnt(stb_cnt), .mode_o(stb_mode));

    reg [6:0] scnt;
    integer   per_cnt;                       // Zahl der bisherigen sym_start
    wire      sym_start = (scnt == 7'd0);
    always @(posedge clk) begin
        if (rst) begin
            scnt    <= 7'd0;
            per_cnt <= 0;
        end else if (stb) begin
            scnt <= (scnt == 7'd67) ? 7'd0 : scnt + 7'd1;
            if (sym_start)
                per_cnt <= per_cnt + 1;
        end
    end

    // ------------------------------------------------------------ DUT
    reg                compat_tx_wrap;
    reg                job_valid;
    wire               job_ready;
    reg  [11:0]        job_ent;
    reg                job_send;
    reg                job_cells;
    reg                cell_valid;
    reg  [5:0]         cell_bin;
    reg  signed [19:0] cell_i;
    reg  signed [19:0] cell_q;
    reg                cell_end;
    wire               tx_stb;
    wire signed [15:0] tx_i;
    wire signed [15:0] tx_q;
    wire               tx_sat;
    wire [6:0]         tx_n;
    wire               busy, sym_rdy, job_done, err_underrun, err_cell, err_fft_ovf;

    hnap_ofdm_tx #(.TW_FILE(`AP21_TW)) dut (
        .clk(clk), .rst(rst), .tb_stb(stb), .sym_start(sym_start), .compat_tx_wrap(compat_tx_wrap),
        .job_valid(job_valid), .job_ready(job_ready), .job_ent(job_ent), .job_send(job_send), .job_cells(job_cells),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q), .cell_end(cell_end),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_n(tx_n),
        .busy(busy), .sym_rdy(sym_rdy), .job_done(job_done),
        .err_underrun(err_underrun), .err_cell(err_cell), .err_fft_ovf(err_fft_ovf)
    );

    // Ports der IFFT-Instanz (nur beobachtet)
    wire               fi_v     = dut.u_fft.in_valid;
    wire [5:0]         fi_idx   = dut.u_fft.in_idx;
    wire signed [26:0] fi_re    = dut.u_fft.in_re;
    wire signed [26:0] fi_im    = dut.u_fft.in_im;
    wire               fi_start = dut.u_fft.start;
    wire               f_busy   = dut.u_fft.busy;
    wire               fo_v     = dut.u_fft.out_valid;
    wire signed [26:0] fo_re    = dut.u_fft.out_re;
    wire signed [26:0] fo_im    = dut.u_fft.out_im;

    // ------------------------------------------------------------ Beobachtung
    integer fo, fs, fj, ff, fsum;
    integer clk_cnt;
    integer cur_job, t_acc, lat_max, lat_max_ifft, lat_min_ifft, wait_max;
    integer n_underrun, n_cellerr, n_fftovf, n_sat, n_out, n_wr_err, n_lat_err, n_done, n_taken, n_start, n_fout;
    integer n_ready_wait, wt_cur;
    reg signed [26:0] x_re [0:63];
    reg signed [26:0] x_im [0:63];
    integer wcnt [0:63];
    reg [2:0] stb_sr;
    integer k;

    reg fin_req = 1'b0;                      // vom Treiber gesetzt: Summen schreiben, Ende

    always @(posedge clk) begin
        if (rst) begin
            clk_cnt <= 0;
            stb_sr  <= 3'd0;
            n_underrun = 0; n_cellerr = 0; n_fftovf = 0; n_sat = 0; n_out = 0; n_wr_err = 0; n_lat_err = 0;
            n_done = 0; n_taken = 0; n_start = 0; n_fout = 0;
            lat_max = 0; lat_max_ifft = 0; lat_min_ifft = 1 << 30; t_acc = 0;
            n_ready_wait = 0; wait_max = 0; wt_cur = 0;
            for (k = 0; k < 64; k = k + 1) begin
                wcnt[k] = 0; x_re[k] = 27'sd0; x_im[k] = 27'sd0;
            end
        end else if (fin_req) begin
            fsum = $fopen("sum.txt", "w");
            $fdisplay(fsum, "NSYM=%0d", nsym);
            $fdisplay(fsum, "STROBE_MODE=%0d", stb_mode);
            $fdisplay(fsum, "TMODE=%0d", tmode);
            $fdisplay(fsum, "TX_WRAP=%0d", compat_tx_wrap);
            $fdisplay(fsum, "N_OUT=%0d", n_out);
            $fdisplay(fsum, "N_STB=%0d", stb_cnt);
            $fdisplay(fsum, "N_DONE=%0d", n_done);
            $fdisplay(fsum, "N_TAKEN=%0d", n_taken);
            $fdisplay(fsum, "N_START=%0d", n_start);
            $fdisplay(fsum, "N_FOUT=%0d", n_fout);
            $fdisplay(fsum, "N_UNDERRUN=%0d", n_underrun);
            $fdisplay(fsum, "N_CELLERR=%0d", n_cellerr);
            $fdisplay(fsum, "N_FFTOVF=%0d", n_fftovf);
            $fdisplay(fsum, "N_SAT=%0d", n_sat);
            $fdisplay(fsum, "N_WR_ERR=%0d", n_wr_err);
            $fdisplay(fsum, "N_LAT_ERR=%0d", n_lat_err);
            $fdisplay(fsum, "N_READY_WAIT=%0d", n_ready_wait);
            $fdisplay(fsum, "WAIT_MAX=%0d", wait_max);
            $fdisplay(fsum, "LAT_MAX=%0d", lat_max);
            $fdisplay(fsum, "LAT_MAX_IFFT=%0d", lat_max_ifft);
            $fdisplay(fsum, "LAT_MIN_IFFT=%0d", lat_min_ifft);
            $fdisplay(fsum, "CLOCKS=%0d", clk_cnt);
            $fdisplay(fsum, "FINISHED=1");
            $fclose(fsum);
            $fclose(fo);
            $fclose(fs);
            $fclose(fj);
            $fclose(ff);
            $display("HNAP_TB_RESULT ap21 DONE nsym=%0d out=%0d", nsym, n_out);
            $finish;
        end else begin
            clk_cnt <= clk_cnt + 1;
            stb_sr  <= {stb_sr[1:0], stb};
            // tx_stb genau 3 Takte nach tb_stb
            if (tx_stb !== stb_sr[2])
                n_lat_err = n_lat_err + 1;
            if (tx_stb) begin
                $fdisplay(fo, "%0d %0d %0d %0d", tx_i, tx_q, tx_sat, tx_n);
                n_out = n_out + 1;
                if (tx_sat)
                    n_sat = n_sat + 1;
            end
            if (fi_v) begin
                x_re[fi_idx] = fi_re;
                x_im[fi_idx] = fi_im;
                wcnt[fi_idx] = wcnt[fi_idx] + 1;
                if (f_busy)
                    n_wr_err = n_wr_err + 1;          // Schreiben bei laufender IFFT ginge verloren
            end
            if (fi_start) begin
                n_start = n_start + 1;
                $fdisplay(fs, "# %0d", cur_job);
                for (k = 0; k < 64; k = k + 1) begin
                    $fdisplay(fs, "%0d %0d", x_re[k], x_im[k]);
                    if (wcnt[k] != 1)
                        n_wr_err = n_wr_err + 1;      // jeder Platz genau einmal je Symbol
                    wcnt[k] = 0;
                end
                if (f_busy)
                    n_wr_err = n_wr_err + 1;
                if (dumpfft != 0)
                    $fdisplay(ff, "# %0d", cur_job);
            end
            if (fo_v) begin
                n_fout = n_fout + 1;
                if (dumpfft != 0)
                    $fdisplay(ff, "%0d %0d", fo_re, fo_im);
            end
            if (job_done) begin
                $fdisplay(fj, "%0d %0d %0d %0d %0d", cur_job, dut.kind_r, dut.pre_r, clk_cnt - t_acc, sym_rdy);
                n_done = n_done + 1;
                if (sym_rdy)
                    n_taken = n_taken + 1;
                if (clk_cnt - t_acc > lat_max)
                    lat_max = clk_cnt - t_acc;
                if (dut.kind_r == 2'd1 && clk_cnt - t_acc > lat_max_ifft)
                    lat_max_ifft = clk_cnt - t_acc;
                if (dut.kind_r == 2'd1 && clk_cnt - t_acc < lat_min_ifft)
                    lat_min_ifft = clk_cnt - t_acc;
            end
            if (job_valid && !job_ready)
                wt_cur = wt_cur + 1;
            if (job_valid && job_ready) begin
                t_acc = clk_cnt;
                if (wt_cur > 0)
                    n_ready_wait = n_ready_wait + 1;
                if (wt_cur > wait_max)
                    wait_max = wt_cur;
                wt_cur = 0;
            end
            if (err_underrun) n_underrun = n_underrun + 1;
            if (err_cell)     n_cellerr  = n_cellerr + 1;
            if (err_fft_ovf)  n_fftovf   = n_fftovf + 1;
        end
    end

    // ------------------------------------------------------------ Treiber (tx_ctl + Mapper)
    integer j, c, cptr, ncell, gap, dly;
    reg [31:0] w;
    reg [47:0] cw;
    reg        sep_end;

    // 15 Zufallsbits je Aufruf (LCG)
    function integer rnd(input integer dummy);
        begin
            rng = rng * 32'd1103515245 + 32'd12345 + dummy;
            rnd = {17'd0, rng[30:16]};
        end
    endfunction

    wire unused_ok = &{1'b0, busy, w[7:0], cw[47:46]};

    task wait_clk(input integer n);
        integer i;
        begin
            for (i = 0; i < n; i = i + 1)
                @(negedge clk);
        end
    endtask

    // Watchdog: hoechstens (nsym + 4) Symbolperioden zu je 68 * 391 Takten
    initial begin : watchdog
        integer lim, wd;
        #1;
        wait (nsym > 0);
        lim = (nsym + 4) * 68 * 391 + 10000;
        for (wd = 0; wd < lim; wd = wd + 1)
            @(posedge clk);
        $display("HNAP_TB_RESULT ap21 FAIL watchdog");
        $fatal(1, "tb_ap21: Watchdog");
    end

    initial begin
        nsym = 0;
        if (!$value$plusargs("nsym=%d", nsym))        nsym = 0;
        if (!$value$plusargs("tmode=%d", tmode))      tmode = 0;
        if (!$value$plusargs("seed=%d", seed))        seed = 1;
        if (!$value$plusargs("tx_wrap=%d", wrap_arg)) wrap_arg = 0;
        if (!$value$plusargs("dumpfft=%d", dumpfft))  dumpfft = 0;
        if (nsym < 1 || nsym > MAXSYM)
            $fatal(1, "tb_ap21: +nsym fehlt oder zu gross");
        $readmemh("sym.hex", symmem, 0, nsym - 1);
        if (!$value$plusargs("ncells=%d", ncells))    ncells = 1;
        if (ncells < 1 || ncells > MAXCELL)
            $fatal(1, "tb_ap21: +ncells zu gross");
        $readmemh("cell.hex", cellmem, 0, ncells - 1);
        fo = $fopen("out.txt", "w");
        fs = $fopen("s6.txt", "w");
        fj = $fopen("job.txt", "w");
        ff = $fopen("fft.txt", "w");
        cur_job = -1;
        compat_tx_wrap = (wrap_arg != 0);
        job_valid = 1'b0; job_ent = 12'd0; job_send = 1'b0; job_cells = 1'b0;
        cell_valid = 1'b0; cell_bin = 6'd0; cell_i = 20'sd0; cell_q = 20'sd0; cell_end = 1'b0;
        rng = seed;
        wait_clk(8);
        rst = 1'b0;
        wait_clk(4);
        run = 1'b1;

        cptr = 0;
        for (j = 0; j < nsym; j = j + 1) begin
            w     = symmem[j];
            ncell = {24'd0, w[15:8]};
            // Symbolperiode j abwarten (sym_start Nummer j + 1 ist vorbei)
            while (per_cnt < j + 1)
                @(negedge clk);
            if (w[31]) begin
                // Fehlerfall: Auftrag erst nach dem letzten Abtastwert der Periode
                while (!(stb && scnt == 7'd67))
                    @(negedge clk);
                wait_clk(20);
            end else if (tmode == 1) begin
                dly = rnd(0) % 2000;
                wait_clk(dly);
            end
            if (!w[28]) begin
                job_ent   = w[27:16];
                job_send  = w[29];
                job_cells = w[30];
                job_valid = 1'b1;
                while (!job_ready)                  // job_ready haengt nur von Registern ab
                    @(negedge clk);
                @(negedge clk);                     // dazwischen: Annahme
                job_valid = 1'b0;
                cur_job = j;
                if (w[30]) begin
                    sep_end = (tmode == 2) || (ncell == 0) || (tmode == 1 && (rnd(0) % 2) == 1);
                    if (tmode == 2)
                        wait_clk(100);
                    for (c = 0; c < ncell; c = c + 1) begin
                        cw = cellmem[cptr + c];
                        if (tmode == 1) begin
                            gap = rnd(0) % 8;
                            if ((rnd(0) % 16) == 0)
                                gap = gap + 100;
                            if (gap > 0) begin
                                cell_valid = 1'b0;
                                wait_clk(gap);
                            end
                        end else if (tmode == 2 && c > 0) begin
                            cell_valid = 1'b0;
                            wait_clk(1);
                        end
                        cell_valid = 1'b1;
                        cell_bin   = cw[45:40];
                        cell_i     = cw[39:20];
                        cell_q     = cw[19:0];
                        cell_end   = (c == ncell - 1) && !sep_end;
                        @(negedge clk);
                    end
                    cell_valid = 1'b0;
                    cell_end   = 1'b0;
                    if (sep_end) begin
                        if (tmode == 1)
                            wait_clk(rnd(0) % 20);
                        else if (tmode == 2)
                            wait_clk(3);
                        cell_end = 1'b1;
                        @(negedge clk);
                        cell_end = 1'b0;
                    end
                end
            end
            cptr = cptr + ncell;
        end
        // letztes Symbol (Periode nsym) ganz ausgeben
        while (per_cnt < nsym + 2)
            @(negedge clk);
        wait_clk(8);
        fin_req = 1'b1;
    end
endmodule

`default_nettype wire
