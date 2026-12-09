// hnap_tb_strobe.v - Strobe-Generator fuer Testbenches (AP-00, ARCH §4.2, PLAN §1 Regel 5)
//
// Erzeugt smp_stb (ein clk-Takt breit) in einem von zwei Rastern:
//   Modus 0: fest CPS_FIXED Takte je Abtastwert (128 = CPS_MIN; Ratenwandler-TBs: 160)
//   Modus 1: CPS_A / CPS_B im Wechsel (390, 391, 390, ... = Jitter des 100-MHz-FCLK0)
// Der Modus kommt aus dem Parameter MODE und laesst sich je Lauf mit
// +hnap_strobe_mode=<0|1> ueberschreiben (ein Kompilat, zwei Laeufe).
// "Takte je Abtastwert" = Abstand zweier aufeinanderfolgender smp_stb in clk-Takten.
// Der erste Strobe kommt START_GAP Takte nach dem ersten Takt mit rst=0 und run=1.
// run=0 haelt den Zaehler an (kein Strobe), das Raster laeuft danach weiter.
// Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module hnap_tb_strobe #(
    parameter MODE      = 0,
    parameter CPS_FIXED = 128,
    parameter CPS_A     = 390,
    parameter CPS_B     = 391,
    parameter START_GAP = 16
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        run,
    output reg         smp_stb,
    output reg  [31:0] smp_cnt,   // Zahl der bisher ausgegebenen Strobes
    output wire [31:0] mode_o     // wirksamer Modus (nach Plusarg)
);
    integer mode_r;
    integer cnt_r;
    reg     phase_r;

    initial begin
        if (!$value$plusargs("hnap_strobe_mode=%d", mode_r))
            mode_r = MODE;
        if (mode_r != 0 && mode_r != 1) begin
            $display("HNAP_TB_RESULT strobe FAIL unbekannter Modus %0d", mode_r);
            $fatal(1, "hnap_tb_strobe: Modus muss 0 oder 1 sein");
        end
        if (CPS_FIXED < 2 || CPS_A < 2 || CPS_B < 2 || START_GAP < 1)
            $fatal(1, "hnap_tb_strobe: Perioden muessen >= 2 sein, START_GAP >= 1");
    end

    assign mode_o = mode_r;

    always @(posedge clk) begin
        if (rst) begin
            smp_stb <= 1'b0;
            smp_cnt <= 32'd0;
            cnt_r   <= START_GAP - 1;
            phase_r <= 1'b0;
        end else if (run) begin
            if (cnt_r == 0) begin
                smp_stb <= 1'b1;
                smp_cnt <= smp_cnt + 32'd1;
                if (mode_r == 0)
                    cnt_r <= CPS_FIXED - 1;
                else
                    cnt_r <= (phase_r ? CPS_B : CPS_A) - 1;
                phase_r <= ~phase_r;
            end else begin
                smp_stb <= 1'b0;
                cnt_r   <= cnt_r - 1;
            end
        end else begin
            smp_stb <= 1'b0;
        end
    end
endmodule

`default_nettype wire
