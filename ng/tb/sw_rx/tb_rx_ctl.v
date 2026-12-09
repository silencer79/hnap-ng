// tb_rx_ctl.v - kleiner Treiber für ng/rtl/ng_rx_ctl.v mit ng/rtl/ng_rxq_pack.v (Teil ctl von ng/tb/sw_rx, C1.9);
//               ohne `define M2 auch mit ng_sw_rx (Steuerwort-Empfang; C3: am echten ng_tbv, im Stand C1a über die
//               Weiche aus ng_rx_chain.v am echten hnap_rx_backend); mit `define M2 die Quellen des Stands M2 (alte
//               Portlisten, sw_en = 0).
//               Übersetzt mit Verilator (Optionen --binary --timing).
//
// Was hier steht, ist Nachbild der Nachbarn in ng_rx_chain (Verdrahtung wie dort; Stand C2: ng/rtl/ng_rx_chain.v:1250-1410,
// u_ngd, u_ngp, u_ngc, u_ngw – in C1 waren es die Zeilen 992-1060):
//   ng_rx_slot  – Auftragsannahme: sj_ready an der fallenden Flanke, sobald sj_valid steht und die Sperre (SET 15) nicht
//                 gesetzt ist; jeder angenommene Auftrag wird als Nummer j mit seinen Feldern gemerkt. Messwerte
//                 (mess_valid), Softwerte des Steuerbereichs (sw_start/sw_w_*/sw_ende), volle Bank (r_valid bis r_frei),
//                 sj_err kommen zu den Zeiten des Befehlsstroms und beziehen sich auf den Auftrag j (Kennung, Stufe).
//   ng_ldpc_dec – nimmt dj_valid sofort an; Fehlerauftrag (SET 16): dj_err 3 Takte später; sonst E Softwert-Lesungen
//                 (sb_valid, E = 520·Qm) und danach die Nutzbytes aus +dec= (Satz in Annahmefolge) über
//                 d_out_valid/d_out_ready = in_ready von ng_rxq_pack, in_its = 7, in_merker = 1.
//   Backend     – nur für den Viterbi von ng_sw_rx, ohne eigene Kanäle; ue_dlc_job/ue_dlctrl_stb/ue_dl_asg treibt der
//                 Befehlsstrom (alte DLCTRL-Auswertung bei sw_en = 0).
// Befehlsstrom +cmd= (je Befehl CW = 8 Worte zu 64 bit: op, Takte davor dt, a … f):
//   1 EV    st_valid-Puls: st_ent = a, ue_cur_n = bs_cur_base = b, frame = c, sf = d, bs_cur_rach = e
//   2 SET   a = Auswahl, b = Wert: 0 rx_en, 1 role_ue, 2 sw_en, 3 ue_u2_akt, 4 lat_rxd0, 5 lat_rxd1, 6 ng_ue_id,
//           7 ue_stufe, 8 bc_stufe, 9 ue_userid, 10 dth_ue, 11 lat_assign0, 12 lat_assign1, 13 ctx_valid,
//           14 USERTAB-Eintrag b = {Nutzer[3:0], valid, stufe[3:0]}, 15 Sperre der Auftragsannahme, 16 nächster
//           Dekodierauftrag mit dj_err; C2: 17 harq_en, 18 ue_t2_akt, 19 k_slot an ng_rxq_pack (statt der Rollenweiche)
//  10 CLR   C2: ng_harq_clr-Puls (NG_HARQ.clr)
//   3 MESS  mess_valid für Auftrag a: mess_fehl = b, mess_dtheta = c, mess_tau8 = d, mess_pg = e, mess_pu = f,
//           mess_e_hi = 0x0101·(a + 1)
//   4 SW    Softwerte des Steuerbereichs für Auftrag a (Maske des Auftrags) aus Satz b von +soft= (240 Worte je Satz,
//           {adr13, q6} wie soft_schreib.hex)
//   5 BANK  volle Bank für Auftrag a (r_valid, r_stufe, r_kenn) bis r_frei
//   6 DLC   alte DLCTRL-Auswertung: ue_dlc_job-Puls, b Takte später (b ≠ 0) ue_dlctrl_stb mit ue_dl_asg = a
//   9 STB   ue_dlctrl_stb mit ue_dl_asg = a (DLCTRL-Ergebnis nach einem DLC mit b = 0)
//   7 SJERR sj_err-Puls       8 ACQ  ue_acq-Puls       0 ENDE (danach Nachlauf c Takte)
// Mitschrift +aus=: SJ j takt n0 stufe kenn dtheta form maske | DJ k takt stufe rv neu platz maxit | PKT takt n w0 …
//   | CV takt bits | ES takt | SR takt fehl frame sf maske | FERTIG takt sf satz | DLC takt wert | RF takt
//   | C2: EV takt st_ent (jedes st_valid) | HQ takt ng_harq_st (bei Änderung) | KB takt (cnt_komb)
// C2 (Arbeitspaket C2.9): ohne `define M2 und ohne `define C1A wird mit den Quellen von C2 gebaut (Ports harq_en,
//   ue_t2_akt, ng_harq_clr, ng_harq_st, cnt_komb an ng_rx_ctl, harq_en an ng_sw_rx, k_slot an ng_rxq_pack); mit
//   `define C1A mit den eingefrorenen Quellen des Stands C1a (ng/stand/c1a_rtl, Portlisten C1) für den Vergleich „mit
//   harq_en = ton_en = 0 Takt für Takt wie C1a“ (ctl_teil.py C7).
// C2.14 (Einzelprüfung, dec_teil.py C8): mit `define ECHT_DEC (nur zusammen mit den Quellen von C2) statt des Nachbilds
//   der ECHTE ng_ldpc_dec (H = LDPC_H, SB_OFFEN 8) mit ng_ldpc_rom (Port b; KANTEN_DATEI, TABELLE_DATEI) wie in
//   ng_rx_chain.v (u_ngd); in_its/in_merker von ng_rxq_pack kommen dann vom Decoder. Die Leseseite des Softwertpuffers
//   bildet der Treiber nach: Antwort auf sb_re/sb_idx genau 3 Takte später (Latenz der Leseseite in ng_rx_chain, < SB_OFFEN)
//   aus +sbk= (je Dekodierauftrag k in Annahmefolge 4160 Worte zu 6 bit ab Wort 4160·k, Strom e wie ldpc_fest). Der
//   Befehl SET 16 (dj_err) wirkt dann nicht. Mitschrift zusätzlich: DE takt (letztes Byte des Decoders übernommen).
//   Ohne `define ECHT_DEC ist der Treiber unverändert (C1–C7 bauen ihn ohne diese Zeilen).
// C3 (Arbeitspaket C3.9; ng/fpga/c3_naht.md §1 Nr. 8, §4.1, §6, §8.1): ohne `define M2 und ohne `define C1A wird mit den
//   Quellen von C3 gebaut (`define TB_C3, dazu wie bisher TB_C2): ng_rx_ctl mit cur_base/cur_frame/cur_sf (verdrahtet wie
//   in Stufe 1: cur_base = role_ue ? cur_n − 67 : cur_n, so bleiben alle Szenarien von C1/C2 unverändert), ra_stb/ra_*,
//   ra_vorw, sb_lesen, ue_u1_akt, sj_vorw0, sr_form, sr_timing; ng_sw_rx am ECHTEN ng_tbv (u_ntv, unmittelbar verbunden
//   wie in ng_rx_chain) statt über Weiche und hnap_rx_backend. Die Weiche (weiche_c1.vh) und das Backend gibt es nur noch
//   im Bau mit `define C1A (Stand C1a, alter Viterbi).
//   Neue Befehle: SET 20 sb_lesen, 21 ue_u1_akt, 22 ra_vorw;
//   11 SWB   Softwerte eines Blocks (Form 2/3) für Auftrag a aus Satz b von +softb= (720 Worte je Satz, {adr13, q6}),
//            c = Zahl der Werte (720 bzw. 320): sw_start, die Werte, sw_ende
//   12 RA    ra_stb-Puls mit ra_n0 = a, ra_frame = b, ra_timing = c, ra_cfo = d (die Werte bleiben stehen)
//   Neue Zeilen der Mitschrift – nur bei den neuen Ereignissen, die Mitschrift der Szenarien von C1/C2 bleibt gleich:
//   SV j takt (Auftrag j mit sj_vorw0 = 1) | SF takt form timing (sr_mess mit sr_form ≠ 1) | RS takt n0 (ra_stb)
//   | CB takt bits (Zählerpulse {cnt_ra_bad, cnt_ra_ok, cnt_sb_bad, cnt_sb_ok}) | RA takt (ev_ra)
//   | PROT text (sr_mess mit sr_form = 0, sj_vorw0 ohne Form 3)
// C4 (Schritt B2 von C4b; ng/fpga/c4_naht.md §4.3, §4.4, §7): mit den Quellen von C3 (`define TB_C3) auch lat_sond0/1,
//   ue_sond_akt an ng_rx_ctl, sj_nref/sj_idx/sr_nref/sr_nutzer aus ng_rx_ctl, sr_nref/sr_nutzer/ng_ue_grp an ng_sw_rx.
//   Neue Befehle: SET 23 lat_sond0 (7 bit), 24 lat_sond1, 25 ue_sond_akt, 26 ng_ue_grp (5 bit). Neue Zeilen der
//   Mitschrift – nur bei den neuen Ereignissen: SN j takt idx (Auftrag j mit sj_nref = 1) | SNR takt fehl nutzer frame sf
//   (sr_mess mit sr_nref) | SO takt (ev_sond). Ein sr_mess mit sr_nref schreibt keine SF-Zeile und keine PROT-Zeile.
`timescale 1ns/1ps
`default_nettype none
`ifndef M2
`ifndef C1A
`define TB_C2
`define TB_C3
`endif
`endif

module tb_rx_ctl;
    parameter         PERM_FILE       = "sw_perm.hex";
    parameter         SOFTTAB16_FILE  = "softtab_16.hex";
    parameter         SOFTTAB64_FILE  = "softtab_64.hex";
    parameter         SOFTTAB256_FILE = "softtab_256.hex";
    parameter integer CW   = 8;
    parameter integer MAXC = 1024;
    parameter integer MAXS = 16;
    parameter integer MAXD = 64;
    parameter integer MAXJ = 64;
    parameter integer MAXSB = 16;                   // C3: Softwertsätze der Blöcke (je 720 Worte) in +softb=

    reg clk;
    reg rst;
    initial clk = 1'b0;
    always #5 clk = ~clk;

    reg [63:0]   cmd  [0:MAXC*CW-1];
    reg [63:0]   swmem [0:MAXS*240-1];
    reg [63:0]   dec  [0:MAXD*512-1];
    reg [63:0]   swbmem [0:MAXSB*720-1];            // C3
    reg [1023:0] f_cmd, f_soft, f_dec, f_aus, f_softb;
    integer      fd, cyc;

    // ================================================================== Konfiguration und Mithören
    reg          rx_en, role_ue, sw_en, ue_u2_akt;
    reg  [3:0]   ue_userid, ue_stufe, bc_stufe;
    reg  [31:0]  dth_ue;
    reg          st_valid;
    reg  [11:0]  st_ent;
    reg  [31:0]  cur_n;
    reg  [15:0]  cur_frame;
    reg  [2:0]   cur_sf;
    reg          cur_rach;
    reg          ue_acq, ue_dlc_job, ue_dlc_stb;
    reg  [7:0]   ue_dl_asg;
    reg  [39:0]  lat_assign0, lat_assign1;
    reg  [15:0]  ctx_valid;
    reg  [4:0]   ut_tab [0:15];
    wire [3:0]   ut_user;
    wire         ut_valid = ut_tab[ut_user][4];
    wire [3:0]   ut_stufe = ut_tab[ut_user][3:0];
    reg  [63:0]  lat_rxd0, lat_rxd1;
    reg  [17:0]  ng_ue_id;
    reg          harq_en, ue_t2_akt, harq_clr;      // C2 (bei M2/C1A unbenutzt)
    reg  [1:0]   k_slot_r;                          // C2
    reg          sb_lesen, ue_u1_akt, ra_vorw, ra_stb;      // C3 (bei M2/C1A unbenutzt)
    reg  [31:0]  ra_n0, ra_cfo;                     // C3
    reg  [15:0]  ra_frame, ra_timing;               // C3
    reg  [6:0]   lat_sond0, lat_sond1;              // C4
    reg          ue_sond_akt;                       // C4
    reg  [4:0]   ng_ue_grp;                         // C4
`ifdef TB_C3
    wire [31:0]  cur_base_w = role_ue ? (cur_n - 32'd67) : cur_n;   // wie ng_rx_chain in Stufe 1 (Naht §8.1)
    wire         sj_vorw0;
    wire [1:0]   sr_form;
    wire [15:0]  sr_timing;
    wire         cnt_sb_ok, cnt_sb_bad, cnt_ra_ok, cnt_ra_bad, ev_ra;
    wire         sj_nref, sr_nref, ev_sond;         // C4
    wire [5:0]   sj_idx, sr_nutzer;                 // C4
`endif
`ifdef TB_C2
    wire [23:0]  ng_harq_st;
    wire         cnt_komb;
`endif

    // ================================================================== Nachbild ng_rx_slot (Schnittstelle zu ng_rx_ctl)
    wire         sj_valid, sj_form1;
    wire [31:0]  sj_n0, sj_dtheta;
    wire [3:0]   sj_stufe;
    wire [7:0]   sj_kenn;
    wire [1:0]   sj_form;
    wire [2:0]   sj_maske;
    reg          sj_ready, sj_err;
    reg          mess_valid;
    reg  [7:0]   mess_kenn;
    reg  [8:0]   mess_tau8;
    reg  [31:0]  mess_dtheta;
    reg  [39:0]  mess_pg, mess_pu;
    reg  [15:0]  mess_e_hi;
    reg  [1:0]   mess_fehl;
    reg          r_valid;
    reg  [3:0]   r_stufe;
    reg  [7:0]   r_kenn;
    wire         r_frei;
`ifdef ECHT_DEC
    wire         sb_valid;                          // C2.14: Antwort der nachgebildeten Leseseite (Latenz 3)
`else
    reg          sb_valid;
`endif
    reg          sw_start;
    reg  [2:0]   sw_maske;
    reg          sw_w_en;
    reg  [12:0]  sw_w_addr;
    reg  [5:0]   sw_w_data;
    reg          sw_ende;
    // Decoder
    wire         dj_valid;
    wire [3:0]   dj_stufe;
    wire [1:0]   dj_rv;
    wire         dj_neu;
    wire [2:0]   dj_platz;
    wire [4:0]   dj_maxit;
`ifdef ECHT_DEC
    wire         dj_ready, dj_err;                  // C2.14: vom echten ng_ldpc_dec
    wire         d_valid, d_last, d_merker;
    wire [7:0]   d_data;
    wire [4:0]   d_its;
`else
    reg          dj_ready, dj_err;
    reg          d_valid, d_last;
    reg  [7:0]   d_data;
`endif
    wire         d_ready;
    // Paketbau
    wire         pk_start, pk_idle, pk_done, cnt_ok, cnt_bad, err_len, wr_valid, wr_last;
    wire [3:0]   pk_type, pk_userid, pk_stufe;
    wire [15:0]  pk_frame, pk_rssi;
    wire [2:0]   pk_sf;
    wire [1:0]   pk_slot, pk_rv;
    wire         pk_parity;
    wire [31:0]  pk_cfo;
    wire [8:0]   pk_tau8;
    wire [39:0]  pk_pg, pk_pu;
    wire [31:0]  wr_data;
    wire         err_slot, ctl_busy;
`ifndef M2
    wire         pk_c, pv_start;
    wire [31:0]  pk_w5;
    wire [3:0]   cnt_verl;
    wire         sr_mess;
    wire [2:0]   sr_fehl, sr_sf, sr_maske;
    wire [15:0]  sr_frame;
    wire         sw_fertig;
    wire [123:0] sw_satz;
    wire [2:0]   sw_sf;
`endif

    ng_rx_ctl #(.N0_KORR_UE(0), .N0_KORR_BS(0), .MAXIT(5'd20)) u_ngc (
        .clk(clk), .rst(rst),
        .rx_en(rx_en), .role_ue(role_ue), .ue_userid(ue_userid), .ue_stufe(ue_stufe), .bc_stufe(bc_stufe),
        .dth_ue(dth_ue),
`ifndef M2
        .sw_en(sw_en), .ue_u2_akt(ue_u2_akt),
`endif
        .st_valid(st_valid), .st_ent(st_ent),
`ifdef TB_C3
        .cur_base(cur_base_w), .cur_frame(cur_frame), .cur_sf(cur_sf),
        .ra_stb(ra_stb), .ra_n0(ra_n0), .ra_frame(ra_frame), .ra_timing(ra_timing), .ra_cfo(ra_cfo),
        .ra_vorw(ra_vorw), .sb_lesen(sb_lesen), .ue_u1_akt(ue_u1_akt),
        .sj_vorw0(sj_vorw0), .sr_form(sr_form), .sr_timing(sr_timing),
        .lat_sond0(lat_sond0), .lat_sond1(lat_sond1), .ue_sond_akt(ue_sond_akt),               // C4
        .sj_nref(sj_nref), .sj_idx(sj_idx), .sr_nref(sr_nref), .sr_nutzer(sr_nutzer),          // C4
`else
        .ue_cur_n(cur_n), .ue_cur_frame(cur_frame), .ue_cur_sf(cur_sf),
        .bs_cur_base(cur_n), .bs_cur_frame(cur_frame), .bs_cur_sf(cur_sf),
`endif
        .ue_acq(ue_acq),
        .ue_dlc_job(ue_dlc_job), .ue_dlctrl_stb(ue_dlc_stb), .ue_dl_asg(ue_dl_asg),
        .bs_cur_rach(cur_rach),
        .lat_assign0(lat_assign0), .lat_assign1(lat_assign1), .ctx_valid(ctx_valid),
        .ut_user(ut_user), .ut_valid(ut_valid), .ut_stufe(ut_stufe),
`ifndef M2
        .lat_rxd0(lat_rxd0), .lat_rxd1(lat_rxd1),
        .sw_fertig(sw_fertig), .sw_satz(sw_satz), .sw_sf(sw_sf),
        .sr_mess(sr_mess), .sr_fehl(sr_fehl), .sr_frame(sr_frame), .sr_sf(sr_sf), .sr_maske(sr_maske),
`endif
        .sj_valid(sj_valid), .sj_ready(sj_ready), .sj_n0(sj_n0), .sj_stufe(sj_stufe),
        .sj_kenn(sj_kenn), .sj_dtheta(sj_dtheta),
`ifndef M2
        .sj_form(sj_form), .sj_maske(sj_maske),
`endif
        .sj_err(sj_err),
        .mess_valid(mess_valid), .mess_kenn(mess_kenn), .mess_tau8(mess_tau8),
        .mess_dtheta(mess_dtheta), .mess_pg(mess_pg), .mess_pu(mess_pu),
        .mess_e_hi(mess_e_hi), .mess_fehl(mess_fehl),
        .r_valid(r_valid), .r_stufe(r_stufe), .r_kenn(r_kenn), .r_frei(r_frei),
        .sb_valid(sb_valid),
        .dj_valid(dj_valid), .dj_ready(dj_ready), .dj_stufe(dj_stufe), .dj_rv(dj_rv),
        .dj_neu(dj_neu), .dj_platz(dj_platz), .dj_maxit(dj_maxit), .dj_err(dj_err),
        .d_out_valid(d_valid), .d_out_ready(d_ready), .d_out_last(d_last),
        .pk_start(pk_start), .pk_idle(pk_idle), .pk_type(pk_type), .pk_userid(pk_userid),
        .pk_stufe(pk_stufe), .pk_frame(pk_frame), .pk_sf(pk_sf), .pk_slot(pk_slot),
        .pk_rv(pk_rv), .pk_parity(pk_parity), .pk_cfo(pk_cfo), .pk_tau8(pk_tau8),
        .pk_rssi_e_hi(pk_rssi), .pk_pg(pk_pg), .pk_pu(pk_pu),
`ifndef M2
        .pk_c(pk_c), .pk_w5(pk_w5), .pv_start(pv_start), .cnt_verl(cnt_verl),
`endif
`ifdef TB_C2
        .harq_en(harq_en), .ue_t2_akt(ue_t2_akt), .ng_harq_clr(harq_clr), .ng_harq_st(ng_harq_st),
        .cnt_komb(cnt_komb),
`endif
        .err_slot(err_slot), .busy(ctl_busy)
    );
`ifdef M2
    assign sj_form  = 2'd0;
    assign sj_maske = 3'd0;
`endif
    assign sj_form1 = (sj_form == 2'd1);

`ifndef M2
    wire         k_req, k_start, k_ok, k_valid, k_ready, k_last, sw_dlc_stb, sw_tr, sw_le, sw_busy;
    wire [31:0]  sw_dlc, k_cfo, k_w5;
    wire [3:0]   k_type;
    wire [15:0]  k_frame, k_rssi;
    wire [2:0]   k_sf;
    wire [8:0]   k_tau8;
    wire [39:0]  k_pg, k_pu;
    wire [5:0]   k_len, k_its;
    wire [7:0]   k_data;
`ifdef TB_C3
    // ================================================================== C3: ng_sw_rx am echten ng_tbv (wie u_ntv)
    wire         tv_job_valid, tv_job_ready, tv_sb_re, tv_sb_valid, tv_out_valid, tv_out_bit, tv_out_last, tv_busy;
    wire [6:0]   tv_job_k;
    wire [1:0]   tv_sb_strom;
    wire [5:0]   tv_sb_k, tv_out_idx;
    wire [4:0]   tv_sb_data;
    ng_sw_rx #(.PERM_FILE(PERM_FILE)) u_ngw (
        .clk(clk), .rst(rst), .sw_en(sw_en), .harq_en(harq_en), .ng_ue_id(ng_ue_id),
        .sr_mess(sr_mess), .sr_fehl(sr_fehl), .sr_form(sr_form), .sr_frame(sr_frame), .sr_sf(sr_sf),
        .sr_maske(sr_maske), .sr_timing(sr_timing),
        .sr_nref(sr_nref), .sr_nutzer(sr_nutzer), .ng_ue_grp(ng_ue_grp),                       // C4
        .mess_dtheta(mess_dtheta), .mess_tau8(mess_tau8), .mess_e_hi(mess_e_hi), .mess_pg(mess_pg),
        .mess_pu(mess_pu),
        .sw_start(sw_start), .sw_maske(sw_maske), .sw_w_en(sw_w_en), .sw_w_addr(sw_w_addr),
        .sw_w_data(sw_w_data), .sw_ende(sw_ende),
        .tv_job_valid(tv_job_valid), .tv_job_ready(tv_job_ready), .tv_job_k(tv_job_k),
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k), .tv_sb_valid(tv_sb_valid),
        .tv_sb_data(tv_sb_data),
        .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit), .tv_out_last(tv_out_last),
        .sw_fertig(sw_fertig), .sw_satz(sw_satz), .sw_sf(sw_sf),
        .k_req(k_req), .k_start(k_start), .k_done(pk_done), .k_type(k_type), .k_frame(k_frame),
        .k_sf(k_sf), .k_cfo(k_cfo), .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu),
        .k_w5(k_w5), .k_len(k_len), .k_ok(k_ok), .k_its(k_its), .k_valid(k_valid),
        .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
        .ue_dlctrl(sw_dlc), .ue_dlctrl_stb(sw_dlc_stb),
        .cnt_treffer(sw_tr), .cnt_leer(sw_le),
        .cnt_sb_ok(cnt_sb_ok), .cnt_sb_bad(cnt_sb_bad), .cnt_ra_ok(cnt_ra_ok), .cnt_ra_bad(cnt_ra_bad), .ev_ra(ev_ra),
        .ev_sond(ev_sond),                                                                        // C4
        .busy(sw_busy)
    );
    ng_tbv u_ntv (
        .clk(clk), .rst(rst),
        .tv_job_valid(tv_job_valid), .tv_job_ready(tv_job_ready), .tv_job_k(tv_job_k),
        .tv_sb_re(tv_sb_re), .tv_sb_strom(tv_sb_strom), .tv_sb_k(tv_sb_k), .tv_sb_valid(tv_sb_valid),
        .tv_sb_data(tv_sb_data),
        .tv_out_valid(tv_out_valid), .tv_out_idx(tv_out_idx), .tv_out_bit(tv_out_bit), .tv_out_last(tv_out_last),
        .tv_busy(tv_busy)
    );
`else
    // ================================================================== ng_sw_rx mit Weiche und Backend (nur Stand C1a)
    reg          x_job_valid, x_job_punct, x_sb_valid, x_rom_en, x_out_ready;
    reg  [11:0]  x_job_nsteps, x_rom_i;
    reg  [7:0]   x_sb_data;
    reg  [2:0]   x_rom_mcs;
    wire         x_job_ready, x_active, x_sb_re, x_out_valid, x_out_last;
    wire [11:0]  x_sb_idx, x_rom_tab;
    wire [7:0]   x_out_data;
`include "weiche_c1.vh"
    ng_sw_rx #(.PERM_FILE(PERM_FILE)) u_ngw (
        .clk(clk), .rst(rst), .sw_en(sw_en), .ng_ue_id(ng_ue_id),
        .sr_mess(sr_mess), .sr_fehl(sr_fehl), .sr_frame(sr_frame), .sr_sf(sr_sf), .sr_maske(sr_maske),
        .mess_dtheta(mess_dtheta), .mess_tau8(mess_tau8), .mess_e_hi(mess_e_hi), .mess_pg(mess_pg),
        .mess_pu(mess_pu),
        .sw_start(sw_start), .sw_maske(sw_maske), .sw_w_en(sw_w_en), .sw_w_addr(sw_w_addr),
        .sw_w_data(sw_w_data), .sw_ende(sw_ende),
        .sx_job_valid(sx_job_valid), .sx_job_ready(sx_job_ready), .sx_job_nsteps(sx_job_nsteps),
        .sx_job_punct(sx_job_punct), .sx_sb_re(sx_sb_re), .sx_sb_idx(bx_sb_idx), .sx_sb_valid(sx_sb_valid),
        .sx_sb_data(sx_sb_data), .sx_out_valid(sx_out_valid), .sx_out_data(bx_out_data), .sx_out_last(bx_out_last),
        .sx_out_ready(sx_out_ready),
        .sw_fertig(sw_fertig), .sw_satz(sw_satz), .sw_sf(sw_sf),
        .k_req(k_req), .k_start(k_start), .k_done(pk_done), .k_type(k_type), .k_frame(k_frame),
        .k_sf(k_sf), .k_cfo(k_cfo), .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu),
        .k_w5(k_w5), .k_len(k_len), .k_ok(k_ok), .k_its(k_its), .k_valid(k_valid),
        .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
        .ue_dlctrl(sw_dlc), .ue_dlctrl_stb(sw_dlc_stb),
        .cnt_treffer(sw_tr), .cnt_leer(sw_le), .busy(sw_busy)
    );
    /* verilator lint_off PINCONNECTEMPTY */
    hnap_rx_backend #(.P(8), .SOFTTAB16_FILE(SOFTTAB16_FILE), .SOFTTAB64_FILE(SOFTTAB64_FILE),
                      .SOFTTAB256_FILE(SOFTTAB256_FILE)) u_be (
        .clk(clk), .rst(rst), .compat_lce(1'b0), .ue_userid(4'd0),
        .job_valid(1'b0), .job_ready(), .job_type(4'd0), .job_mcs(3'd0), .job_drop(1'b0),
        .job_userid(4'd0), .job_frame(16'd0), .job_sf(3'd0), .job_slot(2'd0), .job_parity(1'b0), .job_flags(6'd0),
        .cf_valid(1'b0), .cf_ready(), .cf_tag(2'd0), .cf_data(32'd0), .cf_level(),
        .ilv_en(), .ilv_mcs(), .ilv_i(), .ilv_tab(12'd0),
        .rxq_wr_valid(), .rxq_wr_ready(1'b1), .rxq_wr_data(), .rxq_wr_last(),
        .ue_dlctrl(), .ue_dlctrl_stb(), .ue_dlctrl_raw0(), .ue_dlctrl_raw1(), .ue_syncinfo(), .ue_syncinfo_stb(),
        .cnt_crc(), .vit_qlevel(), .busy(), .err_cell_ovf(), .err_cell_short(), .err_job(), .err_len(),
        .x_job_valid(bx_job_valid), .x_job_ready(bx_job_ready), .x_job_nsteps(bx_job_nsteps),
        .x_job_punct(bx_job_punct), .x_active(bx_active), .x_sb_re(bx_sb_re), .x_sb_idx(bx_sb_idx),
        .x_sb_valid(bx_sb_valid), .x_sb_data(bx_sb_data), .x_rom_en(bx_rom_en), .x_rom_mcs(x_rom_mcs),
        .x_rom_i(x_rom_i), .x_rom_tab(x_rom_tab), .x_out_valid(bx_out_valid), .x_out_data(bx_out_data),
        .x_out_last(bx_out_last), .x_out_ready(bx_out_ready),
        .tap_cell_valid(), .tap_cell_i(), .tap_cell_q(), .tap_soft_we(), .tap_soft_sel(), .tap_soft_addr(),
        .tap_soft_data(), .tap_hard_valid(), .tap_hard_sym(), .tap_fec_valid(), .tap_fec_data(), .tap_dec_valid(),
        .tap_dec_data(), .tap_dec_last(), .tap_dec_act(), .tap_dec_sel(), .tap_ev()
    );
    /* verilator lint_on PINCONNECTEMPTY */
`endif
`endif

    ng_rxq_pack u_ngp (
        .clk(clk), .rst(rst),
        .start(pk_start), .abbruch(1'b0), .idle(pk_idle), .h_type(pk_type), .h_userid(pk_userid), .h_stufe(pk_stufe),
        .h_frame(pk_frame), .h_sf(pk_sf), .h_slot(pk_slot), .h_rv(pk_rv), .h_parity(pk_parity), .h_cfo(pk_cfo),
        .h_tau8(pk_tau8), .h_rssi_e_hi(pk_rssi), .h_pg(pk_pg), .h_pu(pk_pu),
`ifndef M2
        .h_c(pk_c), .h_w5(pk_w5), .v_start(pv_start),
`ifdef TB_C2
        .k_slot(k_slot_r),
`endif
        .k_req(k_req), .k_start(k_start), .k_type(k_type), .k_frame(k_frame), .k_sf(k_sf), .k_cfo(k_cfo),
        .k_tau8(k_tau8), .k_rssi_e_hi(k_rssi), .k_pg(k_pg), .k_pu(k_pu), .k_w5(k_w5), .k_len(k_len), .k_ok(k_ok),
        .k_its(k_its), .k_valid(k_valid), .k_ready(k_ready), .k_data(k_data), .k_last(k_last),
`endif
`ifdef ECHT_DEC
        .in_valid(d_valid), .in_ready(d_ready), .in_data(d_data), .in_last(d_last), .in_its(d_its),
        .in_merker(d_merker),
`else
        .in_valid(d_valid), .in_ready(d_ready), .in_data(d_data), .in_last(d_last), .in_its(5'd7),
        .in_merker(1'b1),
`endif
        .done(pk_done), .cnt_ok(cnt_ok), .cnt_bad(cnt_bad), .err_len(err_len),
        .wr_valid(wr_valid), .wr_ready(1'b1), .wr_data(wr_data), .wr_last(wr_last)
    );

    // ================================================================== angenommene Aufträge
    reg  [3:0]   j_stufe [0:MAXJ-1];
    reg  [7:0]   j_kenn  [0:MAXJ-1];
    reg  [2:0]   j_maske [0:MAXJ-1];
    integer      nj, ndj, sperre, dec_fehl;

    // Auftragsannahme an der fallenden Flanke (Nachbild ng_rx_slot.job_ready)
    always @(negedge clk) begin
        if (rst) begin
            sj_ready <= 1'b0;
        end else if (sj_ready) begin
            sj_ready <= 1'b0;
        end else if (sj_valid && (sperre == 0)) begin
            sj_ready <= 1'b1;
            j_stufe[nj] = sj_stufe;
            j_kenn[nj]  = sj_kenn;
            j_maske[nj] = sj_maske;
            $fwrite(fd, "SJ %0d %0d %08h %0d %02h %08h %0d %0d\n", nj, cyc, sj_n0, sj_stufe, sj_kenn, sj_dtheta, sj_form,
                    sj_maske);
`ifdef TB_C3
            if (sj_vorw0)
                $fwrite(fd, "SV %0d %0d\n", nj, cyc);
            if (sj_vorw0 && (sj_form != 2'd3))
                $fwrite(fd, "PROT Takt %0d: sj_vorw0 bei einem Auftrag der Form %0d\n", cyc, sj_form);
            if (sj_nref)                                                                          // C4
                $fwrite(fd, "SN %0d %0d %0d\n", nj, cyc, sj_idx);
`endif
            nj = nj + 1;
        end
    end

`ifdef ECHT_DEC
    // ================================================================== C2.14: echter Decoder wie ng_rx_chain.v (u_ngd)
    parameter         KANTEN_DATEI  = "ldpc_kanten.hex";
    parameter         TABELLE_DATEI = "ldpc_tabelle.hex";
    parameter integer LDPC_H        = 8;
    parameter integer SBK_W         = 4160;         // Worte je Dekodierauftrag in +sbk= (größtes E)
    reg  [5:0]   sbk [0:MAXD*SBK_W-1];
    reg  [1023:0] f_sbk;
    wire         rom_ten, rom_ken;
    wire [9:0]   rom_taddr;
    wire [11:0]  rom_kaddr;
    wire [17:0]  rom_tdata, rom_kdata, rom_a_kdata, rom_a_tdata;
    wire         dsb_re;
    wire [12:0]  dsb_idx;
    wire [5:0]   sb_data;
    wire         dec_busy;
    ng_ldpc_rom #(.KANTEN_DATEI(KANTEN_DATEI), .TABELLE_DATEI(TABELLE_DATEI)) u_lrom (
        .clk(clk),
        .a_ken(1'b0), .a_kaddr(12'd0), .a_kdata(rom_a_kdata),
        .a_ten(1'b0), .a_taddr(10'd0), .a_tdata(rom_a_tdata),
        .b_ken(rom_ken), .b_kaddr(rom_kaddr), .b_kdata(rom_kdata),
        .b_ten(rom_ten), .b_taddr(rom_taddr), .b_tdata(rom_tdata)
    );
    ng_ldpc_dec #(.H(LDPC_H), .SB_OFFEN(8)) u_ngd (
        .clk(clk), .rst(rst),
        .job_valid(dj_valid), .job_ready(dj_ready), .job_stufe(dj_stufe), .job_rv(dj_rv),
        .job_neu(dj_neu), .job_platz(dj_platz), .job_maxit(dj_maxit), .job_err(dj_err),
        .sb_re(dsb_re), .sb_idx(dsb_idx), .sb_valid(sb_valid), .sb_data(sb_data),
        .out_valid(d_valid), .out_data(d_data), .out_last(d_last), .out_ready(d_ready),
        .out_its(d_its), .out_merker(d_merker), .busy(dec_busy), .it_puls(),
        .rom_ten(rom_ten), .rom_taddr(rom_taddr), .rom_tdata(rom_tdata),
        .rom_ken(rom_ken), .rom_kaddr(rom_kaddr), .rom_kdata(rom_kdata)
    );
    // Leseseite des Softwertpuffers (Nachbild): Antwort 3 Takte nach sb_re aus der Bank des laufenden Auftrags
    reg  [2:0]   sbp_v;
    reg  [12:0]  sbp_i0, sbp_i1, sbp_i2;
    integer      sb_basis;                          // ndj (Dekodieraufträge) wie im Nachbild oben deklariert
    assign sb_valid = sbp_v[2];
    assign sb_data  = sbk[sb_basis + {19'd0, sbp_i2}];
    always @(posedge clk) begin
        if (rst) begin
            sbp_v    <= 3'd0;
            sbp_i0   <= 13'd0;
            sbp_i1   <= 13'd0;
            sbp_i2   <= 13'd0;
        end else begin
            sbp_v  <= {sbp_v[1:0], dsb_re};
            sbp_i0 <= dsb_idx;
            sbp_i1 <= sbp_i0;
            sbp_i2 <= sbp_i1;
            if (dj_valid && dj_ready) begin
                $fwrite(fd, "DJ %0d %0d %0d %0d %0d %0d %0d\n", ndj, cyc, dj_stufe, dj_rv, dj_neu, dj_platz, dj_maxit);
                sb_basis = ndj * SBK_W;
                ndj      = ndj + 1;
            end
            if (d_valid && d_ready && d_last)
                $fwrite(fd, "DE %0d\n", cyc);
        end
    end
`else
    // ================================================================== Nachbild Decoder
    task automatic dekoder;
        integer k, e, n, b;
        reg     fehl;
        begin
            forever begin
                @(negedge clk);
                if (dj_valid && !rst) begin
                    fehl = (dec_fehl != 0);
                    dec_fehl = 0;
                    dj_ready <= 1'b1;
                    $fwrite(fd, "DJ %0d %0d %0d %0d %0d %0d %0d\n", ndj, cyc, dj_stufe, dj_rv, dj_neu, dj_platz, dj_maxit);
                    b = ndj * 512;
                    ndj = ndj + 1;
                    @(negedge clk);
                    dj_ready <= 1'b0;
                    if (fehl) begin
                        warte(2);
                        dj_err <= 1'b1;
                        @(negedge clk);
                        dj_err <= 1'b0;
                    end else begin
                        e = (dj_stufe <= 4) ? 1040 : ((dj_stufe <= 8) ? 2080 : ((dj_stufe <= 11) ? 3120 : 4160));
                        for (k = 0; k < e; k = k + 1) begin
                            sb_valid <= 1'b1;
                            @(negedge clk);
                        end
                        sb_valid <= 1'b0;
                        n = dec[b][15:0];
                        for (k = 0; k < n; k = k + 1) begin
                            d_valid <= 1'b1;
                            d_data  <= dec[b + 1 + k][7:0];
                            d_last  <= (k == n - 1);
                            while (!d_ready)
                                @(negedge clk);
                            @(negedge clk);
                        end
                        d_valid <= 1'b0;
                        d_last  <= 1'b0;
                    end
                end
            end
        end
    endtask
`endif

    // ================================================================== Mitschrift
    integer    pn, i;
    reg [31:0] pw [0:255];
    reg [23:0] hq_alt;                              // C2: zuletzt mitgeschriebenes ng_harq_st
    always @(posedge clk) begin
        if (rst) begin
            cyc <= 0;
            pn = 0;
            hq_alt <= 24'd0;
        end else begin
            cyc <= cyc + 1;
            if (wr_valid) begin
                pw[pn] = wr_data;
                pn = pn + 1;
                if (wr_last) begin
                    $fwrite(fd, "PKT %0d %0d", cyc, pn);
                    for (i = 0; i < pn; i = i + 1)
                        $fwrite(fd, " %08h", pw[i]);
                    $fwrite(fd, "\n");
                    pn = 0;
                end
            end
            if (err_slot)
                $fwrite(fd, "ES %0d\n", cyc);
            if (r_frei)
                $fwrite(fd, "RF %0d\n", cyc);
`ifndef M2
            if (cnt_verl != 4'd0)
                $fwrite(fd, "CV %0d %0d\n", cyc, cnt_verl);
            if (sr_mess)
                $fwrite(fd, "SR %0d %0d %04h %0d %0d\n", cyc, sr_fehl, sr_frame, sr_sf, sr_maske);
            if (sw_fertig)
                $fwrite(fd, "FERTIG %0d %0d %031h\n", cyc, sw_sf, sw_satz);
            if (sw_dlc_stb)
                $fwrite(fd, "DLC %0d %08h\n", cyc, sw_dlc);
`endif
`ifdef TB_C3
            // C3: nur bei den neuen Ereignissen (die Mitschrift der Szenarien von C1/C2 bleibt Zeile für Zeile gleich)
            if (sr_mess && (sr_form != 2'd1) && !sr_nref)                                         // C4: !sr_nref
                $fwrite(fd, "SF %0d %0d %0d\n", cyc, sr_form, sr_timing);
            if (sr_mess && (sr_form == 2'd0) && !sr_nref)
                $fwrite(fd, "PROT Takt %0d: sr_mess mit sr_form 0\n", cyc);
            if (sr_mess && sr_nref)                                                               // C4
                $fwrite(fd, "SNR %0d %0d %0d %04h %0d\n", cyc, sr_fehl, sr_nutzer, sr_frame, sr_sf);
            if (ev_sond)
                $fwrite(fd, "SO %0d\n", cyc);
            if (ra_stb)
                $fwrite(fd, "RS %0d %08h\n", cyc, ra_n0);
            if (cnt_sb_ok || cnt_sb_bad || cnt_ra_ok || cnt_ra_bad)
                $fwrite(fd, "CB %0d %0d\n", cyc, {cnt_ra_bad, cnt_ra_ok, cnt_sb_bad, cnt_sb_ok});
            if (ev_ra)
                $fwrite(fd, "RA %0d\n", cyc);
`endif
            // C2: Ereignisse (für die Zeit der Meldung KTU), HARQ-Merker bei Änderung, Kombinationspulse
            if (st_valid)
                $fwrite(fd, "EV %0d %03h\n", cyc, st_ent);
`ifdef TB_C2
            if (ng_harq_st != hq_alt)
                $fwrite(fd, "HQ %0d %06h\n", cyc, ng_harq_st);
            hq_alt <= ng_harq_st;
            if (cnt_komb)
                $fwrite(fd, "KB %0d\n", cyc);
`endif
        end
    end

    // ================================================================== Befehlsstrom
    task automatic warte(input integer n);
        integer k;
        begin
            for (k = 0; k < n; k = k + 1)
                @(negedge clk);
        end
    endtask

    task automatic befehle;
        integer c, b, op, j, s, k;
        reg [63:0] w;
        begin
            c = 0;
            forever begin
                b  = c * CW;
                op = cmd[b];
                warte(cmd[b + 1]);
                case (op)
                1: begin
                    st_ent    <= cmd[b + 2][11:0];
                    cur_n     <= cmd[b + 3][31:0];
                    cur_frame <= cmd[b + 4][15:0];
                    cur_sf    <= cmd[b + 5][2:0];
                    cur_rach  <= cmd[b + 6][0];
                    st_valid  <= 1'b1;
                    @(negedge clk);
                    st_valid  <= 1'b0;
                end
                2: begin
                    w = cmd[b + 3];
                    case (cmd[b + 2])
                        0:  rx_en       <= w[0];
                        1:  role_ue     <= w[0];
                        2:  sw_en       <= w[0];
                        3:  ue_u2_akt   <= w[0];
                        4:  lat_rxd0    <= w;
                        5:  lat_rxd1    <= w;
                        6:  ng_ue_id    <= w[17:0];
                        7:  ue_stufe    <= w[3:0];
                        8:  bc_stufe    <= w[3:0];
                        9:  ue_userid   <= w[3:0];
                        10: dth_ue      <= w[31:0];
                        11: lat_assign0 <= w[39:0];
                        12: lat_assign1 <= w[39:0];
                        13: ctx_valid   <= w[15:0];
                        14: ut_tab[w[8:5]] = w[4:0];
                        15: sperre = w[0];
                        16: dec_fehl = 1;
                        17: harq_en     <= w[0];        // C2
                        18: ue_t2_akt   <= w[0];        // C2
                        19: k_slot_r    <= w[1:0];      // C2
                        20: sb_lesen    <= w[0];        // C3
                        21: ue_u1_akt   <= w[0];        // C3
                        22: ra_vorw     <= w[0];        // C3
                        23: lat_sond0   <= w[6:0];      // C4
                        24: lat_sond1   <= w[6:0];      // C4
                        25: ue_sond_akt <= w[0];        // C4
                        26: ng_ue_grp   <= w[4:0];      // C4
                        default: ;
                    endcase
                end
                10: begin                               // C2: NG_HARQ.clr
                    harq_clr <= 1'b1;
                    @(negedge clk);
                    harq_clr <= 1'b0;
                end
                11: begin                               // C3: Softwerte eines Blocks (Form 2/3)
                    j = cmd[b + 2];
                    s = cmd[b + 3];
                    sw_start <= 1'b1;
                    sw_maske <= j_maske[j];
                    @(negedge clk);
                    sw_start <= 1'b0;
                    for (k = 0; k < cmd[b + 4]; k = k + 1) begin
                        w = swbmem[s * 720 + k];
                        sw_w_en   <= 1'b1;
                        sw_w_addr <= w[18:6];
                        sw_w_data <= w[5:0];
                        @(negedge clk);
                    end
                    sw_w_en <= 1'b0;
                    sw_ende <= 1'b1;
                    @(negedge clk);
                    sw_ende <= 1'b0;
                end
                12: begin                               // C3: RA-Akquisition von ng_slotctl
                    ra_n0     <= cmd[b + 2][31:0];
                    ra_frame  <= cmd[b + 3][15:0];
                    ra_timing <= cmd[b + 4][15:0];
                    ra_cfo    <= cmd[b + 5][31:0];
                    ra_stb    <= 1'b1;
                    @(negedge clk);
                    ra_stb    <= 1'b0;
                end
                3: begin
                    j = cmd[b + 2];
                    mess_kenn   <= j_kenn[j];
                    mess_fehl   <= cmd[b + 3][1:0];
                    mess_dtheta <= cmd[b + 4][31:0];
                    mess_tau8   <= cmd[b + 5][8:0];
                    mess_pg     <= cmd[b + 6][39:0];
                    mess_pu     <= cmd[b + 7][39:0];
                    mess_e_hi   <= 16'h0101 * (j + 1);
                    mess_valid  <= 1'b1;
                    @(negedge clk);
                    mess_valid  <= 1'b0;
                    mess_dtheta <= 32'hDEAD_BEEF;
                    mess_kenn   <= 8'hEE;
                end
                4: begin
                    j = cmd[b + 2];
                    s = cmd[b + 3];
                    sw_start <= 1'b1;
                    sw_maske <= j_maske[j];
                    @(negedge clk);
                    sw_start <= 1'b0;
                    for (k = 0; k < 240; k = k + 1) begin
                        w = swmem[s * 240 + k];
                        sw_w_en   <= 1'b1;
                        sw_w_addr <= w[18:6];
                        sw_w_data <= w[5:0];
                        @(negedge clk);
                    end
                    sw_w_en <= 1'b0;
                    sw_ende <= 1'b1;
                    @(negedge clk);
                    sw_ende <= 1'b0;
                end
                5: begin
                    j = cmd[b + 2];
                    r_valid <= 1'b1;
                    r_stufe <= j_stufe[j];
                    r_kenn  <= j_kenn[j];
                    @(negedge clk);
                    while (!r_frei)
                        @(negedge clk);
                    r_valid <= 1'b0;
                end
                6: begin
                    ue_dlc_job <= 1'b1;
                    @(negedge clk);
                    ue_dlc_job <= 1'b0;
                    if (cmd[b + 3] != 64'd0) begin
                        warte(cmd[b + 3]);
                        ue_dl_asg  <= cmd[b + 2][7:0];
                        ue_dlc_stb <= 1'b1;
                        @(negedge clk);
                        ue_dlc_stb <= 1'b0;
                    end
                end
                9: begin
                    ue_dl_asg  <= cmd[b + 2][7:0];
                    ue_dlc_stb <= 1'b1;
                    @(negedge clk);
                    ue_dlc_stb <= 1'b0;
                end
                7: begin
                    sj_err <= 1'b1;
                    @(negedge clk);
                    sj_err <= 1'b0;
                end
                8: begin
                    ue_acq <= 1'b1;
                    @(negedge clk);
                    ue_acq <= 1'b0;
                end
                default: begin
                    warte(cmd[b + 4]);
                    $fwrite(fd, "ENDE %0d\n", cyc);
                    $fclose(fd);
                    $finish;
                end
                endcase
                c = c + 1;
            end
        end
    endtask

    integer maxtakte;
    always @(negedge clk) begin
        if (cyc >= maxtakte) begin
            $fwrite(fd, "ZEITGRENZE %0d\n", cyc);
            $fclose(fd);
            $finish;
        end
    end

    initial begin
        if (!$value$plusargs("cmd=%s", f_cmd))   f_cmd  = "cmd.hex";
        if (!$value$plusargs("soft=%s", f_soft)) f_soft = "soft.hex";
        if (!$value$plusargs("dec=%s", f_dec))   f_dec  = "dec.hex";
        if (!$value$plusargs("aus=%s", f_aus))   f_aus  = "aus.txt";
        if (!$value$plusargs("maxtakte=%d", maxtakte)) maxtakte = 2000000;
        $readmemh(f_cmd, cmd);
        $readmemh(f_soft, swmem);
        $readmemh(f_dec, dec);
        fd = $fopen(f_aus, "w");
        for (i = 0; i < 16; i = i + 1)
            ut_tab[i] = 5'd0;
        nj = 0; ndj = 0; sperre = 0; dec_fehl = 0; cyc = 0;
        rx_en = 1'b0; role_ue = 1'b0; sw_en = 1'b0; ue_u2_akt = 1'b0; ue_userid = 4'd0; ue_stufe = 4'd0;
        bc_stufe = 4'd0; dth_ue = 32'd0; st_valid = 1'b0; st_ent = 12'd0; cur_n = 32'd0; cur_frame = 16'd0;
        cur_sf = 3'd0; cur_rach = 1'b0; ue_acq = 1'b0; ue_dlc_job = 1'b0; ue_dlc_stb = 1'b0; ue_dl_asg = 8'd0;
        lat_assign0 = 40'd0; lat_assign1 = 40'd0; ctx_valid = 16'd0; lat_rxd0 = 64'hF000_F000_F000_F000;
        lat_rxd1 = 64'hF000_F000_F000_F000; ng_ue_id = 18'd0;
        harq_en = 1'b0; ue_t2_akt = 1'b0; harq_clr = 1'b0; k_slot_r = 2'd0;            // C2: Stand C1
        sb_lesen = 1'b0; ue_u1_akt = 1'b0; ra_vorw = 1'b0; ra_stb = 1'b0; ra_n0 = 32'd0; ra_cfo = 32'd0;   // C3: Ruhewerte
        ra_frame = 16'd0; ra_timing = 16'd0;                                            // C3: der Stufe 1
        lat_sond0 = 7'd0; lat_sond1 = 7'd0; ue_sond_akt = 1'b0; ng_ue_grp = 5'd0;       // C4: Ruhewerte
`ifdef TB_C3
        if (!$value$plusargs("softb=%s", f_softb)) f_softb = "softb.hex";
        $readmemh(f_softb, swbmem);
`endif
        sj_err = 1'b0; mess_valid = 1'b0; mess_kenn = 8'd0; mess_tau8 = 9'd0; mess_dtheta = 32'd0; mess_pg = 40'd0;
        mess_pu = 40'd0; mess_e_hi = 16'd0; mess_fehl = 2'd0; r_valid = 1'b0; r_stufe = 4'd0; r_kenn = 8'd0;
        sw_start = 1'b0; sw_maske = 3'd0; sw_w_en = 1'b0; sw_w_addr = 13'd0; sw_w_data = 6'd0; sw_ende = 1'b0;
`ifdef ECHT_DEC
        if (!$value$plusargs("sbk=%s", f_sbk)) f_sbk = "sbk.hex";                     // C2.14
        $readmemh(f_sbk, sbk);
        sb_basis = 0;
`else
        sb_valid = 1'b0; dj_ready = 1'b0; dj_err = 1'b0; d_valid = 1'b0; d_last = 1'b0; d_data = 8'd0;
`endif
`ifdef C1A
        x_job_valid = 1'b0; x_job_punct = 1'b0; x_sb_valid = 1'b0; x_rom_en = 1'b0; x_out_ready = 1'b1;
        x_job_nsteps = 12'd0; x_rom_i = 12'd0; x_sb_data = 8'd0; x_rom_mcs = 3'd0;
`endif
        rst = 1'b1;
        warte(5);
        rst = 1'b0;
        warte(5);
`ifdef ECHT_DEC
        befehle;                                    // C2.14: der Decoder läuft als Modul (u_ngd)
`else
        fork
            befehle;
            dekoder;
        join
`endif
    end
endmodule

`default_nettype wire
