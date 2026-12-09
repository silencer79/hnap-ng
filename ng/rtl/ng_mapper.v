// ng_mapper.v - Mapper des HNAP-NG-Datenschlitzes: Sendebits (Strom von ng_ldpc_enc) -> Zellen je Datensymbol
//
// Vorbild fpga/rtl/hnap_mapper.v (Auftrag je Symbol, Zellenausgang Typ "V" an den OFDM-Sender, sym_done = cell_end).
// Bitgenau nach ng/sim/schlitz_fest.py, Schritt S1 (Sender.zellen):
//   Je Datensymbol laeuft das Modul ueber die 44 Traeger in aufsteigender Frequenz, Plaetze bin = 42, 43, ..., 63,
//   1, 2, ..., 22 (Zellreihenfolge wie schlitz.py, Festlegung (1) des Auftraggebers). An jedem DATA-Platz des Rasters
//   (ng_cellmap mit dem Eintrag sym_ent; nur Typ 12 NG_DATA hat DATA-Plaetze), solange der Schlitz noch Zellen hat
//   (520 je Schlitz, 40 je Datensymbol), nimmt es Qm Bits aus dem Bitstrom (Sendereihenfolge f von ng_ldpc_enc:
//   Zelle fuer Zelle, je Zelle Bit 0 zuerst) und bildet je Achse das Muster
//       I-Achse: Bits 0, 2, 4, 6 der Zelle, Q-Achse: Bits 1, 3, 5, 7, das erste Bit ist das hoechstwertige
//   (Gray-QAM nach TS 38.211 wie ng/sim/qam.py). Zellwert je Achse aus schlitz_map.hex (32 x s20.8, LUT-ROM):
//       Adresse = 2^(Qm/2) - 2 + Muster   (Qm 2: 0...1, Qm 4: 2...5, Qm 6: 6...13, Qm 8: 14...29)
//   Die Zellen sind s20.8 in I16-Einheiten (Aussteuerung 8196, Einheit 316 312 bei 44 Traegern).
//
// Auftrag (V; angenommen nur bei sym_busy = 0, ein sym_start waehrend sym_busy wird verworfen und meldet sym_ovr):
//   sym_ent [11:0]  Eintrag der Symboltabelle (Typ [11:8]: 12 = NG_DATA traegt Zellen, alle anderen keine)
//   sym_en          1 = das Symbol traegt den Schlitz; 0 = keine Zellen
//   sym_first       1 = erstes Datensymbol des Schlitzes: Zellenzaehler auf 0
//   sym_stufe [3:0] Stufe 0...14 (ng/sim/stufen.py): Qm = 2 fuer 0...4, 4 fuer 5...8, 6 fuer 9...11, 8 fuer 12...14;
//                   Stufe 15 (unbelegt wie im Kodierer) liefert keine Zelle
//
// Bitstrom (Valid/Ready wie ng_ldpc_enc out_*, Uebernahme bei bit_valid & bit_ready an der Taktflanke):
//   bit_valid/bit_ready/bit_data/bit_last. bit_ready = 1 nur waehrend eine Zelle gelesen wird (haengt nur von
//   Registern ab). Je Schlitz werden genau E = 520 * Qm Bits genommen; das letzte muss bit_last tragen, alle anderen
//   nicht - sonst einen Takt err_last (der Zaehler laeuft trotzdem weiter, Pruefung nur).
//   Den Strom kann ng_ldpc_enc unmittelbar liefern (Bits stehen, solange bit_ready = 0) oder ein Leser vor einem
//   Bitspeicher.
//
// Ausgang (V, wie hnap_mapper): cell_valid, cell_bin (Traeger aufsteigend), cell_i/q s20.8; zur Beobachtung
//   cell_sym = {Muster I [3:0], Muster Q [3:0]} und cell_mod (0 QPSK, 1 16QAM, 2 64QAM, 3 256QAM).
//   sym_done: ein Takt, wenn der letzte Traeger (bin 22, ein Datentraeger) behandelt ist - im Takt seiner Zelle bzw.
//   ohne Zelle danach; nie vor der letzten Zelle. Das ist cell_end von ng_ofdm_tx. sym_ncell = Zellen dieses Symbols,
//   ch_ncell = Zellen des Schlitzes bisher (beide gueltig ab sym_done).
//
// Zeit: 1 Takt je Platz ohne Zelle, Qm + 2 Takte je Zelle (ohne Wartetakte am Biteingang); sym_done kommt
//   5 + 40 * (Qm + 2) Takte nach dem Takt mit sym_start (165 / 245 / 325 / 405 fuer Qm 2/4/6/8; gemessen in
//   ng/tb/tx_slot, ergebnis.txt).
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context in ng_tx_slot, nach Verdrahtung bei 10 ns): 80 LUT, 83 FF,
//   kein Blockspeicher, kein DSP; schlechtester Weg +3,918 ns (ng/tb/tx_slot/ergebnis.txt).
`timescale 1ns/1ps
`default_nettype none

module ng_mapper #(
    parameter MAP_FILE = "schlitz_map.hex"
) (
    input  wire        clk,
    input  wire        rst,            // synchron, aktiv 1
    // ---- Symbol-Auftrag ---------------------------------------------------------------------------------
    input  wire        sym_start,
    input  wire [11:0] sym_ent,
    input  wire        sym_en,
    input  wire        sym_first,
    input  wire [3:0]  sym_stufe,
    output wire        sym_busy,
    output reg         sym_done,
    output reg         sym_ovr,
    output reg  [5:0]  sym_ncell,
    output wire [9:0]  ch_ncell,
    // ---- Sendebits (ng_ldpc_enc out_*) -------------------------------------------------------------------
    input  wire        bit_valid,
    output wire        bit_ready,
    input  wire        bit_data,
    input  wire        bit_last,
    output reg         err_last,
    // ---- Zellen ------------------------------------------------------------------------------------------
    output reg         cell_valid,
    output reg  [5:0]  cell_bin,
    output reg  [19:0] cell_i,
    output reg  [19:0] cell_q,
    output reg  [7:0]  cell_sym,
    output reg  [1:0]  cell_mod
);
    localparam [1:0] C_DATA = 2'd2;
    localparam [1:0] S_IDLE = 2'd0,    // wartet auf sym_start
                     S_SCAN = 2'd1,    // ein Platz je Takt
                     S_RD   = 2'd2,    // Qm Bits aus dem Strom
                     S_ROM  = 2'd3;    // Muster vollstaendig -> Zelle
    localparam [9:0] NZELLEN = 10'd520;
    localparam [5:0] BIN_ERST = 6'd42, BIN_LETZT = 6'd22;

    (* rom_style = "distributed" *)
    reg [19:0] map_rom [0:31];
    initial $readmemh(MAP_FILE, map_rom);

    reg [1:0]  state_r;
    reg [11:0] ent_r;
    reg        en_r;
    reg        ok_r;        // Stufe belegt (0...14)
    reg [1:0]  mod_r;       // Qm/2 - 1
    reg [5:0]  bin_r;
    reg [9:0]  cnt_r;       // Zellen des Schlitzes bisher
    reg [2:0]  k_r;         // Bit der laufenden Zelle
    reg [3:0]  pi_r;        // Muster I-Achse
    reg [3:0]  pq_r;        // Muster Q-Achse

    wire st_idle = (state_r == S_IDLE);
    wire st_scan = (state_r == S_SCAN);
    wire st_rd   = (state_r == S_RD);
    wire st_rom  = (state_r == S_ROM);

    assign sym_busy  = ~st_idle;
    assign ch_ncell  = cnt_r;
    assign bit_ready = st_rd;

    // ---- Raster ------------------------------------------------------------------------------------------
    wire [1:0] cm_cls;
    wire [1:0] cm_sc_nc;
    wire [4:0] cm_pidx_nc;
    wire [5:0] cm_ndata_nc;
    wire       cm_ng_nc;

    ng_cellmap u_cellmap (
        .ent(ent_r), .bin(bin_r), .cls(cm_cls), .sc_type(cm_sc_nc), .pilot_idx(cm_pidx_nc), .ndata(cm_ndata_nc),
        .is_ng(cm_ng_nc)
    );

    wire       take_cell = st_scan & en_r & ok_r & (cm_cls == C_DATA) & (cnt_r != NZELLEN);
    wire       last_bin  = (bin_r == BIN_LETZT);
    wire [5:0] bin_next  = (bin_r == 6'd63) ? 6'd1 : (bin_r + 6'd1);
    wire [2:0] k_last    = {mod_r, 1'b1};                   // Qm - 1 = 1, 3, 5, 7
    wire       bit_fire  = bit_valid & st_rd;
    wire       ende_soll = (cnt_r == NZELLEN - 10'd1) && (k_r == k_last);

    // ---- Stufe -> Modulation (ng/sim/stufen.py) ------------------------------------------------------------
    reg  [1:0] mod_c;
    always @* begin
        if (sym_stufe <= 4'd4)       mod_c = 2'd0;
        else if (sym_stufe <= 4'd8)  mod_c = 2'd1;
        else if (sym_stufe <= 4'd11) mod_c = 2'd2;
        else                         mod_c = 2'd3;
    end

    // ---- Konstellations-ROM ------------------------------------------------------------------------------
    wire [4:0] basis = (mod_r == 2'd0) ? 5'd0 : ((mod_r == 2'd1) ? 5'd2 : ((mod_r == 2'd2) ? 5'd6 : 5'd14));
    wire [4:0] adr_i = basis + {1'b0, pi_r};
    wire [4:0] adr_q = basis + {1'b0, pq_r};

    always @(posedge clk) begin
        if (rst) begin
            state_r    <= S_IDLE;
            ent_r      <= 12'd0;
            en_r       <= 1'b0;
            ok_r       <= 1'b0;
            mod_r      <= 2'd0;
            bin_r      <= BIN_ERST;
            cnt_r      <= 10'd0;
            k_r        <= 3'd0;
            pi_r       <= 4'd0;
            pq_r       <= 4'd0;
            sym_done   <= 1'b0;
            sym_ovr    <= 1'b0;
            sym_ncell  <= 6'd0;
            err_last   <= 1'b0;
            cell_valid <= 1'b0;
            cell_bin   <= 6'd0;
            cell_i     <= 20'd0;
            cell_q     <= 20'd0;
            cell_sym   <= 8'd0;
            cell_mod   <= 2'd0;
        end else begin
            sym_done   <= 1'b0;
            sym_ovr    <= sym_start & ~st_idle;
            cell_valid <= 1'b0;
            err_last   <= bit_fire & (bit_last != ende_soll);

            if (st_idle & sym_start) begin
                state_r   <= S_SCAN;
                ent_r     <= sym_ent;
                en_r      <= sym_en;
                ok_r      <= (sym_stufe != 4'd15);
                mod_r     <= mod_c;
                bin_r     <= BIN_ERST;
                sym_ncell <= 6'd0;
                if (sym_first)
                    cnt_r <= 10'd0;
            end

            if (st_scan) begin
                if (take_cell) begin
                    state_r <= S_RD;
                    k_r     <= 3'd0;
                    pi_r    <= 4'd0;
                    pq_r    <= 4'd0;
                end else if (last_bin) begin
                    state_r  <= S_IDLE;
                    sym_done <= 1'b1;
                end else begin
                    bin_r <= bin_next;
                end
            end

            if (bit_fire) begin
                if (k_r[0])
                    pq_r <= {pq_r[2:0], bit_data};
                else
                    pi_r <= {pi_r[2:0], bit_data};
                k_r <= k_r + 3'd1;
                if (k_r == k_last)
                    state_r <= S_ROM;
            end

            if (st_rom) begin
                cell_valid <= 1'b1;
                cell_bin   <= bin_r;
                cell_i     <= map_rom[adr_i];
                cell_q     <= map_rom[adr_q];
                cell_sym   <= {pi_r, pq_r};
                cell_mod   <= mod_r;
                cnt_r      <= cnt_r + 10'd1;
                sym_ncell  <= sym_ncell + 6'd1;
                if (last_bin) begin
                    state_r  <= S_IDLE;
                    sym_done <= 1'b1;
                end else begin
                    bin_r   <= bin_next;
                    state_r <= S_SCAN;
                end
            end
        end
    end

    wire unused_ok = &{1'b0, cm_sc_nc, cm_pidx_nc, cm_ndata_nc, cm_ng_nc};
endmodule

`default_nettype wire
