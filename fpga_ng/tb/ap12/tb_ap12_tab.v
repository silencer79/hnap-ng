// tb_ap12_tab.v - vollstaendiger Tabellenvergleich von rtl/hnap_ilv_rom.v (AP-12), Ebene A
//
// Liest ueber BEIDE Leseports gleichzeitig alle 16 104 Eintraege und vergleicht sie mit den
// Tabellen der C-Referenz REF/vectors/tables/intlv_perm_mcs0..6.txt (ap12_prep.py tab haengt
// sie hintereinander, vec2hex.py macht daraus .hex/.idx):
//   Port a: MCS 0..6, i aufsteigend                 Sollwerte +ac_exp= (aufsteigende Datei)
//   Port b: MCS 6..0, i absteigend (len-1 .. 0)     Sollwerte +bc_exp= (umgekehrte Datei)
// Die Leseadressen (mcs, i) kommen aus dem Index der Sollwertdateien (Laenge je MCS), der
// Tabellenwert ausschliesslich aus dem ROM.
//
// Zusaetzlich:
//   - Latenz 1 und Halten: nach einem Takt ohne x_en darf sich x_tab nicht aendern
//   - je MCS ist die Tabelle eine Permutation von 0 .. len-1 (jeder Wert genau einmal)
//   - MCS 1, 3, 5 (ungerade Bytezahl): tab[i] = i fuer die letzten 8 Bits (je Port 24 Pruefungen)
//   - Summe der Laengen vor MCS m = Wort m von rtl/rom/ilv_base.hex (+base_file=), Wort 7 = Summe
//
// Plusargs: +a_hex= +a_idx= +ac_exp= [+ac_rpt=]  +b_hex= +b_idx= +bc_exp= [+bc_rpt=]
//           +base_file=  +tb_rpt=  +gap_mode=0|1|2 (wie tb_ap12.v)
`timescale 1ns/1ps
`default_nettype none

module tb_ap12_tab;
    parameter NF    = 10;
    parameter DEPTH = 32768;
`ifdef AP12_ROM
    parameter ROM_FILE = `AP12_ROM;
`else
    parameter ROM_FILE = "ilv_tab.hex";
`endif

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [15:0] base_mem [0:8];
    reg        seen_a   [0:32767];      // {mcs, wert}
    reg        seen_b   [0:32767];
    reg [8*1024-1:0] base_file;
    reg [8*1024-1:0] tb_rpt_file;
    integer gap_mode;
    integer i;
    integer fo_rpt;
    integer errors;
    integer cycles;
    integer n_a;
    integer n_b;
    integer odd_a;
    integer odd_b;
    integer hold_a;
    integer hold_b;
    integer base_chk;
    integer sum_a;

    reg [15:0] lfsr;
    reg        a_tok;
    reg        b_tok;
    reg [4:0]  stb_sr;

    wire        smp_stb;
    wire [31:0] smp_cnt;
    wire [31:0] stb_mode;

    wire a_gate = (gap_mode == 0) ? 1'b1 : (gap_mode == 1) ? lfsr[0] : a_tok;
    wire b_gate = (gap_mode == 0) ? 1'b1 : (gap_mode == 1) ? (lfsr[5] ^ lfsr[9]) : b_tok;

    wire             af_valid;
    wire [11:0]      af_data;
    wire [11:0]      af_k;
    wire             af_last;
    wire [2:0]       af_mcs;
    wire [31:0]      af_len;
    wire [NF*32-1:0] af_fields;
    wire [31:0]      af_rec;
    wire             af_done;
    wire [31:0]      af_nrec;
    wire [31:0]      af_nwords;
    wire             bf_valid;
    wire [11:0]      bf_data;
    wire [11:0]      bf_k;
    wire             bf_last;
    wire [2:0]       bf_mcs;
    wire [31:0]      bf_len;
    wire [NF*32-1:0] bf_fields;
    wire [31:0]      bf_rec;
    wire             bf_done;
    wire [31:0]      bf_nrec;
    wire [31:0]      bf_nwords;

    wire        a_en  = af_valid;
    wire [2:0]  a_mcs = af_mcs;
    wire [11:0] a_i   = af_k;
    wire        b_en  = bf_valid;
    wire [2:0]  b_mcs = bf_mcs;
    wire [31:0] b_i_w = bf_len - 32'd1 - {20'd0, bf_k};
    wire [11:0] b_i   = b_i_w[11:0];
    wire [11:0] a_tab;
    wire [11:0] b_tab;

    reg         a_en_d;
    reg [2:0]   a_mcs_d;
    reg [11:0]  a_i_d;
    reg [31:0]  a_len_d;
    reg [11:0]  a_tab_d;
    reg         a_any;
    reg         b_en_d;
    reg [2:0]   b_mcs_d;
    reg [11:0]  b_i_d;
    reg [31:0]  b_len_d;
    reg [11:0]  b_tab_d;
    reg         b_any;
    reg         a_done_r;
    reg         b_done_r;
    reg         a_closed;
    reg         b_closed;

    wire        ac_finished;
    wire [31:0] ac_n;
    wire [31:0] ac_err;
    wire        bc_finished;
    wire [31:0] bc_n;
    wire [31:0] bc_err;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(gap_mode == 2),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    ap12_feed #(.NAME("a"), .WIDTH(12), .DEPTH(DEPTH), .REC_DEPTH(16), .NF(NF),
                .DATA_ONLY(0), .MCS_SRC(0)) u_af (
        .clk(clk), .rst(rst), .gate(a_gate), .ready(1'b1),
        .valid(af_valid), .data(af_data), .k(af_k), .last(af_last), .mcs(af_mcs),
        .len(af_len), .fields(af_fields), .rec(af_rec), .done(af_done),
        .n_rec_o(af_nrec), .n_words_o(af_nwords)
    );

    ap12_feed #(.NAME("b"), .WIDTH(12), .DEPTH(DEPTH), .REC_DEPTH(16), .NF(NF),
                .DATA_ONLY(0), .MCS_SRC(0)) u_bf (
        .clk(clk), .rst(rst), .gate(b_gate), .ready(1'b1),
        .valid(bf_valid), .data(bf_data), .k(bf_k), .last(bf_last), .mcs(bf_mcs),
        .len(bf_len), .fields(bf_fields), .rec(bf_rec), .done(bf_done),
        .n_rec_o(bf_nrec), .n_words_o(bf_nwords)
    );

    hnap_ilv_rom #(.TAB_FILE(ROM_FILE)) u_dut (
        .clk(clk),
        .a_en(a_en), .a_mcs(a_mcs), .a_i(a_i), .a_tab(a_tab),
        .b_en(b_en), .b_mcs(b_mcs), .b_i(b_i), .b_tab(b_tab)
    );

    hnap_tb_cmp #(.NAME("ac"), .WIDTH(12), .DEPTH(DEPTH), .SIGNED(0)) u_ac (
        .clk(clk), .rst(rst), .valid(a_en_d), .data(a_tab), .done(a_done_r),
        .finished(ac_finished), .n_cmp(ac_n), .n_err(ac_err)
    );

    hnap_tb_cmp #(.NAME("bc"), .WIDTH(12), .DEPTH(DEPTH), .SIGNED(0)) u_bc (
        .clk(clk), .rst(rst), .valid(b_en_d), .data(b_tab), .done(b_done_r),
        .finished(bc_finished), .n_cmp(bc_n), .n_err(bc_err)
    );

    initial begin
        if (!$value$plusargs("base_file=%s", base_file)) $fatal(1, "tb_ap12_tab: +base_file= fehlt");
        if (!$value$plusargs("tb_rpt=%s", tb_rpt_file))  $fatal(1, "tb_ap12_tab: +tb_rpt= fehlt");
        if (!$value$plusargs("gap_mode=%d", gap_mode)) gap_mode = 0;
        if (gap_mode < 0 || gap_mode > 2) $fatal(1, "tb_ap12_tab: +gap_mode muss 0, 1 oder 2 sein");
        for (i = 0; i <= 8; i = i + 1) base_mem[i] = 16'hxxxx;
        $readmemh(base_file, base_mem);
        if ((^base_mem[7]) === 1'bx || (^base_mem[8]) !== 1'bx)
            $fatal(1, "tb_ap12_tab: ilv_base.hex hat nicht genau 8 Worte");
        for (i = 0; i < 32768; i = i + 1) begin
            seen_a[i] = 1'b0;
            seen_b[i] = 1'b0;
        end
        errors = 0; cycles = 0; n_a = 0; n_b = 0; odd_a = 0; odd_b = 0; hold_a = 0; hold_b = 0;
        base_chk = 0; sum_a = 0;
        lfsr = 16'h1d0f; a_tok = 1'b0; b_tok = 1'b0; stb_sr = 5'd0;
        a_en_d = 1'b0; b_en_d = 1'b0; a_any = 1'b0; b_any = 1'b0;
        a_mcs_d = 3'd0; a_i_d = 12'd0; a_len_d = 32'd0; a_tab_d = 12'd0;
        b_mcs_d = 3'd0; b_i_d = 12'd0; b_len_d = 32'd0; b_tab_d = 12'd0;
        a_done_r = 1'b0; b_done_r = 1'b0; a_closed = 1'b0; b_closed = 1'b0;
        rst = 1'b1; rst_cnt = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8) rst <= 1'b0;
        else                 rst_cnt <= rst_cnt + 4'd1;
    end

    always @(posedge clk) begin
        cycles = cycles + 1;
        if (cycles > 16104 * 1000 + 400000) begin
            $display("HNAP_TB_RESULT tb_ap12_tab FAIL Watchdog");
            $fatal(1, "tb_ap12_tab: Watchdog");
        end
    end

    always @(posedge clk) begin
        if (!rst) begin
            lfsr   <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            stb_sr <= {stb_sr[3:0], smp_stb};
            if (af_valid)  a_tok <= 1'b0;
            if (smp_stb)   a_tok <= 1'b1;
            if (bf_valid)  b_tok <= 1'b0;
            if (stb_sr[4]) b_tok <= 1'b1;
        end
    end

    // Port a
    always @(posedge clk) begin
        a_done_r <= 1'b0;
        if (!rst) begin
            a_en_d  <= a_en;
            a_mcs_d <= a_mcs;
            a_i_d   <= a_i;
            a_len_d <= af_len;
            a_tab_d <= a_tab;
            if (a_en) begin
                // Basisadresse: Summe der Laengen der vorangehenden MCS (aus den C-Tabellen)
                if (af_k == 12'd0) begin
                    base_chk = base_chk + 1;
                    if ({16'd0, base_mem[{1'b0, a_mcs}]} !== sum_a) begin
                        errors = errors + 1;
                        $display("tb_ap12_tab: ilv_base[%0d]=%0d, Summe der Laengen %0d",
                                 a_mcs, base_mem[{1'b0, a_mcs}], sum_a);
                    end
                    sum_a = sum_a + af_len;
                end
            end
            if (a_en_d) begin
                a_any <= 1'b1;
                n_a = n_a + 1;
                if ((^a_tab) === 1'bx || {20'd0, a_tab} >= a_len_d || seen_a[{a_mcs_d, a_tab}]) begin
                    errors = errors + 1;
                    if (errors < 8)
                        $display("tb_ap12_tab: Port a MCS %0d i=%0d: Wert %0d ausserhalb oder doppelt",
                                 a_mcs_d, a_i_d, a_tab);
                end else
                    seen_a[{a_mcs_d, a_tab}] <= 1'b1;
                if (a_mcs_d[0] && {20'd0, a_i_d} + 32'd8 >= a_len_d) begin
                    odd_a = odd_a + 1;
                    if (a_tab !== a_i_d) begin
                        errors = errors + 1;
                        $display("tb_ap12_tab: Port a MCS %0d: tab[%0d]=%0d, letztes Byte bleibt nicht",
                                 a_mcs_d, a_i_d, a_tab);
                    end
                end
            end else if (a_any) begin
                hold_a = hold_a + 1;
                if (a_tab !== a_tab_d) begin
                    errors = errors + 1;
                    if (errors < 8) $display("tb_ap12_tab: Port a aendert sich ohne a_en");
                end
            end
            if (af_done && !a_en_d && !a_closed) begin
                a_done_r <= 1'b1;
                a_closed <= 1'b1;
            end
        end
    end

    // Port b
    always @(posedge clk) begin
        b_done_r <= 1'b0;
        if (!rst) begin
            b_en_d  <= b_en;
            b_mcs_d <= b_mcs;
            b_i_d   <= b_i;
            b_len_d <= bf_len;
            b_tab_d <= b_tab;
            if (b_en_d) begin
                b_any <= 1'b1;
                n_b = n_b + 1;
                if ((^b_tab) === 1'bx || {20'd0, b_tab} >= b_len_d || seen_b[{b_mcs_d, b_tab}]) begin
                    errors = errors + 1;
                    if (errors < 8)
                        $display("tb_ap12_tab: Port b MCS %0d i=%0d: Wert %0d ausserhalb oder doppelt",
                                 b_mcs_d, b_i_d, b_tab);
                end else
                    seen_b[{b_mcs_d, b_tab}] <= 1'b1;
                if (b_mcs_d[0] && {20'd0, b_i_d} + 32'd8 >= b_len_d) begin
                    odd_b = odd_b + 1;
                    if (b_tab !== b_i_d) begin
                        errors = errors + 1;
                        $display("tb_ap12_tab: Port b MCS %0d: tab[%0d]=%0d, letztes Byte bleibt nicht",
                                 b_mcs_d, b_i_d, b_tab);
                    end
                end
            end else if (b_any) begin
                hold_b = hold_b + 1;
                if (b_tab !== b_tab_d) begin
                    errors = errors + 1;
                    if (errors < 8) $display("tb_ap12_tab: Port b aendert sich ohne b_en");
                end
            end
            if (bf_done && !b_en_d && !b_closed) begin
                b_done_r <= 1'b1;
                b_closed <= 1'b1;
            end
        end
    end

    always @(posedge clk) begin
        if (ac_finished && bc_finished) begin
            if ({16'd0, base_mem[7]} !== sum_a) begin
                errors = errors + 1;
                $display("tb_ap12_tab: ilv_base[7]=%0d, Summe aller Laengen %0d", base_mem[7], sum_a);
            end
            fo_rpt = $fopen(tb_rpt_file, "w");
            if (fo_rpt == 0) $fatal(1, "tb_ap12_tab: +tb_rpt nicht schreibbar");
            // gap strobe | worte_a worte_b | mcs_a mcs_b | ungerade_a ungerade_b | halten_a halten_b
            //            | basis_pruef summe | fehler takte
            $fwrite(fo_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
                    gap_mode, (gap_mode == 2) ? stb_mode : 32'd0, n_a, n_b, af_nrec, bf_nrec,
                    odd_a, odd_b, hold_a, hold_b, base_chk, sum_a, errors, cycles);
            $fclose(fo_rpt);
            if (errors != 0 || n_a != af_nwords || n_b != bf_nwords || ac_n != n_a || bc_n != n_b ||
                ac_err != 32'd0 || bc_err != 32'd0 || af_nrec != 32'd7 || bf_nrec != 32'd7 ||
                base_chk != 7 || odd_a != 24 || odd_b != 24) begin
                $display("HNAP_TB_RESULT tb_ap12_tab FAIL fehler=%0d a=%0d b=%0d ungerade=%0d/%0d",
                         errors, n_a, n_b, odd_a, odd_b);
                $fatal(1, "tb_ap12_tab: Pruefung fehlgeschlagen");
            end
            $display("HNAP_TB_RESULT tb_ap12_tab PASS gap=%0d a=%0d b=%0d ungerade=%0d/%0d halten=%0d/%0d",
                     gap_mode, n_a, n_b, odd_a, odd_b, hold_a, hold_b);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, af_data, bf_data, af_last, bf_last, af_fields, bf_fields,
                       af_rec, bf_rec, b_i_w[31:12], 1'b0};
endmodule

`default_nettype wire
