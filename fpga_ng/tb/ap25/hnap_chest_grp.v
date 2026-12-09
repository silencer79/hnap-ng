// hnap_chest_grp.v - nur fuer die informative Synthese von tb/ap25 (synth_ooc.tcl):
// hnap_chest mit direkt angeschlossenem hnap_cordic und hnap_divu #(FRAC = 17), wie in der
// Paket-Testbench (ARCH §6.8 N3; im Gesamtentwurf sitzt dazwischen der Arbiter von hnap_rx_top).
`timescale 1ns/1ps
`default_nettype none

module hnap_chest_grp #(
    parameter PROJ_FILE = "chest_proj.hex",
    parameter S1_FILE   = "s1_sign.hex"
) (
    input  wire                 clk,
    input  wire                 rst,
    input  wire                 x_valid,
    input  wire [5:0]           x_idx,
    input  wire signed [23:0]   x_re,
    input  wire signed [23:0]   x_im,
    input  wire                 start,
    input  wire [3:0]           start_e,
    output wire                 busy,
    output wire                 r_valid,
    output wire [5:0]           r_idx,
    output wire [5:0]           r_bin,
    output wire signed [17:0]   r_re,
    output wire signed [17:0]   r_im,
    output wire                 r_last,
    output wire signed [6:0]    rexp,
    output wire                 done
);
    wire               c_in_valid, c_in_ready, c_in_mode, c_out_valid, c_out_ready;
    wire signed [23:0] c_in_x, c_in_y;
    wire signed [17:0] c_in_angle;
    wire [3:0]         c_in_tag;
    wire signed [17:0] k_out_phase;
    wire [24:0]        k_out_mag;
    wire signed [24:0] k_out_xr, k_out_yr;
    wire               d_in_valid, d_in_ready, d_out_valid, d_out_ready;
    wire [23:0]        d_in_n, d_in_d, v_out_q;
    wire [3:0]         d_in_tag;
    /* verilator lint_off UNUSEDSIGNAL */
    wire               k_out_mode, k_out_zero, v_out_ovf, v_out_dbz;
    wire [3:0]         k_out_tag, v_out_tag;
    wire [27:0]        k_out_mag_m;
    wire [4:0]         k_out_exp;
    wire [23:0]        v_out_r;
    /* verilator lint_on UNUSEDSIGNAL */

    hnap_chest #(.TAGW(4), .TAG(4'd2), .PROJ_FILE(PROJ_FILE), .S1_FILE(S1_FILE)) u_chest (
        .clk(clk), .rst(rst),
        .x_valid(x_valid), .x_idx(x_idx), .x_re(x_re), .x_im(x_im),
        .start(start), .start_e(start_e), .busy(busy),
        .cor_in_valid(c_in_valid), .cor_in_ready(c_in_ready), .cor_in_mode(c_in_mode),
        .cor_in_x(c_in_x), .cor_in_y(c_in_y), .cor_in_angle(c_in_angle), .cor_in_tag(c_in_tag),
        .cor_out_valid(c_out_valid), .cor_out_ready(c_out_ready),
        .cor_out_phase(k_out_phase), .cor_out_mag(k_out_mag), .cor_out_xr(k_out_xr), .cor_out_yr(k_out_yr),
        .div_in_valid(d_in_valid), .div_in_ready(d_in_ready), .div_in_n(d_in_n), .div_in_d(d_in_d),
        .div_in_tag(d_in_tag),
        .div_out_valid(d_out_valid), .div_out_ready(d_out_ready), .div_out_q(v_out_q),
        .r_valid(r_valid), .r_idx(r_idx), .r_bin(r_bin), .r_re(r_re), .r_im(r_im), .r_last(r_last),
        .rexp(rexp), .done(done)
    );

    hnap_cordic #(.TAGW(4)) u_cordic (
        .clk(clk), .rst(rst),
        .in_valid(c_in_valid), .in_ready(c_in_ready), .in_mode(c_in_mode),
        .in_x(c_in_x), .in_y(c_in_y), .in_angle(c_in_angle), .in_tag(c_in_tag),
        .out_valid(c_out_valid), .out_ready(c_out_ready), .out_mode(k_out_mode), .out_tag(k_out_tag),
        .out_phase(k_out_phase), .out_mag(k_out_mag), .out_mag_m(k_out_mag_m), .out_exp(k_out_exp),
        .out_zero(k_out_zero), .out_xr(k_out_xr), .out_yr(k_out_yr)
    );

    hnap_divu #(.FRAC(17), .TAGW(4)) u_divu (
        .clk(clk), .rst(rst),
        .in_valid(d_in_valid), .in_ready(d_in_ready), .in_n(d_in_n), .in_d(d_in_d), .in_tag(d_in_tag),
        .out_valid(d_out_valid), .out_ready(d_out_ready), .out_q(v_out_q), .out_r(v_out_r),
        .out_ovf(v_out_ovf), .out_dbz(v_out_dbz), .out_tag(v_out_tag)
    );
endmodule

`default_nettype wire
