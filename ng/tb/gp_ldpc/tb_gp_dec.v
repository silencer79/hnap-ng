// tb_gp_dec.v - Gegenprüfung ng/rtl/ng_ldpc_dec.v (Eingangsstufe, Wiederholungspuffer, Kern) mit ng_ldpc_rom.v
// (Verilator --binary --timing)
//
// Eigener Prüfstand der Gegenprüfung: er sieht nur die Ports des Decoders (kein Blick in interne Speicher) und
// schreibt je Auftrag Nutzbytes, Durchläufe, Merker und Takte in eine Textdatei; gp_dec.py vergleicht mit dem
// Festkommamodell ng/sim/ldpc_fest.py. Hier geprüft wird nur das Protokoll.
//   +jobs=   je Zeile: Typ Stufe rv neu Platz max_it E Versatz Resetpunkt
//            Typ 0 Sendung, Typ 1 leerer Stufenplatz (job_err erwartet), Typ 2 Sendung mit Reset Resetpunkt Takte
//            nach der Annahme (1 Takt rst; danach sind im Decoder alle Plätze leer)
//   +soft=   alle Softwerte (2 Hexstellen je Zeile, 6 bit Zweierkomplement, Strom e), Versatz je Auftrag
//   +njobs=N +lat=K (Antwortlatenz 1 ... K, 0/1 = fest 1)  +latfest=K (Latenz fest K)  +bp=N (out_ready in etwa N/16 der Takte 0)
//   +bplang=1 dazu lange Gegendruck-Pausen (bis 4095 Takte)  +jgap=1 Pausen vor Aufträgen  +seed=N
//   +aus=    je Auftrag "J Nr Typ Stufe rv <Bytes hex> T <Takte> I <Durchläufe> M <Merker>" bzw. "ERR <Takte>",
//            "RST"; Takte = Annahme bis Übernahme des letzten Bytes, beide mitgezählt
//   +sum=    Summenzeile mit Protokollfehlern
`timescale 1ns/1ps
`default_nettype none

module tb_gp_dec;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXJOB   = 4096;
    parameter MAXSOFT  = 4194304;
    parameter WD_TAKTE = 600000;
    parameter SB_OFFEN = 8;

    reg clk;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    integer j_typ [0:MAXJOB-1];
    integer j_st  [0:MAXJOB-1];
    integer j_rv  [0:MAXJOB-1];
    integer j_neu [0:MAXJOB-1];
    integer j_pl  [0:MAXJOB-1];
    integer j_mi  [0:MAXJOB-1];
    integer j_e   [0:MAXJOB-1];
    integer j_off [0:MAXJOB-1];
    integer j_rd  [0:MAXJOB-1];
    reg [5:0] swerte [0:MAXSOFT-1];

    reg [2047:0] f_jobs, f_soft, f_aus, f_sum;
    integer njobs, latmax, latfest, bp, bplang, jgap, seed, fd, fo, rc, i;

    function [31:0] xs;
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    reg         rst_init, rst_m;
    wire        rst = rst_init | rst_m;
    reg         job_valid;
    wire        job_ready;
    reg  [3:0]  job_stufe;
    reg  [1:0]  job_rv;
    reg         job_neu;
    reg  [2:0]  job_platz;
    reg  [4:0]  job_maxit;
    wire        job_err;
    wire        sb_re;
    wire [12:0] sb_idx;
    reg         sb_valid;
    reg  [5:0]  sb_data;
    wire        out_valid, out_last, out_merker, busy, it_puls;
    wire [7:0]  out_data;
    wire [4:0]  out_its;
    reg         out_ready;
    wire        rom_ten, rom_ken;
    wire [9:0]  rom_taddr;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_tdata, rom_kdata, a_kdata, a_tdata;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(1'b0), .a_kaddr(12'd0), .a_kdata(a_kdata),
        .a_ten(1'b0), .a_taddr(10'd0), .a_tdata(a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );

    ng_ldpc_dec #(.H(8), .SB_OFFEN(SB_OFFEN)) dut (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_neu(job_neu),
        .job_platz(job_platz), .job_maxit(job_maxit), .job_err(job_err),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(out_valid), .out_data(out_data), .out_last(out_last), .out_ready(out_ready),
        .out_its(out_its), .out_merker(out_merker), .busy(busy), .it_puls(it_puls),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    integer zyk, fortschritt, jn, cur, jw, t_an, rcnt, bpz;
    integer n_prot, n_sb, n_fertig, n_err, n_rst, n_bytes;
    reg [31:0] rz, rzl;
    reg        offen, ofl, erstes;
    reg        p_valid, p_ready, p_last;
    reg  [7:0] p_data;
    reg  [4:0] its0;
    reg        mk0;
    wire       annahme = job_valid && job_ready && !rst;
    reg        ende;

    // Aufträge, out_ready, Reset mitten im Auftrag
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if (rst_init) begin
            job_valid <= 1'b0;
            out_ready <= 1'b0;
            rst_m     <= 1'b0;
            jn        <= 0;
            jw        <= 0;
            rcnt      <= 0;
            bpz       <= 0;
        end else begin
            rz = xs(rz);
            rst_m <= 1'b0;
            if (rcnt > 1) begin
                rcnt <= rcnt - 1;
            end else if (rcnt == 1) begin
                rcnt  <= 0;
                rst_m <= 1'b1;
            end
            if (annahme) begin
                job_valid <= 1'b0;
                jn        <= jn + 1;
                jw        <= (jgap != 0 && rz[2:0] == 3'd0) ? {24'd0, rz[15:8]} : 0;
                if (j_typ[jn] == 2)
                    rcnt <= j_rd[jn];
            end else if (!job_valid && jn < njobs && !rst) begin
                if (jw == 0) begin
                    job_valid <= 1'b1;
                    job_stufe <= j_st[jn][3:0];
                    job_rv    <= j_rv[jn][1:0];
                    job_neu   <= j_neu[jn][0];
                    job_platz <= j_pl[jn][2:0];
                    job_maxit <= j_mi[jn][4:0];
                end else begin
                    jw <= jw - 1;
                end
            end
            // Gegendruck: kurz zufällig, dazu selten lange Pausen
            if (bpz > 0) begin
                bpz       <= bpz - 1;
                out_ready <= 1'b0;
            end else begin
                if (bplang != 0 && rz[31:24] == 8'd0)
                    bpz <= {20'd0, rz[11:0]};
                out_ready <= (bp == 0) || ({28'd0, rz[23:20]} >= bp);
            end
        end
    end

    // Softwert-Quelle: Antwort in Reihenfolge nach Latenz 1 ... latmax
    integer q_idx [0:255];
    integer q_due [0:255];
    integer q_rd, q_wr, q_n, last_due, ri, nof, lat, due;
    always @(posedge clk) begin
        if (rst) begin
            sb_valid <= 1'b0;
            sb_data  <= 6'd0;
            q_rd = 0; q_wr = 0; q_n = 0; last_due = 0; nof = 0; ri = 0;
        end else begin
            rzl = xs(rzl);
            if (annahme)
                ri = 0;
            if (sb_valid)
                nof = nof - 1;
            if (sb_re) begin
                if (cur < 0 || j_typ[cur] == 1 || {19'd0, sb_idx} != ri || ri >= j_e[cur])
                    n_sb <= n_sb + 1;
                ri  = ri + 1;
                nof = nof + 1;
                if (nof > SB_OFFEN)
                    n_sb <= n_sb + 1;
                lat = (latfest > 0) ? latfest : (latmax <= 1) ? 1 : 1 + ({1'b0, rzl[30:0]} % latmax);
                due = zyk + lat;
                if (due <= last_due)
                    due = last_due + 1;
                q_idx[q_wr] = (cur < 0) ? 0 : j_off[cur] + {19'd0, sb_idx};
                q_due[q_wr] = due;
                q_wr = (q_wr + 1) % 256;
                q_n = q_n + 1;
                last_due = due;
            end
            if (q_n > 0 && q_due[q_rd] <= zyk + 1) begin
                sb_valid <= 1'b1;
                sb_data  <= swerte[q_idx[q_rd]];
                q_rd = (q_rd + 1) % 256;
                q_n = q_n - 1;
            end else begin
                sb_valid <= 1'b0;
                sb_data  <= rzl[5:0];       // Unsinn außerhalb gültiger Antworten
            end
        end
    end

    // Ausgabe mitschreiben, Protokoll
    always @(posedge clk) begin
        if (rst_init) begin
            offen   <= 1'b0;
            p_valid <= 1'b0;
            cur     <= -1;
        end else begin
            if (p_valid && !p_ready && !rst && (!out_valid || out_data !== p_data || out_last !== p_last))
                n_prot <= n_prot + 1;
            p_valid <= out_valid && !rst;
            p_ready <= out_ready;
            p_data  <= out_data;
            p_last  <= out_last;
            if (rst_m) begin
                if (offen) begin
                    $fwrite(fo, " RST\n");
                    n_rst <= n_rst + 1;
                end
                offen   <= 1'b0;
                p_valid <= 1'b0;
            end else begin
                ofl = offen;
                if (job_err) begin
                    if (!ofl)
                        n_prot <= n_prot + 1;
                    $fwrite(fo, "ERR %0d\n", zyk - t_an + 1);
                    n_err <= n_err + 1;
                    ofl = 1'b0;
                end
                if (out_valid && out_ready) begin
                    if (!ofl)
                        n_prot <= n_prot + 1;
                    if (erstes) begin
                        its0 <= out_its;
                        mk0  <= out_merker;
                        erstes <= 1'b0;
                    end else if (out_its !== its0 || out_merker !== mk0) begin
                        n_prot <= n_prot + 1;
                    end
                    $fwrite(fo, "%02X", out_data);
                    n_bytes <= n_bytes + 1;
                    if (out_last) begin
                        $fwrite(fo, " T %0d I %0d M %0d\n", zyk - t_an + 1, out_its, out_merker);
                        ofl = 1'b0;
                        n_fertig <= n_fertig + 1;
                    end
                end
                if (annahme) begin
                    if (ofl)
                        n_prot <= n_prot + 1;
                    $fwrite(fo, "J %0d %0d %0d %0d ", jn, j_typ[jn], j_st[jn], j_rv[jn]);
                    ofl = 1'b1;
                    cur    <= jn;
                    t_an   <= zyk;
                    erstes <= 1'b1;
                end
                offen <= ofl;
            end
        end
    end

    always @(posedge clk) begin
        if (annahme || sb_re || (out_valid && out_ready) || job_err || rst_m || it_puls)
            fortschritt <= zyk;
        if (!rst_init && ((jn == njobs && !offen && !busy && !job_valid && zyk > 10) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end

    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs = 0;
        if (!$value$plusargs("soft=%s", f_soft))   f_soft = 0;
        if (!$value$plusargs("aus=%s", f_aus))     f_aus = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum = 0;
        if (!$value$plusargs("njobs=%d", njobs))   njobs = 0;
        if (!$value$plusargs("lat=%d", latmax))    latmax = 0;
        if (!$value$plusargs("bp=%d", bp))         bp = 0;
        if (!$value$plusargs("latfest=%d", latfest)) latfest = 0;
        if (!$value$plusargs("bplang=%d", bplang)) bplang = 0;
        if (!$value$plusargs("jgap=%d", jgap))     jgap = 0;
        if (!$value$plusargs("seed=%d", seed))     seed = 1;
        fd = $fopen(f_jobs, "r");
        for (i = 0; i < njobs; i = i + 1) begin
            rc = $fscanf(fd, "%d %d %d %d %d %d %d %d %d", j_typ[i], j_st[i], j_rv[i], j_neu[i], j_pl[i], j_mi[i],
                         j_e[i], j_off[i], j_rd[i]);
            if (rc != 9) begin
                $display("GP_DEC FAIL Auftragsliste Zeile %0d", i);
                $finish;
            end
        end
        $fclose(fd);
        $readmemh(f_soft, swerte);
        fo = $fopen(f_aus, "w");
        rz  = 32'h6a09e667 ^ seed;
        rzl = 32'hbb67ae85 ^ (seed * 7 + 3);
        zyk = 0; fortschritt = 0; n_prot = 0; n_sb = 0; n_fertig = 0; n_err = 0; n_rst = 0; n_bytes = 0;
        ende = 1'b0;
        rst_init = 1'b1;
        repeat (5) @(posedge clk);
        rst_init = 1'b0;
        wait (ende == 1'b1);
        repeat (5) @(posedge clk);
        $fclose(fo);
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "GP_DEC auftraege=%0d/%0d fertig=%0d err=%0d rst=%0d bytes=%0d protokoll=%0d anforderungen=%0d takte=%0d busy=%0d",
                  jn, njobs, n_fertig, n_err, n_rst, n_bytes, n_prot, n_sb, zyk, busy);
        $fclose(fd);
        $finish;
    end
endmodule

`default_nettype wire
