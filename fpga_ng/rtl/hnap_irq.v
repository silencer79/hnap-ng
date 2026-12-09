// hnap_irq.v - Interruptquellen sammeln (AP-31, ARCH §6.2, §8.2 IRQ_STATUS/IRQ_ENABLE)
//
// status ist ein W1C-Register mit Hardware-Vorrang:
//     status <= (status & ~w1c) | irq_src
// Trifft das Loeschen (w1c) im selben Takt ein wie ein neues Ereignis (irq_src), bleibt
// das Bit gesetzt - kein Ereignis geht verloren. irq_src darf Puls (ein Takt) oder Pegel
// sein; eine Pegelquelle setzt das Bit nach jedem Loeschen sofort wieder.
// irq_o (Pegel, registriert) = ODER ueber (status & enable); ein Takt nach status.
`timescale 1ns/1ps
`default_nettype none

module hnap_irq #(
    parameter W = 16
) (
    input  wire         clk,
    input  wire         rst,        // synchron, aktiv 1
    input  wire [W-1:0] irq_src,    // Setzen (Vorrang)
    input  wire [W-1:0] w1c,        // Loeschmaske, ein Takt
    input  wire [W-1:0] enable,
    output wire [W-1:0] status,
    output reg          irq_o
);
    reg [W-1:0] status_r;

    assign status = status_r;

    always @(posedge clk) begin
        if (rst) begin
            status_r <= {W{1'b0}};
            irq_o    <= 1'b0;
        end else begin
            status_r <= (status_r & ~w1c) | irq_src;
            irq_o    <= |(status_r & enable);
        end
    end
endmodule

`default_nettype wire
