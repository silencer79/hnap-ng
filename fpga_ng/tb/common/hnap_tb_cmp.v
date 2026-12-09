// hnap_tb_cmp.v - Vergleich eines Datenstroms mit einer $readmemh-Sollwertdatei (AP-00)
//
// Mit Maske und Toleranz; Ergebnis ueber Exit-Code ($fatal) und genau eine feste
// Ergebniszeile "HNAP_TB_RESULT <NAME> PASS|FAIL ..." (D08 §8.9, PLAN §1 Regel 3).
//
// Gebrauch: jedes Wort mit valid=1 wird der Reihe nach mit Wort n der Sollwertdatei
// verglichen. Ein Puls auf done schliesst ab: PASS nur, wenn kein Wort abwich UND die
// Zahl der verglichenen Worte gleich der Zahl der Sollworte ist. Bei FAIL: $fatal(1)
// (vvp-Exit-Code 1). Bei PASS setzt das Modul finished=1; die Testbench beendet die
// Simulation selbst. Ein Wort mit X/Z-Bits (nach Maske) zaehlt immer als Abweichung.
// Die Testbench braucht einen eigenen Watchdog, der mit $fatal endet, falls done
// nie kommt.
//
// Sollwerte: Datei FILE (ein Wort je Zeile, //-Kommentare erlaubt, wie von
// tools/vec2hex.py geschrieben). Sollwertzahl: NEXP >= 0 fest vorgegeben, sonst (-1)
// = Zahl der aus der Datei geladenen Worte (erstes nicht geladenes Wort bleibt X).
// Ist NEXP vorgegeben und die Datei kuerzer oder laenger: FAIL beim Start.
//
// Maske: MASK-Bits = 1 werden verglichen, 0 ignoriert (auf Ist- und Sollwert angewandt).
// Toleranz: das Wort besteht aus NFIELD gleich breiten Feldern (WIDTH/NFIELD bit, Feld 0
// in den unteren Bits). Je Feld gilt |ist - soll| <= TOL; SIGNED=1 deutet die Felder als
// Zweierkomplement (nach der Maske), SIGNED=0 als vorzeichenlos. TOL=0 = bitgenau.
//
// Laufzeit-Uebersteuerung je Instanz (NAME = Praefix):
//   +<NAME>_exp=<datei>   Sollwertdatei
//   +<NAME>_rpt=<datei>   Berichtsdatei, eine Zeile:
//                         "<PASS|FAIL> <n_exp> <n_cmp> <n_err> <erster Fehlerindex|-1>"
//   +<NAME>_tol=<dez>     Toleranz
//   +<NAME>_mask=<hex>    Maske
// Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module hnap_tb_cmp #(
    parameter               NAME      = "cmp",
    parameter               FILE      = "",
    parameter               WIDTH     = 8,
    parameter               DEPTH     = 1024,
    parameter               NEXP      = -1,
    parameter [WIDTH-1:0]   MASK      = {WIDTH{1'b1}},
    parameter               NFIELD    = 1,
    parameter               TOL       = 0,
    parameter               SIGNED    = 1,
    parameter               MAX_PRINT = 8
) (
    input  wire             clk,
    input  wire             rst,
    input  wire             valid,
    input  wire [WIDTH-1:0] data,
    input  wire             done,
    output reg              finished,
    output wire [31:0]      n_cmp,
    output wire [31:0]      n_err
);
    localparam FW = WIDTH / NFIELD;   // Feldbreite, 1..64
    localparam DW = 66;               // Rechenbreite der Differenz

    integer           n_cmp_r;
    integer           n_err_r;

    reg [WIDTH-1:0]   exp_mem [0:DEPTH];   // ein Wort mehr: erkennt zu lange Dateien
    reg [WIDTH-1:0]   mask_r;
    reg [8*1024-1:0]  exp_file_r;
    reg [8*1024-1:0]  rpt_file_r;
    reg               rpt_en_r;
    integer           tol_r;
    integer           n_exp_r;
    integer           first_err_r;
    integer           i;
    integer           fd;
    reg               start_fail_r;

    // 1 = Abweichung in mindestens einem Feld
    function field_mismatch;
        input [WIDTH-1:0] a;
        input [WIDTH-1:0] e;
        integer             f;
        reg [WIDTH-1:0]     am;
        reg [WIDTH-1:0]     em;
        reg signed [DW-1:0] fa;
        reg signed [DW-1:0] fe;
        reg signed [DW-1:0] d;
        reg signed [DW-1:0] tol_w;
        reg                 bad;
        begin
            am  = a & mask_r;
            em  = e & mask_r;
            bad = 1'b0;
            tol_w = {{(DW-32){tol_r[31]}}, tol_r};
            if ((^am) === 1'bx || (^em) === 1'bx)
                bad = 1'b1;
            for (f = 0; f < NFIELD; f = f + 1) begin
                fa = {{(DW-FW){(SIGNED != 0) ? am[f*FW + FW - 1] : 1'b0}}, am[f*FW +: FW]};
                fe = {{(DW-FW){(SIGNED != 0) ? em[f*FW + FW - 1] : 1'b0}}, em[f*FW +: FW]};
                d  = fa - fe;
                if (d < 0)
                    d = -d;
                if (d > tol_w)
                    bad = 1'b1;
            end
            field_mismatch = bad;
        end
    endfunction

    task write_report;
        input pass;
        begin
            if (rpt_en_r) begin
                fd = $fopen(rpt_file_r, "w");
                if (fd == 0)
                    $fatal(1, "hnap_tb_cmp %0s: Berichtsdatei nicht schreibbar", NAME);
                if (pass)
                    $fwrite(fd, "PASS %0d %0d %0d %0d\n", n_exp_r, n_cmp_r, n_err_r, first_err_r);
                else
                    $fwrite(fd, "FAIL %0d %0d %0d %0d\n", n_exp_r, n_cmp_r, n_err_r, first_err_r);
                $fclose(fd);
            end
        end
    endtask

    initial begin
        n_cmp_r      = 0;
        n_err_r      = 0;
        first_err_r  = -1;
        start_fail_r = 1'b0;
        if (WIDTH % NFIELD != 0 || FW < 1 || FW > 64)
            $fatal(1, "hnap_tb_cmp %0s: WIDTH/NFIELD muss ganzzahlig 1..64 sein", NAME);
        /* verilator lint_off WIDTHEXPAND */
        if (!$value$plusargs({NAME, "_exp=%s"}, exp_file_r))
            exp_file_r = FILE;
        /* verilator lint_on WIDTHEXPAND */
        rpt_en_r = 1'b0;
        if ($value$plusargs({NAME, "_rpt=%s"}, rpt_file_r))
            rpt_en_r = 1'b1;
        if (!$value$plusargs({NAME, "_tol=%d"}, tol_r))
            tol_r = TOL;
        if (!$value$plusargs({NAME, "_mask=%h"}, mask_r))
            mask_r = MASK;
        for (i = 0; i <= DEPTH; i = i + 1)
            exp_mem[i] = {WIDTH{1'bx}};
        $readmemh(exp_file_r, exp_mem);
        n_exp_r = 0;
        while (n_exp_r <= DEPTH && (^exp_mem[n_exp_r]) !== 1'bx)
            n_exp_r = n_exp_r + 1;
        if (n_exp_r > DEPTH) begin
            $display("HNAP_TB_RESULT %0s FAIL Sollwertdatei laenger als DEPTH=%0d", NAME, DEPTH);
            start_fail_r = 1'b1;
        end else if (NEXP >= 0 && n_exp_r != NEXP) begin
            $display("HNAP_TB_RESULT %0s FAIL Sollwertdatei hat %0d Worte, NEXP=%0d",
                     NAME, n_exp_r, NEXP);
            start_fail_r = 1'b1;
        end else if (NEXP < 0 && n_exp_r == 0) begin
            $display("HNAP_TB_RESULT %0s FAIL Sollwertdatei leer oder nicht lesbar", NAME);
            start_fail_r = 1'b1;
        end
        if (start_fail_r) begin
            write_report(1'b0);
            $fatal(1, "hnap_tb_cmp %0s: Sollwertdatei unbrauchbar", NAME);
        end
    end

    assign n_cmp = n_cmp_r;
    assign n_err = n_err_r;

    initial finished = 1'b0;

    always @(posedge clk) begin
        if (rst) begin
            finished    <= 1'b0;
            n_cmp_r      = 0;
            n_err_r      = 0;
            first_err_r  = -1;
        end else if (!finished) begin
            if (valid) begin
                if (n_cmp_r >= n_exp_r) begin
                    if (n_err_r < MAX_PRINT)
                        $display("hnap_tb_cmp %0s: ueberzaehliges Wort %0d: ist=%h (t=%0t)",
                                 NAME, n_cmp_r, data, $time);
                    if (first_err_r < 0)
                        first_err_r = n_cmp_r;
                    n_err_r = n_err_r + 1;
                end else if (field_mismatch(data, exp_mem[n_cmp_r])) begin
                    if (n_err_r < MAX_PRINT)
                        $display("hnap_tb_cmp %0s: Abweichung Wort %0d: ist=%h soll=%h maske=%h tol=%0d (t=%0t)",
                                 NAME, n_cmp_r, data, exp_mem[n_cmp_r], mask_r, tol_r, $time);
                    if (first_err_r < 0)
                        first_err_r = n_cmp_r;
                    n_err_r = n_err_r + 1;
                end
                n_cmp_r = n_cmp_r + 1;
            end
            if (done) begin
                if (n_err_r == 0 && n_cmp_r == n_exp_r) begin
                    $display("HNAP_TB_RESULT %0s PASS n_exp=%0d n_cmp=%0d n_err=0",
                             NAME, n_exp_r, n_cmp_r);
                    write_report(1'b1);
                    finished <= 1'b1;
                end else begin
                    $display("HNAP_TB_RESULT %0s FAIL n_exp=%0d n_cmp=%0d n_err=%0d erster_fehler=%0d",
                             NAME, n_exp_r, n_cmp_r, n_err_r, first_err_r);
                    write_report(1'b0);
                    $fatal(1, "hnap_tb_cmp %0s: Vergleich fehlgeschlagen", NAME);
                end
            end
        end
    end
endmodule

`default_nettype wire
