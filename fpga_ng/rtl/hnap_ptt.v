// hnap_ptt.v - PTT-Signal des UE aus der kommenden UL-Belegung (AP-16, ARCH §8.2 PTT, §10, §11 Nr. 10)
//
// Ersetzt PTT_UP/PTT_DOWN in ul_symbol_alloc und den GPIO-Thread der Referenz
// (H/phy/phy_ue.c:519-551,635-639,692-713; H/platform/pluto.c:481-499).
//
// Eingang ist die PTT-Vorschau von hnap_timebase: zu jedem pt_sym_start antwortet die
// Sendesteuerung (hnap_tx_ctl) vor dem naechsten tb_stb mit la_stb und
//   la_on      1 = Symbol (pt_frame, pt_sf, pt_sym) wird gesendet (Daten, ULCTRL, S0a, S0b,
//              S1, Association Request eines tatsaechlich belegten Kanals)
//   la_ulctrl  dieses Symbol ist ein ULCTRL-Symbol (Typ 8 der Symboltabelle)
// Ausbleibende Antwort = Symbol nicht gesendet. Die Vorschau liegt PTT.lead + 69
// Abtastwerte vor der Sendezeitbasis; das Modul fuehrt die Belegung der Symbole X (zuletzt
// angekuendigt), X-1 (= P) und X-2 und entscheidet ueber P.
//
// Symbolzustand S(P), COMPAT.ptt_gap = 0:
//   S = 1, wenn P gesendet wird oder P ein einzelnes nicht gesendetes Symbol zwischen
//   zwei gesendeten ist (Bursts verschmolzen). Jedes Sendesymbol ist damit gedeckt -
//   auch ULCTRL 0 nach UL-Slot 1 (D09 §10 Nr. 14).
// COMPAT.ptt_gap = 1: Marken wie die Referenz. Fuer ein nicht gesendetes Symbol P:
//   Nachfolger gesendet:  PTT_UP - ausser der Nachfolger ist ULCTRL und der Vorgaenger
//                         wurde gesendet: PTT_DOWN (phy_ue.c:635-636: der ULCTRL setzt
//                         kein PTT_UP, die Marke des Slots davor bleibt stehen)
//   sonst, Vorgaenger gesendet: PTT_DOWN
//   R = Zustand nach den Marken (UP setzt, DOWN loescht); S(P) = R vor und nach der Marke
//   von P gesetzt. Mit lead = 68, tail = 0 ist die Ausgabe damit die PTT-Folge der
//   Referenz (ein ab PTT_UP-Symbol, aus ab PTT_DOWN-Symbol).
//
// Ausgabe je Abtastwert n (uebernommen mit tb_stb, bezogen auf die Sendezeitbasis):
//   PTT ein fuer alle Abtastwerte von (erster Abtastwert des ersten S-Symbols - lead) bis
//   (letzter Abtastwert des letzten S-Symbols + tail).
//   ptt_state = src ? force : (Automatik (nur role_tx = 1) | force);  ptt_o = ptt_state ^ pol
//
// tx_idle (fuer hnap_timebase): kein Sendesymbol unter X, X-1 und in einer noch nicht
//   uebernommenen Antwort, PTT aus und seit dem Ende des letzten aktiven Symbols mindestens
//   tail + 68 Abtastwerte vergangen. Nur dann darf die Sendezeitbasis um hoechstens 67
//   Abtastwerte springen (ARCH §5.2): das gekuerzte bzw. verlaengerte Symbol ist sendefrei,
//   und der Vorlauf des naechsten Bursts bleibt erhalten.
`timescale 1ns/1ps
`default_nettype none

module hnap_ptt (
    input  wire        clk,
    input  wire        rst,
    input  wire        tb_stb,       // Abtasttakt von hnap_timebase

    input  wire        role_tx,      // 0 = BS: Automatik aus (Dauersender, ARCH §10)
    input  wire [11:0] lead,         // PTT[11:0]  Vorlauf, Abtastwerte
    input  wire [11:0] tail,         // PTT[23:12] Nachlauf, Abtastwerte
    input  wire        pol,          // PTT[24]    1 = Ausgang invertiert
    input  wire        force_on,     // PTT[25]
    input  wire        src,          // PTT[26]    1 = nur Register (force), Automatik aus
    input  wire        compat_gap,   // COMPAT.ptt_gap

    input  wire        la_stb,
    input  wire        la_on,
    input  wire        la_ulctrl,

    output reg         ptt_o,        // Stift
    output wire        ptt_state,    // STATUS.ptt (vor der Polaritaet)
    output reg         ptt_auto,     // Automatik allein
    output wire        tx_idle
);
    localparam [13:0] SYM_LEN = 14'd68;

    reg        ev_r;        // Antwort liegt vor
    reg        ev_on_r;
    reg        ev_ulc_r;
    reg        a_r;         // Symbol X gesendet
    reg        b_r;         // Symbol X-1 (= P) gesendet
    reg        r_r;         // Markenzustand R (Referenz)
    reg        s_r;         // S(P)
    reg [12:0] cnt_r;       // Nachlauf: lead + tail
    reg [13:0] gcnt_r;      // Ruhezeit: lead + tail + 68

    wire [12:0] hold_len = {1'b0, lead} + {1'b0, tail};
    wire [13:0] idle_len = {1'b0, hold_len} + SYM_LEN;

    // Entscheidung ueber P = bisheriges X
    wire prv    = b_r;
    wire cur    = a_r;
    wire nxt    = ev_on_r;
    wire m_up   = !cur &&  nxt && !(compat_gap && ev_ulc_r && prv);
    wire m_down = !cur && ((nxt && compat_gap && ev_ulc_r && prv) || (!nxt && prv));
    wire r_n    = m_up ? 1'b1 : (m_down ? 1'b0 : r_r);
    wire s_dec  = compat_gap ? (r_r & r_n) : (cur | (prv & nxt));

    wire s_n    = ev_r ? s_dec : s_r;
    wire p_on   = ev_r ? a_r   : b_r;       // P nach der Uebernahme gesendet
    wire act_n  = s_n | p_on;

    always @(posedge clk) begin
        if (rst || !role_tx) begin
            ev_r     <= 1'b0;
            ev_on_r  <= 1'b0;
            ev_ulc_r <= 1'b0;
            a_r      <= 1'b0;
            b_r      <= 1'b0;
            r_r      <= 1'b0;
            s_r      <= 1'b0;
            cnt_r    <= 13'd0;
            gcnt_r   <= 14'd0;
            ptt_auto <= 1'b0;
        end else begin
            if (la_stb) begin
                ev_r     <= 1'b1;
                ev_on_r  <= la_on;
                ev_ulc_r <= la_ulctrl;
            end
            if (tb_stb) begin
                if (ev_r) begin
                    b_r <= a_r;
                    a_r <= ev_on_r;
                    r_r <= r_n;
                    s_r <= s_dec;
                end
                if (!la_stb)
                    ev_r <= 1'b0;
                ptt_auto <= s_n | (cnt_r != 13'd0);
                if (s_n)
                    cnt_r <= hold_len;
                else if (cnt_r != 13'd0)
                    cnt_r <= cnt_r - 13'd1;
                if (act_n)
                    gcnt_r <= idle_len;
                else if (gcnt_r != 14'd0)
                    gcnt_r <= gcnt_r - 14'd1;
            end
        end
    end

    assign tx_idle   = !a_r && !b_r && !s_r && !ptt_auto && (cnt_r == 13'd0) && (gcnt_r == 14'd0) &&
                       !(ev_r && ev_on_r);
    assign ptt_state = src ? force_on : (ptt_auto | force_on);

    always @(posedge clk) begin
        if (rst)
            ptt_o <= pol;
        else
            ptt_o <= ptt_state ^ pol;
    end
endmodule

`default_nettype wire
