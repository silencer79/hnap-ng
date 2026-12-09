// tb_ap15_divu.v - Testbench hnap_divu (AP-15), Ebene B gegen model/hnap_fxp/divu.py
//
// Stimulus  +stim_hex=  48 bit {n[23:0], d[23:0]}            (ap15_prep.py)
// Sollwerte +cmp_exp=   50 bit {q[23:0], r[23:0], ovf, dbz}  (hnap_tb_cmp, bitgenau)
// Ausgabe   +out_hex=   alle DUT-Ausgangsworte
// Bericht   +tb_rpt=    "<lat_min> <lat_max> <n> <takte> <n_reset>"
// +hs_mode=0|1 und +rst_every=K wie tb_ap15_cordic.v. Parameter FRAC per -P.
`timescale 1ns/1ps
`default_nettype none

module tb_ap15_divu;
    parameter N    = 16;                // Zahl der Faelle (per -P); muss zur Stimulusdatei passen
    parameter FRAC = 0;
    parameter TAGW = 8;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg          rst_init;
    reg          rst_inj;
    wire         rst = rst_init | rst_inj;

    reg  [47:0]  stim_mem [0:N];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] rpt_file;
    integer      hs_mode;
    integer      rst_every;
    integer      fd_out;
    integer      fd_rpt;

    integer      idx;
    integer      nout;
    integer      cyc;
    integer      t_acc;
    integer      lat;
    integer      lat_min;
    integer      lat_max;
    integer      n_lat;
    integer      n_reset;
    integer      inj_cnt;
    reg          wait_first;
    reg  [31:0]  lfsr;
    reg          gate_r;
    reg          rdy_r;
    reg          done_r;
    reg          hold_r;
    reg  [49:0]  hold_word;

    wire [47:0]  sw       = stim_mem[idx];
    wire         in_valid = (idx < N) && !rst && (hs_mode == 0 || gate_r);
    wire         in_ready;
    wire         out_valid;
    wire         out_ready = (hs_mode == 0) ? 1'b1 : rdy_r;
    wire [23:0]  out_q;
    wire [23:0]  out_r;
    wire         out_ovf;
    wire         out_dbz;
    wire [TAGW-1:0] out_tag;
    wire [49:0]  out_word = {out_q, out_r, out_ovf, out_dbz};
    wire         out_fire = out_valid && out_ready && !rst;
    wire         in_fire  = in_valid && in_ready;
    wire         cmp_finished;

    hnap_divu #(.FRAC(FRAC), .TAGW(TAGW)) dut (
        .clk(clk), .rst(rst),
        .in_valid(in_valid), .in_ready(in_ready), .in_n(sw[47:24]), .in_d(sw[23:0]),
        .in_tag(idx[TAGW-1:0]),
        .out_valid(out_valid), .out_ready(out_ready), .out_q(out_q), .out_r(out_r),
        .out_ovf(out_ovf), .out_dbz(out_dbz), .out_tag(out_tag)
    );

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(50), .DEPTH(N), .NFIELD(1), .TOL(0), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(rst_init), .valid(out_fire), .data(out_word), .done(done_r),
        .finished(cmp_finished), .n_cmp(), .n_err()
    );

    initial begin
        if (!$value$plusargs("stim_hex=%s", stim_file))
            $fatal(1, "tb_ap15_divu: +stim_hex= fehlt");
        if (!$value$plusargs("out_hex=%s", out_file))
            $fatal(1, "tb_ap15_divu: +out_hex= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap15_divu: +tb_rpt= fehlt");
        if (!$value$plusargs("hs_mode=%d", hs_mode))
            hs_mode = 0;
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        $readmemh(stim_file, stim_mem);
        if (^stim_mem[N-1] === 1'bx || ^stim_mem[N] !== 1'bx)
            $fatal(1, "tb_ap15_divu: Stimulusdatei hat nicht genau N Worte");
        fd_out = $fopen(out_file, "w");
        if (fd_out == 0)
            $fatal(1, "tb_ap15_divu: Ausgabedatei nicht schreibbar");
        idx = 0; nout = 0; cyc = 0; t_acc = 0; n_reset = 0; inj_cnt = 0;
        lat_min = 1000000; lat_max = -1; n_lat = 0;
        wait_first = 1'b0; lfsr = 32'h15d1f00d;
        gate_r = 1'b0; rdy_r = 1'b0; done_r = 1'b0; hold_r = 1'b0; hold_word = 50'd0;
        rst_inj = 1'b0;
        rst_init = 1'b1;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst_init = 1'b0;
    end

    always @(posedge clk) begin
        cyc  <= cyc + 1;
        lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        if (cyc > 600 * N + 100000)
            $fatal(1, "tb_ap15_divu: Watchdog");

        if (!gate_r || in_fire)
            gate_r <= (lfsr[3:0] < 4'd11);
        rdy_r <= (lfsr[9:7] < 3'd3) | (lfsr[15:12] == 4'd5 ? 1'b0 : lfsr[20]);

        if (in_fire) begin
            t_acc      <= cyc;
            wait_first <= 1'b1;
            idx        <= idx + 1;
            if (rst_every != 0 && ((idx + 1) % rst_every) == 0 && inj_cnt == 0)
                inj_cnt <= 5 + (idx % 19);
        end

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
            inj_cnt <= -1;
        end
        if (inj_cnt == -1 && in_fire)
            inj_cnt <= 0;

        if (wait_first && out_valid && !rst) begin
            lat = cyc - t_acc;
            if (lat < lat_min) lat_min = lat;
            if (lat > lat_max) lat_max = lat;
            n_lat = n_lat + 1;
            wait_first <= 1'b0;
        end

        if (hold_r && !rst) begin
            if (!out_valid)
                $fatal(1, "tb_ap15_divu: out_valid faellt ohne out_ready (Ergebnis %0d)", nout);
            if (out_word !== hold_word)
                $fatal(1, "tb_ap15_divu: Ausgangsdaten aendern sich unter Gegendruck (Ergebnis %0d)", nout);
        end
        hold_r    <= out_valid && !out_ready && !rst;
        hold_word <= out_word;

        if (out_fire) begin
            if (out_tag !== nout[TAGW-1:0])
                $fatal(1, "tb_ap15_divu: out_tag %0d gehoert nicht zu Ergebnis %0d", out_tag, nout);
            $fwrite(fd_out, "%013x\n", out_word);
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
                $fatal(1, "tb_ap15_divu: Berichtsdatei nicht schreibbar");
            $fwrite(fd_rpt, "%0d %0d %0d %0d %0d\n", lat_min, lat_max, n_lat, cyc, n_reset);
            $fclose(fd_rpt);
            $finish;
        end
    end
endmodule

`default_nettype wire
