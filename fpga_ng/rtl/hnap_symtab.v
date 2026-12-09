// hnap_symtab.v - ladbare Symboltyp-Tabelle (AP-13, ARCH §5.3, §8.1 Fenster SYMTAB)
//
// 4 x 64 Eintraege zu 12 bit, Adresse = T*64 + sym mit T = 0 DL, 1 DL-Subframe 0, 2 UL,
// 3 UL-Subframe 0 (= {ul, sf == 0}). Vorgabe per $readmemh aus INIT_FILE
// (rtl/rom/symtab_v1.hex = v1.0.0, erzeugt und geprueft in AP-01). Wortformat
// (docs/abweichungen/ap01.md §3):
//   [11:8] type   0 LEER  1 NUR_PILOT  2 DATA  3 DLCTRL  4 S0A  5 S0B  6 S1  7 SYNCINFO
//                 8 ULCTRL  9 RA_REQ  10 PTT_MARK
//   [7:6]  slot   [5] pilot   [4] pn_reset   [3] first_of_slot   [2] last_of_slot   [1:0] 0
//
// Nachschlagen (je ein Port fuer die Sende- und die Empfangszeitbasis, ARCH §5.2):
//   <p>_req mit <p>_sf[2:0] (Subframe im Frame) und <p>_sym[5:0]; einen Takt spaeter
//   <p>_valid mit <p>_ent (bleibt bis zum naechsten Nachschlagen stehen). Die Felder
//   <p>_type ... <p>_last sind Ausschnitte von <p>_ent.
//   Tabellenwahl (ARCH §9: "Symboltabelle TX / RX"): role_ue = 0 (BS) TX = DL, RX = UL;
//   role_ue = 1 (UE) TX = UL, RX = DL. Subframe-0-Tabelle bei <p>_sf == 0.
//
// Fensterbus (hnap_axil_regs, docs/abweichungen/ap31.md §2): xb_sel = xb_req und
//   Fenster SYMTAB dekodiert (xb_addr[15:10] == 1); xb_addr hier = Wortindex im Fenster
//   [9:0]. Antwort xb_ack (ein Takt) zwei Takte nach dem ersten Takt mit xb_sel.
//   Worte 0...255: lesen {20'd0, Eintrag}; Schreiben mit WSTRB: Byte 0 -> [7:0],
//   Byte 1 -> [11:8]; Bits [31:12] werden nicht gespeichert. Worte 256...1023: lesen 0,
//   Schreiben wirkungslos, xb_ack kommt trotzdem.
//
// rst (synchron, aktiv 1) loescht nur valid/ack und die Ausgaberegister, NICHT den
// Tabelleninhalt: nach rst gilt, was zuletzt geschrieben wurde (die Vorgabe nur nach der
// Konfiguration des FPGA). Ein Nachschlagen im Takt eines Schreibzugriffs auf dieselbe
// Adresse liefert den alten Inhalt.
`timescale 1ns/1ps
`default_nettype none

module hnap_symtab #(
    parameter INIT_FILE = "symtab_v1.hex"
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        role_ue,     // 0 = BS, 1 = UE

    // ---- Nachschlagen Sendezeitbasis ---------------------------------------
    input  wire        tx_req,
    input  wire [2:0]  tx_sf,
    input  wire [5:0]  tx_sym,
    output reg         tx_valid,
    output reg  [11:0] tx_ent,
    output wire [3:0]  tx_type,
    output wire [1:0]  tx_slot,
    output wire        tx_pilot,
    output wire        tx_pn_reset,
    output wire        tx_first,
    output wire        tx_last,

    // ---- Nachschlagen Empfangszeitbasis ------------------------------------
    input  wire        rx_req,
    input  wire [2:0]  rx_sf,
    input  wire [5:0]  rx_sym,
    output reg         rx_valid,
    output reg  [11:0] rx_ent,
    output wire [3:0]  rx_type,
    output wire [1:0]  rx_slot,
    output wire        rx_pilot,
    output wire        rx_pn_reset,
    output wire        rx_first,
    output wire        rx_last,

    // ---- Fensterbus SYMTAB ---------------------------------------------------
    input  wire        xb_sel,
    input  wire        xb_we,
    input  wire [9:0]  xb_addr,
    input  wire [31:0] xb_wdata,
    input  wire [3:0]  xb_wstrb,
    output reg         xb_ack,
    output reg  [31:0] xb_rdata
);
    reg [11:0] mem [0:255];

    initial begin
        $readmemh(INIT_FILE, mem);
    end

    // {ul, sf0, sym}: BS sendet DL und empfaengt UL, das UE umgekehrt
    wire [7:0] tx_addr = {role_ue,  (tx_sf == 3'd0), tx_sym};
    wire [7:0] rx_addr = {~role_ue, (rx_sf == 3'd0), rx_sym};

    assign tx_type     = tx_ent[11:8];
    assign tx_slot     = tx_ent[7:6];
    assign tx_pilot    = tx_ent[5];
    assign tx_pn_reset = tx_ent[4];
    assign tx_first    = tx_ent[3];
    assign tx_last     = tx_ent[2];
    assign rx_type     = rx_ent[11:8];
    assign rx_slot     = rx_ent[7:6];
    assign rx_pilot    = rx_ent[5];
    assign rx_pn_reset = rx_ent[4];
    assign rx_first    = rx_ent[3];
    assign rx_last     = rx_ent[2];

    // ---- Fensterbus: Takt 1 alten Inhalt lesen, Takt 2 schreiben/antworten ---
    reg        h_busy_r;
    reg [11:0] h_old_r;

    wire        h_inrange = (xb_addr[9:8] == 2'b00);
    wire [11:0] h_new     = {xb_wstrb[1] ? xb_wdata[11:8] : h_old_r[11:8],
                             xb_wstrb[0] ? xb_wdata[7:0]  : h_old_r[7:0]};
    wire        h_wr      = h_busy_r && xb_sel && xb_we && h_inrange;

    // Speicher ohne Reset (RAM-Inferenz); ein Schreibport, drei getaktete Leseports
    always @(posedge clk) begin
        if (h_wr)
            mem[xb_addr[7:0]] <= h_new;
    end

    always @(posedge clk) begin
        if (tx_req)
            tx_ent <= mem[tx_addr];
        if (rx_req)
            rx_ent <= mem[rx_addr];
        h_old_r <= mem[xb_addr[7:0]];
        if (rst) begin
            tx_ent <= 12'd0;
            rx_ent <= 12'd0;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            tx_valid <= 1'b0;
            rx_valid <= 1'b0;
            h_busy_r <= 1'b0;
            xb_ack   <= 1'b0;
            xb_rdata <= 32'd0;
        end else begin
            tx_valid <= tx_req;
            rx_valid <= rx_req;
            xb_ack   <= 1'b0;
            if (h_busy_r) begin
                h_busy_r <= 1'b0;
                if (xb_sel) begin
                    xb_ack   <= 1'b1;
                    xb_rdata <= (!xb_we && h_inrange) ? {20'd0, h_old_r} : 32'd0;
                end
            end else if (xb_sel && !xb_ack) begin
                h_busy_r <= 1'b1;
            end
        end
    end

    wire unused_ok = &{1'b0, xb_wdata[31:12], xb_wstrb[3:2]};
endmodule

`default_nettype wire
