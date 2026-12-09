// tb_ap30_loop.v - Schleife hnap_rate_tx (x8) -> [15:4] -> hnap_rate_rx (/8) (AP-30)
//
// Stimulus (+stim=, 48 bit: [45] rst vor diesem Wert, [44:40] shift_rx, [36:32] shift_tx,
// [31:16] I, [15:0] Q), ein Wort je smp_stb aus hnap_tb_strobe (CPS fest bzw. 390/391).
// Die d2m_stb des Interpolators sind die s2m_stb des Dezimators (12 obere Bits, wie der
// DAC-Eingang). Jeder Ausgangswert wird mit der Sollwertdatei des Python-FIR verglichen
// und nach +out= geschrieben (daraus misst ap30_check.py Gruppenlaufzeit, Welligkeit und
// Gleichverstaerkung). Gemessen: Takte smp_stb (Eingang n) -> smp_stb (Ausgang n).
`timescale 1ns/1ps
`default_nettype none

module tb_ap30_loop #(
    parameter NSTIM = 1,
    parameter NEXP  = 1,
    parameter CPS   = 160,
    parameter PHASE = 7
);
    localparam ST_RUN = 2'd0, ST_PAUSE = 2'd1, ST_DRAIN = 2'd2, ST_END = 2'd3;
    /* verilator lint_off UNUSEDSIGNAL */

    reg               clk;
    reg               tb_rst;
    reg               dut_rst;
    reg               gen_run;
    reg  [1:0]        st;
    integer           idx;
    integer           cnt;
    reg  [47:0]       stim [0:NSTIM-1];
    integer           t_in [0:NSTIM-1];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer           fd_out;
    integer           fd_rpt;

    wire              stb;
    wire [31:0]       smp_cnt;
    wire [31:0]       mode;
    wire [47:0]       w = stim[(idx < NSTIM) ? idx : NSTIM - 1];
    wire              dut_stb = stb & (st == ST_RUN);
    reg  [4:0]        sh_rx_r;
    wire              d2m_stb;
    wire signed [15:0] d2m_i;
    wire signed [15:0] d2m_q;
    wire              tx_sat;
    wire              tx_busy;
    wire              tx_ovr;
    wire              smp_stb;
    wire signed [15:0] rx_i;
    wire signed [15:0] rx_q;
    wire              rx_sat;
    wire              rx_busy;
    wire              rx_ovr;
    reg               done;
    wire              finished;
    wire [31:0]       n_cmp;
    wire [31:0]       n_err;

    integer           cyc;
    integer           n_in;
    integer           n_out;
    integer           n_ovr;
    integer           dly;
    integer           dly_min;
    integer           dly_max;

    initial clk = 1'b0;
    always #5 clk = ~clk;

    hnap_tb_strobe #(.CPS_FIXED(CPS)) u_stb (
        .clk(clk), .rst(tb_rst), .run(gen_run), .smp_stb(stb), .smp_cnt(smp_cnt), .mode_o(mode));

    hnap_rate_tx u_tx (
        .clk(clk), .rst(dut_rst), .shift(w[36:32]),
        .smp_stb(dut_stb), .tx_i(w[31:16]), .tx_q(w[15:0]),
        .d2m_stb(d2m_stb), .d2m_i(d2m_i), .d2m_q(d2m_q), .sat(tx_sat), .busy(tx_busy), .err_ovr(tx_ovr));

    hnap_rate_rx #(.PHASE(PHASE)) u_rx (
        .clk(clk), .rst(dut_rst), .shift(sh_rx_r),
        .s2m_stb(d2m_stb), .s2m_i(d2m_i[15:4]), .s2m_q(d2m_q[15:4]),
        .smp_stb(smp_stb), .rx_i(rx_i), .rx_q(rx_q), .sat(rx_sat), .busy(rx_busy), .err_ovr(rx_ovr));

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(36), .DEPTH(NEXP), .NEXP(NEXP)) u_cmp (
        .clk(clk), .rst(tb_rst), .valid(smp_stb), .data({3'b000, rx_sat, rx_i, rx_q}),
        .done(done), .finished(finished), .n_cmp(n_cmp), .n_err(n_err));

    initial begin
        if (!$value$plusargs("stim=%s", stim_file)) $fatal(1, "tb_ap30_loop: +stim= fehlt");
        if (!$value$plusargs("out=%s", out_file))   $fatal(1, "tb_ap30_loop: +out= fehlt");
        if (!$value$plusargs("rpt=%s", rpt_file))   $fatal(1, "tb_ap30_loop: +rpt= fehlt");
        $readmemh(stim_file, stim);
        if ((^stim[NSTIM-1]) === 1'bx) $fatal(1, "tb_ap30_loop: Stimulus kuerzer als NSTIM");
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0) $fatal(1, "tb_ap30_loop: +out= nicht schreibbar");
        tb_rst  = 1'b1;
        dut_rst = 1'b1;
        gen_run = 1'b0;
        done    = 1'b0;
        st      = ST_RUN;
        idx     = 0;
        cnt     = 0;
        sh_rx_r = 5'd0;
        cyc = 0; n_in = 0; n_out = 0; n_ovr = 0; dly_min = 1000000; dly_max = 0;
        repeat (8) @(posedge clk);
        @(negedge clk);
        tb_rst  = 1'b0;
        dut_rst = 1'b0;
        gen_run = 1'b1;
    end

    task write_rpt;
        begin
            $fclose(fd_out);
            fd_rpt = $fopen(rpt_file, "w");
            $fwrite(fd_rpt, "mode=%0d\nphase=%0d\nn_in=%0d\nn_out=%0d\ndly_min=%0d\ndly_max=%0d\nerr_ovr=%0d\n",
                    mode, PHASE, n_in, n_out, dly_min, dly_max, n_ovr);
            $fclose(fd_rpt);
        end
    endtask

    task finish_run;
        reg bad;
        begin
            bad = (n_ovr != 0) || (n_in != NSTIM) || (n_out != NSTIM);
            if (bad) begin
                $display("HNAP_TB_RESULT ap30_loop FAIL err_ovr=%0d n_in=%0d n_out=%0d", n_ovr, n_in, n_out);
                $fatal(1, "tb_ap30_loop: Budget verletzt");
            end
            $display("HNAP_TB_RESULT ap30_loop PASS mode=%0d phase=%0d dly=%0d..%0d", mode, PHASE, dly_min, dly_max);
            $finish;
        end
    endtask

    always @(posedge clk) begin
        if (!tb_rst) begin
            done <= 1'b0;
            cyc  <= cyc + 1;
            case (st)
                ST_RUN: if (stb) begin
                    idx <= idx + 1;
                    if (idx + 1 == NSTIM) begin
                        st <= ST_DRAIN; gen_run <= 1'b0; cnt <= 0;
                    end else if (stim[idx + 1][45]) begin
                        st <= ST_PAUSE; gen_run <= 1'b0; cnt <= 0;
                    end
                end
                ST_PAUSE: begin
                    cnt <= cnt + 1;
                    if (cnt == 400) dut_rst <= 1'b1;
                    if (cnt == 404) begin
                        dut_rst <= 1'b0; gen_run <= 1'b1; st <= ST_RUN;
                    end
                end
                ST_DRAIN: begin
                    cnt <= cnt + 1;
                    if (cnt == 600) begin
                        write_rpt;
                        done <= 1'b1; st <= ST_END;
                    end
                end
                default: if (finished) finish_run;
            endcase

            if (dut_stb) begin
                sh_rx_r    <= w[44:40];
                t_in[n_in] <= cyc;
                n_in       <= n_in + 1;
            end
            if (smp_stb) begin
                $fdisplay(fd_out, "%09x", {3'b000, rx_sat, rx_i, rx_q});
                dly = cyc - t_in[(n_out < NSTIM) ? n_out : NSTIM - 1];
                if (dly > dly_max) dly_max <= dly;
                if (dly < dly_min) dly_min <= dly;
                n_out <= n_out + 1;
            end
            if (tx_ovr | rx_ovr) n_ovr <= n_ovr + 1;
        end
    end

    initial begin
        #(64'd20000000000);
        $display("HNAP_TB_RESULT ap30_loop FAIL watchdog");
        $fatal(1, "tb_ap30_loop: Watchdog");
    end
endmodule

`default_nettype wire
