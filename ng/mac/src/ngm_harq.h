/* ngm_harq.h - HARQ-Prozesse je Nutzer und Richtung, Pufferplätze der BS (Plan §4 ngm_harq.c; C2-Naht §10 H1 – H5, H12).
 * C1 (harq_en = 0): jede Sendung neu. C2: Abläufe im Kopf von ngm_harq.c. */
#ifndef NGM_HARQ_H
#define NGM_HARQ_H

#include "ngm_typen.h"

void     ngm_harq_init(ngm_harq_satz *h);
/* nächsten freien Prozess für eine neue Sendung belegen (NDI umgeschaltet, rv 0) und den Block ablegen; liefert die
 * Prozessnummer 0 … 7 oder −1, wenn alle offen sind (C1 nie: ngm_harq_fertig gibt sofort frei) */
int      ngm_harq_neu(ngm_harq_satz *h, uint32_t sfz, unsigned stufe, const uint8_t *blk, unsigned len);
/* Prozess p mit dem vom Steuerwort genannten NDI belegen (UE: UL-Sendung nach Vorgabe der BS) */
void     ngm_harq_belegen(ngm_harq_satz *h, unsigned p, unsigned ndi, uint32_t sfz, unsigned stufe, const uint8_t *blk,
                          unsigned len);
unsigned ngm_harq_ndi(const ngm_harq_satz *h, unsigned p);
void     ngm_harq_fertig(ngm_harq_satz *h, unsigned p);   /* C1: gleich nach dem Senden (keine Quittung) */
unsigned ngm_harq_offen(const ngm_harq_satz *h);          /* Prozesse, die nicht frei sind (wartend oder fällig) */

/* ------------------------------------------------------------------------------------------------ ab C2 (BS) */
/* Lauf aufeinanderfolgender Prozesse s, s + 1, … (mod 8) für ein Wort mit laenge Schlitzen wählen (H1). Jeder Prozess des
 * Laufs ist frei (neuer Block) oder trägt eine fällige Wiederholung der Stufe stufe. pflicht ≥ 0: der Lauf enthält diesen
 * (fälligen) Prozess; mit gemischt = 0 dann nur fällige. pflicht < 0: nur freie Prozesse. p7_zuletzt: Läufe ohne den
 * Prozess 7 gehen vor (DL-Unicast, H1). Liefert s oder −1. */
int      ngm_harq_lauf(const ngm_harq_satz *h, unsigned laenge, int pflicht, unsigned stufe, int gemischt, int p7_zuletzt);
/* größte Länge 1 … hoechstens, für die es einen Lauf gibt; 0 = keiner */
unsigned ngm_harq_lauf_max(const ngm_harq_satz *h, unsigned hoechstens, int pflicht, unsigned stufe, int gemischt,
                           int p7_zuletzt);
int      ngm_harq_faellig(const ngm_harq_satz *h);        /* fälliger Prozess mit der ältesten Erstsendung oder −1 */
unsigned ngm_harq_faellige(const ngm_harq_satz *h, unsigned stufe);   /* Zahl der fälligen Prozesse dieser Stufe */
/* neuer Block im Prozess p: NDI umschalten (H2), Block ablegen (blk = NULL: nur Buchführung, BS-UL), Zustand "wartet" */
void     ngm_harq_start(ngm_harq_satz *h, unsigned p, uint32_t sfz, unsigned stufe, const uint8_t *blk, unsigned len,
                        uint32_t blk_id);
void     ngm_harq_nochmal(ngm_harq_satz *h, unsigned p, uint32_t sfz);   /* fällige Wiederholung gesendet: wartet wieder */
void     ngm_harq_erfolg(ngm_harq_satz *h, unsigned p);   /* Quittung bzw. richtige Prüfsumme: Prozess frei */
/* Sendung ohne Erfolg; nachweis = der Empfänger hatte das Wort (H4). Mit Nachweis zählt n_s weiter und – wenn das Wort
 * den Index NGM_RV_FOLGE[pos] trug (ngm_harq.rv_idx, vom Planer gesetzt) – auch pos. Liefert 1, wenn der Block damit
 * abgebrochen ist (H5: NGM_HARQ_SEND_MAX Sendungen mit Nachweis, oder wiederholbar = 0), sonst 0 (Wiederholung fällig). */
int      ngm_harq_fehlschlag(ngm_harq_satz *h, unsigned p, int nachweis, int wiederholbar);
int      ngm_harq_frist(const ngm_harq *q, uint32_t sfz_ziel);   /* 1 = mehr als NGM_HARQ_FRIST_SF seit der Erstsendung */
void     ngm_harq_abbrechen(ngm_harq_satz *h, unsigned p);
unsigned ngm_harq_rv_idx(const ngm_harq *q);              /* RV-Index eines Worts nur aus Wiederholungen: NGM_RV_FOLGE[pos] */

void     ngm_harq_plaetze_init(ngm_harq_plaetze *pl);
int      ngm_harq_platz_vergeben(ngm_harq_plaetze *pl, uint32_t sfz);   /* Platz 0 … 7 oder −1 */
void     ngm_harq_platz_frei(ngm_harq_plaetze *pl, unsigned platz);
void     ngm_harq_plaetze_verfallen(ngm_harq_plaetze *pl, uint32_t sfz_jetzt);   /* nur C1: Ziel ≤ sfz_jetzt − 2: frei */

#endif
