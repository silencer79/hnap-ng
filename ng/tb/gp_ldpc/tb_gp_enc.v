// tb_gp_enc.v - Gegenprüfung ng/rtl/ng_ldpc_enc.v (Kodierer) mit ng/rtl/ng_ldpc_rom.v (Verilator --binary --timing)
//
// Eigener Prüfstand der Gegenprüfung: er vergleicht nichts selbst, sondern schreibt die Sendebits jedes Auftrags in
// eine Textdatei; gp_enc.py vergleicht sie mit einem eigenen Kodierer und einer wörtlichen Ratenanpassung nach
// TS 38.212 §5.4.2.1/§5.4.2.2 sowie mit nrldpc.NRLDPC (rv0).
//   +jobs=   je Zeile: Stufe rv Nutzbytes Byte-Versatz Resetpunkt (0 = kein Reset, sonst Reset so viele Takte nach
//            der Annahme; der Auftrag gilt dann als abgebrochen)
//   +bytes=  Nutzbytes (2 Hexstellen je Zeile)   +njobs=  Zahl der Aufträge
//   +gap=N   in_valid in etwa N/8 der Takte aus (0 = nie)     +bp=N  out_ready in etwa N/16 der Takte 0 (0 = nie)
//   +jgap=1  zufällige Pausen vor Aufträgen                   +seed=N
//   +aus=    Ausgabe: je Auftrag "J Nr Stufe rv <Bits> T <Takte>" bzw. "... ERR <Takte>" / "... RST"
//            (Takte = Annahme bis Übernahme des letzten Bits, beide mitgezählt)
//   +sum=    Summenzeile mit Protokollfehlern
`timescale 1ns/1ps
`default_nettype none

module tb_gp_enc;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXJOB   = 4096;
    parameter MAXBYTE  = 1048576;
    parameter WD_TAKTE = 300000;

    reg clk;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    integer j_stufe [0:MAXJOB-1];
    integer j_rv    [0:MAXJOB-1];
    integer j_nb    [0:MAXJOB-1];
    integer j_off   [0:MAXJOB-1];
    integer j_rdel  [0:MAXJOB-1];
    reg [7:0] bytes [0:MAXBYTE-1];

    reg [2047:0] f_jobs, f_bytes, f_aus, f_sum;
    integer njobs, gap, bp, jgap, seed, fd, fo, rc, i;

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
    wire        job_err;
    reg         in_valid;
    wire        in_ready;
    reg  [7:0]  in_data;
    wire        out_valid, out_bit, out_last;
    reg         out_ready;
    wire        busy;
    wire        rom_ten, rom_ken;
    wire [9:0]  rom_taddr;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_tdata, rom_kdata, b_kdata, b_tdata;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(rom_ken), .a_kaddr(rom_kaddr), .a_kdata(rom_kdata),
        .a_ten(rom_ten), .a_taddr(rom_taddr), .a_tdata(rom_tdata),
        .b_ken(1'b0), .b_kaddr(12'd0), .b_kdata(b_kdata),
        .b_ten(1'b0), .b_taddr(10'd0), .b_tdata(b_tdata)
    );

    ng_ldpc_enc dut (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_err(job_err),
        .in_valid(in_valid), .in_ready(in_ready), .in_data(in_data),
        .out_valid(out_valid), .out_bit(out_bit), .out_last(out_last), .out_ready(out_ready), .busy(busy),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    integer zyk, fortschritt, jn, cur, jw, t_an, bi, bend, rcnt, n_prot, n_fertig, n_err, n_rst, n_bits;
    reg [31:0] rz;
    reg        offen, ofl;
    reg        p_valid, p_ready, p_bit, p_last;
    wire       annahme = job_valid && job_ready && !rst;
    reg        ende;

    // Aufträge, Eingabe, out_ready, Reset mitten im Auftrag
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if (rst_init) begin
            job_valid <= 1'b0;
            in_valid  <= 1'b0;
            out_ready <= 1'b0;
            rst_m     <= 1'b0;
            jn        <= 0;
            jw        <= 0;
            bi        = 0;
            bend      = 0;
            rcnt      <= 0;
        end else begin
            rz = xs(rz);
            rst_m <= 1'b0;
            if (rcnt > 1) begin
                rcnt <= rcnt - 1;
            end else if (rcnt == 1) begin
                rcnt  <= 0;
                rst_m <= 1'b1;
            end
            if (in_valid && in_ready && !rst)
                bi = bi + 1;
            if (annahme) begin
                job_valid <= 1'b0;
                bi        = j_off[jn];
                bend      = j_off[jn] + j_nb[jn];
                jn        <= jn + 1;
                jw        <= (jgap != 0 && rz[2:0] == 3'd0) ? {26'd0, rz[13:8]} : 0;
                if (j_rdel[jn] > 0)
                    rcnt <= j_rdel[jn];
            end else if (!job_valid && jn < njobs && !rst) begin
                if (jw == 0) begin
                    job_valid <= 1'b1;
                    job_stufe <= j_stufe[jn][3:0];
                    job_rv    <= j_rv[jn][1:0];
                end else begin
                    jw <= jw - 1;
                end
            end
            if (rst_m)
                bend = bi;                  // abgebrochener Auftrag: keine Bytes mehr
            in_valid  <= (bi < bend) && ((gap == 0) || ({29'd0, rz[18:16]} >= gap));
            in_data   <= bytes[bi];
            out_ready <= (bp == 0) || ({28'd0, rz[23:20]} >= bp);
        end
    end

    // Ausgabe mitschreiben, Protokoll
    always @(posedge clk) begin
        if (rst_init) begin
            offen   <= 1'b0;
            p_valid <= 1'b0;
            cur     <= -1;
        end else begin
            if (p_valid && !p_ready && (!out_valid || out_bit !== p_bit || out_last !== p_last))
                n_prot <= n_prot + 1;
            p_valid <= out_valid && !rst;
            p_ready <= out_ready;
            p_bit   <= out_bit;
            p_last  <= out_last;
            if (rst_m) begin
                if (offen) begin
                    $fwrite(fo, " RST\n");
                    n_rst <= n_rst + 1;
                end
                offen <= 1'b0;
                p_valid <= 1'b0;
            end else begin
                // Reihenfolge: Ende des laufenden Auftrags (job_err, letztes Bit) vor der Annahme des nächsten,
                // weil beides im selben Takt vorkommen darf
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
                    $fwrite(fo, "%0d", out_bit);
                    n_bits <= n_bits + 1;
                    if (out_last) begin
                        $fwrite(fo, " T %0d\n", zyk - t_an + 1);
                        ofl = 1'b0;
                        n_fertig <= n_fertig + 1;
                    end
                end
                if (annahme) begin
                    if (ofl)
                        n_prot <= n_prot + 1;
                    $fwrite(fo, "J %0d %0d %0d ", jn, j_stufe[jn], j_rv[jn]);
                    ofl = 1'b1;
                    cur   <= jn;
                    t_an  <= zyk;
                end
                offen <= ofl;
            end
        end
    end

    always @(posedge clk) begin
        if (annahme || (in_valid && in_ready) || (out_valid && out_ready) || job_err || rst_m)
            fortschritt <= zyk;
        if (!rst_init && ((jn == njobs && !offen && !busy && !job_valid && zyk > 10) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end

    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs = 0;
        if (!$value$plusargs("bytes=%s", f_bytes)) f_bytes = 0;
        if (!$value$plusargs("aus=%s", f_aus))     f_aus = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum = 0;
        if (!$value$plusargs("njobs=%d", njobs))   njobs = 0;
        if (!$value$plusargs("gap=%d", gap))       gap = 0;
        if (!$value$plusargs("bp=%d", bp))         bp = 0;
        if (!$value$plusargs("jgap=%d", jgap))     jgap = 0;
        if (!$value$plusargs("seed=%d", seed))     seed = 1;
        fd = $fopen(f_jobs, "r");
        for (i = 0; i < njobs; i = i + 1) begin
            rc = $fscanf(fd, "%d %d %d %d %d", j_stufe[i], j_rv[i], j_nb[i], j_off[i], j_rdel[i]);
            if (rc != 5) begin
                $display("GP_ENC FAIL Auftragsliste Zeile %0d", i);
                $finish;
            end
        end
        $fclose(fd);
        $readmemh(f_bytes, bytes);
        fo = $fopen(f_aus, "w");
        rz = 32'h2545f491 ^ seed;
        zyk = 0; fortschritt = 0; n_prot = 0; n_fertig = 0; n_err = 0; n_rst = 0; n_bits = 0;
        ende = 1'b0;
        rst_init = 1'b1;
        repeat (5) @(posedge clk);
        rst_init = 1'b0;
        wait (ende == 1'b1);
        repeat (5) @(posedge clk);
        $fclose(fo);
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "GP_ENC auftraege=%0d/%0d fertig=%0d err=%0d rst=%0d bits=%0d protokoll=%0d takte=%0d busy=%0d",
                  jn, njobs, n_fertig, n_err, n_rst, n_bits, n_prot, zyk, busy);
        $fclose(fd);
        $finish;
    end
endmodule

`default_nettype wire
