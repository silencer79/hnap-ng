// tb_ap10_scr.v - Testbench hnap_scrambler fuer AP-10
//
// Stimulus: Byte-Vektor (tools/vec2hex.py -f h8) ueber hnap_tb_vecrd; jeder Datensatz ist
// ein Block (Byteposition 0 am Datensatzanfang). Ausgang -> hnap_tb_cmp gegen die
// Sollbytes (s1_fecin_bytes der kind dlctrl/syncinfo, tables/scramble_mask.txt bzw.
// scramble_data() der liquid-Bibliothek). Die Testbench enthaelt keine Maske.
//
// Plusargs: +vec_hex= +vec_idx= +cmp_exp= [+cmp_rpt=] +out= +tb_rpt=
//   +en=1|0     Maske anwenden / durchreichen
//   +burst=1    ein Byte je Takt statt je smp_stb; +hnap_strobe_mode=0|1 sonst
// init-Varianten: gerade Datensaetze bekommen init im Takt ihres ersten Bytes, ungerade
// nur ein init im Takt nach dem letzten Byte des vorherigen Datensatzes.
// +tb_rpt: "<modus> <datensaetze> <bytes> <latenz in Takten> <takte>"
// Parameter NWORDS, NREC per -P aus der .meta-Datei.
`timescale 1ns/1ps
`default_nettype none

module tb_ap10_scr;
    parameter NWORDS = 0;
    parameter NREC   = 0;
    parameter NF     = 10;

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    integer en_r;
    integer burst_r;
    reg [8*1024-1:0] out_file;
    reg [8*1024-1:0] rpt_file;
    integer fo;
    integer fr;

    wire             smp_stb;
    wire [31:0]      smp_cnt;
    wire [31:0]      stb_mode;
    wire             rd_next = (burst_r != 0) ? !rst : smp_stb;
    wire             rd_valid;
    wire [7:0]       rd_data;
    wire             rd_sor;
    wire             rd_eor;
    wire [31:0]      rd_rec;
    wire [NF*32-1:0] rd_fields;
    wire             rd_done;
    wire [31:0]      rd_nwords;
    wire [31:0]      rd_nrec;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(1'b1),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    hnap_tb_vecrd #(
        .NAME("vec"), .WIDTH(8), .DEPTH(16384), .NF(NF), .REC_DEPTH(512),
        .NWORDS(NWORDS), .NREC(NREC)
    ) u_rd (
        .clk(clk), .rst(rst), .next(rd_next),
        .valid(rd_valid), .data(rd_data), .sor(rd_sor), .eor(rd_eor),
        .rec(rd_rec), .fields(rd_fields), .done(rd_done),
        .n_words_o(rd_nwords), .n_rec_o(rd_nrec)
    );

    reg         eor1;
    reg         valid1;
    wire        out_valid;
    wire [7:0]  out_byte;

    hnap_scrambler u_dut (
        .clk(clk), .rst(rst),
        .init((rd_valid && rd_sor && !rd_rec[0]) || eor1),
        .en(en_r != 0),
        .in_valid(rd_valid), .in_byte(rd_data),
        .out_valid(out_valid), .out_byte(out_byte)
    );

    reg  done_r;
    wire cmp_fin;
    wire [31:0] cmp_n;
    wire [31:0] cmp_err;

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(8), .DEPTH(16384), .NEXP(NWORDS)) u_cmp (
        .clk(clk), .rst(rst), .valid(out_valid), .data(out_byte), .done(done_r),
        .finished(cmp_fin), .n_cmp(cmp_n), .n_err(cmp_err)
    );

    integer n_out;
    integer n_rec_in;
    integer n_cyc;
    integer flush;
    integer lat_bad;
    reg     closing;

    initial begin
        if (NWORDS <= 0 || NREC <= 0)
            $fatal(1, "tb_ap10_scr: NWORDS/NREC muessen per -P gesetzt sein");
        if (!$value$plusargs("en=%d", en_r))       en_r    = 1;
        if (!$value$plusargs("burst=%d", burst_r)) burst_r = 0;
        if (!$value$plusargs("out=%s", out_file))
            $fatal(1, "tb_ap10_scr: +out= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap10_scr: +tb_rpt= fehlt");
        fo = $fopen(out_file, "w");
        if (fo == 0)
            $fatal(1, "tb_ap10_scr: Ausgabedatei nicht schreibbar");
        n_out    = 0;
        n_rec_in = 0;
        n_cyc    = 0;
        flush    = 0;
        lat_bad  = 0;
        closing  = 1'b0;
        done_r   = 1'b0;
        rst      = 1'b1;
        rst_cnt  = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8)
            rst <= 1'b0;
        else
            rst_cnt <= rst_cnt + 4'd1;
    end

    initial begin
        #(64'd10 * (NWORDS + 64) * 800);
        $display("HNAP_TB_RESULT tb_ap10_scr FAIL Watchdog");
        $fatal(1, "tb_ap10_scr: Watchdog");
    end

    always @(posedge clk) begin
        if (rst) begin
            eor1   <= 1'b0;
            valid1 <= 1'b0;
        end else begin
            eor1   <= rd_valid && rd_eor;
            valid1 <= rd_valid;
        end
    end

    always @(posedge clk) begin
        if (!rst) begin
            n_cyc = n_cyc + 1;
            if (out_valid !== valid1)       // Latenz genau 1 Takt, valid durchgereicht
                lat_bad = lat_bad + 1;
            if (rd_valid && rd_eor)
                n_rec_in = n_rec_in + 1;
            if (out_valid) begin
                $fwrite(fo, "%02x\n", out_byte);
                n_out = n_out + 1;
            end
        end
    end

    always @(posedge clk) begin
        done_r <= 1'b0;
        if (!rst && rd_done && !closing) begin
            flush = flush + 1;
            if (flush == 8) begin
                done_r  <= 1'b1;
                closing <= 1'b1;
            end
        end
        if (cmp_fin) begin
            $fclose(fo);
            fr = $fopen(rpt_file, "w");
            if (fr == 0)
                $fatal(1, "tb_ap10_scr: +tb_rpt nicht schreibbar");
            $fwrite(fr, "%0d %0d %0d %0d %0d\n",
                    (burst_r != 0) ? 2 : stb_mode, n_rec_in, n_out, (lat_bad == 0) ? 1 : -1, n_cyc);
            $fclose(fr);
            if (lat_bad != 0 || n_out != NWORDS || n_rec_in != NREC || rd_nwords != NWORDS ||
                rd_nrec != NREC || cmp_n != NWORDS || cmp_err != 32'd0) begin
                $display("HNAP_TB_RESULT tb_ap10_scr FAIL Zaehler: bytes=%0d datensaetze=%0d latenzfehler=%0d",
                         n_out, n_rec_in, lat_bad);
                $fatal(1, "tb_ap10_scr: Zaehler");
            end
            $display("HNAP_TB_RESULT tb_ap10_scr PASS modus=%0d datensaetze=%0d bytes=%0d latenz=1",
                     (burst_r != 0) ? 2 : stb_mode, n_rec_in, n_out);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, rd_fields, rd_rec[31:1]};
endmodule

`default_nettype wire
