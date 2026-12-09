// tb_ctx_ram.v - Prüfstand von ng/rtl/ng_ctx_ram.v (HNAP-NG C4.6) an einem Verhaltensmodell des Kontextanschlusses
//                von ng_rx_slot (Annahme, hg lesen je 5 Takte, hg schreiben je 2 Takte, kout_valid, b_err, ng_rst)
//                gegen ein Bezugsmodell der 64 Kontexte im Prüfstand (c4_naht.md §3.5 Regeln 1–7, §3.6).
// Schlusszeile: NG_TB_RESULT ctx_ram PASS|FAIL checks=<n> failed=<m>

`timescale 1ns/1ps
`default_nettype none

module tb_ctx_ram;
    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg         rst = 1'b1, ng_rst = 1'b0, rolle_ue = 1'b0;
    reg         a_valid = 1'b0, a_ohne = 1'b0, a_mitteln = 1'b0, a_vorw0 = 1'b0;
    reg  [5:0]  a_idx = 6'd0;
    reg  [31:0] a_dtheta0 = 32'd0;
    reg         b_ready = 1'b0, b_err = 1'b0;
    reg         kin_rd = 1'b0, kout_we = 1'b0, kout_valid = 1'b0, kout_sprung = 1'b0;
    reg  [4:0]  kin_addr = 5'd0, kout_addr = 5'd0;
    reg  [35:0] kout_hg = 36'd0;
    reg  [3:0]  kout_n = 4'd0, kout_m = 4'd0, kout_e = 4'd0;
    reg  [31:0] kout_dtheta = 32'd0;
    reg  [39:0] kout_nn = 40'd0;
    reg  signed [23:0] kout_cfr = 24'sd0, kout_cfi = 24'sd0;
    reg  signed [8:0]  kout_tau = 9'sd0;
    reg         ev_gain = 1'b0, c_wr = 1'b0, c_clr = 1'b0, c_hg_neu = 1'b0, c_alle = 1'b0;
    reg  [5:0]  c_idx = 6'd0;
    reg  [31:0] c_wdata = 32'd0;

    wire        a_ready, b_valid, job_mitteln, cnt_neu;
    wire [3:0]  ktx_n, ktx_m, ktx_e, s_n, s_m;
    wire [31:0] ktx_dtheta, s_dtheta;
    wire [39:0] ktx_nn;
    wire signed [23:0] ktx_cfr, ktx_cfi;
    wire signed [8:0]  ktx_tau;
    wire [35:0] kin_hg;
    wire [5:0]  s_idx;

    ng_ctx_ram dut (
        .clk(clk), .rst(rst), .ng_rst(ng_rst), .rolle_ue(rolle_ue),
        .a_valid(a_valid), .a_ready(a_ready), .a_idx(a_idx), .a_ohne(a_ohne), .a_mitteln(a_mitteln),
        .a_dtheta0(a_dtheta0), .a_vorw0(a_vorw0),
        .b_valid(b_valid), .b_ready(b_ready), .b_err(b_err),
        .ktx_n(ktx_n), .ktx_m(ktx_m), .ktx_dtheta(ktx_dtheta), .ktx_e(ktx_e), .ktx_nn(ktx_nn),
        .ktx_cfr(ktx_cfr), .ktx_cfi(ktx_cfi), .ktx_tau(ktx_tau), .job_mitteln(job_mitteln),
        .kin_rd(kin_rd), .kin_addr(kin_addr), .kin_hg(kin_hg),
        .kout_we(kout_we), .kout_addr(kout_addr), .kout_hg(kout_hg), .kout_valid(kout_valid),
        .kout_n(kout_n), .kout_m(kout_m), .kout_dtheta(kout_dtheta), .kout_e(kout_e), .kout_nn(kout_nn),
        .kout_cfr(kout_cfr), .kout_cfi(kout_cfi), .kout_tau(kout_tau), .kout_sprung(kout_sprung),
        .ev_gain(ev_gain), .c_idx(c_idx), .c_wr(c_wr), .c_wdata(c_wdata), .c_clr(c_clr),
        .c_hg_neu(c_hg_neu), .c_alle(c_alle),
        .s_n(s_n), .s_m(s_m), .s_dtheta(s_dtheta), .s_idx(s_idx), .cnt_neu(cnt_neu));

    // ------------------------------------------------------------------ Bezugsmodell
    reg  [3:0]  r_n [0:63];
    reg  [3:0]  r_m [0:63];
    reg  [3:0]  r_e [0:63];
    reg  [31:0] r_dth [0:63];
    reg  [39:0] r_nn [0:63];
    reg  [23:0] r_cfr [0:63];
    reg  [23:0] r_cfi [0:63];
    reg  [8:0]  r_tau [0:63];
    reg  [35:0] r_hg [0:64*22-1];
    reg  [31:0] ue_sdth;                    // Arbeitsregister dtheta am UE (bleibt bei clr/ev_gain stehen)

    integer checks = 0, failed = 0, n_cnt = 0, i, k;

    always @(posedge clk) if (cnt_neu) n_cnt = n_cnt + 1;

    task chk(input c, input [8*40-1:0] was);
        begin
            checks = checks + 1;
            if (!c) begin
                failed = failed + 1;
                $display("FEHL %0s (t=%0t)", was, $time);
            end
        end
    endtask

    task warte(input integer n);
        begin repeat (n) @(negedge clk); end
    endtask

    function [35:0] phg(input [5:0] ix, input [7:0] r, input [4:0] j);
        phg = {ix, r, j, 1'b1, ix, r, 2'b01};
    endfunction

    task ref_clr(input [5:0] ix);
        begin r_n[ix] = 0; r_m[ix] = 0; r_dth[ix] = 0; r_e[ix] = 0; r_cfr[ix] = 0; end
    endtask

    // Befehl der Software (ein Takt), Bezugsmodell sofort nachführen (Ausführung folgt höchstens 8 Takte später)
    // art: 0 wr, 1 clr, 2 hg_neu, 3 alle
    task befehl(input [1:0] art, input [5:0] ix, input [31:0] w);
        reg [5:0] ri;
        begin
            ri = rolle_ue ? 6'd0 : ix;
            c_idx = ix; c_wdata = w;
            case (art)
                2'd0: begin c_wr = 1; r_n[ri] = 1; r_dth[ri] = w; ue_sdth = w; end
                2'd1: begin c_clr = 1; ref_clr(ri); end
                2'd2: begin c_hg_neu = 1; r_m[ri] = 0; end
                default: begin c_alle = 1; for (k = 0; k < 64; k = k + 1) ref_clr(k[5:0]); end
            endcase
            @(negedge clk);
            c_wr = 0; c_clr = 0; c_hg_neu = 0; c_alle = 0;
        end
    endtask

    // Arbeitsregister an der BS: c_idx wählen, warten, gegen das Bezugsmodell prüfen
    task sch(input [5:0] ix);
        begin
            c_idx = ix;
            warte(20);
            chk(s_idx == ix && s_n == r_n[ix] && s_m == r_m[ix] && s_dtheta == r_dth[ix], "s_* BS");
        end
    endtask

    // Ein Schlitz am Verhaltensmodell von ng_rx_slot.
    // modus: 0 normal, 1 b_err, 2 ng_rst nach 10 hg-Worten, 3 kout_n = kout_m = 0 (gestört), 4 hg_neu im Takt der
    //        Annahme, 5 NG_KTX schreiben derselben Verbindung mitten im Schlitz, 6 clr einer anderen Verbindung
    //        mitten im Schlitz, 7 ev_gain im Takt von kout_valid, 8 clr der Verbindung, während der Auftrag wartet
    task slot(input [5:0] ax, input ohne, input vorw, input [31:0] d0, input [7:0] rnd, input sprung,
              input [3:0] modus);
        reg [5:0] ri;
        reg [3:0] en, em, ee; reg [31:0] ed; reg [39:0] enn; reg [23:0] ecr, eci; reg [8:0] eta;
        reg [3:0] g_n; reg g_mit, mk, cexp; integer t, c0, j;
        reg [3:0] kn, km;
        begin
            ri = rolle_ue ? 6'd0 : ax;
            a_idx = ax; a_ohne = ohne; a_vorw0 = vorw; a_mitteln = 1; a_dtheta0 = d0; a_valid = 1;
            b_ready = (modus != 8);
            t = 0;
            while (!b_valid && t < 80) begin @(negedge clk); t = t + 1; end
            chk(b_valid, "b_valid kommt");
            if (modus == 8) begin           // Regel 3: Befehl trifft wartenden Auftrag → neu lesen
                befehl(2'd1, ax, 0);
                chk(!b_valid, "b_valid fällt nach Befehl");
                b_ready = 1;
                t = 0;
                while (!b_valid && t < 80) begin @(negedge clk); t = t + 1; end
                chk(b_valid, "b_valid kommt wieder");
            end
            // erwarteter Kontext ein
            en = 0; em = 0; ee = 0; ed = d0; enn = 0; ecr = 0; eci = 0; eta = 0;
            if (vorw) begin en = 1; ed = 0; end
            else if (!ohne && r_n[ri] != 0) begin
                en = r_n[ri]; em = r_m[ri]; ee = r_e[ri]; ed = r_dth[ri]; enn = r_nn[ri];
                ecr = r_cfr[ri]; eci = r_cfi[ri]; eta = r_tau[ri];
            end
            chk(ktx_n == en && ktx_m == em && ktx_e == ee && ktx_dtheta == ed, "ktx n m e dtheta");
            chk(ktx_nn == enn && ktx_cfr == ecr && ktx_cfi == eci && ktx_tau == eta, "ktx nn cf tau");
            if (!(ktx_nn == enn && ktx_cfr == ecr && ktx_cfi == eci && ktx_tau == eta))
                $display("FEHL   idx %0d modus %0d: nn %h/%h cfr %h/%h cfi %h/%h tau %h/%h", ax, modus, ktx_nn, enn,
                         ktx_cfr, ecr, ktx_cfi, eci, ktx_tau, eta);
            chk(job_mitteln == !ohne, "job_mitteln");
            chk(a_ready == 1'b1, "a_ready bei Annahme");
            g_n = ktx_n; g_mit = job_mitteln; c0 = n_cnt;
            mk = 0;
            if (modus == 4) begin c_idx = ax; c_hg_neu = 1; r_m[ri] = 0; mk = !ohne; end
            @(negedge clk);                 // Annahme an der Flanke dazwischen
            c_hg_neu = 0; a_valid = 0; b_ready = 0;
            if (modus == 1) begin           // abgelehnt: b_err im Takt nach der Annahme
                b_err = 1; @(negedge clk); b_err = 0;
                warte(4);
                chk(n_cnt == c0, "kein cnt_neu bei b_err");
            end else begin
                // hg lesen (nur mit Mittelung und n > 0), je 5 Takte
                if (g_mit && g_n != 0)
                    for (j = 0; j < 22; j = j + 1) begin
                        kin_rd = 1; kin_addr = j[4:0];
                        if (j == 5 && modus == 5) begin
                            befehl(2'd0, ax, 32'h5A5A_0000 | {26'd0, ax}); mk = 1; kin_rd = 0;
                        end else if (j == 5 && modus == 6) begin
                            befehl(2'd1, ax ^ 6'd1, 0); kin_rd = 0;
                        end else begin
                            @(negedge clk); kin_rd = 0;
                        end
                        chk(kin_hg == r_hg[ri*22 + j], "kin_hg");
                        warte(3);
                    end
                // hg schreiben, je 2 Takte
                for (j = 0; j < 22 && !(modus == 2 && j == 10); j = j + 1) begin
                    kout_we = 1; kout_addr = j[4:0]; kout_hg = phg(ri, rnd, j[4:0]);
                    if (!ohne) r_hg[ri*22 + j] = phg(ri, rnd, j[4:0]);
                    @(negedge clk); kout_we = 0;
                    @(negedge clk);
                end
                if (modus == 2) begin       // Neustart des NG-Zweigs mitten im Schlitz
                    ng_rst = 1; warte(4); ng_rst = 0;
                    if (!ohne) r_m[ri] = 0;
                    warte(6);
                    chk(n_cnt == c0, "kein cnt_neu bei ng_rst");
                end else begin
                    kn = (modus == 3) ? 4'd0 : (rnd[3:0] % 4'd15) + 4'd1;
                    km = (modus == 3) ? 4'd0 : (ri[3:0] + rnd[3:0]);
                    kout_valid = 1; kout_sprung = sprung;
                    kout_n = kn; kout_m = km; kout_dtheta = {ri, rnd, 18'h2A5A5}; kout_e = ri[3:0] ^ rnd[3:0];
                    kout_nn = {rnd, ri, 26'h155AAAA}; kout_cfr = {ri, rnd, 10'h3C3}; kout_cfi = {rnd, ri, 10'h0F1};
                    kout_tau = {ri[2:0], rnd[5:0]};
                    if (modus == 7) ev_gain = 1;
                    cexp = !ohne && ((kn == 0 && g_n != 0) || sprung);
                    if (!ohne) begin
                        if (mk) r_m[ri] = 0;
                        else begin
                            r_n[ri] = kn; r_m[ri] = km; r_dth[ri] = kout_dtheta; r_e[ri] = kout_e;
                            r_nn[ri] = kout_nn; r_cfr[ri] = kout_cfr; r_cfi[ri] = kout_cfi; r_tau[ri] = kout_tau;
                            ue_sdth = kout_dtheta;
                        end
                    end
                    if (modus == 7) ref_clr(6'd0);
                    @(negedge clk);
                    kout_valid = 0; kout_sprung = 0; ev_gain = 0;
                    chk((n_cnt - c0) == (cexp ? 1 : 0), "cnt_neu");
                    if (rolle_ue)
                        chk(s_n == r_n[0] && s_m == r_m[0] && s_dtheta == ue_sdth && s_idx == 0, "s_* UE nach kout");
                    warte(2);
                end
            end
        end
    endtask

    // ------------------------------------------------------------------ Ablauf
    initial begin
        for (i = 0; i < 64; i = i + 1) begin
            r_n[i] = 0; r_m[i] = 0; r_e[i] = 0; r_dth[i] = 0; r_nn[i] = 0; r_cfr[i] = 0; r_cfi[i] = 0; r_tau[i] = 0;
        end
        for (i = 0; i < 64*22; i = i + 1) r_hg[i] = 0;
        ue_sdth = 0;
        warte(5);
        rst = 0;
        warte(2);
        chk(s_n == 0 && s_m == 0 && s_dtheta == 0 && s_idx == 0 && !b_valid && !cnt_neu, "Ruhe nach rst");

        // ---- BS: alle, dann zwei Runden über alle 64 Verbindungen (Runde 2 in anderer Reihenfolge)
        befehl(2'd3, 6'd0, 0);
        warte(200);
        for (i = 0; i < 64; i = i + 1) slot(i[5:0], 0, 0, 32'h1000 + i, 8'd1, 0, 4'd0);
        for (i = 0; i < 64; i = i + 1) slot(((i * 37 + 11) % 64), 0, 0, 32'h2000 + i, 8'd2, 0, 4'd0);
        for (i = 0; i < 64; i = i + 1) slot(((i * 13 + 5) % 64), 0, 0, 32'h2800 + i, 8'd9, 0, 4'd0);
        for (i = 0; i < 64; i = i + 1) sch(i[5:0]);

        // ---- Befehle; zwei derselben Art im Abstand von 9 Takten
        befehl(2'd1, 6'd3, 0); warte(8); befehl(2'd1, 6'd4, 0);
        befehl(2'd2, 6'd5, 0); warte(8); befehl(2'd2, 6'd6, 0);
        befehl(2'd0, 6'd7, 32'hCAFE_0007); warte(8); befehl(2'd0, 6'd8, 32'hCAFE_0008);
        warte(20);
        for (i = 3; i < 9; i = i + 1) sch(i[5:0]);
        for (i = 3; i < 9; i = i + 1) slot(i[5:0], 0, 0, 32'h3000 + i, 8'd3, 0, 4'd0);

        // ---- Vorrang und Merker: Befehl mitten im Schlitz, im Takt der Annahme, auf wartenden Auftrag
        slot(6'd10, 0, 0, 32'h4000, 8'd4, 0, 4'd5);
        slot(6'd11, 0, 0, 32'h4001, 8'd4, 0, 4'd4);
        slot(6'd13, 0, 0, 32'h4002, 8'd4, 0, 4'd6);
        slot(6'd14, 0, 0, 32'h4003, 8'd4, 0, 4'd8);
        for (i = 10; i < 15; i = i + 1) begin sch(i[5:0]); slot(i[5:0], 0, 0, 32'h4100 + i, 8'd5, 0, 4'd0); end

        // ---- abgelehnter Auftrag (b_err), ng_rst mitten im Schlitz
        slot(6'd15, 0, 0, 32'h5000, 8'd6, 0, 4'd1);
        slot(6'd15, 0, 0, 32'h5001, 8'd6, 0, 4'd0);
        slot(6'd16, 0, 0, 32'h5002, 8'd6, 0, 4'd2);
        slot(6'd16, 0, 0, 32'h5003, 8'd7, 0, 4'd0);
        sch(6'd16);

        // ---- cnt_neu: gestörter Schlitz nach n > 0, Sprung, normal, ohne Kontext
        slot(6'd17, 0, 0, 32'h6000, 8'd7, 0, 4'd3);
        slot(6'd17, 0, 0, 32'h6001, 8'd7, 1, 4'd0);
        slot(6'd18, 0, 0, 32'h6002, 8'd7, 0, 4'd0);
        slot(6'd19, 1, 0, 32'h6003, 8'd7, 1, 4'd0);

        // ---- verfallener Auftrag: während des Lesens und nach b_valid
        a_idx = 6'd20; a_ohne = 0; a_vorw0 = 0; a_valid = 1; b_ready = 0;
        warte(4); a_valid = 0; #1 chk(!b_valid, "Verfall im Lesen");
        warte(2);
        a_idx = 6'd21; a_valid = 1;
        k = 0; while (!b_valid && k < 80) begin @(negedge clk); k = k + 1; end
        chk(b_valid, "b_valid vor Verfall");
        a_valid = 0; #1 chk(!b_valid && !a_ready, "Verfall nach b_valid");
        warte(2);
        slot(6'd22, 0, 0, 32'h7000, 8'd8, 0, 4'd0);
        slot(6'd21, 0, 0, 32'h7001, 8'd8, 0, 4'd0);

        // ---- ohne Kontext und Vorwissen Ablage 0: nichts wird geschrieben
        slot(6'd23, 1, 0, 32'h7100, 8'd10, 0, 4'd0);
        slot(6'd24, 1, 1, 32'h7101, 8'd10, 0, 4'd0);
        slot(6'd23, 0, 0, 32'h7102, 8'd11, 0, 4'd0);
        slot(6'd24, 0, 0, 32'h7103, 8'd11, 0, 4'd0);

        // ---- je ein Befehl jeder Art, während alle läuft; gleichzeitig im selben Wort
        befehl(2'd3, 6'd0, 0);
        warte(3); befehl(2'd0, 6'd30, 32'hBEEF_0030);
        warte(3); befehl(2'd1, 6'd31, 0);
        warte(3); befehl(2'd2, 6'd32, 0);
        warte(200);
        for (i = 0; i < 64; i = i + 1) sch(i[5:0]);
        slot(6'd30, 0, 0, 32'h8000, 8'd12, 0, 4'd0);
        slot(6'd33, 0, 0, 32'h8001, 8'd12, 0, 4'd0);
        slot(6'd33, 0, 0, 32'h8002, 8'd13, 0, 4'd0);
        c_idx = 6'd33; c_alle = 1; c_clr = 1; c_hg_neu = 1;
        for (k = 0; k < 64; k = k + 1) ref_clr(k[5:0]);
        @(negedge clk); c_alle = 0; c_clr = 0; c_hg_neu = 0;
        warte(200);
        sch(6'd33);

        // ---- Reset rst: Arbeitsregister 0, Speicher bleibt
        slot(6'd40, 0, 0, 32'h9000, 8'd14, 0, 4'd0);
        warte(10);                          // Skalare geschrieben (rst setzt den Ablauf zurück, Regel 7)
        rst = 1; warte(3); rst = 0; c_idx = 6'd0;
        #1 chk(s_n == 0 && s_m == 0 && s_dtheta == 0 && s_idx == 0, "Arbeitsregister nach rst");
        slot(6'd40, 0, 0, 32'h9001, 8'd15, 0, 4'd0);
        sch(6'd40);

        // ---- UE: Verbindung 0, Arbeitsregister mit derselben Flanke
        rst = 1; rolle_ue = 1; warte(3); rst = 0;
        ue_sdth = 0;
        ev_gain = 1; ref_clr(6'd0); @(negedge clk); ev_gain = 0;
        chk(s_n == 0 && s_m == 0 && s_idx == 0, "UE ev_gain");
        befehl(2'd0, 6'd9, 32'h1234_5678);
        chk(s_n == 1 && s_dtheta == 32'h1234_5678 && s_idx == 0, "UE NG_KTX sofort");
        slot(6'd17, 0, 0, 32'hA000, 8'd16, 0, 4'd0);
        slot(6'd5, 0, 0, 32'hA001, 8'd17, 0, 4'd0);
        slot(6'd5, 0, 0, 32'hA002, 8'd18, 0, 4'd5);
        slot(6'd5, 0, 0, 32'hA003, 8'd19, 0, 4'd0);
        slot(6'd5, 0, 0, 32'hA004, 8'd20, 0, 4'd7);
        slot(6'd5, 0, 0, 32'hA005, 8'd21, 0, 4'd0);
        ev_gain = 1; c_idx = 6'd44; c_wr = 1; c_wdata = 32'h0BAD_F00D;
        ref_clr(6'd0); r_n[0] = 1; r_dth[0] = 32'h0BAD_F00D; ue_sdth = 32'h0BAD_F00D;
        @(negedge clk); ev_gain = 0; c_wr = 0;
        chk(s_n == 1 && s_m == 0 && s_dtheta == 32'h0BAD_F00D, "UE Befehl vor ev_gain");
        slot(6'd2, 0, 0, 32'hA006, 8'd22, 0, 4'd0);
        befehl(2'd1, 6'd7, 0);
        chk(s_n == 0 && s_m == 0 && s_dtheta == ue_sdth, "UE clr läßt dtheta");
        slot(6'd3, 0, 0, 32'hA007, 8'd23, 0, 4'd0);

        $display("NG_TB_RESULT ctx_ram %s checks=%0d failed=%0d", (failed == 0 && checks > 0) ? "PASS" : "FAIL",
                 checks, failed);
        $finish;
    end

    initial begin
        #20000000;
        $display("FEHL Zeitgrenze");
        $display("NG_TB_RESULT ctx_ram FAIL checks=%0d failed=%0d", checks, failed + 1);
        $finish;
    end
endmodule

`default_nettype wire
