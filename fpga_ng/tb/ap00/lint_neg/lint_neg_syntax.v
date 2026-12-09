// Negativprobe fuer lint.sh: Syntaxfehler, alle drei Stufen muessen ablehnen.
`timescale 1ns/1ps
`default_nettype none

module lint_neg_syntax (
    input  wire clk,
    input  wire d,
    output reg  q
);
    always @(posedge clk)
        q <= d
endmodule

`default_nettype wire
