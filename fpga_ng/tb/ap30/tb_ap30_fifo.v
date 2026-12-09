// tb_ap30_fifo.v - hnap_afifo mit zwei unabhaengigen Takten (AP-30)
//
// Plusargs: +wr_half_fs=<fs> +rd_half_fs=<fs> (halbe Taktperioden), +nwords=<n>, +seed=<n>,
//           +rpt=<datei>, +stall=<Lesetakte ohne Entnahme bis zum Abbruch>.
// Schreiber und Leser setzen wr_en/rd_en zufaellig und OHNE Ruecksicht auf full/empty; die
// Auslastung wechselt abschnittsweise (Dauerbetrieb bis fast still), so dass der Speicher
// immer wieder ganz voll und ganz leer laeuft. Datenwort n = n * 10368889 mod 2^24 (in n
// umkehrbar eindeutig), der Leser erwartet die Worte in der Reihenfolge der angenommenen
// Schreibzugriffe -> jeder Verlust und jedes Duplikat ist eine Abweichung.
//
// Geprueft je Takt gegen den wahren Fuellstand (wcnt - rcnt, Zaehler der Testbench):
//   sicher:      full = 0  => wahrer Fuellstand < Tiefe;  empty = 0 => wahrer Fuellstand > 0
//   nicht haengend: full = 1  => Fuellstand mit dem Lesezaehler von vor 4 Schreibtakten = Tiefe
//                empty = 1 => Fuellstand mit dem Schreibzaehler von vor 4 Lesetakten = 0
//   wr_level / rd_level liegen zwischen wahrem und so verzoegertem Fuellstand
//   wr_ovf / rd_unf = verworfener Zugriff des Vortakts; rd_data haelt ohne Entnahme
//   nach Reset empty = 1, full = 0; am Ende leer, alle Worte gelesen
// Metastabilitaet wird nicht modelliert (Verhaltenssimulation ohne Zeitverletzungen).
`timescale 1ps/1fs
`default_nettype none

module tb_ap30_fifo #(
    parameter W  = 24,
    parameter AW = 4
);
    localparam DEPTH = 1 << AW;
    /* verilator lint_off UNUSEDSIGNAL */

    reg               wr_clk;
    reg               rd_clk;
    reg               wr_rst;
    reg               rd_rst;
    reg               wr_en;
    reg  [W-1:0]      wr_data;
    wire              full;
    wire              wr_ovf;
    wire [AW:0]       wr_level;
    reg               rd_en;
    wire [W-1:0]      rd_data;
    wire              empty;
    wire              rd_unf;
    wire [AW:0]       rd_level;

    integer           wr_half_fs;
    integer           rd_half_fs;
    real              wr_half;
    real              rd_half;
    integer           nwords;
    integer           seed_w;
    integer           seed_r;
    integer           seed;
    reg  [8*1024-1:0] rpt_file;
    integer           fd;

    // wahre Zaehler
    integer           wcnt;       // angenommene Schreibzugriffe
    integer           rcnt;       // angenommene Lesezugriffe
    integer           rchk;       // geprueft gelesene Worte
    integer           wcnt_d;     // wcnt von vor 4 Lesetakten
    integer           rcnt_d;     // rcnt von vor 4 Schreibtakten

    // Statistik
    integer           n_err;
    integer           n_data_err;
    integer           n_full;
    integer           n_empty;
    integer           n_wblk;
    integer           n_rblk;
    integer           n_ovf;
    integer           n_unf;
    integer           occ_max;
    integer           n_wcyc;
    integer           n_rcyc;
    integer           n_full_ev;
    integer           n_empty_ev;

    // Ablauf
    integer           w_duty;
    integer           r_duty;
    reg               w_prev_blk;
    reg               r_prev_blk;
    reg               r_pend;
    reg  [W-1:0]      r_hold;
    reg               r_hold_v;
    reg               w_full_prev;
    reg               r_empty_prev;
    integer           end_cnt;
    // Stand der Gegenseite vor 1..4 eigenen Takten (fuer die Schranken)
    integer           rh0, rh1, rh2, rh3;
    integer           wh0, wh1, wh2, wh3;
    integer           r_idle;
    integer           stall;
    integer           occ;
    integer           lvl;

    function [W-1:0] word;
        input integer n;
        reg [31:0] p;
        begin
            p    = n * 32'd10368889;
            word = p[W-1:0];
        end
    endfunction

    task err;
        input [8*40-1:0] what;
        begin
            n_err = n_err + 1;
            if (n_err <= 10)
                $display("tb_ap30_fifo: FEHLER %0s t=%0t wcnt=%0d rcnt=%0d full=%b empty=%b wl=%0d rl=%0d",
                         what, $time, wcnt, rcnt, full, empty, wr_level, rd_level);
        end
    endtask

    hnap_afifo #(.W(W), .AW(AW)) u_dut (
        .wr_clk(wr_clk), .wr_rst(wr_rst), .wr_en(wr_en), .wr_data(wr_data), .full(full),
        .wr_ovf(wr_ovf), .wr_level(wr_level),
        .rd_clk(rd_clk), .rd_rst(rd_rst), .rd_en(rd_en), .rd_data(rd_data), .empty(empty),
        .rd_unf(rd_unf), .rd_level(rd_level));

    initial begin
        if (!$value$plusargs("wr_half_fs=%d", wr_half_fs)) $fatal(1, "tb_ap30_fifo: +wr_half_fs= fehlt");
        if (!$value$plusargs("rd_half_fs=%d", rd_half_fs)) $fatal(1, "tb_ap30_fifo: +rd_half_fs= fehlt");
        if (!$value$plusargs("nwords=%d", nwords))         $fatal(1, "tb_ap30_fifo: +nwords= fehlt");
        if (!$value$plusargs("rpt=%s", rpt_file))          $fatal(1, "tb_ap30_fifo: +rpt= fehlt");
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if (!$value$plusargs("stall=%d", stall)) stall = 2000000;
        r_idle = 0;
        wr_half = wr_half_fs / 1000.0;
        rd_half = rd_half_fs / 1000.0;
        seed_w = seed * 2 + 12345;
        seed_r = seed * 3 + 777;
        wr_clk = 1'b0; rd_clk = 1'b0;
        wr_rst = 1'b1; rd_rst = 1'b1;
        wr_en = 1'b0; rd_en = 1'b0; wr_data = {W{1'b0}};
        wcnt = 0; rcnt = 0; rchk = 0; wcnt_d = 0; rcnt_d = 0;
        n_err = 0; n_data_err = 0; n_full = 0; n_empty = 0; n_wblk = 0; n_rblk = 0;
        n_ovf = 0; n_unf = 0; occ_max = 0; n_wcyc = 0; n_rcyc = 0; n_full_ev = 0; n_empty_ev = 0;
        w_duty = 256; r_duty = 256;
        w_prev_blk = 1'b0; r_prev_blk = 1'b0; r_pend = 1'b0; r_hold_v = 1'b0; r_hold = {W{1'b0}};
        w_full_prev = 1'b0; r_empty_prev = 1'b1; end_cnt = 0;
        rh0 = 0; rh1 = 0; rh2 = 0; rh3 = 0; wh0 = 0; wh1 = 0; wh2 = 0; wh3 = 0;
        // gemeinsamer Reset, laenger als 4 Takte der langsameren Seite
        #(10.0 * (wr_half > rd_half ? wr_half : rd_half));
        @(negedge wr_clk); wr_rst = 1'b0;
        @(negedge rd_clk); rd_rst = 1'b0;
    end

    // Takte mit beliebiger Anfangslage
    initial begin
        #(wr_half * 0.37);
        forever #(wr_half) wr_clk = ~wr_clk;
    end
    initial begin
        #(rd_half * 0.81);
        forever #(rd_half) rd_clk = ~rd_clk;
    end


    function integer pick_duty;
        input integer r;
        begin
            case (((r % 6) + 6) % 6)
                0, 1:    pick_duty = 256;
                2:       pick_duty = 200;
                3:       pick_duty = 64;
                4:       pick_duty = 8;
                default: pick_duty = 1;
            endcase
        end
    endfunction

    // ---------------------------------------------------------------- Schreiber
    always @(posedge wr_clk) begin
        if (wr_rst) begin
            wr_en      <= 1'b0;
            w_prev_blk <= 1'b0;
        end else begin
            n_wcyc = n_wcyc + 1;
            occ    = wcnt - rcnt;
            rcnt_d = rh3; rh3 = rh2; rh2 = rh1; rh1 = rh0; rh0 = rcnt;
            if (occ > occ_max) occ_max = occ;
            // Meldung des Vortakts
            if (wr_ovf !== w_prev_blk) err("wr_ovf");
            if (wr_ovf) n_ovf = n_ovf + 1;
            // Flags und Fuellstand
            if (full === 1'bx) err("full=x");
            if (!full && occ >= DEPTH) err("full fehlt");
            if (full && (wcnt - rcnt_d) < DEPTH) err("full haengt");
            lvl = {{(31-AW){1'b0}}, wr_level};
            if (lvl < occ || lvl > (wcnt - rcnt_d)) err("wr_level");
            if (full) begin
                n_full = n_full + 1;
                if (!w_full_prev) n_full_ev = n_full_ev + 1;
            end
            w_full_prev = full;
            // Zugriff dieses Takts
            w_prev_blk <= wr_en & full;
            if (wr_en && full) n_wblk = n_wblk + 1;
            if (wr_en && !full) begin
                if (occ >= DEPTH) err("Ueberlauf");
                wcnt = wcnt + 1;
            end
            // naechster Takt
            if (n_wcyc % 2048 == 1) w_duty = pick_duty($random(seed_w));
            wr_en   <= (wcnt < nwords) && (({$random(seed_w)} % 256) < w_duty);
            wr_data <= word(wcnt);
        end
    end

    // ---------------------------------------------------------------- Leser
    always @(posedge rd_clk) begin
        if (rd_rst) begin
            rd_en      <= 1'b0;
            r_prev_blk <= 1'b0;
            r_pend     <= 1'b0;
        end else begin
            n_rcyc = n_rcyc + 1;
            occ    = wcnt - rcnt;
            wcnt_d = wh3; wh3 = wh2; wh2 = wh1; wh1 = wh0; wh0 = wcnt;
            if (rd_unf !== r_prev_blk) err("rd_unf");
            if (rd_unf) n_unf = n_unf + 1;
            // Daten des im Vortakt angenommenen Zugriffs
            if (r_pend) begin
                if (rd_data !== word(rchk)) begin
                    n_data_err = n_data_err + 1;
                    if (n_data_err <= 10)
                        $display("tb_ap30_fifo: DATEN Wort %0d ist=%h soll=%h t=%0t", rchk, rd_data, word(rchk), $time);
                end
                rchk     = rchk + 1;
                r_hold   = rd_data;
                r_hold_v = 1'b1;
            end else if (r_hold_v && rd_data !== r_hold) begin
                err("rd_data haelt nicht");
            end
            if (empty === 1'bx) err("empty=x");
            if (!empty && occ <= 0) err("empty fehlt");
            if (empty && (wcnt_d - rcnt) > 0) err("empty haengt");
            lvl = {{(31-AW){1'b0}}, rd_level};
            if (lvl > occ || lvl < (wcnt_d - rcnt)) err("rd_level");
            if (empty) begin
                n_empty = n_empty + 1;
                if (!r_empty_prev) n_empty_ev = n_empty_ev + 1;
            end
            r_empty_prev = empty;
            r_prev_blk <= rd_en & empty;
            r_pend     <= rd_en & ~empty;
            if (rd_en && empty) n_rblk = n_rblk + 1;
            if (rd_en && !empty) begin
                if (occ <= 0) err("Unterlauf");
                rcnt = rcnt + 1;
            end
            if (n_rcyc % 3001 == 1) r_duty = pick_duty($random(seed_r));
            rd_en <= (({$random(seed_r)} % 256) < r_duty);

            // Ende: alles gelesen, FIFO muss leer bleiben
            if (rchk >= nwords) begin
                end_cnt = end_cnt + 1;
                if (end_cnt == 64) finish_run;
            end
            // Abbruch: viele Fehler oder kein Fortschritt (stall Lesetakte ohne Entnahme)
            if (n_err + n_data_err >= 20) finish_run;
            if (r_pend) r_idle = 0; else r_idle = r_idle + 1;
            if (r_idle > stall) begin
                err("kein Fortschritt");
                finish_run;
            end
        end
    end

    // nach Reset: leer, nicht voll
    initial begin
        @(negedge wr_rst);
        if (full !== 1'b0) err("full nach Reset");
    end
    initial begin
        @(negedge rd_rst);
        if (empty !== 1'b1) err("empty nach Reset");
    end

    task finish_run;
        reg bad;
        begin
            if (empty !== 1'b1 || full !== 1'b0) err("Endzustand");
            if (wcnt != nwords || rcnt != nwords || rchk != nwords) err("Wortzahl");
            if (n_ovf != n_wblk) err("Zahl wr_ovf");
            // der letzte rd_unf kann noch ausstehen (Meldung im Folgetakt)
            if (n_unf != n_rblk && n_unf + 1 != n_rblk) err("Zahl rd_unf");
            bad = (n_err != 0) || (n_data_err != 0) || (n_full_ev == 0) || (n_empty_ev == 0) || (occ_max != DEPTH);
            fd = $fopen(rpt_file, "w");
            $fwrite(fd, "wr_half_fs=%0d\nrd_half_fs=%0d\nnwords=%0d\nwritten=%0d\nread=%0d\ndata_err=%0d\ncheck_err=%0d\n",
                    wr_half_fs, rd_half_fs, nwords, wcnt, rchk, n_data_err, n_err);
            $fwrite(fd, "full_cycles=%0d\nfull_events=%0d\nempty_cycles=%0d\nempty_events=%0d\nwr_blocked=%0d\nrd_blocked=%0d\nocc_max=%0d\nwr_cycles=%0d\nrd_cycles=%0d\n",
                    n_full, n_full_ev, n_empty, n_empty_ev, n_wblk, n_rblk, occ_max, n_wcyc, n_rcyc);
            $fclose(fd);
            if (bad) begin
                $display("HNAP_TB_RESULT ap30_fifo FAIL data_err=%0d check_err=%0d full_events=%0d empty_events=%0d occ_max=%0d",
                         n_data_err, n_err, n_full_ev, n_empty_ev, occ_max);
                $fatal(1, "tb_ap30_fifo: fehlgeschlagen");
            end
            $display("HNAP_TB_RESULT ap30_fifo PASS words=%0d full_events=%0d empty_events=%0d occ_max=%0d",
                     rchk, n_full_ev, n_empty_ev, occ_max);
            $finish;
        end
    endtask
endmodule

`default_nettype wire
