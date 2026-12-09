// tb_ap13_rw.v - Testbench AP-13, Kriterium "Schreiben/Ruecklesen der Tabelle":
// hnap_symtab ueber den Fensterbus (Protokoll wie hnap_axil_regs: xb_sel steht bis xb_ack)
// und ueber beide Nachschlage-Ports.
//
// Ablauf (Sollwerte: ap13_prep.py rw):
//   1  alle 256 Worte lesen                         = Vorgabe rtl/rom/symtab_v1.hex
//      Nachschlagen role 0/1 x sf 0...7 x sym 0...63 auf beiden Ports
//   2  Worte ausserhalb (>= 256) lesen = 0, beschreiben, erneut lesen = 0,
//      Tabelle erneut lesen = Vorgabe (kein Alias)
//   3  Muster P schreiben (32-bit-Zufallsworte, WSTRB = 1111), lesen = P & 0xfff, Nachschlagen
//   4  Muster Q mit WSTRB = Adresse mod 16 schreiben, lesen = byteweise gemischt, Nachschlagen
//   5  rst: Inhalt bleibt (lesen, Nachschlagen); Ausgaberegister und valid sind 0
// Stroeme: rd (32 bit, jedes gelesene Wort), lk (48 bit, {tx_ent, rx_ent, tx-Felder, rx-Felder}).
// Geprueft wird ausserdem: xb_ack genau 2 Takte nach dem ersten Takt mit xb_sel und genau
// einen Takt lang; valid genau einen Takt nach req; Eintrag bleibt ohne req stehen.
// Plusargs: +pat= +q= +oor= +rd_exp= +lk_exp= (+rd_rpt= +lk_rpt=) +tb_rpt=
`timescale 1ns/1ps
`default_nettype none

module tb_ap13_rw;
    reg clk = 1'b0;
    reg rst = 1'b1;        // DUT
    reg crst = 1'b1;       // Vergleicher (nur am Anfang)
    always #5 clk = ~clk;

    reg         role_ue = 1'b0;
    reg         tx_req = 1'b0, rx_req = 1'b0;
    reg  [2:0]  tx_sf = 3'd0, rx_sf = 3'd0;
    reg  [5:0]  tx_sym = 6'd0, rx_sym = 6'd0;
    wire        tx_valid, rx_valid;
    wire [11:0] tx_ent, rx_ent;
    wire [3:0]  tx_type, rx_type;
    wire [1:0]  tx_slot, rx_slot;
    wire        tx_pilot, tx_pn_reset, tx_first, tx_last;
    wire        rx_pilot, rx_pn_reset, rx_first, rx_last;
    reg         xb_sel = 1'b0, xb_we = 1'b0;
    reg  [9:0]  xb_addr = 10'd0;
    reg  [31:0] xb_wdata = 32'd0;
    reg  [3:0]  xb_wstrb = 4'd0;
    wire        xb_ack;
    wire [31:0] xb_rdata;

    hnap_symtab dut (
        .clk(clk), .rst(rst), .role_ue(role_ue),
        .tx_req(tx_req), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .tx_valid(tx_valid), .tx_ent(tx_ent), .tx_type(tx_type), .tx_slot(tx_slot),
        .tx_pilot(tx_pilot), .tx_pn_reset(tx_pn_reset), .tx_first(tx_first), .tx_last(tx_last),
        .rx_req(rx_req), .rx_sf(rx_sf), .rx_sym(rx_sym),
        .rx_valid(rx_valid), .rx_ent(rx_ent), .rx_type(rx_type), .rx_slot(rx_slot),
        .rx_pilot(rx_pilot), .rx_pn_reset(rx_pn_reset), .rx_first(rx_first), .rx_last(rx_last),
        .xb_sel(xb_sel), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    reg         rd_v = 1'b0, lk_v = 1'b0, done = 1'b0;
    reg  [31:0] rd_d = 32'd0;
    reg  [47:0] lk_d = 48'd0;
    wire        f_rd, f_lk;
    wire [31:0] n_rd, n_lk, e_rd, e_lk;
    hnap_tb_cmp #(.NAME("rd"), .WIDTH(32), .DEPTH(4096), .SIGNED(0)) u_rd (
        .clk(clk), .rst(crst), .valid(rd_v), .data(rd_d), .done(done), .finished(f_rd), .n_cmp(n_rd), .n_err(e_rd));
    hnap_tb_cmp #(.NAME("lk"), .WIDTH(48), .DEPTH(8192), .SIGNED(0)) u_lk (
        .clk(clk), .rst(crst), .valid(lk_v), .data(lk_d), .done(done), .finished(f_lk), .n_cmp(n_lk), .n_err(e_lk));

    reg [31:0] pat_mem [0:255];
    reg [31:0] q_mem [0:255];
    reg [9:0]  oor_mem [0:15];
    reg [8*1024-1:0] pat_file, q_file, oor_file, rpt_file;
    integer    n_oor, n_wr, n_xrd, n_lookup, n_single, fd, i, r, sf, s, lat;
    reg [31:0] dummy;

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    // Fensterbus-Zugriff; prueft die Antwortlage
    task xb;
        input         we;
        input  [9:0]  addr;
        input  [31:0] wdata;
        input  [3:0]  strb;
        output [31:0] rdata;
        begin
            xb_sel   = 1'b1;
            xb_we    = we;
            xb_addr  = addr;
            xb_wdata = wdata;
            xb_wstrb = strb;
            lat = 0;
            while (xb_ack !== 1'b1) begin
                tick;
                lat = lat + 1;
                if (lat > 20)
                    $fatal(1, "tb_ap13_rw: xb_ack bleibt aus (addr=%0d)", addr);
            end
            if (lat != 2)
                $fatal(1, "tb_ap13_rw: xb_ack nach %0d statt 2 Takten", lat);
            rdata = xb_rdata;
            // hnap_axil_regs nimmt xb_req mit der Flanke weg, an der es xb_ack sieht
            tick;
            xb_sel = 1'b0;
            xb_we  = 1'b0;
            if (xb_ack !== 1'b0)
                $fatal(1, "tb_ap13_rw: xb_ack laenger als ein Takt");
            if (we) begin
                n_wr = n_wr + 1;
                if (rdata !== 32'd0)
                    $fatal(1, "tb_ap13_rw: xb_rdata beim Schreiben nicht 0");
            end else
                n_xrd = n_xrd + 1;
        end
    endtask

    task xb_read_emit;
        input [9:0] addr;
        reg  [31:0] d;
        begin
            xb(1'b0, addr, 32'hFFFF_FFFF, 4'hF, d);
            rd_d = d;
            rd_v = 1'b1;
            tick;
            rd_v = 1'b0;
        end
    endtask

    task read_table;
        integer a;
        begin
            for (a = 0; a < 256; a = a + 1)
                xb_read_emit(a[9:0]);
        end
    endtask

    // beide Ports gleichzeitig, verschiedene Adressen je Port sind durch die Rollen gegeben
    task lookup_all;
        begin
            for (r = 0; r < 2; r = r + 1)
                for (sf = 0; sf < 8; sf = sf + 1)
                    for (s = 0; s < 64; s = s + 1) begin
                        role_ue = r[0];
                        tx_sf = sf[2:0]; rx_sf = sf[2:0];
                        tx_sym = s[5:0]; rx_sym = s[5:0];
                        tx_req = 1'b1;   rx_req = 1'b1;
                        tick;
                        tx_req = 1'b0;   rx_req = 1'b0;
                        if (tx_valid !== 1'b1 || rx_valid !== 1'b1)
                            $fatal(1, "tb_ap13_rw: valid fehlt einen Takt nach req");
                        lk_d = {tx_ent, rx_ent,
                                tx_type, tx_slot, tx_pilot, tx_pn_reset, tx_first, tx_last, 2'b00,
                                rx_type, rx_slot, rx_pilot, rx_pn_reset, rx_first, rx_last, 2'b00};
                        // ohne req: valid faellt, Eintrag bleibt, auch wenn die Adresse wechselt
                        tx_sym = ~s[5:0]; rx_sym = ~s[5:0]; role_ue = ~r[0];
                        lk_v = 1'b1;
                        tick;
                        lk_v = 1'b0;
                        if (tx_valid !== 1'b0 || rx_valid !== 1'b0)
                            $fatal(1, "tb_ap13_rw: valid ohne req");
                        if ({tx_ent, rx_ent} !== lk_d[47:24])
                            $fatal(1, "tb_ap13_rw: Eintrag ohne req veraendert");
                        n_lookup = n_lookup + 1;
                    end
        end
    endtask

    // nur ein Port fragt: der andere bleibt unberuehrt
    task lookup_single;
        reg [11:0] other;
        begin
            for (s = 0; s < 64; s = s + 1) begin
                role_ue = s[0];
                tx_sf = s[2:0]; rx_sf = ~s[2:0];
                tx_sym = s[5:0]; rx_sym = s[5:0] ^ 6'd21;
                other = rx_ent;
                tx_req = 1'b1;
                tick;
                tx_req = 1'b0;
                if (tx_valid !== 1'b1 || rx_valid !== 1'b0 || rx_ent !== other)
                    $fatal(1, "tb_ap13_rw: Empfangsport reagiert auf tx_req");
                other = tx_ent;
                rx_req = 1'b1;
                tick;
                rx_req = 1'b0;
                if (rx_valid !== 1'b1 || tx_valid !== 1'b0 || tx_ent !== other)
                    $fatal(1, "tb_ap13_rw: Sendeport reagiert auf rx_req");
                n_single = n_single + 1;
            end
        end
    endtask

    initial begin
        if (!$value$plusargs("pat=%s", pat_file)) $fatal(1, "tb_ap13_rw: +pat fehlt");
        if (!$value$plusargs("q=%s", q_file)) $fatal(1, "tb_ap13_rw: +q fehlt");
        if (!$value$plusargs("oor=%s", oor_file)) $fatal(1, "tb_ap13_rw: +oor fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file)) rpt_file = 0;
        for (i = 0; i < 256; i = i + 1) begin
            pat_mem[i] = 32'hxxxxxxxx;
            q_mem[i]   = 32'hxxxxxxxx;
        end
        for (i = 0; i < 16; i = i + 1) oor_mem[i] = 10'hxxx;
        $readmemh(pat_file, pat_mem);
        $readmemh(q_file, q_mem);
        $readmemh(oor_file, oor_mem);
        for (i = 0; i < 256; i = i + 1)
            if ((^pat_mem[i]) === 1'bx || (^q_mem[i]) === 1'bx) $fatal(1, "tb_ap13_rw: Musterdatei zu kurz");
        n_oor = 0;
        while (n_oor < 16 && (^oor_mem[n_oor]) !== 1'bx) n_oor = n_oor + 1;
        if (n_oor == 0) $fatal(1, "tb_ap13_rw: oor-Datei leer");
        n_wr = 0; n_xrd = 0; n_lookup = 0; n_single = 0;

        repeat (4) tick;
        rst = 1'b0; crst = 1'b0;
        tick;

        // 1
        read_table;
        lookup_all;
        lookup_single;
        // 2
        for (i = 0; i < n_oor; i = i + 1) xb_read_emit(oor_mem[i]);
        for (i = 0; i < n_oor; i = i + 1) xb(1'b1, oor_mem[i], 32'hFFFF_FFFF, 4'hF, dummy);
        if (dummy !== 32'd0) $fatal(1, "tb_ap13_rw: Schreibantwort");
        for (i = 0; i < n_oor; i = i + 1) xb_read_emit(oor_mem[i]);
        read_table;
        // 3
        for (i = 0; i < 256; i = i + 1) xb(1'b1, i[9:0], pat_mem[i], 4'hF, dummy);
        read_table;
        lookup_all;
        // 4
        for (i = 0; i < 256; i = i + 1) xb(1'b1, i[9:0], q_mem[i], i[3:0], dummy);
        read_table;
        lookup_all;
        // 5
        rst = 1'b1;
        repeat (3) tick;
        if (tx_ent !== 12'd0 || rx_ent !== 12'd0 || tx_valid !== 1'b0 || rx_valid !== 1'b0 ||
            xb_ack !== 1'b0 || xb_rdata !== 32'd0)
            $fatal(1, "tb_ap13_rw: Ausgaenge im Reset nicht 0");
        rst = 1'b0;
        tick;
        read_table;
        lookup_all;

        done = 1'b1;
        tick;
        done = 1'b0;
        wait (f_rd && f_lk);
        tick;
        if (rpt_file != 0) begin
            fd = $fopen(rpt_file, "w");
            if (fd == 0) $fatal(1, "tb_ap13_rw: tb_rpt nicht schreibbar");
            $fwrite(fd, "%0d %0d %0d %0d\n", n_wr, n_xrd, n_lookup, n_single);
            $fclose(fd);
        end
        $display("HNAP_TB_RESULT ap13_rw PASS schreiben=%0d lesen=%0d nachschlagen=%0d", n_wr, n_xrd, n_lookup);
        $finish;
    end

    initial begin
        #100000000;
        $display("HNAP_TB_RESULT ap13_rw FAIL Watchdog");
        $fatal(1, "tb_ap13_rw: Watchdog");
    end

    wire unused_ok = &{1'b0, n_rd, n_lk, e_rd, e_lk};
endmodule

`default_nettype wire
