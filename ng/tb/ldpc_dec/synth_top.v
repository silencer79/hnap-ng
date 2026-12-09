// synth_top.v - Syntheserahmen für make synth (nur Prüfstand): ng_ldpc_dec (H = 8, SB_OFFEN = 8) an Port b von
// ng_ldpc_rom, Port a des ROM nach außen geführt (dort sitzt später der Kodierer), damit die Wege ROM -> Decoder im
// Takt geprüft werden und nichts wegoptimiert wird. Die ROM-Dateien legt synth_ooc.tcl in das Arbeitsverzeichnis.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_synth (
    input  wire        clk,
    input  wire        rst,
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [1:0]  job_rv,
    input  wire        job_neu,
    input  wire [2:0]  job_platz,
    input  wire [4:0]  job_maxit,
    output wire        job_err,
    output wire        sb_re,
    output wire [12:0] sb_idx,
    input  wire        sb_valid,
    input  wire [5:0]  sb_data,
    output wire        out_valid,
    output wire [7:0]  out_data,
    output wire        out_last,
    input  wire        out_ready,
    output wire [4:0]  out_its,
    output wire        out_merker,
    output wire        busy,
    input  wire        a_ken,
    input  wire [11:0] a_kaddr,
    output wire [17:0] a_kdata,
    input  wire        a_ten,
    input  wire [9:0]  a_taddr,
    output wire [17:0] a_tdata
);
    wire        rom_ten;
    wire [9:0]  rom_taddr;
    wire [17:0] rom_tdata;
    wire        rom_ken;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_kdata;
    wire        it_puls;

    ng_ldpc_rom #(.KANTEN_DATEI("ldpc_kanten.hex"), .TABELLE_DATEI("ldpc_tabelle.hex")) u_rom (
        .clk(clk),
        .a_ken(a_ken), .a_kaddr(a_kaddr), .a_kdata(a_kdata),
        .a_ten(a_ten), .a_taddr(a_taddr), .a_tdata(a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );

    ng_ldpc_dec #(.H(8), .SB_OFFEN(8)) u_dec (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_neu(job_neu),
        .job_platz(job_platz), .job_maxit(job_maxit), .job_err(job_err),
        .sb_re(sb_re), .sb_idx(sb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(out_valid), .out_data(out_data), .out_last(out_last), .out_ready(out_ready),
        .out_its(out_its), .out_merker(out_merker), .busy(busy), .it_puls(it_puls),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );

    // it_puls ist eine Prüfhilfe und bleibt im Einbau offen
    wire unused_bits = &{1'b0, it_puls};
endmodule

`default_nettype wire
