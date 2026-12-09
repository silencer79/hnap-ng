// hnap_ilv_rom.v - Interleaver-Vorwaertstabelle je MCS, zwei unabhaengige Leseports (AP-12)
//
// ARCH §1.3 Nr. 1, §6.3: EIN ROM dient beiden Richtungen.
//   tab[i] = Ausgangs-Bitindex des Eingangsbits i von liquid interleaver_encode
//            (L/src/fec/src/interleaver.c:123-134,192-284; D09 §10 Nr. 9; Bits MSB-first)
//   Sender:     Codebit i wird an Adresse tab[i] des Bitspeichers GESCHRIEBEN  (s2 -> s3)
//   Empfaenger: fuer Codebit i wird das Softbit an Adresse tab[i] GELESEN       (r2 -> r3)
//
// Inhalt: rtl/rom/ilv_tab.hex (AP-01, tools/gen_roms.py), 16 104 x 12 bit, die sieben
// Tabellen MCS 0..6 lueckenlos hintereinander. Adresse = BASE[mcs] + i  (Festlegung AP-01,
// docs/abweichungen/ap01.md §2; von AP-12 uebernommen, docs/abweichungen/ap12.md §1):
//
//   mcs   Laenge (Codebits)   BASE
//    0        1008               0
//    1        1000            1008
//    2        2016            2008
//    3        2008            4024
//    4        3024            6032
//    5        3016            9056
//    6        4032           12072      (Ende: 16104)
//
// Die Basisadressen stehen hier als Konstanten (7 x 14 bit Logik statt eines zweiten ROMs);
// die Testbench prueft sie ueber den vollstaendigen Tabellenvergleich gegen
// REF/vectors/tables/intlv_perm_mcs0..6.txt und gegen rtl/rom/ilv_base.hex.
//
// Ports (je Leseport x = a, b):
//   x_en            Lesefreigabe. x_en = 1: x_tab zeigt im NAECHSTEN Takt tab[x_mcs][x_i]
//                   (Latenz 1). x_en = 0: x_tab haelt seinen Wert.
//   x_mcs [2:0]     MCS 0..6
//   x_i   [11:0]    Bitindex 0 .. Laenge(mcs) - 1
//   x_tab [11:0]    Tabellenwert, 0 .. Laenge(mcs) - 1
// Kein Reset (Block-RAM-Ausgangsregister); x_tab ist bis zum ersten Lesen unbestimmt.
// Unzulaessig: mcs = 7 oder i >= Laenge(mcs). Das Modul prueft das nicht; der Wert ist dann
// der eines Nachbar-MCS bzw. (Adresse >= 16104) unbestimmt, in der Simulation X.
//
// Ressourcen: 16 104 x 12 bit = 193 248 bit -> 6 RAMB36 (ARCH §7), echter Zweiport-Lesebetrieb.
`timescale 1ns/1ps
`default_nettype none

module hnap_ilv_rom #(
    parameter TAB_FILE = "ilv_tab.hex"      // $readmemh-Datei, 16 104 Worte zu 12 bit
) (
    input  wire        clk,
    input  wire        a_en,
    input  wire [2:0]  a_mcs,
    input  wire [11:0] a_i,
    output reg  [11:0] a_tab,
    input  wire        b_en,
    input  wire [2:0]  b_mcs,
    input  wire [11:0] b_i,
    output reg  [11:0] b_tab
);
    localparam DEPTH = 16104;

    (* rom_style = "block" *)
    reg [11:0] tab_mem [0:DEPTH-1];

    initial begin
        $readmemh(TAB_FILE, tab_mem);
    end

    // Basisadresse der Tabelle eines MCS (= Summe der Laengen der MCS davor)
    function [13:0] base;
        input [2:0] mcs;
        begin
            case (mcs)
                3'd0:    base = 14'd0;
                3'd1:    base = 14'd1008;
                3'd2:    base = 14'd2008;
                3'd3:    base = 14'd4024;
                3'd4:    base = 14'd6032;
                3'd5:    base = 14'd9056;
                3'd6:    base = 14'd12072;
                default: base = 14'd16104;   // mcs = 7: unzulaessig, ausserhalb der Tabelle
            endcase
        end
    endfunction

    wire [13:0] a_addr = base(a_mcs) + {2'b00, a_i};
    wire [13:0] b_addr = base(b_mcs) + {2'b00, b_i};

    always @(posedge clk) begin
        if (a_en)
            a_tab <= tab_mem[a_addr];
    end

    always @(posedge clk) begin
        if (b_en)
            b_tab <= tab_mem[b_addr];
    end
endmodule

`default_nettype wire
