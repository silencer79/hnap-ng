// tb_ap40_top.v - Testbench-Huelle AP-40, Betrieb mit Plattformrand: NI hnap_top-Instanzen (1 oder 2)
//
// Die Stimuli kommen aus dem C++-Rahmen (tb/ap40/ap40_main.cpp, Verilator): clk (FCLK0), l_clk (gemeinsam fuer
// beide Instanzen), je Instanz AXI4-Lite (Software), adc_valid/adc_data (2,048 MS/s, Kanalmodell
// tb/common/chan_model.*), dac_valid. Ausgaenge: dac_data, ptt, irq. Die d_*-Ausgaenge sind reine Beobachtung (hierarchisch
// gelesen, fuer Ereigniszeitpunkte, Budget- und Fehlerzaehlung); bewertet wird in ap40_check.py.
// Alle Vektor-Ports sind je Instanz k gepackt: Feld [W*k +: W].
// ROM-Dateien: Arbeitsverzeichnis des Laufs ist rtl/rom/ (bloss Dateinamen, Vorgaben der RTL-Parameter); seit
// Stufe 4 liegen dort auch die Sendeformat-ROMs FMT_M1 (tools/gen_roms.py, ARCH §17 W1 erledigt).
`timescale 1ns/1ps
`default_nettype none
/* verilator lint_off UNUSEDSIGNAL */

module tb_ap40_top #(
    parameter NI       = 2,
    parameter HNAP_DBG = 1
) (
    input  wire        clk,
    input  wire        lclk,
    input  wire [1:0]  rst,
    // AXI4-Lite je Instanz
    input  wire [35:0] awaddr,
    input  wire [1:0]  awvalid,
    output wire [1:0]  awready,
    input  wire [63:0] wdata,
    input  wire [7:0]  wstrb,
    input  wire [1:0]  wvalid,
    output wire [1:0]  wready,
    output wire [3:0]  bresp,
    output wire [1:0]  bvalid,
    input  wire [1:0]  bready,
    input  wire [35:0] araddr,
    input  wire [1:0]  arvalid,
    output wire [1:0]  arready,
    output wire [63:0] rdata,
    output wire [3:0]  rresp,
    output wire [1:0]  rvalid,
    input  wire [1:0]  rready,
    output wire [1:0]  irq,
    // axi_ad9361-Seite (l_clk)
    input  wire [1:0]  adc_valid,
    input  wire [31:0] adc_i,
    input  wire [31:0] adc_q,
    input  wire [1:0]  dac_valid,
    output wire [31:0] dac_i,
    output wire [31:0] dac_q,
    output wire [1:0]  ptt,
    // Beobachtung der 256-kS/s-Stroeme am Kern (Messung von Laufzeit und Pegel)
    output wire [1:0]  tx_stb,
    output wire [31:0] tx_i,
    output wire [31:0] tx_q,
    output wire [1:0]  d_ant_stb,
    output wire [31:0] d_ant_i,
    output wire [31:0] d_ant_q,
    // Beobachtung
    output wire [1:0]  d_tb_stb,
    output wire [63:0] d_t_abs,         // t_abs[31:0]
    output wire [31:0] d_tx_frame,
    output wire [5:0]  d_tx_sf,
    output wire [11:0] d_tx_sym,
    output wire [13:0] d_tx_smp,
    output wire [31:0] d_rx_frame,
    output wire [5:0]  d_rx_sf,
    output wire [11:0] d_rx_sym,
    output wire [1:0]  d_ev_sync_gain,
    output wire [1:0]  d_ev_sync_loss,
    output wire [1:0]  d_ev_rach,
    output wire [1:0]  d_ev_dlctrl,
    output wire [1:0]  d_epoch_pl,      // Epochenbefehl des PL-Sync
    output wire [63:0] d_epoch_t,
    output wire [1:0]  d_ctx_cmd,
    output wire [11:0] d_err_in,        // err_in[7:2] je Instanz
    output wire [1:0]  d_rxq_ovf,
    output wire [15:0] d_tx_errvec,     // hnap_tx_ctl err_vec je Instanz
    output wire [1:0]  d_ptt_state,
    output wire [1:0]  d_tx_jump_big,
    output wire [1:0]  d_tb_lost,
    output wire [41:0] d_thr_det,       // lineare Schwellen an hnap_sync (aus SYNC_THR), je 21 bit
    output wire [41:0] d_thr_sync
);
    genvar k;
    generate
        for (k = 0; k < 2; k = k + 1) begin : g
            if (k < NI) begin : on
                hnap_top #(
                    .HNAP_DBG(HNAP_DBG)
                ) t (
                    .clk(clk), .rst_n(!rst[k]),
                    .s_axi_awaddr(awaddr[18*k +: 18]), .s_axi_awvalid(awvalid[k]), .s_axi_awready(awready[k]),
                    .s_axi_wdata(wdata[32*k +: 32]), .s_axi_wstrb(wstrb[4*k +: 4]), .s_axi_wvalid(wvalid[k]),
                    .s_axi_wready(wready[k]), .s_axi_bresp(bresp[2*k +: 2]), .s_axi_bvalid(bvalid[k]),
                    .s_axi_bready(bready[k]), .s_axi_araddr(araddr[18*k +: 18]), .s_axi_arvalid(arvalid[k]),
                    .s_axi_arready(arready[k]), .s_axi_rdata(rdata[32*k +: 32]), .s_axi_rresp(rresp[2*k +: 2]),
                    .s_axi_rvalid(rvalid[k]), .s_axi_rready(rready[k]), .irq_o(irq[k]),
                    .l_clk(lclk), .adc_valid(adc_valid[k]), .adc_data_i(adc_i[16*k +: 16]),
                    .adc_data_q(adc_q[16*k +: 16]), .dac_valid(dac_valid[k]), .dac_data_i(dac_i[16*k +: 16]),
                    .dac_data_q(dac_q[16*k +: 16]), .ptt_o(ptt[k])
                );
                assign tx_stb[k]            = t.core_tx_stb;
                assign tx_i[16*k +: 16]     = t.core_tx_i;
                assign tx_q[16*k +: 16]     = t.core_tx_q;
                assign d_ant_stb[k]         = t.ant_stb;
                assign d_ant_i[16*k +: 16]  = t.ant_i;
                assign d_ant_q[16*k +: 16]  = t.ant_q;
                assign d_tb_stb[k]          = t.u_core.tb_stb;
                assign d_t_abs[32*k +: 32]  = t.u_core.t_abs[31:0];
                assign d_tx_frame[16*k +: 16] = t.u_core.tx_frame;
                assign d_tx_sf[3*k +: 3]    = t.u_core.tx_sf;
                assign d_tx_sym[6*k +: 6]   = t.u_core.tx_sym;
                assign d_tx_smp[7*k +: 7]   = t.u_core.u_tb.tx_smp;
                assign d_rx_frame[16*k +: 16] = t.u_core.rx_frame;
                assign d_rx_sf[3*k +: 3]    = t.u_core.rx_sf;
                assign d_rx_sym[6*k +: 6]   = t.u_core.rx_sym;
                assign d_ev_sync_gain[k]    = t.u_core.ev_sync_gain;
                assign d_ev_sync_loss[k]    = t.u_core.ev_sync_loss;
                assign d_ev_rach[k]         = t.u_core.ev_rach;
                assign d_ev_dlctrl[k]       = t.u_core.ue_dlctrl_stb;
                assign d_epoch_pl[k]        = t.u_core.rxc_epoch_stb;
                assign d_epoch_t[32*k +: 32] = t.u_core.rxc_epoch_t[31:0];
                assign d_ctx_cmd[k]         = t.u_core.ctx_cmd_stb;
                assign d_err_in[6*k +: 6]   = t.u_core.err_in;
                assign d_rxq_ovf[k]         = t.u_core.rxq_ovf;
                assign d_tx_errvec[8*k +: 8] = t.u_core.u_tx.err_vec;
                assign d_ptt_state[k]       = t.u_core.ptt_state;
                assign d_tx_jump_big[k]     = t.u_core.tx_jump_big;
                assign d_tb_lost[k]         = t.u_core.tb_lost;
                assign d_thr_det[21*k +: 21] = t.u_core.thr_det_r;
                assign d_thr_sync[21*k +: 21] = t.u_core.thr_sync_r;
            end else begin : off
                assign awready[k] = 1'b0;
                assign wready[k] = 1'b0;
                assign bresp[2*k +: 2] = 2'b00;
                assign bvalid[k] = 1'b0;
                assign arready[k] = 1'b0;
                assign rdata[32*k +: 32] = 32'd0;
                assign rresp[2*k +: 2] = 2'b00;
                assign rvalid[k] = 1'b0;
                assign irq[k] = 1'b0;
                assign tx_stb[k] = 1'b0;
                assign tx_i[16*k +: 16] = 16'd0;
                assign tx_q[16*k +: 16] = 16'd0;
                assign dac_i[16*k +: 16] = 16'd0;
                assign dac_q[16*k +: 16] = 16'd0;
                assign d_ant_stb[k] = 1'b0;
                assign d_ant_i[16*k +: 16] = 16'd0;
                assign d_ant_q[16*k +: 16] = 16'd0;
                assign ptt[k] = 1'b0;
                assign d_tb_stb[k] = 1'b0;
                assign d_t_abs[32*k +: 32] = 32'd0;
                assign d_tx_frame[16*k +: 16] = 16'd0;
                assign d_tx_sf[3*k +: 3] = 3'd0;
                assign d_tx_sym[6*k +: 6] = 6'd0;
                assign d_tx_smp[7*k +: 7] = 7'd0;
                assign d_rx_frame[16*k +: 16] = 16'd0;
                assign d_rx_sf[3*k +: 3] = 3'd0;
                assign d_rx_sym[6*k +: 6] = 6'd0;
                assign d_ev_sync_gain[k] = 1'b0;
                assign d_ev_sync_loss[k] = 1'b0;
                assign d_ev_rach[k] = 1'b0;
                assign d_ev_dlctrl[k] = 1'b0;
                assign d_epoch_pl[k] = 1'b0;
                assign d_epoch_t[32*k +: 32] = 32'd0;
                assign d_ctx_cmd[k] = 1'b0;
                assign d_err_in[6*k +: 6] = 6'd0;
                assign d_rxq_ovf[k] = 1'b0;
                assign d_tx_errvec[8*k +: 8] = 8'd0;
                assign d_ptt_state[k] = 1'b0;
                assign d_tx_jump_big[k] = 1'b0;
                assign d_tb_lost[k] = 1'b0;
                assign d_thr_det[21*k +: 21] = 21'd0;
                assign d_thr_sync[21*k +: 21] = 21'd0;
            end
        end
    endgenerate
endmodule

`default_nettype wire
