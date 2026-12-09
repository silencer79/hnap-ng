/* phy_pl_bs.c - BS-Andockschicht: ersetzt H/phy/phy_bs.c gegenueber der unveraenderten MAC (ARCH §9, AP-50)
 *
 * MAC -> PL (gleiche Signaturen wie H/phy/phy_bs.h:78-82):
 *   phy_map_dlslot        Kanalbytes -> TXMEM[Paritaet][Slot], Deskriptor {valid, mcs} in den Schatten
 *   phy_assign_dlctrl_*   Zuweisungs-Nibbles in den Schatten
 *   phy_map_dlctrl        ASSIGNp_LO/HI, TX_DESCp, SCHED_SNAP erneut lesen, COMMIT[p]
 * PL -> MAC (pl_bs_handle_irq):
 *   SF_TICK  -> SCHED_SNAP; der MAC wird (tx_subframe, tx_symbol) = (K, 0) gezeigt, K = Schnappschuss + 1
 *               (ARCH §2.3: Zielsubframe nie aus dem laufenden Zaehler); mac_bs_run_scheduler
 *   RXQ      -> Typ 4/5 mac_bs_rx_channel; Typ 6 mac_bs_add_new_ue + CTX_CMD binden + USERTAB
 *   nach jedem Scheduler-Lauf und jedem mac_bs_rx_channel: USERTAB aus mac->UE[] (ARCH §9, Zeile 1)
 * Nutzer entfernen: die MAC ruft ofdmframesync_destroy(ue->fs) (H/mac/mac_bs.c:55); fs ist hier ein Handle
 * der Andockschicht, pl_fs_shim.c faengt den Aufruf ab (CTX_CMD loeschen, USERTAB.valid = 0) - ohne MAC-Patch.
 * Rueckfall mit Patch (sw/patch/mac_bs_ctxidx.patch): ue_destroy ruft pl_bs_release_receiver().
 *
 * Zeitschutz (PLAN AP-50 [Review]: "verzoegerter Scheduler-Lauf fuehrt zu late_commit und nicht zu einem
 * Schreiben in die laufende Paritaet"): geschrieben wird nur, solange TB_TX noch im Subframe des
 * SCHED_SNAP vor dem Latch-Punkt steht; vor dem COMMIT wird SCHED_SNAP erneut gelesen (ARCH §8.4).
 *
 * HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.6, §1.7): "mcs" der MAC ist ein Index in die Index-Tafel (pl_tbs.c);
 * TX_DESC bekommt je Slot {valid, stufe[3:0], rv[1:0] = 0, 0}, USERTAB {valid, ul_stufe[3:0]}. Grenze 15 Stufen.
 * Prüfmuster (--ng-muster STUFE, cfg.ng_muster >= 0): statt des MAC-Schedulers belegt jeder SF_TICK alle
 * DL-Schlitze des Ziel-Subframes (in Subframe 0 nur 0-2, Slot 3 trägt dort den Sync-Block) mit pl_ng_muster in der
 * gewählten Stufe; die DLCTRL-Zuweisung bleibt USER_UNUSED (kein UE dekodiert die Schlitze, Meilenstein M1:
 * Aufzeichnung mit iqcap, Dekodierung offline), UL und ULCTRL bleiben leer.
 * Nach dem Funkversuch M2: Zeitlage tau je Nutzer aus den UL-Paketen 0xA6; pl_bs_tau_pruefen (hnap_pl alle 10 s) warnt,
 * wenn das Mittel außerhalb -12 ... +4 Achtel liegt, und nennt das passende --ta-korr des UE.
 */
#include "phy_pl.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ------------------------------------------------------------------ Kontext-Handles (ofdmframesync der MAC) */
#define PL_FS_POOL 32
#define PL_FS_MAGIC 0x484E4643u            /* "HNFC" */
struct pl_fs_s {
    uint32_t magic;
    int      used;
    int      ctx;                          /* Kontextindex = userid (CTX_CMD), -1 = noch nicht gebunden */
    pl_bs   *bs;
};
static struct pl_fs_s g_fs_pool[PL_FS_POOL];

static struct pl_fs_s *fs_alloc(pl_bs *b)
{
    for (int i = 0; i < PL_FS_POOL; i++)
        if (!g_fs_pool[i].used) {
            g_fs_pool[i].magic = PL_FS_MAGIC;
            g_fs_pool[i].used = 1;
            g_fs_pool[i].ctx = -1;
            g_fs_pool[i].bs = b;
            return &g_fs_pool[i];
        }
    return NULL;
}
static void fs_free(struct pl_fs_s *h) { h->used = 0; h->ctx = -1; h->bs = NULL; }

/* gehoert der Zeiger zur Andockschicht? (nur Adressvergleich, kein Zugriff auf fremden Speicher) */
int pl_fs_is_own(const void *q)
{
    const struct pl_fs_s *h = (const struct pl_fs_s *)q;
    return h >= &g_fs_pool[0] && h < &g_fs_pool[PL_FS_POOL] && h->magic == PL_FS_MAGIC && h->used;
}

/* USERTAB-Wort lesen und auf ctx_valid warten (CTX_CMD dauert 128 Takte, ein zweiter Befehl in dieser Zeit
 * ginge verloren, AP-26 A3) */
static int wait_ctx_valid(pl_bs *b, unsigned uid, int want)
{
    for (int i = 0; i < 256; i++) {
        uint32_t v = pl_rd(b->dev, HNAP_WIN_USERTAB_OFFSET + 4 * uid);
        if (((v & HNAP_USERTAB_CTX_VALID_MASK) != 0) == (want != 0)) return 0;
        pl_sleep_us(b->dev, 1);
    }
    b->st.ctx_timeout++;
    return -1;
}

static void ctx_cmd(pl_bs *b, unsigned uid, unsigned cmd)
{
    pl_wr(b->dev, HNAP_REG_CTX_CMD, HNAP_FLD_PREP(HNAP_CTX_CMD_USERID, uid) | HNAP_FLD_PREP(HNAP_CTX_CMD_CMD, cmd));
}

static void usertab_write(pl_bs *b, unsigned uid, uint32_t v)
{
    pl_wr(b->dev, HNAP_WIN_USERTAB_OFFSET + 4 * uid, v);
    b->ut_wr[uid] = v;
    b->st.usertab_wr++;
}

/* Nutzer entfernen (aus ofdmframesync_destroy bzw. pl_bs_release_receiver) */
void pl_fs_release(void *q)
{
    struct pl_fs_s *h = (struct pl_fs_s *)q;
    pl_bs *b = h->bs;
    if (b && h->ctx >= 2 && h->ctx < (int)HNAP_USERTAB_ENTRIES) {
        unsigned uid = (unsigned)h->ctx;
        ctx_cmd(b, uid, 2);                       /* Kontext loeschen */
        wait_ctx_valid(b, uid, 0);
        usertab_write(b, uid, 0);                 /* valid = 0 */
        b->st.ctx_delete++;
    }
    fs_free(h);
}

/* Rueckfall mit MAC-Patch: ue_destroy ruft diese Funktion statt ofdmframesync_destroy */
void pl_bs_release_receiver(ofdmframesync fs)
{
    if (fs && pl_fs_is_own(fs)) pl_fs_release(fs);
}

/* ------------------------------------------------------------------ Grundfunktionen */
PhyBS pl_bs_phy(pl_bs *bs) { return &bs->phy; }
pl_bs *pl_bs_from_phy(PhyBS phy) { return (pl_bs *)(void *)phy; }

pl_bs *pl_bs_create(pl_dev *dev, MacBS mac, const pl_cfg *cfg)
{
    pl_bs *b = calloc(1, sizeof *b);
    if (!b) return NULL;
    b->dev = dev;
    b->mac = mac;
    if (cfg) b->cfg = *cfg; else pl_cfg_default(&b->cfg);
    b->phy.common = pl_common_alloc();
    b->phy.mac = mac;
    b->phy.rxgain = b->cfg.rxgain;
    b->phy.txgain = b->cfg.txgain;
    b->phy.rach_timing = 0;
    b->fs_pool = g_fs_pool;
    /* RX-Zaehler wie phy_bs_init (nur fuer die Protokollausgaben der MAC, LOG_SFN_MAC) */
    b->phy.common->rx_symbol = SUBFRAME_LEN - DL_UL_SHIFT;
    b->phy.common->rx_subframe = FRAME_LEN - 1;
    return b;
}

void pl_bs_destroy(pl_bs *b)
{
    if (!b) return;
    free(b->phy.common);
    free(b);
}

int pl_bs_start(pl_bs *b)
{
    for (unsigned u = 0; u < HNAP_USERTAB_ENTRIES; u++) b->ut_wr[u] = 0;
    return pl_init_common(b->dev, &b->cfg, 0x0u,
                          PL_IRQ_SF_TICK | PL_IRQ_RXQ_NE | PL_IRQ_RACH | PL_IRQ_LATE | PL_IRQ_ERR);
}

/* USERTAB aus mac->UE[] (ARCH §9, Zeile 1: die PHY liest ul_mcs zum Dekodierzeitpunkt, die MAC aendert ihn
 * ohne PHY-Aufruf). NG: ul_mcs ist ein Index, in USERTAB steht die Stufe. Ein ungültiger Index (>= 15; die BS-MAC
 * übernimmt eine Stufenanfrage ungeprüft, H/mac/mac_bs.c:154-177) schreibt valid = 0: der Nutzer wird dann nicht
 * empfangen, statt mit einer falschen Stufe dekodiert zu werden. */
void pl_bs_sync_usertab(pl_bs *b)
{
    for (unsigned uid = 0; uid < HNAP_USERTAB_ENTRIES; uid++) {
        uint32_t want = 0;
        user_s *ue = b->mac->UE[uid];
        if (ue && uid != USER_BROADCAST && uid != USER_UNUSED) {
            unsigned st = pl_ng_stufe(ue->ul_mcs);
            if (st < PL_NG_STUFEN) want = HNAP_USERTAB_VALID_MASK | HNAP_FLD_PREP(HNAP_USERTAB_UL_STUFE, st);
        }
        if (want != b->ut_wr[uid]) usertab_write(b, uid, want);
    }
}

/* letztes Symbol (ausschliesslich), bis zu dem der laufende Scheduler-Lauf noch schreiben darf: Latch-Punkt
 * LATCH_LEAD Symbole vor Symbol 0 des Ziel-Subframes, ein Symbol Reserve */
static unsigned bs_last_sym(const pl_bs *b) { return SUBFRAME_LEN - b->cfg.latch_lead - 1; }

static int bs_run_check(pl_bs *b)
{
    if (!b->run_active || !b->run_ok) return 0;
    uint32_t now = pl_rd(b->dev, HNAP_REG_TB_TX);
    if (!pl_tx_before(now, b->run_snap, bs_last_sym(b))) {
        b->run_ok = 0;
        b->st.sched_late_abort++;
        return 0;
    }
    return 1;
}

/* ------------------------------------------------------------------ MAC -> PL */
int phy_map_dlslot(PhyBS phy, LogicalChannel chan, uint subframe, uint8_t slot_nr, uint userid, uint mcs)
{
    pl_bs *b = pl_bs_from_phy(phy);
    (void)userid;                                   /* steht im DLCTRL (phy_assign_dlctrl_dd) */
    unsigned st = pl_ng_stufe(mcs);                 /* Index -> Stufe, PL_NG_KEINE ab Index 15 */
    if (st >= PL_NG_STUFEN || chan->payload_len != pl_ng_tbs_bytes(st) || slot_nr > 3) {
        printf("Error: Wrong TBS\n");               /* wie H/phy/phy_bs.c:185-188 */
        return -1;
    }
    if (!b->run_active || (subframe & 1u) != b->run_par) {
        fprintf(stderr, "[PL BS] phy_map_dlslot ausserhalb des Scheduler-Laufs (Paritaet %u)\n", subframe & 1u);
        return -1;
    }
    if (!bs_run_check(b)) return 0;                 /* zu spaet: nichts schreiben (Slot bleibt leer) */
    pl_write_txmem(b->dev, b->run_par, slot_nr, chan->data, chan->payload_len);
    b->run_desc &= ~(0xFFu << (8 * slot_nr));
    b->run_desc |= pl_ng_desc_byte(st, 0) << (8 * slot_nr);   /* rv = 0 bis Stufe B */
    return 0;
}

void phy_assign_dlctrl_dd(PhyBS phy, uint8_t *slot_assignment)
{
    pl_bs *b = pl_bs_from_phy(phy);
    for (int i = 0; i < 4; i++) b->asg_dl[i] = slot_assignment[i] & 15u;
}

void phy_assign_dlctrl_ud(PhyBS phy, uint subframe, uint8_t *slot_assignment)
{
    pl_bs *b = pl_bs_from_phy(phy);
    (void)subframe;
    for (int i = 0; i < 4; i++) b->asg_ul[i] = slot_assignment[i] & 15u;
}

void phy_assign_dlctrl_uc(PhyBS phy, uint subframe, uint8_t *slot_assignment)
{
    pl_bs *b = pl_bs_from_phy(phy);
    (void)subframe;
    for (int i = 0; i < 2; i++) b->asg_uc[i] = slot_assignment[i] & 15u;
}

void phy_map_dlctrl(PhyBS phy, uint subframe)
{
    pl_bs *b = pl_bs_from_phy(phy);
    if (!b->run_active || (subframe & 1u) != b->run_par) {
        fprintf(stderr, "[PL BS] phy_map_dlctrl ausserhalb des Scheduler-Laufs\n");
        return;
    }
    if (!bs_run_check(b)) return;
    uint32_t lo = 0, hi;
    for (int i = 0; i < 4; i++) lo |= (uint32_t)b->asg_dl[i] << (4 * i) | (uint32_t)b->asg_ul[i] << (16 + 4 * i);
    hi = (uint32_t)b->asg_uc[0] | (uint32_t)b->asg_uc[1] << 4;
    unsigned p = b->run_par;
    pl_wr(b->dev, p ? HNAP_REG_ASSIGN1_LO : HNAP_REG_ASSIGN0_LO, lo);
    pl_wr(b->dev, p ? HNAP_REG_ASSIGN1_HI : HNAP_REG_ASSIGN0_HI, hi);
    pl_wr(b->dev, p ? HNAP_REG_TX_DESC1 : HNAP_REG_TX_DESC0, b->run_desc);
    /* vor dem COMMIT SCHED_SNAP erneut lesen (ARCH §8.4: ein um mehr als ein Subframe-Paar verspaetetes
     * COMMIT kann die PL nicht erkennen) und die Zeitlage pruefen */
    if (pl_rd(b->dev, HNAP_REG_SCHED_SNAP) != b->run_snap || !bs_run_check(b)) {
        if (b->run_ok) { b->run_ok = 0; b->st.sched_late_abort++; }
        return;
    }
    pl_wr(b->dev, HNAP_REG_COMMIT, 1u << p);
    b->st.commits++;
}

/* ------------------------------------------------------------------ Prüfmuster (--ng-muster) */
/* Alle DL-Schlitze des Ziel-Subframes k_sf mit dem Prüfmuster in Stufe cfg.ng_muster belegen und committen; derselbe
 * Weg wie ein Scheduler-Lauf (phy_map_dlslot, phy_assign_dlctrl_*, phy_map_dlctrl mit Zeitschutz). */
static void bs_muster(pl_bs *b, unsigned k_sf)
{
    static uint8_t buf[512];
    unsigned st = (unsigned)b->cfg.ng_muster, n = pl_ng_tbs_bytes(st), idx = pl_ng_index(st);
    unsigned nslot = (k_sf == 0) ? MAC_DLDATA_SLOTS - 1u : MAC_DLDATA_SLOTS;
    uint8_t dl[MAC_DLDATA_SLOTS], ul[MAC_ULDATA_SLOTS], uc[MAC_ULCTRL_SLOTS];
    if (n == 0 || n > sizeof buf || idx == PL_NG_KEINE) return;
    LogicalChannel_s c = { .payload_len = n, .writepos = n, .crc_type = 2, .data = buf };
    for (unsigned s = 0; s < nslot; s++) {
        pl_ng_muster(buf, n, b->muster_n);
        if (phy_map_dlslot(&b->phy, &c, k_sf, (uint8_t)s, USER_UNUSED, idx) < 0) break;
        b->muster_n++;
        b->st.muster_slots++;
    }
    memset(dl, USER_UNUSED, sizeof dl);
    memset(ul, USER_UNUSED, sizeof ul);
    memset(uc, USER_UNUSED, sizeof uc);
    phy_assign_dlctrl_dd(&b->phy, dl);
    phy_assign_dlctrl_ud(&b->phy, k_sf, ul);
    phy_assign_dlctrl_uc(&b->phy, k_sf, uc);
    phy_map_dlctrl(&b->phy, k_sf);
}

/* ------------------------------------------------------------------ PL -> MAC */
static void bs_sched(pl_bs *b)
{
    uint32_t snap = pl_rd(b->dev, HNAP_REG_SCHED_SNAP);
    uint32_t now = pl_rd(b->dev, HNAP_REG_TB_TX);
    b->st.irq_sf++;
    if (!pl_tx_before(now, snap, bs_last_sym(b))) {
        /* der Lauf kommt nach dem Latch-Punkt: nichts schreiben, MAC nicht aufrufen (Daten bleiben in den
         * Warteschlangen); die PL meldet den verpassten Latch-Punkt selbst (late_commit, CNT_LATE) */
        b->st.sched_late_skip++;
        return;
    }
    unsigned k_sf = (pl_tb_sf(snap) + 1u) % FRAME_LEN;
    b->run_active = 1;
    b->run_ok = 1;
    b->run_par = k_sf & 1u;
    b->run_k_sf = k_sf;
    b->run_snap = snap;
    b->run_desc = 0;
    memset(b->asg_dl, 0, sizeof b->asg_dl);
    memset(b->asg_ul, 0, sizeof b->asg_ul);
    memset(b->asg_uc, 0, sizeof b->asg_uc);
    /* Spiegel fuer die MAC (H/mac/mac_bs.c:517-531): Lauf fuer den Beginn von Subframe K */
    b->phy.common->tx_subframe = k_sf;
    b->phy.common->tx_symbol = 0;
    if (b->hook_pre_sched) b->hook_pre_sched(b->hook_arg, b, k_sf);
    if (b->cfg.ng_muster >= 0) bs_muster(b, k_sf);   /* Prüfmuster statt MAC (M1) */
    else mac_bs_run_scheduler(b->mac);
    b->run_active = 0;
    b->st.sched_runs++;
    pl_bs_sync_usertab(b);
    if (b->hook_post_sched) b->hook_post_sched(b->hook_arg, b, k_sf);
}

static void bs_assoc(pl_bs *b, const pl_pkt *p)
{
    if (!p->crc_ok || p->len < 3) { b->st.assoc_crc_bad++; return; }      /* phy_bs.c:407-412, 439-441 */
    if (p->timing < 0) {
        /* am Gerät nachzumessen (ARCH §5.2/R4): ein RA-Burst, der vor dem Raster der BS ankommt, wird verworfen */
        if (b->st.assoc_ignored_early++ < 8)
            printf("[PL BS] RA verworfen: rach_timing %d < 0 - RX_OFFSET_SMP (BS, jetzt %d) bzw. UL_OFFSET_SMP (UE) "
                   "verkleinern\n", p->timing, b->cfg.rx_offset_smp);
        return;
    }
    uint8_t rachuserid = p->b[0], try_cnt = p->b[1];
    if (b->st.ra_n == 0 || p->timing < b->st.ra_timing_min) b->st.ra_timing_min = p->timing;
    if (b->st.ra_n == 0 || p->timing > b->st.ra_timing_max) b->st.ra_timing_max = p->timing;
    b->st.ra_timing_last = p->timing;
    /* nicht im Prüfmusterbetrieb: dort meldet sich kein UE an, es käme eine Zeile je Rahmen (rach_timing steht dann in
     * der Statistik, pl_stats_print) */
    b->st.ra_n++;
    if (b->cfg.ng_muster < 0 && (b->st.ra_n <= 32 || (b->st.ra_n & 63u) == 0))
        printf("[PL BS] RA: rachuserid %u Versuch %u rach_timing %d Abtastwerte (Soll 0 ... 32; RX_OFFSET_SMP %d)\n",
               rachuserid, try_cnt, p->timing, b->cfg.rx_offset_smp);
    struct pl_fs_s *h = fs_alloc(b);
    if (!h) { fprintf(stderr, "[PL BS] keine freien Kontext-Handles\n"); return; }
    b->phy.rach_timing = p->timing;
    mac_bs_add_new_ue(b->mac, rachuserid, try_cnt, (ofdmframesync)(void *)h, p->timing);
    int uid = -1;
    for (int i = 0; i < MAX_USER; i++)
        if (b->mac->UE[i] && (void *)b->mac->UE[i]->fs == (void *)h) { uid = i; break; }
    if (uid >= 0) {
        h->ctx = uid;                                   /* neuer Nutzer: Suchkontext -> Kontext userid */
        ctx_cmd(b, (unsigned)uid, 1);
        wait_ctx_valid(b, (unsigned)uid, 1);
        b->st.ctx_bind++;
    } else {
        fs_free(h);
        int lu = b->mac->last_added_userid;
        if (try_cnt > 0 && lu >= 0 && lu < MAX_USER && b->mac->last_added_rachuserid == rachuserid && b->mac->UE[lu]) {
            /* Doppel-Assoziation (H/mac/mac_bs.c:115-122): Kontext neu binden (ARCH §11 Nr. 17) */
            ctx_cmd(b, (unsigned)lu, 1);
            wait_ctx_valid(b, (unsigned)lu, 1);
            b->st.ctx_rebind++;
        } else {
            ctx_cmd(b, 0, 3);                           /* kein Platz: Suchkontext verwerfen */
            b->st.ctx_discard++;
        }
    }
    pl_bs_sync_usertab(b);
}

static void bs_channel(pl_bs *b, const pl_pkt *p, unsigned crc_type)
{
    unsigned uid = p->userid;
    if (uid >= MAX_USER || !b->mac->UE[uid]) return;   /* Nutzer inzwischen entfernt (phy_bs.c:317-321) */
    LogicalChannel chan = lchan_create(p->len, crc_type);
    if (!chan) return;
    memcpy(chan->data, p->b, p->len);
    b->phy.common->rx_subframe = p->sf;
    mac_bs_rx_channel(b->mac, chan, uid);               /* gibt chan frei */
    pl_bs_sync_usertab(b);
}

static void bs_drain_rxq(pl_bs *b)
{
    static pl_pkt p;
    uint32_t lvl = pl_rd(b->dev, HNAP_REG_RXQ_LEVEL);
    while (lvl) {
        int r = pl_read_pkt(b->dev, &p, &lvl);
        if (r < 0) { fprintf(stderr, "[PL BS] RXQ: Paketanfang fehlt (W0 0x%08x)\n", p.w[0]); break; }
        if (r == 0) break;
        b->st.pkt[p.type]++;
        if (!p.crc_ok) b->st.pkt_crc_bad[p.type]++;
        b->st.pkt_bytes += p.len;
        pl_stats_ng(&b->st, &p);                        /* nur 0xA6: Stufe, Durchläufe, SNR, tau */
        if (p.ng && p.type == PL_PKT_UL_DATA && p.crc_ok && p.userid < HNAP_USERTAB_ENTRIES) {
            b->tau_sum[p.userid] += p.tau;              /* Zeitlage je Nutzer (pl_bs_tau_pruefen) */
            b->tau_n[p.userid]++;
        }
        switch (p.type) {
        case PL_PKT_UL_DATA: bs_channel(b, &p, CRC16); break;
        case PL_PKT_ULCTRL:  bs_channel(b, &p, CRC8); break;
        case PL_PKT_ASSOC:   bs_assoc(b, &p); break;
        case PL_PKT_OVF:     b->st.ovf_marks++; break;
        default: break;
        }
        if (b->hook_post_rx) b->hook_post_rx(b->hook_arg, b, &p);
        if (!lvl) lvl = pl_rd(b->dev, HNAP_REG_RXQ_LEVEL);
    }
}

/* Zeitlage je Nutzer (Kopf in phy_pl.h). Vorschlag: tau soll auf PL_TAU_MITTE; +1 im Zeitvorhalt (= +1 in --ta-korr am UE)
 * verschiebt tau um -8, also Änderung d = round((tau - PL_TAU_MITTE) / 8). Die BS kennt das --ta-korr des UE nicht: die
 * Zeile nennt die Änderung und den Wert, der vom Ausgangswert 0 aus passt. */
unsigned pl_bs_tau_pruefen(pl_bs *b, char *buf, size_t len)
{
    unsigned n = 0;
    size_t w = 0;
    if (len) buf[0] = 0;
    for (unsigned u = 0; u < HNAP_USERTAB_ENTRIES; u++) {
        if (b->tau_n[u] >= PL_TAU_MIN_PAKETE) {
            double m = (double)b->tau_sum[u] / (double)b->tau_n[u];
            if (m < PL_TAU_WARN_MIN || m > PL_TAU_WARN_MAX) {
                long d = lround((m - PL_TAU_MITTE) / 8.0);
                if (d == 0) d = (m > PL_TAU_MITTE) ? 1 : -1;
                if (w < len)
                    w += (size_t)snprintf(buf + w, len - w, "[PL BS] Warnung Zeitlage Nutzer %u: tau im Mittel %+.1f/8 über %u "
                                          "Pakete, außerhalb %d ... %+d (brauchbar %d ... %+d, Mitte %d) - am UE --ta-korr um "
                                          "%+ld ändern (vom Ausgangswert 0 aus: --ta-korr %ld)\n", u, m, b->tau_n[u],
                                          PL_TAU_WARN_MIN, PL_TAU_WARN_MAX, PL_TAU_GUT_MIN, PL_TAU_GUT_MAX, PL_TAU_MITTE, d, d);
                n++;
            }
        }
        b->tau_sum[u] = 0;
        b->tau_n[u] = 0;
    }
    return n;
}

void pl_bs_handle_irq(pl_bs *b, uint32_t st)
{
    b->st.irq++;
    pl_wr(b->dev, HNAP_REG_IRQ_STATUS, st & ~PL_IRQ_RXQ_NE);     /* Pulsquellen quittieren */
    if (st & (PL_IRQ_LATE | PL_IRQ_ERR)) {
        uint32_t e = pl_rd(b->dev, HNAP_REG_ERR_STATUS);
        pl_wr(b->dev, HNAP_REG_ERR_STATUS, e);
        pl_stats_err(&b->st, e);                                 /* ODER-Merker und Zähler je Bit */
        if (st & PL_IRQ_LATE) b->st.irq_late++;
        if (st & PL_IRQ_ERR) b->st.irq_err++;
    }
    /* erst alles Empfangene an die MAC, dann der Scheduler (er sieht alle Kanaele vor dem SF_TICK) */
    if (st & PL_IRQ_RXQ_NE) { b->st.irq_rxq++; bs_drain_rxq(b); }
    if (st & PL_IRQ_SF_TICK) bs_sched(b);
    if (st & PL_IRQ_RXQ_NE) {
        bs_drain_rxq(b);
        pl_wr(b->dev, HNAP_REG_IRQ_STATUS, PL_IRQ_RXQ_NE);      /* Pegelquelle: erst leeren, dann loeschen */
    }
}
