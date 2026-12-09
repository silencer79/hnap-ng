// tb_ap11.v - Testbench fuer rtl/hnap_conv_enc.v (AP-11), Ebene A
//
// Stimulus:   <satz>/s1_fecin_bits.txt  (vec2hex.py -> .hex/.idx), alle Datensaetze
// Sollwerte:  <satz>/s2_fecout_bits.txt (vec2hex.py -> .hex/.idx), aus der C-Referenz
// Die Testbench rechnet nichts nach: jedes Codebit wird von hnap_tb_cmp mit der
// Sollwertdatei verglichen, die Blocklaenge je Datensatz mit dem Laengenfeld der
// Sollwert-Indexdatei. Die Rate je Datensatz folgt aus kind/mcs der Kopfzeile nach der
// MCS-Tabelle D09 §8.7 (Datenslot mit ungerader MCS = 3/4, alles andere 1/2).
//
// Plusargs:
//   +stim_hex= +stim_idx=   Stimulus
//   +cmp_exp=  +exp_idx=    Sollwerte und deren Index   [+cmp_rpt=]
//   +out_file=              Mitschrift aller Ausgangsereignisse ("B bit idx last" / "D len")
//   +len_rpt=               je Datensatz "kind mcs len_in len_out" (mcs "-" = nicht vorhanden)
//   +tb_rpt=                "<gap> <strobe> <datensaetze> <bits_ein> <bits_aus> <max. Takte je
//                           Block> <Bloecke mit Takte != len+1>"
//   +gap_mode=0|1|2         0 = in_valid dauernd, 1 = Pseudozufallsluecken (LFSR),
//                           2 = ein Bit je smp_stb (hnap_tb_strobe, +hnap_strobe_mode=0|1)
//   +force_punct=0|1        nur fuer Negativproben: Rate fest statt aus der Kopfzeile
// Exit-Code 0 nur ohne jede Abweichung.
`timescale 1ns/1ps
`default_nettype none

module tb_ap11;
    parameter NF        = 10;
    parameter DEPTH_IN  = 131072;
    parameter DEPTH_OUT = 262144;
    parameter REC_DEPTH = 256;

    localparam F_LEN  = 1;
    localparam F_KIND = 4;
    localparam F_MCS  = 6;

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [3:0]  stim_mem [0:DEPTH_IN];
    reg [31:0] sidx_mem [0:REC_DEPTH*NF];
    reg [31:0] eidx_mem [0:REC_DEPTH*NF];
    reg [8*1024-1:0] stim_hex_file;
    reg [8*1024-1:0] stim_idx_file;
    reg [8*1024-1:0] exp_idx_file;
    reg [8*1024-1:0] out_file;
    reg [8*1024-1:0] len_rpt_file;
    reg [8*1024-1:0] tb_rpt_file;
    integer gap_mode;
    integer force_punct;
    integer n_stim;
    integer n_sidx;
    integer n_eidx;
    integer n_rec;
    integer i;
    integer f;
    integer sum;
    integer fo_out;
    integer fo_len;
    integer fo_rpt;

    // Eingangsseite
    integer in_rec;        // laufender Datensatz
    integer in_k;          // Bit im Datensatz
    integer in_pos;        // Bit in der Datei
    // Ausgangsseite
    integer o_rec;
    integer o_cnt;
    integer n_out;
    integer errors;
    integer blk_cyc;
    integer blk_cyc_max;
    integer blk_cyc_off;   // Bloecke mit Takte != len + 1
    reg     blk_run;
    reg     last_seen;
    reg     closing;
    reg     done_r;
    reg [15:0] lfsr;
    reg     stb_gate;

    wire        smp_stb;
    wire [31:0] smp_cnt;
    wire [31:0] stb_mode;
    wire        in_ready;
    wire        out_valid;
    wire        out_bit;
    wire [12:0] out_idx;
    wire        out_last;
    wire        busy;
    wire        dut_done;
    wire [12:0] out_len;
    wire        cmp_finished;
    wire [31:0] cmp_n;
    wire [31:0] cmp_err;

    wire        in_act   = !rst && (in_rec < n_rec);
    wire        gate     = (gap_mode == 0) ? 1'b1 :
                           (gap_mode == 1) ? lfsr[0] : stb_gate;
    wire        in_valid = in_act && gate;
    wire [3:0]  stim_w   = stim_mem[in_pos];
    wire        in_bit   = stim_w[0];
    wire [31:0] in_len   = sidx_mem[in_rec*NF + F_LEN];
    wire [31:0] in_kind  = sidx_mem[in_rec*NF + F_KIND];
    wire [31:0] in_mcs   = sidx_mem[in_rec*NF + F_MCS];
    wire        in_last  = (in_k == in_len - 1);
    // D09 §8.7: Datenslots (dlslot = 0, ulslot = 3) mit MCS 1, 3, 5 sind r = 3/4
    wire        punct_h  = (in_kind == 32'd0 || in_kind == 32'd3) && in_mcs[0] && !in_mcs[31];
    wire        punct    = (force_punct == 0) ? 1'b0 :
                           (force_punct == 1) ? 1'b1 : punct_h;
    wire        take     = in_valid && in_ready;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(gap_mode == 2),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    hnap_conv_enc u_dut (
        .clk(clk), .rst(rst), .punct(punct),
        .in_valid(in_valid), .in_ready(in_ready), .in_bit(in_bit), .in_last(in_last),
        .out_valid(out_valid), .out_bit(out_bit), .out_idx(out_idx), .out_last(out_last),
        .busy(busy), .done(dut_done), .out_len(out_len)
    );

    hnap_tb_cmp #(
        .NAME("cmp"), .WIDTH(4), .DEPTH(DEPTH_OUT), .SIGNED(0)
    ) u_cmp (
        .clk(clk), .rst(rst), .valid(out_valid), .data({3'b000, out_bit}), .done(done_r),
        .finished(cmp_finished), .n_cmp(cmp_n), .n_err(cmp_err)
    );

    initial begin
        if (!$value$plusargs("stim_hex=%s", stim_hex_file)) $fatal(1, "tb_ap11: +stim_hex= fehlt");
        if (!$value$plusargs("stim_idx=%s", stim_idx_file)) $fatal(1, "tb_ap11: +stim_idx= fehlt");
        if (!$value$plusargs("exp_idx=%s", exp_idx_file))   $fatal(1, "tb_ap11: +exp_idx= fehlt");
        if (!$value$plusargs("out_file=%s", out_file))      $fatal(1, "tb_ap11: +out_file= fehlt");
        if (!$value$plusargs("len_rpt=%s", len_rpt_file))   $fatal(1, "tb_ap11: +len_rpt= fehlt");
        if (!$value$plusargs("tb_rpt=%s", tb_rpt_file))     $fatal(1, "tb_ap11: +tb_rpt= fehlt");
        if (!$value$plusargs("gap_mode=%d", gap_mode))       gap_mode = 0;
        if (!$value$plusargs("force_punct=%d", force_punct)) force_punct = -1;
        if (gap_mode < 0 || gap_mode > 2) $fatal(1, "tb_ap11: +gap_mode muss 0, 1 oder 2 sein");
        for (i = 0; i <= DEPTH_IN; i = i + 1) stim_mem[i] = 4'bxxxx;
        for (i = 0; i <= REC_DEPTH*NF; i = i + 1) begin
            sidx_mem[i] = 32'hxxxxxxxx;
            eidx_mem[i] = 32'hxxxxxxxx;
        end
        $readmemh(stim_hex_file, stim_mem);
        $readmemh(stim_idx_file, sidx_mem);
        $readmemh(exp_idx_file, eidx_mem);
        n_stim = 0;
        while (n_stim <= DEPTH_IN && (^stim_mem[n_stim]) !== 1'bx) n_stim = n_stim + 1;
        n_sidx = 0;
        while (n_sidx <= REC_DEPTH*NF && (^sidx_mem[n_sidx]) !== 1'bx) n_sidx = n_sidx + 1;
        n_eidx = 0;
        while (n_eidx <= REC_DEPTH*NF && (^eidx_mem[n_eidx]) !== 1'bx) n_eidx = n_eidx + 1;
        if (n_stim == 0 || n_stim > DEPTH_IN || n_sidx == 0 || n_sidx > REC_DEPTH*NF)
            $fatal(1, "tb_ap11: Stimulus leer oder zu gross");
        if (n_sidx % NF != 0 || n_eidx != n_sidx)
            $fatal(1, "tb_ap11: Indexdateien passen nicht (stim %0d, soll %0d Worte, NF=%0d)",
                   n_sidx, n_eidx, NF);
        n_rec = n_sidx / NF;
        sum = 0;
        for (i = 0; i < n_rec; i = i + 1) begin
            if (sidx_mem[i*NF] != sum)
                $fatal(1, "tb_ap11: Stimulus-Index Datensatz %0d Offset falsch", i);
            if (sidx_mem[i*NF + F_LEN] == 32'd0)
                $fatal(1, "tb_ap11: leerer Datensatz %0d", i);
            sum = sum + sidx_mem[i*NF + F_LEN];
            // Stimulus- und Sollwertdatei muessen dieselben Datensaetze fuehren
            for (f = 2; f < NF; f = f + 1)
                if (sidx_mem[i*NF + f] !== eidx_mem[i*NF + f])
                    $fatal(1, "tb_ap11: Kopfzeile Datensatz %0d Feld %0d verschieden", i, f);
        end
        if (sum != n_stim)
            $fatal(1, "tb_ap11: Index deckt %0d Bits, Datei hat %0d", sum, n_stim);
        fo_out = $fopen(out_file, "w");
        fo_len = $fopen(len_rpt_file, "w");
        if (fo_out == 0 || fo_len == 0) $fatal(1, "tb_ap11: Ausgabedatei nicht schreibbar");
        in_rec = 0; in_k = 0; in_pos = 0;
        o_rec = 0; o_cnt = 0; n_out = 0; errors = 0;
        blk_cyc = 0; blk_cyc_max = 0; blk_cyc_off = 0;
        blk_run = 1'b0; last_seen = 1'b0; closing = 1'b0; done_r = 1'b0;
        lfsr = 16'hace1; stb_gate = 1'b0;
        rst = 1'b1; rst_cnt = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8) rst <= 1'b0;
        else                 rst_cnt <= rst_cnt + 4'd1;
    end

    // Watchdog in Takten: je Eingangsbit hoechstens 391 Takte (Strobe-Betrieb) + Reserve
    integer wd;
    initial wd = 0;
    always @(posedge clk) begin
        wd = wd + 1;
        if (wd > n_stim * 800 + 200000) begin
            $display("HNAP_TB_RESULT tb_ap11 FAIL Watchdog");
            $fatal(1, "tb_ap11: Watchdog");
        end
    end

    // Eingangsseite
    always @(posedge clk) begin
        if (!rst) begin
            lfsr <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            if (smp_stb) stb_gate <= 1'b1;
            if (take) begin
                stb_gate <= smp_stb;
                // nichtblockierend: der Pruefling tastet in_bit/in_last an derselben Flanke ab
                in_pos <= in_pos + 1;
                if (in_last) begin
                    in_rec <= in_rec + 1;
                    in_k   <= 0;
                end else
                    in_k <= in_k + 1;
            end
        end
    end

    // Ausgangsseite: Reihenfolge, Laengen, Blockdauer
    always @(posedge clk) begin
        done_r <= 1'b0;
        if (!rst && !closing) begin
            if (blk_run) blk_cyc = blk_cyc + 1;
            if (out_valid) begin
                $fwrite(fo_out, "B %b %0d %b\n", out_bit, out_idx, out_last);
                if (last_seen || o_rec >= n_rec) begin
                    errors = errors + 1;
                    $display("tb_ap11: Codebit nach out_last (Datensatz %0d)", o_rec);
                end
                if (out_idx !== o_cnt[12:0]) begin
                    errors = errors + 1;
                    $display("tb_ap11: out_idx=%0d, erwartet %0d (Datensatz %0d)", out_idx, o_cnt, o_rec);
                end
                o_cnt = o_cnt + 1;
                n_out = n_out + 1;
                if (out_last) begin
                    last_seen = 1'b1;
                    if (o_cnt != eidx_mem[o_rec*NF + F_LEN]) begin
                        errors = errors + 1;
                        $display("tb_ap11: out_last nach %0d Bits, Soll %0d (Datensatz %0d)",
                                 o_cnt, eidx_mem[o_rec*NF + F_LEN], o_rec);
                    end
                end
            end
            if (dut_done) begin
                $fwrite(fo_out, "D %0d\n", out_len);
                if (!last_seen || o_rec >= n_rec ||
                    {19'd0, out_len} !== eidx_mem[o_rec*NF + F_LEN] ||
                    o_cnt != eidx_mem[o_rec*NF + F_LEN]) begin
                    errors = errors + 1;
                    $display("tb_ap11: Blockende Datensatz %0d: out_len=%0d gezaehlt=%0d Soll=%0d last=%b",
                             o_rec, out_len, o_cnt, eidx_mem[o_rec*NF + F_LEN], last_seen);
                end
                if (sidx_mem[o_rec*NF + F_MCS][31])
                    $fwrite(fo_len, "%0d - %0d %0d\n", sidx_mem[o_rec*NF + F_KIND],
                            sidx_mem[o_rec*NF + F_LEN], out_len);
                else
                    $fwrite(fo_len, "%0d %0d %0d %0d\n", sidx_mem[o_rec*NF + F_KIND],
                            sidx_mem[o_rec*NF + F_MCS], sidx_mem[o_rec*NF + F_LEN], out_len);
                if (blk_cyc > blk_cyc_max) blk_cyc_max = blk_cyc;
                if (blk_cyc != {19'd0, out_len} + 32'd1) blk_cyc_off = blk_cyc_off + 1;
                blk_run   = 1'b0;
                last_seen = 1'b0;
                o_cnt     = 0;
                o_rec     = o_rec + 1;
                if (o_rec == n_rec) begin
                    done_r  <= 1'b1;
                    closing <= 1'b1;
                end
            end
            // Blockanfang (nach der done-Auswertung: done und das erste Bit des naechsten
            // Blocks koennen im selben Takt sichtbar sein)
            if (take && !busy) begin
                if (blk_run) begin
                    errors = errors + 1;
                    $display("tb_ap11: neuer Block vor done (Datensatz %0d)", o_rec);
                end
                blk_run = 1'b1;
                blk_cyc = 0;
            end
        end
        if (cmp_finished) begin
            $fclose(fo_out);
            $fclose(fo_len);
            fo_rpt = $fopen(tb_rpt_file, "w");
            if (fo_rpt == 0) $fatal(1, "tb_ap11: +tb_rpt nicht schreibbar");
            $fwrite(fo_rpt, "%0d %0d %0d %0d %0d %0d %0d\n", gap_mode,
                    (gap_mode == 2) ? stb_mode : 32'd0, o_rec, in_pos, n_out, blk_cyc_max, blk_cyc_off);
            $fclose(fo_rpt);
            if (errors != 0 || in_pos != n_stim || cmp_n != n_out || cmp_err != 32'd0 || busy) begin
                $display("HNAP_TB_RESULT tb_ap11 FAIL fehler=%0d bits_ein=%0d/%0d bits_aus=%0d",
                         errors, in_pos, n_stim, n_out);
                $fatal(1, "tb_ap11: Protokollfehler");
            end
            // Budget: ohne Wartezeiten der Quelle genau len + 1 Takte je Block
            if (gap_mode == 0 && blk_cyc_off != 0) begin
                $display("HNAP_TB_RESULT tb_ap11 FAIL Blockdauer: %0d Bloecke != len+1 Takte", blk_cyc_off);
                $fatal(1, "tb_ap11: Blockdauer");
            end
            $display("HNAP_TB_RESULT tb_ap11 PASS gap=%0d datensaetze=%0d bits_ein=%0d bits_aus=%0d max_takte=%0d",
                     gap_mode, o_rec, in_pos, n_out, blk_cyc_max);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, stim_w[3:1], in_mcs[30:1]};
endmodule

`default_nettype wire
