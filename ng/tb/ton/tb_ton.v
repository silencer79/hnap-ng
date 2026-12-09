// tb_ton.v - Prüfstand für ng/rtl/ng_ton_det.v (Tonerkennung der BS, Arbeitspaket C2.10) am ECHTEN hnap_rx_ringbuf,
//            hnap_rx_load (mit hnap_nco) und hnap_fft64 (fpga_ng/rtl, unverändert) über den Arbiter für fremde
//            Auftraggeber aus ng/rtl/ng_rx_slot.v, mit einem zweiten Auftraggeber, und mit ng/rtl/ng_rxq_pack.v (Paket Typ 8
//            über den k-Eingang). Verilator --binary --timing
//
// Aufbau
//   Abtaststrom: +strom= wird ohne Lücke in der Abtastnummer abgespielt (t_abs = t0 + Index), alle cps Takte ein Wert
//   (cps = 0: im Wechsel 390/391), jeweils bis zum Ende des laufenden Falls.
//   Ringpuffer u_rb, Lader u_ld, FFT u_fft und die Zuteilung des Laderanschlusses x_ld_* sind KEIN Nachbild des
//   Zusammenbaus: run_ton.py schneidet den Abschnitt „Lader + FFT mit Zuteilung“ wörtlich aus ng/rtl/ng_rx_slot.v aus
//   (bis vor „Weichen: Rohwerte …“) und legt ihn als lader_c2.vh in das Bauverzeichnis; er wird hier eingebunden
//   (`include). Der Schlitzablauf von ng_rx_slot (eigene Aufträge, Zustand st) ruht in diesem Prüfstand.
//   Arbiter davor (Vertrag ng/fpga/c2_naht.md §4.3, hier nachgebildet – den echten schreibt C2.11 in ng_rx_chain): zwei
//   Auftraggeber am Anschluss x_ld_*, Z (zweiter Auftraggeber, Vorrang) und T (ng_ton_det, niedrigster Vorrang). Die
//   Wahl wird gehalten, solange die Anforderung an x_ld_valid steht; der Besitz gilt bis x_fft_done (Auftrag mit FFT)
//   bzw. x_ld_done. Felder des Tonauftrags: x_ld_end = t_ld_end, x_ld_fft = 1, x_ld_norm = 1, x_ld_mix_en = 0, Rest 0.
//   Zweiter Auftraggeber Z: im Modus 1 Aufträge zu Zufallszeiten (mit/ohne FFT, mit/ohne Mischung, Fenster in den
//   letzten 127 Abtastwerten); in jedem Modus auf Anforderung eines Falls (Flag 1) genau im Takt, in dem der Prüfling
//   seinen Auftrag stellt (gezielter Zusammenstoß, Z geht vor).
//   Fall-Treiber (an Stelle von hnap_slotctl_bs, der Messwerte von ng_rx_slot und der Register): je Fall Rauschring leeren
//   (en-Puls), Referenzen (nr_stb mit PU, PG, e_ref), dann den Abtaststrom des Falls; das Ereignis (st_valid mit
//   st_ent, bs_cur_base, bs_cur_frame, bs_cur_sf, ng_ton nur in diesem Takt gültig) kommt ev_verz Takte nach dem
//   Abtastwert ev_idx; auf Wunsch ein zweites Ereignis während des laufenden Auftrags (muss übergangen werden) und
//   eine späte Referenz spaet_takt Takte nach t_fft_done. Wartet auf das Paket Typ 8 (Art 0) bzw. prüft die Stille
//   (Art 1: Ereignis darf nicht angenommen werden).
//   Paketbau ng_rxq_pack u_pk: k-Eingang am Prüfling; den ersten Eingang (start/v_start, Kopf h_*, Bytes in_*) treibt
//   im Modus 1 der Paket-Treiber mit den Sätzen aus +pack=, jeweils während einer Tonrechnung begonnen (das Tonpaket
//   wartet dann auf den Paketbau); wr_ready im Modus 1 zufällig.
//   Schlitz-Nachbild S (C2.14, „Datenschlitze daneben“): eigener Auftraggeber am EIGENEN Anschluss des ausgeschnittenen
//   Arbiters (i_ld_*: st, wlast_r, n0_r, dth_r – in ng_rx_slot der Schlitzablauf, der hinter jedem fremden Auftrag
//   zurücksteht). Je Fall mit Flag 3 drei Aufträge wie ng_rx_slot sie um ein Tonsymbol T1 stellt: k = 0 das Fenster
//   des Datensymbols davor (Fensterende des Tonsymbols − 68, mit FFT, st = S_SYJ), k = 1 das Rohfenster des
//   Referenzsymbols danach (Fensterende + 68, ohne FFT, S_RAWJ), k = 2 dasselbe Fenster mit FFT (S_F0J); jeweils 4 Takte
//   nach dem Takt, in dem das Fenster vollständig ist (ng_rx_slot.v Kopf „Takte“), der Auftrag k = 1 um sj_verz Takte
//   später (Fallwort 21). Geprüft wird, dass jeder Auftrag bedient wird, sein Fenster gültig ist (res_ok = 1: kein
//   Fensterfehler), er 64 Werte bekommt und – ohne gezielten Zusammenstoß – nicht warten muss.
//   ENTSCHEIDUNG C2.14: der zweite Auftraggeber Z meldet ein ungültiges Fenster (res_ok = 0) als Protokollfehler.
// Dateien (run_ton.py schreibt sie): Worte zu 64 bit (strom: 32 bit), eine Hexzahl je Zeile.
//   +faelle=  je Fall FW = 32 Worte: 0 Art (0 Paket erwartet, 1 Stille), 1 Flags (Bit 0 Ring vorher leeren, Bit 1
//             Zusammenstoß mit Z, Bit 2 zweites Ereignis, Bit 3 Schlitz-Nachbild S), 2 st_ent, 3 frame, 4 sf, 5 ng_ton,
//             6 rx_en, 7 en, 8 Anfang im Strom, 9 Länge, 10 ev_idx, 11 base_idx (vorzeichenbehaftet; bs_cur_base = t0 +
//             Anfang + base_idx − N0K), 12 Zahl der Referenzen davor, 13 Index der ersten Referenz in +ref=, 14 Takte
//             zwischen den Referenzen, 15 späte Referenz (0/1; die nächste in +ref=), 16 spaet_takt, 17 ev_verz,
//             18 Takte bis zum zweiten Ereignis, 19 Fallnummer, 20 Pause danach, 21 sj_verz (zusätzliche Takte vor dem
//             Auftrag k = 1 des Schlitz-Nachbilds), 22 … 31 0
//   +ref=     je Referenz 4 Worte: PU, PG, e_ref, 0
//   +strom=   je Abtastwert {I[31:16], Q[15:0]}
//   +pack=    je Satz PW = 480 Worte wie ng/tb/sw_rx/tb_sw_rx.v: 0 Art (0 start mit Bytes, 1 v_start), 1 h_c, 2 type,
//             3 userid, 4 stufe, 5 frame, 6 sf, 7 slot, 8 rv, 9 parity, 10 cfo, 11 tau8, 12 rssi_e_hi, 13 pg, 14 pu, 15 w5,
//             16 Bytezahl, 17 its, 18 merker, 19 Zahl der Tonrechnungen, die der Treiber vorher abwartet (er beginnt
//             das Paket dann mitten im Durchgang B), 20 … 31 0, 32 …: Bytes
//   +nf= +nstrom= +np= +modus=0|1 +cps=N +t0=H (hexadezimal) +seed=N +aus=Mitschrift +sum=Summenzeile +maxtakte=N
// Mitschrift (+aus=), je Zeile (Takte = Stand des Taktzählers an der steigenden Flanke, an der der Wert anliegt):
//   EV f takt angenommen | REF f takt an | SET f takt gt e_t NS Fmax lns nu rb lc ln lm | RING f hp w0 … w7 (Platz 0
//   zuerst, je {F[22:16], m[15:0]}) | Y f b re im | E f b e lam | LMAX f lmax | B f b t sn lam_sn delta a n m erk peg
//   | PKT takt n w0 … | T f t_ev t_win t_ldv t_ldr t_ldd t_fftd t_req t_start t_last | CNT f toene ereignisse nfft
//   | STILL f ereignisse | ZJ k t_anforderung t_annahme fft | PROT text | WD f
//   | SJ f k t_fenster t_anforderung t_annahme t_fertig res_ok werte (Schlitz-Nachbild, k = 0, 1, 2)
// Summenzeile: NG_TB_SIM PASS|FAIL faelle=… pakete=… ton=… zjobs=… sjobs=… prot=… wd=… takte=…  (Werte vergleicht
//   run_ton.py; sjobs = bediente Aufträge des Schlitz-Nachbilds)
// C3.25 (Tontafel 4, Ring nach Regel 2): Parameter REGEL = RING_REGEL des Prüflings (Vorgabe 1 = Stand C2); die
//   Tontafel wählt wie bisher TON_FILE. Mit REGEL = 2 schreibt der Prüfstand je entschiedener Referenz zusätzlich
//   R2 f takt ohne_signal stark neubeginn art zs n   (kl_o, kl_s, an_w && neub_w im Takt von ref_e; art_r, zs_r, n_r
//   sind der Stand VOR dieser Referenz). Die Zeile RING trägt in Bit 23 jedes Worts den Merker „ohne Signal“.
`timescale 1ns/1ps
`default_nettype none

module tb_ton;
    parameter         SIN_FILE  = "sin1024.hex";      // fpga_ng/rtl/rom (hnap_nco im Lader)
    parameter         TW_FILE   = "twiddle64.hex";    // fpga_ng/rtl/rom (hnap_fft64, TWF = 16)
    parameter         TON_FILE  = "schlitz_ton.hex";  // ng/rtl/rom
    parameter integer N0K       = 0;            // N0_KORR_BS des Prüflings
    parameter integer REGEL     = 1;            // C3.25: RING_REGEL des Prüflings (2 = Ring nach Regel 2)
    parameter integer MAXF      = 128;
    parameter integer FW        = 32;
    parameter integer MAXREF    = 4096;
    parameter integer MAXSTROM  = 65536;
    parameter integer MAXP      = 16;
    parameter integer PW        = 480;
    parameter integer WD_TAKTE  = 300000;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0]   fall  [0:MAXF*FW-1];
    reg [63:0]   refm  [0:MAXREF*4-1];
    reg [31:0]   strom [0:MAXSTROM-1];
    reg [63:0]   pack  [0:MAXP*PW-1];
    reg [1023:0] f_faelle, f_ref, f_strom, f_pack, f_aus, f_sum;
    integer      nf, nstrom, np, modus, seed, cps, fd;
    reg [31:0]   t0;
    integer      cyc;
    integer      prot, wd_n, npkt, nton, fnow;
    reg          faelle_fertig;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    // ================================================================== Abtaststrom im echten Zeitmaß
    reg                smp_stb;
    reg  [31:0]        t_abs;
    reg  signed [15:0] rx_i, rx_q;
    integer            fi, fed, fi_grenze, cps_cnt;
    reg                alt;

    always @(posedge clk) begin
        if (rst) begin
            smp_stb <= 1'b0;
            t_abs   <= 32'd0;
            rx_i    <= 16'sd0;
            rx_q    <= 16'sd0;
            fi      = 0;
            fed     = -1;
            cps_cnt = 7;
            alt     = 1'b0;
        end else begin
            smp_stb <= 1'b0;
            if (cps_cnt == 0) begin
                if (fi < fi_grenze && fi < nstrom) begin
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
        end
    end

    // ================================================================== Ringpuffer, Lader, FFT, Laderanschluss x_ld_*
    // Namen wie in ng_rx_slot.v, damit der wörtliche Ausschnitt passt; st, wlast_r, n0_r, dth_r sind dort Zustand und
    // Auftragsfelder des Schlitzablaufs (eigene Aufträge i_ld_valid). Hier treibt sie das Schlitz-Nachbild S (unten);
    // st = 0: kein eigener Auftrag. Die Zustandswerte wie ng_rx_slot.v:330-336.
    localparam [3:0]   S_RAWJ = 4'd2, S_F0J = 4'd5, S_SYJ = 4'd8;
    reg  [3:0]         st;
    reg  [31:0]        wlast_r, n0_r, dth_r;
    wire [7:0]         rb_addr;
    wire signed [15:0] rb_i, rb_q;
    wire [31:0]        rb_t_wr;
    wire               x_ld_valid, x_ld_fft, x_ld_norm, x_ld_mix_en, x_ld_from_en;
    wire [31:0]        x_ld_end, x_ld_mix_from, x_ld_nref, x_ld_theta, x_ld_dtheta;
    wire               x_ld_ready, x_ld_done, x_fft_done, x_raw_valid, x_fft_valid;
    wire [5:0]         lo_idx, fft_idx;
    wire signed [23:0] lo_re, lo_im, fft_re, fft_im;
    wire [37:0]        ld_res_energy;
    wire [3:0]         ld_res_exp;
    wire               ld_res_ok;
    wire [31:0]        ld_res_theta_next;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(smp_stb), .t_abs(t_abs), .in_i(rx_i), .in_q(rx_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    // wörtlich aus ng/rtl/ng_rx_slot.v: Zuteilung (ls_x_r, own_*), hnap_rx_load u_ld, hnap_fft64 u_fft
`include "lader_c2.vh"

    // ================================================================== Arbiter am Laderanschluss (Naht §4.3)
    // Z = zweiter Auftraggeber (Vorrang), T = ng_ton_det. a_req_r: Anforderung steht an x_ld_valid (Wahl a_sel_r
    // gehalten); a_own_r: Lader und FFT vergeben bis x_fft_done (a_fft_r) bzw. x_ld_done.
    reg         z_ld_valid, z_ld_fft, z_ld_mix_en;
    reg  [31:0] z_ld_end, z_ld_theta, z_ld_dtheta;
    wire        t_ld_valid;
    wire [31:0] t_ld_end;
    reg         a_req_r, a_sel_r, a_own_r, a_fft_r;

    assign x_ld_valid    = a_req_r;
    assign x_ld_norm     = 1'b1;
    assign x_ld_from_en  = 1'b0;
    assign x_ld_mix_from = 32'd0;
    assign x_ld_fft    = a_sel_r ? 1'b1 : z_ld_fft;
    assign x_ld_mix_en = a_sel_r ? 1'b0 : z_ld_mix_en;
    assign x_ld_end    = a_sel_r ? t_ld_end : z_ld_end;
    assign x_ld_nref   = a_sel_r ? 32'd0 : z_ld_end;
    assign x_ld_theta  = a_sel_r ? 32'd0 : z_ld_theta;
    assign x_ld_dtheta = a_sel_r ? 32'd0 : z_ld_dtheta;

    always @(posedge clk) begin
        if (rst) begin
            a_req_r <= 1'b0;
            a_sel_r <= 1'b0;
            a_own_r <= 1'b0;
            a_fft_r <= 1'b0;
        end else if (!a_req_r && !a_own_r) begin
            if (z_ld_valid) begin
                a_req_r <= 1'b1;
                a_sel_r <= 1'b0;
            end else if (t_ld_valid) begin
                a_req_r <= 1'b1;
                a_sel_r <= 1'b1;
            end
        end else if (a_req_r) begin
            if (x_ld_ready) begin
                a_req_r <= 1'b0;
                a_own_r <= 1'b1;
                a_fft_r <= x_ld_fft;
            end
        end else if (a_fft_r ? x_fft_done : x_ld_done) begin
            a_own_r <= 1'b0;
        end
    end

    wire t_ld_ready  = a_req_r && a_sel_r && x_ld_ready;
    wire z_ld_ready  = a_req_r && !a_sel_r && x_ld_ready;
    wire t_ld_done   = x_ld_done && a_own_r && a_sel_r;
    wire t_fft_valid = x_fft_valid && a_own_r && a_sel_r;
    wire t_fft_done  = x_fft_done && a_own_r && a_sel_r;
    wire z_ld_done   = x_ld_done && a_own_r && !a_sel_r;
    wire z_fft_done  = x_fft_done && a_own_r && !a_sel_r;
    wire z_raw_valid = x_raw_valid && a_own_r && !a_sel_r;
    wire z_fft_valid = x_fft_valid && a_own_r && !a_sel_r;

    // ================================================================== Prüfling ng_ton_det
    reg          en_r, rx_en_r;
    reg  [23:0]  ng_ton_r;
    reg          st_valid_r;
    reg  [11:0]  st_ent_r;
    reg  [31:0]  bs_base_r;
    reg  [15:0]  bs_frame_r;
    reg  [2:0]   bs_sf_r;
    reg          nr_stb_r;
    reg  [39:0]  nr_pu_r, nr_pg_r;
    reg  [3:0]   nr_eref_r;

    wire         k_req, k_start, k_done, k_ok, k_valid, k_ready, k_last, cnt_ton;
    wire [3:0]   k_type;
    wire [15:0]  k_frame, k_rssi;
    wire [2:0]   k_sf;
    wire [1:0]   k_slot;
    wire [31:0]  k_cfo, k_w5;
    wire [8:0]   k_tau8;
    wire [39:0]  k_pg, k_pu;
    wire [5:0]   k_len, k_its;
    wire [7:0]   k_data;

    ng_ton_det #(.N0_KORR_BS(N0K), .TON_FILE(TON_FILE), .RING_REGEL(REGEL)) u_ton (
        .clk(clk), .rst(rst), .en(en_r), .ng_ton(ng_ton_r),
        .rx_en(rx_en_r), .st_valid(st_valid_r), .st_ent(st_ent_r), .bs_cur_base(bs_base_r),
        .bs_cur_frame(bs_frame_r), .bs_cur_sf(bs_sf_r),
        .nr_stb(nr_stb_r), .nr_pu(nr_pu_r), .nr_pg(nr_pg_r), .nr_eref(nr_eref_r),
        .t_ld_valid(t_ld_valid), .t_ld_ready(t_ld_ready), .t_ld_end(t_ld_end), .t_ld_done(t_ld_done),
        .t_fft_valid(t_fft_valid), .t_fft_done(t_fft_done), .fft_idx(fft_idx), .fft_re(fft_re), .fft_im(fft_im),
        .ld_res_exp(ld_res_exp), .ld_res_ok(ld_res_ok), .ld_res_energy(ld_res_energy), .rb_t_wr(rb_t_wr),
        .k_req(k_req), .k_start(k_start), .k_done(k_done), .k_type(k_type), .k_frame(k_frame), .k_sf(k_sf),
        .k_slot(k_slot), .k_cfo(k_cfo), .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu),
        .k_w5(k_w5), .k_len(k_len), .k_ok(k_ok), .k_its(k_its), .k_valid(k_valid), .k_ready(k_ready),
        .k_data(k_data), .k_last(k_last),
        .cnt_ton(cnt_ton)
    );

    // ================================================================== Paketbau ng_rxq_pack
    reg          p_st_r, p_vst_r;           // Treiber möchte start bzw. v_start
    reg          h_c_r;
    reg  [3:0]   h_type_r, h_user_r, h_stufe_r;
    reg  [15:0]  h_frame_r, h_rssi_r;
    reg  [2:0]   h_sf_r;
    reg  [1:0]   h_slot_r, h_rv_r;
    reg          h_par_r;
    reg  [31:0]  h_cfo_r, h_w5_r;
    reg  [8:0]   h_tau_r;
    reg  [39:0]  h_pg_r, h_pu_r;
    reg          in_valid_r, in_last_r, in_merker_r;
    reg  [7:0]   in_data_r;
    reg  [4:0]   in_its_r;
    reg          wr_rdy_r;
    wire         pk_idle, in_ready, pk_done, cnt_ok, cnt_bad, err_len, wr_valid, wr_last;
    wire [31:0]  wr_data;
    wire         start_w  = p_st_r && pk_idle;
    wire         vstart_w = p_vst_r && pk_idle;
    assign k_done = pk_done;

    ng_rxq_pack u_pk (
        .clk(clk), .rst(rst),
        .start(start_w), .abbruch(1'b0), .idle(pk_idle), .h_type(h_type_r), .h_userid(h_user_r), .h_stufe(h_stufe_r),
        .h_frame(h_frame_r), .h_sf(h_sf_r), .h_slot(h_slot_r), .h_rv(h_rv_r), .h_parity(h_par_r), .h_cfo(h_cfo_r),
        .h_tau8(h_tau_r), .h_rssi_e_hi(h_rssi_r), .h_pg(h_pg_r), .h_pu(h_pu_r), .h_c(h_c_r), .h_w5(h_w5_r),
        .v_start(vstart_w),
        .k_req(k_req), .k_start(k_start), .k_type(k_type), .k_frame(k_frame), .k_sf(k_sf), .k_slot(k_slot),
        .k_cfo(k_cfo), .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu), .k_w5(k_w5), .k_len(k_len),
        .k_ok(k_ok), .k_its(k_its), .k_valid(k_valid), .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
        .in_valid(in_valid_r), .in_ready(in_ready), .in_data(in_data_r), .in_last(in_last_r), .in_its(in_its_r),
        .in_merker(in_merker_r),
        .done(pk_done), .cnt_ok(cnt_ok), .cnt_bad(cnt_bad), .err_len(err_len),
        .wr_valid(wr_valid), .wr_ready(wr_rdy_r), .wr_data(wr_data), .wr_last(wr_last)
    );

    // ================================================================== Zufall (Modus 1): wr_ready
    reg [31:0] rs_r;
    always @(posedge clk) begin
        if (rst) begin
            rs_r     <= 32'h1234_5678 ^ seed;
            wr_rdy_r <= 1'b1;
        end else begin
            rs_r     <= xs(rs_r);
            wr_rdy_r <= (modus != 1) || (rs_r[10:8] != 3'd0);
        end
    end

    // ================================================================== zweiter Auftraggeber Z am Lader
    // koll_f: Fallnummer + 1, in dem Z genau im Takt des Tonauftrags anfordern soll (0 = nicht); koll_ist: bedient
    reg  [31:0] rz;
    integer     z_gap, z_n, z_nfft, z_rawc, z_fftc, z_treq, koll_f, koll_ist, z_bad;
    reg         z_run, z_isfft;
    wire        koll_jetzt = (koll_f != 0) && (koll_f != koll_ist) && (u_ton.st_r == 4'd1) && u_ton.win_ok;

    always @(posedge clk) begin
        if (rst) begin
            z_ld_valid  <= 1'b0;
            z_ld_fft    <= 1'b0;
            z_ld_mix_en <= 1'b0;
            z_ld_end    <= 32'd0;
            z_ld_theta  <= 32'd0;
            z_ld_dtheta <= 32'd0;
            z_run       <= 1'b0;
            z_isfft     <= 1'b0;
            rz          <= 32'h2468_ACE1 ^ seed;
            z_gap = 3000; z_n = 0; z_nfft = 0; z_rawc = 0; z_fftc = 0; z_treq = 0; koll_ist = 0; z_bad = 0;
        end else begin
            rz <= xs(rz);
            // Fensterfehler eines Auftrags von Z (sein Fenster liegt in den letzten 127 Abtastwerten: muss gültig sein)
            if (z_ld_done && !ld_res_ok) begin
                z_bad = z_bad + 1;
                $fwrite(fd, "PROT Takt %0d: Fenster des zweiten Auftraggebers ungültig (res_ok = 0)\n", cyc);
            end
            if (z_ld_valid && z_ld_ready) begin
                z_ld_valid <= 1'b0;
                z_run      <= 1'b1;
                z_isfft    <= z_ld_fft;
                $fwrite(fd, "ZJ %0d %0d %0d %0d\n", z_n, z_treq, cyc, z_ld_fft);
                z_n = z_n + 1;
                if (z_ld_fft)
                    z_nfft = z_nfft + 1;
            end else if (!z_ld_valid && !z_run && (koll_jetzt || (modus == 1 && z_gap == 0 && fed > 200 && !faelle_fertig))) begin
                // C2.14: nach dem letzten Fall kein neuer Zufallsauftrag mehr – sonst läuft im Nachlauf (2 000 Takte)
                // noch ein Auftrag, dessen Werte die Schlussprüfung „64 Werte je Auftrag“ nicht mehr sieht
                z_ld_valid  <= 1'b1;
                z_ld_fft    <= koll_jetzt ? 1'b1 : rz[3];
                z_ld_mix_en <= rz[4];
                z_ld_end    <= rb_t_wr - 32'd1 - {26'd0, rz[10:5]};
                z_ld_theta  <= {rz[15:0], rz[31:16]};
                z_ld_dtheta <= {{8{rz[20]}}, rz[20:0], 3'd0};
                z_treq = cyc + 1;
                z_gap  = 300 + (rz[27:16] % 5000);
                if (koll_jetzt)
                    koll_ist = koll_f;
            end else if (z_gap != 0) begin
                z_gap = z_gap - 1;
            end
            if (z_run && (z_isfft ? z_fft_done : z_ld_done))
                z_run <= 1'b0;
            if (z_raw_valid)
                z_rawc = z_rawc + 1;
            if (z_fft_valid)
                z_fftc = z_fftc + 1;
        end
    end

    // ================================================================== Schlitz-Nachbild S am eigenen Laderanschluss
    // Der Fall-Treiber setzt sj_wend, sj_verz und dann sj_f = Fallnummer + 1 (0 = kein Nachbild); dieser Block arbeitet
    // die drei Aufträge k = 0, 1, 2 ab (Kopf „Schlitz-Nachbild“) und meldet mit sj_k = 3, dass er fertig ist.
    // sj_ph: 0 wartet auf das Fenster (und sj_warte Takte), 1 Auftrag steht (i_ld_valid), 2 läuft.
    integer     sj_f, sj_lauf, sj_k, sj_ph, sj_warte, sj_verz, sj_tfen, sj_treq, sj_tfire, sj_n, sj_ok, sj_nj;
    reg  [31:0] sj_wend;
    reg         sj_da;                                      // seit dem Reset kam ein Abtastwert (rb_t_wr gilt)
    wire [31:0] sj_end = (sj_k == 0) ? (sj_wend - 32'd68) : (sj_wend + 32'd68);
    wire [31:0] sj_alt = rb_t_wr - sj_end - 32'd1;          // ≥ 0 als s32: Fenster vollständig

    always @(posedge clk) begin
        if (rst) begin
            st      <= 4'd0;
            wlast_r <= 32'd0;
            n0_r    <= 32'd0;
            dth_r   <= 32'd0;
            sj_da   <= 1'b0;
            sj_lauf = 0; sj_k = 3; sj_ph = 0; sj_warte = 2; sj_tfen = 0; sj_treq = 0; sj_tfire = 0; sj_n = 0;
            sj_ok = 0; sj_nj = 0;
        end else begin
            if (smp_stb)
                sj_da <= 1'b1;
            if ((sj_f != 0) && (sj_f != sj_lauf)) begin
                sj_lauf  = sj_f;
                sj_k     = 0;
                sj_ph    = 0;
                sj_warte = 2;
                sj_tfen  = 0;
            end else if ((sj_f != 0) && (sj_k < 3)) begin
                if (smp_stb && (t_abs == sj_end))
                    sj_tfen = cyc;
                if (sj_ph == 0) begin
                    // Auftrag 4 Takte nach dem Takt, in dem das Fenster vollständig ist (rb_t_wr gilt einen Takt danach)
                    if (sj_da && !sj_alt[31]) begin
                        if (sj_warte == 0) begin
                            st      <= (sj_k == 0) ? S_SYJ : ((sj_k == 1) ? S_RAWJ : S_F0J);
                            wlast_r <= sj_end;
                            n0_r    <= sj_end - 32'd65;
                            dth_r   <= 32'h0012_3457 * (sj_k + 1);
                            sj_treq = cyc + 1;
                            sj_n    = 0;
                            sj_ok   = 0;
                            sj_ph   = 1;
                        end else begin
                            sj_warte = sj_warte - 1;
                        end
                    end
                end else if (sj_ph == 1) begin
                    if (i_ld_fire) begin
                        st       <= 4'd0;
                        sj_tfire = cyc;
                        sj_ph    = 2;
                    end
                end else begin
                    if ((sj_k == 1) ? (lo_raw_valid && own_i) : (fft_valid && own_i))
                        sj_n = sj_n + 1;
                    if (i_ld_done)
                        sj_ok = ld_res_ok ? 1 : 0;
                    if ((sj_k == 1) ? i_ld_done : i_fft_done) begin
                        $fwrite(fd, "SJ %0d %0d %0d %0d %0d %0d %0d %0d\n", sj_lauf - 1, sj_k, sj_tfen, sj_treq, sj_tfire,
                                cyc, sj_ok, sj_n);
                        sj_nj    = sj_nj + 1;
                        sj_k     = sj_k + 1;
                        sj_ph    = 0;
                        sj_warte = 2 + ((sj_k == 1) ? sj_verz : 0);
                    end
                end
            end
        end
    end

    // ================================================================== Mitschrift und Protokollprüfungen
    integer    pn, i, k8;
    integer    nev, ncnt, nfftv, nfft_fall;
    integer    t_ev, t_win, t_ldv, t_ldr, t_ldd, t_fftd, t_req, t_start, t_last;
    reg [31:0] wend_soll;                   // Fensterende des laufenden Falls (für t_win)
    reg [31:0] pw [0:255];
    reg        ldv_d, ldr_d, kreq_d, kst_d;
    reg [31:0] lde_d;
    reg [3:0]  st_d;
    reg        errv_d;
    reg [2:0]  hp_i;

    always @(posedge clk) begin
        if (rst) begin
            cyc <= 0;
        end else begin
            cyc <= cyc + 1;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            pn = 0; nev = 0; ncnt = 0; nfftv = 0; nfft_fall = 0;
            t_ev = 0; t_win = 0; t_ldv = 0; t_ldr = 0; t_ldd = 0; t_fftd = 0; t_req = 0; t_start = 0; t_last = 0;
            ldv_d  <= 1'b0;
            ldr_d  <= 1'b0;
            lde_d  <= 32'd0;
            kreq_d <= 1'b0;
            kst_d  <= 1'b0;
            st_d   <= 4'd0;
            errv_d <= 1'b0;
        end else begin
            // ---- Ereignis (angenommen = der Prüfling war frei und die Bedingung der Naht §4.1 gilt)
            if (st_valid_r) begin
                $fwrite(fd, "EV %0d %0d %0d\n", fnow, cyc, (u_ton.ev && (u_ton.st_r == 4'd0)) ? 1 : 0);
                if (u_ton.ev && (u_ton.st_r == 4'd0))
                    t_ev = cyc;
            end
            if (smp_stb && (t_abs == wend_soll))
                t_win = cyc;
            // ---- Ladeauftrag: steht mit unverändertem Fensterende bis t_ld_ready
            if (ldv_d && !ldr_d && !t_ld_valid) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: t_ld_valid ohne t_ld_ready zurückgenommen\n", fnow, cyc);
            end
            if (ldv_d && !ldr_d && t_ld_valid && (t_ld_end != lde_d)) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: t_ld_end ändert sich bei stehendem Auftrag\n", fnow, cyc);
            end
            if (t_ld_valid && !ldv_d)
                t_ldv = cyc;
            if (t_ld_valid && t_ld_ready) begin
                t_ldr = cyc;
                nfftv = 0;
            end
            ldv_d <= t_ld_valid;
            ldr_d <= t_ld_ready;
            lde_d <= t_ld_end;
            if (t_ld_done)
                t_ldd = cyc;
            if (t_fft_valid)
                nfftv = nfftv + 1;
            if (t_fft_done) begin
                t_fftd = cyc;
                nfft_fall = nfftv;
                if (nfftv != 64) begin
                    prot = prot + 1;
                    $fwrite(fd, "PROT Fall %0d Takt %0d: %0d FFT-Werte statt 64\n", fnow, cyc, nfftv);
                end
            end
            // ---- Paketanmeldung: k_req steht bis k_start, Nutzbytes nur, wenn der Paketbau sie annimmt
            if (kreq_d && !kst_d && !k_req) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: k_req ohne k_start zurückgenommen\n", fnow, cyc);
            end
            if (k_req && !kreq_d)
                t_req = cyc;
            if (k_start)
                t_start = cyc;
            kreq_d <= k_req;
            kst_d  <= k_start;
            if (k_valid && !k_ready) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: k_valid ohne k_ready\n", fnow, cyc);
            end
            if (k_req && ((k_type != 4'd8) || (k_cfo != 32'd0) || (k_tau8 != 9'd0) || (k_pg != 40'd0) || (k_pu != 40'd0))) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: Kopffelder k_type/k_cfo/k_tau8/k_pg/k_pu\n", fnow, cyc);
            end
            // ---- Überlauf der FFT (darf nie 1 werden)
            if (fft_ovf && !errv_d) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: Überlauf in hnap_fft64\n", cyc);
            end
            errv_d <= fft_ovf;
            // ---- Zwischenwerte des Prüflings (Hierarchienamen, Kopf von ng_ton_det.v „Beobachtung“)
            if (u_ton.ref_e)
                $fwrite(fd, "REF %0d %0d %0d\n", fnow, cyc, u_ton.an_w ? 1 : 0);
            if (u_ton.ref_e && (REGEL == 2))        // C3.25: Klasse, Neubeginn und Stand des Rings vor dieser Referenz
                $fwrite(fd, "R2 %0d %0d %0d %0d %0d %0d %0d %0d\n", fnow, cyc, u_ton.kl_o ? 1 : 0, u_ton.kl_s ? 1 : 0,
                        (u_ton.an_w && u_ton.neub_w) ? 1 : 0, u_ton.art_r ? 1 : 0, u_ton.zs_r, u_ton.n_r);
            if (u_ton.fv_r)
                $fwrite(fd, "Y %0d %0d %05h %05h\n", fnow, u_ton.fidx_r, u_ton.y_re, u_ton.y_im);
            if (u_ton.l_we)
                $fwrite(fd, "E %0d %0d %09h %04h\n", fnow, u_ton.bx_r, u_ton.dp_r[35:0], u_ton.lam_r);
            if (u_ton.res_we)
                $fwrite(fd, "B %0d %0d %0d %010h %04h %04h %0d %0d %0d %0d %02h\n", fnow, u_ton.bx_r, u_ton.tab_t,
                        u_ton.sn_r, u_ton.lam_r, u_ton.dl_r, u_ton.ea_r ? 1 : 0, u_ton.en_w ? 1 : 0,
                        u_ton.em_r ? 1 : 0, u_ton.erk_w ? 1 : 0, u_ton.peg_r);
            if ((u_ton.st_r == 4'd7) && (st_d == 4'd6)) begin
                $fwrite(fd, "SET %0d %0d %0d %0d %05h %02h %04h %04h %04h %04h %04h %04h\n", fnow, cyc,
                        u_ton.gt_r ? 1 : 0, u_ton.exp_r, u_ton.ns_r, u_ton.fmax_r, u_ton.lns_r, u_ton.nu_r, u_ton.rb_r,
                        u_ton.lc_r, u_ton.ln_r, u_ton.lm_r);
                hp_i = u_ton.hp_r;
                $fwrite(fd, "RING %0d %0d", fnow, hp_i);
                for (k8 = 0; k8 < 8; k8 = k8 + 1)
                    $fwrite(fd, " %06h", u_ton.ring[(hp_i + k8[2:0]) & 3'd7]);
                $fwrite(fd, "\n");
            end
            if ((u_ton.st_r == 4'd8) && (st_d == 4'd7))
                $fwrite(fd, "LMAX %0d %04h\n", fnow, u_ton.lmax_r);
            st_d <= u_ton.st_r;
            if (cnt_ton)
                ncnt = ncnt + 1;
            if (t_ld_valid || k_req || cnt_ton || (u_ton.st_r != 4'd0))
                nev = nev + 1;
            // ---- RXQ-Worte
            if (wr_valid && wr_rdy_r) begin
                if (pn < 256)
                    pw[pn] = wr_data;
                pn = pn + 1;
                if (wr_last) begin
                    $fwrite(fd, "PKT %0d %0d", cyc, pn);
                    for (i = 0; i < pn && i < 256; i = i + 1)
                        $fwrite(fd, " %08h", pw[i]);
                    $fwrite(fd, "\n");
                    if ((pw[0][31:24] == 8'hA7) && (pw[0][23:20] == 4'd8)) begin
                        nton   = nton + 1;
                        t_last = cyc;
                    end
                    pn   = 0;
                    npkt = npkt + 1;
                end
            end
        end
    end

    // ================================================================== Fall-Treiber
    // Alle Treiber arbeiten an der FALLENDEN Flanke (wie ng/tb/sw_rx/tb_sw_rx.v): dort laufen keine Prozesse des
    // Prüflings, gesetzte Werte stehen bis zur nächsten steigenden Flanke.
    task automatic warte(input integer n);
        integer k;
        begin
            for (k = 0; k < n; k = k + 1)
                @(negedge clk);
        end
    endtask

    task automatic ref_puls(input integer r);
        begin
            nr_pu_r   <= refm[4 * r + 0][39:0];
            nr_pg_r   <= refm[4 * r + 1][39:0];
            nr_eref_r <= refm[4 * r + 2][3:0];
            nr_stb_r  <= 1'b1;
            @(negedge clk);
            nr_stb_r  <= 1'b0;
            nr_pu_r   <= 40'hAA_5555_AAAA;          // Messwerte gelten nur im Takt von nr_stb
            nr_pg_r   <= 40'h55_AAAA_5555;
            nr_eref_r <= 4'hF;
        end
    endtask

    task automatic ereignis(input [11:0] ent, input [31:0] base, input [15:0] frame, input [2:0] sf, input [23:0] ton);
        begin
            st_ent_r   <= ent;
            bs_base_r  <= base;
            bs_frame_r <= frame;
            bs_sf_r    <= sf;
            ng_ton_r   <= ton;
            st_valid_r <= 1'b1;
            @(negedge clk);
            st_valid_r <= 1'b0;
            st_ent_r   <= 12'hB00;                  // Begleitwerte gelten nur im Takt des Ereignisses
            bs_base_r  <= 32'hDEAD_BEEF;
            bs_frame_r <= 16'hBAD0;
            bs_sf_r    <= 3'd7;
            ng_ton_r   <= 24'hFFFFFF;
        end
    endtask

    task automatic fall_lauf(input integer f);
        integer b, art, flags, s0, len, ev_idx, nrv, r0, rabst, nrs, sp_takt, ev_verz, ev2, nachlauf, k, tw;
        integer nton0, nev0, ncnt0;
        reg [31:0] base;
        begin
            b       = f * FW;
            art     = fall[b + 0];
            flags   = fall[b + 1];
            s0      = fall[b + 8];
            len     = fall[b + 9];
            ev_idx  = fall[b + 10];
            nrv     = fall[b + 12];
            r0      = fall[b + 13];
            rabst   = fall[b + 14];
            nrs     = fall[b + 15];
            sp_takt = fall[b + 16];
            ev_verz = fall[b + 17];
            ev2     = fall[b + 18];
            nachlauf = fall[b + 20];
            fnow    = fall[b + 19];
            base    = t0 + fall[b + 8][31:0] + fall[b + 11][31:0] - N0K;
            wend_soll = t0 + fall[b + 8][31:0] + fall[b + 11][31:0] + 32'd65;
            nton0 = nton; nev0 = nev; ncnt0 = ncnt;
            t_ev = 0; t_win = 0; t_ldv = 0; t_ldr = 0; t_ldd = 0; t_fftd = 0; t_req = 0; t_start = 0; t_last = 0;
            nfft_fall = 0;
            // Rauschring leeren (en = 0 für 4 Takte), dann en des Falls
            if (flags & 1) begin
                en_r <= 1'b0;
                warte(4);
            end
            en_r    <= fall[b + 7][0];
            rx_en_r <= fall[b + 6][0];
            warte(2);
            // Referenzen vor dem Symbol
            for (k = 0; k < nrv; k = k + 1) begin
                ref_puls(r0 + k);
                warte(rabst);
            end
            // Abtaststrom des Falls freigeben; Ereignis ev_verz Takte nach dem Abtastwert ev_idx
            koll_f    = (flags & 2) ? (fnow + 1) : 0;
            sj_wend   = wend_soll;
            sj_verz   = fall[b + 21];
            sj_f      = (flags & 8) ? (fnow + 1) : 0;
            fi_grenze = s0 + len;
            while (fed < s0 + ev_idx)
                @(negedge clk);
            warte(ev_verz);
            ereignis(fall[b + 2][11:0], base, fall[b + 3][15:0], fall[b + 4][2:0], fall[b + 5][23:0]);
            // zweites Ereignis während des laufenden Auftrags: anderes Tonsymbol, anderer Rahmen – muss übergangen werden
            if (flags & 4) begin
                warte(ev2);
                ereignis(fall[b + 2][11:0] ^ 12'h040, base + 32'd68, fall[b + 3][15:0] + 16'd1, fall[b + 4][2:0] + 3'd1,
                         24'h000001);
            end
            // späte Referenz: sp_takt Takte nach dem Takt von t_fft_done (0 = im selben Takt)
            if (nrs != 0) begin
                tw = cyc;
                while (!t_fft_done && (cyc - tw < WD_TAKTE))
                    @(negedge clk);
                warte(sp_takt);
                ref_puls(r0 + nrv);
            end
            if (art == 0) begin
                tw = cyc;
                while ((nton == nton0) && (cyc - tw < WD_TAKTE))
                    @(negedge clk);
                if (nton == nton0) begin
                    wd_n = wd_n + 1;
                    $fwrite(fd, "WD %0d\n", fnow);
                end
            end
            // Strom des Falls zu Ende spielen
            tw = cyc;
            while ((fed < s0 + len - 1) && (cyc - tw < WD_TAKTE))
                @(negedge clk);
            if (art != 0) begin
                warte(4000);
                $fwrite(fd, "STILL %0d %0d\n", fnow, nev - nev0);
            end
            // Schlitz-Nachbild: seine drei Aufträge müssen bedient sein
            if (sj_f != 0) begin
                tw = cyc;
                while (!((sj_lauf == sj_f) && (sj_k == 3)) && (cyc - tw < WD_TAKTE))
                    @(negedge clk);
                if (!((sj_lauf == sj_f) && (sj_k == 3))) begin
                    wd_n = wd_n + 1;
                    $fwrite(fd, "WD %0d Schlitz-Nachbild Auftrag %0d\n", fnow, sj_k);
                end
                sj_f = 0;
            end
            warte(4);
            $fwrite(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", fnow, t_ev, t_win, t_ldv, t_ldr, t_ldd, t_fftd,
                    t_req, t_start, t_last);
            $fwrite(fd, "CNT %0d %0d %0d %0d\n", fnow, ncnt - ncnt0, nev - nev0, nfft_fall);
            koll_f = 0;
            warte(nachlauf);
        end
    endtask

    task automatic faelle;
        integer f;
        begin
            for (f = 0; f < nf; f = f + 1)
                fall_lauf(f);
            faelle_fertig = 1'b1;
        end
    endtask

    // ================================================================== Paket-Treiber (erster Eingang von ng_rxq_pack)
    task automatic pack_lauf;
        integer p, b, n, k, art, done0, tw, ws;
        reg [63:0] w;
        begin
            for (p = 0; p < np; p = p + 1) begin
                b   = p * PW;
                art = pack[b + 0];
                // so viele Tonrechnungen abwarten und mitten im Durchgang B beginnen (FFT-Platz 20, erster Takt): das
                // Tonpaket, das rund 220 Takte später ansteht, muss dann auf den Paketbau warten
                ws  = pack[b + 19];
                while ((ws > 0) && !faelle_fertig) begin
                    @(negedge clk);
                    if ((u_ton.st_r == 4'd8) && (u_ton.bx_r == 6'd20) && (u_ton.cc_r == 4'd0))
                        ws = ws - 1;
                end
                if (!faelle_fertig) begin
                    h_c_r     <= pack[b + 1][0];
                    h_type_r  <= pack[b + 2][3:0];
                    h_user_r  <= pack[b + 3][3:0];
                    h_stufe_r <= pack[b + 4][3:0];
                    h_frame_r <= pack[b + 5][15:0];
                    h_sf_r    <= pack[b + 6][2:0];
                    h_slot_r  <= pack[b + 7][1:0];
                    h_rv_r    <= pack[b + 8][1:0];
                    h_par_r   <= pack[b + 9][0];
                    h_cfo_r   <= pack[b + 10][31:0];
                    h_tau_r   <= pack[b + 11][8:0];
                    h_rssi_r  <= pack[b + 12][15:0];
                    h_pg_r    <= pack[b + 13][39:0];
                    h_pu_r    <= pack[b + 14][39:0];
                    h_w5_r    <= pack[b + 15][31:0];
                    n         = pack[b + 16];
                    done0     = npkt;
                    if (art == 1)
                        p_vst_r <= 1'b1;
                    else
                        p_st_r <= 1'b1;
                    while (!pk_idle)
                        @(negedge clk);
                    @(negedge clk);                     // angenommen an der steigenden Flanke dazwischen
                    p_st_r  <= 1'b0;
                    p_vst_r <= 1'b0;
                    for (k = 0; k < n && art == 0; k = k + 1) begin
                        w = pack[b + 32 + k];
                        in_valid_r  <= 1'b1;
                        in_data_r   <= w[7:0];
                        in_last_r   <= (k == n - 1);
                        in_its_r    <= pack[b + 17][4:0];
                        in_merker_r <= pack[b + 18][0];
                        while (!in_ready)
                            @(negedge clk);
                        @(negedge clk);
                        in_valid_r <= 1'b0;
                        in_last_r  <= 1'b0;
                        if ((xs(seed + k + 3 * p) % 5) == 0)
                            warte(1 + (xs(seed + k) % 4));
                    end
                    tw = cyc;
                    while ((npkt == done0) && (cyc - tw < WD_TAKTE))
                        @(negedge clk);
                end
            end
        end
    endtask

    // ================================================================== Hauptablauf
    initial begin
        if (!$value$plusargs("faelle=%s", f_faelle)) f_faelle = "faelle.hex";
        if (!$value$plusargs("ref=%s", f_ref))       f_ref    = "ref.hex";
        if (!$value$plusargs("strom=%s", f_strom))   f_strom  = "strom.hex";
        if (!$value$plusargs("pack=%s", f_pack))     f_pack   = "pack.hex";
        if (!$value$plusargs("aus=%s", f_aus))       f_aus    = "aus.txt";
        if (!$value$plusargs("sum=%s", f_sum))       f_sum    = "sim.sum";
        if (!$value$plusargs("nf=%d", nf))           nf       = 0;
        if (!$value$plusargs("nstrom=%d", nstrom))   nstrom   = 0;
        if (!$value$plusargs("np=%d", np))           np       = 0;
        if (!$value$plusargs("modus=%d", modus))     modus    = 0;
        if (!$value$plusargs("cps=%d", cps))         cps      = 128;
        if (!$value$plusargs("t0=%h", t0))           t0       = 32'd1000;
        if (!$value$plusargs("seed=%d", seed))       seed     = 1;
        if (nf > 0) begin
            $readmemh(f_faelle, fall);
            $readmemh(f_ref, refm);
            $readmemh(f_strom, strom);
        end
        if (np > 0)
            $readmemh(f_pack, pack);
        fd = $fopen(f_aus, "w");
        prot = 0; wd_n = 0; npkt = 0; nton = 0; fnow = -1; faelle_fertig = 1'b0; fi_grenze = 0; koll_f = 0;
        wend_soll = 32'd0; sj_f = 0; sj_verz = 0; sj_wend = 32'd0;
        en_r = 1'b0; rx_en_r = 1'b0; ng_ton_r = 24'd0; st_valid_r = 1'b0; st_ent_r = 12'd0; bs_base_r = 32'd0;
        bs_frame_r = 16'd0; bs_sf_r = 3'd0; nr_stb_r = 1'b0; nr_pu_r = 40'd0; nr_pg_r = 40'd0; nr_eref_r = 4'd0;
        p_st_r = 1'b0; p_vst_r = 1'b0; h_c_r = 1'b0; h_type_r = 4'd0; h_user_r = 4'd0; h_stufe_r = 4'd0;
        h_frame_r = 16'd0; h_rssi_r = 16'd0; h_sf_r = 3'd0; h_slot_r = 2'd0; h_rv_r = 2'd0; h_par_r = 1'b0;
        h_cfo_r = 32'd0; h_w5_r = 32'd0; h_tau_r = 9'd0; h_pg_r = 40'd0; h_pu_r = 40'd0;
        in_valid_r = 1'b0; in_last_r = 1'b0; in_merker_r = 1'b0; in_data_r = 8'd0; in_its_r = 5'd0;
        rst = 1'b1;
        warte(5);
        rst = 1'b0;
        warte(5);
        fork
            faelle;
            pack_lauf;
        join
        warte(2000);                        // Nachlauf: letzter Auftrag des zweiten Auftraggebers
        schluss(0);
    end

    // Summenzeile schreiben und enden; zeit = 1: Zeitgrenze +maxtakte erreicht (ein Treiber hängt) – zählt als Fehler
    task automatic schluss(input integer zeit);
        integer fs;
        begin
            if ((z_rawc != 64 * (z_n - z_nfft)) || (z_fftc != 64 * z_nfft)) begin
                prot = prot + 1;
                $fwrite(fd, "PROT zweiter Auftraggeber: %0d Rohwerte, %0d FFT-Werte bei %0d Aufträgen (%0d mit FFT)\n",
                        z_rawc, z_fftc, z_n, z_nfft);
            end
            prot = prot + z_bad;
            fs = $fopen(f_sum, "w");
            $fwrite(fs, "NG_TB_SIM %s faelle=%0d pakete=%0d ton=%0d zjobs=%0d sjobs=%0d prot=%0d wd=%0d takte=%0d%s\n",
                    (prot == 0 && wd_n == 0 && zeit == 0) ? "PASS" : "FAIL", nf, npkt, nton, z_n, sj_nj, prot, wd_n, cyc,
                    (zeit != 0) ? " ZEITGRENZE" : "");
            $fclose(fs);
            $fclose(fd);
            $finish;
        end
    endtask

    integer maxtakte;
    initial begin
        if (!$value$plusargs("maxtakte=%d", maxtakte)) maxtakte = 20000000;
    end
    always @(negedge clk) begin
        if (cyc >= maxtakte) begin
            $fwrite(fd, "PROT Zeitgrenze %0d Takte erreicht\n", maxtakte);
            schluss(1);
        end
    end
endmodule

`default_nettype wire
