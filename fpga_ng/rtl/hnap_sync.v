// hnap_sync.v - Synchronisation SEEKPLCP -> S0a -> S0b -> S1 -> RXSYMBOLS (AP-24, ARCH §5.4/§6.5)
//
// Bitgenaue Nachbildung von model/hnap_fxp/sync.py (normativ, AP-M3; docs/abweichungen/apm3.md §3/§4),
// Vorlage L/src/multichannel/src/ofdmframesync.c:580-874. Retrospektive Verarbeitung (ARCH §5.4): jede
// Auswertung ist durch ihren Abtastindex n bestimmt (Model: Sync.step(n) nach dem Schreiben des
// Abtastwerts n). Das Modul fuehrt den Index der naechsten Auswertung, wartet, bis dieser Abtastwert im
// Ringpuffer steht (rb_t_wr), und rechnet dann - beliebig viele Takte spaeter, solange das Fenster noch
// im Ring steht (Lader: res_ok). Es hat deshalb keinen Abtasttakt-Eingang; der Bezug zum Abtastraster
// ist allein rb_t_wr von hnap_rx_ringbuf (= t_abs + 1 des letzten Schreibens, Abtasttakt tb_stb).
// Ein Abtastwert n gilt als geschrieben, wenn rb_t_wr - 1 - n als s32 >= 0 ist und rb_t_wr != 0 (nach dem
// Reset des Ringpuffers steht rb_t_wr bis zum ersten Schreiben auf 0 - unabhaengig vom Stand von t_abs).
//
// Steuerung (Indizes 32 bit = untere 32 bit von t_abs, ARCH §6.8 N5):
//   start (Puls), start_n  = ofdmframesync_reset: Zustand SEEK, Versuchszaehler 0, Frequenzwort 0; E0
//                            bleibt. Erste SEEK-Auswertung beim Index start_n, danach im 64er-Raster.
//                            Das Fenster start_n-63 ... start_n muss seit dem Reset geschrieben sein.
//                            UE nach Reset: start_n = erster Abtastindex + 63. UE-Re-Sync nach (sf 0,
//                            sym 47) mit Fensterende n: start_n = n + 1 (Timer der Referenz steht auf 68).
//                            BS-RA-Fenster mit Symbolbeginn b von (sf 0, sym 48): start_n = b + 63.
//   lim_en, lim_n          (mit start uebernommen): Auswertungen mit Index > lim_n finden nicht statt;
//                            das Modul geht in Ruhe (BS: lim_n = b + 16*68 - 1 = Ende von sym 63).
//   cfo_filt_en, cfo_prev  (mit start uebernommen): UE ab dem zweiten Sync, cfo_prev = Frequenzwort des
//                            Kontexts beim Re-Sync. cfo = prev + (((neu - prev) * 13107 + 2^13) >> 14).
//   stop (Puls)            Suche beenden.
//   start/stop waehrend einer laufenden Auswertung: sie laeuft zu Ende, ihr Ergebnis wird verworfen (kein
//   Ereignis, keine Zustandsaenderung), danach gilt der neue Auftrag. Ein Puls geht nie verloren.
//   thr_det, thr_sync      lineare Schwellen u21.16 (Vorgabe THR_DET = 1 468 006 = 22,4; THR_SYNC =
//                            1 258 291 = 19,2), wirken ab der naechsten Auswertung (ARCH §17 W3).
//
// Auswertungen (Model sync.py):
//   SEEK  n: P ueber gerade Bins (S0), E0 = E; Detektion |P| > thr_det * E (ganzzahlig exakt ueber
//            CORDIC-Mantisse/Exponent); E = 0 (digitale Stille): keine Detektion.
//            -> Detektion: S0a bei n + 1; sonst naechste SEEK-Auswertung bei n + 64.
//   S0a   n: P_a; S0b bei n + 32.
//   S0b   n: P_b; tau' aus arg(P_a + P_b): dtau = sgn((|phase| + 4096) >> 13), Sonderregel phase = -2^17
//            und Im >= 0 -> +16; Timer = 68 - dtau. CFO aus den Rohwerten n-67 ... n-4: t0 exakt,
//            Mantisse s24, Grobphase per CORDIC, 6 Quadrierstufen, Feinphase per CORDIC,
//            dtheta = (phk + (m << 18)) << 3. NCO-Phase 0 fuer den Abtastwert n + 1.
//            Erster S1-Versuch bei n + Timer.
//   S1    n: Q ueber das ab n_s0b + 1 gemischte Fenster; Akquisition bei |Q| > thr_sync * E0 und
//            |arg Q| <= 13107; sonst naechster Versuch bei n + 32; nach dem 16. Fehlversuch Reset,
//            die naechste SEEK-Auswertung folgt trotzdem bei n + 32 (ofdmframesync.c:865-873).
//   Akquisition: acq (Puls, zusammen mit dem S1-Ereignis) mit acq_n = s, cfo (gefiltert, wenn
//            cfo_filt_en), cfo_coarse, rssi_e (= E0 ungeschoben, ARCH §6.8 N6), acq_theta (NCO-Phase fuer
//            den Abtastwert s + 1 mit cfo_coarse), acq_exp (Blockexponent des S1-Fensters); danach Ruhe
//            bis zum naechsten start. Das FFT-Ergebnis X des angenommenen S1-Fensters (s24, wahrer Wert
//            X / 2^acq_exp) ist ab acq bis zum naechsten start ueber x_rd_addr -> x_rd_re/x_rd_im
//            (Latenz 1 Takt, natuerliche Bin-Folge) lesbar (Eingang von hnap_chest, AP-25).
//
// Rechenwerke werden nicht instanziiert (ARCH §6.8 N3/N4): Client-Ports fuer hnap_rx_load (+ dessen
// Rohausgabe), den Ausgabestrom von hnap_fft64 (DW = 24) und hnap_cordic (nur Vektormodus, Kennung
// COR_TAG). Ein Auftrag zur Zeit; nie Lader und CORDIC gleichzeitig. Der Arbiter (AP-27) muss dem Modul
// nur dessen eigene Ergebnisse zustellen und Lader + FFT bis fft_done (bzw. Lader bis done bei
// ld_job_fft = 0) fuer dieses Modul reservieren.
//
// Rechenweg: FFT- bzw. Rohfenster in einen 64 x 48-bit-Puffer, danach seriell auf einem Multiplizierer
// (s34 x s25, zwei Registerstufen) exakt akkumuliert (s60); Mantisse durch Schieben; Schwellenvergleich
// mag_m * 2^k > thr * E ganzzahlig exakt durch Linksschieben der kleineren Seite mit Ueberlauferkennung.
//
// Ereignisport (ev_*, ein Takt je Auswertung): Vergleich mit dem Model (f0_events.txt), Debug/TRACE.
`timescale 1ns/1ps
`default_nettype none

module hnap_sync #(
    parameter TAGW    = 4,                  // Breite der CORDIC-Kennung (hnap_cordic.TAGW)
    parameter COR_TAG = 0,                  // eigene Kennung an cor_in_tag
    parameter S0_FILE = "s0_sign.hex",      // $readmemh, 64 x 2 bit (bit1 = belegt, bit0 = negativ)
    parameter S1_FILE = "s1_sign.hex",      // $readmemh, 64 x 2 bit
    parameter W_FILE  = "s0_weight.hex"     // $readmemh, 32 x 18 bit (u18.14)
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1
    // Steuerung
    input  wire                 start,          // Puls: Suche (neu) beginnen
    input  wire [31:0]          start_n,        // Index der ersten SEEK-Auswertung
    input  wire                 lim_en,         // mit start uebernommen
    input  wire [31:0]          lim_n,          // letzter Index, an dem noch ausgewertet wird
    input  wire                 cfo_filt_en,    // mit start uebernommen
    input  wire [31:0]          cfo_prev,       // mit start uebernommen (s32)
    input  wire                 stop,           // Puls: Suche beenden
    input  wire [20:0]          thr_det,        // u21.16
    input  wire [20:0]          thr_sync,       // u21.16
    // Ringpuffer
    input  wire [31:0]          rb_t_wr,        // hnap_rx_ringbuf.t_wr
    // Lader-Client (hnap_rx_load, ARCH §6.8 N4)
    output wire                 ld_job_valid,
    input  wire                 ld_job_ready,
    output wire [31:0]          ld_job_end,
    output wire                 ld_job_fft,
    output wire                 ld_job_norm,
    output wire                 ld_job_mix_en,
    output wire                 ld_job_from_en,
    output wire [31:0]          ld_job_mix_from,
    output wire [31:0]          ld_job_nref,
    output wire [31:0]          ld_job_theta,
    output wire [31:0]          ld_job_dtheta,
    input  wire                 ld_done,
    input  wire [37:0]          ld_res_energy,
    input  wire [3:0]           ld_res_exp,
    input  wire                 ld_res_ok,
    input  wire [31:0]          ld_res_theta_next,
    input  wire                 ld_raw_valid,   // out_raw_valid (Rohfenster, ld_job_fft = 0)
    input  wire [5:0]           ld_out_idx,
    input  wire signed [23:0]   ld_out_re,
    input  wire signed [23:0]   ld_out_im,
    // FFT-Ausgabestrom (hnap_fft64, DW = 24)
    input  wire                 fft_out_valid,
    input  wire [5:0]           fft_out_idx,
    input  wire signed [23:0]   fft_out_re,
    input  wire signed [23:0]   fft_out_im,
    input  wire                 fft_done,
    // CORDIC-Client (hnap_cordic, ARCH §6.8 N3)
    output wire                 cor_in_valid,
    input  wire                 cor_in_ready,
    output wire                 cor_in_mode,    // immer 0 (Vektor)
    output reg  signed [23:0]   cor_in_x,
    output reg  signed [23:0]   cor_in_y,
    output wire signed [17:0]   cor_in_angle,   // immer 0
    output wire [TAGW-1:0]      cor_in_tag,     // immer COR_TAG
    input  wire                 cor_out_valid,
    output wire                 cor_out_ready,
    input  wire signed [17:0]   cor_out_phase,
    input  wire [27:0]          cor_out_mag_m,
    input  wire [4:0]           cor_out_exp,
    input  wire                 cor_out_zero,
    // Ergebnis
    output reg                  acq,            // Puls (gleichzeitig mit ev_valid des S1-Ereignisses)
    output reg  [31:0]          acq_n,          // S1-Akzeptanzindex s
    output reg  [31:0]          cfo,            // Frequenzwort ab s + 1 (gefiltert, wenn cfo_filt_en)
    output reg  [31:0]          cfo_coarse,     // Grobschaetzung (gilt fuer das S1-Fenster und acq_theta)
    output reg  [37:0]          rssi_e,         // E des Detektionsfensters, ungeschoben
    output reg  [31:0]          acq_theta,      // NCO-Phase fuer den Abtastwert s + 1 (mit cfo_coarse)
    output reg  [3:0]           acq_exp,        // Blockexponent des S1-Fensters
    input  wire [5:0]           x_rd_addr,      // S1-Fenster lesen (ab acq bis zum naechsten start)
    output wire signed [23:0]   x_rd_re,
    output wire signed [23:0]   x_rd_im,
    output wire [2:0]           state,          // 0 SEEK, 1 S0a, 2 S0b, 3 S1, 4 RXSYMBOLS
    output wire [4:0]           tries,          // S1-Versuche
    output wire                 active,         // Suche laeuft (zwischen start und Akquisition/Grenze/stop)
    output wire                 busy,           // Auswertung in Arbeit
    output reg                  win_err,        // Puls: Fenster war nicht mehr vollstaendig im Ring
    // Ereignis je Auswertung
    output reg                  ev_valid,       // Puls
    output reg  [2:0]           ev_kind,        // 0 seek, 1 detect, 2 s0a, 3 s0b, 4 s1
    output reg  [31:0]          ev_n,
    output reg  signed [22:0]   ev_mr,          // Mantisse der Metrik P bzw. Q (s23)
    output reg  signed [22:0]   ev_mi,
    output reg  signed [6:0]    ev_x,           // Exponent: Wert = Mantisse * 2^ev_x (= sh - 2e)
    output reg  signed [17:0]   ev_phase,       // seek/detect/s1: arg; s0b: arg(P_a + P_b); s0a: 0
    output reg  [3:0]           ev_e,           // Blockexponent des Fensters
    output reg  [37:0]          ev_energy,      // seek/detect: E; sonst 0
    output reg                  ev_acq,         // s1
    output reg                  ev_reset,       // s1: 16. Fehlversuch
    output reg  [4:0]           ev_try,         // s1
    output reg  signed [5:0]    ev_dtau,        // s0b
    output reg  [6:0]           ev_timer,       // s0b
    output reg  signed [17:0]   ev_phase_cfo,   // s0b: Grobphase
    output reg  [31:0]          ev_dtheta       // s0b
);
    localparam [2:0] ST_SEEK = 3'd0,
                     ST_S0A  = 3'd1,
                     ST_S0B  = 3'd2,
                     ST_S1   = 3'd3,
                     ST_RX   = 3'd4;

    localparam [3:0] M_IDLE = 4'd0,
                     M_WAIT = 4'd1,     // auf den Abtastwert n_r warten
                     M_JOB  = 4'd2,     // Lader-Auftrag anbieten
                     M_LOAD = 4'd3,     // Fenster in den Puffer
                     M_NEXT = 4'd4,     // naechster Programmschritt
                     M_MUL  = 4'd5,     // Produkte einspeisen
                     M_DRN  = 4'd6,     // Multiplizierer leerlaufen lassen
                     M_N0   = 4'd7,     // Mantisse: Betraege
                     M_N1   = 4'd8,     // Mantisse: Schiebeweite
                     M_N2   = 4'd9,     // Schieben
                     M_C0   = 4'd10,    // CORDIC-Auftrag
                     M_C1   = 4'd11,    // CORDIC-Ergebnis
                     M_P0   = 4'd12,    // Schwellenvergleich laden
                     M_P1   = 4'd13,    // Schwellenvergleich schieben
                     M_EV   = 4'd14;    // Ereignis und Zustandsuebernahme

    localparam [2:0] OP_MET = 3'd0,     // S0-/S1-Metrik
                     OP_CFO = 3'd1,     // CFO-Korrelation
                     OP_SQ  = 3'd2,     // komplexes Quadrat
                     OP_THR = 3'd3,     // thr * E
                     OP_FLT = 3'd4;     // CFO-Filter

    // Ziel eines Produkts (Akkumulator)
    localparam [1:0] D_AR = 2'd0, D_AI = 2'd1, D_TR = 2'd2, D_TI = 2'd3;

    // ---------------------------------------------------------------- ROMs
    reg [1:0]  s0_rom [0:63];
    reg [1:0]  s1_rom [0:63];
    reg [17:0] w_rom  [0:31];
    initial begin
        $readmemh(S0_FILE, s0_rom);
        $readmemh(S1_FILE, s1_rom);
        $readmemh(W_FILE,  w_rom);
    end

    // ---------------------------------------------------------------- Zustand
    reg [3:0]         ms_r;
    reg [4:0]         pc_r;
    reg [2:0]         st_r;
    reg               act_r;
    reg [31:0]        n_r;          // Index der laufenden bzw. naechsten Auswertung
    reg [4:0]         tries_r;
    reg [31:0]        dth_r;        // Frequenzwort des Suchkontexts (s32)
    reg [31:0]        mixf_r;       // erster gemischter Abtastwert (NCO-Phase dort 0)
    reg [37:0]        e0_r;
    reg signed [22:0] pa_r_r, pa_i_r;
    reg signed [6:0]  pa_x_r;

    reg               sp_r;         // start vorgemerkt
    reg               stp_r;        // stop vorgemerkt
    reg [31:0]        sp_n_r;
    reg               lim_r;
    reg [31:0]        limn_r;
    reg               filt_r;
    reg [31:0]        prev_r;

    reg               job_raw_r;    // laufender Lader-Auftrag ist das CFO-Rohfenster
    reg               got_ld_r, got_fft_r;
    reg [37:0]        w_e_r;        // Energie, Blockexponent, Folgephase des Fensters
    reg [3:0]         w_exp_r;
    reg [31:0]        w_thn_r;

    // Fensterpuffer
    reg [47:0]        xbuf [0:63];
    reg [47:0]        xb_q_r;
    reg [5:0]         xb_ra_r;
    reg signed [23:0] ab_re_r, ab_im_r;

    // Multiplizierer und Akkumulatoren
    reg signed [33:0] ma_r;
    reg signed [24:0] mb_r;
    reg [3:0]         mt_r;         // {gueltig, Ziel[1:0], subtrahieren}
    reg signed [58:0] p1_r, p2_r;
    reg [3:0]         t1_r, t2_r;
    reg signed [59:0] acc_r_r, acc_i_r;
    reg signed [33:0] tr_r, ti_r;

    reg [2:0]         op_r;
    reg [3:0]         ph_r;
    reg [5:0]         ti_idx_r;
    reg [1:0]         dcnt_r;
    reg [2:0]         sqc_r;

    // Mantisse
    reg               nw24_r;       // 1: Mantisse s24 (CFO), 0: s23 (Metriken)
    reg [59:0]        nabs_r;
    reg [5:0]         shc_r;
    reg [5:0]         sh_r;
    reg signed [23:0] mr_r, mi_r;
    reg signed [23:0] oth_r_r, oth_i_r;
    reg signed [6:0]  e_x_r;
    reg signed [22:0] e_mr_r, e_mi_r;   // Mantisse der Metrik fuer das Ereignis

    // CORDIC-Ergebnis
    reg signed [17:0] c_ph_r;
    reg [27:0]        c_mag_r;
    reg [4:0]         c_exp_r;
    reg               c_zero_r;

    // Schwellenvergleich
    reg [59:0]        rhs_r;
    reg [59:0]        sreg_r;
    reg [5:0]         pcnt_r;
    reg               kpos_r;
    reg               big_r;

    // S0b
    reg signed [17:0] ph_tau_r, ph0_r;
    reg signed [5:0]  dtau_r;
    reg [6:0]         timer_r;
    reg [31:0]        dth_new_r;
    reg [31:0]        cfo_f_r;

    // ---------------------------------------------------------------- kombinatorische Hilfsgroessen
    wire signed [23:0] xq_re = xb_q_r[47:24];
    wire signed [23:0] xq_im = xb_q_r[23:0];

    wire        is_s1   = (st_r == ST_S1);
    wire [5:0]  m_step  = is_s1 ? 6'd1 : 6'd2;
    wire [5:0]  m_k     = ti_idx_r + m_step;                 // Index i + step modulo 64
    wire [1:0]  sg_i    = is_s1 ? s1_rom[ti_idx_r] : s0_rom[ti_idx_r];
    wire [1:0]  sg_k    = is_s1 ? s1_rom[m_k]      : s0_rom[m_k];
    wire        m_nz    = sg_i[1] & sg_k[1];
    wire        m_neg   = sg_i[0] ^ sg_k[0];
    wire        m_last  = (m_k == 6'd0);
    wire [17:0] w_cur   = w_rom[ti_idx_r[4:0]];

    function [6:0] bitlen60;
        input [59:0] v;
        integer i;
        begin
            bitlen60 = 7'd0;
            for (i = 0; i < 60; i = i + 1)
                if (v[i]) bitlen60 = i[6:0] + 7'd1;
        end
    endfunction

    // Zwischenworte in voller Breite gerechnet, nur Teilfelder benutzt
    /* verilator lint_off UNUSEDSIGNAL */
    wire [59:0] abs_r   = acc_r_r[59] ? (~acc_r_r + 60'd1) : acc_r_r;
    wire [59:0] abs_i   = acc_i_r[59] ? (~acc_i_r + 60'd1) : acc_i_r;
    wire [6:0]  n_bl    = bitlen60(nabs_r);
    wire [6:0]  n_tgt   = nw24_r ? 7'd23 : 7'd22;
    wire [6:0]  n_sh    = (n_bl > n_tgt) ? (n_bl - n_tgt) : 7'd0;

    // x2 = sh - 2 e
    wire signed [6:0] x2_w = $signed({1'b0, sh_r}) - $signed({2'b00, w_exp_r, 1'b0});
    // Ausrichten von P_a und P_b auf den groesseren Exponenten
    wire signed [7:0] dx_w    = $signed({x2_w[6], x2_w}) - $signed({pa_x_r[6], pa_x_r});   // xb - xa
    wire [7:0]        dx_abs  = dx_w[7] ? (~dx_w + 8'd1) : dx_w;
    wire [5:0]        dx_clp  = (dx_abs > 8'd24) ? 6'd24 : dx_abs[5:0];

    // k = 16 + x2 - exp - 2 (Schiebung zwischen mag_m und thr * E)
    wire signed [7:0] k_w     = 8'sd14 + $signed({e_x_r[6], e_x_r}) - $signed({3'b000, c_exp_r});
    wire [7:0]        k_neg   = ~k_w + 8'd1;

    // Phasen
    wire [17:0] cph_abs  = c_ph_r[17] ? (~c_ph_r + 18'd1) : c_ph_r;
    wire        ph_ok    = (cph_abs <= 18'd13107);
    wire [18:0] tau_sum  = {1'b0, cph_abs} + 19'd4096;
    wire [5:0]  tau_d    = tau_sum[18:13];                                  // 0..16
    wire        tau_pi   = (c_ph_r == -18'sd131072) && !cor_in_y[23];      // +pi der Referenz (atan2)
    wire signed [5:0] dtau_w  = tau_pi ? 6'sd16 : (c_ph_r[17] ? -$signed(tau_d) : $signed(tau_d));
    wire signed [7:0] timer_w = 8'sd68 - $signed({{2{dtau_w[5]}}, dtau_w});

    // CFO-Feinphase: m = ((ph0 << 6) - phk + 2^17) >> 18; A = phk + (m << 18); dtheta = A << 3
    wire signed [31:0] ph0_s6  = {{8{ph0_r[17]}}, ph0_r, 6'd0};
    wire signed [31:0] phk_e   = {{14{c_ph_r[17]}}, c_ph_r};
    wire signed [31:0] cfo_t   = ph0_s6 - phk_e + 32'sd131072;
    wire signed [31:0] cfo_m   = cfo_t >>> 18;
    wire signed [31:0] cfo_a   = phk_e + {cfo_m[13:0], 18'd0};
    wire        [31:0] cfo_dth = {cfo_a[28:0], 3'd0};

    // CFO-Filter: prev + (((neu - prev) * 13107 + 2^13) >> 14), modulo 2^32
    wire signed [32:0] flt_diff = $signed({dth_r[31], dth_r}) - $signed({prev_r[31], prev_r});
    wire signed [59:0] flt_rnd  = acc_r_r + 60'sd8192;
    wire [31:0]        flt_out  = prev_r + flt_rnd[45:14];

    wire [31:0] wr_diff  = rb_t_wr - 32'd1 - n_r;       // >= 0: Abtastwert n_r steht im Ring
    wire [31:0] lim_diff = limn_r - n_r;                // < 0: n_r liegt hinter der Grenze
    /* verilator lint_on UNUSEDSIGNAL */

    wire [37:0] thr_e   = is_s1 ? e0_r : w_e_r;
    wire [20:0] thr_sel = is_s1 ? thr_sync : thr_det;

    wire        abort   = sp_r | stp_r;
    wire        s1_acq  = big_r & ph_ok;
    wire [4:0]  try_nx  = tries_r + 5'd1;

    function signed [33:0] ext34;
        input signed [23:0] v;
        begin
            ext34 = {{10{v[23]}}, v};
        end
    endfunction
    function signed [24:0] ext25;
        input signed [23:0] v;
        begin
            ext25 = {v[23], v};
        end
    endfunction

    // ---------------------------------------------------------------- Ausgaenge
    assign ld_job_valid    = (ms_r == M_JOB);
    assign ld_job_end      = job_raw_r ? (n_r - 32'd4) : n_r;
    assign ld_job_fft      = ~job_raw_r;
    assign ld_job_norm     = ~job_raw_r;
    assign ld_job_mix_en   = ~job_raw_r & is_s1;
    assign ld_job_from_en  = ~job_raw_r & is_s1;
    assign ld_job_mix_from = mixf_r;
    assign ld_job_nref     = mixf_r;
    assign ld_job_theta    = 32'd0;
    assign ld_job_dtheta   = dth_r;

    assign cor_in_valid  = (ms_r == M_C0);
    assign cor_out_ready = (ms_r == M_C1);
    assign cor_in_mode   = 1'b0;
    assign cor_in_angle  = 18'sd0;
    assign cor_in_tag    = COR_TAG[TAGW-1:0];

    assign state  = st_r;
    assign tries  = tries_r;
    assign active = act_r;
    assign busy   = (ms_r != M_IDLE) && (ms_r != M_WAIT);

    assign x_rd_re = xb_q_r[47:24];
    assign x_rd_im = xb_q_r[23:0];

    // ---------------------------------------------------------------- Fensterpuffer
    wire       cap_fft = (ms_r == M_LOAD) && !job_raw_r && fft_out_valid;
    wire       cap_raw = (ms_r == M_LOAD) &&  job_raw_r && ld_raw_valid;
    wire [5:0] xb_addr = (ms_r == M_IDLE) ? x_rd_addr : xb_ra_r;
    always @(posedge clk) begin
        if (cap_fft)
            xbuf[fft_out_idx] <= {fft_out_re, fft_out_im};
        else if (cap_raw)
            xbuf[ld_out_idx] <= {ld_out_re, ld_out_im};
        xb_q_r <= xbuf[xb_addr];
    end

    // ---------------------------------------------------------------- Multiplizierer (2 Registerstufen)
    always @(posedge clk) begin
        p1_r <= ma_r * mb_r;
        p2_r <= p1_r;
        if (rst) begin
            t1_r <= 4'd0;
            t2_r <= 4'd0;
        end else begin
            t1_r <= mt_r;
            t2_r <= t1_r;
        end
    end
    wire signed [59:0] p2_ext = {p2_r[58], p2_r};

    // ---------------------------------------------------------------- Ablauf
    always @(posedge clk) begin
        if (rst) begin
            ms_r <= M_IDLE;  pc_r <= 5'd0;  st_r <= ST_SEEK;  act_r <= 1'b0;
            n_r <= 32'd0;  tries_r <= 5'd0;  dth_r <= 32'd0;  mixf_r <= 32'd0;  e0_r <= 38'd0;
            pa_r_r <= 23'sd0;  pa_i_r <= 23'sd0;  pa_x_r <= 7'sd0;
            sp_r <= 1'b0;  stp_r <= 1'b0;  sp_n_r <= 32'd0;  lim_r <= 1'b0;  limn_r <= 32'd0;
            filt_r <= 1'b0;  prev_r <= 32'd0;
            job_raw_r <= 1'b0;  got_ld_r <= 1'b0;  got_fft_r <= 1'b0;
            w_e_r <= 38'd0;  w_exp_r <= 4'd0;  w_thn_r <= 32'd0;
            xb_ra_r <= 6'd0;  ab_re_r <= 24'sd0;  ab_im_r <= 24'sd0;
            ma_r <= 34'sd0;  mb_r <= 25'sd0;  mt_r <= 4'd0;
            acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;  tr_r <= 34'sd0;  ti_r <= 34'sd0;
            op_r <= OP_MET;  ph_r <= 4'd0;  ti_idx_r <= 6'd0;  dcnt_r <= 2'd0;  sqc_r <= 3'd0;
            nw24_r <= 1'b0;  nabs_r <= 60'd0;  shc_r <= 6'd0;  sh_r <= 6'd0;
            mr_r <= 24'sd0;  mi_r <= 24'sd0;  oth_r_r <= 24'sd0;  oth_i_r <= 24'sd0;  e_x_r <= 7'sd0;
            e_mr_r <= 23'sd0;  e_mi_r <= 23'sd0;
            c_ph_r <= 18'sd0;  c_mag_r <= 28'd0;  c_exp_r <= 5'd0;  c_zero_r <= 1'b0;
            rhs_r <= 60'd0;  sreg_r <= 60'd0;  pcnt_r <= 6'd0;  kpos_r <= 1'b0;  big_r <= 1'b0;
            ph_tau_r <= 18'sd0;  ph0_r <= 18'sd0;  dtau_r <= 6'sd0;  timer_r <= 7'd0;
            dth_new_r <= 32'd0;  cfo_f_r <= 32'd0;
            cor_in_x <= 24'sd0;  cor_in_y <= 24'sd0;
            acq <= 1'b0;  acq_n <= 32'd0;  cfo <= 32'd0;  cfo_coarse <= 32'd0;  rssi_e <= 38'd0;
            acq_theta <= 32'd0;  acq_exp <= 4'd0;  win_err <= 1'b0;
            ev_valid <= 1'b0;  ev_kind <= 3'd0;  ev_n <= 32'd0;  ev_mr <= 23'sd0;  ev_mi <= 23'sd0;
            ev_x <= 7'sd0;  ev_phase <= 18'sd0;  ev_e <= 4'd0;  ev_energy <= 38'd0;  ev_acq <= 1'b0;
            ev_reset <= 1'b0;  ev_try <= 5'd0;  ev_dtau <= 6'sd0;  ev_timer <= 7'd0;
            ev_phase_cfo <= 18'sd0;  ev_dtheta <= 32'd0;
        end else begin
            acq      <= 1'b0;
            ev_valid <= 1'b0;
            win_err  <= 1'b0;
            mt_r     <= 4'd0;

            // Akkumulieren (Produkt aus der 2. Registerstufe)
            if (t2_r[3]) begin
                case (t2_r[2:1])
                    D_AR:    acc_r_r <= t2_r[0] ? (acc_r_r - p2_ext) : (acc_r_r + p2_ext);
                    D_AI:    acc_i_r <= t2_r[0] ? (acc_i_r - p2_ext) : (acc_i_r + p2_ext);
                    D_TR:    tr_r    <= t2_r[0] ? (tr_r - p2_r[33:0]) : (tr_r + p2_r[33:0]);
                    default: ti_r    <= t2_r[0] ? (ti_r - p2_r[33:0]) : (ti_r + p2_r[33:0]);
                endcase
            end

            case (ms_r)
            // ------------------------------------------------------------ Ruhe / Warten
            M_IDLE: begin
                if (sp_r) begin
                    st_r <= ST_SEEK;  tries_r <= 5'd0;  dth_r <= 32'd0;  n_r <= sp_n_r;
                    act_r <= 1'b1;  sp_r <= 1'b0;  stp_r <= 1'b0;  ms_r <= M_WAIT;
                end else begin
                    stp_r <= 1'b0;
                    act_r <= 1'b0;
                end
            end
            M_WAIT: begin
                if (abort) begin
                    ms_r <= M_IDLE;
                end else if (lim_r && lim_diff[31]) begin
                    act_r <= 1'b0;
                    ms_r  <= M_IDLE;
                end else if (!wr_diff[31] && (rb_t_wr != 32'd0)) begin
                    job_raw_r <= 1'b0;  got_ld_r <= 1'b0;  got_fft_r <= 1'b0;
                    pc_r <= 5'd0;
                    ms_r <= M_JOB;
                end
            end
            // ------------------------------------------------------------ Fenster laden
            M_JOB: begin
                if (ld_job_ready)
                    ms_r <= M_LOAD;
            end
            M_LOAD: begin
                if (ld_done) begin
                    got_ld_r <= 1'b1;
                    if (!job_raw_r) begin
                        w_e_r   <= ld_res_energy;
                        w_exp_r <= ld_res_exp;
                        w_thn_r <= ld_res_theta_next;
                    end
                    if (!ld_res_ok)
                        win_err <= 1'b1;
                end
                if (fft_done)
                    got_fft_r <= 1'b1;
                if (got_ld_r && (job_raw_r || got_fft_r))
                    ms_r <= M_NEXT;
            end
            // ------------------------------------------------------------ Programm
            M_NEXT: begin
                case (pc_r)
                5'd0: begin                                 // Metrik exakt akkumulieren
                    acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;
                    op_r <= OP_MET;  ph_r <= 4'd0;  ti_idx_r <= 6'd0;
                    pc_r <= 5'd1;  ms_r <= M_MUL;
                end
                5'd1: begin                                 // Mantisse s23
                    nw24_r <= 1'b0;
                    pc_r <= 5'd2;  ms_r <= M_N0;
                end
                5'd2: begin
                    mr_r   <= acc_r_r[23:0];
                    mi_r   <= acc_i_r[23:0];
                    e_mr_r <= acc_r_r[22:0];
                    e_mi_r <= acc_i_r[22:0];
                    e_x_r  <= x2_w;
                    case (st_r)
                    ST_SEEK: begin
                        if (w_e_r == 38'd0) begin           // digitale Stille: keine Detektion
                            c_ph_r <= 18'sd0;
                            big_r  <= 1'b0;
                            ms_r   <= M_EV;
                        end else begin
                            cor_in_x <= acc_r_r[23:0];  cor_in_y <= acc_i_r[23:0];
                            pc_r <= 5'd3;  ms_r <= M_C0;
                        end
                    end
                    ST_S0A: begin
                        c_ph_r <= 18'sd0;
                        ms_r   <= M_EV;
                    end
                    ST_S0B: begin                           // P_a und P_b auf den groesseren Exponenten
                        if (!dx_w[7]) begin                 // xb >= xa: P_a schieben
                            acc_r_r <= {{37{pa_r_r[22]}}, pa_r_r};
                            acc_i_r <= {{37{pa_i_r[22]}}, pa_i_r};
                            oth_r_r <= acc_r_r[23:0];
                            oth_i_r <= acc_i_r[23:0];
                        end else begin                      // P_b schieben (steht schon im Akkumulator)
                            oth_r_r <= {pa_r_r[22], pa_r_r};
                            oth_i_r <= {pa_i_r[22], pa_i_r};
                        end
                        shc_r <= dx_clp;
                        pc_r  <= 5'd10;  ms_r <= M_N2;
                    end
                    default: begin                          // S1
                        cor_in_x <= acc_r_r[23:0];  cor_in_y <= acc_i_r[23:0];
                        pc_r <= 5'd3;  ms_r <= M_C0;
                    end
                    endcase
                end
                5'd3: begin                                 // thr * E (zwei Teilprodukte)
                    acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;
                    op_r <= OP_THR;  ph_r <= 4'd0;
                    pc_r <= 5'd4;  ms_r <= M_MUL;
                end
                5'd4: begin
                    rhs_r <= acc_r_r + {acc_i_r[40:0], 19'd0};
                    pc_r  <= 5'd5;  ms_r <= M_P0;
                end
                5'd5: begin
                    if (is_s1 && s1_acq && filt_r) begin    // CFO-Filter des UE
                        acc_r_r <= 60'sd0;
                        op_r <= OP_FLT;  ph_r <= 4'd0;
                        pc_r <= 5'd6;  ms_r <= M_MUL;
                    end else begin
                        ms_r <= M_EV;
                    end
                end
                5'd6: begin
                    cfo_f_r <= flt_out;
                    ms_r    <= M_EV;
                end
                // ---- S0b
                5'd10: begin                                // arg(P_a + P_b)
                    cor_in_x <= acc_r_r[23:0] + oth_r_r;
                    cor_in_y <= acc_i_r[23:0] + oth_i_r;
                    pc_r <= 5'd11;  ms_r <= M_C0;
                end
                5'd11: begin                                // tau', danach Rohfenster n-67 ... n-4
                    ph_tau_r  <= c_ph_r;
                    dtau_r    <= dtau_w;
                    timer_r   <= timer_w[6:0];
                    job_raw_r <= 1'b1;  got_ld_r <= 1'b0;  got_fft_r <= 1'b0;
                    pc_r <= 5'd12;  ms_r <= M_JOB;
                end
                5'd12: begin                                // CFO-Korrelation t0
                    acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;
                    op_r <= OP_CFO;  ph_r <= 4'd0;  ti_idx_r <= 6'd0;
                    pc_r <= 5'd13;  ms_r <= M_MUL;
                end
                5'd13: begin
                    nw24_r <= 1'b1;
                    pc_r <= 5'd14;  ms_r <= M_N0;
                end
                5'd14: begin                                // Grobphase
                    mr_r <= acc_r_r[23:0];  mi_r <= acc_i_r[23:0];
                    cor_in_x <= acc_r_r[23:0];  cor_in_y <= acc_i_r[23:0];
                    sqc_r <= 3'd0;
                    pc_r <= 5'd15;  ms_r <= M_C0;
                end
                5'd15: begin
                    ph0_r <= c_ph_r;
                    acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;
                    op_r <= OP_SQ;  ph_r <= 4'd0;
                    pc_r <= 5'd16;  ms_r <= M_MUL;
                end
                5'd16: begin
                    nw24_r <= 1'b1;
                    pc_r <= 5'd17;  ms_r <= M_N0;
                end
                5'd17: begin
                    mr_r <= acc_r_r[23:0];  mi_r <= acc_i_r[23:0];
                    sqc_r <= sqc_r + 3'd1;
                    if (sqc_r == 3'd5) begin                // 6 Quadrierstufen fertig: Feinphase
                        cor_in_x <= acc_r_r[23:0];  cor_in_y <= acc_i_r[23:0];
                        pc_r <= 5'd18;  ms_r <= M_C0;
                    end else begin
                        acc_r_r <= 60'sd0;  acc_i_r <= 60'sd0;
                        op_r <= OP_SQ;  ph_r <= 4'd0;
                        pc_r <= 5'd16;  ms_r <= M_MUL;
                    end
                end
                default: begin                              // 18: Frequenzwort
                    dth_new_r <= cfo_dth;
                    ms_r      <= M_EV;
                end
                endcase
            end
            // ------------------------------------------------------------ Produkte
            M_MUL: begin
                ph_r <= ph_r + 4'd1;
                case (op_r)
                OP_MET: begin                               // (s[k] X[k]) conj(s[i] X[i]), k = i + step
                    case (ph_r)
                    4'd0: begin
                        if (m_nz) begin
                            xb_ra_r <= m_k;
                        end else begin                      // Paar mit unbelegtem Bin: ueberspringen
                            ph_r <= 4'd0;
                            ti_idx_r <= m_k;
                            if (m_last) begin
                                dcnt_r <= 2'd2;  ms_r <= M_DRN;
                            end
                        end
                    end
                    4'd1: xb_ra_r <= ti_idx_r;
                    4'd2: begin
                        ab_re_r <= xq_re;  ab_im_r <= xq_im;                    // X[k] = a + jb
                    end
                    4'd3: begin                                                 // X[i] = c + jd
                        ma_r <= ext34(ab_re_r);  mb_r <= ext25(xq_re);  mt_r <= {1'b1, D_AR, m_neg};
                    end
                    4'd4: begin
                        ma_r <= ext34(ab_im_r);  mb_r <= ext25(xq_im);  mt_r <= {1'b1, D_AR, m_neg};
                    end
                    4'd5: begin
                        ma_r <= ext34(ab_im_r);  mb_r <= ext25(xq_re);  mt_r <= {1'b1, D_AI, m_neg};
                    end
                    default: begin
                        ma_r <= ext34(ab_re_r);  mb_r <= ext25(xq_im);  mt_r <= {1'b1, D_AI, ~m_neg};
                        ph_r <= 4'd0;
                        ti_idx_r <= m_k;
                        if (m_last) begin
                            dcnt_r <= 2'd2;  ms_r <= M_DRN;
                        end
                    end
                    endcase
                end
                OP_CFO: begin                               // w[i] conj(rc[i]) rc[i+32]
                    case (ph_r)
                    4'd0: xb_ra_r <= ti_idx_r;
                    4'd1: xb_ra_r <= ti_idx_r + 6'd32;
                    4'd2: begin
                        ab_re_r <= xq_re;  ab_im_r <= xq_im;                    // rc[i] = ar + j ai
                        tr_r <= 34'sd0;  ti_r <= 34'sd0;
                    end
                    4'd3: begin                                                 // rc[i+32] = br + j bi
                        ma_r <= ext34(ab_re_r);  mb_r <= ext25(xq_re);  mt_r <= {1'b1, D_TR, 1'b0};
                    end
                    4'd4: begin
                        ma_r <= ext34(ab_im_r);  mb_r <= ext25(xq_im);  mt_r <= {1'b1, D_TR, 1'b0};
                    end
                    4'd5: begin
                        ma_r <= ext34(ab_re_r);  mb_r <= ext25(xq_im);  mt_r <= {1'b1, D_TI, 1'b0};
                    end
                    4'd6: begin
                        ma_r <= ext34(ab_im_r);  mb_r <= ext25(xq_re);  mt_r <= {1'b1, D_TI, 1'b1};
                    end
                    4'd7, 4'd8, 4'd9: ;                                         // tr, ti fertig
                    4'd10: begin
                        ma_r <= tr_r;  mb_r <= {7'd0, w_cur};  mt_r <= {1'b1, D_AR, 1'b0};
                    end
                    default: begin
                        ma_r <= ti_r;  mb_r <= {7'd0, w_cur};  mt_r <= {1'b1, D_AI, 1'b0};
                        ph_r <= 4'd0;
                        ti_idx_r <= ti_idx_r + 6'd1;
                        if (ti_idx_r == 6'd31) begin
                            dcnt_r <= 2'd2;  ms_r <= M_DRN;
                        end
                    end
                    endcase
                end
                OP_SQ: begin                                // (mr + j mi)^2
                    case (ph_r)
                    4'd0: begin
                        ma_r <= ext34(mr_r);  mb_r <= ext25(mr_r);  mt_r <= {1'b1, D_AR, 1'b0};
                    end
                    4'd1: begin
                        ma_r <= ext34(mi_r);  mb_r <= ext25(mi_r);  mt_r <= {1'b1, D_AR, 1'b1};
                    end
                    4'd2: begin
                        ma_r <= ext34(mr_r);  mb_r <= ext25(mi_r);  mt_r <= {1'b1, D_AI, 1'b0};
                    end
                    default: begin
                        ma_r <= ext34(mr_r);  mb_r <= ext25(mi_r);  mt_r <= {1'b1, D_AI, 1'b0};
                        dcnt_r <= 2'd2;  ms_r <= M_DRN;
                    end
                    endcase
                end
                OP_THR: begin                               // thr * E = thr * E[18:0] + thr * E[37:19] * 2^19
                    if (ph_r == 4'd0) begin
                        ma_r <= {15'd0, thr_e[18:0]};  mb_r <= {4'd0, thr_sel};  mt_r <= {1'b1, D_AR, 1'b0};
                    end else begin
                        ma_r <= {15'd0, thr_e[37:19]}; mb_r <= {4'd0, thr_sel};  mt_r <= {1'b1, D_AI, 1'b0};
                        dcnt_r <= 2'd2;  ms_r <= M_DRN;
                    end
                end
                default: begin                              // OP_FLT: (neu - alt) * 13107
                    ma_r <= {flt_diff[32], flt_diff};  mb_r <= 25'sd13107;  mt_r <= {1'b1, D_AR, 1'b0};
                    dcnt_r <= 2'd2;  ms_r <= M_DRN;
                end
                endcase
            end
            M_DRN: begin
                dcnt_r <= dcnt_r - 2'd1;
                if (dcnt_r == 2'd0)
                    ms_r <= M_NEXT;
            end
            // ------------------------------------------------------------ Mantisse (arithmetische Schiebung)
            M_N0: begin
                nabs_r <= abs_r | abs_i;
                ms_r   <= M_N1;
            end
            M_N1: begin
                shc_r <= n_sh[5:0];
                sh_r  <= n_sh[5:0];
                ms_r  <= M_N2;
            end
            M_N2: begin
                if (shc_r == 6'd0) begin
                    ms_r <= M_NEXT;
                end else if (shc_r >= 6'd8) begin
                    acc_r_r <= acc_r_r >>> 8;
                    acc_i_r <= acc_i_r >>> 8;
                    shc_r   <= shc_r - 6'd8;
                end else begin
                    acc_r_r <= acc_r_r >>> 1;
                    acc_i_r <= acc_i_r >>> 1;
                    shc_r   <= shc_r - 6'd1;
                end
            end
            // ------------------------------------------------------------ CORDIC
            M_C0: begin
                if (cor_in_ready)
                    ms_r <= M_C1;
            end
            M_C1: begin
                if (cor_out_valid) begin
                    c_ph_r   <= cor_out_zero ? 18'sd0 : cor_out_phase;
                    c_mag_r  <= cor_out_mag_m;
                    c_exp_r  <= cor_out_exp;
                    c_zero_r <= cor_out_zero;
                    ms_r     <= M_NEXT;
                end
            end
            // ------------------------------------------------------------ mag_m * 2^k > thr * E
            M_P0: begin
                if (c_zero_r) begin
                    big_r <= 1'b0;
                    ms_r  <= M_NEXT;
                end else if (!k_w[7]) begin
                    sreg_r <= {32'd0, c_mag_r};
                    pcnt_r <= k_w[5:0];
                    kpos_r <= 1'b1;
                    ms_r   <= M_P1;
                end else begin
                    sreg_r <= rhs_r;
                    pcnt_r <= k_neg[5:0];
                    kpos_r <= 1'b0;
                    ms_r   <= M_P1;
                end
            end
            M_P1: begin
                if (pcnt_r == 6'd0) begin
                    big_r <= kpos_r ? (sreg_r > rhs_r) : ({32'd0, c_mag_r} > sreg_r);
                    ms_r  <= M_NEXT;
                end else if (kpos_r ? sreg_r[59] : (|sreg_r[59:28])) begin
                    big_r <= kpos_r;                        // Ueberlauf entscheidet
                    ms_r  <= M_NEXT;
                end else begin
                    sreg_r <= {sreg_r[58:0], 1'b0};
                    pcnt_r <= pcnt_r - 6'd1;
                end
            end
            // ------------------------------------------------------------ Ereignis
            default: begin                                  // M_EV
                if (abort) begin
                    ms_r <= M_IDLE;
                end else begin
                    ev_valid     <= 1'b1;
                    ev_n         <= n_r;
                    ev_mr        <= e_mr_r;
                    ev_mi        <= e_mi_r;
                    ev_x         <= e_x_r;
                    ev_e         <= w_exp_r;
                    ev_phase     <= c_ph_r;
                    ev_energy    <= 38'd0;
                    ev_acq       <= 1'b0;
                    ev_reset     <= 1'b0;
                    ev_try       <= 5'd0;
                    ev_dtau      <= 6'sd0;
                    ev_timer     <= 7'd0;
                    ev_phase_cfo <= 18'sd0;
                    ev_dtheta    <= 32'd0;
                    ms_r         <= M_WAIT;
                    case (st_r)
                    ST_SEEK: begin
                        ev_kind   <= big_r ? 3'd1 : 3'd0;
                        ev_energy <= w_e_r;
                        e0_r      <= w_e_r;
                        if (big_r) begin
                            st_r <= ST_S0A;
                            n_r  <= n_r + 32'd1;
                        end else begin
                            n_r  <= n_r + 32'd64;
                        end
                    end
                    ST_S0A: begin
                        ev_kind <= 3'd2;
                        pa_r_r  <= e_mr_r;
                        pa_i_r  <= e_mi_r;
                        pa_x_r  <= e_x_r;
                        st_r    <= ST_S0B;
                        n_r     <= n_r + 32'd32;
                    end
                    ST_S0B: begin
                        ev_kind      <= 3'd3;
                        ev_phase     <= ph_tau_r;
                        ev_dtau      <= dtau_r;
                        ev_timer     <= timer_r;
                        ev_phase_cfo <= ph0_r;
                        ev_dtheta    <= dth_new_r;
                        dth_r        <= dth_new_r;
                        mixf_r       <= n_r + 32'd1;
                        tries_r      <= 5'd0;
                        st_r         <= ST_S1;
                        n_r          <= n_r + {25'd0, timer_r};
                    end
                    default: begin                          // S1
                        ev_kind <= 3'd4;
                        ev_acq  <= s1_acq;
                        ev_try  <= try_nx;
                        tries_r <= try_nx;
                        if (s1_acq) begin
                            st_r       <= ST_RX;
                            act_r      <= 1'b0;
                            ms_r       <= M_IDLE;
                            acq        <= 1'b1;
                            acq_n      <= n_r;
                            cfo        <= filt_r ? cfo_f_r : dth_r;
                            cfo_coarse <= dth_r;
                            rssi_e     <= e0_r;
                            acq_theta  <= w_thn_r;
                            acq_exp    <= w_exp_r;
                        end else begin
                            if (try_nx == 5'd16) begin      // Reset, Timer trotzdem 32
                                ev_reset <= 1'b1;
                                st_r     <= ST_SEEK;
                                tries_r  <= 5'd0;
                                dth_r    <= 32'd0;
                            end
                            n_r <= n_r + 32'd32;
                        end
                    end
                    endcase
                end
            end
            endcase

            // Auftraege von aussen (nach der Bearbeitung oben: ein neuer Puls geht nie verloren)
            if (start) begin
                sp_r   <= 1'b1;
                sp_n_r <= start_n;
                lim_r  <= lim_en;
                limn_r <= lim_n;
                filt_r <= cfo_filt_en;
                prev_r <= cfo_prev;
            end
            if (stop) begin
                stp_r <= 1'b1;
                if (!start)
                    sp_r <= 1'b0;
            end
        end
    end

endmodule

`default_nettype wire
