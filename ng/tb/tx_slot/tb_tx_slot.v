// tb_tx_slot.v - Pruefstand fuer ng/rtl/ng_tx_slot.v (ng_mapper, ng_cellmap, ng_ofdm_tx, ng_txlp, hnap_fft64)
//                (Verilator --binary --timing)
//
// Stimulus und Sollwerte schreibt run_tx_slot.py nach build/<lauf>/ (Modell ng/sim/schlitz_fest.py ueber
// ng/sim/schlitz_vektoren.py, Kodierer ng/sim/ldpc_fest.py). Plusargs:
//   +jobs=   je Schlitz 8 Worte (8 Hexstellen): Stufe, Qm, E, Startperiode P, Bit-Versatz, Byte-Versatz, Bytes, 0
//            (das Referenzsymbol des Schlitzes beginnt mit dem sym_start der Periode P; der Pruefstand legt den
//             Schlitzauftrag im Takt nach dem sym_start der Periode P - 2 an)
//   +bits=   Sollbits {last, bit} je Zeile (1 Stelle), alle Schlitze nacheinander in Sendereihenfolge f
//   +bytes=  Nutzbytes je Zeile (2 Stellen), nur fuer +src=1
//   +cells=  Sollzellen {I20, Q20} (10 Stellen) in Zellreihenfolge;  +x= IFFT-Eingang {Re20, Im20} je Symbol und Platz
//   +roh=    IFFT-Ausgang {Re27, Im27} (14 Stellen) je Symbol und Platz
//   +vor=    Ausgang ng_ofdm_tx {first, sat, I16, Q16} (9 Stellen) je tb_stb ab dem ersten nach rst
//   +nach=   Ausgang ng_tx_slot (nach G33) im selben Format je tb_stb
//   +d2m=    Ausgang hnap_rate_tx {sat, I16, Q16} je d2m_stb (nur +rate=1)
//   +nslot= +nbits= +nbytes= +ncells= +nx= +nvor= +nnach= +nd2m=   Anzahlen
//   +cps=N   Takte je Abtastwert (128 = CPS_MIN); 0 = 390/391 im Wechsel (100 MHz)
//   +gap=1   zufaellige Luecken am Biteingang (Dateiquelle) bzw. am Byteeingang des Kodierers (+src=1)
//   +src=1   Bits aus ng_ldpc_enc (mit ng_ldpc_rom) statt aus der Datei; die Bits werden trotzdem gegen +bits=
//            geprueft (Kodierer gegen ldpc_fest)
//   +win= +lp=  Schalter win_en, lp_en
//   +rate=1  hnap_rate_tx (fpga/rtl, unveraendert) am Ausgang, Vergleich mit +d2m= und err_ovr
//   +seed=N  Startwert der Zufallsfolgen (Xorshift)
//   +rpt=    Zeitbericht: je Symbol-Auftrag "J nr typ stufe takte" und "R reserve", je Mapper-Auftrag
//            "M nr stufe takte warte", je Schlitz mit +src=1 "K nr stufe vorlauf" (Kodierer-Vorlauf in Takten)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..." (map_qmX = Mapper sym_start -> sym_done ohne Wartetakte am
//            Biteingang, kleinster..groesster Wert; -1 = kein solches Datensymbol im Lauf)
// Zeitbasis: tb_stb alle cps Takte (ein Takt breit), sym_start mit jedem 68. tb_stb ab dem ersten (Periode q =
// Abtastwert / 68). Vergleiche Bit fuer Bit an: Zellen (ng_mapper), IFFT-Eingang (jeder Platz genau einmal je Symbol),
// IFFT-Ausgang, Abtastwerte vor G33 (je pre_stb), nach G33 (je tx_stb), Ratenwandler (je d2m_stb), Bitstrom am
// Eingang (je Uebernahme). Fehlerpulse err_vec und job_err muessen 0 bleiben.
`timescale 1ns/1ps
`default_nettype none

module tb_tx_slot;
    parameter TW_FILE       = "twiddle64_tx_s20p18.hex";
    parameter MAP_FILE      = "schlitz_map.hex";
    parameter REF_FILE      = "schlitz_ref.hex";
    parameter PILOT_FILE    = "schlitz_pilot.hex";
    parameter G33_FILE      = "schlitz_g33.hex";
    parameter PEGEL_FILE    = "schlitz_pegel.hex";     // C4.9
    parameter FIR_FILE      = "fir129.hex";
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter MAXSLOT  = 64;
    parameter MAXBIT   = 262144;
    parameter MAXBYTE  = 32768;
    parameter MAXCELL  = 40960;
    parameter MAXX     = 65536;
    parameter MAXS     = 262144;
    parameter MAXD     = 2097152;
    parameter WD_TAKTE = 3000000;           // Takte ohne Fortschritt bis zum Abbruch

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [31:0] jobs  [0:8*MAXSLOT-1];
    reg [1:0]  bits  [0:MAXBIT-1];
    reg [7:0]  bytes [0:MAXBYTE-1];
    reg [39:0] cells [0:MAXCELL-1];
    reg [39:0] xe    [0:MAXX-1];
    reg [55:0] rohe  [0:MAXX-1];
    reg [33:0] vore  [0:MAXS-1];
    reg [33:0] nache [0:MAXS-1];
    reg [32:0] d2me  [0:MAXD-1];

    reg [1023:0] f_jobs, f_bits, f_bytes, f_cells, f_x, f_roh, f_vor, f_nach, f_d2m, f_rpt, f_sum;
    integer nslot, nbits, nbytes, ncells, nx, nvor, nnach, nd2m;
    integer cps, gap, src, win, lp, rate, seed;
    integer pegel_a;                                     // C4.9: +pegel= (Dämpfung an ng_txlp, Vorgabe 0)
    integer fd;
    integer i;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    // ---------------------------------------------------------------- Zeitbasis
    reg        tb_stb;
    reg        sym_start;
    integer    cps_cnt;
    reg        alt;
    integer    s_cnt;                       // naechster Abtastwert
    integer    q_now;                       // Periode des letzten tb_stb
    integer    zyk;
    always @(posedge clk) begin
        if (rst) begin
            tb_stb    <= 1'b0;
            sym_start <= 1'b0;
            cps_cnt   <= 20;
            alt       <= 1'b0;
            s_cnt     <= 0;
            q_now     <= 0;
        end else begin
            tb_stb    <= 1'b0;
            sym_start <= 1'b0;
            if (cps_cnt == 0) begin
                tb_stb    <= 1'b1;
                sym_start <= (s_cnt % 68 == 0);
                q_now     <= s_cnt / 68;
                s_cnt     <= s_cnt + 1;
                cps_cnt   <= ((cps != 0) ? cps : (alt ? 391 : 390)) - 1;
                alt       <= ~alt;
            end else begin
                cps_cnt <= cps_cnt - 1;
            end
        end
    end

    // ---------------------------------------------------------------- DUT
    reg         job_valid;
    wire        job_ready;
    reg  [3:0]  job_stufe;
    wire        job_err;
    wire        slot_go;
    wire        d_in_valid;
    wire        d_in_ready;
    wire        d_in_bit;
    wire        d_in_last;
    wire        tx_stb;
    wire signed [15:0] tx_i;
    wire signed [15:0] tx_q;
    wire        tx_sat;
    wire        tx_first;
    wire        pre_stb;
    wire signed [15:0] pre_i;
    wire signed [15:0] pre_q;
    wire        pre_sat;
    wire        pre_first;
    wire        busy;
    wire [6:0]  err_vec;

    ng_tx_slot #(.TW_FILE(TW_FILE), .MAP_FILE(MAP_FILE), .REF_FILE(REF_FILE), .PILOT_FILE(PILOT_FILE),
                 .G33_FILE(G33_FILE), .PEGEL_FILE(PEGEL_FILE)) dut (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(sym_start), .win_en(win[0]), .lp_en(lp[0]), .pegel(pegel_a[6:0]),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_err(job_err), .slot_go(slot_go),
        .in_valid(d_in_valid), .in_ready(d_in_ready), .in_bit(d_in_bit), .in_last(d_in_last),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_first(tx_first),
        .pre_stb(pre_stb), .pre_i(pre_i), .pre_q(pre_q), .pre_sat(pre_sat), .pre_first(pre_first),
        .busy(busy), .err_vec(err_vec)
    );

    // ---------------------------------------------------------------- Ratenwandler (Bestand, unveraendert)
    wire               d2m_stb;
    wire signed [15:0] d2m_i;
    wire signed [15:0] d2m_q;
    wire               d2m_sat;
    wire               r_busy;
    wire               r_ovr;
    hnap_rate_tx #(.ROM_FILE(FIR_FILE)) u_rate (
        .clk(clk), .rst(rst), .shift(5'd14), .smp_stb(tx_stb & (rate != 0)), .tx_i(tx_i), .tx_q(tx_q),
        .d2m_stb(d2m_stb), .d2m_i(d2m_i), .d2m_q(d2m_q), .sat(d2m_sat), .busy(r_busy), .err_ovr(r_ovr)
    );

    // ---------------------------------------------------------------- Kodierer (nur +src=1)
    reg         e_job_valid;
    wire        e_job_ready;
    reg  [3:0]  e_job_stufe;
    wire        e_job_err;
    reg         e_in_valid;
    wire        e_in_ready;
    reg  [7:0]  e_in_data;
    wire        e_out_valid;
    wire        e_out_bit;
    wire        e_out_last;
    wire        e_busy;
    wire        rom_ten;
    wire [9:0]  rom_taddr;
    wire [17:0] rom_tdata;
    wire        rom_ken;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_kdata;
    wire [17:0] pb_kdata_nc;
    wire [17:0] pb_tdata_nc;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(rom_ken), .a_kaddr(rom_kaddr), .a_kdata(rom_kdata),
        .a_ten(rom_ten), .a_taddr(rom_taddr), .a_tdata(rom_tdata),
        .b_ken(1'b0), .b_kaddr(12'd0), .b_kdata(pb_kdata_nc),
        .b_ten(1'b0), .b_taddr(10'd0), .b_tdata(pb_tdata_nc)
    );

    ng_ldpc_enc u_enc (
        .clk(clk), .rst(rst),
        .job_valid(e_job_valid), .job_ready(e_job_ready), .job_stufe(e_job_stufe), .job_rv(2'd0), .job_err(e_job_err),
        .in_valid(e_in_valid), .in_ready(e_in_ready), .in_data(e_in_data),
        .out_valid(e_out_valid), .out_bit(e_out_bit), .out_last(e_out_last), .out_ready(d_in_ready & (src != 0)),
        .busy(e_busy),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    // ---------------------------------------------------------------- Bitquelle Datei
    reg        f_valid;
    reg        f_bit;
    reg        f_last;
    integer    bi;
    reg [31:0] rz_in;
    assign d_in_valid = (src != 0) ? e_out_valid : f_valid;
    assign d_in_bit   = (src != 0) ? e_out_bit   : f_bit;
    assign d_in_last  = (src != 0) ? e_out_last  : f_last;

    always @(posedge clk) begin
        if (rst) begin
            f_valid <= 1'b0;
            f_bit   <= 1'b0;
            f_last  <= 1'b0;
            bi      <= 0;
        end else begin
            rz_in <= xs(rz_in);
            if (src == 0 && (!f_valid || d_in_ready)) begin
                if (bi < nbits && (gap == 0 || rz_in[1:0] != 2'd0)) begin
                    f_valid <= 1'b1;
                    f_bit   <= bits[bi][0];
                    f_last  <= bits[bi][1];
                    bi      <= bi + 1;
                end else begin
                    f_valid <= 1'b0;
                end
            end
        end
    end

    // ---------------------------------------------------------------- Kodierer-Auftraege und Bytes
    integer    ej;
    integer    ebi;
    reg [31:0] rz_by;
    always @(posedge clk) begin
        if (rst) begin
            e_job_valid <= 1'b0;
            e_job_stufe <= 4'd0;
            e_in_valid  <= 1'b0;
            e_in_data   <= 8'd0;
            ej          <= 0;
            ebi         <= 0;
        end else begin
            rz_by <= xs(rz_by);
            if (e_job_valid && e_job_ready) begin
                e_job_valid <= 1'b0;
                ej          <= ej + 1;
            end else if (src != 0 && !e_job_valid && ej < nslot) begin
                e_job_valid <= 1'b1;
                e_job_stufe <= jobs[8*ej][3:0];
            end
            if (!e_in_valid || e_in_ready) begin
                if (src != 0 && ebi < nbytes && (gap == 0 || rz_by[1:0] != 2'd0)) begin
                    e_in_valid <= 1'b1;
                    e_in_data  <= bytes[ebi];
                    ebi        <= ebi + 1;
                end else begin
                    e_in_valid <= 1'b0;
                end
            end
        end
    end

    // ---------------------------------------------------------------- Schlitzauftraege
    integer jn;
    always @(posedge clk) begin
        if (rst) begin
            job_valid <= 1'b0;
            job_stufe <= 4'd0;
            jn        <= 0;
        end else begin
            if (job_valid && job_ready) begin
                job_valid <= 1'b0;
                jn        <= jn + 1;
            end else if (!job_valid && jn < nslot && tb_stb && sym_start && q_now == $signed(jobs[8*jn+3]) - 2) begin
                job_valid <= 1'b1;
                job_stufe <= jobs[8*jn][3:0];
            end
        end
    end

    // ---------------------------------------------------------------- Vergleiche
    integer bc, bf;                         // Bitstrom
    integer ci, cf;                         // Zellen
    integer xj, xf, xn;                     // IFFT-Eingang: Symbol, Fehler, geschriebene Plaetze
    integer rj, rf, rn;                     // IFFT-Ausgang
    integer si, sf;                         // vor G33
    integer ni, nf;                         // nach G33
    integer di, df;                         // Ratenwandler
    integer n_err, n_jerr, n_rovr;
    integer erst_c, erst_x, erst_r, erst_s, erst_n, erst_d, erst_b;
    reg [39:0] xbuf [0:63];
    integer    xcnt [0:63];
    integer    k;
    integer    xok;
    integer    ridx;

    always @(posedge clk) begin
        if (!rst) begin
            // Bitstrom am Eingang des DUT
            if (d_in_valid && d_in_ready) begin
                if (bc >= nbits || {d_in_last, d_in_bit} !== bits[bc]) begin
                    bf <= bf + 1;
                    if (erst_b < 0) erst_b <= bc;
                end
                bc <= bc + 1;
            end
            // Zellen
            if (dut.u_map.cell_valid) begin
                if (ci >= ncells || {dut.u_map.cell_i, dut.u_map.cell_q} !== cells[ci]) begin
                    cf <= cf + 1;
                    if (erst_c < 0) erst_c <= ci;
                end
                ci <= ci + 1;
            end
            // IFFT-Eingang (hnap_fft64 nimmt in_valid nur bei busy = 0)
            if (dut.u_ofdm.u_fft.in_valid && !dut.u_ofdm.u_fft.busy) begin
                xbuf[dut.u_ofdm.u_fft.in_idx] = {dut.u_ofdm.u_fft.in_re[19:0], dut.u_ofdm.u_fft.in_im[19:0]};
                xcnt[dut.u_ofdm.u_fft.in_idx] = xcnt[dut.u_ofdm.u_fft.in_idx] + 1;
                xn = xn + 1;
                if (dut.u_ofdm.u_fft.in_re[26:19] != {8{dut.u_ofdm.u_fft.in_re[19]}} ||
                    dut.u_ofdm.u_fft.in_im[26:19] != {8{dut.u_ofdm.u_fft.in_im[19]}})
                    xf = xf + 1;
            end
            if (dut.u_ofdm.u_fft.start && !dut.u_ofdm.u_fft.busy) begin
                xok = 1;
                for (k = 0; k < 64; k = k + 1) begin
                    if (xcnt[k] != 1 || xj * 64 + k >= nx || xbuf[k] !== xe[xj * 64 + k])
                        xok = 0;
                    xcnt[k] = 0;
                end
                if (xok == 0) begin
                    xf = xf + 1;
                    if (erst_x < 0) erst_x = xj;
                end
                xj = xj + 1;
            end
            // IFFT-Ausgang
            if (dut.u_ofdm.u_fft.out_valid) begin
                ridx = rj * 64 + {26'd0, dut.u_ofdm.u_fft.out_idx};
                if (ridx >= nx || {2'b00, dut.u_ofdm.u_fft.out_re, dut.u_ofdm.u_fft.out_im} !== rohe[ridx]) begin
                    rf = rf + 1;
                    if (erst_r < 0) erst_r = ridx;
                end
                rn = rn + 1;
                if (dut.u_ofdm.u_fft.out_idx == 6'd63)
                    rj = rj + 1;
            end
            // vor G33
            if (pre_stb) begin
                if (si < nvor && {pre_first, pre_sat, pre_i, pre_q} !== vore[si]) begin
                    sf <= sf + 1;
                    if (erst_s < 0) erst_s <= si;
                end
                si <= si + 1;
            end
            // nach G33
            if (tx_stb) begin
                if (ni < nnach && {tx_first, tx_sat, tx_i, tx_q} !== nache[ni]) begin
                    nf <= nf + 1;
                    if (erst_n < 0) erst_n <= ni;
                end
                ni <= ni + 1;
            end
            // Ratenwandler
            if (d2m_stb) begin
                if (di < nd2m && {d2m_sat, d2m_i, d2m_q} !== d2me[di]) begin
                    df <= df + 1;
                    if (erst_d < 0) erst_d <= di;
                end
                di <= di + 1;
            end
            if (err_vec != 7'd0)
                n_err <= n_err + 1;
            if (job_err || (src != 0 && e_job_err))
                n_jerr <= n_jerr + 1;
            if (r_ovr && rate != 0)
                n_rovr <= n_rovr + 1;
        end
    end

    // ---------------------------------------------------------------- Zeitmessung
    integer oj_t0, oj_typ, oj_nr, oj_done_t, oj_offen;
    integer mj_t0, mj_nr, mj_warte, mj_stufe;
    integer lp_t0, lp_max;
    integer tb_t, lat_pre_min, lat_pre_max, lat_tx_min, lat_tx_max;
    integer job_max_ref, job_max_dat, reserve_min;
    integer map_max [0:3];
    integer map_min [0:3];
    integer mq;
    reg     lp_busy_d;
    // Kodierer-Vorlauf (+src=1): Takt, ab dem ng_ldpc_enc das erste Bit eines Auftrags anbietet, bis zum Takt, in dem
    // der Mapper das erste Bit des Schlitzes verlangt (erstes Datensymbol, sym_first; erste Anforderung bit_ready 2 Takte
    // nach sym_start des Mappers)
    integer ev_t, ev_neu, vl_min, vl_nr, vl_warte, vl_need;
    always @(posedge clk) begin
        if (!rst) begin
            // Symbol-Auftraege an ng_ofdm_tx: Annahme -> job_done, Reserve bis zum naechsten sym_start
            if (dut.u_ofdm.job_valid && dut.u_ofdm.job_ready) begin
                oj_t0  = zyk;
                oj_typ = {28'd0, dut.u_ofdm.job_ent[11:8]};
            end
            if (dut.u_ofdm.job_done) begin
                oj_done_t = zyk;
                oj_offen  = 1;
                if (oj_typ == 11 && zyk - oj_t0 > job_max_ref) job_max_ref = zyk - oj_t0;
                if (oj_typ == 12 && zyk - oj_t0 > job_max_dat) job_max_dat = zyk - oj_t0;
                $fdisplay(fd, "J %0d %0d %0d %0d", oj_nr, oj_typ, dut.stufe_r, zyk - oj_t0);
                oj_nr = oj_nr + 1;
            end
            if (tb_stb && sym_start && oj_offen != 0) begin
                $fdisplay(fd, "R %0d", zyk - oj_done_t);
                if (zyk - oj_done_t < reserve_min) reserve_min = zyk - oj_done_t;
                oj_offen = 0;
            end
            // Mapper: sym_start -> sym_done, Wartetakte am Biteingang
            if (dut.u_map.sym_start) begin
                mj_t0    = zyk;
                mj_warte = 0;
                mj_stufe = {28'd0, dut.stufe_r};
            end
            if (dut.u_map.bit_ready && !d_in_valid)
                mj_warte = mj_warte + 1;
            if (dut.u_map.sym_done) begin
                mq = (mj_stufe <= 4) ? 0 : ((mj_stufe <= 8) ? 1 : ((mj_stufe <= 11) ? 2 : 3));
                if (mj_warte == 0 && zyk - mj_t0 > map_max[mq]) map_max[mq] = zyk - mj_t0;
                if (mj_warte == 0 && zyk - mj_t0 < map_min[mq]) map_min[mq] = zyk - mj_t0;
                $fdisplay(fd, "M %0d %0d %0d %0d", mj_nr, mj_stufe, zyk - mj_t0, mj_warte);
                mj_nr = mj_nr + 1;
            end
            // Tiefpass: in_stb -> busy faellt
            lp_busy_d <= dut.u_lp.busy;
            if (src != 0) begin
                // Vorlauf < 0: der Mapper hat vor dem ersten Bit gewartet (Wert = -Wartezeit)
                if (dut.u_map.sym_start && dut.u_map.sym_first) begin
                    if (ev_neu == 0) begin
                        $fdisplay(fd, "K %0d %0d %0d", vl_nr, dut.stufe_r, zyk + 2 - ev_t);
                        if (zyk + 2 - ev_t < vl_min) vl_min = zyk + 2 - ev_t;
                        vl_nr = vl_nr + 1;
                    end else begin
                        vl_warte = 1;
                        vl_need  = zyk + 2;
                    end
                end
                if (e_job_valid && e_job_ready)
                    ev_neu = 1;
                if (ev_neu != 0 && e_out_valid) begin
                    ev_t   = zyk;
                    ev_neu = 0;
                    if (vl_warte != 0) begin
                        $fdisplay(fd, "K %0d %0d %0d", vl_nr, dut.stufe_r, vl_need - zyk);
                        if (vl_need - zyk < vl_min) vl_min = vl_need - zyk;
                        vl_nr    = vl_nr + 1;
                        vl_warte = 0;
                    end
                end
            end
            if (pre_stb)
                lp_t0 = zyk;
            if (lp_busy_d && !dut.u_lp.busy && zyk - lp_t0 > lp_max)
                lp_max = zyk - lp_t0;
            // Laufzeiten tb_stb -> pre_stb, tx_stb
            if (tb_stb)
                tb_t = zyk;
            if (pre_stb) begin
                if (zyk - tb_t < lat_pre_min) lat_pre_min = zyk - tb_t;
                if (zyk - tb_t > lat_pre_max) lat_pre_max = zyk - tb_t;
            end
            if (tx_stb) begin
                if (zyk - tb_t < lat_tx_min) lat_tx_min = zyk - tb_t;
                if (zyk - tb_t > lat_tx_max) lat_tx_max = zyk - tb_t;
            end
        end
    end

    // ---------------------------------------------------------------- Ablauf
    integer fortschritt;
    reg     ende;
    reg     ok;
    initial begin
        if (!$value$plusargs("jobs=%s", f_jobs))   f_jobs  = 0;
        if (!$value$plusargs("bits=%s", f_bits))   f_bits  = 0;
        if (!$value$plusargs("bytes=%s", f_bytes)) f_bytes = 0;
        if (!$value$plusargs("cells=%s", f_cells)) f_cells = 0;
        if (!$value$plusargs("x=%s", f_x))         f_x     = 0;
        if (!$value$plusargs("roh=%s", f_roh))     f_roh   = 0;
        if (!$value$plusargs("vor=%s", f_vor))     f_vor   = 0;
        if (!$value$plusargs("nach=%s", f_nach))   f_nach  = 0;
        if (!$value$plusargs("d2m=%s", f_d2m))     f_d2m   = 0;
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = 0;
        if (!$value$plusargs("nslot=%d", nslot))   nslot   = 0;
        if (!$value$plusargs("nbits=%d", nbits))   nbits   = 0;
        if (!$value$plusargs("nbytes=%d", nbytes)) nbytes  = 0;
        if (!$value$plusargs("ncells=%d", ncells)) ncells  = 0;
        if (!$value$plusargs("nx=%d", nx))         nx      = 0;
        if (!$value$plusargs("nvor=%d", nvor))     nvor    = 0;
        if (!$value$plusargs("nnach=%d", nnach))   nnach   = 0;
        if (!$value$plusargs("nd2m=%d", nd2m))     nd2m    = 0;
        if (!$value$plusargs("cps=%d", cps))       cps     = 128;
        if (!$value$plusargs("gap=%d", gap))       gap     = 0;
        if (!$value$plusargs("src=%d", src))       src     = 0;
        if (!$value$plusargs("win=%d", win))       win     = 1;
        if (!$value$plusargs("lp=%d", lp))         lp      = 1;
        if (!$value$plusargs("rate=%d", rate))     rate    = 0;
        if (!$value$plusargs("seed=%d", seed))     seed    = 1;
        if (!$value$plusargs("pegel=%d", pegel_a)) pegel_a = 0;
        $readmemh(f_jobs, jobs);
        $readmemh(f_bits, bits);
        if (nbytes > 0) $readmemh(f_bytes, bytes);
        $readmemh(f_cells, cells);
        $readmemh(f_x, xe);
        $readmemh(f_roh, rohe);
        $readmemh(f_vor, vore);
        $readmemh(f_nach, nache);
        if (nd2m > 0) $readmemh(f_d2m, d2me);
        rz_in = 32'h7f4a7c15 ^ (seed * 3 + 1);
        rz_by = 32'h85ebca6b ^ (seed * 5 + 2);
        for (i = 0; i < 64; i = i + 1)
            xcnt[i] = 0;
        for (i = 0; i < 4; i = i + 1) begin
            map_max[i] = 0;
            map_min[i] = 1000000;
        end
        bc = 0; bf = 0; ci = 0; cf = 0; xj = 0; xf = 0; xn = 0; rj = 0; rf = 0; rn = 0;
        si = 0; sf = 0; ni = 0; nf = 0; di = 0; df = 0; n_err = 0; n_jerr = 0; n_rovr = 0;
        erst_c = -1; erst_x = -1; erst_r = -1; erst_s = -1; erst_n = -1; erst_d = -1; erst_b = -1;
        oj_t0 = 0; oj_typ = 0; oj_nr = 0; oj_done_t = 0; oj_offen = 0;
        mj_t0 = 0; mj_nr = 0; mj_warte = 0; mj_stufe = 0;
        lp_t0 = 0; lp_max = 0; tb_t = 0;
        lat_pre_min = 1000000; lat_pre_max = 0; lat_tx_min = 1000000; lat_tx_max = 0;
        job_max_ref = 0; job_max_dat = 0; reserve_min = 1000000000;
        ev_t = 0; ev_neu = 0; vl_min = 1000000000; vl_nr = 0; vl_warte = 0; vl_need = 0;
        zyk = 0; fortschritt = 0;
        fd = $fopen(f_rpt, "w");
        ende = 1'b0;
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (20) @(posedge clk);
        $fclose(fd);
        ok = (jn == nslot) && (bc == nbits) && (bf == 0) && (ci == ncells) && (cf == 0) && (xj * 64 == nx)
             && (xn == nx) && (xf == 0) && (rj * 64 == nx) && (rn == nx) && (rf == 0) && (si >= nvor) && (sf == 0)
             && (ni >= nnach) && (nf == 0) && (di >= nd2m) && (df == 0) && (n_err == 0) && (n_jerr == 0)
             && (n_rovr == 0);
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "NG_TB_SIM %s slots=%0d/%0d bits=%0d/%0d bitfehler=%0d zellen=%0d/%0d zellfehler=%0d ifft_ein=%0d/%0d (%0d Symbole) ifft_ein_fehler=%0d ifft_aus=%0d/%0d ifft_aus_fehler=%0d vor=%0d/%0d vor_fehler=%0d nach=%0d/%0d nach_fehler=%0d d2m=%0d/%0d d2m_fehler=%0d err=%0d job_err=%0d rate_ovr=%0d erst=%0d,%0d,%0d,%0d,%0d,%0d,%0d job_ref_max=%0d job_dat_max=%0d reserve_min=%0d map_qm2=%0d..%0d map_qm4=%0d..%0d map_qm6=%0d..%0d map_qm8=%0d..%0d lp_max=%0d lat_pre=%0d..%0d lat_tx=%0d..%0d kodierer_vorlauf_min=%0d takte=%0d",
                  ok ? "PASS" : "FAIL", jn, nslot, bc, nbits, bf, ci, ncells, cf, xn, nx, xj, xf, rn, nx, rf,
                  si, nvor, sf, ni, nnach, nf, di, nd2m, df, n_err, n_jerr, n_rovr,
                  erst_b, erst_c, erst_x, erst_r, erst_s, erst_n, erst_d,
                  job_max_ref, job_max_dat, reserve_min,
                  (map_max[0] > 0) ? map_min[0] : -1, (map_max[0] > 0) ? map_max[0] : -1,
                  (map_max[1] > 0) ? map_min[1] : -1, (map_max[1] > 0) ? map_max[1] : -1,
                  (map_max[2] > 0) ? map_min[2] : -1, (map_max[2] > 0) ? map_max[2] : -1,
                  (map_max[3] > 0) ? map_min[3] : -1, (map_max[3] > 0) ? map_max[3] : -1, lp_max, lat_pre_min, lat_pre_max,
                  lat_tx_min, lat_tx_max, (src != 0) ? vl_min : -1, zyk);
        $fclose(fd);
        $display("NG_TB_SIM %s vor=%0d nach=%0d d2m=%0d fehler=%0d/%0d/%0d/%0d/%0d/%0d takte=%0d", ok ? "PASS" : "FAIL",
                 si, ni, di, cf, xf, rf, sf, nf, df, zyk);
        $finish;
    end

    // Taktzaehler, Fortschritt (Abtastwert ausgegeben) und Ende: alle Sollwerte verglichen - oder WD_TAKTE Takte ohne
    // Fortschritt (Zeitueberwachung)
    always @(posedge clk) begin
        zyk <= zyk + 1;
        if (tx_stb || pre_stb || d2m_stb)
            fortschritt <= zyk;
        if (!rst && ((si >= nvor && ni >= nnach && di >= nd2m && !r_busy) || (zyk - fortschritt) >= WD_TAKTE))
            ende <= 1'b1;
    end
endmodule

`default_nettype wire
