// tb_ap13_axi.v - Testbench AP-13, "Schreiben/Ruecklesen" durch die AXI4-Lite-Naht:
// axil_bfm -> hnap_axil_regs (AP-31, nur gelesen) -> Fensterbus -> hnap_symtab.
// Die Fensterdekodierung (xb_addr[15:10] == 1, ARCH §8.1: SYMTAB bei 0x01000) steht hier in
// der Testbench; im Entwurf gehoert sie in hnap_top (AP-40).
//
// Ablauf: 256 Worte ab 0x01000 lesen (= Vorgabe), Muster P schreiben, 256 Worte lesen
// (= P & 0xfff), Wort 256 des Fensters (0x01400) lesen (= 0). Jede Antwort muss OKAY sein.
// Plusargs: +pat= +axi_exp= (+axi_rpt=)
`timescale 1ns/1ps
`default_nettype none

module tb_ap13_axi;
    reg clk = 1'b0;
    reg rst = 1'b1;
    always #5 clk = ~clk;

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

    wire        xb_req, xb_we;
    wire [15:0] xb_addr;
    wire [31:0] xb_wdata;
    wire [3:0]  xb_wstrb;
    wire        xb_ack;
    wire [31:0] xb_rdata;

    // Ausgaenge von hnap_axil_regs, die hier niemand braucht
    wire        irq_o, rxq_pop, txm_valid, ut_valid, tb_set_epoch_stb, ctx_cmd_stb, fec_start;
    wire [7:0]  txm_byte;
    wire [2:0]  ut_mcs;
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
    wire [10:0] ue_id;
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire [4:0]  ring_ctrl;
    wire [5:0]  fec_job;
    wire [7:0]  trace_sel;
    wire [47:0] tb_set_epoch;
    wire [5:0]  ctx_cmd;
    wire [39:0] lat_assign0, lat_assign1;
    wire [31:0] lat_desc0, lat_desc1;
    wire [26:0] lat_ulctrl;
    wire [1:0]  commit_pending, commit_open;

    hnap_axil_regs u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(irq_o),
        .xb_req(xb_req), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata),
        .rxq_level(13'd0), .rxq_rdata(32'd0), .rxq_pop(rxq_pop), .rxq_ovf(1'b0),
        .txm_en(1'b0), .txm_par(1'b0), .txm_slot(2'd0), .txm_idx(9'd0),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctx_valid(16'd0), .ut_user(4'd0),
        .ut_valid(ut_valid), .ut_mcs(ut_mcs), .ut_valid_vec(ut_valid_vec),
        .ctrl(ctrl), .role(role), .compat(compat), .rxsel(rxsel), .loop_delay(loop_delay),
        .loop_cfo(loop_cfo), .loop_gain(loop_gain), .rate_shift(rate_shift),
        .rx_offset_smp(rx_offset_smp), .ul_offset_smp(ul_offset_smp), .timing_advance(timing_advance),
        .sched(sched), .ptt_cfg(ptt_cfg), .sync_thr(sync_thr), .ue_id(ue_id), .ue_rach(ue_rach),
        .bs_syncinfo(bs_syncinfo), .ring_ctrl(ring_ctrl), .fec_job(fec_job), .trace_sel(trace_sel),
        .tb_set_epoch_stb(tb_set_epoch_stb), .tb_set_epoch(tb_set_epoch),
        .ctx_cmd_stb(ctx_cmd_stb), .ctx_cmd(ctx_cmd), .fec_start(fec_start),
        .sf_tick(1'b0),
        .lat_stb(1'b0), .lat_par(1'b0), .lat_mask(6'd0), .lat_ucslot(1'b0),
        .lat_last(1'b0), .lat_need(1'b0),
        .lat_assign0(lat_assign0), .lat_assign1(lat_assign1), .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .commit_open(commit_open),
        .ue_ra_done(1'b0),
        .st_lclk_alive(1'b0), .st_synced(1'b0), .st_synced_once(1'b0),
        .st_timebase_lost(1'b0), .st_ptt(1'b0),
        .st_sync_state(8'd0), .st_s1_tries(8'd0),
        .tb_tx(32'd0), .tb_rx(32'd0), .t_abs(48'd0),
        .ue_syncinfo(32'd0), .ue_dlctrl(32'd0), .ue_dlctrl_stb(1'b0),
        .ue_dlctrl_raw0(32'd0), .ue_dlctrl_raw1(16'd0), .ring_wptr(32'd0),
        .fec_done(1'b0), .fec_crc_ok(1'b0),
        .sync_cfo(32'd0), .sync_e(38'd0), .sync_t(32'd0),
        .lat_loop(32'd0), .stat_lclk_hz(32'd0), .stat_strobe(18'd0),
        .ev_rach(1'b0), .ev_sync_gain(1'b0), .ev_sync_loss(1'b0), .ev_smp_tick(1'b0),
        .ev_trig(1'b0), .err_in(6'd0), .cnt_inc(10'd0), .vit_qlevel(8'd0)
    );

    wire        st_sel = xb_req && (xb_addr[15:10] == 6'd1);
    wire        tx_valid, rx_valid;
    wire [11:0] tx_ent, rx_ent;
    wire [3:0]  tx_type, rx_type;
    wire [1:0]  tx_slot, rx_slot;
    wire        tx_pilot, tx_pn_reset, tx_first, tx_last;
    wire        rx_pilot, rx_pn_reset, rx_first, rx_last;

    hnap_symtab dut (
        .clk(clk), .rst(rst), .role_ue(1'b0),
        .tx_req(1'b0), .tx_sf(3'd0), .tx_sym(6'd0),
        .tx_valid(tx_valid), .tx_ent(tx_ent), .tx_type(tx_type), .tx_slot(tx_slot),
        .tx_pilot(tx_pilot), .tx_pn_reset(tx_pn_reset), .tx_first(tx_first), .tx_last(tx_last),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0),
        .rx_valid(rx_valid), .rx_ent(rx_ent), .rx_type(rx_type), .rx_slot(rx_slot),
        .rx_pilot(rx_pilot), .rx_pn_reset(rx_pn_reset), .rx_first(rx_first), .rx_last(rx_last),
        .xb_sel(st_sel), .xb_we(xb_we), .xb_addr(xb_addr[9:0]), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    reg         v = 1'b0, done = 1'b0;
    reg  [31:0] d = 32'd0;
    wire        fin;
    wire [31:0] n_c, n_e;
    hnap_tb_cmp #(.NAME("axi"), .WIDTH(32), .DEPTH(1024), .NEXP(513), .SIGNED(0)) u_cmp (
        .clk(clk), .rst(rst), .valid(v), .data(d), .done(done), .finished(fin), .n_cmp(n_c), .n_err(n_e));

    reg [31:0] pat_mem [0:255];
    reg [8*1024-1:0] pat_file;
    integer i;
    reg [1:0]  resp;
    reg [31:0] rd;

    task rd_emit;
        input [17:0] addr;
        begin
            u_bfm.read(addr, rd, resp);
            if (resp !== 2'b00)
                $fatal(1, "tb_ap13_axi: Leseantwort %b bei %h", resp, addr);
            d = rd;
            v = 1'b1;
            @(posedge clk);
            #1;
            v = 1'b0;
        end
    endtask

    initial begin
        if (!$value$plusargs("pat=%s", pat_file)) $fatal(1, "tb_ap13_axi: +pat fehlt");
        for (i = 0; i < 256; i = i + 1) pat_mem[i] = 32'hxxxxxxxx;
        $readmemh(pat_file, pat_mem);
        for (i = 0; i < 256; i = i + 1)
            if ((^pat_mem[i]) === 1'bx) $fatal(1, "tb_ap13_axi: Musterdatei zu kurz");
        repeat (4) @(posedge clk);
        #1 rst = 1'b0;
        repeat (2) @(posedge clk);
        #1;
        for (i = 0; i < 256; i = i + 1)
            rd_emit(18'h01000 + {8'd0, i[7:0], 2'b00});
        for (i = 0; i < 256; i = i + 1) begin
            u_bfm.write(18'h01000 + {8'd0, i[7:0], 2'b00}, pat_mem[i], 4'hF, i[1:0] % 2'd3, i % 4, resp);
            if (resp !== 2'b00)
                $fatal(1, "tb_ap13_axi: Schreibantwort %b bei Wort %0d", resp, i);
        end
        for (i = 0; i < 256; i = i + 1)
            rd_emit(18'h01000 + {8'd0, i[7:0], 2'b00});
        rd_emit(18'h01400);
        done = 1'b1;
        @(posedge clk);
        #1;
        done = 1'b0;
        wait (fin);
        @(posedge clk);
        $display("HNAP_TB_RESULT ap13_axi PASS worte=%0d", n_c);
        $finish;
    end

    initial begin
        #100000000;
        $display("HNAP_TB_RESULT ap13_axi FAIL Watchdog");
        $fatal(1, "tb_ap13_axi: Watchdog");
    end

    wire unused_ok = &{1'b0, n_e, irq_o, rxq_pop, txm_valid, ut_valid, tb_set_epoch_stb, ctx_cmd_stb,
                       fec_start, txm_byte, ut_mcs, ut_valid_vec, ctrl, role, compat, rxsel, loop_delay,
                       loop_cfo, loop_gain, rate_shift, rx_offset_smp, ul_offset_smp, timing_advance,
                       sched, ptt_cfg, sync_thr, ue_id, ue_rach, bs_syncinfo, ring_ctrl, fec_job,
                       trace_sel, tb_set_epoch, ctx_cmd, lat_assign0, lat_assign1, lat_desc0, lat_desc1,
                       lat_ulctrl, commit_pending, commit_open, xb_addr[9:0], tx_valid, rx_valid, tx_ent,
                       rx_ent, tx_type, rx_type, tx_slot, rx_slot, tx_pilot, tx_pn_reset, tx_first,
                       tx_last, rx_pilot, rx_pn_reset, rx_first, rx_last};
endmodule

`default_nettype wire
