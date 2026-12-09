// tb_ref_est.v - Prüfstand für ng/rtl/ng_ref_est.v und ng/rtl/ng_wiener.v (Verilator --binary --timing)
//
// Kette wie im Empfänger: Abtaststrom → hnap_rx_ringbuf → hnap_rx_load (Rohfenster, dann gemischt) → hnap_fft64 →
// ng_ref_est (mit hnap_cordic über einen Arbiter) → ng_wiener; die Module aus fpga/rtl sind unverändert eingebunden.
// Der Prüfstand spielt die Schlitzsteuerung: Fenster des Referenzsymbols (job_end = t0 + n0 + 65, job_nref = t0 + n0,
// job_norm = 1, job_mix_en = 1, job_from_en = 0, job_theta = 0) erst roh mit ktx_dtheta, nach dtheta_valid gemischt
// mit dtheta; hg_valid startet ng_wiener; nach dessen done werden H und gs über den Leseport gelesen, dann kommt die
// Steigung a (aus dem Modell, E1) und der Kontext aus wird verglichen. Der Kontextspeicher (22 × 36 bit, Latenz 1)
// liegt im Prüfstand und wird je Schlitz aus kin.hex geladen; ng_ref_est schreibt hg' in denselben Speicher.
//
// Dateien (run_ref_est.py schreibt sie nach build/<lauf>/; Sollwerte aus ng/sim/schlitz_fest.py):
//   +slots=  je Schlitz 16 Worte (16 Stellen): 0 L, 1 n0, 2 t0, 3 Versatz in strom.hex, 4 ktx_n, 5 ktx_dtheta,
//            6 ktx_e, 7 ktx_nn, 8 ktx_cfr, 9 ktx_cfi, 10 mitteln, 11 sh_max, 12 a, 13 Nummer (Bericht), 14 Kette,
//            15 C4: {getrennt[17], tau_sprung[16:13], ktx_m[12:9], ktx_tau[8:0]}; getrennt = 0: ktx_m = ktx_n,
//            ktx_tau = 0 (Stand C3); in der Kette kommen ktx_m/ktx_tau dann aus kout_m/kout_tau des Prüflings
//            Kette = 1: Kontext ein = Kontext aus des Prüflings im vorigen Schlitz (kout_* und der Kontextspeicher, den
//            ng_ref_est beschrieben hat); die Worte 4–9 und kin.hex dieses Schlitzes werden dann nicht benutzt
//   +strom=  Abtastwerte {I16, Q16} (8 Stellen), alle Schlitze hintereinander
//   +kin=    je Schlitz 22 Worte {Re18, Im18} (9 Stellen): hg des Kontexts ein
//   +soll=   je Schlitz NS = 824 Worte (16 Stellen, Zweierkomplement 64 bit), Aufbau siehe O_* unten
//   +nslot= +cps=N (Takte je Abtastwert, 0 = 390/391 im Wechsel) +stoer=1 (fremde CORDIC-Aufträge mit Vorrang,
//   zufällige Wartezeit am Ausgang, Steigung a manchmal schon nach dtheta_valid) +seed=N
//   +rpt=    Zeitbericht je Schlitz: "T s anf mit t_rawjob t_rawlast t_rawdone t_c t_dth t_fftjob t_fftlast t_pgpu
//            t_ct t_pt t_dr t_nn t_ph t_wahl t_wdone t_a t_kout" (Takte ab dem Takt, in dem das Fenster vollständig
//            im Ringpuffer liegt)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..." mit Prüfzahl/Fehlern je Art
`timescale 1ns/1ps
`default_nettype none

module tb_ref_est;
    parameter SIN_FILE  = "sin1024.hex";
    parameter TW_FILE   = "twiddle64.hex";
    parameter REF_FILE  = "schlitz_ref.hex";
    parameter VT_FILE   = "schlitz_vt.hex";
    parameter V_FILE    = "schlitz_v.hex";
    parameter W64_FILE  = "schlitz_w64.hex";
    parameter MAXSLOT   = 256;
    parameter MAXSTROM  = 400000;
    parameter NS        = 824;
    parameter WD_TAKTE  = 400000;

    // Aufbau eines Soll-Datensatzes (Worte)
    localparam O_ROH = 40, O_FFT = 168, O_Y0 = 296, O_HG = 384, O_HGM = 428, O_HGP = 472, O_HP = 516, O_H = 604,
               O_GK = 692, O_GS = 736, O_KHG = 780;
    // Prüfarten
    localparam K_ROH = 0, K_FFT = 1, K_LD = 2, K_Y0 = 3, K_HG = 4, K_BEOB = 5, K_DTH = 6, K_ERG = 7, K_KHG = 8,
               K_KTX = 9, K_WB = 10, K_WP = 11, K_PROT = 12, NK = 13;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0] slots [0:16*MAXSLOT-1];
    reg [31:0] strom [0:MAXSTROM-1];
    reg [35:0] kin   [0:22*MAXSLOT-1];
    reg [63:0] soll  [0:NS*MAXSLOT-1];
    reg [1023:0] f_slots, f_strom, f_kin, f_soll, f_rpt, f_sum;
    integer nslot, cps, stoer, seed;
    integer fd, i;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction
    function [63:0] s48;  input [47:0] v; s48 = {{16{v[47]}}, v}; endfunction
    function [63:0] s36;  input [35:0] v; s36 = {{28{v[35]}}, v}; endfunction
    function [63:0] s32;  input [31:0] v; s32 = {{32{v[31]}}, v}; endfunction
    function [63:0] s25;  input [24:0] v; s25 = {{39{v[24]}}, v}; endfunction
    function [63:0] s24;  input [23:0] v; s24 = {{40{v[23]}}, v}; endfunction
    function [63:0] s19;  input [18:0] v; s19 = {{45{v[18]}}, v}; endfunction
    function [63:0] s18;  input [17:0] v; s18 = {{46{v[17]}}, v}; endfunction
    function [63:0] s9;   input [8:0]  v; s9  = {{55{v[8]}}, v};  endfunction

    // ================================================================ Abtaststrom, Ringpuffer, Lader, FFT
    reg                smp_stb;
    reg  [31:0]        t_abs;
    reg  signed [15:0] rx_i;
    reg  signed [15:0] rx_q;
    wire [31:0]        rb_t_wr;
    wire [7:0]         rb_addr;
    wire signed [15:0] rb_i;
    wire signed [15:0] rb_q;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(smp_stb), .t_abs(t_abs), .in_i(rx_i), .in_q(rx_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    reg                ld_jv;
    wire               ld_jr;
    reg  [31:0]        ld_end;
    reg                ld_fft;
    reg  [31:0]        ld_nref;
    reg  [31:0]        ld_dth;
    wire               lo_fft_valid, lo_raw_valid, lo_start, ld_busy, ld_done, ld_res_ok;
    wire [5:0]         lo_idx;
    wire signed [23:0] lo_re, lo_im;
    wire [37:0]        ld_res_energy;
    wire [3:0]         ld_res_exp;
    wire [31:0]        ld_res_theta_next;
    wire               fft_busy, fft_valid, fft_done, fft_ovf;
    wire [5:0]         fft_idx;
    wire signed [23:0] fft_re, fft_im;

    hnap_rx_load #(.TW(32), .DW(24), .ROM_FILE(SIN_FILE)) u_ld (
        .clk(clk), .rst(rst),
        .job_valid(ld_jv), .job_ready(ld_jr), .job_end(ld_end), .job_fft(ld_fft), .job_norm(1'b1),
        .job_mix_en(1'b1), .job_from_en(1'b0), .job_mix_from(32'd0), .job_nref(ld_nref), .job_theta(32'd0),
        .job_dtheta(ld_dth),
        .rb_addr(rb_addr), .rb_i(rb_i), .rb_q(rb_q), .rb_t_wr(rb_t_wr),
        .fft_busy(fft_busy), .out_fft_valid(lo_fft_valid), .out_raw_valid(lo_raw_valid), .out_idx(lo_idx),
        .out_re(lo_re), .out_im(lo_im), .fft_start(lo_start),
        .busy(ld_busy), .done(ld_done), .res_energy(ld_res_energy), .res_exp(ld_res_exp), .res_ok(ld_res_ok),
        .res_theta_next(ld_res_theta_next)
    );

    hnap_fft64 #(.DW(24), .INVERSE(0), .TWF(16), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst), .in_valid(lo_fft_valid), .in_idx(lo_idx), .in_re(lo_re), .in_im(lo_im),
        .start(lo_start), .busy(fft_busy), .out_valid(fft_valid), .out_idx(fft_idx), .out_re(fft_re),
        .out_im(fft_im), .done(fft_done), .ovf(fft_ovf)
    );

    // ================================================================ CORDIC mit Arbiter (fremder Auftraggeber mit Vorrang)
    wire               cq_valid, cq_ready, cq_mode, ca_valid, ca_ready;
    wire signed [23:0] cq_x, cq_y;
    wire signed [17:0] cq_angle;
    wire               cor_in_ready, cor_out_valid, cor_out_mode, cor_out_zero;
    wire [3:0]         cor_out_tag;
    wire signed [17:0] cor_out_phase;
    wire [24:0]        cor_out_mag;
    wire [27:0]        cor_out_mag_m;
    wire [4:0]         cor_out_exp;
    wire signed [24:0] cor_out_xr, cor_out_yr;
    reg                dm_v;
    reg                dm_mode;
    reg  signed [23:0] dm_x, dm_y;
    reg  signed [17:0] dm_ang;
    reg                dm_rdy;
    reg  [31:0]        rz;

    assign cq_ready = cor_in_ready && !dm_v;
    assign ca_valid = cor_out_valid && (cor_out_tag == 4'd3);
    wire   cor_out_ready = (cor_out_tag == 4'd3) ? ca_ready : dm_rdy;

    hnap_cordic #(.TAGW(4)) u_cor (
        .clk(clk), .rst(rst),
        .in_valid(dm_v || cq_valid), .in_ready(cor_in_ready),
        .in_mode(dm_v ? dm_mode : cq_mode), .in_x(dm_v ? dm_x : cq_x), .in_y(dm_v ? dm_y : cq_y),
        .in_angle(dm_v ? dm_ang : cq_angle), .in_tag(dm_v ? 4'd1 : 4'd3),
        .out_valid(cor_out_valid), .out_ready(cor_out_ready), .out_mode(cor_out_mode), .out_tag(cor_out_tag),
        .out_phase(cor_out_phase), .out_mag(cor_out_mag), .out_mag_m(cor_out_mag_m), .out_exp(cor_out_exp),
        .out_zero(cor_out_zero), .out_xr(cor_out_xr), .out_yr(cor_out_yr)
    );

    // ================================================================ Prüflinge
    reg                job_valid;
    wire               job_ready;
    reg  [3:0]         k_n;
    reg  [31:0]        k_dth;
    reg  [3:0]         k_e;
    reg  [39:0]        k_nn;
    reg  signed [23:0] k_cfr, k_cfi;
    reg                k_mit;
    reg  [1:0]         k_shmax;
    reg  [3:0]         k_m;                 // C4
    reg  [8:0]         k_tau;
    reg  [3:0]         k_tsw;
    wire [39:0]        pus;
    wire               sprung;
    wire [3:0]         kout_m;
    wire [8:0]         kout_tau;
    wire               kin_rd;
    wire [4:0]         kin_addr;
    reg  [35:0]        kin_q;
    reg                exp_valid;
    reg                a_valid;
    reg  signed [17:0] a_in;
    wire               dtheta_valid, hgr_valid, hg_valid, kout_we, kout_valid, r_busy, err_raw, verloren;
    wire [31:0]        dtheta;
    wire [4:0]         hgr_idx;
    wire signed [18:0] hgr_re, hgr_im;
    wire [1:0]         wahl, sh;
    wire signed [8:0]  tau8;
    wire [39:0]        pg, pu, ph, nn;
    wire [3:0]         e_ref;
    wire [4:0]         hg_addr;
    wire signed [18:0] hg_re, hg_im;
    wire [4:0]         kout_addr;
    wire [35:0]        kout_hg;
    wire [3:0]         kout_n, kout_e;
    wire [31:0]        kout_dtheta;
    wire [39:0]        kout_nn;
    wire signed [23:0] kout_cfr, kout_cfi;
    wire               rb_valid;
    wire [3:0]         rb_code;
    wire [47:0]        rb_a, rb_b;
    wire               ry_valid;
    wire [5:0]         ry_idx;
    wire [17:0]        ry_re, ry_im;

    ng_ref_est #(.REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .BEOB(1)) dut (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .ktx_n(k_n), .ktx_dtheta(k_dth), .ktx_e(k_e), .ktx_nn(k_nn),
        .ktx_cfr(k_cfr), .ktx_cfi(k_cfi), .mitteln(k_mit), .sh_max(k_shmax),
        .ktx_m(k_m), .ktx_tau($signed(k_tau)), .tau_sprung(k_tsw), .pus(pus), .sprung(sprung), .kout_m(kout_m),
        .kout_tau(kout_tau),
        .kin_rd(kin_rd), .kin_addr(kin_addr), .kin_hg(kin_q),
        .raw_valid(lo_raw_valid), .raw_idx(lo_idx), .raw_re(lo_re[15:0]), .raw_im(lo_im[15:0]),
        .exp_valid(exp_valid), .exp_in(ld_res_exp),
        .fft_valid(fft_valid), .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im),
        .cq_valid(cq_valid), .cq_ready(cq_ready), .cq_mode(cq_mode), .cq_x(cq_x), .cq_y(cq_y), .cq_angle(cq_angle),
        .ca_valid(ca_valid), .ca_ready(ca_ready), .ca_phase(cor_out_phase), .ca_xr(cor_out_xr), .ca_yr(cor_out_yr),
        .dtheta_valid(dtheta_valid), .dtheta(dtheta),
        .hgr_valid(hgr_valid), .hgr_idx(hgr_idx), .hgr_re(hgr_re), .hgr_im(hgr_im),
        .hg_valid(hg_valid), .wahl(wahl), .tau8(tau8), .pg(pg), .pu(pu), .ph(ph), .nn(nn), .sh(sh),
        .verloren(verloren), .e_ref(e_ref), .hg_addr(hg_addr), .hg_re(hg_re), .hg_im(hg_im),
        .a_valid(a_valid), .a_in(a_in),
        .kout_we(kout_we), .kout_addr(kout_addr), .kout_hg(kout_hg), .kout_valid(kout_valid), .kout_n(kout_n),
        .kout_dtheta(kout_dtheta), .kout_e(kout_e), .kout_nn(kout_nn), .kout_cfr(kout_cfr), .kout_cfi(kout_cfi),
        .busy(r_busy), .err_raw(err_raw),
        .beob_valid(rb_valid), .beob_code(rb_code), .beob_a(rb_a), .beob_b(rb_b),
        .beob_y_valid(ry_valid), .beob_y_idx(ry_idx), .beob_y_re(ry_re), .beob_y_im(ry_im)
    );

    wire               w_ready, w_done, w_busy;
    wire [4:0]         w_nh, w_sz;
    reg  [5:0]         h_addr;
    wire signed [17:0] h_re, h_im;
    wire [16:0]        h_gs;
    wire               wb_valid;
    wire [2:0]         wb_code;
    wire [5:0]         wb_idx;
    wire [35:0]        wb_a, wb_b;

    ng_wiener #(.V_FILE(V_FILE), .W64_FILE(W64_FILE), .BEOB(1)) u_w (
        .clk(clk), .rst(rst), .job_valid(hg_valid), .job_ready(w_ready), .wahl(wahl),
        .hg_addr(hg_addr), .hg_re(hg_re), .hg_im(hg_im), .done(w_done), .busy(w_busy), .nh(w_nh), .sz(w_sz),
        .h_addr(h_addr), .h_re(h_re), .h_im(h_im), .h_gs(h_gs),
        .beob_valid(wb_valid), .beob_code(wb_code), .beob_idx(wb_idx), .beob_a(wb_a), .beob_b(wb_b)
    );

    // Kontextspeicher (außerhalb der Prüflinge; Lesen mit Latenz 1, beschrieben im Ablaufblock)
    reg [35:0] ctxmem [0:31];

    // ================================================================ Prüfzähler
    integer nchk  [0:NK-1];
    integer nfail [0:NK-1];
    integer erst  [0:NK-1];
    integer nmeld;
    integer cur_s;
    integer sb;                             // Basis des Soll-Datensatzes

    task chk;
        input integer kat;
        input [63:0]  ist;
        input integer pos;                  // Wortnummer im Soll-Datensatz
        begin
            nchk[kat] = nchk[kat] + 1;
            if (ist !== soll[sb + pos]) begin
                nfail[kat] = nfail[kat] + 1;
                if (erst[kat] < 0)
                    erst[kat] = cur_s;
                if (nmeld < 60) begin
                    $display("FEHL Art %0d Schlitz %0d Wort %0d: ist %h soll %h", kat, cur_s, pos, ist, soll[sb + pos]);
                    nmeld = nmeld + 1;
                end
            end
        end
    endtask

    task bed;                               // Bedingung (Protokoll)
        input integer kat;
        input         ok;
        input integer was;
        begin
            nchk[kat] = nchk[kat] + 1;
            if (!ok) begin
                nfail[kat] = nfail[kat] + 1;
                if (erst[kat] < 0)
                    erst[kat] = cur_s;
                if (nmeld < 60) begin
                    $display("FEHL Art %0d Schlitz %0d Bedingung %0d", kat, cur_s, was);
                    nmeld = nmeld + 1;
                end
            end
        end
    endtask

    // Beobachtungscode von ng_ref_est → Soll-Wort (a, b; −1 = keins) und Art (0 mit Vorzeichen, 1 ohne, 2 s32)
    function integer bpos_a; input [3:0] c;
        case (c)
        4'd0: bpos_a = 0;  4'd1: bpos_a = 2;  4'd2: bpos_a = 4;  4'd3: bpos_a = 6;  4'd4: bpos_a = 8;
        4'd5: bpos_a = 10; 4'd6: bpos_a = 12; 4'd7: bpos_a = 14; 4'd8: bpos_a = 17; 4'd9: bpos_a = 18;
        4'd10: bpos_a = 20; 4'd11: bpos_a = 21; 4'd12: bpos_a = 22; 4'd13: bpos_a = 24; default: bpos_a = 25;
        endcase
    endfunction
    function integer bpos_b; input [3:0] c;
        case (c)
        4'd0: bpos_b = 1;  4'd1: bpos_b = 3;  4'd2: bpos_b = 5;  4'd3: bpos_b = 7;  4'd4: bpos_b = 9;
        4'd5: bpos_b = 11; 4'd6: bpos_b = 13; 4'd7: bpos_b = 15; 4'd8: bpos_b = 16; 4'd9: bpos_b = 19;
        4'd10: bpos_b = 26; 4'd12: bpos_b = 23; default: bpos_b = -1;
        endcase
    endfunction
    function [63:0] bwert; input [3:0] c; input [47:0] v; input b;
        begin
            if (b && c == 4'd2)
                bwert = s32(v[31:0]);                                          // dtheta
            else if (c == 4'd5 || c == 4'd10 || c == 4'd11 || c == 4'd12 || c == 4'd13 || c == 4'd14
                     || (b && (c == 4'd4 || c == 4'd8)))
                bwert = {16'd0, v};                                            // ohne Vorzeichen
            else
                bwert = s48(v);
        end
    endfunction

    // ================================================================ Ablauf
    localparam [3:0] T_NEXT = 4'd0, T_WIN = 4'd1, T_RAW = 4'd2, T_RUN = 4'd3, T_HRD = 4'd4, T_ADEL = 4'd5,
                     T_KOUT = 4'd6, T_END = 4'd7, T_FERTIG = 4'd8;
    reg  [3:0]  ts;
    integer     zyk, s_L, s_n0, s_off, fi, f_end, fed, cps_cnt, ta, ftjob_pend, raw_job, fft_job, hr, hcnt;
    integer     adel, a_frueh, a_gegeben, letzt, kout_da;
    integer     cq_warte, ca_warte, dm_auftr, n_frueh;     // Störung: Wartetakte am CORDIC, fremde Aufträge, frühes a
    integer     n_kette;                    // Schlitze mit Kontext aus dem Prüfling
    reg         kette;
    reg  [3:0]  pk_n, pk_e;                 // Kontext aus des vorigen Schlitzes (Prüfling)
    reg  [3:0]  pk_m;                       // C4
    reg  [8:0]  pk_tau;
    reg         c4g;                        // C4: getrennter Kontext
    reg  [31:0] pk_dth;
    reg  [39:0] pk_nn;
    reg  [23:0] pk_cfr, pk_cfi;
    reg  [31:0] s_t0;
    reg  [31:0] dth_r;
    reg         alt;
    reg         ende;
    integer     cnt_b [0:15];               // Beobachtungen je Code (ng_ref_est)
    integer     cnt_w [0:7];                // Beobachtungen je Code (ng_wiener)
    integer     cnt_raw, cnt_fft, cnt_y, cnt_hg, cnt_khg, cnt_dth, cnt_hgv, cnt_wd;
    integer     t_rawjob, t_rawlast, t_rawdone, t_c, t_dth, t_fftjob, t_fftlast, t_pgpu, t_ct, t_pt, t_dr, t_nn;
    integer     t_ph, t_wahl, t_wdone, t_a, t_kout;
    integer     k;
    integer     pos;

    always @(posedge clk) begin
        if (rst) begin
            ts        <= T_NEXT;
            smp_stb   <= 1'b0;
            job_valid <= 1'b0;
            ld_jv     <= 1'b0;
            exp_valid <= 1'b0;
            a_valid   <= 1'b0;
            dm_v      <= 1'b0;
            dm_rdy    <= 1'b1;
            h_addr    <= 6'd0;
            ende      <= 1'b0;
            cur_s     = 0;
            zyk       = 0;
            letzt     = 0;
            cq_warte  = 0;
            ca_warte  = 0;
            dm_auftr  = 0;
            n_frueh   = 0;
            n_kette   = 0;
        end else begin
            zyk = zyk + 1;
            smp_stb   <= 1'b0;
            exp_valid <= 1'b0;
            a_valid   <= 1'b0;
            rz = xs(rz);
            if (kin_rd)
                kin_q <= ctxmem[kin_addr];
            if (kout_we)
                ctxmem[kout_addr] <= kout_hg;

            // -------------------------------------------------------- fremde CORDIC-Aufträge
            if (cq_valid && !cq_ready)
                cq_warte = cq_warte + 1;
            if (ca_ready && !ca_valid)
                ca_warte = ca_warte + 1;
            if (dm_v && cor_in_ready)
                dm_auftr = dm_auftr + 1;
            if (dm_v && cor_in_ready)
                dm_v <= 1'b0;
            else if (!dm_v && stoer != 0 && rz[5:0] == 6'd7) begin
                dm_v    <= 1'b1;
                dm_mode <= rz[6];
                dm_x    <= $signed({rz[31:10], 2'b01});
                dm_y    <= $signed({rz[21:0], 2'b10});
                dm_ang  <= $signed(rz[17:0]);
            end
            dm_rdy <= (stoer == 0) || rz[8];

            // -------------------------------------------------------- Abtaststrom (alle cps Takte ein Wert)
            if (ts != T_NEXT && ts != T_FERTIG) begin
                if (cps_cnt == 0) begin
                    if (fi < f_end) begin
                        smp_stb <= 1'b1;
                        t_abs   <= s_t0 + fi;
                        rx_i    <= $signed(strom[s_off + fi][31:16]);
                        rx_q    <= $signed(strom[s_off + fi][15:0]);
                        fed     = fi;
                        fi      = fi + 1;
                    end
                    cps_cnt = ((cps != 0) ? cps : (alt ? 391 : 390)) - 1;
                    alt     = ~alt;
                end else begin
                    cps_cnt = cps_cnt - 1;
                end
            end

            // -------------------------------------------------------- Vergleiche der Ausgänge
            if (ts == T_RAW || ts == T_RUN || ts == T_HRD || ts == T_ADEL || ts == T_KOUT) begin
                if (lo_raw_valid) begin
                    chk(K_ROH, s24(lo_re), O_ROH + 2 * lo_idx);
                    chk(K_ROH, s24(lo_im), O_ROH + 2 * lo_idx + 1);
                    cnt_raw = cnt_raw + 1;
                    if (lo_idx == 6'd63) t_rawlast = zyk - ta;
                end
                if (fft_valid) begin
                    chk(K_FFT, s24(fft_re), O_FFT + 2 * fft_idx);
                    chk(K_FFT, s24(fft_im), O_FFT + 2 * fft_idx + 1);
                    cnt_fft = cnt_fft + 1;
                    if (fft_idx == 6'd63) t_fftlast = zyk - ta;
                end
                if (fft_done)
                    bed(K_LD, !fft_ovf, 1);
                if (ld_done) begin
                    chk(K_LD, {60'd0, ld_res_exp}, 26);
                    bed(K_LD, ld_res_ok, 2);
                    if (raw_job != 0) begin
                        exp_valid <= 1'b1;
                        t_rawdone = zyk - ta;
                        raw_job   = 0;
                    end
                end
                if (ry_valid) begin
                    chk(K_Y0, s18(ry_re), O_Y0 + 2 * ry_idx);
                    chk(K_Y0, s18(ry_im), O_Y0 + 2 * ry_idx + 1);
                    cnt_y = cnt_y + 1;
                end
                if (hgr_valid) begin
                    chk(K_HG, s19(hgr_re), O_HG + 2 * hgr_idx);
                    chk(K_HG, s19(hgr_im), O_HG + 2 * hgr_idx + 1);
                    cnt_hg = cnt_hg + 1;
                end
                if (rb_valid) begin
                    chk(K_BEOB, bwert(rb_code, rb_a, 1'b0), bpos_a(rb_code));
                    if (bpos_b(rb_code) >= 0)
                        chk(K_BEOB, bwert(rb_code, rb_b, 1'b1), bpos_b(rb_code));
                    cnt_b[rb_code] = cnt_b[rb_code] + 1;
                    case (rb_code)
                    4'd0:  t_c    = zyk - ta;
                    4'd5:  t_pgpu = zyk - ta;
                    4'd6:  t_ct   = zyk - ta;
                    4'd7:  t_pt   = zyk - ta;
                    4'd9:  t_dr   = zyk - ta;
                    4'd10: t_nn   = zyk - ta;
                    4'd11: t_ph   = zyk - ta;
                    default: ;
                    endcase
                end
                if (dtheta_valid) begin
                    chk(K_DTH, s32(dtheta), 5);
                    cnt_dth   = cnt_dth + 1;
                    t_dth     = zyk - ta;
                    dth_r      = dtheta;
                    ftjob_pend = 1;
                    if (stoer != 0 && rz[3:2] == 2'd0 && a_gegeben == 0) begin    // a schon vor hg_valid
                        a_valid  <= 1'b1;
                        a_in     <= $signed(slots[16 * cur_s + 12][17:0]);
                        a_gegeben = 1;
                        a_frueh   = 1;
                        n_frueh   = n_frueh + 1;
                        t_a       = zyk - ta;
                    end
                end
                if (hg_valid) begin
                    chk(K_ERG, {62'd0, wahl}, 25);
                    chk(K_ERG, s9(tau8), 15);
                    chk(K_ERG, {24'd0, pg}, 10);
                    chk(K_ERG, {24'd0, pu}, 11);
                    chk(K_ERG, {24'd0, ph}, 21);
                    chk(K_ERG, {24'd0, nn}, 20);
                    chk(K_ERG, {62'd0, sh}, 16);
                    chk(K_ERG, {63'd0, verloren}, 9);
                    chk(K_ERG, {60'd0, e_ref}, 26);
                    chk(K_ERG, {24'd0, pus}, 35);                       // C4
                    chk(K_ERG, {63'd0, sprung}, 36);
                    bed(K_PROT, w_ready, 3);
                    cnt_hgv = cnt_hgv + 1;
                    t_wahl  = zyk - ta;
                end
                if (kout_we) begin
                    chk(K_KHG, s18(kout_hg[35:18]), O_KHG + 2 * kout_addr);
                    chk(K_KHG, s18(kout_hg[17:0]), O_KHG + 2 * kout_addr + 1);
                    cnt_khg = cnt_khg + 1;
                end
                if (wb_valid) begin
                    case (wb_code)
                    3'd0: begin chk(K_WB, s18(wb_a[17:0]), O_HGP + 2 * wb_idx); chk(K_WB, s18(wb_b[17:0]), O_HGP + 2 * wb_idx + 1); end
                    3'd1: begin chk(K_WB, s18(wb_a[17:0]), O_HP + 2 * wb_idx);  chk(K_WB, s18(wb_b[17:0]), O_HP + 2 * wb_idx + 1);  end
                    3'd2: begin chk(K_WB, s18(wb_a[17:0]), O_H + 2 * wb_idx);   chk(K_WB, s18(wb_b[17:0]), O_H + 2 * wb_idx + 1);   end
                    3'd3: begin chk(K_WB, {28'd0, wb_a}, O_GK + wb_idx);        chk(K_WB, {28'd0, wb_b}, O_GS + wb_idx);            end
                    default: begin chk(K_WB, {28'd0, wb_a}, 27);                chk(K_WB, {28'd0, wb_b}, 28);                       end
                    endcase
                    cnt_w[wb_code] = cnt_w[wb_code] + 1;
                end
                if (w_done) begin
                    chk(K_WP, {59'd0, w_nh}, 27);
                    chk(K_WP, {59'd0, w_sz}, 28);
                    cnt_wd  = cnt_wd + 1;
                    t_wdone = zyk - ta;
                end
                if (kout_valid) begin
                    chk(K_KTX, {60'd0, kout_n}, 29);
                    chk(K_KTX, s32(kout_dtheta), 30);
                    chk(K_KTX, {60'd0, kout_e}, 31);
                    chk(K_KTX, {24'd0, kout_nn}, 32);
                    chk(K_KTX, s24(kout_cfr), 33);
                    chk(K_KTX, s24(kout_cfi), 34);
                    chk(K_KTX, {60'd0, kout_m}, 37);                    // C4
                    chk(K_KTX, s9(kout_tau), 38);
                    t_kout  = zyk - ta;
                    kout_da = kout_da + 1;
                    pk_n    <= kout_n;
                    pk_dth  <= kout_dtheta;
                    pk_e    <= kout_e;
                    pk_nn   <= kout_nn;
                    pk_cfr  <= kout_cfr;
                    pk_cfi  <= kout_cfi;
                    pk_m    <= kout_m;
                    pk_tau  <= kout_tau;
                end
                if (err_raw)
                    bed(K_PROT, 1'b0, 4);
            end

            // -------------------------------------------------------- Laderaufträge
            if (ld_jv && ld_jr) begin
                ld_jv <= 1'b0;
                if (ld_fft) t_fftjob = zyk - ta;
                else        t_rawjob = zyk - ta;
            end else if (!ld_jv && ftjob_pend != 0 && ld_jr && raw_job == 0) begin
                ld_jv     <= 1'b1;
                ld_fft    <= 1'b1;
                ld_end    <= s_t0 + s_n0 + 65;
                ld_nref   <= s_t0 + s_n0;
                ld_dth    <= dth_r;
                ftjob_pend = 0;
                fft_job    = 1;
            end
            if (job_valid && job_ready)
                job_valid <= 1'b0;

            // -------------------------------------------------------- Schlitzablauf
            case (ts)
            T_NEXT: begin
                if (cur_s >= nslot) begin
                    ts   <= T_FERTIG;
                    ende <= 1'b1;
                end else begin
                    sb    = NS * cur_s;
                    s_L   = slots[16 * cur_s + 0];
                    s_n0  = slots[16 * cur_s + 1];
                    s_t0  = slots[16 * cur_s + 2][31:0];
                    s_off = slots[16 * cur_s + 3];
                    kette = slots[16 * cur_s + 14][0];
                    if (kette)
                        n_kette = n_kette + 1;
                    else
                        for (k = 0; k < 22; k = k + 1)
                            ctxmem[k] <= kin[22 * cur_s + k];
                    fi      = (s_n0 > 8) ? s_n0 - 8 : 0;
                    f_end   = s_L;
                    fed     = -1;
                    cps_cnt = 3;
                    alt     = 1'b0;
                    for (k = 0; k < 16; k = k + 1) cnt_b[k] = 0;
                    for (k = 0; k < 8; k = k + 1)  cnt_w[k] = 0;
                    cnt_raw = 0; cnt_fft = 0; cnt_y = 0; cnt_hg = 0; cnt_khg = 0; cnt_dth = 0; cnt_hgv = 0; cnt_wd = 0;
                    ftjob_pend = 0; raw_job = 0; fft_job = 0; a_gegeben = 0; a_frueh = 0; kout_da = 0;
                    t_rawjob = -1; t_rawlast = -1; t_rawdone = -1; t_c = -1; t_dth = -1; t_fftjob = -1; t_fftlast = -1;
                    t_pgpu = -1; t_ct = -1; t_pt = -1; t_dr = -1; t_nn = -1; t_ph = -1; t_wahl = -1; t_wdone = -1;
                    t_a = -1; t_kout = -1;
                    letzt = zyk;
                    ts <= T_WIN;
                end
            end
            T_WIN: begin
                // Fenster vollständig im Ringpuffer: Wert n0 + 65 geschrieben
                if (fed >= s_n0 + 65 && !smp_stb) begin
                    ta = zyk;
                    bed(K_PROT, job_ready, 5);
                    job_valid <= 1'b1;
                    k_n     <= kette ? pk_n   : slots[16 * cur_s + 4][3:0];
                    k_dth   <= kette ? pk_dth : slots[16 * cur_s + 5][31:0];
                    k_e     <= kette ? pk_e   : slots[16 * cur_s + 6][3:0];
                    k_nn    <= kette ? pk_nn  : slots[16 * cur_s + 7][39:0];
                    k_cfr   <= kette ? $signed(pk_cfr) : $signed(slots[16 * cur_s + 8][23:0]);
                    k_cfi   <= kette ? $signed(pk_cfi) : $signed(slots[16 * cur_s + 9][23:0]);
                    k_mit   <= slots[16 * cur_s + 10][0];
                    k_shmax <= slots[16 * cur_s + 11][1:0];
                    c4g      = slots[16 * cur_s + 15][17];
                    k_m     <= c4g ? (kette ? pk_m : slots[16 * cur_s + 15][12:9])
                                   : (kette ? pk_n : slots[16 * cur_s + 4][3:0]);
                    k_tau   <= c4g ? (kette ? pk_tau : slots[16 * cur_s + 15][8:0]) : 9'd0;
                    k_tsw   <= slots[16 * cur_s + 15][16:13];
                    ld_jv   <= 1'b1;
                    ld_fft  <= 1'b0;
                    ld_end  <= s_t0 + s_n0 + 65;
                    ld_nref <= s_t0 + s_n0;
                    ld_dth  <= kette ? pk_dth : slots[16 * cur_s + 5][31:0];
                    raw_job = 1;
                    ts <= T_RUN;
                end
            end
            T_RUN: begin
                if (w_done) begin
                    hr   = 0;
                    hcnt = 0;
                    h_addr <= 6'd0;
                    ts <= T_HRD;
                end
            end
            T_HRD: begin
                // H und gs über den Leseport (Latenz 1)
                if (hr >= 1) begin
                    chk(K_WP, s18(h_re), O_H + 2 * (hr - 1));
                    chk(K_WP, s18(h_im), O_H + 2 * (hr - 1) + 1);
                    chk(K_WP, {47'd0, h_gs}, O_GS + (hr - 1));
                end
                if (hr == 44) begin
                    adel = (stoer != 0) ? (rz[7:0] + 1) : 20;
                    ts <= T_ADEL;
                end else begin
                    h_addr <= h_addr + 6'd1;
                    hr = hr + 1;
                end
            end
            T_ADEL: begin
                if (a_gegeben != 0) begin
                    ts <= T_KOUT;
                end else if (adel == 0) begin
                    a_valid  <= 1'b1;
                    a_in     <= $signed(slots[16 * cur_s + 12][17:0]);
                    a_gegeben = 1;
                    t_a       = zyk - ta;
                    ts <= T_KOUT;
                end else begin
                    adel = adel - 1;
                end
            end
            T_KOUT: begin
                if (kout_da != 0)
                    ts <= T_END;
            end
            T_END: begin
                // Kontextspeicher nach dem Schlitz = Kontext aus des Modells
                for (k = 0; k < 22; k = k + 1) begin
                    chk(K_KHG, s18(ctxmem[k][35:18]), O_KHG + 2 * k);
                    chk(K_KHG, s18(ctxmem[k][17:0]), O_KHG + 2 * k + 1);
                end
                // Zahl der Ereignisse
                bed(K_PROT, cnt_raw == 64, 10);
                bed(K_PROT, cnt_fft == 64, 11);
                bed(K_PROT, cnt_y == 44, 12);
                bed(K_PROT, cnt_hg == 22, 13);
                bed(K_PROT, cnt_khg == 22, 14);
                bed(K_PROT, cnt_dth == 1, 15);
                bed(K_PROT, cnt_hgv == 1, 16);
                bed(K_PROT, cnt_wd == 1, 17);
                bed(K_PROT, kout_da == 1, 18);
                for (k = 0; k < 15; k = k + 1)
                    bed(K_PROT, cnt_b[k] == 1, 20 + k);
                bed(K_PROT, cnt_w[0] == 22 && cnt_w[1] == 44 && cnt_w[2] == 44 && cnt_w[3] == 44 && cnt_w[4] == 1, 40);
                bed(K_PROT, !r_busy && !w_busy && job_ready && w_ready, 41);
                $fdisplay(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                          slots[16 * cur_s + 13], (slots[16 * cur_s + 4] == 0) ? 1 : 0,
                          (slots[16 * cur_s + 10] != 0 && slots[16 * cur_s + 4] != 0) ? 1 : 0,
                          t_rawjob, t_rawlast, t_rawdone, t_c, t_dth, t_fftjob, t_fftlast, t_pgpu, t_ct, t_pt, t_dr,
                          t_nn, t_ph, t_wahl, t_wdone, t_a, t_kout, a_frueh);
                cur_s = cur_s + 1;
                ts <= T_NEXT;
            end
            default: ;
            endcase

            // -------------------------------------------------------- Wachhund
            if (ts != T_FERTIG && zyk - letzt > WD_TAKTE) begin
                $display("WACHHUND: Schlitz %0d hängt im Zustand %0d", cur_s, ts);
                bed(K_PROT, 1'b0, 99);
                ts   <= T_FERTIG;
                ende <= 1'b1;
            end
        end
    end

    // ================================================================ Start und Summe
    reg ok;
    integer gesamt, gfehl;
    initial begin
        if (!$value$plusargs("slots=%s", f_slots)) f_slots = 0;
        if (!$value$plusargs("strom=%s", f_strom)) f_strom = 0;
        if (!$value$plusargs("kin=%s", f_kin))     f_kin   = 0;
        if (!$value$plusargs("soll=%s", f_soll))   f_soll  = 0;
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = 0;
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = 0;
        if (!$value$plusargs("nslot=%d", nslot))   nslot   = 0;
        if (!$value$plusargs("cps=%d", cps))       cps     = 128;
        if (!$value$plusargs("stoer=%d", stoer))   stoer   = 0;
        if (!$value$plusargs("seed=%d", seed))     seed    = 1;
        $readmemh(f_slots, slots);
        $readmemh(f_strom, strom);
        $readmemh(f_kin, kin);
        $readmemh(f_soll, soll);
        rz = 32'h9e3779b9 ^ (seed * 7 + 3);
        for (i = 0; i < NK; i = i + 1) begin
            nchk[i]  = 0;
            nfail[i] = 0;
            erst[i]  = -1;
        end
        nmeld = 0;
        fd = $fopen(f_rpt, "w");
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (5) @(posedge clk);
        $fclose(fd);
        gesamt = 0;
        gfehl  = 0;
        for (i = 0; i < NK; i = i + 1) begin
            gesamt = gesamt + nchk[i];
            gfehl  = gfehl + nfail[i];
        end
        ok = (cur_s == nslot) && (gfehl == 0) && (nchk[K_ROH] > 0) && (nchk[K_WP] > 0);
        fd = $fopen(f_sum, "w");
        $fdisplay(fd, "NG_TB_SIM %s slots=%0d/%0d werte=%0d fehler=%0d roh=%0d/%0d fft=%0d/%0d lader=%0d/%0d y0=%0d/%0d hg=%0d/%0d beob=%0d/%0d dtheta=%0d/%0d erg=%0d/%0d khg=%0d/%0d ktx=%0d/%0d wiener=%0d/%0d wport=%0d/%0d prot=%0d/%0d erst=%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d,%0d cq_warte=%0d ca_warte=%0d fremd=%0d a_frueh=%0d kette=%0d takte=%0d",
                  ok ? "PASS" : "FAIL", cur_s, nslot, gesamt, gfehl,
                  nchk[0], nfail[0], nchk[1], nfail[1], nchk[2], nfail[2], nchk[3], nfail[3], nchk[4], nfail[4],
                  nchk[5], nfail[5], nchk[6], nfail[6], nchk[7], nfail[7], nchk[8], nfail[8], nchk[9], nfail[9],
                  nchk[10], nfail[10], nchk[11], nfail[11], nchk[12], nfail[12],
                  erst[0], erst[1], erst[2], erst[3], erst[4], erst[5], erst[6], erst[7], erst[8], erst[9], erst[10],
                  erst[11], erst[12], cq_warte, ca_warte, dm_auftr, n_frueh, n_kette, zyk);
        $fclose(fd);
        $display("NG_TB_SIM %s slots=%0d/%0d werte=%0d fehler=%0d takte=%0d", ok ? "PASS" : "FAIL", cur_s, nslot,
                 gesamt, gfehl, zyk);
        $finish;
    end
endmodule

`default_nettype wire
