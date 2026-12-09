// tb_ap30_sys.v - Verbund beider FIFOs und beider Ratenwandler mit zwei Takten (AP-30)
//
// Aufbau wie ARCH §4.2, ohne PHY: clk (FCLK0, +clk_half_fs=) und l_clk (8,192 MHz).
//   l_clk: alle 4 Takte ein Abtastwert (adc_valid = dac_valid). Die DAC-Seite entnimmt
//          afifo_tx je Abtastwert ein Wort, sobald rd_level einmal PREFILL erreicht hat,
//          und haelt es sonst. Das gehaltene DAC-Wort ist der ADC-Wert (Schleife) und geht
//          in afifo_rx.
//   clk:   jedes aus afifo_rx gelesene Wort ist ein s2m_stb fuer hnap_rate_rx. Dessen
//          smp_stb ist die einzige Zeitbasis: er fordert genau einen Sendewert an, den
//          hnap_rate_tx in 8 Worte fuer afifo_tx wandelt.
// Sendewerte aus +stim= (32 bit {I, Q}), danach Nullen. shift_tx = 14, shift_rx = 13.
// Ausgaben fuer ap30_check.py: +dac= (aus afifo_tx gelesene Worte, 24 bit), +adc= (in
// afifo_rx geschriebene Worte), +rx= (Ausgang des Dezimators, {sat, I, Q}), +rpt= Messwerte.
// $fatal bei FIFO-Ueber-/Unterlauf, err_ovr der Ratenwandler oder Strobe-Abstand < 160.
`timescale 1ps/1fs
`default_nettype none

module tb_ap30_sys #(
    parameter NSTIM   = 1,
    parameter NTAIL   = 48,
    parameter PREFILL = 4
);
    /* verilator lint_off UNUSEDSIGNAL */
    reg               clk;
    reg               l_clk;
    reg               rst;       // clk
    reg               l_rst;     // l_clk
    integer           clk_half_fs;
    real              clk_half;
    reg  [31:0]       stim [0:NSTIM-1];
    reg  [8*1024-1:0] stim_file;
    reg  [8*1024-1:0] dac_file;
    reg  [8*1024-1:0] adc_file;
    reg  [8*1024-1:0] rx_file;
    reg  [8*1024-1:0] rpt_file;
    integer           fd_dac;
    integer           fd_adc;
    integer           fd_rx;
    integer           fd;

    // ------------------------------------------------------------ clk-Seite
    wire              rxf_empty;
    wire [23:0]       rxf_data;
    wire              rxf_unf;
    wire [4:0]        rxf_rlevel;
    wire              rxf_rd = ~rxf_empty;
    reg               s2m_stb;
    wire              smp_stb;
    wire signed [15:0] rx_i;
    wire signed [15:0] rx_q;
    wire              rx_sat;
    wire              rx_busy;
    wire              rx_ovr;
    integer           idx;
    wire [31:0]       w = (idx < NSTIM) ? stim[idx] : 32'd0;
    wire              d2m_stb;
    wire signed [15:0] d2m_i;
    wire signed [15:0] d2m_q;
    wire              tx_sat;
    wire              tx_busy;
    wire              tx_ovr;
    wire              txf_full;
    wire              txf_ovf;
    wire [4:0]        txf_wlevel;

    // ------------------------------------------------------------ l_clk-Seite
    reg  [1:0]        div;
    wire              val = (div == 2'd3);
    reg               dac_run;
    wire              txf_empty;
    wire [23:0]       txf_data;
    wire              txf_unf;
    wire [4:0]        txf_rlevel;
    wire              txf_rd = val & dac_run;
    reg               txf_rd_d;
    wire              rxf_full;
    wire              rxf_ovf;
    wire [4:0]        rxf_wlevel;

    // Messwerte
    integer           n_bad;
    integer           n_rx;
    integer           n_dac;
    integer           n_adc;
    integer           per;
    integer           per_min;
    integer           per_max;
    reg               per_v;
    integer           txw_max;
    integer           txr_min;
    integer           txr_max;
    integer           rxw_max;
    integer           rxr_max;
    integer           n_zero;
    wire [31:0]       txr_lvl = {27'd0, txf_rlevel};
    wire [31:0]       txw_lvl = {27'd0, txf_wlevel};
    wire [31:0]       rxr_lvl = {27'd0, rxf_rlevel};
    wire [31:0]       rxw_lvl = {27'd0, rxf_wlevel};

    hnap_afifo #(.W(24), .AW(4)) u_rxf (
        .wr_clk(l_clk), .wr_rst(l_rst), .wr_en(val), .wr_data(txf_data), .full(rxf_full),
        .wr_ovf(rxf_ovf), .wr_level(rxf_wlevel),
        .rd_clk(clk), .rd_rst(rst), .rd_en(rxf_rd), .rd_data(rxf_data), .empty(rxf_empty),
        .rd_unf(rxf_unf), .rd_level(rxf_rlevel));

    hnap_rate_rx u_rx (
        .clk(clk), .rst(rst), .shift(5'd13),
        .s2m_stb(s2m_stb), .s2m_i(rxf_data[23:12]), .s2m_q(rxf_data[11:0]),
        .smp_stb(smp_stb), .rx_i(rx_i), .rx_q(rx_q), .sat(rx_sat), .busy(rx_busy), .err_ovr(rx_ovr));

    hnap_rate_tx u_tx (
        .clk(clk), .rst(rst), .shift(5'd14),
        .smp_stb(smp_stb), .tx_i(w[31:16]), .tx_q(w[15:0]),
        .d2m_stb(d2m_stb), .d2m_i(d2m_i), .d2m_q(d2m_q), .sat(tx_sat), .busy(tx_busy), .err_ovr(tx_ovr));

    hnap_afifo #(.W(24), .AW(4)) u_txf (
        .wr_clk(clk), .wr_rst(rst), .wr_en(d2m_stb), .wr_data({d2m_i[15:4], d2m_q[15:4]}), .full(txf_full),
        .wr_ovf(txf_ovf), .wr_level(txf_wlevel),
        .rd_clk(l_clk), .rd_rst(l_rst), .rd_en(txf_rd), .rd_data(txf_data), .empty(txf_empty),
        .rd_unf(txf_unf), .rd_level(txf_rlevel));

    initial begin
        if (!$value$plusargs("stim=%s", stim_file)) $fatal(1, "tb_ap30_sys: +stim= fehlt");
        if (!$value$plusargs("dac=%s", dac_file))   $fatal(1, "tb_ap30_sys: +dac= fehlt");
        if (!$value$plusargs("adc=%s", adc_file))   $fatal(1, "tb_ap30_sys: +adc= fehlt");
        if (!$value$plusargs("rx=%s", rx_file))     $fatal(1, "tb_ap30_sys: +rx= fehlt");
        if (!$value$plusargs("rpt=%s", rpt_file))   $fatal(1, "tb_ap30_sys: +rpt= fehlt");
        if (!$value$plusargs("clk_half_fs=%d", clk_half_fs)) clk_half_fs = 5000000;
        clk_half = clk_half_fs / 1000.0;
        $readmemh(stim_file, stim);
        if ((^stim[NSTIM-1]) === 1'bx) $fatal(1, "tb_ap30_sys: Stimulus kuerzer als NSTIM");
        fd_dac = $fopen(dac_file, "w");
        fd_adc = $fopen(adc_file, "w");
        fd_rx  = $fopen(rx_file, "w");
        clk = 1'b0; l_clk = 1'b0; rst = 1'b1; l_rst = 1'b1;
        idx = 0; n_bad = 0; n_rx = 0; n_dac = 0; n_adc = 0; n_zero = 0;
        per = 0; per_min = 1000000; per_max = 0; per_v = 1'b0;
        txw_max = 0; txr_min = 1000; txr_max = 0; rxw_max = 0; rxr_max = 0;
        #(1000000.0);
        @(negedge l_clk); l_rst = 1'b0;
        @(negedge clk);   rst   = 1'b0;
    end

    initial begin
        #(1234.5);
        forever #(clk_half) clk = ~clk;
    end
    initial begin
        #(777.0);
        forever #(61035.15625) l_clk = ~l_clk;
    end

    task bad;
        input [8*24-1:0] what;
        begin
            n_bad = n_bad + 1;
            if (n_bad <= 10) $display("tb_ap30_sys: FEHLER %0s t=%0t", what, $time);
        end
    endtask

    // ------------------------------------------------------------ l_clk
    always @(posedge l_clk) begin
        if (l_rst) begin
            div      <= 2'd0;
            dac_run  <= 1'b0;
            txf_rd_d <= 1'b0;
        end else begin
            div      <= div + 2'd1;
            txf_rd_d <= txf_rd & ~txf_empty;
            if (txr_lvl >= PREFILL) dac_run <= 1'b1;
            if (txf_rd_d) begin
                $fdisplay(fd_dac, "%06x", txf_data);
                n_dac = n_dac + 1;
            end
            if (val) begin
                $fdisplay(fd_adc, "%06x", txf_data);
                n_adc = n_adc + 1;
                if (!dac_run) n_zero = n_zero + 1;
            end
            if (txf_unf) bad("afifo_tx Unterlauf");
            if (rxf_ovf) bad("afifo_rx Ueberlauf");
            if (dac_run) begin
                if ($signed(txr_lvl) < txr_min) txr_min = txr_lvl;
                if ($signed(txr_lvl) > txr_max) txr_max = txr_lvl;
            end
            if ($signed(rxw_lvl) > rxw_max) rxw_max = rxw_lvl;
        end
    end

    // ------------------------------------------------------------ clk
    always @(posedge clk) begin
        if (rst) begin
            s2m_stb <= 1'b0;
        end else begin
            s2m_stb <= rxf_rd;
            per     <= per + 1;
            if (smp_stb) begin
                $fdisplay(fd_rx, "%09x", {3'b000, rx_sat, rx_i, rx_q});
                n_rx = n_rx + 1;
                idx <= idx + 1;
                per <= 0;
                if (per_v) begin
                    if (per + 1 < per_min) per_min = per + 1;
                    if (per + 1 > per_max) per_max = per + 1;
                end
                per_v <= 1'b1;
                if (idx == NSTIM + NTAIL) finish_run;
            end
            if (txf_ovf) bad("afifo_tx Ueberlauf");
            if (rxf_unf) bad("afifo_rx Unterlauf");
            if (rx_ovr)  bad("rate_rx err_ovr");
            if (tx_ovr)  bad("rate_tx err_ovr");
            if ($signed(txw_lvl) > txw_max) txw_max = txw_lvl;
            if ($signed(rxr_lvl) > rxr_max) rxr_max = rxr_lvl;
        end
    end

    task finish_run;
        begin
            $fclose(fd_dac); $fclose(fd_adc); $fclose(fd_rx);
            if (per_min < 160) bad("Strobe-Abstand < 160");
            fd = $fopen(rpt_file, "w");
            $fwrite(fd, "clk_half_fs=%0d\nprefill=%0d\nn_stim=%0d\nn_rx=%0d\nn_dac=%0d\nn_adc=%0d\nn_adc_before_run=%0d\n",
                    clk_half_fs, PREFILL, NSTIM, n_rx, n_dac, n_adc, n_zero);
            $fwrite(fd, "smp_period_min=%0d\nsmp_period_max=%0d\ntxf_wr_level_max=%0d\ntxf_rd_level_min=%0d\ntxf_rd_level_max=%0d\nrxf_wr_level_max=%0d\nrxf_rd_level_max=%0d\nerrors=%0d\n",
                    per_min, per_max, txw_max, txr_min, txr_max, rxw_max, rxr_max, n_bad);
            $fclose(fd);
            if (n_bad != 0) begin
                $display("HNAP_TB_RESULT ap30_sys FAIL errors=%0d", n_bad);
                $fatal(1, "tb_ap30_sys: fehlgeschlagen");
            end
            $display("HNAP_TB_RESULT ap30_sys PASS period=%0d..%0d txf_rd_level=%0d..%0d", per_min, per_max, txr_min, txr_max);
            $finish;
        end
    endtask

    initial begin
        #(64'd20000000000000);
        $display("HNAP_TB_RESULT ap30_sys FAIL watchdog");
        $fatal(1, "tb_ap30_sys: Watchdog");
    end
endmodule

`default_nettype wire
