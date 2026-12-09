// hnap_rx_ringbuf.v - Ringpuffer der letzten 256 Rohabtastwerte (AP-19, ARCH §5.4/§6.5)
//
// Bitgenaue Nachbildung von model/hnap_fxp/ringbuf.py (RingBuf.write; docs/abweichungen/apm1.md A6):
//   Schreiben mit smp_stb an die Adresse t_abs[7:0]: mem[t_abs & 0xff] = {in_i, in_q} (s16.15, roh,
//   vor dem NCO). t_wr = t_abs + 1 = Index des naechsten zu schreibenden Abtastwerts (nach Reset 0).
//   Lesen wahlfrei: rd_addr -> rd_i/rd_q einen Takt spaeter. Faellt ein Schreiben auf dieselbe
//   Adresse in den Lesetakt, erscheint der ALTE Inhalt (read-first); t_wr zeigt im selben Takt noch
//   den alten Stand, sodass die Gueltigkeitspruefung des Laders (hnap_rx_load) dazu passt.
// Der Speicherinhalt wird vom Reset nicht geloescht (RAM); Anfangswert 0 wie im Model.
// TW = Breite des Abtastindex (Model: 32 bit; hnap_timebase liefert t_abs[47:0], davon die unteren TW).
`timescale 1ns/1ps
`default_nettype none

module hnap_rx_ringbuf #(
    parameter TW = 32                       // Breite von t_abs, >= 9
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               smp_stb,
    input  wire [TW-1:0]      t_abs,        // Index des Abtastwerts an in_i/in_q
    input  wire signed [15:0] in_i,
    input  wire signed [15:0] in_q,
    input  wire [7:0]         rd_addr,
    output wire signed [15:0] rd_i,
    output wire signed [15:0] rd_q,
    output reg  [TW-1:0]      t_wr
);
    reg [31:0] mem [0:255];
    reg [31:0] rd_r;
    integer    k;

    initial begin
        for (k = 0; k < 256; k = k + 1)
            mem[k] = 32'd0;
        rd_r = 32'd0;
    end

    always @(posedge clk) begin
        if (smp_stb)
            mem[t_abs[7:0]] <= {in_i, in_q};
        rd_r <= mem[rd_addr];
    end

    assign rd_i = $signed(rd_r[31:16]);
    assign rd_q = $signed(rd_r[15:0]);

    always @(posedge clk) begin
        if (rst)
            t_wr <= {TW{1'b0}};
        else if (smp_stb)
            t_wr <= t_abs + {{(TW-1){1'b0}}, 1'b1};
    end
endmodule

`default_nettype wire
