// hnap_softbuf.v - Softbit-Puffer des Empfangs-Backends (AP-23, ARCH §6.6, §6.8 N7, §17 W15)
//
// Drei Bereiche, gewaehlt ueber sel[1:0]:
//   0, 1  Datenbaenke A/B, je 4096 x 8 (Ping-Pong; Datenslot 8*enc = 1008..4032 Softbits)
//   2     Steuerbereich 128 x 8 (DLCTRL 128, Sync-Info/ULCTRL/RACH 64 Softbits)
//   (3 wirkt wie 2)
// hnap_demap_soft.soft_addr und der Leseindex des Dekoders sind 12 bit und adressieren einen
// Kanal; die Bereichswahl kommt hier dazu. Im Steuerbereich zaehlen nur die Adressbits [6:0].
//
// Belegung (Ping-Pong-Verwaltung):
//   alloc_req mit alloc_ctrl (1 = Steuerbereich, 0 = Datenbank) fragt einen freien Bereich an;
//   alloc_ok/alloc_sel antworten kombinatorisch; vergeben ist der Bereich im Takt
//   alloc_req & alloc_ok. Sind beide Datenbaenke frei, werden sie abwechselnd vergeben
//   (A, B, A, ...), sonst die freie. free_stb/free_sel gibt einen Bereich zurueck (wirkt ab dem
//   Folgetakt; ein im selben Takt angefragter Bereich wird also nicht doppelt vergeben).
//   used[2:0]: Bit = Bereich belegt (Bit 2 = Steuerbereich).
//   Der Besitzer haelt den Bereich, bis der Dekoder das letzte Softbit gelesen hat (ARCH §6.6:
//   "bis zum Ende der ACS-Phase stabil"); hnap_rx_backend gibt ihn mit dem letzten Byte zurueck.
//
// Speicherports: ein Schreibport (Demapper), ein Leseport (Dekoder), Leselatenz 1 Takt,
// rd_data haelt ohne rd_en. Lesen und Schreiben desselben Platzes im selben Takt kommt nicht vor
// (der Demapper schreibt nur in den Bereich, den er belegt hat; gelesen wird nur ein fertiger).
// Speicher: 8192 x 8 (2 RAMB36) + 128 x 8.
`timescale 1ns/1ps
`default_nettype none

module hnap_softbuf (
    input  wire        clk,
    input  wire        rst,             // synchron, aktiv 1
    // Belegung
    input  wire        alloc_req,
    input  wire        alloc_ctrl,
    output wire        alloc_ok,
    output wire [1:0]  alloc_sel,
    input  wire        free_stb,
    input  wire [1:0]  free_sel,
    output wire [2:0]  used,
    // Schreibport
    input  wire        wr_en,
    input  wire [1:0]  wr_sel,
    input  wire [11:0] wr_addr,
    input  wire [7:0]  wr_data,
    // Leseport
    input  wire        rd_en,
    input  wire [1:0]  rd_sel,
    input  wire [11:0] rd_addr,
    output wire [7:0]  rd_data
);
    reg [7:0] mem_d [0:8191];           // Adresse {Bank, Index}
    reg [7:0] mem_c [0:127];
    reg [7:0] q_d_r;
    reg [7:0] q_c_r;
    reg       q_sel_r;                  // 1 = letzter Lesezugriff ging an den Steuerbereich
    reg [2:0] used_r;
    reg       nxt_r;                    // naechste Datenbank, wenn beide frei sind

    wire       bank    = (used_r[1:0] == 2'b00) ? nxt_r : used_r[0];   // sonst die freie
    wire       data_ok = (used_r[1:0] != 2'b11);
    wire       wr_ctrl = wr_sel[1];
    wire       rd_ctrl = rd_sel[1];

    assign alloc_ok  = alloc_ctrl ? !used_r[2] : data_ok;
    assign alloc_sel = alloc_ctrl ? 2'd2 : {1'b0, bank};
    assign used      = used_r;
    assign rd_data   = q_sel_r ? q_c_r : q_d_r;

    always @(posedge clk) begin
        if (wr_en && !wr_ctrl)
            mem_d[{wr_sel[0], wr_addr}] <= wr_data;
        if (rd_en && !rd_ctrl)
            q_d_r <= mem_d[{rd_sel[0], rd_addr}];
    end

    always @(posedge clk) begin
        if (wr_en && wr_ctrl)
            mem_c[wr_addr[6:0]] <= wr_data;
        if (rd_en && rd_ctrl)
            q_c_r <= mem_c[rd_addr[6:0]];
    end

    always @(posedge clk) begin
        if (rst) begin
            used_r  <= 3'b000;
            nxt_r   <= 1'b0;
            q_sel_r <= 1'b0;
        end else begin
            if (rd_en)
                q_sel_r <= rd_ctrl;
            if (free_stb) begin
                case (free_sel)
                    2'd0:    used_r[0] <= 1'b0;
                    2'd1:    used_r[1] <= 1'b0;
                    default: used_r[2] <= 1'b0;
                endcase
            end
            if (alloc_req && alloc_ok) begin
                if (alloc_ctrl) begin
                    used_r[2] <= 1'b1;
                end else begin
                    if (bank) used_r[1] <= 1'b1;
                    else      used_r[0] <= 1'b1;
                    nxt_r <= !bank;
                end
            end
        end
    end
endmodule

`default_nettype wire
