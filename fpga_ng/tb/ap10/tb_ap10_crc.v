// tb_ap10_crc.v - Testbench hnap_crc_liquid (mit vorgeschaltetem hnap_scrambler) fuer AP-10
//
// Stimulus: Byte-Vektor (tools/vec2hex.py -f h8) ueber hnap_tb_vecrd. Je Datensatz wird
// die Nachricht in den CRC gegeben und am Datensatzende crc8 bzw. crc16 des DUT an je
// einen hnap_tb_cmp uebergeben. Sollwerte: die vom C-Code abgelegten CRC-Bytes
// (ap10_prep.py crcexp, reine Auswahl), Dokument-Pruefwerte (golden/) oder Werte der
// liquid-Bibliothek (ap10_cref.c). Die Testbench rechnet selbst keinen CRC.
//
// Plusargs:
//   +vec_hex= +vec_idx=        Stimulus
//   +c8_exp= +c16_exp=         Sollwerte ([+c8_rpt= +c16_rpt=] Berichte)
//   +tail=1|0   1: die letzten 1 (CRC8) bzw. 2 (CRC16) Bytes des Datensatzes sind der
//                  abgelegte CRC und werden NICHT eingespeist (Vektordateien);
//               0: der ganze Datensatz ist Nachricht
//   +sel=0..3   0: CRC-Art nach kind (dlslot/ulslot -> CRC16, sonst CRC8);
//               1: alle CRC8; 2: alle CRC16; 3: beide je Datensatz (nur mit +tail=0)
//   +descr=1    Datensaetze kind=dlctrl/syncinfo vor dem CRC descrambeln (s1-Dateien);
//               sonst laeuft der Scrambler im Durchreichbetrieb (en = 0)
//   +burst=1    ein Byte je Takt statt je smp_stb
//   +hnap_strobe_mode=0|1      Strobe-Raster (ohne +burst)
//   +out=       Ausgabedatei, je Datensatz "<8|g> <crc hex>" (Strobe-Vertrag: cmp der Laeufe)
//   +tb_rpt=    Messwerte "<modus> <datensaetze> <bytes gesamt> <bytes im CRC> <n8> <n16> <takte>"
// init-Varianten: gerade Datensaetze bekommen init im Takt ihres ersten Bytes, ungerade
// nur das init nach dem Abgriff des vorherigen Ergebnisses (bei +burst faellt beides in
// denselben Takt). Das Ergebnis wird genau einen Takt nach dem letzten Byte abgegriffen.
// Parameter NWORDS, NREC, N8, N16 kommen per -P aus den .meta-Dateien.
`timescale 1ns/1ps
`default_nettype none

module tb_ap10_crc;
    parameter NWORDS = 0;
    parameter NREC   = 0;
    parameter N8     = 0;
    parameter N16    = 0;
    parameter NF     = 10;

    localparam KIND_DLSLOT   = 32'd0;
    localparam KIND_DLCTRL   = 32'd1;
    localparam KIND_SYNCINFO = 32'd2;
    localparam KIND_ULSLOT   = 32'd3;

    reg clk;
    reg rst;
    reg [3:0] rst_cnt;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    integer tail_r;
    integer sel_r;
    integer descr_r;
    integer burst_r;
    reg [8*1024-1:0] out_file;
    reg [8*1024-1:0] rpt_file;
    integer fo;
    integer fr;

    wire             smp_stb;
    wire [31:0]      smp_cnt;
    wire [31:0]      stb_mode;
    wire             rd_next = (burst_r != 0) ? !rst : smp_stb;
    wire             rd_valid;
    wire [7:0]       rd_data;
    wire             rd_sor;
    wire             rd_eor;
    wire [31:0]      rd_rec;
    wire [NF*32-1:0] rd_fields;
    wire             rd_done;
    wire [31:0]      rd_nwords;
    wire [31:0]      rd_nrec;

    hnap_tb_strobe u_stb (
        .clk(clk), .rst(rst), .run(1'b1),
        .smp_stb(smp_stb), .smp_cnt(smp_cnt), .mode_o(stb_mode)
    );

    hnap_tb_vecrd #(
        .NAME("vec"), .WIDTH(8), .DEPTH(16384), .NF(NF), .REC_DEPTH(512),
        .NWORDS(NWORDS), .NREC(NREC)
    ) u_rd (
        .clk(clk), .rst(rst), .next(rd_next),
        .valid(rd_valid), .data(rd_data), .sor(rd_sor), .eor(rd_eor),
        .rec(rd_rec), .fields(rd_fields), .done(rd_done),
        .n_words_o(rd_nwords), .n_rec_o(rd_nrec)
    );

    // ---------------- Stufe 0: Leserausgang, Auswahl der Nachrichtenbytes
    wire [31:0] rd_len  = rd_fields[63:32];
    wire [31:0] rd_kind = rd_fields[159:128];
    wire        k_is16  = (rd_kind == KIND_DLSLOT) || (rd_kind == KIND_ULSLOT);
    wire        k_scr   = (rd_kind == KIND_DLCTRL) || (rd_kind == KIND_SYNCINFO);
    wire        want16  = (sel_r == 0) ? k_is16 : (sel_r == 2 || sel_r == 3);
    wire        want8   = (sel_r == 0) ? !k_is16 : (sel_r == 1 || sel_r == 3);
    wire [31:0] crclen  = (tail_r == 0) ? 32'd0 : (want16 ? 32'd2 : 32'd1);

    reg  [31:0] pos_r;                                  // Position im Datensatz
    wire [31:0] pos_cur = rd_sor ? 32'd0 : pos_r;
    wire        feed0   = rd_valid && (pos_cur + crclen < rd_len);
    wire        sor0    = rd_valid && rd_sor;
    wire        eor0    = rd_valid && rd_eor;

    reg         eor1;
    reg         eor2;
    reg         sor1;
    reg         feed1;
    reg         odd1;
    reg         want8_1;
    reg         want16_1;
    reg         want8_2;
    reg         want16_2;

    // ---------------- DUT
    wire        scr_valid;
    wire [7:0]  scr_byte;
    wire [7:0]  crc8;
    wire [15:0] crc16;

    hnap_scrambler u_scr (
        .clk(clk), .rst(rst),
        .init((sor0 && !rd_rec[0]) || eor1),
        .en((descr_r != 0) && k_scr),
        .in_valid(feed0), .in_byte(rd_data),
        .out_valid(scr_valid), .out_byte(scr_byte)
    );

    hnap_crc_liquid u_crc (
        .clk(clk), .rst(rst),
        .init((sor1 && !odd1) || eor2),
        .byte_valid(scr_valid), .byte_data(scr_byte),
        .crc8(crc8), .crc16(crc16)
    );

    // ---------------- Vergleich
    reg  done_r;
    wire c8_fin;
    wire c16_fin;
    wire [31:0] c8_n;
    wire [31:0] c8_err;
    wire [31:0] c16_n;
    wire [31:0] c16_err;

    hnap_tb_cmp #(.NAME("c8"), .WIDTH(8), .DEPTH(1024), .NEXP(N8)) u_c8 (
        .clk(clk), .rst(rst), .valid(eor2 && want8_2), .data(crc8), .done(done_r),
        .finished(c8_fin), .n_cmp(c8_n), .n_err(c8_err)
    );
    hnap_tb_cmp #(.NAME("c16"), .WIDTH(16), .DEPTH(1024), .NEXP(N16)) u_c16 (
        .clk(clk), .rst(rst), .valid(eor2 && want16_2), .data(crc16), .done(done_r),
        .finished(c16_fin), .n_cmp(c16_n), .n_err(c16_err)
    );

    integer n_rec_out;
    integer n_fed;
    integer n_cyc;
    integer flush;
    reg     closing;

    initial begin
        if (NWORDS <= 0 || NREC <= 0)
            $fatal(1, "tb_ap10_crc: NWORDS/NREC muessen per -P gesetzt sein");
        if (!$value$plusargs("tail=%d", tail_r))   tail_r  = 1;
        if (!$value$plusargs("sel=%d", sel_r))     sel_r   = 0;
        if (!$value$plusargs("descr=%d", descr_r)) descr_r = 0;
        if (!$value$plusargs("burst=%d", burst_r)) burst_r = 0;
        if (sel_r < 0 || sel_r > 3 || (sel_r == 3 && tail_r != 0))
            $fatal(1, "tb_ap10_crc: +sel=3 nur mit +tail=0");
        if (!$value$plusargs("out=%s", out_file))
            $fatal(1, "tb_ap10_crc: +out= fehlt");
        if (!$value$plusargs("tb_rpt=%s", rpt_file))
            $fatal(1, "tb_ap10_crc: +tb_rpt= fehlt");
        fo = $fopen(out_file, "w");
        if (fo == 0)
            $fatal(1, "tb_ap10_crc: Ausgabedatei nicht schreibbar");
        n_rec_out = 0;
        n_fed     = 0;
        n_cyc     = 0;
        flush     = 0;
        closing   = 1'b0;
        done_r    = 1'b0;
        rst       = 1'b1;
        rst_cnt   = 4'd0;
    end

    always @(posedge clk) begin
        if (rst_cnt == 4'd8)
            rst <= 1'b0;
        else
            rst_cnt <= rst_cnt + 4'd1;
    end

    // Watchdog
    initial begin
        #(64'd10 * (NWORDS + 64) * 800);
        $display("HNAP_TB_RESULT tb_ap10_crc FAIL Watchdog");
        $fatal(1, "tb_ap10_crc: Watchdog");
    end

    always @(posedge clk) begin
        if (rst) begin
            pos_r    <= 32'd0;
            eor1     <= 1'b0;
            eor2     <= 1'b0;
            sor1     <= 1'b0;
            feed1    <= 1'b0;
            odd1     <= 1'b0;
            want8_1  <= 1'b0;
            want16_1 <= 1'b0;
            want8_2  <= 1'b0;
            want16_2 <= 1'b0;
        end else begin
            if (rd_valid)
                pos_r <= pos_cur + 32'd1;
            eor1  <= eor0;
            eor2  <= eor1;
            sor1  <= sor0;
            feed1 <= feed0;
            if (rd_valid) begin
                odd1     <= rd_rec[0];
                want8_1  <= want8;
                want16_1 <= want16;
            end
            want8_2  <= want8_1;
            want16_2 <= want16_1;
        end
    end

    // Kontrollen und Mitschrift
    always @(posedge clk) begin
        if (!rst) begin
            n_cyc = n_cyc + 1;
            if (scr_valid !== feed1) begin
                $display("HNAP_TB_RESULT tb_ap10_crc FAIL Scrambler-valid nicht durchgereicht");
                $fatal(1, "tb_ap10_crc: out_valid");
            end
            if (sor0 && !feed0) begin
                $display("HNAP_TB_RESULT tb_ap10_crc FAIL Datensatz %0d kuerzer als sein CRC", rd_rec);
                $fatal(1, "tb_ap10_crc: Datensatzlaenge");
            end
            if (scr_valid)
                n_fed = n_fed + 1;
            if (eor2) begin
                if (want8_2)
                    $fwrite(fo, "8 %02x\n", crc8);
                if (want16_2)
                    $fwrite(fo, "g %04x\n", crc16);
                n_rec_out = n_rec_out + 1;
            end
        end
    end

    // Abschluss
    always @(posedge clk) begin
        done_r <= 1'b0;
        if (!rst && rd_done && !closing) begin
            flush = flush + 1;
            if (flush == 8) begin
                done_r  <= 1'b1;
                closing <= 1'b1;
            end
        end
        if (c8_fin && c16_fin) begin
            $fclose(fo);
            fr = $fopen(rpt_file, "w");
            if (fr == 0)
                $fatal(1, "tb_ap10_crc: +tb_rpt nicht schreibbar");
            $fwrite(fr, "%0d %0d %0d %0d %0d %0d %0d\n",
                    (burst_r != 0) ? 2 : stb_mode, n_rec_out, rd_nwords, n_fed, c8_n, c16_n, n_cyc);
            $fclose(fr);
            if (n_rec_out != NREC || rd_nwords != NWORDS || rd_nrec != NREC ||
                c8_n != N8 || c16_n != N16 || c8_err != 32'd0 || c16_err != 32'd0) begin
                $display("HNAP_TB_RESULT tb_ap10_crc FAIL Zaehler: datensaetze=%0d n8=%0d n16=%0d",
                         n_rec_out, c8_n, c16_n);
                $fatal(1, "tb_ap10_crc: Zaehler");
            end
            $display("HNAP_TB_RESULT tb_ap10_crc PASS modus=%0d datensaetze=%0d bytes=%0d im_crc=%0d crc8=%0d crc16=%0d",
                     (burst_r != 0) ? 2 : stb_mode, n_rec_out, rd_nwords, n_fed, c8_n, c16_n);
            $finish;
        end
    end

    wire unused_ok = &{1'b0, smp_cnt, rd_fields[31:0], rd_fields[127:64], rd_fields[NF*32-1:160]};
endmodule

`default_nettype wire
