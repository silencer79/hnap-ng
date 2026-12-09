// hnap_nco.v - Phasenakkumulator, Sinus-ROM und Mischer (AP-19, ARCH §6.1/§6.3)
//
// Bitgenaue Nachbildung von model/hnap_fxp/nco.py (normativ, AP-M1; docs/abweichungen/apm1.md A5):
//   Phase u32, Frequenzwort s32, 2^32 = 2 pi.
//   Tabellenindex  idx = ((theta + 2^21) >> 22) & 0x3ff   (32-bit-Arithmetik ohne Vorzeichen,
//                  L/src/nco/src/nco.c:359-363), sin = ROM[idx], cos = ROM[(idx + 256) & 0x3ff].
//   ROM: 1024 x s16.15, sin(2 pi i / 1024) * 32768, auf +-32767 begrenzt (rtl/rom/sin1024.hex, AP-01).
//   in_up = 0 (mix_down, y = x * exp(-j theta)):
//        yi = sat16((xi*c + xq*s + 2^14) >> 15),  yq = sat16((xq*c - xi*s + 2^14) >> 15)
//   in_up = 1 (mix_up,   y = x * exp(+j theta)):
//        yi = sat16((xi*c - xq*s + 2^14) >> 15),  yq = sat16((xq*c + xi*s + 2^14) >> 15)
//   in_bypass = 1: y = x unveraendert (kein Produkt mit cos = 32767); die Phase laeuft trotzdem weiter.
//   Phasenfortschaltung nach dem Mischen: der uebernommene Abtastwert wird mit der Phase
//        th = in_set ? in_theta : <Akkumulator>
//   gemischt, danach gilt Akkumulator = (th + dtheta) mod 2^32 (wie nco.Nco.mix_down_step).
//   in_set ohne in_valid laedt den Akkumulator mit in_theta (jederzeit, auch waehrend einer Rechnung;
//   die laufende Rechnung benutzt ihre bei der Uebernahme gelatchte Phase).
//
// Schnittstelle: Uebernahme im Takt mit in_valid & in_ready. Das Ergebnis steht LAT = 7 Takte nach dem
// Uebernahmetakt fuer einen Takt mit out_valid = 1 an (kein Gegendruck; "V" nach ARCH §6). in_ready ist
// im Ruhezustand und im letzten Rechentakt 1: dichteste Folge = ein Abtastwert je 6 Takte.
// out_theta/out_idx/out_sin/out_cos gehoeren zum selben Abtastwert wie out_i/out_q (Pruefung des
// Tabellenindex, Diagnose). theta = Akkumulatorstand = Phase des naechsten Abtastwerts.
//
// Rechenwerk: ein 16x16-Multiplizierer mit Produktregister und ein Addierer/Subtrahierer mit
// Summenregister dahinter (die Form P = Z +- A*B eines einzigen DSP48); die vier Produkte laufen
// nacheinander hindurch. Das ROM hat zwei Leseports (sin, cos) mit registriertem Ausgang (ein RAMB18).
`timescale 1ns/1ps
`default_nettype none

module hnap_nco #(
    parameter ROM_FILE = "sin1024.hex"      // $readmemh, 1024 x 16 bit (rtl/rom/sin1024.hex)
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    input  wire               in_set,       // Phase aus in_theta statt aus dem Akkumulator
    input  wire [31:0]        in_theta,
    input  wire [31:0]        dtheta,       // Frequenzwort s32 (Zweierkomplement)
    input  wire               in_valid,
    output wire               in_ready,
    input  wire               in_up,        // 0 = mix_down, 1 = mix_up
    input  wire               in_bypass,    // 1 = y = x
    input  wire signed [15:0] in_i,
    input  wire signed [15:0] in_q,
    output reg                out_valid,
    output reg  signed [15:0] out_i,
    output reg  signed [15:0] out_q,
    output reg  [31:0]        out_theta,
    output reg  [9:0]         out_idx,
    output reg  signed [15:0] out_sin,
    output reg  signed [15:0] out_cos,
    output wire [31:0]        theta
);
    localparam [2:0] S_IDLE = 3'd0,
                     S_M0   = 3'd1,     // m <= xi*c
                     S_M1   = 3'd2,     // m <= xq*s, acc <= xi*c
                     S_M2   = 3'd3,     // m <= xq*c, acc <= xi*c +- xq*s
                     S_M3   = 3'd4,     // m <= xi*s, acc <= xq*c, si <= Summe I
                     S_M4   = 3'd5,     //            acc <= xq*c -+ xi*s
                     S_M5   = 3'd6;     // Ausgabe; naechste Uebernahme moeglich

    reg [15:0]        rom [0:1023];
    initial $readmemh(ROM_FILE, rom);

    reg [2:0]         st_r;
    reg [31:0]        ph_r;             // Phasenakkumulator
    reg [31:0]        th_r;             // Phase des laufenden Abtastwerts
    reg signed [15:0] xi_r;
    reg signed [15:0] xq_r;
    reg               up_r;
    reg               byp_r;
    reg [15:0]        rom_s_r;          // ROM-Ausgangsregister
    reg [15:0]        rom_c_r;
    reg signed [31:0] m_r;              // Produktregister
    reg signed [32:0] acc_r;            // Summenregister (zusammen mit m_r ein DSP48: P = Z +- M)
    reg [18:0]        si_r;             // Summe der I-Komponente, Bits [32:14]

    assign in_ready = (st_r == S_IDLE) || (st_r == S_M5);
    assign theta    = ph_r;

    wire        acc_w = in_valid & in_ready;
    wire [31:0] th_w  = in_set ? in_theta : ph_r;
    // ((th + 2^21) >> 22) & 0x3ff  =  (th[31:22] + th[21]) mod 1024
    wire [9:0]  ia_w  = th_w[31:22] + {9'd0, th_w[21]};
    wire [9:0]  ic_w  = ia_w + 10'd256;

    // ROM, zwei Leseports, Lesen nur bei Uebernahme (Ausgang haelt bis zur naechsten)
    always @(posedge clk) begin
        if (acc_w) begin
            rom_s_r <= rom[ia_w];
            rom_c_r <= rom[ic_w];
        end
    end

    // ein Multiplizierer mit nachgeschaltetem Addierer/Subtrahierer und Summenregister:
    //   S_M0 xi*c | S_M1 xq*s | S_M2 xq*c | S_M3 xi*s      (Produkt je einen Takt spaeter in m_r)
    //   acc: S_M1 laden (xi*c), S_M2 +- xq*s, S_M3 laden (xq*c), S_M4 -+ xi*s
    wire               sel_xq_w = (st_r == S_M1) || (st_r == S_M2);
    wire               sel_s_w  = (st_r == S_M1) || (st_r == S_M3);
    wire signed [15:0] ma_w = sel_xq_w ? xq_r : xi_r;
    wire signed [15:0] mb_w = sel_s_w ? $signed(rom_s_r) : $signed(rom_c_r);
    wire               ld_w  = (st_r == S_M1) || (st_r == S_M3);
    //   mix_down: I = xi*c + xq*s, Q = xq*c - xi*s;   mix_up: I = xi*c - xq*s, Q = xq*c + xi*s
    wire               sub_w = (st_r == S_M2) ? up_r : ((st_r == S_M4) ? ~up_r : 1'b0);
    wire signed [32:0] m_x   = {m_r[31], m_r};
    wire signed [32:0] z_w   = ld_w ? 33'sd0 : acc_r;       // Z-Multiplexer des DSP48: 0 oder P

    always @(posedge clk) begin
        m_r <= ma_w * mb_w;
        if (sub_w)
            acc_r <= z_w - m_x;
        else
            acc_r <= z_w + m_x;
    end

    // Rundung (halb aufwaerts) und Saettigung auf s16
    function signed [15:0] rnd_sat;
        input [18:0]        v;      // Bits [32:14] der Summe
        reg signed [18:0]   q;
        begin
            // (sum + 2^14) >> 15  =  (sum >> 15) + sum[14]
            q = $signed({v[18], v[18:1]}) + $signed({18'd0, v[0]});
            if (q > 19'sd32767)
                rnd_sat = 16'sh7fff;
            else if (q < -19'sd32768)
                rnd_sat = 16'sh8000;
            else
                rnd_sat = q[15:0];
        end
    endfunction

    always @(posedge clk) begin
        if (rst) begin
            st_r      <= S_IDLE;
            ph_r      <= 32'd0;
            th_r      <= 32'd0;
            xi_r      <= 16'sd0;
            xq_r      <= 16'sd0;
            up_r      <= 1'b0;
            byp_r     <= 1'b0;
            si_r      <= 19'd0;
            out_valid <= 1'b0;
            out_i     <= 16'sd0;
            out_q     <= 16'sd0;
            out_theta <= 32'd0;
            out_idx   <= 10'd0;
            out_sin   <= 16'sd0;
            out_cos   <= 16'sd0;
        end else begin
            out_valid <= 1'b0;
            case (st_r)
                S_M0: st_r <= S_M1;
                S_M1: st_r <= S_M2;
                S_M2: st_r <= S_M3;
                S_M3: begin
                    si_r <= acc_r[32:14];           // Summe I steht seit dem Ende von S_M2 in acc_r
                    st_r <= S_M4;
                end
                S_M4: st_r <= S_M5;
                S_M5: begin
                    out_valid <= 1'b1;
                    out_i     <= byp_r ? xi_r : rnd_sat(si_r);
                    out_q     <= byp_r ? xq_r : rnd_sat(acc_r[32:14]);
                    out_theta <= th_r;
                    out_idx   <= th_r[31:22] + {9'd0, th_r[21]};
                    out_sin   <= $signed(rom_s_r);
                    out_cos   <= $signed(rom_c_r);
                    st_r      <= S_IDLE;
                end
                default: ;
            endcase
            if (acc_w) begin
                xi_r  <= in_i;
                xq_r  <= in_q;
                up_r  <= in_up;
                byp_r <= in_bypass;
                th_r  <= th_w;
                ph_r  <= th_w + dtheta;
                st_r  <= S_M0;
            end else if (in_set) begin
                ph_r <= in_theta;
            end
        end
    end
endmodule

`default_nettype wire
