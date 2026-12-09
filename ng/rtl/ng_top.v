// ng_top.v - HNAP-NG-PHY in der PL: Kern + Plattformrand, Stand M1
//            (Kopie von fpga/rtl/hnap_top.v, AP-40, ARCH §3, §4.1-§4.4, §6.2, §8; Aenderungen mit "// NG:" markiert)
//
// NG: Geaendert sind nur der Modulname, die Vorgaben VERSION und SYMTAB_FILE, die neuen ROM-Parameter und der Kern
// NG: (ng_core statt hnap_core). Plattformrand, CDC, Instanz- und Registernamen sind unveraendert (die Ausnahmen in
// NG: board/constraints/libresdr_hnap.xdc nennen */u_top/u_afifo_rx/... und greifen weiter).
// NG: Zeit (ng/fpga/einbau_plan.md §1.8): der Kern antwortet 10 Takte nach ant_stb (Vorlage 9, +1 durch ng_txlp),
// NG: also weiter "< 16 Takte, vor dem naechsten ant_stb" (Index-Vertrag unten); TX_DELAY bleibt 16.
// C1: Stufe C, Meilenstein C1 (ng/fpga/c1_naht.md §1 Nr. 3): Vorgabe VERSION 0x0003_0000; neue ROM-Parameter FORM_FILE
// C1: (schlitz_form.hex) und SWPERM_FILE (sw_perm.hex) an den Kern durchgereicht. Portliste und Plattformrand unverändert.
// C1: Die Board-Hülle fpga_ng/board/hnap_top_bd.v gibt ihre eigene VERSION-Vorgabe an dieses Modul weiter.
// C2: Stufe C, Meilenstein C2 (Arbeitspaket C2.11; ng/fpga/c2_naht.md §1 Nr. 4, 6): Vorgabe VERSION 0x0004_0000; neuer
// C2: ROM-Parameter TON_FILE (schlitz_ton.hex, Tontafel für ng_ofdm_tx und ng_ton_det) an den Kern durchgereicht;
// C2: NG_LDPC_H Vorgabe 8 (HARQ mit 8 Pufferplätzen). SYMTAB_FILE bleibt symtab_ng1.hex (symtab_ng3 lädt die Software
// C2: zusammen mit ton_en, Naht §1 Nr. 2). Portliste und Plattformrand unverändert.
// C3: Stufe C, Meilenstein C3, Zusammenbau Stufe 1 „T3“ (Arbeitspaket C3.15; ng/fpga/c3_naht.md §1 Nr. 6, 8, §8.1,
// C3: §18.2.1): Vorgabe VERSION 0x0005_0000; SWPERM_FILE Vorgabe sw_perm3.hex (Tafel T3 für ng_sw_rx, war sw_perm.hex);
// C3: neuer Parameter TON_RING_REGEL (Vorgabe 1 = Stand C2: Regel des Rauschrings von ng_ton_det) an den Kern
// C3: durchgereicht wie TON_FILE. TON_FILE bleibt schlitz_ton.hex, SYMTAB_FILE symtab_ng1.hex (Stufe 2 setzt
// C3: TON_FILE = schlitz_ton4.hex und TON_RING_REGEL = 2, Naht §8.2). Portliste und Plattformrand unverändert.
// C3: Stufe 3 (C3.19, Naht §8.3): SYMTAB_FILE = symtab_ng4.hex; die Parameter P, ILV_FILE, SOFTTAB*_FILE, PROJ_FILE,
// C3: PN_FILE, FITW_FILE, QPSK_FILE … QAM256_FILE entfallen mit dem alten Empfang und hnap_mapper.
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

module ng_top #(                                            // NG: Modulname
    parameter        HNAP_DBG        = 1,
    parameter [31:0] VERSION         = 32'h0006_0000,       // NG: war 32'h0001_0040; C1: war 32'h0002_0000; C2: war 32'h0003_0000; C3: war 32'h0004_0000; C4.16: war 32'h0005_0000 (C4.10 hatte nur ng_core/ng_axil_regs nachgezogen: der Plattformrand meldete 5.0, die Software lief wie C3)
    parameter        LOST_CLKS       = 4096,
    parameter        STALL_CPS       = 128,
    parameter [7:0]  TX_DELAY        = 8'd16,         // Latenz ADC-Ausloeser -> DAC in Abtastwerten (2,048 MS/s)
    parameter [2:0]  RX_PHASE        = 3'd7,          // hnap_rate_rx PHASE (ARCH §6.2)
    parameter        FIR_FILE        = "fir129.hex",
    parameter        SYMTAB_FILE     = "symtab_ng4.hex",    // NG: war symtab_v1.hex (ng/rtl/rom); C3 Stufe 3: war symtab_ng1.hex
    parameter        MAP_FILE        = "schlitz_map.hex",   // NG: ng_mapper
    parameter        REF_FILE        = "schlitz_ref.hex",   // NG: ng_ofdm_tx
    parameter        NGPILOT_FILE    = "schlitz_pilot.hex", // NG: ng_ofdm_tx
    parameter        G33_FILE        = "schlitz_g33.hex",   // NG: ng_txlp
    parameter        PEGEL_FILE      = "schlitz_pegel.hex", // C4.9: ng_txlp (Sendeverstärkung)
    parameter        KERN_FILE       = "spitze_kern.hex",   // C4q: ng_spitze (Kern der Spitzenbegrenzung)
    parameter        KANTEN_FILE     = "ldpc_kanten.hex",   // NG: ng_ldpc_rom
    parameter        TABELLE_FILE    = "ldpc_tabelle.hex",  // NG: ng_ldpc_rom
    parameter        VT_FILE         = "schlitz_vt.hex",    // NG: M2, ng_ref_est (Empfang der NG-Schlitze)
    parameter        V_FILE          = "schlitz_v.hex",     // NG: M2, ng_wiener
    parameter        W64_FILE        = "schlitz_w64.hex",   // NG: M2, ng_wiener
    parameter        AB2_FILE        = "schlitz_ab2.hex",   // NG: M2, ng_demap_ml
    parameter        AB4_FILE        = "schlitz_ab4.hex",   // NG: M2, ng_demap_ml
    parameter        AB6_FILE        = "schlitz_ab6.hex",   // NG: M2, ng_demap_ml
    parameter        AB8_FILE        = "schlitz_ab8.hex",   // NG: M2, ng_demap_ml
    parameter        FORM_FILE       = "schlitz_form.hex",  // C1: ng_rx_slot/ng_eq (Formtafel, Konstanten Form 1)
    parameter        SWPERM_FILE     = "sw_perm3.hex",      // C1: ng_sw_rx (Kodebit → Ringplatz); C3: Tafel T3 (war sw_perm.hex)
    parameter        TON_FILE        = "schlitz_ton4.hex",  // C2: ng_ofdm_tx, ng_ton_det (Tontafel); C3 Stufe 2: Tafel 4 (war schlitz_ton.hex)
    parameter integer TON_RING_REGEL = 2,                   // C3: ng_ton_det.RING_REGEL; Stufe 2: Regel 2 (war 1 = Stand C2)
    parameter integer NG_LDPC_H      = 8,                   // NG: M2, Pufferplätze des LDPC-Decoders; C2: 8 (war 1)
    parameter integer NG_N0_KORR_UE  = 0,                   // NG: M2, Zuschlag zur Schlitzlage am UE (Abtastwerte)
    parameter integer NG_N0_KORR_BS  = 0,                   // NG: M2, ebenso an der BS (ng/fpga/einbau_m2.md §2.3)
    parameter        S0_FILE         = "s0_sign.hex",
    parameter        S1_FILE         = "s1_sign.hex",
    parameter        TXTW_FILE       = "twiddle64_tx_s20p18.hex",
    parameter        PRE_FILE        = "preamble_i16.hex",
    parameter        SIN_FILE        = "sin1024.hex",
    parameter        RXTW_FILE       = "twiddle64.hex",
    parameter        W_FILE          = "s0_weight.hex"      // C3 Stufe 3: P, ILV_FILE, SOFTTAB*, PROJ, PN, FITW, QPSK … QAM256 entfallen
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

    ng_core #(                                                                                  // NG: ng_core
        .HNAP_DBG(HNAP_DBG), .VERSION(VERSION), .LOST_CLKS(LOST_CLKS), .STALL_CPS(STALL_CPS),
        .MAP_FILE(MAP_FILE), .REF_FILE(REF_FILE), .NGPILOT_FILE(NGPILOT_FILE), .G33_FILE(G33_FILE),     // NG
        .PEGEL_FILE(PEGEL_FILE),                                                                // C4.9
        .KANTEN_FILE(KANTEN_FILE), .TABELLE_FILE(TABELLE_FILE),                                 // NG
        .VT_FILE(VT_FILE), .V_FILE(V_FILE), .W64_FILE(W64_FILE), .AB2_FILE(AB2_FILE), .AB4_FILE(AB4_FILE),      // NG: M2
        .AB6_FILE(AB6_FILE), .AB8_FILE(AB8_FILE), .NG_LDPC_H(NG_LDPC_H), .NG_N0_KORR_UE(NG_N0_KORR_UE),        // NG: M2
        .NG_N0_KORR_BS(NG_N0_KORR_BS),                                                          // NG: M2
        .FORM_FILE(FORM_FILE), .SWPERM_FILE(SWPERM_FILE),                                       // C1
        .TON_FILE(TON_FILE), .TON_RING_REGEL(TON_RING_REGEL),                                   // C2; C3: TON_RING_REGEL
        .SYMTAB_FILE(SYMTAB_FILE), .S0_FILE(S0_FILE), .S1_FILE(S1_FILE), .TXTW_FILE(TXTW_FILE),
        .PRE_FILE(PRE_FILE), .SIN_FILE(SIN_FILE), .RXTW_FILE(RXTW_FILE), .W_FILE(W_FILE)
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
        .pf_err_lclk_stop(err_lclk_stop), .pf_err_budget(err_rate),
        .ta_frac(ta_frac),                                                                      // C4.14
        .sp_en(sp_en), .sp_tab_we(sp_tab_we), .sp_tab_addr(sp_tab_addr), .sp_tab_data(sp_tab_data),   // C4q
        .sp_cnt_gipfel(sp_cnt_gipfel), .sp_cnt_verw(sp_cnt_verw),                               // C4q
        .vv_en(vv_en), .vv_tab_we(vv_tab_we), .vv_tab_addr(vv_tab_addr), .vv_tab_data(vv_tab_data),   // C4r
        .vv_sat_clr(vv_sat_clr), .vv_sat(vv_sat)                                                // C4r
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
    // C4q: Spitzenbegrenzung ng_spitze zwischen hnap_rate_tx und der TX-FIFO. sp_stb/sp_i/sp_q ersetzen ab hier
    // d2m_stb/d2m_i/d2m_q (Marken, auszulassende Worte, Schreiben der FIFO). en = 0: ein Takt später, sonst gleich;
    // en = 1: 13 Takte später und der Inhalt 41 Abtastwerte (20 us) verzögert - die Marken bleiben am Takt.
    wire               sp_en, sp_tab_we, sp_stb, sp_ovr;
    wire [8:0]         sp_tab_addr;
    wire [15:0]        sp_tab_data, sp_cnt_gipfel;
    wire [7:0]         sp_cnt_verw;
    wire signed [15:0] sp_i, sp_q;
    // C4r: Vorverzerrung ng_vorverz hinter ng_spitze (ng/fpga/c4r_naht.md §1, §4). vv_stb/vv_i/vv_q ersetzen ab hier
    // sp_stb/sp_i/sp_q (Marken, auszulassende Worte, Schreiben der FIFO). en = 0: out = in kombinatorisch, ohne Verzug
    // (exakt wie ohne Baustein); en = 1: 7 Takte später (LAT), ein Wert je Takt, die Marken bleiben am Takt.
    wire               vv_en, vv_tab_we, vv_sat_clr, vv_sat, vv_stb;
    wire [8:0]         vv_tab_addr;
    wire [31:0]        vv_tab_data;
    wire signed [15:0] vv_i, vv_q;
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
    // C4.14 (c4_naht.md §5.4 nach §17 B13): Bruchteil des Zeitvorhalts am Index der TX-FIFO. ta_frac_r übernimmt
    // ta_frac mit core_tx_stb (alle acht Worte eines Abtastwerts tragen dieselbe Verschiebung); txf_tag = tx_idx_r +
    // tx_p_r − ta_frac_r. Wächst ta_frac um d, werden die ersten d Worte dieses Abtastwerts nicht geschrieben
    // (tx_skip_r), damit die Marken nie zurückspringen; sinkt es, springen die Marken vor (l_clk-Seite gibt 0 aus).
    wire [2:0] ta_frac;                 // C4.14: u_core.ta_frac
    reg  [2:0] ta_frac_r;               // C4.14
    reg  [2:0] tx_skip_r;               // C4.14: noch auszulassende Worte
    always @(posedge clk) begin
        if (c_rst) begin
            ta_frac_r <= 3'd0;
            tx_skip_r <= 3'd0;
        end else if (core_tx_stb) begin
            ta_frac_r <= ta_frac;
            tx_skip_r <= (ta_frac > ta_frac_r) ? (ta_frac - ta_frac_r) : 3'd0;
        end else if (vv_stb && (tx_skip_r != 3'd0)) begin                                     // C4q: sp_stb (war d2m_stb); C4r: vv_stb
            tx_skip_r <= tx_skip_r - 3'd1;
        end
    end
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
            end else if (vv_stb) begin                                                          // C4q: sp_stb (war d2m_stb); C4r: vv_stb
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

    ng_spitze #(.KERN_FILE(KERN_FILE)) u_spitze (                                               // C4q
        .clk(clk), .rst(c_rst), .en(sp_en), .in_stb(d2m_stb), .in_i(d2m_i), .in_q(d2m_q),
        .out_stb(sp_stb), .out_i(sp_i), .out_q(sp_q),
        .tab_we(sp_tab_we), .tab_addr(sp_tab_addr), .tab_data(sp_tab_data),
        .cnt_gipfel(sp_cnt_gipfel), .cnt_verw(sp_cnt_verw), .err_ovr(sp_ovr)
    );

    ng_vorverz u_vorverz (                                                                      // C4r
        .clk(clk), .rst(c_rst), .en(vv_en), .in_stb(sp_stb), .in_i(sp_i), .in_q(sp_q),
        .out_stb(vv_stb), .out_i(vv_i), .out_q(vv_q),
        .tab_we(vv_tab_we), .tab_addr(vv_tab_addr), .tab_data(vv_tab_data),
        .sat_clr(vv_sat_clr), .sat(vv_sat)
    );

    wire        txf_empty, txf_ovf;
    wire [31:0] txf_data;               // {Index[7:0], I12, Q12}
    wire        txf_rd_en;
    wire [7:0]  txf_tag = tx_idx_r + {5'd0, tx_p_r} - {5'd0, ta_frac_r};                      // C4.14: − ta_frac_r (§5.4)
    wire        txf_wr  = vv_stb && (tx_skip_r == 3'd0);                                       // C4.14: d Worte auslassen; C4q: sp_stb; C4r: vv_stb

    hnap_afifo #(.W(32), .AW(5)) u_afifo_tx (
        .wr_clk(clk), .wr_rst(c_rst), .wr_en(txf_wr), .wr_data({txf_tag, vv_i[15:4], vv_q[15:4]}),             // C4q: sp_i/sp_q; C4r: vv_i/vv_q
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
    assign err_rate   = rx_rate_ovr | tx_rate_ovr | sp_ovr;                                  // C4q: + sp_ovr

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

    wire unused_ok = &{1'b0, adc_data_i[15:12], adc_data_q[15:12], vv_i[3:0], vv_q[3:0]};      // C4q: sp_i/sp_q; C4r: vv_i/vv_q
endmodule

`default_nettype wire
