// hnap_rate_tx.v - Interpolator 256 kS/s -> 2,048 MS/s (AP-30, ARCH §4.2, §6.2)
//
// Polyphasen-FIR mit den 129 Koeffizienten s16 aus rtl/rom/fir129.hex (= ADI
// coefile_int.coe), Interpolation 8, ein Multiplizier-Akkumulierer je Komponente.
//
//   Eingangswert n (seit rst) kommt mit smp_stb. Daraus entstehen 8 Ausgangswerte
//   t = 8n + p, p = 0..7, in dieser Reihenfolge, je mit einem d2m_stb:
//       v[8n+p] = sum_{k} c[p + 8k] * x[n - k]           (x[<0] = 0, Vollbreite)
//                 k = 0..16 fuer p = 0, k = 0..15 sonst (c[129..135] gibt es nicht)
//       y[8n+p] = saettige_s16( v / 2^shift )            (Division rundet zur Null)
//   Das ist die Faltung der mit 7 Nullen aufgefuellten Eingangsfolge mit c. Je
//   Eingangswert 129 Produkte (ARCH nennt 8 x 17 = 136; die 7 Produkte mit den nicht
//   vorhandenen Koeffizienten entfallen).
//   shift wird im Takt des smp_stb uebernommen. Nenneinstellung shift = 14: je Phase
//   Gleichverstaerkung 16383..16385 / 16384, s16 -> s16 (MSB-buendig; der DAC nimmt [15:4]).
//   d2m_stb (ein Takt) zeigt d2m_i/d2m_q und sat an; sat = 1, wenn I oder Q begrenzt wurde.
//
// Taktbedarf: d2m_stb der Phase 0 kommt 22 Takte nach smp_stb, die weiteren im Abstand
// von 16 Takten, der letzte 134 Takte nach smp_stb. Der Abstand zweier smp_stb muss
// >= 134 Takte sein (ARCH §6.2: >= 160). Kommt smp_stb frueher, wird der Eingangswert
// verworfen und err_ovr meldet es fuer einen Takt.
// Nach rst ist die Vorgeschichte geloescht (Zaehler der gueltigen Werte, kein RAM-Reset).
`timescale 1ns/1ps
`default_nettype none

module hnap_rate_tx #(
    parameter ROM_FILE = "fir129.hex"
) (
    input  wire               clk,
    input  wire               rst,       // synchron, aktiv 1
    input  wire [4:0]         shift,     // RATE_SHIFT.tx
    input  wire               smp_stb,
    input  wire signed [15:0] tx_i,
    input  wire signed [15:0] tx_q,
    output reg                d2m_stb,
    output reg  signed [15:0] d2m_i,
    output reg  signed [15:0] d2m_q,
    output reg                sat,
    output wire               busy,
    output reg                err_ovr
);
    localparam [4:0] NHIST = 5'd17;

    // ------------------------------------------------------------ Speicher
    reg signed [15:0] rom [0:128];
    reg [31:0]        ram [0:31];
    initial $readmemh(ROM_FILE, rom);

    // ------------------------------------------------------------ Register
    reg  [4:0]        wptr_r;
    reg  [4:0]        nval_r;      // gueltige Werte seit rst, saettigt bei 17
    reg               busy_r;
    reg  [4:0]        base_r;      // Adresse des juengsten Werts x[n]
    reg  [4:0]        nv_lat_r;
    reg  [4:0]        sh_lat_r;
    // Stufe A: Adressen
    reg               a_v_r;
    reg  [2:0]        a_p_r;
    reg  [4:0]        a_k_r;
    reg  [7:0]        a_c_r;       // Koeffizientenindex p + 8k
    // Stufe B
    reg               b_v_r;
    reg               b_first_r;
    reg               b_last_r;
    reg               b_final_r;
    reg               b_mask_r;
    reg signed [15:0] coef_r;
    reg  [31:0]       dat_r;
    // Stufe C
    reg               c_v_r;
    reg               c_first_r;
    reg               c_last_r;
    reg               c_final_r;
    reg signed [31:0] prod_i_r;
    reg signed [31:0] prod_q_r;
    // Stufe D
    reg               d_last_r;
    reg               d_final_r;
    reg signed [33:0] acc_i_r;
    reg signed [33:0] acc_q_r;
    // Stufe E: Rundungsvorhalt
    reg  [34:0]       bias_r;      // 2^shift - 1
    reg               e_last_r;
    reg               e_final_r;
    reg signed [34:0] rnd_i_r;
    reg signed [34:0] rnd_q_r;

    wire              acc_in  = smp_stb & ~busy_r;
    wire [4:0]        nval_n  = (nval_r == NHIST) ? NHIST : (nval_r + 5'd1);
    wire [4:0]        a_raddr = base_r - a_k_r;
    wire              a_last  = (a_p_r == 3'd0) ? (a_k_r == 5'd16) : (a_k_r == 5'd15);
    wire              a_final = a_last & (a_p_r == 3'd7);

    wire signed [15:0] b_dat_i = b_mask_r ? 16'sd0 : $signed(dat_r[31:16]);
    wire signed [15:0] b_dat_q = b_mask_r ? 16'sd0 : $signed(dat_r[15:0]);

    wire signed [33:0] acc_i_n = (c_first_r ? 34'sd0 : acc_i_r) + {{2{prod_i_r[31]}}, prod_i_r};
    wire signed [33:0] acc_q_n = (c_first_r ? 34'sd0 : acc_q_r) + {{2{prod_q_r[31]}}, prod_q_r};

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
        if (acc_in)
            ram[wptr_r] <= {tx_i, tx_q};
    end

    always @(posedge clk) begin
        dat_r  <= ram[a_raddr];
        coef_r <= rom[a_c_r];
    end

    // ------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            wptr_r    <= 5'd0;
            nval_r    <= 5'd0;
            busy_r    <= 1'b0;
            base_r    <= 5'd0;
            nv_lat_r  <= 5'd0;
            sh_lat_r  <= 5'd0;
            bias_r    <= 35'd0;
            e_last_r  <= 1'b0;
            e_final_r <= 1'b0;
            rnd_i_r   <= 35'sd0;
            rnd_q_r   <= 35'sd0;
            a_v_r     <= 1'b0;
            a_p_r     <= 3'd0;
            a_k_r     <= 5'd0;
            a_c_r     <= 8'd0;
            b_v_r     <= 1'b0;
            b_first_r <= 1'b0;
            b_last_r  <= 1'b0;
            b_final_r <= 1'b0;
            b_mask_r  <= 1'b0;
            c_v_r     <= 1'b0;
            c_first_r <= 1'b0;
            c_last_r  <= 1'b0;
            c_final_r <= 1'b0;
            prod_i_r  <= 32'sd0;
            prod_q_r  <= 32'sd0;
            d_last_r  <= 1'b0;
            d_final_r <= 1'b0;
            acc_i_r   <= 34'sd0;
            acc_q_r   <= 34'sd0;
            d2m_stb   <= 1'b0;
            d2m_i     <= 16'sd0;
            d2m_q     <= 16'sd0;
            sat       <= 1'b0;
            err_ovr   <= 1'b0;
        end else begin
            d2m_stb <= 1'b0;
            err_ovr <= smp_stb & busy_r;

            // Eingang
            if (acc_in) begin
                wptr_r   <= wptr_r + 5'd1;
                nval_r   <= nval_n;
                busy_r   <= 1'b1;
                base_r   <= wptr_r;
                nv_lat_r <= nval_n;
                sh_lat_r <= shift;
                bias_r   <= (35'd1 << shift) - 35'd1;
                a_v_r    <= 1'b1;
                a_p_r    <= 3'd0;
                a_k_r    <= 5'd0;
                a_c_r    <= 8'd0;
            end

            // Stufe A -> B
            b_v_r     <= a_v_r;
            b_first_r <= (a_k_r == 5'd0);
            b_last_r  <= a_last;
            b_final_r <= a_final;
            b_mask_r  <= (a_k_r >= nv_lat_r);
            if (a_v_r) begin
                if (a_final) begin
                    a_v_r <= 1'b0;
                end else if (a_last) begin
                    a_p_r <= a_p_r + 3'd1;
                    a_k_r <= 5'd0;
                    a_c_r <= {5'd0, a_p_r} + 8'd1;
                end else begin
                    a_k_r <= a_k_r + 5'd1;
                    a_c_r <= a_c_r + 8'd8;
                end
            end

            // Stufe B -> C
            c_v_r     <= b_v_r;
            c_first_r <= b_first_r;
            c_last_r  <= b_last_r;
            c_final_r <= b_final_r;
            prod_i_r  <= coef_r * b_dat_i;
            prod_q_r  <= coef_r * b_dat_q;

            // Stufe C -> D
            d_last_r  <= c_v_r & c_last_r;
            d_final_r <= c_v_r & c_final_r;
            if (c_v_r) begin
                acc_i_r <= acc_i_n;
                acc_q_r <= acc_q_n;
            end

            // Stufe D -> E
            e_last_r  <= d_last_r;
            e_final_r <= d_final_r;
            if (d_last_r) begin
                rnd_i_r <= rnd_bias(acc_i_r, bias_r);
                rnd_q_r <= rnd_bias(acc_q_r, bias_r);
            end

            // Stufe E -> Ausgang
            if (e_last_r) begin
                d2m_stb <= 1'b1;
                d2m_i   <= $signed(out_i[15:0]);
                d2m_q   <= $signed(out_q[15:0]);
                sat     <= out_i[16] | out_q[16];
                if (e_final_r)
                    busy_r <= 1'b0;
            end
        end
    end
endmodule

`default_nettype wire
