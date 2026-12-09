// hnap_rxq.v - RXQ: Paket-FIFO PL -> PS, 4096 x 32 bit (AP-31, ARCH §6.6, §8.3)
//
// Schreibseite (VR): ein Paket = Worte W0 .. mit wr_last am letzten Wort. Der Inhalt
// (Format ARCH §8.3, gebaut z. B. von hnap_rxq_pack) wird nicht ausgewertet.
// Ein Paket wird erst mit seinem letzten Wort sichtbar (level, rd_data): die Leseseite
// sieht nie ein halbes Paket.
//
// Ueberlauf: ein Wort wird nur angenommen, wenn danach noch RESERVE (4) Worte frei sind.
// Passt ein Wort nicht, wird das GANZE Paket verworfen (schon geschriebene Worte werden
// zurueckgenommen, der Rest bis wr_last geschluckt), ovf pulst einen Takt und n_drop
// zaehlt. Das erste verworfene Paket einer Ueberlauf-Episode hinterlaesst an seiner Stelle
// eine Ueberlaufmarke aus 4 Worten (dafuer die Reserve):
//     W0 = 0xA5F0_0000   (type 15, len 0)
//     W1 = 0
//     W2 = W0 des ersten verworfenen Pakets
//     W3 = n_drop einschliesslich dieses Pakets
// Weitere Pakete, die verworfen werden, bevor wieder eines Platz findet, erzeugen keine
// zweite Marke (nur ovf/n_drop). Die Episode endet mit dem naechsten angenommenen Paket.
// wr_ready ist nur waehrend des Schreibens der Marke 0 (hoechstens 4 Takte), und auch nur
// fuer den Beginn eines neuen Pakets.
//
// Leseseite: level = Worte in vollstaendigen Paketen; rd_data = aeltestes Wort (gueltig,
// wenn level != 0); rd_pop entnimmt es (bei level = 0 wirkungslos).
`timescale 1ns/1ps
`default_nettype none

module hnap_rxq #(
    parameter AW      = 12,         // 2^AW Worte
    parameter RESERVE = 4
) (
    input  wire        clk,
    input  wire        rst,         // synchron, aktiv 1
    input  wire        wr_valid,
    output wire        wr_ready,
    input  wire [31:0] wr_data,
    input  wire        wr_last,
    output wire [AW:0] level,
    output wire [31:0] rd_data,
    input  wire        rd_pop,
    output reg         ovf,
    output wire [31:0] n_drop
);
    localparam [AW:0] DEPTH = {1'b1, {AW{1'b0}}};
    localparam [AW:0] RSV   = RESERVE;

    reg [31:0] mem [0:(1 << AW) - 1];
    reg [31:0] rd_data_r;

    reg [AW:0] wptr_r;              // naechstes Schreibwort (vorlaeufig)
    reg [AW:0] pstart_r;            // Beginn des laufenden Pakets = Ende des letzten vollstaendigen
    reg [AW:0] cptr_r;              // fuer die Leseseite sichtbar (pstart, einen Takt spaeter)
    reg [AW:0] rptr_r;
    reg        in_pkt_r;            // mitten in einem angenommenen Paket
    reg        drop_r;              // Rest des laufenden Pakets wird geschluckt
    reg        episode_r;           // Marke fuer diese Ueberlauf-Episode steht schon
    reg        mk_busy_r;
    reg [1:0]  mk_idx_r;
    reg [31:0] mk_w0_r;             // W0 des ersten verworfenen Pakets
    reg [31:0] pkt_w0_r;            // W0 des laufenden Pakets
    reg [31:0] n_drop_r;

    wire [AW:0] used  = wptr_r - rptr_r;
    wire [AW:0] free  = DEPTH - used;
    wire        room  = (free > RSV);

    wire        hs      = wr_valid && wr_ready;
    wire        first   = !in_pkt_r && !drop_r;
    wire        accept  = hs && !drop_r && room;
    wire        abort   = hs && !drop_r && !room;
    wire [31:0] w0_now  = first ? wr_data : pkt_w0_r;

    wire [31:0] mk_word = (mk_idx_r == 2'd0) ? 32'hA5F0_0000 :
                          (mk_idx_r == 2'd1) ? 32'd0 :
                          (mk_idx_r == 2'd2) ? mk_w0_r : n_drop_r;

    wire        mem_we    = accept || mk_busy_r;
    wire [31:0] mem_wdata = mk_busy_r ? mk_word : wr_data;

    wire        pop_ok  = rd_pop && (cptr_r != rptr_r);
    wire [AW:0] rptr_nx = pop_ok ? (rptr_r + {{AW{1'b0}}, 1'b1}) : rptr_r;

    assign wr_ready = !mk_busy_r || drop_r;
    assign level    = cptr_r - rptr_r;
    assign rd_data  = rd_data_r;
    assign n_drop   = n_drop_r;

    always @(posedge clk) begin
        if (mem_we)
            mem[wptr_r[AW-1:0]] <= mem_wdata;
        rd_data_r <= mem[rptr_nx[AW-1:0]];
    end

    always @(posedge clk) begin
        if (rst) begin
            wptr_r    <= {(AW+1){1'b0}};
            pstart_r  <= {(AW+1){1'b0}};
            cptr_r    <= {(AW+1){1'b0}};
            rptr_r    <= {(AW+1){1'b0}};
            in_pkt_r  <= 1'b0;
            drop_r    <= 1'b0;
            episode_r <= 1'b0;
            mk_busy_r <= 1'b0;
            mk_idx_r  <= 2'd0;
            mk_w0_r   <= 32'd0;
            pkt_w0_r  <= 32'd0;
            n_drop_r  <= 32'd0;
            ovf       <= 1'b0;
        end else begin
            ovf    <= 1'b0;
            rptr_r <= rptr_nx;
            cptr_r <= pstart_r;

            if (hs && first)
                pkt_w0_r <= wr_data;

            if (accept) begin
                wptr_r <= wptr_r + {{AW{1'b0}}, 1'b1};
                if (wr_last) begin
                    in_pkt_r  <= 1'b0;
                    pstart_r  <= wptr_r + {{AW{1'b0}}, 1'b1};
                    episode_r <= 1'b0;
                end else begin
                    in_pkt_r  <= 1'b1;
                end
            end

            if (abort) begin
                wptr_r   <= pstart_r;
                in_pkt_r <= 1'b0;
                drop_r   <= !wr_last;
                ovf      <= 1'b1;
                n_drop_r <= n_drop_r + 32'd1;
                if (!episode_r) begin
                    episode_r <= 1'b1;
                    mk_busy_r <= 1'b1;
                    mk_idx_r  <= 2'd0;
                    mk_w0_r   <= w0_now;
                end
            end

            if (hs && drop_r && wr_last)
                drop_r <= 1'b0;

            if (mk_busy_r) begin
                wptr_r   <= wptr_r + {{AW{1'b0}}, 1'b1};
                mk_idx_r <= mk_idx_r + 2'd1;
                if (mk_idx_r == 2'd3) begin
                    mk_busy_r <= 1'b0;
                    pstart_r  <= wptr_r + {{AW{1'b0}}, 1'b1};
                end
            end
        end
    end
endmodule

`default_nettype wire
