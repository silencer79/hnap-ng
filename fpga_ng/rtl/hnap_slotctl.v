// hnap_slotctl.v - Ablaufsteuerung des Empfaengers, UE-Teil (AP-27, ARCH §5.2, §5.4, §6.5, §6.8 N2/N5)
//
// Bildet die Ablaufsteuerung UeRx von model/hnap_fxp/rx_top.py nach (normativ, AP-M3; Referenz
// H/phy/phy_ue.c:355-447, 564-594). Rechnet nichts selbst; steuert hnap_sync, hnap_chest, hnap_ctx_ram,
// den Lader (Client-Port, Arbiter in hnap_rx_top), hnap_eq_track und das Empfangs-Backend.
// Ports, Formate, Ablaufregeln und Abweichungen: docs/abweichungen/ap27.md.
//
// Abtastindizes: untere 32 bit von t_abs (ARCH §6.8 N5). Ein Abtastwert n gilt als geschrieben, wenn
// rb_t_wr - 1 - n als s32 >= 0 ist und rb_t_wr != 0 (wie hnap_sync, docs/abweichungen/ap24.md S4).
//
// Ablauf (Zustand st_r):
//   Ruhe      bis rx_en = 1 und mindestens ein Abtastwert geschrieben ist; dann Suche mit
//             start_n = erster Index + 63 (erster Index = rb_t_wr - 1 beim Start).
//   Suche     hnap_sync arbeitet selbststaendig. Bei acq: Epochenbefehl (epoch_t = s + 1 auf 48 bit
//             erweitert), S1-Fenster (x_rd) in 64 Takten an hnap_chest, Kanalschaetzung; parallel dazu
//             off = (s + 1) mod 68 (48-bit-Index, seriell). Danach Kontext 0 anlegen:
//             theta = acq_theta (+ cfo_coarse, wenn COMPAT.nco_extra_step und off != 0), dtheta = cfo
//             (bei Re-Sync gefiltert), nref = s + 1, rexp aus hnap_chest. Erstes Symbol (sf 0, sym 62)
//             mit Fensterende s + 68.
//   Symbol    je Symbol: Eintrag der DL-Symboltabelle (Port rx von hnap_symtab, role_ue = 1) lesen,
//             Kanal bestimmen und ggf. den Backend-Auftrag geben (UE: Auftrag vor den Zellen), warten bis
//             das Fensterende geschrieben ist, NCO-Zustand lesen, Lader-Auftrag (gemischt ab nref,
//             normiert, FFT), res_theta_next und Fensterende + 1 zurueckschreiben, Entzerrer-Auftrag
//             (pilot aus der Tabelle). Die Zellen des Entzerrers gehen bei Kanal-Symbolen mit
//             hnap_cellmap.cls = DATA in das Zellen-FIFO (N2); nach dem letzten Symbol eines Kanals
//             folgen CFO-Eintrag (dtheta des Kontexts) und Endemarke {rx_offset, rssi_e[37:22]}.
//   Kanaele   DLCTRL (Typ 3) bei sym 0/1; Datenslot bei DATA-Symbolen first..last, wenn das DLCTRL des
//             Subframes ihn zuweist (1 Unicast: Typ 0, MCS = mcs_dl; 2 Broadcast: Typ 1, MCS 0); Sync-Info
//             (Typ 2) bei SYNCINFO. Vor dem ersten Symbol eines Datenslots wird auf das Ergebnis des
//             DLCTRL desselben Subframes gewartet (dlc_wait, Budget).
//   Re-Sync   nach dem Symbol (sf 0, sym 47) mit Fensterende n: keine Symbolverarbeitung mehr, Suche mit
//             start_n = n + 1, cfo_filt_en = 1, cfo_prev = dtheta des Kontexts (ARCH §5.2, Referenz
//             phy_ue.c:426-430). Frist: Akquisition mit s <= n + 1088 (Ende von sym 63 der alten
//             Zeitlinie); sonst SYNC_LOSS (ev_loss, synced = 0) - gemeldet bei der Akquisition mit
//             s > n + 1088 oder sobald Abtastwert n + 1088 + 68 geschrieben ist. Die Suche laeuft weiter.
//
// Taktunabhaengig: alle Entscheidungen haengen nur von Abtastindizes und Ergebnissen ab; nach dem
// Strobe-Vertrag (ARCH §4.2) gleiche Ausgaben bei jedem Raster, solange die Budgets eingehalten werden.
`timescale 1ns/1ps
`default_nettype none

module hnap_slotctl #(
    parameter JTAGW   = 16,                 // Breite von eq_job_tag (hnap_eq_track.JTAGW)
    parameter S0_FILE = "s0_sign.hex",      // hnap_cellmap
    parameter S1_FILE = "s1_sign.hex"
) (
    input  wire                 clk,
    input  wire                 rst,            // synchron, aktiv 1
    // Konfiguration
    input  wire                 rx_en,          // CTRL.rx_enable (wirkt an Suche und Symbolgrenzen)
    input  wire                 compat_extra,   // COMPAT[5] nco_extra_step
    input  wire [3:0]           ue_userid,      // UE_ID[3:0]
    input  wire [2:0]           mcs_dl,         // UE_ID[10:8], abgetastet beim Auftrag eines Unicast-Slots
    // Ringpuffer / Zeitbasis
    input  wire [31:0]          rb_t_wr,        // hnap_rx_ringbuf.t_wr
    input  wire [47:0]          t_abs,          // hnap_timebase.t_abs (fuer den 48-bit-Epochenbefehl)
    // hnap_sync
    output reg                  sy_start,
    output reg  [31:0]          sy_start_n,
    output reg                  sy_cfo_filt_en,
    output reg  [31:0]          sy_cfo_prev,
    output reg                  sy_stop,
    input  wire                 sy_acq,
    input  wire [31:0]          sy_acq_n,
    input  wire [31:0]          sy_cfo,
    input  wire [31:0]          sy_cfo_coarse,
    input  wire [31:0]          sy_acq_theta,
    input  wire [3:0]           sy_acq_exp,
    input  wire [37:0]          sy_rssi_e,
    output wire [5:0]           sy_x_rd_addr,
    // hnap_chest (x_re/x_im kommen direkt von hnap_sync.x_rd_re/im)
    output reg                  ch_x_valid,
    output reg  [5:0]           ch_x_idx,
    output reg                  ch_start,
    output reg  [3:0]           ch_start_e,
    input  wire                 ch_done,
    input  wire signed [6:0]    ch_rexp,
    // hnap_ctx_ram (Kontext 0)
    output reg                  init_valid,
    input  wire                 init_ready,
    output reg  signed [6:0]    init_rexp,
    output reg  [31:0]          init_theta,
    output reg  [31:0]          init_dtheta,
    output reg  [31:0]          init_nref,
    output reg                  nco_rd_valid,
    input  wire                 nco_rd_ready,
    input  wire                 nco_rd_done,
    input  wire [31:0]          nco_theta,
    input  wire [31:0]          nco_dtheta,
    input  wire [31:0]          nco_nref,
    output reg                  nco_wr_valid,
    input  wire                 nco_wr_ready,
    output reg  [31:0]          nco_wr_theta,
    output reg  [31:0]          nco_wr_nref,
    // Lader-Client (Symbolfenster; fft = norm = mix_en = from_en = 1)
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
    // hnap_eq_track (Kontext 0)
    output reg                  eq_job_valid,
    input  wire                 eq_job_ready,
    output reg                  eq_job_pilot,
    output reg  [3:0]           eq_job_es,
    output reg  [JTAGW-1:0]     eq_job_tag,
    input  wire                 eq_done,
    input  wire [31:0]          eq_res_dtheta,
    input  wire                 eq_cell_valid,
    input  wire [5:0]           eq_cell_bin,
    input  wire [15:0]          eq_cell_i,
    input  wire [15:0]          eq_cell_q,
    // hnap_symtab Port rx
    output reg                  st_req,
    output wire [2:0]           st_sf,
    output wire [5:0]           st_sym,
    input  wire                 st_valid,
    input  wire [11:0]          st_ent,
    // Empfangs-Backend (hnap_rx_backend): Auftrag und Zellen-FIFO
    output reg                  bj_valid,
    input  wire                 bj_ready,
    output reg  [3:0]           bj_type,
    output reg  [2:0]           bj_mcs,
    output reg  [3:0]           bj_userid,
    output reg  [15:0]          bj_frame,
    output reg  [2:0]           bj_sf,
    output reg  [1:0]           bj_slot,
    output reg                  bj_parity,
    output reg                  cf_valid,
    output reg  [1:0]           cf_tag,
    output reg  [31:0]          cf_data,
    input  wire [7:0]           ue_dl_asg,      // ue_dlctrl[7:0]: 2 bit je DL-Slot
    input  wire                 ue_dlctrl_stb,
    // Zeitbasis
    output reg                  epoch_stb,
    output reg  [47:0]          epoch_t,
    // Zustand, Register, Ereignisse
    output reg                  synced,         // STATUS.synced
    output reg                  synced_once,    // STATUS.synced_once
    output reg                  ev_acq,         // Puls je Akquisition (CNT_SYNC)
    output reg                  ev_gain,        // IRQ SYNC_GAIN
    output reg                  ev_loss,        // IRQ SYNC_LOSS
    output reg                  ev_resync,      // Puls: Re-Sync-Suche gestartet
    output reg  [31:0]          sync_cfo,       // SYNC_CFO: dtheta des Kontexts 0
    output reg  [31:0]          sync_t,         // SYNC_T: Akzeptanzindex s
    output reg  [37:0]          sync_e,         // E des Detektionsfensters der letzten Akquisition
    output reg  [6:0]           rx_offset,      // Lage von s + 1 im 68er-Block (1..68)
    output reg                  err_win,        // Puls: Symbolfenster beim Laden nicht mehr im Ring
    output reg                  dlc_wait,       // Puls: Slot musste auf das DLCTRL-Ergebnis warten
    output wire [31:0]          cur_n,          // Fensterende des aktuellen Symbols
    output wire [15:0]          cur_frame,
    output wire [2:0]           cur_sf,
    output wire [5:0]           cur_sym,
    output wire [1:0]           cur_slot,       // Slot laut Tabelleneintrag des aktuellen Symbols
    output wire                 sym_active,     // Symbolverarbeitung laeuft (nicht Suche/Ruhe)
    output wire [4:0]           state
);
    // ------------------------------------------------------------------ Konstanten
    localparam [3:0] T_DATA = 4'd2, T_DLCTRL = 4'd3, T_SYNCINFO = 4'd7;
    localparam [3:0] J_UNI = 4'd0, J_BRC = 4'd1, J_SINFO = 4'd2, J_DLCTRL = 4'd3;
    localparam [1:0] TAG_CELL = 2'd0, TAG_CFO = 2'd1, TAG_END = 2'd2;
    localparam [1:0] C_DATA = 2'd2;
    localparam [31:0] RESYNC_WIN = 32'd1088;       // 16 Symbole: Ende von sym 63 der alten Zeitlinie
    localparam [31:0] SYMLEN = 32'd68;

    localparam [4:0] I_IDLE  = 5'd0,
                     I_SRCH  = 5'd1,    // Suche
                     I_CHX   = 5'd2,    // S1-Fenster an hnap_chest
                     I_CHW   = 5'd3,    // Kanalschaetzung, off mod 68
                     I_INIT  = 5'd4,    // Kontext anlegen
                     I_LOOK  = 5'd5,    // Tabelleneintrag anfordern
                     I_LOOK2 = 5'd6,    // Eintrag auswerten
                     I_DLW   = 5'd7,    // auf DLCTRL-Ergebnis warten
                     I_DEC   = 5'd8,    // Kanalentscheidung
                     I_BJ    = 5'd9,    // Backend-Auftrag
                     I_WWIN  = 5'd10,   // Fensterende geschrieben?
                     I_NRD   = 5'd11,   // NCO-Zustand lesen
                     I_NRDW  = 5'd12,
                     I_LDJ   = 5'd13,   // Lader-Auftrag
                     I_LDD   = 5'd14,   // Lader fertig
                     I_NWR   = 5'd15,   // NCO-Zustand schreiben
                     I_FFT   = 5'd16,   // FFT-Ausgabe an den Entzerrer abwarten
                     I_EQJ   = 5'd17,   // Entzerrer-Auftrag
                     I_EQW   = 5'd18,   // Entzerrer fertig
                     I_END1  = 5'd19,   // Endemarke
                     I_ADV   = 5'd20;   // naechstes Symbol

    // ------------------------------------------------------------------ Zustand
    reg  [4:0]  st_r;
    reg  [31:0] n_r;            // Fensterende des aktuellen Symbols
    reg  [2:0]  sf_r;
    reg  [5:0]  sym_r;
    reg  [15:0] frame_r;
    reg  [11:0] ent_r;          // Tabelleneintrag des aktuellen Symbols
    reg         fwd_r;          // Zellen dieses Symbols gehoeren zu einem Kanal
    reg         cend_r;         // Kanal endet mit diesem Symbol
    reg         chan_r;         // laufender Kanal aktiv (zwischen first und last)
    reg         job_r;          // Backend-Auftrag fuer dieses Symbol noetig
    reg  [7:0]  dl_asg_r;       // ue_dlctrl[7:0] des letzten DLCTRL
    reg         dlc_pend_r;     // DLCTRL beauftragt, Ergebnis steht aus
    reg         resync_r;       // Suche ist ein Re-Sync (Frist gilt)
    reg         loss_r;         // Frist dieses Re-Syncs bereits als verpasst gemeldet
    reg  [31:0] dl_r;           // Frist: letzter zulaessiger Akzeptanzindex
    reg  [31:0] s_r;            // Akzeptanzindex
    reg  [31:0] cfo_r, coarse_r, theta_r;
    reg  [3:0]  exp_r;
    reg  [5:0]  xa_r;           // Leseadresse S1-Fenster
    reg         xa_on_r;
    reg  [47:0] mx_r;           // Schieberegister mod 68
    reg  [7:0]  mr_r;           // Rest
    reg  [5:0]  mc_r;           // verbleibende Schritte
    reg         mdone_r;
    reg         chd_r;          // Kanalschaetzung fertig
    reg  signed [6:0] rexp_r;
    reg  [3:0]  es_r;
    reg         fftd_r;         // FFT-Ausgabe des Symbolfensters abgeschlossen
    reg  [31:0] dth_out_r;      // dtheta des Kontexts nach dem Symbol

    // geschrieben?  rb_t_wr - 1 - n >= 0 (s32) und rb_t_wr != 0
    /* verilator lint_off UNUSEDSIGNAL */                      // benutzt: Vorzeichen
    wire [31:0] dn_w  = rb_t_wr - 32'd1 - n_r;
    wire        wr_n  = (rb_t_wr != 32'd0) && !dn_w[31];               // Fensterende des Symbols
    wire [31:0] dlw_w = rb_t_wr - 32'd1 - (dl_r + SYMLEN);
    /* verilator lint_on UNUSEDSIGNAL */
    wire        wr_dl = (rb_t_wr != 32'd0) && !dlw_w[31];              // Frist + 68 (SYNC_LOSS)

    // ------------------------------------------------------------------ Zellenraster
    wire [1:0] cm_cls;
    /* verilator lint_off PINCONNECTEMPTY */
    hnap_cellmap #(.S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_cm (
        .ent(ent_r), .bin(eq_cell_bin), .cls(cm_cls), .sc_type(), .pilot_idx(), .ndata()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // ------------------------------------------------------------------ abgeleitete Groessen
    wire [3:0]  e_type  = st_ent[11:8];
    wire        e_first = st_ent[3];
    wire [3:0]  r_type  = ent_r[11:8];
    wire [1:0]  r_slot  = ent_r[7:6];
    wire        r_first = ent_r[3];
    wire        r_last  = ent_r[2];
    wire        r_pilot = ent_r[5];
    wire        r_chan  = (r_type == T_DATA) || (r_type == T_DLCTRL) || (r_type == T_SYNCINFO);
    wire [1:0]  asg     = dl_asg_r[{r_slot, 1'b0} +: 2];
    // 48-bit-Erweiterung des Index s + 1 (N5): t_abs + sext32((s + 1) - t_abs[31:0])
    wire [31:0] s1_w    = sy_acq_n + 32'd1;
    wire [31:0] dd_w    = s1_w - t_abs[31:0];
    wire [47:0] e48_w   = t_abs + {{16{dd_w[31]}}, dd_w};
    wire [31:0] dls_w   = sy_acq_n - dl_r;                 // > 0 (s32): Akquisition nach der Frist
    wire        late_w  = !dls_w[31] && (dls_w != 32'd0);
    wire [7:0]  mr2_w   = {mr_r[6:0], mx_r[47]};
    wire [7:0]  mrs_w   = (mr2_w >= 8'd68) ? (mr2_w - 8'd68) : mr2_w;

    assign sy_x_rd_addr = xa_r;
    assign st_sf        = sf_r;
    assign st_sym       = sym_r;
    assign cur_n        = n_r;
    assign cur_frame    = frame_r;
    assign cur_sf       = sf_r;
    assign cur_sym      = sym_r;
    assign cur_slot     = ent_r[7:6];
    assign sym_active   = (st_r >= I_LOOK);
    assign state        = st_r;

    // ------------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            st_r          <= I_IDLE;
            n_r           <= 32'd0;
            sf_r          <= 3'd0;
            sym_r         <= 6'd0;
            frame_r       <= 16'd0;
            ent_r         <= 12'd0;
            fwd_r         <= 1'b0;
            cend_r        <= 1'b0;
            chan_r        <= 1'b0;
            job_r         <= 1'b0;
            dl_asg_r      <= 8'd0;
            dlc_pend_r    <= 1'b0;
            resync_r      <= 1'b0;
            loss_r        <= 1'b0;
            dl_r          <= 32'd0;
            s_r           <= 32'd0;
            cfo_r         <= 32'd0;
            coarse_r      <= 32'd0;
            theta_r       <= 32'd0;
            exp_r         <= 4'd0;
            xa_r          <= 6'd0;
            xa_on_r       <= 1'b0;
            mx_r          <= 48'd0;
            mr_r          <= 8'd0;
            mc_r          <= 6'd0;
            mdone_r       <= 1'b0;
            chd_r         <= 1'b0;
            rexp_r        <= 7'sd0;
            es_r          <= 4'd0;
            fftd_r        <= 1'b0;
            dth_out_r     <= 32'd0;
            sy_start      <= 1'b0;
            sy_start_n    <= 32'd0;
            sy_cfo_filt_en<= 1'b0;
            sy_cfo_prev   <= 32'd0;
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
            cf_valid      <= 1'b0;
            cf_tag        <= 2'd0;
            cf_data       <= 32'd0;
            epoch_stb     <= 1'b0;
            epoch_t       <= 48'd0;
            synced        <= 1'b0;
            synced_once   <= 1'b0;
            ev_acq        <= 1'b0;
            ev_gain       <= 1'b0;
            ev_loss       <= 1'b0;
            ev_resync     <= 1'b0;
            sync_cfo      <= 32'd0;
            sync_t        <= 32'd0;
            sync_e        <= 38'd0;
            rx_offset     <= 7'd68;
            err_win       <= 1'b0;
            dlc_wait      <= 1'b0;
        end else begin
            // Pulse
            sy_start   <= 1'b0;
            sy_stop    <= 1'b0;
            ch_start   <= 1'b0;
            st_req     <= 1'b0;
            cf_valid   <= 1'b0;
            epoch_stb  <= 1'b0;
            ev_acq     <= 1'b0;
            ev_gain    <= 1'b0;
            ev_loss    <= 1'b0;
            ev_resync  <= 1'b0;
            err_win    <= 1'b0;
            dlc_wait   <= 1'b0;

            // DLCTRL-Ergebnis (jederzeit)
            if (ue_dlctrl_stb) begin
                dl_asg_r   <= ue_dl_asg;
                dlc_pend_r <= 1'b0;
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

            // (s + 1) mod 68 seriell (48 Schritte)
            if (!mdone_r) begin
                mx_r <= {mx_r[46:0], 1'b0};
                mr_r <= mrs_w;
                if (mc_r == 6'd0)
                    mdone_r <= 1'b1;
                else
                    mc_r <= mc_r - 6'd1;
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
            // ---------------------------------------------------------------- Ruhe / Suche
            I_IDLE: begin
                resync_r <= 1'b0;
                loss_r   <= 1'b0;
                if (rx_en && (rb_t_wr != 32'd0)) begin
                    sy_start       <= 1'b1;
                    sy_start_n     <= rb_t_wr - 32'd1 + 32'd63;
                    sy_cfo_filt_en <= 1'b0;
                    sy_cfo_prev    <= 32'd0;
                    st_r           <= I_SRCH;
                end
            end
            I_SRCH: begin
                if (sy_acq) begin
                    s_r      <= sy_acq_n;
                    cfo_r    <= sy_cfo;
                    coarse_r <= sy_cfo_coarse;
                    theta_r  <= sy_acq_theta;
                    exp_r    <= sy_acq_exp;
                    sync_t   <= sy_acq_n;
                    sync_e   <= sy_rssi_e;
                    sync_cfo <= sy_cfo;
                    epoch_stb <= 1'b1;
                    epoch_t   <= e48_w;
                    mx_r     <= e48_w;
                    mr_r     <= 8'd0;
                    mc_r     <= 6'd47;
                    mdone_r  <= 1'b0;
                    chd_r    <= 1'b0;
                    xa_r     <= 6'd0;
                    xa_on_r  <= 1'b1;
                    ev_acq   <= 1'b1;
                    synced_once <= 1'b1;
                    synced   <= 1'b1;
                    // Frist des Re-Syncs verpasst und noch nicht gemeldet: erst Verlust, dann Gewinn
                    if (resync_r && !loss_r && late_w) begin
                        ev_loss <= 1'b1;
                        ev_gain <= 1'b1;
                    end else if (!synced || (resync_r && loss_r))
                        ev_gain <= 1'b1;
                    resync_r <= 1'b0;
                    loss_r   <= 1'b0;
                    st_r     <= I_CHX;
                end else begin
                    if (resync_r && !loss_r && wr_dl) begin
                        loss_r  <= 1'b1;
                        ev_loss <= 1'b1;
                        synced  <= 1'b0;
                    end
                    if (!rx_en) begin
                        sy_stop <= 1'b1;
                        st_r    <= I_IDLE;
                    end
                end
            end
            I_CHX: begin
                if (!xa_on_r && !ch_start)          // Startpuls ist raus
                    st_r <= I_CHW;
            end
            I_CHW: begin
                if (chd_r && mdone_r) begin
                    rx_offset   <= (mr_r == 8'd0) ? 7'd68 : mr_r[6:0];
                    init_valid  <= 1'b1;
                    init_rexp   <= rexp_r;
                    init_theta  <= (compat_extra && (mr_r != 8'd0)) ? (theta_r + coarse_r) : theta_r;
                    init_dtheta <= cfo_r;
                    init_nref   <= s_r + 32'd1;
                    st_r        <= I_INIT;
                end
            end
            I_INIT: begin
                if (init_valid && init_ready) begin
                    init_valid <= 1'b0;
                    n_r        <= s_r + SYMLEN;
                    sf_r       <= 3'd0;
                    sym_r      <= 6'd62;
                    chan_r     <= 1'b0;
                    dlc_pend_r <= 1'b0;
                    st_r       <= I_LOOK;
                end
            end
            // ---------------------------------------------------------------- Symbol
            I_LOOK: begin
                if (!rx_en)
                    st_r <= I_IDLE;
                else begin
                    st_req <= 1'b1;
                    st_r   <= I_LOOK2;
                end
            end
            I_LOOK2: begin
                if (st_valid) begin
                    ent_r <= st_ent;
                    if ((e_type == T_DATA) && e_first && dlc_pend_r && !ue_dlctrl_stb) begin
                        dlc_wait <= 1'b1;
                        st_r     <= I_DLW;
                    end else
                        st_r <= I_DEC;
                end
            end
            I_DLW: begin
                if (!dlc_pend_r)
                    st_r <= I_DEC;
            end
            I_DEC: begin
                // Kanal dieses Symbols (Reihenfolge der Auftraege = Reihenfolge der Kanaele)
                job_r <= 1'b0;
                if (r_chan && r_first) begin
                    bj_frame  <= frame_r;
                    bj_sf     <= sf_r;
                    bj_parity <= sf_r[0];
                    bj_slot   <= 2'd0;
                    bj_mcs    <= 3'd0;
                    bj_userid <= 4'd0;
                    if (r_type == T_DLCTRL) begin
                        bj_type <= J_DLCTRL;
                        job_r   <= 1'b1;
                        chan_r  <= 1'b1;
                    end else if (r_type == T_SYNCINFO) begin
                        bj_type <= J_SINFO;
                        job_r   <= 1'b1;
                        chan_r  <= 1'b1;
                    end else begin
                        bj_slot <= r_slot;
                        if (asg == 2'd1) begin
                            bj_type   <= J_UNI;
                            bj_mcs    <= mcs_dl;
                            bj_userid <= ue_userid;
                            job_r     <= 1'b1;
                            chan_r    <= 1'b1;
                        end else if (asg == 2'd2) begin
                            bj_type   <= J_BRC;
                            bj_userid <= 4'd1;
                            job_r     <= 1'b1;
                            chan_r    <= 1'b1;
                        end else
                            chan_r <= 1'b0;
                    end
                    fwd_r  <= 1'b0;                 // gesetzt in I_BJ bzw. unten
                    cend_r <= 1'b0;
                    st_r   <= I_BJ;
                end else begin
                    fwd_r  <= r_chan && chan_r;
                    cend_r <= r_chan && chan_r && r_last;
                    if (!r_chan)
                        chan_r <= 1'b0;
                    st_r   <= I_WWIN;
                end
            end
            I_BJ: begin
                if (!job_r) begin
                    fwd_r  <= 1'b0;
                    cend_r <= 1'b0;
                    st_r   <= I_WWIN;
                end else if (!bj_valid) begin
                    bj_valid <= 1'b1;
                end else if (bj_ready) begin
                    bj_valid <= 1'b0;
                    if (bj_type == J_DLCTRL)
                        dlc_pend_r <= 1'b1;
                    fwd_r  <= 1'b1;
                    cend_r <= r_last;
                    st_r   <= I_WWIN;
                end
            end
            I_WWIN: begin
                if (wr_n) begin
                    nco_rd_valid <= 1'b1;
                    st_r         <= I_NRD;
                end
            end
            I_NRD: begin
                if (nco_rd_valid && nco_rd_ready) begin
                    nco_rd_valid <= 1'b0;
                    st_r         <= I_NRDW;
                end
            end
            I_NRDW: begin
                if (nco_rd_done) begin
                    ld_job_valid  <= 1'b1;
                    ld_job_end    <= n_r;
                    ld_job_nref   <= nco_nref;
                    ld_job_theta  <= nco_theta;
                    ld_job_dtheta <= nco_dtheta;
                    st_r          <= I_LDJ;
                end
            end
            I_LDJ: begin
                if (ld_job_valid && ld_job_ready) begin
                    ld_job_valid <= 1'b0;
                    fftd_r       <= 1'b0;
                    st_r         <= I_LDD;
                end
            end
            I_LDD: begin
                if (ld_done) begin
                    es_r  <= ld_res_exp;
                    if (!ld_res_ok)
                        err_win <= 1'b1;
                    nco_wr_valid <= 1'b1;
                    nco_wr_theta <= ld_res_theta_next;
                    nco_wr_nref  <= n_r + 32'd1;
                    st_r         <= I_NWR;
                end
            end
            I_NWR: begin
                if (nco_wr_valid && nco_wr_ready) begin
                    nco_wr_valid <= 1'b0;
                    st_r         <= I_FFT;
                end
            end
            I_FFT: begin
                if (fftd_r || ld_fft_done) begin
                    eq_job_valid <= 1'b1;
                    eq_job_pilot <= r_pilot;
                    eq_job_es    <= es_r;
                    eq_job_tag   <= {frame_r[3:0], sf_r, sym_r, 3'd0};
                    st_r         <= I_EQJ;
                end
            end
            I_EQJ: begin
                if (eq_job_valid && eq_job_ready) begin
                    eq_job_valid <= 1'b0;
                    st_r         <= I_EQW;
                end
            end
            I_EQW: begin
                if (eq_done) begin
                    dth_out_r <= eq_res_dtheta;
                    sync_cfo  <= eq_res_dtheta;
                    if (cend_r) begin
                        cf_valid <= 1'b1;
                        cf_tag   <= TAG_CFO;
                        cf_data  <= eq_res_dtheta;
                        st_r     <= I_END1;
                    end else
                        st_r <= I_ADV;
                end
            end
            I_END1: begin
                cf_valid <= 1'b1;
                cf_tag   <= TAG_END;
                cf_data  <= {9'd0, rx_offset, sync_e[37:22]};
                chan_r   <= 1'b0;
                st_r     <= I_ADV;
            end
            I_ADV: begin
                fwd_r  <= 1'b0;
                cend_r <= 1'b0;
                if ((sf_r == 3'd0) && (sym_r == 6'd47)) begin
                    // Sync-Folge kommt: Suche ab dem naechsten Abtastwert, CFO-Filter mit dem Kontextwert
                    sy_start       <= 1'b1;
                    sy_start_n     <= n_r + 32'd1;
                    sy_cfo_filt_en <= 1'b1;
                    sy_cfo_prev    <= dth_out_r;
                    dl_r           <= n_r + RESYNC_WIN;
                    resync_r       <= 1'b1;
                    loss_r         <= 1'b0;
                    ev_resync      <= 1'b1;
                    chan_r         <= 1'b0;
                    st_r           <= I_SRCH;
                end else begin
                    n_r <= n_r + SYMLEN;
                    if (sym_r == 6'd63) begin
                        sym_r <= 6'd0;
                        sf_r  <= sf_r + 3'd1;
                        if (sf_r == 3'd7)
                            frame_r <= frame_r + 16'd1;
                    end else
                        sym_r <= sym_r + 6'd1;
                    st_r <= I_LOOK;
                end
            end
            default: st_r <= I_IDLE;
            endcase
        end
    end
endmodule

`default_nettype wire
