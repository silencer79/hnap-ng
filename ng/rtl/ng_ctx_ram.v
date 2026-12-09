// ng_ctx_ram.v - Kontextspeicher des NG-Empfangs: 64 Verbindungen × 32 Worte × 36 bit (27 belegt), Blockspeicher
//                2048 × 36 ohne Ausgangsregister (HNAP-NG Stufe C; Meilenstein C4 Arbeitspaket C4.6, Instanz u_ctx in
//                ng_rx_chain – der Einbau folgt im Zusammenbau)
//
// Verbindlich: ng/fpga/c4_naht.md §3.2 (Worte), §3.5 (Portliste, Ablauf, Regeln 1–7), §3.6 (Befehle), §17.1 B1, B4,
// B5, B7. Prüfstand ng/tb/ctx_ram.
//
// Worte je Verbindung (Adresse {idx[5:0], wort[4:0]}):
//   0 … 21  hg_j = {Re s18, Im s18}          (kout_we/kout_addr/kout_hg schreibt, kin_rd/kin_addr liest)
//   22      {n[3:0], dtheta[31:0]}
//   23      {m[3:0], e[3:0], cfr[23:0], 4'd0}
//   24      {tau[8:0], cfi[23:0], 3'd0}
//   25      nn[35:0]
//   26      {32'd0, nn[39:36]}
//
// Ablauf eines Auftrags (Regel 1): Ruhe → Lesen (Worte 22 … 26 der Verbindung, 5 Lesetakte + Register; mit a_ohne
// ohne Lesen, 1 Takt) → Warten (b_valid = a_valid ∧ gelesen) → Annahme (b_valid ∧ b_ready = a_ready) → läuft → Ende:
// kout_valid (danach 5 Schreibtakte der Skalare bzw. m ← 0, wenn ein Befehl die Verbindung traf), b_err im Takt nach
// der Annahme (kein Schreiben) oder ng_rst (m ← 0, wenn mit Kontext). Fällt a_valid vor der Annahme: zurück in die Ruhe.
//
// Eigene Zugriffe (ein Schritt je Takt, nie in einem Takt mit kin_rd oder kout_we, Regel 2), Vorrang bei der Auswahl:
//   Skalare schreiben > m ← 0 des Auftrags > ev_gain (UE) > alle > clr > hg_neu > NG_KTX schreiben > Lesen für den
//   Auftrag > Arbeitsregister laden (BS). Ein Befehl je Art wird festgehalten (Regel 6). Trifft ein Befehl (oder am UE
//   ev_gain) die Verbindung eines gelesenen, noch nicht angenommenen Auftrags, wird neu gelesen (Regel 3).
//
// Arbeitsregister s_*: UE – Verbindung 0, mit derselben Taktflanke wie Befehl, ev_gain, kout_valid (in der Reihenfolge
// kout_valid, ev_gain, Befehl angewandt, so gilt Befehl vor ev_gain vor kout_valid); BS – die mit c_idx gewählte
// Verbindung, aus dem Speicher geladen (Worte 22, 23), sobald s_idx ≠ c_idx ist oder sie geschrieben wurde.

`timescale 1ns/1ps
`default_nettype none

module ng_ctx_ram (
    input  wire               clk,
    input  wire               rst,
    input  wire               ng_rst,
    input  wire               rolle_ue,
    // ---- Schlitzauftrag ein (ng_rx_ctl) ---------------------------------------------------------------------
    input  wire               a_valid,
    output wire               a_ready,
    input  wire [5:0]         a_idx,
    input  wire               a_ohne,
    input  wire               a_mitteln,
    input  wire [31:0]        a_dtheta0,
    input  wire               a_vorw0,
    // ---- Auftrag weiter (ng_rx_slot) ------------------------------------------------------------------------
    output wire               b_valid,
    input  wire               b_ready,
    input  wire               b_err,
    output reg  [3:0]         ktx_n,
    output reg  [3:0]         ktx_m,
    output reg  [31:0]        ktx_dtheta,
    output reg  [3:0]         ktx_e,
    output reg  [39:0]        ktx_nn,
    output reg  signed [23:0] ktx_cfr,
    output reg  signed [23:0] ktx_cfi,
    output reg  signed [8:0]  ktx_tau,
    output reg                job_mitteln,
    // ---- Leseport hg ----------------------------------------------------------------------------------------
    input  wire               kin_rd,
    input  wire [4:0]         kin_addr,
    output wire [35:0]        kin_hg,
    // ---- Kontext aus ----------------------------------------------------------------------------------------
    input  wire               kout_we,
    input  wire [4:0]         kout_addr,
    input  wire [35:0]        kout_hg,
    input  wire               kout_valid,
    input  wire [3:0]         kout_n,
    input  wire [3:0]         kout_m,
    input  wire [31:0]        kout_dtheta,
    input  wire [3:0]         kout_e,
    input  wire [39:0]        kout_nn,
    input  wire signed [23:0] kout_cfr,
    input  wire signed [23:0] kout_cfi,
    input  wire signed [8:0]  kout_tau,
    input  wire               kout_sprung,
    // ---- UE-Gewinn, Befehle der Software, Arbeitsregister ---------------------------------------------------
    input  wire               ev_gain,
    input  wire [5:0]         c_idx,
    input  wire               c_wr,
    input  wire [31:0]        c_wdata,
    input  wire               c_clr,
    input  wire               c_hg_neu,
    input  wire               c_alle,
    output reg  [3:0]         s_n,
    output reg  [3:0]         s_m,
    output reg  [31:0]        s_dtheta,
    output reg  [5:0]         s_idx,
    output wire               cnt_neu
);

    localparam [1:0] J_RUHE = 2'd0, J_LES = 2'd1, J_WART = 2'd2, J_LAEUFT = 2'd3;
    localparam [3:0] O_NIX = 4'd0, O_SCHR = 4'd1, O_M0 = 4'd2, O_GAIN = 4'd3, O_ALLE = 4'd4, O_CLR = 4'd5,
                     O_HG = 4'd6, O_WR = 4'd7, O_LES = 4'd8, O_SLD = 4'd9;

    // UE: überall Verbindung 0
    wire [5:0]  ai = rolle_ue ? 6'd0 : a_idx;
    wire [5:0]  ci = rolle_ue ? 6'd0 : c_idx;

    // ================================================================== Speicher (RAMB36 × 2, kein Ausgangsregister)
    reg  [35:0] mem [0:2047];
    reg  [35:0] rd_q;

    reg  [1:0]  jz;                         // Lebenslauf des Auftrags
    reg  [5:0]  j_idx, run_idx;
    reg         run_ohne, run_npos, frisch, merker;
    reg  [35:0] kw0, kw1, kw2, kw3, kw4;    // Worte 22 … 26: gelesen für ktx_* bzw. zu schreiben aus kout_*
    reg  [3:0]  op;
    reg  [6:0]  st;
    reg  [5:0]  op_idx;
    reg  [31:0] op_wd;
    reg  [35:0] tmp;
    reg         lq_v;
    reg  [2:0]  lq_k;
    reg         p_schr, p_m0, p_gain, p_alle, p_clr, p_hg, p_wr, s_neu;
    reg  [5:0]  pc_idx, ph_idx, pw_idx;
    reg  [31:0] pw_data;

    // ---- Schritt der eigenen Zugriffe
    wire        stall = kin_rd | kout_we;
    wire [4:0]  w_st  = 5'd22 + {2'b00, st[2:0]};
    reg         o_re, o_we, o_adv, o_fertig;
    reg  [10:0] o_ra, o_wa;
    reg  [35:0] o_wd;

    always @* begin
        o_re = 1'b0; o_we = 1'b0; o_adv = 1'b0; o_fertig = 1'b0;
        o_ra = {op_idx, w_st}; o_wa = {op_idx, w_st}; o_wd = 36'd0;
        case (op)
            O_SCHR: begin
                o_we = !stall; o_adv = !stall; o_fertig = !stall && (st[2:0] == 3'd4);
                case (st[2:0])
                    3'd0:    o_wd = kw0;
                    3'd1:    o_wd = kw1;
                    3'd2:    o_wd = kw2;
                    3'd3:    o_wd = kw3;
                    default: o_wd = kw4;
                endcase
            end
            O_M0, O_HG: begin               // Lesen–Ändern–Schreiben von Wort 23: m ← 0
                o_ra = {op_idx, 5'd23}; o_wa = {op_idx, 5'd23}; o_wd = {4'd0, tmp[31:0]};
                case (st[1:0])
                    2'd0:    begin o_re = !stall; o_adv = !stall; end
                    2'd1:    o_adv = 1'b1;  // tmp ← Wort 23
                    default: begin o_we = !stall; o_fertig = !stall; end
                endcase
            end
            O_GAIN, O_CLR: begin            // Worte 22, 23 ← 0
                o_we = !stall; o_adv = !stall; o_fertig = !stall && st[0];
            end
            O_WR: begin                     // Wort 22 ← {1, c_wdata}
                o_wd = {4'd1, op_wd}; o_we = !stall; o_fertig = !stall;
            end
            O_ALLE: begin                   // 64 × (Wort 22, 23) ← 0
                o_wa = {st[6:1], 4'd11, st[0]};
                o_we = !stall; o_adv = !stall; o_fertig = !stall && (st == 7'd127);
            end
            O_LES: begin
                if (st < 7'd5) begin o_re = !stall; o_adv = !stall; end
                else o_fertig = 1'b1;       // Wort 26 kommt in diesem Takt
            end
            O_SLD: begin
                if (st < 7'd2) begin o_re = !stall; o_adv = !stall; end
                else o_fertig = 1'b1;
            end
            default: ;
        endcase
    end

    wire        hg_we  = kout_we && (jz == J_LAEUFT) && !run_ohne;
    wire        mem_we = hg_we | o_we;
    wire [10:0] mem_wa = hg_we ? {run_idx, kout_addr} : o_wa;
    wire [35:0] mem_wd = hg_we ? kout_hg : o_wd;
    wire        mem_re = kin_rd | o_re;
    wire [10:0] mem_ra = kin_rd ? {run_idx, kin_addr} : o_ra;

    always @(posedge clk) begin
        if (mem_we)
            mem[mem_wa] <= mem_wd;
        if (mem_re)
            rd_q <= mem[mem_ra];
    end

    assign kin_hg = rd_q;

    // ================================================================== Auftrag
    assign b_valid = a_valid && (jz == J_WART);
    wire   annahme = b_valid && b_ready;
    assign a_ready = annahme;

    wire   c_any    = c_wr | c_clr | c_hg_neu;
    wire   hit_j    = c_alle | (c_any && (ci == j_idx));       // Befehl trifft den wartenden Auftrag
    wire   gain_j   = ev_gain && rolle_ue;                    // am UE ist j_idx = 0
    wire   hit_run  = c_alle | (c_any && (ci == run_idx));
    wire   les_abbr = ((jz == J_LES) || (jz == J_WART)) &&
                      (!a_valid || ng_rst || (!annahme && !a_ohne && (hit_j || gain_j)));
    wire   ende_ok  = kout_valid && (jz == J_LAEUFT) && !ng_rst && !run_ohne;
    wire   schr_bel = p_schr || p_m0 || (op == O_SCHR) || (op == O_M0);
    wire   op_schr  = (op == O_SCHR) || (op == O_M0) || (op == O_GAIN) || (op == O_CLR) || (op == O_HG) ||
                      (op == O_WR);

    assign cnt_neu = ende_ok && ((kout_n == 4'd0 && run_npos) || kout_sprung);

    // ---- Kontext ein (kombinatorisch aus den gelesenen Worten; a_* stehen mit a_valid)
    always @* begin
        ktx_n = 4'd0; ktx_m = 4'd0; ktx_dtheta = a_dtheta0; ktx_e = 4'd0; ktx_nn = 40'd0;
        ktx_cfr = 24'sd0; ktx_cfi = 24'sd0; ktx_tau = 9'sd0; job_mitteln = 1'b0;
        if (a_vorw0) begin
            ktx_n = 4'd1; ktx_dtheta = 32'd0;
        end else if (!a_ohne) begin
            job_mitteln = a_mitteln;
            if (kw0[35:32] != 4'd0) begin
                ktx_n      = kw0[35:32];
                ktx_dtheta = kw0[31:0];
                ktx_m      = kw1[35:32];
                ktx_e      = kw1[31:28];
                ktx_cfr    = kw1[27:4];
                ktx_tau    = kw2[35:27];
                ktx_cfi    = kw2[26:3];
                ktx_nn     = {kw4[3:0], kw3};
            end
        end
    end

    // ---- Arbeitsregister am UE: kout_valid, dann ev_gain, dann Befehle (der letzte gewinnt)
    reg  [3:0]  ue_n, ue_m;
    reg  [31:0] ue_dth;
    always @* begin
        ue_n = s_n; ue_m = s_m; ue_dth = s_dtheta;
        if ((jz == J_LAEUFT) && !run_ohne && ng_rst)
            ue_m = 4'd0;
        else if (ende_ok) begin
            if (merker || hit_run) ue_m = 4'd0;
            else begin ue_n = kout_n; ue_m = kout_m; ue_dth = kout_dtheta; end
        end
        if (ev_gain) begin ue_n = 4'd0; ue_m = 4'd0; end
        if (c_alle || c_clr) begin ue_n = 4'd0; ue_m = 4'd0; end
        if (c_hg_neu) ue_m = 4'd0;
        if (c_wr) begin ue_n = 4'd1; ue_dth = c_wdata; end
    end

    // ================================================================== Ablauf
    always @(posedge clk) begin
        if (rst) begin
            jz <= J_RUHE; j_idx <= 6'd0; run_idx <= 6'd0; run_ohne <= 1'b0; run_npos <= 1'b0; frisch <= 1'b0;
            merker <= 1'b0; op <= O_NIX; st <= 7'd0; op_idx <= 6'd0; op_wd <= 32'd0; tmp <= 36'd0;
            lq_v <= 1'b0; lq_k <= 3'd0;
            kw0 <= 36'd0; kw1 <= 36'd0; kw2 <= 36'd0; kw3 <= 36'd0; kw4 <= 36'd0;
            p_schr <= 1'b0; p_m0 <= 1'b0; p_gain <= 1'b0; p_alle <= 1'b0; p_clr <= 1'b0; p_hg <= 1'b0;
            p_wr <= 1'b0; s_neu <= 1'b0; pc_idx <= 6'd0; ph_idx <= 6'd0; pw_idx <= 6'd0; pw_data <= 32'd0;
            s_n <= 4'd0; s_m <= 4'd0; s_dtheta <= 32'd0; s_idx <= 6'd0;
        end else begin
            // ---- gelesene Worte übernehmen
            lq_v <= o_re;
            lq_k <= st[2:0];
            if (lq_v) begin
                if (op == O_LES)
                    case (lq_k)
                        3'd0:    kw0 <= rd_q;
                        3'd1:    kw1 <= rd_q;
                        3'd2:    kw2 <= rd_q;
                        3'd3:    kw3 <= rd_q;
                        default: kw4 <= rd_q;
                    endcase
                if (op == O_M0 || op == O_HG || (op == O_SLD && lq_k == 3'd0))
                    tmp <= rd_q;
                if (op == O_SLD && lq_k == 3'd1) begin
                    s_n <= tmp[35:32]; s_dtheta <= tmp[31:0]; s_m <= rd_q[35:32]; s_idx <= op_idx;
                end
            end

            // ---- Schritt und Ende einer eigenen Folge
            if (o_adv)
                st <= st + 7'd1;
            if (o_fertig) begin
                op <= O_NIX;
                st <= 7'd0;
                if (op == O_LES && jz == J_LES)
                    jz <= J_WART;
                if ((op_schr && op_idx == ci) || op == O_ALLE)
                    s_neu <= 1'b1;
                if (op == O_SLD)
                    s_neu <= 1'b0;
            end

            // ---- nächste Folge wählen
            if (op == O_NIX) begin
                st <= 7'd0;
                if (p_schr)      begin op <= O_SCHR; op_idx <= run_idx; p_schr <= 1'b0; end
                else if (p_m0)   begin op <= O_M0;   op_idx <= run_idx; p_m0   <= 1'b0; end
                else if (p_gain) begin op <= O_GAIN; op_idx <= 6'd0;    p_gain <= 1'b0; end
                else if (p_alle) begin op <= O_ALLE;                    p_alle <= 1'b0; end
                else if (p_clr)  begin op <= O_CLR;  op_idx <= pc_idx;  p_clr  <= 1'b0; end
                else if (p_hg)   begin op <= O_HG;   op_idx <= ph_idx;  p_hg   <= 1'b0; end
                else if (p_wr)   begin op <= O_WR;   op_idx <= pw_idx;  op_wd  <= pw_data; p_wr <= 1'b0; end
                else if (jz == J_LES && !les_abbr)
                                 begin op <= O_LES;  op_idx <= j_idx; end
                else if (!rolle_ue && (s_neu || s_idx != ci))
                                 begin op <= O_SLD;  op_idx <= ci; end
            end

            // ---- Befehle festhalten (je Art einer, Regel 6)
            if (c_alle)                begin p_alle <= 1'b1; end
            if (c_clr)                 begin p_clr <= 1'b1; pc_idx <= ci; end
            if (c_hg_neu)              begin p_hg  <= 1'b1; ph_idx <= ci; end
            if (c_wr)                  begin p_wr  <= 1'b1; pw_idx <= ci; pw_data <= c_wdata; end
            if (ev_gain && rolle_ue)   p_gain <= 1'b1;

            // ---- Lebenslauf des Auftrags (Regel 1, 3)
            case (jz)
                J_RUHE:
                    if (a_valid && !ng_rst && !schr_bel) begin
                        j_idx <= ai;
                        jz    <= a_ohne ? J_WART : J_LES;
                    end
                J_LES, J_WART:
                    if (!a_valid || ng_rst)
                        jz <= J_RUHE;
                    else if (annahme) begin
                        jz       <= J_LAEUFT;
                        run_idx  <= j_idx;
                        run_ohne <= a_ohne;
                        run_npos <= (ktx_n != 4'd0);
                        frisch   <= 1'b1;
                        merker   <= !a_ohne && hit_j;
                    end else if (!a_ohne && (hit_j || gain_j))
                        jz <= J_LES;        // neu lesen
                default: begin              // J_LAEUFT
                    frisch <= 1'b0;
                    if (ng_rst) begin
                        jz <= J_RUHE; merker <= 1'b0;
                        if (!run_ohne) p_m0 <= 1'b1;
                    end else if (frisch && b_err) begin
                        jz <= J_RUHE; merker <= 1'b0;
                    end else if (kout_valid) begin
                        jz <= J_RUHE; merker <= 1'b0;
                        if (!run_ohne) begin
                            if (merker || hit_run)
                                p_m0 <= 1'b1;
                            else begin
                                p_schr <= 1'b1;
                                kw0 <= {kout_n, kout_dtheta};
                                kw1 <= {kout_m, kout_e, kout_cfr, 4'd0};
                                kw2 <= {kout_tau, kout_cfi, 3'd0};
                                kw3 <= kout_nn[35:0];
                                kw4 <= {32'd0, kout_nn[39:36]};
                            end
                        end
                    end else if (hit_run)
                        merker <= 1'b1;
                end
            endcase

            // ---- Lesen abbrechen (Verfall, ng_rst, Befehl auf die Verbindung)
            if (les_abbr && op == O_LES) begin
                op <= O_NIX;
                st <= 7'd0;
            end

            // ---- Arbeitsregister am UE (Verbindung 0, ohne Umweg über den Speicher)
            if (rolle_ue) begin
                s_n <= ue_n; s_m <= ue_m; s_dtheta <= ue_dth; s_idx <= 6'd0;
            end
        end
    end

endmodule

`default_nettype wire
