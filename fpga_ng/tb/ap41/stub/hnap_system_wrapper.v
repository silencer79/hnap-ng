// hnap_system_wrapper.v - Stellvertreter der von Vivado erzeugten Block-Design-Huelle (nur Testbench/Lint, AP-41)
//
// Gleiche Portliste wie <build>/vivado/hnap_libresdr.gen/sources_1/bd/hnap_system/hdl/hnap_system_wrapper.v
// (ap41_check.py vergleicht die Portlisten nach jedem Bau). Die Ausgaenge sind Register, die die Testbench
// hierarchisch setzt (tb_ap41_board.v); die Eingaenge werden dort beobachtet. Keine Funktion des Block-Designs.
`timescale 1ns/1ps
`default_nettype none

module hnap_system_wrapper (
    inout  wire [14:0] DDR_addr,
    inout  wire [2:0]  DDR_ba,
    inout  wire        DDR_cas_n,
    inout  wire        DDR_ck_n,
    inout  wire        DDR_ck_p,
    inout  wire        DDR_cke,
    inout  wire        DDR_cs_n,
    inout  wire [3:0]  DDR_dm,
    inout  wire [31:0] DDR_dq,
    inout  wire [3:0]  DDR_dqs_n,
    inout  wire [3:0]  DDR_dqs_p,
    inout  wire        DDR_odt,
    inout  wire        DDR_ras_n,
    inout  wire        DDR_reset_n,
    inout  wire        DDR_we_n,
    inout  wire        FIXED_IO_ddr_vrn,
    inout  wire        FIXED_IO_ddr_vrp,
    inout  wire [53:0] FIXED_IO_mio,
    inout  wire        FIXED_IO_ps_clk,
    inout  wire        FIXED_IO_ps_porb,
    inout  wire        FIXED_IO_ps_srstb,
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
    output wire        enable,
    output wire        txnrx,
    input  wire        up_enable,
    input  wire        up_txnrx,
    input  wire [63:0] gpio_i,
    output wire [63:0] gpio_o,
    output wire [63:0] gpio_t,
    input  wire        spi0_clk_i,
    output wire        spi0_clk_o,
    input  wire        spi0_csn_i,
    output wire        spi0_csn_0_o,
    input  wire        spi0_sdi_i,
    input  wire        spi0_sdo_i,
    output wire        spi0_sdo_o,
    output wire        ptt_o
);
    // von der Testbench gesetzt
    reg [63:0] gpio_o_r = 64'd0;
    reg [63:0] gpio_t_r = {64{1'b1}};
    reg        ptt_r = 1'b0, spi_clk_r = 1'b0, spi_csn_r = 1'b1, spi_sdo_r = 1'b0;
    reg        enable_r = 1'b0, txnrx_r = 1'b0;
    reg [15:0] lvds_r = 16'd0;

    assign gpio_o       = gpio_o_r;
    assign gpio_t       = gpio_t_r;
    assign ptt_o        = ptt_r;
    assign spi0_clk_o   = spi_clk_r;
    assign spi0_csn_0_o = spi_csn_r;
    assign spi0_sdo_o   = spi_sdo_r;
    assign enable       = enable_r;
    assign txnrx        = txnrx_r;
    assign tx_clk_out_p   = lvds_r[0];
    assign tx_clk_out_n   = lvds_r[1];
    assign tx_frame_out_p = lvds_r[2];
    assign tx_frame_out_n = lvds_r[3];
    assign tx_data_out_p  = lvds_r[9:4];
    assign tx_data_out_n  = lvds_r[15:10];

    // PS-Stifte: im Stellvertreter ohne Treiber
    wire unused_ok = &{1'b0, DDR_addr, DDR_ba, DDR_cas_n, DDR_ck_n, DDR_ck_p, DDR_cke, DDR_cs_n, DDR_dm, DDR_dq,
                       DDR_dqs_n, DDR_dqs_p, DDR_odt, DDR_ras_n, DDR_reset_n, DDR_we_n, FIXED_IO_ddr_vrn,
                       FIXED_IO_ddr_vrp, FIXED_IO_mio, FIXED_IO_ps_clk, FIXED_IO_ps_porb, FIXED_IO_ps_srstb,
                       rx_clk_in_p, rx_clk_in_n, rx_frame_in_p, rx_frame_in_n, rx_data_in_p, rx_data_in_n,
                       up_enable, up_txnrx, gpio_i, spi0_clk_i, spi0_csn_i, spi0_sdi_i, spi0_sdo_i};
endmodule

`default_nettype wire
