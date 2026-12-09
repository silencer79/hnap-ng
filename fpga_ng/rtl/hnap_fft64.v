// hnap_fft64.v - 64-Punkt-FFT/IFFT, Radix-2 DIT, in-place, ein Butterfly, unnormiert
//                (AP-14, ARCH §6.3, §6.1)
//
// Bitgenaue Nachbildung von model/hnap_fxp/fft64.py (normativ, AP-M1; docs/abweichungen/
// apm1.md A2, Praezisierungen dieses Pakets: docs/abweichungen/ap14.md):
//   * Der Eingangswert mit Index in_idx liegt im Arbeitsspeicher an Adresse bitrev6(in_idx).
//   * Stufe s = 0..5, half = 2^s. Butterfly c = 0..31 der Stufe: j = c mod half,
//     ia = Adresse mit eingeschobener 0 an Bitstelle s, ib = ia + half, Drehfaktor t = j * (32 / half).
//         a = mem[ia], b = mem[ib], cos = TW[t][oben], sin = TW[t][unten]
//         vorwaerts (INVERSE = 0):  pr = (cos*b.re + sin*b.im + 2^(TWF-1)) >>> TWF
//                                   pi = (cos*b.im - sin*b.re + 2^(TWF-1)) >>> TWF
//         invers    (INVERSE = 1):  pr = (cos*b.re - sin*b.im + 2^(TWF-1)) >>> TWF
//                                   pi = (cos*b.im + sin*b.re + 2^(TWF-1)) >>> TWF
//         mem[ia] = wrap_DW(a + p),  mem[ib] = wrap_DW(a - p)
//     Ein Ueberlauf laeuft um und setzt ovf (bleibt bis zum naechsten start stehen).
//   * Vorwaerts X[k] = sum x[n] exp(-j 2 pi k n / 64), invers x[n] = sum X[k] exp(+j 2 pi k n / 64),
//     beide ohne 1/N. Ausgabe in natuerlicher Folge out_idx = 0..63.
//
// Drehfaktoren: ROM 32 x 2*(TWF+2) bit, Wort = {cos, sin}(2 pi t / 64) je s(TWF+2).TWF, aus
// TW_FILE per $readmemh. TWF = 16: rtl/rom/twiddle64.hex (AP-01). TWF = 18 (Sendeformat FMT_M1 aus
// AP-M1): rtl/rom/twiddle64_tx_s20p18.hex (tools/gen_roms.py, seit Stufe 4).
//
// Ablauf / Schnittstelle (Typ "V", kein Gegendruck):
//   1. Laden: im Ruhezustand (busy = 0) schreibt jeder Takt mit in_valid = 1 den Wert in_re/in_im an
//      den Platz in_idx; Reihenfolge und Pausen beliebig. Alle 64 Plaetze muessen vor start geschrieben
//      sein (nicht geschriebene Plaetze behalten den Inhalt der vorigen Transformation).
//      in_valid bei busy = 1 wird ignoriert.
//   2. start = 1 (ein Takt, im Ruhezustand; darf mit dem letzten in_valid zusammenfallen) beginnt die
//      Rechnung. start bei busy = 1 wird ignoriert.
//   3. Ausgabe: 64 aufeinanderfolgende Takte mit out_valid = 1, out_idx = 0..63. done = 1 im Takt
//      des letzten Ausgabewerts (out_idx = 63); in diesem Takt ist busy bereits 0 und ovf gueltig.
//   Takte: start -> done 485 (420 Rechnung = 6 Stufen x (32 Butterflies + 3 Leerplaetze) x 2 Takte,
//   64 Ausgabe, 1 Uebernahme), unabhaengig von den Daten; dazu 64 Ladetakte bei dichtester Eingabe.
//
// Rechenwerk: 2 Multiplizierer (TWF+2) x DW, je Butterfly zweimal benutzt (Takt A: cos*re, sin*im;
// Takt B: cos*im, sin*re); alle Multiplizierer-Ein- und -Ausgaenge registriert. Speicher 64 x 2*DW
// mit einem Schreib- und einem synchronen Leseport.
`timescale 1ns/1ps
`default_nettype none

module hnap_fft64 #(
    parameter DW      = 24,                 // Wortbreite je Komponente (RX 24; TX 25 bzw. 27)
    parameter INVERSE = 0,                  // 0 = vorwaerts, 1 = invers
    parameter TWF     = 16,                 // Nachkommabits der Drehfaktoren (Wortbreite TWF + 2)
    parameter TW_FILE = "twiddle64.hex"     // ROM-Datei, 32 Worte {cos, sin}
) (
    input  wire                 clk,
    input  wire                 rst,        // synchron, aktiv 1
    input  wire                 in_valid,
    input  wire [5:0]           in_idx,
    input  wire signed [DW-1:0] in_re,
    input  wire signed [DW-1:0] in_im,
    input  wire                 start,
    output wire                 busy,
    output reg                  out_valid,
    output reg  [5:0]           out_idx,
    output wire signed [DW-1:0] out_re,
    output wire signed [DW-1:0] out_im,
    output reg                  done,
    output reg                  ovf
);
    localparam TW = TWF + 2;                // Breite eines Drehfaktors
    localparam PW = DW + TW;                // Breite eines Produkts
    localparam SW = PW + 1;                 // Breite der Produktsumme inkl. Rundungskonstante
    localparam XW = DW + 2;                 // Breite von p, a + p, a - p vor dem Umlauf

    localparam [1:0] S_IDLE = 2'd0,
                     S_RUN  = 2'd1,
                     S_OUT  = 2'd2;
    localparam [5:0] SLOT_LAST = 6'd34;     // 32 Butterflies + 3 Leerplaetze je Stufe

    // ------------------------------------------------------------ Speicher und ROM
    reg  [2*DW-1:0] mem [0:63];
    (* rom_style = "distributed" *)
    reg  [2*TW-1:0] tw_rom [0:31];           // 32 Worte: LUT-ROM, kein Block-RAM
    reg  [2*DW-1:0] rd_q;
    reg  [2*TW-1:0] tw_q;

    initial $readmemh(TW_FILE, tw_rom);

    // ------------------------------------------------------------ Ablaufsteuerung
    reg  [1:0]  state;
    reg  [2:0]  stage;                      // 0..5
    reg  [5:0]  slot;                       // 0..31 Butterfly, 32..34 Leerplatz
    reg         ph;                         // 0 = Takt A, 1 = Takt B eines Platzes
    reg  [5:0]  ocnt;                       // Ausgabezaehler

    assign busy = (state != S_IDLE);

    // Adressen des Butterflys "slot" in Stufe "stage"
    reg  [5:0]  ia;
    reg  [5:0]  ib;
    reg  [4:0]  tw_addr;
    always @* begin
        case (stage)
        3'd0:    begin ia = {slot[4:0], 1'b0};             ib = {slot[4:0], 1'b1};             tw_addr = 5'd0;               end
        3'd1:    begin ia = {slot[4:1], 1'b0, slot[0]};    ib = {slot[4:1], 1'b1, slot[0]};    tw_addr = {slot[0],   4'd0};  end
        3'd2:    begin ia = {slot[4:2], 1'b0, slot[1:0]};  ib = {slot[4:2], 1'b1, slot[1:0]};  tw_addr = {slot[1:0], 3'd0};  end
        3'd3:    begin ia = {slot[4:3], 1'b0, slot[2:0]};  ib = {slot[4:3], 1'b1, slot[2:0]};  tw_addr = {slot[2:0], 2'd0};  end
        3'd4:    begin ia = {slot[4],   1'b0, slot[3:0]};  ib = {slot[4],   1'b1, slot[3:0]};  tw_addr = {slot[3:0], 1'd0};  end
        default: begin ia = {1'b0, slot[4:0]};             ib = {1'b1, slot[4:0]};             tw_addr = slot[4:0];          end
        endcase
    end

    wire        bf_start = (state == S_RUN) && !ph && !slot[5];   // Takt 0 eines Butterflys

    // Gueltigkeit und Adressen der Butterflies unterwegs: vs[d] = Butterfly vor d Takten begonnen
    reg  [6:1]  vs;
    reg  [5:0]  ia_d [1:5];
    reg  [5:0]  ib_d [1:6];
    integer     k;

    always @(posedge clk) begin
        if (rst) begin
            state     <= S_IDLE;
            stage     <= 3'd0;
            slot      <= 6'd0;
            ph        <= 1'b0;
            ocnt      <= 6'd0;
            vs        <= 6'd0;
            out_valid <= 1'b0;
            out_idx   <= 6'd0;
            done      <= 1'b0;
        end else begin
            vs        <= {vs[5:1], bf_start};
            out_valid <= 1'b0;
            done      <= 1'b0;
            case (state)
            S_IDLE: begin
                if (start) begin
                    state <= S_RUN;
                    stage <= 3'd0;
                    slot  <= 6'd0;
                    ph    <= 1'b0;
                end
            end
            S_RUN: begin
                ph <= ~ph;
                if (ph) begin
                    if (slot == SLOT_LAST) begin
                        slot <= 6'd0;
                        if (stage == 3'd5) begin
                            state <= S_OUT;
                            ocnt  <= 6'd0;
                        end else begin
                            stage <= stage + 3'd1;
                        end
                    end else begin
                        slot <= slot + 6'd1;
                    end
                end
            end
            S_OUT: begin
                out_valid <= 1'b1;
                out_idx   <= ocnt;
                ocnt      <= ocnt + 6'd1;
                if (ocnt == 6'd63) begin
                    done  <= 1'b1;
                    state <= S_IDLE;
                end
            end
            default: state <= S_IDLE;
            endcase
        end
    end

    always @(posedge clk) begin
        ia_d[1] <= ia;
        ib_d[1] <= ib;
        for (k = 2; k <= 5; k = k + 1)
            ia_d[k] <= ia_d[k-1];
        for (k = 2; k <= 6; k = k + 1)
            ib_d[k] <= ib_d[k-1];
    end

    // ------------------------------------------------------------ Leseport, ROM
    // Takt 0 eines Butterflys liest b (und den Drehfaktor), Takt 1 liest a.
    wire [5:0] rd_addr = (state == S_OUT) ? ocnt : (ph ? ia : ib);

    always @(posedge clk) begin
        rd_q <= mem[rd_addr];
        tw_q <= tw_rom[tw_addr];
    end

    assign out_re = rd_q[2*DW-1:DW];
    assign out_im = rd_q[DW-1:0];

    // ------------------------------------------------------------ Rechenwerk
    // d = Takte seit Butterfly-Beginn (Takt 0: ph = 0):
    //   d=1 (ph=1): rd_q = b, tw_q = w           -> b_r, w_r
    //   d=2 (ph=0): rd_q = a                     -> a_r;  m0 = cos*b.re, m1 = sin*b.im
    //   d=3 (ph=1):                                 m0 = cos*b.im, m1 = sin*b.re;  pr
    //   d=4 (ph=0):                                 pi;  a_d = a_r
    //   d=5 (ph=1): schreibt mem[ia] = a + p     -> y_r = a - p
    //   d=6 (ph=0): schreibt mem[ib] = y_r
    reg  signed [DW-1:0] b_re;
    reg  signed [DW-1:0] b_im;
    reg  signed [TW-1:0] w_cos;
    reg  signed [TW-1:0] w_sin;
    reg  signed [DW-1:0] a_re;
    reg  signed [DW-1:0] a_im;
    reg  signed [DW-1:0] ad_re;
    reg  signed [DW-1:0] ad_im;
    reg  signed [PW-1:0] m0;
    reg  signed [PW-1:0] m1;
    reg  signed [XW-1:0] p_re;
    reg  signed [XW-1:0] p_im;
    reg  [2*DW-1:0]      y_r;
    reg                  y_ovf;

    // Multiplizierer-Operanden (auf Produktbreite vorzeichenerweitert)
    wire signed [DW-1:0] mx0 = ph ? b_im : b_re;      // zu cos
    wire signed [DW-1:0] mx1 = ph ? b_re : b_im;      // zu sin
    wire signed [PW-1:0] mx0_e = {{(PW-DW){mx0[DW-1]}}, mx0};
    wire signed [PW-1:0] mx1_e = {{(PW-DW){mx1[DW-1]}}, mx1};
    wire signed [PW-1:0] cos_e = {{(PW-TW){w_cos[TW-1]}}, w_cos};
    wire signed [PW-1:0] sin_e = {{(PW-TW){w_sin[TW-1]}}, w_sin};

    // Produktsumme mit Rundung "halb aufwaerts"
    wire signed [SW-1:0] m0_e  = {m0[PW-1], m0};
    wire signed [SW-1:0] m1_e  = {m1[PW-1], m1};
    wire signed [SW-1:0] rnd   = {{(SW-TWF){1'b0}}, 1'b1, {(TWF-1){1'b0}}};
    // Takt mit ph = 1 bildet pr, Takt mit ph = 0 bildet pi:
    //   vorwaerts pr = m0 + m1, pi = m0 - m1;  invers pr = m0 - m1, pi = m0 + m1
    wire                 sub   = (INVERSE != 0) ? ph : ~ph;
    wire signed [SW-1:0] psum  = (sub ? (m0_e - m1_e) : (m0_e + m1_e)) + rnd;
    wire signed [XW-1:0] p_new = psum[TWF+XW-1:TWF];   // |p| < 2^DW, passt in DW + 2 bit

    always @(posedge clk) begin
        if (ph) begin
            b_re  <= rd_q[2*DW-1:DW];
            b_im  <= rd_q[DW-1:0];
            w_cos <= tw_q[2*TW-1:TW];
            w_sin <= tw_q[TW-1:0];
            p_re  <= p_new;
        end else begin
            a_re  <= rd_q[2*DW-1:DW];
            a_im  <= rd_q[DW-1:0];
            ad_re <= a_re;
            ad_im <= a_im;
            p_im  <= p_new;
        end
        m0 <= cos_e * mx0_e;
        m1 <= sin_e * mx1_e;
    end

    wire signed [XW-1:0] ad_re_e = {{2{ad_re[DW-1]}}, ad_re};
    wire signed [XW-1:0] ad_im_e = {{2{ad_im[DW-1]}}, ad_im};
    wire signed [XW-1:0] x_re = ad_re_e + p_re;
    wire signed [XW-1:0] x_im = ad_im_e + p_im;
    wire signed [XW-1:0] y_re = ad_re_e - p_re;
    wire signed [XW-1:0] y_im = ad_im_e - p_im;

    // Ueberlauf: die oberen drei Bits (Vorzeichen in XW und DW bit) sind nicht gleich
    function ovf3;
        input [2:0] t;
        begin
            ovf3 = (t != 3'b000) && (t != 3'b111);
        end
    endfunction
    wire x_ovf = ovf3(x_re[XW-1:DW-1]) | ovf3(x_im[XW-1:DW-1]);
    wire y_ovf_c = ovf3(y_re[XW-1:DW-1]) | ovf3(y_im[XW-1:DW-1]);

    always @(posedge clk) begin
        y_r   <= {y_re[DW-1:0], y_im[DW-1:0]};
        y_ovf <= y_ovf_c;
    end

    always @(posedge clk) begin
        if (rst)
            ovf <= 1'b0;
        else if (state == S_IDLE && start)
            ovf <= 1'b0;
        else if ((vs[5] && x_ovf) || (vs[6] && y_ovf))
            ovf <= 1'b1;
    end

    // ------------------------------------------------------------ Schreibport
    wire            ld_we   = (state == S_IDLE) && in_valid;
    wire [5:0]      ld_addr = {in_idx[0], in_idx[1], in_idx[2], in_idx[3], in_idx[4], in_idx[5]};
    wire            wr_en   = ld_we | vs[5] | vs[6];
    wire [5:0]      wr_addr = vs[5] ? ia_d[5] : (vs[6] ? ib_d[6] : ld_addr);
    wire [2*DW-1:0] wr_data = vs[5] ? {x_re[DW-1:0], x_im[DW-1:0]} : (vs[6] ? y_r : {in_re, in_im});

    always @(posedge clk) begin
        if (wr_en)
            mem[wr_addr] <= wr_data;
    end

    // nicht benutzte Bits der Produktsumme (Nachkommateil und oberstes Schutzbit)
    wire unused_ok = &{1'b0, psum[SW-1:TWF+XW], psum[TWF-1:0]};
endmodule

`default_nettype wire
