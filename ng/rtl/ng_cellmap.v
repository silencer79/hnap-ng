// ng_cellmap.v - Zellenraster des HNAP-NG-Datenschlitzes (Symboltypen NG_REF, NG_DATA)
//
// Rein kombinatorisch wie fpga/rtl/hnap_cellmap.v: Symboltabellen-Eintrag ent (Format hnap_symtab.v, Typ in [11:8])
// und Platz bin der FFT (0 = Gleichanteil, 1...31 positive, 32...63 negative Frequenzen) -> Klasse des Platzes.
//
// Raster (ng/sim/schlitz.py mit Schlitz(n_pilot = 4, n_seite = 22), Kopf von ng/sim/schlitz_fest.py):
//   44 Traeger k = -22 ... -1, +1 ... +22 = Plaetze 42 ... 63 und 1 ... 22; Plaetze 0 und 23 ... 41 bleiben leer.
//   Gerade Traeger g_j, j = 0 ... 21 aufsteigend (k = -22, -20, ..., -2, +2, ..., +22 = Plaetze 42, 44, ..., 62,
//   2, 4, ..., 22): j = bin/2 - 21 fuer bin >= 42, j = bin/2 + 10 fuer bin <= 22.
//   Piloten p = 0 ... 3 der Datensymbole: Traeger -17, -6, +6, +17 = Plaetze 47, 58, 6, 17.
//
// Klasse cls (Kodierung wie hnap_cellmap: 0 NULL, 1 PILOT, 2 DATA; 3 kommt hier nicht vor):
//   Typ 11 NG_REF  (Symbol 0 des Schlitzes, Referenz): die 22 geraden Traeger -> PILOT mit pilot_idx = j
//                  (Wert aus schlitz_ref.hex[j]); alle anderen Plaetze NULL (auch die ungeraden Traeger).
//   Typ 12 NG_DATA (Symbole 1 ... 13): die 4 Pilottraeger -> PILOT mit pilot_idx = p (Wert aus schlitz_pilot.hex[m]
//                  Bit p); die uebrigen 40 Traeger -> DATA; sonst NULL.
//   alle anderen Typen: NULL (die alten Typen 0 ... 10 bleiben Sache von hnap_cellmap; beim spaeteren Einbau waehlt
//                  is_ng zwischen beiden Rastern).
// C1: Die Art-Bits ent[1:0] (Steuerbereich, ng/fpga/c1_naht.md §1 Nr. 2, 4) wertet dieses Modul nicht aus: SE (Typ 12,
//     Art 1) hat das Raster von NG_DATA (4 Piloten, 40 Zellen), SREF (Typ 11, Art 1) das von NG_REF. Die Pilotzeile
//     (Vorzeichen der Piloten) wählt ng_ofdm_tx aus dem slot-Feld. Keine neuen Ports und keine Funktionsänderung, weil
//     ng_cellmap im unveränderten ng_mapper mit voller Portliste instanziiert ist (ng_mapper.v:112-115).
// sc_type: Traegerart des NG-Rasters ohne Ruecksicht auf den Typ (0 NULL, 1 PILOT = Pilottraeger der Datensymbole,
//   2 DATA = einer der 40 Datentraeger).  ndata: Zahl der DATA-Plaetze des Symbols (40 bei NG_DATA, sonst 0).
// Zellreihenfolge (Festlegung (1) des Auftraggebers, wie schlitz.py): je Datensymbol Traeger aufsteigend
//   -22 ... +22 ohne Piloten; der Abnehmer (ng_mapper) zaehlt dafuer bin = 42, 43, ..., 63, 1, 2, ..., 22.
`timescale 1ns/1ps
`default_nettype none

module ng_cellmap (
    input  wire [11:0] ent,
    input  wire [5:0]  bin,
    output wire [1:0]  cls,
    output wire [1:0]  sc_type,
    output wire [4:0]  pilot_idx,
    output wire [5:0]  ndata,
    output wire        is_ng
);
    localparam [3:0] T_NG_REF = 4'd11, T_NG_DATA = 4'd12;
    localparam [1:0] C_NULL = 2'd0, C_PILOT = 2'd1, C_DATA = 2'd2;
    localparam [1:0] SC_NULL = 2'd0, SC_PILOT = 2'd1, SC_DATA = 2'd2;

    wire [3:0] etype  = ent[11:8];
    wire       is_ref = (etype == T_NG_REF);
    wire       is_dat = (etype == T_NG_DATA);

    // ---- Traegerbelegung -----------------------------------------------------------------------------
    wire       oben   = (bin >= 6'd42);                       // negative Traeger -22 ... -1
    wire       unten  = (bin >= 6'd1) && (bin <= 6'd22);      // positive Traeger +1 ... +22
    wire       belegt = oben || unten;
    wire       gerade = belegt && !bin[0];

    reg        is_pil;
    reg  [1:0] pidx;
    always @* begin
        is_pil = 1'b1;
        case (bin)
            6'd47:   pidx = 2'd0;          // k = -17
            6'd58:   pidx = 2'd1;          // k = -6
            6'd6:    pidx = 2'd2;          // k = +6
            6'd17:   pidx = 2'd3;          // k = +17
            default: begin
                pidx   = 2'd0;
                is_pil = 1'b0;
            end
        endcase
    end

    // j = bin/2 - 21 (oben) bzw. bin/2 + 10 (unten); 5 bit genuegen (0 ... 21)
    wire [4:0] j_ref = oben ? (bin[5:1] - 5'd21) : (bin[5:1] + 5'd10);

    assign sc_type   = !belegt ? SC_NULL : (is_pil ? SC_PILOT : SC_DATA);
    assign cls       = is_ref ? (gerade ? C_PILOT : C_NULL) :
                       is_dat ? (!belegt ? C_NULL : (is_pil ? C_PILOT : C_DATA)) : C_NULL;
    assign pilot_idx = (is_ref && gerade) ? j_ref : ((is_dat && is_pil) ? {3'd0, pidx} : 5'd0);
    assign ndata     = is_dat ? 6'd40 : 6'd0;
    assign is_ng     = is_ref || is_dat;

    wire unused_ok = &{1'b0, ent[7:0]};
endmodule

`default_nettype wire
