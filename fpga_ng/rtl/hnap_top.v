// hnap_top.v - HNAP-PHY in der PL: Kern + Plattformrand (AP-40, ARCH §3, §4.1-§4.4, §6.2, §8)
//
//   l_clk-Domaene (axi_ad9361, 2R2T-LVDS: adc_valid/dac_valid alle 4 l_clk)
//     adc_valid, adc_data_i/q[11:0] (vorzeichenerweitert im FIFO-Eingang, nur die 12 Datenbits)
//        -> hnap_afifo (RX, 24 bit x 16) -> clk: s2m_stb -> hnap_rate_rx (/8) -> hnap_core.ant_*
//     hnap_core.tx_* -> hnap_rate_tx (x8) -> hnap_afifo (TX, {Index, I12, Q12} 32 bit x 32) -> l_clk: je
//        dac_valid ein Wort, gehalten bis zur naechsten dac_valid, dac_data = {I12, 4'b0}. Ausgabezeitpunkt nach
//        Index (fester Abstand TX_DELAY Abtastwerte zum ausloesenden ADC-Wort) statt nach Vorfuellung
//        (ARCH §4.2 nennt Vorfuellung 6; Begruendung docs/abweichungen/ap40.md: Latenz unabhaengig vom
//        Taktverhaeltnis).
//   clk (FCLK0): hnap_core (Register, Zeitbasis, Sende-/Empfangskette, Debug) - rtl/hnap_core.v
//
// Reset (ARCH §4.3, §4.4): rst_n (FCLK_RESET0_N bzw. peripheral_aresetn) -> Synchronisierer -> rst (synchron).
// FIFO-Reset beidseitig ueberlappend: Anforderung c = rst | CTRL.rst_fifo | ~CTRL.rf_enable, um >= 255 clk
// gestreckt, 2-FF-Synchronisierer nach l_clk (l_rst), Rueckmeldung nach clk; die clk-Seite bleibt im Reset,
// bis die l_clk-Seite ihn verlassen hat (Ueberlappung >= 3 Takte der langsameren Seite, solange l_clk laeuft;
// ohne l_clk bleiben beide Seiten im Reset). Ratenwandler werden mit der clk-Seite zurueckgesetzt.
// CDC (ARCH §4.4): nur hnap_afifo (Gray-Zeiger), 2-FF-Synchronisierer (ASYNC_REG) fuer Reset und Toggles
// (FIFO-Fehlerpulse, Messwert-Uebergabe), Gray-Zaehler fuer STAT_LCLK_HZ.
// Messregister: STAT_LCLK_HZ = l_clk-Flanken je 2^20 clk-Takte; STAT_STROBE = {phase[1:0], dac_valid-Periode[7:0],
// adc_valid-Periode[7:0]} in l_clk-Takten (Uebergabe alle 256 adc_valid); STATUS.lclk_alive = innerhalb von
// 256 clk-Takten eine l_clk-Flanke; ERR_STATUS.lclk_stopped = Puls beim Ausbleiben.
// Festlegungen: docs/abweichungen/ap40.md.
`timescale 1ns/1ps
`default_nettype none

module hnap_top #(
    parameter        HNAP_DBG        = 1,
    parameter [31:0] VERSION         = 32'h0001_0040,
    parameter        LOST_CLKS       = 4096,
    parameter        STALL_CPS       = 128,
    parameter        P               = 8,
    parameter [7:0]  TX_DELAY        = 8'd16,         // Latenz ADC-Ausloeser -> DAC in Abtastwerten (2,048 MS/s)
    parameter [2:0]  RX_PHASE        = 3'd7,          // hnap_rate_rx PHASE (ARCH §6.2)
    parameter        FIR_FILE        = "fir129.hex",
    parameter        SYMTAB_FILE     = "symtab_v1.hex",
    parameter        QPSK_FILE       = "const_qpsk_s20p8.hex",
    parameter        QAM16_FILE      = "const_qam16_s20p8.hex",
    parameter        QAM64_FILE      = "const_qam64_s20p8.hex",
    parameter        QAM256_FILE     = "const_qam256_s20p8.hex",
    parameter        S0_FILE         = "s0_sign.hex",
    parameter        S1_FILE         = "s1_sign.hex",
    parameter        TXTW_FILE       = "twiddle64_tx_s20p18.hex",
    parameter        PRE_FILE        = "preamble_i16.hex",
    parameter        SIN_FILE        = "sin1024.hex",
    parameter        RXTW_FILE       = "twiddle64.hex",
    parameter        W_FILE          = "s0_weight.hex",
    parameter        PROJ_FILE       = "chest_proj.hex",
    parameter        PN_FILE         = "pilot_pn.hex",
    parameter        FITW_FILE       = "pilot_fit_w.hex",
    parameter        SOFTTAB16_FILE  = "softtab_16.hex",
    parameter        SOFTTAB64_FILE  = "softtab_64.hex",
    parameter        SOFTTAB256_FILE = "softtab_256.hex",
    parameter        ILV_FILE        = "ilv_tab.hex"
) (
    input  wire        clk,                 // FCLK0 100 MHz
    input  wire        rst_n,               // aktiv 0, asynchron (wird synchronisiert)

    // ---- AXI4-Lite (M_AXI_GP0, 0x43C0_0000, 256 KiB) ------------------------------------------------------
    input  wire [17:0] s_axi_awaddr,
    input  wire        s_axi_awvalid,
    output wire        s_axi_awready,
    input  wire [31:0] s_axi_wdata,
    input  wire [3:0]  s_axi_wstrb,
    input  wire        s_axi_wvalid,
    output wire        s_axi_wready,
    output wire [1:0]  s_axi_bresp,
    output wire        s_axi_bvalid,
    input  wire        s_axi_bready,
    input  wire [17:0] s_axi_araddr,
    input  wire        s_axi_arvalid,
    output wire        s_axi_arready,
    output wire [31:0] s_axi_rdata,
    output wire [1:0]  s_axi_rresp,
    output wire        s_axi_rvalid,
    input  wire        s_axi_rready,
    output wire        irq_o,               // IRQ_F2P[0]

    // ---- axi_ad9361 (l_clk-Domaene) --------------------------------------------------------------------------
    input  wire        l_clk,
    input  wire        adc_valid,           // adc_valid_i0
    input  wire [15:0] adc_data_i,          // adc_data_i0, genutzt [11:0]
    input  wire [15:0] adc_data_q,          // adc_data_q0, genutzt [11:0]
    input  wire        dac_valid,           // dac_valid_i0
    output wire [15:0] dac_data_i,          // dac_data_i0, wirksam [15:4]
    output wire [15:0] dac_data_q,
    output wire        ptt_o
);
    /* verilator lint_off PINCONNECTEMPTY */   // offene Diagnoseausgaenge (FIFO-Fuellstaende, busy, sat) sind gewollt
    // ---------------------------------------------------------------------------------------------- Reset clk
    (* ASYNC_REG = "TRUE" *) reg [1:0] rst_sr;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            rst_sr <= 2'b11;
        else
            rst_sr <= {rst_sr[0], 1'b0};
    end
    wire rst = rst_sr[1];

    // ---------------------------------------------------------------------------------------------- Kern
    wire               ant_stb, core_tx_stb;
    wire signed [15:0] ant_i, ant_q, core_tx_i, core_tx_q;
    wire               rf_enable, rst_fifo;
    wire [4:0]         shift_rx, shift_tx;
    wire               lclk_alive;
    reg  [31:0]        stat_lclk_hz_r;
    reg  [17:0]        stat_strobe_r;
    wire               err_rx_ovf, err_tx_unf, err_tx_sat, err_lclk_stop, err_rate;

    hnap_core #(
        .HNAP_DBG(HNAP_DBG), .VERSION(VERSION), .LOST_CLKS(LOST_CLKS), .STALL_CPS(STALL_CPS), .P(P),
        .SYMTAB_FILE(SYMTAB_FILE), .QPSK_FILE(QPSK_FILE), .QAM16_FILE(QAM16_FILE), .QAM64_FILE(QAM64_FILE),
        .QAM256_FILE(QAM256_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .TXTW_FILE(TXTW_FILE),
        .PRE_FILE(PRE_FILE), .SIN_FILE(SIN_FILE), .RXTW_FILE(RXTW_FILE), .W_FILE(W_FILE),
        .PROJ_FILE(PROJ_FILE), .PN_FILE(PN_FILE), .FITW_FILE(FITW_FILE), .SOFTTAB16_FILE(SOFTTAB16_FILE),
        .SOFTTAB64_FILE(SOFTTAB64_FILE), .SOFTTAB256_FILE(SOFTTAB256_FILE), .ILV_FILE(ILV_FILE)
    ) u_core (
        .clk(clk), .rst(rst),
        .s_axi_awaddr(s_axi_awaddr), .s_axi_awvalid(s_axi_awvalid), .s_axi_awready(s_axi_awready),
        .s_axi_wdata(s_axi_wdata), .s_axi_wstrb(s_axi_wstrb), .s_axi_wvalid(s_axi_wvalid),
        .s_axi_wready(s_axi_wready), .s_axi_bresp(s_axi_bresp), .s_axi_bvalid(s_axi_bvalid),
        .s_axi_bready(s_axi_bready), .s_axi_araddr(s_axi_araddr), .s_axi_arvalid(s_axi_arvalid),
        .s_axi_arready(s_axi_arready), .s_axi_rdata(s_axi_rdata), .s_axi_rresp(s_axi_rresp),
        .s_axi_rvalid(s_axi_rvalid), .s_axi_rready(s_axi_rready), .irq_o(irq_o),
        .ant_stb(ant_stb), .ant_i(ant_i), .ant_q(ant_q),
        .tx_stb(core_tx_stb), .tx_i(core_tx_i), .tx_q(core_tx_q), .ptt_o(ptt_o),
        .rf_enable(rf_enable), .rst_fifo(rst_fifo), .rate_shift_rx(shift_rx), .rate_shift_tx(shift_tx),
        .pf_lclk_alive(lclk_alive), .pf_stat_lclk_hz(stat_lclk_hz_r), .pf_stat_strobe(stat_strobe_r),
        .pf_err_rx_ovf(err_rx_ovf), .pf_err_tx_unf(err_tx_unf), .pf_err_tx_sat(err_tx_sat),
        .pf_err_lclk_stop(err_lclk_stop), .pf_err_budget(err_rate)
    );

    // ---------------------------------------------------------------------------------------------- FIFO-Reset
    reg  [7:0] fr_cnt_r;
    reg        fr_s_r;
    wire       fr_req = rst | rst_fifo | !rf_enable;
    always @(posedge clk) begin
        if (fr_req)
            fr_cnt_r <= 8'hFF;
        else if (fr_cnt_r != 8'd0)
            fr_cnt_r <= fr_cnt_r - 8'd1;
        fr_s_r <= fr_req || (fr_cnt_r != 8'd0);
    end

    (* ASYNC_REG = "TRUE" *) reg [1:0] l_rst_sr = 2'b11;   // l_clk: Reset der l_clk-Seite
    always @(posedge l_clk)
        l_rst_sr <= {l_rst_sr[0], fr_s_r};
    wire l_rst = l_rst_sr[1];

    (* ASYNC_REG = "TRUE" *) reg [1:0] l_ack_sr = 2'b11;   // clk: l_clk-Seite noch im Reset
    always @(posedge clk)
        l_ack_sr <= {l_ack_sr[0], l_rst};
    wire c_rst = fr_s_r | l_ack_sr[1];

    // ---------------------------------------------------------------------------------------------- RX-Pfad
    wire               d2m_stb, tx_rate_sat, tx_rate_ovr;
    wire signed [15:0] d2m_i, d2m_q;
    wire        rxf_empty, rxf_ovf;
    wire [23:0] rxf_data;
    reg         s2m_stb_r;
    always @(posedge clk) begin
        if (c_rst)
            s2m_stb_r <= 1'b0;
        else
            s2m_stb_r <= !rxf_empty;          // Lesen registriert: Wort steht ab dem Folgetakt an rd_data
    end

    hnap_afifo #(.W(24), .AW(4)) u_afifo_rx (
        .wr_clk(l_clk), .wr_rst(l_rst), .wr_en(adc_valid && !l_rst),
        .wr_data({adc_data_i[11:0], adc_data_q[11:0]}), .full(), .wr_ovf(rxf_ovf), .wr_level(),
        .rd_clk(clk), .rd_rst(c_rst), .rd_en(!rxf_empty), .rd_data(rxf_data), .empty(rxf_empty),
        .rd_unf(), .rd_level()
    );

    wire rx_rate_ovr;
    hnap_rate_rx #(.ROM_FILE(FIR_FILE), .PHASE(RX_PHASE)) u_rate_rx (
        .clk(clk), .rst(c_rst), .shift(shift_rx),
        .s2m_stb(s2m_stb_r), .s2m_i(rxf_data[23:12]), .s2m_q(rxf_data[11:0]),
        .smp_stb(ant_stb), .rx_i(ant_i), .rx_q(ant_q), .sat(), .busy(), .err_ovr(rx_rate_ovr)
    );

    // Index der Abtastwerte (2,048 MS/s, mod 256, ab dem Reset beider Seiten gezaehlt): jedes Wort der RX-FIFO
    // hat den Index seines Schreibens auf der l_clk-Seite. hnap_rate_rx rechnet nach dem Wort mit
    // Index mod 8 = RX_PHASE (Ausloeser); der Abtastwert, den die Sendekette zu diesem ant_stb ausgibt
    // (tx_stb folgt nach < 16 Takten, vor dem naechsten ant_stb), traegt den Index des Ausloesers, sein
    // Wort p (0...7) aus hnap_rate_tx den Index + p. Die l_clk-Seite gibt das Wort mit Index t an der ersten
    // dac_valid aus, nach der das ADC-Wort t + TX_DELAY geschrieben ist (feste Latenz in Abtastwerten,
    // unabhaengig vom Taktverhaeltnis und vom Startzeitpunkt).
    reg [7:0] rx_widx_r, trig_idx_r, ant_idx_r, tx_idx_r;
    reg [2:0] tx_p_r;
    always @(posedge clk) begin
        if (c_rst) begin
            rx_widx_r  <= 8'd0;
            trig_idx_r <= 8'd0;
            ant_idx_r  <= 8'd0;
            tx_idx_r   <= 8'd0;
            tx_p_r     <= 3'd0;
        end else begin
            if (s2m_stb_r) begin
                rx_widx_r <= rx_widx_r + 8'd1;
                if (rx_widx_r[2:0] == RX_PHASE)
                    trig_idx_r <= rx_widx_r;
            end
            if (ant_stb)
                ant_idx_r <= trig_idx_r;
            if (core_tx_stb) begin
                tx_idx_r <= ant_idx_r;
                tx_p_r   <= 3'd0;
            end else if (d2m_stb) begin
                tx_p_r   <= tx_p_r + 3'd1;
            end
        end
    end

    // ---------------------------------------------------------------------------------------------- TX-Pfad

    hnap_rate_tx #(.ROM_FILE(FIR_FILE)) u_rate_tx (
        .clk(clk), .rst(c_rst), .shift(shift_tx),
        .smp_stb(core_tx_stb), .tx_i(core_tx_i), .tx_q(core_tx_q),
        .d2m_stb(d2m_stb), .d2m_i(d2m_i), .d2m_q(d2m_q), .sat(tx_rate_sat), .busy(), .err_ovr(tx_rate_ovr)
    );

    wire        txf_empty, txf_ovf;
    wire [31:0] txf_data;               // {Index[7:0], I12, Q12}
    wire        txf_rd_en;
    wire [7:0]  txf_tag = tx_idx_r + {5'd0, tx_p_r};

    hnap_afifo #(.W(32), .AW(5)) u_afifo_tx (
        .wr_clk(clk), .wr_rst(c_rst), .wr_en(d2m_stb), .wr_data({txf_tag, d2m_i[15:4], d2m_q[15:4]}),
        .full(), .wr_ovf(txf_ovf), .wr_level(),
        .rd_clk(l_clk), .rd_rst(l_rst), .rd_en(txf_rd_en), .rd_data(txf_data),
        .empty(txf_empty), .rd_unf(), .rd_level()
    );

    // l_clk-Seite: ein Wort Vorgriff (h_*), Ausgabe je dac_valid. Fuer 4 ns (l_clk bis 250 MHz, ARCH §4.4) ist die
    // Entscheidung eine Registerstufe tief: das gelesene Wort geht zuerst in den Vorgriff, der Vergleich (faelliger
    // Index l_due_r gegen Index des Vorgriffs) wird in jedem Takt registriert (l_eq_r, l_late_r) und an der
    // naechsten dac_valid benutzt. adc_valid und dac_valid haben im 2R2T-Betrieb einen festen Abstand (Periode 4),
    // die Ausgabe haengt also weiter nur am Index (bei Phase 0/1 zwischen adc_valid und dac_valid um einen festen
    // Abtastwert spaeter).
    reg  [7:0]  l_acnt_r;               // geschriebene ADC-Worte (mod 256)
    reg  [7:0]  l_due_r;                // Index des zuletzt geschriebenen ADC-Worts - TX_DELAY
    reg         l_aany_r;               // mindestens ein ADC-Wort geschrieben
    reg         l_hv_r, l_rdp_r, l_started_r, l_unf_r, l_eq_r, l_late_r, l_on_r;
    reg  [31:0] l_hw_r;
    reg  [23:0] l_dac_r;
    assign txf_rd_en = !l_rst && !l_hv_r && !l_rdp_r && !txf_empty;
    wire [7:0]  l_diff = l_due_r - l_hw_r[31:24];               // 0: jetzt ausgeben, <0: spaeter, >0: zu spaet
    always @(posedge l_clk) begin
        l_unf_r <= 1'b0;
        if (l_rst) begin
            l_acnt_r    <= 8'd0;
            l_due_r     <= 8'd0;
            l_aany_r    <= 1'b0;
            l_hv_r      <= 1'b0;
            l_rdp_r     <= 1'b0;
            l_hw_r      <= 32'd0;
            l_started_r <= 1'b0;
            l_eq_r      <= 1'b0;
            l_late_r    <= 1'b0;
            l_on_r      <= 1'b0;
            l_dac_r     <= 24'd0;
        end else begin
            if (adc_valid) begin
                l_acnt_r <= l_acnt_r + 8'd1;
                l_due_r  <= l_acnt_r - TX_DELAY;
                l_aany_r <= 1'b1;
            end
            l_rdp_r  <= txf_rd_en;
            l_eq_r   <= l_hv_r && l_aany_r && (l_diff == 8'd0);
            l_late_r <= l_hv_r && l_aany_r && !l_diff[7] && (l_diff != 8'd0);
            if (l_rdp_r) begin                                  // gelesenes Wort in den Vorgriff
                l_hv_r <= 1'b1;
                l_hw_r <= txf_data;
            end
            if (dac_valid) begin
                if (l_hv_r && l_eq_r) begin
                    l_dac_r     <= l_hw_r[23:0];
                    l_on_r      <= 1'b1;
                    l_hv_r      <= 1'b0;                        // verbraucht
                    l_started_r <= 1'b1;
                end else if (l_hv_r && l_late_r) begin
                    l_on_r  <= 1'b0;                            // zu spaet: verwerfen
                    l_hv_r  <= 1'b0;
                    l_unf_r <= 1'b1;
                end else begin
                    l_on_r <= 1'b0;                             // noch nicht faellig bzw. nichts da
                    if (!l_hv_r && l_started_r)
                        l_unf_r <= 1'b1;
                end
            end
        end
    end

    assign dac_data_i = l_on_r ? {l_dac_r[23:12], 4'd0} : 16'd0;
    assign dac_data_q = l_on_r ? {l_dac_r[11:0], 4'd0} : 16'd0;

    // ---------------------------------------------------------------------------------------------- Fehlerpulse
    // l_clk -> clk ueber Toggle + 2-FF-Synchronisierer
    reg l_tog_ovf_r = 1'b0, l_tog_unf_r = 1'b0;
    always @(posedge l_clk) begin
        if (rxf_ovf)
            l_tog_ovf_r <= !l_tog_ovf_r;
        if (l_unf_r)
            l_tog_unf_r <= !l_tog_unf_r;
    end
    (* ASYNC_REG = "TRUE" *) reg [1:0] c_tog_ovf_sr = 2'b00;
    (* ASYNC_REG = "TRUE" *) reg [1:0] c_tog_unf_sr = 2'b00;
    reg c_tog_ovf_d_r = 1'b0, c_tog_unf_d_r = 1'b0;
    always @(posedge clk) begin
        c_tog_ovf_sr  <= {c_tog_ovf_sr[0], l_tog_ovf_r};
        c_tog_unf_sr  <= {c_tog_unf_sr[0], l_tog_unf_r};
        c_tog_ovf_d_r <= c_tog_ovf_sr[1];
        c_tog_unf_d_r <= c_tog_unf_sr[1];
    end
    assign err_rx_ovf = (c_tog_ovf_sr[1] != c_tog_ovf_d_r);
    assign err_tx_unf = (c_tog_unf_sr[1] != c_tog_unf_d_r) | txf_ovf;   // TX-FIFO-Fehler (Unter-/Ueberlauf)
    assign err_tx_sat = d2m_stb & tx_rate_sat;
    assign err_rate   = rx_rate_ovr | tx_rate_ovr;

    // ---------------------------------------------------------------------------------------------- l_clk-Messung
    reg  [23:0] l_cnt_r = 24'd0;                         // l_clk-Flanken, Gray-codiert uebergeben
    reg  [23:0] l_gray_r = 24'd0;
    always @(posedge l_clk) begin
        l_cnt_r  <= l_cnt_r + 24'd1;
        l_gray_r <= (l_cnt_r + 24'd1) ^ ((l_cnt_r + 24'd1) >> 1);
    end
    (* ASYNC_REG = "TRUE" *) reg [23:0] c_gray_s1_r = 24'd0;
    (* ASYNC_REG = "TRUE" *) reg [23:0] c_gray_s2_r = 24'd0;
    reg  [23:0] c_bin_r = 24'd0, c_bin_prev_r = 24'd0, c_gate_ref_r = 24'd0;
    reg  [23:0] g2b;
    integer     gi;
    always @* begin
        g2b[23] = c_gray_s2_r[23];
        for (gi = 22; gi >= 0; gi = gi - 1)
            g2b[gi] = g2b[gi + 1] ^ c_gray_s2_r[gi];
    end
    reg [19:0] gate_r;
    reg [8:0]  wd_r;
    reg        dead_r;
    always @(posedge clk) begin
        c_gray_s1_r  <= l_gray_r;
        c_gray_s2_r  <= c_gray_s1_r;
        c_bin_r      <= g2b;
        c_bin_prev_r <= c_bin_r;
        if (rst) begin
            gate_r         <= 20'd0;
            c_gate_ref_r   <= 24'd0;
            stat_lclk_hz_r <= 32'd0;
            wd_r           <= 9'd0;
            dead_r         <= 1'b1;
        end else begin
            gate_r <= gate_r + 20'd1;
            if (gate_r == 20'hFFFFF) begin
                stat_lclk_hz_r <= {8'd0, c_bin_r - c_gate_ref_r};
                c_gate_ref_r   <= c_bin_r;
            end
            if (c_bin_r != c_bin_prev_r) begin
                wd_r   <= 9'd0;
                dead_r <= 1'b0;
            end else if (wd_r != 9'd256) begin
                wd_r <= wd_r + 9'd1;
            end else begin
                dead_r <= 1'b1;
            end
        end
    end
    reg dead_d_r;
    always @(posedge clk)
        dead_d_r <= rst ? 1'b1 : dead_r;
    assign lclk_alive    = !dead_r;
    assign err_lclk_stop = dead_r && !dead_d_r;

    // STAT_STROBE: Perioden und Phase in l_clk-Takten, Uebergabe alle 256 adc_valid (Toggle-Handshake)
    reg  [7:0]  l_cnt_a_r = 8'd0, l_cnt_d_r = 8'd0, l_per_a_r = 8'd0, l_per_d_r = 8'd0;
    reg  [1:0]  l_phase_r = 2'd0;
    reg  [7:0]  l_nval_r = 8'd0;
    reg  [17:0] l_snap_r = 18'd0;
    reg         l_snap_tog_r = 1'b0;
    always @(posedge l_clk) begin
        l_cnt_a_r <= adc_valid ? 8'd1 : ((l_cnt_a_r == 8'hFF) ? 8'hFF : l_cnt_a_r + 8'd1);
        l_cnt_d_r <= dac_valid ? 8'd1 : ((l_cnt_d_r == 8'hFF) ? 8'hFF : l_cnt_d_r + 8'd1);
        if (adc_valid) begin
            l_per_a_r <= l_cnt_a_r;
            l_nval_r  <= l_nval_r + 8'd1;
            if (l_nval_r == 8'hFF) begin
                l_snap_r     <= {l_phase_r, l_per_d_r, l_per_a_r};
                l_snap_tog_r <= !l_snap_tog_r;
            end
        end
        if (dac_valid) begin
            l_per_d_r <= l_cnt_d_r;
            l_phase_r <= l_cnt_a_r[1:0];
        end
    end
    (* ASYNC_REG = "TRUE" *) reg [1:0] c_snap_sr = 2'b00;
    reg c_snap_d_r = 1'b0;
    always @(posedge clk) begin
        c_snap_sr  <= {c_snap_sr[0], l_snap_tog_r};
        c_snap_d_r <= c_snap_sr[1];
        if (rst)
            stat_strobe_r <= 18'd0;
        else if (c_snap_sr[1] != c_snap_d_r)
            stat_strobe_r <= l_snap_r;
    end

    wire unused_ok = &{1'b0, adc_data_i[15:12], adc_data_q[15:12], d2m_i[3:0], d2m_q[3:0]};
endmodule

`default_nettype wire
