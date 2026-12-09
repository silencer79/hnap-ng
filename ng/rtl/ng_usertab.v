// ng_usertab.v - USERTAB: Nutzertabelle der BS (Kopie von fpga/rtl/hnap_usertab.v, AP-31, ARCH §8.1, §6.5)
// NG: Feldbreiten nach ng/rtl/ng_regs.yaml (einbau_plan.md §1.5): ul_stufe 4 bit statt ul_mcs 3 bit.
//
// 16 Eintraege: [0] valid, [4:1] ul_stufe (beide RW), [5] ctx_valid (RO, aus hnap_ctx_ram).      // NG: war [3:1], [4]
// Port A (AXI-Lite-Seite): Schreiben mit a_we (nur Byte 0 traegt Daten), a_rdata
//   kombinatorisch zum Eintrag a_addr.
// Abfrage der Empfangskette: q_user -> q_valid, q_stufe kombinatorisch (UL-Stufe zum Slotende,
//   wie H/phy/phy_bs.c:323); valid_vec gibt alle 16 valid-Bits aus.
`timescale 1ns/1ps
`default_nettype none

module ng_usertab (
    input  wire        clk,
    input  wire        rst,         // synchron, aktiv 1: alle Eintraege 0
    input  wire        a_we,
    input  wire [3:0]  a_addr,
    input  wire [4:0]  a_wdata,     // NG: {ul_stufe[3:0], valid} (war [3:0] = {ul_mcs[2:0], valid})
    output wire [5:0]  a_rdata,     // NG: {ctx_valid, ul_stufe[3:0], valid} (war [4:0])
    input  wire [15:0] ctx_valid,
    input  wire [3:0]  q_user,
    output wire        q_valid,
    output wire [3:0]  q_stufe,     // NG: war q_mcs[2:0]
    output wire [15:0] valid_vec
);
    reg [15:0] valid_r;
    reg [63:0] stufe_r;             // NG: 16 x 4 bit (war mcs_r 16 x 3 bit)

    wire [5:0] a_pos = {a_addr, 2'b00};                             // NG: 4 * a_addr (war 3 * a_addr)
    wire [5:0] q_pos = {q_user, 2'b00};                             // NG: 4 * q_user

    assign a_rdata   = {ctx_valid[a_addr], stufe_r[a_pos +: 4], valid_r[a_addr]};       // NG: 4 bit
    assign q_valid   = valid_r[q_user];
    assign q_stufe   = stufe_r[q_pos +: 4];                         // NG: 4 bit
    assign valid_vec = valid_r;

    always @(posedge clk) begin
        if (rst) begin
            valid_r <= 16'd0;
            stufe_r <= 64'd0;                                       // NG: Breite
        end else if (a_we) begin
            valid_r[a_addr] <= a_wdata[0];
            stufe_r[a_pos +: 4] <= a_wdata[4:1];                    // NG: 4 bit
        end
    end
endmodule

`default_nettype wire
