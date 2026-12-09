// tb_ldpc_enc.v - Pruefstand fuer ng/rtl/ng_ldpc_enc.v mit ng/rtl/ng_ldpc_rom.v (Verilator --binary --timing)
//
// Stimulus und Sollwerte schreibt run_ldpc_enc.py nach build/ (Vektoren aus ng/sim/ldpc_vektoren.py bzw. demselben
// Modell ldpc_fest.Kode):
//   +jobs=   je Auftrag 6 Worte (8 Hexstellen): Stufe, rv, Nutzbytes, Sendebits E, Byte-Versatz, Bit-Versatz
//            (Auftrag mit 0 Bits = unbelegter Stufenplatz 15: 0 Bytes, erwartet job_err; im Umlauf-Lauf ist Platz 15
//             mit einem Pruefkode belegt, ldpc_rom.py --umlauf)
//   +bytes=  alle Nutzbytes in Auftragsreihenfolge (2 Hexstellen je Zeile)
//   +bits=   alle Soll-Sendebits in Auftragsreihenfolge, Sendereihenfolge f (1 Stelle je Zeile)
//   +njobs= +nbytes= +nbits=   Anzahlen
//   +gap=1   zufaellige Luecken am Byte-Eingang (in_valid etwa 3/4 der Takte)
//   +bp=1    zufaelliges out_ready (etwa 2/3 der Takte)
//   +jgap=1  zufaellige Pausen vor job_valid (sonst liegt der naechste Auftrag sofort an: direkt hintereinander)
//   +seed=N  Startwert der Zufallsfolgen (eigener Xorshift, unabhaengig vom Simulator)
//   +rpt=    je Auftrag eine Zeile: Nr Stufe rv Bytes Bits Takte Bitfehler Lastfehler
//            (Takte = Taktflanken von der Annahme des Auftrags bis zur Uebernahme des letzten Bits, beide mitgezaehlt;
//             Stufe 15: Takte = -1)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..."
// Port b des ROM liest waehrend des ganzen Laufs: zuerst alle 4096 KROM- und 1024 TROM-Adressen der Reihe nach,
// danach zufaellig, und vergleicht mit dem Inhalt der ROM-Dateien (zweiter Leseport neben dem Kodierer an Port a).
// Protokollpruefung: out_valid/out_bit/out_last bleiben stehen, solange out_ready = 0.
`timescale 1ns/1ps
`default_nettype none

module tb_ldpc_enc;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXJOB   = 2048;
    parameter MAXBYTE  = 524288;
    parameter MAXBIT   = 4194304;
    parameter WD_TAKTE = 200000;            // Takte ohne Fortschritt bis zum Abbruch

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [31:0] jobs  [0:6*MAXJOB-1];
    reg [7:0]  bytes [0:MAXBYTE-1];
    reg [0:0]  bits  [0:MAXBIT-1];
    reg [17:0] kref  [0:4095];
    reg [17:0] tref  [0:1023];

    reg [1023:0] f_jobs;
    reg [1023:0] f_bytes;
    reg [1023:0] f_bits;
    reg [1023:0] f_rpt;
    reg [1023:0] f_sum;
    integer njobs, nbytes, nbits, gap, bp, jgap, seed;
    integer fd;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    // ---------------------------------------------------------------- DUT und ROM
    reg         job_valid;
    wire        job_ready;
    reg  [3:0]  job_stufe;
    reg  [1:0]  job_rv;
    wire        job_err;
    reg         in_valid;
    wire        in_ready;
    reg  [7:0]  in_data;
    wire        out_valid;
    wire        out_bit;
    wire        out_last;
    reg         out_ready;
    wire        busy;
    wire        rom_ten;
    wire [9:0]  rom_taddr;
    wire [17:0] rom_tdata;
    wire        rom_ken;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_kdata;
    reg         pb_ken;
    reg  [11:0] pb_kaddr;
    wire [17:0] pb_kdata;
    reg         pb_ten;
    reg  [9:0]  pb_taddr;
    wire [17:0] pb_tdata;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(rom_ken), .a_kaddr(rom_kaddr), .a_kdata(rom_kdata),
        .a_ten(rom_ten), .a_taddr(rom_taddr), .a_tdata(rom_tdata),
        .b_ken(pb_ken), .b_kaddr(pb_kaddr), .b_kdata(pb_kdata),
        .b_ten(pb_ten), .b_taddr(pb_taddr), .b_tdata(pb_tdata)
    );

    ng_ldpc_enc dut (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_err(job_err),
        .in_valid(in_valid), .in_ready(in_ready), .in_data(in_data),
        .out_valid(out_valid), .out_bit(out_bit), .out_last(out_last), .out_ready(out_ready), .busy(busy),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    // ---------------------------------------------------------------- Zaehler
    integer zyk;
    integer fortschritt;                    // Takt des letzten Fortschritts
    integer t_an  [0:MAXJOB-1];
    integer t_end [0:MAXJOB-1];
    integer j_bitf [0:MAXJOB-1];
    integer j_lastf [0:MAXJOB-1];
    integer n_err_soll;
    integer n_err_ist;
    integer n_bytes_ist;
    integer n_prot;
    integer i;

    // ---------------------------------------------------------------- Auftraege
    integer jn;
    integer jw;
    reg [31:0] rz_job;
    always @(posedge clk) begin
        if (rst) begin
            job_valid <= 1'b0;
            job_stufe <= 4'd0;
            job_rv    <= 2'd0;
            jn        <= 0;
            jw        <= 0;
        end else begin
            rz_job <= xs(rz_job);
            if (job_valid && job_ready) begin
                t_an[jn]    <= zyk;
                job_valid   <= 1'b0;
                jn          <= jn + 1;
                jw          <= (jgap != 0 && rz_job[1:0] == 2'd0) ? {26'd0, rz_job[13:8]} : 0;
            end else if (!job_valid && jn < njobs) begin
                if (jw == 0) begin
                    job_valid <= 1'b1;
                    job_stufe <= jobs[6*jn][3:0];
                    job_rv    <= jobs[6*jn+1][1:0];
                end else begin
                    jw <= jw - 1;
                end
            end
        end
    end

    // ---------------------------------------------------------------- Nutzbytes
    integer bi;
    reg [31:0] rz_in;
    always @(posedge clk) begin
        if (rst) begin
            in_valid <= 1'b0;
            in_data  <= 8'd0;
            bi       <= 0;
        end else begin
            rz_in <= xs(rz_in);
            if (in_valid && in_ready)
                n_bytes_ist <= n_bytes_ist + 1;
            if (!in_valid || in_ready) begin
                if (bi < nbytes && (gap == 0 || rz_in[1:0] != 2'd0)) begin
                    in_valid <= 1'b1;
                    in_data  <= bytes[bi];
                    bi       <= bi + 1;
                end else begin
                    in_valid <= 1'b0;
                end
            end
        end
    end

    // ---------------------------------------------------------------- Sendebits pruefen
    integer ob;                             // naechstes Sollbit
    integer oj;                             // Auftrag der laufenden Ausgabe
    integer oend;                           // Ende seiner Bits (exklusiv)
    integer nj;
    reg     letzt;
    reg [31:0] rz_out;
    reg     p_valid, p_ready, p_bit, p_last;
    always @(posedge clk) begin
        if (rst) begin
            out_ready <= 1'b0;
            p_valid   <= 1'b0;
            p_ready   <= 1'b0;
        end else begin
            rz_out    <= xs(rz_out);
            out_ready <= (bp == 0) ? 1'b1 : (rz_out[3:0] < 4'd11);
            // Protokoll: ohne Uebernahme bleibt alles stehen
            if (p_valid && !p_ready && (!out_valid || out_bit !== p_bit || out_last !== p_last))
                n_prot <= n_prot + 1;
            p_valid <= out_valid;
            p_ready <= out_ready;
            p_bit   <= out_bit;
            p_last  <= out_last;
            if (job_err)
                n_err_ist <= n_err_ist + 1;
            if (out_valid && out_ready) begin
                if (ob >= nbits || oj >= njobs) begin
                    n_prot <= n_prot + 1;           // mehr Bits als erwartet
                end else begin
                    letzt = (ob + 1 == oend);
                    if (out_bit !== bits[ob][0])
                        j_bitf[oj] <= j_bitf[oj] + 1;
                    if (out_last !== letzt)
                        j_lastf[oj] <= j_lastf[oj] + 1;
                    ob <= ob + 1;
                    if (letzt) begin
                        t_end[oj] <= zyk;
                        nj = oj + 1;
                        while (nj < njobs && jobs[6*nj+3] == 0)
                            nj = nj + 1;
                        oj <= nj;
                        if (nj < njobs)
                            oend <= jobs[6*nj+5] + jobs[6*nj+3];
                    end
                end
            end
        end
    end

    // ---------------------------------------------------------------- ROM Port b
    integer pb_n, pb_f, pb_sweep, pb_dn, pb_df;
    reg [31:0] rz_pb;
    reg        pk1, pk2, pt1, pt2;
    reg [11:0] pka1, pka2;
    reg [9:0]  pta1, pta2;
    always @(posedge clk) begin
        if (rst) begin
            pb_ken <= 1'b0;
            pb_ten <= 1'b0;
            pk1 <= 1'b0; pk2 <= 1'b0; pt1 <= 1'b0; pt2 <= 1'b0;
            pb_sweep <= 0;
        end else begin
            rz_pb <= xs(rz_pb);
            if (pb_sweep < 4096) begin
                pb_ken   <= 1'b1;
                pb_kaddr <= pb_sweep[11:0];
                pb_ten   <= (pb_sweep < 1024);
                pb_taddr <= pb_sweep[9:0];
                pb_sweep <= pb_sweep + 1;
            end else begin
                pb_ken   <= rz_pb[0];
                pb_kaddr <= rz_pb[13:2];
                pb_ten   <= rz_pb[1];
                pb_taddr <= rz_pb[23:14];
            end
            pk1 <= pb_ken; pka1 <= pb_kaddr; pk2 <= pk1; pka2 <= pka1;
            pt1 <= pb_ten; pta1 <= pb_taddr; pt2 <= pt1; pta2 <= pta1;
            pb_dn = 0;
            pb_df = 0;
            if (pk2) begin
                pb_dn = pb_dn + 1;
                if (pb_kdata !== kref[pka2])
                    pb_df = pb_df + 1;
            end
            if (pt2) begin
                pb_dn = pb_dn + 1;
                if (pb_tdata !== tref[pta2])
                    pb_df = pb_df + 1;
            end
            pb_n <= pb_n + pb_dn;
            pb_f <= pb_f + pb_df;
        end
    end

    // ---------------------------------------------------------------- Ablauf
    integer bitf_sum, lastf_sum;
    reg     ok;
    reg     ende;
    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs  = 0;
        if (!$value$plusargs("bytes=%s", f_bytes)) f_bytes = 0;
        if (!$value$plusargs("bits=%s", f_bits))   f_bits  = 0;
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = 0;
        if (!$value$plusargs("njobs=%d", njobs))   njobs   = 0;
        if (!$value$plusargs("nbytes=%d", nbytes)) nbytes  = 0;
        if (!$value$plusargs("nbits=%d", nbits))   nbits   = 0;
        if (!$value$plusargs("gap=%d", gap))       gap     = 0;
        if (!$value$plusargs("bp=%d", bp))         bp      = 0;
        if (!$value$plusargs("jgap=%d", jgap))     jgap    = 0;
        if (!$value$plusargs("seed=%d", seed))     seed    = 1;
        $readmemh(f_jobs, jobs);
        $readmemh(f_bytes, bytes);
        $readmemh(f_bits, bits);
        $readmemh(KANTEN_DATEI, kref);
        $readmemh(TABELLE_DATEI, tref);
        rz_job = 32'h9e3779b9 ^ seed;
        rz_in  = 32'h7f4a7c15 ^ (seed * 3 + 1);
        rz_out = 32'h85ebca6b ^ (seed * 5 + 2);
        rz_pb  = 32'hc2b2ae35 ^ (seed * 7 + 3);
        n_err_soll = 0;
        for (i = 0; i < njobs; i = i + 1) begin
            t_an[i] = -1; t_end[i] = -1; j_bitf[i] = 0; j_lastf[i] = 0;
            if (jobs[6*i+3] == 0)
                n_err_soll = n_err_soll + 1;
        end
        n_err_ist = 0; n_bytes_ist = 0; n_prot = 0; pb_n = 0; pb_f = 0;
        zyk = 0; fortschritt = 0;
        ob = 0; oj = 0;
        while (oj < njobs && jobs[6*oj+3] == 0)
            oj = oj + 1;
        oend = (oj < njobs) ? jobs[6*oj+5] + jobs[6*oj+3] : 0;
        ende = 1'b0;
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (20) @(posedge clk);
        // Auswertung
        bitf_sum = 0; lastf_sum = 0;
        fd = $fopen(f_rpt, "w");
        for (i = 0; i < njobs; i = i + 1) begin
            bitf_sum  = bitf_sum + j_bitf[i];
            lastf_sum = lastf_sum + j_lastf[i];
            $fdisplay(fd, "%0d %0d %0d %0d %0d %0d %0d %0d", i, jobs[6*i], jobs[6*i+1], jobs[6*i+2], jobs[6*i+3],
                      (jobs[6*i+3] == 0) ? -1 : (t_end[i] - t_an[i] + 1), j_bitf[i], j_lastf[i]);
        end
        $fclose(fd);
        ok = (jn == njobs) && (ob == nbits) && (bitf_sum == 0) && (lastf_sum == 0) && (n_prot == 0)
             && (n_err_ist == n_err_soll) && (n_bytes_ist == nbytes) && (pb_f == 0) && (pb_n > 5120);
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "NG_TB_SIM %s jobs=%0d/%0d bits=%0d/%0d bitfehler=%0d lastfehler=%0d protokoll=%0d err=%0d/%0d bytes=%0d/%0d portb=%0d portb_fehler=%0d takte=%0d",
                  ok ? "PASS" : "FAIL", jn, njobs, ob, nbits, bitf_sum, lastf_sum, n_prot, n_err_ist, n_err_soll,
                  n_bytes_ist, nbytes, pb_n, pb_f, zyk);
        $fclose(fd);
        $display("NG_TB_SIM %s jobs=%0d bits=%0d bitfehler=%0d takte=%0d", ok ? "PASS" : "FAIL", jn, ob, bitf_sum, zyk);
        $finish;
    end

    // Taktzaehler, Fortschritt (Annahme eines Auftrags oder eines Bits) und Ende: alle Auftraege angenommen, alle
    // Bits da, DUT frei - oder WD_TAKTE Takte ohne Fortschritt (Zeitueberwachung)
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if ((job_valid && job_ready) || (out_valid && out_ready))
            fortschritt <= zyk;
        if (!rst && ((jn == njobs && ob == nbits && !busy) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end
endmodule

`default_nettype wire
