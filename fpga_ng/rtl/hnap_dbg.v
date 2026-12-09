// hnap_dbg.v - Debug- und Pruefinfrastruktur als eine Einheit (AP-32, ARCH §6.7)
//
// Fasst hnap_dbg_ring (RXRING/TXRING, RX-Eingangswahl, Einspeisung, TX-Abspielen), hnap_loop,
// hnap_trace und hnap_fec_job zusammen und dekodiert deren Fenster am Fensterbus.
// Parameter HNAP_DBG (Generic, ARCH §6.7 "im Produktiv-Bitstrom abschaltbar"):
//   1  alle vier Module vorhanden
//   0  keines der Module wird instanziiert (generate): smp_stb_o/rx_i/q = ant_stb/ant_i/q und
//      tx_stb/tx_i/q = txp_stb/txp_i/q (je ein Registertakt wie mit HNAP_DBG = 1, die Zeitlage
//      aendert sich also nicht), alle Meldungen 0, xb_hit = 0 (hnap_top beantwortet die Fenster
//      dann als Luecke), kein Auftrag an den Dekoder (x_job_valid = 0), kein RXQ-Paket.
//
// Verdrahtung in hnap_top (AP-40), Einzelheiten docs/abweichungen/ap32.md §1:
//   ant_stb, ant_i/q   <- hnap_rate_rx (smp_stb, rx_i/q)
//   smp_stb_o          -> hnap_timebase.smp_stb (einzige Quelle des Abtasttakts)
//   rx_i/q             -> Empfangskette (hnap_rx_ringbuf.in_i/q)
//   tb_stb, tb_valid, tb_lost, t_abs[31:0] <- hnap_timebase; rx_frame, rx_sf (RX-Zeitbasis)
//   txp_stb, txp_i/q   <- hnap_ofdm_tx;  tx_stb, tx_i/q -> hnap_rate_tx (smp_stb, tx_i/q)
//   rxsel, loop_*, ring_ctrl, fec_job, fec_start, trace_sel <- hnap_axil_regs
//   ring_wptr, fec_done, fec_crc_ok, ev_trig -> hnap_axil_regs; err_ring_ovr -> err_in[5],
//   err_budget -> err_in[7] (ODER mit den uebrigen Quellen)
//   stall_active -> Ausfallueberwachung der Zeitbasis anhalten (ap32.md §3, OFFEN fuer AP-40)
//   trig_src[6:1]      Triggerquellen fuer RING_CTRL[3:1] (Vorschlag ap32.md §2)
//   xb_*               Fensterbus von hnap_axil_regs; xb_hit = Adresse gehoert zu FEC_IN, FEC_OUT,
//                      RXRING oder TXRING (kombinatorisch aus xb_addr). xb_ack/xb_rdata kommen nur
//                      bei xb_req und xb_hit; xb_rdata ist ausserhalb von xb_ack 0.
//   x_*                zweiter Auftraggeber des Dekoders und des ROM-Ports b in hnap_rx_backend
//                      (ARCH §6.8 N7; Portnamen wie dort, docs/abweichungen/ap32.md §4)
//   tK_*               Abgriffe fuer TRACE; rxq_wr_* -> RXQ (paketweise mit den anderen Erzeugern)
`timescale 1ns/1ps
`default_nettype none

module hnap_dbg #(
    parameter HNAP_DBG  = 1,
    parameter STALL_CPS = 128,
    parameter POST      = 4096,
    parameter ROM_FILE  = "sin1024.hex"
) (
    input  wire               clk,
    input  wire               rst,

    // ---- RX-Abtastwerte, Abtasttakt ----------------------------------------------
    input  wire               ant_stb,
    input  wire signed [15:0] ant_i,
    input  wire signed [15:0] ant_q,
    output wire               smp_stb_o,
    output wire signed [15:0] rx_i,
    output wire signed [15:0] rx_q,

    // ---- Zeitbasis -----------------------------------------------------------------
    input  wire               tb_stb,
    input  wire               tb_valid,
    input  wire               tb_lost,
    input  wire [31:0]        t_abs,
    input  wire [15:0]        rx_frame,
    input  wire [2:0]         rx_sf,

    // ---- TX-Abtastwerte ------------------------------------------------------------
    input  wire               txp_stb,
    input  wire signed [15:0] txp_i,
    input  wire signed [15:0] txp_q,
    output wire               tx_stb,
    output wire signed [15:0] tx_i,
    output wire signed [15:0] tx_q,

    // ---- Register ------------------------------------------------------------------
    input  wire [4:0]         rxsel,
    input  wire [11:0]        loop_delay,
    input  wire [31:0]        loop_cfo,
    input  wire [15:0]        loop_gain,
    input  wire [4:0]         ring_ctrl,
    input  wire [5:0]         fec_job,
    input  wire               fec_start,
    input  wire [7:0]         trace_sel,
    input  wire [6:1]         trig_src,
    output wire [31:0]        ring_wptr,
    output wire               fec_done,
    output wire               fec_crc_ok,
    output wire               fec_busy,
    output wire               ev_trig,
    output wire               err_ring_ovr,
    output wire               err_budget,
    output wire               stall_active,

    // ---- Fensterbus ----------------------------------------------------------------
    input  wire               xb_req,
    input  wire               xb_we,
    input  wire [15:0]        xb_addr,
    input  wire [31:0]        xb_wdata,
    input  wire [3:0]         xb_wstrb,
    output wire               xb_hit,
    output wire               xb_ack,
    output wire [31:0]        xb_rdata,

    // ---- Dekoder und ROM-Port b ueber hnap_rx_backend (ARCH §6.8 N7) -----------------
    output wire               x_job_valid,
    input  wire               x_job_ready,
    output wire [11:0]        x_job_nsteps,
    output wire               x_job_punct,
    input  wire               x_sb_re,
    input  wire [11:0]        x_sb_idx,
    output wire               x_sb_valid,
    output wire [7:0]         x_sb_data,
    output wire               x_rom_en,
    output wire [2:0]         x_rom_mcs,
    output wire [11:0]        x_rom_i,
    input  wire [11:0]        x_rom_tab,
    input  wire               x_out_valid,
    input  wire [7:0]         x_out_data,
    input  wire               x_out_last,
    output wire               x_out_ready,

    // ---- TRACE ---------------------------------------------------------------------
    input  wire               t1_valid,
    input  wire               t1_first,
    input  wire               t1_last,
    input  wire [7:0]         t1_data,
    input  wire [8:0]         t1_meta,
    input  wire               t2_valid,
    input  wire               t2_first,
    input  wire               t2_last,
    input  wire [31:0]        t2_data,
    input  wire [8:0]         t2_meta,
    input  wire               t3_valid,
    input  wire               t3_first,
    input  wire               t3_last,
    input  wire [31:0]        t3_data,
    input  wire [8:0]         t3_meta,
    input  wire               t4_valid,
    input  wire               t4_first,
    input  wire               t4_last,
    input  wire [31:0]        t4_data,
    input  wire [8:0]         t4_meta,
    output wire               rxq_wr_valid,
    input  wire               rxq_wr_ready,
    output wire [31:0]        rxq_wr_data,
    output wire               rxq_wr_last,
    output wire               trace_busy
);
    generate
        if (HNAP_DBG != 0) begin : g_dbg
            wire signed [15:0] loop_i;
            wire signed [15:0] loop_q;
            wire [12:0]        inj_level;   // Fuellstand (nur Beobachtung in der Simulation)
            wire               sel_fec  = (xb_addr[15:11] == 5'b00100);   // 0x08000 ... 0x09FFF
            wire               sel_ring = (xb_addr[15:14] == 2'b01);      // 0x10000 ... 0x1FFFF
            wire               ring_ack;
            wire               fec_ack;
            wire [31:0]        ring_rdata;
            wire [31:0]        fec_rdata;

            hnap_dbg_ring #(.STALL_CPS(STALL_CPS), .POST(POST)) u_ring (
                .clk(clk), .rst(rst),
                .ant_stb(ant_stb), .ant_i(ant_i), .ant_q(ant_q),
                .loop_i(loop_i), .loop_q(loop_q),
                .smp_stb_o(smp_stb_o), .rx_i(rx_i), .rx_q(rx_q),
                .tb_stb(tb_stb), .tb_valid(tb_valid), .tb_lost(tb_lost), .t_abs(t_abs[15:0]),
                .txp_stb(txp_stb), .txp_i(txp_i), .txp_q(txp_q),
                .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q),
                .rxsel(rxsel), .ring_ctrl(ring_ctrl), .trig_src(trig_src),
                .ev_trig(ev_trig), .ring_wptr(ring_wptr), .err_ring_ovr(err_ring_ovr),
                .stall_active(stall_active), .inj_level(inj_level),
                .xb_sel(xb_req && sel_ring), .xb_we(xb_we), .xb_addr(xb_addr[13:0]),
                .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb), .xb_ack(ring_ack), .xb_rdata(ring_rdata)
            );

            hnap_loop #(.ROM_FILE(ROM_FILE)) u_loop (
                .clk(clk), .rst(rst), .tb_valid(tb_valid),
                .tx_stb(tx_stb), .tx_i(tx_i), .tx_q(tx_q),
                .loop_delay(loop_delay), .loop_cfo(loop_cfo), .loop_gain(loop_gain),
                .rx_i(loop_i), .rx_q(loop_q), .err_budget(err_budget)
            );

            hnap_fec_job u_fec (
                .clk(clk), .rst(rst),
                .fec_job(fec_job), .fec_start(fec_start),
                .fec_done(fec_done), .fec_crc_ok(fec_crc_ok), .busy(fec_busy),
                .x_job_valid(x_job_valid), .x_job_ready(x_job_ready), .x_job_nsteps(x_job_nsteps),
                .x_job_punct(x_job_punct),
                .x_sb_re(x_sb_re), .x_sb_idx(x_sb_idx), .x_sb_valid(x_sb_valid), .x_sb_data(x_sb_data),
                .x_rom_en(x_rom_en), .x_rom_mcs(x_rom_mcs), .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab),
                .x_out_valid(x_out_valid), .x_out_data(x_out_data), .x_out_last(x_out_last),
                .x_out_ready(x_out_ready),
                .xb_sel(xb_req && sel_fec), .xb_we(xb_we), .xb_addr(xb_addr[10:0]),
                .xb_wdata(xb_wdata), .xb_wstrb(xb_wstrb), .xb_ack(fec_ack), .xb_rdata(fec_rdata)
            );

            hnap_trace u_trace (
                .clk(clk), .rst(rst), .trace_sel(trace_sel), .t_abs(t_abs),
                .frame(rx_frame), .sf(rx_sf),
                .t1_valid(t1_valid), .t1_first(t1_first), .t1_last(t1_last), .t1_data(t1_data), .t1_meta(t1_meta),
                .t2_valid(t2_valid), .t2_first(t2_first), .t2_last(t2_last), .t2_data(t2_data), .t2_meta(t2_meta),
                .t3_valid(t3_valid), .t3_first(t3_first), .t3_last(t3_last), .t3_data(t3_data), .t3_meta(t3_meta),
                .t4_valid(t4_valid), .t4_first(t4_first), .t4_last(t4_last), .t4_data(t4_data), .t4_meta(t4_meta),
                .rxq_wr_valid(rxq_wr_valid), .rxq_wr_ready(rxq_wr_ready), .rxq_wr_data(rxq_wr_data),
                .rxq_wr_last(rxq_wr_last), .busy(trace_busy)
            );

            assign xb_hit   = sel_fec || sel_ring;
            assign xb_ack   = ring_ack || fec_ack;
            assign xb_rdata = ring_rdata | fec_rdata;

            wire unused_ok = &{1'b0, inj_level};
        end else begin : g_nodbg
            reg               stb_r;
            reg signed [15:0] ri_r;
            reg signed [15:0] rq_r;
            reg               tstb_r;
            reg signed [15:0] ti_r;
            reg signed [15:0] tq_r;

            always @(posedge clk) begin
                if (rst) begin
                    stb_r  <= 1'b0;
                    ri_r   <= 16'sd0;
                    rq_r   <= 16'sd0;
                    tstb_r <= 1'b0;
                    ti_r   <= 16'sd0;
                    tq_r   <= 16'sd0;
                end else begin
                    stb_r  <= ant_stb;
                    tstb_r <= txp_stb;
                    if (ant_stb) begin
                        ri_r <= ant_i;
                        rq_r <= ant_q;
                    end
                    if (txp_stb) begin
                        ti_r <= txp_i;
                        tq_r <= txp_q;
                    end
                end
            end

            assign smp_stb_o    = stb_r;
            assign rx_i         = ri_r;
            assign rx_q         = rq_r;
            assign tx_stb       = tstb_r;
            assign tx_i         = ti_r;
            assign tx_q         = tq_r;
            assign ring_wptr    = 32'd0;
            assign fec_done     = 1'b0;
            assign fec_crc_ok   = 1'b0;
            assign fec_busy     = 1'b0;
            assign ev_trig      = 1'b0;
            assign err_ring_ovr = 1'b0;
            assign err_budget   = 1'b0;
            assign stall_active = 1'b0;
            assign xb_hit       = 1'b0;
            assign xb_ack       = 1'b0;
            assign xb_rdata     = 32'd0;
            assign x_job_valid  = 1'b0;
            assign x_job_nsteps = 12'd0;
            assign x_job_punct  = 1'b0;
            assign x_sb_valid   = 1'b0;
            assign x_sb_data    = 8'd0;
            assign x_rom_en     = 1'b0;
            assign x_rom_mcs    = 3'd0;
            assign x_rom_i      = 12'd0;
            assign x_out_ready  = 1'b0;
            assign rxq_wr_valid = 1'b0;
            assign rxq_wr_data  = 32'd0;
            assign rxq_wr_last  = 1'b0;
            assign trace_busy   = 1'b0;

            wire unused_ok = &{1'b0, tb_stb, tb_valid, tb_lost, t_abs, rx_frame, rx_sf,
                               rxsel, loop_delay, loop_cfo, loop_gain, ring_ctrl, fec_job, fec_start,
                               trace_sel, trig_src, xb_req, xb_we, xb_addr, xb_wdata, xb_wstrb,
                               x_job_ready, x_sb_re, x_sb_idx, x_rom_tab, x_out_valid, x_out_data, x_out_last,
                               t1_valid, t1_first, t1_last, t1_data, t1_meta,
                               t2_valid, t2_first, t2_last, t2_data, t2_meta,
                               t3_valid, t3_first, t3_last, t3_data, t3_meta,
                               t4_valid, t4_first, t4_last, t4_data, t4_meta, rxq_wr_ready};
        end
    endgenerate
endmodule

`default_nettype wire
