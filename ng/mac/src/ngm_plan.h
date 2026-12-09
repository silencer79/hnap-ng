/* ngm_plan.h - Planer der BS je SF_TICK (Plan §1.2, §4 ngm_plan.c; C2-Naht §10 H1, H4, H9, H12, H13, H15); Regeln im Kopf
 * von ngm_plan.c */
#ifndef NGM_PLAN_H
#define NGM_PLAN_H

#include "ngm_bs.h"

void     ngm_plan_lauf(ngm_bs *bs, uint32_t sfz_ziel, ngm_plan *p);
unsigned ngm_plan_stufe(double snr_db, double delta_db);   /* höchste s mit S10(s) ≤ snr + Δ, sonst 0 */
double   ngm_plan_s10(unsigned stufe);                      /* LT Spalte 10 % (Tafel NGM_S10_N[0], ngm_tafeln.c) */
unsigned ngm_plan_abfrage_periode(unsigned nutzerzahl);     /* max(1, N/2) Unterrahmen (Plan §7 Nr. 10) */
unsigned ngm_plan_abfrage_periode_c2(unsigned nutzerzahl);  /* Nutzer mit SR-Ton: min(max(16, N), 32) (C2-Naht H13) */

#endif
