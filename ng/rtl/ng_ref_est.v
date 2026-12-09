// ng_ref_est.v - Referenzschätzer des HNAP-NG-Empfängers: Schritte R2–R7 und Kontextfilter K
//
// Bitgenau nach ng/sim/schlitz_fest.py (Kopfkommentar R2–R7, K; Funktion empfange bis „R7 Matrixwahl" und Zeilen
// „Kontext aus"). Rundung rshr(v, n) = (v + 2^(n−1)) >>> n (n = 0: v), sat_W sättigt auf s(W).
//   R2  c = Σ_{n=0…31} r[n+32]·conj(r[n]) aus dem Rohfenster (hnap_rx_load, job_fft = 0), exakt (s38)
//   R3  cm = mant24(c); p_c = vek(cm); dtheta = n = 0 ? wrap32(ktx_dtheta + (p_c << 9)) : ktx_dtheta
//       Grobaufsicht: cf' = n = 0 ? 0 : cf + rshr(cm − cf, min(SHTAB[n−1], sh_max)); p_g = vek(cf');
//       verloren = n > 0 und |p_g| > 61 681
//   R4  (außerhalb: hnap_rx_load mit job_fft = 1 und dtheta, hnap_fft64)  Y0 = sat18(rshr(X0, 2)) je Träger
//   R5  Hg_j = (rshr(a·Yr + b·Yi, 1), rshr(a·Yi − b·Yr, 1)), REF_j = a + jb aus schlitz_ref.hex;
//       PG = Σ_gerade |Y0|², PU = Σ_ungerade |Y0|² (u40)
//   R6  ct = Σ der 20 Paare Hg_{j+1}·conj(Hg_j); p_t = vek(mant24(ct)); tau8 = −rshr(p_t, 10) − 16
//   K   sh = min(SHTAB[n], sh_max). Mit mitteln = 1 und n > 0: de = e_ref − ktx_e, hgA = sat18(ktx_hg << de bzw.
//       rshr(ktx_hg, −de)), nnA = usat40(ktx_nn << 2de) bzw. rshr(ktx_nn, −2de); p_d = vek(mant24(Σ Hg·conj(hgA)));
//       dr = rot(65536, 0, p_d); hgR = sat18(rshr(hgA·dr, 16)); hg = hgR + rshr(Hg − hgR, sh);
//       nn = nnA + rshr(PU − nnA, sh). Sonst hg = Hg, nn = PU, p_d = 0, dr = 0.
//   R7  PH = Σ|hg|²; shm = max(0, bl(PH ODER nn) − 24); mh = PH >> shm; mn = nn >> shm;
//       vn = (VT[mitteln ? sh_max : 0][n]·mn) >> 9; wahl = Zahl der i mit (mh << 7) ≥ CW_i·vn, CW = 771, 4185, 25728
//   Kontext aus (nach der Steigung a aus E1, Eingang a_valid/a_in): n' = verloren ? 0 : min(n + 1, 15);
//       dtheta' = verloren ? 0 : wrap32(dtheta + rshr(a·KF68, 10 + sh)), KF68 = 246 724; e' = e_ref; hg' = hg;
//       nn' = nn; cf' wie R3.
//   mant24(re, im) = (re, im) >>> max(0, bl(|re| ODER |im|) − 23); vek/rot: hnap_cordic über cq_*/ca_*.
//   C4 (schlitz_fest.py Kopf „C4“, c4_naht.md §3.3, §4.1): Zähler des Kanalmittels m (ktx_m) getrennt von n,
//       Zeitlagewächter sprung = (tau_sprung > 0) ∧ (m > 0) ∧ (|tau8 − ktx_tau| ≥ tau_sprung); m_e = sprung ? 0 : m;
//       sh_k = min(SHTAB[m_e], sh_max). K mittelt bei mitteln = 1 und m_e > 0 mit dem Gewicht 2^−sh_k (hg und nn),
//       R7 liest VT[…][m_e]; n, sh, Δθ, Grobaufsicht und dtheta' bleiben aus n. Kontext aus zusätzlich
//       m' = verloren ? 0 : (mitteln ? min(m_e + 1, 15) : 1), tau' = tau8. Zweite Rauschsumme PUA = Σ|Y0|² über die
//       16 ungeraden Träger mit |k| ≥ 7 (Zwischenstände der PU-Summe nach i = 15 und nach i = 26: PUA = PU(≤ 15) +
//       PU − PU(≤ 26)), PUS = usat40(PUA + (PUA >> 2) + (PUA >> 3)). Mit ktx_m = ktx_n und tau_sprung = 0 ist jedes
//       Ergebnis wie bis C3.
//
// Wortbreiten (Abweichung vom Bericht des Festkommamodells, aus dessen Formeln abgeleitet): Hg und hg können den
//   Wert +2^17 annehmen (z. B. Y0 = (−2^17, 2^17 − 1) mit REF = −1 + j), der nicht in s18 passt; das Modell rechnet
//   dort ungesättigt weiter. Hier sind Hg und hg deshalb s19 (Wertebereich −131 072 … +131 072), alle Produkte
//   bleiben exakt: steht +2^17 am B-Eingang eines Multiplizierers, wird B = 2^16 und A verdoppelt. Der Kontext hg'
//   geht als s18 hinaus, +2^17 gesättigt auf 2^17 − 1. Das ist bitgleich mit dem Modell, das hg ungesättigt in den
//   Kontext legt und beim nächsten Schlitz nur über hgA = sat18(schieb(ktx.hg, −de)) liest (schlitz_fest.py:639-640;
//   für +2^17 und 2^17 − 1 ist das Ergebnis bei jedem de gleich). Bis 2026-11-27 lief kout_hg wie die Kontextdatei
//   (schlitz_vektoren.py:133) auf 18 bit um; aus +2^17 wurde −2^17 (Befund der Gegenprüfung).
//
// Schnittstellen
//   Auftrag job_valid/job_ready (job_ready = 1 nur im Ruhezustand) mit dem Kontext ein: ktx_n (u4), ktx_dtheta (s32),
//     ktx_e (u4), ktx_nn (u40), ktx_cfr/ktx_cfi (s24) und den Schaltern mitteln, sh_max; alles bei der Annahme
//     übernommen. Der gemittelte Kanal hg des Kontexts wird über kin_rd/kin_addr gelesen (Latenz 1: kin_hg = {Re s18,
//     Im s18} im Takt nach kin_rd); nur bei mitteln = 1 und ktx_n > 0, jede Adresse 0 … 21 genau einmal, aufsteigend,
//     erst nachdem der FFT-Ausgang vollständig ist.
//   Rohfenster raw_valid/raw_idx/raw_re/raw_im = hnap_rx_load out_raw_valid/out_idx/out_re[15:0]/out_im[15:0]
//     (Auftrag job_fft = 0 mit ktx_dtheta). Abstand zweier Werte mindestens 2 Takte (der Lader liefert alle 6), sonst
//     err_raw (auch bei Rohwerten außerhalb der Annahmephase). exp_valid/exp_in: res_exp eines Laderauftrags dieses
//     Schlitzes (done) = e_ref.
//   dtheta_valid (Puls) mit dtheta: Frequenzwort des Schlitzes für den FFT-Auftrag des Referenzsymbols und alle
//     Datensymbole. fft_valid/fft_idx/fft_re/fft_im = hnap_fft64 out_* des gemischten Referenzsymbols (64 Werte in
//     beliebigen Abständen, auch in aufeinanderfolgenden Takten; nur Plätze 1…22 und 42…63 werden verwendet).
//   CORDIC: cq_valid/cq_ready/cq_mode/cq_x/cq_y/cq_angle → hnap_cordic in_*; ca_valid/ca_ready/ca_phase/ca_xr/ca_yr
//     ← out_* (ca_valid nur für eigene Aufträge, Kennung im vorgeschalteten Arbiter). Ein Auftrag zur Zeit,
//     je Schlitz Vektoraufträge p_c, p_g, p_t (ohne Mittelung) bzw. zusätzlich p_d und ein Rotationsauftrag dr.
//   hgr_valid/hgr_idx/hgr_re/hgr_im: Hg dieses Schlitzes (R5), j = 0 … 21, s19.
//   hg_valid (Puls, R7 fertig): wahl, tau8 (s9), pg, pu, ph, nn (u40), sh, verloren, e_ref gültig; ab hier liefert
//     der Leseport hg_addr → hg_re/hg_im (s19, Latenz 1) den Kanal hg für ng_wiener, bis zum nächsten Auftrag.
//   a_valid/a_in (s18): Steigung a aus E1 (ng_eq). Ohne a wird der Kontext nicht fertig und kein neuer Auftrag
//     angenommen; a darf schon vor hg_valid kommen (wird gemerkt). Bei einem abgebrochenen Schlitz a = 0 geben.
//   Kontext aus: kout_we/kout_addr/kout_hg ({Re, Im} je s18, +2^17 auf 2^17 − 1 gesättigt, j = 0 … 21) in der PH-Schleife (nach allen
//     kin-Lesezugriffen, also auch in denselben Speicher möglich); kout_valid (Puls) mit kout_n, kout_dtheta, kout_e,
//     kout_nn, kout_cfr, kout_cfi.
//   C4: ktx_m (u4; Ruhewert = ktx_n), ktx_tau (s9), tau_sprung (u4, 1/8 Abtastwert, 0 = Wächter aus) bei der Annahme
//     übernommen; kin wird nur bei mitteln = 1 und m_e > 0 gelesen. pus (u40) und sprung gelten mit hg_valid wie pu,
//     kout_m (u4) und kout_tau (s9) mit kout_valid.
//   beob_*: Beobachtung der Zwischenwerte für den Prüfstand (BEOB = 1); BEOB = 0 legt sie auf 0. Codes beob_code:
//     0 c (a = Re, b = Im), 1 cm, 2 p_c / dtheta, 3 cf', 4 p_g / verloren, 5 PG / PU, 6 ct, 7 p_t / tau8, 8 p_d / sh,
//     9 dr, 10 nn / e_ref, 11 PH, 12 mh / mn, 13 vn, 14 wahl; beob_y_*: Y0 je Träger i = 0 … 43 (aufsteigend).
//
// Rechenwerk: zwei Multiplizierer 25 × 18 mit A-, B-, M- und P-Register (DSP48E1, Akkumulator im P-Register;
//   Spur 0 Realteile, Spur 1 Imaginärteile). Vor A/B eine Registerstufe für die Operanden (Auswahl), dahinter nur
//   Vorzeichen und Umformung des Eckwerts: Ergebnis 4 Takte nach der Ausgabe eines Operandenpaars im P-Register.
//   Einmal-Rechnungen seriell: mant24 schiebt um 1 bit je Takt, nnA um 1 bit je Takt (neben der hgA-Vorstufe),
//   mh/mn um 1 bit je Takt. hgA wird einmal je Schlitz in einen eigenen Speicher gerechnet (ein Schieber für Re und
//   Im). Speicher im LUT-RAM: Rohwerte 32 × 32, Y0 64 × 36, Hg/hg 32 × 38, hgA 32 × 36; Tafeln schlitz_ref.hex
//   (22 × 2) und schlitz_vt.hex (64 × 9) im LUT.
// Takte (gemessen in ng/tb/ref_est, Lauf voll_128 über 91 Schlitze, ergebnis.txt „Zeiten je Schritt"):
//   c 7 Takte nach dem letzten Rohwert, dtheta_valid weitere 28 … 39 (mant24 seriell + CORDIC), also 488 … 499 Takte
//   nach dem vollständigen Fenster im Ringpuffer (Rohfensterauftrag des Laders 454). Nach dem letzten FFT-Wert:
//   PG/PU/Hg 139, ct und p_t 98 … 110, Kontextfilter 310 … 322 (ohne Mittelung 3), PH und Kontext-Schreiben 48,
//   Matrixwahl 19 … 35 → hg_valid 628 … 652 Takte (mit Mittelung) bzw. 307 … 331 (ohne). Kontext aus 9 Takte nach
//   a_valid. Mit ng_wiener (1 213 Takte) ist H 2 946 … 3 300 Takte nach dem vollständigen Fenster fertig (Grenze
//   8 704 = 68 × CPS_MIN).
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context im Zusammenbau ng_rx_slot, BEOB = 0, nach Verdrahtung
//   bei 10 ns; ng/tb/schlitz_synth/ergebnis.txt, Stand 2026-11-27): 2 890 LUT (156 als LUT-RAM), 2 082 FF, 2 DSP48E1
//   mit AREG = BREG = MREG = PREG = 1, kein Blockspeicher; Wege mit Ziel in ng_ref_est ab +1,550 ns. Die
//   Einzelsynthese in ng/tb/ref_est (2 550 LUT, +1,862 ns) stammt vom RTL vor den Zeitkorrekturen.
`timescale 1ns/1ps
`default_nettype none

module ng_ref_est #(
    parameter REF_FILE = "schlitz_ref.hex",
    parameter VT_FILE  = "schlitz_vt.hex",
    parameter BEOB     = 1
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1
    // Auftrag mit Kontext ein
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [3:0]         ktx_n,
    input  wire [31:0]        ktx_dtheta,
    input  wire [3:0]         ktx_e,
    input  wire [39:0]        ktx_nn,
    input  wire signed [23:0] ktx_cfr,
    input  wire signed [23:0] ktx_cfi,
    input  wire               mitteln,
    input  wire [1:0]         sh_max,
    input  wire [3:0]         ktx_m,        // C4: Zähler des Kanalmittels (Ruhewert = ktx_n)
    input  wire signed [8:0]  ktx_tau,      // C4: Zeitlage tau8 des letzten Schlitzes
    input  wire [3:0]         tau_sprung,   // C4: Schwelle des Zeitlagewächters, 1/8 Abtastwert (0 = aus)
    output wire               kin_rd,
    output wire [4:0]         kin_addr,
    input  wire [35:0]        kin_hg,
    // Rohfenster und Blockexponent (hnap_rx_load)
    input  wire               raw_valid,
    input  wire [5:0]         raw_idx,
    input  wire signed [15:0] raw_re,
    input  wire signed [15:0] raw_im,
    input  wire               exp_valid,
    input  wire [3:0]         exp_in,
    // FFT-Ausgang des gemischten Referenzsymbols (hnap_fft64)
    input  wire               fft_valid,
    input  wire [5:0]         fft_idx,
    input  wire signed [23:0] fft_re,
    input  wire signed [23:0] fft_im,
    // CORDIC (hnap_cordic über Arbiter)
    output wire               cq_valid,
    input  wire               cq_ready,
    output reg                cq_mode,
    output reg  signed [23:0] cq_x,
    output reg  signed [23:0] cq_y,
    output reg  signed [17:0] cq_angle,
    input  wire               ca_valid,
    output wire               ca_ready,
    input  wire signed [17:0] ca_phase,
    input  wire signed [24:0] ca_xr,
    input  wire signed [24:0] ca_yr,
    // Ergebnisse
    output reg                dtheta_valid,
    output reg  [31:0]        dtheta,
    output reg                hgr_valid,
    output reg  [4:0]         hgr_idx,
    output reg  signed [18:0] hgr_re,
    output reg  signed [18:0] hgr_im,
    output reg                hg_valid,
    output reg  [1:0]         wahl,
    output reg  signed [8:0]  tau8,
    output reg  [39:0]        pg,
    output reg  [39:0]        pu,
    output reg  [39:0]        ph,
    output reg  [39:0]        nn,
    output reg  [1:0]         sh,
    output reg                verloren,
    output reg  [3:0]         e_ref,
    output reg  [39:0]        pus,          // C4: zweite Rauschsumme (gilt mit hg_valid)
    output reg                sprung,       // C4: Zeitlagewächter hat ausgelöst (gilt mit hg_valid)
    input  wire [4:0]         hg_addr,
    output reg  signed [18:0] hg_re,
    output reg  signed [18:0] hg_im,
    // Steigung a aus E1
    input  wire               a_valid,
    input  wire signed [17:0] a_in,
    // Kontext aus
    output reg                kout_we,
    output reg  [4:0]         kout_addr,
    output reg  [35:0]        kout_hg,
    output reg                kout_valid,
    output reg  [3:0]         kout_n,
    output reg  [31:0]        kout_dtheta,
    output reg  [3:0]         kout_e,
    output reg  [39:0]        kout_nn,
    output reg  signed [23:0] kout_cfr,
    output reg  signed [23:0] kout_cfi,
    output reg  [3:0]         kout_m,       // C4
    output reg  signed [8:0]  kout_tau,     // C4
    output wire               busy,
    output reg                err_raw,
    // Beobachtung (Prüfstand)
    output wire               beob_valid,
    output wire [3:0]         beob_code,
    output wire [47:0]        beob_a,
    output wire [47:0]        beob_b,
    output wire               beob_y_valid,
    output wire [5:0]         beob_y_idx,
    output wire [17:0]        beob_y_re,
    output wire [17:0]        beob_y_im
);
    // ================================================================ Konstanten
    localparam [17:0]        GROB_SCHWELLE = 18'd61681;
    localparam signed [24:0] KF68          = 25'sd246724;
    localparam signed [18:0] CW0           = 19'sd771;
    localparam signed [18:0] CW1           = 19'sd4185;
    localparam signed [18:0] CW2           = 19'sd25728;
    localparam signed [18:0] ECKE          = 19'sd131072;     // +2^17: einziger Wert von Hg/hg außerhalb s18

    localparam [5:0] S_IDLE = 6'd0,  S_RAW  = 6'd1,  S_RAWD = 6'd2,  S_M1   = 6'd3,  S_M2   = 6'd4,  S_M3   = 6'd5,
                     S_CQ   = 6'd6,  S_CA   = 6'd7,  S_GROB = 6'd8,  S_FFTW = 6'd9,  S_PG   = 6'd10, S_PGD  = 6'd11,
                     S_CT   = 6'd12, S_CTD  = 6'd13, S_KA   = 6'd14, S_K1   = 6'd15, S_K1D  = 6'd16, S_K2   = 6'd17,
                     S_K2D  = 6'd18, S_K2E  = 6'd19, S_NM1  = 6'd20, S_NM2  = 6'd21, S_NM3  = 6'd22, S_PH   = 6'd23,
                     S_PHD  = 6'd24, S_R7A  = 6'd25, S_R7B  = 6'd26, S_R7S  = 6'd27, S_R7M  = 6'd28, S_R7C  = 6'd29,
                     S_R7D  = 6'd30, S_R7E  = 6'd31, S_R7F  = 6'd32, S_R7G  = 6'd33, S_R7H  = 6'd34, S_WA   = 6'd35,
                     S_KFA  = 6'd36, S_KFB  = 6'd37, S_KFC  = 6'd38, S_GROA = 6'd39;
    // CORDIC-Aufrufe
    localparam [2:0] R_C = 3'd0, R_G = 3'd1, R_T = 3'd2, R_D = 3'd3, R_R = 3'd4;

    // ================================================================ Hilfsfunktionen
    function [5:0] bl48;                    // Bitlänge, 0 für 0
        input [47:0] v;
        integer k;
        begin
            bl48 = 6'd0;
            for (k = 0; k < 48; k = k + 1)
                if (v[k])
                    bl48 = k[5:0] + 6'd1;
        end
    endfunction

    function [47:0] abs48;
        input [47:0] v;
        begin
            abs48 = v[47] ? (~v + 48'd1) : v;
        end
    endfunction

    function [1:0] shtab;                   // SHTAB = 0, 1, 2, 2, 2, 3, 3, …
        input [3:0] n;
        begin
            if (n == 4'd0)      shtab = 2'd0;
            else if (n == 4'd1) shtab = 2'd1;
            else if (n <= 4'd4) shtab = 2'd2;
            else                shtab = 2'd3;
        end
    endfunction

    function [1:0] min2;
        input [1:0] a;
        input [1:0] b;
        begin
            min2 = (a < b) ? a : b;
        end
    endfunction

    function signed [17:0] sat18_40;
        input signed [39:0] v;
        begin
            if (v > 40'sd131071)       sat18_40 = 18'sd131071;
            else if (v < -40'sd131072) sat18_40 = -18'sd131072;
            else                       sat18_40 = v[17:0];
        end
    endfunction

    // Vorzeichenerweiterung auf die Operandenbreiten (A s25, B s19)
    function signed [24:0] xa16;
        input signed [15:0] v;
        begin
            xa16 = {{9{v[15]}}, v};
        end
    endfunction
    function signed [24:0] xa18;
        input signed [17:0] v;
        begin
            xa18 = {{7{v[17]}}, v};
        end
    endfunction
    function signed [24:0] xa19;
        input signed [18:0] v;
        begin
            xa19 = {{6{v[18]}}, v};
        end
    endfunction
    function signed [18:0] xb16;
        input signed [15:0] v;
        begin
            xb16 = {{3{v[15]}}, v};
        end
    endfunction
    function signed [18:0] xb18;
        input signed [17:0] v;
        begin
            xb18 = {v[17], v};
        end
    endfunction


    // ================================================================ Tafeln
    (* rom_style = "distributed" *)
    reg [1:0] ref_rom [0:31];
    (* rom_style = "distributed" *)
    reg [8:0] vt_rom [0:63];
    integer ti;
    initial begin
        for (ti = 0; ti < 32; ti = ti + 1)
            ref_rom[ti] = 2'd0;
        $readmemh(REF_FILE, ref_rom, 0, 21);
        $readmemh(VT_FILE, vt_rom);
    end

    // ================================================================ Register
    reg  [5:0]         st;
    reg  [2:0]         ruf;
    reg  [5:0]         ix;                  // Schleifenzähler i bzw. j
    reg  [2:0]         cc;                  // Takt innerhalb eines Schleifenschritts
    // Kontext ein, Schalter
    reg  [3:0]         kn;
    reg  [31:0]        kdth;
    reg  [3:0]         ke;
    reg  [39:0]        knn;
    reg  signed [23:0] kcfr;
    reg  signed [23:0] kcfi;
    reg                msw;                 // Schalter mitteln
    reg  [3:0]         km;                  // C4: Zähler des Kanalmittels am Eingang
    reg  signed [8:0]  ktau;                // C4: Zeitlage des letzten Schlitzes
    reg  [3:0]         tsw;                 // C4: Schwelle des Wächters
    reg  [3:0]         me;                  // C4: m_e = sprung ? 0 : m
    reg  [1:0]         shk;                 // C4: Gewicht des Kanalmittels sh_k = min(SHTAB[m_e], sh_max)
    reg  [39:0]        pu15;                // C4: PU-Zwischenstand nach i = 15 (ungerade Träger k = −21 … −7)
    reg  [39:0]        pu26;                // C4: PU-Zwischenstand nach i = 26 (dazu k = −5 … +5)
    reg  [39:0]        pua;                 // C4: PUA
    reg                pus_ld;
    reg                anf;                 // n = 0
    reg  [1:0]         shmax;
    reg  [1:0]         shc;                 // Gewicht der Grobaufsicht
    reg                e_ok;
    reg  signed [4:0]  de;
    // nnA (seriell)
    reg  [40:0]        nna;
    reg  [4:0]         nna_n;               // verbleibende Schiebeschritte
    reg                nna_l;               // 1 = links (de > 0)
    reg                nna_ok;
    // Rohfenster
    reg                rv_r;
    reg  [5:0]         ridx_r;
    reg  signed [15:0] rre_r;
    reg  signed [15:0] rim_r;
    reg                rs1;                 // zweiter Produkttakt des Werts ridx
    reg                r63;
    reg  signed [15:0] rcur_re;
    reg  signed [15:0] rcur_im;
    reg  signed [15:0] rold_im;
    // FFT-Aufnahme
    reg                fv1;
    reg  [5:0]         fidx1;
    reg  signed [23:0] fre1;
    reg  signed [23:0] fim1;
    reg                fft_ok;
    // mant24, Bitlänge, serielle Schieber
    reg  signed [47:0] mx;
    reg  signed [47:0] my;
    reg  [47:0]        blq;                 // Eingang der Bitlängenbestimmung
    reg  [4:0]         msh;
    reg  signed [23:0] cm_r;
    reg  signed [23:0] cm_i;
    reg  signed [23:0] cf_r;
    reg  signed [23:0] cf_i;
    // Schleifenwerte
    reg  signed [17:0] yv_r;
    reg  signed [17:0] yv_i;
    reg                hgw_en;
    reg  [4:0]         hgw_a;
    reg  [37:0]        hgw_d;
    reg  signed [18:0] cur_r;
    reg  signed [18:0] cur_i;
    reg  signed [18:0] prv_r;
    reg  signed [18:0] prv_i;
    reg                prv_re, prv_ie;      // prv = +2^17 (Eckwert)
    reg  signed [17:0] hin;                 // Eingang des hgA-Schiebers (Register)
    reg  signed [33:0] ta;                  // Zwischenstufe des hgA-Schiebers
    reg                dpos, dneg;          // de > 0, de < 0
    reg  [3:0]         dsl, dsr;            // de bzw. −de
    reg  signed [33:0] drc;                 // 2^(−de−1)
    reg  signed [17:0] kim;
    reg  signed [17:0] hgar;
    reg                hgaw_en;
    reg  [4:0]         hgaw_a;
    reg  [35:0]        hgaw_d;
    reg  signed [17:0] hga_r;
    reg  signed [17:0] hga_i;
    reg  signed [18:0] hgj_r;
    reg  signed [18:0] hgj_i;
    reg  signed [17:0] drr;
    reg  signed [17:0] dri;
    reg  signed [18:0] hgv_r;
    reg  signed [18:0] hgv_i;
    reg                hgv_re, hgv_ie;      // hgv = +2^17 (Eckwert)
    reg  [4:0]         shm;
    reg  [39:0]        mhs;
    reg  [39:0]        mns;
    reg                m_lade, m_schieb;    // eigene Steuerregister für mhs/mns (Zeitreserve: nicht an der Zustandsdekodierung)
    reg  [23:0]        mh;
    reg  [23:0]        mn;
    reg  [23:0]        vn;
    reg                w0;
    reg                w1;
    reg                a_pend;
    reg  signed [17:0] a_val;
    reg  signed [39:0] dsh;
    reg  signed [41:0] ndr_r;               // rshr(PU − nnA, sh)
    reg  signed [24:0] gr_rr, gr_ir;        // rshr(cm − cf, shc)
    // K2-Verbraucher
    reg                c1v;
    reg  [4:0]         c1idx;
    reg  signed [17:0] hgk_r;               // hgR
    reg  signed [17:0] hgk_i;
    reg                c2v;
    reg  [4:0]         c2idx;
    reg  signed [17:0] hgk2_r;
    reg  signed [17:0] hgk2_i;
    reg  signed [19:0] dk_r;                // Hg − hgR
    reg  signed [19:0] dk_i;
    // Beobachtung
    reg                ev_v;
    reg  [3:0]         ev_code;
    reg  [47:0]        ev_a;
    reg  [47:0]        ev_b;
    reg                ey_v;
    reg  [5:0]         ey_idx;
    reg  [17:0]        ey_re;
    reg  [17:0]        ey_im;

    // Eingangsregister der Daten ohne Reset (gültig über rv_r bzw. fv1, die zurückgesetzt werden): so hängt ihr
    // Takteingang nicht am stark verzweigten Reset (Zeitreserve, ng/tb/schlitz_synth)
    always @(posedge clk) begin
        ridx_r <= raw_idx;
        rre_r  <= raw_re;
        rim_r  <= raw_im;
        fidx1  <= fft_idx;
        fre1   <= fft_re;
        fim1   <= fft_im;
    end

    // ================================================================ Speicher (LUT-RAM)
    (* ram_style = "distributed" *)
    reg  [31:0]        rbuf [0:31];         // Rohwerte r[0 … 31]
    (* ram_style = "distributed" *)
    reg  [35:0]        ybuf [0:63];         // Y0 je Träger i = 0 … 43
    (* ram_style = "distributed" *)
    reg  [37:0]        hgbuf [0:31];        // Hg, nach K2 hg (je s19)
    (* ram_style = "distributed" *)
    reg  [35:0]        hgamem [0:31];       // hgA (je s18)

    wire [31:0] rold_w  = rbuf[ridx_r[4:0]];
    wire [35:0] ybuf_q  = ybuf[ix];
    wire        k2_lauf = (st == S_K2) || (st == S_K2D);
    wire [4:0]  hg_ra   = k2_lauf ? c1idx : ix[4:0];
    wire [37:0] hgbuf_q = hgbuf[hg_ra];
    wire signed [18:0] hgq_r = hgbuf_q[37:19];
    wire signed [18:0] hgq_i = hgbuf_q[18:0];
    wire [37:0] hgx_q   = hgbuf[hg_addr];           // Leseport für ng_wiener (eigener Port)
    wire [35:0] hga_q   = hgamem[ix[4:0]];

    // FFT-Platz → Trägerindex i (Plätze 42 … 63 = Träger −22 … −1, 1 … 22 = Träger +1 … +22)
    wire        y_used = (fidx1 >= 6'd42) || ((fidx1 >= 6'd1) && (fidx1 <= 6'd22));
    wire [5:0]  y_i    = (fidx1 >= 6'd42) ? (fidx1 - 6'd42) : (fidx1 + 6'd21);
    wire signed [24:0] y_sr = ($signed({fre1[23], fre1}) + 25'sd2) >>> 2;
    wire signed [24:0] y_si = ($signed({fim1[23], fim1}) + 25'sd2) >>> 2;
    wire signed [17:0] y0r  = (y_sr > 25'sd131071) ? 18'sd131071 : ((y_sr < -25'sd131072) ? -18'sd131072 : y_sr[17:0]);
    wire signed [17:0] y0i  = (y_si > 25'sd131071) ? 18'sd131071 : ((y_si < -25'sd131072) ? -18'sd131072 : y_si[17:0]);

    always @(posedge clk) begin
        if (rv_r && !ridx_r[5])
            rbuf[ridx_r[4:0]] <= {rre_r, rim_r};
        if (fv1 && y_used)
            ybuf[y_i] <= {y0r, y0i};
        if (hgw_en)
            hgbuf[hgw_a] <= hgw_d;
        if (hgaw_en)
            hgamem[hgaw_a] <= hgaw_d;
        hg_re <= hgx_q[37:19];
        hg_im <= hgx_q[18:0];
    end

    // ================================================================ Rechenwerk (zwei Spuren, DSP48E1)
    // Stufe 0 (kombinatorisch): Operandenauswahl o_*; Stufe P: Register; Stufe 1: A/B-Register (Vorzeichen, Eckwert);
    // Stufe 2: M-Register; Stufe 3: P-Register. t3 = 1 im Takt, in dem P das Ergebnis einer Gruppe (o_l) hält.
    reg                o_v0, o_f0, o_n0, o_v1, o_f1, o_n1, o_l, o_t0, o_t1;
    reg  signed [24:0] o_x0, o_x1;          // A vor Vorzeichen
    reg  signed [18:0] o_y0, o_y1;          // B (s19; +2^17 wird umgeformt)
    reg                pv0, pv1, pf0, pf1, pn0, pn1, ptr0, ptr1, pl;
    reg  [4:0]         pidx;
    reg  signed [24:0] px0, px1;
    reg  signed [17:0] pb0, pb1;
    reg  signed [24:0] a0_r, a1_r;
    reg  signed [17:0] b0_r, b1_r;
    reg  signed [42:0] m0_r, m1_r;
    reg  signed [47:0] p0, p1;
    reg                v1_0, v1_1, f1_0, f1_1, l1, v2_0, v2_1, f2_0, f2_1, l2, t3;
    reg  [4:0]         idx1, idx2, idx3;

    wire signed [24:0] ax0   = pn0 ? -px0 : px0;
    wire signed [24:0] ax1   = pn1 ? -px1 : px1;
    wire               leer  = !(pv0 || pv1 || v1_0 || v1_1 || v2_0 || v2_1);

    always @(posedge clk) begin
        px0  <= o_x0;
        px1  <= o_x1;
        pn0  <= o_n0;
        pn1  <= o_n1;
        ptr0 <= o_t0;
        ptr1 <= o_t1;
        pb0  <= o_t0 ? 18'sd65536 : o_y0[17:0];
        pb1  <= o_t1 ? 18'sd65536 : o_y1[17:0];
        pidx <= ix[4:0];
        a0_r <= ptr0 ? (ax0 <<< 1) : ax0;
        a1_r <= ptr1 ? (ax1 <<< 1) : ax1;
        b0_r <= pb0;
        b1_r <= pb1;
        m0_r <= a0_r * b0_r;
        m1_r <= a1_r * b1_r;
        if (v2_0)
            p0 <= (f2_0 ? 48'sd0 : p0) + {{5{m0_r[42]}}, m0_r};
        if (v2_1)
            p1 <= (f2_1 ? 48'sd0 : p1) + {{5{m1_r[42]}}, m1_r};
        idx1 <= pidx;
        idx2 <= idx1;
        idx3 <= idx2;
    end

    always @(posedge clk) begin
        if (rst) begin
            pv0 <= 1'b0; pv1 <= 1'b0; pf0 <= 1'b0; pf1 <= 1'b0; pl <= 1'b0;
            v1_0 <= 1'b0; v1_1 <= 1'b0; f1_0 <= 1'b0; f1_1 <= 1'b0; l1 <= 1'b0;
            v2_0 <= 1'b0; v2_1 <= 1'b0; f2_0 <= 1'b0; f2_1 <= 1'b0; l2 <= 1'b0; t3 <= 1'b0;
        end else begin
            pv0  <= o_v0; pv1  <= o_v1; pf0  <= o_f0; pf1  <= o_f1; pl <= o_v0 & o_l;
            v1_0 <= pv0;  v1_1 <= pv1;  f1_0 <= pf0;  f1_1 <= pf1;  l1 <= pl;
            v2_0 <= v1_0; v2_1 <= v1_1; f2_0 <= f1_0; f2_1 <= f1_1; l2 <= l1;
            t3   <= v2_0 & l2;
        end
    end

    // ---------------------------------------------------------------- Operanden je Schritt
    // Auswahlbedingungen aus ix, einen Takt verzögert (ix wechselt im letzten Takt eines Schritts, benutzt werden
    // sie erst ab Takt 1 des nächsten)
    reg         pg_ev;                                          // gerader Träger
    reg         ct_pr;                                          // Paar (j − 1, j)
    always @(posedge clk) begin
        pg_ev <= (ix < 6'd22) ? ~ix[0] : ix[0];
        ct_pr <= (ix != 6'd0) && (ix != 6'd11);
    end
    wire [8:0]  vt    = vt_rom[{msw ? shmax : 2'd0, me}];

    always @* begin
        o_v0 = 1'b0; o_f0 = 1'b0; o_n0 = 1'b0; o_x0 = 25'sd0; o_y0 = 19'sd0;
        o_v1 = 1'b0; o_f1 = 1'b0; o_n1 = 1'b0; o_x1 = 25'sd0; o_y1 = 19'sd0; o_l = 1'b0; o_t0 = 1'b0; o_t1 = 1'b0;
        case (st)
        S_RAW: begin
            // c_r += cur_r·old_r + cur_i·old_i;  c_i += cur_i·old_r − cur_r·old_i
            if (rv_r && ridx_r[5]) begin
                o_v0 = 1'b1; o_v1 = 1'b1;
                o_f0 = (ridx_r[4:0] == 5'd0); o_f1 = (ridx_r[4:0] == 5'd0);
                o_x0 = xa16(rre_r); o_y0 = xb16(rold_w[31:16]);
                o_x1 = xa16(rim_r); o_y1 = xb16(rold_w[31:16]);
            end else if (rs1) begin
                o_v0 = 1'b1; o_v1 = 1'b1;
                o_x0 = xa16(rcur_im); o_y0 = xb16(rold_im);
                o_x1 = xa16(rcur_re); o_y1 = xb16(rold_im); o_n1 = 1'b1;
            end
        end
        S_PG: begin
            // PG (Spur 0, gerade Träger), PU (Spur 1, ungerade): Yr², dann Yi²
            if (cc != 3'd0) begin
                if (pg_ev) begin
                    o_v0 = 1'b1; o_f0 = (ix == 6'd0) && (cc == 3'd1);
                    o_x0 = xa18((cc == 3'd1) ? yv_r : yv_i); o_y0 = xb18((cc == 3'd1) ? yv_r : yv_i);
                end else begin
                    o_v1 = 1'b1; o_f1 = (ix == 6'd1) && (cc == 3'd1);
                    o_x1 = xa18((cc == 3'd1) ? yv_r : yv_i); o_y1 = xb18((cc == 3'd1) ? yv_r : yv_i);
                end
            end
        end
        S_CT: begin
            // ct += cur·conj(prv): Re = cr·pr + ci·pi, Im = ci·pr − cr·pi
            if (ct_pr && cc == 3'd1) begin
                o_v0 = 1'b1; o_v1 = 1'b1; o_f0 = (ix == 6'd1); o_f1 = (ix == 6'd1);
                o_x0 = xa19(cur_r); o_y0 = prv_r; o_t0 = prv_re;
                o_x1 = xa19(cur_i); o_y1 = prv_r; o_t1 = prv_re;
            end else if (ct_pr && cc == 3'd2) begin
                o_v0 = 1'b1; o_v1 = 1'b1;
                o_x0 = xa19(cur_i); o_y0 = prv_i; o_t0 = prv_ie;
                o_x1 = xa19(cur_r); o_y1 = prv_i; o_t1 = prv_ie; o_n1 = 1'b1;
            end
        end
        S_K1: begin
            // Σ Hg·conj(hgA)
            if (cc == 3'd1) begin
                o_v0 = 1'b1; o_v1 = 1'b1; o_f0 = (ix == 6'd0); o_f1 = (ix == 6'd0);
                o_x0 = xa19(hgj_r); o_y0 = xb18(hga_r);
                o_x1 = xa19(hgj_i); o_y1 = xb18(hga_r);
            end else if (cc == 3'd2) begin
                o_v0 = 1'b1; o_v1 = 1'b1;
                o_x0 = xa19(hgj_i); o_y0 = xb18(hga_i);
                o_x1 = xa19(hgj_r); o_y1 = xb18(hga_i); o_n1 = 1'b1;
            end
        end
        S_K2: begin
            // hgA·dr: Re = Ar·drr − Ai·dri, Im = Ar·dri + Ai·drr (je j eine Gruppe)
            if (cc == 3'd1) begin
                o_v0 = 1'b1; o_v1 = 1'b1; o_f0 = 1'b1; o_f1 = 1'b1;
                o_x0 = xa18(hga_r); o_y0 = xb18(drr);
                o_x1 = xa18(hga_r); o_y1 = xb18(dri);
            end else if (cc == 3'd2) begin
                o_v0 = 1'b1; o_v1 = 1'b1; o_l = 1'b1;
                o_x0 = xa18(hga_i); o_y0 = xb18(dri); o_n0 = 1'b1;
                o_x1 = xa18(hga_i); o_y1 = xb18(drr);
            end
        end
        S_PH: begin
            if (cc == 3'd1) begin
                o_v0 = 1'b1; o_v1 = 1'b1; o_f0 = (ix == 6'd0); o_f1 = (ix == 6'd0);
                o_x0 = xa19(hgv_r); o_y0 = hgv_r; o_t0 = hgv_re;
                o_x1 = xa19(hgv_i); o_y1 = hgv_i; o_t1 = hgv_ie;
            end
        end
        S_R7C: begin
            o_v0 = 1'b1; o_f0 = 1'b1;
            o_x0 = $signed({1'b0, mn}); o_y0 = $signed({10'd0, vt});
        end
        S_R7E: begin
            o_v0 = 1'b1; o_f0 = 1'b1; o_v1 = 1'b1; o_f1 = 1'b1;
            o_x0 = $signed({1'b0, vn}); o_y0 = CW0;
            o_x1 = $signed({1'b0, vn}); o_y1 = CW1;
        end
        S_R7G: begin
            o_v0 = 1'b1; o_f0 = 1'b1;
            o_x0 = $signed({1'b0, vn}); o_y0 = CW2;
        end
        S_KFA: begin
            o_v0 = 1'b1; o_f0 = 1'b1;
            o_x0 = KF68; o_y0 = xb18(a_val);
        end
        default: ;
        endcase
    end

    // ================================================================ abgeleitete Größen
    wire [5:0]  blw     = bl48(blq);
    wire [5:0]  blw23   = blw - 6'd23;
    wire [5:0]  blw24   = blw - 6'd24;
    // Frequenzwort aus p_c
    wire [31:0] dth_neu = anf ? (kdth + {{5{ca_phase[17]}}, ca_phase, 9'd0}) : kdth;
    // Grobaufsicht cf' = cf + rshr(cm − cf, shc)
    wire signed [24:0] gd_r = $signed({cm_r[23], cm_r}) - $signed({kcfr[23], kcfr});
    wire signed [24:0] gd_i = $signed({cm_i[23], cm_i}) - $signed({kcfi[23], kcfi});
    wire signed [24:0] gr_r = (shc == 2'd0) ? gd_r : ((gd_r + (25'sd1 <<< (shc - 2'd1))) >>> shc);
    wire signed [24:0] gr_i = (shc == 2'd0) ? gd_i : ((gd_i + (25'sd1 <<< (shc - 2'd1))) >>> shc);
    wire signed [24:0] cfn_r = $signed({kcfr[23], kcfr}) + gr_rr;
    wire signed [24:0] cfn_i = $signed({kcfi[23], kcfi}) + gr_ir;
    // Grobaufsicht: |p_g| > Schwelle
    wire [17:0] pg_abs  = ca_phase[17] ? (18'd0 - ca_phase) : ca_phase;
    // Zeitlage tau8 = −rshr(p_t, 10) − 16
    wire signed [18:0] pt_r = $signed({ca_phase[17], ca_phase}) + 19'sd512;
    wire signed [18:0] pt_h = pt_r >>> 10;                              // −128 … +128
    wire signed [9:0]  pt_s = pt_h[9:0];
    wire signed [9:0]  tau_n = -pt_s - 10'sd16;
    // C4 Zeitlagewächter (aus tau_n im Takt von R_T): tau8 in −144 … +112, ktx_tau s9 → Differenz s11
    wire signed [10:0] tdif  = $signed({tau_n[9], tau_n}) - $signed({{2{ktau[8]}}, ktau});
    wire [10:0]        tabs  = tdif[10] ? (11'd0 - tdif) : tdif;
    wire               spr_n = (tsw != 4'd0) && (km != 4'd0) && (tabs >= {7'd0, tsw});
    wire [3:0]         me_n  = spr_n ? 4'd0 : km;
    // C4 PUS = usat40(PUA + (PUA >> 2) + (PUA >> 3))
    wire [41:0]        pus_s = {2'b00, pua} + {4'b0000, pua[39:2]} + {5'b00000, pua[39:3]};
    // Hg aus Y0 und REF (a = ±1, b = ±1)
    wire [4:0]  hgw_jw  = ix[5:1];                                       // j = i/2 bzw. (i − 1)/2
    wire [1:0]  refj    = ref_rom[hgw_jw];
    wire signed [19:0] yr20 = $signed({{2{yv_r[17]}}, yv_r});
    wire signed [19:0] yi20 = $signed({{2{yv_i[17]}}, yv_i});
    wire signed [19:0] yar  = refj[0] ? -yr20 : yr20;                    // a·Yr
    wire signed [19:0] yai  = refj[0] ? -yi20 : yi20;                    // a·Yi
    wire signed [19:0] ybr  = refj[1] ? -yr20 : yr20;                    // b·Yr
    wire signed [19:0] ybi  = refj[1] ? -yi20 : yi20;                    // b·Yi
    wire signed [19:0] hgc_r = (yar + ybi + 20'sd1) >>> 1;
    wire signed [19:0] hgc_i = (yai - ybr + 20'sd1) >>> 1;
    // hgA aus dem Kontext: ein Schieber für Re und Im in zwei Stufen, Schiebesteuerung je Schlitz vorab dekodiert
    //   Stufe a: ta = de > 0 ? hin << de : (de < 0 ? hin + 2^(−de−1) : hin);  Stufe b: sat18(ta) bzw. ta >>> −de
    wire signed [33:0] hin34 = $signed({{16{hin[17]}}, hin});
    wire signed [33:0] ta_n  = dpos ? (hin34 <<< dsl) : (dneg ? (hin34 + drc) : hin34);
    wire signed [33:0] tb_s  = ta >>> dsr;
    wire signed [17:0] hga_o = dpos ? ((ta > 34'sd131071) ? 18'sd131071 : ((ta < -34'sd131072) ? -18'sd131072 : ta[17:0]))
                                    : (dneg ? tb_s[17:0] : ta[17:0]);
    // K2: hgR = sat18(rshr(P, 16)) (|P| < 2^35), hg = hgR + rshr(Hg − hgR, sh)
    wire signed [39:0] p0_40 = $signed(p0[39:0]);
    wire signed [39:0] p1_40 = $signed(p1[39:0]);
    wire signed [39:0] k2s_r = (p0_40 + 40'sd32768) >>> 16;
    wire signed [39:0] k2s_i = (p1_40 + 40'sd32768) >>> 16;
    wire signed [19:0] dkr_r = (shk == 2'd0) ? dk_r : ((dk_r + (20'sd1 <<< (shk - 2'd1))) >>> shk);
    wire signed [19:0] dkr_i = (shk == 2'd0) ? dk_i : ((dk_i + (20'sd1 <<< (shk - 2'd1))) >>> shk);
    wire signed [19:0] hgn_r = $signed({{2{hgk2_r[17]}}, hgk2_r}) + dkr_r;
    wire signed [19:0] hgn_i = $signed({{2{hgk2_i[17]}}, hgk2_i}) + dkr_i;
    // nnA (Anfangswert): links = ktx_nn, rechts = ktx_nn + 2^(2|de| − 1)
    wire [4:0]  dabs    = de[4] ? (5'd0 - de) : de;
    wire [5:0]  sa2     = {dabs, 1'b0};                                  // 2|de| (0 … 30)
    wire [40:0] nna_rnd = {1'b0, knn} + ((sa2 == 6'd0) ? 41'd0 : (41'd1 << (sa2 - 6'd1)));
    // nn = nnA + rshr(PU − nnA, sh)
    wire signed [41:0] nd   = $signed({2'b00, pu}) - $signed({1'b0, nna});
    wire signed [41:0] ndr  = (shk == 2'd0) ? nd : ((nd + (42'sd1 <<< (shk - 2'd1))) >>> shk);
    wire signed [41:0] nn_m = $signed({1'b0, nna}) + ndr_r;
    // R7
    wire signed [39:0] mh7  = $signed({9'd0, mh, 7'd0});
    // dtheta' = dtheta + rshr(a·KF68, 10 + sh) (|a·KF68| < 2^35)
    wire [3:0]  kf_s    = 4'd10 + {2'd0, sh};
    wire signed [39:0] kf_r = (p0_40 + (40'sd1 <<< (kf_s - 4'd1))) >>> kf_s;

    assign job_ready = (st == S_IDLE);
    assign busy      = (st != S_IDLE);
    assign cq_valid  = (st == S_CQ);
    assign ca_ready  = (st == S_CA);
    assign kin_rd    = (st == S_KA) && (cc == 3'd0);
    assign kin_addr  = ix[4:0];

    // ================================================================ Ablauf
    always @(posedge clk) begin
        dtheta_valid <= 1'b0;
        hg_valid     <= 1'b0;
        kout_valid   <= 1'b0;
        kout_we      <= 1'b0;
        hgr_valid    <= 1'b0;
        hgw_en       <= 1'b0;
        hgaw_en      <= 1'b0;
        ev_v         <= 1'b0;
        ey_v         <= 1'b0;
        m_lade       <= 1'b0;
        m_schieb     <= 1'b0;
        pus_ld       <= 1'b0;
        if (pus_ld)
            pus <= pus_s[41:40] != 2'b00 ? 40'hFF_FFFF_FFFF : pus_s[39:0];
        // C4: Zwischenstände der PU-Summe (Spur 1); das Produkt des Operandenpaars aus Takt T steht ab T + 4 in p1,
        // gelesen wird je im zweiten Takt des übernächsten ungeraden Trägers (i = 17 bzw. 28), vor dessen Produkt
        if (st == S_PG && cc == 3'd1 && ix == 6'd17)
            pu15 <= p1[39:0];
        if (st == S_PG && cc == 3'd1 && ix == 6'd28)
            pu26 <= p1[39:0];
        if (rst) begin
            st       <= S_IDLE;
            ruf      <= R_C;
            ix       <= 6'd0;
            cc       <= 3'd0;
            rv_r     <= 1'b0;
            rs1      <= 1'b0;
            r63      <= 1'b0;
            fv1      <= 1'b0;
            fft_ok   <= 1'b0;
            e_ok     <= 1'b0;
            a_pend   <= 1'b0;
            err_raw  <= 1'b0;
            verloren <= 1'b0;
            nna_n    <= 5'd0;
            nna_ok   <= 1'b0;
            c1v      <= 1'b0;
            c2v      <= 1'b0;
        end else begin
            // -------------------------------------------------------- Eingänge
            rv_r   <= raw_valid && (st == S_RAW);
            if (raw_valid && (st != S_RAW))
                err_raw <= 1'b1;
            fv1   <= fft_valid && (st != S_IDLE) && !fft_ok;
            if (fv1) begin
                if (fidx1 == 6'd63)
                    fft_ok <= 1'b1;
                if (y_used) begin
                    ey_v   <= 1'b1;
                    ey_idx <= y_i;
                    ey_re  <= y0r;
                    ey_im  <= y0i;
                end
            end
            if (exp_valid && (st != S_IDLE)) begin
                e_ref <= exp_in;
                e_ok  <= 1'b1;
            end
            if (a_valid && (st != S_IDLE)) begin
                a_pend <= 1'b1;
                a_val  <= a_in;
            end
            // -------------------------------------------------------- nnA seriell (1 bit je Takt)
            if (nna_n != 5'd0) begin
                nna_n <= nna_n - 5'd1;
                if (nna_l)
                    nna <= nna[39] ? {1'b0, 40'hFF_FFFF_FFFF} : {nna[39:0], 1'b0};
                else
                    nna <= {1'b0, nna[40:1]};
                if (nna_n == 5'd1)
                    nna_ok <= 1'b1;
            end
            // -------------------------------------------------------- mh/mn: Laden in S_R7A, Schieben in S_R7S
            if (m_lade) begin
                mhs <= ph;
                mns <= nn;
            end else if (m_schieb) begin
                mhs <= {1'b0, mhs[39:1]};
                mns <= {1'b0, mns[39:1]};
            end
            // -------------------------------------------------------- K2-Verbraucher: hgR, Hg − hgR, hg
            c1v <= t3 && k2_lauf;
            if (t3) begin
                c1idx <= idx3;
                hgk_r <= sat18_40(k2s_r);
                hgk_i <= sat18_40(k2s_i);
            end
            c2v <= c1v;
            if (c1v) begin
                c2idx  <= c1idx;
                hgk2_r <= hgk_r;
                hgk2_i <= hgk_i;
                dk_r   <= $signed({hgq_r[18], hgq_r}) - $signed({{2{hgk_r[17]}}, hgk_r});
                dk_i   <= $signed({hgq_i[18], hgq_i}) - $signed({{2{hgk_i[17]}}, hgk_i});
            end
            if (c2v) begin
                hgw_en <= 1'b1;
                hgw_a  <= c2idx;
                hgw_d  <= {hgn_r[18:0], hgn_i[18:0]};
            end

            case (st)
            // -------------------------------------------------------- Annahme
            S_IDLE: begin
                if (job_valid) begin
                    kn       <= ktx_n;
                    kdth     <= ktx_dtheta;
                    ke       <= ktx_e;
                    knn      <= ktx_nn;
                    kcfr     <= ktx_cfr;
                    kcfi     <= ktx_cfi;
                    msw      <= mitteln;
                    km       <= ktx_m;
                    ktau     <= ktx_tau;
                    tsw      <= tau_sprung;
                    anf      <= (ktx_n == 4'd0);
                    shmax    <= sh_max;
                    sh       <= min2(shtab(ktx_n), sh_max);
                    shc      <= min2(shtab(ktx_n - 4'd1), sh_max);
                    fft_ok   <= 1'b0;
                    e_ok     <= 1'b0;
                    a_pend   <= 1'b0;
                    r63      <= 1'b0;
                    rs1      <= 1'b0;
                    err_raw  <= 1'b0;
                    verloren <= 1'b0;
                    nna_ok   <= 1'b0;
                    st       <= S_RAW;
                end
            end
            // -------------------------------------------------------- R2 im Rohwertstrom
            S_RAW: begin
                rs1 <= rv_r && ridx_r[5];
                if (rv_r && ridx_r[5]) begin
                    rcur_re <= rre_r;
                    rcur_im <= rim_r;
                    rold_im <= $signed(rold_w[15:0]);
                    if (rs1)
                        err_raw <= 1'b1;
                    if (ridx_r == 6'd63)
                        r63 <= 1'b1;
                end
                if (rs1 && r63)
                    st <= S_RAWD;
            end
            S_RAWD: begin
                if (leer) begin
                    mx      <= p0;
                    my      <= p1;
                    ev_v    <= 1'b1;
                    ev_code <= 4'd0;
                    ev_a    <= p0;
                    ev_b    <= p1;
                    ruf     <= R_C;
                    st      <= S_M1;
                end
            end
            // -------------------------------------------------------- mant24 (seriell) und CORDIC
            S_M1: begin
                blq <= abs48(mx) | abs48(my);
                st  <= S_M2;
            end
            S_M2: begin
                msh <= (blw > 6'd23) ? blw23[4:0] : 5'd0;
                st  <= S_M3;
            end
            S_M3: begin
                if (msh != 5'd0) begin
                    mx  <= mx >>> 1;
                    my  <= my >>> 1;
                    msh <= msh - 5'd1;
                end else begin
                    cq_x    <= mx[23:0];
                    cq_y    <= my[23:0];
                    cq_mode <= 1'b0;
                    if (ruf == R_C) begin
                        cm_r    <= mx[23:0];
                        cm_i    <= my[23:0];
                        ev_v    <= 1'b1;
                        ev_code <= 4'd1;
                        ev_a    <= {{24{mx[23]}}, mx[23:0]};
                        ev_b    <= {{24{my[23]}}, my[23:0]};
                    end
                    st <= S_CQ;
                end
            end
            S_CQ: begin
                if (cq_ready)
                    st <= S_CA;
            end
            S_CA: begin
                if (ca_valid) begin
                    case (ruf)
                    R_C: begin
                        dtheta       <= dth_neu;
                        dtheta_valid <= 1'b1;
                        ev_v         <= 1'b1;
                        ev_code      <= 4'd2;
                        ev_a         <= {{30{ca_phase[17]}}, ca_phase};
                        ev_b         <= {16'd0, dth_neu};
                        st           <= S_GROA;
                    end
                    R_G: begin
                        verloren <= !anf && (pg_abs > GROB_SCHWELLE);
                        ev_v     <= 1'b1;
                        ev_code  <= 4'd4;
                        ev_a     <= {{30{ca_phase[17]}}, ca_phase};
                        ev_b     <= {47'd0, !anf && (pg_abs > GROB_SCHWELLE)};
                        st       <= S_FFTW;
                    end
                    R_T: begin
                        tau8    <= tau_n[8:0];
                        sprung  <= spr_n;
                        me      <= me_n;
                        shk     <= min2(shtab(me_n), shmax);
                        ev_v    <= 1'b1;
                        ev_code <= 4'd7;
                        ev_a    <= {{30{ca_phase[17]}}, ca_phase};
                        ev_b    <= {{38{tau_n[9]}}, tau_n};
                        ix      <= 6'd0;
                        cc      <= 3'd0;
                        dpos <= (de > 5'sd0);
                        dneg <= (de < 5'sd0);
                        dsl  <= de[3:0];
                        dsr  <= 4'd0 - de[3:0];
                        drc  <= (de < 5'sd0) ? (34'sd1 <<< (4'd15 - de[3:0])) : 34'sd0;     // 2^(−de−1)
                        if (msw && (me_n != 4'd0)) begin
                            // nnA seriell starten (läuft neben der hgA-Vorstufe)
                            nna_l  <= !de[4];
                            nna    <= de[4] ? nna_rnd : {1'b0, knn};
                            nna_n  <= sa2[4:0];
                            nna_ok <= (sa2 == 6'd0);
                            st     <= S_KA;
                        end else begin
                            st <= S_NM1;
                        end
                    end
                    R_D: begin
                        cq_x     <= 24'sd65536;
                        cq_y     <= 24'sd0;
                        cq_angle <= ca_phase;
                        cq_mode  <= 1'b1;
                        ev_v     <= 1'b1;
                        ev_code  <= 4'd8;
                        ev_a     <= {{30{ca_phase[17]}}, ca_phase};
                        ev_b     <= {46'd0, sh};
                        ruf      <= R_R;
                        st       <= S_CQ;
                    end
                    default: begin      // R_R
                        drr     <= ca_xr[17:0];
                        dri     <= ca_yr[17:0];
                        ev_v    <= 1'b1;
                        ev_code <= 4'd9;
                        ev_a    <= {{23{ca_xr[24]}}, ca_xr};
                        ev_b    <= {{23{ca_yr[24]}}, ca_yr};
                        ix      <= 6'd0;
                        cc      <= 3'd0;
                        st      <= S_K2;
                    end
                    endcase
                end
            end
            // -------------------------------------------------------- Grobaufsicht
            S_GROA: begin
                gr_rr <= gr_r;
                gr_ir <= gr_i;
                st    <= S_GROB;
            end
            S_GROB: begin
                cf_r    <= anf ? 24'sd0 : cfn_r[23:0];
                cf_i    <= anf ? 24'sd0 : cfn_i[23:0];
                cq_x    <= anf ? 24'sd0 : cfn_r[23:0];
                cq_y    <= anf ? 24'sd0 : cfn_i[23:0];
                cq_mode <= 1'b0;
                ev_v    <= 1'b1;
                ev_code <= 4'd3;
                ev_a    <= anf ? 48'd0 : {{24{cfn_r[23]}}, cfn_r[23:0]};
                ev_b    <= anf ? 48'd0 : {{24{cfn_i[23]}}, cfn_i[23:0]};
                ruf     <= R_G;
                st      <= S_CQ;
            end
            S_FFTW: begin
                if (fft_ok && e_ok) begin
                    de <= $signed({1'b0, e_ref}) - $signed({1'b0, ke});
                    ix <= 6'd0;
                    cc <= 3'd0;
                    st <= S_PG;
                end
            end
            // -------------------------------------------------------- R5: PG, PU, Hg (i = 0 … 43, 3 Takte)
            S_PG: begin
                case (cc)
                3'd0: begin
                    yv_r <= $signed(ybuf_q[35:18]);
                    yv_i <= $signed(ybuf_q[17:0]);
                    cc   <= 3'd1;
                end
                3'd1: begin
                    if (pg_ev) begin
                        hgw_en    <= 1'b1;
                        hgw_a     <= hgw_jw;
                        hgw_d     <= {hgc_r[18:0], hgc_i[18:0]};
                        hgr_valid <= 1'b1;
                        hgr_idx   <= hgw_jw;
                        hgr_re    <= hgc_r[18:0];
                        hgr_im    <= hgc_i[18:0];
                    end
                    cc <= 3'd2;
                end
                default: begin
                    cc <= 3'd0;
                    if (ix == 6'd43)
                        st <= S_PGD;
                    else
                        ix <= ix + 6'd1;
                end
                endcase
            end
            S_PGD: begin
                if (leer) begin
                    pg      <= p0[39:0];
                    pu      <= p1[39:0];
                    pua     <= pu15 + (p1[39:0] - pu26);
                    pus_ld  <= 1'b1;
                    ev_v    <= 1'b1;
                    ev_code <= 4'd5;
                    ev_a    <= p0;
                    ev_b    <= p1;
                    ix      <= 6'd0;
                    cc      <= 3'd0;
                    st      <= S_CT;
                end
            end
            // -------------------------------------------------------- R6: ct (j = 0 … 21, 3 Takte)
            S_CT: begin
                case (cc)
                3'd0: begin
                    cur_r <= hgq_r;
                    cur_i <= hgq_i;
                    cc    <= 3'd1;
                end
                3'd1: cc <= 3'd2;
                default: begin
                    prv_r  <= cur_r;
                    prv_i  <= cur_i;
                    prv_re <= (cur_r == ECKE);
                    prv_ie <= (cur_i == ECKE);
                    cc    <= 3'd0;
                    if (ix == 6'd21)
                        st <= S_CTD;
                    else
                        ix <= ix + 6'd1;
                end
                endcase
            end
            S_CTD: begin
                if (leer) begin
                    mx      <= p0;
                    my      <= p1;
                    ev_v    <= 1'b1;
                    ev_code <= 4'd6;
                    ev_a    <= p0;
                    ev_b    <= p1;
                    ruf     <= R_T;
                    st      <= S_M1;
                end
            end
            // -------------------------------------------------------- K: hgA-Vorstufe (j = 0 … 21, 4 Takte)
            S_KA: begin
                case (cc)
                3'd0: cc <= 3'd1;                // kin_rd
                3'd1: begin
                    hin <= kin_hg[35:18];
                    kim <= kin_hg[17:0];
                    cc  <= 3'd2;
                end
                3'd2: begin
                    ta  <= ta_n;                 // Realteil, Stufe a
                    hin <= kim;
                    cc  <= 3'd3;
                end
                3'd3: begin
                    hgar <= hga_o;               // Realteil, Stufe b
                    ta   <= ta_n;                // Imaginärteil, Stufe a
                    cc   <= 3'd4;
                end
                default: begin
                    hgaw_en <= 1'b1;
                    hgaw_a  <= ix[4:0];
                    hgaw_d  <= {hgar, hga_o};    // Imaginärteil, Stufe b
                    cc      <= 3'd0;
                    if (ix == 6'd21) begin
                        ix <= 6'd0;
                        st <= S_K1;
                    end else begin
                        ix <= ix + 6'd1;
                    end
                end
                endcase
            end
            // -------------------------------------------------------- K1: Σ Hg·conj(hgA) (j = 0 … 21, 3 Takte)
            S_K1: begin
                case (cc)
                3'd0: begin
                    hgj_r <= hgq_r;
                    hgj_i <= hgq_i;
                    hga_r <= $signed(hga_q[35:18]);
                    hga_i <= $signed(hga_q[17:0]);
                    cc    <= 3'd1;
                end
                3'd1: cc <= 3'd2;
                default: begin
                    cc <= 3'd0;
                    if (ix == 6'd21)
                        st <= S_K1D;
                    else
                        ix <= ix + 6'd1;
                end
                endcase
            end
            S_K1D: begin
                if (leer) begin
                    mx  <= p0;
                    my  <= p1;
                    ruf <= R_D;
                    st  <= S_M1;
                end
            end
            // -------------------------------------------------------- K2: hgR, hg (j = 0 … 21, 3 Takte, Verbraucher)
            S_K2: begin
                case (cc)
                3'd0: begin
                    hga_r <= $signed(hga_q[35:18]);
                    hga_i <= $signed(hga_q[17:0]);
                    cc    <= 3'd1;
                end
                3'd1: cc <= 3'd2;
                default: begin
                    cc <= 3'd0;
                    if (ix == 6'd21)
                        st <= S_K2D;
                    else
                        ix <= ix + 6'd1;
                end
                endcase
            end
            S_K2D: begin
                ndr_r <= ndr;
                if (leer && !t3 && !c1v && !c2v && !hgw_en && nna_ok)
                    st <= S_K2E;
            end
            S_K2E: begin
                nn      <= nn_m[39:0];
                ev_v    <= 1'b1;
                ev_code <= 4'd10;
                ev_a    <= {8'd0, nn_m[39:0]};
                ev_b    <= {44'd0, e_ref};
                ix      <= 6'd0;
                cc      <= 3'd0;
                st      <= S_PH;
            end
            // -------------------------------------------------------- ohne Mittelung
            S_NM1: begin
                drr     <= 18'sd0;
                dri     <= 18'sd0;
                ev_v    <= 1'b1;
                ev_code <= 4'd8;
                ev_a    <= 48'd0;
                ev_b    <= {46'd0, sh};
                st      <= S_NM2;
            end
            S_NM2: begin
                ev_v    <= 1'b1;
                ev_code <= 4'd9;
                ev_a    <= 48'd0;
                ev_b    <= 48'd0;
                st      <= S_NM3;
            end
            S_NM3: begin
                nn      <= pu;
                ev_v    <= 1'b1;
                ev_code <= 4'd10;
                ev_a    <= {8'd0, pu};
                ev_b    <= {44'd0, e_ref};
                ix      <= 6'd0;
                cc      <= 3'd0;
                st      <= S_PH;
            end
            // -------------------------------------------------------- PH und Kontext-Schreiben (j = 0 … 21, 2 Takte)
            S_PH: begin
                if (cc == 3'd0) begin
                    hgv_r  <= hgq_r;
                    hgv_i  <= hgq_i;
                    hgv_re <= (hgq_r == ECKE);
                    hgv_ie <= (hgq_i == ECKE);
                    cc     <= 3'd1;
                end else begin
                    kout_we   <= 1'b1;
                    kout_addr <= ix[4:0];
                    // Kontextspeicher s18: der einzige Wert außerhalb, +2^17, wird gesättigt (bitgleich mit dem Modell,
                    // das ktx.hg beim Gebrauch mit sat18 liest; Umlauf auf 18 bit kippte dort das Vorzeichen)
                    kout_hg   <= {hgv_re ? 18'sd131071 : hgv_r[17:0], hgv_ie ? 18'sd131071 : hgv_i[17:0]};
                    cc        <= 3'd0;
                    if (ix == 6'd21)
                        st <= S_PHD;
                    else
                        ix <= ix + 6'd1;
                end
            end
            S_PHD: begin
                if (leer) begin
                    ph      <= p0[39:0] + p1[39:0];
                    ev_v    <= 1'b1;
                    ev_code <= 4'd11;
                    ev_a    <= {8'd0, p0[39:0] + p1[39:0]};
                    ev_b    <= 48'd0;
                    st      <= S_R7A;
                    m_lade  <= 1'b1;            // mhs/mns laden in S_R7A
                end
            end
            // -------------------------------------------------------- R7 Matrixwahl
            S_R7A: begin
                blq <= {8'd0, ph | nn};
                st  <= S_R7B;
            end
            S_R7B: begin
                shm      <= (blw > 6'd24) ? blw24[4:0] : 5'd0;
                m_schieb <= (blw > 6'd24);      // im ersten S_R7S-Takt schieben, wenn shm ≠ 0
                st       <= S_R7S;
            end
            S_R7S: begin                        // mh = PH >> shm, mn = nn >> shm (1 bit je Takt, Schieben über m_schieb)
                if (shm != 5'd0) begin
                    shm      <= shm - 5'd1;
                    m_schieb <= (shm != 5'd1);
                end else begin
                    st <= S_R7M;
                end
            end
            S_R7M: begin
                mh      <= mhs[23:0];
                mn      <= mns[23:0];
                ev_v    <= 1'b1;
                ev_code <= 4'd12;
                ev_a    <= {24'd0, mhs[23:0]};
                ev_b    <= {24'd0, mns[23:0]};
                st      <= S_R7C;
            end
            S_R7C: st <= S_R7D;                 // vt·mn
            S_R7D: begin
                if (leer) begin
                    vn      <= p0[32:9];
                    ev_v    <= 1'b1;
                    ev_code <= 4'd13;
                    ev_a    <= {24'd0, p0[32:9]};
                    ev_b    <= 48'd0;
                    st      <= S_R7E;
                end
            end
            S_R7E: st <= S_R7F;                 // CW0·vn, CW1·vn
            S_R7F: begin
                if (leer) begin
                    w0 <= (mh7 >= p0_40);
                    w1 <= (mh7 >= p1_40);
                    st <= S_R7G;
                end
            end
            S_R7G: st <= S_R7H;                 // CW2·vn
            S_R7H: begin
                if (leer) begin
                    wahl     <= {1'b0, w0} + {1'b0, w1} + {1'b0, (mh7 >= p0_40)};
                    hg_valid <= 1'b1;
                    ev_v     <= 1'b1;
                    ev_code  <= 4'd14;
                    ev_a     <= {46'd0, {1'b0, w0} + {1'b0, w1} + {1'b0, (mh7 >= p0_40)}};
                    ev_b     <= 48'd0;
                    st       <= S_WA;
                end
            end
            // -------------------------------------------------------- Kontext aus nach der Steigung a
            S_WA: begin
                if (a_pend)
                    st <= S_KFA;
            end
            S_KFA: begin                        // a·KF68
                a_pend <= 1'b0;
                st     <= S_KFB;
            end
            S_KFB: begin
                if (leer) begin
                    dsh <= kf_r;
                    st  <= S_KFC;
                end
            end
            S_KFC: begin
                kout_n      <= verloren ? 4'd0 : ((kn == 4'd15) ? 4'd15 : (kn + 4'd1));
                kout_dtheta <= verloren ? 32'd0 : (dtheta + dsh[31:0]);
                kout_e      <= e_ref;
                kout_nn     <= nn;
                kout_cfr    <= cf_r;
                kout_cfi    <= cf_i;
                kout_m      <= verloren ? 4'd0 : (msw ? ((me == 4'd15) ? 4'd15 : (me + 4'd1)) : 4'd1);
                kout_tau    <= tau8;
                kout_valid  <= 1'b1;
                st          <= S_IDLE;
            end
            default: st <= S_IDLE;
            endcase
        end
    end

    // ================================================================ Beobachtung
    generate
        if (BEOB != 0) begin : g_beob
            assign beob_valid   = ev_v;
            assign beob_code    = ev_code;
            assign beob_a       = ev_a;
            assign beob_b       = ev_b;
            assign beob_y_valid = ey_v;
            assign beob_y_idx   = ey_idx;
            assign beob_y_re    = ey_re;
            assign beob_y_im    = ey_im;
        end else begin : g_ohne
            assign beob_valid   = 1'b0;
            assign beob_code    = 4'd0;
            assign beob_a       = 48'd0;
            assign beob_b       = 48'd0;
            assign beob_y_valid = 1'b0;
            assign beob_y_idx   = 6'd0;
            assign beob_y_re    = 18'd0;
            assign beob_y_im    = 18'd0;
        end
    endgenerate

    wire unused_ok = &{1'b0, ca_xr[24:18], ca_yr[24:18], m0_r[42], m1_r[42], hgc_r[19], hgc_i[19], p0[47:40],
                        p1[47:40], nn_m[41:40], hgn_r[19], hgn_i[19], kf_r[39:32], dsh[39:32], mx[47:24], my[47:24],
                        cfn_r[24], cfn_i[24], pt_h[18:10], y_sr[24:18], y_si[24:18], k2s_r[39:18], k2s_i[39:18],
                        ev_v, ev_code, ev_a, ev_b, ey_v, ey_idx, ey_re, ey_im, blw23[5], blw24[5], mhs[39:24],
                        mns[39:24], tau_n[9], nna[40], sa2[5], o_y0[18], o_y1[18], tb_s[33:18]};
endmodule

`default_nettype wire
