// ng_tx_top.v - Sendekette von HNAP-NG komplett (Kopie von fpga/rtl/hnap_tx_top.v, AP-22, ARCH §6.4, §6.8
//               N1/N8/N9/N11; Aenderungen mit "// NG:" markiert, ng/fpga/einbau_plan.md §1.3, §1.8)
//
//   ng_tx_ctl ── hnap_symtab (Sende-Instanz, role_ue = role_tx, nur Port tx; ARCH §6.8 N9; Inhalt symtab_ng1)
//       │  Coder-Auftrag        │ Mapper-Auftrag              │ Symbol-Auftrag (an BEIDE Sender)
//       ▼                       ▼                             ▼
//   ng_tx_coder ──br_*──► hnap_mapper ──Zellen, cell_end──► hnap_ofdm_tx ──┐ alte Typen (Praeambeln, DLCTRL,
//       │   │                (Steuerkanaele)                                │ Sync-Info, ULCTRL, RA, NUR_PILOT)
//       │   └────ns_*──► ng_mapper ────Zellen, cell_end──► ng_ofdm_tx ─────┤ Typ 11 NG_REF, 12 NG_DATA, Fenster W1
//       │                (NG_DATA)                                          ▼
//       │ txm_* (TXMEM von ng_axil_regs), lrom_* (ng_ldpc_rom Port a)   Summe ──► ng_txlp (G33) ──► tx_stb, tx_i/q
//   hnap_ptt (la_* von ng_tx_ctl) ──► ptt_o, ptt_state, tx_idle (an hnap_timebase)
//
// NG: Zusammenfuehrung alt/neu (zwei OFDM-Sender, weil beide ihre IFFT fest enthalten und nicht veraendert werden):
// NG:   - Beide Sender bekommen JEDEN Symbol-Auftrag im selben Takt (oj_ready = beide bereit). Jeder sendet fuer die
// NG:     Typen des anderen ein Nullsymbol (hnap_ofdm_tx: Typ 11...15 -> NULL; ng_ofdm_tx: alle ausser 11/12 -> NULL).
// NG:     job_cells und der Zellenstrom gehen nur an den Sender des Typs. hnap_ofdm_tx sieht weiter Bit 4 (pn_reset)
// NG:     jedes gesendeten Auftrags; die alte Pilot-PN laeuft nur an alten Pilotsymbolen weiter.
// NG:   - Beide geben ihren Abtastwert genau 3 Takte nach tb_stb aus. Die Weiche ist die gesaettigte Summe beider
// NG:     Ausgaenge: in jeder Symbolperiode ist einer der beiden 0 - bis auf den Abtastwert 0 der Periode nach einem
// NG:     NG-Symbol. Dort traegt ng_ofdm_tx bei win_en = 1 den Fensterauslauf trunc0(x[0], 9) des letzten NG-Symbols;
// NG:     er wird dem ersten Schutzzeit-Abtastwert des alten Folgesymbols ueberlagert (bzw. steht allein, wenn nichts
// NG:     folgt). Das alte Symbol bleibt in den Abtastwerten 1...67 bitgleich. Am Uebergang alt -> NG beginnt das
// NG:     Referenzsymbol mit dem halben ersten Wert (kein Auslauf des alten Symbols) - wie ein einzelner Schlitz in
// NG:     ng/sim/schlitz_fest.py. Fenster W1 wirkt also nur an NG-Symbolen; mit win_en = 0 ist die Summe ein Umschalter.
// NG:   - ng_txlp (G33) liegt hinter der Summe und filtert alle Symbole, alt und neu (gleiche Laufzeit fuer Praeambel
// NG:     und Daten). tx_stb kommt 4 Takte nach tb_stb (3 + 1; Vorlage 3). Mit lp_en = 1 traegt der Ausgang beim
// NG:     tb_stb n den Filterwert y[n - 1]: Laufzeit 16 (Gruppe) + 1 = 17 Abtastwerte, Nachlauf 32 + 1 (+ 1 Auslauf W1).
// NG:     lp_en = 0: nur der eine Takt; mit win_en = lp_en = 0 sind die alten Symbole bitgleich zur Vorlage.
// NG:   Mehrkosten gegenueber einer gemeinsamen IFFT (Zahlen aus ng/tb/tx_slot/ergebnis.txt, Kopf ng_ofdm_tx.v): die
// NG:   zweite hnap_fft64 373 LUT, 355 FF, 1 RAMB36, 4 DSP, der zweite Ausgabepuffer 1 RAMB18 und die doppelte
// NG:   Ablaufsteuerung (Teil der 509 LUT / 356 FF von ng_ofdm_tx ohne IFFT, nicht einzeln gemessen).
//
// Ausserhalb (geteilt bzw. Plattform): hnap_timebase, ng_axil_regs (TXMEM, Latch-Register),
// ng_ldpc_rom (Port b gehoert spaeter dem Decoder), hnap_rate_tx (tx_stb -> smp_stb, tx_i/q).         NG: Namen
// Verdrahtung in ng_core: tb_stb, tx_sym_start, tx_frame/sf/sym, pt_*, lt_*, epoch_valid, tx_pend,
// tx_flush = tx_jump_big | tb_restart von hnap_timebase; tx_quiet, tx_idle an hnap_timebase; lat_* <->
// ng_axil_regs; ue_rach[16] = send_ra, ue_ra_done; COMPAT[1] -> compat_tx_wrap, COMPAT[4] -> compat_ptt_gap;
// PTT -> ptt_cfg; CTRL[2] -> tx_enable; err_tx_sat (= tx_stb & tx_sat) -> err_in[4] (ERR_STATUS.tx_sat,
// CNT_TX_SAT); err_budget -> err_in[7] (ERR_STATUS.budget). Fensterbus SYMTAB: Schreibzugriffe an beide
// Symboltabellen-Instanzen (Sende- und Empfangsinstanz), gelesen wird eine (xb_ack/xb_rdata dieser Instanz).
// NG: NG_CFG[8] -> win_en, NG_CFG[9] -> lp_en.
//
// ROM-Dateien (Parameter; ARCH §17 W1): die alten in fpga_ng/rtl/rom/ (tools/gen_roms.py), die neuen
// (symtab_ng1, schlitz_*) in ng/rtl/rom/.                                                            NG
//
// C1: Steuerbereich (ng/fpga/einbau_plan_c.md §2.1 Nr. 2-4, ng/fpga/c1_naht.md §3), nur BS mit sw_en = 1 und der
// C1:   Symboltafel symtab_ng2 (die Software lädt sie über den Fensterbus SYMTAB; der Parameter bleibt symtab_ng1):
// C1:   - neue Ports: sw_en (NG_CFG[4]), lat_sw0/lat_sw1 (gelatchte SW_TAB<p> aus ng_axil_regs) -> ng_tx_ctl;
// C1:     ue_u2_akt (UE: UL-Schlitz 2 zur Sendung entschieden, Klasse KU) <- ng_tx_ctl, an ng_rx_chain.
// C1:   - ng_tx_ctl.cj_sw -> ng_tx_coder.src_sw: Coder-Auftrag kind 6 schreibt die fertigen Ringe aus dem TXMEM
// C1:     (Schlitz 3 ab Byte 448 + 16·k) in den Bitspeicher ab 9728 + 80·SE.
// C1:   - SE (Typ 12, Art 1) gehen wie NG_DATA an ng_mapper (QPSK, 40 Zellen) und ng_ofdm_tx (Pilotzeile = slot-Feld);
// C1:     ns_sw = (mj_kind == 6) und ns_se = mj_slot stellen den Leser von ng_tx_coder auf das SE. SREF (Typ 11,
// C1:     Art 1) geht wie NG_REF an ng_ofdm_tx (Referenzsymbol, tx_first).
// C1:   - Mit sw_en = 0 und lat_sw0 = lat_sw1 = 0 (offene Eingänge der bestehenden Prüfstände) bitgleich zum Stand M2.
//
// C2: Tonsymbole T1/T2 des UE (Typ 13, ng/fpga/c2_naht.md §1 Nr. 6, §3; Symboltafel symtab_ng3, von der Software
// C2:   über den Fensterbus SYMTAB geladen):
// C2:   - neue Eingänge ton_en (in ng_core: NG_CFG[6] & NG_CFG[4]), ue_ton[9:0] (UE_TON), q_ok_stb/q_ok_slot/q_ok_sf
// C2:     (crc_ok eines DL-Datenpakets aus ng_rx_chain) -> ng_tx_ctl; neue Ausgänge ue_sr_done, ue_ton_st[13:0] (an
// C2:     ng_axil_regs), ue_t2_akt (Klasse KT, an ng_rx_chain), cnt_ton_tx (-> cnt_ng[6]); Parameter TON_FILE
// C2:     (schlitz_ton.hex) an ng_ofdm_tx.
// C2:   - ng_tx_ctl.oj_ton/oj_sr/oj_srton -> ng_ofdm_tx.job_ton/job_sr/job_srton; Typ 13 ist ein Symbol von ng_ofdm_tx
// C2:     (oj_ng mit ton_en), hnap_ofdm_tx sendet dafür wie für Typ 11/12 ein Nullsymbol.
// C2:   - Mit ton_en = 0 (oder offenen neuen Eingängen der bestehenden Prüfstände) bitgleich zum Stand C1.
//
// C3: Kodierauftrag kind 7 „Block“, Kanäle Systemblock (BS, DL-SF0 49 … 58) und Anfrage (UE, UL-SF0 53 … 57)
// C3:   (ng/fpga/c3_naht.md §1 Nr. 5, §2.2, §2.3, §7; Symboltafel symtab_ng4, von der Software geladen):
// C3:   - lat_sw0/lat_sw1 28 bit: [19] sb_valid, [27:20] sb_l des gelatchten SW_TAB<p> (Bits [18:0] wie bisher);
// C3:     cj_sw 28 bit an ng_tx_coder.src_sw (kind 7 Schlitz 2 liest sb_l). ue_rach[6:0] = Ringlänge der Anfrage geht
// C3:     wie bisher als src_rach an ng_tx_coder und neu als ra_l an ng_tx_ctl (Zellen ja/nein).
// C3:   - neue Ausgänge ue_u1_akt (UE: UL-Schlitz 1 zur Sendung entschieden, Pegel, an ng_rx_chain/ng_rx_ctl) und
// C3:     cnt_sb_tx (BS: Systemblock mit Zellen gesendet, Puls, ab Stufe 2 -> cnt_inc[4]).
// C3:   - Blocksymbole (Typ 12, Art 2/3) gehen wie NG_DATA an ng_mapper (QPSK, mj_stufe 0) und ng_ofdm_tx (Pilotzeile aus
// C3:     dem Zähler m wie im Datenschlitz); ns_blk = (mj_kind == 7) stellt den Leser von ng_tx_coder mit dem ersten
// C3:     Blocksymbol (mj_first) auf den Bitspeicher ab 10240. Die Referenz (Typ 11, Art 2/3) geht wie NG_REF an
// C3:     ng_ofdm_tx (Referenzsymbol, tx_first).
// C3:   - Ohne Art 2/3 in der Tafel (symtab_ng1 … ng3) bitgleich zum Stand C2 (ng_tx_ctl.v Kopf C3: der alte RA-Auftrag
// C3:     kind 5 kommt drei Symbole später, am lt-Punkt von RA_REQ).
// C3: STUFE 3 „Abbau“ (C3.19, c3_naht.md §8.3): hnap_mapper (u_mapper) ist entfernt – er bildete nur die alten
// C3:   Steuerkanäle ab –, ebenso die Eingänge lat_assign0/1, lat_ulctrl, bs_syncinfo, der Ausgang lat_ucslot und die
// C3:   Parameter QPSK_FILE … QAM256_FILE. hnap_ofdm_tx bleibt (Präambeln S0A/S0B/S1, Taktgeber der Weiche), bekommt aber
// C3:   keine Zellen mehr; hnap_ptt bekommt la_ulctrl = 0. ue_rach ist UE_RA ([16] send, [6:0] ring_l, [15:7] 0).
//
// C4.9: Kanal „Sondierung“ (Typ 14, ng/fpga/c4_naht.md §5.1, §17 B23; Tafel symtab_ng5, UL 32):
// C4.9:   - ue_ton 11 bit ([10] = UE_TON.sond) an ng_tx_ctl; neue Ausgänge ue_sond_done (Puls am Punkt B: löscht
// C4.9:     UE_TON.sond, zählt CNT_SOND), ue_sond_st (-> UE_TON[30]), ue_sond_akt (Klasse KS, an ng_rx_chain/ng_rx_ctl).
// C4.9:   - Die Weiche oj_ng nimmt Typ 14 bei ton_en auf (wie Typ 13); ng_ofdm_tx sendet dafür die Referenz des Typs 11
// C4.9:     ohne tx_first, hnap_ofdm_tx wie für 11 … 15 ein Nullsymbol.
// C4.9:   - Mit ue_ton[10] = 0 bzw. ohne ton_en oder ohne Typ 14 in der Tafel bitgleich zum Stand C4a.
`timescale 1ns/1ps
`default_nettype none

module ng_tx_top #(                                         // NG: Modulname
    parameter SYMTAB_FILE = "symtab_ng1.hex",               // NG: war symtab_v1.hex
    parameter S0_FILE     = "s0_sign.hex",
    parameter S1_FILE     = "s1_sign.hex",
    parameter TW_FILE     = "twiddle64_tx_s20p18.hex",
    parameter PRE_FILE    = "preamble_i16.hex",
    parameter MAP_FILE    = "schlitz_map.hex",              // NG: ng_mapper
    parameter REF_FILE    = "schlitz_ref.hex",              // NG: ng_ofdm_tx
    parameter PILOT_FILE  = "schlitz_pilot.hex",            // NG: ng_ofdm_tx
    parameter G33_FILE    = "schlitz_g33.hex",              // NG: ng_txlp
    parameter TON_FILE    = "schlitz_ton.hex",              // C2: ng_ofdm_tx (Tontafel, c2_naht.md §2.1)
    parameter PEGEL_FILE  = "schlitz_pegel.hex"             // C4.9: ng_txlp (Sendeverstärkung)
) (
    input  wire               clk,
    input  wire               rst,
    // ---- Konfiguration ---------------------------------------------------------------------------------
    input  wire               role_tx,          // ROLE[0]
    input  wire               tx_enable,        // CTRL[2]
    input  wire               compat_tx_wrap,   // COMPAT[1]
    input  wire               compat_ptt_gap,   // COMPAT[4]
    input  wire [26:0]        ptt_cfg,          // PTT
    input  wire               win_en,           // NG: NG_CFG[8], Fenster W1 an den NG-Symbolen
    input  wire               lp_en,            // NG: NG_CFG[9], Sendetiefpass G33 (0 = durchreichen)
    input  wire               sw_en,            // C1: NG_CFG[4], Steuerbereich (Art-1-Einträge der Symboltafel)
    // ---- Zeitbasis -------------------------------------------------------------------------------------
    input  wire               tb_stb,
    input  wire               tx_sym_start,
    input  wire [15:0]        tx_frame,
    input  wire [2:0]         tx_sf,
    input  wire [5:0]         tx_sym,
    input  wire               pt_sym_start,
    input  wire [2:0]         pt_sf,
    input  wire [5:0]         pt_sym,
    input  wire               lt_sym_start,
    input  wire [2:0]         lt_sf,
    input  wire [5:0]         lt_sym,
    input  wire               tx_flush,
    input  wire               epoch_valid,
    input  wire               tx_pend,
    output wire               tx_quiet,
    output wire               tx_idle,
    // ---- ng_axil_regs: Sendeprotokoll, Registerquellen, TXMEM ------------------------------------------
    output wire               lat_stb,
    output wire               lat_par,
    output wire [5:0]         lat_mask,
    output wire               lat_last,
    output wire               lat_need,
    input  wire [31:0]        lat_desc0,
    input  wire [31:0]        lat_desc1,
    input  wire [1:0]         commit_pending,
    input  wire [16:0]        ue_rach,          // C3 Stufe 3: UE_RA ([16] send, [6:0] ring_l, [15:7] 0)
    output wire               ue_ra_done,
    input  wire               ue_dlctrl_stb,
    input  wire [31:0]        ue_dlctrl,
    input  wire [27:0]        lat_sw0,          // C1: gelatchtes SW_TAB0 {L[6:0], valid2, kand2, valid1, kand1, valid0, kand0};
                                                // C3: {sb_l[7:0], sb_valid, ...} (28 bit, c3_naht.md §7)
    input  wire [27:0]        lat_sw1,          // C1: gelatchtes SW_TAB1 (C3: 28 bit)
    output wire               ue_u2_akt,        // C1: UE: UL-Schlitz 2 zur Sendung entschieden (Klasse KU), an ng_rx_chain
    output wire               ue_u1_akt,        // C3: UE: UL-Schlitz 1 zur Sendung entschieden (Pegel), an ng_rx_chain
    output wire               cnt_sb_tx,        // C3: BS: Systemblock mit Zellen gesendet (Puls) -> cnt_inc[4] (Stufe 2)
    // ---- C2: Töne (c2_naht.md §3.1) --------------------------------------------------------------------
    input  wire               ton_en,           // C2: NG_CFG[6] & NG_CFG[4]: Typ-13-Einträge sind Tonsymbole (nur UE)
    input  wire [10:0]        ue_ton,           // C2: UE_TON {srton[5:0], qart[1:0], sr_t1, sr}; C4.9: + [10] sond
    input  wire [6:0]         pegel,            // C4.9: Ist-Dämpfung in 0,25 dB (ng_stell) an ng_txlp; 0 = Stand C3
    input  wire               q_ok_stb,         // C2: DL-Datenpaket Typ 0 mit crc_ok = 1 (Puls, ng_rx_chain)
    input  wire [1:0]         q_ok_slot,        // C2: dessen Schlitz
    input  wire [2:0]         q_ok_sf,          // C2: dessen Unterrahmen
    output wire               ue_sr_done,       // C2: Puls: SR in ein Tonsymbol aufgenommen (löscht UE_TON.sr)
    output wire [13:0]        ue_ton_st,        // C2: {t1_sr, t1_q[3:0], t2_sr, t2_q[7:0]} -> UE_TON[29:16]
    output wire               ue_t2_akt,        // C2: PTT für T2 angefordert (Klasse KT), an ng_rx_chain
    output wire               cnt_ton_tx,       // C2: je gesendetem Ton ein Puls -> cnt_ng[6]
    output wire               ue_sond_done,     // C4.9: Puls: Sondierung in das Symbol aufgenommen (löscht UE_TON.sond,
                                                //       zählt CNT_SOND; das ODER mit ev_sond bildet ng_core)
    output wire               ue_sond_st,       // C4.9: zuletzt ausgewertetes Typ-14-Symbol gesendet -> UE_TON[30]
    output wire               ue_sond_akt,      // C4.9: Klasse KS (Pegel), an ng_rx_chain / ng_rx_ctl
    output wire               txm_en,
    output wire               txm_par,
    output wire [1:0]         txm_slot,
    output wire [8:0]         txm_idx,
    input  wire               txm_valid,
    input  wire [7:0]         txm_byte,
    // ---- NG: ng_ldpc_rom Port a (ersetzt hnap_ilv_rom Port a) ------------------------------------------
    output wire               lrom_ten,
    output wire [9:0]         lrom_taddr,
    input  wire [17:0]        lrom_tdata,
    output wire               lrom_ken,
    output wire [11:0]        lrom_kaddr,
    input  wire [17:0]        lrom_kdata,
    // ---- Fensterbus SYMTAB (Sende-Instanz) -------------------------------------------------------------
    input  wire               xb_sel,
    input  wire               xb_we,
    input  wire [9:0]         xb_addr,
    input  wire [31:0]        xb_wdata,
    input  wire [3:0]         xb_wstrb,
    output wire               xb_ack,
    output wire [31:0]        xb_rdata,
    // ---- Abtastwerte (an hnap_rate_tx: smp_stb, tx_i, tx_q) --------------------------------------------
    output wire               tx_stb,           // NG: 4 Takte nach tb_stb (Vorlage 3), hinter ng_txlp
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,
    output wire               tx_sat,
    output wire [6:0]         tx_n,             // NG: Abtastzaehler von hnap_ofdm_tx VOR ng_txlp (steht einen Takt frueher)
    output wire               tx_first,         // NG: Ausgangswert gehoert zum ersten Abtastwert eines Schlitzes (ng_txlp.out_tag)
    // ---- PTT -------------------------------------------------------------------------------------------
    output wire               ptt_o,
    output wire               ptt_state,
    // ---- Fehler ----------------------------------------------------------------------------------------
    output wire               err_tx_sat,       // tx_stb & tx_sat -> ERR_STATUS.tx_sat, CNT_TX_SAT
    output wire               err_budget,       // -> ERR_STATUS.budget
    output wire [9:0]         err_vec           // NG: [7:0] Einzelursachen (ng_tx_ctl), [8] ng_mapper.err_last, [9] ng_txlp.err_ovr
);
    /* verilator lint_off PINCONNECTEMPTY */   // offene Ausgaenge (Beobachtung, Empfangsport) sind gewollt
    localparam [3:0] T_NG_REF = 4'd11, T_NG_DATA = 4'd12;      // NG
    localparam [3:0] T_TON = 4'd13;                            // C2: Tonsymbol
    localparam [3:0] T_SOND = 4'd14;                           // C4.9: Sondiersymbol
    localparam [2:0] K_STEUER = 3'd6;                          // C1: Mapper-Auftrag eines SE (ng_tx_ctl)
    localparam [2:0] K_BLOCK  = 3'd7;                          // C3: Mapper-Auftrag eines Blocksymbols (ng_tx_ctl)

    // ------------------------------------------------------------------ Symboltabelle (Sende-Instanz)
    wire        st_req;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire        st_valid;
    wire [11:0] st_ent;

    hnap_symtab #(.INIT_FILE(SYMTAB_FILE)) u_symtab (
        .clk(clk), .rst(rst), .role_ue(role_tx),
        .tx_req(st_req), .tx_sf(st_sf), .tx_sym(st_sym), .tx_valid(st_valid), .tx_ent(st_ent),
        .tx_type(), .tx_slot(), .tx_pilot(), .tx_pn_reset(), .tx_first(), .tx_last(),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0), .rx_valid(), .rx_ent(), .rx_type(), .rx_slot(),
        .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(xb_sel), .xb_we(xb_we), .xb_addr(xb_addr), .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb),
        .xb_ack(xb_ack), .xb_rdata(xb_rdata)
    );

    // ------------------------------------------------------------------ Ablaufsteuerung
    wire        la_stb, la_on;                  // C3 Stufe 3: ohne la_ulctrl
    wire        cj_valid, cj_ready, cj_par;
    wire [2:0]  cj_kind;
    wire [3:0]  cj_stufe;                       // NG: war cj_mcs[2:0]
    wire [1:0]  cj_rv;                          // NG
    wire [1:0]  cj_slot;
    wire [27:0] cj_sw;                          // C1: lat_sw<p> des Auftrags kind 6; C3: 28 bit (kind 7: sb_l)
    wire        c_done, c_err;
    wire        mj_start, mj_first;
    wire [11:0] mj_ent;
    wire [2:0]  mj_kind;
    wire [3:0]  mj_stufe;                       // NG: war mj_mcs[2:0]
    wire [1:0]  mj_slot;
    wire        m_busy, m_done, m_ovr;
    wire        oj_valid, oj_ready, oj_send, oj_cells;
    wire [11:0] oj_ent;
    wire [7:0]  oj_ton;                         // C2: Quittungstöne des Tonsymbols
    wire        oj_sr;                          // C2: SR-Ton senden
    wire [5:0]  oj_srton;                       // C2: seine Nummer
    wire        o_underrun, o_err_cell, o_fft_ovf;
    wire        c_err_budget;                   // NG: err_budget von ng_tx_ctl
    wire [7:0]  c_err_vec;                      // NG

    ng_tx_ctl u_ctl (                           // NG: ng_tx_ctl
        .clk(clk), .rst(rst),
        .role_tx(role_tx), .tx_enable(tx_enable), .commit_pending(commit_pending), .sw_en(sw_en),        // C1: sw_en
        .tb_stb(tb_stb), .tx_sym_start(tx_sym_start), .tx_frame(tx_frame), .tx_sf(tx_sf), .tx_sym(tx_sym),
        .pt_sym_start(pt_sym_start), .pt_sf(pt_sf), .pt_sym(pt_sym),
        .lt_sym_start(lt_sym_start), .lt_sf(lt_sf), .lt_sym(lt_sym),
        .tx_flush(tx_flush), .epoch_valid(epoch_valid), .tx_pend(tx_pend), .tx_quiet(tx_quiet),
        .la_stb(la_stb), .la_on(la_on),                                                                     // C3 Stufe 3: ohne la_ulctrl
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym), .st_valid(st_valid), .st_ent(st_ent),
        .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),                                          // C3 Stufe 3: ohne lat_ucslot
        .lat_last(lat_last), .lat_need(lat_need),
        .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),                                                       // C3 Stufe 3: ohne lat_assign0/1, lat_ulctrl
        .lat_sw0(lat_sw0), .lat_sw1(lat_sw1),                                                               // C1: lat_sw
        .send_ra(ue_rach[16]), .ra_l(ue_rach[6:0]), .ue_ra_done(ue_ra_done),                                // C3: ra_l
        .ue_dlctrl_stb(ue_dlctrl_stb), .ue_dlctrl(ue_dlctrl), .ue_u2_akt(ue_u2_akt),                        // C1: ue_u2_akt
        .ue_u1_akt(ue_u1_akt), .cnt_sb_tx(cnt_sb_tx),                                                       // C3
        .ton_en(ton_en), .ue_ton(ue_ton), .q_ok_stb(q_ok_stb), .q_ok_slot(q_ok_slot), .q_ok_sf(q_ok_sf),    // C2
        .ue_sr_done(ue_sr_done), .ue_ton_st(ue_ton_st), .ue_t2_akt(ue_t2_akt), .cnt_ton_tx(cnt_ton_tx),     // C2
        .ue_sond_done(ue_sond_done), .ue_sond_st(ue_sond_st), .ue_sond_akt(ue_sond_akt),                    // C4.9
        .cj_valid(cj_valid), .cj_ready(cj_ready), .cj_kind(cj_kind), .cj_stufe(cj_stufe), .cj_rv(cj_rv),    // NG: Stufe, rv
        .cj_par(cj_par),
        .cj_slot(cj_slot), .cj_sw(cj_sw),                                                                   // C1: cj_sw; C3 Stufe 3: ohne cj_assign/_ulctrl
        .c_done(c_done), .c_err(c_err),
        .mj_start(mj_start), .mj_ent(mj_ent), .mj_kind(mj_kind), .mj_stufe(mj_stufe), .mj_slot(mj_slot),    // NG: Stufe
        .mj_first(mj_first), .m_busy(m_busy), .m_done(m_done), .m_ovr(m_ovr),
        .oj_valid(oj_valid), .oj_ready(oj_ready), .oj_ent(oj_ent), .oj_send(oj_send), .oj_cells(oj_cells),
        .oj_ton(oj_ton), .oj_sr(oj_sr), .oj_srton(oj_srton),                                                // C2
        .o_underrun(o_underrun), .o_err_cell(o_err_cell), .o_fft_ovf(o_fft_ovf),
        .err_budget(c_err_budget), .err_vec(c_err_vec),                                                     // NG: Namen
        .ord_stb(), .ord_frame(), .ord_sf(), .ord_sym(), .cq_level()
    );

    // NG: Aufteilung der Mapper- und Symbol-Auftraege nach dem Symboltyp
    wire        mj_ng = (mj_ent[11:8] == T_NG_DATA);                                // Zellen von ng_mapper
    wire        oj_ng = (oj_ent[11:8] == T_NG_REF) || (oj_ent[11:8] == T_NG_DATA) ||  // Symbol von ng_ofdm_tx
                        (ton_en && (oj_ent[11:8] == T_TON)) ||                      // C2: Tonsymbol (ohne Zellen)
                        (ton_en && (oj_ent[11:8] == T_SOND));                       // C4.9: Sondiersymbol (ohne Zellen)

    // ------------------------------------------------------------------ Coder
    wire        ns_valid, ns_ready, ns_bit, ns_last;        // NG: Bitstrom der Datenslots an ng_mapper
    wire        nm_done;                                    // NG: ng_mapper.sym_done

    ng_tx_coder u_coder (                       // NG: ng_tx_coder
        .clk(clk), .rst(rst),
        .job_valid(cj_valid), .job_ready(cj_ready), .job_kind(cj_kind), .job_stufe(cj_stufe), .job_rv(cj_rv),   // NG
        .job_par(cj_par), .job_slot(cj_slot),
        .src_ra_l(ue_rach[6:0]),                                                                // C3 Stufe 3: war src_assign … src_ulctrl
        .src_sw(cj_sw),                                                                         // C1
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .lrom_ten(lrom_ten), .lrom_taddr(lrom_taddr), .lrom_tdata(lrom_tdata),                  // NG: statt ilv_*
        .lrom_ken(lrom_ken), .lrom_kaddr(lrom_kaddr), .lrom_kdata(lrom_kdata),
        .ns_start(mj_start & mj_ng), .ns_first(mj_first), .ns_bank(mj_slot[0]), .ns_stufe(mj_stufe),    // NG
        .ns_sw(mj_kind == K_STEUER), .ns_se(mj_slot),                                                   // C1: SE
        .ns_blk(mj_kind == K_BLOCK),                                                                    // C3: Block
        .ns_end(nm_done), .ns_valid(ns_valid), .ns_ready(ns_ready), .ns_bit(ns_bit), .ns_last(ns_last), // NG
        .busy(), .done(c_done), .err(c_err), .done_len(),
        .mon_pre_valid(), .mon_pre_byte(), .mon_enc_valid(), .mon_enc_byte(),
        .mon_bw_en(), .mon_bw_addr(), .mon_bw_bit(), .mon_bw_idx()
    );

    // ------------------------------------------------------------------ Mapper
    // NG: hnap_mapper nur noch fuer die Steuerkanaele, ng_mapper fuer NG_DATA; C3 Stufe 3: hnap_mapper entfällt
    wire               nm_busy, nm_ovr, nm_err_last;        // NG: Status von ng_mapper
    wire               ncell_valid;                         // NG: Zellen von ng_mapper
    wire [5:0]         ncell_bin;
    wire [19:0]        ncell_i, ncell_q;

    ng_mapper #(.MAP_FILE(MAP_FILE)) u_ngmap (                                                  // NG: neu
        .clk(clk), .rst(rst),
        .sym_start(mj_start & mj_ng), .sym_ent(mj_ent), .sym_en(1'b1), .sym_first(mj_first), .sym_stufe(mj_stufe),
        .sym_busy(nm_busy), .sym_done(nm_done), .sym_ovr(nm_ovr), .sym_ncell(), .ch_ncell(),
        .bit_valid(ns_valid), .bit_ready(ns_ready), .bit_data(ns_bit), .bit_last(ns_last), .err_last(nm_err_last),
        .cell_valid(ncell_valid), .cell_bin(ncell_bin), .cell_i(ncell_i), .cell_q(ncell_q),
        .cell_sym(), .cell_mod()
    );

    assign m_busy = nm_busy;                    // NG; C3 Stufe 3: ohne hnap_mapper
    assign m_done = nm_done;                    // NG; C3 Stufe 3
    assign m_ovr  = nm_ovr;                     // NG; C3 Stufe 3

    // ------------------------------------------------------------------ OFDM-Sender
    // NG: zwei Sender, beide mit jedem Symbol-Auftrag (siehe Kopf); job_ready haengt in beiden nur von Registern ab
    wire               o_busy, o_sym_rdy, o_job_done;
    wire               ho_ready, no_ready;                  // NG
    wire               ho_stb, ho_sat;                      // NG: Ausgang von hnap_ofdm_tx
    wire signed [15:0] ho_i, ho_q;
    wire               ho_underrun, ho_err_cell, ho_fft_ovf;
    wire               no_stb, no_sat, no_first;            // NG: Ausgang von ng_ofdm_tx
    wire signed [15:0] no_i, no_q;
    wire               no_underrun, no_err_cell, no_fft_ovf;

    assign oj_ready = ho_ready & no_ready;                  // NG

    hnap_ofdm_tx #(.TW_FILE(TW_FILE), .PRE_FILE(PRE_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_ofdm (
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(tx_sym_start), .compat_tx_wrap(compat_tx_wrap),
        .job_valid(oj_valid & no_ready), .job_ready(ho_ready), .job_ent(oj_ent), .job_send(oj_send),    // NG: & no_ready
        .job_cells(1'b0),                                                                       // NG: nur alte Typen; C3 Stufe 3: keine mehr
        .cell_valid(1'b0), .cell_bin(6'd0), .cell_i(20'd0), .cell_q(20'd0), .cell_end(1'b0),   // C3 Stufe 3: ohne hnap_mapper
        .tx_stb(ho_stb), .tx_i(ho_i), .tx_q(ho_q), .tx_sat(ho_sat), .tx_n(tx_n),                // NG: Namen ho_*
        .busy(o_busy), .sym_rdy(o_sym_rdy), .job_done(o_job_done),
        .err_underrun(ho_underrun), .err_cell(ho_err_cell), .err_fft_ovf(ho_fft_ovf)            // NG: Namen ho_*
    );

    ng_ofdm_tx #(.TW_FILE(TW_FILE), .REF_FILE(REF_FILE), .PILOT_FILE(PILOT_FILE),
                 .TON_FILE(TON_FILE)) u_ngofdm (                                                // NG: neu; C2: TON_FILE
        .clk(clk), .rst(rst),
        .tb_stb(tb_stb), .sym_start(tx_sym_start), .win_en(win_en),
        .job_valid(oj_valid & ho_ready), .job_ready(no_ready), .job_ent(oj_ent), .job_send(oj_send),
        .job_cells(oj_cells & oj_ng),
        .job_ton(oj_ton), .job_sr(oj_sr), .job_srton(oj_srton),                                 // C2
        .cell_valid(ncell_valid), .cell_bin(ncell_bin), .cell_i(ncell_i), .cell_q(ncell_q), .cell_end(nm_done),
        .tx_stb(no_stb), .tx_i(no_i), .tx_q(no_q), .tx_sat(no_sat), .tx_n(), .tx_first(no_first),
        .busy(), .sym_rdy(), .play_ng(), .job_done(),
        .err_underrun(no_underrun), .err_cell(no_err_cell), .err_fft_ovf(no_fft_ovf)
    );

    assign o_underrun = ho_underrun | no_underrun;          // NG
    assign o_err_cell = ho_err_cell | no_err_cell;          // NG
    assign o_fft_ovf  = ho_fft_ovf | no_fft_ovf;            // NG

    // NG: Weiche = gesaettigte Summe (ho_stb und no_stb fallen zusammen: beide 3 Takte nach tb_stb, gleicher Reset)
    wire signed [16:0] sm_i   = {ho_i[15], ho_i} + {no_i[15], no_i};
    wire signed [16:0] sm_q   = {ho_q[15], ho_q} + {no_q[15], no_q};
    wire               sm_ovi = (sm_i[16] != sm_i[15]);
    wire               sm_ovq = (sm_q[16] != sm_q[15]);
    wire signed [15:0] mx_i   = sm_ovi ? {sm_i[16], {15{~sm_i[16]}}} : sm_i[15:0];
    wire signed [15:0] mx_q   = sm_ovq ? {sm_q[16], {15{~sm_q[16]}}} : sm_q[15:0];
    wire               mx_sat = ho_sat | no_sat | sm_ovi | sm_ovq;

    // NG: Sendetiefpass G33 (out_stb einen Takt nach in_stb; en = 0 reicht durch)
    wire               lp_ovr;

    ng_txlp #(.G33_FILE(G33_FILE), .PEGEL_FILE(PEGEL_FILE)) u_lp (                       // C4.9: + PEGEL_FILE
        .clk(clk), .rst(rst), .en(lp_en),
        .in_stb(ho_stb), .in_i(mx_i), .in_q(mx_q), .in_sat(mx_sat), .in_tag(no_first),
        .pegel(pegel),                                                                      // C4.9
        .out_stb(tx_stb), .out_i(tx_i), .out_q(tx_q), .out_sat(tx_sat), .out_tag(tx_first),
        .busy(), .err_ovr(lp_ovr)
    );

    assign err_tx_sat = tx_stb & tx_sat;
    assign err_budget = c_err_budget | nm_err_last | lp_ovr;        // NG: + ng_mapper.err_last, ng_txlp.err_ovr
    assign err_vec    = {lp_ovr, nm_err_last, c_err_vec};           // NG

    // ------------------------------------------------------------------ PTT
    hnap_ptt u_ptt (
        .clk(clk), .rst(rst), .tb_stb(tb_stb), .role_tx(role_tx),
        .lead(ptt_cfg[11:0]), .tail(ptt_cfg[23:12]), .pol(ptt_cfg[24]), .force_on(ptt_cfg[25]), .src(ptt_cfg[26]),
        .compat_gap(compat_ptt_gap),
        .la_stb(la_stb), .la_on(la_on), .la_ulctrl(1'b0),                                       // C3 Stufe 3: ULCTRL entfällt
        .ptt_o(ptt_o), .ptt_state(ptt_state), .ptt_auto(), .tx_idle(tx_idle)
    );

    /* verilator lint_on PINCONNECTEMPTY */

    wire unused_ok = &{1'b0, o_busy, o_sym_rdy, o_job_done, no_stb, ue_rach[15:7]};   // NG: + no_stb (gleich ho_stb); C3 Stufe 3: + ue_rach[15:7]
endmodule

`default_nettype wire
