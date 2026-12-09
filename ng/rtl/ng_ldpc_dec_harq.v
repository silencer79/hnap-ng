// ng_ldpc_dec_harq.v - Wiederholungspuffer (Summe der Softwerte je Ringposition) des LDPC-Decoders von HNAP-NG
//
// H Pufferplätze zu je NCB_MAX = 8192 Positionen zu W_L = 9 bit (Zweierkomplement, -255 ... +255; ldpc_fest Kopf
// (3)). Adresse = {Platz[2:0], Ringposition d[12:0]}, also Platz p ab p*8192. Ein Schreibport, ein Leseport, ein
// Takt: re = 1 im Takt T -> rdata zeigt ab Takt T + 2 das Wort an raddr und hält es, bis eine neue Leseanforderung
// durchläuft (wie ng_ldpc_dec_ram.v). Gelesen wird der alte Inhalt (Lesen und Schreiben derselben Adresse im selben
// Takt kommt in ng_ldpc_dec_in nicht vor: dieselbe Position wird frühestens R >= 1248 Strombits später wieder
// angefasst). Kein Reset und kein Löschen: welche Positionen eines Platzes gelten, entscheidet ng_ldpc_dec_in aus der
// Menge der empfangenen Redundanzversionen; ungültige Positionen werden als 0 gelesen, gleich was hier steht.
//
// Aufbau: 2*H Bänke zu 4096 x 9 (je ein Blockspeicher RAMB36 im 4K x 9-Betrieb mit Ausgangsregister), Bank =
// Adresse[15:12]. Die Bänke werden ausdrücklich getrennt, weil Vivado einen einzigen 64K x 9-Speicher aus 9 Paaren
// kaskadierter 32K x 1-Blöcke baut (18 statt 16 RAMB36; make synth in ng/tb/ldpc_dec). Hinter den Ausgangsregistern
// wählt ein Umschalter die Bank des Lesezugriffs (Banknummer läuft 2 Takte mit).
//
// Größe: H*8192 x 9 bit; H = 8: 65536 x 9 = 589 824 bit in 16 RAMB36. Zulässig H = 1 ... 8.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_harq #(
    parameter H = 8                         // Pufferplätze
) (
    input  wire        clk,
    input  wire        we,
    input  wire [15:0] waddr,
    input  wire [8:0]  wdata,
    input  wire        re,
    input  wire [15:0] raddr,
    output wire [8:0]  rdata
);
    localparam NB = 2 * H;                  // Bänke zu 4096 x 9

    wire [8:0] q [0:15];                    // Ausgangsregister der Bänke
    reg  [3:0] sel1;
    reg  [3:0] sel2;

    genvar b;
    generate
        for (b = 0; b < 16; b = b + 1) begin : g_bank
            if (b < NB) begin : g_da
                wire [3:0] bn = b;
                (* ram_style = "block" *)
                reg  [8:0] mem [0:4095];
                reg  [8:0] r1;
                reg  [8:0] r2;
                always @(posedge clk) begin
                    if (we && waddr[15:12] == bn)
                        mem[waddr[11:0]] <= wdata;
                end
                always @(posedge clk) begin
                    if (re && raddr[15:12] == bn)
                        r1 <= mem[raddr[11:0]];
                    r2 <= r1;
                end
                assign q[b] = r2;
            end else begin : g_leer
                assign q[b] = 9'd0;
            end
        end
    endgenerate

    always @(posedge clk) begin
        if (re)
            sel1 <= raddr[15:12];
        sel2 <= sel1;
    end

    assign rdata = q[sel2];
endmodule

`default_nettype wire
