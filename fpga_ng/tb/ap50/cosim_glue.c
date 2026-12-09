/* cosim_glue.c - C-Seite der AP-50-Kosimulation: startet die PS-Software (sw/) als Koroutine je PL-Instanz,
 * fuehrt die Gegenstelle (zweite PL-Instanz oder unveraenderte C-Referenz), erzeugt den Verkehr und steuert die
 * Szenarien. Bewertet wird hier nichts: alles Beobachtete geht in die Mitschrift (sim_log), ap50_check.py prueft.
 *
 * Uebersetzt dreimal (Makro GLUE_PP, GLUE_PR, GLUE_RP), weil die unveraenderte Referenz-PHY dieselben
 * Funktionsnamen wie die Andockschicht hat (phy_map_dlslot ... bzw. phy_map_ulslot ...).
 *
 * Verkehr (Szenarien mit traffic): Regel und Zufallsfolge von ref/harness/hnap_vecdump.c do_loop (je >20 ms ein
 * 62-Byte-Rahmen je Richtung, xorshift32 ab 0x1234ABCD, BS-Rahmen nur, wenn Nutzer 2 existiert), Zeit g = BS-
 * Sendesymbol ab dem Ursprung. Logische Gleichzeitigkeit wie in der Schleife der Referenz: ein im Symbol g
 * erzeugter UE-Rahmen ist fuer den UE-Scheduler von Subframe K sichtbar, wenn g <= 64 K + 1 (die Referenz
 * rechnet den UE-Scheduler im Durchlauf von Symbol 64 K + 1, nach dem Verkehr dieses Symbols); die PL meldet das
 * DLCTRL erst nach der Dekodierung (Symbol 2-3) - Rahmen mit spaeterem g warten deshalb bis zum naechsten Lauf.
 */
#define _GNU_SOURCE
#include <malloc.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sim_core.h"
#include "phy_pl.h"
#include "pl_event_loop.h"
#include "ref/ref_side.h"
#include "tools/hnap_tools.h"

#if defined(GLUE_PP)
#define HAVE_PL_BS 1
#define HAVE_PL_UE 1
#elif defined(GLUE_PR)
#define HAVE_PL_BS 1
#define HAVE_REF_UE 1
#elif defined(GLUE_RP)
#define HAVE_REF_BS 1
#define HAVE_PL_UE 1
#else
#error GLUE_PP, GLUE_PR oder GLUE_RP
#endif

enum { SC_LOOP, SC_ULMCS, SC_REMOVE, SC_ASSOC, SC_RARETRY, SC_LATE_A, SC_LATE_B, SC_LATE_UE, SC_TOOLS };

static glue_cfg G;
static int g_stop;
static long g_rel = -1;              /* laufendes BS-Symbol ab dem Ursprung */
static MacBS mbs;
static MacUE mue;
#ifdef HAVE_PL_BS
static pl_bs *BS;
extern unsigned long pl_fs_shim_calls, pl_fs_shim_forwarded;
#endif
#ifdef HAVE_PL_UE
static pl_ue *UE;
#endif
#ifdef HAVE_REF_BS
static ref_bs_t *RB;
#endif
#ifdef HAVE_REF_UE
static ref_ue_t *RU;
static long ue_g = -1;               /* naechstes DL-Symbol, das die Referenz-UE abschliesst (ab Ursprung) */
static int ru_was_sync;
#endif
static ref_traffic_t TR;
static int traffic_on, hard_mcs;
static unsigned tr_period_ms = 20;
static unsigned tr_last_ms;
static long tr_cnt_ue, tr_cnt_bs;

/* ausstehende UE-Rahmen (Zeitmarke g) */
typedef struct { long g; MacDataFrame f; } pend_t;
#define NPEND 4096
static pend_t pend[NPEND];
static int npend;

/* Szenario-Zustand */
static int sc_stall_done, sc_ulmcs_done, sc_cut_on, last_assoc = -1, last_users;
static long sc_t_removed = -1;

/* ------------------------------------------------------------------ Hilfen */
#ifdef GLUE_PP
/* keine Referenz-PHY im Programm: phy_config.c fehlt, die Rechnung des Verkehrs braucht nur samplerate */
static void cfg_globals(void) { samplerate = 256000; nfft = 64; cp_len = 4; }
#else
static void cfg_globals(void) { phy_config_default_64(); }
PhyCommon pl_common_alloc(void) { return phy_common_init(); }   /* get_tbs_size kommt aus phy_common.c */
#endif

static void log_users(void)
{
    if (!mbs) return;
    int n = 0;
    for (int u = 0; u < MAX_USER; u++) if (mbs->UE[u]) n++;
    if (n != last_users) {
        char b[128] = "";
        int p = 0;
        for (int u = 0; u < MAX_USER; u++) if (mbs->UE[u]) p += snprintf(b + p, sizeof b - p, " %d:%u", u, mbs->UE[u]->timingadvance);
        sim_log("BSUSERS %ld %d%s", g_rel, n, b);
        if (n < last_users) sc_t_removed = g_rel;
        last_users = n;
    }
}
static void log_assoc(void)
{
    if (!mue) return;
    if ((int)mue->is_associated != last_assoc) {
        last_assoc = mue->is_associated;
        sim_log("UEASSOC %ld %d %d %u", g_rel, mue->is_associated, mue->userid, mue->timing_advance);
    }
}

/* Statistik nach jedem MAC-Ereignis mit der Bezugszeit der Referenz (Symbol, in dessen Durchlauf die Schleife der
 * Referenz dasselbe Ereignis ausfuehrt); ap50_check.py nimmt den letzten Stand mit Bezugszeit <= 64 nsf - 1 */
static void statev_bs(long reft)
{
    if (!mbs) return;
    user_s *u = mbs->UE[2];
    sim_log("STATEV bs %ld %u %u %u %u %u %d", reft, u ? u->stats.chan_rx_succ : 0, u ? u->stats.chan_rx_fail : 0,
            u ? u->stats.bytes_rx : 0, u ? u->stats.bytes_tx : 0, u ? u->timingadvance : 0, u ? 1 : 0);
}
static void statev_ue(long reft)
{
    if (!mue) return;
    sim_log("STATEV ue %ld %u %u %u %u %u %d %d", reft, mue->stats.chan_rx_succ, mue->stats.chan_rx_fail,
            mue->stats.bytes_rx, mue->stats.bytes_tx, mue->timing_advance, mue->is_associated, mue->userid);
}
/* groesstes g <= g_rel mit g = m (mod 512) */
static long ref_time_mod(long m)
{
    m = ((m % 512) + 512) % 512;
    long g = g_rel - (((g_rel - m) % 512) + 512) % 512;
    return g;
}

static void deliver_ue_frames(long gmax)
{
    int k = 0;
    for (int i = 0; i < npend; i++) {
        if (pend[i].g <= gmax) {
            if (!mac_ue_add_txdata(mue, pend[i].f)) dataframe_destroy(pend[i].f);
            tr_cnt_ue++;
        } else pend[k++] = pend[i];
    }
    npend = k;
}

static void set_hard_mcs(void)
{
    if (!hard_mcs) return;
    if (mbs && mbs->UE[2]) { mbs->UE[2]->dl_mcs = (uint8_t)G.mcs; mbs->UE[2]->ul_mcs = (uint8_t)G.mcs; }
    if (mue) { mue->dl_mcs = (uint8_t)G.mcs; mue->ul_mcs = (uint8_t)G.mcs; }
#ifdef HAVE_PL_UE
    if (UE) UE->phy.mcs_dl = (uint)G.mcs;
#endif
#ifdef HAVE_REF_UE
    if (RU) ((PhyUE)ref_ue_phy(RU))->mcs_dl = (uint)G.mcs;
#endif
}

static void snapshot_bs(void)
{
    if (!mbs) return;
    sim_log("SNAP_BS %ld", g_rel);
    for (int u = 0; u < MAX_USER; u++)
        if (mbs->UE[u])
            sim_log("STAT bs_user%d_chan_rx_succ %u bs_user%d_chan_rx_fail %u bs_user%d_bytes_rx %u bs_user%d_bytes_tx %u "
                    "bs_user%d_timingadvance %u", u, mbs->UE[u]->stats.chan_rx_succ, u, mbs->UE[u]->stats.chan_rx_fail,
                    u, mbs->UE[u]->stats.bytes_rx, u, mbs->UE[u]->stats.bytes_tx, u, mbs->UE[u]->timingadvance);
    if (!mbs->UE[2]) sim_log("STAT bs_user2 none");
}
static void snapshot_ue(void)
{
    if (!mue) return;
    sim_log("SNAP_UE %ld", g_rel);
    int rxo = -1;
#ifdef HAVE_REF_UE
    rxo = ref_ue_rx_offset(RU);
#endif
    sim_log("STAT packets_offered_per_direction %u ue_associated %d ue_userid %d ue_timing_advance %u ue_rx_offset %d "
            "ue_chan_rx_succ %u ue_chan_rx_fail %u ue_bytes_rx %u ue_bytes_tx %u", TR.pkt, mue->is_associated, mue->userid,
            mue->timing_advance, rxo, mue->stats.chan_rx_succ, mue->stats.chan_rx_fail, mue->stats.bytes_rx,
            mue->stats.bytes_tx);
}
void glue_snapshot(int side) { if (side == 0) snapshot_bs(); else snapshot_ue(); }
int glue_stop(void) { return g_stop; }

/* ------------------------------------------------------------------ Haken der Andockschicht */
#ifdef HAVE_PL_BS
static void bs_pre_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg;
    sim_log("BSSCHED %ld %u %08x", g_rel, k_sf, b->run_snap);
    /* im Lauf fuer Subframe 0: ul_mcs_info in DL-Subframe 0, Quittung im ULCTRL von UL-Subframe 1 desselben Frames */
    if (G.scen == SC_ULMCS && !sc_ulmcs_done && g_rel >= (long)G.par1 * 64 && mbs->UE[2] && k_sf == 0) {
        /* UL-MCS-Wechsel ueber die MAC-Schnittstelle (mac_bs_set_mcs, ARCH §9 Zeile 1) */
        mac_bs_set_mcs(mbs, 2, (uint)G.par2, UL);
        sc_ulmcs_done = 1;
        sim_log("ULMCS_SET %ld %d %u", g_rel, G.par2, mbs->UE[2]->ul_mcs);
    }
    if (G.scen == SC_LATE_B && !sc_stall_done && g_rel >= (long)G.par1 * 64) {
        sc_stall_done = 1;
        sim_log("STALL_B %ld 30000", g_rel);
        pl_sleep_us(b->dev, 30000);                       /* Scheduler-Lauf um 30 ms verzoegert */
        sim_log("STALL_B_END %ld", g_rel);
    }
}
static void bs_post_rx(void *arg, pl_bs *b, const pl_pkt *p)
{
    (void)arg; (void)b;
    sim_log("PKT 0 %u %u %u %u %u %u %u %u %d %02x%02x", p->type, p->userid, p->mcs, p->crc_ok, p->len, p->frame, p->sf,
            p->slot, p->timing, p->len > 0 ? p->b[0] : 0, p->len > 1 ? p->b[1] : 0);
    log_users();
    static const int UEND[4] = { 13, 28, 47, 62 }, CEND[2] = { 30, 32 };
    int u_end = (p->type == PL_PKT_UL_DATA) ? UEND[p->slot & 3] : (p->type == PL_PKT_ULCTRL) ? CEND[p->slot & 1] :
                (p->type == PL_PKT_ASSOC) ? 53 : -1;
    if (u_end >= 0) statev_bs(ref_time_mod(64L * p->sf + u_end + 34));    /* UL-Symbol u <-> DL-Symbol u + 34 */
}
static void bs_post_sched(void *arg, pl_bs *b, unsigned k_sf)
{
    (void)arg; (void)b; (void)k_sf;
    statev_bs(g_rel);
}
#endif

#ifdef HAVE_PL_UE
static int ue_inst;
static long ue_sched_k = -1;
static void ue_pre_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg;
    /* globaler Subframe K: groesstes K mit K % 8 == sf und 64 K <= g_rel */
    long kk = (g_rel >= 0) ? g_rel / 64 : 0;
    while (kk > 0 && (kk & 7) != (long)sf) kk--;
    deliver_ue_frames(64 * kk + 1);
    ue_sched_k = kk;
    uint32_t reg_id = pl_rd(u->dev, HNAP_REG_UE_ID), reg_ta = pl_rd(u->dev, HNAP_REG_TIMING_ADVANCE);
    uint32_t dlc = pl_rd(u->dev, HNAP_REG_UE_DLCTRL);
    int asg_ok = 1;
    for (int i = 0; i < 4; i++) if (mue->ul_data_assignments[i] != ((dlc >> (8 + i)) & 1u)) asg_ok = 0;
    for (int i = 0; i < 2; i++) if (mue->ul_ctrl_assignments[i] != ((dlc >> (12 + i)) & 1u)) asg_ok = 0;
    for (int i = 0; i < 4; i++) if (mue->dl_data_assignments[i] != ((dlc >> (2 * i)) & 3u)) asg_ok = 0;
    sim_log("UESCHED %ld %u %ld %08x %d assoc=%d userid=%d ta=%u reg_id=%03x reg_ta=%u", g_rel, sf, kk, dlc, asg_ok,
            mue->is_associated, u->phy.userid, mue->timing_advance, reg_id, reg_ta);
    if (G.scen == SC_LATE_UE && !sc_stall_done && g_rel >= (long)G.par1 * 64 && ((dlc >> 8) & 15u)) {
        sc_stall_done = 1;
        sim_log("STALL_UE %ld 30000", g_rel);
        pl_sleep_us(u->dev, 30000);
        sim_log("STALL_UE_END %ld", g_rel);
    }
}
static void ue_post_rx(void *arg, pl_ue *u, const pl_pkt *p)
{
    (void)arg; (void)u;
    sim_log("PKT %d %u %u %u %u %u %u %u %u %d %02x%02x", ue_inst, p->type, p->userid, p->mcs, p->crc_ok, p->len, p->frame,
            p->sf, p->slot, p->timing, p->len > 0 ? p->b[0] : 0, p->len > 1 ? p->b[1] : 0);
    log_assoc();
    static const int DEND[4] = { 17, 32, 47, 62 };
    if (p->type == PL_PKT_DL_UNI || p->type == PL_PKT_DL_BRC) statev_ue(ref_time_mod(64L * p->sf + DEND[p->slot & 3]));
}
static void ue_post_sched(void *arg, pl_ue *u, unsigned sf)
{
    (void)arg; (void)u; (void)sf;
    statev_ue(64 * ue_sched_k + 1);
}
#endif

/* ------------------------------------------------------------------ Initialisierung */
void glue_init(const glue_cfg *c)
{
    G = *c;
    /* wie ref/harness/hnap_vecdump.c und refloop: frisch belegter Speicher = 0x7F, die von phy_demod_soft der Referenz
     * nicht geschriebenen Softbits sind damit 127 (Erasure) statt Heap-Rest (D09 §5.5, §7.3); dazu startet run_ap50.py
     * die Laeufe mit GLIBC_TUNABLES=glibc.malloc.tcache_count=0 (M_PERTURB wirkt sonst nicht bei tcache-Treffern) */
    mallopt(M_PERTURB, 0x80);
    srand(1);                        /* rand() in lchan_calc_crc / rachuserid wie die Referenz */
    global_log_level = WARN;
    cfg_globals();
    ref_traffic_init(&TR);
    traffic_on = 1;
    hard_mcs = (G.scen != SC_ULMCS);
    if (G.scen == SC_LATE_UE && G.par2 > 0) tr_period_ms = (unsigned)G.par2;
    pl_cfg cb, cu;
    pl_cfg_default(&cb);
    cb.sched_sym = (unsigned)G.sched_sym;
    cb.latch_lead = (unsigned)G.latch_lead;
    cb.rx_offset_smp = G.rx_off;
    cb.rxgain = (int8_t)0x80;
    cb.txgain = (int8_t)0x80;
    cu = cb;
    cu.ul_offset_smp = G.ul_off;
    cu.rx_offset_smp = 0;
#ifdef HAVE_PL_BS
    mbs = mac_bs_init();
    BS = pl_bs_create(NULL, mbs, &cb);
    mac_bs_set_phy_interface(mbs, pl_bs_phy(BS));
    BS->hook_pre_sched = bs_pre_sched;
    BS->hook_post_sched = bs_post_sched;
    BS->hook_post_rx = bs_post_rx;
#endif
#ifdef HAVE_REF_BS
    RB = ref_bs_create2(0, 0);       /* Scheduler bei tx_symbol 0 wie test_mac / summary.txt */
    mbs = ref_bs_mac(RB);
#endif
#ifdef HAVE_PL_UE
    mue = mac_ue_init();
    UE = pl_ue_create(NULL, mue, &cu);
    mac_ue_set_phy_interface(mue, pl_ue_phy(UE));
    UE->hook_pre_sched = ue_pre_sched;
    UE->hook_post_sched = ue_post_sched;
    UE->hook_post_rx = ue_post_rx;
#endif
#ifdef HAVE_REF_UE
    RU = ref_ue_create();
    mue = ref_ue_mac(RU);
#endif
    sim_log("GLUE mode=%d scen=%d hard_mcs=%d traffic=%d period_ms=%u", G.mode, G.scen, hard_mcs, traffic_on, tr_period_ms);
}

/* ------------------------------------------------------------------ Software je Instanz (Koroutine) */
static void final_dump(pl_dev *d, int inst)
{
    static const uint32_t regs[] = { HNAP_REG_STATUS, HNAP_REG_ERR_STATUS, HNAP_REG_COMMIT_STATUS, HNAP_REG_UE_ID,
        HNAP_REG_TIMING_ADVANCE, HNAP_REG_UE_RACH, HNAP_REG_UE_SYNCINFO, HNAP_REG_SYNC_RSSI_E, HNAP_REG_LAT_LOOP,
        HNAP_REG_STAT_LCLK_HZ, HNAP_REG_STAT_STROBE, HNAP_REG_RATE_SHIFT, HNAP_REG_PTT, HNAP_REG_SCHED };
    for (unsigned k = 0; k < sizeof regs / sizeof regs[0]; k++) sim_log("REG %d %03x %08x", inst, regs[k], pl_rd(d, regs[k]));
    for (uint32_t a = HNAP_REG_CNT_CRC_OK_DATA; a <= HNAP_REG_CNT_VIT_QMAX; a += 4) sim_log("REG %d %03x %08x", inst, a, pl_rd(d, a));
    for (unsigned u = 0; u < 16; u++) sim_log("USERTAB %d %u %08x", inst, u, pl_rd(d, HNAP_WIN_USERTAB_OFFSET + 4 * u));
}

static void tools_scenario(pl_dev *d, int inst)
{
    /* hnapctl/iqcap/FEC-Job (sw/tools/hnap_tools.c) gegen das Modell: Takt 20 MHz bei cps 160 -> 209 715 */
    char msg[256];
    int r = hnap_check_clk(d, (uint32_t)G.par1, (uint32_t)G.par2, msg, sizeof msg);
    sim_log("TOOL check_clk %d %d %s", inst, r, msg);
    static int16_t ci[2048], cq[2048];
    uint16_t t0 = 0;
    int n = hnap_iqcap(d, 0, 1000, ci, cq, 2048, &t0);
    int nmis = 0, nchk = 0;
    for (int k = 0; k < n; k++) {
        int16_t ri, rq;
        if (!sim_ant_lookup(inst, (uint16_t)(t0 + k), &ri, &rq)) continue;
        nchk++;
        if (ri != ci[k] || rq != cq[k]) nmis++;
    }
    long e = 0;
    for (int k = 0; k < n; k++) e += labs((long)ci[k]) + labs((long)cq[k]);
    sim_log("TOOL iqcap %d n=%d t0=%u checked=%d mismatch=%d sum_abs=%ld", inst, n, t0, nchk, nmis, e);
    /* FEC-Auftrag: erster Datenslot von ref/vectors/dl_mcs0 (r3: Softbits nach dem Deinterleaver, r4: Bytes) */
    FILE *f3 = fopen("../../ref/vectors/dl_mcs0/r3_fecin_soft.txt", "r"), *f4 = fopen("../../ref/vectors/dl_mcs0/r4_dec_bytes.txt", "r");
    if (f3 && f4) {
        static uint8_t soft[4096], want[512], out[512];
        char line[256];
        unsigned ns = 0, nb = 0, len = 0;
        int in = 0;
        while (fgets(line, sizeof line, f3)) {          /* ersten Satz mit len=1008 (MCS 0 Datenslot) */
            if (line[0] == '#') { if (in) break; char *p = strstr(line, " len="); len = p ? (unsigned)atoi(p + 5) : 0; in = (len == 1008); continue; }
            if (in && ns < sizeof soft) soft[ns++] = (uint8_t)atoi(line);
        }
        in = 0;
        while (fgets(line, sizeof line, f4)) {
            if (line[0] == '#') { if (in) break; char *p = strstr(line, " len="); len = p ? (unsigned)atoi(p + 5) : 0; in = (len == 62); continue; }
            if (in && nb < sizeof want) want[nb++] = (uint8_t)strtoul(line, NULL, 16);
        }
        int crc = hnap_fec_job(d, 0, 0, 0, 0, soft, ns, out, nb);
        sim_log("TOOL fec %d nsoft=%u nbytes=%u crc_ok=%d equal=%d", inst, ns, nb, crc, (nb == 62 && !memcmp(out, want, nb)));
    } else sim_log("TOOL fec %d vektor_fehlt", inst);
    if (f3) fclose(f3);
    if (f4) fclose(f4);
}

void glue_sw_main(int inst)
{
    pl_dev *d = pl_open(inst ? "sim1" : "sim0");
    pl_bs *b = NULL;
    pl_ue *u = NULL;
#ifdef HAVE_PL_BS
    if (inst == 0) { b = BS; b->dev = d; }
#endif
#ifdef HAVE_PL_UE
    if ((G.mode == MODE_PP && inst == 1) || (G.mode == MODE_RP && inst == 0)) { u = UE; u->dev = d; ue_inst = inst; }
#endif
    int rc = b ? pl_bs_start(b) : u ? pl_ue_start(u) : -1;
    sim_log("SWSTART %d %s %d", inst, b ? "bs" : "ue", rc);
    if (rc < 0) { sim_request_stop("start"); return; }
    int tools_done = 0;
    while (!g_stop) {
        int r = pl_wait_irq(d, 10);
        if (r <= 0) continue;
        if (b && G.scen == SC_LATE_A && !sc_stall_done && g_rel >= (long)G.par1 * 64 && g_rel % 64 >= 40) {
            /* Ereignis-Thread 30 ms verdraengt, nachdem der Interrupt (SF_TICK) kam, bevor IRQ_STATUS gelesen wird */
            sc_stall_done = 1;
            sim_log("STALL_A %ld 30000", g_rel);
            pl_sleep_us(d, 30000);
            sim_log("STALL_A_END %ld", g_rel);
        }
        uint32_t st = pl_rd(d, HNAP_REG_IRQ_STATUS);
        if (b) pl_bs_handle_irq(b, st);
        if (u) pl_ue_handle_irq(u, st);
        log_users();
        log_assoc();
        if (u && G.scen == SC_TOOLS && !tools_done && g_rel >= (long)G.par3 * 64) { tools_done = 1; tools_scenario(d, inst); }
    }
    final_dump(d, inst);
#ifdef HAVE_PL_BS
    if (b) {
        sim_log("PLSTAT %d bs sched=%llu skip=%llu abort=%llu commits=%llu bind=%llu rebind=%llu del=%llu disc=%llu tmo=%llu "
                "ut_wr=%llu assoc_early=%llu assoc_crcbad=%llu irq_late=%llu err_or=%02x shim_calls=%lu shim_fwd=%lu", inst,
                (unsigned long long)b->st.sched_runs, (unsigned long long)b->st.sched_late_skip,
                (unsigned long long)b->st.sched_late_abort, (unsigned long long)b->st.commits,
                (unsigned long long)b->st.ctx_bind, (unsigned long long)b->st.ctx_rebind,
                (unsigned long long)b->st.ctx_delete, (unsigned long long)b->st.ctx_discard,
                (unsigned long long)b->st.ctx_timeout, (unsigned long long)b->st.usertab_wr,
                (unsigned long long)b->st.assoc_ignored_early, (unsigned long long)b->st.assoc_crc_bad,
                (unsigned long long)b->st.irq_late, b->st.err_status_or, pl_fs_shim_calls, pl_fs_shim_forwarded);
        for (unsigned t = 0; t < 16; t++)
            if (b->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)b->st.pkt[t], (unsigned long long)b->st.pkt_crc_bad[t]);
    }
#endif
#ifdef HAVE_PL_UE
    if (u) {
        sim_log("PLSTAT %d ue sched=%llu skip=%llu abort=%llu commits=%llu ra=%llu irq_late=%llu err_or=%02x sync+=%llu sync-=%llu "
                "bs_rxgain=%d bs_txgain=%d", inst, (unsigned long long)u->st.sched_runs,
                (unsigned long long)u->st.sched_late_skip, (unsigned long long)u->st.sched_late_abort,
                (unsigned long long)u->st.commits, (unsigned long long)u->st.ra_sent, (unsigned long long)u->st.irq_late,
                u->st.err_status_or, (unsigned long long)u->st.irq_sync_gain, (unsigned long long)u->st.irq_sync_loss,
                u->phy.bs_rxgain, u->phy.bs_txgain);
        for (unsigned t = 0; t < 16; t++)
            if (u->st.pkt[t]) sim_log("PLPKT %d %u %llu %llu", inst, t, (unsigned long long)u->st.pkt[t], (unsigned long long)u->st.pkt_crc_bad[t]);
    }
#endif
}

/* ------------------------------------------------------------------ BS-Symboltakt */
void glue_bs_symbol(long g_abs)
{
    g_rel = g_abs - G.origin_g;
    if (g_rel < 0) return;
    set_hard_mcs();
    log_users();
    log_assoc();
    /* Verkehr */
    if (traffic_on) {
        unsigned now_ms = (unsigned)(1000.0 * (double)g_rel * 68.0 / 256000.0);
        int due = 0;
        if (tr_period_ms == 20) due = ref_traffic_due(&TR, (unsigned long)g_rel);          /* Regel der Referenz */
        else if (now_ms - tr_last_ms > tr_period_ms) { tr_last_ms = now_ms; TR.pkt++; due = 1; }
        int ul_on = !(G.scen == SC_ULMCS && !(sc_ulmcs_done && g_rel >= (long)(G.par1 + G.par3) * 64));
        if (due) {
            MacDataFrame fr = dataframe_create(62);
            for (int i = 0; i < 62; i++) fr->data[i] = ref_traffic_prng(&TR) & 0xFF;
            if (ul_on && npend < NPEND) { pend[npend].g = g_rel; pend[npend].f = fr; npend++; }
            else dataframe_destroy(fr);
            if (mbs && mbs->UE[2]) {
                fr = dataframe_create(62);
                for (int i = 0; i < 62; i++) fr->data[i] = ref_traffic_prng(&TR) & 0xFF;
                if (!mac_bs_add_txdata(mbs, 2, fr)) dataframe_destroy(fr);
                else tr_cnt_bs++;
            }
            sim_log("TRAFFIC %ld %u ul=%d bs=%d", g_rel, TR.pkt, ul_on, mbs && mbs->UE[2] ? 1 : 0);
        }
    }
    /* Szenarien */
    switch (G.scen) {
    case SC_REMOVE:     /* UL ab Subframe par1 unterbrechen; Ende 3 Frames nach dem Entfernen */
        if (!sc_cut_on && g_rel >= (long)G.par1 * 64) { sc_cut_on = 1; sim_set_ul_cut(1); }
        if (sc_t_removed >= 0 && g_rel >= sc_t_removed + 3 * 512) g_stop = 1;
        break;
    case SC_RARETRY:    /* UL bis Subframe par1 unterbrochen: die ersten RA-Bursts gehen verloren */
        if (g_rel == 0) sim_set_ul_cut(1);
        if (g_rel == (long)G.par1 * 64) sim_set_ul_cut(0);
        break;
    default: break;
    }
    if (g_rel >= (long)G.max_sf * 64) g_stop = 1;
    if (g_stop) sim_request_stop("ende");
}

/* ------------------------------------------------------------------ Referenz-Gegenstellen */
void glue_ref_bs_tx(int16_t *i, int16_t *q)
{
#ifdef HAVE_REF_BS
    ref_bs_tx(RB, i, q);
#else
    (void)i; (void)q;
#endif
}
void glue_ref_bs_rx(const int16_t *i, const int16_t *q)
{
#ifdef HAVE_REF_BS
    int nr = ref_bs_rach_events(RB, NULL);
    ref_bs_rx(RB, i, q);
    int t;
    if (ref_bs_rach_events(RB, &t) != nr) sim_log("REFRACH %ld %d", g_rel, t);
    log_users();
    statev_bs(g_rel);
    if (g_rel == (long)G.nsf * 64 - 1) snapshot_bs();   /* nach dem Empfang von Symbol 64 nsf - 1 (wie refloop) */
#else
    (void)i; (void)q;
#endif
}
void glue_ref_ue_step(const int16_t *i, const int16_t *q, int16_t *oi, int16_t *oq)
{
#ifdef HAVE_REF_UE
    if (ue_g >= 0) deliver_ue_frames(ue_g);          /* Verkehr bis zum Symbol, das dieser Schritt abschliesst */
    int rs = 0;
    ref_ue_step(RU, i, q, oi, oq, &rs);
    if (!ru_was_sync && ref_ue_synced(RU)) {
        ru_was_sync = 1;
        /* Erstsync auf S1 (Symbol 61 von Subframe 0): der naechste Schritt schliesst Symbol 62 ab */
        long gb = sim_bs_g_abs() - G.origin_g;
        long fr = (gb - 61 + 256) / 512;
        ue_g = fr * 512 + 62;
        sim_log("REFUE_SYNC %ld %d %ld", gb, ref_ue_rx_offset(RU), ue_g);
    } else if (ue_g >= 0) {
        if (rs) sim_log("REFUE_SCHED %ld", ue_g);
        statev_ue(ue_g);
        if (ue_g == (long)G.nsf * 64 - 1) snapshot_ue();
        ue_g++;
    }
    log_assoc();
#else
    (void)i; (void)q; (void)oi; (void)oq;
#endif
}

void glue_final(void)
{
    sim_log("TRAFFIC_SUM pkt=%u ue_frames=%ld bs_frames=%ld pend=%d", TR.pkt, tr_cnt_ue, tr_cnt_bs, npend);
    if (mbs) for (int u = 0; u < MAX_USER; u++)
        if (mbs->UE[u]) sim_log("FINAL bs_user%d succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u ta=%u", u,
                                mbs->UE[u]->stats.chan_rx_succ, mbs->UE[u]->stats.chan_rx_fail, mbs->UE[u]->stats.bytes_rx,
                                mbs->UE[u]->stats.bytes_tx, mbs->UE[u]->ul_mcs, mbs->UE[u]->dl_mcs, mbs->UE[u]->timingadvance);
    if (mue) sim_log("FINAL ue assoc=%d userid=%d ta=%u succ=%u fail=%u bytes_rx=%u bytes_tx=%u ul_mcs=%u dl_mcs=%u",
                     mue->is_associated, mue->userid, mue->timing_advance, mue->stats.chan_rx_succ, mue->stats.chan_rx_fail,
                     mue->stats.bytes_rx, mue->stats.bytes_tx, mue->ul_mcs, mue->dl_mcs);
}
