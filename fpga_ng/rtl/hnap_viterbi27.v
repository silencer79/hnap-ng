// hnap_viterbi27.v - Block-Viterbi K = 7, r = 1/2 und r = 3/4 (Depunktierung), AP-17
//
// Arithmetik exakt wie der libfec-Fork der Referenz (F/viterbi27_sse2.c:142-160,
// F/viterbi27_neon.c:168-199; D04 §6.5), normativ: model/hnap_fxp/viterbi.py (AP-M2).
//
//   64 Pfadmetriken u8 modulo 256, Start: alle 63, Zustand 0 = 0.
//   Zweigtabelle B_j[s] = parity((2s) & poly_j) ? 255 : 0, s = 0..31, poly = 0x6d, 0x4f.
//   je Trellis-Schritt t mit den Softbits sym0, sym1:
//       metric = (((B_0[s] ^ sym0) + (B_1[s] ^ sym1) + 1) >> 1) >> 4      (0..15)
//       mm     = 15 - metric
//       m0 = old[s] + metric ; m1 = old[s+32] + mm ; m2 = old[s] + mm ; m3 = old[s+32] + metric
//       d0 = (int8)(m0 - m1) > 0 ; new[2s]   = d0 ? m1 : m0
//       d1 = (int8)(m2 - m3) > 0 ; new[2s+1] = d1 ? m3 : m2
//       Entscheidungswort dec[t]: Bit 2s = d0, Bit 2s+1 = d1.
//   Chainback ueber den ganzen Block ab Endzustand 0: fuer nb = nbits-1 .. 0:
//       k = Bit (endstate >> 2) von dec[nb + 6] ; endstate = (endstate >> 1) | (k << 7) ;
//       out[nb >> 3] = endstate           (zuerst dekodiertes Bit im MSB von Byte 0)
//
// Depunktierung (L/src/fec/src/fec_conv_punctured.c:222-267): Matrix [1 1 0; 1 0 1], Spalte
// p = t mod 3 je Trellis-Schritt (laeuft ueber den Tail weiter), Luecke = 127. Bei r = 1/2
// werden je Schritt zwei Softbits gelesen, insgesamt 2*n_steps.
//
// Schnittstellen (ARCH §6: Valid wird durchgereicht, keine gezaehlten Latenzen):
//   Job (VR):   job_nsteps = Trellis-Schritte = 8*n + 6 (n = dekodierte Bytes, 1 <= n,
//               n_steps <= DEPTH), job_punct = 1 fuer r = 3/4.
//   Softbits:   sb_re/sb_idx fordert das Softbit Nr. sb_idx in Sendereihenfolge des Kodierers
//               an (Codebit i; der Integrator liest dafuer softbuf[tab[i]] bzw. softbuf[i]).
//               Die Antwort kommt mit sb_valid/sb_data in derselben Reihenfolge nach beliebiger
//               Latenz >= 1 Takt; je Anforderung genau eine Antwort. Es sind nie mehr als
//               2*4 Anforderungen offen (Paar-FIFO mit 4 Plaetzen, Vergabe ueber Guthaben).
//   Ausgang (VR): n Bytes in aufsteigender Reihenfolge, out_last beim letzten.
//
// Ablauf: ACS mit P Butterflies je Takt (32/P Takte je Schritt, P = 1, 2, 4, 8, 16, 32),
// danach Chainback mit 1 Bit je Takt in einen Bytepuffer (das Chainback liefert die Bytes
// rueckwaerts), danach Ausgabe mit 1 Byte je Takt.
// Takte je Block bei out_ready = 1: etwa n_steps*max(32/P, Softbit-Takte je Schritt)
// + 8n + n + Softbit-Latenz + 6; gemessen in tb/ap17/RESULT.md.
// Speicher: Entscheidungs-RAM DEPTH x 64 (Vorgabe 2304, ARCH §6.6; DEPTH <= 2048 oder 2050..4096),
// Bytepuffer 512 x 8, Paar-FIFO 4 x 16.
`timescale 1ns/1ps
`default_nettype none

module hnap_viterbi27 #(
    parameter P     = 8,        // Butterflies je Takt: 1, 2, 4, 8, 16 oder 32
    parameter DEPTH = 2304      // Tiefe des Entscheidungs-RAM = groesste Schrittzahl (<= 4096)
) (
    input  wire        clk,
    input  wire        rst,
    // Job
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [11:0] job_nsteps,
    input  wire        job_punct,
    // Softbit-Leseport
    output wire        sb_re,
    output wire [11:0] sb_idx,
    input  wire        sb_valid,
    input  wire [7:0]  sb_data,
    // dekodierte Bytes
    output wire        out_valid,
    output wire [7:0]  out_data,
    output wire        out_last,
    input  wire        out_ready,
    output wire        busy
);
    localparam [1:0] S_IDLE = 2'd0,
                     S_ACS  = 2'd1,
                     S_CB   = 2'd2,
                     S_OUT  = 2'd3;

    localparam NG = 32 / P;                 // Takte (Gruppen) je Trellis-Schritt
    localparam NG_M1 = NG - 1;
    localparam [7:0] ERASURE     = 8'd127;
    localparam [7:0] METRIC_INIT = 8'd63;
    localparam [6:0] POLY0 = 7'h6d;
    localparam [6:0] POLY1 = 7'h4f;
    localparam [2:0] FIFO_DEPTH = 3'd4;

    function integer clog2;
        input integer n;
        integer v;
        begin
            v = n - 1;
            clog2 = 0;
            while (v > 0) begin
                clog2 = clog2 + 1;
                v = v >> 1;
            end
        end
    endfunction

    // ---------------------------------------------------------------- Zweigtabelle
    wire [31:0] b0_tab;
    wire [31:0] b1_tab;
    genvar gs;
    generate
        for (gs = 0; gs < 32; gs = gs + 1) begin : g_btab
            localparam [6:0] S2 = 2 * gs;
            assign b0_tab[gs] = ^(S2 & POLY0);
            assign b1_tab[gs] = ^(S2 & POLY1);
        end
    endgenerate

    // ---------------------------------------------------------------- Register
    reg [1:0]   state;
    reg [11:0]  nsteps;
    reg         punct;

    // Softbit-Anforderung
    reg [11:0]  iss_t;          // Schritt, dessen Softbits gerade angefordert werden
    reg [11:0]  iss_k;          // naechster Softbit-Index
    reg [1:0]   iss_p;          // t mod 3
    reg         iss_ph;         // 1: zweites Softbit des Schritts
    reg [2:0]   inflight;       // angeforderte, noch nicht vom ACS abgeholte Schritte

    // Softbit-Empfang, Depunktierung
    reg [1:0]   rx_p;
    reg         rx_ph;
    reg [7:0]   rx_s0;

    // Paar-FIFO {sym1, sym0}
    reg [15:0]  pf_mem [0:3];
    reg [1:0]   pf_wr;
    reg [1:0]   pf_rd;
    reg [2:0]   pf_cnt;

    // ACS
    reg         acs_busy;
    reg [5:0]   grp;
    reg [11:0]  step_cnt;
    reg [3:0]   bm00;           // Zweigmetrik fuer (B_1, B_0) = (0, 0)
    reg [3:0]   bm01;           //                              (0, 255)
    reg [3:0]   bm10;           //                              (255, 0)
    reg [3:0]   bm11;           //                              (255, 255)
    reg [255:0] lo;             // old[0..31], naechste Gruppe in den unteren Bytes
    reg [255:0] hi;             // old[32..63]
    reg [31:0]  b0r;            // Zweigtabelle, mit den Gruppen rotiert
    reg [31:0]  b1r;

    // Chainback / Ausgabe
    reg [11:0]  cb_addr;
    reg [11:0]  cb_nb;
    reg         cb_v;
    reg [6:0]   es;             // endstate[7:1] (Bit 0 wird nie gebraucht)
    reg [8:0]   out_ptr;
    reg         out_v;
    reg [7:0]   ob_q;

    reg [7:0]   ob_mem  [0:511];

    // ---------------------------------------------------------------- Softbit-Anforderung
    wire iss_two  = ~punct | (iss_p == 2'd0);
    wire iss_go   = (state == S_ACS) && (iss_t != nsteps) && (inflight != FIFO_DEPTH);
    wire iss_step = iss_go & (iss_ph | ~iss_two);       // letztes Softbit des Schritts

    assign sb_re  = iss_go;
    assign sb_idx = iss_k;

    // ---------------------------------------------------------------- Depunktierung
    wire        rx_en   = sb_valid && (state == S_ACS);
    wire        rx_two  = ~punct | (rx_p == 2'd0);
    wire        pf_push = rx_en & (rx_ph | ~rx_two);
    wire [7:0]  pair_s0 = rx_two ? rx_s0 : ((rx_p == 2'd1) ? sb_data : ERASURE);
    wire [7:0]  pair_s1 = rx_two ? sb_data : ((rx_p == 2'd1) ? ERASURE : sb_data);

    // ---------------------------------------------------------------- Zweigmetriken
    wire [15:0] pf_head = pf_mem[pf_rd];
    wire [7:0]  h_s0  = pf_head[7:0];
    wire [7:0]  h_s1  = pf_head[15:8];
    /* verilator lint_off UNUSEDSIGNAL */               // benutzt wird (Summe >> 1) >> 4
    wire [8:0]  sum00 = {1'b0,  h_s0} + {1'b0,  h_s1} + 9'd1;
    wire [8:0]  sum01 = {1'b0, ~h_s0} + {1'b0,  h_s1} + 9'd1;
    wire [8:0]  sum10 = {1'b0,  h_s0} + {1'b0, ~h_s1} + 9'd1;
    wire [8:0]  sum11 = {1'b0, ~h_s0} + {1'b0, ~h_s1} + 9'd1;
    /* verilator lint_on UNUSEDSIGNAL */

    // ---------------------------------------------------------------- Butterflies
    wire [16*P-1:0] newv;       // Byte 2j = new[2s], Byte 2j+1 = new[2s+1]
    wire [2*P-1:0]  newd;
    genvar gj;
    generate
        for (gj = 0; gj < P; gj = gj + 1) begin : g_bf
            wire [1:0] sel = {b1r[gj], b0r[gj]};
            wire [3:0] met = (sel == 2'd0) ? bm00 :
                             (sel == 2'd1) ? bm01 :
                             (sel == 2'd2) ? bm10 : bm11;
            wire [3:0] mm  = ~met;                      // 15 - metric
            wire [7:0] a   = lo[8*gj +: 8];
            wire [7:0] b   = hi[8*gj +: 8];
            wire [7:0] m0  = a + {4'd0, met};
            wire [7:0] m1  = b + {4'd0, mm};
            wire [7:0] m2  = a + {4'd0, mm};
            wire [7:0] m3  = b + {4'd0, met};
            wire [7:0] x0  = m0 - m1;
            wire [7:0] x1  = m2 - m3;
            wire       d0  = ~x0[7] & (|x0[6:0]);       // (int8)(m0 - m1) > 0
            wire       d1  = ~x1[7] & (|x1[6:0]);
            assign newv[16*gj +: 8]     = d0 ? m1 : m0;
            assign newv[16*gj + 8 +: 8] = d1 ? m3 : m2;
            assign newd[2*gj]     = d0;
            assign newd[2*gj + 1] = d1;
        end
    endgenerate

    // Sammeln der Gruppen eines Schritts: die neuen Werte ruecken von oben nach
    wire [511:0] nq_nxt;        // nach der letzten Gruppe: new[0..63]
    wire [63:0]  dec_nxt;       // nach der letzten Gruppe: Entscheidungswort
    wire [255:0] lo_sh;
    wire [255:0] hi_sh;
    wire [31:0]  b0_rot;
    wire [31:0]  b1_rot;
    generate
        if (P == 32) begin : g_full
            assign nq_nxt  = newv;
            assign dec_nxt = newd;
            assign lo_sh   = lo;
            assign hi_sh   = hi;
            assign b0_rot  = b0r;
            assign b1_rot  = b1r;
        end else begin : g_part
            reg [511-16*P:0] nq;
            reg [63-2*P:0]   dsr;
            assign nq_nxt  = {newv, nq};
            assign dec_nxt = {newd, dsr};
            assign lo_sh   = {{(8*P){1'b0}}, lo[255:8*P]};
            assign hi_sh   = {{(8*P){1'b0}}, hi[255:8*P]};
            assign b0_rot  = {b0r[P-1:0], b0r[31:P]};
            assign b1_rot  = {b1r[P-1:0], b1r[31:P]};
            always @(posedge clk) begin
                if (acs_busy) begin
                    nq  <= nq_nxt[511:16*P];
                    dsr <= dec_nxt[63:2*P];
                end
            end
        end
    endgenerate

    wire last_grp  = (grp == NG_M1[5:0]);
    wire step_done = acs_busy & last_grp;
    wire pf_pop    = (state == S_ACS) && (pf_cnt != 3'd0) && (~acs_busy | last_grp);
    wire last_step = (step_cnt == nsteps - 12'd1);

    // ---------------------------------------------------------------- Chainback
    wire [63:0] dec_q;
    wire        cb_k    = dec_q[es[6:1]];           // Bit (endstate >> 2)
    wire [7:0]  es_nxt  = {cb_k, es};               // (endstate >> 1) | (k << 7)
    wire        cb_proc = (state == S_CB) & cb_v;
    wire        ob_we   = cb_proc && (cb_nb[2:0] == 3'd0);

    // ---------------------------------------------------------------- Ausgabe
    wire [11:0] nbits_m1  = nsteps - 12'd7;             // 8n - 1
    wire [8:0]  last_byte = nbits_m1[11:3];             // n - 1
    wire        out_fire  = out_v & out_ready;
    wire [8:0]  ob_raddr  = out_fire ? out_ptr + 9'd1 : out_ptr;

    assign job_ready = (state == S_IDLE);
    assign busy      = (state != S_IDLE);
    assign out_valid = out_v;
    assign out_data  = ob_q;
    assign out_last  = (out_ptr == last_byte);

    // ---------------------------------------------------------------- Speicher
    always @(posedge clk) begin
        if (pf_push)
            pf_mem[pf_wr] <= {pair_s1, pair_s0};
    end

    // Entscheidungs-RAM. Ab 2048 Schritten in zwei Teilen (2048 x 64 und (DEPTH-2048) x 64),
    // damit die Synthese 4 + 1 RAMB36 statt eines 4096 tiefen Speichers (7,5 RAMB36) baut.
    generate
        if (DEPTH > 2048) begin : g_dec2
            localparam TAW = clog2(DEPTH - 2048);
            reg [63:0] mem_a [0:2047];
            reg [63:0] mem_b [0:DEPTH-2049];
            reg [63:0] q_a;
            reg [63:0] q_b;
            reg        q_sel;
            always @(posedge clk) begin
                if (step_done & ~step_cnt[11])
                    mem_a[step_cnt[10:0]] <= dec_nxt;
                q_a <= mem_a[cb_addr[10:0]];
            end
            always @(posedge clk) begin
                if (step_done & step_cnt[11])
                    mem_b[step_cnt[TAW-1:0]] <= dec_nxt;
                q_b <= mem_b[cb_addr[TAW-1:0]];
            end
            always @(posedge clk)
                q_sel <= cb_addr[11];
            assign dec_q = q_sel ? q_b : q_a;
        end else begin : g_dec1
            localparam AW = clog2(DEPTH);
            reg [63:0] mem_a [0:DEPTH-1];
            reg [63:0] q_a;
            always @(posedge clk) begin
                if (step_done)
                    mem_a[step_cnt[AW-1:0]] <= dec_nxt;
                q_a <= mem_a[cb_addr[AW-1:0]];
            end
            assign dec_q = q_a;
        end
    endgenerate

    always @(posedge clk) begin
        if (ob_we)
            ob_mem[cb_nb[11:3]] <= es_nxt;
        ob_q <= ob_mem[ob_raddr];
    end

    // ---------------------------------------------------------------- Ablauf
    always @(posedge clk) begin
        if (rst) begin
            state    <= S_IDLE;
            nsteps   <= 12'd0;
            punct    <= 1'b0;
            iss_t    <= 12'd0;
            iss_k    <= 12'd0;
            iss_p    <= 2'd0;
            iss_ph   <= 1'b0;
            inflight <= 3'd0;
            rx_p     <= 2'd0;
            rx_ph    <= 1'b0;
            rx_s0    <= 8'd0;
            pf_wr    <= 2'd0;
            pf_rd    <= 2'd0;
            pf_cnt   <= 3'd0;
            acs_busy <= 1'b0;
            grp      <= 6'd0;
            step_cnt <= 12'd0;
            bm00     <= 4'd0;
            bm01     <= 4'd0;
            bm10     <= 4'd0;
            bm11     <= 4'd0;
            lo       <= 256'd0;
            hi       <= 256'd0;
            b0r      <= 32'd0;
            b1r      <= 32'd0;
            cb_addr  <= 12'd0;
            cb_nb    <= 12'd0;
            cb_v     <= 1'b0;
            es       <= 7'd0;
            out_ptr  <= 9'd0;
            out_v    <= 1'b0;
        end else begin
            case (state)
                S_IDLE: begin
                    if (job_valid) begin
                        state    <= S_ACS;
                        nsteps   <= job_nsteps;
                        punct    <= job_punct;
                        iss_t    <= 12'd0;
                        iss_k    <= 12'd0;
                        iss_p    <= 2'd0;
                        iss_ph   <= 1'b0;
                        inflight <= 3'd0;
                        rx_p     <= 2'd0;
                        rx_ph    <= 1'b0;
                        pf_wr    <= 2'd0;
                        pf_rd    <= 2'd0;
                        pf_cnt   <= 3'd0;
                        acs_busy <= 1'b0;
                        grp      <= 6'd0;
                        step_cnt <= 12'd0;
                        lo       <= {{31{METRIC_INIT}}, 8'd0};
                        hi       <= {32{METRIC_INIT}};
                        b0r      <= b0_tab;
                        b1r      <= b1_tab;
                        es       <= 7'd0;
                        cb_v     <= 1'b0;
                        out_ptr  <= 9'd0;
                        out_v    <= 1'b0;
                    end
                end

                S_ACS: begin
                    // Softbits anfordern
                    if (iss_go) begin
                        iss_k <= iss_k + 12'd1;
                        if (iss_step) begin
                            iss_ph <= 1'b0;
                            iss_t  <= iss_t + 12'd1;
                            iss_p  <= (iss_p == 2'd2) ? 2'd0 : iss_p + 2'd1;
                        end else begin
                            iss_ph <= 1'b1;
                        end
                    end
                    if (iss_step & ~pf_pop)
                        inflight <= inflight + 3'd1;
                    else if (~iss_step & pf_pop)
                        inflight <= inflight - 3'd1;

                    // Softbits annehmen, Luecken einsetzen
                    if (rx_en) begin
                        if (pf_push) begin
                            rx_ph <= 1'b0;
                            rx_p  <= (rx_p == 2'd2) ? 2'd0 : rx_p + 2'd1;
                            pf_wr <= pf_wr + 2'd1;
                        end else begin
                            rx_ph <= 1'b1;
                            rx_s0 <= sb_data;
                        end
                    end
                    if (pf_push & ~pf_pop)
                        pf_cnt <= pf_cnt + 3'd1;
                    else if (~pf_push & pf_pop)
                        pf_cnt <= pf_cnt - 3'd1;

                    // ACS
                    if (pf_pop) begin
                        pf_rd <= pf_rd + 2'd1;
                        bm00  <= sum00[8:5];
                        bm01  <= sum01[8:5];
                        bm10  <= sum10[8:5];
                        bm11  <= sum11[8:5];
                    end
                    if (acs_busy) begin
                        if (last_grp) begin
                            grp      <= 6'd0;
                            lo       <= nq_nxt[255:0];
                            hi       <= nq_nxt[511:256];
                            b0r      <= b0_tab;
                            b1r      <= b1_tab;
                            step_cnt <= step_cnt + 12'd1;
                            acs_busy <= pf_pop;
                            if (last_step) begin
                                state    <= S_CB;
                                acs_busy <= 1'b0;
                                cb_addr  <= nsteps - 12'd1;
                                cb_nb    <= nbits_m1;
                                cb_v     <= 1'b0;
                            end
                        end else begin
                            grp <= grp + 6'd1;
                            lo  <= lo_sh;
                            hi  <= hi_sh;
                            b0r <= b0_rot;
                            b1r <= b1_rot;
                        end
                    end else begin
                        acs_busy <= pf_pop;
                    end
                end

                S_CB: begin
                    cb_addr <= cb_addr - 12'd1;
                    cb_v    <= 1'b1;
                    if (cb_v) begin
                        es    <= es_nxt[7:1];
                        cb_nb <= cb_nb - 12'd1;
                        if (cb_nb == 12'd0) begin
                            state <= S_OUT;
                            cb_v  <= 1'b0;
                        end
                    end
                end

                default: begin          // S_OUT
                    out_ptr <= ob_raddr;
                    if (!out_v) begin
                        out_v <= 1'b1;
                    end else if (out_ready && out_last) begin
                        out_v <= 1'b0;
                        state <= S_IDLE;
                    end
                end
            endcase
        end
    end
endmodule

`default_nettype wire
