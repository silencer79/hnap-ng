/* m1_glue.c - C-Seite der Generalprobe M1: startet die PS-Software (fpga_ng/sw) als Koroutine je Kern und steuert die
 * Szenarien. Bewertet wird hier nichts: alles Beobachtete geht in die Mitschrift (sim_log), run_m1.py prüft.
 * Vorlage: fpga_ng/tb/ap50/cosim_glue.c.
 *
 * MUSTER  BS: pl_bs mit cfg.ng_muster = Stufe - genau das, was "hnap_pl -r bs --ng-muster STUFE" einstellt
 *             (hnap_pl_main.c: cfg.ng_muster, ohne TAP); der RA-Empfang und die MAC laufen dabei mit.
 *         UE: pl_ue mit der unveränderten MAC ("hnap_pl -r ue"): Sync, DLCTRL, Sync-Info, RA in jedem Rahmen (die
 *             Anmeldung kommt nie zustande, weil das UE in M1 keine DL-Daten dekodiert). Daneben n_cap Aufnahmen mit
 *             hnap_iqcap (fpga_ng/sw/tools/hnap_tools.c, wie das Werkzeug iqcap) im Textformat von iqcap nach
 *             <out>.iqcap.txt.
 * UL      BS und UE mit der unveränderten MAC ohne Prüfmuster. Sobald die BS den Nutzer aus dem RA-Burst angelegt
 *         und seinen Kontext gebunden hat, setzt der Prüfstand am UE die Anmeldung von Hand (is_associated, userid,
 *         timing_advance = Wert der BS) - Ersatz für den Associate-Response, den das UE in M1 nicht dekodieren kann.
 *         Danach erzeugt der Prüfstand Verkehr in beiden Richtungen; die MAC der BS teilt ULCTRL und UL-Schlitze zu,
 *         das UE sendet ULCTRL (alt) und UL-Schlitze (NG, Typ 11/12), die BS muss ULCTRL dekodieren und die
 *         NG-Symbole überspringen.
 */
#define _GNU_SOURCE
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "m1_sim.h"
#include "phy_pl.h"
#include "pl_event_loop.h"
#include "tools/hnap_tools.h"

static glue_cfg G;
static int g_stop;
static MacBS mbs;
static MacUE mue;
static pl_bs *BS;
static pl_ue *UE;
extern unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;

static int last_assoc = -1, last_users = -1;
static int hand_assoc_done;
static long traffic_ue_pend, traffic_bs_pend, traffic_ue_n, traffic_bs_n;
static uint32_t tr_state = 0x1234ABCDu;
static int caps_done;
static uint64_t next_cap_us;

static uint32_t tr_rnd(void)
{
    tr_state ^= tr_state << 13;
    tr_state ^= tr_state >> 17;
    tr_state ^= tr_state << 5;
    return tr_state;
}

int glue_stop(void) { return g_stop; }

static void log_users(void)
{
    if (!mbs) return;
    int n = 0;
    for (int u = 0; u < MAX_USER; u++) if (mbs->UE[u]) n++;
    if (n != last_users) {
        char b[256] = "";
        int p = 0;
        for (int u = 0; u < MAX_USER; u++)
            if (mbs->UE[u]) p += snprintf(b + p, sizeof b - (size_t)p, " %d:%u", u, mbs->UE[u]->timingadvance);
        sim_log("BSUSERS %ld %d%s", sim_bs_k(), n, b);
        last_users = n;
    }
}
static void log_assoc(void)
{
    if (!mue) return;
    if ((int)mue->is_associated != last_assoc) {
        last_assoc = mue->is_associated;
        sim_log("UEASSOC %ld %d %d %u", sim_bs_k(), mue->is_associated, mue->userid, mue->timing_advance);
    }
}

static void log_pkt(int inst, const pl_pkt *p)
{
    static char hex[2 * 4096 + 1];
    static const char *H = "0123456789abcdef";
    unsigned n = p->len > 4096 ? 4096 : p->len;
    for (unsigned i = 0; i < n; i++) { hex[2 * i] = H[p->b[i] >> 4]; hex[2 * i + 1] = H[p->b[i] & 15]; }
    hex[2 * n] = 0;
    sim_log("PKT %d %d %u %u %u %u %u %u %u %08x %08x %08x %08x %08x %s", inst, p->ng, p->type, p->userid, p->crc_ok,
            p->len, p->frame, p->sf, p->slot, p->w[0], p->w[1], p->w[2], p->w[3], p->w[4], n ? hex : "-");
}

/* ------------------------------------------------------------------ Haken der Andockschicht */
static void bs_pre_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg;
    long K = (long)((b->run_snap >> 20) & 0xFFFu) * 8 + (long)((b->run_snap >> 16) & 7u) + 1;
    sim_log("BSSCHED %ld %u %u %08x %llu", K, k_sf, b->muster_n, b->run_snap, (unsigned long long)b->st.commits);
    while (traffic_bs_pend > 0) {
        traffic_bs_pend--;
        if (mbs->UE[2]) {
            MacDataFrame fr = dataframe_create(60);
            for (int i = 0; i < 60; i++) fr->data[i] = (uint8_t)tr_rnd();
            if (!mac_bs_add_txdata(mbs, 2, fr)) dataframe_destroy(fr);
            else traffic_bs_n++;
        }
    }
}
static void bs_post_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg;
    sim_log("BSSCHEDEND %u %d %u %llu %llu %llu", k_sf, b->run_ok, b->muster_n, (unsigned long long)b->st.commits,
            (unsigned long long)b->st.sched_late_skip, (unsigned long long)b->st.sched_late_abort);
}
static void bs_post_rx(void *arg, pl_bs *b, const pl_pkt *p)
{
    (void)arg; (void)b;
    log_pkt(0, p);
    log_users();
}
static void ue_pre_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg;
    uint32_t dlc = pl_rd(u->dev, HNAP_REG_UE_DLCTRL);
    sim_log("UESCHED %u %08x assoc=%d userid=%d ta=%u", sf, dlc, mue->is_associated, u->phy.userid, mue->timing_advance);
    while (traffic_ue_pend > 0) {
        traffic_ue_pend--;
        MacDataFrame fr = dataframe_create(60);
        for (int i = 0; i < 60; i++) fr->data[i] = (uint8_t)tr_rnd();
        if (!mac_ue_add_txdata(mue, fr)) dataframe_destroy(fr);
        else traffic_ue_n++;
    }
}
static void ue_post_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg;
    sim_log("UESCHEDEND %u %d %08x %08x %llu", sf, u->run_ok, u->run_desc, u->run_ulctrl, (unsigned long long)u->st.commits);
}
static void ue_post_rx(void *arg, pl_ue *u, const pl_pkt *p)
{
    (void)arg; (void)u;
    log_pkt(1, p);
    log_assoc();
}

/* ------------------------------------------------------------------ Initialisierung */
void glue_init(const glue_cfg *c)
{
    G = *c;
    srand(1);                        /* rand() in lchan_calc_crc / rachuserid wie die Referenz */
    global_log_level = WARN;
    samplerate = 256000;             /* keine Referenz-PHY im Programm (wie ap50, Variante pp) */
    nfft = 64;
    cp_len = 4;
    pl_cfg cb, cu;
    pl_cfg_default(&cb);
    cb.rx_offset_smp = G.rx_off;
    cb.ng_muster = (G.scen == SC_MUSTER) ? G.stufe : -1;      /* = hnap_pl --ng-muster STUFE */
    cb.ng_cfg = G.ng_cfg;                                     /* Betriebswert 0x302 = pl_ng_cfg_default() */
    cu = cb;
    cu.ng_muster = -1;
    cu.rx_offset_smp = 0;
    cu.ul_offset_smp = G.ul_off;
    if (G.ptt_tail >= 0) cu.ptt = 68u | ((uint32_t)G.ptt_tail << 12);   /* PTT.tail >= 34 mit G33 (einbau_m1.md §5) */
    mbs = mac_bs_init();
    BS = pl_bs_create(NULL, mbs, &cb);
    mac_bs_set_phy_interface(mbs, pl_bs_phy(BS));
    BS->hook_pre_sched = bs_pre_sched;
    BS->hook_post_sched = bs_post_sched;
    BS->hook_post_rx = bs_post_rx;
    mue = mac_ue_init();
    UE = pl_ue_create(NULL, mue, &cu);
    mac_ue_set_phy_interface(mue, pl_ue_phy(UE));
    UE->hook_pre_sched = ue_pre_sched;
    UE->hook_post_sched = ue_post_sched;
    UE->hook_post_rx = ue_post_rx;
    sim_log("GLUE scen=%d stufe=%d ng_cfg=%03x bs_ptt=%08x ue_ptt=%08x rx_off=%d ul_off=%d index=%u tbs=%u", G.scen, G.stufe,
            (unsigned)cb.ng_cfg, (unsigned)cb.ptt, (unsigned)cu.ptt, G.rx_off, G.ul_off, pl_ng_index((unsigned)G.stufe),
            pl_ng_tbs_bytes((unsigned)G.stufe));
}

/* ------------------------------------------------------------------ Software je Instanz (Koroutine) */
static void final_dump(pl_dev *d, int inst)
{
    static const uint32_t regs[] = { HNAP_REG_VERSION, HNAP_REG_FEATURES, HNAP_REG_STATUS, HNAP_REG_ERR_STATUS,
        HNAP_REG_COMMIT_STATUS, HNAP_REG_UE_ID, HNAP_REG_TIMING_ADVANCE, HNAP_REG_UE_RACH, HNAP_REG_UE_SYNCINFO,
        HNAP_REG_SYNC_CFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_SYNC_T, HNAP_REG_LAT_LOOP, HNAP_REG_RATE_SHIFT, HNAP_REG_PTT,
        HNAP_REG_SCHED, HNAP_REG_NG_CFG, HNAP_REG_ROLE, HNAP_REG_CTRL };
    for (unsigned k = 0; k < sizeof regs / sizeof regs[0]; k++) sim_log("REG %d %03x %08x", inst, regs[k], pl_rd(d, regs[k]));
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= HNAP_REG_CNT_VIT_QMAX; a += 4) sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    for (unsigned u = 0; u < 16; u++) sim_log("USERTAB %d %u %08x", inst, u, pl_rd(d, HNAP_WIN_USERTAB_OFFSET + 4 * u));
    int ndiff = 0;
    ndiff = pl_symtab_check(d, 0);
    sim_log("SYMTAB %d diff=%d", inst, ndiff);
}

/* eine Aufnahme wie das Werkzeug iqcap (fpga_ng/sw/tools/iqcap.c): Ring einfrieren, 8192 Werte lesen, Textformat */
static void aufnahme(pl_dev *d)
{
    static int16_t ci[8192], cq[8192];
    uint16_t t0 = 0;
    char fn[600];
    int n = hnap_iqcap(d, 0, 1000, ci, cq, 8192, &t0);
    snprintf(fn, sizeof fn, "%s.iqcap.txt", G.out);
    FILE *o = fopen(fn, caps_done ? "a" : "w");
    if (!o) { sim_log("CAPERR %s", fn); return; }
    fprintf(o, "# t0=%u len=%d\n", t0, n);
    for (int k = 0; k < n; k++) fprintf(o, "%d %d\n", ci[k], cq[k]);
    fclose(o);
    sim_log("CAP %d t0=%u n=%d bs_k=%ld bs_sym=%d", caps_done, t0, n, sim_bs_k(), sim_bs_sym());
    caps_done++;
}

void glue_sw_main(int inst)
{
    pl_dev *d = pl_open(inst ? "sim1" : "sim0");
    pl_bs *b = NULL;
    pl_ue *u = NULL;
    if (inst == 0) { b = BS; b->dev = d; }
    else { u = UE; u->dev = d; }
    /* vor dem Start: steht in der PL schon die Tafel der Software (ROM-Vorgabe symtab_ng1 des Kerns)? */
    sim_log("SYMTAB0 %d diff=%d", inst, pl_symtab_check(d, 0));
    int rc = b ? pl_bs_start(b) : pl_ue_start(u);
    sim_log("SWSTART %d %s %d", inst, b ? "bs" : "ue", rc);
    if (rc < 0) { sim_request_stop("start"); return; }
    while (!g_stop) {
        int r = pl_wait_irq(d, 10);
        if (r > 0) {
            uint32_t st = pl_rd(d, HNAP_REG_IRQ_STATUS);
            if (b) pl_bs_handle_irq(b, st);
            if (u) pl_ue_handle_irq(u, st);
            log_users();
            log_assoc();
        }
        if (u && G.scen == SC_UL && !hand_assoc_done && mbs->UE[2] && BS->st.ctx_bind > 0) {
            /* Ersatz für den Associate-Response (H/mac/mac_ue.c:67-90), den das UE in M1 nicht dekodieren kann */
            mue->is_associated = 1;
            mue->userid = 2;
            mue->timing_advance = mbs->UE[2]->timingadvance;
            mue->phy->userid = mue->userid;
            hand_assoc_done = 1;
            sim_log("HANDASSOC %ld userid=2 ta=%u", sim_bs_k(), mue->timing_advance);
            log_assoc();
        }
        if (u && G.scen == SC_MUSTER && caps_done < G.n_cap && u->synced) {
            uint64_t now = pl_time_us(d);
            if (!next_cap_us) next_cap_us = now + 150000u + (sim_rnd() % 30000u);    /* erst wenn die BS Muster sendet */
            else if (now >= next_cap_us) {
                aufnahme(d);
                next_cap_us = pl_time_us(d) + 35000u + (sim_rnd() % 40000u);         /* >= 32 ms: neuer Ringinhalt */
            }
        }
    }
    final_dump(d, inst);
    if (b) {
        sim_log("PLSTAT %d bs irq=%llu sched=%llu skip=%llu abort=%llu commits=%llu muster=%llu bind=%llu rebind=%llu del=%llu "
                "disc=%llu tmo=%llu ut_wr=%llu assoc_early=%llu assoc_crcbad=%llu irq_late=%llu irq_err=%llu err_or=%02x ovf=%llu",
                inst, (unsigned long long)b->st.irq, (unsigned long long)b->st.sched_runs,
                (unsigned long long)b->st.sched_late_skip, (unsigned long long)b->st.sched_late_abort,
                (unsigned long long)b->st.commits, (unsigned long long)b->st.muster_slots,
                (unsigned long long)b->st.ctx_bind, (unsigned long long)b->st.ctx_rebind,
                (unsigned long long)b->st.ctx_delete, (unsigned long long)b->st.ctx_discard,
                (unsigned long long)b->st.ctx_timeout, (unsigned long long)b->st.usertab_wr,
                (unsigned long long)b->st.assoc_ignored_early, (unsigned long long)b->st.assoc_crc_bad,
                (unsigned long long)b->st.irq_late, (unsigned long long)b->st.irq_err, b->st.err_status_or,
                (unsigned long long)b->st.ovf_marks);
        for (unsigned t = 0; t < 16; t++)
            if (b->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)b->st.pkt[t], (unsigned long long)b->st.pkt_crc_bad[t]);
    }
    if (u) {
        sim_log("PLSTAT %d ue irq=%llu sched=%llu skip=%llu abort=%llu commits=%llu ra=%llu irq_late=%llu irq_err=%llu err_or=%02x "
                "sync_gain=%llu sync_loss=%llu dlctrl=%llu bs_rxgain=%d bs_txgain=%d caps=%d ovf=%llu", inst,
                (unsigned long long)u->st.irq, (unsigned long long)u->st.sched_runs,
                (unsigned long long)u->st.sched_late_skip, (unsigned long long)u->st.sched_late_abort,
                (unsigned long long)u->st.commits, (unsigned long long)u->st.ra_sent, (unsigned long long)u->st.irq_late,
                (unsigned long long)u->st.irq_err, u->st.err_status_or, (unsigned long long)u->st.irq_sync_gain,
                (unsigned long long)u->st.irq_sync_loss, (unsigned long long)u->st.irq_dlctrl, u->phy.bs_rxgain,
                u->phy.bs_txgain, caps_done, (unsigned long long)u->st.ovf_marks);
        for (unsigned t = 0; t < 16; t++)
            if (u->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)u->st.pkt[t], (unsigned long long)u->st.pkt_crc_bad[t]);
    }
}

/* ------------------------------------------------------------------ BS-Symboltakt */
void glue_bs_symbol(long k, int sym)
{
    /* Verkehr (nur UL-Szenario, nach der Anmeldung): je Unterrahmen ein 60-Byte-Rahmen je Richtung; übergeben wird er
     * in den Scheduler-Haken der jeweiligen Seite (in deren Koroutine) */
    if (G.scen == SC_UL && hand_assoc_done && sym == 10) {
        traffic_ue_pend++;
        traffic_bs_pend++;
    }
    if (k >= (long)G.max_sf) g_stop = 1;
    if (g_stop) sim_request_stop("ende");
}

void glue_final(void)
{
    sim_log("TRAFFIC ue_frames=%ld bs_frames=%ld", traffic_ue_n, traffic_bs_n);
    if (mbs) for (int u = 0; u < MAX_USER; u++)
        if (mbs->UE[u]) sim_log("FINAL bs_user%d succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u ta=%u", u,
                                mbs->UE[u]->stats.chan_rx_succ, mbs->UE[u]->stats.chan_rx_fail, mbs->UE[u]->stats.bytes_rx,
                                mbs->UE[u]->stats.bytes_tx, mbs->UE[u]->ul_mcs, mbs->UE[u]->dl_mcs, mbs->UE[u]->timingadvance);
    if (mue) sim_log("FINAL ue assoc=%d userid=%d ta=%u succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u",
                     mue->is_associated, mue->userid, mue->timing_advance, mue->stats.chan_rx_succ, mue->stats.chan_rx_fail,
                     mue->stats.bytes_rx, mue->stats.bytes_tx, mue->ul_mcs, mue->dl_mcs);
}
