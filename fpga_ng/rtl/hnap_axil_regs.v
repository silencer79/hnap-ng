// hnap_axil_regs.v - AXI4-Lite-Naht PS/PL: Register, TXMEM, USERTAB, Fensterbus (AP-31)
//
// Adressraum ARCH §8.1 (18 bit, Wortzugriff); Register ARCH §8.2; maschinenlesbare
// Tabelle rtl/hnap_regs.yaml (daraus sw/hnap_regs.h und die Soll-Werte von tb/ap31).
// Festlegungen ueber ARCH hinaus: docs/abweichungen/ap31.md.
//
// AXI4-Lite-Slave: AW und W werden getrennt gelatcht (Reihenfolge beliebig), ein
// Zugriff nach dem anderen, Lesen und Schreiben wechseln sich bei Gleichstand ab.
// WSTRB wird beachtet. Antwort immer OKAY, ausser SLVERR bei Zeitueberschreitung des
// Fensterbusses. Nicht belegte Adressen im REG-Fenster: lesen 0, Schreiben wirkungslos.
//
// Fenster:  REG 0x00000 (intern)      TXMEM 0x02000 (hnap_txmem, intern)
//           USERTAB 0x03000 (hnap_usertab, intern)
//           alle uebrigen (SYMTAB, CTX, FEC_IN, FEC_OUT, RXRING, TXRING) ueber den
//           Fensterbus xb_*: xb_req steht mit xb_we/xb_addr (= Adresse[17:2])/xb_wdata/
//           xb_wstrb, bis xb_ack (ein Takt, mit xb_rdata) kommt; ohne xb_ack nach
//           XB_TIMEOUT Takten: SLVERR, Lesedaten 0.
//
// W1C (IRQ_STATUS, ERR_STATUS): Hardware-Setzen hat Vorrang vor dem Loeschen im selben
// Takt (hnap_irq). IRQ_STATUS.rxq_ne ist eine Pegelquelle (rxq_level != 0), alle anderen
// Quellen sind Ein-Takt-Pulse. IRQ_STATUS.err pulst bei jedem neu gemeldeten Fehler.
//
// Sendeprotokoll (ARCH §2.3, §8.4):
//   SCHED_SNAP <= tb_tx bei sf_tick (haelt bis zum naechsten sf_tick).
//   Commit-Fenster je Paritaet p: oeffnet bei sf_tick fuer p = ~tb_tx[16]
//   (role_tx = 0, BS: Ziel ist der naechste Subframe) bzw. bei ue_dlctrl_stb fuer
//   p = ue_dlctrl[24] (role_tx = 1, UE); schliesst beim Latch-Punkt mit lat_last.
//   COMMIT[p] bei offenem Fenster setzt pending[p]. COMMIT[p] bei geschlossenem Fenster
//   (oder im Takt des Latch-Punkts) wird verworfen: late_commit, CNT_COMMIT_DROP, die
//   valid-Bits von TX_DESCp (und UE_ULCTRL dieser Paritaet) werden geloescht; die
//   gelatchten Ausgaben bleiben unveraendert.
//   Latch-Punkt (lat_stb, Paritaet lat_par, lat_mask): fuer jedes Maskenbit wird der
//   Schattenwert uebernommen, wenn pending[lat_par] = 1, sonst 0:
//       lat_mask[3:0]  Deskriptor-Byte des Slots 0..3 -> lat_desc<p>; valid im Schatten
//                      wird geloescht (ein Slot wird nie zweimal gesendet)
//       lat_mask[4]    ASSIGNp -> lat_assign<p> ({HI[7:0], LO[31:0]})
//       lat_mask[5]    UE_ULCTRL -> lat_ulctrl, nur wenn dessen parity = lat_par und
//                      slot = lat_ucslot; valid im Schatten wird geloescht
//   Fehlt pending und ist lat_need = 1: late_commit, CNT_LATE, IRQ LATE.
//   lat_last = 1 loescht pending[lat_par] und schliesst das Fenster.
`timescale 1ns/1ps
`default_nettype none

module hnap_axil_regs #(
    parameter [31:0] VERSION    = 32'h0001_0000,
    parameter [31:0] FEATURES   = 32'h0000_0000,
    parameter [7:0]  XB_TIMEOUT = 8'd255
) (
    input  wire        clk,
    input  wire        rst,                 // synchron, aktiv 1

    // ---- AXI4-Lite -----------------------------------------------------------
    input  wire [17:0] s_axi_awaddr,
    input  wire        s_axi_awvalid,
    output wire        s_axi_awready,
    input  wire [31:0] s_axi_wdata,
    input  wire [3:0]  s_axi_wstrb,
    input  wire        s_axi_wvalid,
    output wire        s_axi_wready,
    output reg  [1:0]  s_axi_bresp,
    output reg         s_axi_bvalid,
    input  wire        s_axi_bready,
    input  wire [17:0] s_axi_araddr,
    input  wire        s_axi_arvalid,
    output wire        s_axi_arready,
    output reg  [31:0] s_axi_rdata,
    output reg  [1:0]  s_axi_rresp,
    output reg         s_axi_rvalid,
    input  wire        s_axi_rready,

    output wire        irq_o,

    // ---- Fensterbus (SYMTAB, CTX, FEC_IN, FEC_OUT, RXRING, TXRING) -----------
    output wire        xb_req,
    output wire        xb_we,
    output wire [15:0] xb_addr,             // AXI-Adresse[17:2]
    output wire [31:0] xb_wdata,
    output wire [3:0]  xb_wstrb,
    input  wire        xb_ack,
    input  wire [31:0] xb_rdata,

    // ---- RXQ-Leseseite (hnap_rxq) --------------------------------------------
    input  wire [12:0] rxq_level,
    input  wire [31:0] rxq_rdata,
    output wire        rxq_pop,
    input  wire        rxq_ovf,             // Puls je verworfenem Paket

    // ---- TXMEM Port B (Sendekette) -------------------------------------------
    input  wire        txm_en,
    input  wire        txm_par,
    input  wire [1:0]  txm_slot,
    input  wire [8:0]  txm_idx,
    output wire        txm_valid,
    output wire [7:0]  txm_byte,

    // ---- USERTAB ---------------------------------------------------------------
    input  wire [15:0] ctx_valid,
    input  wire [3:0]  ut_user,
    output wire        ut_valid,
    output wire [2:0]  ut_mcs,
    output wire [15:0] ut_valid_vec,

    // ---- Konfiguration (Feldlagen: hnap_regs.yaml) ---------------------------
    output wire [11:0] ctrl,
    output wire [1:0]  role,
    output wire [8:0]  compat,
    output wire [4:0]  rxsel,
    output wire [11:0] loop_delay,
    output wire [31:0] loop_cfo,
    output wire [15:0] loop_gain,
    output wire [12:0] rate_shift,
    output wire [15:0] rx_offset_smp,
    output wire [15:0] ul_offset_smp,
    output wire [12:0] timing_advance,
    output wire [28:0] sched,
    output wire [26:0] ptt_cfg,
    output wire [31:0] sync_thr,
    output wire [10:0] ue_id,
    output wire [16:0] ue_rach,             // [16] send_ra steht bis ue_ra_done
    output wire [15:0] bs_syncinfo,
    output wire [4:0]  ring_ctrl,
    output wire [5:0]  fec_job,
    output wire [7:0]  trace_sel,

    // ---- Schreib-Pulse ---------------------------------------------------------
    output reg         tb_set_epoch_stb,
    output wire [47:0] tb_set_epoch,
    output reg         ctx_cmd_stb,
    output reg  [5:0]  ctx_cmd,
    output reg         fec_start,

    // ---- Sendeprotokoll ---------------------------------------------------------
    input  wire        sf_tick,
    input  wire        lat_stb,
    input  wire        lat_par,
    input  wire [5:0]  lat_mask,
    input  wire        lat_ucslot,
    input  wire        lat_last,
    input  wire        lat_need,
    output wire [39:0] lat_assign0,
    output wire [39:0] lat_assign1,
    output wire [31:0] lat_desc0,
    output wire [31:0] lat_desc1,
    output wire [26:0] lat_ulctrl,
    output wire [1:0]  commit_pending,
    output wire [1:0]  commit_open,
    input  wire        ue_ra_done,          // Puls: RA-Burst uebernommen, loescht send_ra

    // ---- Zustand (RO) ------------------------------------------------------------
    input  wire        st_lclk_alive,
    input  wire        st_synced,
    input  wire        st_synced_once,
    input  wire        st_timebase_lost,
    input  wire        st_ptt,
    input  wire [7:0]  st_sync_state,
    input  wire [7:0]  st_s1_tries,
    input  wire [31:0] tb_tx,               // {frame[11:0], 1'b0, sf, 2'b0, sym, 1'b0, smp}
    input  wire [31:0] tb_rx,
    input  wire [47:0] t_abs,
    input  wire [31:0] ue_syncinfo,
    input  wire [31:0] ue_dlctrl,
    input  wire        ue_dlctrl_stb,       // Puls: neues DLCTRL dekodiert (ue_dlctrl gueltig)
    input  wire [31:0] ue_dlctrl_raw0,
    input  wire [15:0] ue_dlctrl_raw1,
    input  wire [31:0] ring_wptr,
    input  wire        fec_done,            // Pegel
    input  wire        fec_crc_ok,
    input  wire [31:0] sync_cfo,
    input  wire [37:0] sync_e,              // Fensterenergie E (u38); Register = E[37:6]
    input  wire [31:0] sync_t,
    input  wire [31:0] lat_loop,
    input  wire [31:0] stat_lclk_hz,
    input  wire [17:0] stat_strobe,

    // ---- Ereignisse (Ein-Takt-Pulse) ---------------------------------------------
    input  wire        ev_rach,
    input  wire        ev_sync_gain,
    input  wire        ev_sync_loss,
    input  wire        ev_smp_tick,
    input  wire        ev_trig,
    input  wire [7:2]  err_in,              // afifo_rx_ovf, afifo_tx_unf, tx_sat, ring_ovr, lclk_stopped, budget
    input  wire [9:0]  cnt_inc,             // CNT_CRC_OK_DATA ... CNT_RACH (0x100 ... 0x124)
    input  wire [7:0]  vit_qlevel           // Fuellstand der Viterbi-Warteschlange (Maximum -> 0x13C)
);
    // ------------------------------------------------------------------ Wortindizes REG
    localparam [9:0] A_ID = 10'h000, A_VERSION = 10'h001, A_FEATURES = 10'h002, A_SCRATCH = 10'h003,
                     A_CTRL = 10'h004, A_ROLE = 10'h005, A_STATUS = 10'h006, A_COMPAT = 10'h007,
                     A_RXSEL = 10'h008, A_LOOP_DELAY = 10'h009, A_LOOP_CFO = 10'h00A, A_LOOP_GAIN = 10'h00B,
                     A_RATE_SHIFT = 10'h00C,
                     A_IRQ_STATUS = 10'h010, A_IRQ_ENABLE = 10'h011, A_ERR_STATUS = 10'h012, A_SCHED_SNAP = 10'h013,
                     A_TB_TX = 10'h014, A_TB_RX = 10'h015, A_T_ABS_LO = 10'h016, A_T_ABS_HI = 10'h017,
                     A_EPOCH_LO = 10'h018, A_EPOCH_HI = 10'h019, A_RX_OFFSET = 10'h01A, A_UL_OFFSET = 10'h01B,
                     A_TIMING_ADV = 10'h01C, A_SCHED = 10'h01D, A_PTT = 10'h01E, A_SYNC_THR = 10'h01F,
                     A_UE_ID = 10'h020, A_UE_RACH = 10'h021, A_BS_SYNCINFO = 10'h022, A_UE_SYNCINFO = 10'h023,
                     A_ASSIGN0_LO = 10'h024, A_ASSIGN0_HI = 10'h025, A_ASSIGN1_LO = 10'h026, A_ASSIGN1_HI = 10'h027,
                     A_TX_DESC0 = 10'h028, A_TX_DESC1 = 10'h029, A_UE_ULCTRL = 10'h02A, A_COMMIT = 10'h02B,
                     A_COMMIT_STATUS = 10'h02C, A_UE_DLCTRL = 10'h02D, A_UE_DLCTRL_RAW0 = 10'h02E,
                     A_UE_DLCTRL_RAW1 = 10'h02F, A_CTX_CMD = 10'h030, A_RXQ_LEVEL = 10'h031, A_RXQ_DATA = 10'h032,
                     A_RING_CTRL = 10'h034, A_RING_WPTR = 10'h035, A_FEC_JOB = 10'h036, A_TRACE_SEL = 10'h037,
                     A_SYNC_CFO = 10'h038, A_SYNC_RSSI_E = 10'h039, A_SYNC_T = 10'h03A, A_LAT_LOOP = 10'h03B,
                     A_STAT_LCLK_HZ = 10'h050, A_STAT_STROBE = 10'h051;
    // CNT_*: Wortindex 0x40 ... 0x4F

    // ------------------------------------------------------------------ Schreibmasken
    localparam [31:0] M_CTRL = 32'h0000_0F0F, M_ROLE = 32'h0000_0003, M_COMPAT = 32'h0000_013F,
                      M_RXSEL = 32'h0000_0013, M_LOOP_DELAY = 32'h0000_0FFF, M_LOOP_GAIN = 32'h0000_FF0F,
                      M_RATE_SHIFT = 32'h0000_1F1F, M_IRQ = 32'h0000_07FF, M_S16 = 32'h0000_FFFF,
                      M_TA = 32'h0000_1FFF, M_SCHED = 32'h1FFF_0F3F, M_PTT = 32'h07FF_FFFF,
                      M_UE_ID = 32'h0000_071F, M_UE_RACH = 32'h0001_FFFF, M_ASSIGN_HI = 32'h0000_00FF,
                      M_TX_DESC = 32'hF0F0_F0F0, M_UE_ULCTRL = 32'h07FF_FFFF, M_RING_CTRL = 32'h0000_001F,
                      M_FEC_JOB = 32'h0000_003F, M_TRACE_SEL = 32'h0000_00FF;
    localparam [31:0] M_UE_SYNCINFO = 32'hFF01_FFFF, M_UE_DLCTRL = 32'h0701_3FFF, M_RING_WPTR = 32'hFFFF_1FFF,
                      M_TB = 32'hFFF7_3F7F;
    localparam [31:0] R_SCHED = 32'h0088_0228, R_SYNC_THR = 32'h5C29_7D71;

    // ------------------------------------------------------------------ AXI-Annahme
    reg        aw_have_r, w_have_r, ar_have_r;
    reg [15:0] aw_addr_r, ar_addr_r;
    reg [31:0] w_data_r;
    reg [3:0]  w_strb_r;

    assign s_axi_awready = !aw_have_r;
    assign s_axi_wready  = !w_have_r;
    assign s_axi_arready = !ar_have_r;

    // ------------------------------------------------------------------ Zugriffsautomat
    localparam [2:0] S_IDLE = 3'd0, S_EXEC = 3'd1, S_WAIT = 3'd2, S_XBUS = 3'd3, S_RESP = 3'd4;

    reg [2:0]  st_r;
    reg        prio_rd_r;                   // 1 = naechster Gleichstand geht an das Lesen
    reg        op_we_r;
    reg [15:0] op_addr_r;
    reg [31:0] op_wdata_r;
    reg [3:0]  op_wstrb_r;
    reg [7:0]  xb_cnt_r;

    wire       wr_avail = aw_have_r && w_have_r;
    wire       take_wr  = (st_r == S_IDLE) && wr_avail && !(ar_have_r && prio_rd_r);
    wire       take_rd  = (st_r == S_IDLE) && ar_have_r && !take_wr;

    wire       op_stb   = (st_r == S_EXEC);
    wire [5:0] op_win   = op_addr_r[15:10];
    wire [9:0] ridx     = op_addr_r[9:0];
    wire       is_reg   = (op_win == 6'h00);
    wire       is_txm   = (op_win == 6'h02);
    wire       is_ut    = (op_win == 6'h03);
    wire       is_xb    = !is_reg && !is_txm && !is_ut;

    wire       reg_wr   = op_stb && op_we_r && is_reg;
    wire       reg_rd   = op_stb && !op_we_r && is_reg;
    wire [31:0] wd      = op_wdata_r;
    wire [3:0]  ws      = op_wstrb_r;
    wire [15:0] wdz     = {ws[1] ? wd[15:8] : 8'd0, ws[0] ? wd[7:0] : 8'd0};  // nicht geschriebene Bytes = 0

    function [31:0] wm;
        input [31:0] old;
        input [31:0] nw;
        input [3:0]  st;
        begin
            wm = {st[3] ? nw[31:24] : old[31:24], st[2] ? nw[23:16] : old[23:16],
                  st[1] ? nw[15:8]  : old[15:8],  st[0] ? nw[7:0]   : old[7:0]};
        end
    endfunction

    assign xb_req   = (st_r == S_XBUS);
    assign xb_we    = op_we_r;
    assign xb_addr  = op_addr_r;
    assign xb_wdata = op_wdata_r;
    assign xb_wstrb = op_wstrb_r;

    // ------------------------------------------------------------------ TXMEM, USERTAB
    wire [31:0] txm_a_rdata;
    wire [4:0]  ut_a_rdata;

    hnap_txmem u_txmem (
        .clk     (clk),
        .a_en    (op_stb && is_txm),
        .a_we    (op_we_r ? op_wstrb_r : 4'd0),
        .a_addr  (op_addr_r[9:0]),
        .a_wdata (op_wdata_r),
        .a_rdata (txm_a_rdata),
        .b_en    (txm_en),
        .b_par   (txm_par),
        .b_slot  (txm_slot),
        .b_idx   (txm_idx),
        .b_valid (txm_valid),
        .b_byte  (txm_byte)
    );

    wire ut_in_range = (op_addr_r[9:4] == 6'd0);

    hnap_usertab u_usertab (
        .clk       (clk),
        .rst       (rst),
        .a_we      (op_stb && is_ut && op_we_r && op_wstrb_r[0] && ut_in_range),
        .a_addr    (op_addr_r[3:0]),
        .a_wdata   (op_wdata_r[3:0]),
        .a_rdata   (ut_a_rdata),
        .ctx_valid (ctx_valid),
        .q_user    (ut_user),
        .q_valid   (ut_valid),
        .q_mcs     (ut_mcs),
        .valid_vec (ut_valid_vec)
    );

    // ------------------------------------------------------------------ Register
    reg [31:0] r_scratch, r_ctrl, r_role, r_compat, r_rxsel, r_loop_delay, r_loop_cfo, r_loop_gain;
    reg [31:0] r_rate_shift, r_irq_enable, r_epoch_lo, r_rx_offset, r_ul_offset, r_timing_adv;
    reg [31:0] r_sched, r_ptt, r_sync_thr, r_ue_id, r_ue_rach, r_bs_syncinfo;
    reg [31:0] r_assign0_lo, r_assign0_hi, r_assign1_lo, r_assign1_hi, r_tx_desc0, r_tx_desc1;
    reg [31:0] r_ue_ulctrl, r_ring_ctrl, r_fec_job, r_trace_sel;
    reg [31:0] r_sched_snap;
    reg [15:0] r_t_abs_hi, r_epoch_hi;
    reg [31:0] cnt_r [0:15];                // [15] = Maximum von vit_qlevel
    reg [7:0]  cnt_late8_r;
    reg [1:0]  pending_r, open_r;
    reg        late_r;
    reg [39:0] lat_assign0_r, lat_assign1_r;
    reg [31:0] lat_desc0_r, lat_desc1_r;
    reg [26:0] lat_ulctrl_r;
    reg        fec_done_d_r;
    reg        ev_late_r;                   // late_commit-Ereignis (ein Takt)
    integer    k;

    wire [31:0] cnt_sel = cnt_r[ridx[3:0]];
    wire [31:0] cnt_vit = cnt_r[15];

    assign ctrl           = r_ctrl[11:0];
    assign role           = r_role[1:0];
    assign compat         = r_compat[8:0];
    assign rxsel          = r_rxsel[4:0];
    assign loop_delay     = r_loop_delay[11:0];
    assign loop_cfo       = r_loop_cfo;
    assign loop_gain      = r_loop_gain[15:0];
    assign rate_shift     = r_rate_shift[12:0];
    assign rx_offset_smp  = r_rx_offset[15:0];
    assign ul_offset_smp  = r_ul_offset[15:0];
    assign timing_advance = r_timing_adv[12:0];
    assign sched          = r_sched[28:0];
    assign ptt_cfg        = r_ptt[26:0];
    assign sync_thr       = r_sync_thr;
    assign ue_id          = r_ue_id[10:0];
    assign ue_rach        = r_ue_rach[16:0];
    assign bs_syncinfo    = r_bs_syncinfo[15:0];
    assign ring_ctrl      = r_ring_ctrl[4:0];
    assign fec_job        = r_fec_job[5:0];
    assign trace_sel      = r_trace_sel[7:0];
    assign tb_set_epoch   = {r_epoch_hi, r_epoch_lo};
    assign lat_assign0    = lat_assign0_r;
    assign lat_assign1    = lat_assign1_r;
    assign lat_desc0      = lat_desc0_r;
    assign lat_desc1      = lat_desc1_r;
    assign lat_ulctrl     = lat_ulctrl_r;
    assign commit_pending = pending_r;
    assign commit_open    = open_r;

    // ------------------------------------------------------------------ IRQ / ERR
    wire [10:0] irq_status;
    wire [7:0]  err_status;
    wire [7:0]  err_set = {err_in[7:2], rxq_ovf, ev_late_r};
    wire [10:0] irq_set = {ev_trig, ev_smp_tick, fec_done && !fec_done_d_r, |err_set, ev_late_r,
                           ev_sync_loss, ev_sync_gain, ev_rach, ue_dlctrl_stb,
                           (rxq_level != 13'd0), sf_tick};
    wire [10:0] irq_w1c = (reg_wr && ridx == A_IRQ_STATUS) ? wdz[10:0] : 11'd0;
    wire [7:0]  err_w1c = (reg_wr && ridx == A_ERR_STATUS) ? wdz[7:0]  : 8'd0;
    wire        err_irq_unused;
    wire        _unused_ok = &{1'b0, s_axi_awaddr[1:0], s_axi_araddr[1:0], sync_e[5:0], err_irq_unused,
                                   cnt_vit[31:8]};

    hnap_irq #(.W(11)) u_irq (
        .clk     (clk),
        .rst     (rst),
        .irq_src (irq_set),
        .w1c     (irq_w1c),
        .enable  (r_irq_enable[10:0]),
        .status  (irq_status),
        .irq_o   (irq_o)
    );

    hnap_irq #(.W(8)) u_err (
        .clk     (clk),
        .rst     (rst),
        .irq_src (err_set),
        .w1c     (err_w1c),
        .enable  (8'hFF),
        .status  (err_status),
        .irq_o   (err_irq_unused)
    );

    // ------------------------------------------------------------------ Lesemultiplexer
    wire [31:0] status_w = {8'd0, st_s1_tries, st_sync_state, 2'b00, (rxq_level == 13'd0), st_ptt,
                            st_timebase_lost, st_synced_once, st_synced, st_lclk_alive};
    wire [31:0] commit_status_w = {16'd0, cnt_late8_r, 2'b00, open_r, 1'b0, late_r, pending_r};
    wire        rxq_rd  = reg_rd && (ridx == A_RXQ_DATA) && (rxq_level != 13'd0);

    assign rxq_pop = rxq_rd;

    reg [31:0] reg_mux;
    always @* begin
        reg_mux = 32'd0;
        case (ridx)
            A_ID:             reg_mux = 32'h484E_4150;
            A_VERSION:        reg_mux = VERSION;
            A_FEATURES:       reg_mux = FEATURES;
            A_SCRATCH:        reg_mux = r_scratch;
            A_CTRL:           reg_mux = r_ctrl;
            A_ROLE:           reg_mux = r_role;
            A_STATUS:         reg_mux = status_w;
            A_COMPAT:         reg_mux = r_compat;
            A_RXSEL:          reg_mux = r_rxsel;
            A_LOOP_DELAY:     reg_mux = r_loop_delay;
            A_LOOP_CFO:       reg_mux = r_loop_cfo;
            A_LOOP_GAIN:      reg_mux = r_loop_gain;
            A_RATE_SHIFT:     reg_mux = r_rate_shift;
            A_IRQ_STATUS:     reg_mux = {21'd0, irq_status};
            A_IRQ_ENABLE:     reg_mux = r_irq_enable;
            A_ERR_STATUS:     reg_mux = {24'd0, err_status};
            A_SCHED_SNAP:     reg_mux = r_sched_snap;
            A_TB_TX:          reg_mux = tb_tx & M_TB;
            A_TB_RX:          reg_mux = tb_rx & M_TB;
            A_T_ABS_LO:       reg_mux = t_abs[31:0];
            A_T_ABS_HI:       reg_mux = {16'd0, r_t_abs_hi};
            A_EPOCH_LO:       reg_mux = r_epoch_lo;
            A_RX_OFFSET:      reg_mux = r_rx_offset;
            A_UL_OFFSET:      reg_mux = r_ul_offset;
            A_TIMING_ADV:     reg_mux = r_timing_adv;
            A_SCHED:          reg_mux = r_sched;
            A_PTT:            reg_mux = r_ptt;
            A_SYNC_THR:       reg_mux = r_sync_thr;
            A_UE_ID:          reg_mux = r_ue_id;
            A_UE_RACH:        reg_mux = r_ue_rach;
            A_BS_SYNCINFO:    reg_mux = r_bs_syncinfo;
            A_UE_SYNCINFO:    reg_mux = ue_syncinfo & M_UE_SYNCINFO;
            A_ASSIGN0_LO:     reg_mux = r_assign0_lo;
            A_ASSIGN0_HI:     reg_mux = r_assign0_hi;
            A_ASSIGN1_LO:     reg_mux = r_assign1_lo;
            A_ASSIGN1_HI:     reg_mux = r_assign1_hi;
            A_TX_DESC0:       reg_mux = r_tx_desc0;
            A_TX_DESC1:       reg_mux = r_tx_desc1;
            A_UE_ULCTRL:      reg_mux = r_ue_ulctrl;
            A_COMMIT_STATUS:  reg_mux = commit_status_w;
            A_UE_DLCTRL:      reg_mux = ue_dlctrl & M_UE_DLCTRL;
            A_UE_DLCTRL_RAW0: reg_mux = ue_dlctrl_raw0;
            A_UE_DLCTRL_RAW1: reg_mux = {16'd0, ue_dlctrl_raw1};
            A_RXQ_LEVEL:      reg_mux = {19'd0, rxq_level};
            A_RXQ_DATA:       reg_mux = (rxq_level != 13'd0) ? rxq_rdata : 32'd0;
            A_RING_CTRL:      reg_mux = r_ring_ctrl;
            A_RING_WPTR:      reg_mux = ring_wptr & M_RING_WPTR;
            A_FEC_JOB:        reg_mux = {fec_crc_ok, fec_done, 30'd0} | r_fec_job;
            A_TRACE_SEL:      reg_mux = r_trace_sel;
            A_SYNC_CFO:       reg_mux = sync_cfo;
            A_SYNC_RSSI_E:    reg_mux = sync_e[37:6];
            A_SYNC_T:         reg_mux = sync_t;
            A_LAT_LOOP:       reg_mux = lat_loop;
            A_STAT_LCLK_HZ:   reg_mux = stat_lclk_hz;
            A_STAT_STROBE:    reg_mux = {14'd0, stat_strobe};
            default: begin
                if (ridx[9:4] == 6'h04)
                    reg_mux = cnt_sel;
            end
        endcase
    end

    reg [31:0] reg_rdata_r;

    // ------------------------------------------------------------------ Sendeprotokoll (kombinatorisch)
    wire        commit_wr  = reg_wr && (ridx == A_COMMIT) && ws[0];
    wire [1:0]  commit_req = commit_wr ? wd[1:0] : 2'b00;
    wire [1:0]  lat_hit    = lat_stb ? {lat_par, !lat_par} : 2'b00;         // Latch-Punkt je Paritaet
    wire [1:0]  commit_ok  = commit_req & open_r & ~lat_hit;
    wire [1:0]  commit_bad = commit_req & ~(open_r & ~lat_hit);
    wire        lat_took   = lat_par ? pending_r[1] : pending_r[0];
    wire        lat_miss   = lat_stb && !lat_took && lat_need;
    wire        open_stb   = r_role[0] ? ue_dlctrl_stb : sf_tick;
    wire        open_par   = r_role[0] ? ue_dlctrl[24] : !tb_tx[16];
    wire        uc_match   = (r_ue_ulctrl[26] == lat_par) && (r_ue_ulctrl[25] == lat_ucslot);
    wire [1:0]  n_bad      = {1'b0, commit_bad[0]} + {1'b0, commit_bad[1]};
    wire [1:0]  n_afifo    = {1'b0, err_in[2]} + {1'b0, err_in[3]};

    // ------------------------------------------------------------------ Takt
    always @(posedge clk) begin
        if (rst) begin
            aw_have_r <= 1'b0;  w_have_r <= 1'b0;  ar_have_r <= 1'b0;
            aw_addr_r <= 16'd0; ar_addr_r <= 16'd0; w_data_r <= 32'd0; w_strb_r <= 4'd0;
            st_r <= S_IDLE; prio_rd_r <= 1'b0; op_we_r <= 1'b0; op_addr_r <= 16'd0;
            op_wdata_r <= 32'd0; op_wstrb_r <= 4'd0; xb_cnt_r <= 8'd0;
            s_axi_bresp <= 2'b00; s_axi_bvalid <= 1'b0;
            s_axi_rdata <= 32'd0; s_axi_rresp <= 2'b00; s_axi_rvalid <= 1'b0;
            reg_rdata_r <= 32'd0;

            r_scratch <= 32'd0; r_ctrl <= 32'd0; r_role <= 32'd0; r_compat <= 32'd0; r_rxsel <= 32'd0;
            r_loop_delay <= 32'd0; r_loop_cfo <= 32'd0; r_loop_gain <= 32'd0; r_rate_shift <= 32'd0;
            r_irq_enable <= 32'd0; r_epoch_lo <= 32'd0; r_epoch_hi <= 16'd0; r_rx_offset <= 32'd0;
            r_ul_offset <= 32'd0; r_timing_adv <= 32'd0; r_sched <= R_SCHED; r_ptt <= 32'd0;
            r_sync_thr <= R_SYNC_THR; r_ue_id <= 32'd0; r_ue_rach <= 32'd0; r_bs_syncinfo <= 32'd0;
            r_assign0_lo <= 32'd0; r_assign0_hi <= 32'd0; r_assign1_lo <= 32'd0; r_assign1_hi <= 32'd0;
            r_tx_desc0 <= 32'd0; r_tx_desc1 <= 32'd0; r_ue_ulctrl <= 32'd0; r_ring_ctrl <= 32'd0;
            r_fec_job <= 32'd0; r_trace_sel <= 32'd0; r_sched_snap <= 32'd0; r_t_abs_hi <= 16'd0;
            for (k = 0; k < 16; k = k + 1)
                cnt_r[k] <= 32'd0;
            cnt_late8_r <= 8'd0; pending_r <= 2'b00; open_r <= 2'b00; late_r <= 1'b0;
            lat_assign0_r <= 40'd0; lat_assign1_r <= 40'd0; lat_desc0_r <= 32'd0; lat_desc1_r <= 32'd0;
            lat_ulctrl_r <= 27'd0; fec_done_d_r <= 1'b0; ev_late_r <= 1'b0;
            tb_set_epoch_stb <= 1'b0; ctx_cmd_stb <= 1'b0; ctx_cmd <= 6'd0; fec_start <= 1'b0;
        end else begin
            // ---------------- AXI-Kanaele
            if (s_axi_awvalid && s_axi_awready) begin
                aw_have_r <= 1'b1;
                aw_addr_r <= s_axi_awaddr[17:2];
            end
            if (s_axi_wvalid && s_axi_wready) begin
                w_have_r <= 1'b1;
                w_data_r <= s_axi_wdata;
                w_strb_r <= s_axi_wstrb;
            end
            if (s_axi_arvalid && s_axi_arready) begin
                ar_have_r <= 1'b1;
                ar_addr_r <= s_axi_araddr[17:2];
            end
            if (s_axi_bvalid && s_axi_bready)
                s_axi_bvalid <= 1'b0;
            if (s_axi_rvalid && s_axi_rready)
                s_axi_rvalid <= 1'b0;

            // ---------------- Zugriffsautomat
            case (st_r)
                S_IDLE: begin
                    if (take_wr) begin
                        op_we_r    <= 1'b1;
                        op_addr_r  <= aw_addr_r;
                        op_wdata_r <= w_data_r;
                        op_wstrb_r <= w_strb_r;
                        aw_have_r  <= 1'b0;
                        w_have_r   <= 1'b0;
                        prio_rd_r  <= 1'b1;
                        st_r       <= S_EXEC;
                    end else if (take_rd) begin
                        op_we_r    <= 1'b0;
                        op_addr_r  <= ar_addr_r;
                        op_wstrb_r <= 4'd0;
                        ar_have_r  <= 1'b0;
                        prio_rd_r  <= 1'b0;
                        st_r       <= S_EXEC;
                    end
                end
                S_EXEC: begin
                    reg_rdata_r <= reg_mux;
                    xb_cnt_r    <= 8'd0;
                    st_r        <= is_xb ? S_XBUS : S_WAIT;
                end
                S_WAIT: begin
                    if (op_we_r) begin
                        s_axi_bresp  <= 2'b00;
                        s_axi_bvalid <= 1'b1;
                    end else begin
                        s_axi_rresp  <= 2'b00;
                        s_axi_rdata  <= is_reg ? reg_rdata_r :
                                        is_txm ? txm_a_rdata :
                                        ut_in_range ? {27'd0, ut_a_rdata} : 32'd0;
                        s_axi_rvalid <= 1'b1;
                    end
                    st_r <= S_RESP;
                end
                S_XBUS: begin
                    xb_cnt_r <= xb_cnt_r + 8'd1;
                    if (xb_ack || xb_cnt_r == XB_TIMEOUT) begin
                        if (op_we_r) begin
                            s_axi_bresp  <= xb_ack ? 2'b00 : 2'b10;
                            s_axi_bvalid <= 1'b1;
                        end else begin
                            s_axi_rresp  <= xb_ack ? 2'b00 : 2'b10;
                            s_axi_rdata  <= xb_ack ? xb_rdata : 32'd0;
                            s_axi_rvalid <= 1'b1;
                        end
                        st_r <= S_RESP;
                    end
                end
                S_RESP: begin
                    if ((s_axi_bvalid && s_axi_bready) || (s_axi_rvalid && s_axi_rready))
                        st_r <= S_IDLE;
                end
                default: st_r <= S_IDLE;
            endcase

            // ---------------- Hardware-Ereignisse (vor den Software-Schreibzugriffen)
            tb_set_epoch_stb <= 1'b0;
            ctx_cmd_stb      <= 1'b0;
            fec_start        <= 1'b0;
            fec_done_d_r     <= fec_done;
            ev_late_r        <= lat_miss || (commit_bad != 2'b00);

            if (sf_tick)
                r_sched_snap <= tb_tx & M_TB;
            if (reg_rd && ridx == A_T_ABS_LO)
                r_t_abs_hi <= t_abs[47:32];
            if (ue_ra_done)
                r_ue_rach[16] <= 1'b0;

            for (k = 0; k < 10; k = k + 1)
                if (cnt_inc[k])
                    cnt_r[k] <= cnt_r[k] + 32'd1;
            if (lat_miss)
                cnt_r[10] <= cnt_r[10] + 32'd1;
            cnt_r[11] <= cnt_r[11] + {30'd0, n_bad};
            if (rxq_ovf)
                cnt_r[12] <= cnt_r[12] + 32'd1;
            cnt_r[13] <= cnt_r[13] + {30'd0, n_afifo};
            if (err_in[4])
                cnt_r[14] <= cnt_r[14] + 32'd1;
            if (vit_qlevel > cnt_vit[7:0])
                cnt_r[15] <= {24'd0, vit_qlevel};

            // ---------------- Software-Schreibzugriffe (REG)
            if (reg_wr) begin
                case (ridx)
                    A_SCRATCH:     r_scratch     <= wm(r_scratch, wd, ws);
                    A_CTRL:        r_ctrl        <= wm(r_ctrl, wd, ws) & M_CTRL;
                    A_ROLE:        if (!r_ctrl[1]) r_role <= wm(r_role, wd, ws) & M_ROLE;
                    A_COMPAT:      r_compat      <= wm(r_compat, wd, ws) & M_COMPAT;
                    A_RXSEL:       r_rxsel       <= wm(r_rxsel, wd, ws) & M_RXSEL;
                    A_LOOP_DELAY:  r_loop_delay  <= wm(r_loop_delay, wd, ws) & M_LOOP_DELAY;
                    A_LOOP_CFO:    r_loop_cfo    <= wm(r_loop_cfo, wd, ws);
                    A_LOOP_GAIN:   r_loop_gain   <= wm(r_loop_gain, wd, ws) & M_LOOP_GAIN;
                    A_RATE_SHIFT:  r_rate_shift  <= wm(r_rate_shift, wd, ws) & M_RATE_SHIFT;
                    A_IRQ_ENABLE:  r_irq_enable  <= wm(r_irq_enable, wd, ws) & M_IRQ;
                    A_EPOCH_LO:    r_epoch_lo    <= wm(r_epoch_lo, wd, ws);
                    A_EPOCH_HI: begin
                        if (ws[0]) begin
                            r_epoch_hi       <= wdz[15:0];
                            tb_set_epoch_stb <= 1'b1;
                        end
                    end
                    A_RX_OFFSET:   r_rx_offset   <= wm(r_rx_offset, wd, ws) & M_S16;
                    A_UL_OFFSET:   r_ul_offset   <= wm(r_ul_offset, wd, ws) & M_S16;
                    A_TIMING_ADV:  r_timing_adv  <= wm(r_timing_adv, wd, ws) & M_TA;
                    A_SCHED:       r_sched       <= wm(r_sched, wd, ws) & M_SCHED;
                    A_PTT:         r_ptt         <= wm(r_ptt, wd, ws) & M_PTT;
                    A_SYNC_THR:    r_sync_thr    <= wm(r_sync_thr, wd, ws);
                    A_UE_ID:       r_ue_id       <= wm(r_ue_id, wd, ws) & M_UE_ID;
                    A_UE_RACH:     r_ue_rach     <= wm(r_ue_rach, wd, ws) & M_UE_RACH;
                    A_BS_SYNCINFO: r_bs_syncinfo <= wm(r_bs_syncinfo, wd, ws) & M_S16;
                    A_ASSIGN0_LO:  r_assign0_lo  <= wm(r_assign0_lo, wd, ws);
                    A_ASSIGN0_HI:  r_assign0_hi  <= wm(r_assign0_hi, wd, ws) & M_ASSIGN_HI;
                    A_ASSIGN1_LO:  r_assign1_lo  <= wm(r_assign1_lo, wd, ws);
                    A_ASSIGN1_HI:  r_assign1_hi  <= wm(r_assign1_hi, wd, ws) & M_ASSIGN_HI;
                    A_TX_DESC0:    r_tx_desc0    <= wm(r_tx_desc0, wd, ws) & M_TX_DESC;
                    A_TX_DESC1:    r_tx_desc1    <= wm(r_tx_desc1, wd, ws) & M_TX_DESC;
                    A_UE_ULCTRL:   r_ue_ulctrl   <= wm(r_ue_ulctrl, wd, ws) & M_UE_ULCTRL;
                    A_CTX_CMD: begin
                        if (ws[0]) begin
                            ctx_cmd     <= wd[5:0];
                            ctx_cmd_stb <= 1'b1;
                        end
                    end
                    A_RING_CTRL:   r_ring_ctrl   <= wm(r_ring_ctrl, wd, ws) & M_RING_CTRL;
                    A_FEC_JOB: begin
                        r_fec_job <= wm(r_fec_job, wd, ws) & M_FEC_JOB;
                        fec_start <= ws[2] && wd[16];
                    end
                    A_TRACE_SEL:   r_trace_sel   <= wm(r_trace_sel, wd, ws) & M_TRACE_SEL;
                    default: ;
                endcase
            end

            // ---------------- Sendeprotokoll (Hardware hat Vorrang vor Deskriptor-Schreiben)
            if (lat_stb) begin
                if (!lat_par) begin
                    for (k = 0; k < 4; k = k + 1)
                        if (lat_mask[k]) begin
                            lat_desc0_r[8*k +: 8] <= lat_took ? r_tx_desc0[8*k +: 8] : 8'd0;
                            r_tx_desc0[8*k + 7]   <= 1'b0;
                        end
                    if (lat_mask[4])
                        lat_assign0_r <= lat_took ? {r_assign0_hi[7:0], r_assign0_lo} : 40'd0;
                end else begin
                    for (k = 0; k < 4; k = k + 1)
                        if (lat_mask[k]) begin
                            lat_desc1_r[8*k +: 8] <= lat_took ? r_tx_desc1[8*k +: 8] : 8'd0;
                            r_tx_desc1[8*k + 7]   <= 1'b0;
                        end
                    if (lat_mask[4])
                        lat_assign1_r <= lat_took ? {r_assign1_hi[7:0], r_assign1_lo} : 40'd0;
                end
                if (lat_mask[5]) begin
                    lat_ulctrl_r <= (lat_took && uc_match && r_ue_ulctrl[24]) ? r_ue_ulctrl[26:0] : 27'd0;
                    if (uc_match)
                        r_ue_ulctrl[24] <= 1'b0;
                end
                if (lat_took)
                    late_r <= 1'b0;
                if (lat_last) begin
                    if (!lat_par) begin
                        pending_r[0] <= 1'b0;
                        open_r[0]    <= 1'b0;
                    end else begin
                        pending_r[1] <= 1'b0;
                        open_r[1]    <= 1'b0;
                    end
                end
            end
            if (lat_miss) begin
                late_r <= 1'b1;
                if (cnt_late8_r != 8'hFF)
                    cnt_late8_r <= cnt_late8_r + 8'd1;
            end
            if (open_stb) begin
                if (!open_par) begin
                    open_r[0]    <= 1'b1;
                    pending_r[0] <= 1'b0;
                end else begin
                    open_r[1]    <= 1'b1;
                    pending_r[1] <= 1'b0;
                end
            end
            if (commit_ok[0])
                pending_r[0] <= 1'b1;
            if (commit_ok[1])
                pending_r[1] <= 1'b1;
            if (commit_bad != 2'b00)
                late_r <= 1'b1;
            if (commit_bad[0]) begin
                r_tx_desc0[7] <= 1'b0; r_tx_desc0[15] <= 1'b0; r_tx_desc0[23] <= 1'b0; r_tx_desc0[31] <= 1'b0;
                if (!r_ue_ulctrl[26])
                    r_ue_ulctrl[24] <= 1'b0;
            end
            if (commit_bad[1]) begin
                r_tx_desc1[7] <= 1'b0; r_tx_desc1[15] <= 1'b0; r_tx_desc1[23] <= 1'b0; r_tx_desc1[31] <= 1'b0;
                if (r_ue_ulctrl[26])
                    r_ue_ulctrl[24] <= 1'b0;
            end
        end
    end
endmodule

`default_nettype wire
