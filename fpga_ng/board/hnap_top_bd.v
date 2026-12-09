// hnap_top_bd.v - Huelle von hnap_top fuer die Modulreferenz im Block-Design (AP-41, ARCH §6.2, D07 §9.2/§9.3)
//
// Einziger Zweck: die Schnittstellen-Marken (X_INTERFACE_INFO / X_INTERFACE_PARAMETER), die das Block-Design fuer
// eine Modulreferenz braucht (AXI4-Lite-Diener s_axi mit Takt clk und Reset rst_n, Interrupt irq_o, zwei Takte).
// hnap_top (rtl/hnap_top.v, AP-40) traegt diese Marken nicht und wird hier nicht veraendert; ohne Marken kann
// Vivado s_axi keinem der beiden Takte clk/l_clk zuordnen. Logik: keine - alle Anschluesse 1:1 durchgereicht.
//
//   clk          FCLK_CLK0 (100 MHz), Takt von s_axi und des gesamten Kerns
//   rst_n        peripheral_aresetn von proc_sys_reset (FCLK0-synchron); hnap_top synchronisiert selbst nach
//   s_axi_*      AXI4-Lite, 18 bit Adresse (256 KiB @ 0x43C0_0000), ohne AWPROT/ARPROT (hnap_axil_regs, AP-31)
//   irq_o        Pegel, an IRQ_F2P[0] (PCW_IRQ_F2P_MODE = DIRECT)
//   l_clk        axi_ad9361/l_clk (DATA_CLK des AD9361 ueber IBUFGDS + BUFG)
//   adc_*, dac_* axi_ad9361 Kanal 0 (adc_valid_i0 / dac_valid_i0 alle 4 l_clk im 2R2T-Betrieb, D07 §4.2/§4.3)
//   ptt_o        an hnap_board_top: Port ptt_ext (G15) nur mit PTT_EXT_G15 = 1, gpio_ctl[0] (T10) nur mit PTT_GPIO_CTL0 = 1
//
// Parameter: HNAP_DBG und VERSION wie hnap_top; alle ROM-Dateinamen bleiben die Vorgaben von hnap_top (blosse
// Dateinamen) - das Bauskript traegt die Dateien als "Memory File" in das Projekt ein (ARCH §6, PLAN AP-41).
//
// NG (HNAP-NG Stufe A, Stand M1; ng/fpga/einbau_plan.md §4, ng/fpga/einbau_m1.md): die Huelle instanziiert ng_top
// (ng/rtl/ng_top.v = hnap_top mit dem NG-Sendeweg und der NG-Registerkarte) statt hnap_top. Modulname hnap_top_bd,
// Instanzname u_top und alle Anschluesse bleiben, damit create_bd.tcl (Modulreferenz hnap_top_bd) und die
// CDC-Ausnahmen der XDC (Muster */u_top/...) unveraendert gelten. VERSION-Vorgabe 0x0002_0000 (ng_regs.yaml).
// Im Text oben steht hnap_top fuer ng_top.
// C1 (HNAP-NG Stufe C, Meilenstein C1, Board-Bau C1.12, ng/fpga/einbau_plan_c.md §2.1 Nr. 10): VERSION-Vorgabe
// 0x0003_0000 wie ng_top/ng_core. Diese Vorgabe gilt im Block-Design (Modulreferenz, reports/hnap_config.txt) und
// überschreibt die von ng_top; mit 0x0002_0000 meldete der Bitstrom 2.0 und hnap_ng bricht beim Start ab
// (pl_c1_bitstrom verlangt VERSION >= 3.0 und FEATURES[7]). Sonst unverändert.
// C2 (HNAP-NG Stufe C, Meilenstein C2, Zusammenbau C2.11, ng/fpga/c2_naht.md §1 Nr. 4): VERSION-Vorgabe 0x0004_0000
// wie ng_top/ng_core (pl_c2_bitstrom verlangt VERSION >= 4.0 und FEATURES[8]). Die neuen Parameter von ng_top
// (TON_FILE = schlitz_ton.hex, NG_LDPC_H = 8) bleiben bei ihren Vorgaben. Sonst unverändert.
// C3 (HNAP-NG Stufe C, Meilenstein C3, Zusammenbau Stufe 1 C3.15, ng/fpga/c3_naht.md §0 Nr. 5, §18.2.1): VERSION-Vorgabe
// 0x0005_0000 wie ng_top/ng_core (hnap_ng des Stands C3 verlangt VERSION >= 5.0 und FEATURES[10]). Die Parameter von
// ng_top bleiben bei ihren Vorgaben (neu in C3: SWPERM_FILE = sw_perm3.hex, TON_RING_REGEL = 1). Sonst unverändert.
// C3 Stufe 2 (C3.17): die Vorgaben von ng_top sind jetzt TON_FILE = schlitz_ton4.hex, TON_RING_REGEL = 2; hier nichts
// geändert (die Parameter werden nicht überschrieben).
// C3 Stufe 3 (C3.19): ng_top ohne den alten Empfang, die alten Register und Sendekanäle; Vorgabe SYMTAB_FILE =
// symtab_ng4.hex. Portliste und Parameter dieser Hülle unverändert (FEATURES des Bitstroms 0x59B).
// C4 (Zusammenbau C4.14, ng/fpga/c4_naht.md): VERSION-Vorgabe 0x0006_0000 wie ng_core (FEATURES des Bitstroms 0x79B).
`timescale 1ns/1ps
`default_nettype none

module hnap_top_bd #(
    parameter        HNAP_DBG = 1,
    parameter [31:0] VERSION  = 32'h0006_0000       // NG: war 32'h0001_0040; C1: war 32'h0002_0000; C2: war 32'h0003_0000; C3: war 32'h0004_0000; C4: war 32'h0005_0000
) (
    (* X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF s_axi, ASSOCIATED_RESET rst_n, FREQ_HZ 100000000" *)
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK" *)
    input  wire        clk,
    (* X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rst_n RST" *)
    input  wire        rst_n,

    (* X_INTERFACE_PARAMETER = "PROTOCOL AXI4LITE, DATA_WIDTH 32, ADDR_WIDTH 18" *)
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWADDR" *)  input  wire [17:0] s_axi_awaddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWVALID" *) input  wire        s_axi_awvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi AWREADY" *) output wire        s_axi_awready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WDATA" *)   input  wire [31:0] s_axi_wdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WSTRB" *)   input  wire [3:0]  s_axi_wstrb,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WVALID" *)  input  wire        s_axi_wvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi WREADY" *)  output wire        s_axi_wready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BRESP" *)   output wire [1:0]  s_axi_bresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BVALID" *)  output wire        s_axi_bvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi BREADY" *)  input  wire        s_axi_bready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARADDR" *)  input  wire [17:0] s_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARVALID" *) input  wire        s_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi ARREADY" *) output wire        s_axi_arready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RDATA" *)   output wire [31:0] s_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RRESP" *)   output wire [1:0]  s_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RVALID" *)  output wire        s_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 s_axi RREADY" *)  input  wire        s_axi_rready,

    (* X_INTERFACE_PARAMETER = "SENSITIVITY LEVEL_HIGH" *)
    (* X_INTERFACE_INFO = "xilinx.com:signal:interrupt:1.0 irq_o INTERRUPT" *)
    output wire        irq_o,

    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 l_clk CLK" *)
    input  wire        l_clk,
    // Datenleitungen ohne Schnittstelle: sonst buendelt Vivado sie zu ADI-fifo_wr-Schnittstellen (IP_Flow 19-5462)
    (* X_INTERFACE_IGNORE = "true" *) input  wire        adc_valid_i0,
    (* X_INTERFACE_IGNORE = "true" *) input  wire [15:0] adc_data_i0,
    (* X_INTERFACE_IGNORE = "true" *) input  wire [15:0] adc_data_q0,
    (* X_INTERFACE_IGNORE = "true" *) input  wire        dac_valid_i0,
    (* X_INTERFACE_IGNORE = "true" *) output wire [15:0] dac_data_i0,
    (* X_INTERFACE_IGNORE = "true" *) output wire [15:0] dac_data_q0,
    (* X_INTERFACE_IGNORE = "true" *) output wire        ptt_o
);
    ng_top #(                                       // NG: ng_top statt hnap_top
        .HNAP_DBG(HNAP_DBG), .VERSION(VERSION)
    ) u_top (
        .clk(clk), .rst_n(rst_n),
        .s_axi_awaddr(s_axi_awaddr), .s_axi_awvalid(s_axi_awvalid), .s_axi_awready(s_axi_awready),
        .s_axi_wdata(s_axi_wdata), .s_axi_wstrb(s_axi_wstrb), .s_axi_wvalid(s_axi_wvalid),
        .s_axi_wready(s_axi_wready), .s_axi_bresp(s_axi_bresp), .s_axi_bvalid(s_axi_bvalid),
        .s_axi_bready(s_axi_bready), .s_axi_araddr(s_axi_araddr), .s_axi_arvalid(s_axi_arvalid),
        .s_axi_arready(s_axi_arready), .s_axi_rdata(s_axi_rdata), .s_axi_rresp(s_axi_rresp),
        .s_axi_rvalid(s_axi_rvalid), .s_axi_rready(s_axi_rready), .irq_o(irq_o),
        .l_clk(l_clk), .adc_valid(adc_valid_i0), .adc_data_i(adc_data_i0), .adc_data_q(adc_data_q0),
        .dac_valid(dac_valid_i0), .dac_data_i(dac_data_i0), .dac_data_q(dac_data_q0),
        .ptt_o(ptt_o)
    );
endmodule

`default_nettype wire
