// hnap_core.v - HNAP-PHY-Kern in der clk-Domaene (FCLK0) ohne Plattformrand (AP-40, ARCH §3, §4, §6.7, §8)
//
// Zusammenbau aller Kernmodule bei 256 kS/s. hnap_top (rtl/hnap_top.v) legt den Plattformrand darum
// (Ratenwandler, Async-FIFOs, l_clk-Logik, Messregister); Testbenches ohne Ratenwandler instanziieren
// hnap_core direkt (Strobe-Vertrag 128 / 390-391, PLAN §1 Regel 5, AP-40 Nr. 5).
//
//   hnap_axil_regs (REG, TXMEM, USERTAB, Commit/Latch, IRQ)  <- AXI4-Lite
//     Fensterbus xb_*: SYMTAB (beide hnap_symtab-Instanzen), CTX (hnap_rx_chain), FEC_IN/FEC_OUT/RXRING/
//     TXRING (hnap_dbg), alle uebrigen Adressen (Luecken) beantwortet hnap_core selbst (OKAY, lesen 0).
//   hnap_dbg (Generic HNAP_DBG): ant_* -> smp_stb_o (einzige Quelle des Abtasttakts) -> hnap_timebase
//   hnap_timebase: tb_stb, t_abs, Zeitlinien tx/rx/pt/lt; Epoche = TB_SET_EPOCH (Register) ODER PL-Sync
//   hnap_tx_top (Sendekette, Sende-Symboltabelle, PTT)  -> txp_* -> hnap_dbg -> tx_* (an hnap_rate_tx)
//   hnap_rx_chain (Empfangskette BS/UE) mit Empfangs-Symboltabelle (role_ue = role_rx), hnap_ilv_rom (a: TX,
//     b: RX), hnap_rxq (Schreibseite paketweise: Empfangskette vor TRACE)
//
// Festlegungen (docs/abweichungen/ap40.md):
//   - Teil-Resets: hnap_timebase rst|CTRL.rst_tb, hnap_tx_top rst|CTRL.rst_tx, hnap_rx_chain und hnap_rxq
//     rst|CTRL.rst_rx; Register, hnap_dbg, Empfangs-Symboltabelle und Interleaver-ROM nur rst.
//   - SYMTAB (ARCH §6.8 N9/§17 W2): Schreiben an beide Instanzen, gelesen wird die Empfangs-Instanz; bei
//     CTRL.rst_tx = 1 wird das Fenster nicht angelegt (sonst liefen die Tabellen auseinander) -> SLVERR.
//   - SYNC_THR (ARCH §17 W3): Format unveraendert (u16.6 quadriert); die PL rechnet je Feld
//     thr = floor(sqrt(v * 2^26)) (u21.16), die Vorgabecodes 32 113 / 23 593 stehen fuer die Model-Konstanten
//     1 468 006 / 1 258 291 (22,4 und 19,2 exakt, ARCH §8.2).
//   - Gekreuzte Rollen UE-TX/BS-RX (role_tx = 1, role_rx = 0): die Sendezeitbasis haengt dann nicht an einer
//     Epoche (hnap_timebase: tx = M - 34*68 + UL_OFFSET_SMP + TA), hnap_tx_top bekommt epoch_valid = 1.
//   - LAT_LOOP (ARCH §6.7, §8.2): gekreuzt BS-TX/UE-RX (role_tx = 0, role_rx = 1): mit jedem Epochenbefehl des
//     PL-Sync LAT_LOOP = epoch_t - t_abs(Beginn TX-Symbol 62 von Subframe 0) des letzten Frames, in
//     Abtastwerten (32 bit). In den anderen Rollen bleibt der Wert stehen.
//   - Interrupt-/Fehlerquellen: err_in[2] afifo_rx_ovf, [3] afifo_tx_unf, [4] tx_sat (Sendekette | Ratenwandler),
//     [5] ring_ovr, [6] lclk_stopped, [7] budget (Sende-, Empfangskette, hnap_dbg, Plattformrand).
//   - UE_ID.associated = 0: die Empfangskette bekommt die Nutzernummer 1 (USER_BROADCAST), wertet das DLCTRL also
//     wie die Referenz mit userid = -1 aus (nur Broadcast; sonst gaelten unbelegte Slots, Nibble 0, als eigene).
//   - TRACE-Abgriffe: hnap_rx_chain fuehrt keine heraus; die Eingaenge von hnap_trace liegen auf 0.
//   - Ausfallueberwachung der Zeitbasis: hnap_timebase hat keinen Eingang lost_hold (ap32.md §3); stall_active
//     von hnap_dbg bleibt offen (OFFEN, ap40.md).
`timescale 1ns/1ps
`default_nettype none

module hnap_core #(
    parameter        HNAP_DBG        = 1,
    parameter [31:0] VERSION         = 32'h0001_0040,
    parameter        LOST_CLKS       = 4096,
    parameter        STALL_CPS       = 128,
    parameter        P               = 8,
    // ROM-Dateien (bloss Dateinamen; Simulation setzt Pfade, Synthese traegt die Dateien als Quellen ein)
    parameter        SYMTAB_FILE     = "symtab_v1.hex",
    parameter        QPSK_FILE       = "const_qpsk_s20p8.hex",
    parameter        QAM16_FILE      = "const_qam16_s20p8.hex",
    parameter        QAM64_FILE      = "const_qam64_s20p8.hex",
    parameter        QAM256_FILE     = "const_qam256_s20p8.hex",
    parameter        S0_FILE         = "s0_sign.hex",
    parameter        S1_FILE         = "s1_sign.hex",
    parameter        TXTW_FILE       = "twiddle64_tx_s20p18.hex",
    parameter        PRE_FILE        = "preamble_i16.hex",
    parameter        SIN_FILE        = "sin1024.hex",
    parameter        RXTW_FILE       = "twiddle64.hex",
    parameter        W_FILE          = "s0_weight.hex",
    parameter        PROJ_FILE       = "chest_proj.hex",
    parameter        PN_FILE         = "pilot_pn.hex",
    parameter        FITW_FILE       = "pilot_fit_w.hex",
    parameter        SOFTTAB16_FILE  = "softtab_16.hex",
    parameter        SOFTTAB64_FILE  = "softtab_64.hex",
    parameter        SOFTTAB256_FILE = "softtab_256.hex",
    parameter        ILV_FILE        = "ilv_tab.hex"
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1

    // ---- AXI4-Lite (18 bit Adresse, 256 KiB) ---------------------------------------------------------------
    input  wire [17:0]        s_axi_awaddr,
    input  wire               s_axi_awvalid,
    output wire               s_axi_awready,
    input  wire [31:0]        s_axi_wdata,
    input  wire [3:0]         s_axi_wstrb,
    input  wire               s_axi_wvalid,
    output wire               s_axi_wready,
    output wire [1:0]         s_axi_bresp,
    output wire               s_axi_bvalid,
    input  wire               s_axi_bready,
    input  wire [17:0]        s_axi_araddr,
    input  wire               s_axi_arvalid,
    output wire               s_axi_arready,
    output wire [31:0]        s_axi_rdata,
    output wire [1:0]         s_axi_rresp,
    output wire               s_axi_rvalid,
    input  wire               s_axi_rready,
    output wire               irq_o,

    // ---- Abtastwerte 256 kS/s ------------------------------------------------------------------------------
    input  wire               ant_stb,          // hnap_rate_rx.smp_stb (Antenne)
    input  wire signed [15:0] ant_i,            // s16.15, stehen bis zum naechsten ant_stb
    input  wire signed [15:0] ant_q,
    output wire               tx_stb,           // -> hnap_rate_tx.smp_stb
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,
    output wire               ptt_o,

    // ---- Plattformrand (hnap_top) ---------------------------------------------------------------------------
    output wire               rf_enable,        // CTRL[0]
    output wire               rst_fifo,         // CTRL[11]
    output wire [4:0]         rate_shift_rx,    // RATE_SHIFT[4:0]
    output wire [4:0]         rate_shift_tx,    // RATE_SHIFT[12:8]
    input  wire               pf_lclk_alive,    // STATUS[0]
    input  wire [31:0]        pf_stat_lclk_hz,  // STAT_LCLK_HZ
    input  wire [17:0]        pf_stat_strobe,   // STAT_STROBE
    input  wire               pf_err_rx_ovf,    // Puls -> ERR_STATUS.afifo_rx_ovf
    input  wire               pf_err_tx_unf,    // Puls -> ERR_STATUS.afifo_tx_unf
    input  wire               pf_err_tx_sat,    // Puls -> ERR_STATUS.tx_sat (Ratenwandler TX)
    input  wire               pf_err_lclk_stop, // Puls -> ERR_STATUS.lclk_stopped
    input  wire               pf_err_budget     // Puls -> ERR_STATUS.budget (err_ovr der Ratenwandler)
);
    /* verilator lint_off PINCONNECTEMPTY */   // offene Diagnose-/Beobachtungsausgaenge sind gewollt

    localparam [20:0] THR_DET_M  = 21'd1468006;    // round(22,4 * 2^16), model/hnap_fxp/sync.py
    localparam [20:0] THR_SYNC_M = 21'd1258291;    // round(19,2 * 2^16)
    localparam [15:0] THR2_DET_R  = 16'd32113;     // Resetcode SYNC_THR[15:0]  (501,76 * 64, ARCH §8.2)
    localparam [15:0] THR2_SYNC_R = 16'd23593;     // Resetcode SYNC_THR[31:16] (368,64 * 64)
    localparam [31:0] FEATURES = (HNAP_DBG != 0) ? 32'h0000_001F : 32'h0000_0003;
                                                   // [0] TX [1] RX [2] FEC-Job [3] Ringe [4] Loop [5] TRACE

    // =====================================================================================================
    // Registerblock
    // =====================================================================================================
    wire        xb_req, xb_we, xb_ack;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata, xb_rdata;
    wire [3:0]  xb_wstrb;
    wire [12:0] rxq_level;
    wire [31:0] rxq_rdata;
    wire        rxq_pop, rxq_ovf;
    wire        txm_en, txm_par, txm_valid;
    wire [1:0]  txm_slot;
    wire [8:0]  txm_idx;
    wire [7:0]  txm_byte;
    wire [15:0] ctx_valid;
    wire [3:0]  ut_user;
    wire        ut_valid;
    wire [2:0]  ut_mcs;
    wire [11:0] ctrl;
    wire [1:0]  role;
    wire [8:0]  compat;
    wire [4:0]  rxsel;
    wire [11:0] loop_delay;
    wire [31:0] loop_cfo;
    wire [15:0] loop_gain;
    wire [12:0] rate_shift;
    wire [15:0] rx_offset_smp, ul_offset_smp;
    wire [12:0] timing_advance;
    wire [28:0] sched;
    wire [26:0] ptt_cfg;
    wire [31:0] sync_thr;
    wire [10:0] ue_id;
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire [4:0]  ring_ctrl;
    wire [5:0]  fec_job;
    wire [7:0]  trace_sel;
    wire        tb_set_epoch_stb;
    wire [47:0] tb_set_epoch;
    wire        ctx_cmd_stb;
    wire [5:0]  ctx_cmd;
    wire        fec_start;
    wire        lat_stb, lat_par, lat_ucslot, lat_last, lat_need;
    wire [5:0]  lat_mask;
    wire [39:0] lat_assign0, lat_assign1;
    wire [31:0] lat_desc0, lat_desc1;
    wire [26:0] lat_ulctrl;
    wire [1:0]  commit_pending;
    wire        ue_ra_done;

    // Zustand / Ereignisse
    wire        st_synced, st_synced_once, ptt_state;
    wire [7:0]  st_sync_state, st_s1_tries;
    wire [31:0] tb_tx, tb_rx;
    wire [47:0] t_abs;
    wire [31:0] ue_syncinfo, ue_dlctrl, ue_dlctrl_raw0;
    wire [15:0] ue_dlctrl_raw1;
    wire        ue_dlctrl_stb;
    wire [31:0] ring_wptr;
    wire        fec_done, fec_crc_ok;
    wire [31:0] sync_cfo, sync_t;
    wire [37:0] sync_e;
    reg  [31:0] lat_loop_r;
    wire        ev_rach, ev_sync_gain, ev_sync_loss, ev_trig;
    wire        smp_tick, sf_tick;
    wire [7:2]  err_in;
    wire [9:0]  cnt_inc;
    wire [7:0]  vit_qlevel;
    wire        tb_lost;

    hnap_axil_regs #(.VERSION(VERSION), .FEATURES(FEATURES), .XB_TIMEOUT(8'd255)) u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(s_axi_awaddr), .s_axi_awvalid(s_axi_awvalid), .s_axi_awready(s_axi_awready),
        .s_axi_wdata(s_axi_wdata), .s_axi_wstrb(s_axi_wstrb), .s_axi_wvalid(s_axi_wvalid),
        .s_axi_wready(s_axi_wready), .s_axi_bresp(s_axi_bresp), .s_axi_bvalid(s_axi_bvalid),
        .s_axi_bready(s_axi_bready), .s_axi_araddr(s_axi_araddr), .s_axi_arvalid(s_axi_arvalid),
        .s_axi_arready(s_axi_arready), .s_axi_rdata(s_axi_rdata), .s_axi_rresp(s_axi_rresp),
        .s_axi_rvalid(s_axi_rvalid), .s_axi_rready(s_axi_rready),
        .irq_o(irq_o),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .rxq_level(rxq_level), .rxq_rdata(rxq_rdata), .rxq_pop(rxq_pop), .rxq_ovf(rxq_ovf),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctx_valid(ctx_valid), .ut_user(ut_user), .ut_valid(ut_valid), .ut_mcs(ut_mcs), .ut_valid_vec(),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(rxsel), .loop_delay(loop_delay),
        .loop_cfo(loop_cfo), .loop_gain(loop_gain), .rate_shift(rate_shift),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(sync_thr), .ue_id(ue_id), .ue_rach(ue_rach),
        .bs_syncinfo(bs_syncinfo), .ring_ctrl(ring_ctrl), .fec_job(fec_job), .trace_sel(trace_sel),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),
        .ctx_cmd_stb(ctx_cmd_stb), .ctx_cmd(ctx_cmd), .fec_start(fec_start),
        .sf_tick(sf_tick), .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),
        .lat_ucslot(lat_ucslot), .lat_last(lat_last), .lat_need(lat_need),
        .lat_assign0(lat_assign0), .lat_assign1(lat_assign1), .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .commit_open(), .ue_ra_done(ue_ra_done),
        .st_lclk_alive(pf_lclk_alive), .st_synced(st_synced), .st_synced_once(st_synced_once),
        .st_timebase_lost(tb_lost), .st_ptt(ptt_state), .st_sync_state(st_sync_state),
        .st_s1_tries(st_s1_tries), .tb_tx(tb_tx), .tb_rx(tb_rx), .t_abs(t_abs),
        .ue_syncinfo(ue_syncinfo), .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),
        .ue_dlctrl_raw0(ue_dlctrl_raw0), .ue_dlctrl_raw1(ue_dlctrl_raw1), .ring_wptr(ring_wptr),
        .fec_done(fec_done), .fec_crc_ok(fec_crc_ok), .sync_cfo(sync_cfo), .sync_e(sync_e), .sync_t(sync_t),
        .lat_loop(lat_loop_r), .stat_lclk_hz(pf_stat_lclk_hz), .stat_strobe(pf_stat_strobe),
        .ev_rach(ev_rach), .ev_sync_gain(ev_sync_gain), .ev_sync_loss(ev_sync_loss),
        .ev_smp_tick(smp_tick), .ev_trig(ev_trig), .err_in(err_in), .cnt_inc(cnt_inc), .vit_qlevel(vit_qlevel)
    );

    assign rf_enable     = ctrl[0];
    assign rst_fifo      = ctrl[11];
    assign rate_shift_rx = rate_shift[4:0];
    assign rate_shift_tx = rate_shift[12:8];

    wire rst_tb = rst | ctrl[10];
    wire rst_tx = rst | ctrl[8];
    wire rst_rx = rst | ctrl[9];

    // =====================================================================================================
    // Debug-Infrastruktur (liefert den Abtasttakt)
    // =====================================================================================================
    wire               smp_stb;
    wire signed [15:0] rx_i, rx_q;
    wire               tb_stb, tb_valid;
    wire [15:0]        rx_frame;
    wire [2:0]         rx_sf;
    wire               txp_stb;
    wire signed [15:0] txp_i, txp_q;
    wire               dbg_err_ring, dbg_err_budget, dbg_xb_hit, dbg_xb_ack;
    wire [31:0]        dbg_xb_rdata;
    wire               x_job_valid, x_job_ready, x_job_punct, x_sb_re, x_sb_valid, x_rom_en;
    wire               x_out_valid, x_out_last, x_out_ready, x_active;
    wire [11:0]        x_job_nsteps, x_sb_idx, x_rom_i, x_rom_tab;
    wire [7:0]         x_sb_data, x_out_data;
    wire [2:0]         x_rom_mcs;
    wire               tr_wr_valid, tr_wr_ready, tr_wr_last;
    wire [31:0]        tr_wr_data;
    wire [6:1]         trig_src;

    hnap_dbg #(.HNAP_DBG(HNAP_DBG), .STALL_CPS(STALL_CPS), .POST(4096), .ROM_FILE(SIN_FILE)) u_dbg (
        .clk(clk), .rst(rst),
        .ant_stb(ant_stb), .ant_i(ant_i), .ant_q(ant_q),
        .smp_stb_o(smp_stb), .rx_i(rx_i), .rx_q(rx_q),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .tb_lost(tb_lost), .t_abs(t_abs[31:0]),
        .rx_frame(rx_frame), .rx_sf(rx_sf),
        .txp_stb(txp_stb), .txp_i(txp_i), .txp_q(txp_q),
        .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q),
        .rxsel(rxsel), .loop_delay(loop_delay), .loop_cfo(loop_cfo), .loop_gain(loop_gain),
        .ring_ctrl(ring_ctrl), .fec_job(fec_job), .fec_start(fec_start), .trace_sel(trace_sel),
        .trig_src(trig_src), .ring_wptr(ring_wptr), .fec_done(fec_done), .fec_crc_ok(fec_crc_ok),
        .fec_busy(), .ev_trig(ev_trig), .err_ring_ovr(dbg_err_ring), .err_budget(dbg_err_budget),
        .stall_active(),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_hit(dbg_xb_hit), .xb_ack(dbg_xb_ack), .xb_rdata(dbg_xb_rdata),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid),
        .x_sb_data(x_sb_data), .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i),
        .x_rom_tab(x_rom_tab), .x_out_valid(x_out_valid), .x_out_data(x_out_data),
        .x_out_last(x_out_last), .x_out_ready(x_out_ready),
        .t1_valid(1'b0), .t1_first(1'b0), .t1_last(1'b0), .t1_data(8'd0), .t1_meta(9'd0),
        .t2_valid(1'b0), .t2_first(1'b0), .t2_last(1'b0), .t2_data(32'd0), .t2_meta(9'd0),
        .t3_valid(1'b0), .t3_first(1'b0), .t3_last(1'b0), .t3_data(32'd0), .t3_meta(9'd0),
        .t4_valid(1'b0), .t4_first(1'b0), .t4_last(1'b0), .t4_data(32'd0), .t4_meta(9'd0),
        .rxq_wr_valid(tr_wr_valid), .rxq_wr_ready(tr_wr_ready), .rxq_wr_data(tr_wr_data),
        .rxq_wr_last(tr_wr_last), .trace_busy()
    );

    // =====================================================================================================
    // Zeitbasis
    // =====================================================================================================
    wire [15:0] tx_frame;
    wire [2:0]  tx_sf, pt_sf, lt_sf;
    wire [5:0]  tx_sym, rx_sym, pt_sym, lt_sym;
    wire [6:0]  rx_smp;
    wire        tx_sym_start, rx_sym_start, pt_sym_start, lt_sym_start;
    wire        tx_jump_big, tb_restart, epoch_valid, tx_pend;
    wire        tx_idle, tx_quiet;
    wire        rxc_epoch_stb;
    wire [47:0] rxc_epoch_t;
    // Epochenbefehl: Register ODER PL-Sync (ARCH §5.2.1; im selben Takt hat das Register Vorrang)
    wire        tb_epoch_stb = tb_set_epoch_stb | rxc_epoch_stb;
    wire [47:0] tb_epoch_t   = tb_set_epoch_stb ? tb_set_epoch : rxc_epoch_t;

    hnap_timebase #(.LOST_CLKS(LOST_CLKS)) u_tb (
        .clk(clk), .rst(rst_tb), .smp_stb(smp_stb),
        .run(ctrl[1]), .role_tx(role[0]), .role_rx(role[1]),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .ptt_lead(ptt_cfg[11:0]), .sched_sym(sched[5:0]), .latch_lead(sched[11:8]),
        .smp_tick_n(sched[28:16]), .epoch_stb(tb_epoch_stb), .epoch_t(tb_epoch_t),
        .tx_idle(tx_idle), .tx_quiet(tx_quiet),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym), .tx_smp(),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(), .pt_sf(pt_sf), .pt_sym(pt_sym), .pt_smp(),
        .lt_frame(), .lt_sf(lt_sf), .lt_sym(lt_sym), .lt_smp(),
        .tb_tx(tb_tx), .tb_rx(tb_rx),
        .tx_sym_start(tx_sym_start), .rx_sym_start(rx_sym_start), .rx_sym_end(),
        .pt_sym_start(pt_sym_start), .lt_sym_start(lt_sym_start), .sf_tick(sf_tick), .resync_arm(),
        .ra_window(), .smp_tick(smp_tick), .tx_jump(), .tx_jump_big(tx_jump_big), .rx_jump(),
        .rx_jump_big(), .pt_jump_big(), .lt_jump_big(), .tb_restart(tb_restart), .tb_lost(tb_lost),
        .epoch_valid(epoch_valid), .epoch_err(), .tx_pend(tx_pend), .cfg_upd()
    );

    // =====================================================================================================
    // Fensterdekodierung (xb_addr = AXI-Adresse[17:2]; xb_addr[15:10] = Adresse[17:12])
    // =====================================================================================================
    wire sel_symtab = (xb_addr[15:10] == 6'd1);           // 0x01000 ... 0x01FFF
    wire sel_ctx    = (xb_addr[15:11] == 5'b00010);       // 0x04000 ... 0x05FFF
    wire sel_gap    = !sel_symtab && !sel_ctx && !dbg_xb_hit;
    // REG (0), TXMEM (2), USERTAB (3) bedient hnap_axil_regs selbst, sie erscheinen nie auf dem Fensterbus.
    wire st_xb_sel  = xb_req && sel_symtab && !ctrl[8];   // bei CTRL.rst_tx = 1 keine Antwort (SLVERR)
    wire st_tx_ack, st_rx_ack, ctx_ack;
    wire [31:0] st_tx_rdata, st_rx_rdata, ctx_rdata;
    reg  gap_ack_r;

    always @(posedge clk) begin
        if (rst)
            gap_ack_r <= 1'b0;
        else
            gap_ack_r <= xb_req && sel_gap && !gap_ack_r;
    end

    assign xb_ack   = st_rx_ack | ctx_ack | dbg_xb_ack | gap_ack_r;
    assign xb_rdata = (st_rx_ack ? st_rx_rdata : 32'd0) | (ctx_ack ? ctx_rdata : 32'd0) |
                      (dbg_xb_ack ? dbg_xb_rdata : 32'd0);

    // =====================================================================================================
    // Sendekette
    // =====================================================================================================
    wire ilv_a_en;
    wire [2:0]  ilv_a_mcs;
    wire [11:0] ilv_a_i, ilv_a_tab;
    wire tx_err_sat, tx_err_budget;

    hnap_tx_top #(
        .SYMTAB_FILE(SYMTAB_FILE), .QPSK_FILE(QPSK_FILE), .QAM16_FILE(QAM16_FILE), .QAM64_FILE(QAM64_FILE),
        .QAM256_FILE(QAM256_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .TW_FILE(TXTW_FILE),
        .PRE_FILE(PRE_FILE)
    ) u_tx (
        .clk(clk), .rst(rst_tx),
        .role_tx(role[0]), .tx_enable(ctrl[2]), .compat_tx_wrap(compat[1]), .compat_ptt_gap(compat[4]),
        .ptt_cfg(ptt_cfg),
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_jump_big | tb_restart),
        .epoch_valid(role[1] ? epoch_valid : 1'b1),     // gekreuzt UE-TX/BS-RX: keine Epoche noetig
        .tx_pend(tx_pend), .tx_quiet(tx_quiet), .tx_idle(tx_idle),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask), .lat_ucslot(lat_ucslot),
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .ue_rach(ue_rach), .ue_ra_done(ue_ra_done),
        .bs_syncinfo(bs_syncinfo), .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ilv_en(ilv_a_en), .ilv_mcs(ilv_a_mcs), .ilv_i(ilv_a_i), .ilv_tab(ilv_a_tab),
        .xb_sel(st_xb_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(st_tx_ack), .xb_rdata(st_tx_rdata),
        .tx_stb(txp_stb), .tx_i(txp_i), .tx_q(txp_q), .tx_sat(), .tx_n(),
        .ptt_o(ptt_o), .ptt_state(ptt_state),
        .err_tx_sat(tx_err_sat), .err_budget(tx_err_budget), .err_vec()
    );

    // =====================================================================================================
    // Empfangs-Symboltabelle (ARCH §6.8 N9: role_ue = role_rx, nur Port rx) und Interleaver-ROM
    // =====================================================================================================
    wire        st_req, st_valid;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire [11:0] st_ent;

    hnap_symtab #(.INIT_FILE(SYMTAB_FILE)) u_strx (
        .clk(clk), .rst(rst), .role_ue(role[1]),
        .tx_req(1'b0), .tx_sf(3'd0), .tx_sym(6'd0), .tx_valid(), .tx_ent(), .tx_type(), .tx_slot(),
        .tx_pilot(), .tx_pn_reset(), .tx_first(), .tx_last(),
        .rx_req(st_req), .rx_sf(st_sf), .rx_sym(st_sym), .rx_valid(st_valid), .rx_ent(st_ent), .rx_type(),
        .rx_slot(), .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(st_xb_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(st_rx_ack), .xb_rdata(st_rx_rdata)
    );

    wire        ilv_b_en;
    wire [2:0]  ilv_b_mcs;
    wire [11:0] ilv_b_i, ilv_b_tab;

    hnap_ilv_rom #(.TAB_FILE(ILV_FILE)) u_ilv (
        .clk(clk), .a_en(ilv_a_en), .a_mcs(ilv_a_mcs), .a_i(ilv_a_i), .a_tab(ilv_a_tab),
        .b_en(ilv_b_en), .b_mcs(ilv_b_mcs), .b_i(ilv_b_i), .b_tab(ilv_b_tab)
    );

    // =====================================================================================================
    // Schwellen aus SYNC_THR (ARCH §17 W3): thr = floor(sqrt(v * 2^26)), Resetcodes -> Model-Konstanten
    // =====================================================================================================
    reg  [20:0] thr_det_r, thr_sync_r;
    reg  [31:0] thr_in_r;          // Registerwert, fuer den gerechnet wird
    reg         thr_busy_r;
    reg  [4:0]  thr_it_r;
    reg  [41:0] rad_d_r, rad_s_r;  // Radikand (wird links herausgeschoben)
    reg  [23:0] rem_d_r, rem_s_r;  // Rest (<= 2 * Teilergebnis < 2^22)
    reg  [20:0] res_d_r, res_s_r;  // Teilergebnis
    wire [25:0] rem_d_sh = {rem_d_r, rad_d_r[41:40]};
    wire [25:0] rem_s_sh = {rem_s_r, rad_s_r[41:40]};
    wire [25:0] try_d    = {3'b000, res_d_r, 2'b01};
    wire [25:0] try_s    = {3'b000, res_s_r, 2'b01};
    wire        ge_d     = (rem_d_sh >= try_d);
    wire [25:0] rem_d_nx = ge_d ? (rem_d_sh - try_d) : rem_d_sh;
    wire        ge_s     = (rem_s_sh >= try_s);
    wire [25:0] rem_s_nx = ge_s ? (rem_s_sh - try_s) : rem_s_sh;

    always @(posedge clk) begin
        if (rst) begin
            thr_det_r  <= THR_DET_M;
            thr_sync_r <= THR_SYNC_M;
            thr_in_r   <= {THR2_SYNC_R, THR2_DET_R};
            thr_busy_r <= 1'b0;
            thr_it_r   <= 5'd0;
            rad_d_r    <= 42'd0;
            rad_s_r    <= 42'd0;
            rem_d_r    <= 24'd0;
            rem_s_r    <= 24'd0;
            res_d_r    <= 21'd0;
            res_s_r    <= 21'd0;
        end else if (!thr_busy_r) begin
            if (sync_thr != thr_in_r) begin
                thr_in_r   <= sync_thr;
                thr_busy_r <= 1'b1;
                thr_it_r   <= 5'd20;
                rad_d_r    <= {sync_thr[15:0], 26'd0};
                rad_s_r    <= {sync_thr[31:16], 26'd0};
                rem_d_r    <= 24'd0;
                rem_s_r    <= 24'd0;
                res_d_r    <= 21'd0;
                res_s_r    <= 21'd0;
            end
        end else begin
            rad_d_r <= {rad_d_r[39:0], 2'b00};
            rad_s_r <= {rad_s_r[39:0], 2'b00};
            rem_d_r <= rem_d_nx[23:0];
            rem_s_r <= rem_s_nx[23:0];
            res_d_r <= {res_d_r[19:0], ge_d};
            res_s_r <= {res_s_r[19:0], ge_s};
            thr_it_r <= thr_it_r - 5'd1;
            if (thr_it_r == 5'd0) begin
                thr_busy_r <= 1'b0;
                thr_det_r  <= (thr_in_r[15:0]  == THR2_DET_R)  ? THR_DET_M  : {res_d_r[19:0], ge_d};
                thr_sync_r <= (thr_in_r[31:16] == THR2_SYNC_R) ? THR_SYNC_M : {res_s_r[19:0], ge_s};
            end
        end
    end

    // =====================================================================================================
    // Empfangskette
    // =====================================================================================================
    wire        rxc_wr_valid, rxc_wr_ready, rxc_wr_last;
    wire [31:0] rxc_wr_data;
    wire        rx_err_budget;
    wire [15:0] rach_timing;
    // UE nicht assoziiert (UE_ID.associated = 0): DLCTRL wie die Referenz mit userid = -1 auswerten
    // (H/phy/phy_ue.c:81, 214-232): nur Broadcast. Nibble 1 (USER_BROADCAST) ist nie eine Nutzernummer
    // eines UL-Slots oder ULCTRL, Nibble 0 (USER_UNUSED) darf nicht als eigene Nummer gelten.
    wire [3:0]  ue_userid_eff = ue_id[4] ? ue_id[3:0] : 4'd1;

    hnap_rx_chain #(
        .P(P), .SIN_FILE(SIN_FILE), .TW_FILE(RXTW_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE),
        .W_FILE(W_FILE), .PROJ_FILE(PROJ_FILE), .PN_FILE(PN_FILE), .FITW_FILE(FITW_FILE),
        .SOFTTAB16_FILE(SOFTTAB16_FILE), .SOFTTAB64_FILE(SOFTTAB64_FILE), .SOFTTAB256_FILE(SOFTTAB256_FILE)
    ) u_rx (
        .clk(clk), .rst(rst_rx),
        .tb_stb(tb_stb), .t_abs(t_abs), .rx_i(rx_i), .rx_q(rx_q),
        .role_rx(role[1]), .rx_sym_start(rx_sym_start), .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym),
        .rx_smp(rx_smp), .lat_assign0(lat_assign0), .lat_assign1(lat_assign1),
        .ut_user(ut_user), .ut_valid(ut_valid), .ut_mcs(ut_mcs),
        .rx_en(ctrl[3]), .compat(compat), .ue_userid(ue_userid_eff), .mcs_dl(ue_id[10:8]),
        .thr_det(thr_det_r), .thr_sync(thr_sync_r),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .ilv_en(ilv_b_en), .ilv_mcs(ilv_b_mcs), .ilv_i(ilv_b_i), .ilv_tab(ilv_b_tab),
        .rxq_wr_valid(rxc_wr_valid), .rxq_wr_ready(rxc_wr_ready), .rxq_wr_data(rxc_wr_data),
        .rxq_wr_last(rxc_wr_last),
        .epoch_stb(rxc_epoch_stb), .epoch_t(rxc_epoch_t),
        .ctx_cmd_stb(ctx_cmd_stb), .ctx_cmd(ctx_cmd),
        .ctx_dbg_req(xb_req && sel_ctx), .ctx_dbg_addr(xb_addr[10:0]), .ctx_dbg_ack(ctx_ack),
        .ctx_dbg_rdata(ctx_rdata), .ctx_valid(ctx_valid),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl_raw0(ue_dlctrl_raw0),
        .ue_dlctrl_raw1(ue_dlctrl_raw1), .ue_syncinfo(ue_syncinfo), .ue_syncinfo_stb(),
        .cnt_inc(cnt_inc), .vit_qlevel(vit_qlevel), .sync_cfo(sync_cfo), .sync_e(sync_e), .sync_t(sync_t),
        .st_synced(st_synced), .st_synced_once(st_synced_once), .st_sync_state(st_sync_state),
        .st_s1_tries(st_s1_tries), .ev_sync_gain(ev_sync_gain), .ev_sync_loss(ev_sync_loss),
        .err_budget(rx_err_budget), .ev_rach(ev_rach), .rach_timing(rach_timing),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_active(x_active), .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx),
        .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data), .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs),
        .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab), .x_out_valid(x_out_valid), .x_out_data(x_out_data),
        .x_out_last(x_out_last), .x_out_ready(x_out_ready)
    );

    // =====================================================================================================
    // RXQ mit paketweisem Schreib-Arbiter (Empfangskette vor TRACE)
    // =====================================================================================================
    reg  rq_busy_r;                 // ein Paket laeuft
    reg  rq_own_r;                  // 0 Empfangskette, 1 TRACE
    wire g_rx = rq_busy_r ? !rq_own_r : rxc_wr_valid;
    wire g_tr = rq_busy_r ?  rq_own_r : (!rxc_wr_valid && tr_wr_valid);
    wire        rq_wr_valid = (g_rx && rxc_wr_valid) || (g_tr && tr_wr_valid);
    wire [31:0] rq_wr_data  = g_rx ? rxc_wr_data : tr_wr_data;
    wire        rq_wr_last  = g_rx ? rxc_wr_last : tr_wr_last;
    wire        rq_wr_ready;

    assign rxc_wr_ready = g_rx && rq_wr_ready;
    assign tr_wr_ready  = g_tr && rq_wr_ready;

    always @(posedge clk) begin
        if (rst_rx) begin
            rq_busy_r <= 1'b0;
            rq_own_r  <= 1'b0;
        end else if (rq_wr_valid && rq_wr_ready) begin
            rq_busy_r <= !rq_wr_last;
            rq_own_r  <= g_tr;
        end
    end

    hnap_rxq #(.AW(12), .RESERVE(4)) u_rxq (
        .clk(clk), .rst(rst_rx),
        .wr_valid(rq_wr_valid), .wr_ready(rq_wr_ready), .wr_data(rq_wr_data), .wr_last(rq_wr_last),
        .level(rxq_level), .rd_data(rxq_rdata), .rd_pop(rxq_pop), .ovf(rxq_ovf), .n_drop()
    );

    // =====================================================================================================
    // LAT_LOOP: gekreuzt BS-TX -> UE-RX, Epoche des PL-Sync gegen den Beginn von TX-Symbol 62 in Subframe 0
    // =====================================================================================================
    reg [31:0] t_s62_r;
    always @(posedge clk) begin
        if (rst) begin
            t_s62_r    <= 32'd0;
            lat_loop_r <= 32'd0;
        end else begin
            if (tb_stb && tb_valid && tx_sym_start && (tx_sf == 3'd0) && (tx_sym == 6'd62))
                t_s62_r <= t_abs[31:0];
            if (rxc_epoch_stb && !role[0] && role[1])
                lat_loop_r <= rxc_epoch_t[31:0] - t_s62_r;
        end
    end

    // =====================================================================================================
    // Ereignisse, Fehler, Trigger
    // =====================================================================================================
    assign err_in[2] = pf_err_rx_ovf;
    assign err_in[3] = pf_err_tx_unf;
    assign err_in[4] = tx_err_sat | pf_err_tx_sat;
    assign err_in[5] = dbg_err_ring;
    assign err_in[6] = pf_err_lclk_stop;
    assign err_in[7] = tx_err_budget | rx_err_budget | dbg_err_budget | pf_err_budget;

    // Triggerquellen RING_CTRL[3:1] (docs/abweichungen/ap32.md §2): 1 SYNC_GAIN, 2 SYNC_LOSS, 3 CRC-Fehler
    // (beliebige Kanalart), 4 RACH, 5 DLCTRL empfangen, 6 SMP_TICK
    assign trig_src = {smp_tick, ue_dlctrl_stb, ev_rach, (cnt_inc[1] | cnt_inc[3] | cnt_inc[5] | cnt_inc[7]),
                       ev_sync_loss, ev_sync_gain};

    wire unused_ok = &{1'b0, st_tx_ack, st_tx_rdata, x_active, rach_timing, rate_shift[7:5], sched[7:6],
                       sched[15:12], ue_id[7:5], ctrl[7:4], rem_d_nx[25:24], rem_s_nx[25:24]};
endmodule

`default_nettype wire
