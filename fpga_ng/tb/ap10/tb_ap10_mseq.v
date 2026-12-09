// tb_ap10_mseq.v - Testbench hnap_mseq (M = 8, G = 0x8E, A = 0x80) fuer AP-10
//
// Ablauf in "Ticks" (smp_stb bzw. jeder Takt bei +burst=1):
//   Tick 0..509      advance, pn_bit -> Vergleich A (Sequenz nach rst)
//   Tick 510..546    advance ohne Vergleich (37 Bits weiter, Zustand mitten in der Periode)
//   Tick 547         reset UND advance gleichzeitig (reset hat Vorrang)
//   Tick 548..1057   advance, pn_bit -> Vergleich B (Sequenz nach reset)
// Sollwerte beider Vergleiche: REF/vectors/tables/pilot_pn.txt (510 bit ab Reset,
// tools/vec2hex.py, Worte 4 bit breit). Die Testbench enthaelt kein eigenes LFSR.
//
// Plusargs: +pa_exp= +pb_exp= [+pa_rpt= +pb_rpt=] +out= +tb_rpt= +burst=1
//           +hnap_strobe_mode=0|1
// +tb_rpt: "<modus> <bits A> <bits B> <takte>"
`timescale 1ns/1ps
`default_nettype none

module tb_ap10_mseq;
    localparam NBITS = 510;
    localparam NSKIP = 37;

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    integer burst_r;
    reg [8*1024-1:0] out_file;
    reg [8*1024-1:0] rpt_file;
    integer fo;
    integer fr;

    wire        smp_stb;
    wire [31:0] smp_cnt;
    wire [31:0] stb_mode;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(1'b1),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    integer n_tick;
    wire    tick    = (burst_r != 0) ? !rst : smp_stb;
    wire    in_a    = (n_tick < NBITS);
    wire    in_skip = (n_tick >= NBITS) && (n_tick < NBITS + NSKIP);
    wire    in_rst  = (n_tick == NBITS + NSKIP);
    wire    in_b    = (n_tick > NBITS + NSKIP) && (n_tick <= 2*NBITS + NSKIP);
    wire    advance = tick && (in_a || in_skip || in_rst || in_b);
    wire    reset   = tick && in_rst;
    wire    pn_bit;

    hnap_mseq #(.M(8), .G(8'h8E), .A(8'h80)) u_dut (
        .clk(clk), .rst(rst), .reset(reset), .advance(advance), .pn_bit(pn_bit)
    );

    reg  done_r;
    wire pa_fin;
    wire pb_fin;
    wire [31:0] pa_n;
    wire [31:0] pa_err;
    wire [31:0] pb_n;
    wire [31:0] pb_err;

    hnap_tb_cmp #(.NAME("pa"), .WIDTH(4), .DEPTH(1024), .NEXP(NBITS)) u_pa (
        .clk(clk), .rst(rst), .valid(tick && in_a), .data({3'b000, pn_bit}), .done(done_r),
        .finished(pa_fin), .n_cmp(pa_n), .n_err(pa_err)
    );
    hnap_tb_cmp #(.NAME("pb"), .WIDTH(4), .DEPTH(1024), .NEXP(NBITS)) u_pb (
        .clk(clk), .rst(rst), .valid(tick && in_b), .data({3'b000, pn_bit}), .done(done_r),
        .finished(pb_fin), .n_cmp(pb_n), .n_err(pb_err)
    );

    integer n_cyc;
    integer flush;
    reg     closing;

    initial begin
        if (!$value$plusargs("burst=%d", burst_r)) burst_r = 0;
        if (!$value$plusargs("out=%s", out_file))
            $fatal(1, "tb_ap10_mseq: +out= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap10_mseq: +tb_rpt= fehlt");
        fo = $fopen(out_file, "w");
        if (fo == 0)
            $fatal(1, "tb_ap10_mseq: Ausgabedatei nicht schreibbar");
        n_tick  = 0;
        n_cyc   = 0;
        flush   = 0;
        closing = 1'b0;
        done_r  = 1'b0;
        rst     = 1'b1;
        rst_cnt = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8)
            rst <= 1'b0;
        else
            rst_cnt <= rst_cnt + 4'd1;
    end

    initial begin
        #(64'd10 * (2*NBITS + NSKIP + 64) * 800);
        $display("HNAP_TB_RESULT tb_ap10_mseq FAIL Watchdog");
        $fatal(1, "tb_ap10_mseq: Watchdog");
    end

    always @(posedge clk) begin
        if (!rst) begin
            n_cyc = n_cyc + 1;
            if (tick) begin
                if (in_a || in_b)
                    $fwrite(fo, "%0d\n", pn_bit);
                n_tick <= n_tick + 1;
            end
        end
    end

    always @(posedge clk) begin
        done_r <= 1'b0;
        if (!rst && n_tick > 2*NBITS + NSKIP && !closing) begin
            flush = flush + 1;
            if (flush == 4) begin
                done_r  <= 1'b1;
                closing <= 1'b1;
            end
        end
        if (pa_fin && pb_fin) begin
            $fclose(fo);
            fr = $fopen(rpt_file, "w");
            if (fr == 0)
                $fatal(1, "tb_ap10_mseq: +tb_rpt nicht schreibbar");
            $fwrite(fr, "%0d %0d %0d %0d\n", (burst_r != 0) ? 2 : stb_mode, pa_n, pb_n, n_cyc);
            $fclose(fr);
            if (pa_n != NBITS || pb_n != NBITS || pa_err != 32'd0 || pb_err != 32'd0) begin
                $display("HNAP_TB_RESULT tb_ap10_mseq FAIL Zaehler");
                $fatal(1, "tb_ap10_mseq: Zaehler");
            end
            $display("HNAP_TB_RESULT tb_ap10_mseq PASS modus=%0d bits_nach_rst=%0d bits_nach_reset=%0d",
                     (burst_r != 0) ? 2 : stb_mode, pa_n, pb_n);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt};
endmodule

`default_nettype wire
