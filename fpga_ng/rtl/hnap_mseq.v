// hnap_mseq.v - m-Sequenz-Generator nach liquid msequence (AP-10, ARCH §6.3)
//
// Nachgebildet ist msequence_advance (liquid-dsp/src/sequence/src/msequence.c:166-177):
//     b = parity(v & g);  v = ((v << 1) | b) & (2^m - 1);  Ausgabe b
// mit Startzustand v = a. Pilot-PN der Referenz: msequence_create_default(8), d. h.
// m = 8, g = 0x8E, a = 0x80, Periode 255 (msequence.c:51; ofdmframegen.c:168,
// ofdmframesync.c:255). Pruefdatei REF/vectors/tables/pilot_pn.txt (510 bit ab Reset).
//
// Schnittstelle:
//   pn_bit   das Bit, das der NAECHSTE Aufruf von msequence_advance liefert
//            (kombinatorisch aus dem Zustand, jederzeit gueltig).
//   advance  uebernimmt pn_bit dieses Takts als verbraucht und schaltet weiter.
//            Der Verbraucher liest also pn_bit im selben Takt, in dem er advance setzt.
//   reset    Zustand auf A (wie msequence_reset bzw. ofdmframegen_reset); Vorrang vor
//            advance. rst wirkt genauso.
// Ein Bit je Takt moeglich. Mit Abnahme-Vektoren geprueft ist nur M = 8, G = 0x8E,
// A = 0x80 (tb/ap10); M ist auf 2..15 begrenzt wie die Tabelle msequence_default.
`timescale 1ns/1ps
`default_nettype none

module hnap_mseq #(
    parameter         M = 8,            // Registerlaenge, 2..15
    parameter [M-1:0] G = 8'h8E,        // Generatorpolynom (Maske der Rueckkopplung)
    parameter [M-1:0] A = 8'h80         // Startzustand
) (
    input  wire clk,
    input  wire rst,                    // synchron, aktiv 1
    input  wire reset,
    input  wire advance,
    output wire pn_bit
);
    reg [M-1:0] v_r;

    assign pn_bit = ^(v_r & G);         // liquid_bdotprod(v, g)

    always @(posedge clk) begin
        if (rst || reset)
            v_r <= A;
        else if (advance)
            v_r <= {v_r[M-2:0], pn_bit};
    end
endmodule

`default_nettype wire
