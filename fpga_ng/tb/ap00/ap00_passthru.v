// ap00_passthru.v - Beispielmodul fuer AP-00 (Rundlauf und lint.sh-Probe)
//
// Strobe-getaktete Durchreiche nach dem Kern-Vertrag (ARCH §4.2): ein mit in_valid
// uebernommenes Wort wird beim naechsten smp_stb unveraendert ausgegeben (out_valid fuer
// einen Takt). Voraussetzung: hoechstens ein Wort je Abtastwert. Trifft ein zweites Wort
// ein, bevor das erste ausgegeben ist, setzt das Modul overrun (bleibt bis rst).
// Kein Bestandteil der HNAP-PHY; synthesefaehiges Verilog-2001 als Lint-Beispiel.
`timescale 1ns/1ps
`default_nettype none

module ap00_passthru #(
    parameter W = 8
) (
    input  wire         clk,
    input  wire         rst,
    input  wire         smp_stb,
    input  wire         in_valid,
    input  wire [W-1:0] in_data,
    output reg          out_valid,
    output reg  [W-1:0] out_data,
    output reg          overrun
);
    reg         hold_vld_r;
    reg [W-1:0] hold_r;

    always @(posedge clk) begin
        if (rst) begin
            hold_vld_r <= 1'b0;
            hold_r     <= {W{1'b0}};
            out_valid  <= 1'b0;
            out_data   <= {W{1'b0}};
            overrun    <= 1'b0;
        end else begin
            out_valid <= 1'b0;
            if (smp_stb && hold_vld_r) begin
                out_valid  <= 1'b1;
                out_data   <= hold_r;
                hold_vld_r <= 1'b0;
            end
            if (in_valid) begin
                if (hold_vld_r && !smp_stb)
                    overrun <= 1'b1;
                hold_vld_r <= 1'b1;
                hold_r     <= in_data;
            end
        end
    end
endmodule

`default_nettype wire
