// tb_ap17.v - Testbench fuer rtl/hnap_viterbi27.v (AP-17)
//
// Stimulus: Softbit-Datei einer Viterbi-Eingangsstufe (r3_fecin_soft, b3_bs_fecin_soft,
// vitstress/vit_*_in_soft), mit "tools/vec2hex.py -f u8 -k dec_len" umgesetzt
// (.hex = Softbits, .idx = je Datensatz Offset, Laenge, dec_len).
// Sollwerte: die dekodierten Bytes der C-Referenz (r4_dec_bytes, b4_bs_dec_bytes,
// vit_*_out_bytes) als .hex (Ebene A). Die Testbench vergleicht jedes Ausgangsbyte, prueft
// out_last gegen dec_len, haelt die Softbit-Adressen gegen die Datensatzlaenge und schreibt
// die Ausgangsbytes als $readmemh-Datei zurueck (vec2hex.py --reverse + cmp im Skript).
//
// Der Job kommt aus den Kopfdaten: n_steps = 8*dec_len + 6; r = 1/2 genau dann, wenn
// len = 8*(2*dec_len + 2) (L/src/fec/src/fec.c:225), sonst r = 3/4.
//
// Plusargs:
//   +in_hex= +in_idx= +exp_hex=   Dateien
//   +nrec=N  +nexp=N              Datensaetze, Sollbytezahl (aus den .meta-Dateien)
//   +out_hex=  +rpt=  +sum=       Ausgangsbytes; je Datensatz "rec dec_len len punct takte
//                                 softbits"; Summenzeile
//   +lat=N    Latenz des Softbit-Leseports in Takten (>= 1); 0 = zufaellig 1..4 je Anforderung
//   +bp=1     out_ready zufaellig (sonst immer 1)
//   +gap=1    zufaellige Pausen vor job_valid
//   +seed=N
// Exit-Code 0 nur bei 0 Abweichungen, vollstaendiger Bytezahl und ohne Protokollfehler.
`timescale 1ns/1ps
`default_nettype none

module tb_ap17;
    parameter P          = 8;
    parameter SOFT_DEPTH = 8388608;
    parameter OUT_DEPTH  = 1048576;
    parameter REC_DEPTH  = 2048;
    parameter WD_CYCLES  = 400000;      // Takte je Datensatz bis zum Abbruch

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [7:0]  soft_mem [0:SOFT_DEPTH-1];
    reg [7:0]  exp_mem  [0:OUT_DEPTH-1];
    reg [31:0] idx_mem  [0:3*REC_DEPTH-1];

    reg [1023:0] in_hex;
    reg [1023:0] in_idx;
    reg [1023:0] exp_hex;
    reg [1023:0] out_hex;
    reg [1023:0] rpt_file;
    reg [1023:0] sum_file;
    integer nrec;
    integer nexp;
    integer lat;
    integer bp;
    integer gap;
    integer seed;
    integer fd_out;
    integer fd_rpt;
    integer fd_sum;

    // DUT
    reg         job_valid;
    wire        job_ready;
    reg  [11:0] job_nsteps;
    reg         job_punct;
    wire        sb_re;
    wire [11:0] sb_idx;
    reg         sb_valid;
    reg  [7:0]  sb_data;
    wire        out_valid;
    wire [7:0]  out_data;
    wire        out_last;
    reg         out_ready;
    wire        busy;

    hnap_viterbi27 #(.P(P)) dut (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready),
        .job_nsteps(job_nsteps), .job_punct(job_punct),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(out_valid), .out_data(out_data), .out_last(out_last), .out_ready(out_ready),
        .busy(busy)
    );

    // Zustand der Testbench
    integer rec;
    integer cur_off;
    integer cur_len;
    integer cur_dec;
    integer cyc;
    integer t_start;
    integer n_out;          // Ausgangsbytes gesamt
    integer n_rec_out;      // Ausgangsbytes des laufenden Datensatzes
    integer n_reads;        // Softbit-Anforderungen des laufenden Datensatzes
    integer n_err;          // Byteabweichungen
    integer first_err;
    integer n_last_err;     // out_last an falscher Stelle
    integer n_idx_err;      // Softbit-Adresse ausserhalb des Datensatzes / ausser der Reihe
    integer n_stab_err;     // Ausgang aendert sich bei out_valid ohne out_ready
    integer n_inflight_err; // mehr als 8 Anforderungen offen
    integer max_cyc;
    integer gap_cnt;
    integer nsteps_i;
    integer sb_idx_i;
    reg [31:0] rnd;         // xorshift32 (eigener Generator: in beiden Simulatoren gleich)
    integer n_busy_err;     // busy != ~job_ready
    integer wd;
    reg     active;
    reg     done_all;

    // Softbit-Leseport mit einstellbarer Latenz, Antworten in Reihenfolge
    reg [7:0]  q_dat [0:15];
    integer    q_due [0:15];
    integer    q_wr;
    integer    q_rd;
    integer    q_cnt;
    integer    this_lat;

    reg        prev_ov;
    reg        prev_or;
    reg [7:0]  prev_od;
    reg        prev_ol;

    initial begin
        if (!$value$plusargs("in_hex=%s", in_hex))   $fatal(1, "tb_ap17: +in_hex fehlt");
        if (!$value$plusargs("in_idx=%s", in_idx))   $fatal(1, "tb_ap17: +in_idx fehlt");
        if (!$value$plusargs("exp_hex=%s", exp_hex)) $fatal(1, "tb_ap17: +exp_hex fehlt");
        if (!$value$plusargs("nrec=%d", nrec))       $fatal(1, "tb_ap17: +nrec fehlt");
        if (!$value$plusargs("nexp=%d", nexp))       $fatal(1, "tb_ap17: +nexp fehlt");
        if (!$value$plusargs("lat=%d", lat))   lat  = 2;
        if (!$value$plusargs("bp=%d", bp))     bp   = 0;
        if (!$value$plusargs("gap=%d", gap))   gap  = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if (nrec < 1 || nrec > REC_DEPTH)      $fatal(1, "tb_ap17: nrec ausserhalb 1..REC_DEPTH");
        if (nexp < 1 || nexp > OUT_DEPTH)      $fatal(1, "tb_ap17: nexp ausserhalb 1..OUT_DEPTH");
        rnd = seed[31:0] ^ 32'h2545f491;
        if (rnd == 32'd0) rnd = 32'd1;
        $readmemh(in_hex, soft_mem);
        $readmemh(in_idx, idx_mem);
        $readmemh(exp_hex, exp_mem);
        fd_out = 0;
        fd_rpt = 0;
        fd_sum = 0;
        if ($value$plusargs("out_hex=%s", out_hex)) fd_out = $fopen(out_hex, "w");
        if ($value$plusargs("rpt=%s", rpt_file))    fd_rpt = $fopen(rpt_file, "w");
        if ($value$plusargs("sum=%s", sum_file))    fd_sum = $fopen(sum_file, "w");
    end

    initial begin
        rst = 1'b1;
        job_valid = 1'b0; job_nsteps = 12'd0; job_punct = 1'b0;
        sb_valid = 1'b0; sb_data = 8'd0; out_ready = 1'b0;
        rec = 0; cur_off = 0; cur_len = 0; cur_dec = 0; cyc = 0; t_start = 0;
        n_out = 0; n_rec_out = 0; n_reads = 0; n_err = 0; first_err = -1;
        n_last_err = 0; n_idx_err = 0; n_stab_err = 0; n_inflight_err = 0; max_cyc = 0;
        gap_cnt = 0; nsteps_i = 0; sb_idx_i = 0; n_busy_err = 0; wd = 0; active = 1'b0; done_all = 1'b0;
        q_wr = 0; q_rd = 0; q_cnt = 0; this_lat = 1;
        prev_ov = 1'b0; prev_or = 1'b0; prev_od = 8'd0; prev_ol = 1'b0;
        repeat (4) @(negedge clk);
        rst = 1'b0;
    end

    task rnd_step;
        begin
            rnd = rnd ^ (rnd << 13);
            rnd = rnd ^ (rnd >> 17);
            rnd = rnd ^ (rnd << 5);
        end
    endtask

    task finish_all;
        reg pass;
        begin
            pass = (n_err == 0) && (n_out == nexp) && (n_last_err == 0) && (n_idx_err == 0)
                   && (n_stab_err == 0) && (n_inflight_err == 0) && (n_busy_err == 0) && (rec == nrec);
            if (fd_out != 0) $fclose(fd_out);
            if (fd_rpt != 0) $fclose(fd_rpt);
            if (fd_sum != 0) begin
                $fdisplay(fd_sum, "%0s P=%0d nrec=%0d rec=%0d nexp=%0d nout=%0d err=%0d first_err=%0d last_err=%0d idx_err=%0d stab_err=%0d inflight_err=%0d busy_err=%0d max_cyc=%0d lat=%0d bp=%0d gap=%0d seed=%0d",
                          pass ? "PASS" : "FAIL", P, nrec, rec, nexp, n_out, n_err, first_err,
                          n_last_err, n_idx_err, n_stab_err, n_inflight_err, n_busy_err, max_cyc, lat, bp, gap, seed);
                $fclose(fd_sum);
            end
            $display("HNAP_TB_RESULT ap17 %0s P=%0d rec=%0d/%0d bytes=%0d/%0d err=%0d last_err=%0d idx_err=%0d stab_err=%0d inflight_err=%0d busy_err=%0d max_cyc=%0d",
                     pass ? "PASS" : "FAIL", P, rec, nrec, n_out, nexp, n_err, n_last_err,
                     n_idx_err, n_stab_err, n_inflight_err, n_busy_err, max_cyc);
            if (!pass) $fatal(1, "tb_ap17: FAIL");
            $finish;
        end
    endtask

    always @(posedge clk) begin
        if (!rst && !done_all) begin
            cyc <= cyc + 1;

            // ------------------------------------------------ Job anlegen
            if (!active && !job_valid) begin
                if (rec == nrec) begin
                    done_all <= 1'b1;
                end else if (gap_cnt > 0) begin
                    gap_cnt <= gap_cnt - 1;
                end else begin
                    cur_off = idx_mem[3*rec];
                    cur_len = idx_mem[3*rec + 1];
                    cur_dec = idx_mem[3*rec + 2];
                    nsteps_i = 8*cur_dec + 6;
                    if (cur_dec < 1 || nsteps_i > 2304 || cur_off + cur_len > SOFT_DEPTH)
                        $fatal(1, "tb_ap17: Datensatz %0d unbrauchbar (dec_len=%0d len=%0d)", rec, cur_dec, cur_len);
                    job_valid  <= 1'b1;
                    job_nsteps <= nsteps_i[11:0];
                    job_punct  <= (cur_len != 8*(2*cur_dec + 2));
                end
            end
            if (job_valid && job_ready) begin
                job_valid <= 1'b0;
                active    <= 1'b1;
                t_start   <= cyc;
                n_reads   <= 0;
                n_rec_out <= 0;
                wd        <= 0;
            end
            if (active) begin
                wd <= wd + 1;
                if (wd > WD_CYCLES) $fatal(1, "tb_ap17: Watchdog, Datensatz %0d", rec);
            end

            // ------------------------------------------------ Softbit-Leseport
            sb_valid <= 1'b0;
            if (sb_re) begin
                if (!active || sb_idx != n_reads[11:0] || n_reads >= cur_len) begin
                    n_idx_err <= n_idx_err + 1;
                end
                if (q_cnt >= 8) n_inflight_err <= n_inflight_err + 1;
                rnd_step;
                this_lat = (lat == 0) ? 1 + {30'd0, rnd[9:8]} : lat;
                sb_idx_i = {20'd0, sb_idx};
                q_dat[q_wr] = soft_mem[cur_off + sb_idx_i];
                q_due[q_wr] = cyc + this_lat;
                q_wr = (q_wr + 1) % 16;
                q_cnt = q_cnt + 1;
                n_reads <= n_reads + 1;
            end
            if (q_cnt > 0 && q_due[q_rd] <= cyc + 1) begin
                sb_valid <= 1'b1;
                sb_data  <= q_dat[q_rd];
                q_rd = (q_rd + 1) % 16;
                q_cnt = q_cnt - 1;
            end

            // ------------------------------------------------ Ausgang
            rnd_step;
            out_ready <= (bp != 0) ? (rnd[5:4] != 2'd0) : 1'b1;
            if (busy == job_ready) n_busy_err <= n_busy_err + 1;
            if (prev_ov && !prev_or) begin
                if (!out_valid || out_data !== prev_od || out_last !== prev_ol)
                    n_stab_err <= n_stab_err + 1;
            end
            prev_ov <= out_valid; prev_or <= out_ready; prev_od <= out_data; prev_ol <= out_last;
            if (out_valid && out_ready) begin
                if (!active) n_last_err <= n_last_err + 1;
                if (n_out >= nexp || out_data !== exp_mem[n_out]) begin
                    if (n_err == 0) begin
                        first_err <= n_out;
                        $display("tb_ap17: erste Abweichung Byte %0d (Datensatz %0d, Byte %0d): ist %02x soll %02x",
                                 n_out, rec, n_rec_out, out_data, exp_mem[n_out]);
                    end
                    n_err <= n_err + 1;
                end
                if (fd_out != 0) $fdisplay(fd_out, "%02x", out_data);
                n_out     <= n_out + 1;
                n_rec_out <= n_rec_out + 1;
                if (out_last != (n_rec_out == cur_dec - 1)) n_last_err <= n_last_err + 1;
                if (out_last) begin
                    if (fd_rpt != 0)
                        $fdisplay(fd_rpt, "%0d %0d %0d %0d %0d %0d", rec, cur_dec, cur_len, job_punct,
                                  cyc - t_start, n_reads);
                    if (cyc - t_start > max_cyc) max_cyc <= cyc - t_start;
                    active <= 1'b0;
                    rec    <= rec + 1;
                    if (gap != 0) gap_cnt <= {29'd0, rnd[14:12]};
                end
            end
        end
        if (done_all) finish_all;
    end
endmodule

`default_nettype wire
