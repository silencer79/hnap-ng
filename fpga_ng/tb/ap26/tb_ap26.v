// tb_ap26.v - Testbench AP-26: hnap_eq_track + hnap_ctx_ram mit direkt angeschlossenem hnap_cordic und
// hnap_divu (ARCH §6.8 N3). Nur Simulation (Verilator --binary --timing, iverilog -g2001).
//
// Eingabe: Auftragsstrom (+ops=, $readmemh, 64-bit-Worte, Format im Kopf von ap26_prep.py) mit eingebetteten
// Sollwerten aus dem Golden-Model (Ebene B). Die Testbench rechnet keinen Sollwert; sie treibt die Ports,
// vergleicht jedes Ergebnis mit dem eingebetteten Sollwort und schreibt alle Istwerte in +out= (Textzeilen,
// gleiches Format wie die von ap26_prep.py geschriebene .exp-Datei; der Ablauf vergleicht beide Dateien
// zusaetzlich mit cmp). Taktzahlen und Ereigniszaehler gehen nach +rpt=.
//
// Betriebsarten (+mode=), Ausgabedatei muss in allen identisch sein (PLAN §1 Regel 5, VR-Rechenwerke):
//   0  dichteste Folge: X des naechsten Symbols wird geladen, sobald x_free = 1 (waehrend der Korrektur des
//      vorigen), Auftrag sofort, Rechenwerke ohne Bremse.
//   1  Zufallspausen: Luecken im X-Strom, in den R-Schreibzugriffen und vor jedem Befehl; die Handshakes zu
//      CORDIC und Dividierer werden zufaellig gebremst (nachgebildeter Arbiter, je Takt und Richtung).
//   2  Strobe-Raster 128 Takte fest, 3  Strobe-Raster 390/391 im Wechsel (hnap_tb_strobe): ein X-Wert je
//      Strobe, ein Symbol je 68 Strobes; Budget: Auftrag -> done < 68 Strobes.
// +sr_port=1: Soft-Resets der Symbolauftraege laufen ueber hnap_ctx_ram.sr_* statt ueber job_soft_rst.
// Ende: "HNAP_TB_RESULT ap26 PASS|FAIL ..." und $fatal bei Fehlern, Haengen (Watchdog) oder Budgetverletzung.
`timescale 1ns/1ps
`default_nettype none

module tb_ap26;
    // Simulationscode: ganzzahlige Zaehler und Feldausschnitte werden bewusst gemischt
    /* verilator lint_off WIDTHEXPAND */
    /* verilator lint_off UNUSEDSIGNAL */
    parameter DIV_FRAC = 17;
    parameter MAXW     = 262144;
    parameter BUDGET   = 3000;          // Takte Auftragsannahme -> done (PLAN AP-26)
    parameter WDOG     = 100000;        // Takte ohne Fortschritt -> Haengen
    parameter PN_FILE   = "pilot_pn.hex";
    parameter FITW_FILE = "pilot_fit_w.hex";

    localparam [7:0] OP_INIT = 8'h01, OP_SYM = 8'h02, OP_CMD = 8'h04, OP_SR = 8'h05, OP_DUMP = 8'h06,
                     OP_VALID = 8'h07, OP_WRW = 8'h08, OP_END = 8'hFF;
    localparam integer SYMW = 149;      // Worte je SYM-Befehl

    reg clk = 1'b0;
    always #5 clk = ~clk;
    reg rst = 1'b1;

    // ------------------------------------------------------------------ Laufzeitparameter
    reg [8*512-1:0] f_ops, f_out, f_rpt;
    integer nwords, mode, seed, sr_port, dist_en;
    integer fo, fr;
    reg [63:0] ops [0:MAXW-1];
    integer nerr = 0;
    integer pc = 0;

    // ------------------------------------------------------------------ Zufall (xorshift32, simulatorunabhaengig)
    function [31:0] xs32;
        input [31:0] s;
        reg   [31:0] t;
        begin
            t = s ^ (s << 13);
            t = t ^ (t >> 17);
            xs32 = t ^ (t << 5);
        end
    endfunction

    // ------------------------------------------------------------------ Signale
    reg                 x_valid = 1'b0;
    reg  [5:0]          x_idx = 6'd0;
    reg  [23:0]         x_re = 24'd0, x_im = 24'd0;
    wire                x_free;
    reg                 job_valid = 1'b0;
    wire                job_ready;
    reg  [3:0]          job_ctx = 4'd0;
    reg                 job_pilot = 1'b0;
    reg  [3:0]          job_es = 4'd0;
    reg                 job_soft_rst = 1'b0, job_pn_rst = 1'b0;
    reg  [15:0]         job_tag = 16'd0;
    wire                hold, ctx_claim, busy, done, err_x_busy;
    wire                ctx_en, ctx_we;
    wire [3:0]          ctx_ctx;
    wire [5:0]          ctx_idx;
    wire [35:0]         ctx_wdata, ctx_rdata;

    wire                e_cor_in_valid, e_cor_in_mode, e_cor_out_ready;
    wire signed [23:0]  e_cor_in_x, e_cor_in_y;
    wire signed [17:0]  e_cor_in_angle;
    wire [3:0]          e_cor_in_tag;
    wire                e_div_in_valid, e_div_out_ready;
    wire [23:0]         e_div_in_n, e_div_in_d;
    wire [3:0]          e_div_in_tag;
    wire                u_cor_in_ready, u_cor_out_valid, u_div_in_ready, u_div_out_valid;
    wire signed [17:0]  cor_out_phase;
    wire [24:0]         cor_out_mag;
    wire signed [24:0]  cor_out_xr, cor_out_yr;
    wire [23:0]         div_out_q;
    wire                div_out_ovf;
    reg                 st_ci = 1'b0, st_co = 1'b0, st_di = 1'b0, st_do = 1'b0;   // Bremsen
    wire                g_cor_in_ready  = u_cor_in_ready  & ~st_ci;
    wire                g_cor_out_valid = u_cor_out_valid & ~st_co;
    wire                g_div_in_ready  = u_div_in_ready  & ~st_di;
    wire                g_div_out_valid = u_div_out_valid & ~st_do;

    wire                cell_valid, cell_last;
    wire [5:0]          cell_bin;
    wire signed [15:0]  cell_i, cell_q;
    wire [15:0]         cell_tag;
    wire signed [23:0]  res_p0, res_p1;
    wire [23:0]         res_g0;
    wire signed [27:0]  res_g1;
    wire [31:0]         res_dtheta;
    wire signed [26:0]  res_corr;
    wire signed [27:0]  res_p1raw;

    reg                 r_valid = 1'b0;
    reg  [3:0]          r_ctx = 4'd0;
    reg  [5:0]          r_idx = 6'd0;
    reg  [35:0]         r_data = 36'd0;
    reg                 init_valid = 1'b0;
    wire                init_ready;
    reg  [3:0]          init_ctx = 4'd0;
    reg  [6:0]          init_rexp = 7'd0;
    reg  [31:0]         init_theta = 32'd0, init_dtheta = 32'd0, init_nref = 32'd0;
    reg                 nco_rd_valid = 1'b0;
    wire                nco_rd_ready, nco_rd_done;
    reg  [3:0]          nco_rd_ctx = 4'd0;
    wire [31:0]         nco_theta, nco_dtheta, nco_nref;
    reg                 nco_wr_valid = 1'b0;
    wire                nco_wr_ready;
    reg  [3:0]          nco_wr_ctx = 4'd0;
    reg  [31:0]         nco_wr_theta = 32'd0, nco_wr_nref = 32'd0;
    reg                 reg_cmd_stb = 1'b0;
    reg  [5:0]          reg_cmd = 6'd0;
    wire                cmd_busy, err_cmd_ovr, lock;
    reg                 sr_valid = 1'b0;
    wire                sr_ready;
    reg  [3:0]          sr_ctx = 4'd0;
    reg                 dbg_req = 1'b0;
    reg  [10:0]         dbg_addr = 11'd0;
    wire                dbg_ack;
    wire [31:0]         dbg_rdata;
    wire [15:0]         ctx_valid;

    wire                smp_stb;
    wire [31:0]         smp_cnt;
    wire [31:0]         stb_mode;

    // ------------------------------------------------------------------ Pruefling
    hnap_eq_track #(.DIV_FRAC(DIV_FRAC), .JTAGW(16), .TAGW(4), .TAG(4'd3), .PN_FILE(PN_FILE),
                    .FITW_FILE(FITW_FILE)) u_eq (
        .clk(clk), .rst(rst),
        .x_valid(x_valid), .x_idx(x_idx), .x_re(x_re), .x_im(x_im), .x_free(x_free),
        .job_valid(job_valid), .job_ready(job_ready), .job_ctx(job_ctx), .job_pilot(job_pilot), .job_es(job_es),
        .job_soft_rst(job_soft_rst), .job_pn_rst(job_pn_rst), .job_tag(job_tag),
        .hold(hold), .ctx_claim(ctx_claim), .busy(busy), .done(done), .err_x_busy(err_x_busy),
        .ctx_en(ctx_en), .ctx_we(ctx_we), .ctx_ctx(ctx_ctx), .ctx_idx(ctx_idx), .ctx_wdata(ctx_wdata),
        .ctx_rdata(ctx_rdata),
        .cor_in_valid(e_cor_in_valid), .cor_in_ready(g_cor_in_ready), .cor_in_mode(e_cor_in_mode),
        .cor_in_x(e_cor_in_x), .cor_in_y(e_cor_in_y), .cor_in_angle(e_cor_in_angle), .cor_in_tag(e_cor_in_tag),
        .cor_out_valid(g_cor_out_valid), .cor_out_ready(e_cor_out_ready), .cor_out_phase(cor_out_phase),
        .cor_out_mag(cor_out_mag), .cor_out_xr(cor_out_xr), .cor_out_yr(cor_out_yr),
        .div_in_valid(e_div_in_valid), .div_in_ready(g_div_in_ready), .div_in_n(e_div_in_n),
        .div_in_d(e_div_in_d), .div_in_tag(e_div_in_tag),
        .div_out_valid(g_div_out_valid), .div_out_ready(e_div_out_ready), .div_out_q(div_out_q),
        .div_out_ovf(div_out_ovf),
        .cell_valid(cell_valid), .cell_bin(cell_bin), .cell_i(cell_i), .cell_q(cell_q), .cell_last(cell_last),
        .cell_tag(cell_tag),
        .res_p0(res_p0), .res_p1(res_p1), .res_g0(res_g0), .res_g1(res_g1), .res_dtheta(res_dtheta),
        .res_corr(res_corr), .res_p1raw(res_p1raw)
    );

    hnap_ctx_ram u_ctx (
        .clk(clk), .rst(rst),
        .a_en(ctx_en), .a_we(ctx_we), .a_ctx(ctx_ctx), .a_idx(ctx_idx), .a_wdata(ctx_wdata), .a_rdata(ctx_rdata),
        .eq_claim(ctx_claim), .lock(lock),
        .r_valid(r_valid), .r_ctx(r_ctx), .r_idx(r_idx), .r_data(r_data),
        .init_valid(init_valid), .init_ready(init_ready), .init_ctx(init_ctx), .init_rexp(init_rexp),
        .init_theta(init_theta), .init_dtheta(init_dtheta), .init_nref(init_nref),
        .nco_rd_valid(nco_rd_valid), .nco_rd_ready(nco_rd_ready), .nco_rd_ctx(nco_rd_ctx),
        .nco_rd_done(nco_rd_done), .nco_theta(nco_theta), .nco_dtheta(nco_dtheta), .nco_nref(nco_nref),
        .nco_wr_valid(nco_wr_valid), .nco_wr_ready(nco_wr_ready), .nco_wr_ctx(nco_wr_ctx),
        .nco_wr_theta(nco_wr_theta), .nco_wr_nref(nco_wr_nref),
        .reg_cmd_stb(reg_cmd_stb), .reg_cmd(reg_cmd), .cmd_busy(cmd_busy), .err_cmd_ovr(err_cmd_ovr),
        .sr_valid(sr_valid), .sr_ready(sr_ready), .sr_ctx(sr_ctx),
        .dbg_req(dbg_req), .dbg_addr(dbg_addr), .dbg_ack(dbg_ack), .dbg_rdata(dbg_rdata),
        .ctx_valid(ctx_valid)
    );
    assign hold = lock;

    hnap_cordic #(.TAGW(4)) u_cor (
        .clk(clk), .rst(rst),
        .in_valid(e_cor_in_valid & ~st_ci), .in_ready(u_cor_in_ready), .in_mode(e_cor_in_mode),
        .in_x(e_cor_in_x), .in_y(e_cor_in_y), .in_angle(e_cor_in_angle), .in_tag(e_cor_in_tag),
        .out_valid(u_cor_out_valid), .out_ready(e_cor_out_ready & ~st_co), .out_mode(), .out_tag(),
        .out_phase(cor_out_phase), .out_mag(cor_out_mag), .out_mag_m(), .out_exp(), .out_zero(),
        .out_xr(cor_out_xr), .out_yr(cor_out_yr)
    );

    hnap_divu #(.FRAC(DIV_FRAC), .TAGW(4)) u_div (
        .clk(clk), .rst(rst),
        .in_valid(e_div_in_valid & ~st_di), .in_ready(u_div_in_ready), .in_n(e_div_in_n), .in_d(e_div_in_d),
        .in_tag(e_div_in_tag),
        .out_valid(u_div_out_valid), .out_ready(e_div_out_ready & ~st_do), .out_q(div_out_q), .out_r(),
        .out_ovf(div_out_ovf), .out_dbz(), .out_tag()
    );

    hnap_tb_strobe #(.MODE(0)) u_stb (
        .clk(clk), .rst(rst), .run(1'b1), .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    // ------------------------------------------------------------------ Beobachter
    reg  [31:0] cyc = 32'd0;
    reg  [31:0] acc_cnt = 32'd0, done_cnt = 32'd0;
    reg  [31:0] t_acc = 32'd0, t_done = 32'd0, s_acc = 32'd0, s_done = 32'd0;
    reg  [31:0] cw = 32'd0;                       // Zahl beobachteter Zellen
    reg  [38:0] cbuf [0:255];                     // {last, bin, i, q}
    reg  [15:0] ctag [0:255];
    reg  [31:0] n_xbusy = 32'd0, n_cmdovr = 32'd0, n_divovf = 32'd0, n_divtake = 32'd0;
    reg  [31:0] n_cor_vec = 32'd0, n_cor_rot = 32'd0;
    reg  [31:0] lastprog = 32'd0;
    reg  [31:0] rs_stall = 32'd1;
    reg  [5:0]  burst_c = 6'd0;
    reg         burst_u = 1'b0;

    always @(posedge clk) begin
        cyc <= cyc + 32'd1;
        if (job_valid && job_ready) begin
            acc_cnt <= acc_cnt + 32'd1;
            t_acc   <= cyc;
            s_acc   <= smp_cnt;
        end
        if (done) begin
            done_cnt <= done_cnt + 32'd1;
            t_done   <= cyc;
            s_done   <= smp_cnt;
        end
        if (cell_valid) begin
            cbuf[cw[7:0]] <= {cell_last, cell_bin, cell_i, cell_q};
            ctag[cw[7:0]] <= cell_tag;
            cw <= cw + 32'd1;
        end
        if (err_x_busy)
            n_xbusy <= n_xbusy + 32'd1;
        if (err_cmd_ovr)
            n_cmdovr <= n_cmdovr + 32'd1;
        if (g_div_out_valid && e_div_out_ready) begin
            n_divtake <= n_divtake + 32'd1;
            if (div_out_ovf)
                n_divovf <= n_divovf + 32'd1;
        end
        if (e_cor_in_valid && g_cor_in_ready) begin
            if (e_cor_in_mode) n_cor_rot <= n_cor_rot + 32'd1;
            else               n_cor_vec <= n_cor_vec + 32'd1;
        end
        // Bremsen (nur Betriebsart 1): je Richtung etwa 40 % der Takte gebremst, dazu gelegentlich
        // (1/128 je Takt) ein Bremsblock von 1..63 Takten auf einem Rechenwerk (anderer Auftraggeber am Arbiter)
        rs_stall <= xs32(rs_stall);
        if (burst_c != 0)
            burst_c <= burst_c - 6'd1;
        else if (mode == 1 && rs_stall[31:25] == 7'd0) begin
            burst_c <= rs_stall[5:0];
            burst_u <= rs_stall[6];
        end
        st_ci <= (mode == 1) && ((rs_stall[2:0] < 3'd3)   || (burst_c != 0 && !burst_u));
        st_co <= (mode == 1) && ((rs_stall[10:8] < 3'd3)  || (burst_c != 0 && !burst_u));
        st_di <= (mode == 1) && ((rs_stall[18:16] < 3'd3) || (burst_c != 0 && burst_u));
        st_do <= (mode == 1) && ((rs_stall[26:24] < 3'd3) || (burst_c != 0 && burst_u));
        if (cyc - lastprog > WDOG) begin
            $display("HNAP_TB_RESULT ap26 FAIL Haengen: %0d Takte ohne Fortschritt (Takt %0d, Befehl bei Wort %0d)",
                     WDOG, cyc, pc);
            $fatal(1, "tb_ap26: Watchdog");
        end
    end

    // ------------------------------------------------------------------ Hilfen
    task tick;
        begin
            @(posedge clk);
            #1;
        end
    endtask

    task progress;
        begin
            lastprog = cyc;
        end
    endtask

    task err;
        input [8*96-1:0] what;
        input [63:0] ist;
        input [63:0] soll;
        begin
            nerr = nerr + 1;
            if (nerr <= 40)
                $display("tb_ap26 FEHLER %0s: ist %h soll %h (Befehl bei Wort %0d, Takt %0d)", what, ist, soll, pc, cyc);
        end
    endtask

    reg [31:0] rs_main = 32'd1;
    task rnd_wait;
        input integer maxw;
        integer n;
        begin
            if (mode == 1) begin
                rs_main = xs32(rs_main);
                n = rs_main % (maxw + 1);
                repeat (n) tick;
            end
        end
    endtask

    task dbg_read36;
        input  [3:0]  c;
        input  [5:0]  idx;
        output [35:0] v;
        reg    [31:0] lo;
        begin
            dbg_addr = {c, idx, 1'b0};
            dbg_req  = 1'b1;
            tick;
            while (!dbg_ack) tick;
            lo = dbg_rdata;
            dbg_req = 1'b0;
            tick;
            dbg_addr = {c, idx, 1'b1};
            dbg_req  = 1'b1;
            tick;
            while (!dbg_ack) tick;
            v = {dbg_rdata[3:0], lo};
            dbg_req = 1'b0;
            tick;
            progress;
        end
    endtask

    // ------------------------------------------------------------------ Befehle
    integer i, k;
    integer nsym_total = 0;
    integer sym_pc [0:16383];
    integer x_loaded = 0;
    reg     scan_done = 1'b0;
    reg [63:0] hdr;
    reg [35:0] v36;
    reg [3:0]  c;

    // Gemeinsam benutzte Steuertore (init_*, reg_cmd*, sr_*): Hauptablauf und Stoerer schliessen sich aus
    reg main_ctl = 1'b0, dist_ctl = 1'b0, main_fin = 1'b0;
    reg [15:0] vmask = 16'hFFFF;
    task grab_main;
        begin
            while (dist_ctl) tick;
            main_ctl = 1'b1;
        end
    endtask

    task do_init;
        begin
            c = hdr[3:0];
            for (i = 0; i < 40; i = i + 1) begin
                rnd_wait(2);
                r_valid = 1'b1;
                r_ctx   = c;
                r_idx   = i[5:0];
                r_data  = ops[pc + 3 + i][35:0];
                tick;
                r_valid = 1'b0;
            end
            rnd_wait(5);
            grab_main;
            init_valid  = 1'b1;
            init_ctx    = c;
            init_rexp   = hdr[10:4];
            init_theta  = ops[pc + 1][63:32];
            init_dtheta = ops[pc + 1][31:0];
            init_nref   = ops[pc + 2][31:0];
            while (!init_ready) tick;
            tick;
            init_valid = 1'b0;
            while (lock) tick;
            main_ctl = 1'b0;
            $fwrite(fo, "i %x\n", c);
            progress;
        end
    endtask

    task do_wrw;
        begin
            c = hdr[3:0];
            rnd_wait(5);
            r_valid = 1'b1;
            r_ctx   = c;
            r_idx   = hdr[9:4];
            r_data  = ops[pc + 1][35:0];
            tick;
            r_valid = 1'b0;
            $fwrite(fo, "w %x %02x %09x\n", c, hdr[9:4], ops[pc + 1][35:0]);
            progress;
        end
    endtask

    task do_cmd;
        begin
            rnd_wait(5);
            grab_main;
            while (cmd_busy) tick;
            reg_cmd_stb = 1'b1;
            reg_cmd     = hdr[5:0];
            tick;
            reg_cmd_stb = 1'b0;
            tick;
            while (cmd_busy || lock) tick;
            main_ctl = 1'b0;
            $fwrite(fo, "k %02x\n", hdr[5:0]);
            progress;
        end
    endtask

    task sr_port_op;
        input [3:0] cc;
        begin
            grab_main;
            sr_valid = 1'b1;
            sr_ctx   = cc;
            while (!sr_ready) tick;
            tick;
            sr_valid = 1'b0;
            main_ctl = 1'b0;
            progress;
        end
    endtask

    task do_sr;
        begin
            rnd_wait(5);
            sr_port_op(hdr[3:0]);
            $fwrite(fo, "s %x\n", hdr[3:0]);
        end
    endtask

    task do_dump;
        integer lo, hi;
        begin
            c  = hdr[3:0];
            lo = hdr[21:16];
            hi = hdr[29:24];
            for (i = lo; i <= hi; i = i + 1) begin
                rnd_wait(3);
                dbg_read36(c, i[5:0], v36);
                if (v36 !== ops[pc + 1 + i - lo][35:0])
                    err("DUMP-Wort", {28'd0, v36}, ops[pc + 1 + i - lo]);
                $fwrite(fo, "d %x %02x %09x\n", c, i[5:0], v36);
            end
        end
    endtask

    task do_valid;
        begin
            // mit Stoerer (+dist=1) gehoert Kontext 15 dem Stoerer: Bit 15 ausgeblendet
            if ((ctx_valid & vmask) !== hdr[15:0])
                err("ctx_valid", {48'd0, ctx_valid}, {48'd0, hdr[15:0]});
            $fwrite(fo, "v %04x\n", ctx_valid & vmask);
        end
    endtask

    // Symbolauftrag k
    integer cstart, nc, nsat, ovf0, sbudget;
    integer maxc_p = 0, maxc_d = 0, minc_p = 1000000, minc_d = 1000000, sumc = 0, nviol = 0, maxstb = 0, nsviol = 0;
    reg [38:0] cv;
    reg [15:0] tg;
    reg [31:0] dc;
    reg        pil, srst, pnr;
    task do_sym;
        input integer kk;
        begin
            c    = hdr[3:0];
            pil  = hdr[4];
            srst = hdr[9];
            pnr  = hdr[10];
            tg   = hdr[31:16];
            $fwrite(fo, "S %04x %x\n", tg, c);
            // NCO-Zustand vor dem Symbol (Lader)
            rnd_wait(5);
            nco_rd_valid = 1'b1;
            nco_rd_ctx   = c;
            while (!nco_rd_ready) tick;
            tick;
            nco_rd_valid = 1'b0;
            while (!nco_rd_done) tick;
            if (nco_theta !== ops[pc + 1][63:32]) err("nco_theta", {32'd0, nco_theta}, {32'd0, ops[pc + 1][63:32]});
            if (nco_dtheta !== ops[pc + 1][31:0]) err("nco_dtheta", {32'd0, nco_dtheta}, {32'd0, ops[pc + 1][31:0]});
            if (nco_nref !== ops[pc + 2][31:0])   err("nco_nref", {32'd0, nco_nref}, {32'd0, ops[pc + 2][31:0]});
            $fwrite(fo, "n %08x %08x %08x\n", nco_theta, nco_dtheta, nco_nref);
            if (srst && sr_port != 0)
                sr_port_op(c);
            // X geladen?
            while (x_loaded < kk + 1) tick;
            rnd_wait(20);
            // Auftrag
            cstart = cw;
            ovf0   = n_divovf;
            job_valid    = 1'b1;
            job_ctx      = c;
            job_pilot    = pil;
            job_es       = hdr[8:5];
            job_soft_rst = srst && (sr_port == 0);
            job_pn_rst   = pnr;
            job_tag      = tg;
            while (!job_ready) tick;
            tick;
            job_valid = 1'b0;
            progress;
            while (done_cnt < kk + 1) tick;
            progress;
            // Takte
            dc = t_done - t_acc;
            sumc = sumc + dc;
            if (pil) begin
                if (dc > maxc_p) maxc_p = dc;
                if (dc < minc_p) minc_p = dc;
            end else begin
                if (dc > maxc_d) maxc_d = dc;
                if (dc < minc_d) minc_d = dc;
            end
            if (dc > BUDGET) begin
                nviol = nviol + 1;
                if (mode != 1)          // Betriebsart 1 bremst die Rechenwerke absichtlich: nur gemeldet
                    err("Budget Auftrag->done", {32'd0, dc}, BUDGET);
            end
            if (mode >= 2) begin
                sbudget = s_done - s_acc;
                if (sbudget > maxstb) maxstb = sbudget;
                if (sbudget >= 68) begin
                    nsviol = nsviol + 1;
                    err("Strobe-Budget", sbudget, 68);
                end
            end
            // Zellen
            nc = cw - cstart;
            if (nc != 64)
                err("Zellenzahl", nc, 64);
            nsat = 0;
            for (i = 0; i < 64; i = i + 1) begin
                cv = cbuf[(cstart + i) % 256];
                if (cv[37:32] !== i[5:0]) err("cell_bin", {58'd0, cv[37:32]}, i);
                if (cv[38] !== (i == 63)) err("cell_last", {63'd0, cv[38]}, (i == 63));
                if (ctag[(cstart + i) % 256] !== tg) err("cell_tag", {48'd0, ctag[(cstart + i) % 256]}, {48'd0, tg});
                if (cv[31:0] !== ops[pc + 68 + i][31:0]) err("Zelle", {32'd0, cv[31:0]}, ops[pc + 68 + i]);
                if (cv[31:16] == 16'h7FFF || cv[31:16] == 16'h8000 || cv[15:0] == 16'h7FFF || cv[15:0] == 16'h8000)
                    nsat = nsat + 1;
                $fwrite(fo, "c %02x %04x %04x\n", cv[37:32], cv[31:16], cv[15:0]);
            end
            // Pilot-Fit / Zustand (TRACE-Ausgaenge)
            if (res_p0 !== ops[pc + 132][23:0])     err("res_p0", {40'd0, res_p0}, ops[pc + 132]);
            if (res_p1 !== ops[pc + 133][23:0])     err("res_p1", {40'd0, res_p1}, ops[pc + 133]);
            if (res_g0 !== ops[pc + 134][23:0])     err("res_g0", {40'd0, res_g0}, ops[pc + 134]);
            if (res_g1 !== ops[pc + 135][27:0])     err("res_g1", {36'd0, res_g1}, ops[pc + 135]);
            if (res_dtheta !== ops[pc + 136][31:0]) err("res_dtheta", {32'd0, res_dtheta}, ops[pc + 136]);
            if (res_corr !== ops[pc + 137][26:0])   err("res_corr", {37'd0, res_corr}, ops[pc + 137]);
            if ((pil ? res_p1raw : 28'd0) !== ops[pc + 138][27:0])
                err("res_p1raw", {36'd0, res_p1raw}, ops[pc + 138]);
            $fwrite(fo, "r %06x %06x %06x %07x %08x %07x %07x\n", res_p0, res_p1, res_g0, res_g1, res_dtheta,
                    res_corr, pil ? res_p1raw : 28'd0);
            // NCO-Zustand nach dem Symbol (Lader: res_theta_next, Fensterende + 1)
            rnd_wait(5);
            nco_wr_valid = 1'b1;
            nco_wr_ctx   = c;
            nco_wr_theta = ops[pc + 3][63:32];
            nco_wr_nref  = ops[pc + 3][31:0];
            while (!nco_wr_ready) tick;
            tick;
            nco_wr_valid = 1'b0;
            tick;
            tick;
            // Kontextworte 40..49
            for (i = 40; i < 50; i = i + 1) begin
                dbg_read36(c, i[5:0], v36);
                if (v36 !== ops[pc + 139 + i - 40][35:0])
                    err("Kontextwort", {22'd0, i[5:0], v36}, ops[pc + 139 + i - 40]);
                $fwrite(fo, "d %x %02x %09x\n", c, i[5:0], v36);
            end
            $fwrite(fr, "y %0d %04x %x %0d %0d %0d %0d %0d\n", kk, tg, c, pil, dc,
                    (mode >= 2) ? (s_done - s_acc) : 0, n_divovf - ovf0, nsat);
        end
    endtask

    // ------------------------------------------------------------------ Stoerer (+dist=1, nebenlaeufige Befehle)
    // Loest in zufaelligen Abstaenden Soft-Reset, Anlegen oder Loeschen von Kontext 15 aus (in den Saetzen mit
    // +dist=1 unbenutzt), waehrend der Hauptablauf Symbole rechnet. Prueft die Verriegelung ctx_claim/hold/lock:
    // die Ausgabedatei muss unveraendert bleiben, nie busy und lock gleichzeitig.
    reg [31:0] rs_d = 32'h00C0FFEE;
    integer n_dist = 0;
    initial begin : disturber
        wait (scan_done && !rst);
        tick;
        if (dist_en != 0) begin
            rs_d = rs_d ^ seed;
            while (!main_fin) begin
                rs_d = xs32(rs_d);
                repeat (100 + rs_d[9:0]) tick;
                if (rs_d[13]) begin                    // jedes zweite Mal kurz vor einer Auftragsannahme:
                    while (!nco_rd_done && !main_fin) tick;   // Hauptablauf hat den NCO-Zustand gelesen
                    rs_d[12:11] = 2'd1;                // -> Anlegen (lock) trifft den naechsten Auftrag (hold)
                end
                if (!main_fin) begin
                    while (main_ctl) tick;
                    dist_ctl = 1'b1;
                    case (rs_d[12:11])
                    2'd0: begin
                        sr_valid = 1'b1;
                        sr_ctx   = 4'd15;
                        while (!sr_ready) tick;
                        tick;
                        sr_valid = 1'b0;
                    end
                    2'd1: begin
                        init_valid  = 1'b1;
                        init_ctx    = 4'd15;
                        init_rexp   = rs_d[22:16];
                        init_theta  = xs32(rs_d);
                        init_dtheta = rs_d;
                        init_nref   = ~rs_d;
                        while (!init_ready) tick;
                        tick;
                        init_valid = 1'b0;
                        while (lock) tick;
                    end
                    default: begin
                        while (cmd_busy) tick;
                        reg_cmd_stb = 1'b1;
                        reg_cmd     = 6'h2F;
                        tick;
                        reg_cmd_stb = 1'b0;
                        tick;
                        while (cmd_busy || lock) tick;
                    end
                    endcase
                    dist_ctl = 1'b0;
                    n_dist = n_dist + 1;
                end
            end
        end
    end

    // Verriegelung: nie Entzerrer-Auftrag und Mehrtakt-Vorgang des Kontext-RAM zugleich; Zaehler fuer die
    // tatsaechlich aufgetretenen Wartefaelle
    reg [31:0] n_lockviol = 32'd0, n_holdwait = 32'd0, n_claimwait = 32'd0;
    always @(posedge clk) begin
        if (!rst) begin
            if ((busy && lock) || (sr_valid && sr_ready && ctx_claim) || (init_valid && init_ready && ctx_claim))
                n_lockviol <= n_lockviol + 32'd1;
            if (job_valid && hold)
                n_holdwait <= n_holdwait + 32'd1;
            if ((init_valid || sr_valid || cmd_busy) && ctx_claim)
                n_claimwait <= n_claimwait + 32'd1;
        end
    end

    // ------------------------------------------------------------------ X-Strom (unabhaengiger Prozess)
    reg [31:0] rs_x = 32'd7;
    integer xk, b, slot0, nlate;
    initial begin : xstream
        nlate = 0;
        slot0 = 0;
        wait (scan_done && !rst);
        tick;
        for (xk = 0; xk < nsym_total; xk = xk + 1) begin
            while (acc_cnt < xk) tick;              // Auftrag des vorigen Symbols angenommen
            if (mode >= 2) begin
                if (xk == 0)
                    slot0 = smp_cnt + 2;
                if (smp_cnt > slot0 + 68 * xk)
                    nlate = nlate + 1;
                while (smp_cnt < slot0 + 68 * xk) tick;
            end
            while (!x_free) tick;
            for (b = 0; b < 64; b = b + 1) begin
                if (mode == 1) begin
                    rs_x = xs32(rs_x);
                    if (rs_x[3:0] < 4'd5)
                        repeat (rs_x[9:4] % 9) tick;
                end else if (mode >= 2) begin
                    while (smp_cnt < slot0 + 68 * xk + b + 1) tick;
                end
                x_valid = 1'b1;
                x_idx   = b[5:0];
                x_re    = ops[sym_pc[xk] + 4 + b][47:24];
                x_im    = ops[sym_pc[xk] + 4 + b][23:0];
                tick;
                x_valid = 1'b0;
            end
            x_loaded = xk + 1;
        end
    end

    // ------------------------------------------------------------------ Ablauf
    integer opn, guard;
    initial begin : main
        if (!$value$plusargs("ops=%s", f_ops)) $fatal(1, "tb_ap26: +ops= fehlt");
        if (!$value$plusargs("out=%s", f_out)) $fatal(1, "tb_ap26: +out= fehlt");
        if (!$value$plusargs("rpt=%s", f_rpt)) $fatal(1, "tb_ap26: +rpt= fehlt");
        if (!$value$plusargs("nwords=%d", nwords)) $fatal(1, "tb_ap26: +nwords= fehlt");
        if (!$value$plusargs("mode=%d", mode)) mode = 0;
        if (!$value$plusargs("seed=%d", seed)) seed = 1;
        if (!$value$plusargs("sr_port=%d", sr_port)) sr_port = 0;
        if (!$value$plusargs("dist=%d", dist_en)) dist_en = 0;
        vmask = (dist_en != 0) ? 16'h7FFF : 16'hFFFF;
        if (nwords > MAXW) $fatal(1, "tb_ap26: Auftragsstrom zu lang");
        rs_main  = 32'h1234_5678 ^ seed;
        rs_x     = 32'h0BAD_F00D ^ seed;
        rs_stall = 32'h5EED_0001 ^ (seed << 3);
        $readmemh(f_ops, ops, 0, nwords - 1);
        fo = $fopen(f_out, "w");
        fr = $fopen(f_rpt, "w");
        // Symbolauftraege suchen
        pc = 0;
        guard = 0;
        while (ops[pc][63:56] != OP_END && guard == 0) begin
            case (ops[pc][63:56])
            OP_INIT:  pc = pc + 43;
            OP_SYM:   begin sym_pc[nsym_total] = pc; nsym_total = nsym_total + 1; pc = pc + SYMW; end
            OP_CMD, OP_SR, OP_VALID: pc = pc + 1;
            OP_DUMP:  pc = pc + 2 + ops[pc][29:24] - ops[pc][21:16];
            OP_WRW:   pc = pc + 2;
            default:  guard = 1;
            endcase
            if (pc >= nwords) guard = 1;
        end
        if (guard != 0) $fatal(1, "tb_ap26: Auftragsstrom fehlerhaft bei Wort %0d", pc);
        scan_done = 1'b1;
        repeat (20) @(posedge clk);
        #1 rst = 1'b0;
        tick;
        pc = 0;
        k  = 0;
        opn = 0;
        while (ops[pc][63:56] != OP_END) begin
            hdr = ops[pc];
            case (hdr[63:56])
            OP_INIT:  begin do_init;  pc = pc + 43; end
            OP_SYM:   begin do_sym(k); k = k + 1; pc = pc + SYMW; end
            OP_CMD:   begin do_cmd;   pc = pc + 1; end
            OP_SR:    begin do_sr;    pc = pc + 1; end
            OP_DUMP:  begin do_dump;  pc = pc + 2 + hdr[29:24] - hdr[21:16]; end
            OP_VALID: begin do_valid; pc = pc + 1; end
            OP_WRW:   begin do_wrw;   pc = pc + 2; end
            default:  $fatal(1, "tb_ap26: unbekannter Befehl %h", hdr);
            endcase
            opn = opn + 1;
        end
        main_fin = 1'b1;
        while (dist_ctl) tick;
        repeat (10) tick;
        if (n_xbusy != 0)  err("err_x_busy-Pulse", n_xbusy, 0);
        if (n_lockviol != 0) err("Verriegelung busy/lock", n_lockviol, 0);
        if (n_cmdovr != 0) err("err_cmd_ovr-Pulse", n_cmdovr, 0);
        if (busy !== 1'b0) err("busy am Ende", {63'd0, busy}, 0);
        $fwrite(fr, "summary mode=%0d divfrac=%0d sr_port=%0d befehle=%0d symbole=%0d fehler=%0d takte=%0d maxc_pilot=%0d minc_pilot=%0d maxc_daten=%0d minc_daten=%0d summe=%0d budget_verletzt=%0d strobe_max=%0d strobe_verletzt=%0d spaet=%0d x_busy=%0d cmd_ovr=%0d div_ovf=%0d div_auftraege=%0d cor_vektor=%0d cor_rotation=%0d stoerer=%0d hold_warten=%0d claim_warten=%0d verriegelung_verletzt=%0d\n",
                mode, DIV_FRAC, sr_port, opn, k, nerr, cyc, maxc_p, minc_p, maxc_d, minc_d, sumc, nviol, maxstb,
                nsviol, nlate, n_xbusy, n_cmdovr, n_divovf, n_divtake, n_cor_vec, n_cor_rot, n_dist, n_holdwait,
                n_claimwait, n_lockviol);
        $fclose(fo);
        $fclose(fr);
        if (nerr == 0) begin
            $display("HNAP_TB_RESULT ap26 PASS symbole=%0d befehle=%0d takte=%0d maxc_pilot=%0d maxc_daten=%0d",
                     k, opn, cyc, maxc_p, maxc_d);
            $finish;
        end else begin
            $display("HNAP_TB_RESULT ap26 FAIL fehler=%0d symbole=%0d", nerr, k);
            $fatal(1, "tb_ap26: %0d Fehler", nerr);
        end
    end
    /* verilator lint_on UNUSEDSIGNAL */
    /* verilator lint_on WIDTHEXPAND */
endmodule

`default_nettype wire
