// tb_ap42_board.v - Stiftebene hnap_board_top nach AP-42: DAC5311-Stifte, ptt_ext, gpio_ctl[0] (alle PTT-Varianten)
//
// Sollwerte (unabhaengig vom Pruefling, aus den Quellen):
//   TV2/rtl/tetra_board_top.v:168-170   dac_sync = gpio_o[51], dac_sclk = gpio_o[52], dac_din = gpio_o[53]
//   TV2/rtl/tetra_board_top.v:191-192   gpio_i[63:51] = gpio_o[63:51] (Rueckfuehrung bleibt, wie system_top.v)
//   KORREKTURPLAN AP-42 Aufgabe 3       ptt_ext = ptt_o bei PTT_EXT_G15 != 0, sonst konstant 0
//   tb/ap41/tb_ap41_board.v:116-142     gpio_ctl[0]: bei PTT_GPIO_CTL0 != 0 reiner Ausgang ptt_o (gpio_i[40] liest
//                                       den Stift), sonst Tristate nach gpio_t[40] wie EMIO 41..46
// Parameter PTT (-> PTT_GPIO_CTL0) und PTT_EXT (-> PTT_EXT_G15); run_ap42.py faehrt alle vier Kombinationen.
// Der Block-Design-Rand ist durch tb/ap41/stub/hnap_system_wrapper.v ersetzt (Register, hierarchisch gesetzt).
// Zufallsfolge (xorshift32, fester Startwert 42), N Durchlaeufe; Ergebnis "AP42_BOARD_RESULT PASS|FAIL", bei FAIL
// $fatal(1).
`timescale 1ns/1ps
`default_nettype none

module tb_ap42_board;
    parameter PTT     = 0;
    parameter PTT_EXT = 0;
    parameter N       = 4000;

    wire [3:0] gpio_ctl;
    wire       gpio_resetb, gpio_sync, gpio_en_agc;
    reg  [7:0] gpio_status;
    reg        spi_miso;
    wire       dac_sync, dac_sclk, dac_din, ptt_ext;
    reg        rx_clk_p, rx_clk_n, rx_frame_p, rx_frame_n;
    reg  [5:0] rx_data_p, rx_data_n;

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

    hnap_board_top #(.PTT_GPIO_CTL0(PTT), .PTT_EXT_G15(PTT_EXT)) dut (
        .ddr_addr(), .ddr_ba(), .ddr_cas_n(), .ddr_ck_n(), .ddr_ck_p(), .ddr_cke(), .ddr_cs_n(), .ddr_dm(),
        .ddr_dq(), .ddr_dqs_n(), .ddr_dqs_p(), .ddr_odt(), .ddr_ras_n(), .ddr_reset_n(), .ddr_we_n(),
        .fixed_io_ddr_vrn(), .fixed_io_ddr_vrp(), .fixed_io_mio(), .fixed_io_ps_clk(), .fixed_io_ps_porb(),
        .fixed_io_ps_srstb(),
        .rx_clk_in_p(rx_clk_p), .rx_clk_in_n(rx_clk_n), .rx_frame_in_p(rx_frame_p), .rx_frame_in_n(rx_frame_n),
        .rx_data_in_p(rx_data_p), .rx_data_in_n(rx_data_n),
        .tx_clk_out_p(), .tx_clk_out_n(), .tx_frame_out_p(), .tx_frame_out_n(), .tx_data_out_p(), .tx_data_out_n(),
        .enable(), .txnrx(), .gpio_resetb(gpio_resetb), .gpio_sync(gpio_sync),
        .gpio_en_agc(gpio_en_agc), .gpio_ctl(gpio_ctl), .gpio_status(gpio_status),
        .spi_csn(), .spi_clk(), .spi_mosi(), .spi_miso(spi_miso), .pl_led0(), .pl_led1(),
        .dac_sync(dac_sync), .dac_sclk(dac_sclk), .dac_din(dac_din), .ptt_ext(ptt_ext)
    );

    integer    it, k, errors, n_ptt1, n_ext1;
    reg [31:0] st;          // xorshift32-Zustand (fester Startwert)
    reg [63:0] o, t;
    reg        ptt;
    reg [63:0] gi;
    reg [31:0] rv;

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
        n_ptt1 = 0;
        n_ext1 = 0;
        st     = 32'd42;
        for (it = 0; it < N; it = it + 1) begin
            nxt; o[31:0] = rv; nxt; o[63:32] = rv;
            nxt; t[31:0] = rv; nxt; t[63:32] = rv;
            nxt;
            ptt         = rv[0];
            ext_val     = rv[7:1];
            spi_miso    = rv[8];
            {rx_clk_p, rx_clk_n, rx_frame_p, rx_frame_n} = rv[12:9];
            rx_data_p   = rv[18:13];
            rx_data_n   = rv[24:19];
            gpio_status = {rv[31:25], rv[0]};
            // die Gegenseite treibt einen Stift nur, wenn die PL ihn freigibt (gpio_t = 1)
            for (k = 0; k < 7; k = k + 1)
                ext_en[k] = t[40 + k];
            if (PTT != 0)
                ext_en[0] = 1'b0;            // gpio_ctl[0] ist dann reiner Ausgang
            dut.i_system_wrapper.gpio_o_r = o;
            dut.i_system_wrapper.gpio_t_r = t;
            dut.i_system_wrapper.ptt_r    = ptt;
            #1;
            gi = dut.i_system_wrapper.gpio_i;
            if (ptt)
                n_ptt1 = n_ptt1 + 1;
            if (ptt_ext === 1'b1)
                n_ext1 = n_ext1 + 1;
            // neu in AP-42: DAC5311 an EMIO 51..53, ptt_ext, Rueckfuehrung 63:51
            check(dac_sync === o[51], "dac_sync = gpio_o[51]");
            check(dac_sclk === o[52], "dac_sclk = gpio_o[52]");
            check(dac_din  === o[53], "dac_din = gpio_o[53]");
            check(ptt_ext === ((PTT_EXT != 0) ? ptt : 1'b0), "ptt_ext = PTT_EXT ? ptt_o : 0");
            check(gi[63:51] === o[63:51], "gpio_i[63:51] = gpio_o[63:51]");
            // gpio_ctl[0]-Regeln wie tb_ap41_board.v:116-142 (Tristate EMIO 46..41, 40 nur ohne PTT)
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
            #1;
        end
        $display("AP42_BOARD_RESULT %0s PTT=%0d PTT_EXT=%0d it=%0d errors=%0d ptt1=%0d ptt_ext1=%0d",
                 (errors == 0) ? "PASS" : "FAIL", PTT, PTT_EXT, N, errors, n_ptt1, n_ext1);
        if (errors != 0)
            $fatal(1, "tb_ap42_board: %0d Fehler", errors);
        $finish;
    end
endmodule

`default_nettype wire
