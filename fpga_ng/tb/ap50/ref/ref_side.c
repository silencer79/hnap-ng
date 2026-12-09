/* ref_side.c - unveraenderte HNAP-Referenz als Gegenstelle (AP-50), siehe ref_side.h
 *
 * Nachbau der Schleife H/runtime/test_mac.c:130-203 in der Form von ref/harness/hnap_vecdump.c do_loop()
 * (idealer Kanal, nur 12-bit-Quantisierung), aufgeteilt in BS-Senden, UE-Schritt und BS-Empfangen, damit die
 * Kosimulation dieselben Schritte einzeln an die Ratenwandler der Testbench koppeln kann. Einziger Parameter
 * gegenueber test_mac: das Symbol, bei dem der BS-Scheduler laeuft (test_mac: tx_symbol == 0 fuer den laufenden
 * Subframe; basestation.c: nach Symbol 47 fuer den naechsten; die PL: SF_TICK bei SCHED_SYM fuer den naechsten).
 */
#define _GNU_SOURCE
#include "ref_side.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "phy/phy_config.h"
#include "phy/phy_common.h"
#include "phy/phy_bs.h"
#include "phy/phy_ue.h"
/* REF_NO_BS / REF_NO_UE: nur eine Seite uebersetzen (Kosimulation mit PL-Gegenstelle im selben Programm) */
#include "mac/mac_ue.h"
#include "mac/mac_bs.h"
#include "mac/mac_common.h"
#include "platform/platform_simulation.h"
#include "util/log.h"

struct ref_bs_s {
    PhyBS phy;
    MacBS mac;
    int sched_sym;
    int present_k0;     /* 1: dem Scheduler (Ziel K, 0) statt des laufenden Zaehlerstands zeigen */
    int n_rach;
    int last_timing;
};

struct ref_ue_s {
    PhyUE phy;
    MacUE mac;
    platform pf;
    float complex ul_tx[REF_SYM];
    int offset, tx_shift, num_samples;
};

/* Quantisierung wie hnap_vecdump quant12 bzw. pluto.c:219-220 */
static void q12(const float complex *in, int16_t *oi, int16_t *oq)
{
    for (int i = 0; i < REF_SYM; i++) {
        oi[i] = (int16_t)(((int16_t)(8196.0 * creal(in[i]))) >> 4);
        oq[i] = (int16_t)(((int16_t)(8196.0 * cimag(in[i]))) >> 4);
    }
}
static void d12(const int16_t *ii, const int16_t *iq, float complex *out)
{
    for (int i = 0; i < REF_SYM; i++) out[i] = ii[i] / 2048.0 + _Complex_I * (iq[i] / 2048.0);   /* pluto.c:264 */
}

/* ---------------------------------------------------------------- BS */
#ifndef REF_NO_BS
ref_bs_t *ref_bs_create(int sched_sym)
{
    return ref_bs_create2(sched_sym, 0);
}
ref_bs_t *ref_bs_create2(int sched_sym, int present_k0)
{
    ref_bs_t *b = calloc(1, sizeof *b);
    b->phy = phy_bs_init();
    b->mac = mac_bs_init();
    phy_bs_set_mac_interface(b->phy, b->mac);
    mac_bs_set_phy_interface(b->mac, b->phy);
    b->sched_sym = sched_sym;
    b->present_k0 = present_k0;
    return b;
}
void ref_bs_tx(ref_bs_t *b, int16_t *oi, int16_t *oq)
{
    float complex dl[REF_SYM];
    if ((int)b->phy->common->tx_symbol == b->sched_sym) {
        if (b->present_k0 && b->sched_sym != 0) {
            /* Andockschicht-Spiegelung (K, 0): MAC rechnet next_sfn = K und id = 2K wie bei test_mac */
            uint sf = b->phy->common->tx_subframe, sy = b->phy->common->tx_symbol;
            b->phy->common->tx_subframe = (sf + 1) % FRAME_LEN;
            b->phy->common->tx_symbol = 0;
            mac_bs_run_scheduler(b->mac);
            b->phy->common->tx_subframe = sf;
            b->phy->common->tx_symbol = sy;
        } else
            mac_bs_run_scheduler(b->mac);
    }
    phy_bs_write_symbol(b->phy, dl);
    q12(dl, oi, oq);
}
void ref_bs_rx(ref_bs_t *b, const int16_t *ii, const int16_t *iq)
{
    float complex ul[REF_SYM];
    d12(ii, iq, ul);
    int before = (b->phy->fs_rach != NULL) ? ofdmframesync_is_synced(b->phy->fs_rach) : 0;
    phy_bs_rx_symbol(b->phy, ul);
    if (!before && b->phy->fs_rach && ofdmframesync_is_synced(b->phy->fs_rach)) {
        b->n_rach++;
        b->last_timing = b->phy->rach_timing;
    }
}
void *ref_bs_mac(ref_bs_t *b) { return b->mac; }
void *ref_bs_phy(ref_bs_t *b) { return b->phy; }
int ref_bs_rach_events(ref_bs_t *b, int *last_timing) { if (last_timing) *last_timing = b->last_timing; return b->n_rach; }

#endif /* REF_NO_BS */

/* ---------------------------------------------------------------- UE */
#ifndef REF_NO_UE
ref_ue_t *ref_ue_create(void)
{
    ref_ue_t *u = calloc(1, sizeof *u);
    u->pf = platform_init_simulation(REF_SYM, 100, 0);   /* nur fuer ptt_set_tx/rx (Attrappen) */
    u->phy = phy_ue_init();
    u->mac = mac_ue_init();
    phy_ue_set_mac_interface(u->phy, mac_ue_rx_channel, u->mac);
    mac_ue_set_phy_interface(u->mac, u->phy);
    phy_ue_set_platform_interface(u->phy, u->pf);
    u->num_samples = REF_SYM;
    return u;
}
void ref_ue_step(ref_ue_t *u, const int16_t *ii, const int16_t *iq, int16_t *oi, int16_t *oq, int *ran_sched)
{
    const int buflen = REF_SYM;
    float complex dlq[REF_SYM], out[REF_SYM];
    PhyUE ue = u->phy;
    MacUE mue = u->mac;
    d12(ii, iq, dlq);
    memset(out, 0, sizeof out);
    if (ran_sched) *ran_sched = 0;
    if (!ue->has_synced_once) {
        int offset = phy_ue_initial_sync(ue, dlq, buflen);
        if (offset > 0) {
            phy_ue_do_rx(ue, dlq + offset, buflen - offset);
            ue->rx_offset = offset;
            u->offset = -ue->rx_offset; u->tx_shift = ue->rx_offset; u->num_samples = buflen - u->tx_shift;
        }
    } else {
        phy_ue_do_rx(ue, dlq, buflen);
        if (ue->common->rx_symbol == DLCTRL_LEN) {
            mac_ue_run_scheduler(mue);
            if (ran_sched) *ran_sched = 1;
        }
        memcpy(out, u->ul_tx + u->num_samples, u->tx_shift * sizeof(float complex));
        phy_ue_write_symbol(ue, u->ul_tx);
        memcpy(out + u->tx_shift, u->ul_tx, u->num_samples * sizeof(float complex));
        if (ue->common->tx_symbol == 29 && ue->common->tx_subframe == 0) {     /* test_mac.c:178-198 */
            int new_offset = (int)mue->timing_advance - ue->rx_offset;
            int diff = new_offset - u->offset;
            if (abs(diff) > 0) {
                while (u->tx_shift - diff < 0) { ue->common->tx_symbol += 1; diff -= buflen; }
                while (u->tx_shift - diff >= buflen) { ue->common->tx_symbol -= 1; diff += buflen; }
                u->tx_shift = u->tx_shift - diff; u->offset = new_offset; u->num_samples = buflen - u->tx_shift;
            }
        }
    }
    q12(out, oi, oq);
}
void *ref_ue_mac(ref_ue_t *u) { return u->mac; }
void *ref_ue_phy(ref_ue_t *u) { return u->phy; }
int ref_ue_synced(ref_ue_t *u) { return u->phy->has_synced_once; }
int ref_ue_rx_offset(ref_ue_t *u) { return u->phy->rx_offset; }

#endif /* REF_NO_UE */

/* ---------------------------------------------------------------- Verkehr */
void ref_traffic_init(ref_traffic_t *t) { t->prng = 0x1234ABCDu; t->last_ms = 0; t->pkt = 0; }
uint32_t ref_traffic_prng(ref_traffic_t *t)
{
    uint32_t x = t->prng;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return t->prng = x;
}
int ref_traffic_due(ref_traffic_t *t, unsigned long g)
{
    unsigned now_ms = (unsigned)(1000.0 * g * REF_SYM / samplerate);
    if (now_ms - t->last_ms > 20) { t->last_ms = now_ms; t->pkt++; return 1; }
    return 0;
}
