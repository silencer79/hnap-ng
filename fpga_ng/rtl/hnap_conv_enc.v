// hnap_conv_enc.v - Faltungscodierer K = 7 mit Punktierung 3/4, Tail und Auffuellung (AP-11)
//
// Bitgenaue Nachbildung von liquid fec_conv_encode / fec_conv_punctured_encode fuer die
// in HNAP benutzten Schemata v27 (r = 1/2) und v27p34 (r = 3/4):
//   L/src/fec/src/fec_conv.c:79-132, L/src/fec/src/fec_conv_punctured.c:88-158,
//   L/src/fec/src/fec_conv_pmatrix.c:32-35, F/fec.h:13-14 (ARCH §6.4 hnap_tx_coder, D09 §10 Nr. 8).
//
//   je Eingangsbit (MSB des Bytes zuerst):  sr = (sr << 1) | bit
//   Ausgabe in dieser Reihenfolge:          A = parity(sr & 0x6d), B = parity(sr & 0x4f)
//   Punktierung (punct = 1), Spalte p = Schrittnummer mod 3 (Daten- UND Tailschritte):
//       p = 0: A, B     p = 1: nur A     p = 2: nur B        (Matrix [1 1 0; 1 0 1])
//   nach dem letzten Datenbit 6 Tailschritte mit bit = 0 (Spaltenindex laeuft weiter),
//   danach Nullbits, bis die Zahl der Codebits durch 8 teilbar ist.
//
// Schnittstelle (ARCH §6 Konventionen: clk, rst synchron aktiv 1; das Modul ist nicht
// strobe-getaktet, es haengt nur an Handshakes):
//   Eingang VR:  in_valid/in_ready, in_bit, in_last (= letztes Datenbit des Blocks).
//                punct wird mit dem ERSTEN Bit eines Blocks uebernommen (in_valid & in_ready
//                bei busy = 0) und gilt bis zum Blockende. Ein Block hat mindestens 1 Bit.
//   Ausgang V:   je Takt hoechstens ein Codebit: out_valid, out_bit, out_idx (laufende
//                Nummer des Codebits im Block ab 0, = Index i fuer tab[i] des Interleavers),
//                out_last (letztes Codebit des Blocks inkl. Auffuellung). Kein Gegendruck.
//   done:        ein Takt, nach dem letzten Codebit; out_len = Zahl der Codebits des Blocks
//                (bleibt bis zum naechsten done stehen). busy = 1 vom ersten angenommenen
//                Bit bis einschliesslich des done-Takts.
//
// Durchsatz: ein Trellis-Schritt belegt so viele Takte, wie er Codebits ausgibt (2 bei
// r = 1/2; 2, 1, 1 bei r = 3/4), weil der Ausgang bitseriell ist (ein Schreibport auf
// tx_bit_ram). Block mit N Codebits (inkl. Auffuellung): N + 1 Takte vom ersten
// angenommenen Bit bis done, wenn die Quelle nie wartet (groesster Block: 4033 Takte).
`timescale 1ns/1ps
`default_nettype none

module hnap_conv_enc (
    input  wire        clk,
    input  wire        rst,
    input  wire        punct,
    input  wire        in_valid,
    output wire        in_ready,
    input  wire        in_bit,
    input  wire        in_last,
    output reg         out_valid,
    output reg         out_bit,
    output reg  [12:0] out_idx,
    output reg         out_last,
    output wire        busy,
    output reg         done,
    output reg  [12:0] out_len
);
    localparam [6:0] POLY_A = 7'h6d;   // F/fec.h:13 V27POLYA
    localparam [6:0] POLY_B = 7'h4f;   // F/fec.h:14 V27POLYB

    localparam [1:0] S_IDLE = 2'd0;    // wartet auf das erste Bit
    localparam [1:0] S_DATA = 2'd1;    // Datenbits
    localparam [1:0] S_TAIL = 2'd2;    // 6 Tailschritte
    localparam [1:0] S_PAD  = 2'd3;    // Rest des letzten Schritts, Nullauffuellung, done

    reg [1:0]  state_r;
    reg [5:0]  sr_r;        // die 6 juengsten Bits (sr[5:0] vor dem Schieben)
    reg [1:0]  col_r;       // Spalte der Punktiermatrix 0..2
    reg [2:0]  tail_r;      // Tailschritt 0..5
    reg        punct_r;
    reg        pend_r;      // Codebit B des letzten Schritts steht noch aus
    reg        pend_bit_r;
    reg [12:0] n_r;         // Zahl der bisher ausgegebenen Codebits

    wire       st_idle = (state_r == S_IDLE);
    wire       st_data = (state_r == S_DATA);
    wire       st_tail = (state_r == S_TAIL);
    wire       st_pad  = (state_r == S_PAD);

    assign in_ready = (st_idle | st_data) & ~pend_r;
    assign busy     = ~st_idle;

    wire       take     = in_valid & in_ready;            // Datenschritt
    wire       tstep    = st_tail & ~pend_r;              // Tailschritt
    wire       step     = take | tstep;
    wire       punct_c  = st_idle ? punct : punct_r;
    wire [6:0] sr_n     = {sr_r, st_tail ? 1'b0 : in_bit};
    wire       par_a    = ^(sr_n & POLY_A);
    wire       par_b    = ^(sr_n & POLY_B);
    wire       en_a     = ~punct_c | (col_r != 2'd2);
    wire       en_b     = ~punct_c | (col_r != 2'd1);
    wire       tail_end = tstep & (tail_r == 3'd5);
    wire       n_last   = (n_r[2:0] == 3'd7);             // dieses Codebit fuellt ein Byte

    always @(posedge clk) begin
        if (rst) begin
            state_r    <= S_IDLE;
            sr_r       <= 6'd0;
            col_r      <= 2'd0;
            tail_r     <= 3'd0;
            punct_r    <= 1'b0;
            pend_r     <= 1'b0;
            pend_bit_r <= 1'b0;
            n_r        <= 13'd0;
            out_valid  <= 1'b0;
            out_bit    <= 1'b0;
            out_idx    <= 13'd0;
            out_last   <= 1'b0;
            done       <= 1'b0;
            out_len    <= 13'd0;
        end else begin
            out_valid <= 1'b0;
            out_last  <= 1'b0;
            done      <= 1'b0;

            if (step) begin
                // Trellis-Schritt: erstes Codebit sofort, ein zweites im Folgetakt
                sr_r       <= sr_n[5:0];
                col_r      <= (col_r == 2'd2) ? 2'd0 : col_r + 2'd1;
                out_valid  <= 1'b1;
                out_bit    <= en_a ? par_a : par_b;
                out_idx    <= n_r;
                n_r        <= n_r + 13'd1;
                pend_r     <= en_a & en_b;
                pend_bit_r <= par_b;
                out_last   <= tail_end & ~(en_a & en_b) & n_last;
                if (st_idle) begin
                    punct_r <= punct;
                    state_r <= S_DATA;
                end
                if (take & in_last)
                    state_r <= S_TAIL;
                if (tstep)
                    tail_r <= tail_r + 3'd1;
                if (tail_end)
                    state_r <= S_PAD;
            end else if (pend_r) begin
                out_valid <= 1'b1;
                out_bit   <= pend_bit_r;
                out_idx   <= n_r;
                n_r       <= n_r + 13'd1;
                pend_r    <= 1'b0;
                out_last  <= st_pad & n_last;
            end else if (st_pad) begin
                if (n_r[2:0] != 3'd0) begin
                    // Nullauffuellung auf die Bytegrenze
                    out_valid <= 1'b1;
                    out_bit   <= 1'b0;
                    out_idx   <= n_r;
                    n_r       <= n_r + 13'd1;
                    out_last  <= n_last;
                end else begin
                    // Blockende: Zustand fuer den naechsten Block herstellen
                    done    <= 1'b1;
                    out_len <= n_r;
                    state_r <= S_IDLE;
                    sr_r    <= 6'd0;
                    col_r   <= 2'd0;
                    tail_r  <= 3'd0;
                    n_r     <= 13'd0;
                end
            end
        end
    end
endmodule

`default_nettype wire
