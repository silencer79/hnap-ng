/* pl_event_loop.h - Ereignis-Schleife der PS-Software (siehe pl_event_loop.c) */
#ifndef HNAP_PL_EVENT_LOOP_H
#define HNAP_PL_EVENT_LOOP_H

#include "phy_pl.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ein Durchlauf: auf den Interrupt warten (timeout_ms), IRQ_STATUS lesen, an BS bzw. UE uebergeben.
 * Rueckgabe wie pl_wait_irq. Genau eines von bs/ue ist gesetzt. */
int pl_event_loop_step(pl_dev *dev, pl_bs *bs, pl_ue *ue, int timeout_ms);

/* bis *stop != 0 */
int pl_event_loop_run(pl_dev *dev, pl_bs *bs, pl_ue *ue, volatile int *stop);

#ifdef __cplusplus
}
#endif
#endif
