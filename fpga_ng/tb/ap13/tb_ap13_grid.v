// tb_ap13_grid.v - Testbench AP-13, Raster ohne Nutzlast (Ebene A gegen Tabellen):
//   cell  Zellenfolge je Tabelle T (0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0) und Slot gegen
//         docs/data/01_phy_common/cell_order_{dl,ul}_slot0.txt (Wort {T, slot, sym, bin,
//         pilot, first_of_slot, last_of_slot}); damit auch DL-Slot 512, UL-Slot 504 Plaetze
//   cnt   Platzzahl je (T, slot): Summe der DATA-Plaetze und, unabhaengig davon, die
//         Summe von ndata ueber die Symbole des Slots (beide muessen gleich sein)
//   bord  tables/data_bin_order.txt: DATA-Plaetze eines Pilot- und eines Nicht-Pilot-Symbols
//   pord  tables/pilot_bin_order.txt: Bin zu pilot_idx 0...7
//   pre   belegte Bins von S0A, S0B, S1 gegen tables/S0_freq.txt, S1_freq.txt
//   truth vollstaendige Soll-Tabelle von hnap_cellmap (Zusatz, ap13_prep.py truth)
// T = 0/1 laufen ueber den Sendeport mit role_ue = 0, T = 2/3 ueber den Sendeport mit
// role_ue = 1 (die Empfangsports prueft tb_ap13 mit +port=1 und tb_ap13_rw).
// Plusargs: +cell_exp= +cnt_exp= +bord_exp= +pord_exp= +pre_exp= +truth_exp= (+<name>_rpt=)
`timescale 1ns/1ps
`default_nettype none

module tb_ap13_grid;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    // ---------------------------------------------------------------- DUT 1: Tabelle + Raster
    reg         role_ue = 1'b0;
    reg         tx_req = 1'b0;
    reg  [2:0]  tx_sf = 3'd0;
    reg  [5:0]  tx_sym = 6'd0;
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
        .tx_req(tx_req), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .tx_valid(tx_valid), .tx_ent(tx_ent), .tx_type(tx_type), .tx_slot(tx_slot),
        .tx_pilot(tx_pilot), .tx_pn_reset(tx_pn_reset), .tx_first(tx_first), .tx_last(tx_last),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0),
        .rx_valid(rx_valid), .rx_ent(rx_ent), .rx_type(rx_type), .rx_slot(rx_slot),
        .rx_pilot(rx_pilot), .rx_pn_reset(rx_pn_reset), .rx_first(rx_first), .rx_last(rx_last),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    wire [1:0] cls, sc_type;
    wire [2:0] pilot_idx;
    wire [5:0] ndata;
    hnap_cellmap u_cm (.ent(tx_ent), .bin(bin), .cls(cls), .sc_type(sc_type),
                       .pilot_idx(pilot_idx), .ndata(ndata));

    // ---------------------------------------------------------------- DUT 2: Raster allein
    reg  [11:0] ent2 = 12'd0;
    reg  [5:0]  bin2 = 6'd0;
    wire [1:0]  cls2, sc2;
    wire [2:0]  pidx2;
    wire [5:0]  nd2;
    hnap_cellmap u_cm2 (.ent(ent2), .bin(bin2), .cls(cls2), .sc_type(sc2),
                        .pilot_idx(pidx2), .ndata(nd2));

    // ---------------------------------------------------------------- Vergleicher
    reg         cell_v = 1'b0, cnt_v = 1'b0, bord_v = 1'b0, pord_v = 1'b0, pre_v = 1'b0, truth_v = 1'b0;
    reg  [18:0] cell_d = 19'd0;
    reg  [13:0] cnt_d = 14'd0;
    reg  [2:0]  bord_d = 3'd0;
    reg  [5:0]  pord_d = 6'd0;
    reg         pre_d = 1'b0;
    reg  [12:0] truth_d = 13'd0;
    reg         done = 1'b0;
    wire        f_cell, f_cnt, f_bord, f_pord, f_pre, f_truth;
    wire [31:0] n0, n1, n2, n3, n4, n5, e0, e1, e2, e3, e4, e5;

    hnap_tb_cmp #(.NAME("cell"), .WIDTH(19), .DEPTH(16384), .SIGNED(0)) u_c0 (
        .clk(clk), .rst(rst), .valid(cell_v), .data(cell_d), .done(done), .finished(f_cell), .n_cmp(n0), .n_err(e0));
    hnap_tb_cmp #(.NAME("cnt"), .WIDTH(14), .DEPTH(64), .NEXP(16), .SIGNED(0)) u_c1 (
        .clk(clk), .rst(rst), .valid(cnt_v), .data(cnt_d), .done(done), .finished(f_cnt), .n_cmp(n1), .n_err(e1));
    hnap_tb_cmp #(.NAME("bord"), .WIDTH(3), .DEPTH(128), .NEXP(64), .SIGNED(0)) u_c2 (
        .clk(clk), .rst(rst), .valid(bord_v), .data(bord_d), .done(done), .finished(f_bord), .n_cmp(n2), .n_err(e2));
    hnap_tb_cmp #(.NAME("pord"), .WIDTH(6), .DEPTH(16), .NEXP(8), .SIGNED(0)) u_c3 (
        .clk(clk), .rst(rst), .valid(pord_v), .data(pord_d), .done(done), .finished(f_pord), .n_cmp(n3), .n_err(e3));
    hnap_tb_cmp #(.NAME("pre"), .WIDTH(1), .DEPTH(256), .NEXP(192), .SIGNED(0)) u_c4 (
        .clk(clk), .rst(rst), .valid(pre_v), .data(pre_d), .done(done), .finished(f_pre), .n_cmp(n4), .n_err(e4));
    hnap_tb_cmp #(.NAME("truth"), .WIDTH(13), .DEPTH(8192), .NEXP(4096), .SIGNED(0)) u_c5 (
        .clk(clk), .rst(rst), .valid(truth_v), .data(truth_d), .done(done), .finished(f_truth), .n_cmp(n5), .n_err(e5));

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task lookup;
        input       ue;
        input [2:0] sf;
        input [5:0] s;
        begin
            role_ue = ue;
            tx_sf   = sf;
            tx_sym  = s;
            tx_req  = 1'b1;
            tick;
            tx_req  = 1'b0;
            if (tx_valid !== 1'b1)
                $fatal(1, "tb_ap13_grid: tx_valid fehlt");
        end
    endtask

    integer t, slot, s, k, cnt_place, cnt_nd, npil, typ, pil, rest;
    reg [5:0] pbin [0:7];
    reg [7:0] phit;

    initial begin
        repeat (4) tick;
        rst = 1'b0;
        tick;

        // ---- cell, cnt -----------------------------------------------------------
        for (t = 0; t < 4; t = t + 1) begin
            for (slot = 0; slot < 4; slot = slot + 1) begin
                cnt_place = 0;
                cnt_nd    = 0;
                for (s = 0; s < 64; s = s + 1) begin
                    // sf 0 bzw. ein anderer Subframe (wechselnd 1...7) fuer die Nicht-SF0-Tabelle
                    lookup(t >= 2, t[0] ? 3'd0 : (3'd1 + s[2:0] % 3'd7), s[5:0]);
                    if (tx_type == 4'd2 && {30'd0, tx_slot} == slot) begin
                        cnt_nd = cnt_nd + {26'd0, ndata};
                        for (k = 0; k < 64; k = k + 1) begin
                            bin = k[5:0];
                            #1;
                            if (cls == 2'd2) begin
                                cell_d = {t[1:0], slot[1:0], s[5:0], bin, tx_pilot, tx_first, tx_last};
                                cell_v = 1'b1;
                                tick;
                                cell_v = 1'b0;
                                cnt_place = cnt_place + 1;
                            end
                        end
                    end
                end
                if (cnt_place != cnt_nd)
                    $fatal(1, "tb_ap13_grid: Plaetze %0d != Summe ndata %0d (T=%0d Slot %0d)",
                           cnt_place, cnt_nd, t, slot);
                cnt_d = {t[1:0], slot[1:0], cnt_place[9:0]};
                cnt_v = 1'b1;
                tick;
                cnt_v = 1'b0;
            end
        end

        // ---- bord: DATA-Symbol mit und ohne Pilot ---------------------------------
        for (k = 0; k < 64; k = k + 1) begin
            bin2 = k[5:0];
            ent2 = {4'd2, 2'd0, 1'b1, 5'd0};
            #1;
            bord_d[2] = (sc2 != 2'd0);
            bord_d[1] = (cls2 == 2'd2);
            ent2 = {4'd2, 2'd0, 1'b0, 5'd0};
            #1;
            bord_d[0] = (cls2 == 2'd2);
            bord_v = 1'b1;
            tick;
            bord_v = 1'b0;
        end

        // ---- pord: Bin je pilot_idx ------------------------------------------------
        for (k = 0; k < 8; k = k + 1) pbin[k] = 6'bxxxxxx;
        phit = 8'd0;
        npil = 0;
        ent2 = {4'd2, 2'd0, 1'b1, 5'd0};
        for (k = 0; k < 64; k = k + 1) begin
            bin2 = k[5:0];
            #1;
            if (cls2 == 2'd1) begin
                if (phit[pidx2])
                    $fatal(1, "tb_ap13_grid: pilot_idx %0d doppelt", pidx2);
                phit[pidx2] = 1'b1;
                pbin[pidx2] = bin2;
                npil = npil + 1;
            end
        end
        if (npil != 8)
            $fatal(1, "tb_ap13_grid: %0d Pilot-Bins statt 8", npil);
        for (k = 0; k < 8; k = k + 1) begin
            pord_d = pbin[k];
            pord_v = 1'b1;
            tick;
            pord_v = 1'b0;
        end

        // ---- pre: S0A, S0B, S1 -------------------------------------------------------
        for (typ = 4; typ <= 6; typ = typ + 1) begin
            for (k = 0; k < 64; k = k + 1) begin
                ent2 = {typ[3:0], 8'd0};
                bin2 = k[5:0];
                #1;
                pre_d = (cls2 == 2'd3);
                pre_v = 1'b1;
                tick;
                pre_v = 1'b0;
            end
        end

        // ---- truth -----------------------------------------------------------------------
        for (typ = 0; typ < 16; typ = typ + 1)
            for (pil = 0; pil < 2; pil = pil + 1)
                for (rest = 0; rest < 2; rest = rest + 1)
                    for (k = 0; k < 64; k = k + 1) begin
                        ent2 = {typ[3:0], {2{rest[0]}}, pil[0], {5{rest[0]}}};
                        bin2 = k[5:0];
                        #1;
                        truth_d = {cls2, sc2, pidx2, nd2};
                        truth_v = 1'b1;
                        tick;
                        truth_v = 1'b0;
                    end

        done = 1'b1;
        tick;
        done = 1'b0;
        wait (f_cell && f_cnt && f_bord && f_pord && f_pre && f_truth);
        tick;
        $display("HNAP_TB_RESULT ap13_grid PASS cell=%0d cnt=%0d bord=%0d pord=%0d pre=%0d truth=%0d",
                 n0, n1, n2, n3, n4, n5);
        $finish;
    end

    initial begin
        #50000000;
        $display("HNAP_TB_RESULT ap13_grid FAIL Watchdog");
        $fatal(1, "tb_ap13_grid: Watchdog");
    end

    wire unused_ok = &{1'b0, tx_pn_reset, rx_valid, rx_ent, rx_type, rx_slot, rx_pilot, rx_pn_reset,
                       rx_first, rx_last, xb_ack, xb_rdata, sc_type, pilot_idx,
                       e0, e1, e2, e3, e4, e5};
endmodule

`default_nettype wire
