/* ngm_tafeln.h - benannte Tafeln und Schwellen der Wiederholung und der Töne an EINER Stelle (C2.7; Zahlen seit C2
 * Teil 2 aus den Messungen C2.1 = ng/sim/ergebnis/harq_fest.txt und C2.2 = ng/sim/ergebnis/ton_c2.txt). Werte, Herkunft
 * und Rechenweg stehen in ngm_tafeln.c. C3-Nachtrag (C3.14n): Tontafel 4 (C3.25) neben der Tafel 3, Wahl über
 * ngm_bs_cfg.tontafel (Abschnitt "Tontafel" unten). */
#ifndef NGM_TAFELN_H
#define NGM_TAFELN_H

#include "ngm_typen.h"

/* --- Wiederholung (C2-Naht §10 H3, H4, H12, H14, H16; Messung C2.1) --- */
extern const uint8_t NGM_RV_WERT[4];                       /* RV-Index des Steuerworts → RV (PE:75) */
/* RV-Index (Wort [3:2]) einer Wiederholung im eigenen Wort, indiziert mit pos (NICHT mit n_s): pos = Zahl der
 * verschiedenen RV, die der Empfänger nachweislich hat (ngm_harq.pos, H4) */
extern const uint8_t NGM_RV_FOLGE[NGM_HARQ_SEND_MAX];
/* Wiederholung im gemischten Wort (rv 0, neben neuen Blöcken derselben Stufe) nur bis zu dieser Stufe: Verlust gegen rv 2
 * bei n = 2 höchstens 1.0 dB (gemessen 0.10/0.81/1.93/3.98/4.27/4.62/6.05 an den Stufen 0/2/5/9/10/12/14); darüber nur im
 * eigenen Wort, sonst wartet sie (Frist H5). */
#define NGM_GEMISCHT_MAX_STUFE 2u
extern const uint8_t NGM_NEUANFANG_RV0;                    /* 1 = nach einem Neuanfang des Pufferplatzes (H12) ist pos
                                                            * wieder 0 (das Wort trägt RV-Index 0); 0 nur als Gegenprobe */
/* Es/N0 in dB für 10 % Restfehler nach n = 1 … 4 Sendungen bei gleichem SNR je Sendung, [n − 1][Stufe]:
 * mit der Folge NGM_RV_FOLGE (rv 0, 2, 3, 1) bzw. mit reiner Wiederholung von rv 0. Zeile 0 beider Tafeln = Erstsendung
 * (LT). */
extern const double  NGM_S10_N[NGM_HARQ_SEND_MAX][NGM_STUFEN];
extern const double  NGM_S10_WDH_N[NGM_HARQ_SEND_MAX][NGM_STUFEN];
extern const double  NGM_S1_ERST[NGM_STUFEN];              /* 1 % bei der Erstsendung (LT), nur für die Steilheit im Modell */

/* --- äußere Schleife (H14, PE:149) --- */
extern const double  NGM_DELTA_OK_DB, NGM_DELTA_FALSCH_DB;         /* mit Wiederholung: +0,1 / −0,9 (10 % Erstfehler) */
extern const double  NGM_DELTA_OK_C1_DB, NGM_DELTA_FALSCH_C1_DB;   /* ohne Wiederholung: +0,01 / −0,99 (1 %), wie C1 */

/* --- Töne (C2-Naht §2, §10 H8, H10, H13, H17; Messung C2.2) --- */
extern const uint8_t NGM_SR_FREI[];                        /* vergebbare SR-Töne in der Reihenfolge der Vergabe (H17);
                                                            * seit C3.11 ohne die Töne neben der Bandmitte (Kopf .c) */
extern const unsigned NGM_SR_FREI_ZAHL;                    /* Länge der Tafel NGM_SR_FREI (C3.11: 18) */
/* --- Tontafel (C3-Nachtrag C3.14n; C3-Naht ng/fpga/c3_naht.md "Entschieden am 2026-11-29 08:20", A2/W2). Die BS vergibt
 * die SR-Töne nach der Tontafel des PL, gewählt über ngm_bs_cfg.tontafel (ngm_phy.h):
 *   NGM_TONTAFEL_3 (0, Vorgabe): Tafel 3 – symtab_ng3 und schlitz_ton.hex (Stand C2, Stufe 1 von C3); Ton t auf Trägerindex
 *                  (13·t) mod 44 (C2-Naht §2.1); Vergabefolge NGM_SR_FREI (18 Töne, C3.11)
 *   NGM_TONTAFEL_4 (4): Tafel 4 – symtab_ng4 und schlitz_ton4.hex (ab Stufe 2); Träger NGM_TON_TRAEGER_K4, Vergabefolge
 *                  NGM_SR_FREI_K4 (22 Töne; die Töne 28/29 auf k = ∓4 zuletzt) – beide wörtlich aus dem Bericht C3.25
 * Jeder andere Wert gilt wie 0. ngm_tafel_sr_frei und ngm_tafel_ton_traeger bleiben die Tafel 3 (Stand C2 Zeile für Zeile).
 * --- */
#define NGM_TONTAFEL_3 0u
#define NGM_TONTAFEL_4 4u
extern const uint8_t NGM_SR_FREI_K4[];                     /* Tafel 4: vergebbare SR-Töne in der Reihenfolge der Vergabe */
extern const unsigned NGM_SR_FREI_ZAHL_K4;                 /* Länge der Tafel NGM_SR_FREI_K4 (22) */
extern const int8_t  NGM_TON_TRAEGER_K4[NGM_TON_ZAHL];     /* Tafel 4: Ton t → Träger k (−22 … −1, +1 … +22) */
extern const double  NGM_QART_F_DB;                       /* Art F, wenn DL-SNR + Δ_SW darunter (KT nicht erreichbar) */
extern const double  NGM_QART_B_DB;                        /* sonst Art B, wenn das UL-SNR darunter */
extern const double  NGM_QART_HYST_DB;                     /* Hysterese beider Schwellen */
extern const double  NGM_TON_S1_DB[5], NGM_TON_S10_DB[5];  /* Es/N0 je Datenzelle für 1 % / 10 % verfehlte Töne bei
                                                            * 1 … 5 Tönen eines Senders (Rauschkanal, NG_TON 128/36/60) */
extern const double  NGM_TON_PFA;                          /* Fehlalarm je leerem Ton und Tonsymbol */
extern const double  NGM_PEGEL_RAND_DB;                    /* Pegelprobe der Quittungstöne (H17): Rand unter dem Sollpegel */

double ngm_tafel_s10(unsigned stufe, unsigned n);          /* NGM_S10_N[n − 1][stufe], n = 1 … 4; außerhalb 1e9 */
double ngm_tafel_s10_wdh(unsigned stufe, unsigned n);
int    ngm_tafel_sr_frei(unsigned ton);                    /* 1 = Ton steht in NGM_SR_FREI (Tafel 3) */
int    ngm_tafel_ton_traeger(unsigned ton);                /* Träger k des Tons (−22 … −1, +1 … +22; C2-Naht §2.1); 0 = kein Ton */
/* C3-Nachtrag: dasselbe je Tontafel (NGM_TONTAFEL_3/_4; jeder andere Wert wie Tafel 3) */
const uint8_t *ngm_tafel_sr_folge(unsigned tontafel, unsigned *zahl);   /* Vergabefolge der SR-Töne; *zahl = ihre Länge */
int    ngm_tafel_sr_frei_t(unsigned tontafel, unsigned ton);       /* 1 = Ton steht in der Vergabefolge der Tafel */
int    ngm_tafel_ton_traeger_t(unsigned tontafel, unsigned ton);   /* Träger k des Tons in der Tafel; 0 = kein Ton */
int    ngm_tafeln_selbsttest(void);                        /* 0 = Tafeln in sich stimmig (Monotonie, Bereiche, Abstände; beide
                                                            * Tontafeln) */

#endif
