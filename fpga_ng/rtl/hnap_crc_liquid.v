// hnap_crc_liquid.v - CRC8 und CRC16 der Referenz (liquid-dsp), byte-seriell (AP-10, ARCH §6.3)
//
// Nachgebildet ist crc8_generate_key / crc16_generate_key aus
// liquid-dsp/src/fec/src/crc.c:251-293:
//     unsigned int key = ~0;                       // 32 bit, 0xFFFFFFFF
//     je Byte: key ^= b; 8x: mask = -(key & 1); key = (key >> 1) ^ (poly & mask);
//     Ergebnis (~key) & 0xff bzw. & 0xffff
// mit poly = bitgespiegeltes CRC8_POLY 0x07 = 0xE0 bzw. bitgespiegeltes CRC16_POLY
// 0x8005 = 0xA001 (liquid.internal.h:83-84). Das ist KEIN Standard-CRC mit Start
// 0xFF/0xFFFF: weil das Register 32 bit breit mit lauter Einsen startet, laufen in den
// ersten 24 (CRC8) bzw. 16 (CRC16) Bit-Schritten Einsen von oben in das CRC-Register
// (D01 §8.1 "Falle", ARCH §11 Nr. 1).
//
// Umsetzung: die Bits oberhalb des CRC-Registers haengen nicht von den Daten ab (Daten
// und Polynom wirken nur auf die unteren 8 bzw. 16 bit), sie sind allein eine Funktion
// der Zahl bereits verarbeiteter Bytes: Bit 8 (bzw. 16) des 32-bit-Registers ist beim
// Schritt t = 8*n + j (n = Byteindex ab 0) genau dann 1, wenn t <= 23 (bzw. t <= 15).
// Gespeichert werden deshalb nur das 8- und das 16-bit-Register und ein saettigender
// Bytezaehler; nachgeschoben wird eine 1 fuer die Bytes 0..2 (CRC8) bzw. 0..1 (CRC16),
// danach 0. Das ist fuer jede Nachrichtenlaenge identisch zum 32-bit-Register der
// Referenz (Nachweis: tb/ap10, Vergleich gegen die liquid-Bibliothek fuer Laengen 1..64).
//
// Schnittstelle (ein Byte je Takt moeglich, keine Wartezeiten):
//   init        Register auf den Startwert. Zusammen mit byte_valid: das Byte dieses
//               Takts ist das erste Byte einer neuen Nachricht (init hat Vorrang vor
//               dem alten Zustand, das Byte wird verarbeitet).
//   byte_valid  byte_data wird in beide CRCs eingerechnet.
//   crc8/crc16  Pruefwert ueber alle Bytes seit dem letzten init; gueltig ab dem Takt
//               nach dem letzten byte_valid (Registerausgang, Latenz 1 Takt).
// CRC16 steht in den Kanalbytes Big-Endian: vorletztes Byte = crc16[15:8], letztes
// Byte = crc16[7:0] (HNAP mac/mac_channels.c:116-119). Ohne Byte seit init: 0x00/0x0000.
`timescale 1ns/1ps
`default_nettype none

module hnap_crc_liquid (
    input  wire        clk,
    input  wire        rst,         // synchron, aktiv 1
    input  wire        init,
    input  wire        byte_valid,
    input  wire [7:0]  byte_data,
    output wire [7:0]  crc8,
    output wire [15:0] crc16
);
    localparam [7:0]  POLY8_REFL  = 8'hE0;     // 0x07 bitgespiegelt (crc.c:255)
    localparam [15:0] POLY16_REFL = 16'hA001;  // 0x8005 bitgespiegelt (crc.c:283)
    localparam [1:0]  FILL8_BYTES  = 2'd3;     // (32 - 8) / 8 Bytes mit nachgeschobenen Einsen
    localparam [1:0]  FILL16_BYTES = 2'd2;     // (32 - 16) / 8

    reg [7:0]  key8_r;      // untere 8 bit von key8 der Referenz
    reg [15:0] key16_r;     // untere 16 bit von key16 der Referenz
    reg [1:0]  nbyte_r;     // Zahl verarbeiteter Bytes, saettigt bei 3

    // ein Byte in key8: 8 Bit-Schritte, fill = nachgeschobenes Bit (Bit 8 der Referenz)
    function [7:0] step8;
        input [7:0] key;
        input [7:0] d;
        input       fill;
        reg   [7:0] k;
        integer     j;
        begin
            k = key ^ d;
            for (j = 0; j < 8; j = j + 1)
                k = {fill, k[7:1]} ^ (k[0] ? POLY8_REFL : 8'h00);
            step8 = k;
        end
    endfunction

    function [15:0] step16;
        input [15:0] key;
        input [7:0]  d;
        input        fill;
        reg   [15:0] k;
        integer      j;
        begin
            k = key ^ {8'h00, d};
            for (j = 0; j < 8; j = j + 1)
                k = {fill, k[15:1]} ^ (k[0] ? POLY16_REFL : 16'h0000);
            step16 = k;
        end
    endfunction

    // Zustand, von dem das Byte dieses Takts ausgeht
    wire [7:0]  key8_cur  = init ? 8'hFF    : key8_r;
    wire [15:0] key16_cur = init ? 16'hFFFF : key16_r;
    wire [1:0]  nbyte_cur = init ? 2'd0     : nbyte_r;

    wire        fill8  = (nbyte_cur < FILL8_BYTES);
    wire        fill16 = (nbyte_cur < FILL16_BYTES);

    wire [7:0]  key8_nxt  = step8(key8_cur, byte_data, fill8);
    wire [15:0] key16_nxt = step16(key16_cur, byte_data, fill16);

    always @(posedge clk) begin
        if (rst) begin
            key8_r  <= 8'hFF;
            key16_r <= 16'hFFFF;
            nbyte_r <= 2'd0;
        end else if (byte_valid) begin
            key8_r  <= key8_nxt;
            key16_r <= key16_nxt;
            nbyte_r <= (nbyte_cur == 2'd3) ? 2'd3 : (nbyte_cur + 2'd1);
        end else if (init) begin
            key8_r  <= 8'hFF;
            key16_r <= 16'hFFFF;
            nbyte_r <= 2'd0;
        end
    end

    assign crc8  = ~key8_r;
    assign crc16 = ~key16_r;
endmodule

`default_nettype wire
