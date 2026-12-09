// hnap_divu.v - serieller vorzeichenloser Dividierer u24 / u24 -> u24 (AP-15, ARCH §6.3)
//
// Bitgenaue Nachbildung von model/hnap_fxp/divu.py (normativ, AP-M1; docs/abweichungen/
// apm1.md A4), Schema divu_serial: rueckstellende Division, ein Quotientenbit je Takt,
// MSB zuerst, 24 + FRAC Schritte.
//   out_q   = floor(in_n * 2^FRAC / in_d)  (Abschneiden), u24 mit FRAC Nachkommabits
//   out_r   = (in_n * 2^FRAC) mod in_d
//   out_ovf = 1, wenn der Quotient nicht in 24 bit passt: out_q = 2^24 - 1, out_r = 0
//   out_dbz = 1 bei in_d = 0:                             out_q = 2^24 - 1, out_r = 0, out_ovf = 1
//
// Schnittstelle VR: Uebernahme bei in_valid & in_ready; out_valid bleibt mit stabilen Daten
// stehen, bis out_ready = 1. in_tag wird unveraendert als out_tag ausgegeben.
// Latenz (Uebernahmetakt bis erster Takt mit out_valid): 25 + FRAC Takte, unabhaengig von
// den Daten (auch bei Division durch 0). Ein Auftrag zur Zeit.
`timescale 1ns/1ps
`default_nettype none

module hnap_divu #(
    parameter FRAC = 0,                     // Nachkommabits des Quotienten, 0..24
    parameter TAGW = 4                      // Breite der durchgereichten Kennung, >= 1
) (
    input  wire              clk,
    input  wire              rst,           // synchron, aktiv 1
    input  wire              in_valid,
    output wire              in_ready,
    input  wire [23:0]       in_n,
    input  wire [23:0]       in_d,
    input  wire [TAGW-1:0]   in_tag,
    output wire              out_valid,
    input  wire              out_ready,
    output wire [23:0]       out_q,
    output wire [23:0]       out_r,
    output wire              out_ovf,
    output wire              out_dbz,
    output reg  [TAGW-1:0]   out_tag
);
    localparam [1:0] S_IDLE = 2'd0,
                     S_RUN  = 2'd1,
                     S_OUT  = 2'd2;
    localparam integer NSTEP    = 24 + FRAC;
    localparam [5:0]   CNT_INIT = NSTEP[5:0] - 6'd1;    // Bitnummer des ersten Schritts
    localparam [5:0]   QW       = 6'd24;

    reg [1:0]  state_r;
    reg [23:0] num_r;       // Dividend, MSB zuerst; nach 24 Schritten folgen die FRAC Nullen
    reg [23:0] d_r;
    reg [23:0] rem_r;
    reg [23:0] q_r;
    reg [5:0]  cnt_r;       // Bitnummer des laufenden Schritts, NSTEP-1 .. 0
    reg        ovf_r;
    reg        dbz_r;

    wire [24:0] rem_sh = {rem_r, num_r[23]};
    wire        qbit   = (rem_sh >= {1'b0, d_r});
    wire [23:0] rem_sb = rem_sh[23:0] - d_r;            // gueltig bei qbit: Ergebnis < d

    assign in_ready  = (state_r == S_IDLE);
    assign out_valid = (state_r == S_OUT);
    assign out_q     = ovf_r ? 24'hFFFFFF : q_r;
    assign out_r     = ovf_r ? 24'd0 : rem_r;
    assign out_ovf   = ovf_r;
    assign out_dbz   = dbz_r;

    always @(posedge clk) begin
        case (state_r)
        S_IDLE: begin
            if (in_valid) begin
                num_r   <= in_n;
                d_r     <= in_d;
                rem_r   <= 24'd0;
                q_r     <= 24'd0;
                cnt_r   <= CNT_INIT;
                ovf_r   <= (in_d == 24'd0);
                dbz_r   <= (in_d == 24'd0);
                out_tag <= in_tag;
                state_r <= S_RUN;
            end
        end
        S_RUN: begin
            rem_r <= qbit ? rem_sb : rem_sh[23:0];
            q_r   <= {q_r[22:0], qbit};
            num_r <= {num_r[22:0], 1'b0};
            if (qbit && cnt_r >= QW)
                ovf_r <= 1'b1;                           // Quotientenbit oberhalb von 24 bit
            cnt_r <= cnt_r - 6'd1;
            if (cnt_r == 6'd0)
                state_r <= S_OUT;
        end
        S_OUT: begin
            if (out_ready)
                state_r <= S_IDLE;
        end
        default: state_r <= S_IDLE;
        endcase
        if (rst)
            state_r <= S_IDLE;
    end
endmodule

`default_nettype wire
