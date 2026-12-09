// ap16_cmp.v - Vergleich eines Datenstroms mit einer $readmemh-Solldatei (tb/ap16)
//
// Gleiche Bedienung und gleiches Berichtsformat wie tb/common/hnap_tb_cmp.v, aber ohne
// Laengenerkennung ueber X-Worte: die Sollwortzahl kommt als Plusarg. Damit laeuft der
// Vergleich auch im 2-wertigen Verilator (die Laeufe von AP-16 sind mit iverilog zu lang:
// rund 50 000 Takte/s bei bis zu 68 Mio. Takten je Lauf).
//   +<NAME>_exp=<datei>   Solldatei (ein Wort je Zeile)
//   +<NAME>_n=<zahl>      Zahl der Sollworte (das Laufskript uebergibt die Zeilenzahl der
//                         Datei und prueft sie getrennt gegen die erwartete Zahl)
//   +<NAME>_rpt=<datei>   Bericht "<PASS|FAIL> <n_exp> <n_cmp> <n_err> <erster Fehler|-1>"
// Jedes Wort mit valid = 1 wird mit dem naechsten Sollwort verglichen (4-wertig: ein X im
// Istwert ist eine Abweichung). done schliesst ab: PASS nur bei 0 Abweichungen und
// n_cmp == n_exp, sonst $fatal. Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module ap16_cmp #(
    parameter NAME      = "cmp",
    parameter WIDTH     = 8,
    parameter DEPTH     = 1024,
    parameter MAX_PRINT = 8
) (
    input  wire             clk,
    input  wire             rst,
    input  wire             valid,
    input  wire [WIDTH-1:0] data,
    input  wire             done,
    output reg              finished
);
    reg [WIDTH-1:0]  exp_mem [0:DEPTH-1];
    reg [8*1024-1:0] exp_file_r;
    reg [8*1024-1:0] rpt_file_r;
    reg              rpt_en_r;
    integer          n_exp_r, n_cmp_r, n_err_r, first_err_r, fd;

    task write_report;
        input pass;
        begin
            if (rpt_en_r) begin
                fd = $fopen(rpt_file_r, "w");
                if (fd == 0)
                    $fatal(1, "ap16_cmp %0s: Berichtsdatei nicht schreibbar", NAME);
                if (pass)
                    $fwrite(fd, "PASS %0d %0d %0d %0d\n", n_exp_r, n_cmp_r, n_err_r, first_err_r);
                else
                    $fwrite(fd, "FAIL %0d %0d %0d %0d\n", n_exp_r, n_cmp_r, n_err_r, first_err_r);
                $fclose(fd);
            end
        end
    endtask

    initial begin
        finished    = 1'b0;
        n_cmp_r     = 0;
        n_err_r     = 0;
        first_err_r = -1;
        rpt_en_r    = 1'b0;
        /* verilator lint_off WIDTHEXPAND */
        if ($value$plusargs({NAME, "_rpt=%s"}, rpt_file_r))
            rpt_en_r = 1'b1;
        if (!$value$plusargs({NAME, "_exp=%s"}, exp_file_r))
            $fatal(1, "ap16_cmp %0s: +%0s_exp fehlt", NAME, NAME);
        if (!$value$plusargs({NAME, "_n=%d"}, n_exp_r))
            $fatal(1, "ap16_cmp %0s: +%0s_n fehlt", NAME, NAME);
        /* verilator lint_on WIDTHEXPAND */
        if (n_exp_r < 1 || n_exp_r > DEPTH) begin
            $display("HNAP_TB_RESULT %0s FAIL Sollwortzahl %0d ausserhalb 1..%0d", NAME, n_exp_r, DEPTH);
            write_report(1'b0);
            $fatal(1, "ap16_cmp %0s: Sollwortzahl", NAME);
        end
        $readmemh(exp_file_r, exp_mem, 0, n_exp_r - 1);
    end

    always @(posedge clk) begin
        if (!rst && !finished) begin
            if (valid) begin
                if (n_cmp_r >= n_exp_r) begin
                    if (n_err_r < MAX_PRINT)
                        $display("ap16_cmp %0s: ueberzaehliges Wort %0d: ist=%h", NAME, n_cmp_r, data);
                    if (first_err_r < 0)
                        first_err_r = n_cmp_r;
                    n_err_r = n_err_r + 1;
                end else if (data !== exp_mem[n_cmp_r]) begin
                    if (n_err_r < MAX_PRINT)
                        $display("ap16_cmp %0s: Abweichung Wort %0d: ist=%h soll=%h", NAME, n_cmp_r, data,
                                 exp_mem[n_cmp_r]);
                    if (first_err_r < 0)
                        first_err_r = n_cmp_r;
                    n_err_r = n_err_r + 1;
                end
                n_cmp_r = n_cmp_r + 1;
            end
            if (done) begin
                if (n_err_r == 0 && n_cmp_r == n_exp_r) begin
                    $display("HNAP_TB_RESULT %0s PASS n_exp=%0d n_cmp=%0d n_err=0", NAME, n_exp_r, n_cmp_r);
                    write_report(1'b1);
                    finished <= 1'b1;
                end else begin
                    $display("HNAP_TB_RESULT %0s FAIL n_exp=%0d n_cmp=%0d n_err=%0d erster_fehler=%0d",
                             NAME, n_exp_r, n_cmp_r, n_err_r, first_err_r);
                    write_report(1'b0);
                    $fatal(1, "ap16_cmp %0s: Vergleich fehlgeschlagen", NAME);
                end
            end
        end
    end
endmodule

`default_nettype wire
