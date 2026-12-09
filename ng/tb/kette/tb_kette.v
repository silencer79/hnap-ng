// tb_kette.v - Prüfstand der ganzen Kette des HNAP-NG-Datenschlitzes (Verilator --binary --timing):
//
//   Nutzbytes ─► ng_ldpc_enc ─► ng_tx_slot ─► Kanal (im Prüfstand) ─► ng_rx_slot ─► ng_ldpc_dec ─► Nutzbytes
//                     └────────── ng_ldpc_rom (Port a Kodierer, Port b Decoder) ──────────┘
//
// Sender und Empfänger laufen an derselben Zeitbasis (tb_stb alle cps Takte; sym_start mit jedem 68. tb_stb). Jeder
// Abtastwert des Senders (tx_stb, 4 Takte nach tb_stb) geht durch den Kanal und im nächsten Takt als smp_stb mit
// t_abs = t0 + k in den Empfänger (k = Nummer des tb_stb ab 0).
// Kanal (ganzzahlig, damit das Ergebnis vorhersagbar bleibt; Tafel kanal.hex je Abtastwert {c16, s16, ni16, nq16},
// vorberechnet von run_kette.py: Drehzeiger c + js = Pegel·e^{j(2πfk/256000 + φ)} mit 14 Bruchbits, Rauschen ni, nq):
//   rx_i = sat16(((tx_i·c − tx_q·s + 2^13) >>> 14) + ni),   rx_q = sat16(((tx_i·s + tx_q·c + 2^13) >>> 14) + nq)
// Der Prüfstand spielt die Steuerung: Kodieraufträge (Stufe, rv) mit den Nutzbytes, Sendeaufträge (Referenzsymbol in
// Periode P, Auftrag zum sym_start von P − 2), Empfangsaufträge (Schlitzbeginn n0 = 68·P + 17 + Versatz: 1 Abtastwert
// Vorausrechnung und 16 Abtastwerte Laufzeit von G33), Kontextspeicher (22 × 36 bit und Skalare, Kette über den
// Kontext aus des Empfängers), Dekodieraufträge je voller Bank des Softwertpuffers (job_stufe = r_stufe; rv, neu und
// Pufferplatz aus der Schlitzliste; job_maxit = 20) und die Freigabe der Bank nach der letzten Softwert-Antwort.
//
// Dateien (run_kette.py schreibt sie nach build/<satz>/; Sollwerte aus ng/sim/schlitz_fest.py und ng/sim/ldpc_fest.py):
//   +slots=  je Schlitz 16 Worte (16 Stellen): 0 Stufe, 1 Qm, 2 E, 3 P, 4 rv, 5 neu, 6 Pufferplatz, 7 Kette (Kontext
//            ein = Kontext aus des vorigen Schlitzes, sonst ohne Vorwissen), 8 n0, 9 Versatz der Nutzbytes in
//            bytes.hex, 10 Zahl der Nutzbytes, 11 mitteln, 12 sh_max, 13 gerade, 14 komplex, 15 Nummer
//   +bytes=  Nutzbytes aller Schlitze (2 Stellen);  +kanal= Kanaltafel (16 Stellen);  +rx= Soll des Empfängereingangs
//            {I16, Q16} (8 Stellen) je Abtastwert
//   +soll=   je Schlitz NSK = 5 248 Worte (16 Stellen): 0 Durchläufe, 1 Merker, 2 Zahl der Bytes, 3 richtig dekodiert
//            (Modell = Nutzbytes), 4 … 9 Kontext aus n, dtheta, e, nn, cf_r, cf_i, 10 tau8, 11 wahl, 12 … 15 C4.7: PUS, sprung, kout_m,
//            kout_tau (Ruhewerte ktx_m = ktx_n, ktx_tau = 0, Wächter aus), 16 … Bytes des
//            Modelldecoders, 512 … gesendete Nutzbytes, 1024 … Softwerte in Reihenfolge e
//   +nslot= +nkanal= +cps=N (0 = 390/391) +t0=H (hexadezimal) +rpt= +sum=
//
// Formen 2 „Systemblock" und 3 „Anfrage" (Meilenstein C3, Arbeitspaket C3.8; ng/fpga/c3_naht.md §0 Nr. 9, §4.2):
// Systemblock und Anfrage sind im Sender und im Empfänger „die ersten 9 bzw. 4 Datensymbole eines Datenschlitzes".
// Schlitzwort 15 trägt in Bit 17:16 die Empfangsform (0 wie bisher; Bit 15:0 bleibt die Nummer): mit 2 oder 3 sendet
// ng_tx_slot den Schlitz wie jeden anderen (Stufe 0 … 4, QPSK), ng_rx_slot bekommt aber den Auftrag job_form = 2
// bzw. 3 und liefert die Softwerte der ersten N = 9 bzw. 4 Datensymbole an sw_w_* statt in den Softwertpuffer. Für
// einen solchen Schlitz gibt es keinen Dekodierauftrag; verglichen werden der Strom sw_w_addr/sw_w_data mit dem Soll
// {Adresse[12:0], q[5:0]} ab Wort O_SE (80·N Worte in der Schreibfolge; Art k6, nur in Läufen mit solchen Schlitzen),
// sw_start/sw_ende und – wie bei jedem Schlitz – Kontext aus und Messwerte. Zeitbericht: je solchem Schlitz eine
// Zeile „B ...". Läufe ohne Empfangsform schreiben Summenzeile und Zeitbericht unverändert.
`timescale 1ns/1ps
`default_nettype none

module tb_kette;
    parameter SIN_FILE      = "sin1024.hex";
    parameter TW_FILE       = "twiddle64.hex";
    parameter TWTX_FILE     = "twiddle64_tx_s20p18.hex";
    parameter MAP_FILE      = "schlitz_map.hex";
    parameter G33_FILE      = "schlitz_g33.hex";
    parameter REF_FILE      = "schlitz_ref.hex";
    parameter VT_FILE       = "schlitz_vt.hex";
    parameter V_FILE        = "schlitz_v.hex";
    parameter W64_FILE      = "schlitz_w64.hex";
    parameter PIL_FILE      = "schlitz_pilot.hex";
    parameter AB2_FILE      = "schlitz_ab2.hex";
    parameter AB4_FILE      = "schlitz_ab4.hex";
    parameter AB6_FILE      = "schlitz_ab6.hex";
    parameter AB8_FILE      = "schlitz_ab8.hex";
    parameter KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter FORM_FILE     = "schlitz_form.hex";
    parameter MAXSLOT   = 128;
    parameter MAXBYTE   = 65536;
    parameter MAXKANAL  = 262144;
    parameter NSK       = 5248;
    parameter WD_TAKTE  = 3000000;

    localparam O_AUS = 16, O_NUTZ = 512, O_SE = 1024;
    localparam K_RX = 0, K_SE = 1, K_DEC = 2, K_NUTZ = 3, K_KTX = 4, K_PROT = 5, NK = 6;
    localparam K_SWB = 6, NKB = 7;          // nur mit Empfangsform 2/3: Softwertstrom sw_w_* und sein Ablauf

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0] slots [0:16*MAXSLOT-1];
    reg [7:0]  bytes [0:MAXBYTE-1];
    reg [63:0] kanal [0:MAXKANAL-1];
    reg [31:0] rxs   [0:MAXKANAL-1];
    reg [63:0] soll  [0:NSK*MAXSLOT-1];
    reg [1023:0] f_slots, f_bytes, f_kanal, f_rx, f_soll, f_rpt, f_sum;
    integer nslot, nkanal, cps, nbytes;
    reg [31:0] t0;
    integer fd, i;

    // ================================================================ Zeitbasis
    reg        tb_stb;
    reg        sym_start;
    integer    cps_cnt;
    reg        alt;
    integer    s_cnt;                       // nächster Abtastwert
    integer    q_now;                       // Periode des letzten tb_stb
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

    // ================================================================ ROM, Kodierer
    wire        a_ten, a_ken, b_ten, b_ken;
    wire [9:0]  a_taddr, b_taddr;
    wire [11:0] a_kaddr, b_kaddr;
    wire [17:0] a_tdata, a_kdata, b_tdata, b_kdata;

    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_rom (
        .clk(clk),
        .a_ken(a_ken), .a_kaddr(a_kaddr), .a_kdata(a_kdata), .a_ten(a_ten), .a_taddr(a_taddr), .a_tdata(a_tdata),
        .b_ken(b_ken), .b_kaddr(b_kaddr), .b_kdata(b_kdata), .b_ten(b_ten), .b_taddr(b_taddr), .b_tdata(b_tdata)
    );

    reg         e_job_valid;
    wire        e_job_ready, e_job_err;
    reg  [3:0]  e_job_stufe;
    reg  [1:0]  e_job_rv;
    reg         e_in_valid;
    wire        e_in_ready;
    reg  [7:0]  e_in_data;
    wire        e_out_valid, e_out_bit, e_out_last, e_busy, e_out_ready;

    ng_ldpc_enc u_enc (
        .clk(clk), .rst(rst),
        .job_valid(e_job_valid), .job_ready(e_job_ready), .job_stufe(e_job_stufe), .job_rv(e_job_rv),
        .job_err(e_job_err),
        .in_valid(e_in_valid), .in_ready(e_in_ready), .in_data(e_in_data),
        .out_valid(e_out_valid), .out_bit(e_out_bit), .out_last(e_out_last), .out_ready(e_out_ready), .busy(e_busy),
        .rom_ten(a_ten), .rom_taddr(a_taddr), .rom_tdata(a_tdata),
        .rom_ken(a_ken), .rom_kaddr(a_kaddr), .rom_kdata(a_kdata)
    );

    integer ej, ebi;
    always @(posedge clk) begin
        if (rst) begin
            e_job_valid <= 1'b0;
            e_job_stufe <= 4'd0;
            e_job_rv    <= 2'd0;
            e_in_valid  <= 1'b0;
            e_in_data   <= 8'd0;
            ej          <= 0;
            ebi         <= 0;
        end else begin
            if (e_job_valid && e_job_ready) begin
                e_job_valid <= 1'b0;
                ej          <= ej + 1;
            end else if (!e_job_valid && ej < nslot) begin
                e_job_valid <= 1'b1;
                e_job_stufe <= slots[16 * ej][3:0];
                e_job_rv    <= slots[16 * ej + 4][1:0];
            end
            if (!e_in_valid || e_in_ready) begin
                if (ebi < nbytes) begin
                    e_in_valid <= 1'b1;
                    e_in_data  <= bytes[ebi];
                    ebi        <= ebi + 1;
                end else begin
                    e_in_valid <= 1'b0;
                end
            end
        end
    end

    // ================================================================ Sender
    reg         t_job_valid;
    wire        t_job_ready, t_job_err, t_slot_go, t_busy;
    reg  [3:0]  t_job_stufe;
    wire        tx_stb, tx_sat, tx_first, pre_stb, pre_sat, pre_first;
    wire signed [15:0] tx_i, tx_q, pre_i, pre_q;
    wire [6:0]  t_err_vec;

    ng_tx_slot #(.TW_FILE(TWTX_FILE), .MAP_FILE(MAP_FILE), .REF_FILE(REF_FILE), .PILOT_FILE(PIL_FILE),
                 .G33_FILE(G33_FILE)) u_tx (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(sym_start), .win_en(1'b1), .lp_en(1'b1),
        .job_valid(t_job_valid), .job_ready(t_job_ready), .job_stufe(t_job_stufe), .job_err(t_job_err),
        .slot_go(t_slot_go),
        .in_valid(e_out_valid), .in_ready(e_out_ready), .in_bit(e_out_bit), .in_last(e_out_last),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_first(tx_first),
        .pre_stb(pre_stb), .pre_i(pre_i), .pre_q(pre_q), .pre_sat(pre_sat), .pre_first(pre_first),
        .busy(t_busy), .err_vec(t_err_vec)
    );

    integer jn;
    always @(posedge clk) begin
        if (rst) begin
            t_job_valid <= 1'b0;
            t_job_stufe <= 4'd0;
            jn          <= 0;
        end else begin
            if (t_job_valid && t_job_ready) begin
                t_job_valid <= 1'b0;
                jn          <= jn + 1;
            end else if (!t_job_valid && jn < nslot && tb_stb && sym_start && q_now == $signed(slots[16 * jn + 3]) - 2) begin
                t_job_valid <= 1'b1;
                t_job_stufe <= slots[16 * jn][3:0];
            end
        end
    end

    // ================================================================ Empfänger
    reg                smp_stb;
    reg  [31:0]        t_abs;
    reg  signed [15:0] rx_i, rx_q;
    reg                r_job_valid;
    wire               r_job_ready, r_job_err;
    reg  [31:0]        jr;                  // nächster Empfangsauftrag (nur nichtblockierend geändert)
    reg  [31:0]        kx;                  // Zahl der eingespeisten Abtastwerte
    wire               j_kette = slots[16 * jr + 7][0];
    wire [1:0]         j_form  = slots[16 * jr + 15][17:16];        // Empfangsform (0, 2, 3)
    wire               sw_start, sw_w_en, sw_ende;                  // Formen 2/3: Ausgänge an ng_sw_rx
    wire [7:0]         sw_kenn;
    wire [2:0]         sw_maske;
    wire [12:0]        sw_w_addr;
    wire [5:0]         sw_w_data;
    reg  [3:0]         pk_n, pk_e;
    wire [39:0]        mess_pus;            // C4.7
    wire               mess_sprung;
    wire [3:0]         kout_m;
    wire signed [8:0]  kout_tau;
    reg  [31:0]        pk_dth;
    reg  [39:0]        pk_nn;
    reg  [23:0]        pk_cfr, pk_cfi;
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
    wire               r_valid, sb_valid, sb_re;
    wire [12:0]        sb_idx;
    wire [5:0]         sb_data;
    reg                r_frei;
    wire               r_busy;
    wire [6:0]         r_err_vec;

    /* verilator lint_off PINCONNECTEMPTY */
    ng_rx_slot #(.SIN_FILE(SIN_FILE), .TW_FILE(TW_FILE), .REF_FILE(REF_FILE), .VT_FILE(VT_FILE), .V_FILE(V_FILE),
                 .W64_FILE(W64_FILE), .PIL_FILE(PIL_FILE), .AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE),
                 .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .FORM_FILE(FORM_FILE), .KW(8), .STAU(128),
                 .BEOB(0)) u_rx (
        .clk(clk), .rst(rst),
        .smp_stb(smp_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),
        .job_valid(r_job_valid), .job_ready(r_job_ready), .job_n0(t0 + slots[16 * jr + 8][31:0]),
        .job_stufe(slots[16 * jr][3:0]), .job_kenn(jr[7:0]), .job_mitteln(slots[16 * jr + 11][0]),
        .job_sh_max(slots[16 * jr + 12][1:0]), .job_gerade(slots[16 * jr + 13][0]),
        .job_komplex(slots[16 * jr + 14][0]), .job_form(j_form), .job_maske(3'd0), .job_err(r_job_err),
        .ktx_n(j_kette ? pk_n : 4'd0), .ktx_dtheta(j_kette ? pk_dth : 32'd0), .ktx_e(j_kette ? pk_e : 4'd0),
        .ktx_nn(j_kette ? pk_nn : 40'd0), .ktx_cfr(j_kette ? $signed(pk_cfr) : 24'sd0),
        .ktx_cfi(j_kette ? $signed(pk_cfi) : 24'sd0),
        .ktx_m(j_kette ? pk_n : 4'd0), .ktx_tau(9'sd0), .job_tau_sprung(4'd0),        // C4.7: Ruhewerte
        .kout_m(kout_m), .kout_tau(kout_tau), .mess_pus(mess_pus), .mess_sprung(mess_sprung), .kin_rd(kin_rd), .kin_addr(kin_addr), .kin_hg(kin_q),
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
        .sw_start(sw_start), .sw_kenn(sw_kenn), .sw_maske(sw_maske), .sw_w_en(sw_w_en), .sw_w_addr(sw_w_addr),
        .sw_w_data(sw_w_data), .sw_ende(sw_ende),
        .x_ld_valid(1'b0), .x_ld_ready(), .x_ld_end(32'd0), .x_ld_fft(1'b0), .x_ld_norm(1'b0), .x_ld_mix_en(1'b0),
        .x_ld_from_en(1'b0), .x_ld_mix_from(32'd0), .x_ld_nref(32'd0), .x_ld_theta(32'd0), .x_ld_dtheta(32'd0),
        .x_ld_done(), .x_fft_done(), .x_raw_valid(), .x_fft_valid(), .lo_idx(), .lo_re(), .lo_im(),
        .fft_idx(), .fft_re(), .fft_im(), .ld_res_energy(), .ld_res_exp(), .ld_res_ok(), .ld_res_theta_next(),
        .rb_t_wr(),
        .x_cq_valid(1'b0), .x_cq_ready(), .x_cq_mode(1'b0), .x_cq_x(24'sd0), .x_cq_y(24'sd0), .x_cq_angle(18'sd0),
        .x_cq_tag(4'd0), .x_ca_valid(), .x_ca_ready(1'b1),
        .cor_out_mode(), .cor_out_tag(), .cor_out_phase(), .cor_out_mag(), .cor_out_mag_m(), .cor_out_exp(),
        .cor_out_zero(), .cor_out_xr(), .cor_out_yr(),
        .x_dq_valid(1'b0), .x_dq_ready(), .x_dq_n(24'd0), .x_dq_d(24'd0), .x_dq_tag(4'd0),
        .x_da_valid(), .x_da_ready(1'b1), .div_out_q(), .div_out_r(), .div_out_ovf(), .div_out_dbz(),
        .div_out_tag(),
        .busy(r_busy), .err_vec(r_err_vec)
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // ================================================================ Decoder
    reg         d_job_valid;
    wire        d_job_ready, d_job_err, d_out_valid, d_out_last, d_busy, d_it;
    reg  [3:0]  d_job_stufe;
    reg  [1:0]  d_job_rv;
    reg         d_job_neu;
    reg  [2:0]  d_job_platz;
    wire [7:0]  d_out_data;
    wire [4:0]  d_out_its;
    wire        d_out_merker;

    ng_ldpc_dec #(.H(8), .SB_OFFEN(8)) u_dec (
        .clk(clk), .rst(rst),
        .job_valid(d_job_valid), .job_ready(d_job_ready), .job_stufe(d_job_stufe), .job_rv(d_job_rv),
        .job_neu(d_job_neu), .job_platz(d_job_platz), .job_maxit(5'd20), .job_err(d_job_err),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(d_out_valid), .out_data(d_out_data), .out_last(d_out_last), .out_ready(1'b1),
        .out_its(d_out_its), .out_merker(d_out_merker), .busy(d_busy), .it_puls(d_it),
        .rom_ten(b_ten), .rom_taddr(b_taddr), .rom_tdata(b_tdata),
        .rom_ken(b_ken), .rom_kaddr(b_kaddr), .rom_kdata(b_kdata)
    );

    // ================================================================ Prüfzähler
    integer nchk  [0:NKB-1];
    integer nfail [0:NKB-1];
    integer erst  [0:NKB-1];
    integer nmeld;
    integer zyk;

    task chk;
        input integer kat;
        input integer sl;
        input [63:0]  ist;
        input integer pos;
        begin
            nchk[kat] = nchk[kat] + 1;
            if (ist !== soll[NSK * sl + pos]) begin
                nfail[kat] = nfail[kat] + 1;
                if (erst[kat] < 0)
                    erst[kat] = sl;
                if (nmeld < 60) begin
                    $display("FEHL Art %0d Schlitz %0d Wort %0d: ist %h soll %h (Takt %0d)", kat, sl, pos, ist,
                             soll[NSK * sl + pos], zyk);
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
                if (nmeld < 60) begin
                    $display("FEHL Art %0d Schlitz %0d Bedingung %0d (Takt %0d)", kat, sl, was, zyk);
                    nmeld = nmeld + 1;
                end
            end
        end
    endtask

    // ================================================================ Kanal, Aufträge, Vergleiche
    reg  [35:0] ctxmem [0:31];
    reg  [63:0] kw;
    reg  signed [47:0] pa, pb, pc, ps, yr, yi;
    localparam [1:0] D_IDLE = 2'd0, D_JOB = 2'd1, D_RUN = 2'd2;
    reg  [1:0]  ds;
    integer     s_ref;                      // Schlitz im Referenzteil des Empfängers
    integer     s_dec;                      // Schlitz im Decoder
    integer     wq;                         // nächstes Schlitzende
    integer     n_soft, n_by, n_dec, n_kout, n_richtig, letzt, rx_sat;
    integer     qi [0:15];
    integer     q_wr, q_rd;
    reg         frei_da;
    reg         ende;
    reg         fehl_err;
    integer     t_end [0:MAXSLOT-1];        // letzter Abtastwert des Schlitzes am Empfänger (n0 + 951)
    integer     t_cm  [0:MAXSLOT-1];        // Softwerte vollständig im Puffer (w_commit)
    integer     t_dj  [0:MAXSLOT-1];        // Dekodierauftrag angenommen
    integer     t_d1  [0:MAXSLOT-1];        // erstes Byte
    integer     t_dl  [0:MAXSLOT-1];        // letztes Byte
    integer     t_ko  [0:MAXSLOT-1];        // Kontext aus
    integer     r_its [0:MAXSLOT-1];
    integer     r_mk  [0:MAXSLOT-1];
    integer     r_ok  [0:MAXSLOT-1];        // alle Bytes = gesendete Nutzbytes
    integer     k;
    // Formen 2/3
    reg         fbk   [0:MAXSLOT-1];        // Schlitz wird mit Form 2 oder 3 empfangen
    integer     nbk   [0:MAXSLOT-1];        // Zahl N seiner Blocksymbole
    integer     t_bl  [0:MAXSLOT-1];        // Fenster des letzten Blocksymbols vollständig (n0 + 68·N + 65)
    integer     t_sws [0:MAXSLOT-1];        // sw_start
    integer     t_swe [0:MAXSLOT-1];        // sw_ende
    integer     wb;                         // nächstes Fensterende eines solchen Schlitzes
    integer     s_sw, cnt_sw, n_sws, n_swe, n_fb, n_dec_soll, dq;
    reg         hat_fb;

    always @(posedge clk) begin
        if (rst) begin
            smp_stb     <= 1'b0;
            r_job_valid <= 1'b0;
            r_frei      <= 1'b0;
            d_job_valid <= 1'b0;
            ds          <= D_IDLE;
            jr          <= 32'd0;
            kx          <= 32'd0;
            ende        <= 1'b0;
            fehl_err    <= 1'b0;
            frei_da     <= 1'b0;
            zyk = 0; s_ref = 0; s_dec = 0; wq = 0; n_soft = 0; n_by = 0; n_dec = 0; n_kout = 0; n_richtig = 0;
            letzt = 0; rx_sat = 0; q_wr = 0; q_rd = 0;
            wb = 0; s_sw = 0; cnt_sw = 0; n_sws = 0; n_swe = 0; dq = 0;
        end else begin
            zyk = zyk + 1;
            smp_stb <= 1'b0;
            r_frei  <= 1'b0;
            if (kin_rd)
                kin_q <= ctxmem[kin_addr];
            if (kout_we)
                ctxmem[kout_addr] <= kout_hg;

            // -------------------------------------------------------- Kanal: Sender → Empfänger
            if (tx_stb && $signed(kx) < nkanal) begin          // hinter dem Ende der Tafel ruht der Abtaststrom
                kw = kanal[kx];
                pa = tx_i;
                pb = tx_q;
                pc = $signed(kw[63:48]);
                ps = $signed(kw[47:32]);
                yr = ((pa * pc - pb * ps + 48'sd8192) >>> 14) + $signed({{32{kw[31]}}, kw[31:16]});
                yi = ((pa * ps + pb * pc + 48'sd8192) >>> 14) + $signed({{32{kw[15]}}, kw[15:0]});
                if (yr > 48'sd32767 || yr < -48'sd32768 || yi > 48'sd32767 || yi < -48'sd32768)
                    rx_sat = rx_sat + 1;
                if (yr > 48'sd32767) yr = 48'sd32767;
                if (yr < -48'sd32768) yr = -48'sd32768;
                if (yi > 48'sd32767) yi = 48'sd32767;
                if (yi < -48'sd32768) yi = -48'sd32768;
                smp_stb <= 1'b1;
                t_abs   <= t0 + kx;
                rx_i    <= yr[15:0];
                rx_q    <= yi[15:0];
                nchk[K_RX] = nchk[K_RX] + 1;
                if ({yr[15:0], yi[15:0]} !== rxs[kx]) begin
                    nfail[K_RX] = nfail[K_RX] + 1;
                    if (erst[K_RX] < 0)
                        erst[K_RX] = kx;
                    if (nmeld < 60) begin
                        $display("FEHL Empfängereingang Abtastwert %0d: ist %h soll %h", kx, {yr[15:0], yi[15:0]}, rxs[kx]);
                        nmeld = nmeld + 1;
                    end
                end
                while (wb < nslot && !fbk[wb])
                    wb = wb + 1;
                if (wb < nslot && kx == slots[16 * wb + 8][31:0] + 68 * nbk[wb] + 65) begin
                    t_bl[wb] = zyk + 1;
                    wb = wb + 1;
                end
                if (wq < nslot && kx == slots[16 * wq + 8][31:0] + 32'd951) begin
                    t_end[wq] = zyk + 1;                    // im nächsten Takt liegt der Wert mit smp_stb an
                    wq = wq + 1;
                end
                kx <= kx + 32'd1;
            end

            // -------------------------------------------------------- Empfangsaufträge
            if (r_job_valid && r_job_ready) begin
                r_job_valid <= 1'b0;
                s_ref = jr;
                jr <= jr + 32'd1;
            end else if (!r_job_valid && $signed(jr) < nslot && kx >= slots[16 * jr + 8][31:0]) begin
                r_job_valid <= 1'b1;
            end
            if (kout_valid) begin
                chk(K_KTX, s_ref, {60'd0, kout_n}, 4);
                chk(K_KTX, s_ref, {{32{kout_dtheta[31]}}, kout_dtheta}, 5);
                chk(K_KTX, s_ref, {60'd0, kout_e}, 6);
                chk(K_KTX, s_ref, {24'd0, kout_nn}, 7);
                chk(K_KTX, s_ref, {{40{kout_cfr[23]}}, kout_cfr}, 8);
                chk(K_KTX, s_ref, {{40{kout_cfi[23]}}, kout_cfi}, 9);
                chk(K_KTX, s_ref, {{55{mess_tau8[8]}}, mess_tau8}, 10);
                chk(K_KTX, s_ref, {62'd0, mess_wahl}, 11);
                chk(K_KTX, s_ref, {24'd0, mess_pus}, 12);                          // C4.7
                chk(K_KTX, s_ref, {63'd0, mess_sprung}, 13);
                chk(K_KTX, s_ref, {60'd0, kout_m}, 14);
                chk(K_KTX, s_ref, {{55{kout_tau[8]}}, kout_tau}, 15);
                bed(K_PROT, s_ref, mess_valid && mess_fehl == 2'd0 && mess_kenn == s_ref[7:0], 1);
                t_ko[s_ref] = zyk;
                n_kout = n_kout + 1;
                pk_n   <= kout_n;
                pk_dth <= kout_dtheta;
                pk_e   <= kout_e;
                pk_nn  <= kout_nn;
                pk_cfr <= kout_cfr;
                pk_cfi <= kout_cfi;
            end
            if (u_rx.w_commit) begin
                // (ein Schlitz der Empfangsform 2/3 geht nie in den Softwertpuffer)
                bed(K_PROT, u_rx.w_kenn, u_rx.dm_drop_r == fbk[u_rx.w_kenn], 2);
                t_cm[u_rx.w_kenn] = zyk;
            end
            // -------------------------------------------------------- Formen 2/3: Softwerte an sw_w_*
            if (sw_start) begin
                s_sw   = sw_kenn;
                cnt_sw = 0;
                bed(K_SWB, s_sw, s_sw < nslot && fbk[s_sw], 20);
                t_sws[s_sw] = zyk;
                n_sws = n_sws + 1;
            end
            if (sw_w_en) begin
                chk(K_SWB, s_sw, {45'd0, sw_w_addr, sw_w_data}, O_SE + cnt_sw);
                cnt_sw = cnt_sw + 1;
            end
            if (sw_ende) begin
                bed(K_SWB, s_sw, cnt_sw == 80 * nbk[s_sw], 21);
                t_swe[s_sw] = zyk;
                n_swe = n_swe + 1;
            end

            // -------------------------------------------------------- Decoder: Auftrag je voller Bank
            if (sb_re) begin
                qi[q_wr % 16] = sb_idx;
                q_wr = q_wr + 1;
            end
            if (sb_valid) begin
                bed(K_PROT, s_dec, q_rd != q_wr, 3);
                chk(K_SE, s_dec, {{58{sb_data[5]}}, sb_data}, O_SE + qi[q_rd % 16]);
                q_rd   = q_rd + 1;
                n_soft = n_soft + 1;
            end
            if (d_out_valid) begin
                if (n_by == 0)
                    t_d1[s_dec] = zyk;
                chk(K_DEC, s_dec, {56'd0, d_out_data}, O_AUS + n_by);
                if (d_out_data !== soll[NSK * s_dec + O_NUTZ + n_by][7:0])
                    r_ok[s_dec] = 0;
                n_by = n_by + 1;
                if (d_out_last) begin
                    chk(K_DEC, s_dec, {59'd0, d_out_its}, 0);
                    chk(K_DEC, s_dec, {63'd0, d_out_merker}, 1);
                    chk(K_DEC, s_dec, n_by, 2);
                    // Nutzbytes gegen die gesendeten: gleich genau dann, wenn auch das Modell richtig dekodiert
                    chk(K_NUTZ, s_dec, r_ok[s_dec], 3);
                    if (r_ok[s_dec] != 0)
                        n_richtig = n_richtig + 1;
                    r_its[s_dec] = d_out_its;
                    r_mk[s_dec]  = d_out_merker;
                    t_dl[s_dec]  = zyk;
                    bed(K_PROT, s_dec, frei_da, 4);
                    n_dec = n_dec + 1;
                end
            end
            if (d_job_err)
                bed(K_PROT, s_dec, 1'b0, 5);
            case (ds)
            D_IDLE: begin
                if (r_valid && !r_frei) begin
                    s_dec = r_kenn;
                    // Reihenfolge der Bänke = Reihenfolge der Schlitze ohne Empfangsform 2/3
                    while (dq < nslot && fbk[dq])
                        dq = dq + 1;
                    bed(K_PROT, s_dec, r_stufe == slots[16 * s_dec][3:0] && s_dec == dq, 6);
                    dq = dq + 1;
                    d_job_valid <= 1'b1;
                    d_job_stufe <= r_stufe;
                    d_job_rv    <= slots[16 * s_dec + 4][1:0];
                    d_job_neu   <= slots[16 * s_dec + 5][0];
                    d_job_platz <= slots[16 * s_dec + 6][2:0];
                    n_soft = 0;
                    n_by   = 0;
                    r_ok[s_dec] = 1;
                    frei_da <= 1'b0;
                    ds <= D_JOB;
                end
            end
            D_JOB: begin
                if (d_job_valid && d_job_ready) begin
                    d_job_valid <= 1'b0;
                    t_dj[s_dec] = zyk;
                    ds <= D_RUN;
                end
            end
            D_RUN: begin
                // Bank zurückgeben, sobald der Decoder alle E Softwerte geholt hat (er rechnet danach weiter)
                if (!frei_da && n_soft == slots[16 * s_dec + 2]) begin
                    r_frei  <= 1'b1;
                    frei_da <= 1'b1;
                end
                if (d_out_valid && d_out_last)
                    ds <= D_IDLE;
            end
            default: ds <= D_IDLE;
            endcase

            // -------------------------------------------------------- Fehlermerker, Ende
            if (r_err_vec != 7'd0 || t_err_vec != 7'd0 || e_job_err || t_job_err || r_job_err)
                fehl_err <= 1'b1;
            if (tx_stb || sb_valid || d_out_valid || d_it)
                letzt = zyk;
            if (n_dec == n_dec_soll && n_kout == nslot && n_swe == n_fb && ds == D_IDLE && !r_busy)
                ende <= 1'b1;
            if (zyk - letzt > WD_TAKTE) begin
                if (!ende)
                    $display("WACHHUND: kein Fortschritt (dekodiert %0d von %0d)", n_dec, n_dec_soll);
                ende <= 1'b1;
            end
        end
    end

    // ================================================================ Lauf
    integer s, nw, nf;
    initial begin
        if (!$value$plusargs("slots=%s", f_slots)) f_slots = "slots.hex";
        if (!$value$plusargs("bytes=%s", f_bytes)) f_bytes = "bytes.hex";
        if (!$value$plusargs("kanal=%s", f_kanal)) f_kanal = "kanal.hex";
        if (!$value$plusargs("rx=%s", f_rx))       f_rx    = "rx.hex";
        if (!$value$plusargs("soll=%s", f_soll))   f_soll  = "soll.hex";
        if (!$value$plusargs("rpt=%s", f_rpt))     f_rpt   = "sim.rpt";
        if (!$value$plusargs("sum=%s", f_sum))     f_sum   = "sim.sum";
        if (!$value$plusargs("nslot=%d", nslot))   nslot   = 1;
        if (!$value$plusargs("nkanal=%d", nkanal)) nkanal  = 0;
        if (!$value$plusargs("nbytes=%d", nbytes)) nbytes  = 0;
        if (!$value$plusargs("cps=%d", cps))       cps     = 128;
        if (!$value$plusargs("t0=%h", t0))         t0      = 32'd0;
        $readmemh(f_slots, slots);
        $readmemh(f_bytes, bytes);
        $readmemh(f_kanal, kanal);
        $readmemh(f_rx, rxs);
        $readmemh(f_soll, soll);
        for (i = 0; i < NKB; i = i + 1) begin
            nchk[i]  = 0;
            nfail[i] = 0;
            erst[i]  = -1;
        end
        hat_fb = 1'b0;
        n_fb = 0;
        for (i = 0; i < MAXSLOT; i = i + 1) begin
            t_end[i] = 0; t_cm[i] = 0; t_dj[i] = 0; t_d1[i] = 0; t_dl[i] = 0; t_ko[i] = 0; r_its[i] = 0; r_mk[i] = 0;
            r_ok[i] = 0;
            fbk[i] = (i < nslot) && slots[16 * i + 15][17];
            nbk[i] = slots[16 * i + 15][16] ? 4 : 9;
            t_bl[i] = 0; t_sws[i] = 0; t_swe[i] = 0;
            if (fbk[i]) begin
                hat_fb = 1'b1;
                n_fb = n_fb + 1;
            end
        end
        n_dec_soll = nslot - n_fb;
        nmeld = 0;
        rst = 1'b1;
        repeat (5) @(posedge clk);
        rst = 1'b0;
        wait (ende == 1'b1);
        repeat (5) @(posedge clk);
        bed(K_PROT, 0, n_dec == n_dec_soll && n_kout == nslot, 10);
        if (hat_fb)
            bed(K_SWB, 0, n_sws == n_fb && n_swe == n_fb, 22);
        bed(K_PROT, 0, !fehl_err, 11);
        bed(K_PROT, 0, zyk - letzt <= WD_TAKTE, 12);
        fd = $fopen(f_rpt, "w");
        $fwrite(fd, "# T Nr Stufe rv Durchläufe Merker richtig | Kontext aus - Schlitzende | w_commit - Schlitzende | Dekodierauftrag - w_commit | erstes Byte - Auftrag | letztes Byte - Auftrag | letztes Byte - Schlitzende\n");
        if (hat_fb)
            $fwrite(fd, "# B Nr Form N | ab TSL (Fenster des letzten Blocksymbols am Empfänger vollständig): Kontext aus | sw_start | sw_ende\n");
        for (s = 0; s < nslot; s = s + 1) if (fbk[s])
            $fwrite(fd, "B %0d %0d %0d %0d %0d %0d\n", slots[16 * s + 15][15:0], slots[16 * s + 15][17:16], nbk[s],
                    t_ko[s] - t_bl[s], t_sws[s] - t_bl[s], t_swe[s] - t_bl[s]);
        else
            $fwrite(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", slots[16 * s + 15], slots[16 * s][3:0],
                    slots[16 * s + 4][1:0], r_its[s], r_mk[s], r_ok[s], t_ko[s] - t_end[s], t_cm[s] - t_end[s],
                    t_dj[s] - t_cm[s], t_d1[s] - t_dj[s], t_dl[s] - t_dj[s], t_dl[s] - t_end[s]);
        $fclose(fd);
        nw = 0; nf = 0;
        for (i = 0; i < NKB; i = i + 1) begin
            nw = nw + nchk[i];
            nf = nf + nfail[i];
        end
        fd = $fopen(f_sum, "w");
        $fwrite(fd, "NG_TB_SIM %s werte=%0d fehler=%0d slots=%0d/%0d richtig=%0d takte=%0d proben=%0d rx_sat=%0d",
                (nf == 0 && nw > 0 && n_dec == n_dec_soll) ? "PASS" : "FAIL", nw, nf, n_dec, nslot, n_richtig, zyk, kx, rx_sat);
        for (i = 0; i < (hat_fb ? NKB : NK); i = i + 1)
            $fwrite(fd, " k%0d=%0d/%0d/%0d", i, nchk[i], nfail[i], erst[i]);
        $fwrite(fd, "\n");
        $fclose(fd);
        $display("NG_TB_SIM %s werte=%0d fehler=%0d slots=%0d/%0d richtig=%0d takte=%0d",
                 (nf == 0 && nw > 0 && n_dec == n_dec_soll) ? "PASS" : "FAIL", nw, nf, n_dec, nslot, n_richtig, zyk);
        $finish;
    end
endmodule

`default_nettype wire
