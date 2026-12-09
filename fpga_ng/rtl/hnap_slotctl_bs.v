// hnap_slotctl_bs.v - Ablaufsteuerung des Empfaengers, BS-Teil: Random Access und Nutzerkontexte
// (AP-28, ARCH §5.1, §5.2 ra_window, §5.4, §6.5 Zeilen hnap_slotctl/hnap_ctx_ram, §8.3, §8.4, §11 Nr. 11)
//
// Bildet die Ablaufsteuerung BsRx von model/hnap_fxp/rx_top.py nach (normativ, AP-M3; Referenz
// H/phy/phy_bs.c:390-445, 455-512, 548-622). Rechnet nichts selbst; steuert hnap_sync (RA-Suche),
// hnap_chest, hnap_ctx_ram, den Lader (Client-Port, Arbiter in hnap_rx_chain), hnap_eq_track und das
// Empfangs-Backend. Gegenstueck fuer das UE: hnap_slotctl (AP-27). Ports, Regeln und Abweichungen:
// docs/abweichungen/ap28.md.
//
// BS-Symbolraster: je rx_sym_start der Zeitbasis (an tb_stb) wird ein Eintrag {Beginn b = t_abs - rx_smp,
// rx_frame, rx_sf, rx_sym} in ein Symbol-FIFO (2^QAW) geschrieben; die Verarbeitung laeuft retrospektiv
// aus dem Ringpuffer hinterher (Fensterende b + 67, ARCH §5.4). Abtastindizes: untere 32 bit von t_abs.
// Ein Abtastwert n gilt als geschrieben, wenn rb_t_wr - 1 - n als s32 >= 0 ist und rb_t_wr != 0.
//
// Ablauf (Zustand st_r, eine Taetigkeit zur Zeit, Vorrang in dieser Reihenfolge im Ruhezustand):
//   1. Akquisition der RA-Suche (hnap_sync.acq, jederzeit gemerkt): S1-Fenster (x_rd) in 64 Takten an
//      hnap_chest, Kanalschaetzung (R ueber r_* nach Kontext 0); d = s - b48 (b48 = Beginn von
//      (sf 0, sym 48)), rach_timing = d - 339 (= offset + 68 (rx_symbol - 53), offset = Lage von s + 1
//      im BS-Symbol, 68 am Symbolende), off68 = (d + 1) mod 68 == 0. Danach Kontext 0 anlegen:
//      theta = acq_theta (+ cfo_coarse, wenn COMPAT.nco_extra_step und nicht off68), dtheta = cfo,
//      nref = s + 1, rexp aus hnap_chest. RA-Symbol (Fensterende rach_end = s + 68) vormerken, wenn
//      es im RA-Fenster endet (d < 1020) und nicht (COMPAT.rach_drop_k68 und off68 und
//      rach_timing > 0) - die Referenz speist dieses Symbol nie ein (phy_bs.c:589-592, ARCH §11 Nr. 11).
//      Sonst verworfen; der Suchkontext wird am naechsten Fensterbeginn zurueckgesetzt.
//   2. RA-Symbol, sobald rach_end geschrieben ist: Kontext 0, Eintrag (sf 0, sym 53) der Tabelle
//      (RA_REQ: Piloten, kein PN-Reset), Fenster gemischt ab nref des Kontexts; Zellen mit
//      hnap_cellmap.cls = DATA -> Zellen-FIFO, CFO-Eintrag, Endemarke {rach_timing[15:0],
//      E[37:22]}, Auftrag Typ 6 (QPSK). Gemeldet wird auch rach_timing < 0 (zu frueh, phy_bs.c:
//      407-412); gebunden werden kann der Suchkontext nur nach einer Meldung mit rach_timing >= 0
//      (c0_bind_ok, siehe CTX_CMD).
//   3. Symbol-FIFO:
//      - RA-Fenster (sf 0, sym >= 48): bei sym 48 Suche neu starten (start_n = b + 63, lim_n =
//        b + 1087, ohne CFO-Filter), vorgemerktes RA-Symbol verwerfen; KEIN Nutzerempfang im
//        RA-Fenster, auch nicht fuer einen zugewiesenen UL-Slot 3 (phy_bs.c:576-594).
//      - sonst: erst wenn die RA-Suche ruht und kein RA-Vorgang aussteht. Eintrag der UL-Tabelle
//        (hnap_symtab Port rx, role_ue = 0); Nutzer = Nibble aus lat_assign der Paritaet rx_sf[0]
//        (DATA: ul[slot] = LO[16+4 slot +: 4], ULCTRL: ulctrl[slot] = HI[4 slot +: 4]). Am ersten
//        Symbol eines Kanals (first) wird entschieden: empfangen, wenn Nutzer != 0 und
//        ctx_valid[Nutzer]; die Entscheidung gilt bis zum letzten Symbol (last). Je Symbol:
//        NCO-Zustand lesen, Fenster b + 4 ... b + 67 gemischt ab b (nref = b, ARCH §5.4), theta_next
//        und b + 68 zurueck, Entzerrer-Auftrag (Kontext = Nutzer, pilot aus der Tabelle, Soft-Reset
//        = first, PN-Reset = pn_reset; phy_bs.c:601-608). Nach dem letzten Symbol: CFO-Eintrag,
//        Endemarke 0, Auftrag (Datenslot: Typ 4, MCS = USERTAB.ul_mcs des Nutzers zum Slotende,
//        job_drop = !USERTAB.valid wie phy_bs.c:316-319; ULCTRL: Typ 5).
//   Naechstes Symbol erst nach done des Entzerrers.
//
// CTX_CMD (ARCH §8.2): c0_bind_ok = 1 nach der Meldung eines RA-Symbols mit rach_timing >= 0 bis
// zur naechsten Akquisition oder bis zum ersten ausgefuehrten "binden" (c0_bound). hnap_rx_chain
// unterdrueckt "binden" bei c0_bind_ok = 0 (kein zu fruehes, verworfenes oder schon gebundenes
// Suchkontext-Abbild wird gebunden).
//
// Taktunabhaengig: alle Entscheidungen haengen nur von Abtastindizes, Zaehlerstaenden der Zeitbasis
// und Ergebnissen ab; gleiche Ausgaben in jedem Strobe-Raster (ARCH §4.2), solange die Budgets halten.
`timescale 1ns/1ps
`default_nettype none

module hnap_slotctl_bs #(
    parameter JTAGW   = 16,                 // Breite von eq_job_tag (hnap_eq_track.JTAGW)
    parameter QAW     = 4,                  // Symbol-FIFO 2^QAW Eintraege
    parameter S0_FILE = "s0_sign.hex",      // hnap_cellmap
    parameter S1_FILE = "s1_sign.hex"
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1
    // Konfiguration
    input  wire                 rx_en,          // CTRL.rx_enable und ROLE.role_rx = 0 (BS)
    input  wire                 compat_extra,   // COMPAT[5] nco_extra_step
    input  wire                 compat_k68,     // COMPAT[3] rach_drop_k68
    // Zeitbasis (hnap_timebase, RX-Zeitlinie der BS) und Ringpuffer
    input  wire                 tb_stb,
    input  wire [31:0]          t_abs,          // untere 32 bit von hnap_timebase.t_abs
    input  wire                 rx_sym_start,
    input  wire [15:0]          rx_frame,
    input  wire [2:0]           rx_sf,
    input  wire [5:0]           rx_sym,
    input  wire [6:0]           rx_smp,
    input  wire [31:0]          rb_t_wr,
    // gelatchte Zuweisungen (hnap_axil_regs lat_assign0/1 = {HI[7:0], LO[31:0]}, ARCH §8.4)
    input  wire [39:0]          lat_assign0,
    input  wire [39:0]          lat_assign1,
    // USERTAB (hnap_usertab q_*), kombinatorisch
    output wire [3:0]           ut_user,
    input  wire                 ut_valid,
    input  wire [2:0]           ut_mcs,
    // hnap_ctx_ram
    input  wire [15:0]          ctx_valid,
    // hnap_sync (RA-Suche)
    output reg                  sy_start,
    output reg  [31:0]          sy_start_n,
    output reg                  sy_lim_en,
    output reg  [31:0]          sy_lim_n,
    output reg                  sy_stop,
    input  wire                 sy_acq,
    input  wire [31:0]          sy_acq_n,
    input  wire [31:0]          sy_cfo,
    input  wire [31:0]          sy_cfo_coarse,
    input  wire [31:0]          sy_acq_theta,
    input  wire [3:0]           sy_acq_exp,
    input  wire [37:0]          sy_rssi_e,
    input  wire                 sy_active,
    output wire [5:0]           sy_x_rd_addr,
    // hnap_chest (x_re/x_im kommen direkt von hnap_sync.x_rd_re/im)
    output reg                  ch_x_valid,
    output reg  [5:0]           ch_x_idx,
    output reg                  ch_start,
    output reg  [3:0]           ch_start_e,
    input  wire                 ch_done,
    input  wire signed [6:0]    ch_rexp,
    // hnap_ctx_ram: Kontext 0 anlegen, NCO-Zustand je Kontext
    output reg                  init_valid,
    input  wire                 init_ready,
    output reg  signed [6:0]    init_rexp,
    output reg  [31:0]          init_theta,
    output reg  [31:0]          init_dtheta,
    output reg  [31:0]          init_nref,
    output reg                  nco_rd_valid,
    input  wire                 nco_rd_ready,
    output wire [3:0]           nco_rd_ctx,
    input  wire                 nco_rd_done,
    input  wire [31:0]          nco_theta,
    input  wire [31:0]          nco_dtheta,
    input  wire [31:0]          nco_nref,
    output reg                  nco_wr_valid,
    input  wire                 nco_wr_ready,
    output wire [3:0]           nco_wr_ctx,
    output reg  [31:0]          nco_wr_theta,
    output reg  [31:0]          nco_wr_nref,
    // Lader-Client (Symbolfenster; fft = norm = mix_en = from_en = 1, mix_from = nref)
    output reg                  ld_job_valid,
    input  wire                 ld_job_ready,
    output reg  [31:0]          ld_job_end,
    output reg  [31:0]          ld_job_nref,
    output reg  [31:0]          ld_job_theta,
    output reg  [31:0]          ld_job_dtheta,
    input  wire                 ld_done,
    input  wire [3:0]           ld_res_exp,
    input  wire                 ld_res_ok,
    input  wire [31:0]          ld_res_theta_next,
    input  wire                 ld_fft_done,
    // hnap_eq_track
    output reg                  eq_job_valid,
    input  wire                 eq_job_ready,
    output wire [3:0]           eq_job_ctx,
    output reg                  eq_job_pilot,
    output reg  [3:0]           eq_job_es,
    output reg                  eq_job_soft_rst,
    output reg                  eq_job_pn_rst,
    output reg  [JTAGW-1:0]     eq_job_tag,
    input  wire                 eq_done,
    input  wire [31:0]          eq_res_dtheta,
    input  wire                 eq_cell_valid,
    input  wire [5:0]           eq_cell_bin,
    input  wire [15:0]          eq_cell_i,
    input  wire [15:0]          eq_cell_q,
    // hnap_symtab Port rx (Empfangs-Instanz, role_ue = 0)
    output reg                  st_req,
    output wire [2:0]           st_sf,
    output wire [5:0]           st_sym,
    input  wire                 st_valid,
    input  wire [11:0]          st_ent,
    // Empfangs-Backend: Auftrag (nach der Endemarke) und Zellen-FIFO
    output reg                  bj_valid,
    input  wire                 bj_ready,
    output reg  [3:0]           bj_type,
    output reg  [2:0]           bj_mcs,
    output reg  [3:0]           bj_userid,
    output reg  [15:0]          bj_frame,
    output reg  [2:0]           bj_sf,
    output reg  [1:0]           bj_slot,
    output reg                  bj_parity,
    output reg                  bj_drop,
    output reg                  cf_valid,
    output reg  [1:0]           cf_tag,
    output reg  [31:0]          cf_data,
    // CTX_CMD-Freigabe
    output reg                  c0_bind_ok,     // "binden" von Kontext 0 zulaessig
    input  wire                 c0_bound,       // Puls: ein "binden" wurde ausgefuehrt
    // Register, Ereignisse
    output reg                  ev_acq,         // Puls je Akquisition (CNT_SYNC)
    output reg                  ev_rach,        // Puls je gemeldetem Association Request (IRQ/CNT RACH)
    output reg                  ev_rach_drop,   // Puls: RA-Symbol verworfen (k*68 mit COMPAT, Fensterende)
    output reg  [31:0]          sync_cfo,       // SYNC_CFO: dtheta von Kontext 0
    output reg  [31:0]          sync_t,         // SYNC_T: Akzeptanzindex s
    output reg  [37:0]          sync_e,         // E des Detektionsfensters der letzten Akquisition
    output reg  [15:0]          rach_timing,    // s16, letzte Akquisition
    output reg                  err_win,        // Puls: Symbolfenster beim Laden nicht mehr im Ring
    output reg                  err_fifo,       // Puls: Symbol-FIFO voll, Eintrag verloren
    // Diagnose
    output wire [31:0]          cur_n,          // Fensterende des aktuellen Symbols
    output wire [31:0]          cur_base,       // Beginn des aktuellen BS-Symbols
    output wire [15:0]          cur_frame,
    output wire [2:0]           cur_sf,
    output wire [5:0]           cur_sym,
    output wire [3:0]           cur_ctx,
    output wire                 cur_rach,       // aktuelles Symbol ist das RA-Symbol
    output wire [31:0]          rach_end_n,     // Fensterende des vorgemerkten RA-Symbols
    output wire                 rach_pending,
    output wire [QAW:0]         fifo_level,
    output wire [4:0]           state
);
    // ------------------------------------------------------------------ Konstanten
    localparam [3:0] T_DATA = 4'd2, T_ULCTRL = 4'd8;
    localparam [3:0] J_UL = 4'd4, J_ULCTRL = 4'd5, J_RACH = 4'd6;
    localparam [1:0] TAG_CELL = 2'd0, TAG_CFO = 2'd1, TAG_END = 2'd2;
    localparam [1:0] C_DATA = 2'd2;
    localparam [31:0] SYMLEN = 32'd68;
    localparam [31:0] WIN_LAST = 32'd1087;         // 16 * 68 - 1: letzter Abtastwert von sym 63
    localparam [31:0] RT_OFF   = 32'd339;          // rach_timing = d - 339
    localparam [31:0] D_MAX    = 32'd1020;         // RA-Symbol endet im Fenster: d < 1020
    localparam [5:0]  RA_SYM   = 6'd53;            // Tabelleneintrag des Association Request

    localparam [4:0] B_IDLE  = 5'd0,
                     B_CHX   = 5'd1,    // S1-Fenster an hnap_chest
                     B_CHW   = 5'd2,    // Kanalschaetzung abwarten
                     B_INIT  = 5'd3,    // Kontext 0 anlegen
                     B_LOOK  = 5'd4,    // Tabelleneintrag anfordern
                     B_LOOK2 = 5'd5,    // Eintrag auswerten
                     B_WWIN  = 5'd6,    // Fensterende geschrieben?
                     B_NRD   = 5'd7,    // NCO-Zustand lesen
                     B_NRDW  = 5'd8,
                     B_LDJ   = 5'd9,    // Lader-Auftrag
                     B_LDD   = 5'd10,   // Lader fertig
                     B_NWR   = 5'd11,   // NCO-Zustand schreiben
                     B_FFT   = 5'd12,   // FFT-Ausgabe an den Entzerrer abwarten
                     B_EQJ   = 5'd13,   // Entzerrer-Auftrag
                     B_EQW   = 5'd14,   // Entzerrer fertig
                     B_END   = 5'd15,   // Endemarke
                     B_BJ    = 5'd16;   // Backend-Auftrag

    // ------------------------------------------------------------------ Symbol-FIFO
    localparam QD = 1 << QAW;
    reg  [56:0]    q_mem [0:QD-1];        // {base[31:0], frame[15:0], sf[2:0], sym[5:0]}
    reg  [QAW:0]   q_wp, q_rp;
    wire [QAW:0]   q_lvl   = q_wp - q_rp;
    wire           q_empty = (q_lvl == {(QAW+1){1'b0}});
    wire           q_full  = (q_lvl == QD[QAW:0]);
    wire [56:0]    q_head  = q_mem[q_rp[QAW-1:0]];
    wire [31:0]    h_base  = q_head[56:25];
    wire [15:0]    h_frame = q_head[24:9];
    wire [2:0]     h_sf    = q_head[8:6];
    wire [5:0]     h_sym   = q_head[5:0];
    wire           h_ra    = (h_sf == 3'd0) && (h_sym >= 6'd48);
    reg            q_pop;
    reg            q_clr;
    wire [31:0]    push_base = t_abs - {25'd0, rx_smp};

    always @(posedge clk) begin
        if (tb_stb && rx_sym_start && rx_en && !q_full && !q_clr)
            q_mem[q_wp[QAW-1:0]] <= {push_base, rx_frame, rx_sf, rx_sym};
    end
    always @(posedge clk) begin
        err_fifo <= 1'b0;
        if (rst || q_clr) begin
            q_wp <= {(QAW+1){1'b0}};
            q_rp <= {(QAW+1){1'b0}};
        end else begin
            if (tb_stb && rx_sym_start && rx_en) begin
                if (q_full)
                    err_fifo <= 1'b1;
                else
                    q_wp <= q_wp + 1'b1;
            end
            if (q_pop)
                q_rp <= q_rp + 1'b1;
        end
    end

    // ------------------------------------------------------------------ Zustand
    reg  [4:0]  st_r;
    reg  [31:0] n_r;            // Fensterende des aktuellen Symbols
    reg  [31:0] base_r;         // Beginn des aktuellen BS-Symbols (nref gebundener Kontexte)
    reg  [15:0] frame_r;
    reg  [2:0]  sf_r;
    reg  [5:0]  sym_r;
    reg  [11:0] ent_r;          // Tabelleneintrag des aktuellen Symbols
    reg  [3:0]  ctx_r;          // Kontext des aktuellen Symbols
    reg         rach_r;         // aktuelles Symbol ist das RA-Symbol
    reg         fwd_r;          // Zellen dieses Symbols gehoeren zum Kanal
    reg         cend_r;         // Kanal endet mit diesem Symbol
    reg  [3:0]  jtype_r;        // Auftragstyp des Kanals
    reg  [1:0]  jslot_r;
    reg         chan_on_r;      // laufender Kanal wird empfangen
    reg  [3:0]  chan_u_r;       // Nutzer des laufenden Kanals
    reg  [31:0] b48_r;          // Beginn von (sf 0, sym 48) des laufenden RA-Fensters
    reg  [15:0] wframe_r;       // Rahmen des RA-Fensters
    reg         acq_pend_r;     // Akquisition gemeldet, noch nicht verarbeitet
    reg  [31:0] s_r, cfo_r, coarse_r, theta_r;
    reg  [3:0]  exp_r;
    reg  [31:0] d_r;            // s - b48
    reg         rach_pend_r;    // RA-Symbol vorgemerkt
    reg  [31:0] rach_end_r;
    reg  [5:0]  xa_r;           // Leseadresse S1-Fenster
    reg         xa_on_r;
    reg         chd_r;          // Kanalschaetzung fertig
    reg  signed [6:0] rexp_r;
    reg  [3:0]  es_r;
    reg         fftd_r;         // FFT-Ausgabe des Symbolfensters abgeschlossen

    // geschrieben?  rb_t_wr - 1 - n >= 0 (s32) und rb_t_wr != 0
    /* verilator lint_off UNUSEDSIGNAL */                      // benutzt: Vorzeichen
    wire [31:0] dn_w   = rb_t_wr - 32'd1 - n_r;
    wire [31:0] dr_w   = rb_t_wr - 32'd1 - rach_end_r;
    /* verilator lint_on UNUSEDSIGNAL */
    wire        wr_n   = (rb_t_wr != 32'd0) && !dn_w[31];
    wire        wr_ra  = (rb_t_wr != 32'd0) && !dr_w[31];

    // d = 68 q + r fuer d < 2^11 (kombinatorisch, vier Subtraktionsstufen; d < 1088 im RA-Fenster)
    wire [10:0] dv0_w = d_r[10:0];
    wire        dq3_w = (dv0_w >= 11'd544);
    wire [10:0] dv1_w = dq3_w ? (dv0_w - 11'd544) : dv0_w;
    wire        dq2_w = (dv1_w >= 11'd272);
    wire [10:0] dv2_w = dq2_w ? (dv1_w - 11'd272) : dv1_w;
    wire        dq1_w = (dv2_w >= 11'd136);
    wire [10:0] dv3_w = dq1_w ? (dv2_w - 11'd136) : dv2_w;
    wire        dq0_w = (dv3_w >= 11'd68);
    wire [10:0] dr_rem = dq0_w ? (dv3_w - 11'd68) : dv3_w;          // offset - 1 (0..67)
    wire [3:0]  dq_w   = {dq3_w, dq2_w, dq1_w, dq0_w};               // BS-Symbol der Akquisition - 48
    wire        d_big  = (d_r[31:11] != 21'd0);
    wire        off68  = !d_big && (dr_rem == 11'd67);               // s ist letzter Abtastwert des Symbols
    wire [31:0] rt_w   = d_r - RT_OFF;                      // rach_timing (s32)
    wire        rt_pos = !rt_w[31] && (rt_w != 32'd0);       // rach_timing > 0
    wire        in_win = (d_r < D_MAX);
    wire        do_rach = in_win && !(compat_k68 && off68 && rt_pos);

    // ------------------------------------------------------------------ Zellenraster
    wire [1:0] cm_cls;
    /* verilator lint_off PINCONNECTEMPTY */
    hnap_cellmap #(.S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_cm (
        .ent(ent_r), .bin(eq_cell_bin), .cls(cm_cls), .sc_type(), .pilot_idx(), .ndata()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // ------------------------------------------------------------------ Eintrag / Zuweisung
    wire [3:0]  e_type  = st_ent[11:8];
    wire [1:0]  e_slot  = st_ent[7:6];
    wire        e_first = st_ent[3];
    wire [39:0] asg_w   = sf_r[0] ? lat_assign1 : lat_assign0;
    wire [3:0]  u_data  = asg_w[{2'b01, e_slot, 2'b00} +: 4];       // LO[16 + 4 slot +: 4]
    wire [3:0]  u_ctrl  = asg_w[{3'b100, e_slot[0], 2'b00} +: 4];   // HI[4 slot +: 4]
    wire        e_chan  = (e_type == T_DATA) || (e_type == T_ULCTRL);
    wire [3:0]  e_user  = (e_type == T_DATA) ? u_data : (e_type == T_ULCTRL) ? u_ctrl : 4'd0;
    wire        e_uok   = (e_user != 4'd0) && ctx_valid[e_user];
    wire        r_pilot = ent_r[5];
    wire        r_pnr   = ent_r[4];
    wire        r_first = ent_r[3];

    assign sy_x_rd_addr = xa_r;
    assign st_sf        = rach_r ? 3'd0 : sf_r;
    assign st_sym       = rach_r ? RA_SYM : sym_r;
    assign nco_rd_ctx   = ctx_r;
    assign nco_wr_ctx   = ctx_r;
    assign eq_job_ctx   = ctx_r;
    assign ut_user      = ctx_r;
    assign cur_n        = n_r;
    assign cur_base     = base_r;
    assign cur_frame    = frame_r;
    assign cur_sf       = sf_r;
    assign cur_sym      = sym_r;
    assign cur_ctx      = ctx_r;
    assign cur_rach     = rach_r;
    assign rach_end_n   = rach_end_r;
    assign rach_pending = rach_pend_r;
    assign fifo_level   = q_lvl;
    assign state        = st_r;

    // ------------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            st_r          <= B_IDLE;
            n_r           <= 32'd0;
            base_r        <= 32'd0;
            frame_r       <= 16'd0;
            sf_r          <= 3'd0;
            sym_r         <= 6'd0;
            ent_r         <= 12'd0;
            ctx_r         <= 4'd0;
            rach_r        <= 1'b0;
            fwd_r         <= 1'b0;
            cend_r        <= 1'b0;
            jtype_r       <= 4'd0;
            jslot_r       <= 2'd0;
            chan_on_r     <= 1'b0;
            chan_u_r      <= 4'd0;
            b48_r         <= 32'd0;
            wframe_r      <= 16'd0;
            acq_pend_r    <= 1'b0;
            s_r           <= 32'd0;
            cfo_r         <= 32'd0;
            coarse_r      <= 32'd0;
            theta_r       <= 32'd0;
            exp_r         <= 4'd0;
            d_r           <= 32'd0;
            rach_pend_r   <= 1'b0;
            rach_end_r    <= 32'd0;
            xa_r          <= 6'd0;
            xa_on_r       <= 1'b0;
            chd_r         <= 1'b0;
            rexp_r        <= 7'sd0;
            es_r          <= 4'd0;
            fftd_r        <= 1'b0;
            q_pop         <= 1'b0;
            q_clr         <= 1'b0;
            sy_start      <= 1'b0;
            sy_start_n    <= 32'd0;
            sy_lim_en     <= 1'b0;
            sy_lim_n      <= 32'd0;
            sy_stop       <= 1'b0;
            ch_x_valid    <= 1'b0;
            ch_x_idx      <= 6'd0;
            ch_start      <= 1'b0;
            ch_start_e    <= 4'd0;
            init_valid    <= 1'b0;
            init_rexp     <= 7'sd0;
            init_theta    <= 32'd0;
            init_dtheta   <= 32'd0;
            init_nref     <= 32'd0;
            nco_rd_valid  <= 1'b0;
            nco_wr_valid  <= 1'b0;
            nco_wr_theta  <= 32'd0;
            nco_wr_nref   <= 32'd0;
            ld_job_valid  <= 1'b0;
            ld_job_end    <= 32'd0;
            ld_job_nref   <= 32'd0;
            ld_job_theta  <= 32'd0;
            ld_job_dtheta <= 32'd0;
            eq_job_valid  <= 1'b0;
            eq_job_pilot  <= 1'b0;
            eq_job_es     <= 4'd0;
            eq_job_soft_rst <= 1'b0;
            eq_job_pn_rst <= 1'b0;
            eq_job_tag    <= {JTAGW{1'b0}};
            st_req        <= 1'b0;
            bj_valid      <= 1'b0;
            bj_type       <= 4'd0;
            bj_mcs        <= 3'd0;
            bj_userid     <= 4'd0;
            bj_frame      <= 16'd0;
            bj_sf         <= 3'd0;
            bj_slot       <= 2'd0;
            bj_parity     <= 1'b0;
            bj_drop       <= 1'b0;
            cf_valid      <= 1'b0;
            cf_tag        <= 2'd0;
            cf_data       <= 32'd0;
            c0_bind_ok    <= 1'b0;
            ev_acq        <= 1'b0;
            ev_rach       <= 1'b0;
            ev_rach_drop  <= 1'b0;
            sync_cfo      <= 32'd0;
            sync_t        <= 32'd0;
            sync_e        <= 38'd0;
            rach_timing   <= 16'd0;
            err_win       <= 1'b0;
        end else begin
            // Pulse
            q_pop        <= 1'b0;
            q_clr        <= 1'b0;
            sy_start     <= 1'b0;
            sy_stop      <= 1'b0;
            ch_start     <= 1'b0;
            st_req       <= 1'b0;
            cf_valid     <= 1'b0;
            ev_acq       <= 1'b0;
            ev_rach      <= 1'b0;
            ev_rach_drop <= 1'b0;
            err_win      <= 1'b0;

            // ein ausgefuehrtes "binden" verbraucht die Freigabe
            if (c0_bound)
                c0_bind_ok <= 1'b0;

            // Akquisition der RA-Suche (jederzeit; hnap_sync haelt das S1-Fenster bis zum naechsten start)
            if (sy_acq) begin
                acq_pend_r <= 1'b1;
                s_r        <= sy_acq_n;
                cfo_r      <= sy_cfo;
                coarse_r   <= sy_cfo_coarse;
                theta_r    <= sy_acq_theta;
                exp_r      <= sy_acq_exp;
                d_r        <= sy_acq_n - b48_r;
                sync_t     <= sy_acq_n;
                sync_e     <= sy_rssi_e;
                sync_cfo   <= sy_cfo;
                c0_bind_ok <= 1'b0;
                ev_acq     <= 1'b1;
            end

            // S1-Fenster an hnap_chest: Adresse a im Takt t, Daten X[a] im Takt t + 1
            ch_x_valid <= xa_on_r;
            ch_x_idx   <= xa_r;
            if (xa_on_r) begin
                if (xa_r == 6'd63) begin
                    xa_on_r    <= 1'b0;
                    ch_start   <= 1'b1;             // faellt mit dem letzten x_valid zusammen
                    ch_start_e <= exp_r;
                end else
                    xa_r <= xa_r + 6'd1;
            end

            if (ch_done) begin
                chd_r  <= 1'b1;
                rexp_r <= ch_rexp;
            end

            // Zellen des Entzerrers -> Zellen-FIFO (nur Kanal-Symbole, cls = DATA)
            if (eq_cell_valid && fwd_r && (cm_cls == C_DATA)) begin
                cf_valid <= 1'b1;
                cf_tag   <= TAG_CELL;
                cf_data  <= {eq_cell_i, eq_cell_q};
            end

            // FFT des Symbolfensters fertig (Lader-Auftrag bis Entzerrer-Auftrag)
            if (ld_fft_done)
                fftd_r <= 1'b1;

            case (st_r)
            // ---------------------------------------------------------------- Ruhe
            B_IDLE: begin
                fwd_r  <= 1'b0;
                cend_r <= 1'b0;
                rach_r <= 1'b0;
                if (!rx_en) begin
                    // abgeschaltet: Suche beenden, FIFO leeren, nichts vorgemerkt
                    if (sy_active)
                        sy_stop <= 1'b1;
                    q_clr       <= 1'b1;
                    acq_pend_r  <= 1'b0;
                    rach_pend_r <= 1'b0;
                    chan_on_r   <= 1'b0;
                end else if (acq_pend_r && !sy_acq) begin
                    acq_pend_r <= 1'b0;
                    chd_r      <= 1'b0;
                    xa_r       <= 6'd0;
                    xa_on_r    <= 1'b1;
                    st_r       <= B_CHX;
                end else if (rach_pend_r && wr_ra) begin
                    // RA-Symbol (Kontext 0), Eintrag (sf 0, sym 53)
                    rach_pend_r <= 1'b0;
                    rach_r      <= 1'b1;
                    ctx_r       <= 4'd0;
                    n_r         <= rach_end_r;
                    base_r      <= rach_end_r - 32'd67;
                    frame_r     <= wframe_r;
                    sf_r        <= 3'd0;
                    sym_r       <= 6'd49 + {2'd0, dq_w};      // RA-Symbol endet im Folgesymbol
                    st_r        <= B_LOOK;                   // st_sf/st_sym erst mit rach_r = 1
                end else if (!q_empty && !q_pop) begin
                    if (h_ra) begin
                        // RA-Fenster: kein Nutzerempfang; bei sym 48 Suche neu starten
                        q_pop     <= 1'b1;
                        chan_on_r <= 1'b0;
                        if (h_sym == 6'd48) begin
                            sy_start    <= 1'b1;
                            sy_start_n  <= h_base + 32'd63;
                            sy_lim_en   <= 1'b1;
                            sy_lim_n    <= h_base + WIN_LAST;
                            b48_r       <= h_base;
                            wframe_r    <= h_frame;
                            rach_pend_r <= 1'b0;
                        end
                    end else if (!sy_active && !acq_pend_r && !rach_pend_r && !sy_acq) begin
                        q_pop   <= 1'b1;
                        base_r  <= h_base;
                        n_r     <= h_base + 32'd67;
                        frame_r <= h_frame;
                        sf_r    <= h_sf;
                        sym_r   <= h_sym;
                        st_r    <= B_LOOK;
                    end
                end
            end
            // ---------------------------------------------------------------- Akquisition
            B_CHX: begin
                if (!xa_on_r && !ch_start)          // Startpuls ist raus
                    st_r <= B_CHW;
            end
            B_CHW: begin
                if (chd_r) begin
                    init_valid  <= 1'b1;
                    init_rexp   <= rexp_r;
                    init_theta  <= (compat_extra && !off68) ? (theta_r + coarse_r) : theta_r;
                    init_dtheta <= cfo_r;
                    init_nref   <= s_r + 32'd1;
                    rach_timing <= rt_w[15:0];
                    st_r        <= B_INIT;
                end
            end
            B_INIT: begin
                if (init_valid && init_ready) begin
                    init_valid <= 1'b0;
                    if (do_rach) begin
                        rach_pend_r <= 1'b1;
                        rach_end_r  <= s_r + SYMLEN;
                    end else
                        ev_rach_drop <= 1'b1;
                    st_r <= B_IDLE;
                end
            end
            // ---------------------------------------------------------------- Symbol
            B_LOOK: begin
                st_req <= 1'b1;
                st_r   <= B_LOOK2;
            end
            B_LOOK2: begin
                if (st_valid) begin
                    ent_r <= st_ent;
                    if (rach_r) begin
                        fwd_r   <= 1'b1;
                        cend_r  <= 1'b1;
                        jtype_r <= J_RACH;
                        jslot_r <= 2'd0;
                        st_r    <= B_WWIN;
                    end else if (e_chan && (e_first ? e_uok : chan_on_r)) begin
                        if (e_first) begin
                            chan_on_r <= 1'b1;
                            chan_u_r  <= e_user;
                            ctx_r     <= e_user;
                        end else
                            ctx_r     <= chan_u_r;
                        fwd_r   <= 1'b1;
                        cend_r  <= st_ent[2];
                        jtype_r <= (e_type == T_DATA) ? J_UL : J_ULCTRL;
                        jslot_r <= e_slot;
                        st_r    <= B_WWIN;
                    end else begin
                        if (!e_chan || e_first || st_ent[2])
                            chan_on_r <= 1'b0;
                        st_r <= B_IDLE;
                    end
                end
            end
            B_WWIN: begin
                if (wr_n) begin
                    nco_rd_valid <= 1'b1;
                    st_r         <= B_NRD;
                end
            end
            B_NRD: begin
                if (nco_rd_valid && nco_rd_ready) begin
                    nco_rd_valid <= 1'b0;
                    st_r         <= B_NRDW;
                end
            end
            B_NRDW: begin
                if (nco_rd_done) begin
                    ld_job_valid  <= 1'b1;
                    ld_job_end    <= n_r;
                    ld_job_nref   <= rach_r ? nco_nref : base_r;    // gebunden: Beginn des BS-Symbols
                    ld_job_theta  <= nco_theta;
                    ld_job_dtheta <= nco_dtheta;
                    st_r          <= B_LDJ;
                end
            end
            B_LDJ: begin
                if (ld_job_valid && ld_job_ready) begin
                    ld_job_valid <= 1'b0;
                    fftd_r       <= 1'b0;
                    st_r         <= B_LDD;
                end
            end
            B_LDD: begin
                if (ld_done) begin
                    es_r <= ld_res_exp;
                    if (!ld_res_ok)
                        err_win <= 1'b1;
                    nco_wr_valid <= 1'b1;
                    nco_wr_theta <= ld_res_theta_next;
                    nco_wr_nref  <= n_r + 32'd1;
                    st_r         <= B_NWR;
                end
            end
            B_NWR: begin
                if (nco_wr_valid && nco_wr_ready) begin
                    nco_wr_valid <= 1'b0;
                    st_r         <= B_FFT;
                end
            end
            B_FFT: begin
                if (fftd_r || ld_fft_done) begin
                    eq_job_valid    <= 1'b1;
                    eq_job_pilot    <= r_pilot;
                    eq_job_es       <= es_r;
                    eq_job_soft_rst <= !rach_r && r_first;
                    eq_job_pn_rst   <= !rach_r && r_pnr;
                    eq_job_tag      <= {ctx_r, sf_r, sym_r, 3'd0};
                    st_r            <= B_EQJ;
                end
            end
            B_EQJ: begin
                if (eq_job_valid && eq_job_ready) begin
                    eq_job_valid <= 1'b0;
                    st_r         <= B_EQW;
                end
            end
            B_EQW: begin
                if (eq_done) begin
                    if (ctx_r == 4'd0)
                        sync_cfo <= eq_res_dtheta;
                    if (cend_r) begin
                        cf_valid <= 1'b1;
                        cf_tag   <= TAG_CFO;
                        cf_data  <= eq_res_dtheta;
                        st_r     <= B_END;
                    end else
                        st_r <= B_IDLE;
                end
            end
            B_END: begin
                fwd_r     <= 1'b0;
                cf_valid  <= 1'b1;
                cf_tag    <= TAG_END;
                cf_data   <= rach_r ? {rach_timing, sync_e[37:22]} : 32'd0;
                chan_on_r <= 1'b0;
                // Auftrag: UL-MCS und Gueltigkeit aus USERTAB zum Slotende (phy_bs.c:316-323)
                bj_type   <= jtype_r;
                bj_mcs    <= (jtype_r == J_UL) ? ut_mcs : 3'd0;
                bj_userid <= rach_r ? 4'd0 : ctx_r;
                bj_frame  <= frame_r;
                bj_sf     <= sf_r;
                bj_slot   <= jslot_r;
                bj_parity <= sf_r[0];
                bj_drop   <= (jtype_r == J_UL) && !ut_valid;
                bj_valid  <= 1'b1;
                st_r      <= B_BJ;
            end
            B_BJ: begin
                if (bj_valid && bj_ready) begin
                    bj_valid <= 1'b0;
                    if (rach_r) begin
                        ev_rach    <= 1'b1;
                        c0_bind_ok <= !rach_timing[15];
                    end
                    st_r <= B_IDLE;
                end
            end
            default: st_r <= B_IDLE;
            endcase
        end
    end
endmodule

`default_nettype wire
