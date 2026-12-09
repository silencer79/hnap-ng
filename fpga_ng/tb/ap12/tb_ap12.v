// tb_ap12.v - Testbench fuer rtl/hnap_ilv_rom.v (AP-12), Ebene A, beide Richtungen gleichzeitig
//
//   Senderichtung:   <satz>/s2_fecout_bits.txt (nur kind = dlslot/ulslot) -> ap12_tx_wrap
//                    ("schreibt nach tab[i]") -> Vergleich gegen <satz>/s3_intlv_bits.txt
//   Empfangsrichtung: <satz>/r2_llr.txt bzw. b2_bs_llr.txt -> ap12_rx_wrap ("liest tab[i]")
//                    -> Vergleich gegen die Datenslot-Datensaetze von r3_fecin_soft.txt bzw.
//                    b3_bs_fecin_soft.txt (Auswahl: ap12_prep.py rx)
// Beide Huellen haengen an je einem Leseport DESSELBEN ROMs und laufen gleichzeitig mit
// voneinander unabhaengigen MCS und Zeitpunkten (+swap=1 tauscht die Ports).
// Die Testbench rechnet nichts nach; jedes Ausgangswort geht an hnap_tb_cmp.
//
// Zusaetzlich je Block (Zaehler im Bericht):
//   - Blocklaenge = Laengenfeld des Sollwert-Index; Kopfzeilenfelder sf/kind/slot/mcs der
//     Sendedatensaetze = die des Sollwert-Datensatzes
//   - keine Adresse zweimal geschrieben (TX) bzw. gelesen (RX)
//   - ungerade Blocklaenge in Bytes (MCS 1, 3, 5; D09 §10 Nr. 9): fuer die letzten 8 Bits
//     tab[i] = i (Adressmitschrift) und Ausgangswert = Eingangswert an derselben Stelle
//
// Plusargs:
//   +tx_hex= +tx_idx=             s2_fecout_bits (vec2hex)     [+tx_force_mcs=]
//   +txc_exp= +txe_idx=           s3_intlv_bits (vec2hex)      [+txc_rpt=]
//   +rx_hex= +rx_idx= +rx_mcs=    llr (vec2hex) und MCS-Liste  [+rx_force_mcs=]
//   +rxc_exp= +rxe_idx=           fecin_soft, nur Datenslots   [+rxc_rpt=]
//   +gap_mode=0|1|2               0 = ohne Pausen, 1 = Pseudozufallsluecken, 2 = ein Zugriff je
//                                 smp_stb (hnap_tb_strobe, +hnap_strobe_mode=0|1)
//   +swap=0|1                     0: TX an Port a, RX an Port b; 1: umgekehrt
//   +len_rpt=                     je Block "T|R mcs len"
//   +txo_file= +rxo_file=         Mitschrift aller Ausgangsworte je Richtung ("idx wert")
//   +tb_rpt=                      eine Zeile, Felder siehe $fwrite unten
// Exit-Code 0 nur ohne jede Abweichung.
`timescale 1ns/1ps
`default_nettype none

module tb_ap12;
    parameter NF        = 10;
    parameter DEPTH     = 262144;
    parameter REC_DEPTH = 256;
`ifdef AP12_ROM
    parameter ROM_FILE  = `AP12_ROM;
`else
    parameter ROM_FILE  = "ilv_tab.hex";
`endif

    localparam F_LEN  = 1;
    localparam F_SF   = 2;
    localparam F_KIND = 4;
    localparam F_SLOT = 5;
    localparam F_MCS  = 6;

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [31:0] txe_mem [0:REC_DEPTH*NF];
    reg [31:0] rxe_mem [0:REC_DEPTH*NF];
    reg [8*1024-1:0] txe_file;
    reg [8*1024-1:0] rxe_file;
    reg [8*1024-1:0] len_rpt_file;
    reg [8*1024-1:0] txo_file;
    reg [8*1024-1:0] rxo_file;
    reg [8*1024-1:0] tb_rpt_file;
    integer gap_mode;
    integer swap;
    integer n_txe;
    integer n_rxe;
    integer i;
    integer fo_len;
    integer fo_txo;
    integer fo_rxo;
    integer fo_rpt;
    integer errors;
    integer cycles;

    // Sendeseite
    integer tx_o_rec;
    integer tx_o_cnt;
    integer tx_n_out;
    integer tx_coll;
    integer tx_odd_blk;
    integer tx_odd_addr;
    integer tx_odd_data;
    integer tx_even_fix;        // Bloecke gerader MCS, deren letzte 8 Bits alle am Platz bleiben
    integer tx_tail_fix;
    reg [31:0] tx_blk_sf;
    reg [31:0] tx_blk_kind;
    reg [31:0] tx_blk_slot;
    reg [31:0] tx_blk_mcsf;
    reg [31:0] tx_blk_len;
    reg [2:0]  tx_blk_mcs;
    reg [7:0]  tx_tail;
    reg        tx_done_r;
    reg        tx_closed;
    // Empfangsseite
    integer rx_o_rec;
    integer rx_o_cnt;
    integer rx_n_out;
    integer rx_dup;
    integer rx_odd_blk;
    integer rx_odd_addr;
    integer rx_odd_data;
    integer rx_even_fix;
    integer rx_tail_fix;
    reg [31:0] rx_blk_len;
    reg [2:0]  rx_blk_mcs;
    reg [7:0]  rx_tail [0:7];
    reg        rx_done_r;
    reg        rx_closed;

    reg [15:0] lfsr;
    reg        tx_tok;
    reg        rx_tok;
    reg [2:0]  stb_sr;

    wire        smp_stb;
    wire [31:0] smp_cnt;
    wire [31:0] stb_mode;

    wire        tx_gate = (gap_mode == 0) ? 1'b1 : (gap_mode == 1) ? lfsr[0] : tx_tok;
    wire        rx_gate = (gap_mode == 0) ? 1'b1 : (gap_mode == 1) ? (lfsr[3] ^ lfsr[7]) : rx_tok;

    wire             txf_valid;
    wire [3:0]       txf_data;
    wire [11:0]      txf_k;
    wire             txf_last;
    wire [2:0]       txf_mcs;
    wire [31:0]      txf_len;
    wire [NF*32-1:0] txf_fields;
    wire [31:0]      txf_rec;
    wire             txf_done;
    wire [31:0]      txf_nrec;
    wire [31:0]      txf_nwords;
    wire             tx_ready;
    wire             tx_take = txf_valid && tx_ready;

    wire             rxf_valid;
    wire [7:0]       rxf_data;
    wire [11:0]      rxf_k;
    wire             rxf_last;
    wire [2:0]       rxf_mcs;
    wire [31:0]      rxf_len;
    wire [NF*32-1:0] rxf_fields;
    wire [31:0]      rxf_rec;
    wire             rxf_done;
    wire [31:0]      rxf_nrec;
    wire [31:0]      rxf_nwords;
    wire             rx_ready;
    wire             rx_take = rxf_valid && rx_ready;

    wire        tx_rom_en;
    wire [2:0]  tx_rom_mcs;
    wire [11:0] tx_rom_i;
    wire [11:0] tx_rom_tab;
    wire        tx_out_valid;
    wire        tx_out_bit;
    wire [11:0] tx_out_idx;
    wire        tx_out_last;
    wire        tx_wr_valid;
    wire [11:0] tx_wr_i;
    wire [11:0] tx_wr_addr;
    wire        tx_wr_coll;

    wire        rx_rom_en;
    wire [2:0]  rx_rom_mcs;
    wire [11:0] rx_rom_i;
    wire [11:0] rx_rom_tab;
    wire        rx_out_valid;
    wire [7:0]  rx_out_soft;
    wire [11:0] rx_out_idx;
    wire        rx_out_last;
    wire        rx_rd_valid;
    wire [11:0] rx_rd_i;
    wire [11:0] rx_rd_addr;
    wire        rx_rd_dup;

    wire        sw = (swap != 0);
    wire        a_en  = sw ? rx_rom_en  : tx_rom_en;
    wire [2:0]  a_mcs = sw ? rx_rom_mcs : tx_rom_mcs;
    wire [11:0] a_i   = sw ? rx_rom_i   : tx_rom_i;
    wire        b_en  = sw ? tx_rom_en  : rx_rom_en;
    wire [2:0]  b_mcs = sw ? tx_rom_mcs : rx_rom_mcs;
    wire [11:0] b_i   = sw ? tx_rom_i   : rx_rom_i;
    wire [11:0] a_tab;
    wire [11:0] b_tab;
    assign tx_rom_tab = sw ? b_tab : a_tab;
    assign rx_rom_tab = sw ? a_tab : b_tab;

    wire        txc_finished;
    wire [31:0] txc_n;
    wire [31:0] txc_err;
    wire        rxc_finished;
    wire [31:0] rxc_n;
    wire [31:0] rxc_err;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(gap_mode == 2),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    ap12_feed #(
        .NAME("tx"), .WIDTH(4), .DEPTH(DEPTH), .REC_DEPTH(REC_DEPTH), .NF(NF),
        .DATA_ONLY(1), .MCS_SRC(0)
    ) u_txf (
        .clk(clk), .rst(rst), .gate(tx_gate), .ready(tx_ready),
        .valid(txf_valid), .data(txf_data), .k(txf_k), .last(txf_last), .mcs(txf_mcs),
        .len(txf_len), .fields(txf_fields), .rec(txf_rec), .done(txf_done),
        .n_rec_o(txf_nrec), .n_words_o(txf_nwords)
    );

    ap12_feed #(
        .NAME("rx"), .WIDTH(8), .DEPTH(DEPTH), .REC_DEPTH(REC_DEPTH), .NF(NF),
        .DATA_ONLY(0), .MCS_SRC(1)
    ) u_rxf (
        .clk(clk), .rst(rst), .gate(rx_gate), .ready(rx_ready),
        .valid(rxf_valid), .data(rxf_data), .k(rxf_k), .last(rxf_last), .mcs(rxf_mcs),
        .len(rxf_len), .fields(rxf_fields), .rec(rxf_rec), .done(rxf_done),
        .n_rec_o(rxf_nrec), .n_words_o(rxf_nwords)
    );

    hnap_ilv_rom #(.TAB_FILE(ROM_FILE)) u_dut (
        .clk(clk),
        .a_en(a_en), .a_mcs(a_mcs), .a_i(a_i), .a_tab(a_tab),
        .b_en(b_en), .b_mcs(b_mcs), .b_i(b_i), .b_tab(b_tab)
    );

    ap12_tx_wrap u_tx (
        .clk(clk), .rst(rst), .mcs(txf_mcs),
        .in_valid(txf_valid), .in_ready(tx_ready), .in_bit(txf_data[0]), .in_idx(txf_k),
        .in_last(txf_last),
        .rom_en(tx_rom_en), .rom_mcs(tx_rom_mcs), .rom_i(tx_rom_i), .rom_tab(tx_rom_tab),
        .out_valid(tx_out_valid), .out_bit(tx_out_bit), .out_idx(tx_out_idx),
        .out_last(tx_out_last),
        .wr_valid(tx_wr_valid), .wr_i(tx_wr_i), .wr_addr(tx_wr_addr), .wr_coll(tx_wr_coll)
    );

    ap12_rx_wrap u_rx (
        .clk(clk), .rst(rst), .mcs(rx_blk_mcs),
        .in_valid(rxf_valid), .in_ready(rx_ready), .in_soft(rxf_data), .in_last(rxf_last),
        .go(rx_gate),
        .rom_en(rx_rom_en), .rom_mcs(rx_rom_mcs), .rom_i(rx_rom_i), .rom_tab(rx_rom_tab),
        .out_valid(rx_out_valid), .out_soft(rx_out_soft), .out_idx(rx_out_idx),
        .out_last(rx_out_last),
        .rd_valid(rx_rd_valid), .rd_i(rx_rd_i), .rd_addr(rx_rd_addr), .rd_dup(rx_rd_dup)
    );

    hnap_tb_cmp #(
        .NAME("txc"), .WIDTH(4), .DEPTH(DEPTH), .SIGNED(0)
    ) u_txc (
        .clk(clk), .rst(rst), .valid(tx_out_valid), .data({3'b000, tx_out_bit}),
        .done(tx_done_r), .finished(txc_finished), .n_cmp(txc_n), .n_err(txc_err)
    );

    hnap_tb_cmp #(
        .NAME("rxc"), .WIDTH(8), .DEPTH(DEPTH), .SIGNED(0)
    ) u_rxc (
        .clk(clk), .rst(rst), .valid(rx_out_valid), .data(rx_out_soft),
        .done(rx_done_r), .finished(rxc_finished), .n_cmp(rxc_n), .n_err(rxc_err)
    );

    initial begin
        if (!$value$plusargs("txe_idx=%s", txe_file))     $fatal(1, "tb_ap12: +txe_idx= fehlt");
        if (!$value$plusargs("rxe_idx=%s", rxe_file))     $fatal(1, "tb_ap12: +rxe_idx= fehlt");
        if (!$value$plusargs("len_rpt=%s", len_rpt_file)) $fatal(1, "tb_ap12: +len_rpt= fehlt");
        if (!$value$plusargs("txo_file=%s", txo_file))    $fatal(1, "tb_ap12: +txo_file= fehlt");
        if (!$value$plusargs("rxo_file=%s", rxo_file))    $fatal(1, "tb_ap12: +rxo_file= fehlt");
        if (!$value$plusargs("tb_rpt=%s", tb_rpt_file))   $fatal(1, "tb_ap12: +tb_rpt= fehlt");
        if (!$value$plusargs("gap_mode=%d", gap_mode)) gap_mode = 0;
        if (!$value$plusargs("swap=%d", swap))         swap = 0;
        if (gap_mode < 0 || gap_mode > 2) $fatal(1, "tb_ap12: +gap_mode muss 0, 1 oder 2 sein");
        for (i = 0; i <= REC_DEPTH*NF; i = i + 1) begin
            txe_mem[i] = 32'hxxxxxxxx;
            rxe_mem[i] = 32'hxxxxxxxx;
        end
        $readmemh(txe_file, txe_mem);
        $readmemh(rxe_file, rxe_mem);
        n_txe = 0;
        while (n_txe <= REC_DEPTH*NF && (^txe_mem[n_txe]) !== 1'bx) n_txe = n_txe + 1;
        n_rxe = 0;
        while (n_rxe <= REC_DEPTH*NF && (^rxe_mem[n_rxe]) !== 1'bx) n_rxe = n_rxe + 1;
        if (n_txe == 0 || n_txe % NF != 0 || n_txe > REC_DEPTH*NF ||
            n_rxe == 0 || n_rxe % NF != 0 || n_rxe > REC_DEPTH*NF)
            $fatal(1, "tb_ap12: Sollwert-Index leer oder unpassend");
        fo_len = $fopen(len_rpt_file, "w");
        fo_txo = $fopen(txo_file, "w");
        fo_rxo = $fopen(rxo_file, "w");
        if (fo_len == 0 || fo_txo == 0 || fo_rxo == 0) $fatal(1, "tb_ap12: Ausgabedatei nicht schreibbar");
        errors = 0; cycles = 0;
        tx_o_rec = 0; tx_o_cnt = 0; tx_n_out = 0; tx_coll = 0;
        tx_odd_blk = 0; tx_odd_addr = 0; tx_odd_data = 0; tx_even_fix = 0; tx_tail_fix = 0;
        tx_done_r = 1'b0; tx_closed = 1'b0;
        tx_blk_sf = 32'd0; tx_blk_kind = 32'd0; tx_blk_slot = 32'd0; tx_blk_mcsf = 32'd0; tx_blk_len = 32'd0; tx_blk_mcs = 3'd0; tx_tail = 8'd0;
        rx_o_rec = 0; rx_o_cnt = 0; rx_n_out = 0; rx_dup = 0;
        rx_odd_blk = 0; rx_odd_addr = 0; rx_odd_data = 0; rx_even_fix = 0; rx_tail_fix = 0;
        rx_done_r = 1'b0; rx_closed = 1'b0;
        rx_blk_len = 32'd0; rx_blk_mcs = 3'd0;
        lfsr = 16'hace1; tx_tok = 1'b0; rx_tok = 1'b0; stb_sr = 3'd0;
        rst = 1'b1; rst_cnt = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8) rst <= 1'b0;
        else                 rst_cnt <= rst_cnt + 4'd1;
    end

    // Watchdog: je Wort hoechstens 2 Zugriffe zu 391 Takten + Reserve
    always @(posedge clk) begin
        cycles = cycles + 1;
        if (cycles > (txf_nwords + rxf_nwords) * 1000 + 400000) begin
            $display("HNAP_TB_RESULT tb_ap12 FAIL Watchdog");
            $fatal(1, "tb_ap12: Watchdog");
        end
    end

    // Zugriffsraster: Zufallsluecken bzw. ein Zugriff je smp_stb (RX-Seite 3 Takte versetzt)
    always @(posedge clk) begin
        if (!rst) begin
            lfsr   <= {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
            stb_sr <= {stb_sr[1:0], smp_stb};
            if (tx_take)               tx_tok <= 1'b0;
            if (smp_stb)               tx_tok <= 1'b1;
            if (rx_take || rx_rom_en)  rx_tok <= 1'b0;
            if (stb_sr[2])             rx_tok <= 1'b1;
        end
    end

    // ---------------------------------------------------------------- Sendeseite
    always @(posedge clk) begin
        tx_done_r <= 1'b0;
        if (!rst && !tx_closed) begin
            if (tx_take) begin
                if (txf_k == 12'd0) begin
                    tx_blk_sf     <= txf_fields[F_SF*32 +: 32];
                    tx_blk_kind   <= txf_fields[F_KIND*32 +: 32];
                    tx_blk_slot   <= txf_fields[F_SLOT*32 +: 32];
                    tx_blk_mcsf   <= txf_fields[F_MCS*32 +: 32];
                    tx_blk_len    <= txf_len;
                    tx_blk_mcs    <= txf_mcs;
                end
                if ({20'd0, txf_k} + 32'd8 >= txf_len)
                    tx_tail[txf_len - 1 - {20'd0, txf_k}] <= txf_data[0];
            end
            if (tx_wr_valid) begin
                if (tx_wr_coll) begin
                    tx_coll = tx_coll + 1;
                    if (tx_coll < 8)
                        $display("tb_ap12: TX Adresse %0d zweimal beschrieben (Block %0d, i=%0d)",
                                 tx_wr_addr, tx_o_rec, tx_wr_i);
                end
                if ({20'd0, tx_wr_i} + 32'd8 >= tx_blk_len) begin
                    if (tx_wr_addr === tx_wr_i) tx_tail_fix = tx_tail_fix + 1;
                    if (tx_blk_mcs[0]) begin
                        tx_odd_addr = tx_odd_addr + 1;
                        if (tx_wr_addr !== tx_wr_i) begin
                            errors = errors + 1;
                            $display("tb_ap12: TX MCS %0d: tab[%0d]=%0d, letztes Byte bleibt nicht",
                                     tx_blk_mcs, tx_wr_i, tx_wr_addr);
                        end
                    end
                end
            end
            if (tx_out_valid) begin
                $fwrite(fo_txo, "%0d %b\n", tx_out_idx, tx_out_bit);
                if (tx_out_idx !== tx_o_cnt[11:0]) errors = errors + 1;
                if (tx_blk_mcs[0] && {20'd0, tx_out_idx} + 32'd8 >= tx_blk_len) begin
                    tx_odd_data = tx_odd_data + 1;
                    if (tx_out_bit !== tx_tail[tx_blk_len - 1 - {20'd0, tx_out_idx}]) begin
                        errors = errors + 1;
                        $display("tb_ap12: TX MCS %0d Bit %0d: Ausgang != Eingang im letzten Byte",
                                 tx_blk_mcs, tx_out_idx);
                    end
                end
                tx_o_cnt = tx_o_cnt + 1;
                tx_n_out = tx_n_out + 1;
                if (tx_out_last) begin
                    $fwrite(fo_len, "T %0d %0d\n", tx_blk_mcs, tx_o_cnt);
                    if (tx_o_rec * NF >= n_txe ||
                        tx_o_cnt != txe_mem[tx_o_rec*NF + F_LEN] ||
                        tx_o_cnt != tx_blk_len ||
                        tx_blk_sf   !== txe_mem[tx_o_rec*NF + F_SF] ||
                        tx_blk_kind !== txe_mem[tx_o_rec*NF + F_KIND] ||
                        tx_blk_slot !== txe_mem[tx_o_rec*NF + F_SLOT] ||
                        tx_blk_mcsf !== txe_mem[tx_o_rec*NF + F_MCS]) begin
                        errors = errors + 1;
                        $display("tb_ap12: TX Block %0d: Laenge %0d oder Kopfzeile passt nicht zum Sollwert",
                                 tx_o_rec, tx_o_cnt);
                    end
                    if (tx_blk_mcs[0]) tx_odd_blk = tx_odd_blk + 1;
                    else if (tx_tail_fix == 8) tx_even_fix = tx_even_fix + 1;
                    tx_tail_fix = 0;
                    tx_o_cnt    = 0;
                    tx_o_rec    = tx_o_rec + 1;
                    if (tx_o_rec == txf_nrec) begin
                        tx_done_r <= 1'b1;
                        tx_closed <= 1'b1;
                    end
                end
            end
        end
    end

    // ---------------------------------------------------------------- Empfangsseite
    always @(posedge clk) begin
        rx_done_r <= 1'b0;
        if (!rst && !rx_closed) begin
            if (rx_take) begin
                if (rxf_k == 12'd0) begin
                    rx_blk_len <= rxf_len;
                    rx_blk_mcs <= rxf_mcs;
                end
                if ({20'd0, rxf_k} + 32'd8 >= rxf_len)
                    rx_tail[rxf_len - 1 - {20'd0, rxf_k}] <= rxf_data;
            end
            if (rx_rd_valid) begin
                if (rx_rd_dup) begin
                    rx_dup = rx_dup + 1;
                    if (rx_dup < 8)
                        $display("tb_ap12: RX Adresse %0d zweimal gelesen (Block %0d, i=%0d)",
                                 rx_rd_addr, rx_o_rec, rx_rd_i);
                end
                if ({20'd0, rx_rd_i} + 32'd8 >= rx_blk_len) begin
                    if (rx_rd_addr === rx_rd_i) rx_tail_fix = rx_tail_fix + 1;
                    if (rx_blk_mcs[0]) begin
                        rx_odd_addr = rx_odd_addr + 1;
                        if (rx_rd_addr !== rx_rd_i) begin
                            errors = errors + 1;
                            $display("tb_ap12: RX MCS %0d: tab[%0d]=%0d, letztes Byte bleibt nicht",
                                     rx_blk_mcs, rx_rd_i, rx_rd_addr);
                        end
                    end
                end
            end
            if (rx_out_valid) begin
                $fwrite(fo_rxo, "%0d %0d\n", rx_out_idx, rx_out_soft);
                if (rx_out_idx !== rx_o_cnt[11:0]) errors = errors + 1;
                if (rx_blk_mcs[0] && {20'd0, rx_out_idx} + 32'd8 >= rx_blk_len) begin
                    rx_odd_data = rx_odd_data + 1;
                    if (rx_out_soft !== rx_tail[rx_blk_len - 1 - {20'd0, rx_out_idx}]) begin
                        errors = errors + 1;
                        $display("tb_ap12: RX MCS %0d Softbit %0d: Ausgang != Eingang im letzten Byte",
                                 rx_blk_mcs, rx_out_idx);
                    end
                end
                rx_o_cnt = rx_o_cnt + 1;
                rx_n_out = rx_n_out + 1;
                if (rx_out_last) begin
                    $fwrite(fo_len, "R %0d %0d\n", rx_blk_mcs, rx_o_cnt);
                    if (rx_o_rec * NF >= n_rxe ||
                        rx_o_cnt != rxe_mem[rx_o_rec*NF + F_LEN] ||
                        rx_o_cnt != rx_blk_len) begin
                        errors = errors + 1;
                        $display("tb_ap12: RX Block %0d: Laenge %0d passt nicht zum Sollwert",
                                 rx_o_rec, rx_o_cnt);
                    end
                    if (rx_blk_mcs[0]) rx_odd_blk = rx_odd_blk + 1;
                    else if (rx_tail_fix == 8) rx_even_fix = rx_even_fix + 1;
                    rx_tail_fix = 0;
                    rx_o_cnt    = 0;
                    rx_o_rec    = rx_o_rec + 1;
                    if (rx_o_rec == rxf_nrec) begin
                        rx_done_r <= 1'b1;
                        rx_closed <= 1'b1;
                    end
                end
            end
        end
    end

    // ---------------------------------------------------------------- Abschluss
    always @(posedge clk) begin
        if (txc_finished && rxc_finished) begin
            $fclose(fo_len);
            $fclose(fo_txo);
            $fclose(fo_rxo);
            fo_rpt = $fopen(tb_rpt_file, "w");
            if (fo_rpt == 0) $fatal(1, "tb_ap12: +tb_rpt nicht schreibbar");
            // gap swap strobe | tx: bloecke bits ungerade_bloecke adr_pruef daten_pruef gerade_fix
            //                 | rx: bloecke softbits ungerade_bloecke adr_pruef daten_pruef gerade_fix
            //                 | doppelt_tx doppelt_rx fehler takte
            $fwrite(fo_rpt, "%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d\n",
                    gap_mode, swap, (gap_mode == 2) ? stb_mode : 32'd0,
                    tx_o_rec, tx_n_out, tx_odd_blk, tx_odd_addr, tx_odd_data, tx_even_fix,
                    rx_o_rec, rx_n_out, rx_odd_blk, rx_odd_addr, rx_odd_data, rx_even_fix,
                    tx_coll, rx_dup, errors, cycles);
            $fclose(fo_rpt);
            if (errors != 0 || tx_coll != 0 || rx_dup != 0 ||
                !txf_done || !rxf_done ||
                tx_n_out != txf_nwords || rx_n_out != rxf_nwords ||
                txc_n != tx_n_out || rxc_n != rx_n_out ||
                txc_err != 32'd0 || rxc_err != 32'd0 ||
                tx_o_rec * NF != n_txe || rx_o_rec * NF != n_rxe ||
                tx_odd_addr != 8 * tx_odd_blk || tx_odd_data != 8 * tx_odd_blk ||
                rx_odd_addr != 8 * rx_odd_blk || rx_odd_data != 8 * rx_odd_blk) begin
                $display("HNAP_TB_RESULT tb_ap12 FAIL fehler=%0d doppelt_tx=%0d doppelt_rx=%0d tx=%0d/%0d rx=%0d/%0d",
                         errors, tx_coll, rx_dup, tx_n_out, txf_nwords, rx_n_out, rxf_nwords);
                $fatal(1, "tb_ap12: Protokollfehler");
            end
            $display("HNAP_TB_RESULT tb_ap12 PASS gap=%0d swap=%0d tx_bloecke=%0d tx_bits=%0d rx_bloecke=%0d rx_softbits=%0d",
                     gap_mode, swap, tx_o_rec, tx_n_out, rx_o_rec, rx_n_out);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, txf_data[3:1], txf_rec, rxf_rec, rxf_fields, txf_fields, 1'b0};
endmodule

`default_nettype wire
