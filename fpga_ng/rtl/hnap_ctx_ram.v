// hnap_ctx_ram.v - Empfaengerkontexte (AP-26, ARCH §6.5, §5.4, §8.1 Fenster CTX)
//
// 16 Kontexte x 64 Worte x 36 bit in einem Zweitor-RAM (1 RAMB36). Kontext 0 = Suchkontext (RA der BS
// bzw. einziger Kontext des UE), 2..15 Nutzer. Zustand je Kontext = model/hnap_fxp/eq_track.py, Klasse
// Ctx (normativ, AP-M3). Wortbelegung (Wortindex idx, nicht benutzte Bits 0):
//    0..39  R[n]     {re[17:0], im[17:0]} (2 x s18), n = 0..39 <-> Bin 44..63, 0..19
//    40     THETA    [31:0] NCO-Phase (u32) fuer den Abtastwert n_ref
//    41     DTHETA   [31:0] Frequenzwort (s32)
//    42     NREF     [31:0] Abtastindex, fuer den THETA gilt ("Fensterlage")
//    43     P0       s24, vorzeichenrichtig auf 36 bit erweitert (phi', 2^24 = 2 pi)
//    44     P1       s24, vorzeichenrichtig erweitert (p1', s24-Einheiten je Traeger)
//    45     G0       [23:0] u.20 (g')
//    46     G1       s28, vorzeichenrichtig erweitert (g1', 6 Zusatzbits)
//    47     CNT      [15:0] nsym mod 2^16, [31:16] dcnt = min(nsym - last_pilot, 65535)
//    48     PILOT    [7:0] PN-Index 0..254, [8] first_pilots
//    49     REXP     s7, vorzeichenrichtig erweitert
//    50..63 frei (nach der Konfiguration 0; werden beim Binden mitkopiert)
// Der Speicherinhalt wird vom Reset nicht geloescht (nur ctx_valid); nach der Konfiguration ist er 0.
//
// Tor A  gehoert hnap_eq_track: a_en, a_we, {a_ctx, a_idx}, Leselatenz 1, bei a_we keine Aenderung
//        von a_rdata.
// Tor B  bedient nacheinander (ein Vorgang zur Zeit, Vorrang in dieser Reihenfolge):
//   r_*       Wort schreiben, Typ V ohne Gegendruck (Ergebnisstrom von hnap_chest: r_idx = n,
//             r_data = {re, im}; r_ctx = 0). Hat Vorrang vor allem: ein Takt mit r_valid haelt jeden
//             anderen Vorgang einen Takt an. idx >= 40 erreicht auch die Zustandsworte (Testzugang).
//   nco_wr_*  (VR) THETA und NREF eines Kontexts schreiben (res_theta_next des Laders, Fensterende + 1).
//   nco_rd_*  (VR) THETA, DTHETA, NREF lesen -> nco_theta/nco_dtheta/nco_nref, gueltig mit nco_rd_done
//             (ein Takt, 4 Takte nach der Annahme) und danach bis zum naechsten Lesen.
//   init_*    (VR) Kontext neu anlegen (eq_track.Ctx.__init__): THETA, DTHETA, NREF, REXP aus dem
//             Auftrag, P0 = P1 = G1 = 0, G0 = 2^20, CNT = 0, PILOT = 0; ctx_valid[ctx] = 1. R[n] bleibt
//             unberuehrt (kommt ueber r_*, Reihenfolge beliebig). 10 Takte.
//   reg_cmd   Puls ctx_cmd_stb + ctx_cmd[5:0] von hnap_axil_regs (CTX_CMD: [3:0] userid, [5:4] Befehl):
//               1 binden:   Worte 0..63 von Kontext 0 nach userid kopieren, NREF des Ziels = 0 (die
//                           Fensterlage wird nicht uebernommen, ARCH §5.4); ctx_valid[userid] =
//                           ctx_valid[0], ctx_valid[0] = 0. userid = 0: wirkungslos. 128 Takte.
//               2 loeschen: ctx_valid[userid] = 0
//               3 Suchkontext verwerfen: ctx_valid[0] = 0
//             Ein Befehl wird gemerkt, bis er ausgefuehrt ist (cmd_busy); ein weiterer Puls waehrend
//             cmd_busy geht verloren (err_cmd_ovr, ein Takt).
//   sr_*      (VR) Soft-Reset eines Kontexts: PILOT = 0 (PN-Index und first_pilots), sonst nichts
//             (ofdmframesync.c:393-397). Derselbe Schritt ist als Auftragsbit job_soft_rst in
//             hnap_eq_track vorhanden.
//   dbg_*     Lesezugriff des Fensters CTX (ARCH §8.1): dbg_req steht mit dbg_addr = {ctx[3:0],
//             idx[5:0], hi}, bis dbg_ack (ein Takt, mit dbg_rdata) kommt; hi = 0: Bits [31:0],
//             hi = 1: Bits [35:32]. Schreibzugriffe des Fensters werden genauso beantwortet und
//             aendern nichts (Fenster nur lesbar).
// Verriegelung mit hnap_eq_track: init, reg_cmd und sr beginnen nur bei eq_claim = 0
// (hnap_eq_track.ctx_claim = busy | job_valid: der Entzerrer haelt den Zustand des laufenden Symbols in
// Registern und schreibt ihn am Ende zurueck). Umgekehrt meldet lock = 1 einen laufenden
// Mehrtakt-Vorgang (Anlegen, Binden) an hnap_eq_track.hold; der Entzerrer nimmt dann keinen Auftrag an.
// r_*, nco_* und dbg_* laufen auch waehrend eq_claim; nco_rd/nco_wr/r_* fuer Worte, die der Entzerrer
// gerade selbst liest oder schreibt (DTHETA, P0..PILOT, R desselben Kontexts), muss der Aufrufer
// zeitlich trennen (im Ablauf: Laden des naechsten Fensters eines Kontexts erst nach done).
`timescale 1ns/1ps
`default_nettype none

module hnap_ctx_ram (
    input  wire         clk,
    input  wire         rst,            // synchron, aktiv 1
    // Tor A: hnap_eq_track
    input  wire         a_en,
    input  wire         a_we,
    input  wire [3:0]   a_ctx,
    input  wire [5:0]   a_idx,
    input  wire [35:0]  a_wdata,
    output reg  [35:0]  a_rdata,
    input  wire         eq_claim,       // hnap_eq_track.ctx_claim
    output wire         lock,           // an hnap_eq_track.hold
    // Wort schreiben (V): hnap_chest
    input  wire         r_valid,
    input  wire [3:0]   r_ctx,
    input  wire [5:0]   r_idx,
    input  wire [35:0]  r_data,
    // Kontext anlegen (VR)
    input  wire         init_valid,
    output wire         init_ready,
    input  wire [3:0]   init_ctx,
    input  wire signed [6:0] init_rexp,
    input  wire [31:0]  init_theta,
    input  wire [31:0]  init_dtheta,
    input  wire [31:0]  init_nref,
    // NCO-Zustand lesen (VR)
    input  wire         nco_rd_valid,
    output wire         nco_rd_ready,
    input  wire [3:0]   nco_rd_ctx,
    output reg          nco_rd_done,
    output reg  [31:0]  nco_theta,
    output reg  [31:0]  nco_dtheta,
    output reg  [31:0]  nco_nref,
    // NCO-Zustand schreiben (VR)
    input  wire         nco_wr_valid,
    output wire         nco_wr_ready,
    input  wire [3:0]   nco_wr_ctx,
    input  wire [31:0]  nco_wr_theta,
    input  wire [31:0]  nco_wr_nref,
    // CTX_CMD
    input  wire         reg_cmd_stb,
    input  wire [5:0]   reg_cmd,
    output wire         cmd_busy,
    output reg          err_cmd_ovr,
    // Soft-Reset (VR)
    input  wire         sr_valid,
    output wire         sr_ready,
    input  wire [3:0]   sr_ctx,
    // Fenster CTX (nur lesen)
    input  wire         dbg_req,
    input  wire [10:0]  dbg_addr,
    output reg          dbg_ack,
    output reg  [31:0]  dbg_rdata,
    // an hnap_usertab / hnap_axil_regs
    output reg  [15:0]  ctx_valid
);
    localparam [5:0] W_THETA  = 6'd40,
                     W_DTHETA = 6'd41,
                     W_NREF   = 6'd42,
                     W_G0     = 6'd45,
                     W_PILOT  = 6'd48,
                     W_REXP   = 6'd49;
    localparam [35:0] G0_ONE  = 36'd1048576;        // 2^20

    localparam [3:0] E_IDLE = 4'd0,
                     E_NW1  = 4'd1,     // NREF schreiben
                     E_NR1  = 4'd2,     // DTHETA lesen, THETA liegt an
                     E_NR2  = 4'd3,     // NREF lesen, DTHETA liegt an
                     E_NR3  = 4'd4,     // NREF liegt an
                     E_INIT = 4'd5,     // Worte 40..49 schreiben
                     E_BR   = 4'd6,     // binden: Quelle lesen
                     E_BW   = 4'd7,     // binden: Ziel schreiben
                     E_DBG  = 4'd8;     // Fensterwort liegt an

    reg [35:0] mem [0:1023];
    integer ii;
    initial begin
        for (ii = 0; ii < 1024; ii = ii + 1)
            mem[ii] = 36'd0;
    end

    // ------------------------------------------------------------ Tor A
    always @(posedge clk) begin
        if (a_en) begin
            if (a_we)
                mem[{a_ctx, a_idx}] <= a_wdata;
            else
                a_rdata <= mem[{a_ctx, a_idx}];
        end
    end

    // ------------------------------------------------------------ Tor B
    reg  [3:0]  st_r;
    reg  [3:0]  ctx_r;          // Kontext des laufenden Vorgangs
    reg  [5:0]  cnt_r;          // Wortzaehler (init, binden)
    reg  [31:0] ld_theta_r;     // init: THETA; nco_wr: (unbenutzt)
    reg  [31:0] ld_dtheta_r;
    reg  [31:0] ld_nref_r;      // init und nco_wr: NREF
    reg  signed [6:0] ld_rexp_r;
    reg         dbg_hi_r;
    reg         cmd_pend_r;
    reg  [5:0]  cmd_r;

    reg         b_en;
    reg         b_we;
    reg  [9:0]  b_addr;
    reg  [35:0] b_wdata;
    reg  [35:0] b_rdata;

    wire idle    = (st_r == E_IDLE) && !r_valid;
    wire sel_nw  = idle && nco_wr_valid;
    wire sel_nr  = idle && !nco_wr_valid && nco_rd_valid;
    wire lo_free = idle && !nco_wr_valid && !nco_rd_valid;
    wire sel_in  = lo_free && !eq_claim && init_valid;
    wire sel_cmd = lo_free && !eq_claim && !init_valid && cmd_pend_r;
    wire sel_sr  = lo_free && !eq_claim && !init_valid && !cmd_pend_r && sr_valid;
    wire lo_idle = lo_free && !((init_valid || cmd_pend_r || sr_valid) && !eq_claim);
    wire sel_dbg = lo_idle && dbg_req && !dbg_ack;

    wire [1:0] cmd_op   = cmd_r[5:4];
    wire [3:0] cmd_user = cmd_r[3:0];
    wire       cmd_bind = (cmd_op == 2'd1) && (cmd_user != 4'd0);

    assign nco_wr_ready = sel_nw;
    assign nco_rd_ready = sel_nr;
    assign init_ready   = sel_in;
    assign sr_ready     = sel_sr;
    assign cmd_busy     = cmd_pend_r;
    assign lock         = (st_r == E_INIT) || (st_r == E_BR) || (st_r == E_BW);

    // Wort k = 40..49 beim Anlegen
    reg [35:0] init_word;
    always @* begin
        case (cnt_r)
        W_THETA:  init_word = {4'd0, ld_theta_r};
        W_DTHETA: init_word = {4'd0, ld_dtheta_r};
        W_NREF:   init_word = {4'd0, ld_nref_r};
        W_G0:     init_word = G0_ONE;
        W_REXP:   init_word = {{29{ld_rexp_r[6]}}, ld_rexp_r};
        default:  init_word = 36'd0;        // P0, P1, G1, CNT, PILOT
        endcase
    end

    // Speicherzugriff (kombinatorisch aus dem Zustand)
    always @* begin
        b_en    = 1'b0;
        b_we    = 1'b0;
        b_addr  = {ctx_r, cnt_r};
        b_wdata = 36'd0;
        if (r_valid) begin
            b_en    = 1'b1;
            b_we    = 1'b1;
            b_addr  = {r_ctx, r_idx};
            b_wdata = r_data;
        end else begin
            case (st_r)
            E_IDLE: begin
                if (sel_nw) begin
                    b_en    = 1'b1;
                    b_we    = 1'b1;
                    b_addr  = {nco_wr_ctx, W_THETA};
                    b_wdata = {4'd0, nco_wr_theta};
                end else if (sel_nr) begin
                    b_en    = 1'b1;
                    b_addr  = {nco_rd_ctx, W_THETA};
                end else if (sel_sr) begin
                    b_en    = 1'b1;
                    b_we    = 1'b1;
                    b_addr  = {sr_ctx, W_PILOT};
                end else if (sel_dbg) begin
                    b_en    = 1'b1;
                    b_addr  = dbg_addr[10:1];
                end
            end
            E_NW1: begin
                b_en    = 1'b1;
                b_we    = 1'b1;
                b_addr  = {ctx_r, W_NREF};
                b_wdata = {4'd0, ld_nref_r};
            end
            E_NR1: begin
                b_en    = 1'b1;
                b_addr  = {ctx_r, W_DTHETA};
            end
            E_NR2: begin
                b_en    = 1'b1;
                b_addr  = {ctx_r, W_NREF};
            end
            E_INIT: begin
                b_en    = 1'b1;
                b_we    = 1'b1;
                b_wdata = init_word;
            end
            E_BR: begin
                b_en    = 1'b1;
                b_addr  = {4'd0, cnt_r};
            end
            E_BW: begin
                b_en    = 1'b1;
                b_we    = 1'b1;
                b_wdata = (cnt_r == W_NREF) ? 36'd0 : b_rdata;
            end
            default: ;
            endcase
        end
    end

    always @(posedge clk) begin
        if (b_en) begin
            if (b_we)
                mem[b_addr] <= b_wdata;
            else
                b_rdata <= mem[b_addr];
        end
    end

    always @(posedge clk) begin
        nco_rd_done <= 1'b0;
        dbg_ack     <= 1'b0;
        err_cmd_ovr <= 1'b0;

        if (!r_valid) begin
            case (st_r)
            E_IDLE: begin
                if (sel_nw) begin
                    ctx_r     <= nco_wr_ctx;
                    ld_nref_r <= nco_wr_nref;
                    st_r      <= E_NW1;
                end else if (sel_nr) begin
                    ctx_r <= nco_rd_ctx;
                    st_r  <= E_NR1;
                end else if (sel_in) begin
                    ctx_r       <= init_ctx;
                    ld_theta_r  <= init_theta;
                    ld_dtheta_r <= init_dtheta;
                    ld_nref_r   <= init_nref;
                    ld_rexp_r   <= init_rexp;
                    cnt_r       <= W_THETA;
                    st_r        <= E_INIT;
                end else if (sel_cmd) begin
                    cmd_pend_r <= 1'b0;
                    if (cmd_bind) begin
                        ctx_r <= cmd_user;
                        cnt_r <= 6'd0;
                        st_r  <= E_BR;
                    end else if (cmd_op == 2'd2) begin
                        ctx_valid[cmd_user] <= 1'b0;
                    end else if (cmd_op == 2'd3) begin
                        ctx_valid[0] <= 1'b0;
                    end
                end else if (sel_dbg) begin
                    dbg_hi_r <= dbg_addr[0];
                    st_r     <= E_DBG;
                end
            end
            E_NW1: st_r <= E_IDLE;
            E_NR1: begin
                nco_theta <= b_rdata[31:0];
                st_r      <= E_NR2;
            end
            E_NR2: begin
                nco_dtheta <= b_rdata[31:0];
                st_r       <= E_NR3;
            end
            E_NR3: begin
                nco_nref    <= b_rdata[31:0];
                nco_rd_done <= 1'b1;
                st_r        <= E_IDLE;
            end
            E_INIT: begin
                cnt_r <= cnt_r + 6'd1;
                if (cnt_r == W_REXP) begin
                    ctx_valid[ctx_r] <= 1'b1;
                    st_r             <= E_IDLE;
                end
            end
            E_BR: st_r <= E_BW;
            E_BW: begin
                cnt_r <= cnt_r + 6'd1;
                if (cnt_r == 6'd63) begin
                    ctx_valid[ctx_r] <= ctx_valid[0];
                    ctx_valid[0]     <= 1'b0;
                    st_r             <= E_IDLE;
                end else begin
                    st_r <= E_BR;
                end
            end
            E_DBG: begin
                dbg_rdata <= dbg_hi_r ? {28'd0, b_rdata[35:32]} : b_rdata[31:0];
                dbg_ack   <= 1'b1;
                st_r      <= E_IDLE;
            end
            default: st_r <= E_IDLE;
            endcase
        end

        // CTX_CMD merken (nach der Zustandsmaschine: ein neuer Puls im Takt der Ausfuehrung zaehlt)
        if (reg_cmd_stb) begin
            if (cmd_pend_r && !sel_cmd) begin
                err_cmd_ovr <= 1'b1;
            end else begin
                cmd_pend_r <= 1'b1;
                cmd_r      <= reg_cmd;
            end
        end

        if (rst) begin
            st_r        <= E_IDLE;
            cmd_pend_r  <= 1'b0;
            ctx_valid   <= 16'd0;
            nco_rd_done <= 1'b0;
            dbg_ack     <= 1'b0;
            err_cmd_ovr <= 1'b0;
        end
    end
endmodule

`default_nettype wire
