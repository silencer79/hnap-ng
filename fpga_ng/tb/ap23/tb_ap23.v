// tb_ap23.v - Testbench fuer rtl/hnap_rx_backend.v (AP-23) mit hnap_ilv_rom (Port b) und hnap_rxq
//
// Skriptgesteuert: +cmd=<datei> ist eine $readmemh-Datei mit +ncmd 64-bit-Befehlen (erzeugt von
// ap23_prep.py aus den Zellen des Golden-Models bzw. aus konstruierten Kanaelen). Die Testbench
// rechnet keinen Sollwert: sie treibt die Ports und schreibt alles, was an den Ports des Backends
// erscheint, in eine Protokolldatei (+log=); ap23_check.py vergleicht sie mit den C-Vektoren
// (Ebene A) bzw. dem Golden-Model (Ebene B).
//
// Befehle ([63:60] = Code):
//   1 CELL  [31:0] {I, Q}             -> Zellen-FIFO tag 0
//   2 CFO   [31:0]                    -> Zellen-FIFO tag 1
//   3 END   [31:0] {timing, rssi}     -> Zellen-FIFO tag 2 (Kanalende-Marke)
//   4 JOB   [39:0] {drop, flags[5:0], parity, slot[1:0], sf[2:0], frame[15:0], userid[3:0],
//                   mcs[2:0], type[3:0]}
//   5 TIME  [47:0]  warten, bis der Strobe-Zaehler >= Wert ist (nur Rastermodi 2, 3)
//   6 IDLE          warten, bis das Backend ruht (busy = 0, kein x-Auftrag)
//   7 CFG   [3:0] ue_userid, [4] compat_lce
//   8 XJOB  [11:0] nsteps, [12] punct, [13] deint, [16:14] mcs, [59:32] Offset in +xs=
//   9 WAIT  [30:0] Takte
//   A MARK  [31:0] Kennung -> Protokollzeile "K"
//   B RAW   [33:32] tag, [31:0] Daten -> Zellen-FIFO (fuer reservierte Eintraege, tag 3)
//   F ENDE des Skripts
//
// Modi (+mode=):
//   0  dichteste Folge: jeder Befehl im naechsten Takt, Zellen mit cf_ready (VR)
//   1  Zufallspausen vor Befehlen, zufaelliger Gegendruck auf der RXQ-Schreibseite und am
//      x-Byteausgang, zufaellige Latenz des x-Softbit-Ports (1..4), RXQ-Leser zufaellig
//   2  Strobe-Raster 128 Takte fest, 3  Strobe-Raster 390/391 im Wechsel:
//      hoechstens ein Zugriff (Zelle/Marke/Auftrag) je Strobe, TIME gilt, Zellen ohne
//      Gegendruck (V-Strom; ein Eintrag bei vollem FIFO geht verloren -> err_cell_ovf)
//
// Der x-Auftraggeber (FEC-Job) wird nachgebildet: Softbit-Anforderung -> bei deint = 1 ROM-Port b
// ueber x_rom_* (Latenz 1) -> Wert aus +xs= an Offset + Adresse, Antwort nach 1..4 Takten.
//
// Protokollzeilen (eine je Ereignis, in Taktreihenfolge):
//   K <id> <takt>                          Markierung
//   J <takt> <auftrag hex>                 Auftrag angenommen
//   M <takt> <tag> <cf_level>              Marke (tag 1, 2, 3) angenommen
//   C <i hex> <q hex>                      Zelle vom Demapper angenommen
//   S <sel> <addr hex> <data hex>          Softbit geschrieben
//   H <sym hex>                            harte Entscheidung
//   E <takt> <ev hex> <vit_qlevel> <cf_level> <dec_sel>   Ereignisse tap_ev
//   F <data hex>                           Softbit an den Dekoder (eigener Bereich)
//   B <data hex> <last>                    Dekoderbyte (eigener Bereich)
//   D <takt> <ue_dlctrl> <raw0> <raw1>     ue_dlctrl_stb
//   I <takt> <ue_syncinfo>                 ue_syncinfo_stb
//   N <takt> <cnt_crc hex>                 Zaehlerpulse
//   Q <wort hex>                           aus hnap_rxq gelesenes Wort
//   X <data hex> <last>                    Byte am x-Ausgang
//   Y <takt> <0|1>                         x-Auftrag angenommen (1) / letztes Byte (0)
//   R <takt> <fehler hex>                  [0] cell_ovf [1] cell_short [2] job [3] len [4] rxq_ovf
//   Z ...                                  Summenzeile
// Exit-Code 0, wenn das Skript vollstaendig lief und keine Protokollverletzung auftrat:
// Demapper schreibt in den Bereich, den der Dekoder gerade liest (Kollision), x-Softbit-Port
// ausserhalb von x_active oder mit mehr als 8 offenen Anforderungen, x_out_valid ausserhalb
// x_active, Watchdog. Die inhaltliche Pruefung macht ap23_check.py.
`timescale 1ns/1ps
`default_nettype none

module tb_ap23;
    parameter CMD_DEPTH = 262144;
    parameter XS_DEPTH  = 262144;
    parameter WD_CYCLES = 4000000;      // Takte ohne Fortschritt bis zum Abbruch

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0] cmd_mem [0:CMD_DEPTH-1];
    reg [7:0]  xs_mem  [0:XS_DEPTH-1];

    reg [1023:0] cmd_file;
    reg [1023:0] xs_file;
    reg [1023:0] log_file;
    integer ncmd;
    integer nxs;
    integer mode;
    integer seed;
    integer fd;

    // ---------------------------------------------------------------- DUT-Signale
    reg         compat_lce;
    reg  [3:0]  ue_userid;
    reg         job_valid;
    wire        job_ready;
    reg  [39:0] job_word;
    reg         cf_valid;
    wire        cf_ready;
    reg  [1:0]  cf_tag;
    reg  [31:0] cf_data;
    wire [9:0]  cf_level;
    wire        ilv_en;
    wire [2:0]  ilv_mcs;
    wire [11:0] ilv_i;
    wire [11:0] ilv_tab;
    wire        be_wr_valid;
    wire        be_wr_ready;
    wire [31:0] be_wr_data;
    wire        be_wr_last;
    wire [31:0] ue_dlctrl;
    wire        ue_dlctrl_stb;
    wire [31:0] ue_dlctrl_raw0;
    wire [15:0] ue_dlctrl_raw1;
    wire [31:0] ue_syncinfo;
    wire        ue_syncinfo_stb;
    wire [7:0]  cnt_crc;
    wire [7:0]  vit_qlevel;
    wire        busy;
    wire        err_cell_ovf;
    wire        err_cell_short;
    wire        err_job;
    wire        err_len;
    reg         x_job_valid;
    wire        x_job_ready;
    reg  [11:0] x_job_nsteps;
    reg         x_job_punct;
    reg         x_deint;
    reg  [2:0]  x_mcs;
    wire        x_active;
    wire        x_sb_re;
    wire [11:0] x_sb_idx;
    reg         x_sb_valid;
    reg  [7:0]  x_sb_data;
    wire        x_rom_en;
    wire [2:0]  x_rom_mcs;
    wire [11:0] x_rom_i;
    wire [11:0] x_rom_tab;
    wire        x_out_valid;
    wire [7:0]  x_out_data;
    wire        x_out_last;
    reg         x_out_ready;
    wire        tap_cell_valid;
    wire [15:0] tap_cell_i;
    wire [15:0] tap_cell_q;
    wire        tap_soft_we;
    wire [1:0]  tap_soft_sel;
    wire [11:0] tap_soft_addr;
    wire [7:0]  tap_soft_data;
    wire        tap_hard_valid;
    wire [7:0]  tap_hard_sym;
    wire        tap_fec_valid;
    wire [7:0]  tap_fec_data;
    wire        tap_dec_valid;
    wire [7:0]  tap_dec_data;
    wire        tap_dec_last;
    wire        tap_dec_act;
    wire [1:0]  tap_dec_sel;
    wire [5:0]  tap_ev;

    // x-Auftraggeber: ROM-Port b kombinatorisch aus der Softbit-Anforderung
    assign x_rom_en  = x_sb_re && x_deint;
    assign x_rom_mcs = x_mcs;
    assign x_rom_i   = x_sb_idx;

    hnap_rx_backend dut (
        .clk(clk), .rst(rst),
        .compat_lce(compat_lce), .ue_userid(ue_userid),
        .job_valid(job_valid), .job_ready(job_ready),
        .job_type(job_word[3:0]), .job_mcs(job_word[6:4]), .job_drop(job_word[39]),
        .job_userid(job_word[10:7]), .job_frame(job_word[26:11]), .job_sf(job_word[29:27]),
        .job_slot(job_word[31:30]), .job_parity(job_word[32]), .job_flags(job_word[38:33]),
        .cf_valid(cf_valid), .cf_ready(cf_ready), .cf_tag(cf_tag), .cf_data(cf_data),
        .cf_level(cf_level),
        .ilv_en(ilv_en), .ilv_mcs(ilv_mcs), .ilv_i(ilv_i), .ilv_tab(ilv_tab),
        .rxq_wr_valid(be_wr_valid), .rxq_wr_ready(be_wr_ready),
        .rxq_wr_data(be_wr_data), .rxq_wr_last(be_wr_last),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb),
        .ue_dlctrl_raw0(ue_dlctrl_raw0), .ue_dlctrl_raw1(ue_dlctrl_raw1),
        .ue_syncinfo(ue_syncinfo), .ue_syncinfo_stb(ue_syncinfo_stb),
        .cnt_crc(cnt_crc), .vit_qlevel(vit_qlevel), .busy(busy),
        .err_cell_ovf(err_cell_ovf), .err_cell_short(err_cell_short),
        .err_job(err_job), .err_len(err_len),
        .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
        .x_job_punct(x_job_punct), .x_active(x_active),
        .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data),
        .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab),
        .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last),
        .x_out_ready(x_out_ready),
        .tap_cell_valid(tap_cell_valid), .tap_cell_i(tap_cell_i), .tap_cell_q(tap_cell_q),
        .tap_soft_we(tap_soft_we), .tap_soft_sel(tap_soft_sel), .tap_soft_addr(tap_soft_addr),
        .tap_soft_data(tap_soft_data), .tap_hard_valid(tap_hard_valid), .tap_hard_sym(tap_hard_sym),
        .tap_fec_valid(tap_fec_valid), .tap_fec_data(tap_fec_data),
        .tap_dec_valid(tap_dec_valid), .tap_dec_data(tap_dec_data), .tap_dec_last(tap_dec_last),
        .tap_dec_act(tap_dec_act), .tap_dec_sel(tap_dec_sel), .tap_ev(tap_ev)
    );

    // Port a des ROM gehoert dem Sender: hier unbenutzt
    /* verilator lint_off UNUSEDSIGNAL */
    wire [11:0] ilv_a_tab;
    /* verilator lint_on UNUSEDSIGNAL */
    hnap_ilv_rom u_ilv (
        .clk(clk),
        .a_en(1'b0), .a_mcs(3'd0), .a_i(12'd0), .a_tab(ilv_a_tab),
        .b_en(ilv_en), .b_mcs(ilv_mcs), .b_i(ilv_i), .b_tab(ilv_tab)
    );

    // RXQ mit (im Modus 1 zufaelligem) Gegendruck auf der Schreibseite
    reg         thr;
    wire        q_wr_ready;
    wire [12:0] q_level;
    wire [31:0] q_rd_data;
    reg         q_rd_pop;
    wire        q_ovf;
    wire [31:0] q_n_drop;
    assign be_wr_ready = q_wr_ready && thr;

    hnap_rxq u_rxq (
        .clk(clk), .rst(rst),
        .wr_valid(be_wr_valid && thr), .wr_ready(q_wr_ready),
        .wr_data(be_wr_data), .wr_last(be_wr_last),
        .level(q_level), .rd_data(q_rd_data), .rd_pop(q_rd_pop),
        .ovf(q_ovf), .n_drop(q_n_drop)
    );

    // Strobe-Raster (Modi 2, 3)
    integer    stb_cnt;
    reg        stb_ph;
    reg        smp_stb;
    reg [47:0] smp_cnt;

    // ---------------------------------------------------------------- Zustand der Testbench
    integer    pc;
    integer    cyc;
    integer    gap_cnt;
    integer    wd;
    integer    n_coll;          // Demapper schreibt in den Bereich, den der Dekoder liest
    integer    n_ovl;           // Takte: Demapper schreibt Datenbank, Dekoder liest die andere
    integer    n_xerr;
    integer    max_lvl;
    integer    max_q;
    integer    n_cells;
    integer    n_jobs;
    integer    n_qwords;
    integer    n_err_ev;
    reg [63:0] cur;
    reg [3:0]  op;
    reg        done_script;
    reg        fin;
    integer    idle_cnt;
    reg [31:0] rnd;
    reg [27:0] xoff_pend;
    reg [27:0] xoff;
    reg        x_deint_pend;
    reg [2:0]  x_mcs_pend;
    reg        raster;
    reg        can_push;

    // x-Softbit-Server
    reg        xs_v1;
    reg [11:0] xs_idx1;
    reg [7:0]  xq_dat [0:15];
    integer    xq_due [0:15];
    integer    xq_wr;
    integer    xq_rd;
    integer    xq_cnt;
    integer    this_lat;
    /* verilator lint_off UNUSEDSIGNAL */
    integer    xaddr_i;             // Adresse in xs_mem (nur die unteren 18 bit werden gebraucht)
    /* verilator lint_on UNUSEDSIGNAL */
    integer    x_open;

    task rnd_step;
        begin
            rnd = rnd ^ (rnd << 13);
            rnd = rnd ^ (rnd >> 17);
            rnd = rnd ^ (rnd << 5);
        end
    endtask

    initial begin
        if (!$value$plusargs("cmd=%s", cmd_file)) $fatal(1, "tb_ap23: +cmd fehlt");
        if (!$value$plusargs("ncmd=%d", ncmd)) $fatal(1, "tb_ap23: +ncmd fehlt");
        if (!$value$plusargs("log=%s", log_file)) $fatal(1, "tb_ap23: +log fehlt");
        if (!$value$plusargs("mode=%d", mode)) mode = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if (mode < 0 || mode > 3) $fatal(1, "tb_ap23: +mode ausserhalb 0..3");
        if (ncmd < 1 || ncmd > CMD_DEPTH) $fatal(1, "tb_ap23: +ncmd ausserhalb");
        $readmemh(cmd_file, cmd_mem, 0, ncmd - 1);
        if ($value$plusargs("xs=%s", xs_file)) begin
            if (!$value$plusargs("nxs=%d", nxs)) $fatal(1, "tb_ap23: +nxs fehlt");
            if (nxs < 1 || nxs > XS_DEPTH) $fatal(1, "tb_ap23: +nxs ausserhalb");
            $readmemh(xs_file, xs_mem, 0, nxs - 1);
        end
        fd = $fopen(log_file, "w");
        if (fd == 0) $fatal(1, "tb_ap23: Protokolldatei nicht schreibbar");
        rnd = seed[31:0] ^ 32'h2545f491;
        if (rnd == 32'd0) rnd = 32'd1;
        raster = (mode >= 2);
    end

    initial begin
        rst = 1'b1;
        compat_lce = 1'b0; ue_userid = 4'd2;
        job_valid = 1'b0; job_word = 40'd0;
        cf_valid = 1'b0; cf_tag = 2'd0; cf_data = 32'd0;
        x_job_valid = 1'b0; x_job_nsteps = 12'd0; x_job_punct = 1'b0; x_deint = 1'b0; x_mcs = 3'd0;
        x_sb_valid = 1'b0; x_sb_data = 8'd0; x_out_ready = 1'b1;
        thr = 1'b1; q_rd_pop = 1'b0;
        stb_cnt = 16; stb_ph = 1'b0; smp_stb = 1'b0; smp_cnt = 48'd0;
        pc = 0; cyc = 0; gap_cnt = 0; wd = 0; n_coll = 0; n_ovl = 0; n_xerr = 0; max_lvl = 0; max_q = 0;
        n_cells = 0; n_jobs = 0; n_qwords = 0; n_err_ev = 0;
        cur = 64'd0; op = 4'd0; done_script = 1'b0; fin = 1'b0; idle_cnt = 0;
        xoff_pend = 28'd0; xoff = 28'd0; x_deint_pend = 1'b0; x_mcs_pend = 3'd0; can_push = 1'b0;
        xs_v1 = 1'b0; xs_idx1 = 12'd0;
        xq_wr = 0; xq_rd = 0; xq_cnt = 0; this_lat = 1; xaddr_i = 0; x_open = 0;
        repeat (4) @(negedge clk);
        rst = 1'b0;
    end

    always @(posedge clk) begin
        if (!rst && !fin) begin
            cyc <= cyc + 1;
            wd  <= wd + 1;
            if (wd > WD_CYCLES) begin
                $fdisplay(fd, "Z WATCHDOG pc=%0d cyc=%0d", pc, cyc);
                $fclose(fd);
                $fatal(1, "tb_ap23: Watchdog bei Befehl %0d", pc);
            end

            // ------------------------------------------------ Strobe
            smp_stb <= 1'b0;
            if (raster) begin
                if (stb_cnt == 0) begin
                    smp_stb <= 1'b1;
                    smp_cnt <= smp_cnt + 48'd1;
                    if (mode == 2) stb_cnt <= 127;
                    else           stb_cnt <= stb_ph ? 390 : 389;
                    stb_ph <= ~stb_ph;
                end else begin
                    stb_cnt <= stb_cnt - 1;
                end
            end

            // ------------------------------------------------ Protokoll (Reihenfolge je Takt fest)
            if (job_valid && job_ready) begin
                $fdisplay(fd, "J %0d %010x", cyc, job_word);
                n_jobs <= n_jobs + 1;
            end
            if (cf_valid && (cf_ready || raster)) begin
                if (cf_tag == 2'd0) n_cells <= n_cells + 1;
                else                $fdisplay(fd, "M %0d %0d %0d", cyc, cf_tag, cf_level);
            end
            if (tap_cell_valid) $fdisplay(fd, "C %04x %04x", tap_cell_i, tap_cell_q);
            if (tap_soft_we)    $fdisplay(fd, "S %0d %03x %02x", tap_soft_sel, tap_soft_addr, tap_soft_data);
            if (tap_hard_valid) $fdisplay(fd, "H %02x", tap_hard_sym);
            if (tap_fec_valid)  $fdisplay(fd, "F %02x", tap_fec_data);
            if (tap_dec_valid)  $fdisplay(fd, "B %02x %0d", tap_dec_data, tap_dec_last);
            if (tap_ev != 6'd0) $fdisplay(fd, "E %0d %02x %0d %0d %0d", cyc, tap_ev, vit_qlevel, cf_level, tap_dec_sel);
            if (ue_dlctrl_stb)  $fdisplay(fd, "D %0d %08x %08x %04x", cyc, ue_dlctrl, ue_dlctrl_raw0, ue_dlctrl_raw1);
            if (ue_syncinfo_stb) $fdisplay(fd, "I %0d %08x", cyc, ue_syncinfo);
            if (cnt_crc != 8'd0) $fdisplay(fd, "N %0d %02x", cyc, cnt_crc);
            if (err_cell_ovf || err_cell_short || err_job || err_len || q_ovf) begin
                $fdisplay(fd, "R %0d %02x", cyc, {3'd0, q_ovf, err_len, err_job, err_cell_short, err_cell_ovf});
                n_err_ev <= n_err_ev + 1;
            end
            if (x_job_valid && x_job_ready) $fdisplay(fd, "Y %0d 1", cyc);
            if (x_out_valid && !x_active) n_xerr <= n_xerr + 1;
            if (x_out_valid && x_out_ready) begin
                $fdisplay(fd, "X %02x %0d", x_out_data, x_out_last);
                if (x_out_last) $fdisplay(fd, "Y %0d 0", cyc);
            end
            if ({22'd0, cf_level} > max_lvl) max_lvl <= {22'd0, cf_level};
            if ({24'd0, vit_qlevel} > max_q) max_q <= {24'd0, vit_qlevel};

            // Ping-Pong: der Demapper darf nie in den Bereich schreiben, den der Dekoder liest
            if (tap_soft_we && tap_dec_act) begin
                if (tap_soft_sel == tap_dec_sel)                    n_coll <= n_coll + 1;
                else if (!tap_soft_sel[1] && !tap_dec_sel[1])       n_ovl  <= n_ovl + 1;
            end

            // ------------------------------------------------ RXQ-Leser
            if (q_rd_pop && q_level != 13'd0) begin
                $fdisplay(fd, "Q %08x", q_rd_data);
                n_qwords <= n_qwords + 1;
                wd <= 0;
            end
            rnd_step;
            q_rd_pop    <= (mode == 1) ? rnd[3] : 1'b1;
            thr         <= (mode == 1) ? (rnd[6:5] != 2'd0) : 1'b1;
            x_out_ready <= (mode == 1) ? (rnd[9:8] != 2'd0) : 1'b1;

            // ------------------------------------------------ x-Softbit-Server
            // Takt t: Anforderung (ROM-Port b liest bei deint = 1); Takt t+1: Adresse fertig,
            // Antwort nach weiteren 0..3 Takten (Latenz gesamt 1..4 ab Anforderung).
            x_sb_valid <= 1'b0;
            if (x_sb_re) begin
                if (!x_active || x_open >= 8) n_xerr <= n_xerr + 1;
                x_open = x_open + 1;
            end
            if (xs_v1) begin
                rnd_step;
                this_lat = (mode == 1) ? {30'd0, rnd[11:10]} : 0;
                xaddr_i = {4'd0, xoff} + (x_deint ? {20'd0, x_rom_tab} : {20'd0, xs_idx1});
                xq_dat[xq_wr] = xs_mem[xaddr_i];
                xq_due[xq_wr] = cyc + this_lat;
                xq_wr = (xq_wr + 1) % 16;
                xq_cnt = xq_cnt + 1;
            end
            xs_v1   <= x_sb_re;
            xs_idx1 <= x_sb_idx;
            if (xq_cnt > 0 && xq_due[xq_rd] <= cyc) begin
                x_sb_valid <= 1'b1;
                x_sb_data  <= xq_dat[xq_rd];
                xq_rd = (xq_rd + 1) % 16;
                xq_cnt = xq_cnt - 1;
                x_open = x_open - 1;
            end

            // ------------------------------------------------ Treiber
            can_push = !raster || smp_stb;
            if (job_valid) begin
                if (job_ready) begin
                    job_valid <= 1'b0;
                    pc = pc + 1;
                    wd <= 0;
                end
            end else if (cf_valid) begin
                if (cf_ready || raster) begin       // Raster: V-Strom ohne Gegendruck
                    cf_valid <= 1'b0;
                    pc = pc + 1;
                    wd <= 0;
                end
            end else if (x_job_valid) begin
                if (x_job_ready) begin
                    x_job_valid <= 1'b0;
                    xoff    <= xoff_pend;
                    x_deint <= x_deint_pend;
                    x_mcs   <= x_mcs_pend;
                    pc = pc + 1;
                    wd <= 0;
                end
            end else if (gap_cnt > 0) begin
                gap_cnt <= gap_cnt - 1;
            end else if (!done_script) begin
                cur = cmd_mem[pc];
                op  = cur[63:60];
                case (op)
                    4'h1, 4'h2, 4'h3, 4'hB: begin
                        if (can_push) begin
                            cf_valid <= 1'b1;
                            cf_tag   <= (op == 4'h1) ? 2'd0 : (op == 4'h2) ? 2'd1 :
                                        (op == 4'h3) ? 2'd2 : cur[33:32];
                            cf_data  <= cur[31:0];
                            if (mode == 1) begin
                                rnd_step;
                                gap_cnt <= (rnd[7:0] == 8'd0) ? {21'd0, rnd[26:16]} :
                                           (rnd[2:0] == 3'd0) ? {28'd0, rnd[15:12]} : 0;
                            end
                        end
                    end
                    4'h4: begin
                        if (can_push) begin
                            job_valid <= 1'b1;
                            job_word  <= cur[39:0];
                            if (mode == 1) begin
                                rnd_step;
                                gap_cnt <= {26'd0, rnd[21:16]};
                            end
                        end
                    end
                    4'h5: begin
                        wd <= 0;                    // Warten auf den Zeitpunkt ist kein Haenger
                        if (!raster || smp_cnt >= cur[47:0]) pc = pc + 1;
                    end
                    4'h6: begin
                        if (!busy && !x_active && !x_job_valid) begin
                            idle_cnt = idle_cnt + 1;
                            if (idle_cnt >= 4) begin
                                idle_cnt = 0;
                                pc = pc + 1;
                            end
                        end else begin
                            idle_cnt = 0;
                        end
                    end
                    4'h7: begin
                        ue_userid  <= cur[3:0];
                        compat_lce <= cur[4];
                        pc = pc + 1;
                    end
                    4'h8: begin
                        x_job_valid  <= 1'b1;
                        x_job_nsteps <= cur[11:0];
                        x_job_punct  <= cur[12];
                        x_deint_pend <= cur[13];
                        x_mcs_pend   <= cur[16:14];
                        xoff_pend    <= cur[59:32];
                    end
                    4'h9: begin
                        gap_cnt <= {1'b0, cur[30:0]};
                        pc = pc + 1;
                    end
                    4'hA: begin
                        $fdisplay(fd, "K %0d %0d", cur[31:0], cyc);
                        pc = pc + 1;
                    end
                    4'hF: begin
                        done_script <= 1'b1;
                    end
                    default: begin
                        $fdisplay(fd, "Z BADCMD pc=%0d", pc);
                        $fclose(fd);
                        $fatal(1, "tb_ap23: unbekannter Befehl %0d bei %0d", op, pc);
                    end
                endcase
                if (pc >= ncmd && !done_script && op != 4'hF) begin
                    $fdisplay(fd, "Z NOEND pc=%0d", pc);
                    $fclose(fd);
                    $fatal(1, "tb_ap23: Skript ohne Ende-Befehl");
                end
            end else begin
                // Skript zu Ende: warten, bis alles abgearbeitet und die RXQ leer ist
                if (!busy && !x_active && q_level == 13'd0 && !be_wr_valid) begin
                    idle_cnt = idle_cnt + 1;
                    if (idle_cnt >= 64) fin <= 1'b1;
                end else begin
                    idle_cnt = 0;
                end
            end
        end
        if (fin) begin
            $fdisplay(fd, "Z OK cyc=%0d jobs=%0d cells=%0d qwords=%0d maxlvl=%0d maxq=%0d coll=%0d ovl=%0d xerr=%0d errev=%0d ndrop=%0d smp=%0d mode=%0d seed=%0d",
                      cyc, n_jobs, n_cells, n_qwords, max_lvl, max_q, n_coll, n_ovl, n_xerr, n_err_ev, q_n_drop, smp_cnt, mode, seed);
            $fclose(fd);
            $display("HNAP_TB_RESULT ap23 %0s cyc=%0d jobs=%0d qwords=%0d coll=%0d ovl=%0d xerr=%0d",
                     (n_coll == 0 && n_xerr == 0) ? "PASS" : "FAIL", cyc, n_jobs, n_qwords, n_coll, n_ovl, n_xerr);
            if (n_coll != 0 || n_xerr != 0) $fatal(1, "tb_ap23: FAIL");
            $finish;
        end
    end
endmodule

`default_nettype wire
