/* ref_side.h - unveraenderte HNAP-Referenz (phy_bs/phy_ue + MAC) als Gegenstelle, je OFDM-Symbol getaktet
 *
 * AP-50, Gegenseite (b) der Kosimulation und Bezugslauf refloop. Ablauf je Symbol exakt wie die Schleife
 * von H/runtime/test_mac.c:130-203 bzw. ref/harness/hnap_vecdump.c (Modus loop): BS-Scheduler bei
 * tx_symbol == sched_sym (test_mac: 0), phy_bs_write_symbol, UE-Erstsync/phy_ue_do_rx + mac_ue_run_scheduler
 * nach dem DLCTRL, phy_ue_write_symbol mit tx_shift-Puffer, TA-Anpassung bei tx_symbol 29 von Subframe 0,
 * phy_bs_rx_symbol. Quantisierung wie pluto.c:219-220,264 (I16 = (int16)(8196 x), I12 = I16 >> 4, RX = I12/2048).
 *
 * Diese Datei ruft nur die oeffentlichen Funktionen der HNAP-Quellen auf; der HNAP-Baum bleibt unveraendert.
 */
#ifndef AP50_REF_SIDE_H
#define AP50_REF_SIDE_H

#include <complex.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define REF_SYM 68

typedef struct ref_bs_s ref_bs_t;
typedef struct ref_ue_s ref_ue_t;

/* ---- BS ---- */
ref_bs_t *ref_bs_create(int sched_sym);
/* present_k0 = 1: beim Scheduler-Lauf zeigt die BS dem MAC (tx_subframe, tx_symbol) = (Ziel K, 0) */
ref_bs_t *ref_bs_create2(int sched_sym, int present_k0);
/* Scheduler (wenn tx_symbol == sched_sym), Symbol schreiben, I12 ausgeben (68 Werte) */
void ref_bs_tx(ref_bs_t *b, int16_t *out_i, int16_t *out_q);
/* ein Symbol empfangen (I12) */
void ref_bs_rx(ref_bs_t *b, const int16_t *in_i, const int16_t *in_q);
void *ref_bs_mac(ref_bs_t *b);                 /* MacBS */
void *ref_bs_phy(ref_bs_t *b);                 /* PhyBS */
int  ref_bs_rach_events(ref_bs_t *b, int *last_timing);   /* Zahl der RA-Detektionen, letztes rach_timing */

/* ---- UE ---- */
ref_ue_t *ref_ue_create(void);
/* ein Symbol (I12) empfangen und ein Sendesymbol erzeugen (I12); ran_sched = 1, wenn der Scheduler lief */
void ref_ue_step(ref_ue_t *u, const int16_t *in_i, const int16_t *in_q,
                 int16_t *out_i, int16_t *out_q, int *ran_sched);
void *ref_ue_mac(ref_ue_t *u);                 /* MacUE */
void *ref_ue_phy(ref_ue_t *u);                 /* PhyUE */
int  ref_ue_synced(ref_ue_t *u);
int  ref_ue_rx_offset(ref_ue_t *u);

/* Verkehr wie hnap_vecdump loop: xorshift32, Startwert 0x1234ABCD, je >20 ms ein 62-Byte-Rahmen je Richtung */
typedef struct { uint32_t prng; unsigned last_ms; unsigned pkt; } ref_traffic_t;
void ref_traffic_init(ref_traffic_t *t);
uint32_t ref_traffic_prng(ref_traffic_t *t);
/* gibt 1 zurueck, wenn im Symbol g ein Rahmenpaar faellig ist (Zeitregel von test_mac.c:62-66,102) */
int ref_traffic_due(ref_traffic_t *t, unsigned long g);

#ifdef __cplusplus
}
#endif
#endif
