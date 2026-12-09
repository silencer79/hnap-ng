// hnap_cellmap.v - Zellenraster je OFDM-Symbol (AP-13, ARCH §6.3)
//
// Rein kombinatorisch: Symboltabellen-Eintrag ent (Format hnap_symtab.v) und Bin
// (FFT-Folge, 0 = DC, 1...31 positive, 32...63 negative Frequenzen) -> Klasse des Bins.
// Der Abnehmer zaehlt bin aufsteigend 0...63 (Reihenfolge von phy_mod/phy_demod_soft,
// H/phy/phy_common.c:151-166, 171-190) und nimmt bei cls = DATA die naechste Zelle.
//
// Traegerbelegung (H/phy/phy_config.c:101-121, cfg.txt "subcarrier_alloc"):
//   Bins 0...19 und 44...63 DATA, davon 2, 7, 12, 17, 46, 51, 56, 61 PILOT, 20...43 NULL.
//   sc_type traegt den liquid-Code: 0 NULL, 1 PILOT, 2 DATA.
//
// Klasse cls:  0 NULL   1 PILOT   2 DATA   3 PRAEAMBEL
//   Kanal-Symbole (type DATA, DLCTRL, SYNCINFO, ULCTRL, RA_REQ): die Regel von phy_mod,
//     "(Symbol ohne Pilot und Traeger != NULL) oder Traeger == DATA":
//       pilot = 1: DATA-Traeger -> DATA, PILOT-Traeger -> PILOT          (32 Plaetze)
//       pilot = 0: DATA- und PILOT-Traeger -> DATA                        (40 Plaetze)
//   NUR_PILOT: PILOT-Traeger -> PILOT, wenn pilot = 1; sonst alles NULL.
//   S0A, S0B: belegte Bins von S0 -> PRAEAMBEL;  S1: belegte Bins von S1 -> PRAEAMBEL
//     (rtl/rom/s0_sign.hex, s1_sign.hex, Bit 1 = belegt).
//   LEER, PTT_MARK und die nicht vergebenen Typen 11...15: alles NULL, auch wenn das
//     pilot-Bit gesetzt ist (UL-Subframe 0, docs/abweichungen/ap01.md §3 Nr. 1).
//
// pilot_idx: Platz des Pilot-Traegers in der Reihenfolge, in der liquid die PN-Bits
//   verbraucht (46, 51, 56, 61, 2, 7, 12, 17 -> 0...7, L/src/multichannel/src/
//   ofdmframegen.c:287-297; zugleich der Index n von rtl/rom/pilot_fit_w.hex); nur bei
//   sc_type = PILOT gueltig, sonst 0.
// ndata: Zahl der DATA-Plaetze des Symbols (0, 32 oder 40).
//
// "Belegt" heisst hier "Platz im Raster". Ob ein Platz eine Zelle traegt (Kanal
// zugewiesen, Zellenzahl des MCS noch nicht erreicht) und ob das Symbol ueberhaupt
// gesendet wird, entscheiden hnap_tx_ctl/hnap_mapper bzw. hnap_slotctl.
`timescale 1ns/1ps
`default_nettype none

module hnap_cellmap #(
    parameter S0_FILE = "s0_sign.hex",
    parameter S1_FILE = "s1_sign.hex"
) (
    input  wire [11:0] ent,
    input  wire [5:0]  bin,
    output wire [1:0]  cls,
    output wire [1:0]  sc_type,
    output wire [2:0]  pilot_idx,
    output wire [5:0]  ndata
);
    localparam [3:0] T_NUR_PILOT = 4'd1, T_DATA = 4'd2, T_DLCTRL = 4'd3, T_S0A = 4'd4,
                     T_S0B = 4'd5, T_S1 = 4'd6, T_SYNCINFO = 4'd7, T_ULCTRL = 4'd8,
                     T_RA_REQ = 4'd9;
    localparam [1:0] C_NULL = 2'd0, C_PILOT = 2'd1, C_DATA = 2'd2, C_PRE = 2'd3;
    localparam [1:0] SC_NULL = 2'd0, SC_PILOT = 2'd1, SC_DATA = 2'd2;

    // Bit 1 = Bin belegt, Bit 0 = Vorzeichen (hier nicht gebraucht)
    reg [1:0] s0_rom [0:63];
    reg [1:0] s1_rom [0:63];

    initial begin
        $readmemh(S0_FILE, s0_rom);
        $readmemh(S1_FILE, s1_rom);
    end

    wire [3:0] etype  = ent[11:8];
    wire       epilot = ent[5];

    // ---- Traegerbelegung -------------------------------------------------------
    reg       is_pilot_sc;
    reg [2:0] pidx;

    always @* begin
        is_pilot_sc = 1'b1;
        case (bin)
            6'd46:   pidx = 3'd0;
            6'd51:   pidx = 3'd1;
            6'd56:   pidx = 3'd2;
            6'd61:   pidx = 3'd3;
            6'd2:    pidx = 3'd4;
            6'd7:    pidx = 3'd5;
            6'd12:   pidx = 3'd6;
            6'd17:   pidx = 3'd7;
            default: begin
                pidx        = 3'd0;
                is_pilot_sc = 1'b0;
            end
        endcase
    end

    wire is_null_sc = (bin >= 6'd20) && (bin <= 6'd43);

    assign sc_type   = is_null_sc ? SC_NULL : (is_pilot_sc ? SC_PILOT : SC_DATA);
    assign pilot_idx = pidx;

    // ---- Symbolart ---------------------------------------------------------------
    wire is_chan = (etype == T_DATA) || (etype == T_DLCTRL) || (etype == T_SYNCINFO) ||
                   (etype == T_ULCTRL) || (etype == T_RA_REQ);
    wire is_s0   = (etype == T_S0A) || (etype == T_S0B);
    wire is_s1   = (etype == T_S1);

    wire [1:0] s0_word = s0_rom[bin];
    wire [1:0] s1_word = s1_rom[bin];

    reg [1:0] cls_c;

    always @* begin
        cls_c = C_NULL;
        if (is_chan) begin
            if (sc_type == SC_DATA)
                cls_c = C_DATA;
            else if (sc_type == SC_PILOT)
                cls_c = epilot ? C_PILOT : C_DATA;
        end else if (etype == T_NUR_PILOT) begin
            if (sc_type == SC_PILOT && epilot)
                cls_c = C_PILOT;
        end else if (is_s0) begin
            if (s0_word[1])
                cls_c = C_PRE;
        end else if (is_s1) begin
            if (s1_word[1])
                cls_c = C_PRE;
        end
    end

    assign cls   = cls_c;
    assign ndata = !is_chan ? 6'd0 : (epilot ? 6'd32 : 6'd40);

    wire unused_ok = &{1'b0, ent[7:6], ent[4:0], s0_word[0], s1_word[0]};
endmodule

`default_nettype wire
