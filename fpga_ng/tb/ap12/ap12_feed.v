// ap12_feed.v - Stimulusquelle der AP-12-Testbenches (nur Simulation)
//
// Liest <praefix>.hex/.idx von tools/vec2hex.py (NF Indexworte je Datensatz: Offset,
// Laenge, sf, sym, kind, slot, mcs, user, type, pn_reset) und gibt die Datensaetze der
// Reihe nach Wort fuer Wort aus (valid/ready, kombinatorisch; gate = 0 haelt valid auf 0).
//
//   DATA_ONLY = 1: nur Datensaetze mit kind = dlslot (0) oder ulslot (3) - Steuerkanaele
//                  haben keinen Interleaver (D09 §8.3) und werden uebersprungen.
//   MCS_SRC   = 0: MCS aus dem Indexfeld mcs (Kopfzeile des Vektors)
//             = 1: MCS je Datensatz aus der Datei +<NAME>_mcs= (ein Wort je Datensatz,
//                  von ap12_prep.py; r2_llr/b2_bs_llr haben kein mcs in der Kopfzeile)
//   +<NAME>_force_mcs=<m>  nur fuer Negativproben: MCS aller Datensaetze = m
//
// Ausgaben je Wort: data, k (Nummer im Datensatz), last, mcs, len, fields (Indexworte des
// Datensatzes), rec (laufende Nummer unter den ausgegebenen Datensaetzen).
// done = 1, wenn alle Datensaetze ausgegeben sind. n_rec_o/n_words_o = Summe der
// ausgegebenen Datensaetze/Worte (steht ab dem Start fest).
`timescale 1ns/1ps
`default_nettype none

module ap12_feed #(
    parameter NAME      = "feed",
    parameter WIDTH     = 4,
    parameter DEPTH     = 262144,
    parameter REC_DEPTH = 256,
    parameter NF        = 10,
    parameter DATA_ONLY = 0,
    parameter MCS_SRC   = 0
) (
    input  wire              clk,
    input  wire              rst,
    input  wire              gate,
    input  wire              ready,
    output wire              valid,
    output wire [WIDTH-1:0]  data,
    output wire [11:0]       k,
    output wire              last,
    output wire [2:0]        mcs,
    output wire [31:0]       len,
    output wire [NF*32-1:0]  fields,
    output wire [31:0]       rec,
    output wire              done,
    output wire [31:0]       n_rec_o,
    output wire [31:0]       n_words_o
);
    localparam F_LEN  = 1;
    localparam F_KIND = 4;
    localparam F_MCS  = 6;

    reg [WIDTH-1:0]  dat_mem [0:DEPTH];
    reg [31:0]       idx_mem [0:REC_DEPTH*NF];
    reg [3:0]        mcs_mem [0:REC_DEPTH];
    reg [31:0]       p_raw   [0:REC_DEPTH];    // Nummer des Datensatzes in der Datei
    reg [2:0]        p_mcs   [0:REC_DEPTH];
    reg [8*1024-1:0] hex_file_r;
    reg [8*1024-1:0] idx_file_r;
    reg [8*1024-1:0] mcs_file_r;
    integer          n_words_r;
    integer          n_idx_r;
    integer          n_mcs_r;
    integer          n_raw_r;
    integer          n_pass_r;
    integer          n_pass_words_r;
    integer          force_mcs_r;
    integer          i;
    integer          sum;
    integer          m;
    integer          rec_r;
    integer          k_r;
    genvar           g;

    wire [31:0] raw_w = p_raw[rec_r];
    wire [31:0] off_w = idx_mem[raw_w*NF];
    wire        take  = valid && ready;

    assign len       = idx_mem[raw_w*NF + F_LEN];
    assign done      = (rec_r >= n_pass_r);
    assign valid     = !rst && !done && gate;
    assign data      = dat_mem[off_w + k_r];
    assign k         = k_r[11:0];
    assign last      = (k_r == len - 1);
    assign mcs       = p_mcs[rec_r];
    assign rec       = rec_r;
    assign n_rec_o   = n_pass_r;
    assign n_words_o = n_pass_words_r;

    generate
        for (g = 0; g < NF; g = g + 1) begin : g_fields
            assign fields[g*32 +: 32] = idx_mem[raw_w*NF + g];
        end
    endgenerate

    initial begin
        /* verilator lint_off WIDTHEXPAND */
        if (!$value$plusargs({NAME, "_hex=%s"}, hex_file_r))
            $fatal(1, "ap12_feed %0s: +%0s_hex= fehlt", NAME, NAME);
        if (!$value$plusargs({NAME, "_idx=%s"}, idx_file_r))
            $fatal(1, "ap12_feed %0s: +%0s_idx= fehlt", NAME, NAME);
        if (MCS_SRC != 0 && !$value$plusargs({NAME, "_mcs=%s"}, mcs_file_r))
            $fatal(1, "ap12_feed %0s: +%0s_mcs= fehlt", NAME, NAME);
        if (!$value$plusargs({NAME, "_force_mcs=%d"}, force_mcs_r))
            force_mcs_r = -1;
        /* verilator lint_on WIDTHEXPAND */
        for (i = 0; i <= DEPTH; i = i + 1)
            dat_mem[i] = {WIDTH{1'bx}};
        for (i = 0; i <= REC_DEPTH*NF; i = i + 1)
            idx_mem[i] = 32'hxxxxxxxx;
        for (i = 0; i <= REC_DEPTH; i = i + 1)
            mcs_mem[i] = 4'bxxxx;
        $readmemh(hex_file_r, dat_mem);
        $readmemh(idx_file_r, idx_mem);
        if (MCS_SRC != 0)
            $readmemh(mcs_file_r, mcs_mem);
        n_words_r = 0;
        while (n_words_r <= DEPTH && (^dat_mem[n_words_r]) !== 1'bx)
            n_words_r = n_words_r + 1;
        n_idx_r = 0;
        while (n_idx_r <= REC_DEPTH*NF && (^idx_mem[n_idx_r]) !== 1'bx)
            n_idx_r = n_idx_r + 1;
        n_mcs_r = 0;
        while (n_mcs_r <= REC_DEPTH && (^mcs_mem[n_mcs_r]) !== 1'bx)
            n_mcs_r = n_mcs_r + 1;
        if (n_words_r == 0 || n_words_r > DEPTH || n_idx_r == 0 || n_idx_r > REC_DEPTH*NF ||
            n_idx_r % NF != 0)
            $fatal(1, "ap12_feed %0s: Stimulus leer, zu gross oder Index unpassend", NAME);
        n_raw_r = n_idx_r / NF;
        if (MCS_SRC != 0 && n_mcs_r != n_raw_r)
            $fatal(1, "ap12_feed %0s: MCS-Liste hat %0d Eintraege, Datensaetze %0d",
                   NAME, n_mcs_r, n_raw_r);
        sum            = 0;
        n_pass_r       = 0;
        n_pass_words_r = 0;
        for (i = 0; i < n_raw_r; i = i + 1) begin
            if (idx_mem[i*NF] != sum)
                $fatal(1, "ap12_feed %0s: Datensatz %0d Offset falsch", NAME, i);
            sum = sum + idx_mem[i*NF + F_LEN];
            if (DATA_ONLY == 0 || idx_mem[i*NF + F_KIND] == 32'd0 ||
                idx_mem[i*NF + F_KIND] == 32'd3) begin
                if (idx_mem[i*NF + F_LEN] == 32'd0 || idx_mem[i*NF + F_LEN] > 32'd4096)
                    $fatal(1, "ap12_feed %0s: Datensatz %0d Laenge %0d unzulaessig",
                           NAME, i, idx_mem[i*NF + F_LEN]);
                if (force_mcs_r >= 0)
                    m = force_mcs_r;
                else if (MCS_SRC != 0)
                    m = {28'd0, mcs_mem[i]};
                else
                    m = idx_mem[i*NF + F_MCS];
                if (m < 0 || m > 6)
                    $fatal(1, "ap12_feed %0s: Datensatz %0d MCS %0d unzulaessig", NAME, i, m);
                p_raw[n_pass_r] = i;
                p_mcs[n_pass_r] = m[2:0];
                n_pass_r        = n_pass_r + 1;
                n_pass_words_r  = n_pass_words_r + idx_mem[i*NF + F_LEN];
            end
        end
        if (sum != n_words_r)
            $fatal(1, "ap12_feed %0s: Index deckt %0d Worte, Datei hat %0d", NAME, sum, n_words_r);
        if (n_pass_r == 0)
            $fatal(1, "ap12_feed %0s: kein Datensatz zum Ausgeben", NAME);
        rec_r = 0;
        k_r   = 0;
    end

    always @(posedge clk) begin
        if (rst) begin
            rec_r <= 0;
            k_r   <= 0;
        end else if (take) begin
            if (last) begin
                rec_r <= rec_r + 1;
                k_r   <= 0;
            end else
                k_r <= k_r + 1;
        end
    end
endmodule

`default_nettype wire
