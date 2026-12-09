// ng_axil_regs.v - AXI4-Lite-Naht PS/PL von HNAP-NG: Register, TXMEM, USERTAB, Fensterbus
//                  (Kopie von fpga/rtl/hnap_axil_regs.v, AP-31; Aenderungen mit "// NG:" markiert)
//
// NG: vollstaendige Registerkarte nach ng/rtl/ng_regs.yaml (ng/fpga/einbau_plan.md §1.5), auch die Felder, die erst
// NG: der NG-Empfang braucht (UE_ID.stufe_dl, USERTAB.ul_stufe, NG_CFG.bc_stufe):
// NG:   UE_ID 0x080      [11:8] stufe_dl (war [10:8] mcs_dl)             -> ue_id[11:0]
// NG:   TX_DESC0/1       je Slot ein Byte {valid, stufe[3:0], rv[1:0], 0} (war {valid, mcs[2:0], 4'b0}); Bit 0 liest 0
// NG:   USERTAB          [0] valid, [4:1] ul_stufe, [5] ctx_valid (ng_usertab) -> ut_stufe[3:0]
// NG:   NG_CFG 0x150     neu, rw, Reset 0: [3:0] bc_stufe, [8] win_en, [9] txlp_en -> ng_cfg[9:0]
// NG:   VERSION          Vorgabe 0x0002_0000; FEATURES bleibt Parameter (ng_core setzt Bit 5 = NG)
// NG: Alles andere (AXI-Automat, Sendeprotokoll, Zaehler, IRQ) ist unveraendert.
//
// C1: Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §3; Signale, Formate und Zeitverhalten: ng/fpga/c1_naht.md);
// C1: Aenderungen mit "// C1:" markiert. Mit NG_CFG.sw_en = 0 und unbeschriebenen neuen Registern verhaelt sich das
// C1: Modul wie im Stand M2: die neuen Register sind Speicher, Latches und Zaehler neben dem Bestand.
// C1:   VERSION          Vorgabe 0x0003_0000 (FEATURES Bit 7 = Steuerworte setzt ng_core)
// C1:   NG_CFG 0x150     + [4] sw_en, [5] harq_en, [6] ton_en (5, 6 fuer C2 reserviert)  -> ng_cfg[9:0] (Breite bleibt)
// C1:   CNT_SW_TREFFER, CNT_SW_LEER, CNT_VERLOREN_FENSTER/_STAU/_AUFTRAG/_DEKODER 0x180-0x194  <- cnt_ng[5:0]
// C1:                    (je Puls + 1; 0x198 und 0x19C lesen 0, frei fuer C2)
// C1:   RX_DESC<p>_LO/HI 0x1A0-0x1AC (BS), Reset 0xF000_F000  -> lat_rxd<p>[63:0] = {HI, LO}
// C1:   SW_TAB<p> 0x1B0/0x1B4 (BS)  -> lat_sw<p>[18:0] = {ring_l[6:0], valid2, kand2, valid1, kand1, valid0, kand0}
// C1:   NG_UE_ID 0x1E4 (UE)  -> ng_ue_id[17:0] = {bc, associated, ek[15:0]}
// C1:   NG_KTX 0x1E8 (UE): lesen = ktx_dtheta (Kontextregister in ng_rx_chain); schreiben = Puls ng_ktx_wr mit
// C1:                    ng_ktx_wdata (nicht geschriebene Bytes = ktx_dtheta; ohne geschriebenes Byte kein Puls)
// C1:   NG_KTX_ST 0x1EC (UE): lesen [3:0] = ktx_n; [8] = 1 schreiben (WSTRB[1]) = Puls ng_ktx_clr
// C1: Latch (wie ASSIGNp): bei lat_stb mit lat_mask[4] und Paritaet p wird lat_sw<p> <= SW_TABp und
// C1:   lat_rxd<p> <= {RX_DESCp_HI, RX_DESCp_LO}, wenn pending[p] = 1, sonst lat_sw<p> <= 0 und lat_rxd<p> <= "kein
// C1:   Empfang" (Stufe 15 in allen vier Schlitzen). SW_TABp.valid0...2 werden beim Latch geloescht (ein Steuerwort
// C1:   wird nie zweimal gesendet), ebenso bei einem verworfenen COMMIT[p]; RX_DESCp bleibt stehen.
// C1: IRQ_STATUS[2] haengt unveraendert an ue_dlctrl_stb. Bei sw_en = 1 legt ng_core dort (und an ue_dlctrl) die
// C1:   Ausgaenge des Steuerwort-Empfangs an (ng_sw_rx: ein Puls je Unterrahmen, nach dem Paket Typ 10); damit
// C1:   bleiben auch das Commit-Fenster (open_stb/open_par) und ng_tx_ctl unveraendert.
// C1: FESTLEGUNGEN ueber den Plan hinaus: Reset und Leerwert von RX_DESC/lat_rxd = Stufe 15; valid-Loeschung von
// C1:   SW_TAB auch bei verworfenem COMMIT; NG_UE_ID ohne Gruppenfelder (C4); Schreibweise von NG_KTX (oben).
//
// C2: Stufe C, Meilenstein C2 (ng/fpga/einbau_plan_c.md §3, §5.2 Zeile C2.5; Signale und Register: ng/fpga/c2_naht.md
// C2: §1 Nr. 6, §6); Aenderungen mit "// C2:" markiert, nur ergaenzt. Mit harq_en = ton_en = 0 und unbeschriebenen
// C2: neuen Registern verhaelt sich das Modul wie im Stand C1 (die Ausgaenge ue_ton, ng_ton, ng_harq_clr wirken nur
// C2: zusammen mit diesen Schaltern):
// C2:   VERSION          Vorgabe 0x0004_0000 (FEATURES Bit 8 = Toene/HARQ setzt ng_core)
// C2:   CNT_TON 0x198, CNT_HARQ_KOMB 0x19C  <- cnt_ng[7:6] (cnt_ng jetzt 8 bit; vorher lasen beide Adressen 0)
// C2:   UE_TON 0x1E0 (UE), rw, Schreibmaske 0x0000_3F33  -> ue_ton[9:0] = {srton[5:0], qart[1:0], sr_t1, sr}
// C2:                    = {UE_TON[13:8], [5:4], [1], [0]}; lesen [29:16] = ue_ton_st[13:0] = {t1_sr, t1_q[3:0],
// C2:                    t2_sr, t2_q[7:0]}; [0] sr loescht der Puls ue_sr_done
// C2:   NG_TON 0x1F0 (BS), rw, Reset 0x003C_2480, Maske 0x00FF_FFFF  -> ng_ton[23:0] = {xm, xn, c16}
// C2:     (Vorgabe nach der Messung C2.2, ng/sim/ergebnis/ton_c2.txt Teil H; nachgezogen in C2.11, vorher 0x003C_2A71)
// C2:   NG_HARQ 0x1F4 (UE): lesen [23:0] = ng_harq_st = {gilt[7:0], bekannt[7:0], ndi[7:0]}; [31] = 1 schreiben
// C2:                    (WSTRB[3]) = Puls ng_harq_clr, liest 0
// C2: FESTLEGUNGEN ueber Plan und Naht hinaus: ue_sr_done gegen einen Schreibzugriff im selben Takt - der Zugriff
// C2:   gewinnt nur fuer die Bytes, die er schreibt (ohne WSTRB[0] bleibt die Loeschung von sr stehen; Muster der
// C2:   Naht "ein Schreibzugriff im selben Takt gewinnt", bytegenau wie wm()); NG_HARQ.clr braucht WSTRB[3].
//
// C3: Stufe C, Meilenstein C3 (ng/fpga/einbau_plan_c.md §5.3 Zeile C3.5; Ports und Register: ng/fpga/c3_naht.md §1 Nr. 8,
// C3: §7, §9); Änderungen mit "// C3:" markiert. Nur angelegt und ergänzt - nichts umbenannt, verschoben oder entfernt
// C3: (das kommt erst mit Stufe 3, C3.19). Mit unbeschriebenen neuen Feldern (sb_valid = sb_l = sb_lesen = 0) und den
// C3: neuen Eingängen auf 0 verhält sich das Modul an allen bisherigen Ausgängen wie im Stand C2; neu sind:
// C3:   VERSION          Vorgabe 0x0005_0000 (FEATURES Bit 10 = c3 setzt ng_core: 0x5BF / 0x5A3 in Stufe 1 und 2)
// C3:   SYNC_CFO_ROH 0x148 (ro) <- sync_cfo_roh[31:0]: Frequenzwort der letzten Akquisition, auch einer verworfenen
// C3:   NG_SYNC 0x154 (rw), Reset 0x0001_0410, gespeichert 0x0001_3F1F  -> ng_sync[11:0] = {ra_vorw, fenster[5:0],
// C3:                    halt[4:0]} = {NG_SYNC[16], [13:8], [4:0]}; [31] = 1 schreiben (WSTRB[3]) = Puls ng_sync_neu,
// C3:                    liest 0 (Schreibmaske der Naht 0x8001_3F1F, Lesemaske 0x0001_3F1F)
// C3:   SYNC_ST 0x158 (ro) <- sync_st[26:0] = {letzte[2:0], dt_abgel[7:0], dt[7:0], zustand[2:0], frei[4:0]}
// C3:   CNT_SYNC_FREI, _ABGEL, _VERLUST, _DET, _S1FEHL 0x15C ... 0x16C  <- cnt_sy[4:0] (je Puls + 1)
// C3:   SW_TAB<p> + [12] sb_valid (rwlc), [31:24] sb_l; Schreibmaske 0xFF7F_1FFF  -> lat_sw<p>[27:0] = {sb_l[7:0],
// C3:                    sb_valid, ring_l[6:0], Einträge[11:0]} = SW_TABp[31:24], [12], [22:16], [11:0] (Bits [18:0]
// C3:                    wie bisher; war [18:0])
// C3:   NG_UE_ID 0x1E4 + [18] sb_lesen, Maske 0x0007_FFFF  -> ng_ue_id[18:0] (war [17:0])
// C3: FESTLEGUNGEN über Plan und Naht hinaus: NG_SYNC.neu braucht WSTRB[3] (wie NG_HARQ.clr); ng_sync_neu ist wie
// C3:   ng_harq_clr ein Takt lang 1, einen Takt nach dem Schreibzugriff. sb_valid löscht die PL bei jedem Latch mit
// C3:   lat_mask[4] und bei einem verworfenen COMMIT[p] wie valid<k> (Hardware vor Software im selben Takt); "wirkt nur
// C3:   in SF0" entscheidet der Sender (ng_tx_ctl). Die Zählerbank 0x15C ... 0x16C hat 8 Plätze (wie 0x180 ... 0x19C),
// C3:   die Plätze 5 ... 7 bleiben 0 und sind nicht adressierbar.
// C3: Ruhewerte im Zusammenbau, solange ng_slotctl fehlt (Stufe 1, C3.15): sync_st = 27'd0, sync_cfo_roh = 32'd0,
// C3:   cnt_sy = 5'd0; ng_sync und ng_sync_neu dürfen offen bleiben. Ab Stufe 2 (C3.17) kommen sie von ng_rx_chain.
// C4 (ng/fpga/c4_naht.md §1, §6, §7 Nr. 4; Paket C4.10): nur ergänzt. Mit unbeschriebenen neuen Feldern und den neuen
// C4: Eingängen auf 0 verhält sich das Modul an allen bisherigen Ausgängen wie im Stand C3; neu sind:
// C4:   VERSION          Vorgabe 0x0006_0000 (FEATURES Bit 9 = stell setzt ng_core: 0x79B / 0x783)
// C4:   CNT_SOND 0x0F0, CNT_KTX_NEU 0x0F4  <- cnt_c4[1:0] (je Puls + 1)
// C4:   NG_KTX_CFG 0x14C (rw), Reset 0x0000_0020, Maske 0x0000_0F37  -> ng_ktx_cfg[11:0]
// C4:   NG_TA 0x170: [15:0] soll (rw) -> ng_ta_soll; [31:16] ist (ro) <- ng_ta_ist
// C4:   NG_PEGEL 0x174: [6:0] soll (rw) -> ng_pegel_soll; [22:16] ist (ro) <- ng_pegel_ist
// C4:   NG_FREQ 0x178 reserviert, liest 0 (Vorgabezweig)
// C4:   NG_STELL_AB 0x17C: [2:0] sf, [18:3] frame, [31] scharf (rwhc: stell_done löscht), [30] wirksam (ro) <-
// C4:                    stell_wirksam -> ng_stell_ab[19:0] = {scharf, frame, sf}; Schreiben = Puls ng_stell_wr
// C4:   TIMING_ADVANCE 0x070: Schreiben setzt NG_TA.soll = {ta, 3'd0}, löscht scharf und gibt den Puls ta_alt_wr
// C4:   NG_MITTEL_LO/HI 0x1B8/0x1BC (rw) -> ng_mittel[63:0] = {HI, LO}
// C4:   RX_SOND 0x1C0 (rw, Maske 0x0000_BFBF): je Parität p {valid (rwlc), nutzer[5:0]} in [8p+7:8p]; Latch mit
// C4:                    lat_mask[4] -> lat_sond<p>[6:0] = {valid, nutzer} (ohne pending 0); valid wird beim Latch und
// C4:                    bei verworfenem COMMIT[p] gelöscht (wie SW_TAB.valid<k>)
// C4:   UE_TON + [2] sond (rwhc, ue_sond_done löscht), [30] sond_st (ro) <- ue_sond_st; Maske 0x0000_3F37
// C4:                    -> ue_ton[10:0] = {sond, srton, qart, sr_t1, sr}
// C4:   NG_UE_ID + [23:20] gruppe, [24] g_gilt; Maske 0x01F7_FFFF -> ng_ue_id[24:0]
// C4:   NG_KTX_ST: [3:0] n (ro), [7:4] m (ro) <- ktx_m, [8] clr, [9] hg_neu, [10] alle (wp, je WSTRB[1]; Pulse
// C4:                    ng_ktx_clr, ng_ktx_hg_neu, ng_ktx_alle), [21:16] idx (rw) -> ng_ktx_idx, [27:22] idx_akt (ro)
// C4: FESTLEGUNGEN über die Naht hinaus: die Pulse ng_stell_wr und ta_alt_wr (und mit ihnen NG_TA.soll und das Löschen
// C4:   von scharf) gibt es nur bei einem Schreibzugriff mit mindestens einem WSTRB-Bit (wie ng_ktx_wr). stell_done
// C4:   und ue_sond_done gegen einen Schreibzugriff im selben Takt: wie ue_sr_done (der Zugriff gewinnt nur für die
// C4:   Bytes, die er schreibt).
//
// Adressraum ARCH §8.1 (18 bit, Wortzugriff); Register ARCH §8.2; maschinenlesbare
// Tabelle ng/rtl/ng_regs.yaml (daraus fpga_ng/sw/hnap_regs.h und die Soll-Werte von tb/ap31).      // NG: Datei
// Festlegungen ueber ARCH hinaus: docs/abweichungen/ap31.md.
//
// AXI4-Lite-Slave: AW und W werden getrennt gelatcht (Reihenfolge beliebig), ein
// Zugriff nach dem anderen, Lesen und Schreiben wechseln sich bei Gleichstand ab.
// WSTRB wird beachtet. Antwort immer OKAY, ausser SLVERR bei Zeitueberschreitung des
// Fensterbusses. Nicht belegte Adressen im REG-Fenster: lesen 0, Schreiben wirkungslos.
//
// Fenster:  REG 0x00000 (intern)      TXMEM 0x02000 (hnap_txmem, intern)
//           USERTAB 0x03000 (hnap_usertab, intern)
//           alle uebrigen (SYMTAB, CTX, FEC_IN, FEC_OUT, RXRING, TXRING) ueber den
//           Fensterbus xb_*: xb_req steht mit xb_we/xb_addr (= Adresse[17:2])/xb_wdata/
//           xb_wstrb, bis xb_ack (ein Takt, mit xb_rdata) kommt; ohne xb_ack nach
//           XB_TIMEOUT Takten: SLVERR, Lesedaten 0.
//
// W1C (IRQ_STATUS, ERR_STATUS): Hardware-Setzen hat Vorrang vor dem Loeschen im selben
// Takt (hnap_irq). IRQ_STATUS.rxq_ne ist eine Pegelquelle (rxq_level != 0), alle anderen
// Quellen sind Ein-Takt-Pulse. IRQ_STATUS.err pulst bei jedem neu gemeldeten Fehler.
//
// Sendeprotokoll (ARCH §2.3, §8.4):
//   SCHED_SNAP <= tb_tx bei sf_tick (haelt bis zum naechsten sf_tick).
//   Commit-Fenster je Paritaet p: oeffnet bei sf_tick fuer p = ~tb_tx[16]
//   (role_tx = 0, BS: Ziel ist der naechste Subframe) bzw. bei ue_dlctrl_stb fuer
//   p = ue_dlctrl[24] (role_tx = 1, UE); schliesst beim Latch-Punkt mit lat_last.
//   COMMIT[p] bei offenem Fenster setzt pending[p]. COMMIT[p] bei geschlossenem Fenster
//   (oder im Takt des Latch-Punkts) wird verworfen: late_commit, CNT_COMMIT_DROP, die
//   valid-Bits von TX_DESCp (und UE_ULCTRL dieser Paritaet) werden geloescht; die
//   gelatchten Ausgaben bleiben unveraendert.
//   Latch-Punkt (lat_stb, Paritaet lat_par, lat_mask): fuer jedes Maskenbit wird der
//   Schattenwert uebernommen, wenn pending[lat_par] = 1, sonst 0:
//       lat_mask[3:0]  Deskriptor-Byte des Slots 0..3 -> lat_desc<p>; valid im Schatten
//                      wird geloescht (ein Slot wird nie zweimal gesendet)
//       lat_mask[4]    ASSIGNp -> lat_assign<p> ({HI[7:0], LO[31:0]})
//                      C1: dazu SW_TABp -> lat_sw<p> (valid0...2 im Schatten werden geloescht) und
//                      {RX_DESCp_HI, RX_DESCp_LO} -> lat_rxd<p> (ohne pending: Stufe 15 = kein Empfang)
//       lat_mask[5]    UE_ULCTRL -> lat_ulctrl, nur wenn dessen parity = lat_par und
//                      slot = lat_ucslot; valid im Schatten wird geloescht
//   Fehlt pending und ist lat_need = 1: late_commit, CNT_LATE, IRQ LATE.
//   lat_last = 1 loescht pending[lat_par] und schliesst das Fenster.
// C3: STUFE 3 „Abbau“ (C3.19, c3_naht.md §9): entfallen sind UE_ID 0x080, BS_SYNCINFO 0x088, UE_SYNCINFO 0x08C,
// C3: ASSIGN0/1_LO/HI 0x090 … 0x09C, UE_ULCTRL 0x0A8, UE_DLCTRL_RAW0/1 0x0B8/0x0BC, CTX_CMD 0x0C0,
// C3: FEC_JOB 0x0D8, CNT_CRC_OK_CTRL/_BAD_CTRL 0x108/0x10C, CNT_VIT_QMAX 0x13C und das Fenster USERTAB (ng_usertab):
// C3: Lesen liefert 0, Schreiben wirkt nicht, kein Busfehler; die Adressen werden nicht neu vergeben. Damit entfallen
// C3: lat_mask[4] -> lat_assign<p>, lat_mask[5] (ULCTRL, lat_ucslot), der IRQ FEC_DONE (Bit 8 bleibt 0) und die Ports
// C3: ctx_valid, ut_*, ue_id, bs_syncinfo, fec_job, fec_start, ctx_cmd*, lat_assign0/1, lat_ulctrl, lat_ucslot,
// C3: ue_syncinfo, ue_dlctrl_raw0/1, fec_done, fec_crc_ok, vit_qlevel. 0x084 heißt UE_RA: [6:0] ring_l, [16] send
// C3: (das PL löscht es mit ue_ra_done), [15:7] lesen 0 (Schreibmaske 0x0001_007F). Das Fenster USERTAB geht jetzt wie die
// C3: übrigen Lücken auf den Fensterbus (ng_core: lesen 0).
// C3: ABWEICHUNG von der Naht §9: UE_DLCTRL 0x0B4 bleibt (RO, Quelle ng_sw_rx), weil die Andockschicht des UE daraus
// C3: im Interrupt des Steuerbereichs sf liest (fpga_ng/sw/phy_ng_ue.c ue_steuer).
`timescale 1ns/1ps
`default_nettype none

module ng_axil_regs #(                              // NG: Modulname
    parameter [31:0] VERSION    = 32'h0006_0000,    // NG: war 32'h0001_0000; C1: war 32'h0002_0000; C2: war 32'h0003_0000; C3: war 32'h0004_0000; C4: war 32'h0005_0000
    parameter [31:0] FEATURES   = 32'h0000_0000,
    parameter [7:0]  XB_TIMEOUT = 8'd255
) (
    input  wire        clk,
    input  wire        rst,                 // synchron, aktiv 1

    // ---- AXI4-Lite -----------------------------------------------------------
    input  wire [17:0] s_axi_awaddr,
    input  wire        s_axi_awvalid,
    output wire        s_axi_awready,
    input  wire [31:0] s_axi_wdata,
    input  wire [3:0]  s_axi_wstrb,
    input  wire        s_axi_wvalid,
    output wire        s_axi_wready,
    output reg  [1:0]  s_axi_bresp,
    output reg         s_axi_bvalid,
    input  wire        s_axi_bready,
    input  wire [17:0] s_axi_araddr,
    input  wire        s_axi_arvalid,
    output wire        s_axi_arready,
    output reg  [31:0] s_axi_rdata,
    output reg  [1:0]  s_axi_rresp,
    output reg         s_axi_rvalid,
    input  wire        s_axi_rready,

    output wire        irq_o,

    // ---- Fensterbus (SYMTAB, CTX, FEC_IN, FEC_OUT, RXRING, TXRING) -----------
    output wire        xb_req,
    output wire        xb_we,
    output wire [15:0] xb_addr,             // AXI-Adresse[17:2]
    output wire [31:0] xb_wdata,
    output wire [3:0]  xb_wstrb,
    input  wire        xb_ack,
    input  wire [31:0] xb_rdata,

    // ---- RXQ-Leseseite (hnap_rxq) --------------------------------------------
    input  wire [12:0] rxq_level,
    input  wire [31:0] rxq_rdata,
    output wire        rxq_pop,
    input  wire        rxq_ovf,             // Puls je verworfenem Paket

    // ---- TXMEM Port B (Sendekette) -------------------------------------------
    input  wire        txm_en,
    input  wire        txm_par,
    input  wire [1:0]  txm_slot,
    input  wire [8:0]  txm_idx,
    output wire        txm_valid,
    output wire [7:0]  txm_byte,

    // ---- USERTAB ---------------------------------------------------------------

    // ---- Konfiguration (Feldlagen: ng_regs.yaml) -----------------------------
    output wire [11:0] ctrl,
    output wire [1:0]  role,
    output wire [8:0]  compat,
    output wire [4:0]  rxsel,
    output wire [11:0] loop_delay,
    output wire [31:0] loop_cfo,
    output wire [15:0] loop_gain,
    output wire [12:0] rate_shift,
    output wire [15:0] rx_offset_smp,
    output wire [15:0] ul_offset_smp,
    output wire [12:0] timing_advance,
    output wire [28:0] sched,
    output wire [26:0] ptt_cfg,
    output wire [31:0] sync_thr,
    output wire [16:0] ue_rach,             // UE_RA (C3 Stufe 3): [16] send steht bis ue_ra_done, [6:0] ring_l, [15:7] 0
    output wire [4:0]  ring_ctrl,
    output wire [7:0]  trace_sel,
    output wire [9:0]  ng_cfg,              // NG: NG_CFG: [3:0] bc_stufe, [8] win_en, [9] txlp_en; C1: [4] sw_en, [5] harq_en, [6] ton_en
    output wire [24:0] ng_ue_id,            // C1: NG_UE_ID: [15:0] ek, [16] associated, [17] bc; C3: [18] sb_lesen; C4: [23:20] gruppe, [24] g_gilt
    output wire [10:0] ue_ton,              // C2: UE_TON: {srton[5:0], qart[1:0], sr_t1, sr}; C4: + [10] sond
    output wire [23:0] ng_ton,              // C2: NG_TON: {xm[7:0], xn[7:0], c16[7:0]}
    output wire [11:0] ng_sync,             // C3: NG_SYNC: {ra_vorw, fenster[5:0], halt[4:0]} = {[16], [13:8], [4:0]}
    output wire [11:0] ng_ktx_cfg,          // C4: NG_KTX_CFG[11:0]: [0] mitteln, [1] ktx_bs, [2] pu_mitte, [5:4] sh_max, [11:8] tau_sprung
    output wire [63:0] ng_mittel,           // C4: {NG_MITTEL_HI, NG_MITTEL_LO}
    output wire [15:0] ng_ta_soll,          // C4: NG_TA[15:0]
    output wire [6:0]  ng_pegel_soll,       // C4: NG_PEGEL[6:0]
    output wire [19:0] ng_stell_ab,         // C4: {scharf, frame[15:0], sf[2:0]} = NG_STELL_AB[31], [18:3], [2:0]
    output wire [5:0]  ng_ktx_idx,          // C4: NG_KTX_ST[21:16]

    // ---- Schreib-Pulse ---------------------------------------------------------
    output reg         tb_set_epoch_stb,
    output wire [47:0] tb_set_epoch,
    output reg         ng_ktx_wr,           // C1: Puls: NG_KTX geschrieben, ng_ktx_wdata gilt (und steht bis zum naechsten Schreiben)
    output reg  [31:0] ng_ktx_wdata,        // C1: neuer Wert des Kontexts (s32)
    output reg         ng_ktx_clr,          // C1: Puls: NG_KTX_ST[8] = 1 geschrieben (Kontext n = 0)
    output reg         ng_harq_clr,         // C2: Puls: NG_HARQ[31] = 1 geschrieben (alle DL-Prozesse unbekannt)
    output reg         ng_sync_neu,         // C3: Puls: NG_SYNC[31] = 1 geschrieben (WSTRB[3]): freie Neusuche am UE
    output reg         ng_stell_wr,         // C4: Puls: NG_STELL_AB geschrieben
    output reg         ta_alt_wr,           // C4: Puls: TIMING_ADVANCE geschrieben
    output reg         ng_ktx_hg_neu,       // C4: Puls: NG_KTX_ST[9] = 1 geschrieben (WSTRB[1])
    output reg         ng_ktx_alle,         // C4: Puls: NG_KTX_ST[10] = 1 geschrieben (WSTRB[1])

    // ---- Sendeprotokoll ---------------------------------------------------------
    input  wire        sf_tick,
    input  wire        lat_stb,
    input  wire        lat_par,
    input  wire [5:0]  lat_mask,
    input  wire        lat_last,
    input  wire        lat_need,
    output wire [31:0] lat_desc0,
    output wire [31:0] lat_desc1,
    output wire [27:0] lat_sw0,             // C1: gelatchtes SW_TAB0: [18:12] ring_l, [4k+3] valid<k>, [4k+2:4k] kand<k>
                                            // C3: [27:20] sb_l, [19] sb_valid (war [18:0])
    output wire [27:0] lat_sw1,             // C1; C3: 28 bit
    output wire [63:0] lat_rxd0,            // C1: gelatchtes {RX_DESC0_HI, RX_DESC0_LO}: Schlitz s in [16s+15:16s]
    output wire [63:0] lat_rxd1,            // C1
    output wire [6:0]  lat_sond0,           // C4: gelatchtes RX_SOND[7:0] ohne Bit 6: {valid, nutzer[5:0]}
    output wire [6:0]  lat_sond1,           // C4: gelatchtes RX_SOND[15:8] ohne Bit 14
    output wire [1:0]  commit_pending,
    output wire [1:0]  commit_open,
    input  wire        ue_ra_done,          // Puls: Anfrage uebernommen, loescht UE_RA.send
    input  wire        ue_sr_done,          // C2: Puls: SR in ein Tonsymbol aufgenommen, loescht UE_TON.sr
    input  wire        ue_sond_done,        // C4: Puls: Sondiersymbol übernommen, löscht UE_TON.sond
    input  wire        stell_done,          // C4: Puls: Stellauftrag übernommen, löscht NG_STELL_AB.scharf

    // ---- Zustand (RO) ------------------------------------------------------------
    input  wire        st_lclk_alive,
    input  wire        st_synced,
    input  wire        st_synced_once,
    input  wire        st_timebase_lost,
    input  wire        st_ptt,
    input  wire [7:0]  st_sync_state,
    input  wire [7:0]  st_s1_tries,
    input  wire [31:0] tb_tx,               // {frame[11:0], 1'b0, sf, 2'b0, sym, 1'b0, smp}
    input  wire [31:0] tb_rx,
    input  wire [47:0] t_abs,
    input  wire [31:0] ue_dlctrl,
    input  wire        ue_dlctrl_stb,       // Puls: neues DLCTRL dekodiert (ue_dlctrl gueltig)
    input  wire [31:0] ring_wptr,
    input  wire [31:0] sync_cfo,
    input  wire [37:0] sync_e,              // Fensterenergie E (u38); Register = E[37:6]
    input  wire [31:0] sync_t,
    input  wire [31:0] lat_loop,
    input  wire [31:0] stat_lclk_hz,
    input  wire [17:0] stat_strobe,
    input  wire [31:0] ktx_dtheta,          // C1: Frequenzwort des Empfangskontexts (ng_rx_chain) -> NG_KTX
    input  wire [3:0]  ktx_n,               // C1: Zaehlerstand n des Empfangskontexts -> NG_KTX_ST[3:0]
    input  wire [13:0] ue_ton_st,           // C2: {t1_sr, t1_q[3:0], t2_sr, t2_q[7:0]} (ng_tx_ctl) -> UE_TON[29:16]
    input  wire [23:0] ng_harq_st,          // C2: {gilt[7:0], bekannt[7:0], ndi[7:0]} (ng_rx_ctl) -> NG_HARQ[23:0]
    input  wire [26:0] sync_st,             // C3: {letzte[2:0], dt_abgel[7:0], dt[7:0], zustand[2:0], frei[4:0]} (ng_slotctl) -> SYNC_ST
    input  wire [31:0] sync_cfo_roh,        // C3: sy_cfo der letzten Akquisition, auch einer verworfenen (ng_slotctl) -> SYNC_CFO_ROH
    input  wire [15:0] ng_ta_ist,           // C4: -> NG_TA[31:16]
    input  wire [6:0]  ng_pegel_ist,        // C4: -> NG_PEGEL[22:16]
    input  wire        stell_wirksam,       // C4: -> NG_STELL_AB[30]
    input  wire        ue_sond_st,          // C4: -> UE_TON[30]
    input  wire [3:0]  ktx_m,               // C4: -> NG_KTX_ST[7:4]
    input  wire [5:0]  ktx_idx_akt,         // C4: -> NG_KTX_ST[27:22]

    // ---- Ereignisse (Ein-Takt-Pulse) ---------------------------------------------
    input  wire        ev_rach,
    input  wire        ev_sync_gain,
    input  wire        ev_sync_loss,
    input  wire        ev_smp_tick,
    input  wire        ev_trig,
    input  wire [7:2]  err_in,              // afifo_rx_ovf, afifo_tx_unf, tx_sat, ring_ovr, lclk_stopped, budget
    input  wire [9:0]  cnt_inc,             // CNT_CRC_OK_DATA ... CNT_RACH (0x100 ... 0x124)
    input  wire [7:0]  cnt_ng,              // C1: CNT_SW_TREFFER, CNT_SW_LEER, CNT_VERLOREN_FENSTER, _STAU, _AUFTRAG, _DEKODER (0x180 ... 0x194)
                                            // C2: [6] CNT_TON 0x198, [7] CNT_HARQ_KOMB 0x19C (war [5:0])
    input  wire [4:0]  cnt_sy,              // C3: CNT_SYNC_FREI, _ABGEL, _VERLUST, _DET, _S1FEHL (0x15C ... 0x16C; ng_slotctl)
    input  wire [1:0]  cnt_c4               // C4: CNT_SOND 0x0F0, CNT_KTX_NEU 0x0F4
);
    // ------------------------------------------------------------------ Wortindizes REG
    localparam [9:0] A_ID = 10'h000, A_VERSION = 10'h001, A_FEATURES = 10'h002, A_SCRATCH = 10'h003,
                     A_CTRL = 10'h004, A_ROLE = 10'h005, A_STATUS = 10'h006, A_COMPAT = 10'h007,
                     A_RXSEL = 10'h008, A_LOOP_DELAY = 10'h009, A_LOOP_CFO = 10'h00A, A_LOOP_GAIN = 10'h00B,
                     A_RATE_SHIFT = 10'h00C,
                     A_IRQ_STATUS = 10'h010, A_IRQ_ENABLE = 10'h011, A_ERR_STATUS = 10'h012, A_SCHED_SNAP = 10'h013,
                     A_TB_TX = 10'h014, A_TB_RX = 10'h015, A_T_ABS_LO = 10'h016, A_T_ABS_HI = 10'h017,
                     A_EPOCH_LO = 10'h018, A_EPOCH_HI = 10'h019, A_RX_OFFSET = 10'h01A, A_UL_OFFSET = 10'h01B,
                     A_TIMING_ADV = 10'h01C, A_SCHED = 10'h01D, A_PTT = 10'h01E, A_SYNC_THR = 10'h01F,
                     A_UE_RA = 10'h021,                // C3 Stufe 3: war UE_RACH; UE_ID 0x20, BS_SYNCINFO 0x22, UE_SYNCINFO 0x23, ASSIGN 0x24-0x27 entfallen
                     A_TX_DESC0 = 10'h028, A_TX_DESC1 = 10'h029, A_COMMIT = 10'h02B,      // C3 Stufe 3: ohne UE_ULCTRL 0x2A
                     A_COMMIT_STATUS = 10'h02C, A_UE_DLCTRL = 10'h02D,   // C3 Stufe 3: RAW0/1 0x2E/0x2F, CTX_CMD 0x30 entfallen
                     A_RXQ_LEVEL = 10'h031, A_RXQ_DATA = 10'h032,
                     A_RING_CTRL = 10'h034, A_RING_WPTR = 10'h035, A_TRACE_SEL = 10'h037,   // C3 Stufe 3: ohne FEC_JOB 0x36
                     A_SYNC_CFO = 10'h038, A_SYNC_RSSI_E = 10'h039, A_SYNC_T = 10'h03A, A_LAT_LOOP = 10'h03B,
                     A_STAT_LCLK_HZ = 10'h050, A_STAT_STROBE = 10'h051,
                     A_NG_CFG = 10'h054;                // NG: NG_CFG 0x150
    // CNT_*: Wortindex 0x40 ... 0x4F
    // C1: RX_DESC<p>_LO/HI 0x1A0 ... 0x1AC, SW_TAB<p> 0x1B0/0x1B4, NG_UE_ID 0x1E4, NG_KTX 0x1E8, NG_KTX_ST 0x1EC
    localparam [9:0] A_RX_DESC0_LO = 10'h068, A_RX_DESC0_HI = 10'h069, A_RX_DESC1_LO = 10'h06A,
                     A_RX_DESC1_HI = 10'h06B, A_SW_TAB0 = 10'h06C, A_SW_TAB1 = 10'h06D,
                     A_NG_UE_ID = 10'h079, A_NG_KTX = 10'h07A, A_NG_KTX_ST = 10'h07B;
    // C1: Zaehler 0x180 ... 0x19C: Wortindex 0x60 ... 0x67 (belegt 0x60 ... 0x65; C2: alle acht)
    // C2: UE_TON 0x1E0, NG_TON 0x1F0, NG_HARQ 0x1F4
    localparam [9:0] A_UE_TON = 10'h078, A_NG_TON = 10'h07C, A_NG_HARQ = 10'h07D;
    // C3: SYNC_CFO_ROH 0x148, NG_SYNC 0x154, SYNC_ST 0x158, Zähler 0x15C ... 0x16C (Wortindex 0x57 ... 0x5B)
    localparam [9:0] A_SYNC_CFO_ROH = 10'h052, A_NG_SYNC = 10'h055, A_SYNC_ST = 10'h056,
                     A_CNT_SYNC_FREI = 10'h057, A_CNT_SYNC_ABGEL = 10'h058, A_CNT_SYNC_VERLUST = 10'h059,
                     A_CNT_SYNC_DET = 10'h05A, A_CNT_SYNC_S1FEHL = 10'h05B;
    // C4: CNT_SOND 0x0F0, CNT_KTX_NEU 0x0F4, NG_KTX_CFG 0x14C, NG_TA 0x170, NG_PEGEL 0x174, NG_STELL_AB 0x17C,
    // C4: NG_MITTEL_LO/HI 0x1B8/0x1BC, RX_SOND 0x1C0 (NG_FREQ 0x178 liest 0 über den Vorgabezweig)
    localparam [9:0] A_CNT_SOND = 10'h03C, A_CNT_KTX_NEU = 10'h03D, A_NG_KTX_CFG = 10'h053, A_NG_TA = 10'h05C,
                     A_NG_PEGEL = 10'h05D, A_NG_STELL_AB = 10'h05F, A_NG_MITTEL_LO = 10'h06E,
                     A_NG_MITTEL_HI = 10'h06F, A_RX_SOND = 10'h070;

    // ------------------------------------------------------------------ Schreibmasken
    localparam [31:0] M_CTRL = 32'h0000_0F0F, M_ROLE = 32'h0000_0003, M_COMPAT = 32'h0000_013F,
                      M_RXSEL = 32'h0000_0013, M_LOOP_DELAY = 32'h0000_0FFF, M_LOOP_GAIN = 32'h0000_FF0F,
                      M_RATE_SHIFT = 32'h0000_1F1F, M_IRQ = 32'h0000_07FF, M_S16 = 32'h0000_FFFF,
                      M_TA = 32'h0000_1FFF, M_SCHED = 32'h1FFF_0F3F, M_PTT = 32'h07FF_FFFF,
                      M_UE_RA = 32'h0001_007F,                                                           // C3 Stufe 3: war M_UE_RACH 0001_FFFF
                      M_TX_DESC = 32'hFEFE_FEFE, M_RING_CTRL = 32'h0000_001F,                            // NG: M_TX_DESC (war F0F0_F0F0)
                      M_TRACE_SEL = 32'h0000_00FF,                                                        // C3 Stufe 3: ohne M_UE_ID, M_ASSIGN_HI, M_UE_ULCTRL, M_FEC_JOB
                      M_NG_CFG = 32'h0000_037F;                                                          // NG: neu; C1: war 030F (+ sw_en, harq_en, ton_en)
    localparam [31:0] M_UE_DLCTRL = 32'h0701_3FFF, M_RING_WPTR = 32'hFFFF_1FFF,                        // C3 Stufe 3: ohne M_UE_SYNCINFO
                      M_TB = 32'hFFF7_3F7F;
    localparam [31:0] R_SCHED = 32'h0088_0228, R_SYNC_THR = 32'h5C29_7D71;
    localparam [31:0] M_SW_TAB = 32'hFF7F_1FFF, M_NG_UE_ID = 32'h01F7_FFFF;     // C1; C3: + sb_valid, sb_l (war 007F_0FFF), + sb_lesen (war 0003_FFFF); C4: + gruppe, g_gilt (war 0007_FFFF)
    localparam [31:0] R_RX_DESC = 32'hF000_F000;                // C1: Stufe 15 in beiden Schlitzen = kein Empfang
    localparam [63:0] RXD_KEIN  = {R_RX_DESC, R_RX_DESC};       // C1: lat_rxd<p> ohne COMMIT
    localparam [31:0] M_UE_TON = 32'h0000_3F37, M_NG_TON = 32'h00FF_FFFF;                               // C2; C4: + sond (war 0000_3F33)
    localparam [31:0] R_NG_TON = 32'h003C_2480;                 // C2: c16 128, xn 36, xm 60 (ng/sim/ton_fest.py, Vorgabe nach C2.2)
    localparam [31:0] M_NG_SYNC = 32'h0001_3F1F;                // C3: gespeicherte Bits halt, fenster, ra_vorw; [31] neu ist ein Puls
    localparam [31:0] R_NG_SYNC = 32'h0001_0410;                // C3: halt 16, fenster 4, ra_vorw 1 (c3_naht.md §9, §15 Nr. 5)
    localparam [31:0] M_NG_KTX_CFG = 32'h0000_0F37, R_NG_KTX_CFG = 32'h0000_0020;                       // C4: sh_max 2
    localparam [31:0] M_NG_PEGEL = 32'h0000_007F, M_STELL_AB = 32'h8007_FFFF, M_RX_SOND = 32'h0000_BFBF; // C4
    localparam [31:0] M_KTX_IDX = 32'h003F_0000;                // C4: gespeicherter Teil von NG_KTX_ST (idx)

    // ------------------------------------------------------------------ AXI-Annahme
    reg        aw_have_r, w_have_r, ar_have_r;
    reg [15:0] aw_addr_r, ar_addr_r;
    reg [31:0] w_data_r;
    reg [3:0]  w_strb_r;

    assign s_axi_awready = !aw_have_r;
    assign s_axi_wready  = !w_have_r;
    assign s_axi_arready = !ar_have_r;

    // ------------------------------------------------------------------ Zugriffsautomat
    localparam [2:0] S_IDLE = 3'd0, S_EXEC = 3'd1, S_WAIT = 3'd2, S_XBUS = 3'd3, S_RESP = 3'd4;

    reg [2:0]  st_r;
    reg        prio_rd_r;                   // 1 = naechster Gleichstand geht an das Lesen
    reg        op_we_r;
    reg [15:0] op_addr_r;
    reg [31:0] op_wdata_r;
    reg [3:0]  op_wstrb_r;
    reg [7:0]  xb_cnt_r;

    wire       wr_avail = aw_have_r && w_have_r;
    wire       take_wr  = (st_r == S_IDLE) && wr_avail && !(ar_have_r && prio_rd_r);
    wire       take_rd  = (st_r == S_IDLE) && ar_have_r && !take_wr;

    wire       op_stb   = (st_r == S_EXEC);
    wire [5:0] op_win   = op_addr_r[15:10];
    wire [9:0] ridx     = op_addr_r[9:0];
    wire       is_reg   = (op_win == 6'h00);
    wire       is_txm   = (op_win == 6'h02);
    // C3 Stufe 3: USERTAB (Fenster 3) entfällt; seine Zugriffe gehen wie jede Lücke auf den Fensterbus (ng_core antwortet
    // C3: mit lesen 0, OKAY - c3_naht.md §9: "lesen 0, xb_ack kommt weiter")
    wire       is_xb    = !is_reg && !is_txm;

    wire       reg_wr   = op_stb && op_we_r && is_reg;
    wire       reg_rd   = op_stb && !op_we_r && is_reg;
    wire [31:0] wd      = op_wdata_r;
    wire [3:0]  ws      = op_wstrb_r;
    wire [15:0] wdz     = {ws[1] ? wd[15:8] : 8'd0, ws[0] ? wd[7:0] : 8'd0};  // nicht geschriebene Bytes = 0

    function [31:0] wm;
        input [31:0] old;
        input [31:0] nw;
        input [3:0]  st;
        begin
            wm = {st[3] ? nw[31:24] : old[31:24], st[2] ? nw[23:16] : old[23:16],
                  st[1] ? nw[15:8]  : old[15:8],  st[0] ? nw[7:0]   : old[7:0]};
        end
    endfunction

    assign xb_req   = (st_r == S_XBUS);
    assign xb_we    = op_we_r;
    assign xb_addr  = op_addr_r;
    assign xb_wdata = op_wdata_r;
    assign xb_wstrb = op_wstrb_r;

    // ------------------------------------------------------------------ TXMEM (C3 Stufe 3: ohne USERTAB)
    wire [31:0] txm_a_rdata;

    hnap_txmem u_txmem (
        .clk     (clk),
        .a_en    (op_stb && is_txm),
        .a_we    (op_we_r ? op_wstrb_r : 4'd0),
        .a_addr  (op_addr_r[9:0]),
        .a_wdata (op_wdata_r),
        .a_rdata (txm_a_rdata),
        .b_en    (txm_en),
        .b_par   (txm_par),
        .b_slot  (txm_slot),
        .b_idx   (txm_idx),
        .b_valid (txm_valid),
        .b_byte  (txm_byte)
    );

    // C3 Stufe 3: ng_usertab (u_usertab) entfällt

    // ------------------------------------------------------------------ Register
    reg [31:0] r_scratch, r_ctrl, r_role, r_compat, r_rxsel, r_loop_delay, r_loop_cfo, r_loop_gain;
    reg [31:0] r_rate_shift, r_irq_enable, r_epoch_lo, r_rx_offset, r_ul_offset, r_timing_adv;
    reg [31:0] r_sched, r_ptt, r_sync_thr, r_ue_rach;                          // C3 Stufe 3: ohne r_ue_id, r_bs_syncinfo
    reg [31:0] r_tx_desc0, r_tx_desc1;                                          // C3 Stufe 3: ohne r_assign*
    reg [31:0] r_ring_ctrl, r_trace_sel;                                        // C3 Stufe 3: ohne r_ue_ulctrl, r_fec_job
    reg [31:0] r_ng_cfg;                    // NG: NG_CFG
    reg [31:0] r_ng_ue_id, r_sw_tab0, r_sw_tab1;                                // C1: NG_UE_ID, SW_TAB<p>
    reg [31:0] r_rx_desc0_lo, r_rx_desc0_hi, r_rx_desc1_lo, r_rx_desc1_hi;      // C1: RX_DESC<p>_LO/HI
    reg [31:0] r_ue_ton, r_ng_ton;                                              // C2: UE_TON, NG_TON
    reg [31:0] r_ng_sync;                                                       // C3: NG_SYNC
    reg [31:0] r_ng_ktx_cfg, r_ng_ta, r_ng_pegel, r_stell_ab;                   // C4: NG_KTX_CFG, NG_TA, NG_PEGEL, NG_STELL_AB
    reg [31:0] r_mittel_lo, r_mittel_hi, r_rx_sond, r_ktx_idx;                  // C4: NG_MITTEL_LO/HI, RX_SOND, NG_KTX_ST.idx
    reg [31:0] cntc0_r, cntc1_r;            // C4: CNT_SOND 0x0F0, CNT_KTX_NEU 0x0F4 an cnt_c4[0], [1]
    reg [6:0]  lat_sond0_r, lat_sond1_r;    // C4
    reg [31:0] r_sched_snap;
    reg [15:0] r_t_abs_hi, r_epoch_hi;
    reg [31:0] cnt_r [0:15];                // C3 Stufe 3: [2], [3], [15] bleiben 0 (CTRL-Zähler und CNT_VIT_QMAX entfallen)
    reg [31:0] cntn_r [0:7];                // C1: Zaehler 0x180 ... 0x19C; C2: [6] CNT_TON, [7] CNT_HARQ_KOMB
    reg [31:0] cnts_r [0:7];                // C3: Zähler 0x15C ... 0x16C an cnt_sy[0 ... 4]; [5] ... [7] bleiben 0
    reg [7:0]  cnt_late8_r;
    reg [1:0]  pending_r, open_r;
    reg        late_r;
    reg [31:0] lat_desc0_r, lat_desc1_r;
    reg [27:0] lat_sw0_r, lat_sw1_r;        // C1; C3: 28 bit (war [18:0])
    reg [63:0] lat_rxd0_r, lat_rxd1_r;      // C1
    reg        ev_late_r;                   // late_commit-Ereignis (ein Takt)
    integer    k;

    wire [31:0] cnt_sel = cnt_r[ridx[3:0]];
    wire [31:0] cntn_sel = cntn_r[ridx[2:0]];                                   // C1
    // C3: Wortindex 0x57 ... 0x5B -> Platz 0 ... 4 (ridx[2:0] = 7, 0, 1, 2, 3; plus 1 modulo 8)
    wire [31:0] cnts_sel = cnts_r[ridx[2:0] + 3'd1];
    // C2: UE_TON nach der Loeschung durch ue_sr_done - Ausgangswert eines Schreibzugriffs im selben Takt (die nicht
    // C2: geschriebenen Bytes behalten die Loeschung)
    wire [31:0] ue_ton_hw = {r_ue_ton[31:3], r_ue_ton[2] & ~ue_sond_done, r_ue_ton[1], r_ue_ton[0] & ~ue_sr_done};   // C4: + sond
    // C4: NG_STELL_AB nach der Löschung von scharf durch stell_done (gleiche Regel wie UE_TON)
    wire [31:0] stell_hw = {r_stell_ab[31] & ~stell_done, r_stell_ab[30:0]};
    // C4: neuer Wert von TIMING_ADVANCE bei einem Schreibzugriff (für NG_TA.soll = {ta, 3'd0})
    wire [31:0] ta_neu = wm(r_timing_adv, wd, ws) & M_TA;

    assign ctrl           = r_ctrl[11:0];
    assign role           = r_role[1:0];
    assign compat         = r_compat[8:0];
    assign rxsel          = r_rxsel[4:0];
    assign loop_delay     = r_loop_delay[11:0];
    assign loop_cfo       = r_loop_cfo;
    assign loop_gain      = r_loop_gain[15:0];
    assign rate_shift     = r_rate_shift[12:0];
    assign rx_offset_smp  = r_rx_offset[15:0];
    assign ul_offset_smp  = r_ul_offset[15:0];
    assign timing_advance = r_timing_adv[12:0];
    assign sched          = r_sched[28:0];
    assign ptt_cfg        = r_ptt[26:0];
    assign sync_thr       = r_sync_thr;
    assign ue_rach        = r_ue_rach[16:0];
    assign ring_ctrl      = r_ring_ctrl[4:0];
    assign trace_sel      = r_trace_sel[7:0];
    assign ng_cfg         = r_ng_cfg[9:0];          // NG
    assign ng_ue_id       = r_ng_ue_id[24:0];       // C1; C3: + [18] sb_lesen; C4: + [23:20] gruppe, [24] g_gilt
    assign ue_ton         = {r_ue_ton[2], r_ue_ton[13:8], r_ue_ton[5:4], r_ue_ton[1:0]};   // C2: {srton, qart, sr_t1, sr}; C4: + sond
    assign ng_ktx_cfg     = r_ng_ktx_cfg[11:0];     // C4
    assign ng_mittel      = {r_mittel_hi, r_mittel_lo};                         // C4
    assign ng_ta_soll     = r_ng_ta[15:0];          // C4
    assign ng_pegel_soll  = r_ng_pegel[6:0];        // C4
    assign ng_stell_ab    = {r_stell_ab[31], r_stell_ab[18:0]};                 // C4: {scharf, frame, sf}
    assign ng_ktx_idx     = r_ktx_idx[21:16];       // C4
    assign lat_sond0      = lat_sond0_r;            // C4
    assign lat_sond1      = lat_sond1_r;            // C4
    assign ng_ton         = r_ng_ton[23:0];         // C2
    assign ng_sync        = {r_ng_sync[16], r_ng_sync[13:8], r_ng_sync[4:0]};     // C3: {ra_vorw, fenster, halt}
    assign tb_set_epoch   = {r_epoch_hi, r_epoch_lo};
    assign lat_desc0      = lat_desc0_r;
    assign lat_desc1      = lat_desc1_r;
    assign lat_sw0        = lat_sw0_r;              // C1
    assign lat_sw1        = lat_sw1_r;              // C1
    assign lat_rxd0       = lat_rxd0_r;             // C1
    assign lat_rxd1       = lat_rxd1_r;             // C1
    assign commit_pending = pending_r;
    assign commit_open    = open_r;

    // ------------------------------------------------------------------ IRQ / ERR
    wire [10:0] irq_status;
    wire [7:0]  err_status;
    wire [7:0]  err_set = {err_in[7:2], rxq_ovf, ev_late_r};
    wire [10:0] irq_set = {ev_trig, ev_smp_tick, 1'b0, |err_set, ev_late_r,                // C3 Stufe 3: FEC_DONE entfällt
                           ev_sync_loss, ev_sync_gain, ev_rach, ue_dlctrl_stb,
                           (rxq_level != 13'd0), sf_tick};
    wire [10:0] irq_w1c = (reg_wr && ridx == A_IRQ_STATUS) ? wdz[10:0] : 11'd0;
    wire [7:0]  err_w1c = (reg_wr && ridx == A_ERR_STATUS) ? wdz[7:0]  : 8'd0;
    wire        err_irq_unused;
    // C3 Stufe 3: cnt_inc[3:2] (CTRL-Zähler) und lat_mask[5] (ULCTRL) wirken nicht mehr
    wire        _unused_ok = &{1'b0, s_axi_awaddr[1:0], s_axi_araddr[1:0], sync_e[5:0], err_irq_unused,
                                   cnt_inc[3:2], lat_mask[5]};

    hnap_irq #(.W(11)) u_irq (
        .clk     (clk),
        .rst     (rst),
        .irq_src (irq_set),
        .w1c     (irq_w1c),
        .enable  (r_irq_enable[10:0]),
        .status  (irq_status),
        .irq_o   (irq_o)
    );

    hnap_irq #(.W(8)) u_err (
        .clk     (clk),
        .rst     (rst),
        .irq_src (err_set),
        .w1c     (err_w1c),
        .enable  (8'hFF),
        .status  (err_status),
        .irq_o   (err_irq_unused)
    );

    // ------------------------------------------------------------------ Lesemultiplexer
    wire [31:0] status_w = {8'd0, st_s1_tries, st_sync_state, 2'b00, (rxq_level == 13'd0), st_ptt,
                            st_timebase_lost, st_synced_once, st_synced, st_lclk_alive};
    wire [31:0] commit_status_w = {16'd0, cnt_late8_r, 2'b00, open_r, 1'b0, late_r, pending_r};
    wire        rxq_rd  = reg_rd && (ridx == A_RXQ_DATA) && (rxq_level != 13'd0);

    assign rxq_pop = rxq_rd;

    reg [31:0] reg_mux;
    always @* begin
        reg_mux = 32'd0;
        case (ridx)
            A_ID:             reg_mux = 32'h484E_4150;
            A_VERSION:        reg_mux = VERSION;
            A_FEATURES:       reg_mux = FEATURES;
            A_SCRATCH:        reg_mux = r_scratch;
            A_CTRL:           reg_mux = r_ctrl;
            A_ROLE:           reg_mux = r_role;
            A_STATUS:         reg_mux = status_w;
            A_COMPAT:         reg_mux = r_compat;
            A_RXSEL:          reg_mux = r_rxsel;
            A_LOOP_DELAY:     reg_mux = r_loop_delay;
            A_LOOP_CFO:       reg_mux = r_loop_cfo;
            A_LOOP_GAIN:      reg_mux = r_loop_gain;
            A_RATE_SHIFT:     reg_mux = r_rate_shift;
            A_IRQ_STATUS:     reg_mux = {21'd0, irq_status};
            A_IRQ_ENABLE:     reg_mux = r_irq_enable;
            A_ERR_STATUS:     reg_mux = {24'd0, err_status};
            A_SCHED_SNAP:     reg_mux = r_sched_snap;
            A_TB_TX:          reg_mux = tb_tx & M_TB;
            A_TB_RX:          reg_mux = tb_rx & M_TB;
            A_T_ABS_LO:       reg_mux = t_abs[31:0];
            A_T_ABS_HI:       reg_mux = {16'd0, r_t_abs_hi};
            A_EPOCH_LO:       reg_mux = r_epoch_lo;
            A_RX_OFFSET:      reg_mux = r_rx_offset;
            A_UL_OFFSET:      reg_mux = r_ul_offset;
            A_TIMING_ADV:     reg_mux = r_timing_adv;
            A_SCHED:          reg_mux = r_sched;
            A_PTT:            reg_mux = r_ptt;
            A_SYNC_THR:       reg_mux = r_sync_thr;
            A_UE_RA:          reg_mux = r_ue_rach;          // C3 Stufe 3: war A_UE_RACH
            A_TX_DESC0:       reg_mux = r_tx_desc0;
            A_TX_DESC1:       reg_mux = r_tx_desc1;
            A_COMMIT_STATUS:  reg_mux = commit_status_w;
            A_UE_DLCTRL:      reg_mux = ue_dlctrl & M_UE_DLCTRL;    // C3 Stufe 3: bleibt (Kopf)
            A_RXQ_LEVEL:      reg_mux = {19'd0, rxq_level};
            A_RXQ_DATA:       reg_mux = (rxq_level != 13'd0) ? rxq_rdata : 32'd0;
            A_RING_CTRL:      reg_mux = r_ring_ctrl;
            A_RING_WPTR:      reg_mux = ring_wptr & M_RING_WPTR;
            A_TRACE_SEL:      reg_mux = r_trace_sel;
            A_SYNC_CFO:       reg_mux = sync_cfo;
            A_SYNC_RSSI_E:    reg_mux = sync_e[37:6];
            A_SYNC_T:         reg_mux = sync_t;
            A_LAT_LOOP:       reg_mux = lat_loop;
            A_STAT_LCLK_HZ:   reg_mux = stat_lclk_hz;
            A_STAT_STROBE:    reg_mux = {14'd0, stat_strobe};
            A_NG_CFG:         reg_mux = r_ng_cfg;           // NG
            A_RX_DESC0_LO:    reg_mux = r_rx_desc0_lo;      // C1
            A_RX_DESC0_HI:    reg_mux = r_rx_desc0_hi;      // C1
            A_RX_DESC1_LO:    reg_mux = r_rx_desc1_lo;      // C1
            A_RX_DESC1_HI:    reg_mux = r_rx_desc1_hi;      // C1
            A_SW_TAB0:        reg_mux = r_sw_tab0;          // C1
            A_SW_TAB1:        reg_mux = r_sw_tab1;          // C1
            A_NG_UE_ID:       reg_mux = r_ng_ue_id;         // C1
            A_NG_KTX:         reg_mux = ktx_dtheta;         // C1: Kontext der PL (ng_rx_chain)
            A_NG_KTX_ST:      reg_mux = {4'd0, ktx_idx_akt, 22'd0} | r_ktx_idx | {24'd0, ktx_m, ktx_n};  // C1: [10:8] liest 0; C4: + m, idx, idx_akt
            A_UE_TON:         reg_mux = {1'b0, ue_sond_st, ue_ton_st, 16'd0} | r_ue_ton;   // C2: [29:16] nur lesen; C4: + [30] sond_st
            A_NG_TON:         reg_mux = r_ng_ton;           // C2
            A_NG_HARQ:        reg_mux = {8'd0, ng_harq_st}; // C2: [31] clr liest 0
            A_SYNC_CFO_ROH:   reg_mux = sync_cfo_roh;       // C3
            A_NG_SYNC:        reg_mux = r_ng_sync;          // C3: [31] neu liest 0 (nicht gespeichert)
            A_SYNC_ST:        reg_mux = {5'd0, sync_st};    // C3
            A_CNT_SYNC_FREI, A_CNT_SYNC_ABGEL, A_CNT_SYNC_VERLUST, A_CNT_SYNC_DET, A_CNT_SYNC_S1FEHL:
                              reg_mux = cnts_sel;           // C3: 0x15C ... 0x16C
            A_CNT_SOND:       reg_mux = cntc0_r;          // C4
            A_CNT_KTX_NEU:    reg_mux = cntc1_r;          // C4
            A_NG_KTX_CFG:     reg_mux = r_ng_ktx_cfg;       // C4
            A_NG_TA:          reg_mux = {ng_ta_ist, 16'd0} | r_ng_ta;              // C4: [31:16] ist
            A_NG_PEGEL:       reg_mux = {9'd0, ng_pegel_ist, 16'd0} | r_ng_pegel;  // C4: [22:16] ist
            A_NG_STELL_AB:    reg_mux = {1'b0, stell_wirksam, 30'd0} | r_stell_ab; // C4: [30] wirksam
            A_NG_MITTEL_LO:   reg_mux = r_mittel_lo;        // C4
            A_NG_MITTEL_HI:   reg_mux = r_mittel_hi;        // C4
            A_RX_SOND:        reg_mux = r_rx_sond;          // C4
            default: begin
                if ((ridx[9:4] == 6'h04) && (ridx[3:0] != 4'd2) && (ridx[3:0] != 4'd3) && (ridx[3:0] != 4'd15))
                    reg_mux = cnt_sel;                  // C3 Stufe 3: 0x108, 0x10C, 0x13C lesen 0
                else if (ridx[9:3] == 7'h0C)                // C1: 0x180 ... 0x19C
                    reg_mux = cntn_sel;
            end
        endcase
    end

    reg [31:0] reg_rdata_r;

    // ------------------------------------------------------------------ Sendeprotokoll (kombinatorisch)
    wire        commit_wr  = reg_wr && (ridx == A_COMMIT) && ws[0];
    wire [1:0]  commit_req = commit_wr ? wd[1:0] : 2'b00;
    wire [1:0]  lat_hit    = lat_stb ? {lat_par, !lat_par} : 2'b00;         // Latch-Punkt je Paritaet
    wire [1:0]  commit_ok  = commit_req & open_r & ~lat_hit;
    wire [1:0]  commit_bad = commit_req & ~(open_r & ~lat_hit);
    wire        lat_took   = lat_par ? pending_r[1] : pending_r[0];
    wire        lat_miss   = lat_stb && !lat_took && lat_need;
    wire        open_stb   = r_role[0] ? ue_dlctrl_stb : sf_tick;
    wire        open_par   = r_role[0] ? ue_dlctrl[24] : !tb_tx[16];
    wire [1:0]  n_bad      = {1'b0, commit_bad[0]} + {1'b0, commit_bad[1]};
    wire [1:0]  n_afifo    = {1'b0, err_in[2]} + {1'b0, err_in[3]};

    // ------------------------------------------------------------------ Takt
    always @(posedge clk) begin
        if (rst) begin
            aw_have_r <= 1'b0;  w_have_r <= 1'b0;  ar_have_r <= 1'b0;
            aw_addr_r <= 16'd0; ar_addr_r <= 16'd0; w_data_r <= 32'd0; w_strb_r <= 4'd0;
            st_r <= S_IDLE; prio_rd_r <= 1'b0; op_we_r <= 1'b0; op_addr_r <= 16'd0;
            op_wdata_r <= 32'd0; op_wstrb_r <= 4'd0; xb_cnt_r <= 8'd0;
            s_axi_bresp <= 2'b00; s_axi_bvalid <= 1'b0;
            s_axi_rdata <= 32'd0; s_axi_rresp <= 2'b00; s_axi_rvalid <= 1'b0;
            reg_rdata_r <= 32'd0;

            r_scratch <= 32'd0; r_ctrl <= 32'd0; r_role <= 32'd0; r_compat <= 32'd0; r_rxsel <= 32'd0;
            r_loop_delay <= 32'd0; r_loop_cfo <= 32'd0; r_loop_gain <= 32'd0; r_rate_shift <= 32'd0;
            r_irq_enable <= 32'd0; r_epoch_lo <= 32'd0; r_epoch_hi <= 16'd0; r_rx_offset <= 32'd0;
            r_ul_offset <= 32'd0; r_timing_adv <= 32'd0; r_sched <= R_SCHED; r_ptt <= 32'd0;
            r_sync_thr <= R_SYNC_THR; r_ue_rach <= 32'd0;                                         // C3 Stufe 3
            r_tx_desc0 <= 32'd0; r_tx_desc1 <= 32'd0; r_ring_ctrl <= 32'd0;
            r_trace_sel <= 32'd0; r_sched_snap <= 32'd0; r_t_abs_hi <= 16'd0;
            r_ng_cfg <= 32'd0;                                              // NG: Reset 0 (W1 und G33 aus)
            r_ng_ue_id <= 32'd0; r_sw_tab0 <= 32'd0; r_sw_tab1 <= 32'd0;                        // C1
            r_rx_desc0_lo <= R_RX_DESC; r_rx_desc0_hi <= R_RX_DESC;                             // C1: kein Empfang
            r_rx_desc1_lo <= R_RX_DESC; r_rx_desc1_hi <= R_RX_DESC;                             // C1
            r_ue_ton <= 32'd0; r_ng_ton <= R_NG_TON;                                            // C2
            r_ng_sync <= R_NG_SYNC;                                                             // C3
            r_ng_ktx_cfg <= R_NG_KTX_CFG; r_ng_ta <= 32'd0; r_ng_pegel <= 32'd0; r_stell_ab <= 32'd0;   // C4
            r_mittel_lo <= 32'd0; r_mittel_hi <= 32'd0; r_rx_sond <= 32'd0; r_ktx_idx <= 32'd0;        // C4
            cntc0_r <= 32'd0; cntc1_r <= 32'd0; lat_sond0_r <= 7'd0; lat_sond1_r <= 7'd0;          // C4
            ng_stell_wr <= 1'b0; ta_alt_wr <= 1'b0; ng_ktx_hg_neu <= 1'b0; ng_ktx_alle <= 1'b0;        // C4
            for (k = 0; k < 16; k = k + 1)
                cnt_r[k] <= 32'd0;
            for (k = 0; k < 8; k = k + 1)                                   // C1
                cntn_r[k] <= 32'd0;
            for (k = 0; k < 8; k = k + 1)                                   // C3
                cnts_r[k] <= 32'd0;
            cnt_late8_r <= 8'd0; pending_r <= 2'b00; open_r <= 2'b00; late_r <= 1'b0;
            lat_desc0_r <= 32'd0; lat_desc1_r <= 32'd0; ev_late_r <= 1'b0;                         // C3 Stufe 3
            lat_sw0_r <= 28'd0; lat_sw1_r <= 28'd0; lat_rxd0_r <= RXD_KEIN; lat_rxd1_r <= RXD_KEIN;     // C1; C3: 28 bit
            tb_set_epoch_stb <= 1'b0;                                                           // C3 Stufe 3: ohne ctx_cmd*, fec_start
            ng_ktx_wr <= 1'b0; ng_ktx_wdata <= 32'd0; ng_ktx_clr <= 1'b0;                       // C1
            ng_harq_clr <= 1'b0;                                                                // C2
            ng_sync_neu <= 1'b0;                                                                // C3
        end else begin
            // ---------------- AXI-Kanaele
            if (s_axi_awvalid && s_axi_awready) begin
                aw_have_r <= 1'b1;
                aw_addr_r <= s_axi_awaddr[17:2];
            end
            if (s_axi_wvalid && s_axi_wready) begin
                w_have_r <= 1'b1;
                w_data_r <= s_axi_wdata;
                w_strb_r <= s_axi_wstrb;
            end
            if (s_axi_arvalid && s_axi_arready) begin
                ar_have_r <= 1'b1;
                ar_addr_r <= s_axi_araddr[17:2];
            end
            if (s_axi_bvalid && s_axi_bready)
                s_axi_bvalid <= 1'b0;
            if (s_axi_rvalid && s_axi_rready)
                s_axi_rvalid <= 1'b0;

            // ---------------- Zugriffsautomat
            case (st_r)
                S_IDLE: begin
                    if (take_wr) begin
                        op_we_r    <= 1'b1;
                        op_addr_r  <= aw_addr_r;
                        op_wdata_r <= w_data_r;
                        op_wstrb_r <= w_strb_r;
                        aw_have_r  <= 1'b0;
                        w_have_r   <= 1'b0;
                        prio_rd_r  <= 1'b1;
                        st_r       <= S_EXEC;
                    end else if (take_rd) begin
                        op_we_r    <= 1'b0;
                        op_addr_r  <= ar_addr_r;
                        op_wstrb_r <= 4'd0;
                        ar_have_r  <= 1'b0;
                        prio_rd_r  <= 1'b0;
                        st_r       <= S_EXEC;
                    end
                end
                S_EXEC: begin
                    reg_rdata_r <= reg_mux;
                    xb_cnt_r    <= 8'd0;
                    st_r        <= is_xb ? S_XBUS : S_WAIT;
                end
                S_WAIT: begin
                    if (op_we_r) begin
                        s_axi_bresp  <= 2'b00;
                        s_axi_bvalid <= 1'b1;
                    end else begin
                        s_axi_rresp  <= 2'b00;
                        s_axi_rdata  <= is_reg ? reg_rdata_r :
                                        is_txm ? txm_a_rdata : 32'd0;                  // C3 Stufe 3: ohne USERTAB
                        s_axi_rvalid <= 1'b1;
                    end
                    st_r <= S_RESP;
                end
                S_XBUS: begin
                    xb_cnt_r <= xb_cnt_r + 8'd1;
                    if (xb_ack || xb_cnt_r == XB_TIMEOUT) begin
                        if (op_we_r) begin
                            s_axi_bresp  <= xb_ack ? 2'b00 : 2'b10;
                            s_axi_bvalid <= 1'b1;
                        end else begin
                            s_axi_rresp  <= xb_ack ? 2'b00 : 2'b10;
                            s_axi_rdata  <= xb_ack ? xb_rdata : 32'd0;
                            s_axi_rvalid <= 1'b1;
                        end
                        st_r <= S_RESP;
                    end
                end
                S_RESP: begin
                    if ((s_axi_bvalid && s_axi_bready) || (s_axi_rvalid && s_axi_rready))
                        st_r <= S_IDLE;
                end
                default: st_r <= S_IDLE;
            endcase

            // ---------------- Hardware-Ereignisse (vor den Software-Schreibzugriffen)
            tb_set_epoch_stb <= 1'b0;
            ng_ktx_wr        <= 1'b0;                                       // C1
            ng_ktx_clr       <= 1'b0;                                       // C1
            ng_harq_clr      <= 1'b0;                                       // C2
            ng_sync_neu      <= 1'b0;                                       // C3
            ng_stell_wr      <= 1'b0;                                       // C4
            ta_alt_wr        <= 1'b0;                                       // C4
            ng_ktx_hg_neu    <= 1'b0;                                       // C4
            ng_ktx_alle      <= 1'b0;                                       // C4
            ev_late_r       <= lat_miss || (commit_bad != 2'b00);

            if (sf_tick)
                r_sched_snap <= tb_tx & M_TB;
            if (reg_rd && ridx == A_T_ABS_LO)
                r_t_abs_hi <= t_abs[47:32];
            if (ue_ra_done)
                r_ue_rach[16] <= 1'b0;
            if (ue_sr_done)                                                 // C2: SR aufgenommen
                r_ue_ton[0] <= 1'b0;
            if (ue_sond_done)                                               // C4: Sondiersymbol übernommen
                r_ue_ton[2] <= 1'b0;
            if (stell_done)                                                 // C4: Stellauftrag übernommen
                r_stell_ab[31] <= 1'b0;
            if (cnt_c4[0])                                                  // C4: 0x0F0
                cntc0_r <= cntc0_r + 32'd1;
            if (cnt_c4[1])                                                  // C4: 0x0F4
                cntc1_r <= cntc1_r + 32'd1;

            for (k = 0; k < 10; k = k + 1)
                if (cnt_inc[k] && (k != 2) && (k != 3))         // C3 Stufe 3: CTRL-Zähler entfallen
                    cnt_r[k] <= cnt_r[k] + 32'd1;
            if (lat_miss)
                cnt_r[10] <= cnt_r[10] + 32'd1;
            cnt_r[11] <= cnt_r[11] + {30'd0, n_bad};
            if (rxq_ovf)
                cnt_r[12] <= cnt_r[12] + 32'd1;
            cnt_r[13] <= cnt_r[13] + {30'd0, n_afifo};
            if (err_in[4])
                cnt_r[14] <= cnt_r[14] + 32'd1;
            for (k = 0; k < 8; k = k + 1)                                   // C1: 0x180 ... 0x194; C2: ... 0x19C
                if (cnt_ng[k])
                    cntn_r[k] <= cntn_r[k] + 32'd1;
            for (k = 0; k < 5; k = k + 1)                                   // C3: 0x15C ... 0x16C
                if (cnt_sy[k])
                    cnts_r[k] <= cnts_r[k] + 32'd1;

            // ---------------- Software-Schreibzugriffe (REG)
            if (reg_wr) begin
                case (ridx)
                    A_SCRATCH:     r_scratch     <= wm(r_scratch, wd, ws);
                    A_CTRL:        r_ctrl        <= wm(r_ctrl, wd, ws) & M_CTRL;
                    A_ROLE:        if (!r_ctrl[1]) r_role <= wm(r_role, wd, ws) & M_ROLE;
                    A_COMPAT:      r_compat      <= wm(r_compat, wd, ws) & M_COMPAT;
                    A_RXSEL:       r_rxsel       <= wm(r_rxsel, wd, ws) & M_RXSEL;
                    A_LOOP_DELAY:  r_loop_delay  <= wm(r_loop_delay, wd, ws) & M_LOOP_DELAY;
                    A_LOOP_CFO:    r_loop_cfo    <= wm(r_loop_cfo, wd, ws);
                    A_LOOP_GAIN:   r_loop_gain   <= wm(r_loop_gain, wd, ws) & M_LOOP_GAIN;
                    A_RATE_SHIFT:  r_rate_shift  <= wm(r_rate_shift, wd, ws) & M_RATE_SHIFT;
                    A_IRQ_ENABLE:  r_irq_enable  <= wm(r_irq_enable, wd, ws) & M_IRQ;
                    A_EPOCH_LO:    r_epoch_lo    <= wm(r_epoch_lo, wd, ws);
                    A_EPOCH_HI: begin
                        if (ws[0]) begin
                            r_epoch_hi       <= wdz[15:0];
                            tb_set_epoch_stb <= 1'b1;
                        end
                    end
                    A_RX_OFFSET:   r_rx_offset   <= wm(r_rx_offset, wd, ws) & M_S16;
                    A_UL_OFFSET:   r_ul_offset   <= wm(r_ul_offset, wd, ws) & M_S16;
                    A_TIMING_ADV: begin
                        r_timing_adv <= ta_neu;
                        if (ws != 4'd0) begin                               // C4: NG_TA.soll = {ta, 3'd0}, scharf löschen
                            r_ng_ta        <= {16'd0, ta_neu[12:0], 3'd0};
                            r_stell_ab[31] <= 1'b0;
                            ta_alt_wr      <= 1'b1;
                        end
                    end
                    A_SCHED:       r_sched       <= wm(r_sched, wd, ws) & M_SCHED;
                    A_PTT:         r_ptt         <= wm(r_ptt, wd, ws) & M_PTT;
                    A_SYNC_THR:    r_sync_thr    <= wm(r_sync_thr, wd, ws);
                    A_UE_RA:       r_ue_rach     <= wm(r_ue_rach, wd, ws) & M_UE_RA;        // C3 Stufe 3: war UE_RACH
                    A_TX_DESC0:    r_tx_desc0    <= wm(r_tx_desc0, wd, ws) & M_TX_DESC;
                    A_TX_DESC1:    r_tx_desc1    <= wm(r_tx_desc1, wd, ws) & M_TX_DESC;
                    A_RING_CTRL:   r_ring_ctrl   <= wm(r_ring_ctrl, wd, ws) & M_RING_CTRL;
                    A_TRACE_SEL:   r_trace_sel   <= wm(r_trace_sel, wd, ws) & M_TRACE_SEL;
                    A_NG_CFG:      r_ng_cfg      <= wm(r_ng_cfg, wd, ws) & M_NG_CFG;        // NG
                    A_RX_DESC0_LO: r_rx_desc0_lo <= wm(r_rx_desc0_lo, wd, ws);              // C1
                    A_RX_DESC0_HI: r_rx_desc0_hi <= wm(r_rx_desc0_hi, wd, ws);              // C1
                    A_RX_DESC1_LO: r_rx_desc1_lo <= wm(r_rx_desc1_lo, wd, ws);              // C1
                    A_RX_DESC1_HI: r_rx_desc1_hi <= wm(r_rx_desc1_hi, wd, ws);              // C1
                    A_SW_TAB0:     r_sw_tab0     <= wm(r_sw_tab0, wd, ws) & M_SW_TAB;       // C1
                    A_SW_TAB1:     r_sw_tab1     <= wm(r_sw_tab1, wd, ws) & M_SW_TAB;       // C1
                    A_NG_UE_ID:    r_ng_ue_id    <= wm(r_ng_ue_id, wd, ws) & M_NG_UE_ID;    // C1
                    A_NG_KTX: begin                                         // C1: der Speicher liegt in ng_rx_chain
                        if (ws != 4'd0) begin
                            ng_ktx_wdata <= wm(ktx_dtheta, wd, ws);
                            ng_ktx_wr    <= 1'b1;
                        end
                    end
                    A_NG_KTX_ST: begin
                        ng_ktx_clr    <= ws[1] && wd[8];                    // C1
                        ng_ktx_hg_neu <= ws[1] && wd[9];                    // C4
                        ng_ktx_alle   <= ws[1] && wd[10];                   // C4
                        r_ktx_idx     <= wm(r_ktx_idx, wd, ws) & M_KTX_IDX; // C4: idx
                    end
                    A_NG_KTX_CFG:  r_ng_ktx_cfg  <= wm(r_ng_ktx_cfg, wd, ws) & M_NG_KTX_CFG;  // C4
                    A_NG_TA:       r_ng_ta       <= wm(r_ng_ta, wd, ws) & M_S16;            // C4
                    A_NG_PEGEL:    r_ng_pegel    <= wm(r_ng_pegel, wd, ws) & M_NG_PEGEL;    // C4
                    A_NG_STELL_AB: begin                                    // C4: Bytes ohne WSTRB: nach stell_done
                        r_stell_ab  <= wm(stell_hw, wd, ws) & M_STELL_AB;
                        ng_stell_wr <= (ws != 4'd0);
                    end
                    A_NG_MITTEL_LO: r_mittel_lo  <= wm(r_mittel_lo, wd, ws);                // C4
                    A_NG_MITTEL_HI: r_mittel_hi  <= wm(r_mittel_hi, wd, ws);                // C4
                    A_RX_SOND:     r_rx_sond     <= wm(r_rx_sond, wd, ws) & M_RX_SOND;      // C4
                    A_UE_TON:     r_ue_ton      <= wm(ue_ton_hw, wd, ws) & M_UE_TON;       // C2: Bytes ohne WSTRB: nach ue_sr_done
                    A_NG_TON:      r_ng_ton      <= wm(r_ng_ton, wd, ws) & M_NG_TON;        // C2
                    A_NG_HARQ:     ng_harq_clr   <= ws[3] && wd[31];                        // C2
                    A_NG_SYNC: begin                                        // C3: [31] neu als Puls, braucht WSTRB[3]
                        r_ng_sync   <= wm(r_ng_sync, wd, ws) & M_NG_SYNC;
                        ng_sync_neu <= ws[3] && wd[31];
                    end
                    default: ;
                endcase
            end

            // ---------------- Sendeprotokoll (Hardware hat Vorrang vor Deskriptor-Schreiben)
            if (lat_stb) begin
                if (!lat_par) begin
                    for (k = 0; k < 4; k = k + 1)
                        if (lat_mask[k]) begin
                            lat_desc0_r[8*k +: 8] <= lat_took ? r_tx_desc0[8*k +: 8] : 8'd0;
                            r_tx_desc0[8*k + 7]   <= 1'b0;
                        end
                    if (lat_mask[4]) begin                                  // C1: begin/end, + SW_TAB0, RX_DESC0; C3 Stufe 3: ohne ASSIGN0
                        lat_sw0_r     <= lat_took ? {r_sw_tab0[31:24], r_sw_tab0[12], r_sw_tab0[22:16], r_sw_tab0[11:0]} : 28'd0;   // C3: + sb_l, sb_valid
                        lat_rxd0_r    <= lat_took ? {r_rx_desc0_hi, r_rx_desc0_lo} : RXD_KEIN;
                        r_sw_tab0[3]  <= 1'b0;                              // valid0 ... valid2 im Schatten loeschen
                        r_sw_tab0[7]  <= 1'b0;
                        r_sw_tab0[11] <= 1'b0;
                        r_sw_tab0[12] <= 1'b0;                              // C3: sb_valid beim Latch löschen (Parität 0)
                        lat_sond0_r   <= lat_took ? {r_rx_sond[7], r_rx_sond[5:0]} : 7'd0;          // C4
                        r_rx_sond[7]  <= 1'b0;                              // C4: valid0 beim Latch löschen
                    end
                end else begin
                    for (k = 0; k < 4; k = k + 1)
                        if (lat_mask[k]) begin
                            lat_desc1_r[8*k +: 8] <= lat_took ? r_tx_desc1[8*k +: 8] : 8'd0;
                            r_tx_desc1[8*k + 7]   <= 1'b0;
                        end
                    if (lat_mask[4]) begin                                  // C1: begin/end, + SW_TAB1, RX_DESC1; C3 Stufe 3: ohne ASSIGN1
                        lat_sw1_r     <= lat_took ? {r_sw_tab1[31:24], r_sw_tab1[12], r_sw_tab1[22:16], r_sw_tab1[11:0]} : 28'd0;   // C3: + sb_l, sb_valid
                        lat_rxd1_r    <= lat_took ? {r_rx_desc1_hi, r_rx_desc1_lo} : RXD_KEIN;
                        r_sw_tab1[3]  <= 1'b0;
                        r_sw_tab1[7]  <= 1'b0;
                        r_sw_tab1[11] <= 1'b0;
                        r_sw_tab1[12] <= 1'b0;                              // C3: sb_valid beim Latch löschen (Parität 1)
                        lat_sond1_r   <= lat_took ? {r_rx_sond[15], r_rx_sond[13:8]} : 7'd0;        // C4
                        r_rx_sond[15] <= 1'b0;                              // C4: valid1 beim Latch löschen
                    end
                end
                // C3 Stufe 3: lat_mask[5] (UE_ULCTRL -> lat_ulctrl) entfällt
                if (lat_took)
                    late_r <= 1'b0;
                if (lat_last) begin
                    if (!lat_par) begin
                        pending_r[0] <= 1'b0;
                        open_r[0]    <= 1'b0;
                    end else begin
                        pending_r[1] <= 1'b0;
                        open_r[1]    <= 1'b0;
                    end
                end
            end
            if (lat_miss) begin
                late_r <= 1'b1;
                if (cnt_late8_r != 8'hFF)
                    cnt_late8_r <= cnt_late8_r + 8'd1;
            end
            if (open_stb) begin
                if (!open_par) begin
                    open_r[0]    <= 1'b1;
                    pending_r[0] <= 1'b0;
                end else begin
                    open_r[1]    <= 1'b1;
                    pending_r[1] <= 1'b0;
                end
            end
            if (commit_ok[0])
                pending_r[0] <= 1'b1;
            if (commit_ok[1])
                pending_r[1] <= 1'b1;
            if (commit_bad != 2'b00)
                late_r <= 1'b1;
            if (commit_bad[0]) begin
                r_tx_desc0[7] <= 1'b0; r_tx_desc0[15] <= 1'b0; r_tx_desc0[23] <= 1'b0; r_tx_desc0[31] <= 1'b0;
                r_sw_tab0[3] <= 1'b0; r_sw_tab0[7] <= 1'b0; r_sw_tab0[11] <= 1'b0;             // C1
                r_sw_tab0[12] <= 1'b0;                                      // C3: sb_valid bei verworfenem COMMIT (Parität 0)
                r_rx_sond[7]  <= 1'b0;                                      // C4: RX_SOND.valid0 ebenso
            end
            if (commit_bad[1]) begin
                r_tx_desc1[7] <= 1'b0; r_tx_desc1[15] <= 1'b0; r_tx_desc1[23] <= 1'b0; r_tx_desc1[31] <= 1'b0;
                r_sw_tab1[3] <= 1'b0; r_sw_tab1[7] <= 1'b0; r_sw_tab1[11] <= 1'b0;             // C1
                r_sw_tab1[12] <= 1'b0;                                      // C3: sb_valid bei verworfenem COMMIT (Parität 1)
                r_rx_sond[15] <= 1'b0;                                      // C4: RX_SOND.valid1 ebenso
            end
        end
    end
endmodule

`default_nettype wire
