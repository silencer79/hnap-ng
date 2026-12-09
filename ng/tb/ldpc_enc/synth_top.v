// synth_top.v - Syntheserahmen fuer make synth (nur Pruefstand): ng_ldpc_enc an Port a von ng_ldpc_rom, Port b des
// ROM nach aussen gefuehrt (wie spaeter fuer den Decoder), damit die Wege ROM -> Kodierer im Takt geprueft werden und
// nichts wegoptimiert wird. Die ROM-Dateien legt synth_ooc.tcl in das Arbeitsverzeichnis von Vivado.
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_enc_synth (
    input  wire        clk,
    input  wire        rst,
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [1:0]  job_rv,
    output wire        job_err,
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [7:0]  in_data,
    output wire        out_valid,
    output wire        out_bit,
    output wire        out_last,
    input  wire        out_ready,
    output wire        busy,
    input  wire        b_ken,
    input  wire [11:0] b_kaddr,
    output wire [17:0] b_kdata,
    input  wire        b_ten,
    input  wire [9:0]  b_taddr,
    output wire [17:0] b_tdata
);
    wire        rom_ten;
    wire [9:0]  rom_taddr;
    wire [17:0] rom_tdata;
    wire        rom_ken;
    wire [11:0] rom_kaddr;
    wire [17:0] rom_kdata;

    ng_ldpc_rom #(.KANTEN_DATEI("ldpc_kanten.hex"), .TABELLE_DATEI("ldpc_tabelle.hex")) u_rom (
        .clk(clk),
        .a_ken(rom_ken), .a_kaddr(rom_kaddr), .a_kdata(rom_kdata),
        .a_ten(rom_ten), .a_taddr(rom_taddr), .a_tdata(rom_tdata),
        .b_ken(b_ken), .b_kaddr(b_kaddr), .b_kdata(b_kdata),
        .b_ten(b_ten), .b_taddr(b_taddr), .b_tdata(b_tdata)
    );

    ng_ldpc_enc u_enc (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_stufe(job_stufe), .job_rv(job_rv), .job_err(job_err),
        .in_valid(in_valid), .in_ready(in_ready), .in_data(in_data),
        .out_valid(out_valid), .out_bit(out_bit), .out_last(out_last), .out_ready(out_ready), .busy(busy),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );
endmodule

`default_nettype wire
