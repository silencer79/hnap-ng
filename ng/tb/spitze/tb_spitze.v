// tb_spitze.v - Prüfstand von ng/rtl/ng_spitze.v (Spitzenbegrenzung des Senders, Stand C4q) gegen das Festkommamodell
//               ng/sim/spitze_fest.py: Ausgang Wert für Wert, Zähler, Durchreichen mit en = 0, Überlauf.
// Dateien im Arbeitsverzeichnis (run_spitze.py erzeugt sie): ein.hex, tafel_<fall>.hex, aus_<fall>.hex,
//   zahl_<fall>.txt, spitze_kern.hex.
// Schlusszeile: NG_TB_RESULT spitze PASS|FAIL checks=<n> failed=<m>

`timescale 1ns/1ps
`default_nettype none

module tb_spitze;
    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg               rst = 1'b1, en = 1'b0, in_stb = 1'b0, tab_we = 1'b0;
    reg signed [15:0] in_i = 16'sd0, in_q = 16'sd0;
    reg  [8:0]        tab_addr = 9'd0;
    reg  [15:0]       tab_data = 16'd0;
    wire              out_stb, err_ovr;
    wire signed [15:0] out_i, out_q;
    wire [15:0]       cnt_gipfel;
    wire [7:0]        cnt_verw;

    ng_spitze dut (
        .clk(clk), .rst(rst), .en(en), .in_stb(in_stb), .in_i(in_i), .in_q(in_q),
        .out_stb(out_stb), .out_i(out_i), .out_q(out_q),
        .tab_we(tab_we), .tab_addr(tab_addr), .tab_data(tab_data),
        .cnt_gipfel(cnt_gipfel), .cnt_verw(cnt_verw), .err_ovr(err_ovr)
    );

    localparam NMAX = 131072;
    reg [31:0] ein  [0:NMAX-1];
    reg [31:0] soll [0:NMAX-1];
    reg [15:0] taf  [0:511];
    integer checks = 0, failed = 0;
    integer n_ein = 0, n_gipfel = 0, n_verw = 0, fh, r, k, a;
    integer n_out = 0, fehl_werte = 0, ovr_gesehen = 0, n_grenze = 0;
    integer byp_fehl = 0, erster_abstand = 0, t_ein = 0;
    reg     pruefe = 1'b0, byp = 1'b0, stb_d = 1'b0, warte_aus = 1'b0;
    reg [31:0] in_d = 32'd0;

    task chk(input ok, input [8*48-1:0] name);
        begin
            checks = checks + 1;
            if (!ok) begin
                failed = failed + 1;
                $display("FEHL %0s", name);
            end
        end
    endtask

    always @(posedge clk) begin
        if (pruefe && out_stb) begin
            if (n_out < n_grenze && {out_i, out_q} !== soll[n_out]) begin
                fehl_werte = fehl_werte + 1;
                if (fehl_werte <= 5)
                    $display("FEHL Wert %0d: ist %h soll %h", n_out, {out_i, out_q}, soll[n_out]);
            end
            n_out = n_out + 1;
        end
        if (err_ovr)
            ovr_gesehen = ovr_gesehen + 1;
        if (byp) begin                              // en = 0: out = in, genau einen Takt später
            if (out_stb !== stb_d || (stb_d && {out_i, out_q} !== in_d))
                byp_fehl = byp_fehl + 1;
        end
        stb_d <= in_stb;
        in_d  <= {in_i, in_q};
        t_ein = t_ein + 1;                          // Takte seit dem letzten in_stb
        if (in_stb) begin
            t_ein = 0;
            warte_aus = 1'b1;
        end
        if (out_stb && warte_aus) begin
            erster_abstand = t_ein;
            warte_aus = 1'b0;
        end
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
            tab_we = 1'b0;
        end
    endtask

    // modus 0: Abstand 13 Takte (Grenze); modus 1: wie hnap_rate_tx (acht Werte im Abstand 16, dann Pause)
    task speise(input integer anzahl, input integer modus);
        integer luecke;
        begin
            for (k = 0; k < anzahl; k = k + 1) begin
                @(negedge clk);
                in_i = ein[k][31:16]; in_q = ein[k][15:0]; in_stb = 1'b1;
                @(negedge clk);
                in_stb = 1'b0;
                luecke = (modus == 0) ? 11 : (((k % 8) == 7) ? (30 + ($random & 63)) : 14);
                repeat (luecke) @(negedge clk);
            end
            warte(40);
        end
    endtask

    task neu;
        begin
            rst = 1'b1; en = 1'b0; pruefe = 1'b0; byp = 1'b0;
            warte(3);
            rst = 1'b0;
            warte(2);
            n_out = 0; fehl_werte = 0; ovr_gesehen = 0;
        end
    endtask

    task auswerten(input [8*8-1:0] fall);
        begin
            chk(n_out == n_ein, {fall, " Zahl der Ausgangswerte"});
            chk(fehl_werte == 0, {fall, " Werte wie im Modell"});
            chk(ovr_gesehen == 0, {fall, " kein err_ovr"});
            chk(cnt_gipfel == ((n_gipfel - n_verw) & 32'hffff), {fall, " cnt_gipfel"});
            chk(cnt_verw == ((n_verw > 255) ? 8'd255 : n_verw[7:0]), {fall, " cnt_verw"});
            $display("INFO %0s: %0d Werte, %0d Gipfel, %0d verworfen, %0d falsche Werte", fall, n_out, n_gipfel, n_verw,
                     fehl_werte);
        end
    endtask

    initial begin
        $readmemh("ein.hex", ein);

        // ---- Fall 1: Schwelle 7,5 dB, Takt wie hnap_rate_tx
        $readmemh("tafel_s75.hex", taf);
        $readmemh("aus_s75.hex", soll);
        fh = $fopen("zahl_s75.txt", "r"); r = $fscanf(fh, "%d %d %d", n_ein, n_gipfel, n_verw); $fclose(fh);
        chk(r == 3 && n_ein > 1000 && n_ein <= NMAX && n_gipfel > 10, "Vektoren s75 gelesen");
        neu; tafel_schreiben; en = 1'b1; warte(2);
        n_grenze = n_ein; pruefe = 1'b1;
        speise(n_ein, 1);
        auswerten("s75");
        chk(erster_abstand == 13, "out_stb 13 Takte nach in_stb");

        // ---- Fall 2: Schwelle 6 dB, kleinster Abstand 13 Takte
        $readmemh("tafel_s60.hex", taf);
        $readmemh("aus_s60.hex", soll);
        fh = $fopen("zahl_s60.txt", "r"); r = $fscanf(fh, "%d %d %d", n_ein, n_gipfel, n_verw); $fclose(fh);
        chk(r == 3, "Vektoren s60 gelesen");
        neu; tafel_schreiben; en = 1'b1; warte(2);
        n_grenze = n_ein; pruefe = 1'b1;
        speise(n_ein, 0);
        auswerten("s60");

        // ---- Fall 3: Schwelle 4 dB (viele Gipfel, verworfene), Takt wie hnap_rate_tx
        $readmemh("tafel_s40.hex", taf);
        $readmemh("aus_s40.hex", soll);
        fh = $fopen("zahl_s40.txt", "r"); r = $fscanf(fh, "%d %d %d", n_ein, n_gipfel, n_verw); $fclose(fh);
        chk(r == 3 && n_verw > 0, "Vektoren s40 gelesen, mit verworfenen Gipfeln");
        neu; tafel_schreiben; en = 1'b1; warte(2);
        n_grenze = n_ein; pruefe = 1'b1;
        speise(n_ein, 1);
        auswerten("s40");

        // ---- Fall 4: en = 0 reicht durch (ein Takt), danach beginnt en = 1 wieder wie nach dem Rücksetzen
        pruefe = 1'b0;
        en = 1'b0; warte(3);
        byp_fehl = 0; byp = 1'b1;
        for (k = 0; k < 400; k = k + 1) begin
            @(negedge clk);
            in_i = ein[k][31:16]; in_q = ein[k][15:0]; in_stb = 1'b1;
            if ((k % 3) != 0) begin
                @(negedge clk);
                in_stb = 1'b0;
            end
        end
        @(negedge clk); in_stb = 1'b0;
        warte(4);
        byp = 1'b0;
        chk(byp_fehl == 0, "en = 0: out = in nach einem Takt");
        $readmemh("tafel_s75.hex", taf);
        $readmemh("aus_s75.hex", soll);
        tafel_schreiben;
        n_out = 0; fehl_werte = 0; ovr_gesehen = 0;
        en = 1'b1; warte(2);
        n_grenze = 6000; pruefe = 1'b1;
        speise(6000, 1);
        chk(n_out == 6000 && fehl_werte == 0, "nach en = 0 wieder wie nach dem Ruecksetzen");

        // ---- Fall 5: zu dichter Takt meldet err_ovr, der Wert entfällt
        pruefe = 1'b0;
        neu; en = 1'b1; warte(2);
        n_grenze = 0; pruefe = 1'b1;
        @(negedge clk); in_i = 16'sd100; in_q = 16'sd0; in_stb = 1'b1;
        @(negedge clk); in_stb = 1'b0;
        warte(4);
        @(negedge clk); in_stb = 1'b1;
        @(negedge clk); in_stb = 1'b0;
        warte(30);
        chk(ovr_gesehen == 1 && n_out == 1, "err_ovr bei zu dichtem Takt");

        $display("NG_TB_RESULT spitze %s checks=%0d failed=%0d", (failed == 0 && checks > 0) ? "PASS" : "FAIL",
                 checks, failed);
        $finish;
    end

    initial begin
        #900000000;
        $display("FEHL Zeitgrenze");
        $display("NG_TB_RESULT spitze FAIL checks=%0d failed=%0d", checks, failed + 1);
        $finish;
    end
endmodule

`default_nettype wire
