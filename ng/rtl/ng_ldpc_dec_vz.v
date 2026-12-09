// ng_ldpc_dec_vz.v - einstellbare Verzögerung (Schieberegister mit wählbarem Abgriff) für den LDPC-Decoder von HNAP-NG
//
// dout im Takt T + sel + 2 = din im Takt T (sel = 0 ... 31: Verzögerung 2 ... 33 Takte). Je Bit ein Schieberegister
// mit 32 Stufen und wählbarem Abgriff (Vivado: SRLC32E), dahinter ein Register. Kein Reset: der Inhalt ist nur
// Nutzlast; ob ein Wert gilt, führt ng_ldpc_dec_core in einer eigenen, löschbaren Kette. sel darf sich nur ändern,
// wenn keine gültigen Werte unterwegs sind (im Decoder: am Schichtanfang, nachdem die vorige Schicht ausgelaufen ist).
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_vz #(
    parameter W = 8                         // Wortbreite
) (
    input  wire         clk,
    input  wire [4:0]   sel,
    input  wire [W-1:0] din,
    output reg  [W-1:0] dout
);
    wire [W-1:0] abgriff;
    genvar i;
    generate
        for (i = 0; i < W; i = i + 1) begin : g_bit
            reg [31:0] sr;
            always @(posedge clk)
                sr <= {sr[30:0], din[i]};
            assign abgriff[i] = sr[sel];
        end
    endgenerate

    always @(posedge clk)
        dout <= abgriff;
endmodule

`default_nettype wire
