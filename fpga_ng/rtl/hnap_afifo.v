// hnap_afifo.v - asynchroner FIFO mit Gray-Zeigern (AP-30, ARCH §4.4, §6.2)
//
// Zwei unabhaengige Takte. Tiefe 2^AW Worte (AW >= 2), Breite W. Speicher inferiert
// (verteiltes RAM, Schreiben in wr_clk, registriertes Lesen in rd_clk).
//
// Schreibseite (wr_clk): ein Takt mit wr_en=1 und full=0 uebernimmt wr_data. wr_en bei
//   full=1 wird verworfen und im Folgetakt mit wr_ovf=1 gemeldet (ein Takt je Ereignis).
// Leseseite (rd_clk): ein Takt mit rd_en=1 und empty=0 entnimmt ein Wort; es steht ab dem
//   Folgetakt an rd_data und bleibt dort bis zur naechsten Entnahme ("halten"; nach Reset
//   steht 0 an). rd_en bei
//   empty=1 wird verworfen und im Folgetakt mit rd_unf=1 gemeldet.
// full und empty sind Registerausgaenge der jeweils eigenen Seite. Sie sind sicher
// (full nie 0 bei vollem, empty nie 0 bei leerem Speicher) und um die Synchronisierzeit
// des Gegenzeigers pessimistisch (2 FF + Flag-Register: hoechstens 3 eigene Takte alt).
// wr_level / rd_level: Fuellstand aus Sicht der jeweiligen Seite (0 .. 2^AW), gleiche
// Pessimismus-Richtung (wr_level >= wahr, rd_level <= wahr).
//
// Reset: wr_rst synchron zu wr_clk, rd_rst synchron zu rd_clk. Beide Seiten muessen
// gemeinsam zurueckgesetzt werden (ueberlappend, je mindestens 3 Takte der langsameren
// Seite); einseitiger Reset ist nicht zulaessig.
// CDC: nur die Gray-Zeiger wr_gray_r -> rd-Seite und rd_gray_r -> wr-Seite (XDC:
// set_max_delay -datapath_only) sowie der Speicherinhalt (stabil, bevor empty faellt).
`timescale 1ns/1ps
`default_nettype none

module hnap_afifo #(
    parameter W  = 24,
    parameter AW = 4
) (
    input  wire         wr_clk,
    input  wire         wr_rst,
    input  wire         wr_en,
    input  wire [W-1:0] wr_data,
    output wire         full,
    output reg          wr_ovf,
    output wire [AW:0]  wr_level,

    input  wire         rd_clk,
    input  wire         rd_rst,
    input  wire         rd_en,
    output reg  [W-1:0] rd_data,
    output wire         empty,
    output reg          rd_unf,
    output wire [AW:0]  rd_level
);
    reg [W-1:0] mem [0:(1<<AW)-1];

    reg  [AW:0] wr_bin_r;
    reg  [AW:0] wr_gray_r;      // CDC-Quelle -> rd_clk
    reg         full_r;
    reg  [AW:0] rd_bin_r;
    reg  [AW:0] rd_gray_r;      // CDC-Quelle -> wr_clk
    reg         empty_r;

    // Gray -> binaer
    function [AW:0] gray2bin;
        input [AW:0] g;
        integer      k;
        reg [AW:0]   b;
        begin
            b[AW] = g[AW];
            for (k = AW - 1; k >= 0; k = k - 1)
                b[k] = b[k+1] ^ g[k];
            gray2bin = b;
        end
    endfunction

    // ------------------------------------------------------------ Schreibseite
    (* ASYNC_REG = "TRUE" *) reg [AW:0] rd_gray_w1_r;
    (* ASYNC_REG = "TRUE" *) reg [AW:0] rd_gray_w2_r;

    wire        wr_acc    = wr_en & ~full_r;
    wire [AW:0] wr_bin_n  = wr_bin_r + {{AW{1'b0}}, wr_acc};
    wire [AW:0] wr_gray_n = wr_bin_n ^ {1'b0, wr_bin_n[AW:1]};
    // voll: Schreibzeiger = Lesezeiger + 2^AW  <=>  Gray gleich bis auf die beiden oberen Bits
    wire [AW:0] full_cmp  = {~rd_gray_w2_r[AW:AW-1], rd_gray_w2_r[AW-2:0]};

    always @(posedge wr_clk) begin
        if (wr_rst) begin
            wr_bin_r     <= {(AW+1){1'b0}};
            wr_gray_r    <= {(AW+1){1'b0}};
            full_r       <= 1'b0;
            wr_ovf       <= 1'b0;
            rd_gray_w1_r <= {(AW+1){1'b0}};
            rd_gray_w2_r <= {(AW+1){1'b0}};
        end else begin
            rd_gray_w1_r <= rd_gray_r;
            rd_gray_w2_r <= rd_gray_w1_r;
            wr_bin_r     <= wr_bin_n;
            wr_gray_r    <= wr_gray_n;
            full_r       <= (wr_gray_n == full_cmp);
            wr_ovf       <= wr_en & full_r;
        end
    end

    always @(posedge wr_clk) begin
        if (wr_acc)
            mem[wr_bin_r[AW-1:0]] <= wr_data;
    end

    assign full     = full_r;
    assign wr_level = wr_bin_r - gray2bin(rd_gray_w2_r);

    // ------------------------------------------------------------ Leseseite
    (* ASYNC_REG = "TRUE" *) reg [AW:0] wr_gray_r1_r;
    (* ASYNC_REG = "TRUE" *) reg [AW:0] wr_gray_r2_r;

    wire        rd_acc    = rd_en & ~empty_r;
    wire [AW:0] rd_bin_n  = rd_bin_r + {{AW{1'b0}}, rd_acc};
    wire [AW:0] rd_gray_n = rd_bin_n ^ {1'b0, rd_bin_n[AW:1]};

    always @(posedge rd_clk) begin
        if (rd_rst) begin
            rd_bin_r     <= {(AW+1){1'b0}};
            rd_gray_r    <= {(AW+1){1'b0}};
            empty_r      <= 1'b1;
            rd_unf       <= 1'b0;
            wr_gray_r1_r <= {(AW+1){1'b0}};
            wr_gray_r2_r <= {(AW+1){1'b0}};
        end else begin
            wr_gray_r1_r <= wr_gray_r;
            wr_gray_r2_r <= wr_gray_r1_r;
            rd_bin_r     <= rd_bin_n;
            rd_gray_r    <= rd_gray_n;
            empty_r      <= (rd_gray_n == wr_gray_r2_r);
            rd_unf       <= rd_en & empty_r;
        end
    end

    // Ausgangsregister: nach Reset 0, danach das zuletzt entnommene Wort
    always @(posedge rd_clk) begin
        if (rd_rst)
            rd_data <= {W{1'b0}};
        else if (rd_acc)
            rd_data <= mem[rd_bin_r[AW-1:0]];
    end

    assign empty    = empty_r;
    assign rd_level = gray2bin(wr_gray_r2_r) - rd_bin_r;
endmodule

`default_nettype wire
