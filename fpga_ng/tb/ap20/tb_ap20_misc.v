// tb_ap20_misc.v - gerichtete Pruefungen AP-20 ausserhalb der Vektorlaeufe
//
// Sollwerte sind die dokumentierten Goldens der C-Referenz (ARCH §6.4, D09 §10 Nr. 5/6, §9.3):
//   DLCTRL    Nibbles 2 2 2 0 | 10 8 6 13 | 9 12  -> 22 02 8a d6 c9 + CRC8 57 -> gescrambelt 96 68 01 13 7d 3d
//   Sync-Info 80 80 -> CRC8 6c -> gescrambelt 34 ea e7
//   Assoc.Req 07 00 -> CRC8 e6 (kein Scrambler)
// und Schnittstellen-Eigenschaften:
//   T1 unzulaessige Auftraege (kind 6, 7; Datenslot mit mcs 7): done + err, kein Schreibzugriff
//   T2 Goldens; src_* duerfen sich nach der Annahme aendern; Auftrag direkt nach done
//   T3 Mapper: sym_en = 0 -> keine Zelle; DLCTRL 32 + 24 Zellen, danach keine mehr;
//      sym_start waehrend sym_busy -> sym_ovr, laufendes Symbol unveraendert
//   T4 rst mitten im Auftrag: danach wieder bereit, Golden unveraendert
//   T5 ULCTRL 0 und 1 liegen in getrennten Bereichen des Bitspeichers: ULCTRL 1 zu codieren
//      veraendert die Zellen von ULCTRL 0 nicht; beide Kanaele liefern verschiedene Zellen;
//      Bytes am Codierer = Registerwert (Byte n = Bits [8n+7:8n], keine CRC, kein Scrambler)
// Exit-Code != 0 ($fatal) bei jeder Abweichung; +out=<datei> bekommt "PASS <pruefungen>".
`timescale 1ns/1ps
`default_nettype none

module tb_ap20_misc;
    parameter ROM_DIR  = "../../rtl/rom/";
    parameter CROM_DIR = "../../rtl/rom/";       // FMT_M1-ROMs, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    reg         job_valid = 1'b0;
    wire        job_ready;
    reg  [2:0]  job_kind = 3'd0;
    reg  [2:0]  job_mcs = 3'd0;
    reg  [39:0] r_assign = 40'd0;
    reg  [15:0] r_syncinfo = 16'd0;
    reg  [15:0] r_rach = 16'd0;
    reg  [23:0] r_ulctrl = 24'd0;
    reg  [1:0]  job_slot = 2'd0;
    wire        txm_en;
    wire        unused_txm_par;
    wire [1:0]  unused_txm_slot;
    wire [8:0]  unused_txm_idx;
    wire        ilv_en;
    wire [2:0]  ilv_mcs;
    wire [11:0] ilv_i;
    wire [11:0] ilv_tab;
    wire [11:0] unused_ilv_b;
    wire        br_en;
    wire [13:0] br_addr;
    wire        br_bit;
    wire        cod_busy;
    wire        cod_done;
    wire        cod_err;
    wire [12:0] cod_len;
    wire        mon_pre_valid;
    wire [7:0]  mon_pre_byte;
    wire        mon_enc_valid;
    wire [7:0]  mon_enc_byte;
    wire        mon_bw_en;
    wire [13:0] unused_mon_bw_addr;
    wire        unused_mon_bw_bit;
    wire [12:0] unused_mon_bw_idx;

    hnap_ilv_rom #(.TAB_FILE({ROM_DIR, "ilv_tab.hex"})) u_ilv (
        .clk(clk), .a_en(ilv_en), .a_mcs(ilv_mcs), .a_i(ilv_i), .a_tab(ilv_tab),
        .b_en(1'b0), .b_mcs(3'd0), .b_i(12'd0), .b_tab(unused_ilv_b)
    );

    hnap_tx_coder u_coder (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_kind(job_kind), .job_mcs(job_mcs),
        .job_par(1'b0), .job_slot(job_slot),
        .src_assign(r_assign), .src_syncinfo(r_syncinfo), .src_rach(r_rach), .src_ulctrl(r_ulctrl),
        .txm_en(txm_en), .txm_par(unused_txm_par), .txm_slot(unused_txm_slot), .txm_idx(unused_txm_idx),
        .txm_valid(1'b0), .txm_byte(8'd0),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .br_en(br_en), .br_addr(br_addr), .br_bit(br_bit),
        .busy(cod_busy), .done(cod_done), .err(cod_err), .done_len(cod_len),
        .mon_pre_valid(mon_pre_valid), .mon_pre_byte(mon_pre_byte),
        .mon_enc_valid(mon_enc_valid), .mon_enc_byte(mon_enc_byte),
        .mon_bw_en(mon_bw_en), .mon_bw_addr(unused_mon_bw_addr), .mon_bw_bit(unused_mon_bw_bit),
        .mon_bw_idx(unused_mon_bw_idx)
    );

    reg         sym_start = 1'b0;
    reg  [11:0] sym_ent = 12'd0;
    reg         sym_en = 1'b0;
    reg         sym_first = 1'b0;
    reg  [2:0]  sym_kind = 3'd0;
    reg  [1:0]  sym_slot = 2'd0;
    wire        sym_busy;
    wire        sym_done;
    wire        sym_ovr;
    wire [5:0]  sym_ncell;
    wire [9:0]  ch_ncell;
    wire        cell_valid;
    wire [5:0]  unused_cell_bin;
    wire [19:0] unused_cell_i;
    wire [19:0] unused_cell_q;
    wire [7:0]  cell_sym;
    wire [1:0]  unused_cell_mod;

    hnap_mapper #(
        .QPSK_FILE({CROM_DIR, "const_qpsk_s20p8.hex"}), .QAM16_FILE({CROM_DIR, "const_qam16_s20p8.hex"}),
        .QAM64_FILE({CROM_DIR, "const_qam64_s20p8.hex"}), .QAM256_FILE({CROM_DIR, "const_qam256_s20p8.hex"}),
        .S0_FILE({ROM_DIR, "s0_sign.hex"}), .S1_FILE({ROM_DIR, "s1_sign.hex"})
    ) u_mapper (
        .clk(clk), .rst(rst),
        .sym_start(sym_start), .sym_ent(sym_ent), .sym_en(sym_en), .sym_first(sym_first),
        .sym_kind(sym_kind), .sym_mcs(3'd0), .sym_slot(sym_slot),
        .sym_busy(sym_busy), .sym_done(sym_done), .sym_ovr(sym_ovr), .sym_ncell(sym_ncell),
        .ch_ncell(ch_ncell),
        .br_en(br_en), .br_addr(br_addr), .br_bit(br_bit),
        .cell_valid(cell_valid), .cell_bin(unused_cell_bin), .cell_i(unused_cell_i), .cell_q(unused_cell_q),
        .cell_sym(cell_sym), .cell_mod(unused_cell_mod)
    );

    // ---- Mitschrift ----------------------------------------------------------------
    reg [7:0]  pre  [0:15];
    reg [7:0]  enc  [0:15];
    reg [7:0]  csym [0:127];
    reg [7:0]  cref [0:127];
    reg [7:0]  uref0 [0:31];
    reg [7:0]  uref1 [0:31];
    integer    ndiff;
    integer    n_pre = 0, n_enc = 0, n_bw = 0, n_txm = 0, n_cell = 0, n_ovr = 0, n_cdone = 0, n_cerr = 0;

    always @(posedge clk) begin
        if (mon_pre_valid) begin pre[n_pre[3:0]] = mon_pre_byte; n_pre = n_pre + 1; end
        if (mon_enc_valid) begin enc[n_enc[3:0]] = mon_enc_byte; n_enc = n_enc + 1; end
        if (mon_bw_en) n_bw = n_bw + 1;
        if (txm_en)    n_txm = n_txm + 1;
        if (cell_valid) begin csym[n_cell[6:0]] = cell_sym; n_cell = n_cell + 1; end
        if (sym_ovr)   n_ovr = n_ovr + 1;
        if (cod_done)  n_cdone = n_cdone + 1;
        if (cod_done && cod_err) n_cerr = n_cerr + 1;
    end

    integer nchk = 0;
    integer nbad = 0;
    integer i;
    integer f;
    reg [1023:0] out_file;

    task chk;
        input         cond;
        input [479:0] name;
        begin
            nchk = nchk + 1;
            if (!cond) begin
                nbad = nbad + 1;
                $display("tb_ap20_misc: FEHLER %0s", name);
            end
        end
    endtask

    task clr;
        begin
            n_pre = 0; n_enc = 0; n_bw = 0; n_txm = 0; n_cell = 0; n_ovr = 0; n_cdone = 0; n_cerr = 0;
        end
    endtask

    task job;                       // startet einen Auftrag und wartet auf done
        input [2:0] kind;
        input [2:0] mcs;
        begin
            job_kind = kind;
            job_mcs = mcs;
            job_valid = 1'b1;
            while (!job_ready) @(negedge clk);
            @(negedge clk);
            job_valid = 1'b0;
            while (!cod_done) @(negedge clk);
            @(negedge clk);
        end
    endtask

    task symjob;
        input [11:0] ent;
        input        en;
        input        first;
        input [2:0]  kind;
        input        disturb;       // sym_start mitten im Symbol wiederholen
        begin
            sym_ent = ent;
            sym_en = en;
            sym_first = first;
            sym_kind = kind;
            sym_start = 1'b1;
            @(negedge clk);
            sym_start = 1'b0;
            if (disturb) begin
                repeat (20) @(negedge clk);
                sym_ent = 12'h000;
                sym_first = 1'b1;
                sym_en = 1'b0;
                sym_start = 1'b1;
                @(negedge clk);
                sym_start = 1'b0;
            end
            while (!sym_done) @(negedge clk);
            @(negedge clk);
        end
    endtask

    initial begin
        if (!$value$plusargs("out=%s", out_file)) $fatal(1, "tb_ap20_misc: +out fehlt");
        repeat (8) @(negedge clk);
        rst = 1'b0;
        repeat (4) @(negedge clk);

        // ---- T1 unzulaessige Auftraege ----------------------------------------------
        clr;
        job(3'd6, 3'd0);
        job(3'd7, 3'd3);
        job(3'd0, 3'd7);
        job(3'd3, 3'd7);
        chk(n_cdone == 4 && n_cerr == 4, "T1 done+err je unzulaessigem Auftrag");
        chk(n_bw == 0 && n_txm == 0 && n_enc == 0, "T1 keine Zugriffe");
        chk(cod_len == 13'd0 && !cod_busy && job_ready, "T1 done_len 0, bereit");

        // ---- T2 Goldens -------------------------------------------------------------
        // DLCTRL: dl 2 2 2 0, ul 10 8 6 13, ulctrl 9 12 (dl_assign.txt sf 0)
        clr;
        r_assign = {4'd12, 4'd9, 4'd13, 4'd6, 4'd8, 4'd10, 4'd0, 4'd2, 4'd2, 4'd2};
        @(negedge clk);
        job(3'd1, 3'd0);
        chk(n_pre == 6 && pre[0] == 8'h22 && pre[1] == 8'h02 && pre[2] == 8'h8a && pre[3] == 8'hd6 &&
            pre[4] == 8'hc9 && pre[5] == 8'h57, "T2 DLCTRL vor dem Scrambler 22 02 8a d6 c9 57");
        chk(n_enc == 6 && enc[0] == 8'h96 && enc[1] == 8'h68 && enc[2] == 8'h01 && enc[3] == 8'h13 &&
            enc[4] == 8'h7d && enc[5] == 8'h3d, "T2 DLCTRL gescrambelt");
        chk(cod_len == 13'd112 && n_bw == 112 && n_cerr == 0, "T2 DLCTRL 112 Codebits");
        // Referenz der Zellen fuer T3: Symbolindizes des DLCTRL
        symjob(12'h328, 1'b1, 1'b1, 3'd1, 1'b0);
        symjob(12'h324, 1'b1, 1'b0, 3'd1, 1'b0);
        chk(n_cell == 56 && ch_ncell == 10'd56, "T2 DLCTRL 56 Zellen");
        for (i = 0; i < 56; i = i + 1) cref[i] = csym[i];

        // Sync-Info, Registerwert aendert sich direkt nach der Annahme
        clr;
        r_syncinfo = 16'h8080;
        @(negedge clk);
        job_kind = 3'd2;
        job_valid = 1'b1;
        while (!job_ready) @(negedge clk);
        @(negedge clk);
        job_valid = 1'b0;
        r_syncinfo = 16'h1234;
        r_assign = 40'hff_ffff_ffff;
        while (!cod_done) @(negedge clk);
        // Auftrag direkt im done-Takt: Association Request 07 00
        r_rach = 16'h0007;
        job_kind = 3'd5;
        job_valid = 1'b1;
        chk(job_ready, "T2 bereit im done-Takt");
        @(negedge clk);
        job_valid = 1'b0;
        r_rach = 16'hffff;
        chk(cod_busy, "T2 Folgeauftrag angenommen");
        chk(n_pre == 3 && pre[0] == 8'h80 && pre[1] == 8'h80 && pre[2] == 8'h6c, "T2 Sync-Info 80 80 6c");
        chk(n_enc == 3 && enc[0] == 8'h34 && enc[1] == 8'hea && enc[2] == 8'he7, "T2 Sync-Info 34 ea e7");
        chk(cod_len == 13'd64, "T2 Sync-Info 64 Codebits");
        while (!cod_done) @(negedge clk);
        @(negedge clk);
        chk(n_pre == 6 && pre[3] == 8'h07 && pre[4] == 8'h00 && pre[5] == 8'he6, "T2 RACH 07 00 e6");
        chk(n_enc == 6 && enc[3] == 8'h07 && enc[4] == 8'h00 && enc[5] == 8'he6, "T2 RACH ungescrambelt");
        chk(n_cdone == 2 && n_cerr == 0 && n_bw == 128, "T2 zwei Auftraege, 2 x 64 Codebits");

        // ---- T3 Mapper-Schnittstelle -------------------------------------------------
        clr;
        symjob(12'h328, 1'b0, 1'b1, 3'd1, 1'b0);
        chk(n_cell == 0 && sym_ncell == 6'd0, "T3 sym_en = 0: keine Zelle");
        symjob(12'h328, 1'b1, 1'b1, 3'd7, 1'b0);
        chk(n_cell == 0, "T3 kind 7: keine Zelle");
        symjob(12'h328, 1'b1, 1'b1, 3'd1, 1'b1);
        chk(n_cell == 32 && sym_ncell == 6'd32 && n_ovr == 1, "T3 Symbol 0: 32 Zellen trotz Stoerung, sym_ovr");
        symjob(12'h324, 1'b1, 1'b0, 3'd1, 1'b0);
        chk(n_cell == 56 && sym_ncell == 6'd24 && ch_ncell == 10'd56, "T3 Symbol 1: 24 Zellen");
        symjob(12'h324, 1'b1, 1'b0, 3'd1, 1'b0);
        chk(n_cell == 56 && sym_ncell == 6'd0, "T3 Kanal zu Ende: keine Zelle");
        ndiff = 0;
        for (i = 0; i < 56; i = i + 1)
            if (csym[i] !== cref[i]) ndiff = ndiff + 1;
        chk(ndiff == 0, "T3 Zellen trotz Stoerung gleich denen aus T2");
        symjob(12'h000, 1'b1, 1'b1, 3'd1, 1'b0);
        chk(n_cell == 56, "T3 Typ LEER: keine Zelle");
        symjob(12'h120, 1'b1, 1'b1, 3'd1, 1'b0);
        chk(n_cell == 56, "T3 Typ NUR_PILOT: keine Zelle");
        symjob(12'h410, 1'b1, 1'b1, 3'd1, 1'b0);
        chk(n_cell == 56 && !sym_busy, "T3 Typ S0A: keine Zelle");

        // ---- T4 rst mitten im Auftrag -------------------------------------------------
        clr;
        r_assign = {4'd12, 4'd9, 4'd13, 4'd6, 4'd8, 4'd10, 4'd0, 4'd2, 4'd2, 4'd2};
        job_kind = 3'd1;
        job_valid = 1'b1;
        while (!job_ready) @(negedge clk);
        @(negedge clk);
        job_valid = 1'b0;
        repeat (40) @(negedge clk);
        sym_ent = 12'h328; sym_en = 1'b1; sym_first = 1'b1; sym_kind = 3'd1; sym_start = 1'b1;
        @(negedge clk);
        sym_start = 1'b0;
        repeat (10) @(negedge clk);
        rst = 1'b1;
        repeat (3) @(negedge clk);
        rst = 1'b0;
        repeat (3) @(negedge clk);
        chk(job_ready && !cod_busy && !sym_busy, "T4 nach rst bereit");
        clr;
        job(3'd1, 3'd0);
        chk(n_enc == 6 && enc[0] == 8'h96 && enc[1] == 8'h68 && enc[2] == 8'h01 && enc[3] == 8'h13 &&
            enc[4] == 8'h7d && enc[5] == 8'h3d && cod_len == 13'd112, "T4 Golden nach rst");
        symjob(12'h328, 1'b1, 1'b1, 3'd1, 1'b0);
        symjob(12'h324, 1'b1, 1'b0, 3'd1, 1'b0);
        chk(n_cell == 56, "T4 56 Zellen nach rst");
        ndiff = 0;
        for (i = 0; i < 56; i = i + 1)
            if (csym[i] !== cref[i]) ndiff = ndiff + 1;
        chk(ndiff == 0, "T4 Zellen nach rst gleich denen aus T2");

        // ---- T5 ULCTRL-Bereiche ----------------------------------------------------------
        // Eintrag ULCTRL (type 8, pilot, first, last): 12'h82C, slot-Feld = ULCTRL-Nummer
        clr;
        r_ulctrl = 24'h123456;
        job_slot = 2'd0;
        @(negedge clk);
        job(3'd4, 3'd0);
        chk(n_pre == 3 && pre[0] == 8'h56 && pre[1] == 8'h34 && pre[2] == 8'h12 &&
            n_enc == 3 && enc[0] == 8'h56 && enc[1] == 8'h34 && enc[2] == 8'h12 && cod_len == 13'd64,
            "T5 ULCTRL 0: Bytes = Registerwert, 64 Codebits");
        sym_slot = 2'd0;
        symjob(12'h82C, 1'b1, 1'b1, 3'd4, 1'b0);
        chk(n_cell == 32 && ch_ncell == 10'd32, "T5 ULCTRL 0: 32 Zellen");
        for (i = 0; i < 32; i = i + 1) uref0[i] = csym[i];
        clr;
        r_ulctrl = 24'hFEDCBA;
        job_slot = 2'd1;
        @(negedge clk);
        job(3'd4, 3'd0);
        sym_slot = 2'd1;
        symjob(12'h86C, 1'b1, 1'b1, 3'd4, 1'b0);
        chk(n_cell == 32, "T5 ULCTRL 1: 32 Zellen");
        for (i = 0; i < 32; i = i + 1) uref1[i] = csym[i];
        clr;
        sym_slot = 2'd0;
        symjob(12'h82C, 1'b1, 1'b1, 3'd4, 1'b0);
        ndiff = 0;
        for (i = 0; i < 32; i = i + 1) if (csym[i] !== uref0[i]) ndiff = ndiff + 1;
        chk(n_cell == 32 && ndiff == 0, "T5 ULCTRL 0 unveraendert nach ULCTRL 1");
        ndiff = 0;
        for (i = 0; i < 32; i = i + 1) if (uref1[i] !== uref0[i]) ndiff = ndiff + 1;
        chk(ndiff > 0, "T5 ULCTRL 0 und 1 verschieden");
        sym_slot = 2'd0;
        job_slot = 2'd0;

        f = $fopen(out_file, "w");
        $fdisplay(f, "%0s %0d %0d", (nbad == 0) ? "PASS" : "FAIL", nchk, nbad);
        $fclose(f);
        if (nbad != 0) begin
            $display("HNAP_TB_RESULT ap20_misc FAIL fehler=%0d", nbad);
            $fatal(1, "tb_ap20_misc");
        end
        $display("HNAP_TB_RESULT ap20_misc PASS pruefungen=%0d", nchk);
        $finish;
    end
endmodule

`default_nettype wire
