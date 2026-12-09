// hnap_tx_top.v - Sendekette komplett (AP-22, ARCH §6.4, §6.8 N1/N8/N9/N11)
//
//   hnap_tx_ctl ── hnap_symtab (Sende-Instanz, role_ue = role_tx, nur Port tx; ARCH §6.8 N9)
//       │  Coder-Auftrag        │ Mapper-Auftrag              │ Symbol-Auftrag
//       ▼                       ▼                             ▼
//   hnap_tx_coder ──br_*──► hnap_mapper ──Zellen, sym_done = cell_end──► hnap_ofdm_tx ──► tx_stb, tx_i/q
//       │ txm_* (TXMEM von hnap_axil_regs), ilv_* (hnap_ilv_rom Port a)
//   hnap_ptt (la_* von hnap_tx_ctl) ──► ptt_o, ptt_state, tx_idle (an hnap_timebase)
//
// Ausserhalb (geteilt bzw. Plattform): hnap_timebase, hnap_axil_regs (TXMEM, Latch-Register),
// hnap_ilv_rom (Port b gehoert dem Empfaenger), hnap_rate_tx (tx_stb -> smp_stb, tx_i/q).
// Verdrahtung in hnap_top (AP-40): tb_stb, tx_sym_start, tx_frame/sf/sym, pt_*, lt_*, epoch_valid, tx_pend,
// tx_flush = tx_jump_big | tb_restart von hnap_timebase; tx_quiet, tx_idle an hnap_timebase; lat_* <->
// hnap_axil_regs; ue_rach[16] = send_ra, ue_ra_done; COMPAT[1] -> compat_tx_wrap, COMPAT[4] -> compat_ptt_gap;
// PTT -> ptt_cfg; CTRL[2] -> tx_enable; err_tx_sat (= tx_stb & tx_sat) -> err_in[4] (ERR_STATUS.tx_sat,
// CNT_TX_SAT); err_budget -> err_in[7] (ERR_STATUS.budget). Fensterbus SYMTAB: Schreibzugriffe an beide
// Symboltabellen-Instanzen (Sende- und Empfangsinstanz), gelesen wird eine (xb_ack/xb_rdata dieser Instanz).
//
// ROM-Dateien (Parameter; ARCH §17 W1): alle in rtl/rom/ (tools/gen_roms.py), seit Stufe 4 einschliesslich der
// Konstellationen s20.8 und der Drehfaktoren s20.18.
`timescale 1ns/1ps
`default_nettype none

module hnap_tx_top #(
    parameter SYMTAB_FILE = "symtab_v1.hex",
    parameter QPSK_FILE   = "const_qpsk_s20p8.hex",
    parameter QAM16_FILE  = "const_qam16_s20p8.hex",
    parameter QAM64_FILE  = "const_qam64_s20p8.hex",
    parameter QAM256_FILE = "const_qam256_s20p8.hex",
    parameter S0_FILE     = "s0_sign.hex",
    parameter S1_FILE     = "s1_sign.hex",
    parameter TW_FILE     = "twiddle64_tx_s20p18.hex",
    parameter PRE_FILE    = "preamble_i16.hex"
) (
    input  wire               clk,
    input  wire               rst,
    // ---- Konfiguration ---------------------------------------------------------------------------------
    input  wire               role_tx,          // ROLE[0]
    input  wire               tx_enable,        // CTRL[2]
    input  wire               compat_tx_wrap,   // COMPAT[1]
    input  wire               compat_ptt_gap,   // COMPAT[4]
    input  wire [26:0]        ptt_cfg,          // PTT
    // ---- Zeitbasis -------------------------------------------------------------------------------------
    input  wire               tb_stb,
    input  wire               tx_sym_start,
    input  wire [15:0]        tx_frame,
    input  wire [2:0]         tx_sf,
    input  wire [5:0]         tx_sym,
    input  wire               pt_sym_start,
    input  wire [2:0]         pt_sf,
    input  wire [5:0]         pt_sym,
    input  wire               lt_sym_start,
    input  wire [2:0]         lt_sf,
    input  wire [5:0]         lt_sym,
    input  wire               tx_flush,
    input  wire               epoch_valid,
    input  wire               tx_pend,
    output wire               tx_quiet,
    output wire               tx_idle,
    // ---- hnap_axil_regs: Sendeprotokoll, Registerquellen, TXMEM ----------------------------------------
    output wire               lat_stb,
    output wire               lat_par,
    output wire [5:0]         lat_mask,
    output wire               lat_ucslot,
    output wire               lat_last,
    output wire               lat_need,
    input  wire [31:0]        lat_desc0,
    input  wire [31:0]        lat_desc1,
    input  wire [39:0]        lat_assign0,
    input  wire [39:0]        lat_assign1,
    input  wire [26:0]        lat_ulctrl,
    input  wire [1:0]         commit_pending,
    input  wire [16:0]        ue_rach,
    output wire               ue_ra_done,
    input  wire [15:0]        bs_syncinfo,
    input  wire               ue_dlctrl_stb,
    input  wire [31:0]        ue_dlctrl,
    output wire               txm_en,
    output wire               txm_par,
    output wire [1:0]         txm_slot,
    output wire [8:0]         txm_idx,
    input  wire               txm_valid,
    input  wire [7:0]         txm_byte,
    // ---- hnap_ilv_rom Port a ---------------------------------------------------------------------------
    output wire               ilv_en,
    output wire [2:0]         ilv_mcs,
    output wire [11:0]        ilv_i,
    input  wire [11:0]        ilv_tab,
    // ---- Fensterbus SYMTAB (Sende-Instanz) -------------------------------------------------------------
    input  wire               xb_sel,
    input  wire               xb_we,
    input  wire [9:0]         xb_addr,
    input  wire [31:0]        xb_wdata,
    input  wire [3:0]         xb_wstrb,
    output wire               xb_ack,
    output wire [31:0]        xb_rdata,
    // ---- Abtastwerte (an hnap_rate_tx: smp_stb, tx_i, tx_q) --------------------------------------------
    output wire               tx_stb,
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,
    output wire               tx_sat,
    output wire [6:0]         tx_n,
    // ---- PTT -------------------------------------------------------------------------------------------
    output wire               ptt_o,
    output wire               ptt_state,
    // ---- Fehler ----------------------------------------------------------------------------------------
    output wire               err_tx_sat,       // tx_stb & tx_sat -> ERR_STATUS.tx_sat, CNT_TX_SAT
    output wire               err_budget,       // -> ERR_STATUS.budget
    output wire [7:0]         err_vec           // Einzelursachen (hnap_tx_ctl)
);
    /* verilator lint_off PINCONNECTEMPTY */   // offene Ausgaenge (Beobachtung, Empfangsport) sind gewollt
    // ------------------------------------------------------------------ Symboltabelle (Sende-Instanz)
    wire        st_req;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire        st_valid;
    wire [11:0] st_ent;

    hnap_symtab #(.INIT_FILE(SYMTAB_FILE)) u_symtab (
        .clk(clk), .rst(rst), .role_ue(role_tx),
        .tx_req(st_req), .tx_sf(st_sf), .tx_sym(st_sym), .tx_valid(st_valid), .tx_ent(st_ent),
        .tx_type(), .tx_slot(), .tx_pilot(), .tx_pn_reset(), .tx_first(), .tx_last(),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0), .rx_valid(), .rx_ent(), .rx_type(), .rx_slot(),
        .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(xb_sel), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    // ------------------------------------------------------------------ Ablaufsteuerung
    wire        la_stb, la_on, la_ulctrl;
    wire        cj_valid, cj_ready, cj_par;
    wire [2:0]  cj_kind, cj_mcs;
    wire [1:0]  cj_slot;
    wire [39:0] cj_assign;
    wire [23:0] cj_ulctrl;
    wire        c_done, c_err;
    wire        mj_start, mj_first;
    wire [11:0] mj_ent;
    wire [2:0]  mj_kind, mj_mcs;
    wire [1:0]  mj_slot;
    wire        m_busy, m_done, m_ovr;
    wire        oj_valid, oj_ready, oj_send, oj_cells;
    wire [11:0] oj_ent;
    wire        o_underrun, o_err_cell, o_fft_ovf;

    hnap_tx_ctl u_ctl (
        .clk(clk), .rst(rst),
        .role_tx(role_tx), .tx_enable(tx_enable), .commit_pending(commit_pending),
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_flush), .epoch_valid(epoch_valid), .tx_pend(tx_pend), .tx_quiet(tx_quiet),
        .la_stb(la_stb), .la_on(la_on), .la_ulctrl(la_ulctrl),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask), .lat_ucslot(lat_ucslot),
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),
        .lat_ulctrl(lat_ulctrl), .send_ra(ue_rach[16]), .ue_ra_done(ue_ra_done),
        .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),
        .cj_valid(cj_valid), .cj_ready(cj_ready), .cj_kind(cj_kind), .cj_mcs(cj_mcs), .cj_par(cj_par),
        .cj_slot(cj_slot), .cj_assign(cj_assign), .cj_ulctrl(cj_ulctrl), .c_done(c_done), .c_err(c_err),
        .mj_start(mj_start), .mj_ent(mj_ent), .mj_kind(mj_kind), .mj_mcs(mj_mcs), .mj_slot(mj_slot),
        .mj_first(mj_first), .m_busy(m_busy), .m_done(m_done), .m_ovr(m_ovr),
        .oj_valid(oj_valid), .oj_ready(oj_ready), .oj_ent(oj_ent), .oj_send(oj_send), .oj_cells(oj_cells),
        .o_underrun(o_underrun), .o_err_cell(o_err_cell), .o_fft_ovf(o_fft_ovf),
        .err_budget(err_budget), .err_vec(err_vec),
        .ord_stb(), .ord_frame(), .ord_sf(), .ord_sym(), .cq_level()
    );

    // ------------------------------------------------------------------ Coder
    wire        br_en;
    wire [13:0] br_addr;
    wire        br_bit;

    hnap_tx_coder u_coder (
        .clk(clk), .rst(rst),
        .job_valid(cj_valid), .job_ready(cj_ready), .job_kind(cj_kind), .job_mcs(cj_mcs),
        .job_par(cj_par), .job_slot(cj_slot),
        .src_assign(cj_assign), .src_syncinfo(bs_syncinfo), .src_rach(ue_rach[15:0]), .src_ulctrl(cj_ulctrl),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .br_en(br_en), .br_addr(br_addr), .br_bit(br_bit),
        .busy(), .done(c_done), .err(c_err), .done_len(),
        .mon_pre_valid(), .mon_pre_byte(), .mon_enc_valid(), .mon_enc_byte(),
        .mon_bw_en(), .mon_bw_addr(), .mon_bw_bit(), .mon_bw_idx()
    );

    // ------------------------------------------------------------------ Mapper
    wire               cell_valid;
    wire [5:0]         cell_bin;
    wire [19:0]        cell_i, cell_q;

    hnap_mapper #(
        .QPSK_FILE(QPSK_FILE), .QAM16_FILE(QAM16_FILE), .QAM64_FILE(QAM64_FILE), .QAM256_FILE(QAM256_FILE),
        .S0_FILE(S0_FILE), .S1_FILE(S1_FILE)
    ) u_mapper (
        .clk(clk), .rst(rst),
        .sym_start(mj_start), .sym_ent(mj_ent), .sym_en(1'b1), .sym_first(mj_first), .sym_kind(mj_kind),
        .sym_mcs(mj_mcs), .sym_slot(mj_slot),
        .sym_busy(m_busy), .sym_done(m_done), .sym_ovr(m_ovr), .sym_ncell(), .ch_ncell(),
        .br_en(br_en), .br_addr(br_addr), .br_bit(br_bit),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q),
        .cell_sym(), .cell_mod()
    );

    // ------------------------------------------------------------------ OFDM-Sender
    wire o_busy, o_sym_rdy, o_job_done;

    hnap_ofdm_tx #(.TW_FILE(TW_FILE), .PRE_FILE(PRE_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_ofdm (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(tx_sym_start), .compat_tx_wrap(compat_tx_wrap),
        .job_valid(oj_valid), .job_ready(oj_ready), .job_ent(oj_ent), .job_send(oj_send), .job_cells(oj_cells),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q), .cell_end(m_done),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q), .tx_sat(tx_sat), .tx_n(tx_n),
        .busy(o_busy), .sym_rdy(o_sym_rdy), .job_done(o_job_done),
        .err_underrun(o_underrun), .err_cell(o_err_cell), .err_fft_ovf(o_fft_ovf)
    );

    assign err_tx_sat = tx_stb & tx_sat;

    // ------------------------------------------------------------------ PTT
    hnap_ptt u_ptt (
        .clk(clk), .rst(rst), .tb_stb(tb_stb), .role_tx(role_tx),
        .lead(ptt_cfg[11:0]), .tail(ptt_cfg[23:12]), .pol(ptt_cfg[24]), .force_on(ptt_cfg[25]), .src(ptt_cfg[26]),
        .compat_gap(compat_ptt_gap),
        .la_stb(la_stb), .la_on(la_on), .la_ulctrl(la_ulctrl),
        .ptt_o(ptt_o), .ptt_state(ptt_state), .ptt_auto(), .tx_idle(tx_idle)
    );

    /* verilator lint_on PINCONNECTEMPTY */

    wire unused_ok = &{1'b0, o_busy, o_sym_rdy, o_job_done};
endmodule

`default_nettype wire
