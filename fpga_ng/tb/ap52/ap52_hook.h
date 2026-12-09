/* ap52_hook.h - Schreib-Haken fuer pl_radio (tb/ap52): zeichnet jeden Attribut-Schreibvorgang auf (Attribut, Wert,
 * gettid, Beginn/Ende CLOCK_MONOTONIC), verzoegert ihn wie am Geraet gemessen und schreibt danach die Attrappen-Datei.
 *
 * Verzoegerungen (KORREKTURPLAN AP-52 Aufgabe 10 nach docs/11:241, EK-LOG:829-837):
 *   *_hardwaregain, in_voltage0_gain_control_mode   7 ms
 *   out_altvoltage0_RX_LO_frequency                 21 ms
 *   out_altvoltage1_TX_LO_frequency               1400 ms, in der deterministischen Variante (block_txlo = 1)
 *                                                  statt dessen Warten auf den Semaphor release
 *   alle anderen                                     0 ms
 */
#ifndef AP52_HOOK_H
#define AP52_HOOK_H

#include <pthread.h>
#include <semaphore.h>
#include <stdint.h>
#include <stdio.h>

#define AP52_ATTR_TXLO "out_altvoltage1_TX_LO_frequency"
#define AP52_ATTR_RXLO "out_altvoltage0_RX_LO_frequency"

typedef struct {
    unsigned seq;
    char     attr[64];
    char     val[40];
    long     tid;
    uint64_t t0_ns, t1_ns;
    int      rc;
} ap52_rec;

typedef struct {
    char            dir[600];          /* phy_dir der Attrappe */
    int             block_txlo;        /* 1: TX-LO wartet auf release */
    volatile int    entered;           /* 1, sobald ein TX-LO-Schreibvorgang begonnen hat (vor dem Warten) */
    sem_t           sem_entered, sem_release;
    pthread_mutex_t mu;
    ap52_rec       *rec;
    size_t          n, cap;
} ap52_hook_ctx;

uint64_t ap52_now_ns(void);
long     ap52_tid(void);
void     ap52_sleep_ns(uint64_t ns);
int      ap52_hook_init(ap52_hook_ctx *h, const char *phy_dir, int block_txlo);
int      ap52_hook(void *ctx, const char *attr, const char *val);
/* Aufzeichnung als TSV: seq attr val tid t0_ns t1_ns rc */
int      ap52_hook_dump(ap52_hook_ctx *h, const char *path);

#endif
