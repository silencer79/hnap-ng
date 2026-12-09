// ng_tx_slot.v - Sender des HNAP-NG-Datenschlitzes: Sendebits von ng_ldpc_enc -> Abtaststrom s16 vor hnap_rate_tx
//
//   Schlitzauftrag ─► Ablauf (14 Symbol-Auftraege) ─► ng_ofdm_tx ◄── Zellen, cell_end ── ng_mapper ◄── Bitstrom
//                                                         │ (hnap_fft64, Fenster W1)            (ng_ldpc_enc out_*)
//                                                         ▼ s16 je tb_stb
//                                                      ng_txlp (G33, 1 DSP48) ─► tx_stb, tx_i/q (an hnap_rate_tx)
//
// Bitgenau nach ng/sim/schlitz_fest.py, Schritte S1 bis S5 (Sender.sende): Referenzsymbol, 13 Datensymbole mit je
// 4 Piloten und 40 Zellen, Schutzzeit 4, Fenster W1 (auch am Schlitzende: Auslauf in die Folgeperiode), Tiefpass G33
// mit Nachlauf. Zwei Schlitze duerfen unmittelbar aufeinander folgen (Fenster und Tiefpass laufen durch); der
// Abtaststrom ist dann gleich schlitz_fest.Sender.fenster/tiefpass ueber die aneinandergereihten Symbolperioden.
//
// Zeitbasis (wie hnap_ofdm_tx): tb_stb je Abtastwert (256 kS/s, >= CPS_MIN = 128 Takte Abstand), sym_start mit
//   tb_stb am Abtastwert 0 jeder Symbolperiode (68 Abtastwerte, tx_sym_start von hnap_timebase).
// Schalter: win_en (1 = Fenster W1, 0 = nur Schutzzeit wie der Bestand), lp_en (1 = G33, 0 = durchreichen).
//
// Schlitzauftrag: job_valid/job_ready/job_stufe[3:0]. job_ready = 1, solange kein Auftrag wartet (nur Register). Ein
//   angenommener Auftrag wartet bis zum naechsten sym_start, an dem der Ablauf frei ist (kein Schlitz mehr in
//   Arbeit oder dessen letzter Symbol-Auftrag ist schon vergeben); dort geht der Auftrag fuer das Referenzsymbol an
//   ng_ofdm_tx (slot_go = 1 fuer einen Takt), das Referenzsymbol wird ab dem darauf folgenden sym_start gesendet,
//   danach je Periode ein Datensymbol. Liegt der Folgeauftrag vor dem sym_start der Periode des letzten Datensymbols
//   an, folgt der naechste Schlitz ohne Luecke. Stufe 15 (unbelegt wie im Kodierer): Auftrag wird angenommen,
//   job_err einen Takt, nichts gesendet.
// Bitstrom: in_valid/in_ready/in_bit/in_last wie ng_ldpc_enc out_valid/out_ready/out_bit/out_last (Sendereihenfolge
//   f, E = 520 * Qm Bits je Schlitz). in_ready = 1 nur, waehrend der Mapper eine Zelle liest; die Bits eines
//   Datensymbols werden im Takt nach dessen Symbol-Auftrag (also kurz nach dem sym_start der Vorperiode) geholt,
//   40 * Qm Bits mit hoechstens 1 Bit je Takt. Der Kodierer muss die Bits des naechsten Datensymbols bereithalten,
//   bevor die Vorperiode endet (sonst err_underrun und Nullsymbol).
// Ausgang (an hnap_rate_tx: smp_stb = tx_stb, tx_i/tx_q): tx_stb 4 Takte nach jedem tb_stb, Werte stehen bis zum
//   naechsten tx_stb; kein Gegendruck (hnap_rate_tx kennt keinen). tx_sat = Saettigung nach G33 (bei lp_en = 0 die vor
//   G33). tx_first markiert den Ausgangswert, der zum ersten Abtastwert eines Schlitzes gehoert (schlitz_fest
//   nach[0]); er kommt mit dem tx_stb nach dem tb_stb, an dem das Referenzsymbol beginnt.
//   Beobachtung vor G33: pre_stb (3 Takte nach tb_stb), pre_i/q, pre_sat, pre_first (= ng_ofdm_tx tx_*).
// Fehler (err_vec, Ein-Takt-Pulse): 0 ng_ofdm_tx.err_underrun, 1 Symbol-Auftrag bis zum naechsten sym_start nicht
//   angenommen (zurueckgezogen), 2 ng_ofdm_tx.err_cell, 3 ng_ofdm_tx.err_fft_ovf, 4 ng_mapper.err_last,
//   5 ng_mapper.sym_ovr, 6 ng_txlp.err_ovr.
//
// Laufzeiten (gemessen in ng/tb/tx_slot, ergebnis.txt; P = Periode des Referenzsymbols, s = Abtastwert ab dem ersten
//   tb_stb, sym_start bei s = 68 * q):
//   - Schlitzauftrag angenommen vor dem sym_start der Periode P - 1 (Ablauf frei) -> slot_go im Takt nach diesem
//     sym_start, Referenzsymbol ab dem sym_start von P.
//   - Bits des Datensymbols m = 1...13: erste Anforderung (in_ready) 4 Takte nach dem tb_stb mit sym_start der Periode
//     P + m - 1, danach 1 Bit je Takt (Qm + 2 Takte je Zelle).
//   - tb_stb -> pre_stb 3 Takte, tb_stb -> tx_stb 4 Takte (Vertrag "tx_stb < 16 Takte nach tb_stb" des Bestands,
//     ng/fpga/einbau_plan.md §1.8).
//   - Abtastwert s erscheint vor G33 mit dem tb_stb s, nach G33 als Beitrag zu den Ausgangswerten der tb_stb s + 1 + k
//     (k = 0...32, Mitte k = 16): Laufzeit bis zur Filtermitte 17 Abtastwerte; tx_first beim tb_stb 68 * P + 1.
//   - Je Symbol-Auftrag hoechstens 959 Takte ohne, 1 086 mit zufaelligen Luecken am Biteingang (11,0 % bzw. 12,5 % von
//     8 704 = 68 * CPS_MIN, 3,6 % bzw. 4,1 % von 26 562); G33 braucht 70 Takte je Abtastwert (< CPS_MIN 128).
// Ressourcen (Vivado 2022.2, xc7z020clg400-1, out of context, nach Verdrahtung bei 10 ns; ergebnis.txt, Synthese):
//   ng_tx_slot gesamt 1 125 LUT (124 als LUT-RAM), 935 FF, 1 RAMB36 + 1 RAMB18, 5 DSP (davon hnap_fft64 373 LUT,
//   355 FF, 1 RAMB36, 4 DSP); WNS +1,532 ns im unveraenderten hnap_fft64, eigene Teile >= +2,184 ns.
`timescale 1ns/1ps
`default_nettype none

module ng_tx_slot #(
    parameter TW_FILE    = "twiddle64_tx_s20p18.hex",
    parameter MAP_FILE   = "schlitz_map.hex",
    parameter REF_FILE   = "schlitz_ref.hex",
    parameter PILOT_FILE = "schlitz_pilot.hex",
    parameter G33_FILE   = "schlitz_g33.hex",
    parameter PEGEL_FILE = "schlitz_pegel.hex"      // C4.9: ng_txlp (Sendeverstärkung)
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // ---- Zeitbasis, Schalter ----------------------------------------------------------------------------
    input  wire               tb_stb,
    input  wire               sym_start,
    input  wire               win_en,
    input  wire               lp_en,
    input  wire [6:0]         pegel,            // C4.9: Dämpfung in 0,25 dB an ng_txlp (0 = Stand C3)
    // ---- Schlitzauftrag ---------------------------------------------------------------------------------
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [3:0]         job_stufe,
    output reg                job_err,
    output reg                slot_go,
    // ---- Sendebits (ng_ldpc_enc out_*) ------------------------------------------------------------------
    input  wire               in_valid,
    output wire               in_ready,
    input  wire               in_bit,
    input  wire               in_last,
    // ---- Abtastwerte an hnap_rate_tx ---------------------------------------------------------------------
    output wire               tx_stb,
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,
    output wire               tx_sat,
    output wire               tx_first,
    // ---- Beobachtung vor G33 ----------------------------------------------------------------------------
    output wire               pre_stb,
    output wire signed [15:0] pre_i,
    output wire signed [15:0] pre_q,
    output wire               pre_sat,
    output wire               pre_first,
    // ---- Status -----------------------------------------------------------------------------------------
    output wire               busy,
    output wire [6:0]         err_vec
);
    localparam [3:0] T_NG_REF = 4'd11, T_NG_DATA = 4'd12;
    localparam [3:0] SIDX_LETZT = 4'd13;

    // ------------------------------------------------------------ Ablauf
    reg        pend_r;
    reg  [3:0] pend_stufe_r;
    reg        act_r;
    reg  [3:0] stufe_r;
    reg  [3:0] sidx_r;            // naechstes Datensymbol 1...13
    reg        oj_valid_r;
    reg  [11:0] oj_ent_r;
    reg        oj_cells_r;
    reg        oj_first_r;
    reg        mj_start_r;
    reg        mj_first_r;
    reg        err_wd_r;

    wire       oj_ready;
    wire       oj_fire = oj_valid_r & oj_ready;
    wire       sym_go  = tb_stb & sym_start;

    assign job_ready = !pend_r;
    wire       job_fire = job_valid & job_ready;

    always @(posedge clk) begin
        if (rst) begin
            pend_r       <= 1'b0;
            pend_stufe_r <= 4'd0;
            act_r        <= 1'b0;
            stufe_r      <= 4'd0;
            sidx_r       <= 4'd0;
            oj_valid_r   <= 1'b0;
            oj_ent_r     <= 12'd0;
            oj_cells_r   <= 1'b0;
            oj_first_r   <= 1'b0;
            mj_start_r   <= 1'b0;
            mj_first_r   <= 1'b0;
            err_wd_r     <= 1'b0;
            job_err      <= 1'b0;
            slot_go      <= 1'b0;
        end else begin
            job_err    <= 1'b0;
            slot_go    <= 1'b0;
            mj_start_r <= 1'b0;
            err_wd_r   <= 1'b0;

            if (job_fire) begin
                if (job_stufe == 4'd15) begin
                    job_err <= 1'b1;
                end else begin
                    pend_r       <= 1'b1;
                    pend_stufe_r <= job_stufe;
                end
            end

            if (oj_fire) begin
                oj_valid_r <= 1'b0;
                mj_start_r <= oj_cells_r;
                mj_first_r <= oj_first_r;
            end

            if (sym_go) begin
                if (oj_valid_r && !oj_ready) begin
                    // Auftrag der vorigen Periode nicht angenommen: zurueckziehen (er kaeme ein Symbol zu spaet)
                    oj_valid_r <= 1'b0;
                    err_wd_r   <= 1'b1;
                end
                if (act_r) begin
                    oj_valid_r <= 1'b1;
                    oj_ent_r   <= {T_NG_DATA, 4'd0, 1'b0, (sidx_r == SIDX_LETZT), 2'd0};
                    oj_cells_r <= 1'b1;
                    oj_first_r <= (sidx_r == 4'd1);
                    sidx_r     <= sidx_r + 4'd1;
                    if (sidx_r == SIDX_LETZT)
                        act_r <= 1'b0;
                end else if (pend_r) begin
                    oj_valid_r <= 1'b1;
                    oj_ent_r   <= {T_NG_REF, 4'd0, 1'b1, 1'b0, 2'd0};
                    oj_cells_r <= 1'b0;
                    oj_first_r <= 1'b0;
                    act_r      <= 1'b1;
                    sidx_r     <= 4'd1;
                    stufe_r    <= pend_stufe_r;
                    pend_r     <= 1'b0;
                    slot_go    <= 1'b1;
                end
            end
        end
    end

    // ------------------------------------------------------------ Mapper
    wire        m_busy;
    wire        m_done;
    wire        m_ovr;
    wire        m_err_last;
    wire [5:0]  m_ncell_nc;
    wire [9:0]  m_chn_nc;
    wire        cell_valid;
    wire [5:0]  cell_bin;
    wire [19:0] cell_i;
    wire [19:0] cell_q;
    wire [7:0]  cell_sym_nc;
    wire [1:0]  cell_mod_nc;

    ng_mapper #(.MAP_FILE(MAP_FILE)) u_map (
        .clk(clk), .rst(rst),
        .sym_start(mj_start_r), .sym_ent({T_NG_DATA, 8'd0}), .sym_en(1'b1), .sym_first(mj_first_r),
        .sym_stufe(stufe_r),
        .sym_busy(m_busy), .sym_done(m_done), .sym_ovr(m_ovr), .sym_ncell(m_ncell_nc), .ch_ncell(m_chn_nc),
        .bit_valid(in_valid), .bit_ready(in_ready), .bit_data(in_bit), .bit_last(in_last), .err_last(m_err_last),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q), .cell_sym(cell_sym_nc),
        .cell_mod(cell_mod_nc)
    );

    // ------------------------------------------------------------ OFDM-Sender
    wire        o_busy;
    wire        o_sym_rdy;
    wire        o_play;
    wire        o_done_nc;
    wire        o_underrun;
    wire        o_err_cell;
    wire        o_fft_ovf;
    wire [6:0]  o_n_nc;

    ng_ofdm_tx #(.TW_FILE(TW_FILE), .REF_FILE(REF_FILE), .PILOT_FILE(PILOT_FILE)) u_ofdm (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(sym_start), .win_en(win_en),
        .job_valid(oj_valid_r), .job_ready(oj_ready), .job_ent(oj_ent_r), .job_send(1'b1), .job_cells(oj_cells_r),
        .job_ton(8'd0), .job_sr(1'b0), .job_srton(6'd0),          // C2 (C2.11): neue Eingänge von ng_ofdm_tx, hier keine Tonsymbole (Typ 13 kommt nicht vor)
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q), .cell_end(m_done),
        .tx_stb(pre_stb), .tx_i(pre_i), .tx_q(pre_q), .tx_sat(pre_sat), .tx_n(o_n_nc), .tx_first(pre_first),
        .busy(o_busy), .sym_rdy(o_sym_rdy), .play_ng(o_play), .job_done(o_done_nc),
        .err_underrun(o_underrun), .err_cell(o_err_cell), .err_fft_ovf(o_fft_ovf)
    );

    // ------------------------------------------------------------ Tiefpass G33
    wire        lp_busy_nc;
    wire        lp_ovr;

    ng_txlp #(.G33_FILE(G33_FILE), .PEGEL_FILE(PEGEL_FILE)) u_lp (
        .clk(clk), .rst(rst), .en(lp_en),
        .in_stb(pre_stb), .in_i(pre_i), .in_q(pre_q), .in_sat(pre_sat), .in_tag(pre_first), .pegel(pegel),
        .out_stb(tx_stb), .out_i(tx_i), .out_q(tx_q), .out_sat(tx_sat), .out_tag(tx_first),
        .busy(lp_busy_nc), .err_ovr(lp_ovr)
    );

    assign busy    = pend_r | act_r | oj_valid_r | m_busy | o_busy | o_sym_rdy | o_play;
    assign err_vec = {lp_ovr, m_ovr, m_err_last, o_fft_ovf, o_err_cell, err_wd_r, o_underrun};

    wire unused_ok = &{1'b0, m_ncell_nc, m_chn_nc, cell_sym_nc, cell_mod_nc, o_done_nc, o_n_nc, lp_busy_nc};
endmodule

`default_nettype wire
