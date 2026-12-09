// hnap_txmem.v - TXMEM: Transportbloecke der Sendekette (AP-31, ARCH §8.1, §8.4)
//
// 1024 Worte x 32 bit (ein RAMB36), zwei Ports:
//   Port A (AXI-Lite-Seite, aus hnap_axil_regs): Wortadresse a_addr = Fensteroffset/4,
//       byteweises Schreiben (a_we = WSTRB), Lesen mit Latenz 1.
//   Port B (Sendekette, nur lesen): Byte b_idx des Transportblocks (Paritaet b_par,
//       Slot b_slot), Latenz 1: b_valid/b_byte einen Takt nach b_en.
// Lage (ARCH §8.1): Fensteroffset = Paritaet*0x800 + Slot*0x200; Byte i des Blocks steht
// in den Bits [8*(i mod 4)+7 : 8*(i mod 4)] von Wort i/4 (Little-Endian, Byte 0 unten).
// Wortadresse also {par, slot[1:0], i[8:2]}; je Slot 512 Bytes Platz (groesster Block
// 282 Bytes, MCS 5). Kein Reset des Inhalts (Block-RAM).
`timescale 1ns/1ps
`default_nettype none

module hnap_txmem (
    input  wire        clk,
    // Port A
    input  wire        a_en,
    input  wire [3:0]  a_we,
    input  wire [9:0]  a_addr,
    input  wire [31:0] a_wdata,
    output reg  [31:0] a_rdata,
    // Port B
    input  wire        b_en,
    input  wire        b_par,
    input  wire [1:0]  b_slot,
    input  wire [8:0]  b_idx,
    output reg         b_valid,
    output wire [7:0]  b_byte
);
    reg [31:0] mem [0:1023];
    reg [31:0] b_word_r;
    reg [1:0]  b_sel_r;

    wire [9:0] b_addr = {b_par, b_slot, b_idx[8:2]};

    always @(posedge clk) begin
        if (a_en) begin
            if (a_we[0]) mem[a_addr][7:0]   <= a_wdata[7:0];
            if (a_we[1]) mem[a_addr][15:8]  <= a_wdata[15:8];
            if (a_we[2]) mem[a_addr][23:16] <= a_wdata[23:16];
            if (a_we[3]) mem[a_addr][31:24] <= a_wdata[31:24];
            a_rdata <= mem[a_addr];
        end
    end

    always @(posedge clk) begin
        if (b_en) begin
            b_word_r <= mem[b_addr];
            b_sel_r  <= b_idx[1:0];
        end
        b_valid <= b_en;
    end

    assign b_byte = (b_sel_r == 2'd0) ? b_word_r[7:0]   :
                    (b_sel_r == 2'd1) ? b_word_r[15:8]  :
                    (b_sel_r == 2'd2) ? b_word_r[23:16] :
                                        b_word_r[31:24];

    initial b_valid = 1'b0;
endmodule

`default_nettype wire
