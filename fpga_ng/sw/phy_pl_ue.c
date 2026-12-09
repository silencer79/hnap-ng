/* phy_pl_ue.c - UE-Andockschicht: ersetzt H/phy/phy_ue.c gegenueber der unveraenderten MAC (ARCH §9, AP-50)
 *
 * MAC -> PL (gleiche Signaturen wie H/phy/phy_ue.h:100-105):
 *   phy_ue_set_mcs_dl                Schatten phy->mcs_dl -> UE_ID.stufe_dl (über die Index-Tafel)
 *   phy_ue_reset_symbol_allocation   Deskriptor- und ULCTRL-Schatten der Paritaet loeschen
 *   phy_map_ulslot                   Kanalbytes -> TXMEM[Paritaet][Slot], Deskriptor in den Schatten
 *   phy_map_ulctrl                   3 Bytes -> UE_ULCTRL-Schatten {bytes, valid, slot, parity}
 * PL -> MAC (pl_ue_handle_irq):
 *   DLCTRL   -> UE_DLCTRL: erst mac_ue_set_assignments, dann mac_ue_run_scheduler (ARCH §9, Zeile 7;
 *               H/runtime/client.c:136-141); danach TX_DESCp, UE_ULCTRL, COMMIT[p] (p = UE_DLCTRL.sf[0]).
 *               Spiegel fuer die MAC: tx_subframe = (sf - 1) mod 8 (ARCH §2.3), damit (tx_subframe+1) % 2 = p.
 *               Random Access: beim DLCTRL von Subframe 1, solange nicht assoziiert, UE_RACH.send_ra mit
 *               rachuserid (rand() % 16 beim Versuch 0) und rach_try_cnt (je Burst +1), H/phy/phy_ue.c:463-468.
 *   RXQ      -> Typ 0/1 mac_ue_rx_channel (Unicast/Broadcast), Typ 2 Sync-Info (bs_rxgain/bs_txgain)
 *   nach jedem MAC-Aufruf: phy->userid, mac_ue_is_associated(), phy->mcs_dl -> UE_ID; mac->timing_advance ->
 *   TIMING_ADVANCE (bei Verbindungsende 0, H/mac/mac_ue.c:133,204); ARCH §9 Zeilen 3-5.
 * Zeitschutz: der Lauf schreibt nur, solange die Sendezeitbasis (TB_TX) noch im UL-Subframe vor dem
 * Ziel-Subframe und vor dem ersten Latch-Punkt steht; sonst kein COMMIT (die PL meldet late_commit, wenn das
 * DLCTRL einen Slot zugewiesen hatte).
 *
 * HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.6, §1.7): phy->mcs_dl und das "mcs" von phy_map_ulslot sind Indizes
 * 0 ... 14 der Index-Tafel (pl_tbs.c); UE_ID.stufe_dl und TX_DESC.stufe bekommen die Stufe. Die MAC selbst prüft
 * gegen 15 (mac_ue.c-Kopie im Build, sw/Makefile). Broadcast empfängt die PL mit NG_CFG.bc_stufe (pl_common.c).
 *
 * Rückfallregel der DL-Stufe (Stand M2, ng/tb/m2 Lauf sys_strecke): die MAC des UE schaltet die DL-Stufe um, sobald sie
 * die Nachricht dl_mcs_info liest, die BS erst mit der Quittung (H/mac/mac_ue.c:96-110, mac_bs.c:230-234). Geht die eine
 * Quittung verloren, sendet die BS weiter mit der alten Stufe (und nach MAX_RESPONSE_TIME = 32 Unterrahmen gibt sie auf),
 * das UE dekodiert mit der neuen - kein DL-Paket stimmt mehr, auch keine wiederholte Nachricht, und nichts löst das
 * auf. Deshalb hier, ohne die MAC zu ändern: nach cfg.dl_rueckfall Unicast-Paketen der eigenen DL-Stufe in Folge mit
 * falscher Prüfsumme stellt die Andockschicht die DL-Stufe auf den Wert vor dem letzten Wechsel zurück (phy->mcs_dl,
 * mac->dl_mcs, UE_ID); stimmt auch damit kein Paket, nach ebenso vielen wieder hin. Ist die BS noch beim Wiederholen,
 * liest das UE die Nachricht erneut und quittiert erneut; sonst fragt hnap_pl die Stufe nach 16 Rahmen neu an
 * (hnap_pl_main.c, mac->dl_mcs weicht dann vom Wunsch ab).
 * Schonfrist (cfg.dl_schonfrist, Vorgabe 0 = aus): nach einem Wechsel der DL-Stufe zählen die Fehlpakete erst nach so
 * vielen DLCTRL. Geprüft und nicht eingeschaltet (ng/tb/m2 Läufe rf_a … rf_d, ng/fpga/einbau_m2.md §10): mit 8 löst die
 * Regel beim Start mit -m/-u trotzdem aus, und bei verlorener Quittung endet das UE in der alten statt der neuen Stufe.
 *
 * Anmeldung verloren (nach dem Funkversuch M2): weist die BS dem angemeldeten UE cfg.anmeldung_verloren DLCTRL in Folge
 * nichts zu (eine BS, die es kennt, gibt ihm in jedem Rahmen einen ULCTRL-Schlitz), gilt die Anmeldung als verloren und
 * das UE meldet sich mit RA neu an - so findet es nach einem Neustart der BS-Software wieder hinein.
 */
#include "phy_pl.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

PhyUE pl_ue_phy(pl_ue *ue) { return &ue->phy; }
pl_ue *pl_ue_from_phy(PhyUE phy) { return (pl_ue *)(void *)phy; }

pl_ue *pl_ue_create(pl_dev *dev, MacUE mac, const pl_cfg *cfg)
{
    pl_ue *u = calloc(1, sizeof *u);
    if (!u) return NULL;
    u->dev = dev;
    u->mac = mac;
    if (cfg) u->cfg = *cfg; else pl_cfg_default(&u->cfg);
    u->phy.common = pl_common_alloc();
    u->phy.mac = mac;
    u->phy.mac_rx_cb = mac_ue_rx_channel;
    u->phy.rachuserid = -1;                    /* wie phy_ue_init (H/phy/phy_ue.c:77-79) */
    u->phy.rach_try_cnt = 0;
    u->phy.userid = -1;
    u->phy.mcs_dl = 0;
    u->phy.bs_rxgain = -128;
    u->phy.bs_txgain = -128;
    return u;
}

void pl_ue_destroy(pl_ue *u)
{
    if (!u) return;
    free(u->phy.common);
    free(u);
}

int pl_ue_start(pl_ue *u)
{
    u->ue_id_wr = 0;
    u->ta_wr = 0;
    u->ue_rach_wr = 0;
    int r = pl_init_common(u->dev, &u->cfg, 0x3u,
                           PL_IRQ_RXQ_NE | PL_IRQ_DLCTRL | PL_IRQ_SYNC_GAIN | PL_IRQ_SYNC_LOSS | PL_IRQ_LATE | PL_IRQ_ERR);
    /* NG: pl_init_common hat UE_ID = 0 geschrieben, das wäre Stufe 0; die MAC beginnt mit Index 0 = Stufe 2 */
    if (r == 0) pl_ue_sync_regs(u);
    return r;
}

/* Schatten -> Register (ARCH §9: "nach jedem mac_ue_rx_channel nach UE_ID/UE_RACH spiegeln",
 * "UE_ID.associated nach jedem MAC-Aufruf", "TIMING_ADVANCE nach jedem mac_ue_rx_channel, bei Verbindungsende 0") */
void pl_ue_sync_regs(pl_ue *u)
{
    int assoc = mac_ue_is_associated(u->mac) ? 1 : 0;
    unsigned uid = (u->phy.userid >= 0) ? ((unsigned)u->phy.userid & 15u) : 0u;
    unsigned st = pl_ng_stufe(u->phy.mcs_dl);       /* mcs_dl < 15 (phy_ue_set_mcs_dl) */
    if (st >= PL_NG_STUFEN) st = pl_ng_stufe(0);
    uint32_t id = HNAP_FLD_PREP(HNAP_UE_ID_USERID, uid) | HNAP_FLD_PREP(HNAP_UE_ID_ASSOCIATED, assoc) |
                  HNAP_FLD_PREP(HNAP_UE_ID_STUFE_DL, st);
    if (id != u->ue_id_wr) { pl_wr(u->dev, HNAP_REG_UE_ID, id); u->ue_id_wr = id; }
    uint32_t ta = 0u;
    if (assoc) {
        /* AP-60: der Zeitvorhalt aus rach_timing legt das Nutzsymbol genau auf den Fensteranfang der BS (kein Backoff,
         * ARCH §5.4); am Geraet gemessen traegt die Strecke bei 1...4 Abtastwerten spaeterem Senden, bei 0 nur am Rand. */
        int t = (int)mac_ue_get_timing_advance(u->mac) + u->cfg.ta_korr;
        if (t < 0) t = 0;
        ta = (uint32_t)t & 0x1FFFu;
    }
    if (ta != u->ta_wr) { pl_wr(u->dev, HNAP_REG_TIMING_ADVANCE, ta); u->ta_wr = ta; }
    if (assoc != u->assoc_alt && (!assoc || u->phy.userid >= 0)) {   /* die MAC setzt die Nutzernummer nach is_associated */
        /* am Gerät sichtbar: Anmeldung und der von der BS gemeldete Zeitvorhalt (= rach_timing, Soll 0 ... 32) */
        if (assoc)
            printf("[PL UE] angemeldet als Nutzer %u, Zeitvorhalt der BS %d Abtastwerte, ta_korr %+d -> TIMING_ADVANCE %u, "
                   "UL_OFFSET_SMP %d\n", uid, (int)mac_ue_get_timing_advance(u->mac), u->cfg.ta_korr, (unsigned)ta,
                   u->cfg.ul_offset_smp);
        else
            printf("[PL UE] Anmeldung beendet\n");
        u->assoc_alt = assoc;
    }
    if (assoc && (u->ue_rach_wr & HNAP_UE_RACH_SEND_RA_MASK)) {
        /* assoziiert: einen noch ausstehenden RA-Burst zuruecknehmen */
        pl_wr(u->dev, HNAP_REG_UE_RACH, 0);
        u->ue_rach_wr = 0;
    }
}

/* ------------------------------------------------------------------ MAC -> PL */
int phy_ue_set_mcs_dl(PhyUE phy, uint mcs)
{
    if (mcs < PL_NG_STUFEN) {                       /* Index 0 ... 14 (HNAP: NUM_MCS_SCHEMES = 7) */
        pl_ue *u = pl_ue_from_phy(phy);
        if (mcs != phy->mcs_dl) {                   /* Rückfallregel: Stufe vor dem Wechsel merken */
            u->dl_idx_alt = phy->mcs_dl;
            u->dl_bad_folge = 0;
            u->dl_schonung = u->cfg.dl_schonfrist;  /* die BS schaltet erst mit der Quittung um */
        }
        phy->mcs_dl = mcs;
        pl_ue_sync_regs(u);
        return 1;
    }
    return 0;
}

void phy_ue_reset_symbol_allocation(PhyUE phy, uint subframe)
{
    pl_ue *u = pl_ue_from_phy(phy);
    if (u->run_active && (subframe & 1u) == u->run_par) {
        u->run_desc = 0;
        u->run_ulctrl = 0;
    }
}

/* letztes Sendesymbol (ausschliesslich) des Vorgaenger-Subframes, bis zu dem geschrieben werden darf:
 * erster Latch-Punkt = LATCH_LEAD Symbole + PTT.lead + 1 Abtastwerte vor Symbol 0, ein Symbol Reserve */
static unsigned ue_last_sym(const pl_ue *u)
{
    unsigned lead = HNAP_FLD_GET(u->cfg.ptt, HNAP_PTT_LEAD);
    return SUBFRAME_LEN - u->cfg.latch_lead - (lead + 1u + 67u) / 68u - 1u;
}

static int ue_run_check(pl_ue *u)
{
    if (!u->run_active || !u->run_ok) return 0;
    uint32_t now = pl_rd(u->dev, HNAP_REG_TB_TX);
    if (pl_tb_sf(now) != (u->run_sf + FRAME_LEN - 1u) % FRAME_LEN || pl_tb_sym(now) >= ue_last_sym(u)) {
        u->run_ok = 0;
        u->st.sched_late_abort++;
        return 0;
    }
    return 1;
}

int phy_map_ulslot(PhyUE phy, LogicalChannel chan, uint subframe, uint8_t slot_nr, uint mcs)
{
    pl_ue *u = pl_ue_from_phy(phy);
    unsigned st = pl_ng_stufe(mcs);                 /* Index -> Stufe, PL_NG_KEINE ab Index 15 */
    if (st >= PL_NG_STUFEN || chan->payload_len != pl_ng_tbs_bytes(st) || slot_nr > 3) {
        printf("Error: Wrong TBS\n");               /* wie H/phy/phy_ue.c:654-657 */
        return -1;
    }
    if (!u->run_active || (subframe & 1u) != u->run_par) {
        fprintf(stderr, "[PL UE] phy_map_ulslot ausserhalb des Scheduler-Laufs (Paritaet %u)\n", subframe & 1u);
        return -1;
    }
    if (!ue_run_check(u)) return 0;
    pl_write_txmem(u->dev, u->run_par, slot_nr, chan->data, chan->payload_len);
    u->run_desc &= ~(0xFFu << (8 * slot_nr));
    u->run_desc |= pl_ng_desc_byte(st, 0) << (8 * slot_nr);   /* rv = 0 bis Stufe B */
    return 0;
}

int phy_map_ulctrl(PhyUE phy, LogicalChannel chan, uint subframe, uint8_t slot_nr)
{
    pl_ue *u = pl_ue_from_phy(phy);
    if (chan->payload_len != 3 || slot_nr > 1) {
        printf("Error: Wrong TBS\n");               /* wie H/phy/phy_ue.c:589-592 */
        return -1;
    }
    if (!u->run_active || (subframe & 1u) != u->run_par) {
        fprintf(stderr, "[PL UE] phy_map_ulctrl ausserhalb des Scheduler-Laufs\n");
        return -1;
    }
    /* ein Register fuer beide ULCTRL-Symbole (ap22.md §4): die MAC schreibt dieselben Bytes in jeden
     * zugewiesenen ULCTRL-Slot; die BS-MAC weist einem Nutzer je Subframe hoechstens einen zu */
    u->run_ulctrl = (uint32_t)chan->data[0] | (uint32_t)chan->data[1] << 8 | (uint32_t)chan->data[2] << 16 |
                    HNAP_UE_ULCTRL_VALID_MASK | HNAP_FLD_PREP(HNAP_UE_ULCTRL_SLOT, slot_nr) |
                    HNAP_FLD_PREP(HNAP_UE_ULCTRL_PARITY, u->run_par);
    return 0;
}

/* ------------------------------------------------------------------ PL -> MAC */
/* Anmeldung verloren (Kopf dieser Datei): angemeldet, aber cfg.anmeldung_verloren DLCTRL in Folge ohne eigene Zuweisung
 * - die BS kennt das UE nicht mehr. Wie die MAC bei session_end (H/mac/mac_ue.c:130-136): nicht angemeldet, kein
 * Zeitvorhalt, keine Nutzernummer; beim nächsten DLCTRL von Unterrahmen 1 folgt der RA-Burst (ue_dlctrl). */
static void ue_anmeldung_pruefen(pl_ue *u, const uint8_t *dl, const uint8_t *ul, const uint8_t *uc)
{
    if (!u->cfg.anmeldung_verloren || !mac_ue_is_associated(u->mac)) { u->ohne_zuweisung = 0; return; }
    int eigen = 0;
    for (int i = 0; i < MAC_DLDATA_SLOTS; i++) eigen |= (dl[i] == 1);
    for (int i = 0; i < MAC_ULDATA_SLOTS; i++) eigen |= (ul[i] != 0);
    for (int i = 0; i < MAC_ULCTRL_SLOTS; i++) eigen |= (uc[i] != 0);
    if (eigen) { u->ohne_zuweisung = 0; return; }
    if (++u->ohne_zuweisung < u->cfg.anmeldung_verloren) return;
    printf("[PL UE] Anmeldung verloren: %u DLCTRL in Folge ohne Zuweisung für Nutzer %d (BS neu gestartet?) - neue "
           "Anmeldung mit RA\n", u->ohne_zuweisung, u->phy.userid);
    u->ohne_zuweisung = 0;
    u->st.anmeldung_verloren++;
    u->mac->is_associated = 0;
    u->mac->timing_advance = 0;
    u->mac->userid = 0;
    u->phy.userid = -1;
    pl_ue_sync_regs(u);
}

static void ue_dlctrl(pl_ue *u)
{
    uint32_t d = pl_rd(u->dev, HNAP_REG_UE_DLCTRL);
    unsigned sf = HNAP_FLD_GET(d, HNAP_UE_DLCTRL_SF);
    uint8_t dl[MAC_DLDATA_SLOTS], ul[MAC_ULDATA_SLOTS], uc[MAC_ULCTRL_SLOTS];
    u->st.irq_dlctrl++;
    for (int i = 0; i < 4; i++) dl[i] = (uint8_t)((d >> (2 * i)) & 3u);
    for (int i = 0; i < 4; i++) ul[i] = (uint8_t)((d >> (8 + i)) & 1u);
    for (int i = 0; i < 2; i++) uc[i] = (uint8_t)((d >> (12 + i)) & 1u);
    if (HNAP_FLD_GET(d, HNAP_UE_DLCTRL_CRC_OK)) {
        if (u->dl_schonung) u->dl_schonung--;
        ue_anmeldung_pruefen(u, dl, ul, uc);
    }
    pl_ue_sync_regs(u);
    /* Zeitlage: Sendezeitbasis im UL-Subframe sf-1 vor dem ersten Latch-Punkt von sf? */
    uint32_t now = pl_rd(u->dev, HNAP_REG_TB_TX);
    u->phy.common->rx_subframe = sf;
    u->phy.common->rx_symbol = DLCTRL_LEN;
    if (pl_tb_sf(now) != (sf + FRAME_LEN - 1u) % FRAME_LEN || pl_tb_sym(now) >= ue_last_sym(u)) {
        u->st.sched_late_skip++;
    } else {
        u->run_active = 1;
        u->run_ok = 1;
        u->run_sf = sf;
        u->run_par = sf & 1u;
        u->run_desc = 0;
        u->run_ulctrl = 0;
        /* Spiegel fuer die MAC (H/mac/mac_ue.c:186) */
        u->phy.common->tx_subframe = (sf + FRAME_LEN - 1u) % FRAME_LEN;
        u->phy.common->tx_symbol = SUBFRAME_LEN - DL_UL_SHIFT + DLCTRL_LEN;
        mac_ue_set_assignments(u->mac, dl, ul, uc);
        if (u->hook_pre_sched) u->hook_pre_sched(u->hook_arg, u, sf);
        mac_ue_run_scheduler(u->mac);
        u->st.sched_runs++;
        pl_ue_sync_regs(u);
        if (ue_run_check(u)) {
            unsigned p = u->run_par;
            pl_wr(u->dev, p ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, u->run_desc);
            pl_wr(u->dev, HNAP_REG_UE_ULCTRL, u->run_ulctrl);
            if (ue_run_check(u)) {
                pl_wr(u->dev, HNAP_REG_COMMIT, 1u << p);
                u->st.commits++;
            }
        }
        u->run_active = 0;
        if (u->hook_post_sched) u->hook_post_sched(u->hook_arg, u, sf);
    }
    /* Random Access in jedem Frame, solange nicht assoziiert (H/phy/phy_ue.c:517-533, ARCH §8.4): der Burst
     * liegt in UL-Subframe 0 (DL-Subframe 1, Symbol 16..19); ausgeloest beim DLCTRL von Subframe 1 */
    if (sf == 1 && !mac_ue_is_associated(u->mac)) {
        uint32_t r = pl_rd(u->dev, HNAP_REG_UE_RACH);
        if (!(r & HNAP_UE_RACH_SEND_RA_MASK)) {          /* voriger Burst gesendet (send_ra selbstloeschend) */
            if (u->phy.rach_try_cnt == 0) u->phy.rachuserid = rand() % MAX_USER;
            uint32_t v = HNAP_FLD_PREP(HNAP_UE_RACH_RACHUSERID, (unsigned)u->phy.rachuserid & 0xFFu) |
                         HNAP_FLD_PREP(HNAP_UE_RACH_RACH_TRY_CNT, (unsigned)u->phy.rach_try_cnt & 0xFFu) |
                         HNAP_UE_RACH_SEND_RA_MASK;
            pl_wr(u->dev, HNAP_REG_UE_RACH, v);
            u->ue_rach_wr = v;
            u->phy.rach_try_cnt++;
            u->st.ra_sent++;
        }
    }
}

/* Rückfallregel der DL-Stufe (Kopf dieser Datei): gezählt werden nur Unicast-Pakete, die mit der Stufe dekodiert
 * wurden, die die Software gerade führt (ein Paket aus der Zeit vor einem Wechsel zählt nicht). */
static void ue_dl_rueckfall(pl_ue *u, const pl_pkt *p)
{
    if (!p->ng || p->type != PL_PKT_DL_UNI || !u->cfg.dl_rueckfall) return;
    if (p->stufe != pl_ng_stufe(u->phy.mcs_dl)) return;
    if (p->crc_ok) { u->dl_bad_folge = 0; return; }
    if (u->dl_schonung) return;                     /* Schonfrist nach dem Wechsel (cfg.dl_schonfrist) */
    if (++u->dl_bad_folge < u->cfg.dl_rueckfall || u->dl_idx_alt == u->phy.mcs_dl || u->dl_idx_alt >= PL_NG_STUFEN) return;
    unsigned neu = u->dl_idx_alt;
    printf("[PL UE] DL-Stufe %u: %u Pakete in Folge mit falscher Prüfsumme - zurück auf Stufe %u (Quittung des "
           "Stufenwechsels bei der BS nicht angekommen?)\n", pl_ng_stufe(u->phy.mcs_dl), u->dl_bad_folge, pl_ng_stufe(neu));
    u->dl_idx_alt = u->phy.mcs_dl;
    u->dl_bad_folge = 0;
    u->phy.mcs_dl = neu;
    u->mac->dl_mcs = (uint8_t)neu;                  /* hnap_pl fragt den Wunsch dann nach 16 Rahmen neu an */
    u->st.dl_rueckfall++;
    pl_ue_sync_regs(u);
}

static void ue_channel(pl_ue *u, const pl_pkt *p)
{
    LogicalChannel chan = lchan_create(p->len, CRC16);
    if (!chan) return;
    memcpy(chan->data, p->b, p->len);
    u->phy.common->rx_subframe = p->sf;
    mac_ue_rx_channel(u->mac, chan, p->type == PL_PKT_DL_BRC);   /* gibt chan frei */
    pl_ue_sync_regs(u);
}

static void ue_drain_rxq(pl_ue *u)
{
    static pl_pkt p;
    uint32_t lvl = pl_rd(u->dev, HNAP_REG_RXQ_LEVEL);
    while (lvl) {
        int r = pl_read_pkt(u->dev, &p, &lvl);
        if (r < 0) { fprintf(stderr, "[PL UE] RXQ: Paketanfang fehlt (W0 0x%08x)\n", p.w[0]); break; }
        if (r == 0) break;
        u->st.pkt[p.type]++;
        if (!p.crc_ok) u->st.pkt_crc_bad[p.type]++;
        u->st.pkt_bytes += p.len;
        pl_stats_ng(&u->st, &p);                        /* nur 0xA6: Stufe, Durchläufe, SNR, tau */
        switch (p.type) {
        case PL_PKT_DL_UNI:
        case PL_PKT_DL_BRC:
            ue_channel(u, &p);
            ue_dl_rueckfall(u, &p);
            break;
        case PL_PKT_SYNCINFO:
            if (p.crc_ok && p.len >= 2) {                /* H/phy/phy_ue.c:341-346 */
                u->phy.bs_rxgain = (int8_t)p.b[0];
                u->phy.bs_txgain = (int8_t)p.b[1];
            }
            break;
        case PL_PKT_OVF: u->st.ovf_marks++; break;
        default: break;                                   /* DLCTRL-Paket: Auswertung ueber UE_DLCTRL */
        }
        if (u->hook_post_rx) u->hook_post_rx(u->hook_arg, u, &p);
        if (!lvl) lvl = pl_rd(u->dev, HNAP_REG_RXQ_LEVEL);
    }
}

void pl_ue_handle_irq(pl_ue *u, uint32_t st)
{
    u->st.irq++;
    pl_wr(u->dev, HNAP_REG_IRQ_STATUS, st & ~PL_IRQ_RXQ_NE);
    if (st & (PL_IRQ_LATE | PL_IRQ_ERR)) {
        uint32_t e = pl_rd(u->dev, HNAP_REG_ERR_STATUS);
        pl_wr(u->dev, HNAP_REG_ERR_STATUS, e);
        pl_stats_err(&u->st, e);                        /* ODER-Merker und Zähler je Bit */
        if (st & PL_IRQ_LATE) u->st.irq_late++;
        if (st & PL_IRQ_ERR) u->st.irq_err++;
    }
    if (st & PL_IRQ_SYNC_GAIN) { u->synced = 1; u->st.irq_sync_gain++; }
    if (st & PL_IRQ_SYNC_LOSS) { u->synced = 0; u->st.irq_sync_loss++; }
    /* zuerst Empfangenes (aeltere Ereignisse), dann das DLCTRL und der Scheduler */
    if (st & PL_IRQ_RXQ_NE) { u->st.irq_rxq++; ue_drain_rxq(u); }
    if (st & PL_IRQ_DLCTRL) ue_dlctrl(u);
    if (st & PL_IRQ_RXQ_NE) {
        ue_drain_rxq(u);
        pl_wr(u->dev, HNAP_REG_IRQ_STATUS, PL_IRQ_RXQ_NE);
    }
}
