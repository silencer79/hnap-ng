// hnap_board_top.v - Stiftebene des HNAP-Bitstroms fuer das LibreSDR (AP-41, ARCH §6.2, D07 §2, §9.2, §9.5 Schritt 2)
//
// Neu geschrieben; die Stiftzuordnung und die EMIO-Belegung sind Fakten aus
// OWHW/boards/libresdr/src/system_top.v:40-193 und system.xdc:43-141 (OWHW = refs/openwifi-hw, Commit 13806b5),
// kein uebernommener Code. Inhalt:
//   - Block-Design hnap_system (board/scripts/create_bd.tcl): PS7, proc_sys_reset, AXI-Interconnect 1->2,
//     axi_ad9361, hnap_top (Modulreferenz ueber hnap_top_bd). Die Huelle hnap_system_wrapper erzeugt Vivado.
//   - SPI0 des PS direkt an die Stifte (kein openwifi-xpu dazwischen, D07 §4.4 Nr. 1); Belegung wie
//     system_top.v:173-181 (clk_i = 0, csn_i = 1, sdo_i = 0, sdi_i = spi_miso).
//   - EMIO-GPIO (64 bit) wie system_top.v:118-133, 192-193:
//       [63:51] Rueckfuehrung gpio_o -> gpio_i            [50:49] Rueckfuehrung (dort ohne Treiber, D07 §2.2)
//       [53:51] zusaetzlich DAC5311 CS/SCLK/DIN an H18/F19/F20 (dac_sync/dac_sclk/dac_din, AP-42; wie
//               TV2/rtl/tetra_board_top.v:147-151,168-170; Linux-GPIO 960 + EMIO = 1011/1012/1013)
//       [48]    up_txnrx (DT txnrx-gpios = 102)          [47]    up_enable (DT enable-gpios = 101)
//       [46]    gpio_resetb   [45] gpio_sync   [44] gpio_en_agc   [43:40] gpio_ctl[3:0]   (Tristate je gpio_t)
//       [39:32] gpio_status[7:0] (Eingang; im openwifi-Top ein Blindnetz, D07 §4.4 Nr. 2)
//       [31:0]  Rueckfuehrung; [22] pl_led1, [20] pl_led0
//   - PTT (AP-42): T10 = gpio_ctl[0] ist laut Schaltplan AD9363 CTRL_IN0, die Platine hat keine PTT-Leitung
//     (scratch/abgleich/hz12.md:88; docs/11:152-156). Vorgabe PTT_GPIO_CTL0 = 0 (openwifi-Zustand): gpio_ctl[0] ist
//     wie im openwifi-Top EMIO 40 (Tristate). Mit PTT_GPIO_CTL0 = 1 treibt hnap_top.ptt_o den Stift T10 dauerhaft
//     als Ausgang (EMIO 40 liest den Stift zurueck). ptt_o optional an ptt_ext = G15 (EXT_GPIO0, CN1 Pin 1) mit
//     PTT_EXT_G15 = 1 (docs/11:161-163); Vorgabe PTT_EXT_G15 = 0 haelt ptt_ext konstant auf 0.
//   - Nicht herausgefuehrt (ohne Treiber/Verbraucher im HNAP-Entwurf, D07 §2.3, §9.2, §9.5 Schritt 2):
//     iic_scl/iic_sda (axi_iic_main entfaellt), pps_in, clkin_10m,
//     clkin_40m_fpga, gpio_clksel (ohne XDC-Zeile).
`timescale 1ns/1ps
`default_nettype none

module hnap_board_top #(
    parameter PTT_GPIO_CTL0 = 0,
    parameter PTT_EXT_G15   = 0
) (
    inout  wire [14:0] ddr_addr,
    inout  wire [2:0]  ddr_ba,
    inout  wire        ddr_cas_n,
    inout  wire        ddr_ck_n,
    inout  wire        ddr_ck_p,
    inout  wire        ddr_cke,
    inout  wire        ddr_cs_n,
    inout  wire [3:0]  ddr_dm,
    inout  wire [31:0] ddr_dq,
    inout  wire [3:0]  ddr_dqs_n,
    inout  wire [3:0]  ddr_dqs_p,
    inout  wire        ddr_odt,
    inout  wire        ddr_ras_n,
    inout  wire        ddr_reset_n,
    inout  wire        ddr_we_n,

    inout  wire        fixed_io_ddr_vrn,
    inout  wire        fixed_io_ddr_vrp,
    inout  wire [53:0] fixed_io_mio,
    inout  wire        fixed_io_ps_clk,
    inout  wire        fixed_io_ps_porb,
    inout  wire        fixed_io_ps_srstb,

    // AD9361 LVDS (system.xdc:76-107)
    input  wire        rx_clk_in_p,
    input  wire        rx_clk_in_n,
    input  wire        rx_frame_in_p,
    input  wire        rx_frame_in_n,
    input  wire [5:0]  rx_data_in_p,
    input  wire [5:0]  rx_data_in_n,
    output wire        tx_clk_out_p,
    output wire        tx_clk_out_n,
    output wire        tx_frame_out_p,
    output wire        tx_frame_out_n,
    output wire [5:0]  tx_data_out_p,
    output wire [5:0]  tx_data_out_n,

    // AD9361 Steuerung (system.xdc:52-73)
    output wire        enable,
    output wire        txnrx,
    inout  wire        gpio_resetb,
    inout  wire        gpio_sync,
    inout  wire        gpio_en_agc,
    inout  wire [3:0]  gpio_ctl,
    input  wire [7:0]  gpio_status,
    output wire        spi_csn,
    output wire        spi_clk,
    output wire        spi_mosi,
    input  wire        spi_miso,

    // LEDs (system.xdc:140-141)
    output wire        pl_led0,
    output wire        pl_led1,

    // DAC5311 des 40-MHz-VCTCXO (TV2 libresdr_tetra.xdc:139-141) und optionaler PTT-Ausgang EXT_GPIO0 (hz12.md:122)
    output wire        dac_sync,
    output wire        dac_sclk,
    output wire        dac_din,
    output wire        ptt_ext
);
    wire [63:0] gpio_i;
    wire [63:0] gpio_o;
    wire [63:0] gpio_t;
    wire        ptt_o;

    // ------------------------------------------------------------------------------------------ EMIO-GPIO
    // Tristate wie ad_iobuf: gpio_t = 1 -> Eingang (Stift hochohmig), sonst treibt gpio_o; gpio_i liest den Stift.
    assign gpio_resetb = gpio_t[46] ? 1'bz : gpio_o[46];
    assign gpio_sync   = gpio_t[45] ? 1'bz : gpio_o[45];
    assign gpio_en_agc = gpio_t[44] ? 1'bz : gpio_o[44];
    assign gpio_ctl[3] = gpio_t[43] ? 1'bz : gpio_o[43];
    assign gpio_ctl[2] = gpio_t[42] ? 1'bz : gpio_o[42];
    assign gpio_ctl[1] = gpio_t[41] ? 1'bz : gpio_o[41];

    generate
        if (PTT_GPIO_CTL0 != 0) begin : g_ptt
            // Ausgang, Rueckleseweg ueber den Stift (vollstaendiger IO-Puffer, kein reiner OBUF an einem inout-Port)
            assign gpio_ctl[0] = ptt_o;
            assign gpio_i[40]  = gpio_ctl[0];
        end else begin : g_noptt
            assign gpio_ctl[0] = gpio_t[40] ? 1'bz : gpio_o[40];
            assign gpio_i[40]  = gpio_ctl[0];
        end
    endgenerate

    assign gpio_i[63:51] = gpio_o[63:51];
    assign gpio_i[50:47] = gpio_o[50:47];
    assign gpio_i[46]    = gpio_resetb;
    assign gpio_i[45]    = gpio_sync;
    assign gpio_i[44]    = gpio_en_agc;
    assign gpio_i[43:41] = gpio_ctl[3:1];
    assign gpio_i[39:32] = gpio_status;
    assign gpio_i[31:0]  = gpio_o[31:0];

    assign pl_led0 = gpio_o[20];
    assign pl_led1 = gpio_o[22];
    assign dac_sync = gpio_o[51];
    assign dac_sclk = gpio_o[52];
    assign dac_din  = gpio_o[53];

    generate
        if (PTT_EXT_G15 != 0) begin : g_ptt_ext
            assign ptt_ext = ptt_o;
        end else begin : g_noptt_ext
            assign ptt_ext = 1'b0;
        end
    endgenerate

    // Richtungsbits ohne Stift, gpio_o der Eingangsstifte [39:32], (bei PTT an gpio_ctl[0]) EMIO 40 und ptt_o (bei
    // PTT_GPIO_CTL0 = 0 und PTT_EXT_G15 = 0 ohne Stift): gewollt ohne Verbraucher (gpio_o[53:51]: Rueckfuehrung oben)
    wire unused_ok = &{1'b0, ptt_o, gpio_t[63:47], gpio_t[40:0], gpio_o[40:32]};

    // ------------------------------------------------------------------------------------------ Block-Design
    hnap_system_wrapper i_system_wrapper (
        .DDR_addr(ddr_addr), .DDR_ba(ddr_ba), .DDR_cas_n(ddr_cas_n), .DDR_ck_n(ddr_ck_n), .DDR_ck_p(ddr_ck_p),
        .DDR_cke(ddr_cke), .DDR_cs_n(ddr_cs_n), .DDR_dm(ddr_dm), .DDR_dq(ddr_dq), .DDR_dqs_n(ddr_dqs_n),
        .DDR_dqs_p(ddr_dqs_p), .DDR_odt(ddr_odt), .DDR_ras_n(ddr_ras_n), .DDR_reset_n(ddr_reset_n),
        .DDR_we_n(ddr_we_n),
        .FIXED_IO_ddr_vrn(fixed_io_ddr_vrn), .FIXED_IO_ddr_vrp(fixed_io_ddr_vrp), .FIXED_IO_mio(fixed_io_mio),
        .FIXED_IO_ps_clk(fixed_io_ps_clk), .FIXED_IO_ps_porb(fixed_io_ps_porb),
        .FIXED_IO_ps_srstb(fixed_io_ps_srstb),
        .rx_clk_in_p(rx_clk_in_p), .rx_clk_in_n(rx_clk_in_n), .rx_frame_in_p(rx_frame_in_p),
        .rx_frame_in_n(rx_frame_in_n), .rx_data_in_p(rx_data_in_p), .rx_data_in_n(rx_data_in_n),
        .tx_clk_out_p(tx_clk_out_p), .tx_clk_out_n(tx_clk_out_n), .tx_frame_out_p(tx_frame_out_p),
        .tx_frame_out_n(tx_frame_out_n), .tx_data_out_p(tx_data_out_p), .tx_data_out_n(tx_data_out_n),
        .enable(enable), .txnrx(txnrx), .up_enable(gpio_o[47]), .up_txnrx(gpio_o[48]),
        .gpio_i(gpio_i), .gpio_o(gpio_o), .gpio_t(gpio_t),
        .spi0_clk_i(1'b0), .spi0_clk_o(spi_clk), .spi0_csn_i(1'b1), .spi0_csn_0_o(spi_csn),
        .spi0_sdi_i(spi_miso), .spi0_sdo_i(1'b0), .spi0_sdo_o(spi_mosi),
        .ptt_o(ptt_o)
    );
endmodule

`default_nettype wire
