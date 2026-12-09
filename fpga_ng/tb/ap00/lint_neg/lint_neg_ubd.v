// Negativprobe fuer lint.sh: Benutzung vor Deklaration (D08 §8.1).
// iverilog 12 und Verilator 5.020 lassen das durch, xvlog bricht ab (VRFC 10-3380).
`timescale 1ns/1ps
`default_nettype none

module lint_neg_ubd (
    input  wire clk,
    input  wire d,
    output reg  q
);
    always @(posedge clk)
        q <= late_w;

    wire late_w;
    assign late_w = d;
endmodule

`default_nettype wire
