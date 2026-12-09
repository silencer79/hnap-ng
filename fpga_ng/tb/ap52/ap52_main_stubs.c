/* ap52_main_stubs.c - Attrappen fuer den Funktionstest von sw/hnap_pl_main.c (tb/ap52, Gruppe R11)
 *
 * hnap_pl_main.c wird unveraendert uebersetzt, nur mit -Dpl_radio_open=ap52_radio_open und
 * -Dsched_setscheduler=ap52_sched_setscheduler; gebunden mit dem echten sw/pl_radio.c, ap52_hook.c und dieser Datei.
 * Ersetzt werden die PL (pl_io: Registerdatei im Speicher, Zeit = CLOCK_MONOTONIC), die Andockschicht
 * (pl_bs_... und pl_ue_..., pl_event_loop_step: 1 ms je Durchlauf, UE meldet je Durchlauf einen Frame mit sf = 0) und die
 * MAC (mac_*). Gesteuert ueber die Umgebung:
 *   AP52_SYSFS         Attrappen-sysfs fuer pl_radio_open (leer/fehlt: kein Funkteil, have_radio = 0)
 *   AP52_EV            Ereignisdatei (TSV): start, radio_open, sched, ctrl, lclk, close
 *   AP52_REC           Haken-Aufzeichnung (TSV wie ap52_hook_dump), geschrieben bei exit()
 *   AP52_LCLK_FAIL_MS  ab dieser Laufzeit liefert STAT_LCLK_HZ den Wert AP52_LCLK_BAD (sonst 85899)
 *   AP52_LCLK_ALT      1: im Gutbereich abwechselnd 85890/85908 (Raender des Fensters)
 *   AP52_TERM_MS       ab dieser Laufzeit SIGTERM an sich selbst
 *   AP52_CFO_HZ        CFO je Frame (SYNC_CFO = Hz * 2^32 / 256000)
 * Messung, keine Bewertung: bewertet wird in run_ap52.py.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <math.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ap52_hook.h"
#include "phy_pl.h"
#include "pl_event_loop.h"
#include "pl_radio.h"

int global_log_level = 0;

struct pl_dev {
    int dummy;
};
static struct pl_dev g_dev;
#define NREG 1024u                                  /* 4 KiB Registerfenster, alle hier benutzten Offsets < 0x400 */
static uint32_t g_reg[NREG];
static uint64_t g_t0_ns;
static long g_fail_ms = -1, g_term_ms = -1;
static uint32_t g_bad;
static int g_alt;
static double g_cfo_hz;
static unsigned long g_rssi_i, g_lclk_n;
static FILE *g_ev;
static const char *g_rec;
static pthread_mutex_t g_mu = PTHREAD_MUTEX_INITIALIZER;
static ap52_hook_ctx g_hook;
static int g_hook_on;

static long ms_since_start(void)
{
    return (long)((ap52_now_ns() - g_t0_ns) / 1000000ull);
}

static void ev(const char *fmt, ...)
{
    if (!g_ev) return;
    va_list ap;
    va_start(ap, fmt);
    pthread_mutex_lock(&g_mu);
    vfprintf(g_ev, fmt, ap);
    fflush(g_ev);
    pthread_mutex_unlock(&g_mu);
    va_end(ap);
}

static void at_exit(void)
{
    if (g_hook_on && g_rec) ap52_hook_dump(&g_hook, g_rec);
    ev("exit\t%llu\n", (unsigned long long)ap52_now_ns());
    if (g_ev) fclose(g_ev);
    g_ev = NULL;
}

static long env_l(const char *n, long def)
{
    const char *s = getenv(n);
    return (s && *s) ? strtol(s, NULL, 0) : def;
}

/* ------------------------------------------------------------------ pl_io */
pl_dev *pl_open(const char *name)
{
    (void)name;
    g_t0_ns = ap52_now_ns();
    const char *e = getenv("AP52_EV");
    if (e && *e) g_ev = fopen(e, "w");
    g_rec = getenv("AP52_REC");
    g_fail_ms = env_l("AP52_LCLK_FAIL_MS", -1);
    g_bad = (uint32_t)env_l("AP52_LCLK_BAD", 0);
    g_alt = (int)env_l("AP52_LCLK_ALT", 0);
    g_term_ms = env_l("AP52_TERM_MS", -1);
    const char *c = getenv("AP52_CFO_HZ");
    g_cfo_hz = (c && *c) ? atof(c) : 0.0;
    g_reg[HNAP_REG_CTRL / 4] = HNAP_CTRL_RF_ENABLE_MASK | HNAP_CTRL_TB_RUN_MASK | HNAP_CTRL_TX_ENABLE_MASK |
                               HNAP_CTRL_RX_ENABLE_MASK;     /* Zustand nach hnap_up.sh und pl_*_start */
    atexit(at_exit);
    ev("start\t%llu\t%ld\n", (unsigned long long)g_t0_ns, ap52_tid());
    return &g_dev;
}

void pl_close(pl_dev *d)
{
    (void)d;
    ev("close\t%llu\n", (unsigned long long)ap52_now_ns());
}

uint32_t pl_rd(pl_dev *d, uint32_t off)
{
    (void)d;
    switch (off) {
    case HNAP_REG_STAT_LCLK_HZ: {
        uint32_t v;
        if (g_fail_ms >= 0 && ms_since_start() >= g_fail_ms) v = g_bad;
        else if (g_alt) v = (g_lclk_n % 2u) ? 85908u : 85890u;
        else v = 85899u;
        g_lclk_n++;
        ev("lclk\t%u\t%llu\n", v, (unsigned long long)ap52_now_ns());
        return v;
    }
    case HNAP_REG_SYNC_RSSI_E: {
        double db = (g_rssi_i++ % 16u) < 8u ? -5.0 : -25.0;      /* wie ap52_check.c */
        return (uint32_t)lround(pow(10.0, db / 10.0) * 1073741824.0);
    }
    case HNAP_REG_SYNC_CFO:
        return (uint32_t)(int32_t)lround(g_cfo_hz * 4294967296.0 / 256000.0);
    case HNAP_REG_UE_DLCTRL:
        return 0;                                                 /* sf = 0 */
    default:
        return off / 4 < NREG ? g_reg[off / 4] : 0;
    }
}

void pl_wr(pl_dev *d, uint32_t off, uint32_t val)
{
    (void)d;
    if (off / 4 < NREG) g_reg[off / 4] = val;
    if (off == HNAP_REG_CTRL) ev("ctrl\t%u\t%ld\t%llu\n", val, ap52_tid(), (unsigned long long)ap52_now_ns());
}

uint64_t pl_time_us(pl_dev *d)
{
    (void)d;
    return ap52_now_ns() / 1000ull;
}

/* ------------------------------------------------------------------ Andockschicht */
void pl_cfg_default(pl_cfg *c)
{
    memset(c, 0, sizeof *c);
    c->set_rf_enable = 1;
}

int pl_event_loop_step(pl_dev *dev, pl_bs *bs, pl_ue *ue, int timeout_ms)
{
    (void)dev;
    (void)bs;
    (void)timeout_ms;
    ap52_sleep_ns(1000000ull);
    if (ue) {
        ue->st.irq_dlctrl++;
        ue->synced = 1;
    }
    if (g_term_ms >= 0 && ms_since_start() >= g_term_ms) raise(SIGTERM);
    return 1;
}

pl_bs *pl_bs_create(pl_dev *dev, MacBS mac, const pl_cfg *cfg)
{
    pl_bs *b = calloc(1, sizeof *b);
    if (!b) abort();
    b->dev = dev;
    b->mac = mac;
    b->cfg = *cfg;
    return b;
}
PhyBS pl_bs_phy(pl_bs *bs) { return &bs->phy; }
int pl_bs_start(pl_bs *bs) { (void)bs; return 0; }

pl_ue *pl_ue_create(pl_dev *dev, MacUE mac, const pl_cfg *cfg)
{
    pl_ue *u = calloc(1, sizeof *u);
    if (!u) abort();
    u->dev = dev;
    u->mac = mac;
    u->cfg = *cfg;
    u->phy.bs_txgain = -10;                                      /* Sync-Info der BS wie ap52_check.c */
    u->phy.bs_rxgain = 40;
    return u;
}
PhyUE pl_ue_phy(pl_ue *ue) { return &ue->phy; }
int pl_ue_start(pl_ue *ue) { (void)ue; return 0; }
void pl_stats_print(const pl_stats *s, const char *who) { (void)s; (void)who; }

/* ------------------------------------------------------------------ MAC */
MacBS mac_bs_init()
{
    MacBS m = calloc(1, sizeof *m);
    if (!m) abort();
    return m;
}
void mac_bs_set_phy_interface(MacBS mac, struct PhyBS_s *phy) { (void)mac; (void)phy; }
void *mac_bs_tap_rx_th(void *mac) { (void)mac; return NULL; }
MacUE mac_ue_init()
{
    MacUE m = calloc(1, sizeof *m);
    if (!m) abort();
    return m;
}
void mac_ue_set_phy_interface(MacUE mac, PhyUE phy) { (void)mac; (void)phy; }
void mac_ue_req_mcs_change(MacUE mac, uint mcs, uint is_ul) { (void)mac; (void)mcs; (void)is_ul; }
void *mac_ue_tap_rx_th(void *mac) { (void)mac; return NULL; }
int mac_stats_print(char *buf, int buflen, MACstat_s *stats)
{
    (void)stats;
    if (buflen > 0) buf[0] = 0;
    return 0;
}

/* ------------------------------------------------------------------ umbenannte Aufrufe in hnap_pl_main.c */
int ap52_radio_open(pl_radio *r, const char *root)
{
    (void)root;
    const char *s = getenv("AP52_SYSFS");
    int rc = -1;
    if (s && *s) {
        /* Nachschaerfung (Befund X2): den Haken vorher mit Nicht-NULL belegen, damit die Abfrage nicht von zufaelligen
         * Stapelresten in hnap_pl_main.c (pl_radio radio;) abhaengt */
        memset(r, 0xA5, sizeof *r);
        rc = pl_radio_open(r, s);
        if (r->wr != NULL || r->wr_ctx != NULL) {
            fprintf(stderr, "pl_radio_open setzt den Haken nicht auf NULL\n");
            exit(90);
        }
    }
    ev("radio_open\t%d\t%llu\n", rc, (unsigned long long)ap52_now_ns());
    if (rc == 0) {
        if (ap52_hook_init(&g_hook, r->phy_dir, 0)) exit(91);
        r->wr = ap52_hook;
        r->wr_ctx = &g_hook;
        g_hook_on = 1;
    }
    return rc;
}

int ap52_sched_setscheduler(pid_t pid, int policy, const struct sched_param *param)
{
    (void)pid;
    ev("sched\t%ld\t%d\t%d\t%llu\n", ap52_tid(), policy, param ? param->sched_priority : -1,
       (unsigned long long)ap52_now_ns());
    errno = EPERM;                                               /* wie ohne Rechte (ulimit -r = 0) */
    return -1;
}
