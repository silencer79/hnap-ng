// ng_rxq_pack.v - RXQ-Paket 0xA6 eines NG-Datenschlitzes: Nutzbytes des LDPC-Decoders puffern, CRC16 prüfen,
// Kopf mit 5 Worten bauen, Paket an die RXQ geben (ng/fpga/einbau_plan.md §1.5; ng/rtl/ng_regs.yaml rxq_ng;
// fpga_ng/docs/ARCHITEKTUR.md §8.3 [NG])
//
// Vorbild: fpga/rtl/hnap_descr_crc.v (Bytepuffer, CRC, Zähler) mit fpga/rtl/hnap_rxq_pack.v (Wortbau). Einzige Stelle,
// an der das Format 0xA6 in der PL steht:
//   W0  [31:24] 0xA6   [23:20] type   [19:16] userid   [15:12] stufe   [11:0] len
//   W1  [31:16] frame  [15:13] sf     [12:11] slot     [10:9] rv   [8] crc_ok   [7] parity   [6] syn_ok
//       [5:0] durchlaeufe (out_its des Decoders, 5 bit, Bit 5 = 0)
//   W2  [31:0]  cfo    Frequenzwort des Schlitzes (mess_dtheta von ng_rx_slot, s32)
//   W3  [31:16] tau    Zeitlage in 1/8 Abtastwert (s9 vorzeichenrichtig auf s16)   [15:0] E[37:22]
//   W4  [31:16] sum_yg [15:0] sum_yu   Mantissen von Σ|Y|² der geraden bzw. ungeraden Träger des Referenzsymbols
//   W5… ceil(len/4) Worte, Byte i in Bits [8*(i mod 4)+7 : 8*(i mod 4)] von Wort 5 + i/4; unbenutzte Bytes des
//       letzten Worts = 0
//   len = Nutzbytes samt CRC16 je Stufe (k/8 aus ng/sim/stufen.py = txmem.tbs_bytes in ng_regs.yaml):
//       26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433 für Stufe 0 … 14.
//   crc_ok: CRC16 (hnap_crc_liquid, wie hnap_descr_crc.v:12-13) über die ersten len − 2 Bytes = {Byte len − 2,
//       Byte len − 1} (oberes Byte zuerst; die MAC hängt sie an, H/mac/mac_channels.c:116-119).
//   syn_ok = in_merker, durchlaeufe = in_its (out_merker/out_its von ng_ldpc_dec; übernommen mit dem letzten Byte).
//   sum_yg/sum_yu (FESTLEGUNG der Normierung, ng_regs.yaml:90-92): beide Summen (u40) werden gemeinsam um
//       sh = max(0, bl(h_pg ODER h_pu) − 16) bit nach rechts geschoben (abgeschnitten); der Exponent wird nicht
//       übertragen. Die PS rechnet SNR je Datenzelle = (sum_yg − sum_yu)/(2·sum_yu) (fpga_ng/sw/pl_common.c:224-230).
//
// Ablauf
//   start (nur bei idle = 1 wirksam) übernimmt die Kopffelder h_*; danach kommen die Nutzbytes aufsteigend über
//   in_valid/in_ready/in_data/in_last (in_ready = 1 im Empfangszustand, kein Gegendruck an den Decoder). Das Paket
//   wird immer geliefert, auch bei CRC-Fehler. Mit dem letzten Paketwort an der RXQ pulst done, idle wird 1.
//   Die Bytes werden bis in_last angenommen, gleich wie viele es sind (der Decoder darf nie stehen bleiben): passt
//   ihre Zahl nicht zu len, pulst err_len, crc_ok = 0, das Paket hat die Länge der Stufe (fehlende Bytes = alter
//   Pufferinhalt). Stufe 15 (kommt im Einbau nicht vor) ergibt len = 0, also nur die 5 Kopfworte.
//   abbruch (Puls; der Decoder wird neu gestartet, ng_rx_chain bei tb_restart): wirkt nur, solange noch Nutzbytes
//   erwartet werden (Empfangszustand) – das angefangene Paket entfällt ohne Zähler und ohne ein Wort an der RXQ.
//   Ein Paket, dessen Bytes schon vollständig da sind, läuft unberührt zu Ende (die RXQ kennt keinen Abbruch
//   mitten im Paket, fpga/rtl/hnap_rxq.v).
//   cnt_ok/cnt_bad: Ein-Takt-Pulse für CNT_CRC_OK_DATA/CNT_CRC_BAD_DATA (je Paket genau einer, vor dem Kopf).
// Takte (aus dem Ablauf gezählt, nicht gemessen; wr_ready = 1): Prüfung 1, Kopf 5 × 2, je Nutzbyte 2, je Nutzwort 2:
//   Stufe 14 (433 Byte, 109 Worte) 1 + 10 + 866 + 218 = 1 095 Takte vom letzten Byte bis done.
// Ausgang wr_valid/wr_data/wr_last ist ein Register (kurzer Weg in den Schreib-Arbiter der RXQ in ng_core).
// Speicher: Bytepuffer 512 × 8 mit Leseregister (Blockspeicher); kein Reset des Inhalts.
//
// C1: Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §2.1 Nr. 10, §3; ng/fpga/c1_naht.md §5.3, §7.5, §7.6);
// C1: Änderungen mit "// C1:" markiert. Mit h_c = 0 und ohne k_req/v_start (NG_CFG.sw_en = 0) ist jedes Paket bitgleich
// C1: zum Stand M2 (0xA6, 5 Kopfworte, gleiche Takte, gleiche Zählerpulse).
// C1:   Paket 0xA7 (h_c = 1 bei start bzw. v_start, immer bei k_req): W0[31:24] = 0xA7, sechstes Kopfwort W5 = h_w5 bzw.
// C1:     k_w5 (Feldlage ng_regs.yaml rxq_c: kennung[31:16], prozess[15:13], neu[12], sendungen[11:10], platz[9:7],
// C1:     verloren[6:4], 0, maske[2:0]); W1[5:0] durchlaeufe ist 6 bit breit (Daten: Bit 5 = 0 wie bisher).
// C1:   v_start (Puls bei idle, von ng_rx_ctl): verlorener Datenschlitz – Paket ohne Nutzbytes (len 0) mit den Kopffeldern
// C1:     h_type, h_userid, h_stufe, h_frame, h_sf, h_slot, h_rv, h_parity, h_c, h_w5; W2–W4 = 0, crc_ok = syn_ok =
// C1:     durchlaeufe = 0, kein cnt_ok/cnt_bad (Naht §7.5).
// C1:   zweiter Eingang k_* (ng_sw_rx; kurze Pakete Typ 8–12, in C1 nur Typ 10): eigene Kopffelder k_type, k_frame, k_sf,
// C1:     k_cfo, k_tau8, k_rssi_e_hi, k_pg, k_pu, k_w5, k_len (Nutzbytes 0 … 63, C1: 0 … 40), k_ok (→ crc_ok), k_its
// C1:     (→ durchlaeufe); W0.userid = W0.stufe = 0, W1.slot = W1.rv = 0, parity = k_sf[0], syn_ok = 0; Nutzbytes über
// C1:     k_valid/k_ready/k_data/k_last, ohne CRC und ohne cnt_ok/cnt_bad (passt ihre Zahl nicht zu k_len: err_len,
// C1:     crc_ok = 0). Vorrang: k_req steht (Pegel) → im Ruhezustand wird das k-Paket angenommen, k_start pulst im selben
// C1:     Takt (kombinatorisch), die Kopffelder werden übernommen. Solange k_req steht, meldet idle 0: ng_rx_ctl startet
// C1:     dann weder start noch v_start (beide nur bei idle wirksam). done pulst wie bisher nach dem letzten Wort.
// C1: ABWEICHUNG von der Naht §5.3 (sp_req/sp_start über ng_rx_ctl, Weiche der h_*/k_* in ng_rx_chain): die Wahl zwischen
// C1:   ng_sw_rx und ng_rx_ctl liegt hier, ng_sw_rx hat eigene Kopfeingänge; ng_rx_chain verdrahtet nur. Grund: keine
// C1:   Weiche über 170 Kopfbits außerhalb, und Vorrang und Annahme fallen in einem Takt zusammen (kein Wettlauf).
// C1: Takte: Kopf 6 × 2 statt 5 × 2 bei 0xA7; Paket ohne Nutzbytes 1 + 12 Takte vom Start bis done.
//
// C2: Meilenstein C2, Arbeitspaket C2.9 (ng/fpga/c2_naht.md §5.4, §7 Nr. 7); Änderung mit "// C2:" markiert.
// C2:   Neuer Eingang k_slot[1:0] → W1.slot der k-Pakete (bisher fest 0). Über die Rollenweiche in ng_rx_chain legt
// C2:   ng_sw_rx (UE, Paket Typ 10) 0 an, ng_ton_det (BS, Paket Typ 8 „Ton“) 0 für T1 und 1 für T2. Sonst unverändert:
// C2:   k_len (6 bit) trägt die 52 Nutzbytes des Pakets Typ 8; W0.userid/stufe, W1.rv, syn_ok bleiben 0. Mit k_slot = 0
// C2:   ist jedes Paket bitgleich zum Stand C1a.
`timescale 1ns/1ps
`default_nettype none

module ng_rxq_pack (
    input  wire               clk,
    input  wire               rst,              // synchron, aktiv 1
    // Auftrag: Kopffelder
    input  wire               start,
    input  wire               abbruch,          // Puls: angefangenes Paket im Empfangszustand verwerfen
    output wire               idle,
    input  wire [3:0]         h_type,           // 0 DL-Unicast, 1 DL-Broadcast, 4 UL-Daten
    input  wire [3:0]         h_userid,
    input  wire [3:0]         h_stufe,
    input  wire [15:0]        h_frame,
    input  wire [2:0]         h_sf,
    input  wire [1:0]         h_slot,
    input  wire [1:0]         h_rv,
    input  wire               h_parity,
    input  wire [31:0]        h_cfo,
    input  wire signed [8:0]  h_tau8,
    input  wire [15:0]        h_rssi_e_hi,
    input  wire [39:0]        h_pg,             // Σ|Y|² gerade Träger (mess_pg)
    input  wire [39:0]        h_pu,             // Σ|Y|² ungerade Träger (mess_pu)
    input  wire               h_c,              // C1: 1 = Paket 0xA7 mit W5 (NG_CFG.sw_en), 0 = 0xA6 wie M2
    input  wire [31:0]        h_w5,             // C1: Kopfwort W5 (nur bei h_c = 1)
    input  wire               v_start,          // C1: Puls bei idle: verlorener Schlitz, Paket mit len 0 (Kopf h_*)
    // C1: zweiter Eingang: kurze Pakete von ng_sw_rx (Vorrang vor start und v_start)
    input  wire               k_req,            // C1: Pegel, bis k_start
    output wire               k_start,          // C1: Puls: Paket angenommen, k_* übernommen
    input  wire [3:0]         k_type,           // C1: 10 Steuerworte (C3: 11, 12; C2: 8)
    input  wire [15:0]        k_frame,          // C1
    input  wire [2:0]         k_sf,             // C1
    input  wire [1:0]         k_slot,           // C2: → W1.slot (Typ 8: 0 = T1, 1 = T2; ng_sw_rx: 0)
    input  wire [31:0]        k_cfo,            // C1: W2
    input  wire signed [8:0]  k_tau8,           // C1: W3[31:16]
    input  wire [15:0]        k_rssi_e_hi,      // C1: W3[15:0]
    input  wire [39:0]        k_pg,             // C1: W4 wie h_pg
    input  wire [39:0]        k_pu,             // C1: W4 wie h_pu
    input  wire [31:0]        k_w5,             // C1: W5
    input  wire [5:0]         k_len,            // C1: Nutzbytes (C2: Typ 8 52)
    input  wire               k_ok,             // C1: → W1.crc_ok
    input  wire [5:0]         k_its,            // C1: → W1.durchlaeufe
    input  wire               k_valid,          // C1: Nutzbytes
    output wire               k_ready,          // C1
    input  wire [7:0]         k_data,           // C1
    input  wire               k_last,           // C1
    // Nutzbytes vom Decoder (out_* von ng_ldpc_dec)
    input  wire               in_valid,
    output wire               in_ready,
    input  wire [7:0]         in_data,
    input  wire               in_last,
    input  wire [4:0]         in_its,
    input  wire               in_merker,
    // Ergebnis
    output reg                done,
    output reg                cnt_ok,
    output reg                cnt_bad,
    output reg                err_len,
    // RXQ-Schreibseite (über den Arbiter in ng_core)
    output wire               wr_valid,
    input  wire               wr_ready,
    output wire [31:0]        wr_data,
    output wire               wr_last
);
    localparam [2:0] P_IDLE = 3'd0,     // wartet auf start
                     P_RX   = 3'd1,     // Nutzbytes annehmen
                     P_CHK  = 3'd2,     // CRC-Vergleich (wartet auf die Mantissen)
                     P_HDR  = 3'd3,     // Kopfworte W0 … W4
                     P_RD   = 3'd4,     // Pufferbyte lesen
                     P_BV   = 3'd5,     // Pufferbyte in das Wort legen
                     P_OUT  = 3'd6;     // Nutzwort abgeben

    // Paketlänge in Byte je Stufe (ng/sim/stufen.py: k/8; ng_regs.yaml txmem.tbs_bytes)
    function [8:0] f_len;
        input [3:0] st;
        begin
            case (st)
                4'd0:    f_len = 9'd26;
                4'd1:    f_len = 9'd43;
                4'd2:    f_len = 9'd65;
                4'd3:    f_len = 9'd86;
                4'd4:    f_len = 9'd97;
                4'd5:    f_len = 9'd130;
                4'd6:    f_len = 9'd173;
                4'd7:    f_len = 9'd195;
                4'd8:    f_len = 9'd216;
                4'd9:    f_len = 9'd260;
                4'd10:   f_len = 9'd292;
                4'd11:   f_len = 9'd325;
                4'd12:   f_len = 9'd346;
                4'd13:   f_len = 9'd390;
                4'd14:   f_len = 9'd433;
                default: f_len = 9'd0;
            endcase
        end
    endfunction

    // ================================================================== Register
    reg  [2:0]        st_r;
    reg  [3:0]        type_r, userid_r, stufe_r;
    reg  [8:0]        len_r;                // Bytes des Pakets
    reg  [8:0]        dlen_r;               // len − 2: Bytes unter der CRC
    reg  [15:0]       frame_r;
    reg  [2:0]        sf_r;
    reg  [1:0]        slot_r, rv_r;
    reg               parity_r;
    reg  [31:0]       cfo_r;
    reg  signed [8:0] tau_r;
    reg  [15:0]       rssi_r;
    reg  [39:0]       yg_r, yu_r;           // Summen, werden gemeinsam auf 16 bit geschoben
    reg  [9:0]        cnt_r;                // angenommene Bytes (sättigt bei 1023)
    reg  [15:0]       rxcrc_r;              // die beiden zuletzt empfangenen CRC-Bytes, letztes in [7:0]
    reg  [5:0]        its_r;                // C1: 6 bit (Daten: {0, in_its})
    reg               merker_r;
    reg               lenerr_r;
    reg               crc_ok_r;
    reg               c_r;                  // C1: Paket 0xA7 mit W5
    reg  [31:0]       w5_r;                 // C1
    reg               kurz_r;               // C1: Paket ohne CRC-Prüfung (k-Paket oder verlorener Schlitz)
    reg               src_k_r;              // C1: Nutzbytes kommen über k_*
    reg               kok_r;                // C1: crc_ok des kurzen Pakets
    reg  [2:0]        hidx_r;               // Kopfwort 0 … 4 (C1: … 5)
    reg  [8:0]        ridx_r;               // nächstes Pufferbyte
    reg  [1:0]        bpos_r;
    reg  [31:0]       acc_r;
    reg               last_r;
    reg               o_valid_r;
    reg  [31:0]       o_data_r;
    reg               o_last_r;

    reg  [7:0]        bufmem [0:511];
    reg  [7:0]        buf_q_r;

    wire              k_go     = k_req && (st_r == P_IDLE);                    // C1: kurzes Paket angenommen
    wire              start_ok = start && (st_r == P_IDLE) && !k_req;          // C1: + !k_req (Vorrang k)
    wire              b_valid  = src_k_r ? k_valid : in_valid;                 // C1: Bytequelle
    wire [7:0]        b_data   = src_k_r ? k_data  : in_data;                  // C1
    wire              b_last   = src_k_r ? k_last  : in_last;                  // C1
    wire              rx_hs    = (st_r == P_RX) && b_valid;                    // C1: war in_valid
    wire              is_data  = (cnt_r < {1'b0, dlen_r});
    wire [8:0]        len_w    = f_len(h_stufe);
    wire              nm_gross = |(yg_r[39:16] | yu_r[39:16]);
    wire [9:0]        cnt_nx   = cnt_r + 10'd1;
    wire [8:0]        ridx_nx  = ridx_r + 9'd1;

    assign idle     = (st_r == P_IDLE) && !k_req;                              // C1: + !k_req
    assign in_ready = (st_r == P_RX) && !src_k_r;                              // C1: + !src_k_r
    assign k_ready  = (st_r == P_RX) && src_k_r;                               // C1
    assign k_start  = k_go;                                                    // C1
    assign wr_valid = o_valid_r;
    assign wr_data  = o_data_r;
    assign wr_last  = o_last_r;

    // ================================================================== CRC16 über die Nutzbytes
    wire [15:0] crc16;
    /* verilator lint_off UNUSEDSIGNAL */
    wire [7:0]  crc8_unused;
    /* verilator lint_on UNUSEDSIGNAL */

    hnap_crc_liquid u_crc (
        .clk(clk), .rst(rst), .init(start_ok),
        .byte_valid(rx_hs && is_data), .byte_data(b_data),                     // C1: war in_data
        .crc8(crc8_unused), .crc16(crc16)
    );

    // ================================================================== Bytepuffer (Blockspeicher, Leseregister)
    always @(posedge clk) begin
        if (rx_hs && !cnt_r[9])
            bufmem[cnt_r[8:0]] <= b_data;                                      // C1: war in_data
        buf_q_r <= bufmem[ridx_r];
    end

    // ================================================================== Kopfworte
    wire [31:0] w0 = {(c_r ? 8'hA7 : 8'hA6), type_r, userid_r, stufe_r, 3'd0, len_r};   // C1: Magic nach c_r
    wire [31:0] w1 = {frame_r, sf_r, slot_r, rv_r, crc_ok_r, parity_r, merker_r, its_r}; // C1: its_r 6 bit (war 1'b0, 5 bit)
    wire [31:0] w3 = {{7{tau_r[8]}}, tau_r, rssi_r};
    wire [31:0] w4 = {yg_r[15:0], yu_r[15:0]};
    reg  [31:0] hword;
    always @* begin
        case (hidx_r)
            3'd0:    hword = w0;
            3'd1:    hword = w1;
            3'd2:    hword = cfo_r;
            3'd3:    hword = w3;
            3'd4:    hword = w4;                                               // C1: war default
            default: hword = w5_r;                                             // C1: W5 (nur bei c_r = 1 erreicht)
        endcase
    end
    wire        hlast = (hidx_r == (c_r ? 3'd5 : 3'd4));                       // C1: war (hidx_r == 3'd4)

    // ================================================================== Ablauf
    always @(posedge clk) begin
        if (rst) begin
            st_r      <= P_IDLE;
            type_r    <= 4'd0;
            userid_r  <= 4'd0;
            stufe_r   <= 4'd0;
            len_r     <= 9'd0;
            dlen_r    <= 9'd0;
            frame_r   <= 16'd0;
            sf_r      <= 3'd0;
            slot_r    <= 2'd0;
            rv_r      <= 2'd0;
            parity_r  <= 1'b0;
            cfo_r     <= 32'd0;
            tau_r     <= 9'sd0;
            rssi_r    <= 16'd0;
            yg_r      <= 40'd0;
            yu_r      <= 40'd0;
            cnt_r     <= 10'd0;
            rxcrc_r   <= 16'd0;
            its_r     <= 6'd0;                  // C1: 6 bit
            merker_r  <= 1'b0;
            lenerr_r  <= 1'b0;
            crc_ok_r  <= 1'b0;
            c_r       <= 1'b0;                  // C1
            w5_r      <= 32'd0;                 // C1
            kurz_r    <= 1'b0;                  // C1
            src_k_r   <= 1'b0;                  // C1
            kok_r     <= 1'b0;                  // C1
            hidx_r    <= 3'd0;
            ridx_r    <= 9'd0;
            bpos_r    <= 2'd0;
            acc_r     <= 32'd0;
            last_r    <= 1'b0;
            o_valid_r <= 1'b0;
            o_data_r  <= 32'd0;
            o_last_r  <= 1'b0;
            done      <= 1'b0;
            cnt_ok    <= 1'b0;
            cnt_bad   <= 1'b0;
            err_len   <= 1'b0;
        end else begin
            done    <= 1'b0;
            cnt_ok  <= 1'b0;
            cnt_bad <= 1'b0;
            err_len <= 1'b0;

            // gemeinsame Normierung der beiden Summen: 1 bit je Takt, bis beide in 16 bit passen (höchstens 24 Takte,
            // fertig lange vor dem letzten Byte; P_CHK wartet trotzdem darauf)
            if (nm_gross) begin
                yg_r <= {1'b0, yg_r[39:1]};
                yu_r <= {1'b0, yu_r[39:1]};
            end

            case (st_r)
            P_IDLE: begin
                if (k_req) begin
                    // C1: kurzes Paket von ng_sw_rx (Vorrang): eigene Kopffelder, keine CRC, Bytes über k_*
                    type_r   <= k_type;
                    userid_r <= 4'd0;
                    stufe_r  <= 4'd0;
                    len_r    <= {3'd0, k_len};
                    dlen_r   <= 9'd0;
                    frame_r  <= k_frame;
                    sf_r     <= k_sf;
                    slot_r   <= k_slot;                     // C2: war 2'd0
                    rv_r     <= 2'd0;
                    parity_r <= k_sf[0];
                    cfo_r    <= k_cfo;
                    tau_r    <= k_tau8;
                    rssi_r   <= k_rssi_e_hi;
                    yg_r     <= k_pg;
                    yu_r     <= k_pu;
                    cnt_r    <= 10'd0;
                    rxcrc_r  <= 16'd0;
                    its_r    <= k_its;
                    merker_r <= 1'b0;
                    lenerr_r <= 1'b0;
                    ridx_r   <= 9'd0;
                    hidx_r   <= 3'd0;
                    c_r      <= 1'b1;
                    w5_r     <= k_w5;
                    kurz_r   <= 1'b1;
                    src_k_r  <= 1'b1;
                    kok_r    <= k_ok;
                    st_r     <= (k_len == 6'd0) ? P_CHK : P_RX;
                end else if (start) begin
                    type_r   <= h_type;
                    userid_r <= h_userid;
                    stufe_r  <= h_stufe;
                    len_r    <= len_w;
                    dlen_r   <= (len_w >= 9'd2) ? (len_w - 9'd2) : 9'd0;
                    frame_r  <= h_frame;
                    sf_r     <= h_sf;
                    slot_r   <= h_slot;
                    rv_r     <= h_rv;
                    parity_r <= h_parity;
                    cfo_r    <= h_cfo;
                    tau_r    <= h_tau8;
                    rssi_r   <= h_rssi_e_hi;
                    yg_r     <= h_pg;
                    yu_r     <= h_pu;
                    cnt_r    <= 10'd0;
                    rxcrc_r  <= 16'd0;
                    its_r    <= 6'd0;                       // C1: 6 bit
                    merker_r <= 1'b0;
                    lenerr_r <= 1'b0;
                    ridx_r   <= 9'd0;
                    hidx_r   <= 3'd0;
                    c_r      <= h_c;                        // C1
                    w5_r     <= h_w5;                       // C1
                    kurz_r   <= 1'b0;                       // C1
                    src_k_r  <= 1'b0;                       // C1
                    kok_r    <= 1'b0;                       // C1
                    st_r     <= P_RX;
                end else if (v_start) begin
                    // C1: verlorener Schlitz: Kopf wie angeordnet, len 0, W2–W4 = 0, ohne Prüfung
                    type_r   <= h_type;
                    userid_r <= h_userid;
                    stufe_r  <= h_stufe;
                    len_r    <= 9'd0;
                    dlen_r   <= 9'd0;
                    frame_r  <= h_frame;
                    sf_r     <= h_sf;
                    slot_r   <= h_slot;
                    rv_r     <= h_rv;
                    parity_r <= h_parity;
                    cfo_r    <= 32'd0;
                    tau_r    <= 9'sd0;
                    rssi_r   <= 16'd0;
                    yg_r     <= 40'd0;
                    yu_r     <= 40'd0;
                    cnt_r    <= 10'd0;
                    rxcrc_r  <= 16'd0;
                    its_r    <= 6'd0;
                    merker_r <= 1'b0;
                    lenerr_r <= 1'b0;
                    ridx_r   <= 9'd0;
                    hidx_r   <= 3'd0;
                    c_r      <= h_c;
                    w5_r     <= h_w5;
                    kurz_r   <= 1'b1;
                    src_k_r  <= 1'b0;
                    kok_r    <= 1'b0;
                    st_r     <= P_CHK;
                end
            end
            P_RX: begin
                if (abbruch) begin
                    st_r <= P_IDLE;                 // Decoder neu gestartet: es kommen keine Bytes mehr
                end else if (b_valid) begin         // C1: war in_valid (Bytequelle nach src_k_r)
                    // C1: rxcrc_r bleibt am Decoder-Eingang (kurze Pakete prüfen keine CRC; Zeile ist Anker der
                    // C1: Mutante M9 in ng/tb/m2/run_m2.py)
                    if (!is_data)
                        rxcrc_r <= {rxcrc_r[7:0], in_data};
                    if (cnt_r != 10'h3FF)
                        cnt_r <= cnt_nx;
                    if (!src_k_r) begin             // C1: Durchläufe und Merker nur vom Decoder
                        its_r    <= {1'b0, in_its};
                        merker_r <= in_merker;
                    end
                    if (b_last) begin
                        lenerr_r <= (cnt_nx != {1'b0, len_r});
                        st_r     <= P_CHK;
                    end
                end
            end
            P_CHK: begin
                // crc16 gilt: das letzte Byte unter der CRC ist mindestens zwei Annahmen alt
                if (!nm_gross) begin
                    if (kurz_r) begin               // C1: ohne CRC und ohne cnt_ok/cnt_bad
                        crc_ok_r <= kok_r && !lenerr_r;
                    end else begin
                        crc_ok_r <= (crc16 == rxcrc_r) && !lenerr_r;
                        if ((crc16 == rxcrc_r) && !lenerr_r)
                            cnt_ok <= 1'b1;
                        else
                            cnt_bad <= 1'b1;
                    end
                    err_len <= lenerr_r;
                    hidx_r  <= 3'd0;
                    st_r    <= P_HDR;
                end
            end
            P_HDR: begin
                if (!o_valid_r) begin
                    o_valid_r <= 1'b1;
                    o_data_r  <= hword;
                    o_last_r  <= hlast && (len_r == 9'd0);
                end else if (wr_ready) begin
                    o_valid_r <= 1'b0;
                    if (hlast) begin
                        bpos_r <= 2'd0;
                        acc_r  <= 32'd0;
                        if (len_r == 9'd0) begin
                            done <= 1'b1;
                            st_r <= P_IDLE;
                        end else begin
                            st_r <= P_RD;
                        end
                    end else begin
                        hidx_r <= hidx_r + 3'd1;
                    end
                end
            end
            P_RD: begin                         // buf_q_r <= bufmem[ridx_r] in diesem Takt
                st_r <= P_BV;
            end
            P_BV: begin
                case (bpos_r)
                    2'd0:    acc_r[7:0]   <= buf_q_r;
                    2'd1:    acc_r[15:8]  <= buf_q_r;
                    2'd2:    acc_r[23:16] <= buf_q_r;
                    default: acc_r[31:24] <= buf_q_r;
                endcase
                bpos_r <= bpos_r + 2'd1;
                ridx_r <= ridx_nx;
                if ((bpos_r == 2'd3) || (ridx_nx == len_r)) begin
                    last_r <= (ridx_nx == len_r);
                    st_r   <= P_OUT;
                end else begin
                    st_r   <= P_RD;
                end
            end
            P_OUT: begin
                if (!o_valid_r) begin
                    o_valid_r <= 1'b1;
                    o_data_r  <= acc_r;
                    o_last_r  <= last_r;
                end else if (wr_ready) begin
                    o_valid_r <= 1'b0;
                    bpos_r    <= 2'd0;
                    acc_r     <= 32'd0;
                    if (last_r) begin
                        done <= 1'b1;
                        st_r <= P_IDLE;
                    end else begin
                        st_r <= P_RD;
                    end
                end
            end
            default: st_r <= P_IDLE;
            endcase
        end
    end
endmodule

`default_nettype wire
