// hnap_rxq_pack.v - baut ein RXQ-Paket im Format ARCH §8.3 (AP-31)
//
// Einzige Stelle, an der das Paketformat in der PL steht; Erzeuger (hnap_descr_crc,
// TRACE, Sync-Ereignis) geben Kopffelder und Nutzdaten-Bytes ab:
//   hdr_valid/hdr_ready   Kopffelder (werden uebernommen), danach genau h_len Bytes ueber
//   b_valid/b_ready/b_data (Element 0 zuerst; es landet in [7:0] von W4).
// Ausgabe an hnap_rxq: wr_valid/wr_ready/wr_data/wr_last.
//
//   W0  [31:24] 0xA5  [23:20] type  [19:16] userid  [15:13] mcs  [12] crc_ok  [11:0] len
//   W1  [31:16] frame [15:13] sf    [12:11] slot    [10:8] kind  [7] parity   [6:0] flags
//   W2  [31:0]  cfo
//   W3  [31:16] timing              [15:0] SYNC_RSSI_E >> 16 (= E[37:22])
//   W4… ceil(len/4) Worte, Byte i in Bits [8*(i mod 4)+7 : 8*(i mod 4)] von Wort 4 + i/4;
//       unbenutzte Bytes des letzten Worts = 0
// h_rssi_e_hi = SYNC_RSSI_E[31:16] = E[37:22] (E = Fensterenergie u38, ARCH §8.2).
`timescale 1ns/1ps
`default_nettype none

module hnap_rxq_pack (
    input  wire        clk,
    input  wire        rst,         // synchron, aktiv 1
    input  wire        hdr_valid,
    output wire        hdr_ready,
    input  wire [3:0]  h_type,
    input  wire [3:0]  h_userid,
    input  wire [2:0]  h_mcs,
    input  wire        h_crc_ok,
    input  wire [11:0] h_len,
    input  wire [15:0] h_frame,
    input  wire [2:0]  h_sf,
    input  wire [1:0]  h_slot,
    input  wire [2:0]  h_kind,
    input  wire        h_parity,
    input  wire [6:0]  h_flags,
    input  wire [31:0] h_cfo,
    input  wire [15:0] h_timing,
    input  wire [15:0] h_rssi_e_hi,
    input  wire        b_valid,
    output wire        b_ready,
    input  wire [7:0]  b_data,
    output wire        wr_valid,
    input  wire        wr_ready,
    output wire [31:0] wr_data,
    output wire        wr_last
);
    localparam [1:0] S_IDLE = 2'd0, S_HDR = 2'd1, S_PAY = 2'd2, S_OUT = 2'd3;

    reg [1:0]  st_r;
    reg [1:0]  hidx_r;
    reg [31:0] w0_r, w1_r, w2_r, w3_r;
    reg [11:0] left_r;              // noch fehlende Nutzdaten-Bytes
    reg [1:0]  bpos_r;
    reg [31:0] acc_r;
    reg        last_r;

    wire [31:0] hword = (hidx_r == 2'd0) ? w0_r :
                        (hidx_r == 2'd1) ? w1_r :
                        (hidx_r == 2'd2) ? w2_r : w3_r;

    assign hdr_ready = (st_r == S_IDLE);
    assign b_ready   = (st_r == S_PAY);
    assign wr_valid  = (st_r == S_HDR) || (st_r == S_OUT);
    assign wr_data   = (st_r == S_HDR) ? hword : acc_r;
    assign wr_last   = (st_r == S_HDR) ? ((hidx_r == 2'd3) && (left_r == 12'd0)) : last_r;

    always @(posedge clk) begin
        if (rst) begin
            st_r   <= S_IDLE;
            hidx_r <= 2'd0;
            w0_r   <= 32'd0;
            w1_r   <= 32'd0;
            w2_r   <= 32'd0;
            w3_r   <= 32'd0;
            left_r <= 12'd0;
            bpos_r <= 2'd0;
            acc_r  <= 32'd0;
            last_r <= 1'b0;
        end else begin
            case (st_r)
                S_IDLE: begin
                    if (hdr_valid) begin
                        w0_r   <= {8'hA5, h_type, h_userid, h_mcs, h_crc_ok, h_len};
                        w1_r   <= {h_frame, h_sf, h_slot, h_kind, h_parity, h_flags};
                        w2_r   <= h_cfo;
                        w3_r   <= {h_timing, h_rssi_e_hi};
                        left_r <= h_len;
                        hidx_r <= 2'd0;
                        st_r   <= S_HDR;
                    end
                end
                S_HDR: begin
                    if (wr_ready) begin
                        hidx_r <= hidx_r + 2'd1;
                        if (hidx_r == 2'd3) begin
                            bpos_r <= 2'd0;
                            acc_r  <= 32'd0;
                            st_r   <= (left_r == 12'd0) ? S_IDLE : S_PAY;
                        end
                    end
                end
                S_PAY: begin
                    if (b_valid) begin
                        case (bpos_r)
                            2'd0: acc_r[7:0]   <= b_data;
                            2'd1: acc_r[15:8]  <= b_data;
                            2'd2: acc_r[23:16] <= b_data;
                            default: acc_r[31:24] <= b_data;
                        endcase
                        bpos_r <= bpos_r + 2'd1;
                        left_r <= left_r - 12'd1;
                        if (bpos_r == 2'd3 || left_r == 12'd1) begin
                            last_r <= (left_r == 12'd1);
                            st_r   <= S_OUT;
                        end
                    end
                end
                default: begin // S_OUT
                    if (wr_ready) begin
                        bpos_r <= 2'd0;
                        acc_r  <= 32'd0;
                        st_r   <= last_r ? S_IDLE : S_PAY;
                    end
                end
            endcase
        end
    end
endmodule

`default_nettype wire
