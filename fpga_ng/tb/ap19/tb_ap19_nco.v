// tb_ap19_nco.v - Testbench hnap_nco (AP-19), Ebene B gegen model/hnap_fxp/nco.py
//
// Stimulus  +stim_hex=  100 bit {pre, up, bypass, set, theta[31:0], dtheta[31:0], xi[15:0], xq[15:0]}
//           pre = 1: die Phase wird einen Takt VOR dem Abtastwert mit in_set ohne in_valid geladen
//           (auch waehrend der Rechnung des Vorgaengers); der Abtastwert selbst kommt ohne in_set.
// Sollwerte +cmp_exp=   108 bit {theta[31:0], 00, idx[9:0], sin, cos, yi, yq}   (hnap_tb_cmp, bitgenau)
// Ausgabe   +out_hex=   alle DUT-Ausgangsworte
// Bericht   +tb_rpt=    "<lat_min> <lat_max> <n> <takte> <n_reset> <abstand_min>"
//           lat = Takte vom Uebernahmetakt bis zum Takt mit out_valid; abstand_min = kleinster Abstand
//           zweier Uebernahmen in Takten.
// +hs_mode=0  dichteste Folge (in_valid dauernd);  1 = Zufallspausen
// +rst_every=K (K > 0): nach jeder K-ten Uebernahme zwei Takte spaeter ein Reset mitten in der
//           Rechnung; der abgebrochene Abtastwert wird mit in_set und der von der Testbench
//           mitgefuehrten Phase erneut angelegt (der Akkumulator ist nach Reset 0).
// Die Zeilen mit set = 0 pruefen den Phasenakkumulator des DUT (out_theta gegen die Model-Phase).
`timescale 1ns/1ps
`default_nettype none

module tb_ap19_nco;
    parameter N        = 16;                // Zahl der Faelle (per -P)
    parameter ROM_FILE = "sin1024.hex";

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg           rst_init;
    reg           rst_inj;
    wire          rst = rst_init | rst_inj;

    reg  [99:0]   stim_mem [0:N];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer       hs_mode;
    integer       rst_every;
    integer       fd_out;
    integer       fd_rpt;

    integer       idx;
    integer       nout;
    integer       cyc;
    integer       t_acc [0:1];              // Uebernahmetakte der bis zu zwei laufenden Werte
    integer       n_acc;
    integer       t_acc_prev;
    integer       lat;
    integer       lat_min;
    integer       lat_max;
    integer       gap_min;
    integer       n_fire;
    integer       n_reset;
    integer       inj_cnt;
    reg  [31:0]   lfsr;
    reg           gate_r;
    reg           done_r;
    reg           force_set_r;
    reg           pre_done_r;
    reg  [31:0]   th_tb_r;                  // Phase, die der Akkumulator des DUT haben muss
    reg  [31:0]   th_last_r;                // Phase des zuletzt uebernommenen Abtastwerts

    wire [99:0]   sw       = stim_mem[idx];
    wire          s_set    = sw[96];
    wire          s_pre    = sw[99];
    wire          do_pre   = (idx < N) && !rst && (inj_cnt == 0) && s_pre && !pre_done_r;
    wire [31:0]   s_th     = sw[95:64];
    wire [31:0]   s_dth    = sw[63:32];
    wire          in_valid = (idx < N) && !rst && (inj_cnt == 0) && (hs_mode == 0 || gate_r) && !(s_pre && !pre_done_r);
    wire          in_ready;
    wire          in_set   = s_set | force_set_r;
    wire [31:0]   in_theta = (s_set | do_pre) ? s_th : th_tb_r;
    wire          in_fire  = in_valid && in_ready;
    wire          out_valid;
    wire signed [15:0] out_i;
    wire signed [15:0] out_q;
    wire [31:0]   out_theta;
    wire [9:0]    out_idx;
    wire signed [15:0] out_sin;
    wire signed [15:0] out_cos;
    wire [31:0]   theta;
    wire [107:0]  out_word = {out_theta, 2'b00, out_idx, out_sin, out_cos, out_i, out_q};
    wire          out_fire = out_valid && !rst;
    wire          cmp_finished;

    hnap_nco #(.ROM_FILE(ROM_FILE)) dut (
        .clk(clk), .rst(rst),
        .in_set((in_valid & in_set) | do_pre), .in_theta(in_theta), .dtheta(s_dth),
        .in_valid(in_valid), .in_ready(in_ready), .in_up(sw[98]), .in_bypass(sw[97]),
        .in_i(sw[31:16]), .in_q(sw[15:0]),
        .out_valid(out_valid), .out_i(out_i), .out_q(out_q),
        .out_theta(out_theta), .out_idx(out_idx), .out_sin(out_sin), .out_cos(out_cos),
        .theta(theta)
    );

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(108), .DEPTH(N), .NFIELD(2), .TOL(0), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(rst_init), .valid(out_fire), .data(out_word), .done(done_r),
        .finished(cmp_finished), .n_cmp(), .n_err()
    );

    initial begin
        if (!$value$plusargs("stim_hex=%s", stim_file))
            $fatal(1, "tb_ap19_nco: +stim_hex= fehlt");
        if (!$value$plusargs("out_hex=%s", out_file))
            $fatal(1, "tb_ap19_nco: +out_hex= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap19_nco: +tb_rpt= fehlt");
        if (!$value$plusargs("hs_mode=%d", hs_mode))
            hs_mode = 0;
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        $readmemh(stim_file, stim_mem);
        if ((^stim_mem[N-1]) === 1'bx || (^stim_mem[N]) !== 1'bx)
            $fatal(1, "tb_ap19_nco: Stimulusdatei hat nicht N=%0d Worte", N);
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0)
            $fatal(1, "tb_ap19_nco: Ausgabedatei nicht schreibbar");
        rst_init    = 1'b1;
        rst_inj     = 1'b0;
        idx         = 0;
        nout        = 0;
        cyc         = 0;
        t_acc[0]    = 0;
        t_acc[1]    = 0;
        n_acc       = 0;
        t_acc_prev  = -1;
        lat_min     = 1000000;
        lat_max     = 0;
        gap_min     = 1000000;
        n_fire      = 0;
        n_reset     = 0;
        inj_cnt     = 0;
        lfsr        = 32'h1234_5678;
        gate_r      = 1'b0;
        done_r      = 1'b0;
        force_set_r = 1'b0;
        pre_done_r  = 1'b0;
        th_tb_r     = 32'd0;
        th_last_r   = 32'd0;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst_init = 1'b0;
    end

    always @(posedge clk) begin
        cyc <= cyc + 1;
        lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        gate_r <= (lfsr[2:0] != 3'd0) ? lfsr[7] : 1'b1;
        rst_inj <= 1'b0;
        if (!rst_init) begin
            if (do_pre) begin
                pre_done_r <= 1'b1;
                th_tb_r    <= s_th;
            end
            if (in_fire) begin
                pre_done_r  <= 1'b0;
                if (t_acc_prev >= 0 && cyc - t_acc_prev < gap_min && n_fire > 0 && !force_set_r)
                    gap_min = cyc - t_acc_prev;
                t_acc_prev  = cyc;
                t_acc[n_acc % 2] = cyc;
                n_acc       = n_acc + 1;
                th_last_r   <= in_set ? in_theta : th_tb_r;
                th_tb_r     <= (in_set ? in_theta : th_tb_r) + s_dth;
                force_set_r <= 1'b0;
                idx         <= idx + 1;
                n_fire      = n_fire + 1;
                if (rst_every > 0 && (n_fire % rst_every) == 0)
                    inj_cnt <= 3;
            end
            if (inj_cnt != 0) begin
                inj_cnt <= inj_cnt - 1;
                if (inj_cnt == 2) begin
                    // Reset mitten in der Rechnung: Abtastwert zuruecknehmen und neu anlegen
                    rst_inj     <= 1'b1;
                    idx         <= idx - 1;
                    th_tb_r     <= th_last_r;
                    force_set_r <= 1'b1;
                    pre_done_r  <= 1'b0;
                    n_reset     = n_reset + 1;
                    n_acc       = n_acc - 1;
                end
            end
            if (out_fire) begin
                $fwrite(fd_out, "%h\n", out_word);
                lat = cyc - t_acc[nout % 2];
                if (lat < lat_min) lat_min = lat;
                if (lat > lat_max) lat_max = lat;
                nout = nout + 1;
            end
            if (!force_set_r && inj_cnt == 0 && in_ready && !s_set && !do_pre && idx < N && theta !== th_tb_r) begin
                $display("HNAP_TB_RESULT tb_ap19_nco FAIL Akkumulator %h statt %h bei Fall %0d", theta, th_tb_r, idx);
                $fatal(1, "tb_ap19_nco: Akkumulator weicht ab");
            end
            done_r <= (nout == N) && !done_r && !cmp_finished;
            if (cmp_finished) begin
                $fclose(fd_out);
                fd_rpt = $fopen(rpt_file, "w");
                $fwrite(fd_rpt, "%0d %0d %0d %0d %0d %0d\n", lat_min, lat_max, nout, cyc, n_reset, gap_min);
                $fclose(fd_rpt);
                $display("HNAP_TB_RESULT tb_ap19_nco PASS n=%0d lat=%0d..%0d abstand_min=%0d resets=%0d",
                         nout, lat_min, lat_max, gap_min, n_reset);
                $finish;
            end
            if (cyc > 64 * N + 10000) begin
                $display("HNAP_TB_RESULT tb_ap19_nco FAIL Watchdog (aus=%0d von %0d)", nout, N);
                $fatal(1, "tb_ap19_nco: Watchdog");
            end
        end
    end
endmodule

`default_nettype wire
