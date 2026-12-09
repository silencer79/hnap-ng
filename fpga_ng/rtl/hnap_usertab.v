// hnap_usertab.v - USERTAB: Nutzertabelle der BS (AP-31, ARCH §8.1, §6.5 hnap_slotctl)
//
// 16 Eintraege: [0] valid, [3:1] ul_mcs (beide RW), [4] ctx_valid (RO, aus hnap_ctx_ram).
// Port A (AXI-Lite-Seite): Schreiben mit a_we (nur Byte 0 traegt Daten), a_rdata
//   kombinatorisch zum Eintrag a_addr.
// Abfrage der Empfangskette: q_user -> q_valid, q_mcs kombinatorisch (UL-MCS zum Slotende,
//   wie H/phy/phy_bs.c:323); valid_vec gibt alle 16 valid-Bits aus.
`timescale 1ns/1ps
`default_nettype none

module hnap_usertab (
    input  wire        clk,
    input  wire        rst,         // synchron, aktiv 1: alle Eintraege 0
    input  wire        a_we,
    input  wire [3:0]  a_addr,
    input  wire [3:0]  a_wdata,     // {ul_mcs[2:0], valid}
    output wire [4:0]  a_rdata,     // {ctx_valid, ul_mcs[2:0], valid}
    input  wire [15:0] ctx_valid,
    input  wire [3:0]  q_user,
    output wire        q_valid,
    output wire [2:0]  q_mcs,
    output wire [15:0] valid_vec
);
    reg [15:0] valid_r;
    reg [47:0] mcs_r;               // 16 x 3 bit

    wire [5:0] a_pos = {1'b0, a_addr, 1'b0} + {2'b00, a_addr};     // 3 * a_addr
    wire [5:0] q_pos = {1'b0, q_user, 1'b0} + {2'b00, q_user};     // 3 * q_user

    assign a_rdata   = {ctx_valid[a_addr], mcs_r[a_pos +: 3], valid_r[a_addr]};
    assign q_valid   = valid_r[q_user];
    assign q_mcs     = mcs_r[q_pos +: 3];
    assign valid_vec = valid_r;

    always @(posedge clk) begin
        if (rst) begin
            valid_r <= 16'd0;
            mcs_r   <= 48'd0;
        end else if (a_we) begin
            valid_r[a_addr] <= a_wdata[0];
            mcs_r[a_pos +: 3] <= a_wdata[3:1];
        end
    end
endmodule

`default_nettype wire
