// hnap_rx_top.v - Empfangskette UE (AP-27, ARCH §3, §5.4, §6.5, §6.6, §6.8 N2-N5)
//
//   rx_i/q (tb_stb) -> hnap_rx_ringbuf -> hnap_rx_load + hnap_fft64 (Arbiter: hnap_sync / Symbolpfad)
//        hnap_sync (Suche) -> hnap_chest (R) -> hnap_ctx_ram (Kontext 0)
//        Symbolpfad (hnap_slotctl) -> hnap_eq_track -> Kanalzellen -> hnap_rx_backend -> Paketstrom RXQ
//   ein hnap_cordic (Arbiter: hnap_sync, hnap_chest, hnap_eq_track) und ein hnap_divu FRAC = 17
//   (Arbiter: hnap_chest n = 2^23, hnap_eq_track n = 2^17), ARCH §6.8 N3/N4.
//
// Nicht enthalten (Zusammenbau AP-40): hnap_timebase (liefert tb_stb, t_abs und nimmt den
// Epochenbefehl), hnap_symtab (Empfangs-Instanz mit role_ue = 1, Port rx, ARCH §6.8 N9), hnap_ilv_rom
// (Port b), hnap_rxq (Schreibseite), hnap_axil_regs (Register, Zaehler, Interrupts).
//
// Arbiter (fester Vorrang, ein Auftrag zur Zeit je Rechenwerk; alle Rechenwerke sind VR):
//   CORDIC  Kennung 0 hnap_sync > 1 hnap_chest > 2 hnap_eq_track; Ergebnis an den Auftraggeber mit
//           out_tag (Gegendruck vom Auftraggeber). Eine unbekannte Kennung wird verworfen.
//   divu    Kennung 1 hnap_chest > 2 hnap_eq_track; in_n wird durchgereicht.
//   Lader   hnap_sync > Symbolpfad. Ab der Annahme gehoeren Lader UND FFT dem Auftraggeber bis zum
//           fft_done (job_fft = 1) bzw. bis zum done des Laders (job_fft = 0); nur er sieht done/res_*,
//           den Roh- und den FFT-Ausgabestrom (docs/abweichungen/ap24.md S2).
// Ports, Ablauf und Messwerte: docs/abweichungen/ap27.md, tb/ap27/RESULT.md.
`timescale 1ns/1ps
`default_nettype none

module hnap_rx_top #(
    parameter P               = 8,                   // hnap_viterbi27
    parameter SIN_FILE        = "sin1024.hex",
    parameter TW_FILE         = "twiddle64.hex",
    parameter S0_FILE         = "s0_sign.hex",
    parameter S1_FILE         = "s1_sign.hex",
    parameter W_FILE          = "s0_weight.hex",
    parameter PROJ_FILE       = "chest_proj.hex",
    parameter PN_FILE         = "pilot_pn.hex",
    parameter FITW_FILE       = "pilot_fit_w.hex",
    parameter SOFTTAB16_FILE  = "softtab_16.hex",
    parameter SOFTTAB64_FILE  = "softtab_64.hex",
    parameter SOFTTAB256_FILE = "softtab_256.hex"
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1 (rst | CTRL.rst_rx)
    // Abtastwerte (hnap_timebase: tb_stb, t_abs; Werte stehen von smp_stb bis tb_stb)
    input  wire                 tb_stb,
    input  wire [47:0]          t_abs,
    input  wire signed [15:0]   rx_i,           // s16.15
    input  wire signed [15:0]   rx_q,
    // Konfiguration (REG)
    input  wire                 rx_en,          // CTRL.rx_enable
    input  wire [8:0]           compat,         // COMPAT: [0] last_cell_erasure, [5] nco_extra_step
    input  wire [3:0]           ue_userid,      // UE_ID[3:0]
    input  wire [2:0]           mcs_dl,         // UE_ID[10:8]
    input  wire [20:0]          thr_det,        // u21.16 (Vorgabe 1 468 006)
    input  wire [20:0]          thr_sync,       // u21.16 (Vorgabe 1 258 291)
    // hnap_symtab, Port rx (Empfangs-Instanz, role_ue = 1)
    output wire                 st_req,
    output wire [2:0]           st_sf,
    output wire [5:0]           st_sym,
    input  wire                 st_valid,
    input  wire [11:0]          st_ent,
    // hnap_ilv_rom Port b
    output wire                 ilv_en,
    output wire [2:0]           ilv_mcs,
    output wire [11:0]          ilv_i,
    input  wire [11:0]          ilv_tab,
    // Paketstrom zur RXQ (ARCH §8.3)
    output wire                 rxq_wr_valid,
    input  wire                 rxq_wr_ready,
    output wire [31:0]          rxq_wr_data,
    output wire                 rxq_wr_last,
    // Epochenbefehl an hnap_timebase (epoch_t = Akzeptanzindex + 1, 48 bit, N5)
    output wire                 epoch_stb,
    output wire [47:0]          epoch_t,
    // CTX_CMD, Fenster CTX, ctx_valid
    input  wire                 ctx_cmd_stb,
    input  wire [5:0]           ctx_cmd,
    input  wire                 ctx_dbg_req,
    input  wire [10:0]          ctx_dbg_addr,
    output wire                 ctx_dbg_ack,
    output wire [31:0]          ctx_dbg_rdata,
    output wire [15:0]          ctx_valid,
    // Auswertung -> hnap_axil_regs
    output wire [31:0]          ue_dlctrl,
    output wire                 ue_dlctrl_stb,  // IRQ DLCTRL
    output wire [31:0]          ue_dlctrl_raw0,
    output wire [15:0]          ue_dlctrl_raw1,
    output wire [31:0]          ue_syncinfo,
    output wire                 ue_syncinfo_stb,
    output wire [9:0]           cnt_inc,        // [7:0] CRC je Kanalart, [8] SYNC, [9] RACH (BS, hier 0)
    output wire [7:0]           vit_qlevel,
    output wire [31:0]          sync_cfo,       // SYNC_CFO
    output wire [37:0]          sync_e,         // -> sync_e (SYNC_RSSI_E = E[37:6])
    output wire [31:0]          sync_t,         // SYNC_T
    output wire                 st_synced,      // STATUS[1]
    output wire                 st_synced_once, // STATUS[2]
    output wire [7:0]           st_sync_state,  // STATUS[15:8]
    output wire [7:0]           st_s1_tries,    // STATUS[23:16]
    output wire                 ev_sync_gain,   // IRQ SYNC_GAIN
    output wire                 ev_sync_loss,   // IRQ SYNC_LOSS
    output wire                 err_budget,     // -> ERR_STATUS.budget (Puls)
    // zweiter Auftraggeber des Dekoders (FEC-Job, AP-32), unveraendert von hnap_rx_backend
    input  wire                 x_job_valid,
    output wire                 x_job_ready,
    input  wire [11:0]          x_job_nsteps,
    input  wire                 x_job_punct,
    output wire                 x_active,
    output wire                 x_sb_re,
    output wire [11:0]          x_sb_idx,
    input  wire                 x_sb_valid,
    input  wire [7:0]           x_sb_data,
    input  wire                 x_rom_en,
    input  wire [2:0]           x_rom_mcs,
    input  wire [11:0]          x_rom_i,
    output wire [11:0]          x_rom_tab,
    output wire                 x_out_valid,
    output wire [7:0]           x_out_data,
    output wire                 x_out_last,
    input  wire                 x_out_ready
);
    localparam TAGW = 4;
    localparam [TAGW-1:0] T_SYNC = 4'd0, T_CHEST = 4'd1, T_EQ = 4'd2;

    /* verilator lint_off PINCONNECTEMPTY */   // offene Ausgaenge (Diagnose, Abgriffe) sind gewollt

    // ================================================================== Ringpuffer
    wire [31:0]        rb_t_wr;
    wire [7:0]         rb_addr;
    wire signed [15:0] rb_i, rb_q;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(tb_stb), .t_abs(t_abs[31:0]), .in_i(rx_i), .in_q(rx_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    // ================================================================== Lader + FFT mit Arbiter
    // Client 0: hnap_sync
    wire        s_ld_valid, s_ld_fft, s_ld_norm, s_ld_mix_en, s_ld_from_en;
    wire [31:0] s_ld_end, s_ld_mix_from, s_ld_nref, s_ld_theta, s_ld_dtheta;
    // Client 1: Symbolpfad (hnap_slotctl)
    wire        y_ld_valid;
    wire [31:0] y_ld_end, y_ld_nref, y_ld_theta, y_ld_dtheta;

    wire        ld_job_ready, ld_done, ld_res_ok, ld_busy;
    wire [37:0] ld_res_energy;
    wire [3:0]  ld_res_exp;
    wire [31:0] ld_res_theta_next;
    wire        lo_fft_valid, lo_raw_valid, lo_start;
    wire [5:0]  lo_idx;
    wire signed [23:0] lo_re, lo_im;
    wire        fft_busy, fft_valid, fft_done, fft_ovf;
    wire [5:0]  fft_idx;
    wire signed [23:0] fft_re, fft_im;

    reg         own_v_r;            // Lader/FFT vergeben
    reg         own_r;              // 0 hnap_sync, 1 Symbolpfad
    reg         own_fft_r;          // Auftrag mit FFT
    wire        g_s   = !own_v_r && s_ld_valid;
    wire        g_y   = !own_v_r && !s_ld_valid && y_ld_valid;
    wire        ld_jv = g_s || g_y;
    wire        ld_jf = g_s ? s_ld_fft : 1'b1;
    wire        own_s = own_v_r && !own_r;
    wire        own_y = own_v_r && own_r;

    always @(posedge clk) begin
        if (rst) begin
            own_v_r   <= 1'b0;
            own_r     <= 1'b0;
            own_fft_r <= 1'b0;
        end else if (ld_jv && ld_job_ready) begin
            own_v_r   <= 1'b1;
            own_r     <= g_y;
            own_fft_r <= ld_jf;
        end else if (own_v_r && (own_fft_r ? fft_done : ld_done)) begin
            own_v_r   <= 1'b0;
        end
    end

    hnap_rx_load #(.TW(32), .DW(24), .ROM_FILE(SIN_FILE)) u_ld (
        .clk(clk), .rst(rst),
        .job_valid(ld_jv), .job_ready(ld_job_ready),
        .job_end(g_s ? s_ld_end : y_ld_end),
        .job_fft(ld_jf),
        .job_norm(g_s ? s_ld_norm : 1'b1),
        .job_mix_en(g_s ? s_ld_mix_en : 1'b1),
        .job_from_en(g_s ? s_ld_from_en : 1'b1),
        .job_mix_from(g_s ? s_ld_mix_from : y_ld_nref),
        .job_nref(g_s ? s_ld_nref : y_ld_nref),
        .job_theta(g_s ? s_ld_theta : y_ld_theta),
        .job_dtheta(g_s ? s_ld_dtheta : y_ld_dtheta),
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

    // ================================================================== CORDIC mit Arbiter
    wire               s_cin_v, s_cin_r, s_cin_mode, s_cout_v, s_cout_r;
    wire signed [23:0] s_cin_x, s_cin_y;
    wire signed [17:0] s_cin_ang;
    wire [TAGW-1:0]    s_cin_tag;
    wire               c_cin_v, c_cin_r, c_cin_mode, c_cout_v, c_cout_r;
    wire signed [23:0] c_cin_x, c_cin_y;
    wire signed [17:0] c_cin_ang;
    wire [TAGW-1:0]    c_cin_tag;
    wire               e_cin_v, e_cin_r, e_cin_mode, e_cout_v, e_cout_r;
    wire signed [23:0] e_cin_x, e_cin_y;
    wire signed [17:0] e_cin_ang;
    wire [TAGW-1:0]    e_cin_tag;

    wire               cor_in_ready, cor_out_valid, cor_out_mode, cor_out_zero;
    wire [TAGW-1:0]    cor_out_tag;
    wire signed [17:0] cor_out_phase;
    wire [24:0]        cor_out_mag;
    wire [27:0]        cor_out_mag_m;
    wire [4:0]         cor_out_exp;
    wire signed [24:0] cor_out_xr, cor_out_yr;

    wire cg_s = s_cin_v;
    wire cg_c = !s_cin_v && c_cin_v;
    wire cg_e = !s_cin_v && !c_cin_v && e_cin_v;
    assign s_cin_r  = cor_in_ready && cg_s;
    assign c_cin_r  = cor_in_ready && cg_c;
    assign e_cin_r  = cor_in_ready && cg_e;
    assign s_cout_v = cor_out_valid && (cor_out_tag == T_SYNC);
    assign c_cout_v = cor_out_valid && (cor_out_tag == T_CHEST);
    assign e_cout_v = cor_out_valid && (cor_out_tag == T_EQ);
    wire   cor_out_ready = (cor_out_tag == T_SYNC)  ? s_cout_r :
                           (cor_out_tag == T_CHEST) ? c_cout_r :
                           (cor_out_tag == T_EQ)    ? e_cout_r : 1'b1;

    hnap_cordic #(.TAGW(TAGW)) u_cor (
        .clk(clk), .rst(rst),
        .in_valid(cg_s || cg_c || cg_e), .in_ready(cor_in_ready),
        .in_mode(cg_s ? s_cin_mode : cg_c ? c_cin_mode : e_cin_mode),
        .in_x(cg_s ? s_cin_x : cg_c ? c_cin_x : e_cin_x),
        .in_y(cg_s ? s_cin_y : cg_c ? c_cin_y : e_cin_y),
        .in_angle(cg_s ? s_cin_ang : cg_c ? c_cin_ang : e_cin_ang),
        .in_tag(cg_s ? s_cin_tag : cg_c ? c_cin_tag : e_cin_tag),
        .out_valid(cor_out_valid), .out_ready(cor_out_ready), .out_mode(cor_out_mode), .out_tag(cor_out_tag),
        .out_phase(cor_out_phase), .out_mag(cor_out_mag), .out_mag_m(cor_out_mag_m), .out_exp(cor_out_exp),
        .out_zero(cor_out_zero), .out_xr(cor_out_xr), .out_yr(cor_out_yr)
    );

    // ================================================================== Dividierer mit Arbiter
    wire               c_din_v, c_din_r, c_dout_v, c_dout_r;
    wire [23:0]        c_din_n, c_din_d;
    wire [TAGW-1:0]    c_din_tag;
    wire               e_din_v, e_din_r, e_dout_v, e_dout_r;
    wire [23:0]        e_din_n, e_din_d;
    wire [TAGW-1:0]    e_din_tag;
    wire               div_in_ready, div_out_valid, div_out_ovf, div_out_dbz;
    wire [23:0]        div_out_q, div_out_r;
    wire [TAGW-1:0]    div_out_tag;

    wire dg_c = c_din_v;
    wire dg_e = !c_din_v && e_din_v;
    assign c_din_r  = div_in_ready && dg_c;
    assign e_din_r  = div_in_ready && dg_e;
    assign c_dout_v = div_out_valid && (div_out_tag == T_CHEST);
    assign e_dout_v = div_out_valid && (div_out_tag == T_EQ);
    wire   div_out_ready = (div_out_tag == T_CHEST) ? c_dout_r :
                           (div_out_tag == T_EQ)    ? e_dout_r : 1'b1;

    hnap_divu #(.FRAC(17), .TAGW(TAGW)) u_div (
        .clk(clk), .rst(rst),
        .in_valid(dg_c || dg_e), .in_ready(div_in_ready),
        .in_n(dg_c ? c_din_n : e_din_n), .in_d(dg_c ? c_din_d : e_din_d),
        .in_tag(dg_c ? c_din_tag : e_din_tag),
        .out_valid(div_out_valid), .out_ready(div_out_ready), .out_q(div_out_q), .out_r(div_out_r),
        .out_ovf(div_out_ovf), .out_dbz(div_out_dbz), .out_tag(div_out_tag)
    );

    // ================================================================== Synchronisation
    wire        sy_start, sy_filt, sy_stop, sy_acq, sy_active, sy_busy, sy_win_err;
    wire [31:0] sy_start_n, sy_prev, sy_acq_n, sy_cfo, sy_coarse, sy_theta;
    wire [37:0] sy_rssi_e;
    wire [3:0]  sy_exp;
    wire [5:0]  sy_xa;
    wire signed [23:0] sy_xre, sy_xim;
    wire [2:0]  sy_state;
    wire [4:0]  sy_tries;

    hnap_sync #(.TAGW(TAGW), .COR_TAG(0), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .W_FILE(W_FILE)) u_sync (
        .clk(clk), .rst(rst),
        .start(sy_start), .start_n(sy_start_n), .lim_en(1'b0), .lim_n(32'd0), .cfo_filt_en(sy_filt),
        .cfo_prev(sy_prev), .stop(sy_stop), .thr_det(thr_det), .thr_sync(thr_sync),
        .rb_t_wr(rb_t_wr),
        .ld_job_valid(s_ld_valid), .ld_job_ready(g_s && ld_job_ready), .ld_job_end(s_ld_end),
        .ld_job_fft(s_ld_fft), .ld_job_norm(s_ld_norm), .ld_job_mix_en(s_ld_mix_en),
        .ld_job_from_en(s_ld_from_en), .ld_job_mix_from(s_ld_mix_from), .ld_job_nref(s_ld_nref),
        .ld_job_theta(s_ld_theta), .ld_job_dtheta(s_ld_dtheta),
        .ld_done(ld_done && own_s), .ld_res_energy(ld_res_energy), .ld_res_exp(ld_res_exp),
        .ld_res_ok(ld_res_ok), .ld_res_theta_next(ld_res_theta_next),
        .ld_raw_valid(lo_raw_valid && own_s), .ld_out_idx(lo_idx), .ld_out_re(lo_re), .ld_out_im(lo_im),
        .fft_out_valid(fft_valid && own_s), .fft_out_idx(fft_idx), .fft_out_re(fft_re), .fft_out_im(fft_im),
        .fft_done(fft_done && own_s),
        .cor_in_valid(s_cin_v), .cor_in_ready(s_cin_r), .cor_in_mode(s_cin_mode), .cor_in_x(s_cin_x),
        .cor_in_y(s_cin_y), .cor_in_angle(s_cin_ang), .cor_in_tag(s_cin_tag),
        .cor_out_valid(s_cout_v), .cor_out_ready(s_cout_r), .cor_out_phase(cor_out_phase),
        .cor_out_mag_m(cor_out_mag_m), .cor_out_exp(cor_out_exp), .cor_out_zero(cor_out_zero),
        .acq(sy_acq), .acq_n(sy_acq_n), .cfo(sy_cfo), .cfo_coarse(sy_coarse), .rssi_e(sy_rssi_e),
        .acq_theta(sy_theta), .acq_exp(sy_exp),
        .x_rd_addr(sy_xa), .x_rd_re(sy_xre), .x_rd_im(sy_xim),
        .state(sy_state), .tries(sy_tries), .active(sy_active), .busy(sy_busy), .win_err(sy_win_err),
        .ev_valid(), .ev_kind(), .ev_n(), .ev_mr(), .ev_mi(), .ev_x(), .ev_phase(), .ev_e(), .ev_energy(),
        .ev_acq(), .ev_reset(), .ev_try(), .ev_dtau(), .ev_timer(), .ev_phase_cfo(), .ev_dtheta()
    );

    // ================================================================== Kanalschaetzung
    wire        ch_x_valid, ch_start, ch_busy, ch_done;
    wire [5:0]  ch_x_idx;
    wire [3:0]  ch_start_e;
    wire        ch_r_valid, ch_r_last;
    wire [5:0]  ch_r_idx, ch_r_bin;
    wire signed [17:0] ch_r_re, ch_r_im;
    wire signed [6:0]  ch_rexp;

    hnap_chest #(.TAGW(TAGW), .TAG(T_CHEST), .PROJ_FILE(PROJ_FILE), .S1_FILE(S1_FILE)) u_chest (
        .clk(clk), .rst(rst),
        .x_valid(ch_x_valid), .x_idx(ch_x_idx), .x_re(sy_xre), .x_im(sy_xim),
        .start(ch_start), .start_e(ch_start_e), .busy(ch_busy),
        .cor_in_valid(c_cin_v), .cor_in_ready(c_cin_r), .cor_in_mode(c_cin_mode), .cor_in_x(c_cin_x),
        .cor_in_y(c_cin_y), .cor_in_angle(c_cin_ang), .cor_in_tag(c_cin_tag),
        .cor_out_valid(c_cout_v), .cor_out_ready(c_cout_r), .cor_out_phase(cor_out_phase),
        .cor_out_mag(cor_out_mag), .cor_out_xr(cor_out_xr), .cor_out_yr(cor_out_yr),
        .div_in_valid(c_din_v), .div_in_ready(c_din_r), .div_in_n(c_din_n), .div_in_d(c_din_d),
        .div_in_tag(c_din_tag), .div_out_valid(c_dout_v), .div_out_ready(c_dout_r), .div_out_q(div_out_q),
        .r_valid(ch_r_valid), .r_idx(ch_r_idx), .r_bin(ch_r_bin), .r_re(ch_r_re), .r_im(ch_r_im),
        .r_last(ch_r_last), .rexp(ch_rexp), .done(ch_done)
    );

    // ================================================================== Entzerrer und Kontexte
    wire        eq_job_valid, eq_job_ready, eq_job_pilot, eq_busy, eq_done, eq_err_x;
    wire [3:0]  eq_job_es;
    wire [15:0] eq_job_tag;
    wire        eq_hold, eq_claim;
    wire        cx_en, cx_we;
    wire [3:0]  cx_ctx;
    wire [5:0]  cx_idx;
    wire [35:0] cx_wdata, cx_rdata;
    wire        eq_cell_valid, eq_cell_last;
    wire [5:0]  eq_cell_bin;
    wire signed [15:0] eq_cell_i, eq_cell_q;
    wire [15:0] eq_cell_tag;
    wire [31:0] eq_res_dtheta;
    wire        eq_x_free;

    hnap_eq_track #(.DIV_FRAC(17), .JTAGW(16), .TAGW(TAGW), .TAG(T_EQ), .PN_FILE(PN_FILE),
                    .FITW_FILE(FITW_FILE)) u_eq (
        .clk(clk), .rst(rst),
        .x_valid(fft_valid && own_y), .x_idx(fft_idx), .x_re(fft_re), .x_im(fft_im), .x_free(eq_x_free),
        .job_valid(eq_job_valid), .job_ready(eq_job_ready), .job_ctx(4'd0), .job_pilot(eq_job_pilot),
        .job_es(eq_job_es), .job_soft_rst(1'b0), .job_pn_rst(1'b0), .job_tag(eq_job_tag),
        .hold(eq_hold), .ctx_claim(eq_claim), .busy(eq_busy), .done(eq_done), .err_x_busy(eq_err_x),
        .ctx_en(cx_en), .ctx_we(cx_we), .ctx_ctx(cx_ctx), .ctx_idx(cx_idx), .ctx_wdata(cx_wdata),
        .ctx_rdata(cx_rdata),
        .cor_in_valid(e_cin_v), .cor_in_ready(e_cin_r), .cor_in_mode(e_cin_mode), .cor_in_x(e_cin_x),
        .cor_in_y(e_cin_y), .cor_in_angle(e_cin_ang), .cor_in_tag(e_cin_tag),
        .cor_out_valid(e_cout_v), .cor_out_ready(e_cout_r), .cor_out_phase(cor_out_phase),
        .cor_out_mag(cor_out_mag), .cor_out_xr(cor_out_xr), .cor_out_yr(cor_out_yr),
        .div_in_valid(e_din_v), .div_in_ready(e_din_r), .div_in_n(e_din_n), .div_in_d(e_din_d),
        .div_in_tag(e_din_tag), .div_out_valid(e_dout_v), .div_out_ready(e_dout_r), .div_out_q(div_out_q),
        .div_out_ovf(div_out_ovf),
        .cell_valid(eq_cell_valid), .cell_bin(eq_cell_bin), .cell_i(eq_cell_i), .cell_q(eq_cell_q),
        .cell_last(eq_cell_last), .cell_tag(eq_cell_tag),
        .res_p0(), .res_p1(), .res_g0(), .res_g1(), .res_dtheta(eq_res_dtheta), .res_corr(), .res_p1raw()
    );

    wire        in_valid, in_ready;
    wire signed [6:0] in_rexp;
    wire [31:0] in_theta, in_dtheta, in_nref;
    wire        nr_valid, nr_ready, nr_done;
    wire [31:0] nr_theta, nr_dtheta, nr_nref;
    wire        nw_valid, nw_ready;
    wire [31:0] nw_theta, nw_nref;

    hnap_ctx_ram u_ctx (
        .clk(clk), .rst(rst),
        .a_en(cx_en), .a_we(cx_we), .a_ctx(cx_ctx), .a_idx(cx_idx), .a_wdata(cx_wdata), .a_rdata(cx_rdata),
        .eq_claim(eq_claim), .lock(eq_hold),
        .r_valid(ch_r_valid), .r_ctx(4'd0), .r_idx(ch_r_idx), .r_data({ch_r_re, ch_r_im}),
        .init_valid(in_valid), .init_ready(in_ready), .init_ctx(4'd0), .init_rexp(in_rexp),
        .init_theta(in_theta), .init_dtheta(in_dtheta), .init_nref(in_nref),
        .nco_rd_valid(nr_valid), .nco_rd_ready(nr_ready), .nco_rd_ctx(4'd0), .nco_rd_done(nr_done),
        .nco_theta(nr_theta), .nco_dtheta(nr_dtheta), .nco_nref(nr_nref),
        .nco_wr_valid(nw_valid), .nco_wr_ready(nw_ready), .nco_wr_ctx(4'd0), .nco_wr_theta(nw_theta),
        .nco_wr_nref(nw_nref),
        .reg_cmd_stb(ctx_cmd_stb), .reg_cmd(ctx_cmd), .cmd_busy(), .err_cmd_ovr(),
        .sr_valid(1'b0), .sr_ready(), .sr_ctx(4'd0),
        .dbg_req(ctx_dbg_req), .dbg_addr(ctx_dbg_addr), .dbg_ack(ctx_dbg_ack), .dbg_rdata(ctx_dbg_rdata),
        .ctx_valid(ctx_valid)
    );

    // ================================================================== Ablaufsteuerung (UE)
    wire        bj_valid, bj_ready, bj_parity;
    wire [3:0]  bj_type, bj_userid;
    wire [2:0]  bj_mcs, bj_sf;
    wire [15:0] bj_frame;
    wire [1:0]  bj_slot;
    wire        cf_valid;
    wire [1:0]  cf_tag;
    wire [31:0] cf_data;
    wire        sc_acq, sc_err_win, sc_synced, sc_synced_once;

    hnap_slotctl #(.JTAGW(16), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_sc (
        .clk(clk), .rst(rst),
        .rx_en(rx_en), .compat_extra(compat[5]), .ue_userid(ue_userid), .mcs_dl(mcs_dl),
        .rb_t_wr(rb_t_wr), .t_abs(t_abs),
        .sy_start(sy_start), .sy_start_n(sy_start_n), .sy_cfo_filt_en(sy_filt), .sy_cfo_prev(sy_prev),
        .sy_stop(sy_stop), .sy_acq(sy_acq), .sy_acq_n(sy_acq_n), .sy_cfo(sy_cfo), .sy_cfo_coarse(sy_coarse),
        .sy_acq_theta(sy_theta), .sy_acq_exp(sy_exp), .sy_rssi_e(sy_rssi_e), .sy_x_rd_addr(sy_xa),
        .ch_x_valid(ch_x_valid), .ch_x_idx(ch_x_idx), .ch_start(ch_start), .ch_start_e(ch_start_e),
        .ch_done(ch_done), .ch_rexp(ch_rexp),
        .init_valid(in_valid), .init_ready(in_ready), .init_rexp(in_rexp), .init_theta(in_theta),
        .init_dtheta(in_dtheta), .init_nref(in_nref),
        .nco_rd_valid(nr_valid), .nco_rd_ready(nr_ready), .nco_rd_done(nr_done), .nco_theta(nr_theta),
        .nco_dtheta(nr_dtheta), .nco_nref(nr_nref),
        .nco_wr_valid(nw_valid), .nco_wr_ready(nw_ready), .nco_wr_theta(nw_theta), .nco_wr_nref(nw_nref),
        .ld_job_valid(y_ld_valid), .ld_job_ready(g_y && ld_job_ready), .ld_job_end(y_ld_end),
        .ld_job_nref(y_ld_nref), .ld_job_theta(y_ld_theta), .ld_job_dtheta(y_ld_dtheta),
        .ld_done(ld_done && own_y), .ld_res_exp(ld_res_exp), .ld_res_ok(ld_res_ok),
        .ld_res_theta_next(ld_res_theta_next), .ld_fft_done(fft_done && own_y),
        .eq_job_valid(eq_job_valid), .eq_job_ready(eq_job_ready), .eq_job_pilot(eq_job_pilot),
        .eq_job_es(eq_job_es), .eq_job_tag(eq_job_tag), .eq_done(eq_done), .eq_res_dtheta(eq_res_dtheta),
        .eq_cell_valid(eq_cell_valid), .eq_cell_bin(eq_cell_bin), .eq_cell_i(eq_cell_i), .eq_cell_q(eq_cell_q),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .bj_valid(bj_valid), .bj_ready(bj_ready), .bj_type(bj_type), .bj_mcs(bj_mcs), .bj_userid(bj_userid),
        .bj_frame(bj_frame), .bj_sf(bj_sf), .bj_slot(bj_slot), .bj_parity(bj_parity),
        .cf_valid(cf_valid), .cf_tag(cf_tag), .cf_data(cf_data),
        .ue_dl_asg(ue_dlctrl[7:0]), .ue_dlctrl_stb(ue_dlctrl_stb),
        .epoch_stb(epoch_stb), .epoch_t(epoch_t),
        .synced(sc_synced), .synced_once(sc_synced_once), .ev_acq(sc_acq), .ev_gain(ev_sync_gain),
        .ev_loss(ev_sync_loss), .ev_resync(),
        .sync_cfo(sync_cfo), .sync_t(sync_t), .sync_e(sync_e), .rx_offset(),
        .err_win(sc_err_win), .dlc_wait(),
        .cur_n(), .cur_frame(), .cur_sf(), .cur_sym(), .cur_slot(), .sym_active(), .state()
    );

    // ================================================================== Empfangs-Backend
    wire       be_cell_ovf, be_busy;
    wire [7:0] be_cnt_crc;

    hnap_rx_backend #(.P(P), .SOFTTAB16_FILE(SOFTTAB16_FILE), .SOFTTAB64_FILE(SOFTTAB64_FILE),
                      .SOFTTAB256_FILE(SOFTTAB256_FILE)) u_be (
        .clk(clk), .rst(rst),
        .compat_lce(compat[0]), .ue_userid(ue_userid),
        .job_valid(bj_valid), .job_ready(bj_ready), .job_type(bj_type), .job_mcs(bj_mcs), .job_drop(1'b0),
        .job_userid(bj_userid), .job_frame(bj_frame), .job_sf(bj_sf), .job_slot(bj_slot),
        .job_parity(bj_parity), .job_flags(6'd0),
        .cf_valid(cf_valid), .cf_ready(), .cf_tag(cf_tag), .cf_data(cf_data), .cf_level(),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .rxq_wr_valid(rxq_wr_valid), .rxq_wr_ready(rxq_wr_ready), .rxq_wr_data(rxq_wr_data),
        .rxq_wr_last(rxq_wr_last),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl_raw0(ue_dlctrl_raw0),
        .ue_dlctrl_raw1(ue_dlctrl_raw1), .ue_syncinfo(ue_syncinfo), .ue_syncinfo_stb(ue_syncinfo_stb),
        .cnt_crc(be_cnt_crc), .vit_qlevel(vit_qlevel), .busy(be_busy), .err_cell_ovf(be_cell_ovf),
        .err_cell_short(), .err_job(), .err_len(),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_active(x_active), .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx),
        .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data), .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs),
        .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab), .x_out_valid(x_out_valid), .x_out_data(x_out_data),
        .x_out_last(x_out_last), .x_out_ready(x_out_ready),
        .tap_cell_valid(), .tap_cell_i(), .tap_cell_q(), .tap_soft_we(), .tap_soft_sel(), .tap_soft_addr(),
        .tap_soft_data(), .tap_hard_valid(), .tap_hard_sym(), .tap_fec_valid(), .tap_fec_data(),
        .tap_dec_valid(), .tap_dec_data(), .tap_dec_last(), .tap_dec_act(), .tap_dec_sel(), .tap_ev()
    );

    /* verilator lint_on PINCONNECTEMPTY */

    // ================================================================== Register-/Statusausgaenge
    assign cnt_inc        = {1'b0, sc_acq, be_cnt_crc};
    assign st_synced      = sc_synced;
    assign st_synced_once = sc_synced_once;
    assign st_sync_state  = {5'd0, sy_state};
    assign st_s1_tries    = {3'd0, sy_tries};
    assign err_budget     = sy_win_err | sc_err_win | be_cell_ovf | eq_err_x;

    // nicht weiter benutzte Ausgaenge der Teilmodule (Diagnose)
    /* verilator lint_off UNUSEDSIGNAL */
    wire unused_ok = &{1'b0, ld_busy, fft_ovf, cor_out_mode, div_out_r, div_out_dbz, sy_active, sy_busy,
                       ch_busy, ch_r_last, ch_r_bin, eq_busy, eq_cell_last, eq_cell_tag, eq_x_free, be_busy,
                       compat[8:6], compat[4:1]};
    /* verilator lint_on UNUSEDSIGNAL */
endmodule

`default_nettype wire
