// hnap_cellfifo.v - Zellen-FIFO vor dem Soft-Demapper (AP-23, ARCH §6.6, §6.8 N2)
//
// 2^AW Eintraege (Vorgabe 512) zu 34 bit = {tag[1:0], data[31:0]} (1 RAMB18 = 512 x 36).
// Der Aufrufer (hnap_slotctl / hnap_rx_top, AP-27) schreibt je Kanal NUR die Kanalzellen in
// Demapper-Reihenfolge (= m1_cells_q.txt von model/hnap_fxp/rx_backend.py) und schliesst den
// Kanal mit der Kanalende-Marke ab ("Slotende-Marke", ARCH §6.6):
//
//   tag 0  TAG_CELL  data = {I[31:16], Q[15:0]}, entzerrte Zelle s16.13
//   tag 1  TAG_CFO   data = cfo (s32 Delta-theta des Kontexts nach dem Kanal, RXQ-Wort W2);
//                    wahlfrei, irgendwo vor der Endemarke des Kanals; fehlt er, gilt 0;
//                    mehrere: der letzte gilt
//   tag 2  TAG_END   Kanalende-Marke, data = {timing[31:16], rssi_e_hi[15:0]} (RXQ-Wort W3)
//   tag 3            reserviert; hnap_rx_backend entnimmt ihn ohne Wirkung
//
// Schreibseite in_valid/in_ready (VR). Eine Quelle ohne Gegendruck (V-Strom von hnap_eq_track)
// darf in_ready ignorieren: ein Eintrag bei vollem FIFO geht verloren und ovf pulst einen Takt
// (-> ERR_STATUS.budget; Budget-Assertion der Testbench).
// Leseseite first-word-fall-through: out_valid/out_tag/out_data zeigen den aeltesten Eintrag,
// out_pop entnimmt ihn (nur bei out_valid = 1 wirksam); der naechste Eintrag steht im Folgetakt
// an (ein Eintrag je Takt). Ein geschriebener Eintrag erscheint fruehestens 2 Takte spaeter.
// level = Eintraege im FIFO (inklusive des angezeigten).
// Kein smp_stb: reines valid/ready-Modul (ARCH §4.2, §6 [Stufe 1]).
`timescale 1ns/1ps
`default_nettype none

module hnap_cellfifo #(
    parameter AW = 9                    // 2^AW Eintraege
) (
    input  wire        clk,
    input  wire        rst,             // synchron, aktiv 1
    // Schreibseite
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [1:0]  in_tag,
    input  wire [31:0] in_data,
    // Leseseite
    output wire        out_valid,
    output wire [1:0]  out_tag,
    output wire [31:0] out_data,
    input  wire        out_pop,
    // Zustand
    output wire [AW:0] level,
    output reg         ovf
);
    localparam [AW:0] DEPTH = {1'b1, {AW{1'b0}}};
    localparam [AW:0] ONE   = {{AW{1'b0}}, 1'b1};

    reg [33:0] mem [0:(1 << AW) - 1];
    reg [33:0] rd_r;
    reg [AW:0] wp_r;
    reg [AW:0] rp_r;
    reg        vld_r;

    wire        full  = (level == DEPTH);
    wire        wr    = in_valid && !full;
    wire        pop   = out_pop && vld_r;
    wire [AW:0] rp_nx = pop ? (rp_r + ONE) : rp_r;

    assign level     = wp_r - rp_r;
    assign in_ready  = !full;
    assign out_valid = vld_r;
    assign out_tag   = rd_r[33:32];
    assign out_data  = rd_r[31:0];

    // Block-RAM mit einem Schreib- und einem Leseport (Leseregister). Gelesen wird in jedem Takt
    // die Adresse rp_nx; als gueltig gilt der Eintrag erst, wenn er in einem frueheren Takt
    // geschrieben wurde (Vergleich mit wp_r vor dem Schreiben dieses Takts). Damit haengt das
    // Verhalten bei gleichzeitigem Schreiben und Lesen derselben Adresse nicht vom RAM-Modus ab.
    always @(posedge clk) begin
        if (wr)
            mem[wp_r[AW-1:0]] <= {in_tag, in_data};
        rd_r <= mem[rp_nx[AW-1:0]];
    end

    always @(posedge clk) begin
        if (rst) begin
            wp_r  <= {(AW+1){1'b0}};
            rp_r  <= {(AW+1){1'b0}};
            vld_r <= 1'b0;
            ovf   <= 1'b0;
        end else begin
            ovf <= in_valid && full;
            if (wr)
                wp_r <= wp_r + ONE;
            rp_r  <= rp_nx;
            vld_r <= (wp_r != rp_nx);
        end
    end
endmodule

`default_nettype wire
