// synth_top.v - Syntheserahmen für make synth (nur Prüfstand): ng_ldpc_dec_core an Port b von ng_ldpc_rom, Port a des
// ROM nach außen geführt (dort sitzt später der Kodierer), damit die Wege ROM -> Decoder im Takt geprüft werden und
// nichts wegoptimiert wird. Die ROM-Dateien legt synth_ooc.tcl in das Arbeitsverzeichnis von Vivado.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_dec_core_synth (
    input  wire        clk,
    input  wire        rst,
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [45:0] job_maske,
    input  wire [4:0]  job_maxit,
    output wire        job_err,
    input  wire        ld_valid,
    output wire        ld_ready,
    input  wire [13:0] ld_addr,
    input  wire [8:0]  ld_data,
    input  wire        ld_last,
    output wire        out_valid,
    output wire [7:0]  out_data,
    output wire        out_last,
    input  wire        out_ready,
    output wire [4:0]  out_its,
    output wire        out_merker,
    output wire        busy,
    output wire        it_puls,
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

    ng_ldpc_rom #(.KANTEN_DATEI("ldpc_kanten.hex"), .TABELLE_DATEI("ldpc_tabelle.hex")) u_rom (
        .clk(clk),
        .a_ken(a_ken), .a_kaddr(a_kaddr), .a_kdata(a_kdata),
        .a_ten(a_ten), .a_taddr(a_taddr), .a_tdata(a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );

    ng_ldpc_dec_core u_dec (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_maske(job_maske),
        .job_maxit(job_maxit), .job_err(job_err),
        .ld_valid(ld_valid), .ld_ready(ld_ready), .ld_addr(ld_addr), .ld_data(ld_data), .ld_last(ld_last),
        .out_valid(out_valid), .out_data(out_data), .out_last(out_last), .out_ready(out_ready),
        .out_its(out_its), .out_merker(out_merker), .busy(busy), .it_puls(it_puls),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );
endmodule

`default_nettype wire
