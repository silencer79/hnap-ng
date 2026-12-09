// hnap_tx_ctl.v - Ablaufsteuerung der Sendekette (AP-22, ARCH §5.2.1, §5.2.2, §6.4, §6.8 N1/N9/N11, §8.4)
//
// Bedient drei Zeitlinien von hnap_timebase (alle Ereignisse gelten mit tb_stb):
//   lt  Latch-Vorschau (LATCH_LEAD Symbole + V vor tx): Latch-Punkte an hnap_axil_regs, Sendeentscheidung je
//       Kanal, Coder-Auftrag je Kanal (hnap_tx_coder).
//   pt  PTT-Vorschau (68 + V vor tx): Antwort la_stb/la_on/la_ulctrl an hnap_ptt (vor dem naechsten tb_stb).
//   tx  Sendezeitbasis: auf tx_sym_start von Symbol p der Symbol-Auftrag fuer Symbol p + 1 an hnap_ofdm_tx
//       und, einen Takt nach dessen Annahme, der Mapper-Auftrag (hnap_mapper, sym_done = cell_end).
// Jedes Ereignis schlaegt den Eintrag seines Symbols in der Sende-Symboltabelle nach (ein Port, nacheinander
// lt, pt, tx; ARCH §6.8 N9). Ein Kanal beginnt an einem Eintrag mit first_of_slot und endet an einem mit
// last_of_slot (Kanal-Typen DATA, DLCTRL, SYNCINFO, ULCTRL, RA_REQ); der RA-Burst beginnt am Eintrag S0A.
//
// BS (role_tx = 0): ein Latch-Punkt je Subframe N bei lt_sym == 0 (ARCH §8.4): lat_par = N % 2,
//   lat_mask = 0x1F, lat_last = 1, lat_need = tx_enable; en[p] = tx_enable gilt fuer den ganzen Subframe und
//   wird mit dem Auftrag fuer Symbol 63 verbraucht (ohne Latch-Punkt wird der Subframe nicht gesendet).
//   Gesendet wird dann jedes Symbol (Piloten auch in leeren Slots; DLCTRL aus lat_assign<p>, ohne COMMIT also
//   mit Null-Zuweisungen; Sync-Block in Subframe 0 mit BS_SYNCINFO), Datenslot s mit Zellen nur bei gueltigem
//   Deskriptor in lat_desc<p>.
// UE (role_tx = 1): ein Latch-Punkt je Datenslot (Maske 1 << s) bzw. ULCTRL-Symbol (Maske 0x20, lat_ucslot) am
//   lt-Zeitpunkt seines ersten Symbols mit lat_need = zugewiesen; bei lt_sym == 63 einer mit lat_last = 1.
//   Zugewiesen: das zuletzt dekodierte DLCTRL dieser Paritaet (ue_dlctrl_stb, ue_dlctrl[24] = Paritaet) gehoert
//   zu diesem Subframe (ue_dlctrl[26:24] == sf), crc_ok ([16]) und weist den Slot ([11:8]) bzw. den ULCTRL
//   ([13:12]) zu; es verfaellt mit dem lat_last seiner Paritaet. Gesendet wird ein Kanal nur, wenn zugewiesen
//   UND Deskriptor gueltig (lat_desc<p>; lat_ulctrl valid/slot/parity) UND tx_enable UND die Sendezeitbasis
//   freigegeben ist (ue_go: epoch_valid = 1 und tx_pend = 0 galten erstmals, ARCH §6.8 N11; ausgewertet je tb_stb,
//   wenn die Epoche schon beim vorigen tb_stb galt - tx_pend folgt der Epoche erst nach <= 33 Takten). Der Latch loescht
//   den Deskriptor immer (ein Slot wird nie zweimal gesendet, ARCH §11 Nr. 18).
//   RA-Burst (S0A, S0B, S1, RA_REQ): nur bei UE_RACH.send_ra (ue_rach[16]), entschieden am lt-Zeitpunkt des
//   S0A-Symbols; ue_ra_done pulst mit der Annahme des RACH-Auftrags durch den Coder (loescht send_ra).
//
// Coder-Auftraege (docs/abweichungen/ap20.md §1, §2): je zu sendendem Kanal einer, in der Reihenfolge der
//   lt-Ereignisse (FIFO, 4 Plaetze). Bereiche des Bitspeichers: Bank 0/1 (Datenslot s -> Bank s[0]), DLCTRL,
//   Sync-Info, ULCTRL 0, ULCTRL 1, RACH. Ein Auftrag startet erst, wenn sein Bereich frei ist, d. h. das letzte
//   Symbol des vorigen Kanals dieses Bereichs abgebildet ist (Bankregel). src_assign = lat_assign<par>,
//   src_ulctrl = beim Latch kopiertes lat_ulctrl[23:0].
//   Ist ein Kanal beim Auftrag seines ersten Symbols nicht codiert (Budgetfehler, err_vec[2]), wird er ohne
//   Zellen gesendet und sein Coder-Auftrag verworfen (aus der FIFO entfernt bzw. Ergebnis verworfen).
// Symbol-Auftrag (hnap_ofdm_tx, docs/abweichungen/ap21.md A1/A2): job_ent = Tabelleneintrag, job_send,
//   job_cells. War die Sendung seit dem letzten gesendeten Symbol abgeschaltet (BS: en[p] = 0; UE:
//   tx_enable = 0 oder ue_go = 0), setzt der naechste gesendete Auftrag zusaetzlich Bit 4 (pn_reset): die
//   Pilot-PN beginnt wie bei der Referenz nach dem Start frisch. Ein bis zum naechsten tx_sym_start nicht
//   angenommener Auftrag wird zurueckgezogen (err_vec[1]); er wuerde sonst ein Symbol zu spaet gesendet.
// Mapper-Auftrag: sym_ent, sym_en = 1, sym_first = first_of_slot, sym_kind, sym_mcs (lat_desc<p>[8s+6:8s+4]),
//   sym_slot; nur wenn der Kanal codiert ist.
//
// tx_quiet (an hnap_timebase): UE, kein Kanal zum Senden entschieden, kein Coder-Auftrag offen, kein
//   Bitspeicher-Bereich belegt, kein gesendeter Symbol-Auftrag offen, kein COMMIT anstehend.
// tx_flush (tx_jump_big | tb_restart der Zeitbasis): verwirft alle Kanalzustaende.
//
// Fehler (err_vec, Ein-Takt-Pulse; err_budget = ODER, an ERR_STATUS.budget):
//   0 hnap_ofdm_tx.err_underrun   1 Symbol-Auftrag nicht rechtzeitig angenommen   2 Kanal mit Zellen nicht
//   rechtzeitig codiert   3 Coder-FIFO voll   4 Coder err   5 Mapper sym_ovr   6 hnap_ofdm_tx.err_cell
//   7 hnap_ofdm_tx.err_fft_ovf
`timescale 1ns/1ps
`default_nettype none

module hnap_tx_ctl (
    input  wire        clk,
    input  wire        rst,                // synchron, aktiv 1
    // ---- Konfiguration ----------------------------------------------------------------------------------
    input  wire        role_tx,            // ROLE[0]: 0 = BS, 1 = UE
    input  wire        tx_enable,          // CTRL[2]
    input  wire [1:0]  commit_pending,     // hnap_axil_regs (nur fuer tx_quiet)
    // ---- Zeitbasis (gueltig mit tb_stb) ---------------------------------------------------------------
    input  wire        tb_stb,
    input  wire        tx_sym_start,
    input  wire [15:0] tx_frame,
    input  wire [2:0]  tx_sf,
    input  wire [5:0]  tx_sym,
    input  wire        pt_sym_start,
    input  wire [2:0]  pt_sf,
    input  wire [5:0]  pt_sym,
    input  wire        lt_sym_start,
    input  wire [2:0]  lt_sf,
    input  wire [5:0]  lt_sym,
    input  wire        tx_flush,
    input  wire        epoch_valid,
    input  wire        tx_pend,
    output wire        tx_quiet,
    // ---- PTT-Vorschau (hnap_ptt) ------------------------------------------------------------------------
    output reg         la_stb,
    output reg         la_on,
    output reg         la_ulctrl,
    // ---- Symboltabelle, Port tx (hnap_symtab mit role_ue = role_tx) -------------------------------------
    output reg         st_req,
    output reg  [2:0]  st_sf,
    output reg  [5:0]  st_sym,
    input  wire        st_valid,
    input  wire [11:0] st_ent,
    // ---- Latch-Punkte (hnap_axil_regs) ------------------------------------------------------------------
    output reg         lat_stb,
    output reg         lat_par,
    output reg  [5:0]  lat_mask,
    output reg         lat_ucslot,
    output reg         lat_last,
    output reg         lat_need,
    input  wire [31:0] lat_desc0,
    input  wire [31:0] lat_desc1,
    input  wire [39:0] lat_assign0,
    input  wire [39:0] lat_assign1,
    input  wire [26:0] lat_ulctrl,
    input  wire        send_ra,            // UE_RACH[16]
    output reg         ue_ra_done,
    input  wire        ue_dlctrl_stb,
    input  wire [31:0] ue_dlctrl,
    // ---- Coder-Auftrag (hnap_tx_coder) ------------------------------------------------------------------
    output wire        cj_valid,
    input  wire        cj_ready,
    output wire [2:0]  cj_kind,
    output wire [2:0]  cj_mcs,
    output wire        cj_par,
    output wire [1:0]  cj_slot,
    output wire [39:0] cj_assign,
    output wire [23:0] cj_ulctrl,
    input  wire        c_done,
    input  wire        c_err,
    // ---- Mapper-Auftrag (hnap_mapper) -------------------------------------------------------------------
    output reg         mj_start,
    output reg  [11:0] mj_ent,
    output reg  [2:0]  mj_kind,
    output reg  [2:0]  mj_mcs,
    output reg  [1:0]  mj_slot,
    output reg         mj_first,
    input  wire        m_busy,
    input  wire        m_done,
    input  wire        m_ovr,
    // ---- Symbol-Auftrag (hnap_ofdm_tx) ------------------------------------------------------------------
    output wire        oj_valid,
    input  wire        oj_ready,
    output reg  [11:0] oj_ent,
    output reg         oj_send,
    output reg         oj_cells,
    input  wire        o_underrun,
    input  wire        o_err_cell,
    input  wire        o_fft_ovf,
    // ---- Status -----------------------------------------------------------------------------------------
    output reg         err_budget,
    output reg  [7:0]  err_vec,
    output reg         ord_stb,            // Puls: Symbol-Auftrag angenommen (Beobachtung)
    output reg  [15:0] ord_frame,          // Zielsymbol des zuletzt berechneten Auftrags
    output reg  [2:0]  ord_sf,
    output reg  [5:0]  ord_sym,
    output wire [2:0]  cq_level            // Fuellstand der Coder-FIFO (Beobachtung)
);
    // ------------------------------------------------------------------ Konstanten
    localparam [3:0] T_LEER = 4'd0, T_DATA = 4'd2, T_DLCTRL = 4'd3, T_S0A = 4'd4, T_S0B = 4'd5, T_S1 = 4'd6,
                     T_SYNCINFO = 4'd7, T_ULCTRL = 4'd8, T_RA_REQ = 4'd9;
    localparam [2:0] K_DLSLOT = 3'd0, K_DLCTRL = 3'd1, K_SYNCINFO = 3'd2, K_ULSLOT = 3'd3,
                     K_ULCTRL = 3'd4, K_RACH = 3'd5;
    localparam [2:0] A_DLCTRL = 3'd2, A_SYNC = 3'd3, A_ULC0 = 3'd4, A_RACH = 3'd6;
    localparam [1:0] AS_FREE = 2'd0, AS_CODING = 2'd1, AS_CODED = 2'd2;
    localparam [2:0] S_IDLE = 3'd0, S_LT_W = 3'd1, S_LT_B = 3'd2, S_LT_C = 3'd3, S_PT_W = 3'd4,
                     S_TX_W = 3'd5;

    // ------------------------------------------------------------------ Hilfsfunktionen
    // Bereich des Bitspeichers je Kanal (Bank 0/1, DLCTRL, Sync-Info, ULCTRL 0/1, RACH)
    function [2:0] area_of;
        input [2:0] kind;
        input       slot0;
        begin
            case (kind)
                K_DLSLOT, K_ULSLOT: area_of = {2'b00, slot0};
                K_DLCTRL:           area_of = A_DLCTRL;
                K_SYNCINFO:         area_of = A_SYNC;
                K_ULCTRL:           area_of = A_ULC0 + {2'b00, slot0};
                default:            area_of = A_RACH;
            endcase
        end
    endfunction

    // Kennung eines Kanals in seinem Bereich: {Paritaet, Slot}
    function [2:0] tag_of;
        input [2:0] kind;
        input       par;
        input [1:0] slot;
        begin
            case (kind)
                K_DLSLOT, K_ULSLOT: tag_of = {par, slot};
                K_ULCTRL:           tag_of = {par, 1'b0, slot[0]};
                default:            tag_of = {par, 2'b00};
            endcase
        end
    endfunction

    // Deskriptor-Byte {valid, mcs[2:0], 4'b0} des Slots
    function [7:0] desc_of;
        input [31:0] d0;
        input [31:0] d1;
        input        par;
        input [1:0]  slot;
        reg   [31:0] d;
        begin
            d = par ? d1 : d0;
            desc_of = d[8 * slot +: 8];
        end
    endfunction

    // Kanal-Art eines Tabelleneintrags
    function [2:0] kind_of;
        input [3:0] typ;
        input       ue;
        begin
            case (typ)
                T_DATA:     kind_of = ue ? K_ULSLOT : K_DLSLOT;
                T_DLCTRL:   kind_of = K_DLCTRL;
                T_SYNCINFO: kind_of = K_SYNCINFO;
                T_ULCTRL:   kind_of = K_ULCTRL;
                default:    kind_of = K_RACH;
            endcase
        end
    endfunction

    // ------------------------------------------------------------------ Zustaende
    // je Paritaet p bzw. Bereich a als Vektor: [p], [{p, slot}], [2a +: 2], [3a +: 3]
    reg  [1:0]  en_r;                     // BS: Subframe der Paritaet wird gesendet
    reg  [7:0]  sd_data_r;                // Datenslot wird mit Zellen gesendet
    reg  [3:0]  sd_ulc_r;                 // ULCTRL wird gesendet (UE)
    reg  [1:0]  sd_ra_r;                  // RA-Burst wird gesendet (UE)
    reg  [1:0]  asg_v_r;                  // UE: DLCTRL der Paritaet gespeichert
    reg  [5:0]  asg_sf_r;
    reg  [7:0]  asg_ul_r;
    reg  [3:0]  asg_uc_r;
    reg  [13:0] ast_r;                    // Bereichszustand
    reg  [20:0] atag_r;                   // Kanal im Bereich
    reg        ue_go_r;
    reg        ev_seen_r;              // epoch_valid beim vorigen tb_stb
    reg        pn_fresh_r;

    // Ereignisse
    reg        ev_lt_r, ev_pt_r, ev_tx_r;
    reg  [2:0] ev_lt_sf_r, ev_pt_sf_r;
    reg  [5:0] ev_lt_sym_r, ev_pt_sym_r;
    reg [15:0] ev_q_frame_r;
    reg  [2:0] ev_q_sf_r;
    reg  [5:0] ev_q_sym_r;

    // Nachschlage-Ablauf
    reg  [2:0] ph_r;
    reg  [2:0] cur_sf_r;
    reg  [5:0] cur_sym_r;
    reg [11:0] cur_ent_r;
    reg        cur_asg_r;              // UE: Kanal zugewiesen (beim Latch bestimmt)
    reg        lt_wait_r;

    // Symbol-Auftrag (Halteregister) und Mapper
    reg        ord_v_r;
    reg        ord_cells_r;
    reg        ord_last_r;             // letztes Symbol eines Kanals, dessen Bereich frei wird
    reg  [2:0] ord_area_r;
    reg        map_last_r;
    reg  [2:0] map_area_r;

    // Coder-FIFO: Eintrag {kind[2:0], mcs[2:0], par, slot[1:0], ulctrl[23:0]}
    reg [32:0] cq_mem [0:3];
    reg  [3:0] cq_val_r;               // Eintrag nicht verworfen
    reg  [1:0] cq_rd_r, cq_wr_r;
    reg  [2:0] cq_n_r;
    reg        c_run_r;
    reg  [2:0] c_area_r;
    reg        c_stale_r;              // Ergebnis des laufenden Auftrags verwerfen

    // ------------------------------------------------------------------ naechstes Symbol nach tx
    wire        tx_wrap_sym = (tx_sym == 6'd63);
    wire [5:0]  q_sym_n     = tx_sym + 6'd1;
    wire [2:0]  q_sf_n      = tx_wrap_sym ? tx_sf + 3'd1 : tx_sf;
    wire [15:0] q_frame_n   = (tx_wrap_sym && tx_sf == 3'd7) ? tx_frame + 16'd1 : tx_frame;
    wire        sym_go      = tb_stb & tx_sym_start;

    // ------------------------------------------------------------------ Nachschlage-Ergebnis (st_ent)
    wire [3:0] e_type  = st_ent[11:8];
    wire [1:0] e_slot  = st_ent[7:6];
    wire       e_first = st_ent[3];
    wire       e_last  = st_ent[2];
    wire       e_par   = cur_sf_r[0];

    wire       asg_hit = asg_v_r[e_par] && (asg_sf_r[3 * e_par +: 3] == cur_sf_r);
    wire       asg_dat = asg_hit && asg_ul_r[{e_par, e_slot}];
    wire       asg_ulc = asg_hit && asg_uc_r[{e_par, e_slot[0]}];

    wire       e_is_ra   = (e_type == T_S0A) || (e_type == T_S0B) || (e_type == T_S1) || (e_type == T_RA_REQ);
    wire       e_chan    = (e_type == T_DATA) || (e_type == T_DLCTRL) || (e_type == T_SYNCINFO) ||
                           (e_type == T_ULCTRL) || (e_type == T_RA_REQ);
    wire       e_has     = (e_type == T_DATA)   ? sd_data_r[{e_par, e_slot}] :
                           (e_type == T_ULCTRL) ? sd_ulc_r[{e_par, e_slot[0]}] :
                           (e_type == T_RA_REQ) ? sd_ra_r[e_par] : e_chan;
    wire       e_sent_ue = ((e_type == T_DATA) || (e_type == T_ULCTRL) || (e_type == T_RA_REQ)) ? e_has :
                           (e_is_ra && sd_ra_r[e_par]);
    wire       e_send    = role_tx ? e_sent_ue : en_r[e_par];
    wire       e_dis     = role_tx ? !(tx_enable && ue_go_r) : !en_r[e_par];
    wire       e_txtype  = (e_type != T_LEER) && (e_type <= T_RA_REQ);
    wire [2:0] e_kind    = kind_of(e_type, role_tx);
    wire       e_cells   = e_send && e_chan && e_has;        // Symbol eines Kanals mit Zellen
    wire [2:0] e_area    = area_of(e_kind, e_slot[0]);
    wire [2:0] e_tag     = tag_of(e_kind, e_par, e_slot);
    wire       e_owned   = (atag_r[3 * e_area +: 3] == e_tag);
    wire       e_coded   = (ast_r[2 * e_area +: 2] == AS_CODED) && e_owned;
    wire [7:0] e_desc    = desc_of(lat_desc0, lat_desc1, e_par, e_slot);
    wire [2:0] e_mcs     = e_desc[6:4];

    // tx-Auftrag: Kanalbeginn ohne codierten Kanal -> Kanal aufgeben (FIFO-Eintraege, laufender Auftrag)
    wire       tx_eval   = (ph_r == S_TX_W) && st_valid;
    wire       tx_late   = tx_eval && e_cells && !e_coded;
    wire       tx_kill   = tx_late && e_first;

    // ------------------------------------------------------------------ Entscheidung nach dem Latch (cur_ent)
    wire [3:0] c_type  = cur_ent_r[11:8];
    wire [1:0] c_slot  = cur_ent_r[7:6];
    wire       c_first = cur_ent_r[3];
    wire       c_par   = cur_sf_r[0];
    wire [7:0] c_desc  = desc_of(lat_desc0, lat_desc1, c_par, c_slot);
    wire       c_dval  = c_desc[7];
    wire [2:0] c_mcs   = c_desc[6:4];
    wire       c_dok   = c_dval && (c_mcs != 3'd7);
    wire       c_ue_ok = ue_go_r && tx_enable;
    wire       c_ulcok = lat_ulctrl[24] && (lat_ulctrl[25] == c_slot[0]) && (lat_ulctrl[26] == c_par);
    wire       lt_dec  = (ph_r == S_LT_C);

    reg        cq_push;
    reg [32:0] cq_din;
    always @* begin
        cq_push = 1'b0;
        cq_din  = 33'd0;
        if (lt_dec && c_first) begin
            if (!role_tx) begin
                case (c_type)
                    T_DLCTRL: begin
                        cq_push = en_r[c_par];
                        cq_din  = {K_DLCTRL, 3'd0, c_par, 2'd0, 24'd0};
                    end
                    T_DATA: begin
                        cq_push = en_r[c_par] && c_dok;
                        cq_din  = {K_DLSLOT, c_mcs, c_par, c_slot, 24'd0};
                    end
                    T_SYNCINFO: begin
                        cq_push = en_r[c_par];
                        cq_din  = {K_SYNCINFO, 3'd0, c_par, 2'd0, 24'd0};
                    end
                    default: ;
                endcase
            end else begin
                case (c_type)
                    T_DATA: begin
                        cq_push = c_ue_ok && cur_asg_r && c_dok;
                        cq_din  = {K_ULSLOT, c_mcs, c_par, c_slot, 24'd0};
                    end
                    T_ULCTRL: begin
                        cq_push = c_ue_ok && cur_asg_r && c_ulcok;
                        cq_din  = {K_ULCTRL, 3'd0, c_par, 1'b0, c_slot[0], lat_ulctrl[23:0]};
                    end
                    default: ;
                endcase
            end
        end
        if (lt_dec && role_tx && c_type == T_S0A) begin
            cq_push = c_ue_ok && send_ra;
            cq_din  = {K_RACH, 3'd0, c_par, 2'd0, 24'd0};
        end
    end

    // ------------------------------------------------------------------ Coder
    wire [32:0] cq_head   = cq_mem[cq_rd_r];
    wire        cq_h_val  = cq_val_r[cq_rd_r];
    wire [2:0]  cq_h_kind = cq_head[32:30];
    wire        cq_h_par  = cq_head[26];
    wire [1:0]  cq_h_slot = cq_head[25:24];
    wire [2:0]  cq_h_area = area_of(cq_h_kind, cq_h_slot[0]);
    wire [2:0]  cq_h_tag  = tag_of(cq_h_kind, cq_h_par, cq_h_slot);
    wire        cq_any    = (cq_n_r != 3'd0);
    wire        cq_drop   = cq_any && !cq_h_val;                 // verworfenen Eintrag ueberspringen

    assign cj_valid  = cq_any && cq_h_val && !c_run_r && (ast_r[2 * cq_h_area +: 2] == AS_FREE);
    assign cj_kind   = cq_h_kind;
    assign cj_mcs    = cq_head[29:27];
    assign cj_par    = cq_h_par;
    assign cj_slot   = cq_h_slot;
    assign cj_assign = cq_h_par ? lat_assign1 : lat_assign0;
    assign cj_ulctrl = cq_head[23:0];
    assign cq_level  = cq_n_r;
    wire   cj_fire   = cj_valid & cj_ready;
    wire   cq_pop    = cj_fire | cq_drop;
    wire   cq_full   = (cq_n_r == 3'd4);
    wire   cq_take   = cq_push && !cq_full;

    // ------------------------------------------------------------------ Symbol-Auftrag
    assign oj_valid = ord_v_r & ~(ord_cells_r & m_busy) & ~sym_go;
    wire   oj_fire  = oj_valid & oj_ready;

    // ------------------------------------------------------------------ tx_quiet
    wire any_area = |ast_r;                                   // AS_FREE = 0
    wire any_sd   = (|sd_data_r) | (|sd_ulc_r) | (|sd_ra_r);
    assign tx_quiet = role_tx && !any_sd && !any_area && !cq_any && !c_run_r &&
                      !(ord_v_r && oj_send) && (commit_pending == 2'b00);

    // ------------------------------------------------------------------ Fehler
    wire [7:0] err_n = {o_fft_ovf, o_err_cell, m_ovr, c_done && c_run_r && c_err, cq_push && cq_full,
                        tx_late, sym_go && ord_v_r, o_underrun};

    // ------------------------------------------------------------------ Takt
    integer i;
    always @(posedge clk) begin
        la_stb     <= 1'b0;
        st_req     <= 1'b0;
        lat_stb    <= 1'b0;
        ue_ra_done <= 1'b0;
        mj_start   <= 1'b0;
        ord_stb    <= 1'b0;

        if (rst) begin
            la_on        <= 1'b0;
            la_ulctrl    <= 1'b0;
            st_sf        <= 3'd0;
            st_sym       <= 6'd0;
            lat_par      <= 1'b0;
            lat_mask     <= 6'd0;
            lat_ucslot   <= 1'b0;
            lat_last     <= 1'b0;
            lat_need     <= 1'b0;
            mj_ent       <= 12'd0;
            mj_kind      <= 3'd0;
            mj_mcs       <= 3'd0;
            mj_slot      <= 2'd0;
            mj_first     <= 1'b0;
            oj_ent       <= 12'd0;
            oj_send      <= 1'b0;
            oj_cells     <= 1'b0;
            err_budget   <= 1'b0;
            err_vec      <= 8'd0;
            ord_frame    <= 16'd0;
            ord_sf       <= 3'd0;
            ord_sym      <= 6'd0;
            ue_go_r      <= 1'b0;
            ev_seen_r    <= 1'b0;
            pn_fresh_r   <= 1'b1;
            ev_lt_r      <= 1'b0;
            ev_pt_r      <= 1'b0;
            ev_tx_r      <= 1'b0;
            ev_lt_sf_r   <= 3'd0;
            ev_pt_sf_r   <= 3'd0;
            ev_lt_sym_r  <= 6'd0;
            ev_pt_sym_r  <= 6'd0;
            ev_q_frame_r <= 16'd0;
            ev_q_sf_r    <= 3'd0;
            ev_q_sym_r   <= 6'd0;
            ph_r         <= S_IDLE;
            cur_sf_r     <= 3'd0;
            cur_sym_r    <= 6'd0;
            cur_ent_r    <= 12'd0;
            cur_asg_r    <= 1'b0;
            lt_wait_r    <= 1'b0;
            ord_v_r      <= 1'b0;
            ord_cells_r  <= 1'b0;
            ord_last_r   <= 1'b0;
            ord_area_r   <= 3'd0;
            map_last_r   <= 1'b0;
            map_area_r   <= 3'd0;
            cq_val_r     <= 4'd0;
            cq_rd_r      <= 2'd0;
            cq_wr_r      <= 2'd0;
            cq_n_r       <= 3'd0;
            c_run_r      <= 1'b0;
            c_area_r     <= 3'd0;
            c_stale_r    <= 1'b0;
            en_r         <= 2'd0;
            sd_data_r    <= 8'd0;
            sd_ulc_r     <= 4'd0;
            sd_ra_r      <= 2'd0;
            asg_v_r      <= 2'd0;
            asg_sf_r     <= 6'd0;
            asg_ul_r     <= 8'd0;
            asg_uc_r     <= 4'd0;
            ast_r        <= 14'd0;
            atag_r       <= 21'd0;
        end else begin
            err_vec    <= err_n;
            err_budget <= |err_n;

            // ---------------- Freigabe der Sendezeitbasis am UE (ARCH §6.8 N11)
            // epoch_valid steigt, bevor hnap_timebase den neuen Sollversatz berechnet hat (<= 33 Takte, AP-16);
            // tx_pend gilt deshalb erst ab dem tb_stb, vor dem die Epoche schon galt (>= 128 Takte spaeter)
            if (tb_stb)
                ev_seen_r <= epoch_valid;
            if (!role_tx || !epoch_valid)
                ue_go_r <= 1'b0;
            else if (tb_stb && ev_seen_r && !tx_pend)
                ue_go_r <= 1'b1;

            // ---------------- Ereignisse der Zeitbasis
            if (tb_stb && lt_sym_start) begin
                ev_lt_r     <= 1'b1;
                ev_lt_sf_r  <= lt_sf;
                ev_lt_sym_r <= lt_sym;
            end
            if (tb_stb && pt_sym_start) begin
                ev_pt_r     <= 1'b1;
                ev_pt_sf_r  <= pt_sf;
                ev_pt_sym_r <= pt_sym;
            end
            if (sym_go) begin
                ev_tx_r      <= 1'b1;
                ev_q_frame_r <= q_frame_n;
                ev_q_sf_r    <= q_sf_n;
                ev_q_sym_r   <= q_sym_n;
                ord_v_r      <= 1'b0;           // nicht angenommener Auftrag des vorigen Symbols
            end

            // ---------------- Nachschlagen und Entscheiden
            case (ph_r)
            S_IDLE: begin
                if (ev_lt_r && !(tb_stb && lt_sym_start)) begin
                    ev_lt_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_lt_sf_r;
                    st_sym    <= ev_lt_sym_r;
                    cur_sf_r  <= ev_lt_sf_r;
                    cur_sym_r <= ev_lt_sym_r;
                    ph_r      <= S_LT_W;
                end else if (ev_pt_r && !(tb_stb && pt_sym_start)) begin
                    ev_pt_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_pt_sf_r;
                    st_sym    <= ev_pt_sym_r;
                    cur_sf_r  <= ev_pt_sf_r;
                    cur_sym_r <= ev_pt_sym_r;
                    ph_r      <= S_PT_W;
                end else if (ev_tx_r && !sym_go) begin
                    ev_tx_r   <= 1'b0;
                    st_req    <= 1'b1;
                    st_sf     <= ev_q_sf_r;
                    st_sym    <= ev_q_sym_r;
                    cur_sf_r  <= ev_q_sf_r;
                    cur_sym_r <= ev_q_sym_r;
                    ord_frame <= ev_q_frame_r;
                    ord_sf    <= ev_q_sf_r;
                    ord_sym   <= ev_q_sym_r;
                    ph_r      <= S_TX_W;
                end
            end

            // ---- lt: Latch-Punkt (Entscheidung zwei Takte spaeter, wenn lat_desc/lat_ulctrl gelten)
            S_LT_W: begin
                if (st_valid) begin
                    cur_ent_r  <= st_ent;
                    cur_asg_r  <= 1'b0;
                    lat_par    <= e_par;
                    lat_ucslot <= e_slot[0];
                    lat_last   <= 1'b0;
                    lat_mask   <= 6'd0;
                    lat_need   <= 1'b0;
                    if (!role_tx) begin
                        if (cur_sym_r == 6'd0) begin
                            lat_stb     <= 1'b1;
                            lat_mask    <= 6'h1F;
                            lat_last    <= 1'b1;
                            lat_need    <= tx_enable;
                            en_r[e_par] <= tx_enable;
                        end
                    end else begin
                        if (e_first && e_type == T_DATA) begin
                            lat_stb   <= 1'b1;
                            lat_mask  <= 6'd1 << e_slot;
                            lat_need  <= asg_dat && tx_enable;
                            cur_asg_r <= asg_dat;
                        end else if (e_first && e_type == T_ULCTRL) begin
                            lat_stb   <= 1'b1;
                            lat_mask  <= 6'h20;
                            lat_need  <= asg_ulc && tx_enable;
                            cur_asg_r <= asg_ulc;
                        end
                        if (cur_sym_r == 6'd63) begin
                            lat_stb        <= 1'b1;
                            lat_last       <= 1'b1;
                            asg_v_r[e_par] <= 1'b0;        // DLCTRL dieser Paritaet verfaellt
                        end
                    end
                    lt_wait_r <= 1'b1;
                    ph_r      <= S_LT_B;
                end
            end
            S_LT_B: begin
                lt_wait_r <= 1'b0;
                if (!lt_wait_r)
                    ph_r <= S_LT_C;
            end
            S_LT_C: begin
                ph_r <= S_IDLE;
                if (c_first && c_type == T_DATA)
                    sd_data_r[{c_par, c_slot}] <= role_tx ? (c_ue_ok && cur_asg_r && c_dok) : (en_r[c_par] && c_dok);
                if (role_tx && c_first && c_type == T_ULCTRL)
                    sd_ulc_r[{c_par, c_slot[0]}] <= c_ue_ok && cur_asg_r && c_ulcok;
                if (role_tx && c_type == T_S0A)
                    sd_ra_r[c_par] <= c_ue_ok && send_ra;
            end

            // ---- pt: Vorschau fuer hnap_ptt
            S_PT_W: begin
                if (st_valid) begin
                    la_stb    <= 1'b1;
                    la_on     <= e_send && e_txtype;
                    la_ulctrl <= (e_type == T_ULCTRL);
                    ph_r      <= S_IDLE;
                end
            end

            // ---- tx: Symbol-Auftrag fuer das naechste Symbol
            S_TX_W: begin
                if (st_valid) begin
                    ph_r        <= S_IDLE;
                    ord_v_r     <= 1'b1;
                    oj_ent      <= st_ent | ((pn_fresh_r && e_send) ? 12'h010 : 12'h000);
                    oj_send     <= e_send;
                    oj_cells    <= e_cells && e_coded;
                    ord_cells_r <= e_cells && e_coded;
                    ord_last_r  <= e_cells && e_coded && e_last;
                    ord_area_r  <= e_area;
                    mj_ent      <= st_ent;
                    mj_kind     <= e_kind;
                    mj_mcs      <= (e_type == T_DATA) ? e_mcs : 3'd0;
                    mj_slot     <= e_slot;
                    mj_first    <= e_first;
                    if (!e_send && e_dis)
                        pn_fresh_r <= 1'b1;
                    // BS: Subframe-Freigabe mit dem letzten Symbol verbrauchen (ein ausgefallener Latch-Punkt
                    // fuehrt so zu einem nicht gesendeten Subframe statt zum Senden des alten Latch-Inhalts)
                    if (!role_tx && cur_sym_r == 6'd63)
                        en_r[e_par] <= 1'b0;
                    // Kanal endet mit diesem Symbol: Sendeentscheidung verbrauchen
                    if (e_last && e_type == T_DATA)
                        sd_data_r[{e_par, e_slot}] <= 1'b0;
                    if (e_last && e_type == T_ULCTRL)
                        sd_ulc_r[{e_par, e_slot[0]}] <= 1'b0;
                    if (e_last && e_type == T_RA_REQ)
                        sd_ra_r[e_par] <= 1'b0;
                end
            end
            default: ph_r <= S_IDLE;
            endcase

            // ---------------- Kanal nicht rechtzeitig codiert: aufgeben
            if (tx_kill) begin
                for (i = 0; i < 4; i = i + 1)
                    if (area_of(cq_mem[i][32:30], cq_mem[i][24]) == e_area &&
                        tag_of(cq_mem[i][32:30], cq_mem[i][26], cq_mem[i][25:24]) == e_tag)
                        cq_val_r[i] <= 1'b0;
                if (c_run_r && c_area_r == e_area && e_owned)
                    c_stale_r <= 1'b1;
            end

            // ---------------- Symbol-Auftrag angenommen, Mapper
            if (oj_fire) begin
                ord_v_r  <= 1'b0;
                ord_stb  <= 1'b1;
                mj_start <= ord_cells_r;
                if (oj_send)
                    pn_fresh_r <= 1'b0;
                if (ord_last_r) begin
                    map_last_r <= 1'b1;
                    map_area_r <= ord_area_r;
                end
            end
            if (m_done && map_last_r) begin
                map_last_r                  <= 1'b0;
                ast_r[2 * map_area_r +: 2]  <= AS_FREE;
            end

            // ---------------- Coder-FIFO
            if (cq_take) begin
                cq_mem[cq_wr_r]   <= cq_din;
                cq_val_r[cq_wr_r] <= 1'b1;
                cq_wr_r           <= cq_wr_r + 2'd1;
            end
            if (cq_pop)
                cq_rd_r <= cq_rd_r + 2'd1;
            cq_n_r <= cq_n_r + (cq_take ? 3'd1 : 3'd0) - (cq_pop ? 3'd1 : 3'd0);
            if (cj_fire) begin
                c_run_r           <= 1'b1;
                c_area_r          <= cq_h_area;
                c_stale_r         <= 1'b0;
                ast_r[2 * cq_h_area +: 2]  <= AS_CODING;
                atag_r[3 * cq_h_area +: 3] <= cq_h_tag;
                if (cq_h_kind == K_RACH)
                    ue_ra_done <= 1'b1;
            end
            if (c_done && c_run_r) begin
                c_run_r         <= 1'b0;
                ast_r[2 * c_area_r +: 2] <= (c_stale_r || c_err) ? AS_FREE : AS_CODED;
            end

            // ---------------- Zeitlinie springt: Kanalzustaende verwerfen
            if (tx_flush) begin
                cq_n_r     <= 3'd0;
                cq_rd_r    <= 2'd0;
                cq_wr_r    <= 2'd0;
                cq_val_r   <= 4'd0;
                c_stale_r  <= c_run_r || cj_fire;
                map_last_r <= 1'b0;
                ord_v_r    <= 1'b0;
                en_r       <= 2'd0;
                sd_data_r  <= 8'd0;
                sd_ulc_r   <= 4'd0;
                sd_ra_r    <= 2'd0;
                ast_r      <= 14'd0;
            end

            // ---------------- DLCTRL (UE) speichern (nach dem Verfall: neues DLCTRL gewinnt)
            if (ue_dlctrl_stb) begin
                asg_v_r[ue_dlctrl[24]]          <= 1'b1;
                asg_sf_r[3 * ue_dlctrl[24] +: 3] <= ue_dlctrl[26:24];
                asg_ul_r[4 * ue_dlctrl[24] +: 4] <= ue_dlctrl[16] ? ue_dlctrl[11:8] : 4'd0;
                asg_uc_r[2 * ue_dlctrl[24] +: 2] <= ue_dlctrl[16] ? ue_dlctrl[13:12] : 2'd0;
            end
        end
    end

    wire unused_ok = &{1'b0, cur_ent_r[5:4], cur_ent_r[2:0], ue_dlctrl[31:27], ue_dlctrl[23:17],
                       ue_dlctrl[15:14], ue_dlctrl[7:0], e_desc[7], e_desc[3:0], c_desc[3:0]};
endmodule

`default_nettype wire
