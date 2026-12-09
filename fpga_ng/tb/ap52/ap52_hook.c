/* ap52_hook.c - Schreib-Haken fuer pl_radio (siehe ap52_hook.h) */
#define _GNU_SOURCE
#include "ap52_hook.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

uint64_t ap52_now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
}

long ap52_tid(void)
{
    return (long)gettid();
}

void ap52_sleep_ns(uint64_t ns)
{
    struct timespec t = { (time_t)(ns / 1000000000ull), (long)(ns % 1000000000ull) };
    while (nanosleep(&t, &t) != 0 && errno == EINTR) {
    }
}

int ap52_hook_init(ap52_hook_ctx *h, const char *phy_dir, int block_txlo)
{
    memset(h, 0, sizeof *h);
    snprintf(h->dir, sizeof h->dir, "%s", phy_dir);
    h->block_txlo = block_txlo;
    if (sem_init(&h->sem_entered, 0, 0) || sem_init(&h->sem_release, 0, 0)) return -1;
    if (pthread_mutex_init(&h->mu, NULL)) return -1;
    h->cap = 1024;
    h->rec = calloc(h->cap, sizeof *h->rec);
    return h->rec ? 0 : -1;
}

static uint64_t delay_ns(const char *attr)
{
    size_t n = strlen(attr), m = strlen("hardwaregain");
    if (!strcmp(attr, "in_voltage0_gain_control_mode")) return 7000000ull;
    if (n >= m && !strcmp(attr + n - m, "hardwaregain")) return 7000000ull;
    if (!strcmp(attr, AP52_ATTR_RXLO)) return 21000000ull;
    if (!strcmp(attr, AP52_ATTR_TXLO)) return 1400000000ull;
    return 0;
}

int ap52_hook(void *ctx, const char *attr, const char *val)
{
    ap52_hook_ctx *h = (ap52_hook_ctx *)ctx;
    uint64_t t0 = ap52_now_ns();
    long tid = ap52_tid();
    if (h->block_txlo && !strcmp(attr, AP52_ATTR_TXLO)) {
        __atomic_store_n(&h->entered, 1, __ATOMIC_SEQ_CST);
        sem_post(&h->sem_entered);
        while (sem_wait(&h->sem_release) != 0 && errno == EINTR) {
        }
    } else {
        if (!strcmp(attr, AP52_ATTR_TXLO)) __atomic_store_n(&h->entered, 1, __ATOMIC_SEQ_CST);
        uint64_t d = delay_ns(attr);
        if (d) ap52_sleep_ns(d);
    }
    char fn[700];
    snprintf(fn, sizeof fn, "%s/%s", h->dir, attr);
    int rc = -1;
    FILE *f = fopen(fn, "w");
    if (f) {
        int ok = fputs(val, f) >= 0;
        ok = (fclose(f) == 0) && ok;
        rc = ok ? 0 : -1;
    }
    uint64_t t1 = ap52_now_ns();
    pthread_mutex_lock(&h->mu);
    if (h->n == h->cap) {
        ap52_rec *p = realloc(h->rec, 2 * h->cap * sizeof *p);
        if (p) { h->rec = p; h->cap *= 2; }
    }
    if (h->n < h->cap) {
        ap52_rec *r = &h->rec[h->n];
        r->seq = (unsigned)h->n;
        snprintf(r->attr, sizeof r->attr, "%s", attr);
        snprintf(r->val, sizeof r->val, "%s", val);
        r->tid = tid;
        r->t0_ns = t0;
        r->t1_ns = t1;
        r->rc = rc;
        h->n++;
    }
    pthread_mutex_unlock(&h->mu);
    return rc;
}

int ap52_hook_dump(ap52_hook_ctx *h, const char *path)
{
    FILE *f = fopen(path, "w");
    if (!f) return -1;
    pthread_mutex_lock(&h->mu);
    for (size_t i = 0; i < h->n; i++) {
        const ap52_rec *r = &h->rec[i];
        fprintf(f, "%u\t%s\t%s\t%ld\t%llu\t%llu\t%d\n", r->seq, r->attr, r->val, r->tid,
                (unsigned long long)r->t0_ns, (unsigned long long)r->t1_ns, r->rc);
    }
    pthread_mutex_unlock(&h->mu);
    return fclose(f);
}
