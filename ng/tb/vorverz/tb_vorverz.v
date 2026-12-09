// tb_vorverz.v - Prüfstand von ng/rtl/ng_vorverz.v (Vorverzerrung des Senders, Stand C4r) gegen das Festkommamodell
//                ng/sim/vorverz_fest.py: Ausgang Wert für Wert mit drei Tafeln (Einheit, Zufall, Vorverzerrung mit
//                Anschlag), je einmal ein Wert pro Takt und einmal mit Lücken; feste Latenz LAT; sat Takt für Takt
//                gegen das Modell (Anschlag, sat_clr, rst, en = 0); en = 0 reicht im selben Takt durch; Tafel nach dem
//                Laden = Einheit; Schreiben der Tafel über tab_we.
// Dateien im Arbeitsverzeichnis (run_vorverz.py erzeugt sie): ein.hex, tafel_<fall>.hex, aus_<fall>.hex (vorderste
//   Ziffer 1 = Anschlag), zahl_<fall>.txt mit <fall> = einheit, zufall, vv.
// Schlusszeile: NG_TB_RESULT vorverz PASS|FAIL checks=<n> failed=<m>

`timescale 1ns/1ps
`default_nettype none

module tb_vorverz;
    parameter integer LAT = 7;                      // Soll; run_vorverz.py setzt LAT aus ng/rtl/ng_vorverz.v

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg               rst = 1'b1, en = 1'b0, in_stb = 1'b0, tab_we = 1'b0, sat_clr = 1'b0;
    reg signed [15:0] in_i = 16'sd0, in_q = 16'sd0;
    reg  [8:0]        tab_addr = 9'd0;
    reg  [31:0]       tab_data = 32'd0;
    wire              out_stb, sat;
    wire signed [15:0] out_i, out_q;

    ng_vorverz dut (
        .clk(clk), .rst(rst), .en(en), .in_stb(in_stb), .in_i(in_i), .in_q(in_q),
        .out_stb(out_stb), .out_i(out_i), .out_q(out_q),
        .tab_we(tab_we), .tab_addr(tab_addr), .tab_data(tab_data),
        .sat_clr(sat_clr), .sat(sat)
    );

    localparam NMAX = 32768;
    reg [31:0] ein   [0:NMAX-1];
    reg [35:0] soll  [0:NMAX-1];
    reg [31:0] taf   [0:511];
    integer    t_ein [0:NMAX-1];
    integer checks = 0, failed = 0;
    integer n_ein = 0, n_ans = 0, fh, r, k, a;
    integer takt = 0, n_in = 0, n_out = 0, fehl_werte = 0, fehl_lat = 0, geist = 0, fehl_sat = 0, byp_fehl = 0;
    integer ans_gesehen = 0, n_clr = 0, n_gleich = 0, n_byp = 0;
    reg     pruefe = 1'b0, byp = 1'b0, sat_erw = 1'b0, ans_jetzt = 1'b0, clr_zufall = 1'b0;
    reg [8*8-1:0] fall = "";

    task chk(input ok, input [8*56-1:0] name);
        begin
            checks = checks + 1;
            if (!ok) begin
                failed = failed + 1;
                $display("FEHL %0s", name);
            end
        end
    endtask

    // Beobachter an der steigenden Flanke: sieht Ein- und Ausgänge des ablaufenden Takts (der Prüfling schreibt seine
    // Register erst danach)
    always @(posedge clk) begin
        takt = takt + 1;
        ans_jetzt = 1'b0;
        if (pruefe && en) begin
            if (out_stb) begin
                if (n_out >= n_in) begin                    // Ausgang ohne Eingang
                    geist = geist + 1;
                    if (geist <= 3)
                        $display("FEHL %0s: out_stb ohne Eingang im Takt %0d", fall, takt);
                end else begin
                    if ({out_i, out_q} !== soll[n_out][31:0]) begin
                        fehl_werte = fehl_werte + 1;
                        if (fehl_werte <= 5)
                            $display("FEHL %0s Wert %0d: ein %h ist %h soll %h", fall, n_out, ein[n_out],
                                     {out_i, out_q}, soll[n_out][31:0]);
                    end
                    if (takt - t_ein[n_out] != LAT) begin
                        fehl_lat = fehl_lat + 1;
                        if (fehl_lat <= 3)
                            $display("FEHL %0s Wert %0d: Latenz %0d statt %0d", fall, n_out, takt - t_ein[n_out], LAT);
                    end
                    ans_jetzt = soll[n_out][32];
                    if (ans_jetzt)
                        ans_gesehen = ans_gesehen + 1;
                end
                n_out = n_out + 1;
            end
            if (in_stb) begin
                t_ein[n_in % NMAX] = takt;
                n_in = n_in + 1;
            end
        end
        // sat dieses Takts gegen das Modell, dann der Sollwert für den nächsten Takt
        if (sat !== sat_erw) begin
            fehl_sat = fehl_sat + 1;
            if (fehl_sat <= 5)
                $display("FEHL %0s: sat im Takt %0d ist %b soll %b", fall, takt, sat, sat_erw);
        end
        if (ans_jetzt && sat_clr)
            n_gleich = n_gleich + 1;
        if (sat_clr)
            n_clr = n_clr + 1;
        if (rst || !en)
            sat_erw = 1'b0;
        else if (ans_jetzt)
            sat_erw = 1'b1;                             // Anschlag gewinnt gegen sat_clr im selben Takt
        else if (sat_clr)
            sat_erw = 1'b0;
        // en = 0: out = in
        if (byp && (out_stb !== in_stb || out_i !== in_i || out_q !== in_q))
            byp_fehl = byp_fehl + 1;
    end

    task warte(input integer n);
        begin
            repeat (n) @(negedge clk);
        end
    endtask

    task tafel_schreiben;
        begin
            for (a = 0; a < 512; a = a + 1) begin
                @(negedge clk);
                tab_we = 1'b1; tab_addr = a[8:0]; tab_data = taf[a];
            end
            @(negedge clk);
            tab_we = 1'b0; tab_addr = 9'd0; tab_data = 32'd0;
        end
    endtask

    // f: 0 einheit, 1 zufall, 2 vv
    task lade(input integer f);
        begin
            if (f == 0) begin
                fall = "einheit";
                $readmemh("tafel_einheit.hex", taf);
                $readmemh("aus_einheit.hex", soll);
                fh = $fopen("zahl_einheit.txt", "r");
            end else if (f == 1) begin
                fall = "zufall";
                $readmemh("tafel_zufall.hex", taf);
                $readmemh("aus_zufall.hex", soll);
                fh = $fopen("zahl_zufall.txt", "r");
            end else begin
                fall = "vv";
                $readmemh("tafel_vv.hex", taf);
                $readmemh("aus_vv.hex", soll);
                fh = $fopen("zahl_vv.txt", "r");
            end
            r = $fscanf(fh, "%d %d", n_ein, n_ans);
            $fclose(fh);
        end
    endtask

    task neu;
        begin
            rst = 1'b1; en = 1'b0; pruefe = 1'b0; byp = 1'b0; in_stb = 1'b0; sat_clr = 1'b0;
            warte(3);
            rst = 1'b0;
            warte(2);
        end
    endtask

    task zaehler_null;
        begin
            n_in = 0; n_out = 0; fehl_werte = 0; fehl_lat = 0; geist = 0; fehl_sat = 0; ans_gesehen = 0;
            n_clr = 0; n_gleich = 0;
        end
    endtask

    // modus 0: ein Wert je Takt; modus 1: Lücken (meist 0 ... 3 Takte, jede 32. etwa 20 ... 83 Takte), in den Lücken
    // wechselnde Werte ohne in_stb. clr_zufall = 1: sat_clr in etwa jedem 512. Takt.
    task speise(input integer anzahl, input integer modus);
        integer luecke;
        begin
            for (k = 0; k < anzahl; k = k + 1) begin
                @(negedge clk);
                in_i = ein[k][31:16]; in_q = ein[k][15:0]; in_stb = 1'b1;
                sat_clr = clr_zufall && (($random & 511) == 0);
                if (modus == 1) begin
                    luecke = (($random & 31) == 0) ? (20 + ($random & 63)) : ($random & 3);
                    repeat (luecke) begin
                        @(negedge clk);
                        in_stb = 1'b0; in_i = $random; in_q = $random;
                        sat_clr = clr_zufall && (($random & 511) == 0);
                    end
                end
            end
            @(negedge clk);
            in_stb = 1'b0; sat_clr = 1'b0;
            warte(LAT + 4);
        end
    endtask

    // Ein Lauf mit en = 1: Tafel f (geschrieben über tab_we, wenn schreiben = 1), alle Werte, Prüfung wie das Modell
    task lauf(input integer f, input integer modus, input integer schreiben, input clr);
        begin
            lade(f);
            chk(r == 2 && n_ein > 10000 && n_ein <= NMAX, {fall, " Vektoren gelesen"});
            neu;
            if (schreiben)
                tafel_schreiben;
            zaehler_null; clr_zufall = clr;
            en = 1'b1; pruefe = 1'b1;
            warte(2);
            speise(n_ein, modus);
            chk(n_out == n_ein, {fall, " Zahl der Ausgangswerte"});
            chk(fehl_werte == 0, {fall, " Werte wie im Modell"});
            chk(fehl_lat == 0, {fall, " Latenz LAT für jeden Wert"});
            chk(geist == 0, {fall, " kein out_stb ohne Eingang"});
            chk(ans_gesehen == n_ans, {fall, " Anschläge wie im Modell"});
            chk(fehl_sat == 0, {fall, " sat Takt für Takt wie im Modell"});
            $display("INFO %0s/%0d: %0d Werte, %0d Anschlag, %0d falsch, %0d Latenz, sat_clr %0d (%0d mit Anschlag)",
                     fall, modus, n_out, ans_gesehen, fehl_werte, fehl_lat, n_clr, n_gleich);
            clr_zufall = 1'b0;
        end
    endtask

    initial begin
        $readmemh("ein.hex", ein);

        // ---- Fall 1: Tafel nach dem Laden (nicht geschrieben) = Einheit, ein Wert je Takt; Soll = Eingang
        lauf(0, 0, 0, 1'b0);
        a = 0;
        for (k = 0; k < n_ein; k = k + 1)
            if (soll[k][31:0] !== ein[k] || soll[k][32])
                a = a + 1;
        chk(a == 0 && sat == 1'b0, "Einheit nach dem Laden: aus = ein, kein Anschlag");

        // ---- Fall 2: Zufallstafel, ein Wert je Takt; danach sat = 1, sat_clr löscht im nächsten Takt
        lauf(1, 0, 1, 1'b0);
        chk(sat == 1'b1, "zufall: sat nach Anschlag");
        @(negedge clk); sat_clr = 1'b1;
        @(negedge clk); sat_clr = 1'b0;
        chk(sat == 1'b0, "zufall: sat_clr löscht sat");

        // ---- Fall 3: Vorverzerrung mit Anschlag, ein Wert je Takt, sat_clr zwischendurch
        lauf(2, 0, 1, 1'b1);

        // ---- Fälle 4 ... 6: dieselben Tafeln (über tab_we) mit Lücken
        lauf(0, 1, 1, 1'b0);
        chk(sat == 1'b0, "einheit: kein sat");
        lauf(1, 1, 1, 1'b1);
        lauf(2, 1, 1, 1'b0);
        chk(sat == 1'b1, "vv: sat nach Anschlag");

        // ---- Fall 7: rst löscht sat, die Tafel bleibt
        @(negedge clk); rst = 1'b1;
        @(negedge clk); rst = 1'b0;
        chk(sat == 1'b0, "rst löscht sat");
        zaehler_null; en = 1'b1; pruefe = 1'b1;
        warte(2);
        speise(3000, 0);
        chk(n_out == 3000 && fehl_werte == 0 && fehl_lat == 0 && fehl_sat == 0 && sat == 1'b1,
            "nach rst: Tafel vv unverändert, sat wieder 1");

        // ---- Fall 8: en = 0 reicht im selben Takt durch (auch zwischen den Flanken), sat 0, nichts aus der Pipeline
        @(negedge clk); en = 1'b0; pruefe = 1'b0;
        @(negedge clk);
        chk(sat == 1'b0, "en = 0 löscht sat");
        zaehler_null; byp_fehl = 0; n_byp = 0; byp = 1'b1;
        for (k = 0; k < 4000; k = k + 1) begin
            @(negedge clk);
            in_i = ein[k][31:16]; in_q = ein[k][15:0]; in_stb = ($random & 1);
            sat_clr = (($random & 255) == 0);
            #1;
            if (out_stb !== in_stb || out_i !== in_i || out_q !== in_q)
                byp_fehl = byp_fehl + 1;
            n_byp = n_byp + 1;
            #2;
            in_i = $random; in_q = $random; in_stb = ~in_stb;   // Wechsel mitten im Takt: Ausgang folgt sofort
            #1;
            if (out_stb !== in_stb || out_i !== in_i || out_q !== in_q)
                byp_fehl = byp_fehl + 1;
            n_byp = n_byp + 1;
            in_i = ein[k][31:16]; in_q = ein[k][15:0]; in_stb = ~in_stb;
        end
        @(negedge clk); in_stb = 1'b0; sat_clr = 1'b0;
        warte(2);
        byp = 1'b0;
        chk(byp_fehl == 0 && n_byp == 8000, "en = 0: out = in im selben Takt");
        chk(fehl_sat == 0 && sat == 1'b0, "en = 0: sat bleibt 0 (Tafel vv, Werte am Anschlag)");

        // ---- Fall 9: en = 1 ohne Eingang: die Pipeline ist leer; danach wieder wie das Modell
        zaehler_null; en = 1'b1; pruefe = 1'b1;
        warte(3 * LAT + 5);
        chk(n_out == 0 && geist == 0, "nach en = 0: Pipeline leer, kein out_stb");
        speise(3000, 1);
        chk(n_out == 3000 && fehl_werte == 0 && fehl_lat == 0 && geist == 0 && fehl_sat == 0,
            "nach en = 0 wieder wie das Modell");

        // ---- Fall 10: ein einzelnes Tafelwort über tab_we (Wort von ein[0], hier Stufe 0: -1,0 statt vv)
        pruefe = 1'b0; en = 1'b0;
        @(negedge clk); tab_we = 1'b1; tab_addr = 9'd0; tab_data = 32'hC000_0000;
        @(negedge clk); tab_we = 1'b0;
        en = 1'b1;
        @(negedge clk); in_i = 16'sd700; in_q = -16'sd300; in_stb = 1'b1;      // m2 = 580000 -> Stufe 0
        @(negedge clk); in_stb = 1'b0;
        warte(LAT - 1);                                                          // Takt LAT nach dem Eingang
        #1;
        chk(out_stb == 1'b1 && out_i == -16'sd700 && out_q == 16'sd300, "einzelnes Tafelwort geschrieben");

        $display("NG_TB_RESULT vorverz %s checks=%0d failed=%0d", (failed == 0 && checks > 0) ? "PASS" : "FAIL",
                 checks, failed);
        $finish;
    end

    initial begin
        #100000000;
        $display("FEHL Zeitgrenze");
        $display("NG_TB_RESULT vorverz FAIL checks=%0d failed=%0d", checks, failed + 1);
        $finish;
    end
endmodule

`default_nettype wire
