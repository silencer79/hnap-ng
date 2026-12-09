// hnap_fec_job.v - FEC-Job: Softbits aus dem Fenster FEC_IN -> Viterbi -> Bytes ins Fenster FEC_OUT
// (AP-32, ARCH §6.7, §6.8 N7, §8.1 FEC_IN/FEC_OUT, §8.2 FEC_JOB; docs/abweichungen/ap32.md §4)
//
// Das Modul enthaelt KEINEN Dekoder und KEIN Interleaver-ROM. Es ist der zweite Auftraggeber
// derselben hnap_viterbi27-Instanz und desselben ROM-Ports b von hnap_ilv_rom, die das
// Empfangs-Backend benutzt (ARCH §6.8 N7). hnap_rx_backend (AP-23) fuehrt dafuer die Ports x_* nach
// aussen (Namen und Bedeutung der Modulports von hnap_viterbi27 und hnap_ilv_rom) und schaltet
// Dekoder und ROM-Port b ab x_job_valid & x_job_ready bis zum Byte mit x_out_last auf dieses Modul.
// Vertrag der Ports x_* (Sicht dieses Moduls):
//   x_job_valid/x_job_ready  Auftrag (VR) mit x_job_nsteps (= 8n + 6) und x_job_punct (r = 3/4);
//                            die Felder stehen von x_job_valid bis x_job_ready
//   x_sb_re, x_sb_idx        Softbit-Anforderung des Dekoders, Codebit-Index i (aufsteigend)
//   x_rom_en/x_rom_mcs/x_rom_i -> x_rom_tab   ROM-Port b, Latenz 1 (nur bei deintlv benutzt)
//   x_sb_valid, x_sb_data    Antwort genau 2 Takte nach x_sb_re, in derselben Reihenfolge:
//                            FEC_IN[tab[mcs][i]] (deintlv) bzw. FEC_IN[i]
//   x_out_valid/x_out_data/x_out_last  dekodierte Bytes aufsteigend; x_out_ready ist im Lauf 1
//
// Register FEC_JOB (Eingang fec_job[5:0] = FEC_JOB[5:0], Puls fec_start = Bit 16 mit WSTRB[2]):
//   [2:0] mcs     Datenkanal MCS 0..6: 62/93/125/187/188/282/251 Bytes, r = 3/4 bei MCS 1, 3, 5
//   [3] ctrl_kind Steuerkanal (r = 1/2, nie Interleaver): mcs = 0 -> 3 Bytes (Sync-Info, ULCTRL,
//                 Association Request), mcs = 1 -> 6 Bytes (DLCTRL)
//   [4] descramble Bytes vor Ablage und CRC entscrambeln (hnap_scrambler, Maske B4 6A 8B C5)
//   [5] deintlv   Softbits in Kanalreihenfolge (Eingang des Deinterleavers, z. B. r2_llr): der
//                 Dekoder liest Codebit i an FEC_IN[tab[mcs][i]]; 0: FEC_IN[i] (z. B. r3_fecin_soft).
//                 Bei ctrl_kind = 1 ohne Wirkung.
// Ablauf: fec_start wirkt nur im Ruhezustand (busy = 0; sonst ohne Wirkung). Unzulaessig sind
// ctrl_kind = 0 mit mcs = 7 und ctrl_kind = 1 mit mcs >= 2: dann fec_done = 1 und fec_crc_ok = 0
// sofort, kein Auftrag, FEC_OUT unveraendert. Sonst: fec_done = 0, Auftrag an den Dekoder, Byte k
// (nach dem Descrambler) nach FEC_OUT[k], nach dem letzten Byte fec_done = 1 (Pegel, bis zum
// naechsten wirksamen fec_start) und fec_crc_ok:
//   Datenkanal  CRC16 ueber die ersten n - 2 Bytes == {Byte n-2, Byte n-1}  (Big-Endian)
//   Steuerkanal CRC8  ueber die ersten n - 1 Bytes == Byte n-1
// (hnap_crc_liquid, gerechnet ueber die abgelegten Bytes, d. h. nach dem Descrambler).
// FEC_IN darf waehrend eines Auftrags nicht beschrieben werden (der Dekoder liest bis zum Ende
// seiner ACS-Phase); FEC_OUT ist erst mit fec_done vollstaendig.
//
// Fensterbus (ARCH §8.1, Fensterbus-Vertrag docs/abweichungen/ap31.md §2): xb_sel = xb_req UND
// Adresse in FEC_IN/FEC_OUT (xb_addr[15:11] == 5'b00100, Dekodierung in hnap_dbg); hier
// xb_addr[10] = 0 FEC_IN, 1 FEC_OUT; xb_addr[9:0] = Wortindex im Fenster. xb_ack (ein Takt) kommt
// 2 Takte nach dem ersten Takt mit xb_sel, xb_rdata ist ausserhalb von xb_ack 0.
//   FEC_IN   1024 Worte, Softbit i in Bits [8*(i mod 4)+7 : 8*(i mod 4)] von Wort i/4;
//            lesen, byteweise schreiben (WSTRB)
//   FEC_OUT  Worte 0..127 = 512 Bytes in derselben Bytelage, nur lesen; Worte 128..1023 lesen 0;
//            Schreiben wirkungslos (xb_ack kommt trotzdem)
// Kein smp_stb (reines valid/ready-Modul, ARCH §4.2).
`timescale 1ns/1ps
`default_nettype none

module hnap_fec_job (
    input  wire        clk,
    input  wire        rst,             // synchron, aktiv 1

    // ---- Register ----------------------------------------------------------------
    input  wire [5:0]  fec_job,
    input  wire        fec_start,
    output reg         fec_done,
    output reg         fec_crc_ok,
    output wire        busy,

    // ---- Dekoder und ROM-Port b ueber hnap_rx_backend (zweiter Auftraggeber, N7) ----
    output wire        x_job_valid,
    input  wire        x_job_ready,
    output wire [11:0] x_job_nsteps,
    output wire        x_job_punct,
    input  wire        x_sb_re,
    input  wire [11:0] x_sb_idx,
    output reg         x_sb_valid,
    output wire [7:0]  x_sb_data,
    output wire        x_rom_en,
    output wire [2:0]  x_rom_mcs,
    output wire [11:0] x_rom_i,
    input  wire [11:0] x_rom_tab,
    input  wire        x_out_valid,
    input  wire [7:0]  x_out_data,
    input  wire        x_out_last,
    output wire        x_out_ready,

    // ---- Fensterbus ----------------------------------------------------------------
    input  wire        xb_sel,
    input  wire        xb_we,
    input  wire [10:0] xb_addr,
    input  wire [31:0] xb_wdata,
    input  wire [3:0]  xb_wstrb,
    output reg         xb_ack,
    output reg  [31:0] xb_rdata
);
    localparam [1:0] S_IDLE = 2'd0, S_REQ = 2'd1, S_RUN = 2'd2, S_FIN = 2'd3;

    // ------------------------------------------------------------------ Kanalgroessen
    // Nutzbytes n (D09 §8.7), Trellis-Schritte 8n + 6, Punktierung r = 3/4 bei MCS 1, 3, 5
    function [8:0] tbs;
        input [2:0] mcs;
        begin
            case (mcs)
                3'd0:    tbs = 9'd62;
                3'd1:    tbs = 9'd93;
                3'd2:    tbs = 9'd125;
                3'd3:    tbs = 9'd187;
                3'd4:    tbs = 9'd188;
                3'd5:    tbs = 9'd282;
                3'd6:    tbs = 9'd251;
                default: tbs = 9'd0;
            endcase
        end
    endfunction

    wire       c_ctrl  = fec_job[3];
    wire [2:0] c_mcs   = fec_job[2:0];
    wire       c_ok    = c_ctrl ? (c_mcs[2:1] == 2'b00) : (c_mcs != 3'd7);
    wire [8:0] c_n     = c_ctrl ? (c_mcs[0] ? 9'd6 : 9'd3) : tbs(c_mcs);

    reg  [1:0]  st_r;
    reg         ctrl_r;
    reg  [2:0]  mcs_r;
    reg         descr_r;
    reg         deint_r;
    reg  [8:0]  n_r;            // Nutzbytes des Auftrags
    reg  [8:0]  k_r;            // Index des naechsten abgelegten Bytes
    reg  [7:0]  t1_r;           // Byte n-2 (Datenkanal: CRC16[15:8])
    reg  [7:0]  t0_r;           // Byte n-1

    assign busy         = (st_r != S_IDLE);
    assign x_job_valid  = (st_r == S_REQ);
    assign x_job_nsteps = {n_r, 3'b000} + 12'd6;
    assign x_job_punct  = !ctrl_r && mcs_r[0];
    assign x_rom_en     = x_sb_re && deint_r;
    assign x_rom_mcs    = mcs_r;
    assign x_rom_i      = x_sb_idx;
    assign x_out_ready  = (st_r == S_RUN);

    // ------------------------------------------------------------------ Descrambler, CRC
    wire       ob_take = x_out_valid && x_out_ready;
    wire       ob_first;            // erstes Byte des Auftrags
    reg        ob_seen_r;           // schon ein Byte dieses Auftrags angenommen
    reg        ob_last_d;           // x_out_last, ausgerichtet auf den Descrambler-Ausgang
    wire       ds_valid;
    wire [7:0] ds_byte;

    assign ob_first = ob_take && !ob_seen_r;

    hnap_scrambler u_descr (
        .clk(clk), .rst(rst),
        .init(ob_first), .en(descr_r),
        .in_valid(ob_take), .in_byte(x_out_data),
        .out_valid(ds_valid), .out_byte(ds_byte)
    );

    wire [8:0] n_crc  = ctrl_r ? (n_r - 9'd1) : (n_r - 9'd2);   // Bytes unter dem CRC
    wire       crc_in = ds_valid && (k_r < n_crc);
    wire [7:0] crc8;
    wire [15:0] crc16;

    hnap_crc_liquid u_crc (
        .clk(clk), .rst(rst),
        .init(ds_valid && (k_r == 9'd0)), .byte_valid(crc_in), .byte_data(ds_byte),
        .crc8(crc8), .crc16(crc16)
    );

    // ------------------------------------------------------------------ FEC_OUT (512 Bytes)
    reg  [31:0] fout [0:127];
    reg  [31:0] fout_rd_r;
    wire [6:0]  fout_wa = k_r[8:2];
    wire        fout_we = ds_valid && (st_r == S_RUN);

    always @(posedge clk) begin
        if (fout_we && k_r[1:0] == 2'd0) fout[fout_wa][7:0]   <= ds_byte;
        if (fout_we && k_r[1:0] == 2'd1) fout[fout_wa][15:8]  <= ds_byte;
        if (fout_we && k_r[1:0] == 2'd2) fout[fout_wa][23:16] <= ds_byte;
        if (fout_we && k_r[1:0] == 2'd3) fout[fout_wa][31:24] <= ds_byte;
    end

    always @(posedge clk)
        fout_rd_r <= fout[xb_addr[6:0]];

    // ------------------------------------------------------------------ FEC_IN (4096 Softbits)
    // Softbit-Pfad: x_sb_idx (Takt c, ROM-Port b liest) -> Adresse tab bzw. i (c + 1, RAM liest)
    //               -> x_sb_valid/x_sb_data (c + 2)
    reg  [31:0] fin [0:1023];
    reg  [31:0] fin_a_r;            // Port A: Fensterbus
    reg  [31:0] fin_b_r;            // Port B: Dekoder
    reg  [1:0]  fin_lane_r;
    reg         s1_v_r;
    reg  [11:0] s1_idx_r;
    wire [11:0] s1_addr = deint_r ? x_rom_tab : s1_idx_r;
    wire        x_idle;             // Fensterbus im Ruhezustand
    wire        fin_we = x_idle && xb_sel && xb_we && !xb_addr[10];

    always @(posedge clk) begin
        if (fin_we && xb_wstrb[0]) fin[xb_addr[9:0]][7:0]   <= xb_wdata[7:0];
        if (fin_we && xb_wstrb[1]) fin[xb_addr[9:0]][15:8]  <= xb_wdata[15:8];
        if (fin_we && xb_wstrb[2]) fin[xb_addr[9:0]][23:16] <= xb_wdata[23:16];
        if (fin_we && xb_wstrb[3]) fin[xb_addr[9:0]][31:24] <= xb_wdata[31:24];
        fin_a_r <= fin[xb_addr[9:0]];
    end

    always @(posedge clk)
        fin_b_r <= fin[s1_addr[11:2]];

    always @(posedge clk) begin
        if (rst) begin
            s1_v_r     <= 1'b0;
            s1_idx_r   <= 12'd0;
            x_sb_valid <= 1'b0;
            fin_lane_r <= 2'd0;
        end else begin
            s1_v_r     <= x_sb_re;
            s1_idx_r   <= x_sb_idx;
            x_sb_valid <= s1_v_r;
            fin_lane_r <= s1_addr[1:0];
        end
    end

    assign x_sb_data = (fin_lane_r == 2'd0) ? fin_b_r[7:0]   :
                       (fin_lane_r == 2'd1) ? fin_b_r[15:8]  :
                       (fin_lane_r == 2'd2) ? fin_b_r[23:16] : fin_b_r[31:24];

    // ------------------------------------------------------------------ Fensterbus
    localparam [1:0] X_IDLE = 2'd0, X_RD = 2'd1, X_ACK = 2'd2;
    reg  [1:0] xst_r;
    reg        xout_r;              // Zugriff auf FEC_OUT
    reg        xhi_r;               // FEC_OUT-Wort >= 128
    reg        xwe_r;

    assign x_idle = (xst_r == X_IDLE);

    always @(posedge clk) begin
        if (rst) begin
            xst_r    <= X_IDLE;
            xout_r   <= 1'b0;
            xhi_r    <= 1'b0;
            xwe_r    <= 1'b0;
            xb_ack   <= 1'b0;
            xb_rdata <= 32'd0;
        end else begin
            xb_ack   <= 1'b0;
            xb_rdata <= 32'd0;
            case (xst_r)
                X_IDLE: begin
                    if (xb_sel) begin
                        xout_r <= xb_addr[10];
                        xhi_r  <= (xb_addr[9:7] != 3'd0);
                        xwe_r  <= xb_we;
                        xst_r  <= X_RD;
                    end
                end
                X_RD: begin
                    xb_ack   <= 1'b1;
                    xb_rdata <= xwe_r ? 32'd0 :
                                !xout_r ? fin_a_r :
                                xhi_r ? 32'd0 : fout_rd_r;
                    xst_r    <= X_ACK;
                end
                default: xst_r <= X_IDLE;       // X_ACK: xb_sel steht hier noch
            endcase
        end
    end

    // ------------------------------------------------------------------ Ablauf
    always @(posedge clk) begin
        if (rst) begin
            st_r       <= S_IDLE;
            ctrl_r     <= 1'b0;
            mcs_r      <= 3'd0;
            descr_r    <= 1'b0;
            deint_r    <= 1'b0;
            n_r        <= 9'd0;
            k_r        <= 9'd0;
            t1_r       <= 8'd0;
            t0_r       <= 8'd0;
            ob_seen_r  <= 1'b0;
            ob_last_d  <= 1'b0;
            fec_done   <= 1'b0;
            fec_crc_ok <= 1'b0;
        end else begin
            ob_last_d <= ob_take && x_out_last;
            if (ob_take)
                ob_seen_r <= 1'b1;
            if (ds_valid) begin
                k_r <= k_r + 9'd1;
                if (k_r == n_r - 9'd2) t1_r <= ds_byte;
                if (k_r == n_r - 9'd1) t0_r <= ds_byte;
            end
            case (st_r)
                S_IDLE: begin
                    if (fec_start) begin
                        fec_crc_ok <= 1'b0;
                        if (!c_ok) begin
                            fec_done <= 1'b1;
                        end else begin
                            fec_done  <= 1'b0;
                            ctrl_r    <= c_ctrl;
                            mcs_r     <= c_mcs;
                            descr_r   <= fec_job[4];
                            deint_r   <= fec_job[5] && !c_ctrl;
                            n_r       <= c_n;
                            k_r       <= 9'd0;
                            ob_seen_r <= 1'b0;
                            st_r      <= S_REQ;
                        end
                    end
                end
                S_REQ: begin
                    if (x_job_ready)
                        st_r <= S_RUN;
                end
                S_RUN: begin
                    // ob_last_d steht im Takt, in dem das letzte Byte aus dem Descrambler kommt
                    if (ob_last_d)
                        st_r <= S_FIN;
                end
                S_FIN: begin    // CRC-Ergebnis ist einen Takt nach dem letzten CRC-Byte gueltig
                    fec_crc_ok <= ctrl_r ? (crc8 == t0_r) : (crc16 == {t1_r, t0_r});
                    fec_done   <= 1'b1;
                    st_r       <= S_IDLE;
                end
                default: st_r <= S_IDLE;
            endcase
        end
    end

endmodule

`default_nettype wire
