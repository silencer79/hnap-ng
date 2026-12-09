// tb_ap25_chest.v - Testbench hnap_chest (AP-25), Ebene B gegen model/hnap_fxp/chest.py
//
// Aufbau: hnap_chest mit direkt angeschlossenem hnap_cordic und hnap_divu #(FRAC = 17)
// (ARCH §6.8 N3: der Arbiter sitzt erst in hnap_rx_top). Zwischen Auftraggeber und Rechenwerk liegt
// ein Bremsglied, das bei +hs_mode=1 Auftrag und Ergebnis zufaellig verzoegert (wie ein Arbiter).
// Sollwerte stammen ausschliesslich aus dem Golden-Model (ap25_prep.py zeichnet chest.estimate auf).
//
// Stimulus  +stim_hex=  je Ereignis 64 Worte 52 bit {e[3:0], re[23:0], im[23:0]}, Bin 0..63
// Sollwerte +cmp_exp=   je Ereignis 40 Worte 55 bit {rexp[6:0], n[5:0], bin[5:0], re[17:0], im[17:0]}
//           +nul_exp=   je Ereignis 64 Worte 36 bit {re, im} nach Bin (NULL-Traeger 0): Inhalt eines
//                       vor jedem Ereignis geloeschten 64-Bin-Speichers, den nur r_valid beschreibt
//           (+cmp_rpt=, +nul_rpt=: Berichte der beiden hnap_tb_cmp-Instanzen)
// Ausgabe   +out_hex=   alle verglichenen Worte (je Ereignis 40 + 64 Zeilen)
// Bericht   +tb_rpt=    "<takte_min> <takte_max> <ereignisse> <takte_gesamt> <resets>
//                        <ignorierte_start> <ignorierte_x> <strobes_max> <stb_abstand_min> <stb_abstand_max>"
//                       Takte = start uebernommen -> done (nur Ereignisse ohne Reset)
// +n_ev=K   Zahl der Ereignisse in den Dateien (1..NMAX); die Stimulusdatei muss genau 64 K Worte haben
// +hs_mode=0  dichteste Folge: Rechenwerke direkt, x-Fenster ohne Pausen
// +hs_mode=1  Zufallspausen an allen vier Handshakes und im x-Strom; zusaetzlich x_valid und
//             start waehrend busy (muessen wirkungslos bleiben)
// +hs_mode=2  ein Zugriff je Strobe: jedes x-Wort und start je ein smp_stb (hnap_tb_strobe,
//             +hnap_strobe_mode=0: 128 Takte fest, =1: 390/391 im Wechsel), Rechenwerke direkt
// +rst_every=K  bei jedem K-ten Ereignis Reset mitten in der Rechnung, danach Ereignis wiederholen
// Budget (PLAN §1 Regel 6, AP-25): start -> done <= BUDGET Takte in hs_mode 0 und 2 (Rechenwerke
// direkt); Ueberschreitung -> $fatal.
`timescale 1ns/1ps
`default_nettype none

module tb_ap25_chest;
    parameter NMAX      = 128;                  // groesste Ereigniszahl je Lauf
    parameter BUDGET    = 6000;                 // Taktgrenze AP-25
    parameter PROJ_FILE = "chest_proj.hex";
    parameter S1_FILE   = "s1_sign.hex";
    parameter TAGW      = 4;
    parameter [TAGW-1:0] TAG = 4'd5;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg                 rst;
    reg                 rst_stb;
    reg                 x_valid;
    reg  [5:0]          x_idx;
    reg  signed [23:0]  x_re;
    reg  signed [23:0]  x_im;
    reg                 start;
    reg  [3:0]          start_e;
    wire                busy;

    wire                c_in_valid, c_in_ready, c_in_mode, c_out_valid, c_out_ready;
    wire signed [23:0]  c_in_x, c_in_y;
    wire signed [17:0]  c_in_angle;
    wire [TAGW-1:0]     c_in_tag;
    wire                d_in_valid, d_in_ready, d_out_valid, d_out_ready;
    wire [23:0]         d_in_n, d_in_d;
    wire [TAGW-1:0]     d_in_tag;

    wire                r_valid, r_last, done;
    wire [5:0]          r_idx, r_bin;
    wire signed [17:0]  r_re, r_im;
    wire signed [6:0]   rexp;

    // Rechenwerke
    wire                k_in_ready, k_out_valid;
    wire [TAGW-1:0]     k_out_tag;
    wire signed [17:0]  k_out_phase;
    wire [24:0]         k_out_mag;
    wire signed [24:0]  k_out_xr, k_out_yr;
    wire                v_in_ready, v_out_valid, v_out_ovf, v_out_dbz;
    wire [23:0]         v_out_q;
    wire [TAGW-1:0]     v_out_tag;
    /* verilator lint_off UNUSEDSIGNAL */
    wire                k_out_mode;         // von hnap_chest nicht benutzte Ausgaenge der Rechenwerke
    wire [27:0]         k_out_mag_m;
    wire [4:0]          k_out_exp;
    wire                k_out_zero;
    wire [23:0]         v_out_r;
    wire [31:0]         stb_mode;
    /* verilator lint_on UNUSEDSIGNAL */

    integer             hs_mode;
    integer             rst_every;
    integer             n_ev;
    reg  [31:0]         lfsr;
    reg                 g_ci, g_co, g_di, g_do;     // Bremsglied: 1 = durchlassen

    assign c_in_ready  = k_in_ready & g_ci;
    assign c_out_valid = k_out_valid & g_co;
    assign d_in_ready  = v_in_ready & g_di;
    assign d_out_valid = v_out_valid & g_do;

    hnap_chest #(.TAGW(TAGW), .TAG(TAG), .PROJ_FILE(PROJ_FILE), .S1_FILE(S1_FILE)) dut (
        .clk(clk), .rst(rst),
        .x_valid(x_valid), .x_idx(x_idx), .x_re(x_re), .x_im(x_im),
        .start(start), .start_e(start_e), .busy(busy),
        .cor_in_valid(c_in_valid), .cor_in_ready(c_in_ready), .cor_in_mode(c_in_mode),
        .cor_in_x(c_in_x), .cor_in_y(c_in_y), .cor_in_angle(c_in_angle), .cor_in_tag(c_in_tag),
        .cor_out_valid(c_out_valid), .cor_out_ready(c_out_ready),
        .cor_out_phase(k_out_phase), .cor_out_mag(k_out_mag), .cor_out_xr(k_out_xr), .cor_out_yr(k_out_yr),
        .div_in_valid(d_in_valid), .div_in_ready(d_in_ready), .div_in_n(d_in_n), .div_in_d(d_in_d),
        .div_in_tag(d_in_tag),
        .div_out_valid(d_out_valid), .div_out_ready(d_out_ready), .div_out_q(v_out_q),
        .r_valid(r_valid), .r_idx(r_idx), .r_bin(r_bin), .r_re(r_re), .r_im(r_im), .r_last(r_last),
        .rexp(rexp), .done(done)
    );

    hnap_cordic #(.TAGW(TAGW)) u_cordic (
        .clk(clk), .rst(rst),
        .in_valid(c_in_valid & g_ci), .in_ready(k_in_ready), .in_mode(c_in_mode),
        .in_x(c_in_x), .in_y(c_in_y), .in_angle(c_in_angle), .in_tag(c_in_tag),
        .out_valid(k_out_valid), .out_ready(c_out_ready & g_co), .out_mode(k_out_mode), .out_tag(k_out_tag),
        .out_phase(k_out_phase), .out_mag(k_out_mag), .out_mag_m(k_out_mag_m), .out_exp(k_out_exp),
        .out_zero(k_out_zero), .out_xr(k_out_xr), .out_yr(k_out_yr)
    );

    hnap_divu #(.FRAC(17), .TAGW(TAGW)) u_divu (
        .clk(clk), .rst(rst),
        .in_valid(d_in_valid & g_di), .in_ready(v_in_ready), .in_n(d_in_n), .in_d(d_in_d), .in_tag(d_in_tag),
        .out_valid(v_out_valid), .out_ready(d_out_ready & g_do), .out_q(v_out_q), .out_r(v_out_r),
        .out_ovf(v_out_ovf), .out_dbz(v_out_dbz), .out_tag(v_out_tag)
    );

    // Strobe-Raster (nur hs_mode 2); eigener Reset, das Raster laeuft ueber eingespielte Resets weiter
    wire                smp_stb;
    wire [31:0]         smp_cnt;
    hnap_tb_strobe #(.MODE(0), .CPS_FIXED(128), .CPS_A(390), .CPS_B(391), .START_GAP(16)) u_stb (
        .clk(clk), .rst(rst_stb), .run(1'b1), .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    // ------------------------------------------------------------ Vergleich
    reg  [54:0] cmp_word;
    reg         cmp_valid;
    reg  [35:0] nul_word;
    reg         nul_valid;
    reg         cmp_done;
    wire        cmp_finished;
    wire        nul_finished;

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(55), .DEPTH(NMAX * 40), .NFIELD(1), .TOL(0), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(1'b0), .valid(cmp_valid), .data(cmp_word), .done(cmp_done),
        .finished(cmp_finished), .n_cmp(), .n_err()
    );
    hnap_tb_cmp #(.NAME("nul"), .WIDTH(36), .DEPTH(NMAX * 64), .NFIELD(1), .TOL(0), .SIGNED(0)) u_nul (
        .clk(clk), .rst(1'b0), .valid(nul_valid), .data(nul_word), .done(cmp_done),
        .finished(nul_finished), .n_cmp(), .n_err()
    );

    // ------------------------------------------------------------ Stimulus, Ablauf
    reg  [51:0]       stim_mem [0:NMAX*64];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer           fd_out;
    integer           fd_rpt;

    reg  [54:0]       rbuf [0:39];
    reg  [35:0]       rbin [0:63];
    integer           nrec;
    integer           cyc;
    integer           t_start;
    integer           s_start;
    integer           lat;
    integer           lat_min;
    integer           lat_max;
    integer           nstb;
    integer           nstb_max;
    integer           stb_last;
    integer           stb_gap;
    integer           stb_gap_min;
    integer           stb_gap_max;
    integer           n_reset;
    integer           n_ign_start;
    integer           n_ign_x;
    integer           ev;
    integer           k;
    integer           inj_at;
    reg               active;           // zwischen start und done
    reg               done_seen;
    reg               abort;
    reg signed [6:0]  rexp_first;
    reg  [51:0]       sw;

    // Stabilitaet der Auftraege unter Gegendruck
    reg               c_hold, d_hold;
    reg  [66:0]       c_hold_w;
    reg  [47:0]       d_hold_w;
    wire [66:0]       c_req_w = {c_in_mode, c_in_x, c_in_y, c_in_angle};
    wire [47:0]       d_req_w = {d_in_n, d_in_d};

    always @(posedge clk) begin
        cyc  <= cyc + 1;
        lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        if (hs_mode == 1) begin
            g_ci <= (lfsr[2:0] != 3'd0);
            g_co <= (lfsr[6:4] > 3'd1);
            g_di <= (lfsr[10:8] != 3'd7);
            g_do <= lfsr[13] | lfsr[14];
        end
        if (smp_stb) begin
            if (stb_last >= 0) begin
                stb_gap = cyc - stb_last;
                if (stb_gap < stb_gap_min) stb_gap_min = stb_gap;
                if (stb_gap > stb_gap_max) stb_gap_max = stb_gap;
            end
            stb_last = cyc;
        end
        if (!rst) begin
            if (start && !busy) begin
                t_start <= cyc;
                s_start <= smp_cnt;
            end
            if (r_valid) begin
                if (!active)
                    $fatal(1, "tb_ap25_chest: r_valid ausserhalb einer Schaetzung");
                if (nrec > 39)
                    $fatal(1, "tb_ap25_chest: mehr als 40 Ergebnisse (Ereignis %0d)", ev);
                if (r_idx !== nrec[5:0])
                    $fatal(1, "tb_ap25_chest: r_idx %0d statt %0d (Ereignis %0d)", r_idx, nrec, ev);
                if (r_last !== (nrec == 39) || done !== r_last)
                    $fatal(1, "tb_ap25_chest: r_last/done falsch bei Ergebnis %0d (Ereignis %0d)", nrec, ev);
                if (nrec == 0)
                    rexp_first <= rexp;
                else if (rexp !== rexp_first)
                    $fatal(1, "tb_ap25_chest: rexp aendert sich waehrend der Ausgabe (Ereignis %0d)", ev);
                rbuf[nrec]  <= {rexp, r_idx, r_bin, r_re, r_im};
                rbin[r_bin] <= {r_re, r_im};
                nrec <= nrec + 1;
            end else if (done || r_last) begin
                $fatal(1, "tb_ap25_chest: done/r_last ohne r_valid");
            end
            if (done) begin
                lat  = cyc - t_start;
                nstb = smp_cnt - s_start;
                if (lat < lat_min) lat_min = lat;
                if (lat > lat_max) lat_max = lat;
                if (nstb > nstb_max) nstb_max = nstb;
                if (hs_mode != 1 && lat > BUDGET)
                    $fatal(1, "tb_ap25_chest: Budget verletzt: %0d Takte > %0d (Ereignis %0d)", lat, BUDGET, ev);
                done_seen <= 1'b1;
            end
            if (busy && !active)
                $fatal(1, "tb_ap25_chest: busy ohne start");
            if (c_hold && (!c_in_valid || c_req_w !== c_hold_w))
                $fatal(1, "tb_ap25_chest: CORDIC-Auftrag aendert sich unter Gegendruck");
            if (d_hold && (!d_in_valid || d_req_w !== d_hold_w))
                $fatal(1, "tb_ap25_chest: Dividierer-Auftrag aendert sich unter Gegendruck");
            if (c_in_valid && c_in_tag !== TAG)
                $fatal(1, "tb_ap25_chest: cor_in_tag falsch");
            if (d_in_valid && (d_in_tag !== TAG || d_in_n !== 24'h800000))
                $fatal(1, "tb_ap25_chest: div_in_tag/div_in_n falsch");
            if ((k_out_valid && k_out_tag !== TAG) || (v_out_valid && v_out_tag !== TAG))
                $fatal(1, "tb_ap25_chest: out_tag der Rechenwerke falsch");
            if (v_out_valid && (v_out_ovf || v_out_dbz))
                $fatal(1, "tb_ap25_chest: Dividierer meldet Ueberlauf (Ereignis %0d)", ev);
            if ((c_out_ready || d_out_ready || c_in_valid || d_in_valid) && !busy)
                $fatal(1, "tb_ap25_chest: Client-Port aktiv ausserhalb einer Schaetzung");
        end
        c_hold   <= c_in_valid && !c_in_ready && !rst;
        c_hold_w <= c_req_w;
        d_hold   <= d_in_valid && !d_in_ready && !rst;
        d_hold_w <= d_req_w;
        if (cyc > 40000 * n_ev + 200000)
            $fatal(1, "tb_ap25_chest: Watchdog");
    end

    task idle_cycles;
        input integer n;
        integer i;
        begin
            for (i = 0; i < n; i = i + 1)
                @(negedge clk);
        end
    endtask

    // auf den naechsten smp_stb warten (Auswertung an der fallenden Flanke)
    task wait_stb;
        integer c0;
        begin
            c0 = smp_cnt;
            while (smp_cnt == c0)
                @(negedge clk);
        end
    endtask

    // ein Ereignis: Fenster laden, starten, auf done warten (oder Reset einspielen)
    task run_event;
        input integer e_idx;
        input integer inject;           // > 0: Reset nach so vielen Takten
        integer i;
        integer waited;
        begin
            abort     = 1'b0;
            done_seen = 1'b0;
            nrec      = 0;
            for (i = 0; i < 64; i = i + 1)
                rbin[i] = 36'd0;
            for (i = 0; i < 64; i = i + 1) begin
                if (hs_mode == 1)
                    idle_cycles({30'd0, lfsr[17:16]});
                if (hs_mode == 2)
                    wait_stb;
                sw      = stim_mem[e_idx * 64 + i];
                x_valid = 1'b1;
                x_idx   = i[5:0];
                x_re    = sw[47:24];
                x_im    = sw[23:0];
                @(negedge clk);
                x_valid = 1'b0;
            end
            if (hs_mode == 1)
                idle_cycles({29'd0, lfsr[20:18]});
            if (hs_mode == 2)
                wait_stb;
            start   = 1'b1;
            start_e = sw[51:48];
            active  = 1'b1;
            @(negedge clk);
            start   = 1'b0;
            waited  = 0;
            while (!done_seen && !abort) begin
                if (inject > 0 && waited == inject) begin
                    abort = 1'b1;
                end else begin
                    // Stoerversuche waehrend busy: duerfen nichts bewirken
                    if (hs_mode == 1 && busy && lfsr[27:23] == 5'd3) begin
                        x_valid = 1'b1;
                        x_idx   = lfsr[5:0];
                        x_re    = lfsr[23:0];
                        x_im    = ~lfsr[25:2];
                        n_ign_x = n_ign_x + 1;
                    end
                    if (hs_mode == 1 && busy && lfsr[31:23] == 9'd77) begin
                        start   = 1'b1;
                        start_e = lfsr[3:0];
                        n_ign_start = n_ign_start + 1;
                    end
                    @(negedge clk);
                    x_valid = 1'b0;
                    start   = 1'b0;
                    start_e = 4'd0;
                    waited  = waited + 1;
                    if (waited > 200000)
                        $fatal(1, "tb_ap25_chest: Ereignis %0d kommt nicht zum Ende", e_idx);
                end
            end
            if (done_seen)
                abort = 1'b0;            // done kam im selben Takt: Ergebnis gilt
            if (abort) begin
                rst = 1'b1;
                idle_cycles(2);
                rst = 1'b0;
                n_reset = n_reset + 1;
                idle_cycles(1);
            end
            active = 1'b0;
        end
    endtask

    initial begin
        if (!$value$plusargs("stim_hex=%s", stim_file))
            $fatal(1, "tb_ap25_chest: +stim_hex= fehlt");
        if (!$value$plusargs("out_hex=%s", out_file))
            $fatal(1, "tb_ap25_chest: +out_hex= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap25_chest: +tb_rpt= fehlt");
        if (!$value$plusargs("n_ev=%d", n_ev))
            $fatal(1, "tb_ap25_chest: +n_ev= fehlt");
        if (n_ev < 1 || n_ev > NMAX)
            $fatal(1, "tb_ap25_chest: n_ev=%0d ausserhalb 1..%0d", n_ev, NMAX);
        if (!$value$plusargs("hs_mode=%d", hs_mode))
            hs_mode = 0;
        if (hs_mode < 0 || hs_mode > 2)
            $fatal(1, "tb_ap25_chest: hs_mode=%0d unbekannt", hs_mode);
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        $readmemh(stim_file, stim_mem);
        if (^stim_mem[n_ev*64-1] === 1'bx || ^stim_mem[n_ev*64] !== 1'bx)
            $fatal(1, "tb_ap25_chest: Stimulusdatei hat nicht genau 64 * %0d Worte", n_ev);
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0)
            $fatal(1, "tb_ap25_chest: Ausgabedatei nicht schreibbar");
        cyc = 0; t_start = 0; s_start = 0; lat_min = 1000000; lat_max = -1;
        nstb_max = 0; stb_last = -1; stb_gap_min = 1000000; stb_gap_max = 0;
        n_reset = 0; n_ign_start = 0; n_ign_x = 0; nrec = 0;
        lfsr = 32'h25c0ffee;
        g_ci = 1'b1; g_co = 1'b1; g_di = 1'b1; g_do = 1'b1;
        c_hold = 1'b0; d_hold = 1'b0; c_hold_w = 67'd0; d_hold_w = 48'd0;
        active = 1'b0; done_seen = 1'b0; abort = 1'b0; rexp_first = 7'sd0;
        x_valid = 1'b0; x_idx = 6'd0; x_re = 24'sd0; x_im = 24'sd0; start = 1'b0; start_e = 4'd0;
        cmp_valid = 1'b0; nul_valid = 1'b0; cmp_done = 1'b0; cmp_word = 55'd0; nul_word = 36'd0;
        rst = 1'b1;
        rst_stb = 1'b1;
        idle_cycles(4);
        rst = 1'b0;
        rst_stb = 1'b0;
        idle_cycles(2);

        for (ev = 0; ev < n_ev; ev = ev + 1) begin
            inj_at = 0;
            if (rst_every != 0 && (ev % rst_every) == rst_every - 1)
                inj_at = 20 + ((ev * 733 + {16'd0, lfsr[15:0]}) % 3350);
            run_event(ev, inj_at);
            if (abort)
                run_event(ev, 0);
            if (abort || !done_seen || nrec != 40)
                $fatal(1, "tb_ap25_chest: Ereignis %0d nicht abgeschlossen (nrec=%0d)", ev, nrec);
            // Ergebnis an die Vergleicher
            for (k = 0; k < 40; k = k + 1) begin
                cmp_word  = rbuf[k];
                cmp_valid = 1'b1;
                $fwrite(fd_out, "%014x\n", rbuf[k]);
                @(negedge clk);
            end
            cmp_valid = 1'b0;
            for (k = 0; k < 64; k = k + 1) begin
                nul_word  = rbin[k];
                nul_valid = 1'b1;
                $fwrite(fd_out, "%09x\n", rbin[k]);
                @(negedge clk);
            end
            nul_valid = 1'b0;
            // nach done darf nichts mehr kommen (r_valid ausserhalb -> $fatal)
            idle_cycles(3);
        end
        if (busy)
            $fatal(1, "tb_ap25_chest: busy nach dem letzten Ereignis");
        cmp_done = 1'b1;
        @(negedge clk);
        cmp_done = 1'b0;
        idle_cycles(2);
        if (!cmp_finished || !nul_finished)
            $fatal(1, "tb_ap25_chest: Vergleich nicht abgeschlossen");
        $fclose(fd_out);
        fd_rpt = $fopen(rpt_file, "w");
        if (fd_rpt == 0)
            $fatal(1, "tb_ap25_chest: Berichtsdatei nicht schreibbar");
        if (stb_last < 0 || hs_mode != 2) begin
            stb_gap_min = 0;
            stb_gap_max = 0;
        end
        $fwrite(fd_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", lat_min, lat_max, n_ev, cyc, n_reset,
                n_ign_start, n_ign_x, nstb_max, stb_gap_min, stb_gap_max);
        $fclose(fd_rpt);
        $finish;
    end
endmodule

`default_nettype wire
