/* ap52_check.c - Pruefprogramm AP-52 (Funkfaden, Zusammenfassung, Vorrang, Taktwaechter) gegen sw/pl_radio.c
 *
 *   ap52_check r1a <sysfs> <aus> <cfo_hz> <frist_s> <min_aufrufe>   deterministisch: TX-LO wartet auf einen Semaphor
 *   ap52_check r1b <sysfs> <aus> <cfo_hz> <ticks>                   Wanduhr: 1-ms-Raster (clock_nanosleep ABSTIME)
 *   ap52_check r2c <sysfs> <aus>                                    Zusammenfassung gleichartiger Auftraege
 *   ap52_check r4  <sysfs> <aus>                                    Vorrang des Funkfadens bei SCHED_BATCH-Erzeuger
 *   ap52_check r7  <aus>                                            Taktwaechter mit virtueller Zeit
 * Nachschaerfung 2026-11-25 (Abnahmebefunde X1, X2, X5, X6):
 *   ap52_check r2o <sysfs> <aus>                                    Schreibreihenfolge in einem Auftragsblock
 *   ap52_check r0  <sysfs> <aus>                                    pl_radio_open setzt den Haken auf NULL
 *   r4 misst zusaetzlich das Protokoll der Auftragssperre (PTHREAD_PRIO_INHERIT), r7 die Faelligkeit bei 7-ms-Schritten
 *   und nach einer Luecke (next = now + 100 ms, nicht nachholend).
 *
 * Das Programm misst nur und schreibt <aus>.json (Kennzahlen) sowie <aus>.tsv (Haken-Aufzeichnung) bzw.
 * <aus>.ticks (r1b); bewertet wird in run_ap52.py. Exit 0 = Messung vollstaendig, 2 = Aufruf, 1 = Einrichtung.
 * Uebersetzt mit gcc -std=gnu11 -Wall -Wextra -Werror -pthread (KORREKTURPLAN AP-52 Aufgabe 10) und
 * -Wl,--wrap=pthread_mutex_init (Mitschnitt des Mutex-Protokolls, siehe __wrap_pthread_mutex_init).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <linux/futex.h>
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "ap52_hook.h"
#include "pl_radio.h"

/* Startwerte wie hnap_up.sh/hnap_pl (-g 40 -t -10), BS-Sync-Info, Vorgabe-LOs aus hnap_pl_main.c */
#define RXGAIN0 40
#define TXGAIN0 (-10)
#define BS_TX   (-10)
#define BS_RX   40
#define DL_LO   439700000LL
#define UL_LO   434900000LL

static pl_radio R;
static ap52_hook_ctx H;
static pl_radio_worker W;
static pl_frame_ctl FC;
static double CFO;

/* vom Ereignisfaden gefuehrt */
static volatile int ev_stop;
static long ev_tid;
static unsigned long ev_calls, after_calls, after_agc, n_agc_req, n_lo_req;
static long lo_call = -1;
static int last_rx = INT_MIN, last_tx = INT_MIN;
static long long last_lo_rx, last_lo_tx;

/* RSSI-Folge: 8 Frames -5 dB, 8 Frames -25 dB (loest die AGC etwa in jedem zweiten Frame aus) */
static double rssi_of(unsigned long i)
{
    return (i % 16u) < 8u ? -5.0 : -25.0;
}

static void note(int k, unsigned long i)
{
    if (k & 1) {
        last_rx = FC.agc.rxgain;
        last_tx = pl_txgain_rule(BS_TX, FC.agc.rxgain, BS_RX);
        n_agc_req++;
    }
    if (k & 2) {
        last_lo_rx = FC.dl_lo + FC.lo_d;
        last_lo_tx = FC.ul_lo + FC.lo_d;
        n_lo_req++;
        if (lo_call < 0) lo_call = (long)i;
    }
}

/* Mitschnitt von pthread_mutex_init (gebunden mit -Wl,--wrap=pthread_mutex_init): Protokoll des Attributs ueber die
 * oeffentliche Schnittstelle pthread_mutexattr_getprotocol (<pthread.h>); -1 = ohne Attribut (Vorgabe PRIO_NONE). */
int __real_pthread_mutex_init(pthread_mutex_t *m, const pthread_mutexattr_t *a);
#define MU_REC_MAX 16
static struct { const pthread_mutex_t *m; int proto; } mu_rec[MU_REC_MAX];
static int mu_rec_n;
int __wrap_pthread_mutex_init(pthread_mutex_t *m, const pthread_mutexattr_t *a)
{
    int p = -1;
    if (a && pthread_mutexattr_getprotocol(a, &p) != 0) p = -2;
    if (mu_rec_n < MU_REC_MAX) {
        mu_rec[mu_rec_n].m = m;
        mu_rec[mu_rec_n].proto = p;
    }
    mu_rec_n++;
    return __real_pthread_mutex_init(m, a);
}

/* Haken vor pl_radio_open mit Nicht-NULL-Werten vorbelegen: R ist statisch und damit ohnehin 0; ohne die Vorbelegung
 * bewiese die Abfrage nach pl_radio_open nichts (Abnahmebefund X2). Die Werte werden nie benutzt. */
static void haken_vorbelegen(pl_radio *r)
{
    memset(r, 0xA5, sizeof *r);
}

static int setup(const char *sysfs, int block)
{
    haken_vorbelegen(&R);
    if (pl_radio_open(&R, sysfs) != 0) { fprintf(stderr, "pl_radio_open(%s) fehlgeschlagen\n", sysfs); return -1; }
    if (R.wr != NULL || R.wr_ctx != NULL) { fprintf(stderr, "pl_radio_open setzt den Haken nicht auf NULL\n"); return -1; }
    if (ap52_hook_init(&H, R.phy_dir, block)) { fprintf(stderr, "Haken-Einrichtung\n"); return -1; }
    R.wr = ap52_hook;
    R.wr_ctx = &H;
    return 0;
}

/* wie hnap_pl_main.c vor der Echtzeit: Modus einmal, -g/-t synchron */
static void startup_sync(void)
{
    pl_radio_set_manual(&R);
    pl_radio_set_rxgain(&R, RXGAIN0);
    pl_radio_set_txgain(&R, TXGAIN0);
}

static void put_stats(FILE *f)
{
    fprintf(f, "  \"stats\": [");
    for (int k = 0; k < PL_RW_KINDS; k++) {
        pl_radio_job_stat s;
        pl_radio_worker_get(&W, k, &s);
        fprintf(f, "%s{\"n\": %u, \"err\": %u, \"last_ns\": %llu, \"max_ns\": %llu, \"req_seq\": %u, \"done_seq\": %u}",
                k ? ", " : "", s.n, s.err, (unsigned long long)s.last_ns, (unsigned long long)s.max_ns, s.req_seq,
                s.done_seq);
    }
    fprintf(f, "],\n");
}

static void put_common(FILE *f)
{
    fprintf(f, "  \"phy_dir\": \"%s\",\n  \"main_tid\": %ld,\n  \"ev_tid\": %ld,\n", R.phy_dir, ap52_tid(), ev_tid);
    fprintf(f, "  \"n_agc_req\": %lu,\n  \"n_lo_req\": %lu,\n  \"lo_call\": %ld,\n  \"last_rx\": %d,\n  \"last_tx\": %d,\n",
            n_agc_req, n_lo_req, lo_call, last_rx, last_tx);
    fprintf(f, "  \"last_lo_rx\": %lld,\n  \"last_lo_tx\": %lld,\n  \"lo_d\": %lld,\n  \"ev_calls\": %lu,\n",
            last_lo_rx, last_lo_tx, FC.lo_d, ev_calls);
    put_stats(f);
}

static FILE *open_out(const char *aus, const char *ext)
{
    char fn[1024];
    snprintf(fn, sizeof fn, "%s%s", aus, ext);
    FILE *f = fopen(fn, "w");
    if (!f) perror(fn);
    return f;
}

static int dump_rec(const char *aus)
{
    char fn[1024];
    snprintf(fn, sizeof fn, "%s.tsv", aus);
    return ap52_hook_dump(&H, fn);
}

/* ------------------------------------------------------------------ R1a */
static void *ev_r1a(void *a)
{
    (void)a;
    ev_tid = ap52_tid();
    for (unsigned long i = 0; !__atomic_load_n(&ev_stop, __ATOMIC_SEQ_CST); i++) {
        int after = __atomic_load_n(&H.entered, __ATOMIC_SEQ_CST);
        int k = pl_radio_frame_ctl(&FC, &W, rssi_of(i), CFO, BS_TX, BS_RX);
        note(k, i);
        ev_calls++;
        if (after) {
            __atomic_add_fetch(&after_calls, 1, __ATOMIC_SEQ_CST);
            if (k & 1) __atomic_add_fetch(&after_agc, 1, __ATOMIC_SEQ_CST);
        }
        ap52_sleep_ns(100000);
    }
    return NULL;
}

static int run_r1a(const char *sysfs, const char *aus, int frist_s, unsigned long min_calls)
{
    if (setup(sysfs, 1)) return 1;
    startup_sync();
    if (pl_radio_worker_start(&W, &R)) { perror("pl_radio_worker_start"); return 1; }
    pl_frame_ctl_init(&FC, 1, 1, RXGAIN0, DL_LO, UL_LO);
    pthread_t th;
    if (pthread_create(&th, NULL, ev_r1a, NULL)) return 1;
    uint64_t t_start = ap52_now_ns();
    struct timespec dl;
    clock_gettime(CLOCK_REALTIME, &dl);
    dl.tv_sec += frist_s;
    int to_entry = 0, to_calls = 0;
    while (sem_timedwait(&H.sem_entered, &dl) != 0) {
        if (errno != EINTR) { to_entry = 1; break; }
    }
    uint64_t t_entry = ap52_now_ns();
    unsigned long calls_rel = 0, agc_rel = 0;
    if (!to_entry) {
        for (;;) {
            calls_rel = __atomic_load_n(&after_calls, __ATOMIC_SEQ_CST);
            if (calls_rel >= min_calls) break;
            if (ap52_now_ns() - t_entry > (uint64_t)frist_s * 1000000000ull) { to_calls = 1; break; }
            ap52_sleep_ns(1000000);
        }
        calls_rel = __atomic_load_n(&after_calls, __ATOMIC_SEQ_CST);
        agc_rel = __atomic_load_n(&after_agc, __ATOMIC_SEQ_CST);
    }
    uint64_t t_rel = ap52_now_ns();
    __atomic_store_n(&H.block_txlo, 0, __ATOMIC_SEQ_CST);      /* ein weiterer TX-LO wartete sonst ewig */
    sem_post(&H.sem_release);
    __atomic_store_n(&ev_stop, 1, __ATOMIC_SEQ_CST);
    pthread_join(th, NULL);
    pl_radio_worker_stop(&W);
    if (dump_rec(aus)) return 1;
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r1a\",\n  \"to_entry\": %d,\n  \"to_calls\": %d,\n  \"frist_s\": %d,\n  \"min_calls\": %lu,\n",
            to_entry, to_calls, frist_s, min_calls);
    fprintf(f, "  \"calls_after_entry\": %lu,\n  \"agc_after_entry\": %lu,\n  \"entry_ms\": %.3f,\n  \"wait_ms\": %.3f,\n",
            calls_rel, agc_rel, (t_entry - t_start) / 1e6, (t_rel - t_entry) / 1e6);
    put_common(f);
    fprintf(f, "  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R1b */
static unsigned long n_ticks;
static uint64_t *late_ns, *dur_ns;
static int *kk;
static int fifo_rc = -1, ev_policy = -1;

static void *ev_r1b(void *a)
{
    (void)a;
    ev_tid = ap52_tid();
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = 50;
    fifo_rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);   /* ohne Rechte EPERM (ulimit -r = 0) */
    int pol;
    if (pthread_getschedparam(pthread_self(), &pol, &sp) == 0) ev_policy = pol;
    uint64_t base = ap52_now_ns();
    for (unsigned long i = 0; i < n_ticks; i++) {
        uint64_t target = base + (uint64_t)(i + 1) * 1000000ull;
        struct timespec t = { (time_t)(target / 1000000000ull), (long)(target % 1000000000ull) };
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR) {
        }
        uint64_t wake = ap52_now_ns();
        late_ns[i] = wake > target ? wake - target : 0;
        uint64_t c0 = ap52_now_ns();
        int k = pl_radio_frame_ctl(&FC, &W, rssi_of(i), CFO, BS_TX, BS_RX);
        uint64_t c1 = ap52_now_ns();
        dur_ns[i] = c1 - c0;
        kk[i] = k;
        note(k, i);
        ev_calls++;
    }
    return NULL;
}

static int run_r1b(const char *sysfs, const char *aus)
{
    late_ns = calloc(n_ticks, sizeof *late_ns);
    dur_ns = calloc(n_ticks, sizeof *dur_ns);
    kk = calloc(n_ticks, sizeof *kk);
    if (!late_ns || !dur_ns || !kk) return 1;
    if (setup(sysfs, 0)) return 1;
    startup_sync();
    if (pl_radio_worker_start(&W, &R)) { perror("pl_radio_worker_start"); return 1; }
    pl_frame_ctl_init(&FC, 1, 1, RXGAIN0, DL_LO, UL_LO);
    pthread_t th;
    uint64_t t0 = ap52_now_ns();
    if (pthread_create(&th, NULL, ev_r1b, NULL)) return 1;
    pthread_join(th, NULL);
    uint64_t t1 = ap52_now_ns();
    pl_radio_worker_stop(&W);
    uint64_t t2 = ap52_now_ns();
    if (dump_rec(aus)) return 1;
    FILE *f = open_out(aus, ".ticks");
    if (!f) return 1;
    for (unsigned long i = 0; i < n_ticks; i++)
        fprintf(f, "%lu\t%llu\t%llu\t%d\n", i, (unsigned long long)late_ns[i], (unsigned long long)dur_ns[i], kk[i]);
    if (fclose(f)) return 1;
    f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r1b\",\n  \"ticks\": %lu,\n  \"fifo_rc\": %d,\n  \"ev_policy\": %d,\n", n_ticks, fifo_rc,
            ev_policy);
    fprintf(f, "  \"lauf_ms\": %.3f,\n  \"stop_ms\": %.3f,\n", (t1 - t0) / 1e6, (t2 - t1) / 1e6);
    put_common(f);
    fprintf(f, "  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R2c */
static int run_r2c(const char *sysfs, const char *aus)
{
    if (setup(sysfs, 1)) return 1;
    if (pl_radio_worker_start(&W, &R)) { perror("pl_radio_worker_start"); return 1; }
    const long long lo_rx = 439701000LL, lo_tx = 434901000LL;
    pl_radio_req_lo(&W, lo_rx, lo_tx);
    struct timespec dl;
    clock_gettime(CLOCK_REALTIME, &dl);
    dl.tv_sec += 30;
    int to_entry = 0;
    while (sem_timedwait(&H.sem_entered, &dl) != 0) {
        if (errno != EINTR) { to_entry = 1; break; }
    }
    /* Funkfaden steht im TX-LO-Schreibvorgang des ersten Auftrags; jetzt je Art mehrere Auftraege */
    const int rx[3] = { 10, 20, 30 }, tx[2] = { -50, -40 };
    for (int i = 0; i < 3; i++) pl_radio_req_rxgain(&W, rx[i]);
    for (int i = 0; i < 2; i++) pl_radio_req_txgain(&W, tx[i]);
    pl_radio_job_stat before_rx;
    pl_radio_worker_get(&W, PL_RW_RXGAIN, &before_rx);
    __atomic_store_n(&H.block_txlo, 0, __ATOMIC_SEQ_CST);
    sem_post(&H.sem_release);
    pl_radio_worker_stop(&W);
    if (dump_rec(aus)) return 1;
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r2c\",\n  \"to_entry\": %d,\n  \"req_rx\": [10, 20, 30],\n  \"req_tx\": [-50, -40],\n",
            to_entry);
    fprintf(f, "  \"req_lo_rx\": %lld,\n  \"req_lo_tx\": %lld,\n  \"rx_done_before_release\": %u,\n", lo_rx, lo_tx,
            before_rx.done_seq);
    put_common(f);
    fprintf(f, "  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R2o (Nachschaerfung, Befund X1) */
/* Plan-Aufgabe 5: der Funkfaden schreibt einen Auftragsblock in der Reihenfolge rxgain, txgain, RX-LO, TX-LO.
 * Deterministisch: Block 1 = LO A, der Funkfaden steht im TX-LO-Semaphor; dann alle drei Arten fuer Block 2, absichtlich
 * in umgekehrter Auftragsfolge (LO B, txgain, rxgain), erst danach Freigabe. */
static int run_r2o(const char *sysfs, const char *aus)
{
    if (setup(sysfs, 1)) return 1;
    if (pl_radio_worker_start(&W, &R)) { perror("pl_radio_worker_start"); return 1; }
    const long long a_rx = 439701000LL, a_tx = 434901000LL, b_rx = 439702000LL, b_tx = 434902000LL;
    const int rx = 25, tx = -30;
    pl_radio_req_lo(&W, a_rx, a_tx);
    struct timespec dl;
    clock_gettime(CLOCK_REALTIME, &dl);
    dl.tv_sec += 30;
    int to_entry = 0;
    while (sem_timedwait(&H.sem_entered, &dl) != 0) {
        if (errno != EINTR) { to_entry = 1; break; }
    }
    pl_radio_req_lo(&W, b_rx, b_tx);
    pl_radio_req_txgain(&W, tx);
    pl_radio_req_rxgain(&W, rx);
    pl_radio_job_stat lo_before;
    pl_radio_worker_get(&W, PL_RW_LO, &lo_before);
    __atomic_store_n(&H.block_txlo, 0, __ATOMIC_SEQ_CST);
    sem_post(&H.sem_release);
    pl_radio_worker_stop(&W);
    if (dump_rec(aus)) return 1;
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r2o\",\n  \"to_entry\": %d,\n  \"a_rx\": %lld,\n  \"a_tx\": %lld,\n  \"b_rx\": %lld,\n"
            "  \"b_tx\": %lld,\n  \"req_rx\": %d,\n  \"req_tx\": %d,\n  \"lo_done_before_release\": %u,\n",
            to_entry, a_rx, a_tx, b_rx, b_tx, rx, tx, lo_before.done_seq);
    put_common(f);
    fprintf(f, "  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R0 (Nachschaerfung, Befund X2) */
/* Plan-Aufgabe 2: pl_radio_open setzt wr und wr_ctx zuerst auf NULL, also auch, wenn es scheitert. Beide Faelle mit
 * vorbelegtem Haken (wie ein pl_radio auf dem Stapel von hnap_pl). */
static int run_r0(const char *sysfs, const char *aus)
{
    char nix[1100];
    snprintf(nix, sizeof nix, "%s/gibt_es_nicht", sysfs);
    pl_radio t;
    haken_vorbelegen(&t);
    int vor_null = (t.wr == NULL) + (t.wr_ctx == NULL);
    int rc_fehl = pl_radio_open(&t, nix);
    int fehl_wr = t.wr == NULL, fehl_ctx = t.wr_ctx == NULL;
    haken_vorbelegen(&t);
    int rc_gut = pl_radio_open(&t, sysfs);
    int gut_wr = t.wr == NULL, gut_ctx = t.wr_ctx == NULL;
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r0\",\n  \"vorbelegt_null_felder\": %d,\n  \"rc_fehlpfad\": %d,\n  \"fehlpfad_wr_null\": %d,\n"
            "  \"fehlpfad_ctx_null\": %d,\n  \"rc_gutpfad\": %d,\n  \"gutpfad_wr_null\": %d,\n  \"gutpfad_ctx_null\": %d,\n"
            "  \"phy_dir\": \"%s\",\n  \"ok\": 1\n}\n",
            vor_null, rc_fehl, fehl_wr, fehl_ctx, rc_gut, gut_wr, gut_ctx, rc_gut == 0 ? t.phy_dir : "");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R4 */
static int run_r4(const char *sysfs, const char *aus)
{
    if (setup(sysfs, 0)) return 1;
    struct sched_param z;
    memset(&z, 0, sizeof z);
    int rc_batch = sched_setscheduler(0, SCHED_BATCH, &z);       /* ohne Rechte erlaubt */
    int creator = sched_getscheduler(0);
    int mu_vor = mu_rec_n;
    if (pl_radio_worker_start(&W, &R)) { perror("pl_radio_worker_start"); return 1; }
    int pol = -1;
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    int rc_get = pthread_getschedparam(W.th, &pol, &sp);
    /* Nachschaerfung (Befund X6): Protokoll der Auftragssperre. (a) Attribut beim pthread_mutex_init von W.mu (zuletzt
     * gesehene Initialisierung dieser Adresse); (b) Laufzeit: bei einem PI-Futex traegt das Futex-Wort des gesperrten
     * Mutex die TID des Besitzers (futex(2), "PI futex value policy"); bei glibc ist das Futex-Wort __data.__lock
     * (bits/struct_mutex.h), ein gewoehnlicher Mutex steht dort auf 1 oder 2. */
    int mu_proto = -3, mu_inits = 0;
    for (int i = mu_vor; i < mu_rec_n && i < MU_REC_MAX; i++)
        if (mu_rec[i].m == &W.mu) {
            mu_proto = mu_rec[i].proto;
            mu_inits++;
        }
    pthread_mutex_lock(&W.mu);
    unsigned futex_wort = (unsigned)__atomic_load_n(&W.mu.__data.__lock, __ATOMIC_SEQ_CST);
    long tid_sperrer = ap52_tid();
    pthread_mutex_unlock(&W.mu);
    pl_radio_worker_stop(&W);
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r4\",\n  \"rc_batch\": %d,\n  \"creator_policy\": %d,\n  \"rc_get\": %d,\n", rc_batch,
            creator, rc_get);
    fprintf(f, "  \"worker_policy\": %d,\n  \"worker_prio\": %d,\n  \"SCHED_OTHER\": %d,\n  \"SCHED_BATCH\": %d,\n", pol,
            sp.sched_priority, SCHED_OTHER, SCHED_BATCH);
    fprintf(f, "  \"mu_inits_bei_start\": %d,\n  \"mu_protokoll\": %d,\n  \"PTHREAD_PRIO_INHERIT\": %d,\n"
            "  \"PTHREAD_PRIO_NONE\": %d,\n  \"futex_wort\": %u,\n  \"futex_wort_tid\": %u,\n  \"tid_sperrer\": %ld,\n",
            mu_inits, mu_proto, PTHREAD_PRIO_INHERIT, PTHREAD_PRIO_NONE, futex_wort, futex_wort & FUTEX_TID_MASK,
            tid_sperrer);
    fprintf(f, "  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

/* ------------------------------------------------------------------ R7 */
static void due_list(FILE *f, const char *name, uint64_t start, uint64_t end, uint64_t step)
{
    pl_clk_guard g;
    pl_clk_guard_init(&g, start);
    fprintf(f, "  \"%s\": [", name);
    int first = 1;
    for (uint64_t t = start; t <= end; t += step)
        if (pl_clk_guard_due(&g, t)) {
            fprintf(f, "%s%llu", first ? "" : ", ", (unsigned long long)t);
            first = 0;
        }
    fprintf(f, "],\n");
}

static int run_r7(const char *aus)
{
    FILE *f = open_out(aus, ".json");
    if (!f) return 1;
    fprintf(f, "{\n  \"test\": \"r7\",\n  \"soll\": %u,\n  \"tol\": %u,\n  \"raster_us\": %u,\n", PL_LCLK_HZ_SOLL,
            PL_LCLK_HZ_TOL, PL_CLK_GUARD_US);
    due_list(f, "due_1us_0_2s", 0, 2000000, 1);
    due_list(f, "due_1ms_5s_7s", 5000000, 7000000, 1000);
    /* Nachschaerfung (Befund X5): Schritte, die das 100-ms-Raster nicht treffen, und eine Luecke von 1 s. Plan-Aufgabe 7
     * verlangt next = now + 100 ms; ein nachholender Waechter (next += 100 ms) faellt hier anders aus. */
    due_list(f, "due_7ms_0_2s", 0, 2000000, 7000);
    {
        static const uint64_t T[] = { 1000000u, 1000001u, 1050000u, 1099999u, 1100000u, 1100001u, 1199999u, 1200000u };
        pl_clk_guard g;
        pl_clk_guard_init(&g, 0);
        fprintf(f, "  \"luecke_zeiten\": [");
        for (unsigned i = 0; i < sizeof T / sizeof T[0]; i++)
            fprintf(f, "%s%llu", i ? ", " : "", (unsigned long long)T[i]);
        fprintf(f, "],\n  \"luecke_faellig\": [");
        for (unsigned i = 0; i < sizeof T / sizeof T[0]; i++)
            fprintf(f, "%s%d", i ? ", " : "", pl_clk_guard_due(&g, T[i]));
        fprintf(f, "],\n");
    }
    const uint32_t probe[] = { 85890u, 85908u, 85889u, 85909u, 0u, 85899u, 4294967295u };
    fprintf(f, "  \"ok_probe\": {");
    for (unsigned i = 0; i < sizeof probe / sizeof probe[0]; i++)
        fprintf(f, "%s\"%u\": %d", i ? ", " : "", probe[i], pl_clk_guard_ok(probe[i]));
    fprintf(f, "},\n  \"ok_scan_85000_87000\": [");
    int first = 1;
    for (uint32_t hz = 85000u; hz <= 87000u; hz++)
        if (pl_clk_guard_ok(hz)) {
            fprintf(f, "%s%u", first ? "" : ", ", hz);
            first = 0;
        }
    fprintf(f, "],\n  \"ok\": 1\n}\n");
    return fclose(f) ? 1 : 0;
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "Aufruf: ap52_check r1a|r1b|r2c|r2o|r0|r4 <sysfs> <aus> ... | r7 <aus>\n");
        return 2;
    }
    const char *t = argv[1];
    if (!strcmp(t, "r7")) return run_r7(argv[2]);
    if (argc < 4) return 2;
    if (!strcmp(t, "r1a")) {
        if (argc < 7) return 2;
        CFO = atof(argv[4]);
        return run_r1a(argv[2], argv[3], atoi(argv[5]), strtoul(argv[6], NULL, 10));
    }
    if (!strcmp(t, "r1b")) {
        if (argc < 6) return 2;
        CFO = atof(argv[4]);
        n_ticks = strtoul(argv[5], NULL, 10);
        return run_r1b(argv[2], argv[3]);
    }
    if (!strcmp(t, "r2c")) return run_r2c(argv[2], argv[3]);
    if (!strcmp(t, "r2o")) return run_r2o(argv[2], argv[3]);
    if (!strcmp(t, "r0")) return run_r0(argv[2], argv[3]);
    if (!strcmp(t, "r4")) return run_r4(argv[2], argv[3]);
    return 2;
}
