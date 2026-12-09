// ap12_rx_wrap.v - TB-Huelle "RX liest tab[i]" (AP-12, ARCH §1.3 Nr. 1, §6.6)
//
// Bildet nach, wie hnap_viterbi27 das ROM benutzt: die Softbits eines Slots liegen in der
// Reihenfolge des Demappers im Puffer softbuf (4096 x 8); fuer Codebit i wird das Softbit
// an Adresse tab[i] gelesen (= Ausgang interleaver_decode_soft, Vergleich gegen
// r3_fecin_soft). Kein zweiter Speicher.
//
//   Laden:  in_valid & in_ready -> softbuf[k] <= in_soft, k = 0, 1, ...; in_last schliesst ab
//   Lesen:  Takt n:    go -> rom_en = 1, rom_i = i   (i = 0 .. len-1)
//           Takt n+1:  rom_tab gueltig (Latenz 1) -> Lesezugriff softbuf[rom_tab]
//           Takt n+2:  out_valid, out_soft, out_idx = i, out_last
//   Jede gelesene Adresse wird auf X gesetzt: ein zweimal gelesenes oder nicht geladenes
//   Softbit faellt im Vergleich auf; nach einem vollstaendigen Block ist der Puffer leer.
//
// Mitschrift: rd_valid/rd_i/rd_addr (jeder Lesezugriff), rd_dup = 1, wenn die Adresse in
// diesem Block schon gelesen wurde (keine Permutation). Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module ap12_rx_wrap (
    input  wire        clk,
    input  wire        rst,
    input  wire [2:0]  mcs,
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [7:0]  in_soft,
    input  wire        in_last,
    input  wire        go,
    output wire        rom_en,
    output wire [2:0]  rom_mcs,
    output wire [11:0] rom_i,
    input  wire [11:0] rom_tab,
    output reg         out_valid,
    output reg  [7:0]  out_soft,
    output reg  [11:0] out_idx,
    output reg         out_last,
    output wire        rd_valid,
    output wire [11:0] rd_i,
    output wire [11:0] rd_addr,
    output wire        rd_dup
);
    reg [7:0]  softbuf [0:4095];
    reg        seen    [0:4095];
    reg        read_r;         // 0 = laden, 1 = lesen
    reg        all_r;          // alle Leseadressen ausgegeben
    reg        p1_valid_r;
    reg [11:0] p1_i_r;
    reg [11:0] len_m1_r;
    reg [11:0] k_r;
    integer    j;

    initial begin
        for (j = 0; j < 4096; j = j + 1) begin
            softbuf[j] = 8'hxx;
            seen[j]    = 1'b0;
        end
    end

    assign in_ready = !rst && !read_r;
    assign rom_en   = read_r && !all_r && go;
    assign rom_mcs  = mcs;
    assign rom_i    = k_r;

    assign rd_valid = p1_valid_r;
    assign rd_i     = p1_i_r;
    assign rd_addr  = rom_tab;
    assign rd_dup   = p1_valid_r && seen[rom_tab];

    always @(posedge clk) begin
        if (rst) begin
            read_r     <= 1'b0;
            all_r      <= 1'b0;
            p1_valid_r <= 1'b0;
            p1_i_r     <= 12'd0;
            len_m1_r   <= 12'd0;
            k_r        <= 12'd0;
            out_valid  <= 1'b0;
            out_soft   <= 8'd0;
            out_idx    <= 12'd0;
            out_last   <= 1'b0;
        end else begin
            out_valid  <= 1'b0;
            out_last   <= 1'b0;
            p1_valid_r <= rom_en;
            p1_i_r     <= k_r;
            if (in_valid && in_ready) begin
                softbuf[k_r] <= in_soft;
                seen[k_r]    <= 1'b0;
                k_r          <= k_r + 12'd1;
                if (in_last) begin
                    read_r   <= 1'b1;
                    all_r    <= 1'b0;
                    len_m1_r <= k_r;
                    k_r      <= 12'd0;
                end
            end
            if (rom_en) begin
                k_r <= k_r + 12'd1;
                if (k_r == len_m1_r)
                    all_r <= 1'b1;
            end
            if (p1_valid_r) begin
                out_valid     <= 1'b1;
                out_soft      <= softbuf[rom_tab];
                out_idx       <= p1_i_r;
                out_last      <= (p1_i_r == len_m1_r);
                seen[rom_tab] <= 1'b1;
                softbuf[rom_tab] <= 8'hxx;
            end
            if (out_valid && out_last) begin
                read_r <= 1'b0;
                all_r  <= 1'b0;
                k_r    <= 12'd0;
            end
        end
    end
endmodule

`default_nettype wire
