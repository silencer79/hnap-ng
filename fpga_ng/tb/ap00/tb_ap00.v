// tb_ap00.v - Rundlauf-Testbench fuer AP-00
//
// Liest einen mit tools/vec2hex.py umgesetzten Vektor (Bytes, h8) ueber hnap_tb_vecrd,
// schickt ihn strobe-getaktet (hnap_tb_strobe) durch ap00_passthru, vergleicht den
// Ausgang mit hnap_tb_cmp gegen die Sollwertdatei und schreibt Ausgang und Index wieder
// als $readmemh-Dateien (fuer vec2hex.py --reverse und den Bytevergleich im Makefile).
// Zusaetzlich misst die Testbench den Strobe-Abstand unabhaengig vom Generator gegen die
// Zahlen aus ARCH §4.2 (128 fest bzw. 390/391 im Wechsel).
//
// Plusargs:
//   +vec_hex= +vec_idx=      Stimulus (hnap_tb_vecrd)
//   +cmp_exp= [+cmp_rpt= +cmp_tol= +cmp_mask=]   Sollwerte/Bericht (hnap_tb_cmp)
//   +out_hex= +out_idx=      Ausgabedateien
//   +tb_rpt=                 Messwerte: "<modus> <strobes> <abstaende> <min> <max>
//                            <falsche abstaende> <ausgabeworte> <max. Latenz in Takten>"
//   +hnap_strobe_mode=0|1    Strobe-Raster
// Parameter NWORDS, NREC, NF kommen per -P aus der .meta-Datei.
// Exit-Code 0 nur bei bestandenem Vergleich, korrektem Strobe-Raster und ohne overrun.
`timescale 1ns/1ps
`default_nettype none

module tb_ap00;
    parameter NWORDS = 0;
    parameter NREC   = 0;
    parameter NF     = 10;

    localparam W  = 8;
    localparam SW = NF*32 + 2 + W;      // {fields, sor, eor, data}

    // Sollraster aus ARCH §4.2, bewusst nicht aus hnap_tb_strobe uebernommen
    localparam GAP_FIXED = 128;
    localparam GAP_A     = 390;
    localparam GAP_B     = 391;
    localparam EXTRA_STB = 3;           // Strobes nach dem letzten Wort bis zum Abschluss

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;               // 100 MHz

    wire             smp_stb;
    wire [31:0]      smp_cnt;
    wire [31:0]      stb_mode;
    wire             rd_valid;
    wire [W-1:0]     rd_data;
    wire             rd_sor;
    wire             rd_eor;
    wire [31:0]      rd_rec;
    wire [NF*32-1:0] rd_fields;
    wire             rd_done;
    wire [31:0]      rd_nwords;
    wire [31:0]      rd_nrec;
    wire             out_valid;
    wire [SW-1:0]    out_bus;
    wire             overrun;
    wire             cmp_finished;
    wire [31:0]      cmp_n;
    wire [31:0]      cmp_err;
    reg              done_r;

    wire [W-1:0]     out_data   = out_bus[W-1:0];
    wire             out_eor    = out_bus[W];
    wire             out_sor    = out_bus[W+1];
    wire [NF*32-1:0] out_fields = out_bus[SW-1:W+2];

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(1'b1),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    hnap_tb_vecrd #(
        .NAME("vec"), .WIDTH(W), .DEPTH(4096), .NF(NF), .REC_DEPTH(64),
        .NWORDS(NWORDS), .NREC(NREC)
    ) u_rd (
        .clk(clk), .rst(rst), .next(smp_stb),
        .valid(rd_valid), .data(rd_data), .sor(rd_sor), .eor(rd_eor),
        .rec(rd_rec), .fields(rd_fields), .done(rd_done),
        .n_words_o(rd_nwords), .n_rec_o(rd_nrec)
    );

    ap00_passthru #(.W(SW)) u_dut (
        .clk(clk), .rst(rst), .smp_stb(smp_stb),
        .in_valid(rd_valid), .in_data({rd_fields, rd_sor, rd_eor, rd_data}),
        .out_valid(out_valid), .out_data(out_bus), .overrun(overrun)
    );

    hnap_tb_cmp #(
        .NAME("cmp"), .WIDTH(W), .DEPTH(4096), .NEXP(NWORDS)
    ) u_cmp (
        .clk(clk), .rst(rst), .valid(out_valid), .data(out_data), .done(done_r),
        .finished(cmp_finished), .n_cmp(cmp_n), .n_err(cmp_err)
    );

    reg [8*1024-1:0] out_hex_file;
    reg [8*1024-1:0] out_idx_file;
    reg [8*1024-1:0] tb_rpt_file;
    integer fo_hex;
    integer fo_idx;
    integer fo_rpt;
    integer n_out;
    integer rec_off;
    integer rec_len;
    integer n_rec_out;
    integer f;
    integer gap_cnt;
    integer n_gaps;
    integer gap_min;
    integer gap_max;
    integer gap_bad;
    integer gap_exp;
    integer lat_cnt;
    integer lat_max;
    integer extra;
    reg     seen_stb;
    reg     lat_run;
    reg     closing;

    initial begin
        if (NWORDS <= 0 || NREC <= 0)
            $fatal(1, "tb_ap00: NWORDS/NREC muessen per -P gesetzt sein");
        if (!$value$plusargs("out_hex=%s", out_hex_file))
            $fatal(1, "tb_ap00: +out_hex= fehlt");
        if (!$value$plusargs("out_idx=%s", out_idx_file))
            $fatal(1, "tb_ap00: +out_idx= fehlt");
        if (!$value$plusargs("tb_rpt=%s", tb_rpt_file))
            $fatal(1, "tb_ap00: +tb_rpt= fehlt");
        fo_hex = $fopen(out_hex_file, "w");
        fo_idx = $fopen(out_idx_file, "w");
        if (fo_hex == 0 || fo_idx == 0)
            $fatal(1, "tb_ap00: Ausgabedatei nicht schreibbar");
        n_out     = 0;
        rec_off   = 0;
        rec_len   = 0;
        n_rec_out = 0;
        gap_cnt   = 0;
        n_gaps    = 0;
        gap_min   = 1000000;
        gap_max   = 0;
        gap_bad   = 0;
        lat_cnt   = 0;
        lat_max   = 0;
        extra     = 0;
        seen_stb  = 1'b0;
        lat_run   = 1'b0;
        done_r    = 1'b0;
        rst       = 1'b1;
        rst_cnt   = 4'd0;
    end

    // Reset: 8 Takte
    always @(posedge clk) begin
        if (rst_cnt == 4'd8)
            rst <= 1'b0;
        else
            rst_cnt <= rst_cnt + 4'd1;
    end

    // Watchdog: 449 Worte x 391 Takte bleiben weit darunter
    initial begin
        #(64'd10 * (NWORDS + 16) * 800);
        $display("HNAP_TB_RESULT tb_ap00 FAIL Watchdog");
        $fatal(1, "tb_ap00: Watchdog");
    end

    // Ausgang und Index mitschreiben
    always @(posedge clk) begin
        if (!rst && out_valid) begin
            $fwrite(fo_hex, "%02x\n", out_data);
            if (out_sor) begin
                rec_off = n_out;
                rec_len = 0;
            end
            rec_len = rec_len + 1;
            n_out   = n_out + 1;
            if (out_eor) begin
                $fwrite(fo_idx, "%08x\n%08x\n", rec_off, rec_len);
                for (f = 2; f < NF; f = f + 1)
                    $fwrite(fo_idx, "%08x\n", out_fields[f*32 +: 32]);
                n_rec_out = n_rec_out + 1;
            end
        end
    end

    // Strobe-Abstand messen und gegen das Sollraster pruefen
    always @(posedge clk) begin
        if (!rst && !closing) begin
            gap_cnt = gap_cnt + 1;
            if (smp_stb) begin
                if (seen_stb) begin
                    if (stb_mode == 32'd0)
                        gap_exp = GAP_FIXED;
                    else
                        gap_exp = (n_gaps % 2 == 0) ? GAP_A : GAP_B;
                    if (gap_cnt != gap_exp)
                        gap_bad = gap_bad + 1;
                    if (gap_cnt < gap_min) gap_min = gap_cnt;
                    if (gap_cnt > gap_max) gap_max = gap_cnt;
                    n_gaps = n_gaps + 1;
                end
                seen_stb = 1'b1;
                gap_cnt  = 0;
            end
        end
    end

    // Latenz in_valid -> out_valid in Takten
    always @(posedge clk) begin
        if (!rst) begin
            if (lat_run)
                lat_cnt = lat_cnt + 1;
            if (out_valid) begin
                if (lat_cnt > lat_max) lat_max = lat_cnt;
                lat_run = 1'b0;
            end
            if (rd_valid) begin
                lat_run = 1'b1;
                lat_cnt = 0;
            end
        end
    end

    initial closing = 1'b0;

    // Abschluss: EXTRA_STB Strobes nach dem letzten gelesenen Wort
    always @(posedge clk) begin
        done_r <= 1'b0;
        if (!rst && rd_done && smp_stb && !closing) begin
            extra = extra + 1;
            if (extra == EXTRA_STB) begin
                done_r  <= 1'b1;
                closing <= 1'b1;
            end
        end
        if (cmp_finished) begin
            $fclose(fo_hex);
            $fclose(fo_idx);
            fo_rpt = $fopen(tb_rpt_file, "w");
            if (fo_rpt == 0)
                $fatal(1, "tb_ap00: +tb_rpt nicht schreibbar");
            $fwrite(fo_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d\n",
                    stb_mode, smp_cnt, n_gaps, gap_min, gap_max, gap_bad, n_out, lat_max);
            $fclose(fo_rpt);
            if (gap_bad != 0 || n_gaps < NWORDS) begin
                $display("HNAP_TB_RESULT tb_ap00 FAIL Strobe-Raster: %0d von %0d Abstaenden falsch (min %0d max %0d)",
                         gap_bad, n_gaps, gap_min, gap_max);
                $fatal(1, "tb_ap00: Strobe-Raster");
            end
            if (overrun) begin
                $display("HNAP_TB_RESULT tb_ap00 FAIL overrun");
                $fatal(1, "tb_ap00: overrun");
            end
            if (n_out != NWORDS || n_rec_out != NREC || rd_nwords != NWORDS || rd_nrec != NREC ||
                cmp_n != NWORDS || cmp_err != 32'd0) begin
                $display("HNAP_TB_RESULT tb_ap00 FAIL Zaehler: n_out=%0d n_rec_out=%0d", n_out, n_rec_out);
                $fatal(1, "tb_ap00: Zaehler");
            end
            $display("HNAP_TB_RESULT tb_ap00 PASS modus=%0d worte=%0d datensaetze=%0d abstaende=%0d min=%0d max=%0d latenz_max=%0d",
                     stb_mode, n_out, n_rec_out, n_gaps, gap_min, gap_max, lat_max);
            $finish;
        end
    end

    // rd_rec wird hier nicht gebraucht
    wire unused_ok = &{1'b0, rd_rec, out_fields[63:0]};
endmodule

`default_nettype wire
