// tb_ap30_rx.v - hnap_rate_rx gegen den Python-FIR (AP-30)
//
// Stimulus (+stim=, 32 bit: [29] rst vor diesem Wert, [28:24] shift, [23:12] I, [11:0] Q),
// ein Wort je s2m_stb. Raster: hnap_tb_strobe liefert das 256-kHz-Raster (CPS Takte fest
// bzw. 390/391); je Rasterpunkt folgen 8 s2m_stb im Abstand CPS/8 (fest) bzw. 48 Takten.
// Jeder smp_stb wird mit der Sollwertdatei (+cmp_exp=, {sat, I, Q}) verglichen und nach
// +out= geschrieben. Gemessen: Takte vom ausloesenden s2m_stb bis smp_stb (lat_max),
// kleinster Abstand zweier Ausloeser, err_ovr. $fatal bei lat_max > LAT_MAX, err_ovr oder
// Vergleichsfehler. Messwerte: +rpt=.
`timescale 1ns/1ps
`default_nettype none

module tb_ap30_rx #(
    parameter NSTIM   = 1,
    parameter NEXP    = 1,
    parameter CPS     = 160,
    parameter LAT_MAX = 160,
    parameter PHASE   = 7
);
    localparam ST_RUN = 2'd0, ST_PAUSE = 2'd1, ST_DRAIN = 2'd2, ST_END = 2'd3;
    /* verilator lint_off UNUSEDSIGNAL */

    reg               clk;
    reg               tb_rst;
    reg               dut_rst;
    reg               gen_run;
    reg               sub_clr;
    reg  [1:0]        st;
    integer           idx;
    integer           cnt;
    reg  [31:0]       stim [0:NSTIM-1];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer           fd_out;
    integer           fd_rpt;

    wire              stb;
    wire [31:0]       smp_cnt;
    wire [31:0]       mode;
    wire [31:0]       w = stim[(idx < NSTIM) ? idx : NSTIM - 1];
    reg               s2m;
    integer           sub_n;
    integer           sub_c;
    wire              dut_stb = s2m & (st == ST_RUN);
    wire              smp_stb;
    wire signed [15:0] rx_i;
    wire signed [15:0] rx_q;
    wire              sat;
    wire              busy;
    wire              err_ovr;
    reg               done;
    wire              finished;
    wire [31:0]       n_cmp;
    wire [31:0]       n_err;

    integer           sub_gap;
    integer           lat;
    integer           lat_max;
    integer           lat_min;
    integer           ph;
    integer           n_in;
    integer           n_ovr;
    integer           gap;
    integer           gap_min;
    reg               seen;

    initial clk = 1'b0;
    always #5 clk = ~clk;

    hnap_tb_strobe #(.CPS_FIXED(CPS)) u_stb (
        .clk(clk), .rst(tb_rst), .run(gen_run), .smp_stb(stb), .smp_cnt(smp_cnt), .mode_o(mode));

    // 8 s2m_stb je Rasterpunkt
    always @(posedge clk) begin
        if (tb_rst || sub_clr) begin
            s2m   <= 1'b0;
            sub_n <= 8;
            sub_c <= 0;
        end else begin
            s2m <= 1'b0;
            if (stb) begin
                s2m   <= 1'b1;
                sub_n <= 1;
                sub_c <= sub_gap - 1;
            end else if (sub_n < 8) begin
                if (sub_c == 0) begin
                    s2m   <= 1'b1;
                    sub_n <= sub_n + 1;
                    sub_c <= sub_gap - 1;
                end else begin
                    sub_c <= sub_c - 1;
                end
            end
        end
    end

    hnap_rate_rx #(.PHASE(PHASE)) u_dut (
        .clk(clk), .rst(dut_rst), .shift(w[28:24]),
        .s2m_stb(dut_stb), .s2m_i(w[23:12]), .s2m_q(w[11:0]),
        .smp_stb(smp_stb), .rx_i(rx_i), .rx_q(rx_q), .sat(sat), .busy(busy), .err_ovr(err_ovr));

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(36), .DEPTH(NEXP), .NEXP(NEXP)) u_cmp (
        .clk(clk), .rst(tb_rst), .valid(smp_stb), .data({3'b000, sat, rx_i, rx_q}),
        .done(done), .finished(finished), .n_cmp(n_cmp), .n_err(n_err));

    initial begin
        if (!$value$plusargs("stim=%s", stim_file)) $fatal(1, "tb_ap30_rx: +stim= fehlt");
        if (!$value$plusargs("out=%s", out_file))   $fatal(1, "tb_ap30_rx: +out= fehlt");
        if (!$value$plusargs("rpt=%s", rpt_file))   $fatal(1, "tb_ap30_rx: +rpt= fehlt");
        $readmemh(stim_file, stim);
        if ((^stim[NSTIM-1]) === 1'bx) $fatal(1, "tb_ap30_rx: Stimulus kuerzer als NSTIM");
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0) $fatal(1, "tb_ap30_rx: +out= nicht schreibbar");
        tb_rst  = 1'b1;
        dut_rst = 1'b1;
        gen_run = 1'b0;
        sub_clr = 1'b0;
        done    = 1'b0;
        st      = ST_RUN;
        idx     = 0;
        cnt     = 0;
        lat = 0; lat_max = 0; lat_min = 1000000; ph = 0;
        n_in = 0; n_ovr = 0; gap = 0; gap_min = 1000000; seen = 1'b0;
        repeat (4) @(posedge clk);
        sub_gap = (mode == 32'd0) ? (CPS / 8) : 48;
        repeat (4) @(posedge clk);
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
            $fwrite(fd_rpt, "mode=%0d\nn_in=%0d\nn_out=%0d\nlat_max=%0d\nlat_min=%0d\ngap_min=%0d\nerr_ovr=%0d\n",
                    mode, n_in, n_cmp, lat_max, lat_min, gap_min, n_ovr);
            $fclose(fd_rpt);
        end
    endtask

    task finish_run;
        reg bad;
        begin
            bad = (lat_max > LAT_MAX) || (n_ovr != 0) || (n_in != NSTIM);
            if (bad) begin
                $display("HNAP_TB_RESULT ap30_rx FAIL lat_max=%0d err_ovr=%0d n_in=%0d", lat_max, n_ovr, n_in);
                $fatal(1, "tb_ap30_rx: Budget verletzt");
            end
            $display("HNAP_TB_RESULT ap30_rx PASS mode=%0d lat_max=%0d gap_min=%0d", mode, lat_max, gap_min);
            $finish;
        end
    endtask

    always @(posedge clk) begin
        if (!tb_rst) begin
            done    <= 1'b0;
            sub_clr <= 1'b0;
            case (st)
                ST_RUN: if (s2m) begin
                    idx <= idx + 1;
                    if (idx + 1 == NSTIM) begin
                        st <= ST_DRAIN; gen_run <= 1'b0; sub_clr <= 1'b1; cnt <= 0;
                    end else if (stim[idx + 1][29]) begin
                        st <= ST_PAUSE; gen_run <= 1'b0; sub_clr <= 1'b1; cnt <= 0;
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
                seen <= 1'b0;
                ph   <= 0;
            end else begin
                if (dut_stb) begin
                    n_in <= n_in + 1;
                    ph   <= (ph + 1) % 8;
                    if (ph == PHASE) begin
                        lat <= 0;
                        gap <= 0;
                        if (seen && gap + 1 < gap_min) gap_min <= gap + 1;
                        seen <= 1'b1;
                    end
                end
                if (smp_stb) begin
                    $fdisplay(fd_out, "%09x", {3'b000, sat, rx_i, rx_q});
                    if (lat + 1 > lat_max) lat_max <= lat + 1;
                    if (lat + 1 < lat_min) lat_min <= lat + 1;
                end
                if (err_ovr) n_ovr <= n_ovr + 1;
            end
        end
    end

    initial begin
        #(64'd20000000000);
        $display("HNAP_TB_RESULT ap30_rx FAIL watchdog");
        $fatal(1, "tb_ap30_rx: Watchdog");
    end
endmodule

`default_nettype wire
