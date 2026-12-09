// tb_ap32_vithost.v - Testbench-Gegenstueck der Ports x_* von hnap_rx_backend (AP-23) fuer den
// FEC-Job (AP-32). Nur Simulation.
//
// Bildet den Vertrag des zweiten Auftraggebers nach, wie ihn hnap_rx_backend festlegt (Kopf von
// rtl/hnap_rx_backend.v, ARCH §6.8 N7: Namen und Bedeutung der Modulports), mit den ECHTEN
// Modulen hnap_viterbi27 (P = 8) und hnap_ilv_rom (Port b):
//   x_job_valid/x_job_ready  der Auftrag wird erst nach acc_delay Takten mit x_job_valid
//                            angenommen (das Backend koennte den Dekoder gerade selbst belegen)
//   x_sb_re/x_sb_idx         = sb_re/sb_idx des Dekoders, solange der Auftrag laeuft (x_active)
//   x_sb_valid/x_sb_data     -> sb_valid/sb_data des Dekoders
//   x_rom_en/mcs/i -> x_rom_tab  = ROM-Port b (Latenz 1), waehrend x_active
//   x_out_*                  = out_* des Dekoders, waehrend x_active
`timescale 1ns/1ps
`default_nettype none

module tb_ap32_vithost #(
    parameter TAB_FILE = "ilv_tab.hex"
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] acc_delay,
    input  wire        x_job_valid,
    output wire        x_job_ready,
    input  wire [11:0] x_job_nsteps,
    input  wire        x_job_punct,
    output wire        x_active,
    output wire        x_sb_re,
    output wire [11:0] x_sb_idx,
    input  wire        x_sb_valid,
    input  wire [7:0]  x_sb_data,
    input  wire        x_rom_en,
    input  wire [2:0]  x_rom_mcs,
    input  wire [11:0] x_rom_i,
    output wire [11:0] x_rom_tab,
    output wire        x_out_valid,
    output wire [7:0]  x_out_data,
    output wire        x_out_last,
    input  wire        x_out_ready,
    output wire        vit_busy,
    output reg  [31:0] n_jobs
);
    reg  [15:0] wait_r;
    reg         act_r;
    wire        v_job_ready;
    wire        grant = x_job_valid && !act_r && (wait_r >= acc_delay);
    wire        sb_re;
    wire        v_out_valid;
    wire        v_out_last;

    assign x_job_ready = grant && v_job_ready;
    assign x_active    = act_r;
    assign x_sb_re     = sb_re && act_r;
    assign x_out_valid = v_out_valid && act_r;
    assign x_out_last  = v_out_last;

    always @(posedge clk) begin
        if (rst) begin
            wait_r <= 16'd0;
            act_r  <= 1'b0;
            n_jobs <= 32'd0;
        end else begin
            if (!x_job_valid || x_job_ready)
                wait_r <= 16'd0;
            else if (wait_r != 16'hFFFF)
                wait_r <= wait_r + 16'd1;
            if (x_job_valid && x_job_ready) begin
                act_r  <= 1'b1;
                n_jobs <= n_jobs + 32'd1;
            end else if (x_out_valid && x_out_ready && v_out_last) begin
                act_r <= 1'b0;
            end
        end
    end

    hnap_ilv_rom #(.TAB_FILE(TAB_FILE)) u_rom (
        .clk(clk),
        .a_en(1'b0), .a_mcs(3'd0), .a_i(12'd0), .a_tab(),
        .b_en(x_rom_en && act_r), .b_mcs(x_rom_mcs), .b_i(x_rom_i), .b_tab(x_rom_tab)
    );

    hnap_viterbi27 #(.P(8), .DEPTH(2304)) u_vit (
        .clk(clk), .rst(rst),
        .job_valid(grant), .job_ready(v_job_ready),
        .job_nsteps(x_job_nsteps), .job_punct(x_job_punct),
        .sb_re(sb_re), .sb_idx(x_sb_idx),
        .sb_valid(x_sb_valid), .sb_data(x_sb_data),
        .out_valid(v_out_valid), .out_data(x_out_data), .out_last(v_out_last),
        .out_ready(x_out_ready && act_r),
        .busy(vit_busy)
    );
endmodule

`default_nettype wire
