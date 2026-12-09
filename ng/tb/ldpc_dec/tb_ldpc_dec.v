// tb_ldpc_dec.v - Prüfstand für ng/rtl/ng_ldpc_dec.v (Eingangsstufe, Wiederholungspuffer, Kern) mit
// ng/rtl/ng_ldpc_rom.v (Verilator --binary --timing)
//
// Stimulus und Sollwerte stammen aus dem Festkommamodell ng/sim/ldpc_fest.py: Decoder-Fälle von
// ng/sim/ldpc_vektoren.py (dek_NNN/sSS_soft.hex, sSS_app.hex, sSS_aus.hex unverändert) und gleich aufgebaute Fälle
// von run_ldpc_dec.py; dazu je Sendung sSS_pufv.hex (Pufferinhalt mit Merker "abgedeckt", von run_ldpc_dec.py).
//   +jobs=   Textdatei, je Auftrag eine Zeile mit 20 Feldern:
//              Typ Stufe P rv neu Platz max_it E Ncb N Bytes Durchläufe Merker Maske(hex) Menge(hex) Resetpunkt
//              soft-Datei pufv-Datei app-Datei aus-Datei
//            Typ 0: Sendung, alles wird geprüft. Typ 1: leerer Stufenplatz, erwartet job_err, keine Anforderung, keine
//            Ausgabe. Typ 2: Sendung, die durch einen Reset Resetpunkt Takte nach der Annahme abgebrochen wird
//            (nichts geprüft; danach sind alle Pufferplätze leer).
//            N = Werte im Softwertspeicher (Spalten 0 ... Kbf + r_max); soft: E Werte zu 6 bit (Strom e); pufv: Ncb
//            Werte {abgedeckt, 9 bit Pufferinhalt} (3 Hexstellen); app: (Durchläufe + 1)*N Werte zu 9 bit (Startinhalt,
//            dann nach jedem Durchlauf); aus: Nutzbytes.
//   +njobs=  Zahl der Aufträge       +lat=K  Latenz der Softwert-Antworten: 0 = immer 1 Takt, K > 0 zufällig
//            1 ... K, K < 0 fest -K Takte (Taktprüfung der Grenze SB_OFFEN)
//   +bp=1    zufälliges out_ready     +jgap=1 zufällige Pausen vor Aufträgen (sonst direkt hintereinander)
//   +seed=N  Startwert (eigener Xorshift)   +tabelle=DATEI  Tabellen-ROM vor dem Start neu laden (Umlauf-Lauf)
//   +rpt=    je Auftrag eine Zeile: Nr Typ Stufe Durchläufe Merker Takte Vorlauf Bytefehler Lastfehler
//            Durchlauffehler Merkerfehler Speicherfehler Pufferfehler Zustandsfehler Ladefehler Anforderungsfehler
//            Maskenfehler verglichene_Speicherworte Abzüge verglichene_Pufferworte Pause
//            (Takte = Annahme bis Übernahme des letzten Bytes, beide mitgezählt; Vorlauf = Annahme bis Annahme des
//             Kernauftrags; Pause = letztes Byte des vorigen Blocks bis Annahme)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..."
// Geprüft je Sendung (Typ 0): Anforderungen (Indizes 0 ... E-1 der Reihe nach, keine weiteren, höchstens SB_OFFEN
// offen), Zeilenmaske/Stufe/max_it des Kernauftrags, Laden (Adressen 0 ... N-1 aufsteigend, ld_last beim letzten),
// Startinhalt des Softwertspeichers (alle N Werte) und Inhalt nach jedem Durchlauf, Nutzbytes, out_last, Durchläufe,
// Merker, Pufferinhalt des Platzes nach der Sendung (alle abgedeckten Positionen), Zustand des Platzes (Stufe, Menge,
// Maske, belegt) und das Protokoll (Ausgang steht, solange out_ready = 0; nichts ohne laufenden Auftrag).
`timescale 1ns/1ps
`default_nettype none

module tb_ldpc_dec;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXJOB   = 2048;
    parameter MAXAPP   = 300000;            // (Durchläufe + 1)*N
    parameter WD_TAKTE = 200000;            // Takte ohne Fortschritt bis zum Abbruch
    parameter H        = 8;
    parameter SB_OFFEN = 8;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    // ---------------------------------------------------------------- Auftragsliste
    integer    j_typ    [0:MAXJOB-1];
    integer    j_stufe  [0:MAXJOB-1];
    integer    j_p      [0:MAXJOB-1];
    integer    j_rv     [0:MAXJOB-1];
    integer    j_neu    [0:MAXJOB-1];
    integer    j_platz  [0:MAXJOB-1];
    integer    j_maxit  [0:MAXJOB-1];
    integer    j_e      [0:MAXJOB-1];
    integer    j_ncb    [0:MAXJOB-1];
    integer    j_n      [0:MAXJOB-1];
    integer    j_bytes  [0:MAXJOB-1];
    integer    j_its    [0:MAXJOB-1];
    integer    j_merker [0:MAXJOB-1];
    reg [45:0] j_maske  [0:MAXJOB-1];
    integer    j_rset   [0:MAXJOB-1];
    integer    j_rdel   [0:MAXJOB-1];
    reg [2047:0] j_fsoft [0:MAXJOB-1];
    reg [2047:0] j_fpuf  [0:MAXJOB-1];
    reg [2047:0] j_fapp  [0:MAXJOB-1];
    reg [2047:0] j_faus  [0:MAXJOB-1];

    reg [5:0]  swert [0:8191];              // Softwerte der laufenden Sendung
    reg [9:0]  puf  [0:8191];               // {abgedeckt, Pufferinhalt} nach der Sendung
    reg [8:0]  app  [0:MAXAPP-1];           // Startinhalt und Abzüge des Softwertspeichers
    reg [7:0]  soll [0:1023];               // Nutzbytes

    reg [2047:0] f_jobs, f_rpt, f_sum, f_tab, f_x;
    integer njobs, latmax, bp, jgap, seed, mit_tab;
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
    reg  [1:0]  job_rv;
    reg         job_neu;
    reg  [2:0]  job_platz;
    reg  [4:0]  job_maxit;
    wire        job_err;
    wire        sb_re;
    wire [12:0] sb_idx;
    reg         sb_valid;
    reg  [5:0]  sb_data;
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

    reg         rstm;                       // Reset mitten in einer Sendung (Typ 2)
    ng_ldpc_dec #(.H(H), .SB_OFFEN(SB_OFFEN)) dut (
        .clk(clk), .rst(rst || rstm),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_neu(job_neu),
        .job_platz(job_platz), .job_maxit(job_maxit), .job_err(job_err),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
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
                0:       lies = dut.u_core.g_sp[0].u_app.mem[a];
                1:       lies = dut.u_core.g_sp[1].u_app.mem[a];
                2:       lies = dut.u_core.g_sp[2].u_app.mem[a];
                default: lies = dut.u_core.g_sp[3].u_app.mem[a];
            endcase
        end
    endfunction

    // Wort des Wiederholungspuffers (ng_ldpc_dec_harq, H = 8): Bank Adresse[15:12], Wort Adresse[11:0]
    function [8:0] puf_lies;
        input integer adr;
        integer a;
        begin
            a = adr & 4095;
            case ((adr >> 12) & 15)
                 0:      puf_lies = dut.u_harq.g_bank[0].g_da.mem[a];
                 1:      puf_lies = dut.u_harq.g_bank[1].g_da.mem[a];
                 2:      puf_lies = dut.u_harq.g_bank[2].g_da.mem[a];
                 3:      puf_lies = dut.u_harq.g_bank[3].g_da.mem[a];
                 4:      puf_lies = dut.u_harq.g_bank[4].g_da.mem[a];
                 5:      puf_lies = dut.u_harq.g_bank[5].g_da.mem[a];
                 6:      puf_lies = dut.u_harq.g_bank[6].g_da.mem[a];
                 7:      puf_lies = dut.u_harq.g_bank[7].g_da.mem[a];
                 8:      puf_lies = dut.u_harq.g_bank[8].g_da.mem[a];
                 9:      puf_lies = dut.u_harq.g_bank[9].g_da.mem[a];
                10:      puf_lies = dut.u_harq.g_bank[10].g_da.mem[a];
                11:      puf_lies = dut.u_harq.g_bank[11].g_da.mem[a];
                12:      puf_lies = dut.u_harq.g_bank[12].g_da.mem[a];
                13:      puf_lies = dut.u_harq.g_bank[13].g_da.mem[a];
                14:      puf_lies = dut.u_harq.g_bank[14].g_da.mem[a];
                default: puf_lies = dut.u_harq.g_bank[15].g_da.mem[a];
            endcase
        end
    endfunction

    // ---------------------------------------------------------------- Zähler und Ergebnisse je Auftrag
    integer zyk;
    integer fortschritt;
    integer t_an    [0:MAXJOB-1];
    integer t_kern  [0:MAXJOB-1];
    integer t_end   [0:MAXJOB-1];
    integer pause   [0:MAXJOB-1];
    integer r_its   [0:MAXJOB-1];
    integer r_merker[0:MAXJOB-1];
    integer e_byte  [0:MAXJOB-1];
    integer e_last  [0:MAXJOB-1];
    integer e_its   [0:MAXJOB-1];
    integer e_merker[0:MAXJOB-1];
    integer e_app   [0:MAXJOB-1];
    integer e_puf   [0:MAXJOB-1];
    integer e_zst   [0:MAXJOB-1];
    integer e_ld    [0:MAXJOB-1];
    integer e_sb    [0:MAXJOB-1];
    integer e_mask  [0:MAXJOB-1];
    integer n_cmp   [0:MAXJOB-1];
    integer n_abz   [0:MAXJOB-1];
    integer n_puf   [0:MAXJOB-1];
    integer n_prot;
    integer n_prot_q;                       // Anforderung ohne laufenden Auftrag (Softwert-Quelle)
    integer n_err_ist;
    integer n_err_soll;
    integer n_fertig;
    integer n_ausg_soll;
    integer n_rst;
    integer n_rst_soll;
    integer i;

    // ---------------------------------------------------------------- Aufträge
    integer jn;                             // nächster Auftrag
    integer cur;                            // laufender Auftrag (-1: keiner)
    integer jw;
    reg [31:0] rz_job;
    wire       annahme = job_valid && job_ready && !rstm;
    always @(posedge clk) begin
        if (rst) begin
            job_valid <= 1'b0;
            job_stufe <= 4'd0;
            job_rv    <= 2'd0;
            job_neu   <= 1'b0;
            job_platz <= 3'd0;
            job_maxit <= 5'd0;
            jn        <= 0;
            jw        <= 0;
            cur       <= -1;
        end else begin
            rz_job <= xs(rz_job);
            if (annahme) begin
                job_valid <= 1'b0;
                cur       <= jn;
                if (j_typ[jn] != 1) begin
                    f_x = j_fsoft[jn];
                    $readmemh(f_x, swert);
                end
                if (j_typ[jn] == 0) begin
                    f_x = j_fpuf[jn];
                    $readmemh(f_x, puf);
                    f_x = j_fapp[jn];
                    $readmemh(f_x, app);
                    f_x = j_faus[jn];
                    $readmemh(f_x, soll);
                end
                jn <= jn + 1;
                jw <= (jgap != 0 && rz_job[1:0] == 2'd0) ? {24'd0, rz_job[15:8]} : 0;
            end else if (!job_valid && jn < njobs) begin
                if (jw == 0) begin
                    job_valid <= 1'b1;
                    job_stufe <= j_stufe[jn][3:0];
                    job_rv    <= j_rv[jn][1:0];
                    job_neu   <= j_neu[jn][0];
                    job_platz <= j_platz[jn][2:0];
                    job_maxit <= j_maxit[jn][4:0];
                end else if (!busy) begin   // Pause zählt erst, wenn der Decoder frei ist
                    jw <= jw - 1;
                end
            end
        end
    end

    // ---------------------------------------------------------------- Softwert-Quelle: Antwort nach Latenz, in Reihenfolge
    integer q_idx [0:63];
    integer q_due [0:63];
    integer q_rd, q_wr, q_n, last_due, ri_soll, n_offen, lat, due;
    reg [31:0] rz_lat;
    always @(posedge clk) begin
        if (rst || rstm) begin
            sb_valid <= 1'b0;
            sb_data  <= 6'd0;
            q_rd = 0;
            q_wr = 0;
            q_n = 0;
            last_due = 0;
            n_offen = 0;
            ri_soll = 0;
        end else begin
            rz_lat <= xs(rz_lat);
            if (annahme)
                ri_soll = 0;
            if (sb_valid)
                n_offen = n_offen - 1;      // Antwort in diesem Takt ausgeliefert
            if (sb_re) begin
                if (cur < 0 || annahme) begin
                    n_prot_q <= n_prot_q + 1;
                end else if (j_typ[cur] == 1 || {19'd0, sb_idx} !== ri_soll[31:0] || ri_soll >= j_e[cur]) begin
                    e_sb[cur] <= e_sb[cur] + 1;
                end
                ri_soll = ri_soll + 1;
                n_offen = n_offen + 1;
                if (n_offen > SB_OFFEN && cur >= 0)
                    e_sb[cur] <= e_sb[cur] + 1;
                lat = (latmax == 0) ? 1 : (latmax < 0) ? -latmax : 1 + ({1'b0, rz_lat[30:0]} % latmax);
                due = zyk + lat;
                if (due <= last_due)
                    due = last_due + 1;
                q_idx[q_wr] = {19'd0, sb_idx};
                q_due[q_wr] = due;
                q_wr = (q_wr + 1) % 64;
                q_n = q_n + 1;
                last_due = due;
            end
            if (q_n > 0 && q_due[q_rd] <= zyk + 1) begin
                sb_valid <= 1'b1;
                sb_data  <= swert[q_idx[q_rd]];
                q_rd = (q_rd + 1) % 64;
                q_n = q_n - 1;
            end else begin
                sb_valid <= 1'b0;
                sb_data  <= 6'h2A;           // beliebiger Wert außerhalb gültiger Antworten
            end
        end
    end

    // ---------------------------------------------------------------- Prüfung je Auftrag
    integer ob;                             // nächstes Byte
    integer itz;                            // gezählte Durchläufe
    integer ld_soll;                        // nächste erwartete Ladeadresse
    integer chk_start;                      // Takte bis zum Vergleich des Startinhalts
    integer n, d, fa, fp, np;
    integer t_letzt;
    integer rziel;
    reg     offen_block;
    reg [31:0] rz_out;
    reg        p_valid, p_ready, p_last, p_merker;
    reg [7:0]  p_data;
    reg [4:0]  p_its;
    always @(posedge clk) begin
        if (rst) begin
            out_ready   <= 1'b0;
            p_valid     <= 1'b0;
            p_ready     <= 1'b0;
            ob          <= 0;
            itz         <= 0;
            ld_soll     <= 0;
            chk_start   <= 0;
            t_letzt     <= -1;
            rstm        <= 1'b0;
            rziel       <= 0;
            offen_block <= 1'b0;
        end else if (rstm) begin
            rstm        <= 1'b0;
            p_valid     <= 1'b0;
            offen_block <= 1'b0;
            chk_start   <= 0;
        end else begin
            if (rziel > 1) begin
                rziel <= rziel - 1;
            end else if (rziel == 1) begin
                rziel <= 0;
                rstm  <= 1'b1;
                n_rst <= n_rst + 1;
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

            // job_err beendet einen leeren Auftrag; im selben Takt darf schon der nächste angenommen werden
            if (job_err) begin
                if (cur >= 0 && j_typ[cur] == 1 && offen_block) begin
                    n_err_ist   <= n_err_ist + 1;
                    offen_block <= 1'b0;
                    t_end[cur]  <= zyk;
                end else begin
                    n_prot <= n_prot + 1;
                end
            end

            if (annahme) begin
                if (offen_block && !(job_err && cur >= 0 && j_typ[cur] == 1))
                    n_prot <= n_prot + 1;   // neuer Auftrag vor dem Ende des vorigen
                t_an[jn]    <= zyk;
                pause[jn]   <= (t_letzt < 0) ? -1 : (zyk - t_letzt);
                offen_block <= 1'b1;
                ob          <= 0;
                itz         <= 0;
                ld_soll     <= 0;
                if (j_typ[jn] == 2)
                    rziel <= j_rdel[jn];
            end

            // Auftrag an den Kern
            if (dut.c_job_valid && dut.c_job_ready) begin
                if (cur < 0 || !offen_block || j_typ[cur] == 1) begin
                    n_prot <= n_prot + 1;
                end else begin
                    t_kern[cur] <= zyk;
                    if (j_typ[cur] == 0 && (dut.c_job_maske !== j_maske[cur] || {28'd0, dut.c_job_stufe} !== j_stufe[cur]
                                            || {27'd0, dut.c_job_maxit} !== j_maxit[cur]))
                        e_mask[cur] <= e_mask[cur] + 1;
                end
            end

            // Laden des Kerns
            if (dut.c_ld_valid && dut.c_ld_ready && cur >= 0 && j_typ[cur] == 0) begin
                if ({18'd0, dut.c_ld_addr} !== ld_soll[31:0] || ld_soll >= j_n[cur]
                    || dut.c_ld_last !== (ld_soll == j_n[cur] - 1))
                    e_ld[cur] <= e_ld[cur] + 1;
                ld_soll <= ld_soll + 1;
                if (dut.c_ld_last)
                    chk_start <= 3;
            end
            if (chk_start > 1) begin
                chk_start <= chk_start - 1;
            end else if (chk_start == 1) begin
                chk_start <= 0;
                fa = 0;
                for (n = 0; n < j_n[cur]; n = n + 1) begin
                    if (lies(n, j_p[cur]) !== app[n])
                        fa = fa + 1;
                end
                e_app[cur] <= e_app[cur] + fa;
                n_cmp[cur] <= n_cmp[cur] + j_n[cur];
            end

            // Softwertspeicher nach jedem Durchlauf
            if (it_puls && cur >= 0 && j_typ[cur] == 0) begin
                itz        <= itz + 1;
                n_abz[cur] <= n_abz[cur] + 1;
                if (itz + 1 > j_its[cur]) begin
                    e_its[cur] <= e_its[cur] + 1;
                end else begin
                    fa = 0;
                    for (n = 0; n < j_n[cur]; n = n + 1) begin
                        if (lies(n, j_p[cur]) !== app[(itz + 1) * j_n[cur] + n])
                            fa = fa + 1;
                    end
                    e_app[cur] <= e_app[cur] + fa;
                    n_cmp[cur] <= n_cmp[cur] + j_n[cur];
                end
            end else if (it_puls && (cur < 0 || j_typ[cur] == 1)) begin
                n_prot <= n_prot + 1;
            end

            // Ausgabe
            if (out_valid && out_ready) begin
                if (cur < 0 || !offen_block || j_typ[cur] == 1) begin
                    n_prot <= n_prot + 1;
                end else if (j_typ[cur] == 0) begin
                    if (ob >= j_bytes[cur]) begin
                        n_prot <= n_prot + 1;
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
                                e_its[cur] <= e_its[cur] + 1;
                            // Pufferinhalt aller abgedeckten Positionen des Platzes
                            fp = 0;
                            np = 0;
                            for (d = 0; d < j_ncb[cur]; d = d + 1) begin
                                if (puf[d][9]) begin
                                    np = np + 1;
                                    if (puf_lies(j_platz[cur] * 8192 + d) !== puf[d][8:0])
                                        fp = fp + 1;
                                end
                            end
                            e_puf[cur] <= e_puf[cur] + fp;
                            n_puf[cur] <= n_puf[cur] + np;
                            // Zustand des Platzes
                            if (dut.u_in.zst[j_platz[cur]] !== {j_stufe[cur][3:0], j_rset[cur][3:0], j_maske[cur]}
                                || dut.u_in.belegt[j_platz[cur]] !== 1'b1)
                                e_zst[cur] <= e_zst[cur] + 1;
                            offen_block <= 1'b0;
                            n_fertig    <= n_fertig + 1;
                        end
                    end
                end
            end
        end
    end

    // ---------------------------------------------------------------- Ablauf
    integer s_byte, s_last, s_its, s_merker, s_app, s_puf, s_zst, s_ld, s_sb, s_mask, s_cmp, s_abz, s_npuf, s_bytes;
    reg     ok;
    reg     ende;
    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs = 0;
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt  = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum  = 0;
        if (!$value$plusargs("njobs=%d", njobs))   njobs  = 0;
        if (!$value$plusargs("lat=%d", latmax))    latmax = 0;
        if (!$value$plusargs("bp=%d", bp))         bp     = 0;
        if (!$value$plusargs("jgap=%d", jgap))     jgap   = 0;
        if (!$value$plusargs("seed=%d", seed))     seed   = 1;
        mit_tab = $value$plusargs("tabelle=%s", f_tab);
        n_err_soll = 0;
        n_ausg_soll = 0;
        n_rst_soll = 0;
        fd = $fopen(f_jobs, "r");
        for (i = 0; i < njobs; i = i + 1) begin
            rc = $fscanf(fd, "%d %d %d %d %d %d %d %d %d %d %d %d %d %h %h %d %s %s %s %s", j_typ[i], j_stufe[i], j_p[i],
                         j_rv[i], j_neu[i], j_platz[i], j_maxit[i], j_e[i], j_ncb[i], j_n[i], j_bytes[i], j_its[i],
                         j_merker[i], j_maske[i], j_rset[i], j_rdel[i], j_fsoft[i], j_fpuf[i], j_fapp[i], j_faus[i]);
            if (rc != 20) begin
                $display("NG_TB_SIM FAIL Auftragsliste Zeile %0d: %0d Felder", i, rc);
                $finish;
            end
            t_an[i] = -1; t_kern[i] = -1; t_end[i] = -1; pause[i] = -1; r_its[i] = -1; r_merker[i] = -1;
            e_byte[i] = 0; e_last[i] = 0; e_its[i] = 0; e_merker[i] = 0; e_app[i] = 0; e_puf[i] = 0; e_zst[i] = 0;
            e_ld[i] = 0; e_sb[i] = 0; e_mask[i] = 0; n_cmp[i] = 0; n_abz[i] = 0; n_puf[i] = 0;
            if (j_typ[i] == 1)
                n_err_soll = n_err_soll + 1;
            else if (j_typ[i] == 0)
                n_ausg_soll = n_ausg_soll + 1;
            else
                n_rst_soll = n_rst_soll + 1;
        end
        $fclose(fd);
        rz_job = 32'h9e3779b9 ^ seed;
        rz_lat = 32'h7f4a7c15 ^ (seed * 3 + 1);
        rz_out = 32'h85ebca6b ^ (seed * 5 + 2);
        n_prot = 0; n_prot_q = 0; n_err_ist = 0; n_fertig = 0; n_rst = 0;
        zyk = 0; fortschritt = 0;
        ende = 1'b0;
        rst = 1'b1;
        #1;
        if (mit_tab != 0)
            $readmemh(f_tab, u_rom.tmem);   // nach dem $readmemh des ROM selbst
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (20) @(posedge clk);
        s_byte = 0; s_last = 0; s_its = 0; s_merker = 0; s_app = 0; s_puf = 0; s_zst = 0; s_ld = 0; s_sb = 0;
        s_mask = 0; s_cmp = 0; s_abz = 0; s_npuf = 0; s_bytes = 0;
        fd = $fopen(f_rpt, "w");
        for (i = 0; i < njobs; i = i + 1) begin
            if (j_typ[i] == 0) begin
                s_byte   = s_byte + e_byte[i];
                s_last   = s_last + e_last[i];
                s_its    = s_its + e_its[i];
                s_merker = s_merker + e_merker[i];
                s_app    = s_app + e_app[i];
                s_puf    = s_puf + e_puf[i];
                s_zst    = s_zst + e_zst[i];
                s_ld     = s_ld + e_ld[i];
                s_mask   = s_mask + e_mask[i];
                s_cmp    = s_cmp + n_cmp[i];
                s_abz    = s_abz + n_abz[i];
                s_npuf   = s_npuf + n_puf[i];
                s_bytes  = s_bytes + ((t_end[i] >= 0) ? j_bytes[i] : 0);
            end
            s_sb = s_sb + e_sb[i];
            $fdisplay(fd, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d", i, j_typ[i],
                      j_stufe[i], r_its[i], r_merker[i], (t_end[i] < 0 || t_an[i] < 0) ? -1 : (t_end[i] - t_an[i] + 1),
                      (t_kern[i] < 0 || t_an[i] < 0) ? -1 : (t_kern[i] - t_an[i]), e_byte[i], e_last[i], e_its[i],
                      e_merker[i], e_app[i], e_puf[i], e_zst[i], e_ld[i], e_sb[i], e_mask[i], n_cmp[i], n_abz[i],
                      n_puf[i], pause[i]);
        end
        $fclose(fd);
        ok = (jn == njobs) && (n_fertig == n_ausg_soll) && (s_byte == 0) && (s_last == 0) && (s_its == 0)
             && (s_merker == 0) && (s_app == 0) && (s_puf == 0) && (s_zst == 0) && (s_ld == 0) && (s_sb == 0)
             && (s_mask == 0) && (n_prot == 0) && (n_prot_q == 0) && (n_err_ist == n_err_soll) && (n_rst == n_rst_soll) && !busy;
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "NG_TB_SIM %s auftraege=%0d/%0d bytes=%0d bytefehler=%0d lastfehler=%0d durchlauffehler=%0d merkerfehler=%0d abzuege=%0d speicherworte=%0d speicherfehler=%0d pufferworte=%0d pufferfehler=%0d zustandsfehler=%0d ladefehler=%0d anforderungsfehler=%0d maskenfehler=%0d protokoll=%0d err=%0d/%0d resets=%0d/%0d takte=%0d",
                  ok ? "PASS" : "FAIL", n_fertig, n_ausg_soll, s_bytes, s_byte, s_last, s_its, s_merker, s_abz, s_cmp,
                  s_app, s_npuf, s_puf, s_zst, s_ld, s_sb, s_mask, n_prot + n_prot_q, n_err_ist, n_err_soll, n_rst, n_rst_soll, zyk);
        $fclose(fd);
        $display("NG_TB_SIM %s auftraege=%0d/%0d bytefehler=%0d speicherfehler=%0d pufferfehler=%0d takte=%0d",
                 ok ? "PASS" : "FAIL", n_fertig, n_ausg_soll, s_byte, s_app, s_puf, zyk);
        $finish;
    end

    // Taktzähler, Fortschritt und Ende (alle Aufträge erledigt und Decoder frei - oder Zeitüberwachung)
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if (annahme || sb_re || sb_valid || (out_valid && out_ready) || it_puls || job_err || rstm
            || (dut.c_ld_valid && dut.c_ld_ready))
            fortschritt <= zyk;
        if (!rst && ((jn == njobs && !offen_block && !busy && !job_valid) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end

    // Port a des ROM bleibt unbenutzt
    wire unused_a = &{1'b0, a_kdata, a_tdata};
endmodule

`default_nettype wire
