// hnap_rate_rx.v - Dezimator 2,048 MS/s -> 256 kS/s (AP-30, ARCH §4.2, §6.2)
//
// FIR mit 129 Koeffizienten s16 (rtl/rom/fir129.hex = ADI coefile_int.coe), Dezimation 8,
// ein Multiplizier-Akkumulierer je Komponente, 129 Produkte je Ausgangswert (ungefaltet).
//
//   Eingangswert n (n = 0, 1, ... seit rst) kommt mit s2m_stb. Nach jedem Eingangswert mit
//   n mod 8 = PHASE entsteht der Ausgangswert m = (n - PHASE) / 8:
//       v[m] = sum_{j=0..128} c[j] * x[n - j]            (x[<0] = 0, Vollbreite)
//       y[m] = saettige_s16( v[m] / 2^shift )            (Division rundet zur Null)
//   shift wird im Takt des ausloesenden s2m_stb uebernommen. Nenneinstellung shift = 13:
//   Gleichverstaerkung 131074 / 8192 = 16,0002, d. h. s12 -> s16.15 mit 4 zusaetzlichen
//   Nachkommabits (ARCH §6.1).
//   smp_stb (ein Takt) zeigt rx_i/rx_q und sat an; sat = 1, wenn I oder Q begrenzt wurde.
//   rx_i/rx_q halten ihren Wert bis zum naechsten smp_stb.
//
// Taktbedarf: smp_stb kommt genau 134 Takte nach dem ausloesenden s2m_stb. Der Abstand
// zweier ausloesender s2m_stb muss >= 134 Takte sein (ARCH §6.2: >= 160 Takte je
// 256-kHz-Abtastwert). Kommt der naechste Ausloeser frueher, entfaellt dessen Ausgangswert
// und err_ovr meldet es fuer einen Takt. Eingangswerte selbst duerfen jederzeit kommen
// (auch in Folgetakten); sie werden immer gespeichert.
// Nach rst ist die Vorgeschichte geloescht (Zaehler der gueltigen Werte, kein RAM-Reset).
`timescale 1ns/1ps
`default_nettype none

module hnap_rate_rx #(
    parameter       ROM_FILE = "fir129.hex",
    parameter [2:0] PHASE    = 3'd7
) (
    input  wire               clk,
    input  wire               rst,       // synchron, aktiv 1
    input  wire [4:0]         shift,     // RATE_SHIFT.rx
    input  wire               s2m_stb,
    input  wire signed [11:0] s2m_i,
    input  wire signed [11:0] s2m_q,
    output reg                smp_stb,
    output reg  signed [15:0] rx_i,
    output reg  signed [15:0] rx_q,
    output reg                sat,
    output wire               busy,
    output reg                err_ovr
);
    localparam [7:0] NTAP = 8'd129;

    // ------------------------------------------------------------ Speicher
    reg signed [15:0] rom [0:128];
    reg [23:0]        ram [0:255];
    initial $readmemh(ROM_FILE, rom);

    // ------------------------------------------------------------ Register
    reg  [7:0]        wptr_r;
    reg  [2:0]        ph_r;
    reg  [7:0]        nval_r;      // gueltige Werte seit rst, saettigt bei 129
    reg               busy_r;
    reg  [7:0]        base_r;      // Adresse des juengsten Werts x[n]
    reg  [7:0]        nv_lat_r;
    reg  [4:0]        sh_lat_r;
    // Stufe A: Adressen
    reg               a_v_r;
    reg  [7:0]        a_j_r;
    // Stufe B: Koeffizient und Abtastwert gelesen
    reg               b_v_r;
    reg               b_first_r;
    reg               b_last_r;
    reg               b_mask_r;
    reg signed [15:0] coef_r;
    reg  [23:0]       dat_r;
    // Stufe C: Produkte
    reg               c_v_r;
    reg               c_first_r;
    reg               c_last_r;
    reg signed [27:0] prod_i_r;
    reg signed [27:0] prod_q_r;
    // Stufe D: Akkumulator
    reg               d_last_r;
    reg signed [33:0] acc_i_r;
    reg signed [33:0] acc_q_r;
    // Stufe E: Rundungsvorhalt
    reg  [34:0]       bias_r;      // 2^shift - 1
    reg               e_last_r;
    reg signed [34:0] rnd_i_r;
    reg signed [34:0] rnd_q_r;

    wire [7:0]        nval_n  = (nval_r == NTAP) ? NTAP : (nval_r + 8'd1);
    wire              trig    = s2m_stb & (ph_r == PHASE);
    wire [7:0]        a_raddr = base_r - a_j_r;
    wire              a_last  = (a_j_r == NTAP - 8'd1);

    wire signed [11:0] b_dat_i = b_mask_r ? 12'sd0 : $signed(dat_r[23:12]);
    wire signed [11:0] b_dat_q = b_mask_r ? 12'sd0 : $signed(dat_r[11:0]);

    wire signed [33:0] acc_i_n = (c_first_r ? 34'sd0 : acc_i_r) + {{6{prod_i_r[27]}}, prod_i_r};
    wire signed [33:0] acc_q_n = (c_first_r ? 34'sd0 : acc_q_r) + {{6{prod_q_r[27]}}, prod_q_r};

    // Division durch 2^s mit Rundung zur Null in zwei Registerstufen:
    //   Stufe E: negative Werte um 2^s - 1 anheben (rnd_bias, Maske bias_r aus dem Ausloesetakt)
    //   Ausgang: arithmetisch schieben, auf s16 begrenzen (shift_sat; Bit 16 = begrenzt)
    function signed [34:0] rnd_bias;
        input signed [33:0] a;
        input        [34:0] m;
        begin
            rnd_bias = {a[33], a};
            if (a[33])
                rnd_bias = rnd_bias + $signed(m);
        end
    endfunction

    function [16:0] shift_sat;
        input signed [34:0] a;
        input        [4:0]  s;
        reg   signed [34:0] t;
        begin
            t = a >>> s;
            if (t > 35'sd32767)
                shift_sat = {1'b1, 16'h7fff};
            else if (t < -35'sd32768)
                shift_sat = {1'b1, 16'h8000};
            else
                shift_sat = {1'b0, t[15:0]};
        end
    endfunction

    wire [16:0] out_i = shift_sat(rnd_i_r, sh_lat_r);
    wire [16:0] out_q = shift_sat(rnd_q_r, sh_lat_r);

    assign busy = busy_r;

    // ------------------------------------------------------------ Speicherzugriffe
    always @(posedge clk) begin
        if (s2m_stb)
            ram[wptr_r] <= {s2m_i, s2m_q};
    end

    always @(posedge clk) begin
        dat_r  <= ram[a_raddr];
        coef_r <= rom[a_j_r];
    end

    // ------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            wptr_r    <= 8'd0;
            ph_r      <= 3'd0;
            nval_r    <= 8'd0;
            busy_r    <= 1'b0;
            base_r    <= 8'd0;
            nv_lat_r  <= 8'd0;
            sh_lat_r  <= 5'd0;
            bias_r    <= 35'd0;
            e_last_r  <= 1'b0;
            rnd_i_r   <= 35'sd0;
            rnd_q_r   <= 35'sd0;
            a_v_r     <= 1'b0;
            a_j_r     <= 8'd0;
            b_v_r     <= 1'b0;
            b_first_r <= 1'b0;
            b_last_r  <= 1'b0;
            b_mask_r  <= 1'b0;
            c_v_r     <= 1'b0;
            c_first_r <= 1'b0;
            c_last_r  <= 1'b0;
            prod_i_r  <= 28'sd0;
            prod_q_r  <= 28'sd0;
            d_last_r  <= 1'b0;
            acc_i_r   <= 34'sd0;
            acc_q_r   <= 34'sd0;
            smp_stb   <= 1'b0;
            rx_i      <= 16'sd0;
            rx_q      <= 16'sd0;
            sat       <= 1'b0;
            err_ovr   <= 1'b0;
        end else begin
            smp_stb <= 1'b0;
            err_ovr <= 1'b0;

            // Eingang
            if (s2m_stb) begin
                wptr_r <= wptr_r + 8'd1;
                ph_r   <= ph_r + 3'd1;
                nval_r <= nval_n;
            end
            if (trig) begin
                if (busy_r) begin
                    err_ovr <= 1'b1;
                end else begin
                    busy_r   <= 1'b1;
                    base_r   <= wptr_r;
                    nv_lat_r <= nval_n;
                    sh_lat_r <= shift;
                    bias_r   <= (35'd1 << shift) - 35'd1;
                    a_v_r    <= 1'b1;
                    a_j_r    <= 8'd0;
                end
            end

            // Stufe A -> B
            b_v_r     <= a_v_r;
            b_first_r <= (a_j_r == 8'd0);
            b_last_r  <= a_last;
            b_mask_r  <= (a_j_r >= nv_lat_r);
            if (a_v_r) begin
                if (a_last)
                    a_v_r <= 1'b0;
                else
                    a_j_r <= a_j_r + 8'd1;
            end

            // Stufe B -> C
            c_v_r     <= b_v_r;
            c_first_r <= b_first_r;
            c_last_r  <= b_last_r;
            prod_i_r  <= coef_r * b_dat_i;
            prod_q_r  <= coef_r * b_dat_q;

            // Stufe C -> D
            d_last_r <= c_v_r & c_last_r;
            if (c_v_r) begin
                acc_i_r <= acc_i_n;
                acc_q_r <= acc_q_n;
            end

            // Stufe D -> E
            e_last_r <= d_last_r;
            if (d_last_r) begin
                rnd_i_r <= rnd_bias(acc_i_r, bias_r);
                rnd_q_r <= rnd_bias(acc_q_r, bias_r);
            end

            // Stufe E -> Ausgang
            if (e_last_r) begin
                smp_stb <= 1'b1;
                rx_i    <= $signed(out_i[15:0]);
                rx_q    <= $signed(out_q[15:0]);
                sat     <= out_i[16] | out_q[16];
                busy_r  <= 1'b0;
            end
        end
    end
endmodule

`default_nettype wire
