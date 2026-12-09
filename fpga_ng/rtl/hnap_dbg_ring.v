// hnap_dbg_ring.v - IQ-Ringe RXRING/TXRING, RX-Eingangswahl, Einspeisung (auch mit angehaltener
// Zeit), TX-Abspielen (AP-32, ARCH §4.2, §6.7, §8.1, §8.2 RXSEL/RING_CTRL/RING_WPTR;
// Einzelheiten docs/abweichungen/ap32.md §2/§3)
//
// Zwei Ringe zu je 8192 x 32 bit, Wort = {I[31:16], Q[15:0]} (s16), Ringadresse = t_abs mod 8192.
// Abtasttakt fuer alles, was t_abs benutzt, ist tb_stb von hnap_timebase (ARCH §4.2, §6.8 N8):
// im Takt tb_stb gilt t_abs = n fuer den Abtastwert n.
//
// RX-Eingang (an die Empfangskette und an hnap_timebase.smp_stb):
//   smp_stb_o, rx_i/q   registriert: im Takt smp_stb_o steht an rx_i/q der neue Abtastwert und
//                       bleibt bis zum naechsten smp_stb_o (also auch im Takt tb_stb = smp_stb_o + 4)
//   RXSEL[1:0] = 0, 3   Antenne: Strobe ant_stb, Wert ant_i/q (hnap_rate_rx), 1 Takt Verzug
//              = 1      hnap_loop: Strobe ant_stb, Wert loop_i/q
//              = 2      Einspeise-Ring (TXRING): Wert des naechsten Index (s. u.); Strobe ant_stb
//                       (Echtzeit) bzw. bei RXSEL[4] = inject_stall aus dem Fuellstand
//   "Naechster Index" nxt = t_abs + 1 bei tb_valid = 1 und tb_lost = 0, sonst 0 (die Zeitbasis
//   beginnt dann bei 0). Ein Strobe, den die Zeitbasis nicht zaehlt (Anlauf), liefert beim
//   naechsten Strobe denselben Index erneut - die Zuordnung Index -> Wert haengt nur an t_abs.
//
// Einspeisung mit angehaltener Zeit (RXSEL = 2 und RXSEL[4] = 1; stall_active = 1):
//   wptr = (Adresse des letzten PS-Schreibzugriffs auf TXRING + 1) mod 8192, beim Eintritt in die
//   Betriebsart = nxt. Fuellstand = (wptr - nxt) mod 8192 (0...8191). Ein Strobe wird erzeugt,
//   wenn der Fuellstand > 0 ist und seit dem letzten smp_stb_o mindestens STALL_CPS Takte
//   vergangen sind; sonst steht die Zeit. Die PS schreibt lueckenlos aufsteigend ab nxt und
//   hoechstens 8191 Abtastwerte voraus; ein Schreibzugriff auf (nxt - 1) mod 8192 (Ring voll)
//   aendert wptr nicht und meldet err_ring_ovr. Zwischen dem Schreiben des Werts fuer nxt und dem
//   Strobe liegen mindestens 3 Takte (der Wert ist dann sicher im Leseregister).
//   Die Zeitbasis darf in dieser Betriebsart keinen Takt-Ausfall erkennen (tb_lost); dafuer ist
//   stall_active gedacht (docs/abweichungen/ap32.md §3).
//
// TXRING: von der PS ueber das Fenster beschrieben (byteweise, WSTRB) und gelesen. Die PL liest
//   fuer die Einspeisung fortlaufend die Adresse nxt (Port B) und fuer das Abspielen
//   (RING_CTRL[4] = tx_ring_play) im Takt tb_stb die Adresse t_abs. Wird der Ring verbraucht
//   (RXSEL = 2 oder Abspielen), setzt die PL das Wort t_abs nach tb_stb auf 0 (kein Wiederholen
//   alter Daten, wenn die PS zu spaet kommt); ein PS-Schreibzugriff auf dieselbe Adresse vor dem
//   Nullen hat Vorrang. Unterlauf (Wort n wird verbraucht, waehrend wptr == n): err_ring_ovr.
// TX-Ausgang (an hnap_rate_tx und hnap_loop): tx_stb + tx_i/q, registriert. Ohne Abspielen
//   = txp_stb/txp_i/q (von hnap_ofdm_tx) einen Takt spaeter, mit Abspielen 2 Takte nach tb_stb
//   der Wert TXRING[t_abs] (txp_stb wird dann nicht benutzt).
//
// RXRING: mit jedem tb_stb (tb_valid = 1) wird {rx_i, rx_q} an Adresse t_abs[12:0] geschrieben,
//   solange der Ring nicht eingefroren ist. RING_WPTR = {tw[15:0], 3'b0, tw[12:0]},
//   tw = (Index des zuletzt geschriebenen Abtastwerts + 1) mod 2^16: [12:0] ist die naechste
//   Schreibadresse (= aeltester Wert), Adresse a haelt Index tw - 1 - ((tw - 1 - a) mod 8192).
//   Einfrieren: RING_CTRL[0] freeze (Pegel) oder Trigger RING_CTRL[3:1] = c:
//     c = 0        kein Trigger; loescht einen ausgeloesten Trigger
//     c = 1...6    Ereignis trig_src[c] (Ein-Takt-Puls, Belegung in hnap_top, ap32.md §2)
//     c = 7        sofort
//   Jede Aenderung von c setzt den Trigger zurueck und stellt ihn mit dem neuen c scharf. Nach dem
//   Ereignis werden noch POST Abtastwerte geschrieben, dann friert der Ring ein und ev_trig pulst.
//
// Fensterbus (ARCH §8.1): xb_sel = xb_req UND Adresse in RXRING/TXRING (xb_addr[15:14] == 2'b01,
//   Dekodierung in hnap_dbg); xb_addr[13] = 0 RXRING (nur lesen, Schreiben wirkungslos),
//   1 TXRING; xb_addr[12:0] = Wortindex. xb_ack 2 Takte nach dem ersten Takt mit xb_sel.
`timescale 1ns/1ps
`default_nettype none

module hnap_dbg_ring #(
    parameter STALL_CPS = 128,              // Mindestabstand erzeugter Strobes (Kern-Vertrag >= 128)
    parameter POST      = 4096              // Abtastwerte nach dem Trigger (0...8191)
) (
    input  wire               clk,
    input  wire               rst,          // synchron, aktiv 1

    // ---- RX-Abtastwerte und Abtasttakt ---------------------------------------------
    input  wire               ant_stb,      // smp_stb von hnap_rate_rx
    input  wire signed [15:0] ant_i,
    input  wire signed [15:0] ant_q,
    input  wire signed [15:0] loop_i,       // von hnap_loop
    input  wire signed [15:0] loop_q,
    output reg                smp_stb_o,    // -> hnap_timebase.smp_stb
    output reg  signed [15:0] rx_i,         // -> Empfangskette
    output reg  signed [15:0] rx_q,

    // ---- Zeitbasis ---------------------------------------------------------------
    input  wire               tb_stb,
    input  wire               tb_valid,
    input  wire               tb_lost,
    input  wire [15:0]        t_abs,        // untere 16 bit

    // ---- TX-Abtastwerte ----------------------------------------------------------
    input  wire               txp_stb,      // von hnap_ofdm_tx
    input  wire signed [15:0] txp_i,
    input  wire signed [15:0] txp_q,
    output reg                tx_stb,       // -> hnap_rate_tx, hnap_loop
    output reg  signed [15:0] tx_i,
    output reg  signed [15:0] tx_q,

    // ---- Register, Ereignisse ------------------------------------------------------
    input  wire [4:0]         rxsel,        // [1:0] Quelle, [4] inject_stall
    input  wire [4:0]         ring_ctrl,    // [0] freeze, [3:1] Trigger, [4] tx_ring_play
    input  wire [6:1]         trig_src,
    output reg                ev_trig,
    output wire [31:0]        ring_wptr,
    output reg                err_ring_ovr,
    output wire               stall_active,
    output wire [12:0]        inj_level,

    // ---- Fensterbus ----------------------------------------------------------------
    input  wire               xb_sel,
    input  wire               xb_we,
    input  wire [13:0]        xb_addr,
    input  wire [31:0]        xb_wdata,
    input  wire [3:0]         xb_wstrb,
    output reg                xb_ack,
    output reg  [31:0]        xb_rdata
);
    localparam [31:0] STALL_32 = STALL_CPS;
    localparam [15:0] STALL_N  = STALL_32[15:0];
    localparam [31:0] POST_32  = POST;
    localparam [12:0] POST_N   = POST_32[12:0];

    wire [1:0]  src      = rxsel[1:0];
    wire        stall_en = rxsel[4] && (src == 2'd2);
    wire        play     = ring_ctrl[4];
    wire        consume  = (src == 2'd2) || play;
    wire [12:0] nxt      = (tb_valid && !tb_lost) ? (t_abs[12:0] + 13'd1) : 13'd0;
    wire        tb_ok    = tb_stb && tb_valid;

    // ================================================================== Fensterbus
    localparam [1:0] X_IDLE = 2'd0, X_RD = 2'd1, X_ACK = 2'd2;
    reg  [1:0]  xst_r;
    reg         xtx_r;
    reg         xwe_r;
    reg  [31:0] txa_rd_r;           // TXRING Port A Lesewert
    reg  [31:0] rxa_rd_r;           // RXRING Lesewert (PS)
    wire        x_start = (xst_r == X_IDLE) && xb_sel;
    wire        ps_txwr = x_start && xb_we && xb_addr[13];
    wire [12:0] ps_a    = xb_addr[12:0];

    always @(posedge clk) begin
        if (rst) begin
            xst_r    <= X_IDLE;
            xtx_r    <= 1'b0;
            xwe_r    <= 1'b0;
            xb_ack   <= 1'b0;
            xb_rdata <= 32'd0;
        end else begin
            xb_ack   <= 1'b0;
            xb_rdata <= 32'd0;
            case (xst_r)
                X_IDLE: begin
                    if (xb_sel) begin
                        xtx_r <= xb_addr[13];
                        xwe_r <= xb_we;
                        xst_r <= X_RD;
                    end
                end
                X_RD: begin
                    xb_ack   <= 1'b1;
                    xb_rdata <= xwe_r ? 32'd0 : (xtx_r ? txa_rd_r : rxa_rd_r);
                    xst_r    <= X_ACK;
                end
                default: xst_r <= X_IDLE;       // X_ACK: xb_sel steht hier noch
            endcase
        end
    end

    // ================================================================== TXRING
    reg  [31:0] txm [0:8191];
    reg         z_pend_r;           // Nullen von z_addr_r steht aus
    reg  [12:0] z_addr_r;
    wire        z_cancel = z_pend_r && ps_txwr && (ps_a == z_addr_r);
    wire        z_do     = z_pend_r && !x_start;
    // Port A: PS (Lesen/Schreiben) oder Nullen
    wire [12:0] a_addr   = x_start ? ps_a : z_addr_r;
    wire [3:0]  a_be     = ps_txwr ? xb_wstrb : (z_do ? 4'hF : 4'h0);
    wire [31:0] a_din    = ps_txwr ? xb_wdata : 32'd0;

    always @(posedge clk) begin
        if (a_be[0]) txm[a_addr][7:0]   <= a_din[7:0];
        if (a_be[1]) txm[a_addr][15:8]  <= a_din[15:8];
        if (a_be[2]) txm[a_addr][23:16] <= a_din[23:16];
        if (a_be[3]) txm[a_addr][31:24] <= a_din[31:24];
        txa_rd_r <= txm[a_addr];
    end

    // Port B: Abspielen (im Takt tb_stb, Adresse t_abs) oder Vorablesen fuer die Einspeisung (nxt)
    reg  [31:0] txb_rd_r;
    reg         b_play_r;           // txb_rd_r ist der Abspielwert
    reg         b_inj_r;            // txb_rd_r ist der Wert von nxt
    reg  [31:0] inj_r;              // Wert des naechsten Index
    wire        b_play   = tb_ok && play;
    wire [12:0] b_addr   = b_play ? t_abs[12:0] : nxt;

    always @(posedge clk)
        txb_rd_r <= txm[b_addr];

    // ================================================================== Einspeisung, Strobe
    reg         stall_d_r;
    reg  [12:0] wptr_r;
    reg  [12:0] wptr_d1_r;
    reg  [12:0] wptr_d2_r;
    reg  [15:0] gap_r;              // Takte seit dem letzten smp_stb_o (saettigend)
    wire [12:0] lvl      = wptr_d2_r - nxt;
    wire        gap_ok   = (gap_r >= STALL_N - 16'd1);
    wire        fire     = stall_en && stall_d_r && (lvl != 13'd0) && gap_ok && !smp_stb_o;
    wire        sel_stb  = stall_en ? fire : ant_stb;
    wire        full_wr  = ps_txwr && stall_en && (ps_a == nxt - 13'd1);
    wire        unf_rx   = sel_stb && (src == 2'd2) && (wptr_r == nxt);
    wire        unf_tx   = b_play && (wptr_r == t_abs[12:0]);

    assign stall_active = stall_en;
    assign inj_level    = stall_en ? lvl : 13'd0;

    always @(posedge clk) begin
        if (rst) begin
            stall_d_r    <= 1'b0;
            wptr_r       <= 13'd0;
            wptr_d1_r    <= 13'd0;
            wptr_d2_r    <= 13'd0;
            gap_r        <= 16'hFFFF;
            z_pend_r     <= 1'b0;
            z_addr_r     <= 13'd0;
            b_play_r     <= 1'b0;
            b_inj_r      <= 1'b0;
            inj_r        <= 32'd0;
            smp_stb_o    <= 1'b0;
            rx_i         <= 16'sd0;
            rx_q         <= 16'sd0;
            tx_stb       <= 1'b0;
            tx_i         <= 16'sd0;
            tx_q         <= 16'sd0;
            err_ring_ovr <= 1'b0;
        end else begin
            stall_d_r <= stall_en;
            // Schreibzeiger der PS; beim Eintritt in die angehaltene Zeit = nxt (Fuellstand 0)
            if (stall_en && !stall_d_r)
                wptr_r <= nxt;
            else if (ps_txwr && !full_wr)
                wptr_r <= ps_a + 13'd1;
            wptr_d1_r <= (stall_en && !stall_d_r) ? nxt : wptr_r;
            wptr_d2_r <= (stall_en && !stall_d_r) ? nxt : wptr_d1_r;

            // Port-B-Lesewerte zuordnen
            b_play_r <= b_play;
            b_inj_r  <= !b_play;
            if (b_inj_r)
                inj_r <= txb_rd_r;

            // RX-Eingang
            smp_stb_o <= sel_stb;
            if (sel_stb) begin
                case (src)
                    2'd1: begin rx_i <= loop_i;                  rx_q <= loop_q;                 end
                    2'd2: begin rx_i <= $signed(inj_r[31:16]);   rx_q <= $signed(inj_r[15:0]);   end
                    default: begin rx_i <= ant_i;                rx_q <= ant_q;                  end
                endcase
            end
            if (smp_stb_o)
                gap_r <= 16'd1;
            else if (gap_r != 16'hFFFF)
                gap_r <= gap_r + 16'd1;

            // TX-Ausgang
            tx_stb <= 1'b0;
            if (play) begin
                if (b_play_r) begin
                    tx_stb <= 1'b1;
                    tx_i   <= $signed(txb_rd_r[31:16]);
                    tx_q   <= $signed(txb_rd_r[15:0]);
                end
            end else if (txp_stb) begin
                tx_stb <= 1'b1;
                tx_i   <= txp_i;
                tx_q   <= txp_q;
            end

            // verbrauchtes Wort nullen
            if (tb_ok && consume) begin
                z_pend_r <= 1'b1;
                z_addr_r <= t_abs[12:0];
            end else if (z_do || z_cancel) begin
                z_pend_r <= 1'b0;
            end

            err_ring_ovr <= full_wr || unf_rx || unf_tx;
        end
    end

    // ================================================================== RXRING, Trigger
    reg  [31:0] rxm [0:8191];
    reg  [2:0]  tcode_r;
    reg         post_r;             // Ereignis erkannt, Nachlauf laeuft
    reg         tfrz_r;             // durch den Trigger eingefroren
    reg  [12:0] pcnt_r;
    reg  [15:0] tw_r;
    reg         thit;
    wire [2:0]  tcode   = ring_ctrl[3:1];
    wire        frozen  = ring_ctrl[0] || tfrz_r;
    wire        rx_wr   = tb_ok && !frozen;

    always @* begin
        case (tcode)
            3'd1:    thit = trig_src[1];
            3'd2:    thit = trig_src[2];
            3'd3:    thit = trig_src[3];
            3'd4:    thit = trig_src[4];
            3'd5:    thit = trig_src[5];
            3'd6:    thit = trig_src[6];
            3'd7:    thit = 1'b1;
            default: thit = 1'b0;
        endcase
    end

    always @(posedge clk) begin
        if (rx_wr)
            rxm[t_abs[12:0]] <= {rx_i, rx_q};
        rxa_rd_r <= rxm[ps_a];
    end

    always @(posedge clk) begin
        if (rst) begin
            tcode_r <= 3'd0;
            post_r  <= 1'b0;
            tfrz_r  <= 1'b0;
            pcnt_r  <= 13'd0;
            tw_r    <= 16'd0;
            ev_trig <= 1'b0;
        end else begin
            ev_trig <= 1'b0;
            tcode_r <= tcode;
            if (rx_wr)
                tw_r <= t_abs + 16'd1;
            if (tcode != tcode_r || tcode == 3'd0) begin
                post_r <= 1'b0;
                tfrz_r <= 1'b0;
            end else if (!tfrz_r) begin
                if (!post_r) begin
                    if (thit) begin
                        post_r <= 1'b1;
                        pcnt_r <= POST_N;
                    end
                end else if (pcnt_r == 13'd0) begin
                    post_r  <= 1'b0;
                    tfrz_r  <= 1'b1;
                    ev_trig <= 1'b1;
                end else if (rx_wr) begin
                    pcnt_r <= pcnt_r - 13'd1;
                end
            end
        end
    end

    assign ring_wptr = {tw_r, 3'b000, tw_r[12:0]};

    wire unused_ok = &{1'b0, rxsel[3:2]};
endmodule

`default_nettype wire
