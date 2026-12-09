// ap12_tx_wrap.v - TB-Huelle "TX schreibt nach tab[i]" (AP-12, ARCH §1.3 Nr. 1, §6.4)
//
// Bildet nach, wie hnap_tx_coder das ROM benutzt: Codebit i (Reihenfolge des Encoders,
// in_idx = i) wird an Adresse tab[i] eines 4096 x 1-Bitspeichers geschrieben. Nach dem
// letzten Bit des Blocks wird der Speicher von Adresse 0 an ausgelesen (= Bitfolge nach
// interleaver_encode, Vergleich gegen s3_intlv_bits) und dabei auf X zurueckgesetzt, damit
// eine nicht beschriebene Adresse im naechsten Block als X auffaellt.
//
//   Takt n:    in_valid & in_ready -> rom_en = 1, rom_i = in_idx
//   Takt n+1:  rom_tab gueltig (Latenz 1) -> ram[rom_tab] <= Bit
//
// Mitschrift fuer die Testbench: wr_valid/wr_i/wr_addr (jeder Schreibzugriff),
// wr_coll = 1, wenn die Adresse in diesem Block schon beschrieben war (keine Permutation).
// Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module ap12_tx_wrap (
    input  wire        clk,
    input  wire        rst,
    input  wire [2:0]  mcs,
    input  wire        in_valid,
    output wire        in_ready,
    input  wire        in_bit,
    input  wire [11:0] in_idx,
    input  wire        in_last,
    output wire        rom_en,
    output wire [2:0]  rom_mcs,
    output wire [11:0] rom_i,
    input  wire [11:0] rom_tab,
    output reg         out_valid,
    output reg         out_bit,
    output reg  [11:0] out_idx,
    output reg         out_last,
    output wire        wr_valid,
    output wire [11:0] wr_i,
    output wire [11:0] wr_addr,
    output wire        wr_coll
);
    reg        ram [0:4095];
    reg        drain_r;        // 0 = fuellen, 1 = auslesen
    reg        closing_r;      // letztes Bit angenommen, Schreibzugriff steht noch aus
    reg        p1_valid_r;
    reg        p1_bit_r;
    reg        p1_last_r;
    reg [11:0] p1_i_r;
    reg [11:0] len_m1_r;
    reg [11:0] k_r;
    integer    j;

    initial begin
        for (j = 0; j < 4096; j = j + 1)
            ram[j] = 1'bx;
    end

    assign in_ready = !rst && !drain_r && !closing_r;
    assign rom_en   = in_valid && in_ready;
    assign rom_mcs  = mcs;
    assign rom_i    = in_idx;

    assign wr_valid = p1_valid_r;
    assign wr_i     = p1_i_r;
    assign wr_addr  = rom_tab;
    assign wr_coll  = p1_valid_r && (ram[rom_tab] !== 1'bx);

    always @(posedge clk) begin
        if (rst) begin
            drain_r    <= 1'b0;
            closing_r  <= 1'b0;
            p1_valid_r <= 1'b0;
            p1_bit_r   <= 1'b0;
            p1_last_r  <= 1'b0;
            p1_i_r     <= 12'd0;
            len_m1_r   <= 12'd0;
            k_r        <= 12'd0;
            out_valid  <= 1'b0;
            out_bit    <= 1'b0;
            out_idx    <= 12'd0;
            out_last   <= 1'b0;
        end else begin
            out_valid  <= 1'b0;
            out_last   <= 1'b0;
            p1_valid_r <= rom_en;
            p1_bit_r   <= in_bit;
            p1_last_r  <= in_last;
            p1_i_r     <= in_idx;
            if (rom_en && in_last)
                closing_r <= 1'b1;
            if (p1_valid_r) begin
                ram[rom_tab] <= p1_bit_r;
                if (p1_last_r) begin
                    drain_r  <= 1'b1;
                    len_m1_r <= p1_i_r;
                    k_r      <= 12'd0;
                end
            end
            if (drain_r) begin
                out_valid <= 1'b1;
                out_bit   <= ram[k_r];
                out_idx   <= k_r;
                out_last  <= (k_r == len_m1_r);
                ram[k_r]  <= 1'bx;
                k_r       <= k_r + 12'd1;
                if (k_r == len_m1_r) begin
                    drain_r   <= 1'b0;
                    closing_r <= 1'b0;
                end
            end
        end
    end
endmodule

`default_nettype wire
