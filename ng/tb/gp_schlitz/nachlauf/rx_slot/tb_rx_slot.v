// tb_rx_slot.v - Prüfstand für ng/rtl/ng_rx_slot.v (ganzer Empfänger des HNAP-NG-Datenschlitzes; Verilator --binary --timing)
//
// Der Abtaststrom aller Schlitze eines Laufs wird lückenlos und im echten Zeitmaß eingespeist: ein Abtastwert alle
// cps Takte (cps = 128 = CPS_MIN aus fpga/docs/ARCHITEKTUR.md:354) bzw. im Wechsel 390/391 Takte (100 MHz, 256 kS/s),
// t_abs läuft ab +t0 durch (auch über den 32-bit-Umlauf). Der Prüfstand spielt die Schlitzsteuerung (Auftrag
// „Schlitz beginnt bei Abtastnummer n mit Stufe s", sobald der Strom den Auftragszeitpunkt erreicht), den
// Kontextspeicher (22 × 36 bit, Latenz 1; Skalare in Registern) und den Leser des Softwertpuffers (sb_idx aufsteigend
// wie ng_ldpc_dec, danach r_frei). Verglichen wird Bit für Bit mit den Sollwerten aus ng/sim/schlitz_fest.py
// (run_rx_slot.py): Rohfenster, FFT-Ausgang aller 14 Symbole, Blockexponenten, alle Zwischenwerte von ng_ref_est,
// ng_wiener, ng_eq, ng_demap_ml (Beobachtungsausgänge, BEOB = 1, über Hierarchienamen), Schreibstrom und Leseseite des
// Softwertpuffers, Kontext aus (Skalare und hg'), Messwerte.
//
// Dateien (run_rx_slot.py schreibt sie nach build/<satz>/):
//   +slots=  je Schlitz NSL = 32 Worte (16 Stellen): 0 Stufe, 1 Qm, 2 E, 3 n0 (Index des Schlitzbeginns in strom.hex),
//            4 mitteln, 5 sh_max, 6 gerade, 7 komplex, 8 ktx_n, 9 ktx_dtheta, 10 ktx_e, 11 ktx_nn, 12 ktx_cfr,
//            13 ktx_cfi, 14 Kette (1: Kontext ein = Kontext aus des Prüflings im vorigen Schlitz samt dem von ihm
//            beschriebenen Kontextspeicher; die Worte 8–13 und kin.hex werden dann nicht benutzt), 15 erwarteter
//            Fehler (0 keiner; 1 Fensterfehler: nur Ablauf geprüft, keine Werte, keine Softwerte; 2 Rückstau:
//            Referenzteil geprüft, kein Auftrag an ng_eq, keine Softwerte; 3 kein Ergebnis: der Schlitz geht durch
//            den Reset mitten im Schlitz verloren oder hat die Stufe 15 – dann job_err), 16 Auftragszeit (Index in strom.hex,
//            ab dem job_valid anliegt), 17 Nummer (Bericht), 18 … 31 frei
//   +strom=  Abtastwerte {I16, Q16} (8 Stellen), ein Strom für den ganzen Lauf
//   +kin=    je Schlitz 22 Worte {Re18, Im18} (9 Stellen): hg des Kontexts ein
//   +soll=   je Schlitz NS = 13 920 Worte (16 Stellen): 0 … 823 Referenzteil (Aufbau wie ng/tb/ref_est), 824 … 13 055
//            Entzerrer und Demapper (Aufbau wie ng/tb/eq_demap), 13 056 … FFT-Ausgang der Datensymbole {re24, im24}
//            (13 × 64), 13 888 … 13 901 e_s der 14 Fenster, 13 902 … 13 904 snr_s, snr_n, snr_e
//   +nslot= +nstrom= +cps=N (0 = 390/391) +t0=H (Abtastnummer des ersten Stromwerts, 32 bit, hexadezimal) +seed=N
//   +stoer=1  fremde Auftraggeber mit Vorrang an Lader, CORDIC und Teiler (zufällig), zufällige Wartezeit an deren
//            Ausgängen
//   +lesestop=A +lesestart=B  der Leser beginnt keine Bank, solange der Strom zwischen den Indizes A und B steht
//            (Rückstau am Softwertpuffer)
//   +rstidx=N  mit dem Abtastwert N des Stroms bekommt der Prüfling für 4 Takte rst (Reset mitten im Schlitz);
//            der Prüfstand läuft weiter (0 = kein Reset)
//   +rpt=    Zeitbericht je Schlitz (Zeile "T ...", Spalten siehe $fwrite unten)
//   +sum=    Summenzeile "NG_TB_SIM PASS|FAIL ..." mit Prüfzahl/Fehlern/erstem Schlitz je Art (k0 … k29)
`timescale 1ns/1ps
`default_nettype none

module tb_rx_slot;
    parameter SIN_FILE  = "sin1024.hex";
    parameter TW_FILE   = "twiddle64.hex";
    parameter REF_FILE  = "schlitz_ref.hex";
    parameter VT_FILE   = "schlitz_vt.hex";
    parameter V_FILE    = "schlitz_v.hex";
    parameter W64_FILE  = "schlitz_w64.hex";
    parameter PIL_FILE  = "schlitz_pilot.hex";
    parameter AB2_FILE  = "schlitz_ab2.hex";
    parameter AB4_FILE  = "schlitz_ab4.hex";
    parameter AB6_FILE  = "schlitz_ab6.hex";
    parameter AB8_FILE  = "schlitz_ab8.hex";
    parameter MAXSLOT   = 256;
    parameter MAXSTROM  = 600000;
    parameter NSL       = 32;
    parameter NS        = 13920;
    parameter WD_TAKTE  = 2000000;

    // Aufbau eines Soll-Datensatzes
    localparam B_EQ = 824, B_X = 13056;
    // Referenzteil (wie tb_ref_est.v)
    localparam O_ROH = 40, O_FFT = 168, O_Y0 = 296, O_HG = 384, O_HGP = 472, O_HP = 516, O_H = 604,
               O_GK = 692, O_GS = 736, O_KHG = 780;
    // Entzerrer und Demapper (wie tb_eq_demap.v), ab B_EQ
    localparam O_Y = 0, O_Z = 572, O_ZEL = 1144, O_ZP = 1664, O_TH = 1677, O_REST = 1690, O_PHI = 1703, O_C = 1716,
               O_ZR = 1729, O_U = 1742, O_D = 1755, O_PU = 1768, O_GA = 1781, O_GG = 1794, O_EQ = 1807, O_XY = 1828,
               O_G = 2348, O_HA = 2868, O_SW = 3388, O_SE = 7548;
    // FFT-Ausgang der Datensymbole, Blockexponenten, Mantissen
    localparam O_XD = 0, O_EXP = 832, O_SNR = 846;
    // Prüfarten
    localparam K_ROH = 0, K_FFT = 1, K_LD = 2, K_Y0 = 3, K_HG = 4, K_BEOB = 5, K_DTH = 6, K_ERG = 7, K_KHG = 8,
               K_KTX = 9, K_WB = 10, K_MESS = 11, K_Y = 12, K_Z = 13, K_ZEL = 14, K_ZP = 15, K_TH = 16, K_E1 = 17,
               K_EQ = 18, K_A = 19, K_XY = 20, K_G = 21, K_HA = 22, K_SW = 23, K_SE = 24, K_PROT = 25, K_FEHL = 26,
               NK = 27;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0] slots [0:NSL*MAXSLOT-1];
    reg [31:0] strom [0:MAXSTROM-1];
    reg [35:0] kin   [0:22*MAXSLOT-1];
    reg [63:0] soll  [0:NS*MAXSLOT-1];
    reg [1023:0] f_slots, f_strom, f_kin, f_soll, f_rpt, f_sum;
    integer nslot, nstrom, cps, stoer, seed, lesestop, lesestart, rstidx;
    reg  [2:0] rst_m;                       // Reset des Prüflings mitten im Lauf
    wire       rst_dut = rst || (rst_m != 3'd0);
    reg [31:0] t0;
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
    function [63:0] s32;  input [31:0] v; s32 = {{32{v[31]}}, v}; endfunction
    function [63:0] s24;  input [23:0] v; s24 = {{40{v[23]}}, v}; endfunction
    function [63:0] s19;  input [18:0] v; s19 = {{45{v[18]}}, v}; endfunction
    function [63:0] s18;  input [17:0] v; s18 = {{46{v[17]}}, v}; endfunction
    function [63:0] s9;   input [8:0]  v; s9  = {{55{v[8]}}, v};  endfunction
    function [63:0] p18;  input [17:0] a; input [17:0] b; p18 = {28'd0, a, b}; endfunction

    // ================================================================ Prüfling
    reg                smp_stb;
    reg  [31:0]        t_abs;
    reg  signed [15:0] rx_i, rx_q;
    reg                job_valid;
    wire               job_ready, job_err;
    reg  [31:0]        jq;                  // nächster Schlitzauftrag; speist Eingänge des Prüflings, deshalb nur
                                            // nichtblockierend geändert (kein Wettlauf mit dessen Taktflanke)
    wire [63:0]        j_stufe = slots[NSL * jq + 0];
    wire               j_kette = slots[NSL * jq + 14][0];
    reg  [3:0]         pk_n, pk_e;          // Kontext aus des vorigen Schlitzes (Prüfling)
    reg  [31:0]        pk_dth;
    reg  [39:0]        pk_nn;
    reg  [23:0]        pk_cfr, pk_cfi;
    wire [3:0]         k_n   = j_kette ? pk_n   : slots[NSL * jq + 8][3:0];
    wire [31:0]        k_dth = j_kette ? pk_dth : slots[NSL * jq + 9][31:0];
    wire [3:0]         k_e   = j_kette ? pk_e   : slots[NSL * jq + 10][3:0];
    wire [39:0]        k_nn  = j_kette ? pk_nn  : slots[NSL * jq + 11][39:0];
    wire [23:0]        k_cfr = j_kette ? pk_cfr : slots[NSL * jq + 12][23:0];
    wire [23:0]        k_cfi = j_kette ? pk_cfi : slots[NSL * jq + 13][23:0];
    wire               kin_rd, kout_we, kout_valid, slot_akt, mess_valid;
    wire [4:0]         kin_addr, kout_addr;
    reg  [35:0]        kin_q;
    wire [35:0]        kout_hg;
    wire [3:0]         kout_n, kout_e;
    wire [31:0]        kout_dtheta;
    wire [39:0]        kout_nn;
    wire signed [23:0] kout_cfr, kout_cfi;
    wire [7:0]         slot_kenn, mess_kenn, r_kenn;
    wire [3:0]         mess_stufe, mess_eref, r_stufe;
    wire signed [8:0]  mess_tau8;
    wire [31:0]        mess_dtheta;
    wire signed [17:0] mess_a;
    wire [39:0]        mess_pg, mess_pu, mess_ph, mess_nn;
    wire [15:0]        mess_snr_s, mess_snr_n;
    wire [4:0]         mess_snr_e;
    wire [1:0]         mess_wahl, mess_sh, mess_fehl;
    wire               mess_verloren;
    wire               r_valid, sb_valid;
    reg                sb_re, r_frei;
    reg  [12:0]        sb_idx;
    wire [5:0]         sb_data;
    // fremde Auftraggeber
    reg                x_ld_valid, x_ld_fft, x_ld_mix_en;
    wire               x_ld_ready, x_ld_done, x_fft_done, x_raw_valid, x_fft_valid;
    reg  [31:0]        x_ld_end, x_ld_theta, x_ld_dtheta;
    wire [5:0]         lo_idx, fft_idx;
    wire signed [23:0] lo_re, lo_im, fft_re, fft_im;
    wire [37:0]        ld_res_energy;
    wire [3:0]         ld_res_exp;
    wire               ld_res_ok;
    wire [31:0]        ld_res_theta_next, rb_t_wr;
    reg                x_cq_valid, x_cq_mode, x_ca_ready;
    wire               x_cq_ready, x_ca_valid;
    reg  signed [23:0] x_cq_x, x_cq_y;
    reg  signed [17:0] x_cq_angle;
    wire               cor_out_mode, cor_out_zero;
    wire [3:0]         cor_out_tag;
    wire signed [17:0] cor_out_phase;
    wire [24:0]        cor_out_mag;
    wire [27:0]        cor_out_mag_m;
    wire [4:0]         cor_out_exp;
    wire signed [24:0] cor_out_xr, cor_out_yr;
    reg                x_dq_valid, x_da_ready;
    wire               x_dq_ready, x_da_valid;
    reg  [23:0]        x_dq_n, x_dq_d;
    wire [23:0]        div_out_q, div_out_r;
    wire               div_out_ovf, div_out_dbz;
    wire [3:0]         div_out_tag;
    wire               busy;
    wire [6:0]         err_vec;

    ng_rx_slot #(.SIN_FILE(SIN_FILE), .TW_FILE(TW_FILE), .REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .V_FILE(V_FILE),
                 .W64_FILE(W64_FILE), .PIL_FILE(PIL_FILE), .AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE),
                 .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .KW(8), .STAU(128), .BEOB(1)) dut (
        .clk(clk), .rst(rst_dut),
        .smp_stb(smp_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),
        .job_valid(job_valid), .job_ready(job_ready), .job_n0(t0 + slots[NSL * jq + 3][31:0]),
        .job_stufe(j_stufe[3:0]), .job_kenn(jq[7:0]), .job_mitteln(slots[NSL * jq + 4][0]),
        .job_sh_max(slots[NSL * jq + 5][1:0]), .job_gerade(slots[NSL * jq + 6][0]),
        .job_komplex(slots[NSL * jq + 7][0]), .job_err(job_err),
        .ktx_n(k_n), .ktx_dtheta(k_dth), .ktx_e(k_e), .ktx_nn(k_nn), .ktx_cfr($signed(k_cfr)),
        .ktx_cfi($signed(k_cfi)), .kin_rd(kin_rd), .kin_addr(kin_addr), .kin_hg(kin_q),
        .kout_we(kout_we), .kout_addr(kout_addr), .kout_hg(kout_hg), .kout_valid(kout_valid), .kout_n(kout_n),
        .kout_dtheta(kout_dtheta), .kout_e(kout_e), .kout_nn(kout_nn), .kout_cfr(kout_cfr), .kout_cfi(kout_cfi),
        .slot_akt(slot_akt), .slot_kenn(slot_kenn),
        .mess_valid(mess_valid), .mess_kenn(mess_kenn), .mess_stufe(mess_stufe), .mess_tau8(mess_tau8),
        .mess_dtheta(mess_dtheta), .mess_a(mess_a), .mess_pg(mess_pg), .mess_pu(mess_pu), .mess_ph(mess_ph),
        .mess_nn(mess_nn), .mess_snr_s(mess_snr_s), .mess_snr_n(mess_snr_n), .mess_snr_e(mess_snr_e),
        .mess_wahl(mess_wahl), .mess_sh(mess_sh), .mess_verloren(mess_verloren), .mess_eref(mess_eref),
        .mess_fehl(mess_fehl),
        .r_valid(r_valid), .r_stufe(r_stufe), .r_kenn(r_kenn), .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid),
        .sb_data(sb_data), .r_frei(r_frei),
        .x_ld_valid(x_ld_valid), .x_ld_ready(x_ld_ready), .x_ld_end(x_ld_end), .x_ld_fft(x_ld_fft), .x_ld_norm(1'b1),
        .x_ld_mix_en(x_ld_mix_en), .x_ld_from_en(1'b0), .x_ld_mix_from(32'd0), .x_ld_nref(x_ld_end),
        .x_ld_theta(x_ld_theta), .x_ld_dtheta(x_ld_dtheta), .x_ld_done(x_ld_done), .x_fft_done(x_fft_done),
        .x_raw_valid(x_raw_valid), .x_fft_valid(x_fft_valid), .lo_idx(lo_idx), .lo_re(lo_re), .lo_im(lo_im),
        .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im), .ld_res_energy(ld_res_energy),
        .ld_res_exp(ld_res_exp), .ld_res_ok(ld_res_ok), .ld_res_theta_next(ld_res_theta_next), .rb_t_wr(rb_t_wr),
        .x_cq_valid(x_cq_valid), .x_cq_ready(x_cq_ready), .x_cq_mode(x_cq_mode), .x_cq_x(x_cq_x), .x_cq_y(x_cq_y),
        .x_cq_angle(x_cq_angle), .x_cq_tag(4'd1), .x_ca_valid(x_ca_valid), .x_ca_ready(x_ca_ready),
        .cor_out_mode(cor_out_mode), .cor_out_tag(cor_out_tag), .cor_out_phase(cor_out_phase),
        .cor_out_mag(cor_out_mag), .cor_out_mag_m(cor_out_mag_m), .cor_out_exp(cor_out_exp),
        .cor_out_zero(cor_out_zero), .cor_out_xr(cor_out_xr), .cor_out_yr(cor_out_yr),
        .x_dq_valid(x_dq_valid), .x_dq_ready(x_dq_ready), .x_dq_n(x_dq_n), .x_dq_d(x_dq_d), .x_dq_tag(4'd2),
        .x_da_valid(x_da_valid), .x_da_ready(x_da_ready), .div_out_q(div_out_q), .div_out_r(div_out_r),
        .div_out_ovf(div_out_ovf), .div_out_dbz(div_out_dbz), .div_out_tag(div_out_tag),
        .busy(busy), .err_vec(err_vec)
    );

    // Kontextspeicher (außerhalb des Prüflings; Lesen mit Latenz 1)
    reg [35:0] ctxmem [0:31];

    // ================================================================ Prüfzähler
    integer nchk  [0:NK-1];
    integer nfail [0:NK-1];
    integer erst  [0:NK-1];
    integer nmeld;
    integer zyk;
    reg  [1:0] erw [0:MAXSLOT-1];           // erwarteter Fehler je Schlitz

    task chk;
        input integer kat;
        input integer sl;
        input [63:0]  ist;
        input integer pos;                  // Wortnummer im Soll-Datensatz
        begin
            if (erw[sl] != 2'd1) begin
                nchk[kat] = nchk[kat] + 1;
                if (ist !== soll[NS * sl + pos]) begin
                    nfail[kat] = nfail[kat] + 1;
                    if (erst[kat] < 0)
                        erst[kat] = sl;
                    if (nmeld < 80) begin
                        $display("FEHL Art %0d Schlitz %0d Wort %0d: ist %h soll %h (Takt %0d)", kat, sl, pos, ist,
                                 soll[NS * sl + pos], zyk);
                        nmeld = nmeld + 1;
                    end
                end
            end
        end
    endtask

    task bed;                               // Bedingung
        input integer kat;
        input integer sl;
        input         ok;
        input integer was;
        begin
            nchk[kat] = nchk[kat] + 1;
            if (!ok) begin
                nfail[kat] = nfail[kat] + 1;
                if (erst[kat] < 0)
                    erst[kat] = sl;
                if (nmeld < 80) begin
                    $display("FEHL Art %0d Schlitz %0d Bedingung %0d (Takt %0d)", kat, sl, was, zyk);
                    nmeld = nmeld + 1;
                end
            end
        end
    endtask

    // Beobachtungscode von ng_ref_est → Soll-Wort (a, b; −1 = keins)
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

    // ================================================================ Zustand des Prüfstands
    integer     fi, fed, cps_cnt;
    reg         alt;
    reg         ende;
    reg         fehl_err;
    reg  [31:0] rz;
    integer     s_ref, s_eq, s_dm;          // Schlitz im Referenzteil, in ng_eq, im Demapper
    integer     wq, ws;                     // nächstes Fensterende: Schlitz, Symbol
    integer     n_kout, n_gel, n_soll_gel, n_soll_kout, n_kette, n_joberr, letzt;
    integer     cq_warte, x_cor, x_div, x_ldn, x_ldfft, x_rawc, x_fftc, x_gleich;
    reg         x_ld_run;
    reg         x_ld_isfft;
    integer     x_gap;
    // Ereigniszähler je Schlitz
    integer     cnt_raw [0:MAXSLOT-1];
    integer     cnt_fft [0:MAXSLOT-1];
    integer     cnt_ld  [0:MAXSLOT-1];
    integer     cnt_y0  [0:MAXSLOT-1];
    integer     cnt_hg  [0:MAXSLOT-1];
    integer     cnt_rb  [0:MAXSLOT-1];
    integer     cnt_wb  [0:MAXSLOT-1];
    integer     cnt_khg [0:MAXSLOT-1];
    integer     cnt_kv  [0:MAXSLOT-1];
    integer     cnt_ea  [0:MAXSLOT-1];      // Aufträge an ng_eq
    integer     cnt_y   [0:MAXSLOT-1];
    integer     cnt_z   [0:MAXSLOT-1];
    integer     cnt_k   [0:MAXSLOT-1];
    integer     cnt_f   [0:MAXSLOT-1];
    integer     cnt_a   [0:MAXSLOT-1];
    integer     cnt_xy  [0:MAXSLOT-1];
    integer     cnt_h   [0:MAXSLOT-1];
    integer     cnt_w   [0:MAXSLOT-1];
    integer     cnt_cm  [0:MAXSLOT-1];      // w_commit am Softwertpuffer angekommen
    integer     cnt_r   [0:MAXSLOT-1];
    // Zeiten (Takt zyk)
    integer     tsy    [0:14*MAXSLOT-1];    // Fenster des Symbols s vollständig (smp_stb des letzten Fensterwerts)
    integer     tend   [0:MAXSLOT-1];       // letzter Abtastwert des Schlitzes (n0 + 951)
    integer     t_job  [0:MAXSLOT-1];
    integer     t_ld   [0:15*MAXSLOT-1];    // Annahme des Ladeauftrags (0 Rohfenster, 1 … 14 Symbol s = k − 1)
    integer     t_fl   [0:14*MAXSLOT-1];    // letzter FFT-Wert des Symbols s
    integer     t_th   [0:13*MAXSLOT-1];    // θ_m
    integer     t_dth  [0:MAXSLOT-1];
    integer     t_hg   [0:MAXSLOT-1];
    integer     t_wd   [0:MAXSLOT-1];
    integer     t_ea   [0:MAXSLOT-1];
    integer     t_a    [0:MAXSLOT-1];
    integer     t_ko   [0:MAXSLOT-1];
    integer     t_dn   [0:MAXSLOT-1];
    integer     t_cm   [0:MAXSLOT-1];
    integer     t_gl   [0:MAXSLOT-1];
    integer     alter  [0:MAXSLOT-1];       // größtes Alter eines Fensters bei der Annahme des Ladeauftrags
    integer     dmw    [0:MAXSLOT-1];       // Wartetakte des Demappers auf eine freie Bank
    integer     ldk;                        // laufender Ladeauftrag des Schlitzes (0 … 14)
    integer     k, sb, pos, q;
    reg  [63:0] wv;

    // Leser des Softwertpuffers
    localparam [1:0] L_IDLE = 2'd0, L_RUN = 2'd1, L_FREI = 2'd2;
    reg  [1:0]  ls;
    integer     sl_rd, rd_e, rd_n, rd_ant, offen;
    integer     qi [0:15];
    integer     qt [0:15];
    integer     q_wr, q_rd;

    always @(posedge clk) begin
        if (rst) begin
            smp_stb    <= 1'b0;
            job_valid  <= 1'b0;
            sb_re      <= 1'b0;
            r_frei     <= 1'b0;
            x_ld_valid <= 1'b0;
            x_cq_valid <= 1'b0;
            x_ca_ready <= 1'b1;
            x_dq_valid <= 1'b0;
            x_da_ready <= 1'b1;
            x_ld_run   <= 1'b0;
            ls         <= L_IDLE;
            ende       <= 1'b0;
            fehl_err   <= 1'b0;
            zyk     = 0;
            fi      = 0;
            fed     = -1;
            cps_cnt = 7;
            alt     = 1'b0;
            jq      <= 32'd0;
            s_ref   = 0;
            s_eq    = 0;
            s_dm    = 0;
            wq      = 0;
            ws      = 0;
            ldk     = 0;
            n_kout  = 0;
            n_gel   = 0;
            n_kette = 0;
            n_joberr = 0;
            letzt   = 0;
            rst_m   <= 3'd0;
            cq_warte = 0; x_cor = 0; x_div = 0; x_ldn = 0; x_ldfft = 0; x_rawc = 0; x_fftc = 0; x_gleich = 0; x_gap = 500;
            q_wr = 0; q_rd = 0; offen = 0;
        end else begin
            zyk = zyk + 1;
            rz  = xs(rz);
            smp_stb <= 1'b0;
            sb_re   <= 1'b0;
            r_frei  <= 1'b0;
            if (kin_rd)
                kin_q <= ctxmem[kin_addr];
            if (kout_we)
                ctxmem[kout_addr] <= kout_hg;

            // -------------------------------------------------------- Abtaststrom im echten Zeitmaß
            if (cps_cnt == 0) begin
                if (fi < nstrom) begin
                    smp_stb <= 1'b1;
                    t_abs   <= t0 + fi;
                    rx_i    <= $signed(strom[fi][31:16]);
                    rx_q    <= $signed(strom[fi][15:0]);
                    fed     = fi;
                    fi      = fi + 1;
                end
                cps_cnt = ((cps != 0) ? cps : (alt ? 391 : 390)) - 1;
                alt     = ~alt;
            end else begin
                cps_cnt = cps_cnt - 1;
            end
            // Reset des Prüflings mitten im Schlitz: 4 Takte; der Leser des Prüfstands beginnt neu
            if (rst_m != 3'd0)
                rst_m <= rst_m - 3'd1;
            if (smp_stb && rstidx != 0 && {32'd0, t_abs - t0} == rstidx) begin
                rst_m <= 3'd4;
                ls    <= L_IDLE;
                q_rd  = q_wr;
                offen = 0;
            end
            // Fensterenden und Schlitzende (im Takt, in dem smp_stb den Wert anlegt)
            while (wq < nslot && erw[wq] == 2'd3)
                wq = wq + 1;
            if (smp_stb && wq < nslot) begin
                if ({32'd0, t_abs - t0} == slots[NSL * wq + 3] + 68 * ws + 65) begin
                    tsy[14 * wq + ws] = zyk;
                    ws = ws + 1;
                end
                if (ws == 14 && {32'd0, t_abs - t0} == slots[NSL * wq + 3] + 951) begin
                    tend[wq] = zyk;
                    wq = wq + 1;
                    ws = 0;
                end
            end

            // -------------------------------------------------------- Schlitzaufträge
            if (job_valid && job_ready) begin
                job_valid <= 1'b0;
                if (j_kette)
                    n_kette = n_kette + 1;
                else
                    for (k = 0; k < 22; k = k + 1)
                        ctxmem[k] <= kin[22 * jq + k];
                s_ref      = jq;
                t_job[jq]  = zyk;
                ldk        = 0;
                jq         <= jq + 32'd1;
            end else if (!job_valid && $signed(jq) < nslot && fed >= $signed(slots[NSL * jq + 16])) begin
                job_valid <= 1'b1;
            end
            if (job_err) begin                                               // nur bei einem Auftrag mit Stufe 15
                bed(K_FEHL, s_ref, erw[s_ref] == 2'd3 && slots[NSL * s_ref][3:0] == 4'd15, 1);
                n_joberr = n_joberr + 1;
            end

            // -------------------------------------------------------- fremde Auftraggeber (stoer = 1)
            if (dut.r_cq_valid && !dut.r_cq_ready)
                cq_warte = cq_warte + 1;
            if (dut.e_cq_valid && !dut.e_cq_ready)
                cq_warte = cq_warte + 1;
            if (x_cq_valid && x_cq_ready) begin
                x_cq_valid <= 1'b0;
                x_cor = x_cor + 1;
            end else if (!x_cq_valid && stoer != 0 && rz[5:0] == 6'd7) begin
                x_cq_valid <= 1'b1;
                x_cq_mode  <= rz[6];
                x_cq_x     <= $signed({rz[31:10], 2'b01});
                x_cq_y     <= $signed({rz[21:0], 2'b10});
                x_cq_angle <= $signed(rz[17:0]);
            end
            x_ca_ready <= (stoer == 0) || rz[8];
            if (x_ca_valid && x_ca_ready)
                bed(K_PROT, s_ref, cor_out_tag == 4'd1, 2);
            if (x_dq_valid && x_dq_ready) begin
                x_dq_valid <= 1'b0;
                x_div = x_div + 1;
            end else if (!x_dq_valid && stoer != 0 && rz[13:8] == 6'd9) begin
                x_dq_valid <= 1'b1;
                x_dq_n     <= rz[23:0];
                x_dq_d     <= {1'b1, rz[30:8]};
            end
            x_da_ready <= (stoer == 0) || rz[9];
            if (x_da_valid && x_da_ready)
                bed(K_PROT, s_ref, div_out_tag == 4'd2, 3);
            // Lader: fremde Aufträge nach zufälliger Pause, Fenster kurz hinter dem Schreibzeiger; der nächste darf
            // schon anstehen, während der vorige noch läuft (dann stehen fremder und eigener Auftrag zugleich an)
            if (x_ld_valid && x_ld_ready) begin
                x_ld_valid <= 1'b0;
                x_ld_run   <= 1'b1;
                x_ld_isfft <= x_ld_fft;
                x_ldn = x_ldn + 1;
                if (x_ld_fft)
                    x_ldfft = x_ldfft + 1;
                if (dut.i_ld_valid)
                    x_gleich = x_gleich + 1;
            end else if (!x_ld_valid && stoer != 0 && fed > 300
                         && !(n_kout == n_soll_kout && n_gel == n_soll_gel && $signed(jq) == nslot)) begin
                if (x_gap == 0) begin
                    x_ld_valid  <= 1'b1;
                    x_ld_fft    <= rz[3];
                    x_ld_mix_en <= rz[4];
                    x_ld_end    <= rb_t_wr - 32'd1 - {26'd0, rz[10:5]};
                    x_ld_theta  <= {rz[15:0], rz[31:16]};
                    x_ld_dtheta <= {{8{rz[20]}}, rz[20:0], 3'd0};
                    x_gap = {19'd0, rz[30:18]};
                end else
                    x_gap = x_gap - 1;
            end
            if (x_ld_run && !(x_ld_valid && x_ld_ready) && (x_ld_isfft ? x_fft_done : x_ld_done))
                x_ld_run <= 1'b0;
            if (x_raw_valid)
                x_rawc = x_rawc + 1;
            if (x_fft_valid)
                x_fftc = x_fftc + 1;

            // -------------------------------------------------------- Lader, Rohfenster, FFT (eigene Aufträge)
            if (dut.i_ld_fire) begin
                t_ld[15 * s_ref + ldk] = zyk;
                if (!dut.wd_r[31] && $signed(dut.wd_r) > alter[s_ref])
                    alter[s_ref] = dut.wd_r;
                bed(K_PROT, s_ref, !dut.wd_r[31], 4);                           // nie vor dem Fensterende
                ldk = ldk + 1;
            end
            if (dut.i_ld_done) begin
                cnt_ld[s_ref] = cnt_ld[s_ref] + 1;
                bed(K_LD, s_ref, ld_res_ok || erw[s_ref] == 2'd1, 5);
                if (dut.st == 4'd3 || dut.st == 4'd6)
                    chk(K_LD, s_ref, {60'd0, ld_res_exp}, 26);                   // e_ref (auch beim zweiten Laden)
                else
                    chk(K_LD, s_ref, {60'd0, ld_res_exp}, B_X + O_EXP + dut.sym_r);
            end
            if (dut.r_raw_valid) begin
                chk(K_ROH, s_ref, s24(lo_re), O_ROH + 2 * lo_idx);
                chk(K_ROH, s_ref, s24(lo_im), O_ROH + 2 * lo_idx + 1);
                cnt_raw[s_ref] = cnt_raw[s_ref] + 1;
            end
            if (dut.r_fft_valid) begin
                chk(K_FFT, s_ref, s24(fft_re), O_FFT + 2 * fft_idx);
                chk(K_FFT, s_ref, s24(fft_im), O_FFT + 2 * fft_idx + 1);
                cnt_fft[s_ref] = cnt_fft[s_ref] + 1;
                if (fft_idx == 6'd63)
                    t_fl[14 * s_ref] = zyk;
            end
            if (dut.e_fft_valid) begin
                chk(K_FFT, s_ref, {16'd0, fft_re, fft_im}, B_X + O_XD + 64 * (dut.sym_r - 1) + fft_idx);
                cnt_fft[s_ref] = cnt_fft[s_ref] + 1;
                if (fft_idx == 6'd63)
                    t_fl[14 * s_ref + dut.sym_r] = zyk;
            end
            if (dut.i_fft_done)
                bed(K_LD, s_ref, !dut.fft_ovf, 6);

            // -------------------------------------------------------- ng_ref_est, ng_wiener
            if (dut.u_ref.beob_y_valid) begin
                chk(K_Y0, s_ref, s18(dut.u_ref.beob_y_re), O_Y0 + 2 * dut.u_ref.beob_y_idx);
                chk(K_Y0, s_ref, s18(dut.u_ref.beob_y_im), O_Y0 + 2 * dut.u_ref.beob_y_idx + 1);
                cnt_y0[s_ref] = cnt_y0[s_ref] + 1;
            end
            if (dut.u_ref.hgr_valid) begin
                chk(K_HG, s_ref, s19(dut.u_ref.hgr_re), O_HG + 2 * dut.u_ref.hgr_idx);
                chk(K_HG, s_ref, s19(dut.u_ref.hgr_im), O_HG + 2 * dut.u_ref.hgr_idx + 1);
                cnt_hg[s_ref] = cnt_hg[s_ref] + 1;
            end
            if (dut.u_ref.beob_valid) begin
                chk(K_BEOB, s_ref, bwert(dut.u_ref.beob_code, dut.u_ref.beob_a, 1'b0), bpos_a(dut.u_ref.beob_code));
                if (bpos_b(dut.u_ref.beob_code) >= 0)
                    chk(K_BEOB, s_ref, bwert(dut.u_ref.beob_code, dut.u_ref.beob_b, 1'b1), bpos_b(dut.u_ref.beob_code));
                cnt_rb[s_ref] = cnt_rb[s_ref] + 1;
            end
            if (dut.r_dtheta_valid) begin
                chk(K_DTH, s_ref, s32(dut.r_dtheta), 5);
                t_dth[s_ref] = zyk;
            end
            if (dut.r_hg_valid) begin
                chk(K_ERG, s_ref, {62'd0, dut.r_wahl}, 25);
                chk(K_ERG, s_ref, s9(dut.r_tau8), 15);
                chk(K_ERG, s_ref, {24'd0, dut.r_pg}, 10);
                chk(K_ERG, s_ref, {24'd0, dut.r_pu}, 11);
                chk(K_ERG, s_ref, {24'd0, dut.r_ph}, 21);
                chk(K_ERG, s_ref, {24'd0, dut.r_nn}, 20);
                chk(K_ERG, s_ref, {62'd0, dut.r_sh}, 16);
                chk(K_ERG, s_ref, {63'd0, dut.r_verloren}, 9);
                chk(K_ERG, s_ref, {60'd0, dut.r_eref}, 26);
                bed(K_PROT, s_ref, dut.w_job_ready, 7);
                t_hg[s_ref] = zyk;
            end
            if (dut.u_wien.beob_valid) begin
                case (dut.u_wien.beob_code)
                3'd0: begin chk(K_WB, s_ref, s18(dut.u_wien.beob_a[17:0]), O_HGP + 2 * dut.u_wien.beob_idx);
                            chk(K_WB, s_ref, s18(dut.u_wien.beob_b[17:0]), O_HGP + 2 * dut.u_wien.beob_idx + 1); end
                3'd1: begin chk(K_WB, s_ref, s18(dut.u_wien.beob_a[17:0]), O_HP + 2 * dut.u_wien.beob_idx);
                            chk(K_WB, s_ref, s18(dut.u_wien.beob_b[17:0]), O_HP + 2 * dut.u_wien.beob_idx + 1); end
                3'd2: begin chk(K_WB, s_ref, s18(dut.u_wien.beob_a[17:0]), O_H + 2 * dut.u_wien.beob_idx);
                            chk(K_WB, s_ref, s18(dut.u_wien.beob_b[17:0]), O_H + 2 * dut.u_wien.beob_idx + 1); end
                3'd3: begin chk(K_WB, s_ref, {28'd0, dut.u_wien.beob_a}, O_GK + dut.u_wien.beob_idx);
                            chk(K_WB, s_ref, {28'd0, dut.u_wien.beob_b}, O_GS + dut.u_wien.beob_idx); end
                default: begin chk(K_WB, s_ref, {28'd0, dut.u_wien.beob_a}, 27);
                               chk(K_WB, s_ref, {28'd0, dut.u_wien.beob_b}, 28); end
                endcase
                cnt_wb[s_ref] = cnt_wb[s_ref] + 1;
            end
            if (dut.w_done) begin
                chk(K_WB, s_ref, {59'd0, dut.w_nh}, 27);
                chk(K_WB, s_ref, {59'd0, dut.w_sz}, 28);
                t_wd[s_ref] = zyk;
            end
            if (kout_we) begin
                chk(K_KHG, s_ref, s18(kout_hg[35:18]), O_KHG + 2 * kout_addr);
                chk(K_KHG, s_ref, s18(kout_hg[17:0]), O_KHG + 2 * kout_addr + 1);
                cnt_khg[s_ref] = cnt_khg[s_ref] + 1;
            end
            if (kout_valid) begin
                // Kontext aus und Messwerte; bei einem erwarteten Fehler: n = 0, dtheta = ktx_dtheta des Auftrags
                bed(K_MESS, s_ref, mess_valid && mess_kenn == s_ref[7:0] && slot_kenn == s_ref[7:0] && slot_akt
                                   && mess_stufe == slots[NSL * s_ref][3:0], 10);
                bed(K_FEHL, s_ref, mess_fehl == ((erw[s_ref] == 2'd2) ? 2'd2 : {1'b0, erw[s_ref][0]}), 11);
                if (erw[s_ref] != 2'd0) begin
                    bed(K_FEHL, s_ref, kout_n == 4'd0, 12);
                    bed(K_FEHL, s_ref, kout_dtheta == dut.kdth_r, 13);
                    if (erw[s_ref] == 2'd2)
                        bed(K_FEHL, s_ref, mess_a == 18'sd0, 14);
                end else begin
                    chk(K_KTX, s_ref, {60'd0, kout_n}, 29);
                    chk(K_KTX, s_ref, s32(kout_dtheta), 30);
                    chk(K_MESS, s_ref, s18(mess_a), B_EQ + O_EQ + 7);
                end
                chk(K_KTX, s_ref, {60'd0, kout_e}, 31);
                chk(K_KTX, s_ref, {24'd0, kout_nn}, 32);
                chk(K_KTX, s_ref, s24(kout_cfr), 33);
                chk(K_KTX, s_ref, s24(kout_cfi), 34);
                chk(K_MESS, s_ref, s9(mess_tau8), 15);
                chk(K_MESS, s_ref, s32(mess_dtheta), 5);
                chk(K_MESS, s_ref, {24'd0, mess_pg}, 10);
                chk(K_MESS, s_ref, {24'd0, mess_pu}, 11);
                chk(K_MESS, s_ref, {24'd0, mess_ph}, 21);
                chk(K_MESS, s_ref, {24'd0, mess_nn}, 20);
                chk(K_MESS, s_ref, {62'd0, mess_wahl}, 25);
                chk(K_MESS, s_ref, {62'd0, mess_sh}, 16);
                chk(K_MESS, s_ref, {63'd0, mess_verloren}, 9);
                chk(K_MESS, s_ref, {60'd0, mess_eref}, 26);
                chk(K_MESS, s_ref, {48'd0, mess_snr_s}, B_X + O_SNR);
                chk(K_MESS, s_ref, {48'd0, mess_snr_n}, B_X + O_SNR + 1);
                chk(K_MESS, s_ref, {59'd0, mess_snr_e}, B_X + O_SNR + 2);
                // Kontextspeicher nach dem Schlitz = Kontext aus des Modells (hg' ist längst geschrieben)
                for (k = 0; k < 22; k = k + 1) begin
                    chk(K_KHG, s_ref, s18(ctxmem[k][35:18]), O_KHG + 2 * k);
                    chk(K_KHG, s_ref, s18(ctxmem[k][17:0]), O_KHG + 2 * k + 1);
                end
                cnt_kv[s_ref] = cnt_kv[s_ref] + 1;
                t_ko[s_ref] = zyk;
                n_kout = n_kout + 1;
                pk_n   <= kout_n;
                pk_dth <= kout_dtheta;
                pk_e   <= kout_e;
                pk_nn  <= kout_nn;
                pk_cfr <= kout_cfr;
                pk_cfi <= kout_cfi;
            end

            // -------------------------------------------------------- ng_eq
            if (dut.eq_fire) begin
                s_eq = s_ref;
                cnt_ea[s_eq] = cnt_ea[s_eq] + 1;
                t_ea[s_eq] = zyk;
            end
            if (dut.u_eq.by_valid) begin
                chk(K_Y, s_eq, p18(dut.u_eq.by_re, dut.u_eq.by_im), B_EQ + O_Y + 44 * dut.u_eq.by_m + dut.u_eq.by_i);
                cnt_y[s_eq] = cnt_y[s_eq] + 1;
            end
            if (dut.u_eq.bk_valid) begin
                case (dut.u_eq.bk_code)
                3'd0: begin
                    chk(K_Z, s_eq, p18(dut.u_eq.bk_a[17:0], dut.u_eq.bk_b[17:0]),
                        B_EQ + O_Z + 44 * dut.u_eq.bk_m + dut.u_eq.bk_i);
                    if (dut.u_eq.bk_j != 10'd1023)
                        chk(K_ZEL, s_eq, p18(dut.u_eq.bk_a[17:0], dut.u_eq.bk_b[17:0]), B_EQ + O_ZEL + dut.u_eq.bk_j);
                    cnt_z[s_eq] = cnt_z[s_eq] + 1;
                end
                3'd1: chk(K_ZP, s_eq, {26'd0, dut.u_eq.bk_a[18:0], dut.u_eq.bk_b[18:0]}, B_EQ + O_ZP + dut.u_eq.bk_m);
                3'd2: chk(K_E1, s_eq, p18(dut.u_eq.bk_a[17:0], dut.u_eq.bk_b[17:0]), B_EQ + O_ZR + dut.u_eq.bk_m);
                3'd3: chk(K_E1, s_eq, p18(dut.u_eq.bk_a[17:0], dut.u_eq.bk_b[17:0]), B_EQ + O_D + dut.u_eq.bk_m);
                3'd4: chk(K_E1, s_eq, s48(dut.u_eq.bk_a), B_EQ + O_GA + dut.u_eq.bk_m);
                default: chk(K_E1, s_eq, s48(dut.u_eq.bk_a), B_EQ + O_GG + dut.u_eq.bk_m);
                endcase
                if (dut.u_eq.bk_code != 3'd0)
                    cnt_k[s_eq] = cnt_k[s_eq] + 1;
            end
            if (dut.u_eq.bf_valid) begin
                cnt_f[s_eq] = cnt_f[s_eq] + 1;
                case (dut.u_eq.bf_code)
                5'd0: begin
                    chk(K_TH, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_TH + dut.u_eq.bf_m);
                    t_th[13 * s_eq + dut.u_eq.bf_m] = zyk;
                end
                5'd1: chk(K_E1, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_REST + dut.u_eq.bf_m);
                5'd2: chk(K_E1, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_PHI + dut.u_eq.bf_m);
                5'd3: chk(K_E1, s_eq, p18(dut.u_eq.bf_a[17:0], dut.u_eq.bf_b[17:0]), B_EQ + O_C + dut.u_eq.bf_m);
                5'd4: chk(K_E1, s_eq, p18(dut.u_eq.bf_a[17:0], dut.u_eq.bf_b[17:0]), B_EQ + O_U + dut.u_eq.bf_m);
                5'd5: chk(K_E1, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_PU + dut.u_eq.bf_m);
                5'd6: chk(K_E1, s_eq, p18(dut.u_eq.bf_a[17:0], dut.u_eq.bf_b[17:0]), B_EQ + O_D + dut.u_eq.bf_m);
                5'd8: begin chk(K_EQ, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_EQ + 0);
                            chk(K_EQ, s_eq, s48(dut.u_eq.bf_b), B_EQ + O_EQ + 1); end
                5'd9:       chk(K_EQ, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_EQ + 2);
                5'd10, 5'd11, 5'd12, 5'd13, 5'd14, 5'd15, 5'd16, 5'd17, 5'd18: begin
                    chk(K_EQ, s_eq, s48(dut.u_eq.bf_a), B_EQ + O_EQ + 3 + 2 * (dut.u_eq.bf_code - 5'd10));
                    chk(K_EQ, s_eq, s48(dut.u_eq.bf_b), B_EQ + O_EQ + 4 + 2 * (dut.u_eq.bf_code - 5'd10));
                end
                default: bed(K_PROT, s_eq, 1'b0, 20);
                endcase
            end
            if (dut.e_a_valid) begin
                chk(K_A, s_eq, s18(dut.e_a_out), B_EQ + O_EQ + 7);
                cnt_a[s_eq] = cnt_a[s_eq] + 1;
                t_a[s_eq] = zyk;
            end
            if (dut.e_done) begin
                chk(K_A, s_eq, {47'd0, dut.e_o_sm}, B_EQ + O_EQ + 1);
                chk(K_A, s_eq, {58'd0, dut.e_o_shl}, B_EQ + O_EQ + 2);
                bed(K_A, s_eq, dut.e_o_stufe == slots[NSL * s_eq][3:0] && dut.e_o_kenn == s_eq[7:0], 21);
                bed(K_PROT, s_eq, dut.dm_job_ready, 22);
                t_dn[s_eq] = zyk;
                s_dm = s_eq;
            end
            // -------------------------------------------------------- Demapper, Schreibstrom
            if (dut.dm_busy && !dut.w_ready)
                dmw[s_dm] = dmw[s_dm] + 1;
            if (dut.u_dm.bz_valid) begin
                chk(K_XY, s_dm, p18(dut.u_dm.bz_x, dut.u_dm.bz_y), B_EQ + O_XY + dut.u_dm.bz_j);
                chk(K_G, s_dm, {47'd0, dut.u_dm.bz_g}, B_EQ + O_G + dut.u_dm.bz_j);
                cnt_xy[s_dm] = cnt_xy[s_dm] + 1;
            end
            if (dut.u_dm.bh_valid) begin
                wv = soll[NS * s_dm + B_EQ + O_HA + dut.u_dm.bh_j];
                if (erw[s_dm] != 2'd1)
                    bed(K_HA, s_dm, dut.u_dm.bh_h == (dut.u_dm.bh_i[0] ? wv[3:0] : wv[7:4]), 23);
                cnt_h[s_dm] = cnt_h[s_dm] + 1;
            end
            if (dut.w_en) begin
                chk(K_SW, s_dm, {45'd0, dut.w_addr, dut.w_data}, B_EQ + O_SW + cnt_w[s_dm]);
                bed(K_PROT, s_dm, dut.w_ready, 24);
                cnt_w[s_dm] = cnt_w[s_dm] + 1;
            end
            if (dut.w_commit) begin
                t_cm[s_dm] = zyk;
                bed(K_PROT, s_dm, dut.w_stufe == slots[NSL * s_dm][3:0] && dut.w_kenn == s_dm[7:0], 25);
                bed(K_PROT, s_dm, cnt_w[s_dm] == slots[NSL * s_dm + 2], 26);
                bed(K_FEHL, s_dm, dut.dm_drop_r == (erw[s_dm] == 2'd1), 27);    // Fensterfehler: nicht übernommen
                if (!dut.dm_drop_r)
                    cnt_cm[s_dm] = cnt_cm[s_dm] + 1;
            end

            // -------------------------------------------------------- Leser des Softwertpuffers
            if (sb_valid) begin
                bed(K_PROT, sl_rd, q_rd != q_wr && qt[q_rd % 16] + 3 == zyk, 30);
                chk(K_SE, sl_rd, {{58{sb_data[5]}}, sb_data}, B_EQ + O_SE + qi[q_rd % 16]);
                q_rd   = q_rd + 1;
                rd_ant = rd_ant + 1;
                offen  = offen - 1;
            end
            case (ls)
            L_IDLE: begin
                if (r_valid && !(fed >= lesestop && fed < lesestart)) begin
                    sl_rd  = r_kenn;
                    bed(K_PROT, sl_rd, r_stufe == slots[NSL * sl_rd][3:0] && erw[sl_rd] == 2'd0, 31);
                    rd_e   = slots[NSL * sl_rd + 2];
                    rd_n   = 0;
                    rd_ant = 0;
                    ls <= L_RUN;
                end
            end
            L_RUN: begin
                if (rd_n < rd_e && offen < 8) begin
                    sb_re  <= 1'b1;
                    sb_idx <= rd_n[12:0];
                    qi[q_wr % 16] = rd_n;
                    qt[q_wr % 16] = zyk + 1;
                    q_wr  = q_wr + 1;
                    offen = offen + 1;
                    rd_n  = rd_n + 1;
                end
                if (rd_ant == rd_e) begin
                    r_frei <= 1'b1;
                    cnt_r[sl_rd] = rd_ant;
                    t_gl[sl_rd]  = zyk;
                    n_gel = n_gel + 1;
                    ls <= L_FREI;
                end
            end
            default: ls <= L_IDLE;          // L_FREI: die Freigabe wirkt im nächsten Takt
            endcase

            // -------------------------------------------------------- Fehlermerker, Ende
            if (err_vec != 7'd0)
                fehl_err <= 1'b1;
            if (kout_valid || dut.w_en || sb_valid || smp_stb || dut.e_done)
                letzt = zyk;
            if (n_kout == n_soll_kout && n_gel == n_soll_gel && $signed(jq) == nslot && !busy && ls == L_IDLE
                && !job_valid && !x_ld_valid && !x_ld_run && rst_m == 3'd0)
                ende <= 1'b1;
            if (zyk - letzt > WD_TAKTE) begin
                if (!ende)
                    $display("WACHHUND: kein Fortschritt (Schlitz %0d im Ablauf, Zustand %0d)", s_ref, dut.st);
                ende <= 1'b1;
            end
        end
    end

    // ================================================================ Lauf
    integer s, m, nw, nf, v1, v2, v3, v4, v5, ad, n_fehl_erw, n_rueck;
    initial begin
        if (!$value$plusargs("slots=%s", f_slots)) f_slots = "slots.hex";
        if (!$value$plusargs("strom=%s", f_strom)) f_strom = "strom.hex";
        if (!$value$plusargs("kin=%s", f_kin))     f_kin   = "kin.hex";
        if (!$value$plusargs("soll=%s", f_soll))   f_soll  = "soll.hex";
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = "sim.rpt";
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = "sim.sum";
        if (!$value$plusargs("nslot=%d", nslot))   nslot   = 1;
        if (!$value$plusargs("nstrom=%d", nstrom)) nstrom  = 0;
        if (!$value$plusargs("cps=%d", cps))       cps     = 128;
        if (!$value$plusargs("stoer=%d", stoer))   stoer   = 0;
        if (!$value$plusargs("seed=%d", seed))     seed    = 1;
        if (!$value$plusargs("t0=%h", t0))         t0      = 32'd0;
        if (!$value$plusargs("lesestop=%d", lesestop))   lesestop  = 0;
        if (!$value$plusargs("lesestart=%d", lesestart)) lesestart = 0;
        if (!$value$plusargs("rstidx=%d", rstidx))       rstidx    = 0;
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
        n_soll_gel = 0;
        n_soll_kout = 0;
        n_fehl_erw = 0;
        for (i = 0; i < MAXSLOT; i = i + 1) begin
            erw[i] = (i < nslot) ? slots[NSL * i + 15][1:0] : 2'd0;
            if (i < nslot && erw[i] == 2'd0)
                n_soll_gel = n_soll_gel + 1;
            if (i < nslot && erw[i] != 2'd0)
                n_fehl_erw = n_fehl_erw + 1;
            if (i < nslot && erw[i] != 2'd3)
                n_soll_kout = n_soll_kout + 1;
            cnt_raw[i] = 0; cnt_fft[i] = 0; cnt_ld[i] = 0; cnt_y0[i] = 0; cnt_hg[i] = 0; cnt_rb[i] = 0; cnt_wb[i] = 0;
            cnt_khg[i] = 0; cnt_kv[i] = 0; cnt_ea[i] = 0; cnt_y[i] = 0; cnt_z[i] = 0; cnt_k[i] = 0; cnt_f[i] = 0;
            cnt_a[i] = 0; cnt_xy[i] = 0; cnt_h[i] = 0; cnt_w[i] = 0; cnt_cm[i] = 0; cnt_r[i] = 0;
            alter[i] = 0; dmw[i] = 0;
            t_job[i] = 0; tend[i] = 0; t_dth[i] = 0; t_hg[i] = 0; t_wd[i] = 0; t_ea[i] = 0; t_a[i] = 0; t_ko[i] = 0;
            t_dn[i] = 0; t_cm[i] = 0; t_gl[i] = 0;
        end
        for (i = 0; i < 14 * MAXSLOT; i = i + 1) begin
            tsy[i] = 0;
            t_fl[i] = 0;
        end
        for (i = 0; i < 15 * MAXSLOT; i = i + 1)
            t_ld[i] = 0;
        for (i = 0; i < 13 * MAXSLOT; i = i + 1)
            t_th[i] = 0;
        nmeld = 0;
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (5) @(posedge clk);
        // Abschluss: Zahl der Ereignisse je Schlitz
        for (s = 0; s < nslot; s = s + 1) begin
            if (erw[s] == 2'd3) begin
                // verloren (Reset mitten im Schlitz, Stufe 15): kein Kontext aus, nichts im Softwertpuffer
                bed(K_FEHL, s, cnt_kv[s] == 0 && cnt_cm[s] == 0 && cnt_r[s] == 0, 55);
            end else begin
                bed(K_PROT, s, cnt_kv[s] == 1, 40);
                bed(K_PROT, s, cnt_raw[s] == 64 && cnt_y0[s] == 44 && cnt_hg[s] == 22 && cnt_khg[s] == 22, 41);
                bed(K_PROT, s, cnt_rb[s] == 15 && cnt_wb[s] == 155, 42);
                if (erw[s] == 2'd2) begin
                    // Rückstau: nur das Referenzsymbol geladen, kein Auftrag an ng_eq, nichts im Softwertpuffer
                    bed(K_FEHL, s, cnt_ld[s] == 2 && cnt_fft[s] == 64 && cnt_ea[s] == 0 && cnt_y[s] == 0
                                   && cnt_a[s] == 0 && cnt_w[s] == 0 && cnt_cm[s] == 0 && cnt_r[s] == 0, 43);
                end else begin
                    bed(K_PROT, s, cnt_ld[s] == 15 && cnt_fft[s] == 896 && cnt_ea[s] == 1, 44);
                    bed(K_PROT, s, cnt_y[s] == 572 && cnt_z[s] == 572 && cnt_a[s] == 1, 45);
                    bed(K_PROT, s, cnt_f[s] == (slots[NSL * s + 7][0] ? 76 : 102)
                                   && cnt_k[s] == (slots[NSL * s + 7][0] ? 65 : 39), 46);
                    bed(K_PROT, s, cnt_xy[s] == 520 && cnt_h[s] == slots[NSL * s + 2]
                                   && cnt_w[s] == slots[NSL * s + 2], 47);
                    if (erw[s] == 2'd1)
                        bed(K_FEHL, s, cnt_cm[s] == 0 && cnt_r[s] == 0, 48);
                    else
                        bed(K_PROT, s, cnt_cm[s] == 1 && cnt_r[s] == slots[NSL * s + 2], 49);
                end
            end
        end
        bed(K_PROT, 0, n_kout == n_soll_kout && n_gel == n_soll_gel, 50);
        bed(K_PROT, 0, !fehl_err, 51);
        bed(K_PROT, 0, zyk - letzt <= WD_TAKTE, 52);
        bed(K_PROT, 0, x_rawc == 64 * (x_ldn - x_ldfft) && x_fftc == 64 * x_ldfft, 53);
        // Zeitbericht
        fd = $fopen(f_rpt, "w");
        $fwrite(fd, "# T Nr Qm mit kpx erw | job-T0 dth-T0 hg-T0 wdone-T0 eqacc-T0 TS1-T0 | Datensymbole max: ldacc-TS fftlast-TS theta-TS | ref: rawacc-T0 fft0last-T0 | a-TS13 kout-TS13 done-TS13 commit-TS13 dmwarte | commit-Tend gelesen-Tend | Alter max | TSnext-TS13 (0: kein Folgeschlitz)\n");
        n_rueck = 0;
        for (s = 0; s < nslot; s = s + 1) begin
            v1 = 0; v2 = 0; v3 = 0;
            if (erw[s] != 2'd2)
                for (m = 1; m < 14; m = m + 1) begin
                    ad = t_ld[15 * s + m + 1] - tsy[14 * s + m];
                    if (ad > v1) v1 = ad;
                    ad = t_fl[14 * s + m] - tsy[14 * s + m];
                    if (ad > v2) v2 = ad;
                    ad = t_th[13 * s + m - 1] - tsy[14 * s + m];
                    if (ad > v3) v3 = ad;
                end
            v4 = tsy[14 * s + 13];
            v5 = (s + 1 < nslot) ? (tsy[14 * (s + 1) + 1] - v4) : 0;
            if (dmw[s] > 0)
                n_rueck = n_rueck + 1;
            $fwrite(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
                    slots[NSL * s + 17], slots[NSL * s + 1],
                    (slots[NSL * s + 4] != 0 && (slots[NSL * s + 14] != 0 || slots[NSL * s + 8] != 0)) ? 1 : 0,
                    slots[NSL * s + 7], erw[s],
                    t_job[s] - tsy[14 * s], t_dth[s] - tsy[14 * s], t_hg[s] - tsy[14 * s], t_wd[s] - tsy[14 * s],
                    t_ea[s] - tsy[14 * s], tsy[14 * s + 1] - tsy[14 * s],
                    v1, v2, v3,
                    t_ld[15 * s] - tsy[14 * s], t_fl[14 * s] - tsy[14 * s],
                    t_a[s] - v4, t_ko[s] - v4, t_dn[s] - v4, t_cm[s] - v4, dmw[s],
                    t_cm[s] - tend[s], t_gl[s] - tend[s], alter[s], v5);
        end
        $fclose(fd);
        nw = 0; nf = 0;
        for (i = 0; i < NK; i = i + 1) begin
            nw = nw + nchk[i];
            nf = nf + nfail[i];
        end
        fd = $fopen(f_sum, "w");
        $fwrite(fd, "NG_TB_SIM %s werte=%0d fehler=%0d slots=%0d/%0d takte=%0d proben=%0d kette=%0d fehl_erw=%0d cq_warte=%0d fremd_cordic=%0d fremd_div=%0d fremd_lader=%0d fremd_fft=%0d lader_gleich=%0d rueckstau=%0d job_err=%0d",
                (nf == 0 && nw > 0 && n_kout == n_soll_kout) ? "PASS" : "FAIL", nw, nf, n_kout, n_soll_kout, zyk, fi, n_kette,
                n_fehl_erw, cq_warte, x_cor, x_div, x_ldn, x_ldfft, x_gleich, n_rueck, n_joberr);
        for (i = 0; i < NK; i = i + 1)
            $fwrite(fd, " k%0d=%0d/%0d/%0d", i, nchk[i], nfail[i], erst[i]);
        $fwrite(fd, "\n");
        $fclose(fd);
        $display("NG_TB_SIM %s werte=%0d fehler=%0d slots=%0d/%0d takte=%0d",
                 (nf == 0 && nw > 0 && n_kout == n_soll_kout) ? "PASS" : "FAIL", nw, nf, n_kout, n_soll_kout, zyk);
        $finish;
    end
endmodule

`default_nettype wire
