// hnap_mapper.v - Mapper: Codebits aus tx_bit_ram -> Zellen je OFDM-Symbol (AP-20, ARCH §6.4, §6.8 N1)
//
// Je Symbol-Auftrag (sym_start) laeuft das Modul ueber die Bins 0...63 (Reihenfolge von phy_mod,
// H/phy/phy_common.c:151-166). An jedem DATA-Platz des Rasters (hnap_cellmap mit dem
// Symboltabellen-Eintrag sym_ent), solange der Kanal noch Zellen hat, liest es bps Bits aus dem
// Bitspeicher (MSB zuerst, sequenziell ab Bit 0 des Kanals), bildet den Symbolindex (letzte Gruppe
// mit Nullbits aufgefuellt, L/src/utility/src/pack_bytes.c:331-338, D09 §10 Nr. 10) und gibt die
// Zelle aus dem Konstellations-ROM aus. Nach ceil(Codebits/bps) Zellen ist der Kanal zu Ende
// (phy_mod bricht nach buf_len Zellen ab); alle weiteren Plaetze bleiben leer - es wird nichts
// ausgegeben, hnap_ofdm_tx setzt dort Null (ARCH §6.4: "leere Zellen sendet die PL als Null";
// COMPAT.ue_no_clear ist nicht umgesetzt).
//
// Auftrag (V; angenommen nur bei sym_busy = 0, ein sym_start waehrend sym_busy wird verworfen
// und meldet sym_ovr):
//   sym_ent   [11:0]  Eintrag der Symboltabelle (hnap_symtab): Typ und pilot bestimmen das Raster
//   sym_en            1 = das Symbol traegt einen zugewiesenen Kanal; 0 = keine Zellen
//   sym_first         1 = erstes Symbol des Kanals: Zellen- und Bitzaehler auf 0
//                     (im Normalfall sym_ent[3], first_of_slot)
//   sym_kind  [2:0]   wie hnap_tx_coder.job_kind (0/3 Datenslot, 1 DLCTRL, 2 Sync-Info,
//                     4 ULCTRL, 5 RACH; 6, 7 und Datenslot mit mcs 7 liefern keine Zelle)
//   sym_mcs   [2:0]   nur Datenslot
//   sym_slot  [1:0]   Kanal wie hnap_tx_coder.job_slot: Datenslot -> Bank slot[0], ULCTRL ->
//                     ULCTRL-Nummer slot[0]; sonst ohne Bedeutung
// Kanalgroessen:  Datenslot MCS 0...6: 1008/1000/2016/2008/3024/3016/4032 Codebits,
//                 bps 2/2/4/4/6/6/8 -> 504/500/504/502/504/503/504 Zellen (D09 §8.7);
//                 DLCTRL 112 Codebits -> 56 Zellen; Sync-Info/ULCTRL/RACH 64 -> 32; QPSK.
// Bitspeicher-Adresse (wie hnap_tx_coder): Datenslot {1'b0, slot[0], n[11:0]};
//   Steuerkanal {1'b1, 2'b00, kind, u, n[6:0]}, u = slot[0] bei ULCTRL, sonst 0.
//
// Ausgang (V, ARCH §6.8 N1): cell_valid, cell_bin (aufsteigend), cell_i/q s20.8 (tx.FMT_M1;
//   ROM-Wort {I[19:0], Q[19:0]}, Adresse = Symbolindex). Zusaetzlich zur Beobachtung cell_sym
//   (Symbolindex = Stufe s4) und cell_mod (0 QPSK, 1 16-QAM, 2 64-QAM, 3 256-QAM).
//   sym_done: ein Takt, wenn Bin 63 behandelt ist - im Takt der letzten Zelle, falls Bin 63 eine
//   Zelle traegt, sonst danach (auch ganz ohne Zelle); nie vor der letzten Zelle. Das ist
//   cell_end von hnap_ofdm_tx (AP-21). sym_ncell = Zellen dieses Symbols, ch_ncell = Zellen des
//   Kanals bisher (beide gueltig ab sym_done).
//
// ROM-Dateien: Format s20.8 (ARCH §17 W1); die Inhalte erzeugt tools/gen_roms.py nach rtl/rom/
// (const_*_s20p8.hex, Stufe 4), eingebunden ueber die Parameter.
//
// Zeit: 1 Takt je Bin ohne Zelle, bps + 3 Takte je Zelle, +1 bis sym_done; gemessen in tb/ap20
// (RESULT.md K8).
`timescale 1ns/1ps
`default_nettype none

module hnap_mapper #(
    parameter QPSK_FILE   = "const_qpsk_s20p8.hex",
    parameter QAM16_FILE  = "const_qam16_s20p8.hex",
    parameter QAM64_FILE  = "const_qam64_s20p8.hex",
    parameter QAM256_FILE = "const_qam256_s20p8.hex",
    parameter S0_FILE     = "s0_sign.hex",
    parameter S1_FILE     = "s1_sign.hex"
) (
    input  wire        clk,
    input  wire        rst,            // synchron, aktiv 1
    // ---- Symbol-Auftrag ---------------------------------------------------------
    input  wire        sym_start,
    input  wire [11:0] sym_ent,
    input  wire        sym_en,
    input  wire        sym_first,
    input  wire [2:0]  sym_kind,
    input  wire [2:0]  sym_mcs,
    input  wire [1:0]  sym_slot,
    output wire        sym_busy,
    output reg         sym_done,
    output reg         sym_ovr,
    output reg  [5:0]  sym_ncell,
    output wire [9:0]  ch_ncell,
    // ---- Bitspeicher, Leseport (hnap_tx_coder) ---------------------------------
    output wire        br_en,
    output wire [13:0] br_addr,
    input  wire        br_bit,
    // ---- Zellen -------------------------------------------------------------------
    output reg         cell_valid,
    output reg  [5:0]  cell_bin,
    output reg  [19:0] cell_i,
    output reg  [19:0] cell_q,
    output reg  [7:0]  cell_sym,
    output reg  [1:0]  cell_mod
);
    localparam [2:0] K_DLSLOT = 3'd0, K_DLCTRL = 3'd1, K_ULSLOT = 3'd3, K_ULCTRL = 3'd4,
                     K_RACH = 3'd5;
    localparam [1:0] C_DATA = 2'd2;

    localparam [2:0] S_IDLE = 3'd0,    // wartet auf sym_start
                     S_SCAN = 3'd1,    // ein Bin je Takt
                     S_RD   = 3'd2,    // bps Lesezugriffe
                     S_WAIT = 3'd3,    // letztes Bit kommt an
                     S_ROM  = 3'd4;    // Symbolindex vollstaendig -> Zelle

    reg [39:0] rom_qpsk   [0:3];
    reg [39:0] rom_qam16  [0:15];
    reg [39:0] rom_qam64  [0:63];
    reg [39:0] rom_qam256 [0:255];

    initial begin
        $readmemh(QPSK_FILE,   rom_qpsk);
        $readmemh(QAM16_FILE,  rom_qam16);
        $readmemh(QAM64_FILE,  rom_qam64);
        $readmemh(QAM256_FILE, rom_qam256);
    end

    reg [2:0]  state_r;
    reg [11:0] ent_r;
    reg        en_r;
    reg [2:0]  kind_r;
    reg [2:0]  mcs_r;
    reg        sl_r;        // slot[0]: Bank bzw. ULCTRL-Nummer
    reg [5:0]  bin_r;
    reg [9:0]  cnt_r;       // Zellen des Kanals bisher
    reg [12:0] bpos_r;      // naechstes Codebit des Kanals
    reg [2:0]  k_r;         // Lesezugriffe dieser Zelle
    reg        rd_v_r;      // im Vortakt gelesen: br_bit gilt
    reg        rd_z_r;      // ... aber hinter dem Blockende: Nullbit
    reg [7:0]  sidx_r;      // Symbolindex im Aufbau

    wire st_idle = (state_r == S_IDLE);
    wire st_scan = (state_r == S_SCAN);
    wire st_rd   = (state_r == S_RD);
    wire st_wait = (state_r == S_WAIT);
    wire st_rom  = (state_r == S_ROM);

    assign sym_busy = ~st_idle;
    assign ch_ncell = cnt_r;

    // ---- Kanalgroessen ------------------------------------------------------------
    wire is_data = (kind_r == K_DLSLOT) || (kind_r == K_ULSLOT);

    reg [1:0]  mod_c;       // bps/2 - 1
    reg [9:0]  ncell_c;     // Zellen des Kanals
    reg [12:0] nbit_c;      // Codebits des Kanals

    always @* begin
        mod_c   = 2'd0;
        ncell_c = 10'd32;
        nbit_c  = 13'd64;
        if (is_data) begin
            case (mcs_r)
                3'd0:    begin mod_c = 2'd0; ncell_c = 10'd504; nbit_c = 13'd1008; end
                3'd1:    begin mod_c = 2'd0; ncell_c = 10'd500; nbit_c = 13'd1000; end
                3'd2:    begin mod_c = 2'd1; ncell_c = 10'd504; nbit_c = 13'd2016; end
                3'd3:    begin mod_c = 2'd1; ncell_c = 10'd502; nbit_c = 13'd2008; end
                3'd4:    begin mod_c = 2'd2; ncell_c = 10'd504; nbit_c = 13'd3024; end
                3'd5:    begin mod_c = 2'd2; ncell_c = 10'd503; nbit_c = 13'd3016; end
                3'd6:    begin mod_c = 2'd3; ncell_c = 10'd504; nbit_c = 13'd4032; end
                default: begin mod_c = 2'd0; ncell_c = 10'd0;   nbit_c = 13'd0;    end
            endcase
        end else if (kind_r == K_DLCTRL) begin
            ncell_c = 10'd56;
            nbit_c  = 13'd112;
        end else if (kind_r > K_RACH) begin
            ncell_c = 10'd0;
            nbit_c  = 13'd0;
        end
    end

    wire [2:0] k_last = {mod_c, 1'b1};          // bps - 1 = 1, 3, 5, 7

    // ---- Raster ---------------------------------------------------------------------
    wire [1:0] cm_cls;
    wire [1:0] cm_sc_nc;
    wire [2:0] cm_pidx_nc;
    wire [5:0] cm_ndata_nc;

    hnap_cellmap #(
        .S0_FILE (S0_FILE),
        .S1_FILE (S1_FILE)
    ) u_cellmap (
        .ent       (ent_r),
        .bin       (bin_r),
        .cls       (cm_cls),
        .sc_type   (cm_sc_nc),
        .pilot_idx (cm_pidx_nc),
        .ndata     (cm_ndata_nc)
    );

    wire take_cell = st_scan & en_r & (cm_cls == C_DATA) & (cnt_r < ncell_c);
    wire last_bin  = (bin_r == 6'd63);

    // ---- Bitspeicher lesen -------------------------------------------------------
    wire        ctl_u = (kind_r == K_ULCTRL) & sl_r;
    assign br_en   = st_rd;
    assign br_addr = is_data ? {1'b0, sl_r, bpos_r[11:0]} : {1'b1, 2'b00, kind_r, ctl_u, bpos_r[6:0]};

    // ---- Konstellations-ROM ---------------------------------------------------------
    wire [39:0] w_qpsk   = rom_qpsk[sidx_r[1:0]];
    wire [39:0] w_qam16  = rom_qam16[sidx_r[3:0]];
    wire [39:0] w_qam64  = rom_qam64[sidx_r[5:0]];
    wire [39:0] w_qam256 = rom_qam256[sidx_r];
    wire [39:0] w_rom    = (mod_c == 2'd0) ? w_qpsk  :
                           (mod_c == 2'd1) ? w_qam16 :
                           (mod_c == 2'd2) ? w_qam64 : w_qam256;

    always @(posedge clk) begin
        if (rst) begin
            state_r    <= S_IDLE;
            ent_r      <= 12'd0;
            en_r       <= 1'b0;
            kind_r     <= 3'd0;
            mcs_r      <= 3'd0;
            sl_r       <= 1'b0;
            bin_r      <= 6'd0;
            cnt_r      <= 10'd0;
            bpos_r     <= 13'd0;
            k_r        <= 3'd0;
            rd_v_r     <= 1'b0;
            rd_z_r     <= 1'b0;
            sidx_r     <= 8'd0;
            sym_done   <= 1'b0;
            sym_ovr    <= 1'b0;
            sym_ncell  <= 6'd0;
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
            rd_v_r     <= st_rd;
            rd_z_r     <= (bpos_r >= nbit_c);

            if (rd_v_r)
                sidx_r <= {sidx_r[6:0], br_bit & ~rd_z_r};

            if (st_idle & sym_start) begin
                state_r   <= S_SCAN;
                ent_r     <= sym_ent;
                en_r      <= sym_en;
                kind_r    <= sym_kind;
                mcs_r     <= sym_mcs;
                sl_r      <= sym_slot[0];
                bin_r     <= 6'd0;
                sym_ncell <= 6'd0;
                if (sym_first) begin
                    cnt_r  <= 10'd0;
                    bpos_r <= 13'd0;
                end
            end

            if (st_scan) begin
                if (take_cell) begin
                    state_r <= S_RD;
                    k_r     <= 3'd0;
                    sidx_r  <= 8'd0;
                end else if (last_bin) begin
                    state_r  <= S_IDLE;
                    sym_done <= 1'b1;
                end else begin
                    bin_r <= bin_r + 6'd1;
                end
            end

            if (st_rd) begin
                bpos_r <= bpos_r + 13'd1;
                k_r    <= k_r + 3'd1;
                if (k_r == k_last)
                    state_r <= S_WAIT;
            end

            if (st_wait)
                state_r <= S_ROM;

            if (st_rom) begin
                cell_valid <= 1'b1;
                cell_bin   <= bin_r;
                cell_i     <= w_rom[39:20];
                cell_q     <= w_rom[19:0];
                cell_sym   <= sidx_r;
                cell_mod   <= mod_c;
                cnt_r      <= cnt_r + 10'd1;
                sym_ncell  <= sym_ncell + 6'd1;
                if (last_bin) begin
                    state_r  <= S_IDLE;
                    sym_done <= 1'b1;
                end else begin
                    bin_r   <= bin_r + 6'd1;
                    state_r <= S_SCAN;
                end
            end
        end
    end

    wire unused_ok = &{1'b0, cm_sc_nc, cm_pidx_nc, cm_ndata_nc, bpos_r[12], sym_slot[1]};
endmodule

`default_nettype wire
