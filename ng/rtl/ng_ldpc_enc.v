// ng_ldpc_enc.v - LDPC-Kodierer (5G NR, BG1/BG2) mit Ratenanpassung und Bitverschachteler fuer HNAP-NG
//
// Funktion (bitgleich mit ng/sim/harq.py HARQLDPC.kodiere + sende_rv bzw. ng/sim/ldpc_fest.py Kode.kodiere +
// sende_f, mit Ncb = min(Nmutter, NCB_MAX = 8192) wie ldpc_fest.FEST):
//   Auftrag (Stufe 0...14, Redundanzversion rv 0...3) und k/8 Nutzlastbytes (aufsteigend, Bit 7 zuerst; die
//   Pruefsumme haengt ein anderes Modul vorher an) -> E Sendebits in Sendereihenfolge f:
//   1. Kodewort x ueber die Spalten 0 ... Kbf + rl des Basisgraphen (Informationsteil k Bits, Fuellbits k ... K-1 = 0,
//      Kernparitaet p0...p3, Erweiterungsparitaet bis zur Spalte der letzten Ringposition; rl aus der Stufentabelle).
//   2. Ratenanpassung TS 38.212 §5.4.2.1: Strombit e[n] = x[d(G) + 2*Zc], G = (g0(rv) + n) mod R, d(G) = G fuer
//      G < Fa, sonst G + nF (k0, Fuellbits ueberspringen, Umlauf; Felder der Stufentabelle, ng_ldpc_rom.v).
//   3. Bitverschachteler §5.4.2.2: f[i + j*Qm] = e[i*E/Qm + j].
//   Umlauf (E > R) und E/Qm > R kommen in der Stufentabelle nicht vor (dort E <= R); beides ist mit einem
//   Pruefplatz geprueft (ng/rtl/gen/ldpc_rom.py --umlauf: k 208, E 4160, QPSK; Pruefstand K9).
//
// Schnittstellen (Valid/Ready wie fpga/rtl: Uebernahme bei valid & ready an der Taktflanke):
//   Auftrag   job_valid/job_ready, job_stufe[3:0], job_rv[1:0]. job_ready = 1 nur im Ruhezustand (busy = 0).
//             Ein Stufenplatz mit Zc = 0 (Platz 15) ist unbelegt: der Auftrag wird angenommen, job_err ist einen
//             Takt 1, es werden keine Bytes gelesen und keine Bits ausgegeben.
//   Bytes     in_valid/in_ready/in_data[7:0]: genau k/8 Bytes je Auftrag, Byte j Bit 7 = Nutzbit 8j. in_ready kommt
//             erst nach dem Lesen der Stufentabelle (ab dem 31. Takt nach der Annahmeflanke); Bytes des naechsten
//             Auftrags duerfen schon anliegen, sie werden erst nach dessen Annahme gelesen.
//   Bits      out_valid/out_ready/out_bit/out_last: E Bits in Sendereihenfolge, out_last beim letzten. out_valid
//             bleibt bis zur Uebernahme stehen, Daten aendern sich dabei nicht.
//   ROM       Port a von ng_ldpc_rom (rom_t* Tabellen-ROM, rom_k* Kanten-ROM): rom_xen im Takt T -> rom_xdata ab
//             T + 2 gueltig und gehalten bis zur naechsten Leseanforderung (Latenz 2 fest eingerechnet).
//   busy      1 von der Annahme bis zur Uebernahme des letzten Bits.
//
// Aufbau (ng/fpga/ldpc_architektur.md §3, §4; Rechenweg Schritt fuer Schritt nachgebildet in
// ng/rtl/gen/ldpc_rom.py kodiere_wie_rtl):
//   Kodebit-Speicher 2048 x 8 (1 RAMB18, einfacher Zweiport, Ausgangsregister): Wort w haelt die Kodebits
//   w*W ... w*W + W - 1 (Bit b = Kodebit w*W + b), W = 2^lw = groesste Zweierpotenz <= 8, die Zc teilt (Zc 26 -> 2,
//   36 und 44 -> 4, sonst 8). Spalte c liegt lueckenlos ab Wort c*Zw, Zw = Zc/W; Spaltenanfaenge c*Zw in einer
//   kleinen Tabelle (verteilter Speicher, beim Auftrag in Nsp Takten aufgebaut, kein Multiplizierer).
//   Rotiertes Lesen rot(x_c, s)[i] = x_c[(i + s) mod Zc] mit W Bits je Takt: Worte q0 = s/W, q0+1, ... (mod Zw) der
//   Spalte, je Takt eines, Trichterschieber {Wort q+1, Wort q} >> (s mod W). Weil W die Hubgroesse teilt, liegt der
//   Spaltenumlauf auf einer Wortgrenze: keine doppelte Ablage der Spalten noetig (Abweichung von §4, dort W = 8 mit
//   doppelt abgelegten Spalten; die drei Stufen mit Zc 26/36/44 laufen dafuer mit 2 bzw. 4 Bit je Takt).
//   Akkumulator Zw x W (verteilter Speicher, 64 x 8): je Kante acc[m] ^= Stueck m, erste Kante ueberschreibt.
//   Ablauf je Auftrag:
//     Phase A   Informationskanten (c < Kbf) der Kernzeilen 0...3 in acc -> l0^l1^l2^l3 nach Spalte Kbf.
//     Phase A2  acc = rot(Spalte Kbf, a') -> Spalte Kbf = p0 (Kern ueber die Summe der vier Kernzeilen, §4).
//     Phase CD  Zeilen 0 ... rl ausser 3: acc = Summe aller Kanten der Zeile ausser der letzten -> Spalte der
//               letzten Kante (Zeilen 0...2 ergeben p1...p3 durch Einsetzen, Zeilen >= 4 die Erweiterungsparitaet;
//               die Struktur prueft ldpc_rom.py). Die Kanten liest der Kodierer der Reihe nach aus dem Kanten-ROM ab
//               dem Zeiger der Zeile 0 (L = Zeilenende), mit einer Kante Vorauslesen.
//     Ausgabe   je Bit Ringindex G (zwei Zaehler: G_j = (g0 + j) mod R, je i weiter um C' mod R), Ringposition,
//               Kodebit, Wort und Bit; Stufen mit gemeinsamem Halt (out_ready) bis in das Ausgangsregister des
//               Blockspeichers, 1 Bit je Takt.
//
// Zeitverhalten (Takte von der Annahme des Auftrags bis zur Uebernahme des letzten Bits, beide mitgezaehlt, Ein- und
// Ausgabe ohne Luecken; im Pruefstand fuer alle 15 Stufen taktgenau bestaetigt):
//   T = 45 + k/W + nF/W + E + n_r*(Zw + 2) + 2*n_u + n_s*(Zw + 5) + 2*Zw
//   n_r = gerechnete Kanten (Phase A: Informationskanten der Zeilen 0...3; Phase CD: alle ausser der letzten in den
//   Zeilen 0 ... rl ohne 3), n_u = uebersprungene Kanten (Kernkanten in A, Zeile 3 in CD, Zeilenenden ohne
//   Schreiben), n_s = rl + 1 geschriebene Spalten (A und CD; A2 steckt in 2*Zw). Die Zeit haengt nicht von rv und
//   Nutzlast ab (der Kodierer rechnet immer bis zum Ringende). Groesster Wert Stufe 14: 11 413 Takte, Grenze
//   53 125 (2 Symbole, ldpc_architektur.md §4); Tabelle je Stufe in ng/tb/ldpc_enc/ergebnis.txt.
//   Luecken am Eingang oder out_ready = 0 verlaengern T um die Wartetakte; der naechste Auftrag wird im Takt nach
//   der Uebernahme des letzten Bits angenommen.
//
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context samt ng_ldpc_rom, nach Verdrahtung bei 10 ns;
// ng/tb/ldpc_enc/ergebnis.txt, Abschnitt Synthese): ng_ldpc_enc 567 LUT (davon 30 als verteilter Speicher fuer
// Spaltentabelle 128 x 11 und Akkumulator 64 x 8, 7 Schieberegister), 474 FF, 1 RAMB18 (Kodebit-Speicher,
// Ausgangsregister an), 0 DSP, 0 Latches; WNS +2,876 ns (schlechtester Weg 2 Logikstufen, state -> Freigabe von g0).
// Der Papierentwurf schaetzte ~400 LUT / ~300 FF (ldpc_architektur.md §4). Die Mehrbelegung ist nicht nach Ursachen
// aufgeschluesselt; vermutet (nicht gemessen): Tabellenfelder als Register (~140 FF), Ringindex-Rechnung (mehrere
// 14-bit-Addierer und Vergleicher) und die Multiplexer fuer die variable Wortbreite W.
//
// Lint: verilator --lint-only -Wall ohne Warnung, ohne lint_off. Ungenutzte ROM-Bits (rom_tdata[17:14],
// rom_kdata[17]) laufen in das Netz unused_rom (Namenskonvention von Verilator fuer absichtlich ungenutzte Signale).
`timescale 1ns/1ps
`default_nettype none

module ng_ldpc_enc (
    input  wire        clk,
    input  wire        rst,
    // Auftrag
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_stufe,
    input  wire [1:0]  job_rv,
    output reg         job_err,
    // Nutzlastbytes
    input  wire        in_valid,
    output wire        in_ready,
    input  wire [7:0]  in_data,
    // Sendebits
    output reg         out_valid,
    output reg         out_bit,
    output reg         out_last,
    input  wire        out_ready,
    output wire        busy,
    // ng_ldpc_rom Port a
    output wire        rom_ten,
    output wire [9:0]  rom_taddr,
    input  wire [17:0] rom_tdata,
    output reg         rom_ken,
    output reg  [11:0] rom_kaddr,
    input  wire [17:0] rom_kdata
);
    localparam [3:0] S_IDLE   = 4'd0,
                     S_TAB    = 4'd1,       // Stufenplatz lesen (24 Worte)
                     S_PTR    = 4'd2,       // Zeiger der Zeile 0 lesen
                     S_PREP   = 4'd3,       // abgeleitete Groessen, Spaltentabelle starten
                     S_IN     = 4'd4,       // Nutzlastbytes -> Kodebit-Speicher
                     S_FILL   = 4'd5,       // Fuellbits (0)
                     S_EST    = 4'd6,       // Kodierer starten (wartet auf die Spaltentabelle)
                     S_EWAIT  = 4'd7,       // Kante wird gelesen
                     S_ESEL   = 4'd8,       // Kante auswerten
                     S_ERUN   = 4'd9,       // Kante rechnen: Zw + 1 Leseanforderungen
                     S_EDRAIN = 4'd10,      // Fliessband leerlaufen lassen
                     S_EWR    = 4'd11,      // acc -> Spalte schreiben
                     S_EA2    = 4'd12,      // Phase A2 vorbereiten
                     S_OINIT  = 4'd13,      // Ausgabe vorbereiten
                     S_OUT    = 4'd14;      // Ausgabe
    localparam [1:0] PH_A  = 2'd0,
                     PH_A2 = 2'd1,
                     PH_CD = 2'd2;
    localparam [4:0] TAB_LETZT = 5'd25;     // 24 Worte, Latenz 2: Daten des letzten Worts im Takt 25

    // ---------------------------------------------------------------- Hilfsfunktionen (lw = log2 W)
    function [7:0] maske;                   // Wortinhalt: untere W Bits
        input [1:0] f_lw;
        begin
            case (f_lw)
                2'd3:    maske = 8'hff;
                2'd2:    maske = 8'h0f;
                2'd1:    maske = 8'h03;
                default: maske = 8'h01;
            endcase
        end
    endfunction

    function [7:0] spiegel;                 // Bit b = Eingangsbit 7 - b (Bit 7 des Bytes ist das erste Kodebit)
        input [7:0] f_b;
        begin
            spiegel = {f_b[0], f_b[1], f_b[2], f_b[3], f_b[4], f_b[5], f_b[6], f_b[7]};
        end
    endfunction

    function [7:0] wort_aus;                // Wort f_q (W Bits) eines gespiegelten Bytes
        input [7:0] f_b;
        input [2:0] f_q;
        input [1:0] f_lw;
        begin
            case (f_lw)
                2'd3:    wort_aus = f_b;
                2'd2:    wort_aus = f_q[0] ? {4'd0, f_b[7:4]} : {4'd0, f_b[3:0]};
                2'd1: begin
                    case (f_q[1:0])
                        2'd0:    wort_aus = {6'd0, f_b[1:0]};
                        2'd1:    wort_aus = {6'd0, f_b[3:2]};
                        2'd2:    wort_aus = {6'd0, f_b[5:4]};
                        default: wort_aus = {6'd0, f_b[7:6]};
                    endcase
                end
                default: wort_aus = {7'd0, f_b[f_q]};
            endcase
        end
    endfunction

    function [2:0] je_byte_m1;              // Worte je Byte - 1
        input [1:0] f_lw;
        begin
            case (f_lw)
                2'd3:    je_byte_m1 = 3'd0;
                2'd2:    je_byte_m1 = 3'd1;
                2'd1:    je_byte_m1 = 3'd3;
                default: je_byte_m1 = 3'd7;
            endcase
        end
    endfunction

    function [11:0] fuell_worte;            // nF / W
        input [11:0] f_nf;
        input [1:0]  f_lw;
        begin
            case (f_lw)
                2'd3:    fuell_worte = {3'd0, f_nf[11:3]};
                2'd2:    fuell_worte = {2'd0, f_nf[11:2]};
                2'd1:    fuell_worte = {1'b0, f_nf[11:1]};
                default: fuell_worte = f_nf;
            endcase
        end
    endfunction

    function [5:0] zw_aus;                  // Zw = Zc / W
        input [8:0] f_zc;
        input [1:0] f_lw;
        begin
            case (f_lw)
                2'd3:    zw_aus = f_zc[8:3];
                2'd2:    zw_aus = f_zc[7:2];
                2'd1:    zw_aus = f_zc[6:1];
                default: zw_aus = f_zc[5:0];
            endcase
        end
    endfunction

    function [8:0] teile;                   // Verschiebung s -> {Wort q0 = s/W (6 bit), Bit o = s mod W (3 bit)}
        input [8:0] f_s;
        input [1:0] f_lw;
        begin
            case (f_lw)
                2'd3:    teile = {f_s[8:3], f_s[2:0]};
                2'd2:    teile = {f_s[7:2], 1'b0, f_s[1:0]};
                2'd1:    teile = {f_s[6:1], 2'b00, f_s[0]};
                default: teile = {f_s[5:0], 3'b000};
            endcase
        end
    endfunction

    function [13:0] wortbit;                // Kodebit c -> {Wortadresse (11 bit), Bit im Wort (3 bit)}
        input [13:0] f_c;
        input [1:0]  f_lw;
        begin
            case (f_lw)
                2'd3:    wortbit = {f_c[13:3], f_c[2:0]};
                2'd2:    wortbit = {f_c[12:2], 1'b0, f_c[1:0]};
                2'd1:    wortbit = {f_c[11:1], 2'b00, f_c[0]};
                default: wortbit = {f_c[10:0], 3'b000};
            endcase
        end
    endfunction

    function [7:0] fenster;                 // 8 Bits ab Bit f_o (Trichterschieber)
        input [14:0] f_v;
        input [2:0]  f_o;
        begin
            case (f_o)
                3'd0:    fenster = f_v[7:0];
                3'd1:    fenster = f_v[8:1];
                3'd2:    fenster = f_v[9:2];
                3'd3:    fenster = f_v[10:3];
                3'd4:    fenster = f_v[11:4];
                3'd5:    fenster = f_v[12:5];
                3'd6:    fenster = f_v[13:6];
                default: fenster = f_v[14:7];
            endcase
        end
    endfunction

    // ---------------------------------------------------------------- Zustand, Felder der Stufentabelle
    reg [3:0]  state;
    reg [3:0]  stufe;
    reg [1:0]  rv;
    reg [4:0]  ti;
    reg [1:0]  pi;

    reg [1:0]  bg;                          // 1 / 2
    reg [8:0]  zc;
    reg [3:0]  qm;
    reg [8:0]  nbytes;                      // k/8
    reg [12:0] elen;                        // E
    reg [13:0] cr;                          // C' = (E/Qm) mod R
    reg [11:0] nf;                          // Fuellbits
    reg [13:0] fa;                          // erste Fuellposition
    reg [13:0] rlen;                        // R
    reg [13:0] g0;                          // g0(rv)
    reg [9:0]  zbase;                       // Zeigerbasis
    reg [5:0]  rl;                          // letzte gerechnete Zeile
    reg [8:0]  ash;                         // a'
    reg [11:0] ptr0;                        // KROM-Adresse der Zeile 0

    reg [1:0]  lw;                          // log2 W
    reg [5:0]  zw;                          // Zw
    reg [4:0]  kbf;
    reg [6:0]  nsp;
    reg [9:0]  zc2;                         // 2 * Zc

    // Eingabe
    reg [8:0]  bcnt;
    reg [2:0]  sub;
    reg [7:0]  shreg;                       // gespiegeltes Byte
    reg [2:0]  sq;                          // naechstes Wort des Bytes
    reg [10:0] wcnt;
    reg [11:0] fcnt;

    // Spaltentabelle
    reg        ct_lauf;
    reg [6:0]  ct_c;
    reg [10:0] ct_b;

    // Kodierer
    reg [1:0]  ph;
    reg [5:0]  row;
    reg [11:0] ea;                          // KROM-Adresse der zuletzt angeforderten Kante
    reg        erste;                       // naechste Kante ueberschreibt acc
    reg [10:0] rbase;                       // Spaltenanfang der laufenden Kante
    reg [10:0] ra;                          // Leseadresse
    reg [5:0]  rq;                          // Wort in der Spalte
    reg [5:0]  rn;                          // Leseanforderung 0 ... Zw
    reg [2:0]  ro;                          // Bitversatz s mod W
    reg [10:0] dbase;                       // Spaltenanfang des Ziels
    reg [10:0] wa;
    reg [5:0]  wm;
    reg [1:0]  dcnt;

    // Kodebit-Speicher
    reg        cm_we;
    reg [10:0] cm_wa;
    reg [7:0]  cm_wd;

    // ---------------------------------------------------------------- Schnittstellen
    wire in_rdy = (state == S_IN) && (sub == 3'd0) && (bcnt != 9'd0);
    assign in_ready  = in_rdy;
    assign job_ready = (state == S_IDLE);
    assign busy      = (state != S_IDLE);

    wire       unused_rom = ^{rom_tdata[17:14], rom_kdata[17]};

    // Tabellen-ROM
    wire [8:0] tab_basis = {1'b0, stufe, 4'b0000} + {2'b00, stufe, 3'b000};     // 24 * Stufe
    wire [4:0] tidx      = ti - 5'd2;
    assign rom_ten   = ((state == S_TAB) && (ti < 5'd24)) || ((state == S_PTR) && (pi == 2'd0));
    assign rom_taddr = (state == S_PTR) ? zbase : ({1'b0, tab_basis} + {5'd0, ti});

    wire [1:0] lw_w = zc[0] ? 2'd0 : (zc[1] ? 2'd1 : (zc[2] ? 2'd2 : 2'd3));

    // Kante aus dem Kanten-ROM
    wire [6:0] kcol  = rom_kdata[15:9];
    wire [8:0] ksh   = rom_kdata[8:0];
    wire       klast = rom_kdata[16];
    // rechnen: Phase A nur Informationskanten der Kernzeilen, Phase CD alle ausser der letzten (Zeile 3 nicht)
    wire       e_proc   = !klast && ((ph == PH_A) ? (kcol < {2'b00, kbf}) : (row != 6'd3));
    // Zeilenende mit Schreiben: Phase A nach Zeile 3 (Ziel Kbf), Phase CD jede Zeile ausser 3 (Ziel = letzte Kante)
    wire       e_ende   = klast && ((ph == PH_A) ? (row == 6'd3) : (row != 6'd3));
    wire       e_fertig = klast && (ph == PH_CD) && (row == 6'd3) && (rl == 6'd3);
    wire [8:0] k_teil   = teile(ksh, lw);
    wire [8:0] a_teil   = teile(ash, lw);

    // Spaltentabelle (verteilter Speicher, ein Port)
    (* ram_style = "distributed" *)
    reg [10:0] coltab [0:127];
    wire [6:0]  ct_ra = ((state == S_EA2) || ((ph == PH_A) && klast)) ? {2'b00, kbf} : kcol;
    wire [6:0]  ct_a  = ct_lauf ? ct_c : ct_ra;
    wire [10:0] ct_q  = coltab[ct_a];
    always @(posedge clk) begin
        if (ct_lauf)
            coltab[ct_a] <= ct_b;
    end

    // ---------------------------------------------------------------- Kanten-ROM lesen
    always @(*) begin
        rom_ken   = 1'b0;
        rom_kaddr = ea + 12'd1;
        case (state)
            S_EST: begin
                if (!ct_lauf) begin
                    rom_ken   = 1'b1;
                    rom_kaddr = ptr0;
                end
            end
            S_ESEL:
                rom_ken = !e_ende && !e_fertig;
            S_EWR: begin
                if (wm == zw - 6'd1) begin
                    if (ph == PH_A2) begin
                        rom_ken   = 1'b1;
                        rom_kaddr = ptr0;
                    end else if ((ph == PH_CD) && (row != rl)) begin
                        rom_ken   = 1'b1;
                    end
                end
            end
            default: ;
        endcase
    end

    // ---------------------------------------------------------------- Kodebit-Speicher (Blockspeicher)
    (* ram_style = "block" *)
    reg [7:0] cmem [0:2047];
    reg [7:0] cm_q1;
    reg [7:0] cm_q;                         // Ausgangsregister
    wire      adv = !out_valid || out_ready;
    reg [13:0] c2;
    wire [13:0] o_wb   = wortbit(c2, lw);
    wire        cm_re  = (state == S_ERUN) || ((state == S_OUT) && adv);
    wire        cm_rce = (state != S_OUT) || adv;
    wire [10:0] cm_ra  = (state == S_OUT) ? o_wb[13:3] : ra;

    always @(posedge clk) begin
        if (cm_we)
            cmem[cm_wa] <= cm_wd;
    end

    always @(posedge clk) begin
        if (cm_re)
            cm_q1 <= cmem[cm_ra];
        if (cm_rce)
            cm_q <= cm_q1;
    end

    // ---------------------------------------------------------------- Akkumulator-Fliessband
    // Takt n: Leseanforderung n (0 ... Zw) | n+1: a1 | n+2: a2, Wort n im Ausgangsregister, Trichter mit Wort n-1
    // -> stueck | n+3: a3, acc[n-1] schreiben
    reg        a1_rd, a1_use, a1_f;
    reg [5:0]  a1_m;
    reg [2:0]  a1_o;
    reg        a2_rd, a2_use, a2_f;
    reg [5:0]  a2_m;
    reg [2:0]  a2_o;
    reg        a3_use, a3_f;
    reg [5:0]  a3_m;
    reg [7:0]  vorher;
    reg [7:0]  stueck;

    (* ram_style = "distributed" *)
    reg [7:0] acc [0:63];
    wire [5:0] acc_a = (state == S_EWR) ? wm : a3_m;
    wire [7:0] acc_q = acc[acc_a];
    // Trichterschieber: {Wort q+1, Wort q} mit je W Bits, davon W Bits ab Bit o (o + 7 <= 14)
    wire [14:0] tr_v = (lw == 2'd3) ? {cm_q[6:0], vorher} :
                       (lw == 2'd2) ? {7'd0, cm_q[3:0], vorher[3:0]} :
                       (lw == 2'd1) ? {11'd0, cm_q[1:0], vorher[1:0]} : {13'd0, cm_q[0], vorher[0]};

    always @(posedge clk) begin
        if (rst) begin
            a1_rd  <= 1'b0;
            a1_use <= 1'b0;
            a2_rd  <= 1'b0;
            a2_use <= 1'b0;
            a3_use <= 1'b0;
        end else begin
            a1_rd  <= (state == S_ERUN);
            a1_use <= (state == S_ERUN) && (rn != 6'd0);
            a2_rd  <= a1_rd;
            a2_use <= a1_use;
            a3_use <= a2_use;
        end
        a1_m <= rn - 6'd1;
        a1_o <= ro;
        a1_f <= erste;
        a2_m <= a1_m;
        a2_o <= a1_o;
        a2_f <= a1_f;
        a3_m <= a2_m;
        a3_f <= a2_f;
        if (a2_rd)
            vorher <= cm_q;
        stueck <= fenster(tr_v, a2_o) & maske(lw);
    end

    always @(posedge clk) begin
        if (a3_use)
            acc[acc_a] <= a3_f ? stueck : (acc_q ^ stueck);
    end

    // ---------------------------------------------------------------- Ablaufsteuerung
    always @(posedge clk) begin
        job_err <= 1'b0;
        cm_we   <= 1'b0;
        if (rst) begin
            state   <= S_IDLE;
            ct_lauf <= 1'b0;
            ph      <= PH_A;
            row     <= 6'd0;
            erste   <= 1'b0;
            ea      <= 12'd0;
        end else begin
            case (state)
                S_IDLE: begin
                    if (job_valid) begin
                        stufe <= job_stufe;
                        rv    <= job_rv;
                        ti    <= 5'd0;
                        state <= S_TAB;
                    end
                end

                S_TAB: begin
                    ti <= ti + 5'd1;
                    if (ti >= 5'd2) begin
                        case (tidx)
                            5'd0:  bg     <= rom_tdata[1:0];
                            5'd1:  zc     <= rom_tdata[8:0];
                            5'd2:  qm     <= rom_tdata[3:0];
                            5'd4:  nbytes <= rom_tdata[8:0];
                            5'd5:  elen   <= rom_tdata[12:0];
                            5'd6:  cr     <= rom_tdata[13:0];
                            5'd8:  nf     <= rom_tdata[11:0];
                            5'd9:  fa     <= rom_tdata[13:0];
                            5'd11: rlen   <= rom_tdata[13:0];
                            5'd16, 5'd17, 5'd18, 5'd19: begin
                                if (tidx[1:0] == rv)
                                    g0 <= rom_tdata[13:0];
                            end
                            5'd20: zbase  <= rom_tdata[9:0];
                            5'd21: rl     <= rom_tdata[5:0];
                            5'd22: ash    <= rom_tdata[8:0];
                            default: ;
                        endcase
                    end
                    if (ti == TAB_LETZT) begin
                        pi    <= 2'd0;
                        state <= S_PTR;
                    end
                end

                S_PTR: begin
                    pi <= pi + 2'd1;
                    if (pi == 2'd2) begin
                        ptr0  <= rom_tdata[11:0];
                        state <= S_PREP;
                    end
                end

                S_PREP: begin
                    if (zc == 9'd0) begin
                        job_err <= 1'b1;
                        state   <= S_IDLE;
                    end else begin
                        lw      <= lw_w;
                        zw      <= zw_aus(zc, lw_w);
                        kbf     <= (bg == 2'd1) ? 5'd22 : 5'd10;
                        nsp     <= (bg == 2'd1) ? 7'd68 : 7'd52;
                        zc2     <= {zc, 1'b0};
                        bcnt    <= nbytes;
                        sub     <= 3'd0;
                        wcnt    <= 11'd0;
                        ct_lauf <= 1'b1;
                        ct_c    <= 7'd0;
                        ct_b    <= 11'd0;
                        state   <= S_IN;
                    end
                end

                S_IN: begin
                    if (in_valid && in_rdy) begin
                        cm_we <= 1'b1;
                        cm_wa <= wcnt;
                        cm_wd <= wort_aus(spiegel(in_data), 3'd0, lw);
                        shreg <= spiegel(in_data);
                        sq    <= 3'd1;
                        sub   <= je_byte_m1(lw);
                        bcnt  <= bcnt - 9'd1;
                        wcnt  <= wcnt + 11'd1;
                    end else if (sub != 3'd0) begin
                        cm_we <= 1'b1;
                        cm_wa <= wcnt;
                        cm_wd <= wort_aus(shreg, sq, lw);
                        sq    <= sq + 3'd1;
                        sub   <= sub - 3'd1;
                        wcnt  <= wcnt + 11'd1;
                    end else if (bcnt == 9'd0) begin
                        fcnt  <= fuell_worte(nf, lw);
                        state <= S_FILL;
                    end
                end

                S_FILL: begin
                    if (fcnt == 12'd0) begin
                        state <= S_EST;
                    end else begin
                        cm_we <= 1'b1;
                        cm_wa <= wcnt;
                        cm_wd <= 8'd0;
                        wcnt  <= wcnt + 11'd1;
                        fcnt  <= fcnt - 12'd1;
                    end
                end

                S_EST: begin
                    if (!ct_lauf) begin
                        ph    <= PH_A;
                        row   <= 6'd0;
                        erste <= 1'b1;
                        state <= S_EWAIT;
                    end
                end

                S_EWAIT:
                    state <= S_ESEL;

                S_ESEL: begin
                    if (e_proc) begin
                        rbase <= ct_q;
                        ra    <= ct_q + {5'd0, k_teil[8:3]};
                        rq    <= k_teil[8:3];
                        ro    <= k_teil[2:0];
                        rn    <= 6'd0;
                        state <= S_ERUN;
                    end else if (e_ende) begin
                        dbase <= ct_q;
                        dcnt  <= 2'd0;
                        state <= S_EDRAIN;
                    end else if (e_fertig) begin
                        state <= S_OINIT;
                    end else begin
                        if (klast)
                            row <= row + 6'd1;
                        state <= S_EWAIT;
                    end
                end

                S_ERUN: begin
                    rn <= rn + 6'd1;
                    if (rq == zw - 6'd1) begin
                        rq <= 6'd0;
                        ra <= rbase;
                    end else begin
                        rq <= rq + 6'd1;
                        ra <= ra + 11'd1;
                    end
                    if (rn == zw) begin
                        erste <= 1'b0;
                        if (ph == PH_A2) begin
                            dcnt  <= 2'd0;
                            state <= S_EDRAIN;
                        end else begin
                            state <= S_ESEL;
                        end
                    end
                end

                S_EDRAIN: begin
                    dcnt <= dcnt + 2'd1;
                    if (dcnt == 2'd2) begin
                        wa    <= dbase;
                        wm    <= 6'd0;
                        state <= S_EWR;
                    end
                end

                S_EWR: begin
                    cm_we <= 1'b1;
                    cm_wa <= wa;
                    cm_wd <= acc_q;
                    wa    <= wa + 11'd1;
                    wm    <= wm + 6'd1;
                    if (wm == zw - 6'd1) begin
                        case (ph)
                            PH_A: begin
                                ph    <= PH_A2;
                                state <= S_EA2;
                            end
                            PH_A2: begin
                                ph    <= PH_CD;
                                row   <= 6'd0;
                                erste <= 1'b1;
                                state <= S_EWAIT;
                            end
                            default: begin
                                if (row == rl) begin
                                    state <= S_OINIT;
                                end else begin
                                    row   <= row + 6'd1;
                                    erste <= 1'b1;
                                    state <= S_EWAIT;
                                end
                            end
                        endcase
                    end
                end

                S_EA2: begin
                    rbase <= ct_q;
                    ra    <= ct_q + {5'd0, a_teil[8:3]};
                    rq    <= a_teil[8:3];
                    ro    <= a_teil[2:0];
                    rn    <= 6'd0;
                    dbase <= ct_q;
                    erste <= 1'b1;
                    state <= S_ERUN;
                end

                S_OINIT:
                    state <= S_OUT;

                S_OUT: begin
                    if (out_valid && out_ready && out_last)
                        state <= S_IDLE;
                end

                default:
                    state <= S_IDLE;
            endcase

            // Spaltentabelle: coltab[c] = c * Zw fuer c = 0 ... Nsp - 1 (laeuft neben der Eingabe)
            if (ct_lauf) begin
                ct_c <= ct_c + 7'd1;
                ct_b <= ct_b + {5'd0, zw};
                if (ct_c == nsp - 7'd1)
                    ct_lauf <= 1'b0;
            end

            if (rom_ken)
                ea <= rom_kaddr;
        end
    end

    // ---------------------------------------------------------------- Ausgabe: Ringindex -> Kodebit -> Bit
    // Stufen mit gemeinsamem Halt (adv): G | d1 = Ringposition | c2 = Kodebit | Blockspeicher (cm_q1, b3)
    // | Ausgangsregister (cm_q, b4) | out_bit
    reg [13:0] og;                          // G
    reg [13:0] ogj;                         // G_j
    reg [2:0]  oi;                          // i (0 ... Qm-1)
    reg [12:0] ot;                          // ausgegebene Anforderungen
    reg        oiss;
    reg        v1, l1, v2, l2, v3, l3, v4, l4;
    reg [13:0] d1;
    reg [2:0]  b3, b4;

    wire [14:0] og_s     = {1'b0, og} + {1'b0, cr};
    wire [14:0] og_t     = og_s - {1'b0, rlen};
    wire [13:0] og_n     = og_t[14] ? og_s[13:0] : og_t[13:0];       // (G + C') mod R
    wire [13:0] ogj_1    = ogj + 14'd1;
    wire [13:0] ogj_n    = (ogj_1 == rlen) ? 14'd0 : ogj_1;           // (G_j + 1) mod R
    wire        oi_wrap  = ({1'b0, oi} == (qm - 4'd1));
    wire        ot_letzt = (ot == (elen - 13'd1));

    always @(posedge clk) begin
        if (rst) begin
            oiss      <= 1'b0;
            v1        <= 1'b0;
            v2        <= 1'b0;
            v3        <= 1'b0;
            v4        <= 1'b0;
            l1        <= 1'b0;
            l2        <= 1'b0;
            l3        <= 1'b0;
            l4        <= 1'b0;
            out_valid <= 1'b0;
            out_last  <= 1'b0;
            out_bit   <= 1'b0;
        end else if (state == S_OINIT) begin
            og   <= g0;
            ogj  <= g0;
            oi   <= 3'd0;
            ot   <= 13'd0;
            oiss <= (elen != 13'd0);
        end else if ((state == S_OUT) && adv) begin
            v1 <= oiss;
            l1 <= oiss && ot_letzt;
            d1 <= (og < fa) ? og : (og + {2'b00, nf});
            if (oiss) begin
                ot <= ot + 13'd1;
                if (ot_letzt)
                    oiss <= 1'b0;
                if (oi_wrap) begin
                    oi  <= 3'd0;
                    ogj <= ogj_n;
                    og  <= ogj_n;
                end else begin
                    oi  <= oi + 3'd1;
                    og  <= og_n;
                end
            end
            v2        <= v1;
            l2        <= l1;
            c2        <= d1 + {4'd0, zc2};
            v3        <= v2;
            l3        <= l2;
            b3        <= o_wb[2:0];
            v4        <= v3;
            l4        <= l3;
            b4        <= b3;
            out_valid <= v4;
            out_last  <= l4;
            out_bit   <= cm_q[b4];
        end
    end
endmodule

`default_nettype wire
