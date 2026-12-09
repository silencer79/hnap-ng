// ng_ldpc_dec_ram.v - einfacher Zweiport-Speicher mit Ausgangsregister für den LDPC-Decoder von HNAP-NG
//
// Ein Schreibport, ein Leseport, ein Takt. So geschrieben, dass Vivado einen Blockspeicher mit Ausgangsregister
// erkennt (wie ng_ldpc_rom.v): re = 1 im Takt T -> rdata zeigt ab Takt T + 2 das Wort an raddr und hält es, bis eine
// neue Leseanforderung durchläuft. Gelesen wird der alte Inhalt (Lesen und Schreiben derselben Adresse im selben
// Takt kommt im Decoder nicht vor, siehe ng_ldpc_dec_core.v). Kein Reset; Inhalt nach dem Einschalten unbestimmt.
//
// Verwendung in ng_ldpc_dec_core: Softwertspeicher 4 Bänke zu 4096 x 9 (je 1 RAMB36), Nachrichtenspeicher
// 2048 x 144 (8 RAMB36).
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_ram #(
    parameter AW = 12,                      // Adressbreite, Tiefe 2^AW
    parameter DW = 9                        // Wortbreite
) (
    input  wire          clk,
    input  wire          we,
    input  wire [AW-1:0] waddr,
    input  wire [DW-1:0] wdata,
    input  wire          re,
    input  wire [AW-1:0] raddr,
    output reg  [DW-1:0] rdata
);
    (* ram_style = "block" *)
    reg [DW-1:0] mem [0:(1<<AW)-1];
    reg [DW-1:0] r1;

    always @(posedge clk) begin
        if (we)
            mem[waddr] <= wdata;
    end

    always @(posedge clk) begin
        if (re)
            r1 <= mem[raddr];
        rdata <= r1;
    end
endmodule

`default_nettype wire
