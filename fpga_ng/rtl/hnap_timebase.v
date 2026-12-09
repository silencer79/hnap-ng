// hnap_timebase.v - Zeitbasis der HNAP-PHY (AP-16, ARCH §5.1, §5.2, §8.2)
//
// Raster (H/phy/phy_config.h:36-49): 68 Abtastwerte je Symbol, 64 Symbole je Subframe,
// 8 Subframes je Frame (= 512 Symbole = 34 816 Abtastwerte), UL 34 Symbole hinter DL.
//
// Aufbau: EIN frei laufender Grundzaehler M (ab dem ersten Abtastwert nach der Freigabe,
// zugleich t_abs) und vier daraus abgeleitete Zeitlinien, jede = M + Versatz:
//   tx  Sendezeitbasis
//   rx  Empfangszeitbasis
//   pt  PTT-Vorschau    = tx + 68 + V Abtastwerte             V = PTT.lead + 1 (UE), 0 (BS)
//   lt  Latch-Vorschau  = tx + LATCH_LEAD * 68 + V Abtastwerte
// Versaetze werden als gemischte Zahl {Symbolzahl[24:0] = {frame, sf, sym}, smp[6:0]}
// gefuehrt (512 Symbole je Frame = 2^9, also binaer); Abtastwert-Angaben der Register
// wandelt ein serieller Dividierer (/68) im Hintergrund um. Die Zaehlerstaende selbst
// entstehen ohne Division durch Addition je Abtastwert.
//
// Rollen (ROLE, nur bei tb_run = 0 aenderbar):
//   role_tx = 0 (BS)  tx = M (frei laufend)
//   role_tx = 1 (UE)  tx = rx - 34*68 + UL_OFFSET_SMP + TIMING_ADVANCE  (role_rx = 1)
//                     tx = M  - 34*68 + UL_OFFSET_SMP + TIMING_ADVANCE  (role_rx = 0, Schleifentest)
//                     groesserer TA = Sendezaehler eilt vor = frueher senden (ARCH §5.2)
//   role_rx = 0 (BS)  rx = tx - (34*68 + RX_OFFSET_SMP)
//   role_rx = 1 (UE)  rx = M + E; der Epochenbefehl (epoch_stb, epoch_t) legt E so, dass
//                     der Abtastwert t_abs = epoch_t die Position (sf 0, sym 62, smp 0) hat.
//                     Zulaessig: |t_abs - epoch_t| < 65 536, sonst epoch_err und kein Effekt.
//                     Ohne neuen Befehl laufen rx und tx frei weiter.
//
// Uebernahme in den Sendezaehler (ARCH §5.2 [Review]): ein geaenderter Sollversatz (neue
// Epoche, neuer TA, neues UL_OFFSET_SMP) wirkt auf tx/pt/lt erst an einer Symbolgrenze
// der Sendezeitbasis (der Abtastwert, der smp 0 wuerde), an der tx_idle = 1 ist
// (hnap_ptt: nichts gesendet, nichts angekuendigt). Bis dahin laeuft tx mit dem alten
// Versatz. Bei einem Sprung um d Abtastwerte: d < 0 verlaengert das gerade beendete
// (sendefreie) Symbol, d > 0 kuerzt das beginnende (sendefreie) Symbol. Je Grenze wird
// hoechstens um 67 Abtastwerte gestellt ("klein"): so wird kein Symbol uebersprungen und
// hnap_ptt kann die Sendefreiheit der betroffenen Symbole garantieren; eine groessere
// Differenz wird ueber mehrere Grenzen abgebaut (vorwaerts bis 67 je Abtastwert,
// rueckwaerts 67 je Symbol). Nur mit tx_quiet = 1 (hnap_tx_ctl: kein Sendeauftrag
// gelatcht oder anstehend; fest 0 erlaubt) wird die ganze Differenz in einem Schritt
// uebernommen (*_jump_big; Symbolereignisse uebersprungener Symbole entfallen).
//
// Ausgaben: alle Zaehlerstaende, t_abs und alle Ereignispulse gelten gemeinsam im Takt
// tb_stb (= smp_stb um 4 Takte verzoegert) fuer den dann aktuellen Abtastwert und bleiben
// bis zum naechsten tb_stb stehen. Vor dem ersten Abtastwert ist tb_valid = 0.
//   <z>_sym_start  ein Puls je Symbol der Zeitlinie, in aufsteigender Folge, genau einmal -
//                  auch ueber kleine Spruenge hinweg (ausgeloest vom Wechsel des
//                  Symbolindex, nicht von smp == 0). Nach einem grossen Sprung und beim
//                  Start: Puls nur, wenn die Zeitlinie auf smp 0 landet. Fuer pt und lt
//                  gilt auch jede Aenderung von PTT.lead bzw. LATCH_LEAD als grosser Sprung.
//   rx_sym_end     rx_smp == 67 (letzter Abtastwert des Symbols liegt an)
//   sf_tick        tx_sym_start mit tx_sym == SCHED_SYM
//   resync_arm     UE: rx_sym_start bei (sf 0, sym 48)
//   ra_window      BS: Pegel rx_sf == 0 && rx_sym >= 48
//   smp_tick       jeder SMP_TICK_N-te Abtastwert (0 = aus)
//   tb_lost        seit LOST_CLKS Takten kein smp_stb; der naechste smp_stb startet M und
//                  t_abs neu bei 0 (tb_restart), E und der Sendeversatz bleiben erhalten
//
// Zeitvertrag: zwischen zwei smp_stb mindestens 128 Takte (ARCH §4.2). Eine Aenderung der
// Eingaenge, die spaetestens 20 Takte nach tb_stb anliegt, wirkt ab dem naechsten
// Abtastwert (Hintergrundumrechnung: je Umrechnung 11 Takte, Umlauf <= 55 Takte, gemessen
// in tb/ap16).
`timescale 1ns/1ps
`default_nettype none

module hnap_timebase #(
    parameter LOST_CLKS = 4096      // Takte ohne smp_stb bis tb_lost (2...65535)
) (
    input  wire        clk,
    input  wire        rst,
    input  wire        smp_stb,

    // ---- Steuerung (REG, ARCH §8.2) ----------------------------------------------
    input  wire        run,              // CTRL.tb_run; 0 haelt alles im Grundzustand
    input  wire        role_tx,          // ROLE[0]: 0 = BS, 1 = UE
    input  wire        role_rx,          // ROLE[1]
    input  wire [15:0] rx_offset_smp,    // s16, BS
    input  wire [15:0] ul_offset_smp,    // s16, UE
    input  wire [12:0] timing_advance,   // u13, UE
    input  wire [11:0] ptt_lead,         // PTT[11:0]
    input  wire [5:0]  sched_sym,        // SCHED[5:0]
    input  wire [3:0]  latch_lead,       // SCHED[11:8], Symbole
    input  wire [12:0] smp_tick_n,       // SCHED[28:16]
    input  wire        epoch_stb,        // TB_SET_EPOCH (PL-Sync oder Register)
    input  wire [47:0] epoch_t,
    input  wire        tx_idle,          // von hnap_ptt: Sprung der Sendezeitbasis erlaubt
    input  wire        tx_quiet,         // von hnap_tx_ctl: kein Sendeauftrag steht aus (grosser Sprung erlaubt)

    // ---- Zaehlerstaende (gueltig mit tb_stb) ---------------------------------------
    output reg         tb_stb,
    output reg         tb_valid,
    output reg  [47:0] t_abs,
    output reg  [15:0] tx_frame,
    output reg  [2:0]  tx_sf,
    output reg  [5:0]  tx_sym,
    output reg  [6:0]  tx_smp,
    output reg  [15:0] rx_frame,
    output reg  [2:0]  rx_sf,
    output reg  [5:0]  rx_sym,
    output reg  [6:0]  rx_smp,
    output reg  [15:0] pt_frame,
    output reg  [2:0]  pt_sf,
    output reg  [5:0]  pt_sym,
    output reg  [6:0]  pt_smp,
    output reg  [15:0] lt_frame,
    output reg  [2:0]  lt_sf,
    output reg  [5:0]  lt_sym,
    output reg  [6:0]  lt_smp,
    output wire [31:0] tb_tx,            // Format TB_TX: {frame[11:0], 0, sf, 00, sym, 0, smp}
    output wire [31:0] tb_rx,

    // ---- Ereignisse (ein Takt, gleichzeitig mit tb_stb) ---------------------------
    output reg         tx_sym_start,
    output reg         rx_sym_start,
    output reg         rx_sym_end,
    output reg         pt_sym_start,
    output reg         lt_sym_start,
    output reg         sf_tick,
    output reg         resync_arm,
    output wire        ra_window,
    output reg         smp_tick,
    output reg         tx_jump,
    output reg         tx_jump_big,
    output reg         rx_jump,
    output reg         rx_jump_big,
    output reg         pt_jump_big,
    output reg         lt_jump_big,
    output reg         tb_restart,

    // ---- Zustand ----------------------------------------------------------------
    output reg         tb_lost,          // STATUS.timebase_lost
    output reg         epoch_valid,      // mindestens ein Epochenbefehl uebernommen
    output reg         epoch_err,        // Puls: Epochenbefehl ausserhalb des Bereichs
    output wire        tx_pend,          // Sollversatz der Sendezeitbasis noch nicht uebernommen
    output reg  [3:0]  cfg_upd           // Puls je abgeschlossener Umrechnung: 0 UL, 1 RX, 2 LEAD, 3 Epoche
);
    localparam [6:0]  SYM_LEN  = 7'd68;
    localparam [6:0]  SMP_LAST = 7'd67;
    localparam [17:0] DIV_BIAS = 18'd69632;      // 1024 * 68
    localparam [12:0] UL_SHIFT = 13'd34;         // DL_UL_SHIFT

    // gemischte Zahl: [31:7] Symbolzahl (mod 2^25), [6:0] Abtastwert 0...67
    function [31:0] madd;
        input [31:0] a;
        input [31:0] b;
        reg   [7:0]  rs;
        reg          c;
        reg   [6:0]  rr;
        reg   [24:0] s;
        begin
            rs   = {1'b0, a[6:0]} + {1'b0, b[6:0]};
            c    = (rs >= {1'b0, SYM_LEN});
            rr   = c ? (rs[6:0] - SYM_LEN) : rs[6:0];
            s    = a[31:7] + b[31:7] + {24'd0, c};
            madd = {s, rr};
        end
    endfunction

    function [31:0] minc;
        input [31:0] a;
        begin
            if (a[6:0] == SMP_LAST)
                minc = {a[31:7] + 25'd1, 7'd0};
            else
                minc = {a[31:7], a[6:0] + 7'd1};
        end
    endfunction

    // 1 = b liegt hoechstens 67 Abtastwerte neben a
    function mnear;
        input [31:0] a;
        input [31:0] b;
        reg   [24:0] d;
        begin
            d = b[31:7] - a[31:7];
            mnear = (d == 25'd0) ||
                    (d == 25'd1       && b[6:0] < a[6:0]) ||
                    (d == 25'h1ffffff && b[6:0] > a[6:0]);
        end
    endfunction

    function [24:0] sext13;
        input [12:0] v;
        begin
            sext13 = {{12{v[12]}}, v};
        end
    endfunction

    wire clr = rst | ~run;

    // =====================================================================
    // Versaetze (Hintergrundumrechnung)
    // =====================================================================
    reg  [31:0] e_r;          // rx = M + E (UE)
    reg  [31:0] tgt_r;        // Sollversatz tx
    reg  [31:0] act_r;        // wirksamer Versatz tx
    reg  [31:0] rel_rx_r;     // rx = tx + rel_rx (BS)
    reg  [31:0] rel_pt_r;
    reg  [31:0] rel_lt_r;
    reg         rdy_r;        // alle Versaetze einmal berechnet
    reg  [2:0]  done_r;

    reg  [47:0] ep_t_r;
    reg         ep_pend_r;

    localparam [1:0] ST_IDLE = 2'd0, ST_DIV = 2'd1, ST_FIN = 2'd2;
    localparam [1:0] J_UL = 2'd0, J_RX = 2'd1, J_LEAD = 2'd2, J_EP = 2'd3;
    reg  [1:0]  st_r;
    reg  [1:0]  job_r;
    reg  [1:0]  nxt_r;        // naechste Umrechnung im Umlauf
    reg  [17:0] dvd_r;
    reg  [6:0]  rem_r;
    reg  [10:0] quo_r;
    reg  [3:0]  it_r;
    reg  [31:0] ep_m_r;       // M beim Start der Epochenumrechnung

    // Grundzaehler
    reg  [31:0] m_r;
    reg  [47:0] tm_r;
    reg         started_r;

    // Eingangswerte der Umrechnungen (s18)
    wire [17:0] v_ul   = {{2{ul_offset_smp[15]}}, ul_offset_smp} + {5'd0, timing_advance};
    wire [17:0] v_rx   = 18'd0 - {{2{rx_offset_smp[15]}}, rx_offset_smp};
    wire [17:0] v_lead = role_tx ? ({6'd0, ptt_lead} + 18'd1) : 18'd0;
    wire [47:0] ep_diff = tm_r - ep_t_r;
    wire        ep_ok   = (ep_diff[47:16] == {32{ep_diff[16]}});

    // Divisionsschritt (MSB zuerst), zwei Quotientenbits je Takt
    wire [7:0]  div_sh1 = {rem_r, dvd_r[17]};
    wire        div_ge1 = (div_sh1 >= {1'b0, SYM_LEN});
    wire [7:0]  div_r1  = div_ge1 ? (div_sh1 - {1'b0, SYM_LEN}) : div_sh1;
    wire [7:0]  div_sh2 = {div_r1[6:0], dvd_r[16]};
    wire        div_ge2 = (div_sh2 >= {1'b0, SYM_LEN});
    wire [7:0]  div_r2  = div_ge2 ? (div_sh2 - {1'b0, SYM_LEN}) : div_sh2;

    // Ergebnis: floor(v / 68) = quo - 1024 (s13), Rest rem
    wire [12:0] q_s     = {2'b00, quo_r} - 13'd1024;
    wire [12:0] q_m34   = q_s - UL_SHIFT;
    wire [12:0] q_p1    = q_s + 13'd1;
    wire [12:0] q_pll   = q_s + {9'd0, latch_lead};
    wire [31:0] ul_base = role_rx ? e_r : 32'd0;
    wire [31:0] ul_tgt  = madd(ul_base, {sext13(q_m34), rem_r});

    // Epoche: Position des Abtastwerts M (= ep_m_r) ist (62 + q_s, rem); E = Position - M
    wire [7:0]  ep_rd   = {1'b0, rem_r} - {1'b0, ep_m_r[6:0]};
    wire        ep_bor  = ep_rd[7];
    wire [7:0]  ep_rr   = ep_bor ? (ep_rd + {1'b0, SYM_LEN}) : ep_rd;
    wire [8:0]  ep_q    = 9'd62 + q_s[8:0] - ep_m_r[15:7] - {8'd0, ep_bor};
    // Frame-Anteil: naechstliegende Lage zum alten E (Symbolindex im Frame)
    wire [9:0]  ep_dq   = {1'b0, ep_q} - {1'b0, e_r[15:7]};          // -511...511
    wire        ep_dn   = !ep_dq[9] && (ep_dq[8:0] > 9'd256);         // weit vorwaerts = rueckwaerts ueber die Framegrenze
    wire        ep_up   =  ep_dq[9] && (ep_dq[8:0] < 9'd256);         // d < -256
    wire [15:0] ep_f    = e_r[31:16] + (ep_dn ? 16'hffff : (ep_up ? 16'd1 : 16'd0));

    always @(posedge clk) begin
        epoch_err <= 1'b0;
        cfg_upd   <= 4'd0;
        if (clr) begin
            e_r         <= 32'd0;
            tgt_r       <= 32'd0;
            rel_rx_r    <= 32'd0;
            rel_pt_r    <= 32'd0;
            rel_lt_r    <= 32'd0;
            rdy_r       <= 1'b0;
            done_r      <= 3'd0;
            ep_t_r      <= 48'd0;
            ep_pend_r   <= 1'b0;
            st_r        <= ST_IDLE;
            job_r       <= J_UL;
            nxt_r       <= J_UL;
            dvd_r       <= 18'd0;
            rem_r       <= 7'd0;
            quo_r       <= 11'd0;
            it_r        <= 4'd0;
            ep_m_r      <= 32'd0;
            epoch_valid <= 1'b0;
        end else begin
            if (epoch_stb) begin
                ep_t_r    <= epoch_t;
                ep_pend_r <= 1'b1;
            end
            if (done_r == 3'b111)
                rdy_r <= 1'b1;

            case (st_r)
                ST_IDLE: begin
                    rem_r <= 7'd0;
                    quo_r <= 11'd0;
                    it_r  <= 4'd8;
                    if (ep_pend_r && !epoch_stb) begin
                        ep_pend_r <= 1'b0;
                        if (role_rx && ep_ok) begin
                            job_r   <= J_EP;
                            dvd_r   <= ep_diff[17:0] + DIV_BIAS;
                            ep_m_r  <= m_r;
                            st_r    <= ST_DIV;
                        end else begin
                            epoch_err <= 1'b1;
                        end
                    end else begin
                        job_r <= nxt_r;
                        st_r  <= ST_DIV;
                        case (nxt_r)
                            J_UL:    begin dvd_r <= v_ul   + DIV_BIAS; nxt_r <= J_RX;   end
                            J_RX:    begin dvd_r <= v_rx   + DIV_BIAS; nxt_r <= J_LEAD; end
                            default: begin dvd_r <= v_lead + DIV_BIAS; nxt_r <= J_UL;   end
                        endcase
                    end
                end
                ST_DIV: begin
                    rem_r <= div_r2[6:0];
                    quo_r <= {quo_r[8:0], div_ge1, div_ge2};
                    dvd_r <= {dvd_r[15:0], 2'b00};
                    it_r  <= it_r - 4'd1;
                    if (it_r == 4'd0)
                        st_r <= ST_FIN;
                end
                ST_FIN: begin
                    st_r <= ST_IDLE;
                    case (job_r)
                        J_UL: begin
                            tgt_r      <= role_tx ? ul_tgt : 32'd0;
                            done_r[0]  <= 1'b1;
                            cfg_upd[0] <= 1'b1;
                        end
                        J_RX: begin
                            rel_rx_r   <= {sext13(q_m34), rem_r};
                            done_r[1]  <= 1'b1;
                            cfg_upd[1] <= 1'b1;
                        end
                        J_LEAD: begin
                            rel_pt_r   <= {sext13(q_p1),  rem_r};
                            rel_lt_r   <= {sext13(q_pll), rem_r};
                            done_r[2]  <= 1'b1;
                            cfg_upd[2] <= 1'b1;
                        end
                        default: begin
                            e_r         <= {ep_f, ep_q, ep_rr[6:0]};
                            epoch_valid <= 1'b1;
                            nxt_r       <= J_UL;       // Sollversatz tx sofort nachziehen
                            cfg_upd[3]  <= 1'b1;
                        end
                    endcase
                end
                default: st_r <= ST_IDLE;
            endcase
        end
    end

    // =====================================================================
    // Stufe 0: Grundzaehler, Ausfallueberwachung
    // =====================================================================
    reg         s1_v_r;
    reg         s1_first_r;
    reg         s1_rest_r;
    reg  [15:0] wd_r;
    wire        stb_ok = smp_stb & rdy_r;
    localparam [31:0] LOST_M1_32 = LOST_CLKS - 1;
    localparam [15:0] LOST_M1    = LOST_M1_32[15:0];

    always @(posedge clk) begin
        s1_v_r     <= 1'b0;
        s1_first_r <= 1'b0;
        s1_rest_r  <= 1'b0;
        if (clr) begin
            m_r       <= 32'd0;
            tm_r      <= 48'd0;
            started_r <= 1'b0;
            wd_r      <= 16'd0;
            tb_lost   <= 1'b0;
        end else if (stb_ok) begin
            wd_r    <= 16'd0;
            tb_lost <= 1'b0;
            s1_v_r  <= 1'b1;
            if (!started_r || tb_lost) begin
                started_r  <= 1'b1;
                m_r        <= 32'd0;
                tm_r       <= 48'd0;
                s1_first_r <= 1'b1;
                s1_rest_r  <= tb_lost;
            end else begin
                m_r  <= minc(m_r);
                tm_r <= tm_r + 48'd1;
            end
        end else if (started_r && !tb_lost) begin
            if (wd_r == LOST_M1)
                tb_lost <= 1'b1;
            else
                wd_r <= wd_r + 16'd1;
        end
    end

    // =====================================================================
    // Stufe 1: tx = M + Versatz (Uebernahme des Sollversatzes), rx(UE) = M + E
    // =====================================================================
    reg         s2_v_r;
    reg         s2_first_r;
    reg         s2_rest_r;
    reg  [31:0] s2_tx_r;
    reg  [31:0] s2_rxe_r;

    // Schrittweite 67: act + 67 bzw. act - 67 (= -1 Symbol + 1 Abtastwert)
    wire [31:0] act_up  = madd(act_r, {25'd0, SMP_LAST});
    wire [31:0] act_dn  = madd(act_r, {25'h1ffffff, 7'd1});

    // naechster Versatz und "Sollversatz offen", einen Takt vorab registriert (Soll- und
    // wirksamer Versatz aendern sich nur zwischen zwei Abtastwerten)
    wire [24:0] tx_dsq  = tgt_r[31:7] - act_r[31:7];
    wire        tx_full = tx_quiet || mnear(act_r, tgt_r);            // ganze Differenz in einem Schritt
    reg  [31:0] act_nxt_r;
    reg         pend_r;
    always @(posedge clk) begin
        act_nxt_r <= tx_full ? tgt_r : (tx_dsq[24] ? act_dn : act_up);
        pend_r    <= (tgt_r != act_r);
    end
    wire [31:0] tx_old  = madd(m_r, act_r);
    wire [31:0] tx_new  = madd(m_r, act_nxt_r);
    assign      tx_pend = pend_r;
    wire        tx_take = pend_r && tx_idle && (tx_old[6:0] == 7'd0);
    wire [31:0] rxe_sum = madd(m_r, e_r);

    always @(posedge clk) begin
        s2_v_r     <= 1'b0;
        s2_first_r <= 1'b0;
        s2_rest_r  <= 1'b0;
        if (clr) begin
            act_r    <= 32'd0;
            s2_tx_r  <= 32'd0;
            s2_rxe_r <= 32'd0;
        end else if (!rdy_r) begin
            act_r <= tgt_r;                 // Anlauf: Sollversatz ohne Sprung
        end else if (s1_v_r) begin
            s2_v_r     <= 1'b1;
            s2_first_r <= s1_first_r;
            s2_rest_r  <= s1_rest_r;
            s2_rxe_r   <= rxe_sum;
            if (tx_take) begin
                act_r   <= act_nxt_r;
                s2_tx_r <= tx_new;
            end else begin
                s2_tx_r <= tx_old;
            end
        end
    end

    // =====================================================================
    // Stufe 2: rx (BS), pt, lt aus tx
    // =====================================================================
    reg         s3_v_r;
    reg         s3_first_r;
    reg         s3_rest_r;
    reg  [31:0] s3_tx_r;
    reg  [31:0] s3_rx_r;
    reg  [31:0] s3_pt_r;
    reg  [31:0] s3_lt_r;
    reg  [31:0] rel_pt_u_r;   // beim vorigen Abtastwert benutzte Abstaende
    reg  [31:0] rel_lt_u_r;
    reg         s3_ptchg_r;
    reg         s3_ltchg_r;
    wire [31:0] rxb_sum = madd(s2_tx_r, rel_rx_r);
    wire [31:0] pt_sum  = madd(s2_tx_r, rel_pt_r);
    wire [31:0] lt_sum  = madd(s2_tx_r, rel_lt_r);

    always @(posedge clk) begin
        s3_v_r     <= 1'b0;
        s3_first_r <= 1'b0;
        s3_rest_r  <= 1'b0;
        if (clr) begin
            s3_tx_r <= 32'd0;
            s3_rx_r <= 32'd0;
            s3_pt_r <= 32'd0;
            s3_lt_r <= 32'd0;
            rel_pt_u_r <= 32'd0;
            rel_lt_u_r <= 32'd0;
            s3_ptchg_r <= 1'b0;
            s3_ltchg_r <= 1'b0;
        end else if (s2_v_r) begin
            rel_pt_u_r <= rel_pt_r;
            rel_lt_u_r <= rel_lt_r;
            s3_ptchg_r <= (rel_pt_r != rel_pt_u_r);
            s3_ltchg_r <= (rel_lt_r != rel_lt_u_r);
            s3_v_r     <= 1'b1;
            s3_first_r <= s2_first_r;
            s3_rest_r  <= s2_rest_r;
            s3_tx_r    <= s2_tx_r;
            s3_rx_r    <= role_rx ? s2_rxe_r : rxb_sum;
            s3_pt_r    <= pt_sum;
            s3_lt_r    <= lt_sum;
        end
    end

    // =====================================================================
    // Stufe 3: Ausgaben, Sprungerkennung, Symbolereignisse
    // =====================================================================
    wire [31:0] tx_cur = {tx_frame, tx_sf, tx_sym, tx_smp};
    wire [31:0] rx_cur = {rx_frame, rx_sf, rx_sym, rx_smp};
    wire [31:0] tx_exp = minc(tx_cur);
    wire [31:0] rx_exp = minc(rx_cur);

    wire        re_init = s3_first_r | ~tb_valid;
    wire        tx_jmp  = !re_init && (s3_tx_r != tx_exp);
    wire        rx_jmp  = !re_init && (s3_rx_r != rx_exp);
    wire        tx_big  = tx_jmp && !mnear(tx_exp, s3_tx_r);
    wire        rx_big  = rx_jmp && !mnear(rx_exp, s3_rx_r);
    // pt und lt folgen tx; ein geaenderter Abstand (PTT.lead, LATCH_LEAD) zaehlt als grosser Sprung
    wire        pt_big  = !re_init && (tx_big || s3_ptchg_r);
    wire        lt_big  = !re_init && (tx_big || s3_ltchg_r);

    // zuletzt angekuendigter Symbolindex im Frame je Zeitlinie
    reg  [8:0]  tx_ann_r;
    reg  [8:0]  rx_ann_r;
    reg  [8:0]  pt_ann_r;
    reg  [8:0]  lt_ann_r;
    wire [8:0]  tx_d = s3_tx_r[15:7] - tx_ann_r;
    wire [8:0]  rx_d = s3_rx_r[15:7] - rx_ann_r;
    wire [8:0]  pt_d = s3_pt_r[15:7] - pt_ann_r;
    wire [8:0]  lt_d = s3_lt_r[15:7] - lt_ann_r;
    wire        tx_fire = (re_init | tx_big) ? (s3_tx_r[6:0] == 7'd0) : (tx_d != 9'd0 && !tx_d[8]);
    wire        rx_fire = (re_init | rx_big) ? (s3_rx_r[6:0] == 7'd0) : (rx_d != 9'd0 && !rx_d[8]);
    wire        pt_fire = (re_init | pt_big) ? (s3_pt_r[6:0] == 7'd0) : (pt_d != 9'd0 && !pt_d[8]);
    wire        lt_fire = (re_init | lt_big) ? (s3_lt_r[6:0] == 7'd0) : (lt_d != 9'd0 && !lt_d[8]);

    // Abtastwerte seit dem letzten smp_tick (der erste Abtastwert zaehlt als 0)
    reg  [12:0] tick_r;
    wire [12:0] tick_cur = s3_first_r ? 13'd0 : tick_r;
    wire        tick_hit = (smp_tick_n != 13'd0) && (tick_cur >= smp_tick_n - 13'd1);

    always @(posedge clk) begin
        tb_stb       <= 1'b0;
        tx_sym_start <= 1'b0;
        rx_sym_start <= 1'b0;
        rx_sym_end   <= 1'b0;
        pt_sym_start <= 1'b0;
        lt_sym_start <= 1'b0;
        sf_tick      <= 1'b0;
        resync_arm   <= 1'b0;
        smp_tick     <= 1'b0;
        tx_jump      <= 1'b0;
        tx_jump_big  <= 1'b0;
        rx_jump      <= 1'b0;
        rx_jump_big  <= 1'b0;
        pt_jump_big  <= 1'b0;
        lt_jump_big  <= 1'b0;
        tb_restart   <= 1'b0;
        if (clr) begin
            tb_valid <= 1'b0;
            t_abs    <= 48'd0;
            {tx_frame, tx_sf, tx_sym, tx_smp} <= 32'd0;
            {rx_frame, rx_sf, rx_sym, rx_smp} <= 32'd0;
            {pt_frame, pt_sf, pt_sym, pt_smp} <= 32'd0;
            {lt_frame, lt_sf, lt_sym, lt_smp} <= 32'd0;
            tx_ann_r <= 9'd0;
            rx_ann_r <= 9'd0;
            pt_ann_r <= 9'd0;
            lt_ann_r <= 9'd0;
            tick_r   <= 13'd0;
        end else if (s3_v_r) begin
            tb_stb   <= 1'b1;
            tb_valid <= 1'b1;
            t_abs    <= tm_r;            // seit Stufe 0 unveraendert (naechster smp_stb fruehestens nach 128 Takten)
            {tx_frame, tx_sf, tx_sym, tx_smp} <= s3_tx_r;
            {rx_frame, rx_sf, rx_sym, rx_smp} <= s3_rx_r;
            {pt_frame, pt_sf, pt_sym, pt_smp} <= s3_pt_r;
            {lt_frame, lt_sf, lt_sym, lt_smp} <= s3_lt_r;

            tx_sym_start <= tx_fire;
            rx_sym_start <= rx_fire;
            pt_sym_start <= pt_fire;
            lt_sym_start <= lt_fire;
            if (tx_fire || re_init || tx_big) tx_ann_r <= s3_tx_r[15:7];
            if (rx_fire || re_init || rx_big) rx_ann_r <= s3_rx_r[15:7];
            if (pt_fire || re_init || pt_big) pt_ann_r <= s3_pt_r[15:7];
            if (lt_fire || re_init || lt_big) lt_ann_r <= s3_lt_r[15:7];

            rx_sym_end  <= (s3_rx_r[6:0] == SMP_LAST);
            sf_tick     <= tx_fire && (s3_tx_r[12:7] == sched_sym);
            resync_arm  <= role_rx && rx_fire && (s3_rx_r[15:7] == 9'd48);
            tx_jump     <= tx_jmp;
            tx_jump_big <= tx_big;
            rx_jump     <= rx_jmp;
            rx_jump_big <= rx_big;
            pt_jump_big <= pt_big;
            lt_jump_big <= lt_big;
            tb_restart  <= s3_rest_r;

            if (tick_hit) begin
                tick_r   <= 13'd0;
                smp_tick <= 1'b1;
            end else begin
                tick_r   <= tick_cur + 13'd1;
            end
        end
    end

    assign ra_window = tb_valid && !role_rx && (rx_sf == 3'd0) && (rx_sym >= 6'd48);
    assign tb_tx = {tx_frame[11:0], 1'b0, tx_sf, 2'b00, tx_sym, 1'b0, tx_smp};
    assign tb_rx = {rx_frame[11:0], 1'b0, rx_sf, 2'b00, rx_sym, 1'b0, rx_smp};

    wire unused_ok = &{1'b0, ep_m_r[31:16], ep_rr[7], div_r1[7], div_r2[7], tx_dsq[23:0]};
endmodule

`default_nettype wire
