// hnap_scrambler.v - Scrambler/Descrambler der Referenz (liquid scramble_data), byte-seriell
// (AP-10; benutzt von hnap_tx_coder und hnap_descr_crc, ARCH §6.4/§6.6)
//
// Kein LFSR: Byte i eines Blocks wird mit der festen Maske {B4, 6A, 8B, C5}[i mod 4]
// verknuepft (liquid-dsp/src/random/src/scramble.c:33-53, liquid.internal.h:1830-1833;
// Pruefdatei REF/vectors/tables/scramble_mask.txt). unscramble_data ist dieselbe
// Operation (scramble.c:55-60), das Modul dient also beiden Richtungen.
// Die Referenz wendet es nur auf DLCTRL (6 Bytes) und Sync-Info (3 Bytes) an
// (HNAP phy/phy_bs.c:141,243; phy/phy_ue.c:201,339); fuer alle anderen Kanaele en = 0.
//
// Schnittstelle (ein Byte je Takt moeglich):
//   init      Byteposition auf 0. Zusammen mit in_valid: das Byte dieses Takts ist
//             Byte 0 eines neuen Blocks.
//   en        1: Maske anwenden, 0: Byte unveraendert durchreichen. Die Byteposition
//             zaehlt in beiden Faellen mit jedem in_valid weiter.
//   out_valid/out_byte  Registerausgang, Latenz 1 Takt, valid wird durchgereicht.
`timescale 1ns/1ps
`default_nettype none

module hnap_scrambler (
    input  wire       clk,
    input  wire       rst,          // synchron, aktiv 1
    input  wire       init,
    input  wire       en,
    input  wire       in_valid,
    input  wire [7:0] in_byte,
    output reg        out_valid,
    output reg  [7:0] out_byte
);
    localparam [7:0] MASK0 = 8'hB4;     // LIQUID_SCRAMBLE_MASK0..3
    localparam [7:0] MASK1 = 8'h6A;
    localparam [7:0] MASK2 = 8'h8B;
    localparam [7:0] MASK3 = 8'hC5;

    reg  [1:0] pos_r;                   // Byteposition mod 4
    wire [1:0] pos_cur = init ? 2'd0 : pos_r;
    reg  [7:0] mask;

    always @* begin
        case (pos_cur)
            2'd0:    mask = MASK0;
            2'd1:    mask = MASK1;
            2'd2:    mask = MASK2;
            default: mask = MASK3;
        endcase
    end

    always @(posedge clk) begin
        if (rst) begin
            pos_r     <= 2'd0;
            out_valid <= 1'b0;
            out_byte  <= 8'h00;
        end else begin
            out_valid <= in_valid;
            if (in_valid) begin
                out_byte <= en ? (in_byte ^ mask) : in_byte;
                pos_r    <= pos_cur + 2'd1;
            end else if (init) begin
                pos_r    <= 2'd0;
            end
        end
    end
endmodule

`default_nettype wire
