// hnap_eq_track.v - Entzerrer, Pilot-Nachfuehrung, CFO-Regler je OFDM-Symbol (AP-26, ARCH §6.5, §6.8 N2/N3)
//
// Bitgenaue Nachbildung von model/hnap_fxp/eq_track.py (normativ, AP-M3; docs/abweichungen/apm3.md §6):
// ofdmframesync_rxsymbol / _rxsymbol_nopilot (ofdmframesync.c:1190-1366).
//
// Rechenweg je Symbol (Bezeichnungen wie eq_track.py; n = 0..39 <-> Bin k = 44..63, 0..19):
//   1. Z[n] = sat24(rshr(X[k] * R[n], 20 + e_s - rexp)) je Komponente (s24.20); Schiebung <= 0: nach links.
//   2. nur Pilot-Symbol: fuer die 8 Piloten (n = 2, 7, ..., 37 = Bin 46, 51, 56, 61, 2, 7, 12, 17):
//        +-Z nach Pilot-PN (pilot_pn.hex, Bit 1 -> +1; Index laeuft modulo 255 weiter),
//        (phase s18, mag u25) = CORDIC-Vektormodus, Phase entrollt;
//        Summen mit pilot_fit_w.hex (w0 = 1052 + 4x, w1 = 8x + 4, RECIP = 511306):
//          p0  = wrap24((sum y w0 * RECIP + 2^25) >> 26)     (= (sum * 64 * RECIP + 2^31) >> 32)
//          p1r =        (sum y w1 * RECIP + 2^25) >> 26
//          g0  =        (sum m w0 * RECIP + 2^31) >> 32
//          g1  =        (sum m w1 * RECIP + 2^25) >> 26
//          p1  = (19661 * p1r + 45875 * p1_alt + 2^15) >> 16
//        Regler nur bei first_pilots = 1: dphi = wrap24(p0 - p0_alt), d = nsym - last_pilot,
//          K = floor((262144 + 5 d) / (10 d)), dtheta += (dphi * K + 2^15) >> 16.
//   3. je Traeger in aufsteigender Bin-Folge (fx = 0..19, dann -20..-1):
//        theta = wrap18(rshr(p0 + p1 * fx, 6)); g = clamp(g0 + rshr(g1 * fx, 6), 1, 2^24 - 1);
//        ig = min(floor(2^34 / g), 2^17 - 1) ueber hnap_divu (Ueberlauf -> 2^17 - 1);
//        (x, y) = CORDIC-Rotation (Z, -theta); Zelle = sat16((x * ig + 2^20) >> 21) je Komponente.
//      p1 * fx und g1 * fx entstehen durch fortgesetztes Addieren (kein Multiplizierer).
//      Division und Drehung desselben Traegers laufen gleichzeitig; jedes Ergebnis wird abgenommen,
//      sobald es anliegt (das Rechenwerk ist damit sofort wieder frei fuer andere Auftraggeber).
//   4. nsym += 1. Im Kontext steht statt last_pilot der Abstand dcnt = min(nsym - last_pilot, 65535):
//      fuer d >= 52429 ist K = 0, die Saettigung aendert das Ergebnis also nie.
//
// Schnittstellen:
//   x_*     FFT-Ausgabestrom des Symbol-Fensters (Typ V, kein Gegendruck): x_valid mit x_idx = Bin; alle
//           64 Bins muessen je Symbol geschrieben werden. Der Puffer darf beschrieben werden, solange
//           x_free = 1, d. h. ausser waehrend der Z-Bildung eines Auftrags (Zustaende S_LD..S_Z, etwa
//           170 Takte nach der Annahme). Das naechste Symbol kann also schon geladen werden, waehrend
//           das vorige korrigiert wird. x_valid bei x_free = 0 wird verworfen (err_x_busy, ein Takt).
//   job_*   Auftrag (VR), nachdem die 64 Bins geschrieben sind (job_valid darf mit dem letzten x_valid
//           zusammenfallen). job_ready = 1 nur im Ruhezustand und bei hold = 0.
//           job_ctx      Kontext 0..15
//           job_pilot    Symbol traegt Piloten
//           job_es       Blockexponent des Fensters (res_exp von hnap_rx_load)
//           job_soft_rst vor der Verarbeitung PN-Index = 0 und first_pilots = 0 (ctx.reset_soft)
//           job_pn_rst   vor der Verarbeitung PN-Index = 0 (ctx.reset_pn)
//           job_tag      wird mit den Zellen ausgegeben ({frame, sf, sym, ctx} o. ae.)
//   hold    von hnap_ctx_ram.lock: ein Mehrtakt-Vorgang (Anlegen, Binden) laeuft; kein neuer Auftrag.
//   ctx_claim = busy | job_valid an hnap_ctx_ram.eq_claim: der Entzerrer haelt einen Kontext in
//           Registern oder will gleich einen lesen; Anlegen, Binden, Soft-Reset warten so lange.
//   ctx_*   Tor A von hnap_ctx_ram (Wortbelegung dort), Leselatenz 1. Gelesen: R[0..39], DTHETA, P0,
//           P1, G0, G1, CNT, PILOT, REXP; am Ende zurueckgeschrieben: DTHETA, P0, P1, G0, G1, CNT, PILOT.
//   cor_*   Client-Port von hnap_cordic (Vektor- und Rotationsmodus), Kennung TAG; Ports wie das
//           Rechenwerk (ARCH §6.8 N3). cor_out_ready = 1, solange ein Ergebnis erwartet wird.
//   div_*   Client-Port von hnap_divu; DIV_FRAC = FRAC des angeschlossenen Dividierers (11..24):
//           div_in_n = 2^(34 - DIV_FRAC), d. h. 2^17 bei FRAC = 17 (gemeinsamer Dividierer, ARCH §6.8 N3)
//           bzw. 2^20 bei FRAC = 14; Quotient, Ueberlauf und damit ig sind in beiden Faellen gleich.
//   cell_*  Typ V, kein Gegendruck: je Symbol 64 Werte mit cell_valid, cell_bin = 0..63 aufsteigend
//           (Bins 20..43: 0), cell_i/q s16.13, cell_last bei Bin 63, cell_tag = job_tag (ARCH §6.8 N2).
//           Die Werte kommen mit Luecken (ein Traeger je Division), die NULL-Bins 20..43 in Folge.
//   done    ein Takt nach dem Zurueckschreiben des Kontexts; res_* (Pilot-Fit fuer TRACE) gelten ab done
//           bis zur naechsten Auftragsannahme: Zustand nach dem Symbol, res_corr = Reglerkorrektur dieses
//           Symbols (0 ohne Regler), res_p1raw = p1r des letzten Pilot-Symbols dieses Auftrags (sonst
//           unveraendert).
// Takte Auftragsannahme -> done: Messwerte in tb/ap26/RESULT.md (Grenze 3000). Ein Multiplizierer
// 25 x 18 (1 DSP48), Puffer 64 x 48 (X) und 64 x 48 (Z).
`timescale 1ns/1ps
`default_nettype none

module hnap_eq_track #(
    parameter             DIV_FRAC  = 17,                // FRAC des angeschlossenen hnap_divu (11..24)
    parameter             JTAGW     = 16,                // Breite von job_tag / cell_tag
    parameter             TAGW      = 4,                 // Breite der Kennung an cor_* / div_*
    parameter [TAGW-1:0]  TAG       = {TAGW{1'b0}},      // Kennung dieses Auftraggebers
    parameter             PN_FILE   = "pilot_pn.hex",    // rtl/rom/pilot_pn.hex
    parameter             FITW_FILE = "pilot_fit_w.hex"  // rtl/rom/pilot_fit_w.hex
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1
    // FFT-Ausgang des Symbol-Fensters
    input  wire                 x_valid,
    input  wire [5:0]           x_idx,
    input  wire signed [23:0]   x_re,
    input  wire signed [23:0]   x_im,
    output wire                 x_free,
    // Auftrag
    input  wire                 job_valid,
    output wire                 job_ready,
    input  wire [3:0]           job_ctx,
    input  wire                 job_pilot,
    input  wire [3:0]           job_es,
    input  wire                 job_soft_rst,
    input  wire                 job_pn_rst,
    input  wire [JTAGW-1:0]     job_tag,
    input  wire                 hold,
    output wire                 ctx_claim,
    output wire                 busy,
    output reg                  done,
    output reg                  err_x_busy,
    // Tor A von hnap_ctx_ram
    output reg                  ctx_en,
    output reg                  ctx_we,
    output wire [3:0]           ctx_ctx,
    output reg  [5:0]           ctx_idx,
    output reg  [35:0]          ctx_wdata,
    input  wire [35:0]          ctx_rdata,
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
    // Client-Port hnap_divu
    output wire                 div_in_valid,
    input  wire                 div_in_ready,
    output wire [23:0]          div_in_n,
    output wire [23:0]          div_in_d,
    output wire [TAGW-1:0]      div_in_tag,
    input  wire                 div_out_valid,
    output wire                 div_out_ready,
    input  wire [23:0]          div_out_q,
    input  wire                 div_out_ovf,
    // entzerrte Zellen
    output reg                  cell_valid,
    output reg  [5:0]           cell_bin,
    output reg  signed [15:0]   cell_i,
    output reg  signed [15:0]   cell_q,
    output reg                  cell_last,
    output wire [JTAGW-1:0]     cell_tag,
    // Pilot-Fit / Zustand nach dem Symbol (TRACE)
    output wire signed [23:0]   res_p0,
    output wire signed [23:0]   res_p1,
    output wire [23:0]          res_g0,
    output wire signed [27:0]   res_g1,
    output wire [31:0]          res_dtheta,
    output reg  signed [26:0]   res_corr,
    output wire signed [27:0]   res_p1raw
);
    // ------------------------------------------------------------ Konstanten
    localparam [4:0] S_IDLE  = 5'd0,
                     S_LD    = 5'd1,    // Kontextworte lesen
                     S_ZPRE  = 5'd2,    // X[k], R[0] lesen
                     S_Z     = 5'd3,    // 160 Produkte ausgeben
                     S_ZFL   = 5'd4,    // Rechenkette leeren
                     S_PRD   = 5'd5,    // Pilot: Z lesen
                     S_PREQ  = 5'd6,    // Pilot: CORDIC-Vektorauftrag bilden
                     S_PWAIT = 5'd7,    // Pilot: Ergebnis, entrollen
                     S_PM    = 5'd8,    // Pilot: 4 Produkte in die Summen
                     S_FIT   = 5'd9,    // Summe * RECIP (3 Teilprodukte), 4 Groessen
                     S_P1    = 5'd10,   // p1-Filter
                     S_REG   = 5'd11,   // CFO-Regler
                     S_UPD   = 5'd12,   // p0, p1, g0, g1 uebernehmen
                     S_CPRE  = 5'd13,   // Korrektur vorbereiten
                     S_C     = 5'd14,   // Korrektur: 40 Traeger
                     S_WB    = 5'd15,   // Kontext zurueckschreiben
                     S_DONE  = 5'd16;

    localparam [5:0] W_DTHETA = 6'd41,
                     W_P0     = 6'd43,
                     W_P1     = 6'd44,
                     W_G0     = 6'd45,
                     W_G1     = 6'd46,
                     W_CNT    = 6'd47,
                     W_PILOT  = 6'd48,
                     W_REXP   = 6'd49;

    localparam signed [17:0] ALPHA_NEW = 18'sd19661;    // 0,3 * 2^16
    localparam signed [17:0] ALPHA_OLD = 18'sd45875;    // 0,7 * 2^16
    localparam [16:0]        IG_MAX    = 17'h1FFFF;
    localparam [23:0]        DIV_N     = 24'd1 << (34 - DIV_FRAC);

    // ------------------------------------------------------------ ROMs
    reg [0:0]  pn_rom [0:254];          // [0:0]: Vivado lehnt $readmemh in 1-bit-Felder ohne Bereich ab
    reg [23:0] fitw_rom [0:8];
    initial begin
        $readmemh(PN_FILE, pn_rom);
        $readmemh(FITW_FILE, fitw_rom);
    end

    // ------------------------------------------------------------ Funktionen
    // Wortindex des k-ten gelesenen Kontextworts
    function [5:0] ld_word;
        input [3:0] k;
        begin
            case (k)
            4'd0:    ld_word = W_DTHETA;
            4'd1:    ld_word = W_P0;
            4'd2:    ld_word = W_P1;
            4'd3:    ld_word = W_G0;
            4'd4:    ld_word = W_G1;
            4'd5:    ld_word = W_CNT;
            4'd6:    ld_word = W_PILOT;
            default: ld_word = W_REXP;
            endcase
        end
    endfunction

    // Bin k des Traegers n = 0..39
    function [5:0] bin_of_n;
        input [5:0] n;
        begin
            bin_of_n = (n < 6'd20) ? (n + 6'd44) : (n - 6'd20);
        end
    endfunction

    function signed [23:0] neg_sat24;
        input signed [23:0] v;
        begin
            neg_sat24 = (v == 24'sh800000) ? 24'sh7FFFFF : -v;
        end
    endfunction

    // ------------------------------------------------------------ Register
    reg  [4:0]          ph_r;
    reg  [3:0]          jctx_r;
    reg                 jpilot_r;
    reg  [3:0]          jes_r;
    reg                 jsoft_r;
    reg                 jpnr_r;
    reg  [JTAGW-1:0]    jtag_r;

    // Kontextzustand des laufenden Symbols
    reg  [31:0]         dtheta_r;
    reg  signed [23:0]  p0_r;
    reg  signed [23:0]  p1_r;
    reg  [23:0]         g0_r;
    reg  signed [27:0]  g1_r;
    reg  [15:0]         nsym_r;
    reg  [15:0]         dcnt_r;
    reg  [7:0]          pn_r;
    reg                 fp_r;

    reg  [3:0]          lc_r;           // Lesezaehler Kontextworte 0..8
    reg  [2:0]          wc_r;           // Schreibzaehler 0..6
    reg  [3:0]          st_r;           // Schrittzaehler der Teilablaeufe

    // Schiebung der Z-Bildung
    reg                 sh_pos_r;       // Schiebung > 0 (nach rechts, mit Rundung)
    reg  [5:0]          shr_r;          // 1..44 (nur fuer die Rundungskonstante)
    reg  [6:0]          sha_r;          // sh + 23, begrenzt auf 0..67
    reg                 shl_big_r;      // Linksschiebung >= 24

    // gemeinsamer Multiplizierer 25 x 18
    reg  signed [24:0]  mul_a_r;
    reg  signed [17:0]  mul_b_r;
    reg  signed [42:0]  mul_m_r;
    reg  signed [42:0]  mul_p_r;

    // X- und Z-Puffer
    reg  [47:0]         xbuf [0:63];
    reg  [47:0]         zbuf [0:63];
    reg  [47:0]         xq_r;
    reg  [47:0]         zq_r;
    reg                 x_re_en;
    reg  [5:0]          x_raddr;
    reg                 z_re_en;
    reg  [5:0]          z_raddr;
    reg                 z_we;
    reg  [5:0]          z_waddr;
    reg  [47:0]         z_wdata;

    // Z-Bildung
    reg  [7:0]          zc_r;           // Ausgabezaehler 0..159
    reg  [2:0]          zv_r;           // Gueltigkeit in der Multipliziererkette
    reg  [1:0]          zp1_r, zp2_r, zp3_r;
    reg  signed [43:0]  zacc_r;
    reg                 za_v_r;         // zacc fertig (eine Komponente)
    reg                 za_im_r;
    reg  signed [44:0]  rs_sum_r;
    reg                 rs_v_r;
    reg                 rs_im_r;
    reg  signed [67:0]  sh68_r;
    reg                 sh_big_r;
    reg                 sh_neg_r;
    reg                 sh_v_r;
    reg                 sh_im_r;
    reg  signed [23:0]  zr_hold_r;
    reg  [5:0]          zw_n_r;

    // Pilot-Auswertung
    reg  [2:0]          pi_r;
    reg  signed [21:0]  y_r;
    reg  [24:0]         m_r;
    reg  signed [47:0]  facc0_r, facc1_r, facc2_r, facc3_r;
    reg  [1:0]          fq_r;
    reg  signed [67:0]  wide_r;
    reg  signed [23:0]  p0n_r;
    reg  signed [27:0]  p1raw_r;
    reg  [23:0]         g0n_r;
    reg  signed [27:0]  g1n_r;
    reg  signed [23:0]  p1n_r;

    // K = floor((262144 + 5 d) / (10 d)), rueckstellende Division, 20 Schritte
    reg                 kd_run_r;
    reg  [4:0]          kd_cnt_r;
    reg  [19:0]         kd_num_r;
    reg  [19:0]         kd_den_r;
    reg  [19:0]         kd_rem_r;
    reg  [14:0]         kd_q_r;

    // Rechenwerk-Handshake
    reg                 cor_pend_r;     // Auftrag liegt an cor_in_* an
    reg                 cor_wait_r;     // Auftrag angenommen, Ergebnis erwartet
    reg                 div_pend_r;
    reg                 div_wait_r;
    reg                 cor_mode_r;
    reg  signed [23:0]  cor_x_r, cor_y_r;
    reg  signed [17:0]  cor_ang_r;
    reg  [23:0]         div_d_r;

    // Korrektur
    reg  [5:0]          cjp_r;          // naechster vorzubereitender Traeger 0..40 (Bin-Folge)
    reg                 pst_r;
    reg  signed [29:0]  tp_r;           // p1 * fx
    reg  signed [33:0]  tg_r;           // g1 * fx
    reg  signed [17:0]  th_r;
    reg  signed [34:0]  gpre_r;
    reg                 nx_valid_r;
    reg  signed [23:0]  nx_x_r, nx_y_r;
    reg  signed [17:0]  nx_ang_r;
    reg  [23:0]         nx_g_r;
    reg  [5:0]          nx_bin_r;
    reg                 inflight_r;     // Traeger ausgegeben, Ergebnisse noch nicht vollstaendig
    reg  [5:0]          fl_bin_r;       // Bin des laufenden Traegers
    reg                 cor_got_r;
    reg                 div_got_r;
    reg  [2:0]          bst_r;          // Ausgabestufe
    reg  signed [24:0]  bx_r, by_r;
    reg  [16:0]         big_r;
    reg  [5:0]          bbin_r;
    reg  [5:0]          zcell_r;
    reg                 c_done_r;

    // ------------------------------------------------------------ kombinatorische Hilfsgroessen
    wire signed [23:0] xq_re = xq_r[47:24];
    wire signed [23:0] xq_im = xq_r[23:0];
    wire signed [17:0] rq_re = ctx_rdata[35:18];
    wire signed [17:0] rq_im = ctx_rdata[17:0];
    wire signed [23:0] zq_re = zq_r[47:24];
    wire signed [23:0] zq_im = zq_r[23:0];

    // Schiebung sh = 20 + e_s - rexp (s9, -43 .. 98) aus dem eben gelesenen REXP-Wort
    wire signed [6:0]  rexp_ld = ctx_rdata[6:0];
    wire signed [8:0]  sh_w    = 9'sd20 + $signed({5'd0, jes_r}) - {{2{rexp_ld[6]}}, rexp_ld};

    // Rundung und Schiebung der Z-Bildung: ein arithmetischer Rechtsschieber fuer beide Richtungen,
    // ({v, 23'b0} >>> (sh + 23)) = v >> sh fuer sh > 0 bzw. v << -sh fuer -23 <= sh <= 0 (exakt, 68 bit).
    // sh > 44 wird auf 44 begrenzt (|v| < 2^43: Ergebnis 0 wie mit der vollen Schiebung).
    wire [5:0]         shr_m1  = shr_r - 6'd1;
    wire signed [44:0] rs_rnd  = sh_pos_r ? $signed(45'd1 << shr_m1) : 45'sd0;
    wire signed [67:0] rs_ext  = {rs_sum_r, 23'd0};
    wire signed [67:0] rs_sh   = rs_ext >>> sha_r;
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt: [6:0] im Bereich -23 <= sh <= 44
    wire signed [8:0]  sha_w   = sh_w + 9'sd23;
    /* verilator lint_on UNUSEDSIGNAL */
    wire               sh_fit  = (sh68_r[67:23] == 45'd0) || (sh68_r[67:23] == {45{1'b1}});
    wire signed [23:0] z_sat   = (sh_big_r || !sh_fit) ? (sh_neg_r ? 24'sh800000 : 24'sh7FFFFF)
                                                       : sh68_r[23:0];

    // Pilot
    wire [5:0]         pil_n   = {1'b0, pi_r, 2'b00} + {3'd0, pi_r} + 6'd2;      // 2 + 5 i
    wire [0:0]         pn_word = pn_rom[pn_r];
    wire               pn_bit  = pn_word[0];
    wire [23:0]        fitw    = fitw_rom[{1'b0, pi_r}];
    wire signed [17:0] w0_s    = {6'd0, fitw[23:12]};
    wire signed [17:0] w1_s    = {{6{fitw[11]}}, fitw[11:0]};
    wire [23:0]        recip_w = fitw_rom[4'd8];
    wire signed [17:0] ph_diff = cor_out_phase - y_r[17:0];
    wire signed [21:0] y_new   = (pi_r == 3'd0) ? {{4{cor_out_phase[17]}}, cor_out_phase}
                                                : (y_r + {{4{ph_diff[17]}}, ph_diff});
    // Summenregister rotieren: in S_PM wird immer facc0 + Produkt nach facc3 geschoben, in S_FIT ist die
    // aktuelle Summe immer facc0 (ein Addierer, kein Auswahlmultiplexer)
    wire signed [47:0] fsel    = facc0_r;
    wire signed [67:0] mulp_x  = {{25{mul_p_r[42]}}, mul_p_r};
    // gemeinsamer 68-bit-Addierer fuer Geradenfit und p1-Filter: erster Schritt Rundung + Produkt, danach
    // Summe + Produkt (in S_FIT um 17 bzw. 34 bit verschoben)
    wire               w_first = (st_r == 4'd3);
    wire signed [67:0] w_rnd   = (ph_r == S_P1) ? 68'sd32768 : (fq_r == 2'd2) ? 68'sd2147483648 : 68'sd33554432;
    wire signed [67:0] w_add   = (ph_r == S_FIT && st_r == 4'd4) ? (mulp_x <<< 17) :
                                 (ph_r == S_FIT && st_r == 4'd5) ? (mulp_x <<< 34) : mulp_x;
    wire signed [67:0] w_sum   = (w_first ? w_rnd : wide_r) + w_add;
    wire signed [47:0] mulp_48 = {{5{mul_p_r[42]}}, mul_p_r};
    wire signed [23:0] dphi    = p0n_r - p0_r;
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt: (Summe + Rundung) >> n
    wire signed [43:0] corr_s  = {mul_p_r[42], mul_p_r} + 44'sd32768;
    wire signed [43:0] cell_s  = {mul_p_r[42], mul_p_r} + 44'sd1048576;
    /* verilator lint_on UNUSEDSIGNAL */
    wire signed [26:0] corr_w  = corr_s[42:16];
    // Zelle = sat16((x * ig + 2^20) >> 21)
    wire signed [22:0] cell_t  = cell_s[43:21];
    wire signed [15:0] cell_w  = (cell_t > 23'sd32767)  ? 16'sh7FFF :
                                 (cell_t < -23'sd32768) ? 16'sh8000 : cell_t[15:0];

    // K-Dividierer
    wire [20:0]        kd_sh   = {kd_rem_r, kd_num_r[19]};
    wire               kd_ge   = (kd_sh >= {1'b0, kd_den_r});
    wire [19:0]        kd_sub  = kd_sh[19:0] - kd_den_r;
    wire [19:0]        d5      = {2'd0, dcnt_r, 2'd0} + {4'd0, dcnt_r};          // 5 d
    wire [19:0]        d10     = {d5[18:0], 1'b0};                               // 10 d

    // Korrektur: Traeger j der Bin-Folge -> n, Bin
    wire [5:0]         cj_n    = (cjp_r < 6'd20) ? (cjp_r + 6'd20) : (cjp_r - 6'd20);
    wire [5:0]         cj_bin  = (cjp_r < 6'd20) ? cjp_r : (cjp_r + 6'd24);
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt: (Summe + 32) >> 6
    wire signed [29:0] th_sum  = {{6{p0_r[23]}}, p0_r} + tp_r + 30'sd32;
    wire signed [33:0] tg_rnd  = tg_r + 34'sd32;
    /* verilator lint_on UNUSEDSIGNAL */
    wire signed [34:0] g_sum   = $signed({11'd0, g0_r}) + {{7{tg_rnd[33]}}, tg_rnd[33:6]};
    wire [23:0]        g_clamp = (gpre_r < 35'sd1) ? 24'd1 :
                                 (gpre_r > 35'sd16777215) ? 24'hFFFFFF : gpre_r[23:0];
    wire signed [29:0] p1_x    = {{6{p1_r[23]}}, p1_r};
    wire signed [33:0] g1_x    = {{6{g1_r[27]}}, g1_r};
    wire [16:0]        ig_w    = (div_out_ovf || (div_out_q[23:17] != 7'd0)) ? IG_MAX : div_out_q[16:0];
    wire               cor_take = cor_wait_r && cor_out_valid;
    wire               div_take = div_wait_r && div_out_valid;
    wire               c_move   = (ph_r == S_C) && inflight_r && cor_got_r && div_got_r && (bst_r == 3'd0);

    // ------------------------------------------------------------ Ausgaenge
    assign x_free        = !((ph_r == S_LD) || (ph_r == S_ZPRE) || (ph_r == S_Z));
    assign job_ready     = (ph_r == S_IDLE) && !hold;
    assign busy          = (ph_r != S_IDLE);
    assign ctx_claim     = (ph_r != S_IDLE) || job_valid;
    assign ctx_ctx       = jctx_r;
    assign cell_tag      = jtag_r;
    assign cor_in_valid  = cor_pend_r;
    assign cor_in_mode   = cor_mode_r;
    assign cor_in_x      = cor_x_r;
    assign cor_in_y      = cor_y_r;
    assign cor_in_angle  = cor_ang_r;
    assign cor_in_tag    = TAG;
    assign cor_out_ready = cor_wait_r;
    assign div_in_valid  = div_pend_r;
    assign div_in_n      = DIV_N;
    assign div_in_d      = div_d_r;
    assign div_in_tag    = TAG;
    assign div_out_ready = div_wait_r;
    assign res_p0        = p0_r;
    assign res_p1        = p1_r;
    assign res_g0        = g0_r;
    assign res_g1        = g1_r;
    assign res_dtheta    = dtheta_r;
    assign res_p1raw     = p1raw_r;

    // ------------------------------------------------------------ Tor A des Kontext-RAM
    reg [35:0] wb_word;
    reg [5:0]  wb_idx;
    always @* begin
        case (wc_r)
        3'd0:    begin wb_idx = W_DTHETA; wb_word = {4'd0, dtheta_r}; end
        3'd1:    begin wb_idx = W_P0;     wb_word = {{12{p0_r[23]}}, p0_r}; end
        3'd2:    begin wb_idx = W_P1;     wb_word = {{12{p1_r[23]}}, p1_r}; end
        3'd3:    begin wb_idx = W_G0;     wb_word = {12'd0, g0_r}; end
        3'd4:    begin wb_idx = W_G1;     wb_word = {{8{g1_r[27]}}, g1_r}; end
        3'd5:    begin wb_idx = W_CNT;    wb_word = {4'd0, dcnt_r, nsym_r}; end
        default: begin wb_idx = W_PILOT;  wb_word = {27'd0, fp_r, pn_r}; end
        endcase
    end

    wire z_issue_rd = (ph_r == S_Z) && (zc_r[1:0] == 2'd3) && (zc_r != 8'd159);
    always @* begin
        ctx_en    = 1'b0;
        ctx_we    = 1'b0;
        ctx_idx   = 6'd0;
        ctx_wdata = wb_word;
        x_re_en   = 1'b0;
        x_raddr   = 6'd0;
        case (ph_r)
        S_LD: begin
            ctx_en  = (lc_r < 4'd8);
            ctx_idx = ld_word(lc_r);
        end
        S_ZPRE: begin
            ctx_en  = 1'b1;
            ctx_idx = 6'd0;
            x_re_en = 1'b1;
            x_raddr = bin_of_n(6'd0);
        end
        S_Z: begin
            ctx_en  = z_issue_rd;
            ctx_idx = zc_r[7:2] + 6'd1;
            x_re_en = z_issue_rd;
            x_raddr = bin_of_n(zc_r[7:2] + 6'd1);
        end
        S_WB: begin
            ctx_en  = 1'b1;
            ctx_we  = 1'b1;
            ctx_idx = wb_idx;
        end
        default: ;
        endcase
    end

    // Leseadresse des Z-Puffers
    always @* begin
        z_re_en = 1'b0;
        z_raddr = 6'd0;
        if (ph_r == S_PRD) begin
            z_re_en = 1'b1;
            z_raddr = pil_n;
        end else if (ph_r == S_C && !pst_r && !nx_valid_r && cjp_r != 6'd40) begin
            z_re_en = 1'b1;
            z_raddr = cj_n;
        end
    end

    // ------------------------------------------------------------ Puffer
    always @(posedge clk) begin
        if (x_valid && x_free)
            xbuf[x_idx] <= {x_re, x_im};
        if (x_re_en)
            xq_r <= xbuf[x_raddr];
    end

    always @(posedge clk) begin
        if (z_we)
            zbuf[z_waddr] <= z_wdata;
        if (z_re_en)
            zq_r <= zbuf[z_raddr];
    end

    always @* begin
        z_we    = sh_v_r && sh_im_r;
        z_waddr = zw_n_r;
        z_wdata = {zr_hold_r, z_sat};
    end

    // ------------------------------------------------------------ Multiplizierer
    always @(posedge clk) begin
        mul_m_r <= mul_a_r * mul_b_r;
        mul_p_r <= mul_m_r;
    end

    // ------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        done        <= 1'b0;
        err_x_busy  <= x_valid && !x_free;
        cell_valid  <= 1'b0;
        cell_last   <= 1'b0;

        // --- Handshake der Rechenwerke
        if (cor_pend_r && cor_in_ready) begin
            cor_pend_r <= 1'b0;
            cor_wait_r <= 1'b1;
        end
        if (cor_take)
            cor_wait_r <= 1'b0;
        if (div_pend_r && div_in_ready) begin
            div_pend_r <= 1'b0;
            div_wait_r <= 1'b1;
        end
        if (div_take)
            div_wait_r <= 1'b0;

        // --- K-Dividierer
        if (kd_run_r) begin
            kd_rem_r <= kd_ge ? kd_sub : kd_sh[19:0];
            kd_q_r   <= {kd_q_r[13:0], kd_ge};
            kd_num_r <= {kd_num_r[18:0], 1'b0};
            kd_cnt_r <= kd_cnt_r - 5'd1;
            if (kd_cnt_r == 5'd0)
                kd_run_r <= 1'b0;
        end

        // --- Rechenkette der Z-Bildung (laeuft in S_Z und S_ZFL)
        zv_r  <= {zv_r[1:0], (ph_r == S_Z)};
        zp1_r <= zc_r[1:0];
        zp2_r <= zp1_r;
        zp3_r <= zp2_r;
        za_v_r <= 1'b0;
        if (zv_r[2]) begin
            case (zp3_r)
            2'd0: zacc_r <= {mul_p_r[42], mul_p_r};                                    // a c
            2'd1: begin zacc_r <= zacc_r - {mul_p_r[42], mul_p_r}; za_v_r <= 1'b1; za_im_r <= 1'b0; end
            2'd2: zacc_r <= {mul_p_r[42], mul_p_r};                                    // a d
            default: begin zacc_r <= zacc_r + {mul_p_r[42], mul_p_r}; za_v_r <= 1'b1; za_im_r <= 1'b1; end
            endcase
        end
        rs_v_r  <= za_v_r;
        rs_im_r <= za_im_r;
        if (za_v_r)
            rs_sum_r <= {zacc_r[43], zacc_r} + rs_rnd;
        sh_v_r  <= rs_v_r;
        sh_im_r <= rs_im_r;
        if (rs_v_r) begin
            sh68_r   <= rs_sh;
            sh_big_r <= shl_big_r && (rs_sum_r != 45'sd0);
            sh_neg_r <= rs_sum_r[44];
        end
        if (sh_v_r) begin
            if (sh_im_r)
                zw_n_r <= zw_n_r + 6'd1;
            else
                zr_hold_r <= z_sat;
        end

        case (ph_r)
        // ------------------------------------------------ Ruhe
        S_IDLE: begin
            if (job_valid && !hold) begin
                jctx_r   <= job_ctx;
                jpilot_r <= job_pilot;
                jes_r    <= job_es;
                jsoft_r  <= job_soft_rst;
                jpnr_r   <= job_pn_rst;
                jtag_r   <= job_tag;
                lc_r     <= 4'd0;
                res_corr <= 27'sd0;
                ph_r     <= S_LD;
            end
        end
        // ------------------------------------------------ Kontext lesen
        S_LD: begin
            lc_r <= lc_r + 4'd1;
            case (lc_r)
            4'd1: dtheta_r <= ctx_rdata[31:0];
            4'd2: p0_r     <= ctx_rdata[23:0];
            4'd3: p1_r     <= ctx_rdata[23:0];
            4'd4: g0_r     <= ctx_rdata[23:0];
            4'd5: g1_r     <= ctx_rdata[27:0];
            4'd6: begin
                nsym_r <= ctx_rdata[15:0];
                dcnt_r <= ctx_rdata[31:16];
            end
            4'd7: begin
                pn_r <= (jsoft_r || jpnr_r) ? 8'd0 : ctx_rdata[7:0];
                fp_r <= jsoft_r ? 1'b0 : ctx_rdata[8];
                // K-Division starten (dcnt steht seit dem Vortakt)
                kd_num_r <= 20'd262144 + d5;
                kd_den_r <= d10;
                kd_rem_r <= 20'd0;
                kd_q_r   <= 15'd0;
                kd_cnt_r <= 5'd19;
                kd_run_r <= 1'b1;
            end
            4'd8: begin
                sh_pos_r  <= (sh_w > 9'sd0);
                shr_r     <= (sh_w > 9'sd44) ? 6'd44 : sh_w[5:0];
                sha_r     <= (sh_w > 9'sd44) ? 7'd67 : (sh_w < -9'sd23) ? 7'd0 : sha_w[6:0];
                shl_big_r <= (sh_w < -9'sd23);
                zw_n_r    <= 6'd0;
                ph_r      <= S_ZPRE;
            end
            default: ;
            endcase
        end
        // ------------------------------------------------ Z = X * R
        S_ZPRE: begin
            zc_r <= 8'd0;
            ph_r <= S_Z;
        end
        S_Z: begin
            case (zc_r[1:0])
            2'd0: begin mul_a_r <= {xq_re[23], xq_re}; mul_b_r <= rq_re; end
            2'd1: begin mul_a_r <= {xq_im[23], xq_im}; mul_b_r <= rq_im; end
            2'd2: begin mul_a_r <= {xq_re[23], xq_re}; mul_b_r <= rq_im; end
            default: begin mul_a_r <= {xq_im[23], xq_im}; mul_b_r <= rq_re; end
            endcase
            zc_r <= zc_r + 8'd1;
            if (zc_r == 8'd159)
                ph_r <= S_ZFL;
        end
        S_ZFL: begin
            if (sh_v_r && sh_im_r && zw_n_r == 6'd39) begin
                pi_r    <= 3'd0;
                facc0_r <= 48'sd0;
                facc1_r <= 48'sd0;
                facc2_r <= 48'sd0;
                facc3_r <= 48'sd0;
                ph_r    <= jpilot_r ? S_PRD : S_CPRE;
            end
        end
        // ------------------------------------------------ Piloten
        S_PRD: ph_r <= S_PREQ;
        S_PREQ: begin
            cor_x_r    <= pn_bit ? zq_re : neg_sat24(zq_re);
            cor_y_r    <= pn_bit ? zq_im : neg_sat24(zq_im);
            cor_ang_r  <= 18'sd0;
            cor_mode_r <= 1'b0;
            cor_pend_r <= 1'b1;
            pn_r       <= (pn_r == 8'd254) ? 8'd0 : (pn_r + 8'd1);
            ph_r       <= S_PWAIT;
        end
        S_PWAIT: begin
            if (cor_take) begin
                y_r  <= y_new;
                m_r  <= cor_out_mag;
                st_r <= 4'd0;
                ph_r <= S_PM;
            end
        end
        S_PM: begin
            st_r <= st_r + 4'd1;
            case (st_r)
            4'd0: begin mul_a_r <= {{3{y_r[21]}}, y_r}; mul_b_r <= w0_s; end
            4'd1: begin mul_a_r <= {{3{y_r[21]}}, y_r}; mul_b_r <= w1_s; end
            4'd2: begin mul_a_r <= $signed(m_r);        mul_b_r <= w0_s; end
            4'd3: begin mul_a_r <= $signed(m_r);        mul_b_r <= w1_s; end
            default: ;
            endcase
            if (st_r >= 4'd3) begin                    // Produkte 0..3 nach facc0..3 (rotierend)
                facc0_r <= facc1_r;
                facc1_r <= facc2_r;
                facc2_r <= facc3_r;
                facc3_r <= facc0_r + mulp_48;
            end
            if (st_r == 4'd6) begin
                st_r    <= 4'd0;
                if (pi_r == 3'd7) begin
                    fq_r <= 2'd0;
                    ph_r <= S_FIT;
                end else begin
                    pi_r <= pi_r + 3'd1;
                    ph_r <= S_PRD;
                end
            end
        end
        // ------------------------------------------------ Geradenfit: Summe * RECIP
        S_FIT: begin
            st_r <= st_r + 4'd1;
            case (st_r)
            4'd0: begin mul_a_r <= $signed({1'b0, recip_w}); mul_b_r <= $signed({1'b0, fsel[16:0]}); end
            4'd1: mul_b_r <= $signed({1'b0, fsel[33:17]});
            4'd2: mul_b_r <= {{4{fsel[47]}}, fsel[47:34]};
            4'd3, 4'd4, 4'd5: wide_r <= w_sum;
            4'd6: begin
                facc0_r <= facc1_r;                    // naechste Summe nach facc0
                facc1_r <= facc2_r;
                facc2_r <= facc3_r;
                facc3_r <= facc0_r;
                case (fq_r)
                2'd0: p0n_r   <= wide_r[49:26];
                2'd1: p1raw_r <= wide_r[53:26];
                2'd2: g0n_r   <= wide_r[55:32];
                default: g1n_r <= wide_r[53:26];
                endcase
                st_r <= 4'd0;
                fq_r <= fq_r + 2'd1;
                if (fq_r == 2'd3)
                    ph_r <= S_P1;
            end
            default: ;
            endcase
        end
        // ------------------------------------------------ p1 = 0,3 neu + 0,7 alt
        S_P1: begin
            st_r <= st_r + 4'd1;
            case (st_r)
            4'd0: begin mul_a_r <= p1raw_r[24:0];           mul_b_r <= ALPHA_NEW; end
            4'd1: begin mul_a_r <= {p1_r[23], p1_r};        mul_b_r <= ALPHA_OLD; end
            4'd3, 4'd4: wide_r <= w_sum;
            4'd5: begin
                p1n_r <= wide_r[39:16];
                st_r  <= 4'd0;
                ph_r  <= fp_r ? S_REG : S_UPD;
            end
            default: ;
            endcase
        end
        // ------------------------------------------------ CFO-Regler
        S_REG: begin
            if (!kd_run_r) begin
                st_r <= st_r + 4'd1;
                case (st_r)
                4'd0: begin mul_a_r <= {dphi[23], dphi}; mul_b_r <= $signed({3'd0, kd_q_r}); end
                4'd3: begin
                    res_corr <= corr_w;
                    dtheta_r <= dtheta_r + {{5{corr_w[26]}}, corr_w};
                    st_r     <= 4'd0;
                    ph_r     <= S_UPD;
                end
                default: ;
                endcase
            end
        end
        S_UPD: begin
            p0_r <= p0n_r;
            p1_r <= p1n_r;
            g0_r <= g0n_r;
            g1_r <= g1n_r;
            fp_r <= 1'b1;
            ph_r <= S_CPRE;
        end
        // ------------------------------------------------ Korrektur
        S_CPRE: begin
            tp_r       <= 30'sd0;
            tg_r       <= 34'sd0;
            cjp_r      <= 6'd0;
            pst_r      <= 1'b0;
            nx_valid_r <= 1'b0;
            inflight_r <= 1'b0;
            cor_got_r  <= 1'b0;
            div_got_r  <= 1'b0;
            bst_r      <= 3'd0;
            c_done_r   <= 1'b0;
            ph_r       <= S_C;
        end
        S_C: begin
            // Vorbereitung des naechsten Traegers
            if (!pst_r) begin
                if (!nx_valid_r && cjp_r != 6'd40) begin
                    th_r   <= th_sum[23:6];
                    gpre_r <= g_sum;
                    pst_r  <= 1'b1;
                end
            end else begin
                nx_x_r     <= zq_re;
                nx_y_r     <= zq_im;
                nx_ang_r   <= -th_r;
                nx_g_r     <= g_clamp;
                nx_bin_r   <= cj_bin;
                nx_valid_r <= 1'b1;
                cjp_r      <= cjp_r + 6'd1;
                if (cjp_r == 6'd19) begin
                    tp_r <= -((p1_x <<< 4) + (p1_x <<< 2));
                    tg_r <= -((g1_x <<< 4) + (g1_x <<< 2));
                end else begin
                    tp_r <= tp_r + p1_x;
                    tg_r <= tg_r + g1_x;
                end
                pst_r <= 1'b0;
            end

            // Ergebnisse abnehmen, sobald sie anliegen
            if (cor_take) begin
                bx_r      <= cor_out_xr;
                by_r      <= cor_out_yr;
                cor_got_r <= 1'b1;
            end
            if (div_take) begin
                big_r     <= ig_w;
                div_got_r <= 1'b1;
            end

            // beide Ergebnisse da: in die Ausgabestufe
            if (c_move) begin
                bbin_r     <= fl_bin_r;
                bst_r      <= 3'd1;
                cor_got_r  <= 1'b0;
                div_got_r  <= 1'b0;
                inflight_r <= 1'b0;
            end

            // Auftraege an CORDIC und Dividierer (naechster Traeger)
            if (nx_valid_r && (!inflight_r || c_move)) begin
                cor_x_r    <= nx_x_r;
                cor_y_r    <= nx_y_r;
                cor_ang_r  <= nx_ang_r;
                cor_mode_r <= 1'b1;
                cor_pend_r <= 1'b1;
                div_d_r    <= nx_g_r;
                div_pend_r <= 1'b1;
                fl_bin_r   <= nx_bin_r;
                inflight_r <= 1'b1;
                nx_valid_r <= 1'b0;
            end

            // Ausgabestufe
            case (bst_r)
            3'd1: begin mul_a_r <= bx_r; mul_b_r <= $signed({1'b0, big_r}); bst_r <= 3'd2; end
            3'd2: begin mul_a_r <= by_r; mul_b_r <= $signed({1'b0, big_r}); bst_r <= 3'd3; end
            3'd3: bst_r <= 3'd4;
            3'd4: begin cell_i <= cell_w; bst_r <= 3'd5; end
            3'd5: begin
                cell_q     <= cell_w;
                cell_bin   <= bbin_r;
                cell_valid <= 1'b1;
                cell_last  <= (bbin_r == 6'd63);
                if (bbin_r == 6'd19) begin
                    zcell_r <= 6'd20;
                    bst_r   <= 3'd6;
                end else begin
                    bst_r    <= 3'd0;
                    c_done_r <= (bbin_r == 6'd63);
                end
            end
            3'd6: begin
                cell_i     <= 16'sd0;
                cell_q     <= 16'sd0;
                cell_bin   <= zcell_r;
                cell_valid <= 1'b1;
                zcell_r    <= zcell_r + 6'd1;
                if (zcell_r == 6'd43)
                    bst_r <= 3'd0;
            end
            default: ;
            endcase

            if (c_done_r) begin
                // Zaehler nach dem Symbol
                nsym_r <= nsym_r + 16'd1;
                dcnt_r <= jpilot_r ? 16'd1 : ((dcnt_r == 16'hFFFF) ? 16'hFFFF : (dcnt_r + 16'd1));
                wc_r   <= 3'd0;
                ph_r   <= S_WB;
            end
        end
        // ------------------------------------------------ Kontext zurueckschreiben
        S_WB: begin
            wc_r <= wc_r + 3'd1;
            if (wc_r == 3'd6)
                ph_r <= S_DONE;
        end
        S_DONE: begin
            done <= 1'b1;
            ph_r <= S_IDLE;
        end
        default: ph_r <= S_IDLE;
        endcase

        if (rst) begin
            ph_r       <= S_IDLE;
            done       <= 1'b0;
            err_x_busy <= 1'b0;
            cell_valid <= 1'b0;
            cell_last  <= 1'b0;
            cor_pend_r <= 1'b0;
            cor_wait_r <= 1'b0;
            div_pend_r <= 1'b0;
            div_wait_r <= 1'b0;
            kd_run_r   <= 1'b0;
            zv_r       <= 3'd0;
            za_v_r     <= 1'b0;
            rs_v_r     <= 1'b0;
            sh_v_r     <= 1'b0;
            res_corr   <= 27'sd0;
            p1raw_r    <= 28'sd0;
        end
    end
endmodule

`default_nettype wire
