/* pl_event_loop.c - Ereignis-Schleife der PS-Software (ARCH §9: ersetzt die RX-/TX-/Slot-Threads von
 * H/runtime/basestation.c:361-401 und client.c)
 *
 * Ein Thread (am Ziel SCHED_FIFO) wartet blockierend auf den Interrupt der PL (pl_wait_irq: /dev/uioN bzw.
 * in der Kosimulation die Koroutine des Geraets), liest IRQ_STATUS und uebergibt an die Rolle:
 *   BS: SF_TICK -> Scheduler, RXQ_NE -> mac_bs_rx_channel / mac_bs_add_new_ue + CTX_CMD
 *   UE: DLCTRL  -> mac_ue_set_assignments + mac_ue_run_scheduler, RXQ_NE -> mac_ue_rx_channel
 * Fristen (ARCH §2.3): BS 22 Symbole (5,8 ms) vom SF_TICK bis zum Latch-Punkt, UE ca. 29 Symbole (7,7 ms).
 */
#include "pl_event_loop.h"

#include <stdio.h>

int pl_event_loop_step(pl_dev *dev, pl_bs *bs, pl_ue *ue, int timeout_ms)
{
    int r = pl_wait_irq(dev, timeout_ms);
    if (r <= 0) return r;
    uint32_t st = pl_rd(dev, HNAP_REG_IRQ_STATUS);
    if (bs) pl_bs_handle_irq(bs, st);
    if (ue) pl_ue_handle_irq(ue, st);
    return 1;
}

int pl_event_loop_run(pl_dev *dev, pl_bs *bs, pl_ue *ue, volatile int *stop)
{
    while (!stop || !*stop) {
        int r = pl_event_loop_step(dev, bs, ue, 100);
        if (r < 0) {
            perror("[PL] pl_wait_irq");
            return -1;
        }
    }
    return 0;
}
