// tb_ap20.v - Testbench AP-20: hnap_tx_coder + hnap_mapper, gespeist "wie die Software"
//
// Aufbau: axil_bfm -> hnap_axil_regs (TXMEM, Register, Commit/Latch) -> hnap_tx_coder
//         (+ hnap_ilv_rom Port a) -> tx_bit_ram -> hnap_mapper (+ hnap_symtab Port tx, hnap_cellmap)
// Die Testbench spielt nur die Rolle von hnap_tx_ctl (AP-22): sie arbeitet die Befehlsdatei von
// ap20_prep.py ab (Format dort), erzeugt sf_tick / ue_dlctrl_stb / Latch-Punkte und stellt die
// Auftraege; MCS, Zuweisungs-Nibbles, ULCTRL-Bytes und Registerwerte nimmt sie aus den Ausgaengen von
// hnap_axil_regs (lat_desc<p>, lat_assign<p>, lat_ulctrl, bs_syncinfo, ue_rach). Alle Stufen gehen in
// Dateien; verglichen wird ausserhalb (ap20_cmp.py / cmp) - die Testbench kennt keine Sollwerte.
// Protokollverletzungen (Deskriptor nicht gueltig, Tabelle passt nicht zum Kanal, sym_ovr, err,
// Zellenzahl) zaehlt sie und endet dann mit $fatal.
//
// Plusargs:
//   +ops=<datei>  +out=<praefix>
//   +pace=<0|1|2>  0 dichteste Folge; 1 Zufallspausen vor jedem Befehl, zufaellige AXI-Reihenfolge
//                  (AW/W) und BREADY-Verzoegerung; 2 jeder Coder-/Mapper-Auftrag erst auf smp_stb
//                  (Raster je +hnap_strobe_mode=0: 128 fest, =1: 390/391)
//   +ovl=<0|1>     1: Coder-Auftraege warten nicht auf done (Datei .ovl.ops); ein Mapper-Auftrag
//                  wartet nur, solange der Coder genau seinen Kanal noch codiert; kein Ruecklesen
//   +seed=<n>
// Ausgaben <praefix>.<x>.out: s0 (Bytes vor dem Scrambler, nur Auftraege mit Merker), s1 (Bytes am
// Codierer), s2 (Codebit-Index + Bit in Schreibreihenfolge), s3 (Bitspeicher nach dem Auftrag ueber
// den Leseport, nur ovl = 0), len (kind mcs Codebits je Auftrag), s4 (Symbolindizes), cnt (Zellen je
// Kanal), s5 ({belegt, mod, Index} je Bin), cell (I, Q je Bin), seq (Symbolnummer, Bin in
// Ausgabereihenfolge), tim (Taktzahlen); <praefix>.rpt: "fehler auftraege symbole zellen axi
// rueckgelesen gleichzeitig" (gleichzeitig = Takte, in denen der Coder schreibt und der Mapper liest).
`timescale 1ns/1ps
`default_nettype none

module tb_ap20;
    parameter ROM_DIR  = "../../rtl/rom/";
    parameter CROM_DIR = "../../rtl/rom/";       // FMT_M1-ROMs, seit Stufe 4 in rtl/rom/ (ARCH §17 W1)

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    integer cyc = 0;
    always @(posedge clk) cyc <= cyc + 1;

    // ---- Plusargs ------------------------------------------------------------------
    reg [1023:0] ops_file;
    reg [1023:0] out_pre;
    integer      pace;
    integer      ovl;
    /* verilator lint_off UNUSEDSIGNAL */
    integer      seed;                  // nur Zustand von $random
    /* verilator lint_on UNUSEDSIGNAL */

    reg [31:0] ops [0:65535];

    // ---- Strobe --------------------------------------------------------------------
    wire smp_stb;

    hnap_tb_strobe u_stb (
        .clk     (clk),
        .rst     (rst),
        .run     (1'b1),
        .smp_stb (smp_stb),
        .smp_cnt (),
        .mode_o  ()
    );

    // ---- AXI4-Lite -----------------------------------------------------------------
    wire [17:0] awaddr, araddr;
    wire        awvalid, awready, wvalid, wready, bvalid, bready, arvalid, arready, rvalid, rready;
    wire [31:0] wdata, rdata;
    wire [3:0]  wstrb;
    wire [1:0]  bresp, rresp;

    axil_bfm #(.AW(18)) u_bfm (
        .clk(clk), .awaddr(awaddr), .awvalid(awvalid), .awready(awready), .wdata(wdata), .wstrb(wstrb),
        .wvalid(wvalid), .wready(wready), .bresp(bresp), .bvalid(bvalid), .bready(bready),
        .araddr(araddr), .arvalid(arvalid), .arready(arready), .rdata(rdata), .rresp(rresp),
        .rvalid(rvalid), .rready(rready)
    );

    // ---- Register, TXMEM, Commit/Latch ---------------------------------------------
    reg         sf_tick = 1'b0;
    reg  [31:0] tb_tx = 32'd0;
    reg         ue_dlctrl_stb = 1'b0;
    reg  [31:0] ue_dlctrl = 32'd0;
    reg         lat_stb = 1'b0;
    reg         lat_par = 1'b0;
    reg  [5:0]  lat_mask = 6'd0;
    reg         lat_ucslot = 1'b0;
    reg         lat_last = 1'b0;
    reg         lat_need = 1'b0;
    reg         ue_ra_done = 1'b0;
    wire [39:0] lat_assign0, lat_assign1;
    wire [31:0] lat_desc0, lat_desc1;
    wire [26:0] lat_ulctrl;
    wire [16:0] ue_rach;
    wire [15:0] bs_syncinfo;
    wire [1:0]  commit_pending;
    wire        txm_en;
    wire        txm_par;
    wire [1:0]  txm_slot;
    wire [8:0]  txm_idx;
    wire        txm_valid;
    wire [7:0]  txm_byte;

    hnap_axil_regs u_regs (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
        .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
        .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
        .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .irq_o(),
        .xb_req(), .xb_we(), .xb_addr(), .xb_wdata(), .xb_wstrb(), .xb_ack(1'b0), .xb_rdata(32'd0),
        .rxq_level(13'd0), .rxq_rdata(32'd0), .rxq_pop(), .rxq_ovf(1'b0),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ctx_valid(16'd0), .ut_user(4'd0), .ut_valid(), .ut_mcs(), .ut_valid_vec(),
        .ctrl(), .role(), .compat(), .rxsel(), .loop_delay(), .loop_cfo(), .loop_gain(), .rate_shift(),
        .rx_offset_smp(), .ul_offset_smp(), .timing_advance(), .sched(), .ptt_cfg(), .sync_thr(),
        .ue_id(), .ue_rach(ue_rach), .bs_syncinfo(bs_syncinfo), .ring_ctrl(), .fec_job(), .trace_sel(),
        .tb_set_epoch_stb(), .tb_set_epoch(), .ctx_cmd_stb(), .ctx_cmd(), .fec_start(),
        .sf_tick(sf_tick), .lat_stb(lat_stb), .lat_par(lat_par), .lat_mask(lat_mask),
        .lat_ucslot(lat_ucslot), .lat_last(lat_last), .lat_need(lat_need),
        .lat_assign0(lat_assign0), .lat_assign1(lat_assign1), .lat_desc0(lat_desc0), .lat_desc1(lat_desc1),
        .lat_ulctrl(lat_ulctrl), .commit_pending(commit_pending), .commit_open(), .ue_ra_done(ue_ra_done),
        .st_lclk_alive(1'b0), .st_synced(1'b0), .st_synced_once(1'b0), .st_timebase_lost(1'b0),
        .st_ptt(1'b0), .st_sync_state(8'd0), .st_s1_tries(8'd0), .tb_tx(tb_tx), .tb_rx(32'd0),
        .t_abs(48'd0), .ue_syncinfo(32'd0), .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),
        .ue_dlctrl_raw0(32'd0), .ue_dlctrl_raw1(16'd0), .ring_wptr(32'd0), .fec_done(1'b0),
        .fec_crc_ok(1'b0), .sync_cfo(32'd0), .sync_e(38'd0), .sync_t(32'd0), .lat_loop(32'd0),
        .stat_lclk_hz(32'd0), .stat_strobe(18'd0), .ev_rach(1'b0), .ev_sync_gain(1'b0),
        .ev_sync_loss(1'b0), .ev_smp_tick(1'b0), .ev_trig(1'b0), .err_in(6'd0), .cnt_inc(10'd0),
        .vit_qlevel(8'd0)
    );

    // ---- Interleaver-ROM (Port a Sender, Port b unbenutzt) -------------------------
    wire        ilv_en;
    wire [2:0]  ilv_mcs;
    wire [11:0] ilv_i;
    wire [11:0] ilv_tab;

    hnap_ilv_rom #(
        .TAB_FILE ({ROM_DIR, "ilv_tab.hex"})
    ) u_ilv (
        .clk(clk), .a_en(ilv_en), .a_mcs(ilv_mcs), .a_i(ilv_i), .a_tab(ilv_tab),
        .b_en(1'b0), .b_mcs(3'd0), .b_i(12'd0), .b_tab()
    );

    // ---- Symboltabelle (Port tx) -----------------------------------------------------
    reg         role_ue = 1'b0;
    reg         st_req = 1'b0;
    reg  [2:0]  st_sf = 3'd0;
    reg  [5:0]  st_sym = 6'd0;
    wire        st_valid;
    wire [11:0] st_ent;
    wire        st_first;
    wire [1:0]  st_slot;
    wire [3:0]  st_type;

    hnap_symtab #(
        .INIT_FILE ({ROM_DIR, "symtab_v1.hex"})
    ) u_symtab (
        .clk(clk), .rst(rst), .role_ue(role_ue),
        .tx_req(st_req), .tx_sf(st_sf), .tx_sym(st_sym), .tx_valid(st_valid), .tx_ent(st_ent),
        .tx_type(st_type), .tx_slot(st_slot), .tx_pilot(), .tx_pn_reset(), .tx_first(st_first), .tx_last(),
        .rx_req(1'b0), .rx_sf(3'd0), .rx_sym(6'd0), .rx_valid(), .rx_ent(), .rx_type(), .rx_slot(),
        .rx_pilot(), .rx_pn_reset(), .rx_first(), .rx_last(),
        .xb_sel(1'b0), .xb_we(1'b0), .xb_addr(10'd0), .xb_wdata(32'd0), .xb_wstrb(4'd0), .xb_ack(), .xb_rdata()
    );

    // ---- Coder -----------------------------------------------------------------------
    reg         job_valid = 1'b0;
    wire        job_ready;
    reg  [2:0]  job_kind = 3'd0;
    reg  [2:0]  job_mcs = 3'd0;
    reg         job_par = 1'b0;
    reg  [1:0]  job_slot = 2'd0;
    wire [13:0] map_br_addr;
    wire        map_br_en;
    reg         tb_br_sel = 1'b0;
    reg         tb_br_en = 1'b0;
    reg  [13:0] tb_br_addr = 14'd0;
    wire        br_en   = tb_br_sel ? tb_br_en   : map_br_en;
    wire [13:0] br_addr = tb_br_sel ? tb_br_addr : map_br_addr;
    wire        br_bit;
    wire        cod_busy;
    wire        cod_done;
    wire        cod_err;
    wire [12:0] cod_len;
    wire        mon_pre_valid;
    wire [7:0]  mon_pre_byte;
    wire        mon_enc_valid;
    wire [7:0]  mon_enc_byte;
    wire        mon_bw_en;
    wire        mon_bw_bit;
    wire [12:0] mon_bw_idx;

    // Quellen der Steuerkanaele aus den Registerausgaengen (Aufgabe von hnap_tx_ctl)
    wire [39:0] src_assign = job_par ? lat_assign1 : lat_assign0;

    hnap_tx_coder u_coder (
        .clk(clk), .rst(rst),
        .job_valid(job_valid), .job_ready(job_ready), .job_kind(job_kind), .job_mcs(job_mcs),
        .job_par(job_par), .job_slot(job_slot),
        .src_assign(src_assign), .src_syncinfo(bs_syncinfo), .src_rach(ue_rach[15:0]),
        .src_ulctrl(lat_ulctrl[23:0]),
        .txm_en(txm_en), .txm_par(txm_par), .txm_slot(txm_slot), .txm_idx(txm_idx),
        .txm_valid(txm_valid), .txm_byte(txm_byte),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .br_en(br_en), .br_addr(br_addr), .br_bit(br_bit),
        .busy(cod_busy), .done(cod_done), .err(cod_err), .done_len(cod_len),
        .mon_pre_valid(mon_pre_valid), .mon_pre_byte(mon_pre_byte),
        .mon_enc_valid(mon_enc_valid), .mon_enc_byte(mon_enc_byte),
        .mon_bw_en(mon_bw_en), .mon_bw_addr(), .mon_bw_bit(mon_bw_bit), .mon_bw_idx(mon_bw_idx)
    );

    // ---- Mapper ----------------------------------------------------------------------
    reg         sym_start = 1'b0;
    reg  [11:0] sym_ent = 12'd0;
    reg         sym_en = 1'b0;
    reg         sym_first = 1'b0;
    reg  [2:0]  sym_kind = 3'd0;
    reg  [2:0]  sym_mcs = 3'd0;
    reg  [1:0]  sym_slot = 2'd0;
    wire        sym_busy;
    wire        sym_done;
    wire        sym_ovr;
    wire [5:0]  sym_ncell;
    wire [9:0]  ch_ncell;
    wire        cell_valid;
    wire [5:0]  cell_bin;
    wire [19:0] cell_i;
    wire [19:0] cell_q;
    wire [7:0]  cell_sym;
    wire [1:0]  cell_mod;

    hnap_mapper #(
        .QPSK_FILE   ({CROM_DIR, "const_qpsk_s20p8.hex"}),
        .QAM16_FILE  ({CROM_DIR, "const_qam16_s20p8.hex"}),
        .QAM64_FILE  ({CROM_DIR, "const_qam64_s20p8.hex"}),
        .QAM256_FILE ({CROM_DIR, "const_qam256_s20p8.hex"}),
        .S0_FILE     ({ROM_DIR, "s0_sign.hex"}),
        .S1_FILE     ({ROM_DIR, "s1_sign.hex"})
    ) u_mapper (
        .clk(clk), .rst(rst),
        .sym_start(sym_start), .sym_ent(sym_ent), .sym_en(sym_en), .sym_first(sym_first),
        .sym_kind(sym_kind), .sym_mcs(sym_mcs), .sym_slot(sym_slot),
        .sym_busy(sym_busy), .sym_done(sym_done), .sym_ovr(sym_ovr), .sym_ncell(sym_ncell),
        .ch_ncell(ch_ncell),
        .br_en(map_br_en), .br_addr(map_br_addr), .br_bit(br_bit),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q),
        .cell_sym(cell_sym), .cell_mod(cell_mod)
    );

    // ---- Mitschriften ----------------------------------------------------------------
    integer f_s0, f_s1, f_s2, f_s3, f_len, f_s4, f_cnt, f_s5, f_cell, f_seq, f_tim, f_rpt;
    reg        files_open = 1'b0;
    reg        s0_dump_r = 1'b0;      // gilt fuer den zuletzt angenommenen Coder-Auftrag
    reg        sym_dump = 1'b0;
    reg [10:0] sym_tag [0:63];
    reg [19:0] sym_ci  [0:63];
    reg [19:0] sym_cq  [0:63];
    integer    symno = 0;
    integer    n_cells_sym = 0;
    integer    n_err = 0;
    integer    n_code = 0;
    integer    n_symjobs = 0;
    integer    n_cells = 0;
    integer    n_axw = 0;
    integer    n_rb = 0;
    integer    n_conc = 0;
    reg        after_done = 1'b0;
    reg        pend_s0 = 1'b0;        // Merker des naechsten Auftrags (gesetzt vor job_valid)
    reg [2:0]  run_kind = 3'd7;       // laufender Coder-Auftrag
    reg [1:0]  run_slot = 2'd0;
    reg [2:0]  run_mcs = 3'd0;
    integer    run_t0 = 0;
    integer    max_code [0:63];       // Index kind*8 + mcs
    integer    max_sym;
    integer    max_sym_mod [0:3];

    always @(posedge clk) begin
        if (files_open) begin
            if (job_valid && job_ready) begin
                s0_dump_r = pend_s0;
                run_kind  = job_kind;
                run_slot  = job_slot;
                run_mcs   = job_mcs;
                run_t0    = cyc;
            end
            if (mon_pre_valid && s0_dump_r)
                $fdisplay(f_s0, "%02x", mon_pre_byte);
            if (mon_enc_valid)
                $fdisplay(f_s1, "%02x", mon_enc_byte);
            if (mon_bw_en)
                $fdisplay(f_s2, "%04x %0d", mon_bw_idx, mon_bw_bit);
            if (cod_done) begin
                $fdisplay(f_len, "%0d %0d %0d", run_kind, run_mcs, cod_len);
                if (cyc - run_t0 > max_code[{run_kind, run_mcs}])
                    max_code[{run_kind, run_mcs}] = cyc - run_t0;
                n_code = n_code + 1;
                if (cod_err) n_err = n_err + 1;
            end
            if (cell_valid) begin
                $fdisplay(f_s4, "%02x", cell_sym);
                if (sym_dump)
                    $fdisplay(f_seq, "%0d %0d", symno, cell_bin);
                sym_tag[cell_bin] = {1'b1, cell_mod, cell_sym};
                sym_ci[cell_bin]  = cell_i;
                sym_cq[cell_bin]  = cell_q;
                n_cells_sym = n_cells_sym + 1;
                n_cells     = n_cells + 1;
            end
            if (sym_ovr) n_err = n_err + 1;
            // N1/AP-21: keine Zelle nach sym_done (= cell_end) bis zum naechsten Auftrag
            if (cell_valid && after_done) begin
                $display("tb_ap20: Zelle nach sym_done");
                n_err = n_err + 1;
            end
            if (sym_start) after_done = 1'b0;
            if (sym_done)  after_done = 1'b1;
            // Gleichzeitigkeit: Coder schreibt, waehrend der Mapper liest
            if (mon_bw_en && map_br_en) n_conc = n_conc + 1;
        end
    end

    // ---- Hilfen ------------------------------------------------------------------------
    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    integer gap;
    task pause_job;                 // vor einem Coder-/Mapper-Auftrag
        begin
            if (pace == 1) begin
                gap = {$random(seed)} % 41;
                repeat (gap) tick;
            end else if (pace == 2) begin
                tick;
                while (!smp_stb) tick;
            end
        end
    endtask

    task pause_small;               // vor Register-/Latch-Befehlen
        begin
            if (pace == 1) begin
                gap = {$random(seed)} % 4;
                repeat (gap) tick;
            end
        end
    endtask

    function [7:0] desc_byte;
        input        par;
        input [1:0]  slot;
        reg   [31:0] d;
        begin
            d = par ? lat_desc1 : lat_desc0;
            desc_byte = d[8 * slot +: 8];
        end
    endfunction

    function is_data_kind;
        input [2:0] k;
        begin
            is_data_kind = (k == 3'd0) || (k == 3'd3);
        end
    endfunction

    // ---- Befehle -----------------------------------------------------------------------
    reg  [1:0]  resp;
    reg  [7:0]  db;
    integer     i;
    integer     t0;
    integer     dt;
    integer     rb_len;
    reg  [13:0] rb_base;
    reg  [1:0]  last_mod;

    task do_axw;
        input [17:0] addr;
        input [31:0] data;
        reg   [1:0]  mode;
        integer      g;
        begin
            pause_small;
            mode = 2'd0;
            g = 0;
            if (pace == 1) begin
                g = {$random(seed)} % 3;
                mode = g[1:0];
                g = {$random(seed)} % 3;
                u_bfm.b_delay = {$random(seed)} % 3;
            end
            u_bfm.write(addr, data, 4'hF, mode, g, resp);
            if (resp != 2'b00) begin
                $display("tb_ap20: AXI-Antwort %0d bei %05x", resp, addr);
                n_err = n_err + 1;
            end
            n_axw = n_axw + 1;
        end
    endtask

    task do_code;
        /* verilator lint_off UNUSEDSIGNAL */
        input [31:0] cw;                    // Befehlswort, nicht alle Bits belegt
        /* verilator lint_on UNUSEDSIGNAL */
        begin
            pause_job;
            while (!job_ready) tick;
            job_kind = cw[2:0];
            job_slot = cw[5:4];
            job_par  = cw[8];
            job_mcs  = 3'd0;
            pend_s0  = cw[12];
            if (is_data_kind(cw[2:0])) begin
                db = desc_byte(cw[8], cw[5:4]);
                job_mcs = db[6:4];
                if (!db[7] || db[3:0] != 4'd0) begin
                    $display("tb_ap20: Deskriptor Paritaet %0d Slot %0d nicht gueltig", cw[8], cw[5:4]);
                    n_err = n_err + 1;
                end
            end
            if (cw[2:0] == 3'd4 && !(lat_ulctrl[24] && lat_ulctrl[25] == cw[4] && lat_ulctrl[26] == cw[8])) begin
                $display("tb_ap20: lat_ulctrl %07x passt nicht zum Auftrag", lat_ulctrl);
                n_err = n_err + 1;
            end
            if (cw[2:0] == 3'd5 && !ue_rach[16]) begin
                $display("tb_ap20: send_ra nicht gesetzt");
                n_err = n_err + 1;
            end
            job_valid = 1'b1;
            tick;                                   // job_ready = 1: in dieser Flanke angenommen
            job_valid = 1'b0;
            if (cw[2:0] == 3'd5) begin              // RA-Burst uebernommen -> send_ra loeschen
                ue_ra_done = 1'b1;
                tick;
                ue_ra_done = 1'b0;
            end
            if (ovl == 0) begin
                while (!cod_done) tick;
                rb_len = {19'd0, cod_len};
                tick;                               // Mitschrift sieht den letzten Schreibzugriff
                // Bitspeicher ueber den Leseport auslesen (br_bit einen Takt nach br_en)
                if (is_data_kind(cw[2:0]))
                    rb_base = {1'b0, cw[4], 12'd0};
                else
                    rb_base = {1'b1, 2'b00, cw[2:0], (cw[2:0] == 3'd4) ? cw[4] : 1'b0, 7'd0};
                tb_br_sel  = 1'b1;
                tb_br_en   = 1'b1;
                tb_br_addr = rb_base;
                for (i = 0; i < rb_len; i = i + 1) begin
                    tick;
                    $fdisplay(f_s3, "%0d", br_bit);
                    tb_br_addr = rb_base + i[13:0] + 14'd1;
                end
                tb_br_en  = 1'b0;
                tb_br_sel = 1'b0;
                n_rb = n_rb + rb_len;
            end
        end
    endtask

    task do_sym;
        /* verilator lint_off UNUSEDSIGNAL */
        input [31:0] sw;                    // Befehlswort, nicht alle Bits belegt
        /* verilator lint_on UNUSEDSIGNAL */
        begin
            st_req = 1'b1;
            st_sf  = sw[10:8];
            st_sym = sw[5:0];
            tick;
            st_req = 1'b0;
            while (!st_valid) tick;
            // Kanal noch in Arbeit beim Coder (ovl): warten, bis er fertig ist
            while (sw[12] && cod_busy && run_kind == sw[15:13] && run_slot == sw[17:16]) tick;
            pause_job;
            for (i = 0; i < 64; i = i + 1) begin
                sym_tag[i] = 11'd0;
                sym_ci[i]  = 20'd0;
                sym_cq[i]  = 20'd0;
            end
            n_cells_sym = 0;
            if (sym_busy) n_err = n_err + 1;
            sym_dump  = sw[19];
            sym_ent   = st_ent;
            sym_en    = sw[12];
            sym_first = st_first;
            sym_kind  = sw[15:13];
            sym_slot  = sw[17:16];
            sym_mcs   = 3'd0;
            if (sw[12]) begin
                if (st_first != sw[20]) begin
                    $display("tb_ap20: first_of_slot der Tabelle (sf %0d sym %0d) passt nicht zum Kanal", sw[10:8], sw[5:0]);
                    n_err = n_err + 1;
                end
                if (is_data_kind(sw[15:13])) begin
                    db = desc_byte(sw[18], sw[17:16]);
                    sym_mcs = db[6:4];
                    if (!db[7] || db[3:0] != 4'd0 || st_type != 4'd2 || st_slot != sw[17:16]) begin
                        $display("tb_ap20: Datensymbol sf %0d sym %0d: Deskriptor/Tabelle passen nicht", sw[10:8], sw[5:0]);
                        n_err = n_err + 1;
                    end
                end
            end
            sym_start = 1'b1;
            t0 = cyc;
            tick;
            sym_start = 1'b0;
            while (!sym_done) tick;
            dt = cyc - t0;
            tick;                                   // Mitschrift sieht die letzte Zelle
            if (dt > max_sym) max_sym = dt;
            if (n_cells_sym > 0) begin
                last_mod = sym_tag[cell_bin][9:8];
                if (dt > max_sym_mod[last_mod]) max_sym_mod[last_mod] = dt;
            end
            if (n_cells_sym != {26'd0, sym_ncell}) n_err = n_err + 1;
            if (sw[19]) begin
                for (i = 0; i < 64; i = i + 1) begin
                    $fdisplay(f_s5, "%03x", sym_tag[i]);
                    $fdisplay(f_cell, "%05x %05x", sym_ci[i], sym_cq[i]);
                end
            end
            symno = symno + 1;
            n_symjobs = n_symjobs + 1;
        end
    endtask

    // ---- Ablauf ------------------------------------------------------------------------
    integer    pc;
    reg [31:0] w;
    reg [31:0] w2;
    reg        fin;

    initial begin
        if (!$value$plusargs("ops=%s", ops_file)) $fatal(1, "tb_ap20: +ops fehlt");
        if (!$value$plusargs("out=%s", out_pre))  $fatal(1, "tb_ap20: +out fehlt");
        if (!$value$plusargs("pace=%d", pace)) pace = 0;
        if (!$value$plusargs("ovl=%d", ovl)) ovl = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        $readmemh(ops_file, ops);
        f_s0   = $fopen({out_pre, ".s0.out"}, "w");
        f_s1   = $fopen({out_pre, ".s1.out"}, "w");
        f_s2   = $fopen({out_pre, ".s2.out"}, "w");
        f_s3   = $fopen({out_pre, ".s3.out"}, "w");
        f_len  = $fopen({out_pre, ".len.out"}, "w");
        f_s4   = $fopen({out_pre, ".s4.out"}, "w");
        f_cnt  = $fopen({out_pre, ".cnt.out"}, "w");
        f_s5   = $fopen({out_pre, ".s5.out"}, "w");
        f_cell = $fopen({out_pre, ".cell.out"}, "w");
        f_seq  = $fopen({out_pre, ".seq.out"}, "w");
        f_tim  = $fopen({out_pre, ".tim.out"}, "w");
        f_rpt  = $fopen({out_pre, ".rpt"}, "w");
        for (i = 0; i < 64; i = i + 1) max_code[i] = 0;
        for (i = 0; i < 4; i = i + 1) max_sym_mod[i] = 0;
        max_sym = 0;
        repeat (8) tick;
        rst = 1'b0;
        repeat (4) tick;
        files_open = 1'b1;
        tick;
        pc  = 0;
        fin = 1'b0;
        while (!fin) begin
            w  = ops[pc];
            w2 = ops[pc + 1];
            case (w[31:28])
                4'd1: begin
                    do_axw(w[17:0], w2);
                    if (w[17:0] == 18'h00014) role_ue = w2[0];      // ROLE.role_tx -> Symboltabelle
                    pc = pc + 2;
                end
                4'd2: begin
                    pause_small;
                    tb_tx = {13'd0, w[2:0], 16'd0};
                    sf_tick = 1'b1;
                    tick;
                    sf_tick = 1'b0;
                    pc = pc + 1;
                end
                4'd3: begin
                    pause_small;
                    ue_dlctrl = {7'd0, w[0], 24'd0};
                    ue_dlctrl_stb = 1'b1;
                    tick;
                    ue_dlctrl_stb = 1'b0;
                    pc = pc + 1;
                end
                4'd4: begin
                    pause_small;
                    // Software hat vor dem Latch-Punkt COMMIT geschrieben: pending muss stehen
                    if (!commit_pending[w[0]]) begin
                        $display("tb_ap20: Latch-Punkt ohne COMMIT (Paritaet %0d)", w[0]);
                        n_err = n_err + 1;
                    end
                    lat_par    = w[0];
                    lat_mask   = w[6:1];
                    lat_ucslot = w[7];
                    lat_last   = w[8];
                    lat_need   = w[9];
                    lat_stb    = 1'b1;
                    tick;
                    lat_stb    = 1'b0;
                    pc = pc + 1;
                end
                4'd5: begin do_code(w); pc = pc + 1; end
                4'd6: begin do_sym(w);  pc = pc + 1; end
                4'd7: begin
                    $fdisplay(f_cnt, "%0d", ch_ncell);
                    pc = pc + 1;
                end
                4'd0: fin = 1'b1;
                default: $fatal(1, "tb_ap20: unbekannter Befehl %08x bei %0d", w, pc);
            endcase
        end
        while (cod_busy) tick;
        repeat (4) tick;
        for (i = 0; i < 64; i = i + 1)
            if (max_code[i] != 0)
                $fdisplay(f_tim, "code %0d %0d %0d", i / 8, i % 8, max_code[i]);
        for (i = 0; i < 4; i = i + 1)
            if (max_sym_mod[i] != 0)
                $fdisplay(f_tim, "sym_mod %0d %0d", i, max_sym_mod[i]);
        $fdisplay(f_tim, "sym_max %0d", max_sym);
        $fdisplay(f_rpt, "%0d %0d %0d %0d %0d %0d %0d", n_err, n_code, n_symjobs, n_cells, n_axw, n_rb, n_conc);
        $fclose(f_s0); $fclose(f_s1); $fclose(f_s2); $fclose(f_s3); $fclose(f_len); $fclose(f_s4);
        $fclose(f_cnt); $fclose(f_s5); $fclose(f_cell); $fclose(f_seq); $fclose(f_tim); $fclose(f_rpt);
        if (n_err != 0) begin
            $display("HNAP_TB_RESULT ap20 FAIL protokollfehler=%0d", n_err);
            $fatal(1, "tb_ap20: Protokollfehler");
        end
        $display("HNAP_TB_RESULT ap20 DONE code=%0d sym=%0d zellen=%0d axi=%0d", n_code, n_symjobs, n_cells, n_axw);
        $finish;
    end
endmodule

`default_nettype wire
