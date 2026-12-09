// hnap_ofdm_tx.v - OFDM-Sender: Zellen -> IFFT-Eingang (Piloten, Nulltraeger) -> IFFT -> s16 mit CP,
//                  Praeambeln aus dem ROM, Ausgabe je tb_stb (AP-21, ARCH §6.4, §6.1, §6.8 N1/N8)
//
// Bitgenaue Nachbildung von model/hnap_fxp/tx.py, Klasse OfdmTx, Format FMT_M1 (normativ, AP-M1):
//   * IFFT-Eingang X[k], k = 0...63 (FFT-Folge), je Komponente s20.8 in I16-Einheiten:
//       PILOT-Platz (hnap_cellmap.cls = 1):  (+PILOT, 0) bei PN-Bit 1, (-PILOT, 0) bei PN-Bit 0,
//           PILOT = round(g_data * 8196 * 256) = 331 751 (g_data = 1/sqrt(40), ofdmframegen.c:165).
//           PN = hnap_mseq (m = 8, g = 0x8E, a = 0x80); je Pilot-Platz ein Bit, Reihenfolge der Bins
//           k = (i + 32) % 64, i = 0...63, also 46, 51, 56, 61, 2, 7, 12, 17
//           (L/src/multichannel/src/ofdmframegen.c:287-297).
//       DATA-Platz (cls = 2): die Zelle vom Mapper, ohne Zelle 0.  Alle uebrigen Plaetze: 0.
//       Jeder der 64 Plaetze wird je IFFT-Symbol genau einmal geschrieben (hnap_fft64 hat keinen
//       Loescheingang, docs/abweichungen/ap14.md A4).
//   * IFFT: hnap_fft64 #(DW = 27, INVERSE = 1, TWF = 18), x[n] = sum X[k] exp(+j 2 pi k n / 64), ohne 1/N.
//   * Ausgang: I16 = trunc0(x / 2^8) (Abschneiden zur Null wie (int16_t)(8196.0 * x),
//     H/platform/pluto.c:219-220), danach Saettigung auf s16. compat_tx_wrap = 1 (COMPAT[1] tx_wrap):
//     statt Saettigung die unteren 16 bit (der C-Cast der Referenz, ARCH §11 Nr. 5).
//   * Abtastwert n = 0...67 des Symbols = x[(n + 60) % 64] (CP = letzte 4 Werte).
//   * Praeambeln S0A / S0B / S1 ohne IFFT aus hnap_preamble_rom (I16-Tabelle rtl/rom/preamble_i16.hex).
//
// ---------------------------------------------------------------------------------------------------
// Symbol-Auftrag (Typ "VR", von hnap_tx_ctl, AP-22; offengelegt in docs/abweichungen/ap21.md):
//   job_valid/job_ready, job_ent[11:0] (Eintrag von hnap_symtab), job_send (Symbol wird gesendet),
//   job_cells (es folgt ein Zellenstrom, der mit cell_end endet).
//   Art:  job_send = 0                                               -> NULL (68 Nullwerte)
//         type S0A (4) / S0B (5) / S1 (6)                            -> PRAEAMBEL
//         type NUR_PILOT (1), DATA (2), DLCTRL (3), SYNCINFO (7),
//              ULCTRL (8), RA_REQ (9)                                -> IFFT (Raster: hnap_cellmap)
//         type LEER (0), PTT_MARK (10), 11...15                      -> NULL
//   PN-Reset (ent[4]) bei der Annahme eines gesendeten Auftrags (job_send = 1), vor dessen Piloten.
//   job_ready = 1 nur im Ruhezustand ohne wartendes fertiges Symbol (haengt nur von Registern ab).
//   Zeitvertrag: der Auftrag fuer Symbol p + 1 wird in der Symbolperiode p angenommen (nach dem
//   sym_start von Symbol p) und muss vor dem sym_start von Symbol p + 1 fertig sein. Ein Auftrag, der
//   bei sym_start noch laeuft, wird verworfen (err_underrun); gesendet wird dann ein Nullsymbol.
//
// Zellen (Typ "V", vom Mapper, ARCH §6.8 N1): cell_valid, cell_bin[5:0], cell_i/q[19:0] (s20.8),
//   dazu cell_end (Ende des Zellenstroms dieses Symbols; darf mit der letzten Zelle zusammenfallen
//   oder allein kommen, auch ganz ohne Zelle). Zulaessig ab dem Takt nach der Annahme eines Auftrags
//   mit job_cells = 1 bis einschliesslich des Takts mit cell_end. Reihenfolge und Pausen beliebig.
//   Angenommen wird eine Zelle nur auf einem DATA-Platz eines IFFT-Symbols, der in diesem Symbol noch
//   keine Zelle bekam; jede andere Zelle und jedes cell_valid / cell_end ausserhalb des Fensters wird
//   verworfen und meldet err_cell. Die Zellen werden sofort in die IFFT geladen; nach cell_end
//   schreibt das Modul in Bin-Folge (i + 32) % 64 alle Plaetze ohne Zelle (Piloten, Nullen).
//
// Ausgabe: tb_stb von hnap_timebase (ARCH §4.2) mit sym_start (= tx_sym_start, gilt im Takt von tb_stb)
//   beginnt ein Symbol: das fertige Symbol wird uebernommen (liegt keins vor: Nullsymbol),
//   Abtastzaehler n = 0. Jeder weitere tb_stb gibt den naechsten Abtastwert aus; nach n = 67 ohne
//   neues sym_start folgen Nullwerte (tx_n = 68). tx_stb kommt genau 3 Takte nach jedem tb_stb;
//   tx_i/tx_q/tx_sat/tx_n stehen von dort bis zum naechsten tx_stb (direkt an hnap_rate_tx).
//   tx_sat = 1: I oder Q dieses Abtastwerts passte nicht in s16 (gesaettigt bzw. bei tx_wrap umgelaufen).
//
// Takte je IFFT-Auftrag: Annahme -> job_done = Zellenfenster + 1 + 64 (Vorbelegen) + 1 + 486 (IFFT bis
// done) + 1; ohne Zellen 554. NULL/PRAEAMBEL: 3. Budget: ein Symbol = 68 Abtastwerte >= 8704 Takte.
`timescale 1ns/1ps
`default_nettype none

module hnap_ofdm_tx #(
    parameter TW_FILE  = "twiddle64_tx_s20p18.hex",   // Drehfaktoren s20.18 (ARCH §17 W1)
    parameter PRE_FILE = "preamble_i16.hex",
    parameter S0_FILE  = "s0_sign.hex",
    parameter S1_FILE  = "s1_sign.hex"
) (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // Zeitbasis
    input  wire               tb_stb,
    input  wire               sym_start,        // tx_sym_start, gilt mit tb_stb
    input  wire               compat_tx_wrap,   // COMPAT[1]
    // Symbol-Auftrag
    input  wire               job_valid,
    output wire               job_ready,
    input  wire [11:0]        job_ent,
    input  wire               job_send,
    input  wire               job_cells,
    // Zellen
    input  wire               cell_valid,
    input  wire [5:0]         cell_bin,
    input  wire signed [19:0] cell_i,
    input  wire signed [19:0] cell_q,
    input  wire               cell_end,
    // Abtastwerte
    output reg                tx_stb,
    output reg  signed [15:0] tx_i,
    output reg  signed [15:0] tx_q,
    output reg                tx_sat,
    output reg  [6:0]         tx_n,             // Abtastwert im Symbol (0...67), 68 = nach dem Symbol
    // Status
    output wire               busy,             // Auftrag in Arbeit
    output wire               sym_rdy,          // fertiges Symbol wartet auf sym_start
    output reg                job_done,         // Puls: Auftrag abgeschlossen (auch verworfen)
    output reg                err_underrun,     // Puls: Auftrag bei sym_start nicht fertig, verworfen
    output reg                err_cell,         // Puls: Zelle / cell_end verworfen
    output reg                err_fft_ovf       // Puls: Ueberlauf in der IFFT (mit s20-Zellen nicht erreichbar)
);
    localparam [3:0] T_NUR_PILOT = 4'd1, T_DATA = 4'd2, T_DLCTRL = 4'd3, T_S0A = 4'd4,
                     T_S0B = 4'd5, T_S1 = 4'd6, T_SYNCINFO = 4'd7, T_ULCTRL = 4'd8,
                     T_RA_REQ = 4'd9;
    localparam [1:0] C_PILOT = 2'd1, C_DATA = 2'd2;
    localparam [1:0] K_ZERO = 2'd0, K_IFFT = 2'd1, K_PRE = 2'd2;
    localparam [2:0] S_IDLE = 3'd0, S_CELL = 3'd1, S_FILL = 3'd2, S_START = 3'd3, S_RUN = 3'd4,
                     S_FIN = 3'd5;
    localparam       DW = 27;
    localparam signed [19:0] PILOT = 20'sd331751;   // round(8196 * 256 / sqrt(40)), s20.8

    // ------------------------------------------------------------ Register
    reg  [2:0]   st_r;
    reg  [11:0]  ent_r;
    reg  [1:0]   kind_r;
    reg  [1:0]   pre_r;            // 0 S0a, 1 S0b, 2 S1
    reg          late_r;           // Auftrag hat sein sym_start verpasst
    reg          open_r;           // Zellenfenster offen
    reg          wr_bank_r;
    reg  [5:0]   fi_r;             // Vorbelegen: Schritt i = 0...63
    reg  [63:0]  mask_r;           // Platz hat in diesem Symbol eine Zelle

    reg          pend_valid_r;
    reg  [1:0]   pend_kind_r;
    reg  [1:0]   pend_pre_r;
    reg          pend_bank_r;

    reg  [1:0]   play_kind_r;
    reg  [1:0]   play_pre_r;
    reg          play_bank_r;
    reg  [6:0]   n_r;              // Abtastwert im Symbol, 68 = ausserhalb
    reg          pb1_r;
    reg          pb2_r;

    // ------------------------------------------------------------ Auftragsannahme
    assign job_ready = (st_r == S_IDLE) && !pend_valid_r;
    assign busy      = (st_r != S_IDLE);
    assign sym_rdy   = pend_valid_r;

    wire         job_fire = job_valid && job_ready;
    wire [3:0]   jtype    = job_ent[11:8];
    wire         j_pre    = (jtype == T_S0A) || (jtype == T_S0B) || (jtype == T_S1);
    wire         j_ifft   = (jtype == T_DATA) || (jtype == T_DLCTRL) || (jtype == T_SYNCINFO) ||
                            (jtype == T_ULCTRL) || (jtype == T_RA_REQ) || (jtype == T_NUR_PILOT);
    wire [1:0]   j_kind   = !job_send ? K_ZERO : (j_pre ? K_PRE : (j_ifft ? K_IFFT : K_ZERO));
    wire [1:0]   j_pre_t  = (jtype == T_S0A) ? 2'd0 : ((jtype == T_S0B) ? 2'd1 : 2'd2);
    wire         pn_reset = job_fire && job_send && job_ent[4];

    // ------------------------------------------------------------ Zellenraster
    wire         in_cell  = (st_r == S_CELL);
    wire         in_fill  = (st_r == S_FILL);
    wire [5:0]   fill_k   = {~fi_r[5], fi_r[4:0]};               // (i + 32) % 64
    wire [5:0]   cm_bin   = in_fill ? fill_k : cell_bin;
    wire [1:0]   cm_cls;
    wire [1:0]   cm_sc;
    wire [2:0]   cm_pidx;
    wire [5:0]   cm_ndata;

    hnap_cellmap #(.S0_FILE(S0_FILE), .S1_FILE(S1_FILE)) u_cellmap (
        .ent(ent_r), .bin(cm_bin), .cls(cm_cls), .sc_type(cm_sc), .pilot_idx(cm_pidx), .ndata(cm_ndata)
    );

    wire         win      = in_cell && open_r;
    wire         cell_ok  = cell_valid && win && (kind_r == K_IFFT) && (cm_cls == C_DATA) && !mask_r[cell_bin];
    wire         fill_pil = in_fill && (cm_cls == C_PILOT);
    wire         fill_zer = in_fill && (cm_cls != C_PILOT) && !mask_r[fill_k];

    wire         pn_bit;
    hnap_mseq #(.M(8), .G(8'h8E), .A(8'h80)) u_pn (
        .clk(clk), .rst(rst), .reset(pn_reset), .advance(fill_pil), .pn_bit(pn_bit)
    );

    // ------------------------------------------------------------ IFFT
    reg                  f_v_r;
    reg  [5:0]           f_idx_r;
    reg  signed [19:0]   f_re_r;
    reg  signed [19:0]   f_im_r;
    reg                  f_start_r;
    wire                 f_busy;
    wire                 f_ov;
    wire [5:0]           f_oidx;
    wire signed [DW-1:0] f_ore;
    wire signed [DW-1:0] f_oim;
    wire                 f_done;
    wire                 f_ovf;

    hnap_fft64 #(.DW(DW), .INVERSE(1), .TWF(18), .TW_FILE(TW_FILE)) u_fft (
        .clk(clk), .rst(rst),
        .in_valid(f_v_r), .in_idx(f_idx_r),
        .in_re({{(DW-20){f_re_r[19]}}, f_re_r}), .in_im({{(DW-20){f_im_r[19]}}, f_im_r}),
        .start(f_start_r), .busy(f_busy),
        .out_valid(f_ov), .out_idx(f_oidx), .out_re(f_ore), .out_im(f_oim),
        .done(f_done), .ovf(f_ovf)
    );

    // ------------------------------------------------------------ Ausgangswandlung s27.8 -> s16
    // trunc0(v / 256) = (v + (v < 0 ? 255 : 0)) >>> 8  (Stufe 1, registriert), dann Saettigung (Stufe 2)
    wire signed [DW-1:0] c_re_b = f_ore + {{(DW-8){1'b0}}, {8{f_ore[DW-1]}}};
    wire signed [DW-1:0] c_im_b = f_oim + {{(DW-8){1'b0}}, {8{f_oim[DW-1]}}};
    reg                  p_v_r;
    reg  [5:0]           p_idx_r;
    reg  signed [DW-9:0] p_re_r;        // s19 = trunc0(x / 256)
    reg  signed [DW-9:0] p_im_r;
    wire                 ov_re = (p_re_r[DW-9:15] != {(DW-23){p_re_r[DW-9]}});
    wire                 ov_im = (p_im_r[DW-9:15] != {(DW-23){p_im_r[DW-9]}});
    wire [15:0]          s_re  = (ov_re && !compat_tx_wrap) ? {p_re_r[DW-9], {15{~p_re_r[DW-9]}}} : p_re_r[15:0];
    wire [15:0]          s_im  = (ov_im && !compat_tx_wrap) ? {p_im_r[DW-9], {15{~p_im_r[DW-9]}}} : p_im_r[15:0];

    // Symbolpuffer: 2 Baenke x 64 x {sat, I16, Q16}
    reg  [32:0] obuf [0:127];
    reg  [32:0] ob_q;
    wire [5:0]  rd_idx = n_r[5:0] + 6'd60;                        // (n + 60) % 64

    always @(posedge clk) begin
        if (p_v_r)
            obuf[{wr_bank_r, p_idx_r}] <= {ov_re | ov_im, s_re, s_im};
        if (pb1_r)
            ob_q <= obuf[{play_bank_r, rd_idx}];
    end

    wire signed [15:0] pre_i;
    wire signed [15:0] pre_q;
    hnap_preamble_rom #(.ROM_FILE(PRE_FILE)) u_pre (
        .clk(clk), .en(pb1_r), .t(play_pre_r), .n(n_r), .i(pre_i), .q(pre_q)
    );

    // ------------------------------------------------------------ Ablauf
    wire sym_go = tb_stb && sym_start;

    always @(posedge clk) begin
        if (rst) begin
            st_r         <= S_IDLE;
            ent_r        <= 12'd0;
            kind_r       <= K_ZERO;
            pre_r        <= 2'd0;
            late_r       <= 1'b0;
            open_r       <= 1'b0;
            wr_bank_r    <= 1'b0;
            fi_r         <= 6'd0;
            mask_r       <= 64'd0;
            pend_valid_r <= 1'b0;
            pend_kind_r  <= K_ZERO;
            pend_pre_r   <= 2'd0;
            pend_bank_r  <= 1'b0;
            play_kind_r  <= K_ZERO;
            play_pre_r   <= 2'd0;
            play_bank_r  <= 1'b0;
            n_r          <= 7'd68;
            pb1_r        <= 1'b0;
            pb2_r        <= 1'b0;
            tx_stb       <= 1'b0;
            tx_i         <= 16'sd0;
            tx_q         <= 16'sd0;
            tx_sat       <= 1'b0;
            tx_n         <= 7'd68;
            f_v_r        <= 1'b0;
            f_idx_r      <= 6'd0;
            f_re_r       <= 20'sd0;
            f_im_r       <= 20'sd0;
            f_start_r    <= 1'b0;
            p_v_r        <= 1'b0;
            p_idx_r      <= 6'd0;
            p_re_r       <= {(DW-8){1'b0}};
            p_im_r       <= {(DW-8){1'b0}};
            job_done     <= 1'b0;
            err_underrun <= 1'b0;
            err_cell     <= 1'b0;
            err_fft_ovf  <= 1'b0;
        end else begin
            // ---------------- Pulse
            f_v_r        <= 1'b0;
            f_start_r    <= 1'b0;
            job_done     <= 1'b0;
            err_underrun <= 1'b0;
            err_cell     <= (cell_valid && !cell_ok) || (cell_end && !win);
            err_fft_ovf  <= 1'b0;

            // ---------------- Auftrag
            case (st_r)
            S_IDLE: begin
                if (job_fire) begin
                    ent_r     <= job_ent;
                    kind_r    <= j_kind;
                    pre_r     <= j_pre_t;
                    late_r    <= 1'b0;
                    open_r    <= job_cells;
                    wr_bank_r <= ~play_bank_r;
                    mask_r    <= 64'd0;
                    fi_r      <= 6'd0;
                    st_r      <= S_CELL;
                end
            end
            S_CELL: begin
                // Zellen sofort laden; Ende mit cell_end (oder sofort ohne Zellenstrom)
                if (cell_ok) begin
                    f_v_r            <= 1'b1;
                    f_idx_r          <= cell_bin;
                    f_re_r           <= cell_i;
                    f_im_r           <= cell_q;
                    mask_r[cell_bin] <= 1'b1;
                end
                if (!open_r || cell_end) begin
                    open_r <= 1'b0;
                    st_r   <= (kind_r == K_IFFT) ? S_FILL : S_FIN;
                end
            end
            S_FILL: begin
                // Bin-Folge (i + 32) % 64: Piloten mit PN-Bit, Plaetze ohne Zelle mit 0
                if (fill_pil) begin
                    f_v_r   <= 1'b1;
                    f_idx_r <= fill_k;
                    f_re_r  <= pn_bit ? PILOT : -PILOT;
                    f_im_r  <= 20'sd0;
                end else if (fill_zer) begin
                    f_v_r   <= 1'b1;
                    f_idx_r <= fill_k;
                    f_re_r  <= 20'sd0;
                    f_im_r  <= 20'sd0;
                end
                fi_r <= fi_r + 6'd1;
                if (fi_r == 6'd63)
                    st_r <= S_START;
            end
            S_START: begin
                f_start_r <= 1'b1;
                st_r      <= S_RUN;
            end
            S_RUN: begin
                if (f_done) begin
                    err_fft_ovf <= f_ovf;
                    st_r        <= S_FIN;
                end
            end
            S_FIN: begin
                // der letzte Ausgabewert der IFFT wird in diesem Takt in den Puffer geschrieben
                job_done <= 1'b1;
                if (!late_r && !sym_go) begin
                    pend_valid_r <= 1'b1;
                    pend_kind_r  <= kind_r;
                    pend_pre_r   <= pre_r;
                    pend_bank_r  <= wr_bank_r;
                end
                st_r <= S_IDLE;
            end
            default: st_r <= S_IDLE;
            endcase

            // ---------------- Ausgangswandlung (Stufe 1; Stufe 2 schreibt den Puffer)
            p_v_r   <= f_ov;
            p_idx_r <= f_oidx;
            p_re_r  <= c_re_b[DW-1:8];
            p_im_r  <= c_im_b[DW-1:8];

            // ---------------- Ausgabe je tb_stb
            pb1_r  <= tb_stb;
            pb2_r  <= pb1_r;
            tx_stb <= pb2_r;
            if (tb_stb) begin
                if (sym_start) begin
                    n_r <= 7'd0;
                    if (pend_valid_r) begin
                        play_kind_r  <= pend_kind_r;
                        play_pre_r   <= pend_pre_r;
                        play_bank_r  <= pend_bank_r;
                        pend_valid_r <= 1'b0;
                    end else begin
                        play_kind_r <= K_ZERO;
                        if (st_r != S_IDLE) begin
                            late_r       <= 1'b1;
                            err_underrun <= 1'b1;
                        end
                    end
                end else if (n_r != 7'd68) begin
                    n_r <= n_r + 7'd1;
                end
            end
            if (pb2_r) begin
                tx_n <= n_r;
                if (n_r == 7'd68 || play_kind_r == K_ZERO) begin
                    tx_i   <= 16'sd0;
                    tx_q   <= 16'sd0;
                    tx_sat <= 1'b0;
                end else if (play_kind_r == K_IFFT) begin
                    tx_i   <= ob_q[31:16];
                    tx_q   <= ob_q[15:0];
                    tx_sat <= ob_q[32];
                end else begin
                    tx_i   <= pre_i;
                    tx_q   <= pre_q;
                    tx_sat <= 1'b0;
                end
            end
        end
    end

    wire unused_ok = &{1'b0, cm_sc, cm_pidx, cm_ndata, f_busy, c_re_b[7:0], c_im_b[7:0]};
endmodule

`default_nettype wire
