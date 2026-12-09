// tb_eq_demap.v - Prüfstand für ng/rtl/ng_eq.v, ng/rtl/ng_demap_ml.v und ng/rtl/ng_softbuf.v (Verilator --binary --timing)
//
// Kette wie im Empfänger ab dem FFT-Ausgang: Datensymbole (FFT-Ausgang und Blockexponent aus den Vektoren) → ng_eq
// (D1, E1; hnap_cordic und hnap_divu aus fpga/rtl über je einen Arbiter mit fremdem Auftraggeber) → ng_demap_ml
// (E2, E3; Auftrag = done von ng_eq) → ng_softbuf (zwei Bänke) → Leser mit dem Anforderungsmuster von ng_ldpc_dec
// (sb_idx aufsteigend ab 0, höchstens 8 offen, Pausen). Der Leseport von ng_wiener (H, gs; Latenz 1) liegt im
// Prüfstand. Jeder Schlitz: Auftrag an ng_eq, sobald job_ready; 13 Datensymbole mit je exp_valid und 64 FFT-Werten in
// aufeinanderfolgenden Takten.
//
// Dateien (run_eq_demap.py schreibt sie nach build/<lauf>/; Sollwerte aus ng/sim/schlitz_fest.py):
//   +slots=  je Schlitz 16 Worte (16 Stellen): 0 Stufe, 1 Qm, 2 E, 3 e_ref, 4 SZ, 5 nn, 6 PH, 7 gerade, 8 komplex,
//            9 Kennung (= Schlitznummer im Lauf), 10 Nummer (Bericht), 11 … 15 0
//   +ein=    je Schlitz NE = 960 Worte: 0 … 831 FFT-Ausgang der Datensymbole {re24, im24} (Symbol m = 0 … 12, Platz 0 … 63),
//            832 … 844 e_s, 845 … 888 H {re18, im18}, 889 … 932 gs
//   +soll=   je Schlitz NS = 11 708 Worte (Zweierkomplement 64 bit bzw. Paare {re18, im18}; zp als {re19, im19}),
//            Aufbau O_* unten
//   +nslot= +modus=0 (Symbolabstand 8 704 Takte, Leser sofort, ohne Störung) | 1 (dicht, Störung am CORDIC und am
//            Teiler, Leser mit Pausen und zufälliger Verzögerung bis zum Rückstau) +seed=N
//            +zusatz=1 (C3.12): je Auftrag der Formen 2/3 150 Takte nach dem letzten Blocksymbol ein überzähliges
//            Symbol vor done; Soll: nicht aufgenommen, err_fft gesetzt (Bedingung 47), sonst alles wie ohne
//   +rpt=    Zeitbericht je Schlitz;  +sum= Summenzeile "NG_TB_SIM PASS|FAIL ..."
// Mit `define MIT_DEC (Übersetzung mit +define+MIT_DEC) liest statt des Nachbilds der echte Decoder ng_ldpc_dec (H = 8,
// SB_OFFEN = 8, mit ng_ldpc_rom) den Softwertpuffer: Auftrag je voller Bank mit job_stufe = r_stufe, job_rv = 0,
// job_neu = 1, job_platz = 0, job_maxit = 20; verglichen werden zusätzlich die Nutzbytes, Durchläufe und der Merker
// mit ldpc_fest (Soll-Worte ab O_AUS: Durchläufe, Merker, Nutzbytes, an O_AUS + 522 ihre Zahl).
//
// Form 1 „Steuerbereich" (Stufe C, Arbeitspaket C1.9; Rechenvorschrift ng/sim/schlitz_fest.py Kopf „Form 1",
// Funktion steuer_ab_d1): Schlitzwort 11 = job_form (0 Datenschlitz wie bisher, 1 Steuerbereich), 12 = job_maske,
// 13 = job_vorw, 14 = angelegte job_stufe (ng_eq muss bei Form 1 trotzdem Stufe 0 melden). Der Prüfstand gibt bei
// Form 1 nur die gehörten SE in aufsteigender Folge (FFT-Ausgang und e_s an den Plätzen m = SE-Index s der Ein-Worte).
// Soll-Worte wie Form 0 mit m = s (Y, z, Zelle j < 120, zp, φ, c, zr, u, d, γ, Γ, x/y, G, harter Index, Schreibstrom
// 240 Werte, Softwerte an O_SE + i·520 + j); gemeinsame Einzelwerte an ihren Plätzen der Form 0 (mu, s_m, SHL, a,
// PD, nd, S0, S1), alle 29 Felder schlitz_fest.F1_E1_FELDER ab O_F1 (= O_AUS; Form 1 läuft nie mit MIT_DEC).
// Der Demapper rechnet auch hier 520 Zellen in den Softwertpuffer (die Weiche liegt in ng_rx_slot); verglichen werden
// nur die Zellen j < 120. ENTSCHEIDUNG C1.9: Form-1-Schlitze stehen in eigenen Läufen bzw. im Mischlauf; die Läufe der
// Form 0 und ihre Summen- und Zeitzeilen bleiben Zeichen für Zeichen wie im Stand M2. Zeitbericht: je Form-1-Schlitz
// eine Zeile „F ...", je Form-0-Schlitz wie bisher „T ...".
//
// Formen 2 „Systemblock" und 3 „Anfrage" (Meilenstein C3, Arbeitspaket C3.8; Rechenvorschrift ng/sim/schlitz_fest.py
// Kopf „Formen 2 und 3", Funktion block_ab_d1): Schlitzwort 11 = job_form 2 (N = 9 Blocksymbole) oder 3 (N = 4),
// 12 = angelegte job_maske (ohne Wirkung), 13 = job_vorw, 14 = angelegte job_stufe (ng_eq meldet Stufe 0). Der Prüfstand
// gibt die N Blocksymbole in aufsteigender Folge (FFT-Ausgang und e_n an den Plätzen m = n der Ein-Worte). Soll-Worte
// wie Form 1 mit m = n (Y, z, Zelle j < 40·N, zp, φ, c, zr, u, d, γ, Γ, x/y, G, harter Index, Schreibstrom 80·N Werte);
// die 30 Felder schlitz_fest.FB_E1_FELDER ab O_F1 (die 29 der Form 1, dann x0_sat an O_F1 + 29, bf-Kode 30). Verglichen
// werden die Zellen j < 40·N. Zeitbericht: je Auftrag der Formen 2/3 eine Zeile „B ...". Die drei Fehlaufträge vor
// dem ersten Auftrag (nur in Läufen mit Form 1, 2 oder 3) sind seit C3.8: Form 2 mit Stufe 15, Form 3 mit Stufe 15,
// Form 1 mit Maske 0 – bis C2 waren es Form 2 und Form 3 mit Stufe 0 (damals kein Auftrag, heute die Formen 2 und 3).
`timescale 1ns/1ps
`default_nettype none

module tb_eq_demap;
    parameter PIL_FILE  = "schlitz_pilot.hex";
    parameter AB2_FILE  = "schlitz_ab2.hex";
    parameter AB4_FILE  = "schlitz_ab4.hex";
    parameter AB6_FILE  = "schlitz_ab6.hex";
    parameter AB8_FILE  = "schlitz_ab8.hex";
    parameter FORM_FILE = "schlitz_form.hex";
    parameter MAXSLOT   = 128;
    parameter NE        = 960;
    parameter NS        = 12232;
    parameter WD_TAKTE  = 400000;
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";

    localparam O_X = 0, O_EXP = 832, O_HH = 845, O_GS = 889;
    localparam O_Y = 0, O_Z = 572, O_ZEL = 1144, O_ZP = 1664, O_TH = 1677, O_REST = 1690, O_PHI = 1703, O_C = 1716,
               O_ZR = 1729, O_U = 1742, O_D = 1755, O_PU = 1768, O_GA = 1781, O_GG = 1794, O_EQ = 1807, O_XY = 1828,
               O_G = 2348, O_HA = 2868, O_SW = 3388, O_SE = 7548, O_AUS = 11708;
    localparam O_F1 = 11708;                // Form 1: Felder F1_E1_FELDER (Platz von O_AUS)
    // Prüfarten
    localparam K_Y = 0, K_Z = 1, K_ZEL = 2, K_ZP = 3, K_TH = 4, K_REST = 5, K_PHI = 6, K_C = 7, K_ZR = 8, K_U = 9,
               K_D = 10, K_PU = 11, K_GA = 12, K_EQ = 13, K_A = 14, K_XY = 15, K_G = 16, K_HA = 17, K_SW = 18,
               K_SE = 19, K_PROT = 20, K_DEC = 21, NK = 22;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0] slots [0:16*MAXSLOT-1];
    reg [63:0] ein   [0:NE*MAXSLOT-1];
    reg [63:0] soll  [0:NS*MAXSLOT-1];
    reg [1023:0] f_slots, f_ein, f_soll, f_rpt, f_sum;
    integer nslot, modus, seed;
    integer zusatz;                         // +zusatz=1: je Auftrag der Formen 2/3 ein überzähliges Blocksymbol (C3.12)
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
    function [63:0] p18;  input [17:0] a; input [17:0] b; p18 = {28'd0, a, b}; endfunction

    // ================================================================ CORDIC und Teiler mit Arbiter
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
    reg                dm_v, dm_mode, dm_rdy;
    reg  signed [23:0] dm_x, dm_y;
    reg  signed [17:0] dm_ang;
    reg  [31:0]        rz;

    assign cq_ready = cor_in_ready && !dm_v;
    assign ca_valid = cor_out_valid && (cor_out_tag == 4'd4);
    wire   cor_out_ready = (cor_out_tag == 4'd4) ? ca_ready : dm_rdy;

    hnap_cordic #(.TAGW(4)) u_cor (
        .clk(clk), .rst(rst),
        .in_valid(dm_v || cq_valid), .in_ready(cor_in_ready),
        .in_mode(dm_v ? dm_mode : cq_mode), .in_x(dm_v ? dm_x : cq_x), .in_y(dm_v ? dm_y : cq_y),
        .in_angle(dm_v ? dm_ang : cq_angle), .in_tag(dm_v ? 4'd1 : 4'd4),
        .out_valid(cor_out_valid), .out_ready(cor_out_ready), .out_mode(cor_out_mode), .out_tag(cor_out_tag),
        .out_phase(cor_out_phase), .out_mag(cor_out_mag), .out_mag_m(cor_out_mag_m), .out_exp(cor_out_exp),
        .out_zero(cor_out_zero), .out_xr(cor_out_xr), .out_yr(cor_out_yr)
    );

    wire               dq_valid, dq_ready, da_valid, da_ready;
    wire [23:0]        dq_n, dq_d;
    wire               div_in_ready, div_out_valid, div_ovf, div_dbz;
    wire [23:0]        div_q, div_r;
    wire [3:0]         div_tag;
    reg                vv_v, vv_rdy;
    reg  [23:0]        vv_n, vv_d;

    assign dq_ready = div_in_ready && !vv_v;
    assign da_valid = div_out_valid && (div_tag == 4'd4);
    wire   div_out_ready = (div_tag == 4'd4) ? da_ready : vv_rdy;

    hnap_divu #(.FRAC(17), .TAGW(4)) u_div (
        .clk(clk), .rst(rst),
        .in_valid(vv_v || dq_valid), .in_ready(div_in_ready),
        .in_n(vv_v ? vv_n : dq_n), .in_d(vv_v ? vv_d : dq_d), .in_tag(vv_v ? 4'd2 : 4'd4),
        .out_valid(div_out_valid), .out_ready(div_out_ready), .out_q(div_q), .out_r(div_r), .out_ovf(div_ovf),
        .out_dbz(div_dbz), .out_tag(div_tag)
    );

    // ================================================================ Prüflinge
    reg                job_valid;
    wire               job_ready;
    reg  [3:0]         j_stufe;
    reg  [7:0]         j_kenn;
    reg  [3:0]         j_eref;
    reg  [4:0]         j_sz;
    reg  [39:0]        j_nn, j_ph;
    reg                j_ger, j_kpx;
    reg  [1:0]         j_form;              // Form 1 (Steuerbereich)
    reg  [2:0]         j_maske;
    reg                j_vorw;
    wire               eq_job_err, dm_busy;
    wire [5:0]         h_addr;
    reg  signed [17:0] h_re, h_im;
    reg  [16:0]        h_gs;
    reg                exp_valid;
    reg  [3:0]         exp_in;
    reg                fft_valid;
    reg  [5:0]         fft_idx;
    reg  signed [23:0] fft_re, fft_im;
    wire               a_valid, eq_done, eq_busy, err_fft;
    wire signed [17:0] a_out;
    wire [3:0]         o_stufe;
    wire [7:0]         o_kenn;
    wire [16:0]        o_sm;
    wire [5:0]         o_shl;
    wire [9:0]         rd_j;
    wire [3:0]         rd_m;
    wire [5:0]         rd_i;
    wire signed [17:0] rd_zr, rd_zi, rd_dr, rd_di;
    wire [17:0]        rd_gam;
    wire [16:0]        rd_gs;
    wire               by_valid, bk_valid, bf_valid, err_ns;
    wire [3:0]         by_m, bk_m, bf_m;
    wire [5:0]         by_i, bk_i;
    wire [17:0]        by_re, by_im;
    wire [2:0]         bk_code;
    wire [4:0]         bf_code;
    wire [9:0]         bk_j;
    wire [47:0]        bk_a, bk_b, bf_a, bf_b;

    ng_eq #(.PIL_FILE(PIL_FILE), .FORM_FILE(FORM_FILE), .KW(8), .BEOB(1)) u_eq (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(j_stufe), .job_kenn(j_kenn), .job_eref(j_eref),
        .job_sz(j_sz), .job_nn(j_nn), .job_ph(j_ph), .job_gerade(j_ger), .job_komplex(j_kpx), .job_form(j_form), .job_maske(j_maske),
        .job_vorw(j_vorw), .job_err(eq_job_err),
        .dm_busy(dm_busy),
        .h_addr(h_addr), .h_re(h_re), .h_im(h_im), .h_gs(h_gs),
        .exp_valid(exp_valid), .exp_in(exp_in), .fft_valid(fft_valid), .fft_idx(fft_idx), .fft_re(fft_re),
        .fft_im(fft_im),
        .cq_valid(cq_valid), .cq_ready(cq_ready), .cq_mode(cq_mode), .cq_x(cq_x), .cq_y(cq_y), .cq_angle(cq_angle),
        .ca_valid(ca_valid), .ca_ready(ca_ready), .ca_phase(cor_out_phase), .ca_xr(cor_out_xr), .ca_yr(cor_out_yr),
        .dq_valid(dq_valid), .dq_ready(dq_ready), .dq_n(dq_n), .dq_d(dq_d), .da_valid(da_valid), .da_ready(da_ready),
        .da_q(div_q),
        .a_valid(a_valid), .a_out(a_out), .done(eq_done), .o_stufe(o_stufe), .o_kenn(o_kenn), .o_sm(o_sm),
        .o_shl(o_shl),
        .rd_j(rd_j), .rd_m(rd_m), .rd_i(rd_i), .rd_zr(rd_zr), .rd_zi(rd_zi), .rd_dr(rd_dr), .rd_di(rd_di),
        .rd_gam(rd_gam), .rd_gs(rd_gs), .busy(eq_busy), .err_fft(err_fft), .err_ns(err_ns),
        .by_valid(by_valid), .by_m(by_m), .by_i(by_i), .by_re(by_re), .by_im(by_im),
        .bk_valid(bk_valid), .bk_code(bk_code), .bk_m(bk_m), .bk_i(bk_i), .bk_j(bk_j), .bk_a(bk_a), .bk_b(bk_b),
        .bf_valid(bf_valid), .bf_code(bf_code), .bf_m(bf_m), .bf_a(bf_a), .bf_b(bf_b)
    );

    reg                dmx_v;               // zusätzlicher Auftrag an den Demapper (Stufe 15)
    wire               dm_job_ready, dm_job_err;
    wire               w_ready, w_en, w_commit;
    wire [12:0]        w_addr;
    wire [5:0]         w_data;
    wire [3:0]         w_stufe;
    wire [7:0]         w_kenn;
    wire               bz_valid, bh_valid;
    wire [9:0]         bz_j, bh_j;
    wire [17:0]        bz_x, bz_y;
    wire [16:0]        bz_g;
    wire [2:0]         bh_i;
    wire [3:0]         bh_h;

    ng_demap_ml #(.AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE), .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .KW(8), .BEOB(1)) u_dm (
        .clk(clk), .rst(rst),
        .job_valid(eq_done || dmx_v), .job_ready(dm_job_ready), .job_stufe(dmx_v ? 4'd15 : o_stufe), .job_kenn(o_kenn),
        .job_sm(o_sm), .job_shl(o_shl), .job_err(dm_job_err),
        .rd_j(rd_j), .rd_m(rd_m), .rd_i(rd_i), .rd_zr(rd_zr), .rd_zi(rd_zi), .rd_dr(rd_dr), .rd_di(rd_di),
        .rd_gam(rd_gam), .rd_gs(rd_gs),
        .w_ready(w_ready), .w_en(w_en), .w_addr(w_addr), .w_data(w_data), .w_commit(w_commit), .w_stufe(w_stufe),
        .w_kenn(w_kenn), .busy(dm_busy),
        .bz_valid(bz_valid), .bz_j(bz_j), .bz_x(bz_x), .bz_y(bz_y), .bz_g(bz_g),
        .bh_valid(bh_valid), .bh_i(bh_i), .bh_j(bh_j), .bh_h(bh_h)
    );

    wire               r_valid, sb_valid, err_w, err_r;
    wire [3:0]         r_stufe;
    wire [7:0]         r_kenn;
    wire [5:0]         sb_data;
    reg                e_re, r_frei;        // Nachbild des Decoders: Anforderung
    reg  [12:0]        e_idx;
    wire               sb_re;
    wire [12:0]        sb_idx;

    ng_softbuf #(.KW(8)) u_sb (
        .clk(clk), .rst(rst),
        .w_ready(w_ready), .w_en(w_en), .w_addr(w_addr), .w_data(w_data), .w_commit(w_commit), .w_stufe(w_stufe),
        .w_kenn(w_kenn),
        .r_valid(r_valid), .r_stufe(r_stufe), .r_kenn(r_kenn), .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid),
        .sb_data(sb_data), .r_frei(r_frei), .err_w(err_w), .err_r(err_r)
    );

`ifdef MIT_DEC
    // ================================================================ echter Decoder als Leser
    reg                dj_valid;
    wire               dj_ready, dj_err, d_re, d_ovalid, d_olast, d_busy, d_it;
    wire [12:0]        d_idx;
    wire [7:0]         d_odata;
    wire [4:0]         d_its;
    wire               d_merker;
    wire               rom_ten, rom_ken;
    wire [9:0]         rom_taddr;
    wire [11:0]        rom_kaddr;
    wire [17:0]        rom_tdata, rom_kdata, a_kdata, a_tdata;
    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(1'b0), .a_kaddr(12'd0), .a_kdata(a_kdata),
        .a_ten(1'b0), .a_taddr(10'd0), .a_tdata(a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );
    ng_ldpc_dec #(.H(8), .SB_OFFEN(8)) u_dec (
        .clk(clk), .rst(rst),
        .job_valid(dj_valid), .job_ready(dj_ready), .job_stufe(r_stufe), .job_rv(2'd0), .job_neu(1'b1),
        .job_platz(3'd0), .job_maxit(5'd20), .job_err(dj_err),
        .sb_re(d_re), .sb_idx(d_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(d_ovalid), .out_data(d_odata), .out_last(d_olast), .out_ready(1'b1),
        .out_its(d_its), .out_merker(d_merker), .busy(d_busy), .it_puls(d_it),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );
    assign sb_re  = d_re;
    assign sb_idx = d_idx;
`else
    assign sb_re  = e_re;
    assign sb_idx = e_idx;
`endif

    // ================================================================ Prüfzähler
    integer nchk  [0:NK-1];
    integer nfail [0:NK-1];
    integer erst  [0:NK-1];
    integer nmeld;
    integer zyk;

    task chk;
        input integer kat;
        input integer sl;                   // Schlitz
        input [63:0]  ist;
        input integer pos;
        begin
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
    endtask

    task bed;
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

    // ================================================================ Schlitzbetrieb
    localparam [2:0] T_START = 3'd0, T_JOB = 3'd1, T_GAP = 3'd2, T_FFT = 3'd3, T_ENDE = 3'd4;
    // C3.12, nur mit +zusatz=1: nach dem letzten Blocksymbol eines Auftrags der Formen 2/3 noch 150 Takte Pause und ein
    // überzähliges Symbol (64 FFT-Werte, Daten des letzten Blocksymbols) vor done – ng_eq darf es nicht aufnehmen
    // (cap_ok mit ysym = nblk = N) und setzt err_fft; Y, Ereigniszahlen und Ergebnisse bleiben wie ohne
    localparam [2:0] T_ZGAP = 3'd5, T_ZFFT = 3'd6;
    integer     n_zus;                      // gesendete überzählige Blocksymbole
    reg  [2:0]  ts;
    integer     cur_in;                     // Schlitz am Eingang
    integer     sl_eq, sl_dm;               // Schlitz in ng_eq bzw. im Demapper
    integer     m_in, kf, gap, sym_p;
    integer     cnt_y [0:MAXSLOT-1];
    integer     cnt_z [0:MAXSLOT-1];
    integer     cnt_k [0:MAXSLOT-1];        // bk-Ereignisse außer z
    integer     cnt_f [0:MAXSLOT-1];
    integer     cnt_a [0:MAXSLOT-1];
    integer     cnt_xy [0:MAXSLOT-1];
    integer     cnt_h [0:MAXSLOT-1];
    integer     cnt_w [0:MAXSLOT-1];
    integer     cnt_r [0:MAXSLOT-1];
    integer     t_acc [0:MAXSLOT-1];
    integer     t_fe  [0:MAXSLOT*13-1];     // letzter FFT-Wert je Symbol
    integer     t_zp  [0:MAXSLOT*13-1];
    integer     t_th  [0:MAXSLOT*13-1];
    integer     t_av  [0:MAXSLOT-1];
    integer     t_dn  [0:MAXSLOT-1];
    integer     t_cm  [0:MAXSLOT-1];
    integer     t_w1  [0:MAXSLOT-1];        // erster Softwert
    integer     dmw   [0:MAXSLOT-1];        // Wartetakte des Demappers auf w_ready
    // Form 1
    reg         f1s   [0:MAXSLOT-1];        // Schlitz ist ein Steuerbereich
    integer     nse   [0:MAXSLOT-1];        // Zahl seiner gehörten SE
    integer     t_wy  [0:MAXSLOT-1];        // ng_eq wartet auf das erste SE (Nenner fertig)
    integer     t_dok [0:MAXSLOT-1];        // dritte Division fertig (div_ok)
    integer     t_fel [0:MAXSLOT-1];        // letzter FFT-Wert des letzten gehörten SE
    integer     t_zpl [0:MAXSLOT-1];        // letztes zp_s
    integer     t_w240 [0:MAXSLOT-1];       // Softwert 240 (Zelle 119, Bit 1)
    integer     n_f1err;                    // Fehlaufträge der Form 1 mit job_err
    reg         f1_in;                      // Schlitz am Eingang ist Form 1
    reg  [3:0]  msk_in;
    reg         wy_da, dok_alt, sym_fertig;
    reg         hat_f1;                     // der Lauf enthält Schlitze der Form 1, 2 oder 3
    // Formen 2 und 3 (Systemblock, Anfrage)
    reg         fbs   [0:MAXSLOT-1];        // Schlitz hat die Form 2 oder 3 (nse = N)
    reg         fxs   [0:MAXSLOT-1];        // Schlitz hat die Form 1, 2 oder 3 (Softwerte nur der Zellen j < zgr)
    integer     zgr   [0:MAXSLOT-1];        // verglichene Zellen: Form 0 520, Form 1 120, Formen 2/3 40·N
    reg         fb_in;                      // Schlitz am Eingang hat die Form 2 oder 3
    reg         hat_fb;                     // der Lauf enthält Schlitze der Form 2 oder 3
    integer     n_commit, n_gelesen, letzt;
    integer     cq_warte, dm_auftr, vv_auftr, n_rueck;
    reg         ende;
    reg         fehl_err;
    integer     sb, sq, wq, k, pos, q;
    reg  [63:0] wv;

    // Leser (Decoder-Muster)
    localparam [1:0] L_IDLE = 2'd0, L_DEL = 2'd1, L_RUN = 2'd2, L_FREI = 2'd3;
    reg  [1:0]  ls;
    integer     sl_rd, rd_e, rd_n, rd_ant, rd_del, offen, rd_by, rd_fertig;
    integer     qi [0:63];
    integer     qt [0:63];
    integer     q_wr, q_rd;

    always @(posedge clk) begin
        if (rst) begin
            ts        <= T_START;
            job_valid <= 1'b0;
            exp_valid <= 1'b0;
            fft_valid <= 1'b0;
            dmx_v     <= 1'b0;
            dm_v      <= 1'b0;
            dm_rdy    <= 1'b1;
            vv_v      <= 1'b0;
            vv_rdy    <= 1'b1;
            e_re      <= 1'b0;
            r_frei    <= 1'b0;
            ls        <= L_IDLE;
`ifdef MIT_DEC
            dj_valid  <= 1'b0;
`endif
            ende      <= 1'b0;
            fehl_err  <= 1'b0;
            j_form    <= 2'd0;
            j_maske   <= 3'd0;
            j_vorw    <= 1'b0;
            n_f1err   = 0;
            n_zus     = 0;
            f1_in     = 1'b0;
            fb_in     = 1'b0;
            msk_in    = 4'd0;
            wy_da     = 1'b0;
            dok_alt   = 1'b0;
            zyk       = 0;
            cur_in    = 0;
            sl_eq     = 0;
            sl_dm     = 0;
            n_commit  = 0;
            n_gelesen = 0;
            letzt     = 0;
            cq_warte  = 0;
            dm_auftr  = 0;
            vv_auftr  = 0;
            n_rueck   = 0;
            q_wr      = 0;
            q_rd      = 0;
            offen     = 0;
        end else begin
            zyk = zyk + 1;
            rz = xs(rz);
            exp_valid <= 1'b0;
            fft_valid <= 1'b0;
            dmx_v     <= 1'b0;
            e_re      <= 1'b0;
            r_frei    <= 1'b0;

            // -------------------------------------------------------- Leseport von ng_wiener (Latenz 1)
            h_re <= $signed(ein[NE * sl_eq + O_HH + h_addr][35:18]);
            h_im <= $signed(ein[NE * sl_eq + O_HH + h_addr][17:0]);
            h_gs <= ein[NE * sl_eq + O_GS + h_addr][16:0];

            // -------------------------------------------------------- fremde Aufträge (Modus 1)
            if (cq_valid && !cq_ready)
                cq_warte = cq_warte + 1;
            if (dm_v && cor_in_ready) begin
                dm_v <= 1'b0;
                dm_auftr = dm_auftr + 1;
            end else if (!dm_v && modus != 0 && rz[5:0] == 6'd7) begin
                dm_v    <= 1'b1;
                dm_mode <= rz[6];
                dm_x    <= $signed({rz[31:10], 2'b01});
                dm_y    <= $signed({rz[21:0], 2'b10});
                dm_ang  <= $signed(rz[17:0]);
            end
            dm_rdy <= (modus == 0) || rz[8];
            if (vv_v && div_in_ready) begin
                vv_v <= 1'b0;
                vv_auftr = vv_auftr + 1;
            end else if (!vv_v && modus != 0 && rz[13:8] == 6'd9) begin
                vv_v <= 1'b1;
                vv_n <= rz[23:0];
                vv_d <= {1'b1, rz[30:8]};
            end
            vv_rdy <= (modus == 0) || rz[9];

            // -------------------------------------------------------- Eingang: Aufträge und Datensymbole
            case (ts)
            T_START: begin
                // Fehlauftrag (Stufe 15) an ng_eq und an den Demapper: job_err, keine Wirkung
                if (zyk == 5) begin
                    job_valid <= 1'b1;
                    j_stufe   <= 4'd15;
                    dmx_v     <= 1'b1;
                end
                if (zyk == 6)
                    job_valid <= 1'b0;
                if (zyk == 7) begin
                    bed(K_PROT, 0, eq_job_err === 1'b1, 1);
                    bed(K_PROT, 0, dm_job_err === 1'b1, 2);
                end
                if (zyk == 9) begin
                    bed(K_PROT, 0, !eq_busy && !dm_busy, 3);
                    if (!hat_f1)
                        ts <= T_JOB;
                end
                // nur in Läufen mit Form 1, 2 oder 3: Form 2 und Form 3 mit Stufe 15 und Form 1 mit Maske 0 sind kein
                // Auftrag (job_err); seit C3.8 sind die Formen 2 und 3 mit jeder anderen Stufe gültige Aufträge
                if (hat_f1) begin
                    if (zyk == 10 || zyk == 13 || zyk == 16) begin
                        job_valid <= 1'b1;
                        j_stufe   <= (zyk == 16) ? 4'd0 : 4'd15;
                        j_form    <= (zyk == 10) ? 2'd2 : ((zyk == 13) ? 2'd3 : 2'd1);
                        j_maske   <= (zyk == 16) ? 3'd0 : 3'd7;
                    end
                    if (zyk == 11 || zyk == 14 || zyk == 17)
                        job_valid <= 1'b0;
                    if (zyk == 12 || zyk == 15 || zyk == 18) begin
                        bed(K_PROT, 0, eq_job_err === 1'b1, 4);
                        if (eq_job_err === 1'b1)
                            n_f1err = n_f1err + 1;
                    end
                    if (zyk == 20) begin
                        bed(K_PROT, 0, !eq_busy && !dm_busy, 5);
                        j_form <= 2'd0;
                        ts <= T_JOB;
                    end
                end
            end
            T_JOB: begin
                if (job_valid && job_ready) begin
                    job_valid <= 1'b0;
                    sl_eq      = cur_in;
                    t_acc[cur_in] = zyk;
                    m_in       = 0;
                    gap        = (modus == 0) ? 6000 : (rz[10:0] + 1);
                    f1_in      = f1s[cur_in];
                    fb_in      = fbs[cur_in];
                    msk_in     = {1'b0, slots[16 * cur_in + 12][2:0]};
                    wy_da      = 1'b0;
                    if (f1_in) begin
                        // erstes gehörtes SE; im Empfänger kommen dessen FFT-Werte frühestens rund 870 Takte nach
                        // der Annahme (ng_eq.v Kopf), hier 900 bzw. dicht 1 … 2 048 (auch in die Nennerrechnung)
                        while (m_in < 3 && !msk_in[m_in])
                            m_in = m_in + 1;
                        if (modus == 0)
                            gap = 900;
                    end
                    if (fb_in && modus == 0)        // Formen 2/3: erstes Blocksymbol wie bei Form 1 nach 900 Takten
                        gap = 900;
                    ts        <= T_GAP;
                end else if (!job_valid) begin
                    if (cur_in < nslot) begin
                        sb = 16 * cur_in;
                        job_valid <= 1'b1;
                        j_stufe   <= (slots[sb + 11][1:0] != 2'd0) ? slots[sb + 14][3:0] : slots[sb][3:0];
                        j_form    <= slots[sb + 11][1:0];
                        j_maske   <= slots[sb + 12][2:0];
                        j_vorw    <= slots[sb + 13][0];
                        j_kenn    <= slots[sb + 9][7:0];
                        j_eref    <= slots[sb + 3][3:0];
                        j_sz      <= slots[sb + 4][4:0];
                        j_nn      <= slots[sb + 5][39:0];
                        j_ph      <= slots[sb + 6][39:0];
                        j_ger     <= slots[sb + 7][0];
                        j_kpx     <= slots[sb + 8][0];
                    end else begin
                        ts <= T_ENDE;
                    end
                end
            end
            T_GAP: begin
                if (gap == 2) begin
                    exp_valid <= 1'b1;
                    exp_in    <= ein[NE * cur_in + O_EXP + m_in][3:0];
                end
                if (gap == 0) begin
                    kf = 0;
                    ts <= T_FFT;
                end else
                    gap = gap - 1;
            end
            T_FFT: begin
                fft_valid <= 1'b1;
                fft_idx   <= kf[5:0];
                fft_re    <= $signed(ein[NE * cur_in + O_X + 64 * m_in + kf][47:24]);
                fft_im    <= $signed(ein[NE * cur_in + O_X + 64 * m_in + kf][23:0]);
                if (kf == 63) begin
                    t_fe[13 * cur_in + m_in] = zyk + 1;
                    t_fel[cur_in] = zyk + 1;
                    m_in = m_in + 1;
                    if (f1_in) begin
                        while (m_in < 3 && !msk_in[m_in])
                            m_in = m_in + 1;
                        sym_fertig = (m_in >= 3);
                    end else if (fb_in)
                        sym_fertig = (m_in == nse[cur_in]);
                    else
                        sym_fertig = (m_in == 13);
                    if (sym_fertig && fb_in && zusatz != 0) begin
                        gap = 150;                  // Y des letzten Blocksymbols ist nach rund 90 Takten gelesen
                        ts <= T_ZGAP;
                    end else if (sym_fertig) begin
                        cur_in = cur_in + 1;
                        ts <= T_JOB;
                    end else begin
                        gap = (modus == 0) ? (8704 - 64 - 1) : (1500 + rz[10:0]);
                        // Form 1: SE0 und SE1 folgen im Empfänger im Abstand Lader + FFT (rund 944 Takte); dicht
                        // 150 … 1 173 Takte (ng_eq liest das vorige Symbol 90 Takte lang)
                        if (f1_in)
                            gap = (modus == 0) ? (944 - 64 - 1) : (150 + rz[9:0]);
                        // Formen 2/3: Blocksymbole im Symbolabstand wie Form 0; dicht 150 … 1 173 Takte
                        if (fb_in && modus != 0)
                            gap = 150 + rz[9:0];
                        ts <= T_GAP;
                    end
                end
                kf = kf + 1;
            end
            T_ZGAP: begin                           // nur mit +zusatz=1 (Formen 2/3)
                if (gap == 0) begin
                    kf = 0;
                    ts <= T_ZFFT;
                end else
                    gap = gap - 1;
            end
            T_ZFFT: begin                           // überzähliges Blocksymbol, danach der nächste Auftrag
                fft_valid <= 1'b1;
                fft_idx   <= kf[5:0];
                fft_re    <= $signed(ein[NE * cur_in + O_X + 64 * (m_in - 1) + kf][47:24]);
                fft_im    <= $signed(ein[NE * cur_in + O_X + 64 * (m_in - 1) + kf][23:0]);
                if (kf == 63) begin
                    bed(K_PROT, cur_in, eq_busy, 46);   // das Symbol kam vor done
                    n_zus = n_zus + 1;
                    cur_in = cur_in + 1;
                    ts <= T_JOB;
                end
                kf = kf + 1;
            end
            default: ;
            endcase

            // -------------------------------------------------------- Beobachtung ng_eq
            if (by_valid) begin
                chk(K_Y, sl_eq, p18(by_re, by_im), O_Y + 44 * by_m + by_i);
                cnt_y[sl_eq] = cnt_y[sl_eq] + 1;
            end
            if (bk_valid) begin
                case (bk_code)
                3'd0: begin
                    chk(K_Z, sl_eq, p18(bk_a[17:0], bk_b[17:0]), O_Z + 44 * bk_m + bk_i);
                    if (bk_j != 10'd1023)
                        chk(K_ZEL, sl_eq, p18(bk_a[17:0], bk_b[17:0]), O_ZEL + bk_j);
                    cnt_z[sl_eq] = cnt_z[sl_eq] + 1;
                end
                3'd1: begin
                    chk(K_ZP, sl_eq, {26'd0, bk_a[18:0], bk_b[18:0]}, O_ZP + bk_m);     // zp s19
                    t_zp[13 * sl_eq + bk_m] = zyk;
                    t_zpl[sl_eq] = zyk;
                end
                3'd2: chk(K_ZR, sl_eq, p18(bk_a[17:0], bk_b[17:0]), O_ZR + bk_m);
                3'd3: chk(K_D,  sl_eq, p18(bk_a[17:0], bk_b[17:0]), O_D + bk_m);
                3'd4: chk(K_GA, sl_eq, s48(bk_a), O_GA + bk_m);
                default: chk(K_GA, sl_eq, s48(bk_a), O_GG + bk_m);
                endcase
                if (bk_code != 3'd0)
                    cnt_k[sl_eq] = cnt_k[sl_eq] + 1;
            end
            if (bf_valid) begin
                cnt_f[sl_eq] = cnt_f[sl_eq] + 1;
                case (bf_code)
                5'd0: begin
                    chk(K_TH, sl_eq, s48(bf_a), O_TH + bf_m);
                    t_th[13 * sl_eq + bf_m] = zyk;
                end
                5'd1: chk(K_REST, sl_eq, s48(bf_a), O_REST + bf_m);
                5'd2: chk(K_PHI, sl_eq, s48(bf_a), O_PHI + bf_m);
                5'd3: chk(K_C, sl_eq, p18(bf_a[17:0], bf_b[17:0]), O_C + bf_m);
                5'd4: chk(K_U, sl_eq, p18(bf_a[17:0], bf_b[17:0]), O_U + bf_m);
                5'd5: chk(K_PU, sl_eq, s48(bf_a), O_PU + bf_m);
                5'd6: chk(K_D, sl_eq, p18(bf_a[17:0], bf_b[17:0]), O_D + bf_m);
                5'd8: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 0);  chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 1);  end
                5'd9:       chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 2);
                5'd10: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 3);  chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 4);  end
                5'd11: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 5);  chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 6);  end
                5'd12: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 7);  chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 8);  end
                5'd13: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 9);  chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 10); end
                5'd14: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 11); chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 12); end
                5'd15: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 13); chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 14); end
                5'd16: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 15); chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 16); end
                5'd17: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 17); chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 18); end
                5'd18: begin chk(K_EQ, sl_eq, s48(bf_a), O_EQ + 19); chk(K_EQ, sl_eq, s48(bf_b), O_EQ + 20); end
                // Form 1 (Felder von F1_E1_FELDER ab O_F1): 19 AS, 20 a, 21 X0, 22 X1, 23 NQ22, 24 DEN0/nb0,
                // 25 DEN1/nb1, 26 mD0/mD1, 27 R0/R1, 28 G0, 29 G1
                5'd19: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 5);  chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 6);  end
                5'd20:       chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 7);
                5'd21: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 12); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 13); end
                5'd22: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 14); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 15); end
                5'd23:       chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 16);
                5'd24: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 17); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 18); end
                5'd25: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 21); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 22); end
                5'd26: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 19); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 23); end
                5'd27: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 20); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 24); end
                5'd28: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 25); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 26); end
                5'd29: begin chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 27); chk(K_EQ, sl_eq, s48(bf_b), O_F1 + 28); end
                // Formen 2/3: 30 x0_sat (Feld 29 von FB_E1_FELDER)
                5'd30:       chk(K_EQ, sl_eq, s48(bf_a), O_F1 + 29);
                default: bed(K_PROT, sl_eq, 1'b0, 10);
                endcase
            end
            if (a_valid) begin
                chk(K_A, sl_eq, {{46{a_out[17]}}, a_out}, O_EQ + 7);
                cnt_a[sl_eq] = cnt_a[sl_eq] + 1;
                t_av[sl_eq] = zyk;
            end
            if (eq_done) begin
                chk(K_A, sl_eq, {47'd0, o_sm}, O_EQ + 1);
                chk(K_A, sl_eq, {58'd0, o_shl}, O_EQ + 2);
                bed(K_A, sl_eq, o_stufe == slots[16 * sl_eq][3:0], 11);     // Form 1: Stufe 0, gleich was anlag
                bed(K_A, sl_eq, o_kenn == slots[16 * sl_eq + 9][7:0], 12);
                bed(K_PROT, sl_eq, dm_job_ready, 13);
                t_dn[sl_eq] = zyk;
                sl_dm = sl_eq;
                dmw[sl_dm] = 0;
            end
            // -------------------------------------------------------- Beobachtung Demapper, Schreibstrom
            if (dm_busy && !w_ready)
                dmw[sl_dm] = dmw[sl_dm] + 1;
            if (bz_valid) begin
                if (bz_j < zgr[sl_dm]) begin                    // Form 1: j < 120; Formen 2/3: j < 40·N
                    chk(K_XY, sl_dm, p18(bz_x, bz_y), O_XY + bz_j);
                    chk(K_G, sl_dm, {47'd0, bz_g}, O_G + bz_j);
                end
                cnt_xy[sl_dm] = cnt_xy[sl_dm] + 1;
            end
            if (bh_valid) begin
                wv = soll[NS * sl_dm + O_HA + bh_j];
                if (bh_j < zgr[sl_dm])
                    bed(K_HA, sl_dm, bh_h == (bh_i[0] ? wv[3:0] : wv[7:4]), 20);
                cnt_h[sl_dm] = cnt_h[sl_dm] + 1;
            end
            if (w_en) begin
                if (cnt_w[sl_dm] == 0)
                    t_w1[sl_dm] = zyk;
                if (!fxs[sl_dm])
                    chk(K_SW, sl_dm, {45'd0, w_addr, w_data}, O_SW + cnt_w[sl_dm]);
                else begin
                    // Form 1: die ersten 240 Werte sind die Zellen j < 120 (Strom sw_w_* von ng_rx_slot); Formen 2/3:
                    // die ersten 80·N Werte sind die Zellen j < 40·N
                    bed(K_PROT, sl_dm, (w_addr[9:0] < zgr[sl_dm]) == (cnt_w[sl_dm] < 2 * zgr[sl_dm]), 29);
                    if (cnt_w[sl_dm] < 2 * zgr[sl_dm])
                        chk(K_SW, sl_dm, {45'd0, w_addr, w_data}, O_SW + cnt_w[sl_dm]);
                    if (cnt_w[sl_dm] == 2 * zgr[sl_dm] - 1)
                        t_w240[sl_dm] = zyk;
                end
                bed(K_PROT, sl_dm, w_ready, 21);
                cnt_w[sl_dm] = cnt_w[sl_dm] + 1;
            end
            if (w_commit) begin
                t_cm[sl_dm] = zyk;
                bed(K_PROT, sl_dm, w_stufe == slots[16 * sl_dm][3:0] && w_kenn == slots[16 * sl_dm + 9][7:0], 22);
                bed(K_PROT, sl_dm, cnt_w[sl_dm] == slots[16 * sl_dm + 2], 23);
                bed(K_PROT, sl_dm, cnt_xy[sl_dm] == 520 && cnt_h[sl_dm] == slots[16 * sl_dm + 2], 24);
                if (fxs[sl_dm]) begin
                    // Form 1: Y und z nur der gehörten SE; bf: je SE φ, c, u (9), NQ22, DEN0, DEN1, AS, a und 11
                    // Einzelwerte am Ende (16); bk außer z: zp je gehörtem SE, zr, d, γ, Γ je SE (12).
                    // Formen 2/3: Y und z der N Blocksymbole; bf: je Symbol φ, c, u (3·N), NQ22, DEN0, DEN1, AS, a, X0
                    // und 11 Einzelwerte am Ende (17); bk außer z: zp, zr, d, γ, Γ je Symbol (5·N)
                    bed(K_PROT, sl_dm, cnt_y[sl_dm] == 44 * nse[sl_dm] && cnt_z[sl_dm] == 44 * nse[sl_dm], 25);
                    bed(K_PROT, sl_dm, cnt_a[sl_dm] == 1, 26);
                    bed(K_PROT, sl_dm, cnt_f[sl_dm] == (fbs[sl_dm] ? 3 * nse[sl_dm] + 17 : 25), 27);
                    bed(K_PROT, sl_dm, cnt_k[sl_dm] == (fbs[sl_dm] ? 5 * nse[sl_dm] : nse[sl_dm] + 12), 28);
                end else begin
                bed(K_PROT, sl_dm, cnt_y[sl_dm] == 572 && cnt_z[sl_dm] == 572, 25);
                bed(K_PROT, sl_dm, cnt_a[sl_dm] == 1, 26);
                bed(K_PROT, sl_dm, cnt_f[sl_dm] == (slots[16 * sl_dm + 8][0] ? 76 : 102), 27);
                bed(K_PROT, sl_dm, cnt_k[sl_dm] == (slots[16 * sl_dm + 8][0] ? 65 : 39), 28);
                end
                n_commit = n_commit + 1;
            end

            // -------------------------------------------------------- Leser: Anforderungsmuster von ng_ldpc_dec
            if (sb_valid) begin
                bed(K_PROT, sl_rd, q_rd != q_wr && qt[q_rd % 64] + 3 == zyk, 30);
                if ((qi[q_rd % 64] % 520) < zgr[sl_rd])
                    chk(K_SE, sl_rd, {{58{sb_data[5]}}, sb_data}, O_SE + qi[q_rd % 64]);
                q_rd = q_rd + 1;
                rd_ant = rd_ant + 1;
                offen = offen - 1;
            end
`ifdef MIT_DEC
            // Anforderungen des Decoders mitschreiben (Vergleich der Antworten oben)
            if (sb_re) begin
                qi[q_wr % 64] = sb_idx;
                qt[q_wr % 64] = zyk;
                q_wr  = q_wr + 1;
                offen = offen + 1;
                bed(K_PROT, sl_rd, sb_idx == rd_n[12:0] && offen <= 8, 32);
                rd_n  = rd_n + 1;
            end
            if (dj_err)
                bed(K_DEC, sl_rd, 1'b0, 33);
            if (d_ovalid) begin
                chk(K_DEC, sl_rd, {56'd0, d_odata}, O_AUS + 2 + rd_by);
                rd_by = rd_by + 1;
                if (d_olast) begin
                    chk(K_DEC, sl_rd, {59'd0, d_its}, O_AUS);
                    chk(K_DEC, sl_rd, {63'd0, d_merker}, O_AUS + 1);
                    bed(K_DEC, sl_rd, rd_by == soll[NS * sl_rd + O_AUS + 522], 34);
                    rd_fertig = 1;
                end
            end
`endif
            case (ls)
            L_IDLE: begin
                if (r_valid) begin
                    sl_rd = r_kenn;
                    bed(K_PROT, sl_rd, r_kenn == n_gelesen && r_stufe == slots[16 * sl_rd][3:0], 31);
                    rd_e   = slots[16 * sl_rd + 2];
                    rd_n   = 0;
                    rd_ant = 0;
                    rd_by  = 0;
                    rd_fertig = 0;
                    rd_del = (modus == 0) ? 2 : ((rz[3:0] == 4'd0) ? (60000 + rz[15:0]) : rz[11:0]);
                    ls <= L_DEL;
                end
            end
`ifdef MIT_DEC
            L_DEL: begin
                if (dj_valid && dj_ready) begin
                    dj_valid <= 1'b0;
                    ls <= L_RUN;
                end else if (rd_del == 0)
                    dj_valid <= 1'b1;
                else
                    rd_del = rd_del - 1;
            end
            L_RUN: begin
                if (rd_fertig && rd_ant == rd_e) begin
                    r_frei <= 1'b1;
                    cnt_r[sl_rd] = rd_ant;
                    n_gelesen = n_gelesen + 1;
                    ls <= L_FREI;
                end
            end
`else
            L_DEL: begin
                if (rd_del == 0)
                    ls <= L_RUN;
                else
                    rd_del = rd_del - 1;
            end
            L_RUN: begin
                if (rd_n < rd_e && offen < 8 && (modus == 0 || rz[1:0] != 2'd0)) begin
                    e_re   <= 1'b1;
                    e_idx  <= rd_n[12:0];
                    qi[q_wr % 64] = rd_n;
                    qt[q_wr % 64] = zyk + 1;
                    q_wr  = q_wr + 1;
                    offen = offen + 1;
                    rd_n  = rd_n + 1;
                end
                if (rd_ant == rd_e) begin
                    r_frei <= 1'b1;
                    cnt_r[sl_rd] = rd_ant;
                    n_gelesen = n_gelesen + 1;
                    ls <= L_FREI;
                end
            end
`endif
            default: ls <= L_IDLE;          // L_FREI: Freigabe wirkt im nächsten Takt
            endcase

            // -------------------------------------------------------- Form 1: Zeitpunkte im Ablauf von ng_eq
            if (eq_busy && !wy_da && u_eq.st == 6'd5) begin
                t_wy[sl_eq] = zyk;
                wy_da = 1'b1;
            end
            if (u_eq.div_ok && !dok_alt)
                t_dok[sl_eq] = zyk;
            dok_alt = u_eq.div_ok;

            // -------------------------------------------------------- Fehlermerker, Ende
            if ((err_fft && zusatz == 0) || err_ns || err_w || err_r)    // mit +zusatz=1 ist err_fft erwartet (47)
                fehl_err <= 1'b1;
            if (eq_done || w_en || sb_valid || bk_valid)
                letzt = zyk;
            if (ts == T_ENDE && n_gelesen == nslot && ls == L_IDLE && !eq_busy && !dm_busy)
                ende <= 1'b1;
            if (zyk - letzt > WD_TAKTE)
                ende <= 1'b1;
        end
    end

    // ================================================================ Lauf
    integer s, m, nw, nf, zmin, zmax, tmax, ad;
    initial begin
        if (!$value$plusargs("slots=%s", f_slots)) f_slots = "slots.hex";
        if (!$value$plusargs("ein=%s", f_ein))     f_ein   = "ein.hex";
        if (!$value$plusargs("soll=%s", f_soll))   f_soll  = "soll.hex";
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = "sim.rpt";
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = "sim.sum";
        if (!$value$plusargs("nslot=%d", nslot))   nslot   = 1;
        if (!$value$plusargs("modus=%d", modus))   modus   = 0;
        if (!$value$plusargs("seed=%d", seed))     seed    = 1;
        if (!$value$plusargs("zusatz=%d", zusatz)) zusatz  = 0;
        $readmemh(f_slots, slots);
        $readmemh(f_ein, ein);
        $readmemh(f_soll, soll);
        rz = 32'h1234_5678 ^ seed;
        for (i = 0; i < NK; i = i + 1) begin
            nchk[i] = 0;
            nfail[i] = 0;
            erst[i] = -1;
        end
        hat_f1 = 1'b0;
        hat_fb = 1'b0;
        for (i = 0; i < MAXSLOT; i = i + 1) begin
            cnt_y[i] = 0; cnt_z[i] = 0; cnt_k[i] = 0; cnt_f[i] = 0; cnt_a[i] = 0; cnt_xy[i] = 0; cnt_h[i] = 0;
            cnt_w[i] = 0; cnt_r[i] = 0; dmw[i] = 0;
            f1s[i] = (i < nslot) && (slots[16 * i + 11][1:0] == 2'd1);
            fbs[i] = (i < nslot) && slots[16 * i + 11][1];
            fxs[i] = f1s[i] || fbs[i];
            nse[i] = slots[16 * i + 12][0] + slots[16 * i + 12][1] + slots[16 * i + 12][2];
            zgr[i] = f1s[i] ? 120 : 520;
            if (fbs[i]) begin                       // Form 2: N = 9, Form 3: N = 4
                nse[i] = slots[16 * i + 11][0] ? 4 : 9;
                zgr[i] = 40 * nse[i];
                hat_fb = 1'b1;
            end
            t_wy[i] = 0; t_dok[i] = 0; t_fel[i] = 0; t_zpl[i] = 0; t_w240[i] = 0;
            if (fxs[i])
                hat_f1 = 1'b1;
        end
        nmeld = 0;
        rst = 1'b1;
        repeat (4) @(posedge clk);
        rst = 1'b0;
        wait (ende);
        @(posedge clk);
        // Abschluss: Zahl der Ereignisse je Schlitz
        for (s = 0; s < nslot; s = s + 1) begin
            bed(K_PROT, s, cnt_r[s] == slots[16 * s + 2], 40);
            bed(K_PROT, s, t_cm[s] > 0, 41);
        end
        bed(K_PROT, 0, n_commit == nslot && n_gelesen == nslot, 42);
        bed(K_PROT, 0, !fehl_err, 43);
        bed(K_PROT, 0, zyk - letzt <= WD_TAKTE, 44);
        if (hat_f1)
            bed(K_PROT, 0, n_f1err == 3, 45);       // Form 2 und Form 3 mit Stufe 15, Form 1 mit Maske 0: je ein job_err
        if (zusatz != 0)                            // überzählige Blocksymbole abgewiesen: err_fft gesetzt
            bed(K_PROT, 0, (n_zus > 0) && (err_fft === 1'b1), 47);
        // Zeitbericht
        fd = $fopen(f_rpt, "w");
        if (hat_f1)
            $fwrite(fd, "# F (Form 1): Schlitz maske vorw N | Annahme -> wartet auf das erste SE | Annahme -> div_ok | letzter FFT-Wert -> zp min max | letztes zp -> a_valid | FFT letztes SE -> a_valid | FFT letztes SE -> done | letztes zp -> done | done -> erster Softwert | done -> Softwert 240 | done -> w_commit\n");
        if (hat_fb)
            $fwrite(fd, "# B (Formen 2, 3): Schlitz form vorw N | Annahme -> wartet auf das erste Blocksymbol | Annahme -> div_ok | letzter FFT-Wert -> zp min max | letztes zp -> a_valid | FFT letztes Symbol -> a_valid | FFT letztes Symbol -> done | letztes zp -> done | done -> erster Softwert | done -> letzter Softwert der Form (80 N) | done -> w_commit | a_valid -> done\n");
        $fwrite(fd, "# Schlitz Qm gerade komplex | z-Schleife min max (letzter FFT-Wert -> zp) | theta max | E1 (theta_12 -> done) | a (FFT12 -> a_valid) | done (FFT12 -> done) | Demapper (done -> w_commit) | davon Warten | gesamt (FFT12 -> w_commit)\n");
        for (s = 0; s < nslot; s = s + 1) if (f1s[s]) begin
            // Form 1: Zeile F
            zmin = 1 << 30; zmax = 0;
            for (m = 0; m < 3; m = m + 1)
                if (slots[16 * s + 12][m]) begin
                    ad = t_zp[13 * s + m] - t_fe[13 * s + m];
                    if (ad < zmin) zmin = ad;
                    if (ad > zmax) zmax = ad;
                end
            $fwrite(fd, "F %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", s, slots[16 * s + 12],
                    slots[16 * s + 13], nse[s], t_wy[s] - t_acc[s], t_dok[s] - t_acc[s], zmin, zmax,
                    t_av[s] - t_zpl[s], t_av[s] - t_fel[s], t_dn[s] - t_fel[s], t_dn[s] - t_zpl[s],
                    t_w1[s] - t_dn[s], t_w240[s] - t_dn[s], t_cm[s] - t_dn[s]);
        end else if (fbs[s]) begin
            // Formen 2/3: Zeile B
            zmin = 1 << 30; zmax = 0;
            for (m = 0; m < nse[s]; m = m + 1) begin
                ad = t_zp[13 * s + m] - t_fe[13 * s + m];
                if (ad < zmin) zmin = ad;
                if (ad > zmax) zmax = ad;
            end
            $fwrite(fd, "B %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", s, slots[16 * s + 11],
                    slots[16 * s + 13], nse[s], t_wy[s] - t_acc[s], t_dok[s] - t_acc[s], zmin, zmax,
                    t_av[s] - t_zpl[s], t_av[s] - t_fel[s], t_dn[s] - t_fel[s], t_dn[s] - t_zpl[s],
                    t_w1[s] - t_dn[s], t_w240[s] - t_dn[s], t_cm[s] - t_dn[s], t_dn[s] - t_av[s]);
        end else begin
            zmin = 1 << 30; zmax = 0; tmax = 0;
            for (m = 0; m < 13; m = m + 1) begin
                ad = t_zp[13 * s + m] - t_fe[13 * s + m];
                if (ad < zmin) zmin = ad;
                if (ad > zmax) zmax = ad;
                ad = t_th[13 * s + m] - t_fe[13 * s + m];
                if (ad > tmax) tmax = ad;
            end
            $fwrite(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", s, slots[16 * s + 1], slots[16 * s + 7],
                    slots[16 * s + 8], zmin, zmax, tmax, t_dn[s] - t_th[13 * s + 12], t_av[s] - t_fe[13 * s + 12],
                    t_dn[s] - t_fe[13 * s + 12], t_cm[s] - t_dn[s], dmw[s], t_cm[s] - t_fe[13 * s + 12]);
        end
        $fclose(fd);
        n_rueck = 0;                        // Schlitze, in denen der Demapper auf eine freie Bank gewartet hat
        for (s = 0; s < nslot; s = s + 1)
            if (dmw[s] > 0)
                n_rueck = n_rueck + 1;
        nw = 0; nf = 0;
        for (i = 0; i < NK; i = i + 1) begin
            nw = nw + nchk[i];
            nf = nf + nfail[i];
        end
        fd = $fopen(f_sum, "w");
        $fwrite(fd, "NG_TB_SIM %s werte=%0d fehler=%0d slots=%0d takte=%0d cq_warte=%0d fremd_cordic=%0d fremd_div=%0d rueckstau=%0d",
                (nf == 0 && nw > 0) ? "PASS" : "FAIL", nw, nf, nslot, zyk, cq_warte, dm_auftr, vv_auftr, n_rueck);
        for (i = 0; i < NK; i = i + 1)
            $fwrite(fd, " k%0d=%0d/%0d/%0d", i, nchk[i], nfail[i], erst[i]);
        if (zusatz != 0)                            // nur mit +zusatz=1 (die übrigen Summenzeilen bleiben wie bisher)
            $fwrite(fd, " zusatz=%0d err_fft=%0d", n_zus, err_fft);
        $fwrite(fd, "\n");
        $fclose(fd);
        $display("NG_TB_SIM %s werte=%0d fehler=%0d", (nf == 0 && nw > 0) ? "PASS" : "FAIL", nw, nf);
        $finish;
    end
endmodule

`default_nettype wire
