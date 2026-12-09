// tb_ap14.v - Testbench hnap_fft64 (AP-14), Ebene B gegen model/hnap_fxp/fft64.py bzw. tx.py
//
// Parameter per -P: NBLK (Zahl der Bloecke), DW, INVERSE, TWF, TW_FILE.
// Stimulus  +stim_hex=  64 Worte je Block, Wort = {re[DW-1:0], im[DW-1:0]}, Folge = in_idx 0..63
// Sollwerte +cmp_exp=   64 Worte je Block {re, im} in Bin-Folge (hnap_tb_cmp "cmp", bitgenau)
//           +ovf_exp=   1 Wort je Block: Ueberlauf-Flag (hnap_tb_cmp "ovf")
// Ausgabe   +out_hex=   alle DUT-Ausgangsworte;  +ovf_hex= Flag je Block
// Bericht   +tb_rpt=    "<lat_min> <lat_max> <tot_min> <tot_max> <nblk> <takte> <n_reset> <n_stoer>"
//                       lat = Takte start -> done; tot = erstes in_valid -> done (nur hs_mode 0
//                       aussagekraeftig: dichteste Eingabe)
// +hs_mode=0  dichteste Folge: 64 Takte in_valid in Folge 0..63, start mit dem letzten Wert,
//             naechster Block unmittelbar nach done
// +hs_mode=1  Zufallsraster: permutierte Eingabefolge, Pausen, verzoegertes start, Stoerpulse
//             (in_valid mit Zufallsdaten und start) waehrend busy; +rst_every=K: bei jedem K-ten
//             Block ein Reset waehrend Laden/Rechnung, danach wird der Block neu geladen
// +hs_mode=2  ein Eingabewert je smp_stb (hnap_tb_strobe, +hnap_strobe_mode=0|1), start mit dem
//             letzten Wert; der Strobe-Generator ruht waehrend der Rechnung
`timescale 1ns/1ps
`default_nettype none

module tb_ap14;
    parameter NBLK    = 1;                // Zahl der Bloecke (per -P)
    parameter DW      = 24;
    parameter INVERSE = 0;
    parameter TWF     = 16;
    parameter TW_FILE = "twiddle64.hex";

    localparam WW = 2 * DW;
    localparam NW = 64 * NBLK;

    reg clk = 1'b0;
    always #5 clk = ~clk;

    reg               rst_init;
    reg               rst_inj;
    wire              rst = rst_init | rst_inj;

    reg  [WW-1:0]     stim_mem [0:NW];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] out_file;
    reg  [8*1024-1:0] ovf_file;
    reg  [8*1024-1:0] rpt_file;
    integer           hs_mode;
    integer           rst_every;
    integer           fd_out;
    integer           fd_ovf;
    integer           fd_rpt;

    localparam [1:0] T_LOAD = 2'd0, T_START = 2'd1, T_WAIT = 2'd2, T_END = 2'd3;
    reg  [1:0]        tstate;
    integer           blk;            // laufender Block
    integer           i_ld;           // Zahl der bereits geladenen Werte des Blocks
    integer           cyc;
    integer           t_first;
    integer           t_start;
    integer           lat;
    integer           lat_min, lat_max, tot_min, tot_max;
    integer           n_reset;
    integer           n_stoer;
    integer           gap;            // verbleibende Pausentakte
    integer           inj_at;         // Takte seit Blockbeginn bis zum Reset (0 = keiner)
    integer           blk_cyc;        // Takte seit Blockbeginn
    integer           ocnt;           // erwarteter out_idx
    reg               seen_out;
    reg               inj_done;       // im laufenden Block wurde bereits ein Reset eingespritzt
    reg               first_seen;
    reg  [31:0]       lfsr;
    reg  [5:0]        perm_mul;       // ungerade
    reg  [5:0]        perm_off;
    reg               cmp_done_r;
    reg               all_done;

    reg               in_valid;
    reg  [5:0]        in_idx;
    reg  [DW-1:0]     in_re;
    reg  [DW-1:0]     in_im;
    reg               start;
    wire              busy;
    wire              out_valid;
    wire [5:0]        out_idx;
    wire [DW-1:0]     out_re;
    wire [DW-1:0]     out_im;
    wire              done;
    wire              ovf;
    wire [WW-1:0]     out_word = {out_re, out_im};

    wire              smp_stb;
    wire [31:0]       smp_cnt;
    wire [31:0]       stb_mode;
    wire              stb_run = (hs_mode == 2) && (tstate == T_LOAD) && !rst;

    wire              cmp_fin, ovf_fin;
    wire [31:0]       cmp_n, cmp_err, ovf_n, ovf_err;

    hnap_fft64 #(.DW(DW), .INVERSE(INVERSE), .TWF(TWF), .TW_FILE(TW_FILE)) dut (
        .clk(clk), .rst(rst),
        .in_valid(in_valid), .in_idx(in_idx), .in_re(in_re), .in_im(in_im),
        .start(start), .busy(busy),
        .out_valid(out_valid), .out_idx(out_idx), .out_re(out_re), .out_im(out_im),
        .done(done), .ovf(ovf)
    );

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(stb_run), .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    hnap_tb_cmp #(.NAME("cmp"), .WIDTH(WW), .DEPTH(NW), .NEXP(NW)) u_cmp (
        .clk(clk), .rst(rst_init), .valid(out_valid && !rst), .data(out_word), .done(cmp_done_r),
        .finished(cmp_fin), .n_cmp(cmp_n), .n_err(cmp_err)
    );
    hnap_tb_cmp #(.NAME("ovf"), .WIDTH(4), .DEPTH(NBLK), .NEXP(NBLK), .SIGNED(0)) u_ovf (
        .clk(clk), .rst(rst_init), .valid(done && !rst), .data({3'b000, ovf}), .done(cmp_done_r),
        .finished(ovf_fin), .n_cmp(ovf_n), .n_err(ovf_err)
    );

    // +tw_override=<datei>: ersetzt den ROM-Inhalt des DUT (Mutationstest der Drehfaktoren)
    reg  [8*1024-1:0] tw_ovr_file;
    initial begin
        #1;
        if ($value$plusargs("tw_override=%s", tw_ovr_file))
            $readmemh(tw_ovr_file, dut.tw_rom);
    end

    wire [5:0]    ld_n   = i_ld[5:0];
    wire [5:0]    ld_idx = (hs_mode == 1) ? (ld_n * perm_mul + perm_off) : ld_n;
    wire [WW-1:0] sw     = stim_mem[blk * 64 + {26'd0, ld_idx}];

    initial begin
        if (NBLK <= 0)
            $fatal(1, "tb_ap14: NBLK muss per -P gesetzt sein");
        if (!$value$plusargs("stim_hex=%s", stim_file))
            $fatal(1, "tb_ap14: +stim_hex= fehlt");
        if (!$value$plusargs("out_hex=%s", out_file))
            $fatal(1, "tb_ap14: +out_hex= fehlt");
        if (!$value$plusargs("ovf_hex=%s", ovf_file))
            $fatal(1, "tb_ap14: +ovf_hex= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap14: +tb_rpt= fehlt");
        if (!$value$plusargs("hs_mode=%d", hs_mode))
            hs_mode = 0;
        if (!$value$plusargs("rst_every=%d", rst_every))
            rst_every = 0;
        if (hs_mode < 0 || hs_mode > 2)
            $fatal(1, "tb_ap14: hs_mode muss 0, 1 oder 2 sein");
        $readmemh(stim_file, stim_mem);
        if (^stim_mem[NW-1] === 1'bx || ^stim_mem[NW] !== 1'bx)
            $fatal(1, "tb_ap14: Stimulusdatei hat nicht genau 64*NBLK Worte");
        fd_out = $fopen(out_file, "w");
        fd_ovf = $fopen(ovf_file, "w");
        if (fd_out == 0 || fd_ovf == 0)
            $fatal(1, "tb_ap14: Ausgabedatei nicht schreibbar");
        tstate = T_LOAD; blk = 0; i_ld = 0; cyc = 0; t_first = 0; t_start = 0;
        lat_min = 1000000; lat_max = -1; tot_min = 1000000; tot_max = -1;
        n_reset = 0; n_stoer = 0; gap = 0; inj_at = 0; blk_cyc = 0; ocnt = 0;
        seen_out = 1'b0; first_seen = 1'b0; inj_done = 1'b0;
        lfsr = 32'h14f1f00d; perm_mul = 6'd1; perm_off = 6'd0;
        cmp_done_r = 1'b0; all_done = 1'b0;
        in_valid = 1'b0; in_idx = 6'd0; in_re = {DW{1'b0}}; in_im = {DW{1'b0}}; start = 1'b0;
        rst_inj = 1'b0;
        rst_init = 1'b1;
        repeat (4) @(posedge clk);
        @(negedge clk);
        rst_init = 1'b0;
    end

    always @(posedge clk) begin
        cyc  <= cyc + 1;
        lfsr <= {lfsr[30:0], lfsr[31] ^ lfsr[21] ^ lfsr[1] ^ lfsr[0]};
        if (cyc > 30000 * NBLK + 200000)
            $fatal(1, "tb_ap14: Watchdog");

        // ---------------------------------------------------------- Stimulus
        in_valid <= 1'b0;
        start    <= 1'b0;
        if (rst_init) begin
            tstate <= T_LOAD;
        end else if (rst_inj) begin
            // Reset-Einspritzung: zwei Takte, danach Block neu laden
            if (inj_at == -1) begin
                inj_at <= -2;
            end else begin
                rst_inj  <= 1'b0;
                inj_at   <= 0;
                tstate   <= T_LOAD;
                i_ld     <= 0;
                blk_cyc  <= 0;
                first_seen <= 1'b0;
            end
        end else begin
            blk_cyc <= blk_cyc + 1;
            if (inj_at > 0 && blk_cyc == inj_at && !seen_out && tstate != T_END) begin
                if (out_valid)
                    $fatal(1, "tb_ap14: Reset-Einspritzung waehrend der Ausgabe");
                rst_inj  <= 1'b1;
                inj_done <= 1'b1;
                inj_at   <= -1;
                n_reset <= n_reset + 1;
            end else begin
                case (tstate)
                T_LOAD: begin
                    if (i_ld == 0 && gap == 0 && !first_seen) begin
                        // Blockbeginn: Permutation und Reset-Zeitpunkt waehlen
                        perm_mul <= {lfsr[12:8], 1'b1};
                        perm_off <= lfsr[19:14];
                        if (hs_mode == 1 && rst_every != 0 && (blk % rst_every) == rst_every - 1 && !inj_done)
                            inj_at <= 3 + {23'd0, lfsr[30:22]} % 440;
                        first_seen <= 1'b1;
                        blk_cyc    <= 0;
                        if (hs_mode == 1)
                            gap <= 1;       // Permutation gilt erst im naechsten Takt
                    end
                    if (gap != 0) begin
                        gap <= gap - 1;
                    end else if (first_seen && (hs_mode != 2 || smp_stb)) begin
                        in_valid <= 1'b1;
                        in_idx   <= ld_idx;
                        in_re    <= sw[WW-1:DW];
                        in_im    <= sw[DW-1:0];
                        if (i_ld == 0)
                            t_first <= cyc + 1;
                        i_ld <= i_ld + 1;
                        if (hs_mode == 1 && lfsr[3:0] < 4'd5)
                            gap <= {29'd0, lfsr[6:4]};
                        if (i_ld == 63) begin
                            if (hs_mode == 1 && lfsr[7]) begin
                                tstate <= T_START;
                                gap    <= {29'd0, lfsr[10:8]};
                            end else begin
                                start   <= 1'b1;
                                t_start <= cyc + 1;
                                tstate  <= T_WAIT;
                            end
                        end
                    end
                end
                T_START: begin
                    if (gap != 0) begin
                        gap <= gap - 1;
                    end else begin
                        start   <= 1'b1;
                        t_start <= cyc + 1;
                        tstate  <= T_WAIT;
                    end
                end
                T_WAIT: begin
                    // Stoerpulse waehrend busy: muessen wirkungslos bleiben
                    if (hs_mode == 1 && busy && ocnt < 60 && lfsr[4:0] == 5'd9) begin
                        in_valid <= 1'b1;
                        in_idx   <= lfsr[15:10];
                        in_re    <= lfsr[DW-1:0];
                        in_im    <= ~lfsr[DW-1:0];
                        start    <= lfsr[20];
                        n_stoer  <= n_stoer + 1;
                    end
                    if (done) begin
                        in_valid   <= 1'b0;
                        start      <= 1'b0;
                        i_ld       <= 0;
                        first_seen <= 1'b0;
                        inj_at     <= 0;
                        inj_done   <= 1'b0;
                        blk        <= blk + 1;
                        if (blk == NBLK - 1) begin
                            tstate     <= T_END;
                            cmp_done_r <= 1'b1;
                        end else begin
                            tstate <= T_LOAD;
                            gap    <= (hs_mode == 1) ? {29'd0, lfsr[13:11]} : 0;
                        end
                    end
                end
                default: begin
                    cmp_done_r <= 1'b0;
                end
                endcase
            end
        end

        // ---------------------------------------------------------- Pruefungen am Ausgang
        if (rst) begin
            ocnt     <= 0;
            seen_out <= 1'b0;
        end else begin
            if (out_valid) begin
                if (tstate != T_WAIT)
                    $fatal(1, "tb_ap14: out_valid ausserhalb einer Transformation (Block %0d)", blk);
                if (out_idx !== ocnt[5:0])
                    $fatal(1, "tb_ap14: out_idx %0d statt %0d (Block %0d)", out_idx, ocnt, blk);
                $fwrite(fd_out, "%x\n", out_word);
                ocnt     <= ocnt + 1;
                seen_out <= 1'b1;
            end else if (seen_out) begin
                $fatal(1, "tb_ap14: Luecke in der Ausgabe nach %0d Werten (Block %0d)", ocnt, blk);
            end
            if (done !== (out_valid && out_idx == 6'd63))
                $fatal(1, "tb_ap14: done faellt nicht mit out_idx 63 zusammen (Block %0d)", blk);
            if (done) begin
                if (busy !== 1'b0)
                    $fatal(1, "tb_ap14: busy bei done");
                if (ocnt != 63)
                    $fatal(1, "tb_ap14: %0d statt 64 Ausgabewerte (Block %0d)", ocnt + 1, blk);
                $fwrite(fd_ovf, "%x\n", ovf);
                ocnt     <= 0;
                seen_out <= 1'b0;
                lat = cyc - t_start;
                if (lat < lat_min) lat_min = lat;
                if (lat > lat_max) lat_max = lat;
                lat = cyc - t_first + 1;
                if (lat < tot_min) tot_min = lat;
                if (lat > tot_max) tot_max = lat;
            end
            if (busy === 1'bx || out_valid === 1'bx || done === 1'bx)
                $fatal(1, "tb_ap14: X auf Steuerausgang");
        end

        if (cmp_fin && ovf_fin && !all_done) begin
            all_done <= 1'b1;
            $fclose(fd_out);
            $fclose(fd_ovf);
            fd_rpt = $fopen(rpt_file, "w");
            if (fd_rpt == 0)
                $fatal(1, "tb_ap14: Berichtsdatei nicht schreibbar");
            $fwrite(fd_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d\n",
                    lat_min, lat_max, tot_min, tot_max, blk, cyc, n_reset, n_stoer);
            $fclose(fd_rpt);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, stb_mode, cmp_n, cmp_err, ovf_n, ovf_err};
endmodule

`default_nettype wire
