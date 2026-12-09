// hnap_chest.v - Kanalschaetzung nach der S1-Akquisition (AP-25, ARCH §6.5, §6.8 N3)
//
// Bitgenaue Nachbildung von model/hnap_fxp/chest.py (normativ, AP-M3; docs/abweichungen/apm3.md §5,
// Rechenweg des Projektors docs/abweichungen/ap01.md §4). Ports und Abweichungen: docs/abweichungen/ap25.md.
// Eingang: die 64 Bins der S1-FFT (s24, Blockexponent e), Ausgang R[n] = exp(-j theta[n]) / A[n] als
// 40 x (s18, s18) mit gemeinsamem Exponenten rexp = e + nb (s7); n = 0..39 <-> Bin k = 44..63, 0..19.
// NULL-Traeger (Bin 20..43) werden nie ausgegeben, ihr R ist 0.
//
// Rechenweg (Bezeichnungen wie chest.py):
//   1. G[n] = sat24(S1[k] * X[k]); (phase s18, mag u25) = CORDIC-Vektormodus. Entrollen:
//      yp[0] = phase[0], yp[n] = yp[n-1] + wrap18(phase[n] - yp[n-1]).
//   2. Betrag: sa = max(0, bitlen(max mag) - 17), ya = min(rshr(mag, sa), 2^17 - 1),
//      A = y' << sa mit y' = project(ya). Kehrwert: A <= 0 -> 1; nk = 24 - bitlen(A);
//      d = A auf [2^23, 2^24) normiert; q = divu(2^23, d, FRAC = 17); nb = max nk.
//      Wegen |y'| < 2^21 gilt d = y'' << (24 - bitlen(y'')) mit y'' = (y' <= 0) ? 1 : y' und
//      nk = (y' <= 0) ? 23 : 24 - bitlen(y') - sa (beides exakt gleich dem Model).
//   3. Phase: b = ((yp[39] - yp[0]) * 105 + 2048) >> 12, t[n] = yp[0] + b n, r = yp - t,
//      sp = max(0, bitlen(max |r|) - 17), yr = sat18(rshr(r, sp)), theta = wrap18((project(yr) << sp) + t).
//   4. project(y): c_j = rshr(sum_n A[j][n] y[n], E_j - F_j), F = (1, 7, 9, 15, 18);
//      y'[n] = rshr(sum_j (S[n][j] c_j) << (18 - F_j), 18); ROM chest_proj.hex (405 Worte s18:
//      0..199 A[j][n] an j*40 + n, 200..399 S[n][j] an 200 + 5n + j, 400..404 E_j).
//   5. rm = rshr(q, nb - nk) (0 bei Schiebung > 17); (x, y) = CORDIC-Rotation (rm << 5, 0, -theta);
//      R = sat18(rshr(x, 5)), sat18(rshr(y, 5)).
//
// Umsetzung: ein Multiplizierer-Akkumulator (DSP48E1 mit M- und P-Register; die Rundungskonstante ist der
// Startwert des Akkumulators) rechnet Analyse (A = y[n], B = A[j][n]), Synthese und das Produkt fuer b. Die Linksschiebung
// 18 - F_j der Synthese steckt in den Operanden: B = S[n][j] << v_j, A = c_j << u_j mit
// (u_j, v_j) = (1, 16), (0, 11), (0, 9), (0, 3), (0, 0). Fuer den ROM-Inhalt passt S << v in s18, und
// E_j - F_j liegt in 18..21 (beides prueft tb/ap25/ap25_prep.py romcheck vor jedem Lauf).
// Drei Ablaeufe laufen nebeneinander:
//   P1 Hauptablauf: 40 Vektor-CORDIC, Betrag analysieren/synthetisieren, b, r, Phase
//      analysieren/synthetisieren.
//   P2 Kehrwerte: liest y''[n], normiert seriell auf [2^23, 2^24) (waehrend der Division des
//      Vorgaengers), Dividierer, legt {nk, q} ab.
//   P3 Drehung: wartet auf theta[n] und q[n], rshr(q, nb - nk) seriell, CORDIC-Rotation, Ausgabe.
// Speicher: vier kleine RAMs 64 x {48, 27, 26, 24} bit mit registriertem Lesen (verteilt),
// Projektor-ROM 405 x 18 mit registriertem Lesen (Block-RAM).
//
// Schnittstellen:
//   x_*      S1-FFT-Ausgabestrom (Typ V): x_valid mit x_idx = Bin. Wird nur im Ruhezustand (busy = 0)
//            uebernommen; der Aufrufer legt das angenommene S1-Fenster an (oder jedes Fenster,
//            solange das zuletzt geschriebene vor start das S1-Fenster ist).
//   start    ein Takt im Ruhezustand: Schaetzung mit dem gepufferten Fenster, start_e = Blockexponent
//            des Fensters (res_exp von hnap_rx_load). start bei busy = 1 wird ignoriert. start darf
//            mit dem letzten x_valid zusammenfallen.
//   cor_*    Client-Port von hnap_cordic (Signale wie die Modulports; Auftrag und Ergebnis VR, ein
//            Auftrag zur Zeit, Auftrag stabil bis cor_in_ready). Kennung = TAG.
//   div_*    Client-Port von hnap_divu mit FRAC = 17 (div_in_n ist konstant 2^23). Kennung = TAG.
//            Dividierer (Kehrwerte) und CORDIC (Drehungen) werden gleichzeitig benutzt.
//   r_*      Ergebnis (Typ V, kein Gegendruck): 40 Takte mit r_valid, r_idx = n = 0..39 aufsteigend,
//            r_bin = zugehoeriger Bin, r_last beim letzten. rexp ist ab dem ersten r_valid gueltig und
//            bleibt bis zur naechsten Schaetzung stehen. done = 1 im Takt des letzten r_valid; busy
//            faellt mit derselben Flanke.
// Takte start -> done und Ressourcen: tb/ap25/RESULT.md.
`timescale 1ns/1ps
`default_nettype none

module hnap_chest #(
    parameter             TAGW      = 4,                 // Breite der Kennung an cor_*/div_*
    parameter [TAGW-1:0]  TAG       = {TAGW{1'b0}},      // Kennung dieses Auftraggebers
    parameter             PROJ_FILE = "chest_proj.hex",  // rtl/rom/chest_proj.hex
    parameter             S1_FILE   = "s1_sign.hex"      // rtl/rom/s1_sign.hex
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1
    // S1-Fenster der RX-FFT
    input  wire                 x_valid,
    input  wire [5:0]           x_idx,
    input  wire signed [23:0]   x_re,
    input  wire signed [23:0]   x_im,
    input  wire                 start,
    input  wire [3:0]           start_e,
    output wire                 busy,
    // Client-Port hnap_cordic
    output wire                 cor_in_valid,
    input  wire                 cor_in_ready,
    output wire                 cor_in_mode,
    output wire signed [23:0]   cor_in_x,
    output wire signed [23:0]   cor_in_y,
    output wire signed [17:0]   cor_in_angle,
    output wire [TAGW-1:0]      cor_in_tag,
    input  wire                 cor_out_valid,
    output wire                 cor_out_ready,
    input  wire signed [17:0]   cor_out_phase,
    input  wire [24:0]          cor_out_mag,
    input  wire signed [24:0]   cor_out_xr,
    input  wire signed [24:0]   cor_out_yr,
    // Client-Port hnap_divu (FRAC = 17)
    output wire                 div_in_valid,
    input  wire                 div_in_ready,
    output wire [23:0]          div_in_n,
    output wire [23:0]          div_in_d,
    output wire [TAGW-1:0]      div_in_tag,
    input  wire                 div_out_valid,
    output wire                 div_out_ready,
    input  wire [23:0]          div_out_q,
    // Ergebnis
    output reg                  r_valid,
    output reg  [5:0]           r_idx,
    output reg  [5:0]           r_bin,
    output reg  signed [17:0]   r_re,
    output reg  signed [17:0]   r_im,
    output reg                  r_last,
    output reg  signed [6:0]    rexp,
    output reg                  done
);
    // ------------------------------------------------------------ Zustaende P1
    localparam [4:0] M_IDLE = 5'd0,
                     M_EROM = 5'd1,     // E_j aus dem ROM holen
                     M_VRD  = 5'd2,     // Vektor: X[bin(n)] lesen
                     M_VG   = 5'd3,     // G = S1 * X
                     M_VREQ = 5'd4,     // CORDIC-Vektorauftrag
                     M_VRES = 5'd5,     // Ergebnis abholen
                     M_VUW1 = 5'd6,     // Entrollen: wrap18(phase - yp[n-1])
                     M_VUW2 = 5'd7,     // yp[n], mag[n] ablegen
                     M_VDY  = 5'd8,     // yp[39] - yp[0]
                     M_S1   = 5'd9,     // Schiebung sa/sp: bitlen
                     M_S2   = 5'd10,    // Schiebung sa/sp: - 17
                     M_AN   = 5'd11,    // Analyse-Strom (200 Produkte)
                     M_AND  = 5'd12,    // Analyse: auf c_4 warten
                     M_SY   = 5'd13,    // Synthese-Strom (200 Produkte)
                     M_SYD  = 5'd14,    // Synthese: auf die Ablage von n = 39 warten
                     M_B    = 5'd15,    // Produkt fuer b
                     M_BD   = 5'd16,    // auf b warten
                     M_RS   = 5'd17,    // r = yp - t (40 Takte)
                     M_RSD  = 5'd18,    // r-Strom auslaufen lassen
                     M_WAIT = 5'd19;    // auf die letzte Drehung (P3) warten
    localparam [1:0] K_AN = 2'd0,       // Art eines Produkt-Stroms
                     K_SY = 2'd1,
                     K_B  = 2'd2;
    localparam [5:0] N_LAST = 6'd39;

    // ------------------------------------------------------------ Funktionen
    function [4:0] bitlen26;            // Bitlaenge eines 26-bit-Worts (0..26)
        input [25:0] v;
        integer i;
        begin
            bitlen26 = 5'd0;
            for (i = 0; i < 26; i = i + 1)
                if (v[i])
                    bitlen26 = i[4:0] + 5'd1;
        end
    endfunction

    function [4:0] bitlen21;            // Bitlaenge eines 21-bit-Worts (0..21)
        input [20:0] v;
        integer i;
        begin
            bitlen21 = 5'd0;
            for (i = 0; i < 21; i = i + 1)
                if (v[i])
                    bitlen21 = i[4:0] + 5'd1;
        end
    endfunction

    function [5:0] f18_of;              // F_j + 18
        input [2:0] j;
        begin
            case (j)
            3'd0:    f18_of = 6'd19;
            3'd1:    f18_of = 6'd25;
            3'd2:    f18_of = 6'd27;
            3'd3:    f18_of = 6'd33;
            default: f18_of = 6'd36;
            endcase
        end
    endfunction

    // B-Operand der Synthese: S[n][j] << v_j, v = (16, 11, 9, 3, 0); passt fuer den ROM-Inhalt in s18
    function [17:0] shl_v;
        input [17:0] s;
        input [2:0]  j;
        begin
            case (j)
            3'd0:    shl_v = {s[1:0], 16'd0};
            3'd1:    shl_v = {s[6:0], 11'd0};
            3'd2:    shl_v = {s[8:0], 9'd0};
            3'd3:    shl_v = {s[14:0], 3'd0};
            default: shl_v = s;
            endcase
        end
    endfunction

    // ------------------------------------------------------------ Speicher
    (* ram_style = "distributed" *)
    reg [47:0] xmem [0:63];             // S1-Fenster {re, im}, Adresse = Bin
    (* ram_style = "distributed" *)
    reg [26:0] mmem [0:63];             // mag (u25) -> {nk s6, y'' u21}, Adresse = n
    (* ram_style = "distributed" *)
    reg [25:0] ymem [0:63];             // yp (s26) -> r (s26) -> theta (s18), Adresse = n
    (* ram_style = "distributed" *)
    reg [23:0] qmem [0:63];             // {nk s6, q u18}, Adresse = n
    (* rom_style = "distributed" *)
    reg [1:0]  s1rom [0:63];            // bit1 = belegt, bit0 = negativ
    (* rom_style = "block" *)
    reg [17:0] prom  [0:404];

    initial $readmemh(S1_FILE, s1rom);
    initial $readmemh(PROJ_FILE, prom);

    reg  [47:0] xm_q;
    reg  [1:0]  s1_q;
    reg  [26:0] mm_q;
    reg  [25:0] ym_q;
    reg  [23:0] qm_q;
    reg  [17:0] rom_q;

    // ------------------------------------------------------------ Register P1
    reg [4:0]         m_state;
    reg               pass_r;           // 0 = Betrag, 1 = Phase
    reg [3:0]         e_r;
    reg [5:0]         n_r;              // Traeger-Zaehler von P1
    reg [2:0]         j_r;              // Zeile des Projektors
    reg [8:0]         k_r;              // ROM-Adresse des Produkt-Stroms
    reg [2:0]         ek_r;             // M_EROM: Zaehler 0..5
    reg [1:0]         esel_r [0:4];     // E_j - F_j - 18 (0..3)
    reg signed [23:0] gx_r;
    reg signed [23:0] gy_r;
    reg signed [17:0] ph_r;
    reg [24:0]        mg_r;
    reg signed [17:0] dph_r;
    reg signed [25:0] ypp_r;            // yp[n-1]
    reg signed [25:0] yp0_r;
    reg signed [24:0] dy_r;             // yp[39] - yp[0], |dy| <= 39 * 2^17
    reg [25:0]        mor_r;            // ODER der Betraege |mag| bzw. |r|
    reg [4:0]         mbl_r;
    reg [3:0]         sy_r;             // sa (Betrag) bzw. sp (Phase)
    reg [3:0]         sa_r;             // sa, fuer nk
    reg signed [20:0] c_r [0:4];        // c'_j der laufenden Projektion
    reg signed [19:0] b_r;
    reg signed [25:0] t_r;              // t[n] = yp[0] + b n
    reg signed [5:0]  nb_r;
    reg [5:0]         na_r;             // Zahl der abgelegten y''[n] (fuer P2)
    reg [5:0]         nth_r;            // Zahl der abgelegten theta[n] (fuer P3)

    // ------------------------------------------------------------ Produkt-Strom (DSP48E1)
    // Ein Element je Takt in M_AN/M_SY/M_B (Stufe 0: Zaehler n_r/j_r/k_r). Registernamen *_<i> bzw.
    // p<i>_* gelten in Stufe i:
    //   1: mm_q/ym_q, rom_q               2: ya_2 = v + rnd(s), rb_2 = B-Operand
    //   3: yb_3 = ya_2 >>> s, rb_3        4: dsp_a, dsp_b
    //   5: dsp_m = a * b, dsp_c           6: dsp_p = (first ? c : p) + m
    //   7: rs_7 = dsp_p >>> sh (nur nach dem letzten Produkt einer Summe)
    wire        s0_v     = (m_state == M_AN) || (m_state == M_SY) || (m_state == M_B);
    wire [1:0]  s0_kind  = (m_state == M_AN) ? K_AN : (m_state == M_SY) ? K_SY : K_B;
    wire        s0_first = (m_state == M_AN) ? (n_r == 6'd0) : (m_state == M_SY) ? (j_r == 3'd0) : 1'b1;
    wire        s0_last  = (m_state == M_AN) ? (n_r == N_LAST) : (m_state == M_SY) ? (j_r == 3'd4) : 1'b1;

    reg               p1_v, p2_v, p3_v, p4_v, p5_v, p6_v, p7_v;
    reg               p1_f, p2_f, p3_f, p4_f, p5_f;
    reg               p1_l, p2_l, p3_l, p4_l, p5_l, p6_l;
    reg [1:0]         p1_k, p2_k, p3_k, p4_k, p5_k, p6_k, p7_k;
    reg [2:0]         p1_j, p2_j, p3_j, p4_j, p5_j, p6_j, p7_j;
    reg [5:0]         p1_n, p2_n, p3_n, p4_n, p5_n, p6_n, p7_n;
    reg signed [26:0] ya_2;
    reg signed [26:0] yb_3;
    reg signed [17:0] rb_2;
    reg signed [17:0] rb_3;
    reg signed [24:0] dsp_a;
    reg signed [17:0] dsp_b;
    reg signed [42:0] dsp_m;
    reg signed [47:0] dsp_c;
    reg signed [47:0] dsp_p;
    reg signed [21:0] rs_7;

    // Nachbearbeitung der Synthese (Stufen 8..10)
    reg               q8_v, q9_v, q10_v;
    reg [5:0]         q8_n, q9_n, q10_n;
    reg               q8_neg, q9_neg;
    reg [20:0]        q8_y, q9_y, q10_y;
    reg [4:0]         q9_bl;
    reg [17:0]        q8_ts;            // (y' << sp)[17:0]
    reg [17:0]        q9_th;
    reg [17:0]        q10_th;
    reg signed [5:0]  q10_nk;

    // r-Strom (Phase): Stufe 0 Adresse, 1 Lesedaten, 2 r (ablegen), 3 ODER
    reg               r1_v, r2_v;
    reg [5:0]         r1_n, r2_n;
    reg signed [25:0] r2_r;

    // ------------------------------------------------------------ Register P2 (Kehrwerte)
    localparam [1:0] Z_IDLE = 2'd0, Z_RD = 2'd1, Z_LD = 2'd2, Z_SH = 2'd3;
    reg [1:0]         z_state;
    reg [5:0]         zn_r;             // naechster zu normierender Traeger
    reg [23:0]        zw_r;             // d im Aufbau
    reg signed [5:0]  znk_r;
    reg               zfull_r;          // zw_r/znk_r fertig, wartet auf den Dividierer
    reg               dbusy_r;          // Division laeuft
    reg [5:0]         dn_r;             // Zahl der abgelegten Kehrwerte
    reg signed [5:0]  dnk_r;

    // ------------------------------------------------------------ Register P3 (Drehung)
    // Vorbereitung (y_state) und Auftrag/Ausgabe laufen nebeneinander: waehrend der Drehung von n
    // wird rm[n+1] vorbereitet.
    localparam [1:0] Y_IDLE = 2'd0, Y_RD = 2'd1, Y_LD = 2'd2, Y_SH = 2'd3;
    reg [1:0]         y_state;
    reg [5:0]         yn_r;             // naechster vorzubereitender Traeger
    reg               yfull_r;          // rm_r/rang_r fertig, wartet auf den CORDIC
    reg               rbusy_r;          // Drehung laeuft
    reg [5:0]         rn_r;             // Traeger der laufenden Drehung / naechsten Ausgabe
    reg               rout_r;           // Ergebnis liegt in rxr_r/ryr_r
    reg [18:0]        rw_r;             // q beim seriellen Schieben
    reg [5:0]         rcnt_r;           // nb - nk
    reg [17:0]        rm_r;
    reg signed [17:0] rang_r;           // -theta
    reg signed [24:0] rxr_r;
    reg signed [24:0] ryr_r;

    // ------------------------------------------------------------ ROM
    wire [8:0] rom_addr = (m_state == M_EROM) ? (ek_r[2] ? 9'd404 : (9'd400 + {7'd0, ek_r[1:0]})) : k_r;
    always @(posedge clk)
        rom_q <= prom[rom_addr];

    // ------------------------------------------------------------ X-Puffer
    wire [5:0] bin_n = n_r + 6'd44;                     // n -> Bin (Umlauf modulo 64)
    always @(posedge clk) begin
        if (x_valid && m_state == M_IDLE)
            xmem[x_idx] <= {x_re, x_im};
        xm_q <= xmem[bin_n];
        s1_q <= s1rom[bin_n];
    end

    // ------------------------------------------------------------ mmem: schreibt P1, liest P1/P2
    wire [5:0]  mm_ra = (z_state == Z_RD) ? zn_r : n_r;
    wire        mm_we = (m_state == M_VUW2) || (q10_v && !pass_r);
    wire [5:0]  mm_wa = (m_state == M_VUW2) ? n_r : q10_n;
    wire [26:0] mm_wd = (m_state == M_VUW2) ? {2'd0, mg_r} : {q10_nk, q10_y};
    always @(posedge clk) begin
        if (mm_we)
            mmem[mm_wa] <= mm_wd;
        mm_q <= mmem[mm_ra];
    end

    // ------------------------------------------------------------ ymem: schreibt P1, liest P1/P3
    wire signed [25:0] yp_new = (n_r == 6'd0) ? {{8{ph_r[17]}}, ph_r} : (ypp_r + {{8{dph_r[17]}}, dph_r});
    wire [5:0]  ym_ra = (y_state == Y_RD) ? yn_r : n_r;
    wire        ym_we = (m_state == M_VUW2) || r2_v || (q10_v && pass_r);
    wire [5:0]  ym_wa = (m_state == M_VUW2) ? n_r : r2_v ? r2_n : q10_n;
    wire [25:0] ym_wd = (m_state == M_VUW2) ? yp_new : r2_v ? r2_r : {8'd0, q10_th};
    always @(posedge clk) begin
        if (ym_we)
            ymem[ym_wa] <= ym_wd;
        ym_q <= ymem[ym_ra];
    end

    // ------------------------------------------------------------ qmem: schreibt P2, liest P3
    wire dres_fire = dbusy_r && div_out_valid;
    always @(posedge clk) begin
        if (dres_fire)
            qmem[dn_r] <= {dnk_r, div_out_q[17:0]};
        qm_q <= qmem[yn_r];
    end

    // ------------------------------------------------------------ Client-Ports
    assign busy          = (m_state != M_IDLE);
    wire   r_req         = yfull_r && !rbusy_r;
    assign cor_in_valid  = (m_state == M_VREQ) || r_req;
    assign cor_in_mode   = r_req;
    assign cor_in_x      = r_req ? $signed({1'b0, rm_r, 5'd0}) : gx_r;
    assign cor_in_y      = r_req ? 24'sd0 : gy_r;
    assign cor_in_angle  = r_req ? rang_r : 18'sd0;
    assign cor_in_tag    = TAG;
    assign cor_out_ready = (m_state == M_VRES) || rbusy_r;
    assign div_in_valid  = zfull_r && !dbusy_r;
    assign div_in_n      = 24'h800000;
    assign div_in_d      = zw_r;
    assign div_in_tag    = TAG;
    assign div_out_ready = dbusy_r;

    // ------------------------------------------------------------ G = sat24(S1 * X)
    wire signed [23:0] xq_re = xm_q[47:24];
    wire signed [23:0] xq_im = xm_q[23:0];
    wire signed [23:0] xn_re = (xq_re == -24'sd8388608) ? 24'sd8388607 : -xq_re;
    wire signed [23:0] xn_im = (xq_im == -24'sd8388608) ? 24'sd8388607 : -xq_im;

    // ------------------------------------------------------------ Produkt-Strom
    // Stufe 1 -> 2: v + rnd(s), v = mag (Betrag) bzw. r (Phase)
    wire signed [26:0] v_1   = pass_r ? {ym_q[25], ym_q} : {2'b00, mm_q[24:0]};
    wire [3:0]         sy_m1 = sy_r - 4'd1;
    wire signed [26:0] rnd_1 = (sy_r == 4'd0) ? 27'sd0 : (27'sd1 <<< sy_m1);
    // Stufe 3 -> 4: A-Operand
    wire signed [17:0] ysat_3 = (yb_3 > 27'sd131071)  ? 18'sd131071 :
                                (yb_3 < -27'sd131072) ? -18'sd131072 : yb_3[17:0];
    wire signed [20:0] csel_3 = c_r[p3_j];
    wire signed [24:0] asyn_3 = (p3_j == 3'd0) ? {{3{csel_3[20]}}, csel_3, 1'b0} : {{4{csel_3[20]}}, csel_3};
    // Stufe 4 -> 5: Rundungskonstante 2^(sh-1)
    wire [1:0]         esel_4 = esel_r[p4_j];
    reg  signed [47:0] c_4;
    always @(*) begin
        if (p4_k == K_B)
            c_4 = 48'sd2048;
        else if (p4_k == K_SY)
            c_4 = 48'sd131072;
        else begin
            case (esel_4)
            2'd0:    c_4 = 48'sd131072;
            2'd1:    c_4 = 48'sd262144;
            2'd2:    c_4 = 48'sd524288;
            default: c_4 = 48'sd1048576;
            endcase
        end
    end
    // Stufe 6 -> 7: Rundungsschiebung 12 (b), 18 (Synthese), 18..21 (Analyse, E_j - F_j)
    wire [1:0]         esel_6 = esel_r[p6_j];
    reg  signed [21:0] rs_6;
    always @(*) begin
        if (p6_k == K_B)
            rs_6 = dsp_p[33:12];
        else if (p6_k == K_SY)
            rs_6 = dsp_p[39:18];
        else begin
            case (esel_6)
            2'd0:    rs_6 = dsp_p[39:18];
            2'd1:    rs_6 = dsp_p[40:19];
            2'd2:    rs_6 = dsp_p[41:20];
            default: rs_6 = dsp_p[42:21];
            endcase
        end
    end

    always @(posedge clk) begin
        // Stufe 1
        p1_v <= s0_v;
        p1_f <= s0_first;
        p1_l <= s0_last;
        p1_k <= s0_kind;
        p1_j <= j_r;
        p1_n <= n_r;
        // Stufe 2
        p2_v <= p1_v;
        p2_f <= p1_f;
        p2_l <= p1_l;
        p2_k <= p1_k;
        p2_j <= p1_j;
        p2_n <= p1_n;
        ya_2 <= v_1 + rnd_1;
        rb_2 <= (p1_k == K_SY) ? $signed(shl_v(rom_q, p1_j)) : $signed(rom_q);
        // Stufe 3
        p3_v <= p2_v;
        p3_f <= p2_f;
        p3_l <= p2_l;
        p3_k <= p2_k;
        p3_j <= p2_j;
        p3_n <= p2_n;
        yb_3 <= ya_2 >>> sy_r;
        rb_3 <= rb_2;
        // Stufe 4: Operanden
        p4_v  <= p3_v;
        p4_f  <= p3_f;
        p4_l  <= p3_l;
        p4_k  <= p3_k;
        p4_j  <= p3_j;
        p4_n  <= p3_n;
        dsp_a <= (p3_k == K_AN) ? {{7{ysat_3[17]}}, ysat_3} : (p3_k == K_SY) ? asyn_3 : dy_r;
        dsp_b <= (p3_k == K_B) ? 18'sd105 : rb_3;
        // Stufe 5: Produkt, Rundungskonstante
        p5_v  <= p4_v;
        p5_f  <= p4_f;
        p5_l  <= p4_l;
        p5_k  <= p4_k;
        p5_j  <= p4_j;
        p5_n  <= p4_n;
        dsp_m <= dsp_a * dsp_b;
        dsp_c <= c_4;
        // Stufe 6: Akkumulator
        p6_v <= p5_v;
        p6_l <= p5_l;
        p6_k <= p5_k;
        p6_j <= p5_j;
        p6_n <= p5_n;
        if (p5_v)
            dsp_p <= (p5_f ? dsp_c : dsp_p) + {{5{dsp_m[42]}}, dsp_m};
        // Stufe 7: Ergebnis der Summe
        p7_v <= p6_v && p6_l;
        p7_k <= p6_k;
        p7_j <= p6_j;
        p7_n <= p6_n;
        rs_7 <= rs_6;

        if (rst) begin
            p1_v <= 1'b0;
            p2_v <= 1'b0;
            p3_v <= 1'b0;
            p4_v <= 1'b0;
            p5_v <= 1'b0;
            p6_v <= 1'b0;
            p7_v <= 1'b0;
        end
    end

    // ------------------------------------------------------------ Nachbearbeitung der Synthese
    // Betrag: y'' = (y' <= 0) ? 1 : y'; nk = (y' <= 0) ? 23 : 24 - bitlen(y') - sa  -> mmem (fuer P2)
    // Phase:  theta = (y' << sp)[17:0] + t[n][17:0]                                  -> ymem (fuer P3)
    wire               syn_7  = p7_v && (p7_k == K_SY);
    wire               yle0_7 = rs_7[21] || (rs_7 == 22'sd0);
    wire [17:0]        ysh_7  = rs_7[17:0] << sy_r;
    wire signed [5:0]  nk_9   = q9_neg ? 6'sd23 : (6'sd24 - $signed({1'b0, q9_bl}) - $signed({2'b00, sa_r}));

    always @(posedge clk) begin
        q8_v   <= syn_7;
        q8_n   <= p7_n;
        q8_neg <= yle0_7;
        q8_y   <= yle0_7 ? 21'd1 : rs_7[20:0];
        q8_ts  <= ysh_7;
        q9_v   <= q8_v;
        q9_n   <= q8_n;
        q9_neg <= q8_neg;
        q9_y   <= q8_y;
        q9_bl  <= bitlen21(q8_y);
        q9_th  <= q8_ts + t_r[17:0];
        q10_v  <= q9_v;
        q10_n  <= q9_n;
        q10_y  <= q9_y;
        q10_nk <= nk_9;
        q10_th <= q9_th;
        if (rst) begin
            q8_v  <= 1'b0;
            q9_v  <= 1'b0;
            q10_v <= 1'b0;
        end
    end

    /* verilator lint_off UNUSEDSIGNAL */
    wire [5:0]        esub   = rom_q[5:0] - f18_of(ek_r - 3'd1);   // benutzt: [1:0]
    /* verilator lint_on UNUSEDSIGNAL */
    wire signed [5:0] nb_new = (q10_n == 6'd0 || q10_nk > nb_r) ? q10_nk : nb_r;
    wire [25:0]       rabs_2 = r2_r[25] ? (~r2_r + 26'd1) : r2_r;

    // ------------------------------------------------------------ Ablauf P1
    always @(posedge clk) begin
        r1_v <= (m_state == M_RS);
        r1_n <= n_r;
        r2_v <= r1_v;
        r2_n <= r1_n;

        case (m_state)
        M_IDLE: begin
            if (start) begin
                e_r     <= start_e;
                ek_r    <= 3'd0;
                pass_r  <= 1'b0;
                n_r     <= 6'd0;
                na_r    <= 6'd0;
                nth_r   <= 6'd0;
                m_state <= M_EROM;
            end
        end
        M_EROM: begin
            ek_r <= ek_r + 3'd1;
            if (ek_r != 3'd0)
                esel_r[ek_r - 3'd1] <= esub[1:0];   // E_j - F_j - 18 (ROM-Inhalt: 0..3)
            if (ek_r == 3'd5)
                m_state <= M_VRD;
        end
        // ---- Vektor-CORDIC, Entrollen
        M_VRD: begin
            m_state <= M_VG;                        // xm_q/s1_q gelten im naechsten Takt
        end
        M_VG: begin
            gx_r    <= !s1_q[1] ? 24'sd0 : (s1_q[0] ? xn_re : xq_re);
            gy_r    <= !s1_q[1] ? 24'sd0 : (s1_q[0] ? xn_im : xq_im);
            m_state <= M_VREQ;
        end
        M_VREQ: begin
            if (cor_in_ready)
                m_state <= M_VRES;
        end
        M_VRES: begin
            if (cor_out_valid) begin
                ph_r    <= cor_out_phase;
                mg_r    <= cor_out_mag;
                m_state <= M_VUW1;
            end
        end
        M_VUW1: begin
            dph_r   <= ph_r - ypp_r[17:0];          // wrap18
            m_state <= M_VUW2;
        end
        M_VUW2: begin
            ypp_r <= yp_new;
            if (n_r == 6'd0) begin
                yp0_r <= yp_new;
                mor_r <= {1'b0, mg_r};
            end else begin
                mor_r <= mor_r | {1'b0, mg_r};
            end
            if (n_r == N_LAST) begin
                m_state <= M_VDY;
            end else begin
                n_r     <= n_r + 6'd1;
                m_state <= M_VRD;
            end
        end
        M_VDY: begin
            dy_r    <= ypp_r[24:0] - yp0_r[24:0];
            m_state <= M_S1;
        end
        // ---- Schiebung sa/sp = max(0, bitlen - 17)
        M_S1: begin
            mbl_r   <= bitlen26(mor_r);
            m_state <= M_S2;
        end
        M_S2: begin
            sy_r <= (mbl_r > 5'd17) ? (mbl_r[3:0] - 4'd1) : 4'd0;  // bitlen - 17 fuer 18..26
            if (!pass_r)
                sa_r <= (mbl_r > 5'd17) ? (mbl_r[3:0] - 4'd1) : 4'd0;
            n_r     <= 6'd0;
            j_r     <= 3'd0;
            k_r     <= 9'd0;
            m_state <= M_AN;
        end
        // ---- Analyse: j = 0..4, n = 0..39
        M_AN: begin
            k_r <= k_r + 9'd1;
            if (n_r == N_LAST) begin
                n_r <= 6'd0;
                if (j_r == 3'd4)
                    m_state <= M_AND;
                else
                    j_r <= j_r + 3'd1;
            end else begin
                n_r <= n_r + 6'd1;
            end
        end
        M_AND: begin
            if (p7_v && p7_k == K_AN && p7_j == 3'd4) begin
                n_r     <= 6'd0;
                j_r     <= 3'd0;
                k_r     <= 9'd200;
                t_r     <= yp0_r;
                m_state <= M_SY;
            end
        end
        // ---- Synthese: n = 0..39, j = 0..4
        M_SY: begin
            k_r <= k_r + 9'd1;
            if (j_r == 3'd4) begin
                j_r <= 3'd0;
                if (n_r == N_LAST)
                    m_state <= M_SYD;
                else
                    n_r <= n_r + 6'd1;
            end else begin
                j_r <= j_r + 3'd1;
            end
        end
        M_SYD: begin
            if (q10_v && q10_n == N_LAST) begin
                if (!pass_r) begin
                    rexp    <= $signed({3'd0, e_r}) + {nb_new[5], nb_new};
                    m_state <= M_B;
                end else begin
                    m_state <= M_WAIT;
                end
            end
        end
        // ---- Phase: b, r = yp - t
        M_B: begin
            m_state <= M_BD;
        end
        M_BD: begin
            if (p7_v && p7_k == K_B) begin
                n_r     <= 6'd0;
                t_r     <= yp0_r;
                m_state <= M_RS;
            end
        end
        M_RS: begin
            if (n_r == N_LAST)
                m_state <= M_RSD;
            else
                n_r <= n_r + 6'd1;
        end
        M_RSD: begin
            if (r2_v && r2_n == N_LAST) begin        // letzter r-Wert wird eben abgelegt
                pass_r  <= 1'b1;
                m_state <= M_S1;
            end
        end
        M_WAIT: begin
            if (rout_r && rn_r == N_LAST)           // letzte Drehung wird eben ausgegeben
                m_state <= M_IDLE;
        end
        default: m_state <= M_IDLE;
        endcase

        // b, c_j uebernehmen
        if (p7_v && p7_k == K_B)
            b_r <= rs_7[19:0];
        if (p7_v && p7_k == K_AN)
            c_r[p7_j] <= rs_7[20:0];
        // r-Strom: Stufe 1 -> 2: r = yp - t[n]; Stufe 2: ablegen (ym_we), ODER der Betraege
        if (r1_v) begin
            r2_r <= $signed(ym_q) - t_r;
            t_r  <= t_r + {{6{b_r[19]}}, b_r};
        end
        if (r2_v)
            mor_r <= ((r2_n == 6'd0) ? 26'd0 : mor_r) | rabs_2;
        // Synthese der Phase: t[n] fortschalten (q9_th benutzt t[n] in Stufe 8)
        if (q8_v && pass_r)
            t_r <= t_r + {{6{b_r[19]}}, b_r};
        // Synthese-Ablage (Stufe 10): nb, Zaehler fuer P2/P3
        if (q10_v && !pass_r) begin
            nb_r <= nb_new;
            na_r <= na_r + 6'd1;
        end
        if (q10_v && pass_r)
            nth_r <= nth_r + 6'd1;

        if (rst) begin
            m_state <= M_IDLE;
            r1_v    <= 1'b0;
            r2_v    <= 1'b0;
        end
    end

    // ------------------------------------------------------------ P2: Kehrwerte
    always @(posedge clk) begin
        case (z_state)
        Z_IDLE: begin
            if (busy && !zfull_r && zn_r < na_r)
                z_state <= Z_RD;
        end
        Z_RD: begin
            z_state <= Z_LD;                        // mm_q gilt im naechsten Takt
        end
        Z_LD: begin
            zw_r    <= {3'd0, mm_q[20:0]};
            znk_r   <= mm_q[26:21];
            z_state <= Z_SH;
        end
        default: begin                              // Z_SH: bis Bit 23 gesetzt ist
            if (zw_r[23]) begin
                zfull_r <= 1'b1;
                z_state <= Z_IDLE;
            end else begin
                zw_r <= {zw_r[22:0], 1'b0};
            end
        end
        endcase
        if (div_in_valid && div_in_ready) begin
            zfull_r <= 1'b0;
            dbusy_r <= 1'b1;
            dnk_r   <= znk_r;
            zn_r    <= zn_r + 6'd1;
        end
        if (dres_fire) begin
            dbusy_r <= 1'b0;
            dn_r    <= dn_r + 6'd1;
        end
        if (rst || (m_state == M_IDLE && start)) begin
            z_state <= Z_IDLE;
            zn_r    <= 6'd0;
            zfull_r <= 1'b0;
            dbusy_r <= 1'b0;
            dn_r    <= 6'd0;
        end
    end

    // ------------------------------------------------------------ P3: Drehung und Ausgabe
    /* verilator lint_off UNUSEDSIGNAL */
    wire signed [25:0] ox_sum = {rxr_r[24], rxr_r} + 26'sd16;     // benutzt: [25:5]
    wire signed [25:0] oy_sum = {ryr_r[24], ryr_r} + 26'sd16;
    wire [18:0]        rw_inc = rw_r + 19'd1;                     // benutzt: [18:1]
    wire [5:0]         q_hi   = div_out_q[23:18];                 // q <= 2^17: immer 0
    /* verilator lint_on UNUSEDSIGNAL */
    wire signed [20:0] ox_shf = ox_sum[25:5];
    wire signed [20:0] oy_shf = oy_sum[25:5];
    wire signed [17:0] ox_sat = (ox_shf > 21'sd131071)  ? 18'sd131071 :
                                (ox_shf < -21'sd131072) ? -18'sd131072 : ox_shf[17:0];
    wire signed [17:0] oy_sat = (oy_shf > 21'sd131071)  ? 18'sd131071 :
                                (oy_shf < -21'sd131072) ? -18'sd131072 : oy_shf[17:0];

    always @(posedge clk) begin
        // Vorbereitung: theta[n], {nk, q}[n] lesen, rm = rshr(q, nb - nk) (0 bei Schiebung > 17)
        case (y_state)
        Y_IDLE: begin
            if (busy && !yfull_r && yn_r < nth_r && yn_r < dn_r)
                y_state <= Y_RD;
        end
        Y_RD: begin
            y_state <= Y_LD;                        // ym_q/qm_q gelten im naechsten Takt
        end
        Y_LD: begin
            rang_r  <= -$signed(ym_q[17:0]);        // wrap18(-theta)
            rw_r    <= {1'b0, qm_q[17:0]};
            rcnt_r  <= nb_r - $signed(qm_q[23:18]);  // nb - nk >= 0
            y_state <= Y_SH;
        end
        default: begin                              // Y_SH
            if (rcnt_r > 6'd17) begin
                rm_r    <= 18'd0;
                yfull_r <= 1'b1;
                y_state <= Y_IDLE;
            end else if (rcnt_r == 6'd0) begin
                rm_r    <= rw_r[17:0];
                yfull_r <= 1'b1;
                y_state <= Y_IDLE;
            end else if (rcnt_r == 6'd1) begin
                rm_r    <= rw_inc[18:1];
                yfull_r <= 1'b1;
                y_state <= Y_IDLE;
            end else begin
                rw_r   <= {1'b0, rw_r[18:1]};
                rcnt_r <= rcnt_r - 6'd1;
            end
        end
        endcase
        // Auftrag
        if (r_req && cor_in_ready) begin
            yfull_r <= 1'b0;
            rbusy_r <= 1'b1;
            yn_r    <= yn_r + 6'd1;
        end
        // Ergebnis
        if (rbusy_r && cor_out_valid) begin
            rxr_r   <= cor_out_xr;
            ryr_r   <= cor_out_yr;
            rbusy_r <= 1'b0;
            rout_r  <= 1'b1;
        end
        // Ausgabe
        r_valid <= rout_r;
        r_last  <= rout_r && (rn_r == N_LAST);
        done    <= rout_r && (rn_r == N_LAST);
        if (rout_r) begin
            r_idx  <= rn_r;
            r_bin  <= rn_r + 6'd44;
            r_re   <= ox_sat;
            r_im   <= oy_sat;
            rn_r   <= rn_r + 6'd1;
            rout_r <= 1'b0;
        end
        if (rst || (m_state == M_IDLE && start)) begin
            y_state <= Y_IDLE;
            yn_r    <= 6'd0;
            yfull_r <= 1'b0;
            rbusy_r <= 1'b0;
            rout_r  <= 1'b0;
            rn_r    <= 6'd0;
        end
        if (rst) begin
            r_valid <= 1'b0;
            r_last  <= 1'b0;
            done    <= 1'b0;
        end
    end
endmodule

`default_nettype wire
