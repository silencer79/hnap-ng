// hnap_preamble_rom.v - Praeambel-Abtastwerte S0a / S0b / S1 als ROM (AP-21, ARCH §6.4)
//
// Inhalt: rtl/rom/preamble_i16.hex (AP-01), 204 Worte {I16, Q16} = trunc0(8196 * x), exakt gleich
// den S0a/S0b/S1-Datensaetzen von REF/vectors/*/s7_time_i16.txt (tb/ap01, tb/apm1).
//   Adresse = t * 68 + n,  t = 0 S0a (s0[(n + 56) % 64]), 1 S0b (s0[(n + 60) % 64]), 2 S1 (CP + s1),
//   n = 0...67 = Abtastwert im Symbol (L/src/multichannel/src/ofdmframegen.c:237-272).
// Die Praeambeln werden ohne IFFT ausgegeben; die Verschiebungen 56/60 und der CP stecken im Inhalt.
//
// Schnittstelle: en = 1 uebernimmt (t, n); einen Takt spaeter stehen i/q und bleiben bis zum
// naechsten en. t = 3 oder n > 67 liefern 0 (kein Zugriff ausserhalb der 204 Worte). Kein Reset
// (reiner Lesespeicher mit Ausgangsregister).
`timescale 1ns/1ps
`default_nettype none

module hnap_preamble_rom #(
    parameter ROM_FILE = "preamble_i16.hex"
) (
    input  wire               clk,
    input  wire               en,
    input  wire [1:0]         t,
    input  wire [6:0]         n,
    output wire signed [15:0] i,
    output wire signed [15:0] q
);
    reg [31:0] rom [0:203];
    reg [31:0] q_r;

    initial $readmemh(ROM_FILE, rom);

    // t * 68 = t * 64 + t * 4
    wire [7:0] addr   = {t, 6'd0} + {4'd0, t, 2'd0} + {1'b0, n};
    wire       in_rng = (t != 2'd3) && (n <= 7'd67);

    always @(posedge clk) begin
        if (en)
            q_r <= in_rng ? rom[addr] : 32'd0;
    end

    assign i = q_r[31:16];
    assign q = q_r[15:0];
endmodule

`default_nettype wire
