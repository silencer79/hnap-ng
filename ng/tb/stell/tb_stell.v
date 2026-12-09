// tb_stell.v - Testbench für ng/rtl/ng_stell.v (HNAP-NG C4.6, c4_naht.md §2.6, §5.3; Plan C4.15 „stell")
//
// ng_stell am echten hnap_timebase (UE, Schleifentest role_rx = 0: tx = M − 34·68 + TA) und am echten hnap_ptt
// (lead 68, tail 34); die Antworten la_stb/la_on von ng_tx_ctl bildet die Testbench nach: zu jedem pt_sym_start im
// nächsten Takt la_stb = 1, la_on = Symbol (pt_sf, pt_sym) wird gesendet. Last: keine, oder jedes Symbol jedes
// Unterrahmens gesendet außer einer Lücke von gl Symbolen ab Symbol gs.
//
// Beobachtung: wirksamer ganzer Zeitvorhalt der Zeitbasis eff = (Sendeposition − t_abs) mod 34 816 − eff0 (eff0
// gemessen mit TA = 0). Ständige Prüfungen (je tb_stb): M1 eff ändert sich nie bei PTT ein (kein Sprung mitten in
// einer Sendung); M3 steht timing_advance seit mindestens 2 tb_stb auf dem Ist und tx_pend = 0, ist eff = Ist[15:3]
// (ganzer Teil und Bruchteil nie gemischt). Bei jedem stell_done (M2): PTT aus, aktuelles und voriges Symbol
// ungesendet, eff = neuer Ist[15:3], ta_frac/pegel = Ist.
// Ergebnis: letzte Zeile NG_TB_RESULT stell PASS|FAIL checks=<n> failed=<m>; Fehler als Zeilen „FEHL …".
`timescale 1ns/1ps
`default_nettype none

module tb_stell;
    localparam integer CPS   = 64;              // Takte je Abtastwert (> 55 Takte Umrechnung der Zeitbasis)
    localparam integer FRAME = 34816;
    localparam integer SFSMP = 4352;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    integer n_chk = 0;
    integer n_fail = 0;
    task chk(input ok, input [8*96-1:0] was);
        begin
            n_chk = n_chk + 1;
            if (!ok) begin
                n_fail = n_fail + 1;
                $display("FEHL %0s (t=%0t)", was, $time);
            end
        end
    endtask

    // ------------------------------------------------------------ Abtasttakt, Rücksetzen
    reg  rst_st = 1'b1, rst_tb = 1'b1, rst_pt = 1'b1, run = 1'b0;
    reg  smp_stb = 1'b0;
    integer cps_n = 0;
    always @(posedge clk) begin
        cps_n   <= (cps_n == CPS - 1) ? 0 : cps_n + 1;
        smp_stb <= (cps_n == CPS - 1);
    end

    // ------------------------------------------------------------ Stellwerk
    reg  [15:0] ng_ta_soll = 16'd0;
    reg  [6:0]  ng_pegel_soll = 7'd0;
    reg  [19:0] ng_stell_ab = 20'd0;
    reg         ng_stell_wr = 1'b0;
    reg  [12:0] ta_alt = 13'd0;
    reg         ta_alt_wr = 1'b0;
    wire [12:0] timing_advance;
    wire [2:0]  ta_frac;
    wire [6:0]  pegel;
    wire [15:0] ng_ta_ist;
    wire [6:0]  ng_pegel_ist;
    wire        stell_wirksam, stell_done;

    wire        tb_stb, tx_sym_start, tx_jump, tx_pend, tx_idle, pt_sym_start;
    wire [15:0] tx_frame, pt_frame;
    wire [2:0]  tx_sf, pt_sf;
    wire [5:0]  tx_sym, pt_sym;
    wire [6:0]  tx_smp;
    wire [47:0] t_abs;
    wire        ptt_state;

    ng_stell dut (
        .clk(clk), .rst(rst_st),
        .ng_ta_soll(ng_ta_soll), .ng_pegel_soll(ng_pegel_soll), .ng_stell_ab(ng_stell_ab), .ng_stell_wr(ng_stell_wr),
        .ta_alt(ta_alt), .ta_alt_wr(ta_alt_wr),
        .tb_stb(tb_stb), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym_start(tx_sym_start), .tx_jump(tx_jump),
        .tx_pend(tx_pend), .tx_idle(tx_idle),
        .timing_advance(timing_advance), .ta_frac(ta_frac), .pegel(pegel), .ng_ta_ist(ng_ta_ist),
        .ng_pegel_ist(ng_pegel_ist), .stell_wirksam(stell_wirksam), .stell_done(stell_done)
    );

    /* verilator lint_off PINCONNECTEMPTY */
    hnap_timebase u_tb (
        .clk(clk), .rst(rst_tb), .smp_stb(smp_stb),
        .run(run), .role_tx(1'b1), .role_rx(1'b0), .rx_offset_smp(16'd0), .ul_offset_smp(16'd0),
        .timing_advance(timing_advance), .ptt_lead(12'd68), .sched_sym(6'd0), .latch_lead(4'd4),
        .smp_tick_n(13'd0), .epoch_stb(1'b0), .epoch_t(48'd0), .tx_idle(tx_idle), .tx_quiet(1'b0),
        .tb_stb(tb_stb), .tb_valid(), .t_abs(t_abs), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .tx_smp(tx_smp), .rx_frame(), .rx_sf(), .rx_sym(), .rx_smp(), .pt_frame(pt_frame), .pt_sf(pt_sf),
        .pt_sym(pt_sym), .pt_smp(), .lt_frame(), .lt_sf(), .lt_sym(), .lt_smp(), .tb_tx(), .tb_rx(),
        .tx_sym_start(tx_sym_start), .rx_sym_start(), .rx_sym_end(), .pt_sym_start(pt_sym_start),
        .lt_sym_start(), .sf_tick(), .resync_arm(), .ra_window(), .smp_tick(), .tx_jump(tx_jump),
        .tx_jump_big(), .rx_jump(), .rx_jump_big(), .pt_jump_big(), .lt_jump_big(), .tb_restart(),
        .tb_lost(), .epoch_valid(), .epoch_err(), .tx_pend(tx_pend), .cfg_upd()
    );

    reg la_stb = 1'b0, la_on = 1'b0;
    hnap_ptt u_ptt (
        .clk(clk), .rst(rst_pt), .tb_stb(tb_stb), .role_tx(1'b1),
        .lead(12'd68), .tail(12'd34), .pol(1'b0), .force_on(1'b0), .src(1'b0), .compat_gap(1'b0),
        .la_stb(la_stb), .la_on(la_on), .la_ulctrl(1'b0),
        .ptt_o(), .ptt_state(ptt_state), .ptt_auto(), .tx_idle(tx_idle)
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // ------------------------------------------------------------ Nachbildung ng_tx_ctl (Antwort auf die Vorschau)
    reg     last = 1'b0;            // 1 = Lückenlast
    integer gs = 0, gl = 0;
    function automatic sent(input integer sym);
        sent = last && !(sym >= gs && sym < gs + gl);
    endfunction
    always @(posedge clk) begin
        la_stb <= pt_sym_start;
        la_on  <= pt_sym_start && sent(pt_sym);
    end

    // ------------------------------------------------------------ Beobachtung
    integer eff0 = 0;
    integer eff, eff_prev;
    reg     eff_ok = 1'b0;          // eff_prev gültig
    reg     bezug = 1'b0;           // eff0 gemessen
    integer stab = 0;
    integer n_m1 = 0, n_m3 = 0, n_done = 0;
    reg  [15:0] d_frame;
    reg  [2:0]  d_sf;
    reg  [5:0]  d_sym;
    reg         done_seen = 1'b0;
    reg  [12:0] ta_prev = 13'd0;
    function automatic integer eff_jetzt;
        integer p, m;
        begin
            p = ({29'd0, tx_sf} * 64 + {26'd0, tx_sym}) * 68 + {25'd0, tx_smp};
            m = $signed({1'b0, 30'(t_abs % 48'd34816)});
            eff_jetzt = (p - m + 3 * FRAME - eff0) % FRAME;
        end
    endfunction

    always @(posedge clk) begin
        if (rst_tb || !run || !bezug)
            eff_ok <= 1'b0;
        else if (tb_stb) begin
            eff = eff_jetzt();
            if (eff_ok && eff != eff_prev && ptt_state) begin
                n_m1 = n_m1 + 1;
                $display("FEHL M1 Sprung %0d -> %0d bei PTT ein (sf %0d sym %0d)", eff_prev, eff, tx_sf, tx_sym);
            end
            if (timing_advance != ng_ta_ist[15:3] || timing_advance != ta_prev)
                stab = 0;
            else if (stab < 2)
                stab = stab + 1;
            if (stab >= 2 && !tx_pend && eff_ok && eff != {19'd0, ng_ta_ist[15:3]}) begin
                n_m3 = n_m3 + 1;
                if (n_m3 <= 5)
                    $display("FEHL M3 eff %0d != Ist %0d (sf %0d sym %0d)", eff, ng_ta_ist[15:3], tx_sf, tx_sym);
            end
            eff_prev = eff;
            eff_ok   <= 1'b1;
            ta_prev  <= timing_advance;
        end
        if (stell_done) begin
            n_done    = n_done + 1;
            d_frame   <= tx_frame;
            d_sf      <= tx_sf;
            d_sym     <= tx_sym;
            done_seen <= 1'b1;
            chk(!ptt_state, "M2 PTT aus bei stell_done");
            chk(!sent(tx_sym) && !sent((tx_sym + 63) % 64), "M2 aktuelles und voriges Symbol ungesendet");
            chk(eff_jetzt() == {19'd0, ng_ta_ist[15:3]}, "M2 Zeitbasis hat den neuen ganzen Teil");
            chk(ta_frac == ng_ta_ist[2:0] && pegel == ng_pegel_ist, "M2 ta_frac und pegel = Ist");
            chk(stell_wirksam, "M2 stell_wirksam");
        end
    end

    // ------------------------------------------------------------ Hilfen
    task tick(input integer n);
        integer i;
        begin
            for (i = 0; i < n; i = i + 1) @(posedge clk);
        end
    endtask
    function [18:0] jetzt;
        jetzt = {tx_frame, tx_sf};
    endfunction
    task auf_sf(input [18:0] fs);       // bis zum ersten tb_stb in Unterrahmen fs
        begin
            @(posedge clk);
            while (!(tb_stb && {tx_frame, tx_sf} == fs)) @(posedge clk);
        end
    endtask
    task auf_sym(input integer s);      // bis zum Beginn von Symbol s
        begin
            @(posedge clk);
            while (!(tb_stb && tx_sym_start && tx_sym == s[5:0])) @(posedge clk);
        end
    endtask
    task auftrag(input [15:0] ta, input [6:0] pg, input sch, input [18:0] fs);
        begin
            @(negedge clk);
            ng_ta_soll = ta; ng_pegel_soll = pg; ng_stell_ab = {sch, fs}; ng_stell_wr = 1'b1;
            @(negedge clk);
            ng_stell_wr = 1'b0;
            done_seen = 1'b0;
        end
    endtask
    task warte_done(input integer max_smp, output ok);
        integer i;
        begin
            ok = 1'b0;
            for (i = 0; i < max_smp * CPS && !ok; i = i + 1) begin
                @(posedge clk);
                if (stell_done) ok = 1'b1;
            end
            @(posedge clk);
            chk(!stell_done, "stell_done ist ein Puls von einem Takt");
        end
    endtask

    // ------------------------------------------------------------ Ablauf
    reg     ok;
    reg [18:0] ziel;
    integer nd;
    initial begin
        tick(20);
        rst_tb = 1'b0; rst_pt = 1'b0; rst_st = 1'b0;
        @(negedge clk) run = 1'b1;
        tick(3 * SFSMP * CPS / 4);

        // ---- T1 Reset
        chk(ng_ta_ist == 0 && ng_pegel_ist == 0 && timing_advance == 0 && ta_frac == 0 && pegel == 0,
            "T1 nach rst Ist = 0");
        chk(!stell_wirksam && !stell_done, "T1 nach rst kein stell_wirksam/stell_done");
        @(posedge clk); while (!tb_stb) @(posedge clk);
        @(posedge clk);
        eff0 = 0;
        eff0 = eff_jetzt();
        bezug = 1'b1;
        $display("eff0 = %0d", eff0);

        // ---- T2 ohne Last, ganzer Teil und Bruchteil vorwärts, Dämpfung
        ziel = jetzt() + 19'd2;
        auftrag(16'h0055, 7'd4, 1'b1, ziel);
        auf_sf(ziel - 19'd1); auf_sym(63);
        chk(ng_ta_ist == 0 && timing_advance == 0 && pegel == 0, "T2 vor dem Stellzeitpunkt unverändert");
        chk(!stell_wirksam, "T2 stell_wirksam 0 nach Schreiben");
        warte_done(2 * SFSMP, ok);
        chk(ok, "T2 Übernahme erfolgt");
        chk({d_frame, d_sf} == ziel && d_sym <= 2, "T2 Übernahme am Anfang des vereinbarten Unterrahmens");
        chk(ng_ta_ist == 16'h0055 && ta_frac == 3'd5 && timing_advance == 13'd10 && pegel == 7'd4,
            "T2 Ist = Soll (10 + 5/8, Dämpfung 4)");
        chk(stell_wirksam, "T2 stell_wirksam");

        // ---- T3 ohne Last, rückwärts (ganzer Teil und Bruchteil kleiner)
        ziel = jetzt() + 19'd2;
        auftrag(16'h0043, 7'd0, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel && d_sym <= 2, "T3 Übernahme im vereinbarten Unterrahmen");
        chk(ng_ta_ist == 16'h0043 && ta_frac == 3'd3 && timing_advance == 13'd8 && pegel == 7'd0, "T3 Ist = 8 + 3/8");

        // ---- T4 nur Bruchteil
        ziel = jetzt() + 19'd1;
        auftrag(16'h0046, 7'd2, 1'b1, ziel);
        warte_done(2 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel && d_sym <= 2, "T4 nur Bruchteil: Übernahme im vereinbarten Unterrahmen");
        chk(ng_ta_ist == 16'h0046 && ta_frac == 3'd6 && pegel == 7'd2, "T4 Ist = 8 + 6/8");

        // ---- T5 großer Schritt (+200, in Schritten zu 67) und zurück
        ziel = jetzt() + 19'd2;
        auftrag(16'd1664, 7'd2, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel, "T5 großer Schritt vorwärts im vereinbarten Unterrahmen");
        chk(ng_ta_ist == 16'd1664, "T5 Ist = 208");
        ziel = jetzt() + 19'd2;
        auftrag(16'h0041, 7'd2, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel, "T5 großer Schritt rückwärts im vereinbarten Unterrahmen");
        chk(ng_ta_ist == 16'h0041 && ta_frac == 3'd1, "T5 Ist = 8 + 1/8");

        // ---- T6 volle Last, Lücke 6 Symbole (20 ... 25)
        last = 1'b1; gs = 20; gl = 6;
        auf_sf(jetzt() + 19'd2);
        ziel = jetzt() + 19'd2;
        auftrag(16'h0049, 7'd8, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel, "T6 Last/Lücke 6: Übernahme im vereinbarten Unterrahmen");
        chk(d_sym >= 22 && d_sym <= 25, "T6 Übernahme frühestens an der Grenze zum dritten Lückensymbol");
        chk(ng_ta_ist == 16'h0049 && pegel == 7'd8, "T6 Ist = 9 + 1/8, Dämpfung 8");

        // ---- T6b volle Last, Lücke 5 Symbole (40 ... 44)
        gs = 40; gl = 5;
        auf_sf(jetzt() + 19'd2);
        ziel = jetzt() + 19'd2;
        auftrag(16'h0052, 7'd9, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(ok && {d_frame, d_sf} == ziel, "T6b Last/Lücke 5: Übernahme im vereinbarten Unterrahmen");
        chk(d_sym >= 42 && d_sym <= 44, "T6b Übernahme in der Lücke ab dem dritten Symbol");
        chk(ng_ta_ist == 16'h0052 && pegel == 7'd9, "T6b Ist = 10 + 2/8");

        // ---- T7 Lücke 4: keine Übernahme; neuer Auftrag während fällig; Last aus
        gs = 20; gl = 4;
        auf_sf(jetzt() + 19'd2);
        ziel = jetzt() + 19'd1;
        auftrag(16'h0061, 7'd12, 1'b1, ziel);
        warte_done(3 * SFSMP, ok);
        chk(!ok, "T7 Lücke 4: keine Übernahme in 3 Unterrahmen");
        chk(timing_advance == 13'd12 && ng_ta_ist == 16'h0052, "T7 fällig: timing_advance = Soll, Ist alt");
        auftrag(16'h0073, 7'd20, 1'b1, jetzt() + 19'd5);
        tick(SFSMP * CPS / 2);
        chk(timing_advance == 13'd14 && !done_seen && !stell_wirksam, "T7 neuer Auftrag: bleibt fällig, neues Soll");
        @(negedge clk) last = 1'b0;
        warte_done(SFSMP, ok);
        chk(ok, "T7 nach Lastende Übernahme");
        chk(ng_ta_ist == 16'h0073 && pegel == 7'd20, "T7 Ist = neuer Auftrag (14 + 3/8, Dämpfung 20)");

        // ---- T8 TIMING_ADVANCE (alter Weg), sofort fällig, Bruchteil 0, Dämpfung bleibt
        @(negedge clk); ta_alt = 13'd11; ta_alt_wr = 1'b1;
        @(negedge clk); ta_alt_wr = 1'b0;
        chk(timing_advance == 13'd11 && ng_ta_ist == 16'h0073, "T8 timing_advance sofort, Ist noch alt");
        warte_done(SFSMP / 8, ok);
        chk(ok, "T8 alter Weg: Übernahme an der nächsten Grenze");
        chk(ng_ta_ist == 16'd88 && ta_frac == 3'd0 && pegel == 7'd20, "T8 Ist = 11 + 0/8, Dämpfung unverändert");

        // ---- T9 Rücknahme vor dem Stellzeitpunkt
        ziel = jetzt() + 19'd2;
        auftrag(16'h0077, 7'd30, 1'b1, ziel);
        tick(SFSMP * CPS / 2);
        auftrag(16'h0077, 7'd30, 1'b0, ziel);
        warte_done(4 * SFSMP, ok);
        chk(!ok && ng_ta_ist == 16'd88 && timing_advance == 13'd11 && pegel == 7'd20, "T9 Rücknahme: keine Übernahme");
        chk(!stell_wirksam, "T9 stell_wirksam 0 nach Schreiben");

        // ---- T10 kein Hängen nach Rücksetzen der Zeitbasis (CTRL.rst_tb)
        last = 1'b1; gs = 20; gl = 4;
        auf_sf(jetzt() + 19'd2);
        auftrag(16'h0078, 7'd5, 1'b1, jetzt() + 19'd1);
        warte_done(2 * SFSMP, ok);
        chk(!ok && timing_advance == 13'd15, "T10 fällig, wartet unter Last");
        @(negedge clk); run = 1'b0; rst_tb = 1'b1; last = 1'b0;
        tick(200);
        @(negedge clk); rst_tb = 1'b0;
        tick(20);
        @(negedge clk); run = 1'b1;
        warte_done(2 * SFSMP, ok);
        chk(ok, "T10 nach rst_tb Übernahme (kein Hängen)");
        chk(ng_ta_ist == 16'h0078 && pegel == 7'd5, "T10 Ist = 15 + 0/8, Dämpfung 5");
        tick(SFSMP * CPS / 4);

        // ---- T11 Rücksetzen des Stellwerks
        @(negedge clk); rst_st = 1'b1;
        @(negedge clk); rst_st = 1'b0;
        chk(ng_ta_ist == 0 && ng_pegel_ist == 0 && timing_advance == 0 && ta_frac == 0 && pegel == 0
            && !stell_wirksam, "T11 rst: Ist = Soll = 0");
        ziel = jetzt() + 19'd1;
        auftrag(16'h0000, 7'd0, 1'b1, ziel);
        warte_done(2 * SFSMP, ok);
        chk(ok && ng_ta_ist == 0, "T11 nach rst Soll = 0 übernommen");
        tick(SFSMP * CPS / 4);

        // ---- ständige Prüfungen
        chk(n_m1 == 0, "M1 kein Sprung der Zeitbasis bei PTT ein");
        chk(n_m3 == 0, "M3 Zeitbasis = Ist[15:3] außerhalb von Übergängen");
        nd = n_done;
        chk(nd == 11, "Zahl der Übernahmen = 11");
        $display("Übernahmen %0d, M1-Fehler %0d, M3-Fehler %0d", nd, n_m1, n_m3);
        $display("NG_TB_RESULT stell %0s checks=%0d failed=%0d", (n_fail == 0) ? "PASS" : "FAIL", n_chk, n_fail);
        $finish;
    end
endmodule

`default_nettype wire
