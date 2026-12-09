// tb_ap31.v - Testbench AP-31: hnap_axil_regs (+ hnap_irq, hnap_txmem, hnap_usertab),
// hnap_rxq, hnap_rxq_pack ueber tb/common/axil_bfm.v
//
// NG-Stand (HNAP-NG Stufe A): Prüfling ist ng/rtl/ng_axil_regs.v (+ ng_usertab) nach ng/rtl/ng_regs.yaml:
// ue_id 12 bit, ut_stufe 4 bit, ng_cfg 10 bit (Ausgangsindex 39), USERTAB 6 bit. Parameter FEAT = FEATURES des
// Prüflings (Zusatzläufe Z3 in run_ap31.sh; +kurz=1 lässt die Abdeckungsprüfung des Hauptprogramms aus).
// Stand C1 (ng/fpga/c1_naht.md §2, §9): neue Eingänge ktx_dtheta (Eingangsindex 23), ktx_n (24) und cnt_ng (Pulsleitungen
// 25 … 30; die Pulsmaske ist jetzt 31 bit breit); neue Ausgänge ng_ue_id (Ausgangsindex 40), lat_sw0/1 (41, 42),
// lat_rxd0/1 je zwei Worte (43 … 46), ng_ktx_wdata (47) und die gezählten Pulse {ng_ktx_wr, ng_ktx_clr} (48).
// Stand C2 (ng/fpga/c2_naht.md §1 Nr. 6, §6): cnt_ng ist 8 bit breit (Pulsleitungen 25 … 32), neuer Puls ue_sr_done
// (Leitung 33); die Pulsmaske ist 34 bit breit (PULSE: d = Leitungen 31 … 0, x[1:0] = Leitungen 33, 32; RACE und CAL:
// Leitung in x[5:0]). Neue Eingänge ue_ton_st (Eingangsindex 25) und ng_harq_st (26); neue Ausgänge ue_ton
// (Ausgangsindex 49), ng_ton (50) und der gezählte Puls ng_harq_clr (51). RACE schreibt mit WSTRB = x[23:20].
// Stand C3 (ng/fpga/c3_naht.md §1 Nr. 8, §9; Arbeitspaket C3.5, gefahren in C3.12): neuer Pulseingang cnt_sy (Leitungen
// 34 … 38; die Pulsmaske ist 39 bit breit: PULSE d = Leitungen 31 … 0, x[6:0] = Leitungen 38 … 32), neue Eingänge
// sync_st (Eingangsindex 27) und sync_cfo_roh (28); neue Ausgänge ng_sync (Ausgangsindex 52) und der gezählte Puls
// ng_sync_neu (53); lat_sw0/1 (41, 42) sind 28 bit, ng_ue_id (40) 19 bit breit.
// Stand C4 (ng/fpga/c4_naht.md §1, §6, §7 Nr. 4; Paket C4.10): neue Pulsleitungen ue_sond_done (39), stell_done (40),
// cnt_c4 (41, 42; PULSE: x[10:0] = Leitungen 42 … 32); neue Eingänge ng_ta_ist (Eingangsindex 29), ng_pegel_ist (30) und
// c4_st (31) = {ktx_idx_akt[13:8], ktx_m[7:4], ue_sond_st[1], stell_wirksam[0]}; neue Ausgänge ng_ktx_cfg (54),
// ng_mittel (55, 56), lat_sond0/1 (57, 58), ng_ta_soll (59), ng_pegel_soll (60), ng_stell_ab (61), die gezählten
// Pulse {ng_stell_wr, ta_alt_wr} (62), ng_ktx_idx (63), {ng_ktx_hg_neu, ng_ktx_alle} (64); ue_ton (49) 11 bit,
// ng_ue_id (40) 25 bit.
//
// Die Testbench ist ein Interpreter: sie fuehrt das Programm <prog.hex> aus (erzeugt von
// ap31_model.py aus ng/rtl/ng_regs.yaml und den Referenzvektoren) und gibt jedes gelesene
// bzw. beobachtete Wort an hnap_tb_cmp, das gegen <exp.hex> (Soll-Werte des Modells)
// vergleicht. Die Testbench selbst kennt keine Soll-Werte.
//
// Programmwort (96 bit): {op[7:0], a[23:0], d[31:0], x[31:0]}
//   01 WR    a = Adresse, d = Daten, x[3:0] = WSTRB, x[5:4] = Modus, x[15:8] = Abstand,
//            x[16] = SLVERR erwartet
//   02 RD    a = Adresse -> Protokoll: RDATA; x[16] = SLVERR erwartet
//   03 SET   a = Eingangsindex, d = Wert[31:0], x = Wert[63:32]
//   04 PULSE d = Pulsmaske [31:0], x[10:0] = Pulsmaske [42:32] (alle Leitungen im selben Takt; C3: x[6:0]; C4: x[10:0])
//   05 WAIT  d = Takte
//   06 LOG   a = Ausgangsindex -> Protokoll
//   07 RACE  a = Adresse, d = Daten, x[5:0] = Pulsleitung, x[15:8] = k (s8): der Puls
//            liegt k Takte nach (k < 0: vor) dem Takt, in dem der Schreibzugriff im
//            Registerblock wirkt (aus CAL); x[23:20] = WSTRB des Schreibzugriffs (C2)
//   08 CAL   a = Adresse (IRQ_STATUS), d = W1C-Daten, x[5:0] = Pulsleitung: misst an irq_o,
//            in welchem Takt ein Schreibzugriff wirkt (Vorbedingung: Bit gesetzt, Maske offen)
//   09 TXB   a = {par, slot[1:0], idx[8:0]} -> Protokoll: Byte aus TXMEM Port B
//   0A PKT   a = Wortindex in <pkt.hex>: Kopffelder + Bytes -> hnap_rxq_pack -> hnap_rxq
//   0B XBCFG d = Antwortverzoegerung des Fensterbus-Modells (0xFFFFFFFF = nie)
//   0D RDWR  wie WR, gleichzeitig RD von Adresse x[31:14] -> Protokoll: RDATA
//   0E PKTRD wie PKT, gleichzeitig d Lesezugriffe auf RXQ_DATA (Adresse x[17:0]) -> Protokoll
//   FF END
`timescale 1ns/1ps
`default_nettype none

module tb_ap31;
    parameter PROG_DEPTH = 400000;
    parameter PKT_DEPTH  = 400000;
    parameter EXP_DEPTH  = 400000;
    parameter [31:0] FEAT = 32'd0;      // NG: Parameter FEATURES des Prüflings (ng_core setzt 0x3F bzw. 0x23)

    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

    integer cyc = 0;
    always @(posedge clk) cyc = cyc + 1;

    // ------------------------------------------------------------ AXI
    wire [17:0] awaddr, araddr;
    wire        awvalid, awready, wvalid, wready, bvalid, bready, arvalid, arready, rvalid, rready;
    wire [31:0] wdata, rdata;
    wire [3:0]  wstrb;
    wire [1:0]  bresp, rresp;

    axil_bfm #(.AW(18)) u_bfm (
        .clk(clk),
        .awaddr(awaddr), .awvalid(awvalid), .awready(awready),
        .wdata(wdata), .wstrb(wstrb), .wvalid(wvalid), .wready(wready),
        .bresp(bresp), .bvalid(bvalid), .bready(bready),
        .araddr(araddr), .arvalid(arvalid), .arready(arready),
        .rdata(rdata), .rresp(rresp), .rvalid(rvalid), .rready(rready)
    );

    // ------------------------------------------------------------ Stimulus-Speicher
    reg [95:0] prog [0:PROG_DEPTH-1];
    reg [31:0] pkt  [0:PKT_DEPTH-1];
    reg [8*1024-1:0] prog_file, pkt_file, info_file;

    reg [31:0] in_lo [0:31];
    reg [31:0] in_hi [0:31];
    reg [42:0] pulse = 43'd0;           // C1: [30:25] cnt_ng (war 25 bit); C2: [32:25] cnt_ng, [33] ue_sr_done; C3: [38:34] cnt_sy
                                        // C4: [39] ue_sond_done, [40] stell_done, [42:41] cnt_c4

    // ------------------------------------------------------------ DUT-Verdrahtung
    wire        irq_o;
    wire        xb_req, xb_we;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata;
    wire [3:0]  xb_wstrb;
    reg         xb_ack = 1'b0;
    reg  [31:0] xb_rdata = 32'd0;

    wire [12:0] rxq_level;
    wire [31:0] rxq_rdata;
    wire        rxq_pop, rxq_ovf;
    wire [31:0] rxq_n_drop;

    reg         txm_en = 1'b0;
    reg         txm_par = 1'b0;
    reg  [1:0]  txm_slot = 2'd0;
    reg  [8:0]  txm_idx = 9'd0;
    wire        txm_valid;
    wire [7:0]  txm_byte;

    wire        ut_valid;
    wire [3:0]  ut_stufe;               // NG: war ut_mcs[2:0]
    wire [15:0] ut_valid_vec;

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
    wire [11:0] ue_id;                  // NG: 12 bit
    wire [9:0]  ng_cfg;                 // NG: NG_CFG
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire [4:0]  ring_ctrl;
    wire [5:0]  fec_job;
    wire [7:0]  trace_sel;
    wire        tb_set_epoch_stb, ctx_cmd_stb, fec_start;
    wire [47:0] tb_set_epoch;
    wire [5:0]  ctx_cmd;
    wire [39:0] lat_assign0, lat_assign1;
    wire [31:0] lat_desc0, lat_desc1;
    wire [26:0] lat_ulctrl;
    wire [1:0]  commit_pending, commit_open;
    wire [24:0] ng_ue_id;               // C1; C3: 19 bit; C4: 25 bit
    wire        ng_ktx_wr, ng_ktx_clr;  // C1
    wire [31:0] ng_ktx_wdata;           // C1
    wire [27:0] lat_sw0, lat_sw1;       // C1; C3: 28 bit
    wire [63:0] lat_rxd0, lat_rxd1;     // C1
    wire [10:0] ue_ton;                 // C2; C4: 11 bit
    wire [23:0] ng_ton;                 // C2
    wire        ng_harq_clr;            // C2
    wire [11:0] ng_sync;                // C3
    wire        ng_sync_neu;            // C3
    wire [11:0] ng_ktx_cfg;             // C4
    wire [63:0] ng_mittel;
    wire [6:0]  lat_sond0, lat_sond1;
    wire [15:0] ng_ta_soll;
    wire [6:0]  ng_pegel_soll;
    wire [19:0] ng_stell_ab;
    wire [5:0]  ng_ktx_idx;
    wire        ng_stell_wr, ta_alt_wr, ng_ktx_hg_neu, ng_ktx_alle;

    ng_axil_regs #(.FEATURES(FEAT)) dut (       // NG: ng_axil_regs, VERSION = Vorgabe des Moduls
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(irq_o),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .rxq_level(rxq_level), .rxq_rdata(rxq_rdata), .rxq_pop(rxq_pop), .rxq_ovf(rxq_ovf),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        // C3 Stufe 3: ctx_valid, ut_* (USERTAB) entfallen
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(rxsel), .loop_delay(loop_delay),
        .loop_cfo(loop_cfo), .loop_gain(loop_gain), .rate_shift(rate_shift),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(sync_thr), .ue_rach(ue_rach),        // C3 Stufe 3: ohne ue_id
        .ring_ctrl(ring_ctrl), .trace_sel(trace_sel),                                   // C3 Stufe 3: ohne bs_syncinfo, fec_job
        .ng_cfg(ng_cfg), .ng_ue_id(ng_ue_id), .ue_ton(ue_ton), .ng_ton(ng_ton), .ng_sync(ng_sync),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),
        .ng_ktx_wr(ng_ktx_wr), .ng_ktx_wdata(ng_ktx_wdata), .ng_ktx_clr(ng_ktx_clr), .ng_harq_clr(ng_harq_clr),
        .ng_sync_neu(ng_sync_neu),
        .ng_ktx_cfg(ng_ktx_cfg), .ng_mittel(ng_mittel), .ng_ta_soll(ng_ta_soll), .ng_pegel_soll(ng_pegel_soll),   // C4
        .ng_stell_ab(ng_stell_ab), .ng_ktx_idx(ng_ktx_idx), .ng_stell_wr(ng_stell_wr), .ta_alt_wr(ta_alt_wr),
        .ng_ktx_hg_neu(ng_ktx_hg_neu), .ng_ktx_alle(ng_ktx_alle), .lat_sond0(lat_sond0), .lat_sond1(lat_sond1),
        .ue_sond_done(pulse[39]), .stell_done(pulse[40]), .cnt_c4(pulse[42:41]),
        .ng_ta_ist(in_lo[29][15:0]), .ng_pegel_ist(in_lo[30][6:0]), .stell_wirksam(in_lo[31][0]),
        .ue_sond_st(in_lo[31][1]), .ktx_m(in_lo[31][7:4]), .ktx_idx_akt(in_lo[31][13:8]),
        .sf_tick(pulse[0]),
        .lat_stb(pulse[1]), .lat_par(in_lo[20][6]), .lat_mask(in_lo[20][5:0]),   // C3 Stufe 3: ohne lat_ucslot
        .lat_last(in_lo[20][8]), .lat_need(in_lo[20][9]),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),                                   // C3 Stufe 3: ohne lat_assign0/1
        .lat_sw0(lat_sw0), .lat_sw1(lat_sw1), .lat_rxd0(lat_rxd0), .lat_rxd1(lat_rxd1),
        .commit_pending(commit_pending), .commit_open(commit_open),
        .ue_ra_done(pulse[3]), .ue_sr_done(pulse[33]),
        .st_lclk_alive(in_lo[0][0]), .st_synced(in_lo[0][1]), .st_synced_once(in_lo[0][2]),
        .st_timebase_lost(in_lo[0][3]), .st_ptt(in_lo[0][4]),
        .st_sync_state(in_lo[1][7:0]), .st_s1_tries(in_lo[2][7:0]),
        .tb_tx(in_lo[3]), .tb_rx(in_lo[4]), .t_abs({in_hi[5][15:0], in_lo[5]}),
        .ue_dlctrl(in_lo[7]), .ue_dlctrl_stb(pulse[2]),                                 // C3 Stufe 3: ohne ue_syncinfo
        .ring_wptr(in_lo[10]),                                                          // C3 Stufe 3: ohne raw0/1, fec_*
        .sync_cfo(in_lo[12]), .sync_e({in_hi[13][5:0], in_lo[13]}), .sync_t(in_lo[14]),
        .lat_loop(in_lo[15]), .stat_lclk_hz(in_lo[16]), .stat_strobe(in_lo[17][17:0]),
        .ktx_dtheta(in_lo[23]), .ktx_n(in_lo[24][3:0]),
        .ue_ton_st(in_lo[25][13:0]), .ng_harq_st(in_lo[26][23:0]),
        .sync_st(in_lo[27][26:0]), .sync_cfo_roh(in_lo[28]),
        .ev_rach(pulse[4]), .ev_sync_gain(pulse[5]), .ev_sync_loss(pulse[6]), .ev_smp_tick(pulse[7]),
        .ev_trig(pulse[8]), .err_in(pulse[14:9]), .cnt_inc(pulse[24:15]), .cnt_ng(pulse[32:25]),
        .cnt_sy(pulse[38:34])                                                           // C3 Stufe 3: ohne vit_qlevel
    );
    // C3 Stufe 3: Ausgänge der entfallenen Register und Kanäle liegen auf 0 (Modell: OUT_RW None, Indizes 22 … 27, 30, 33, 34)
    assign ut_valid = 1'b0;
    assign ut_stufe = 4'd0;
    assign ut_valid_vec = 16'd0;
    assign ue_id = 12'd0;
    assign bs_syncinfo = 16'd0;
    assign fec_job = 6'd0;
    assign ctx_cmd_stb = 1'b0;
    assign fec_start = 1'b0;
    assign ctx_cmd = 6'd0;
    assign lat_assign0 = 40'd0;
    assign lat_assign1 = 40'd0;
    assign lat_ulctrl = 27'd0;

    // ------------------------------------------------------------ RXQ + Packer
    reg         hdr_valid = 1'b0;
    wire        hdr_ready;
    reg  [3:0]  h_type = 4'd0, h_userid = 4'd0;
    reg  [2:0]  h_mcs = 3'd0, h_sf = 3'd0, h_kind = 3'd0;
    reg         h_crc_ok = 1'b0, h_parity = 1'b0;
    reg  [11:0] h_len = 12'd0;
    reg  [15:0] h_frame = 16'd0, h_timing = 16'd0;
    reg  [1:0]  h_slot = 2'd0;
    reg  [6:0]  h_flags = 7'd0;
    reg  [31:0] h_cfo = 32'd0, h_rssi_reg = 32'd0;      // Registerwert SYNC_RSSI_E; [31:16] geht an den Packer
    wire [15:0] h_rssi_hi = h_rssi_reg[31:16];
    reg         b_valid = 1'b0;
    wire        b_ready;
    reg  [7:0]  b_data = 8'd0;
    wire        pk_valid, pk_ready, pk_last;
    wire [31:0] pk_data;

    hnap_rxq_pack u_pack (
        .clk(clk), .rst(rst),
        .hdr_valid(hdr_valid), .hdr_ready(hdr_ready),
        .h_type(h_type), .h_userid(h_userid), .h_mcs(h_mcs), .h_crc_ok(h_crc_ok), .h_len(h_len),
        .h_frame(h_frame), .h_sf(h_sf), .h_slot(h_slot), .h_kind(h_kind), .h_parity(h_parity),
        .h_flags(h_flags), .h_cfo(h_cfo), .h_timing(h_timing), .h_rssi_e_hi(h_rssi_hi),
        .b_valid(b_valid), .b_ready(b_ready), .b_data(b_data),
        .wr_valid(pk_valid), .wr_ready(pk_ready), .wr_data(pk_data), .wr_last(pk_last)
    );

    hnap_rxq u_rxq (
        .clk(clk), .rst(rst),
        .wr_valid(pk_valid), .wr_ready(pk_ready), .wr_data(pk_data), .wr_last(pk_last),
        .level(rxq_level), .rd_data(rxq_rdata), .rd_pop(rxq_pop),
        .ovf(rxq_ovf), .n_drop(rxq_n_drop)
    );

    // ------------------------------------------------------------ Fensterbus-Modell
    reg [31:0] xmem [0:255];
    reg [31:0] xb_delay = 32'd0;
    reg [31:0] xb_wait  = 32'd0;
    reg [31:0] xb_last  = 32'd0;
    integer    n_xb_rd  = 0;
    integer    n_xb_wr  = 0;
    integer    xi;
    initial for (xi = 0; xi < 256; xi = xi + 1) xmem[xi] = 32'd0;

    always @(posedge clk) begin
        xb_ack <= 1'b0;
        if (xb_req && !xb_ack) begin
            if (xb_delay != 32'hFFFF_FFFF && xb_wait >= xb_delay) begin
                xb_ack   <= 1'b1;
                xb_rdata <= xmem[xb_addr[7:0]];
                xb_last  <= {15'd0, xb_we, xb_addr};
                xb_wait  <= 32'd0;
                if (xb_we) begin
                    n_xb_wr = n_xb_wr + 1;
                    if (xb_wstrb[0]) xmem[xb_addr[7:0]][7:0]   <= xb_wdata[7:0];
                    if (xb_wstrb[1]) xmem[xb_addr[7:0]][15:8]  <= xb_wdata[15:8];
                    if (xb_wstrb[2]) xmem[xb_addr[7:0]][23:16] <= xb_wdata[23:16];
                    if (xb_wstrb[3]) xmem[xb_addr[7:0]][31:24] <= xb_wdata[31:24];
                end else begin
                    n_xb_rd = n_xb_rd + 1;
                end
            end else begin
                xb_wait <= xb_wait + 32'd1;
            end
        end else begin
            xb_wait <= 32'd0;
        end
    end

    // ------------------------------------------------------------ Puls-Beobachter
    integer n_epoch = 0, n_ctx = 0, n_fec = 0;
    integer n_ktx_wr = 0, n_ktx_clr = 0;    // C1
    integer n_harq_clr = 0;                 // C2
    integer n_sync_neu = 0;                 // C3
    integer n_stell_wr = 0, n_ta_alt_wr = 0, n_hg_neu = 0, n_alle = 0;     // C4
    always @(posedge clk) begin
        if (tb_set_epoch_stb) n_epoch = n_epoch + 1;
        if (ctx_cmd_stb)      n_ctx   = n_ctx + 1;
        if (fec_start)        n_fec   = n_fec + 1;
        if (ng_ktx_wr)        n_ktx_wr  = n_ktx_wr + 1;
        if (ng_ktx_clr)       n_ktx_clr = n_ktx_clr + 1;
        if (ng_harq_clr)      n_harq_clr = n_harq_clr + 1;
        if (ng_sync_neu)      n_sync_neu = n_sync_neu + 1;
        if (ng_stell_wr)      n_stell_wr = n_stell_wr + 1;      // C4
        if (ta_alt_wr)        n_ta_alt_wr = n_ta_alt_wr + 1;
        if (ng_ktx_hg_neu)    n_hg_neu = n_hg_neu + 1;
        if (ng_ktx_alle)      n_alle = n_alle + 1;
    end

    // Abdeckung (nur Bericht/Abdeckungspruefung, keine Soll-Werte): Takte, in denen Loeschen
    // und Hardware-Setzen bzw. COMMIT und Latch-Punkt wirklich zusammenfallen
    integer n_same_irq = 0, n_same_err = 0, n_same_commit = 0, n_rxq_stall = 0, n_rxq_abort_last = 0;
    always @(posedge clk) begin
        if (pk_valid && !pk_ready)                n_rxq_stall = n_rxq_stall + 1;
        if (u_rxq.abort && pk_last)               n_rxq_abort_last = n_rxq_abort_last + 1;
        if (|(dut.u_irq.w1c & dut.u_irq.irq_src)) n_same_irq = n_same_irq + 1;
        if (|(dut.u_err.w1c & dut.u_err.irq_src)) n_same_err = n_same_err + 1;
        if (dut.commit_wr && dut.lat_stb)         n_same_commit = n_same_commit + 1;
    end

    // ------------------------------------------------------------ Vergleich
    reg         log_valid = 1'b0;
    reg  [31:0] log_data  = 32'd0;
    reg         log_done  = 1'b0;
    wire        cmp_finished;
    wire [31:0] n_cmp, n_err;
    wire        _unused_tb = &{1'b0, h_rssi_reg[15:0], n_cmp, n_err};

    hnap_tb_cmp #(.NAME("log"), .WIDTH(32), .DEPTH(EXP_DEPTH), .SIGNED(0), .MAX_PRINT(20)) u_cmp (
        .clk(clk), .rst(rst), .valid(log_valid), .data(log_data), .done(log_done),
        .finished(cmp_finished), .n_cmp(n_cmp), .n_err(n_err)
    );

    integer act_fd = 0;                 // +act=<datei>: alle Ist-Worte (fuer den Bericht je Abschnitt)
    reg [8*1024-1:0] act_file;

    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task log;
        input [31:0] v;
        begin
            log_data  = v;
            log_valid = 1'b1;
            if (act_fd != 0)
                $fwrite(act_fd, "%08x\n", v);
            tick;
            log_valid = 1'b0;
        end
    endtask

    function [31:0] out_sel;
        input [7:0] idx;
        begin
            case (idx)
                8'd0:  out_sel = {20'd0, ctrl};
                8'd1:  out_sel = {30'd0, role};
                8'd2:  out_sel = {23'd0, compat};
                8'd3:  out_sel = {27'd0, rxsel};
                8'd4:  out_sel = {20'd0, loop_delay};
                8'd5:  out_sel = loop_cfo;
                8'd6:  out_sel = {16'd0, loop_gain};
                8'd7:  out_sel = {19'd0, rate_shift};
                8'd8:  out_sel = {16'd0, rx_offset_smp};
                8'd9:  out_sel = {16'd0, ul_offset_smp};
                8'd10: out_sel = {19'd0, timing_advance};
                8'd11: out_sel = {3'd0, sched};
                8'd12: out_sel = {5'd0, ptt_cfg};
                8'd13: out_sel = sync_thr;
                8'd14: out_sel = {20'd0, ue_id};
                8'd15: out_sel = {15'd0, ue_rach};
                8'd16: out_sel = {16'd0, bs_syncinfo};
                8'd17: out_sel = {27'd0, ring_ctrl};
                8'd18: out_sel = {26'd0, fec_job};
                8'd19: out_sel = {24'd0, trace_sel};
                8'd20: out_sel = tb_set_epoch[31:0];
                8'd21: out_sel = {n_epoch[15:0], tb_set_epoch[47:32]};
                8'd22: out_sel = {n_ctx[15:0], 10'd0, ctx_cmd};
                8'd23: out_sel = n_fec;
                8'd24: out_sel = lat_assign0[31:0];
                8'd25: out_sel = {24'd0, lat_assign0[39:32]};
                8'd26: out_sel = lat_assign1[31:0];
                8'd27: out_sel = {24'd0, lat_assign1[39:32]};
                8'd28: out_sel = lat_desc0;
                8'd29: out_sel = lat_desc1;
                8'd30: out_sel = {5'd0, lat_ulctrl};
                8'd31: out_sel = {28'd0, commit_open, commit_pending};
                8'd32: out_sel = {31'd0, irq_o};
                8'd33: out_sel = {27'd0, ut_valid, ut_stufe};
                8'd34: out_sel = {16'd0, ut_valid_vec};
                8'd35: out_sel = {n_xb_wr[15:0], n_xb_rd[15:0]};
                8'd36: out_sel = rxq_n_drop;
                8'd37: out_sel = xb_last;
                8'd38: out_sel = {19'd0, rxq_level};
                8'd39: out_sel = {22'd0, ng_cfg};
                8'd40: out_sel = {7'd0, ng_ue_id};                          // C1; C3: 19 bit; C4: 25 bit
                8'd41: out_sel = {4'd0, lat_sw0};                           // C3: 28 bit
                8'd42: out_sel = {4'd0, lat_sw1};
                8'd43: out_sel = lat_rxd0[31:0];
                8'd44: out_sel = lat_rxd0[63:32];
                8'd45: out_sel = lat_rxd1[31:0];
                8'd46: out_sel = lat_rxd1[63:32];
                8'd47: out_sel = ng_ktx_wdata;
                8'd48: out_sel = {n_ktx_wr[15:0], n_ktx_clr[15:0]};
                8'd49: out_sel = {21'd0, ue_ton};                           // C2; C4: 11 bit
                8'd50: out_sel = {8'd0, ng_ton};
                8'd51: out_sel = {16'd0, n_harq_clr[15:0]};
                8'd52: out_sel = {20'd0, ng_sync};                          // C3
                8'd53: out_sel = {16'd0, n_sync_neu[15:0]};
                8'd54: out_sel = {20'd0, ng_ktx_cfg};                       // C4
                8'd55: out_sel = ng_mittel[31:0];
                8'd56: out_sel = ng_mittel[63:32];
                8'd57: out_sel = {25'd0, lat_sond0};
                8'd58: out_sel = {25'd0, lat_sond1};
                8'd59: out_sel = {16'd0, ng_ta_soll};
                8'd60: out_sel = {25'd0, ng_pegel_soll};
                8'd61: out_sel = {12'd0, ng_stell_ab};
                8'd62: out_sel = {n_stell_wr[15:0], n_ta_alt_wr[15:0]};
                8'd63: out_sel = {26'd0, ng_ktx_idx};
                8'd64: out_sel = {n_hg_neu[15:0], n_alle[15:0]};
                default: out_sel = 32'hDEAD_BEEF;
            endcase
        end
    endfunction

    // ------------------------------------------------------------ Interpreter
    integer        pc;
    reg [95:0]     w;
    reg [7:0]      op;
    reg [23:0]     a;
    reg [31:0]     d, x;
    reg [31:0]     rd;
    reg [31:0]     rd2;
    reg [1:0]      resp;
    reg [1:0]      resp2;
    integer        cal_xo;
    reg            cal_ok;
    integer        t0, e0, c_fall, c_rise, s, dw, dp, kk, n, i, fd;
    integer        n_wr, n_rd, n_race, n_pkt, n_txb;

    task send_pkt;
        input integer p;
        integer j;
        integer len;
        begin
            h_type     = pkt[p + 0][3:0];
            h_userid   = pkt[p + 1][3:0];
            h_mcs      = pkt[p + 2][2:0];
            h_crc_ok   = pkt[p + 3][0];
            h_len      = pkt[p + 4][11:0];
            h_frame    = pkt[p + 5][15:0];
            h_sf       = pkt[p + 6][2:0];
            h_slot     = pkt[p + 7][1:0];
            h_kind     = pkt[p + 8][2:0];
            h_parity   = pkt[p + 9][0];
            h_flags    = pkt[p + 10][6:0];
            h_cfo      = pkt[p + 11];
            h_timing   = pkt[p + 12][15:0];
            h_rssi_reg = pkt[p + 13];
            len        = pkt[p + 4];
            hdr_valid  = 1'b1;
            j = 0;
            while (j == 0) begin
                @(posedge clk);
                if (hdr_ready)
                    j = 1;
                #1;
            end
            hdr_valid  = 1'b0;
            j = 0;
            while (j < len) begin
                b_data  = pkt[p + 14 + j][7:0];
                b_valid = 1'b1;
                @(posedge clk);
                if (b_ready)
                    j = j + 1;
                #1;
            end
            b_valid = 1'b0;
            while (!hdr_ready) tick;
        end
    endtask

    initial begin
        if (!$value$plusargs("prog=%s", prog_file)) $fatal(1, "tb_ap31: +prog= fehlt");
        if (!$value$plusargs("pkt=%s", pkt_file))   $fatal(1, "tb_ap31: +pkt= fehlt");
        if (!$value$plusargs("info=%s", info_file)) $fatal(1, "tb_ap31: +info= fehlt");
        if ($value$plusargs("act=%s", act_file)) begin
            act_fd = $fopen(act_file, "w");
            if (act_fd == 0) $fatal(1, "tb_ap31: +act= nicht schreibbar");
        end
        $readmemh(prog_file, prog);
        $readmemh(pkt_file, pkt);
        for (i = 0; i < 32; i = i + 1) begin
            in_lo[i] = 32'd0;
            in_hi[i] = 32'd0;
        end
        cal_xo = 0; cal_ok = 1'b0;
        n_wr = 0; n_rd = 0; n_race = 0; n_pkt = 0; n_txb = 0;
        repeat (8) tick;
        rst = 1'b0;
        repeat (4) tick;
        pc = 0;
        op = 8'h00;
        while (op != 8'hFF) begin
            w  = prog[pc];
            if ((^w) === 1'bx)
                $fatal(1, "tb_ap31: Programm endet ohne END (pc=%0d)", pc);
            op = w[95:88];
            a  = w[87:64];
            d  = w[63:32];
            x  = w[31:0];
            case (op)
                8'h01: begin
                    u_bfm.write(a[17:0], d, x[3:0], x[5:4], {24'd0, x[15:8]}, resp);
                    if (resp !== (x[16] ? 2'b10 : 2'b00))
                        $fatal(1, "tb_ap31: BRESP=%b bei Adresse %h (pc=%0d)", resp, a, pc);
                    n_wr = n_wr + 1;
                end
                8'h02: begin
                    u_bfm.read(a[17:0], rd, resp);
                    if (resp !== (x[16] ? 2'b10 : 2'b00))
                        $fatal(1, "tb_ap31: RRESP=%b bei Adresse %h (pc=%0d)", resp, a, pc);
                    log(rd);
                    n_rd = n_rd + 1;
                end
                8'h03: begin
                    in_lo[a[4:0]] = d;
                    in_hi[a[4:0]] = x;
                    if (a[4:0] == 5'd22) begin
                        u_bfm.b_delay = {24'd0, d[7:0]};
                        u_bfm.r_delay = {24'd0, d[15:8]};
                    end
                    tick;
                end
                8'h04: begin
                    pulse = {x[10:0], d};               // C2: 34 Leitungen; C3: 39 Leitungen; C4: 43 Leitungen
                    tick;
                    pulse = 43'd0;
                    tick;
                end
                8'h05: repeat (d) tick;
                8'h06: log(out_sel(a[7:0]));
                8'h07: begin
                    if (!cal_ok)
                        $fatal(1, "tb_ap31: RACE ohne CAL (pc=%0d)", pc);
                    kk = {{24{x[15]}}, x[15:8]};
                    s  = cal_xo + kk;
                    if (s >= 0) begin dw = 0;  dp = s; end
                    else        begin dw = -s; dp = 0; end
                    fork
                        begin
                            repeat (dw) tick;
                            u_bfm.write(a[17:0], d, x[23:20], 2'd0, 0, resp);   // C2: WSTRB aus x[23:20] (war 4'hF)
                        end
                        begin
                            repeat (dp) tick;
                            pulse = 43'd1 << x[5:0];
                            tick;
                            pulse = 43'd0;
                        end
                    join
                    if (resp !== 2'b00)
                        $fatal(1, "tb_ap31: BRESP=%b bei RACE (pc=%0d)", resp, pc);
                    repeat (3) tick;
                    n_race = n_race + 1;
                end
                8'h08: begin
                    if (irq_o !== 1'b1)
                        $fatal(1, "tb_ap31: CAL ohne gesetztes irq_o (pc=%0d)", pc);
                    t0 = cyc;
                    c_fall = -1;
                    fork
                        u_bfm.write(a[17:0], d, 4'hF, 2'd0, 0, resp);
                        begin
                            n = 0;
                            while (c_fall < 0) begin
                                tick;
                                if (irq_o === 1'b0) c_fall = cyc;
                                n = n + 1;
                                if (n > 200) $fatal(1, "tb_ap31: CAL - irq_o faellt nicht");
                            end
                        end
                    join
                    repeat (4) tick;
                    e0 = cyc;
                    pulse = 43'd1 << x[5:0];
                    tick;
                    pulse = 43'd0;
                    c_rise = -1;
                    n = 0;
                    while (c_rise < 0) begin
                        if (irq_o === 1'b1) c_rise = cyc;
                        else tick;
                        n = n + 1;
                        if (n > 200) $fatal(1, "tb_ap31: CAL - irq_o steigt nicht");
                    end
                    cal_xo = (c_fall - t0) - (c_rise - e0);
                    cal_ok = 1'b1;
                    repeat (3) tick;
                end
                8'h09: begin
                    txm_par  = a[11];
                    txm_slot = a[10:9];
                    txm_idx  = a[8:0];
                    txm_en   = 1'b1;
                    tick;
                    txm_en   = 1'b0;
                    if (txm_valid !== 1'b1)
                        $fatal(1, "tb_ap31: txm_valid fehlt einen Takt nach txm_en (pc=%0d)", pc);
                    log({24'd0, txm_byte});
                    n_txb = n_txb + 1;
                end
                8'h0A: begin
                    send_pkt({8'd0, a});
                    n_pkt = n_pkt + 1;
                end
                8'h0B: begin
                    xb_delay = d;
                    tick;
                end
                8'h0D: begin
                    fork
                        u_bfm.write(a[17:0], d, x[3:0], x[5:4], {28'd0, x[11:8]}, resp);
                        u_bfm.read(x[31:14], rd2, resp2);
                    join
                    if (resp !== 2'b00 || resp2 !== 2'b00)
                        $fatal(1, "tb_ap31: Antwort != OKAY bei RDWR (pc=%0d)", pc);
                    log(rd2);
                    n_wr = n_wr + 1;
                    n_rd = n_rd + 1;
                end
                8'h0E: begin
                    fork
                        send_pkt({8'd0, a});
                        begin
                            for (n = 0; n < d; n = n + 1) begin
                                u_bfm.read(x[17:0], rd2, resp2);
                                if (resp2 !== 2'b00)
                                    $fatal(1, "tb_ap31: RRESP != OKAY bei PKTRD (pc=%0d)", pc);
                                log(rd2);
                                n_rd = n_rd + 1;
                            end
                        end
                    join
                    n_pkt = n_pkt + 1;
                end
                8'hFF: ;
                default: $fatal(1, "tb_ap31: unbekannter Befehl %h (pc=%0d)", op, pc);
            endcase
            pc = pc + 1;
        end
        // Abschluss
        fd = $fopen(info_file, "w");
        if (fd == 0) $fatal(1, "tb_ap31: Infodatei nicht schreibbar");
        $fwrite(fd, "cal_xo=%0d\nn_same_irq=%0d\nn_same_err=%0d\nn_same_commit=%0d\n",
                cal_xo, n_same_irq, n_same_err, n_same_commit);
        $fwrite(fd, "n_rxq_stall=%0d\nn_rxq_abort_last=%0d\n", n_rxq_stall, n_rxq_abort_last);
        $fwrite(fd, "n_wr=%0d\nn_rd=%0d\nn_race=%0d\nn_pkt=%0d\nn_txb=%0d\nn_ops=%0d\ncycles=%0d\n",
                n_wr, n_rd, n_race, n_pkt, n_txb, pc, cyc);
        $fclose(fd);
        if (!$test$plusargs("kurz") && (n_same_irq == 0 || n_same_err == 0 || n_same_commit == 0))
            $fatal(1, "tb_ap31: Abdeckung fehlt (gleicher Takt: irq=%0d err=%0d commit=%0d)",
                   n_same_irq, n_same_err, n_same_commit);
        if (act_fd != 0) $fclose(act_fd);
        log_done = 1'b1;
        tick;
        log_done = 1'b0;
        tick;
        if (!cmp_finished)
            $fatal(1, "tb_ap31: Vergleich nicht abgeschlossen");
        $finish;
    end

    // Watchdog
    always @(posedge clk) begin
        if (cyc > 40000000)
            $fatal(1, "tb_ap31: Watchdog");
    end
endmodule

`default_nettype wire
