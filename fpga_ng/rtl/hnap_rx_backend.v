// hnap_rx_backend.v - Empfangs-Backend: Zellen -> Softbits -> Viterbi -> Descrambler/CRC -> RXQ-Paket
// (AP-23, ARCH §6.6, §6.8 N2/N7/N10, §8.3; normativ: model/hnap_fxp/rx_backend.py, crc.py)
//
//   Zellen ─► hnap_cellfifo ─► hnap_demap_soft ─► hnap_softbuf (Bank A/B, Steuerbereich)
//                                                      │ Softbit tab[i] (Datenslot) bzw. i
//   Auftrag ─► Auftrags-FIFO (4)                       ▼        ROM-Port b (aussen)
//                                    hnap_viterbi27 ─► hnap_descr_crc ─► Paketstrom (rxq_wr_*)
//                                         ▲ │
//                  zweiter Auftraggeber (FEC-Job, AP-32): x_job_*, x_sb_*, x_rom_*, x_out_*
//
// hnap_ilv_rom und hnap_rxq sind NICHT hier instanziiert: das ROM teilt sich der Empfaenger mit
// dem Sender (Port a gehoert hnap_tx_coder, Port b dem Empfaenger, ARCH §6.8 N7); die RXQ hat
// weitere Erzeuger (TRACE, Sync-Ereignis), ihr Schreib-Arbiter gehoert dem Zusammenbau.
//
// ---------------------------------------------------------------------------------------------
// KANAL = ein Auftrag (job_*) + seine Eintraege im Zellen-FIFO (cf_*), abgeschlossen durch die
// Kanalende-Marke (hnap_cellfifo.v). Auftraege und Kanaele im Zellen-FIFO stehen in DERSELBEN
// Reihenfolge; der Auftrag darf vor, waehrend oder nach den Zellen seines Kanals kommen (UE: MCS
// nach dem DLCTRL bekannt -> frueh; BS: UL-MCS aus USERTAB zum Slotende -> spaet, ARCH §6.5
// hnap_slotctl). Der Demapper wartet, bis der Auftrag da ist; die Zellen warten so lange im FIFO.
//
//   job_type = type des RXQ-Pakets (ARCH §8.3) und bestimmt den Kanal:
//       0 DL-Unicast, 1 DL-Broadcast, 4 UL-Daten  Datenslot mit job_mcs 0..6: 8*enc Softbits in
//                    eine Datenbank, Deinterleaving ueber hnap_ilv_rom, r = 1/2 bzw. 3/4, CRC16
//       3 DLCTRL       QPSK, 128 Softbits, 6 Bytes, Descrambler, CRC8, DLCTRL-Auswertung
//       2 Sync-Info    QPSK,  64 Softbits, 3 Bytes, Descrambler, CRC8, UE_SYNCINFO
//       5 ULCTRL       QPSK,  64 Softbits, 3 Bytes, CRC8
//       6 Assoc.-Req.  QPSK,  64 Softbits, 3 Bytes, CRC8 (RACH)
//     job_drop = 1, jeder andere Typ oder job_mcs = 7 bei einem Datenslot: der Kanal wird ohne
//     Dekodierung verworfen (Eintraege bis einschliesslich Endemarke entnommen, kein Paket);
//     ungueltiger Typ/MCS (ohne job_drop) pulst zusaetzlich err_job.
//   job_userid, job_frame, job_sf, job_slot, job_parity, job_flags[5:0] gehen unveraendert in den
//   Paketkopf (W0/W1); flags[6] setzt das Backend, wenn die Endemarke vor der letzten benoetigten
//   Zelle kam (fehlende Zellen werden als (0, 0) demoduliert, err_cell_short pulst). Zellen ueber
//   ceil(Softbits/bps) hinaus werden bis zur Endemarke verworfen. W2 = letzter TAG_CFO des
//   Kanals (sonst 0), W3 = Inhalt der Endemarke.
//   job_lce des Demappers = compat_lce (COMPAT[0] last_cell_erasure) UND Typ nicht 2/6
//   (Sync-Info, RACH haben in der Referenz keinen Abbruch; ARCH §11 Nr. 9, ap18.md §2).
//   job_mcs geht bei Steuerkanaelen als 0 in den Paketkopf.
//
// ABLAUF UND VORRANG
//   Stufe 1 (Demapper) arbeitet die Kanaele in Auftragsreihenfolge ab und belegt dafuer einen
//   freien Bereich in hnap_softbuf (Steuerkanal: Steuerbereich; Datenslot: Bank A oder B) – mit
//   der Annahme des Auftrags, also auch schon vor den Zellen. Mit der Endemarke ist der Bereich
//   "bereit" und wartet auf den Dekoder.
//   Stufe 2 (Viterbi + hnap_descr_crc) nimmt, sobald beide frei sind:
//       1. den Steuerbereich (Steuerkanal-Job hat Vorrang vor Daten-Job),
//       2. die aeltere bereite Datenbank,
//       3. den zweiten Auftraggeber (x_job_valid), nur wenn kein eigener Bereich bereit ist.
//   Kein Abbruch eines laufenden Dekoderauftrags. Der Bereich wird mit dem letzten Ausgangsbyte
//   des Dekoders frei (danach liest er nicht mehr). Ping-Pong: waehrend der Dekoder Bank A liest,
//   fuellt der Demapper Bank B; ein dritter Datenslot wartet im FIFO, bis eine Bank frei wird.
//
// SOFTBIT-PFAD (ARCH §6.8 N7): sb_re/sb_idx -> ROM Port b (Latenz 1, nur Datenslot) -> Softbuf
//   (Latenz 1) -> sb_valid; Steuerkanaele lesen softbuf[sb_idx].
//
// ZWEITER AUFTRAGGEBER (ARCH §6.8 N7, hnap_fec_job AP-32): x_job_ready = 1, wenn der Dekoder frei
//   ist und kein eigener Bereich bereit ist; mit x_job_valid & x_job_ready gehoeren Softbit-Port,
//   Byte-Port des Dekoders und ROM-Port b dem Auftraggeber, bis zum Handshake des Bytes mit
//   x_out_last (x_active = 1). Die Ports haben Namen und Bedeutung der Modulports:
//     x_job_nsteps/x_job_punct         = hnap_viterbi27.job_nsteps/job_punct (8n + 6)
//     x_sb_re/x_sb_idx -> x_sb_valid/x_sb_data  = Softbit-Leseport (Antwort in Reihenfolge,
//                                         Latenz >= 1 Takt, je Anforderung genau eine)
//     x_out_valid/x_out_data/x_out_last <- x_out_ready  = dekodierte Bytes (aufsteigend, weder
//                                         entscrambelt noch CRC-geprueft)
//     x_rom_en/x_rom_mcs/x_rom_i -> x_rom_tab  = hnap_ilv_rom Port b (Latenz 1); x_rom_tab zeigt
//                                         immer den Ausgang von Port b
//   Ausserhalb von x_active sind x_sb_re und x_out_valid 0 und x_rom_* ohne Wirkung.
//
// ABGRIFFE (TRACE, ARCH §6.7, und Testbench): tap_*; tap_dec_act/tap_dec_sel = der Dekoder
//   arbeitet an einem eigenen Bereich (Annahme bis letztes Byte; im Takt von go_int zeigt
//   tap_dec_sel schon den gewaehlten Bereich). Ereignisse tap_ev[5:0]
//   (Ein-Takt-Pulse): [0] Demapper gestartet, [1] Demapper fertig, [2] Kanal bereit (Endemarke
//   entnommen), [3] Dekoder gestartet (eigener Bereich), [4] letztes Dekoderbyte (eigener
//   Bereich), [5] Paket vollstaendig abgegeben.
// vit_qlevel = Zahl der bereiten, noch nicht dekodierten Bereiche (0..3) fuer CNT_VIT_QMAX.
// Kein smp_stb: reines valid/ready-Modul (ARCH §4.2).
`timescale 1ns/1ps
`default_nettype none

module hnap_rx_backend #(
    parameter P               = 8,                  // hnap_viterbi27: Butterflies je Takt
    parameter SOFTTAB16_FILE  = "softtab_16.hex",
    parameter SOFTTAB64_FILE  = "softtab_64.hex",
    parameter SOFTTAB256_FILE = "softtab_256.hex"
) (
    input  wire        clk,
    input  wire        rst,                 // synchron, aktiv 1
    // Konfiguration
    input  wire        compat_lce,          // COMPAT[0] last_cell_erasure
    input  wire [3:0]  ue_userid,           // UE_ID.userid
    // Kanal-Auftrag (VR)
    input  wire        job_valid,
    output wire        job_ready,
    input  wire [3:0]  job_type,
    input  wire [2:0]  job_mcs,
    input  wire        job_drop,
    input  wire [3:0]  job_userid,
    input  wire [15:0] job_frame,
    input  wire [2:0]  job_sf,
    input  wire [1:0]  job_slot,
    input  wire        job_parity,
    input  wire [5:0]  job_flags,
    // Zellen-FIFO-Schreibseite (hnap_cellfifo)
    input  wire        cf_valid,
    output wire        cf_ready,
    input  wire [1:0]  cf_tag,
    input  wire [31:0] cf_data,
    output wire [9:0]  cf_level,
    // hnap_ilv_rom Port b
    output wire        ilv_en,
    output wire [2:0]  ilv_mcs,
    output wire [11:0] ilv_i,
    input  wire [11:0] ilv_tab,
    // Paketstrom zur RXQ (Format ARCH §8.3, hnap_rxq_pack)
    output wire        rxq_wr_valid,
    input  wire        rxq_wr_ready,
    output wire [31:0] rxq_wr_data,
    output wire        rxq_wr_last,
    // Auswertung (-> hnap_axil_regs, hnap_slotctl)
    output wire [31:0] ue_dlctrl,
    output wire        ue_dlctrl_stb,
    output wire [31:0] ue_dlctrl_raw0,
    output wire [15:0] ue_dlctrl_raw1,
    output wire [31:0] ue_syncinfo,
    output wire        ue_syncinfo_stb,
    // Zaehler, Zustand, Fehler
    output wire [7:0]  cnt_crc,             // -> hnap_axil_regs.cnt_inc[7:0]
    output wire [7:0]  vit_qlevel,
    output wire        busy,
    output wire        err_cell_ovf,
    output reg         err_cell_short,
    output reg         err_job,
    output wire        err_len,
    // zweiter Auftraggeber des Dekoders (FEC-Job)
    input  wire        x_job_valid,
    output wire        x_job_ready,
    input  wire [11:0] x_job_nsteps,
    input  wire        x_job_punct,
    output wire        x_active,
    output wire        x_sb_re,
    output wire [11:0] x_sb_idx,
    input  wire        x_sb_valid,
    input  wire [7:0]  x_sb_data,
    input  wire        x_rom_en,
    input  wire [2:0]  x_rom_mcs,
    input  wire [11:0] x_rom_i,
    output wire [11:0] x_rom_tab,
    output wire        x_out_valid,
    output wire [7:0]  x_out_data,
    output wire        x_out_last,
    input  wire        x_out_ready,
    // Abgriffe
    output wire        tap_cell_valid,
    output wire [15:0] tap_cell_i,
    output wire [15:0] tap_cell_q,
    output wire        tap_soft_we,
    output wire [1:0]  tap_soft_sel,
    output wire [11:0] tap_soft_addr,
    output wire [7:0]  tap_soft_data,
    output wire        tap_hard_valid,
    output wire [7:0]  tap_hard_sym,
    output wire        tap_fec_valid,
    output wire [7:0]  tap_fec_data,
    output wire        tap_dec_valid,
    output wire [7:0]  tap_dec_data,
    output wire        tap_dec_last,
    output wire        tap_dec_act,
    output wire [1:0]  tap_dec_sel,
    output wire [5:0]  tap_ev
);
    localparam [1:0] TAG_CELL = 2'd0, TAG_CFO = 2'd1, TAG_END = 2'd2;
    localparam JW = 40;                 // Breite eines Auftrags im Auftrags-FIFO
    localparam DW = 104;                // Breite eines Bereichs-Deskriptors

    // ---------------------------------------------------------------- Kanalparameter
    // Datenslot: n = Transportblock in Bytes, Softbits = 8*enc (D09 §8.7); Steuerkanaele fest.
    function [8:0] f_nbytes;            // dekodierte Bytes
        input       data;
        input       dlctrl;
        input [2:0] mcs;
        begin
            if (!data)
                f_nbytes = dlctrl ? 9'd6 : 9'd3;
            else
                case (mcs)
                    3'd0:    f_nbytes = 9'd62;
                    3'd1:    f_nbytes = 9'd93;
                    3'd2:    f_nbytes = 9'd125;
                    3'd3:    f_nbytes = 9'd187;
                    3'd4:    f_nbytes = 9'd188;
                    3'd5:    f_nbytes = 9'd282;
                    default: f_nbytes = 9'd251;
                endcase
        end
    endfunction

    function [12:0] f_nsoft;            // Softbuf-Laenge
        input       data;
        input       dlctrl;
        input [2:0] mcs;
        begin
            if (!data)
                f_nsoft = dlctrl ? 13'd128 : 13'd64;
            else
                case (mcs)
                    3'd0:    f_nsoft = 13'd1008;
                    3'd1:    f_nsoft = 13'd1000;
                    3'd2:    f_nsoft = 13'd2016;
                    3'd3:    f_nsoft = 13'd2008;
                    3'd4:    f_nsoft = 13'd3024;
                    3'd5:    f_nsoft = 13'd3016;
                    default: f_nsoft = 13'd4032;
                endcase
        end
    endfunction

    function f_is_data;
        input [3:0] t;
        begin
            f_is_data = (t == 4'd0) || (t == 4'd1) || (t == 4'd4);
        end
    endfunction

    function f_is_ctrl;
        input [3:0] t;
        begin
            f_is_ctrl = (t == 4'd2) || (t == 4'd3) || (t == 4'd5) || (t == 4'd6);
        end
    endfunction

    // ---------------------------------------------------------------- Auftrags-FIFO (4)
    // Lage eines Eintrags: [3:0] type, [6:4] mcs, [10:7] userid, [26:11] frame, [29:27] sf,
    //                      [31:30] slot, [32] parity, [38:33] flags, [39] drop
    reg  [JW-1:0] jq_mem [0:3];
    reg  [2:0]    jq_wp_r;
    reg  [2:0]    jq_rp_r;
    wire [2:0]    jq_lvl   = jq_wp_r - jq_rp_r;
    wire          jq_empty = (jq_lvl == 3'd0);
    wire          jq_pop;
    wire [JW-1:0] jq_head  = jq_mem[jq_rp_r[1:0]];

    assign job_ready = !jq_lvl[2];

    always @(posedge clk) begin
        if (job_valid && job_ready)
            jq_mem[jq_wp_r[1:0]] <= {job_drop, job_flags, job_parity, job_slot, job_sf, job_frame,
                                     job_userid, job_mcs, job_type};
    end

    always @(posedge clk) begin
        if (rst) begin
            jq_wp_r <= 3'd0;
            jq_rp_r <= 3'd0;
        end else begin
            if (job_valid && job_ready)
                jq_wp_r <= jq_wp_r + 3'd1;
            if (jq_pop)
                jq_rp_r <= jq_rp_r + 3'd1;
        end
    end

    wire [3:0] jh_type = jq_head[3:0];
    wire [2:0] jh_mcs  = jq_head[6:4];
    wire       jh_drop = jq_head[39];
    wire       jh_bad  = !(f_is_ctrl(jh_type) || (f_is_data(jh_type) && (jh_mcs != 3'd7)));

    // ---------------------------------------------------------------- Zellen-FIFO
    wire        fo_valid;
    wire [1:0]  fo_tag;
    wire [31:0] fo_data;
    wire        fo_pop;

    hnap_cellfifo #(.AW(9)) u_cellfifo (
        .clk(clk), .rst(rst),
        .in_valid(cf_valid), .in_ready(cf_ready), .in_tag(cf_tag), .in_data(cf_data),
        .out_valid(fo_valid), .out_tag(fo_tag), .out_data(fo_data), .out_pop(fo_pop),
        .level(cf_level), .ovf(err_cell_ovf)
    );

    // ---------------------------------------------------------------- Stufe 1: Demapper
    localparam [2:0] F_IDLE = 3'd0, F_ALLOC = 3'd1, F_DEMAP = 3'd2, F_TAIL = 3'd3, F_FLUSH = 3'd4;

    reg  [2:0]    f_st_r;
    reg  [JW-2:0] f_job_r;              // Auftrag in Arbeit (ohne drop)
    reg  [1:0]    f_sel_r;              // belegter Softbuf-Bereich
    reg           f_short_r;            // Endemarke kam zu frueh
    reg  [31:0]   f_cfo_r;

    wire [3:0]  fj_type = f_job_r[3:0];
    wire [2:0]  fj_mcs  = f_job_r[6:4];
    wire        fj_data = f_is_data(fj_type);
    wire        fj_dlc  = (fj_type == 4'd3);
    wire        fj_lce  = compat_lce && (fj_type != 4'd2) && (fj_type != 4'd6);
    wire [1:0]  fj_mod  = fj_data ? fj_mcs[2:1] : 2'd0;     // MCS 0,1 QPSK .. 6 256-QAM

    wire        sb_alloc_ok;
    wire [1:0]  sb_alloc_sel;
    wire        sb_alloc_req = (f_st_r == F_ALLOC);
    wire        dm_start     = sb_alloc_req && sb_alloc_ok;
    wire        dm_busy;
    wire        dm_done;
    wire        dm_cell_ready;
    wire        dm_soft_we;
    wire [11:0] dm_soft_addr;
    wire [7:0]  dm_soft_data;

    wire        hd_cell  = fo_valid && (fo_tag == TAG_CELL);
    wire        hd_end   = fo_valid && (fo_tag == TAG_END);
    wire        hd_meta  = fo_valid && (fo_tag != TAG_CELL) && (fo_tag != TAG_END);
    wire        in_demap = (f_st_r == F_DEMAP);
    wire        in_tail  = (f_st_r == F_TAIL) || (f_st_r == F_FLUSH);
    // Demapper-Zelle: Kopf des FIFO; steht dort schon die Endemarke, eine Null-Zelle (Unterlauf)
    wire        dm_cell_valid = in_demap && (hd_cell || hd_end);
    wire        dm_cell_hs    = dm_cell_valid && dm_cell_ready;
    wire [15:0] dm_cell_i     = hd_cell ? fo_data[31:16] : 16'd0;
    wire [15:0] dm_cell_q     = hd_cell ? fo_data[15:0]  : 16'd0;
    wire        ch_ready      = (f_st_r == F_TAIL) && hd_end;      // Kanal fertig demoduliert

    assign fo_pop = (in_demap && ((hd_cell && dm_cell_ready) || hd_meta)) ||
                    (in_tail && fo_valid);
    assign jq_pop = (f_st_r == F_IDLE) && !jq_empty;

    hnap_demap_soft #(
        .SOFTTAB16_FILE(SOFTTAB16_FILE), .SOFTTAB64_FILE(SOFTTAB64_FILE),
        .SOFTTAB256_FILE(SOFTTAB256_FILE)
    ) u_demap (
        .clk(clk), .rst(rst),
        .job_start(dm_start), .job_mod(fj_mod),
        .job_nsoft(f_nsoft(fj_data, fj_dlc, fj_mcs)), .job_lce(fj_lce),
        .busy(dm_busy), .done(dm_done),
        .cell_valid(dm_cell_valid), .cell_ready(dm_cell_ready),
        .cell_i(dm_cell_i), .cell_q(dm_cell_q),
        .soft_we(dm_soft_we), .soft_addr(dm_soft_addr), .soft_data(dm_soft_data),
        .hard_valid(tap_hard_valid), .hard_sym(tap_hard_sym)
    );

    // ---------------------------------------------------------------- Bereiche / Deskriptoren
    // Deskriptor = Auftrag + Kanalende (gebildet im Takt, in dem die Endemarke entnommen wird).
    // Lage: [38:0] Auftrag ohne drop (wie oben), [39] Unterlauf (-> flags[6]), [71:40] cfo,
    //       [87:72] rssi_e_hi, [103:88] timing
    reg  [DW-1:0] desc_r [0:2];
    reg  [2:0]    rdy_r;                // Bereich bereit, wartet auf den Dekoder
    reg           d_old_r;              // aeltere bereite Datenbank

    wire [DW-1:0] desc_new = {fo_data, f_cfo_r, f_short_r, f_job_r};

    // ---------------------------------------------------------------- Stufe 2: Dekoder
    localparam V_IDLE = 1'b0, V_RUN = 1'b1;

    reg         v_st_r;
    reg  [1:0]  v_sel_r;
    reg         v_x_r;                  // der zweite Auftraggeber besitzt den Dekoder
    reg         v_deint_r;
    reg  [2:0]  v_mcs_r;

    wire        vit_job_ready;
    wire        vit_sb_re;
    wire [11:0] vit_sb_idx;
    wire        vit_out_valid;
    wire [7:0]  vit_out_data;
    wire        vit_out_last;
    wire        vit_busy;
    wire        dc_idle;
    wire        dc_in_ready;
    wire        dc_done;

    wire        pick_ctrl = rdy_r[2];
    wire        pick_data = rdy_r[0] || rdy_r[1];
    wire        pick_bank = rdy_r[{1'b0, d_old_r}] ? d_old_r : !d_old_r;
    wire [1:0]  pick_sel  = pick_ctrl ? 2'd2 : {1'b0, pick_bank};
    wire        can_go    = (v_st_r == V_IDLE) && vit_job_ready;
    wire        go_int    = can_go && dc_idle && (pick_ctrl || pick_data);
    wire        x_rdy     = can_go && !(pick_ctrl || pick_data);
    wire        go_x      = x_rdy && x_job_valid;
    wire [DW-1:0] pd      = desc_r[pick_sel];
    wire [3:0]  pd_type   = pd[3:0];
    wire [2:0]  pd_mcs    = pd[6:4];
    wire        pd_data   = f_is_data(pd_type);
    wire [8:0]  pd_n      = f_nbytes(pd_data, pd_type == 4'd3, pd_mcs);
    wire [11:0] pd_nsteps = {pd_n, 3'd0} + 12'd6;
    wire        pd_punct  = pd_data && pd_mcs[0];                   // MCS 1, 3, 5: r = 3/4

    wire        tail_data = ch_ready && !f_sel_r[1];
    wire        take_data = go_int && !pick_ctrl;
    wire        oth_stays = rdy_r[{1'b0, !f_sel_r[0]}] && !(take_data && (pick_bank == !f_sel_r[0]));

    wire        vit_out_ready = v_x_r ? x_out_ready : dc_in_ready;
    wire        vit_fin       = vit_out_valid && vit_out_ready && vit_out_last;

    // Softbit-Pfad: sb_re/sb_idx -> (ROM Port b, Latenz 1) -> Softbuf (Latenz 1) -> sb_valid
    reg         s1_v_r;
    reg  [11:0] s1_idx_r;
    reg         s2_v_r;
    wire [11:0] s1_addr = v_deint_r ? ilv_tab : s1_idx_r;
    wire [7:0]  sbuf_q;
    wire        vit_sb_valid = v_x_r ? x_sb_valid : s2_v_r;
    wire [7:0]  vit_sb_data  = v_x_r ? x_sb_data  : sbuf_q;

    // ROM-Port b: eigener Datenslot oder zweiter Auftraggeber
    assign ilv_en    = v_x_r ? x_rom_en  : (vit_sb_re && v_deint_r);
    assign ilv_mcs   = v_x_r ? x_rom_mcs : v_mcs_r;
    assign ilv_i     = v_x_r ? x_rom_i   : vit_sb_idx;
    assign x_rom_tab = ilv_tab;

    assign x_job_ready = x_rdy;
    assign x_active    = v_x_r;
    assign x_sb_re     = vit_sb_re && v_x_r;
    assign x_sb_idx    = vit_sb_idx;
    assign x_out_valid = vit_out_valid && v_x_r;
    assign x_out_data  = vit_out_data;
    assign x_out_last  = vit_out_last;

    wire [2:0]  sb_used;

    hnap_softbuf u_softbuf (
        .clk(clk), .rst(rst),
        .alloc_req(sb_alloc_req), .alloc_ctrl(!fj_data), .alloc_ok(sb_alloc_ok), .alloc_sel(sb_alloc_sel),
        .free_stb(vit_fin && !v_x_r), .free_sel(v_sel_r), .used(sb_used),
        .wr_en(dm_soft_we), .wr_sel(f_sel_r), .wr_addr(dm_soft_addr), .wr_data(dm_soft_data),
        .rd_en(s1_v_r), .rd_sel(v_sel_r), .rd_addr(s1_addr), .rd_data(sbuf_q)
    );

    hnap_viterbi27 #(.P(P), .DEPTH(2304)) u_vit (
        .clk(clk), .rst(rst),
        .job_valid(go_int || go_x), .job_ready(vit_job_ready),
        .job_nsteps(go_int ? pd_nsteps : x_job_nsteps),
        .job_punct(go_int ? pd_punct : x_job_punct),
        .sb_re(vit_sb_re), .sb_idx(vit_sb_idx),
        .sb_valid(vit_sb_valid), .sb_data(vit_sb_data),
        .out_valid(vit_out_valid), .out_data(vit_out_data), .out_last(vit_out_last),
        .out_ready(vit_out_ready), .busy(vit_busy)
    );

    hnap_descr_crc u_dc (
        .clk(clk), .rst(rst),
        .start(go_int), .idle(dc_idle),
        .j_type(pd_type), .j_userid(pd[10:7]), .j_mcs(pd_data ? pd_mcs : 3'd0), .j_len(pd_n),
        .j_crc16(pd_data), .j_descr((pd_type == 4'd2) || (pd_type == 4'd3)),
        .j_parse(pd_type == 4'd3), .j_sinfo(pd_type == 4'd2),
        .j_frame(pd[26:11]), .j_sf(pd[29:27]), .j_slot(pd[31:30]), .j_parity(pd[32]),
        .j_flags(pd[39:33]), .j_cfo(pd[71:40]), .j_timing(pd[103:88]), .j_rssi_e_hi(pd[87:72]),
        .ue_userid(ue_userid),
        .in_valid(vit_out_valid && !v_x_r), .in_ready(dc_in_ready),
        .in_data(vit_out_data), .in_last(vit_out_last),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),
        .ue_dlctrl_raw0(ue_dlctrl_raw0), .ue_dlctrl_raw1(ue_dlctrl_raw1),
        .ue_syncinfo(ue_syncinfo), .ue_syncinfo_stb(ue_syncinfo_stb),
        .done(dc_done), .cnt_crc(cnt_crc), .err_len(err_len),
        .wr_valid(rxq_wr_valid), .wr_ready(rxq_wr_ready), .wr_data(rxq_wr_data), .wr_last(rxq_wr_last)
    );

    // ---------------------------------------------------------------- Ablauf
    always @(posedge clk) begin
        if (rst) begin
            f_st_r         <= F_IDLE;
            f_job_r        <= {(JW-1){1'b0}};
            f_sel_r        <= 2'd0;
            f_short_r      <= 1'b0;
            f_cfo_r        <= 32'd0;
            rdy_r          <= 3'b000;
            d_old_r        <= 1'b0;
            v_st_r         <= V_IDLE;
            v_sel_r        <= 2'd0;
            v_x_r          <= 1'b0;
            v_deint_r      <= 1'b0;
            v_mcs_r        <= 3'd0;
            s1_v_r         <= 1'b0;
            s1_idx_r       <= 12'd0;
            s2_v_r         <= 1'b0;
            err_cell_short <= 1'b0;
            err_job        <= 1'b0;
        end else begin
            err_cell_short <= 1'b0;
            err_job        <= 1'b0;

            // ---- Stufe 1
            if ((in_demap || in_tail) && fo_valid && (fo_tag == TAG_CFO))
                f_cfo_r <= fo_data;
            case (f_st_r)
                F_IDLE: begin
                    if (!jq_empty) begin
                        f_job_r   <= jq_head[JW-2:0];
                        f_short_r <= 1'b0;
                        f_cfo_r   <= 32'd0;
                        if (jh_drop || jh_bad) begin
                            err_job <= jh_bad && !jh_drop;
                            f_st_r  <= F_FLUSH;
                        end else begin
                            f_st_r  <= F_ALLOC;
                        end
                    end
                end
                F_ALLOC: begin
                    if (sb_alloc_ok) begin
                        f_sel_r <= sb_alloc_sel;
                        f_st_r  <= F_DEMAP;
                    end
                end
                F_DEMAP: begin
                    if (dm_cell_hs && hd_end && !f_short_r) begin
                        f_short_r      <= 1'b1;
                        err_cell_short <= 1'b1;
                    end
                    if (dm_done)
                        f_st_r <= F_TAIL;
                end
                F_TAIL: begin
                    if (hd_end) begin
                        desc_r[f_sel_r] <= desc_new;
                        rdy_r[f_sel_r]  <= 1'b1;
                        f_st_r          <= F_IDLE;
                    end
                end
                F_FLUSH: begin
                    if (hd_end)
                        f_st_r <= F_IDLE;
                end
                default: f_st_r <= F_IDLE;
            endcase

            // ---- aeltere bereite Datenbank (Reihenfolge der Datenslots bleibt erhalten)
            if (tail_data)
                d_old_r <= oth_stays ? !f_sel_r[0] : f_sel_r[0];
            else if (take_data)
                d_old_r <= !pick_bank;

            // ---- Softbit-Pfad (nur eigene Bereiche)
            s1_v_r <= vit_sb_re && !v_x_r;
            if (vit_sb_re)
                s1_idx_r <= vit_sb_idx;
            s2_v_r <= s1_v_r;

            // ---- Stufe 2
            case (v_st_r)
                V_IDLE: begin
                    if (go_int) begin
                        v_sel_r         <= pick_sel;
                        v_x_r           <= 1'b0;
                        v_deint_r       <= pd_data;
                        v_mcs_r         <= pd_data ? pd_mcs : 3'd0;
                        rdy_r[pick_sel] <= 1'b0;
                        v_st_r          <= V_RUN;
                    end else if (go_x) begin
                        v_x_r     <= 1'b1;
                        v_deint_r <= 1'b0;
                        v_st_r    <= V_RUN;
                    end
                end
                default: begin                  // V_RUN
                    if (vit_fin) begin
                        v_x_r  <= 1'b0;
                        v_st_r <= V_IDLE;
                    end
                end
            endcase
        end
    end

    // ---------------------------------------------------------------- Zustand, Abgriffe
    assign vit_qlevel = {6'd0, {1'b0, rdy_r[0]} + {1'b0, rdy_r[1]} + {1'b0, rdy_r[2]}};
    assign busy       = (f_st_r != F_IDLE) || !jq_empty || (rdy_r != 3'b000) || (v_st_r != V_IDLE) ||
                        !dc_idle || vit_busy || dm_busy || (cf_level != 10'd0) || (sb_used != 3'b000);

    assign tap_cell_valid = dm_cell_hs;
    assign tap_cell_i     = dm_cell_i;
    assign tap_cell_q     = dm_cell_q;
    assign tap_soft_we    = dm_soft_we;
    assign tap_soft_sel   = f_sel_r;
    assign tap_soft_addr  = dm_soft_addr;
    assign tap_soft_data  = dm_soft_data;
    assign tap_fec_valid  = vit_sb_valid && !v_x_r && (v_st_r == V_RUN);
    assign tap_fec_data   = vit_sb_data;
    assign tap_dec_valid  = vit_out_valid && vit_out_ready && !v_x_r;
    assign tap_dec_data   = vit_out_data;
    assign tap_dec_last   = vit_out_last;
    assign tap_dec_act    = (v_st_r == V_RUN) && !v_x_r;
    assign tap_dec_sel    = (v_st_r == V_IDLE) ? pick_sel : v_sel_r;      // bei go_int: der gewaehlte
    assign tap_ev         = {dc_done, vit_fin && !v_x_r, go_int, ch_ready, dm_done, dm_start};
endmodule

`default_nettype wire
