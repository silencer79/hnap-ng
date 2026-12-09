// tb_ap30_tx.v - hnap_rate_tx gegen den Python-FIR (AP-30)
//
// Stimulus (+stim=, 40 bit: [37] rst vor diesem Wert, [36:32] shift, [31:16] I, [15:0] Q),
// ein Wort je smp_stb aus hnap_tb_strobe (CPS Takte fest bzw. 390/391). Jeder d2m_stb wird
// mit der Sollwertdatei (+cmp_exp=, {sat, I, Q}) verglichen und nach +out= geschrieben.
// Gemessen: Takte von smp_stb bis zum achten d2m_stb (lat_max), kleinster Strobe-Abstand,
// err_ovr. $fatal bei lat_max > LAT_MAX, err_ovr, nicht genau 8 Ausgangswerten je
// Eingangswert oder Vergleichsfehler. Messwerte: +rpt=.
`timescale 1ns/1ps
`default_nettype none

module tb_ap30_tx #(
    parameter NSTIM   = 1,
    parameter NEXP    = 1,
    parameter CPS     = 160,
    parameter LAT_MAX = 160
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
    reg  [39:0]       stim [0:NSTIM-1];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer           fd_out;
    integer           fd_rpt;

    wire              stb;
    wire [31:0]       smp_cnt;
    wire [31:0]       mode;
    wire [39:0]       w = stim[(idx < NSTIM) ? idx : NSTIM - 1];
    wire              dut_stb = stb & (st == ST_RUN);
    wire              d2m_stb;
    wire signed [15:0] d2m_i;
    wire signed [15:0] d2m_q;
    wire              sat;
    wire              busy;
    wire              err_ovr;
    reg               done;
    wire              finished;
    wire [31:0]       n_cmp;
    wire [31:0]       n_err;

    // Messwerte
    integer           lat;
    integer           lat_max;
    integer           lat_first_min;
    integer           lat_first_max;
    integer           n_out_cur;
    integer           n_in;
    integer           n_ovr;
    integer           n_cnt_err;
    integer           gap;
    integer           gap_min;
    reg               seen;

    initial clk = 1'b0;
    always #5 clk = ~clk;

    hnap_tb_strobe #(.CPS_FIXED(CPS)) u_stb (
        .clk(clk), .rst(tb_rst), .run(gen_run), .smp_stb(stb), .smp_cnt(smp_cnt), .mode_o(mode));

    hnap_rate_tx u_dut (
        .clk(clk), .rst(dut_rst), .shift(w[36:32]),
        .smp_stb(dut_stb), .tx_i(w[31:16]), .tx_q(w[15:0]),
        .d2m_stb(d2m_stb), .d2m_i(d2m_i), .d2m_q(d2m_q), .sat(sat), .busy(busy), .err_ovr(err_ovr));

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(36), .DEPTH(NEXP), .NEXP(NEXP)) u_cmp (
        .clk(clk), .rst(tb_rst), .valid(d2m_stb), .data({3'b000, sat, d2m_i, d2m_q}),
        .done(done), .finished(finished), .n_cmp(n_cmp), .n_err(n_err));

    initial begin
        if (!$value$plusargs("stim=%s", stim_file)) $fatal(1, "tb_ap30_tx: +stim= fehlt");
        if (!$value$plusargs("out=%s", out_file))   $fatal(1, "tb_ap30_tx: +out= fehlt");
        if (!$value$plusargs("rpt=%s", rpt_file))   $fatal(1, "tb_ap30_tx: +rpt= fehlt");
        $readmemh(stim_file, stim);
        if ((^stim[NSTIM-1]) === 1'bx) $fatal(1, "tb_ap30_tx: Stimulus kuerzer als NSTIM");
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0) $fatal(1, "tb_ap30_tx: +out= nicht schreibbar");
        tb_rst  = 1'b1;
        dut_rst = 1'b1;
        gen_run = 1'b0;
        done    = 1'b0;
        st      = ST_RUN;
        idx     = 0;
        cnt     = 0;
        lat = 0; lat_max = 0; lat_first_min = 1000000; lat_first_max = 0;
        n_out_cur = 8; n_in = 0; n_ovr = 0; n_cnt_err = 0; gap = 0; gap_min = 1000000; seen = 1'b0;
        repeat (8) @(posedge clk);
        @(negedge clk);
        tb_rst  = 1'b0;
        dut_rst = 1'b0;
        gen_run = 1'b1;
    end

    // Messwerte schreiben (vor dem abschliessenden Vergleich, damit sie auch bei FAIL vorliegen)
    task write_rpt;
        begin
            $fclose(fd_out);
            fd_rpt = $fopen(rpt_file, "w");
            $fwrite(fd_rpt, "mode=%0d\nn_in=%0d\nn_out=%0d\nlat_max=%0d\nlat_first_min=%0d\nlat_first_max=%0d\ngap_min=%0d\nerr_ovr=%0d\ncnt_err=%0d\n",
                    mode, n_in, n_cmp, lat_max, lat_first_min, lat_first_max, gap_min, n_ovr, n_cnt_err);
            $fclose(fd_rpt);
        end
    endtask

    task finish_run;
        reg bad;
        begin
            bad = (lat_max > LAT_MAX) || (n_ovr != 0) || (n_cnt_err != 0) || (n_in != NSTIM);
            if (bad) begin
                $display("HNAP_TB_RESULT ap30_tx FAIL lat_max=%0d err_ovr=%0d cnt_err=%0d n_in=%0d",
                         lat_max, n_ovr, n_cnt_err, n_in);
                $fatal(1, "tb_ap30_tx: Budget verletzt");
            end
            $display("HNAP_TB_RESULT ap30_tx PASS mode=%0d lat_max=%0d gap_min=%0d", mode, lat_max, gap_min);
            $finish;
        end
    endtask

    always @(posedge clk) begin
        if (!tb_rst) begin
            done <= 1'b0;
            case (st)
                ST_RUN: if (stb) begin
                    idx <= idx + 1;
                    if (idx + 1 == NSTIM) begin
                        st <= ST_DRAIN; gen_run <= 1'b0; cnt <= 0;
                    end else if (stim[idx + 1][37]) begin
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

            // Messung
            lat <= lat + 1;
            gap <= gap + 1;
            if (dut_rst) begin
                seen      <= 1'b0;
                n_out_cur <= 8;
            end else begin
                if (dut_stb) begin
                    n_in <= n_in + 1;
                    lat  <= 0;
                    gap  <= 0;
                    if (seen && gap + 1 < gap_min) gap_min <= gap + 1;
                    seen <= 1'b1;
                    if (n_out_cur != 8) n_cnt_err <= n_cnt_err + 1;
                    n_out_cur <= 0;
                end
                if (d2m_stb) begin
                    $fdisplay(fd_out, "%09x", {3'b000, sat, d2m_i, d2m_q});
                    n_out_cur <= dut_stb ? 1 : n_out_cur + 1;
                    if (n_out_cur == 0) begin
                        if (lat + 1 < lat_first_min) lat_first_min <= lat + 1;
                        if (lat + 1 > lat_first_max) lat_first_max <= lat + 1;
                    end
                    if (n_out_cur == 7 && lat + 1 > lat_max) lat_max <= lat + 1;
                    if (n_out_cur >= 8) n_cnt_err <= n_cnt_err + 1;
                end
                if (err_ovr) n_ovr <= n_ovr + 1;
            end
        end
    end

    // Watchdog
    initial begin
        #(64'd20000000000);
        $display("HNAP_TB_RESULT ap30_tx FAIL watchdog");
        $fatal(1, "tb_ap30_tx: Watchdog");
    end
endmodule

`default_nettype wire
