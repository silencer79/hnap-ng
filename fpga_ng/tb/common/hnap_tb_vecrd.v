// hnap_tb_vecrd.v - Vektorleser fuer Testbenches (AP-00)
//
// Liest die von tools/vec2hex.py erzeugten Dateien <praefix>.hex (Datenworte) und
// <praefix>.idx (je Datensatz NF 32-bit-Worte: Offset, Laenge, Schluessel) per
// $readmemh und gibt die Datenworte der Reihe nach aus: je Takt mit next=1 ein Wort
// (valid einen Takt spaeter fuer genau einen Takt). sor/eor markieren erstes/letztes
// Wort eines Datensatzes; rec ist dessen Nummer, fields die NF Indexworte des
// Datensatzes (Feld 0 = Offset in den unteren 32 bit). Datensaetze der Laenge 0
// werden uebersprungen. done=1, sobald das letzte Wort ausgegeben ist.
//
// Dateien: Parameter HEX_FILE/IDX_FILE, je Lauf uebersteuerbar mit
//   +<NAME>_hex=<datei>  +<NAME>_idx=<datei>
// NWORDS/NREC >= 0 pruefen die geladene Wort-/Datensatzzahl (sonst $fatal); -1 = so
// viele, wie die Dateien liefern. Der Index muss lueckenlos sein (Offset = Summe der
// vorherigen Laengen), sonst $fatal. Nur Simulation.
`timescale 1ns/1ps
`default_nettype none

module hnap_tb_vecrd #(
    parameter NAME      = "vec",
    parameter HEX_FILE  = "",
    parameter IDX_FILE  = "",
    parameter WIDTH     = 8,
    parameter DEPTH     = 1024,     // max. Datenworte
    parameter NF        = 10,       // Indexworte je Datensatz
    parameter REC_DEPTH = 256,      // max. Datensaetze
    parameter NWORDS    = -1,
    parameter NREC      = -1
) (
    input  wire               clk,
    input  wire               rst,
    input  wire               next,
    output reg                valid,
    output reg  [WIDTH-1:0]   data,
    output reg                sor,
    output reg                eor,
    output reg  [31:0]        rec,
    output reg  [NF*32-1:0]   fields,
    output reg                done,
    output wire [31:0]        n_words_o,
    output wire [31:0]        n_rec_o
);
    reg [WIDTH-1:0]  dat_mem [0:DEPTH];
    reg [31:0]       idx_mem [0:REC_DEPTH*NF];
    reg [8*1024-1:0] hex_file_r;
    reg [8*1024-1:0] idx_file_r;
    integer          n_words_r;
    integer          n_idx_r;
    integer          n_rec_r;
    integer          i;
    integer          pos_r;      // naechstes Datenwort
    integer          rec_r;      // Datensatz von pos_r
    integer          k_r;        // Position innerhalb des Datensatzes
    integer          f;

    assign n_words_o = n_words_r;
    assign n_rec_o   = n_rec_r;

    initial begin
        /* verilator lint_off WIDTHEXPAND */
        if (!$value$plusargs({NAME, "_hex=%s"}, hex_file_r))
            hex_file_r = HEX_FILE;
        if (!$value$plusargs({NAME, "_idx=%s"}, idx_file_r))
            idx_file_r = IDX_FILE;
        /* verilator lint_on WIDTHEXPAND */
        for (i = 0; i <= DEPTH; i = i + 1)
            dat_mem[i] = {WIDTH{1'bx}};
        for (i = 0; i <= REC_DEPTH*NF; i = i + 1)
            idx_mem[i] = 32'hxxxxxxxx;
        $readmemh(hex_file_r, dat_mem);
        $readmemh(idx_file_r, idx_mem);
        n_words_r = 0;
        while (n_words_r <= DEPTH && (^dat_mem[n_words_r]) !== 1'bx)
            n_words_r = n_words_r + 1;
        n_idx_r = 0;
        while (n_idx_r <= REC_DEPTH*NF && (^idx_mem[n_idx_r]) !== 1'bx)
            n_idx_r = n_idx_r + 1;
        n_rec_r = n_idx_r / NF;
        if (n_words_r > DEPTH || n_idx_r > REC_DEPTH*NF)
            $fatal(1, "hnap_tb_vecrd %0s: Datei groesser als DEPTH/REC_DEPTH", NAME);
        if (n_idx_r % NF != 0)
            $fatal(1, "hnap_tb_vecrd %0s: Index hat %0d Worte, kein Vielfaches von NF=%0d",
                   NAME, n_idx_r, NF);
        if (NWORDS >= 0 && n_words_r != NWORDS)
            $fatal(1, "hnap_tb_vecrd %0s: %0d Datenworte geladen, erwartet %0d",
                   NAME, n_words_r, NWORDS);
        if (NREC >= 0 && n_rec_r != NREC)
            $fatal(1, "hnap_tb_vecrd %0s: %0d Datensaetze geladen, erwartet %0d",
                   NAME, n_rec_r, NREC);
        if (n_words_r == 0 || n_rec_r == 0)
            $fatal(1, "hnap_tb_vecrd %0s: keine Daten geladen (Datei fehlt?)", NAME);
        pos_r = 0;
        for (i = 0; i < n_rec_r; i = i + 1) begin
            if (idx_mem[i*NF] != pos_r)
                $fatal(1, "hnap_tb_vecrd %0s: Datensatz %0d Offset %0d, erwartet %0d",
                       NAME, i, idx_mem[i*NF], pos_r);
            pos_r = pos_r + idx_mem[i*NF + 1];
        end
        if (pos_r != n_words_r)
            $fatal(1, "hnap_tb_vecrd %0s: Index deckt %0d Worte, Datei hat %0d",
                   NAME, pos_r, n_words_r);
        pos_r = 0;
    end

    always @(posedge clk) begin
        if (rst) begin
            valid  <= 1'b0;
            data   <= {WIDTH{1'b0}};
            sor    <= 1'b0;
            eor    <= 1'b0;
            rec    <= 32'd0;
            fields <= {NF*32{1'b0}};
            done   <= 1'b0;
            pos_r   = 0;
            rec_r   = 0;
            k_r     = 0;
        end else begin
            valid <= 1'b0;
            sor   <= 1'b0;
            eor   <= 1'b0;
            if (next && pos_r < n_words_r) begin
                // leere Datensaetze ueberspringen
                while (idx_mem[rec_r*NF + 1] == 32'd0)
                    rec_r = rec_r + 1;
                valid <= 1'b1;
                data  <= dat_mem[pos_r];
                rec   <= rec_r;
                for (f = 0; f < NF; f = f + 1)
                    fields[f*32 +: 32] <= idx_mem[rec_r*NF + f];
                sor   <= (k_r == 0);
                pos_r  = pos_r + 1;
                k_r    = k_r + 1;
                if (k_r == idx_mem[rec_r*NF + 1]) begin
                    eor   <= 1'b1;
                    rec_r  = rec_r + 1;
                    k_r    = 0;
                end
                if (pos_r == n_words_r)
                    done <= 1'b1;
            end
        end
    end
endmodule

`default_nettype wire
