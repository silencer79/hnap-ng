// tb_ldpc_dec_core.v - Prüfstand für ng/rtl/ng_ldpc_dec_core.v mit ng/rtl/ng_ldpc_rom.v (Verilator --binary --timing)
//
// Stimulus und Sollwerte stammen aus dem Festkommamodell ng/sim/ldpc_fest.py: die Dateien der Decoder-Fälle von
// ng/sim/ldpc_vektoren.py (dek_NNN/sSS_app.hex, sSS_aus.hex) werden unverändert gelesen, dazu gleich aufgebaute
// Dateien für die Zusatzblöcke von run_ldpc_dec_core.py.
//   +jobs=   Textdatei, je Block eine Zeile mit 11 Feldern:
//              Stufe  P  Maske(hex, Bit r = Zeile r)  max_it  N  Bytes  Durchläufe  Merker  Schritt  app-Datei  aus-Datei
//            N = Zahl der Werte im Softwertspeicher (Spalten 0 ... Kbf + r_max); app-Datei: (Durchläufe + 1)*N Werte
//            zu 9 bit (3 Hexstellen): Startinhalt, dann der Inhalt nach jedem Durchlauf; aus-Datei: Nutzbytes.
//            Schritt: Ladereihenfolge n = (i*Schritt) mod N (1 = aufsteigend, N-1 = absteigend, sonst gestreut).
//            N = 0: Auftrag mit unbelegtem Stufenplatz, erwartet wird job_err, kein Laden, keine Ausgabe.
//   +njobs=  Zahl der Blöcke
//   +gap=1   zufällige Lücken an der Ladeschnittstelle (ld_valid etwa 3/4 der Takte)
//   +bp=1    zufälliges out_ready (etwa 2/3 der Takte)
//   +jgap=1  zufällige Pausen (bis 255 Takte bei freiem Kern) vor job_valid; sonst liegt der nächste Auftrag sofort
//            nach dem Laden an und wird im Takt nach dem letzten Byte angenommen: Aufträge direkt hintereinander
//   +rstn=K  K > 0: in jedem K-ten Block einmal Reset mitten im Ablauf (zufälliger Takt beim Lesen der Tabelle,
//            beim Laden, im Dekodieren oder in der Ausgabe); danach wird derselbe Block neu aufgegeben und muss
//            vollständig stimmen
//   +seed=N  Startwert der Zufallsfolgen (eigener Xorshift, unabhängig vom Simulator)
//   +rpt=    je Block eine Zeile: Nr Stufe Durchläufe Merker Takte Bytefehler Lastfehler Durchlauffehler Merkerfehler
//            Speicherfehler verglichene_Speicherworte Abzüge Pause
//            (Takte = Taktflanken von der Annahme des Auftrags bis zur Übernahme des letzten Bytes, beide mitgezählt;
//             Pause = Takte von der Übernahme des letzten Bytes des vorigen Blocks bis zur Annahme dieses Auftrags)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..."
// Geprüft wird je Block: jedes Nutzbyte, out_last, out_its und out_merker bei jedem Byte, die Zahl der Durchläufe
// (it_puls), der ganze Softwertspeicher nach jedem Durchlauf (N Worte über die Bänke des Kerns, Kodebit n = Bank
// n mod P, Adresse n div P) und das Protokoll (out_valid/out_data/out_last/out_its/out_merker bleiben stehen, solange
// out_ready = 0; keine Ausgabe und kein it_puls ohne laufenden Block).
`timescale 1ns/1ps
`default_nettype none

module tb_ldpc_dec_core;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXJOB   = 2048;
    parameter MAXAPP   = 300000;            // (Durchläufe + 1)*N, höchstens 32*8928
    parameter WD_TAKTE = 100000;            // Takte ohne Fortschritt bis zum Abbruch

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    // ---------------------------------------------------------------- Blockliste
    integer    j_stufe  [0:MAXJOB-1];
    integer    j_p      [0:MAXJOB-1];
    reg [45:0] j_maske  [0:MAXJOB-1];
    integer    j_maxit  [0:MAXJOB-1];
    integer    j_n      [0:MAXJOB-1];
    integer    j_bytes  [0:MAXJOB-1];
    integer    j_its    [0:MAXJOB-1];
    integer    j_merker [0:MAXJOB-1];
    integer    j_schritt[0:MAXJOB-1];
    reg [2047:0] j_fapp [0:MAXJOB-1];       // Dateinamen als Zeichenketten in Registern (bis 255 Zeichen)
    reg [2047:0] j_faus [0:MAXJOB-1];

    reg [8:0]  app  [0:MAXAPP-1];           // Startinhalt und Abzüge des laufenden Blocks
    reg [7:0]  soll [0:1023];               // Nutzbytes des laufenden Blocks

    reg [2047:0] f_jobs, f_rpt, f_sum, f_app, f_aus;
    integer njobs, gap, bp, jgap, seed, rstn;
    integer fd, rc;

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
    reg  [45:0] job_maske;
    reg  [4:0]  job_maxit;
    wire        job_err;
    reg         ld_valid;
    wire        ld_ready;
    reg  [13:0] ld_addr;
    reg  [8:0]  ld_data;
    reg         ld_last;
    wire        out_valid;
    wire [7:0]  out_data;
    wire        out_last;
    reg         out_ready;
    wire [4:0]  out_its;
    wire        out_merker;
    wire        busy;
    wire        it_puls;
    wire        rom_ten;
    wire [9:0]  rom_taddr;
    wire [17:0] rom_tdata;
    wire        rom_ken;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_kdata;
    wire [17:0] a_kdata;
    wire [17:0] a_tdata;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(1'b0), .a_kaddr(12'd0), .a_kdata(a_kdata),
        .a_ten(1'b0), .a_taddr(10'd0), .a_tdata(a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );

    reg         rstm;                       // Reset mitten im Block
    ng_ldpc_dec_core dut (
        .clk(clk), .rst(rst || rstm),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_maske(job_maske),
        .job_maxit(job_maxit), .job_err(job_err),
        .ld_valid(ld_valid), .ld_ready(ld_ready), .ld_addr(ld_addr), .ld_data(ld_data), .ld_last(ld_last),
        .out_valid(out_valid), .out_data(out_data), .out_last(out_last), .out_ready(out_ready),
        .out_its(out_its), .out_merker(out_merker), .busy(busy), .it_puls(it_puls),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    // Kodebit n aus dem Softwertspeicher des Kerns: Bank n mod P, Adresse n div P
    function [8:0] lies;
        input integer n;
        input integer p;
        integer a;
        integer b;
        begin
            if (p == 4) begin
                a = n >> 2;
                b = n & 3;
            end else begin
                a = n >> 1;
                b = n & 1;
            end
            case (b)
                0:       lies = dut.g_sp[0].u_app.mem[a];
                1:       lies = dut.g_sp[1].u_app.mem[a];
                2:       lies = dut.g_sp[2].u_app.mem[a];
                default: lies = dut.g_sp[3].u_app.mem[a];
            endcase
        end
    endfunction

    // ---------------------------------------------------------------- Zähler und Ergebnisse je Block
    integer zyk;
    integer fortschritt;
    integer t_an    [0:MAXJOB-1];
    integer t_end   [0:MAXJOB-1];
    integer r_its   [0:MAXJOB-1];
    integer r_merker[0:MAXJOB-1];
    integer e_byte  [0:MAXJOB-1];
    integer e_last  [0:MAXJOB-1];
    integer e_its   [0:MAXJOB-1];
    integer e_merker[0:MAXJOB-1];
    integer e_app   [0:MAXJOB-1];
    integer n_cmp   [0:MAXJOB-1];
    integer n_abz   [0:MAXJOB-1];
    integer n_prot;
    integer n_err_ist;
    integer n_err_soll;
    integer n_fertig;                       // Blöcke mit vollständiger Ausgabe
    integer n_rst;                          // Resets mitten im Block
    integer n_ausg_soll;
    integer i;

    // ---------------------------------------------------------------- Aufträge und Laden
    localparam D_JOB = 0, D_LOAD = 1, D_ERR = 2;
    integer dst;
    integer jn;                             // nächster bzw. laufender Auftrag
    integer cur;                            // Block, den der Kern gerade bearbeitet
    integer jw;
    integer li;
    integer lpos;
    reg [31:0] rz_job;
    reg [31:0] rz_ld;
    always @(posedge clk) begin
        if (rst) begin
            job_valid <= 1'b0;
            job_stufe <= 4'd0;
            job_maske <= 46'd0;
            job_maxit <= 5'd0;
            ld_valid  <= 1'b0;
            ld_addr   <= 14'd0;
            ld_data   <= 9'd0;
            ld_last   <= 1'b0;
            dst       <= D_JOB;
            jn        <= 0;
            jw        <= 0;
            cur       <= 0;
        end else if (rstm) begin               // laufenden Block neu aufgeben
            job_valid <= 1'b0;
            ld_valid  <= 1'b0;
            ld_last   <= 1'b0;
            dst       <= D_JOB;
            jn        <= cur;
            jw        <= 0;
        end else begin
            rz_job <= xs(rz_job);
            rz_ld  <= xs(rz_ld);
            case (dst)
                D_JOB: begin
                    if (job_valid && job_ready) begin
                        job_valid <= 1'b0;
                        t_an[jn]  <= zyk;
                        cur       <= jn;
                        li        <= 0;
                        lpos      <= 0;
                        if (j_n[jn] == 0) begin
                            dst <= D_ERR;
                        end else begin
                            f_app = j_fapp[jn];
                            f_aus = j_faus[jn];
                            $readmemh(f_app, app);
                            $readmemh(f_aus, soll);
                            dst <= D_LOAD;
                        end
                    end else if (!job_valid && jn < njobs) begin
                        if (jw == 0) begin
                            job_valid <= 1'b1;
                            job_stufe <= j_stufe[jn][3:0];
                            job_maske <= j_maske[jn];
                            job_maxit <= j_maxit[jn][4:0];
                        end else if (!busy) begin   // Pause zählt erst, wenn der Kern frei ist
                            jw <= jw - 1;
                        end
                    end
                end
                D_LOAD: begin
                    if (ld_valid && ld_ready && ld_last) begin
                        ld_valid <= 1'b0;
                        ld_last  <= 1'b0;
                        jn       <= jn + 1;
                        jw       <= (jgap != 0 && rz_job[1:0] == 2'd0) ? {24'd0, rz_job[15:8]} : 0;
                        dst      <= D_JOB;
                    end else if (!ld_valid || ld_ready) begin
                        if (li < j_n[jn] && (gap == 0 || rz_ld[1:0] != 2'd0)) begin
                            ld_valid <= 1'b1;
                            ld_addr  <= lpos[13:0];
                            ld_data  <= app[lpos];
                            ld_last  <= (li == j_n[jn] - 1);
                            li       <= li + 1;
                            lpos     <= (lpos + j_schritt[jn] >= j_n[jn]) ? lpos + j_schritt[jn] - j_n[jn]
                                                                          : lpos + j_schritt[jn];
                        end else begin
                            ld_valid <= 1'b0;
                        end
                    end
                end
                default: begin              // D_ERR: unbelegter Platz, auf job_err warten
                    if (job_err) begin
                        jn  <= jn + 1;
                        jw  <= 0;
                        dst <= D_JOB;
                    end
                end
            endcase
        end
    end

    // ---------------------------------------------------------------- Ausgabe und Softwertspeicher prüfen
    integer ob;                             // nächstes Byte des laufenden Blocks
    integer itz;                            // gezählte Durchläufe des laufenden Blocks
    integer n;
    integer fa;
    integer t_letzt;                        // Takt der Übernahme des letzten Bytes des vorigen Blocks
    integer pause   [0:MAXJOB-1];
    reg [31:0] rz_out;
    reg        p_valid, p_ready, p_last, p_merker;
    reg [7:0]  p_data;
    reg [4:0]  p_its;
    reg        aus_offen;                   // laufender Block wartet noch auf seine Ausgabe
    integer    rziel;                       // Takte bis zum Reset mitten im Block (0 = keiner geplant)
    reg        rst_war [0:MAXJOB-1];
    reg [31:0] rz_rst;
    always @(posedge clk) begin
        if (rst) begin
            out_ready <= 1'b0;
            p_valid   <= 1'b0;
            p_ready   <= 1'b0;
            ob        <= 0;
            itz       <= 0;
            aus_offen <= 1'b0;
            t_letzt   <= -1;
            rstm      <= 1'b0;
            rziel     <= 0;
        end else if (rstm) begin               // Takt des Resets: Zähler des Blocks zurück
            rstm       <= 1'b0;
            p_valid    <= 1'b0;
            aus_offen  <= 1'b0;
            n_abz[cur] <= 0;
            n_cmp[cur] <= 0;
        end else begin
            if (rziel > 1) begin
                rziel <= rziel - 1;
            end else if (rziel == 1) begin
                rziel        <= 0;
                rstm         <= 1'b1;
                rst_war[cur] <= 1'b1;
                n_rst        <= n_rst + 1;
            end
            rz_out    <= xs(rz_out);
            out_ready <= (bp == 0) ? 1'b1 : (rz_out[3:0] < 4'd11);
            if (p_valid && !p_ready && (!out_valid || out_data !== p_data || out_last !== p_last
                                        || out_its !== p_its || out_merker !== p_merker))
                n_prot <= n_prot + 1;
            p_valid  <= out_valid;
            p_ready  <= out_ready;
            p_data   <= out_data;
            p_last   <= out_last;
            p_its    <= out_its;
            p_merker <= out_merker;
            if (job_err)
                n_err_ist <= n_err_ist + 1;
            if (job_valid && job_ready) begin
                pause[jn] <= (t_letzt < 0) ? -1 : (zyk - t_letzt);
                if (j_n[jn] != 0) begin
                    if (aus_offen)
                        n_prot <= n_prot + 1;       // neuer Auftrag vor dem Ende der Ausgabe
                    aus_offen <= 1'b1;
                    ob        <= 0;
                    itz       <= 0;
                    if (rstn != 0 && (jn % rstn) == 1 && !rst_war[jn]) begin
                        rz_rst <= xs(rz_rst);
                        rziel  <= 2 + ({1'b0, rz_rst[30:0]} % (3 * j_n[jn]));
                    end
                end
            end
            if (it_puls) begin
                if (!aus_offen) begin
                    n_prot <= n_prot + 1;
                end else begin
                    itz        <= itz + 1;
                    n_abz[cur] <= n_abz[cur] + 1;
                    if (itz + 1 > j_its[cur]) begin
                        e_its[cur] <= e_its[cur] + 1;       // mehr Durchläufe als das Modell
                    end else begin
                        fa = 0;
                        for (n = 0; n < j_n[cur]; n = n + 1) begin
                            if (lies(n, j_p[cur]) !== app[(itz + 1) * j_n[cur] + n])
                                fa = fa + 1;
                        end
                        e_app[cur] <= e_app[cur] + fa;
                        n_cmp[cur] <= n_cmp[cur] + j_n[cur];
                    end
                end
            end
            if (out_valid && out_ready) begin
                if (!aus_offen || ob >= j_bytes[cur]) begin
                    n_prot <= n_prot + 1;           // Ausgabe ohne Block oder mehr Bytes als erwartet
                end else begin
                    if (out_data !== soll[ob])
                        e_byte[cur] <= e_byte[cur] + 1;
                    if (out_last !== (ob == j_bytes[cur] - 1))
                        e_last[cur] <= e_last[cur] + 1;
                    if ({27'd0, out_its} !== j_its[cur])
                        e_its[cur] <= e_its[cur] + 1;
                    if ({31'd0, out_merker} !== j_merker[cur])
                        e_merker[cur] <= e_merker[cur] + 1;
                    ob <= ob + 1;
                    if (ob == j_bytes[cur] - 1) begin
                        t_end[cur]    <= zyk;
                        t_letzt       <= zyk;
                        r_its[cur]    <= {27'd0, out_its};
                        r_merker[cur] <= {31'd0, out_merker};
                        if (itz != j_its[cur])
                            e_its[cur] <= e_its[cur] + 1;   // Zahl der it_puls ungleich Modell
                        aus_offen <= 1'b0;
                        rziel     <= 0;
                        n_fertig  <= n_fertig + 1;
                    end
                end
            end
        end
    end

    // ---------------------------------------------------------------- Ablauf
    integer s_byte, s_last, s_its, s_merker, s_app, s_cmp, s_abz, s_bytes;
    reg     ok;
    reg     ende;
    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs = 0;
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt  = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum  = 0;
        if (!$value$plusargs("njobs=%d", njobs))   njobs  = 0;
        if (!$value$plusargs("gap=%d", gap))       gap    = 0;
        if (!$value$plusargs("bp=%d", bp))         bp     = 0;
        if (!$value$plusargs("jgap=%d", jgap))     jgap   = 0;
        if (!$value$plusargs("seed=%d", seed))     seed   = 1;
        if (!$value$plusargs("rstn=%d", rstn))     rstn   = 0;
        n_err_soll = 0;
        n_ausg_soll = 0;
        fd = $fopen(f_jobs, "r");
        for (i = 0; i < njobs; i = i + 1) begin
            rc = $fscanf(fd, "%d %d %h %d %d %d %d %d %d %s %s", j_stufe[i], j_p[i], j_maske[i], j_maxit[i], j_n[i],
                         j_bytes[i], j_its[i], j_merker[i], j_schritt[i], j_fapp[i], j_faus[i]);
            if (rc != 11) begin
                $display("NG_TB_SIM FAIL Blockliste Zeile %0d: %0d Felder", i, rc);
                $finish;
            end
            t_an[i] = -1; t_end[i] = -1; r_its[i] = -1; r_merker[i] = -1; pause[i] = -1; rst_war[i] = 1'b0;
            e_byte[i] = 0; e_last[i] = 0; e_its[i] = 0; e_merker[i] = 0; e_app[i] = 0; n_cmp[i] = 0; n_abz[i] = 0;
            if (j_n[i] == 0)
                n_err_soll = n_err_soll + 1;
            else
                n_ausg_soll = n_ausg_soll + 1;
        end
        $fclose(fd);
        rz_job = 32'h9e3779b9 ^ seed;
        rz_ld  = 32'h7f4a7c15 ^ (seed * 3 + 1);
        rz_out = 32'h85ebca6b ^ (seed * 5 + 2);
        rz_rst = 32'hc2b2ae35 ^ (seed * 7 + 3);
        n_prot = 0; n_err_ist = 0; n_fertig = 0; n_rst = 0;
        zyk = 0; fortschritt = 0;
        ende = 1'b0;
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (20) @(posedge clk);
        s_byte = 0; s_last = 0; s_its = 0; s_merker = 0; s_app = 0; s_cmp = 0; s_abz = 0; s_bytes = 0;
        fd = $fopen(f_rpt, "w");
        for (i = 0; i < njobs; i = i + 1) begin
            s_byte   = s_byte + e_byte[i];
            s_last   = s_last + e_last[i];
            s_its    = s_its + e_its[i];
            s_merker = s_merker + e_merker[i];
            s_app    = s_app + e_app[i];
            s_cmp    = s_cmp + n_cmp[i];
            s_abz    = s_abz + n_abz[i];
            s_bytes  = s_bytes + ((t_end[i] >= 0) ? j_bytes[i] : 0);
            $fdisplay(fd, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d", i, j_stufe[i], r_its[i], r_merker[i],
                      (t_end[i] < 0) ? -1 : (t_end[i] - t_an[i] + 1), e_byte[i], e_last[i], e_its[i], e_merker[i],
                      e_app[i], n_cmp[i], n_abz[i], pause[i]);
        end
        $fclose(fd);
        ok = (jn == njobs) && (n_fertig == n_ausg_soll) && (s_byte == 0) && (s_last == 0) && (s_its == 0)
             && (s_merker == 0) && (s_app == 0) && (n_prot == 0) && (n_err_ist == n_err_soll) && !busy;
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "NG_TB_SIM %s bloecke=%0d/%0d bytes=%0d bytefehler=%0d lastfehler=%0d durchlauffehler=%0d merkerfehler=%0d abzuege=%0d speicherworte=%0d speicherfehler=%0d protokoll=%0d err=%0d/%0d resets=%0d takte=%0d",
                  ok ? "PASS" : "FAIL", n_fertig, n_ausg_soll, s_bytes, s_byte, s_last, s_its, s_merker, s_abz, s_cmp,
                  s_app, n_prot, n_err_ist, n_err_soll, n_rst, zyk);
        $fclose(fd);
        $display("NG_TB_SIM %s bloecke=%0d/%0d bytefehler=%0d speicherfehler=%0d takte=%0d", ok ? "PASS" : "FAIL",
                 n_fertig, n_ausg_soll, s_byte, s_app, zyk);
        $finish;
    end

    // Taktzähler, Fortschritt (Annahme eines Auftrags, eines Ladewerts oder eines Bytes, Durchlaufende, job_err) und
    // Ende: alle Aufträge erledigt und Kern frei - oder WD_TAKTE Takte ohne Fortschritt (Zeitüberwachung)
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if ((job_valid && job_ready) || (ld_valid && ld_ready) || (out_valid && out_ready) || it_puls || job_err || rstm)
            fortschritt <= zyk;
        if (!rst && ((jn == njobs && !aus_offen && !busy) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end

    // Port a des ROM bleibt unbenutzt
    wire unused_a = &{1'b0, a_kdata, a_tdata};
endmodule

`default_nettype wire
