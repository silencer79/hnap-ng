// tb_slotctl.v - Prüfstand für ng/rtl/ng_slotctl.v (Ablaufsteuerung des NG-Empfangs, Arbeitspaket C3.7, Lauf in C3.12)
//                am ECHTEN hnap_timebase, hnap_symtab, hnap_sync, hnap_rx_ringbuf, hnap_rx_load (mit hnap_nco),
//                hnap_fft64 und hnap_cordic (fpga_ng/rtl, unverändert), beide Rollen. Verilator --binary --timing
//
// Aufbau
//   Abtaststrom  +strom= wird ab t_abs = 0 abgespielt (danach Nullen), alle cps Takte ein Wert (cps = 0: im Wechsel
//                390/391). smp_stb geht an hnap_timebase u_tb; deren tb_stb, t_abs, rx_sym_start, rx_frame/sf/sym/smp und
//                tb_restart gehen an den Prüfling, sein Epochenbefehl geht an u_tb zurück. Ein Kommando ABBR hält den
//                Strom LOST + 700 Takte an: u_tb meldet tb_lost und beginnt mit dem nächsten Abtastwert neu (tb_restart).
//   Rechenwerke  Ringpuffer u_rb, Lader u_ld, FFT u_fft und CORDIC u_cor samt ihrer Zuteilung (fremd vor eigen) sind KEIN
//                Nachbild: run_slotctl.py schneidet die Abschnitte „Lader + FFT mit Zuteilung“ und „CORDIC mit Zuteilung“
//                wörtlich aus ng/rtl/ng_rx_slot.v aus (build/inc/lader_c3.vh, cordic_c3.vh; mit SLOTCTL_RX_SLOT=<Datei>
//                aus einer anderen Fassung, C3.12: ng/stand/c2_rtl/ng_rx_slot.v), sie werden hier eingebunden.
//                Ihr Reset heißt wie dort rst und ist hier ng_rst (Neustart nach tb_restart), der Reset aller anderen
//                Teile ist rst_h.
//   Arbiter      davor wie in ng_rx_chain (Rückweg (a), ng_rx_chain.v:430-498, 527-575, 643-657; hier nachgebildet, den
//                echten schreibt C3.17): Auftragsregister k_la_* und k_cq_* mit hnap_sync als einzigem fremden
//                Auftraggeber, Besitz bis fft_done bzw. done, wartender Neustart ng_abw_r, ng_rst 4 Takte.
//   Schlitz-Nachbild S  eigener Auftraggeber am EIGENEN Laderanschluss (st, wlast_r, n0_r, dth_r – in ng_rx_slot der
//                Schlitzablauf): mit +sj_per=N alle N Abtastwerte ein Fenster mit FFT (937 Takte), 4 Takte nach dem
//                Abtastwert. Die Aufträge von hnap_sync gehen vor und warten höchstens auf den laufenden.
//   CORDIC-Nachbild R  mit +cq_stoer=1 eigene Vektoraufträge zu Zufallszeiten (Kennung T_REF).
//   hnap_sync    u_sync am Prüfling (sy_start … sy_stop) und an den Rechenwerken. Mit +ersatz=1 kommen sy_acq, sy_acq_n,
//                sy_cfo, sy_rssi_e, sy_active, sy_ev_* statt von u_sync vom Kommandotreiber (Vektorfälle von
//                ng/sim/sync_ablauf.py): sy_active steigt zwei Takte nach sy_start und fällt mit AKQ, ENDE oder zwei
//                Takte nach sy_stop; sy_acq_n/sy_cfo/sy_rssi_e gelten nur im Takt von sy_acq; sy_ev_reset steht nach
//                S1F bis zum nächsten Ereignis (wie hnap_sync.v:828, 886).
//   Zeitraffer   +raffer=1: tb_stb, t_abs, rx_sym_start, rx_frame/sf/sym/smp und ng_abbruch des Prüflings kommen vom
//                Kommando TICK statt von u_tb (Abtastwerte ohne Besonderheit entfallen; t_abs beliebig, auch über 2^32).
//                Für den Lauf der Vektorfälle in Sekunden, die Überläufe der Abtastnummer und die Mutanten.
// Kommandos (+cmd=, je Kommando CW = 8 Worte zu 64 bit, eine Hexzahl je Zeile): 0 Art, 1 t, 2 Takte nach tb_stb, 3 … 6 a0 … a3
//   Art 0 LAUF  | 1 AKQ a0 = s, a1 = cfo, a2 = E | 2 ENDE | 3 DET | 4 S1F | 5 NEU | 6 RXEN a0 | 7 REG a0 = halt, a1 = fenster,
//   a2 = ra_vorw | 8 KTX a0 = n, a1 = Δθ | 9 ABBR | 10 TICK (nur Zeitraffer) a0 = t_abs (48 bit), a1 = {ng_abbruch,
//   rx_sym_start}, a2 = rx_frame, a3 = {rx_sf[15:13], rx_sym[12:7], rx_smp[6:0]}
//   Ohne Zeitraffer wartet jedes Kommando auf den Abtastwert t_abs[31:0] = t (nach ABBR in der neuen Zählung); sein
//   Puls liegt „Takte nach tb_stb“ + 2 Takte nach tb_stb am Prüfling (frühestens; mehrere Kommandos desselben
//   Abtastwerts folgen einander im Abstand SETTLE + 6). Danach SETTLE + 4 Takte Ruhe (Zustandszeile). Liegt t schon
//   zurück, meldet die Mitschrift PROT „verpasst“ und führt das Kommando sofort aus. Im Zeitraffer der Reihe nach.
// Mitschrift (+aus=; cyc = Stand des Taktzählers an der steigenden Flanke, an der der Wert anliegt; t = t_abs[31:0] des
//   Prüflings in diesem Takt):
//   I nr art cyc t …     Stimulus am Eingang des Prüflings, in der Reihenfolge des Eintreffens (nr ab 0):
//                        LAUF | AKQ s cfo e cyc_s (cyc_s = Takt von tb_stb des Abtastwerts s, −1 unbekannt) | ENDE | DET |
//                        S1F | NEU | RXEN v | REG halt fenster ra_vorw | KTX n dtheta | ABBR
//   Z nr gestoert cyc zustand synced synced_once frei dt dt_abgel letzte sync_st sync_t sync_e sync_cfo sync_cfo_roh
//                        n_akq n_frei n_abgel n_verlust n_det n_s1fehl   Register SETTLE Takte nach dem Stimulus nr;
//                        gestoert = 1: dazwischen kam ein weiterer Stimulus oder ein tb_stb (nicht vergleichen)
//   E SYM cyc t basis rahmen sf sym dcyc | E START cyc t start_n lim_en lim_n filt_en cfo_prev dcyc | E STOP cyc t |
//   E EPO cyc t epoch_t | E RA cyc t n0 rahmen timing cfo | E AKQ cyc t | E GEW cyc t | E VERL cyc t | E ZAEHL cyc t i
//                        (dcyc = Takte seit dem letzten tb_stb)
//   J cyc t gross        tb_stb mit rx_jump von u_tb (erster Abtastwert mit neuer Epoche)
//   PROT text            Protokollfehler (zählt in der Summenzeile): st_sf/st_sym ungleich cur_sf/cur_sym, st_valid nicht
//                        einen Takt nach st_req oder st_ent ungleich dem Tafeleintrag, doppeltes Symbolereignis (derselbe
//                        Rahmen, sf, sym wie das vorige ohne ev_gain, ev_loss, rx_en = 0 oder Abbruch dazwischen),
//                        epoch_err der Zeitbasis, Überlauf der FFT, ungültiges Fenster eines eigenen Laderauftrags,
//                        Kommando verpasst, ENDE ohne laufende Suche des Ersatzes, Zeitgrenze +maxtakte
// Summenzeile (+sum=): NG_TB_SIM PASS|FAIL kmd=… stim=… sym=… prot=… wd=… sjobs=… sj_aus=… sj_wmax=… cjobs=… cant=…
//   ldw_max=… winerr=… rest=… takte=…  (sj_wmax = längste Wartezeit eines eigenen Laderauftrags, ldw_max = längste
//   Wartezeit eines Laderauftrags von hnap_sync vom Anbieten bis zur Annahme im Lader, winerr = Pulse win_err von
//   hnap_sync, rest = Neustarts ng_rst)
`timescale 1ns/1ps
`default_nettype none

module tb_slotctl;
    parameter         SIN_FILE    = "sin1024.hex";      // fpga_ng/rtl/rom (hnap_nco im Lader)
    parameter         TW_FILE     = "twiddle64.hex";    // fpga_ng/rtl/rom (hnap_fft64)
    parameter         S0_FILE     = "s0_sign.hex";      // fpga_ng/rtl/rom (hnap_sync)
    parameter         S1_FILE     = "s1_sign.hex";
    parameter         W_FILE      = "s0_weight.hex";
    parameter         SYMTAB_FILE = "symtab_ng3.hex";   // ng/rtl/rom (hnap_symtab)
    parameter integer MAXSTROM    = 524288;
    parameter integer MAXCMD      = 65536;
    parameter integer CW          = 8;
    parameter integer LOST        = 4096;               // LOST_CLKS der Zeitbasis
    parameter integer SETTLE      = 16;                 // Takte vom Stimulus bis zur Zustandszeile

    reg clk;
    reg rst_h;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [31:0]   strom [0:MAXSTROM-1];
    reg [63:0]   cmdm  [0:MAXCMD*CW-1];
    reg [11:0]   stab  [0:255];
    reg [1023:0] f_strom, f_cmd, f_aus, f_sum;
    integer      nstrom, ncmd, cps, seed, sj_per, cq_stoer, maxtakte, fd;
    reg          ersatz_r, raffer_r, rolle_r, k_rx_en0;
    reg  [11:0]  k_ng_sync0;
    reg  [15:0]  k_rx_off;
    reg  [3:0]   k_ktx_n0;
    reg  [31:0]  k_ktx_d0;
    reg  [20:0]  thr_det_r, thr_sync_r;
    integer      cyc;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    always @(posedge clk) begin
        if (rst_h)
            cyc <= 0;
        else
            cyc <= cyc + 1;
    end

    // ================================================================== Abtaststrom
    reg                smp_stb;
    reg  signed [15:0] rx_i, rx_q;
    integer            fi, cps_cnt, pause_cnt;
    reg                alt;
    reg                k_pause_p;           // vom Kommandotreiber: Strom anhalten (ABBR)

    always @(posedge clk) begin
        if (rst_h) begin
            smp_stb   <= 1'b0;
            rx_i      <= 16'sd0;
            rx_q      <= 16'sd0;
            fi        = 0;
            cps_cnt   = 150;                // die Zeitbasis rechnet erst ihre Versätze (rdy_r)
            pause_cnt = 0;
            alt       = 1'b0;
        end else begin
            smp_stb <= 1'b0;
            if (k_pause_p) begin
                pause_cnt = LOST + 700;
            end else if (pause_cnt != 0) begin
                pause_cnt = pause_cnt - 1;
            end else if (!raffer_r) begin
                if (cps_cnt == 0) begin
                    smp_stb <= 1'b1;
                    if (fi < nstrom) begin
                        rx_i <= $signed(strom[fi][31:16]);
                        rx_q <= $signed(strom[fi][15:0]);
                    end else begin
                        rx_i <= 16'sd0;
                        rx_q <= 16'sd0;
                    end
                    fi      = fi + 1;
                    cps_cnt = ((cps != 0) ? cps : (alt ? 391 : 390)) - 1;
                    alt     = ~alt;
                end else begin
                    cps_cnt = cps_cnt - 1;
                end
            end
        end
    end

    // ================================================================== Zeitbasis (echt)
    wire        tb_stb, tb_valid, rx_sym_start, rx_jump, rx_jump_big, tb_restart, tb_lost, epoch_err;
    wire [47:0] t_abs;
    wire [15:0] rx_frame;
    wire [2:0]  rx_sf;
    wire [5:0]  rx_sym;
    wire [6:0]  rx_smp;
    wire        epoch_stb;
    wire [47:0] epoch_t;

    /* verilator lint_off PINCONNECTEMPTY */
    hnap_timebase #(.LOST_CLKS(LOST)) u_tb (
        .clk(clk), .rst(rst_h), .smp_stb(smp_stb),
        .run(1'b1), .role_tx(rolle_r), .role_rx(rolle_r), .rx_offset_smp(k_rx_off), .ul_offset_smp(16'd0),
        .timing_advance(13'd0), .ptt_lead(12'd0), .sched_sym(6'd50), .latch_lead(4'd2), .smp_tick_n(13'd0),
        .epoch_stb(epoch_stb), .epoch_t(epoch_t), .tx_idle(1'b1), .tx_quiet(1'b1),
        .tb_stb(tb_stb), .tb_valid(tb_valid), .t_abs(t_abs),
        .tx_frame(), .tx_sf(), .tx_sym(), .tx_smp(),
        .rx_frame(rx_frame), .rx_sf(rx_sf), .rx_sym(rx_sym), .rx_smp(rx_smp),
        .pt_frame(), .pt_sf(), .pt_sym(), .pt_smp(), .lt_frame(), .lt_sf(), .lt_sym(), .lt_smp(),
        .tb_tx(), .tb_rx(),
        .tx_sym_start(), .rx_sym_start(rx_sym_start), .rx_sym_end(), .pt_sym_start(), .lt_sym_start(),
        .sf_tick(), .resync_arm(), .ra_window(), .smp_tick(), .tx_jump(), .tx_jump_big(),
        .rx_jump(rx_jump), .rx_jump_big(rx_jump_big), .pt_jump_big(), .lt_jump_big(), .tb_restart(tb_restart),
        .tb_lost(tb_lost), .epoch_valid(), .epoch_err(epoch_err), .tx_pend(), .cfg_upd()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // Zeitlinie am Prüfling: echt oder Zeitraffer (Kommando TICK)
    reg         z_stb_r, z_sym_r, z_abbr_r;
    reg  [47:0] z_t_r;
    reg  [15:0] z_frame_r;
    reg  [2:0]  z_sf_r;
    reg  [5:0]  z_symn_r;
    reg  [6:0]  z_smp_r;
    wire        d_tb_stb  = raffer_r ? z_stb_r   : tb_stb;
    wire [47:0] d_t_abs   = raffer_r ? z_t_r     : t_abs;
    wire        d_sym_st  = raffer_r ? z_sym_r   : rx_sym_start;
    wire [15:0] d_frame   = raffer_r ? z_frame_r : rx_frame;
    wire [2:0]  d_sf      = raffer_r ? z_sf_r    : rx_sf;
    wire [5:0]  d_sym     = raffer_r ? z_symn_r  : rx_sym;
    wire [6:0]  d_smp     = raffer_r ? z_smp_r   : rx_smp;
    wire        d_abbruch = raffer_r ? z_abbr_r  : tb_restart;

    // Schreibstand wie das Register rb_t_wr von ng_rx_chain (ng_rx_chain.v:389-395): nach rst 0, mit tb_stb t_abs + 1
    reg  [31:0] ch_t_wr;
    always @(posedge clk) begin
        if (rst_h)
            ch_t_wr <= 32'd0;
        else if (d_tb_stb)
            ch_t_wr <= d_t_abs[31:0] + 32'd1;
    end

    // ================================================================== Neustart der Rechenwerke (wie ng_rx_chain)
    reg         ng_rst;             // Reset von Ringpuffer, Lader, FFT, CORDIC (in ng_rx_chain: Reset von u_ngs)
    reg         ng_abw_r;           // Neustart verlangt, wartet auf das Ende fremder Aufträge
    reg  [2:0]  ng_rst_sr;
    wire        rst = ng_rst;       // Name der ausgeschnittenen Abschnitte

    // ================================================================== Ringpuffer, Lader, FFT, Laderanschluss
    // Namen wie in ng_rx_slot.v, damit die wörtlichen Ausschnitte passen; st, wlast_r, n0_r, dth_r sind dort Zustand
    // und Auftragsfelder des Schlitzablaufs (eigene Aufträge i_ld_valid), hier treibt sie das Schlitz-Nachbild S.
    localparam [3:0]   S_RAWJ = 4'd2, S_F0J = 4'd5, S_SYJ = 4'd8;
    reg  [3:0]         st;
    reg  [31:0]        wlast_r, n0_r, dth_r;
    wire [7:0]         rb_addr;
    wire signed [15:0] rb_i, rb_q;
    wire [31:0]        rb_t_wr;
    wire               x_ld_valid, x_ld_fft, x_ld_norm, x_ld_mix_en, x_ld_from_en;
    wire [31:0]        x_ld_end, x_ld_mix_from, x_ld_nref, x_ld_theta, x_ld_dtheta;
    wire               x_ld_ready, x_ld_done, x_fft_done, x_raw_valid, x_fft_valid;
    wire [5:0]         lo_idx, fft_idx;
    wire signed [23:0] lo_re, lo_im, fft_re, fft_im;
    wire [37:0]        ld_res_energy;
    wire [3:0]         ld_res_exp;
    wire               ld_res_ok;
    wire [31:0]        ld_res_theta_next;

    hnap_rx_ringbuf #(.TW(32)) u_rb (
        .clk(clk), .rst(rst), .smp_stb(tb_stb), .t_abs(t_abs[31:0]), .in_i(rx_i), .in_q(rx_q),
        .rd_addr(rb_addr), .rd_i(rb_i), .rd_q(rb_q), .t_wr(rb_t_wr)
    );

    // wörtlich aus ng/rtl/ng_rx_slot.v: Zuteilung (ls_x_r, own_*), hnap_rx_load u_ld, hnap_fft64 u_fft
`include "lader_c3.vh"

    // ================================================================== CORDIC-Anschluss
    localparam TAGW = 4;
    localparam [TAGW-1:0] T_REF = 4'd3, T_EQ = 4'd4;
    wire               x_cq_valid, x_cq_mode, x_cq_ready, x_ca_valid, x_ca_ready;
    wire signed [23:0] x_cq_x, x_cq_y;
    wire signed [17:0] x_cq_angle;
    wire [3:0]         x_cq_tag;
    wire               cor_out_mode, cor_out_zero;
    wire [3:0]         cor_out_tag;
    wire signed [17:0] cor_out_phase;
    wire [24:0]        cor_out_mag;
    wire [27:0]        cor_out_mag_m;
    wire [4:0]         cor_out_exp;
    wire signed [24:0] cor_out_xr, cor_out_yr;

    // wörtlich aus ng/rtl/ng_rx_slot.v: Zuteilung (cs_*), Antwortregister, hnap_cordic u_cor
`include "cordic_c3.vh"

    // ================================================================== Arbiter wie ng_rx_chain: Lader
    wire        s_ld_valid, s_ld_fft, s_ld_norm, s_ld_mix_en, s_ld_from_en;
    wire [31:0] s_ld_end, s_ld_mix_from, s_ld_nref, s_ld_theta, s_ld_dtheta;
    reg         k_la_v_r;           // Auftragsregister belegt (Anforderung an x_ld_valid)
    reg         k_la_fft_r, k_la_norm_r, k_la_mix_r, k_la_from_r;
    reg  [31:0] k_la_end_r, k_la_mfrom_r, k_la_nref_r, k_la_theta_r, k_la_dth_r;
    reg         k_own_v_r;          // Lader/FFT gehören hnap_sync
    reg         k_own_fft_r;
    wire        k_ld_ready = !k_la_v_r && !k_own_v_r && !ng_abw_r;
    wire        k_la_set   = s_ld_valid && k_ld_ready;
    wire        k_ld_fire  = x_ld_valid && x_ld_ready;

    assign x_ld_valid    = k_la_v_r && !ng_rst;
    assign x_ld_end      = k_la_end_r;
    assign x_ld_fft      = k_la_fft_r;
    assign x_ld_norm     = k_la_norm_r;
    assign x_ld_mix_en   = k_la_mix_r;
    assign x_ld_from_en  = k_la_from_r;
    assign x_ld_mix_from = k_la_mfrom_r;
    assign x_ld_nref     = k_la_nref_r;
    assign x_ld_theta    = k_la_theta_r;
    assign x_ld_dtheta   = k_la_dth_r;

    always @(posedge clk) begin
        if (!k_la_v_r) begin                // Datenfelder laufen mit, solange das Register leer ist
            k_la_end_r   <= s_ld_end;
            k_la_fft_r   <= s_ld_fft;
            k_la_norm_r  <= s_ld_norm;
            k_la_mix_r   <= s_ld_mix_en;
            k_la_from_r  <= s_ld_from_en;
            k_la_mfrom_r <= s_ld_mix_from;
            k_la_nref_r  <= s_ld_nref;
            k_la_theta_r <= s_ld_theta;
            k_la_dth_r   <= s_ld_dtheta;
        end
    end

    always @(posedge clk) begin
        if (rst_h) begin
            k_la_v_r    <= 1'b0;
            k_own_v_r   <= 1'b0;
            k_own_fft_r <= 1'b0;
        end else begin
            if (k_la_set)
                k_la_v_r <= 1'b1;
            else if (k_ld_fire)
                k_la_v_r <= 1'b0;
            if (k_ld_fire) begin
                k_own_v_r   <= 1'b1;
                k_own_fft_r <= k_la_fft_r;
            end else if (k_own_v_r && (k_own_fft_r ? x_fft_done : x_ld_done)) begin
                k_own_v_r   <= 1'b0;
            end
        end
    end

    // ================================================================== Arbiter wie ng_rx_chain: CORDIC
    wire               s_cin_v, s_cin_mode, s_cout_r;
    wire signed [23:0] s_cin_x, s_cin_y;
    wire signed [17:0] s_cin_ang;
    wire [3:0]         s_cin_tag;
    reg                k_cq_v_r;    // Auftragsregister belegt
    reg                k_cq_lf_r;   // ein Auftrag von hnap_sync läuft im CORDIC (bis zur Abnahme der Antwort)
    reg                k_cq_mode_r;
    reg  signed [23:0] k_cq_x_r, k_cq_y_r;
    reg  signed [17:0] k_cq_ang_r;
    reg  [3:0]         k_cq_tag_r;
    wire               k_cor_rdy = !k_cq_v_r && !k_cq_lf_r && !ng_abw_r;
    wire               s_cin_r   = k_cor_rdy && s_cin_v;
    wire               s_cout_v  = x_ca_valid && (cor_out_tag == 4'd0);
    wire               k_cq_fire = x_cq_valid && x_cq_ready;

    assign x_ca_ready = (cor_out_tag == 4'd0) ? s_cout_r : 1'b1;    // unbekannte Kennung wird verworfen
    assign x_cq_valid = k_cq_v_r && !ng_rst;
    assign x_cq_mode  = k_cq_mode_r;
    assign x_cq_x     = k_cq_x_r;
    assign x_cq_y     = k_cq_y_r;
    assign x_cq_angle = k_cq_ang_r;
    assign x_cq_tag   = k_cq_tag_r;

    always @(posedge clk) begin
        if (!k_cq_v_r) begin
            k_cq_mode_r <= s_cin_mode;
            k_cq_x_r    <= s_cin_x;
            k_cq_y_r    <= s_cin_y;
            k_cq_ang_r  <= s_cin_ang;
            k_cq_tag_r  <= s_cin_tag;
        end
    end

    always @(posedge clk) begin
        if (rst_h) begin
            k_cq_v_r  <= 1'b0;
            k_cq_lf_r <= 1'b0;
        end else begin
            if (s_cin_r)
                k_cq_v_r <= 1'b1;
            else if (k_cq_fire)
                k_cq_v_r <= 1'b0;
            if (k_cq_fire)
                k_cq_lf_r <= 1'b1;
            else if (x_ca_valid && x_ca_ready)
                k_cq_lf_r <= 1'b0;
        end
    end

    // Neustart: ng_rst einen Takt nach tb_restart, 4 Takte lang; steht oder läuft ein Auftrag von hnap_sync, wartet er
    wire xw_bel    = k_la_v_r | k_own_v_r | k_cq_v_r | k_cq_lf_r;
    wire ng_abb    = tb_restart | ng_abw_r;
    wire ng_abb_go = ng_abb && !xw_bel;
    integer n_rest;
    always @(posedge clk) begin
        if (rst_h) begin
            ng_rst_sr <= 3'd0;
            ng_rst    <= 1'b1;
            ng_abw_r  <= 1'b0;
            n_rest    = 0;
        end else begin
            ng_abw_r  <= ng_abb && xw_bel;
            ng_rst_sr <= {ng_rst_sr[1:0], ng_abb_go};
            ng_rst    <= ng_abb_go | (|ng_rst_sr);
            if (ng_abb_go)
                n_rest = n_rest + 1;
        end
    end

    // ================================================================== Schlitz-Nachbild S (eigener Laderanschluss)
    integer     sj_ph, sj_cnt, sj_dl, sj_warm, sj_n, sj_aus, sj_treq, sj_wmax;
    reg         sj_bad_p;           // Puls: Fenster eines eigenen Auftrags ungültig (res_ok = 0)
    reg  [31:0] sj_t_r;
    always @(posedge clk) begin
        sj_bad_p <= 1'b0;
        if (rst_h) begin
            st      <= 4'd0;
            wlast_r <= 32'd0;
            n0_r    <= 32'd0;
            dth_r   <= 32'd0;
            sj_t_r  <= 32'd0;
            sj_ph = 0; sj_cnt = 0; sj_dl = 0; sj_warm = 0; sj_n = 0; sj_aus = 0; sj_treq = 0; sj_wmax = 0;
        end else if (rst) begin             // Rechenwerke im Reset: angefangenen Auftrag vergessen
            st      <= 4'd0;
            sj_ph   = 0;
            sj_dl   = 0;
            sj_warm = 0;
        end else begin
            if (tb_stb) begin
                if (sj_warm < 64)
                    sj_warm = sj_warm + 1;
                if ((sj_per != 0) && (sj_warm >= 64)) begin
                    if (sj_cnt == 0) begin
                        sj_cnt = sj_per - 1;
                        sj_dl  = 4;
                        sj_t_r <= t_abs[31:0];
                    end else begin
                        sj_cnt = sj_cnt - 1;
                    end
                end
            end else if (sj_dl != 0) begin
                sj_dl = sj_dl - 1;
                if (sj_dl == 0) begin
                    if (sj_ph == 0) begin
                        st      <= S_SYJ;
                        wlast_r <= sj_t_r;
                        n0_r    <= sj_t_r - 32'd65;
                        dth_r   <= 32'h0012_3457;
                        sj_treq = cyc;
                        sj_ph   = 1;
                    end else begin
                        sj_aus = sj_aus + 1;    // der vorige eigene Auftrag läuft noch
                    end
                end
            end
            if (sj_ph == 1) begin
                if (i_ld_fire) begin
                    st <= 4'd0;
                    if (cyc - sj_treq > sj_wmax)
                        sj_wmax = cyc - sj_treq;
                    sj_ph = 2;
                end
            end else if (sj_ph == 2) begin
                if (i_ld_done && !ld_res_ok)
                    sj_bad_p <= 1'b1;
                if (i_fft_done) begin
                    sj_n  = sj_n + 1;
                    sj_ph = 0;
                end
            end
        end
    end

    // ================================================================== CORDIC-Nachbild R (eigener Anschluss r_cq_*)
    reg                r_v_r;
    reg  signed [23:0] r_x_r, r_y_r;
    reg  [31:0]        rr;
    integer            r_gap, r_nreq, r_nans;
    assign r_cq_valid = r_v_r;
    assign r_cq_mode  = 1'b0;
    assign r_cq_x     = r_x_r;
    assign r_cq_y     = r_y_r;
    assign r_cq_angle = 18'sd0;
    assign r_ca_ready = 1'b1;
    assign e_cq_valid = 1'b0;
    assign e_cq_mode  = 1'b0;
    assign e_cq_x     = 24'sd0;
    assign e_cq_y     = 24'sd0;
    assign e_cq_angle = 18'sd0;
    assign e_ca_ready = 1'b1;
    always @(posedge clk) begin
        if (rst_h) begin
            r_v_r <= 1'b0;
            r_x_r <= 24'sd0;
            r_y_r <= 24'sd0;
            rr    <= 32'h1357_9BDF ^ seed;
            r_gap = 500; r_nreq = 0; r_nans = 0;
        end else if (rst) begin
            r_v_r <= 1'b0;
            r_gap = 500;
        end else begin
            rr <= xs(rr);
            if (r_v_r && r_cq_ready) begin
                r_v_r  <= 1'b0;
                r_nreq = r_nreq + 1;
            end else if (!r_v_r && (cq_stoer != 0) && (r_gap == 0)) begin
                r_v_r <= 1'b1;
                r_x_r <= $signed(rr[23:0]);
                r_y_r <= $signed({rr[7:0], rr[31:16]});
                r_gap = 150 + (rr[26:16] % 600);
            end else if (r_gap != 0) begin
                r_gap = r_gap - 1;
            end
            if (r_ca_valid)
                r_nans = r_nans + 1;
        end
    end

    // ================================================================== hnap_sync (echt) und Ersatz
    wire        sy_start, sy_lim_en, sy_cfo_filt_en, sy_stop;
    wire [31:0] sy_start_n, sy_lim_n, sy_cfo_prev;
    wire        hs_acq, hs_active, hs_busy, hs_win_err, hs_ev_valid, hs_ev_reset;
    wire [31:0] hs_acq_n, hs_cfo;
    wire [37:0] hs_rssi_e;
    wire [2:0]  hs_ev_kind;

    /* verilator lint_off PINCONNECTEMPTY */
    hnap_sync #(.TAGW(TAGW), .COR_TAG(0), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .W_FILE(W_FILE)) u_sync (
        .clk(clk), .rst(rst_h),
        .start(sy_start), .start_n(sy_start_n), .lim_en(sy_lim_en), .lim_n(sy_lim_n), .cfo_filt_en(sy_cfo_filt_en),
        .cfo_prev(sy_cfo_prev), .stop(sy_stop), .thr_det(thr_det_r), .thr_sync(thr_sync_r),
        .rb_t_wr(ch_t_wr),
        .ld_job_valid(s_ld_valid), .ld_job_ready(s_ld_valid && k_ld_ready), .ld_job_end(s_ld_end),
        .ld_job_fft(s_ld_fft), .ld_job_norm(s_ld_norm), .ld_job_mix_en(s_ld_mix_en),
        .ld_job_from_en(s_ld_from_en), .ld_job_mix_from(s_ld_mix_from), .ld_job_nref(s_ld_nref),
        .ld_job_theta(s_ld_theta), .ld_job_dtheta(s_ld_dtheta),
        .ld_done(x_ld_done && k_own_v_r), .ld_res_energy(ld_res_energy), .ld_res_exp(ld_res_exp),
        .ld_res_ok(ld_res_ok), .ld_res_theta_next(ld_res_theta_next),
        .ld_raw_valid(x_raw_valid && k_own_v_r), .ld_out_idx(lo_idx), .ld_out_re(lo_re), .ld_out_im(lo_im),
        .fft_out_valid(x_fft_valid && k_own_v_r), .fft_out_idx(fft_idx), .fft_out_re(fft_re), .fft_out_im(fft_im),
        .fft_done(x_fft_done && k_own_v_r),
        .cor_in_valid(s_cin_v), .cor_in_ready(s_cin_r), .cor_in_mode(s_cin_mode), .cor_in_x(s_cin_x),
        .cor_in_y(s_cin_y), .cor_in_angle(s_cin_ang), .cor_in_tag(s_cin_tag),
        .cor_out_valid(s_cout_v), .cor_out_ready(s_cout_r), .cor_out_phase(cor_out_phase),
        .cor_out_mag_m(cor_out_mag_m), .cor_out_exp(cor_out_exp), .cor_out_zero(cor_out_zero),
        .acq(hs_acq), .acq_n(hs_acq_n), .cfo(hs_cfo), .cfo_coarse(), .rssi_e(hs_rssi_e),
        .acq_theta(), .acq_exp(),
        .x_rd_addr(6'd0), .x_rd_re(), .x_rd_im(),
        .state(), .tries(), .active(hs_active), .busy(hs_busy), .win_err(hs_win_err),
        .ev_valid(hs_ev_valid), .ev_kind(hs_ev_kind), .ev_n(), .ev_mr(), .ev_mi(), .ev_x(), .ev_phase(), .ev_e(),
        .ev_energy(), .ev_acq(), .ev_reset(hs_ev_reset), .ev_try(), .ev_dtau(), .ev_timer(), .ev_phase_cfo(),
        .ev_dtheta()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    // Ersatz für die Ausgänge von hnap_sync (Kommandotreiber)
    reg         e_acq_r, e_act_r, e_evv_r, e_evr_r;
    reg  [31:0] e_acq_n_r, e_cfo_r;
    reg  [37:0] e_e_r;
    reg  [2:0]  e_evk_r;
    wire        sy_acq      = ersatz_r ? e_acq_r   : hs_acq;
    wire [31:0] sy_acq_n    = ersatz_r ? e_acq_n_r : hs_acq_n;
    wire [31:0] sy_cfo      = ersatz_r ? e_cfo_r   : hs_cfo;
    wire [37:0] sy_rssi_e   = ersatz_r ? e_e_r     : hs_rssi_e;
    wire        sy_active   = ersatz_r ? e_act_r   : hs_active;
    wire        sy_ev_valid = ersatz_r ? e_evv_r   : hs_ev_valid;
    wire [2:0]  sy_ev_kind  = ersatz_r ? e_evk_r   : hs_ev_kind;
    wire        sy_ev_reset = ersatz_r ? e_evr_r   : hs_ev_reset;

    // ================================================================== Symboltafel (echt) und Prüfling
    wire        st_req, st_valid;
    wire [2:0]  st_sf;
    wire [5:0]  st_sym;
    wire [11:0] st_ent;

    /* verilator lint_off PINCONNECTEMPTY */
    hnap_symtab #(.INIT_FILE(SYMTAB_FILE)) u_st (
        .clk(clk), .rst(rst_h), .role_ue(rolle_r),
        .tx_req(1'b0), .tx_sf(3'd0), .tx_sym(6'd0), .tx_valid(), .tx_ent(), .tx_type(), .tx_slot(), .tx_pilot(),
        .tx_pn_reset(), .tx_first(), .tx_last(),
        .rx_req(st_req), .rx_sf(st_sf), .rx_sym(st_sym), .rx_valid(st_valid), .rx_ent(st_ent), .rx_type(),
        .rx_slot(), .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0), .xb_ack(), .xb_rdata()
    );
    /* verilator lint_on PINCONNECTEMPTY */

    reg         rx_en_r, neu_r;
    reg  [11:0] ng_sync_r;
    reg  [3:0]  ktx_n_r;
    reg  [31:0] ktx_dth_r;
    wire [31:0] cur_base, ra_n0, ra_cfo, sync_cfo, sync_t, sync_cfo_roh;
    wire [15:0] cur_frame, ra_frame, ra_timing;
    wire [2:0]  cur_sf;
    wire [5:0]  cur_sym;
    wire        ra_stb, synced, synced_once, ev_acq, ev_gain, ev_loss;
    wire [37:0] sync_e;
    wire [26:0] sync_st;
    wire [4:0]  cnt_sy;

    ng_slotctl dut (
        .clk(clk), .rst(rst_h),
        .rx_en(rx_en_r), .role_ue(rolle_r), .ng_sync(ng_sync_r), .ng_sync_neu(neu_r),
        .ktx_n(ktx_n_r), .ktx_dtheta(ktx_dth_r),
        .ng_abbruch(d_abbruch), .tb_stb(d_tb_stb), .t_abs(d_t_abs), .rx_sym_start(d_sym_st), .rx_frame(d_frame),
        .rx_sf(d_sf), .rx_sym(d_sym), .rx_smp(d_smp), .rb_t_wr(ch_t_wr),
        .sy_start(sy_start), .sy_start_n(sy_start_n), .sy_lim_en(sy_lim_en), .sy_lim_n(sy_lim_n),
        .sy_cfo_filt_en(sy_cfo_filt_en), .sy_cfo_prev(sy_cfo_prev), .sy_stop(sy_stop),
        .sy_acq(sy_acq), .sy_acq_n(sy_acq_n), .sy_cfo(sy_cfo), .sy_rssi_e(sy_rssi_e), .sy_active(sy_active),
        .sy_ev_valid(sy_ev_valid), .sy_ev_kind(sy_ev_kind), .sy_ev_reset(sy_ev_reset),
        .st_req(st_req), .st_sf(st_sf), .st_sym(st_sym),
        .cur_base(cur_base), .cur_frame(cur_frame), .cur_sf(cur_sf), .cur_sym(cur_sym),
        .epoch_stb(epoch_stb), .epoch_t(epoch_t),
        .ra_stb(ra_stb), .ra_n0(ra_n0), .ra_frame(ra_frame), .ra_timing(ra_timing), .ra_cfo(ra_cfo),
        .synced(synced), .synced_once(synced_once), .ev_acq(ev_acq), .ev_gain(ev_gain), .ev_loss(ev_loss),
        .sync_cfo(sync_cfo), .sync_t(sync_t), .sync_e(sync_e), .sync_cfo_roh(sync_cfo_roh), .sync_st(sync_st),
        .cnt_sy(cnt_sy)
    );

    // ================================================================== Kommandotreiber
    // Zustände: 0 Kommando laden, 1 auf den Abtastwert warten, 2 Takte nach tb_stb abwarten, 3 ausführen, 4 Ruhe,
    // 5 fertig. Alle Signale an den Prüfling sind Register (wirken einen Takt nach dem Ausführen).
    localparam [3:0] C_LAUF = 4'd0, C_AKQ = 4'd1, C_ENDE = 4'd2, C_DET = 4'd3, C_S1F = 4'd4, C_NEU = 4'd5,
                     C_RXEN = 4'd6, C_REG = 4'd7, C_KTX = 4'd8, C_ABBR = 4'd9, C_TICK = 4'd10;
    integer     kst, kn, kcnt;
    reg  [63:0] c_op, c_t, c_off, c_a0, c_a1, c_a2, c_a3;
    reg  [31:0] tstb_cyc_r;         // Takt des letzten tb_stb am Prüfling
    reg         tb_da;              // seit Beginn bzw. seit ABBR kam ein tb_stb
    reg         k_lauf_p, k_reg_p, k_ktx_p, k_abbr_p;       // an die Mitschrift: Stimulus ohne eigenes Signal
    reg         k_verp_p, k_leer_p;                         // an die Mitschrift: Kommando verpasst, ENDE ohne Suche
    reg         sstart_d, sstop_d;
    reg         kmd_fertig;
    wire [31:0] k_dt = d_t_abs[31:0] - c_t[31:0];

    always @(posedge clk) begin
        if (rst_h) begin
            kst = 0; kn = 0; kcnt = 0;
            c_op <= 64'd0; c_t <= 64'd0; c_off <= 64'd0; c_a0 <= 64'd0; c_a1 <= 64'd0; c_a2 <= 64'd0; c_a3 <= 64'd0;
            tstb_cyc_r <= 32'd0;
            tb_da      <= 1'b0;
            k_lauf_p   <= 1'b0; k_reg_p <= 1'b0; k_ktx_p <= 1'b0; k_abbr_p <= 1'b0; k_verp_p <= 1'b0; k_leer_p <= 1'b0;
            k_pause_p  <= 1'b0;
            sstart_d   <= 1'b0;
            sstop_d    <= 1'b0;
            kmd_fertig <= 1'b0;
            rx_en_r    <= k_rx_en0;
            ng_sync_r  <= k_ng_sync0;
            ktx_n_r    <= k_ktx_n0;
            ktx_dth_r  <= k_ktx_d0;
            neu_r      <= 1'b0;
            e_acq_r    <= 1'b0;
            e_act_r    <= 1'b0;
            e_evv_r    <= 1'b0;
            e_evr_r    <= 1'b0;
            e_evk_r    <= 3'd0;
            e_acq_n_r  <= 32'd0;
            e_cfo_r    <= 32'd0;
            e_e_r      <= 38'd0;
            z_stb_r    <= 1'b0;
            z_sym_r    <= 1'b0;
            z_abbr_r   <= 1'b0;
            z_t_r      <= 48'd0;
            z_frame_r  <= 16'd0;
            z_sf_r     <= 3'd0;
            z_symn_r   <= 6'd0;
            z_smp_r    <= 7'd0;
        end else begin
            // ---- Pulse
            k_lauf_p  <= 1'b0;
            k_reg_p   <= 1'b0;
            k_ktx_p   <= 1'b0;
            k_abbr_p  <= 1'b0;
            k_verp_p  <= 1'b0;
            k_leer_p  <= 1'b0;
            k_pause_p <= 1'b0;
            neu_r     <= 1'b0;
            e_acq_r   <= 1'b0;
            e_evv_r   <= 1'b0;
            z_stb_r   <= 1'b0;
            z_sym_r   <= 1'b0;
            z_abbr_r  <= 1'b0;
            if (e_acq_r) begin                  // Begleitwerte gelten nur im Takt von sy_acq
                e_acq_n_r <= 32'hDEAD_BEEF;
                e_cfo_r   <= 32'hBAD0_BAD0;
                e_e_r     <= 38'h3F_FFFF_FFFF;
            end
            // ---- sy_active des Ersatzes: zwei Takte nach sy_start 1, zwei Takte nach sy_stop 0
            sstart_d <= sy_start;
            sstop_d  <= sy_stop;
            if (sstop_d)
                e_act_r <= 1'b0;
            if (sstart_d)
                e_act_r <= 1'b1;
            // ---- Takt des letzten tb_stb
            if (d_tb_stb) begin
                tstb_cyc_r <= cyc;
                tb_da      <= 1'b1;
            end

            case (kst)
            0: begin
                if (kn >= ncmd) begin
                    kmd_fertig <= 1'b1;
                    kst = 5;
                end else begin
                    c_op  <= cmdm[kn * CW + 0];
                    c_t   <= cmdm[kn * CW + 1];
                    c_off <= cmdm[kn * CW + 2];
                    c_a0  <= cmdm[kn * CW + 3];
                    c_a1  <= cmdm[kn * CW + 4];
                    c_a2  <= cmdm[kn * CW + 5];
                    c_a3  <= cmdm[kn * CW + 6];
                    kst = raffer_r ? 3 : 1;
                end
            end
            1: begin
                if (tb_da && !d_tb_stb) begin
                    if (k_dt == 32'd0) begin
                        kst = 2;
                    end else if (!k_dt[31]) begin   // der Abtastwert ist schon vorbei
                        k_verp_p <= 1'b1;
                        kst = 2;
                    end
                end
            end
            2: begin
                if ((cyc - tstb_cyc_r) >= c_off[31:0])
                    kst = 3;
            end
            3: begin
                kcnt = SETTLE + 4;
                case (c_op[3:0])
                C_LAUF: k_lauf_p <= 1'b1;
                C_AKQ: begin
                    e_acq_r   <= 1'b1;
                    e_acq_n_r <= c_a0[31:0];
                    e_cfo_r   <= c_a1[31:0];
                    e_e_r     <= c_a2[37:0];
                    e_act_r   <= 1'b0;
                end
                C_ENDE: begin
                    if (!e_act_r)
                        k_leer_p <= 1'b1;
                    e_act_r <= 1'b0;
                end
                C_DET: begin
                    e_evv_r <= 1'b1;
                    e_evk_r <= 3'd1;
                    e_evr_r <= 1'b0;
                end
                C_S1F: begin
                    e_evv_r <= 1'b1;
                    e_evk_r <= 3'd4;
                    e_evr_r <= 1'b1;
                end
                C_NEU: neu_r <= 1'b1;
                C_RXEN: rx_en_r <= c_a0[0];
                C_REG: begin
                    ng_sync_r <= {c_a2[0], c_a1[5:0], c_a0[4:0]};
                    k_reg_p   <= 1'b1;
                end
                C_KTX: begin
                    ktx_n_r   <= c_a0[3:0];
                    ktx_dth_r <= c_a1[31:0];
                    k_ktx_p   <= 1'b1;
                end
                C_ABBR: begin
                    k_abbr_p <= 1'b1;
                    if (!raffer_r) begin
                        k_pause_p <= 1'b1;
                        tb_da     <= 1'b0;
                    end
                end
                C_TICK: begin
                    z_stb_r   <= 1'b1;
                    z_t_r     <= c_a0[47:0];
                    z_sym_r   <= c_a1[0];
                    z_abbr_r  <= c_a1[1];
                    z_frame_r <= c_a2[15:0];
                    z_sf_r    <= c_a3[15:13];
                    z_symn_r  <= c_a3[12:7];
                    z_smp_r   <= c_a3[6:0];
                    kcnt = 14;
                end
                default: ;
                endcase
                kst = 4;
            end
            4: begin
                if (kcnt == 0) begin
                    kn  = kn + 1;
                    kst = 0;
                end else begin
                    kcnt = kcnt - 1;
                end
            end
            default: ;
            endcase
        end
    end

    // ================================================================== Mitschrift und Protokollprüfungen
    integer    inr, zp_nr, zp_cnt, prot, nsym, nstim;
    integer    n_akq, n_c0, n_c1, n_c2, n_c3, n_c4;
    integer    ldw_t0, ldw_max, cyc_s, n_winerr;
    reg        zp_v, zp_dirty;
    reg        act_d, rxen_d, sldv_d, streq_d, errv_d, sym_gilt;
    reg [24:0] sym_letzt;
    reg [11:0] ent_soll;
    reg [31:0] ts_t   [0:255];
    integer    ts_cyc [0:255];
    wire       w_ende = act_d && !sy_active && !sy_acq;
    wire [31:0] t_now = d_t_abs[31:0];

    task automatic z_zeile(input integer nr, input integer gestoert);
        begin
            $fwrite(fd, "Z %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %07h %0d %010h %08h %08h %0d %0d %0d %0d %0d %0d\n",
                    nr, gestoert, cyc, sync_st[7:5], synced ? 1 : 0, synced_once ? 1 : 0, sync_st[4:0],
                    $signed(sync_st[15:8]), $signed(sync_st[23:16]), sync_st[26:24], sync_st, sync_t, sync_e, sync_cfo,
                    sync_cfo_roh, n_akq, n_c0, n_c1, n_c2, n_c3, n_c4);
        end
    endtask

    // ein neuer Stimulus: wartet noch eine Zustandszeile, wird sie als gestört ausgegeben
    task automatic stim_neu;
        begin
            if (zp_v)
                z_zeile(zp_nr, 1);
            zp_v     = 1'b1;
            zp_nr    = inr;
            zp_cnt   = SETTLE;
            zp_dirty = 1'b0;
            inr      = inr + 1;
            nstim    = nstim + 1;
        end
    endtask

    always @(posedge clk) begin
        if (rst_h) begin
            inr = 0; zp_nr = 0; zp_cnt = 0; prot = 0; nsym = 0; nstim = 0;
            n_akq = 0; n_c0 = 0; n_c1 = 0; n_c2 = 0; n_c3 = 0; n_c4 = 0;
            ldw_t0 = 0; ldw_max = 0; cyc_s = 0; n_winerr = 0;
            zp_v = 1'b0; zp_dirty = 1'b0;
            act_d     <= 1'b0;
            rxen_d    <= k_rx_en0;
            sldv_d    <= 1'b0;
            streq_d   <= 1'b0;
            errv_d    <= 1'b0;
            sym_gilt  <= 1'b0;
            sym_letzt <= 25'd0;
            ent_soll  <= 12'd0;
        end else begin
            // ---- Ausgänge des Prüflings (Zähler vor den Zustandszeilen)
            if (ev_acq) begin
                n_akq = n_akq + 1;
                $fwrite(fd, "E AKQ %0d %0d\n", cyc, t_now);
            end
            if (ev_gain)
                $fwrite(fd, "E GEW %0d %0d\n", cyc, t_now);
            if (cnt_sy[0]) begin
                n_c0 = n_c0 + 1;
                $fwrite(fd, "E ZAEHL %0d %0d 0\n", cyc, t_now);
            end
            if (cnt_sy[1]) begin
                n_c1 = n_c1 + 1;
                $fwrite(fd, "E ZAEHL %0d %0d 1\n", cyc, t_now);
            end
            if (ev_loss)
                $fwrite(fd, "E VERL %0d %0d\n", cyc, t_now);
            if (cnt_sy[2]) begin
                n_c2 = n_c2 + 1;
                $fwrite(fd, "E ZAEHL %0d %0d 2\n", cyc, t_now);
            end
            if (cnt_sy[3]) begin
                n_c3 = n_c3 + 1;
                $fwrite(fd, "E ZAEHL %0d %0d 3\n", cyc, t_now);
            end
            if (cnt_sy[4]) begin
                n_c4 = n_c4 + 1;
                $fwrite(fd, "E ZAEHL %0d %0d 4\n", cyc, t_now);
            end
            if (epoch_stb)
                $fwrite(fd, "E EPO %0d %0d %0d\n", cyc, t_now, epoch_t);
            if (ra_stb)
                $fwrite(fd, "E RA %0d %0d %0d %0d %0d %08h\n", cyc, t_now, ra_n0, ra_frame, $signed(ra_timing), ra_cfo);
            if (sy_stop)
                $fwrite(fd, "E STOP %0d %0d\n", cyc, t_now);
            if (sy_start)
                $fwrite(fd, "E START %0d %0d %0d %0d %0d %0d %08h %0d\n", cyc, t_now, sy_start_n, sy_lim_en ? 1 : 0,
                        sy_lim_n, sy_cfo_filt_en ? 1 : 0, sy_cfo_prev, cyc - tstb_cyc_r);
            if (st_req) begin
                nsym = nsym + 1;
                $fwrite(fd, "E SYM %0d %0d %0d %0d %0d %0d %0d\n", cyc, t_now, cur_base, cur_frame, cur_sf, cur_sym,
                        cyc - tstb_cyc_r);
                if ((st_sf != cur_sf) || (st_sym != cur_sym)) begin
                    prot = prot + 1;
                    $fwrite(fd, "PROT Takt %0d: st_sf/st_sym ungleich cur_sf/cur_sym\n", cyc);
                end
                // kein doppeltes Symbolereignis (derselbe Rahmen, sf, sym wie das vorige ohne neue Synchronisation)
                if (sym_gilt && (sym_letzt == {cur_frame, cur_sf, cur_sym})) begin
                    prot = prot + 1;
                    $fwrite(fd, "PROT Takt %0d: doppeltes Symbolereignis Rahmen %0d sf %0d sym %0d\n", cyc, cur_frame, cur_sf,
                            cur_sym);
                end
                sym_gilt  <= 1'b1;
                sym_letzt <= {cur_frame, cur_sf, cur_sym};
                ent_soll  <= stab[{~rolle_r, (cur_sf == 3'd0), cur_sym}];
            end
            if (ev_gain || ev_loss || !rx_en_r || d_abbruch)
                sym_gilt <= 1'b0;
            // ---- hnap_symtab antwortet einen Takt nach st_req mit dem Eintrag des nachgeschlagenen Symbols
            streq_d <= st_req;
            if (st_valid != streq_d) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: st_valid nicht einen Takt nach st_req\n", cyc);
            end
            if (st_valid && (st_ent != ent_soll)) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: st_ent %03h statt %03h\n", cyc, st_ent, ent_soll);
            end
            // ---- Zeitbasis
            if (d_tb_stb) begin
                ts_t[t_now[7:0]]   <= t_now;
                ts_cyc[t_now[7:0]] <= cyc;
            end
            if (!raffer_r && tb_stb && rx_jump)
                $fwrite(fd, "J %0d %0d %0d\n", cyc, t_now, rx_jump_big ? 1 : 0);
            if (!raffer_r && epoch_err) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: epoch_err der Zeitbasis\n", cyc);
            end
            // ---- Rechenwerke
            if (hs_win_err)                     // zählt nur: nach einem Neustart kann ein angefangenes Fenster fehlen
                n_winerr = n_winerr + 1;
            if (fft_ovf && !errv_d) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: Überlauf in hnap_fft64\n", cyc);
            end
            errv_d <= fft_ovf;
            if (sj_bad_p) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: Fenster eines eigenen Laderauftrags ungültig (res_ok = 0)\n", cyc);
            end
            if (s_ld_valid && !sldv_d)
                ldw_t0 = cyc;
            sldv_d <= s_ld_valid;
            if (k_ld_fire && (cyc - ldw_t0 > ldw_max))
                ldw_max = cyc - ldw_t0;
            // ---- Kommandotreiber
            if (k_verp_p) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: Kommando %0d verpasst (t = %0d, t_abs = %0d)\n", cyc, kn, c_t[31:0], t_now);
            end
            if (k_leer_p) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Takt %0d: Kommando ENDE ohne laufende Suche des Ersatzes\n", cyc);
            end
            // ---- wartende Zustandszeile: ein tb_stb nach dem Stimulus stört sie
            if (zp_v) begin
                if (d_tb_stb)
                    zp_dirty = 1'b1;
                if (zp_cnt == 0) begin
                    z_zeile(zp_nr, zp_dirty ? 1 : 0);
                    zp_v = 1'b0;
                end else begin
                    zp_cnt = zp_cnt - 1;
                end
            end
            // ---- Stimuli am Eingang des Prüflings, in der Reihenfolge seiner Bearbeitung
            if (rx_en_r != rxen_d) begin
                $fwrite(fd, "I %0d RXEN %0d %0d %0d\n", inr, cyc, t_now, rx_en_r ? 1 : 0);
                stim_neu;
            end
            rxen_d <= rx_en_r;
            if (neu_r) begin
                $fwrite(fd, "I %0d NEU %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
            if (sy_acq) begin
                cyc_s = (ts_t[sy_acq_n[7:0]] == sy_acq_n) ? ts_cyc[sy_acq_n[7:0]] : -1;
                $fwrite(fd, "I %0d AKQ %0d %0d %0d %08h %010h %0d\n", inr, cyc, t_now, sy_acq_n, sy_cfo, sy_rssi_e, cyc_s);
                stim_neu;
            end
            if (w_ende) begin
                $fwrite(fd, "I %0d ENDE %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
            act_d <= sy_active;
            if (sy_ev_valid && (sy_ev_kind == 3'd1)) begin
                $fwrite(fd, "I %0d DET %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
            if (sy_ev_valid && sy_ev_reset) begin
                $fwrite(fd, "I %0d S1F %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
            if (k_reg_p) begin
                $fwrite(fd, "I %0d REG %0d %0d %0d %0d %0d\n", inr, cyc, t_now, ng_sync_r[4:0], ng_sync_r[10:5],
                        ng_sync_r[11] ? 1 : 0);
                stim_neu;
            end
            if (k_ktx_p) begin
                $fwrite(fd, "I %0d KTX %0d %0d %0d %08h\n", inr, cyc, t_now, ktx_n_r, ktx_dth_r);
                stim_neu;
            end
            if (k_abbr_p) begin
                $fwrite(fd, "I %0d ABBR %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
            if (k_lauf_p) begin
                $fwrite(fd, "I %0d LAUF %0d %0d\n", inr, cyc, t_now);
                stim_neu;
            end
        end
    end

    // ================================================================== Hauptablauf
    integer nachlauf;
    reg     ende_r;

    task automatic schluss(input integer zeit);
        integer fs;
        begin
            if (zp_v)
                z_zeile(zp_nr, 1);
            fs = $fopen(f_sum, "w");
            $fwrite(fs, "NG_TB_SIM %s kmd=%0d stim=%0d sym=%0d prot=%0d wd=%0d sjobs=%0d sj_aus=%0d sj_wmax=%0d cjobs=%0d cant=%0d ldw_max=%0d winerr=%0d rest=%0d takte=%0d%s\n",
                    (prot == 0 && zeit == 0) ? "PASS" : "FAIL", kn, nstim, nsym, prot, zeit, sj_n, sj_aus, sj_wmax, r_nreq,
                    r_nans, ldw_max, n_winerr, n_rest, cyc, (zeit != 0) ? " ZEITGRENZE" : "");
            $fclose(fs);
            $fclose(fd);
            $finish;
        end
    endtask

    always @(posedge clk) begin
        if (rst_h) begin
            nachlauf = 0;
            ende_r   <= 1'b0;
        end else if (!ende_r) begin
            if (kmd_fertig) begin
                nachlauf = nachlauf + 1;
                if (nachlauf >= 200)
                    ende_r <= 1'b1;
            end else if (cyc >= maxtakte) begin
                $fwrite(fd, "PROT Zeitgrenze %0d Takte erreicht (Kommando %0d)\n", maxtakte, kn);
                ende_r <= 1'b1;
            end
        end
    end

    always @(negedge clk) begin
        if (ende_r)
            schluss(kmd_fertig ? 0 : 1);
    end

    integer vi;
    reg [15:0] p_rx_off;
    reg [31:0] p_ktx_d, p_thr;
    initial begin
        if (!$value$plusargs("strom=%s", f_strom))     f_strom  = "strom.hex";
        if (!$value$plusargs("cmd=%s", f_cmd))         f_cmd    = "cmd.hex";
        if (!$value$plusargs("aus=%s", f_aus))         f_aus    = "aus.txt";
        if (!$value$plusargs("sum=%s", f_sum))         f_sum    = "sim.sum";
        if (!$value$plusargs("nstrom=%d", nstrom))     nstrom   = 0;
        if (!$value$plusargs("ncmd=%d", ncmd))         ncmd     = 0;
        if (!$value$plusargs("cps=%d", cps))           cps      = 128;
        if (!$value$plusargs("seed=%d", seed))         seed     = 1;
        if (!$value$plusargs("sj_per=%d", sj_per))     sj_per   = 0;
        if (!$value$plusargs("cq_stoer=%d", cq_stoer)) cq_stoer = 0;
        if (!$value$plusargs("maxtakte=%d", maxtakte)) maxtakte = 2000000000;
        if (!$value$plusargs("ersatz=%d", vi))         vi = 1;
        ersatz_r = (vi != 0);
        if (!$value$plusargs("raffer=%d", vi))         vi = 0;
        raffer_r = (vi != 0);
        if (!$value$plusargs("rolle=%d", vi))          vi = 1;
        rolle_r = (vi != 0);
        if (!$value$plusargs("rx_en=%d", vi))          vi = 1;
        k_rx_en0 = (vi != 0);
        if (!$value$plusargs("halt=%d", vi))           vi = 16;
        k_ng_sync0[4:0] = vi[4:0];
        if (!$value$plusargs("fenster=%d", vi))        vi = 4;
        k_ng_sync0[10:5] = vi[5:0];
        if (!$value$plusargs("ra_vorw=%d", vi))        vi = 1;
        k_ng_sync0[11] = vi[0];
        if (!$value$plusargs("rx_off=%h", p_rx_off))   p_rx_off = 16'd0;
        k_rx_off = p_rx_off;
        if (!$value$plusargs("ktx_n=%d", vi))          vi = 0;
        k_ktx_n0 = vi[3:0];
        if (!$value$plusargs("ktx_d=%h", p_ktx_d))     p_ktx_d = 32'd0;
        k_ktx_d0 = p_ktx_d;
        if (!$value$plusargs("thr_det=%d", p_thr))     p_thr = 32'd1468006;
        thr_det_r = p_thr[20:0];
        if (!$value$plusargs("thr_sync=%d", p_thr))    p_thr = 32'd1258291;
        thr_sync_r = p_thr[20:0];
        if (nstrom > 0)
            $readmemh(f_strom, strom);
        if (ncmd > 0)
            $readmemh(f_cmd, cmdm);
        $readmemh(SYMTAB_FILE, stab);
        fd = $fopen(f_aus, "w");
        rst_h = 1'b1;
        repeat (8) @(negedge clk);
        rst_h = 1'b0;
    end
endmodule

`default_nettype wire
