/* refloop.c - Bezugslauf der unveraenderten HNAP-Referenz (BS <-> UE mit echtem MAC, idealer Kanal) (AP-50)
 *
 *   refloop <mcs> <nsf> <sched_sym> [out.txt]
 *
 * Mit sched_sym = 0 ist das die Schleife, aus der ref/vectors/loop_mcs<N>/summary.txt stammt
 * (ref/harness/hnap_vecdump.c do_loop, Verkehr und Reihenfolge identisch) - die Ausgabe muss dann
 * zeilengleich zu summary.txt sein (Selbstprobe dieses Programms). Mit sched_sym = SCHED_SYM laeuft
 * derselbe unveraenderte Code mit dem Scheduler-Zeitpunkt der PL (SF_TICK bei TX-Symbol SCHED_SYM fuer den
 * naechsten Subframe, ARCH §2.3); das ist der Bezug der Kosimulation mit PL-Basisstation.
 * Zusaetzlich (Kommentarzeilen '#'): Ereignisse wie events.txt.
 */
#define _GNU_SOURCE
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "ref_side.h"
#include "phy/phy_config.h"
#include "phy/phy_bs.h"
#include "phy/phy_ue.h"
#include "mac/mac_bs.h"
#include "mac/mac_ue.h"
#include "util/log.h"

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage: %s <mcs> <nsf> <sched_sym> [out] [k0]\n", argv[0]); return 2; }
    int mcs = atoi(argv[1]), nsf = atoi(argv[2]), ssym = atoi(argv[3]);
    int k0 = (argc > 5) ? atoi(argv[5]) : 0;
    FILE *fo = (argc > 4 && strcmp(argv[4], "-")) ? fopen(argv[4], "w") : stdout;
    if (!fo) { perror(argv[4]); return 2; }
    mallopt(M_PERTURB, 0x80);            /* wie hnap_vecdump (Softbits am Blockende = 127) */
    srand(1);
    global_log_level = WARN;
    phy_config_default_64();
    ref_bs_t *b = ref_bs_create2(ssym, k0);
    ref_ue_t *u = ref_ue_create();
    MacBS mbs = ref_bs_mac(b);
    MacUE mue = ref_ue_mac(u);
    PhyUE pue = ref_ue_phy(u);
    ref_traffic_t tr;
    ref_traffic_init(&tr);
    int16_t di[REF_SYM], dq[REF_SYM], ui[REF_SYM], uq[REF_SYM];
    int was_sync = 0, had_user = 0, was_assoc = 0, nr = 0;
    for (unsigned long g = 0; g < (unsigned long)nsf * 64; g++) {
        unsigned sf = g / 64, sym = g % 64;
        if (mbs->UE[2]) { mbs->UE[2]->dl_mcs = mcs; mbs->UE[2]->ul_mcs = mcs; }
        pue->mcs_dl = mcs; mue->dl_mcs = mcs; mue->ul_mcs = mcs;
        if (ref_traffic_due(&tr, g)) {
            MacDataFrame fr = dataframe_create(62);
            for (int i = 0; i < 62; i++) fr->data[i] = ref_traffic_prng(&tr) & 0xFF;
            if (!mac_ue_add_txdata(mue, fr)) dataframe_destroy(fr);
            if (mbs->UE[2]) {
                fr = dataframe_create(62);
                for (int i = 0; i < 62; i++) fr->data[i] = ref_traffic_prng(&tr) & 0xFF;
                if (!mac_bs_add_txdata(mbs, 2, fr)) dataframe_destroy(fr);
            }
        }
        ref_bs_tx(b, di, dq);
        int rs = 0;
        ref_ue_step(u, di, dq, ui, uq, &rs);
        ref_bs_rx(b, ui, uq);
        int t;
        if (ref_bs_rach_events(b, &t) != nr) { nr++; fprintf(fo, "# sf=%u sym=%u BS RACH preamble detected: rach_timing=%d\n", sf, sym, t); }
        if (!was_sync && ref_ue_synced(u)) { was_sync = 1; fprintf(fo, "# sf=%u sym=%u UE has_synced_once rx_offset=%d\n", sf, sym, ref_ue_rx_offset(u)); }
        if (!had_user && mbs->UE[2]) { had_user = 1; fprintf(fo, "# sf=%u sym=%u BS added user 2 (timingadvance=%u)\n", sf, sym, mbs->UE[2]->timingadvance); }
        if (!was_assoc && mue->is_associated) { was_assoc = 1; fprintf(fo, "# sf=%u sym=%u UE associated userid=%d timing_advance=%u\n", sf, sym, mue->userid, mue->timing_advance); }
    }
    fprintf(fo, "packets_offered_per_direction %u\n", tr.pkt);
    fprintf(fo, "ue_associated %d\nue_userid %d\nue_timing_advance %u\nue_rx_offset %d\n", mue->is_associated, mue->userid, mue->timing_advance, ref_ue_rx_offset(u));
    fprintf(fo, "ue_chan_rx_succ %u\nue_chan_rx_fail %u\nue_bytes_rx %u\nue_bytes_tx %u\n", mue->stats.chan_rx_succ, mue->stats.chan_rx_fail, mue->stats.bytes_rx, mue->stats.bytes_tx);
    if (mbs->UE[2])
        fprintf(fo, "bs_user2_chan_rx_succ %u\nbs_user2_chan_rx_fail %u\nbs_user2_bytes_rx %u\nbs_user2_bytes_tx %u\nbs_user2_timingadvance %u\n",
                mbs->UE[2]->stats.chan_rx_succ, mbs->UE[2]->stats.chan_rx_fail, mbs->UE[2]->stats.bytes_rx, mbs->UE[2]->stats.bytes_tx, mbs->UE[2]->timingadvance);
    else fprintf(fo, "bs_user2 none\n");
    if (fo != stdout) fclose(fo);
    return 0;
}
