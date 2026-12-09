// Negativprobe fuer lint.sh: Breitenfehler, den nur "verilator -Wall" meldet.
`timescale 1ns/1ps
`default_nettype none

module lint_neg_width (
    input  wire       clk,
    input  wire [7:0] d,
    output reg  [3:0] q
);
    always @(posedge clk)
        q <= d;
endmodule

`default_nettype wire
