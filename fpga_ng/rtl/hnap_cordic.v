// hnap_cordic.v - serieller CORDIC, Vektor- und Rotationsmodus (AP-15, ARCH §6.3)
//
// Bitgenaue Nachbildung von model/hnap_fxp/cordic.py (normativ, AP-M1; docs/abweichungen/
// apm1.md A3). Ablauf beider Modi:
//   1. Vorrotation um pi (Vorzeichenwechsel von x und y), Restwinkel in [-pi/2, +pi/2]:
//        Vektormodus    wenn x < 0;               z = pi (als -2^23)
//        Rotationsmodus wenn |angle| > pi/2;      z = angle - pi (Umlauf)
//   2. Blocknormierung: s = Zahl der fuehrenden Nullen von max(|x|, |y|) in 24 bit (0..23),
//      beide Komponenten um s + 2 nach links (2 Schutzbits), interne Breite 30 bit.
//   3. 18 Iterationen i = 0..17 mit arithmetischer Schiebung (>>> i), Winkelakkumulator z
//      24 bit (2^24 = 2 pi), ATAN[i] = round(atan(2^-i) / (2 pi) * 2^24).
//   4. Gewinnausgleich (v * 79594 + 2^16) >>> 17, in zwei Takten auf einem 18x18-Multiplizierer
//      (ein DSP48): v = vh * 2^17 + vl  ->  lo = (79594 * vl + 2^16) >> 17, dann 79594 * vh + lo.
//
// in_mode = 0, Vektormodus:   out_phase s18 (2^18 = 2 pi; +pi erscheint als -2^17),
//                             out_mag_m u28 und out_exp u5: Betrag = out_mag_m / 2^(out_exp + 2),
//                             out_mag u25 = ganzzahlig gerundeter Betrag,
//                             out_zero = 1 bei x = y = 0 (dann phase = mag = mag_m = exp = 0).
// in_mode = 1, Rotationsmodus: (out_xr + j out_yr) = (in_x + j in_y) * exp(j in_angle),
//                             s25, gewinnkompensiert, gerundet.
// Die nicht zum Modus gehoerenden Ausgaenge sind 0.
//
// Schnittstelle VR: Uebernahme bei in_valid & in_ready; out_valid bleibt mit stabilen Daten
// stehen, bis out_ready = 1. in_tag wird unveraendert als out_tag ausgegeben (Kennung des
// Auftraggebers fuer einen vorgeschalteten Arbiter, ARCH §6.3).
// Latenz (Uebernahmetakt bis erster Takt mit out_valid): Vektor 24, Rotation 26 Takte,
// unabhaengig von den Daten. Ein Auftrag zur Zeit; in_ready = 1 nur im Ruhezustand.
`timescale 1ns/1ps
`default_nettype none

module hnap_cordic #(
    parameter TAGW = 4                      // Breite der durchgereichten Kennung, >= 1
) (
    input  wire                   clk,
    input  wire                   rst,      // synchron, aktiv 1
    input  wire                   in_valid,
    output wire                   in_ready,
    input  wire                   in_mode,  // 0 = Vektor, 1 = Rotation
    input  wire signed [23:0]     in_x,
    input  wire signed [23:0]     in_y,
    input  wire signed [17:0]     in_angle, // nur Rotationsmodus
    input  wire [TAGW-1:0]        in_tag,
    output wire                   out_valid,
    input  wire                   out_ready,
    output reg                    out_mode,
    output reg  [TAGW-1:0]        out_tag,
    output reg  signed [17:0]     out_phase,
    output reg  [24:0]            out_mag,
    output reg  [27:0]            out_mag_m,
    output reg  [4:0]             out_exp,
    output reg                    out_zero,
    output reg  signed [24:0]     out_xr,
    output reg  signed [24:0]     out_yr
);
    localparam [3:0] S_IDLE = 4'd0,
                     S_N1   = 4'd1,     // Betraege, fuehrende Nullen
                     S_N2   = 4'd2,     // Normierungsschiebung
                     S_IT   = 4'd3,     // 18 Iterationen
                     S_MA   = 4'd4,     // Gewinnausgleich x, unterer Teil
                     S_MB   = 4'd5,     // Gewinnausgleich x, oberer Teil
                     S_MC   = 4'd6,     // Ausgabe 1 (Vektor: fertig); Gewinnausgleich y, unterer Teil
                     S_MD   = 4'd7,     // Gewinnausgleich y, oberer Teil (nur Rotation)
                     S_ME   = 4'd8,     // Ausgabe 2 (nur Rotation)
                     S_OUT  = 4'd9;

    localparam signed [17:0] KINV   = 18'sd79594;    // round(2^17 / K), K = prod sqrt(1 + 4^-i)
    localparam signed [17:0] K_HALF = 18'sd65536;    // 2^16
    localparam [4:0]         I_LAST = 5'd17;

    function [23:0] atan_tab;
        input [4:0] i;
        begin
            case (i)
            5'd0 : atan_tab = 24'd2097152;
            5'd1 : atan_tab = 24'd1238021;
            5'd2 : atan_tab = 24'd654136;
            5'd3 : atan_tab = 24'd332050;
            5'd4 : atan_tab = 24'd166669;
            5'd5 : atan_tab = 24'd83416;
            5'd6 : atan_tab = 24'd41718;
            5'd7 : atan_tab = 24'd20860;
            5'd8 : atan_tab = 24'd10430;
            5'd9 : atan_tab = 24'd5215;
            5'd10: atan_tab = 24'd2608;
            5'd11: atan_tab = 24'd1304;
            5'd12: atan_tab = 24'd652;
            5'd13: atan_tab = 24'd326;
            5'd14: atan_tab = 24'd163;
            5'd15: atan_tab = 24'd81;
            5'd16: atan_tab = 24'd41;
            5'd17: atan_tab = 24'd20;
            default: atan_tab = 24'd0;
            endcase
        end
    endfunction

    // Zahl der fuehrenden Nullen eines 24-bit-Worts (0..23); 0 bei v = 0
    function [4:0] lzc24;
        input [23:0] v;
        integer k;
        begin
            lzc24 = 5'd0;
            for (k = 0; k < 24; k = k + 1)
                if (v[k])
                    lzc24 = 5'd23 - k[4:0];
        end
    endfunction

    reg [3:0]         state_r;
    reg               mode_r;
    reg signed [29:0] x_r;
    reg signed [29:0] y_r;
    reg signed [23:0] z_r;
    reg [4:0]         s_r;          // Normierungsschiebung 0..23
    reg [4:0]         sh_r;         // s + 2
    reg [4:0]         i_r;
    reg               zero_r;
    // unterer Teil: Bits [33:17] (79594 * vl + 2^16 < 2^34); oberer Teil: Bits [29:0]
    // (Ergebnis des Gewinnausgleichs, |v * KINV / 2^17| < |v|)
    /* verilator lint_off UNUSEDSIGNAL */
    reg signed [35:0] acc_r;        // KINV * m + c
    /* verilator lint_on UNUSEDSIGNAL */

    // ---------------------------------------------------------------- Laden, Vorrotation
    wire signed [23:0] z_rot    = {in_angle, 6'd0};
    wire               rot_flip = (z_rot > 24'sd4194304) || (z_rot < -24'sd4194304);
    wire               flip     = in_mode ? rot_flip : in_x[23];
    wire signed [23:0] z_load   = in_mode ? {z_rot[23] ^ rot_flip, z_rot[22:0]}
                                          : {in_x[23], 23'd0};
    wire signed [24:0] x_ext    = {in_x[23], in_x};
    wire signed [24:0] y_ext    = {in_y[23], in_y};
    wire signed [24:0] x_pre    = flip ? -x_ext : x_ext;
    wire signed [24:0] y_pre    = flip ? -y_ext : y_ext;

    // ---------------------------------------------------------------- Normierung
    // nach dem Laden gilt |x|, |y| <= 2^23: Betrag passt in 24 bit vorzeichenlos
    wire [23:0] ax    = x_r[24] ? (~x_r[23:0] + 24'd1) : x_r[23:0];
    wire [23:0] ay    = y_r[24] ? (~y_r[23:0] + 24'd1) : y_r[23:0];
    wire [23:0] amax  = ax | ay;                // gleiche Bitlaenge wie max(|x|, |y|)
    wire [4:0]  s_nxt = lzc24(amax);

    // ---------------------------------------------------------------- Iteration
    wire signed [29:0] xs    = x_r >>> i_r;
    wire signed [29:0] ys    = y_r >>> i_r;
    wire signed [23:0] atn   = atan_tab(i_r);
    // Vektor: y >= 0 -> Drehung um -atan; Rotation: z < 0 -> Drehung um -atan
    wire               d_neg = mode_r ? z_r[23] : ~y_r[29];

    // ---------------------------------------------------------------- Gewinnausgleich, Rundung
    wire               sel_y = (state_r == S_MC) || (state_r == S_MD);
    wire               hi    = (state_r == S_MB) || (state_r == S_MD);
    wire signed [29:0] mul_v = sel_y ? y_r : x_r;
    wire signed [17:0] mul_m = hi ? {{5{mul_v[29]}}, mul_v[29:17]} : {1'b0, mul_v[16:0]};
    wire signed [17:0] mul_c = hi ? {1'b0, acc_r[33:17]} : K_HALF;
    wire signed [35:0] mul_c36 = {{18{mul_c[17]}}, mul_c};
    wire signed [35:0] mul_p = KINV * mul_m + mul_c36;      // alle Operanden signed
    wire signed [29:0] kc    = acc_r[29:0];                     // (v*KINV + 2^16) >>> 17
    wire [4:0]         shm1  = sh_r - 5'd1;
    wire signed [30:0] half  = 31'sd1 <<< shm1;
    wire signed [30:0] rsum  = {kc[29], kc} + half;
    // rsh: Ergebnis passt in 25 bit (Model: assert); zrnd: Bits [23:6] = wrap18((z + 32) >>> 6)
    /* verilator lint_off UNUSEDSIGNAL */
    wire signed [30:0] rsh   = rsum >>> sh_r;                   // (kc + 2^(sh-1)) >>> sh
    wire signed [23:0] zrnd  = z_r + 24'sd32;                   // Phase: (z + 32) >>> 6, Umlauf
    /* verilator lint_on UNUSEDSIGNAL */

    assign in_ready  = (state_r == S_IDLE);
    assign out_valid = (state_r == S_OUT);

    always @(posedge clk) begin
        case (state_r)
        S_IDLE: begin
            if (in_valid) begin
                mode_r  <= in_mode;
                out_tag <= in_tag;
                x_r     <= {{5{x_pre[24]}}, x_pre};
                y_r     <= {{5{y_pre[24]}}, y_pre};
                z_r     <= z_load;
                state_r <= S_N1;
            end
        end
        S_N1: begin
            s_r     <= s_nxt;
            sh_r    <= s_nxt + 5'd2;
            zero_r  <= (amax == 24'd0);
            state_r <= S_N2;
        end
        S_N2: begin
            x_r     <= x_r <<< sh_r;
            y_r     <= y_r <<< sh_r;
            i_r     <= 5'd0;
            state_r <= S_IT;
        end
        S_IT: begin
            if (d_neg) begin
                x_r <= x_r + ys;
                y_r <= y_r - xs;
                z_r <= z_r + atn;
            end else begin
                x_r <= x_r - ys;
                y_r <= y_r + xs;
                z_r <= z_r - atn;
            end
            i_r <= i_r + 5'd1;
            if (i_r == I_LAST)
                state_r <= S_MA;
        end
        S_MA: begin
            acc_r   <= mul_p;
            state_r <= S_MB;
        end
        S_MB: begin
            acc_r   <= mul_p;
            state_r <= S_MC;
        end
        S_MC: begin
            acc_r    <= mul_p;
            out_mode <= mode_r;
            if (mode_r) begin
                out_phase <= 18'sd0;
                out_mag   <= 25'd0;
                out_mag_m <= 28'd0;
                out_exp   <= 5'd0;
                out_zero  <= 1'b0;
                out_xr    <= rsh[24:0];
                state_r   <= S_MD;
            end else begin
                out_phase <= zero_r ? 18'sd0 : zrnd[23:6];
                out_mag   <= rsh[24:0];
                out_mag_m <= kc[27:0];
                out_exp   <= s_r;
                out_zero  <= zero_r;
                out_xr    <= 25'sd0;
                out_yr    <= 25'sd0;
                state_r   <= S_OUT;
            end
        end
        S_MD: begin
            acc_r   <= mul_p;
            state_r <= S_ME;
        end
        S_ME: begin
            out_yr  <= rsh[24:0];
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
