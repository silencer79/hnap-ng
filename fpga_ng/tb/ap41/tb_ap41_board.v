// tb_ap41_board.v - Pruefung der Stiftebene hnap_board_top gegen die Belegung des openwifi-Tops (AP-41)
//
// Sollwerte (unabhaengig vom Pruefling, aus der Quelle abgeschrieben):
//   OWHW/boards/libresdr/src/system_top.v:118-133  EMIO: [46] gpio_resetb, [45] gpio_sync, [44] gpio_en_agc,
//                                                  [43:40] gpio_ctl[3:0] als Tristate (ad_iobuf: t = 1 -> hochohmig),
//                                                  gpio_i[63:51] = gpio_o[63:51], gpio_i[48:47] = gpio_o[48:47],
//                                                  pl_led0 = gpio_o[20], pl_led1 = gpio_o[22]
//   system_top.v:173-181                           spi0_clk_i = 0, spi_clk = spi0_clk_o, spi_csn = spi0_csn_0_o,
//                                                  spi0_csn_i = 1, spi0_sdi_i = spi_miso, spi0_sdo_i = 0,
//                                                  spi_mosi = spi0_sdo_o
//   system_top.v:192-193                           up_enable = gpio_o[47], up_txnrx = gpio_o[48]
//   AP-42 (docs/11:161), D07 §4.4 Nr. 2           Vorgabe PTT_GPIO_CTL0 = 0; PTT = 1 legt ptt_o an gpio_ctl[0];
//                                                  gpio_i[39:32] = gpio_status; dac_*/ptt_ext prueft tb/ap42
// Der Block-Design-Rand ist durch tb/ap41/stub/hnap_system_wrapper.v ersetzt (Register, hierarchisch gesetzt).
// Zufallsfolge (xorshift32, fester Startwert), N Durchlaeufe; Ergebnis "AP41_BOARD_RESULT PASS|FAIL", bei FAIL $fatal(1).
`timescale 1ns/1ps
`default_nettype none

module tb_ap41_board;
    parameter PTT = 1;
    parameter N   = 4000;

    wire [3:0] gpio_ctl;
    wire       gpio_resetb, gpio_sync, gpio_en_agc;
    reg  [7:0] gpio_status;
    reg        spi_miso;
    wire       spi_csn, spi_clk, spi_mosi, pl_led0, pl_led1, enable, txnrx;
    reg        rx_clk_p, rx_clk_n, rx_frame_p, rx_frame_n;
    reg  [5:0] rx_data_p, rx_data_n;
    wire       tx_clk_p, tx_clk_n, tx_frame_p, tx_frame_n;
    wire [5:0] tx_data_p, tx_data_n;

    // externe Treiber der Tristate-Stifte, Index = EMIO-Bit - 40 (0: gpio_ctl[0] ... 6: gpio_resetb)
    reg  [6:0] ext_en, ext_val;
    assign gpio_ctl[0] = ext_en[0] ? ext_val[0] : 1'bz;
    assign gpio_ctl[1] = ext_en[1] ? ext_val[1] : 1'bz;
    assign gpio_ctl[2] = ext_en[2] ? ext_val[2] : 1'bz;
    assign gpio_ctl[3] = ext_en[3] ? ext_val[3] : 1'bz;
    assign gpio_en_agc = ext_en[4] ? ext_val[4] : 1'bz;
    assign gpio_sync   = ext_en[5] ? ext_val[5] : 1'bz;
    assign gpio_resetb = ext_en[6] ? ext_val[6] : 1'bz;
    wire [6:0] pin = {gpio_resetb, gpio_sync, gpio_en_agc, gpio_ctl};

    hnap_board_top #(.PTT_GPIO_CTL0(PTT)) dut (
        .ddr_addr(), .ddr_ba(), .ddr_cas_n(), .ddr_ck_n(), .ddr_ck_p(), .ddr_cke(), .ddr_cs_n(), .ddr_dm(),
        .ddr_dq(), .ddr_dqs_n(), .ddr_dqs_p(), .ddr_odt(), .ddr_ras_n(), .ddr_reset_n(), .ddr_we_n(),
        .fixed_io_ddr_vrn(), .fixed_io_ddr_vrp(), .fixed_io_mio(), .fixed_io_ps_clk(), .fixed_io_ps_porb(),
        .fixed_io_ps_srstb(),
        .rx_clk_in_p(rx_clk_p), .rx_clk_in_n(rx_clk_n), .rx_frame_in_p(rx_frame_p), .rx_frame_in_n(rx_frame_n),
        .rx_data_in_p(rx_data_p), .rx_data_in_n(rx_data_n),
        .tx_clk_out_p(tx_clk_p), .tx_clk_out_n(tx_clk_n), .tx_frame_out_p(tx_frame_p), .tx_frame_out_n(tx_frame_n),
        .tx_data_out_p(tx_data_p), .tx_data_out_n(tx_data_n),
        .enable(enable), .txnrx(txnrx), .gpio_resetb(gpio_resetb), .gpio_sync(gpio_sync),
        .gpio_en_agc(gpio_en_agc), .gpio_ctl(gpio_ctl), .gpio_status(gpio_status),
        .spi_csn(spi_csn), .spi_clk(spi_clk), .spi_mosi(spi_mosi), .spi_miso(spi_miso),
        .pl_led0(pl_led0), .pl_led1(pl_led1),
        .dac_sync(), .dac_sclk(), .dac_din(), .ptt_ext()
    );

    integer    it, k, errors;
    reg [31:0] st;          // xorshift32-Zustand (fester Startwert)
    reg [63:0] o, t;
    reg        ptt, sclk, scsn, ssdo, en, tnr;
    reg [15:0] lv;
    reg [63:0] gi;
    reg [31:0] rv;
    reg [1:0]  unused_rv;

    function [31:0] xs32;
        input [31:0] x;
        reg   [31:0] y;
        begin
            y = x ^ (x << 13);
            y = y ^ (y >> 17);
            xs32 = y ^ (y << 5);
        end
    endfunction

    task nxt;
        begin
            st = xs32(st);
            rv = st;
        end
    endtask

    task check;
        input        cond;
        input [8*40-1:0] what;
        begin
            if (!cond) begin
                errors = errors + 1;
                if (errors <= 20)
                    $display("FEHLER it=%0d %0s", it, what);
            end
        end
    endtask

    initial begin
        errors = 0;
        st     = 32'd41;
        for (it = 0; it < N; it = it + 1) begin
            nxt; o[31:0] = rv; nxt; o[63:32] = rv;
            nxt; t[31:0] = rv; nxt; t[63:32] = rv;
            nxt;
            ptt  = rv[0]; sclk = rv[1]; scsn = rv[2]; ssdo = rv[3]; en = rv[4]; tnr = rv[5]; spi_miso = rv[6];
            {rx_clk_p, rx_clk_n, rx_frame_p, rx_frame_n} = rv[10:7];
            ext_val = rv[17:11];
            rx_data_p = rv[23:18];
            nxt;
            lv   = rv[15:0];
            gpio_status = rv[23:16];
            rx_data_n = rv[29:24];
            unused_rv = rv[31:30];
            // die Gegenseite treibt einen Stift nur, wenn die PL ihn freigibt (gpio_t = 1)
            for (k = 0; k < 7; k = k + 1)
                ext_en[k] = t[40 + k];
            if (PTT != 0)
                ext_en[0] = 1'b0;            // gpio_ctl[0] ist dann reiner Ausgang
            dut.i_system_wrapper.gpio_o_r  = o;
            dut.i_system_wrapper.gpio_t_r  = t;
            dut.i_system_wrapper.ptt_r     = ptt;
            dut.i_system_wrapper.spi_clk_r = sclk;
            dut.i_system_wrapper.spi_csn_r = scsn;
            dut.i_system_wrapper.spi_sdo_r = ssdo;
            dut.i_system_wrapper.enable_r  = en;
            dut.i_system_wrapper.txnrx_r   = tnr;
            dut.i_system_wrapper.lvds_r    = lv;
            #1;
            gi = dut.i_system_wrapper.gpio_i;
            // Tristate-Stifte EMIO 46..41 (und 40 ohne PTT)
            for (k = (PTT != 0) ? 1 : 0; k < 7; k = k + 1) begin
                if (t[40 + k] == 1'b0) begin
                    check(pin[k] === o[40 + k], "Stift treibt gpio_o");
                    check(gi[40 + k] === o[40 + k], "gpio_i liest getriebenen Stift");
                end else begin
                    check(pin[k] === ext_val[k], "Stift hochohmig, Gegenseite treibt");
                    check(gi[40 + k] === ext_val[k], "gpio_i liest Gegenseite");
                end
            end
            if (PTT != 0) begin
                check(gpio_ctl[0] === ptt, "gpio_ctl[0] = ptt_o");
                check(gi[40] === ptt, "gpio_i[40] = ptt_o");
            end
            check(gi[39:32] === gpio_status, "gpio_i[39:32] = gpio_status");
            check(gi[63:51] === o[63:51], "gpio_i[63:51] = gpio_o[63:51]");
            check(gi[48:47] === o[48:47], "gpio_i[48:47] = gpio_o[48:47]");
            check(dut.i_system_wrapper.up_enable === o[47], "up_enable = gpio_o[47]");
            check(dut.i_system_wrapper.up_txnrx === o[48], "up_txnrx = gpio_o[48]");
            check(pl_led0 === o[20], "pl_led0 = gpio_o[20]");
            check(pl_led1 === o[22], "pl_led1 = gpio_o[22]");
            check(spi_clk === sclk, "spi_clk = spi0_clk_o");
            check(spi_csn === scsn, "spi_csn = spi0_csn_0_o");
            check(spi_mosi === ssdo, "spi_mosi = spi0_sdo_o");
            check(dut.i_system_wrapper.spi0_sdi_i === spi_miso, "spi0_sdi_i = spi_miso");
            check(dut.i_system_wrapper.spi0_clk_i === 1'b0, "spi0_clk_i = 0");
            check(dut.i_system_wrapper.spi0_csn_i === 1'b1, "spi0_csn_i = 1");
            check(dut.i_system_wrapper.spi0_sdo_i === 1'b0, "spi0_sdo_i = 0");
            check(enable === en, "enable");
            check(txnrx === tnr, "txnrx");
            check({tx_data_n, tx_data_p, tx_frame_n, tx_frame_p, tx_clk_n, tx_clk_p} === lv, "LVDS TX");
            check({dut.i_system_wrapper.rx_data_in_n, dut.i_system_wrapper.rx_data_in_p} === {rx_data_n, rx_data_p},
                  "LVDS RX Daten");
            check({dut.i_system_wrapper.rx_clk_in_p, dut.i_system_wrapper.rx_clk_in_n,
                   dut.i_system_wrapper.rx_frame_in_p, dut.i_system_wrapper.rx_frame_in_n}
                  === {rx_clk_p, rx_clk_n, rx_frame_p, rx_frame_n}, "LVDS RX Takt/Rahmen");
            #1;
        end
        $display("AP41_BOARD_RESULT %0s PTT=%0d it=%0d errors=%0d", (errors == 0) ? "PASS" : "FAIL", PTT, N, errors);
        if (errors != 0)
            $fatal(1, "tb_ap41_board: %0d Fehler", errors);
        $finish;
    end
endmodule

`default_nettype wire
