/* ngm_regel.h - Nachführung je Nutzer: Zeitlage (C1 in ganzen Abtastwerten), Leistung und Frequenz ab C4 (Plan §4) */
#ifndef NGM_REGEL_H
#define NGM_REGEL_H

#include "ngm_typen.h"

/* NGM_TAU_SOLL (−4/8, Soll der Zeitlage an der BS) steht seit C3 in ngm_typen.h (C3-Naht §12) */
#define NGM_TAU_FENSTER_LO (-8)   /* C1: Stellbefehl, sobald das Mittel −8 … 0 verlässt (Plan §6) */
#define NGM_TAU_FENSTER_HI 0
#define NGM_REGEL_MIN_N    4u     /* so viele Messungen seit dem letzten Befehl, bevor wieder gestellt wird */
#define NGM_REGEL_SPERRE   6u     /* Unterrahmen nach einem Befehl ohne Messung (wirkt ab UL n + 2, PE:157) */

void ngm_regel_init(ngm_zeitlage *z, int ta8);
void ngm_regel_messung(ngm_zeitlage *z, uint32_t sfz, int tau8);
int  ngm_regel_befehl(ngm_zeitlage *z, uint32_t sfz);    /* Stellschritt für das UE in 1/8 (0 = keiner) */
void ngm_regel_warten(ngm_zeitlage *z);                   /* C2.13: ein Stellbefehl ist noch unterwegs – Messungen verwerfen */
int  ngm_regel_ta_abtastwerte(int ta8);                   /* UE: TIMING_ADVANCE in ganzen Abtastwerten, 0 … NGM_TA_MAX */
/* C3 (C3-Naht §2.5, §12): Zeitvorhalt der Anmeldung in 1/8 Abtastwert aus rach_timing (ganze Abtastwerte, um die der
 * RA-Burst zu spät kam) und der Zeitlage tau8 der Referenz der Anfrage: 8·rach_timing + tau8 − NGM_TAU_SOLL; −1 außerhalb
 * 0 … 8·NGM_TA_MAX (die Anfrage wird dann abgewiesen, N8). Prototyp auch in ngm_phy.h (für Prüfstände). */
int  ngm_ta9(int rach_timing, int tau8);

/* ab C4 (C4-Naht §9, §10 RZ, RP, RF; nur mit ngm_bs_cfg.fein; Kopf ngm_regel.c) */
/* C4g (Kopf ngm_regel.c bei ngm_freq_messung): Frequenzregel RF */
#define NGM_FREQ_FENSTER      32u    /* Gewicht 1/32 nach den ersten 32 Messungen */
#define NGM_FREQ_MIN_N        64u    /* so viele Messungen seit dem letzten Befehl, bevor wieder gestellt wird */
/* C4e (Kopf ngm_regel.c, RZ5): Messung mit Sperre gegen einzelne weit abliegende Werte */
#define NGM_REGEL_GROB        5      /* 1/8: weiter ab vom Mittel (ohne Mittel: vom Soll) = Sprung oder Ausreißer. Die
                                      * Laufzeit ändert sich nie so schnell (1/8 Abtastwert = 146 m); was so weit springt,
                                      * ist ein Schritt des UE-Rasters (8/8 oder 16/8) oder ein Messfehler. */
#define NGM_REGEL_GROB_SF     3      /* eine Reihe solcher Messungen, die zueinander passen, über so viele Unterrahmen
                                      * (erste bis letzte): Sprung. Mit vollem UL also im vierten Unterrahmen, nur mit
                                      * Sondierung mit der zweiten Messung; das UE gleicht einen Fehlgriff nach zwei aus. */
#define NGM_REGEL_GROB_PASST  4      /* 1/8: so nah an der vorigen */
void     ngm_regel_messung8(ngm_zeitlage *z, uint32_t sfz, int tau8);
void     ngm_regel_wirksam(ngm_zeitlage *z, uint32_t sfz_ab);  /* Messungen vor sfz_ab + 1 verwerfen (Naht §2.6) */
int      ngm_regel_befehl8(ngm_zeitlage *z, uint32_t sfz);     /* Schritt in 1/8 (0 = keiner), begrenzt auf ±127 */
int      ngm_regel_befehl8_g(ngm_zeitlage *z, uint32_t sfz);   /* C4b (RG): dasselbe für Format G, begrenzt auf −4 … +3 */
/* RP: Glättung des UL-SNR und Schwellen der kleinen Schritte. Mit Gewicht 1/4 und ± 1 dB stellt die Regel 0,5 … 1,8-mal
 * je Sekunde hin und her (das SNR je Paket streut mit rund 2 dB, das Mittel mit rund 0,8 dB). Das sieht unruhig aus,
 * schadet aber nicht messbar. VERSUCH am 2026-12-01 (Luftprobe 17) mit Gewicht 1/16 und "leiser erst ab 1,5 dB": nur noch
 * 18 statt 300 … 800 Schritte in 10 min, aber in zwei von zwei Läufen ein Fehlerstoß (26 und 34 falsche UL-Blöcke in
 * 2 s), den es mit der schnellen Regel in drei 10-Minuten-Läufen nie gab: die langsame Regel folgt einem Einbruch zu
 * spät, und die höchste UL-Stufe trägt unter rund 25 dB nicht mehr. Deshalb die alten Werte. */
#define NGM_PEGEL_GEWICHT    0.25
#define NGM_PEGEL_AUF_DB     1.0     /* Soll − Mittel ≥ so viel: +1 dB (≥ 3 dB: +3 dB) */
#define NGM_PEGEL_AB_DB      1.0     /* Mittel − Soll ≥ so viel: −1 dB */
void     ngm_pegel_init(ngm_pegel *p, double soll_db, int daempfung4);
void     ngm_pegel_messung(ngm_pegel *p, uint32_t sfz, double snr_db);
unsigned ngm_pegel_tpc(ngm_pegel *p, uint32_t sfz);        /* Feld F des nächsten UL-Worts: 0 … 3, 1 = kein Schritt */
int      ngm_pegel_element(ngm_pegel *p, uint32_t sfz);    /* großer Schritt in 0,5 dB für das Nachführungs-Element, sonst 0 */
void     ngm_pegel_wirksam(ngm_pegel *p, uint32_t sfz_ab, int schritt4);
void     ngm_freq_messung(ngm_freq *f, uint32_t sfz, double cfo_hz);
int      ngm_freq_befehl(ngm_freq *f, uint32_t sfz);       /* Schritt in Hz für das Nachführungs-Element, sonst 0 */
/* Feld Leistung der Anmeldeantwort: absolute Dämpfung in dB = Dämpfung der Anfrage (C4m: 0 oder NGM_RA_LEISE_DB) + SNR der
 * Anfrage − Soll, begrenzt auf 0 … NGM_PEGEL_MAX / 4 (bis C4l ohne Dämpfung der Anfrage und begrenzt auf 31) */
unsigned ngm_anfang_daempfung(double snr_ra_db, double soll_db, unsigned anfrage_db);
int      ngm_tpc_db(unsigned tpc);                         /* Feld F (UL): 0 −1 dB, 1 0 dB, 2 +1 dB, 3 +3 dB */

#endif
