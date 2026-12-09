// tb_ap18.v - Testbench AP-18 (hnap_demap_soft)
//
// Spielt eine Auftragsliste ab: je Auftrag {mod, nsoft, lce, ncells} (4 Worte in +job_hex) und
// ncells Zellen {I[31:16], Q[15:0]} aus +cell_hex; +njob= und +ncell= nennen die Anzahl.
// Die Softbits (in Schreibreihenfolge) und die harten Symbole werden nach +out_soft / +out_hard
// geschrieben (ein Byte je Zeile, gleiches Format wie die Sollwertdateien <prefix>.soft.hex /
// .hard.hex aus ap18_prep.py, Golden-Model). Das Laufskript vergleicht die Dateien mit cmp
// und - gegen die C-Vektoren - mit ap18_check.py.
// Ohne `define AP18_NOCMP (iverilog) vergleicht zusaetzlich hnap_tb_cmp in der Simulation
// gegen +soft_exp / +hard_exp. Verilator (2 Zustaende, keine X-Laengenerkennung in
// hnap_tb_cmp) wird mit +define+AP18_NOCMP gebaut; dort gilt nur der Dateivergleich.
//
// Eigene Pruefungen (Zaehler tb_err, am Ende $fatal bei tb_err != 0):
//   - soft_addr laeuft je Auftrag 0, 1, 2, ... ; genau nsoft Schreibzugriffe, keiner nach done
//   - genau ncells Zellen abgenommen, je Zelle ein hard_valid
//   - busy von der Annahme des Auftrags bis zum Takt vor done, im done-Takt 0; cell_ready nur bei busy
//   - Budget: Takte von der Annahme einer Zelle bis cell_ready (bzw. done) <= BUDGET (24)
//   - job_start bei busy = 1 wird ignoriert (Raster 1 und 2 setzen Stoerpulse)
// Raster (+pace=): 0 = Zelle liegt immer an (kuerzeste Periode; hier wird die Periode
//   Annahme -> Annahme gemessen), 1 = Zufallsluecken 0..3 Takte, 2 = Zufallsluecken bis 63
//   Takte und Pausen zwischen den Auftraegen. Die Ausgaben muessen in allen Rastern gleich sein
//   (Vergleich der +out_soft-Dateien im Laufskript).
// Bericht +tb_rpt: je Modulation "mod <m> cells <n> softs <n> per_min <t> per_max <t> lat_max <t>".
`timescale 1ns/1ps
`default_nettype none

module tb_ap18;
    parameter MAXJOB  = 2048;
    parameter MAXCELL = 524288;
    parameter MAXSOFT = 4194304;
    parameter BUDGET = 24;
    parameter ROM16  = "softtab_16.hex";
    parameter ROM64  = "softtab_64.hex";
    parameter ROM256 = "softtab_256.hex";

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    reg [31:0] job_mem  [0:4*MAXJOB-1];
    reg [31:0] cell_mem [0:MAXCELL-1];

    reg [8*1024-1:0] job_file;
    reg [8*1024-1:0] cell_file;
    reg [8*1024-1:0] out_file;
    reg [8*1024-1:0] rpt_file;
    reg [8*1024-1:0] outh_file;
    integer          pace;
    integer          NJOB;
    integer          NCELL;
    integer          fd_out;
    integer          fd_outh;
    integer          fd_rpt;

    // DUT
    reg                job_start;
    reg  [1:0]         job_mod;
    reg  [12:0]        job_nsoft;
    reg                job_lce;
    wire               busy;
    wire               done;
    reg                cell_valid;
    wire               cell_ready;
    reg  signed [15:0] cell_i;
    reg  signed [15:0] cell_q;
    wire               soft_we;
    wire [11:0]        soft_addr;
    wire [7:0]         soft_data;
    wire               hard_valid;
    wire [7:0]         hard_sym;

    hnap_demap_soft #(
        .SOFTTAB16_FILE(ROM16), .SOFTTAB64_FILE(ROM64), .SOFTTAB256_FILE(ROM256)
    ) dut (
        .clk(clk), .rst(rst),
        .job_start(job_start), .job_mod(job_mod), .job_nsoft(job_nsoft), .job_lce(job_lce),
        .busy(busy), .done(done),
        .cell_valid(cell_valid), .cell_ready(cell_ready), .cell_i(cell_i), .cell_q(cell_q),
        .soft_we(soft_we), .soft_addr(soft_addr), .soft_data(soft_data),
        .hard_valid(hard_valid), .hard_sym(hard_sym)
    );

    // job_start des Vortakts: in diesem Takt uebernimmt das DUT den Auftrag
    reg job_start_d;
    initial job_start_d = 1'b0;
    always @(posedge clk)
        job_start_d <= job_start && !rst;

    // Vergleicher
    reg         cmp_done;
    wire        soft_fin;
    wire        hard_fin;

`ifdef AP18_NOCMP
    assign soft_fin  = 1'b1;
    assign hard_fin  = 1'b1;
`else
    hnap_tb_cmp #(.NAME("soft"), .WIDTH(8), .DEPTH(MAXSOFT), .SIGNED(0)) u_cmp_soft (
        .clk(clk), .rst(rst), .valid(soft_we), .data(soft_data), .done(cmp_done),
        .finished(soft_fin), .n_cmp(), .n_err()
    );
    hnap_tb_cmp #(.NAME("hard"), .WIDTH(8), .DEPTH(MAXCELL), .SIGNED(0)) u_cmp_hard (
        .clk(clk), .rst(rst), .valid(hard_valid), .data(hard_sym), .done(cmp_done),
        .finished(hard_fin), .n_cmp(), .n_err()
    );
`endif

    // Zufall (LFSR, fester Startwert -> reproduzierbar)
    reg [31:0] lfsr;
    task lfsr_step;
        begin
            lfsr = {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        end
    endtask

    localparam T_JOB = 0, T_FEED = 1, T_END = 2, T_WAITCMP = 3;
    integer tst;
    integer jidx;
    integer cidx;            // naechste Zelle in cell_mem
    integer cells_left;      // noch anzulegende Zellen des Auftrags
    integer gap;
    integer tb_err;
    reg [1:0] cur_mod;
    integer cur_nsoft;
    integer cur_ncells;
    integer n_take;          // abgenommene Zellen des Auftrags
    integer n_hard;
    integer n_wr;            // Schreibzugriffe des Auftrags
    integer since_take;      // Takte seit der letzten Annahme
    reg     waiting;         // Zelle in Arbeit: cell_ready noch nicht wieder 1
    reg     held;            // cell_valid lag seit der letzten Annahme ununterbrochen an
    reg     job_active;      // zwischen Annahme des Auftrags und done
    integer st_cells [0:3];
    integer st_softs [0:3];
    integer st_pmin  [0:3];
    integer st_pmax  [0:3];
    integer st_lmax  [0:3];
    integer m;
    integer cyc;

    task err;
        input [8*64-1:0] what;
        begin
            if (tb_err < 16)
                $display("tb_ap18: FEHLER %0s (Auftrag %0d, t=%0t)", what, jidx, $time);
            tb_err = tb_err + 1;
        end
    endtask

    initial begin : init_blk
        if (!$value$plusargs("njob=%d", NJOB))          $fatal(1, "tb_ap18: +njob= fehlt");
        if (!$value$plusargs("ncell=%d", NCELL))        $fatal(1, "tb_ap18: +ncell= fehlt");
        if (NJOB <= 0 || NJOB > MAXJOB || NCELL <= 0 || NCELL > MAXCELL)
            $fatal(1, "tb_ap18: +njob/+ncell ausserhalb MAXJOB/MAXCELL");
        if (!$value$plusargs("out_hard=%s", outh_file)) $fatal(1, "tb_ap18: +out_hard= fehlt");
        if (!$value$plusargs("job_hex=%s", job_file))   $fatal(1, "tb_ap18: +job_hex= fehlt");
        if (!$value$plusargs("cell_hex=%s", cell_file)) $fatal(1, "tb_ap18: +cell_hex= fehlt");
        if (!$value$plusargs("out_soft=%s", out_file))  $fatal(1, "tb_ap18: +out_soft= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))    $fatal(1, "tb_ap18: +tb_rpt= fehlt");
        if (!$value$plusargs("pace=%d", pace))          pace = 0;
        $readmemh(job_file, job_mem);
        $readmemh(cell_file, cell_mem);
`ifndef AP18_NOCMP
        if ((^job_mem[4*NJOB-1]) === 1'bx || (^cell_mem[NCELL-1]) === 1'bx)
            $fatal(1, "tb_ap18: Auftrags- oder Zellendatei zu kurz");
`endif
        fd_out  = $fopen(out_file, "w");
        fd_outh = $fopen(outh_file, "w");
        if (fd_out == 0 || fd_outh == 0)
            $fatal(1, "tb_ap18: Ausgabedatei nicht schreibbar");
        for (m = 0; m < 4; m = m + 1) begin
            st_cells[m] = 0; st_softs[m] = 0; st_pmin[m] = 1000000; st_pmax[m] = 0; st_lmax[m] = 0;
        end
        lfsr = 32'h1ACEB00C;
        tst = T_JOB; jidx = 0; cidx = 0; cells_left = 0; gap = 0; tb_err = 0;
        cur_mod = 2'd0; cur_nsoft = 0; cur_ncells = 0; n_take = 0; n_hard = 0; n_wr = 0;
        since_take = 0; waiting = 1'b0; held = 1'b0; job_active = 1'b0; cyc = 0;
        job_start = 1'b0; job_mod = 2'd0; job_nsoft = 13'd0; job_lce = 1'b0;
        cell_valid = 1'b0; cell_i = 16'sd0; cell_q = 16'sd0; cmp_done = 1'b0;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst = 1'b0;
    end

    // Watchdog: je Zelle hoechstens BUDGET + 64 (Luecke) + Reserve Takte
    always @(posedge clk) begin
        cyc = cyc + 1;
        if (cyc > 200 * (NCELL + NJOB) + 100000)
            $fatal(1, "tb_ap18: Watchdog");
    end

    // Treiber und Pruefungen (alles an der steigenden Flanke, DUT-Ausgaben = Werte vor der Flanke)
    always @(posedge clk) begin
        if (!rst) begin
            job_start <= 1'b0;
            cmp_done  <= 1'b0;

            // ---------------- Beobachtung
            if (soft_we) begin
                $fdisplay(fd_out, "%02x", soft_data);
                if (!job_active)                 err("soft_we ausserhalb eines Auftrags");
                if (soft_addr !== n_wr[11:0])    err("soft_addr nicht fortlaufend");
                if (n_wr >= cur_nsoft)           err("mehr als nsoft Schreibzugriffe");
                n_wr = n_wr + 1;
                st_softs[cur_mod] = st_softs[cur_mod] + 1;
            end
            if (hard_valid) begin
                $fdisplay(fd_outh, "%02x", hard_sym);
                if (!job_active)                 err("hard_valid ausserhalb eines Auftrags");
                n_hard = n_hard + 1;
            end
            if (cell_ready && !busy)             err("cell_ready ohne busy");
            if (job_active && !busy && !done)    err("busy faellt vor done");
            if (!job_active && busy && !job_start_d) err("busy ohne Auftrag");

            since_take = since_take + 1;
            if (waiting && (cell_ready || done)) begin
                waiting = 1'b0;
                if (since_take > st_lmax[cur_mod]) st_lmax[cur_mod] = since_take;
                if (since_take > BUDGET)         err("Budget: Zelle braucht mehr als BUDGET Takte");
            end
            if (cell_valid && cell_ready) begin
                if (n_take > 0 && held && pace == 0) begin
                    if (since_take < st_pmin[cur_mod]) st_pmin[cur_mod] = since_take;
                    if (since_take > st_pmax[cur_mod]) st_pmax[cur_mod] = since_take;
                end
                n_take = n_take + 1;
                st_cells[cur_mod] = st_cells[cur_mod] + 1;
                since_take = 0;
                waiting = 1'b1;
                held = 1'b1;
            end else if (!cell_valid) begin
                held = 1'b0;
            end
            if (done) begin
                if (!job_active)                 err("done ohne Auftrag");
                if (n_wr != cur_nsoft)           err("Zahl der Schreibzugriffe != nsoft");
                if (n_take != cur_ncells)        err("Zahl der abgenommenen Zellen != ncells");
                if (n_hard != cur_ncells)        err("Zahl der hard_valid != ncells");
                job_active = 1'b0;
            end

            // ---------------- Zellen anlegen
            if (cell_valid && cell_ready)
                cell_valid <= 1'b0;
            if ((!cell_valid || cell_ready) && cells_left > 0 && tst == T_FEED) begin
                lfsr_step;
                if (pace == 0 || (pace == 1 && lfsr[1:0] != 2'd0 && gap == 0) || (pace == 2 && gap == 0)) begin
                    cell_valid <= 1'b1;
                    cell_i     <= cell_mem[cidx][31:16];
                    cell_q     <= cell_mem[cidx][15:0];
                    cidx       = cidx + 1;
                    cells_left = cells_left - 1;
                    if (pace == 2) begin
                        lfsr_step;
                        gap = (lfsr[7:0] < 8'd40) ? {26'd0, lfsr[13:8]} : {30'd0, lfsr[9:8]};
                    end
                end else if (gap > 0) begin
                    gap = gap - 1;
                end
            end

            // ---------------- Auftraege
            case (tst)
                T_JOB: begin
                    if (jidx == NJOB) begin
                        tst = T_END;
                    end else if (gap > 0) begin
                        gap = gap - 1;
                    end else if (!busy && !job_start) begin
                        cur_mod    = job_mem[4*jidx][1:0];
                        cur_nsoft  = job_mem[4*jidx+1];
                        cur_ncells = job_mem[4*jidx+3];
                        job_start <= 1'b1;
                        job_mod   <= job_mem[4*jidx][1:0];
                        job_nsoft <= job_mem[4*jidx+1][12:0];
                        job_lce   <= job_mem[4*jidx+2][0];
                        cells_left = cur_ncells;
                        n_take = 0; n_hard = 0; n_wr = 0; held = 1'b0;
                        tst = T_FEED;
                    end
                end
                T_FEED: begin
                    if (job_start_d)
                        job_active = 1'b1;
                    if (done) begin
                        if (cells_left != 0)     err("done vor der letzten Zelle");
                        jidx = jidx + 1;
                        tst  = T_JOB;
                        if (pace == 2) begin
                            lfsr_step;
                            gap = {27'd0, lfsr[4:0]};
                        end else begin
                            gap = 0;
                        end
                    end else if (pace != 0 && job_active && !job_start_d && cells_left > 0) begin
                        // Stoerpuls: job_start mit fremden Werten waehrend busy -> muss ignoriert werden
                        lfsr_step;
                        if (lfsr[6:0] == 7'd5) begin
                            job_start <= 1'b1;
                            job_mod   <= lfsr[9:8];
                            job_nsoft <= lfsr[22:10];
                            job_lce   <= lfsr[23];
                        end
                    end
                end
                T_END: begin
                    cmp_done <= 1'b1;
                    tst = T_WAITCMP;
                end
                default: begin
                    if (soft_fin && hard_fin) begin
                        if (busy) err("busy nach dem letzten Auftrag");
                        $fclose(fd_out);
                        $fclose(fd_outh);
                        fd_rpt = $fopen(rpt_file, "w");
                        if (fd_rpt == 0)
                            $fatal(1, "tb_ap18: Berichtsdatei nicht schreibbar");
                        for (m = 0; m < 4; m = m + 1)
                            $fdisplay(fd_rpt, "mod %0d cells %0d softs %0d per_min %0d per_max %0d lat_max %0d",
                                      m, st_cells[m], st_softs[m], (st_pmax[m] == 0) ? 0 : st_pmin[m],
                                      st_pmax[m], st_lmax[m]);
                        $fdisplay(fd_rpt, "tb_err %0d", tb_err);
                        $fclose(fd_rpt);
                        if (tb_err != 0)
                            $fatal(1, "tb_ap18: %0d Fehler der Protokollpruefung", tb_err);
                        $display("HNAP_TB_RESULT tb_ap18 PASS jobs=%0d cells=%0d pace=%0d", NJOB, NCELL, pace);
                        $finish;
                    end
                end
            endcase
        end
    end

endmodule

`default_nettype wire
