/* ngm_tap.c - TAP-Faden der neuen MAC, Meilenstein C1 (Plan §4 ngm_tap.c)
 *
 * Gerät: H/mac/tap_dev.c (tap_init, tap_receive, tap_send; HNAP4PlutoSDR/src/mac/tap_dev.c:79-113, unverändert, wird
 * wie bisher mitgebaut, fpga_ng/sw/Makefile:28-29). Eine Sperre (pthread-Mutex) schützt die MAC: der Lesefaden ruft
 * ngm_bs_tap_ein bzw. ngm_ue_tap_ein, der Ereignisfaden alle anderen Einstiege; beide nehmen die Sperre über die
 * Rückrufe in ngm_bs_cfg/ngm_ue_cfg. Rahmen zum TAP (tap_aus) schreibt der Ereignisfaden mit gehaltener Sperre.
 * Am UE wartet der Lesefaden wie die alte MAC (H/mac/mac_ue.c:347-350), solange die Schlange voll ist (10 ms); an der BS
 * werden Rahmen bei voller Schlange verworfen (H/mac/mac_bs.c:678-681).
 * Die Zuordnung Ethernet-Adresse → Nutzer (wie H/mac/mac_bs.h:83) liegt in ngm_bs.c (Quelladresse der UL-Rahmen).
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "tap_dev.h"
#include "ngm_tap.h"

struct ngm_tap_s {
    tap_dev         dev;
    pthread_mutex_t mx;
    pthread_t       faden;
    ngm_bs         *bs;
    ngm_ue         *ue;
    uint32_t        zaehler;
    uint64_t        gelesen, abgewiesen, geschrieben;
};

static void t_sperren(void *a)
{
    pthread_mutex_lock(&((ngm_tap *)a)->mx);
}

static void t_freigeben(void *a)
{
    pthread_mutex_unlock(&((ngm_tap *)a)->mx);
}

static void t_schreiben(void *a, const uint8_t *d, unsigned n)
{
    ngm_tap *t = a;
    tap_send(t->dev, (uint8_t *)(uintptr_t)d, n);
    t->geschrieben++;
}

static void *lesefaden(void *arg)
{
    ngm_tap *t = arg;
    for (;;) {
        if (t->ue)
            while (ngm_ue_platz(t->ue) == 0u) usleep(10000);
        tap_receive(t->dev);
        unsigned n = t->dev->bytes_rec;
        if (n == 0u) continue;
        int ok = t->bs ? ngm_bs_tap_ein(t->bs, t->dev->buffer, n, t->zaehler)
                       : ngm_ue_tap_ein(t->ue, t->dev->buffer, n, t->zaehler);
        t->zaehler++;
        if (ok) t->gelesen++;
        else t->abgewiesen++;
    }
    return NULL;
}

ngm_tap *ngm_tap_oeffnen(const char *name)
{
    char n[IFNAMSIZ];
    const char *q = name ? name : "tap0";
    unsigned i = 0;
    ngm_tap *t = calloc(1, sizeof *t);
    if (!t) return NULL;
    for (; i + 1u < sizeof n && q[i]; i++) n[i] = q[i];
    n[i] = 0;
    t->dev = tap_init(n);
    pthread_mutex_init(&t->mx, NULL);
    return t;
}

void ngm_tap_cfg_bs(ngm_tap *t, ngm_bs_cfg *c)
{
    c->tap_aus = t_schreiben;
    c->tap_arg = t;
    c->sperren = t_sperren;
    c->freigeben = t_freigeben;
    c->sperre_arg = t;
}

void ngm_tap_cfg_ue(ngm_tap *t, ngm_ue_cfg *c)
{
    c->tap_aus = t_schreiben;
    c->tap_arg = t;
    c->sperren = t_sperren;
    c->freigeben = t_freigeben;
    c->sperre_arg = t;
}

int ngm_tap_start_bs(ngm_tap *t, ngm_bs *bs)
{
    t->bs = bs;
    t->ue = NULL;
    return pthread_create(&t->faden, NULL, lesefaden, t) == 0 ? 0 : -1;
}

int ngm_tap_start_ue(ngm_tap *t, ngm_ue *ue)
{
    t->ue = ue;
    t->bs = NULL;
    return pthread_create(&t->faden, NULL, lesefaden, t) == 0 ? 0 : -1;
}

void ngm_tap_zaehler(const ngm_tap *t, uint64_t *gelesen, uint64_t *abgewiesen, uint64_t *geschrieben)
{
    if (gelesen) *gelesen = t->gelesen;
    if (abgewiesen) *abgewiesen = t->abgewiesen;
    if (geschrieben) *geschrieben = t->geschrieben;
}
