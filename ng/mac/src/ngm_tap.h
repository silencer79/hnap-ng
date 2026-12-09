/* ngm_tap.h - TAP-Faden der neuen MAC mit H/mac/tap_dev.c (unverändert aus dem HNAP-Baum, Plan §4 ngm_tap.c)
 *
 * Folge im Programm (hnap_ng, Andockschicht):
 *   ngm_tap *t = ngm_tap_oeffnen("tap0");
 *   ngm_bs_cfg c; ngm_bs_cfg_vorgabe(&c); ngm_tap_cfg_bs(t, &c);   (setzt tap_aus und die Sperre)
 *   ngm_bs *bs = ngm_bs_neu(&c); ngm_tap_start_bs(t, bs);          (startet den Lesefaden)
 * entsprechend für das UE. Nur im Gerät gebaut (pthread, Linux-TAP); ng/tb/mac_sim prüft die Datei nur auf Übersetzbarkeit.
 */
#ifndef NGM_TAP_H
#define NGM_TAP_H

#include "ngm_phy.h"

typedef struct ngm_tap_s ngm_tap;

ngm_tap *ngm_tap_oeffnen(const char *name);         /* beendet das Programm, wenn das Gerät fehlt (tap_init) */
void     ngm_tap_cfg_bs(ngm_tap *t, ngm_bs_cfg *c);
void     ngm_tap_cfg_ue(ngm_tap *t, ngm_ue_cfg *c);
int      ngm_tap_start_bs(ngm_tap *t, ngm_bs *bs);  /* 0 = Faden läuft */
int      ngm_tap_start_ue(ngm_tap *t, ngm_ue *ue);
void     ngm_tap_zaehler(const ngm_tap *t, uint64_t *gelesen, uint64_t *abgewiesen, uint64_t *geschrieben);

#endif
