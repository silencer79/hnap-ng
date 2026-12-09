// hnap_demap_soft.v - Soft-Demapper QPSK / 16-QAM / 64-QAM / 256-QAM (AP-18)
//
// ARCH §6.6 (hnap_demap_soft), §6.1, §11 Nr. 9; normativ: model/hnap_fxp/demap.py und
// rx_backend.demap_channel() (AP-M2, docs/abweichungen/apm2.md §1, §3). Bitgenau zum Model.
// Referenz: L/src/modem/src/modem_qpsk.c:77-108, modem_common.c:440-515, modem_qam.c:122-144,
// H/phy/phy_common.c:166-190.
//
// Eingang: entzerrte Zelle (I, Q), je Komponente s16.13. Ausgang: bps Softbits u8 je Zelle
// (0 = sicher 0, 255 = sicher 1), das erste gehoert zum MSB des Symbolindex; Softbit p wird
// sequenziell an Adresse p geschrieben (hnap_softbuf).
//
// Auftrag (job_start bei busy = 0; bei busy = 1 ignoriert):
//   job_mod   [1:0]   0 = QPSK (bps 2), 1 = 16-QAM (4), 2 = 64-QAM (6), 3 = 256-QAM (8)
//   job_nsoft [12:0]  Softbuf-Laenge 1..4096 (Datenslot 8*enc, DLCTRL 128, sonst 64); 0 und Werte
//                     ueber 4096 sind unzulaessig (nicht geprueft)
//   job_lce           Vergleichsmodus fuer DIESEN Kanal: COMPAT.last_cell_erasure UND Kanal ist
//                     nicht Sync-Info/RACH (die haben in der Referenz keinen Abbruch,
//                     H/phy/phy_ue.c:330-336, H/phy/phy_bs.c:418-424) - bildet der Aufrufer.
// Das Modul nimmt in jedem Fall genau ceil(nsoft/bps) Zellen ab (cell_valid/cell_ready) und
// schreibt genau nsoft Softbits an die Adressen 0..nsoft-1 (aufsteigend, je Adresse einmal).
// Ueberzaehlige Softbits der letzten Zelle entfallen (nur MCS 5: 2 von 6).
//   job_lce = 0: alle Zellen werden demoduliert (Vorgabe der PL, ARCH §11 Nr. 9).
//   job_lce = 1: die Softbits der letzten Zelle werden durch 127 ersetzt. Das ist die Zelle,
//                bei deren Beginn "geschrieben + bps >= nsoft" gilt (H/phy/phy_common.c:184),
//                also die Positionen W..nsoft-1 mit W = bps*ceil((nsoft - bps)/bps)
//                (MCS 0: 1006-1007, MCS 4: 3018-3023, MCS 5: 3012-3015, MCS 6: 4024-4031).
// done: ein Takt lang 1, gleichzeitig mit dem letzten Softbit-Platz der letzten Zelle; kein
// soft_we danach. busy = 1 ab dem Takt nach job_start bis zum Takt vor done; im done-Takt ist
// busy bereits 0 (ein neuer job_start wird dort angenommen).
// hard_valid/hard_sym: hart entschiedenes Symbol jeder abgenommenen Zelle (auch der letzten
// im Vergleichsmodus), fuer TRACE (ARCH §6.7) und die Testbench; QPSK: (I>0?0:1)+(Q>0?0:2).
//
// Rechnung (alle Werte exakte Ganzzahlen wie im Model):
//   QPSK   u = 162560 - 29*n; soft = 0 fuer u <= 0, sonst min(255, floor(u/1280));
//          floor(u/1280) = ((u >> 8) * 1639) >> 13 fuer (u >> 8) < 1275; soft[0] aus Q, soft[1] aus I.
//   QAM    Achsenindex b = Anzahl der Schwellen mit n > TH (f_th), Gray g = b ^ (b >> 1),
//          sym = {g_I, g_Q}. Abstand zum Punkt s (Stufenwerte C = f_lvl, s22.20):
//            d(s) = (I*2^7 - C_I)^2 + (Q*2^7 - C_Q)^2
//                 = (I^2 + Q^2)*2^14 + (C_I^2 + C_Q^2) - (I*C_I + Q*C_Q)*2^8          (u46)
//          dmin0[k] = dmin1[k] = 8 << 40; harter Punkt: Zuweisung; 4 Nachbarn aus
//          rtl/rom/softtab_<M>.hex: Minimum mit striktem "<".
//          soft[k] = clip(trunc0(((dmin0[k] - dmin1[k])*78643 + (127 << S)) >> S)), S = 52 - bps.
//          (dmin0 - dmin1) wird vor der Multiplikation auf +-2^40 begrenzt (dort ist soft
//          bereits 0 bzw. 255); 78643 = 0x13333 = 65536 + 51*257.
//
// Zeit je Zelle (Annahme der Zelle bis zur fruehesten Annahme der naechsten):
//   QPSK 4, 16-QAM 16, 64-QAM 18, 256-QAM 20 Takte (PLAN: <= 24; gemessen in tb/ap18).
// Ressourcen: 2 Multiplizierer 22 x 16 (DSP48E1), Nachbar-ROM 16x16 + 64x24 + 256x32 bit,
// 16 x 46 bit dmin-Register.
`timescale 1ns/1ps
`default_nettype none

module hnap_demap_soft #(
    parameter SOFTTAB16_FILE  = "softtab_16.hex",    // $readmemh, 16 x 16 bit  {n0,n1,n2,n3}
    parameter SOFTTAB64_FILE  = "softtab_64.hex",    // $readmemh, 64 x 24 bit
    parameter SOFTTAB256_FILE = "softtab_256.hex"    // $readmemh, 256 x 32 bit
) (
    input  wire               clk,
    input  wire               rst,
    // Auftrag
    input  wire               job_start,
    input  wire [1:0]         job_mod,
    input  wire [12:0]        job_nsoft,
    input  wire               job_lce,
    output wire               busy,
    output reg                done,
    // entzerrte Zellen (VR)
    input  wire               cell_valid,
    output wire               cell_ready,
    input  wire signed [15:0] cell_i,
    input  wire signed [15:0] cell_q,
    // Softbits (V) -> hnap_softbuf
    output reg                soft_we,
    output reg  [11:0]        soft_addr,
    output reg  [7:0]         soft_data,
    // harte Entscheidung (V), Debug/TRACE
    output reg                hard_valid,
    output wire [7:0]         hard_sym
);
    // ------------------------------------------------------------------ Konstanten
    // erzeugt mit tb/ap18/gen_consts.py verilog (aus model/hnap_fxp/demap.py); geprueft von
    // tb/ap18/tb_ap18_const.v gegen tb/apm2/rom_request/demap_{th,lvl}_<M>.hex
    // Schwelle k der Achse (aufsteigend), s16.13: floor(2*(k - (L/2-1))*alpha*8192); unbenutzt = 0x7fff
    function signed [15:0] f_th;
        input [1:0] mod;
        input [3:0] k;
        begin
            case ({mod, k})
                6'h10: f_th = 16'shebc2;
                6'h11: f_th = 16'sh0000;
                6'h12: f_th = 16'sh143d;
                6'h20: f_th = 16'she25f;
                6'h21: f_th = 16'shec3f;
                6'h22: f_th = 16'shf61f;
                6'h23: f_th = 16'sh0000;
                6'h24: f_th = 16'sh09e0;
                6'h25: f_th = 16'sh13c0;
                6'h26: f_th = 16'sh1da0;
                6'h30: f_th = 16'shdda3;
                6'h31: f_th = 16'she28c;
                6'h32: f_th = 16'she775;
                6'h33: f_th = 16'shec5d;
                6'h34: f_th = 16'shf146;
                6'h35: f_th = 16'shf62e;
                6'h36: f_th = 16'shfb17;
                6'h37: f_th = 16'sh0000;
                6'h38: f_th = 16'sh04e8;
                6'h39: f_th = 16'sh09d1;
                6'h3a: f_th = 16'sh0eb9;
                6'h3b: f_th = 16'sh13a2;
                6'h3c: f_th = 16'sh188a;
                6'h3d: f_th = 16'sh1d73;
                6'h3e: f_th = 16'sh225c;
                default: f_th = 16'sh7fff;
            endcase
        end
    endfunction

    // Stufenwert je Gray-Index g der Achse, s22.20: sign*round(|Stufe|*alpha*2^20)
    function signed [21:0] f_lvl;
        input [1:0] mod;
        input [3:0] g;
        begin
            case ({mod, g})
                6'h10: f_lvl = 22'sh30d231;
                6'h11: f_lvl = 22'sh3af0bb;
                6'h12: f_lvl = 22'sh0f2dcf;
                6'h13: f_lvl = 22'sh050f45;
                6'h20: f_lvl = 22'sh2eb7d0;
                6'h21: f_lvl = 22'sh33a7de;
                6'h22: f_lvl = 22'sh3d87f9;
                6'h23: f_lvl = 22'sh3897ec;
                6'h24: f_lvl = 22'sh114830;
                6'h25: f_lvl = 22'sh0c5822;
                6'h26: f_lvl = 22'sh027807;
                6'h27: f_lvl = 22'sh076814;
                6'h30: f_lvl = 22'sh2d97c4;
                6'h31: f_lvl = 22'sh300c11;
                6'h32: f_lvl = 22'sh34f4a9;
                6'h33: f_lvl = 22'sh32805d;
                6'h34: f_lvl = 22'sh3ec5da;
                6'h35: f_lvl = 22'sh3c518e;
                6'h36: f_lvl = 22'sh3768f5;
                6'h37: f_lvl = 22'sh39dd41;
                6'h38: f_lvl = 22'sh12683c;
                6'h39: f_lvl = 22'sh0ff3ef;
                6'h3a: f_lvl = 22'sh0b0b57;
                6'h3b: f_lvl = 22'sh0d7fa3;
                6'h3c: f_lvl = 22'sh013a26;
                6'h3d: f_lvl = 22'sh03ae72;
                6'h3e: f_lvl = 22'sh08970b;
                6'h3f: f_lvl = 22'sh0622bf;
                default: f_lvl = 22'sh000000;
            endcase
        end
    endfunction

    // Quadrat des Stufenwerts, u41 (Einheit 2^-40): f_lsq = f_lvl^2
    function [40:0] f_lsq;
        input [1:0] mod;
        input [3:0] g;
        begin
            case ({mod, g})
                6'h10: f_lsq = 41'h0e666746d61;
                6'h11: f_lsq = 41'h019999b2899;
                6'h12: f_lsq = 41'h0e666746d61;
                6'h13: f_lsq = 41'h019999b2899;
                6'h20: f_lsq = 41'h12aaabb0900;
                6'h21: f_lsq = 41'h09861876484;
                6'h22: f_lsq = 41'h00618629031;
                6'h23: f_lsq = 41'h036db684190;
                6'h24: f_lsq = 41'h12aaabb0900;
                6'h25: f_lsq = 41'h09861876484;
                6'h26: f_lsq = 41'h00618629031;
                6'h27: f_lsq = 41'h036db684190;
                6'h30: f_lsq = 41'h152d2e0ce10;
                6'h31: f_lsq = 41'h0fe7e719921;
                6'h32: f_lsq = 41'h079f9fa9791;
                6'h33: f_lsq = 41'h0b6363121c9;
                6'h34: f_lsq = 41'h00181813da4;
                6'h35: f_lsq = 41'h00d8d8b2ac4;
                6'h36: f_lsq = 41'h049c9cdfa79;
                6'h37: f_lsq = 41'h025a5ab4a81;
                6'h38: f_lsq = 41'h152d2e0ce10;
                6'h39: f_lsq = 41'h0fe7e719921;
                6'h3a: f_lsq = 41'h079f9fa9791;
                6'h3b: f_lsq = 41'h0b6363121c9;
                6'h3c: f_lsq = 41'h00181813da4;
                6'h3d: f_lsq = 41'h00d8d8b2ac4;
                6'h3e: f_lsq = 41'h049c9cdfa79;
                6'h3f: f_lsq = 41'h025a5ab4a81;
                default: f_lsq = 41'h00000000000;
            endcase
        end
    endfunction

    localparam [45:0] DMIN_START = 46'd8 << 40;          // 8,0 in Einheiten 2^-40
    localparam signed [46:0] DCLAMP = 47'sd1 << 40;      // Begrenzung von dmin0 - dmin1

    localparam [1:0] ST_IDLE = 2'd0,
                     ST_WAIT = 2'd1,     // wartet auf eine Zelle
                     ST_RUN  = 2'd2;     // rechnet eine Zelle

    // ------------------------------------------------------------------ Nachbar-ROM
    reg [15:0] rom16  [0:15];
    reg [23:0] rom64  [0:63];
    reg [31:0] rom256 [0:255];
    initial begin
        $readmemh(SOFTTAB16_FILE,  rom16);
        $readmemh(SOFTTAB64_FILE,  rom64);
        $readmemh(SOFTTAB256_FILE, rom256);
    end

    // ------------------------------------------------------------------ Auftrags- und Ablaufregister
    reg [1:0]         st_r;
    reg [1:0]         mod_r;
    reg [12:0]        nsoft_r;
    reg               lce_r;
    reg [12:0]        prod_r;      // Softbit-Plaetze der bisher abgenommenen Zellen
    reg [12:0]        wa_r;        // naechster Softbit-Platz am Ausgang
    reg               last_r;      // laufende Zelle ist die letzte des Auftrags
    reg [4:0]         t_r;         // Schritt innerhalb der Zelle, 1 = Takt nach der Annahme
    reg signed [15:0] i_r;
    reg signed [15:0] q_r;

    wire       qam   = (mod_r != 2'd0);
    wire [3:0] bps   = {mod_r, 1'b0} + 4'd2;
    wire       run   = (st_r == ST_RUN);
    wire       take  = cell_valid && cell_ready;
    // "geschrieben + bps >= nsoft" beim Beginn der Zelle (H/phy/phy_common.c:184)
    wire [13:0] prod_nx = {1'b0, prod_r} + {10'd0, bps};
    wire        last_nx = (prod_nx >= {1'b0, nsoft_r});

    assign busy       = (st_r != ST_IDLE);
    assign cell_ready = (st_r == ST_WAIT);

    // ------------------------------------------------------------------ harte Entscheidung (Schritt 1)
    // Achsenindex b = Zahl der Schwellen mit n > TH; Gray g = b ^ (b >> 1)
    function [3:0] f_axis;
        input [1:0]         mod;
        input signed [15:0] n;
        integer             k;
        reg [3:0]           b;
        begin
            b = 4'd0;
            for (k = 0; k < 15; k = k + 1)
                if (n > f_th(mod, k[3:0]))
                    b = b + 4'd1;
            f_axis = b ^ {1'b0, b[3:1]};
        end
    endfunction

    wire [3:0] gi_hard = f_axis(mod_r, i_r);
    wire [3:0] gq_hard = f_axis(mod_r, q_r);
    reg  [7:0] sym_hard;
    always @(*) begin
        case (mod_r)
            2'd0:    sym_hard = {6'd0, !(q_r > 16'sd0), !(i_r > 16'sd0)};
            2'd1:    sym_hard = {4'd0, gi_hard[1:0], gq_hard[1:0]};
            2'd2:    sym_hard = {2'd0, gi_hard[2:0], gq_hard[2:0]};
            default: sym_hard = {gi_hard, gq_hard};
        endcase
    end

    reg [7:0] sym_r;               // gueltig ab Schritt 2
    assign hard_sym = sym_r;

    // ------------------------------------------------------------------ QAM: Punktfolge
    // Stufe A (Schritte 2..6): Punkt p = Schritt - 2 (0 = harter Punkt, 1..4 = Nachbarn)
    //       B (3..7): Produkte I*C_I, Q*C_Q und Vorsumme
    //       C (4..8): Abstand d
    //       D (5..9): dmin-Fortschreibung
    reg [15:0] nb16_r;
    reg [23:0] nb64_r;
    reg [31:0] nb256_r;

    reg [7:0] nb_sel;              // Nachbar (Schritt - 3) aus dem ROM-Wort, n0 oben
    always @(*) begin
        case (mod_r)
            2'd1:
                case (t_r[1:0])    // Schritte 3, 4, 5, 6
                    2'd3:    nb_sel = {4'd0, nb16_r[15:12]};
                    2'd0:    nb_sel = {4'd0, nb16_r[11:8]};
                    2'd1:    nb_sel = {4'd0, nb16_r[7:4]};
                    default: nb_sel = {4'd0, nb16_r[3:0]};
                endcase
            2'd2:
                case (t_r[1:0])
                    2'd3:    nb_sel = {2'd0, nb64_r[23:18]};
                    2'd0:    nb_sel = {2'd0, nb64_r[17:12]};
                    2'd1:    nb_sel = {2'd0, nb64_r[11:6]};
                    default: nb_sel = {2'd0, nb64_r[5:0]};
                endcase
            default:
                case (t_r[1:0])
                    2'd3:    nb_sel = nb256_r[31:24];
                    2'd0:    nb_sel = nb256_r[23:16];
                    2'd1:    nb_sel = nb256_r[15:8];
                    default: nb_sel = nb256_r[7:0];
                endcase
        endcase
    end

    wire [7:0] ps = (t_r == 5'd2) ? sym_r : nb_sel;      // Punkt der Stufe A
    reg  [3:0] ps_gi;
    reg  [3:0] ps_gq;
    reg  [7:0] ps_l;               // Symbolindex linksbuendig: Bit k (MSB zuerst) = ps_l[7-k]
    always @(*) begin
        case (mod_r)
            2'd1:    begin ps_gi = {2'd0, ps[3:2]}; ps_gq = {2'd0, ps[1:0]}; ps_l = {ps[3:0], 4'd0}; end
            2'd2:    begin ps_gi = {1'd0, ps[5:3]}; ps_gq = {1'd0, ps[2:0]}; ps_l = {ps[5:0], 2'd0}; end
            default: begin ps_gi = ps[7:4];         ps_gq = ps[3:0];         ps_l = ps;              end
        endcase
    end

    reg signed [21:0] ci_r;        // A: Stufenwerte des Punkts
    reg signed [21:0] cq_r;
    reg [41:0]        csq_r;       // A: C_I^2 + C_Q^2
    reg [7:0]         sa_r;        // A: Punkt linksbuendig
    reg signed [37:0] pi_r;        // Multiplizierer I-Zweig (Schritt 1: I^2, B: I*C_I)
    reg signed [37:0] pq_r;        // Multiplizierer Q-Zweig
    reg [31:0]        rr_r;        // I^2 + Q^2 (Schritt 2)
    reg [45:0]        rc_r;        // B: (I^2 + Q^2)*2^14 + C_I^2 + C_Q^2
    reg [7:0]         sb_r;
    reg [45:0]        d_r;         // C: Abstand
    reg [7:0]         sc_r;
    reg [45:0]        dmin0_r [0:7];
    reg [45:0]        dmin1_r [0:7];

    wire               sq_step = (t_r == 5'd1);
    wire signed [21:0] mul_ai  = sq_step ? {{6{i_r[15]}}, i_r} : ci_r;
    wire signed [21:0] mul_aq  = sq_step ? {{6{q_r[15]}}, q_r} : cq_r;
    wire [37:0]        xsum    = $unsigned(pi_r) + $unsigned(pq_r);  // Summe der Produkte modulo 2^38
    wire [45:0]        d_nx    = rc_r - {xsum, 8'd0};               // >= 0, < 2^46 (Model: u46)

    wire upd_d  = run && qam && (t_r >= 5'd5) && (t_r <= 5'd9);
    wire hard_d = (t_r == 5'd5);

    // ------------------------------------------------------------------ QAM: Softbit-Folge
    // S1 (Schritte 10 .. 9+bps): D = begrenzt(dmin0[k] - dmin1[k]), dmin-Register schieben
    // S2: U = 51*D, W = D*65536 + (127 << S)
    // S3: v = 257*U + W; Softbit -> Ausgangsregister
    wire s1_v = run && qam && (t_r >= 5'd10) && (t_r < 5'd10 + {1'b0, bps});
    reg  s2_v_r;
    reg  s3_v_r;

    wire signed [46:0] dd      = $signed({1'b0, dmin0_r[0]}) - $signed({1'b0, dmin1_r[0]});
    wire signed [41:0] dd_clip = (dd > DCLAMP)  ? DCLAMP[41:0] :
                                 (dd < -DCLAMP) ? -DCLAMP[41:0] : dd[41:0];
    reg  signed [41:0] dk_r;       // S1
    reg  signed [47:0] u51_r;      // S2
    reg  signed [59:0] w_r;        // S2

    reg  [59:0] bias;              // 127 << S, S = 52 - bps
    always @(*) begin
        case (mod_r)
            2'd1:    bias = 60'd127 << 48;
            2'd2:    bias = 60'd127 << 46;
            default: bias = 60'd127 << 44;
        endcase
    end

    wire signed [43:0] d3   = {{2{dk_r[41]}}, dk_r} + {dk_r[41], dk_r, 1'b0};             // 3*D
    wire signed [47:0] u51  = {{4{d3[43]}}, d3} + {d3, 4'd0};                             // 51*D
    wire signed [59:0] w_nx = {{2{dk_r[41]}}, dk_r, 16'd0} + $signed(bias);
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt: Vorzeichen und v >> S
    wire signed [59:0] v    = {{12{u51_r[47]}}, u51_r} + {{4{u51_r[47]}}, u51_r, 8'd0} + w_r;
    /* verilator lint_on UNUSEDSIGNAL */

    reg  [15:0] vsh;               // v >> S fuer v >= 0
    always @(*) begin
        case (mod_r)
            2'd1:    vsh = {4'd0, v[59:48]};
            2'd2:    vsh = {2'd0, v[59:46]};
            default: vsh = v[59:44];
        endcase
    end
    wire [7:0] soft_qam = v[59] ? 8'd0 : (vsh > 16'd255) ? 8'd255 : vsh[7:0];

    // ------------------------------------------------------------------ QPSK
    // Schritt 1: u aus Q, Schritt 2: u aus I; Softbit im Folgeschritt
    wire signed [15:0] qn     = sq_step ? q_r : i_r;
    wire signed [21:0] n29    = {qn[15], qn, 5'd0} - {{5{qn[15]}}, qn} - {{4{qn[15]}}, qn, 1'b0};   // 29*n
    reg  signed [21:0] u_r;
    wire [13:0]        ux     = u_r[21:8];                           // u >> 8 fuer u > 0
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt: (ux * 1639) >> 13, 8 bit
    wire [24:0]        uq     = {14'd0, ux[10:0]} * 25'd1639;        // nur fuer ux < 1275 benutzt
    /* verilator lint_on UNUSEDSIGNAL */
    wire [7:0] soft_qpsk = (u_r <= 22'sd0)   ? 8'd0 :
                           (ux >= 14'd1275)  ? 8'd255 : uq[20:13];

    // ------------------------------------------------------------------ Ausgang
    wire       o_v    = run && (qam ? s3_v_r : ((t_r == 5'd2) || (t_r == 5'd3)));
    wire       o_last = qam ? !s2_v_r : (t_r == 5'd3);
    wire [7:0] o_val  = qam ? soft_qam : soft_qpsk;

    integer j;

    // Ablauf
    always @(posedge clk) begin
        done       <= 1'b0;
        soft_we    <= 1'b0;
        hard_valid <= 1'b0;
        if (rst) begin
            st_r    <= ST_IDLE;
            mod_r   <= 2'd0;
            nsoft_r <= 13'd0;
            lce_r   <= 1'b0;
            prod_r  <= 13'd0;
            wa_r    <= 13'd0;
            last_r  <= 1'b0;
            t_r     <= 5'd0;
        end else begin
            case (st_r)
                ST_IDLE:
                    if (job_start) begin
                        mod_r   <= job_mod;
                        nsoft_r <= job_nsoft;
                        lce_r   <= job_lce;
                        prod_r  <= 13'd0;
                        wa_r    <= 13'd0;
                        st_r    <= ST_WAIT;
                    end
                ST_WAIT:
                    if (take) begin
                        last_r <= last_nx;
                        prod_r <= prod_nx[12:0];
                        t_r    <= 5'd1;
                        st_r   <= ST_RUN;
                    end
                ST_RUN: begin
                    t_r <= t_r + 5'd1;
                    if (t_r == 5'd1)
                        hard_valid <= 1'b1;
                    if (o_v) begin
                        if (wa_r < nsoft_r) begin
                            soft_we   <= 1'b1;
                            soft_addr <= wa_r[11:0];
                            soft_data <= (last_r && lce_r) ? 8'd127 : o_val;
                        end
                        wa_r <= wa_r + 13'd1;
                        if (o_last) begin
                            if (last_r) begin
                                done <= 1'b1;
                                st_r <= ST_IDLE;
                            end else begin
                                st_r <= ST_WAIT;
                            end
                        end
                    end
                end
                default:
                    st_r <= ST_IDLE;
            endcase
        end
    end

    // Datenpfad (ohne Reset; jede Stufe wird vor ihrer Benutzung neu geladen)
    always @(posedge clk) begin
        if (take) begin
            i_r <= cell_i;
            q_r <= cell_q;
        end
        if (sq_step)
            sym_r <= sym_hard;

        // Nachbar-ROM, Adresse = hartes Symbol (gelesen in Schritt 2, benutzt ab Schritt 3)
        nb16_r  <= rom16[sym_r[3:0]];
        nb64_r  <= rom64[sym_r[5:0]];
        nb256_r <= rom256[sym_r];

        // Multiplizierer
        pi_r <= mul_ai * i_r;
        pq_r <= mul_aq * q_r;
        if (t_r == 5'd2)
            rr_r <= xsum[31:0];        // I^2 + Q^2 >= 0, < 2^32

        // Stufe A
        ci_r  <= f_lvl(mod_r, ps_gi);
        cq_r  <= f_lvl(mod_r, ps_gq);
        csq_r <= {1'b0, f_lsq(mod_r, ps_gi)} + {1'b0, f_lsq(mod_r, ps_gq)};
        sa_r  <= ps_l;
        // Stufe B
        rc_r  <= {rr_r, 14'd0} + {4'd0, csq_r};
        sb_r  <= sa_r;
        // Stufe C
        d_r   <= d_nx;
        sc_r  <= sb_r;

        // Stufe D und Schieben in S1
        for (j = 0; j < 8; j = j + 1) begin
            if (sq_step) begin
                dmin0_r[j] <= DMIN_START;
                dmin1_r[j] <= DMIN_START;
            end else if (upd_d) begin
                if (sc_r[7-j]) begin
                    if (hard_d || (d_r < dmin1_r[j]))
                        dmin1_r[j] <= d_r;
                end else begin
                    if (hard_d || (d_r < dmin0_r[j]))
                        dmin0_r[j] <= d_r;
                end
            end else if (s1_v && (j < 7)) begin
                dmin0_r[j] <= dmin0_r[j+1];
                dmin1_r[j] <= dmin1_r[j+1];
            end
        end

        // Softbit-Folge
        s2_v_r <= s1_v;
        s3_v_r <= s2_v_r;
        dk_r   <= dd_clip;
        u51_r  <= u51;
        w_r    <= w_nx;

        // QPSK
        u_r <= 22'sd162560 - n29;

        if (rst) begin
            s2_v_r <= 1'b0;
            s3_v_r <= 1'b0;
        end
    end

endmodule

`default_nettype wire
