// tb_ap13.v - Testbench AP-13, Kriterium "Belegung je (Richtung, sf, sym, Bin) identisch zu
// s5/s6" (Ebene A): hnap_symtab + hnap_cellmap gegen s5_map_freq.txt / s6_ifft_in.txt.
//
// Je smp_stb wird ein OFDM-Symbol behandelt: Nachschlagen in hnap_symtab (Sende- oder
// Empfangsport), dann Bin 0...63 nacheinander durch hnap_cellmap. Je Bin entsteht ein
// 2-bit-Wort {s6-Bin belegt, s5-Bin belegt} fuer hnap_tb_cmp (Sollwerte: ap13_prep.py occ).
//
// Was die Testbench zum Raster hinzufuegt (Aufgabe von hnap_tx_ctl/hnap_mapper, nicht
// Teil von AP-13), kommt aus den Kopfzeilen von s4_modsym.txt (<satz>.act.hex):
//   - Zellenzahl N je Kanal und Subframe; 0 = Kanal nicht belegt. Ein DATA-Platz traegt
//     eine Zelle, solange der Platzzaehler (ab first_of_slot) < N ist.
//   - "gesendet": Kanal-Symbole, wenn N != 0; Praeambeln im DL immer, im UL nur mit RACH;
//     alle uebrigen Symbole im DL immer (die BS sendet Piloten auch in leeren Slots,
//     H/phy/phy_bs.c:539-540), im UL nie.
//   - +stale=1 (nur UL): txdata_f des UE wird nie geloescht (D09 §10 Nr. 13). Ein
//     DATA-Platz eines gesendeten Symbols gilt auch dann als belegt, wenn er in einem
//     frueheren Subframe gleicher Paritaet beschrieben wurde.
//
// Plusargs: +act=<datei> +nsf=<n> +ul=<0|1> +port=<0|1> (0 Sendeport, 1 Empfangsport;
//   role_ue = ul ^ port) +stale=<0|1> +occ_exp= +occ_rpt= +out_file= +tb_rpt=
//   +hnap_strobe_mode=<0|1>
// tb_rpt: "<symbole> <max. Takte smp_stb bis letztes Bin> <genutzte Altzellen> <Plaetze>"
`timescale 1ns/1ps
`default_nettype none

module tb_ap13;
    localparam MAXSF  = 64;
    localparam BUDGET = 128;      // CPS_MIN (ARCH §4.2)

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    integer nsf, ul_i, port_i, stale_i, fd_out, fd_rpt;
    reg [8*1024-1:0] act_file, out_file, rpt_file;
    reg [15:0] act_mem [0:8*MAXSF-1];
    reg        stale_mem [0:8191];     // {sf[0], sym, bin}
    integer    i;

    reg        ul, port, stale_en;
    wire       role_ue = ul ^ port;

    // ---------------------------------------------------------------- Strobe
    reg         run = 1'b0;
    wire        smp_stb;
    wire [31:0] smp_cnt, stb_mode;
    hnap_tb_strobe u_stb (.clk(clk), .rst(rst), .run(run), .smp_stb(smp_stb),
                          .smp_cnt(smp_cnt), .mode_o(stb_mode));

    // ---------------------------------------------------------------- DUT
    reg         req = 1'b0;
    reg  [31:0] sfc = 32'd0;
    reg  [5:0]  sym = 6'd0;
    reg  [5:0]  bin = 6'd0;
    wire        tx_valid, rx_valid;
    wire [11:0] tx_ent, rx_ent;
    wire [3:0]  tx_type, rx_type;
    wire [1:0]  tx_slot, rx_slot;
    wire        tx_pilot, tx_pn_reset, tx_first, tx_last;
    wire        rx_pilot, rx_pn_reset, rx_first, rx_last;
    wire        xb_ack;
    wire [31:0] xb_rdata;

    hnap_symtab dut (
        .clk(clk), .rst(rst), .role_ue(role_ue),
        .tx_req(req & ~port), .tx_sf(sfc[2:0]), .tx_sym(sym),
        .tx_valid(tx_valid), .tx_ent(tx_ent), .tx_type(tx_type), .tx_slot(tx_slot),
        .tx_pilot(tx_pilot), .tx_pn_reset(tx_pn_reset), .tx_first(tx_first), .tx_last(tx_last),
        .rx_req(req & port), .rx_sf(sfc[2:0]), .rx_sym(sym),
        .rx_valid(rx_valid), .rx_ent(rx_ent), .rx_type(rx_type), .rx_slot(rx_slot),
        .rx_pilot(rx_pilot), .rx_pn_reset(rx_pn_reset), .rx_first(rx_first), .rx_last(rx_last),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    wire        lk_valid = port ? rx_valid : tx_valid;
    wire [11:0] ent      = port ? rx_ent : tx_ent;
    wire [3:0]  e_type   = port ? rx_type : tx_type;
    wire [1:0]  e_slot   = port ? rx_slot : tx_slot;
    wire        e_first  = port ? rx_first : tx_first;

    wire [1:0]  cls, sc_type;
    wire [2:0]  pilot_idx;
    wire [5:0]  ndata;
    hnap_cellmap u_cm (.ent(ent), .bin(bin), .cls(cls), .sc_type(sc_type),
                       .pilot_idx(pilot_idx), .ndata(ndata));

    // ---------------------------------------------------------------- Belegung
    wire [31:0] abase  = {sfc[28:0], 3'd0};
    wire        is_chan = (e_type == 4'd2) || (e_type == 4'd3) || (e_type == 4'd7) ||
                          (e_type == 4'd8) || (e_type == 4'd9);
    wire        is_pre  = (e_type == 4'd4) || (e_type == 4'd5) || (e_type == 4'd6);
    wire [31:0] a_off  = (e_type == 4'd2) ? {30'd0, e_slot}
                       : (e_type == 4'd3) ? 32'd4
                       : (e_type == 4'd8) ? (32'd4 + {31'd0, e_slot[0]})
                       : (e_type == 4'd7) ? 32'd6
                       : 32'd7;
    wire [15:0] n_raw  = act_mem[abase + a_off];
    wire [15:0] n_rach = act_mem[abase + 32'd7];
    wire [15:0] n_cur  = is_chan ? n_raw : 16'd0;
    wire        sent = is_chan ? (n_cur != 16'd0)
                     : is_pre  ? (!ul || n_rach != 16'd0)
                     : !ul;

    reg  [15:0] cnt_r = 16'd0;
    wire [15:0] cnt_base = (bin == 6'd0 && e_first) ? 16'd0 : cnt_r;
    // DATA-Platz eines gesendeten Symbols. Meldet das Raster in einem Symbol ohne Kanal
    // einen DATA-Platz, gilt er als belegt (in s5 steht dort 0 -> Abweichung).
    wire        place    = sent && (cls == 2'd2);
    wire        written  = place && (!is_chan || cnt_base < n_cur);
    wire [12:0] st_addr  = {sfc[0], sym, bin};
    wire        st_bit   = stale_mem[st_addr];
    wire        occ5     = written || (stale_en && place && st_bit);
    wire        occ6     = occ5 || (sent && (cls == 2'd1 || cls == 2'd3));

    // ---------------------------------------------------------------- Ablauf
    localparam [1:0] S_IDLE = 2'd0, S_WAIT = 2'd1, S_SCAN = 2'd2, S_END = 2'd3;
    reg [1:0]  st = S_IDLE;
    reg        cmp_done = 1'b0;
    integer    clk_since, max_clk, n_sym, n_stale, n_place;
    wire       cmp_valid = (st == S_SCAN);
    wire       cmp_fin;
    wire [31:0] cmp_n, cmp_e;

    hnap_tb_cmp #(.NAME("occ"), .WIDTH(2), .DEPTH(MAXSF*4096), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(rst), .valid(cmp_valid), .data({occ6, occ5}), .done(cmp_done),
        .finished(cmp_fin), .n_cmp(cmp_n), .n_err(cmp_e)
    );

    always @(posedge clk) begin
        req      <= 1'b0;
        cmp_done <= 1'b0;
        if (!rst) begin
            clk_since = clk_since + 1;
            if (smp_stb) begin
                if (st != S_IDLE) begin
                    $display("HNAP_TB_RESULT ap13 FAIL Symbol nicht vor dem naechsten smp_stb fertig");
                    $fatal(1, "tb_ap13: Budget");
                end
                req       <= 1'b1;
                st        <= S_WAIT;
                clk_since = 0;
            end
            case (st)
                S_WAIT: if (lk_valid) begin
                    bin <= 6'd0;
                    st  <= S_SCAN;
                end
                S_SCAN: begin
                    if (out_file != 0)
                        $fwrite(fd_out, "%0d %0d %0d %0d%0d %0d\n", sfc, sym, bin, occ6, occ5, cls);
                    if (place) begin
                        cnt_r   <= cnt_base + 16'd1;
                        n_place = n_place + 1;
                    end else
                        cnt_r <= cnt_base;
                    if (written)
                        stale_mem[st_addr] <= 1'b1;
                    if (occ5 && !written)
                        n_stale = n_stale + 1;
                    bin <= bin + 6'd1;
                    if (bin == 6'd63) begin
                        if (clk_since > max_clk)
                            max_clk = clk_since;
                        if (clk_since >= BUDGET) begin
                            $display("HNAP_TB_RESULT ap13 FAIL Budget %0d >= %0d", clk_since, BUDGET);
                            $fatal(1, "tb_ap13: Budget");
                        end
                        n_sym = n_sym + 1;
                        sym   <= sym + 6'd1;
                        if (sym == 6'd63)
                            sfc <= sfc + 32'd1;
                        if (sym == 6'd63 && sfc + 32'd1 == nsf) begin
                            st       <= S_END;
                            run      <= 1'b0;
                            cmp_done <= 1'b1;
                        end else
                            st <= S_IDLE;
                    end
                end
                default: ;
            endcase
        end
    end

    initial begin
        if (!$value$plusargs("act=%s", act_file)) $fatal(1, "tb_ap13: +act fehlt");
        if (!$value$plusargs("nsf=%d", nsf)) $fatal(1, "tb_ap13: +nsf fehlt");
        if (!$value$plusargs("ul=%d", ul_i)) $fatal(1, "tb_ap13: +ul fehlt");
        if (!$value$plusargs("port=%d", port_i)) port_i = 0;
        if (!$value$plusargs("stale=%d", stale_i)) stale_i = 0;
        if (!$value$plusargs("out_file=%s", out_file)) out_file = 0;
        if (!$value$plusargs("tb_rpt=%s", rpt_file)) rpt_file = 0;
        if (nsf < 1 || nsf > MAXSF) $fatal(1, "tb_ap13: nsf ausserhalb 1..%0d", MAXSF);
        ul       = (ul_i != 0);
        port     = (port_i != 0);
        stale_en = (stale_i != 0);
        for (i = 0; i < 8*MAXSF; i = i + 1) act_mem[i] = 16'hxxxx;
        $readmemh(act_file, act_mem);
        for (i = 0; i < 8*nsf; i = i + 1)
            if ((^act_mem[i]) === 1'bx) $fatal(1, "tb_ap13: act-Datei zu kurz");
        if (nsf < MAXSF && (^act_mem[8*nsf]) !== 1'bx) $fatal(1, "tb_ap13: act-Datei zu lang");
        for (i = 0; i < 8192; i = i + 1) stale_mem[i] = 1'b0;
        clk_since = 0; max_clk = 0; n_sym = 0; n_stale = 0; n_place = 0;
        if (out_file != 0) begin
            fd_out = $fopen(out_file, "w");
            if (fd_out == 0) $fatal(1, "tb_ap13: out_file nicht schreibbar");
        end
        repeat (4) @(posedge clk);
        #1 rst = 1'b0;
        run = 1'b1;
        wait (cmp_fin);
        @(posedge clk);
        if (out_file != 0) $fclose(fd_out);
        if (rpt_file != 0) begin
            fd_rpt = $fopen(rpt_file, "w");
            if (fd_rpt == 0) $fatal(1, "tb_ap13: tb_rpt nicht schreibbar");
            $fwrite(fd_rpt, "%0d %0d %0d %0d\n", n_sym, max_clk, n_stale, n_place);
            $fclose(fd_rpt);
        end
        $display("HNAP_TB_RESULT ap13 PASS symbole=%0d max_takte=%0d altzellen=%0d", n_sym, max_clk, n_stale);
        $finish;
    end

    // Watchdog: 391 Takte je Symbol reichen; grosszuegig das Vierfache
    initial begin
        #(64.0 * MAXSF * 391 * 10 * 4);
        $display("HNAP_TB_RESULT ap13 FAIL Watchdog");
        $fatal(1, "tb_ap13: Watchdog");
    end

    wire unused_ok = &{1'b0, smp_cnt, stb_mode, tx_pilot, tx_pn_reset, tx_last, rx_pilot, rx_pn_reset,
                       rx_last, xb_ack, xb_rdata, sc_type, pilot_idx, ndata, cmp_n, cmp_e};
endmodule

`default_nettype wire
