// tb_tbv.v - Prüfstand für ng/rtl/ng_tbv.v (T3-Dekoder, Arbeitspaket C3.6, Lauf in C3.12). Verilator --binary --timing
//
// Aufbau
//   Auftraggeber (an Stelle von ng_sw_rx, C3-Naht §5.1): stellt je Fall einen Auftrag tv_job_k = K, beantwortet jede
//   Softbit-Anforderung (Strom i, Kodebit k) aus der Antworttafel des Falls (run_tbv.py: Antwort = soft[TBV_PERM[i·K + k]]
//   des Vektorsatzes bzw. des Zusatzfalls) in Anforderungsreihenfolge nach L Takten (+modus=1: L = 1, 3: L = 3, 0: L
//   zufällig 1 … 3, Reihenfolge gewahrt), nimmt die Blockbits ohne Gegendruck an.
//   Folge (Flag 0): tv_job_valid des Falls steht schon ab dem Takt nach der Annahme des vorigen Auftrags; angenommen werden
//   darf er erst im Takt nach dessen tv_out_last („Rückstau“: tv_job_ready bleibt während des Auftrags 0).
//   Abbruch (Flag 1): rst einen Takt lang mitten im Auftrag – Takt Annahme + Wort 2 (Flag 2 = 0) bzw. der Takt nach der
//   ersten Anforderung von Strom 0 ab Annahme + Wort 2 (Flag 2 = 1: im Rücksetztakt stellt der Prüfling noch eine
//   Anforderung). Danach steht derselbe Fall sofort wieder an (Versuch 1). Antworten auf Anforderungen des
//   abgebrochenen Versuchs kommen weiter (ng_sw_rx antwortet ohne Reset), aber VERFÄLSCHT (Daten ^ 5'h1F): nimmt der
//   Prüfling eine davon an, wird der Folgeversuch falsch.
// Dateien (run_tbv.py schreibt sie): eine Hexzahl je Zeile.
//   +faelle=  je Fall FW = 16 Worte zu 64 bit: 0 K, 1 Flags (Bit 0 Folge, Bit 1 Abbruch, Bit 2 Abbruch am
//             Anforderungstakt), 2 Abbruchtakt (Takte nach der Annahme), 3 Pause vor dem Auftrag (Takte nach dem
//             tv_out_last des vorigen; ohne Folge), 4 … 11 Schnappschuss-Schritte (Pfadmetriken), 12 Fallnummer, 13 … 15 0
//   +antw=    je Fall 192 Worte zu 5 bit: Wort 64·i + k = {z, m} für Strom i, Kodebit k
//   +nf= +modus=0|1|3 +seed=N +aus=Mitschrift +sum=Summenzeile +maxtakte=N
// Mitschrift (+aus=), je Zeile; f Fall, v Versuch, Takte = Taktzähler des Takts, in dem der Wert anliegt; Hex ohne 0x:
//   JOB f v takt | END f v takt dauer | ABB f takt (Rücksetztakt) | BM f v t g l0 l1 l2 l3 r0 r1 r2 r3 (Stufe 1, nur
//   t < K) | PM f v t g p0 … p7 (Stufe 2, nur Schnappschuss-Schritte; p_i = neue PM von Zustand 8g + i) | D f v adr wort
//   (Schreibport der Entscheidungen) | TS f v t s (Rückverfolgung: Zustand s_t im Takt, in dem Schritt t verbraucht
//   wird) | OUT f v idx bit last takt | BEST f v s pm | PROT f text | WD f
// Summenzeile: NG_TB_SIM PASS|FAIL faelle=… jobs=… abb=… prot=… wd=… takte=…
// Prüft selbst (PROT): tv_job_ready nie zugleich mit tv_busy oder während eines Auftrags; tv_busy vom Takt nach der
//   Annahme bis tv_out_last, danach 0; Anforderungen nur im Auftrag, Folge (Strom 0, 1, 2 je Schritt t, k = t mod K, 3T
//   Stück), höchstens 8 offen; tv_out_* nur im Auftrag, K Pulse, idx = (t0 + K − 1) mod K absteigend modulo K, last
//   genau am K-ten; Folgeauftrag genau im Takt nach tv_out_last angenommen. Die Werte vergleicht run_tbv.py.
`timescale 1ns/1ps
`default_nettype none

module tb_tbv;
    parameter integer MAXF     = 128;
    parameter integer FW       = 16;
    parameter integer WD_TAKTE = 4000;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0]   fall [0:MAXF*FW-1];
    reg [4:0]    antw [0:MAXF*192-1];
    reg [1023:0] f_faelle, f_antw, f_aus, f_sum;
    integer      nf, modus, seed, maxtakte, fd;
    integer      cyc;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    // ================================================================== Prüfling
    reg        job_valid;
    reg  [6:0] job_k;
    wire       job_ready;
    wire       sb_re;
    wire [1:0] sb_strom;
    wire [5:0] sb_k;
    reg        sb_valid;
    reg  [4:0] sb_data;
    wire       out_valid;
    wire [5:0] out_idx;
    wire       out_bit;
    wire       out_last;
    wire       busy;

    ng_tbv u_dut (
        .clk(clk), .rst(rst),
        .tv_job_valid(job_valid), .tv_job_ready(job_ready), .tv_job_k(job_k),
        .tv_sb_re(sb_re), .tv_sb_strom(sb_strom), .tv_sb_k(sb_k), .tv_sb_valid(sb_valid), .tv_sb_data(sb_data),
        .tv_out_valid(out_valid), .tv_out_idx(out_idx), .tv_out_bit(out_bit), .tv_out_last(out_last), .tv_busy(busy)
    );

    // ================================================================== Ablauf
    // Antwort-FIFO (Fälligkeit, Daten, Serie der Anforderung)
    integer q_due [0:15];
    reg [4:0] q_dat [0:15];
    integer q_ser [0:15];
    integer q_kopf, q_n, q_letzt;
    // Zustand des Treibers
    integer nxt, wart, pr, pr_f, pr_v, pr_folge;
    integer akt, af, av, ser, t_acc, ka, ta, t0a, rq_n, out_n, exp_idx, flg;
    integer abb_offen, abb_frei, t_end, nfertig, njobs, nabb, nprot, nwd, rst_cur, ende_takt;
    integer L, ii, offen;
    reg [31:0] zz;
    reg        rdy_s, vld_s, busy_s, sbre_s, outv_s, outl_s, outb_s;
    reg [1:0]  sbs_s;
    reg [5:0]  sbk_s, outi_s;

    function integer fw;                    // Wort w des Falls f
        input integer f;
        input integer w;
        begin
            fw = fall[f*FW + w][31:0];
        end
    endfunction
    function integer schnapp;               // Schritt t ist Schnappschuss des Falls f
        input integer f;
        input integer t;
        integer w;
        begin
            schnapp = 0;
            for (w = 4; w < 12; w = w + 1)
                if (fw(f, w) == t)
                    schnapp = 1;
        end
    endfunction

    initial begin
        if (!$value$plusargs("faelle=%s", f_faelle)) $fatal(1, "faelle= fehlt");
        if (!$value$plusargs("antw=%s", f_antw)) $fatal(1, "antw= fehlt");
        if (!$value$plusargs("aus=%s", f_aus)) $fatal(1, "aus= fehlt");
        if (!$value$plusargs("sum=%s", f_sum)) $fatal(1, "sum= fehlt");
        if (!$value$plusargs("nf=%d", nf)) nf = 0;
        if (!$value$plusargs("modus=%d", modus)) modus = 1;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if (!$value$plusargs("maxtakte=%d", maxtakte)) maxtakte = 1000000;
        $readmemh(f_faelle, fall);
        $readmemh(f_antw, antw);
        fd = $fopen(f_aus, "w");
        zz        = (seed == 0) ? 32'd1 : seed;
        rst       = 1'b1;
        job_valid = 1'b0;
        job_k     = 7'd0;
        sb_valid  = 1'b0;
        sb_data   = 5'd0;
        cyc       = 0;
        q_kopf = 0; q_n = 0; q_letzt = -10;
        nxt = 0; wart = 0; pr = 0; pr_f = 0; pr_v = 0; pr_folge = 0;
        akt = 0; af = 0; av = 0; ser = 0; t_acc = 0; ka = 1; ta = 0; t0a = 0; rq_n = 0; out_n = 0; exp_idx = 0; flg = 0;
        abb_offen = 0; abb_frei = 0; t_end = -10; nfertig = 0; njobs = 0; nabb = 0; nprot = 0; nwd = 0;
        rst_cur = 1; ende_takt = -1;
    end

    task prot;
        input [8*96-1:0] text;
        begin
            nprot = nprot + 1;
            $fwrite(fd, "PROT %0d %0s\n", af, text);
        end
    endtask

    always @(posedge clk) begin : treiber
        integer c;
        c   = cyc;                          // Takt, der eben endet (Werte der Ausgänge gelten für ihn)
        cyc = cyc + 1;
        rdy_s  = job_ready; vld_s = job_valid; busy_s = busy;
        sbre_s = sb_re; sbs_s = sb_strom; sbk_s = sb_k;
        outv_s = out_valid; outi_s = out_idx; outb_s = out_bit; outl_s = out_last;
        rst_cur = rst;                      // rst im Takt c (Rücksetztakt: Anforderung und Ausgang dürfen noch kommen)

        if (c == 8)
            rst <= 1'b0;
        if (c >= 8) begin
            // ---- Ende eines Rücksetzens (Abbruch, Wachhund): der Rücksetztakt war c
            if (abb_frei) begin
                rst <= 1'b0;
                abb_frei = 0;
            end
            // ---- Beobachtung der Zwischenwerte (Versuch der letzten Annahme)
            if (u_dut.v1_r && (u_dut.ts1_r < ka))
                $fwrite(fd, "BM %0d %0d %0d %0d %x %x %x %x %x %x %x %x\n", af, av, u_dut.ts1_r, u_dut.g1_r,
                        u_dut.bml_w[5:0], u_dut.bml_w[11:6], u_dut.bml_w[17:12], u_dut.bml_w[23:18],
                        u_dut.bmg_w[5:0], u_dut.bmg_w[11:6], u_dut.bmg_w[17:12], u_dut.bmg_w[23:18]);
            if (u_dut.v2_r && schnapp(af, u_dut.ts2_r))
                $fwrite(fd, "PM %0d %0d %0d %0d %x %x %x %x %x %x %x %x\n", af, av, u_dut.ts2_r, u_dut.g2_r,
                        u_dut.nv_w[8:0], u_dut.nv_w[17:9], u_dut.nv_w[26:18], u_dut.nv_w[35:27],
                        u_dut.nv_w[44:36], u_dut.nv_w[53:45], u_dut.nv_w[62:54], u_dut.nv_w[71:63]);
            if (u_dut.dwe)
                $fwrite(fd, "D %0d %0d %x %x\n", af, av, u_dut.dwa, u_dut.dwd);
            if (u_dut.q2v_r)
                $fwrite(fd, "TS %0d %0d %0d %0d\n", af, av, u_dut.ct_r, u_dut.tbs_r);

            // ---- Protokoll
            if (rdy_s && busy_s) prot("tv_job_ready zugleich mit tv_busy");
            if (rdy_s && akt) prot("tv_job_ready während eines Auftrags");
            if (akt && (c > t_acc) && !busy_s) prot("tv_busy fehlt im Auftrag");
            if ((c == t_end + 1) && busy_s && !(vld_s && rdy_s)) prot("tv_busy nach tv_out_last");

            // ---- Annahme
            if (vld_s && rdy_s) begin
                if (akt) prot("Annahme während eines Auftrags");
                if (pr_folge && (c != t_end + 1)) prot("Folgeauftrag nicht im Takt nach tv_out_last angenommen");
                akt = 1; af = pr_f; av = pr_v; ser = ser + 1; t_acc = c; njobs = njobs + 1;
                ka = fw(af, 0); ta = 4 * ka; t0a = (3 * ka) / 2; flg = fw(af, 1);
                rq_n = 0; out_n = 0; exp_idx = (t0a + ka - 1) % ka;
                abb_offen = ((flg & 2) != 0) && (av == 0);
                $fwrite(fd, "JOB %0d %0d %0d\n", af, av, c);
                pr = 0; pr_folge = 0;
                if ((nxt < nf) && ((fw(nxt, 1) & 1) != 0) && !abb_offen) begin
                    pr = 1; pr_f = nxt; pr_v = 0; pr_folge = 1; nxt = nxt + 1;
                end
            end

            // ---- Anforderungen
            if (sbre_s) begin
                if (!akt && !rst_cur) prot("Anforderung ohne Auftrag");
                if (akt) begin
                    if (rq_n >= 3 * ta) prot("mehr als 3T Anforderungen");
                    else if ((sbs_s != (rq_n % 3)) || (sbk_s != ((rq_n / 3) % ka))) prot("Anforderungsfolge (Strom, k)");
                    rq_n = rq_n + 1;
                end
                offen = q_n + 1;
                if (offen > 8) prot("mehr als 8 Anforderungen offen");
                L = (modus == 1) ? 1 : ((modus == 3) ? 3 : 1);
                if (modus == 0) begin
                    zz = xs(zz);
                    L  = 1 + (zz % 3);
                end
                if (c + L <= q_letzt) L = q_letzt + 1 - c;
                if (L > 3) prot("Prüfstand: Antwortlatenz über 3");
                ii = (q_kopf + q_n) % 16;
                q_due[ii] = c + L;
                q_dat[ii] = antw[af*192 + sbs_s*64 + sbk_s];
                q_ser[ii] = ser;
                q_n = q_n + 1;
                q_letzt = c + L;
            end

            // ---- Blockbits
            if (outv_s) begin
                $fwrite(fd, "OUT %0d %0d %0d %0d %0d %0d\n", af, av, outi_s, outb_s, outl_s, c);
                if (!akt && !rst_cur) prot("tv_out_valid ohne Auftrag");
                if (akt) begin
                    if (out_n >= ka) prot("mehr als K Blockbits");
                    if (outi_s != exp_idx) prot("tv_out_idx außer der Reihe");
                    if (outl_s != (out_n == ka - 1)) prot("tv_out_last nicht am K-ten Bit");
                    out_n = out_n + 1;
                    exp_idx = (exp_idx == 0) ? ka - 1 : exp_idx - 1;
                end
            end else if (outl_s) begin
                prot("tv_out_last ohne tv_out_valid");
            end
            if (akt && outv_s && outl_s) begin
                if (out_n != ka) prot("Zahl der Blockbits ungleich K");
                $fwrite(fd, "BEST %0d %0d %0d %x\n", af, av, u_dut.bss_r, u_dut.bsv_r);
                $fwrite(fd, "END %0d %0d %0d %0d\n", af, av, c, c - t_acc);
                akt = 0; t_end = c; nfertig = nfertig + 1; abb_offen = 0;
                if (!pr) wart = (nxt < nf) ? fw(nxt, 3) : 0;
            end

            // ---- Wachhund
            if (akt && (c - t_acc > WD_TAKTE)) begin
                $fwrite(fd, "WD %0d\n", af);
                nwd = nwd + 1; akt = 0; abb_offen = 0; ser = ser + 1;
                rst <= 1'b1;
                abb_frei = 1;
                pr = 0; pr_folge = 0;
                wart = 0;
            end

            // ---- Abbruch
            if (akt && abb_offen &&
                         ((((flg & 4) == 0) && (c - t_acc == fw(af, 2))) ||
                          (((flg & 4) != 0) && (c - t_acc >= fw(af, 2)) && sbre_s && (sbs_s == 2'd0)))) begin
                rst <= 1'b1;                        // Takt c + 1 ist der Rücksetztakt
                $fwrite(fd, "ABB %0d %0d\n", af, c + 1);
                nabb = nabb + 1; akt = 0; abb_offen = 0; ser = ser + 1; abb_frei = 1;
                pr = 1; pr_f = af; pr_v = 1; pr_folge = 0;
            end

            // ---- Auftrag anlegen
            if (!pr && !akt && !abb_frei && (nxt < nf)) begin
                if (wart > 0) begin
                    wart = wart - 1;
                end else begin
                    pr = 1; pr_f = nxt; pr_v = 0; pr_folge = 0; nxt = nxt + 1;
                end
            end
            job_valid <= (pr != 0) && !abb_frei;
            job_k     <= fw(pr_f, 0);

            // ---- Antwort für den kommenden Takt
            if ((q_n > 0) && (q_due[q_kopf] == cyc)) begin
                sb_valid <= 1'b1;
                sb_data  <= (q_ser[q_kopf] == ser) ? q_dat[q_kopf] : (q_dat[q_kopf] ^ 5'h1F);
                q_kopf = (q_kopf + 1) % 16;
                q_n = q_n - 1;
            end else begin
                sb_valid <= 1'b0;
            end

            // ---- Ende
            if ((nxt >= nf) && !akt && !pr && !abb_frei && (ende_takt < 0))
                ende_takt = c + 20;
            if (((ende_takt >= 0) && (c >= ende_takt)) || (c > maxtakte)) begin
                if (c > maxtakte) begin
                    nprot = nprot + 1;
                    $fwrite(fd, "PROT %0d Zeitgrenze maxtakte\n", af);
                end
                $fclose(fd);
                fd = $fopen(f_sum, "w");
                $fwrite(fd, "NG_TB_SIM %0s faelle=%0d jobs=%0d abb=%0d prot=%0d wd=%0d takte=%0d\n",
                        ((nprot == 0) && (nwd == 0) && (nfertig == nf)) ? "PASS" : "FAIL", nfertig, njobs, nabb,
                        nprot, nwd, c);
                $fclose(fd);
                $finish;
            end
        end
    end
endmodule

`default_nettype wire
