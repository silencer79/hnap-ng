// tb_ap15_cordic.v - Testbench hnap_cordic (AP-15), Ebene B gegen model/hnap_fxp/cordic.py
//
// Stimulus  +stim_hex=  67 bit {mode, x[23:0], y[23:0], angle[17:0]}       (ap15_prep.py)
// Sollwerte +cmp_exp=  128 bit {mode, phase, mag, mag_m, exp, zero, xr, yr} (hnap_tb_cmp, bitgenau)
// Ausgabe   +out_hex=  alle DUT-Ausgangsworte (fuer Ebene C und den Rastervergleich)
// Bericht   +tb_rpt=   "<lat_vec_min> <lat_vec_max> <lat_rot_min> <lat_rot_max> <n_vec> <n_rot>
//                       <takte> <n_reset>"
// +hs_mode=0  in_valid und out_ready dauernd 1 (dichteste Folge)
// +hs_mode=1  in_valid mit Zufallspausen, out_ready zufaellig (Gegendruck)
// +rst_every=K (0 = aus): bei jedem K-ten Auftrag Reset mitten in der Rechnung, der Auftrag wird
//             danach wiederholt.
// Zusaetzlich geprueft (-> $fatal): out_tag gehoert zum Auftrag, Ausgangsdaten stabil solange
// out_valid & !out_ready, out_valid faellt nicht ohne out_ready, Watchdog.
`timescale 1ns/1ps
`default_nettype none

module tb_ap15_cordic;
    parameter N    = 16;                // Zahl der Faelle (per -P); muss zur Stimulusdatei passen
    parameter TAGW = 8;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg          rst_init;
    reg          rst_inj;
    wire         rst = rst_init | rst_inj;

    reg  [66:0]  stim_mem [0:N];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer      hs_mode;
    integer      rst_every;
    integer      fd_out;
    integer      fd_rpt;

    integer      idx;                   // naechster Auftrag
    integer      nout;                  // ausgegebene Ergebnisse
    integer      cyc;
    integer      t_acc;
    integer      lat;
    integer      lat_min [0:1];
    integer      lat_max [0:1];
    integer      n_mode [0:1];
    integer      n_reset;
    integer      inj_cnt;
    reg          wait_first;
    reg          cur_mode;
    reg  [31:0]  lfsr;
    reg          gate_r;
    reg          rdy_r;
    reg          done_r;
    reg          hold_r;
    reg  [127:0] hold_word;

    wire [66:0]  sw       = stim_mem[idx];
    wire         in_valid = (idx < N) && !rst && (hs_mode == 0 || gate_r);
    wire         in_ready;
    wire         out_valid;
    wire         out_ready = (hs_mode == 0) ? 1'b1 : rdy_r;
    wire         out_mode;
    wire [TAGW-1:0]    out_tag;
    wire signed [17:0] out_phase;
    wire [24:0]        out_mag;
    wire [27:0]        out_mag_m;
    wire [4:0]         out_exp;
    wire               out_zero;
    wire signed [24:0] out_xr;
    wire signed [24:0] out_yr;
    wire [127:0] out_word = {out_mode, out_phase, out_mag, out_mag_m, out_exp, out_zero, out_xr, out_yr};
    wire         out_fire = out_valid && out_ready && !rst;
    wire         in_fire  = in_valid && in_ready;
    wire         cmp_finished;

    hnap_cordic #(.TAGW(TAGW)) dut (
        .clk(clk), .rst(rst),
        .in_valid(in_valid), .in_ready(in_ready), .in_mode(sw[66]),
        .in_x(sw[65:42]), .in_y(sw[41:18]), .in_angle(sw[17:0]), .in_tag(idx[TAGW-1:0]),
        .out_valid(out_valid), .out_ready(out_ready), .out_mode(out_mode), .out_tag(out_tag),
        .out_phase(out_phase), .out_mag(out_mag), .out_mag_m(out_mag_m), .out_exp(out_exp),
        .out_zero(out_zero), .out_xr(out_xr), .out_yr(out_yr)
    );

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(128), .DEPTH(N), .NFIELD(2), .TOL(0), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(rst_init), .valid(out_fire), .data(out_word), .done(done_r),
        .finished(cmp_finished), .n_cmp(), .n_err()
    );

    initial begin
        if (!$value$plusargs("stim_hex=%s", stim_file))
            $fatal(1, "tb_ap15_cordic: +stim_hex= fehlt");
        if (!$value$plusargs("out_hex=%s", out_file))
            $fatal(1, "tb_ap15_cordic: +out_hex= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap15_cordic: +tb_rpt= fehlt");
        if (!$value$plusargs("hs_mode=%d", hs_mode))
            hs_mode = 0;
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        $readmemh(stim_file, stim_mem);
        if (^stim_mem[N-1] === 1'bx || ^stim_mem[N] !== 1'bx)
            $fatal(1, "tb_ap15_cordic: Stimulusdatei hat nicht genau N Worte");
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0)
            $fatal(1, "tb_ap15_cordic: Ausgabedatei nicht schreibbar");
        idx = 0; nout = 0; cyc = 0; t_acc = 0; n_reset = 0; inj_cnt = 0;
        lat_min[0] = 1000000; lat_min[1] = 1000000; lat_max[0] = -1; lat_max[1] = -1;
        n_mode[0] = 0; n_mode[1] = 0;
        wait_first = 1'b0; cur_mode = 1'b0; lfsr = 32'h15ac0de1;
        gate_r = 1'b0; rdy_r = 1'b0; done_r = 1'b0; hold_r = 1'b0; hold_word = 128'd0;
        rst_inj = 1'b0;
        rst_init = 1'b1;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst_init = 1'b0;
    end

    always @(posedge clk) begin
        cyc  <= cyc + 1;
        lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        if (cyc > 400 * N + 100000)
            $fatal(1, "tb_ap15_cordic: Watchdog");

        // Ein-/Ausgangsraster im Zufallsmodus
        if (!gate_r || in_fire)
            gate_r <= (lfsr[3:0] < 4'd11);
        rdy_r <= (lfsr[9:7] < 3'd3) | (lfsr[15:12] == 4'd5 ? 1'b0 : lfsr[20]);

        // Auftrag angenommen
        if (in_fire) begin
            t_acc      <= cyc;
            wait_first <= 1'b1;
            cur_mode   <= sw[66];
            idx        <= idx + 1;
            if (rst_every != 0 && ((idx + 1) % rst_every) == 0 && inj_cnt == 0)
                inj_cnt <= 5 + (idx % 17);          // Reset nach 5..21 Takten
        end

        // Reset mitten in der Rechnung, Auftrag wiederholen
        if (inj_cnt > 3) begin
            inj_cnt <= inj_cnt - 1;
        end else if (inj_cnt == 3) begin
            rst_inj    <= 1'b1;
            idx        <= idx - 1;
            wait_first <= 1'b0;
            n_reset    <= n_reset + 1;
            inj_cnt    <= 2;
        end else if (inj_cnt == 2) begin
            inj_cnt <= 1;
        end else if (inj_cnt == 1) begin
            rst_inj <= 1'b0;
            inj_cnt <= -1;                           // dieser Auftrag wird nicht noch einmal gestoert
        end
        if (inj_cnt == -1 && in_fire)
            inj_cnt <= 0;

        // Latenz: Uebernahmetakt bis erster Takt mit out_valid
        if (wait_first && out_valid && !rst) begin
            lat = cyc - t_acc;
            if (lat < lat_min[cur_mode]) lat_min[cur_mode] = lat;
            if (lat > lat_max[cur_mode]) lat_max[cur_mode] = lat;
            n_mode[cur_mode] = n_mode[cur_mode] + 1;
            wait_first <= 1'b0;
        end

        // Stabilitaet unter Gegendruck
        if (hold_r && !rst) begin
            if (!out_valid)
                $fatal(1, "tb_ap15_cordic: out_valid faellt ohne out_ready (Ergebnis %0d)", nout);
            if (out_word !== hold_word)
                $fatal(1, "tb_ap15_cordic: Ausgangsdaten aendern sich unter Gegendruck (Ergebnis %0d)", nout);
        end
        hold_r    <= out_valid && !out_ready && !rst;
        hold_word <= out_word;

        // Ergebnis abgenommen
        if (out_fire) begin
            if (out_tag !== nout[TAGW-1:0])
                $fatal(1, "tb_ap15_cordic: out_tag %0d gehoert nicht zu Ergebnis %0d", out_tag, nout);
            $fwrite(fd_out, "%032x\n", out_word);
            nout <= nout + 1;
            if (nout == N - 1)
                done_r <= 1'b1;
        end
        if (done_r)
            done_r <= 1'b0;

        if (cmp_finished) begin
            $fclose(fd_out);
            fd_rpt = $fopen(rpt_file, "w");
            if (fd_rpt == 0)
                $fatal(1, "tb_ap15_cordic: Berichtsdatei nicht schreibbar");
            $fwrite(fd_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d\n", lat_min[0], lat_max[0],
                    lat_min[1], lat_max[1], n_mode[0], n_mode[1], cyc, n_reset);
            $fclose(fd_rpt);
            $finish;
        end
    end
endmodule

`default_nettype wire
