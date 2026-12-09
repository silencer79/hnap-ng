// tb_sw_rx.v - Prüfstand für ng/rtl/ng_sw_rx.v (Steuerwort-Empfang, Systemblock, Anfrage; C1.8/C1.9, C3.9) am ECHTEN
//              ng_tbv (ng/rtl/ng_tbv.v, T3-Dekoder) und mit ng/rtl/ng_rxq_pack.v (Pakete Typ 10, 11, 12 über den
//              k-Eingang, Pakete 0xA6/0xA7 und verlorene Schlitze über den ersten); Verilator --binary --timing
//
// C3 (Arbeitspaket C3.9, ng/fpga/c3_naht.md §5.1, §6, §8.1): der x-Anschluss des Viterbi, die Weiche aus ng_rx_chain.v
//   und das hnap_rx_backend mit seinen Kanälen und FEC-Jobs sind aus diesem Prüfstand entfallen (Stufe 1 „T3“: ng_sw_rx
//   benutzt hnap_viterbi27 nicht mehr); an ihre Stelle tritt ng_tbv, unmittelbar verbunden wie in ng_rx_chain (u_ntv).
//
// Aufbau
//   Fall-Treiber (an Stelle von ng_rx_ctl und ng_rx_slot): je Fall sr_mess mit sr_form, sr_timing und den Messwerten der
//   Referenz, dann sw_start, die Softwerte (sw_w_en/sw_w_addr/sw_w_data, einer je Takt, im Modus 1 mit Lücken) und sw_ende
//   im Takt nach dem letzten; wartet, bis busy von ng_sw_rx fällt. Fallarten: 0 normal, 1 verloren (sr_fehl ≠ 0, keine
//   Softwerte), 2 Wachhund (keine Softwerte, sw_ende fehlt), 3 sw_en = 0 (das Modul muss still bleiben).
//   ng_tbv: Auftrag über ein Tor (Modus 1: tv_job_ready kommt erst 0 … 255 Takte nach tv_job_valid – Rückstau am
//   Auftrag; Modus 0: Tor offen), alle übrigen Leitungen unmittelbar.
//   Paketbau ng_rxq_pack: zweiter Eingang k_* am Prüfling; erster Eingang (start/v_start, Kopf h_*, Bytes in_*) treibt
//   der Paket-Treiber mit den Sätzen aus +pack= (Modus 0 nach den Fällen, Modus 1 gleichzeitig mit zufälligen Pausen –
//   Rückstau am k-Eingang); wr_ready im Modus 1 zufällig.
// Dateien (run_sw_rx.py schreibt sie): Worte zu 64 bit, eine Hexzahl je Zeile.
//   +faelle=  je Fall RW = 768 Worte: 0 Art, 1 ng_ue_id, 2 sr_fehl, 3 frame, 4 sf, 5 maske, 6 mess_dtheta, 7 mess_tau8,
//             8 mess_e_hi, 9 mess_pg, 10 mess_pu, 11 Zahl der Softwerte nw, 12 Fallnummer, 13 Takte davor, 14 Takte
//             zwischen sr_mess und sw_start, 15 {sr_timing[31:16], 1'b0, sr_nutzer[14:9], sr_nref[8], 6'd0,
//             sr_form[1:0]} (C4: sr_nref, sr_nutzer), Wort 1 trägt in [24:20] C4: ng_ue_grp = {g_gilt, gruppe},
//             16 … 16 + nw − 1: {sw_w_addr[12:0], sw_w_data[5:0]}
//   +pack=    je Satz PW = 480 Worte: 0 Art (0 start mit Bytes, 1 v_start), 1 h_c, 2 type, 3 userid, 4 stufe, 5 frame,
//             6 sf, 7 slot, 8 rv, 9 parity, 10 cfo, 11 tau8, 12 rssi_e_hi, 13 pg, 14 pu, 15 w5, 16 Bytezahl, 17 its,
//             18 merker, 19 Takte davor, 20 … 31 0, 32 …: Bytes
//   +nf= +np= +modus=0|1 +seed=N +aus=Mitschrift +sum=Summenzeile +maxtakte=N
// Mitschrift (+aus=), je Zeile:
//   J f k t_annahme t_anforderung K        Auftrag k des Falls f von ng_tbv angenommen (tv_job_k)
//   RS f k n hex(L Byte)                   Ringsumme S[r] (s8) der Plätze 0 … L − 1, n = Schreibzugriffe seit dem vorigen
//   ZM f k n hex(L Byte)                   Softbit-Wort {z, m} der Plätze 0 … L − 1 (Speicherinhalt), n wie oben
//   E f k takt                             tv_out_last
//   SQ f k hex                             Anforderungen in ihrer Folge, je Byte {Strom[1:0], k[5:0]}
//   SB f k hex                             Antworten in ihrer Folge, je Byte {3'd0, z, m[3:0]}
//   VB f k hex                             Ausgabepulse von ng_tbv, je Byte {1'b0, tv_out_idx[5:0], tv_out_bit}
//   FERTIG f takt sf satz(31 Stellen) | DLC f takt wert | PKT takt n w0 … | STILL f ereignisse | PROT text | WD f
//   T f t_mess t_wert0 t_ende t_fertig t_stb t_kreq t_kpkt t_evra     (0 = nicht vorgekommen)
//   CNT f treffer leer auftraege sb_ok sb_bad ra_ok ra_bad ev_ra
//   SATZ f sf satz(31 Stellen)             sw_sf und sw_satz am Ende des Falls (Form 2, 3 lassen sie unberührt)
//   EVS f n t                              C4: ev_sond-Pulse des Falls und Takt des letzten (Paket Typ 9)
// Summenzeile: NG_TB_SIM PASS|FAIL faelle=… pakete=… prot=… wd=… takte=…  (Werte vergleicht run_sw_rx.py)
`timescale 1ns/1ps
`default_nettype none

module tb_sw_rx;
    parameter         PERM_FILE = "sw_perm3.hex";
    parameter integer MAXF      = 256;
    parameter integer RW        = 768;
    parameter integer MAXP      = 16;
    parameter integer PW        = 480;
    parameter integer WACHE_W   = 15;
    parameter integer WD_TAKTE  = 200000;

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0]   fall [0:MAXF*RW-1];
    reg [63:0]   pack [0:MAXP*PW-1];
    reg [1023:0] f_faelle, f_pack, f_aus, f_sum;
    integer      nf, np, modus, seed, fd;
    integer      cyc;
    integer      prot, wd_n, npkt;
    integer      fnow;
    reg          faelle_fertig;

    function [31:0] xs;                     // Xorshift32
        input [31:0] x;
        reg   [31:0] y;
        begin
            y  = x ^ (x << 13);
            y  = y ^ (y >> 17);
            xs = y ^ (y << 5);
        end
    endfunction

    // ================================================================== Prüfling ng_sw_rx
    reg          sw_en_r;
    reg  [17:0]  ue_id_r;
    reg          sr_mess_r;
    reg  [2:0]   sr_fehl_r, sr_sf_r, sr_maske_r;
    reg  [1:0]   sr_form_r;
    reg  [4:0]   grp_r;                     // C4: ng_ue_grp
    reg          nref_r;                    // C4: sr_nref
    reg  [5:0]   snu_r;                     // C4: sr_nutzer
    reg  [15:0]  sr_frame_r, sr_tim_r;
    reg  [31:0]  m_dth_r;
    reg  [8:0]   m_tau_r;
    reg  [15:0]  m_e_r;
    reg  [39:0]  m_pg_r, m_pu_r;
    reg          sw_start_r;
    reg  [2:0]   sw_maske_r;
    reg          sw_w_en_r;
    reg  [12:0]  sw_w_addr_r;
    reg  [5:0]   sw_w_data_r;
    reg          sw_ende_r;

    wire         sw_fertig, k_req, k_start, k_done, k_ok, k_valid, k_ready, k_last, ue_dlctrl_stb, cnt_treffer, cnt_leer;
    wire         cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad, ev_ra;
    wire         ev_sond;                   // C4
    wire         sw_busy;
    wire [123:0] sw_satz;
    wire [2:0]   sw_sf, k_sf;
    wire [3:0]   k_type;
    wire [15:0]  k_frame, k_rssi;
    wire [31:0]  k_cfo, k_w5, ue_dlctrl;
    wire [8:0]   k_tau8;
    wire [39:0]  k_pg, k_pu;
    wire [5:0]   k_len, k_its;
    wire [7:0]   k_data;

    // ng_tbv: Auftrag über das Tor tor_r, sonst unmittelbar
    reg          tor_r;
    reg  [7:0]   torz_r;
    wire         tv_job_valid, tv_job_ready, dv_job_ready, tv_sb_re, tv_sb_valid, tv_out_valid, tv_out_bit, tv_out_last;
    wire         tv_busy;
    wire [6:0]   tv_job_k;
    wire [1:0]   tv_sb_strom;
    wire [5:0]   tv_sb_k, tv_out_idx;
    wire [4:0]   tv_sb_data;
    wire         dv_job_valid = tv_job_valid && tor_r;
    assign       tv_job_ready = dv_job_ready && tor_r;

    // harq_en fest 0 (Sätze wie C1; die HARQ-Felder prüft Teil ctl, ctl_teil.py C5)
    ng_sw_rx #(.PERM_FILE(PERM_FILE), .WACHE_W(WACHE_W)) u_sw (
        .clk(clk), .rst(rst), .sw_en(sw_en_r), .harq_en(1'b0), .ng_ue_id(ue_id_r),
        .sr_mess(sr_mess_r), .sr_fehl(sr_fehl_r), .sr_form(sr_form_r), .sr_frame(sr_frame_r), .sr_sf(sr_sf_r),
        .sr_maske(sr_maske_r), .sr_timing(sr_tim_r),
        .sr_nref(nref_r), .sr_nutzer(snu_r), .ng_ue_grp(grp_r),                         // C4
        .mess_dtheta(m_dth_r), .mess_tau8(m_tau_r), .mess_e_hi(m_e_r), .mess_pg(m_pg_r), .mess_pu(m_pu_r),
        .sw_start(sw_start_r), .sw_maske(sw_maske_r), .sw_w_en(sw_w_en_r), .sw_w_addr(sw_w_addr_r),
        .sw_w_data(sw_w_data_r), .sw_ende(sw_ende_r),
        .tv_job_valid(tv_job_valid), .tv_job_ready(tv_job_ready), .tv_job_k(tv_job_k),
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k), .tv_sb_valid(tv_sb_valid),
        .tv_sb_data(tv_sb_data),
        .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit), .tv_out_last(tv_out_last),
        .sw_fertig(sw_fertig), .sw_satz(sw_satz), .sw_sf(sw_sf),
        .k_req(k_req), .k_start(k_start), .k_done(k_done), .k_type(k_type), .k_frame(k_frame), .k_sf(k_sf),
        .k_cfo(k_cfo), .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu), .k_w5(k_w5), .k_len(k_len),
        .k_ok(k_ok), .k_its(k_its), .k_valid(k_valid), .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
        .ue_dlctrl(ue_dlctrl), .ue_dlctrl_stb(ue_dlctrl_stb), .cnt_treffer(cnt_treffer), .cnt_leer(cnt_leer),
        .cnt_sb_ok(cnt_sb_ok), .cnt_sb_bad(cnt_sb_bad), .cnt_ra_ok(cnt_ra_ok), .cnt_ra_bad(cnt_ra_bad), .ev_ra(ev_ra),
        .ev_sond(ev_sond),                                                               // C4
        .busy(sw_busy)
    );

    // ================================================================== echter T3-Dekoder (wie u_ntv in ng_rx_chain)
    ng_tbv u_tbv (
        .clk(clk), .rst(rst),
        .tv_job_valid(dv_job_valid), .tv_job_ready(dv_job_ready), .tv_job_k(tv_job_k),
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k), .tv_sb_valid(tv_sb_valid),
        .tv_sb_data(tv_sb_data),
        .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit), .tv_out_last(tv_out_last),
        .tv_busy(tv_busy)
    );

    // ================================================================== Paketbau ng_rxq_pack
    reg          p_st_r, p_vst_r;           // Treiber möchte start bzw. v_start
    reg          h_c_r;
    reg  [3:0]   h_type_r, h_user_r, h_stufe_r;
    reg  [15:0]  h_frame_r, h_rssi_r;
    reg  [2:0]   h_sf_r;
    reg  [1:0]   h_slot_r, h_rv_r;
    reg          h_par_r;
    reg  [31:0]  h_cfo_r, h_w5_r;
    reg  [8:0]   h_tau_r;
    reg  [39:0]  h_pg_r, h_pu_r;
    reg          in_valid_r, in_last_r, in_merker_r;
    reg  [7:0]   in_data_r;
    reg  [4:0]   in_its_r;
    reg          wr_rdy_r;
    wire         pk_idle, in_ready, pk_done, cnt_ok, cnt_bad, err_len, wr_valid, wr_last;
    wire [31:0]  wr_data;
    wire         start_w  = p_st_r && pk_idle;
    wire         vstart_w = p_vst_r && pk_idle;
    assign k_done = pk_done;

    ng_rxq_pack u_pk (
        .clk(clk), .rst(rst),
        .start(start_w), .abbruch(1'b0), .idle(pk_idle), .h_type(h_type_r), .h_userid(h_user_r), .h_stufe(h_stufe_r),
        .h_frame(h_frame_r), .h_sf(h_sf_r), .h_slot(h_slot_r), .h_rv(h_rv_r), .h_parity(h_par_r), .h_cfo(h_cfo_r),
        .h_tau8(h_tau_r), .h_rssi_e_hi(h_rssi_r), .h_pg(h_pg_r), .h_pu(h_pu_r), .h_c(h_c_r), .h_w5(h_w5_r),
        .v_start(vstart_w),
        .k_req(k_req), .k_start(k_start), .k_type(k_type), .k_frame(k_frame), .k_sf(k_sf), .k_slot(2'd0), // C2: k_slot 0
        .k_cfo(k_cfo),
        .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu), .k_w5(k_w5), .k_len(k_len), .k_ok(k_ok),
        .k_its(k_its), .k_valid(k_valid), .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
        .in_valid(in_valid_r), .in_ready(in_ready), .in_data(in_data_r), .in_last(in_last_r), .in_its(in_its_r),
        .in_merker(in_merker_r),
        .done(pk_done), .cnt_ok(cnt_ok), .cnt_bad(cnt_bad), .err_len(err_len),
        .wr_valid(wr_valid), .wr_ready(wr_rdy_r), .wr_data(wr_data), .wr_last(wr_last)
    );

    // ================================================================== Zufall (Modus 1): wr_ready, Tor am Auftrag
    reg [31:0] rs_r;
    always @(posedge clk) begin
        if (rst) begin
            rs_r     <= 32'h1234_5678 ^ seed;
            wr_rdy_r <= 1'b1;
            tor_r    <= 1'b1;
            torz_r   <= 8'd0;
        end else begin
            rs_r     <= xs(rs_r);
            wr_rdy_r <= (modus != 1) || (rs_r[10:8] != 3'd0);
            // Tor: im Modus 1 geschlossen, solange kein Auftrag ansteht; 0 … 255 Takte nach tv_job_valid offen
            if (modus != 1) begin
                tor_r <= 1'b1;
            end else if (!tv_job_valid) begin
                tor_r  <= 1'b0;
                torz_r <= rs_r[27:20];
            end else if (torz_r != 8'd0) begin
                torz_r <= torz_r - 8'd1;
            end else begin
                tor_r <= 1'b1;
            end
        end
    end

    // ================================================================== Mitschrift und Protokollprüfungen
    integer    jn, sqn, sbn, vbn, pn, i, nrs, nzm, lnow;
    integer    ntr, nle, nev, nstb, njob, nsbo, nsbb, nrao, nrab, nera, nfin, neso;   // C4: neso
    integer    t_fertig, t_stb, t_req, t_kreq, t_kpkt, t_evra, t_evso;    // C4: t_evso
    reg [7:0]  rsbuf [0:255];
    reg [7:0]  zmbuf [0:255];
    reg [7:0]  qbuf  [0:1023];
    reg [7:0]  sbuf  [0:1023];
    reg [7:0]  vbuf  [0:127];
    reg [31:0] pw    [0:255];
    reg        re_d1, re_d2, jv_d, jr_d, busy_d, kreq_d, kakt;

    always @(posedge clk) begin
        if (rst) begin
            cyc <= 0;
        end else begin
            cyc <= cyc + 1;
        end
    end

    always @(posedge clk) begin
        if (rst) begin
            jn = 0; sqn = 0; sbn = 0; vbn = 0; pn = 0; nrs = 0; nzm = 0; lnow = 108;
            ntr = 0; nle = 0; nev = 0; nstb = 0; njob = 0; nsbo = 0; nsbb = 0; nrao = 0; nrab = 0; nera = 0; nfin = 0; neso = 0; t_evso = 0;
            t_fertig = 0; t_stb = 0; t_req = 0; t_kreq = 0; t_kpkt = 0; t_evra = 0;
            re_d1  <= 1'b0;
            re_d2  <= 1'b0;
            jv_d   <= 1'b0;
            jr_d   <= 1'b0;
            busy_d <= 1'b0;
            kreq_d <= 1'b0;
            kakt   <= 1'b0;
        end else begin
            // Softbit-Antwort genau zwei Takte nach der Anforderung (Kopf ng_sw_rx.v, C3-E1)
            if (tv_sb_valid !== re_d2) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: Softbit-Antwort nicht genau zwei Takte nach der Anforderung\n", fnow, cyc);
            end
            re_d1 <= tv_sb_re;
            re_d2 <= re_d1;
            // Auftrag bleibt stehen, bis er angenommen ist
            if (jv_d && !jr_d && !tv_job_valid) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: tv_job_valid ohne Annahme zurückgenommen\n", fnow, cyc);
            end
            if (tv_job_valid && !jv_d)
                t_req = cyc;
            jv_d <= tv_job_valid;
            jr_d <= tv_job_ready;
            // (tv_busy von ng_tbv wird hier nicht geprüft: das ist Sache von ng/tb/tbv; ng_sw_rx benutzt es nicht)
            // Nutzbytes des kurzen Pakets nur nach k_start und nur, solange der Paketbau sie annimmt
            if (k_valid && !k_ready && !k_req) begin
                prot = prot + 1;
                $fwrite(fd, "PROT Fall %0d Takt %0d: k_valid ohne k_ready\n", fnow, cyc);
            end
            // Ringsumme und Softbit-Wort je Platz (Hierarchienamen des Prüflings, Kopf ng_sw_rx.v „Beobachtung“)
            if (u_sw.vC_r) begin
                rsbuf[u_sw.rC_r] = u_sw.sC_r;
                nrs = nrs + 1;
            end
            if (u_sw.vE_r) begin
                zmbuf[u_sw.rE_r] = {3'd0, u_sw.zE_r, u_sw.m_w};
                nzm = nzm + 1;
            end
            if (dv_job_valid && dv_job_ready) begin
                lnow = (tv_job_k == 7'd64) ? 192 : ((tv_job_k == 7'd34) ? 102 : 108);
                $fwrite(fd, "J %0d %0d %0d %0d %0d\n", fnow, jn, cyc, t_req, tv_job_k);
                $fwrite(fd, "RS %0d %0d %0d ", fnow, jn, nrs);
                for (i = 0; i < lnow; i = i + 1)
                    $fwrite(fd, "%02x", rsbuf[i]);
                $fwrite(fd, "\nZM %0d %0d %0d ", fnow, jn, nzm);
                for (i = 0; i < lnow; i = i + 1)
                    $fwrite(fd, "%02x", zmbuf[i]);
                $fwrite(fd, "\n");
                for (i = 0; i < 256; i = i + 1) begin
                    rsbuf[i] = 8'hEE;
                    zmbuf[i] = 8'hEE;
                end
                jn   = jn + 1;
                njob = njob + 1;
                nrs  = 0;
                nzm  = 0;
                sqn  = 0;
                sbn  = 0;
                vbn  = 0;
                if (tv_job_k != 7'd36 && tv_job_k != 7'd64 && tv_job_k != 7'd34) begin
                    prot = prot + 1;
                    $fwrite(fd, "PROT Fall %0d: Auftrag mit tv_job_k %0d\n", fnow, tv_job_k);
                end
            end
            if (tv_sb_re) begin
                if (sqn < 1024)
                    qbuf[sqn] = {tv_sb_strom, tv_sb_k};
                sqn = sqn + 1;
            end
            if (tv_sb_valid) begin
                if (sbn < 1024)
                    sbuf[sbn] = {3'd0, tv_sb_data};
                sbn = sbn + 1;
            end
            if (tv_out_valid) begin
                if (vbn < 128)
                    vbuf[vbn] = {1'b0, tv_out_idx, tv_out_bit};
                vbn = vbn + 1;
                if (tv_out_last) begin
                    $fwrite(fd, "E %0d %0d %0d\n", fnow, jn - 1, cyc);
                    $fwrite(fd, "SQ %0d %0d ", fnow, jn - 1);
                    for (i = 0; i < sqn && i < 1024; i = i + 1)
                        $fwrite(fd, "%02x", qbuf[i]);
                    $fwrite(fd, "\nSB %0d %0d ", fnow, jn - 1);
                    for (i = 0; i < sbn && i < 1024; i = i + 1)
                        $fwrite(fd, "%02x", sbuf[i]);
                    $fwrite(fd, "\nVB %0d %0d ", fnow, jn - 1);
                    for (i = 0; i < vbn && i < 128; i = i + 1)
                        $fwrite(fd, "%02x", vbuf[i]);
                    $fwrite(fd, "\n");
                end
            end
            if (sw_fertig) begin
                $fwrite(fd, "FERTIG %0d %0d %0d %031h\n", fnow, cyc, sw_sf, sw_satz);
                t_fertig = cyc;
            end
            if (ue_dlctrl_stb) begin
                $fwrite(fd, "DLC %0d %0d %08h\n", fnow, cyc, ue_dlctrl);
                nstb = nstb + 1;
                t_stb = cyc;
            end
            if (cnt_treffer)
                ntr = ntr + 1;
            if (cnt_leer)
                nle = nle + 1;
            if (cnt_sb_ok)
                nsbo = nsbo + 1;
            if (cnt_sb_bad)
                nsbb = nsbb + 1;
            if (cnt_ra_ok)
                nrao = nrao + 1;
            if (cnt_ra_bad)
                nrab = nrab + 1;
            if (ev_ra) begin
                nera = nera + 1;
                t_evra = cyc;
            end
            if (ev_sond) begin                      // C4
                neso = neso + 1;
                t_evso = cyc;
            end
            if (sw_fertig || k_req || tv_job_valid || ue_dlctrl_stb || sw_busy || cnt_treffer || cnt_leer || cnt_sb_ok
                || cnt_sb_bad || cnt_ra_ok || cnt_ra_bad || ev_ra || ev_sond)
                nev = nev + 1;
            // Zeiten des k-Pakets: Anmeldung, letztes Wort (das erste done nach k_start gehört ihm)
            if (k_req && !kreq_d)
                t_kreq = cyc;
            kreq_d <= k_req;
            if (k_start)
                kakt <= 1'b1;
            else if (pk_done)
                kakt <= 1'b0;
            if (pk_done && kakt)
                t_kpkt = cyc;
            // Ende eines Auftrags: busy fällt
            if (busy_d && !sw_busy)
                nfin = nfin + 1;
            busy_d <= sw_busy;
            if (wr_valid && wr_rdy_r) begin
                if (pn < 256)
                    pw[pn] = wr_data;
                pn = pn + 1;
                if (wr_last) begin
                    $fwrite(fd, "PKT %0d %0d", cyc, pn);
                    for (i = 0; i < pn && i < 256; i = i + 1)
                        $fwrite(fd, " %08h", pw[i]);
                    $fwrite(fd, "\n");
                    pn = 0;
                    npkt = npkt + 1;
                end
            end
        end
    end

    // ================================================================== Fall-Treiber
    // Alle Treiber arbeiten an der FALLENDEN Flanke: dort laufen keine Prozesse des Prüflings, gesetzte Werte stehen bis
    // zur nächsten steigenden Flanke, und ready/idle (nur aus Registern gebildet) wird ohne Wettlauf geprüft. (Verilator
    // --timing setzt nach @(posedge clk) fortgesetzte Prozesse vor den always-Blöcken derselben Flanke fort; eine dort
    // gesetzte Anforderung wäre schon an dieser Flanke sichtbar.) Handschlag: valid setzen, an jeder fallenden Flanke
    // ready prüfen; ist es 1, nimmt die folgende steigende Flanke an, an der nächsten fallenden Flanke geht es weiter.
    task automatic warte(input integer n);
        integer k;
        begin
            for (k = 0; k < n; k = k + 1)
                @(negedge clk);
        end
    endtask

    task automatic fall_lauf(input integer f);
        integer b, art, nw, gap, t0, t_mess, t_w0, t_ende, vor, abst, iw;
        integer ntr0, nle0, nev0, njob0, nsbo0, nsbb0, nrao0, nrab0, nera0, nfin0, neso0;
        reg [63:0] w;
        begin
            b      = f * RW;
            art    = fall[b + 0];
            nw     = fall[b + 11];
            vor    = fall[b + 13];
            abst   = fall[b + 14];
            fnow   = fall[b + 12];
            jn     = 0;
            ntr0   = ntr; nle0 = nle; nev0 = nev; njob0 = njob; nfin0 = nfin;
            nsbo0  = nsbo; nsbb0 = nsbb; nrao0 = nrao; nrab0 = nrab; nera0 = nera; neso0 = neso; t_evso = 0;
            t_w0   = 0;
            t_ende = 0;
            warte(vor);
            t_fertig = 0; t_stb = 0; t_kreq = 0; t_kpkt = 0; t_evra = 0;
            sw_en_r    <= (art != 3);
            ue_id_r    <= fall[b + 1][17:0];
            sr_fehl_r  <= fall[b + 2][2:0];
            sr_frame_r <= fall[b + 3][15:0];
            sr_sf_r    <= fall[b + 4][2:0];
            sr_maske_r <= fall[b + 5][2:0];
            sr_form_r  <= fall[b + 15][1:0];
            sr_tim_r   <= fall[b + 15][31:16];
            nref_r     <= fall[b + 15][8];          // C4
            snu_r      <= fall[b + 15][14:9];       // C4
            grp_r      <= fall[b + 1][24:20];       // C4
            m_dth_r    <= fall[b + 6][31:0];
            m_tau_r    <= fall[b + 7][8:0];
            m_e_r      <= fall[b + 8][15:0];
            m_pg_r     <= fall[b + 9][39:0];
            m_pu_r     <= fall[b + 10][39:0];
            sr_mess_r  <= 1'b1;
            @(negedge clk);
            t_mess = cyc;
            sr_mess_r  <= 1'b0;
            m_dth_r    <= 32'hDEAD_BEEF;            // Messwerte gelten nur im Takt von sr_mess
            m_tau_r    <= 9'h155;
            m_e_r      <= 16'hBAD0;
            m_pg_r     <= 40'hFF_FFFF_FFFF;
            m_pu_r     <= 40'h55_5555_5555;
            ue_id_r    <= ~fall[b + 1][17:0];        // NG_UE_ID, sr_form, sr_timing gelten nur im Takt von sr_mess
            sr_form_r  <= ~fall[b + 15][1:0];
            sr_tim_r   <= ~fall[b + 15][31:16];
            nref_r     <= 1'b0;                     // C4: gelten nur im Takt von sr_mess
            snu_r      <= ~fall[b + 15][14:9];
            grp_r      <= ~fall[b + 1][24:20];
            if (art == 0 || art == 3) begin
                warte(abst);
                sw_start_r <= 1'b1;
                sw_maske_r <= fall[b + 5][2:0];
                @(negedge clk);
                sw_start_r <= 1'b0;
                sw_maske_r <= 3'd0;
                for (iw = 0; iw < nw; iw = iw + 1) begin
                    w = fall[b + 16 + iw];
                    sw_w_en_r   <= 1'b1;
                    sw_w_addr_r <= w[18:6];
                    sw_w_data_r <= w[5:0];
                    @(negedge clk);
                    if (iw == 0)
                        t_w0 = cyc;
                    if (modus == 1) begin
                        gap = xs(seed + iw * 7 + f) % 4;
                        if (gap == 0) begin
                            sw_w_en_r <= 1'b0;
                            warte(1 + (xs(seed + iw) % 3));
                        end
                    end
                end
                sw_w_en_r <= 1'b0;
                sw_ende_r <= 1'b1;
                @(negedge clk);
                t_ende = cyc;
                sw_ende_r <= 1'b0;
            end
            if (art == 3) begin
                warte(300);
                $fwrite(fd, "STILL %0d %0d\n", fnow, nev - nev0);
            end else begin
                t0 = cyc;
                while ((nfin == nfin0) && (cyc - t0 < WD_TAKTE))
                    @(negedge clk);
                if (nfin == nfin0) begin
                    wd_n = wd_n + 1;
                    $fwrite(fd, "WD %0d\n", fnow);
                end
                warte(3);
            end
            $fwrite(fd, "T %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", fnow, t_mess, t_w0, t_ende, t_fertig, t_stb, t_kreq,
                    t_kpkt, t_evra);
            if (art != 3)
                $fwrite(fd, "SATZ %0d %0d %031h\n", fnow, sw_sf, sw_satz);
            $fwrite(fd, "CNT %0d %0d %0d %0d %0d %0d %0d %0d %0d\n", fnow, ntr - ntr0, nle - nle0, njob - njob0,
                    nsbo - nsbo0, nsbb - nsbb0, nrao - nrao0, nrab - nrab0, nera - nera0);
            $fwrite(fd, "EVS %0d %0d %0d\n", fnow, neso - neso0, t_evso);     // C4
        end
    endtask

    task automatic faelle;
        integer f;
        begin
            for (f = 0; f < nf; f = f + 1)
                fall_lauf(f);
            faelle_fertig = 1'b1;
        end
    endtask

    // ================================================================== Paket-Treiber (erster Eingang von ng_rxq_pack)
    task automatic pack_lauf;
        integer p, b, n, k, art, done0, t0;
        reg [63:0] w;
        begin
            if (modus == 0) begin
                while (!faelle_fertig)
                    @(negedge clk);
            end
            for (p = 0; p < np; p = p + 1) begin
                b   = p * PW;
                art = pack[b + 0];
                warte(pack[b + 19]);
                h_c_r     <= pack[b + 1][0];
                h_type_r  <= pack[b + 2][3:0];
                h_user_r  <= pack[b + 3][3:0];
                h_stufe_r <= pack[b + 4][3:0];
                h_frame_r <= pack[b + 5][15:0];
                h_sf_r    <= pack[b + 6][2:0];
                h_slot_r  <= pack[b + 7][1:0];
                h_rv_r    <= pack[b + 8][1:0];
                h_par_r   <= pack[b + 9][0];
                h_cfo_r   <= pack[b + 10][31:0];
                h_tau_r   <= pack[b + 11][8:0];
                h_rssi_r  <= pack[b + 12][15:0];
                h_pg_r    <= pack[b + 13][39:0];
                h_pu_r    <= pack[b + 14][39:0];
                h_w5_r    <= pack[b + 15][31:0];
                n         = pack[b + 16];
                done0     = npkt;
                if (art == 1)
                    p_vst_r <= 1'b1;
                else
                    p_st_r <= 1'b1;
                while (!pk_idle)
                    @(negedge clk);
                @(negedge clk);                     // angenommen an der steigenden Flanke dazwischen
                p_st_r  <= 1'b0;
                p_vst_r <= 1'b0;
                // Kopffelder nach der Annahme verändern: das Paket muss die übernommenen tragen
                h_cfo_r  <= 32'h0BAD_F00D;
                h_w5_r   <= 32'hFFFF_FFFF;
                for (k = 0; k < n && art == 0; k = k + 1) begin
                    w = pack[b + 32 + k];
                    in_valid_r  <= 1'b1;
                    in_data_r   <= w[7:0];
                    in_last_r   <= (k == n - 1);
                    in_its_r    <= pack[b + 17][4:0];
                    in_merker_r <= pack[b + 18][0];
                    while (!in_ready)
                        @(negedge clk);
                    @(negedge clk);
                    in_valid_r <= 1'b0;
                    in_last_r  <= 1'b0;
                    if (modus == 1 && (xs(seed + k + 3 * p) % 5) == 0)
                        warte(1 + (xs(seed + k) % 4));
                end
                t0 = cyc;
                while ((npkt == done0) && (cyc - t0 < WD_TAKTE))
                    @(negedge clk);
            end
        end
    endtask

    // ================================================================== Hauptablauf
    initial begin
        if (!$value$plusargs("faelle=%s", f_faelle)) f_faelle = "faelle.hex";
        if (!$value$plusargs("pack=%s", f_pack))     f_pack   = "pack.hex";
        if (!$value$plusargs("aus=%s", f_aus))       f_aus    = "aus.txt";
        if (!$value$plusargs("sum=%s", f_sum))       f_sum    = "sim.sum";
        if (!$value$plusargs("nf=%d", nf))           nf       = 0;
        if (!$value$plusargs("np=%d", np))           np       = 0;
        if (!$value$plusargs("modus=%d", modus))     modus    = 0;
        if (!$value$plusargs("seed=%d", seed))       seed     = 1;
        if (nf > 0)
            $readmemh(f_faelle, fall);
        if (np > 0)
            $readmemh(f_pack, pack);
        fd = $fopen(f_aus, "w");
        prot = 0; wd_n = 0; npkt = 0; fnow = -1; faelle_fertig = 1'b0;
        sw_en_r = 1'b0; ue_id_r = 18'd0; sr_mess_r = 1'b0; sr_fehl_r = 3'd0; sr_sf_r = 3'd0; sr_maske_r = 3'd0;
        sr_form_r = 2'd0; sr_tim_r = 16'd0; grp_r = 5'd0; nref_r = 1'b0; snu_r = 6'd0;     // C4
        sr_frame_r = 16'd0; m_dth_r = 32'd0; m_tau_r = 9'd0; m_e_r = 16'd0; m_pg_r = 40'd0; m_pu_r = 40'd0;
        sw_start_r = 1'b0; sw_maske_r = 3'd0; sw_w_en_r = 1'b0; sw_w_addr_r = 13'd0; sw_w_data_r = 6'd0; sw_ende_r = 1'b0;
        p_st_r = 1'b0; p_vst_r = 1'b0; h_c_r = 1'b0; h_type_r = 4'd0; h_user_r = 4'd0; h_stufe_r = 4'd0;
        h_frame_r = 16'd0; h_rssi_r = 16'd0; h_sf_r = 3'd0; h_slot_r = 2'd0; h_rv_r = 2'd0; h_par_r = 1'b0;
        h_cfo_r = 32'd0; h_w5_r = 32'd0; h_tau_r = 9'd0; h_pg_r = 40'd0; h_pu_r = 40'd0;
        in_valid_r = 1'b0; in_last_r = 1'b0; in_merker_r = 1'b0; in_data_r = 8'd0; in_its_r = 5'd0;
        rst = 1'b1;
        warte(5);
        rst = 1'b0;
        warte(5);
        fork
            faelle;
            pack_lauf;
        join
        warte(200);
        schluss(0);
    end

    // Summenzeile schreiben und enden; zeit = 1: Zeitgrenze +maxtakte erreicht (ein Treiber hängt) – zählt als Fehler
    task automatic schluss(input integer zeit);
        integer fs;
        begin
            fs = $fopen(f_sum, "w");
            $fwrite(fs, "NG_TB_SIM %s faelle=%0d pakete=%0d prot=%0d wd=%0d takte=%0d%s\n",
                    (prot == 0 && wd_n == 0 && zeit == 0) ? "PASS" : "FAIL", nf, npkt, prot, wd_n, cyc,
                    (zeit != 0) ? " ZEITGRENZE" : "");
            $fclose(fs);
            $fclose(fd);
            $finish;
        end
    endtask

    integer maxtakte;
    initial begin
        if (!$value$plusargs("maxtakte=%d", maxtakte)) maxtakte = 8000000;
    end
    always @(negedge clk) begin
        if (cyc >= maxtakte) begin
            $fwrite(fd, "PROT Zeitgrenze %0d Takte erreicht\n", maxtakte);
            schluss(1);
        end
    end
endmodule

`default_nettype wire
