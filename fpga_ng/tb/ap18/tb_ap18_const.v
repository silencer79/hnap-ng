// tb_ap18_const.v - AP-18: Konstanten in rtl/hnap_demap_soft.v (Funktionen f_th, f_lvl, f_lsq)
// gegen Sollwertdateien: +th_exp (3 x 15 Worte s16), +lvl_exp (3 x 16 Worte s22), +lsq_exp
// (3 x 16 Worte u41), erzeugt von gen_consts.py expect aus tb/apm2/rom_request/*.hex (AP-M2).
`timescale 1ns/1ps
`default_nettype none

module tb_ap18_const;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    hnap_demap_soft dut (
        .clk(clk), .rst(rst),
        .job_start(1'b0), .job_mod(2'd0), .job_nsoft(13'd0), .job_lce(1'b0),
        .busy(), .done(),
        .cell_valid(1'b0), .cell_ready(), .cell_i(16'sd0), .cell_q(16'sd0),
        .soft_we(), .soft_addr(), .soft_data(), .hard_valid(), .hard_sym()
    );

    reg         th_v;
    reg         lv_v;
    reg  [15:0] th_d;
    reg  [21:0] lvl_d;
    reg  [40:0] lsq_d;
    reg         cmp_done;
    wire        f1, f2, f3;

    hnap_tb_cmp #(.NAME("th"), .WIDTH(16), .DEPTH(45), .NEXP(45)) u_th (
        .clk(clk), .rst(rst), .valid(th_v), .data(th_d), .done(cmp_done), .finished(f1), .n_cmp(), .n_err());
    hnap_tb_cmp #(.NAME("lvl"), .WIDTH(22), .DEPTH(48), .NEXP(48)) u_lvl (
        .clk(clk), .rst(rst), .valid(lv_v), .data(lvl_d), .done(cmp_done), .finished(f2), .n_cmp(), .n_err());
    hnap_tb_cmp #(.NAME("lsq"), .WIDTH(41), .DEPTH(48), .NEXP(48), .SIGNED(0)) u_lsq (
        .clk(clk), .rst(rst), .valid(lv_v), .data(lsq_d), .done(cmp_done), .finished(f3), .n_cmp(), .n_err());

    integer m;
    integer k;
    initial begin
        th_v = 1'b0; lv_v = 1'b0; th_d = 16'd0; lvl_d = 22'd0; lsq_d = 41'd0; cmp_done = 1'b0;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst = 1'b0;
        @(negedge clk);
        for (m = 1; m < 4; m = m + 1) begin
            for (k = 0; k < 16; k = k + 1) begin
                th_v  = (k < 15);
                th_d  = dut.f_th(m[1:0], k[3:0]);
                lv_v  = 1'b1;
                lvl_d = dut.f_lvl(m[1:0], k[3:0]);
                lsq_d = dut.f_lsq(m[1:0], k[3:0]);
                @(negedge clk);
            end
        end
        th_v = 1'b0; lv_v = 1'b0; cmp_done = 1'b1;
        @(negedge clk);
        cmp_done = 1'b0;
        repeat (4) @(posedge clk);
        if (!(f1 && f2 && f3))
            $fatal(1, "tb_ap18_const: Vergleich nicht abgeschlossen");
        $display("HNAP_TB_RESULT tb_ap18_const PASS");
        $finish;
    end
endmodule

`default_nettype wire
