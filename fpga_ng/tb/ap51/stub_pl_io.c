/* stub_pl_io.c - Stub-Umsetzung von sw/pl_io.h fuer tb/ap51 (siehe stub_pl_io.h); kein Geraet, kein /dev/mem */
#include "pl_io.h"
#include "hnap_regs.h"
#include "stub_pl_io.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define NWORT (HNAP_SIZE / 4u)
#define NZEIT 4096u

struct pl_dev { int dummy; };
static struct pl_dev geraet;

uint64_t stub_t_us;
unsigned stub_schlaf_aufrufe;
int stub_ctrl_ignorieren;
stub_wert_fn stub_wert;

static uint32_t reg[NWORT];
static unsigned lesezahl[NWORT];
static uint64_t lesezeit_stat[NZEIT];      /* Zeiten der Lesezugriffe auf STAT_LCLK_HZ (eine je Runde) */
static uint32_t schlaf_min_us = UINT32_MAX, schlaf_max_us;

void stub_ruecksetzen(void)
{
    memset(reg, 0, sizeof reg);
    memset(lesezahl, 0, sizeof lesezahl);
    memset(lesezeit_stat, 0, sizeof lesezeit_stat);
    stub_t_us = 0;
    stub_schlaf_aufrufe = 0;
    schlaf_min_us = UINT32_MAX;
    schlaf_max_us = 0;
    stub_ctrl_ignorieren = 0;
    stub_wert = NULL;
}

void stub_setze(uint32_t off, uint32_t v) { reg[(off >> 2) % NWORT] = v; }
uint32_t stub_lies(uint32_t off) { return reg[(off >> 2) % NWORT]; }
unsigned stub_lesezahl(uint32_t off) { return lesezahl[(off >> 2) % NWORT]; }

uint64_t stub_lesezeit(uint32_t off, unsigned k)
{
    if (off != HNAP_REG_STAT_LCLK_HZ || k >= NZEIT) return UINT64_MAX;
    return lesezeit_stat[k];
}

/* STUB_REGDATEI: Anfangswerte der Register = die ersten HNAP_SIZE Bytes der Datei (Little-Endian, Lage wie die
 * UIO-Abbildung, Offset 0). Fehlt die Datei oder ist sie kuerzer, scheitert pl_open (NULL, errno gesetzt). */
static int lade_regdatei(const char *pfad)
{
    FILE *f = fopen(pfad, "rb");
    if (!f) return -1;
    size_t n = fread(reg, 1, sizeof reg, f);
    fclose(f);
    if (n != sizeof reg) { errno = EIO; return -1; }
    return 0;
}

pl_dev *pl_open(const char *name)
{
    (void)name;
    const char *e = getenv("STUB_CTRL_IGNORIEREN");
    if (e && !strcmp(e, "1")) stub_ctrl_ignorieren = 1;
    const char *r = getenv("STUB_REGDATEI");
    if (r && *r && lade_regdatei(r) != 0) return NULL;
    return &geraet;
}

/* STUB_BERICHT: beim Schliessen eine JSON-Zeile mit den Zaehlern an die Datei anhaengen (fuer T5 ueber hnapctl) */
void pl_close(pl_dev *d)
{
    (void)d;
    const char *b = getenv("STUB_BERICHT");
    if (!b || !*b) return;
    FILE *f = fopen(b, "a");
    if (!f) return;
    unsigned ns = lesezahl[HNAP_REG_STAT_LCLK_HZ >> 2];
    fprintf(f, "{\"t_us\": %llu, \"schlaf\": %u, \"schlaf_min_us\": %u, \"schlaf_max_us\": %u, \"stat_lesen\": %u, "
               "\"stat_t_letzt_us\": %llu}\n",
            (unsigned long long)stub_t_us, stub_schlaf_aufrufe, stub_schlaf_aufrufe ? (unsigned)schlaf_min_us : 0u,
            (unsigned)schlaf_max_us, ns,
            (unsigned long long)(ns && ns <= NZEIT ? lesezeit_stat[ns - 1] : 0u));
    fclose(f);
}

uint32_t pl_rd(pl_dev *d, uint32_t off)
{
    (void)d;
    unsigned i = (off >> 2) % NWORT;
    if (off == HNAP_REG_STAT_LCLK_HZ && lesezahl[i] < NZEIT) lesezeit_stat[lesezahl[i]] = stub_t_us;
    lesezahl[i]++;
    return stub_wert ? stub_wert(off, stub_t_us, reg[i]) : reg[i];
}

void pl_wr(pl_dev *d, uint32_t off, uint32_t val)
{
    (void)d;
    if (off == HNAP_REG_CTRL && stub_ctrl_ignorieren) return;
    reg[(off >> 2) % NWORT] = val;
}

int pl_wait_irq(pl_dev *d, int timeout_ms) { (void)d; (void)timeout_ms; return 0; }

void pl_sleep_us(pl_dev *d, uint32_t us)
{
    (void)d;
    stub_t_us += us;
    stub_schlaf_aufrufe++;
    if (us < schlaf_min_us) schlaf_min_us = us;
    if (us > schlaf_max_us) schlaf_max_us = us;
}

uint64_t pl_time_us(pl_dev *d) { (void)d; return stub_t_us; }
